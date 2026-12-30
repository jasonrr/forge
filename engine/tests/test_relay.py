import argparse
import base64
import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

from muster import core, pictures, relay, track

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"fake picture one").decode()  # the fake's own
FAKE = str(Path(__file__).with_name("fake_acp.py"))
ARGV = [sys.executable, FAKE]
CONTRACT = Path(__file__).parent / "contract" / "relay" / "events.jsonl"
_n = iter(range(1, 10_000))


@pytest.fixture(autouse=True)
def needs_socket():
    try:
        probe = socket.socket(socket.AF_UNIX)
        probe.bind(str(relay.sockets() / "probe.sock"))
        probe.close()
        (relay.sockets() / "probe.sock").unlink()
    except PermissionError:
        pytest.skip("this sandbox refuses a Unix socket bind")


class Running:
    def __init__(self, id, **kw):
        self.id, self.result = id, []
        args = {"kind": kw.pop("kind", "fake"), "cwd": kw.pop("cwd"), "argv": kw.pop("argv", ARGV)}
        self.thread = threading.Thread(target=lambda: self.result.append(relay.serve_one(id, **args, **kw)), daemon=True)
        self.thread.start()

    @property
    def path(self):
        return str(relay.sockets() / (self.id + ".sock"))

    def ask(self, **request):
        return relay.ask(self.path, request)

    def end(self):
        if self.thread.is_alive():
            try:
                self.ask(op="end")
            except core.CommandError:
                pass
            self.thread.join(10)


@pytest.fixture
def start(tmp_path):
    made = []

    def make(**kw):
        run = Running(f"t{next(_n)}", cwd=str(kw.pop("cwd", tmp_path)), **kw)
        made.append(run)
        return run

    yield make
    for run in made:
        run.end()


def wait_state(id, state, within=5):
    end = time.time() + within
    while time.time() < end:
        entry = relay.registry(id)
        if entry and entry["state"] == state:
            return entry
        time.sleep(0.02)
    raise AssertionError(f"{id} never reached {state}: {relay.registry(id)}")


def events(run, until):
    seen = []
    gen = relay.watch(run.path)
    try:
        for event in gen:
            seen.append(event)
            if until(event):
                return seen
    finally:
        gen.close()
    raise AssertionError(f"the events ended first: {seen}")


def idle(start, **kw):
    run = start(**kw)
    wait_state(run.id, "idle")
    return run


def turn_done(event):
    return event["kind"] == "turn"


def texts(seen):
    return "".join(e["update"]["content"]["text"] for e in seen
                   if e["kind"] == "update" and e["update"]["sessionUpdate"] == "agent_message_chunk")


def test_send_when_idle_runs_a_turn(start):
    run = idle(start)
    assert run.ask(op="send", text="hi") == {"ok": True, "state": "working"}
    seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle" and e["n"] > 4)
    kinds = [(e["kind"], e.get("state") or e.get("stop")) for e in seen if e["kind"] != "update"]
    assert kinds[-6:] == [("state", "idle"), ("said", None), ("state", "working"), ("turn", "end_turn"), ("state", "idle")][-6:] or \
        kinds[1:] == [("state", "idle"), ("said", None), ("state", "working"), ("turn", "end_turn"), ("state", "idle")]
    assert [e["queued"] for e in seen if e["kind"] == "said"] == [False]
    assert len([e for e in seen if e["kind"] == "update"]) == 2
    assert texts(seen) == "got: hi"


IMAGES = ARGV + ["--takes-images"]


def png(tmp_path, size=100, name="p.png"):
    path = tmp_path / name
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * size)
    return path


def b64len(size):
    return (size + 8 + 2) // 3 * 4


def test_a_picture_goes_as_an_image_block_when_the_agent_takes_pictures(start, tmp_path):
    p = png(tmp_path)
    run = idle(start, argv=IMAGES)
    assert run.ask(op="send", text="look", images=[str(p)]) == {"ok": True, "state": "working"}
    seen = events(run, turn_done)
    assert texts(seen) == f"got: look [image image/png {b64len(100)}]"
    said = [e for e in seen if e["kind"] == "said"]
    assert said[0]["text"] == "look" and said[0]["images"] == [str(p)]
    assert base64.b64encode(p.read_bytes()).decode()[:24] not in json.dumps(seen)


def test_a_picture_is_named_when_the_agent_takes_none(start, tmp_path):
    p = png(tmp_path)
    run = idle(start)
    assert run.ask(op="send", text="look", images=[str(p)])["ok"]
    seen = events(run, turn_done)
    assert texts(seen) == f"got: look\n\nPicture: {p}"
    assert "[image" not in texts(seen)
    said = [e for e in seen if e["kind"] == "said"]
    assert said[0]["text"] == "look" and said[0]["images"] == [str(p)]


def test_a_message_without_pictures_has_no_images_key(start):
    run = idle(start)
    run.ask(op="send", text="hi")
    assert "images" not in [e for e in events(run, turn_done) if e["kind"] == "said"][0]


def test_a_queued_picture_goes_out_with_its_turn(start, tmp_path):
    p = png(tmp_path)
    run = idle(start, argv=IMAGES)
    run.ask(op="send", text="SLOW")
    assert run.ask(op="send", text="look", images=[str(p)]) == {"ok": True, "state": "queued"}
    run.ask(op="cancel")
    seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle" and e["n"] > 8)
    assert f"got: look [image image/png {b64len(100)}]" in texts(seen)


def test_a_queued_picture_can_be_taken_back(start, tmp_path):
    p = png(tmp_path)
    run = idle(start, argv=IMAGES)
    run.ask(op="send", text="SLOW")
    run.ask(op="send", text="look", images=[str(p)])
    q = [e for e in events(run, lambda e: e["kind"] == "said" and e["queued"]) if e["kind"] == "said"][-1]["q"]
    assert run.ask(op="unqueue", q=q) == {"ok": True}
    assert run.ask(op="unqueue", q=q)["ok"] is False


def test_bad_pictures_are_refused_and_nothing_is_said(start, tmp_path):
    p = png(tmp_path)
    bad = tmp_path / "x.png"
    bad.write_text("hello")
    run = idle(start, argv=IMAGES)
    answer = run.ask(op="send", text="look", images=[str(bad)])
    assert answer == {"ok": False, "why": f"not a PNG, JPEG, GIF or WebP picture: {bad}"}
    assert run.ask(op="send", text="look", images=[str(p)] * 5) == {"ok": False, "why": "at most 4 pictures in one message"}
    assert run.ask(op="send", text="look", images="x")["ok"] is False
    assert run.ask(op="send", text="look", images=[1])["ok"] is False
    assert run.ask(op="send", text="hi")["ok"]
    assert [e["text"] for e in events(run, turn_done) if e["kind"] == "said"] == ["hi"]


def test_a_picture_alone_is_a_message(start, tmp_path, capsys, monkeypatch):
    p = png(tmp_path)
    run = idle(start, argv=IMAGES)
    assert run.ask(op="send", text="", images=[str(p)])["ok"]
    assert texts(events(run, turn_done)) == f"got: Picture. [image image/png {b64len(100)}]"
    assert run.ask(op="send", text="")["ok"] is False
    wait_state(run.id, "idle")
    monkeypatch.setattr(relay, "call", lambda request, timeout=10: run.ask(**request))

    def command(*images):
        return relay.verb(argparse.Namespace(relay_command="send", id=run.id, text="", image=list(images), track=None))

    assert command(str(p)) == 0
    assert command() == 1
    assert "a message needs some text" in capsys.readouterr().out


def test_a_picture_gone_before_its_turn_is_named_as_gone(start, tmp_path):
    p, q = png(tmp_path), png(tmp_path, name="q.png")
    for argv in (IMAGES, ARGV):
        run = idle(start, argv=argv)
        run.ask(op="send", text="SLOW")
        run.ask(op="send", text="look", images=[str(p), str(q)])
        p.unlink(missing_ok=True)
        run.ask(op="cancel")
        seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle" and e["n"] > 8)
        echo = texts(seen)
        assert f"Picture: {p} (the file is gone)" in echo
        assert echo.index(f"{p} (the file is gone)") < echo.index(str(q)) if argv is ARGV else "[image" in echo
        p.write_bytes(b"\x89PNG\r\n\x1a\nxx")


def test_a_big_picture_does_not_travel_in_the_request(start, tmp_path):
    p = png(tmp_path, size=2 * 1024 * 1024)
    run = idle(start, argv=IMAGES)
    assert run.ask(op="send", text="big", images=[str(p)])["ok"]
    assert f"[image image/png {b64len(2 * 1024 * 1024)}]" in texts(events(run, turn_done))


def test_an_adapter_that_stops_reading_does_not_stop_the_clients(start):
    run = idle(start)
    run.ask(op="send", text="DEAF")
    events(run, turn_done)  # the turn's end and its idle state come under one lock
    assert run.ask(op="send", text="x" * 1_000_000)["ok"]  # far more than a pipe holds
    assert relay.ask(run.path, {"op": "status"}, timeout=2)["state"] == "working"


def test_a_late_watch_replays_the_history(start):
    run = idle(start)
    run.ask(op="send", text="hi")
    first = events(run, lambda e: e["kind"] == "state" and e["n"] > 4 and e["state"] == "idle")
    second = events(run, lambda e: e["n"] == first[-1]["n"])
    assert second == first and second[0]["n"] == 1


def test_a_message_during_a_turn_waits_and_goes_out_after_cancel(start):
    run = idle(start)
    run.ask(op="send", text="SLOW")
    assert run.ask(op="send", text="second") == {"ok": True, "state": "queued"}
    assert run.ask(op="cancel")["ok"]
    seen = events(run, lambda e: e["kind"] == "turn" and e["stop"] == "end_turn")
    assert [e["queued"] for e in seen if e["kind"] == "said"] == [False, True]
    kinds = [e["kind"] for e in seen]
    cancelled = next(i for i, e in enumerate(seen) if e["kind"] == "turn")
    assert seen[cancelled]["stop"] == "cancelled" and "sent" in kinds[cancelled:]
    assert "got: second" in texts(seen)


