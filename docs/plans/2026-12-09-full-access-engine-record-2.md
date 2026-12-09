# Reply and Answer from Home for a Full access run

**Goal:** point 8 of the design. From Home (the Herdr mod and web Home) the human can (a) send a Reply, which is text typed into the terminal of a Full access run's agent, and (b) answer a question dialog or an approval of that agent with a tap. The local dialog stays on screen and the first answer wins.

**Design:** `docs/decisions/2026-12-09-full-access-engine-record.md`

**Branch:** `feat/full-access-engine-record-2`

**Verify the whole feature:** `bash scripts/test-engine.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js home/*.test.js && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash hooks/track.test.sh && bash hooks/session-start.test.sh && bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh`

Points 1 to 7 and 9 to 11 of the design are merged (PR #454). This plan builds point 8 only.

**Rules for every task**

- Read `AGENTS.md` first. For a change under `engine/` read `engine/AGENTS.md`; under `herdr/mods/forge/` read `herdr/mods/forge/AGENTS.md`; under `home/` read `home/AGENTS.md`.
- Engine tests run only through `bash scripts/test-engine.sh <files>`. Never run pytest from the repository root.
- New text uses the words of `GLOSSARY.md`. `bash hooks/glossary.test.sh` must pass.
- No AI attribution in a commit message.
- A hook never fails the agent: every new path in a hook or an extension ends silently on any error.
- Nothing is ever typed into an open dialog (design, "Cut and why"). A Reply is sent only when the engine's own state says no dialog is open.

**How the parts fit** (read once; each task repeats what it needs)

```
Reply:   Home --(muster reply <card> --text=…)--> track.reply --> multiplexer prompt()/queue() --> the agent's terminal
Answer:  agent's dialog opens
           Claude:  hooks/track.sh PermissionRequest  (held in the foreground)
           pi/omp:  pi/extensions/track.ts sender.hold() --> hooks/track.sh PermissionRequest (held)
         track.sh --> muster hook permission --> events.hook --> track.hooked(ask) + bridge.wait
         bridge.wait makes a request (kind question or permission) on the run's card and polls it
         Home shows the request (it already draws requests) --> muster decisions answer <id> …
         bridge.wait prints {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": …}}
           Claude reads it as the hook's decision.  track.ts reads it and acts (omp: steer message or
           resolveToolApproval; pi: ends its own forge_ask dialog).
         Answered in the terminal first: Claude or track.ts ends the held hook (SIGTERM); the request goes stale.
```

**Choices this plan makes beyond the design** (the build adds them to the design's `## Deviations`)

- Reply is a new command, `muster reply <card> --text <text>`, and a new last key `reply` (true or false) on every run of `status --json`. Home shows Reply when it is true. It is not a request: a request is answered once, and a Reply can be sent again and again.
- A Reply is refused while the run has an open question or permission request, whatever the session file says: two parallel tool events can make a session read `working` with its dialog still open.
- Orca's `find` and `agent` take a terminal handle: that is the address `hooks/track.sh` saves in Orca.
- `hooks/track.sh` ends muster's wait when its parent (the agent) is gone, so a dead agent leaves no request with buttons.
- No Reply at `ready`, `quiet`, `ended-session`, `merged` or `ended`: the design lists `waiting`, `working`, `idle` and Codex's question.
- A new multiplexer function `queue(pane, text)`: `prompt()` demands proof that a turn started, and an agent that works starts no turn for a queued text.
- The 10 minute deny of `bridge.poll` does not apply to a Full access run: a deny from the hook would close the dialog the human may be reading. The hook waits as long as a question does and then ends with no output.
- A subagent's permission prompt of a Full access run is reported, not held: Claude shows that dialog only after the hook returns (`docs/learnings.md`, "muster: actionable decisions").
- A request of a Full access run records its session, and a prompt event ends only the requests of its own session: one worktree can have more than one session.
- pi's own ask tool is named `forge_ask`.
- The Reply text is put on one line (each run of white space becomes one space): a newline pasted into a terminal can submit half a message.

## Task 1
**A multiplexer can type into an agent that works**

**Exists because:** `prompt(pane, text)` of each multiplexer raises `core.CommandError` when it sees no turn start. An agent that works queues the text and starts no turn, so a Reply to a working agent would always read as failed.

**Model:** sonnet

**Files:**
- `engine/muster/multiplexers/__init__.py` (the contract docstring)
- `engine/muster/multiplexers/herdr_core.py`, `engine/muster/multiplexers/herdr.py`, `engine/muster/multiplexers/orca.py` (also `find` and `agent`, step 4)
- Tests: `engine/tests/test_herdr_core.py`, `engine/tests/test_orca.py`, `engine/tests/test_multiplexers.py` (and the fakes `engine/tests/fake_herdr_core.py`, `fake_herdr.py`, `fake_orca.py` if a fake must learn the new command line)

**Interface it gives (Task 2 calls it):** `queue(pane, text) -> None` in each of the three modules. It types one prompt and does not wait for a turn. It raises `multiplexers.Blocked` when the multiplexer refused before it sent anything (a dialog is open), and `core.CommandError` when there is no agent in the pane or the command failed.

**Pattern to follow:** `prompt()` in the same three files (`herdr_core.py` about line 252, `herdr.py` line 116, `orca.py` line 261) and their tests.

**Steps, test first:**
1. Read how `prompt` is tested in `test_herdr_core.py`, `test_orca.py` and `test_multiplexers.py`. Write, for each multiplexer, failing tests: (a) `queue` runs exactly the command line below; (b) the multiplexer's "blocked" error becomes `multiplexers.Blocked`; (c) herdr-core and orca: a pane with no agent raises `core.CommandError` and runs no send. If `test_multiplexers.py` holds a list of the functions each module must have, add `queue` to it.
2. Check each flag against the tool's own help before you write it (root `AGENTS.md` rule): `hc send --help`, `herdr agent prompt --help`, `orca terminal send --help`. Seen on 2026-12-09: `hc send [--wait] [--timeout] <TERMINAL> <TEXT>`; `herdr agent prompt <TARGET> <TEXT> [--wait]` ("If the agent is already blocked, submission is rejected with agent_blocked before any input is sent"); `orca terminal send --terminal <handle> --text <text> --enter [--wait-submit <seconds>]`. When a tool is not on this machine, keep the command line below and say so in your report.
3. Implement.

`herdr_core.py`, after `prompt`:

```python
def queue(pane_id, text):
    """One prompt typed with no wait for a turn: for an agent that works now, which takes it when its turn ends.
    hc's `blocked` refusal sent nothing. A pane with no agent gets nothing typed."""
    if agent(pane_id) is None:
        raise core.CommandError(f"herdr-core: no agent in {pane_id}; nothing sent")
    try:
        send(pane_id, text)
    except core.CommandError as error:
        if kind(error) == "blocked":
            raise Blocked(str(error)) from None
        raise
```

`herdr.py`, after `prompt`:

```python
def queue(pane_id, text):
    """One prompt with no wait: herdr rejects it with agent_blocked, before any input, when a dialog is open."""
    try:
        result("agent", "prompt", pane_id, text)
    except core.CommandError as error:
        if "agent_blocked" in str(error):
            raise Blocked(str(error)) from None
        raise
```

`orca.py`, after `prompt`:

```python
def queue(pane_id, text):
    """One prompt with no wait for a turn start. A pane with no agent gets nothing typed."""
    row = live(pane_id)
    if agent(pane_id) is None:
        raise core.CommandError(f"orca: no agent in {pane_id}; nothing sent")
    try:
        result("terminal", "send", "--terminal", row["handle"], "--text", text, "--enter")
    except core.CommandError as error:
        if "agent_prompt_blocked" in str(error):
            raise Blocked(str(error)) from None
        raise
```

4. Orca: a Full access session's address is not a pane key. `hooks/track.sh` saves `$ORCA_TERMINAL_HANDLE` (the `handle` of Orca's terminal row) as `address.pane`, and today `orca.find(pane)` calls `parse(pane)`, which raises `ValueError` on a string with no `#`, and `orca.agent(target)` reads a string that does not start with `orca:` as a pane title, finds nothing and returns None (so `track.gone` marks a live Orca session gone, and a Reply would read "the agent's session is gone"). Make both take a handle. Failing tests first, in `tests/test_orca.py`, with a terminal row whose `handle` is `term_1`: `orca.agent("term_1")` returns that terminal's agent; `orca.find("term_1")` returns the row; `orca.prompt("term_1", "x")` and `orca.queue("term_1", "x")` send to `--terminal term_1`; a title lookup (`orca.agent("<a title>")`) and a pane key (`orca:…#…#…`) behave as before. Then: in `find(pane)`, first `if not pane.startswith("orca:"): rows = [t for t in terminals() if t.get("handle") == pane]; return rows[0] if rows else None`; in `agent(target)`, in the branch for a target that is no pane key, match `shown(t) == target or t.get("handle") == target`. Read the rest of `agent` (below line 222) and keep it working for a row found by handle. When `orca` is on this machine, check with `orca terminal list --json` that a row's `handle` is what `$ORCA_TERMINAL_HANDLE` holds in that terminal; else write `not proved: orca is not on this machine` in your report.
5. Live check, one line each in your report (or `not proved: <why>`): with an agent that works in a terminal of each multiplexer on this machine, call `queue` (for hc: `hc send -- <terminal> "say hi when you are done"`) and say what the agent did with the text (queued it, or took it at once, or was interrupted). Never invent a result.
6. In the docstring of `multiplexers/__init__.py`, after the `prompt` line, add: `- `queue(pane, text)`: type one prompt and do not wait for a turn (the agent works now and takes it later); raises Blocked when refused before anything was sent, core.CommandError when there is no agent or the command failed.` In the paragraph "What needs a terminal", add `queue` beside `prompt` in the list a chat-thread tool could meet.

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_core.py tests/test_orca.py tests/test_multiplexers.py`

## Task 2
**The engine sends a Reply and says when one may be sent**

**Exists because:** Home has no way to send text to a Full access agent, and it must not decide by itself when that is safe: with a dialog open, sent text picked a wrong option in the spike. The engine's state decides.

**Model:** sonnet

**Files:**
- `engine/muster/track.py`, `engine/muster/cli.py`, `engine/muster/status.py`
- New test file `engine/tests/test_track_reply.py`; also `engine/tests/test_track_walk.py`, `engine/tests/test_cli.py` (the `WIRED` dict near line 99), `engine/tests/test_status.py`, `engine/tests/test_contract.py`
- Fixtures `engine/tests/contract/status/files.json`, `hermes.json`, `release.json`
- `herdr/mods/forge/contract.test.js` (the `RUN` key list near line 76) and `herdr/mods/forge/model.test.js` only where a test names the last key of a run

**Interfaces:**
- Takes from Task 1: `multiplexers.get(name).queue(pane, text)`. Already there: `.prompt(pane, text)`, `.agent(pane)`, `multiplexers.Blocked`.
- Gives to Tasks 7 and 8: the command `muster reply <card> --text <text>` (prints one line; exit 0 when sent, 1 when not), and the last key `"reply": true|false` on every run of `muster status --json`.

**What is already there** (`engine/muster/track.py`): `answer(run, now)` returns `{state, actor, why, text}`. `sessions(card)` returns every session file; one is `{"state": "stopped"|"working"|"asking", "at": float, "agent": str|None, "address": {"multiplexer": str, "pane": str}|None, "ask": {"kind", "text", "options", "nowait": bool, "tool"}|None, "gone": bool}`. `ask.nowait` true is Codex's question tool: it does not wait, and the next text is its answer. In `engine/muster/status.py`, `ours(card, rec, file, now)` builds a Full access run's entry and `entry(...)` builds a Sandboxed one; both end with `"kind"`.

**Steps, test first:**
1. `engine/tests/test_track_reply.py`: import the fixtures and helpers of `engine/tests/test_track_sessions.py` (`from tests.test_track_sessions import QUESTION, card, hook  # noqa: F401`, and the fixture imports that file itself has: `from tests.test_runs import board, clone  # noqa: F401` and `from tests.test_track import tree  # noqa: F401`). They are `card` (a dict `{"card": <id>, "cwd": <worktree>}`), `hook(monkeypatch, card, event, **payload)` and `QUESTION` and a fake multiplexer set with `monkeypatch.setattr(multiplexers, "get", lambda name: fake)` (the pattern of `Mux` in `tests/test_track_walk.py`). Give each hook payload `address={"multiplexer": "herdr-core", "pane": "t1"}`. Call the command with `cli.standalone(["reply", card, "--text", "go on"])` and read the printed line with `capsys`. Failing tests:
   - after `prompt` then `stop` (state waiting): `reply_to` is the session; the command calls `fake.prompt("t1", "go on")`, prints `Sent to the agent.`, returns 0.
   - after `prompt` only (working): the command calls `fake.queue("t1", "go on")` and not `prompt`; returns 0.
   - after `ask` with `QUESTION` (a dialog is open): `reply_to` is None; the command calls nothing, prints a line that starts `Not sent:`, returns 1.
   - after a nowait ask (`hook_event_name="PostToolUse", tool_name="request_user_input", tool_input={}`, event `ask`) then `stop`: the command calls `fake.prompt`; returns 0.
   - a session with no `address`: `reply_to` is None.
   - two sessions, the newer with no address and stopped, the older stopped with an address: the Reply goes to the older one's pane.
   - `fake.agent` returns None: nothing typed, `Not sent: the agent's session is gone`, 1.
   - `fake.prompt` raises `multiplexers.Blocked`: `Not sent: a dialog is open in the agent's terminal`, 1. It raises `core.CommandError`: a line that starts `Delivery could not be confirmed`, 1.
   - `--text "  "`: `Not sent: the message is empty`, 1. `--text "a\nb   c"` sends `"a b c"`.
   - with `monkeypatch.setenv("HC_TERMINAL_ID", "t9")`, the fake's `prompt` sees `"HC_TERMINAL_ID" not in os.environ`.
   - a card with no `run.json` (`cli.standalone(["reply", "t_nope", "--text", "x"])`): `Not sent:`, 1, nothing typed.
   - an open request wins over the session file. After `ask` with `QUESTION`, make an open request on the card with `decisions.create("question", card["card"], questions=[], choices=[])`, then send two `prompt` events with `hook_event_name="PostToolUse", tool_name="Read"` (two parallel tools end; the second one makes the session `working` though the dialog is still open: read `track.hooked`). `reply_to` is None, `status.snapshot()` gives `reply is False`, and the command types nothing. The same with a request of kind `permission`. A request of kind `build` (the Merge request) does not stop a Reply.
   - `status.snapshot()`: the waiting run has `reply is True`; after the dialog ask it is False; `list(run)[-1] == "reply"`.
2. `engine/muster/track.py`: add `import os` at the top, and after `answer`:

```python
REPLY = ("waiting", "working", "idle")  # the states with no dialog open; an asking run takes a Reply only for a nowait ask


def reply_to(run, now):
    """The session whose terminal takes the human's Reply, or None when none may be sent now. The engine's own state
    decides, never the multiplexer's status: with a dialog open, typed text picks an option (spike, 2026-12-09)."""
    from . import decisions  # lazy: decisions imports runs

    if any(r.get("run_card") == run["card"] and r.get("kind") in ("question", "permission")
           for r in decisions.open_requests(orchestrated=True)):
        return None  # a held dialog is open, whatever a parallel tool's event made the session file say
    state = answer(run, now)["state"]
    live = [s for s in sessions(run["card"]) if not s.get("gone")]
    if state == "asking":
        asking = next((s for s in live if s.get("state") == "asking"), None)  # the session answer() names
        found = [asking] if asking and (asking.get("ask") or {}).get("nowait") else []
    elif state in REPLY:
        found = live
    else:
        found = []
    typed = [s for s in found if isinstance(s.get("address"), dict) and isinstance(s["address"].get("multiplexer"), str)
             and isinstance(s["address"].get("pane"), str)]
    return max(typed, key=lambda s: s.get("at") or 0, default=None)


def reply(args):
    """`muster reply <card> --text <text>`: type the human's text into the terminal of the run's agent.
    Prints one line for Home; 0 when it was sent."""
    from . import multiplexers  # lazy, as in gone()

    os.environ.pop("HC_TERMINAL_ID", None)  # inside an hc terminal, `hc send` wraps the text in <hc from="…">

    def say(line, code=1):
        print(line)
        return code

    text = " ".join((args.text or "").split())  # one line: a newline pasted into a terminal can submit half a message
    if not text:
        return say("Not sent: the message is empty")
    try:
        run = runs.load(args.card)
    except (OSError, ValueError):  # no run.json, or a broken one
        run = None
    if not isinstance(run, dict) or not is_ours(run):
        return say("Not sent: this is not a Full access run")
    target = reply_to(run, time.time())
    if target is None:
        return say("Not sent: the agent has a dialog open, or its session has no terminal to type into")
    pane = target["address"]["pane"]
    try:
        mux = multiplexers.get(target["address"]["multiplexer"])
        if mux.agent(pane) is None:
            return say("Not sent: the agent's session is gone")
        if target.get("state") == "working":
            mux.queue(pane, text)
            return say("Sent to the agent. It works now and takes the message when its turn ends.", 0)
        mux.prompt(pane, text)
        return say("Sent to the agent.", 0)
    except multiplexers.Blocked:
        return say("Not sent: a dialog is open in the agent's terminal")
    except Exception as error:  # noqa: BLE001 - core.CommandError, or a multiplexer name this engine does not know
        core.log("track", f"{args.card} reply: {' '.join(str(error).split())}")
        return say("Delivery could not be confirmed: look at the agent's terminal")
```

   Known ceiling, do not fix here: a dialog that makes no request (a Claude subagent's prompt, a Codex approval) can still read `working` after two parallel tool events; then only the multiplexer's own refusal (`Blocked`) stops the text. Write that as a `# ponytail:` comment above `REPLY`.
   `runs.load(card)` is `json.loads((run_dir(card) / "run.json").read_text())`: a missing file raises `OSError` and a broken one `ValueError`.
3. `engine/muster/cli.py`: in `SUBCOMMANDS` add `"reply": ("track", "reply"),` after `"track"`. In `setup`, beside the parser of `track` (find it with `grep -n '"track"' engine/muster/cli.py`), add:

```python
    p = sub.add_parser("reply", help="send the human's text to the agent of a Full access run")
    p.add_argument("card")
    p.add_argument("--text", required=True)
```

   Read how `main()` and `standalone()` treat `track` and `decisions`; `reply` must work as `muster reply` (the files backend) and must return its exit code to the shell. In `engine/tests/test_cli.py` add `"reply": "track.reply"` to `WIRED`.
4. `engine/muster/status.py`: in `ours()` add `"reply": track.reply_to(rec, now) is not None` after `"kind": "full-access"`. In `entry()` add `"reply": False` after `"kind": "sandboxed"`. The surface API number stays 3: a reader that does not know the key ignores it.
5. Fixtures: in `engine/tests/contract/status/files.json`, `hermes.json` and `release.json`, add `"reply": false` as the last key of every run, except the Full access run in `files.json` (card `t_f0a1b2c3`, `run_state` waiting), which gets `"reply": true`. Leave `unknown-api.json` as it is. In `herdr/mods/forge/contract.test.js` add `"reply"` to the end of the `RUN` list. Fix each assertion in `engine/tests/test_contract.py`, `engine/tests/test_status.py` and `herdr/mods/forge/model.test.js` that names the keys or the last key of a run.
6. `engine/tests/test_track_walk.py` (memory rule of this repository: a state rule ships with a walk through real code). Give its `Mux` recording `prompt` and `queue` methods and a switch for what `agent` returns, without a change to what the present steps see. In `test_the_walk`, at one point where the run is `waiting`, one where it is `working` and one where it is `asking` with a dialog, call `cli.standalone(["reply", card, "--text", "go on"])` and assert: prompt at waiting, queue at working, nothing typed at asking. At `ready` assert `seen(...)["reply"] is False`.

**Verify:** `bash scripts/test-engine.sh tests/test_track_reply.py tests/test_track_walk.py tests/test_cli.py tests/test_contract.py tests/test_status.py && node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js`

## Task 3
**The engine holds a dialog of a Full access run as a request and prints Home's answer**

**Exists because:** today `events.hook` returns 0 for a Full access run before it reaches `bridge.wait`, so a dialog of such a run never becomes a request and Home has no button for it.

**Model:** sonnet

**Files:**
- `engine/muster/events.py` (the `track.KIND` branch of `hook`, near line 503), `engine/muster/bridge.py`
- New test file `engine/tests/test_track_answer.py`; also `engine/tests/test_track_sessions.py` (`test_events_hook_does_no_sandboxed_work_for_this_kind`, near line 164, where its words no longer hold), `engine/tests/test_track_walk.py`, `engine/tests/test_bridge.py`

**Interfaces:**
- Gives to Tasks 4, 5 and 6: `muster hook permission`, with the payload on stdin and run from a Full access worktree, records the session as asking, makes one request on the run's card, waits, and prints exactly one line when Home answered: `{"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": D}}`. For a question `D` is `{"behavior": "allow", "updatedInput": {…tool_input, "answers": {"<question text>": "<answer>"}}}`. For an approval `D` is `{"behavior": "allow"}` or `{"behavior": "deny", "message"?: str}`. It prints nothing when the dialog was answered in the terminal (SIGTERM, or the session's next event), and it always exits 0. This is the format `bridge.emit` prints today for a Sandboxed run; do not change it.
- The payload: `tool_name == "AskUserQuestion"` with `tool_input.questions = [{"question": str, "header": str, "options": [{"label": str, "description": str}], "multiSelect": bool}]` makes a request of kind `question`; any other `tool_name` makes kind `permission` with the card `approval_card` builds. A payload may also carry `ask: {kind, text, options}` (pi and omp send it); `track.ask_of` already prefers it for the session file.
- Home needs no change for this: `inbox.requests()` lists every open request, and Home draws a request's buttons by its `run_card`.

**Pattern to follow:** the Sandboxed path lower in the same `hook` function (`if event == "permission": return bridge.wait(git_dir, link, payload)` and the `bridge.settle` call for `prompt`). Read the module docstring of `bridge.py` and the docstring of `bridge.settle` whole. Read in `docs/learnings.md` the section "muster: actionable decisions (issue #17, 2026-10-08)".

**Steps, test first:**
1. `engine/tests/test_track_answer.py`. Use the `card` fixture, `hook` helper and `QUESTION` of `tests/test_track_sessions.py`. Read `tests/test_bridge.py` first: its fixture (near line 20) sets `bridge.POLL` to 0.01, clears `bridge.TERMINATED` and puts pytest's own SIGTERM handler back afterwards; the hook runs in the main thread (`signal.signal` works only there), and a helper thread (`when_open`, near line 45) waits until the request is open and then acts (answers it, or sends the process SIGTERM as line 94 does). Do the same here: patch `sys.stdin` with the `hook` helper in the main thread, start a helper thread that waits for `decisions.open_requests()` to hold the request and then runs the answer command, call the hook, join the thread, and read stdout with `capsys`. Failing tests:
   - event `permission` with `QUESTION`: while the hook waits, the session file has state `asking`, and `decisions.open_requests()` has one request with `kind == "question"`, `run_card == card`, `run["kind"] == "full-access"`, `choices == [["Red", "Blue"]]` and `session == "s1"`. Answer it with `cli.standalone(["decisions", "answer", rid, "--choice", "Red"])`; the hook returns 0 and its stdout is one JSON line whose decision is `{"behavior": "allow", "updatedInput": {…, "answers": {"Which color?": "Red"}}}`.
   - event `permission` with `hook_event_name="PermissionRequest", tool_name="Bash", tool_input={"command": "touch x"}`: the request has `kind == "permission"`, and its `card["why"]` does not contain the word `Claude`. `--allow` prints the decision `{"behavior": "allow"}`; in a second test `--deny --message no` prints `{"behavior": "deny", "message": "no"}`.
   - with `monkeypatch.setattr(bridge, "PERMISSION_DEADLINE", 0)`, a permission of a Full access run prints nothing in its first polls and its request stays `open`: no deny after 10 minutes for this kind. End the test the way `tests/test_bridge.py` line 94 ends a wait (a helper thread sends the process SIGTERM once the request has been open for a few polls), and assert the request is then `stale` and nothing was printed.
   - a payload with `agent_id="a1"` (a subagent's prompt): the hook returns at once, the session is asking, and no request was made.
   - while a question request of session `s1` is open, a `prompt` event with `hook_event_name="UserPromptSubmit"` from session `s2` leaves it open; the same event from `s1` makes it `stale`.
   - a `prompt` event from `s1` with `hook_event_name="PostToolUse"` and the same `tool_name` and `tool_input` as `QUESTION` moves the open request to `done` ("Answered in the pane").
   - event `ask` (not `permission`) still makes no request.
2. `engine/muster/events.py`: replace the `track.KIND` branch of `hook` with:

```python
    if link.get("kind") == track.KIND:  # a Full access run: every event is reported; its own agent's dialog is also held
        session = track.session_name(payload)
        held = event == "permission" and not payload.get("agent_id")  # a subagent's dialog shows only after the hook returns
        try:
            track.hooked(link, "ask" if event == "permission" else event, payload)
            if event == "prompt":  # the terminal may have ended a dialog a held hook still has open
                bridge.settle(link["card"], payload, session=session)
        except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
            log(f"track {event}: {' '.join(str(caught).split())}")
        return bridge.wait(git_dir, link, payload, session=session) if held else 0
```

3. `engine/muster/bridge.py`:
   - `approval_card(name, tool_input, sub=None, agent="Claude")`: use `agent` in place of the literal `Claude` in `f"Claude wants to use {name}"` (the body already has a local named `who`; do not reuse that name).
   - `wait(directory, link, payload, session=None)`. Set `own = link.get("kind") == "full-access"` (the literal, as `decisions.py` line 227 writes it). Pass `agent="The agent"` to `approval_card` when `own`. In the `run` dict the kind becomes `"issue" if "issue" in link else "full-access" if own else "adhoc"`. Add `**({"session": session} if session else {})` to the `decisions.create(...)` call. Leave the rest as it is: for this kind the files `core.PIN_FILE` and `core.WAIT_KIND` do not exist under `directory`, and the code already reads that as none.
   - `poll(rid, tool_input)`: the 10 minute deny must not fire for this kind. Change `permission = req["kind"] == "permission"` to `permission = req["kind"] == "permission" and (req.get("run") or {}).get("kind") != "full-access"`. With that, a permission of this kind takes the branch a question takes: it waits `DEADLINE`, then goes stale and prints nothing.
   - `settle(run_card, payload, before=None, keep=None, session=None)`: in the loop's condition add `and (session is None or req.get("session") == session)`. Add to the docstring: `session: only requests that this session asked (a Full access worktree can hold more than one session).`
   - Add to the module docstring one paragraph: a Full access run (`run.kind == "full-access"`) is held the same way with three differences: no deny at `PERMISSION_DEADLINE`, a subagent's prompt is not held (`events.hook`), and a prompt event ends only its own session's requests.
4. Chat. The design cuts chat messages for a Full access run (#452 is deferred), and `engine/muster/inbox.py` says "Standalone has no chat channel". `hooks/track.sh` runs `muster` (the files backend), so these requests are made in the files backend's store. Check it: read where `decisions.create` writes under each backend (`config.standalone`, `engine/muster/decisions.py`, `engine/muster/files_backend.py`). When the Hermes gateway (`gateway.scan`, `engine/muster/gateway.py` line 88) cannot read a request made by standalone `muster`, write that in your report and change nothing. When it can, add at the top of the `for req in reqs:` loop of `gateway.scan` a skip for a request whose `kind` is `question` or `permission` and whose `run.kind` is `full-access`, with a test in `tests/test_track_answer.py` that such a request is never passed to `gateway.handle`.
5. Fix `test_events_hook_does_no_sandboxed_work_for_this_kind` in `tests/test_track_sessions.py` only where it asserts that `permission` does not wait or that `bridge` is never called; keep every other assertion.
6. `engine/tests/test_track_walk.py`: add one walk step (run the held hook as step 1 says). From a working session send event `permission` with `QUESTION`; assert `seen(card, "asking", "human")` and that `status.snapshot()["requests"]` has a request with this `run_card`; answer it with `cli.standalone(["decisions", "answer", id, "--choice", "Red"])`; assert the decision line was printed; then send `prompt` with `hook_event_name="PostToolUse"`, `tool_name="AskUserQuestion"` and assert `seen(card, "working", "session")`.

**Verify:** `bash scripts/test-engine.sh tests/test_track_answer.py tests/test_track_sessions.py tests/test_track_walk.py tests/test_bridge.py tests/test_events.py`

## Task 4
**Claude's PermissionRequest hook waits for Home's tap**

**Exists because:** `hooks/track.sh` runs everything in a background subshell with its output thrown away, so Claude can never read a decision from it. Codex must stay as it is: while a Codex hook waits, Codex hides its own prompt (design, "Not built").

**Model:** sonnet

**Files:** `hooks/track.sh`, `hooks/hooks.json`, `hooks/track.test.sh`

**Interfaces:**
- Takes from Task 3: `muster hook permission` (payload on stdin) waits and prints the decision line or nothing; `muster hook ask` only reports.
- Gives to Tasks 5 and 6: `bash hooks/track.sh PermissionRequest`, with a JSON payload on stdin whose `agent` is not `codex`, runs in the foreground, prints only what `muster hook permission` printed, exits 0 always, and passes a SIGTERM on to muster. Every other call is as before: in the background, silent.

**Steps, test first:**
1. `hooks/track.test.sh` (read it whole first; it has a fake `muster` that logs its arguments and stdin to `$MLOG`, and `fire()`, which checks silence and exit 0). Make the fake print `{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"}}}` when its arguments are `hook permission`, and make it print `t_1` for `track --cwd …` (today the fake prints nothing there; the real command prints the card id). `fire()` fails on any output, so add beside it a helper `held()` that runs the hook the same way, keeps stdout in a variable and checks exit 0. The existing case `fire PermissionRequest '{"cwd":…,"tool_name":"Bash",…}'` has no `turn_id`, so it is a Claude payload and is now held: replace it with the Claude and Codex cases below. Every other existing case must pass unchanged. Failing cases:
   - `PermissionRequest` with a Claude payload (no `turn_id`) in a linked worktree with a Full access link: stdout is exactly that one line, exit 0, and the log shows `hook permission`.
   - the same when the link file does not exist yet and `routing: on` holds: `muster track` runs first and its card id is not in stdout.
   - `PermissionRequest` with a Codex payload (it has `turn_id`): silent, and the log shows `hook ask`.
   - `PermissionRequest` with `"agent":"pi"` in the payload: held (`hook permission`).
   - event `Ask`: silent, `hook ask`, as before.
   - `PermissionRequest` outside a linked worktree, or with `MUSTER_PANE` set: silent, no `hook` call.
   - a fake `muster` that exits 2 on `hook permission`: `track.sh` still exits 0 (an exit 2 from a PermissionRequest hook is a deny: `docs/learnings.md` line 201).
   - SIGTERM: a fake `muster` that on `hook permission` traps TERM (the trap writes a marker file and exits) and then runs `sleep 30 & wait $!` (a foreground `sleep` would hold the trap back until it ends). Start `track.sh PermissionRequest` in the background, wait until the log shows the call, `kill -TERM` the `track.sh` process, and assert the marker file is there within 5 seconds.
   - the agent dies: start `bash -c 'bash hooks/track.sh PermissionRequest <<<"$1" & sleep 1; kill -9 $$' _ "$payload"` with the same sleeping fake; the marker file is there within 10 seconds (the hook saw that its parent was gone and ended muster).
   - `hooks.json`: the `PermissionRequest` entry has `"timeout": 86400`; the six event names are unchanged.
2. Replace `hooks/track.sh` with:

```bash
#!/usr/bin/env bash
# Reports a session's events to muster for a Full access run. Never fails. Prints nothing and never waits, with one
# exception: a PermissionRequest of an agent whose dialog stays on screen while a hook waits (every agent but Codex) is
# held in the foreground, and prints the decision that Home's tap gave when the tap came before an answer in the terminal.
event="${1:-}"
[ -z "${MUSTER_PANE:-}" ] || exit 0
command -v muster >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || exit 0
payload="$(cat)"
here="$(cd "$(dirname "$0")" && pwd)"
payload="$(jq -c --arg hc "${HC_TERMINAL_ID:-}" --arg he "${HERDR_ENV:-}" --arg hp "${HERDR_PANE_ID:-}" --arg orca "${ORCA_TERMINAL_HANDLE:-}" '
  .at = (.at // now)
  | .agent = (.agent // (if has("turn_id") then "codex" else "claude" end))
  | if $hc != "" then .address = {multiplexer: "herdr-core", pane: $hc}
    elif $he == "1" and $hp != "" then .address = {multiplexer: "herdr", pane: $hp}
    elif $orca != "" then .address = {multiplexer: "orca", pane: $orca} else . end' <<<"$payload" 2>/dev/null)" || exit 0
[ -n "$payload" ] || exit 0
held=0  # Codex hides its own prompt while a hook waits, so its hook only reports
[ "$event" = PermissionRequest ] && [ "$(jq -r '.agent' <<<"$payload")" != codex ] && held=1
report() {
  local cwd gd common no to pid
  cwd="$(jq -r '.cwd // empty' <<<"$payload")"; [ -n "$cwd" ] || cwd="$PWD"
  gd="$(git -C "$cwd" rev-parse --absolute-git-dir 2>/dev/null)" || return 0
  common="$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 0
  [ "$gd" != "$common" ] || return 0
  no="${TMPDIR:-/tmp}/forge-no-track-$(printf %s "$gd" | cksum | cut -d' ' -f1)"  # outside the repository: no opt-in, no write there
  if [ ! -f "$gd/muster-card.json" ]; then
    [ -z "$(find "$no" -mmin -10 2>/dev/null)" ] || return 0
    (cd "$cwd" && bash "$here/dev-loop.sh" 2>/dev/null) | grep -q '^routing: on$' || { : > "$no"; return 0; }
    muster track --cwd "$cwd" >/dev/null 2>&1
    [ -f "$gd/muster-card.json" ] || { : > "$no"; return 0; }
  fi
  jq -e '.kind == "full-access"' "$gd/muster-card.json" >/dev/null 2>&1 || return 0
  case "$event" in
    UserPromptSubmit) to=prompt ;;
    PostToolUse) case "$(jq -r '.tool_name // empty' <<<"$payload")" in request_user_input*) to=ask ;; *) to=prompt ;; esac ;;
    PermissionRequest) [ "$held" = 1 ] && to=permission || to=ask ;;
    Ask) to=ask ;;
    Stop) to=stop ;;
    SessionEnd) to=session-end ;;
    *) return 0 ;;
  esac
  if [ "$to" = permission ]; then  # stdout is muster's alone: the decision, or nothing
    muster hook permission <<<"$payload" 2>/dev/null &
    pid=$!
    trap 'kill -TERM "$pid" 2>/dev/null' TERM INT  # the dialog was answered in the terminal: muster ends its request
    ( while kill -0 "$PPID" 2>/dev/null && kill -0 "$pid" 2>/dev/null; do sleep 2; done
      kill -TERM "$pid" 2>/dev/null ) >/dev/null 2>&1 </dev/null &  # the agent died without a signal: end the request too
    wait "$pid"; wait "$pid" 2>/dev/null  # the first wait returns when the trap runs; the second waits for muster to end
    return 0
  fi
  muster hook "$to" <<<"$payload" >/dev/null 2>&1
}
if [ "$held" = 1 ]; then report 2>/dev/null; else report >/dev/null 2>&1 </dev/null & fi
exit 0
```

   Everything above `held=0` is unchanged. `$PPID` in the watcher is the hook's own parent (bash does not change it in a subshell). The watcher has no stdout of the hook: an agent that waits for the hook's output to close must not wait for the watcher.
3. `hooks/hooks.json`: in the `PermissionRequest` hook object add `"timeout": 86400` after `"command"` (the number `engine/muster/claude.py` line 53 gives the Sandboxed PermissionRequest hook). Change nothing else: Codex reads this file too.
4. Prove it with real sessions, in a scratch linked worktree of a scratch repository whose dev-loop file on main says `routing: on`, with `muster` on the files backend. Load this worktree's hooks, not the installed plugin's: read `claude --help` for the flag that loads a plugin from a folder; when there is none, start Claude with a settings file (`claude --settings <file>`, check the flag in the help) whose `hooks` object is this worktree's `hooks/hooks.json` `hooks` object with `${CLAUDE_PLUGIN_ROOT}` replaced by this worktree's path. For Codex do the same with its own hook settings (`codex --help`). Run:
   - Claude, AskUserQuestion: ask for a question with options Red and Blue. While the dialog is on screen, `muster status --json` lists a request for the run; `muster decisions answer <id> --choice Red` makes Claude go on with Red.
   - Claude, AskUserQuestion answered in the terminal: the request leaves `muster status --json` and no `muster hook permission` process is left (`pgrep -f "muster hook permission"`).
   - Claude, an approval (a Bash command that needs permission): `muster decisions answer <id> --allow` runs it; in a second try `--deny --message "not now"` denies it with that message. In a third try answer in the terminal first: the request goes away.
   - Codex, an approval: the prompt shows in the terminal at once, as before, and no request is listed (the run only reads `asking`).
   Put what you saw, one line for each, in your report. When an agent's program or a multiplexer is not on this machine, or the machine has no network, write `not proved: <why>` for that line. Never invent a result.

**Verify:** `bash hooks/track.test.sh`

## Task 5
**omp: Home answers the ask tool and an approval**

**Exists because:** omp has no hook that can return a decision. Its extension must hold the request itself and act on the answer: a steer message for the built-in `ask`, `ctx.resolveToolApproval` for an approval (both proved in the spike of 2026-12-09).

**Model:** sonnet

**Files:** `pi/extensions/track.ts`, `pi/extensions/track.test.mjs`

**Interfaces:**
- Takes from Task 4: `bash hooks/track.sh PermissionRequest` with the payload on stdin waits; when Home answered it prints one JSON line `{"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": D}}`, else nothing. For a question, `D.updatedInput.answers` is `{"<question text>": "<answer>"}`; for an approval, `D.behavior` is `"allow"` or `"deny"`. A SIGTERM ends the wait (the request goes stale).
- Gives to Task 6: `sender.hold(payload, done) => stop`, and the helpers `questionPayload` and `answerOf` below, all exported from `pi/extensions/track.ts`.

**What is already there:** read `pi/extensions/track.ts` whole (69 lines). `sender.send(event, payload)` fires and forgets. `on(name, run)` wraps a handler: it skips a sub agent (`ctx.agent.kind === "sub"`), builds the base payload `{hook_event_name, session_id, cwd, agent, at}` and sends. For omp today: `tool_call` of `ask` sends `Ask` with the legend text and no options; `tool_approval_requested` sends `Ask`; `tool_approval_resolved` sends `UserPromptSubmit`. No handler returns a value: keep that.

Real events from the spike. An omp `ask`: `{"type":"tool_call","toolName":"ask","toolCallId":"toolu_01…","input":{"html":"<form>\n  <fieldset>\n    <legend>Which color do you prefer?</legend>\n    <label><input type=\"radio\" name=\"color\" value=\"Red\" checked> Red</label>\n    <label><input type=\"radio\" name=\"color\" value=\"Blue\"> Blue</label>\n  </fieldset>\n</form>"}}`. An omp approval: `{"type":"tool_approval_requested","approvalId":"2a2d30f6-…","toolName":"bash","toolCallId":"toolu_01…","prompt":{"full":"Allow tool: bash\nCommand: touch o7e.txt"},"answerable":true}`. Spike results: `pi.sendUserMessage(text, {deliverAs: "steer"})` ended the open ask with the tool result "Ask interrupted by message" and the agent took the text as the answer; a steer sent after the ask was answered in the terminal started a new turn (so a late answer must be dropped); `ctx.resolveToolApproval(approvalId, "once" | "deny")` returned true when it decided and false when the terminal had answered first. Both calls were read from omp's binary, not from a document, so check that each exists before you use it.

**Steps, test first:**
1. `pi/extensions/track.test.mjs` (read it whole; `setup({ omp })` gives `handlers` and `sent` and replaces `sender.send`). Make `setup` also replace `sender.hold` with a fake that pushes `[payload, done]` to a list `held` and returns a `stop` that adds 1 to `stops.n`; give the fake `pi` a `registerTool` that pushes to a list `tools`; and return `{ handlers, sent, held, stops, tools, pi, restore }` (`restore` puts the real `sender.hold` back too). A test sets `pi.sendUserMessage` on the returned `pi` before it calls a handler, and passes `resolveToolApproval` in the object it gives `ctx(...)`. The stdin of the real `sender.hold` is a pipe, which is the shape that lost omp's payload for a detached child that outlives omp (`docs/learnings.md`, "full-access-engine-record"); here omp is alive while the child waits, and step 3 (a) is the proof. Failing tests (omp):
   - `tool_call` of `ask` with the html above and `pi.sendUserMessage` a function: nothing goes through `sender.send`; `held[0][0]` has `hook_event_name: "PermissionRequest"`, `agent: "omp"`, `ask: {kind: "question", text: "Which color do you prefer?", options: ["Red", "Blue"]}`, `tool_name: "AskUserQuestion"` and `tool_input.questions[0]` equal to `{question: "Which color do you prefer?", header: "", options: [{label: "Red", description: ""}, {label: "Blue", description: ""}], multiSelect: false}`.
   - then `held[0][1]({behavior: "allow", updatedInput: {answers: {"Which color do you prefer?": "Blue"}}})` calls `pi.sendUserMessage("My answer to your question: Blue", {deliverAs: "steer"})` once.
   - the ask's `tool_result` (`{toolName: "ask", toolCallId}`) arrives first: `stop` was called once, and a later `done(...)` sends no message. `PostToolUse` is still sent, as today.
   - html with two `<fieldset>` blocks, or with an input that is not a radio: `options` is `[]` (Home then shows only the field for a typed answer).
   - `pi.sendUserMessage` missing: the old `Ask` report goes through `sender.send` and nothing is held.
   - `tool_approval_requested` with the event above and `ctx.resolveToolApproval` a function: held, with `ask: {kind: "approval", text: "Allow tool: bash Command: touch o7e.txt", options: []}`, `tool_name: "bash"`, `tool_input: {command: "Allow tool: bash Command: touch o7e.txt"}`. `done({behavior: "allow"})` calls `ctx.resolveToolApproval("2a2d30f6-…", "once")`; `done({behavior: "deny", message: "no"})` calls it with `"deny"`.
   - `tool_approval_resolved` first: `stop` called; a later `done` calls nothing; `UserPromptSubmit` is still sent, as today.
   - `answerable: false`, or no `approvalId`, or `ctx.resolveToolApproval` missing: the old `Ask` report, nothing held.
   - a sub agent (`ctx({ agent: { kind: "sub" } })`): nothing held, nothing sent.
   - `session_shutdown`: every open hold is stopped.
   - `sendUserMessage` or `resolveToolApproval` throws: nothing reaches the agent (the handler and `done` return normally).
   - the real `sender.hold`, with `TRACK` pointed at a small script: export a settable `sender.script` (default `TRACK`) for this. A script that reads stdin and prints `{"hookSpecificOutput":{"decision":{"behavior":"allow"}}}` makes `done` get `{behavior: "allow"}`; a script that prints nothing never calls `done`; `stop()` ends a script that sleeps (its `close` event fires within 2 seconds).
2. Implement in `pi/extensions/track.ts`. Add to `sender`:

```ts
  script: TRACK,
  // Runs hooks/track.sh PermissionRequest in the foreground: muster holds the dialog as a request, and done() gets the
  // decision when Home's tap came first. stop() ends the wait (the dialog was answered here): muster ends the request.
  hold(payload: Record<string, unknown>, done: (decision: any) => void): () => void {
    try {
      const child = spawn("bash", [sender.script, "PermissionRequest"], { stdio: ["pipe", "pipe", "ignore"], cwd: (payload.cwd as string) ?? process.cwd() });
      let out = "";
      child.stdout.on("data", (d: unknown) => { out += String(d); });
      child.on("error", () => {});
      child.on("close", () => {
        try {
          const decision = JSON.parse(out).hookSpecificOutput?.decision;
          if (decision) done(decision);
        } catch {}
      });
      child.stdin.on("error", () => {});
      child.stdin.end(JSON.stringify(payload));
      child.unref(); // the wait must not keep pi or omp alive: session_shutdown stops every hold, and hooks/track.sh ends by itself when its parent is gone
      (child.stdout as any).unref?.();
      return () => { try { child.kill("SIGTERM"); } catch {} };
    } catch {
      return () => {};
    }
  },
```

   and export these helpers:

```ts
// The payload fields that make muster's request for one question (engine/muster/bridge.py reads tool_name and tool_input;
// engine/muster/track.py keeps `ask` in the session file).
export const questionPayload = (text: string, options: string[]) => ({
  ask: { kind: "question", text, options },
  tool_name: "AskUserQuestion",
  tool_input: { questions: [{ question: text, header: "", options: options.map((label) => ({ label, description: "" })), multiSelect: false }] },
});
// The one answer of a question decision, or undefined.
export const answerOf = (decision: any): string | undefined => {
  const a = Object.values(decision?.updatedInput?.answers ?? {})[0];
  return typeof a === "string" && a ? a : undefined;
};
// The option values of omp's ask form when it is one group of radio buttons; else none (a typed answer still works).
export const choices = (html: unknown): string[] => {
  const s = typeof html === "string" ? html : "";
  const inputs = [...s.matchAll(/<input\b[^>]*>/g)].map((m) => m[0]);
  if ((s.match(/<fieldset\b/g) ?? []).length !== 1 || !inputs.length || inputs.some((i) => !/type="radio"/.test(i))) return [];
  return inputs.map((i) => /value="([^"]*)"/.exec(i)?.[1] ?? "").filter(Boolean);
};
```

   The present `on(name, run)` calls `run(e ?? {})` only. Change it to `run(e ?? {}, ctx)` so a handler can read `ctx`, and let a handler do a side effect before it returns its event: the three handlers below that "stop, then send as today" become, for example, `on("tool_result", (e) => { if (e.toolName === "ask") release("ask:", e.toolCallId); return ["PostToolUse", { tool_name: e.toolName }]; })`, where `release(prefix, id)` stops and deletes the hold `prefix + id`, or every hold whose key starts with `prefix` when `id` is not a string. In the default function keep a `Map<string, () => void>` of open holds (key `"ask:" + toolCallId` or `"approval:" + approvalId`). Write a second wrapper beside `on`, with the same sub-agent skip, the same base payload and the same try/catch, that calls `sender.hold` in place of `sender.send`, stores the `stop` under its key, and whose `done` first checks that the key is still in the map (else it returns: a late answer is dropped) and deletes it. The base payload's `hook_event_name` is `"PermissionRequest"`. Then, for omp only:
   - `tool_call` of `ask`: when `typeof pi.sendUserMessage === "function"`, hold with `questionPayload(legend(e.input?.html), choices(e.input?.html))`; `done`: `const a = answerOf(d); if (a) pi.sendUserMessage("My answer to your question: " + a, { deliverAs: "steer" })`. Else the old `Ask` report.
   - `tool_result`: when `e.toolName === "ask"`, stop and delete the hold of `"ask:" + e.toolCallId` (when the event has no `toolCallId`, every `ask:` hold). Then send `PostToolUse` as today.
   - `tool_approval_requested`: when `e.answerable !== false`, `e.approvalId` is a string and `typeof ctx.resolveToolApproval === "function"`, hold with `{ ask: { kind: "approval", text, options: [] }, tool_name: e.toolName ?? "tool", tool_input: { command: text } }` where `text` is the text today's handler builds; `done`: `ctx.resolveToolApproval(e.approvalId, d?.behavior === "allow" ? "once" : "deny")` only when `d?.behavior` is `"allow"` or `"deny"`. Else the old `Ask` report.
   - `tool_approval_resolved`: stop and delete the hold of `"approval:" + e.approvalId` (with no `approvalId` on the event, every `approval:` hold). Then send `UserPromptSubmit` as today.
   - `session_shutdown`: stop and clear every hold, then do what it does today.
   Update the comment at the top of the file: a handler still returns no value; the file now holds a dialog for Home's answer.
3. Prove it with a real omp session, set up as Task 4 step 4 says (scratch linked worktree, `routing: on`, this worktree's extension loaded: read `omp --help` for the flag that loads an extension file). Run: (a) the ask tool, answered with `muster decisions answer <id> --choice Blue`: the agent goes on with Blue; (b) the ask tool answered in the terminal: the request leaves `muster status --json` and no new turn starts later; (c) an approval, `--allow`: the command runs; (d) an approval, `--deny`: it does not; (e) an approval answered in the terminal: the request goes away. One line for each in your report; `not proved: <why>` when omp is not on this machine or there is no network. Never invent a result.

**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs pi/extensions/show.test.mjs`

## Task 6
**pi: an ask tool of forge's own that Home can answer**

**Exists because:** pi's dialog events (`ui_prompt_start`, `ui_prompt_end`) carry no way to answer, and pi has no built-in ask tool. A tool of forge's own can race its dialog against Home's answer (proved in the spike).

**Model:** sonnet

**Files:** `pi/extensions/track.ts`, `pi/extensions/track.test.mjs`, `hooks/routing.md` (line 10 only), and `pi/extensions/show.test.mjs` or `hooks/session-start.test.sh` only where one of them fails on the new tool or the new words

**Interfaces it takes from Task 5** (in `pi/extensions/track.ts`): `sender.hold(payload, done) => stop`; `questionPayload(text, options)`; `answerOf(decision)`.

**Pattern to follow:** `pi/extensions/show.ts` lines 49 to 86: how it registers a tool with `(pi as any).registerTool({ name, label, description, parameters, loadMode: "essential", async execute(_id, params, signal, _onUpdate, ctx) }) `, how it builds `parameters` with typebox when pi has it, and how it checks `ctx.hasUI`. The fake for a test is in `pi/extensions/show.test.mjs` line 13 (`pi = { registerTool: (t) => tools.push(t), on }`).

**Steps, test first:**
1. `pi/extensions/track.test.mjs`: Task 5 made `setup({ omp })` return `{ handlers, sent, held, stops, tools, pi, restore }`: `held` is the list of `[payload, done]` that the fake `sender.hold` got, `stops.n` counts calls of the `stop` it returned, `tools` is the list the fake `pi.registerTool` collected. When one of these is missing, add it. Failing tests:
   - plain pi registers one tool named `forge_ask`; omp (`pi.arktype` set) registers none; a `pi` with no `registerTool` does not throw.
   - `execute("id", {question: "Which color?", options: ["Red", "Blue"]}, undefined, undefined, ctx)` with `ctx.hasUI = true` and a `ctx.ui.select` that resolves `"Red"`: the result's text is `The human answered: Red`; `held[0][0]` has `hook_event_name: "PermissionRequest"`, `agent: "pi"` and the fields of `questionPayload("Which color?", ["Red", "Blue"])`; `stop` was called once.
   - a `ctx.ui.select` that resolves `undefined` only when its `signal` aborts: call `held[0][1]({behavior: "allow", updatedInput: {answers: {"Which color?": "Blue"}}})` while it waits; the result's text is `The human answered: Blue`.
   - select resolves `undefined` with no answer from Home: `The human closed the question without an answer.`
   - `ctx.hasUI` false: the text says to ask in plain text; nothing held.
   - fewer than two options, or an empty question: a text that says what to give; nothing held.
   - while `forge_ask` runs, `ui_prompt_start` and `ui_prompt_end` send nothing (the held hook already reports the ask); after it ends they send as before.
   - a sub agent's ctx: the dialog still shows, nothing is held.
2. Implement in the default function of `pi/extensions/track.ts`, for plain pi only (`!omp && typeof pi.registerTool === "function"`), inside the function's `try`:

```ts
    let own = 0; // forge_ask dialogs open now: their ui_prompt events are not reported a second time
    const said = (text: string) => ({ content: [{ type: "text", text }] });
    (pi as any).registerTool({
      name: "forge_ask",
      label: "Ask the human",
      description: "Ask the human one multiple-choice question and wait for the answer. The human can answer in this terminal or from Home.",
      parameters: (pi as any).typebox ? (pi as any).typebox.Type.Unsafe(ASK_SCHEMA) : ASK_SCHEMA, // as show.ts line 53 does
      loadMode: "essential",
      async execute(_id: string, params: any, signal: any, _onUpdate: unknown, ctx: any) {
        const question = String(params?.question ?? "").trim();
        const options = (Array.isArray(params?.options) ? params.options : []).map(String).filter(Boolean);
        if (!question || options.length < 2) return said("Give a question and two or more options.");
        if (!ctx?.hasUI || typeof ctx.ui?.select !== "function") return said("No dialog is available here. Ask the question in plain text.");
        const ac = new AbortController();
        let remote: string | undefined, stop = () => {};
        try { signal?.addEventListener?.("abort", () => ac.abort(), { once: true }); } catch {}
        own++;
        let local: unknown;
        try {
          if (ctx?.agent?.kind !== "sub") {
            let session: unknown = null;
            try { session = ctx?.sessionManager?.getSessionId?.() ?? null; } catch {}
            stop = sender.hold({ hook_event_name: "PermissionRequest", session_id: session, cwd: ctx?.cwd ?? process.cwd(), agent, at: Date.now() / 1000, ...questionPayload(question, options) },
              (d) => { const a = answerOf(d); if (a) { remote = a; ac.abort(); } });
          }
          local = await ctx.ui.select(question, options, { signal: ac.signal });
        } catch {} finally { own--; try { stop(); } catch {} }
        const answer = typeof local === "string" && local ? local : remote; // the local answer wins when both came
        return said(answer === undefined ? "The human closed the question without an answer." : "The human answered: " + answer);
      },
    });
```

   `ASK_SCHEMA` is a constant at the top of the file: `const ASK_SCHEMA = { type: "object", properties: { question: { type: "string" }, options: { type: "array", items: { type: "string" } } }, required: ["question", "options"] };`. `ctx.ui.select(title, options, { signal })` is pi's own dialog; the spike of 2026-12-09 ran it with a signal in a real pi 1.7.0 session, and an abort closed the dialog and resolved it with no value. Declare `own` before the `ui_prompt_start` and `ui_prompt_end` handlers, and make both return `undefined` while `own > 0`. If `pi/extensions/show.test.mjs` lists the tools or files of the extensions, add this one.
3. `hooks/routing.md`, the line that starts "When you need an answer from the human" (line 10): change `(AskUserQuestion, request_user_input, ask)` to `(AskUserQuestion, request_user_input, ask; in pi, forge_ask)`. Change nothing else in the file: it is the single copy that the Claude hook and `pi/extensions/routing.ts` both read.
4. Prove it with a real pi session, set up as Task 4 step 4 says (read `pi --help` for the flag that loads an extension file; load `pi/extensions/routing.ts` too so the prompt line is there). Run: (a) ask pi to ask you a question with two options: it calls `forge_ask`; answer with `muster decisions answer <id> --choice <option>`: the dialog closes and pi goes on with that option; (b) the same, answered in the terminal: the request leaves `muster status --json`; (c) three fresh sessions with a task that needs a choice from you: count how many times of 3 pi used `forge_ask`. One line for each in your report; `not proved: <why>` when pi is not on this machine or there is no network. Never invent a result.

**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs pi/extensions/show.test.mjs && bash hooks/session-start.test.sh && bash hooks/glossary.test.sh`

## Task 7
**Home (the Herdr mod) shows Reply**

**Exists because:** the engine can now send a Reply, and no surface offers it.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/main.js`

**Interfaces:**
- Takes from Task 2: each run of `status --json` has `reply` (true or false); the command `muster reply <card> --text=<text>` prints one line and exits 0 when it sent, 1 when it did not.
- Gives to Task 8 (exports of `model.js`): a run object has `reply: boolean`; `replyArgv(run, text)` returns `{ argv }` or `{ error }`; a Home row of a run has `reply: <the run's card> | null`.

**Pattern to follow:** in `model.js`: `runs()` (line 178), `answerArgv` (line 240), `archiveArgv` and `musterCmd` (lines 234 to 236), `homeRow` (line 542). In `main.js`: `initAsk`, `toggleAsk`, `sendAnswer`, `askSaid`, `requestBlock` (lines 253 to 337) and the row's `act` and `tab` in `homeView` (lines 461 to 466). Home's UI is built from `herdr/mods/forge/ui.js` (`Button`, `Field`); add nothing inline.

**Steps, test first:**
1. `herdr/mods/forge/model.test.js` (read the Full access tests near lines 682 to 706 and the `answerArgv` tests near 773 first). Failing tests:
   - `runs(status, "files")` gives `reply: true` for a run whose status entry has `reply: true`, and `false` for `false`, for a missing key and for the string `"true"`.
   - `replyArgv({ card: "t_1" }, "  go on ")` is `{ argv: ["reply", "t_1", "--text=go on"] }`; `replyArgv({ card: "t_1" }, " ")` is `{ error: "Type a message first." }`; a text that starts with `-` stays one argument (`"--text=-x"`).
   - `homeRow` of a Full access run on the files backend with `reply: true` has `reply === <its card>`; with `reply: false`, or on the hermes backend, `reply` is null. A row of the Done lane has no `reply` key (`homeRow` returns for that lane before it reaches the run row; assert `row.reply == null`).
2. `model.js`:
   - in `runs()`, add `reply: r.reply === true,` to the run object (beside `kind`);
   - after `archiveArgv`:

```js
// The arguments of a Reply (engine/muster/track.py reply): the human's text, typed into the terminal of a Full access run's agent.
// `=` keeps a text that starts with "-". Returns { argv } or { error }: the words the row shows.
export const replyArgv = (run, text) => (String(text ?? "").trim() ? { argv: ["reply", run.card, `--text=${String(text).trim()}`] } : { error: "Type a message first." });
```

   - in `homeRow`, in the object returned for `it.run` (the one that has `requests: it.requests ?? []`), add `reply: it.run.reply && it.run.backend === "files" ? it.run.card : null`.
3. `main.js` (no unit test: it is the native drawing). Build Reply as a second use of the block under a row:
   - In `homeView`: `const reply = !ask && row.reply ? { label: "Reply", go: (cx) => this.toggleReply(row.key, it.run, it.on ?? null, cx) } : null;`. The row's `act` becomes `ask ?? reply ?? (…what it is today…)` and its `tab` becomes `ask || reply ? tab : null`, so the row shows Reply and Open as the design's mockup does. A row with an open request keeps Answer.
   - `toggleReply(key, run, on, cx)`: like `toggleAsk`. It releases the notes of `this.ask`, sets `open` to `key` (or null when it was open), `card` to `run.card`, and makes one `InputState` with the placeholder `"message to the agent"`, stored as `this.ask.notes.reply`, with the same `focus` and `blur` handlers and a `submit` that runs `sendReply`. Add a field `reply: null` to `initAsk` and set it to `run` here and to null in `toggleAsk`, so the drawing knows which kind of block is open.
   - `sendReply(run, on, text, cx)`: like `sendAnswer`, with `replyArgv(run, text)`, `musterCmd("files", a.argv)`, `exec(cmd, args, { on, timeout: 60000 })`, the printed line shown through `this.ask.said` (bad when the exit code is not 0), `this.ask.busy = "reply"` while it runs, the field emptied after a send that worked, then `this.core.loadMuster(on, callOf(cx), true)`.
   - Where the open request blocks are drawn under a row (find the callers of `requestBlock` and `askSaid`), draw for an open Reply one line: `Field(this.ask.notes.reply)` and `Button("reply-send", { label: "Send", size: "sm", onClick })`, with the same left padding as `requestBlock`'s box, a `Spinner` line while busy, and `askSaid()` under it.
   - Escape: `homeKey` (near line 423) closes an open block with `this.toggleAsk(this.ask.open, [], this.ask.on, cx)`. That call also closes a Reply block when `toggleAsk` sets `reply` to null and releases every note, `notes.reply` too; make sure it does. The line near 506 that draws `askSaid()` for a row that left the lists reads `this.ask.open` only and needs no change.
   - Check every other place that reads `this.ask.open`, `this.ask.card` or `this.ask.notes` (the track pane's "rail"), so an open Reply does not break it: a Reply block has no request, and `this.ask.notes.reply` is not keyed by a request id.
   - Import `replyArgv` where `answerArgv` is imported.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js && node --check herdr/mods/forge/main.js`

## Task 8
**Web Home shows Reply**

**Exists because:** web Home is the surface the human uses away from the machine, which is when a Reply from Home matters most.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, new test file `home/reply.test.js`

**Interfaces it takes from Task 7** (`herdr/mods/forge/model.js`): a run in `core.musterOf(null).runs` has `card`, `backend` and `reply: boolean`; a Home row has `reply: <card> | null`; `replyArgv(run, text)` returns `{ argv }` or `{ error }`; `musterCmd("files", argv)` returns `[cmd, args]`.

**Pattern to follow:** `POST /answer` in `home/server.js` (lines 96 to 124: `act`, `gone`, `said`, `A.exec`, `reload`, `go`); `requestBlock` and `askUnder` in `home/page.js` (lines 79 to 109, the `form` and `esc` helpers); `home/answer.test.js` with `home/fake.js`. `home/AGENTS.md`: a POST never trusts a command or an argument list from a form: it sends an id, and the server finds the object again in its own data; every value in the HTML passes through `esc`.

**Steps, test first:**
1. `home/reply.test.js`, built like `home/answer.test.js`: copy its `setup`, `rq`, `POST` and `musters` helpers (lines 1 to 16). `seed()` in `home/fake.js` (line 27) stores two runs and one request under `f.store.get("forge.muster.").files`, and none is a Full access run. Read the two seeded runs for the exact keys a stored run has, then in the test push one more run with the same keys and: `card: "f1"`, `backend: "files"`, `kind: "full-access"`, `runState: "waiting"`, `actor: "human"`, `why: "the agent stopped and waits for your message"`, `reply: true`, and a `worktree` and `branch` no other seeded run has. Print the page once to see which lane and row it lands in before you write the assertions. Failing tests:
   - the page shows, under that run's row, a form that posts to `/reply` with a hidden `card` and a text input named `text`; a run with `reply: false` has none.
   - `POST /reply` with `card` and `text=go on` runs exactly `muster reply <card> --text=go on`, then redirects to `/`, and the next page shows the line the command printed.
   - the command exits 1: the next page shows its line as a failure (the way a failed answer is shown).
   - an empty text runs nothing and shows `Type a message first.`
   - a `card` that is not in the server's own runs, a run with `reply: false`, or a run on the hermes backend: nothing runs.
   - the lock covers the new route with no new code: the `Origin` check is in `gate()`, which runs before any route (`home/server.test.js`, "gate on the local port", line 34). Add no test of your own for it; say in your report that you read `gate` and that `/reply` passes through it like `/answer`.
   - a text with `<b>` or a quote is one argument to the command, and the page that follows holds it only escaped.
2. `home/page.js`: `askUnder` returns the request blocks for a row with requests and `""` otherwise. Keep both, and return for a row with `row.reply` and no requests one form: `<form method="post" action="/reply">` with a hidden input `card` whose value is `esc(row.reply)`, `<input type="text" name="text" placeholder="message to the agent">` and `<button>Reply</button>`, inside a `<div class="ask">` like the request blocks. The `form` helper at line 83 is local to `requestBlock` and tied to `/answer` and a request id, so write this form out; read how `hid` (line 83) and `post` (line 16) build a hidden input and use the same escaping.
3. `home/server.js`, beside `POST /answer`:

```js
    if (method === "POST" && path === "/reply") return act(async () => {
      const run = (core.musterOf(null)?.runs ?? []).find((r) => r.card === form.get("card"));
      if (!run || !run.reply || run.backend !== "files") return gone("A reply cannot be sent to that run now.");
      const a = replyArgv(run, form.get("text") ?? "");
      if (a.error) return gone(a.error);
      const [cmd, args] = musterCmd("files", a.argv);
      try {
        const r = await A.exec(cmd, args, { on: null, timeout: 60000 });
        said = { text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the reply command exited ${r.code}`, bad: r.code !== 0 };
      } catch (e) { said = { text: `The reply could not be sent: ${e?.message ?? e}`, bad: true }; } finally { await reload(); }
      return go("/");
    });
```

   Import `replyArgv` where `answerArgv` is imported. Read what `gone` does with its text before you use it for the empty-text case, and make the test of step 1 match what the page really shows.

**Verify:** `node --test home/reply.test.js home/answer.test.js home/server.test.js`

## Task 9
**The records say what was built**

**Exists because:** `AGENTS.md` holds the facts the next agent reads. Without this it would read that a hook "never waits", that Home has no Reply, and would not know `forge_ask`.

**Model:** sonnet

**Files:** `AGENTS.md`, `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`, `docs/muster/reference.md`, `GLOSSARY.md`, `docs/decisions/2026-12-09-full-access-engine-record.md` (its `## Deviations` only)

**Interfaces:** none. Read the diff of this branch first (`git diff origin/main...HEAD --stat` and the files it names) and write only what is true in it.

**Steps:**
1. `AGENTS.md` (root): the bullet that starts "`hooks/track.sh` (Claude and Codex, from `hooks/hooks.json`) reports a session's events" ends "in the background, printing nothing and always exiting 0". That is no longer whole. Rewrite the bullet so it says: it always exits 0; it runs in the background and prints nothing, except for a `PermissionRequest` of any agent but Codex, which it holds in the foreground (`muster hook permission`) and where it prints the decision Home's tap gave; `pi/extensions/track.ts` calls it the same way for pi and omp through `sender.hold`, and registers the tool `forge_ask` in pi. Keep every other fact of the bullet and of the bullets beside it.
2. `herdr/mods/forge/AGENTS.md`: after the sentence "A Full access run is covered: …", add that a run with `reply: true` gets a Reply button, which runs `muster reply <card> --text=<text>` (`replyArgv` in `model.js`), and that Home never decides by itself when a Reply is safe: the engine's `reply` key does.
3. `home/AGENTS.md`: name the route `POST /reply` (it sends a card id and the text; the server finds the run again in its own data).
4. `docs/muster/reference.md`: read how it lists commands and the keys of `status --json`; add `muster reply <card> --text <text>` with its printed lines and exit codes, the run key `reply`, and that `muster hook permission` from a Full access worktree holds the dialog as a request (no deny after 10 minutes, a subagent's prompt is not held).
5. `GLOSSARY.md`: read the entries **Run** and **Request** for the format. Add **Reply**: text the human sends from Home to the agent of a Full access run; it is typed into the agent's terminal as its next prompt, and it is not an answer to a request. Give it an `_Avoid_` line only when the file's other entries of this kind have one.
6. `docs/decisions/2026-12-09-full-access-engine-record.md`: change nothing above `## Deviations`. Under `## Deviations`, after the last line, add the paragraph "Choices the plan of point 8 made beyond the design (plan `docs/plans/2026-12-09-full-access-engine-record-2.md`):" and these bullets: Reply is the command `muster reply <card> --text <text>` and a last key `reply` on every run of `status --json`, not a request; no Reply at `ready`; a Reply is refused while the run has an open question or permission request, whatever the session file says; a new multiplexer function `queue(pane, text)` for an agent that works, and Orca's `find` and `agent` take a terminal handle; point 3's "never waits" now has one exception, the held `PermissionRequest` of every agent but Codex; no deny after 10 minutes for this kind; a subagent's permission prompt is reported, not held; a request records its session, and a prompt event ends only its own session's requests; pi's ask tool is named `forge_ask`; the Reply text is put on one line.

**Verify:** `grep -q "muster reply" docs/muster/reference.md && grep -q "plan of point 8" docs/decisions/2026-12-09-full-access-engine-record.md && grep -q "forge_ask" AGENTS.md && grep -q "/reply" home/AGENTS.md && grep -q "replyArgv" herdr/mods/forge/AGENTS.md && grep -q "^\*\*Reply\*\*" GLOSSARY.md && bash hooks/glossary.test.sh`

## Not in this plan

- Codex approvals from Home (#450), a dialog of another pi extension (#451), chat messages for asking and ready (#452), release tracking after a Full access merge (#453): the design defers them.
- The follow-ups of PR #454: #455, #456, #457, #458, #459, #460.
- A Reply at `ready`: the design does not list it.
- A request in a contract fixture for a Full access run: Home draws a request the same way for every kind of run, and the fixtures already hold one.
