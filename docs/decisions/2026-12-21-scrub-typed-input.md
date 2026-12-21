# Scrub the records and comments of the typed route

Date: 2026-12-21. Followed: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (the change this scrub follows), `docs/decisions/2026-11-19-plans-off-main.md` (a finished plan is deleted; the precedent for deleting a dead record).

## Problem

Since stage 3c (PRs #834 and #836) no code of forge or muster types into an agent's terminal, except Orca's start lines. Text across the repository still describes the typed route as if it were live: agent rules, the manual, code comments, names such as `decisions.type_prompt`, ten entries of `docs/learnings.md` and parts of 15 decision files. A person or an agent that reads them works from a rule that no longer exists (#833 is one case).

## Chosen approach

The human decided three things on 2026-12-21, after a scan of the whole repository.

1. **Records.** A learning that gives a rule only for the removed route is deleted (ten lines). This is new: until now no learning was ever deleted. The human also chose to delete three decision files (`2026-12-11-type-only-into-a-ready-agent.md`, `2026-12-04-sendback-delivery-confirmed.md`, `2026-12-16-codex-approve-from-home.md`). The plan review then found live content in each (`claude.asked_by_shell`, why `launcher.prompt_seen` unwraps, the contract of `muster approve`), so the choice rested on a wrong premise: no decision file is deleted. Each decision that is retired in part (15 files) keeps its text and gets one line under its title, `> Superseded in part (2026-12-21): …`, as `2026-10-08-decision-channels.md` line 62 does. Line-number citations of `docs/learnings.md` are corrected in the same pull request. `AGENTS.md` gets the rule.
2. **Code.** Comments, docstrings and messages are corrected. Names that say "typed" for something that types nothing are renamed. Code and assertions that no path uses are deleted. No behaviour changes. A doubtful item that still has a live caller stays and is listed in the pull request.
3. **The show picker** still types a person's pick with `hc send` (`show/show.mjs` `pick`). It is a code change with its own design: issue #839. This scrub only adds it to "What still types".

## Cut and why

- **The archive `engine/docs/plans/`.** Its README says a plan there is not a description of current behaviour.
- **Mockup folders.** Their keys and Send buttons are Home's own.
- **The tmux `PROVEN` gate, `launcher.HC_SENT`, the `typed_line` oracle of `tests/test_herdr_core_start.py`, `pipeline.lost` and the `screen` readers, the old typed call in the live test `tests/test_herdr_live.py`.** Each has a live caller or guards something that stays. Removing one is a behaviour change, so it is the human's decision, listed in the pull request.
- **Learnings about the "sending" state, receipts, control characters, the `<hc from>` wrapper, identity checks, a person's own Esc, and tmux proofs (old lines 175, 243, 447, 797, 1193, 1336, 1337, 1629, 1631, 1654, 1689 to 1692).** They still guide code that stays.

## Open questions

None.

## Deviations

- T1 commit 9f1d4412 — deviation: none; step 5 names "after it finds the agent's session" — not fixed: none
- T2 commit 4a92a223 — deviation: the Orca `START_WAIT` comment says "after its start line", because Orca has no direct start; one more "Stage 3b" in the inbox README removed — not fixed: none
- T3 commit 5cfad22f — deviation: two comments beside the new name corrected too (`test_orchestrator_hold.py`, `test_state_walk.py`); recording lists named `typed` in other tests stay, because the plan does not name them — not fixed: none
- T4 commit 84473392 — deviation: the `lsof` call that only filled `self.sockets` in `pairs_live.py` is deleted too — not fixed: none
- T5 commit 2b729cff — deviation: the ranges in `2026-12-06-web-home.md` line 7 (479-480, 503-504), which the plan did not list, corrected; the lead sentence of "What still types" names the show picker — not fixed: none
- review commit 13fa468c — deviation: the comment in `herdr/mods/forge-show/main.js` cited a wrong line of `docs/learnings.md` before this branch; it cites the learning by its words now — not fixed: none
