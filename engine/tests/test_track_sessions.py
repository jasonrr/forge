"""track.hooked: the hook events of a session reach the record, one file per session."""
import io
import json
import threading
import time
from pathlib import Path

import pytest

import muster.bridge as bridge
import muster.events as events
import muster.progress as progress
import muster.runs as runs
import muster.track as track
from tests.test_events import ns
from tests.test_redact import KEYS
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture


@pytest.fixture
def card(machine, tree):  # noqa: F811
    track.make(tree["wt"])
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


def hook(monkeypatch, card, event, **payload):
    payload.setdefault("cwd", card["cwd"])
    payload.setdefault("session_id", "s1")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return events.hook(ns(event))


def saved(card, name="s1"):
    return json.loads((track.session_dir(card["card"]) / f"{name}.json").read_text())


def test_legacy_relay_uses_git_ancestor_instead_of_session_history(card):
    from muster import relay

    track.session_dir(card["card"]).mkdir(parents=True, exist_ok=True)
    (track.session_dir(card["card"]) / "s1.json").write_text(json.dumps(
        {"session": "s1", "at": 10, "address": {"multiplexer": "relay", "pane": "ab12cd34"}}))
    cwd = f"{card['cwd']}/subfolder"
    Path(cwd).mkdir()
    registry = relay.folder() / "ab12cd34.json"
    registry.write_text(json.dumps({"id": "ab12cd34", "pid": 1, "started": "x", "cwd": cwd, "session": "s1"}))
    [entry] = relay.listing()
    assert (entry["cwd"], entry["track"]) == (cwd, card["cwd"])
    assert "track" not in json.loads(registry.read_text())


QUESTION = {"hook_event_name": "PermissionRequest", "tool_name": "AskUserQuestion", "tool_input": {
    "questions": [{"question": "Which color?", "options": [{"label": "Red"}, {"label": "Blue"}]}]}}


def test_prompt_works_and_ask_asks(card, monkeypatch):
    assert hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit") == 0
    assert saved(card)["state"] == "working"
    hook(monkeypatch, card, "ask", **QUESTION)
    assert saved(card)["state"] == "asking"
    assert saved(card)["ask"] == {"kind": "question", "text": "Which color?", "options": ["Red", "Blue"],
                                  "nowait": False, "tool": "AskUserQuestion",
                                  "sha": track.fingerprint("AskUserQuestion", QUESTION["tool_input"])}
    assert [s["state"] for s in track.sessions(card["card"])] == ["asking"]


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


def journaled(card):
    """The run's journal lines, without their times."""
    path = runs.run_dir(card["card"]) / "journal.jsonl"
    lines = map(json.loads, path.read_text().splitlines()) if path.exists() else []
    return [{key: value for key, value in line.items() if key != "at"} for line in lines]


def test_a_hook_event_that_clears_gone_is_journaled(card, monkeypatch):
    track.session_dir(card["card"]).mkdir(parents=True, exist_ok=True)
    (track.session_dir(card["card"]) / "s1.json").write_text(json.dumps(
        {"session": "s1", "state": "working", "at": 0, "agent": None, "address": None, "ask": None, "gone": True}))
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go")
    assert journaled(card) == [{"kind": "gone", "session": "s1", "gone": False, "why": ["prompt"], "by": "hook"}]
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="on")  # neither mark changes
    assert len(journaled(card)) == 1


@pytest.mark.parametrize("event", ["ask", "stop"])
def test_fresh_ask_and_stop_restore_gone(card, monkeypatch, event):
    path = track.session_dir(card["card"]) / "s1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"session": "s1", "state": "working", "at": 100, "agent": None,
                                "address": None, "ask": None, "gone": True}))
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", at=100)
    assert saved(card)["gone"] is True
    hook(monkeypatch, card, event, at=99, **(QUESTION if event == "ask" else {}))
    assert saved(card)["gone"] is True
    hook(monkeypatch, card, event, at=101, **(QUESTION if event == "ask" else {}))
    assert saved(card)["gone"] is False
    assert [line for line in journaled(card) if line["kind"] == "gone"] == [
        {"kind": "gone", "session": "s1", "gone": False, "why": [event], "by": "hook"}]


