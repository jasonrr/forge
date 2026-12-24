"""muster chat watch: the chat of a run's terminal session as a stream, and the session it follows."""
import json
import os
import time

import pytest

from muster import chat, runs, track
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_reply import ADDRESS, card, waiting  # noqa: F401 - fixtures
from tests.test_track_sessions import QUESTION, hook, saved

SID = "5f0c2a9e-0000-4000-8000-000000000001"


def user(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n"


@pytest.fixture
def run(card, monkeypatch, tmp_path):  # noqa: F811
    waiting(monkeypatch, card, session=SID, address=ADDRESS, agent="claude")
    path = tmp_path / ".claude/projects/x" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True)
    return card, path


def go(card, path=None, rounds=0, steps=(), home=None, **kw):
    got, todo = [], list(steps)
    chat.watch(card["card"], got.append, sleep=lambda s: todo.pop(0)() if todo else None, rounds=rounds,
               home=home or path.parents[2].parent if path else home, **kw)
    return got


def test_session_of(card, monkeypatch):  # noqa: F811
    assert chat.session_of(card["card"]) is None
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude", pid=os.getpid())
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="b",
         address={"multiplexer": "relay", "pane": "r1"}, agent="claude")
    assert chat.session_of(card["card"])["session"] == "a"  # a relay session is no terminal chat
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="c", address=ADDRESS, agent="codex")
    assert chat.session_of(card["card"])["session"] == "a"  # #741: a's process runs, so c in its pane is its child
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", session_id="a", address=ADDRESS)
    assert chat.session_of(card["card"])["session"] == "c"  # a ended: the next one in its pane
    path = track.session_dir(card["card"]) / "c.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "gone": True}))
    assert chat.session_of(card["card"]) is None  # a ended, c is gone, b is a relay
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="../x", address=ADDRESS, agent="claude")
    assert chat.session_of(card["card"]) is None  # an id that is no file name


def test_sessions_of_an_older_engine_keep_the_newest(card, monkeypatch):  # noqa: F811
    for name in ("a", "b"):
        waiting(monkeypatch, card, session=name, address=ADDRESS, agent="claude")
        path = track.session_dir(card["card"]) / f"{name}.json"
        path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items() if k != "first"}))
    assert chat.session_of(card["card"])["session"] == "b"


OTHER = {**ADDRESS, "pane": "t2"}


def test_a_session_with_no_process_to_prove_does_not_hold_its_pane(card, monkeypatch):  # noqa: F811
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="codex")  # Codex reports no pid; it may be dead
    waiting(monkeypatch, card, session="b", address=ADDRESS, agent="codex")
    assert chat.session_of(card["card"])["session"] == "b"  # the agent in the pane now, never a dead one's chat


def test_a_second_agent_in_another_pane_never_takes_the_chat(card, monkeypatch):  # noqa: F811
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="codex")
    waiting(monkeypatch, card, session="b", address=OTHER, agent="claude", pid=os.getpid())
    assert chat.session_of(card["card"])["session"] == "a"
    path = track.session_dir(card["card"]) / "a.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "gone": True}))
    assert chat.session_of(card["card"])["session"] == "b"


def test_an_ended_session_has_no_chat(card, monkeypatch):  # noqa: F811
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="codex")
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", session_id="a", address=ADDRESS)
    assert chat.session_of(card["card"]) is None  # the next agent in its pane has not reported: nothing to type into
    waiting(monkeypatch, card, session="b", address=OTHER, agent="codex")
    assert chat.session_of(card["card"])["session"] == "b"  # and it does not hold the chat over a live agent
    waiting(monkeypatch, card, session="kid", address=OTHER, agent="codex")
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", session_id="kid", address=OTHER)
    assert chat.session_of(card["card"])["session"] == "b"  # an ended child, seen last, does not take it either


