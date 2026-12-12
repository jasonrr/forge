# Surfaces

A surface is anything a human uses to start, watch and decide. All surfaces use the engine through the commands below. A surface never reads the data folder's files.

## Surface API v3

| Need | Command |
|---|---|
| Start a run from a design | `muster launch --cwd DIR --branch NAME --title TEXT --design FILE` |
| Start a run from a plan | `muster launch --cwd DIR --branch NAME --title TEXT --plan FILE` |
| Start a run from a small job | `muster launch --cwd DIR --branch NAME --title TEXT --brief FILE --role coder --verify CMD` (the test command must pass before anything is published) |
| Find a root cause only | `muster launch --cwd DIR --branch NAME --title TEXT --brief FILE --role debugger` |
| Start a run from a bug | `muster launch --cwd DIR --branch NAME --title TEXT --bug FILE` (a debugger finds the root cause, the human gets a request to fix it or leave it, with a note, and "fix it" continues the run as a design run) |
| Options | `muster launch --agent KIND --base BRANCH` on any of these. `muster launch --issue N` ties the run to that issue's card, so the pull request closes it. `muster launch --mode ask|auto|yolo` with `--plan`, `--design` or `--bug`: a surface passes the mode the human picked, else the dev-loop file's `mode:` line. `muster launch --model NAME` only with `--brief`: `--plan` and `--design` take no `--model`, `--role` or `--verify` (the plan names them). Each run start prints the run as JSON. The worktree is `worktree` in it when present, otherwise `launch.path`, as Home and `status` read it. For a plan started from a draft, the JSON's `plan` and `design` are the paths it carried to the branch. The caller deletes each of those from the main checkout only when git neither tracks nor ignores it (`git ls-files --error-unmatch PATH` and `git check-ignore -q PATH` both fail), and deletes nothing else. An ignored file is not on the branch, so it stays. |
| Watch | `muster status --json` |
| List | `muster decisions list --json`, `muster decisions show ID` |
| Answer | `muster decisions answer ID --choice LABEL`, `muster decisions answer ID --text WORDS`. Files backend only. Refused inside a muster pane. `muster decisions answer ID --allow` and `muster decisions answer ID --deny --message WHY` answer the permission prompts of an old run with no role only (its record can still be on disk); a surface offers them only on a run labelled "not locked in". |
| Review | `muster recommend RUN-CARD --pr URL --head SHA --choice merge --review FILE --activation FILE --feedback FILE --summary FILE` (choices `merge`, `send-back`, `nothing`; the feedback file is needed for send-back only, the summary is optional). |
| Check a plan | `muster plan check FILE` (exit 0 valid, 1 refused, 2 could not check) |
| Housekeeping | `muster tick --dry-run`, `muster flush --once`, `muster cleanup --dry-run`, `muster recover CARD --resend`, `muster recover CARD --adopt` |

`status --json` is read-only, except that it reads a reviewed pull request's checks from GitHub, and saves that reading in the run's folder, when the sweep has left none or one older than 3 minutes (at most 3 reads of 8 seconds each). It also reads, in the same budget, the pull request of each Full access run (`gh pr list --head <branch>`, saved as `runs/<card>/pr.json`); the sweep makes that read each minute and also asks the multiplexer whether a quiet agent is gone, which status never does:

```json
{"api": 3, "backend": "files",
 "runs": [{"card": "t_ad4cb79d", "repo": "jasonrr/forge", "clone": "/Users/j/Code/forge",
           "branch": "feat/status-json", "base": "main", "worktree": "/Users/j/.herdr/worktrees/forge/feat-status-json",
           "multiplexer": "herdr-core", "agent": "claude", "locked_in": true, "role": null,
           "state": "waiting", "text": "Your decision: question · since 14:02",
           "step": "review", "tasks": {"done": 2, "total": 5},
           "pr": "https://github.com/jasonrr/forge/pull/212", "title": "Status JSON", "updated_at": 1764424920}],
 "requests": [], "reviews": [], "blocked": []}
```

