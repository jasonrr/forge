# CI, and releases through a production branch

## Problem

`scripts/publish.sh` runs every test before each release, one at a time, and takes about 10 minutes (measured for v0.21.3: 618 s). About 4 to 5 minutes are the live Hermes cases in `engine/tests/test_kanban_contract.py` (`KANBAN_LIVE=1`), about 3 minutes are the rest of the engine suite, 48 s the show tests. The repo has no CI, so nothing tests a pull request on GitHub. Installed copies follow `main`.

The human wants CI, releases that do not repeat 10 minutes of tests, and releases tied to pushes to `production`, as `docs/decisions/2026-11-29-forge-muster-merge.md` (**Release**, **Live**) describes: a release only fast-forwards the deploy branch to a commit of `main`, and GitHub Actions does the deploy.

## Chosen approach

1. **CI** (`.github/workflows/ci.yml`) on pull requests, pushes to `main` and `workflow_dispatch`, with a read-only token. It runs the JavaScript and shell tests, and the engine suite with pytest-xdist, a checkout of NousResearch/hermes-agent at commit `18ea42187cb1edc6676a11688065743111b26e38` (the commit this machine's Hermes is based on) in `HERMES_AGENT_DIR`. Measured in a 4-CPU Linux container: 26 s and 32 s. The engine tests that fail on Linux are fixed, one of them by a real fix: `progress.touch` let two events tie on a coarse file clock.
2. **No version numbers.** `.claude-plugin/plugin.json` loses `version`, so Claude Code uses the commit id and every release is new. The other manifests keep 0.21.3 and it no longer changes: Codex and omp reinstall the same version (tested in scratch homes). The release tags and the patch, minor and major choice go away. The human chose this: with a next version committed after each release, two changes merged before the first release shared a number, and Claude Code skipped the second. The show watcher compared forge versions to replace an older copy of itself; it compares its file's time instead.
3. **`scripts/publish.sh`** ("ship it"): refuses unless on a clean `main` at `origin/main` that holds all of `production`; requires a passed CI run for that commit (waits for one still running); runs `herdr-app check`; runs the live Hermes cases only when `ledger.py`, `core.py` or that test file changed since `production`; fast-forwards `production`, never with force; refreshes the local installs as today. `.github/workflows/release.yml`, on a push to `production`, checks that CI passed on that commit: that is the deploy run muster follows.
4. **Installs follow `production`.** The plugin entry in `.claude-plugin/marketplace.json` gets a GitHub source with `ref: production`. Tested with real Claude Code and omp in scratch homes: an existing install moves over by itself, then changes only when `production` moves. Codex takes `jasonrr/forge@production`.
5. **Release now in Home.** Add `deploy_branch = ["jasonrr/forge=production"]` and a `live_check` that refreshes the Claude install and compares its version with the one at `LIVE_SHA` to the operator's `~/.muster/config.toml`, keeping its comments. This is a step on the human's machine, not in the repo. Document both values.

`production` starts at v0.21.3 and must exist before this merges, or installs cannot resolve it. The first release through it is the live proof.
Update **Shipping** in `AGENTS.md`.

## Cut and why

- Pull requests into `production`, and cherry-picks: each gives `production` a commit `main` does not have.
- Live Hermes cases in CI: they need a full Hermes install (about 1.2 GB). Release now does not run them; accepted.
- Branch protection, GitHub Release pages, a required-checks setup: nothing breaks without them.
- A shared Hermes home for the live cases: tried, and the file still took just under 5 minutes.

## Open questions

None.

## Deviations

- T1 commit d6ef1e1 — deviation: none — parked: none
- T2 commit e7143af — deviation: the never-downgrade test uses a larger number, because the version is now a file time — parked: none
- T3 commit 7f71d4f — deviation: none — parked: none
- T4 commit 7b39d0e — deviation: none — parked: none
- T5 commit 8aec864 — deviation: the controller corrected the workflow names in AGENTS.md — parked: none
- review commit — deviation: docs only: AGENTS.md, README.md and the engine manual say that pi, Hermes and an editable muster follow main, and when publish.sh sets KANBAN_LIVE — parked: see the pull request's findings comment
