# Split the show tool into its own repository

## Problem

The show tool draws pages beside an agent session in the Herdr desktop app. It lives in forge, but forge does not need it: no skill, no engine code and no web Home code calls it. Its files make the forge documents longer and its install steps are mixed into forge's scripts. The human asked for show to be its own repository, with forge still working when show is not installed, and with forge able to offer the install.

Read for this design: `show/AGENTS.md`, `show/README.md`, `docs/decisions/2026-12-14-install-script.md`, `docs/decisions/2026-12-16-forge-update.md`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, and a scan of every reference to show in the repository.

## Chosen approach

Two changes, in this order. The human answered questions 1 to 6; each other choice below is marked (choice).

**1. New public repository `jasonrr/show`.** A fresh copy, one first commit that names the forge commit it came from (no history carried). It holds:

- `show/` (`show.mjs`, `blocks.mjs`, `page.mjs`, tests, notices), `hooks/show.js`, `pi/extensions/show.ts` and its test, `herdr/mods/show/`, `openmausbot/show/`. The folder layout stays as in forge, so the relative imports hold (choice).
- A Claude Code plugin named `show` (`.claude-plugin/plugin.json`, `marketplace.json`, a hooks file whose `modules` names `hooks/show.js`). The module registers the tool, `session.start` and `prompt.compose` itself; forge's `hooks/forge.js` did that before. The tool is then `mcp__show__show`. A pi and omp package (`package.json`, `pi.extensions`). No Codex plugin: show has no Codex tool.
- `install.sh` (choice): adds the plugin for each of claude, omp and pi that is on the PATH, links the Herdr mod, and takes `--watch` and `--openmausbot` (the parts that were in `scripts/install-herdr-mod.sh --watch` and `scripts/install-openmausbot-skill.sh`). It removes the old `forge-show` mod link and skill link, stops the old watcher, and moves `~/.cache/forge/show` to `~/.cache/show` once when the new folder is absent. The watcher start that `hooks/session-start.sh` did moves into the module's `session.start` handler.
- Names without forge: mod `show`, folder `~/.cache/show`, variables `SHOW_*`, page folder `.show/`, bot skill `show`, watcher `show-watch`, prompt section `show:drawing`. No alias for an old name.
- CI: `node --test show/*.test.mjs` and the pi extension test. Installs follow `main`; there is no `production` branch (choice).
- `README.md`, `AGENTS.md` and the terms Page and Hidden page from forge's `GLOSSARY.md`. Issue #839 (the picker types the pick with `hc send`) is transferred there. The split changes no behaviour.

**2. One forge pull request, after show is installed and seen to work on this machine.**

- Delete `show/`, `hooks/show.js`, `pi/extensions/show.ts` and its test, `herdr/mods/forge-show/`, `openmausbot/forge-show/`.
- Remove show from: `hooks/forge.js` (inbox only), `package.json`, `hooks/session-start.sh`, `scripts/install-herdr-mod.sh` (links `forge-open` only; `--watch` goes), `scripts/install-openmausbot-skill.sh`, `scripts/forge_update.py` (`MOD_PATHS`, `CODEX_TREES`), `scripts/publish.sh`, the CI job `show` (`hooks/inbox.test.mjs` moves to the `forge` job), and each test that holds those. The parts of `show/skill.test.mjs` that test the `forge-muster` pack stay in forge as a script test.
- Add one optional part to `scripts/install.py`, offered when the Herdr desktop app is picked: "Install show". It clones `https://github.com/jasonrr/show` to `~/.local/share/show` (or pulls it) and runs its `install.sh`. `forge update` does the same pull and run when that folder exists. This is all forge knows of show: one address, one folder, one command (choice).
- Fallback: none is built. Without show an agent has no show tool and no "Drawing results" prompt section, so it answers in text. Nothing in forge fails.
- Documents: remove show from `AGENTS.md`, `GLOSSARY.md`, `README.md`, `hooks/README.md`, `docs/surfaces.md` (with its test), `docs/review-lenses.md`; `docs/install.md` gets one short section "Show (optional)" with the link. The show decisions in `docs/decisions/` stay and get one line `> Moved (2026-12-21): the show tool is now jasonrr/show.` The no-typed-input decision gets a `> Superseded in part` line: show is no longer forge code, and #839 moved.
- Release forge only after show is installed on each machine that uses it, or the show tool is gone there until the installer runs.

## Cut and why

- Code in forge that detects show at run time: nothing in forge calls show, so nothing can break.
- An install offer during a session: the human chose the installer only.
- Git history in the new repository: the human chose a fresh copy; the history stays in forge.
- A fix of #839 in the split: the human chose to move the issue. It needs its own design for claude, pi and omp.
- Aliases for the old tool name, variables and folders: one person uses the tool; the installer migrates once.
- A `production` branch and a publish script for show: no second machine class needs a gated release.

## Open questions

- None that blocks the plan. The plan must check with a live call that a second plugin's hooks module can register `session.start` and a tool beside forge's (documented behaviour of Claude Code plugins; the easel plugin on this machine does it).

## Deviations

- T1 commit 98ce41cf — deviation: none — not fixed: none
- T2 commit 39ef3011 — deviation: none — not fixed: none
- T3 commit 04e93214 — deviation: none — not fixed: none
- T4 commit 852466ab — deviation: none — not fixed: none
- T5 commit 5fa7d5a8 — deviation: none — not fixed: none
- T6 commit dbe5c3ed, fix 8ed8327c — deviation: `install.sh --check` (and a run with no terminal) counts show's always-old row as fine for the exit code, else a complete machine with show never exits 0; the part title is now "Link the Herdr mod" — not fixed: none
- T7 commit 0c2c02a7 — deviation: none — not fixed: none
- T8 commit 2e824faa — deviation: none — not fixed: none
- T9 commit a875199d — deviation: none — not fixed: none
- review commit 3ce0fe1d — deviation: the installer's Herdr mod check says missing while this checkout's old forge-show link is there, so an installer run removes it; three document lines name one Herdr mod — not fixed: https://github.com/jasonrr/forge/issues/843
