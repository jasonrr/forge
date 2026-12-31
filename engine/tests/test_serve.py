"""muster serve and the muster relay verbs, with fake agents run in threads (tests/fake_acp.py)."""

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from muster import cli, core, relay, release, runs, serve, track

FAKE = str(Path(__file__).with_name("fake_acp.py"))
FIXTURE = Path(__file__).parent / "contract" / "relay" / "list.json"
TOKEN = "ghp_" + "abcdefghij" * 3 + "abcdef"


@pytest.fixture(autouse=True)
def needs_socket():
    try:
        probe = socket.socket(socket.AF_UNIX)
        probe.bind(str(relay.sockets() / "probe.sock"))
        probe.close()
        (relay.sockets() / "probe.sock").unlink()
    except PermissionError:
        pytest.skip("this sandbox refuses a Unix socket bind")


@pytest.fixture(autouse=True)
def no_settings_file(monkeypatch):
    monkeypatch.setattr(cli.config, "load_file", lambda: None)


class World:
    def __init__(self):
        self.threads, self.argvs, self.server = [], [], []
        self.relay_spawn = self.thread_relay

    def spawn(self, argv, name):
        if argv[-1] == "serve":
            thread = threading.Thread(target=serve.serve, daemon=True)
            self.server.append(thread)
        else:
            return self.relay_spawn(argv, name)
        thread.start()
        return Stub()

    def thread_relay(self, argv, name):
        self.argvs.append(argv)
        opts = dict(zip(argv[argv.index("run") + 1::2], argv[argv.index("run") + 2::2]))
        thread = threading.Thread(target=relay.serve_one, daemon=True, args=(opts["--id"], opts["--kind"], opts["--cwd"]),
                                  kwargs={"argv": [sys.executable, FAKE], "load": opts.get("--load"), "model": opts.get("--model"),
                                          "mode": opts.get("--mode"), "bound_track": opts.get("--track")})
        thread.start()
        self.threads.append(thread)
        return Stub()

    def stop_server(self):
        if serve.current:
            serve.current.shutdown()
        for thread in self.server:
            thread.join(5)
        self.server.clear()


class Stub:
    pid, returncode = None, None

    def poll(self):
        return None


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = World()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    chat = tmp_path / "home" / ".claude/projects/p/s1.jsonl"  # the fake agent's session, at rest
    chat.parent.mkdir(parents=True)
    chat.write_text(json.dumps({"type": "assistant", "timestamp": "2026-12-30T10:00:00.000Z",
                                "message": {"content": [], "stop_reason": "end_turn"}}) + "\n")
    monkeypatch.setattr(serve, "spawn", w.spawn)
    monkeypatch.setattr(serve, "which", lambda command: "/bin/" + command)
    monkeypatch.setattr(serve, "children", [])
    yield w
    for entry in relay.listing():
        try:
            relay.ask(serve.sock(entry["id"]), {"op": "end"})
        except core.CommandError:
            pass
    for thread in w.threads:
        thread.join(10)
    w.stop_server()


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "repo")


def make_repo(path):
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return str(path)


def wait_state(id, state, within=5):
    end = time.time() + within
    while time.time() < end:
        entry = relay.registry(id)
        if entry and entry["state"] == state:
            return entry
        time.sleep(0.02)
    raise AssertionError(f"{id} never reached {state}: {relay.registry(id)}")


def started(repo, kind="claude"):
    answer = relay.call({"op": "start", "kind": kind, "cwd": repo})
    assert answer["ok"], answer
    wait_state(answer["id"], "idle")
    return answer["id"]


def test_call_starts_the_server_and_a_second_server_returns_at_once(world):
    assert relay.call({"op": "ping"}) == {"ok": True}
    assert len(world.server) == 1
    assert serve.serve() == 0


