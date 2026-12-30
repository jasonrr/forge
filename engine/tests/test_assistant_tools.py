import json
import socket
import threading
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


def test_forward_requires_approval_and_is_attempted_once(monkeypatch):

    calls = []

    def message(argv, **kwargs):
        assert argv[1] == "message"
        calls.append((argv[2], Path(argv[-1]).read_text()))
        raise core.CommandError("exit 1", stdout="Delivery could not be confirmed: look at the agent's terminal")

    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-general", "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope="general")
    session.turn = True
    monkeypatch.setattr(core, "run", message)
    request = {"tool": "forge_message", "args": {}}
    assert not session.assistant_tool(request)["ok"]
    monkeypatch.setattr(session, "call", lambda *args: True)
    assert session.start_turn(f"Tell {CARD}: Run the small suite.")
    assert not session.assistant_tool(request)["ok"]
    assert not calls
    assert session.assistant_tool({**request, "args": {"card": CARD, "message": "Run the small suite."}})["ok"]
    assert not calls
    session.assistant_tools = 1
    session.deliver_worker_message(next(iter(session.open.values()))["worker_message"])
    assert "could not be confirmed" in session.events[-1]["text"]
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
    retry = {"op": "retry-review", "failure": assistant_reviews.status(CARD)["failure"]}
    assert not session.handle(retry)["ok"]
    session.state = "idle"
    monkeypatch.setattr(session, "start_turn", lambda *args: True)
    monkeypatch.setattr(session, "refresh", lambda: None)
    assert session.op_send("Please retry the review.")["ok"]
    assert not seen and assistant_reviews.status(CARD)["state"] == "failed"
    assert not session.handle({**retry, "failure": "old"})["ok"]
    assert session.handle(retry)["ok"]
    assert not session.handle(retry)["ok"]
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


@pytest.mark.parametrize("ask", ["release", "waiting"])
def test_report_reads_records_again_for_each_question(capsys, ask):
    from muster import cli, release

    configured(["runs"])
    with (config.home() / "config.toml").open("a") as file:
        file.write('approver_login = "me"\napprover_id = 7\n')
    saved_run(design="D.md", plan="P.md", state={"name": "working"}, pipeline_state={"tasks": [
        {"n": 1, "state": "done", "rounds": 2, "p3": []}]}, launch={"secret": "private inbox"})
    saved_run(OTHER, title="another run")
    saved_run("t_abcdef03", repo="else/where", title="unrelated")
    core.save_json(runs.run_dir("t_abcdef04") / "run.json", None)
    decisions.create("build", CARD, head=HEAD, recommended="merge", review="Looks good", summary="Ready")
    change = dict(sha=HEAD, card="t_abcdef05", number=42, branch="production", state="held", deploy=None)
    request = decisions.create("question", change["card"], release=dict(
        ask=ask, repo=REPO, branch="production", sha=HEAD, changes=[dict(number=42, title="Ship", sha=HEAD),
        dict(number=None, title="Earlier", sha="a" * 40)]))
    record = dict(repo=REPO, branch="production", base="main", deploy=None, standing=request["id"], changes=[change], ci={HEAD: {"kind": "passed"}})
    if ask == "release":
        record["standing"] = None
        change.update(state="asked", request=request["id"])
    core.save_json(release.path(REPO), record)
    assert cli.standalone(["report", REPO]) == 0
    packet = json.loads(capsys.readouterr().out)
    assert packet["repository"] == REPO and packet["root"] == str(config.repos()[REPO][0].resolve())
    assert packet["gaps"] and all(word in str(packet) for word in ("Looks good", "D.md", "P.md", "2 fix rounds", "passed"))
    assert "private inbox" not in str(packet) and "unrelated" not in str(packet)
    assert cli.standalone(["report", "else/where"]) != 0
    scoped = tool(CARD, "forge_report")
    assert CARD in str(scoped) and OTHER not in str(scoped) and request["id"] not in str(scoped)
    assert not tool(CARD, "forge_report", repo=next(r for r in config.repos() if r != REPO))["ok"]
    assert not tool("general", "forge_report", repo="else/where")["ok"]

    def report():
        return tool("general", "forge_report", repo=REPO)

    before = report()
    assert request["id"] in str(before["runs"]) and "Earlier" in str(before["runs"])
    assert before["instructions"] == assistant.EXTENSION.with_name("report.md").read_text()
    assert "project" in str(before["gaps"])
    change.update(state="released")
    record["deploy"] = {"change_shas": [HEAD], "run": {"url": "https://example.com/deploy"}}
    core.save_json(release.path(REPO), record)
    after = report()
    assert request["id"] not in str(after) and "example.com/deploy" in str(after)
    assert "live" in str(after["runs"]) and "unknown" in str(after["runs"])
    assert decisions.load(request["id"])["status"] == "open"
    change.update(state="live", live_at=321)
    core.save_json(release.path(REPO), record)
    assert "321" in str(report()["runs"])
    configured([])
    assert "runs" not in report() and "local" not in report()


