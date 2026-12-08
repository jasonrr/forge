# run-state-five

Fixes the five run-state differences the walk of PR #390 proved: #395, #396, #398, #378, #377 (PR #407).

## Deviations

- review commit b89345a — deviation: new table move revising -> finished, approved by the human on 2026-12-08: after a send back the agent is nudged once; when the nudge was delivered and it stops again with no new commit at the head sent back, the revision ends with a review card for that head and recommend is accepted. Without it, #398's refusal left such a run with no way to merge in muster — not fixed: none
- review commit 5c47d40 — deviation: a stopped or finished-skipped run is never enrolled in a release, even when its pull request was merged by hand; cleanup retires it (the human's choice on 2026-12-08, over adding a move finished-skipped -> merged). A run muster's own Merge tap merged is still enrolled (6ea27df) — not fixed: none
- review commits 2da6944, 5ada1e5, e50b51a, d38a087, e6882ce — deviation: fixes from three review rounds (not-live kept only while its deploy waits for the answer; a tap GitHub cannot read gets a fresh card; an unread merge is read back, queued merges too; a nudge that never arrived asks the human) — not fixed: #408 #409 #410 #411 #412
