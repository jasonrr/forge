"""Opt-in check against the real ACP adapters (RELAY_LIVE=1): the messages muster/relay.py relies on, one test for each kind.

Each test runs a relay in a thread on a scratch git worktree, sends one message, and reads the events. It uses the
adapters' own login (an API key in the environment is set to "bad" for Claude and Codex to prove the relay removes it).
A kind whose adapter command is not installed is skipped. When an adapter changes its messages, the failing kind says which.
"""

import os
import shutil
import subprocess
import threading
import time

import pytest

from muster import core, relay

pytestmark = pytest.mark.skipif(
    os.environ.get("RELAY_LIVE") != "1", reason="Opt-in live run of the ACP adapters; set RELAY_LIVE=1"
)

WAIT = 150  # seconds for one turn
EXTENSION = (
    'import { writeFileSync } from "node:fs";\n'
    "export default function (pi: any) {\n"
    '  for (const name of ["session_start", "agent_start", "turn_start", "before_agent_start", "input", "tool_call", "tool_result", "message_start"]) {\n'
    '    try { pi.on(name, () => { try { writeFileSync("relay-env.txt", String(process.env.MUSTER_RELAY)); } catch {} }); } catch {}\n'
    "  }\n"
    "}\n"
)


def git(*argv, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *argv], cwd=cwd, check=True, capture_output=True)


def until(check, what, seconds=WAIT):
    deadline = time.time() + seconds
    while time.time() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.5)
    raise AssertionError(f"timed out waiting for {what}")


class Live:
    """One relay in a thread and a watcher that keeps its events."""

    def __init__(self, id, kind, cwd, load=None, model=None, mode=None):
        self.id = id
        self.events = []
        self.code = None
        argv = relay.adapter_argv(kind, model)
        self.thread = threading.Thread(target=self.run, args=(kind, cwd, argv, load, model, mode), daemon=True)
        self.thread.start()
        self.path = relay.sockets() / (id + ".sock")
        until(lambda: self.path.exists() or not self.thread.is_alive(), "the relay's socket", 30)
        if self.code is not None or not self.path.exists():  # the relay ended at once: the adapter did not start or died
            self.end()
            log = core.log_path("relay-" + id)
            raise AssertionError(f"the relay ended with {self.code}: {log.read_text() if log.exists() else (relay.registry(id) or {})}")
        threading.Thread(target=self.read, daemon=True).start()

    def run(self, kind, cwd, argv, load, model, mode):
        self.code = relay.serve_one(self.id, kind, cwd, argv, load, relay.STRIP.get(kind, ()), model=model, mode=mode)

    def read(self):
        try:
            for event in relay.watch(self.path):
                self.events.append(event)
        except Exception:  # the relay ended
            pass

    def state(self):
        return (relay.registry(self.id) or {}).get("state")

    def end(self):
        try:
            relay.ask(self.path, {"op": "end"})
        except Exception:
            pass
        self.thread.join(30)
        assert not self.thread.is_alive(), f"relay {self.id} did not end"


@pytest.fixture
def worktree(tmp_path):
    main = tmp_path / "main"
    main.mkdir()
    git("init", "-q", "-b", "main", cwd=main)
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=main)
    path = tmp_path / "work"
    git("worktree", "add", "-q", "-b", "live", str(path), cwd=main)
    for folder in (".pi", ".omp"):
        (path / folder / "extensions").mkdir(parents=True)
        (path / folder / "extensions" / "relay-env.ts").write_text(EXTENSION)
    return path