def test_a_cleared_session_keeps_its_pane(card, monkeypatch):  # noqa: F811
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude", pid=os.getpid())
    waiting(monkeypatch, card, session="b", address=OTHER, agent="claude", pid=os.getpid())
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", session_id="a", address=ADDRESS)  # /clear: the process runs on
    assert chat.session_of(card["card"]) is None  # not b: the chat stays with the first pane
    waiting(monkeypatch, card, session="a2", address=ADDRESS, agent="claude", pid=os.getpid())
    assert chat.session_of(card["card"])["session"] == "a2"


def test_a_resumed_session_is_not_older_than_the_one_that_started_meanwhile(card, monkeypatch):  # noqa: F811
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="codex")
    hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", session_id="a", address=ADDRESS)
    waiting(monkeypatch, card, session="b", address=OTHER, agent="codex")
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="a", address=ADDRESS, prompt="go on")
    assert chat.session_of(card["card"])["session"] == "b"


def test_the_state_is_of_the_chats_own_session(card, monkeypatch):  # noqa: F811
    def state(session):
        return chat.state_of(runs.load(card["card"]), time.time(), session=session)

    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="a", address=ADDRESS)
    waiting(monkeypatch, card, session="b", address=OTHER)
    assert (state("a"), state("b")) == ("working", "idle")
    hook(monkeypatch, card, "ask", session_id="b", address=OTHER, **QUESTION)
    assert (state("a"), state("b")) == ("working", "blocked")  # b's dialog is not a's
    hook(monkeypatch, card, "ask", session_id="b", address=OTHER, ask={"kind": "question", "text": "Which?", "nowait": True})
    assert (state("a"), state("b")) == ("working", "idle")


def test_a_session_whose_process_exited_does_not_hold_the_chat(card, monkeypatch):  # noqa: F811
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude", pid=4242)
    waiting(monkeypatch, card, session="b", address=ADDRESS, agent="claude")
    monkeypatch.setattr(track, "alive", lambda pid, started=None: pid != 4242)
    assert chat.session_of(card["card"])["session"] == "b"


def test_state_of(card, monkeypatch):  # noqa: F811
    def state():
        return chat.state_of(runs.load(card["card"]), time.time())

    waiting(monkeypatch, card, address=ADDRESS, agent="claude")
    assert state() == "idle"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=ADDRESS)
    assert state() == "working"
    path = track.session_dir(card["card"]) / "s1.json"
    path.write_text(json.dumps({**saved(card), "at": time.time() - track.QUIET - 60}))
    assert state() == "working"  # quiet: maybe stuck in a turn
    with monkeypatch.context() as patch:
        patch.setattr(track, "pr_of", lambda card: {"state": "ready", "number": 7, "head": "h1", "total": 0})
        assert track.answer(runs.load(card["card"]), time.time())["state"] == "ready"
        assert chat.state_of(runs.load(card["card"]), time.time(), session="s1") == "working"  # a ready pull request does not hide a stuck turn
        assert track.interrupt_to(runs.load(card["card"]), time.time(), session="s1", proven=False)["session"] == "s1"
    hook(monkeypatch, card, "ask", address=ADDRESS, **QUESTION)
    assert state() == "blocked"
    hook(monkeypatch, card, "ask", address=ADDRESS, ask={"kind": "question", "text": "Which?", "nowait": True})
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "asking"
    assert state() == "idle"  # #740: a nowait ask opens no dialog


def test_not_a_full_access_run(run, monkeypatch):
    card, path = run
    monkeypatch.setattr(track, "is_ours", lambda r: False)
    got = go(card, path)
    assert [(e["kind"], e["text"]) for e in got] == [("notice", "This is not a Full access run.")]


def test_a_watch_for_another_session_is_gone_at_once(run):
    card, path = run
    path.write_text(user("one"))
    assert [(e["kind"], e.get("state")) for e in go(card, path, want="old")] == [("state", "gone")]
    assert [e["kind"] for e in go(card, path, want=SID)] == ["said", "state"]


