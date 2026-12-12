# Root cause: jasonrr/forge#434

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script uses muster's real code with a fake board and a fake GitHub: it does not show the real cards of #434, and it does not show Slack or Home.

# Root cause: nothing ends a review card (#434). The other three issues each have their own cause.

**The "one cause for four issues" idea is only partly right.** It is right for #434. #408, #409 and #437 need three other small changes. All four can go in one pull request. None needs a new record, process or state.

A "review card" is the small board card that wakes the coordinator to review one commit. Its key is `review:<run card>:<commit>`.

| Issue | Still there? | Cause |
|---|---|---|
| #434 | Yes | No code archives a review card. |
| #408 | Yes | The old request is ended only after the new review card is posted. |
| #409 | Only for a run with no stored state | The revision is ended only when the review card is new. |
| #437 | Half fixed | The failed check is shown, but the advice still says "merge". |

I could not read the issues on GitHub (no network). I used the text in the brief.

## #434: a review card has no end

- `engine/muster/inbox.py:107-113`: `reviews` lists each review card that is not archived. It hides one only when a build request has the same commit. It does not look at the run or the pull request.
- `engine/muster/cards.py:47`: the card is `done` from the moment it is posted. So `done` does not mean "reviewed". Only an archive removes it from the list.
- `engine/muster/cleanup.py:900`: the move to `gone` 

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exit 1: the bugs of #434 #408 #409 #437 are there. Exit 0: all are fixed.
# Exit 2: the script itself is broken (a control failed, or a test stopped on something other than its own check).
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$PWD"
py="${HERMES_PYTHON:-$root/engine/.venv/bin/python}"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/repro434.XXXXXX")" || exit 2
trap 'rm -rf "$tmp"' EXIT
cp "$here/test_review_end.py" "$tmp/" || exit 2  # a copy: pytest cannot read the parents of the run's own folder
cd "$root/engine" || exit 2
run() { env -u MUSTER_PANE PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/engine" "$py" -m pytest -q -p no:cacheprovider \
  -p tests.conftest --rootdir "$tmp" --basetemp "$tmp/t" --tb=short "$@" "$tmp/test_review_end.py"; }
echo "== controls: must pass"
run -k control || { echo "BROKEN: a control failed"; exit 2; }
echo "== bugs: each failure is one fault that is still there"
out="$(run -k bug -rf)"; code=$?
echo "$out"
[ "$code" = 0 ] && { echo "FIXED: no fault found"; exit 0; }
failed=$(grep -c '^FAILED ' <<<"$out"); faults=$(grep -cE '^E +([a-z_]+\.)?StillThere: ' <<<"$out")
if [ "$code" != 1 ] || grep -q '^ERROR ' <<<"$out" || [ "$failed" != "$faults" ]; then
  echo "BROKEN: a test stopped on something other than its own check"; exit 2
fi
echo "BUG: the faults above are still there"; exit 1
~~~~

## A note from the run's orchestrator

Keep it small: use the existing archive call, `status.cards` and the effects in `states.move`. Add no new dependency, record or state. (1) A review key can end in `:<cycle>` (`engine/muster/decisions.py:298`, `again`). Compare only the commit part, so the current review card is not archived by mistake. (2) `states.move` returns early for a run with no stored state. Make sure the review cards of those runs end too. (3) For #408, end the old request first only where the saved move retries the new card. Keep today's order for a run with no stored state. (4) For #437, change only the advice that is shown, in Home, Slack and the status line. Do not change the saved `recommended` value. (5) For #409, also check a run stored as `asking` whose new commit already has a review card. The debugger did not test it. (6) Add tests for each fault, and a walk that drives each changed move through the real code, in the same pull request.

## Deviations

- T1 commit 34e4ca7 — deviation: none — not fixed: none
- T2 commit 3d04b10 — deviation: none — not fixed: none
- T3 commit 1ac3b0e — deviation: 1 fix round after a failed check or a review finding — not fixed: none
- T4 commit 1ed0c1b — deviation: none — not fixed: none
- T5 commit 3d85ca0 — deviation: none — not fixed: p3 notes in the pull request comment "Task 5: notes from the review, not fixed"
- T6 commit adaa685 — deviation: none — not fixed: none
