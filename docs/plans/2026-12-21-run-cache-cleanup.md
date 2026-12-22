# A retired run keeps no temp folders

**Goal:** each cleanup pass removes `<run>/cache` and the non-result entries of `<run>/scratch` of every run whose retirement is complete, so the muster data folder stops growing (issue #846: 27 GB, 4.8 million files).

**Design:** `docs/decisions/2026-12-21-run-cache-cleanup.md`

**Branch:** `fix/run-cache-cleanup`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_cleanup.py && (cd engine && uv run ruff check muster tests)`

Followed: `engine/AGENTS.md`; the pattern of `settle` in `engine/muster/cleanup.py` (one loop over `runs.runs_dir().glob("*/run.json")`, the run's launch lock, the check again under the lock, `say` for each line, `FAILURES` caught per run); `docs/review-lenses.md` (channel-safety: cleanup loses no work). Checked while planning: `cleanup.cleanup` takes a non-blocking `flock`, so a second pass that starts during a long first sweep returns 0 at once.

## Task 1
**Cleanup sweeps the temp folders of retired runs whose worktree is gone**

**Exists because:** nothing removes a run's `cache` or `scratch`, so every ended Sandboxed run leaves up to 200,000 temp files for good.

**Model:** sonnet

**Files:** `engine/muster/cleanup.py`, `engine/tests/test_cleanup.py`, `docs/muster/reference.md`. Interfaces used, all existing in `cleanup.py`: `retirement_complete(run_card)` (true when `run.json` has `"retired": {"archived": true}`), `run_card_lock(run_card)` (a context manager; raises `launcher.LaunchFailure` when a launch or recover holds the run), `say(line)`, `trace(error)`, `FAILURES`, `runs.runs_dir()`, `runs.load(card)`. New: `sweep(dry)`, called by `run_once`.

**Two facts the code depends on (a review of this plan proved both):**

- **Retired does not mean the worktree is gone.** `settle` marks every run whose stored state is `gone` as retired and archived with no look at its worktree (`muster archive`, "Back up and remove", "Stop the run"), and such a run's agent can still be alive with unsaved files. So the sweep also needs the run's recorded worktree to be gone from disk, checked before the lock and again under it. A run whose record names no worktree is never swept.
- **Everything in `cache` and `scratch` is hostile.** A walled agent wrote it and can swap a folder for a link. So the removal resolves no path twice: it opens the run folder (which no role can write) and works by descriptor (`dir_fd`), and it follows no link.

**Do not:** call `events.drain` or any state move from the sweep; touch any entry of a run folder but `cache` and the entries directly in `scratch`; change `settle`, `retired` or `mark_retired`; replace the descriptor code below with path code.

**Steps, test first:**

1. Once: `cd engine && uv sync` (a new worktree has no `engine/.venv`).
2. `engine/tests/test_cleanup.py`: add these tests after `test_a_done_run_whose_worktree_is_gone_is_retired_once`. They use the file's own helpers: `vanished(world, adhoc)` makes a finished run whose worktree is gone and returns its id, `main([])` runs one cleanup pass (`main(["--dry-run"])` a dry one), `tick(world, 5)` runs another five minutes later, `standing(world, name, run_card)` sets a Sandboxed run's stored state, `runs.run_dir(card)` is the run's folder. The first `main([])` retires the run and sweeps it in the same pass.
```python
def temp_folders(run_card):
    """A run folder as a role leaves it: caches and test folders, the review's findings, scratch files."""
    directory = runs.run_dir(run_card)
    (directory / "cache" / "tmp" / "pytest-of-root" / "pytest-0").mkdir(parents=True)
    (directory / "cache" / "tmp" / "pytest-of-root" / "pytest-0" / "a.txt").write_text("x")
    (directory / "cache" / "outbox-1").mkdir()
    (directory / "scratch" / "eng" / "deep").mkdir(parents=True)
    for name in ("findings-correctness.json", "findings-correctness.probe.md", "apply.py"):
        (directory / "scratch" / name).write_text(name)
    (directory / "scratch" / "eng" / "deep" / "b.txt").write_text("x")
    (directory / "findings.jsonl").write_text("{}\n")
    return directory


@pytest.mark.parametrize("adhoc", [False, True])
def test_a_retired_run_whose_worktree_is_gone_keeps_no_temp_folders(world, adhoc, capsys):
    run_card = vanished(world, adhoc)
    directory = temp_folders(run_card)
    assert main([]) == 0
    assert cleanup.retirement_complete(run_card)
    assert not (directory / "cache").exists()
    assert sorted(p.name for p in (directory / "scratch").iterdir()) == ["findings-correctness.json", "findings-correctness.probe.md"]
    assert (directory / "run.json").is_file() and (directory / "findings.jsonl").read_text() == "{}\n"
    assert f"{run_card}: removed the temp folders of the retired run" in capsys.readouterr().out
    assert tick(world, 5) == 0  # nothing left: the next pass says nothing about it
    assert "temp folders" not in capsys.readouterr().out


def test_a_run_that_is_not_retired_keeps_its_temp_folders(world):
    directory = temp_folders("t_1")  # the world's run: not finished
    assert cleanup.sweep(False) is False
    assert (directory / "cache" / "tmp" / "pytest-of-root" / "pytest-0" / "a.txt").is_file()
    with cleanup.run_card_lock("t_1"):
        cleanup.mark_retired("t_1", "worktree gone")  # retired, the archive not finished: still kept
    assert cleanup.sweep(False) is False
    assert (directory / "cache").is_dir() and (directory / "scratch" / "apply.py").is_file()


def test_an_archived_run_whose_worktree_still_exists_keeps_its_temp_folders(world, tmp_path):
    """Archive and Stop the run mark a run gone, and settle() retires it, while its worktree and maybe its agent live."""
    directory = temp_folders("t_1")
    tree = Path(runs.load("t_1")["worktree"])
    tree.mkdir(parents=True, exist_ok=True)  # on disk, whatever the fake multiplexer lists
    standing(world, "gone")
    main([])
    assert cleanup.retirement_complete("t_1")
    assert (directory / "cache" / "tmp" / "pytest-of-root" / "pytest-0" / "a.txt").is_file()
    assert (directory / "scratch" / "apply.py").is_file()
    shutil.rmtree(tree)  # the worktree goes: the next sweep takes the folders
    assert cleanup.sweep(False) is False and not (directory / "cache").exists()


def test_a_run_whose_record_names_no_worktree_is_never_swept(world):
    run_card = vanished(world)
    assert main([]) == 0
    directory = temp_folders(run_card)
    core.save_json(directory / "run.json", {**runs.load(run_card), "worktree": None})
    assert cleanup.sweep(False) is False and (directory / "cache").is_dir()


def test_a_debugger_run_keeps_its_whole_scratch(world):
    run_card = vanished(world)
    assert main([]) == 0
    directory = temp_folders(run_card)
    (directory / "scratch" / "root-cause.md").write_text("cause")
    core.save_json(directory / "run.json", {**runs.load(run_card), "role": "debugger"})
    assert cleanup.sweep(False) is False
    assert not (directory / "cache").exists()
    assert {"root-cause.md", "apply.py", "eng"} <= {p.name for p in (directory / "scratch").iterdir()}


def test_the_sweep_follows_no_link_and_removes_what_a_tool_locked(world, tmp_path):
    run_card = vanished(world)
    assert main([]) == 0
    directory = temp_folders(run_card)
    outside = tmp_path / "outside"
    (outside / "kept").mkdir(parents=True)
    (outside / "kept" / "file").write_text("mine")
    (directory / "cache" / "link").symlink_to(outside / "kept", target_is_directory=True)
    (directory / "cache" / "tmp" / "flink").symlink_to(outside / "kept" / "file")
    os.mkfifo(directory / "cache" / "fifo")
    (directory / "scratch" / "slink").symlink_to(outside / "kept", target_is_directory=True)
    (directory / "scratch" / "eng" / "deep").chmod(0o000)  # no read, no write
    (directory / "cache" / "tmp" / "pytest-of-root").chmod(0o500)
    (directory / "scratch").chmod(0o500)
    assert cleanup.sweep(False) is False
    assert not os.path.lexists(directory / "cache")
    assert sorted(p.name for p in (directory / "scratch").iterdir()) == ["findings-correctness.json", "findings-correctness.probe.md"]
    assert (outside / "kept" / "file").read_text() == "mine"


def test_a_cache_or_scratch_that_is_itself_a_link_is_unlinked(world, tmp_path):
    run_card = vanished(world)
    assert main([]) == 0
    directory = runs.run_dir(run_card)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "file").write_text("mine")
    (directory / "cache").symlink_to(outside, target_is_directory=True)
    (directory / "scratch").symlink_to(outside, target_is_directory=True)
    assert cleanup.sweep(False) is False
    assert not os.path.lexists(directory / "cache") and not os.path.lexists(directory / "scratch")
    assert (outside / "file").read_text() == "mine"