def test_report_installed_reader_and_project_boundary(monkeypatch):
    configured(["project"])
    saved_run()
    root = config.repos()[REPO][0]
    (root / "scripts").mkdir()
    (root / "scripts/report.py").write_text("raise SystemExit(1)")
    (root / "private").write_text("private bytes")
    core.run(["git", "-C", str(root), "-c", "user.name=test", "-c", "user.email=a@b",
              "commit", "--allow-empty", "-m", "Improve reports"])
    head = core.run(["git", "-C", str(root), "rev-parse", "HEAD"])
    for i in range(150):
        (root / ".git/refs/heads" / ("feature-" + str(i))).write_text(head)
    result = tool(CARD, "forge_report", path="/")
    assert "Improve reports" in result["local"]["output"] and len(result["local"]["output"]) <= 12000
    assert result["local"]["truncated"] and "private bytes" not in str(result) and "runs" not in result
    nested = root / "scripts"
    monkeypatch.setitem(config.settings, "repos", [f"{REPO}={nested}"])
    configured(["project", "runs"])
    partial = tool(CARD, "forge_report")
    assert CARD in str(partial["runs"]) and "local" not in partial and "Improve reports" not in str(partial)
    assert partial["gaps"]


@pytest.mark.parametrize("failure", [None, "{}", "broken"])
def test_report_partial_reader(monkeypatch, failure):
    configured(["runs", "project"])
    saved_run()
    original = core.run

    def run(argv, **kwargs):
        if "--recent" not in argv:
            return original(argv, **kwargs)
        if failure is None:
            raise core.CommandError("timed out")
        return failure

    monkeypatch.setattr(core, "run", run)
    result = tool(CARD, "forge_report")
    assert CARD in str(result["runs"]) and "local" not in result and result["gaps"]


def test_report_targeted_review(monkeypatch):
    configured(["github"])
    assert "forge_github" in str(tool("general", "forge_report", repo=REPO))

    def read(argv, **kwargs):
        assert "reviewDecision" in argv[-1] and "reviews" in argv[-1]
        return json.dumps({"headRefOid": HEAD, "reviewDecision": "APPROVED",
                           "reviews": [{"commit": {"oid": "a"*40}}, {"commit": {"oid": HEAD}}, {}]})

    monkeypatch.setattr(core, "run", read)
    answer = tool("general", "forge_github", kind="pr", number=42, repo=REPO)
    assert [r["on_head"] for r in json.loads(answer["output"])["reviews"]] == [False, True, None]


def test_report_keeps_active_work_ahead_of_recent_retirements():
    configured(["runs"])
    saved_run(state={"name": "working"})
    for i in range(30):
        saved_run(f"t_{i:08x}", kind="full-access", retired={"archived": True})
    packet = json.loads(tool("general", "forge_report", repo=REPO)["runs"]["output"])
    assert packet["runs"][0]["card"] == CARD
    assert packet["older_runs_omitted"] == 25 and len(packet["runs"]) == 6
    assert all(r["ended"] for r in packet["runs"][1:])