def test_a_session_in_another_process_or_terminal_starts_again(card, monkeypatch):  # noqa: F811
    def first(name):
        return saved(card, name)["first"]

    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude", pid=4242)
    was = first("a")
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude", pid=4242)
    assert first("a") == was  # the same life
    waiting(monkeypatch, card, session="a", address=ADDRESS, agent="claude", pid=4343)  # killed, then resumed
    assert first("a") > was
    was = first("a")
    waiting(monkeypatch, card, session="a", address=OTHER, agent="claude", pid=4343)
    assert first("a") > was


def test_no_session_is_gone(card):  # noqa: F811
    got = []
    assert chat.watch(card["card"], got.append) == 0
    assert [(e["kind"], e["state"]) for e in got] == [("state", "gone")]


def test_first_read_then_state(run):
    card, path = run
    path.write_text(user("one") + user("two"))
    got = go(card, path)
    assert [e["kind"] for e in got] == ["said", "said", "state"]
    assert [e["n"] for e in got] == [1, 2, 3] and all(isinstance(e["at"], float) for e in got)
    assert [e.get("q") for e in got] == [1, 2, None]
    assert got[-1]["state"] == "idle" and got[-1]["why"] is None


def test_first_read_keeps_the_last_200(run):
    card, path = run
    path.write_text("".join(user(f"m{i}") for i in range(300)))
    got = go(card, path)
    assert got[0]["kind"] == "notice" and got[0]["text"] == "Earlier messages are in the terminal."
    said = [e for e in got if e["kind"] == "said"]
    assert len(said) == 200 and said[-1]["text"] == "m299" and said[0]["text"] == "m100"
    assert len({e["q"] for e in said}) == 200 and all(isinstance(e["q"], int) for e in said)


def test_a_long_file_is_read_from_its_tail(run, monkeypatch):
    card, path = run
    lines = [user(f"message {i:03}") for i in range(30)]
    path.write_text("".join(lines))
    monkeypatch.setattr(chat, "TAIL", 400)
    got = go(card, path)
    assert got[0]["kind"] == "notice"
    said = [e["text"] for e in got if e["kind"] == "said"]
    assert 0 < len(said) < 30 and said[-1] == "message 029"
    assert said == [f"message {i:03}" for i in range(30 - len(said), 30)]


def test_new_lines_and_half_lines_show_in_later_rounds(run):
    card, path = run
    path.write_text(user("one"))
    more = user("two")

    def append(text):
        return lambda: path.open("a").write(text)

    got = go(card, path, rounds=3, steps=[append(user("two")), append(more[:20]), append(more[20:])])
    said = [(e["text"], e["q"]) for e in got if e["kind"] == "said"]
    assert said == [("one", 1), ("two", 2), ("two", 3)]
    assert [e["n"] for e in got] == list(range(1, len(got) + 1))


def test_a_half_line_waits_for_its_end(run):
    card, path = run
    path.write_text("")
    half = user("late")
    got = go(card, path, rounds=2, steps=[lambda: path.open("a").write(half[:15]), lambda: path.open("a").write(half[15:])])
    assert [e["text"] for e in got if e["kind"] == "said"] == ["late"]
    assert [e["kind"] for e in got].index("said") == len(got) - 1


def test_a_shorter_file_is_read_again_from_the_start(run):
    card, path = run
    path.write_text(user("first one") + user("second one"))
    got = go(card, path, rounds=1, steps=[lambda: path.write_text(user("z"))])
    assert [(e["text"], e["q"]) for e in got if e["kind"] == "said"] == [("first one", 1), ("second one", 2), ("z", 3)]


def test_no_file_at_the_start(run):
    card, path = run
    got = go(card, path, rounds=2, steps=[lambda: None, lambda: path.write_text("".join(user(f"m{i}") for i in range(300)))])
    assert [e["kind"] for e in got[:2]] == ["notice", "state"]
    assert got[0]["text"].startswith("No session file was found")
    rest = got[2:]
    assert rest[0]["text"] == "Earlier messages are in the terminal."
    said = [e for e in rest if e["kind"] == "said"]
    assert len(said) == 200 and len({e["q"] for e in said}) == 200