def test_a_dry_pass_sweeps_nothing_and_says_what_it_would(world, capsys):
    run_card = vanished(world)
    assert main([]) == 0  # retired, nothing to sweep yet
    directory = temp_folders(run_card)
    capsys.readouterr()
    assert main(["--dry-run"]) == 0
    assert f"{run_card}: would remove the temp folders of the retired run" in capsys.readouterr().out
    assert (directory / "cache").is_dir() and (directory / "scratch" / "apply.py").is_file()


def test_a_sweep_that_fails_on_one_run_says_so_and_tries_again(world, monkeypatch, capsys):
    run_card = vanished(world)
    assert main([]) == 0
    directory = temp_folders(run_card)
    real = cleanup._temps

    def busy(*_args):
        raise OSError("busy")

    monkeypatch.setattr(cleanup, "_temps", busy)
    assert cleanup.sweep(False) is True
    assert f"{run_card}: temp folders kept, busy" in capsys.readouterr().out and (directory / "cache").is_dir()
    monkeypatch.setattr(cleanup, "_temps", real)
    assert cleanup.sweep(False) is False and not (directory / "cache").exists()
```
   Run them: they fail (`cleanup` has no `sweep`). Two things to check against the file, and adapt only the test's setup, never its assertions: in the archived-run test, `main([])` may return 1 or ask about the worktree (the result is not asserted for that reason); if `standing(world, "gone")` alone does not make `settle` retire `t_1`, read `test_settle_stops_probing_historical_runs`, which uses `stored.put(run_card, "gone")`.
3. `engine/muster/cleanup.py` (it already imports `os`, `shutil`, `stat`). Add after `settle`. The three helpers were run as written on Python 3.11 and 3.14 on macOS against folders of mode 000 and 500, links to outside folders, and a FIFO:
```python
def _clear(name, parent):
    """Remove the entry `name` of the folder open at descriptor `parent`. By descriptor, so no path is resolved a
    second time and a folder a role swapped for a link is never followed; a link, a FIFO or a file is unlinked.
    A folder a tool left unreadable or read-only (pytest, uv) is made the owner's first."""
    if not stat.S_ISDIR(os.lstat(name, dir_fd=parent).st_mode):
        os.unlink(name, dir_fd=parent)
        return
    os.chmod(name, 0o700, dir_fd=parent, follow_symlinks=False)
    for _root, dirs, _files, fd in os.fwalk(name, dir_fd=parent):  # top down: a folder is opened after this loop made it readable
        for inner in dirs:
            if stat.S_ISDIR(os.lstat(inner, dir_fd=fd).st_mode):
                os.chmod(inner, 0o700, dir_fd=fd, follow_symlinks=False)
    shutil.rmtree(name, dir_fd=parent)