def test_report_large_release_keeps_identity_and_denies_moved_branch():
    from muster import release

    configured(["runs"])
    req = decisions.create("question", CARD, release=dict(
        ask="release", repo=REPO, branch="production", sha=HEAD,
        changes=[dict(title=f"Entry {n}", sha=f"{n:040x}") for n in range(150)]))
    record = dict(repo=REPO, branch="production", base="main", deploy=None, changes=[
        dict(card=CARD, sha=HEAD, state="asked", request=req["id"])])
    core.save_json(release.path(REPO), record)
    result = tool("general", "forge_report", repo=REPO)["runs"]
    assert result["truncated"] and "production" in result["output"] and HEAD in result["output"]
    record["branch"] = "staging"
    core.save_json(release.path(REPO), record)
    assert req["id"] not in str(tool("general", "forge_report", repo=REPO))


def test_report_uses_only_checks_saved_for_the_reviewed_head(monkeypatch):
    from muster import track

    configured(["runs"])
    saved_run()
    req = decisions.create("build", CARD, run={"repo": REPO, "kind": "full-access", "base": "main"},
                           actions=["merge"], recommended="merge", review="Looks good", head=HEAD)
    monkeypatch.setattr(track, "record_presence", lambda *_: pytest.fail("presence probe"))
    monkeypatch.setattr(core, "run", lambda *_a, **_kw: pytest.fail("refresh"))

    def report():
        return json.loads(tool("general", "forge_report", repo=REPO)["runs"]["output"])["requests"][0]

    decisions.reading(req, {"headRefOid": HEAD, "mergeStateStatus": "DIRTY", "statusCheckRollup": []})
    blocked = report()
    assert blocked["checks"]["verdict"] == "no" and "conflicts with main" in str(blocked)
    assert "recommended" not in blocked
    decisions.reading(req, {"headRefOid": HEAD, "mergeStateStatus": "CLEAN", "statusCheckRollup": []})
    assert report()["recommended"] == "merge"
    decisions.update(req["id"], head="a" * 40)
    stale = report()
    assert stale["checks"] == "unknown" and "recommended" not in stale and "passed" not in str(stale)


def test_report_prioritizes_release_and_active_work_over_long_reviews():
    from muster import release

    configured(["runs"])
    saved_run(title="Still working")
    for i in range(2):
        decisions.create("build", CARD, rid=f"{i:016x}", head=HEAD, review="Good. " * 1100, summary="Summary. " * 800)
    req = decisions.create("question", CARD, rid="f"*16, release=dict(
        ask="release", repo=REPO, branch="production", sha=HEAD, changes=[dict(title="Ready", sha=HEAD)]))
    core.save_json(release.path(REPO), dict(repo=REPO, branch="production", base="main", deploy=None, changes=[
        dict(card=CARD, sha=HEAD, state="asked", request=req["id"])]))
    result = tool("general", "forge_report", repo=REPO)["runs"]
    assert "Still working" in result["output"] and "production" in result["output"]
    packet = json.loads(result["output"])
    assert packet["requests"][0]["id"] == req["id"]
    assert packet["requests"][1]["review"].startswith("Good.") and packet["gaps"]


def test_report_respects_stop_cleanup_and_answered_questions():
    from muster import stopping

    configured(["runs"])
    saved_run()
    saved_run(OTHER)
    decisions.create("build", CARD, recommended="merge", head=HEAD)
    decisions.create("stop", CARD, rid=stopping.rid_of(CARD), status="executing")
    decisions.create("question", OTHER, questions=[{"text": "Proceed?"}], partial={"0": "Yes"})
    cleanup = decisions.create("cleanup", CARD)
    rows = json.loads(tool("general", "forge_report", repo=REPO)["runs"]["output"])["requests"]
    assert [r["id"] for r in rows] == [cleanup["id"]]


def test_report_cli_redacts_before_serializing_hidden_characters(capsys):
    from muster import cli

    configured(["runs"])
    with (config.home() / "config.toml").open("a") as file:
        file.write('approver_login = "me"\napprover_id = 7\n')
    saved_run(title="soft\u00adhyphen password=very-long-and-secret-value")
    assert cli.standalone(["report", REPO]) == 0
    title = json.loads(capsys.readouterr().out)["runs"][0]["title"]
    assert "soft" in title and "hyphen" in title and "secret-value" not in title


