# Home offers Try again on a run whose launch failed

Paths are from the repository root. Followed: `docs/decisions/2026-12-13-home-engine-actions.md` (the engine actions live in the loader core; a Home gives the input and draws the result; `rowAction` names what a row offers) and `home/AGENTS.md` (a POST sends an id, and the server finds the object again in its own data).

## Problem

A Sandboxed run whose launch failed has the engine state `launch-failed`. The engine's own words for it are "the launch failed: recover it or archive it". Home offers Archive on that row and nothing else. The other half exists only as a command, `muster recover <card>`, so a person in Home (often on a phone) cannot start the launch again. Seen on 2026-12-15 with the run for radicalcandorai#723: the cause of the failure was fixed (PR #649), and the only way to try again was a terminal.

## Chosen approach

The human's answers are marked (A1) and (A2). The rest are choices of this design.

1. **A button "Try again", in both Homes** (A1), beside Archive, on the row of a run whose `run_state` is `launch-failed` and that has no open request. No other state gets it. The Track page of web Home draws a row's actions from the same data, so it gets the button where it already shows Archive, and nowhere new.
2. **No confirm** (A2): one tap runs it. A retry removes nothing.
3. **`model.js`**: `retryable(r, requests)` (a covered run, `runState === "launch-failed"`, no open request) and `retryArgv(r)` = `["recover", r.card]`. `rowAction` gives a new field `retry` (true or false) beside `archive`. The label "Try again" is a constant in `model.js`, as every word of a screen is.
4. **A sixth engine action, `retry(card, { on, call })`, written as `archive` is.** `load.js` says to move the engine actions to a file of their own when a sixth comes, and the human said to move them now (A3): first the five actions move, unchanged, to `herdr/mods/forge/actions.js`, which `createLoader` spreads into the loader core; then `retry` is added there. It reads the engine first and runs nothing when that read failed (`unread`). It finds the run again in its own data and gives **refused** ("That launch cannot be tried again now.") when the run is no longer `retryable`. Then it runs `muster recover <card>` with the time limit of a launch from Home (600 s: the command returns once the agent has its brief, and the repository's prepare command can take minutes). Exit 0: **done** with the line "The run started again." Any other exit: **done**, bad, with "Try again failed: <the command's words>". Then it reads the engine again. The engine keeps the run in `launch-failed` with the new reason when the launch fails again, so the row and the button stay.
5. **Web Home**: `POST /retry` with `card`, `repo` and the place fields that `/archive` sends. The server finds the row in its own data (`retryable`), calls `core.retry` and goes back to the same page with the line as a toast. It needs no release code: it moves no deploy branch, and the same person can already start an agent with any text (the rule that `POST /doc` has). One line in `home/AGENTS.md` says so.
6. **Native Home**: the same button on the row, one tap, through `core.retry`. A refusal or the done line is a toast, as for Archive. `row-action.test.js` walks a `launch-failed` row through both Homes.
7. **Two taps at once** (changed by the plan's review): each Home remembers the run whose launch it tries now and refuses a second tap on it with "That launch is being tried again now. Wait for it."; the engine's own launch lock is behind that. Web Home does not run `POST /retry` under its one-action-at-a-time flag: a launch can take minutes, and that flag would refuse every other tap (an answer to a permission request too) for that time.

Mockup, web Home (the row today has only Archive):

```
Needs you
┌──────────────────────────────────────────────────────────────┐
│ ? DBAPIError: connection was closed in the middle of …  #723 │
│   sandboxed run · blocked: The coding agent did not start    │
│   (the tab step failed) … clean filter 'lfs' failed          │
│                                   [ Try again ]  [ Archive ] │
└──────────────────────────────────────────────────────────────┘
```

After a tap that worked, the row leaves Needs you for In progress, and a toast says "The run started again."

## Cut and why

- A confirm window: a retry removes nothing (A2).
- "Try again" on other blocked states (`stopped`, a pipeline that stopped): `muster recover` means other things there (a cut-off move, `--resend`), and nobody asked. A launch that failed is the one case the engine itself says to recover.
- `--resend`, `--adopt` and `--state` of `muster recover`: tools for a person at a terminal who read the record.
- A spinner or progress while the launch runs: the page waits for the answer, as it does for a launch from a draft.

## Open questions

None.

## Deviations
- T1 commit dab078da — deviation: actions.js also updated two comments in main.js and one in home/adapter.js, and model.test.js file scans read actions.js too; homeRow and backlogRow stay imported in load.js (already unused before) — not fixed: none
- T2 commit 1f302128 — deviation: none (model.test.js import had no archiveArgv; the new names went after archivable) — not fixed: none
- T3 commit 866be04a — deviation: none — not fixed: none
- T4 commit 1b4f91d3 — deviation: none — not fixed: none
- T5 commit 9f968057 — deviation: the second-tap test asserts some toast has the refusal text, not the last toast: the first tap ends after the second, so its done toast is last (plan defect) — not fixed: none
- review commit 8460de1a — deviation: native Home keeps its Try again guard as a Set of cards, not one card, so one run's end does not clear another's — not fixed: https://github.com/jasonrr/forge/issues/656 https://github.com/jasonrr/forge/issues/657 https://github.com/jasonrr/forge/issues/658
