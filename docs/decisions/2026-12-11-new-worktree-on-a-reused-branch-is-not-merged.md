# Root cause: jasonrr/forge#504

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: issue #504, a new worktree on a reused branch name reads merged

`repro.sh` calls `tracks()` with the issue's facts. It does not make real git worktrees, and it does not read `muster status --json`.

## Decision for you

Pick how to fix it. No fact Home reads today can tell the two worktrees apart in every case. My pick is choice B: the engine adds one status key.

## The cause

`tracks()` in `herdr/mods/forge/model.js` gives a worktree a run and a pull request by branch name. It uses only HEAD's commit time to find "an earlier track that reused the branch name". A new worktree cut from `origin/main` has an old HEAD time, so the time test fails. There are two paths, and both lead to Done and "Remove worktree":

1. `model.js:365-366` (`stale()`): main's tip is often the old run's own squash commit. Its commit time is equal to `mergedAt`, and "equal" counts as "still this PR". So the new worktree gets the old merged PR.
2. `model.js:92` (`over()`): a covered run claims no track only when `!pr && head > r.at`. In path 1 the track has a PR, so the run stays. When main moved on a little, HEAD is still older than the run's `updated_at`, because the engine touches the run after the merge (merged, then live). So the run stays.

Then `model.js:377` sets `merged` from the run's `run_state` (in `MERGED_RUN`). `group()` (`model.js:116`) puts it in Done, and `nextStep()` (`model.js:347`) offers "Remove worktree". After the first commit, HEAD is newer than both times, and bot

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Issue #504: a new worktree on a reused branch name reads merged until its first commit.
# Run from the worktree root. Exits non-zero while the bug is there.
# It calls tracks() in herdr/mods/forge/model.js with the scenario of the issue and checks the new worktree.
set -u
[ -f herdr/mods/forge/model.js ] || { echo "run from the worktree root" >&2; exit 2; }
exec node --input-type=module -e '
import { tracks, nextStep } from "./herdr/mods/forge/model.js";

const path = "/wt/forge/feat-x";            // herdr makes the same path again for the same branch name
const url = "https://github.com/o/r/pull/9";
const merged = Date.parse("2026-12-01T10:00:00Z") / 1000;   // the old run'"'"'s pull request merged (squash)
const runAt = merged + 3600;                                // the engine touched the run after the merge (merged > live)
const now = Date.parse("2026-12-02T10:00:00Z");
const oldRun = { backend: "files", card: "t_old", repo: "o/r", clone: "/r", branch: "feat/x", worktree: path,
  kind: "full-access", state: "live", runState: "live", actor: null, why: "live", text: "", pr: url, title: "X", at: runAt, release: null };
const oldPr = { id: "PR_9", number: 9, url, state: "MERGED", headRefName: "feat/x", mergedAt: new Date(merged * 1000).toISOString(), body: "", title: "X" };

// The new worktree: made from origin/main on the same branch name, no commit of its own (ahead 0).
const track = (head) => tracks({ worktrees: [{ path: "/r", branch: "main", main: true }, { path, branch: "feat/x", main: false }],
  prs: [oldPr], runs: [oldRun], requests: [], agents: [], ages: { [path]: head }, ahead: { [path]: 0 }, now, root: "/r", nwo: "o/r" })[0];

let bad = 0;
for (const [name, head] of [["HEAD is the old run'"'"'s own squash commit", merged], ["HEAD is a newer main tip, still older than the run'"'"'s last activity", merged + 600]]) {
  const t = track(head), step = nextStep(t);
  const wrong = t.merged || t.group === "done" || step.kind === "remove" || t.run?.card === "t_old";
  console.log(`${wrong ? "BUG" : "ok "} ${name}: run=${t.run?.card ?? null} pr=${t.pr?.number ?? null} merged=${t.merged} group=${t.group} next=${step.label}`);
  if (wrong) bad++;
}
process.exit(bad ? 1 : 0);
'
~~~~

## A note from the human

Fix it. Use choice B (Jason, 2026-12-11): the engine adds a per-run worktree_own key to status --json (true when the run's recorded worktree exists and its git dir's card mark names this run's card; reuse the check the engine already has), and Home lets a run with a run state, or the merged pull request matched to it, claim a worktree only when it is true. Add the key to the contract fixtures (engine/tests/contract) and a walk case in herdr/mods/forge/engine-answer.test.js. Home adds no cache and no rule of its own.

## Deviations

- T1 commit 83052f1 — deviation: 1 fix round after a failed check or a review finding — not fixed: none
- T2 commit 1b7206b — deviation: 1 fix round after a failed check or a review finding — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
