# The engine sees a hand merge of a stopped run, and status dates it

Follows `2026-12-11-home-shows-the-engine-answer.md` (PR #497: Home takes a covered run's merged state only from `run_state`) and PR #491 (`states.outside()`, the rows `<state> > merged` with `MERGED_OUTSIDE`). Engine paths are relative to `engine/`. Engine rules: `engine/AGENTS.md`.

## Problem

- #499: `outside()` returns early for an end state (actor None), so a `stopped` run whose draft pull request a person merges on GitHub never moves to `merged`. Since #497 Home shows it as not merged.
- #500: `status.entry()` gives `updated_at` from the run's activity files. A hand merge moves the run's stored state (run.json `state.since`) but touches no activity file, so a run that last acted 8 days ago keeps an 8-day-old `updated_at`, and Home's Done window (7 days) hides it.

## Chosen approach

The human's decisions (2026-12-11, through the coordinator):

1. **#499.** For each ended state whose run can still have an open pull request, a row `<state> > merged` in `states.MOVES` with the rule text `MERGED_OUTSIDE`, and a walk for it in `tests/test_state_walk.py` beside `test_finished_to_merged_outside`. Of the end states (`gone`, `stopped`, `recorded`, `dismissed`, `not-released`), only `stopped` qualifies: `gone` is archived, `recorded` and `dismissed` build nothing, `not-released` is already merged. `outside()` watches `stopped` at the slow cadence only: one GitHub read every tenth minute, from the first minute. After the move, the read state must agree with the stored one (`states.name(states.facts(states.read(card, board)), 0)[0] == "merged"`, as `tests/test_outside.py` checks for `finished`); if the `merged` row's facts do not cover a stopped run (step `stopped`, run card blocked), the `merged` row gains the `when` that does.
2. **#500.** No Home change. `status` gives each run `updated_at` no older than its stored state's `since` (`max(<today's value>, state.since)` when run.json's `state` is a dict), in `entry()` and `ours()`.

## Cut and why

- Watching `recorded`, `dismissed`, `not-released`, `gone`: no open pull request can be there.
- A Home change: the human chose the engine date.
- #501 (old builder, phase 8 deletes it) and #504 (needs the id work) stay open.

## Open questions

None.

## Deviations

- T1 commit fa5fe45 — deviation: no second walk from deciding-merge > stopped and merging not cleared in note_merged: that move is in NOT_WALKED (no stop control yet, #386), so no stopped run keeps merging today; the stopped fixture already had its pull request — not fixed: none
- T2 commit 3ea4b47 — deviation: none (write_state takes the lock itself, so the test calls it bare) — not fixed: none