def test_report_shows_own_saved_block_even_while_state_is_working():
    configured(["runs"])
    block = {"kind": "needs_input", "text": "Choose which behavior to keep"}
    saved_run(state={"name": "working"}, blocked={**block, "extra": "private field"})
    saved_run(OTHER, blocked={"kind": "capability", "text": "other run"})
    packet = json.loads(tool(CARD, "forge_report")["runs"]["output"])
    assert packet["runs"][0]["blocked"] == block and "other run" not in str(packet)


def test_report_redacts_full_decision_before_shortening(capsys):
    from muster import cli

    configured(["runs"])
    with (config.home() / "config.toml").open("a") as file:
        file.write('approver_login = "me"\napprover_id = 7\n')
    saved_run()
    decisions.create("question", CARD, summary="x" * 574 + " password=very-long-and-secret-value")
    assert cli.standalone(["report", REPO]) == 0
    for packet in (capsys.readouterr().out, tool(CARD, "forge_report")["runs"]["output"]):
        assert "very-long" not in packet and "[redacted]" in packet


def test_report_limits_evidence_after_redaction():
    configured(["runs"])
    saved_run(title=" password=very-long-and-secret-value" * 350, branch="visible-after-redaction")
    answer = tool(CARD, "forge_report")["runs"]
    assert not answer["truncated"] and len(answer["output"]) <= 12000
    assert "very-long" not in answer["output"] and "visible-after-redaction" in answer["output"]


def test_run_message_is_proposed_before_delivery(monkeypatch):
    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.turn, session.state = True, "working"
    monkeypatch.setattr(core, "run", lambda *args, **kwargs: pytest.fail("message sent before approval"))
    answer = session.assistant_tool({"tool": "forge_message", "args": {"message": "Are you blocked?"}})
    assert answer["ok"]
    assert any(event["kind"] == "request" for event in session.events)


@pytest.mark.parametrize("cancel_first", [False, True])
def test_worker_permission_is_exact_and_consumed_once(monkeypatch, cancel_first):
    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.turn, session.state = True, "working"
    session.session = "native"
    calls = []
    entered, release, done = threading.Event(), threading.Event(), threading.Event()
    deliver = session.deliver_worker_message

    def deliver_and_signal(message):
        try:
            deliver(message)
        finally:
            done.set()

    def message(argv, **kwargs):
        calls.append((argv[2], Path(argv[-1]).read_text()))
        entered.set()
        assert release.wait(5)
        return "Accepted by the worker inbox."

    monkeypatch.setattr(core, "run", message)
    monkeypatch.setattr(session, "deliver_worker_message", deliver_and_signal)
    proposed = {"tool": "forge_message", "args": {"message": "Are you blocked?\nWhat’s left?"}}
    request = {"op": "answer", "allow": True}
    assert session.assistant_tool(proposed)["ok"]
    denied = next(iter(session.open))
    assert session.handle({**request, "request": denied, "allow": False})["ok"]
    assert not calls
    assert session.assistant_tool(proposed)["ok"]
    event = next(ev for ev in reversed(session.events) if ev["kind"] == "request")
    assert event["tool"]["title"] == proposed["args"]["message"]
    session.close_turn("end_turn")
    assert not session.handle({**request, "request": denied})["ok"]
    request["request"] = event["request"]
    updates = [
        {"method": "session/update", "params": {"update": {"sessionUpdate": "tool_call_update", "toolCallId": "other", "status": "completed"}}},
        {"method": "$/cancel_request", "params": {"requestId": "other"}},
    ]
    for update in reversed(updates) if cancel_first else updates:
        session.dispatch(update)
    assert session.handle(request)["ok"]
    try:
        assert entered.wait(5)
        assert not session.handle(request)["ok"]
        assert not session.handle({**request, "allow": False})["ok"]
        assert calls == [(CARD, event["tool"]["title"])]
    finally:
        release.set()
        assert done.wait(5)
    assert session.events[-1]["text"] == "Accepted by the worker inbox."


def test_worker_delivery_rechecks_access(monkeypatch):
    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.turn, session.state = True, "working"
    assert session.assistant_tool({"tool": "forge_message", "args": {"message": "Are you blocked?"}})["ok"]
    configured([])
    monkeypatch.setattr(core, "run", lambda *args, **kwargs: pytest.fail("message sent after access was revoked"))
    session.assistant_tools = 1
    session.deliver_worker_message(next(iter(session.open.values()))["worker_message"])
    assert "Runs access is off" in session.events[-1]["text"]


