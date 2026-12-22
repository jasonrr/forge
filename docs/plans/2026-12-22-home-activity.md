# Web Home redesign, the activity strip: the engine half

**Goal:** `muster status --json` gives each run the key `activity`: its last 2 hours in 24 five-minute buckets (prompts and tool calls, failed tool calls, waits, commits), worked out from the hook events that the engine logs per run. Web Home carries the key. It draws nothing with it yet.

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Branch:** `feat/home-activity`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/glossary.test.sh` (the engine suite takes about 4 minutes)

**What `waiting` means.** The run waited for the person; Home will paint it yellow ("needs you"). An idle agent is not a wait. A question or a permission request that is open is a wait, for both run kinds. A turn that ended is a wait only for a Full access run with no helper still running: after the Stop of a Sandboxed run the engine reviews, and nobody waits for the person. A session's wait ends at its next prompt, or at the tool event that shows the question was answered, or when the session ends. Each session has its own wait, and a bucket is marked when any session of the run waits.

**How it works.** A Sandboxed run already appends one line for each hook event to `runs/<card>/prompt-seen.jsonl` (`progress.hooked` through `launcher.append_receipt`). A Full access run writes only its prompt digests and session ends there. Task 1 marks a failed tool, logs the question of a Sandboxed run and adds the reader. Task 2 logs the events of a Full access run. Task 3 prints `activity` in the status. Task 4 lets Home keep it.

The reader is in `engine/muster/progress.py`: that module holds the hook evidence of a run, `status.py` imports it already, and at its top it imports only `config` and `core`, so `track.py` can import it too with no cycle.

The status API stays 3, because a new key is additive. This plan changes no state and no move (`engine/muster/states.py` and `track.ROWS` stay as they are), so it needs no state walk.

**Followed:**

- `engine/AGENTS.md`, "Status completeness": exit 0 and API 3; a history that cannot be read gives zeros and does not make the status incomplete.
- `docs/learnings.md`, "home-shows-engine-problems (PR #507, 2026-12-11)": a status fixture is checked against what the engine really prints, so Task 3 changes both together.
- `docs/learnings.md`, "stop-run (PR #715, 2026-12-16)" and "release-edges (PR #757, 2026-12-17)": an added status field changes the engine fixtures and Home's exact key list; old engine output stays readable (Task 4 leaves the key out).
- `docs/learnings.md`, "codex-by-server (PR #832, 2026-12-21)": a fake world gives every evidence the real start gives, in the same change. So Task 3 teaches `engine/tests/fake_herdr.py` the new `git log`.
- `docs/learnings.md`, "revision-ended-status (PR #719, 2026-12-16)": a receipt can confirm a send, so new lines must not look like one. The lines with `event` have no `sha256`, `inner` or `ended`, the keys by which `launcher.py` knows a receipt and a session end. `pipeline.session_seen` takes only the kinds it names, so an `ask` line changes nothing there.

## Task 1
**Mark a failed tool and an open question, and read a run's last 2 hours**

**Exists because:** the log has no mark for a failed tool or for a question to the person, and nothing turns its lines into buckets; Home would otherwise have to read engine files itself.

**Model:** sonnet

**Files:** `engine/muster/progress.py`, `engine/tests/test_progress.py`

**Interfaces:**

- Takes: `launcher.append_receipt(directory, record, payload, at)`, which appends `{**record, "at", "session"}` as one JSON line to `<directory>/prompt-seen.jsonl`. It exists; do not change it. The same file also holds lines with `sha256` (a prompt's digest) and `{"ended": true}` (a session's end, from `launcher.session_ended`), which have no `event` key.
- The hook events that ask the person reach `progress.hooked` today and are dropped, because `HOOKED` does not name them (`adhoc.handle` calls it before it looks at the event): `permission` with `PermissionRequest`, and `notification` with `Notification` or `PreToolUse`. Log only the first. It is the event for which `bridge.wait` opens the person's request, for a permission and for an `AskUserQuestion` alike. A `PreToolUse` can be a question that muster itself refuses (`events.NO_APPROVAL`), and a `Notification` only repeats a dialog. Only Claude Code sends `PermissionRequest` for a Sandboxed run, and a Claude role runs in `dontAsk`, where nothing asks: such a run, and one with Codex, pi or omp, gets no `ask` line and so no `waiting` mark.
- Gives, all in `muster.progress`:
  - `receipt(kind, payload) -> dict`: `{"event": kind}`, with `"failed": True` when the payload's `hook_event_name` is `PostToolUseFailure`.
  - `STEP = 300`, `BUCKETS = 24`, and `buckets(times, end) -> [24 ints]`.
  - `recent(lines, now, full_access=False) -> {"step", "end", "tools", "failed", "waiting", "commits"}`, a pure function. `commits` is 24 zeros. An `ask` opens a wait of its session; with `full_access` a `stop` does too.
  - `history(run_card, now, full_access=False)`: the same object, from the run's file.
  - In the file of a Sandboxed run: one line `{"event": "ask", "at", "session"}` for each `PermissionRequest` of the main agent.

**Steps, test first:**

1. Add the tests.

In `engine/tests/test_progress.py`:

Directly above this line

```python
def test_without_a_launched_run_nothing_is_written():
```

insert

```python
def lines(run_card=L):
    return [json.loads(line) for line in (progress.activity(run_card).parent / "prompt-seen.jsonl").read_text().splitlines()]


