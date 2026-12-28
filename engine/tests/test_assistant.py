import contextlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from muster import assistant, config, core, relay, runs, serve, track
from tests.test_relay import events
from tests.test_relay import needs_socket as needs_socket


@pytest.fixture
def configured(monkeypatch):
    overlay = config.home() / "assistant"
    agent = overlay / "agent"
    agent.mkdir(mode=0o700, parents=True)
    binary = overlay / "bin/pi"
    binary.parent.mkdir()
    binary.write_text(f"#!{sys.executable}\n" + r'''
import json
import os
import sys
import time
from pathlib import Path

with Path("starts").open("a") as f:
    f.write(json.dumps([os.getcwd(), dict(os.environ), sys.argv[1:]]) + "\n")

def send(line):
    print(json.dumps(line), flush=True)

for line in sys.stdin:
    req = json.loads(line)
    params = req["params"]
    match req["method"]:
        case "initialize":
            result = {"agentInfo": {"version": "1.7.2"}}
        case "session/new":
            result = {"sessionId": "fixture-id"}
        case "session/load":
            if not Path("native-history").exists():
                send({"id": req["id"], "error": {"message": "missing native history"}})
                continue
            send({"method": "session/update", "params": {"sessionId": params["sessionId"],
                  "update": {"sessionUpdate": "agent_message_chunk",
                             "content": {"type": "text", "text": Path("native-history").read_text()}}}})
            result = {}
        case "session/set_config_option":
            if params["value"] != "fixture/mock":
                send({"id": req["id"], "error": {"message": "unknown model"}})
                continue
            result = {"configOptions": [{"id": "model", "currentValue": params["value"]}]}
        case "session/prompt":
            Path("native-history").write_text(params["prompt"][0]["text"])
            while Path("hold").exists():
                time.sleep(0.02)
            result = {"stopReason": "end_turn"}
        case other:
            raise ValueError(other)
    send({"id": req["id"], "result": result})
''')
    binary.chmod(0o700)
    path = config.home() / "config.toml"

    def save(model="fixture/mock", enabled=True):
        path.write_text(f'assistant_enabled = {json.dumps(enabled)}\nassistant_model = "{model}"\nassistant_access = ["runs"]\n')

    save()
    monkeypatch.setenv("OPENAI_API_KEY", "personal")
    monkeypatch.setenv("GH_TOKEN", "personal")
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "/host-agent")
    return save


def test_assistant_scope_and_info(configured, monkeypatch):
    monkeypatch.setattr(relay, "call", lambda *args, **kwargs: pytest.fail("info and refusals do not start a server"))
    assert assistant.info("general")["state"] == "gone"
    for scope in (None, "", "../t_01234567", "t_01234567"):
        assert not assistant.open_chat(scope)["ok"]
    card = "t_01234567"
    core.save_json(runs.run_dir(card) / "run.json", {"kind": track.KIND})
    assert "Full access" in assistant.open_chat(card)["why"]
    first = assistant.info("general")
    for card in (card, "t_76543210"):
        core.save_json(runs.run_dir(card) / "run.json", {})
        info = assistant.info(card)
        assert info["ok"] and info["id"] != first["id"]
        first = info
    configured(enabled=False)
    assert "disabled" in assistant.open_chat("general")["why"]


def test_info_says_why_an_assistant_that_was_killed_at_work_is_gone(configured):
    id = assistant.info("general")["id"]
    for saved, why in (("working", assistant.KILLED), ("blocked", assistant.KILLED), ("starting", assistant.KILLED),
                       ("idle", None)):  # idle: nothing was lost, and the next message opens the chat again
        core.save_json(relay.folder() / (id + ".json"),
                       {"id": id, "assistant_scope": "general", "pid": 2**22 + 1, "started": "then", "state": saved, "why": None})
        info = assistant.info("general")
        assert (info["state"], info["why"]) == ("gone", why)


def test_a_chat_that_ends_normally_as_it_is_opened_is_ready(configured):
    id = assistant.info("general")["id"]
    for why, ok in (("ended", True), ("the agent exited with code 1", False)):  # a send to an ended one opens it again
        core.save_json(relay.folder() / (id + ".json"), {"id": id, "state": "gone", "why": why})
        assert serve.assistant_ready(id)["ok"] is ok


