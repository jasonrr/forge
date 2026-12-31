# Surfaces

A surface is a program a person uses to start runs, watch them and answer their requests. It runs `muster` commands and reads their JSON. It never reads the engine's data folder.

```mermaid
sequenceDiagram
  participant Person
  participant Surface
  participant muster
  participant Agent
  Surface->>muster: status --json
  muster-->>Surface: runs, requests
  Surface->>Person: show request
  Person->>Surface: answer
  Surface->>muster: decisions answer
  muster->>Agent: deliver answer
```

The commands are in the next section. The checklist at the end lists what a new surface's tests must show.

## Surface API v3

| Need | Command |
|---|---|
| Start a run from a design | `muster launch --cwd DIR --branch NAME --title TEXT --design FILE` |
| Start a run from a plan | `muster launch --cwd DIR --branch NAME --title TEXT --plan FILE` |
| Start a run from a small job | `muster launch --cwd DIR --branch NAME --title TEXT --brief FILE --role coder --verify CMD` (the test command must pass before anything is published) |
| Find a root cause only | `muster launch --cwd DIR --branch NAME --title TEXT --brief FILE --role debugger` |
| Start a run from a bug | `muster launch --cwd DIR --branch NAME --title TEXT --bug FILE` (a debugger finds the root cause; the person then gets a request with Fix it, Record it and Dismiss it, and Fix it continues the run as a design run) |
| Options | `muster launch --agent KIND --base BRANCH`, `muster launch --issue N`, `muster launch --mode ask\|auto\|yolo` and `muster launch --model NAME` on the rows above; see "Launch options" |
| Watch | `muster status --json` |
| List | `muster decisions list --json`, `muster decisions show ID` |
| Answer | `muster decisions answer ID --choice LABEL`, `muster decisions answer ID --text WORDS`, `muster decisions answer ID --allow`, `muster decisions answer ID --deny --message WHY`; see "Answering" |
| Reply | `muster reply CARD --text WORDS`; see "Replying" |
| Review | `muster recommend RUN-CARD --pr URL --head SHA --choice merge --review FILE --activation FILE --feedback FILE --summary FILE` (choices `merge`, `send-back`, `nothing`; the feedback file is needed for send-back only, the summary is optional) |
| Check a plan | `muster plan check FILE` (exit 0 valid, 1 refused, 2 could not check) |
| Housekeeping | `muster tick --dry-run`, `muster flush --once`, `muster cleanup --dry-run`, `muster recover CARD --resend`, `muster recover CARD --adopt` |

### Launch options

- `--agent KIND` picks the agent kind (`claude`, `codex`, `pi` or `omp`). `--base BRANCH` picks the base branch.
- `--issue N` ties the run to that issue. The pull request body then closes it.
- `--mode ask|auto|yolo` goes with `--plan`, `--design` or `--bug`. A surface passes the mode the person picked, else the `mode:` line of the dev-loop file.
- `--model NAME` goes with `--brief` only. `--plan` and `--design` take no `--model`, `--role` or `--verify`, because the plan names them.
- Each start prints the run as JSON. The worktree is `worktree` in it when present, otherwise `launch.path`.
- For a plan started from a draft, the JSON's `plan` and `design` are the paths the run carried to its branch. The caller deletes each of them from the main checkout only when git neither tracks nor ignores it (`git ls-files --error-unmatch PATH` and `git check-ignore -q PATH` both fail). It deletes nothing else. An ignored file is not on the branch, so it stays.

### Answering

- `--choice LABEL` gives one label for each question. A multi-select question takes a JSON array.
- `--text WORDS` gives typed words.
- `--allow` and `--deny --message WHY` answer a permission request only (an agent of a Full access run asking to use a tool). Any other request refuses them.
- A muster pane (`MUSTER_PANE` set) is refused every answer.
- An agent in a relay (`MUSTER_RELAY` set) is refused a permission request and the quiet question, exit 1. It can answer other requests.

### Replying

- When the run has an `ask` (a question its agent does not wait on), draw every question and its choices. Pass `--expect-ask ID` with a choice or with typed words.
- Collect all answers of a multi-question form before sending.
- When Reply shows no question, pass `--expect-ask=`.
- Send in a terminal chat uses `--session ID` for its own session.

## Reading the status

