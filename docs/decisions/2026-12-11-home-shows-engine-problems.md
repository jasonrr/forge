# Both Homes show the engine's problems

## Problem

`muster status --json` has a top-level `problems` list (PR #498): one row per outside command that keeps failing, per orphan and per open agent, in the engine's own words (what failed, what to do). Neither Home (the Herdr mod, web Home) reads it, so the human sees nothing there.

## Chosen approach

Approved by the coordinator's brief of 2026-12-11; this file adds nothing beyond it.

- Each entry of `status.problems` is one row under **Needs you**, in both Homes (same `model.js` and `load.js`).
- The row prints the engine's words (`text`) and the run's title, else its card.
- Home adds no rule of its own: no filter, no cache, no second wording. It prints what the engine says (`2026-12-11-home-shows-the-engine-answer.md`, `2026-12-08-one-answer-who-must-act.md`).
- It follows the existing `needed` row (a labelled issue that waits for a design): `runs()` in `model.js` keeps `problems`, `musterView` joins them, `homeGroups` puts each under Needs you, `homeRow` draws it.

## Cut and why

- An action button on the row: the engine's text says what to do; no new command.

## Open questions

None.

## Deviations
- T1 commit 96f8aae — deviation: the walk's place() also returns every item (all) for the new case's check — not fixed: none
- review commit 8b3c91f — deviation: the fixture's problem is now made by test_status.files_world (a failed worktree removal for card t_e0f1a2b3 with no run record), so test_contract's shape check holds; the plan had put a hand-written problem on t_ad4cb79d — not fixed: none
