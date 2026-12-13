# Architecture

Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.

This page shows how a piece of work moves through muster's code. The [README](../../engine/README.md) covers what muster does, and [Setup](setup.md) and [Reference](reference.md) cover configuration and commands.

## The path of one run

1. **Approved work.** There are two routes in:
   - **Issue route:** the human labels a GitHub issue. The `tick` cron reads the label event and checks who applied it (`intake.approve`). It then creates one kanban card for that event (`intake.intake`). A bug starts a bug run; any other issue gets a "design needed" row; when the agent kind cannot be shut in, the issue gets a "start needed" row (`intake/<card>/start-needed.json`) and nothing starts.
   - **Ad-hoc route:** the Hermes agent runs `hermes muster launch` with a brief. That creates a card keyed `run:<repo>:<branch>` (`adhoc.launch_run`).
2. **Agent launch.** Every run that `muster launch` starts is Sandboxed and has a run record (`runs/<card>/run.json`); a Full access run has a `run.json` too, made by `muster track`. The launch subscribes the card notify+wake to the human's chat (`core.subscribe`), then calls the launch engine, `launcher.ensure`. It creates a trusted worktree on the run's multiplexer (herdr TUI, Orca or herdr-core), opens a terminal, starts Claude with no task, and sends the brief as the first prompt. Each step is recorded before it runs, so `hermes muster recover <card>` resumes the launch where it stopped (`intake.recover`).
3. **Agent events.** The pane's Claude Code hooks run `hermes muster hook <event>` (`events.hook`), with the events `notification`, `prompt`, `session-end`, `stop`, `permission` and `ask`; a run's pane passes `--card`, which goes to `adhoc.hook`. Every event is saved to the run's outbox first (`runs.enqueue`), then delivered in order (`runs.drain`). A run's events go through `adhoc.deliver`. The `flush` cron (`runs.flush`) retries anything a hook could not deliver, and notices hooks that never ran (`adhoc.reconcile`).
4. **Human decisions.** When the agent asks a question or needs approval, the hook records a request in `muster.decisions` (`bridge` waits on permission prompts). The gateway shows the request in Telegram or Slack (`gateway`, `channels`) and passes the human's answer back. A finished build gets the coordinator's recommendation (`hermes muster recommend`). The human's tap carries it out (`decisions.execute`).
5. **Verified completion.** A turn end alone is not success. A run is finished by its pull request, never by a command of the agent. A run's card completes only when:
   - exactly one open or merged, non-draft pull request from its branch into its base (never a fork's branch of the same name) has the worktree's HEAD as its head, and
   - no tracked file has uncommitted changes.

   `adhoc.verify` checks both conditions, reading the pull requests through `pulls.of_branch`, on the `stop` hook and on the flush, and `adhoc.complete` completes the card.
6. **Activation handoff.** A merge is not activation. Every merge Muster learns of (the Merge tap in `decisions._merge`, its recovery, and a merge made elsewhere, which `cleanup.resolve` finds) calls `decisions.handoff`: the coordinator's checked handoff for that head, else "activation unknown", in the run's record (`run.json` `"activation"`), with one Activate card per merged head as a copy. The record, not the run's final status line, is current; `muster activated` ends it.
7. **Resource cleanup.** The `cleanup` cron (`cleanup.cleanup`) closes a finished workspace once its work is merged and its panes have been quiet. It first backs up anything that would be lost.

**Roles.** `launch --role` compiles a contract from `roles.py` into three walls: Claude Code's sandbox settings
(shell commands), permission rules (Read, Grep, Glob, Edit, Write) and the `--tools` list (`claude.role_settings`,
`claude.launch_args`). The pane holds no login. Its hooks only save events; the flush runs the finish
(`adhoc.finish`): stage, then the verify command under `srt` with the same contract (`sandbox.run`), then
`publish.publish`, which commits, pushes and opens the pull request in muster's own process with hooks off.
Muster's git on a role worktree names the git directory recorded at launch (`publish.git_of`), never the one the
worktree's `.git` file points to.

### A pipeline run

`launch --plan` or `launch --design` makes an ad-hoc role run (`"pipeline": true`) whose controller is `muster/pipeline.py`. The
`flush` advances it once a minute; no agent holds the loop. The steps record is `run.json`'s `"pipeline_state"` in the run's folder, saved
before every side effect, so a crash repeats an action rather than skipping one. A `--design` run begins with two planning steps: `plan` (one walled planner writes `docs/plans/<design>`) and
`plan-review` (two reviewers side by side; after a fix round, one reviewer rechecks only the last blocking findings); when the plan holds, muster commits it with the design and the task
loop starts. The task steps are `coder`, `review`,
`branch-review`, `branch-fix`, `branch-rereview` and `conclude`, then `finished` (or `stopped`). Each step
starts fresh role sessions in new tabs of the run's workspace. The check and the commit are the role run's own
(`sandbox.run`, `publish.publish`). When a step cannot go on, `pipeline.py` opens a request of kind `question`
through `muster.decisions` (Retry, Skip, Stop the pipeline); the gateway or `muster decisions list` shows it, and
the controller reads the answer on a later flush. A reviewer runs with loopback allowed: it can reach every
service this machine serves on loopback.

## Three processes

| Process | What starts it | Entry | Main modules |
|---|---|---|---|
| CLI / cron | `hermes muster <command>`: cron runs `tick`, `flush` and `cleanup`; the Hermes agent runs `launch`, `recover`, `recommend` and `open` | `cli.SUBCOMMANDS` | `intake`, `adhoc`, `runs`, `cleanup`, `decisions` |
| Pane hook | Claude Code in the agent's pane runs `hermes muster hook <event>`. | `events.hook` → `adhoc.hook` with `--card` | `events`, `adhoc`, `runs`, `bridge`, `progress`, `launcher.prompt_seen` |
| Hermes gateway | loads the plugin at startup (`__init__.register`) | `gateway.setup`, `gateway.on_dispatch` | `gateway`, `channels/*`, `decisions`, `conversation`, `progress` |

The three processes share no memory. They communicate only through files under `<data dir>` (`$HERMES_HOME/plugin-data/muster/`), through the kanban board, and through Hermes's notifier.

## Module map

| Module | Owns |
|---|---|
| `cli` | The `hermes muster` subcommands and which module runs each |
| `config` | Settings, their validation, the prompt files, and `data_dir()` |
| `core` | Shared plumbing: the files muster writes, the data paths, the one subprocess seam (`run`, which tests replace), `kanban()`, the environment, the board check, the chat target and `subscribe()`, and `save_json` |
| `cards` | The small board cards muster posts about a run: who hears of one, how it ends, and what a repeat does. Not the wait card (`events`) or a run's own card |
| `launcher` | The launch engine every run uses: the launch record (`plan`), `ensure` and its worktree, tab, agent and prompt steps, the launch lock, the prompt-seen evidence, and launch-failure reporting and `recoverable` |
| `intake` | The issue route: approval rules, the card, `intake` and `tick`, the "design needed" and "start needed" records, plus `recover`, which dispatches `hermes muster recover` |
| `adhoc` | The ad-hoc route: `launch_run`, `recover`, its `hook --card`, and what its events mean (`deliver`, `reconcile`, `verify`, `complete`) |
| `roles` | What each role may touch: the contracts (`ROLES`) and one run's filled-in paths (`resolve`) |
| `sandbox` | One command inside a role's wall, under `srt`: the verify command and `role_prepare` |
| `publish` | A role run's commit, push and pull request, made by muster: `git_of`, `guard`, `stage`, `publish` |
| `conflicts` | A finished pull request that conflicts with its base: start the pipeline run that resolves it, and push the result |
| `lands` | What a conflict run (`run["lands"]`) does differently in the pipeline and in publish: the pull request it works on, an empty first round, no Skip, and landing after its task. Reads the run only and imports nothing |
| `runs` | Every run's directory `<data dir>/runs/<card>/` and its durable event delivery: `enqueue`, `drain`, gateway acks and `flush` |
| `events` | The hooks, a run's wait (a request of kind `wait`) with its card, and `drain` for outbox entries |
| `bridge` | The pane side of a permission prompt: record it, wait for the human's answer, then print it as the hook's decision |
| `decisions` | The request store (one JSON file per question, approval or build), the actions a tap carries out, and the activation handoff after a merge |
| `gateway`, `channels/` | The gateway side: present requests in Telegram or Slack and take the answers |
| `conversation` | A run's topic or thread, and where its messages go |
| `progress` | The evidence behind each run's status message |
| `sendback` | What became of a send-back: delivered or not, at which commit, and whether its revision is pending, working or blocked |
| `states` | The table of a Sandboxed run's states and moves, and the check that tells the human when a run's records do not fit its stored state or nobody acts |
| `cleanup` | Close finished workspaces, after backing up unsaved work (Git preservation lives here) |
| `files_backend` | Standalone only: the files backend, one JSON file per card, with the verbs of `hermes kanban` |
| `inbox` | Standalone only: `muster decisions list\|show\|answer`, `muster card`, and the sweep `flush` runs |
| `claude`, `codex`, `pi`, `omp` | One adapter per agent kind (`core.adapter`): launch arguments, hook settings, a role's environment, the checks before a role starts, the multiplexers a role runs on, and how its events arrive; `claude` also parses every kind's hook payloads |
| `hermes_private` | The only module that touches private Hermes names (see [AGENTS.md](../../engine/AGENTS.md)) |

**Release.** `release.py` is what happens to a repo after a pull request is ready, when its settings ask for it. A
role judges, code acts. `flush` calls `release.tick`, which holds one lock and runs its passes in turn: `merges`
(by-itself merges, and cards waiting for checks), `releases` (enroll merged changes, ask, move the deploy branch),
`rollbacks` (revert a release that is not live, or hand it to a debugger) and `deploys` (follow the deploy run, then
the live check). It keeps one record per repo, saved around each act so a crash is replayed. See
[setup](setup.md#merge-release-and-the-live-check).

## Two backends

`config.standalone` picks the backend. `hermes muster` leaves it `False`: the backend is `hermes kanban`, settings come
from the plugin context, and the gateway shows decisions in Telegram or Slack. The `muster` command sets it `True`
(`cli.standalone`): `core.kanban()` calls `files_backend.py` instead of `hermes kanban`, settings come from
`$MUSTER_HOME/config.toml`, and `inbox.py` lists and answers decisions. `inbox.sweep` runs the gateway's channel-free
housekeeping from `muster flush`. `tests/test_kanban_contract.py` runs on both backends, so they cannot drift. The
design is in [`docs/decisions/2026-11-21-standalone-muster.md`](../decisions/2026-11-21-standalone-muster.md).

## Where durable state lives

| Path | Written by | Holds |
|---|---|---|
| kanban board (`board` setting) | `intake`, `adhoc`, `events`, `runs`, `decisions` | One run card per run; wait, review and Activate cards; card comments such as the links (with `multiplexer`) |
| `<data dir>/intake/<card>/` | `intake`, `launcher` | `needed.json` (a "design needed" record), `start-needed.json` (a "start needed" record) and `started.json` (a bug run's). An old record can still be on disk: `launch.json` (an issue run's launch record, with its `multiplexer`) and `held.json` (a held duplicate); nothing writes them now |
| `<data dir>/runs/<card>/` | `runs`, `adhoc`, `events`, `progress`, `conversation` | `outbox/`, `sent/` and `lock` for every run. Every run has `run.json` (its launch record is `run.json`'s `launch`). A run that `muster launch` starts also has `brief.md`, `caller-brief.md`, `settings.json`, `launch.lock` and `prompt-seen.jsonl`; a Full access run has none of them. Every run has `activity/`, `progress.json` and `conversation.json`. A pipeline run's steps record is `run.json`'s `"pipeline_state"`, and its state is `run.json`'s `"state"`, changed only by `states.move` |
| `<git dir>/muster-card.json`, `muster-brief.md`, `muster-launch-owner.json` | `intake`, `launcher`, `track` | A run worktree's link to its card (it carries `multiplexer`; for a Full access run it is the run's link, made by `muster track`), the audit copy of its brief, and which launch owns the checkout |
| `<data dir>/runs/<card>/sessions/*.json`, `pr.json` | `track` | A Full access run only: one file per agent session (`state`, `at`, `agent`, `address`, `ask`, `gone`) and the last read of its pull request |
| `<data dir>/decisions/` | `decisions`, `bridge`, `gateway` | One request per file; finished requests move to `archive/` |
| `<data dir>/workspaces/`, `<data dir>/backups/cleanup/` | `cleanup` | Analysis workspaces muster opened (each with its `multiplexer`), and backups made before cleanup |
| `<data dir>/logs/` | all | Cron and hook logs, and the `tick` lock |

## Tracing

- **Issue start:** `intake.tick` → `intake.intake`, which starts a bug run (`adhoc.launch_run`) or writes a "design needed" or "start needed" record. The cron's output says which step failed.
- **Ad-hoc launch:** `adhoc.launch` → `adhoc.launch_run` → `adhoc.relaunch` → `launcher.ensure`. Its record is `<data dir>/runs/<card>/run.json`.
- **Recovery:** `intake.recover` takes the tick lock, then routes the card. A card with `run.json` goes to `adhoc.recover`, which resumes through `launcher.ensure` from the step the record names. A card with no run record is refused.
- **One hook:** `adhoc.hook` (`events.hook` without `--card`) saves the event to `runs/<card>/outbox/`, then calls `runs.drain`. A delivered event moves to `sent/` until the gateway acks it, and `<data dir>/logs/runs.log` records every delivery and failure. A failed `stop` with a newer `prompt` behind it is dropped, because the agent works again. If an event is stuck, look at the entry left in `outbox/`: its `error` field says why.