def test_gone_nowait_stop(card, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input={}, at=100)
    path = track.session_dir(card["card"]) / "s1.json"
    state = saved(card)
    state["gone"] = True
    path.write_text(json.dumps(state))
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=102)
    assert saved(card)["gone"] is False and saved(card)["ask"]["nowait"] is True
    assert [line for line in journaled(card) if line["kind"] == "gone"] == [
        {"kind": "gone", "session": "s1", "gone": False, "why": ["stop"], "by": "hook"}]


def test_gone_reversal_journal_failure_keeps_receipt(card, monkeypatch):
    path = track.session_dir(card["card"]) / "s1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"session": "s1", "state": "working", "at": 100, "agent": None,
                                "address": None, "ask": None, "gone": True}))
    (runs.run_dir(card["card"]) / "journal.jsonl").mkdir()
    assert hook(monkeypatch, card, "stop", hook_event_name="Stop", at=101) == 0
    assert saved(card)["gone"] is False and logged(card)[-1]["event"] == "stop"


def test_a_hook_event_that_changes_ended_is_journaled(card, monkeypatch):
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", at=100)
    ended = {"kind": "ended", "session": "s1", "ended": True, "by": "hook"}
    assert journaled(card) == [ended]
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="late", at=99)  # stale: dropped
    assert journaled(card) == [ended]
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=101)
    assert journaled(card) == [ended, {**ended, "ended": False}]


def test_a_journal_that_cannot_be_written_never_fails_the_hook(card, monkeypatch):
    (runs.run_dir(card["card"]) / "journal.jsonl").mkdir(parents=True)
    assert hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", at=100) == 0
    assert saved(card)["ended"] is True and saved(card)["state"] == "stopped"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=101)
    assert "prompt" in [line["event"] for line in logged(card)]  # the event line after the journal write is still written


def test_an_approval_names_the_tool_and_command(card, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", tool_input={"command": "touch x"})
    assert saved(card)["ask"]["kind"] == "approval"
    assert saved(card)["ask"]["text"] == "Bash: touch x"


def test_a_nowait_ask_survives_stop_and_a_prompt_ends_it(card, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input={})
    assert saved(card)["state"] == "asking" and saved(card)["ask"]["nowait"] is True
    hook(monkeypatch, card, "stop")
    assert saved(card)["state"] == "asking"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit")
    assert saved(card)["state"] == "working" and saved(card)["ask"] is None


def test_unrelated_tool_completions_keep_the_open_nowait_question(card, monkeypatch):
    spec = {"questions": [{"title": "Choose?", "options": ["A", "B"]}]}
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input=spec)
    ask = saved(card)["ask"]
    opened = saved(card)["ask_opened"]
    for event in ("PostToolUse", "PostToolUseFailure"):
        hook(monkeypatch, card, "prompt", hook_event_name=event, tool_name="Bash", tool_input={"command": "pwd"})
        assert saved(card)["state"] == "asking" and saved(card)["ask"] == ask
        assert saved(card)["ask_opened"] == opened
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="A")
    assert saved(card)["state"] == "working" and saved(card)["ask"] is None


def test_a_replacement_terminal_does_not_inherit_the_open_nowait_question(card, monkeypatch):
    spec = {"questions": [{"title": "Choose?", "options": ["A", "B"]}]}
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input=spec,
         address={"multiplexer": "herdr-app", "pane": "t1"})
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash",
         address={"multiplexer": "herdr-app", "pane": "t2"})
    assert saved(card)["state"] == "working" and saved(card)["ask"] is None


def test_a_nowait_ask_is_a_question_with_its_text_or_none(card, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input={})
    assert (saved(card)["ask"]["kind"], saved(card)["ask"]["text"]) == ("question", "")
    spec = {"questions": [{"question": "Which?", "options": ["A", "B"]}]}
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input=spec)
    assert saved(card)["ask"]["text"] == "Which?" and saved(card)["ask"]["options"] == ["A", "B"]


def test_a_codex_async_ask_keeps_its_title(card, monkeypatch):
    spec = {"questions": [{"title": "Approve the design?", "options": ["Approve", "Revise"]}]}  # Codex 0.178, from a real rollout
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input=spec)
    assert saved(card)["ask"]["text"] == "Approve the design?" and saved(card)["ask"]["options"] == ["Approve", "Revise"]


