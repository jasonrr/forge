# One module posts muster's notice cards

Code paths are relative to `engine/`.

## Problem

Eight places post a small board card about a run: create it with an idempotency key, go on only if it is `ready`, subscribe, complete or block it, read its status back. Each writes those steps out, and they have drifted. Three never read the status back. Only two avoid a closed topic, which may refuse a ping. A cleanup warning whose subscription fails is forgotten and can stay on the board for good (#274).

## Chosen approach

A new module, `muster/cards.py`, with one function that posts a card. The caller gives a purpose, the run's ledger card (or none), the key, the title, the whole body, and the text to complete or block with. The purpose decides the rest:

| Purpose | Subscription | Ends | Callers |
|---|---|---|---|
| Wake the coordinator | `wake` | done | `decisions.review_card`, `events.review` (design version), `intake.need_design` |
| Tell the human | `notify` | done | `conflicts.land` |
| Tell the human and wake the coordinator | `notify+wake` | done | `release.notice` |
| Ask the human | `notify+wake` | blocked, `needs_input` | `decisions.handoff`, `cleanup.escalate`, `hold.remind` |

- **Replay.** The same key finds the same card. A card that is no longer `ready` is left alone. The function returns the card's id and whether this call finished it: `review_card` touches `progress` only then.
- **Read-back.** Every card's final status is read back, and a wrong one raises. Callers keep their own error handling and locks. The three callers that gain this (`conflicts.land`, `release.notice`, `hold.remind`) already try again on a later pass.
- **Closed topics.** A card that pings the human goes to the main chat when the run's work is resolved (`resolved_at`) or its topic is `closing` or `closed`. Otherwise it goes where `core.subscribe` puts it. Cards that only wake the coordinator are subscribed as today.
- **The id, early.** An optional callback gets the card's id before anyone is subscribed. `need_design` saves its `cue` there, as it does now. `cleanup` saves the warning there, marked unfinished: the next pass retries the same card, and a changed state archives it. Both callers of `escalate` (the warning and `overdue`) do this. Fixes #274.
- **Status.** `events.status` and `events.expect` move to `cards`. `events` imports both names, so `events.status(...)` keeps working for its callers and tests. `cards` imports only `core` and `conversation`.

What a person sees changes in four ways: some pings move from a closed topic to the main chat, the hold reminder is blocked as `needs_input`, cleanup warnings are created by `muster` instead of `muster-cleanup`, and an abandoned warning is archived. Every text stays the same.

Tests: a new `tests/test_notice_cards.py` runs the four purposes on the file ledger, with a replay, a failed subscription, a wrong read-back and a closed topic. `tests/test_cleanup.py` gains the case in #274. Add `cards` to the module map in `docs/muster/architecture.md`.

Followed: `2026-11-21-standalone-muster.md` (`core.kanban` stays the one way to the board), and the learning that a held card needs a generic block. That card (`hold.py`, where the hold begins) is not one of the eight and does not change.

## Cut and why

- The wait card (`events.open_wait`): it guards against two hooks opening it at once and sometimes skips the subscription. Only it would use those options.
- Run cards (`adhoc.launch_run`, `intake`): they stay `ready` while the run works, so they are not notices.
- Replacing `launcher.card_status`, a copy of `events.status`: nothing here needs it.

## Open questions

None.

## Deviations

- T1 commit 74b2cd7 — deviation: none — parked: none
- T2 commit 22cb557 — deviation: none — parked: none
- T3 commit f9fe21d — deviation: a follow-up commit shares one test stub between two tests — parked: none
- review — deviation: none — parked: https://github.com/jasonrr/forge/issues/300, https://github.com/jasonrr/forge/issues/301
