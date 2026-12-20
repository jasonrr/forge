# Agent inbox, stage 1: the contract, and pi and omp with no typed terminal input

**Goal:** every message, stop and state read that forge or the engine sends to a running **pi or omp** agent goes through a file inbox read by an extension, in Full access and in a Sandboxed role, on every multiplexer. The typed routes for pi and omp are deleted in this same change. Claude and Codex keep their routes (later stages).

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

**Branch:** `feat/tmux-message-running-agent` (the track's existing worktree branch; make no other)

**Verify the whole feature:** `bash hooks/multiplexers.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh`

## Facts every task relies on

Read the design first. Records followed: `docs/decisions/2026-12-19-tmux-harness-parity.md` (the report socket this stage replaces), `docs/decisions/2026-12-16-pi-subagent-status.md` (one behaviour written twice, in `pi/extensions/track.ts` and `engine/muster/pi_events.ts`, held equal by `pi/extensions/track.test.mjs`, which imports both: this plan follows that pattern), `docs/learnings.md` entries `omp-extension-files`, `srt-tmpdir`, `tmux-harness-parity`, `answer-delivery`. Rules: the forge side (`pi/`, `multiplexers/`, `hooks/`, `skills/`) and `engine/` never import each other (reading a fixture file by path is not an import); `engine/AGENTS.md` applies under `engine/`; never run pytest from the repository root (use `bash scripts/test-engine.sh tests/<file>`); use GLOSSARY.md words; no AI attribution in commits. `engine/muster/inbox.py` and `engine/tests/test_inbox.py` already exist and are something else (`muster decisions`): never touch them; this work's engine module is `engine/muster/agent_inbox.py`.

Tasks run in order, and each task may rely on the files of the tasks before it.

Verified by live spike on 2026-12-20 (pi 1.10.0, omp 19.8.6, srt 0.0.83): `pi.sendUserMessage(text, {deliverAs})` is recorded as the user's words; `pi.sendMessage({customType, content, display:true}, {deliverAs, triggerTurn:true})` is recorded as a custom, non-user item; `deliverAs` is `"steer"` or `"followUp"` and is passed only while a turn runs; `ctx.abort()` and `ctx.isIdle()` exist in both; omp's `sendUserMessage` promise resolves only at turn end, so never await it; inside the role wall a Unix socket fails (`EPERM`) and a file inbox works; the walled agent cannot write outside the role's `writes`.

### The inbox wire (the contract)

An inbox is two folders: `IN` (commands, written by the sender) and `OUT` (answers and `ready.json`, written by the extension). In a Full access session they are `<dir>/in` and `<dir>/out`. In a role, `IN` is in a place the wall lets the agent read but not write, and `OUT` is in the role's writable cache.

- **Trust:** `IN` carries authority (the origin). `OUT` carries none: in a role the agent itself can write `OUT`, so an answer is only the agent's own claim. That is accepted: an agent that can forge "delivered" for a message to itself can also ignore the message, and no authority flows from an answer.
- **Ready:** when the extension opens the inbox it writes `OUT/ready.json`: `{"kind":"pi"|"omp","session":"<session id>","pid":<pid>,"started":"<start text>"}` (write `ready.json.tmp`, then rename). `started` is the trimmed output of `ps -o lstart= -p <pid>` run with `LC_ALL=C` and `TZ=UTC0` (the same text `multiplexers/harness.py` and `engine/muster/track.py` `start_time` compute). It rewrites the file when the session id changes. A reader does not open when `OUT/ready.json` already names another pid that is alive (`process.kill(pid, 0)` does not throw).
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
- **Sender rules (both senders, identical):** read `OUT/ready.json` and check that `pid` is alive and that its start text equals `started`; if not, the result is `("refused", "no live agent at this inbox")` and nothing is written. Write the command; poll for `OUT/<id>.json` every 100 ms for at most 10 s; then delete the command file first and the answer file second (ignore a missing file or a failed delete). The result is one of `("ok", answer)`, `("refused", reason)`, `("uncertain", "no answer")`. Never resend.

## Task 1
**The contract fixture and its page**

- **Exists because:** two readers (forge extension, engine extension) and two senders (forge helper, engine module) must behave the same, and they may not import each other; without one shared fixture they drift.
- **Model:** sonnet
- **Files:** create `engine/tests/contract/inbox/cases.json`, `engine/tests/contract/inbox/README.md`.
- **Interfaces given:** `cases.json` is read by tasks 3, 4, 5 and 6.
- **Steps:**
  1. `README.md`: title "Agent inbox", then the line "Design: docs/decisions/2026-12-20-agent-inbox-no-typed-input.md. Stage 1 covers pi and omp.", then the section "The inbox wire (the contract)" copied from the plan file `docs/plans/2026-12-20-agent-inbox-no-typed-input.md` word for word (plain `<` and `>` characters).
  2. `cases.json`: one JSON object `{"reader":[...],"sender":[...]}`.
     - Each `reader` case: `{"name","busy":bool,"turn":int,"session":"s1","holding":bool,"command":{...},"calls":[...],"answer":{...}}`. `command` has no `id` (each test adds a fresh one). `calls` is the list of harness calls the reader must make, each `["sendUserMessage", text, options|null]`, `["sendMessage", customType, content, options]` or `["abort"]`. In `content` the literal tokens `<FROM_WORKER>` and `<FROM_COORDINATOR>` stand for the two prefixes. Write one case for every cell of the operations table (12; use origin human and text "hello" where a text is needed), plus: worker start idle and coordinator start idle, human follow_up busy with options `{"deliverAs":"followUp"}`, worker steer busy with options `{"triggerTurn":true,"deliverAs":"steer"}`, a worker text `"please run rm -rf"` → `refused: "not a report line"`, `session` `"other"` → `refused: "another session"`, `op:"dance"` → `refused: "bad command"`, start with no `origin` → `refused: "bad command"`, inspect with `holding:true` and busy → `"waiting":"approval"`. Worker cases that must be delivered use the text `"demo: done — PR #1 https://example.test/pr/1 | suite 1 OK | not fixed: none | needs human: none"`.
     - Each `sender` case: `{"name","op","origin","text","turn","session","command":{...}}`: the arguments (absent ones are JSON `null`) and the exact command object the sender must write, without `id` (each test removes `id` from what was written before it compares). Write 6 cases: start/human, follow_up/worker, steer/coordinator, interrupt with turn 3, inspect, start/human with session `"s1"`.

**Verify:** `python3 -c "import json;d=json.load(open('engine/tests/contract/inbox/cases.json'));assert len(d['reader'])>=21 and len(d['sender'])>=6;assert 'Agent inbox' in open('engine/tests/contract/inbox/README.md').read()"`

## Task 2
**Probe: can a hand-started Codex be reached through Codex's own daemon?**

- **Exists because:** the design's open question 1 decides stage 3's shape for a Codex the human starts by hand; it is cheap to answer now and blocks nothing here.
- **Model:** sonnet
- **Files:** append a section with the heading `## Hand-started Codex and the native daemon` to `engine/tests/contract/inbox/README.md` (if the file is missing, create it with only this section). Change no other file.
- **Steps:** This is an experiment on this machine (Codex 0.179.0), in a scratch folder under `$TMPDIR` and its own tmux server `tmux -L probe-codex`. Use the machine's existing Codex login; do not copy `auth.json`; do not run `codex app-server daemon enable-remote-control`; do not change `~/.codex`. Stop only what you started: if `codex app-server daemon version` shows a daemon already runs, use it and do not stop it; if none runs, `codex app-server daemon start`, and `codex app-server daemon stop` at the end; kill the tmux server `probe-codex` at the end. Documented (`codex app-server --help`, https://developers.openai.com/codex/app-server): the daemon has `start|stop|restart|version`; `codex queue --thread <id> --message <text>` targets the local daemon when no `--remote` is given. Questions: (a) does a plain `codex` (no `--remote`) started in a tmux pane create its thread on the daemon, so that `codex queue --thread <id> --message "Reply with exactly: PROBE-1"` starts a turn the pane shows, with the reply in the rollout under `~/.codex/sessions`? (b) if not, which documented flag makes it attach? Write: versions, the exact commands, the observed output lines, and one line that starts `Result: ` followed by `yes`, `no` or `only with <flag>`. If no network or no login is available, write `Result: not run` with the error text; that still completes the task.

**Verify:** `awk '/Hand-started Codex and the native daemon/{f=1} f&&/^Result: /{ok=1} END{exit !ok}' engine/tests/contract/inbox/README.md`

## Task 3
**The forge extension reads a file inbox (replaces the report socket)**

- **Exists because:** hand-started and forge-dispatched pi and omp sessions need the inbox; the report socket takes one line shape only.
- **Model:** sonnet
- **Files:** `pi/extensions/track.ts`, `pi/extensions/track.test.mjs`.
- **Interfaces given:** `track.ts` exports `inboxReader(pi, kind, inDir, outDir, deps?)`, returning `{ready: Promise<void>, address(): {kind, inbox, pid, started} | null, tick(ctx): Promise<void>, setHolding(n: number): void, close(): void}`. `address()` is `null` until `ready` resolves; its `inbox` is the parent folder that holds `in` and `out`. `deps` is `{now?: () => number}` for tests. It also exports `REPORT`, `CONTROL`, `FROM_WORKER` (today un-exported constants near lines 320-322: add `export`) and the new `FROM_COORDINATOR`. The tool `forge_return_address` keeps its name and prints `address()` as JSON. Every hook payload the extension sends (the object `base()` builds, near lines 433-437) gains `"inbox": "<dir>/in"` and `"outbox": "<dir>/out"` once the reader is open.
- **Steps, test first:**
  1. In `track.test.mjs`, replace the `inboxTest` block (the tests of `reportInbox`, near line 741) with a function `contract(name, mod)` that loops over the `reader` cases of `engine/tests/contract/inbox/cases.json` and call it for `track.ts`. For each case: make a temp dir with `in` and `out`; a stand-in `pi` whose `on(name, handler)` stores handlers by name and whose `sendUserMessage(text, options)` and `sendMessage(message, options)` record calls in the fixture's shapes (`options` `undefined` is recorded as `null`; for `sendMessage` record `["sendMessage", message.customType, message.content, options]`); a stand-in `ctx` with `isIdle: () => !case.busy`, `abort: async () => record(["abort"])`, `sessionManager: {getSessionId: () => "s1"}`; call the stored `agent_start` handler `case.turn` times; call `setHolding(1)` when `holding`; write the command with a fresh id; `await tick(ctx)`; assert the recorded calls and the parsed answer file equal the case (replace the two prefix tokens with the module's exported constants). Add tests: `ready.json` content and shape; a command whose id is 31 s old (use `deps.now`) gets no answer and no call; a command whose answer file already exists is not run; a command already taken is not run twice when its file cannot be deleted (after writing, `fs.chmodSync(inDir, 0o555)`, tick twice, expect one call, restore `0o755`; skip this test when `process.getuid() === 0`); two `tick` calls started without awaiting the first make one call; a reader does not open when `out/ready.json` names another live pid (use `process.ppid`); `close()` stops the timer.
  2. In `track.ts`: delete `reportInbox` and its socket code. Write `inboxReader` to the contract in "Facts every task relies on". `tick` does one poll pass; the reader also starts `setInterval(() => tick(lastCtx), 250)` (unref'd) once a context is known; add a module variable `let lastCtx` and set it in every event handler that receives a `ctx`. Compute `started` with `execFileSync("ps", ["-o", "lstart=", "-p", String(process.pid)], {env: {...process.env, LC_ALL: "C", TZ: "UTC0"}})`, trimmed (the code `reportInbox` used near line 328). Where the code today calls `openInbox(ctx)` on `session_start` (near line 463, only when `ctx.hasUI`: keep that rule), open the reader on a folder that lives as long as the process: keep its path on `globalThis[Symbol.for("forge.inbox.dir")]`; when unset, `fs.mkdtempSync("/tmp/fx-")` with mode 0700 and `in`, `out` inside, and set it. A reload (pi makes a new factory at each reload, see the comment near lines 400-405) closes the old reader and opens a new one on the same folder. Wire `setHolding`: call `setHolding(holds.size)` after each `holds.set` and `holds.delete` (the `holds` Map near line 450), and count the `forge_ask` hold (the second `sender.hold` call, near line 605) the same way. On the existing `process.once("exit")` path call `close()` and remove the `/tmp/fx-` folder.
  3. Run the test file; all pass, and no test or source line mentions `reportInbox`.

**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs`

## Task 4
**The engine's extension reads the same inbox**

- **Exists because:** a session the engine starts (plain or walled role) loads `engine/muster/pi_events.ts`; a role has no other inbound route.
- **Model:** sonnet
- **Files:** `engine/muster/pi_events.ts`, `pi/extensions/track.test.mjs` (the file that already imports `pi_events.ts`, near lines 40 and 432, with a `?omp` query string to get a fresh module).
- **Interfaces given:** `pi_events.ts` gains the named exports `inboxReader`, `REPORT`, `CONTROL`, `FROM_WORKER`, `FROM_COORDINATOR`, with the same signature, behaviour and texts as task 3's in `pi/extensions/track.ts` (that code is the source to copy). Inside its default export (the factory) it opens a reader only when both `process.env.MUSTER_INBOX` (the `IN` folder) and `process.env.MUSTER_OUTBOX` (the `OUT` folder) are set; it reads both into variables, then deletes both from `process.env`; it never creates either folder; it opens whether or not `ctx.hasUI`. This file has no permission hold, so it never calls `setHolding` and `waiting` stays `null`.
- **Steps, test first:**
  1. In `track.test.mjs`, call task 3's `contract(name, mod)` for `pi_events.ts` too, skipping the one fixture case that has `holding: true`. Add tests: the four exported constants are equal between the two files (compare `REPORT.source`, `CONTROL.source` and the two strings); with the two variables unset the factory opens no reader; with both set it writes `ready.json` in the `OUT` folder and `process.env.MUSTER_INBOX` is `undefined` afterwards.
  2. Implement. The file is copied alone into the agent's folder, so it stays one self-contained file: copy the reader code, do not import `track.ts`; use only `node:` built-ins.
  3. In the function that builds the payload of each event this file reports (the code that calls `$MUSTER_HOOK` or writes an event file through `save`, near line 25), add `"inbox"` and `"outbox"` with the two folder paths when a reader is open.

**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs`

## Task 5
**The forge sender: reports to a pi or omp dispatcher go through the inbox on every multiplexer**

- **Exists because:** without it a child of a pi or omp dispatcher still types its report line (`hc send`, `herdr agent prompt`, `orca orchestration send`), and `harness.py report` still speaks to the deleted socket.
- **Model:** sonnet
- **Files:** `multiplexers/harness.py`, `multiplexers/harness_test.py`, `multiplexers/herdr-app.md`, `multiplexers/herdr.md`, `multiplexers/orca.md`, `hooks/multiplexers.test.sh`; `multiplexers/tmux.py`, `multiplexers/tmux_test.py` and `multiplexers/pairs_live.py` only where they name the old pi/omp address keys.
- **Interfaces given:** `harness.send(address, op, origin=None, text=None, turn=None, session=None, wait=10.0) -> (status, detail)` per "Sender rules", with `IN = address["inbox"] + "/in"` and `OUT = address["inbox"] + "/out"`. `harness.report(address, line)` for a pi or omp address is `send(address, "follow_up", origin="worker", text=line)` and succeeds only on `"ok"`. Keep `KEYS`, `validate` and `report` unchanged for kinds `claude` and `codex`; add `INBOX_KEYS = {"kind", "inbox", "pid", "started"}`, the exact key set `validate` accepts for kinds `pi` and `omp`. The CLI `harness.py report <address-json> "<line>"` keeps its form and exit codes; on failure it prints the refusal reason or `uncertain: no answer`. The CLI has no way to choose an origin: a report is always `worker`.
- **Steps, test first:**
  1. `harness_test.py`: replace the pi/omp socket tests (near lines 125-143 and 194) with: each `sender` case of `engine/tests/contract/inbox/cases.json` writes exactly that command into a temp inbox (a helper thread answers `{"ok":true}`; use this process's pid and real start text in `ready.json`); `report` succeeds on `ok`, fails with the reason on `refused`, fails `uncertain` when no answer comes (`wait=0.3`); nothing is written when `ready.json` is missing, when its pid is dead, or when `started` differs; the command file is deleted before the answer file and both are gone afterwards; `validate` refuses the old socket keys for pi.
  2. Implement in `harness.py`, standard library only.
  3. In `herdr-app.md`, `herdr.md` and `orca.md`, in the `## Return address` section, add this paragraph before the existing typed command, and add the sentence "The command below is for a claude or codex dispatcher." before that command: "**When you (the dispatcher) are pi or omp:** call your `forge_return_address` tool and put its JSON in the brief as the return address. The child reports with `python3 <plugin>/multiplexers/harness.py report '<address-json>' "<report line>"` and never types into your terminal." (`<plugin>` is the same placeholder `multiplexers/tmux.md` uses near line 33 for that command; copy its form.) Change no multiplexer command.
  4. `hooks/multiplexers.test.sh`: beside the existing grep for `tmux.md` (near line 76), add greps that each of `herdr-app.md`, `herdr.md`, `orca.md` contains `harness.py report` and `forge_return_address`.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 6
**The engine sender and the role's read-only inbox**

- **Exists because:** the engine needs its own sender (it may not import `multiplexers/harness.py`), and a walled agent must not be able to write, move or replace its own inbox.
- **Model:** sonnet
- **Files:** create `engine/muster/agent_inbox.py`, `engine/tests/test_agent_inbox.py`; change `engine/muster/pi.py` and `engine/muster/omp.py` (`pi.save_role` near line 269, `pi.profile` near 258, `pi.role_env` near 70, `pi.agent_dir` near 61, `omp.role_env` near 65, `omp.write` near 186, which goes through `pi.save_role`), `engine/tests/test_kinds.py`.
- **Interfaces given:**
  - `agent_inbox.KINDS = ("pi", "omp")`; `agent_inbox.OPS = {"pi": ("start","follow_up","steer","interrupt","inspect"), "omp": ("start","follow_up","steer","interrupt","inspect")}`.
  - `agent_inbox.for_launch(run_dir: Path, n: int) -> tuple[Path, Path]`: returns `(run_dir / f"inbox-{n}", run_dir / "cache" / f"outbox-{n}")` and makes both (parents too, mode 0700).
  - `agent_inbox.send(in_dir, out_dir, op, *, origin=None, text=None, turn=None, session=None, wait=10.0) -> tuple[str, object]` per "Sender rules"; raises `ValueError` for an op that is not one of the six, or a missing required argument.
  - `agent_inbox.ready(out_dir, wait=0.0) -> dict | None`: the parsed `ready.json` once it exists and its pid and start text check out, polling every 100 ms up to `wait` seconds.
  - `agent_inbox.usable(record: dict) -> bool`: true when `record` has `"inbox"` and `"outbox"` and `ready(record["outbox"])` is not `None`.
  - Role wall: for a pi or omp role, `N` is the number in the session's settings file name (`settings-N.json`, the same `N` `agent_dir` uses) and the run folder is that file's parent. The role write step calls `for_launch(run_dir, N)`; `role_env` returns two more pairs, `MUSTER_INBOX=<run_dir>/inbox-N` and `MUSTER_OUTBOX=<run_dir>/cache/outbox-N`; the profile adds `<run_dir>/inbox-N` to the wall's read allowances the same way it adds the agent folder (give `profile` a new parameter for it, passed by `save_role`). Add nothing to the write allowances: the run folder is outside the role's `writes`, and the cache already is inside them.
- **Steps, test first:**
  1. `test_agent_inbox.py`: the `sender` fixture cases (`tests/contract/inbox/cases.json`) produce exactly the fixture's command; `ok`, `refused`, `uncertain` (`wait=0.3`) results; nothing written without a live `ready.json` (use the test process's own pid and its start text for a live one); the command is deleted before the answer and both are gone afterwards; the `ValueError` cases; `for_launch` paths and modes; `usable`.
  2. `test_kinds.py`: for pi and for omp, after the role write: both folders exist; `role_env` holds the two variables; the wall file's read allowances contain `<run>/inbox-N`; no write allowance and no `writes` entry contains `inbox-N`. Follow the existing tests that read the `.srt.json` file (near lines 564-587).
  3. Implement. For the pid start text use the engine's existing `track.start_time`, imported inside the function (`from . import track`) to avoid an import cycle.

**Verify:** `bash scripts/test-engine.sh tests/test_agent_inbox.py tests/test_kinds.py`

## Task 7
**Home's Send, Interrupt and the coordinator message use the inbox for pi and omp**

- **Exists because:** the reply, interrupt and message routes type into the terminal for every kind today; for pi and omp that route must be gone, and Home must still show Send and Interrupt for them.
- **Model:** opus
- **Files:** `engine/muster/track.py` (`hooked` near line 949, `reply_to` near 316, `reply` near 558, `message` near 655, `interrupt_to` near 744, `interruptible` near 760, `interrupt` near 769), `engine/muster/chat.py` (`LINES` near line 17, `INTERRUPT` near 23, a frozenset of `(multiplexer, agent)` pairs), `engine/muster/status.py` (the `"interrupt"` flag near line 89), `engine/tests/test_track_reply.py`, `engine/tests/test_status.py`.
- **Interfaces taken:** `agent_inbox.send`, `agent_inbox.usable`, `agent_inbox.KINDS` (task 6). Each hook event of a pi or omp session now carries `"inbox"` and `"outbox"` (tasks 3, 4).
- **Steps, test first:**
  1. `hooked()` saves the event's `inbox` and `outbox` values in the session record; an event without the keys leaves the saved values.
  2. Reply (`reply_to` and `reply`): when the target session's agent kind is in `agent_inbox.KINDS`, on every multiplexer including tmux: never call a multiplexer's `prompt` or `queue`. If `agent_inbox.usable(record)` is false, refuse with exactly `This agent has no inbox. Restart this agent.` Else send `follow_up` when the session's state is working (the same state test the function uses today to choose `queue` over `prompt`), `start` otherwise, with `origin="human"`, `text` = the message with its lines kept, `session` = the record's session id. A `start` refused with `a turn runs` is sent once more as `follow_up` (the state changed between read and send; this is the only second send). Results: `ok` → what the typed branch returns on success; `refused` → what it returns when the multiplexer refuses, with the reason; `uncertain` → what it returns when a send cannot be confirmed. Keep the checks that are not about the terminal (session ownership, expect-ask); skip, for these kinds, the ones that exist only for typing (control-character stripping, multiplexer and pane lookups, the tmux `PROVEN` queue refusal).
  3. Interrupt (`interrupt_to`, `interruptible`, `interrupt`, and the `status.py` flag): for those kinds the capability is `agent_inbox.usable(record)`, tested before `chat.INTERRUPT` and before any `callable(mux.interrupt)` test; the action is `send(..., "inspect")`, then when it reports `state == "busy"` `send(..., "interrupt", turn=<that turn>, session=<record's session id>)`; `idle` → the existing "not working" refusal. Delete the pi and omp pairs from `chat.INTERRUPT`.
  4. `message`: for those kinds send `follow_up` with `origin="coordinator"`, the same envelope text it sends today, and `session` = the record's session id, on every multiplexer (for other kinds keep today's Orca-only rule).
  5. Tests, with a stub multiplexer adapter whose `prompt`, `queue`, `press`, `interrupt` raise, and a temp inbox answered by a helper thread: reply while working sends one `follow_up`/`human` with the session id; reply while stopped sends `start`; the one second send; no usable inbox → the refusal text; uncertain → the unconfirmed outcome and exactly one command written; interrupt sends inspect then interrupt with the turn; message sends `coordinator`; the status flag is true for a pi session with a usable inbox on tmux and false without one; a claude target still reaches the stub's `prompt`.