- `state` is the part before the first colon of the key `progress.state` already computes (`working`, `quiet`,
  `waiting`, `reviewing`, `review`, `reviewed`, `revision`, `turn`, `ended`, `launched`, `received`, `finished`,
  `archived`, `held` (merged, held for a later release), `deploying` (released, the deploy and the live check are
  followed), `live` (the live check passed), `not-live` (the deploy or the live check failed) and `rolled-back` (the
  revert of its release is live)). `text` is its text unchanged, emoji included.
- `locked_in` is true for a pipeline run and for a single role run (`role` then names the role). It is false
  only for an old record with no `role` (the old builder, which is deleted), which a surface labels "not locked in".
- `requests`, `reviews` and `blocked` are what `muster decisions list --json` prints today. A request belongs to
  the run whose `card` equals the request's `run_card`. On the Hermes backend `reviews` and `blocked` are read
  from the board's database read-only (`engine/muster/status.py`, `cards()`, through
  `hermes_private.task_rows`): `hermes kanban list` carries no idempotency key and writes to the board.

A labelled feature issue opens a "design needed" card. On the files backend it is listed under `reviews`. On the Hermes backend it wakes the coordinator. The coordinator writes the design with the human and starts a run for it with `--design` and `--issue`. A labelled issue that no Sandboxed run can take (the configured agent kind cannot be shut in on the multiplexer) starts nothing and gets a "start needed" row: kind `start-needed` under `reviews`, fields `run_card`, `card`, `repo`, `issue`, `title` and `reason`. Home and web Home show it with the button "Start it with Full access". The row goes when the label is removed, the issue closes, or a Sandboxed run takes the issue; Home hides it while a pull request that closes the issue is open.

No push channel is added, and no folder watch. A surface polls `status`. Cut test for a daemon, a watch or
muster wait: nothing breaks at a one-minute poll, and OpenMausBot has its own schedules (point 6).

Field detail: [`docs/muster/reference.md`](muster/reference.md#decisions-standalone). This page does not restate it differently.

**Version.** Every `--json` output carries `"api": 3`. A surface that sees another number shows "update forge" and reads nothing. Version 2 renamed the run field `host` to `multiplexer`. Version 3 renamed the field that names the run card, of a request and of a review, to `run_card`.

**Backends.** `muster` is always the files backend and `hermes muster` is always the Hermes backend, and one machine can have both. A surface reads both `muster status --json` and `hermes muster status --json`, shows the union, and uses each run's own prefix for every later command on that run. A backend that is not set up shows nothing and no warning: the files backend is set up when `muster` is a command and `config.toml` exists in `$MUSTER_HOME` (default `~/.muster`), the Hermes backend when `hermes` is a command and `plugins/muster` exists in `$HERMES_HOME` (default `~/.hermes`). A set-up backend fails when its status command fails or prints no JSON. The surface then keeps that backend's last runs and shows the error. A Hermes backend that has never answered stays silent, since its plugin may be switched off. On the Hermes backend a surface cannot answer and says "answer in your chat channel".

**Joins.** A request belongs to the run whose `card` equals the request's `run_card`, and a run joins a forge track by `(repo, branch)`.

**Release.** A run's `release` is `null`, or `branch`, `sha`, `state`, `deploy` (the deploy run's address) and `live_at`. A request's `release` is `null`, or `ask` (`merge`, `release`, `waiting` or `not-live`), `repo`, `branch`, `sha` and `changes`. These keys were added in phase 9 without a new number, as keys that are only added keep it (it is `3` now, since a rename): a surface that does not know them shows the run by its `text` and the request by its `questions` and `choices`.

**Kinds.** `--role`, `--plan`, `--design` and `--bug` run on `claude`, `codex`, `pi` and `omp` (`ROLE_KINDS` in `engine/muster/roles.py`). A pi or omp one runs only on the multiplexer herdr-core; on the herdr TUI and Orca the launch is refused before any card with a one-line reason, which a surface shows as it is. A surface passes `--agent` only for a kind it knows.

