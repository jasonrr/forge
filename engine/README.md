# Muster

`muster` is a Python command that starts coding agents (Claude Code, Codex, pi or omp) in multiplexer panes, in sandboxed roles. It keeps a record of each run in files under its data folder (`~/.muster/data`) and holds each question for a person as a request, answered in web Home or with `muster decisions`. Where a repository has release rules, it also follows a merged pull request to its release.

A run that starts from a design:

```mermaid
flowchart LR
  work[Approved design]
  run[Run<br/>and its record]
  requests([Requests<br/>to a person])
  subgraph roles[Sandboxed roles]
    planner[Planner]
    coder[Coder]
    reviewer[Reviewer]
  end
  pr[(Pull request)]
  merge([Person decides<br/>to merge])
  release[Release]
  work --> run
  run <-->|questions, answers| requests
  run --> planner
  planner --> coder
  coder <--> reviewer
  coder --> pr
  pr --> merge
  merge --> release
```

| In the diagram | What it is |
|---|---|
| Approved design | A run can also start from a plan, a bug report, a GitHub issue about a bug, or a brief. |
| Run and its record | A git worktree, a branch and the file `runs/<id>/run.json` in the data folder. |
| Requests to a person | A stuck step asks Retry, Skip or Stop the pipeline. The run goes on with the answer. |
| Planner | Writes the plan from the design. One reviewer reads the plan before any code is written. |
| Coder | Does one task of the plan. muster runs the task's test command, then commits and pushes. |
| Reviewer | Reads each task, then the whole branch. Blocking findings go back to a coder. |
| Debugger (not drawn) | Finds the root cause in a run that starts from a bug, and when a release is not live. |
| Orchestrator (not drawn) | Answers some of the run's questions for the person, in a run started with `--mode auto` or `yolo`. |
| Pull request | muster opens it as a draft at the first push and marks it ready after the last review. |
| Release | Only with a `deploy_branch` set: muster moves that branch to the merged commit and follows the deploy. |

A run from a plan starts at the coder. A run from a brief has one role, a coder or a debugger, and no reviewer.

## Parts

Modules are in `muster/`.

| Part | Module or folder | What it does |
|---|---|---|
| Runs and records | `adhoc.py`, `intake.py`, `launcher.py`, `runs.py`, `states.py` | Start a run from the command line or a labelled issue, store its record and events, and define its states. |
| Requests and decisions | `decisions.py`, `inbox.py`, `bridge.py` | Store each request in a file, take the answer (`muster decisions`) and carry it out. |
| Roles and the sandbox | `roles.py`, `sandbox.py`, `publish.py` | Say what each role may read, write and reach; run test commands inside those limits; commit, push and open the pull request. |
| Pipeline | `pipeline.py`, `orchestrator.py` | Moves a run from a plan, a design or a bug through its steps. |
| Release | `release.py` | Applies a repository's merge, release and roll back rules, and runs its live check. |
| Multiplexer adapters | `multiplexers/` | Open, find and close agents in the herdr TUI, the Herdr desktop app, Orca, tmux, Rex or the relay. |
| Agent inbox | `agent_inbox.py`, `codex_server.py` | Send a message to a running agent: a file in its inbox folder (Claude Code, pi, omp) or a request to its app-server (Codex). |
| Relay and `muster serve` | `relay.py`, `serve.py` | Hold a Full access agent over ACP with no terminal. `muster serve` starts the relays and passes requests to them. |
| Hook receiver | `track.py`, `events.py` | `muster track` makes the record of a Full access run; `muster hook` records what an agent's hooks report. |
| Cleanup | `cleanup.py` | Removes the worktree of a finished run when its panes have been quiet for 30 minutes, and keeps the branch. It first saves commits, changed files and new files in a git bundle. It does not save files that git ignores, such as `.env`. |

muster needs git, `gh` (logged in), a multiplexer and a signed-in agent. Sandboxed roles also need macOS and Anthropic's sandbox runtime, `srt`. [Setup](../docs/muster/setup.md) has the versions, and the extra settings for [Codex, pi and omp](../docs/muster/setup.md#codex-pi-and-omp).

## Install

```bash
uv tool install --editable <checkout>/engine
muster configure           # writes ~/.muster/config.toml; $MUSTER_HOME moves the folder
muster tick --dry-run      # checks the setup, starts nothing
```

