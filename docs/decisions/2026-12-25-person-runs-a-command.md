# The person runs a command for an agent without a stop in the work

Issue: #978. Date: 2026-12-25. Status: approved by the person on 2026-12-25.

## Problem

An agent sometimes cannot run a command itself: `sudo` wants a password, or the command wants a real terminal (`gh auth login`, a full-screen program). Today the agent writes "please run X" as plain text and ends its turn. Nothing catches this: the track hook only blocks a turn that ends in `?` (`hooks/track.sh`). Home shows the agent as "waiting". The person must find a terminal on that machine, go to the right folder, run the command, then tell the agent the result by hand. No skill tells an agent what to do in this case.

The person's rule for this design: other tools already solve "a terminal from anywhere". Forge must not build one.

## Chosen approach

Forge builds no terminal and no runner. It adds text only: a skill `/forge:terminal` with the steps, one line in the routing block that names it, and a few lines in each multiplexer file.

1. **The agent starts the command in a new terminal of its own multiplexer.** The command then has a real terminal and waits there at its prompt. Each multiplexer file gets a heading `## A command for the person` with its lines (Start, Link, Read, End); the steps they share are once in `skills/terminal/SKILL.md` (a skill is found by name in every harness and knows the plugin folder; the routing block alone cannot give that folder):

   | Multiplexer | Start | Read the result | The person gets in with |
   |---|---|---|---|
   | Herdr app | `hc run --bg --no-notify --name <name> --cwd <folder> -- sh -c '<command>'` | `hc get <name> --json` (exit code), `hc read <name>` | the app, or the link (`hc attach <name>`) |
   | herdr | `harness.py herdr-start`, a new tab whose program is the command | `herdr pane read <pane>` | `herdr`; the link opens herdr, not the one tab |
   | Orca | `orca terminal create --title <name> --command '<command>'` (Orca types this line into the new terminal's own shell; the test's allowed list gains this one line) | `orca terminal read` | the Orca app; no link |
   | tmux | `tmux new-window -d -n <name> -c <folder> 'trap : INT; <command>; …'` (the window stays after ctrl+c) | `tmux capture-pane -p` | `tmux attach`, or the link |
   | relay, or none | no terminal: the request shows the command to run by hand | | |

2. **The agent asks with its question tool**, never in plain text. The request names the command, the reason and the terminal's name, and has three answers: **Done**, **It failed**, **Stop**. The request has a link that opens that exact terminal, at its prompt, in the browser: the address on the line `<multiplexer> <address>` of the file `~/.forge/person-terminal`, plus `?arg=<terminal name>` (for tmux, the window id). One tap, no search for the right tab, at the desk or on a phone. Home draws this today with no change: mockup `docs/decisions/2026-12-25-person-runs-a-command-mockup/request.html` is real Home output from fake data.
3. **The person finishes the command.** At the machine, the new terminal is a tab in their multiplexer. From a phone, they use a tool that exists; forge does not care which:
   - **Web terminal (recommended):** `ttyd` on `127.0.0.1` that runs the multiplexer's own attach command with the name from the link (`ttyd -a` passes `?arg=` to the command, so the link `…:8443/?arg=run-sudo-1` runs `hc attach run-sudo-1`), behind `tailscale serve`, the way Home is served. Mockup `…-mockup/terminal.html` shows it. Setup is once, by the person: `brew install ttyd`, a login item `ttyd -W -O -a -c forge:<password> -i 127.0.0.1 -p 7681 sh -c 'exec hc attach -- "$1"' sh` (`-O` and the password keep another web page in the browser out of the terminals; the `sh -c` form passes only the one name from the link, because `-a` alone would pass every `?arg=` to the command), and `tailscale serve --bg --https=8443 http://127.0.0.1:7681`. That address goes in `~/.forge/person-terminal`.
   - **An SSH app** (Blink, Termius) over Tailscale, then the same attach command. No install on the Mac; needs Remote Login on.
4. **After Done, the agent reads the result itself** with the read line of step 1, and continues. The person types no report.

The line in `hooks/routing.md` (every harness loads it) says: try `sudo -n` or a token that is already set, never add a flag that answers a confirmation for the person (`--yes`), and if that fails run /forge:terminal. The setup of step 3 goes in `docs/install.md` as a how-to.

Both mockups ship as drawn; neither needs new Home code.

