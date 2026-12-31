"""`muster decisions list --json`'s `waiting`: each way an agent waits for the person, driven through the real hooks and
records, is one entry with an id of that one occurrence. Home sends one notification for each id."""
import json
import re
import time

import pytest

from muster import cli, config, decisions, track
from tests import stored
from tests.test_runs import clone, machine  # noqa: F401
from tests.test_track import tree  # noqa: F401
from tests.test_track_approve import asks
from tests.test_track_sessions import HELPER_ASK, hook, saved


@pytest.fixture
def card(standalone_home, machine, tree):  # noqa: F811 - the home first, so the record lands in it
    config.load_file()
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


@pytest.fixture
def home(standalone_home):
    config.load_file()
    return standalone_home


@pytest.fixture
def waiting(capsys):
    def read():
        capsys.readouterr()
        assert cli.standalone(["decisions", "list", "--json"]) == 0
        found = json.loads(capsys.readouterr().out)["waiting"]
        # what home/push.js takes: another id or kind rings nothing there
        assert all(re.fullmatch("[0-9a-f]{16}", w["id"]) and w["kind"] in ("question", "permission", "wait", "merge") for w in found)
        return found
    return read


def request(kind="question", card="t_1", **more):
    asked = {"questions": [{"text": "Which?", "header": "Q", "multi": False, "options": [{"label": "a"}]}], "choices": [["a", "b"]]}
    return decisions.create(kind, card, alive=time.time(), **(asked if kind == "question" else {"tool": {"name": "Bash"}}), **more)


def build(head="h", card="t_1", **more):
    labels = ["Merge pr", "Send back…"]
    return decisions.create("build", card, **{"run": {}, "pr": "https://x/pull/1", "head": head, "actions": ["merge", "send-back"], "choices": [labels],
                                              "questions": [{"text": "Merge?", "header": "Build", "multi": False, "options": [{"label": x} for x in labels]}], **more})


def kinds(found):
    return [(w["kind"], w["run_card"], w["request"]) for w in found]


def test_a_question_and_a_permission_request_wait_under_their_own_ids(home, waiting):
    one, two = request()["id"], request("permission", "t_2")["id"]
    assert sorted(w["id"] for w in waiting()) == sorted([one, two])
    assert sorted(kinds(waiting())) == [("permission", "t_2", two), ("question", "t_1", one)]


def test_what_the_orchestrator_holds_a_release_and_an_answered_request_do_not_wait(home, waiting):
    held = request(holder="orchestrator")["id"]
    request(card="t_2", release={"ask": "waiting", "branch": "production", "changes": []})
    decisions.transition(request("permission", "t_3")["id"], ("open",), "answered", answer={"decision": "allow"})
    assert waiting() == []
    decisions.update(held, holder=None)
    assert [w["id"] for w in waiting()] == [held], "handed up, it waits under the id it had"


def test_a_question_that_does_not_hold_the_agent_waits_until_the_person_writes(card, waiting, monkeypatch):
    def ask():
        hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input={})
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go")
    assert waiting() == []
    ask()
    [first] = waiting()
    assert kinds([first]) == [("question", card["card"], None)] and waiting() == [first]
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="yes")
    assert waiting() == []
    ask()
    [second] = waiting()
    assert second["id"] != first["id"]


@pytest.mark.parametrize("server", [True, False], ids=["answered in Home", "answered in the terminal"])
def test_a_codex_approval_waits_and_the_same_command_again_is_another_one(card, waiting, monkeypatch, server):
    more = {} if server else {"codex": None}
    asks(monkeypatch, card, **more)
    [first] = waiting()
    assert kinds([first]) == [("permission", card["card"], None)]
    assert "touch" not in json.dumps(first)
    asks(monkeypatch, card, **more)
    [second] = waiting()
    assert second["id"] != first["id"]


def test_a_helpers_dialog_waits_once(card, waiting, monkeypatch):
    now = time.time()
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=now - 20)
    hook(monkeypatch, card, "ask", at=now - 10, **HELPER_ASK)
    [first] = waiting()
    assert first["kind"] == "permission" and first["request"] is None
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Read", at=now - 5)
    assert waiting() == [first], "the parent's own work is no new dialog"


def test_each_open_dialog_waits_also_beside_a_question_that_does_not_hold_the_agent(card, waiting, monkeypatch):
    now = time.time()
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go", at=now - 20)
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input_async", tool_input={}, at=now - 15)
    [question] = waiting()
    hook(monkeypatch, card, "ask", at=now - 10, **HELPER_ASK)
    assert sorted(w["kind"] for w in waiting()) == ["permission", "question"] and question in waiting()
    hook(monkeypatch, card, "ask", at=now - 9, **{**HELPER_ASK, "agent_id": "another"})
    assert len({w["id"] for w in waiting()}) == 3


def test_a_held_dialog_is_its_request_and_nothing_more_once_that_ended(card, waiting, monkeypatch):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go")
    track.hooked({"card": card["card"], "worktree": card["cwd"]}, "ask",
                 {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "x"}, "session_id": "s1", "cwd": card["cwd"]},
                 bridged=True)
    assert saved(card)["state"] == "asking"
    rid = request("permission", card["card"], session="s1")["id"]
    assert [w["id"] for w in waiting()] == [rid]
    decisions.transition(rid, ("open",), "answered", answer={"decision": "allow"})
    assert waiting() == []
    decisions.transition(rid, ("answered",), "stale", outcome="gone")
    assert waiting() == [], "it rang already"


