# Root cause: jasonrr/forge#442

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: `why` is a table lookup that never reads the checks (#442)

The script shows the bug fully. It calls the real `status.entry()` with a real build request and a real
`runs/t_c1/checks.json` reading. Only `states.check()` is stubbed, to place the run at `recommended`, actor `human`.

## Cause

`why` for a run comes from one fixed table. Nothing on its path reads the check reading.

- `engine/muster/status.py:73`: `why = states.why(got[0], actor)`. It passes only the state and the actor.
- `engine/muster/states.py:331-333`: `why(state, actor)` returns `WHY.get((state, actor))`. It has no request
  and no reading.
- `engine/muster/states.py:318`: `("recommended", "human"): "reviewed: the merge is your decision"`. This is a
  fixed string, so a failed check or running checks cannot show.

The PR that added `why` (#440, `6f5cac7`) built it this way. Design point 4 in
`docs/decisions/2026-12-08-one-answer-who-must-act.md:25` says status prints the reading "on the request and in the
run's `why`". Only the "on the request" half was built.

## Evidence

- `engine/muster/progress.py:301-305`: `told()` reads `c = decisions.checks_of(req)` for the run's open or answered
  build request. When `result` is not `None` and not `passed`, it adds `" · checks running"` or `" · <result>"`.
  This gives `text`. `why` has no such step.
- `engine/muster/decisions.py:387-392`: `checks_of(req)` gives the reading only when its `head` is the request's
  head. So the head rule already lives i

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exits non-zero while a reviewed run's `why` does not carry its check reading (#442).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$PWD"
cd "$root/engine"
py="${HERMES_PYTHON:-$root/engine/.venv/bin/python}"
export PYTHONDONTWRITEBYTECODE=1
# pytest walks the parents of a test file, and a run's own folder may be unreadable: run a copy from a temp folder.
tmp="$(mktemp -d "${TMPDIR:-/tmp}/repro442.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
cp "$here/test_why_checks.py" "$tmp/"
env -u MUSTER_PANE PYTHONPATH="$root/engine" "$py" -m pytest -q -p no:cacheprovider -p tests.conftest \
  --rootdir "$tmp" "$tmp/test_why_checks.py"
~~~~

## A note from the run's orchestrator

Put the 'request + checks reading -> tail' step in one helper that progress.told() and the why path both call; do not copy the words into states.WHY. Add the tail on both ('recommended','human') and ('recommended','engine'), and keep the '(read HH:MM)' part so why and text agree. Update engine/tests/test_status.py:355-358 and docs/muster/reference.md:605.

## Deviations

- T1 commit 22fd757 — deviation: none — not fixed: none
- T2 commit 3cf1b3e — deviation: none — not fixed: none
