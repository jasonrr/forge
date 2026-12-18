# Forge

A code factory for coding agents. One request in, a reviewed PR out:

1. `/forge:brainstorm` — explore, cut scope, land an approved design in `docs/decisions/`.
2. `/forge:plan` — turn it into a plan a zero-context agent can run (`docs/plans/`; review removes it before merge, so only the design in `docs/decisions/` reaches `main`), then dispatch the build into its own worktree (Herdr app, herdr, Orca, or `EnterWorktree`).
3. `/forge:build` — task by task with fresh subagents, TDD, per-task review. The ledger is a draft PR checklist.
4. `/forge:review-branch` — adversarial whole-branch review; p1s fixed on the PR, p2/p3 become issues.

Also `/forge:start` (the entry point: an issue or a brief in, the right loop skill out), `/forge:pause` (pause a track as an issue), `/forge:debug` (root cause first) and `/forge:setup` (consent-gated session routing + reviewer lenses, written to `.claude/dev-loop.md`).

State lives in git and GitHub only. Requires `gh` logged in and a GitHub remote.

**Old plans in other repos:** `main` now keeps only designs. To sweep a repo's existing `docs/plans/`, paste [prompts/clean-up-plans.md](prompts/clean-up-plans.md) into an agent there. It opens a PR you review; using it is optional.

## Install

On a Mac, one command installs everything forge and muster need, for the agents and multiplexers you pick, and can be run again at any time to see what is missing:

    bash scripts/install.sh

It asks which agents (Claude Code, Codex, pi, omp) and multiplexers (the Herdr desktop app, the herdr TUI, Orca) you use, whether you want web Home and Sandboxed runs, shows what is done and what is missing, and does the rest after one yes. `bash scripts/install.sh --check` only shows the list. It uses each tool's own installer and no package manager. The steps below are the same work by hand.

Claude Code:

    claude plugin marketplace add jasonrr/forge
    claude plugin install forge@forge

pi: `pi install git:github.com/jasonrr/forge`.

Codex:

    codex plugin marketplace add jasonrr/forge@production
    codex plugin add forge@forge

Claude Code and omp follow the `production` branch by themselves. pi follows `main`. An older Codex install needs `codex plugin marketplace remove forge` and the two commands once.

Codex skips plugin hooks until you trust them: accept forge's SessionStart hook when Codex asks, or routing stays off.

omp:

    omp plugin marketplace add jasonrr/forge
    omp plugin install forge@forge

**New machine:** Claude Code and pi reinstall forge from your settings files if they list it. Codex needs the two commands above, because its `config.toml` holds installs and hook trust. Per repo, a committed `.claude/dev-loop.md` comes back with the clone; a gitignored one doesn't, so run `/forge:setup` there again. Settings come from the file on main. To override one for a session, add a flag such as `--mode ask` or `--build-model sonnet` after the forge command, or say it.

## Update this machine

Run `bash scripts/install.sh` from the Forge main checkout to install the Forge launcher at `~/.local/bin/forge`. If the installer reports a collision there, stop: it leaves the existing command alone, and that command could be Foundry, whose `forge update` does something else. Never use bare `forge` to update Forge.