def test_a_nowait_ask_preserves_full_redacted_question_blocks(card, monkeypatch):
    secret = "ghp_" + "a" * 36
    long = "long " * 75
    spec = {"questions": [{"title": long, "options": []}, {"question": f"Use {secret}?", "options": [secret]}]}
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input=spec)
    ask = saved(card)["ask"]
    assert ask["text"] == long[:track.ASK_CUT]
    assert ask["questions"] == [{"text": long, "options": []}, {"text": "Use [redacted]?", "options": ["[redacted]"]}]
    assert secret not in json.dumps(ask)
    assert saved(card)["ask_opened"] > 0


def test_a_payload_ask_without_text_does_not_raise(card, monkeypatch):
    hook(monkeypatch, card, "ask", ask={"kind": "question", "options": ["A", 3, None]})
    assert saved(card)["ask"]["text"] == "" and saved(card)["ask"]["options"] == ["A"]


def test_a_very_long_session_id_is_hashed(card, monkeypatch):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="x" * 201)
    assert [p.name for p in track.session_dir(card["card"]).glob("*.json")] == [track.session_name({"session_id": "x" * 201}) + ".json"]
    assert len(track.session_name({"session_id": "x" * 201})) == 64


def test_a_ready_made_ask_is_kept_as_given(card, monkeypatch):
    hook(monkeypatch, card, "ask", ask={"kind": "question", "text": "T", "options": []})
    assert saved(card)["ask"] == {"kind": "question", "text": "T", "options": [], "nowait": False, "tool": None}


def test_stop_and_session_end_stop(card, monkeypatch):
    hook(monkeypatch, card, "ask", **QUESTION)
    hook(monkeypatch, card, "stop")
    assert saved(card)["state"] == "stopped"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit")
    hook(monkeypatch, card, "session-end")
    assert saved(card)["state"] == "stopped" and saved(card)["ask"] is None


def test_a_stop_event_reads_the_pull_request(monkeypatch, card):
    read = []
    monkeypatch.setattr(track, "read_at_stop", read.append)
    hook(monkeypatch, card, "prompt", prompt="go")
    assert read == []
    hook(monkeypatch, card, "stop")
    assert read == [card["card"]]


STOPS = json.loads((Path(__file__).parent / "contract/hooks/stop-background.json").read_text())


def test_stop_counts_the_helpers_that_still_run(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    assert saved(card)["state"] == "stopped" and saved(card)["helpers"] == 1
    assert saved(card)["stop_at"] == saved(card)["at"]


def test_a_background_command_holds_the_run_until_it_wakes_the_agent(monkeypatch, card):
    """The agent ended its turn to wait for its own command (a test run, a wait for CI): the row must not say that the
    agent waits for the person. The command's end wakes the agent, and the next Stop has none."""
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=101, background_tasks=STOPS["shell"]["background_tasks"])
    assert "helpers" not in saved(card) and saved(card)["commands"] == 1
    assert state(card, 102) == "wrapping" and state(card, 101 + track.WRAP) == "waiting"  # a server that never ends
    assert [line["event"] for line in logged(card)] == ["prompt"]  # the log opens no wait
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="<task-notification>done", at=103)
    assert "commands" not in saved(card)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=104, background_tasks=[])
    assert "commands" not in saved(card) and state(card, 105) == "waiting"


def test_the_next_prompt_and_the_next_stop_clear_the_helpers(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    hook(monkeypatch, card, "prompt", prompt="<agent-message>done</agent-message>")
    assert saved(card)["state"] == "working" and "helpers" not in saved(card) and "stop_at" not in saved(card)
    hook(monkeypatch, card, "stop", background_tasks=STOPS["after"]["background_tasks"])
    assert saved(card)["state"] == "stopped" and "helpers" not in saved(card)


def test_a_stop_with_a_bad_task_list_counts_none(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks={"type": "subagent", "status": "running"})
    assert "helpers" not in saved(card)
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=["x", {"type": "subagent", "status": "completed"}, None])
    assert "helpers" not in saved(card)


HELPER_ASK = json.loads((Path(__file__).parent / "contract/hooks/permission-background.json").read_text())["request"]
del HELPER_ASK["cwd"]  # the fixture's own folder: hook() gives the run's


def state(card, at):
    from muster import runs

    return track.answer(runs.load(card["card"]), at)["state"]


