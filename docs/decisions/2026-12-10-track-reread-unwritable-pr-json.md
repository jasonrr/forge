# Root cause: jasonrr/forge#460

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not fill a disk. It makes the run folder read-only, so the save fails with PermissionError. ENOSPC (disk full) is an OSError too and fails at the same line.

# Root cause: `track.reread` saves `pr.json` with no OSError guard

Decision: the issue is real. The fix belongs in `track.reread` only, as the ruling says: wrap the save in `try/except OSError` and log.

## The cause

`engine/muster/track.py:402-406`:

    def reread(card):
        path = runs.run_dir(card) / "pr.json"
        if path.exists():
            core.save_json(path, {**pr_of(card), "at": 0, "tried": 0})

`core.save_json` (`engine/muster/core.py:375-383`) opens `pr.json.tmp`, writes, fsyncs and renames. On a full disk or an unwritable folder, it raises OSError. `reread` does not catch it. So the error goes up to each caller.

The working pattern is 30 lines below, in the same file. `read_pr` guards the same kind of save (`track.py:438-441`):

    try:
        core.save_json(path, {**saved, "tried": now})
    except OSError as error:
        core.log("track", f"{card}: pull request try not saved: {error}")

`reread` is the only `save_json` of `pr.json` without this guard.

## Where it hurts (the two callers)

1. `decisions.obsolete`, `engine/muster/decisions.py:391-394`. A Full access build whose pull request is refused (closed, moved, draft) calls `track.reread`. All other I/O in `obsolete` is guarded (lines 372-378, 388-390, 396-399). This one is not. So `obsolete` raises instead of returning 

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Issue #460: track.reread raises when runs/<card>/pr.json cannot be written.
# Run from the worktree root. Exits 1 while the bug is there, 0 when it is fixed.
# A full disk cannot be made here. A read-only run folder stands in for it:
# core.save_json then fails at open(pr.json.tmp, "w") with PermissionError, an OSError, as ENOSPC would.
set -u
cd "$(git rev-parse --show-toplevel)/engine" || exit 2
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
WORK="$(mktemp -d "${TMPDIR:-/tmp}/repro460.XXXXXX")"
trap 'chmod -R u+w "$WORK" 2>/dev/null; rm -rf "$WORK"' EXIT
export MUSTER_HOME="$WORK/home"

"$PY" -I - "$WORK" <<'EOF'
import json, os, sys
sys.path.insert(0, os.getcwd())
from pathlib import Path
from muster import core, decisions, runs, track

work = Path(sys.argv[1])
runs.run_dir = lambda card: work / "runs" / card        # a data folder of our own
core.log_path = lambda name: work / "logs" / f"{name}.log"
card = "c1"
run_folder = runs.run_dir(card)
run_folder.mkdir(parents=True)
(run_folder / "pr.json").write_text(json.dumps({"at": 5, "state": "ready", "number": 1}))
os.chmod(run_folder, 0o555)                              # the save cannot write: the stand-in for a full disk

bad = 0

# 1. track.reread itself
try:
    track.reread(card)
    print("ok   track.reread: no raise")
except OSError as e:
    bad += 1
    print(f"FAIL track.reread raised {e!r}")

# 2. decisions.obsolete for a Full access build whose pull request is closed (the path at decisions.py:391-394)
decisions.view = lambda url, fields, env=None, timeout=None: {
    "state": "CLOSED", "headRefName": "b", "baseRefName": "main", "isCrossRepository": False,
    "isDraft": False, "headRefOid": "abc"}
decisions.skipped_pipeline = lambda c: None
req = {"id": "r1", "kind": "build", "run_card": card, "pr": "https://github.com/o/r/pull/1", "head": "abc",
       "run": {"repo": "o/r", "branch": "b", "base": "main", "kind": "full-access"}}
try:
    why = decisions.obsolete(req)
    print(f"ok   decisions.obsolete: returned {why!r}")
except OSError as e:
    bad += 1
    print(f"FAIL decisions.obsolete raised {e!r} (the inbox sweep logs it and skips the stale move)")

sys.exit(1 if bad else 0)
EOF
~~~~

## Deviations

- T1 commit ad1f2dc — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 3fa8cfa — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
