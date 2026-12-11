# Home shows only the engine's answer for a run the engine knows

Fix C of the root-cause work. Follows `2026-12-08-one-answer-who-must-act.md` (point 3: Home prints) and the Home answer walk, `herdr/mods/forge/engine-answer.test.js` (its Table 2 is the list below). Read `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` first.

## Problem

Both Homes (the Herdr mod and web Home, same `model.js` and `load.js`) decide a covered run's group, chip and merged state again: from the pull request list, a 30-day cache of each run's own pull request (`runMerged`, `prsWithRuns`), and `over()`. So they disagree with `muster status --json` (#427, #428), show stale state after a restart or before a refresh (#428, #416), and need a warning for a lookup the engine already does (#415). The walk has 2 todo cases out of 14.

A covered run is one with `run_state` (`covered()` in `model.js`).

New since the walk: PR #491 made `states.outside()` move a run at `recommended`, `finished`, `finished-skipped` or `revising` to `merged` when its pull request merged on GitHub (each flush; after the first hour, every tenth minute). So the engine now knows a hand merge, and Table 2's reason to keep `runMerged` and `prsWithRuns` is gone for covered runs.

## Chosen approach

The human's direction: for a covered run, Home takes group, words and merged state only from `actor`, `why`/`text` and `run_state`. Home's own rules stay only for a track with no run state. No engine change.

One new constant in `model.js`: `MERGED_RUN = {merged, not-released, releasing, live, not-live}`, the run states that say the pull request merged.

Deletions and changes, exactly:

1. `load.js` `runMerged()`: deleted, with its call in `refreshHome`, its `missing` warning line ("gh could not read a run's pull request"), and the `forge.gh.run-pr:*` cache key. Closes #415.
2. `load.js` `prsWithRuns()`: deleted. `tracks()` gets `data.prs` as it is (`load.js` `homeModel`, `main.js:227`). Closes #416.
3. `model.js` `withRanCards()`: deleted; `found.merged` is the `@me` search alone.
4. `model.js` `over()`: the covered clause is deleted; `over` is only `!covered(r) && r.state === "finished"` (the old builder). A covered run stays on its track, and `group()` reads its actor (null: Done). Fixes the walk's todo "finished, nobody acts".
5. `model.js` `tracks()`: `merged` is `MERGED_RUN.has(run.runState)` for a covered run, else the pull request rule as today. Closes #428 for a run with a worktree.
6. `model.js` `homeGroups()`: the `mergedPrs` hide rule (line 490, 494) is deleted for covered runs. A covered run with no track is drawn by its actor: human Needs you, others In progress, and Done only when its run state is in `MERGED_RUN` and its `at` is inside `DONE_WINDOW_MS` (its pull request from `run.pr` and `run.title`). This Done row replaces the rows `runMerged` made. Closes #428 for a run with no worktree.
7. `model.js` `homeRow()` Done lane: a covered run prints `why` (or `text`) only; the `it.pr?.state !== "MERGED"` test goes.
8. `model.js` `chip()`: a covered run's chip is `runState`, before `t.merged`.
9. `model.js` `runLine()`: a covered run whose `release.state` is `held` adds `releaseWord`'s "held for later". Engine fact, printed. Closes #430 ("or the row says it is held").

Kept, as Table 2 says: the reused-branch test in `tracks()` (line 368), the track's pull request (title and link), and `group()`'s rules for a track with no run state.

Proof: the two todo cases of `engine-answer.test.js` pass and lose their todo marks; the walk's `place()` stops calling `runMerged` and its Table 2 is updated. One walk case per issue closed where none exists (#415: a failing lookup changes nothing because there is none; #416: the track's `merged` from `run_state`). Tests of the deleted functions in `load.test.js` and `model.test.js` go with them. `node --test herdr/mods/forge/*.test.js home/*.test.js` passes. `model.js` plus `load.js` lose more lines than they gain.

Issues: Closes #415, #416, #427, #428, #430. #425 and #426: the walk already agrees (engine `told()` words; actor `agent` is In progress); each is checked once more on the build and closed with its walk case named, else left open with the reason.

## Cut and why

- An engine record or new status key: not needed; `run_state`, `actor`, `why`, `pr`, `title`, `release` already hold it.
- A shared cache service (#340): out of scope.
- A run with no run state (the old builder, Hermes runs like `t_220`): keeps Home's rules but loses `runMerged`. Its worktree still reads merged from the repo's merged PR list. Since #501, cleanup records the merge of a done run that has no conversation file too, so the engine prints `finished` · "PR #N merged" for it and Home no longer draws it under In progress (walk case #501). Home still draws no Done row for its bot-made PR when it has no worktree: Home's merged searches list only the human's own pull requests (`--author @me`). Phase 8 deletes the old builder.
- `release.json t_rel1` (open release request, no run state) stays Home's own rule: no run state.
- Up to 10 minutes before the engine sees a hand merge of a run older than an hour: the engine's cadence, not Home's to fix.

## Open questions

None.

## Deviations

- T1 commit 6e358f0 — deviation: four existing tests updated for the deleted rules; one added test (a draft beside an ended covered run is drawn); review p3 fixed in be0d3c0 (a Done row said "live" twice when why and the release word were both live) — not fixed: none
- T2 commit 55c2ac3 — deviation: main.js live() drops its prs override (this.data already holds prs) in place of writing prs: this.data.prs; review p3s fixed in 6c698c5 (orphan comment; seedHome drops saved run rows, so refreshHome no longer filters) — not fixed: none
- T3 commit 90aad67 — deviation: t_rel1 still failed with its todo removed, so it keeps Home's own rule (the plan's fallback); the #415 case sets updated_at to now so it stays inside the Done window; review p3s fixed in 37b58b2 (the skip is for t_rel1 only; Table 2 names the commit of its line numbers) — not fixed: none
- review commit aba649d — deviation: over() keeps a covered run nobody acts on on its worktree unless the worktree's HEAD is newer than the run's last activity (the plan dropped it whenever the track had no pull request, which lost a run whose bot-made pull request merged); the homeGroups drafts check calls over(t.run, null, Infinity) to keep its old meaning — not fixed: https://github.com/jasonrr/forge/issues/499 https://github.com/jasonrr/forge/issues/500 https://github.com/jasonrr/forge/issues/501 https://github.com/jasonrr/forge/issues/504
