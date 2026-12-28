# Architecture

This page describes the code of muster, the Python engine in `engine/`: its processes, the path of a run, its modules and its files. The [README](../../engine/README.md) says what muster does; [setup](setup.md) and [reference](reference.md) cover settings and commands.

Code paths here (`muster/`, `prompts/`, `tests/`) are relative to `engine/`. Function names are written `module.function`. `<data dir>` is `~/.muster/data`, or `$MUSTER_HOME/data`.

```mermaid
flowchart LR
  surface[Surface]
  timer[Timer]
  command[muster<br/>command]
  data[(Data folder)]
  panes[Agents in<br/>multiplexer panes]
  github[(GitHub)]
  serve[muster serve]
  relays[Relays]
  surface --> command
  timer --> command
  command <--> data
  command -->|starts agents| panes
  panes -->|hook events| command
  command -->|reads, pushes, merges| github
  command -->|relay requests| serve
  serve -->|starts| relays
  relays -->|registry files| data
```

| In the diagram | What it is |
|---|---|
| Surface | Web Home, a coordinator agent or a shell. Each runs `muster` commands. |
| Timer | cron or launchd. It runs `muster tick`, `muster flush` and `muster cleanup`. |
| muster command | One process for each command. It reads files, acts, writes files and ends. |
| Data folder | Every record muster keeps. See [Where state lives](#where-state-lives). |
| Agents in multiplexer panes | Claude Code, Codex, pi or omp. Their hooks run `muster hook` or `muster track`. |
| GitHub | Read and changed with `gh` and `git`. |
| muster serve | The process that starts relays and passes requests to them. |
| Relays | One process for each agent that runs with no terminal. |

## The path of one run

This is a Sandboxed run. All its steps after the launch happen in `muster flush`, unless the step names another command.

1. **Start.** `muster launch` (`adhoc.launch`) starts a run from a brief, a plan, a design or a bug report. `muster tick` (`intake.tick`) reads the labelled GitHub issues and checks who applied the label (`intake.approve`). An issue with the bug label, or one that a bot approved under `auto_approvers`, starts a bug run. Any other issue gets a "design needed" record. When the configured agent cannot run in a sandbox on the configured multiplexer, the issue gets a "start needed" record.
2. **Record.** `adhoc.launch_run` checks the input, draws an id (`runs.new_id`) and writes `runs/<id>/run.json`. `states.py` defines the run's states, and `states.move` changes them.
3. **Launch.** `launcher.ensure` makes the worktree and starts the agent through the multiplexer's module in `multiplexers/`. The agent's module (`claude`, `codex`, `pi` or `omp`) builds the command line and the sandbox settings from the contract in `roles.py`. The record names each launch step, so `muster recover` continues from the step that failed. On Orca, muster types one line into the terminal, the one that starts the agent.
4. **Events.** The agent's hooks run `muster hook`, and `adhoc.hook` saves each event that needs an action in the run's `outbox/`. A pi or omp role cannot run `muster hook` inside its sandbox: `pi_events.ts` writes event files, and `events.drain` reads them.
5. **Next step.** `runs.flush` delivers the saved events (`runs.drain`). Then `pipeline.advance` moves a pipeline run, and `adhoc.reconcile` checks a run with one role.
6. **Check and commit.** When a coder ends its turn, muster stages its changes, runs the test command in the sandbox (`sandbox.check`), and commits, pushes and opens the pull request (`publish.publish`).
7. **Completion.** A pipeline run first marks its draft pull request ready (`publish.ready`). A run that writes code is finished when `adhoc.verified` finds exactly one open or merged pull request from its branch, which is not a draft, targets the base branch and has the worktree's newest commit, and no tracked file has uncommitted changes.
8. **Requests.** `decisions.py` stores each question for a person as a file. `muster decisions answer` (`inbox.answer`) saves the answer. For a finished pull request, `decisions.execute` then merges it or sends the feedback to the agent. For a stuck step, the next flush reads the answer.
9. **After the merge.** `decisions.handoff` records which activation steps are left. `release.tick` applies the repository's merge, release and roll back rules.
10. **Cleanup.** `muster cleanup` (`cleanup.cleanup`) closes the workspace once the work is merged and its panes have been quiet for 30 minutes. It first saves unsaved work in a git bundle, without the files that git ignores. A run that ended with no merge is cleaned up in the same way after it is archived.

A Full access run has a shorter path. The hook in a person's own session runs `muster track` and `muster hook`; `track.py` makes the record and saves what each session reports. The person's agent does the work, and the flush reads the state of its pull request (`track.sweep`).

### Steps of a pipeline run

`muster launch` with `--plan`, `--design` or `--bug` starts a pipeline run. `pipeline.advance` moves it, and each step that needs an agent starts new sessions. The step is saved before its sessions start, so after a crash the next flush starts the sessions that are missing.

| Step | What happens |
|---|---|
| `debug`, `root-cause` | A bug run only. A debugger finds the root cause; then a request asks what to do with it. |
| `plan`, `plan-review` | A design run, or a bug run with a fix. A planner writes the plan. One reviewer reads it; after a fix round, one reviewer checks the findings. |
| `coder`, `review` | Once for each task: a coder writes it, a reviewer reads it. |
| `branch-review`, `branch-fix`, `branch-rereview` | Up to three reviewers read the whole branch. A coder fixes blocking findings, and a reviewer checks the fix. |
| `conclude` | muster removes the plan file from the branch and marks the pull request ready. |
| `deciding-merge` | With `--mode yolo` only: the orchestrator decides about the merge. |
| `land` | A run that resolves a merge conflict only: muster pushes the result to the pull request that had the conflict. |

## Processes

| Process | How long it runs | Started by |
|---|---|---|
| `muster serve` | Stays up. One for each data folder. | The first command that needs a relay. |
| `muster relay run` | Until its agent ends. One for each relay session. | `muster serve` |
| `muster tick` | Once. | The timer, each minute. |
| `muster flush` | Two passes, 30 seconds apart. | The timer, each minute. |
| `muster cleanup` | Once. | The timer, every five minutes. |
| `muster hook`, `muster track` | Once. `muster hook permission` waits for the person's answer, up to 24 hours in a Full access run. | An agent's hook. |
| `muster chat watch`, `muster relay watch` | Until the reader closes it. | Web Home, for the Chat tab. |
| Any other command | Once. | A person, a coordinator or web Home. |

`cli.SUBCOMMANDS` lists every command with the function that runs it. Processes share files in the data folder, under file locks. For the relay they also use Unix sockets in a folder under `/tmp`: a command talks to `muster serve`, and `muster serve` talks to each relay.

## Module map

Modules are in `muster/`.

| Module | What it does |
|---|---|
| `__init__.py` | Empty. It makes the folder a package. |
| `adhoc.py` | Starts and recovers a run, receives its hook events, and checks that its pull request is finished. |
| `agent_inbox.py` | Sends a message to a running agent: a command file for Claude Code, pi and omp, `codex_server.py` for Codex. |
| `bridge.py` | Holds a permission prompt: records it as a request, waits, and prints the answer as the hook's decision. |
| `carries.py` | Reads once the files that an older muster left in `cards/` and copies what is needed into the runs' records. |
| `chat.py` | Turns an agent's own session file into chat events for web Home (`muster chat watch`). |
| `claude.py` | Builds the settings, hooks and command line of a Claude Code agent. Reads the hook payloads of every agent. |
| `cleanup.py` | Closes finished workspaces after a backup. Opens analysis workspaces (`muster open`). |
| `cli.py` | Defines the `muster` commands and calls the module of each. |
| `codex.py` | Builds the settings, hooks and command line of a Codex agent. |
| `codex_server.py` | Sends requests to the app-server of a Codex agent. |
| `config.py` | Reads and checks `config.toml`, and fills in the prompt files. |
| `configure.py` | Asks for the main settings and writes `config.toml` (`muster configure`). |
| `conflicts.py` | Starts a run for a finished pull request that conflicts with its base, and pushes the result. |
| `core.py` | Holds shared code: paths, logs, locks, the function that runs other programs, and the one that writes JSON files. |
| `decisions.py` | Stores requests, carries out the answers, merges, and records what is left to activate. |
| `effects.py` | Defines each write that a state change makes outside the stored state, and whether it is safe to repeat. |
| `events.py` | Turns hook events into waits and queued events. Reads the event files of pi and omp roles. |
| `inbox.py` | Lists and answers requests (`muster decisions`) and archives runs. |
| `intake.py` | Reads labelled issues, checks the approval and starts work (`muster tick`). Dispatches `muster recover`. |
| `journal.py` | A Full access run's journal: appends one line for each change of a mark or of the row state. Nothing reads it to show state. |
| `lands.py` | Says what a conflict run does differently in the pipeline and when publishing. |
| `launcher.py` | Makes the worktree, starts the agent and confirms that the first prompt arrived. Holds the launch lock. |
| `omp.py` | Builds the settings, sandbox and command line of an omp agent. |
| `orchestrator.py` | Lists which answers a run's orchestrator may give in each mode. |
| `pi.py` | Builds the settings, sandbox and command line of a pi agent. |
| `pi_events.ts` | An extension that pi and omp load. It reports their events and reads their inbox. |
| `pictures.py` | Checks a picture file before it is sent. |
| `pipeline.py` | Moves a run from a plan, a design or a bug through its steps. |
| `pipeline_quiet.py` | Asks a person whether to wait or restart when a pipeline session shows no activity. |
| `progress.py` | Saves what was last seen of a run, and writes its one-line status. |
| `publish.py` | Stages, commits, pushes and opens the pull request for a role. |
| `pulls.py` | Reads the pull requests of a branch from GitHub. Leaves out forks. |
| `redact.py` | Hides secrets and invisible characters in text that a person will read. Uses the rules in `gitleaks.toml`. |
| `relay.py` | Holds one agent over ACP and serves its events on a socket (`muster relay`). |
| `release.py` | Applies a repository's merge, release and roll back rules, follows the deploy and runs the live check. |
| `release_code.py` | Sets and checks the code that web Home asks for before a release. |
| `roles.py` | Says which files, tools and hosts each role may use. |
| `runs.py` | Keeps each run's folder and its queue of events. Runs `muster flush`. |
| `sandbox.py` | Runs a command inside a role's sandbox with `srt`. |
| `sendback.py` | Works out what became of feedback sent to an agent: delivered, being worked on or done. |
| `serve.py` | Starts, stops and restarts relays and passes requests to them (`muster serve`). |
| `states.py` | Lists the states of a Sandboxed run and the allowed changes. Makes each change and checks the records against it. |
| `status.py` | Prints every live run and what waits for a person (`muster status --json`). |
| `stopping.py` | Stops a run and closes its sessions (`muster stop`). |
| `track.py` | Keeps the record of a Full access run. Sends replies, messages, interrupts and approvals to agents. |
| `claude_inbox/` | A Claude Code plugin with one hooks module. It reads the agent's inbox folder. |
| `multiplexers/` | `__init__.py` has the shared code and describes the functions of a multiplexer module. `herdr.py`, `herdr_core.py` (the Herdr desktop app), `orca.py`, `tmux.py`, `rex.py` and `relay.py` each control one multiplexer. |

## Where state lives

Settings are in `~/.muster/config.toml` (`$MUSTER_HOME/config.toml`). Records are files:

| Path | Written by | What it holds |
|---|---|---|
| `<data dir>/runs/<id>/run.json` | `runs`, `track` | The record of a run. A Sandboxed run also has its launch steps (`launch`), its state (`state`) and, in a pipeline run, its steps (`pipeline_state`). |
| `<data dir>/runs/<id>/outbox/` | `runs` | Events that are not delivered yet. |
| `<data dir>/runs/<id>/activity/` | `progress` | The time of the last prompt, tool call, stop and review. |
| `<data dir>/runs/<id>/brief.md`, `caller-brief.md` | `adhoc`, `pipeline` | Sandboxed runs: the prompt the agent got, and the text the run was started with. |
| `<data dir>/runs/<id>/sessions/`, `pr.json` | `track` | Full access runs: one file for each agent session, and the last reading of the pull request. |
| `<data dir>/runs/<id>/journal.jsonl` | `track` (through `journal`) | Full access runs: one JSON line for each change of a session's `gone` or `ended` mark, of the row state the sweep computed, of the PR reading, and for the retire. Written by the sweep, the hooks and Archive. Nothing reads it to show state; a failed write is dropped. |
| `<data dir>/decisions/` | `decisions` | One file for each request. Ended requests move to `archive/`. |
| `<data dir>/intake/<id>/` | `intake` | Records of labelled issues: design needed, start needed, start failed or started. |
| `<data dir>/release/` | `release` | One file for each repository whose releases muster follows. |
| `<data dir>/relay/` | `relay` | One registry file for each relay. |
| `<data dir>/track-bindings/` | `track` | Which checkout a terminal in Orca, herdr, tmux or Rex works on. |
| `<data dir>/workspaces/` | `cleanup` | The analysis workspaces that `muster open` made. |
| `<data dir>/backups/cleanup/` | `cleanup` | Work saved before a workspace was removed. |
| `<data dir>/logs/` | All | Logs, and the locks of some commands. |
| `<data dir>/cards/` | Nothing now | Files of an older muster, read by `carries`. |
| `muster-launch-owner.json` in the worktree's git directory | `launcher` | The launch that owns the worktree. |
| `muster-card.json` in the worktree's git directory | `track` | The id of the Full access run of the worktree. |

GitHub holds the pull requests and issues. A relay session's conversation is in the relay's memory and in the agent's own session file.

## Tracing

- **A labelled issue that did not start:** run `muster tick --dry-run`. It prints what it would do with each issue, or why it skips it.
- **A launch that failed:** read `launch` in `run.json`. `step` is the last step begun, and `evidence` has the last diagnostics. `muster recover <id>` runs `intake.recover`, then `adhoc.recover`, and continues from that step. An id with no `run.json` is refused.
- **An event that had no effect:** look in the run's `outbox/`. An entry that failed has an `error` field. `logs/runs.log` has each delivery and failure. A failed `stop` event is dropped when a newer prompt follows it, because the agent is working again.
- **A run in the wrong state:** `muster status --json` lists the mismatch under `problems`. `states.check` finds it.
- **A Full access row that changed:** read `journal.jsonl` in its run folder to see why. Each line has `kind` (`gone`, `ended`, `state`, `pr`, `retired`) and `at`.
- **A request that did nothing:** read its file in `decisions/` or `decisions/archive/`, and `logs/decisions.log`.
- **A relay that did not start:** read `logs/relay-<id>.log` and `logs/serve.log`.