These commands verify the installed launcher before each run. In a shell, define the wrapper and preview:

    forge_update() (
        refuse() { echo 'Not a verified Forge launcher; stop.' >&2; exit 1; }
        launcher="$HOME/.local/bin/forge"
        [ -L "$launcher" ] && target=$(readlink "$launcher") || refuse
        case "$target" in /*/scripts/forge) ;; *) refuse ;; esac
        [ ! -L "$target" ] && [ -f "$target" ] && [ -x "$target" ] &&
            grep -Fxq '# forge-updater: jasonrr/forge' "$target" || refuse
        exec "$launcher" update "$@"
    )
    forge_update --check

To apply the updates, run `forge_update` in the same shell.

`--check` previews without changing the installation; omit it to apply and verify updates. Exit `0` means all installed integrations are current or verified updated. Exit `1` means an update is available, needs a manual step, or could not be verified. Exit `2` means invalid arguments. The update skill uses the same launcher. If the link is missing, preview from a known Forge checkout with `bash "/path/to/Forge checkout/scripts/forge" update --check`.

The update covers Forge integrations already installed on this machine, not other machines or missing tools. It reports manual changes or reloads still needed for running apps. It does not restart terminal runtimes; restarting Orca's service yourself ends its terminals. **Release now** is separate: it publishes a release, while this command only updates this machine.

`forge restart` restarts web Home (the launchd agent `com.forge.home`) and `muster serve`, so both load the code now on disk. `forge restart home` or `forge restart relay` restarts one. Relay agents keep running. `forge restart --agents` (or `forge restart relay --agents`) also restarts each relay agent that is idle and keeps its chat; an agent that is not idle (in a turn, or with a message waiting) is skipped, and the command names it so you can run it again later. Work an idle agent still has in the background (a subagent, a background command) is stopped, because the engine cannot see it yet. Run it with the launcher's full path, as for the update: `"$HOME/.local/bin/forge" restart`.

Older omp installs can report `manual: omp (working tree is not clean)` because omp rewrote `engine/skills/coordinate/design.md` and `engine/skills/coordinate/standard.md` to point into its temporary install directory. After the fix is released, upgrade the user install once. Before running the commands below, verify all of these conditions:

- The rewritten links are the only changes in the user plugin cache. Neither it nor the Forge marketplace checkout holds local work to keep, including ignored or untracked files and unpublished commits. omp replaces both directories.
- No other Forge plugin cache exists in the active omp profile. Even a user-scoped upgrade can overwrite the cache for a different version.
- No omp project has Forge installed or uses the user plugin cache.

If you can't verify these conditions, stop.

    omp plugin marketplace update forge && omp plugin upgrade forge@forge --scope=user
    forge_update --check

## Coming from tally ≤ 0.2.x

The dev-loop skills used to ship inside the [tally](https://github.com/jasonrr/herdr-tally) plugin as `/tally:*`. They are the same skills, store-free. Your `.claude/tally-dev-loop.md` keeps working; `/forge:setup` offers to rename it. If you still have `learnings`-tagged tally scratchpads, copy their bullets into `docs/learnings.md` once — Forge reads only the file.

## Web Home

**Web Home** shows your forge work: Needs you, In progress (including drafts on main), Up next, and Done this week. Each worktree has a **Track** page with its design, plan, pull request, issues and Pause action. Use the repository menu to choose a repo and open its **Backlog**. **Start work** and Pause run forge's start and pause skills in an agent's own syntax (`/forge:start` in Claude Code, `$forge:start` in Codex, `/skill:start` in pi and omp; other agents get the request in plain words).

Web Home lists repositories from the multiplexer on its own machine and from `~/.herdr/worktrees`. To keep a repo on Home without either, add its path to `~/.config/herdr-app/forge-repos` (one per line; `#` comments and `~` are allowed).

When muster, the engine that runs the sandboxed runs, is set up on a machine (`muster` on PATH with `~/.muster/config.toml`), Home also reads `muster status --json` there. A run you started shows on its track's row as "sandboxed run", with its step and state. When it waits on you it moves to Needs you, and **Answer** opens its question, permission prompt or review with the choices as buttons and a field for a typed note. Merge asks first. In a repo that sets release rules, merged work shows under Needs you with **Release now** and **Don't release**, and work a refused release left waiting collects into one row, Release what is waiting. A row under Done this week then says whether the work is live. A labelled issue that needs a design shows under Needs you with **Write the design**, which opens your agent on it. When you approve the design, the agent offers to start a run for it. **Start work** and a draft's button then ask "Where does it work?". Full access: an agent works in a tab with your tools and your logins, as before. Sandboxed: it has a copy of the code and nothing else, works by itself. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask. A run starts from an approved design, a plan, or your brief and a test command. It is offered for an agent kind that has locked-in roles, which is Claude Code and Codex today. The answer picked first is the repo's `build-with:` line in `.claude/dev-loop.md`. After a run starts the draft files it took leave the main checkout. Without muster none of this appears.

Set up Web Home on macOS with `bash scripts/install-home.sh`. For the Herdr desktop app, run `bash scripts/install-herdr-mod.sh`: it links `forge-show` and `forge-open` and adds ⌘⇧H (Home), ⌘⇧N (Start work) and ⌘⇧J (Track for the current folder) in terminal-browser without replacing your custom bindings. These open `http://127.0.0.1:8801` by default. On another machine, pass `--home-url https://<tailnet name>:8802`; a later run with no `--home-url` keeps the address the shortcuts already use. Install `forge-open` on the machine where you use Herdr: it docks as an empty 1 px strip and lets Web Home’s **Open agent** show the agent in that window, even when Web Home is served from another machine.

**Upgrading from the old docked Home:** Restart Web Home before using it again after the upgrade. For the launchd install, run `"$HOME/.local/bin/forge" restart home` (or `launchctl kickstart -k gui/$(id -u)/com.forge.home`); if you started the server yourself, stop and start it again. The upgrade does not restart it for you. Then rerun `bash scripts/install-herdr-mod.sh` from the updated Forge checkout to retire that checkout's legacy link. The installer prints how to hide an old docked block; it does not change saved layouts. The first update can report the old state because it started with the old code in memory. Confirm with the explicit installer or a fresh `forge update --check` from the updated checkout.

**To restore the old docked Home:** Run `bash scripts/install-herdr-mod.sh` from a checkout of the older version, then run `herdr-app do layout.show '{"id":"<id>"}'` with the id of the old block.

## Show

Inside the Herdr desktop app, Claude can draw charts, stat tiles, tables, flow and sequence diagrams, Mermaid, images, diffs, logs and markdown in a pane beside the session. It can also ask a choice or confirm question in a floating window. It uses the `mcp__forge__show` tool (`show` in omp and pi), and the session's own words stay short because the picture carries the answer.

It needs the Herdr desktop app, `terminal-browser`, and `fzf` for choice and confirm questions. `bash scripts/install-herdr-mod.sh` links the `forge-show` helper mod (it supplies the app theme and opens the question window). The page loads Chart.js and Mermaid from jsdelivr, so it needs a network connection.

It is on for every Claude Code, omp and pi session inside the Herdr app. No `routing: on` is needed, and it does nothing outside the app.

Pages drawn by an agent on another machine flicker over Herdr's remote connection. On the Mac you sit at, run `bash scripts/install-herdr-mod.sh --watch`: each such page then opens in a local floating window (Show workspace jumps to its agent, Close ends it), and its remote pane is hidden. To turn it off: `rm ~/.cache/forge/show/watch-on; hc kill forge-show-watch`.

In [OpenMausBot](https://github.com/milind-soni/OpenMausBot), a bot can draw the same charts, tiles, tables, diagrams, pictures and diffs as a card in the chat. On the machine that runs OpenMausBot, run `bash scripts/install-openmausbot-skill.sh` from the main checkout (not a worktree): it links the `forge-show` skill into `~/.claude/skills`. The bot writes the drawing to `.forge-show/` in its working folder (ignored by git) and shows it with OpenMausBot's own `show_html` tool. Logs and choice or confirm questions stay Herdr only.

## Engine (muster)

`engine/` holds muster, the Python engine that runs the same loop under supervision: runs and their records under the data dir, decisions you answer in Home or with `muster decisions`, sandboxed roles and cleanup. Forge works without it. Nothing in the skills, the hook or the Herdr mods needs Python.

Install it from a checkout of this repository:

    uv tool install --editable engine

Then follow [engine/README.md](engine/README.md).

MIT.
