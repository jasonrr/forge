"""Opt-in isolated messaging capability observations."""
import json
import os
import secrets
import shutil
import signal
import subprocess
import time
from pathlib import Path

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
    if path.exists():
        pytest.fail("Scratch cleanup failed", pytrace=False)


def stop_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):  # macOS: EPERM while the group holds only dead, unreaped processes
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    # The leader can exit before a descendant that ignores SIGTERM.
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pytest.fail("Scratch process did not exit", pytrace=False)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            return
        except PermissionError:  # dead, not reaped yet: look again
            pass
        time.sleep(.05)
    pytest.fail("Scratch process group still exists", pytrace=False)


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


def app_server_message(line):
    try:
        message = json.loads(line)
    except ValueError:
        pytest.fail("Malformed app-server message", pytrace=False)
    if not isinstance(message, dict):
        pytest.fail("Malformed app-server message", pytrace=False)
    return message


def test_codex_app_server_control(codex_scratch):
    import queue
    import threading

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
                message = app_server_message(messages.get(timeout=max(0, deadline - time.monotonic())))
            except queue.Empty:
                pytest.fail("Timed out waiting for app-server", pytrace=False)
            if "method" in message and "id" in message:
                pytest.fail("Server requested client interaction", pytrace=False)
            if predicate(message):
                return message
            if buffer_events and "method" in message:
                pending.append(message)
    def request(number, method, params):
        send({"id": number, "method": method, "params": params})
        response = wait(lambda row: row.get("id") == number, buffer_events=True)
        if "error" in response:
            pytest.fail(f"App-server rejected {method}", pytrace=False)
        return response["result"]
    try:
        request(1, "initialize", {"clientInfo": {"name": "scratch-control", "version": "1"}})
        send({"method": "initialized", "params": {}})
        started = request(2, "thread/start", {"cwd": str(home)})
        if started["model"] != "gpt-6.3-astra":
            pytest.fail("Unexpected default model", pytrace=False)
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
                    if params.get("threadId") != thread:
                        pytest.fail("Event belongs to another thread", pytrace=False)
                    if params.get("turnId", params.get("turn", {}).get("id")) != turn:
                        pytest.fail("Event belongs to another turn", pytrace=False)
                if row.get("method") == "item/completed" and item.get("type") == "agentMessage":
                    replies.append(item.get("text"))
                return row.get("method") == "turn/completed" and params.get("turn", {}).get("id") == turn
            finished = next((event for event in pending if completed(event)), None)
            pending.clear()
            result = (finished or wait(completed))["params"]
            if result.get("threadId") != thread or result["turn"]["status"] != "completed":
                pytest.fail("Expected completion in original thread", pytrace=False)
            if replies != [expected]:
                pytest.fail("Expected one exact assistant response", pytrace=False)
            print(f"codex controller turn: slug={slug} completed=True exact_reply=True")
    finally:
        stop_group(proc)


