# Run tests where they catch a change

## Problem

The last 100 merged pull requests started 436 PR workflows and 100 more on main. Home's state searches and browser interactions have become two of the slowest checks. A track should get fast feedback during work and evidence for its finished change before merge.

## Chosen approach

Use Forge's existing task checks and plan removal. A draft adding a plan gets cheap checks. Its review push removes the plan, so CI runs affected suites before yolo waits, including on a draft. A change without a plan gets affected checks directly. Keep complete CI on main and manual runs for release, following the December 4 and 11 CI decisions. Keep conservative coverage for shared changes, renames and unknown paths, following the off-list failures in the test learnings. Define the local review suite here in this repo. Keep local-only checks where relevant.

Keep focused Home regressions during development, exhaustive state searches on main and a full local command. Stop searches for deliberately inserted faults once proved. Keep checks that require complete reachability. Replace artificial timer waits with controlled time where practical. Separate browser layout and interaction checks so they can run alongside each other and Node. Preserve viewport-specific behavior and checks that need a real browser.

## Cut and why

No new service, cache or checklist. No blanket skip of drafts, since yolo waits before marking ready. No removal of distinct regression checks for speed.

## Open questions

None.

## Deviations

- T1 commit 0c16e908 — deviation: none — not fixed: none
- T2 commit 5e67040d — deviation: none — not fixed: none
- T3 commit 3faa94e7 — deviation: 276710f1 followed by shared fixture coverage in 3faa94e7 — not fixed: none
