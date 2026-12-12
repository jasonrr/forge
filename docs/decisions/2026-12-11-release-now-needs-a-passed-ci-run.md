# Root cause: jasonrr/forge#379

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

What the script does not show: `repro.sh` uses a stand-in for GitHub (there is no network here). It shows what muster does with a failed run, not a real failed run on GitHub.

# Release now moves the deploy branch when CI failed (issue #379)

## The cause

`tested` never asks GitHub how the run ended. So the code cannot tell a failed run from a passed run.

- `engine/muster/release.py:676-677` runs `gh run list ... --json databaseId`. It asks only for the run's number. It does not ask for `status` (is it finished?) or `conclusion` (how did it end?).
- The same line returns `bool(...)` of that list. One run of any kind gives True.
- `engine/muster/release.py:702` is the only check of CI before the move. It refuses only when `tested` is False, so only when there is no run.
- The next step sends the move to GitHub. Muster does not look at CI again before the move.

The rule says more than the code does. `engine/muster/states.py:137` says "The commit's CI run passed". The comment at `release.py:671` admits the gap.

It started in commit `72409fb` (#369, for issue #280). That fix was for a `[skip ci]` commit, which has no run. It answered "is there a run?" only.

The tests could not see it. The stand-in GitHub in `engine/tests/test_release.py:139-142` returns only a run number, with no result.

## The evidence

I ran `bash <scratch>/repro.sh` from the worktree root. It taps Release now and runs the real release pass. It exits 1 today: 4 failed, 3 passed.

| CI on the commit | Toda

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Exits non-zero while Release now moves the deploy branch to a commit whose CI run failed, was cancelled or still runs.
# Run it from the worktree root: bash <this file>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="$PWD/engine" PYTHONDONTWRITEBYTECODE=1
exec bash scripts/test-engine.sh -c pyproject.toml --rootdir "$here" --confcutdir "$here" -p tests.conftest -p no:cacheprovider \
  --tb=line "$here/repro_ci_passed.py"
~~~~

## A note from the run's orchestrator

Keep the report's warning in the plan. `advance` has two callers with no tap: a `by-itself` release (through `move`) and the roll back (`revert_release`, engine/muster/release.py:1773). In `revert_release` any Refused calls `stuck`, so a CI run that still goes must not raise a plain Refused there. On those two paths, wait for the next pass while CI still runs, and end the roll back's wait after DEPLOY_WAIT. A tap is refused at once with 'CI still runs on <sha>'. A failed or cancelled run refuses on every path. No run still refuses. Reuse RUNS and PASSED. Test both no-tap paths with a run that still goes.

## Deviations

- T1 commit 124f82e — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 8d9df6f — deviation: none — not fixed: none
- T3 commit b217d43 — deviation: 1 fix round after a failed check or a review finding — not fixed: none
- T4 commit 017b01b — deviation: none — not fixed: p3 notes in the pull request comment "Task 4: notes from the review, not fixed"
