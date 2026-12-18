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
| Options | `muster launch --agent KIND --base BRANCH` on any of these. `muster launch --issue N` ties the run to that issue's record, so the pull request closes it. `muster launch --mode ask|auto|yolo` with `--plan`, `--design` or `--bug`: a surface passes the mode the human picked, else the dev-loop file's `mode:` line. `muster launch --model NAME` only with `--brief`: `--plan` and `--design` take no `--model`, `--role` or `--verify` (the plan names them). Each run start prints the run as JSON. The worktree is `worktree` in it when present, otherwise `launch.path`, as Home and `status` read it. For a plan started from a draft, the JSON's `plan` and `design` are the paths it carried to the branch. The caller deletes each of those from the main checkout only when git neither tracks nor ignores it (`git ls-files --error-unmatch PATH` and `git check-ignore -q PATH` both fail), and deletes nothing else. An ignored file is not on the branch, so it stays. |
| Watch | `muster status --json` |
| List | `muster decisions list --json`, `muster decisions show ID` |
| Answer | `muster decisions answer ID --choice LABEL`, `muster decisions answer ID --text WORDS`. Refused inside a muster pane. An agent in a relay (`MUSTER_RELAY` set) is refused a permission request (`--allow` or `--deny`), exit 1; it can answer every other kind. `muster decisions answer ID --allow` and `muster decisions answer ID --deny --message WHY` answer the permission prompts of an old run with no role only (its record can still be on disk); a surface offers them only on a run labelled "not locked in". |
| Reply | `muster reply CARD --text WORDS`. When the run exposes a nonblocking question in `ask`, draw every question and its choices, and pass `--expect-ask ID` with either a choice or typed reply. Collect all answers before sending a multi-question form. When Reply displays no question, pass `--expect-ask=`. Terminal Chat Send uses `--session ID` for its own session. |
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
  `waiting`, `reviewing`, `review`, `reviewed`, `revision`, `turn`, `ended`, `launched`, `received`, `finished` (a ready pull request),
  `merged` (the pull request merged, including releases with no live check),
  `archived`, `held` (merged, held for a later release), `deploying` (released, the deploy and the live check are
  followed), `live` (the live check passed), `not-live` (the deploy or the live check failed) and `rolled-back` (the
  revert of its release is live)). `text` is its text unchanged, emoji included.
- `locked_in` is true for a pipeline run and for a single role run (`role` then names the role). It is false
  only for an old record with no `role` (the old builder, which is deleted), which a surface labels "not locked in".
- `requests`, `reviews` and `blocked` are what `muster decisions list --json` prints today. A request belongs to
  the run whose `card` equals the request's `run_card`. `reviews` and `blocked` are read from the run records, the requests and the intake records (`engine/muster/inbox.py`).

A labelled feature issue opens a "design needed" record. It is listed under `reviews`. The coordinator writes the design with the human and starts a run for it with `--design` and `--issue`. A labelled issue that no Sandboxed run can take (the configured agent kind cannot be shut in on the multiplexer) starts nothing and gets a "start needed" row: kind `start-needed` under `reviews`, fields `run_card`, `card`, `repo`, `issue`, `title` and `reason`. Home and web Home show it with the button "Start it with Full access". The row goes when the label is removed, the issue closes, or a Sandboxed run takes the issue; Home hides it while a pull request that closes the issue is open.

A surface reads the engine through `status`. Web Home follows multiplexer events and watches track documents and HEAD to refresh its pages; it also polls the engine as described below. OpenMausBot uses its own schedules.

