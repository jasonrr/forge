"""Opt-in isolated messaging capability observations."""
import json
import os
import secrets
import shutil
import signal
import subprocess

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("MESSAGING_LIVE") != "1", reason="Set MESSAGING_LIVE=1 for real harness probes")


def test_pi_caller_capture(tmp_path, request):
    request.addfinalizer(lambda: remove_scratch(tmp_path))
    exe = shutil.which("pi")
    if not exe or not os.environ.get("OPENAI_API_KEY"):
        pytest.skip("pi CLI and existing OpenAI API key required")
    home, store, repo = (tmp_path / name for name in ("home", "store", "repo"))
    for folder in (home, store, repo):
        folder.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
    selectors = {"HC_TERMINAL_ID", "HERDR_ENV", "MUSTER_RELAY", "ORCA_TERMINAL_HANDLE", "TMUX", "TMUX_PANE",
                 "PI_PROFILE", "PI_CONFIG_DIR", "PI_CODING_AGENT_DIR", "PI_CODING_AGENT_SESSION_DIR"}
    env = {k: v for k, v in os.environ.items() if k not in selectors}
    env.update(HOME=str(home), PI_CODING_AGENT_DIR=str(store))
    want = {"slug": "probe-" + secrets.token_hex(8), "outcome": "done"}
    prompt = "Reply with exactly this JSON object, no other text or tool usage: " + json.dumps(want, separators=(",", ":"))
    argv = [exe, "--provider", "openai", "--model", "gpt-4o-mini", "--no-tools", "--no-extensions", "--no-skills",
            "--no-context-files", "--no-mcp", "--offline", "-p", prompt]
    proc = subprocess.Popen(argv, cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        try:
            out, _ = proc.communicate(timeout=150)
        except subprocess.TimeoutExpired:
            pytest.fail("Pi caller capture timed out", pytrace=False)
        try:
            match = json.loads(out) == want
        except ValueError:
            match = False
    finally:
        stop_group(proc)
    print(f"pi caller capture: slug={want['slug']} exit={proc.returncode} exact_json={match}")
    assert proc.returncode == 0 and match, "Caller did not retain the exact expected structured result"


def remove_scratch(path):
    shutil.rmtree(path, ignore_errors=True)
    assert not path.exists(), "Scratch cleanup failed"


def stop_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)


@pytest.fixture
def codex_scratch(tmp_path, request):
    from tests.live_helpers import stage_credentials

    exe = shutil.which("codex")
    auth = os.path.expanduser("~/.codex/auth.json")
    if not exe or not os.path.isfile(auth):
        pytest.skip("codex CLI and existing Codex auth.json required")
    home = tmp_path / "home"
    request.addfinalizer(lambda: remove_scratch(home))
    store = home / ".codex"
    store.mkdir(parents=True, mode=0o700)
    stage_credentials(shutil.copyfile, auth, store / "auth.json")
    (store / "auth.json").chmod(0o600)
    selectors = {"HC_TERMINAL_ID", "HERDR_ENV", "MUSTER_RELAY", "ORCA_TERMINAL_HANDLE", "TMUX", "TMUX_PANE"}
    env = {k: v for k, v in os.environ.items() if k not in selectors}
    env.update(HOME=str(home), CODEX_HOME=str(store))
    yield exe, home, env


def test_codex_caller_capture(codex_scratch):
    exe, home, env = codex_scratch
    want = {"slug": "probe-" + secrets.token_hex(8), "outcome": "done"}
    prompt = "Return exactly this JSON object, with no other text: " + json.dumps(want, separators=(",", ":"))
    output = home / "result.json"
    argv = [exe, "exec", "--model", "gpt-6.3-astra", "--sandbox", "read-only", "--skip-git-repo-check",
            "--no-subagents", "--output-last-message", str(output), prompt]
    proc = subprocess.Popen(argv, cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        try:
            proc.wait(timeout=150)
        except subprocess.TimeoutExpired:
            pytest.fail("Codex caller capture timed out", pytrace=False)
    finally:
        stop_group(proc)
    try:
        match = json.loads(output.read_text()) == want
    except (OSError, ValueError):
        match = False
    print(f"codex caller capture: slug={want['slug']} exit={proc.returncode} exact_json={match}")
    assert proc.returncode == 0 and match, "Caller did not retain the exact expected structured result"


def test_codex_app_server_control(codex_scratch):
    import queue
    import threading
    import time

    exe, home, env = codex_scratch
    proc = subprocess.Popen([exe, "app-server", "--listen", "stdio://"], cwd=home, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, start_new_session=True)
    messages = queue.Queue()
    def reader():
        for line in proc.stdout:
            messages.put(line)
    threading.Thread(target=reader, daemon=True).start()
    def send(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
    pending = []
    def wait(predicate, *, buffer_events=False):
        deadline = time.monotonic() + 150
        while True:
            try:
                message = json.loads(messages.get(timeout=max(0, deadline - time.monotonic())))
            except queue.Empty:
                pytest.fail("Timed out waiting for app-server", pytrace=False)
            assert not ("method" in message and "id" in message), "Server requested client interaction"
            if predicate(message):
                return message
            if buffer_events and "method" in message:
                pending.append(message)
    def request(number, method, params):
        send({"id": number, "method": method, "params": params})
        response = wait(lambda row: row.get("id") == number, buffer_events=True)
        assert "error" not in response, f"App-server rejected {method}"
        return response["result"]
    try:
        request(1, "initialize", {"clientInfo": {"name": "scratch-control", "version": "1"}})
        send({"method": "initialized", "params": {}})
        started = request(2, "thread/start", {"cwd": str(home)})
        assert started["model"] == "gpt-6.3-astra", "Unexpected default model"
        thread = started["thread"]["id"]
        for number in (3, 4):
            slug = "probe-" + secrets.token_hex(8)
            expected = "ACK-" + slug
            turn = request(number, "turn/start", {"threadId": thread, "input": [
                {"type": "text", "text": "Reply with exactly " + expected, "text_elements": []}
            ]})["turn"]["id"]
            replies = []
            def completed(row):
                params = row.get("params", {})
                item = params.get("item", {})
                if row.get("method") in {"turn/started", "turn/completed", "item/started", "item/completed"}:
                    assert params.get("threadId") == thread, "Event belongs to another thread"
                    assert params.get("turnId", params.get("turn", {}).get("id")) == turn, "Event belongs to another turn"
                if row.get("method") == "item/completed" and item.get("type") == "agentMessage":
                    replies.append(item.get("text"))
                return row.get("method") == "turn/completed" and params.get("turn", {}).get("id") == turn
            finished = next((event for event in pending if completed(event)), None)
            pending.clear()
            result = (finished or wait(completed))["params"]
            assert result.get("threadId") == thread and result["turn"]["status"] == "completed"
            assert replies == [expected], "Expected one exact assistant response"
            print(f"codex controller turn: slug={slug} completed=True exact_reply=True")
    finally:
        stop_group(proc)
