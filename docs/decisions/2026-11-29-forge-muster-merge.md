# Forge and muster as one product

Status: draft, awaiting the human's approval. The human's answers so far are under "Decided by the human". The
build order is in `docs/plans/2026-11-29-forge-muster-merge.md`, with one plan file per phase beside it.

This design is longer than forge's one-page rule because the human asked for a comprehensive one. Each numbered
point under "Chosen approach" is sized to become one plan. Writing and reviewing the phase plans corrected
several points against the code; those are listed under "Corrected while planning".

## Problem

Forge and muster do the same job, finishing a coding task with agents, and each was written without the other.

- **Forge** (`jasonrr/forge`) is skills, a hook, pi extensions, the Herdr Home mod and the show tool. The loop is
  run by an agent reading skills. State is git and GitHub only. It has no walls, no chat surface, and it stops
  when the session that holds the loop stops.
- **Muster** (`jasonrr/hermes-muster`) is a Python engine: runs, a ledger, a decisions store, terminal hosts, role
  contracts enforced by the operating system, a pipeline whose controller is code, publishing with muster's own
  credential, and cleanup. Its only chat surface is the Hermes gateway (Slack, Telegram). Standalone, a caller
  polls a CLI.

They already overlap, and the overlap has started to drift:

| Same job | Forge | Muster | Drift today |
|---|---|---|---|
| The whole loop for one agent | `skills/*` | `prompts/builder-workflow.md` (13 steps), run by an agent that is not confined | Two copies of the loop; muster's builder opens no draft pull request checklist, so Home shows no progress for it |
| Build loop | `skills/build` (an agent controls) | `muster/pipeline.py` (code controls) | Pipeline writes no Deviations bullet and never removes the plan; forge's review removes it (`docs/decisions/2026-11-19-plans-off-main.md`). The pipeline's checklist lines read `- [x] Task 1: …` and Home counts only `T<n>`, so Home shows 0 of 0 for every pipeline pull request |
| Plan format | `skills/plan` | `pipeline.parse` | Only muster refuses a task with no Verify; forge has no check |
| Review standard | `skills/review-branch` | `prompts/role-reviewer.md`, `prompts/review-standard.md`, workflow step 9 | Default lenses differ (forge adds simplicity capped at p2); muster reads the first three lenses only |
| Start work | Home's `start()` and `skills/start` | `muster launch`, `intake.tick` | Two worktree rules, two branch rules (`deps/` and `muster/<n>` exist only in muster) |
| Agent kinds | `taskFor` and `pickAgent` in `herdr/mods/forge/model.js`; argv in `skills/plan` | `agent_kind`, adapters (agent-kinds, draft pull request `hermes-muster#112`) | Two tables of how each kind is started and addressed |
| Coordinator skills | none | `prompts/dispatch.md`, `escalation.md`, `review-standard.md`, copied by hand into `~/.claude/skills` | Not shipped by any plugin |

Muster is also mid-change: `docs/decisions/2026-11-29-agent-kinds.md` adds Codex, pi and omp in three pull
requests. The first is open as a draft (`hermes-muster#112`, branch `feat/agent-kinds`). The merge must not fork
that work.

The human's goal: forge is the front end; the skills are the ad-hoc way; muster's machinery is the work-grade way
to do the same thing; and muster offers plugins so other surfaces (Hermes, Slack, OpenMausBot) can direct the
process.

## Chosen approach

One product named Forge, in one repository, with three layers. The engine keeps the name `muster`.

```
 surfaces     Herdr Home (panel)   any harness + skills   Hermes agent   OpenMausBot bot   Slack / Telegram
                  │                      │                     │               │                 │
                  └──── status JSON + CLI (surface API v1) ────┴───────────────┘        channel contract
                                         │                                                       │
 engine       muster: launch · runs · decisions · roles and locks · pipeline · publish · cleanup · channel driver
                                         │
 loop rules   skills/ (work together)  +  engine/prompts/standards/ (one copy of the rules both read)
                                         │
 record       git and GitHub: design, plan, draft pull request checklist, findings comments, issues
```

### 1. Two ways to do the same work

The loop is forge's: design, plan, build task by task, review the branch, one pull request, the human merges.
A repo can set rules so the last steps happen without the human: the merge, the release and a check that the
work is live (point 11). No rule is set by default.
There is one question for the person: **how do you want to hand this over?** It has two answers. These words
are the ones every surface shows. "Ad hoc", "supervised" and "walled" are not used anywhere a person reads.

**Work on it together.**
It works in the conversation you are in. You see what it does and it asks you as it goes. If you stop, it stops.

**Hand it off.**
It works by itself and carries on when you leave. It messages you when it has a question and when the work is
ready to look at. It is shut in with a copy of the code and nothing else: it cannot go online and cannot send
anything out. Each step is tested and checked by a second agent before the next one starts.