def test_start_gives_an_id_and_list_matches_the_contract(world, repo, capsys):
    id = started(repo)
    assert cli.standalone(["relay", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)["relays"]
    assert [e["id"] for e in listed] == [id]
    fixture = json.loads(FIXTURE.read_text())["relays"]
    assert {e["state"] for e in fixture} == {"starting", "idle", "working", "blocked", "gone"}
    assert all(set(e) == set(listed[0]) for e in fixture)


def test_ops_reach_their_relay_and_an_unknown_id_is_refused(world, repo):
    id = started(repo)
    assert relay.call({"op": "send", "id": id, "text": "hi"})["ok"]
    wait_state(id, "idle")
    assert relay.call({"op": "cancel", "id": id}) == {"ok": False, "why": "no turn is running"}
    assert relay.call({"op": "unqueue", "id": id, "q": 9})["why"] == "that message is not waiting"
    assert relay.call({"op": "answer", "id": id, "request": "x-1", "allow": True})["why"] == "that request is not open"
    assert relay.call({"op": "offer", "id": id, "offer": "1-1", "how": "taken"})["why"] == "that start is no longer open"
    for op in ("send", "answer", "cancel", "force", "unqueue", "offer", "end"):
        assert relay.call({"op": op, "id": "nope", "text": "x"}) == {"ok": False, "why": "no such relay"}
    assert relay.call({"op": "end", "id": id}) == {"ok": True}


def test_force_cli_sends_token_and_expected_track(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(relay, "call", lambda request, **kwargs: calls.append(request) or {"ok": True})
    assert cli.standalone(["relay", "force", "abc", "--q", "token", "--track", str(tmp_path)]) == 0
    assert calls == [{"op": "force", "id": "abc", "q": "token", "expected_track": str(tmp_path.resolve())}]


def test_watch_prints_json_lines_with_secrets_redacted(world, repo, capsys):
    id = started(repo)
    relay.call({"op": "send", "id": id, "text": TOKEN})
    end = time.time() + 5
    while relay.registry(id)["turns"] < 1 and time.time() < end:
        time.sleep(0.02)
    thread = threading.Thread(target=lambda: cli.standalone(["relay", "watch", id]), daemon=True)
    thread.start()
    out = ""
    while '"turn"' not in out and time.time() < end:
        time.sleep(0.05)
        out += capsys.readouterr().out
    relay.call({"op": "end", "id": id})
    thread.join(10)
    out += capsys.readouterr().out
    lines = [json.loads(line) for line in out.splitlines()]
    assert lines[0]["n"] == 1 and "[redacted]" in out and TOKEN not in out


def dead_entry(id, repo, **kw):
    done = subprocess.Popen(["true"])
    done.wait()
    entry = {"id": id, "pid": done.pid, "started": None, "kind": "claude", "cwd": repo, "session": "old", "state": "gone",
             "why": "x", "seq": 1, "turns": 0, "queued": 0, "agent_info": None, "at": 0, "agent_pgid": None, **kw}
    core.save_json(relay.folder() / (id + ".json"), entry)


def test_restart_loads_the_old_session_and_ends_a_live_agent_group(world, repo):
    sleeper = subprocess.Popen(["sleep", "60"], start_new_session=True)
    dead_entry("r1", repo, agent_pgid=sleeper.pid, at=time.time() + 2)
    assert relay.call({"op": "restart", "id": "r1"}) == {"ok": True, "id": "r1"}
    assert sleeper.wait(5) is not None
    argv = world.argvs[0]
    assert argv[argv.index("--load") + 1] == "old" and argv[argv.index("--id") + 1] == "r1"
    wait_state("r1", "idle")
    assert relay.call({"op": "restart", "id": "r1"}) == {"ok": False, "why": "still running: end it first"}


def test_a_restart_keeps_the_agents_pictures_and_an_end_removes_them(world, repo):
    dead_entry("r1", repo)
    pictures = relay.folder() / "pictures-r1"
    pictures.mkdir()
    (pictures / "a.png").write_bytes(b"x")
    assert relay.call({"op": "restart", "id": "r1"})["ok"]
    wait_state("r1", "idle")
    assert relay.registry("r1")["pictures"] == str(pictures) and (pictures / "a.png").exists()
    assert relay.call({"op": "end", "id": "r1"}) == {"ok": True}
    assert relay.registry("r1") is None and not pictures.exists()


def test_start_passes_the_model_and_restart_keeps_it(world, repo):
    id = relay.call({"op": "start", "kind": "claude", "cwd": repo, "model": "opus"})["id"]
    argv = world.argvs[0]
    assert argv[argv.index("--model") + 1] == "opus"
    wait_state(id, "idle")
    relay.call({"op": "end", "id": id})
    dead_entry(id, repo, session="old", model="opus")
    assert relay.call({"op": "restart", "id": id})["ok"]
    argv = world.argvs[1]
    assert argv[argv.index("--load") + 1] == "old" and argv[argv.index("--model") + 1] == "opus"


def test_start_passes_the_mode_and_restart_keeps_it(world, repo):
    id = relay.call({"op": "start", "kind": "claude", "cwd": repo, "mode": "yolo"})["id"]
    argv = world.argvs[0]
    assert argv[argv.index("--mode") + 1] == "yolo"
    wait_state(id, "idle")
    assert relay.registry(id)["mode"] == "yolo"
    relay.call({"op": "end", "id": id})
    dead_entry(id, repo, session="old", mode="yolo")
    assert relay.call({"op": "restart", "id": id})["ok"]
    argv = world.argvs[1]
    assert argv[argv.index("--mode") + 1] == "yolo"
    dead_entry("r1", repo)
    relay.call({"op": "end", "id": id})
    assert relay.call({"op": "restart", "id": "r1"})["ok"] and "--mode" not in world.argvs[2]
    assert relay.call({"op": "start", "kind": "claude", "cwd": repo, "mode": "never"})["ok"] is False


def test_restart_idle_restarts_a_running_idle_relay_and_keeps_its_record(world, repo):
    id = started(repo)
    wait_state(id, "idle")
    assert relay.call({"op": "restart", "id": id, "idle": True}, timeout=30) == {"ok": True, "id": id}
    wait_state(id, "idle")
    assert len(world.argvs) == 2
    argv = world.argvs[-1]
    assert argv[argv.index("--id") + 1] == id and "--load" not in argv  # no message yet: its session holds no chat, so a new one starts
    assert relay.registry(id) is not None


def test_restart_idle_of_a_relay_with_a_turn_loads_its_session_each_time(world, repo):
    id = started(repo)
    assert relay.call({"op": "send", "id": id, "text": "hi"})["ok"]
    end = time.time() + 5
    while relay.registry(id)["turns"] != 1 and time.time() < end:
        time.sleep(0.02)
    wait_state(id, "idle")
    session = relay.registry(id)["session"]
    for count in (2, 3):  # the second restart has turns 0 and still loads
        assert relay.call({"op": "restart", "id": id, "idle": True}, timeout=30) == {"ok": True, "id": id}
        wait_state(id, "idle")
        argv = world.argvs[-1]
        assert len(world.argvs) == count and argv[argv.index("--load") + 1] == session


def behind(monkeypatch, id, *rows, kind="claude"):
    """The relay's process tree as ps would show it: the adapter, the agent (pid 11) and rows."""
    root = relay.registry(id)["agent_pgid"]
    adapter = {"claude": "node /b/claude-agent-acp", "codex": "node /b/codex-acp"}[kind]
    table = {root: (1, adapter), 11: (root, f"/b/{kind} --x"), **dict(rows)}
    monkeypatch.setattr(serve.multiplexers, "processes", lambda: table)


def one_turn(repo, kind="claude"):
    id = started(repo, kind)
    assert relay.call({"op": "send", "id": id, "text": "hi"})["ok"]
    end = time.time() + 5
    while relay.registry(id)["turns"] != 1 and time.time() < end:
        time.sleep(0.02)
    wait_state(id, "idle")
    return id


@pytest.mark.parametrize("row, what", [
    ((12, (11, "/bin/zsh -c sleep 45; touch late.txt")), "/bin/zsh -c sleep 45; touch late.txt"),
    ((12, (11, "node /x/foo-mcp")), "node /x/foo-mcp"),  # a helper's name does not say that it rests
    ((12, (11, f"curl -H {TOKEN}")), "curl -H [redacted]"),
    ((12, (11, "sleep 9 \x1b]52;c;eA==\x07x")), "sleep 9 \\x1b]52;c;eA==\\x07x"),  # no control character reaches the person's terminal
])
def test_restart_idle_keeps_a_relay_whose_agent_left_a_process(world, repo, monkeypatch, row, what):
    id = one_turn(repo)
    behind(monkeypatch, id, row)
    refused = {"ok": False, "why": f"works in the background: {what}"}
    assert relay.call({"op": "restart", "id": id, "idle": True}) == refused
    assert len(world.argvs) == 1 and relay.call({"op": "send", "id": id, "text": "more"})["ok"]  # still running
    end = time.time() + 5
    while relay.registry(id)["turns"] != 2 and time.time() < end:
        time.sleep(0.02)
    behind(monkeypatch, id)  # it ended
    assert relay.call({"op": "restart", "id": id, "idle": True}, timeout=30) == {"ok": True, "id": id}


def test_restart_idle_names_the_command_and_not_the_shell_above_it(world, repo, monkeypatch):
    id = one_turn(repo)
    behind(monkeypatch, id, (12, (11, "/bin/zsh -c source snapshot")), (13, (12, "sleep 45")))
    assert relay.call({"op": "restart", "id": id, "idle": True})["why"] == "works in the background: sleep 45"


def test_restart_idle_restarts_a_codex_with_its_unused_plugin_programs(world, repo, monkeypatch):
    id, cua = one_turn(repo, "codex"), "/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/"
    monkeypatch.setattr(serve.chat, "working", lambda *a: None)
    rows = ((12, (11, f"{cua}node_repl")), (13, (11, "/b/codex-code-mode-host --listen grpc+stdio://")))
    behind(monkeypatch, id, *rows, (14, (12, f"{cua}node kernel.js")), kind="codex")
    assert relay.call({"op": "restart", "id": id, "idle": True})["ok"] is False
    behind(monkeypatch, id, *rows, kind="codex")
    assert relay.call({"op": "restart", "id": id, "idle": True}, timeout=30) == {"ok": True, "id": id}


def test_restart_idle_keeps_a_relay_that_works_with_no_process_or_cannot_be_read(world, repo, monkeypatch):
    id = one_turn(repo)
    behind(monkeypatch, id)
    with monkeypatch.context() as m:
        m.setattr(serve.chat, "working", lambda *a: "a subagent")
        assert relay.call({"op": "restart", "id": id, "idle": True})["why"] == "works in the background: a subagent"
    for broken in (lambda: {}, lambda: (_ for _ in ()).throw(serve.multiplexers.PsFailed("no ps"))):
        monkeypatch.setattr(serve.multiplexers, "processes", broken)
        assert relay.call({"op": "restart", "id": id, "idle": True})["why"].startswith("works in the background: its ")
    assert len(world.argvs) == 1


def test_a_real_child_process_keeps_the_relay(world, repo, monkeypatch):
    """The whole path with a real process table: the adapter group's leader is a shell with a job under it."""
    id = one_turn(repo)
    shell = subprocess.Popen(["/bin/sh", "-c", "sleep 47 & wait"], start_new_session=True)
    try:
        entry = {**relay.registry(id), "agent_pgid": shell.pid}
        end = time.time() + 5
        while (why := serve.background(entry)) != "sleep 47" and time.time() < end:
            time.sleep(0.05)
        assert why == "sleep 47"
    finally:
        os.killpg(shell.pid, 9)
        shell.wait()


def test_restart_idle_refuses_a_record_with_no_blank_key_and_no_turns(world, repo, monkeypatch):
    id = started(repo)
    entry, real = relay.registry(id), relay.registry
    entry.pop("blank", None)
    monkeypatch.setattr(relay, "registry", lambda i: {**entry, "turns": 0} if i == id else real(i))
    answer = relay.call({"op": "restart", "id": id, "idle": True})
    assert answer["ok"] is False and "send it a message first" in answer["why"]
    assert len(world.argvs) == 1
    assert relay.call({"op": "send", "id": id, "text": "more"})["ok"]  # still running


def test_restart_idle_says_why_when_the_agent_cannot_load_the_session(world, repo, monkeypatch):
    id = started(repo)
    assert relay.call({"op": "send", "id": id, "text": "hi"})["ok"]
    wait_state(id, "idle")
    entry, real = relay.registry(id), relay.registry
    monkeypatch.setattr(relay, "registry", lambda i: {**entry, "blank": False, "session": "bad"} if i == id else real(i))
    chat = Path.home() / ".claude/projects/p/s1.jsonl"
    shutil.copy(chat, chat.with_name("bad.jsonl"))
    launch = serve.launch

    def launch_after_the_end(*args, **kw):  # the new relay's own file must be read again
        monkeypatch.setattr(relay, "registry", real)
        return launch(*args, **kw)

    monkeypatch.setattr(serve, "launch", launch_after_the_end)
    answer = relay.call({"op": "restart", "id": id, "idle": True}, timeout=60)
    assert answer["ok"] is False and "no such session" in answer["why"], answer


def test_restart_server_waits_while_an_idle_restart_holds_the_lock(world, repo, monkeypatch):
    id = started(repo)
    seen, release = threading.Event(), threading.Event()
    real = serve.end_idle

    def slow(entry, expected_track=None):
        seen.set()
        release.wait(5)
        return real(entry, expected_track)

    monkeypatch.setattr(serve, "end_idle", slow)
    monkeypatch.setattr(relay, "stop_server", world.stop_server)
    answers = []
    mover = threading.Thread(target=lambda: answers.append(relay.call({"op": "restart", "id": id, "idle": True}, timeout=30)))
    mover.start()
    assert seen.wait(5)
    done = []
    restarter = threading.Thread(target=lambda: done.append(relay.restart_server()))
    restarter.start()
    restarter.join(0.5)
    assert restarter.is_alive()  # the server is not stopped between the end and the start again
    release.set()
    mover.join(15)
    restarter.join(15)
    assert answers == [{"ok": True, "id": id}] and done == [0]


def test_restart_idle_waits_until_the_old_relay_has_let_go_of_its_lock(world, repo, monkeypatch):
    id = started(repo)
    real = Path.unlink

    def slow(path, *args, **kw):  # the old relay removes its socket, then takes a moment to free its lock
        real(path, *args, **kw)
        if path == serve.sock(id):
            time.sleep(0.5)

    monkeypatch.setattr(Path, "unlink", slow)
    monkeypatch.setattr(serve, "SOCKET_WAIT", 3)
    monkeypatch.setattr(Stub, "pid", 2**30, raising=False)  # no such process: a start that fails says why
    assert relay.call({"op": "restart", "id": id, "idle": True}, timeout=30) == {"ok": True, "id": id}


def test_restart_idle_refuses_a_relay_in_a_turn_and_leaves_it_running(world, repo):
    id = started(repo)
    assert relay.call({"op": "send", "id": id, "text": "ASK"})["ok"]
    wait_state(id, "blocked")
    assert relay.call({"op": "restart", "id": id, "idle": True}) == {"ok": False, "why": "not idle"}
    assert len(world.argvs) == 1
    assert relay.registry(id)["state"] == "blocked"
    assert relay.call({"op": "send", "id": id, "text": "more"})["ok"]  # it did not set ending


def test_restart_idle_refuses_from_the_record_before_it_asks_the_relay(world, repo, monkeypatch):
    id = started(repo)
    entry, real = relay.registry(id), relay.registry
    for change in ({"state": "working"}, {"state": "idle", "queued": 1}):
        monkeypatch.setattr(relay, "registry", lambda i, change=change: {**entry, **change} if i == id else real(i))  # the record, not the live relay
        assert relay.call({"op": "restart", "id": id, "idle": True}) == {"ok": False, "why": "not idle"}
        assert len(world.argvs) == 1
        assert relay.call({"op": "send", "id": id, "text": "more"})["ok"]


def test_two_restarts_at_once_leave_one_relay(world, repo):
    dead_entry("r2", repo)
    relay.call({"op": "ping"})
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(relay.call({"op": "restart", "id": "r2"})), daemon=True) for _ in range(2)]
    [t.start() for t in threads]
    [t.join(15) for t in threads]
    assert all(not t.is_alive() for t in threads)
    assert len(answers) == 2
    assert sum(a["ok"] is True for a in answers) == 1
    assert sum(a["ok"] is False for a in answers) == 1
    assert len(world.argvs) == 1