def test_asking_is_blocked(run, monkeypatch):
    card, path = run
    path.write_text("")
    got = go(card, path, rounds=1, steps=[lambda: hook(monkeypatch, card, "ask", session_id=SID, address=ADDRESS, **QUESTION)])
    assert [e["state"] for e in got if e["kind"] == "state"] == ["idle", "blocked"]


def test_a_nowait_ask_is_not_blocked(run, monkeypatch):
    card, path = run
    path.write_text("")
    ask = {"kind": "question", "text": "Which?", "nowait": True}
    got = go(card, path, rounds=1, steps=[lambda: hook(monkeypatch, card, "ask", session_id=SID, address=ADDRESS, ask=ask)])
    assert [e["state"] for e in got if e["kind"] == "state"] == ["idle"]


def test_a_second_session_does_not_end_the_watch(run, monkeypatch):
    card, path = run
    path.write_text("")

    def child():
        hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="child", address=ADDRESS, agent="claude")

    hook(monkeypatch, card, "stop", session_id=SID, address=ADDRESS, pid=os.getpid())  # the parent's process runs
    got = go(card, path, rounds=2, steps=[child])
    assert "gone" not in [e.get("state") for e in got]  # #741


def test_a_gone_session_ends_the_watch(run):
    card, path = run
    path.write_text("")

    def end():
        p = track.session_dir(card["card"]) / f"{SID}.json"
        p.write_text(json.dumps({**saved(card, SID), "gone": True}))

    got = go(card, path, rounds=5, steps=[end])
    assert got[-1]["kind"] == "state" and got[-1]["state"] == "gone"


def test_a_native_terminal_move_closes_before_reading_its_new_lines(run, monkeypatch):
    card, path = run
    owner = [card["cwd"]]
    from muster.multiplexers import herdr_core
    monkeypatch.setattr(herdr_core, "track_address", lambda pane: owner[0])
    path.write_text(user("original"))

    def move():
        owner[0] = "/other-track"
        with path.open("a") as out:
            out.write(user("private on the new track"))

    got = go(card, path, rounds=1, steps=[move])
    assert "private" not in str(got)
    assert got[-1]["state"] == "gone" and got[-1]["changed"] is True


ALL = frozenset({"claude", "codex", "pi", "omp"})


def _child_row(tid, name="Bash", cmd="ls"):
    block = {"type": "tool_use", "id": tid, "name": name, "input": {"command": cmd}}
    return json.dumps({"type": "assistant", "isSidechain": True, "message": {"role": "assistant", "content": [block]}}) + "\n"


def _child_result(tid):
    block = {"type": "tool_result", "tool_use_id": tid}
    return json.dumps({"type": "user", "isSidechain": True, "message": {"role": "user", "content": [block]}}) + "\n"


def _child_file(path, name="agent-a1"):
    return path.with_suffix("") / "subagents" / f"{name}.jsonl"


def _write_child(path, rows, desc="Review task 4", name="agent-a1", old=False):
    def write():
        p = _child_file(path, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        if desc is not None:
            p.with_suffix(".meta.json").write_text(json.dumps({"description": desc}))
        p.write_text("".join(rows))
        if old:
            stale = time.time() - 600
            os.utime(p, (stale, stale))
    return write


def _calls(got):
    return [e["update"] for e in got if e["kind"] == "update" and e["update"]["sessionUpdate"] in ("tool_call", "tool_call_update")]


def test_a_child_that_appears_sends_its_tool_call(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row("t1")])])
    kinds = [e["kind"] for e in got]
    ev = next(e for e in got if e["kind"] == "update")
    assert ev["update"] == {"sessionUpdate": "tool_call", "toolCallId": "agent-a1:t1", "title": "Review task 4 › Bash ls", "action": "Bash", "operation": "execute", "detail": "ls",
                            "kind": "other", "status": "pending"}
    assert "n" in ev and "at" in ev
    assert kinds.index("said") < kinds.index("update")