def test_unqueue(start):
    run = idle(start)
    run.ask(op="send", text="SLOW")
    run.ask(op="send", text="never")
    q = next(e["q"] for e in events(run, lambda e: e["kind"] == "said" and e["queued"]) if e["kind"] == "said" and e["queued"])
    assert run.ask(op="unqueue", q=q)["ok"]
    assert run.ask(op="unqueue", q=q)["ok"] is False
    assert run.ask(op="unqueue", q=99)["ok"] is False
    run.ask(op="cancel")
    seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle" and e["n"] > 8)
    assert "unqueued" in [e["kind"] for e in seen] and "never" not in texts(seen)


def test_force_sends_the_selected_message_before_the_fifo_remainder(start, tmp_path):
    picture = png(tmp_path)
    run = idle(start, argv=IMAGES)
    run.ask(op="send", text="SLOW")
    run.ask(op="send", text="first")
    run.ask(op="send", text="chosen", images=[str(picture)])
    run.ask(op="send", text="last")
    seen = events(run, lambda e: e["kind"] == "said" and e.get("text") == "last")
    queued = [e["q"] for e in seen if e["kind"] == "said" and e["queued"]]
    assert run.ask(op="force", q=queued[1])["ok"]
    seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle" and e["n"] > 10)
    assert [e["q"] for e in seen if e["kind"] == "sent"] == [queued[1], queued[0], queued[2]]
    assert [e["stop"] for e in seen if e["kind"] == "turn"].count("cancelled") == 1
    assert texts(seen).count("Address this first, then continue the interrupted work unless this message changes the plan.\n\nchosen") == 1
    assert f"[image image/png {b64len(100)}]" in texts(seen)


def test_force_refusals_and_competing_stops_leave_queue_intact(tmp_path, monkeypatch):
    run = relay.Relay("x", "fake", str(tmp_path), [], None, (), bound_track=str(tmp_path))
    run.state, run.session, run.turn = "working", "s", True
    run.queue = [("one", "first", []), ("two", "second", [])]
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    original = run.queue[:]
    for request in ({"op": "force"}, {"op": "force", "q": "old"},
                    {"op": "force", "q": "one", "expected_track": "/wrong"}):
        assert not run.handle(request)["ok"]
        assert run.queue == original and run.out.empty()
    for entry in ({"rpc": 1}, {"rpc": 1, "form": {"late": False}}):
        run.open["request"] = entry
        assert not run.handle({"op": "force", "q": "one"})["ok"]
        assert run.queue == original and run.out.empty()
        run.open.clear()
    monkeypatch.setattr(run, "branch_refusal", lambda: "branch changed")
    assert run.handle({"op": "force", "q": "one"}) == {"ok": False, "why": "branch changed"}
    assert run.queue == original and run.out.empty()
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    assert run.handle({"op": "cancel"})["ok"]
    assert not run.handle({"op": "force", "q": "one"})["ok"]
    assert run.queue == original and run.out.qsize() == 1


def test_force_cancel_failure_and_codex_recovery(tmp_path, monkeypatch):
    run = relay.Relay("x", "codex", str(tmp_path), [], None, ())
    run.state, run.session, run.turn, run.unasked = "working", "s", True, True
    run.queue = [("one", "first", [])]
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    monkeypatch.setattr(run, "kill", lambda: None)
    monkeypatch.setattr(run, "save", lambda: None)
    for _ in range(run.out.maxsize):
        run.out.put_nowait("queued")
    assert not run.handle({"op": "force", "q": "one"})["ok"]
    assert run.queue == [("one", "first", [])]
    run.gone_why = None
    while not run.out.empty():
        run.out.get_nowait()
    assert run.handle({"op": "force", "q": "one"})["ok"]
    assert not run.handle({"op": "force", "q": "one"})["ok"]
    assert run.handle({"op": "cancel"})["ok"] and run.turn and run.out.qsize() == 1
    assert run.handle({"op": "cancel"})["ok"]
    assert any(e["kind"] == "turn" and e["stop"] == "cancelled" for e in run.events)


def test_force_codex_status_completes_the_turn(tmp_path, monkeypatch):
    run = relay.Relay("x", "codex", str(tmp_path), [], None, ())
    run.state, run.session, run.turn, run.unasked = "working", "s", True, True
    run.queue = [("one", "first", [])]
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    monkeypatch.setattr(run, "save", lambda: None)
    assert run.handle({"op": "force", "q": "one"})["ok"]
    run.own_turn({"_meta": {"codex": {"threadStatus": {"type": "idle"}}}})
    assert any(e["kind"] == "turn" and e["stop"] == "cancelled" for e in run.events)
    assert any(e["kind"] == "sent" and e["q"] == "one" for e in run.events)


def test_force_second_stop_answers_new_request_before_codex_recovery(tmp_path, monkeypatch):
    run = relay.Relay("x", "codex", str(tmp_path), [], None, ())
    run.state, run.session, run.turn, run.unasked = "working", "s", True, True
    run.queue = [("one", "first", [])]
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    monkeypatch.setattr(run, "save", lambda: None)
    assert run.handle({"op": "force", "q": "one"})["ok"]
    assert run.handle({"op": "cancel"})["ok"]
    run.open["request"] = {"rpc": 7, "tool": None}
    assert run.handle({"op": "cancel"})["ok"]
    messages = [json.loads(run.out.get_nowait()) for _ in range(run.out.qsize())]
    assert messages[1]["id"] == 7 and messages[1]["result"] == {"outcome": {"outcome": "cancelled"}}
    assert messages[2]["method"] == "session/prompt"


def test_second_ordinary_stop_cancels_a_new_request(tmp_path, monkeypatch):
    run = relay.Relay("x", "fake", str(tmp_path), [], None, ())
    run.state, run.session, run.turn = "working", "s", True
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    monkeypatch.setattr(run, "save", lambda: None)
    assert run.handle({"op": "cancel"})["ok"]
    run.open["request"] = {"rpc": 1, "tool": None}
    assert run.handle({"op": "cancel"})["ok"]
    assert not run.open and run.out.qsize() == 3


def test_stop_after_force_cancels_a_new_request_without_repeating_cancel(tmp_path, monkeypatch):
    run = relay.Relay("x", "fake", str(tmp_path), [], None, ())
    run.state, run.session, run.turn = "working", "s", True
    run.queue = [("one", "first", [])]
    monkeypatch.setattr(run, "branch_refusal", lambda: None)
    monkeypatch.setattr(run, "save", lambda: None)
    assert run.handle({"op": "force", "q": "one"})["ok"]
    run.open["request"] = {"rpc": 1, "tool": None}
    assert run.handle({"op": "cancel"})["ok"]
    assert not run.open and run.out.qsize() == 2
    assert run.handle({"op": "cancel"})["ok"]
    assert run.out.qsize() == 2


@pytest.mark.parametrize("allow,option,how", [(True, "allow_once", "allowed"), (False, "reject_once", "denied")])
def test_a_request_is_answered_with_the_once_option(start, allow, option, how):
    run = idle(start)
    run.ask(op="send", text="ASK")
    seen = events(run, lambda e: e["kind"] == "request")
    request = seen[-1]
    assert request["tool"]["title"] == "touch x" and "-" in request["request"]
    wait_state(run.id, "blocked")
    assert run.ask(op="answer", request=request["request"], allow=allow)["ok"]
    seen = events(run, turn_done)
    ended = [e for e in seen if e["kind"] == "request-ended"]
    assert [e["how"] for e in ended] == [how]
    sent = [e["update"]["rawOutput"] for e in seen if e["kind"] == "update" and e["update"].get("rawOutput")]
    assert sent == [option]


def permit(run, **want):
    """One permission request of the fake; the events of its turn up to the request or the turn's end."""
    since = run.ask(op="status")["seq"]  # under the relay's lock; the registry file can lag
    assert run.ask(op="send", text="PERMIT " + json.dumps(want))["ok"]
    seen = events(run, lambda e: e["n"] > since and e["kind"] in ("request", "turn"))
    return [e for e in seen if e["n"] > since]


def rejected(seen, outcome={"outcome": "selected", "optionId": "reject_once"}):
    return (json.loads(texts(seen)) == outcome and not [e for e in seen if e["kind"] in ("request", "request-ended")]
            and not [e for e in seen if e["kind"] == "state" and e["state"] == "blocked"])


@pytest.mark.parametrize("mode", ["yolo", "auto"])
def test_a_claude_that_never_asks_is_denied_at_once(start, mode):
    run = idle(start, kind="claude", mode=mode)
    assert rejected(permit(run, name="Bash"))
    assert rejected(permit(run, name="Bash", options=[{"optionId": "yes", "name": "Allow", "kind": "allow_once"}]),
                    {"outcome": "cancelled"})


@pytest.mark.parametrize("kind,mode,want", [
    ("claude", "ask", {"name": "Bash"}), ("claude", None, {"name": "Bash"}), ("pi", "yolo", {"name": "Bash"}),
    ("claude", "yolo", {"name": "AskUserQuestion"}), ("claude", "yolo", {"name": "ExitPlanMode"}), ("claude", "yolo", {}),
])
def test_a_request_that_a_person_must_answer_is_shown(start, kind, mode, want):
    run = idle(start, kind=kind, mode=mode)
    assert permit(run, **want)[-1]["kind"] == "request"
    wait_state(run.id, "blocked")