def test_end_of_a_gone_relay_removes_its_file(world, repo):
    dead_entry("r3", repo)
    assert relay.call({"op": "end", "id": "r3"}) == {"ok": True}
    assert relay.registry("r3") is None


def test_start_refuses_a_bad_folder_a_busy_folder_and_a_missing_adapter(world, repo, tmp_path, monkeypatch):
    plain = tmp_path / "plain"
    plain.mkdir()
    for cwd in ("relative/dir", str(tmp_path / "nothing"), str(plain)):
        assert relay.call({"op": "start", "kind": "claude", "cwd": cwd})["ok"] is False
    id = started(repo)
    assert relay.call({"op": "start", "kind": "claude", "cwd": repo}) == {
        "ok": False, "why": f"a relay already runs in this folder: {id}"}
    monkeypatch.setattr(serve, "which", lambda c: None if c == "claude-agent-acp" else "/bin/" + c)
    other = make_repo(tmp_path / "other")
    assert relay.call({"op": "start", "kind": "claude", "cwd": other})["why"] == (
        "claude-agent-acp is not installed: npm i -g @agentclientprotocol/claude-agent-acp@0.117.1")


def test_a_subfolder_of_a_busy_worktree_is_busy_too(world, repo):
    sub = Path(repo) / "sub"
    sub.mkdir()
    id = started(str(sub))
    assert relay.call({"op": "start", "kind": "claude", "cwd": repo}) == {
        "ok": False, "why": f"a relay already runs in this folder: {id}"}
    (sub / "deeper").mkdir()
    assert relay.call({"op": "start", "kind": "claude", "cwd": str(sub / "deeper")})["ok"] is False
    assert relay.call({"op": "start", "kind": "claude", "cwd": str(Path(repo) / ".git")}) == {
        "ok": False, "why": "the folder is not inside a git work tree"}