def _temps(directory, keep_scratch):
    """Remove a run folder's cache, and of its scratch everything whose name does not start with "findings" (all of it
    stays when keep_scratch). True when something was removed. The run folder is muster's own, so it is the one path
    opened by name."""
    removed = False
    run = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        names = set(os.listdir(run))
        if "cache" in names:
            _clear("cache", run)
            removed = True
        if "scratch" in names and not keep_scratch:
            if not stat.S_ISDIR(os.lstat("scratch", dir_fd=run).st_mode):
                os.unlink("scratch", dir_fd=run)  # a link or a file where the folder was
                return True
            os.chmod("scratch", 0o700, dir_fd=run, follow_symlinks=False)
            scratch = os.open("scratch", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=run)
            try:
                for name in sorted(os.listdir(scratch)):
                    if not name.startswith("findings"):
                        _clear(name, scratch)
                        removed = True
            finally:
                os.close(scratch)
    finally:
        os.close(run)
    return removed


def _swept(run_card):
    """The run's record when its temp folders may go, else None: its retirement is complete, and the worktree its
    record names is gone from disk. settle() retires an archived or stopped run whatever its worktree, and such a
    run's agent can still be alive, so retirement alone is not enough; a record that names no worktree is never swept."""
    if not retirement_complete(run_card):
        return None
    rec = runs.load(run_card)
    tree = rec.get("worktree")
    return rec if isinstance(tree, str) and tree and not os.path.lexists(tree) else None


