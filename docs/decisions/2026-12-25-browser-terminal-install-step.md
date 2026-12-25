# The install script sets up the browser terminal as an optional step

Date: 2026-12-25. Status: approved by the person on 2026-12-25.

## Problem

`/forge:terminal` (design `docs/decisions/2026-12-25-person-runs-a-command.md`) starts a command that needs the person in a terminal of its own and puts a link to that terminal in the request on Home. The link works only after a setup that `docs/install.md` ("A terminal in the browser (optional)") gives as steps to do by hand: install `ttyd`, keep it running with a password and the right flags, share its port on the tailnet, and write its address to `~/.forge/person-terminal`. The person asked for this as an optional step of the install script. A wrong `ttyd` line is a security fault (a web page in the browser could type into every terminal), so the script must write the line, not the person.

## Chosen approach

One new optional part in `scripts/install.py`, built as `scripts/AGENTS.md` says ("A new tool to install is a new `Part` in `PARTS`"), after the `home` and `tailnet` parts. It follows the optional part `show` (a question in `ask_answers`, `optional=True`), `home_act` and `plist()` for the launchd agent, and `tailnet_check`/`tailnet_act` for the tailnet. Every action goes through `class Machine`, and `scripts/install.test.py` covers it with its stand-in.

- **Question.** After the web Home question, only when a picked multiplexer has a link (the Herdr desktop app, tmux or the herdr TUI): "A terminal in the browser, to finish a command an agent cannot run (a sudo password, a login) from Home or your phone?" It starts from what is on the machine (the launchd agent is there).
- **What the part does, in order.** It stops and reports at the first step that fails.
  1. Install `ttyd` with `brew install ttyd` when `ttyd` is not on the PATH. With no `brew`, the part cannot be done here: say so.
  2. Ask the person for a password with a hidden prompt (`questionary`'s password question, through the script's ask seam) and write the one line `forge:<password>` to `~/.forge/person-terminal-credential`, mode 0600. A file that is already there is kept and nothing is asked. The password is never printed, never logged and never in the launchd file.
  3. Write `~/.forge/person-terminal.sh`, mode 0700: it waits until the credential file is there and not empty, then `exec`s `ttyd` for the multiplexer that starts new work. The lines are exactly those of `docs/install.md`, with the credential read from the file:
     - Herdr desktop app, port 7681: `ttyd -W -O -a -c "$(cat <file>)" -i 127.0.0.1 -p 7681 sh -c 'exec hc attach -- "$1"' sh`
     - tmux, port 7682: `env -u TMUX ttyd -W -O -a -c "$(cat <file>)" -i 127.0.0.1 -p 7682 sh -c 'exec tmux attach -t "$1"' sh`
     - herdr TUI, port 7683: `ttyd -W -O -c "$(cat <file>)" -i 127.0.0.1 -p 7683 herdr`
     `-O`, `-c` and the one-argument `sh -c` form are the security controls: a test holds each of them in the written file.
  4. Write and load the launchd agent `com.forge.person-terminal` (`/bin/sh <that script>`, the installer's PATH, RunAtLoad, KeepAlive, a log under `~/Library/Logs`), the way the `home` part loads web Home's.
  5. When the `tailnet` part shares web Home (the person gave Tailscale logins), share the terminal's port the same way: `tailscale serve --bg --https=<port> http://127.0.0.1:<port>`, unless `tailscale serve status` already names that port.
  6. Write the multiplexer's line in `~/.forge/person-terminal`: `<multiplexer> <address>`, with the names `herdr-app`, `tmux` and `herdr` that the Link lines of `multiplexers/*.md` read. The address is `https://<tailnet name>:<port>` when step 5 shared it, else `http://127.0.0.1:<port>`. Other lines of the file stay.
- **Check.** Done when `ttyd` is on the PATH, the launchd agent is loaded, the credential file is there and the multiplexer's line is in `~/.forge/person-terminal`.
- **Docs.** The section in `docs/install.md` says first that `scripts/install.sh` offers this step, and keeps the steps by hand below it. `scripts/AGENTS.md` gets one line for the part.

Evidence, verified on the person's machine on 2026-12-25 (ttyd 1.7.7, by hand, with this wrapper script, launchd agent and port 7681): with no password the page answers 401 on `127.0.0.1` and on the tailnet address; with it 200; the websocket is accepted from the page's own origin through `tailscale serve` and refused from another origin; a link `?arg=<name>` opened that one terminal and typing reached it.

## Cut and why

- **Orca and Rex:** no part. They have no link (`multiplexers/orca.md`, `rex.md`).
- **A `--remove` for the part, and a step in `forge update` or `forge restart`:** cut. Nothing breaks: the doc gives the two lines that remove it (`launchctl bootout`, `tailscale serve --https=<port> off`).
- **More than one multiplexer at once:** the part sets up the one that starts new work. A second one is the steps by hand.
- **A password the script makes up:** cut. The person chooses it, so they know it when the browser asks.

## Open questions

- None.

## Deviations

- T1 commit a56a9c9 — deviation: none — not fixed: none
- T2 commit 89606f6 — deviation: 1 fix round after a failed check or a review finding — not fixed: notes in the pull request comment "Task 2: notes from the review, not fixed"
- T3 commit 6931482 — deviation: none — not fixed: none
- T4 commit c613f14 — deviation: none — not fixed: notes in the pull request comment "Task 4: notes from the review, not fixed"
