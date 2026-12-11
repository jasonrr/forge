# Plan: ask git before ending terminals for removal (#255)

**Goal:** cleanup reads what git says about a worktree before it does anything to it. A worktree git keeps locked is kept, with nothing backed up and no terminal ended. A clean checkout that git would refuse for its submodules is kept when the removal does not use `--force`. A worktree whose folder a person deleted (git lists it as `prunable`) counts as gone. A removal that fails after a backup does not make a second backup of the same checkout.

**Design:** `docs/decisions/2026-12-11-ask-git-before-ending-terminals-for-removal.md`

**Branch:** `fix/ask-git-before-ending-terminals-for-removal`

**Verify the whole feature (from the worktree root, about 3 min):**
`bash scripts/test-engine.sh tests/test_multiplexers.py tests/test_herdr_core.py tests/test_orca.py tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_cleanup_orca.py tests/test_state_walk.py tests/test_fail_forever_walk.py tests/test_tries.py tests/test_launch.py tests/test_launch_orca.py tests/test_launch_herdr_core.py tests/test_no_duplicate_tests.py && (cd engine && .venv/bin/ruff check muster tests)`

## Why this shape (build or reuse)

- **Does it need to exist?** Yes. Today cleanup ends a run's terminals and then learns from git's last step that git refuses (locked, submodules). A deleted folder fails the check on every pass. A failed removal writes a new, identical backup each quiet window.
- **What exists already:** git's own `git worktree list --porcelain` already prints `locked [<reason>]` and `prunable <reason>`. `engine/muster/multiplexers/__init__.py` `git_worktrees` reads that listing and drops those two lines. Checked with the installed git 2.54: a locked worktree prints `locked` (or `locked <reason>`); a deleted folder prints `prunable gitdir file points to non-existent location`; a locked worktree whose folder is gone stays `locked`, not `prunable`. `preserve()` already writes a `manifest.json` with the checkout's ids and the bundle's sha256, which is enough to find an earlier identical backup.
- **Submodules: git's own rule, not `.gitmodules`.** The design's note says "a worktree with `.gitmodules`". Read literally, that keeps every clean finished worktree whose repo has submodules for ever: git 2.54 removes such a worktree without `--force` when its submodules were never initialised (the default in a new worktree), and also when there is a `.gitmodules` and no submodule at all. Probed with real git 2.54: `git worktree remove` exits 0 in both cases. It refuses (`fatal: working trees containing submodules cannot be moved or removed`, exit 128) only when a submodule is checked out, or after `git submodule deinit`, which leaves `modules/` in the worktree's git dir. That is git's `validate_no_submodules` (`builtin/worktree.c`): a `modules` folder in the worktree's git dir, or a gitlink (mode 160000) in the index whose folder has a `.git`. Task 4 asks exactly those two facts, so it keeps every worktree git would refuse and no other. `--force` (one) skips the check; probed: exit 0.
- **Options:** (1) read the two lines git already prints, ask the two submodule facts with `git ls-files --stage` and `git rev-parse --absolute-git-dir`, and compare a new snapshot with the earlier manifests: about 70 lines of code, no new dependency. (2) a Python git library (GitPython, pygit2): a new dependency and a lockfile change, and neither gives a fact git's porcelain does not. (3) `git worktree prune`, git's native fix for a `prunable` entry: it writes to the clone's git dir, and the design says that is the human's call. (4) a dry run of `git worktree remove`: git has none. Choice: option 1. It owns the least code and changes no build, runtime or dependency.
- **Prototype:** the plan's code was applied to a copy of `engine/`. The whole-feature command above passed: 638 tests, ruff clean.

