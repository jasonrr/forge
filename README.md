# Forge

## Try a project report

In Home, ask Assistant “How are we doing on OWNER/REPO, and where should I focus?” Choose [which sources it can read](docs/install.md#forge-assistant-optional). For just the saved Forge records, run `muster report OWNER/REPO` to get read-only JSON.

Keep your current terminal and coding agent. [Install just the plugin](docs/install.md#install-by-hand), then open the project you want to inspect. Use `$forge:report` in Codex, `/forge:report` in Claude Code or `/skill:report` in pi or omp. You don't need a Forge checkout, a multiplexer, Home or project setup.

The report checks active work and recent changes against your goals and suggests where to focus next. Ask for the inventory or detailed evidence as a follow-up. Local checks use Git and Python 3.9+. With a signed-in GitHub CLI, it also checks pull requests, including your drafts without a local checkout. For a matching connected project it can also check muster for pending decisions and release results. Ask for a local report to skip GitHub and muster. Your agent reads the evidence using its usual permissions and provider.

> **Example** — The checkout has edits made since the previous PR was merged. The deployment note mentions a direct upload. Its configuration is absent from the main revision checked. Compare the live module before the next upload.

## How Forge works

Forge is a set of skills, hooks and a web page (web Home) for work done with coding agents. Its skills take a request to a reviewed pull request in four steps, each run by an agent in a harness (Claude Code, Codex, pi or omp). muster, in `engine/`, is a Python command that runs the same steps in sandboxed agents, keeps a record of each run and holds the questions a person must answer. Forge works without muster.

```mermaid
flowchart LR
  person([Person])
  home[Web Home]
  engine[muster engine]
  pr[(Pull request)]
  subgraph panes[Multiplexer panes]
    session[Agent session<br/>with forge skills]
    worker[Build agent<br/>Full access]
    run[Run<br/>Sandboxed]
  end
  person --> home
  person --> session
  home -->|muster commands| engine
  session -->|hook events| engine
  session -->|starts| worker
  engine -->|starts| run
  worker --> pr
  run --> pr
```

| In the diagram | What it is |
|---|---|
| Person | Starts work, answers questions and approves designs, in web Home or in an agent session. |
| Web Home | A web page, served by one machine, that lists the work in each repository. It can also start an agent session (Start work), in the Herdr desktop app or on the relay. |
| muster engine | The `muster` command and its timers. It starts runs and stores their records and open questions in files. |
| Multiplexer panes | The terminals that hold the agents. Forge works with the Herdr desktop app, herdr (its version that runs in a terminal), Orca, tmux and Rex. A sixth, the relay (part of muster), holds an agent with no terminal. |
| Agent session | Claude Code, Codex, pi or omp with the forge plugin installed. |
| Build agent, Full access | An agent with your own tools and logins, that `/forge:plan` starts in the worktree of the work, to run `/forge:build`. It reports hook events too. |
| Run, Sandboxed | Work that muster does with agents whose access the operating system limits, in a git worktree of its own. |
| Pull request | A build agent opens its own. For a run, muster commits, pushes and opens it. |
| muster commands | Web Home reads `muster status --json` and sends answers with `muster decisions answer`. |
| hook events | `hooks/track.sh` (in pi and omp, `pi/extensions/track.ts`) reports a session's events (a prompt, a tool call, a stop) to `muster track`, when the repository's settings file `.claude/dev-loop.md` allows tracking. `tracking: on` enables it independently of routing; absent tracking falls back to `routing: on`. |
| Messages to a running agent (not drawn) | Web Home sends them with `muster reply` (Full access); a coordinator, an agent that uses the skill `/forge:coordinate`, sends them with `muster message` (Sandboxed). Claude Code, pi and omp get a file in the agent's inbox folder, Codex gets a request to its own app-server, and a relay agent gets it over ACP (`muster relay send`). Nothing is typed into the terminal. |
| starts (session to build agent) | The session uses the commands in its multiplexer's file under `multiplexers/`. |
| starts (engine to run) | `muster launch` starts it, or a label on a GitHub issue about a bug, set by the account named as approver in muster's settings. |

## Parts

| Part | Folder | What it does | Needs |
|---|---|---|---|
| Skills | [`skills/`](skills/README.md) | Twelve skills, including a read-only project report. | git, `gh` |
| Hooks and pi extensions | [`hooks/`](hooks/README.md), `pi/extensions/` | Give a session the routing rules and report its events to muster. | `muster` and `jq` to report events; nothing more for routing |
| Multiplexer adapters | [`multiplexers/`](multiplexers/README.md) | One file for each multiplexer, with the commands the skills use to open, address and close an agent's pane. | The multiplexer |
| Web Home | [`home/`](home/README.md) | Shows work in each repository, and takes answers, replies and new work. | Node; `gh`; `muster` for runs |
| Herdr mods | `herdr/mods/` | `forge-open` shows an agent in Herdr when you select Open agent in web Home inside Herdr. | The Herdr desktop app |
| Engine: muster | [`engine/`](engine/README.md) | Starts and follows runs, stores requests and cleans up worktrees. | uv, git, `gh`, a multiplexer, an agent |
| Install and release scripts | `scripts/` | Install and update forge on a machine, and release it. | `install.sh` needs macOS |
| OpenMausBot skills | `openmausbot/` | Let an OpenMausBot bot start and watch runs. | OpenMausBot; `muster` for runs |

## The loop

1. `/forge:brainstorm` takes a request and leaves an approved design in `docs/decisions/`.
2. `/forge:plan` takes the design and leaves a list of tasks in `docs/plans/`; it can then start a build agent.
3. `/forge:build` takes the plan and leaves a draft pull request, with a checklist of the tasks and a review of each one.
4. `/forge:review-branch` takes the pull request and leaves its findings in a comment, each one fixed, filed as an issue or dropped with a reason. It also removes the plan file from the branch.

The other skills:

- `/forge:report` checks work in your existing project without starting a track or changing your setup.

- `/forge:start` takes an issue or a short brief and picks the skill to run.
- `/forge:debug` finds the root cause of a bug before any fix.
- `/forge:pause` records where the work stopped in an issue, closes the draft pull request and removes the worktree. The branch stays.
- `/forge:setup` writes the repository's settings to `.claude/dev-loop.md`, after asking.
- `/forge:update` checks or updates forge on this machine. The Update button in Home does the same with no terminal, then restarts `muster serve` and Home itself.
- `/forge:terminal` starts a command that needs you at a terminal (a sudo password, a login) in a terminal of its own and asks you on Home to finish it there. [docs/install.md](docs/install.md) says how to open that terminal in a browser.
- `/forge:coordinate` starts sandboxed runs for you, watches them and recommends what to do with the result.

These are the names in Claude Code. Codex uses `$forge:plan`; pi and omp use `/skill:plan`.

## Full access and Sandboxed

**Full access** work happens in your own agent session, or in a build agent it starts. The agent has your tools, logins and permissions. With muster installed and tracking enabled in the repository, muster keeps a record of the work, and from web Home you can send the agent a message, stop its turn or answer a permission request it is waiting on.

**Sandboxed** work is a run that muster starts from a design, a plan, a bug report or a brief with a test command. The operating system limits what each agent can read, write and reach, and the agent that writes the code has no GitHub login. The agents can be Claude Code, Codex, pi or omp, in the Herdr desktop app, herdr, Orca, tmux or Rex; pi and omp first need [settings](docs/muster/setup.md#codex-pi-and-omp) for their model. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask.

## Requirements for the development loop

- git, `gh` (logged in) and a repository with a GitHub remote.
- To start a build agent in its own pane, choose the Herdr desktop app, herdr, Orca, tmux or Rex. The sixth, the ACP relay, has no panes, so the skills work in the current session there, as they do with no multiplexer.

## Install

Choose [your agent’s plugin](docs/install.md#install-by-hand) for the skills alone or the [full Mac installation](docs/install.md#install) for ongoing work with Home and muster. Neither requires you to clone Forge. Keep your existing terminal setup or use the relay for Full access. Sandboxed runs require a compatible terminal multiplexer.

## Documents

- [docs/install.md](docs/install.md): install, update and restart each part.
- [engine/README.md](engine/README.md): what muster does.
- [docs/muster/setup.md](docs/muster/setup.md): muster's requirements and settings.
- [docs/muster/reference.md](docs/muster/reference.md): muster's commands, runs, recovery and cleanup.
- [docs/muster/architecture.md](docs/muster/architecture.md): how muster's code is organized.
- [docs/muster/design.md](docs/muster/design.md): the reasons for muster's design.
- [docs/surfaces.md](docs/surfaces.md): the commands a user interface for muster calls.
- [GLOSSARY.md](GLOSSARY.md): the project's words.
- [AGENTS.md](AGENTS.md): rules for agents that change this repository, and which folder's `AGENTS.md` to read before a change.

MIT.
