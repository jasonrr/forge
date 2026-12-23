# One rule for "does this run still hold its worktree", and a way to remove an empty one (#674, #673, #663)

> Superseded in part (2026-12-23): the agent that removes a worktree. Home runs the two git commands itself and says why git refused (#915). When the button is offered stays.

## Problem

Three issues, two causes.

**The engine asks one question in three places, with three rules (#674, #673).** The question: does this run still hold its worktree, so cleanup must neither remove it nor ask a person about it?

- `cleanup.live` (`muster/cleanup.py`) answers it from `states.standing` and its own list of stored names (`revising`, `asking`). That list repeats the rule for a revising run that `states.standing` already holds (#673): a new stored name for a revising run makes it stale, and cleanup then asks "Back up and remove" about a working agent again (#559).
- The removal guard in `cleanup.step` uses `live(run_card)` and "not in `states.NEVER_GO_ON`".
- The warning path in `cleanup.step`, the early `forget` at its top, and `cleanup.answered` use `live(run_card)` alone. A run at `stopped` or `finished-skipped` stands `blocked`, so `live` is true for ever. Its merged worktree that `preserve()` cannot keep (a submodule, a conflict, an assume-unchanged file) stays for ever and nobody is told (#674). The module docstring says the person is asked. A tap on Back up and remove for such a run ends as "the run is live again".

**Nobody offers to remove an empty worktree (#663).** `track.end` (Archive of a Full access run) removes nothing outside `runs/<card>/`, by design: the worktree is the human's. Home (`nextStep` in `home/model.js`) offers "Remove worktree" only for a merged track. So an archived Full access run that made no commit leaves a plain track in In progress whose one step is Start. The same is true of any empty worktree, however it came to be (a start that was dropped, a worktree made by hand).

## Chosen approach

Approved by the human on 2026-12-16 (both recommended answers). Their words for this work: the fixes must not leave new issues; a rewrite or redesign is better than a stream of p2 and p3 bugs.

### 1. One rule in `states`

- `states.revising(card)`: whether a revision is under way (stored `revising`, or `asking` with a revision due from `sendback.state`). `states.standing` uses it in place of its own inline test.
- `states.holds_worktree(card)`: the one answer. True when the run stands `active`, or `blocked` at a stored name not in `NEVER_GO_ON`, or `states.revising(card)`. False for no card, no stored state, `gone`, and every other `ended` run. This is exactly what the removal guard computes today, so removal does not change.
- `cleanup.live` is deleted. Its four callers (the early `forget` in `step`, the warning path, the removal guard, `answered`) call `states.holds_worktree`. The guard drops its own `NEVER_GO_ON` test.
- No new column in `STATES`, no stored fact, no new state.

What changes for a person: a run at `stopped` or `finished-skipped` whose worktree cleanup keeps, with no pull request open, now gets the cleanup request the docstring promises. "Keep it" always; "Back up and remove" when the work can be preserved, and that tap now archives the run. Nothing else changes.

Same fault elsewhere: #673 names three readers of `standing == "ended"` that may be blind to a revising run. Each was read for this design:

- `inbox.reviews` (`muster/inbox.py`) lists a build review for an ended run that no build request covers. A revising run with no build request would be listed while its agent still changes the code; the state table says the review is due only after `revising > finished`. It gets `and not states.revising(led)`, with a test.
- `cleanup.vanished` retires an ended run whose worktree is gone. For a revising run that is right: its agent has no worktree left. A comment says so.
- `cleanup.resolve` resolves an ended run whose verified pull request merged. For a revising run that is right: it is the move `revising > merged` (merged outside muster). A comment says so.

### 2. The walk (the guard against the next bug)

One test file drives **every name in `states.STATES`** through the real cleanup pass (`cleanup.run_once`) and `cleanup.answered`: once with a merged, clean worktree (the removal guard), once with merged work that cannot be preserved (the warning path), and once with an answered Back up and remove; plus `asking` with a revision due. A table in the test names the expected outcome of each: removed, kept and silent, or asked (and with which choices). The test fails for a state name the table does not hold, so a new state cannot ship until someone says what cleanup does with it. `test_state_walk.py` is the pattern.

### 3. Home: "Remove worktree" on an empty track

- A track is **empty** when it has a worktree, `ahead === 0`, no pull request, no agent, and no run (`it.run` null: an archived run is already left out). Unknown `ahead` (null) is not empty.
- `rowAction` gains `remove`: null, or the step `nextStep` already makes for a merged track (`kind: "remove"`, built by one shared function; `removeTask` loses the words "This branch is merged" for an empty track and says the branch has no commit of its own). Start stays the row's step. Web Home draws Remove worktree as a second button, `nokey` like the merged one, through the same `/next` path.
- The removal is still `git worktree remove` with no `--force` and `git branch -d`: git refuses unsaved files, and the agent says why. The engine removes nothing of a Full access run.
- Accepted limit: Home cannot see an agent session that the multiplexer does not list. The person taps the button on a row they see, and a clean worktree with no commit of its own holds no work. The merged track's button has the same limit today.

## Cut test

No new control, process, state machine or second copy of state. The walk is a test.

## Out of scope

- A column "holds its worktree" in `STATES` (offered, not chosen: it changes how `merging` reads).
- Archive asking about the worktree (offered, not chosen).

## Failing tests to start from

- #674: in `tests/test_cleanup.py`, beside `test_a_live_runs_work_that_cannot_be_preserved_is_kept_after_its_merge`: a run stored `stopped`, pull request merged, `cleanup.unpreservable` patched to a reason. Today `step` prints "its run is live" and makes no request. Expected: a cleanup request with the one choice Keep it.
- #674, the answer: a run stored `stopped` with an answered Back up and remove. Today `answered` ends it stale with `LIVE`. Expected: the run is archived, outcome `REMOVING`.
- #673: `cleanup.py` holds no stored state name (`"revising"`, `"asking"`) outside comments; `states.holds_worktree` is true for a stored `revising` run and for `asking` with a revision due.
- #663: `home/row-action.test.js`: a track with `ahead: 0`, no pr, no agents, no run gives `rowAction(...).remove.kind === "remove"` and `step.kind === "agent"`; `ahead: 1`, `ahead: null`, a pr, an agent or a run each give `remove: null`.

## Deviations
- T1 commit 04171b8f — deviation: tests also touch "launched" before "revision" (a revision counts only after launch); the non-Sandboxed case uses a hand-written full-access run.json — not fixed: none
- T2 commit 99eee73f — deviation: none (wrapped two long lines after review) — not fixed: none
- T3 commit b984077a — deviation: none (two long comments moved above their lines after review) — not fixed: none
- T4 commit ac0775ef — deviation: 20 DIFFERS_ARTIFICIAL entries (the 18 the plan foresaw plus merging+build twice); mutation check failed only stopped and finished-skipped cases, as meant; the review p3 (progress.touch for the revision file) was tried and left out: it changes which cases conftest flags — not fixed: none
- T5 commit 9c5e34de — deviation: none — not fixed: none
- review commit b39d31e6 — deviation: the isEmpty comment now says ignored files go with the worktree (git worktree remove refuses only tracked edits and untracked files), as cleanup treats them — not fixed: none
