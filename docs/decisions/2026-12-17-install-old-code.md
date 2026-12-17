# Install and old code

## Problem

#655 persists temporary worktree paths in Herdr keys and mod links. #622 runs downloaded Bash scripts with sh. #624 reports an unchecked dry-run as successful when tick is locked. #429 leaves Home running code older than its checkout.

## Chosen approach

Approved by Jason via dispatcher t3zk on 2026-12-17. Resolve stable main-checkout paths for installed Herdr links and keys when the required files exist; preserve standalone installs and legacy-link retirement. Run downloaded installers with Bash; this supersedes any sh invocation in the earlier install-script decision. A busy tick dry-run reports an explicit unsuccessful result outside the installer's accepted 0/1 codes; ordinary timer ticks keep their no-op success. Home shows a visible code-change warning with restart guidance, without restarting itself or interrupting forms and chats. Compare the server's startup source snapshot with its checkout and include the warning in live page redraws.

Follows scripts/web-home.sh path resolution, scripts/install.py Machine seam, engine/tests/test_core.py held-lock test, home/server.js live draw/check and page.js warning styles. Prior art: docs/decisions/2026-12-14-install-script.md, 2026-12-06-web-home.md, 2026-12-15-web-home-live-and-edit.md and docs/learnings.md forge-keys-web-home.

## Cut and why

No automatic restart, new dependency, process or setting. The warning satisfies #429 without ending a chat or losing a form. Keep all four issue requirements in one PR.

## Open questions

None.

## Deviations

- T1 commit 3ebbfce2 — deviation: none — not fixed: none
- T2 commit 11275775 — deviation: none — not fixed: none
- T3 commit e6f3b5cb — deviation: none; one concurrent installer run failed an unrelated updater fixture, which passed in isolation and in the parent's full run — not fixed: none
- T4 commit 6d535e9e — deviation: none — not fixed: none
- review commit 783cf88c — deviation: warning visibility updates independently before the existing busy-input hold, and remains visible in the narrow Track rail; this completes the planned warning without replacing drafts — not fixed: none