def test_an_agent_that_only_stopped_does_not_wait(card, waiting, monkeypatch):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go")
    hook(monkeypatch, card, "stop", hook_event_name="Stop")
    assert waiting() == []


def test_a_sandboxed_wait_and_the_question_that_opened_it_are_one(home, waiting):
    stored.make("t_1", {"repo": "o/r", "launch": {"branch": "b"}, "card": "t_1"}, "asking")
    wait = stored.wait("t_1")["id"]
    assert kinds(waiting()) == [("wait", "t_1", None)] and waiting()[0]["id"] == wait
    rid = request()["id"]
    assert [w["id"] for w in waiting()] == [rid]


def test_a_ready_merge_waits_once_for_a_pull_request_and_again_after_a_send_back(home, waiting):
    first = build("h1")["id"]
    [one] = waiting()
    assert kinds([one]) == [("merge", "t_1", first)]
    decisions.transition(first, ("open",), "stale", outcome="another push")
    second = build("h2")["id"]
    assert [w["id"] for w in waiting()] == [one["id"]], "a push by the agent is no new ring"
    decisions.transition(second, ("open",), "answered", answer={"action": "send-back"})
    assert waiting() == []
    third = build("h3")["id"]
    [again] = waiting()
    assert again["id"] != one["id"]
    assert third


def test_each_message_to_the_agent_lets_a_ready_merge_wait_again_once_the_agent_took_it(card, waiting, monkeypatch):
    monkeypatch.setattr(decisions, "unready", lambda *a, **k: None)
    hook(monkeypatch, card, "UserPromptSubmit", session_id="s1")
    build(card=card["card"])
    ids = {waiting()[0]["id"]}
    for turn in (2, 3):
        track.noted(card["card"])
        assert waiting() == [], "sent back a moment ago"
        time.sleep(0.01)
        hook(monkeypatch, card, "UserPromptSubmit", session_id="s1")
        ids.add(waiting()[0]["id"])
        assert len(ids) == turn


def test_a_wait_rings_when_the_runs_merge_is_stuck_and_not_while_its_checks_run(home, waiting, monkeypatch):
    stored.make("t_1", {"repo": "o/r", "launch": {"branch": "b"}, "card": "t_1"}, "asking")
    wait = stored.wait("t_1")["id"]
    build()
    stop = {"label": "Merge pr", "why": "conflicts", "stuck": True}
    monkeypatch.setattr(decisions, "unready", lambda *a, **k: stop)
    assert [(w["id"], w["kind"]) for w in waiting()] == [(wait, "wait")]
    stop = {**stop, "stuck": False}
    assert waiting() == []


@pytest.mark.parametrize("opened,rings", [("asked", True), ("conflicts", True), ("idle", False)])
def test_a_wait_beside_a_merge_that_a_rule_makes_rings_when_the_agent_asks(home, waiting, opened, rings):
    stored.make("t_1", {"repo": "o/r", "launch": {"branch": "b"}, "card": "t_1"}, "asking")
    stored.wait("t_1", opened=opened)
    build(rule={"state": "wait"})
    assert [w["kind"] for w in waiting()] == ["wait"] * rings


def test_a_wait_that_a_flush_writes_after_the_answer_is_told_by_the_time_of_its_hook(home, waiting):
    stored.make("t_1", {"repo": "o/r", "launch": {"branch": "b"}, "card": "t_1"}, "asking")
    rid = request("permission")["id"]
    fired = time.time_ns()
    decisions.transition(rid, ("open",), "done", outcome="Allowed")
    wait = stored.wait("t_1", key=f"t_1:wait:{fired}")
    assert waiting() == []
    decisions.transition(wait["id"], ("open",), "done", outcome="prompt")
    stored.wait("t_1", key=f"t_1:wait:{time.time_ns()}")
    assert [w["kind"] for w in waiting()] == ["wait"], "a later ask of the agent rings"


def test_a_wait_that_began_under_a_permission_request_rings_no_second_time_after_the_answer(home, waiting):
    stored.make("t_1", {"repo": "o/r", "launch": {"branch": "b"}, "card": "t_1"}, "asking")
    rid = request("permission")["id"]
    stored.wait("t_1")
    assert [w["id"] for w in waiting()] == [rid]
    decisions.transition(rid, ("open",), "done", outcome="Allowed")
    assert waiting() == []


def test_a_merge_that_cannot_work_now_or_that_a_rule_makes_does_not_wait(home, waiting, monkeypatch):
    build(rule={"state": "wait"})
    assert waiting() == []
    build(card="t_2")
    monkeypatch.setattr(decisions, "unready", lambda *a, **k: {"label": "Merge pr", "why": "its checks still run", "stuck": False})
    assert waiting() == []


def test_a_send_back_by_the_orchestrator_is_no_new_ring(home, waiting):
    first = build("h1")["id"]
    [one] = waiting()
    decisions.transition(first, ("open",), "answered", answer={"action": "send-back", "by": "orchestrator"})
    build("h2")
    assert [w["id"] for w in waiting()] == [one["id"]]