def test_a_failed_tool_is_marked_in_the_run_s_event_log():
    launched()
    for name in ("PostToolUse", "PostToolUseFailure"):
        progress.hooked(L, "prompt", {"hook_event_name": name, "session_id": "s", "at": NOW})
    assert lines() == [{"event": "tool", "at": NOW, "session": "s"},
                       {"event": "tool", "failed": True, "at": NOW, "session": "s"}]


def test_a_sandboxed_run_logs_the_question_to_the_person():
    launched()
    progress.hooked(L, "notification", {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s", "at": NOW})
    progress.hooked(L, "notification", {"hook_event_name": "Notification", "session_id": "s", "at": NOW})
    progress.hooked(L, "permission", {"hook_event_name": "PermissionRequest", "session_id": "s", "agent_id": "a1", "at": NOW})
    progress.hooked(L, "permission", {"hook_event_name": "PermissionRequest", "session_id": "s", "at": NOW})
    assert lines() == [{"event": "ask", "at": NOW, "session": "s"}]
    assert [p.name for p in progress.activity(L).iterdir()] == ["launched"]  # no activity file: only the log has it


def log(*events, session="s"):
    """Lines as append_receipt writes them: (seconds before NOW, event), (seconds, "tool", True) for a failed tool, or
    (seconds, "ended") for the end of the session."""
    return [json.dumps({**({"ended": True} if kind == "ended" else {"event": kind}), **({"failed": True} if failed else {}),
                        "at": NOW - ago, "session": session}) for ago, kind, *failed in events]


def filled(**at):
    """24 zeros with the named buckets set: filled(b23=2) is a 2 in the newest bucket."""
    return [at.get(f"b{n}", 0) for n in range(24)]


def test_recent_counts_events_in_24_five_minute_buckets_ending_now():
    got = progress.recent(log((7300, "tool"), (7200, "tool"), (650, "prompt"), (320, "tool", True), (10, "tool"), (0, "tool"), (5, "beat")), NOW)
    assert got == {"step": 300, "end": int(NOW), "tools": filled(b0=1, b21=1, b22=1, b23=2), "failed": filled(b22=1),
                   "waiting": filled(), "commits": filled()}
    assert progress.recent([], NOW + 0.2)["end"] == int(NOW) + 1  # a whole second, never before now


def waits(lines, full_access=True):
    return progress.recent(lines, NOW, full_access=full_access)["waiting"]


def test_recent_marks_each_bucket_a_wait_touches():
    assert waits(log((1000, "tool"), (950, "stop"), (400, "prompt"))) == filled(b20=1, b21=1, b22=1)
    # a second ask does not start the wait again, a heartbeat does not end it, and an open wait goes on to now
    assert waits(log((700, "ask"), (650, "ask"), (600, "beat"))) == filled(b21=1, b22=1, b23=1)
    assert waits(log((9000, "stop"))) == [1] * 24  # it began before the window
    assert waits(log((400, "prompt"), (950, "stop"))) == filled(b20=1, b21=1, b22=1)  # lines out of order


def test_an_ended_session_waits_for_nobody():
    assert waits(log((1000, "stop"), (950, "ended"))) == filled(b20=1)
    assert waits(log((90000, "stop"), (89990, "ended"))) == filled()  # a day later


def test_each_session_of_a_run_has_its_own_wait():
    # the prompt, the tool calls and the end of session t do not end the wait of s
    other = log((950, "prompt"), (400, "tool"), (350, "stop"), (340, "ended"), session="t")
    assert waits(log((1000, "stop")) + other) == filled(b20=1, b21=1, b22=1, b23=1)
    # and a bucket is marked when either waits
    assert waits(log((1000, "stop"), (950, "prompt")) + log((500, "stop"), (400, "prompt"), session="t")) == filled(b20=1, b22=1)


def test_a_sandboxed_run_waits_only_on_a_question():
    assert waits(log((1000, "stop")), full_access=False) == filled()  # the engine reviews now
    assert waits(log((1000, "ask"), (950, "tool"), (940, "stop")), full_access=False) == filled(b20=1)
    assert waits(log((1000, "ask"), (950, "stop")), full_access=False) == filled(b20=1)  # no dialog is open after a Stop
    assert waits(log((500, "ask")), full_access=False) == filled(b22=1, b23=1)


def test_recent_skips_what_it_cannot_read():
    bad = ["", '{"event": "tool", "at"', "[1]", "7", "null", '{"event": "tool"}', '{"event": "tool", "at": "x"}',
           '{"event": "tool", "at": true}', '{"event": "tool", "at": NaN}', '{"event": ["tool"], "at": 5}',
           json.dumps({"sha256": "abc", "at": NOW}), json.dumps({"ended": True, "at": NOW}), *log((-60, "tool"))]
    assert progress.recent(bad, NOW) == progress.recent([], NOW)


def test_history_reads_the_tail_of_the_run_s_file_and_never_raises(monkeypatch):
    launched()
    path = progress.activity(L).parent / "prompt-seen.jsonl"
    assert progress.history(L, NOW) == progress.recent([], NOW)  # no file yet
    path.write_text("\n".join(log((900, "tool"), (20, "tool"), (10, "tool"))) + "\n")
    assert sum(progress.history(L, NOW)["tools"]) == 3
    monkeypatch.setattr(progress, "TAIL", 150)  # two whole lines and a piece of the first
    assert progress.history(L, NOW)["tools"] == filled(b23=2)
    path.unlink()
    path.mkdir()
    assert progress.history(L, NOW) == progress.recent([], NOW)


```

2. Run the Verify command: the nine new tests fail.

3. Write the code.

In `engine/muster/progress.py`:

Replace

```python
import json
import os
import re
import time

from . import config, core
```

with

```python
import json
import math
import os
import re
import time

from . import config, core
```

Directly below

```python
WORKING = "Working · "  # the working state's line opens with this
```

insert

```python
STEP, BUCKETS = 300, 24  # recent(): 24 buckets of 5 minutes, the last 2 hours
# ponytail: history() reads at most this much of the end of prompt-seen.jsonl. A run that logs more than 256 KiB in 2 hours
# (about 2,500 events) shows only the newest part; read further back when a real run does.
TAIL = 256 * 1024
```

Replace this part of a line

```python
("prompt", "Heartbeat"): "beat"}
```

with

```python
("prompt", "Heartbeat"): "beat",
          ("permission", "PermissionRequest"): "ask"}  # the person's request is open (bridge.wait)
