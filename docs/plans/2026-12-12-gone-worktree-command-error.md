# Plan: a sandboxed command whose worktree is gone raises CommandError

**Goal:** When a run's worktree is gone, `sandbox.run` raises `core.CommandError`, as its own text promises. Today a Python `FileNotFoundError` goes out (issue 373). A command that did start and then hung must still say that it hung.

**Design:** `docs/decisions/2026-12-12-gone-worktree-command-error.md`

**Branch:** `fix/gone-worktree-command-error`

**Verify the whole feature:** the Verify command of Task 1. It runs the design's script, then the sandbox test file.

**Why our own code, and why so little:** The parts exist already: `core.CommandError` and `core.SECRET` in `engine/muster/core.py`, and `hung` in `engine/muster/sandbox.py`. Only one `try` is missing. No package can turn a Python error into muster's own error, so I did no research outside the repository.

- Chosen: catch `OSError` around the one `core.run` call in `sandbox.run`. It adds no dependency and no build change.
- Not chosen: check first that the folder exists. The folder can go away between the check and the start.
- Not chosen: remove `cwd=`. That brings back the fault that pull request 372 fixed.
- Not chosen: change `core.run`. The design forbids it.

**One `except`, two causes.** `core.run` can raise an `OSError` after the command started too. At a timeout it stops the command's process group (the command and what it started) with `os.killpg`. On macOS this raises `PermissionError` when only the dead shell is left in the group. I reproduced this with the real `os.killpg` and a stand-in for `srt`. So the new code must not say "did not start" for each `OSError`. Python keeps the timeout on the second error, as `error.__context__`. The new code reads it there and says `no answer in N s`, the text that `sandbox.hung` looks for.

**Records followed:**

- `docs/learnings.md`, section `muster: srt-start-folder (2026-12-06)`: why `cwd=` must stay.
- `docs/learnings.md`, the line that starts "core.run's timeout killed only the program it started": why the whole group is stopped.
- `docs/decisions/2026-12-08-verify-output-kept.md`: a page can show only the last line of an error.

## Task 1

**Raise CommandError from sandbox.run when the worktree is gone**

- **Exists because:** without it, a caller that catches only `core.CommandError` from `sandbox.run` misses a gone worktree, and a raw Python error goes out.
- **Model:** `haiku`
- **Files:** `engine/muster/sandbox.py` (the imports and the function `run`) and `engine/tests/test_role_sandbox.py`. Change no other file.
- **Interfaces:**
  - Takes from `engine/muster/core.py`: `core.run(argv, env=None, timeout=300, cwd=None)`, `core.CommandError(message)`, and `core.SECRET` (a compiled pattern for GitHub tokens). `sandbox.py` imports `core` already.
  - Gives the same `sandbox.run(command, cwd, contract, directory, name)`. An `OSError` from `core.run` now becomes a `core.CommandError`. Nothing else changes for its callers.
  - `sandbox.hung(error)` is in the same file. It finds `no answer in N s` at the end of the error's first line. Do not change it.
- **Pattern to follow:** the `raise CommandError(SECRET.sub("[redacted]", ...)) from None` lines in `core.run`. The text starts with `argv[:3]`. A page can show only the last line, so the detail comes last.

**Limits from the design:**

- Do not change `engine/muster/core.py`.
- Keep `cwd=str(cwd)` in the call.
- Keep each `except (core.CommandError, OSError)` in `engine/muster/adhoc.py` and `engine/muster/pipeline.py`.
- Put only the `core.run` call inside the `try`. `srt()`, `env()` and `core.save_json()` stay outside it, so an error from them does not change.

**Step 1: write the failing tests.** In `engine/tests/test_role_sandbox.py`, add this directly above `def test_run_writes_the_profile_and_calls_srt_with_bash_c`. The file already has the imports and `REAL_RUN`, which is the real `core.run`.