**Verify:** `bash scripts/test-engine.sh tests/test_agent_inbox.py tests/test_track_reply.py tests/test_status.py`

## Task 8
**Answers, send-backs, nudges and orchestrator questions to a Sandboxed pi or omp role use the inbox**

- **Exists because:** `decisions.type_prompt` and `decisions._send` type into the role's terminal; on tmux they cannot work at all, and elsewhere they carry the typed-input faults.
- **Model:** opus
- **Files:** `engine/muster/decisions.py` (`run_of` near line 334, `type_prompt` near 1845, `_send` near 1915), `engine/muster/adhoc.py` (callers of `type_prompt` near lines 207 and 715), `engine/muster/pipeline.py` (caller near line 2760), `engine/muster/launcher.py` (only the function that appends a receipt to `prompt-seen.jsonl`, near line 292, and `seen` near 307), `engine/tests/test_decisions.py`.
- **Interfaces taken:** `agent_inbox.send`, `agent_inbox.KINDS`, `agent_inbox.for_launch` (task 6).
- **Steps, test first:**
  1. Give `decisions` one helper `_inbox_of(run) -> tuple[Path, Path] | None`: when the run's agent kind (`run_of` gives `agent_kind`) is in `agent_inbox.KINDS`, it returns the `(in, out)` folders of the run's current session: read `"inbox"` and `"outbox"` from the run's launch record (the record in run.json that holds `pane` and `identity`, which `stopping.same_session` reads); the role launch code saves these two paths there when it saves `pane` (add that, in the function that writes the launch record for a role). The dict `pipeline.py` passes to `type_prompt` near line 2760 has no kind: add `agent_kind` to it at that call site.
  2. In `type_prompt` and in `_send`, when `_inbox_of(run)` applies: send through the inbox and never call a multiplexer's `prompt`. Origin: the person's answer to a blocked role (`adhoc.py` near 715) and the person's send-back (`_send`; its text is the frozen wire the person saw and chose to send) are `human`; the revision nudge (`adhoc.py` near 207) and the orchestrator question (`pipeline.py` near 2760) are `coordinator` (give `type_prompt` an `origin` parameter with default `"human"`). Operation: `follow_up`. Keep the checks that are not about the terminal (frozen wire sha, superseded check, session incarnation, the `seen()` dedupe before sending); drop, for these kinds only, the READY gate, `wait_for_prompt` and the screen or status reads. On `ok`, append the receipt for the text's sha to `prompt-seen.jsonl` with the launcher's existing receipt function, so that `seen()` is true for a later call with the same text (a `coordinator` message raises no prompt hook, so nothing else would record it). Results: `ok` → what the typed branch returns when delivered; `refused` → its refusal outcome with the reason; `uncertain` → its "Delivery could not be confirmed" / "uncertain" outcome, and no receipt. Never resend.
  3. Tests, with a multiplexer stub that raises on `prompt`: each of the four callers writes one command with the origin above; `type_prompt` called twice with the same text writes one command; uncertain maps to the existing outcome and writes no receipt; a claude role still reaches the stub.

