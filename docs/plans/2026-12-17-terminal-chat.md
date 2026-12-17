# Plan: a chat in web Home for an agent in a terminal

**Goal:** the Track page's Chat tab works for a Full access run whose agent is in a terminal (the Herdr desktop app, herdr, Orca): it shows the agent's own session file as a chat, sends a message of many lines, and stops a turn. A request is answered in the rail beside the chat.

**Design:** `docs/decisions/2026-12-17-terminal-chat.md`

**Branch:** `feat/design-a-way-to-view-chat-and-interact-c`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/glossary.test.sh`

Mockups (real pages, approved): `docs/decisions/2026-12-17-terminal-chat-mockup/` (`working.png`, `asking.png`, `question.png`, `working-phone.png`, `question-phone.png`).

Rules for every task. Read `AGENTS.md`; for a file under `engine/` also `engine/AGENTS.md`; for a file under `home/` also `home/AGENTS.md`. Run engine tests only with `bash scripts/test-engine.sh <file>` from the repository root, never bare pytest. Engine code is Python standard library only. Home code has no package and no build step. Use the words of `GLOSSARY.md`. No AI attribution in commits.

Followed: `docs/decisions/2026-12-14-acp-relay.md` (the event shape, the Chat tab, "the agent's session file is the record"), `2026-12-09-full-access-engine-record.md` (nothing is typed into an open dialog), `2026-12-16-codex-approve-from-home.md` (the engine decides when a key is safe), `2026-12-16-answer-delivery.md` (pid and start time name a session). Learnings followed (`docs/learnings.md`): line 797 (strip control characters, not only newlines), 1191 (pop `HC_TERMINAL_ID` before `hc send`), 1195 (`esc` interrupts a turn; a check and a key are two commands), 1245 (read a real rollout for field names), 882 (delete scratch session files before each try).

Names used by more than one task (the contract between tasks):

- Engine module `engine/muster/chat.py` (new, Task 2) gives: `find(kind, session_id, home=None) -> pathlib.Path | None`; `events(kind, row) -> list[dict]`; the constants `LINES` and `INTERRUPT`, each a `frozenset` of `(multiplexer name, agent kind)` pairs (Task 2 creates them from the gate file); `watch_command(args)` (Task 3).
- Multiplexer names are the strings in `NAMES` of `engine/muster/multiplexers/__init__.py` (the Herdr desktop app is `herdr-core`). Agent kinds are `claude`, `codex`, `pi`, `omp` (the `agent` field of a session record).
- A session record is `<data dir>/runs/<card>/sessions/<name>.json` with the fields `state`, `at`, `agent`, `address {multiplexer, pane}`, `session` (the agent's own session id), `pid`, `started`, `gone`, `ended` (`engine/muster/track.py` `hooked`, line 566).
- An event is one JSON object in the shape `muster relay watch` prints (`engine/tests/contract/relay/events.jsonl` is the sample): `{"n": int, "at": float, "kind": ..., ...}`.
- `muster status --json` gets one new key on a Full access run, `chat` (Task 6): `null`, or `{"id": "<session id>", "agent": "<kind>", "lines": bool, "interrupt": bool}`.
- One session for the chat, a Reply and a Stop: `muster reply` and `muster interrupt` take `--session <id>` (Tasks 4 and 5), Home sends the chat's id with it (Task 7), and the engine sends nothing when the session it would act on has another id.
- One state for the page and the stream: the engine's run state (`track.answer(run, now, presence)["state"]`) maps `working` and `quiet` to `working`, `asking` to `blocked`, everything else to `idle` (`chat.state_of` in the engine, Task 3; `chatState` in `home/model.js`, Task 7). A quiet agent may be stuck in a turn, so Stop stays on for it.
- Only Task 8 reads the mockups.

## Task 1
**The gate: live proofs and real sample files**

**Exists because:** the design's gate. The readers and the controls of the later tasks rest on facts that were proven only for the Herdr app and three agents. Without this task they rest on guesses.

**Model:** sonnet

**Files:** create the folder `engine/tests/contract/chat/` and in it `gate.json`, `engine/tests/contract/chat/claude.jsonl`, `codex.jsonl`, `pi.jsonl`, `omp.jsonl`, and `engine/tests/test_chat_gate.py`. Pattern: `engine/tests/contract/relay/gate.json` and `engine/tests/test_relay_gate.py`.

**Gives:** `gate.json`, read by Task 2. Its exact shape:

```json
{
  "proved": "2026-12-17",
  "session-id": {"claude": "pass", "codex": "pass", "pi": "pass", "omp": "pass"},
  "multiplexers": {
    "herdr-core": {
      "claude": {"lines": "pass", "mid-turn": "pass", "interrupt": "pass"},
      "codex":  {"lines": "pass", "mid-turn": "pass", "interrupt": "pass"},
      "omp":    {"lines": "pass", "mid-turn": "pass", "interrupt": "pass"},
      "pi":     {"lines": "pass", "mid-turn": "not-run", "interrupt": "not-run"}
    },
    "herdr": {"claude": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}, "codex": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}, "omp": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}, "pi": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}},
    "orca":  {"claude": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}, "codex": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}, "omp": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}, "pi": {"lines": "not-run", "mid-turn": "not-run", "interrupt": "not-run"}}
  },
  "notes": "<versions used, and what was seen for each fail or not-run>"
}
```

Each value is `pass`, `fail` or `not-run`. The `herdr-core` values for claude, codex and omp above are already proven (2026-12-17, hc 0.1.23, Claude 2.1.351, Codex 0.178.0, omp 19.7.0: a two-line `hc send` arrived as one user message in the session file; a second `hc send` during a turn was taken; `hc interrupt <t> --json` printed `{"key":"esc","outcome":"stopped"}`). pi's `lines` is proven the same way. Write them as given. Your work is the rest. A pair counts as proven for many lines only when `lines` and `mid-turn` both pass (a message from Home often arrives mid-turn), so pi stays one line until its `mid-turn` passes: that is intended.

**Steps:**

1. Write `engine/tests/test_chat_gate.py` first. It reads the gate file and asserts: the three top keys `session-id`, `multiplexers`, `notes` exist; `session-id` has exactly the four kinds; `multiplexers` has exactly `herdr-core`, `herdr`, `orca`, each with exactly the four kinds, each with exactly `lines`, `mid-turn`, `interrupt`; every value is one of `pass`, `fail`, `not-run`; `notes` is a non-empty string. It also asserts each of the four `.jsonl` samples exists, every line of it parses as a JSON object, it has at least 6 lines, and no line holds the text `AGENTS.md instructions`, `/Users/`, `/home/` or the name of this machine's user (`getpass.getuser()`). Run it: it fails (no files).
2. **Session id.** For each kind, prove that the `session` field of a real session record is the id in the name of that agent's session file. Find the data dir: `cd engine && uv run python -c "from muster import runs; print(runs.run_dir('x').parent)"`. For each kind, take the newest `*/sessions/*.json` under it whose `agent` is that kind and that has a `session` value, and look for exactly one file that matches: Claude `~/.claude/projects/*/<id>.jsonl`; Codex `~/.codex/sessions/*/*/*/rollout-*-<id>.jsonl`; pi `~/.pi/agent/sessions/*/*_<id>.jsonl`; omp `~/.omp/agent/sessions/*/*_<id>.jsonl`. One match is `pass`. No record of that kind on this machine is `not-run`. A record with no matching file while that session's file should still exist is `fail`: write in `notes` what the file is called instead.
3. **pi in the Herdr app** (only when `[ -n "$HC_TERMINAL_ID" ] && herdr-app status >/dev/null 2>&1`; else leave `not-run`). In a new empty folder under `$TMPDIR` (run `git init` in it): `hc run --bg --no-notify --name gate-pi --cwd <folder> -- pi --provider "$PI_PROVIDER" --model "$PI_MODEL"` (plain `pi` when one of those two environment variables is unset or empty; a bare `pi` failed its model login in a scratch folder on 2026-12-17, so if its screen (`hc read gate-pi`) shows an auth error, write that in `notes` and leave pi `not-run`). Then: `hc send gate-pi "Count from 1 to 300, one number per line, no other text." --json`; after 4 seconds `hc send gate-pi "Now reply with only the word QUEUED." --json`; `hc wait gate-pi --timeout 150 --json` twice; `mid-turn` is `pass` when the session file holds an assistant message `QUEUED`. Then send the count prompt to 900, wait 5 seconds, run `hc interrupt gate-pi --json`; `interrupt` is `pass` when it prints `"outcome":"stopped"` and `hc get gate-pi --json` shows the status `idle` or `done`. End with `hc kill gate-pi; hc rm gate-pi`. Kill and remove only terminals you started.
   Two more facts for `notes`, proven with claude in the Herdr app (start it as step 5 says): (i) **Stop at a dialog**: make Claude ask for a permission (`"Run the shell command: touch gate-file"` in a folder where it asks), and while the dialog is open run `hc interrupt <t> --json`; write what it printed and whether the dialog was denied. (ii) **Stop with a queued message**: send the count to 900 prompt, after 4 seconds `hc send <t> "Reply with only the word QUEUED."`, after 2 more seconds `hc interrupt <t> --json`; then `hc read <t>` and the session file: write whether the queued text was sent as a message, was dropped, or stayed in the input box. Task 9 turns both into learnings.
4. **herdr and Orca.** herdr is reachable when `herdr --version` works and `herdr workspace list` (check the exact subcommand with `herdr --help`) exits 0; Orca when `orca status --json` exits 0. When one is not reachable, leave its values `not-run` and say so in `notes`. When one is reachable, for claude only (the other kinds stay `not-run`), start an agent in a scratch folder with that multiplexer's own commands (read `multiplexers/herdr.md` or `multiplexers/orca.md`, and check each flag against `--help`), and run the same three proofs with its commands: herdr `herdr agent prompt <pane> <text>` and `herdr agent send-keys <pane> esc`; Orca `orca terminal send --terminal <h> --text <text> --enter --wait-submit 30` and, for the interrupt, the form `orca terminal send --help` documents for `--interrupt`. `lines` is `pass` only when the two-line text is one user message in Claude's session file. Close what you opened.
5. **Samples.** For each kind, make a real session in a scratch folder (the Herdr app recipe of step 3, with `claude`, `codex --no-daemon`, `pi …`, `omp`; answer a trust dialog with `hc keys <t> enter`, or `down enter` for Claude, after you read the screen), and send these three prompts, each with `--wait`: (a) `"Reply with only the word ALPHA.\nThis is line two of the same message."` (a real newline in the text); (b) `"Run the shell command: echo sample-tool-call. Then reply with only the word BETA."` (allow the command in the terminal if the agent asks: read the screen, then `hc keys`); (c) the count to 900 prompt, then `hc interrupt` after 5 seconds. Copy the session file to `engine/tests/contract/chat/<kind>.jsonl`, then cut it down by hand to the lines that matter: keep every line that is a user message, an assistant message, a tool call, a tool result, an interrupt mark, and the first (header) line; drop every other line, and for Codex drop the user message that holds the injected `AGENTS.md instructions` text and any `<environment_context>` message. Cut each long text to its first 200 characters, cut any base64 or signature field to `""`, replace every `cwd` value with `/w`, and replace every absolute path under a home folder with `/w/…`. Keep the kept lines in the file's own order, so each sample reads: the ALPHA user message, an agent message with `ALPHA`, the tool call with `echo sample-tool-call`, its result, an agent message with `BETA`, the count user message, the interrupt mark. Task 2's tests assert that order. A kind you could not run (pi's login) gets a sample cut from the newest real session file of that kind on this machine that has a tool call, by the same rules.
6. Fill `gate.json` and `notes`. Run the test: it passes.

**Verify:** `bash scripts/test-engine.sh tests/test_chat_gate.py`

## Task 2
**The readers: a session file line becomes chat events**

**Exists because:** each agent writes its own file format; Home's Chat tab draws only the relay's event shape. Without one converter per format there is nothing to draw.

**Model:** sonnet

**Files:** create `engine/muster/chat.py` and `engine/tests/test_chat.py`. Reads `engine/tests/contract/chat/*.jsonl` and `gate.json` (Task 1 made them; open each sample before you write its reader). Pattern for a pure module with fixture tests: `engine/tests/test_relay.py`, where it reads `contract/relay/events.jsonl` near its top.

**Gives** (Tasks 3 to 6 call these):

```python
LINES: frozenset      # {(multiplexer, kind)} where a message of many lines is proven
INTERRUPT: frozenset  # {(multiplexer, kind)} where a Stop is proven
def ok_id(session_id): ...                    # -> bool: a non-empty str made only of [A-Za-z0-9._-]
def find(kind, session_id, home=None): ...   # -> pathlib.Path | None
def events(kind, row): ...                    # -> list[dict], no "n" and no "at"
```

**Steps, test first** (`engine/tests/test_chat.py`):

1. `LINES` and `INTERRUPT` equal the gate: the test reads `gate.json` and asserts `chat.LINES == {(m, k) for m, kinds in gate["multiplexers"].items() for k, v in kinds.items() if v["lines"] == "pass" and v["mid-turn"] == "pass"}` and `chat.INTERRUPT == {(m, k) ... if v["interrupt"] == "pass"}`. In `chat.py` write both as literal `frozenset({("herdr-core", "claude"), ...})` (the engine never reads a file under `tests/` when it runs), with the comment `# engine/tests/contract/chat/gate.json holds the proofs; tests/test_chat.py holds these equal to it`.
2. `find`: with `home` a `tmp_path` (default `pathlib.Path.home()`), it globs exactly: claude `.claude/projects/*/<id>.jsonl`; codex `.codex/sessions/*/*/*/rollout-*-<id>.jsonl`; pi `.pi/agent/sessions/*/*_<id>.jsonl`; omp `.omp/agent/sessions/*/*_<id>.jsonl`. It returns the match with the newest modification time, or `None` for no match, an unknown kind, or an id for which `ok_id` is false (so an id never changes the glob; test `""`, `None`, `"*"`, `"../x"`, `"a/b"`). The engine reads with the person's reach, wider than the agent's (learning line 397), so a match counts only when it is a regular file and `match.resolve()` is inside `root.resolve()`, where `root` is that kind's sessions folder (`.claude/projects`, `.codex/sessions`, `.pi/agent/sessions`, `.omp/agent/sessions` under `home`): use `resolved.is_relative_to(root.resolve())`. Tests: one made-up tree per kind; two matches pick the newer; each bad id gives `None`; a file that is a symlink to outside the root gives `None`; a session folder that is a symlink to outside the root gives `None`.
3. `events(kind, row)`: `row` is one parsed JSON line. It returns a list of events in the relay's shape, without `n` and `at`. The output kinds, and nothing else:
   - a user message: `{"kind": "said", "text": <text>, "queued": False}` (no `q`: Task 3 numbers them). Strip hc's wrapper: when the whole text matches `^<hc from="[^"]*">(.*)</hc>$` (with `re.S`), the text is group 1. Skip a user message that is empty after that, one whose text starts with `# AGENTS.md instructions`, `<environment_context>`, `<system-reminder>`, `<command-`, `<local-command-` or `This session is being continued`, a Claude row with `isMeta` or `isCompactSummary` true, and one that only carries tool results.
   - an agent message: `{"kind": "update", "update": {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": <text> + "\n\n"}}}` (the two newlines keep two messages apart when Home joins chunks). Skip an empty text. Thinking text gives nothing.
   - a tool call: `{"kind": "update", "update": {"sessionUpdate": "tool_call", "toolCallId": <the agent's id for the call>, "title": <title>, "kind": "other", "status": "pending"}}`. `<title>` is the tool's name, then a space, then the first of the input's `command`, `file_path`, `path`, `pattern`, `description`, `query` that is a non-empty string, on one line, cut to 120 characters; with none of those, the name alone.
   - a tool result: `{"kind": "update", "update": {"sessionUpdate": "tool_call_update", "toolCallId": <the same id>, "status": "failed" if the row marks an error else "completed"}}`.
   - an interrupt mark: `{"kind": "turn", "stop": "cancelled"}`.
   - anything else, a row that is not a dict, a sub-agent row (Claude: `isSidechain` is true), and any row that raises while it is read: `[]`. `events` never raises.
   Per format, read the sample file of Task 1 for the exact field names before you write the function (learning line 1245), and write one private function for each of the three formats; pi and omp share one. What is known: **Claude**: `type` is `user` or `assistant`; `message.content` is a string or a list of blocks `{"type": "text", "text"}`, `{"type": "thinking"}`, `{"type": "tool_use", "id", "name", "input"}`, `{"type": "tool_result", "tool_use_id", "is_error"}`; a user text block that is exactly `[Request interrupted by user]` (or starts with it) is the interrupt mark. One row can give several events, in block order. **Codex**: `type` is `response_item` with `payload.type` `message` (`payload.role` `user` or `assistant`, `payload.content` a list of `{"type": "input_text" | "output_text", "text"}`), and the tool call and tool result payload types the sample shows (expected `function_call` with `call_id`, `name`, `arguments` (a JSON string) and `function_call_output` with `call_id`; trust the sample over this line); `type` `event_msg` with `payload.type` `turn_aborted` is the interrupt mark. **pi and omp**: `type` is `message`, `message.role` is `user`, `assistant`, or the tool-result role the sample shows (expected `toolResult`); `message.content` is a list of blocks `{"type": "text", "text"}`, `{"type": "thinking"}` and the tool-call block the sample shows (expected `{"type": "toolCall", "id", "name", "arguments"}`; trust the sample over this line).
   Tests, for each of the four samples: feeding every line through `events` gives, in order, a `said` whose text is exactly `"Reply with only the word ALPHA.\nThis is line two of the same message."` (the wrapper gone, the newline kept), an agent message that contains `ALPHA`, a `tool_call` whose title contains `echo sample-tool-call`, a `tool_call_update` with the same `toolCallId` and `completed`, an agent message that contains `BETA`, and a `turn` `cancelled` after the last `said` (when Task 1 cut the sample from another real session, assert the same kinds against what that sample holds, and say so in a comment). Also: `events(kind, "x")`, `events(kind, {})` and `events("nope", {})` are `[]`; a Claude row with `isSidechain: true` is `[]`; no returned event has a key outside the shapes above.
