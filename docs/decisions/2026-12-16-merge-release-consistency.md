# Merge and release consistency

## Problem

Issues #684, #685, #686, #687 and #702 expose inconsistent interpretations of saved checks and release membership. Sandboxed status ignores an unready Merge request; unread or running release CI never asks for help; failed merge checks are polled every minute; check names enter prose unsanitized; timestamp ties omit changes production already holds. Isolated checks reproduced the last omission and CI still marked unstuck after an hour. Follows `2026-12-16-merge-button-only-when-mergeable.md` and the release-request-carries-hand-pushed learning. The current same-second release test protects a later descendant from being released with an earlier target.

## Chosen approach

Revise the existing engine functions and records, with no new service, state machine or second store.

- Use `decisions.unready` for the Sandboxed recommended row as well as its button: temporary waits mean nobody acts; stuck conditions remain the human's move. Add matching reason and text in progress/states. Preserve explicit open questions and automatic merge ownership.
- Use existing CI `since` as the start of continuous non-passing CI (retain it across unread/runs/none transitions) to ask for help after RUN_GRACE (five minutes) of unread or absent CI, and DEPLOY_WAIT (one hour) of running CI. Keep Release now disabled until CI passes; recovery returns the row to its normal actor. Passing CI clears the wait; changing between non-passing kinds cannot restart the clock indefinitely.
- Poll merge readings with failed checks or stuck merge states every ten minutes, keeping one-minute reads while checks can progress and the existing failed-read cooldown. A new head bypasses the old reading. Merge still rechecks GitHub at the tap, so slower polling cannot authorize a bad merge. Status may show a repaired check up to ten minutes late.
- Normalize CI check names at the shared check-name boundary: collapse whitespace, neutralize hidden/control characters using existing display handling, and render Markdown punctuation as literal text in request prose. Cover both newly saved and existing saved readings. Preserve secret redaction; never change names sent to GitHub. Trace result/reason fields too so they cannot bypass the rule.
- For tied merge times not covered by the compare commit list, reuse `release.carried`’s GitHub compare ancestry pattern to establish whether the target actually contains each tied change. Share that proven membership between request contents and begin_deploy. Do not infer ancestry from timestamps or enrollment order. A failed ancestry read leaves the release unmodified for retry; never silently include or drop a candidate. Preserve the existing treatment of earlier timestamps and rollbacks unless the regression evidence requires a change.

Expected rows (existing controls remain):

```text
Waiting
PR #684 cannot merge yet: its checks still run.
[ Merge PR #684 (disabled) ]  [ Send back ]  [ Leave open ]

Your move
PR #685 cannot be released yet: GitHub cannot read CI.
[ Release now (disabled) ]  [ Hold for later ]  [ Don't release ]
```

Scope: `engine/muster/{decisions,release,progress,states}.py`, their callers in track/inbox/status, and existing engine check, release and state-walk tests. Verify both Homes' consumption of actor/unready without adding surface-specific policies. Tests must cover recovery, head changes, stale readings, literal names, tied ancestors versus descendants, answered requests, human pushes and crash replay. Run the full engine suite and lint, relevant contract/surface tests, then independent branch review; resolve every finding in this scope before merge.

## Cut and why

Separate symptom patches leave the same disagreement across callers. A whole-engine rewrite adds migration and unrelated behavior risk without a demonstrated need. New polling state, dependencies and UI-specific readiness logic are unnecessary. No stated requirement is deferred; no new issue substitutes for completing these five fixes.

## Open questions

Approved by the human on 2026-12-16, including the shown rows and timing choices. Zero new defects cannot be guaranteed; regression coverage and independent review are the acceptance evidence.

## Deviations

- T1 commit 830ede09 — deviation: none — not fixed: none
- T2 commit 7d9e75d4 — deviation: none — not fixed: none
- T3 commit 899bc6e3 — deviation: updated downstream output assertions for literal check names and the T1 stuck status words — not fixed: none
- T4 commit 45f421d1 — deviation: none — not fixed: none
