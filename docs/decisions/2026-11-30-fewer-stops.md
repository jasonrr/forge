# Fewer stops in a handed-off build

## Problem

Between 2026-11-29 17:00 and 2026-11-30 19:00 six handed-off builds stopped and waited for a person 22 times (request records in `~/.muster/data/decisions/`; per-round findings in `runs/t_a7305d24/findings.jsonl`). A timer ran `muster flush` every minute throughout, so no missing process caused them.

- **16 stops: "task N is still failing after 3 fix rounds".** In none was one finding left unfixed. In 13 the reviewer raised new findings each round, and 15 of the 16 had no p1 left at the limit. The cause is in `pipeline.begin`: every round of the `review` step starts a new reviewer with `reviewer_brief(task, task["base"], …)`, the whole task's diff and nothing about earlier rounds. Each round is a new sweep that finds a different one or two of the real problems. In task 1 of card `t_a7305d24` all seven blocking findings were in the code at round 1; the first review found three.
- **Working together does not stop here.** `skills/build/SKILL.md` step 4 has the same loop and the same cap, but past the cap its controller rules on each open finding (fix it, or park it as a GitHub issue). The pipeline has nobody to rule, so it asks. The coordinator answered nine of these stops with the same words: accepted, parked in an issue, Retry.
- **3 stops: the coder was blocked because a task's Verify could not pass inside the lock**, on code the task had not touched (a test needing the `hermes` executable; one needing Hermes's `agent.redact`). Each was found hours into the build.
- **2 stalls with nothing to tap:** a revision after a send-back never became a re-review (#149, 47 minutes), and an approved merge failed on GitHub's `UNKNOWN` merge state and its request closed (#150).

Followed: `docs/decisions/2026-11-29-forge-muster-merge.md` (the pipeline and its stop question) and `engine/prompts/standards/review.md` (severities).

## Chosen approach

Three changes. The first applies to both ways of building.

1. **Round 1 sweeps; later rounds check the fix.** In the pipeline's `review` step, when `task["rounds"] > 0` the reviewer gets the brief the `branch-rereview` step already uses ("Confirm each finding below is fixed by this change, and that the change breaks nothing else"), with that round's blocking findings and, as base, the head the fix round started from. It reports a finding outside the fix only when it is a p1. This needs the round's findings and the head before the fix kept in the pipeline state until the review starts (`coder_step` clears `feedback` today). `skills/build/SKILL.md` step 4 gets the same rule in words: the first review reads the task's diff, a review after a fix round is handed the earlier findings and the fix's diff. What a later sweep would have found is left to the branch review, which already runs every lens over the whole change.
2. **At the cap, the pipeline rules as the build skill does.** In `pipeline.fix`, when `task["rounds"] > MAX_ROUNDS` and no open finding is a p1: muster opens one GitHub issue holding the open findings (title `[p2] <run title>, task N: findings left at the round limit`, body: each finding's line and `From PR #<n>`), posts its link as a pull request comment the way `tick` posts p3 notes, records it in the task's deviations line, ticks the task and goes on. With a p1 open it stops and asks, as today. If the issue cannot be opened it stops and says why: nothing is dropped silently.
3. **The two retries.** #149: each flush calls `decisions.rereview` for a finished run that has a delivered send-back and a head newer than the one sent back with no review, and the silent return in `adhoc.handle` logs its reason. #150: on `UNKNOWN` outside a rule merge, read the state again a few times over a few seconds (`READBACK_TRIES` exists for the draft case); if it is still unknown the request stays open with its buttons instead of moving to the archive as failed.

Tests: one per change in `engine/tests/`, each failing before its change. `bash hooks/standards.test.sh` covers the copied standards if the review standard changes; `skills/build/SKILL.md` is forge's own file.

## Cut and why

- **Checking each Verify before task 1.** Planned, then cut: no worktree exists before a run's first session, so it needs a new pipeline step with its own session and its own Retry, Skip and Stop, to remove 3 of 22 stops. Parked in an issue.
- **`muster serve`, an always-on process.** Proposed first and withdrawn: the timer already runs, and a faster loop removes none of these stops. It returns with Slack, where a connection needs a process, and for telling a person about a stop when no coordinator session watches.
- **Asking a person when a reviewer reverses an earlier round.** Four stops had this. With change 1 the later reviewer is handed the earlier finding as the thing to confirm, so it cannot demand the opposite. Add detection only if reversals still appear.
- **A task size limit in the plan check.** Large tasks have more to find, but changes 1 and 2 are tried first and measured.
- **A setting for the cap or for what blocks.** Three rounds and "p1 or p2 blocks" stay as they are.

## Open questions

None that block the build. After it ships, count stops per build over the next handed-off builds and compare with 22 in six.

## Deviations
- T1 commit 6cd5ea6 — deviation: none (the implementer skipped the failing-first run; the plan pre-checked that the new tests fail on the unchanged engine) — parked: none
- T2 commit 2370cba — deviation: none (failing-first run skipped by the implementer) — parked: none
- T3 commit ef92a0d — deviation: none — parked: none
- T4 commit 4aa5cf5 — deviation: none — parked: none
- T5 commit 62393d8 — deviation: none (6 of the 9 new tests failed first, not the 7 the plan named; the retry test already passed on the old code) — parked: none
- T6 commit 448d605 — deviation: none — parked: none
- T7 commit 64a27fe — deviation: none — parked: none
- T8 commit 73ce8d3 — deviation: none (the plan said two files but named one; only docs/muster/reference.md was edited) — parked: none
- review commit f871f8a — deviation: parked findings make the verdict not clean; only a recheck's findings park; an unchanged fix round is caught against fix.base; p3 notes survive a recheck; a branch lens may report a parked finding again as a p1; revised logs rereview's reason; setup.md names the issue permission — parked: https://github.com/jasonrr/forge/issues/154 https://github.com/jasonrr/forge/issues/155 https://github.com/jasonrr/forge/issues/156 https://github.com/jasonrr/forge/issues/157