**Verify:** `bash scripts/test-engine.sh tests/test_agent_inbox.py tests/test_decisions.py`

## Task 9
**The first prompt of a pi or omp session the engine starts goes through the inbox**

- **Exists because:** on Herdr and Orca the engine starts the agent empty and then types the brief; that is the last typed message route for these kinds. (tmux passes the brief as the start argument and is unchanged.)
- **Model:** opus
- **Files:** `engine/muster/launcher.py` (`delivered` near line 747, `send_prompt` near 826, the tmux branch near 839, `sequence` near 876), `engine/muster/adhoc.py` (`recover` near 1184), `engine/muster/pi.py` (the env list near line 331) and `engine/muster/omp.py` (the env list near 215), `engine/tests/test_launch.py`.
- **Interfaces taken:** `agent_inbox.for_launch`, `agent_inbox.ready`, `agent_inbox.send`.
- **Steps, test first:**
  1. When the engine builds the environment of a pi or omp session that is not a role, it calls `agent_inbox.for_launch(run_dir, sequence)` (`sequence` is the launch's existing sequence number) and appends `MUSTER_INBOX=<in>` and `MUSTER_OUTBOX=<out>` to the list that already returns `MUSTER_HOOK=...` (pass the two folders in as an argument), and saves both paths in the launch record as `"inbox"` and `"outbox"`. (A role already has them from tasks 6 and 8.)
  2. `send_prompt`, for those kinds when the multiplexer is not tmux (test the adapter's name the way the tmux branch near line 839 does): keep saving "sending" first; wait for `agent_inbox.ready(out, wait=120)`; `None` → the outcome the function returns today when the agent never becomes ready, and nothing is sent. Then `agent_inbox.send(in, out, "start", origin="human", text=<the brief>)`. A `refused` result → the function's existing failure outcome with the reason (a fresh agent must be idle). `ok` → continue with the existing `delivered()` receipt check, unchanged. `uncertain` → the existing `delivery-unknown` outcome. `recover` and `--resend` for these kinds send through the inbox too and stay a person's explicit action.
  3. Tests with a multiplexer stub whose `prompt` raises: the brief arrives as one `start`/`human` command; no ready → nothing written; uncertain → `delivery-unknown`; on tmux no command is written (the start argument carries the brief).

**Verify:** `bash scripts/test-engine.sh tests/test_agent_inbox.py tests/test_launch.py`

## Task 10
**Gates, live proof and records**

- **Exists because:** the gate files still list the report socket as the proven pi/omp route, nothing proves the wall holds after each operation, and the next agent reads AGENTS.md, not this plan.
- **Model:** sonnet
- **Files:** create `engine/tests/test_agent_inbox_live.py`; change `engine/tests/contract/messaging/gate.json` and `README.md`, `engine/tests/test_messaging_gate.py`, `multiplexers/pairs_live.py`, `AGENTS.md`, `engine/AGENTS.md`, `docs/muster/setup.md`, `docs/learnings.md`.
- **Steps:**
  1. `test_agent_inbox_live.py`: every test has `pytest.mark.skipif(os.environ.get("INBOX_LIVE") != "1", ...)`; follow `engine/tests/test_tmux_live.py` for the scratch repo, the own tmux server and the cleanup. One test that always runs asserts that the `agent inbox` rows of the messaging gate exist for pi and omp, plain and role (so the Verify below fails until step 2 is done). Live, for pi and for omp, plain and role (4 sessions): start, follow_up while a `sleep 20` tool call runs, steer while busy, inspect idle and busy, interrupt the current turn, interrupt with a wrong turn (refused). In each role session, after every operation, run a shell inside the same wall (`srt --settings <the session's wall file> -- /bin/sh -c ...`) that tries: to create a file in the `IN` folder; to rename the `IN` folder; to rename the run folder's `inbox-N` to another name and make a new one; and to write a file outside the role's writes. All four must fail. Then kill the agent, start a replacement in the same pane, and check that it has new inbox folders and that a command left in the old `IN` folder is never run.
  2. Run it: `INBOX_LIVE=1 bash scripts/test-engine.sh tests/test_agent_inbox_live.py -n 0`. `gate.json` is a flat list of rows: add rows with `"transport": "agent inbox"` in the shape of the file's other rows (kind, mode, case, result, versions, date); in `README.md` add the heading "pi and omp inbox" with the cases, and remove the heading "pi and omp report socket" and its gate rows. Update `test_messaging_gate.py` (the socket probe near line 238 goes; `check_pairs` near 258 stays). If a live case fails twice for the same cause, stop and report it; do not edit the gate to pass.
  3. Rerun the worker-to-dispatcher pairs whose dispatcher is pi or omp with `multiplexers/pairs_live.py` and update the pairs table in that README.
  4. Records: `AGENTS.md` (in the tmux bullet replace "The report socket lives in `pi/extensions/track.ts`." with a sentence that the pi and omp inbox lives there; add one bullet "Agent inbox" naming `engine/tests/contract/inbox/README.md`, the two readers, the two senders, the rule that pi and omp take no typed terminal input, and that a pi or omp session with no terminal UI started outside the engine has no inbox); `engine/AGENTS.md` (a section "Agent inbox": origins, no resend, uncertain stays uncertain, `OUT` is untrusted in a role, the read-only role inbox outside the role's writes, and that claude and codex keep the typed routes until their stages); `docs/muster/setup.md` (the pi/omp role paragraph near line 122 gains the two inbox folders); `docs/learnings.md` (one entry with the heading `## muster: agent-inbox (2026-12-20)`: omp's `sendUserMessage` resolves at turn end; a Unix socket fails in the wall; the in-memory taken set, the answer-exists skip and the 30 s stale rule; the reader deletes its environment variables so a child opens no second reader).
  5. Run `bash hooks/glossary.test.sh` and `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py tests/test_agent_inbox_live.py`

## Not in this plan

Claude (stage 2), Codex (stage 3) and direct start in Herdr and Orca (stage 4) each get their own plan. The relay is unchanged. Approve stays the held permission request for pi and omp.