```

Directly above this line

```python
def hooked(run_card, event, payload):
    """A pane hook's observation (claude.hook_settings names the events)."""
```

insert

```python
def receipt(kind, payload):
    """The line of prompt-seen.jsonl for one observed event. Only Claude Code sends PostToolUseFailure."""
    return {"event": kind, **({"failed": True} if payload.get("hook_event_name") == "PostToolUseFailure" else {})}


```

Replace

```python
            touch(run_card, kind)
            if kind in ("prompt", "tool", "beat", "stop") and not payload.get("agent_id"):
```

with

```python
            if kind != "ask":  # a question is only a line of the log: no activity file, no word of the status reads one
                touch(run_card, kind)
            if kind in ("prompt", "tool", "beat", "stop", "ask") and not payload.get("agent_id"):
```

Replace

```python
                    launcher.append_receipt(runs.run_dir(run_card), {"event": kind}, payload, payload.get("at"))
```

with

```python
                    launcher.append_receipt(runs.run_dir(run_card), receipt(kind, payload), payload, payload.get("at"))
```

Directly above this line

```python
def mtimes(run_card):
```

insert

```python
def buckets(times, end):
    """How many of the times (epoch seconds) fall in each bucket of the 2 hours that end at `end`."""
    out, start = [0] * BUCKETS, end - STEP * BUCKETS
    for at in times:
        if start <= at <= end:
            out[min(int((at - start) // STEP), BUCKETS - 1)] += 1
    return out


def recent(lines, now, full_access=False):
    """The last 2 hours of a run from the lines of its prompt-seen.jsonl. tools: prompts and tool calls, the failed ones
    too; failed: the failed ones; waiting: 1 where the run waited for the person; commits: zeros, for status.snapshot to
    fill. A line it cannot read counts nothing.

    A session's wait opens at an ask, and in a Full access run at a stop too (after a Sandboxed run's stop the engine
    reviews). It closes at the session's next event of another kind, at its end, or now."""
    events = []
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if (isinstance(record, dict) and (record.get("event") in ("prompt", "tool", "ask", "stop") or record.get("ended") is True)
                and type(record.get("at")) in (int, float) and record["at"] <= now):
            events.append(record)
    events.sort(key=lambda record: record["at"])  # hooks can land out of order
    end = math.ceil(now)
    opens = ("ask", "stop") if full_access else ("ask",)
    since, waits = {}, []  # session -> when its open wait began; (from, to) of each wait
    for record in events:
        session = str(record.get("session"))
        if record.get("event") in opens:
            since.setdefault(session, record["at"])
        elif session in since:
            waits.append((since.pop(session), record["at"]))
    waits += [(began, now) for began in since.values()]
    lows = [end - STEP * (BUCKETS - n) for n in range(BUCKETS)]
    waiting = [int(any(began < low + STEP and to > low for began, to in waits)) for low in lows]
    acts = [record for record in events if record.get("event") in ("prompt", "tool")]
    return {"step": STEP, "end": end, "tools": buckets([r["at"] for r in acts], end),
            "failed": buckets([r["at"] for r in acts if r.get("failed") is True], end), "waiting": waiting, "commits": [0] * BUCKETS}


def history(run_card, now, full_access=False):
    """recent() of the run's own file, which hooked and track.hooked append to. Never raises: no file gives zeros."""
    try:
        with open(activity(run_card).parent / "prompt-seen.jsonl", "rb") as file:
            file.seek(max(0, file.seek(0, os.SEEK_END) - TAIL))
            data = file.read(TAIL)
    except OSError:
        data = b""
    return recent(data.decode(errors="replace").splitlines(), now, full_access)


```

4. Run the Verify command: all tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_progress.py -n 0`

## Task 2
**Log the hook events of a Full access run**

**Exists because:** `track.hooked` overwrites one session file at each event, so a Full access run has no history and its strip would always be empty.

**Model:** sonnet

**Files:** `engine/muster/track.py`, `engine/tests/test_track_sessions.py`

**Interfaces:**

- Takes, from `muster.progress`: `receipt(kind, payload)`, the record of one event (`{"event": kind}`, with `"failed": True` for a `PostToolUseFailure`); `HOOKED`, the table from `(event, hook_event_name)` to `prompt`, `tool` or `beat`; and, for the tests, `history(run_card, now, full_access=True)`, whose `waiting` is 1 in each of 24 buckets in which a session waits: from an `ask` or `stop` line to that session's next `prompt` or `tool` line. From `muster.launcher`: `append_receipt(directory, record, payload, at)`, which appends one JSON line to `<directory>/prompt-seen.jsonl`.
- Gives: in `runs/<card>/prompt-seen.jsonl` of a Full access run, one line `{"event": "prompt"|"tool"|"ask"|"stop", "at", "session"}` for each event that `track.hooked` records.
- Two events are left out, so that a wait in the log is a wait for the person:
  - A `stop` that leaves helpers running (the session file's `helpers`, which the stop branch sets from `background_tasks`): the turn ended, but nobody waits for the person. The later Stop with no helpers is logged.
  - A `tool` while the session's saved state is still `asking` after the event: a parallel tool does not answer the question. The strip counts that tool call nowhere. The tool event that does answer it has moved the state to `working`, so it is logged and ends the wait. With a `nowait` question the agent works on, so its tool calls are logged and end the wait; its next Stop opens one again.
- Not logged either: an event older than the session's last one (`hooked` returns before it records it), a helper's event (`agent_id`, `SubagentActivity`). The end of a session needs no new line: `launcher.session_ended` already writes `{"ended": true}` to this file, and a later `event` line for the same end could make `launcher.thread_of` read the session as live again.

**Steps, test first:**

1. Add the tests.

In `engine/tests/test_track_sessions.py`:

Directly above this line

```python
def test_an_approval_names_the_tool_and_command(card, monkeypatch):
```

insert

```python
def logged(card):
    """The event lines of the run's prompt-seen.jsonl, without the prompt digests and session ends that share the file."""
    path = track.session_dir(card["card"]).parent / "prompt-seen.jsonl"
    return [line for line in map(json.loads, path.read_text().splitlines()) if "event" in line]


def test_each_event_is_logged_beside_the_session_file(card, monkeypatch):
    bash = {"tool_name": "Bash", "tool_input": {"command": "pwd"}}
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", at=101, **bash)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUseFailure", at=102, **bash)
    hook(monkeypatch, card, "ask", at=103, **QUESTION)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=104)
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", at=105)
    assert logged(card) == [{"event": "prompt", "at": 100, "session": "s1"}, {"event": "tool", "at": 101, "session": "s1"},
                            {"event": "tool", "failed": True, "at": 102, "session": "s1"},
                            {"event": "ask", "at": 103, "session": "s1"}, {"event": "stop", "at": 104, "session": "s1"}]
    # the end of the session has its own line in this file already (launcher.session_ended)
    path = track.session_dir(card["card"]).parent / "prompt-seen.jsonl"
    assert json.loads(path.read_text().splitlines()[-1]) == {"ended": True, "at": 105, "session": "s1"}


def test_a_late_event_and_a_helper_s_events_are_not_logged(card, monkeypatch):
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=100)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", at=99)  # older than the last: dropped
    hook(monkeypatch, card, "prompt", hook_event_name="SubagentActivity", at=101)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", agent_id="a1", at=102)
    assert [line["event"] for line in logged(card)] == ["stop"]


def test_a_stop_that_leaves_helpers_running_is_not_logged(card, monkeypatch):
    now = time.time()
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=now - 1000)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=now - 950, background_tasks=STOPS["subagent"]["background_tasks"])
    assert saved(card)["helpers"] == 1 and [line["event"] for line in logged(card)] == ["prompt"]
    assert progress.history(card["card"], now, full_access=True)["waiting"] == [0] * 24
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="<agent-message>done</agent-message>", at=now - 100)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=now - 50, background_tasks=STOPS["after"]["background_tasks"])
    assert [line["event"] for line in logged(card)] == ["prompt", "prompt", "stop"]
    assert progress.history(card["card"], now, full_access=True)["waiting"] == [0] * 23 + [1]


def test_a_parallel_tool_does_not_end_the_wait_on_an_open_question(card, monkeypatch):
    hook(monkeypatch, card, "ask", at=100, **QUESTION)
    for at, name in ((101, "PostToolUse"), (102, "PostToolUseFailure")):
        hook(monkeypatch, card, "prompt", hook_event_name=name, tool_name="Bash", tool_input={"command": "pwd"}, at=at)
    assert saved(card)["state"] == "asking" and [line["event"] for line in logged(card)] == ["ask"]
    hook(monkeypatch, card, "prompt", at=103, **{**QUESTION, "hook_event_name": "PostToolUse"})  # its own tool: answered
    assert saved(card)["state"] == "working" and [line["event"] for line in logged(card)] == ["ask", "tool"]
    hook(monkeypatch, card, "ask", at=104, **QUESTION)
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="never mind", at=105)
    assert [line["event"] for line in logged(card)] == ["ask", "tool", "ask", "prompt"]


def test_the_agent_works_on_beside_a_nowait_question(card, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input={}, at=100)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": "pwd"}, at=101)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=102)
    assert saved(card)["state"] == "asking" and [line["event"] for line in logged(card)] == ["ask", "tool", "stop"]


def test_an_event_log_that_cannot_be_written_never_fails_the_hook(card, monkeypatch):
    (track.session_dir(card["card"]).parent / "prompt-seen.jsonl").mkdir(parents=True)
    assert track.hooked(card, "stop", {"session_id": "s1", "hook_event_name": "Stop"}) == 0
    assert saved(card)["state"] == "stopped"


```

2. Run the Verify command: five of the six new tests fail. `test_an_event_log_that_cannot_be_written_never_fails_the_hook` passes already: it guards the code of step 3.

3. Write the code. The new lines are inside the `with open(…) as lock` block of `hooked`, after the session file is saved.

In `engine/muster/track.py`:

Replace

```python
from . import agent_inbox, carries, core, launcher, pictures, pulls, redact, runs
```

with

```python
from . import agent_inbox, carries, core, launcher, pictures, progress, pulls, redact, runs
```

Replace

```python
            saved.pop("helpers", None)
            saved.pop("stop_at", None)
        core.save_json(path, saved)
    return 0
```

with

```python
            saved.pop("helpers", None)
            saved.pop("stop_at", None)
        core.save_json(path, saved)
        name = payload.get("hook_event_name")
        kind = event if event in ("ask", "stop") else progress.HOOKED.get((event, name))
        open_question = saved["state"] == "asking" and not (saved["ask"] or {}).get("nowait")
        if (kind == "tool" and open_question) or (kind == "stop" and saved.get("helpers")):
            kind = None  # the log says when the person is waited for: a parallel tool answers nothing, helpers still work
        if kind and name != "SubagentActivity" and not payload.get("agent_id"):  # as progress.hooked does for a Sandboxed run
            with contextlib.suppress(OSError):  # status draws this history (progress.history); it never fails the hook
                launcher.append_receipt(runs.run_dir(link["card"]), progress.receipt(kind, payload), payload, at)
    return 0
```

4. Run the Verify command: all tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sessions.py -n 0`

## Task 3
**Print `activity` for each run in the status**

**Exists because:** a surface reads only the CLI, so without the key in `muster status --json` no surface can draw the strip.

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/fake_herdr.py`, `engine/tests/test_track_sweep.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/release.json`, `home/contract.test.js`, `docs/muster/reference.md`, `docs/surfaces.md`

**Interfaces:**

- Takes, from `muster.progress` (`status.py` imports it already): `history(run_card, now, full_access=False)`, which gives `{"step": 300, "end": <epoch seconds>, "tools": [24 ints], "failed": [24 ints], "waiting": [24 ints, 0 or 1], "commits": [24 zeros]}` and never raises (`full_access=True` for a Full access run: there a turn that ended waits for the person too); `buckets(times, end)`, which counts epoch times into 24 buckets; `STEP` and `BUCKETS`.
- Gives: the key `activity` with that object on each row of `runs`, directly after `updated_at`, for both run kinds. Tests pin the last eleven keys of a row, so the key must not come later.
- The commits come from one `git log` for each run whose worktree is its own, in the thread pool that already reads `worktree_own`. The git call there (`rev-parse --absolute-git-dir`) cannot carry a log. `^refs/remotes/origin/<base>` keeps the commits of the base out: a branch cut an hour ago would else show the commits of `main`. `--ignore-missing` lets a repository with no such ref still answer.

**Steps, test first:**

1. Add the tests, and teach the two older test worlds the new git call.

In `engine/tests/test_status.py`:

Directly above this line

```python
def test_worktree_own_gives_its_git_call_a_short_limit(home, tmp_path, monkeypatch):
```

insert

```python
def commit(tree, ago=0):
    when = f"@{int(time.time()) - ago} +0000"
    subprocess.run(["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c"],
                   check=True, env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})


def test_every_run_carries_its_last_two_hours(home):
    working_run()
    full_access_run(FULL)
    now = time.time()
    for cid, own in (("t_w1", False), (FULL, True)):
        launcher.append_receipt(runs.run_dir(cid), {"event": "tool", "failed": True}, {"session_id": "s1"}, now - 30)
        launcher.append_receipt(runs.run_dir(cid), {"event": "stop"}, {"session_id": "s1"}, now - 20)
        run = next(r for r in status.snapshot(now)["runs"] if r["card"] == cid)
        assert run["activity"] == progress.history(cid, now, full_access=own)
        # only a Full access run waits for the person after its agent's stop
        assert [run["activity"][key][-1] for key in ("tools", "failed", "waiting", "commits")] == [1, 1, int(own), 0]


def test_activity_counts_the_branch_s_own_commits(home, tmp_path):
    main, tree, _ = recorded_worktree(tmp_path, FULL)
    subprocess.run(["git", "-C", str(main), "update-ref", "refs/remotes/origin/main", "main"], check=True)
    assert sum(one(FULL)["activity"]["commits"]) == 0  # the commit of main under the branch is not the run's
    commit(tree, ago=3 * 3600)
    commit(tree, ago=1000)
    commit(tree)
    got = one(FULL)["activity"]["commits"]
    assert got[-1] == 1 and got[-4] == 1 and sum(got) == 2
    subprocess.run(["git", "-C", str(main), "worktree", "remove", "--force", str(tree)], check=True)
    assert sum(one(FULL)["activity"]["commits"]) == 0


def test_a_commit_read_that_fails_gives_zeros_and_has_a_short_limit(home, tmp_path, monkeypatch):
    recorded_worktree(tmp_path, FULL)
    original, limits = core.run, []

    def hung(argv, *args, **kwargs):
        if "log" in argv:
            limits.append(core.LIMIT.get())
            raise core.CommandError("git -C x: no answer in 5 s")
        return original(argv, *args, **kwargs)

    monkeypatch.setattr(core, "run", hung)
    run = one(FULL)
    assert run["activity"]["commits"] == [0] * 24 and run["worktree_own"] is True and limits == [status.OWN_WAIT]


```

In `home/contract.test.js`:

Replace this part of a line

```js
"title", "updated_at", "release", "run_state",
```

with

```js
"title", "updated_at", "activity", "release", "run_state",
```

Replace

```js
      assert.equal(typeof r.worktree_own, "boolean", name);
```

with

```js
      assert.equal(typeof r.worktree_own, "boolean", name);
      assert.deepEqual(Object.keys(r.activity), ["step", "end", "tools", "failed", "waiting", "commits"], name);
      for (const key of ["tools", "failed", "waiting", "commits"]) assert.equal(r.activity[key].length, 24, name);
```

In `engine/tests/fake_herdr.py`:

Replace

```python
            raise core.CommandError("git -C x: exit 128\nfatal: path does not exist")
        return None
```

with

```python
            raise core.CommandError("git -C x: exit 128\nfatal: path does not exist")
        if args[:1] == ["log"]:  # status.commit_times: no commits in the last 2 hours
            return ""
        return None
```

In `engine/tests/test_track_sweep.py`:

Replace

```python
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)  # its git call is not the subject
    status.snapshot(NOW + 1000)
```

with

```python
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)  # its git call is not the subject
    monkeypatch.setattr(status, "commit_times", lambda run: [])  # nor is this one
    status.snapshot(NOW + 1000)
```

2. Add the key to the two status fixtures. Run this once from the worktree root (`engine/tests/test_contract.py` checks that the fixtures have the shape the engine prints, from the worlds in `test_status.py`):

```bash
python3 - <<'PY'
import json
import pathlib
import re

for name in ("files.json", "release.json"):
    path = pathlib.Path("engine/tests/contract/status") / name
    text = path.read_text()
    runs = iter(json.loads(text)["runs"])

    def with_activity(line):
        run = next(runs)
        activity = {"step": 300, "end": run["updated_at"], "tools": [0] * 24, "failed": [0] * 24, "waiting": [0] * 24,
                    "commits": [0] * 23 + [int(run["worktree_own"])]}
        return line[0] + '      "activity": ' + json.dumps(activity) + ",\n"

    path.write_text(re.sub(r'^      "updated_at": \d+,\n', with_activity, text, flags=re.M))
PY
```

3. Run the Verify command: the three new tests of `test_status.py`, `test_status_fixtures_have_the_shape_the_engine_prints` and `test_status_asks_github_at_most_once_for_everything` fail.

4. Write the code and the two documents.

In `engine/muster/status.py`:

Replace

```python
            "updated_at": int(max(track.seen(last), file.stat().st_mtime, moved_at(rec), (rel or {}).get("live_at") or 0)),
```

with

```python
            "updated_at": int(max(track.seen(last), file.stat().st_mtime, moved_at(rec), (rel or {}).get("live_at") or 0)),
            "activity": progress.history(card, now, full_access=True),
```

Replace this part of a line

```python
            "updated_at": updated, "release": release.public(card), **stop_fields,
```

with

```python
            "updated_at": updated, "activity": progress.history(card, now), "release": release.public(card), **stop_fields,
```

Directly above this line

```python
def sandboxed(rec):
```

insert

```python
def commit_times(run):
    """Commit times (epoch seconds) of the run's branch in the 2 hours its `activity` covers, without the commits of its
    base that origin has (with no such ref on origin, all of the branch's). A failed git gives none; at most OWN_WAIT s."""
    since = run["activity"]["end"] - progress.STEP * progress.BUCKETS
    try:
        with core.limited(OWN_WAIT):
            out = core.run(["git", "-C", run["worktree"], "log", "--ignore-missing", f"--since=@{since}", "--format=%ct",
                            f"refs/heads/{run['branch']}", f"^refs/remotes/origin/{run['base']}"])
    except (core.CommandError, OSError, ValueError):
        return []
    return [int(line) for line in out.split() if line.isdigit()]


def on_disk(run):
    """(worktree_own, commit times) of one row: all the git a row needs, for the pool in snapshot."""
    own = run["worktree_presence"] == "available" if track.is_ours(run) else worktree_own(run["card"], run["worktree"])
    return own, commit_times(run) if own else []


```

Replace

```python
            for run, own in zip(found, pool.map(lambda r: r["worktree_presence"] == "available" if track.is_ours(r)
                                               else worktree_own(r["card"], r["worktree"]), found)):
                run["worktree_own"] = own  # the last key, after problems
```

with

```python
            for run, (own, commits) in zip(found, pool.map(on_disk, found)):
                run["activity"]["commits"] = progress.buckets(commits, run["activity"]["end"])
                run["worktree_own"] = own  # the last key, after problems
```

In `docs/muster/reference.md`:

Replace this part of a line

```markdown
  `updated_at` (never older than the run's last state move), `release`,
```

with

```markdown
  `updated_at` (never older than the run's last state move), `activity` (the last 2 hours in 24 buckets of `step` 300 seconds, the last one ending at `end`, in epoch seconds: `tools` counts prompts and tool calls, `failed` the tool calls that failed (Claude only), `waiting` is 1 in the buckets in which the run waited for the person (a question or permission that was open, or, for a Full access run, a turn that ended with no helper running, until the next prompt or the session's end), `commits` counts the commits of the run's branch that its base on origin does not have, by committer date: after a rebase every commit of the branch can fall in one bucket. All come from the hook events in `runs/<card>/prompt-seen.jsonl`, of which status reads the last 256 KiB, except the commits, which come from one `git log` in a worktree that is the run's own. What cannot be read counts as zero), `release`,
```

In `docs/surfaces.md`:

Directly above this line

```markdown
| `release` | `null`, or `branch`, `sha`, `state`, `deploy` (the deploy run's address) and `live_at`. |
```

insert

```markdown
| `activity` | The last 2 hours in 24 buckets of `step` seconds, the last one ending at `end`: `tools` (prompts and tool calls), `failed`, `waiting` (1 in the buckets in which the run waited for the person: a question or permission that was open, or, for a Full access run, a turn that ended with no helper running, until the next prompt or the session's end) and `commits` (by committer date: after a rebase every commit of the branch can fall in one bucket). `end` moves with each read, so a surface that compares two reads leaves it out. |
```

5. Run the Verify command: all tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_stored_state.py tests/test_track_sweep.py -n 0 && node --test home/contract.test.js`

## Task 4
**Home keeps a run's `activity`**

**Exists because:** `runs()` in `home/model.js` copies only the keys it lists, so the strip's data would stop there; and the design still lists the source of the strip as an open question.

**Model:** sonnet

**Files:** `home/model.js`, `home/model.test.js`, `docs/decisions/2026-12-22-home-redesign.md`

**Interfaces:**

- Takes: `activity` on a row of `muster status --json`: `{"step": 300, "end": <epoch seconds>, "tools", "failed", "waiting", "commits"}`, the last four with 24 integers each. The fixture `engine/tests/contract/status/files.json` has it. An older engine prints no such key.
- Gives: `activity` with the same six keys on a run of `runs(status, backend)`. The key is absent when the engine printed none or another shape. No page draws it yet.

**Steps, test first:**

1. Add the test.

In `home/model.test.js`:

Directly above this line

```js
test("a Full access run with a missing worktree keeps its card, even alongside another run on the branch", () => {
```

insert

```js
test("runs keeps a run's last 2 hours, and leaves the key out when an engine prints none or another shape", () => {
  const status = fx("status/files.json"), activity = status.runs[0].activity;
  const read = (value) => runs({ api: 3, runs: [{ card: "t1", branch: "fix/x", activity: value }] }, "files").runs[0];
  assert.deepEqual(runs(status, "files").runs.map((r) => r.activity), status.runs.map((r) => r.activity));
  assert.deepEqual(read({ ...activity, later: 1 }).activity, activity); // only the keys Home knows
  for (const bad of [undefined, null, [], { ...activity, end: "now" }, { ...activity, tools: [1] }, { ...activity, failed: activity.failed.map(() => "1") }, { ...activity, commits: null }])
    assert.equal("activity" in read(bad), false);
});

```

2. Run the Verify command: the new test fails.

3. Write the code, and settle the open question in the design.

In `home/model.js`:

Replace

```js
  const replyWhy = (v) => (typeof v === "string" && v ? v.slice(0, 200) : null); // the engine's reason a message cannot be sent; bounded, drawn escaped
```

with

```js
  const replyWhy = (v) => (typeof v === "string" && v ? v.slice(0, 200) : null); // the engine's reason a message cannot be sent; bounded, drawn escaped
  // The run's last 2 hours in 24 buckets. `end` moves with each read: what draws it keeps `end` out of the page streams' digest (server.js, draw), or each read redraws every page.
  const activityOf = (a) => {
    const lists = ["tools", "failed", "waiting", "commits"];
    return Number.isInteger(a?.step) && Number.isInteger(a.end) && lists.every((k) => Array.isArray(a[k]) && a[k].length === 24 && a[k].every(Number.isInteger))
      ? { activity: { step: a.step, end: a.end, ...Object.fromEntries(lists.map((k) => [k, a[k]])) } } : null;
  };
```

Replace this part of a line

```js
    pr: str(r.pr), title: str(r.title), at: Number(r.updated_at) || 0, blocked:
```

with

```js
    pr: str(r.pr), title: str(r.title), at: Number(r.updated_at) || 0, ...activityOf(r.activity), blocked:
```

In `docs/decisions/2026-12-22-home-redesign.md`:

Replace

```markdown
- Answered here: the activity strip and "Recent work" have no ready source. The session files under `runs/<card>/sessions/` are overwritten, `muster status --json` has only `updated_at`, and `muster chat watch` throws the agent's own timestamps away (`muster/chat.py` stamps the time it emits). The source with no second copy of state is the agent's own session file through the chat reader, once `events()` keeps each row's own time. Waits come from the request files (`created_at` and the timed `audit`), commits from `git log` with epoch times. Not available anywhere: a count of failed tests (only "a tool call failed"), and a wait that never became a request. The strip draws only what these give.
```

with

```markdown
- Answered: the activity strip is drawn from the hook events that the engine logs for each run (`runs/<card>/prompt-seen.jsonl`, Sandboxed and Full access alike), which `muster status --json` reads as 24 five-minute buckets (`activity`), with commits from `git log`.
```

4. Run the Verify command: all tests pass.

**Verify:** `node --test home/model.test.js`

## Not in this plan

- Drawing the strip in Home: a later stage. `end` moves with each status read, so what draws the strip must keep `end` out of the digest of the page streams (`draw` in `home/server.js`).
- Trimming the log. `prompt-seen.jsonl` is append-only, about 100 bytes for each event, and goes with the run's folder when the run is cleaned up. Status reads at most its last 256 KiB.
- History from before this ships: a Full access run starts with an empty strip.
- A failure mark for Codex, pi and omp: they send no `PostToolUseFailure` hook.
- Subagent events: a helper's events (`agent_id`) stay dropped for both run kinds, and so does `SubagentActivity` for a Full access run. A Sandboxed pi run already logs `SubagentActivity` as `tool`, and that stays.
- A helper's permission question: it comes with `agent_id`, so it is dropped with the helper's other events and is not marked as `waiting` (#851).
- A question of a Sandboxed run that no hook event reports (a role's blocked note, a request that the engine opens): not marked as `waiting`. Its request is on the row already.
- A Full access run whose pull request merged while its session still lives reads as waiting until that session ends.
- A session whose process was killed sends no `SessionEnd`, so its wait stays open in the strip. The row itself already says that the session is gone.