Field detail: [`docs/muster/reference.md`](muster/reference.md#decisions). This page does not restate it differently.

**Version.** Every `--json` output carries `"api": 3`. A surface that sees another number shows "update forge" and reads nothing. Version 2 renamed the run field `host` to `multiplexer`. Version 3 renamed the field that names the run, of a request and of a review, to `run_card`.

**Chat.** A Full access run has the key `chat`: `null`, or `{"id": <the agent's session id>, "agent": <its kind>, "lines": bool, "interrupt": bool, "state": "working"|"blocked"|"idle"}` when its agent is in a terminal; a Sandboxed run has `null`. It also has `"reply": bool`. A chat is of one session (`chat.session_of` in `engine/muster/chat.py`): in the pane whose session was seen first, the oldest session whose process still runs, else the one seen last; a session that ended has none. So a second agent in another pane, and a child of an agent that reports its pid (Claude, pi, omp), do not change `id`. `state` and `reply` are of that session only, and a surface never works them out from `run_state` or the run's own `reply`: `blocked` means a dialog is open in that session's terminal, an ask the agent does not wait on is `idle`, and `reply` says that session takes a message now. `lines` and `interrupt` say that the multiplexer is proven to take a message of many lines and a Stop for that agent. A new key needs no new API number; a surface that does not know it ignores it.

**Loop phase.** Home cards and the Track rail show phase beside activity. A Sandboxed run's step or role supplies its phase. A Full access run's optional `phase` is the explicit Forge skill of its owning session (`brainstorm`, `plan`, `build`, `review-branch` or `debug`). It stays visible while that session is idle or waiting. The existing routing hooks recognize explicit Claude and Codex invocations and native user skill expansion in pi and omp. Automatic skill reads and mentions leave phase unknown. A terminal with multiple live sessions and no process identity leaves phase unknown.

**One engine.** `muster` is the engine. A surface reads `muster status --json` and runs `muster` for every later command. It shows nothing and no warning when `muster` is not set up: it is not a command, or `config.toml` is missing in `$MUSTER_HOME` (default `~/.muster`). When it is set up and its status command fails or prints no JSON, the surface keeps its last runs and shows the error.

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
It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask. Each step is
tested and checked by a second agent before the next one starts.

A surface that cannot start a sandboxed run does not draw that answer, and a surface that can only start a sandboxed run does not ask. Labels, options, cards and chat text say "Full access", "Sandboxed", "sandboxed run", "shut in", "locked in", "by itself", "Release now", "Don't release" and "live", and never name the engine. Command lines, code and this page may name it.

## The two shapes

A plugin is the adapter one surface needs.

### Skill pack

For a surface that is itself an agent. It is forge's skills, with `coordinate`, calling the CLI. It lives in `skills/`, with the engine's copy of `coordinate` in `engine/skills/coordinate/`. Members: Claude Code, Codex, pi and omp sessions; OpenMausBot bots.

### Panel

For a GUI. It reads `status --json` and calls the CLI. It polls on its own refresh and reads nothing but the CLI. It lives in `home/`. Member: Web Home.

## Checklist for a new surface

A new surface's tests cover every row, or its page in this file says why a row does not apply.

| Step | Command | A surface's test proves |
|---|---|---|
| Start | `muster launch` with one start row above | The argv it builds for each thing a run starts from, that it never sends a brief without `--role`, that it reads the worktree from `worktree` in the JSON (or `launch.path` when `worktree` is absent) instead of making one, that it deletes a `plan` or `design` path the JSON names only when git neither tracks nor ignores it, and that what a person reads uses the words above |
| Watch | `muster status --json` | It refuses `"api": 4`, shows nothing and no warning when muster is not set up, and when it is set up and fails keeps its last runs and shows the error |
| List | `muster decisions list --json` | It shows each request's `questions` and `choices` unchanged |
| Answer | `muster decisions answer` | It sends the label exactly as listed, and it obeys its row in "Who may answer" |
| Review | `muster recommend` | Only a coordinator surface calls it, never for its own answer |
| Merge | `muster decisions answer ID --choice LABEL` on a `build` request, with the request's own Merge label. There is no merge command. | It never calls `gh pr merge` itself |
| Release | `muster decisions answer ID --choice LABEL` on a request whose `release` is set, with the request's own label. There is no release, deploy or roll back command. | It never moves a branch, starts a deploy or reverts, and it asks before Release now and Roll back |
| Clean up | `muster cleanup` runs from cron | It removes no worktree itself |

## Who may answer

| Surface | Control | Threat it stops |
|---|---|---|
| Coordinator agent, any session | Skill rule: never answer unless the human asked in this conversation (exists) | The coordinator approving its own review |
| OpenMausBot bot | Skill rule: answer only when the line that asks carries the label `their own request` from the operator, in a one-to-one chat. Never in a room or channel, never in a scheduled, check-back, webhook, app-event or Bot API turn, never on another bot's word. In those turns the bot reports the request and stops. The pack is not installed for a bot that anyone but the operator can write to. | A teammate, another bot or a webhook merging |
| A muster pane | `MUSTER_PANE` refusal (exists) | An agent answering its own request |
| An agent in a relay | `MUSTER_RELAY` refusal of a permission request only (`core.agent_calling`); other kinds stay open, so Release now works. An agent that unsets the variable, or calls web Home, gets past it | An agent approving its own tool call by mistake |
| Web Home | Loopback listeners, a local Host check, tailnet identity allow list, POST Origin checks, confirmation digests and a release code for Release now and Roll back; details below | Other devices, cross-origin pages, stale answers and unintended deploy changes |
| The run's orchestrator | Only in a run started with `--mode auto` or `yolo`, only the questions its mode's table names (`engine/muster/orchestrator.py`), checked by muster before the answer stands; never Roll back, Release or Not live | A model's answer standing in for yours beyond what you chose |

Shared OpenMausBot servers: not checked on mbp-dev yet (2026-11-30). The rule holds either way: when anyone but the operator can write to a bot, do not install the pack for that bot; use Home or the CLI to answer. Without --into the pack reaches every bot on the machine that reads ~/.claude/skills, so on such a server install it with --into for each operator-only bot.

## Members

### Web Home

The panel is served by `home/server.js`, with commands in `home/adapter.js`, `home/actions.js` and the loader core. It reads `muster status --json`, refuses another API number, and runs `muster` for engine actions. The native Herdr panel is retired; the Herdr mods show pages and open agent terminals.

Both listeners bind to loopback (`127.0.0.1`). The local port checks its own Host. The tailnet port is the local port plus one: only that port is exposed through `tailscale serve`, and every request requires a `Tailscale-User-Login` in the allow list. Every POST checks Origin against that port's own addresses. Responses forbid framing from other origins and scripts from elsewhere. These boundaries also apply to reads and actions on the Track page.

Home, Backlog and Start are one app in the browser, which needs JavaScript and draws from the server's JSON; the Track page is HTML from the server. Both follow `GET /events` for changes: the app reads Home's JSON again, and the Track page gets itself again and replaces its main content. The engine is read every five seconds while a page is open; GitHub data retains its sixty-second cache. Without a stream, both refresh each minute. A field with text or focus holds new data back and shows New data. An open Start form or confirmation is never replaced, and Backlog refreshes through search, filter or opening it again. The Refresh button forces a fresh read through `POST /refresh`.

An answer posts an id and label; the server finds the request again in its own rows. An action requiring confirmation carries a digest of the request shown, and the loader reads the engine again before comparing it. A changed request runs nothing. Release now and Roll back additionally require the release code, checked through `muster release-code check`; five wrong codes block these actions for fifteen minutes. They answer the engine's request and never move a branch in Home itself. Release now requires passed CI in the engine before production moves. The complete controls and accepted limits are in [home/AGENTS.md](../home/AGENTS.md); this contract changes none of them.

### Skill pack in a session

A Claude Code, Codex, pi or omp session running forge's skills from `skills/`. It can work on a task in the person's session (Full access), or start a run for it (Sandboxed) with `coordinate` when the engine is installed.

### OpenMausBot

muster wait: not built (wake: schedule) The design cuts it (point 5: nothing breaks at a one-minute poll, and OpenMausBot has its own schedules), and a new blocking command needs the human's yes. A bot polls status on a schedule, the design's answer to open question 2; the driver confirms it on mbp-dev.

Not confirmed on a live bot (2026-11-30): the wake above is the answer read from OpenMausBot's source. Nobody has yet watched a scheduled turn on mbp-dev run a shell command, and Bean has not been asked to list the pack.

A bot gets the skill pack: `forge-muster` (its rules for starting runs, watching and answering), `forge-coordinate` (`engine/skills/coordinate`) and `forge-show`. Bots are callers, not role hosts: a bot starts runs and never builds, so it gets none of forge's loop skills. Every link name starts with `forge-`, so a person's own `coordinate` skill is never replaced.

Run one of these from the main checkout:

- `scripts/install-openmausbot-skill.sh --pack` links into `~/.claude/skills`.
- `scripts/install-openmausbot-skill.sh --pack --into <folder>/.claude/skills` links into one bot's working folder.

A Claude bot reads `~/.claude/skills` only with "Also use my Claude Code skills" (`claudeUserSkills`) on. A Codex bot needs `--into <folder>/.agents/skills`.

Without `--into`, the pack reaches every bot on this machine that reads `~/.claude/skills`, and every Claude Code session there, which gets `forge-show` and `forge-muster` (its description and first line tell a session that is not a bot to ignore it) and `forge-coordinate` (beside `forge:coordinate` where Claude Code has the forge plugin). `--into` is the way to install it for one bot. The pack is not installed for a bot that anyone but the operator can write to: on a machine with such a bot, use `--into <that bot's folder>/.claude/skills` for the operator-only bots only (`.agents/skills` for a Codex bot).
