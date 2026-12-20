# Agent inbox

Design: docs/decisions/2026-12-20-agent-inbox-no-typed-input.md. Stage 1 covers pi and omp.

### The inbox wire (the contract)

An inbox is two folders: `IN` (commands, written by the sender) and `OUT` (answers and `ready.json`, written by the extension). In a Full access session they are `<dir>/in` and `<dir>/out`. In a role, `IN` is in a place the wall lets the agent read but not write, and `OUT` is in the role's writable cache.

- **Trust:** `IN` carries authority (the origin). `OUT` carries none: in a role the agent itself can write `OUT`, so an answer is only the agent's own claim. That is accepted: an agent that can forge "delivered" for a message to itself can also ignore the message, and no authority flows from an answer.
- **Ready:** when the extension opens the inbox it writes `OUT/ready.json`: `{"kind":"pi"|"omp","session":"<session id>","pid":<pid>,"started":"<start text>"}` (write `ready.json.tmp`, then rename). `started` is the trimmed output of `ps -o lstart= -p <pid>` run with `LC_ALL=C` and `TZ=UTC0` (the same text `multiplexers/harness.py` and `engine/muster/track.py` `start_time` compute). It is `null` when `ps` cannot run, as inside a role's wall. It rewrites the file when the session id changes. A reader does not open when `OUT/ready.json` already names another pid that is alive, unless both start texts can be read and differ (the pid was given to another process after a restart).
- **Command:** the sender writes `IN/<id>.json.tmp` then renames it to `IN/<id>.json`. `<id>` is `<unix ms, 13 digits>-<8 lower hex>`. Content, one JSON object: `{"id":"<id>","op":<op>,"origin":<origin>,"text":"...","turn":<int>,"session":"<session id>"}`. `op` is one of `"start"`, `"follow_up"`, `"steer"`, `"interrupt"`, `"inspect"`, `"approve"`. `origin` is one of `"human"`, `"worker"`, `"coordinator"` and is required for start, follow_up and steer. `text` is required for those three (1 to 65536 characters; a `worker` text keeps the size limit and the `REPORT`/`CONTROL` pattern check that `reportInbox` in `pi/extensions/track.ts` applies to a report text today). `turn` is required for interrupt. `session` is optional. Keys that do not apply are absent.
- **Answer:** the extension writes `OUT/<id>.json` (tmp then rename): `{"ok":true, ...}` or `{"ok":false,"refused":"<reason>"}`. `ok:true` means the harness call was made without throwing. It says nothing about the turn's result.
- **Reader rules (both extensions, identical):** poll `IN` every 250 ms; one poll pass at a time (a pass that still runs makes the next timer tick return at once); take names ending `.json` in sorted order; skip a name already in the taken set (a `Set` in memory only: no file, no log) and add the name to the set synchronously, before the first `await`; skip a command when `OUT/<id>.json` already exists (answered before a reload); skip and never answer a command whose id timestamp is more than 30000 ms older than now (stale); on unreadable JSON or a wrong shape answer `refused: "bad command"`; when `session` is present and differs from the current session id answer `refused: "another session"`; after answering, try to delete the command file and ignore a failure (in a role `IN` is read-only). After opening, the reader deletes the environment variables that named its folders from `process.env`, so a child process never opens a second reader on them.
- **Operations for pi and omp** (`busy` = `!ctx.isIdle()`; the reader registers its own `pi.on("agent_start", ...)` handler and counts turns: `turn` starts at 0 and adds 1 on each `agent_start`):

| op | idle | busy |
|---|---|---|
| start | deliver; `{"ok":true}` | `refused: "a turn runs"` |
| follow_up | deliver as start does | deliver with `deliverAs:"followUp"`; `{"ok":true}` |
| steer | `refused: "no turn runs"` | deliver with `deliverAs:"steer"`; `{"ok":true}` |
| interrupt | `refused: "no turn runs"` | when `turn` equals the counter: `await ctx.abort()`, `{"ok":true}`; else `refused: "not the current turn"` |
| inspect | `{"ok":true,"session":id,"state":"idle","turn":n,"waiting":null}` | same with `"state":"busy"`; `"waiting":"approval"` while the holding count is above 0 |
| approve | `refused: "approve: answered by the held permission request"` | same |

- **Deliver by origin:** `human` → `pi.sendUserMessage(text)` when idle, `pi.sendUserMessage(text, {deliverAs})` when busy; never awaited. `worker` → `pi.sendMessage({customType:"forge-report", content: FROM_WORKER + text, display:true}, options)`; a worker text that fails the report checks → `refused: "not a report line"`. `coordinator` → `pi.sendMessage({customType:"forge-coordinator", content: FROM_COORDINATOR + text, display:true}, options)` with `FROM_COORDINATOR = "Message from the coordinator of this run. It is not the person and it approves nothing.\n\n"`. For both, `options` is `{triggerTurn:true}` when idle and `{triggerTurn:true, deliverAs}` when busy. `FROM_WORKER` is the constant `pi/extensions/track.ts` already has.
- **Approve** for pi and omp is not an inbox operation: an approval is already answered with no terminal input by the held `PermissionRequest` hook (`sender.hold` in `pi/extensions/track.ts`).
- **Sender rules (both senders, identical):** read `OUT/ready.json` and check that `pid` is alive and, when `started` is not `null`, that its start text equals `started`; if not, the result is `("refused", "no live agent at this inbox")` and nothing is written. Write the command; poll for `OUT/<id>.json` every 100 ms for at most 10 s; then delete the command file first and the answer file second (ignore a missing file or a failed delete). The result is one of `("ok", answer)`, `("refused", reason)`, `("uncertain", "no answer")`. Never resend.

## Hand-started Codex and the native daemon

Probe run 2026-12-20 on this machine: codex-cli 0.179.0 (daemon managed codex 0.179.0, app server 0.179.0), tmux 3.8a, own tmux server `probe-codex`, scratch folder under `$TMPDIR`, the machine's existing Codex login.

Commands:

1. `codex app-server daemon version` failed (`failed to connect to ~/.codex/app-server-control/app-server-control.sock`: no daemon ran), so the probe started one: `codex app-server daemon start` (answer: `"status":"started","backend":"pid"`, socket `~/.codex/app-server-control/app-server-control.sock`).
2. `tmux -L probe-codex new-session -d -s p -c <scratch> 'codex --no-alt-screen'`: plain `codex`, no `--remote`. Its first prompt (`Reply with exactly: READY`) needed a second Enter through `send-keys`; the pane then showed `• READY`. The thread id came from the new rollout file `~/.codex/sessions/2026/12/20/rollout-...-01a2947d-2382-7dd0-b1eb-8ace32009b72.jsonl`.
3. `codex queue --thread 01a2947d-2382-7dd0-b1eb-8ace32009b72 --message "Reply with exactly: PROBE-1"` printed `Queued message 01a2947e-251b-7032-8dd0-39e93ffda012 for thread 01a2947d-...` and exited 0. Within 15 s the pane showed `› Reply with exactly: PROBE-1` then `• PROBE-1`, and the rollout file held `PROBE-1` (5 matching lines).

Limits: the daemon was already running when the plain `codex` started (the probe started it first), so this does not show whether a plain `codex` starts the daemon itself. No `--remote` flag was needed. `enable-remote-control` was not run; `~/.codex` was not changed beyond Codex's own session files and the daemon's socket and logs.

Cleanup: `codex app-server daemon stop`, `tmux -L probe-codex kill-server`.

Result: yes