4. Lint: `cd engine && uv run ruff check muster tests` passes.

**Verify:** `bash scripts/test-engine.sh tests/test_chat.py`

## Task 3
**`muster chat watch <card>`: the chat as a stream**

**Exists because:** Home needs one command that prints the chat of a run and then follows it, as `muster relay watch` does for a relay; without it the Chat tab has no stream for a terminal session.

**Model:** sonnet

**Files:** `engine/muster/chat.py` (add `session_of`, `watch`, `watch_command`), `engine/muster/cli.py`, `engine/tests/test_chat_watch.py` (new), `engine/tests/test_cli.py`. Patterns: `relay.watch_command` (`engine/muster/relay.py` lines 616 to 623: one `print(json.dumps(redacted(event)), flush=True)` for each event); the `relay` sub-subparsers in `cli.py` (line 97, `dest="relay_command"`); `engine/tests/test_track_reply.py` for a run with a session record (its `card` fixture and `waiting()` helper, which uses `hook()` from `test_track_sessions`).

**Takes:** `chat.find`, `chat.events`, `chat.ok_id` (Task 2); in `engine/muster/track.py`: `sessions(card)`, `seen(s)`, `is_ours(run)`, `answer(run, now, presence)`, `worktree_presence(run)`; `runs.load(card)` in `engine/muster/runs.py`.

