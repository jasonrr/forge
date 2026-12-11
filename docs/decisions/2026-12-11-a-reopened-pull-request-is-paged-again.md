# Root cause: jasonrr/forge#225

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: issue #225, a reopened pull request is not paged again

Decision: fix it in `engine/muster/adhoc.py` with two small changes that copy the revision path (`stall`). No new record.

## The cause

When the pull request closes, the idle page closes, but the "already paged" mark in `idle.json` stays.

1. `reconcile` opens the idle page once. Then it writes `"paged": true` into `idle.json`
   (`engine/muster/adhoc.py:366-368`). The mark stays for as long as the agent's state number (`seq`) stays the same.
2. The human closes the pull request. `end_wait` sees it. For a run with no role and no pipeline, it queues "ended" and
   "stop" (`engine/muster/adhoc.py:124-130`).
3. `deliver` handles "ended". It archives the page. It deletes `idle.json` only when the run card is `done`
   (`engine/muster/adhoc.py:231-235`). An unfinished ad-hoc run card is `ready`, so `idle.json` keeps `"paged": true`.
4. The human reopens the pull request. The agent is still idle, with the same `seq`. `reconcile` reads `"paged": true`
   and does nothing (`engine/muster/adhoc.py:366`). No page comes until the agent works again.

Evidence: `repro.sh` fails on the current code with `idle.json={"seq": 1, "since": ..., "paged": true}` and no new page.

## The nearest working example

A finished run that was sent back (a revision) has both pieces already:

- `deliver` "ended" deletes `idle.json` when the run card is `done` (`adhoc.py:233-234`).
- `stall` does not page while the pull request is closed.

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Issue #225 repro. Run from the worktree root. Exits non-zero while the bug is there.
# It copies engine/ to the run's cache (the worktree is read-only here), adds one test, and runs it.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(pwd)"
work="${REPRO_DIR:-$here/../cache/repro}"
rm -rf "$work" && mkdir -p "$work"
rsync -a --exclude .venv --exclude __pycache__ --exclude .pytest_cache "$root/engine/" "$work/engine/"
cp "$here/test_reopened_page.py" "$work/engine/tests/"
cd "$work/engine"
PYTHONDONTWRITEBYTECODE=1 exec env -u MUSTER_PANE "${PY:-$root/engine/.venv/bin/python}" -m pytest -q -p no:cacheprovider \
  tests/test_reopened_page.py "$@"
~~~~

## Deviations

- T1 commit cd43d6b — deviation: none — not fixed: none