def test_the_sessions_permission_mode_decides_whether_it_is_denied(start):
    run = idle(start, kind="claude", mode="yolo")
    assert run.ask(op="send", text="MODE default")["ok"]
    wait_state(run.id, "idle")
    request = permit(run, name="Bash")[-1]
    assert request["kind"] == "request"
    assert run.ask(op="answer", request=request["request"], allow=False)["ok"]
    wait_state(run.id, "idle")
    assert run.ask(op="send", text="MODE auto")["ok"]
    wait_state(run.id, "idle")
    assert rejected(permit(run, name="Bash"))


def test_a_mode_change_the_relay_read_first_is_kept(start):
    # the reader thread takes an update while the start thread still holds the session answer: the update is the newer fact
    run = idle(start, kind="claude", mode="yolo", argv=ARGV + ["--mode-first"])
    assert permit(run, name="Bash")[-1]["kind"] == "request"


def test_a_withdrawn_request_ends_elsewhere(start):
    run = idle(start)
    run.ask(op="send", text="WITHDRAW")
    seen = events(run, turn_done)
    request = next(e for e in seen if e["kind"] == "request")
    assert [e["how"] for e in seen if e["kind"] == "request-ended"] == ["elsewhere"]
    assert run.ask(op="answer", request=request["request"], allow=True)["ok"] is False


def test_an_answer_for_a_token_not_open_is_refused(start):
    run = idle(start)
    run.ask(op="send", text="ASK")
    token = events(run, lambda e: e["kind"] == "request")[-1]["request"]
    for bad in ("999-1", "nonsense", token.split("-")[0] + "-77"):
        assert run.ask(op="answer", request=bad, allow=True)["ok"] is False
    wait_state(run.id, "blocked")
    run.ask(op="answer", request=token, allow=True)
    events(run, turn_done)
    assert run.ask(op="answer", request=token, allow=True)["ok"] is False


def test_a_send_waits_for_the_session_and_for_a_request(start):
    slow = ["-c", "import time, runpy, sys; time.sleep(1); runpy.run_path(sys.argv[1], run_name='__main__')", FAKE]
    run = start(argv=[sys.executable, *slow])
    wait_state(run.id, "starting")
    assert run.ask(op="send", text="early") == {"ok": True, "state": "queued"}
    seen = events(run, turn_done)
    assert texts(seen) == "got: early"
    assert "sent" in [e["kind"] for e in seen]
    run.ask(op="send", text="ASK")
    events(run, lambda e: e["kind"] == "request")
    assert run.ask(op="send", text="later") == {"ok": True, "state": "queued"}


def test_the_adapter_dies(start):
    run = idle(start)
    run.ask(op="send", text="DIE")
    entry = wait_state(run.id, "gone")
    assert "3" in entry["why"]
    run.thread.join(5)
    assert run.result == [1]


def test_end_stops_the_adapter(start):
    run = idle(start)
    pgid = relay.registry(run.id)["agent_pgid"]
    assert run.ask(op="end")["ok"]
    run.thread.join(5)
    assert run.result == [0]
    with pytest.raises(ProcessLookupError):
        os.killpg(pgid, 0)


