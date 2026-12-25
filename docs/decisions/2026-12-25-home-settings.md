# Configure Forge from Home

## Problem

Adding a repository or changing how agents work requires a terminal and knowledge of several files. Someone using Home needs to see which settings affect one repo, this browser, the whole machine or teammates.

## Chosen approach

Build the approved [19 previews](2026-12-25-home-settings-mockup/settings.html) in /settings. Ship the General sections, repository tabs, three ways to add a repo, first setup, reviews, conflict resolution and feedback. The index is for review only. Use Home’s theme, a settings rail and a phone menu. Explain each choice in terms of what it changes. Keep internal command names out of product copy. The user reviews the working screens before merge.

Use the existing standalone configuration, validation, backup and main-branch reader. New repos always appear in Home. Default to tracking on, automatic routing off and a personal file. Preserve existing choices including legacy inheritance. Preview shared changes and open a PR against the branch Forge reads. Local Git excludes keep personal settings private. Save only changed fields and surface concurrent edits and partial failures. Keep setup and theme usable before the first run. For release automation use the scriptless release origin and existing code checker. Setting the code stays in the terminal. Reuse the installed Home service for machine options and restart after confirmation. No live config writes during testing.

Follow the Dec 2 configure, Dec 3 one-reader, Dec 18 client, Dec 24 filters and Dec 25 independent tracking decisions and Home lessons about clipped menus and showing refusal reasons. Documented [GitHub cloning](https://cli.github.com/manual/gh_repo_clone) and [Tailscale Serve](https://tailscale.com/kb/1242/tailscale-serve) match local help. Use [Git commit-tree](https://git-scm.com/docs/git-commit-tree) or GitHub’s native commit API so publishing never stages a person’s edits. Verify these paths with fixtures before deployment.

## Cut and why

No second settings store or new inheritance rules. No raw file editor or new service. Existing personal and team files remain authoritative.

## Open questions

None for implementation. Working copy and interaction review before merge.

## Deviations

- T1 commit 1b78b7e4 — deviation: none — not fixed: none
- T2 commit 6306202d — deviation: none — not fixed: none
- T3 commit 7ff53801 — deviation: Added configured and checkout identity to repo reads so setup preserves existing choices — not fixed: none
- T4 commit 362e0582 — deviation: Registered the Settings app in the CSS coverage test — not fixed: none
- review commit 29c3fbb0 — deviation: Home uses its existing document writer for personal settings so concurrent saves retain the displaced file — not fixed: none
- review commit f62b22ac — deviation: Recovery files stay in Git’s info directory to avoid repository ignore overrides. Port choices keep the app and release origins separate across successive restarts — not fixed: none