@pytest.fixture
def threads(monkeypatch):
    """The relays that serve starts, as threads of this process."""
    threads = []

    def launch(id, kind, cwd, load=None, **kwargs):
        thread = threading.Thread(target=relay.run, args=(type("Args", (), {
            "assistant_scope": kwargs["assistant_scope"], "id": id, "kind": kind, "cwd": cwd,
            "load": load, "model": kwargs["model"], "mode": kwargs["mode"],
        })(),), daemon=True)
        threads.append(thread)
        began = time.time()
        thread.start()
        for _ in range(250):
            entry = relay.registry(id) or {}
            if entry.get("at", 0) >= began and entry.get("state") in ("idle", "gone"):
                return {"ok": True, "id": id} if entry["state"] == "idle" else relay.no(entry["why"])
            time.sleep(0.02)
        pytest.fail("The assistant relay did not settle")

    monkeypatch.setattr(serve, "launch", launch)
    # Reused processes are threads here, so the finished relay's registry pid is still alive.
    alive = track.alive
    monkeypatch.setattr(track, "alive", lambda pid, began: alive(pid, began) and any(t.is_alive() for t in threads))
    return threads


def test_assistant_concurrent_open_resume_and_isolation(configured, needs_socket, threads, monkeypatch):
    monkeypatch.setattr(relay, "call", lambda request, **_: serve.open_assistant(request["scope"]))
    try:
        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(assistant.open_chat, ["general", "general"])
        assert first == second and first["ok"] and len(threads) == 1
        id = first["id"]
        entry = relay.registry(id)
        assert entry["assistant_scope"] == "general" and entry["track"] is None and not relay.listing()
        cwd = Path(entry["cwd"])
        sock = serve.sock(id)
        assert not relay.ask(sock, {"op": "track", "track": str(cwd)})["ok"]
        assert not relay.ask(sock, {"op": "assistant_tool", "scope": "t_12345678", "tool": "anything"})["ok"]
        assert relay.ask(sock, {"op": "end", "idle": True})["ok"]
        for _ in range(200):
            if relay.registry(id)["state"] == "gone":
                break
            time.sleep(0.005)
        assert threads[-1].is_alive()  # The ended relay has written its state and still holds its lock.
        assert assistant.open_chat("general") == first  # Blank native sessions have no file to load.
        assert relay.ask(sock, {"op": "send", "text": "Remember this"})["ok"]
        events(type("Watch", (), {"path": str(sock)})(),
               lambda event: event.get("state") == "idle" and event["n"] > 3)
        assert relay.ask(sock, {"op": "end", "idle": True})["ok"]
        threads[-1].join(5)
        assert assistant.open_chat("general") == first
        seen = events(type("Watch", (), {"path": str(sock)})(),
                      lambda event: event.get("state") == "idle")
        assert "Remember this" in str(seen)
        starts = [json.loads(line) for line in (cwd / "starts").read_text().splitlines()]
        assert len(starts) == 3
        for where, env, args in starts:
            assert where == str(cwd) and not relay.worktree(where)
            assert not {"OPENAI_API_KEY", "GH_TOKEN"} & env.keys()
            assert env["PI_CODING_AGENT_DIR"] == env["HOME"] == str(config.home() / "assistant/agent")
            assert env["FORGE_ASSISTANT_SCOPE"] == "general"
            assert set(["--no-builtin-tools", "-ne", "--no-mcp", "-nc", "-ns", "-np"]) <= set(args)
        configured(model="fixture/missing")
        assert not relay.ask(sock, {"op": "send", "text": "Do not send"})["ok"]
        assert "unknown model" in assistant.open_chat("general")["why"]
        assert relay.registry(id)["session"] == "fixture-id"
    finally:
        if threads and threads[-1].is_alive():
            with contextlib.suppress(core.CommandError):
                relay.ask(serve.sock(assistant.info("general")["id"]), {"op": "end", "idle": True})
            threads[-1].join(5)


CARD = "t_01234567"