Evidence. Verified here on 2026-12-25 with ttyd 1.7.7, for the Herdr app and for tmux: text typed in the browser page reached the command, and the agent side read the output and the exit code (`hc get --json` gave `exit_code`; tmux printed `exit=`). The herdr and Orca lines follow lines already in `multiplexers/herdr.md` and `multiplexers/orca.md` and their `--help`; they are not run live. First proof: `ttyd -W -a -i 127.0.0.1 -p 7681 hc attach` and the address `http://127.0.0.1:7681/?arg=forge-proof-978` opened the one terminal that `hc run --bg --name forge-proof-978 … sudo -k true` had started, at sudo's `Password:` prompt, in Chrome. Also verified here: `hc --help` and `orca terminal --help` list the commands above; `tmux` and `tailscale` are installed; the phone and iPad are on the tailnet; Home draws the request's code and link (the mockup). Documented, not yet run here: `ttyd` serves any command in the browser and `-W` makes it writable and `-a, --url-arg` lets the address give the command's arguments (ttyd man page, https://github.com/tsl0922/ttyd); `tailscale serve` puts a local port on the tailnet (https://tailscale.com/docs/reference/examples/serve). Looked at and not chosen: Tailscale SSH Console (starts only from the admin console), Zellij's web client (not a forge multiplexer), a community askpass hook for Claude Code (it keeps the sudo password).

Followed: root `AGENTS.md` (prefer the platform's own feature; verify each multiplexer flag against `--help`; no code of forge types into an agent's terminal, and here the terminal is new and the agent starts it), `multiplexers/AGENTS.md`, `hooks/routing.md` (ask with the question tool).

Safety. The web terminal lets whoever has its address and its password type in every terminal of that multiplexer. Each `ttyd` line has a password (`-c`) and the origin check (`-O`): together they keep another web page in the person's browser out, also one that points its own name at `127.0.0.1`. The link passes one name to the attach command and nothing else.

## Cut and why

- **A terminal or a command runner in Home:** cut. `ttyd` and SSH do it already.
- **A button, a new request kind, a state or an engine field:** cut. An ordinary question request carries the text and the link.
- **Forge installs or starts `ttyd`:** cut. Without it the request still shows, and the multiplexer or SSH works.
- **Sudo with no password (`sudoers`), or a kept sudo password:** not built. The rule tries `sudo -n` first, so a `sudoers` line the person adds by hand is used.
- **A finish with no tap** (the request closes itself when the command ends): cut. It needs engine code to answer a request for the agent. Without it the cost is one tap on Done.
- **Sandboxed roles:** not in this change. A role has no multiplexer and no network; its `BLOCKED.md` request stays as it is.

## Open questions

- The browser terminal over `tailscale serve` is documented, not run here. The person tries it once after setup.

- Claude Code, pi and omp questions reach Home as requests, which draw the link. A Codex question in a Full access run reaches Home as plain text (`run.ask`), so the address shows as text to copy. Not fixed here.
- The herdr and Orca lines are not proven live; their sections say so.

## Deviations

- T1 commit 7450b2ae, fix 156e35ed — deviation: the herdr and Orca Start lines got `trap : INT` (and Orca a `sh -c` in double quotes) after review: ctrl+c at the prompt left no `exit=` line — not fixed: none
- T2 commit 7efc8b1f, fix 442bbe21 — deviation: step 3 of the skill sends a command with any character outside a small safe set to a file, not only one with a `'`; the `skills/README.md` row got a fourth cell the plan did not give — not fixed: none
- T3 commit 8afae7eb, fix 442bbe21 — deviation: every `ttyd` line got a password (`-c`) and the one-argument `sh -c` form after review: `-a` passed every `?arg=` to tmux, which could run a command, and `-O` alone does not stop a page that points its name at `127.0.0.1` — not fixed: none
- review commit 77fb212e — deviation: the link is `[Open the terminal](<address>)`, not a bare address (Home does not draw a bare address as a link); tmux uses the window id that Start prints for Link, Read and End; the question always shows the command as first written; a rule forbids the agent to type into the terminal; `hc run` got `--outlive-parent` — not fixed: none
- review, merge of `main` — deviation: `main` gained the Rex multiplexer after the plan, so `multiplexers/rex.md` got the same section, from `rex help run`, `rex help capture` and `rex help block` (no Rex server ran here, so it says "Not proven live") — not fixed: none