def test_a_child_result_completes_its_call(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row("t1"), _child_result("t1")])])
    assert [(u["sessionUpdate"], u["toolCallId"], u["status"]) for u in _calls(got)] == [
        ("tool_call", "agent-a1:t1", "pending"), ("tool_call_update", "agent-a1:t1", "completed")]


def test_a_child_text_and_prompt_send_nothing(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    text = json.dumps({"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "hello"}]}}) + "\n"
    prompt = json.dumps({"type": "user", "isSidechain": True, "message": {"role": "user", "content": "do it"}}) + "\n"
    got = go(card, path, rounds=1, steps=[_write_child(path, [prompt, text, _child_row("t1")])])
    assert [e["text"] for e in got if e["kind"] == "said"] == ["hi"]
    assert not any(e["kind"] in ("said", "text") or e.get("update", {}).get("sessionUpdate") == "agent_message_chunk" for e in got[2:])
    assert len(_calls(got)) == 1
    assert not any("q" in e for e in got if e["kind"] == "update")


def test_a_working_child_at_the_start_keeps_its_last_twenty_calls(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    rows = [r for i in range(1, 26) for r in (_child_row(f"t{i}"), _child_result(f"t{i}"))]
    _write_child(path, rows)()
    got = go(card, path)
    calls = [u for u in _calls(got) if u["sessionUpdate"] == "tool_call"]
    assert [u["toolCallId"] for u in calls] == [f"agent-a1:t{i}" for i in range(6, 26)]
    assert len([u for u in _calls(got) if u["sessionUpdate"] == "tool_call_update"]) == 20
    assert not any(e["kind"] == "notice" for e in got)


def test_a_child_of_the_past_sends_only_what_it_writes_later(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    _write_child(path, [_child_row("t1"), _child_result("t1")], old=True)()

    def more():
        with _child_file(path).open("a") as f:
            f.write(_child_row("t2"))

    got = go(card, path, rounds=1, steps=[more])
    assert [u["toolCallId"] for u in _calls(got)] == ["agent-a1:t2"]


def test_a_child_name_is_redacted_then_cut(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row("t1")], desc="x" * 80)])
    assert _calls(got)[0]["title"].startswith("x" * 40 + " › Bash")
    assert not _calls(got)[0]["title"].startswith("x" * 41)
    secret = "https://u:SuperSecretPassw0rd123@host"
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row("t1")], desc=secret, name="agent-a2")])
    assert "SuperSecretPassw0rd123" not in str(got)


def test_an_agent_with_no_proof_of_children_says_so_once(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", frozenset())
    card, path = run
    path.write_text(user("hi"))
    got = go(card, path, rounds=2, steps=[_write_child(path, [_child_row("t1")])])
    assert not _calls(got)
    notices = [e for e in got if e["kind"] == "notice"]
    assert [e["text"] for e in notices] == ["This agent's child agents work out of view."]
    kinds = [e["kind"] for e in got]
    assert kinds.index("notice") == kinds.index("said") + 1 and kinds.index("notice") < kinds.index("state")


def test_a_result_with_no_call_sent_is_not_sent(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    _write_child(path, [_child_row("t1")], old=True)()

    def result():
        with _child_file(path).open("a") as f:
            f.write(_child_result("t1"))

    got = go(card, path, rounds=1, steps=[result])
    assert _calls(got) == []


def test_a_child_call_with_no_id_sends_nothing(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row(None)])])
    assert _calls(got) == []


def _parent_row(tid, cmd="ls"):
    block = {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [block]}}) + "\n"


def test_a_child_file_that_copies_its_parents_lines_shows_only_its_own(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi") + _parent_row("p1"))
    rows = [_child_row("p1"), _child_result("p1"), _child_row("t2")]
    ids = [u["toolCallId"] for u in _calls(go(card, path, rounds=1, steps=[_write_child(path, rows)]))]
    assert ids == ["p1", "agent-a1:t2"]


def test_the_parents_events_come_before_the_childs_in_one_round(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))

    def both():
        with open(path, "a") as f:
            f.write(_parent_row("p1"))
        _write_child(path, [_child_row("t1")])()

    assert [u["toolCallId"] for u in _calls(go(card, path, rounds=1, steps=[both]))] == ["p1", "agent-a1:t1"]


