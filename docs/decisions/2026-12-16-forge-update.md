# Update installed Forge integrations with `forge update`

Date: 2026-12-16. Status: approved (Jason: “That sounds good, go ahead with forge update.”).

## Problem

The installer fills in what is missing. Release now publishes Forge, and `scripts/publish.sh` also refreshes some local plugin caches. Neither is a command a person can use on any installed machine to bring all its Forge integrations up to date without also redoing setup or publishing a release.

## Chosen approach

Install `forge` from the existing macOS bootstrap. `forge update --check` reports without changing the installation; `forge update` applies the same plan and verifies results. A thin `update` skill calls the same command and tells the person how to reload. No `muster` dependency for updating the harness plugins. Share discovery and actions with `scripts/install.py` and the existing integration installers; leave release behavior alone.

Update only Forge integrations already present: Claude Code, Codex, and omp plugins follow `production`, and the pi package, editable muster, linked Herdr mods, and Web Home follow the main checkout. Detect the installed source rather than relying on the current directory. Include installed relay adapters at Forge's tested pins. Check every installed harness and supported multiplexer against known Forge requirements; upgrade only for compatibility, through a native updater when its ownership and safety are known. Give a specific manual step otherwise. Do not report current when a source or required version cannot be checked. Do not install a missing optional integration, change sign-ins, trust, scopes, links to custom sources, or Home settings, or publish anything.

Only fast-forward the recognized, clean main installation checkout. Refuse dirty, diverged, or foreign sources; keep doing independent updates and report partial failure. Do not restart live agents or terminal runtimes. Distinguish new files on disk from code loaded in an existing process; list the exact reload when one is necessary. In particular, Orca's service restart ends its terminals.

Follows `2026-12-14-install-script.md`, `2026-12-14-acp-relay.md`, and `docs/learnings.md` on Codex's separate marketplace snapshot and installed plugin, Herdr mod reloads, and Orca's CLI/runtime version mismatch.

## Cut and why

No package manager of our own, forced app upgrades, fleet updates, automatic reload of live sessions, setup prompts, or release command changes. A spec for newest upstream binaries is not needed to keep Forge compatible.

## Open questions

None.

## Deviations

- T1 commit 94ecfde51e — deviation: suppress ancestry overrides, reject index entries that hide edits, disable clean filters during status, and recheck `main` after target validation — not fixed: none.
- T2 commit f187a2ba23 — deviation: isolate `uv pip` from destination overrides and quarantine only identified uninstall debris on retry; refuse custom tool receipts — not fixed: none.
- T3 commit 3b54d8edb7 — deviation: verify only Codex's exact native snapshot receipt, check ancestry and all replaceable cache data before native actions, and refuse omp registry migration (including dotenv-selected profiles). Native omp 19.7 can rewrite tracked Forge symlinks when materializing its cache; that cache is dirty and stays manual — not fixed: none.
- T4 commit abd7bd235d — deviation: read bootstrap links when absent from `PATH`, preserve relative interpreter search for harness probes but not isolated Git, and recheck npm ownership immediately before installation — not fixed: none.
- T5 commit a00e343158 — deviation: require a proved primary checkout and an executable launcher before linking, and guard the README's invocations against a collision at the installed path itself — not fixed: none.
- review commit 6b4dc237fb — deviation: verify the Git refs in replaceable Codex and omp caches, including tracking refs, so a clean checked-out branch cannot hide unpublished work — not fixed: none.
