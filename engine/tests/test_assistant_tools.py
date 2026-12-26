import json
import socket
from pathlib import Path

import pytest

from muster import assistant, config, core, decisions, relay, runs


def configured(access):
    binary, agent, _ = assistant.paths("general")
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.touch()
    binary.chmod(0o700)
    agent.mkdir(mode=0o700, exist_ok=True)
    (config.home() / "config.toml").write_text(
        'assistant_enabled = true\nassistant_model = "fixture/mock"\n'
        f'assistant_access = {json.dumps(access)}\nrepos = {json.dumps(config.settings["repos"])}\n'
    )


CARD, OTHER = "t_abcdef01", "t_abcdef02"
REPO = "Radical-Candor-LLC/radicalcandorai"
PR = f"https://github.com/{REPO}/pull/42"
HEAD = "b" * 40


def saved_run(card=CARD, **extra):
    core.save_json(runs.run_dir(card) / "run.json",
                   {"card": card, "repo": REPO, "branch": "feat/example", "base": "main", "title": "Example", **extra})


def tool(scope, name, **args):
    return assistant.tool(scope, {"tool": name, "args": args})


def test_revoked_tools_and_run_isolation(monkeypatch):
    configured(["runs"])
    saved_run(launch={"secret": "private inbox path"})
    saved_run(OTHER)
    answer = tool(CARD, "forge_runs")
    assert answer["ok"]
    assert CARD in str(answer) and OTHER not in str(answer) and "private inbox path" not in str(answer)
    assert not tool(CARD, "forge_runs", card=OTHER)["ok"]
    assert not tool("general", "shell", command="cat ~/.gitconfig")["ok"]
    assert not tool("general", "forge_github", repo=REPO, number=42, kind="issue")["ok"]
    configured([])
    assert "Settings" in tool(CARD, "forge_runs")["why"]


def test_forward_requires_current_human_instruction_and_is_attempted_once(monkeypatch):
    from muster.assistant_tools import instruction

    calls = []

    def message(argv, **kwargs):
        assert argv[1] == "message"
        calls.append((argv[2], Path(argv[-1]).read_text()))
        raise core.CommandError("exit 1", stdout="Delivery could not be confirmed: look at the agent's terminal")

    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.turn = True
    monkeypatch.setattr(core, "run", message)
    request = {"tool": "forge_message", "args": {}}
    assert not session.assistant_tool(request)["ok"]
    for directive in ("Tell the worker: Run the small suite.", "Please tell the worker to Run the small suite.",
                      "Can you tell the worker to Run the small suite."):
        assert instruction(CARD, directive) == (CARD, "Run the small suite.")
    session.assistant_instruction = instruction(CARD, "Tell the worker: Run the small suite.")
    first = session.assistant_tool(request)
    assert first["delivery"] == "uncertain"
    assert not session.assistant_tool(request)["ok"]
    assert calls == [(CARD, "Run the small suite.")]


def test_an_assistant_with_a_running_tool_is_not_idle(monkeypatch):
    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.turn, session.state = True, "idle"
    end = {"op": "end", "idle": True}
    # the person stopped the turn, and the tool still runs
    monkeypatch.setattr(assistant, "tool", lambda *args, **kwargs: session.handle(end))
    assert session.assistant_tool({"tool": "forge_tests", "args": {}}) == relay.no("not idle")
    assert session.handle(end) == {"ok": True}


def test_review_rechecks_head_and_cycle_under_run_lock(monkeypatch, tmp_path):
    from muster import assistant_reviews, launcher, progress

    configured(["runs", "github"])
    saved_run(review_due={"head": HEAD, "cycle": 3})
    path = tmp_path / "recommend.json"
    target = {"pr": PR, "head": HEAD, "cycle": 3}
    core.save_json(path, {"card": CARD, "target": target, "recommendation": {
        "choice": "merge", "review": "Reviewed", "summary": "Merge triggers: CI. After merge: none.",
        "activation": "none: docs only",
    }})
    progress.touch(CARD, "launched")
    progress.touch(CARD, "review", PR)
    monkeypatch.setattr(assistant_reviews, "due_row", lambda card: {"kind": "build", "run_card": card})
    live = {"url": PR, "headRefOid": HEAD, "state": "OPEN", "headRefName": "feat/example", "baseRefName": "main"}
    monkeypatch.setattr(decisions, "view", lambda *args, **kwargs: live)
    calls = []

    def recommend(args):
        assert launcher.holds(runs.run_dir(CARD))
        assert args.head == HEAD and args.pr == PR
        calls.append(Path(args.activation).read_text())
        print("recommendation")
        return 0

    monkeypatch.setattr(decisions, "recommend", recommend)
    assert assistant_reviews.record(path) == 0
    live["headRefOid"] = "c" * 40
    assert assistant_reviews.record(path) == 1
    live["headRefOid"] = HEAD
    saved_run(review_due={"head": HEAD, "cycle": 4})
    assert assistant_reviews.record(path) == 1
    assert calls == ["none: docs only"]


