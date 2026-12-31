# forge restart

> Superseded in part (2026-12-30): `muster relay restart --idle` no longer stops background work of an idle agent; it refuses and says what still runs (`serve.background`, #788).

## Problem

After a change to the code, two processes that stay up keep the old code: web Home (the launchd agent `com.forge.home`) and `muster serve` (the one engine process that knows every relay). Today the person must remember `launchctl kickstart -k gui/$(id -u)/com.forge.home` for Home, and must find and kill the `muster serve` process by hand (no command stops it). `forge update` and Home's "different code" warning only print the long launchctl line.

Records followed: `docs/decisions/2026-12-16-forge-update.md` (the launcher `scripts/forge` and `scripts/forge_update.py`; an update never restarts live agents), `docs/decisions/2026-12-14-acp-relay.md` (serve keeps no state; a relay is its own process), and `docs/learnings.md` ("A client that restarts a shared server…": take one lock and ask again before stopping).

## Chosen approach

One new command of the installed launcher, in `scripts/forge_update.py`:

    forge restart          # both
    forge restart home     # web Home only
    forge restart relay    # muster serve, and each idle Forge Assistant
    forge restart --agents         # both, then every running relay agent
    forge restart relay --agents   # muster serve, then every running relay agent

- **home**: runs `launchctl kickstart -k gui/<uid>/com.forge.home`. When the agent is not loaded (`launchctl print` fails) it restarts nothing and says so: `not installed: Web Home (run scripts/install-home.sh, or stop and start your own server)`.
- **relay**: runs a new engine command, `muster serve --restart`. The forge side imports nothing from `engine/`, so the stop lives in the engine: under the existing `serve-restart` lock it calls `relay.stop_server()` when a server answers, then starts a new one the way `relay.call` does (a ping). With no server up it only starts one. Relays (the agents) are their own processes and keep running; nothing is lost but the answer to a request serve carried at that moment. When `muster` is not on PATH: `not installed: muster`.
- **Forge Assistant** (added 2026-12-25, approved by the person; with and without `--agents`, not for `forge restart home`): after serve is restarted, run `muster relay end-assistants`. An assistant loads its tools when it starts, so after an update it kept the old ones until its 15 minute idle end. The command ends each idle assistant relay (the general chat and each Sandboxed run's chat) with `serve.end_idle` and keeps its registry file; it starts nothing, because the next message opens the saved chat again (`serve.open_assistant`). It holds the lock that `open_assistant` takes, so a message sent meanwhile waits and then opens the chat. A message that reaches a relay already ending was not taken: `muster serve` opens the chat again and sends it once more. One that is not idle, still runs a tool of a stopped turn, or is being opened, is skipped, and Home's Update names it. The engine prints the lines and the launcher passes them on. A failure gives exit 1 and the others are still tried. A muster without the command (argparse exit 2) gives one `skipped:` line and does not change the exit code. Serve goes first, so the chat is opened again by the new server.
- **--agents** (the person asked for it; off by default): after serve is restarted, read `muster relay list --json` and, for each relay whose `state` is `idle`, run a new form of an engine command, `muster relay restart <id> --idle`. Today `muster relay restart` refuses a running relay ("still running: end it first"), and `muster relay end` deletes the relay's record, so "end, then restart" cannot work from outside. With `--idle` the engine does both itself: serve asks the running relay to end only if it is idle (the relay checks its own state under its lock and answers `not idle` otherwise; a relay with a message waiting counts as not idle, because an end drops its queue), does this last, after every check that could refuse the restart, waits for its process to go, keeps the record, and starts it again with the same id, loading the agent's own session, so the chat stays. A relay in any other state but `gone`, or one that answers `not idle`, is skipped (the person chose this), with the line `skipped: relay <id> (<kind>, <folder name>; not idle, run again when it is idle)`. A skip does not change the exit code. A relay that was already ended (`gone`: its process stopped, its record and chat kept) stays ended and gets no line. One line for each restart: `restarted: relay <id> (<kind>, <folder name>)`. Any other refusal: `failed: relay <id> (<message>); if it ended, start it again: muster relay restart <id>`, and the next relay is still tried. Refused before anything runs, with exit 2 and the usage line, in two cases: `forge restart home --agents` (Home has no agents), and when `MUSTER_RELAY` or `MUSTER_PANE` is set (the command would end the agent that runs it, and `muster relay restart` refuses there).
- A relay that still runs code from before this change does not know the idle check and ends when asked. So serve also reads the relay's recorded state first and refuses unless it is `idle` with nothing waiting; what is left is a turn that starts in the moment between that read and the end, on an old relay only.
- A chosen name: the word is `relay` because that is what the person calls it; the help line says it restarts `muster serve` and that agents keep running.
- Output, one line for each part, in the style of `forge update`:

      $ forge restart
      restarted: Web Home (com.forge.home)
      restarted: muster serve (relay agents keep running)
      restarted: relay assistant-general (Forge Assistant; its next message opens the chat again)
      skipped: relay assistant-t_01234567 (Forge Assistant; not idle, run again when it is idle)

      $ forge restart relay --agents
      restarted: muster serve
      restarted: relay 414fc9b6 (claude, feat-p3-pi-roles)
      skipped: relay f38431df (omp, feat-p3-forge-update; not idle, run again when it is idle)

  A part that fails prints `failed: <part> (<the command's message>)`; for Home that is `launchctl kickstart exit <n>`, because the launcher's `Machine.run` keeps no stderr. Exit 0 when every named part restarted, else 1. Both parts are tried even when the first fails.
- `USAGE` gains the line; `forge restart --help` prints it.
- The two places that print the long launchctl line say `forge restart home` instead: the Web Home line of `forge update`, and `codeWarning` in `home/page.js` (which keeps the launchctl line after it, for a machine with no launcher).
- Docs: `README.md` (beside forge update), `home/AGENTS.md`, `docs/muster/reference.md` (the `muster serve` row), `skills/update/SKILL.md` (the command to name after an update).
- Tests: `scripts/install.test.py` (it already loads `forge_update` with a stand-in `Machine`): both, each one, not installed, a failure keeps going, `--agents` (skips a gone relay with no line, skips a relay in a turn with its line, a failed restart keeps going, the two refusals). Engine, in `engine/tests/test_serve.py`: `muster serve --restart` beside the existing `stop_server` tests, and `restart --idle` (an idle relay comes back with its session and its record; a relay in a turn is refused and keeps running; without `--idle` the old refusal stays).

## Cut and why

- **Restarting agents by default.** An agent's restart is slow and rarely needed, so it is only behind `--agents`.
- **Restarting an agent that is in a turn, and waiting for its turn to end.** The turn's work would be lost; the person runs the command again later. A stuck agent has Home's End and Restart.
- **Agents in a terminal (Herdr, Orca).** Only relay agents load engine code that a restart renews.
- **`forge update` restarting by itself.** Its design says it restarts nothing live. It only names the new command.
- **A Home button.** The warning names the command; a server that restarts itself from its own page is a separate design.
- **Orca's service and the Herdr core.** Their restart ends terminals; out of this command.
- **Linux/systemd.** Home's always-on install is launchd only today.

## Open questions

None.

## Deviations

- T1 commit 4cd1d3c1 — deviation: none — not fixed: none
- T2 commit 444ac4c0 — deviation: the record test patches `relay.registry` and does not rewrite the registry file, because the live relay writes the same temporary file and the two race — not fixed: none
- T3 commit f93146c7 — deviation: none — not fixed: none
- T4 commit d81ddf62 — deviation: none — not fixed: none
- review commit 0c37ec2e — deviation: a relay with no message yet restarts with a new session (registry field `blank`), and one of older code that cannot say so is refused; an idle restart waits for the session load and reports its failure; it holds the `serve-restart` lock shared, so a server restart waits; agents no longer get the variables of the Claude session that started the server; the usage text and docs say that background work of an idle agent is stopped — not fixed: https://github.com/jasonrr/forge/issues/788