def helper(monkeypatch, card, name, at, agent_id="a74232978d2ea4e3f"):
    """An event of a helper that is no PermissionRequest: hooks/track.sh reports each as a prompt."""
    hook(monkeypatch, card, "prompt", hook_event_name=name, agent_id=agent_id, at=at)


def test_a_helper_s_permission_request_is_the_run_s_question_until_its_next_event(monkeypatch, card):
    """#851: the turn ended while a helper ran, and the helper then needs a permission: the row asks, it does not say
    Wrapping up. #864: the helper's next event says that its dialog closed, and the row stops asking then."""
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=101, background_tasks=STOPS["subagent"]["background_tasks"])
    assert state(card, 102) == "wrapping"
    hook(monkeypatch, card, "ask", at=127, **HELPER_ASK)
    [seen] = track.sessions(card["card"])
    assert seen["state"] == "asking" and seen["ask"]["text"] == "Bash: touch made-by-helper-4.txt"
    assert seen["ask"]["helper"] is True and "held" not in seen["ask"]
    assert saved(card)["state"] == "stopped" and saved(card)["at"] == 101  # the parent's own state and time stay
    # the person answered in the terminal, and the helper asks for its next command: the row shows that one
    hook(monkeypatch, card, "ask", at=128, **{**HELPER_ASK, "tool_input": {"command": "rm two"}})
    assert track.sessions(card["card"])[0]["ask"]["text"] == "Bash: rm two"
    from muster import runs
    got = track.answer(runs.load(card["card"]), 129)
    assert (got["state"], got["actor"]) == ("asking", "human")
    assert [line["event"] for line in logged(card)] == ["prompt", "ask", "ask"]
    helper(monkeypatch, card, "PostToolUse", 126)  # an event from before the question, landing late: ends nothing
    helper(monkeypatch, card, "PostToolUse", 129, agent_id="another")  # another helper's event: ends nothing
    assert state(card, 129) == "asking"
    helper(monkeypatch, card, "PostToolUse", 130)  # the helper went on: its dialog is closed
    assert state(card, 131) == "wrapping" and "helper_asks" not in saved(card)
    assert saved(card)["state"] == "stopped" and saved(card)["helpers"] == 1
    assert [line["event"] for line in logged(card)] == ["prompt", "ask", "ask", "answer"]


def test_a_helper_s_permission_request_beside_a_working_parent_asks_too(monkeypatch, card):
    """#864, case 2: a helper asks while its parent works. The parent's own events do not end the question, and the
    helper's end (SubagentStop) does."""
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "ask", at=110, **HELPER_ASK)
    assert state(card, 111) == "asking" and saved(card)["state"] == "working" and saved(card)["at"] == 100
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", at=112)  # the parent's own tool
    assert state(card, 113) == "asking" and [line["event"] for line in logged(card)] == ["prompt", "ask"]
    helper(monkeypatch, card, "SubagentStop", 114)
    assert state(card, 115) == "working" and [line["event"] for line in logged(card)] == ["prompt", "ask", "answer"]
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=120, background_tasks=STOPS["after"]["background_tasks"])
    assert state(card, 121) == "waiting"


def test_one_helper_s_end_does_not_end_another_helper_s_question(monkeypatch, card):
    """#864, case 4: h1 asks, h2 ends and wakes the parent, the parent stops again. h1's dialog is still open."""
    tasks = STOPS["subagent"]["background_tasks"]
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=101, background_tasks=tasks + tasks)
    hook(monkeypatch, card, "ask", at=110, **HELPER_ASK)
    helper(monkeypatch, card, "SubagentStop", 111, agent_id="h2")
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="<task-notification>", at=112)
    assert state(card, 113) == "asking"
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=114, background_tasks=tasks)
    assert state(card, 115) == "asking"
    # a Stop that names no running helper: no helper's dialog can be open (a SubagentStop that never came)
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="more", at=116)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=117, background_tasks=[])
    assert state(card, 118) == "waiting" and "helper_asks" not in saved(card)


