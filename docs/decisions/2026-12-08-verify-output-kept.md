# Root cause: jasonrr/forge#364

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

What the script does not show: it runs the verify command without srt (srt is not usable inside this wall). It uses the real `core.run` and the real `finish()` and `deliver()`, so the text path is the same.

# Root cause: issue #364

Decision: muster throws away the verify command's stdout when the command fails, and the stop branch throws away the reason. Both losses are in muster's own code. No new package is needed to fix them.

## Cause 1: the wait card has no failure text

The failure text is lost at its source, in `core.run`, before `finish()` sees it.

1. `engine/muster/sandbox.py:70` runs the verify command as `core.run([srt, "--settings", <path>, "--", "bash", "-c", ...])`.
2. `engine/muster/core.py:215` builds the error text from stderr only: `detail = result.stderr.strip()`.
   `core.py:216` keeps stdout only for `orca`. For every other command, stdout is dropped.
3. `engine/muster/core.py:218` writes `"<argv[:3]>: exit N\n<stderr>"`. For a verify run, `argv[:3]` is `srt --settings <path>`.
4. `engine/muster/adhoc.py:598` gives the card `last_line(error)` (`adhoc.py:551-552`): only the last line of that text.

So when pytest or `node --test` prints its failures on stdout, stderr is empty. The last line is then the header line, `srt --settings .../verify.srt.json: exit 1`. This is the exact text seen on the cards.
When stderr does have text, the card still gets only its last line. Nothing writes the whole output to a file: the run folder holds only `verify.srt.json`

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Issue #364 repro. Run from the worktree root. Exits non-zero while the bug is there.
# Four checks, one per boundary: core.run's error text, finish()'s why, a verify log in the run folder,
# and a logged why when a stop does not publish.
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(pwd)
cd "$root/engine" || { echo "run this from the worktree root" >&2; exit 2; }
PYTHONPATH="$root/engine" PYTHONDONTWRITEBYTECODE=1 exec .venv/bin/python -m pytest -q -p no:cacheprovider \
  --rootdir "$here/repro_tests" "$here/repro_tests/test_issue_364.py" "$@"
~~~~

## A note from the run's orchestrator

Fix at the source, as the report's notes say. Save the verify command's whole stdout and stderr, redacted with SECRET, to a file in the run folder (for example verify.log). Make finish()'s why name that file and show the real failure line, not the `srt --settings ...: exit 1` header. Do not add stdout to every CommandError in core.run: the repro's first test (test_core_run_keeps_stdout_of_a_failed_command) asks for that, but the report itself says not to. Keep that change narrow to the verify path. Also log why in deliver()'s stop branch (engine/muster/adhoc.py, `if event == "stop": return None`), as the done branch already logs it.

## Deviations

- T1 commit 7df2627 — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit e85e855 — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- T3 commit b2f3570 — deviation: 1 fix round after a failed check or a review finding — not fixed: p3 notes in the pull request comment "Task 3: notes from the review, not fixed"
- T4 commit df5ac16 — deviation: none — not fixed: none
- T5 commit 2842af3 — deviation: 1 fix round after a failed check or a review finding — not fixed: p3 notes in the pull request comment "Task 5: notes from the review, not fixed"
- review commit 0a674c6 — deviation: one fix round for the branch review's p1 findings — not fixed: none