def test_a_worker_proposal_from_a_superseded_turn_is_discarded(monkeypatch):
    configured(["runs"])
    saved_run()
    session = relay.Relay("assistant-" + CARD, "pi", "/tmp", [], None, (), model="fixture/mock", assistant_scope=CARD)
    session.turn, session.state = True, "working"
    original = assistant.tool

    def tool_then_new_message(*args, **kwargs):
        answer = original(*args, **kwargs)
        assert session.handle({"op": "send", "text": "Use the run’s recorded status instead."})["ok"]
        return answer

    monkeypatch.setattr(assistant, "tool", tool_then_new_message)
    request = {"tool": "forge_message", "args": {"message": "Are you blocked?"}}
    assert not session.assistant_tool(request)["ok"]
    assert not session.open


def test_general_worker_approval_is_bound_to_the_selected_run(monkeypatch):
    configured(["runs"])
    saved_run()
    session = general()
    request = {"tool": "forge_message", "args": {"card": CARD, "message": "Check Safari"}}
    assert session.assistant_tool(request)["ok"]
    event = relay.slim(session.events[-1])
    assert event["card"] == CARD and event["repo"] == REPO
    sent = []
    done = threading.Event()
    monkeypatch.setattr(session, "deliver_worker_message", lambda payload: (sent.append(payload), done.set()))
    approve = {"op": "answer", "allow": True, "request": event["request"]}
    assert session.handle(approve)["ok"] and done.wait(3)
    assert not session.handle(approve)["ok"]
    assert sent == [{"card": CARD, "repo": REPO, "message": "Check Safari"}]


def test_start_in_run_scope_and_recheck_on_approval():
    configured(["runs"])
    saved_run()
    session = general()
    session.assistant_scope = CARD
    assert not propose(session, repo="out/of-scope", brief="Write a test")["ok"]
    assert propose(session, repo=REPO, brief="Write a test")["ok"]
    token = session.offer["offer"]
    assert session.handle({"op": "offer", "offer": token, "how": "taken"})["start"]["brief"] == "Write a test"
    session.assistant_review = {"head": HEAD}
    assert not propose(session, repo=REPO, brief="No")["ok"]


def test_approval_cli_forwards_only_person_actions(monkeypatch, capsys):
    from muster import cli

    configured(["runs"])
    calls = []
    start = {"offer": "1-1", "repo": REPO, "access": None, "brief": "#7"}
    monkeypatch.setattr(relay, "call", lambda request, **kw: calls.append(request) or {"ok": True, "start": start})
    assert cli.standalone(["relay", "offer", "assistant-general", "--offer", "1-1", "--how", "taken"]) == 0
    assert json.loads(capsys.readouterr().out) == start
    assert cli.standalone(["relay", "retry-review", "assistant-" + CARD, "--failure", "1234"]) == 0
    assert calls[-1] == {"op": "retry-review", "id": "assistant-" + CARD, "failure": "1234"}
    monkeypatch.setenv("MUSTER_RELAY", "1")
    assert cli.standalone(["relay", "retry-review", "assistant-" + CARD, "--failure", "1234"]) == 1
    assert len(calls) == 2


def issue_fixture(monkeypatch):
    configured(["runs", "github"])
    session = general()
    changes = []
    views = {i: {"id": i, "number": i, "title": f"Title {i}", "updated_at": "now",
                 "html_url": f"https://github.com/{REPO}/issues/{i}"} for i in range(1, 7)}

    def gh(argv, **kwargs):
        assert argv[0] == "gh"
        if argv[1] == "api":
            return json.dumps(views[int(argv[-1].split("/")[-1])])
        if argv[2] == "list":
            assert "--search" in argv
            return json.dumps([{"number": 1, "title": "Search result", "state": "OPEN",
                                "url": views[1]["html_url"] if argv[1] == "issue" else f"https://github.com/{REPO}/pull/1"}])
        changes.append(argv)
        return views[2]["html_url"]

    monkeypatch.setattr(core, "run", gh)
    return session, changes, views