def test_the_start_command_sends_the_resolved_path(repo, monkeypatch, capsys):
    sent = []
    monkeypatch.setattr(relay, "call", lambda request, timeout=10: sent.append(request) or {"ok": True, "id": "abc", "model": request["model"]})
    monkeypatch.chdir(repo)
    assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", "."]) == 0
    assert sent[0]["cwd"] == str(Path(repo).resolve()) and capsys.readouterr().out == "abc\n"
    assert sent[0]["model"] is None
    assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", ".", "--model", "opus"]) == 0
    assert sent[1]["model"] == "opus"


def test_the_start_command_sends_a_mode_only_when_it_never_asks(repo, monkeypatch):
    sent = []
    monkeypatch.setattr(relay, "call", lambda request, timeout=10: sent.append(request) or {"ok": True, "id": "abc"})
    monkeypatch.chdir(repo)
    for flags in (["--mode", "auto"], ["--mode", "ask"], []):
        assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", ".", *flags]) == 0
    assert sent[0]["mode"] == "auto" and "mode" not in sent[1] and "mode" not in sent[2]


def old_then_new(monkeypatch, first, end=None):
    """A server that answers a start with first until stop_server ran, then as this code does. Gives what was sent."""
    sent, stopped = [], []

    def call(request, timeout=10):
        sent.append(request)
        if request["op"] == "end":
            return end or {"ok": True}
        return {"ok": True, "id": "new", "model": request["model"]} if stopped else first

    monkeypatch.setattr(relay, "call", call)
    monkeypatch.setattr(relay, "stop_server", lambda: stopped.append(1))
    return sent, stopped


def test_a_start_whose_server_dropped_the_model_ends_that_relay_and_starts_again_on_a_new_server(repo, monkeypatch, capsys):
    """#732: a muster serve from before --model answers with no model; its agent has its own model."""
    sent, stopped = old_then_new(monkeypatch, {"ok": True, "id": "abc"})
    monkeypatch.chdir(repo)
    assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", ".", "--model", "opus"]) == 0
    assert [r["op"] for r in sent] == ["start", "end", "start", "end", "start"] and sent[1]["id"] == "abc" and stopped == [1]  # it asks once more before it stops the server
    assert capsys.readouterr().out == "new\n"


