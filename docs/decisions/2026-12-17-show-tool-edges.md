# Show tool edge fixes

> Moved (2026-12-21): the show tool is now jasonrr/show.

Status: approved by Jason on 2026-12-17 through dispatcher t3zk. Issues: #76, #71, #254, #54.

## Findings and scope

Read all four issue bodies and their comment threads. This track changes only show/show.mjs, show tests, the forge-show helper and tests needed for its behavior, and this record. Hooks and pi callers retain their current interfaces. No engine changes or dependencies.

- #76: mirrorFor's duplicate guard and readiness check, and recover's opened guard, require `yes`; an unknown hc answer can replace or kill a working mirror. Require definite `no` to replace it. Recovery must retry unknown answers without opening a second window.
- #71: writeFolder removes staging in finally; a cleanup error overrides successful publication and skips stale-picture cleanup. No later run examines abandoned staging. Separate publication outcome from cleanup warnings; reclaim only staging whose owner is proven dead and whose backups are safe to discard. Preserve interrupted publication and failed-rollback backups, with their paths reported. Never infer that all old .write-* directories are disposable.
- #254: mirror's initial sync copies pictures synchronously before spawning the browser. localPictures deduplicates only within one render, so every new remote version copies all pictures again. Publish the copied page and start the browser first. Fetch pictures asynchronously afterward; retain a per-mirror cache keyed by path and remote size/time, update it only after a successful copy, and retry failed copies. Keep content names and version hashing. Poll picture metadata even when the remote page version has not changed, so overwrites at the same path are noticed.

## The seven findings in #54

1. Still true: open stores the new view before pane commands and writes the page before log splits. A denied update can change the previously displayed page. Stage the proposed view; publish only after required pane operations succeed. On failure, retain the previous stored view and page and close terminals created by this call. Account for irreversible pane closes explicitly; do not claim a transaction over already closed panes.
2. Still true: buildPage runs repo diffs on every table/chart refresh; serve executes commands synchronously in sequence. Resolve diffs once per submitted view, cache their output with the other block data, run due commands asynchronously in parallel, and discard stale results when the view stamp changes. Prevent overlapping ticks. Keep the existing timeout, output cap, error rendering and command approval boundary. open must never start a slow git command: serve owns repo diffs too.
3. Still true: helper writes ack before closeOverlay. Make acknowledgment mean the helper has closed, using the native overlay lifecycle if supported; otherwise retry mod.open once on ack timeout under the existing lock, as the issue proposes. Verify platform behavior before choosing the exact implementation.
4. Still true: helper has width, height and key fallbacks even though both callers supply them. Remove the redundant defaults, retaining validation of malformed entries.
5. Accepted behavior: arbitrary local image/compare reads were explicitly retained in docs/decisions/2026-11-21-forge-show.md, under T6/T7 review (same reach as the agent's own reads). docs/decisions/2026-11-23-show-in-openmausbot.md also explicitly requires local picture copies. Do not add a path gate. Name these decisions in #54's closing comment.
6. Still true: no end-to-end numbered-prompt test. Force fzf absence and exercise the real pick CLI with stdin, checking hc send and snapshot deletion for a valid choice and cancellation.
7. Still true: SIGTERM/window closure can bypass pick's finally. Handle termination and hangup while pick is active, unlink its own snapshot, and exit without sending an answer. Retain the existing old-snapshot cleanup for hard kills.

## Validation and completion

For each actual fix, add a regression test and observe it fail before implementation. Use existing fake hc/herdr-app/browser rigs and filesystem fault injection. Cover unknown mirror answers at each guard, slow/failed/replaced picture copies, metadata changes, publication/rollback/cleanup failures, unchanged diff command counts, concurrent refresh commands, stale completions, helper timeout race, numbered input and terminated picker cleanup. Audit every caller of changed functions.

Run node --test show/*.test.mjs once to a saved log, then affected pi tests, shared glossary/standards checks and helper mod validation. No engine suite is needed when engine/ has no changes. Run forge:review-branch, rebase on fresh origin/main, address conflicts and recheck affected behavior before merging. PR body includes Closes #76, Closes #71, Closes #254 and Closes #54 on separate lines; #54 gets a comment accounting for each item.

## Trade-offs

Keep this as fixes to existing functions and protocols. No daemon, dependency, credential flow or new configuration. Staging cleanup must prefer preserving uncertain backups over reclaiming space; hard-killed picker snapshots still rely on later pruning. Remote file metadata is a practical cache key rather than a content proof. Implementation details above remain subject to tests and platform verification; a required behavior change outside this scope returns to the owner.

## Deviations

- T1 commits 6ba1c3b2, e96b52c0 — deviation: owned subprocess groups are cancelled and reaped on mirror shutdown; high precision stat avoids same-size rapid-overwrite cache misses — not fixed: none.

- T2 commit 1b2535b8 — deviation: stale-picture removal and enumeration also warn after successful publication, preventing the same false failure beyond staging cleanup — not fixed: none.

- T3 commit 5f93c1a6 — deviation: helper lock ownership uses exact PID-named file removal to prevent competing stale reclamation; page publication waits accept newer pages while superseded logs exit without executing the wrong block — not fixed: none.

- review commit 3d9d8746 — deviation: helper lock ownership is published atomically in a populated directory, eliminating the hard-kill ownerless-lock gap; question-only success includes retained-backup warnings — not fixed: none.

- review commit 60c06e9b — deviation: open and serve share the existing owner-proven lock implementation per page for final stamp-check/publication exclusion; lock cleanup warns without masking successful publication or its original failure — not fixed: none.

- review commits 3f229a93, 5751d56c — deviation: asynchronous commands count raw output bytes and decode complete streams, preserving UTF-8 boundaries without inflating invalid-byte output limits — not fixed: none.