def test_a_deeply_nested_line_in_a_child_file_is_skipped(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    got = go(card, path, rounds=1, steps=[_write_child(path, ["[" * 200000 + "\n", _child_row("t1")])])
    assert [u["toolCallId"] for u in _calls(got)] == ["agent-a1:t1"]


def test_a_secret_across_the_cut_of_a_child_name_is_redacted(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    desc = "review the retry change at https://u:SuperSecretPassw0rd123@host"  # the cut at 40 is inside the secret
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row("t1")], desc=desc)])
    assert "SuperSecret" not in str(got)


def test_a_secret_in_a_child_file_name_is_not_in_its_id(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))
    name = "agent-ghp_" + "a1B2" * 9  # a GitHub token shape as the file name
    got = go(card, path, rounds=1, steps=[_write_child(path, [_child_row("t1")], name=name)])
    assert _calls(got) and "a1B2a1B2a1B2" not in str(got)


def test_a_child_id_with_a_colon_or_a_long_one_cannot_pass_for_another(run, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    card, path = run
    path.write_text(user("hi"))

    def both():
        _write_child(path, [_child_row("c")], name="agent-a:b")()
        _write_child(path, [_child_row("b:c")], name="agent-a")()
        _write_child(path, [_child_row("t")], name="agent-" + "x" * 90)()
        _write_child(path, [_child_row("t")], name="agent-" + "x" * 90 + "y")()

    ids = [u["toolCallId"] for u in _calls(go(card, path, rounds=1, steps=[both]))]
    assert len(ids) == 4 and len(set(ids)) == 4
    assert "agent-a:b:c" in ids  # the plain child keeps its plain id
    assert all(len(i) < 100 for i in ids)


@pytest.mark.parametrize(("kind", "row"), [
    ("claude", {"type": "assistant", "message": {"model": "claude-sonnet-5-6"}}),
    ("pi", {"type": "message", "message": {"role": "assistant", "model": "pi-model"}}),
    ("omp", {"type": "model_change", "modelId": "omp-model"}),
    ("codex", {"type": "turn_context", "payload": {"model": "codex-model"}}),
])
def test_tail_reports_parent_model(kind, row, tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text(json.dumps(row) + "\n" + "".join(user(str(i)) for i in range(250)))
    tail = chat._Tail(kind)
    def models():
        return [e["update"]["model"] for e in tail.read(path) if e.get("update", {}).get("sessionUpdate") == "session_info_update"]
    assert models() == [row.get("message", row.get("payload", row)).get("model", row.get("modelId"))]
    assert models() == []
    assert not [e for e in chat._Tail(kind, child=True).read(path) if e.get("update", {}).get("sessionUpdate") == "session_info_update"]


def test_tail_model_switches_and_ignores_bad_rows(tmp_path, monkeypatch):
    path = tmp_path / "session.jsonl"
    def row(model, **extra):
        return json.dumps({"type": "assistant", "message": {"model": model}, **extra}) + "\n"
    path.write_text(row("old") + user("x" * 300))
    monkeypatch.setattr(chat, "TAIL", 200)
    tail = chat._Tail("claude")
    assert not any(e.get("update", {}).get("model") for e in tail.read(path))
    with path.open("a") as f:
        f.write(row("new") + row("<synthetic>") + row("child", isSidechain=True) + row("meta", isMeta=True)
                + row("compact", isCompactSummary=True) + row(None) + row("x" * 257) + '{}\n[]\n')
    assert [e["update"]["model"] for e in tail.read(path) if e.get("update", {}).get("model")] == ["new"]
    with path.open("a") as f:
        f.write(row("new") + row("next"))
    assert [e["update"]["model"] for e in tail.read(path) if e.get("update", {}).get("model")] == ["next"]