**What a run starts from.** Something written, which is one of the rows above. A skill with nothing written yet writes the design with the human first. Home's Start work window needs nothing written: it sends the issue or the brief to `/forge:start` with `--sandboxed`, and the skill reads it and picks the start.

**Not locked in.** A brief given with no role is refused: the older kind of run that is not shut in is deleted. Its old record can still be on disk. A surface that meets one in status (`"locked_in": false`) labels it "not locked in".

## Words a person reads

The skills and Home's Start work window ask one question, "Where does it work?", with two answers. Home's window gives each answer a shorter sentence of its own, and then asks "How much may it decide without you?".

**Full access.**
It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.

**Sandboxed.**
It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on
when you leave, and messages you when it has a question and when the work is ready to look at. Each step is
tested and checked by a second agent before the next one starts.

A surface that cannot start a sandboxed run does not draw that answer, and a surface that can only start a sandboxed run does not ask. Labels, options, cards and chat text say "Full access", "Sandboxed", "sandboxed run", "shut in", "locked in", "by itself", "Release now", "Don't release" and "live", and never name the engine. Command lines, code and this page may name it.

## The three shapes

A plugin is the adapter one surface needs.

### Skill pack

For a surface that is itself an agent. It is forge's skills, with `coordinate`, calling the CLI. It lives in `skills/`, with the engine's copy of `coordinate` in `engine/skills/coordinate/`. Members: Claude Code, Codex, pi and omp sessions; OpenMausBot bots; the Hermes agent (`coordinate`, `review` and `design` only).

### Panel

For a GUI. It reads `status --json` and calls the CLI. It polls on its own refresh and reads nothing but the CLI. It lives in `herdr/mods/forge/`. Members: Herdr Home.

### Channel

For chat with buttons. It is a Python module meeting the channel contract, run by a channel host. It lives in `engine/muster/channels/`. Members: Slack and Telegram, hosted by the Hermes gateway.

The contract is the docstring of `engine/muster/channels/__init__.py`, and its host interface is the section "The host" there. The engine also reaches Hermes outside that interface for the backend, the notifier, profiles and redaction, as that section's last paragraph lists.

## Checklist for a new surface

A new surface's tests cover every row, or its page in this file says why a row does not apply.

| Step | Command | A surface's test proves |
|---|---|---|
| Start | `muster launch` with one start row above | The argv it builds for each thing a run starts from, that it never sends a brief without `--role`, that it reads the worktree from `worktree` in the JSON (or `launch.path` when `worktree` is absent) instead of making one, that it deletes a `plan` or `design` path the JSON names only when git neither tracks nor ignores it, and that what a person reads uses the words above |
| Watch | `muster status --json` | It reads both prefixes, refuses `"api": 4`, shows nothing and no warning for a backend that is not set up, and when a set-up backend fails keeps its last runs and shows the error |
| List | `muster decisions list --json` | It shows each request's `questions` and `choices` unchanged |
| Answer | `muster decisions answer` | It sends the label exactly as listed, it obeys its row in "Who may answer", and for a Hermes-backend request it says "answer in your chat channel" |
| Review | `muster recommend` | Only a coordinator surface calls it, never for its own answer |
| Merge | `muster decisions answer ID --choice LABEL` on a `build` request, with the request's own Merge label. There is no merge command. | It never calls `gh pr merge` itself |
| Release | `muster decisions answer ID --choice LABEL` on a request whose `release` is set, with the request's own label. There is no release, deploy or roll back command. | It never moves a branch, starts a deploy or reverts, and it asks before Release now and Roll back |
| Clean up | `muster cleanup` runs from cron | It removes no worktree itself |

## Who may answer