| | Together | Handed off |
|---|---|---|
| Who holds the loop | The agent you are talking to, reading forge's skills | `muster/pipeline.py`; each step is a fresh role session |
| What confines the agent | You, watching | The operating system's sandbox, per role; no role holds a GitHub credential; muster makes the commits and the pull request |
| Needs the engine | No | Yes, and `srt` (Codex roles use Codex's own sandbox) |
| Starts from | Anything: an idea, an issue, a bug | Something written: an approved design, a plan, a small job with a test command, or a bug report |
| Where | Any agent session; Home | Home, a session, a labelled issue, Slack or Telegram through Hermes, an OpenMausBot bot |

- **The design conversation is always "together".** A role that is shut in cannot hold a conversation, so the
  design is written with whichever agent the person is already talking to: their session, the Hermes agent in
  Slack, or a bot. That agent then hands off with `muster launch --design`. This is what muster's pipeline
  design already said: the design stays with the human and their own session or bot.
- **Each surface offers what it can do.** A machine with no engine offers "together" only. Slack offers
  "hand it off" only, after a design conversation with the Hermes agent when one is needed.
- **The record is the same either way:** the design, the plan, the pull request checklist and the findings
  have one form (point 3). So work moves from "together" to "handed off" at the design or the plan. A build
  that has begun stays where it is: muster refuses a branch that already has commits. One artifact differs: the
  pipeline writes no learnings (open question 4).
- **Where a handed-off run ends.** At a pull request the human merges, unless the repo's own rules say it goes
  on to merge, release and a live check (point 11). The two answers above keep their words: "when the work is
  ready to look at" is still when the pull request is ready, and a repo that set those rules is told when the
  work is merged, released and live.

**There is no third way.** Muster today also runs an agent by itself that is *not* shut in: the builder behind
`muster launch --brief` and the issue label. It is not offered by Home, the skills or the coordinator, and it is
not ported to forge's skills. It keeps running unchanged inside muster for the two cases that have no shut-in
path yet, and is deleted when they do (phase 8):

- a labelled issue, until phase 7 gives issues a handed-off route;
- Codex, pi and omp, until their roles exist (agent-kinds pull requests 2 and 3).

Invariant: **forge with no muster installed behaves exactly as it does today.** Every skill and Home change below
is behind "muster is on PATH and configured". Cut test: without this, installing the plugin on a machine with no
Python breaks the path that exists now.

### 2. One repository

`jasonrr/forge` imports `jasonrr/hermes-muster` with its history (`git subtree add --prefix=engine`). The engine
keeps its own tree unchanged under `engine/`: `plugin.yaml`, `__init__.py`, `pyproject.toml`, the `muster/`
package, `prompts/`, `scripts/`, `tests/`.

- **Why a subfolder that is the whole plugin.** Hermes installs a plugin from a subfolder (`hermes plugins install
  jasonrr/forge#engine`; `_resolve_git_url` in `hermes_cli/plugins_cmd.py`; mem0 is installed this way on this
  machine) and refuses a symlink that leaves it. So everything the engine reads at run time must be inside
  `engine/`, and a Hermes-only install has no `skills/` folder at all. That fixes where shared text lives and
  which way links point (point 4): canonical files sit in `engine/`, and `skills/` links to them.
- **Standalone install** is `uv tool install --editable <checkout>/engine`, as today with a longer path.
- **History is kept by a merge commit.** The import pull request and every sync pull request are merged with
  `gh pr merge --merge`. A squash or rebase destroys the subtree history, and muster's own Merge button squashes,
  so it is not used for them. 40 of muster's 95 commits carry `Claude-Session:` trailers, which forge's rules
  forbid in new commits. They cannot be rewritten without breaking `git subtree pull`. They are kept, and the
  human is told in the pull request.
- **Records move to the repo's one set, at cutover:** muster's `docs/decisions/*` join `docs/decisions/`; its
  learnings are appended to `docs/learnings.md`; one `docs/review-lenses.md`. Its user manual (`setup`,
  `channels`, `reference`, `architecture`, `design`) moves to `docs/muster/`. Muster's old `docs/plans/*` stay
  under `engine/docs/plans/`: an engine test reads one as a fixture (`tests/test_pipeline_text.py:58`).
- **Tests stay two suites.** Node tests as today. The engine suite runs through `scripts/test-engine.sh`, which
  sets the working folder to `engine/`, clears `MUSTER_PANE` and finds an interpreter with pytest
  (`HERMES_PYTHON`, else Hermes's own). `scripts/publish.sh` runs both and skips the engine suite with a printed
  line when there is no such interpreter, as it already does for `herdr-app check`.
- **One version, from the cutover on.** `engine/plugin.yaml` and `engine/pyproject.toml` take the version
  `publish.sh` bumps. Before the cutover the engine stays at its own version, so a sync cannot conflict on it.
- **Two steps.** Phase 1 imports and proves both installs, and edits nothing under `engine/`; a sync script
  repeats the pull. Phase 1b is the cutover: the last sync, the records move, the one version, the old
  repository's README pointer and its archive. From then on `engine/` is edited only in forge. The cutover waits
  for whatever is open in `hermes-muster` to merge or close (`#112`, `#82`). Existing Hermes installs reinstall
  with `install --force` (never `remove`, which deletes the plugin's settings; a pinned install, as on mbp-dev,
  also needs its profile and `--ref`); the plugin name, its settings key, its data folder and the cron lines do
  not change.

### 3. The contract: fixtures both sides test, no shared runtime

Forge is JavaScript and Markdown; the engine is Python. They never import each other. What they share is formats,
and each format gets fixture files under `engine/tests/contract/` that both test suites read. This is the pattern
muster already uses to keep its two ledgers equal (`tests/test_kanban_contract.py`).

| Contract | Fixture | Python reader | JavaScript / skill reader |
|---|---|---|---|
| Plan file (`## Task N`, `**title**`, `**Model:**`, `**Verify:**`) | valid and invalid plans | `pipeline.parse` | `skills/plan` runs `muster plan check` when muster is present |
| Pull request checklist body (`- [ ] T<n> — <title>`, forge's form; the pipeline's writer changes to it) | bodies with ticked and unticked tasks | `pipeline` checklist writer | `progress()` in `model.js`, unchanged |
| Findings (`severity`, `verdict`, `where`, `summary`, `scenario`) | findings files | `pipeline` findings reader | `skills/review-branch` wording |
| Lenses file (`## Lenses`, `- name: charter`) | lens files | `pipeline.lenses` | the three skills that read lenses |
| Agent kinds | `agents.json`: per kind, its name, the host's name for it, the start argv | the kind adapters | `pickAgent` and the kind keys in `model.js` |
| Status (point 5) | `status/*.json` samples | `muster status` | Home's reader |

`agents.json` is a test fixture, not a file either side reads at run time: Home's `model.js` imports nothing.
The two tests are what keep the tables equal. How a kind is told to run a skill (`/forge:start`,
`$forge:start`) stays in Home alone, because the engine no longer starts skills.

Gaps the contract closes, each a small engine or skill change:

- The pipeline removes the plan before it marks the pull request ready, and writes Deviations bullets: into the
  design when the design is on the branch, else as one pull request comment.
- A `--plan` run's first commit carries the plan and the design its header names
  (`**Design:** docs/decisions/<file>.md`), as one commit `plan: <name>`: the same commit a `--design` run and
  forge's build make. The launch JSON returns `"plan"` and `"design"` paths for what it carried. After a
  hand-off from a draft, the caller (the plan skill or Home) deletes exactly those paths from the main checkout,
  as the plan skill's `mv` does today.
- Default lenses become one list: correctness, invariants, simplicity capped at p2. Both sides read every lens in
  the file; a branch review still starts at most three reviewers and says in its pull request comment which
  lenses it left out. This and the one-line finding shape change the skills on machines without muster too: it is
  the one place the no-muster invariant is bent, on purpose.
- A reviewer that reports no findings must leave a probe log, together or handed off (forge's rule; the role
  prompt accepted an empty findings file).
- `muster plan check <file>` exposes `pipeline.parse` (exit 0 valid, 1 refused, 2 could not check). The plan
  skill runs it before a hand-off. A task ends at the next `## ` heading (`pipeline.parse`), so sections after
  the last task are legal; `role-planner.md`'s sentence saying otherwise is corrected.
- Branch types are `feat|fix|chore|deps` everywhere. An issue run keeps `branch_prefix`. The join key between a
  forge track and a muster run is `(repo, branch)`; neither side stores the other's ids.
- `scripts/publish.sh` runs `herdr/mods/forge/model.test.js` and the new contract test. It runs neither today.

### 4. One copy of the loop's rules

The rules that must not differ between the two ways live once, in `engine/prompts/standards/`:

| File | Holds | Read by |
|---|---|---|
| `design.md` | The design file's four sections, one question at a time, the cut test, who approves | `skills/brainstorm`; the coordinator when it writes a design with the human |
| `review.md` | Severities, CONFIRMED or PLAUSIBLE, the finding shape, the probe-log rule, default lenses | `skills/review-branch`, `skills/build` (per-task review), `skills/plan` (adversary); `role-reviewer`; the coordinator's review |
| `plan-format.md` | The plan file's shape and what each task must state | `skills/plan`; `role-planner` |
| `implement.md` | Test first, minimal code, no dead code, explicit paths in commits, stop conditions | `skills/build` (implementer brief); `role-coder` |
| `debug.md` | Reproduce, root cause, one hypothesis at a time | `skills/debug`; `role-debugger` |

- **Engine side:** `config.prompt` gains an include: a role prompt names its standard, and the text is joined
  when the brief is built.
- **Skill side:** each skill folder holds a symlink to its standard (`skills/review-branch/standard.md ->
  ../../engine/prompts/standards/review.md`) and the skill says "read `standard.md` beside this file". Every
  harness installs the whole repository, so the link resolves. This must be proven per harness (Claude Code,
  Codex, pi, omp) before it is relied on. If one of them does not follow the link, the fallback is a copy plus a
  test in `publish.sh` that fails when the copy differs.
- **Forge's skills are not changed to run inside a muster pane.** No skill learns a new environment, and no
  brief tells an agent started by muster to run a skill. The old builder keeps its own workflow text
  (`prompts/builder-workflow.md`) untouched until phase 8 deletes both.
- **The coordinator skill ships with forge.** The coordinator is the agent a person talks to when the engine is
  in use: the Hermes agent, a bot, or their own session. `escalation`, `dispatch` and `review-standard` become
  one skill, `coordinate`:
  - write a design with the human (the design standard), then hand it off;
  - hand off a plan, a small job or a bug;
  - read `muster status`, review finished work (the review standard) and record `muster recommend`;
  - what it must never do: answer, approve or merge unless the human asked in this conversation.

  The canonical file is `engine/skills/coordinate/SKILL.md`; `skills/coordinate` links to it. Hermes registers
  `coordinate`, `review` and `design` from inside `engine/` with `ctx.register_skill`. Nobody copies files into
  `~/.claude/skills` again.

### 5. Surface API v1

A surface is anything a human uses to start, watch and decide. All surfaces use one interface. It is the CLI that
exists, plus four additions.

| Need | Command | Exists |
|---|---|---|
| Hand off a design | `muster launch --cwd --branch --title --design <file>` | Yes |
| Hand off a plan | `… --plan <file>` | Yes |
| Hand off a small job | `… --brief <file> --role coder --verify "<test command>"` | Yes |
| Hand off a bug | **`… --bug <file>`** | New (phase 7) |
| Find a root cause only | `… --brief <file> --role debugger` | Yes |
| Options on any of these | `[--agent <kind>] [--model] [--base] [--issue <n>]`; prints the run as JSON | `--agent` arrives with agent-kinds; `--issue` is new (phase 7) |
| Watch | **`muster status --json`** | New |
| Decide | `muster decisions list\|show\|answer` | Yes (answer: files backend only) |
| Merge, release, roll back | No new command. The repo's rules (point 11) and `muster decisions answer` on the request | Rules and requests are new (phase 9) |
| Review | `muster recommend`, `muster recommend-design` | Yes |
| Check a plan | **`muster plan check <file>`** | New |
| Version | **`"api": 1`** in every `--json` output; a surface that sees another number shows "update forge" and reads nothing (cut test: a renamed field would otherwise be drawn as an empty Home with no reason given) | New |
| Housekeeping | `muster tick`, `flush`, `cleanup`, `recover` | Yes |

`muster launch --brief` with no `--role` still starts the old builder until phase 8. No surface in this design
calls it. Three things exist only for the old builder and end with it in phase 8: `muster recommend-design` and
the state `reviewing` (the builder's design proposal), and `muster decisions answer --allow/--deny` (its
permission prompts). A role that is shut in never raises a permission prompt.

The command name picks the backend, as today: `muster` is always the files backend and `hermes muster` is always
the Hermes backend. One machine can have both, and a run stays on the backend it started on. So a surface reads
both (`muster status --json` and `hermes muster status --json`), shows the union, and uses each run's own prefix
for later commands on that run. On the Hermes backend the CLI refuses to answer: a panel or a bot says "answer
in your chat channel".

`status --json` is read-only:

```json
{"api": 1, "backend": "files",
 "runs": [{"card": "t_ad4cb79d", "repo": "jasonrr/forge", "clone": "/Users/j/Code/forge",
           "branch": "feat/status-json", "base": "main", "worktree": "/Users/j/.herdr/worktrees/forge/feat-status-json",
           "host": "herdr-core", "agent": "claude", "locked_in": true, "role": null,
           "state": "waiting", "text": "Your decision: question · since 14:02",
           "step": "review", "tasks": {"done": 2, "total": 5},
           "pr": "https://github.com/jasonrr/forge/pull/212", "title": "Status JSON", "updated_at": 1764424920}],
 "requests": [], "reviews": [], "blocked": []}
```

- `state` is the part before the first colon of the key `progress.state` already computes (`working`, `quiet`,
  `waiting`, `reviewing`, `review`, `reviewed`, `revision`, `turn`, `ended`, `launched`, `received`, `finished`,
  `archived`). `text` is its text unchanged, emoji included.
- `locked_in` is true for a pipeline run and for a single role run (`role` then names the role). It is false
  only for a run of the old builder, which a surface labels "not locked in".
- `requests`, `reviews` and `blocked` are what `muster decisions list --json` prints today. A request belongs to
  the run whose `card` equals the request's `ledger`. On the Hermes backend `reviews` and `blocked` are read
  from the board's database read-only, as `muster/launcher.py:474-483` already reads it: `hermes kanban list`
  carries no idempotency key and writes to the board.
- Phase 9 only adds to this shape, so `"api"` stays `1`. Nothing is renamed or removed.
  - `state` gains `held`, `deploying`, `live`, `not-live` and `rolled-back`.
  - A run gains `"release"`. It is `null` until the run's pull request has merged in a repo that names a deploy
    branch. Then it is `{"branch", "sha", "state", "deploy", "live_at"}`: the deploy branch, the merge commit,
    one of `merged`, `held`, `deploying`, `live`, `released`, `not-live`, `rolled-back`, the address of the
    deploy run or `null`, and when the live check passed or `null`.
  - A request gains `"release"`. It is `null`, or `{"ask", "branch", "sha", "changes"}` for a request of
    point 11: `ask` is `merge`, `release`, `waiting` or `not-live`, and `changes` lists what the answer covers.
  - A surface that does not know a new state still shows the run by its `text`. The new requests are ordinary
    requests with `questions` and `choices`, so a surface that draws any request draws them. A surface that
    names the keys it reads is not affected by a new key.

No push channel is added, and no folder watch. A surface polls `status`. Cut test for a daemon, a watch or
`muster wait`: nothing breaks at a one-minute poll, and OpenMausBot has its own schedules (point 6).

### 6. Three plugin shapes

"Plugin" means the adapter one surface needs. There are three shapes, because surfaces are three kinds of thing.
No registry or entry-point scheme is added: a plugin is a folder in this repository and a contract page,
`docs/surfaces.md`, with a checklist (start, watch, list, answer, review, merge, clean up) each plugin's tests
cover. Add discovery when someone outside the repository writes a surface.

| Shape | For | What it is | First members |
|---|---|---|---|
| **Skill pack** | A surface that is itself an agent | Forge's skills, with `coordinate`, calling the CLI | Claude Code, Codex, pi, omp sessions; OpenMausBot bots; the Hermes agent (`coordinate`, `review` and `design` only) |
| **Panel** | A GUI | Reads `status --json`, calls the CLI | Herdr Home |
| **Channel** | Chat with buttons | A Python module meeting the channel contract (`engine/muster/channels/__init__.py`), run by a channel host | Slack and Telegram, hosted by the Hermes gateway |

- **Hermes** is a host, not a shape: it supplies the kanban ledger, cron, the channel host and an agent. That
  agent coordinates: it gets `coordinate`, `review` and `design`, which live inside `engine/`. It does not get
  forge's loop skills, because a Hermes install holds `engine/` alone and the Hermes agent does not build.
  `engine/AGENTS.md`'s rule stands through phase 5: reuse Hermes, reimplement nothing but the ledger. Phase 6,
  if approved, is a stated exception that edits that rule.
- **OpenMausBot** gets the skill pack and forge-show from one install script that links the skill folders (today
  only `forge-show` is linked). The script takes the target folder, because where a bot reads skills depends on
  its kind and a flag (`~/.claude/skills` only with `claudeUserSkills` on; `.agents/skills` in the working folder
  for Codex bots). OpenMausBot has schedules, webhooks and a one-off `check_back`, so a bot learns that a
  decision waits by polling `muster status` on a schedule. Its bots stay callers of muster; they are not role
  hosts (cut twice already: a bot's host shell cannot be shut in).
- **Channel host.** Slack and Telegram need a process that receives taps. Today that is the Hermes gateway. The
  channel-neutral part is already separate (`gateway.py`, `channels/shared.py`). What the driver and the Slack
  channel take from the host is small: four `ctx` members (`get_config`, `spawn_task`,
  `register_platform_handler`, `register_slack_action_handler`), the Slack client the factory is handed, and the
  dispatch event. Phase 5 writes that list down as one documented interface, with a test that fails when those
  files reach past it. Hermes is its only implementation. That is documentation and a test, not a new layer.
  Outside that interface the engine still reaches Hermes for the ledger, the notifier, profiles and redaction;
  the surfaces page names those too, because a second host must replace them.
- **Slack without Hermes** is a second implementation of that host: `muster serve`, a Socket Mode app with its
  own tokens. It adds an always-on process and a credential, and reverses three cuts of the standalone design
  (Slack without Hermes, a daemon, standalone redaction). Per the human's answer it is planned as phase 6 and
  **is not built until the human approves that trade-off separately.** Telegram stays Hermes-only: it rides
  Hermes's clarify and approval internals (`telegram.py`, `hermes_private.py`), which have no standalone
  equivalent.
- **Parked for phase 6 (2026-11-30): the engine as the core that surfaces connect to.** Not approved and not
  built. Recorded so phase 6 starts from it. The model is Paperclip's design, not its code.
  - The engine owns all state: the ledger, the decisions file, the runs outbox and `status --json`. A connector
    shows that state and passes answers back. It keeps none of its own. "First answer wins" and "a double tap
    never repeats an effect" already hold.
  - A connector says what it can do (buttons, threads, files, edited messages). Where it lacks one it falls back
    to plain text and a link, and the engine makes no exception per connector.
  - One outside thread is one run, bound by the thread's root id so a replayed message cannot bind twice. The
    Telegram topic per run already works this way.
  - A connector is a Python module. Connectors as separate processes are worth it only when one arrives in
    another language.
  - Not taken: a database, tenants and access roles, an org chart, budgets, one bot per agent.
  - **One always-on process could serve two needs.** The live runs of phases 3 to 9 stalled whenever nothing ran
    `muster flush`. `muster serve` could flush on a timer and hold the Slack connection, with no state of its
    own. It is still an added process and needs the human's yes.
  - **Two things it needs first:** that yes, and a decision record that replaces "Hermes is one host… no other
    Hermes feature may be reimplemented" in `engine/AGENTS.md`.
  - Until then the acceptance gate's `notify_platform: slack` mismatch with the production Hermes settings is
    left alone: no Slack setup for muster is added to Hermes.

Who may answer, per surface (the control and its cut test):

| Surface | Control | Threat it stops |
|---|---|---|
| Slack, Telegram | Tap checked against `notify_user_id` (exists) | Another member of the chat merging |
| Hermes agent, any session | Skill rule: never answer unless the human asked in this conversation (exists) | The coordinator approving its own review |
| OpenMausBot bot | The same skill rule, tied to OpenMausBot's own label for the operator's request. The pack is not installed for a bot that anyone but the operator can write to: a bot's shell carries no identity, so a per-surface approver id cannot be enforced. On the Hermes backend a bot cannot answer at all | Another person in a shared chat merging through the bot |
| A muster pane | `MUSTER_PANE` refusal (exists) | An agent answering its own request |
| Herdr Home | None added: a click is the operator at their own machine | n/a |

### 7. Forge as the front end

**Home** reads muster beside git and gh. `loadRepo` and `tracks()` already take plain data
(`herdr/mods/forge/main.js:169`, `model.js:108`), so muster is one more input: the status JSON, once per machine,
on the existing 60-second refresh and through the existing `exec(..., {on})` so connected machines work. A run
joins its track by `(repo, branch)`. A machine with no muster, or none configured, shows nothing new and no
warning (the no-muster invariant). Only a muster that is configured and failing shows in the existing health
indicator.

```
 Needs you
 ● forge   feat/status-json   handed off · task 3 of 5 · Your decision: question   [Answer ▾]  [Open tab]
     "The plan's Verify names tests/test_bridge.py, which hangs. Retry without it?"
     ( Retry )  ( Skip the task )  ( Stop )   or type a note: [____________________]
 ● forge   fix/lens-cap       handed off · PR #214 open · reviewed: merge   [Merge] [Send back] [Open PR]

 In progress
 ◐ forge   feat/agent-table   handed off · task 1 of 4 · coder · last activity 2 min ago   [Open tab]
 ◐ charter fix/login-loop     claude working                                                [Open tab]
```

- A request's choices are buttons that run `muster decisions answer`. Merge asks for a confirmation first. On the
  Hermes backend, where the CLI refuses to answer, the row shows "answer in your chat channel" and **Open tab**,
  which works for questions on every backend because they can be answered in the pane (and for the old
  builder's permission prompts, until phase 8). A
  merge made in GitHub is already picked up by `cleanup.resolve`.
- Progress comes from the pull request checklist, as now. Muster adds the step and the state text. A row with
  no run is work done together and says nothing extra. A run of the old builder says "not locked in".
- The mockups show intent. The phase 4 plan lists where the mod's kit draws them differently (a build request's
  buttons sit in the block under the row; a file is a text field, because the kit has no select).

**Start work** asks the one question:

```
 Start work                                        forge ▾
 ( ) From an issue   #212 Status JSON for surfaces
 (•) From scratch    Title [ Cap the lens list at three      ]
                     Brief [ Branch reviewers read every lens…]

 How do you want to hand this over?
 (•) Work on it together   It works in a tab here and asks you as it goes.
 ( ) Hand it off           It works by itself, shut in with a copy of the code, and
                           messages you when it has a question or the work is ready.

     What it starts from   (•) An approved design  [ docs/decisions/2026-11-29-lens-cap.md ]
                           ( ) A plan              [                                      ]
                           ( ) This brief, and a test command  [ node --test show/*.test.mjs ]
                           ( ) This brief, as a bug report

 Agent  [ claude ▾ ]                                [ Cancel ]  [ Start ]
```

- "Hand it off" appears only when a muster answers on that machine and the picked kind has roles (Claude Code
  today; Codex after agent-kinds pull request 2; pi and omp after 3). When it cannot be offered it is not drawn.
  "As a bug report" appears once phase 7 has landed (`muster launch --help` names `--bug`).
- "What it starts from" is prefilled from the repo's draft design or plan. With none of the four, the dialog
  says: write the design together first.
- The preselected answer is the repo's `build-with:` line (below); Home stores no default of its own.
- For a hand-off Home makes no worktree: `muster launch` does, through its host. Home then opens the track pane
  on the worktree path from the launch JSON, and deletes the draft files the launch JSON names (point 3).
- A draft row's **Dispatch** button asks the same question (today it only runs the plan skill).

**Skills.** Each skill that reaches a hand-off point asks the same question in the same words when muster is
present, and runs one command:

| Skill | When | Hand-off |
|---|---|---|
| `brainstorm` | The design is approved | `muster launch --design` |
| `plan` | The plan has passed its two reviewers | `muster launch --plan` |
| `debug` | The human wants the cause found, or found and fixed, without them | `--role debugger`, or `--bug` after phase 7 |
| `start` | The brief is a small job and the repo documents a test command | `--role coder --verify` |

A hand-off replaces forge's dispatch contract: no report line, no `.claude/dispatch-log.md`, no cleanup rule in
the skill, because muster's card, checked completion and cleanup do those jobs. The existing dispatch stays for
machines without muster. `skills/setup` writes `build-with: together|handed-off` to the dev-loop file as the
answer the prompts preselect, and can write a first `~/.muster/config.toml`.

**Show.** No change. A chat surface that wants a picture runs `show.mjs page`, as OpenMausBot does.

### 8. Work that arrives without you: issues and bugs

A labelled issue and a bug report are the two starts that have no approved design. Today the old builder takes
both. Phase 7 gives each a handed-off route, in code:

- **Permissions stay in code.** Muster fetches the issue with its own login and picks the route by rule, as it
  picks `bug` today. No agent decides what it is allowed to do. There is no orchestrator agent: an agent that
  holds permissions and reads untrusted text is the one an injected instruction lands on, and asking it to check
  for injection does not help, because the checker is the target.
- **Issue text goes to shut-in roles as quoted data**, under a fixed header and a size cap, as reviewer findings
  already reach the next coder. Today's rule, "issue text never enters a brief", becomes "never enters the brief
  of an agent that is not shut in". The protection is the lock: a misled debugger has no internet and no
  credential. The worst it can do is write a wrong root cause, which the human reads before anything is built.
- **Who can put text in front of a role** is the existing control: only the configured approver's label, or a
  bot named in `auto_approvers` (today the human and Sentry), starts work. Cut test for more: this is not a
  lights-off factory, and the human reads every design, root cause and pull request.
- **A bug** (`--bug`, or a labelled issue carrying the bug label): a debugger role finds the root cause. Muster
  shows it to the human as a request: fix it, or leave it, with room for a note. "Fix it" makes the root-cause
  file the design, and the run goes on as a `--design` run: planner, plan reviewers, tasks, branch review. The
  human approves the root cause, not the plan, as forge has it for designs.
- **A feature issue** needs a design, and a design is a conversation. Muster opens a "design needed" card. On
  the Hermes backend that wakes the coordinator, as a finished build does today. On the files backend it shows
  in `status` under `reviews`. The coordinator writes the design with the human, then runs
  `muster launch --design <file> --issue <n>`, which ties the run to the issue's card so the pull request
  closes it.
- **Until a kind has roles** its labelled issues still go to the old builder. The rule is in code: the
  handed-off route when the configured kind has roles, else the builder. No new setting.

Phase 8 deletes the old builder (`prompts/builder-workflow.md`, the issue and ad-hoc brief prompts, plain
`--brief`) once phase 7 and agent-kinds pull requests 2 and 3 have each had a live run.

### 9. Many agent kinds

The agent-kinds design is taken as written. Its first pull request (A1, `hermes-muster#112`: kinds and plain
runs) lands where it is and comes over with the last sync. The second (A2: Codex roles and model tiers) and third
(A3: pi and omp roles) are built in forge under `engine/` after the cutover, unless already open in
`hermes-muster` then. That design plans each one after the one before has had its live run, so A2 and A3 have
no plan file yet; the roadmap carries them as rows.

What this design means for it:

- **A1's plain runs are runs of the old builder.** They are how Codex, pi and omp work by themselves until
  their roles exist, and they go when phase 8 does. A2 and A3 are what let those kinds be handed off.
- **`model_tiers` is keyed by kind** (`codex:sonnet=<model>`), a change to A2. The agent-kinds design has one
  list, which gives a pi run Codex's model name once two kinds are in use on one machine.
- **Credentials for roles need the human's yes.** A2 and A3 give a Codex role a link to the login and a pi or
  omp role its API keys in a per-run folder. That is a credential inside the lock. The trade-off: without it a
  shut-in non-Claude role cannot reach its model at all. With it, a role that is misled can spend that key or
  login, though not reach GitHub. The agent-kinds design was approved by a session agent on the human's
  instruction; this point is listed under "What the human does" in the roadmap so the human sees it once.
- **pi and omp roles need an API key, not a subscription login,** and do not run on the herdr TUI host
  (agent-kinds point 5). A person on a pi or omp subscription can work together but cannot hand off.
- `engine/tests/contract/agents.json` (point 3) is the fixture both tables are tested against.
- Home's agent picker ends in `muster launch --agent <kind>` for a hand-off.

Mixed kinds inside one pipeline stay cut, as in agent-kinds: nothing asks for it, and the kind on the launch
record makes it a small later change.

### 10. State

| Kind | Where | Owner | If lost |
|---|---|---|---|
| The record: design, plan, checklist, findings, issues, learnings | git and GitHub | The loop, together or handed off | Nothing recovers it; this is the product |
| Run machinery: cards, run folders, decisions, outboxes, release records (point 11) | `<data dir>` or the Hermes kanban board | muster | A live run needs `recover`; finished work is unaffected. A lost release record asks again about work that is merged and not released |
| View cache | Herdr `shared.json` | Home | Repainted on the next refresh |
| Per-repo settings | `.claude/dev-loop.md`, `docs/review-lenses.md` | The repo | n/a |
| Per-machine settings, with the merge, release and live rules of each repo (point 11) | `~/.muster/config.toml`, or Hermes `config.yaml` | The operator | n/a |

Forge's sentence "state lives in git and GitHub only" becomes "the record lives in git and GitHub only". A run
stays on the backend it started on, as today; no data moves between backends.

### 11. Merge, release and the live check

Today a handed-off run ends at a pull request. The engine merges only on the human's tap (`decisions._merge`),
says it does not deploy, and leaves what is left to do on an Activate card (`decisions.handoff`). This point lets
a repo set rules so that work merges, is released and is confirmed live without the human. Every rule is off by
default. **A repo that sets nothing behaves exactly as today.**

**A role judges, code acts.** No role holds a merge or deploy credential, before or after this point. A role
that reads a diff, an issue or a log can be steered by what it reads, so a role only returns a verdict. Code
checks the repo's rule and does the act, with the human's own GitHub login, in the engine's once-a-minute pass
(`muster flush`, which cron already runs on both backends). Code reads the rule again right before each act.

The rules are settings per repo, in the `owner/name=value` lists the engine already uses (`reviewer_model`).
They live in the operator's settings and not in the repo: a change could otherwise rewrite the rule that gates
it.

| Setting | Values | Not set |
|---|---|---|
| `merge_rule` | `ask-me`, `by-itself` | Ask me |
| `merge_paths` | The folders and files a change must stay inside to merge by itself | `by-itself` is refused when the engine starts |
| `deploy_branch` | The branch that deploys, for example `production`. It may be the base branch | No release step. No deploy is followed |
| `release_rule` | `ask-me`, `by-itself`, `never` | Ask me |
| `live_check` | One command that exits 0 when the release is live | The deploy run is followed. Nothing is called live |
| `rollback_rule` | `ask-me`, `by-itself` | Ask me |

**Merge.** With `ask-me` nothing changes: the coordinator reviews and the human taps Merge. With `by-itself`
code merges without a tap when all four hold:

1. **The reviewer's verdict is clean.** The run is a pipeline run. Its branch review reported no p1 and no p2,
   so there was no fix round. Nothing was skipped. The pull request's head is still the commit the pipeline
   finished at. A sent-back revision, a small job and a run of the old builder are never clean.
2. **Checks are green.** GitHub is the judge: its merge state is clean and every check on the head has passed.
   While checks run, code waits and reads again on the next pass. Branch protection is never bypassed.
3. **The coordinator recommends merge** for that head (`muster recommend --choice merge`).
4. **The change stays inside `merge_paths`.** Code reads the changed files from GitHub. A file outside the
   list, a rename from outside it, or a file list GitHub cut short means no.

Anything else falls back to the human's tap. It is the same build request, it stays open, and it says which
condition did not hold. A merge by itself runs the code the tap runs (`gh pr merge --squash
--match-head-commit`) and then tells the human in one line.

The judge is the coordinator, not a new role. Its recommendation exists today (`decisions.recommend`), is pinned
to one head, and is refused unless the pull request is the run's own. A shut-in release role that returns merge
or hold would add a fifth role contract, a prompt and a pipeline step, to say again what the shut-in reviewer's
verdict and the coordinator's recommendation already say. The coordinator is not shut in, so its word alone
merges nothing: code checks the other three conditions itself, and `merge_paths` bounds what both judges can be
talked into.

**Release.** Release is a separate step with its own rule. It exists when `deploy_branch` is set and is not the
base branch. When the deploy branch is the base branch, the merge is the release and there is no second step.

- **A release moves the deploy branch forward to a commit of the base branch. It never cherry-picks.** So
  releasing one change releases everything merged before it. Every release request says so in plain words and
  lists those changes.
- **By fast-forward, not by pull request.** Code asks GitHub to move the branch with `force` off, after checking
  that the commit is on the base branch. GitHub refuses a move that is not a fast-forward. Each of GitHub's ways
  to merge a pull request writes a new commit on the target, so the deploy branch would hold commits the base
  branch does not, and "what is released" would stop being "the base branch as of this commit". The move is one
  call and needs no checkout. A repo whose deploy branch only accepts pull requests refuses the call: the human
  is told, the changes are held, and that repo keeps `never`.
- **`never`:** the engine stops at the merge, as today.
- **`by-itself`:** each merged change is released at once.
- **`ask-me`:** both shapes of asking, with one mechanism. A pull request is not always a whole feature, so
  each merged piece of work raises a request with **Release now** and **Hold for later**. Held work collects
  into one standing request, **Release what is waiting (N changes)**, which lists them and has one choice,
  Release now. Each new hold replaces the standing request with one that lists the new set. Both requests ask
  the same thing: move the deploy branch to the base branch as of this change. "Release now" on either one
  releases every change before it, held or not, and closes the requests it covered.
- Only work the engine ran gets a request. A change merged some other way rides along with the next release
  and is named in its list.

**Live.** Code waits, then checks. After a release, or after a merge when the base branch deploys, the engine:

1. Follows the repo's own deploy until it ends: the GitHub Actions runs GitHub started for that commit on the
   deploy branch (`gh run list --commit`). The repo's pipeline deploys. The engine has no deploy runner.
2. Runs the repo's `live_check`. It is the operator's own command from the engine's settings, the same idea as
   `--verify`. It runs in an empty folder outside every checkout, with `LIVE_SHA`, `LIVE_BRANCH` and
   `LIVE_REPO` set.

Pass: the run is marked **live** and the human gets a notice. A repo with no `live_check` is never called live.
It ends "released, not checked live".

Fail: the deploy run failed, or the check failed on three passes in a row, or an hour went by. The deploy log
and the check's output go to the debugger role as quoted data, under phase 7's fixed header and size cap. The
debugger is shut in. It finds the root cause, and the human gets one request with three choices:

- **Fix it** continues as point 8's bug flow. The root cause becomes the design. The fix is planned, built,
  merged and released by the same rules.
- **Roll back** is code. It opens one pull request that reverts what that release carried, merges it when its
  checks are green, releases it the same way, and checks live again. The tap on Roll back is the human's tap
  for all of it. With `rollback_rule` set to `by-itself` the roll back starts when the release fails, without
  waiting, and the request that follows offers Fix it and Leave it. A roll back that is itself not live stops
  and tells the human. Code never rolls back a roll back.
- **Leave it** ends there. The run stays "not live".

When no debugger can start (no `srt`, or an agent kind with no roles), the request still comes. It shows the end
of the log in place of a root cause, and offers Roll back and Leave it.

The Activate card is unchanged. It carries steps a person does by hand, which a live check does not prove.

**What a person sees.** The same words on every surface: "by itself", "Release now", "Hold for later", "live".

Home:

```
 Needs you
 ● forge   feat/export-csv    handed off · PR #231 merged · Your decision: release   [Answer ▾]  [Open PR]
     "PR #231 is merged into main. Release it to production now?
      Releasing it also releases 2 earlier changes that are merged and not released yet:
      PR #228 Fix the lens cap · PR #229 Status JSON"
     ( Release now )  ( Hold for later )
 ● forge   fix/lens-cap       handed off · held for later · Your decision: release   [Answer ▾]  [Open PR]
     "Release what is waiting (3 changes)
      PR #228 Fix the lens cap · PR #229 Status JSON · PR #231 Export CSV
      This moves production to main as of PR #231. To keep holding, do nothing."
     ( Release now )
 ● forge   feat/export-csv    handed off · not live · Your decision: root cause   [Answer ▾]  [Open deploy]
     "The release of PR #231 to production is not live: the live check failed after the deploy passed.
      Root cause: the health route reads EXPORT_BUCKET, which the deploy does not set (src/health.py:14)."
     ( Roll back )  ( Fix it )  ( Leave it )   or type a note: [____________________]

 In progress
 ◐ forge   feat/export-csv    handed off · released to production 14:02 · following the deploy   [Open deploy]

 Done this week
 ✓ forge   #231 Export CSV          merged 2h · live
 ✓ forge   #228 Fix the lens cap    merged 1d · held for later
 ✓ forge   #225 Faster list         merged 3d · rolled back
```

Home asks for a confirmation before Release now and Roll back, as it does before Merge. When the base branch
deploys, the Merge confirmation says that the merge starts the deploy.

A chat card, and the three notices:

```
 Export CSV
 PR #231 is merged into main. Release it to production now?
 Releasing it also releases 2 earlier changes that are merged and not released yet:
 • PR #228 Fix the lens cap
 • PR #229 Status JSON
 • Release now: moves production to main as of PR #231. The deploy starts and is checked live.
 • Hold for later: nothing is released. It waits with the other held changes.
 [ Release now ]  [ Hold for later ]

 ✅ Merged by itself · PR #231 · the reviewer found nothing to fix, checks passed, Ella recommended merging, and the change stays inside the listed paths
 ✅ Live · PR #231 Export CSV · released to production 14:02 · checked 14:09
 ⚠️ Not live · PR #231 Export CSV · the deploy failed. The root cause is being found. Nothing was rolled back.
```

The `coordinate` skill gains one section. Its rule lines:

```
 A recommendation to merge is a judgment. In a repo whose rule is "by itself", code may merge on it with no tap.
 Recommend merge only for work you would merge yourself, and say what the merge triggers.
 Release now, Hold for later, Roll back, Fix it and Leave it are the human's answers. Never answer them.
 You never merge, move a branch, start a deploy or revert. If asked to, say that code does it on their answer.
 When they ask what is live: read `release` on each run in `muster status --json`, and say "live" only for `live`.
```

The new requests are answered through the doors of point 6 and by no one else.

**Controls, each with its cut test.** The operator is the human on their own machine. Each control below is
kept because something concrete breaks without it.

| Control | What breaks without it |
|---|---|
| A role returns a verdict and never acts | The text a role reads is where an injected instruction arrives. A role with a merge or deploy credential is the one that instruction lands on |
| The reviewer's clean verdict is required | Work merges by itself although the second agent found a p1 or p2 in it |
| GitHub's check state is required, and branch protection is never bypassed | A red build merges and deploys |
| The coordinator's recommendation is required | Work that is correct and is not what the human asked for merges. The reviewer checks the diff, and only the coordinator checks it against the request |
| `merge_paths` | Both judges read the same diff. Text in it that talks both of them round would merge a change to the deploy workflow or to what holds its secrets |
| The rules live in the operator's settings, not in the repo | A change edits the rule that gates it |
| The rule is read again right before the act | Checks turn red, or the head moves, between the recommendation and the merge |
| A release only fast-forwards to a commit of the base branch | A commit that never merged is deployed, or a fix made on the deploy branch is dropped |
| The live check is the operator's command, run outside every checkout | A change that merged by itself rewrites the script the check runs. Code would then run it outside any lock, with the operator's login |
| The log and the check's output reach the debugger quoted, and it is shut in | Phase 7's control, reused. A build log is text the merged code can write |
| Code never rolls back a roll back | A roll back that fails starts another, without end |
| Home confirms Release now and Roll back | One stray click starts a deploy |

No control is added for who may answer (point 6 covers it) or for who may recommend. An agent that is not shut
in already holds a GitHub login, and phase 8 removes the last one the engine starts.

**The cost, stated once.** This point adds six settings, three requests (release one change, release what is
waiting, and the choice after a failed release), five state values, one record per repo and one engine module.
It adds no role, no command and no credential. The engine now acts on a repo after the pull request, which it
never did, and a person who sets `by-itself` twice has work that goes from a design to production with no tap.
The human accepted that cost for repos that ask for it. A repo that sets nothing pays none of it: no new
request, no new state and no new call to GitHub.

## Approaches considered

1. **One repository, engine as a subfolder, shared rules in one place (chosen).** Costs a repository move during
   in-flight work, handled by the subtree pull, and makes forge's repo a two-language repo.
2. **Two repositories joined by a versioned contract.** No move. The loop's rules stay written twice, held equal
   only by tests across two release cycles. The drift table above is what that produces. Rejected by the human.
3. **Rewrite one side in the other's language** (the engine in Node inside the plugin, or the mod as a thin client
   of a Python server). Deletes the two-suite cost, at the price of rewriting 12,000 tested lines or adding a server.
   Not considered further: nothing breaks without it.

## Cut and why

- **A third way: handed off but not shut in.** The first draft had it ("supervised": forge's skills in a muster
  pane). The human cut it: if you hand work off it should be shut in, and roles should be given what they need.
  With it went a fourth environment in every skill, a rewritten builder brief, and the draft-versus-ready pull
  request reconciliation.
- **An orchestrator agent with permissions.** See point 8. Code holds the permissions.
- **An intake role that rewrites issue text before a role sees it.** It would improve a brief's quality, not
  safety. The control today is who may label an issue. Add it when issues come from someone other than the
  human and Sentry.
- **A designer role.** The design conversation is "together", with the agent the person is talking to.
- **Reviewer panes that follow the session's kind, and `muster tier`.** Forge's review-branch starts Claude
  reviewers whatever the session's kind. That is how forge works today and is not part of this merge.
- **A daemon, an event stream, `muster wait`.** A one-minute poll is enough for a panel and for cron-driven chat,
  and OpenMausBot has schedules. The phase 5 plan keeps `muster wait` as a conditional task with its trigger
  stated, in case the check on mbp-dev shows bots there cannot be scheduled.
- **A plugin registry or entry points.** Three shapes, all in this repository. Add when an outside surface exists.
- **Renaming the engine.** `muster`, `~/.muster`, the Hermes plugin key and the cron lines stay (the human's answer).
- **One ledger for both backends.** The files ledger and Hermes kanban stay two, held equal by the contract test.
- **Telegram without Hermes.** It is built on Hermes internals.
- **OpenMausBot bots as roles; a router role; parallel tasks; mixed kinds in one pipeline.** Each was cut in a
  muster design for a reason that still holds.
- **Home answering on the Hermes backend.** It would let the Hermes agent answer through the same door. The pane
  and the chat already answer.
- **A Linear source, task runs outside a repo** (`docs/decisions/2026-11-20-command-center.md`, steps 2 and 3).
  Unrelated to this merge.
- **Moving the locks to containers, or to Linux.** The role-contracts design covers why.
- **Research with no pull request, handed off.** Muster's analysis workspaces are not shut in. They stay as
  they are, opened by the coordinator when the human asks; a read-only research role waits for a need.
- **Pipeline enforcement of the probe log.** The standard and the role prompt require it; code that refuses an
  empty findings file without one waits until a reviewer is seen skipping it.
- **A role that merges or deploys itself.** A role reads the diff, the issue text and the logs, which are the
  texts an injected instruction arrives in. A credential held by that role is what the instruction wants.
  Shutting the role in does not help once it holds a way out. So a role judges, and code holds the login and
  reads the rule (point 11). It is the reasoning that cut the orchestrator agent in point 8.
- **A shut-in release role that returns merge or hold.** The reviewer's verdict and the coordinator's
  recommendation already say it (point 11). Add it when a repo wants "by itself" with no coordinator.
- **`gh pr merge --auto` and merge queues.** Code waits for GitHub's check state and merges at the reviewed
  head. Auto-merge would leave a merge armed on the pull request after the rule was read, and point 11's rule is
  read right before the act. The engine's own test pins that no merge passes `--auto`
  (`engine/tests/test_decisions.py:456`). GitHub still decides what "checks pass" means, through its merge
  state and branch protection.
- **A release by pull request, and cherry-picked releases.** A release is "the base branch as of this commit"
  (point 11). Either one makes the deploy branch hold what the base branch does not.
- **A deploy runner, and a deploy command code runs for a repo with no pipeline.** A deploy command builds the
  repo's code outside any lock, with deploy credentials, and needs a clean checkout, logs and time limits. That
  is not small. A repo with no pipeline keeps `never`, or lets its host deploy from the branch: the engine then
  finds no deploy run, waits five minutes and goes to the live check.
- **A shut-in role that judges "live".** A role that reads logs code fetched for it and says live or not, when
  the check passes. Optional, and not built: the check's exit code is the judgment.

Nothing the human asked for is cut without the human's word. Standalone Slack is planned and gated on a separate
yes, as answered.

## Risks

- **A handed-off run is only as good as what it starts from.** A role cannot ask a clarifying question; it
  stops and the human is asked to retry, skip or stop. A thin design costs a round trip per gap. The plan
  reviewers are the control.
- **Until agent-kinds pull requests 2 and 3 land, handing off is Claude Code only.**
- **A skill-relative symlink may not survive one harness's install.** Proven per harness in phase 3 before any
  skill depends on it; the fallback is stated in point 4.
- **Two test suites in one release script.** A red Python suite blocks a skills-only release. Accepted: the
  alternative is shipping an engine nobody tested.
- **`hermes plugins install owner/repo#subdir` names the installed folder.** Seen for mem0; proven for this plugin
  on a scratch `HERMES_HOME` in phase 1 before the old repository is archived. Hermes's package manager still
  takes a lock and writes a receipt in the real Hermes checkout during that scratch install; the proof script
  checks the real plugin list, metadata and config are unchanged.
- **This repository's own lens file drops simplicity from branch reviews.** After the cutover it holds four
  lenses in muster's order (correctness, invariants, channel-safety, simplicity) and a branch review starts
  three. Kept: a missed channel-safety p1 costs more. The review comment names the lens it left out.
- **This machine cannot run the engine suite as it stands.** Its Hermes has no pytest. `publish.sh` here skips
  the engine suite unless `HERMES_PYTHON` is set, so a release cut here can ship an untested engine. The release
  machine needs that variable set once.
- **The phase plans rest on interfaces that do not exist yet.** Each later plan was written against the earlier
  plans' text. The roadmap's rule (review a plan again before dispatch when an earlier phase deviated) is the
  control.
- **"By itself" rests on two judges that read the same diff.** The reviewer is shut in and the coordinator is
  not, and one injected text can reach both. `merge_paths` and GitHub's checks are the parts no text can talk
  round. A repo should list only folders where a wrong merge is cheap to undo.
- **The old builder can record a recommendation until phase 8.** It is not shut in. Its own work never merges
  by itself, because that needs a pipeline's verdict. A repo that gives the old builder a bot login with fewer
  rights should not set `by-itself` before phase 8.
- **"Live" means the check passed.** A thin check calls broken work live. A flaky check starts a debugger, and
  with `rollback_rule` set to `by-itself` it reverts good work. Both rules default to asking.
- **The human's login must be allowed to move the deploy branch.** Where it is not, every release is refused
  and the changes are held.
- **Each hold writes a new standing request.** A person who holds ten changes gets ten cards, each replacing
  the last. Accepted: a request's text cannot change once a channel has shown it.

## Corrected while planning

Each of these was a claim in an earlier draft that the code or the human corrected. The text above has the fix.

- Three ways to run became two, and the words a person reads changed with them (the human, 2026-11-29).
- `muster` never reports the Hermes backend; `hermes muster` does. A surface reads both.
- The pipeline's checklist lines and Home's counter did not match.
- Hermes cannot register a skill that lives outside `engine/`, so canonical shared files live in `engine/`.
- The channel host is four `ctx` members plus the Slack client and the event, and the engine reaches Hermes
  elsewhere too.
- A per-surface approver id for OpenMausBot cannot be enforced.
- A missing muster must be silent in Home, or the no-muster invariant breaks.
- `agents.json` cannot be read at run time by either side.
- A `--plan` run did not carry the plan or the design to the branch.
- `cleanup.resolve` sees a merge only for a run that has a chat topic (`notify_topics`), so it sees none on the
  files backend. An open request for a merged pull request is ended by `decisions.obsolete`. Phase 9 finds
  merges itself (point 11).

## Open questions

1. **Does every harness follow a symlink inside a skill folder, including a linked `SKILL.md`?** Phase 3, task 1
   answers it by test.
2. **How does an OpenMausBot bot learn that a decision is waiting?** Answered from OpenMausBot's source: it has
   schedules, so the pack polls `muster status`. Phase 5 confirms it on mbp-dev.
3. **Who may answer in a shared OpenMausBot chat?** Answered: the skill rule, and no pack for a bot others can
   write to. Phase 5 confirms which bots on mbp-dev qualify.
4. **Does the pipeline write learnings?** Forge's build does; the role-pipeline design cut it. Left cut here; a
   plan can name it as a coder task.
5. **Does a small job need a second agent's check?** A single coder role is tested but not reviewed before its
   pull request opens; the coordinator and the human review it then. If that proves thin, a small job becomes a
   one-task plan.
6. **Are the kept `Claude-Session:` trailers in the imported history acceptable?** The alternative is a squashed
   import with no history, which the human's "one repo, with its history" answer rules out.

## Decided by the human (2026-11-29)

- One repository: forge imports muster with its history.
- The surface plugin interface is designed so Slack can run on either host; standalone Slack is a late phase the
  human approves separately; Hermes keeps serving Slack and Telegram meanwhile.
- The product is Forge; the engine keeps the name `muster`.
- Two ways, not three: work on it together, or hand it off, and handed off always means shut in.
- Words a person reads say what happens, with no product names or terms of art.
- No orchestrator agent. Who may label an issue is control enough for issue text today; the intake role stays
  optional and unbuilt.
- Merge, release and the live check (point 11): a repo can set rules so work merges, is released and is
  confirmed live without the human. Off by default. A role judges and code acts. Release is its own step, moves
  the deploy branch to a commit of the base branch, and asks per change with a standing request for held work.
  Code follows the deploy and runs the live check. A failed release goes to the debugger and comes back as Roll
  back, Fix it or Leave it. The new settings, requests and states are a cost the human accepted.

## Deviations

- T1 commit a41c958 — deviation: none. Upstream had moved to `a6c23a8` (96 commits, 230 files, 40 with a `Claude-Session:` trailer; the human accepted the kept trailers on 2026-11-29). The design and this phase's plan were copied onto the branch from `feat/forge-muster-merge` (#79), where the other plans stay — parked: none
- T3 commit 6d820a1 — deviation: none. The three `[UNVERIFIED]` items held on MBP-Dev.local: Hermes installs in an empty home without a prompt and its scan passes the tree; GitHub serves a branch commit by SHA; a scratch install makes the real checkout's package manager prepare dependencies for the scratch data root, and leaves the real home's plugins, metadata and settings unchanged — parked: none
- T4 commit 9e5d205 — deviation: one sentence added to `AGENTS.md` after review (a `-k` passed to `test-engine.sh` replaces its built-in filter). Review notes ruled not worth a change, all p3: `sync-engine.sh` accepts a detached HEAD and words every pull failure as a stopped merge (the script is run once more, in p1b, then removed); `check-engine-install.sh`'s header says it checks `~/.muster` when it only points `MUSTER_HOME` at a scratch folder — parked: none
- review commit 9617dd6 — deviation: the root `.gitignore` now ignores `engine/uv.lock` and `/package-lock.json` (the worktree bootstrap writes both, and the first broke the install proof and the cleanup gates), and the merge rule in `AGENTS.md` names the import pull request as well as sync ones. Neither file was in the plan's list — parked: https://github.com/jasonrr/forge/issues/81 (a show test that fails on `main` on this machine and stops `publish.sh`; not from this branch)
- T2 commit 1a323f5 — deviation: the full suite takes 6 to 7 minutes on MBP-Dev.local (2064 passed, 24 skipped, 2 deselected in 378 to 428 s), over step 6's 240 s limit: `tests/test_kanban_contract.py` drives the real `hermes` CLI in a fresh home per test. The human approved the merge with this known on 2026-11-29; later phases budget 8 minutes for a whole-suite run. Hermes's `.venv` has pytest here, so no `HERMES_PYTHON` wrapper was made. The controller made step 8's `publish.sh` edit itself. Review notes ruled not worth a change, both p3: a relative `HERMES_PYTHON` is resolved after the `cd`, and an unusable one falls through to Hermes's interpreters without a message — parked: none
- Live run, 2026-11-29, MBP-Dev.local, `main` at 1e18745 then release v0.7.6 (e101bd6) — result: `check-engine-install.sh` ok; a scratch standalone install of `engine/` launched an old-builder run that opened jasonrr/forge-p1-live#1, and its brief carries `engine/prompts/builder-workflow.md`. Deviations: (1) the first launch was refused because `mktemp -d` gave a path under `/var`, which the host reports as `/private/var`; it worked with the physical path. (2) Step 7's first check fails: the run names `~/.local/bin/muster` (the installed copy, an editable install of `~/Code/hermes-muster`), not the scratch one, because every muster command puts `~/.local/bin` first on `PATH`. The human accepted this partial proof on 2026-11-29; the hook path is proven when phase 1b reinstalls muster from forge. Both are in `docs/plans/muster-findings.md` on `feat/forge-muster-merge`. (3) Step 8: the Claude Code cache for 0.7.6 has the same skills as the checkout; omp and Codex have no forge installed on this machine, so the omp `[UNVERIFIED]` item stays open. (4) hermes-muster#120 (Codex roles, the roadmap's A2) merged upstream as `dd541eb` before the cutover and comes over by sync instead of being built in forge — parked: none
- 1b T1 commit 5d3b320 — deviation: the last sync pulled one commit (hermes-muster#82, the Orca wait, `370d2a0`); #112 and #120 had come over before. Step 6's check was changed: the suite takes 7 minutes here, so a 280 s alarm over the whole suite would always fire. The two filtered tests were run alone first (2 passed in 0.6 s in a Herdr desktop session), the filter was removed, and the whole unfiltered suite then passed under a 560 s alarm (2108 passed, 26 skipped). `AGENTS.md` lost its sentence about the filter — parked: none
- 1b T2 commit c9eaed6 — deviation: none in substance. Counts at `370d2a0`: nine decisions moved (agent kinds included), 48 learnings sections appended, and step 9 rewrote seven files (the plan's five plus `engine/muster/codex.py` and `pi.py`, new since the plan). In `docs/muster/setup.md` the acceptance-gate line starts with `HERMES_AGENT_DIR=…`, and the whole line went inside `(cd engine && …)` — parked: none
- 1b T3 commit e7ef6fb — deviation: none — parked: none
- 1b T4 (checks only, no commit) — deviation: hermes-muster#112 was merged, so A1 came with the sync and its decision moved with task 2. Step 7's rule for later agent-kinds pull requests was used for hermes-muster#123 (pi and omp roles, closed unmerged at the cutover): forge branch `feat/pi-omp-roles` starts at 43614e1 (where `engine/` equals the old `main`), holds a `git subtree pull` of `refs/pull/123/head` (the plan and its Task 1, 7841d29), and its plan sits at `docs/plans/2026-11-29-pi-omp-roles.md` with the path note. hermes-muster#120 (Codex roles, the roadmap's A2) was merged upstream and is in `engine/`, so A2 needs no forge build — parked: none
- 1b T5 commit cbe346c — deviation: steps 1 to 5 done by the agent (install proof ok on the pushed branch, the old repository quiet, sync script removed, pointer pull request https://github.com/jasonrr/hermes-muster/pull/124, the after-merge list in this pull request's body). The plan says nothing about the old repository's 30 open issues, which an archive freezes: they are transferred to jasonrr/forge before the archive — parked: none
- review commit 2d6d4be — deviation: five messages an installed engine prints or shows (`engine/muster/config.py`, `sandbox.py`, `adhoc.py`, two setting descriptions in `engine/plugin.yaml`) name the manual by its GitHub URL instead of `docs/muster/…`, because a Hermes install copies only `engine/`; one more command in `docs/muster/setup.md` runs through `scripts/test-engine.sh`. The relative links in `engine/README.md` are left: they work on GitHub and in a checkout, not in an installed copy — parked: none
- 1b cutover steps, 2026-11-29 — the pointer pull request (hermes-muster#124) was merged, the 30 open issues were transferred (they are jasonrr/forge#85 to #114), and `jasonrr/hermes-muster` was archived, all by the agent on the human's "proceed with the cutover"; the plan marks the merge and the archive as the human's steps — parked: none
- 1b live run, 2026-11-29, MBP-Dev.local, `main` at b37d374 (v0.8.0) — result: release `minor` ran the engine suite (2108 passed) and set `engine/plugin.yaml` and `engine/pyproject.toml` to 0.8.0. The Hermes plugin for profile `bean` was reinstalled from `jasonrr/forge#engine` pinned to b37d374 (it needed `--yes-deps`: a non-interactive reinstall is refused without it), shows 0.8.0 and enabled, and `hermes -p bean muster launch --help` exits 0; no gateway process was running, so none was restarted. Standalone muster is an editable install of `~/Code/forge/engine`. `check-engine-install.sh` on `main`: ok. A scratch-home run opened jasonrr/forge-p1-live#2, and its hooks called the installed muster, which is now forge's engine, so the hook path left open in phase 1's live run is proven. A launch with an empty `MUSTER_HOME` names the manual by URL. Deviations: the throwaway repository of phase 1 was reused (the agent's token cannot delete repositories); Claude's folder-trust dialog stopped the first launch and the agent answered it in the pane, then `muster recover --resend`; Bean's three cron script copies differ from `engine/scripts/` only by `-p bean` and were left; `~/.codex/skills/muster-dispatch/SKILL.md` was relinked to `engine/prompts/dispatch.md` — parked: none
- Phase 2, tasks 1 to 8, squash commit b065c0d (#117), 2026-11-29 — handed off with `muster launch --plan` (card t_e6ccdecf). Deviations: task 3's review could not settle on one sentence of `skills/review-branch/SKILL.md` (which lens an added security or data-integrity lens displaces; the plan's step 7 left it open), so the coordinator ruled (added only when the repo has no lens file; it takes simplicity's place) and skipped the review loop, which left the task's box unticked and the pull request a draft; task 5's coder removed an `unsent` state the plan's step 7 led to and the design does not allow; tasks 6 and 8 each took a coordinator note for one p2 (Skip after a refused push at the last step; no plan link for an ignored plan); the branch review's p1 (the new board reads sat outside `hermes_private.py`) was fixed by the pipeline, and the coordinator added the Hermes file and line references a shut-in role cannot read (8bf6d80). The whole engine suite and the Hermes tests were run by the coordinator outside the wall, because they cannot pass inside it. `muster recommend` refused the draft, so the merge decision went to the human in the driver session. Two edits to the human's muster settings and one access grant were needed first and were in no plan: `jasonrr/forge` in `repos`, a `role_prepare` entry, and write access for the login `candor-code-factory`; `scripts/test-engine.sh` gained the engine's own `.venv` as a fallback (#116). Twelve muster findings are in `docs/plans/muster-findings.md` on `feat/forge-muster-merge` — parked: https://github.com/jasonrr/forge/issues/118 https://github.com/jasonrr/forge/issues/119 https://github.com/jasonrr/forge/issues/120
- Phase 2 live run, 2026-11-29, MBP-Dev.local, `main` at f02f602 (v0.9.0), throwaway repository `jasonrr/forge-p1-live`, a separate `MUSTER_HOME` — result: every step held. `muster plan check` printed `ok: 2 tasks` (exit 0) and `Task 2 has no Verify command` (exit 1). The `--design` run (forge-p1-live#3) showed `"locked_in": true`, `"role": null`, a moving `step` and `tasks.done` rising in `muster status --json`; its checklist lines are `- [x] T1 — …`; the branch review's second paragraph is `Lenses not run: simplicity`; at the end the pull request is ready, the branch holds no `docs/plans` file and the design ends with one `- T<n> commit` bullet per task. The `--plan` run (forge-p1-live#4) returned `"api": 1` first with `plan` and `design`, and its first commit is `plan: 2026-11-29-live2` with exactly those two files. Deviations from the plan's steps: the engine was not reinstalled (the installed muster is already the editable install of this checkout); the first launch stopped at Claude Code's folder-trust dialog, which the coordinator answered before `muster recover --resend`, so the `--design` launch's own JSON was not seen; Herdr Home's `1 of N` was not looked at; step 10 used the real profile `bean`, reinstalled from f02f602, where `hermes muster status --json` gives `"backend": "hermes"`, and `tests/test_kanban_contract.py` ran in the release's suite (2164 passed) — parked: none
- P4 T1 commit 0fd549b — deviation: before building, the plan was reviewed against the code as it stood after phase 2, #122 and phase 3's task 1, and fixed: Codex roles had landed in the engine (`ROLE_KINDS` is claude and codex; pi is the refused kind in tests and the live run), the fixtures were on disk, engine line references had moved, a status's `blocked` list is now read onto its run (the plan wrongly said the state text shows it), only the files backend starts new work (`musterView().starts`), a run row never runs the track's next step, and nine smaller fixes. After review, a follow-up commit (51c4767) guards a null question and matches a launch flag exactly (`--bug ` not `--bug-id`). Review p3s left: an orphan request of an archived run (no view joins it), a Hermes `ok:false` entry makes later Hermes failures show — parked: none
- P4 T2 commit cb700bd — deviation: none. After review, a follow-up commit makes a null root never claim a run. Review p3 left: a run with no `repo` and an older one with it would key apart in the stray-row dedupe (the engine always writes `repo`) — parked: none
- P4 T3 commit 309b216 — deviation: the health indicator draws the git/gh errors and the hand-off lines together (`warns`), while the dock badge still reads only the git/gh ones. After review, a follow-up commit cuts the status read's timeout to 20 s (it holds the refresh). Step 1: `muster status --json` prints one line; `hermes muster` is not a command of the default profile on MBP-Dev.local (the plugin is installed for profile `bean` only), so Home's Hermes read is silent here. Live: a copy of the branch's mod (`forge-p4`, in the P4 Home space) drew the real engine's runs on Home: "handed off · task 3 of 5 · review · …" under In progress, blocked runs under Needs you with their reason, and "not locked in" for old-builder runs. Not checked live: the `hand-off: …` warning (it needs a scratch `MUSTER_HOME` in the app's environment; the real settings file serves a live run). Review p3s left: no negative cache for a machine without the engine (one `sh` per refresh; the no-muster check wants no stored key), two views can read at once, a stale warning can stay beside a machine's `can't reach` — parked: none
- P4 T4 commit d85be70 — deviation: Open tab finds a run's pane by its space and `cwd` when no agent is on it; a stray run row with no `agents` array is guarded. Review fix round (0c2c5b2): a run with no worktree no longer crashes Home's render (p1), the result line still shows when the answered row leaves the lists, and the buttons stay hidden until the next status arrives. Live: Home with this code drew the real engine's 14 runs with no error, and run rows show Open tab instead of the track's next step. `escape` is the keystroke spelling of a plain Escape (gpui-kit.d.ts `keystroke`; the shipped mods compare `e.key === "escape"`). Not checked live: the request block, the note field's blur, `TextView.markdown` clipping in its 180 px box, Merge's confirm and an answer (the real engine had no open request, a scratch engine is not what the app's commands read, and clicks on the person's display are out of bounds). Review p3s left: a typed note equal to the Merge label merges without the confirm (the engine maps a label typed as text to that choice); choice tooltips stay empty on build and design requests (the engine puts their hints at the request's top level, which the status does not carry per option) — parked: none
- P4 T5 commit f03f603 — deviation: none in the code. Review fix round (11b4063): the way is always Work on it together unless the question is drawn for the Start button's agent (a repo's `build-with: handed-off` no longer hands off silently when another agent is picked from the ▾), a launch whose output does not parse is not shown as a failure, a hand-off that leaves a line on screen cannot be started twice, and a change of repo resets the dialog's fields. Step 1: `only for now` names claude and codex, so `ROLE_KINDS` is those two. Live: the branch's Start dialog (opened as the overlay in the P4 Home space) draws "How do you want to hand this over?", the two answers and "What it starts from" with the design and plan fields, and on From an issue the list keeps its room in the 720 px dialog (no issue picked: picking needs a click). Not checked live: a hand-off started from Home, the brief file's removal, the track pane beside the role's pane, and pi refused from the ▾ (each needs clicks on the person's display); a two-line brief through `exec(…, { on })` (no connected machine on MBP-Dev.local). Review p3 left: a failed first read of the dev-loop file on a connected machine loses the preselected answer for that dialog — parked: none
- P4 T6 commit 9b6df02 — deviation: draft mode's footer says "Opens an agent tab with the draft" (it read "Pick an issue" otherwise), and the rail's Answer is a kit `Button`. After review, a follow-up commit makes a draft's fallback branch follow the engine's branch rule (lowercase, other characters as `-`). Live: the branch's Start in draft mode draws the one draft line and the question with "What it starts from: the plan …"; the track pane on the phase 3 run shows "handed off · task 4 of 5 · coder · …" under WAITING ON (its request had been answered, so no REQUESTS section). Not checked live: Dispatch on a draft row, a hand-off from it, and answering in the rail (clicks on the person's display). Review p3s left: a bulleted `- **Branch:**` line in a plan is not read; a request block in the 220 px rail may clip long labels; the rail keeps REQUESTS drawn while its block is open after the request is answered — parked: none
- P4 T7 commit c6f761f — deviation: AGENTS.md also says new work starts only on the files backend. The implementer dropped the sentence that `model.test.js` fails on the retired words, thinking no such test existed; Task 2's "words a person reads" test is that check, so a follow-up commit restored it — parked: none
- P4 review commit 1f624b4 — deviation: a stray run whose PR is in Home's merged list is no row, and a finished run or one with another PR does not claim a track on a reused branch (not in the plan; found on real data) — parked: https://github.com/jasonrr/forge/issues/131
- P4 review commit b982cbe — deviation: the track pane offers no next step, Brainstorm/Plan or Shelve on a run at work (Open tab instead, one `runTab` for Home and the pane); one hand-off at a time (`launching`); review text is drawn whole (the plan's 180 px cap could hide feedback before Merge or Send back) and the rail scrolls; `clearCarried` leaves git-ignored files; a stale note-field focus no longer kills Home's keys; a shelved issue and a draft whose branch exists are refused before the engine makes a card; a draft's Work on it together cannot open two tabs — parked: https://github.com/jasonrr/forge/issues/128 https://github.com/jasonrr/forge/issues/129 https://github.com/jasonrr/forge/issues/130
- P4 review commit 13140dc — deviation: `runLive` (a builder is or may be at work, `waiting`, or blocked) decides that a run owns its worktree; an ended, reviewed or turn run, or a merged track, keeps its next step and Remove worktree — parked: none
- P4 live run, from the branch, 2026-11-30, MBP-Dev.local — done from `feat/home-muster` with a renamed copy of the mod (`forge-p4`) in the P4 Home space, on the real engine's status (14 runs): items 1 (Home as before, minus the warning), 7 (rail, with no open request at that moment) and parts of 2, 3, 6 and 8 as renders only — the question and its words, the 720 px fit, a real pipeline request under Needs you as "handed off · task 4 of 5 · 🟡 Your decision: question" with Answer ▾ and Open tab, draft mode. Remaining for the driver after merge, with a scratch `MUSTER_HOME` and a throwaway repository: every click (hand-offs from Start and a draft row, answers, Merge's confirm, Escape, pi refused from the ▾), the `hand-off: …` warning, items 4, 5, 9 to 11 (no Hermes plugin on the default profile and no connected machine here), item 12 after phase 7, and the by-hand no-muster check (it needs Herdr restarted without `muster` on PATH) — parked: none
- P3 T1 commit 319c17f — deviation: none — parked: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- P3 T2 commit ee33436 — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- P3 T3 commit 8615c3e — deviation: none — parked: p3 notes in the pull request comment "Task 3: notes from the review, not fixed"
- P3 T4 commit 13418a9 — deviation: 1 fix round after a failed check or a review finding — parked: none
- P3 T5 commit 4f618b1 — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 5: notes from the review, not fixed"
- P3 review commit 29c29cc — deviation: one fix round for the branch review's p1 findings — parked: none
- P3, the hand-off — deviation: the plan was reviewed again and rewritten before the hand-off (`docs/plans/2026-11-29-skills-on-engine.md` on the planning branch): its tasks 2 to 6 ran as tasks 1 to 5 of a pipeline (card `t_b24b61ce`, pull request #126); task 1 was done first by the driver (#124), with `Decision: copy` and no harness probed, so the shared files are copies held equal by `hooks/standards.test.sh`. Three stops, each answered with a typed ruling: T4's check named `tests/test_cleanup.py`, which needs a `hermes` to exist (a stand-in `engine/tests/bin/hermes` is now last on PATH for the tests); T5's check ran `hooks/session-start.test.sh`, whose bare `mktemp -d` ignores `TMPDIR` on macOS (the three script tests now make their folder under `TMPDIR`); T5's review still had three p2 edges after three rounds, accepted and parked. The branch conflicted with phase 4 in this section only. Whole suite outside the lock before merge: 2210 passed — parked: https://github.com/jasonrr/forge/issues/132
- P3 live run brainstorm — https://github.com/jasonrr/forge-p1-live/pull/6 — asked in the design's words: yes — drafts removed: yes — deviation: none in the skill. The launch used `--design`, no plan approval was asked, the first commit was `plan: …` with the design and plan, the pull request came out ready with the plan removed. `muster cleanup` removed no worktree ("kept, quiet clock starts now")
- P3 live run plan — https://github.com/jasonrr/forge-p1-live/pull/7 — asked in the design's words: yes — drafts removed: yes — deviation: the plan skill did not ask the question until told it had skipped it: brainstorm had recorded "together" in the same conversation, and the skill reads that as already said
- P3 live run debug — a `root-cause.md` in the run's scratch folder (card `t_cb8f097b`) — asked in the design's words: n/a — drafts removed: n/a — deviation: the launch was `--brief … --role debugger`, no pull request opened and no file changed. The card is done, but its status text does not name the root-cause path; it shows only in the role's pane
- P3 live run start — https://github.com/jasonrr/forge-p1-live/pull/8 — asked in the design's words: yes — drafts removed: n/a — deviation: none. With no test command in the README no hand-off was offered
- P3 live run, the rest (2026-11-30, v0.11.0, an agent played the human in a Claude Code session started with `--plugin-dir`) — setup's `build-with: handed-off` made the next brainstorm, plan and start list "Hand it off (default)" first. Found and fixed in the same pull request as this bullet: every hand-off's draft-removal line `rm -f -- "$ROOT/$p"` drew Claude Code's "dangerous rm on a possibly-empty variable" prompt, which stops an unattended session; it is now `"${ROOT:?}/${p:?}"`. Not run: step 7 (Hermes, a scratch `HERMES_HOME` needs provider credentials and an install from a pushed ref) and step 8 (the old `muster-dispatch`, `muster-escalation` and `muster-review-standard` skill folders under `~/.claude/skills` and `~/.codex/skills` are still there; they go with the Hermes reinstall at the end of the program). Setup's 3b words each answer differently from the hand-off section, and asks "Write it exactly as shown above?" without showing the file — parked: https://github.com/jasonrr/forge/issues/132
- P5 T1 commit 8e74a48 — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- P5 T2 commit 6f51b4e — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- P5 T3 commit 8c9198b — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 3: notes from the review, not fixed"
- P5 T4 commit b91c344 — deviation: none — parked: p3 notes in the pull request comment "Task 4: notes from the review, not fixed"
- P5 review commit 5e2aa60 — deviation: one fix round for the branch review's p1 findings — parked: none
- P5, the hand-off and the driver's part — deviation: the plan was reviewed again and rewritten before the hand-off (`docs/plans/2026-11-29-surfaces.md` on the planning branch; card `t_cd29d500`, pull request #135). `muster wait` is not built (the design cut it; the first draft's task 3 is dropped). One stop: task 2's review still had two p2 gaps in the bot skill after three rounds; the driver added the two sentences before merge (a bot knows it is one by its `show_html` tool; anything new in status is told to the operator, because the files backend sends no ping). Not done, because they need a person in a chat with a bot on mbp-dev: open question 2 (a scheduled turn running a shell command), open question 3 (who else can write to a bot) and Bean listing the pack; `docs/surfaces.md` says so and no "Confirmed in phase 5" line was written. The Hermes acceptance run: 57 passed, gate verdict CONFIG MISMATCH on `notify_platform` and `notify_topics` of production's settings, recorded in `docs/surfaces.md`. Whole suite outside the lock: 2224 passed. The live run's steps that need OpenMausBot, a bot and Hermes are not run — parked: none
- P7 T1 commit 8133ec1 — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- P7 T2 commit 60265e6 — deviation: 2 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- P7 T3 commit 2ceab95 — deviation: 2 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 3: notes from the review, not fixed"
- P7 T4 commit d3da1f9 — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P7 T5 commit 3a1a208 — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 5: notes from the review, not fixed"
- P7 T6 commit ded493d — deviation: none — parked: p3 notes in the pull request comment "Task 6: notes from the review, not fixed"
- P7 T7 commit a95e50b — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P7, the hand-off and the driver's part — deviation: the plan was reviewed again and rewritten before the hand-off (`docs/plans/2026-11-29-handoff-issues-bugs.md` on the planning branch; card `t_f5bb20af`, pull request #134). Codex roles had already landed, so the kinds with roles are `roles.ROLE_KINDS = ("claude", "codex")`. Four stops, each a p2 edge left after three fix rounds or needing a file outside the task, each ruled accepted and parked: a relabelled bug after an archived earlier run; a released hold whose hand-off fails twice; two edges of Home's "design needed" row. Phase 5 merged first, so the driver added the `--bug` row, `--issue` and the design-needed sentence to `docs/surfaces.md`. Home's row was not clicked in the live app — parked: https://github.com/jasonrr/forge/issues/137
- P9 T1 commit 9c7cbc4 — deviation: none — parked: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- P9 T2 commit bf76acc — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- P9 T3 commit 9319338 — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P9 T4 commit 1b00367 — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P9 T5 commit 42dce47 — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P9 T6 commit bb26b4a — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 6: notes from the review, not fixed"
- P9 T7 commit 8df22f5 — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P9 T8 commit c06dd32 — deviation: 3 fix rounds after a failed check or a review finding — parked: none
- P9 T9 commit c2b2c72 — deviation: 1 fix round after a failed check or a review finding — parked: none
- P9 T10 commit c12ecb9 — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 10: notes from the review, not fixed"
- P9 T11 commit 9dc2d45 — deviation: 3 fix rounds after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 11: notes from the review, not fixed"
- P9 T12 commit cf24341 — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 12: notes from the review, not fixed"
- P9 review commit c216be1 — deviation: one fix round for the branch review's p1 findings — parked: none
- phase 7 live run (2026-11-30): v0.13.0, `jasonrr/forge-p1-live`, a separate `MUSTER_HOME`, host herdr-core, an agent played the human. Steps 1, 2, 3, 5 and 7 passed; step 4 passed without Home's click; steps 6 and 8 were not run.
- phase 7 live run, step 1 (a bug, left): card `t_914b4c04`; `locked_in` true, step `debug` then `root-cause` with one Root cause request; "Leave it" ends the card done with no pull request and no review listed.
- phase 7 live run, step 2 (a bug, fixed with a note): card `t_2511947e`, forge-p1-live#9; the first commit is `plan: …` and its design holds the root cause, the script and the note; the pull request came out ready and the fix makes the script pass.
- phase 7 live run, step 3 (a labelled bug): issue #10, card `t_1273c2a7`, branch `muster/10`, forge-p1-live#11; the brief has `## The issue, as data` with every issue line quoted; the pull request ends `Closes #10` and the merge closed the issue. The first `muster tick` right after labelling did nothing; the next one, 15 seconds later, handed it off (GitHub's label event lags).
- phase 7 live run, step 4 (a labelled feature): `status` listed `design-needed`; the hand-off was made from a shell with `--design … --issue N` as the coordinator skill says, because Home's "Write the design" was not clicked; forge-p1-live#17 and #19 end `Closes #14` and `Closes #18`. A first try on #12 stopped at the planner three times because the repo's own test was already red on main; a typed note did not change the design the planner reads.
- phase 7 live run, step 5: removing the label from an issue with a design-needed card closed and archived the card on the next tick.
- phase 7 live run, step 7: with `agent_kind = "omp"` a labelled issue started the old builder (forge-p1-live#16); the setting was put back.
- phase 7 live run, not run: step 6 (Hermes and a person at a chat) and step 8 (a second GitHub account). Seen and not fixed: launches showed `"model": "opus"` for the debugger and planner although the settings say `agent_model = "sonnet"` (the roles' tiers decide); both Root cause requests ended "(Cut here: the debugger wrote more, which no one was shown.)" — parked: https://github.com/jasonrr/forge/issues/137
- P9, the hand-off and the driver's part — deviation: the plan was reviewed again and rewritten before the hand-off (`docs/plans/2026-11-29-merge-release-live.md` on the planning branch: 12 tasks; card `t_0c1738b2`, pull request #138). Phase 6 is not built, so every step that depended on it is dropped. The plan's code was changed where its two reviewers found failure sequences in the release state machine (old merged runs enrolled on the first pass, a saved decision acted on twice, a failed deploy nothing resumed, a standing request releasing more than shown, a takeover over a revert in flight, an unhandled error in the merge rule). Five stops at the round limit, each with only p2 or p3 edges left, were ruled accepted and parked; one stop allowed `engine/README.md` into task 12, because its Safety section said nothing merges without a tap. A reviewer's session lost its API connection and sat idle for twenty minutes until the driver nudged its pane. Done by the driver outside the lock: the five golden cards and `test_release_cards`; `tests/test_decisions.py` and `tests/test_cards.py`; the whole suite (2594 passed before the review fixes); `herdr-app check`; the no-muster check — parked: https://github.com/jasonrr/forge/issues/139
- P9 step 0 (2026-11-30, jasonrr/forge-p9-live): `gh api -X PATCH …/git/refs/heads/production -f sha=<main commit> -F force=false` moved the branch and its `deploy` run started on the push within seconds (run 46368570777, success); with a commit only on `production`, the same call for a newer `main` commit was refused with HTTP 422 "Update is not a fast forward". — parked: none
- P9 review commit (after an independent review of the release logic by the driver) — deviation: four findings fixed before merge. A deploy run that was cancelled is not a failed deploy: it goes on to the live check, and never starts a roll back by itself. `recommend` matches an answered or executing request only when it carries a rule, so a repo with no rule gets a fresh card for a second recommendation as before. A by-itself roll back of a failed deploy is not overtaken by a new release. With a separate deploy branch, the revert pull request is not merged when the revert could not be released — parked: none
- phase 9 live run (2026-11-30): on `jasonrr/forge-p9-live` from a separate `MUSTER_HOME` (files backend, `herdr-core`, v0.14.0, step 9 on v0.14.1). Steps 1 to 13 passed; 14 and 15 were not run. One defect found and fixed: a turn that ends within seconds of its brief was not seen for ten minutes (below) — parked: none
- phase 9 live run, step 1 (nothing set): PASS — PR #1 merged on the tap, card and outcome as before, `"release": null` — parked: none
- phase 9 live run, step 2 (merge by itself): PASS — PR #2, no tap, outcome `✅ Merged by itself` — parked: none
- phase 9 live run, step 3 (outside the paths): PASS — PR #5 changed `tools/x.sh`; the card said it needs the tap because `tools/x.sh is outside the paths this repo lists`; merged only on the tap. A first try (PR #3) asked for a different reason, a branch review that had found something, and was left open — parked: none
- phase 9 live run, step 4 (a change after the review): PASS — PR #4 sent back with one sentence; the next merge recommendation asked for the tap with `the pull request changed after the branch review`. The run's status line still read `revisions pending` an hour after the revision was pushed — parked: none
- phase 9 live run, steps 5 and 6 (hold, then release now): PASS — PR #8 held, the standing request `Release what is waiting (1 change)` appeared; PR #9's request named PR #8 as also released; Release now took both live and the standing request ended `Released with PR #9` — parked: none
- phase 9 live run, step 7 (the standing request): PASS — PRs #6 and #7 held and released together from `Release what is waiting (2 changes)`; a hand-made PR #10 was listed by the next run's request (`02d1cd9 Hand-made change (#10)`) — parked: none
- phase 9 live run, step 8 (a failed deploy, rolled back): PASS, run by the driver — a hand-made commit added `BREAK_DEPLOY`, PR #13's release carried it, the deploy failed, `⚠️ Not live` after one minute, the run on `fix/not-live-d0d666d` found the cause and named the hand-made commit, its brief held `## The failed release, as data` with each log line behind `> `. Roll back opened and merged PR #15 `Revert the release of d0d666d (2 changes)`, `production` matched `main`, the run read `rolled-back`, `BREAK_DEPLOY` gone. Five and a half minutes in all. The first try, a handed-off task to add `BREAK_DEPLOY`, did not test this: the coder stopped to ask whether blocking deploys was intended, and the branch review then had the file removed, so PR #11 merged empty — parked: none
- phase 9 live run, step 9 (a failed check, fixed): PASS, run after v0.14.1 — a hand-made commit wrote `BROKEN` into `app.txt`, PR #21 deployed from `main`, the live check failed for five minutes of tries, `⚠️ Not live`. Fix it took the run on as the bug flow: a plan, a design (`docs/decisions/2026-11-30-not-live-59308c7.md`), four task rounds and a branch review in thirteen minutes, pull request #24. It asked for the tap (files outside the listed paths); after the merge both PR #24 and PR #21 read `✅ Live` — parked: none
- phase 9 live run, step 10 (leave it): PASS — a hand-made commit wrote `BROKEN` into `app.txt`, PR #19's release deployed, the live check failed for six minutes of tries, `⚠️ Not live · the live check failed`, the root cause named the commit; Leave it left the run `not-live` with no request and no new run — parked: none
- phase 9 live run, step 11 (the base branch deploys): PASS — workflow on `main`, `deploy_branch` `main`: PR #20 merged by itself, no release request, `main deploys · following the deploy`, live in one minute. The hint on the Merge card was not read — parked: none
- phase 9 live run, step 12 (by itself, all the way): PASS — PR #16 went from the recommendation to `✅ Live` in 52 seconds with no tap. PR #17, released with a hand-made `BREAK_DEPLOY`, was rolled back with no tap (PR #18, `Revert the release of ffa467f (2 changes)`), and the request that followed offered Fix it and Leave it only — parked: none
- phase 9 live run, step 13 (a release that cannot be a fast-forward): PASS — after a commit pushed to `production` by hand, Release now on PR #14 moved nothing and the standing request read `The last release was refused: production has commits main does not. production is unchanged.` — parked: none
- phase 9 live run, steps 14 and 15 (Home; Hermes and chat): not run — they need the human at Home and at Slack — parked: none
- phase 9 live run, defect: a role whose turn ends within a few seconds of its brief is not seen for ten minutes. The end-of-turn hook writes `activity/stop` only when the run's `activity` folder exists (`progress.touch`), and `launched` makes that folder after the brief is sent; the marker is skipped and `turn_ended` falls back to `IDLE_AFTER`. Every one-line task of this run hit it, and the status line read `waiting for the builder to start` meanwhile. Worked around in the run by writing the marker by hand. Fixed in v0.14.1 (pull request #142): the folder is made before the brief is sent; step 9 ran after it with no stall — parked: none