def test_the_adapter_environment(start, monkeypatch):
    monkeypatch.setenv("HC_TERMINAL_ID", "t1")
    monkeypatch.setenv("MUSTER_PANE", "p1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    run = idle(start, strip=relay.STRIP["claude"])
    run.ask(op="send", text="ENV")
    first = texts(events(run, turn_done))
    assert f"MUSTER_RELAY={run.id} HC_TERMINAL_ID=None MUSTER_PANE=None ANTHROPIC_API_KEY=None" in first
    other = idle(start)
    other.ask(op="send", text="ENV")
    assert "ANTHROPIC_API_KEY=k" in texts(events(other, turn_done))


def test_the_adapter_of_a_claude_that_never_asks_is_told(start, monkeypatch):
    monkeypatch.setenv("FORGE_NEVER_ASK", "1")  # the relay's own environment does not count
    for mode, want in (("yolo", "1"), ("ask", "None")):
        run = idle(start, kind="claude", mode=mode)
        run.ask(op="send", text="ENV")
        assert f"FORGE_NEVER_ASK={want}" in texts(events(run, turn_done))
        assert relay.registry(run.id)["mode"] == mode


def test_the_adapter_gets_no_session_variable_of_the_shell_that_started_the_server(start, monkeypatch):
    for name in relay.SESSION_VARS:
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    run = idle(start)
    run.ask(op="send", text="SESSIONENV")
    seen = texts(events(run, turn_done))
    assert "CLAUDE_CODE_USE_BEDROCK=1" in seen and "CLAUDECODE=None" in seen and "CLAUDE_CODE_SESSION_ID=None" in seen
    assert "=x" not in seen


def test_load_replays_the_old_session(start):
    run = idle(start, load="s9")
    seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle")
    assert texts(seen) == "earlier"
    assert relay.registry(run.id)["session"] == "s9"


def test_a_picture_the_agent_replays_keeps_no_bytes_in_an_event(start):
    run = idle(start, load="s9", argv=IMAGES)
    seen = events(run, lambda e: e["kind"] == "state" and e["state"] == "idle")
    [image] = [e for e in seen if e["kind"] == "update" and e["update"]["sessionUpdate"] == "user_message_chunk"]
    assert image["update"]["content"] == {"type": "image", "mimeType": "image/png", "dropped": True}
    assert "REPLAYEDBYTES" not in json.dumps(seen)
    assert texts(seen) == "earlier"


def model_asked(run):
    run.ask(op="send", text="MODEL")
    return texts(events(run, turn_done)).removesuffix("MODEL")


def notices(run):
    return [e["text"] for e in events(run, lambda e: e["kind"] == "state" and e["state"] == "idle") if e["kind"] == "notice"]


def test_a_model_is_set_once_the_session_exists(start):
    run = idle(start, model="opus")
    assert json.loads(model_asked(run)) == {"sessionId": "s1", "configId": "model", "value": "opus"}
    assert relay.registry(run.id)["model"] == "opus"
    assert notices(run) == []


def test_a_refused_model_ends_the_relay_before_any_turn(start):
    run = start(model="bad")
    wait_state(run.id, "gone")
    assert relay.registry(run.id)["why"] == "model bad was not set: Invalid value for config option model: bad"
    assert relay.registry(run.id)["turns"] == 0


def test_a_model_a_loaded_session_refuses_is_a_notice_and_the_relay_goes_on(start):
    run = idle(start, load="s9", model="bad")
    assert notices(run) == ["model bad was not set: Invalid value for config option model: bad"]


def test_no_model_sends_no_config_call(start):
    run = idle(start)
    assert model_asked(run) == "none"
    assert relay.registry(run.id)["model"] is None


def test_a_model_call_with_no_answer_ends_the_relay(start, monkeypatch):
    monkeypatch.setattr(relay, "MODEL_WAIT", 0.2)
    run = start(model="deaf")
    wait_state(run.id, "gone")
    assert relay.registry(run.id)["why"] == "model deaf was not set: the agent did not answer"


def test_registry_and_folders(start):
    run = idle(start)
    run.ask(op="send", text="hi")
    events(run, turn_done)
    entry = wait_state(run.id, "idle")
    for key in ("id", "pid", "kind", "cwd", "session", "state", "seq", "turns"):
        assert key in entry
    assert entry["session"] == "s1" and entry["turns"] == 1 and entry["seq"] >= 8
    assert entry["images"] is True
    assert relay.folder().stat().st_mode & 0o777 == 0o700
    assert relay.sockets().stat().st_mode & 0o777 == 0o700
    assert Path(run.path).stat().st_mode & 0o777 == 0o600
    folder = Path(run.path).parent
    folder.chmod(0o755)
    with pytest.raises(core.CommandError):
        relay.sockets()
    folder.chmod(0o700)


def test_a_relay_of_older_code_refuses_pictures_before_any_socket(monkeypatch):
    entry = {"id": "r1", "track_version": 1, "state": "idle"}
    monkeypatch.setattr(relay, "registry", lambda _: entry)

    def ask(*args):
        raise AssertionError("a socket was opened")

    monkeypatch.setattr(relay, "ask", ask)
    answer = relay.call({"op": "send", "id": "r1", "text": "hi", "images": ["/a.png"]})
    assert answer == {"ok": False, "why": "Not sent: this relay runs older code and would drop the pictures. Restart it, then send again"}
    assert relay.old_for_pictures("r1")
    entry["images"] = True
    assert relay.old_for_pictures("r1") is None
    entry.update(images=None, state="gone")
    assert relay.old_for_pictures("r1") is None
    monkeypatch.setattr(relay, "ask", lambda *a: {"ok": True})
    entry.pop("images")
    entry["state"] = "idle"
    assert relay.call({"op": "send", "id": "r1", "text": "hi"}) == {"ok": True}


def test_relay_list_does_not_print_images(monkeypatch, capsys):
    monkeypatch.setattr(relay, "listing", lambda: [{"id": "r1", "track_version": 1, "images": True}])
    assert relay.list_command(None) == 0
    assert json.loads(capsys.readouterr().out) == {"relays": [{"id": "r1"}]}


def test_a_text_loses_its_control_characters(start):
    run = idle(start)
    assert relay.clean("a\x1b[31m\nb\tc\x03\x7f\x85") == "a[31m\nb\tc"
    run.ask(op="send", text="a\x1b[31m\nb\tc\x03")
    assert texts(events(run, turn_done)) == "got: a[31m\nb\tc"
    assert run.ask(op="send", text="\x1b\x03")["ok"] is False


def test_the_contract_events_cover_every_kind():
    found = [json.loads(line) for line in CONTRACT.read_text().splitlines()]
    assert {e["kind"] for e in found} == set(relay.EVENT_KINDS)
    assert all(isinstance(e["n"], int) and isinstance(e["at"], (int, float)) for e in found)
    assert {e["update"]["sessionUpdate"] for e in found if e["kind"] == "update"} >= {
        "tool_call", "tool_call_update", "plan", "agent_thought_chunk", "usage_update"}


def test_one_relay_for_an_id_and_a_stale_socket_is_replaced(start, tmp_path):
    run = idle(start)
    assert relay.serve_one(run.id, "fake", str(tmp_path), ARGV) == 1
    assert relay.registry(run.id)["state"] == "idle"
    run.end()
    stale = "t-stale"
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(str(relay.sockets() / (stale + ".sock")))
    sock.close()
    core.save_json(relay.folder() / (stale + ".json"), {"id": stale, "state": "starting"})
    again = Running(stale, cwd=str(tmp_path))
    try:
        wait_state(stale, "idle")
    finally:
        again.end()


def test_an_agent_that_never_starts(start, monkeypatch):
    monkeypatch.setattr(relay, "START_WAIT", 0.5)
    run = start(argv=[sys.executable, "-c", "import time; time.sleep(60)"])
    time.sleep(0.2)
    entry = wait_state(run.id, "gone")
    assert entry["why"].startswith("the agent did not start within")
    run.thread.join(5)
    assert run.result == [1]
    with pytest.raises(ProcessLookupError):
        os.killpg(entry["agent_pgid"], 0)


def test_a_removed_folder_ends_the_relay(start, tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    run = idle(start, cwd=folder)
    folder.rmdir()
    answer = run.ask(op="send", text="hi")
    assert answer["ok"] is False
    assert wait_state(run.id, "gone")["why"] == "its folder is gone"
    run.thread.join(5)
    assert run.result == [1]


def test_a_request_ends_when_the_adapter_dies(start):
    run = idle(start)
    run.ask(op="send", text="ASK")
    events(run, lambda e: e["kind"] == "request")
    wait_state(run.id, "blocked")
    gen = relay.watch(run.path)
    seen = [next(gen)]
    os.killpg(relay.registry(run.id)["agent_pgid"], signal.SIGKILL)
    for event in gen:
        seen.append(event)
    kinds = [e["kind"] for e in seen]
    assert kinds.index("request-ended") < kinds.index("state", kinds.index("request-ended"))
    assert [e for e in seen if e["kind"] == "request-ended"][0]["how"] == "elsewhere"


def test_an_id_stays_short_enough_for_a_socket_path(tmp_path):
    assert relay.ID.fullmatch("a" * 24) and not relay.ID.fullmatch("a" * 25)
    args = argparse.Namespace(id="a" * 25, kind="claude", cwd=str(tmp_path), load=None, model=None)
    assert relay.run(args) == 1
    assert relay.registry("a" * 25) is None


def test_an_answer_needs_a_real_boolean(start):
    run = idle(start)
    run.ask(op="send", text="ASK")
    token = events(run, lambda e: e["kind"] == "request")[-1]["request"]
    wait_state(run.id, "blocked")
    for bad in ("false", "true", 1, None):
        answer = run.ask(op="answer", request=token, allow=bad)
        assert answer["ok"] is False and "true or false" in answer["why"]
    assert wait_state(run.id, "blocked")
    assert run.ask(op="answer", request=token, allow=False)["ok"]


def test_a_silent_client_is_dropped_but_a_watch_is_not(start, monkeypatch):
    monkeypatch.setattr(relay, "REQUEST_WAIT", 0.3)
    run = idle(start)
    with socket.socket(socket.AF_UNIX) as silent:
        silent.settimeout(3)
        silent.connect(run.path)
        assert b"not a request line" in silent.makefile("rb").read()  # the relay answers and closes
    gen = relay.watch(run.path)
    next(gen)
    time.sleep(0.6)
    run.ask(op="send", text="hi")
    assert any(e["kind"] == "turn" for e in gen)


def test_waiting_messages_are_closed_when_the_relay_ends(start):
    run = idle(start)
    run.ask(op="send", text="SLOW")
    run.ask(op="send", text="waits")
    gen = relay.watch(run.path)
    seen = [next(gen)]
    os.killpg(relay.registry(run.id)["agent_pgid"], signal.SIGKILL)
    seen += list(gen)
    kinds = [e["kind"] for e in seen]
    waiting = [e["q"] for e in seen if e["kind"] == "said" and e["queued"]]
    assert waiting and [e["q"] for e in seen if e["kind"] == "unqueued"] == waiting
    assert kinds.index("unqueued") < max(i for i, e in enumerate(seen) if e.get("state") == "gone")


def test_a_missing_adapter_does_not_overwrite_a_live_relay(tmp_path, monkeypatch):
    live = {"id": "live", "pid": os.getpid(), "started": track.start_time(os.getpid()), "state": "idle"}
    core.save_json(relay.folder() / "live.json", live)
    monkeypatch.setattr(relay.shutil, "which", lambda name: None)
    assert relay.run(argparse.Namespace(id="live", kind="claude", cwd=str(tmp_path), load=None, model=None)) == 1
    assert relay.registry("live") == live


def request_event(run, word):
    run.ask(op="send", text=word)
    event = events(run, lambda e: e["kind"] == "request")[-1]
    wait_state(run.id, "blocked")
    return event


def test_a_request_lists_its_options_without_their_ids(start):
    run = idle(start)
    event = request_event(run, "CHOOSE")
    assert event["options"] == [{"name": "red", "kind": "allow_once"}, {"name": "blue", "kind": "allow_once"},
                                {"name": "green", "kind": "allow_once"}, {"name": "neither", "kind": "reject_once"}]
    assert "optionId" not in json.dumps(event["options"])


def test_a_question_is_answered_by_the_option_picked(start):
    run = idle(start)
    token = request_event(run, "CHOOSE")["request"]
    for bad in (True, 4, -1, "1", None, 1.0):
        answer = run.ask(op="answer", request=token, choice=bad)
        assert answer["ok"] is False and "choice" in answer["why"]
    answer = run.ask(op="answer", request=token, allow=True)
    assert answer["ok"] is False and "several answers: pick one" in answer["why"]
    assert run.ask(op="answer", request=token, choice=1)["ok"]
    seen = events(run, turn_done)
    assert [e["how"] for e in seen if e["kind"] == "request-ended"] == ["allowed"]
    assert [e["update"]["rawOutput"] for e in seen if e["kind"] == "update" and e["update"].get("rawOutput")] == ["blue"]


def test_the_reject_option_of_a_question_is_a_denial(start):
    run = idle(start)
    token = request_event(run, "CHOOSE")["request"]
    assert run.ask(op="answer", request=token, choice=3)["ok"]
    seen = events(run, turn_done)
    assert [e["how"] for e in seen if e["kind"] == "request-ended"] == ["denied"]


@pytest.mark.parametrize("kind,form", [("claude", True), ("codex", True), ("pi", False)])
def test_claude_and_codex_are_told_that_a_form_can_be_shown(start, kind, form):
    # with no elicitation.form, claude-agent-acp takes AskUserQuestion away, and the agent asks in plain text (#898);
    # codex-acp answers Codex's question itself, with nothing (#909)
    run = idle(start, kind=kind)
    run.ask(op="send", text="CLIENT")
    assert ("elicitation" in json.loads(texts(events(run, turn_done)))) is form


def answer_form(run, want, picks):
    """The requests a form became, answered by the option names in picks; the form's own answer."""
    assert run.ask(op="send", text="FORM " + json.dumps(want))["ok"]
    shown = []
    for pick in picks:
        event = [e for e in events(run, lambda e: e["kind"] == "request" and e["request"] not in [s["request"] for s in shown])
                 if e["kind"] == "request"][-1]
        shown.append(event)
        names = [o["name"] for o in event["options"]]
        assert run.ask(op="answer", request=event["request"], choice=names.index(pick))["ok"]
    seen = events(run, turn_done)
    assert len([e for e in seen if e["kind"] == "request"]) == len([e for e in seen if e["kind"] == "request-ended"]) == len(picks)
    return shown, json.loads(texts(seen))


def test_a_question_form_is_a_request_with_its_options(start):
    run = idle(start, kind="claude", mode="yolo")
    shown, answer = answer_form(run, [["Which color?", False, ["Red", "Blue"]]], ["Blue: You prefer Blue."])
    assert shown[0]["tool"] == {"toolCallId": "t1", "title": "Which color?"}
    assert [o["name"] for o in shown[0]["options"]] == ["Red: You prefer Red.", "Blue: You prefer Blue.", "Skip"]
    assert answer == {"action": "accept", "content": {"question_0": "Blue"}}
    wait_state(run.id, "idle")


def test_the_questions_of_a_form_come_one_after_another(start):
    run = idle(start, kind="claude")
    red, blue, green = (f"{c}: You prefer {c}." for c in ("Red", "Blue", "Green"))
    shown, answer = answer_form(run, [["First?", False, ["Red", "Blue"]], ["Many?", True, ["Red", "Blue", "Green"]],
                                      ["Last?", False, ["Red"]]], ["Skip", green, red, "Done", red])
    assert [e["tool"]["title"] for e in shown] == ["First?", *["Many? (pick one or more)"] * 3, "Last?"]
    assert [o["name"] for o in shown[2]["options"]] == [red, blue, "Done"]
    assert answer == {"action": "accept", "content": {"question_1": ["Green", "Red"], "question_2": "Red"}}


def test_a_stop_cancels_an_open_form(start):
    run = idle(start, kind="claude")
    run.ask(op="send", text="FORM " + json.dumps([["Which color?", False, ["Red", "Blue"]]]))
    events(run, lambda e: e["kind"] == "request")
    assert run.ask(op="cancel")["ok"]
    seen = events(run, turn_done)
    assert json.loads(texts(seen)) == {"action": "cancel"}
    assert [e["how"] for e in seen if e["kind"] == "request-ended"] == ["ended"]  # Home draws it as Ended, not Answered


@pytest.mark.parametrize("params", [
    {"mode": "url", "url": "https://example.com"}, {"mode": "form"}, {"mode": "form", "toolCallId": "t1", "requestedSchema": {"properties": []}},
    {"mode": "form", "message": "Token?", "requestedSchema": {"type": "object", "properties": {"token": {"type": "string"}}}},
    {"mode": "form", "toolCallId": "t1", "requestedSchema": {"properties": {"question_0": {"oneOf": [{"const": 5}, "x"]}}}},
    # an MCP server's form with the same field names: it has no toolCallId, and must not pass as Claude's question
    {"mode": "form", "message": "Claude: allow it?", "requestedSchema": {"properties": {"question_0": {"type": "string", "oneOf": [{"const": "Yes"}]}}}},
])
def test_a_form_that_is_no_question_of_the_agent_is_declined(start, params):
    run = idle(start, kind="claude")
    run.ask(op="send", text="FORM " + json.dumps(params))
    seen = events(run, turn_done)
    assert json.loads(texts(seen)) == {"action": "decline"} and not [e for e in seen if e["kind"] == "request"]


OTHER = {"const": "None of the above", "title": "None of the above", "description": "Provide a different answer in the note field."}


def codex_form(questions, late=False):
    """What codex-acp 2.15.0 sends for request_user_input, or with late for request_user_input_async (seen live)."""
    properties = {}
    for i, (text, options) in enumerate(questions):
        key = f"question_{i}" if late else f"color {i}"  # the agent's own ids, or the adapter's
        properties[key] = {"title": text, "_meta": {"codex": {"isOther": True, "isSecret": False}}, "type": "string",
                           **({"oneOf": [*({"const": o, "title": o} for o in options), OTHER]} if options else {})}
        properties[key + "_note"] = {"type": "string", "title": "Additional answer or note",
                                     "_meta": {"codex": {"questionId": key, "role": "user_note", "isSecret": False}}}
    schema = {"type": "object", "properties": properties}
    if late:
        return {"sessionId": "s1", "mode": "form", "message": questions[0][0], "requestedSchema": schema, "_meta": {"codex": {"delivery": "async"}}}
    return {"sessionId": "s1", "toolCallId": "t1", "mode": "form", "message": "Codex needs your input to continue.",
            "requestedSchema": schema, "_meta": {"codex": {"autoResolutionMs": None}}}


def test_the_questions_of_codex_are_requests_with_their_options(start):  # (#909)
    run = idle(start, kind="codex")
    shown, answer = answer_form(run, codex_form([["Which color?", ["Red", "Blue"]], ["Which size?", ["S", "L"]]]), ["Blue", "Skip"])
    assert [e["tool"]["title"] for e in shown] == ["Which color?", "Which size?"]
    assert [o["name"] for o in shown[0]["options"]] == ["Red", "Blue", "None of the above", "Skip"]
    assert answer == {"action": "accept", "content": {"color 0": "Blue"}}
    wait_state(run.id, "idle")


def late_question(run, questions=(("Which color?", ["Red", "Blue"]),)):
    run.ask(op="send", text="LATE " + json.dumps(codex_form(questions, late=True)))
    seen = events(run, turn_done)
    wait_state(run.id, "blocked")
    assert not [e for e in seen if e["kind"] == "request-ended"]
    return next(e for e in seen if e["kind"] == "request")["request"]


def test_a_late_question_of_codex_outlives_its_turn_and_its_answer_starts_one(start):
    run = idle(start, kind="codex")
    token = late_question(run)
    assert run.ask(op="answer", request=token, choice=0)["ok"]
    turns = iter((False, True))
    seen = events(run, lambda e: turn_done(e) and next(turns))
    assert json.loads(texts(seen)) == {"action": "accept", "content": {"question_0": "Red"}}
    wait_state(run.id, "idle")
    assert relay.registry(run.id)["turns"] == 2


def test_a_turn_that_codex_started_is_working_and_can_be_stopped_and_holds_a_message(start):
    run = idle(start, kind="codex")
    assert run.ask(op="answer", request=late_question(run), choice=1)["ok"]
    wait_state(run.id, "working")
    assert run.ask(op="send", text="next")["state"] == "queued"
    assert run.ask(op="cancel")["ok"]
    seen = events(run, lambda e: e["kind"] == "sent")
    assert [e.get("stop") for e in seen if e["kind"] in ("turn", "sent")] == ["end_turn", "cancelled", None]
    wait_state(run.id, "idle")


def test_a_second_stop_ends_a_turn_whose_end_codex_never_tells(start):
    run = idle(start, kind="codex")
    assert run.ask(op="answer", request=late_question(run, [["Which color?", ["Hang"]]]), choice=0)["ok"]
    wait_state(run.id, "working")
    assert run.ask(op="cancel")["ok"] and relay.registry(run.id)["state"] == "working"
    assert run.ask(op="cancel")["ok"]
    wait_state(run.id, "idle")


def test_a_turn_that_codex_started_and_that_failed_says_so(start):
    run = idle(start, kind="codex")
    token = late_question(run, [["Which color?", ["Crash"]]])
    assert run.ask(op="answer", request=token, choice=0)["ok"]
    seen = events(run, lambda e: turn_done(e) and e["stop"] == "error")
    assert "turn failed" in next(e["text"] for e in seen if e["kind"] == "notice")


def test_codex_works_on_beside_a_late_question_and_a_stop_leaves_the_question_open(start):
    run = idle(start, kind="codex")
    run.ask(op="send", text="LATEWORK " + json.dumps(codex_form([["Which color?", ["Red"]]], late=True)))
    events(run, lambda e: e["kind"] == "request")
    assert relay.registry(run.id)["state"] == "working"  # so Home shows Stop
    assert run.ask(op="cancel")["ok"]
    seen = events(run, lambda e: turn_done(e) and e["stop"] == "cancelled")
    assert not [e for e in seen if e["kind"] == "request-ended"]
    wait_state(run.id, "blocked")


def test_a_message_of_the_person_answers_a_late_question(start):
    run = idle(start, kind="codex")
    token = late_question(run)
    assert run.ask(op="send", text="go on")["ok"]
    seen = events(run, lambda e: e["kind"] == "sent")
    assert [(e["request"], e["how"]) for e in seen if e["kind"] == "request-ended"] == [(token, "allowed")]
    wait_state(run.id, "idle")  # #973: the question no longer holds the relay at "blocked"
    assert not run.ask(op="answer", request=token, choice=0)["ok"]


def test_a_message_leaves_open_a_late_form_the_person_began_to_answer(start):
    run = idle(start, kind="codex")
    first = late_question(run, [["Which color?", ["Red"]], ["Which size?", ["Small"]]])
    assert run.ask(op="answer", request=first, choice=0)["ok"]
    assert run.ask(op="send", text="a note")["ok"]
    seen = events(run, lambda e: e["kind"] == "sent")
    second = [e["request"] for e in seen if e["kind"] == "request"][-1]
    assert [e["request"] for e in seen if e["kind"] == "request-ended"] == [first]  # the pick of "Red" is kept
    wait_state(run.id, "blocked")
    assert run.ask(op="answer", request=second, choice=0)["ok"]
    wait_state(run.id, "idle")


def queued_answer(run):
    run.ask(op="send", text="LATEWORK " + json.dumps(codex_form([["Which color?", ["Red"]]], late=True)))
    token = events(run, lambda e: e["kind"] == "request")[-1]["request"]
    assert run.ask(op="send", text="Red")["state"] == "queued"
    seen = events(run, lambda e: e["kind"] == "said" and e["queued"])
    return token, seen[-1]["q"]


def test_removing_a_queued_answer_leaves_the_card_usable(start):
    run = idle(start, kind="codex")
    token, q = queued_answer(run)
    assert run.ask(op="unqueue", q=q)["ok"]
    assert run.ask(op="answer", request=token, choice=0)["ok"]


def test_a_queued_answer_to_a_late_question_can_be_forced(start):
    run = idle(start, kind="codex")
    token, q = queued_answer(run)
    assert run.ask(op="force", q=q)["ok"]
    seen = events(run, lambda e: turn_done(e) and e["stop"] == "end_turn")
    assert [e["kind"] for e in seen if e["kind"] in ("turn", "request-ended", "sent")] == [
        "turn", "request-ended", "sent", "turn"]
    assert next(e["request"] for e in seen if e["kind"] == "request-ended") == token
    assert next(e["q"] for e in seen if e["kind"] == "sent") == q
    assert texts(seen).endswith("Red")


def test_an_older_queued_message_does_not_answer_a_new_question(start):
    run = idle(start, kind="codex")
    run.ask(op="send", text="SLOW")
    run.ask(op="send", text="LATE " + json.dumps(codex_form([["Which color?", ["Red"]]], late=True)))
    run.ask(op="send", text="older")
    assert run.ask(op="cancel")["ok"]
    seen = events(run, lambda e: e["kind"] == "update" and "older" in json.dumps(e))
    token = next(e["request"] for e in seen if e["kind"] == "request")
    assert run.ask(op="answer", request=token, choice=0)["ok"]


def test_skip_of_a_late_question_says_no(start):
    run = idle(start, kind="codex")
    assert run.ask(op="answer", request=late_question(run), choice=3)["ok"]
    assert texts(events(run, lambda e: e["kind"] == "update" and "decline" in json.dumps(e))).endswith('{"action": "decline"}')
    wait_state(run.id, "idle")


def test_a_codex_question_with_no_choices_is_declined_in_sight(start):
    run = idle(start, kind="codex")
    run.ask(op="send", text="FORM " + json.dumps(codex_form([["What name?", None]])))
    seen = events(run, turn_done)
    assert json.loads(texts(seen)) == {"action": "decline"}
    assert "What name?" in next(e["text"] for e in seen if e["kind"] == "notice")


def test_a_late_question_with_no_choices_is_closed_with_no_word_in_the_persons_name(start):
    # codex-acp turns a decline into "The user declined to answer this question."
    run = idle(start, kind="codex")
    run.ask(op="send", text="LATE " + json.dumps(codex_form([["What name?", None]], late=True)))
    seen = events(run, lambda e: e["kind"] == "update")
    assert "error" in json.loads(texts(seen)) and "action" not in texts(seen)
    assert "What name?" in next(e["text"] for e in seen if e["kind"] == "notice")


def test_a_question_with_no_choices_does_not_take_the_others_with_it(start):
    run = idle(start, kind="codex")
    shown, answer = answer_form(run, codex_form([["Which color?", ["Red"]], ["What name?", None]]), ["Red"])
    assert [e["tool"]["title"] for e in shown] == ["Which color?"]
    assert answer == {"action": "accept", "content": {"color 0": "Red"}}


def test_a_secret_question_never_asks_for_the_secret_in_the_chat(start):
    form = codex_form([["Your token?", None]])
    form["requestedSchema"]["properties"]["color 0"]["_meta"]["codex"]["isSecret"] = True
    run = idle(start, kind="codex")
    run.ask(op="send", text="FORM " + json.dumps(form))
    text = next(e["text"] for e in events(run, turn_done) if e["kind"] == "notice")
    assert "Do not send it as a message" in text


def test_a_hook_of_a_new_app_server_owns_the_relay_only_when_the_old_one_is_gone(start, monkeypatch):
    # codex-acp starts its app-server again after a crash, so the same session reports from a new process
    run = idle(start, kind="codex")
    alive = {100: "a", 200: "b"}
    monkeypatch.setattr(relay.track, "start_time", alive.get)
    hook = {"op": "route", "session_id": relay.registry(run.id)["session"]}
    assert run.ask(**hook, pid=100, started="a")["ok"]
    assert not run.ask(**hook, pid=200, started="b")["ok"]
    del alive[100]
    assert not run.ask(op="route", session_id="other", pid=200, started="b")["ok"]
    save = relay.Relay.save
    monkeypatch.setattr(relay.Relay, "save", lambda self: (_ for _ in ()).throw(OSError("full")))
    assert "could not be saved" in run.ask(**hook, pid=200, started="b")["why"]  # and the next one is taken
    monkeypatch.setattr(relay.Relay, "save", save)
    assert run.ask(**hook, pid=200, started="b")["ok"]


def test_a_form_of_an_mcp_server_of_codex_is_declined(start):
    run = idle(start, kind="codex")
    form = {"mode": "form", "toolCallId": "t1", "message": "Allow?", "_meta": {"codex": {"delivery": "async"}},
            "requestedSchema": {"properties": {"question_0": {"type": "string", "title": "Allow?", "oneOf": [{"const": "Yes"}]}}}}
    run.ask(op="send", text="FORM " + json.dumps(form))
    seen = events(run, turn_done)
    assert json.loads(texts(seen)) == {"action": "decline"} and not [e for e in seen if e["kind"] in ("request", "notice")]


@pytest.mark.parametrize("own,want", [(None, {}), ('{"model": "x", "bypass_hook_trust": false}', {"model": "x"}), ("no json", {}), ("[]", {})])
def test_codex_runs_the_forge_hooks_after_an_update_of_the_plugin(start, monkeypatch, own, want):
    # Codex trusts one exact copy of a plugin and updates plugins by itself, so its hooks stopped in silence
    monkeypatch.setenv("CODEX_CONFIG", own) if own else monkeypatch.delenv("CODEX_CONFIG", raising=False)
    run = idle(start, kind="codex")
    run.ask(op="send", text="ENV")
    text = texts(events(run, turn_done))
    assert json.loads(text.partition("CODEX_CONFIG=")[2].removesuffix("ENV")) == {**want, "bypass_hook_trust": True}
    other = idle(start, kind="claude")
    other.ask(op="send", text="ENV")
    assert "bypass_hook_trust\": true" not in texts(events(other, turn_done))


def test_an_always_option_cannot_be_picked(start):
    run = idle(start)
    token = request_event(run, "ASK")["request"]
    assert run.ask(op="answer", request=token, choice=1)["ok"] is False
    assert run.ask(op="answer", request=token, choice=0)["ok"]


def test_a_failed_load_keeps_the_session_to_load_again(start):
    run = start(load="bad")
    entry = wait_state(run.id, "gone")
    assert entry["session"] == "bad" and "no such session" in entry["why"]
    run.thread.join(5)


def test_an_answer_with_no_usable_option_id_is_refused_not_sent_as_cancelled():
    r = relay.Relay("x", "fake", "/", [], None, ())
    r.open["1-1"] = {"rpc": 1, "options": [("allow_once", None), ("reject_once", "n")], "tool": None}
    for request in ({"allow": True}, {"choice": 0}):
        answer = r.op_answer("1-1", request)
        assert answer["ok"] is False and "no id" in answer["why"]
    assert "1-1" in r.open and not r.events


def test_cancel_answers_every_open_request_as_cancelled(start):
    run = idle(start)
    token = request_event(run, "ASK")["request"]
    assert run.ask(op="cancel")["ok"]
    seen = events(run, turn_done)
    assert [(e["request"], e["how"]) for e in seen if e["kind"] == "request-ended"] == [(token, "denied")]
    assert [e["update"]["rawOutput"] for e in seen if e["kind"] == "update" and "rawOutput" in e["update"]] == [None]
    wait_state(run.id, "idle")


def test_the_socket_folder_ignores_tmpdir(monkeypatch, tmp_path):
    monkeypatch.setattr(relay, "SOCKET_BASE", tmp_path)
    monkeypatch.setenv("TMPDIR", str(tmp_path / "other"))
    assert relay.sockets().parent == tmp_path


def test_an_option_with_no_id_is_not_listed():
    r = relay.Relay("x", "fake", "/", [], None, ())
    r.permission(5, {"toolCall": {"title": "t"}, "options": [{}, {"name": "a", "kind": "allow_once", "optionId": ""},
                                                           {"name": "b", "kind": "reject_once", "optionId": "b1"}]})
    event = r.events[0]
    assert event["options"] == [{"name": "b", "kind": "reject_once"}]
    assert list(r.open.values())[0]["options"] == [("reject_once", "b1")]


def test_omp_starts_with_no_approval_prompts():
    # omp asks for each shell command in ACP mode unless it starts with --auto-approve (measured 2026-12-17, omp 19.7.1)
    assert "--auto-approve" in relay.adapter_argv("omp")
    assert "--auto-approve" in relay.adapter_argv("omp", "some/model")


def test_end_during_process_creation_stops_the_child(start, monkeypatch):
    import subprocess

    spawning, resume, ended = threading.Event(), threading.Event(), threading.Event()
    end = relay.Relay.end

    def ending(r):
        end(r)
        ended.set()

    popen = subprocess.Popen

    def delayed(*args, **kwargs):
        if args[0] == ARGV:
            spawning.set()
            assert resume.wait(5)
        return popen(*args, **kwargs)

    monkeypatch.setattr(relay.subprocess, "Popen", delayed)
    monkeypatch.setattr(relay.Relay, "end", ending)
    run = start()
    try:
        assert spawning.wait(5)
        assert run.ask(op="end")["ok"]
        assert ended.wait(5)
    finally:
        resume.set()
    run.thread.join(3)
    try:
        assert not run.thread.is_alive(), "End before Popen returned left the agent alive"
        assert run.result == [0]
    finally:
        run.end()


def test_binding_save_error_changes_nothing_and_queued_message_does_not_follow_a_move(tmp_path, monkeypatch):
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    r = relay.Relay("x", "fake", a, [], None, (), bound_track=a)
    r.session, r.state, r.turn = "held", "working", True
    r.queue.append((1, "old track message", []))

    def cannot_save():
        raise OSError("disk unavailable")

    monkeypatch.setattr(r, "save", cannot_save)
    assert not r.handle({"op": "track", "track": b})["ok"]
    assert r.track == a and r.queue == [(1, "old track message", [])] and not r.events
    monkeypatch.setattr(r, "save", lambda: None)
    assert r.handle({"op": "track", "track": b})["ok"]
    assert r.track == b and not r.queue
    assert r.handle({"op": "track", "track": a})["ok"]
    r.turn_ended({"result": {}})
    assert r.out.empty()
    assert {event["kind"] for event in r.events} >= {"track", "unqueued"}


def test_end_checks_ownership_before_recording_early_cancellation(tmp_path):
    r = relay.Relay("x", "fake", str(tmp_path), [], None, (), bound_track=str(tmp_path))
    assert not r.handle({"op": "end", "expected_track": str(tmp_path / "other")})["ok"]
    assert not r.ending
    assert r.handle({"op": "end", "expected_track": str(tmp_path)})["ok"]
    assert r.ending


def test_a_same_track_restart_does_not_reuse_waiting_message_or_permission_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(relay.time, "time", lambda: 1_000)

    def instance():
        r = relay.Relay("x", "fake", str(tmp_path), [], None, ())
        r.state, r.turn = "working", True
        monkeypatch.setattr(r, "save", lambda: None)
        assert r.handle({"op": "send", "text": "waiting"})["ok"]
        r.permission(5, {"toolCall": {"title": "ask"}, "options": [{"kind": "allow_once", "optionId": "a"}]})
        return r

    old, restarted = instance(), instance()
    [stale], [current] = old.queue, restarted.queue
    assert not restarted.handle({"op": "unqueue", "q": stale[0]})["ok"]
    assert restarted.queue == [current]
    assert set(old.open).isdisjoint(restarted.open)
    assert restarted.handle({"op": "unqueue", "q": current[0]})["ok"]


def test_full_adapter_queue_ends_agent_without_blocking_cancel(tmp_path, monkeypatch):
    run = relay.Relay('full', 'fake', str(tmp_path), [], None, ())
    run.state, run.session, run.turn = 'working', 's', True
    killed = threading.Event()
    monkeypatch.setattr(run, 'kill', killed.set)
    monkeypatch.setattr(run, 'save', lambda: None)
    monkeypatch.setattr(run, 'branch_refusal', lambda: None)
    assert run.out.maxsize > 0
    for _ in range(run.out.maxsize):
        run.send_rpc({'method': 'test'})
    thread = threading.Thread(target=lambda: run.handle({'op': 'cancel'}), daemon=True)
    thread.start()
    thread.join(1)
    assert not thread.is_alive()
    assert killed.wait(1)
    assert 'stopped reading' in run.gone_why


@pytest.mark.parametrize('operation', ['send', 'answer', 'cancel'])
def test_full_adapter_queue_refuses_dropped_actions(tmp_path, monkeypatch, operation):
    run = relay.Relay('full', 'fake', str(tmp_path), [], None, ())
    run.state, run.session, run.turn = ('idle' if operation == 'send' else 'blocked'), 's', operation != 'send'
    run.open['request'] = {'rpc': 1, 'options': [('allow_once', 'yes')], 'tool': None}
    monkeypatch.setattr(run, 'kill', lambda: None)
    monkeypatch.setattr(run, 'save', lambda: None)
    monkeypatch.setattr(run, 'branch_refusal', lambda: None)
    for _ in range(run.out.maxsize):
        run.out.put_nowait('queued')
    request = {'op': operation, 'text': 'hello', 'request': 'request', 'allow': True}
    assert not run.handle(request)['ok']
    assert not any(e['kind'] == 'said' or (e['kind'] == 'request-ended' and e['how'] in ('allowed', 'denied'))
                   for e in run.events)
    assert not run.pending


def test_full_adapter_queue_does_not_claim_queued_message_was_sent(tmp_path, monkeypatch):
    run = relay.Relay('full', 'fake', str(tmp_path), [], None, ())
    run.state, run.session = 'idle', 's'
    run.queue.append(('q', 'hello', []))
    monkeypatch.setattr(run, 'kill', lambda: None)
    monkeypatch.setattr(run, 'branch_refusal', lambda: None)
    for _ in range(run.out.maxsize):
        run.out.put_nowait('queued')
    run.next_queued()
    assert not any(e['kind'] == 'sent' for e in run.events)
    assert run.queue == [('q', 'hello', [])] and not run.pending and not run.turn


def test_cancel_reports_partial_enqueue_failure(tmp_path, monkeypatch):
    run = relay.Relay('full', 'fake', str(tmp_path), [], None, ())
    run.state, run.session, run.turn = 'blocked', 's', True
    run.open = {str(i): {'rpc': i, 'options': [], 'tool': None} for i in range(2)}
    monkeypatch.setattr(run, 'kill', lambda: None)
    monkeypatch.setattr(run, 'branch_refusal', lambda: None)
    for _ in range(run.out.maxsize - 1):
        run.out.put_nowait('queued')
    assert not run.handle({'op': 'cancel'})['ok']
    assert list(run.open) == ['1']
    assert [(e['request'], e['how']) for e in run.events] == [('0', 'denied')]


def test_adapter_strips_orca_hook_identity(tmp_path, monkeypatch):
    from unittest.mock import Mock

    names = ('ORCA_PANE_KEY', 'ORCA_AGENT_HOOK_ROOT', 'ORCA_AGENT_HOOK_PORT')
    for name in names:
        monkeypatch.setenv(name, 'operator')
    popen = Mock(side_effect=OSError('stop after capturing environment'))
    monkeypatch.setattr(relay.subprocess, 'Popen', popen)
    run = relay.Relay('env', 'fake', str(tmp_path), [], None, ())
    monkeypatch.setattr(run, 'save', lambda: None)
    assert not run.start(None)
    assert all(name not in popen.call_args.kwargs['env'] for name in names)


def test_full_adapter_queue_does_not_block_reader_shutdown(tmp_path, monkeypatch):
    from unittest.mock import Mock

    run = relay.Relay('full', 'fake', str(tmp_path), [], None, ())
    run.proc = Mock(stdout=[], **{'wait.return_value': 0})
    monkeypatch.setattr(run, 'save', lambda: None)
    for _ in range(run.out.maxsize):
        run.out.put_nowait('queued')
    thread = threading.Thread(target=run.read_loop, daemon=True)
    thread.start()
    thread.join(1)
    assert not thread.is_alive()
    assert run.done.is_set()


@pytest.mark.parametrize('module', ['test_relay_live.py', 'test_kinds_live.py'])
def test_live_codex_home_is_absolute_at_import(tmp_path, module):
    import subprocess

    env = {**os.environ, 'CODEX_HOME': 'relative/home'}
    path = Path(__file__).with_name(module)
    result = subprocess.run(
        [sys.executable, '-c', 'import runpy,sys; print(runpy.run_path(sys.argv[1])["REAL_CODEX_HOME"])', str(path)],
        cwd=tmp_path, env=env, text=True, capture_output=True, check=True,
    )
    assert result.stdout.strip() == str(tmp_path / 'relative/home')


def test_stalled_watch_is_removed_without_blocking_replay(tmp_path):
    instance = relay.Relay("test", "fake", str(tmp_path), [], None, ())
    server, client = socket.socketpair()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
    thread = threading.Thread(target=instance.watch, args=(server,), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 2
        while not instance.watchers and time.monotonic() < deadline:
            time.sleep(0.01)
        assert instance.watchers
        with instance.lock:
            for _ in range(1000):
                instance.emit("update", text="x" * 4096)
        thread.join(2)
        assert not thread.is_alive()
        assert not instance.watchers
        assert len(instance.events) == 1000
    finally:
        client.close()
        server.close()


def test_watch_replays_more_than_live_queue_capacity(tmp_path):
    instance = relay.Relay("test", "fake", str(tmp_path), [], None, ())
    instance.emit("track", track="old")
    for _ in range(298):
        instance.emit("update")
    instance.emit("track", track="later")
    server, client = socket.socketpair()
    client.settimeout(5)
    thread = threading.Thread(target=instance.watch, args=(server,), daemon=True)
    thread.start()
    try:
        stream = client.makefile("rb")
        seen = [json.loads(stream.readline()) for _ in range(300)]
        assert [event["n"] for event in seen] == list(range(1, 301))
        assert [(seen[i]["track"], seen[i]["replay"]) for i in (0, 299)] == [("old", True), ("later", True)]
        with instance.lock:
            instance.emit("track", track="live")
        live = json.loads(stream.readline())
        assert live["kind"] == "track"
        assert live["track"] == "live"
        assert live["n"] == 301
        assert live.get("replay") is not True
    finally:
        client.close()
        stream.close()
        thread.join(2)
        server.close()
    assert not thread.is_alive()
    assert not instance.watchers


def test_healthy_watch_receives_finish_after_another_overflows(tmp_path, monkeypatch):
    instance = relay.Relay("test", "fake", str(tmp_path), [], None, ())
    monkeypatch.setattr(instance, "save", lambda: None)
    stalled, unread = socket.socketpair()
    stalled.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
    healthy, reader = socket.socketpair()
    reader.settimeout(5)
    threads = [threading.Thread(target=instance.watch, args=(sock,), daemon=True) for sock in (stalled, healthy)]
    for thread in threads:
        thread.start()
    stream = reader.makefile("rb")
    try:
        deadline = time.monotonic() + 2
        while len(instance.watchers) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(instance.watchers) == 2
        for number in range(400):
            with instance.lock:
                instance.emit("update", text="x" * 4096)
            assert json.loads(stream.readline())["n"] == number + 1
        threads[0].join(2)
        assert not threads[0].is_alive()
        instance.finish("ended")
        assert json.loads(stream.readline())["state"] == "gone"
        instance.end()
        assert instance.ending
    finally:
        unread.close()
        reader.close()
        stream.close()
        for thread in threads:
            thread.join(2)
        stalled.close()
        healthy.close()


def test_blocked_watch_write_exits_after_shutdown(tmp_path, monkeypatch):
    monkeypatch.setattr(relay, "REQUEST_WAIT", 0.2)
    instance = relay.Relay("test", "fake", str(tmp_path), [], None, ())
    server, client = socket.socketpair()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
    thread = threading.Thread(target=instance.watch, args=(server,), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 2
        while not instance.watchers and time.monotonic() < deadline:
            time.sleep(0.01)
        with instance.lock:
            instance.emit("update", text="x" * 1000000)
        time.sleep(0.05)
        with instance.lock:
            instance.watchers[0][0].put_nowait(None)
        thread.join(1)
        assert not thread.is_alive()
    finally:
        client.close()
        thread.join(2)
        server.close()


def test_track_mismatch_write_does_not_hold_relay_lock(tmp_path):
    instance = relay.Relay("test", "fake", str(tmp_path), [], None, (), bound_track="current")
    entered, release = threading.Event(), threading.Event()

    class SlowSocket:
        def settimeout(self, timeout):
            pass

        def sendall(self, data):
            entered.set()
            release.wait(2)

    thread = threading.Thread(target=instance.watch, args=(SlowSocket(), "old"), daemon=True)
    thread.start()
    try:
        assert entered.wait(1)
        acquired = instance.lock.acquire(timeout=0.2)
        if acquired:
            instance.lock.release()
        assert acquired
    finally:
        release.set()
        thread.join(2)


def test_the_watch_command_drops_what_home_does_not_draw_of_a_tool_call_and_redacts_the_rest(monkeypatch, capsys):
    # a tool's output and input were 17 MB of a 20 MB chat: redacting them took 20 s each time a page connected
    tool = {"sessionUpdate": "tool_call_update", "toolCallId": "t1", "title": "curl -H ghp_abc123", "kind": "execute", "status": "completed",
            "content": [{"text": "x" * 1000}], "rawInput": {"command": "x"}, "rawOutput": "x" * 1000, "_meta": {"big": "x" * 1000}}
    said = {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "token ghp_abc123 here"}}
    ask = {"n": 4, "kind": "request", "request": "1-1", "tool": {"toolCallId": "t2", "title": "Write a.txt", "kind": "edit", "content": [{"text": "x" * 1000}]}, "options": []}
    seen = [{"n": 1, "kind": "update", "update": tool}, {"n": 2, "kind": "update", "update": said}, {"n": 3, "kind": "said", "q": "1", "text": "hi"}, ask]
    monkeypatch.setattr(relay, "call", lambda request, timeout=10: {"ok": True})
    monkeypatch.setattr(relay, "watch", lambda path, request=None: iter(seen))
    assert relay.watch_command(argparse.Namespace(id="test", track=None)) == 0
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert out[0]["update"] == {"sessionUpdate": "tool_call_update", "toolCallId": "t1", "title": "curl -H [redacted]", "detail": "x", "kind": "execute", "status": "completed"}
    assert out[1]["update"]["content"]["text"] == "token [redacted] here"
    assert out[2] == seen[2]
    assert out[3] == {**ask, "tool": {"toolCallId": "t2", "title": "Write a.txt", "kind": "edit"}}
    assert "content" in tool  # the relay's own event is not changed


def sent(run, text):
    """The events of this send, from its `said` to its turn (a watch replays the earlier ones)."""
    run.sends = getattr(run, "sends", 0) + 1
    run.ask(op="send", text=text)
    seen, turns = [], 0

    def done(event):
        nonlocal turns
        turns += event["kind"] == "turn"
        return turns == run.sends

    seen = events(run, done)
    return seen[[i for i, e in enumerate(seen) if e["kind"] == "said"][-1]:]


def test_an_agent_picture_reaches_watchers_as_a_file(start):
    run = idle(start)
    seen = sent(run, "PICTURE")
    block = [e for e in seen if e["kind"] == "update"][0]["update"]["content"]
    assert block["mimeType"] == "image/png" and "data" not in block
    assert open(block["path"], "rb").read() == base64.b64decode(PNG)
    assert PNG[:24] not in json.dumps(seen)
    entry = relay.registry(run.id)
    assert entry["pictures"] == os.path.dirname(block["path"])
    assert [e["pictures"] for e in relay.listing() if e["id"] == run.id] == [entry["pictures"]]
    sent(run, "PICTURE")
    assert len(os.listdir(entry["pictures"])) == 1


def test_slim_says_when_a_tool_calls_picture_was_not_kept():
    def call(content):
        return {"kind": "update", "update": {"sessionUpdate": "tool_call_update", "toolCallId": "t", "status": "completed", "content": content}}

    lost = relay.slim(call([{"type": "content", "content": {"type": "image", "dropped": True}}]))
    assert lost["dropped"] is True and "content" not in lost["update"]
    for content in (None, "x", {}, [], [None, 3, {"type": "content", "content": "x"}, {"type": "content", "content": {"type": "image", "path": "/p/a.png"}}]):
        assert "dropped" not in relay.slim(call(content))
    chunk = {"kind": "update", "update": {"sessionUpdate": "agent_message_chunk", "content": {"type": "image", "dropped": True}}}
    assert "dropped" not in relay.slim(chunk)


def test_a_tool_calls_pictures_ride_beside_its_update(start):
    run = idle(start)
    seen = sent(run, "TOOLPICTURE")
    event = [e for e in seen if e.get("pictures")][0]
    assert len(event["pictures"]) == 1 and open(event["pictures"][0], "rb").read() == base64.b64decode(PNG)
    assert relay.slim(relay.redacted(event))["pictures"] == event["pictures"]
    assert PNG[:24] not in json.dumps(seen)


def test_a_block_that_is_not_a_picture_is_dropped(start):
    run = idle(start)
    seen = sent(run, "BADPICTURE")
    assert [e for e in seen if e["kind"] == "update"][0]["update"]["content"] == {"type": "image", "dropped": True}
    assert "pictures" not in relay.registry(run.id)


def test_a_full_folder_drops_a_new_picture_and_keeps_the_old(start, monkeypatch):
    monkeypatch.setattr(pictures, "KEPT_MAX", 1)
    run = idle(start)
    first = [e for e in sent(run, "PICTURE") if e["kind"] == "update"][0]["update"]["content"]
    second = [e for e in sent(run, "PICTURE2") if e["kind"] == "update"][-1]["update"]["content"]
    assert second == {"type": "image", "dropped": True}
    again = [e for e in sent(run, "PICTURE") if e["kind"] == "update"][-1]["update"]["content"]
    assert again["path"] == first["path"]


def test_forgetting_a_relay_removes_its_pictures(start):
    run = idle(start)
    sent(run, "PICTURE")
    folder = relay.registry(run.id)["pictures"]
    run.end()
    relay.forget(run.id)
    assert not os.path.exists(folder) and relay.registry(run.id) is None


def test_a_record_that_cannot_be_written_does_not_end_the_chat(start, monkeypatch):
    run = idle(start)
    real, failed = relay.Relay.save, []

    def full(self):
        if self.pictures and not failed:
            failed.append(1)
            raise OSError(28, "No space left on device")
        real(self)

    monkeypatch.setattr(relay.Relay, "save", full)
    first = [e for e in sent(run, "PICTURE") if e["kind"] == "update"][0]["update"]["content"]
    assert failed and os.path.exists(first["path"])
    sent(run, "PICTURE")
    assert relay.registry(run.id)["pictures"] == os.path.dirname(first["path"])


def test_forgetting_a_relay_also_removes_pictures_that_lost_their_record(start):
    run = idle(start)
    sent(run, "PICTURE")
    left = relay.folder() / "pictures-old"
    left.mkdir()
    relay.forget("other")
    assert not left.exists() and os.path.exists(relay.registry(run.id)["pictures"])


def test_slim_tool_detail():
    base = {"sessionUpdate": "tool_call_update", "toolCallId": "t"}

    def slim(raw, **fields):
        return relay.slim({"kind": "update", "update": {**base, "rawInput": raw, **fields}})["update"]

    assert slim({"path": "a.js"}, title="read") == {**base, "title": "read", "action": "read", "operation": "read", "detail": "a.js"}
    assert slim({"cmd": "ls"}, name="exec_command") == {**base, "action": "exec_command", "operation": "execute", "detail": "ls"}
    assert slim({"description": "Check schema", "code": "private"}) == {**base, "detail": "Check schema"}
    assert slim({"job_id": "abc-1"}, title="Poll")["job"] == "abc-1"
    assert slim({"description": [], "query": "x" * 4097}, locations=[{"path": "a"}]) == {**base, "detail": "a"}
    assert slim([], locations=[None], action="read", operation="read", detail="private", job="1") == base
    assert slim({"job_id": "1"}, title="Poll jobs") == {**base, "title": "Poll jobs"}
    assert slim({"summary": "Count rows", "language": "python", "code": "private"}, title="ctx_execute")["detail"] == "Count rows"
    assert slim({"language": "python", "code": "private"}, title="ctx_execute")["detail"] == "python"
    assert slim({"language": "shell", "summary": "Check files"}, title="ctx_execute")["operation"] == "execute"
    for command in ("gh pr list", "rg", "wc -l"):
        assert slim({"language": "shell", "code": command + " private"}, title="ctx_execute")["detail"] == command
    assert slim({"language": "shell", "code": "echo private | rg"}, title="ctx_execute")["detail"] == "shell"
    for action in ("subagent_wait", "subagent_steer"):
        assert slim({"id": "abcdefgh123456789"}, name=action)["detail"] == "helper abcdefgh"
        assert "detail" not in slim({"id": "ghp_secret"}, name=action)
    request = {"kind": "request", "tool": {"title": "read", "detail": "private", "rawInput": {"path": "a"}}}
    assert relay.slim(request)["tool"] == {"title": "read"}


def test_watch_matches_late_tool_input_by_id(monkeypatch, capsys):
    seen = [{"kind": "update", "update": {"sessionUpdate": "tool_call", "toolCallId": key, "title": title}}
            for key, title in (("a", "ctx_execute"), ("b", "subagent_wait"), ("c", "Poll"))]
    seen += [{"kind": "update", "update": {"sessionUpdate": "tool_call_update", "toolCallId": key, "rawInput": raw}}
             for key, raw in (("c", {"job_id": 7}), ("a", {"language": "python"}), ("b", {"id": "abcdefgh1234"}))]
    monkeypatch.setattr(relay, "call", lambda request: {"ok": True})
    monkeypatch.setattr(relay, "watch", lambda path, request: iter(seen))
    assert relay.watch_command(argparse.Namespace(id="test", track=None)) == 0
    out = [json.loads(line)["update"] for line in capsys.readouterr().out.splitlines()]
    assert out[3]["job"] == "7"
    assert out[4]["detail"] == "python"
    assert out[5]["detail"] == "helper abcdefgh"
    assert [item["operation"] for item in out[3:]] == ["poll", "code", "wait"]


def test_status_does_not_reset_shell_operation():
    actions = {}
    update = {"sessionUpdate": "tool_call_update", "toolCallId": "a"}
    relay.slim({"update": {**update, "sessionUpdate": "tool_call", "title": "ctx_execute"}}, actions)
    shell = relay.slim({"update": {**update, "rawInput": {"language": "shell"}}}, actions)
    assert shell["update"]["operation"] == "execute"
    for extra in ({}, {"name": "ctx_execute"}):
        done = relay.slim({"update": {**update, "status": "completed", **extra}}, actions)
        assert "operation" not in done["update"]


def test_assistant_refuses_unreadable_picture_instead_of_sending_a_path(tmp_path, monkeypatch):
    run = relay.Relay("x", "fake", str(tmp_path), [], None, (), assistant_scope="general")
    monkeypatch.setattr(run, "assistant_changed", lambda: None)
    result = run.op_send("what is this?", [str(png(tmp_path))])
    assert not result["ok"] and "image" in result["why"]
    assert not run.queue