**Followed:**
- `docs/learnings.md`: "Removing a worktree without checking the pane's agent state yourself" (check before `worktree remove`); "muster: undoable cleanup" (backups built from git ids, read back before trust); "muster: finished runs with a vanished worktree (issue #33)" (reconcile by path); "A test fake that keys a resource globally…" and "read the real … JSON before writing a fake" (the fakes print git's real lines, checked with git 2.54).
- `docs/decisions/2026-11-19-herdr-core-host.md` (herdr-core lists worktrees through git), `docs/decisions/2026-12-11-a-failure-that-repeats-tells-the-human.md` (#498: cleanup's removal tells at its first failure; this plan leaves that row as it is).

The engine's tests run from `engine/` through `scripts/test-engine.sh`. It picks `engine/.venv/bin/python` when no Hermes Python is there.

## Task 1

**git's listing keeps its `locked` and `prunable` lines**

**Exists because:** `git_worktrees` drops git's `locked` and `prunable` lines, so no later code can know that git will refuse a worktree or that its folder is gone.

**Model:** `haiku`

**Files:**
- `engine/muster/multiplexers/__init__.py` (`git_worktrees`, near line 91)
- `engine/tests/test_multiplexers.py`
- `engine/tests/test_herdr_core.py` (`test_worktrees_are_open_at_their_path`, near line 46)

**Interface it gives:** every entry `git_worktrees(clone)` returns has two new keys. `"locked"`: `None` when git prints no `locked` line; else the reason text after `locked `, or `""` when git gives no reason. `"prunable"`: `None` when git prints no `prunable` line; else the reason text. herdr-core's and Orca's `worktrees()` copy these keys, because they build on `git_worktrees`. Later tasks read them with `is not None`.

**Steps, test first:**

1. In `engine/tests/test_multiplexers.py`, change the expected list in `test_git_worktrees_reads_the_porcelain_main_first_unlinked_with_short_branches` to:

```python
    assert multiplexers.git_worktrees("/c") == [
        {"path": "/c", "branch": "main", "locked": None, "prunable": None, "is_linked_worktree": False},
        {"path": "/w/x", "branch": "fix/x", "locked": None, "prunable": None, "is_linked_worktree": True},
        {"path": "/w/d", "branch": None, "locked": None, "prunable": None, "is_linked_worktree": True}]
```

   Add this test right after it:

```python
def test_git_worktrees_keeps_gits_locked_and_prunable_lines(monkeypatch):
    """Real git 2.54's lines: `locked` alone, `locked <reason>`, and `prunable <reason>` for a folder deleted by hand."""
    porcelain = ("worktree /c\nHEAD a\nbranch refs/heads/main\n\n"
                 "worktree /w/a\nHEAD a\nbranch refs/heads/a\nlocked\n\n"
                 "worktree /w/b\nHEAD a\nbranch refs/heads/b\nlocked held by me\n\n"
                 "worktree /w/d\nHEAD a\nbranch refs/heads/d\nprunable gitdir file points to non-existent location\n")
    monkeypatch.setattr(multiplexers.core, "run", lambda argv: porcelain)
    found = {w["path"]: (w["locked"], w["prunable"]) for w in multiplexers.git_worktrees("/c")}
    assert found == {"/c": (None, None), "/w/a": ("", None), "/w/b": ("held by me", None),
                     "/w/d": (None, "gitdir file points to non-existent location")}
```

2. In `engine/tests/test_herdr_core.py`, `test_worktrees_are_open_at_their_path`, change the first assert to:

```python
    assert found[p] == {"path": p, "branch": "b", "open_workspace_id": p, "is_linked_worktree": True,
                        "locked": None, "prunable": None}
```

3. Run the Verify command. The new test and the two changed asserts fail.

4. In `engine/muster/multiplexers/__init__.py`, `git_worktrees`: make the new entry `{"path": line[len("worktree "):], "branch": None, "locked": None, "prunable": None}`, and add this branch right after the `branch ` branch:

```python
        elif line.split(" ", 1)[0] in ("locked", "prunable") and entry:
            word, _, reason = line.partition(" ")
            entry[word] = reason  # "" when git gives no reason: still locked or prunable
```

   Change the docstring's entry list to `[{"path", "branch", "locked", "prunable", "is_linked_worktree"}]` and add one sentence: `locked` and `prunable` are git's reason text ("" for none given), or None when git prints no such line.

5. Run the Verify command. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_multiplexers.py tests/test_herdr_core.py tests/test_orca.py`

## Task 2

**Cleanup asks git about herdr's worktrees by real path, and treats a prunable worktree as gone**

**Exists because:** a worktree folder a person deleted stays in git's listing as `prunable`, so cleanup's check runs `git -C <missing folder>` and fails on every pass, and `vanished()` never retires the run ("still exists"). herdr's own listing has no git facts at all, so they must be joined in, and a join by exact path string would silently lose them for a symlinked or trailing-slash spelling.

**Model:** `sonnet`

**Files:**
- `engine/muster/cleanup.py` (`listed`, near line 196, and a new `with_facts` below it)
- `engine/tests/fake_herdr.py` (`World.git`)
- `engine/tests/fake_orca.py` (`OrcaWorld.git`)
- `engine/tests/test_cleanup.py` (`World.__init__`, `World.run`, new tests at the end)
- `engine/tests/test_cleanup_herdr_core.py` (a new test at the end)

**Interface it takes:** from Task 1, each entry of `multiplexers.git_worktrees(clone)` has `"locked"` and `"prunable"`: `None`, or git's reason text (`""` for none given). herdr-core's and Orca's `worktrees()` entries carry them. herdr's `worktrees()` (`herdr worktree list`) does not.

**Interface it gives:**
- `cleanup.listed(clone, multiplexer)` returns linked worktrees that each carry `"locked"` and `"prunable"`, and leaves out every entry whose `"prunable"` is not `None`. `find()`, `targets()` and `vanished()` all use `listed()`, so a prunable worktree is gone for each of them.
- An entry from a listing without git's facts (herdr's) is joined to git's entry by `os.path.realpath` of both paths; its own `"path"` stays as the multiplexer spelled it. An entry git does not list gets `"unlisted": True` (and `"locked"`/`"prunable"` `None`). Task 3 keeps an `unlisted` worktree, so no lost match turns the lock check off.
- `tests/test_cleanup.py` `World` gets `self.locked = None` (git's lock reason; `""` for none given) and `self.prunable = False`, and answers `git -C <clone> worktree list --porcelain` with them.
- `tests/fake_herdr.py` `World.git` answers `worktree list --porcelain` for every fake that builds on it (herdr, Orca, herdr-core). A fake worktree dict may hold `"locked"` (a reason string; `""` for none) and `"prunable"` (truthy).

Cleanup never runs `git worktree prune`: it writes the clone's git dir, and the design leaves that to the human.

**Steps, test first:**

1. Fakes first, so the suite can ask git. In `engine/tests/fake_orca.py`, delete the `if args == ["worktree", "list", "--porcelain"]:` block at the top of `OrcaWorld.git` (six lines, ending `return out`). In `engine/tests/fake_herdr.py`, put this at the top of `World.git`, right after `wt = self.worktrees.get(where)`:

```python
        if args == ["worktree", "list", "--porcelain"]:  # git's lines: `locked [<reason>]`, `prunable <reason>`
            out = f"worktree {where}\nHEAD sha\nbranch refs/heads/main\n\n"
            for p, w in self.worktrees.items():
                if w["clone"] == where:
                    out += f"worktree {p}\nHEAD sha\nbranch refs/heads/{w['branch']}\n"
                    if w.get("locked") is not None:
                        out += f"locked {w['locked']}".rstrip() + "\n"
                    if w.get("prunable"):
                        out += "prunable gitdir file points to non-existent location\n"
                    out += "\n"
            return out
```

2. In `engine/tests/test_cleanup.py`, `World.__init__`, right after the `self.real_git = False` line, add:

```python
        self.locked = None  # git's `locked` reason for the worktree ("" for none given); None: not locked
        self.prunable = False  # git lists the worktree as `prunable`: its folder was deleted by hand
```

   In `World.run`, right after the `if argv[0] == "git" and self.real_git:` block (it ends `return done.stdout`) and before `if argv[0] == "git" and argv[1] == "-C":`, add:

```python
        if argv[0] == "git" and argv[3:] == ["worktree", "list", "--porcelain"]:  # git's own listing of the clone
            assert argv[2] == str(self.clone), argv
            out = f"worktree {self.clone}\nHEAD {self.head_sha}\nbranch refs/heads/main\n\n"
            if not self.removed:
                out += f"worktree {self.path}\nHEAD {self.head_sha}\nbranch refs/heads/{self.listed_branch}\n"
                if self.locked is not None:
                    out += f"locked {self.locked}".rstrip() + "\n"
                if self.prunable:
                    out += "prunable gitdir file points to non-existent location\n"
                out += "\n"
            return out
```

3. Append these tests to the end of `engine/tests/test_cleanup.py` (the first is `test_a_folder_deleted_by_hand_is_handled_once` from the design's repro, on this file's own fixtures):

```python
# git's own facts about a worktree (#255) ----------------------------------------------------------------------------

def test_a_folder_deleted_by_hand_is_handled_once(world, capsys):
    """git still lists a worktree whose folder is gone (`prunable`): it is gone, so no pass fails its check on it."""
    finished_with_work(world)
    shutil.rmtree(world.path)
    main([])
    capsys.readouterr()
    codes = [tick(world, 30) for _ in range(3)]
    again = [line for line in capsys.readouterr().out.splitlines() if world.path in line or "check failed" in line]
    assert codes == [0, 0, 0] and again == []
    assert removes(world) == []


def test_a_done_run_whose_folder_git_lists_as_prunable_is_retired(world):
    run_card = vanished(world)
    world.removed, world.prunable = False, True  # herdr still lists it; git says its folder is gone
    assert main([]) == 0
    assert world.cards[run_card]["status"] == "archived" and removes(world) == []


def test_git_facts_join_the_multiplexers_entries_by_real_path(tmp_path, monkeypatch):
    """herdr may spell a path git lists another way (a symlink, a trailing slash); a path git does not list is
    `unlisted`, never silently unlocked."""
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    porcelain = (f"worktree {tmp_path}\nHEAD a\nbranch refs/heads/main\n\n"
                 f"worktree {real}\nHEAD a\nbranch refs/heads/b\nlocked held\n\n")
    monkeypatch.setattr(core, "run", lambda argv: porcelain)

    class Herdr:
        @staticmethod
        def worktrees(clone):
            return [{"path": f"{tmp_path}/link/", "branch": "b", "is_linked_worktree": True},
                    {"path": "/not/listed/by/git", "branch": "c", "is_linked_worktree": True}]
    found = [(w["path"], w["locked"], w["prunable"], w.get("unlisted")) for w in cleanup.listed(tmp_path, Herdr)]
    assert found == [(f"{tmp_path}/link/", "held", None, None), ("/not/listed/by/git", None, None, True)]
```

   Append this test to the end of `engine/tests/test_cleanup_herdr_core.py`:

```python
def test_a_worktree_git_lists_as_prunable_is_not_checked(world, capsys):
    world.inner.worktrees[world.path]["prunable"] = True  # its folder was deleted by hand
    window(world)
    out = capsys.readouterr().out
    assert removes(world) == [] and "check failed" not in out and world.path not in out
```

4. Run the Verify command. The four new tests fail; every other test passes.

5. In `engine/muster/cleanup.py`, replace `listed` with the code below (`os` and `multiplexers` are already imported there):

```python
FACTS = ("locked", "prunable")  # what git's own listing says of a worktree (multiplexers.git_worktrees)


def listed(clone, multiplexer):
    """The multiplexer's linked worktrees of the clone, each with git's `locked` and `prunable` facts, asked of git
    when the multiplexer's own listing lacks them (herdr's). A prunable entry, a folder deleted by hand that git still
    lists, is gone: it is left out. Cleanup never runs `git worktree prune`: it writes the clone's git dir."""
    found = [w for w in multiplexer.worktrees(clone) if w.get("is_linked_worktree")]
    if any(not all(k in w for k in FACTS) for w in found):
        said = {os.path.realpath(w["path"]): w for w in multiplexers.git_worktrees(clone)}
        found = [w if all(k in w for k in FACTS) else with_facts(w, said) for w in found]
    return [w for w in found if w.get("prunable") is None]


def with_facts(wt, said):
    """The multiplexer's entry with git's facts, matched by real path: a symlinked or trailing-slash spelling names the
    same folder. An entry git does not list is `unlisted`: its facts are unknown, so its check keeps it."""
    path = wt.get("path")
    mine = said.get(os.path.realpath(path)) if isinstance(path, str) and path else None
    if mine is None:
        return {**wt, "locked": None, "prunable": None, "unlisted": True}
    return {**wt, **{k: mine[k] for k in FACTS}}
```

6. Run the Verify command. It passes. `tests/test_state_walk.py` and the launch tests are in it because they use the fakes changed in step 1.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_cleanup_orca.py tests/test_state_walk.py tests/test_fail_forever_walk.py tests/test_orca.py tests/test_herdr_core.py tests/test_launch.py tests/test_launch_orca.py tests/test_launch_herdr_core.py`

## Task 3

**A locked or unlisted worktree is kept before any backup, terminal end or git command in its folder**

**Exists because:** for a worktree git keeps locked, cleanup backs it up and ends its terminals, and only then does `git worktree remove` refuse (`fatal: cannot remove a locked working tree`, exit 128, even with one `--force`). And for a locked issue worktree whose folder is gone, `targets()` runs `git -C <missing folder> rev-parse --absolute-git-dir` (git: exit 128, "cannot change to") before any check, so every pass prints "check failed" and fails.

**Model:** `sonnet`

**Files:**
- `engine/muster/cleanup.py` (`coding_target`, its inner `check`, near line 1018; `targets`, the issue-worktree loop near line 1073)
- `engine/tests/test_cleanup.py` (new tests and a `backups()` helper at the end)
- `engine/tests/test_cleanup_herdr_core.py` (a new test at the end)

**Interface it takes:** from Task 2, every entry `listed()` and `find(clone, path, multiplexer)` return has `"locked"`: `None`, or git's lock reason (`""` for none given). An entry git does not list has `"unlisted": True`. `tests/test_cleanup.py` `World` has `self.locked` (git's lock reason; `None`: not locked), and its git listing prints it. The herdr-core fake prints `locked <reason>` for a worktree dict with a `"locked"` key. In `targets()`, `discover` is the configured multiplexer whose listing gave `wt`, and `coding_target(name, repo, clone, path, multiplexer=...)` with no `link` makes an issue target (its check reads the card through `intake_link`).

**Interface it gives:**
- `check(now)` of a coding target raises, before it reads anything else, `NotReady("git does not list <path> as a worktree of <clone>, so cleanup cannot ask git about it")` for an `unlisted` entry, and `NotReady("git has the worktree locked (<reason>); run `git worktree unlock` on it to let cleanup remove it")` (no parenthesis when git gives no reason) for a locked one. `step()` then keeps the worktree and drops its quiet clock, and `overdue()` warns the human a day after the run's work resolved, as for any other `NotReady`.
- `targets()` runs no git command in the folder of an issue worktree that is locked or unlisted and whose folder is gone. It claims the path and adds a coding target for it, so its check gives the reason above and the pass does not fail.
- A helper `backups()` in `tests/test_cleanup.py` lists the finished backup folders. Task 5 uses it.

**Steps, test first:**

1. Append to the end of `engine/tests/test_cleanup.py`:

```python
def backups():
    root = cleanup.backups_dir()
    return [b for b in root.iterdir() if not b.name.startswith(".")] if root.exists() else []


def test_a_worktree_git_has_locked_is_kept_and_says_why(world, capsys):
    world.locked = "held"
    window(world)
    assert removes(world) == [] and "git has the worktree locked (held)" in capsys.readouterr().out


def test_finished_work_in_a_locked_worktree_is_not_backed_up(world, capsys):
    finished_with_work(world)
    git(world.clone, "worktree", "lock", world.path)  # real git: `locked` with no reason
    window(world)
    assert removes(world) == [] and backups() == []
    assert "git has the worktree locked;" in capsys.readouterr().out


def test_a_locked_issue_worktree_whose_folder_is_gone_never_fails_its_check(world, monkeypatch, capsys):
    """git lists a locked worktree whose folder is gone as `locked`, never `prunable` (git 2.54): no git command may
    run in the missing folder, and every pass keeps it with the lock as the reason."""
    world.locked = ""
    assert not os.path.exists(world.path)
    run = world.run

    def gone(argv, env=None, timeout=300):
        if argv[:3] == ["git", "-C", world.path]:
            raise core.CommandError(f"git -C {world.path}: exit 128\nfatal: cannot change to '{world.path}'")
        return run(argv, env, timeout)
    monkeypatch.setattr(core, "run", gone)
    codes = [main([])] + [tick(world, 30) for _ in range(3)]
    out = capsys.readouterr().out
    assert codes == [0, 0, 0, 0] and "check failed" not in out and removes(world) == []
    assert "git has the worktree locked;" in out


def test_a_worktree_git_does_not_list_is_kept_and_says_why(world, monkeypatch, capsys):
    run = world.run

    def unlisted(argv, env=None, timeout=300):
        if argv[3:] == ["worktree", "list", "--porcelain"]:  # git lists only the main checkout
            return f"worktree {world.clone}\nHEAD a\nbranch refs/heads/main\n\n"
        return run(argv, env, timeout)
    monkeypatch.setattr(core, "run", unlisted)
    window(world)
    assert removes(world) == [] and f"git does not list {world.path}" in capsys.readouterr().out
```

   Append to the end of `engine/tests/test_cleanup_herdr_core.py` (this is `test_a_locked_worktree_keeps_its_terminals` from the design's repro; the fake's listing now also says `locked held`, as real git does):

```python
LOCKED = "fatal: cannot remove a locked working tree, lock reason: held\nuse 'remove -f -f' to override or unlock first"


def test_a_locked_worktree_keeps_its_terminals(world, capsys):
    """git refuses a locked worktree (git 2.54: exit 128, even with one --force): muster asks git's listing first."""
    world.inner.worktrees[world.path]["locked"] = "held"  # git's listing says `locked held`
    inner_git = world.inner.git

    def git(where, args):
        if args[:2] == ["worktree", "remove"]:
            raise core.CommandError(f"git worktree remove: exit 128\n{LOCKED}")
        return inner_git(where, args)
    world.inner.git = git
    window(world)
    assert world.path in world.inner.worktrees and removes(world) == []
    live = [t for t in world.inner.hc.values() if t["state"] == "live" and t["labels"].get("muster.path") == world.path]
    assert live, "muster ended the run's terminals before git refused the removal"
    assert "git has the worktree locked (held)" in capsys.readouterr().out
```

2. Run the Verify command. The five new tests fail.

3. In `engine/muster/cleanup.py`, `coding_target`, inner `check(now)`: right after `wt = find(clone, path, multiplexer)`, add:

```python
        if wt.get("unlisted"):  # git's facts are unknown: never back it up or end its terminals on a guess
            raise NotReady(f"git does not list {path} as a worktree of {clone}, so cleanup cannot ask git about it")
        reason = wt.get("locked")
        if reason is not None:  # git refuses to remove it: never back it up or end its terminals first
            raise NotReady(f"git has the worktree locked{f' ({reason})' if reason else ''}; "
                           f"run `git worktree unlock` on it to let cleanup remove it")
```

   It must come before `intake_link` and `coding`: a locked worktree's folder may be gone (git never marks a locked worktree prunable), and those run git in the folder.

4. In `targets()`, in the loop over `worktrees(repo, clone, discover)`, right after the `if not wt.get("path"):` block (it ends `continue`) and before `try:` / `card_file = Path(git(wt["path"], "rev-parse", "--absolute-git-dir")...`, add:

```python
            if (wt.get("locked") is not None or wt.get("unlisted")) and not os.path.isdir(wt["path"]):
                # Its folder is gone and git keeps it (locked) or does not list it, so no git command runs in it.
                # Its check says why it is kept, and tells the human when overdue: no pass fails on it (#255).
                paths.add(wt["path"])
                found.append(coding_target(f"{repo}#{branch[len(prefix):]}", repo, clone, wt["path"],
                                           multiplexer=discover))
                continue
```

5. Run the Verify command. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_cleanup_orca.py`

## Task 4

**A checkout git would refuse for its submodules is kept when the removal does not use `--force`**

**Exists because:** git 2.54 refuses to remove a worktree with a checked-out submodule, or with `modules/` left in its git dir, unless `--force` is given (`fatal: working trees containing submodules cannot be moved or removed`, exit 128). Cleanup learns that only after it has deleted the scaffolding copies and ended the terminals. A plain `.gitmodules` test is wrong: git removes a worktree whose submodules were never initialised (exit 0, probed), so such a check would keep every clean finished worktree of a repo with submodules for ever.

**Model:** `sonnet`

**Files:**
- `engine/muster/cleanup.py` (a new `submodules` above `unpreservable`, near line 312; `coding_target`, its inner `check`)
- `engine/tests/test_cleanup.py` (`World.run`'s fake git, and new tests at the end)
- `engine/tests/test_state_walk.py` (its `run_` fake near line 915)

**Interface it takes:** `coding_target`'s `check(now)` sets `keep[0]` (True: `preserve()` backs the checkout up and `remove_argv(..., True)` removes it with `--force`), `copies` and `retire` from `coding(...)`, which also returns `warning` and `gate`. When `gate` and `warning` are `None`, the retire reason is empty and `keep[0]` is False, the next quiet window removes the checkout without `--force`. `git(path, *args)` in `cleanup.py` runs `git -C path` and returns its output. Each fake already answers `git -C <path> rev-parse --absolute-git-dir` with the worktree's git dir. `real_checkouts`, `put`, `git`, `ME` and `removes` in `tests/test_cleanup.py` build and drive a real checkout with untracked scaffolding copies (`AGENTS.md` among them), and `world.removed` turns True when real git removed it.

**Interface it gives:** `cleanup.submodules(path)` returns why git would refuse the removal without `--force`, or `None`, by git's own rule (`validate_no_submodules` in git's `builtin/worktree.c`): `"submodule <name> is checked out"` for a gitlink (mode `160000` in `git ls-files --stage -z`) whose folder has a `.git`; else `"its git dir holds submodules (<git dir>/modules)"` when that folder exists. `check(now)` raises `NotReady("git removes the checkout only with --force: <why>; cleanup forces only a checkout it has backed up")` when the target would be removed without `--force` and `submodules(path)` gives a reason. A worktree with a warning, a gate or a retirement keeps that message instead. The forced path (`keep[0]`) is unchanged: with one `--force`, git removes a checkout with submodules (probed: exit 0). A `.gitmodules` file alone keeps nothing.

**Steps, test first:**

1. In `engine/tests/test_cleanup.py`, `World.run`, in the `if argv[0] == "git" and argv[1] == "-C":` block, right after the `ls-files -v -z` answer (`return ""  # no index flags; real-git tests cover them`), add:

```python
            if argv[3:] == ["ls-files", "--stage", "-z"]:
                return ""  # no submodules; real-git tests cover them
```

   In `engine/tests/test_state_walk.py`, in `run_`, right after the `ls-files -v -z` answer (`return ""  # no index flags (skip-worktree, assume-unchanged)`), add:

```python
        if argv[:1] == ["git"] and argv[3:] == ["ls-files", "--stage", "-z"]:
            return ""  # no submodules
```

   Append to the end of `engine/tests/test_cleanup.py`:

```python
def submodule(world, sub="x"):
    """Commit a real submodule `sub` into the run's clean checkout; HEAD stays the merged PR head."""
    origin = Path(world.path).parent / f"{sub}-origin"
    git(origin.parent, "init", "-q", str(origin))
    git(origin, *ME, "commit", "-q", "--allow-empty", "-m", "s")
    git(world.path, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(origin), sub)
    git(world.path, *ME, "commit", "-qm", "a submodule")
    world.head_sha = world.pulls[0]["head"]["sha"] = git(world.path, "rev-parse", "HEAD").strip()
    return origin


def test_a_clean_checkout_with_a_checked_out_submodule_is_kept_before_anything_is_deleted(world, capsys):
    real_checkouts(world)
    submodule(world)
    window(world)
    assert removes(world) == [] and Path(world.path, "AGENTS.md").exists()  # its scaffolding copies stay too
    assert "git removes the checkout only with --force: submodule x is checked out" in capsys.readouterr().out


def test_a_submodule_folder_left_in_the_git_dir_keeps_the_checkout(world, capsys):
    """git 2.54 still refuses after `git submodule deinit`: the worktree's git dir keeps `modules/`."""
    real_checkouts(world)
    submodule(world)
    git(world.path, "submodule", "deinit", "-q", "-f", "x")
    window(world)
    assert removes(world) == [] and "its git dir holds submodules" in capsys.readouterr().out


def test_a_clean_checkout_whose_submodules_were_never_initialised_is_removed(world):
    """A new worktree's submodules are not checked out: git 2.54 removes it without --force, so cleanup does too."""
    real_checkouts(world)
    origin = Path(world.path).parent / "x-origin"
    git(origin.parent, "init", "-q", str(origin))
    git(origin, *ME, "commit", "-q", "--allow-empty", "-m", "s")
    sha = git(origin, "rev-parse", "HEAD").strip()
    put(world.path, ".gitmodules", f'[submodule "x"]\n\tpath = x\n\turl = {origin}\n')
    git(world.path, "update-index", "--add", "--cacheinfo", f"160000,{sha},x")  # in the index, never checked out
    Path(world.path, "x").mkdir()  # the empty folder a new worktree has for a submodule not initialised
    git(world.path, "add", ".gitmodules")
    git(world.path, *ME, "commit", "-qm", "a submodule")
    world.head_sha = world.pulls[0]["head"]["sha"] = git(world.path, "rev-parse", "HEAD").strip()
    window(world)
    assert world.removed and len(removes(world)) == 1 and not os.path.exists(world.path)
```

2. Run the Verify command. The first two new tests fail: the fake runs the removal and real git refuses it, after the copies were deleted. The third passes before and after: it guards against a check that keeps a worktree git would remove.

3. In `engine/muster/cleanup.py`, add above `def unpreservable(path, rest):`:

```python
def submodules(path):
    """Why git refuses to remove this worktree without --force, or None. git 2.54 refuses (validate_no_submodules in
    builtin/worktree.c) when a submodule in the worktree's index is checked out (its folder has a `.git`), or when the
    worktree's own git dir has a `modules` folder. A `.gitmodules` file alone, or submodules never initialised, do not
    stop it."""
    for entry in git(path, "ls-files", "--stage", "-z").split("\0"):
        mode, _, name = entry.partition("\t")
        if mode.startswith("160000 ") and os.path.lexists(Path(path, name, ".git")):
            return f"submodule {name} is checked out"
    modules = Path(git(path, "rev-parse", "--absolute-git-dir").strip(), "modules")
    if modules.is_dir():
        return f"its git dir holds submodules ({modules})"
    return None
```

   The gitlink test comes first: `git submodule add` also makes `modules/`, and the checked-out submodule is the clearer reason.

   In `coding_target`, inner `check(now)`: after `retire[:] = [why] if why else []` and before `return fingerprint, warning, gate`, add:

```python
        if gate is None and warning is None and not why and not keep[0]:
            refused = submodules(path)
            if refused:  # git would refuse the removal only after remove() deleted copies and ended terminals
                raise NotReady(f"git removes the checkout only with --force: {refused}; cleanup forces only a "
                               f"checkout it has backed up")
```

   Being a `NotReady` from the check, it runs before `remove()` deletes any copy or ends any terminal, and `overdue()` tells the human a day after the work resolved.

4. Run the Verify command. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_cleanup_orca.py tests/test_state_walk.py tests/test_fail_forever_walk.py tests/test_tries.py`

## Task 5

**A removal that fails after a backup does not back up the same checkout again**

**Exists because:** for finished work, `remove()` calls `preserve()` before the removal; when the removal fails, the next quiet window calls `preserve()` again and writes a second, identical backup under `backups/cleanup/`, one more each window.

**Model:** `sonnet`

**Files:**
- `engine/muster/cleanup.py` (`preserve`, near line 351, and a new `earlier_backup` above it)
- `engine/tests/test_cleanup.py` (`test_cleanup_interrupted_after_the_backup_preserves_again_and_removes`, near line 1907, and new tests at the end)

**Interface it takes:** `preserve(link)` snapshots the checkout (`snapshot(path, tmp)` gives `ids`, a dict of git ids, and `untracked`, a list of paths), then writes `backups_dir()/<time>-<folder name>/` with `repo.bundle` and `manifest.json`. The manifest holds `worktree`, `branch`, `ids`, `untracked` and `bundle_sha256`. `remove()` prints `backed up to <path>` for the path `preserve()` returns. `cleanup.py` already imports `contextlib`, `hashlib`, `json` and `shutil`. In `tests/test_cleanup.py`: `finished_with_work(world)` makes finished work that `preserve()` backs up; `world.fail_on = {("herdr", "worktree", "remove")}` makes each removal fail; `window(world)` runs one quiet window; `put(root, rel, text)` writes a file; `backups()` (added near the end of the file by an earlier change) lists the finished backup folders.

**Interface it gives:** `preserve(link)` returns an earlier backup folder, and writes nothing new, when that backup's manifest names the same worktree and branch, holds the same `ids` and `untracked`, and its `repo.bundle` still matches `bundle_sha256`. Any change to the checkout gives new ids, so a new backup.

**Steps, test first:**

1. In `engine/tests/test_cleanup.py`, rename `test_cleanup_interrupted_after_the_backup_preserves_again_and_removes` to `test_cleanup_interrupted_after_the_backup_keeps_that_backup_and_removes`, and change its last line to:

```python
    assert world.removed and len(list(cleanup.backups_dir().iterdir())) == 1  # the checkout did not change
```

   Append to the end of the file (the first is `test_two_failing_passes_make_one_backup` from the design's repro):

```python
def test_two_failing_passes_make_one_backup(world):
    finished_with_work(world)  # finished work: preserve() backs it up, then removal with --force
    world.fail_on = {("herdr", "worktree", "remove")}
    window(world)
    assert len(backups()) == 1
    window(world)  # the next quiet window tries again, and fails again
    assert len(backups()) == 1


def test_a_checkout_that_changed_after_a_failed_removal_is_backed_up_again(world):
    finished_with_work(world)
    world.fail_on = {("herdr", "worktree", "remove")}
    window(world)
    put(world.path, "notes.txt", "more notes\n")
    window(world)
    assert len(backups()) == 2
```

   If `def backups():` is not yet in the file, add it first, above these tests:

```python
def backups():
    root = cleanup.backups_dir()
    return [b for b in root.iterdir() if not b.name.startswith(".")] if root.exists() else []
```

2. Run the Verify command. The renamed test and `test_two_failing_passes_make_one_backup` fail with 2 backups.

3. In `engine/muster/cleanup.py`, add above `def preserve(link):`:

```python
def earlier_backup(link, ids, untracked):
    """A finished backup of this checkout that holds exactly these ids, its bundle intact, or None. A removal that
    failed after preserve() tries again each quiet window: an unchanged checkout needs no second backup (#255)."""
    root, name = backups_dir(), Path(link["worktree"]).name
    if not root.is_dir():
        return None
    for folder in sorted(root.iterdir(), reverse=True):
        if folder.name.startswith(".") or not folder.name.endswith(f"-{name}"):
            continue
        with contextlib.suppress(OSError, ValueError, AttributeError):
            made = json.loads((folder / "manifest.json").read_text())
            if ((made.get("worktree"), made.get("branch"), made.get("ids"), made.get("untracked"))
                    == (link["worktree"], link["branch"], ids, untracked)
                    and hashlib.sha256((folder / "repo.bundle").read_bytes()).hexdigest() == made.get("bundle_sha256")):
                return folder
    return None
```

   In `preserve`, inside its `try:`, right after `ids, untracked = snapshot(path, tmp)`, add:

```python
        kept = earlier_backup(link, ids, untracked)
        if kept:
            shutil.rmtree(tmp)
            return kept
```

   Add one sentence to `preserve`'s docstring: an earlier backup that holds exactly this checkout is returned, and nothing new is written.

4. Run the Verify command. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_no_duplicate_tests.py`