def test_issue_approval_selection_and_replay(monkeypatch):
    session, writes, views = issue_fixture(monkeypatch)
    request = {"tool": "forge_issues", "args": {"repo": REPO, "changes": [
        {"action": "edit", "number": 1, "add_labels": ["agent-ready"], "add_assignees": ["js"]},
        {"action": "comment", "number": 2, "body": "Hello $(whoami)"},
        {"action": "close", "number": 3, "duplicate": 4}]}}
    assert session.assistant_tool(request)["ok"]
    event = relay.slim(session.events[-1])
    assert event["changes"][0]["warning"] and not writes
    token = event["request"]
    answer = {"op": "answer", "request": token, "allow": True}
    assert not session.handle(answer)["ok"]
    assert not session.handle(dict(answer, changes=[[0, []], [0, []]]))["ok"]
    assert not session.handle(dict(answer, changes=[[3, []]]))["ok"]
    views[3]["updated_at"] = "later"
    done = threading.Event()
    emit = session.emit

    def record(kind, **values):
        emit(kind, **values)
        if kind == "issue-results":
            done.set()

    monkeypatch.setattr(session, "emit", record)
    selected = dict(answer, changes=[[1, []], [2, []]])
    assert session.handle(selected)["ok"] and done.wait(5)
    assert not session.handle(selected)["ok"]
    assert len(writes) == 1 and writes[0][2] == "comment" and "Hello $(whoami)" in writes[0]
    results = session.events[-1]["results"]
    assert results[0]["ok"] and "changed" in results[1]["text"]
    assert session.assistant_tool(request)["ok"]
    assert session.handle({"op": "answer", "request": session.events[-1]["request"], "allow": False})["ok"]
    assert len(writes) == 1


@pytest.mark.parametrize("changes", [
    [{"action": "edit", "number": 1, "title": "New"}, {"action": "comment", "number": 1, "body": "Hi"}],
    [{"action": "close", "number": 1, "duplicate": 2}, {"action": "edit", "number": 2, "title": "New"}],
])
def test_issue_batch_rejects_overlapping_targets(monkeypatch, changes):
    _, writes, _ = issue_fixture(monkeypatch)
    result = tool("general", "forge_issues", repo=REPO, changes=changes)
    assert not result["ok"] and "separate approval" in str(result)
    assert not writes


@pytest.mark.parametrize(("field", "value"), [
    ("title", "Changed"), ("body", "Changed"), ("state", "closed"),
    ("state_reason", "completed"), ("labels", [{"name": "bug"}]),
    ("assignees", [{"login": "someone"}]),
])
def test_issue_same_timestamp_changes_are_rejected_after_image_validation(monkeypatch, field, value):
    from muster import pictures

    _, writes, views = issue_fixture(monkeypatch)
    row = tool("general", "forge_issues", repo=REPO, changes=[{"action": "edit", "number": 1, "title": "New"}])["issues"][0]
    def checked(images):
        views[1][field] = value
        return []
    monkeypatch.setattr(pictures, "checked", checked)
    result = assistant.tool("general", {"tool": "forge_issues", "args": {}}, instruction=(row, []))
    assert not result["ok"] and not writes


def test_issue_tools_search_related_and_recheck(monkeypatch):
    session, writes, views = issue_fixture(monkeypatch)
    saved_run(issue=1)
    assert "Search result" in tool("general", "forge_github", repo=REPO, kind="issue", query="Search")["output"]
    args = {"repo": REPO, "changes": [{"action": "create", "title": "Search", "body": "Evidence"}]}
    assert session.assistant_tool({"tool": "forge_issues", "args": args})["ok"]
    row = session.events[-1]["changes"][0]
    assert {r["kind"] for r in row["related"]} >= {"issue", "pr"}
    configured([])
    assert not assistant.tool("general", {"tool": "forge_issues", "args": {}}, instruction=(row, []))["ok"]
    configured(["github"])
    assert not assistant.tool("general", {"tool": "forge_issues", "args": args}, review={"head": HEAD})["ok"]
    assert not tool("general", "forge_issues", repo="other/repo", changes=args["changes"])["ok"]
    views[2]["pull_request"] = {}
    for bad in [{"action": "close", "number": 2}, {"action": "edit", "number": 1, "add_labels": ["other,agent-ready"]},
                {"action": "create", "title": "Unsafe", "images": ["/tmp/path"]}]:
        assert not tool("general", "forge_issues", repo=REPO, changes=[bad])["ok"]
    assert not writes