def test_sweep_resumes_gone_reviews_but_skips_busy_and_failed(monkeypatch):
    from muster import assistant_reviews, inbox

    configured(["runs", "github"])
    saved_run()
    saved_run(OTHER)
    target = {"pr": PR, "head": HEAD, "cycle": 1}
    monkeypatch.setattr(inbox, "reviews", lambda: [
        {"kind": "build", "run_card": CARD}, {"kind": "design-needed", "run_card": OTHER}])
    monkeypatch.setattr(assistant_reviews, "target", lambda *_, **kw: target)
    state = {"state": "working"}
    sent = []
    monkeypatch.setattr(assistant, "info", lambda _, **kw: {"ok": True, "access": ["runs", "github"], **state})
    monkeypatch.setattr(assistant, "open_chat", lambda scope: {"ok": True, "id": "assistant-" + scope})
    monkeypatch.setattr(relay, "ask", lambda path, req: (sent.append(req), state.update(state="working")) and {"ok": True})
    assistant_reviews.sweep()
    assert sent == []
    state.update(state="gone")
    assistant_reviews.sweep()
    assistant_reviews.sweep()
    assert len(sent) == 1 and sent[0]["review"] == target
    assistant_reviews.failed(CARD, target, "The review failed.")
    state.update(state="idle")
    assistant_reviews.sweep()
    assert len(sent) == 1
    target = {**target, "head": "c" * 40}
    assistant_reviews.sweep()
    assert len(sent) == 2


def test_tests_use_committed_snapshot_and_return_bounded_output(monkeypatch):
    from muster import assistant_tools, sandbox

    configured(["tests"])
    clone = config.repos()[REPO][0]
    (clone / "content").write_text("committed")
    core.run(["git", "add", "content"], cwd=clone)
    core.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "fixture"], cwd=clone)
    (clone / "content").write_text("dirty")
    (clone / "secret").write_text("untracked")
    dirs = []

    def run(command, cwd, contract, directory, name):
        dirs.append(directory)
        assert (cwd / "content").read_text() == "committed"
        assert not (cwd / ".git").exists() and not (cwd / "secret").exists()
        assert str(clone.resolve()) in contract["hidden"]
        assert not contract["network"]
        return "a" * (2 * assistant_tools.OUTPUT)

    monkeypatch.setattr(sandbox, "run", run)
    assert not tool("general", "forge_tests", repo="outside/private", command="true")["ok"]
    answer = tool("general", "forge_tests", repo=REPO, command="true")
    assert answer["ok"] and len(answer["output"]) <= assistant_tools.OUTPUT
    assert dirs and not dirs[0].exists()
    assert (clone / "content").read_text() == "dirty"


def test_public_web_rejects_private_addresses_before_http(monkeypatch):
    configured(["web"])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
    ])
    monkeypatch.setattr(socket, "create_connection", lambda *_: pytest.fail("private address connected"))
    assert not tool("general", "forge_web", url="https://fixture.example/")["ok"]
    assert not tool("general", "forge_web", url="file:///private")["ok"]


def test_retry_is_explicit_and_only_clears_the_same_run_failure(monkeypatch):
    from muster import assistant_reviews

    configured(["runs", "github"])
    saved_run()
    saved_run(OTHER)
    for card in (CARD, OTHER):
        assistant_reviews.failed(card, {"pr": PR, "head": HEAD, "cycle": 1}, "Review interrupted.")
    seen = []
    monkeypatch.setattr(assistant_reviews, "due_row", lambda card: {"kind": "build", "run_card": card})
    monkeypatch.setattr(relay, "call", lambda request: seen.append(request) or {"ok": True})
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.state = "working"
    with session.lock:
        assert not session.op_send("Retry review")["ok"]
        assert assistant_reviews.status(CARD)["state"] == "failed"
        session.state = "idle"
        assert session.op_send("Please retry the review.")["ok"]
    assert seen == [{"op": "assistant_reviews"}]
    assert assistant_reviews.status(CARD)["state"] == "waiting"
    assert assistant_reviews.status(OTHER)["state"] == "failed"
    assert "Retry requested" not in str(seen)


def test_browser_serves_only_committed_assets_through_its_proxy(monkeypatch):
    import http.client

    from muster import assistant_tools

    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", 0))
        except PermissionError:
            pytest.skip("the sandbox refused a loopback port")
    configured(["browser"])
    clone = config.repos()[REPO][0]
    (clone / "index.html").write_text('<script src="/src/main.js"></script>')
    (clone / "src").mkdir()
    (clone / "src" / "main.js").write_text('document.body.append("browser-marker")')
    (clone / "secret").write_text("untracked")
    core.run(["git", "add", "index.html", "src"], cwd=clone)
    core.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "fixture"], cwd=clone)
    native = core.run
    monkeypatch.setattr(assistant_tools.shutil, "which", lambda name: "/bin/sh")

    def render(argv, **kwargs):
        if "--dump-dom" not in argv:
            return native(argv, **kwargs)
        proxy = next(arg for arg in argv if arg.startswith("--proxy-server")).rsplit(":", 1)[1]
        address = argv[-1].removesuffix("/index.html")
        port = int(proxy)
        assert "--no-sandbox" not in argv
        assert any(arg.startswith("--user-data-dir=") for arg in argv)
        for url, want in ((address + "/index.html", 200), (address + "/src/main.js", 200),
                          ("http://localhost/private", 403), (address + "/../secret", 404)):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                connection.request("GET", url)
                answer = connection.getresponse()
                assert answer.status == want
                if url.endswith("main.js"):
                    assert b"browser-marker" in answer.read()
            finally:
                connection.close()
        return "<html><body>browser-marker</body></html>"

    monkeypatch.setattr(core, "run", render)
    assert not tool("general", "forge_browser", url="https://example.com/")["ok"]
    assert not tool("general", "forge_browser", repo=REPO, path="../secret.html")["ok"]
    answer = tool("general", "forge_browser", repo=REPO, path="index.html")
    assert not answer["ok"] and "browser-marker" in answer.get("output", "") and "/secret" in str(answer), answer
