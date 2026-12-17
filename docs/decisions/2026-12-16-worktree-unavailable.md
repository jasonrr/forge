# Retain a Full access run while its worktree is unavailable (#455)

## Problem

track.sweep and adhoc.launch_run interpret a missing directory as permanent removal and archive its run. A brief move or unmounted volume therefore ends the run irreversibly. track.answer also labels it ended before removal is proven.

## Chosen approach

Approved by the human in this conversation. Use Git's native worktree registration as removal evidence, through the existing multiplexers.git_worktrees helper. A missing directory that remains registered is unavailable, not ended. Unreadable evidence keeps the run. Resume the same run when the original directory returns and its recorded identity (including nonce/branch) is validated. Reusing the path for a different worktree must not resume the old run. (Changed 2026-12-16: the branch is not part of the identity. A worktree on a detached `HEAD` or another branch is still the run's worktree, by its Git link and nonce; a run whose agent ran `git checkout origin/main` read as unavailable.)

Only confirmed unregistration permits automatic retirement, with the existing unsettled-release checks preserved. Apply the rule to sweep and launch-time branch ownership, not just display. Explicit Archive remains available. Block actions requiring the unavailable worktree; do not end questions or delivery records merely because a directory is inaccessible. Already pending releases retain their existing rules.

Home shows `Worktree unavailable — run retained`, with guidance `Restore the folder or mount, or explicitly archive this run.` The run stays visible. Existing controls provide restoration-independent actions; no new form is required.

Follow the existing track nonce identity, multiplexers.git_worktrees, and release.unsettled ownership patterns. Prior art: 2026-12-09-full-access-engine-record, 2026-12-14-full-access-release, and full-access-release-faults. A scratch Git probe confirmed registration survives a directory rename and explicit worktree removal unregisters it.

## Cut and why

No grace timer, resurrection of archived runs, separate registry, dependency or background process. Native registration distinguishes temporary disappearance without arbitrary time limits. A deleted folder with stale registration stays visible until registration is removed or the person archives the run; this trade-off was explicitly approved.

## Open questions

None. Missing or unreadable identity must not authorize acting on a replacement folder, retirement or branch takeover. PR closes #455 only after the complete absence/return, unregistration, unreadable evidence and launch-ownership cases pass.

## Deviations

- T1 commit 554f3172 — deviation: status requests reuse the snapshot's presence result through inbox.py, and the Home contract test accepts the additive field — not fixed: none
- T1 commit 5e3d3248 — deviation: preserve line endings in the shared command reader for the NUL-delimited Git registry — not fixed: none
- T2 commit e75420c9 — deviation: implemented in this session after two build workers returned without edits — not fixed: none
- T2 commit 0a9b7a04 — deviation: accept incomplete Full access identity in engine status and Home, and resolve relative Git links with path bytes preserved — not fixed: none
- review commit f9b07cb2 — deviation: compare Git's listing with its native admin directories to detect silently omitted registrations, and check the approval screen after reading worktree identity — not fixed: none
- review commit 6c662aff — deviation: keep the original-session and proposal-revision checks last after worktree reads — not fixed: none