def test_a_helper_s_question_and_the_parent_s_own(monkeypatch, card):
    """Found in the review of PR #870."""
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "ask", at=110, **HELPER_ASK, agent="codex")
    assert "command" not in saved(card)["helper_asks"][HELPER_ASK["agent_id"]]  # Home's Approve is not offered for it
    hook(monkeypatch, card, "ask", at=111, **QUESTION)  # the parent's own dialog
    helper(monkeypatch, card, "PostToolUse", 112)
    assert state(card, 113) == "asking" and [line["event"] for line in logged(card)] == ["prompt", "ask", "ask"]  # no answer line yet
    # the person typed a prompt: no dialog is open any more, whatever event of a helper never came
    hook(monkeypatch, card, "ask", at=114, **HELPER_ASK)
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go on", at=120)
    assert state(card, 121) == "working" and "helper_asks" not in saved(card)
    hook(monkeypatch, card, "ask", at=119, **HELPER_ASK)  # a question from before that prompt, landing late
    assert state(card, 121) == "working"
    # a Stop from before a question, landing after it, leaves the question; a task that is no shell keeps it too
    hook(monkeypatch, card, "ask", at=130, **HELPER_ASK)
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=125, background_tasks=[])
    assert state(card, 131) == "asking"
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=132, background_tasks=[{"type": "local_workflow", "status": "running"}])
    assert state(card, 133) == "asking"
    hook(monkeypatch, card, "stop", hook_event_name="Stop", at=134, background_tasks=[{"type": "shell", "status": "running"}])
    assert state(card, 135) == "wrapping" and "helper_asks" not in saved(card)
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", at=140)
    hook(monkeypatch, card, "ask", at=141, **HELPER_ASK)  # after the session ended
    assert "helper_asks" not in saved(card)


def test_a_helper_s_question_ends_with_the_session(monkeypatch, card):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=100)
    hook(monkeypatch, card, "ask", at=110, **HELPER_ASK)
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", at=111)
    assert "helper_asks" not in saved(card)


def test_a_helper_s_permission_request_passes_a_native_binding_and_the_relay(machine, tree, monkeypatch):  # noqa: F811
    from muster import relay

    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    assert track.bind_native("orca", "p", "claude", 42, tree["wt"])
    made = {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}
    native = {"address": {"multiplexer": "orca", "pane": "p"}, "agent": "claude", "native_track": True, "native_reporter": 42}
    hook(monkeypatch, made, "stop", **native, hook_event_name="Stop", agent_id="a1", at=time.time() + 1)
    assert not (track.session_dir(made["card"]) / "s1.json").exists()
    hook(monkeypatch, made, "prompt", **native, hook_event_name="UserPromptSubmit", prompt="go", at=time.time() + 2)
    hook(monkeypatch, made, "stop", **native, hook_event_name="Stop", at=time.time() + 3, background_tasks=STOPS["subagent"]["background_tasks"])
    hook(monkeypatch, made, "ask", **native, **HELPER_ASK, at=time.time() + 4)
    assert track.sessions(made["card"])[0]["state"] == "asking"
    monkeypatch.setattr(relay, "ask", lambda *a, **k: {"ok": True, "track": "/work/track"})
    proof = {"pid": 4242, "session_id": "s1"}
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    assert relay.hook_track("ab12", {**proof, "agent_id": "a1", "hook_event_name": "PermissionRequest"}) == "/work/track"
    assert relay.hook_track("ab12", {**proof, "agent_id": "a1", "hook_event_name": "PostToolUse"}) == "/work/track"
    assert relay.hook_track("ab12", {**proof, "hook_event_name": "PostToolUse"}) == "/work/track"


def test_a_dialog_after_a_stop_clears_the_helpers(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    hook(monkeypatch, card, "ask", tool_name="Bash", tool_input={"command": "ls"})
    assert saved(card)["state"] == "asking" and "helpers" not in saved(card) and "stop_at" not in saved(card)


def test_session_end_clears_the_helpers(monkeypatch, card):
    hook(monkeypatch, card, "prompt", prompt="go")
    hook(monkeypatch, card, "stop", background_tasks=STOPS["subagent"]["background_tasks"])
    hook(monkeypatch, card, "session-end")
    assert "helpers" not in saved(card) and "stop_at" not in saved(card)


def test_an_older_event_changes_nothing_and_a_missing_at_is_now(card, monkeypatch):
    hook(monkeypatch, card, "prompt", at=100.0)
    hook(monkeypatch, card, "stop", at=50.0)
    assert saved(card)["state"] == "working" and saved(card)["at"] == 100.0
    hook(monkeypatch, card, "stop")
    assert saved(card)["state"] == "stopped" and abs(saved(card)["at"] - time.time()) < 60


def test_agent_and_address_are_kept(card, monkeypatch):
    hook(monkeypatch, card, "prompt", agent="claude", address={"multiplexer": "herdr-core", "pane": "t22q"})
    hook(monkeypatch, card, "stop")
    assert saved(card)["agent"] == "claude"
    assert saved(card)["address"] == {"multiplexer": "herdr-core", "pane": "t22q"}


def test_a_secret_in_the_ask_is_not_saved(card, monkeypatch):
    secret = KEYS["anthropic"]
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash",
         tool_input={"command": f'curl -H "Authorization: Bearer {secret}"'})
    assert secret not in (track.session_dir(card["card"]) / "s1.json").read_text()