```python
@pytest.mark.parametrize("name, shown", [("gone", "gone"), ("gone-ghp_ABCDEF0123", "gone-[redacted]")])
def test_a_missing_worktree_is_a_command_error(tmp_path, monkeypatch, name, shown):
    monkeypatch.setattr(core, "run", REAL_RUN)  # Python enters the start folder itself, before srt starts (issue 373)
    with pytest.raises(core.CommandError) as e:
        sandbox.run("true", tmp_path / name, CONTRACT, tmp_path, "verify")
    assert str(e.value) == (f"/n/bin/srt --settings {tmp_path / 'verify.srt.json'}: operating system error\n"
                            f"[Errno 2] No such file or directory: '{tmp_path / shown}'")


def test_a_hung_command_whose_group_cannot_be_stopped_still_says_it_hung(tmp_path, monkeypatch):
    """macOS refuses to signal a group that holds only the dead shell. The command did start, so the error must say
    that it hung. The child holds the output open for 3 s, and the limit is 1 s."""
    srt = tmp_path / "srt"  # a stand-in: it only runs the command after "--"
    srt.write_text('#!/bin/sh\nwhile [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n')
    srt.chmod(0o755)

    def refused(group, signal):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(shutil, "which", lambda name: str(srt))
    monkeypatch.setattr(core.os, "killpg", refused)
    monkeypatch.setattr(core, "run", REAL_RUN)
    with core.limited(1), pytest.raises(core.CommandError) as e:
        sandbox.run("echo '1 failed'; sleep 3 &", tmp_path, CONTRACT, tmp_path, "verify")
    assert str(e.value) == f"{srt} --settings {tmp_path / 'verify.srt.json'}: no answer in 1 s"
    assert sandbox.hung(e.value) == "no answer in 1 s"
```

Keep two empty lines between the last new test and the next one. Then run `bash scripts/test-engine.sh tests/test_role_sandbox.py` from the worktree root. Three cases must fail: the two missing-worktree cases with `FileNotFoundError`, and the hung case with `PermissionError`.

**Step 2: make the change.** In `engine/muster/sandbox.py`, add `import subprocess` directly below `import shutil`. Then, at the end of `run`, replace this:

```python
    return core.run([srt(), "--settings", str(path), "--",
                     "bash", "-c", f"cd {shlex.quote(str(cwd))} && {command}"], env=env(directory, cwd), cwd=str(cwd))
```

with this:

```python
    argv = [srt(), "--settings", str(path), "--", "bash", "-c", f"cd {shlex.quote(str(cwd))} && {command}"]
    clean = env(directory, cwd)
    try:
        return core.run(argv, env=clean, cwd=str(cwd))
    except OSError as error:
        # The worktree is gone, so Python cannot enter it and no program starts (issue 373). Or the command hung and
        # core.run could not stop its group (macOS: PermissionError when only the dead shell is left in it). Then the
        # timeout is the error's __context__, and `hung` must still find "no answer in N s".
        late = error.__context__
        text = (f"no answer in {late.timeout} s" if isinstance(late, subprocess.TimeoutExpired)
                else f"operating system error\n{error}")
        raise core.CommandError(core.SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: {text}")) from None
```

Change nothing else in `run`. Its text, "Raises CommandError as core.run does", is now true.

Do not write "did not start" in the error: this `except` also gets errors from after the start. The hung error carries no output. `core.run` also gives none when a child that left the group holds the output open.

**Step 3: check.** Run `(cd engine && .venv/bin/ruff check muster tests)`. It must print `All checks passed!`. Then run the Verify command below. Its first part takes the script out of the design file and runs it. The script prints `BUG: FileNotFoundError` and exits 1 before the change. It prints `OK: CommandError` after the change. The second part runs the test file, and all 35 tests must pass.

**Verify:** `awk '/^~~~~sh$/{f=1;next}/^~~~~$/{f=0}f' docs/decisions/2026-12-12-gone-worktree-command-error.md | bash && bash scripts/test-engine.sh tests/test_role_sandbox.py`
