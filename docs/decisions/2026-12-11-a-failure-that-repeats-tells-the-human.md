# A failure that repeats tells the human

## Problem

When an outside command (gh, a multiplexer command, a send to an agent) never works, muster tries it again on every pass with no limit. It only logs the failure. The human sees nothing in `muster status --json`.

The proof is on main: `engine/tests/test_fail_forever_walk.py`. 8 of its 9 probes are faults (xfail). Issues: #382 (gh in tick, accept plan, conclude), #258 (gh while unfixed findings are filed), #384 (send back to a gone agent), #255 (herdr-core worktree removal repeats for ever), #392 (orphan and open-agent notices reach nobody in standalone muster).

Followed: `docs/decisions/2026-12-07-one-run-state.md`, `docs/decisions/2026-12-10-one-stored-run-state.md`, `docs/decisions/2026-12-04-notice-cards.md`.

## Chosen approach

One rule, in `engine/muster/states.py`, beside `problem` and `clear`. No new process, no new state machine.

- **`states.failed(card, what, error)`**: count one failed try of the outside command `what` (a short fixed name, such as `gh set_body`). At `TRIES` (5, the value main already has) it calls `problem(card, "failing", "<what> failed 5 times, last <error>; <what to do>")`. That is the one row.
- **`states.due(card, what)`**: False while `what` has failed `TRIES` times and its last try was less than `BACKOFF` (1 hour) ago. Each place asks it before the call and skips the call when it is False. So after 5 failures the command runs once an hour, not on each pass.
- **`states.worked(card, what)`**: the try worked. It drops the count and calls `clear(card, "failing", what)`. The row goes away by itself.
- Cleanup's worktree removal tells at its first failure (`failed(..., tries=1)`): its tries are already a quiet window (30 min) apart, and each one ends the terminals again (#255). Every other place uses `TRIES`.
- Choice: back off, not stop. A stopped command needs a new resume command; a back-off heals by itself when GitHub or the multiplexer comes back.
- The count lives beside the problems, as `tries: {what: {"n", "at"}}`: in `run.json` for a run. A card with no `run.json` (an orphan, an issue card that cleanup removes) keeps `problems` and `tries` in `runs/<card>/problems.json`, same shape. `problem` and `clear` use that file when there is no `run.json`. It holds no `state`, so `check` and `flush` still read the folder as before.

**How a row ends.** No row stays for ever:
- A `failing` row clears when a try of the same command works (`worked`).
- `clear` removes the matching problems from both `run.json` and `problems.json`, and deletes `problems.json` when it is empty. So a card that gets a `run.json` later keeps no old row.
- Cleanup: when a worktree's removal works, or the worktree is gone (removed by hand), the `worktree remove` row of its card is cleared. Nothing removes a run folder, so every row ends by one of these clears.
- Orphan and open-agent: the state check (`sweep`) clears the kind when the next check no longer finds it (the folder got a `run.json`, or no agent is open). For this, open-agent no longer stays told for ever: each sweep reads the multiplexer again. An unknown answer keeps the row, and a told row does not wait for the age again (no flapping).
- Archived runs: status lists their rows only for the kinds `failing`, `orphan` and `open-agent`, so old rows of other kinds (such as `dropped`) do not come back.
- A move that works clears only move rows, not a `gh` or `worktree remove` row. A changed error text replaces the row; it never adds a second one.
- A test drives each end: a failing row cleared by a working try, a cleanup row cleared when the worktree is gone, an orphan row and an open-agent row cleared by the next sweep.

**Where the one row shows.** The top-level `problems` list of `muster status --json` (`status.snapshot`). Two changes there: it reads `problems.json` too, and it lists the problems of every run folder, also one whose card is archived or gone from the board (today it skips them). The walk's `seen` reads that list for the card too; today it reads only `requests`, `blocked` and `runs[].problem`. This is a change to the walk's check, so it is named here for approval.

**The places:**

| place | what | issue |
|---|---|---|
| `pipeline.py` accept plan: `set_body`, `comment` | `gh plan link` | #382 |
| `pipeline.py` `tick`: `set_body`, `comment` | `gh tick` | #382 |
| `pipeline.py` `conclude_step`: `publish.ready` | `gh ready` | #382 |
| `pipeline.py` unfixed findings: `comment` | `gh unfixed comment` | #258 (comment only: the read-back before a repost, #154, is left) |
| `cleanup.py` `remove`: the multiplexer's worktree removal | `worktree remove` | #255 (comment only: a part is left) |
| `states.notify`: orphan and open-agent | recorded with `problem` (kinds `orphan`, `open-agent` join `PROBLEMS`) instead of a lone notice card | #392 |
| `decisions.type_prompt` / `_retry`: send to a gone agent | the reopened "Send this to the agent?" request says why the last one failed ("the agent's session is gone") and what to do. Each try is a human tap, so no count | #384 |

Each of the 8 fault probes passes and loses its xfail mark. Closes #382, #384 and #392, each only when its probes pass. #255 and #258 each get a comment that says what this pull request fixed and what is left; they stay open.

**Homes.** Neither Home (`herdr/mods/forge`, `home/`) prints the top-level `problems` list today. This pull request does not change `model.js` or `load.js`: fix C (`feat/home-shows-the-engine-answer`) is rewriting them. The Home row is added after fix C merges. A short test of `failed`, `due` and `worked` (5 failures, the back-off, the clear) goes in `engine/tests/`.

## Cut and why

- A resume command for a stopped command: the back-off retries by itself.
- #255's other part, asking git before the terminals are ended: it is a different fix. The probe asks only that the human is told.
- A row for each failure before the 5th: a one-off gh blip must not reach the human.
- A new status list or a new record kind: the top-level `problems` list is the one place.

## Open questions

None. The back-off length (1 hour) is a constant, `BACKOFF`, beside `TRIES`.

## Deviations
- T1 commit 0346962 — deviation: none (p3 notes from review: a stale problems.json row after a card gets run.json; substring match of what) — not fixed: none
- T2 commit 6261b54 — deviation: the archived-run test uses a card off the board instead of core.kanban archive (same branch of the code) — not fixed: none
- T3 commit 096af36 — deviation: the walk's concluding fixture now runs passing(br) and settle(br) and checks gh was called: on main it never reached publish.ready (confirmed by the reviewer against 72c324a) — not fixed: none
- T4 commit 46d230e — deviation: one test covers both ends (a) and (b); run cards collected after step (link card is filled by the check); clear_gone reads with no lock first (review p3) — not fixed: none
- T5 commit 967bba5 — deviation: test_states: the told-open-agent test now reads the multiplexer again (the design reverses it); #382 left DIFFERENCES; notify calls problem through an alias record_problem (its parameter is named problem) — not fixed: none
- T6 commit 31df57f — deviation: #384 left DIFFERENCES in test_states.py — not fixed: none
- T7 commit 5ab5fd0 — deviation: the unused fault helper is removed; a line corrects the old conclude note — not fixed: none
- review commit 0526c77 — deviation: clear() takes start= (prefix match) for move, gh and worktree rows; cleanup clears a removal row only when its stored worktree path is gone (failed takes path=); problem() posts again a notice whose post failed; a changed error text replaces the row in place; an end state clears gh rows and counts — not fixed: none