def test_a_parallel_tool_ending_keeps_the_dialog_open(card, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", tool_input={"command": "ls"})
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Read")
    assert saved(card)["state"] == "asking"
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": "ls"})
    assert saved(card)["state"] == "working"
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", tool_input={"command": "ls"})
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit")
    assert saved(card)["state"] == "working"
    hook(monkeypatch, card, "ask", ask={"kind": "question", "text": "T", "options": []})
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Read")
    assert saved(card)["state"] == "working"


def test_parallel_tools_of_the_same_name_keep_the_dialog_open(card, monkeypatch):
    """#457: only the dialog's own tool and input ends it. A denial interrupts the turn: no tool follows it, and the
    next prompt ends the asking state (seen live, 2.1.341)."""
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", tool_input={"command": "ls"})
    for command in ("sleep 3", "pwd", "date"):
        hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": command})
        assert saved(card)["state"] == "asking"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit")
    assert saved(card)["state"] == "working" and saved(card)["ask"] is None


def test_overlapping_calls_wait_for_the_lock(card, monkeypatch):
    import fcntl
    path = track.session_dir(card["card"]) / "s1.json.lock"
    link = {"card": card["card"]}
    with open(path, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        thread = threading.Thread(target=track.hooked, args=(link, "prompt", {"session_id": "s1"}))
        thread.start()
        thread.join(0.3)
        assert thread.is_alive() and not (track.session_dir(card["card"]) / "s1.json").exists()
    thread.join(5)
    assert saved(card)["state"] == "working"


def test_session_ids_become_file_names(card, monkeypatch):
    import hashlib
    hook(monkeypatch, card, "prompt", session_id=None)
    assert saved(card, "unknown")["state"] == "working"
    hook(monkeypatch, card, "prompt", session_id="../x/y")
    assert saved(card, hashlib.sha256(b"../x/y").hexdigest())["state"] == "working"


def test_events_hook_does_no_sandboxed_work_for_this_kind(card, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("called")
    for target in (progress.hooked, events.open_wait):
        monkeypatch.setattr(target.__module__ and __import__(target.__module__, fromlist=["x"]), target.__name__, boom)
    for event in ("prompt", "notification", "stop"):
        assert hook(monkeypatch, card, event) == 0
    monkeypatch.setattr(track, "hooked", boom)
    assert hook(monkeypatch, card, "prompt") == 0


def test_a_settle_that_breaks_is_logged_and_the_event_is_still_reported(card, monkeypatch):
    monkeypatch.setattr(bridge, "settle", lambda *a, **k: 1 / 0)
    assert hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit") == 0
    assert "settle prompt: division by zero" in events.log_path().read_text()
    assert saved(card)["state"] == "working"


def test_a_card_less_ask_prints_nothing(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"cwd": str(tmp_path)})))
    assert events.hook(ns("ask")) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("agent,prompt,tool,phase", [
    ("claude", "/forge:plan the work", None, "plan"),
    ("codex", "$forge:build the work", None, "build"),
    ("claude", None, "forge:review-branch", "review-branch"),
    ("claude", "Use /forge:plan", None, None),
    ("codex", "/forge:plan", None, None),
    ("codex", None, "forge:plan", None),
    ("pi", "/skill:plan", None, None),
    ("omp", "Use the plan skill", None, None),
])
def test_explicit_loop_phase(card, monkeypatch, agent, prompt, tool, phase):
    if tool:
        hook(monkeypatch, card, "prompt", agent=agent, hook_event_name="PostToolUse",
             tool_name="Skill", tool_input={"skill": tool})
    else:
        hook(monkeypatch, card, "prompt", agent=agent, hook_event_name="UserPromptSubmit", prompt=prompt)
    assert saved(card).get("phase") == phase