**Gives:** the command `muster chat watch <card>`; `chat.session_of(card) -> dict | None` (Tasks 4, 5 and 6 call it); `chat.state_of(state) -> "working" | "blocked" | "idle"`.

**Steps, test first:**

1. `session_of(card)`: the one session of a run that the chat shows and that a Reply and a Stop act on. Of `track.sessions(card)`, keep the sessions that are not `gone` and whose `address` is a dict with a string `multiplexer` and a string `pane` (the same filter `track.reply_to` applies, so the two never pick differently); take `max(..., key=track.seen, default=None)`; return it only when its multiplexer is not `"relay"` and `ok_id(its "session")`, else `None`. Import `track` inside the function (`track` imports lazily too). Tests: no session gives `None`; when the session seen last is a relay session the result is `None`; of two terminal sessions the one seen last wins; a `gone` session is not picked; a session whose id is `"../x"` gives `None`. Also `state_of`: `working` and `quiet` give `"working"`, `asking` gives `"blocked"`, `idle`, `waiting`, `ready`, `stopped` and an unknown word give `"idle"`.
2. `watch(card, emit, sleep=time.sleep, rounds=None, home=None)`; `emit(event)` gets each event with `n` (1, 2, 3 …) and `at` (`time.time()`) added. `rounds` is how many follow rounds to run (`None`: until the session ends); tests pass a number and a `sleep` that does nothing. It returns 0. Behaviour, each line one test:
   - The run does not load (`OSError`, `ValueError`), or is not a dict, or `not track.is_ours(run)`: emit `{"kind": "notice", "text": "This is not a Full access run."}`, return 0.
   - `session_of(card)` is `None`: emit `{"kind": "state", "state": "gone", "why": "The agent's session has ended."}`, return 0.
   - `chat.find(kind, id, home)` is `None`: emit `{"kind": "notice", "text": "No session file was found for this agent. The chat shows nothing, and Send and Stop still work."}`, then go on to the follow rounds (the file can appear later: look for it again each round).
   - Keep three values for the whole watch, in one small class or closure that the first read and every follow round share: the byte offset read so far, the bytes after the last newline (the rest), and the `q` counter (starts at 0; each `said` event gets `q` = the counter plus 1, in the first read and in every later round alike: Home draws no `said` without a `q`).
   - First read (it runs once, in the round in which the file first exists; with no file at the start that is a later round): a session file can be tens of megabytes, so read only its last 2 MiB (`TAIL = 2 * 1024 * 1024`): open it in binary mode, and when it is larger than `TAIL`, seek to `size - TAIL` and throw away the bytes up to and including the first newline. Split on `b"\n"`, keep the bytes after the last newline as the rest, parse each complete line with `json.loads` inside `try` (a bad line is skipped), and collect `chat.events(kind, row)`, numbering each `said`. When the read started after byte 0, or more than 200 events were collected, drop all but the last 200 and emit first `{"kind": "notice", "text": "Earlier messages are in the terminal."}`. Then emit the events. Ceiling, as a comment in the code: `# ponytail: the tail of the file only; an index of the file if a person needs older messages in Home`.
   - After the first read (or at once, when there is no file yet) emit the state: `{"kind": "state", "state": state_of(track.answer(run, time.time(), track.worktree_presence(run))["state"]), "why": None}`. Read `track.reply_to` to see how `answer` is called; load the run again each time you ask.
   - Each follow round: `sleep(1)`; read the session again with `session_of(card)`. When it is `None` or its `session` id is not the one this watch started with: emit `{"kind": "state", "state": "gone", "why": "The agent's session has ended."}` and return 0. When the mapped state (worked out as above) changed since the last emit, emit it. Then read the file from the saved byte offset (when the file is now shorter than the offset, start again from 0 with the rest emptied; the `q` counter goes on), and emit the events of each new complete line, each `said` numbered.