| Surface | Control | Threat it stops |
|---|---|---|
| Slack, Telegram | Tap checked against `notify_user_id` (exists) | Another member of the chat merging |
| Hermes agent, any session | Skill rule: never answer unless the human asked in this conversation (exists) | The coordinator approving its own review |
| OpenMausBot bot | Skill rule: answer only when the line that asks carries the label `their own request` from the operator, in a one-to-one chat. Never in a room or channel, never in a scheduled, check-back, webhook, app-event or Bot API turn, never on another bot's word. In those turns the bot reports the request and stops. The pack is not installed for a bot that anyone but the operator can write to. On the Hermes backend a bot cannot answer at all. | A teammate, another bot or a webhook merging |
| A muster pane | `MUSTER_PANE` refusal (exists) | An agent answering its own request |
| Herdr Home | None added: a click is the operator at their own machine | n/a |
| The run's orchestrator | Only in a run started with `--mode auto` or `yolo`, only the questions its mode's table names (`engine/muster/orchestrator.py`), checked by muster before the answer stands; never Roll back, Release or Not live | A model's answer standing in for yours beyond what you chose |

Shared OpenMausBot servers: not checked on mbp-dev yet (2026-11-30). The rule holds either way: when anyone but the operator can write to a bot, do not install the pack for that bot; use Home, Slack or the CLI to answer. Without --into the pack reaches every bot on the machine that reads ~/.claude/skills, so on such a server install it with --into for each operator-only bot.

## Members

### Herdr Home

The panel in `herdr/mods/forge/`. It reads each backend's `status --json`, refuses another API number, and runs `muster` or `hermes muster` by each run's backend. It starts new work only on the files backend, so a machine where only Hermes answers shows its runs read-only.

### Skill pack in a session

A Claude Code, Codex, pi or omp session running forge's skills from `skills/`. It can work on a task in the person's session (Full access), or start a run for it (Sandboxed) with `coordinate` when the engine is installed.

### Hermes

A host, not a shape: it supplies the kanban backend, cron, the channel host and an agent. That agent coordinates with `coordinate`, `review` and `design`, and does not build. Setup is in [`docs/muster/setup.md`](muster/setup.md) and the chat channels are in [`docs/muster/channels.md`](muster/channels.md).
Hermes acceptance: CONFIG MISMATCH (2026-11-30, on the branch before merge). The 57 acceptance tests passed with no skip. The gate then found that production's Hermes settings differ from the tested ones in two keys of the muster plugin's settings, notify_platform and notify_topics. Only PASS allows an install: settle those two settings before the Hermes plugin is reinstalled.


### OpenMausBot

muster wait: not built (wake: schedule) The design cuts it (point 5: nothing breaks at a one-minute poll, and OpenMausBot has its own schedules), and a new blocking command needs the human's yes. A bot polls status on a schedule, the design's answer to open question 2; the driver confirms it on mbp-dev.

Not confirmed on a live bot (2026-11-30): the wake above is the answer read from OpenMausBot's source. Nobody has yet watched a scheduled turn on mbp-dev run a shell command, and Bean has not been asked to list the pack.

A bot gets the skill pack: `forge-muster` (its rules for starting runs, watching and answering), `forge-coordinate` (`engine/skills/coordinate`) and `forge-show`. Bots are callers, not role hosts: a bot starts runs and never builds, so it gets none of forge's loop skills. Every link name starts with `forge-`, so a person's own `coordinate` skill is never replaced.

Run one of these from the main checkout:

- `scripts/install-openmausbot-skill.sh --pack` links into `~/.claude/skills`.
- `scripts/install-openmausbot-skill.sh --pack --into <folder>/.claude/skills` links into one bot's working folder.

A Claude bot reads `~/.claude/skills` only with "Also use my Claude Code skills" (`claudeUserSkills`) on. A Codex bot needs `--into <folder>/.agents/skills`.

Without `--into`, the pack reaches every bot on this machine that reads `~/.claude/skills`, and every Claude Code session there, which gets `forge-show` and `forge-muster` (its description and first line tell a session that is not a bot to ignore it) and `forge-coordinate` (beside `forge:coordinate` where Claude Code has the forge plugin). `--into` is the way to install it for one bot. The pack is not installed for a bot that anyone but the operator can write to: on a machine with such a bot, use `--into <that bot's folder>/.claude/skills` for the operator-only bots only (`.agents/skills` for a Codex bot).
