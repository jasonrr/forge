# Architecture

Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.

This page shows how a piece of work moves through muster's code. The [README](../../engine/README.md) covers what muster does, and [Setup](setup.md) and [Reference](reference.md) cover configuration and commands.

## The path of one run

1. **Approved work.** There are two routes in:
   - **Issue route:** the human labels a GitHub issue. `tick` reads the label event and checks who applied it (`intake.approve`). It then draws one id for that event, which the event's intake records keep (`intake.intake`, `intake.event_record`). A bug starts a bug run; any other issue gets a "design needed" row; when the agent kind cannot be shut in, the issue gets a "start needed" row (`intake/<card>/start-needed.json`) and nothing starts.
   - **Ad-hoc route:** the coordinator agent runs `muster launch` with a brief. The engine draws the run's id under `runs/launch.lock` (`adhoc.launch_run`, `runs.new_id`).
2. **Agent launch.** Every run that `muster launch` starts is Sandboxed and has a run record (`runs/<card>/run.json`); a Full access run has a `run.json` too, made by `muster track`. The launch calls the launch engine, `launcher.ensure`. It creates a trusted worktree on the run's multiplexer (herdr TUI, Orca or herdr-core), opens a terminal and starts the agent in it with no task (on herdr-core and herdr TUI the terminal is made with the agent as its program, so nothing is typed), and gives the brief as the agent's start argument or by its inbox (Orca types one start line; nothing is typed after it). Each step is recorded before it runs, so `muster recover <card>` resumes the launch where it stopped (`intake.recover`).
3. **Agent events.** The pane's Claude Code hooks run `muster hook <event>` (`events.hook`), with the events `notification`, `prompt`, `session-end`, `stop`, `permission` and `ask`; a run's pane passes `--card`, which goes to `adhoc.hook`. Every event is saved to the run's outbox first (`runs.enqueue`), then delivered in order (`runs.drain`). A run's events go through `adhoc.deliver`. `flush` (`runs.flush`) retries anything a hook could not deliver, and notices hooks that never ran (`adhoc.reconcile`).
4. **Human decisions.** When the agent asks a question or needs approval, the hook records a request in `muster.decisions` (`bridge` waits on permission prompts). Home, web Home and `muster decisions list` show the request, and the human's answer comes back through `muster decisions answer` (`inbox`). A finished build gets the coordinator's recommendation (`muster recommend`). The human's tap carries it out (`decisions.execute`).
5. **Verified completion.** A turn end alone is not success. A run is finished by its pull request, never by a command of the agent. A run finishes only when:
   - exactly one open or merged, non-draft pull request from its branch into its base (never a fork's branch of the same name) has the worktree's HEAD as its head, and
   - no tracked file has uncommitted changes.

   `adhoc.verify` checks both conditions, reading the pull requests through `pulls.of_branch`, on the `stop` hook and on the flush, and `adhoc.complete` moves the run to finished.
6. **Activation handoff.** A merge is not activation. Every merge Muster learns of (the Merge tap in `decisions._merge`, its recovery, and a merge made elsewhere, which `cleanup.resolve` finds) calls `decisions.handoff`: the coordinator's checked handoff for that head, else "activation unknown", in the run's record (`run.json` `"activation"`). The record, not the run's final status line, is current; `muster activated` ends it.
7. **Resource cleanup.** `cleanup` (`cleanup.cleanup`) closes a finished workspace once its work is merged and its panes have been quiet. It first backs up anything that would be lost.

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
through `muster.decisions` (Retry, Skip, Stop the pipeline); Home or `muster decisions list` shows it, and
the controller reads the answer on a later flush. A reviewer runs with loopback allowed: it can reach every
service this machine serves on loopback.

## Two processes

| Process | What starts it | Entry | Main modules |
|---|---|---|---|
| CLI / timer | `muster <command>`: your timer runs `tick`, `flush` and `cleanup`; the coordinator agent runs `launch`, `recover`, `recommend` and `open` | `cli.SUBCOMMANDS` | `intake`, `adhoc`, `runs`, `cleanup`, `decisions` |
| Pane hook | Claude Code in the agent's pane runs `muster hook <event>`. | `events.hook` → `adhoc.hook` with `--card` | `events`, `adhoc`, `runs`, `bridge`, `progress`, `launcher.prompt_seen` |

The two processes share no memory. They communicate only through files under `<data dir>` (`~/.muster/data`, or `$MUSTER_HOME/data`).

## Module map

| Module | Owns |
|---|---|
| `cli` | The `muster` subcommands and which module runs each |
| `config` | Settings, their validation, the prompt files, and `data_dir()` |
| `core` | Shared plumbing: the files muster writes, the data paths, the one subprocess seam (`run`, which tests replace), the environment, and `save_json` |
| `carries` | The one-time reads of the card files an older muster left: `carry` (into the runs' records), `left` and `all_left` |
| `launcher` | The launch engine every run uses: the launch record (`plan`), `ensure` and its worktree, tab, agent and prompt steps, the launch lock, the prompt-seen evidence, and launch-failure reporting and `recoverable` |
| `intake` | The issue route: approval rules, the id of a label event, `intake` and `tick`, the "design needed" and "start needed" records, plus `recover`, which dispatches `muster recover` |
| `adhoc` | The ad-hoc route: `launch_run`, `recover`, its `hook --card`, and what its events mean (`deliver`, `reconcile`, `verify`, `complete`) |
| `roles` | What each role may touch: the contracts (`ROLES`) and one run's filled-in paths (`resolve`) |
| `sandbox` | One command inside a role's wall, under `srt`: the verify command and `role_prepare` |
| `publish` | A role run's commit, push and pull request, made by muster: `git_of`, `guard`, `stage`, `publish` |
| `conflicts` | A finished pull request that conflicts with its base: start the pipeline run that resolves it, and push the result |
| `lands` | What a conflict run (`run["lands"]`) does differently in the pipeline and in publish: the pull request it works on, an empty first round, no Skip, and landing after its task. Reads the run only and imports nothing |
| `runs` | Every run's directory `<data dir>/runs/<card>/` and its durable event delivery: `enqueue`, `drain` and `flush` |
| `events` | The hooks, a run's wait (a request of kind `wait`), and `drain` for outbox entries |
| `bridge` | The pane side of a permission prompt: record it, wait for the human's answer, then print it as the hook's decision |
| `decisions` | The request store (one JSON file per question, approval or build), the actions a tap carries out, and the activation handoff after a merge. It owns the facts of a request (`result`, `ask`, `handed_up`, `advised_by`) and of a checks reading (`verdict`, `failed`): one function saves each and one reads it. `carry_facts` runs once per data dir and writes those fields into older records from their words; `carry_facts_2` (its marker is `facts-carried-2`) does the same for problem rows, held questions (`again`), steps records (`note_by`, `choice`) and `findings.jsonl` (`lens`). Issue #585 deletes both |
| `progress` | The evidence behind each run's one-line `text` |
| `sendback` | What became of a send-back: delivered or not, at which commit, and whether its revision is pending, working or blocked |
| `states` | The table of a Sandboxed run's states and moves, and the check that tells the human when a run's records do not fit its stored state or nobody acts. It owns the facts of a run problem: each row keeps `key`, and a `failing` row and a `refused` row of a change made outside muster keep `what`; `problem` saves them, and `clear` finds a row by its kind with `what` or `key`, never by its text |
| `cleanup` | Close finished workspaces, after backing up unsaved work (Git preservation lives here) |
| `inbox` | `muster decisions list\|show\|answer`, `muster card`, and the sweep `flush` runs |
| `claude`, `codex`, `pi`, `omp` | One adapter per agent kind (`core.adapter`): launch arguments, hook settings, a role's environment, the checks before a role starts, the multiplexers a role runs on, and how its events arrive; `claude` also parses every kind's hook payloads |

**Release.** `release.py` is what happens to a repo after a pull request is ready, when its settings ask for it. A
role judges, code acts. `flush` calls `release.tick`, which holds one lock and runs its passes in turn: `merges`
(by-itself merges, and pull requests waiting for checks), `releases` (enroll merged changes, ask, move the deploy branch),
`rollbacks` (revert a release that is not live, or hand it to a debugger) and `deploys` (follow the deploy run, then
the live check). It keeps one record per repo, saved around each act so a crash is replayed. See
[setup](setup.md#merge-release-and-the-live-check).

## One store

muster keeps its records in files under `<data dir>`. Settings come from `<home>/config.toml`, and `inbox.py` lists and answers requests. `inbox.sweep` runs from `muster flush`. The design is in [`docs/decisions/2026-11-21-standalone-muster.md`](../decisions/2026-11-21-standalone-muster.md).

## Where durable state lives

| Path | Written by | Holds |
|---|---|---|
| `<data dir>/cards/<folder>/` | `carries` | The card files an older muster left: read once by the carries, written by nothing |
| `<data dir>/intake/<card>/` | `intake`, `launcher` | `needed.json` (a "design needed" record), `start-needed.json` (a "start needed" record) and `started.json` (a bug run's). An old record can still be on disk: `launch.json` (an issue run's launch record, with its `multiplexer`) and `held.json` (a held duplicate); nothing writes them now |
| `<data dir>/runs/<card>/` | `runs`, `adhoc`, `events`, `progress` | `outbox/` and `lock` for every run. Every run has `run.json` (its launch record is `run.json`'s `launch`). A run that `muster launch` starts also has `brief.md`, `caller-brief.md`, `settings.json`, `launch.lock` and `prompt-seen.jsonl`; a Full access run has none of them. Every run has `activity/`. A pipeline run's steps record is `run.json`'s `"pipeline_state"`, and its state is `run.json`'s `"state"`, changed only by `states.move` |
| `<git dir>/muster-card.json`, `muster-brief.md`, `muster-launch-owner.json` | `intake`, `launcher`, `track` | A run worktree's link to its run (it carries `multiplexer`; for a Full access run it is the run's link, made by `muster track`), the audit copy of its brief, and which launch owns the checkout |
| `<data dir>/runs/<card>/sessions/*.json`, `pr.json` | `track` | A Full access run only: one file per agent session (`state`, `at`, `agent`, `address`, `ask`, `gone`) and the last read of its pull request (`last_merged`: the newest merged one, beside an open one the reading names) |
| `<data dir>/decisions/` | `decisions`, `bridge` | One request per file; finished requests move to `archive/` |
| `<data dir>/workspaces/`, `<data dir>/backups/cleanup/` | `cleanup` | Analysis workspaces muster opened (each with its `multiplexer`), and backups made before cleanup |
| `<data dir>/logs/` | all | Timer and hook logs, and the `tick` lock |

## Tracing

- **Issue start:** `intake.tick` → `intake.intake`, which starts a bug run (`adhoc.launch_run`) or writes a "design needed" or "start needed" record. The timer's output says which step failed.
- **Ad-hoc launch:** `adhoc.launch` → `adhoc.launch_run` → `adhoc.relaunch` → `launcher.ensure`. Its record is `<data dir>/runs/<card>/run.json`.
- **Recovery:** `intake.recover` takes the tick lock, then routes the id. An id with `run.json` goes to `adhoc.recover`, which resumes through `launcher.ensure` from the step the record names. An id with no run record is refused.
- **One hook:** `adhoc.hook` (`events.hook` without `--card`) saves the event to `runs/<card>/outbox/`, then calls `runs.drain`. A delivered event is removed from `outbox/`, and `<data dir>/logs/runs.log` records every delivery and failure. A failed `stop` with a newer `prompt` behind it is dropped, because the agent works again. If an event is stuck, look at the entry left in `outbox/`: its `error` field says why.
