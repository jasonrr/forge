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


def general():
    session = relay.Relay("assistant-general", "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope="general")
    session.turn, session.state = True, "working"
    return session


def propose(session, **args):
    return session.assistant_tool({"tool": "forge_propose_start", "args": args})


def offers(session):
    return [{k: v for k, v in e.items() if k not in ("n", "at")} for e in session.events if e["kind"].startswith("offer")]


def test_a_proposed_start_is_checked_and_starts_nothing(monkeypatch):
    configured(["runs"])
    session, shown = general(), []  # first: a relay reads its own start time with core.run
    monkeypatch.setattr(core, "run", lambda *a, **k: pytest.fail("ran a command"))
    for args, why in (
        ({"repo": "o/other", "brief": "Fix it"}, REPO),
        ({"brief": "Fix it"}, REPO),
        ({"repo": REPO, "brief": " \n "}, "brief"),
        ({"repo": REPO, "brief": 7}, "brief"),
        ({"repo": REPO, "brief": "x" * 4001}, "4000"),
        ({"repo": REPO, "brief": "\u202e" * 1000}, "4000"),  # each is six characters when shown
        ({"repo": REPO, "brief": "Fix it", "access": "root"}, "Sandboxed"),
        ({"repo": REPO, "brief": "#12\nand more"}, "alone"),
        ({"repo": REPO, "brief": "draft web-home\nand more"}, "alone"),
    ):
        answer = propose(session, **args)
        assert not answer["ok"] and why in answer["why"], args
    with monkeypatch.context() as patch:  # redaction is slow and holds up the relay, so a long text is refused before it
        patch.setattr(core, "display", lambda text, **_: shown.append(len(text)) or text)
        assert "4000" in propose(session, repo=REPO, brief="x" * 500_000)["why"]
        assert max(shown, default=0) <= 4000
    assert offers(session) == []
    assert not tool(CARD, "forge_propose_start", repo=REPO, brief="Fix it")["ok"]
    answer = propose(session, repo=REPO.upper(), brief=" Fix it\r\nIn Safari\u202e ", access="Sandboxed")
    assert answer["ok"] and "start" not in answer and "Nothing has started" in answer["note"]
    [offer] = offers(session)
    assert offer == {"kind": "offer", "offer": session.offer["offer"], "repo": REPO, "access": "Sandboxed",
                     "brief": "Fix it\nIn Safari\\u202e"}
    propose(session, repo=REPO, brief="#12")
    assert offers(session)[-1]["access"] is None
    configured([])
    assert "Settings" in propose(session, repo=REPO, brief="Fix it")["why"]


def test_a_stopped_turn_offers_no_start(monkeypatch):
    configured(["runs"])
    session, real = general(), assistant.tool

    def stopped(*args, **kwargs):
        session.cancellation = "stop"
        return real(*args, **kwargs)

    monkeypatch.setattr(assistant, "tool", stopped)
    assert not propose(session, repo=REPO, brief="Fix it")["ok"]
    assert offers(session) == [] and session.offer is None

    def next_turn(*args, **kwargs):
        session.turns, session.cancellation = session.turns + 1, None  # the stopped turn closed and the next message runs
        return real(*args, **kwargs)

    session.cancellation = None
    monkeypatch.setattr(assistant, "tool", next_turn)
    assert not propose(session, repo=REPO, brief="Fix it")["ok"]
    assert offers(session) == [] and session.offer is None


def test_an_offer_is_taken_once_and_a_refused_start_opens_it_again():
    configured(["runs"])
    session = general()
    propose(session, repo=REPO, brief="Fix it")
    token = session.offer["offer"]

    def step(how, offer=token):
        return session.handle({"op": "offer", "offer": offer, "how": how})["ok"]

    assert not step("started") and not step("taken", "1-9") and not step("nonsense") and not step(None)
    assert step("taken")
    assert not step("taken") and not step("declined")
    assert step("refused")
    assert offers(session)[-1] == offers(session)[0]
    assert step("taken") and step("started")
    assert not step("taken") and not step("refused")
    assert [e.get("how") for e in offers(session)] == [None, "taken", None, "taken", "started"]


def test_a_started_offer_keeps_the_address_of_what_started_and_no_other_end_does():
    configured(["runs"])
    session = general()
    propose(session, repo=REPO, brief="Fix it")
    token = session.offer["offer"]
    assert session.handle({"op": "offer", "offer": token, "how": "taken"})["ok"]
    assert session.handle({"op": "offer", "offer": token, "how": "started", "link": "/track?repo=r&path=p"})["ok"]
    assert offers(session)[-1] == {"kind": "offer-ended", "offer": token, "how": "started", "link": "/track?repo=r&path=p"}
    propose(session, repo=REPO, brief="Next")
    token = session.offer["offer"]
    assert session.handle({"op": "offer", "offer": token, "how": "declined", "link": "/x"})["ok"]
    assert offers(session)[-1] == {"kind": "offer-ended", "offer": token, "how": "declined"}


def session_offer(session, brief):
    return next(e["offer"] for e in offers(session) if e.get("brief") == brief)


def test_a_new_offer_replaces_the_open_one_and_the_end_closes_it(monkeypatch):
    configured(["runs"])
    session = general()
    monkeypatch.setattr(session, "save", lambda: None)
    propose(session, repo=REPO, brief="First")
    first = session.offer["offer"]
    propose(session, repo=REPO, brief="Second")
    assert offers(session)[1] == {"kind": "offer-ended", "offer": first, "how": "replaced"}
    assert not session.handle({"op": "offer", "offer": first, "how": "taken"})["ok"]
    second = session.offer["offer"]
    assert session.handle({"op": "offer", "offer": second, "how": "taken"})["ok"]
    propose(session, repo=REPO, brief="Third")
    third = session.offer["offer"]
    # the launch of the second goes on beside the new offer, and its real end still arrives
    assert session.handle({"op": "offer", "offer": second, "how": "started"})["ok"]
    assert offers(session)[-1] == {"kind": "offer-ended", "offer": second, "how": "started"}
    assert session.handle({"op": "offer", "offer": third, "how": "taken"})["ok"]
    propose(session, repo=REPO, brief="Fourth")
    assert session.handle({"op": "offer", "offer": third, "how": "refused"})["ok"]  # one open offer at a time: the new one stays
    assert offers(session)[-1] == {"kind": "offer-ended", "offer": third, "how": "replaced"}
    fourth = session.offer["offer"]
    assert session.handle({"op": "offer", "offer": fourth, "how": "taken"})["ok"]
    propose(session, repo=REPO, brief="Fifth")
    session.finish("the relay ended")
    assert [(e["offer"], e["how"]) for e in offers(session)[-2:]] == [(fourth, "lost"), (session_offer(session, "Fifth"), "ended")]
    assert session.offer is None and session.launching == {}


def test_two_starts_at_once_keep_their_own_outcomes():
    configured(["runs"])
    session = general()

    def step(offer, how):
        return session.handle({"op": "offer", "offer": offer, "how": how})["ok"]

    propose(session, repo=REPO, brief="First")
    first = session.offer["offer"]
    assert step(first, "taken")
    propose(session, repo=REPO, brief="Second")
    second = session.offer["offer"]
    assert step(second, "taken") and step(second, "refused")  # Home runs one start at a time
    assert not step(first, "taken")
    assert step(first, "started") and session.offer["offer"] == second
    assert [e["how"] for e in offers(session) if e["offer"] == first and "how" in e] == ["taken", "started"]
    assert step(second, "taken") and step(second, "started") and session.launching == {}


def test_an_open_offer_keeps_the_idle_assistant_up():
    configured(["runs"])
    session = general()
    propose(session, repo=REPO, brief="Fix it")
    session.turn, session.state = False, "idle"
    session.idle_at -= relay.ASSISTANT_IDLE
    assert not session.rested()
    assert session.handle({"op": "offer", "offer": session.offer["offer"], "how": "declined"})["ok"]
    assert not session.rested()  # the answer is activity
    session.idle_at -= relay.ASSISTANT_IDLE
    assert session.rested()