def test_a_relay_of_an_old_server_that_cannot_be_ended_is_named_and_nothing_else_runs(repo, monkeypatch, capsys):
    sent, stopped = old_then_new(monkeypatch, {"ok": True, "id": "abc"}, end={"ok": False, "why": "no"})
    monkeypatch.chdir(repo)
    assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", ".", "--model", "opus"]) == 1
    assert stopped == [] and len(sent) == 2 and "muster relay end abc" in capsys.readouterr().out


def test_a_server_that_refuses_a_start_as_too_old_is_started_again_once(repo, monkeypatch, capsys):
    sent, stopped = old_then_new(monkeypatch, {"ok": False, "why": relay.OLD_SERVER_SAYS})
    monkeypatch.chdir(repo)
    assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", "."]) == 0 and stopped == [1]
    monkeypatch.setattr(relay, "stop_server", lambda: (_ for _ in ()).throw(core.CommandError("process 7 did not stop")))
    stopped.clear()
    assert cli.standalone(["relay", "start", "--kind", "claude", "--cwd", "."]) == 1
    assert capsys.readouterr().out.endswith(relay.OLD_SERVER + " (process 7 did not stop)\n")


def test_a_second_client_does_not_stop_the_new_server(repo, monkeypatch, capsys):
    """Two starts got an old answer; the first restarted the server while the second waited for the lock."""
    sent, stopped = old_then_new(monkeypatch, {"ok": True, "id": "abc"})
    stopped.append(0)  # the other client's restart
    assert relay.start_again({"op": "start", "model": "opus"}, "opus") == {"ok": True, "id": "new", "model": "opus"}
    assert stopped == [0] and len(sent) == 1


def test_a_start_with_a_refused_model_fails_with_the_reason_and_leaves_no_relay(world, repo):
    answer = relay.call({"op": "start", "kind": "claude", "cwd": repo, "model": "bad"}, timeout=30)
    assert answer == {"ok": False, "why": "model bad was not set: Invalid value for config option model: bad"}
    assert [e for e in relay.listing() if e.get("state") != "gone"] == []


def test_start_refuses_a_request_key_it_does_not_know(world, repo):
    assert relay.call({"op": "start", "kind": "claude", "cwd": repo, "effort": "high"}) == {"ok": False, "why": relay.OLD_SERVER_SAYS}
    assert world.argvs == []


def test_the_server_process_is_found_from_its_socket_and_never_this_process(world):
    assert relay.call({"op": "ping"}) == {"ok": True}
    assert relay.server_pid(relay.sockets() / "serve.sock") == os.getpid()  # the test's server is a thread
    with pytest.raises(core.CommandError, match="runs in this process"):
        relay.stop_server()


def test_a_restarted_server_answers_for_a_relay_started_before(world, repo):
    id = started(repo)
    world.stop_server()
    assert relay.call({"op": "send", "id": id, "text": "hi"})["ok"]
    assert len(world.server) == 1


def test_serve_restart_stops_the_server_and_starts_a_new_one(world, monkeypatch):
    relay.call({"op": "ping"})
    old = world.server[0]
    monkeypatch.setattr(relay, "stop_server", world.stop_server)
    assert relay.restart_server() == 0
    assert len(world.server) == 1 and world.server[0] is not old
    assert relay.call({"op": "ping"}) == {"ok": True}


def test_serve_restart_with_no_server_starts_one(world):
    assert relay.restart_server() == 0
    assert relay.call({"op": "ping"}) == {"ok": True}


def test_serve_restart_says_why_when_the_old_server_stays(world, monkeypatch, capsys):
    relay.call({"op": "ping"})
    monkeypatch.setattr(relay, "stop_server", lambda: (_ for _ in ()).throw(core.CommandError("process 1 did not stop")))
    assert relay.restart_server() == 1
    assert "did not stop" in capsys.readouterr().out
    assert len(world.server) == 1


@pytest.mark.parametrize("name", ["MUSTER_RELAY", "MUSTER_PANE"])
@pytest.mark.parametrize("verb", [["send", "--text=hi"], ["answer", "--request", "1-1", "--allow"], ["answer", "--request", "1-1", "--choice", "2"],
                                  ["unqueue", "--q", "1"], ["offer", "--offer", "1-1", "--how", "taken"], ["force", "--q", "1"], ["cancel"], ["end"], ["restart"]])
def test_an_agent_cannot_answer_or_send(name, verb, monkeypatch, capsys):
    monkeypatch.setenv(name, "1")
    monkeypatch.setattr(relay, "call", lambda *a, **k: pytest.fail("sent a request"))
    assert cli.standalone(["relay", verb[0], "abc", *verb[1:]]) == 1
    assert capsys.readouterr().out == "refused: an agent cannot answer for the person\n"


def test_serve_refuses_assistant_group_answers_across_scopes(world, repo, monkeypatch):
    id = started(repo)
    target = relay.registry(id)
    core.save_json(relay.folder() / (id + ".json"), {**target, "assistant_scope": "this"})
    dead_entry("assistant-other", repo, assistant_scope="other", agent_pgid=12345, pid=12346, started="live", state="working")
    original_alive = track.alive
    monkeypatch.setattr(track, "alive", lambda pid, started: True if pid == 12346 else original_alive(pid, started))
    monkeypatch.setattr(relay, "peer_pid", lambda conn: 12347)
    monkeypatch.setattr(os, "getpgid", lambda pid: 12345)
    request = {"op": "answer", "id": id, "request": "x-1", "allow": True}
    try:
        assert relay.call(request)["why"] == "an agent cannot answer for the person"
        monkeypatch.setattr(os, "getpgid", lambda pid: 54321)
        assert relay.call(request)["why"] == "that request is not open"
    finally:
        core.save_json(relay.folder() / (id + ".json"), target)