def test_skill_report_keeps_open_question_and_session_end_clears_phase(card, monkeypatch):
    hook(monkeypatch, card, "ask", agent="pi", **QUESTION)
    prior = saved(card)
    hook(monkeypatch, card, "prompt", agent="pi", hook_event_name="SubagentActivity", skill_entry="plan")
    assert saved(card) == {**prior, "phase": "plan", "phase_at": saved(card)["phase_at"]}
    hook(monkeypatch, card, "session-end", agent="pi")
    assert "phase" not in saved(card)


def test_phase_lifecycle_ignores_failure_malformed_and_clears_at_replacement(card, monkeypatch):
    hook(monkeypatch, card, "prompt", agent="claude", pid=1, hook_event_name="UserPromptSubmit", prompt="/forge:plan")
    hook(monkeypatch, card, "prompt", agent="claude", hook_event_name="PostToolUseFailure",
         tool_name="Skill", tool_input={"skill": "forge:build"})
    hook(monkeypatch, card, "prompt", agent="claude", hook_event_name="PostToolUse", tool_name="Skill", tool_input=[])
    hook(monkeypatch, card, "stop", agent="claude")
    assert saved(card)["phase"] == "plan"
    hook(monkeypatch, card, "prompt", agent="claude", hook_event_name="PostToolUse",
         tool_name="Skill", tool_input={"skill": "another:plan"})
    assert "phase" not in saved(card)
    hook(monkeypatch, card, "prompt", agent="claude", pid=1, hook_event_name="UserPromptSubmit", prompt="/forge:build")
    hook(monkeypatch, card, "prompt", agent="claude", pid=2, hook_event_name="UserPromptSubmit", prompt="continue")
    assert "phase" not in saved(card)


def test_relay_chat_cannot_deliver_on_another_branch_or_detached_head(card):
    from muster import relay

    held = relay.Relay("test", "claude", card["cwd"], [], None, ())
    held.session, held.state, held.proc = "s1", "idle", object()
    track.git(card["cwd"], "checkout", "-qb", "other")
    for op in ("send", "answer", "cancel"):
        assert "branch other" in held.handle({"op": op, "text": "hello"})["why"]
    held.queue.append((1, "waiting"))
    held.next_queued()
    assert held.queue == [(1, "waiting")] and held.out.empty()
    track.git(card["cwd"], "checkout", "--detach")
    (track.git_path(card["cwd"], "--absolute-git-dir") / "muster-card.json").unlink()
    assert "detached HEAD" in held.handle({"op": "send", "text": "hello"})["why"]
    assert held.handle({"op": "end"})["ok"]


def test_relay_hook_ignores_inherited_identity_and_routes_owner(card, monkeypatch, tmp_path):
    from muster import relay

    monkeypatch.setenv("MUSTER_RELAY", "test")
    monkeypatch.setattr(relay, "hook_track", lambda *_: None)
    hook(monkeypatch, card, "prompt")
    assert not track.sessions(card["card"])
    monkeypatch.setattr(relay, "hook_track", lambda *_: card["cwd"])
    hook(monkeypatch, card, "prompt", cwd=str(tmp_path))
    assert saved(card)["address"] == {"multiplexer": "relay", "pane": "test"}


def test_hook_rejects_a_link_to_another_worktrees_run(card, monkeypatch, tree):
    other_tree = tree["wt"].with_name("other")
    track.git(tree["main"], "worktree", "add", "-b", "feat/other", str(other_tree))
    other = track.make(other_tree)
    link = track.git_path(tree["wt"], "--absolute-git-dir") / "muster-card.json"
    other_link = track.git_path(other_tree, "--absolute-git-dir") / "muster-card.json"
    link.write_bytes(other_link.read_bytes())
    assert hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit") == 0
    assert track.sessions(other) == []



@pytest.mark.parametrize("damage", ["torn", "foreign"])
def test_a_hook_recovers_a_damaged_link_before_reporting(card, monkeypatch, damage):
    from muster import core, runs

    path = track.git_path(card["cwd"], "--absolute-git-dir") / core.CARD_FILE
    foreign = "t_0000f001"
    run = runs.load(card["card"])
    core.save_json(runs.run_dir(foreign) / "run.json",
                   {**run, "card": foreign, "nonce": "f" * 32})
    if damage == "torn":
        path.write_text('{"card":')
    else:
        core.save_json(path, {**json.loads(path.read_text()), "card": foreign})
    assert hook(monkeypatch, card, "stop", recover_link=True) == 0
    assert json.loads(path.read_text())["card"] == card["card"]
    assert saved(card)["state"] == "stopped"
    assert not track.sessions(foreign)