def _has_temps(directory, keep_scratch):
    """A look only, by path, so a pass with nothing to do takes no lock and says nothing."""
    scratch = directory / "scratch"
    if os.path.lexists(directory / "cache") or (scratch.is_symlink() and not keep_scratch):
        return True
    try:
        return not keep_scratch and any(not p.name.startswith("findings") for p in scratch.iterdir())
    except FileNotFoundError:
        return False
    except PermissionError:
        return True  # a scratch a tool locked: _temps unlocks it


def sweep(dry):
    """A retired run whose worktree is gone keeps no temp folders (issue #846): its cache (every role's TMPDIR and tool
    caches) goes whole, and of its scratch only the review's findings files stay; a debugger run keeps its whole
    scratch, where its root-cause.md, its repro.sh and what that script needs are. The rule is by state, so runs retired
    before this code are swept by the first pass. Checked again under the run's launch lock, as settle() does. A run
    with nothing to remove says nothing. True on a failure; one run's failure never stops the next."""
    failed = False
    for record in sorted(runs.runs_dir().glob("*/run.json")):
        run_card, directory = record.parent.name, record.parent
        try:
            rec = _swept(run_card)
            if rec is None or not _has_temps(directory, rec.get("role") == "debugger"):
                continue
            if dry:
                say(f"{run_card}: would remove the temp folders of the retired run")
                continue
            with run_card_lock(run_card):
                rec = _swept(run_card)
                if rec is not None and _temps(directory, rec.get("role") == "debugger"):
                    say(f"{run_card}: removed the temp folders of the retired run")
        except launcher.LaunchFailure:
            say(f"{run_card}: temp folders kept, a launch or recover holds the run")
        except (*FAILURES, RecursionError) as error:  # RecursionError: a very deep tree on Python 3.11
            say(f"{run_card}: temp folders kept, {error}")
            trace(error)
            failed = True
    return failed
```
   In `run_once` (the function that calls `settle`), directly after the line `failed = settle(dry) or failed`, add `failed = sweep(dry) or failed  # after settle: a run retired in this pass is swept in it`.
   In the module's top comment, after the paragraph that starts "A finished run whose worktree is already gone", add one paragraph: "A retired run whose worktree is gone keeps no temp folders (issue #846): sweep() removes the run folder's cache and, of its scratch, everything but the findings files (a debugger run keeps its whole scratch). Retirement alone is not enough: an archived or stopped run is retired while its worktree, and maybe its agent, still live."
4. `docs/muster/reference.md`, in the paragraph about `--role debugger` (it names "the run's `scratch` folder (`<data dir>/runs/<card>/scratch`)"), add at its end: "When a run is retired and its worktree is gone, cleanup removes the run's cache folder, and from its `scratch` folder everything but the files whose name starts with `findings`; a debugger run keeps its whole `scratch`."
5. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the lines you added (line length is the usual one: wrap, do not change the logic).

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py`

## Not in this plan

- No waiting time after retirement, no command for old folders, no cap per pass (the human's choices; the design says why).
- Nothing limits a live run's temp files.
- No call of `events.drain` from the sweep.
