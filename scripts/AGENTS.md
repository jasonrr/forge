# Scripts: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too.

## Install script

Install script: `scripts/install.sh` installs uv when missing and runs `scripts/install.py` (a uv script; `questionary` is its one package), which installs everything forge and muster need on a Mac for the picked agents and multiplexers (design `docs/decisions/2026-12-14-install-script.md`). It is forge-side: it imports nothing from `engine/` and runs every part as a command. `class Machine` is its one seam to the machine, and `scripts/install.test.py` (plain `python3`, standard library, Python 3.9 syntax, no questionary) passes a stand-in for it. Its adapter and `srt` versions are constants that the test holds equal to `docs/muster/setup.md`: change both together, with `PINNED` in `engine/muster/relay.py`. A new tool to install is a new `Part` in `PARTS`, in run order.

`forge restart [home|relay] [--agents]` (the launcher, `scripts/forge_update.py`) restarts web Home's launchd agent and `muster serve` (`muster serve --restart`); `--agents` also restarts each idle relay agent (`muster relay restart <id> --idle`), and skips one that is not idle (design `docs/decisions/2026-12-18-forge-restart.md`).

## Show

Show: the show tool (charts and pages beside an agent in the Herdr desktop app) is its own repository, `jasonrr/show` (design `docs/decisions/2026-12-21-split-show.md`), and no forge file holds its code. Forge knows only its address and its folder, `~/.local/share/show`: `scripts/install.py` has the optional part `show` (offered with the Herdr desktop app) that clones or pulls it and runs its `install.sh`, and `forge update` (`show_update` in `scripts/forge_update.py`) does the same when the folder exists. Forge does not detect show at run time; without it an agent has no show tool and answers in text.
