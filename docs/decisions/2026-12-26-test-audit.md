# Close the high-priority gaps in the test audit

## Problem

The audit found green tests despite early release-code expiry, successful exit on refused publication, partial race results, split test groups and missing observations in a repeated state walk. A blocked revision merged by hand also fails an old expectation after the second flush.

## Chosen approach

Change only the tests. Check the rolling window with the existing clock, both the exit and remote branch in the bare repository, every concurrent caller, and the final state after two flushes. Verify five and six partitions independently of the grouping key. Give the changed-word walk its own observations. Repeat the faults in disposable copies to prove each test detects its failure.

Follow the CI and production releases decision of December 4, the facts in fields decision of December 13, the test scope decision of December 24 and the test learnings on bounded waits, isolated experiments and grouped workers.

## Cut and why

No changes to shipped behavior, CI infrastructure or live services. Lower-priority audit findings stay separate so the high-priority changes can be reviewed together.

## Open questions

None.

## Deviations

- T1 commit 84bd8aaf — deviation: none — not fixed: none
- T2 commit cceee1e1 — deviation: none — not fixed: none
- T3 commit 79e6c903 — deviation: none — not fixed: none