3. `watch_command(args)`: `from .relay import redacted` inside the function (`redacted` is defined in `engine/muster/relay.py` beside `watch_command`); `return watch(args.card, lambda e: print(json.dumps(redacted(e)), flush=True))`. Wrap the call in `try/except (BrokenPipeError, KeyboardInterrupt): return 0`. Also add `def command(args): return watch_command(args)` (the CLI's entry; `watch` is the only verb).
4. `cli.py`: add `"chat": ("chat", "command")` to `SUBCOMMANDS`; in `setup`, a `chat` parser with sub-subparsers (`dest="chat_command"`, required), one verb `watch` with the positional `card`, help text `"print the chat of a Full access run's terminal agent as JSON lines, then follow it"`. In `engine/tests/test_cli.py` add `["chat", "watch", "c1"]` to the parametrized `test_parser_accepts` and `"chat"` to the `WIRED` dict the way `relay` is there.
5. Tests for `watch` use the `card` fixture and `waiting()` pattern of `test_track_reply.py` to make the session record: `waiting(monkeypatch, card, address={"multiplexer": "herdr-core", "pane": "t1"}, agent="claude", session="5f0c2a9e-0000-4000-8000-000000000001")` (read `waiting()` and `hook()` in `test_track_sessions.py` first: extra keyword arguments go into the hook payload, and the payload's `agent` and `session_id` become the record's `agent` and `session`; use the names those helpers take), write a session file under a `tmp_path` home in the Claude layout (copy lines of `contract/chat/claude.jsonl`), and collect `emit` into a list. Assert: the first-read order (events, then the state); `n` counts up from 1 and every event has `at`; a file of 300 user lines gives the notice first, then 200 events whose `said` each have an integer `q`, all different; with `chat.TAIL` monkeypatched to 400 bytes a longer file gives the notice and only whole lines of its tail; a user line appended after the first read shows in the next round as a `said` with a `q` one above the last; a half line (no newline yet) shows only after it is completed; a truncated file is read again from 0; a watch that starts with no file emits the notice and the state, and when the file appears in a later round it gets the first-read treatment (the 200 cut, numbered `said`); a session that changes to `asking` emits `blocked`; a session marked `gone` emits the `gone` state and returns.

**Verify:** `bash scripts/test-engine.sh tests/test_chat_watch.py tests/test_cli.py`

## Task 4
**A Reply keeps its lines where that is proven**

**Exists because:** `track.one_line` joins every Reply to one line. The chat box sends many lines, and the spike proved a paste of many lines arrives as one prompt; without this change a list or a code block arrives as one long line.

**Model:** sonnet

**Files:** `engine/muster/track.py`, `engine/muster/cli.py`, `engine/tests/test_track_reply.py`, `engine/tests/test_cli.py`.

**Takes:** `chat.LINES` (Task 2), `chat.session_of` (Task 3).

**Gives:** `muster reply <card> --text <text> [--session <id>]` (Task 7 passes `--session`).

**Steps, test first** (in `test_track_reply.py`, with its `Fake`, `card`, `fake`, `send()` and `waiting()`):

1. New tests. With the session's address `{"multiplexer": "herdr-core", "pane": "t1"}` and agent `claude` (a pair in `chat.LINES`; monkeypatch `chat.LINES` to `frozenset({("herdr-core", "claude")})` so the test does not depend on the gate): the text `"one\n  two  \n\n\n\nthree\x1b[31m\x03"` reaches `fake.calls` as `("prompt", "t1", "one\n  two\n\nthree[31m")`. With `chat.LINES` empty, the same text arrives as today: `"one two three[31m"`. A text of only newlines and spaces prints `Not sent: the message is empty` and sends nothing. The `queue` path (the fake's `agent` says `working`) keeps lines the same way. Look at how the `Fake`'s `get` is patched (`multiplexers.get` is replaced for every name). Make the session with `waiting(monkeypatch, card, address={"multiplexer": "herdr-core", "pane": "t1"}, agent="claude")` (read `waiting()` and the `hook()` of `test_track_sessions.py`: extra keyword arguments go into the hook payload, whose `agent` becomes the record's `agent`; check what the file's own `ADDRESS` constant holds and use your own address when it is not `herdr-core`/`t1`). `--session`: with `--session` equal to the record's `session` the Reply is sent; with another value it prints `Not sent: this chat is of another session of the agent. Load the page again.`, exits 1 and `fake.calls` has no `prompt` and no `queue`; with no `--session` it behaves as today.
2. In `track.py`, next to `one_line` (line 302) add:

```python
def many_lines(text):
    # the lines kept: a multiplexer that pastes takes them as one prompt (engine/tests/contract/chat/gate.json). Every other
    # control character goes, as in one_line: ESC ends a bracketed paste early, Ctrl-C interrupts the agent
    lines = ["".join(ch for ch in line if ch >= " " and not "\x7f" <= ch <= "\x9f").rstrip() for line in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = []
    for line in lines:
        if line or (out and out[-1]):  # at most one empty line in a row, none at the start
            out.append(line)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out)
```

   (a tab is below `" "` and is dropped, as in `one_line`'s split.) In `reply` (line 448): keep `text = one_line(args.text)` and its empty check where they are. After `pane = target["address"]["pane"]`, add `from . import chat` (lazy, inside the function) and `if (target["address"]["multiplexer"], target.get("agent")) in chat.LINES: text = many_lines(args.text)`. Then, on the next line: `if getattr(args, "session", None) and target.get("session") != args.session: return say("Not sent: this chat is of another session of the agent. Load the page again.")`. Change nothing else in `reply`. In `engine/muster/cli.py`, the `reply` parser (in `setup`, beside its `--text`) gets `--session`, optional, help `"send only when the session that takes the Reply has this id"`; add `["reply", "c1", "--text", "x", "--session", "s1"]` to `test_parser_accepts` in `engine/tests/test_cli.py`.
3. Every existing test of the file still passes unchanged.

**Verify:** `bash scripts/test-engine.sh tests/test_track_reply.py tests/test_cli.py`

## Task 5
**`muster interrupt <card>`: stop the agent's turn**

**Exists because:** Home cannot stop a turn of a terminal agent; the person must open the terminal and press Esc. The design's Stop button needs one guarded engine command.

**Model:** sonnet

**Files:** `engine/muster/multiplexers/__init__.py` (the docstring), `engine/muster/multiplexers/herdr_core.py`, `engine/muster/multiplexers/herdr.py`, `engine/muster/multiplexers/orca.py` (only as step 3 says), `engine/muster/track.py`, `engine/muster/cli.py`, `engine/tests/test_track_interrupt.py` (new), `engine/tests/test_herdr_core.py`, `engine/tests/test_multiplexers.py`, `engine/tests/test_cli.py`. Patterns: `press` in `herdr_core.py` (line 230) and `herdr.py` (line 174) for an optional multiplexer function; `track.reply` (line 448) for the guards and the printed lines; `engine/tests/test_track_approve.py` for a test file of a guarded key press; `test_only_the_two_herdr_modules_press` (`test_multiplexers.py` line 60).

**Takes:** `chat.INTERRUPT` (Task 2).

**Gives:** the command `muster interrupt <card> [--session <id>]` (prints one line; exit 0 only when the turn was stopped) and `track.interrupt_to(run, now, presence=None) -> dict | None` (Task 6 calls it).

**Steps, test first:**

1. Multiplexer function `interrupt(pane_id)`, optional, documented in the `__init__.py` docstring beside `press`: "`interrupt(pane)`: optional. Presses the agent's stop key and returns when the multiplexer saw the turn stop; raises `core.CommandError` when it did not. Only `muster interrupt` calls it."
   - `herdr_core.py`: `def interrupt(pane_id)`: when `agent(pane_id) is None` raise `core.CommandError(f"herdr-core: no agent in {pane_id}; nothing pressed")`; then read the status once more, as late as possible: `if agent(pane_id).get("agent_status") != "working": raise Blocked(f"herdr-core: {pane_id} is not working; nothing pressed")` (a dialog can open between the caller's check and this key, and Esc in a dialog denies it: learnings lines 816 and 1195; `Blocked` is the class this file already raises in `prompt`). Then run it the way `press` runs `hc keys` in this file (it calls `core.run` with the whole argv; the `hc()` helper adds its own `--json`, so do not pass `--json` through `hc()`): `core.run(["hc", "interrupt", pane_id, "--json", "--timeout", "10"], timeout=30)`, and read the JSON it printed the way `press` reads its output; when its `outcome` is not `"stopped"` raise `core.CommandError(f"herdr-core: the stop key did not stop {pane_id}: {outcome}")`. Checked 2026-12-17: `hc interrupt <t> --json` prints `{"key":"esc","outcome":"stopped"}`; `hc interrupt --help`: "Press the stop key and report what happened", `--timeout` "Seconds to watch for an effect (default 10)". Test in `test_herdr_core.py` with the `w` fixture (line 15), the way the `hc send` tests assert `w.calls[-1]` (lines 266 to 283); add a branch for the verb `interrupt` to `hc_cmd` in `engine/tests/fake_herdr_core.py` (it branches on the verb and already asserts `--json`), answering `{"key": "esc", "outcome": <a settable attribute of the world, default "stopped">}`. Tests: the argv is exactly `["hc", "interrupt", "t1", "--json", "--timeout", "10"]`; an outcome other than `stopped` raises `core.CommandError`; no agent raises and runs no `hc interrupt`; an agent whose status is `blocked` or `idle` raises `Blocked` and runs no `hc interrupt`.
   - `herdr.py`: `def interrupt(pane_id)`: `result("agent", "send-keys", pane_id, "esc")` (the form `press` uses; `herdr agent send-keys --help`: "Use esc as the canonical Escape key name"), after the same late check: read the pane's agent with this file's `agent(pane_id)` and raise `Blocked` unless its `agent_status` is `"working"`. Write a new test in `test_multiplexers.py` that patches `herdr.result` (as the tests at its lines 36 to 65 patch it) and asserts the call `("agent", "send-keys", "p1", "esc")` for a working agent and no call for a blocked one.
2. In `test_multiplexers.py` add `test_only_the_two_herdr_modules_interrupt`, a copy of `test_only_the_two_herdr_modules_press` for the name `interrupt`.
3. `orca.py` gets `interrupt` only when `engine/tests/contract/chat/gate.json` has `"interrupt": "pass"` under `orca`; then write it with the exact command the gate's `notes` records, and name the test of step 2 for what is true. With `not-run` or `fail`, change nothing in `orca.py`.
4. `track.py`, after `reply_to`:

```python
def interrupt_to(run, now, presence=None):
    """The session whose turn a Stop may end, or None. Only a working session with no dialog open: Esc in a dialog
    denies it and ends the whole turn (docs/learnings.md, "A denied Claude approval")."""
    from . import chat, multiplexers  # lazy, as in reply_to

    presence = presence or worktree_presence(run)
    target = reply_to(run, now, presence)
    if target is None or answer(run, now, presence)["state"] not in ("working", "quiet"):  # quiet: maybe stuck in a turn
        return None
    name = target["address"]["multiplexer"]
    if (name, target.get("agent")) not in chat.INTERRUPT:
        return None
    try:
        mux = multiplexers.get(name)
    except Exception:  # noqa: BLE001 - a multiplexer name this engine does not know
        return None
    return target if callable(getattr(mux, "interrupt", None)) else None
```

   Read `reply_to` and `approve_of` first and keep their style. `multiplexers.get` raises `ConfigError` for an unknown name; keep `except Exception` as written.
5. `track.interrupt(args)`, a sibling of `reply` with the same `say` helper and the same order of guards. The lines it prints, exactly: `Not stopped: this is not a Full access run` (the run does not load, is not ours, or is retired); `UNAVAILABLE` (the same constant `reply` prints, at both places `reply` checks presence); `Not stopped: the agent is not working, has a dialog open, or Stop is not available for its terminal` (`interrupt_to` is `None`); `Not stopped: this chat is of another session of the agent. Load the page again.` (`args.session` is given and is not the target's `session`); `Not stopped: the agent's session is gone` (`alive` is false, before and after `mux.agent(pane)`, or `mux.agent(pane)` is `None`); `Not stopped: the agent is not working` (`mux.agent(pane).get("agent_status") != "working"`); `Not stopped: a dialog is open in the agent's terminal` (`mux.agent(pane).get("agent_status") == "blocked"`, checked before the not-working line, or `multiplexers.Blocked` raised); then `mux.interrupt(pane)` and `Stopped.` with exit 0; any other exception: `core.log("track", f"{args.card} interrupt: {' '.join(str(error).split())}")` and `Stop could not be confirmed: look at the agent's terminal`. Pop `HC_TERMINAL_ID` first, as `reply` does.
6. `cli.py`: `"interrupt": ("track", "interrupt")` in `SUBCOMMANDS`; a parser `interrupt` with the positional `card` and the optional `--session`, help `"press the stop key of a Full access run's working agent"`. `test_cli.py`: add `["interrupt", "c1"]` and `["interrupt", "c1", "--session", "s1"]` to `test_parser_accepts` and `"interrupt"` to `WIRED`.
7. `engine/tests/test_track_interrupt.py`: copy the fixtures and helpers of `test_track_reply.py` (its `Fake` gains `interrupt(self, pane)` that records `("interrupt", pane)`; a second fake class without `interrupt`). Monkeypatch `chat.INTERRUPT` to `frozenset({("herdr-core", "claude")})`. One test for each printed line above, each asserting the exit code, the line, and that `fake.calls` holds an `interrupt` only in the `Stopped.` case. Also: a run whose state is `quiet` (see how `test_track_sessions.py` or `test_status.py` ages a working session to quiet) is stopped; the `--session` line with a wrong id, and a right id stops; a `Blocked` raised by the fake's `interrupt` prints the dialog line; a session in state `asking` gives the `interrupt_to` line; an open permission request gives it (make the request the way `test_track_reply.py` makes one for its "dialog open" test); a pair not in `chat.INTERRUPT` gives it; the fake without `interrupt` gives it.

**Verify:** `bash scripts/test-engine.sh tests/test_track_interrupt.py tests/test_herdr_core.py tests/test_multiplexers.py tests/test_cli.py`

## Task 6
**`muster status --json` names a run's chat**

**Exists because:** Home learns everything about a run from `muster status --json`, and for a Full access run it prints no multiplexer. Without a `chat` key Home cannot know that a run has a terminal chat, or whether many lines and Stop are proven there; Home never decides that by itself.

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/test_track_approve.py`, `engine/tests/test_track_reply.py`, `engine/tests/contract/status/*.json`, `docs/surfaces.md`, `home/contract.test.js`.

**Takes:** `chat.session_of` (Task 3; it already returns `None` for an id that fails `chat.ok_id`), `chat.LINES`, `chat.INTERRUPT` (Task 2).

**Gives** (Task 7 reads it): on each run of kind `full-access`, `"chat"`: `null` when `chat.session_of(card)` is `None`; else `{"id": <the session's "session">, "agent": <its "agent">, "lines": (multiplexer, agent) in chat.LINES, "interrupt": (multiplexer, agent) in chat.INTERRUPT}`. On a Sandboxed run: `"chat": null`.

**Steps, test first:**

1. Tests beside the existing tests of the `reply` and `approve` keys: a Full access run with a terminal session record prints the object (with `chat.LINES` and `chat.INTERRUPT` monkeypatched to hold, then not hold, the pair); with a relay session, with no session, and for a Sandboxed run it prints `null`.
2. `status.py` `ours`: add the key immediately before `"approve"` in the dict it returns. `entry`: add `"chat": None` immediately before `"approve": None`. Existing tests assert the last keys of a run in order (`test_status.py`: `list(run)[-9:]`; `test_track_approve.py` and `test_track_reply.py`: `[-4:]` or `[-3:]`): run them, and where one fails because `chat` moved a key out of its window, put `"chat"` into that expected list at its real place. Change no other expectation.
3. Every fixture under `engine/tests/contract/status/` that has a `"reply"` key on a run gets `"chat": null` beside it; in `files.json`, the run whose `"reply"` is `true` (line 94) gets `"chat": {"id": "5f0c2a9e-0000-4000-8000-000000000001", "agent": "claude", "lines": true, "interrupt": true}`. If a test regenerates or compares these fixtures (`engine/tests/test_contract.py`), make it pass by its own rules.
4. `home/contract.test.js` test "status: the fixtures carry the version and the keys Home reads": add `"chat"` to its `RUN` key list (the list that holds `"reply"`).
5. `docs/surfaces.md`: where the run keys `reply` and `approve` are described, add `chat` with the shape above and one sentence: "A new key needs no new API number; a surface that does not know it ignores it." Do not change `api` (it stays 3; `docs/surfaces.md` line 52: the number changed only for renames).

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_surfaces_doc.py && node --test home/contract.test.js`

## Task 7
**Web Home: the routes of a terminal chat**

**Exists because:** the Chat tab, its stream and its two posts are wired only to a relay (`relayOf`). Without this task a terminal session has no Chat tab and nothing to send to.

**Model:** sonnet

**Files:** `home/model.js`, `home/actions.js`, `home/server.js`, `home/model.test.js`, `home/reply.test.js`, `home/server.test.js`. Patterns: `replyArgv` (`model.js` line 313) and `reply` in `actions.js` (line 80) with `reply.test.js`; the chat routes in `server.js` (`CHAT` lines 72 to 84, `relayOf` line 128, `GET /chat/events` lines 257 to 293, the chat POST block lines 297 to 320) with `server.test.js` lines 399 to 440 (`chatSetup`, `open`, `dataOf`) and `fakeStream` in `home/fake.js` (line 35).

**Takes:** the `chat` key of a run (Task 6); the commands `muster chat watch <card>` (Task 3), `muster reply` (Task 4), `muster interrupt <card>` (Task 5).

**Gives** (Task 8 draws from it): the object the server passes to `trackPage` as `relay` for a terminal chat: `{ id: <chat.id>, state: <"working" | "blocked" | "idle">, why: null, kind: <chat.agent>, cwd: <the row's worktree path>, term: true, card: <the run's card>, lines: bool, interrupt: bool, reply: <the run's reply boolean> }`. The place the stream gives `pieces` is `{ ...at, chat: relay.id, term: true, interrupt: relay.interrupt }`.

**Steps, test first:**

1. `model.js` `runs()` (line 225): add to the mapped run `chat: r.chat && typeof r.chat === "object" && str(r.chat.id) && str(r.chat.agent) ? { id: r.chat.id, agent: r.chat.agent, lines: r.chat.lines === true, interrupt: r.chat.interrupt === true } : null`. Add beside `replyArgv`: `export const interruptArgv = (run, session = null) => ({ argv: ["interrupt", run.card, ...(session ? [`--session=${session}`] : [])] });` and `export const chatState = (s) => (s === "working" || s === "quiet" ? "working" : s === "asking" ? "blocked" : "idle");`. Give `replyArgv` a third parameter `session = null` that appends `--session=<id>` the same way; its two existing callers pass nothing. Tests in `model.test.js` beside the tests of `reply`/`approve` parsing: a good object, `null`, a string, an object with no id; `chatState` for `working`, `quiet`, `asking`, `idle`, `waiting`, `ready`, `""`; both argv builders with and without a session.
2. `actions.js` (its object is spread into the loader core by `load.js`, and `server.js` calls that core as `core`): give `reply` an option `session = null` in its options object and pass it to `replyArgv(of, text, session)`. Add `interrupt(card, { on = null, call, session = null } = {})`, a copy of `reply` with these differences: the refusal for a run that is missing or has no `chat` or whose `chat.interrupt` is false is `"That agent cannot be stopped from here now."`; it runs `interruptArgv(of, session).argv` through `engine(this, A, argv, "interrupt", 60000, on, call)`. `home/load.test.js` holds the list of actions `actions.js` defines (near its line 698, where it looks for `async approve(`): add `interrupt` there the same way. If `home/fake.js` has a stand-in core with a `reply` stub, add an `interrupt` stub beside it. Tests in `reply.test.js` (its `setup()`): the argv is `["interrupt", card]`; the refusal; the unavailable-worktree refusal.
3. `server.js`:
   - `const termOf = (row) => { const run = row.run, c = run?.chat; return !c || row.item.worktreeUnavailable || unavailable(run) ? null : { id: c.id, state: chatState(run.state), why: null, kind: c.agent, cwd: row.item.path, term: true, card: run.card, lines: c.lines, interrupt: c.interrupt, reply: run.reply }; };` (`row.run` is the run, as `relayOf` reads it; import `chatState` from `model.js`) and `const chatOf = (row) => relayOf(row) ?? termOf(row);`. A relay wins when a track has both.
   - Replace `relayOf(...)` with `chatOf(...)` in `trackView` (line 134), in `GET /chat/events` and in the chat POST block. Keep the variable name `relay`.
   - `GET /chat/events`: when `relay.term`, the stream is `A.stream("muster", ["chat", "watch", relay.card])`; everything else (403, 404 on a `chat` id that is not `relay.id`, 429 at 4 streams keyed by `relay.id`, the `pieces` mapping with `{ ...at, chat: relay.id, term: true, interrupt: relay.interrupt }` as its place, the 100 ms throttle, `gone` at the end) stays one code path.
   - The chat POST block, when `relay.term`, after the two existing checks ("That chat is gone." and the `chat` id compare): `/chat/send`: an empty text answers `"Not sent: the message is empty"`; else `const r = await core.reply(relay.card, form.get("text"), { on: null, call, session: relay.id })` (the existing `POST /reply` handler passes `on: null` the same way), and answer `r.refused ?? (r.done.bad ? r.done.text : "")` (read how `POST /reply` turns its result into words and do the same). `/chat/stop`: the same with `core.interrupt(relay.card, { on: null, call, session: relay.id })`. Any other chat path: `answer("This agent runs in a terminal. That action is for a relay session.", 400)`. The `checkWorktree` call before it stays as it is.
4. Tests in `server.test.js`, built on `chatSetup` with a full-access run that has a `chat` (push it into `f.store.get("forge.muster.").files.runs` as `reply.test.js` does) and no relay: the Track page has the Chat tab; `GET /chat/events?…&chat=<id>` starts the stream with the args `["chat", "watch", card]` and sends a piece for an event of the fake stream; a wrong `chat` id is 404; `POST /chat/send` runs `muster reply <card> --text=… --session=<chat id>` with the text's newlines kept; `POST /chat/stop` runs `muster interrupt <card> --session=<chat id>`; a run in state `quiet` draws the chat as working; `POST /chat/end` answers 400 with the words above; a run with `chat: null` has no Chat tab; a track with a relay and a `chat` uses the relay.

**Verify:** `node --test home/model.test.js home/reply.test.js home/server.test.js home/track.test.js`

## Task 8
**Web Home: the Chat tab of a terminal session, its states, and the phone fix**

**Exists because:** the Chat tab draws relay controls (End session, Restart) that a terminal session does not have, and it never turns Send or Stop off. The design says each control is always drawn, and is off with its reason when it cannot run.

**Model:** sonnet

**Files:** `home/model.js` (`termControls`, `TERM_OFF`, and `EMPTY.chatTextTerm`), `home/chat-page.js`, `home/chat.js`, `home/page.js` (CSS only), `home/chat-page.test.js`, `home/chat.test.js`, `home/model.test.js`, `home/track.test.js`. Patterns: `statusHtml` and `chatTab` in `chat-page.js` (lines 33 to 39 and 155 to 160); the `CASES` table of `home/row-action.test.js` (a table that a test walks through the real code); the approved pages in `docs/decisions/2026-12-17-terminal-chat-mockup/` (`working.html`, `asking.html`, `question.html`: open them, they are the target).

**Takes:** the `relay` object with `term: true`, and the stream's place with `term` and `interrupt` (both Task 7; this task changes nothing in `server.js`).

**Steps, test first:**

1. `model.js`: the one table of the controls.

```js
// The Send and Stop of a terminal chat (docs/decisions/2026-12-17-terminal-chat.md): always drawn; null means it can run, a string is why not.
export const TERM_OFF = { dialog: "A dialog is open in the terminal. Answer it first.", gone: "The agent's session has ended.", noStop: "Stop is not available for this agent's terminal.", idle: "The agent is not working.", stopDialog: "Stop is off while a dialog is open." };
export const termControls = (state, caps) => ({
  send: state === "gone" ? TERM_OFF.gone : state === "blocked" ? TERM_OFF.dialog : null,
  stop: state === "gone" ? TERM_OFF.gone : state === "blocked" ? TERM_OFF.stopDialog : !caps.interrupt ? TERM_OFF.noStop : state !== "working" ? TERM_OFF.idle : null,
  hint: state === "working" ? "It is typed into the terminal when this turn ends." : "",
});
```

   Test in `model.test.js`: a table of every `state` in `["working", "blocked", "idle", "starting", "gone"]` times `interrupt` true and false, with the expected `send` and `stop` for each of the ten rows written out, walked through `termControls`.
2. `chat-page.js`:
   - `statusHtml(state, why, place)`: when `place.term`, draw from `termControls(state, { interrupt: place.interrupt !== false })`: `<div class="stop" id="status" data-send-off="<esc(send ?? "")>">`, a label (`working` with `I.stop`; `waiting for your answer` for `blocked`; `The agent's session has ended` for `gone`; none for the rest), `<span class="grow"></span>`, the stop reason as `<span class="mono">…</span>` when `stop` is a string and the state is not `idle`/`starting`, and the Stop form: `post("/chat/stop", f, "Stop", "pill sm")` when `stop` is null, else the same button with `disabled` and `title="<reason>"` and no form. No Restart. For a relay (`!place.term`) the function is unchanged.
   - `fields(place)` already carries `chat`; nothing changes there. `pieces` passes `place` to `statusHtml` already. For `place.term`, a `state` event with `blocked` also returns `row("n-" + ++s.n, "The agent waits for your answer.")`, once per change to `blocked` (keep the last state in `s`, the object `chatState()` of this file makes: add a field `last: null` to it; read `pieces` whole first, it is 50 lines).
   - `chatTab({ place, relay })`: when `relay.term`: pass `{ ...place, term: true, interrupt: relay.interrupt }` to `statusHtml`; the textarea gets `placeholder="Message <kind>…"` plus, when `termControls(...).hint`, a space and the hint; when `send` is a string the textarea and the Send button get `disabled` and the placeholder is the reason; `#meta` shows `<kind> · terminal`; no `<div class="endrow">`; the empty-log invite text is `EMPTY.chatTextTerm`, a new string key in `EMPTY` of `model.js` beside the function `chatText`: `"What the agent says in its terminal shows here."`. When `relay.reply === false` and the state is not `blocked` or `gone`, Send is off with `"A message cannot be sent to this agent now."`. For a relay the output is byte for byte what it is today (the existing tests hold that).
3. `chat.js`: after `draw` puts a piece with the id `status` in place, read `document.getElementById("status")?.dataset.sendOff`; when that attribute exists (a terminal chat): set `disabled` on the send form's textarea and button to `!!value`, and set the textarea's `placeholder` to the value when it is non-empty, else to the placeholder the page was drawn with (save it once in `textarea.dataset.ph`). Read `chat.js` whole first (74 lines) and `home/chat.test.js` for how it is tested, and add tests there: a `status` piece with `data-send-off="x"` disables both and shows `x`; one with `data-send-off=""` enables both and restores the placeholder; a relay `status` piece (no attribute) changes nothing.
4. `page.js` CSS, the narrow rail (line 112, inside `@container track (max-width:820px)`): after the rule `.rstate>p,.rstate>.rq{display:none}` add `.rstate>.ask{grid-column:1/-1;padding-left:0}`. Nothing else in that line changes. Test in `track.test.js`: the page's CSS holds that rule text. Then check by eye: `node docs/decisions/2026-12-17-terminal-chat-mockup/make.mjs` draws the mockup pages again from your code (it imports `home/page.js` and `home/chat-page.js`; edit its absolute paths to this checkout if it fails to import, and do not commit that edit); when `command -v playwright` finds it, `playwright screenshot --viewport-size=390,844 file://$PWD/docs/decisions/2026-12-17-terminal-chat-mockup/question.html "$TMPDIR/q.png"` must show the question block full width under the headline (with no playwright, skip the look and say so in your report). Do not commit regenerated mockup files: `git checkout -- docs/decisions/2026-12-17-terminal-chat-mockup` afterwards.
5. Tests in `chat-page.test.js`: for `relay = { id: "s1", state, kind: "claude", cwd: "/w", term: true, interrupt, reply: true }`, walk the same ten rows as step 1 through `chatTab` and assert for each: the Stop button is there; it is inside a `/chat/stop` form exactly when `stop` is null; `disabled` on the textarea exactly when `send` is a string; the reason text is in the HTML; never `/chat/end`, never `/chat/restart`. Feed `{ kind: "state", state: "blocked" }` through `pieces` with a `term` place: one `status` piece and one row with the waiting words; feed it twice: one row. Every value through `esc`: a `kind` of `<i>x` shows escaped. The existing relay tests pass unchanged.
6. `track.test.js`: a Track page with a terminal chat and an open permission request on the row draws the request's Answer block inside `<aside class="rail">` (it is `under`; this holds today, the test keeps it), with the Chat tab first in `nav.tabs`.

**Verify:** `node --test home/model.test.js home/chat-page.test.js home/chat.test.js home/track.test.js home/server.test.js`

## Task 9
**The records: manual, agent rules, glossary**

**Exists because:** `AGENTS.md` and `home/AGENTS.md` are what the next agent reads; they say today that the Chat tab is a relay's only. `GLOSSARY.md` says the same under Relay. A stale rule there makes the next change wrong.

**Model:** sonnet

**Files:** `docs/muster/reference.md`, `home/AGENTS.md`, `AGENTS.md`, `GLOSSARY.md`, `docs/learnings.md`.

**Steps:**

1. `docs/muster/reference.md`, the table under `## Commands` (lines 16 to 48): add rows for `muster chat watch <card>` ("prints the chat of a Full access run's terminal agent as JSON lines in the shape of `muster relay watch`, read from the agent's own session file, then follows it") and `muster interrupt <card>` ("presses the stop key of a Full access run's working agent; refused when a dialog is open or Stop is not proven for that terminal"), in the style of the `reply` and `approve` rows (lines 47 and 48). In the `reply` row add: "Keeps the message's lines where `engine/tests/contract/chat/gate.json` proves a paste of many lines; else one line."
2. `home/AGENTS.md`, in the paragraph that describes the Chat tab: say that a Full access run with a `chat` key and no relay has the Chat tab too (`termOf` and `chatOf` in `server.js`); its stream is `muster chat watch <card>`; `POST /chat/send` runs the loader core's `reply` and `POST /chat/stop` its `interrupt`; the other chat posts answer 400; Send and Stop are always drawn and `termControls` in `model.js` says when each is off and why; the chat id of a terminal chat is the agent's session id; a request is answered in the rail's Answer block (`under`), and on a narrow screen that block is full width in the strip. Add `interrupt` to the sentence that lists the engine actions of `actions.js`. Add to the list under "The lock, each control with the threat it stops": "`POST /chat/stop` for a terminal chat runs `muster interrupt` with no release code and no confirm. Accepted: it ends one turn and loses no work, the run is found from the server's own rows, and the same person can already type into that agent."
3. `AGENTS.md` (root): one sentence in the first long bullet list, after the relay sentence: "A Full access session in a terminal has a chat in web Home too: `muster chat watch` reads the agent's own session file (`engine/muster/chat.py`, one reader for each file format, samples and live proofs in `engine/tests/contract/chat/`), `muster reply` keeps a message's lines and `muster interrupt` stops a turn only where `gate.json` there has a pass (design `docs/decisions/2026-12-17-terminal-chat.md`)."
4. `GLOSSARY.md`: in **Relay** (line 190) replace "Only Full access sessions run on it, and web Home's Chat tab shows them." with "Only Full access sessions run on it." Add an entry, in the file's format, directly after the **Relay** entry: "**Chat tab**: The tab of web Home's Track page that shows what the agent of a Full access session says and takes a message for it: a relay session over ACP, a terminal session from the agent's own session file." with no `_Avoid_` line.
5. `docs/learnings.md`: add under the newest `muster:` section, in the file's "what happened → what to do" form, one line for each surprise Task 1's `notes` recorded (a `fail`, or a `not-run` with its reason), one line each for the two facts `notes` holds about Stop (what `hc interrupt` does at an open dialog; what happens to a queued message when the turn is stopped), and this one: "- muster: a bare `pi` started by `hc run` in a scratch folder failed its model login (no provider key in that terminal's environment) → start pi with `--provider` and `--model` from `PI_PROVIDER` and `PI_MODEL` for a live proof, as `multiplexers/herdr-app.md` does."

**Verify:** `grep -q 'muster chat watch' docs/muster/reference.md && grep -q 'muster interrupt' docs/muster/reference.md && grep -q 'termControls' home/AGENTS.md && grep -q 'Chat tab' GLOSSARY.md && bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_surfaces_doc.py`

## Not in this plan

- A chat for a session with no run (issue #731).
- Answering a request inside the chat log for a terminal session, a popover, sub-agent messages, pictures, thinking text, history before the last 200 events, secret removal on the stream beyond `redact`, Sandboxed role runs (the design's cuts).
- `interrupt` for the relay multiplexer: `muster relay cancel` is its Stop already.
- A guard for Stop while a message from Home is queued in the agent: Task 1 records what the agent does then; a guard is its own design if that record shows lost or merged text.
