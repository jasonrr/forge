# Muster reference

Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.

Details behind the [README](../../engine/README.md): commands, the rules each step follows, run ids, recovery,
cleanup, prompts and what Muster touches on your machine. For installation see [setup](setup.md).

- [Commands](#commands)
- [Starting work](#starting-work): [labelled issues](#labelled-issues), [ad-hoc runs](#ad-hoc-runs),
  [analysis workspaces](#analysis-workspaces)
- [During a run](#during-a-run): [questions and permissions](#questions-and-permission-prompts),
  [build review and merge](#build-review-and-merge)
- [Run ids](#run-ids) · [Recovery](#recovery) · [Cleanup](#cleanup) · [Prompts](#prompts) ·
  [Security and disclosure](#security-and-disclosure) · [Decisions](#decisions)

## Commands

You run few of these by hand. Your timer runs `tick`, `cleanup` and `flush`; the coordinator agent runs `launch`,
`open` and `recommend`; the agent and its hooks run `hook`. `recover` is yours.

| Command | Run by | What it does |
|---|---|---|
| `muster settings` | web Home | Reads a JSON object on stdin and returns effective settings, a version, repository paths and first-setup GitHub user. `{}` reads; `{version, values, check?: true}` validates changes and saves unless checking. Errors are JSON and exit nonzero; stale versions include `stale: true`. Configure and settings coordinate writes with a lock, but unrelated external editors do not honor it. The release code is never returned. |
| `muster release-code check` | web Home | Reads a code on stdin and checks it against the release code `muster configure` set. Exit 0 it matches, 1 it does not, 2 none is set (or stdin is a terminal), 3 the check itself failed. |
| `muster serve` | started by the first `muster relay` command that needs it, or by you | The one engine process that stays up: it starts, restarts and ends relays and carries a client's `watch`, `send`, `answer`, `cancel` and `unqueue` to one. It keeps no state between requests: every fact is in the registry files, so a restart of it loses nothing. It keeps the code it started with. `muster serve --restart` ends the running one and starts a new one with the installed code; relays keep running. A start request with a field it does not know is refused, and `muster relay start` then ends that server (found from its socket) and asks a new one; relays keep running. |
| `muster relay start --kind claude\|codex\|pi\|omp --cwd <dir> [--model <model>] [--mode ask\|auto\|yolo]` | Home, you | Starts a relay (an ACP agent with no terminal) in a folder and prints its id. Refused when a relay already runs in the same git worktree, in any of its folders. `--model` names the model the agent starts with; a model the agent refuses ends the relay and a task sent to it never runs: the command prints the reason and exits 1 when it hears of it within 20 seconds, and after that the reason is the relay's `why` (omp takes the model on its own command line; on a Restart a refused model is a notice and the session goes on). When the server's answer does not name that model (a `muster serve` from before `--model`), the command ends the relay it got, ends that server, and starts again on a new one; when one of those fails it prints why and exits 1. At `--mode auto` or `yolo` a Claude agent is not asked about a permission; it is denied at once, while Claude's own permission mode is `auto`, `bypassPermissions` or `dontAsk`. |
| `muster relay list [--json]` | Home | Prints every relay from its registry file as JSON; wakes no process. |
| `muster relay watch <id>` | Home | Prints the relay's events, one JSON object a line, secrets redacted, until closed. A tool call carries only its id, title, kind and status. An image block from the agent arrives as `{type: "image", mimeType, path}` (a file under `pictures` in the relay's `muster relay list` entry), a tool call's pictures as `pictures` beside its `update`, never as bytes. |
| `muster relay send <id> --text=<words> [--image <path>]...` | Home | Sends the agent a message; one sent while a turn runs waits in the relay. `--image <path>` (up to four, the same files `muster reply --image` takes) sends a picture with it: as an ACP image block when the agent's `initialize` answer has `promptCapabilities.image`, else as a line `Picture: <path>` in the text. The `said` event lists the paths in `images`. A relay that started before this feature refuses a message with pictures until it is restarted. Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. |
| `muster relay answer <id> --request <token> --allow\|--deny\|--choice <n>` | Home | Answers one of the agent's requests. `--allow` and `--deny` answer a plain permission (one allow-once option, at most one reject-once); any other request has several answers, which the request event lists in `options` (names and kinds), and `--choice <n>` picks `options[n]` (an "always" option is refused). Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. A question that Claude asks with AskUserQuestion, or Codex with its own question tool, is such a request: one for each question, in turn, with Skip last; for a question that takes several answers, pick one at a time, then Done. `--deny` picks that last option. |
| `muster relay cancel <id>` | Home | Cancels the running turn, and answers each open request as cancelled. Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. |
| `muster relay force <id> --q <token> [--track <path>]` | Home | Interrupts a working turn to send the selected waiting message first. Refused while a request or cancellation is open, or when called by an agent. |
| `muster relay unqueue <id> --q <token>` | Home | Removes the waiting message identified by the token in the relay event. Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. |
| `muster relay offer <id> --offer <token> --how taken\|started\|refused\|lost\|declined [--track <path>]` | Home | Answers a start that Forge Assistant proposed, named by the token in its `offer` event. `taken` (Home is launching it) and `declined` need an open offer; `started`, `refused` and `lost` need a taken one, and `refused` opens the offer again. Exit 0 and no output, or exit 1 and one line that says why. Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. |
| `muster relay end <id>` | Home | Ends the relay and its agent. Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. |
| `muster relay restart <id> [--idle]` | Home | Starts an ended relay again with the same id, loading the agent's session. With `--idle` it also restarts a running relay, only when that relay is idle: the relay ends, keeps its record and its chat, and starts again; a relay in a turn answers `not idle` and keeps running. A relay whose agent still works after its turn (a background command, a subagent, a turn it started by itself) answers `works in the background: <what>` and keeps running. So does one with a process that muster cannot tell is at rest, such as an MCP server, or whose processes or session file cannot be read: end it, then restart it, when you know that nothing is lost. A relay with no message yet comes back with a new session. A relay of older code with no turn yet is refused: send it a message first. Refused when `MUSTER_RELAY` or `MUSTER_PANE` is set. |
| `muster relay end-assistants` | `forge restart` | Ends each idle Forge Assistant (the general chat and each Sandboxed run's chat) and keeps its record. Its next message opens the same chat again with the installed code. One that works, has a waiting message, runs a review or a tool, or is being opened is skipped. Prints one line for each; exit 1 when one failed. |
| `muster relay run --id <id> --kind <kind> --cwd <dir> [--load <session>] [--model <model>] [--mode ask\|auto\|yolo]` | `muster serve` | Holds one agent and serves its events on a socket until it ends. At `auto` or `yolo` a Claude agent is not asked about a permission; it is denied at once, as for `relay start`. |
| `muster tick [--dry-run]` | timer, every minute | Starts newly approved issues. `--dry-run` checks the setup and launches nothing. |
| `muster launch --cwd <dir> [--branch <type>/<name>] --title "<title>" --brief <file> [--base <branch>] [--model <model>] [--agent claude|codex|pi|omp] [--role coder|debugger] [--verify "<command>"] [--plan <file> | --design <file> | --bug <file>] [--issue <n>] [--mode ask|auto|yolo]` | coordinator agent | Starts an [ad-hoc run](#ad-hoc-runs). `--brief`, `--plan`, `--design` and `--bug` are alternatives: give one of the four. `--brief` needs `--role coder --verify "<command>"` or `--role debugger`: a `--brief` with no `--role` is refused. `--branch` may be left out only with `--issue`. `--mode` goes with `--plan`, `--design` or `--bug`. |
| `muster open --cwd <dir> --label "<label>"` | coordinator agent | Opens an [analysis workspace](#analysis-workspaces). |
| `muster analysis-start <terminal>` | coordinator agent | Starts Claude in an analysis workspace opened by `muster open`: on Orca or tmux in the verified empty shell of its terminal, replacing that shell; on Rex in a new block (Rex's word for one terminal) beside that shell; on herdr in a new tab of the workspace whose own program is Claude. Use the `terminal` field returned by `muster open`; the original recorded pane and process must still match. |
| `muster message <run> --file <message file>` | coordinator agent | Sends the human's message once when explicitly requested. It checks the run's recorded agent, worktree and branch, and delivers the coordinator's envelope by the agent's inbox (claude, pi, omp) or its own app-server (codex). Exit 0 means that the agent accepted it, nothing more; a refusal sends nothing; after an uncertain outcome, look at the agent's terminal and do not send it again. |
| `muster recover <card> [--resend] [--adopt] [--state <name>]` | you | Retries a failed launch of a run that has a run record (`runs/<card>/run.json`). `--state <name>` sets the stored state of a run whose records do not fit the stored one, or that has none, to a name its records fit; the run's block follows the name (a state that is always blocked gets one if it has none, a name that says the run goes on or has ended loses it, any other keeps it). See [recovery](#recovery). |
| `muster stop <run>` | you, Home's Stop and Retry stop buttons | Requests Stop for an eligible Sandboxed run. See [stopping a run](#stopping-a-run). |
| `muster archive <run>` | you, Home's Archive button | Ends a run for good. A Sandboxed run moves to gone and ends its wait and open requests. It closes its sessions and any pipeline orchestrator, unless [Archive](#archiving-a-run) cannot verify a session. A Full access run keeps its worktree. Archive waits for its sessions to end, a final pull request reading and any pending release. Full access runs and old builder records get `"retired"` in run.json, and the intake records of an id that is no run are removed. An id with none of these fails. `muster card archive <id>` is another name, which an installed Home sends. |
| `muster cleanup [--dry-run]` | timer, every 5 minutes | Removes finished workspaces. `--dry-run` reports what it would do. |
| `muster activated <run> --evidence FILE [--unverified]` | coordinator agent, Home's Done (always `--unverified`) | Records the live check of a merged change's activation (with `--unverified`, a report that it was done and could not be checked). The file holds the check's command and output, or the reason. Ends the `<run id>:activation` row. Refuses `--unverified` for an activation that is already verified. |
| `muster flush` | timer, every minute | Delivers hook events a pane could not deliver itself. It also ends a relay that has been idle for 30 minutes when its run is archived, its worktree is removed and the folder it started in is gone. A run record that cannot be read holds this for every relay, because it can be the run that goes on. Work the agent has in the background is stopped too. The relay's record and the agent's own session file stay, but `muster relay restart` refuses while the folder is missing. |
| `muster recommend <run> --pr <url> --head <sha> --choice merge\|send-back\|nothing --review <file> --activation <file> [--summary <file>] [--feedback <file>]` | coordinator agent | Records the build review you decide on, with its checked activation handoff. |
| `muster track --cwd <dir>` | forge's hook | Makes the record of a Full access run for a linked worktree (kind `full-access`) and prints its id; makes nothing outside a linked worktree. Always exits 0. Forge's hook script runs it only where tracking is enabled (`tracking: on`, or legacy `routing: on` when tracking is absent). |
| `muster track --bind --multiplexer <orca, herdr, tmux or rex> --pane <id> --agent <kind> --reporter <pid> --cwd <dir>` | forge adapter | Binds the current native agent to a checkout; binding the main checkout releases its linked track. Requires verified process ownership. |
| `muster track --release --multiplexer <orca, herdr, tmux or rex> --pane <id> --agent <kind> --reporter <pid> --cwd <dir>` | forge adapter | Suppresses routing for the verified owner at the chosen checkout until an explicit bind; creates no run and writes nothing to that checkout. |
| `muster track --resolve --multiplexer <orca, herdr, tmux or rex> --pane <id> --agent <kind> [--reporter <pid>]` | forge hook, Home | Prints the bound checkout; exits 1 when unbound, 2 when the binding names no track any more (released, or its worktree is gone), and 3 when the owner cannot be proven now. Home calls it with no `--reporter` for Orca and the Herdr TUI, which list agents with no pid: then no binding is exit 1 with no owner lookup, and Home keeps the last track on exit 3. |
| `muster hook <event> [--card <card>]` | agent and its hooks | Events: `notification`, `prompt`, `session-end`, `stop`, `permission`, `ask` (hooks; `ask` marks a Full access session as asking: a `PermissionRequest`, a `request_user_input` tool call that ended, or a dialog or approval that the pi or omp extension saw open). An agent can keep working or asking questions after its pull request merges. |
| `muster reply <card> --text <text> [--image <path>]... [--session <id> \| --expect-ask <id>]` | Home | Sends the human's text to a Full access run's agent: a claude, pi or omp agent takes it as a message in its inbox, a Codex agent through its own app-server, and nothing is typed. The agent gets the person's own words as one message, and the answer says whether it took them. A message that starts with `/skill:<name>` is not expanded by pi or omp: the agent sees the raw text. A Claude agent runs a message that begins with `/` as a command only while it is idle. `--image <path>` (up to four) names a picture file in the message: `Picture: <path>`, on a line of its own where the message keeps its lines, else after the words. The file must be a PNG, JPEG, GIF or WebP of at most 7 MiB at an absolute path with no white space; anything else is refused and nothing is sent. Keeps the message's lines (an agent held by the relay gets one line). Prints one line: `Sent to the agent.`, `Sent to the agent. It works now and takes the message when its turn ends.` (both exit 0), or `Not sent: …` / `Delivery could not be confirmed: look at the agent's terminal` (exit 1). Refused while the run has an open question or permission request, or at any run state but `waiting`, `working`, `wrapping`, `idle`, `ready` and Codex's question. With `--session`, only that session takes it, by its own state, whatever another session of the run does; an id that is not the chat's session (`muster status`, `chat.id`) sends nothing. `--expect-ask` binds a reply to the run's displayed `ask.id`. An empty value expects that the run shows no question. The engine checks the expectation again after it finds the agent's session and refuses a changed question. Refused for an agent (`MUSTER_PANE` or `MUSTER_RELAY` is set): the words are the person's. |
| `muster approve <card> --expect <id> --allow \| --deny [--message <text>]` | Home | Answers the pending approval of a Full access run's Codex agent through the agent's own app-server: allow with `--allow`, deny with `--deny`, only for exactly the command Home drew. `--expect` is the `id` of the run's `approve` key as Home drew it: when the agent asks for another command by then, nothing is answered, and the server answers only when exactly one pending approval has that command. A duplicate match or missing live inbox says “Answer in terminal”; the question stays open. Nothing is typed or pressed. With `--deny --message` the reason is then sent as the agent's next message. `--message` with `--allow` is refused first (`Not sent: a message goes only with --deny. Nothing was sent`). Prints one line: `Allowed.`, `Denied.` or `Denied. The reason was sent to the agent.` (exit 0), or `Denied. The reason was not sent: use Reply`, `Not sent: …` or `Delivery could not be confirmed: look at the agent's terminal` (exit 1). Refused for a calling agent, for a Codex started by hand (no server of its own), and unless the run's `approve` key is set. |
| `muster chat watch <card> [--session <id>]` | Home | Prints the chat of a Full access run's terminal agent as JSON lines in the shape of `muster relay watch`, read from the agent's own session file, then follows it. It also follows the files of that session's child agents and prints each child tool call with the child's name in its title; a child's text is not printed. For an agent kind with no proof in `engine/tests/contract/chat/gate.json` (`children`), it prints the notice "This agent's child agents work out of view." once. The session is the one `muster status` names in `chat.id`, and the watch ends when that changes or the session is gone. With `--session`, it prints only `gone` when the chat is of another session. |
| `muster interrupt <card> [--session <id>]` | Home | Stops the turn of a Full access run's working agent by its inbox (claude, pi, omp) or its own app-server (codex), for the turn that runs when the command starts; refused when a dialog is open, and for a Codex started by hand (no server of its own). With `--session`, only the run's chat session is stopped, by its own state: it works when no Stop event came since its last prompt or tool, however long ago and whatever the pull request's state. An id that is not the chat's session stops nothing. Refused for an agent (`MUSTER_PANE` or `MUSTER_RELAY` is set), as `muster relay cancel` is. |

## Starting work

### Labelled issues

1. The approver applies `label` (default `agent-ready`) to an issue in a configured repository.
2. Within a minute, `tick` checks the issue's timeline: the newest event for the label must come from
   `approver_login` with `approver_id`. A label applied or re-applied by anyone else refuses the issue.
   Each approving label event gets one id, which the intake records of that event keep, so re-applying the label later starts a new run.
3. The kind of issue picks what happens next. Issue text never enters a brief: the agent reads it as quoted data.

Issues opened by a bot listed in `auto_approvers` can be approved by that bot; see
[setup](setup.md#automatic-approvals). A bot re-applying `label` starts a new run, as yours does;
re-applying only its own label does not. When no entry matches, only you can approve.

A labelled issue never starts an agent that is not shut in. Every start is a Sandboxed run, or nothing starts:

- A bug (the `bug_label`, or an automatic approval) gets a `--bug` run with the issue's own id and the issue as
  quoted data: a debugger finds the root cause, then the coordinator leaves it or hands the fix on.
- Any other issue starts nothing. Muster records it in `<intake dir>/<card>/needed.json` and opens a "design
  needed" row, listed from its record until the label is removed, the issue closes or a run takes the issue. The row shows in `muster status --json`, and the coordinator tells you when it polls.
  Write the design with the coordinator, then it runs `muster launch --design FILE --issue N` on the issue's card.
- When the configured agent kind cannot be shut in on the multiplexer (see [roles](setup.md#roles)), nothing starts.
  Muster records the issue in `<intake dir>/<card>/start-needed.json` and the issue gets a "start needed" row: kind
  `start-needed` under `reviews` of `muster status --json` and `muster decisions list --json`, with the fields
  `run_card`, `card`, `repo`, `issue`, `title` and `reason`. Home and web Home show it with the button "Start it with
  Full access". The row goes when the label is removed, the issue closes, or a Sandboxed run takes the issue. Home
  hides it while a pull request that closes the issue is open.
- There are no duplicate holds: a labelled issue is never compared with live runs. Issue #540 keeps that question.
- The approval rule, the intake records of the label event and the tick lock decide who may label and how often a label starts work.
- A tick skips an issue whose label event's id already has a launch record (an old one still counts), a run record, or a settled
  "design needed" record (its `"cued"` mark says the record is whole). A "design needed" record a killed tick left
  half done, and a "start needed" record, are looked at again at each tick. It skips an issue that a live run
  (active or blocked) already names before drawing any id. A run that has ended does not mute a deliberate
  relabel: while that run still holds the issue's branch, the new bug run gets its own, `fix/issue-<n>-<card>`.
- A label event that a run was started under never starts another, whatever became of that run (done, retired by
  cleanup, archived): only a new label event does. That is a bug run (`<intake dir>/<card>/started.json`), or a design
  run that took the event's "design needed" record (`<intake dir>/<card>/needed.json`, `launch --design --issue`).
- A "design needed" record whose issue left the open labelled list, and that no run took, is closed: the record is
  removed. So is an older record of the same issue when a relabel starts a bug run or opens a
  newer record.
- A start that failed before a run was registered is a row under `blocked` while no run has the issue, with the retry in
  its reason: remove the label, wait one tick (which closes the record), and apply it again, which is a new label event
  and so a new start. Or run `muster archive <the row's card>`: it ends the row, and the next tick starts the issue again.
  When the run was registered, the run itself is blocked, and `muster recover <card>` tries it again.

### Ad-hoc runs

The coordinator agent's `coordinate` skill writes your request to a brief file and runs
`muster launch`. The details:

- **Branch:** must match `(feat|fix|chore|deps)/<name>`, with a name of lowercase letters, digits, `.`,
  `_` and `-`. Each branch can be used for one run only.
- **Base:** `--base`, else the repository's `@base` in `repos`, else origin's default branch.
- **Model:** `--model`, else `agent_model`; for a role or pipeline on a kind other than claude, `haiku`/`sonnet`/`opus` go through `model_names` (an entry for that agent, `codex:sonnet=…`, wins over one for every agent).
- **Agent:** `--agent`, else `agent_kind`. A role (`--role`, `--plan`, `--design`, `--bug`) on pi or omp needs herdr, herdr-core, Orca, tmux or Rex, `role_agent_domains`, a provider/model, and a credential for that provider in the harness's own store (a login or an API key); otherwise it is refused before any card.
- **Output:** the run as JSON (exit 0), or the reason on stderr (exit 1). A failed step blocks the run;
  the retry is yours with `recover`.
- **Brief:** your brief, then a footer naming the run's id, branch and base, and the rule never to push to the base, merge, deploy or force-push.
  A brief that already states the approach and scope counts as the approved design.
- **Completion:** the agent does not report it. Each time its turn ends, Muster checks GitHub. The run
  is finished when exactly one open or merged, non-draft pull request goes from the branch
  (never a fork's branch of the same name) into the base, its head is the worktree's HEAD, and no tracked
  file has uncommitted changes. If the agent sits idle for 10 minutes without that, the run shows as waiting for you in Home, web Home and `muster status --json`.
  That wait closes when its pull request closes. If you reopen the pull request and the agent is still idle, the run
  shows as waiting again within about 10 minutes.

#### Roles

`--role coder --verify "<command>"`: the agent can read and write its worktree and nothing else, has no network
and no GitHub login. When it ends a turn, the next flush (within a minute) stages what it changed, then runs the
verify command inside the same wall. If it passes, muster commits what was staged, pushes the branch and opens the
pull request; the run then finishes as any run's. If it fails, nothing is published and nothing tells the agent:
you are paged after ten idle minutes with the line of the command's output that says why it failed (secrets
hidden). The page names `<data dir>/runs/<card>/verify.log`, which holds the command's whole stdout and stderr
(GitHub tokens hidden). A pipeline's check writes the same file.

`--role debugger`: the agent cannot change the worktree and has no Edit tool (on Claude Code, pi and omp; on Codex the profile alone walls file edits); file writes reach only its
`scratch` and cache folders. It is finished when
`root-cause.md` and `repro.sh` exist in the run's `scratch` folder (`<data dir>/runs/<card>/scratch`); the run
then finishes, and its row does not name the files. No pull request is made. Its worktree and branch stay until you remove them.
The agent wrote `repro.sh`: read it before you run it. When a run is retired and its worktree is gone, cleanup removes the run's cache folder, and from its `scratch` folder everything but the files whose name starts with `findings`; a debugger run keeps its whole `scratch`.

A role pane's Claude starts with nothing inherited from your terminal: no variable your shell or its rc files export
reaches it or its commands. Its environment is `PATH`, `HOME`, `TERM` and `LANG` from the pane's shell, muster's
own (`MUSTER_HOME`, `MUSTER_PANE`), empty `GH_TOKEN` and `GITHUB_TOKEN`, git pointed away from
your config (`GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`), and caches and config in the run's own folder
(`XDG_CACHE_HOME`, `XDG_CONFIG_HOME`, `npm_config_cache`), plus what Claude Code and its sandbox set themselves.
On Claude Code, every shell command the agent runs has the worktree's `.venv/bin` and `node_modules/.bin` first on `PATH`, in the
order the verify command has them, so a command finds the same program in the pane and in muster's check. Muster
writes that `export` to `<data dir>/runs/<card>/env.sh` and passes it as Claude Code's `CLAUDE_ENV_FILE`, which
Claude Code runs before each Bash command. Claude itself is still found on the pane shell's `PATH`, so a
`claude` that the repo's dependencies install cannot replace it. Claude's sign-in is read
from the macOS Keychain, so none of it has to be exported. `env.sh` also sets `TMPDIR` to the run's `cache/tmp`, so a Claude role's commands have a temp folder inside the wall. A Codex role pane also gets `TMPDIR` (the run's `cache/tmp`) and `CODEX_HOME`. `CLAUDE_ENV_FILE` is Claude Code's alone: a Codex role is told to run the worktree's tools by path. A pi or omp role pane gets `TMPDIR`, `MUSTER_EVENTS` and its session's agent directory (`PI_CODING_AGENT_DIR`; omp also `PI_CONFIG_DIR`), and pi `PI_OFFLINE=1` and `PI_SKIP_VERSION_CHECK=1`; it is told to run the worktree's tools by path.

`--role reviewer` is not a launch flag; only a pipeline run starts one. It has the debugger's wall (reads the
worktree and git, writes only its `scratch` and cache folders, no network, no Edit tool) plus loopback: it can
reach every port this machine serves on loopback, also a server running outside the wall. Its model is
`reviewer_model` (default `sonnet`, per repo, see [setup](setup.md#roles)).

`--role planner` is not a launch flag either; a `--design` run starts one. It reads the worktree and git and writes
only `docs/plans/` and its `scratch` and cache folders. It has no network, loopback included. It writes the plan
the design calls for and no code.

What the wall does not cover:

- A role can read the disk outside your home folder and muster's own folders. Anything a coder can read can end up
  in the commit muster pushes.
- Muster publishes every change that `.gitignore` does not cover, except paths that were untracked before the
  agent started and what the verify command left untracked. A file the agent creates and the repo does not ignore is in the pull request.
- A role cannot ask you a question. It writes `BLOCKED.md` (worktree root for a coder, `scratch` for a debugger)
  and stops. A blocked coder's note opens a question with the whole note, which Home or `muster decisions answer`
  answers: your words reach it by its inbox or, for Codex, its own app-server, and `Stop the run` archives it. A debugger's note pages you after ten
  idle minutes with its first line.
- The verify command must finish within 300 seconds. On a timeout muster stops the runtime; a process the command
  left behind may keep running inside the wall.
- Muster commits what was staged before the check. A coder still working while the check runs can make the
  commit differ from what was checked. Review the pull request.
- The push uses HTTPS with the bot's `gh` login. A clone whose `origin` is an SSH URL pushes with your own SSH
  key instead, as an agent's push does. Git LFS is not supported in a role run.
- Removing a finished run's worktree (cleanup) runs git in it with no extra guard: it relies on the wall having
  kept the worktree's `.git` file intact.
- A pi or omp role can read the credential it runs on (the harness needs it in its process) and could write it into a file it commits: a pi or omp login's access token, which expires and cannot be renewed from inside, or an API key; use a scoped key. Its event files are untrusted: muster reads only an event name, a prompt and a session end's reason from them.
- A pi or omp role has a terminal (`allowPty`), and srt opens `/dev/ptmx` and every `/dev/ttys*` for reading and writing with it, so a shut-in pi or omp role could write into another terminal window of yours. Nothing stops that.

#### Pipeline runs

`--bug <file>` starts a run for a bug report. A debugger that is shut in finds the root cause, and one request with the
header `Root cause` shows it to you: it takes `Fix it`, `Record it`, `Dismiss it` or a typed note. `Record it` publishes only selected engine check facts in the run’s issue or a new issue and leaves it open. Diagnosis, commands and scripts stay local. Missing facts say `not observed` or `not captured`. `Dismiss it` posts nothing. Both end without building a fix. `Fix it`, or a note, makes the root cause the design, and the run goes on as `--design` does.

`--issue <n>` ties a run to an open issue; it goes with `--design`, `--plan`, `--bug` or `--role coder`. Every
pull request body of the run ends `Closes #<n>`, so the merge closes the issue. `--branch` may be left out: the
branch is then `<branch_prefix><n>`. The run takes the issue's open "design needed" record when there is one (it is
not open once its run ended or is gone; a record that no run took is open while its file exists); the launch is refused if
that record already has a run, or if another run that is not gone holds the branch. With
`--bug`, the issue's text and comments are quoted to the debugger after the report, read once at launch; no other
start is given issue text.

`--design <file>` takes an approved design (`docs/decisions/<file>.md`) and starts with two steps before the
task loop. `plan`: a walled planner writes `docs/plans/<file>` in the worktree. `plan-review`: one walled reviewer
checks the design, traces state changes and names the setup, action and expected result for missing checks.
The planner puts each check in the relevant task and its verification. Findings that block send the plan back to a new planner, for up to three fix rounds. In a fix
round, the run's `text` in `muster status --json` says, for example, `plan fix round 2 of 3`. After a fix
round, one reviewer rechecks the revised plan, as a task's review does after its fix round (the rule is below).
A plan still failing its third recheck with no p1 open goes on: its open findings are carried to the tasks as notes.
A Skip at that stop carries none of the open findings, but the notes that earlier rechecks left are still handed on. When the
plan holds, muster commits the design and the plan, opens the draft pull request, and the tasks run as with
`--plan`. The notes since the last full review (each p3, and each p2 a recheck passed on) go in one pull request comment, after a recheck or a Skip too. You
approve the design, not the plan. A stuck plan asks once with Retry, Skip and Stop; at the plan review, Skip
accepts the plan as written (the pull request then stays a draft); with no plan yet, Skip ends the run as Stop does, and so does it when the push of the plan or GitHub failed (a publish that muster itself refused, such as a pull request merged by hand, still offers the plan as written). A failed publish of the plan retries once, then asks; Retry does the publish again and starts no agent.

`--plan <file>` takes a plan in forge's format: each `## Task N` has a Model and a Verify command, and a task with
no Verify is refused before the run's id is drawn. Muster's first commit, `plan: <name>`, holds the plan and the design its
header names (the line ``**Design:** `docs/decisions/<file>.md` ``, when that file is in the clone and matches the
base's copy). It pushes and opens the draft pull request before task 1's check has run, and the checklist links each
task to the plan. That commit also holds the design's mockup folder (`docs/decisions/<design>-mockup/`, files named `[a-z0-9-]+.html` or `.md`, at most 12), which the run keeps and places with the design. The launch JSON gains `plan` and `design`, the paths on the branch.
When a `--plan` or `--design` launch (or its `recover`) has worked, muster removes those files from the clone. A file
that git tracks or ignores, or that was edited since, stays. The design's mockup files are removed with the design, and their folder when it is empty. The run's folder keeps a copy, and a run stopped before it
has a pull request says where. A file `.gitignore` covers is
not committed: an ignored plan is not linked, and the Deviations bullets for an ignored design are a pull request
comment. A launch is refused when the plan or the design is on the base with different text. An edit task 1's coder
makes to either file is not in that first commit; it is in task 1's own commit, where its reviewer sees it.
Muster, not an agent, runs the loop (`muster/pipeline.py`). Per task:
a walled coder, muster's check and commit (the first push opens a draft pull request whose body is a checklist), a
walled reviewer and up to three fix rounds. Muster writes the pull request's description again at each task, so a hand edit of it is replaced; put notes in a comment. The first review of a task reads the task's whole diff. A review after a fix round is handed the blocking findings of the review before it as a numbered list and reads only the fix (`git diff <the commit that review read>..HEAD`): it confirms each finding is fixed and reports anything else it finds at its own severity. What a later full sweep of the task would have found is left to the branch review. When a review still reports findings after the third fix round and none is a p1, muster opens one GitHub issue, `[p2] <run title>, task N: findings left at the round limit`, posts its link as a pull request comment, names it in the task's Deviations bullet, quotes its findings to the branch reviewers so they are not reported again, ticks the task and goes on. With a p1 open, or when the issue cannot be opened, it asks you. Then reviewers read the whole branch, one lens each, three at most. A lenses file with one lens gets a second, the first default lens with another name, because a branch review has two or three reviewers.

What blocks depends on the kind of review. `pipeline.BLOCKS` in `engine/muster/pipeline.py` is the one copy of this table:

| Review | Sends the work back on |
|---|---|
| First review of a plan or a task | p1, p2 |
| Recheck after a fix round | an earlier finding not fixed, and a new p1 |
| Branch review | p1 |
| Review after the branch fix | nothing; it only reports |
| A task at its round limit | p1 stops it and asks you; with no p1 its findings go to an issue |
| The reviewer's clean verdict (what merge reads) | no p1 and no p2 |

A recheck reports an earlier finding that is not fixed with the number it was given, and that sends the work back, whatever its severity. A new p1 sends it back too. A new p2 or p3 does not: it is a note. A run that was already in a fix round when this version started has no numbers on its feedback, so its next recheck keeps the old rule once (p1 and p2 block).

A note goes to the next agent that works on the real code, and to that agent's reviewer. A plan's p2 goes to each task's coder and first reviewer, and into the plan review's comment. A task's notes go into the task's comment; a task's p2 goes on to that task's later coders and to the branch reviewers. A brief carries at most 20 of them; the rest are in the pull request's comments. A note is closed when the next reviewer that gets it does not report it again. The clean verdict does not count notes; a branch reviewer that reports one again as a p2 makes the verdict not clean, as any branch p2 does.
Every lens in `docs/review-lenses.md` is read; with more than three, the first three in file order run and the
findings comment names the rest on a line `Lenses not run: <names>`. A repo with no lens file gets correctness,
invariants and simplicity, and simplicity findings rank no higher than p2. The per-task reviewer's default leaves simplicity out, since a p2 there
sends the task back. One fix round follows for p1 findings.
Findings are posted as pull request comments. At the end muster removes the plan from the branch when the branch added
it, and writes one `- T<n> commit <hash> — deviation: … — not fixed: …` bullet per task, plus one for the review's fix
round, under `## Deviations` in the design (as one pull request comment when the run has no design file in the
worktree). It commits only those paths as `Remove the plan; record deviations`, then marks the pull request ready. It gives GitHub a few seconds to show the push before it checks the pull request, and it asks you instead of recording when the plan or the design has changes that are not committed. Skip there ends the run at once, with the pull request as GitHub has it, and the blocked reason says whether it is a draft or ready; it skips no review. After the ready mark, muster reads the pull request back. A pull request that is still a draft or behind is read again at each flush; after 5 flushes muster asks you (`the pull request is not finished`), and Retry reads it again. A GitHub that cannot be asked is a `failing` row, and muster tries again each hour; that is no question. The
run finishes like any build; a coder session stays open so a send-back still works. A run with skipped work does
none of this: its pull request stays a draft with its plan (a run ended by Skip at the last step can have a ready pull request with the plan already removed). It can still be recommended for merge: `muster recommend` accepts that draft, the request says what was skipped and that the plan file is still on the branch (for a run that skipped only its last step, it says to look at the pull request first), and Merge marks the pull request ready before it merges. It cannot be sent back: no agent is left, so its request has no send-back choice and a typed reply is refused (a fresh request follows). Merge waits for GitHub to settle the merge state after the ready mark, and the run is recorded as merged once the pull request is merged. If git or the push fails while muster records this (someone
else pushed to the branch, say), muster asks you instead of retrying on its own.

A stop that is a session's or the network's trouble, not the work's, is retried once before muster asks you: a session
that did not start or ended before its step was done, a reviewer or debugger that left no usable result, and a failed
publish. The retry is what the Retry button does, it is written to the flush log, and a second failure of the same
step in the same task asks you and says the step was already retried. A dialog in a session, a blocked role and the
round limit with a p1 open still ask at once. A session whose turn ended is acted on by the next flush; when its
harness reported no turn end, muster takes it as ended at the second flush that shows it idle, when no tool ran in between: about a
minute after its stop. `muster flush` flushes, waits 30 seconds and flushes again, so a once-a-minute timer checks every half
minute; `muster flush --once` does not. A Claude Code session whose screen shows its own "Waiting for API response · will retry in" line
at two flushes in a row has lost its connection while its multiplexer still shows it working: muster replaces it under the same one-retry rule
(on herdr and herdr-core: the multiplexers muster reads a screen from; measured on herdr-core). A pi or omp session sends a heartbeat every 10 seconds while its model streams or a tool runs; one its multiplexer shows working, with none for a minute, has lost its connection too (measured on omp). A failed publish of the final record is not retried: it asks.

A stuck step (three rounds used, a `BLOCKED.md`, a failure a retry will not fix) opens one request to you with
**Retry**, **Skip** and **Stop the pipeline**. Every stop has a code, and the code with the step decides what Retry and Skip do. `pipeline.STOPS` in `engine/muster/pipeline.py` is the list of codes; the option texts you read come from the same table, so they say what the tap does.

Retry does one of three things:

- Run this step again with a fresh agent.
- Give it one more fix round, with a fresh agent (a task or plan that used its fix rounds).
- Do this step again with the work that is already there. No new agent starts. This is the Retry after a stop that came when the work was done: a failed publish, the last step, a conflict run's push.

Typed text is a retry with that text as a note, and at a step that has an agent it always gets a fresh one (not at the plan review, whose agents only read, and not at the last step, whose standby agent reads no hint). The note is in every later brief of that task until the task ends or is skipped, and its reviewer is told that the note holds where it and the task differ.

Skip does one of five things:

- Leave this task undone and go on to the next one; the pull request stays a draft.
- Leave the rest of the branch review undone and finish; the pull request stays a draft.
- Use the plan as it is and start building it (the plan review); the pull request stays a draft.
- End the run here, with the pull request as it is now (the last step): muster reads it and says whether it is a draft or ready.
- End the run, like Stop, where there is nothing to go on with (no plan, no root cause).

A skipped task or review blocks the run with what was skipped. Answer a stop where you answer any
question (Home, web Home, or `muster decisions`).

### Stopping a run

Home asks for confirmation before Stop. You can also run `muster stop <run>` while a Sandboxed run is launching,
working, asking, or deciding whether to merge. A failed launch that retained a session can also be stopped.

**Stop requested** means the engine saved the request, even if launch still holds the run lock. The CLI reports
`stop: requested` in JSON and returns success for that acknowledgement. **Stopped** means the engine verified closure
of the run's sessions, ended its questions, and confirmed that any open pull request is a draft with auto-merge and
the merge queue cleared. GitHub may complete a merge that was already submitted. In that case the engine reads back
the merge and reports `stop: merged` with the worktree retained.

**Stopping failed** gives the reason and retains any session records the engine still needs. Tap **Retry stop** or run
`muster stop <run>` again to continue from the unfinished check. Orca and older sessions can lack native identity
evidence. If the error asks you to inspect a pane, close the original session and retry so the engine can verify it
is gone.

Stop retains the worktree, commits, and staged, unstaged and untracked changes. Automatic cleanup keeps it until you
explicitly archive the run.

### Archiving a run

Archive normally waits for shutdown to finish. If Stop fails three times in a row because it cannot confirm the
original session's identity, Archive checks again. It refuses a confirmed live session and leaves an unverified
pane and its server alone. Inspect the pane yourself. A failed attempt to close a known session does not count.

For **Full access**, end any open session before archiving. An uncertain session also blocks Archive
(`open-agent`). Archive and the sweep both check for a last-minute merge and wait for any pending release.
If the final pull request check fails, try again later. If **Record it** exhausts its retries, fix the cause
and run `muster recover <run>`. When the worktree is already gone, the sweep marks its sessions ended before
retiring the run. It also finishes an interrupted Archive. A new session in a retained worktree starts a new run.

**An orchestrator that decides for you.** `--mode ask` (the default, and every run before this) starts none. At `auto` the first question about stuck work (a role blocked, a task or the branch still failing after its rounds, a coder that changed nothing, a pull request not finished) starts one more agent, shut in like the others, in its own tab, until the run ends. It is given each question in `<run>/orchestrator/question-<n>.md` and answers in `answer-<n>.json`. Muster checks its choice and, when the mode allows it, answers the request as a tap would, with `by: orchestrator` and its reason in the request's audit trail. You are not asked while it holds a question. You are asked, with its lines above the question, when it chooses "ask", chooses what the mode does not allow, writes a file muster cannot use, does not answer within 10 minutes, shows a dialog in its tab, its session fails twice, or it already answered that step of that task twice. Your own answer wins whenever it comes first. At `yolo` it also answers a plan still failing its review, the root cause (Fix it or Record it; never Dismiss it or Roll back, and never for a release that is not live), and the finished pull request: it merges only when the pull request has checks and every one passed, the branch review was clean at that commit and the change stays inside `merge_paths` when the repo sets them, through the same merge a tap makes; it sends back once per run; a merge is not a release. A session or the network failing twice, a dialog, an unpublished final record, Roll back, Release and Not live stay yours at every mode.

A pipeline run keeps these in `<data dir>/runs/<card>/`: `run.json` (`"pipeline_state"`: the task list, the current step, the
sessions and the open request, with the answer to it: `decision` (its words), `choice` (`retry`, `skip`, `stop`, `fix`, `leave`, `roll-back` or `note`, which the engine reads) and, beside a `note`, `note_by` (`orchestrator` or `human`); `"state"`: the stored run state, with `"problems"` (each row keeps `kind`, `text`, `at` and `key`, the key it is told by, and some keep `what`, which `status` does not print: a `failing` row the outside command or `move`, a `refused` row of a change made outside muster `pull request`); the stored state is the state, and the check tests that the records fit it; `muster recover <card> --state <name>` takes a name the records fit), `"blocked"` (`{"kind", "text"}`: who must act and why; the `blocked` list of status is built from it), `"carried"` (true once the old card file an older muster left for the run has been read into the stored state; a run made since has it from the start), `plan.md` (the plan as given or, for `--design`, as accepted), `design.md` (the design: for `--design`, and for `--plan` when its header names one in the clone), `settings-<n>.json` (the Claude Code settings of
session `n`), `scratch/findings*.json` (what each reviewer wrote last) and `findings.jsonl` (every round's findings, one line a
round: the time, the step, the task and the findings; a finding of a review through lenses keeps its `lens`), `orchestrator/` (its questions and answers) and `orchestrator.jsonl` (one line per answer or hand-up). The answers are posted as one pull request comment when the run ends.

A repo that names a deploy branch has one record, `<data dir>/release/<owner>__<name>.json`. Its keys are `repo`,
`branch` (the deploy branch), `base`, `since` (when the rules were first read), `live` (the last commit checked live),
`standing` (the request for held changes), `moving` (a branch move under way), `deploy` (the last release and how it
ended), `refused` (why the last move was refused) and `changes`, plus `declined` (the commits a Don't release answer
was shown, emptied when the deploy branch changes), and `reverted` and `reverts` after a roll back. Each
change has a `state`: `merged`, `asked`, `held`, `unreleased` (the human tapped Don't release; the next release
carries it), `deploying`, `live`, `released` (no live check), `not-live`, `rolled-back`, `never` (this repo does not
release it) or `closed` (the run ended with nothing merged to release).

### Analysis workspaces

For research that ends in no pull request, the coordinator agent runs
`muster open --cwd <dir> --label "<short label>"`. It opens a herdr workspace that Muster records
and prints `workspace`, `pane` and `terminal` as JSON. No run tracks it. Cleanup closes it after every
pane has been quiet for 30 minutes; closing deletes no file. On Orca, `open` adds the folder to Orca and
opens a terminal titled `muster-…` in it, then prints the same three fields. Run `muster analysis-start <terminal>`
with the returned raw handle to start Claude in its verified empty shell. Closing closes only that terminal;
Orca's CLI cannot remove a folder project, so the folder stays listed in Orca.

## During a run

Each flush checks every Sandboxed run against the table of run states in `engine/muster/states.py` (the only copy). A mismatch that persists past the 120-second settling period gets the run problem `differs`. The check tells the human and stops no work. Run `muster recover <run> --state <name>` to name a state that fits. The next check clears the problem if the records fit again. #389 waits for two weeks of use without a false alarm before any stop behavior is reconsidered. A run that stays in a state past its limit with nobody to act is recorded once, by its key, and the run's row in `muster status --json` shows the line. The pipeline stores a null step when its work ends and uses `deciding-merge` while its own agent decides whether to merge. `finished-skipped` keeps its meaning when a task or review was skipped or the last step was unfinished. After any change to a state or a move, run `bash scripts/test-engine.sh tests/test_state_walk.py -v`: it drives a real run through every move of the table. A Sandboxed run with no stored state gets the run problem `unread`.

### Questions and permission prompts

A Claude Code agent asks with its AskUserQuestion tool, because a plain-text question never reaches the list of requests. A Codex, pi or omp
agent in a terminal has no dialog muster can answer, so it asks by running `hook notification` with the question as a here-document.
Each pane's hooks call `muster hook`: Claude Code's settings file, Codex's `-c hooks.…` flags, or the extension
that pi and omp load. When a dialog waits for you, Muster records a
wait, a decision request, under `<data dir>/decisions/`. Home and web Home show it, and `muster decisions list` lists it.
Answer there or in the pane; the first answer wins.

- **Permission prompts** are decided once each; there is no "allow for the session". An unanswered prompt
  is denied and the agent is told why. A subagent's prompt works the same way and names the subagent;
  while Muster waits, the pane cannot answer it.
- **Full access runs:** `muster hook permission` from a Full access worktree holds the dialog as a request of the run (kind `question` or `permission`) until Home or the pane answers. There is no deny after 10 minutes: the hook waits as long as a question does, then ends with no output. A subagent's prompt is reported, not held.
- **Fail closed:** if anything goes wrong, the hook makes no decision and
  the pane's own dialog decides. Muster never allows anything on error.
- Every request keeps an audit trail of its status changes with times and results.

`<data dir>` is `<home>/data`: `~/.muster/data`, or `$MUSTER_HOME/data`.

### Build review and merge

When the pull request is ready, the run's `text` says "<coordinator> is reviewing PR #<n> · nothing
to decide yet". The coordinator agent reads the diff, the surrounding code, the checks, the agent's review log and
the production note, and records one recommendation: merge, send back, or nothing. It also checks the
pull request's `## Activation` section against the diff and records the checked handoff. You get its full
review, then a request whose summary (at most 900 characters) says what a merge triggers ("Merge
triggers: …") and what is left after it ("After merge: …").

- **Leave PR open** records your choice.
- **Merge** first re-checks that the pull request is still the run's own (same branch, base and
  repository, not a fork or, unless the pipeline finished with skipped work, a draft), that its head is the reviewed commit, and that GitHub reports it
  mergeable (`mergeStateStatus` CLEAN, HAS_HOOKS or UNSTABLE). With `review_rule` set to `on-tap`, a pull request
  that only lacks a required review is approved first ("Approving on the tap" in `setup.md`). Required checks are GitHub's call, so
  without branch protection a red check does not block it. Muster then runs
  `gh pr merge --squash --match-head-commit <sha>` with **your own** `gh` login, not the bot's, and reads
  back MERGED before saying it merged. A merge never implies a deploy: the message says "Not confirmed
  live" (or "Nothing to activate: …"), never that the change is live. The read-back also names the head
  GitHub merged: if a newer commit was pushed and merged elsewhere meanwhile, the message says it was not the
  reviewed commit, and activation follows that head (usually "Not confirmed live, and no reviewed steps").
- **Review feedback…** shows the proposed revision instructions. Send them, add your own words, or start
  your words with `replace:` to replace them. They go to the same agent in the same pane and count as
  sent only once the pane confirms they arrived; a busy or absent agent gets nothing, and you get
  **Retry**.

**Re-review.** After a send-back, the agent pushes a revision (muster reads the pull request's new head).
Once the pull request is clean and non-draft at a new head, the run's `text` says your agent is
reviewing it again, and you get a new recommendation. Buttons on older recommendations answer "stale".
A revision whose own turn end missed this (GitHub can show the old head for a moment after a push) is picked up by a
later flush, once the agent's turn has ended.
So is a push to an ad-hoc run's branch from another checkout: once the agent is not at work, muster moves the run's
worktree forward to the pushed commit. It does not follow a branch whose history was rewritten (a force push), and it
does not overwrite an uncommitted change or an ignored file: it logs the reason and leaves the worktree as it is.
An agent of an ad-hoc run that stays stopped for 10 minutes before its revision is finished is prompted once, with the
reason. If it stops for another 10 minutes, the run shows as waiting for you in Home, web Home and `muster status --json`.

**After the pull request.** When an ad-hoc run's pull request is merged or closed, the wait opened before that ends.

While a Sandboxed pipeline is working, each flush checks its recorded pull request for a merge.
After an hour in that state, it checks every tenth minute. If you merge the pull request on GitHub,
muster closes the step's sessions, ends the pipeline and records the merge for release.

**Merge conflicts.** When a finished run's open pull request conflicts with its base, muster resolves it without being
asked. The flush looks at each such pull request every 5 minutes. It starts a new run with its own id and worktree, where
a shut-in coder resolves the merge and a shut-in reviewer reads the resolution. The repository's `role_prepare` command
runs on the base's files there, not on the conflicted ones. The check is the finished run's own, plus no conflict marker
left; a run with no check command gets only the marker check. After the review, muster pushes one merge commit to the pull
request, shows that it can merge again, and has it reviewed as after any revision. It never merges the pull request
into its base.

The finished run's own worktree is not touched. Muster waits while its agent works, while a send-back is under way, and
while that worktree has changes or commits that are not on the pull request. When anything but a working agent has held a
conflict up for an hour, a wait on the finished run says what. A run that is refused (no `srt`, no push permission)
says so at once. A draft is left alone, and so is a pull request that you chose to leave open at that commit.

A stuck run asks **Retry** or **Stop the pipeline**; it has no Skip, since half a merge is no merge. Stop keeps the conflict run's worktree and leaves the
original pull request as it was. Archive the stopped run to allow muster to try again. When someone pushes, merges
or closes the original pull request meanwhile, or you leave it open, the conflict run ends without a question.
In `run.json`, `lands` names the pull request, its branch, and the two commits merged.

**A merge GitHub cannot judge yet.** When you tap Merge while GitHub is still working out the pull request's merge
state (`UNKNOWN`, most often when nothing has asked about it for a while), muster asks again for a few seconds. If
the state is still unknown, nothing is merged, that request ends as stale, and the same question comes back open: tap it
again.

### Activation after merge

A merge is not activation. Each repository installs or deploys differently, and some steps live outside the
pull request (a setting, a timer script, a service restart). So the work carries a handoff:

1. **No prompt asks the agent for it.** The agent's pull request body may say what a merge triggers, but nothing
   requires a section for it.
2. **The coordinator agent writes it.** It checks the diff, the production note and the repository's docs, and records
   the handoff with `--activation` (`none: <why>` needs a reason; a bare `none:` is refused). A change that needs
   a step outside the pull request with no step in the handoff is incomplete.
3. **Every merge Muster learns of gets it:** your Merge tap, a merge found after a restart, and a merge made on
   GitHub or by hand, which cleanup finds. If a reviewed handoff matches the merged commit, the run's record
   carries it; if none matches, the record says "Not confirmed live, and no reviewed steps" and points to the agent's pull request body. A matching `none` makes no row. One record per merged commit, however often Muster sees the merge.
4. **The run's record is the current record.** The handoff shows as a row under `blocked` whose `card` is
   `<run id>:activation` and whose `run_card` is the run, so `muster decisions list --json` shows everything
   merged but not verified. The run's final status line is history: "✅ PR #9 merged · not confirmed live
   at merge; current state in its Make it live row".
5. **You decide.** Run the steps yourself, or ask the coordinator agent to; that request authorizes only that
   handoff's steps, and it shows a config change as a diff before writing it. When you say it is done, it runs the
   live check and records the result with `muster activated <run> --evidence FILE`, or with `--unverified` when
   you reported it done and it could not check. `muster activated` ends the row. It
   never activates anything on its own.

A repo with [release rules](setup.md#merge-release-and-the-live-check) changes nothing here: the handoff is
unchanged, and a live check does not record it as done.

### Release requests

A repo that names a `deploy_branch` can ask you these. Each is a request, answered where you answer
other questions (Home, web Home, or `muster decisions answer`). The coordinator never answers them. See
[merge, release and the live check](setup.md#merge-release-and-the-live-check) for the rules behind them.

Only one release request is open at a time for a repository and its deploy branch. A newer merge's request lists the
older and held changes. Their requests close as `Out of date`, and a tap on a closed request releases nothing.

| Header | When | Answer | What it does |
|---|---|---|---|
| `Release` | A change merged and `release_rule` is `ask-me` | `Release now` | Fast-forwards the deploy branch to that change's merge commit, releasing everything merged before it. Refused when that commit's CI run failed, was cancelled, still runs or does not exist; while that is so the request's `unready` says it and the button is disabled |
| | | `Don't release` | Releases nothing. The request closes, and no request follows for the changes it lists. A later release carries them. A request made by an older muster shows `Hold for later` instead: its changes join the standing request |
| `Release` | Changes are held, for example after a refused release ("Release what is waiting") | `Release now` | Releases up to the newest change the request names |
| | | `Don't release` | Releases nothing. The request closes and does not come back for those changes. A later release carries them |
| `Root cause` | The debugger found why a release is not live | `Roll back` | The third choice, listed first, while that release can still be rolled back: reverts it, then releases and checks the revert. Nothing is built |
| | | `Fix it`, or a typed note | Plans and builds a fix from the root cause |
| | | `Record it` | Publishes selected engine check facts in an issue; diagnosis and scripts stay local |
| | | `Dismiss it` | Ends there without posting or starting a fix |
| `Not live` | No debugger could start, or it found no cause | `Roll back` | As above. Not offered once a roll back has started |
| | | `Record it` | Publishes selected engine check facts, with explicit unknowns; starts no fix |
| | | `Dismiss it` | Posts nothing. A roll back already started goes on |

A failed publication leaves the answered Not live request pending and the next release pass retries with the original facts and issue target. A stored run ends as `recorded` or `dismissed`. Its later release facts can still change. Full access keeps its release result and gains no stored run state.

## Run ids

Each run's id is drawn by the engine: `t_` and 8 hex characters (`runs.new_id`), under `runs/launch.lock` for a launch and a Full access run and under the tick lock for a label event. An older muster's card files stay under `<data dir>/cards/`, are read once by the carries (`muster/carries.py`), and are written by nothing. Nothing on an old card file tells or asks anyone. What waits on a person is a row in `muster status --json` or `muster decisions list --json`:

- **A wait:** a request of kind `wait`, opened each time the agent waits for you. It is listed as a row of `blocked` whose `card` is the wait's id and whose `run_card` is the run's id.
- **A review that is due:** one per revised pull request head, for the coordinator agent. It is the run's record (`"review_due"`), listed under `reviews`, and it ends when the run is merged or gone, or when a newer commit is reviewed.
- **A launch that failed, or a session that ended without a pull request:** the run is blocked (`"blocked"` in its record), and its row under `blocked` holds the reason.
- **A cleanup warning:** a request of kind `cleanup`; see [cleanup](#cleanup).
- **An activation:** one per merged commit with something left to activate; the handoff is in the run's record (`"activation"`) and shows as a `blocked` row; see
  [activation after merge](#activation-after-merge).
- **A "design needed" issue:** the intake record `needed.json`, listed under `reviews`.

A run whose agent waits for you has a row too: `card` is the id of the wait, `run_card` is the run, and `reason` is what the agent waits for. `muster decisions show <card>` prints the wait, with `opened`: what opened it (`asked`, `pane`, `stalled`, `note`, `idle`, `step`, `build` or `conflicts`). A wait has no answer to send: type in the run's pane, or end the run with `muster archive <run>`.

Nothing pings anyone or wakes an agent: Home, web Home and `muster status --json` show what waits on a person, and the coordinator agent polls them. The coordinator agent never types into a pane on its own, answers the agent, archives a run unless you ask, or
merges; it tells you what happened and recommends. The exceptions are a message you ask it to send to a
running agent, which it delivers once with `muster message`, by the agent's inbox (claude, pi, omp) or its own app-server (codex), and recording an activation (`muster activated`) when you say the
activation is done or ask it to carry it out. Its instructions are the skill `coordinate` and the files beside it (`standard.md`, `design.md`).

## Recovery

If a launch failed ("The coding agent did not start", "did not become ready", "its first prompt may not
have arrived", "The launch was refused"), fix the cause and run `muster recover <run>`.

New Orca Codex launches send a short reference to a private read-only startup.md (or startup-N.md beside settings-N.json), which holds the full frozen envelope. A sandboxed session can read only its own startup file among the private launch records. When the native sender accepts input without confirmed turn start, the original launch can wait for an exact receipt within the remainder of its 30-second submission budget. If delivery is uncertain, recover checks the file digest, original terminal and exact matching prompt receipt before settling it. A changed or missing file refuses recovery. Preserve the original file with its run and inspect the terminal before choosing any explicit resend.

Home uses `muster recover <run> --background` for a run in `launch-failed`: it returns after creating a detached recovery worker. The worker holds the existing launch and tick locks, so another recovery is refused rather than queued. Home shows success or the updated failure from the run record; output is appended to `<data dir>/logs/recover.log`. This option cannot be combined with `--resend`, `--adopt` or `--state`. If intake is busy, try again after it finishes.

- **"May not have arrived":** look at the pane first. Add `--resend` only if the pane shows no brief.
- **A branch with commits ahead of the base, or a worktree Muster did not make:** add `--adopt` to let the
  agent work on it as it is. A reused checkout's existing work is kept.
- **Never relaunch the same work on a new branch.**

The coordinator agent never runs `recover`; it tells you when the retry is yours.

## Cleanup

`muster cleanup` runs every 5 minutes and touches only workspaces Muster recorded: ad-hoc runs and
analysis workspaces. Cleanup never discards anything it has not preserved.

- **Finished work:** a worktree is removed, and its branch kept, once its pull requests are merged and
  every pane has been quiet for 30 minutes (agents idle or done, no job running in a shell). On Orca, quiet is
  judged by agent state, the screen and the processes whose working directory is the checkout. A detached
  terminal keeps the worktree, and so does any shell other than Orca's own terminal shells (your own terminal
  app, for one) or any other process in the checkout.
- **Unsaved work is backed up first:** uncommitted or untracked files, local commits, or a HEAD past the
  merged head. Cleanup writes a git bundle of the history plus a commit of the index, tracked files and
  untracked non-ignored files, verifies it, and saves it under `<data dir>/backups/cleanup/<time>-<name>/`
  with a `manifest.json` holding the `restore` command. Ignored files (`.env`, build output,
  dependencies) are never read or kept. Backups are never deleted automatically.
- **What keeps a worktree:** state a backup cannot capture faithfully (a merge in progress, an
  intent-to-add entry, a nested repository, submodules, index flags hiding edits), an open decision
  request, an undelivered event, or any failed or incomplete check.
- **Work that ended without a merge:** removed under the same checks once the run is gone (archived) and
  no pull request from its branch is open.
- **Retiring runs:** a Sandboxed run whose steps ended and whose worktree is already gone, with no open pull request, is moved to gone. The run's record keeps the reason (`"retired"` in `run.json`). A closed issue retires nothing.

**Warnings that ask you:**

A warning is a request in `requests` (kind `cleanup`). Home shows it as a row "Workspace kept in <repository>". Its choices are "Back up and remove" (the run is archived and its open requests end; when nothing runs in the workspace any more, cleanup backs up the unsaved work and removes it; the branch is kept) and "Keep it" (nothing is removed, and cleanup does not ask about this workspace again while it has unsaved work; new unsaved work after the workspace was clean is a new request).

- *"Workspace kept · unsaved work in <repo>":* unsaved work, no open pull request, and a run that is not live (an active or blocked run is never asked about). Commit, push and
  open a pull request, or answer "Back up and remove". Work that cannot be preserved you resolve first; that warning offers "Keep it" only.
- *"Work finished · workspace kept in <repo>":* a resolved run's worktree is still there a day later. The
  request names the blocker and the safe next step. It offers "Keep it" only.

When you remove the worktree by hand, the next cleanup ends its warning. If the folder that held the worktree
is gone too, or its disk is not mounted, the request stays: answer "Keep it" when you no longer need it.

The coordinator agent never pushes, commits, discards or removes anything for you.

## Prompts

Every instruction Muster gives an agent or a model is a file in [`prompts/`](../../engine/prompts/README.md):

- **Later in a run:** `build-revision.md` (with `build-revision-ad-hoc.md`) and
  `revision-nudge.md`. `launch-envelope.md` wraps the first prompt of every run, and `reused-worktree.md` is
  added when a launch reuses a checkout with work in it.
- **The coordinator agent:** `skills/coordinate/SKILL.md`, with `standard.md` (from `prompts/standards/review.md`) and `design.md` (from `prompts/standards/design.md`) beside it.
- **Roles:** `role-coder.md`, `role-debugger.md`, `role-planner.md` or `role-reviewer.md` follows your brief.

No prompt has an override: change one by editing its file.
[`prompts/README.md`](../../engine/prompts/README.md) lists each file's consumer, placeholders and untrusted text.

## Security and disclosure

- **Shells out to** `gh`, `git`, `herdr`, `orca`, `hc` or `herdr-app`, and `lsof`. **Reads** GitHub issues and timelines, and the production notes.
- **Writes** a run record for each run (its id drawn by the engine), worktrees under `worktrees`, state and per-pane hook settings under
  `<data dir>` (Claude Code's settings file; Codex's hooks are command-line flags and pi and omp load
  `muster/pi_events.ts`, a role a copy of it in its session's folder). Your global agent config is not changed.
- **A Full access run is not sandboxed.** Its agent is interactive and runs as you. Muster gives it no brief and only watches. A Sandboxed run is shut in (see [roles](#roles)).
- **Your review is the control.** It merges on your tap, or by the
  repo's rule when you set one, always as a squash pinned to the reviewed commit with your own `gh` login. It moves
  the deploy branch on your answer or by the repo's rule. It never runs a deploy itself. A roll back's revert pull
  request, which muster makes, is squash-merged pinned to the commit muster pushed. The rules are
  [off by default](setup.md#merge-release-and-the-live-check).
## Decisions

`muster` shows and answers requests from the command line. An agent pane cannot run `answer` or `card`.

- `muster decisions list [--json]` lists the open requests, the work that awaits a review, and the blocked runs, the activations that are not verified and the starts that failed. With `--json` it also prints `problems` (the run problems, as `muster status --json` does) and `waiting` (what Home's notifications tell you of).
  A question the run's orchestrator holds is not shown on any page until it is handed to you. `muster decisions list` and `muster status` show it, marked as with the run's orchestrator, and `muster decisions answer` answers it: the first answer wins, yours included. It is handed to you when the orchestrator has not answered in 10 minutes.
- `muster decisions show <id>` prints one request as JSON. An id is 16 lowercase hex characters.
- `muster decisions answer <id> ...` answers one request:
  - a question: `--choice <label>` once per question (a multi-select takes a JSON array), or `--text <words>` for a
    single question. Write `--text=<words>` when the words start with `-`.
  - a permission prompt: `--allow`, or `--deny [--message <reason>]`. An agent (`MUSTER_PANE` or `MUSTER_RELAY` set) is refused, exit 1.
- `muster card archive <id>` is another name of `muster archive <id>`, which an installed Home sends; there is no other `muster card` verb.

Feedback waits for the original session to become ready. Muster retains the recorded answer across a restart and
cancels waiting delivery when Stop takes effect, the session is replaced, or the revision changes. An unconfirmed
send requires inspecting the original session before sending anything again. A held question's hook can confirm
its output, while the agent's acceptance remains unconfirmed. Approval with changes calls for a revision and fresh
explicit approval before building.

`muster status --json` includes `deliveries` on a run with an answer that is unresolved or failed. Each entry carries
`id`, `phase`, `reason` and `action`. Waiting, sending and uncertain outcomes appear first. The latest failed
outcome for each proposal, pull request or standalone question follows, unless a later answer of that scope was
delivered. A delivered answer has no entry. Home shows these outcomes on the run alongside any new questions.

`list --json` prints one object:

```json
{
  "api": 1,
  "requests": [{"id": "...", "kind": "question|permission|build|feedback", "run_card": "<run>", "run": "...",
                "questions": [], "choices": [], "actions": null, "recommended": null, "card": "...", "tool": null}],
  "reviews": [{"kind": "build|design-needed|start-needed", "run_card": "<run>", "head": "<sha>",
               "card": "<run>", "repo": "owner/name", "issue": 7, "title": "..."}],
  "blocked": [{"card": "...", "title": "...", "block_kind": "...", "reason": "...", "run_card": "<run, for an activation>"}],
  "waiting": [{"id": "...", "kind": "question|permission|wait|merge", "run_card": "<run>", "request": "<id or null>"}]
}
```

A `reviews` entry is work no request covers yet. The calling agent reviews a build and runs `muster recommend`; that opens the request a person answers.
A `design-needed` entry (keys `run_card`, `card`, `repo`, `issue` and `title`; its `card` is the intake record's id, the same as its `run_card`) is a labelled issue that waits for a
design: write it with the human, then `muster launch --design FILE --issue N` on the issue's record, `run_card`. It
leaves the list once a run takes that card.
A `start-needed` entry (keys `run_card`, `card`, `repo`, `issue`, `title` and `reason`) is a labelled issue that no Sandboxed run can take: nothing was started, and `reason` says why. Home and web Home offer "Start it with Full access". The calling agent starts nothing for it. The entry leaves the list when the label is removed, the issue closes, or a Sandboxed run takes the issue.

A build request recommended for merge whose checks did not pass is listed with `recommended` null, and its text says
not to merge it yet and why. The saved recommendation stays: it is listed again once the checks pass or run again.

`answer` exits 0 when it recorded the answer and any action it triggered succeeded. It exits 1 when the request was
already answered or ended, when carrying it out failed, or when an agent in a relay asked to answer a permission prompt, and 2 on a bad argument or inside a muster pane.

Two more commands serve a surface. The JSON from `status`, `decisions list --json`, `plan check --json` and `launch`
carries `"api": 3`.

- `muster status --json` prints every live run and what waits on a person, and changes no request (it saves one file, `runs/<card>/checks.json`, a reviewed pull request's checks reading). The
  top-level keys are `api`, `backend` (`"backend": "files"` is a fixed key kept for older surfaces), `runs`, `requests`,
  `reviews`, `blocked`, `problems`, `releases`, `complete`, `omitted` and `repos`. `repos` lists each repository of the `repos` setting whose clone folder exists and is a git checkout, as `{"repo", "path"}`; a surface uses it to offer those repositories. Status keeps exit 0 and the readable rows when a run cannot be read or projected: `complete` is false and `omitted` lists redacted diagnostics. A missing row in an incomplete response is not proof that no run owns a worktree. A run's keys are `card`, `repo`, `clone`, `branch`,
  `base`, `worktree`, `pane` (the pane of a Sandboxed run's agent, as its multiplexer names it; null for a Full access run), `multiplexer`, `agent`, `locked_in`, `role`, `state`, `text`, `step`, `tasks`, `pr`, `title`,
  `updated_at` (never older than the run's last state move), `activity` (the last 2 hours in 24 buckets of `step` 300 seconds, the last one ending at `end`, in epoch seconds: `tools` counts prompts and tool calls, `failed` the tool calls that failed (Claude only), `waiting` is 1 in the buckets in which the run waited for the person (a question or permission that was open, until the session's next event or the answer that Home gave to a Codex approval; or, for a Full access run, a turn that ended with no helper and no background command running, until the next prompt, the session's end, or the sweep that marked a killed session gone), `commits` counts the commits of the run's branch that its base on origin does not have, by committer date: after a rebase every commit of the branch can fall in one bucket. All come from the hook events in `runs/<card>/prompt-seen.jsonl`, of which status reads the last 256 KiB, except the commits, which come from one `git log` in the run's clone, read only while the worktree is the run's own. What cannot be read counts as zero), `release`, `run_state` (the run's state from `engine/muster/states.py`; null when no state fits; a Full access run prints the states of `track.ROWS`, below) and `problem` (one line, or null), `actor` (who must act now: `human`, `agent`, `session`, `coordinator`, `engine`, `cleanup`, `nobody` (the work is not over and no one acts now) or null; `human` is the only value that waits on the person) and `why` (one short line for the state and the actor; at `recommended` it ends with the same check words as `text`: ` · checks running` or the failed check, plus `(read HH:MM)` when the reading is 10 minutes old or more; null when the state table does not cover the run) and `kind` (`full-access`, `sandboxed`, or null for an old record with no `role`) and `approve` (null, or `{"text", "id"}` when a Codex agent of a Full access run with its own app-server asks to run a command, which `muster approve` answers through that server; `text` is the tool and its whole command, redacted for display; an active Codex approval without an eligible target says “Answer in terminal” alongside its preview; `id` names that exact command and goes back as `--expect`; Home shows Allow and Deny when it is set) and `reply` (true when `muster reply` would send now, otherwise false; Home shows Reply when it is true). A Full access run whose Reply target has an unheld, nonblocking question can also carry `ask` with `id` and `questions` (each has `text` and an array of string `options`). The id binds the session, question occurrence and displayed content. Then come `problems`, then `worktree_own` (the last key: true when the run's recorded `worktree` exists and its git dir's mark names this run's id, either the launch's `muster-launch-owner.json` or the Full access run's verified Git identity. Otherwise it is false. Each Git read takes at most 5 s. Home lets a run with a `run_state`, and the merged pull request matched to that run, claim a worktree only when it is true; a status with no `worktree_own` key keeps Home's earlier rules).

  On a Full access run, the same session decides the row, agent, report's last session state and age. The first open question wins, then the most recent work under 15 minutes old, then a session wrapping up, then the most recently seen session still present if the newest has gone. A background command can keep a stopped session active while a merge is stuck. A chat pinned to one session still uses that session. Age starts at the later of the deciding session's event and dialog closure. With no session it starts at the modification of `run.json`. The run file, last state move and live check can each advance `updated_at`. When the last `muster flush` was at least five minutes ago, `text` and `why` include the minutes since that check. A missing flush lock gives no warning.

  Once Git confirms removal the row shows the release or merge, otherwise `ended` (null). For other Full access runs the first matching row wins. A live session's `asking` (human) or `working` (session) comes first, even during release or when Git cannot verify the worktree. Both `why` and `text` name a merged or closed PR alongside the activity. Next come a release or merge (below), `unavailable` (human, restore the worktree or archive the run), `unknown` (nobody, Git timed out), `wrapping` (nobody; a live session's turn ended and its helpers still run, as Claude Code's `background_tasks` said at the Stop, for at most an hour, or its background commands do and the row would else be `waiting` or `ended-session`, for the same hour, or GitHub was not read or tried since the Stop, for at most 15 minutes; `reply` is true), off its branch (the worktree has a detached `HEAD` or another branch checked out: a session that worked last reads `idle` or `quiet` as below, one whose agent went away `ended-session`, any other `waiting` (human; the `why` names what is checked out); `reply` is false and `reply_why` says why, also at the states above), `ready` (human while a tap on its Merge request can work; nobody while that request is unready and not stuck, or is not made yet; `reply` is true at `ready`); a ready pull request whose request is stuck reads `waiting` (human; its `why` is `PR #n cannot merge: <why>`), `ended-session` (human; the newest session's agent went away, and no other session is still there), `idle` (nobody; the deciding session is a day old or more), `quiet` (nobody; the deciding session was working and went quiet), `waiting` (human; the agent stopped). A merged pull request reads by its release, as a Sandboxed run's does: `merged` (human while a Release request of it is open and its `Release now` can be tapped or is stuck; nobody while the release pass still has to take up the change or every Release request waits for CI; otherwise the human handles the worktree, including when the change is held), `not-released` (null), `releasing` (engine), `live` (cleanup; also a release with no live check), `not-live` (human until it is answered, then null). In a repository with no `deploy_branch` it stays `merged` (human). A Full access run also reports `worktree_presence`, including while its row describes a release. `available` means the Git link and nonce match, whatever branch the worktree has checked out (a detached `HEAD` too). `removed` means the directory is missing and a complete native Git registry read confirms that its path is unregistered. A verified new worktree at the same path also proves removal if Git no longer holds the original worktree. `unknown` means Git timed out. Muster retries on the next check and the unknown row offers no Archive. Reply and approval require `available`. `unavailable` covers a registered missing path, unreadable evidence, or an unverified replacement directory. The run and its branch stay reserved indefinitely while unavailable. Restore the original folder or mount to resume that run, or explicitly archive it to end the run and its local questions while retaining its worktree. A directory with a stale Git registration remains unavailable until that registration is removed or the run is archived. Already pending release requests keep their existing rules. After proven removal, a run stays until any unsettled release is resolved. Muster checks GitHub once more before retirement even in repositories without releases. A request belongs to the run whose `card` equals the request's `run_card`.
  `release` is null, or `branch`, `sha`, `state`, `deploy` (the deploy run's URL) and `live_at` for a merged change in
  a repo that names a deploy branch. Such a run adds the `state` values `held`, `deploying`, `live`, `not-live` and
  `rolled-back`; one released with no live check reads `finished`. A request carries `release` too: `ask`, `repo`,
  `branch`, `sha` and `changes`, or null. A request also carries `unready` (between `card` and `tool`): null, or `{label, why, stuck}` while a tap on the choice `label` cannot work now: `why` is one line, and `stuck` is true when nothing but a person or an agent changes it. While it is set, `recommended` is null, the first question's text says why, and `muster decisions answer` refuses that choice (and a note equal to its label) with `Not now: <why>` (exit 1; the request stays open). A Merge request is unready on a merge state its tap refuses, and for a Full access run also while its checks have not passed or its agent works on it. A Release request's `Release now` is unready until CI passed on its commit. A request also carries `checks`, between `tool` and `release`: null, or `head`, `result` (`passed`, `running`, or the sentence for the failure) and `at` (seconds) for a reviewed pull request's checks. The reading is kept in `runs/<card>/checks.json`, read by the sweep each minute or by `status` when none or an old one is saved. That file also keeps `verdict` (`green`, `wait` or `no`), `failed` (the name of the check that did not pass, or null), `state` (GitHub's merge state) and `waiting`; a reading that waits is read again after 60 s: the engine reads those, and `status` does not print them.
  A bug run adds the `step` values `debug`, `root-cause` and `left`. A run adds the `step` value `build` (at yolo, the run's orchestrator reviews the finished pull request).
- `muster plan check <file> [--json]` exits 0 when the plan is valid, 1 when it is refused, and 2 when the file
  could not be read. It also refuses what stopped earlier runs: a Verify with a `-k` filter, a Verify that runs a
  whole suite with no test file named, and a `mktemp` with no template anywhere in the plan.


## Forge Assistant

Home's Assistant opens a general conversation. A Sandboxed run's Chat opens a conversation for that run. Each conversation resumes its own native session and has the access selected in Settings.

A conversation keeps the tools it started with until it ends: after 15 idle minutes (an open offer of a start keeps the conversation up), or at `forge restart` or `forge restart relay` when it is idle. Its next message opens it again with the installed tools.

- **Forge runs** reads connected run records. Ask to contact a worker in either chat. General chat can look up the run from your description. The run chat uses its own worker. Review the destination and message, then tap Send or Cancel. The assistant reports acceptance, refusal or uncertainty.
- **Start work** needs **Forge runs** access. Ask in either chat. The assistant proposes the repository, run type and brief. Select any files to share, then tap Start. Typing a command only sends a message.
- **GitHub** reads issues, pull requests, patches and checks in connected repositories. A run conversation reads GitHub evidence in its own repository.
- **Local tests** runs the requested command in a sandboxed copy of the committed repository with a fresh home and network access disabled. Uncommitted files, installed dependencies outside that snapshot and private logins are unavailable to the command.
- **Browser** uses a temporary Chrome or Chromium profile. A committed HTML page can load its committed assets through a local proxy for the snapshot. A public HTTPS page also requires **Public web** access and is rendered as an offline capture, with external assets reported as skipped.
- **Public web** searches public results or reads a public HTTPS page. If a page redirects, supply its final HTTPS URL.

The engine sweep wakes the run's chat for a due build review when Forge runs and GitHub access are enabled. A due review waits while the chat is busy. Its recommendation goes through Forge's ordinary decision and merge rules, tied to the exact pull request, commit and review cycle. If the review fails, its reason remains visible and the same review stays due. To try it again, tap Retry review in the idle run chat. The button applies only to the failure shown.