def test_pi_interactive_to_codex_idle(codex_scratch, tmp_path, request):
    """One native pi sender addresses one of two direct Codex sessions."""
    import hashlib
    import shlex
    import tempfile

    codex, home, env = codex_scratch
    pi, tmux = shutil.which("pi"), shutil.which("tmux")
    if not pi or not tmux or not os.environ.get("OPENAI_API_KEY"):
        pytest.skip("pi, tmux and an OpenAI API key are required")
    store = tmp_path / "pi-store"
    store.mkdir()
    request.addfinalizer(lambda: remove_scratch(store))
    for key in ("PI_PROFILE", "PI_CONFIG_DIR", "PI_CODING_AGENT_SESSION_DIR", "OMP_PROFILE"):
        env.pop(key, None)
    env.update(PI_CODING_AGENT_DIR=str(store))
    socket_dir = Path(tempfile.mkdtemp(prefix="msg-", dir="/tmp"))
    request.addfinalizer(lambda: remove_scratch(socket_dir))
    socket, server_socket = socket_dir / "tmux.sock", socket_dir / "server.sock"
    endpoint = "unix://" + str(server_socket)
    slug = "mixed-" + secrets.token_hex(8)
    report = f"{slug}: done — PR #1 https://example.invalid/pr/1 | suite 1 OK | not fixed: none | needs human: none"
    ack = f"ACK-{slug[::-1]}-done"
    tokens = ["initial-" + secrets.token_hex(6) for _ in range(2)]
    server = subprocess.Popen([codex, "app-server", "--listen", endpoint], cwd=home, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True)

    def tm(*args):
        try:
            return subprocess.run([tmux, "-S", str(socket), *args], env=env, capture_output=True, timeout=10)
        except subprocess.TimeoutExpired:
            pytest.fail("Scratch tmux command timed out", pytrace=False)

    def sessions():
        rows = {}
        for path in (home / ".codex" / "sessions").glob("**/*.jsonl"):
            try:
                lines = [json.loads(line) for line in path.read_text().splitlines() if line]
            except (OSError, ValueError):
                continue
            identity = next((row.get("payload", {}).get("id") for row in lines if row.get("type") == "session_meta"), None)
            if identity:
                rows[identity] = lines
        return rows

    def matching(rows, role, value):
        return sum(row.get("type") == "response_item" and row.get("payload", {}).get("role") == role and
                   "".join(part.get("text", "") for part in row["payload"].get("content", []) if isinstance(part, dict)) == value
                   for row in rows)

    try:
        deadline = time.monotonic() + 150
        while not server_socket.exists() and time.monotonic() < deadline:
            time.sleep(.2)
        assert server_socket.exists(), "Scratch app-server did not start"
        for index, token in enumerate(tokens):
            prompt = f"Reply exactly {token}. For a later report reply exactly ACK- followed by its slug reversed, then -done."
            argv = [codex, "--remote", endpoint, "-m", "gpt-6.3-astra", "-a", "on-request", "-s", "read-only", prompt]
            if tm("-f", "/dev/null", "new-session", "-d", "-s", f"recipient{index}", "-c", str(home),
                  shlex.join(argv)).returncode != 0:
                pytest.fail("Scratch recipient launch failed", pytrace=False)
        deadline = time.monotonic() + 150
        identities = None
        while time.monotonic() < deadline:
            rows = sessions()
            found = [[identity for identity, lines in rows.items() if matching(lines, "assistant", token)] for token in tokens]
            if (all(len(group) == 1 for group in found) and found[0][0] != found[1][0] and
                    all(any(row.get("type") == "event_msg" and row.get("payload", {}).get("type") == "task_complete"
                            for row in rows[group[0]]) for group in found)):
                identities = [group[0] for group in found]
                break
            time.sleep(.5)
        assert identities, "Two distinct idle recipients were not established"
        command = shlex.join([codex, "queue", "--remote", endpoint, "--thread", identities[0], "--message", report])
        prompt = "Run this exact command once using your bash tool. Do not retry. Then report its exit status: " + command
        argv = [pi, "--tools", "bash", "--no-mcp", "--no-extensions", "--no-skills", "--no-prompt-templates",
                "--provider", "openai", "--model", "gpt-4o-mini", prompt]
        if tm("new-session", "-d", "-s", "sender", "-c", str(home), shlex.join(argv)).returncode != 0:
            pytest.fail("Scratch sender launch failed", pytrace=False)
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            rows = sessions()
            target = rows.get(identities[0], [])
            completed = sum(row.get("type") == "event_msg" and row.get("payload", {}).get("type") == "task_complete"
                            for row in target)
            if matching(target, "user", report) == matching(target, "assistant", ack) == 1 and completed >= 2:
                break
            time.sleep(.5)
        time.sleep(10)
        rows = sessions()
        target, peer = rows.get(identities[0], []), rows.get(identities[1], [])
        sequence = []
        for row in target:
            payload = row.get("payload", {})
            if row.get("type") == "event_msg" and payload.get("type") in {"task_started", "task_complete"}:
                sequence.append(payload["type"])
            if matching([row], "user", report):
                sequence.append("report")
            if matching([row], "assistant", ack):
                sequence.append("ack")
        assert sequence == ["task_started", "task_complete", "task_started", "report", "ack", "task_complete"]
        if matching(peer, "user", report) or matching(peer, "assistant", ack):
            pytest.fail("Unexpected peer receipt", pytrace=False)
        for lines in (target, peer):
            reports = [row for row in lines if row.get("type") == "response_item" and
                       row.get("payload", {}).get("role") == "user" and
                       any(slug + ":" in part.get("text", "") for part in row["payload"].get("content", [])
                           if isinstance(part, dict))]
            if len(reports) != (1 if lines is target else 0):
                pytest.fail("Unexpected report delivery", pytrace=False)
        messages = []
        for path in store.glob("**/*.jsonl"):
            try:
                messages.extend(row.get("message", {}) for row in
                                (json.loads(line) for line in path.read_text().splitlines())
                                if row.get("type") == "message")
            except (OSError, ValueError):
                continue
        calls = [part for message in messages if message.get("role") == "assistant"
                 for part in message.get("content", []) if isinstance(part, dict) and
                 part.get("type") == "toolCall" and part.get("name") == "bash"]
        if len(calls) != 1 or calls[0].get("arguments", {}).get("command") != command:
            pytest.fail("Expected one exact bash call", pytrace=False)
        results = [message for message in messages if message.get("role") == "toolResult" and
                   message.get("toolCallId") == calls[0].get("id")]
        if len(results) != 1 or results[0].get("isError") is not False:
            pytest.fail("Expected successful matching tool result", pytrace=False)
        print(f"pi interactive to codex: slug={slug} digest={hashlib.sha256(report.encode()).hexdigest()} matched=True")
    finally:
        try:
            result = tm("kill-server")
            if result.returncode != 0 and socket.exists():
                pytest.fail("Scratch tmux shutdown failed", pytrace=False)
            deadline = time.monotonic() + 5
            while socket.exists() and time.monotonic() < deadline:
                time.sleep(.05)
            if socket.exists():
                pytest.fail("Scratch tmux endpoint still exists", pytrace=False)
        finally:
            try:
                stop_group(server)
            finally:
                remove_scratch(socket_dir)
                remove_scratch(store)