def test_a_native_hook_without_proof_cannot_clear_a_previous_binding(card, monkeypatch):
    from muster.multiplexers import herdr_core

    address = {"multiplexer": "herdr-core", "pane": "t9"}
    hook(monkeypatch, card, "prompt", address=address, native_track=True)
    hook(monkeypatch, card, "stop", address=address)
    monkeypatch.setattr(herdr_core, "track_address", lambda _: None)
    assert not track.session_owns_track(card["card"], saved(card))


@pytest.mark.parametrize("mux", ["orca", "herdr", "tmux", "rex"])
def test_native_session_loses_ownership_on_move_and_replacement(card, tree, monkeypatch, mux):
    from muster import core

    owner = {"pid": 123, "started": "one"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner.copy())
    address = {"multiplexer": mux, "pane": "pane1"}
    path = track.binding_path(mux, "pane1")
    core.save_json(path, {"owner": owner.copy(), "track": card["cwd"], "card": card["card"], "at": 1})
    session = {"address": address, "agent": "codex", "native_track": True, "native_owner": owner.copy(), "native_binding_at": 1, "at": 1}
    assert track.session_owns_track(card["card"], session)
    core.save_json(path, {"owner": owner.copy(), "track": str(tree["main"]), "card": None, "at": 2})
    assert not track.session_owns_track(card["card"], session)
    core.save_json(path, {"owner": owner.copy(), "track": card["cwd"], "card": card["card"], "at": 3})
    assert not track.session_owns_track(card["card"], session)  # a return needs a new event
    session["at"] = 4  # an unbound delayed event cannot establish the new binding
    assert not track.session_owns_track(card["card"], session)
    session["native_binding_at"] = 3
    owner["started"] = "two"
    assert not track.session_owns_track(card["card"], session)


def test_legacy_native_session_cannot_reclaim_a_bound_pane(card):
    from muster import core

    address = {"multiplexer": "orca", "pane": "pane1"}
    session = {"address": address, "agent": "codex"}
    assert track.session_owns_track(card["card"], session)
    core.save_json(track.binding_path("orca", "pane1"), {"owner": {}, "card": card["card"]})
    assert not track.session_owns_track(card["card"], session)


def test_native_hook_saves_owner_proof(card, monkeypatch):
    owner = {"pid": 123, "started": "one"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    from muster import core

    core.save_json(track.binding_path("orca", "pane1"), {"owner": owner, "card": card["card"], "at": 1})
    track.hooked(card, "prompt", {"session_id": "s1", "agent": "codex", "native_track": True,
                                   "native_reporter": 123, "address": {"multiplexer": "orca", "pane": "pane1"}})
    assert saved(card)["native_owner"] == owner


def test_unbound_session_with_proof_does_not_survive_replacement(card, monkeypatch):
    owner = {"pid": 123, "started": "first"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner.copy())
    session = {"address": {"multiplexer": "orca", "pane": "pane"}, "agent": "codex", "native_owner": owner.copy()}
    assert track.session_owns_track(card["card"], session)
    owner["started"] = "second"
    assert not track.session_owns_track(card["card"], session)


def test_native_move_withholds_chat_and_held_answer(card, monkeypatch):
    from muster import chat, core

    owner = {"pid": 123, "started": "start"}
    address = {"multiplexer": "herdr", "pane": "pane"}
    path = track.binding_path("herdr", "pane")
    core.save_json(path, {"owner": owner, "card": card["card"], "track": card["cwd"], "at": 1})
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    track.hooked(card, "prompt", {"session_id": "s1", "agent": "claude", "address": address,
                                  "native_track": True, "native_reporter": 123})
    assert chat.session_of(card["card"])["session"] == "s1"
    req = {"run": {"kind": "full-access"}, "run_card": card["card"], "session": "s1"}
    assert bridge.held_refusal(req) is None
    core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})
    assert chat.session_of(card["card"]) is None
    assert "changed tracks" in bridge.held_refusal(req)