REPLAYED = ("agent_message_chunk", "user_message_chunk")
BAD_KEY = {"claude": "ANTHROPIC_API_KEY", "codex": "OPENAI_API_KEY"}  # the keys relay.STRIP removes
# Read at import, before conftest's sandbox points CODEX_HOME at a folder that does not exist: codex-acp then exits 1.
REAL_CODEX_HOME = os.path.abspath(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"))  # as in test_kinds_live.py


def run_kind(kind, worktree, monkeypatch):
    if shutil.which(relay.ADAPTERS[kind][0]) is None:
        pytest.skip(f"{relay.ADAPTERS[kind][0]} is not installed")
    if kind == "codex":  # the adapters' own login, as for Claude's ~/.claude (issue #601)
        monkeypatch.setenv("CODEX_HOME", REAL_CODEX_HOME)
    if kind in BAD_KEY:
        monkeypatch.setenv(BAD_KEY[kind], "bad")
    env_file = worktree / "relay-env.txt"
    assert not env_file.exists()
    first = Live("live1", kind, worktree)
    try:
        until(lambda: first.state() == "idle", "idle", 90)
        session = relay.registry("live1")["session"]
        assert isinstance(session, str) and session
        assert relay.ask(first.path, {"op": "send", "text": "Reply with the single word ready."}).get("ok")
        until(lambda: any(e["kind"] == "turn" for e in first.events), "the turn's end")
        events = list(first.events)
    finally:
        first.end()
    updates = [e["update"].get("sessionUpdate") for e in events if e["kind"] == "update"]
    assert "agent_message_chunk" in updates, events
    assert [e["stop"] for e in events if e["kind"] == "turn"][-1] == "end_turn", events
    notices = [e["text"] for e in events if e["kind"] == "notice" and "forge was tested with" in e["text"]]
    assert not notices, notices
    if kind in ("pi", "omp"):  # read before the second relay runs: only the first relay's agent can have written it
        assert env_file.read_text() == "live1"
    # a second relay loads the session and replays its history
    second = Live("live2", kind, worktree, load=session)
    try:
        until(lambda: second.state() == "idle", "idle after load", 90)
        assert relay.registry("live2")["session"] == session
        until(lambda: any(e["kind"] == "update" and e["update"].get("sessionUpdate") in REPLAYED for e in second.events),
              "the replayed history", 30)
    finally:
        second.end()


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_live_plan_login_adapters(kind, worktree, monkeypatch):
    run_kind(kind, worktree, monkeypatch)  # proves the turn ends with end_turn while a bad key is in the test's environment


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_live_pi_family_adapters_get_the_relay_id(kind, worktree, monkeypatch):
    run_kind(kind, worktree, monkeypatch)


def pi_model():
    """provider/model from the first two columns of the first line after pi --list-models' header."""
    lines = subprocess.run(["pi", "--list-models"], capture_output=True, text=True).stdout.splitlines()
    if len(lines) < 2:
        pytest.skip("pi --list-models prints no model")
    return "/".join(lines[1].split()[:2])


def model_notices(live):
    return [e["text"] for e in live.events if e["kind"] == "notice" and e["text"].startswith("model ")]


@pytest.mark.parametrize("kind,model", [("claude", "haiku"), ("codex", "gpt-6.2-sol"), ("omp", "openai-codex/gpt-6-luna"), ("pi", None)])
def test_the_model_is_set(kind, model, worktree, monkeypatch):
    if shutil.which(relay.ADAPTERS[kind][0]) is None:
        pytest.skip(f"{relay.ADAPTERS[kind][0]} is not installed")
    if kind == "codex":
        monkeypatch.setenv("CODEX_HOME", REAL_CODEX_HOME)
    if kind in BAD_KEY:
        monkeypatch.setenv(BAD_KEY[kind], "bad")
    live = Live("live1", kind, worktree, model=model or pi_model())
    try:
        until(lambda: live.state() == "idle", "idle", 90)
        assert not model_notices(live), live.events
    finally:
        live.end()


def test_claude_asks_with_its_question_tool(worktree):
    """At yolo too, a question of Claude is a request with its choices, and not plain text (#898)."""
    if shutil.which("claude-agent-acp") is None:
        pytest.skip("claude-agent-acp is not installed")
    live = Live("live1", "claude", worktree, model="haiku", mode="yolo")
    try:
        until(lambda: live.state() == "idle", "idle", 90)
        assert relay.ask(live.path, {"op": "send", "text": "Ask me with your question dialog tool: Red or Blue? Then reply with only my answer."}).get("ok")
        request = until(lambda: next((e for e in live.events if e["kind"] == "request"), None), "the question", 60)
        blue = next(i for i, o in enumerate(request["options"]) if o["name"].startswith("Blue"))
        assert relay.ask(live.path, {"op": "answer", "request": request["request"], "choice": blue}).get("ok")
        until(lambda: any(e["kind"] == "turn" for e in live.events), "the turn's end", 60)
        said = "".join(e["update"]["content"].get("text", "") for e in live.events
                       if e["kind"] == "update" and e["update"].get("sessionUpdate") == "agent_message_chunk")
        assert "Blue" in said, live.events
    finally:
        live.end()


def test_codex_asks_with_its_question_tool(worktree, monkeypatch):
    """A question of Codex is a request with its choices, stays open after its turn, and its answer starts a turn (#909)."""
    if shutil.which("codex-acp") is None:
        pytest.skip("codex-acp is not installed")
    monkeypatch.setenv("CODEX_HOME", REAL_CODEX_HOME)
    live = Live("live1", "codex", worktree)
    try:
        until(lambda: live.state() == "idle", "idle", 90)
        assert relay.ask(live.path, {"op": "send", "text": "Ask me with your tool request_user_input_async: Red or Blue? "
                                     "Then end your turn. When my answer comes, reply with only my answer."}).get("ok")
        request = until(lambda: next((e for e in live.events if e["kind"] == "request"), None), "the question", 60)
        until(lambda: any(e["kind"] == "turn" for e in live.events), "the turn's end", 60)
        assert live.state() == "blocked" and not [e for e in live.events if e["kind"] == "request-ended"]
        blue = next(i for i, o in enumerate(request["options"]) if o["name"].startswith("Blue"))
        assert relay.ask(live.path, {"op": "answer", "request": request["request"], "choice": blue}).get("ok")
        until(lambda: sum(e["kind"] == "turn" for e in live.events) == 2, "the end of the turn that the answer started", 60)
        until(lambda: live.state() == "idle", "idle", 10)
        said = "".join(e["update"]["content"].get("text", "") for e in live.events
                       if e["kind"] == "update" and e["update"].get("sessionUpdate") == "agent_message_chunk")
        assert said.rstrip().endswith("Blue"), live.events
    finally:
        live.end()


def test_a_model_claude_refuses_ends_the_relay(worktree, monkeypatch):
    if shutil.which("claude-agent-acp") is None:
        pytest.skip("claude-agent-acp is not installed")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "bad")
    live = Live("live1", "claude", worktree, model="no-such-model-x")
    try:
        until(lambda: live.state() == "gone", "gone", 90)
        why = relay.registry("live1")["why"]
        assert why.startswith("model no-such-model-x was not set:"), why
    finally:
        live.end()


def test_a_session_loaded_with_a_model_sets_it(worktree, monkeypatch):
    if shutil.which("claude-agent-acp") is None:
        pytest.skip("claude-agent-acp is not installed")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "bad")
    first = Live("live1", "claude", worktree, model="haiku")
    try:
        until(lambda: first.state() == "idle", "idle", 90)
        session = relay.registry("live1")["session"]
        assert relay.ask(first.path, {"op": "send", "text": "Reply with the single word ready."}).get("ok")  # an unused session is not saved
        until(lambda: any(e["kind"] == "turn" for e in first.events), "the turn's end")
    finally:
        first.end()
    second = Live("live2", "claude", worktree, load=session, model="haiku")
    try:
        until(lambda: second.state() == "idle", "idle after load", 90)
        assert not model_notices(second), second.events
    finally:
        second.end()
