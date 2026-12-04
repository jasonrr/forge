# One module for the send-back (jasonrr/forge#235)

## Problem

A send-back is the human's feedback on a finished pull request, typed to the run's builder. Five places in `engine/muster/` each work out whether one was delivered: `adhoc.revised`, `conflicts.land`, `pipeline.send_back`, `decisions.rereview` and `decisions.recommend`. `progress.state` works out what happened next from file times. The review cycle number is computed in two ways. Four fixes landed here from 1 to 3 December 2026 (#169, #220, #228, #229).

## Chosen approach

A new module, `engine/muster/sendback.py`. It imports nothing from muster, reads no file and stores nothing. Callers pass in the records they already have: the requests from `decisions.for_ledger` (newest first), or the times from `progress.mtimes`.

- `DELIVERED` and `SENT` move here from `decisions`. `decisions` imports `DELIVERED`, because it writes it.
- `arrived(req)`: the request is `done` and its outcome is in `SENT`. `pipeline.send_back` asks this of a build request, which ends with its feedback request's outcome.
- `delivered(requests)`: the `feedback` requests that arrived, newest first. The first one's `head` is the commit that was sent back. The next review cycle is `1 + len(delivered(requests))`, in `recommend`, `rereview` and `conflicts.land` alike.
- `covered(requests, sent, commit)`: a request carries this commit, and when it is the commit that was sent back, the request is newer than the send-back. This is `seen` in `adhoc.revised`, moved with no change.
- `state(times)`: `None` when no revision is due (`revision` is not newer than both `review` and `proposal`). Else `blocked` (the turn ended and left a blocked note), `working` (a tool ran since the delivery) or `pending`. The rules are those of `progress.state` today. `progress.state` keeps the words and the order of its own rules.

Nothing a person sees changes: the same texts, state keys and cards. The existing tests hold that, and only their references to `decisions.SENT` change. One new test file, `engine/tests/test_sendback.py`, covers the four functions, with each old outcome text in `SENT`.

Followed: `docs/decisions/2026-11-02-herdr-work-panel.md` (no second copy of state), `2026-12-02-blocked-revision-state.md`, `2026-12-02-rereview-outside-push.md`, and the learning that outcomes are matched through one constant that accepts the old strings.

## Cut and why

- Dropping the `revision` activity file and reading the delivery time from the requests: design revisions use that file too, and each status read would scan the whole request archive once per run.
- Moving `revised`, `stall`, `follow` and `rereview`: they act (git, GitHub, cards). The module only answers.
- `decisions.held_back`, `conflicts.left_open` and `conflicts.unrest`: they ask what the human answered, or what is still being sent, not what was delivered.

## Open questions

None.

## Deviations

- T1 commit 9d43878 — deviation: the review cycle in `rereview` is now counted, not read from the newest request; the two differ only for a recommendation tapped after a later send-back — parked: none
- T2 commit d90d8df — deviation: none — parked: none
