# One plan reviewer checks the design and the evidence

## Problem

[Issue #940](https://github.com/jasonrr/forge/issues/940) started with the cost of two plan reviewers. The first trials in [Behaviour tests](2026-12-23-behaviour-tests.md) scored known bugs after the build. They did not show which checks a review would add. On 24 December we compared three read-only approaches on ten identical historical plans, three rounds each. Five plans exposed their target defect. The pair found it 11 times in 15 opportunities and proposed a matching check four times. State tracing alone scored 8 and 8. One combined reviewer scored 11 and 11. It averaged 109 seconds and $0.59 at list prices against 86 seconds and $0.81 for the pair. Both secret-handling defects surfaced only once each with the combined prompt. Repeated reviews of five plans tell us little about future builds or which checks coders will use.

## Chosen approach

The human approved replacing the pair in Forge and muster. Keep the planner's reread and validation. One reviewer treats the plan as shipped code, checks requirements and invariants, and traces state changes through interruptions, retries and downstream effects. Ask how every planned check could pass while the user's goal still fails. Distinguish defective behavior from missing proof. For each, give a setup, action and observable expected result. The planner puts the check in the relevant task and raises scope conflicts for a human decision.

Keep the existing fix rounds, rechecks, stops, notes, task and branch reviews. Finish reviews already started under the old rules. Follow [Stops, states and rechecks](2026-12-17-stops-states-and-rechecks.md) and the run recovery lesson about reading session records after a crash. Keep both the old pair and no review selectable only in temporary behaviour-test copies.

## Cut and why

Drop the separate ambiguity pass. It added no unique primary hit in the comparison. Use the existing findings and task steps so the coder gets the check without a new record or another review stage.

## Open questions

None for this change.

## Deviations

- T1 commit a14a53da — deviation: none — not fixed: none
- T2 commit 36411a08 — deviation: none — not fixed: none