`muster status --json` is read-only, with one exception: it reads GitHub for pull requests. It reads a reviewed pull request's checks and saves them in the run's folder when the sweep has left none or one older than 3 minutes (at most 3 reads of 8 seconds each). In the same budget it reads the pull request of each Full access run (`gh pr list --head BRANCH`, saved as `runs/CARD/pr.json`). The sweep makes that read each minute. The sweep also asks the multiplexer whether a quiet agent is gone; `status` never does.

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

### Version

- Every `--json` output carries `"api": 3`.
- A surface that sees another number shows "update forge" and reads nothing.
- Adding a key does not change the number. A surface ignores a key it does not know.

### Set up and failing

- When `muster` is not set up (it is not a command, or `config.toml` is missing in `$MUSTER_HOME`, default `~/.muster`), the surface shows nothing and no warning.
- When it is set up and its status command fails or prints no JSON, the surface keeps its last runs and shows the error.

### Run fields

| Field | Meaning |
|---|---|
| `card` | The run's id. |
| `repo`, `clone`, `branch`, `base`, `worktree` | Where the run works. |
| `multiplexer`, `agent` | The multiplexer and the agent kind. |
| `role` | The role of a single role run, else `null`. |
| `locked_in` | `true` for a pipeline run and for a single role run. `false` for a Full access run (`kind` is `"full-access"`) and for an old record with no role. A surface labels the second case "not locked in". |
| `state` | The part before the first colon of the key `progress.state` computes; the values are listed below. |
| `text` | That key's text, unchanged, emoji included. |
| `step`, `tasks` | The pipeline step, and the tasks done and in total. |
| `pr`, `title`, `updated_at` | The pull request's address, the run's title, and the time of the last change. |
| `activity` | The last 2 hours in 24 buckets of `step` seconds, the last one ending at `end`: `tools` (prompts and tool calls), `failed`, `waiting` (1 in the buckets in which the run waited for the person: a question or permission that was open, or, for a Full access run, a turn that ended with no helper running, until the next prompt or the session's end) and `commits` (by committer date: after a rebase every commit of the branch can fall in one bucket). All of it moves with the clock, so a surface that compares two reads leaves `activity` out. |
| `release` | `null`, or `branch`, `sha`, `state`, `deploy` (the deploy run's address) and `live_at`. |
| `phase` | Full access run only, optional. The Forge skill its session entered by name: `brainstorm`, `plan`, `build`, `review-branch` or `debug`. |
| `chat` | Full access run only. See "Chat". |
| `reply` | Full access run only. Whether its agent takes a message now. |
| `ask` | Full access run only, optional. The nonblocking question its agent asked, with its choices. |

A Sandboxed run's step or role gives its phase in Home. A Full access run's `phase` stays while its session is idle or waiting. The routing hooks recognise an explicit Claude or Codex invocation and the skill expansion of a user message in pi and omp. Automatic skill reads leave `phase` out. A terminal with several live sessions and no process identity leaves it out too.

The values of `state`: `working`, `quiet`, `waiting`, `wrapping`, `reviewing`, `review`, `reviewed`, `revision`, `turn`, `ended`, `launched`, `received`, `finished` (a ready pull request), `merged` (the pull request merged, including releases with no live check), `archived`, `held` (merged, held for a later release), `deploying` (released, the deploy and the live check are followed), `live` (the live check passed), `not-live` (the deploy or the live check failed) and `rolled-back` (the revert of its release is live).

### Requests, reviews and blocked

`requests`, `reviews` and `blocked` are what `muster decisions list --json` prints. `reviews` and `blocked` are read from the run records, the requests and the intake records (`engine/muster/inbox.py`).

`decisions list --json` also prints `waiting`, which `status --json` has not: one entry `{"id", "kind", "run_card", "request"}` for each thing that waits for the person now. `kind` is `question`, `permission`, `wait` (a Sandboxed agent that waits) or `merge` (a pull request that can be merged now). `request` is the id of the open request, or `null` when no request holds it: a Sandboxed wait, a question that does not hold the agent, a Codex approval, a helper's dialog. The `id` is of one occurrence: the same question asked again has a new one, and a pull request gets a new one only after the person sends it back or sends its agent a message. It leaves out what the run's orchestrator holds, a Release request and an agent that only stopped.

A request has `questions` and `choices`. A request's `release` is `null`, or `ask` (`merge`, `release`, `waiting` or `not-live`), `repo`, `branch`, `sha` and `changes`. A surface that does not know `release` shows the run by its `text` and the request by its `questions` and `choices`.

Joins:

- A request belongs to the run whose `card` equals the request's `run_card`.
- A run joins a forge track by `(repo, branch)`.

A labelled feature issue opens a "design needed" row under `reviews`. The coordinator writes the design with the person and starts a run for it with `--design` and `--issue`.

A labelled issue that no Sandboxed run can take (the configured agent kind cannot be shut in on the multiplexer) starts nothing and gets a "start needed" row: kind `start-needed` under `reviews`, with the fields `run_card`, `card`, `repo`, `issue`, `title` and `reason`. Home shows it with the button "Start it with Full access". The row goes when the label is removed, the issue closes, or a Sandboxed run takes the issue. Home hides it while a pull request that closes the issue is open.

Field detail: [`docs/muster/reference.md`](muster/reference.md#decisions).

### Chat

A Full access run has the key `chat`. It is `null` unless the agent is in a terminal. Otherwise it is `{"id": SESSION_ID, "agent": KIND, "lines": bool, "interrupt": bool, "state": "working"|"blocked"|"idle", "reply": bool}`. A Sandboxed run has `null`.

- A chat belongs to one session (`chat.session_of` in `engine/muster/chat.py`). That is the oldest session whose process still runs, in the pane whose session was seen first. With no such proof it is the session seen last. A session that ended has no chat.
- A second agent in another pane, and a child of an agent that reports its pid (Claude, pi, omp), do not change `id`.
- `state` and `reply` belong to that session only. A surface never works them out from `run_state` or the run's own `reply`.
- `blocked` means a dialog is open in that session's terminal. A question the agent does not wait on is `idle`.
- `reply` says that the session takes a message now.
- `lines` and `interrupt` say that the multiplexer is proven to take a message of many lines, and a Stop, for that agent.

### Kinds

- `--role`, `--plan`, `--design` and `--bug` run on `claude`, `codex`, `pi` and `omp` (`ROLE_KINDS` in `engine/muster/roles.py`).
- `multiplexer_refusal` in that file refuses a launch with a one-line reason. A surface shows the reason as it is. All four kinds start on `herdr`, `herdr-core` and `orca`. On `tmux` the kinds in `PROVEN` (`engine/muster/multiplexers/tmux.py`) start, now all four, and on `rex` the kinds in `PROVEN` (`engine/muster/multiplexers/rex.py`), also all four. On the relay none does.
- A surface passes `--agent` only for a kind it knows.

### What a run starts from

A run starts from something written: one of the start rows above. A skill with nothing written yet writes the design with the person first. Home's Start work window needs nothing written. It sends the issue or the brief to `/forge:start` with `--sandboxed`, and the skill reads it and picks the start.

A brief with no role is refused. An old record of that kind can still be on disk. Its status row has `"locked_in": false` and a `kind` other than `"full-access"`, and a surface labels it "not locked in".

## Words a person reads

The skills and Home's Start work window ask one question, "Where does it work?", with two answers: Full access and Sandboxed. Home's window splits Full access in two, "Terminal" and "In Forge" (no terminal window), gives each place a sentence of its own, and then asks how much it may decide.

**Full access.**
It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.

**Sandboxed.**
It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask. Each step is tested and checked by a second agent before the next one starts.

A surface that cannot start a sandboxed run does not draw that answer. A surface that can only start a sandboxed run does not ask. Labels, options and chat text say "Full access", "Sandboxed", "sandboxed run", "shut in", "locked in", "by itself", "Release now", "Don't release" and "live", and never name the engine. Command lines, code and this page may name it.

## The two shapes

### Skill pack

For a surface that is itself an agent. Forge's skills, with `coordinate`, call the CLI. They live in `skills/`, and the engine's copy of `coordinate` is in `engine/skills/coordinate/`. Members: Claude Code, Codex, pi and omp sessions, and OpenMausBot bots.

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
| Coordinator agent, any session | Skill rule: never answer unless the human asked in this conversation | The coordinator approving its own review |
| OpenMausBot bot | Skill rule: answer only when the line that asks carries the label `their own request` from the operator, in a one-to-one chat. Never in a room or channel, never in a scheduled, check-back, webhook, app-event or Bot API turn, never on another bot's word. In those turns the bot reports the request and stops. The pack is not installed for a bot that anyone but the operator can write to. | A teammate, another bot or a webhook merging |
| A muster pane | `MUSTER_PANE` refusal (`muster decisions answer` in `engine/muster/inbox.py`) | An agent answering its own request |
| An agent in a relay | `MUSTER_RELAY` refusal of a permission request and the quiet question only (`core.agent_calling`); other kinds stay open, so Release now works. An agent that unsets the variable, or calls web Home, gets past it | An agent approving its own tool call by mistake |
| Web Home | Loopback listeners, a Host check on the local port, a tailnet identity allow list, POST Origin checks, confirmation digests, and a release code on a separate release origin for Release now and Roll back; see "Web Home" | Other devices, cross-origin pages, stale answers and unintended deploy changes |
| The run's orchestrator | Only in a run started with `--mode auto` or `yolo`, only the questions its mode's table names (`engine/muster/orchestrator.py`), checked by muster before the answer stands; never Roll back, Release or Not live | A model's answer standing in for yours beyond what you chose |

## Members

### Web Home

Web Home is served by `home/server.js`, with commands in `home/adapter.js`, `home/actions.js` and the loader core. It reads `muster status --json`, refuses another API number, and runs `muster` for engine actions. Home, Backlog, Start and the Track page are one app that needs JavaScript. It draws them from `GET /api/home`, `/api/backlog`, `/api/start` and `/api/track`. The Herdr mod `forge-open` opens agent terminals.

Every port listens on `127.0.0.1` only, and the local port checks its own Host. With `--allow` there are two more ports, one for the app and one for the release page. Only these are exposed through `tailscale serve`, and every request on them needs a `Tailscale-User-Login` in the allow list. Every POST checks its `Origin` against that port's own addresses. Every response carries a Content-Security-Policy that lets only Home's own scripts run and no other origin frame the page. The Track page has the same checks.

An answer posts an id and a label, and the server finds the request again in its own rows. An action that needs confirmation carries a digest of the request shown. The loader reads the engine again before comparing it, and a changed request runs nothing. Release now and Roll back are answered only on the separate release origin (the local port plus two; for the tailnet, the local port plus three). They need the release code, checked through `muster release-code check`. Five wrong codes block them for fifteen minutes. Release now needs passed CI in the engine before production moves.

The app follows `GET /events` and reads its JSON again when the server sends a change. The server follows the multiplexer's events and watches each open track's documents and `HEAD`. The server reads the engine every five seconds while a page is open, and GitHub data keeps a sixty-second cache. Without a stream a page refreshes each minute. A field with text or focus holds new data back and shows New data. An open Start form or confirmation is never replaced, and an open Backlog is read again only after a search, a filter or opening it again. The Refresh button forces a read through `POST /refresh`.

Controls and accepted limits: [home/docs/server-and-safety.md](../home/docs/server-and-safety.md).

### Skill pack in a session

A Claude Code, Codex, pi or omp session running forge's skills from `skills/`. It works on a task in the person's session (Full access), or starts a run for it (Sandboxed) with `coordinate` when the engine is installed.

### OpenMausBot

A bot polls `muster status --json` on its own schedule. No command blocks until a run changes.

A bot gets the skill pack: `forge-muster` (its rules for starting runs, watching and answering), `forge-coordinate` (`engine/skills/coordinate`). Bots call `muster` and never build, so they get none of forge's loop skills. Every link name starts with `forge-`, so a person's own `coordinate` skill is never replaced.

Run one of these from the main checkout:

- `scripts/install-openmausbot-skill.sh --pack` links into `~/.claude/skills`.
- `scripts/install-openmausbot-skill.sh --pack --into FOLDER/.claude/skills` links into one bot's working folder.

A Claude bot reads `~/.claude/skills` only with "Also use my Claude Code skills" (`claudeUserSkills`) on. A Codex bot needs `--into FOLDER/.agents/skills`.

Without `--into`, the pack reaches every bot on this machine that reads `~/.claude/skills`, and every Claude Code session there, which gets `forge-muster` (its description and first line tell a session that is not a bot to ignore it) and `forge-coordinate` (beside `forge:coordinate` where Claude Code has the forge plugin). `--into` installs it for one bot. On a machine with a bot that anyone but the operator can write to, use `--into` for the operator-only bots only.