def test_a_relay_whose_socket_stays_silent_is_ended_by_its_group(world, repo, monkeypatch):
    monkeypatch.setattr(serve, "SOCKET_WAIT", 0.5)
    procs = []

    def silent(argv, name):
        core.log_path(name).parent.mkdir(parents=True, exist_ok=True)
        core.log_path(name).write_text("the last words\n")
        procs.append(subprocess.Popen(["sleep", "60"], start_new_session=True))
        return procs[0]

    world.relay_spawn = silent
    answer = relay.call({"op": "start", "kind": "claude", "cwd": repo})
    assert answer["ok"] is False and "the last words" in answer["why"]
    assert procs[0].wait(5) is not None


def test_an_ended_child_is_reaped_at_the_next_request(world):
    relay.call({"op": "ping"})
    child = subprocess.Popen(["true"])
    serve.children.append(child)
    time.sleep(0.3)
    relay.call({"op": "ping"})
    assert child.returncode is not None and child not in serve.children


def test_two_starts_for_one_folder_at_once_give_one_relay(world, repo):
    relay.call({"op": "ping"})
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(relay.call({"op": "start", "kind": "claude", "cwd": repo})), daemon=True)
               for _ in range(2)]
    [t.start() for t in threads]
    [t.join(15) for t in threads]
    assert all(not t.is_alive() for t in threads)
    assert len(answers) == 2
    assert sum(a["ok"] is True for a in answers) == 1
    assert sum(a["ok"] is False for a in answers) == 1
    assert len(world.argvs) == 1
    assert all("folder" in a["why"] for a in answers if not a["ok"])


def test_restart_refuses_a_folder_another_relay_took(world, repo):
    dead_entry("r4", repo)
    id = started(repo)
    assert relay.call({"op": "restart", "id": "r4"}) == {"ok": False, "why": f"a relay already runs in this folder: {id}"}


def test_restart_leaves_a_group_that_started_after_the_file_was_written(world, repo):
    sleeper = subprocess.Popen(["sleep", "60"], start_new_session=True)
    try:
        dead_entry("r5", repo, agent_pgid=sleeper.pid, at=time.time() - 3600)
        assert relay.call({"op": "restart", "id": "r5"})["ok"]
        assert sleeper.poll() is None
    finally:
        sleeper.kill()
        sleeper.wait()


def test_a_request_that_may_have_been_acted_on_is_not_sent_again(world, monkeypatch):
    path = relay.sockets() / "serve.sock"
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen(1)
    try:
        with pytest.raises(core.CommandError):
            relay.call({"op": "send", "id": "x", "text": "hi"}, timeout=0.3)
        assert world.server == []
    finally:
        listener.close()
        path.unlink()


def test_a_stale_socket_file_starts_the_server(world):
    path = relay.sockets() / "serve.sock"
    stale = socket.socket(socket.AF_UNIX)
    stale.bind(str(path))
    stale.close()
    assert relay.call({"op": "ping"}) == {"ok": True}


def test_the_answer_command_sends_a_choice_or_a_boolean(monkeypatch):
    sent = []
    monkeypatch.setattr(relay, "call", lambda request, timeout=10: sent.append(request) or {"ok": True})
    assert cli.standalone(["relay", "answer", "abc", "--request", "1-1", "--choice", "2"]) == 0
    assert cli.standalone(["relay", "answer", "abc", "--request", "1-1", "--deny"]) == 0
    assert sent == [{"op": "answer", "id": "abc", "request": "1-1", "choice": 2},
                    {"op": "answer", "id": "abc", "request": "1-1", "allow": False}]


def test_the_list_hides_secrets(world, repo, capsys):
    id = started(repo)
    entry = relay.registry(id)
    core.save_json(relay.folder() / (id + ".json"), {**entry, "why": "died with " + TOKEN, "agent_info": {"name": TOKEN}})
    assert cli.standalone(["relay", "list", "--json"]) == 0
    out = capsys.readouterr().out
    assert TOKEN not in out and "[redacted]" in out


def test_end_removes_the_file_of_a_relay_that_is_still_exiting(world, repo):
    id = started(repo)
    assert relay.call({"op": "end", "id": id}) == {"ok": True}
    assert relay.registry(id) is None


def test_end_reaps_the_child_it_waits_for(world, repo, monkeypatch):
    id = started(repo)
    child = subprocess.Popen(["true"])
    serve.children.append(child)
    time.sleep(0.3)
    reaped = []
    monkeypatch.setattr(serve, "reap", lambda: reaped.append(1))
    serve.end(relay.registry(id))
    assert reaped


