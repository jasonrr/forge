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


def test_assistant_concurrent_open_resume_and_isolation(configured, needs_socket, monkeypatch):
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
    monkeypatch.setattr(relay, "call", lambda request, **_: serve.open_assistant(request["scope"]))
    # Reused processes are threads here, so the finished relay's registry pid is still alive.
    alive = track.alive
    monkeypatch.setattr(track, "alive", lambda pid, began: alive(pid, began) and any(t.is_alive() for t in threads))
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
