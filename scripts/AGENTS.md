# Scripts: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

## Install script

Install script: `scripts/install.sh` installs uv when missing and runs `scripts/install.py` (a uv script; `questionary` is its one package), which installs everything forge and muster need on a Mac for the picked agents and multiplexers (design `docs/decisions/2026-12-14-install-script.md`). It is forge-side: it imports nothing from `engine/` and runs every part as a command. `class Machine` is its one seam to the machine, and `scripts/install.test.py` (plain `python3`, standard library, Python 3.9 syntax, no questionary) passes a stand-in for it. Its adapter and `srt` versions are constants that the test holds equal to `docs/muster/setup.md`: change both together, with `PINNED` in `engine/muster/relay.py`. A new tool to install is a new `Part` in `PARTS`, in run order.

The optional part `terminal` sets up the terminal in the browser (design `docs/decisions/2026-12-25-browser-terminal-install-step.md`): its `ttyd` lines are `TERMINALS` in `scripts/install.py`, and the test holds them equal to `docs/install.md`. The check compares the whole script and launchd agent with what the part writes, so a changed line is written again. Never drop `-O`, `-c`, `-d 3` or the one-argument `sh -c` form from a line: they keep other web pages out of the person's terminals and the password out of the log.

`forge restart [home|relay] [--agents]` (the launcher, `scripts/forge_update.py`) restarts web Home's launchd agent and `muster serve` (`muster serve --restart`). After `muster serve` it ends each idle Forge Assistant (`muster relay end-assistants`, whose lines it prints as they are); its next message opens the same chat with the new code. Exit 2 from that command is an older muster: one `skipped:` line, no failure. `--agents` also restarts each idle relay agent (`muster relay restart <id> --idle`), and skips one that is not idle or that answers `works in the background: …` (design `docs/decisions/2026-12-18-forge-restart.md`).

## Released archive

`scripts/forge_package.py` is the standalone macOS bootstrap and the updater’s archive installer. A package lives at `~/.local/share/forge/app` with a `.forge-revision` file naming the production commit. Keep unrelated files in the parent folder, including the updater lock, untouched. A developer checkout continues to use main. Exercise both paths in scratch homes with `python3 scripts/package.test.py`, `python3 scripts/install.test.py` and `bash scripts/check-engine-install.sh`.

## Show

Show: the show tool (charts and pages beside an agent in the Herdr desktop app) is its own repository, `jasonrr/show` (design `docs/decisions/2026-12-21-split-show.md`), and no forge file holds its code. Forge knows only its address and its folder, `~/.local/share/show`: `scripts/install.py` has the optional part `show` (offered with the Herdr desktop app) that clones or pulls it and runs its `install.sh`, and `forge update` (`show_update` in `scripts/forge_update.py`) does the same when the folder exists. Forge does not detect show at run time; without it an agent has no show tool and answers in text.
