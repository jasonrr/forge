# Root cause: jasonrr/forge#373

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: a sandboxed command whose worktree is gone (issue 373)

**The cause is in `sandbox.run`. Catch the error there, and raise `core.CommandError`.**

`repro.sh` uses a stand-in for `srt` (the sandbox program). The real `srt` does not change the result: the error comes before any program starts.

## What happens

1. `sandbox.run` passes the worktree to `core.run` as the start folder: `cwd=str(cwd)` (`engine/muster/sandbox.py:83-84`).
2. `core.run` gives it to `subprocess.Popen` (`engine/muster/core.py:223`).
3. Python goes into that folder before it starts the program. The folder is gone, so Python raises `FileNotFoundError`.
4. `core.run` makes a `CommandError` only for a timeout or a bad exit code. Here, no program started. So the Python error goes out unchanged.
5. `sandbox.run` does not catch it. But its own text promises "Raises CommandError as core.run does".

PR #372 (commit `76401ae`) added `cwd=`. Before that, only the `cd` inside bash went into the folder. The `cd` failed with exit code 1, and that became a `CommandError`. The `cd` is still there, but bash now never starts.

## Evidence

I ran the same script on full copies of the code:

| Code | Result when the worktree is gone |
|---|---|
| Just before PR #372 (`76401ae^`) | `CommandError`: `cd: ...: No such file or directory` |
| PR #372 (`76401ae`) | `FileNotFoundError` |
| This branch now | `FileNotFoundError` |
| This branch with the change below | `CommandError` |

In each run, a command in a folder 

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Issue 373: sandbox.run must raise core.CommandError when the worktree is gone.
# Exit 0: fixed. Exit 1: the bug is there. Exit 2: this script could not do its check.
# A stand-in replaces srt: it only runs the command after "--". The real srt cannot run inside another sandbox.
# ENGINE=<folder> checks another copy of engine/.
set -uo pipefail
engine="${ENGINE:-$PWD/engine}"
py="$PWD/engine/.venv/bin/python"
[ -x "$py" ] || py="$(command -v python3)" || { echo "no python"; exit 2; }
[ -f "$engine/muster/sandbox.py" ] || { echo "run this from the worktree root"; exit 2; }
tmp="$(mktemp -d "${TMPDIR:-/tmp}/repro373.XXXXXX")" || exit 2
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/srt" <<'SRT'
#!/bin/sh
while [ "$1" != "--" ]; do shift; done
shift
exec "$@"
SRT
chmod +x "$tmp/srt"
cd "$engine" || exit 2
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$engine" "$py" - "$tmp" <<'PY'
import sys
import traceback
from pathlib import Path

try:
    from muster import config, core, sandbox

    tmp = Path(sys.argv[1])
    config.settings["srt_bin"] = str(tmp / "srt")
    contract = {"reads": [], "writes": [], "locked": [], "network": [], "hidden": []}
    here = tmp / "here"
    here.mkdir()
    assert sandbox.run("echo ok", here, contract, tmp, "control") == "ok\n"
    print("control: a worktree that exists: ok")
except Exception:
    traceback.print_exc()
    sys.exit(2)

try:
    sandbox.run("echo ok", tmp / "gone", contract, tmp, "gone")
except core.CommandError as error:
    print(f"OK: CommandError: {error}")
    sys.exit(0)
except OSError as error:
    traceback.print_exc()
    print(f"BUG: {type(error).__name__}, not CommandError; filename={error.filename}")
    sys.exit(1)
print("sandbox.run raised nothing")
sys.exit(1)
PY
~~~~

## A note from the run's orchestrator

Catch `OSError` only around the `core.run` call in `sandbox.run` (`engine/muster/sandbox.py`). Raise `core.CommandError` there. Pass the message through `core.SECRET.sub`, as `core.run` does. Do not change `core.run`. Keep `cwd=`. Keep the `OSError` catches in the callers. Add a test in `engine/tests/test_role_sandbox.py` that uses a missing folder and the real `core.run`.

## Deviations

- T1 commit d6facc9 — deviation: none — not fixed: none