@pytest.mark.parametrize(("change", "expected"), [
    ({"action": "create", "title": "Test", "body": "Body", "add_assignees": ["@me"], "add_labels": ["bug"]},
     ["--assignee", "@me", "--label", "bug", "--body", "Body", "--title", "Test"]),
    ({"action": "edit", "number": 1, "remove_labels": ["old"], "remove_assignees": ["user"], "title": "-changed"},
     ["--remove-assignee", "user", "--remove-label", "old", "--title", "-changed"]),
    ({"action": "close", "number": 1, "duplicate": 2}, ["--duplicate-of", "2"]),
    ({"action": "reopen", "number": 1}, []),
])
def test_issue_approved_writes(monkeypatch, change, expected):
    session, writes, _ = issue_fixture(monkeypatch)
    row = tool("general", "forge_issues", repo=REPO, changes=[change])["issues"][0]
    assert not writes
    result = assistant.tool("general", {"tool": "forge_issues", "args": {}}, instruction=(row, []))
    assert result["ok"] and result["number"] == change.get("number", 2)
    args = ["gh", "issue", change["action"]]
    if "number" in change:
        args.append(str(change["number"]))
    assert writes == [args + ["--repo", "github.com/" + REPO] + expected]


def test_issue_partial_upload_no_retries(monkeypatch, tmp_path):
    session, writes, views = issue_fixture(monkeypatch)
    row = tool("general", "forge_issues", repo=REPO, changes=[{"action": "create", "title": "Test"}])["issues"][0]
    image = tmp_path / "shot.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")

    def partial(argv, **kwargs):
        writes.append(argv)
        raise core.CommandError("exit 1", stdout=views[2]["html_url"], stderr="Image not uploaded")

    monkeypatch.setattr(core, "run", partial)
    call = {"tool": "forge_issues", "args": {}}
    result = assistant.tool("general", call, instruction=(row, [str(image)]))
    assert not result["ok"] and result["number"] == 2 and "missing" in result["text"]
    assert writes[0][-2:] == ["--attach", str(image)]
    image.unlink()
    assert not assistant.tool("general", call, instruction=(row, [str(image)]))["ok"]
    assert len(writes) == 1


def test_issue_approval_never_publishes_after_label_change(monkeypatch):
    _, writes, _ = issue_fixture(monkeypatch)
    row = tool("general", "forge_issues", repo=REPO, changes=[{"action": "edit", "number": 1, "add_labels": ["go"]}])["issues"][0]
    with (config.home() / "config.toml").open("a") as f:
        f.write('label = "go"\n')
    result = assistant.tool("general", {"tool": "forge_issues", "args": {}}, instruction=(row, []))
    assert not result["ok"] and not writes


def test_issue_approval_cli_preserves_indices(monkeypatch):
    from muster import cli

    configured(["github"])
    calls = []
    monkeypatch.setattr(relay, "call", lambda request, **kw: calls.append(request) or {"ok": True})
    assert cli.standalone(["relay", "answer", "assistant-general", "--request", "9-1", "--allow", "--changes", "[[2,[]]]"]) == 0
    assert calls[-1]["changes"] == [[2, []]]


def test_related_work_includes_full_access_and_sandboxed_runs_in_scope(monkeypatch):
    from muster import track

    issue_fixture(monkeypatch)
    saved_run(kind="full-access", issue=1)
    saved_run(OTHER, issue=1, state={"name": "working"})
    monkeypatch.setattr(track, "deciding_session", lambda *args: {"state": "working"})
    change = {"action": "create", "title": "Search"}
    row = tool("general", "forge_issues", repo=REPO, changes=[change])["issues"][0]
    assert {r["card"] for r in row["related"] if r["kind"] == "run"} == {CARD, OTHER}
    row = tool(OTHER, "forge_issues", changes=[change])["issues"][0]
    assert {r["card"] for r in row["related"] if r["kind"] == "run"} == {OTHER}