def test_a_launch_waits_for_the_registry_file(monkeypatch):
    seen = iter([None, {"id": "x", "at": 90, "state": "idle"}, {"id": "x", "at": 99, "state": "gone"}, {"id": "x", "at": 101, "state": "idle"}])
    calls = []
    monkeypatch.setattr(relay, "ask", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(relay, "registry", lambda id: calls.append(1) or next(seen))
    monkeypatch.setattr(serve, "sleep", lambda s: None)
    monkeypatch.setattr(serve, "clock", lambda: 100)
    assert serve.wait_socket("x", Stub(), 100) is None  # an old file (a Restart) and a gone file are not the new relay's
    assert len(calls) == 4


def test_explicit_track_routes_owner_and_survives_restart(world, repo, tmp_path):
    other = make_repo(tmp_path / "other")
    id = relay.call({"op": "start", "kind": "claude", "cwd": repo})["id"]
    wait_state(id, "idle")
    session = relay.registry(id)["session"]
    pid = os.getpid()
    proof = {"op": "route", "id": id, "pid": pid, "started": relay.track.start_time(pid)}
    assert not relay.call({**proof, "session_id": "early-child"})["ok"]
    assert not relay.call({**proof, "session_id": session, "agent_id": "child"})["ok"]
    assert relay.call({**proof, "session_id": session})["track"] == repo
    lock, refused = serve.folder_lock(other)
    assert not refused
    try:
        assert not relay.call({"op": "track", "id": id, "cwd": other})["ok"]
        assert relay.registry(id)["track"] == repo
    finally:
        os.close(lock)
    assert relay.call({"op": "track", "id": id, "cwd": other})["ok"]
    denied = relay.call({"op": "send", "id": id, "text": "old page", "expected_track": repo})
    assert not denied["ok"] and "changed tracks" in denied["why"]
    for op, fields in [("end", {}), ("unqueue", {"q": 1}), ("force", {"q": "1"})]:
        refused = relay.call({"op": op, "id": id, "expected_track": repo, **fields})
        assert not refused["ok"] and "changed tracks" in refused["why"]
    refused = relay.ask(serve.sock(id), {"op": "end", "expected_track": repo})
    assert not refused["ok"] and "changed tracks" in refused["why"]
    assert relay.call({"op": "status", "id": id})["state"] == "idle"
    assert next(relay.watch(relay.sockets() / "serve.sock", {"op": "watch", "id": id, "expected_track": repo})) == {
        "kind": "track", "track": other,
    }
    assert not relay.call({**proof, "session_id": session, "started": "replaced"})["ok"]
    t = time.time()
    assert relay.call({**proof, "session_id": "reset", "at": t})["track"] == other
    assert relay.call({**proof, "session_id": session, "at": t - 1})["track"] == other
    from muster.multiplexers import relay as mux
    assert mux.session({"pane": id, "path": other})[1]["session"] == "reset"
    assert relay.registry(id)["session"] == session
    assert not relay.call({"op": "start", "kind": "claude", "cwd": other})["ok"]
    relay.ask(serve.sock(id), {"op": "end"})
    world.threads[0].join(10)
    dead_entry(id, repo, track=other, track_version=1, session=session)
    refused = relay.call({"op": "restart", "id": id, "expected_track": repo})
    assert not refused["ok"] and "changed tracks" in refused["why"]
    assert relay.call({"op": "restart", "id": id})["ok"]
    assert relay.registry(id)["track"] == other
    assert relay.registry(id)["cwd"] == repo
    assert relay.call({"op": "start", "kind": "claude", "cwd": repo})["ok"]


@pytest.mark.parametrize("reject_git", [False, True])
def test_folder_exclusion_uses_binding_even_after_deleted_launch_subfolder(repo, tmp_path, monkeypatch, reject_git):
    other = make_repo(tmp_path / "bound")
    launch = Path(repo) / "deleted"
    monkeypatch.setattr(relay, "listing", lambda: [
        {"id": "r1", "state": "idle", "cwd": str(launch), "track": other, "track_version": 1},
    ])

    def no_git(*args, **kwargs):
        pytest.fail("folder_busy reran Git for a stored canonical binding")

    if reject_git:
        monkeypatch.setattr(core, "run", no_git)
    assert serve.folder_busy(other) == "a relay already runs in this folder: r1"
    assert serve.folder_busy(repo) is None


def test_ambiguous_live_legacy_excludes_new_starts(repo):
    core.save_json(relay.folder() / "legacy.json", {
        "id": "legacy", "pid": os.getpid(), "started": relay.track.start_time(os.getpid()), "kind": "claude",
        "state": "idle", "cwd": "/no-valid-checkout/unknown",
    })
    assert serve.folder_busy(repo) == "relay legacy has an unknown track. End it and start a relay in the intended checkout"


def test_only_a_relay_owner_can_run_track_from_an_inherited_relay_environment(repo, monkeypatch, capsys):
    monkeypatch.setenv("MUSTER_RELAY", "r1")
    monkeypatch.setattr(relay, "registry", lambda _: {"hook_owner": {"pid": 41, "started": "original"}})
    monkeypatch.setattr(relay.track, "start_time", lambda pid: "original" if pid == 41 else None)
    monkeypatch.setattr(relay.os, "getppid", lambda: 43)
    names = {43: "42 /bin/sh", 42: "41 claude"}
    monkeypatch.setattr(core, "run", lambda cmd, **kw: names[int(cmd[-1])])
    sent = []
    monkeypatch.setattr(relay, "call", lambda request, **kw: sent.append(request) or {"ok": True})
    args = ["relay", "track", "r1", "--cwd", repo]
    assert cli.standalone(args) == 1 and not sent
    assert "does not own" in capsys.readouterr().out
    names[42] = "41 /bin/bash"
    assert cli.standalone(args) == 0
    assert sent == [{"op": "track", "id": "r1", "cwd": repo}]


def test_restart_compares_the_track_after_rereading_the_registry(repo, tmp_path, monkeypatch):
    other = make_repo(tmp_path / "new-track")
    dead_entry("r1", repo, track=repo, track_version=1)
    previous = relay.registry("r1")
    core.lock_path("relay-restart-r1").parent.mkdir(parents=True, exist_ok=True)
    core.save_json(relay.folder() / "r1.json", {**previous, "track": other})
    monkeypatch.setattr(serve, "which", lambda _: "/bin/true")
    monkeypatch.setattr(serve, "launch", lambda *a, **kw: pytest.fail("restarted the wrong track"))
    assert serve.restart(previous, expected_track=repo) == {"ok": False, "why": relay.TRACK_CHANGED}


def test_deleted_nested_legacy_worktree_does_not_become_its_parent_checkout(repo):
    cwd = str(Path(repo) / "nested")
    git = ["git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "commit", "--allow-empty", "-qm", "base"], check=True)
    subprocess.run([*git, "worktree", "add", "-qb", "nested", cwd], check=True)
    core.save_json(relay.folder() / "legacy.json", {
        "id": "legacy", "pid": os.getpid(), "started": relay.track.start_time(os.getpid()), "kind": "claude",
        "state": "idle", "cwd": cwd,
    })
    subprocess.run([*git, "worktree", "remove", cwd], check=True)
    [entry] = relay.listing()
    assert entry["track"] is None

    subprocess.run([*git, "worktree", "add", "-q", cwd, "nested"], check=True)
    assert "unknown track" in serve.folder_busy(cwd)


def test_pipe_drops_stalled_client_and_closes_upstream(tmp_path, monkeypatch):
    monkeypatch.setattr(relay, "REQUEST_WAIT", 0.2)
    path = relay.sockets() / f"pipe-test-{os.getpid()}.sock"
    monkeypatch.setattr(serve, "sock", lambda id: path)
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen()
    downstream, client = socket.socketpair()
    downstream.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
    thread = threading.Thread(target=serve.pipe, args=(downstream, "test", {"op": "watch"}), daemon=True)
    thread.start()
    upstream, _ = listener.accept()
    upstream.settimeout(3)
    try:
        assert b'watch' in upstream.recv(1024)
        time.sleep(0.4)
        upstream.sendall(b"hello")
        assert client.recv(5) == b"hello"
        upstream.sendall(b'x' * 8192)
        thread.join(1)
        assert not thread.is_alive()
        assert upstream.recv(1) == b''
    finally:
        client.close()
        thread.join(2)
        downstream.close()
        upstream.close()
        listener.close()
        path.unlink(missing_ok=True)


@pytest.mark.parametrize("handler", [relay.Handler, serve.Handler])
def test_handler_reply_times_out_for_nonreading_client(handler, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(relay, "REQUEST_WAIT", 0.2)
    answer = {"ok": True, "data": "x" * 1000000}
    monkeypatch.setattr(serve, "reap", lambda: None)
    monkeypatch.setattr(serve, "start", lambda request: answer)
    server = SimpleNamespace(relay=SimpleNamespace(assistant_scope=None, handle=lambda request: answer))
    connection, client = socket.socketpair()
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
    thread = threading.Thread(target=handler, args=(connection, None, server), daemon=True)
    try:
        thread.start()
        client.sendall(b'{"op":"start"}\n')
        thread.join(1)
        assert not thread.is_alive()
    finally:
        client.close()
        thread.join(2)
        connection.close()


@pytest.fixture
def finished(world, tmp_path, monkeypatch):
    """A real checkout with an idle relay in it, whose worktree is then removed the way Home removes one (git, nothing else)."""
    main = make_repo(tmp_path / "main")
    git = ["git", "-C", main, "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "one"], check=True)
    tree = tmp_path / "tree"
    subprocess.run([*git, "worktree", "add", "-q", "-b", "feat/x", str(tree)], check=True)
    id = started(str(tree))
    assert relay.call({"op": "send", "id": id, "text": "hello"})["ok"]
    end = time.time() + 5
    while relay.registry(id)["turns"] < 1 or relay.registry(id)["state"] != "idle":
        assert time.time() < end, relay.registry(id)
        time.sleep(0.02)

    def record(card="t_1", **fields):
        core.save_json(runs.run_dir(card) / "run.json", {
            "card": card, "repo": "o/r", "branch": "feat/x", "kind": track.KIND, "nonce": "n", "worktree": str(tree),
            "clone": main, "retired": {"reason": "worktree gone", "at": int(time.time()) + 1, "archived": True}, **fields})

    record()
    subprocess.run([*git, "worktree", "remove", str(tree)], check=True)
    return id, record, [*git, "worktree", "add", "-q", str(tree), "feat/x"]


def later():
    return time.time() + serve.REMOVED_IDLE + 1


def test_a_flush_ends_the_idle_relay_of_an_archived_run_whose_worktree_is_removed(finished, monkeypatch):
    id, _, _ = finished
    session = relay.registry(id)["session"]
    monkeypatch.setattr(serve, "REMOVED_IDLE", -1)
    monkeypatch.setattr(release, "tick", lambda: None)
    runs.flush()
    entry = relay.registry(id)
    assert entry["state"] == "gone" and entry["why"] == "ended" and not serve.sock(id).exists()
    assert entry["session"] == session  # the record stays, so its chat can still be found


def test_a_relay_is_kept_while_any_proof_that_its_work_is_over_is_missing(finished):
    id, record, add = finished

    def kept(now=None):
        serve.end_removed(later() if now is None else now)
        return relay.registry(id)["state"] == "idle"

    assert kept(time.time())  # idle for a moment only
    record(retired=None)
    assert kept()  # its run is not archived
    record()
    record("t_2", retired=None)
    assert kept()  # another run of the same worktree goes on
    record("t_2")
    subprocess.run(add, check=True)
    assert kept()  # the worktree is there again
    subprocess.run([*add[:-4], "remove", add[-2]], check=True)
    for card in ("t_1", "t_2"):
        record(card, worktree="/elsewhere")
    assert kept()  # no run names its worktree: a session a person started
    record()
    core.save_json(relay.folder() / f"{id}.json", {**relay.registry(id), "state": "working"})
    serve.end_removed(later())
    assert relay.ask(serve.sock(id), {"op": "status"})["state"] == "idle"  # recorded as at work: not asked to end
    core.save_json(relay.folder() / f"{id}.json", {**relay.registry(id), "state": "idle"})
    record(retired={"reason": "worktree gone", "at": 1, "archived": True})
    assert kept()  # archived before the relay started: an earlier worktree at the same path
    record()
    (runs.run_dir("t_2") / "run.json").write_text("{torn")
    assert kept()  # an unreadable run can be the one that goes on
    record("t_2", worktree="/elsewhere")
    core.save_json(relay.folder() / f"{id}.json", {**relay.registry(id), "cwd": add[2]})
    assert kept()  # it started in another folder, which is still there
    core.save_json(relay.folder() / f"{id}.json", {**relay.registry(id), "cwd": add[-2]})
    core.save_json(relay.folder() / "0bad.json", {**relay.registry(id), "id": "0bad", "at": "x"})
    assert not kept()  # every proof is there, and a bad record before it does not stop the sweep


def test_a_relay_is_kept_while_git_still_has_its_worktree(finished):
    id, record, add = finished
    git, tree = add[:-5], Path(add[-2])
    subprocess.run(add, check=True)
    git_dir = Path(subprocess.run(["git", "-C", str(tree), "rev-parse", "--absolute-git-dir"], check=True, capture_output=True,
                                  text=True).stdout.strip())
    (git_dir / "muster-card.nonce").write_text("n\n")
    subprocess.run([*git, "worktree", "move", str(tree), str(tree) + "-moved"], check=True)
    serve.end_removed(later())
    assert relay.registry(id)["state"] == "idle"  # moved, not removed
    subprocess.run([*git, "worktree", "move", str(tree) + "-moved", str(tree)], check=True)
    shutil.rmtree(tree)
    serve.end_removed(later())
    assert relay.registry(id)["state"] == "idle"  # only the folder is missing, as on an unmounted disk
    subprocess.run([*git, "worktree", "prune"], check=True)
    serve.end_removed(later())
    assert relay.registry(id)["state"] == "gone"