@pytest.fixture
def chats(configured, needs_socket, threads):
    """The general chat and a run's chat, both idle, behind a real server."""
    core.save_json(runs.run_dir(CARD) / "run.json", {})
    server = serve.Server(str(relay.sockets() / "serve.sock"), serve.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ids = [assistant.open_chat(scope)["id"] for scope in ("general", CARD)]
    yield ids
    for id in ids:
        Path(relay.registry(id)["cwd"], "hold").unlink(missing_ok=True)
        until(lambda id=id: relay.registry(id)["state"] in ("idle", "gone"))
    serve.end_assistants()
    server.shutdown()
    server.server_close()
    for thread in threads:
        thread.join(5)


def until(true):
    for _ in range(500):
        if true():
            return
        time.sleep(0.01)
    pytest.fail("it did not happen")


def state(id):
    return relay.registry(id)["state"]


def said(id):
    seen = events(type("Watch", (), {"path": str(serve.sock(id))})(), lambda event: event.get("state") == "idle")
    return str(seen)


def line(word, id, why):
    return f"{word}: relay {id} (Forge Assistant; {why})\n"


AGAIN = "its next message opens the chat again"


def test_end_assistants_ends_the_idle_ones_and_the_next_message_resumes_the_chat(chats, threads, capsys):
    general, run = chats
    assert relay.call({"op": "send", "id": general, "text": "Remember this"})["ok"]
    until(lambda: relay.registry(general)["turns"] == 1 and state(general) == "idle")
    assert relay.main(type("Args", (), {"relay_command": "end-assistants"})()) == 0
    assert capsys.readouterr().out == line("restarted", general, AGAIN) + line("restarted", run, AGAIN)
    assert [state(id) for id in chats] == ["gone", "gone"] and relay.registry(general)["session"] == "fixture-id"
    assert relay.registry(general)["why"] == "ended"  # Home reads this word as a normal end (statusHtml in home/chat-page.js)
    assert serve.end_assistants() == 0 and capsys.readouterr().out == ""  # an ended one gets no line
    assert relay.call({"op": "send", "id": general, "text": "And this"}, timeout=30)["ok"]
    assert len(threads) == 3 and state(run) == "gone"
    assert "Remember this" in said(general)  # the saved session was loaded


def test_end_assistants_leaves_one_that_works_waits_or_opens(chats, capsys):
    general, run = chats
    Path(relay.registry(general)["cwd"], "hold").touch()
    assert relay.call({"op": "send", "id": general, "text": "Work"})["state"] == "working"
    assert relay.call({"op": "send", "id": general, "text": "Then this"})["state"] == "queued"
    lock, _ = serve.locked(run, "held")  # as open_assistant holds it
    try:
        assert serve.end_assistants() == 0
    finally:
        serve.os.close(lock)
    skip = "not idle, run again when it is idle"
    assert capsys.readouterr().out == line("skipped", general, skip) + line("skipped", run, skip)
    assert state(general) == "working" and relay.registry(general)["queued"] == 1 and state(run) == "idle"


def test_end_assistants_reports_a_failure_and_tries_the_others(chats, capsys, monkeypatch):
    general, run = chats
    real = serve.end_idle

    def end_idle(entry):
        if entry["id"] == general:
            raise core.CommandError("no answer")
        return real(entry)

    with monkeypatch.context() as patch:
        patch.setattr(serve, "end_idle", end_idle)
        assert serve.end_assistants() == 1
    assert capsys.readouterr().out == line("failed", general, "no answer") + line("restarted", run, AGAIN)
    assert [state(id) for id in chats] == ["idle", "gone"]


def test_an_offer_answer_reaches_the_assistant_through_the_server(chats):
    general, _ = chats
    until(lambda: state(general) == "idle")
    answer = relay.call({"op": "offer", "id": general, "offer": "1-1", "how": "taken"})
    assert answer == {"ok": False, "why": "that start is no longer open"}


def test_a_message_to_an_assistant_that_is_ending_opens_it_again(chats, threads):
    general, _ = chats
    assert relay.ask(serve.sock(general), {"op": "end", "idle": True})["ok"]  # its registry file still says idle
    answer = relay.call({"op": "send", "id": general, "text": "Not lost"}, timeout=30)
    assert answer["ok"], answer
    until(lambda: relay.registry(general)["turns"] == 1)
    assert len(threads) == 3
    assert Path(relay.registry(general)["cwd"], "native-history").read_text() == "Not lost"


def test_project_report_registered():
    source = assistant.EXTENSION.read_text()
    assert '["forge_report"' in source and "how are we doing" in source.lower()


def test_worker_answer_needs_serve_as_its_socket_peer(chats, monkeypatch):
    _, run = chats
    request = {"op": "answer", "request": "1-1", "allow": True}
    # A client connecting directly to the relay isn't the engine server.
    with monkeypatch.context() as patch:
        patch.setattr(relay, "server_pid", lambda path: -1)
        assert relay.ask(serve.sock(run), request) == relay.no("This request did not come from the engine server.")
    # Serve forwards the person's request to the right relay, which rejects the stale token.
    assert relay.call({**request, "id": run}) == relay.no("That worker message is no longer open.")