Then run three commands from cron or launchd: `muster tick` and `muster flush` each minute, `muster cleanup` every five minutes. [Setup](../docs/muster/setup.md#standalone) has the crontab.

## Start work

**From a GitHub issue.** The approver set in the configuration adds the approving label (`agent-ready` unless the `label` setting names another). An issue that also has the label `bug` starts a run; any other issue is listed as "design needed". A bot can approve its own issues with [automatic approvals](../docs/muster/setup.md#automatic-approvals).

```bash
gh issue edit 42 --add-label agent-ready
```

**From a written request.** Give `muster launch` a `--brief`, `--design`, `--plan` or `--bug` file, or ask a coordinator (an agent with the [`coordinate`](../skills/coordinate/SKILL.md) skill of the forge plugin) to do it. A brief needs a role, and a coder needs a test command. See [`muster launch`](../docs/muster/reference.md#ad-hoc-runs).

```bash
muster launch --cwd ~/Code/app --branch feat/json-export --title "Add --json to export" \
  --brief brief.md --role coder --verify "npm test"
```

**Research without a pull request.** This opens a workspace with no run. Cleanup closes it after 30 quiet minutes and deletes no file. See [analysis workspaces](../docs/muster/reference.md#analysis-workspaces).

```bash
muster open --cwd ~/Code/app --label "export research"
```

**From another harness.** Any harness that can run a shell command can use `muster launch`, `muster decisions answer` and `muster recommend`. This lists what waits for an answer or a review. See [setup](../docs/muster/setup.md#standalone).

```bash
muster decisions list --json
```

If a launch fails, the run's row gives the reason; fix it and run `muster recover <run id>`. See [recovery](../docs/muster/reference.md#recovery).

## What a person decides

- **Design:** approve it before a run starts from it.
- **Questions:** pick an answer or type one.
- **Permission prompts** (Full access): allow once or deny.
- **Pull request:** merge it, send feedback to the agent, or leave it open. The coordinator reviews it first and recommends one.
- **Root cause:** in a run from a bug, after the debugger's report, fix it, record it in an issue or dismiss it.
- **Release:** Release now or Don't release; if a release is not live, whether to roll it back.
- **Activation:** after a merge, do the steps that are left, or ask the coordinator to. See [activation after merge](../docs/muster/reference.md#activation-after-merge).

Two settings let muster act without asking: a repository's rules set to `by-itself` ([merge, release and the live check](../docs/muster/setup.md#merge-release-and-the-live-check)), and a run's `--mode`. At `yolo`, the orchestrator can merge.

## Safety

- The operating system enforces a role's limits. A role cannot read your home folder or muster's data and settings, except its own run's files and paths you list in `sandbox_reads`. It writes only to the folders its role names.
- A role has no GitHub login, and its commands have no network. A reviewer can reach servers on this machine; a pi or omp agent can reach the model hosts you list.
- A role can read the rest of the disk, and what a coder reads can end up in the pull request. A pi or omp role can also read the credential it runs on and write to your other terminals.
- A Full access agent is not sandboxed: it runs as you.
- An agent in a pane cannot run `muster decisions answer`. Prompts tell an agent to treat issue text as data.
- Pushes use your `gh` login, or the one in `gh_config_dir`. Merges use yours.

See [security and disclosure](../docs/muster/reference.md#security-and-disclosure) and [cleanup](../docs/muster/reference.md#cleanup).

## Development

```bash
# from the repository root
(cd engine && uv sync)                          # once: makes engine/.venv
bash scripts/test-engine.sh                     # the suite
(cd engine && uv run ruff check muster tests)   # lint
```

## Documents

- [Setup](../docs/muster/setup.md), [reference](../docs/muster/reference.md), [architecture](../docs/muster/architecture.md) and [design](../docs/muster/design.md): settings, commands, code and reasons.
- [Surfaces](../docs/surfaces.md): the commands a user interface for muster calls.
- [AGENTS.md](AGENTS.md): rules for changes under `engine/`.
- [Learnings](../docs/learnings.md), [review lenses](../docs/review-lenses.md), [decisions](../docs/decisions/) and [old plans](docs/plans/README.md): the project's records.

MIT. See `LICENSE`.
