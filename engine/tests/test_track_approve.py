"""track.approve_of and `muster approve`: Home answers a Codex approval through the agent's own server, by the exact command the hook named (stage 3b). A Codex started by hand has no server and no Approve."""
import os
import time

import pytest

from muster import agent_inbox, cli, config, core, runs, status, track
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import hook

ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


@pytest.fixture
def card(standalone_home, machine, tree):  # noqa: F811 - the home first, so the record lands in it
    config.load_file()
    track.make(tree["wt"])
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


def snap(card):
    [run] = [r for r in status.snapshot()["runs"] if r["card"] == card["card"]]
    return run


class Server:
    """codex_server's inspect, approve and follow_up for the Codex of the session. on_inspect runs once, at the first
    inspect (a change while approve reads the agent)."""

    def __init__(self):
        self.calls, self.served, self.waiting, self.on_inspect = [], True, "approval", None
        self.answer, self.follow = ("ok", {"ok": True}), ("ok", {"ok": True, "queued": True})

    def inspect(self, address):
        change, self.on_inspect = self.on_inspect, None
        if change:
            change()
        return "ok", {"ok": True, "session": address["thread"], "state": "busy", "turn": "t-1", "waiting": self.waiting}

    def approve(self, address, approval_id, command, answer, origin):
        self.calls.append(("approve", address["thread"], approval_id, command, answer, origin))
        return self.answer

    def follow_up(self, address, text, origin):
        self.calls.append(("follow_up", address["thread"], text, origin))
        return self.follow


@pytest.fixture
def server(monkeypatch, card):
    from muster import codex_server

    made = Server()
    for name in ("inspect", "approve", "follow_up"):
        monkeypatch.setattr(codex_server, name, getattr(made, name))
    monkeypatch.setattr(agent_inbox, "served", lambda address: made.served)
    return made


def own_server():
    return {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": track.start_time(os.getpid())}


def asks(monkeypatch, card, command="touch x", agent="codex", **extra):
    extra.setdefault("codex", own_server())
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent=agent, address=ADDRESS, **extra)
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent=agent,
         tool_input={"command": command, "description": "why"}, address=ADDRESS, **extra)


def of(card):
    return track.approve_of(runs.load(card["card"]), time.time())


def test_a_codex_approval_with_its_server_can_be_answered(card, server, monkeypatch):
    asks(monkeypatch, card)
    ask = of(card)["ask"]
    assert ask["text"] == "Bash: touch x" and isinstance(ask["sha"], str) and ask["sha"]
    assert ask["command"] == "touch x"
    run = snap(card)
    assert run["approve"] == {"text": "Bash: touch x", "id": ask["sha"]} and run["reply"] is False
    assert list(run)[-5:] == ["chat", "approve", "reply", "problems", "worktree_own"]


def test_the_exact_command_stays_out_of_status(card, server, monkeypatch):
    command = "curl -H 'Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789' x"
    asks(monkeypatch, card, command=command)
    assert of(card)["ask"]["command"] == command
    assert command not in str(status.snapshot()) and "abcdefghijklmnopqrstuvwxyz0123456789" not in str(status.snapshot())


def test_no_approval_no_answer(card, server, monkeypatch):
    assert of(card) is None and snap(card)["approve"] is None      # no session at all
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent="codex", address=ADDRESS)
    assert of(card) is None                                        # working
    hook(monkeypatch, card, "stop", agent="codex", address=ADDRESS)
    assert of(card) is None and snap(card)["approve"] is None      # waiting


def test_only_codex(card, server, monkeypatch):
    asks(monkeypatch, card, agent="claude")
    assert of(card) is None


def test_a_codex_started_by_hand_has_no_approve(card, server, monkeypatch, capsys):
    asks(monkeypatch, card, codex=None)
    assert of(card) is None and snap(card)["approve"] is None
    assert "Answer in terminal" in snap(card)["text"] and "Bash: touch x" in snap(card)["text"]
    assert tap(card, "--allow") == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: " + agent_inbox.NO_SERVER


def test_long_command_shows_redacted_tail_and_delivers_exactly(card, server, monkeypatch, capsys):
    from tests.test_track_sessions import saved

    prefix = "echo " + "a" * 310
    secret = "abcdefghijklmnopqrstuvwxyz0123456789"
    command = prefix + "\ncurl -H 'Authorization: Bearer " + secret + "' x\necho visible-tail"
    asks(monkeypatch, card, command=command)
    old = snap(card)["approve"]["id"]
    assert "visible-tail" in snap(card)["approve"]["text"]
    assert secret not in str(status.snapshot()) and command not in str(status.snapshot())
    assert len(saved(card)["ask"]["text"]) == 300
    asks(monkeypatch, card, command=command + " changed")
    assert tap(card, "--allow", expect=old) == 1 and server.calls == []
    assert "another command" in capsys.readouterr().out
    assert tap(card, "--allow") == 0
    assert server.calls == [("approve", "s1", None, command + " changed", "allow", "human")]
    assert saved(card)["ask"] is None



def test_missing_tool_cannot_be_approved(card, server, monkeypatch):
    from tests.test_track_sessions import saved

    asks(monkeypatch, card)
    session = saved(card)
    del session["ask"]["tool"]
    core.save_json(track.session_dir(card["card"]) / "s1.json", session)
    assert of(card) is None and snap(card)["approve"] is None
    assert "Answer in terminal" in snap(card)["text"]
    assert tap(card, "--allow") == 1 and server.calls == []

def test_two_commands_have_two_ids(card, server, monkeypatch):
    asks(monkeypatch, card, command="touch x")
    first = snap(card)["approve"]["id"]
    asks(monkeypatch, card, command="touch y")
    assert snap(card)["approve"] == {"text": "Bash: touch y", "id": of(card)["ask"]["sha"]} and snap(card)["approve"]["id"] != first


def test_the_tools_own_end_closes_it(card, server, monkeypatch):
    asks(monkeypatch, card)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", agent="codex",
         tool_input={"command": "touch x"}, address=ADDRESS)
    assert of(card) is None


def tap(card, *flags, expect=None):
    expect = expect if expect is not None else ((of(card) or {}).get("ask") or {}).get("sha") or "none"
    return cli.standalone(["approve", card["card"], "--expect", expect, *flags])


ALLOW = ("approve", "s1", None, "touch x", "allow", "human")
DENY = ("approve", "s1", None, "touch x", "deny", "human")


@pytest.fixture(autouse=True)
def no_agent(monkeypatch):
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    monkeypatch.setattr(time, "sleep", lambda s: None)


def test_allow_goes_to_the_server(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--allow") == 0 and server.calls == [ALLOW]
    assert capsys.readouterr().out.strip() == "Allowed."


def test_deny_goes_to_the_server(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--deny") == 0 and server.calls == [DENY]
    assert capsys.readouterr().out.strip() == "Denied."


@pytest.mark.parametrize("flag", ["--deny", "--allow"])
def test_an_answer_that_reached_the_server_ends_the_question(card, server, monkeypatch, flag):
    """#855: no hook comes for a declined command, and an allowed one reports only when it ends. The answer itself ends
    the question: the session works again, and the event log gets the line that ends the wait."""
    from muster import progress
    from tests.test_track_sessions import logged, saved

    asks(monkeypatch, card)
    assert tap(card, flag) == 0
    assert saved(card)["state"] == "working" and saved(card)["ask"] is None and of(card) is None
    assert snap(card)["run_state"] == "working"
    assert [line["event"] for line in logged(card)] == ["prompt", "ask", "answer"]
    assert progress.history(card["card"], time.time() + 900, full_access=True)["waiting"][-2:] == [0, 0]
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", agent="codex",
         tool_input={"command": "ls"}, address=ADDRESS)  # the agent goes on: its next tool is logged again
    assert [line["event"] for line in logged(card)][-1] == "tool"


@pytest.mark.parametrize("flag", ["--deny", "--allow"])
def test_an_answer_ends_only_its_own_ask(card, server, monkeypatch, flag):
    """#865: the server took the answer and the agent asked for the same command again before the answer was recorded."""
    from muster import codex_server
    from tests.test_track_sessions import logged, saved

    asks(monkeypatch, card)
    first = of(card)["ask_opened"]
    take = server.approve

    def approve(*args, **kw):
        got = take(*args, **kw)
        asks(monkeypatch, card)
        return got

    monkeypatch.setattr(codex_server, "approve", approve)
    assert tap(card, flag) == 0
    assert saved(card)["state"] == "asking" and of(card)["ask_opened"] > first
    assert "answer" not in [line["event"] for line in logged(card)]


def test_an_answer_the_server_refused_leaves_the_question_open(card, server, monkeypatch):
    from tests.test_track_sessions import logged, saved

    asks(monkeypatch, card)
    server.answer = ("refused", "no approval waits")
    assert tap(card, "--deny") == 1
    assert saved(card)["state"] == "asking" and [line["event"] for line in logged(card)] == ["prompt", "ask"]


def test_a_deny_reason_is_the_persons_message(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--deny", "--message", "use y") == 0
    assert server.calls == [DENY, ("follow_up", "s1", "use y", "human")]
    assert capsys.readouterr().out.strip() == "Denied. The reason was sent to the agent."


def test_a_reason_that_never_gets_in(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    server.follow = ("uncertain", "no answer")
    assert tap(card, "--deny", "--message", "no") == 1
    assert server.calls == [DENY, ("follow_up", "s1", "no", "human")]
    assert capsys.readouterr().out.strip() == "Denied. The reason was not sent: use Reply"


@pytest.mark.parametrize("answer, line", [
    (("refused", "no live agent at this inbox"), "Not sent: the agent's session is gone. Answer in terminal"),
    (("refused", "no approval waits"), "Not sent: the agent has no approval open that Home can answer"),
    (("refused", "not the pending approval"),
     "Not sent: the agent asks for another command now. Look again before you answer"),
    (("refused", "more than one approval matches"),
     "Not sent: more than one approval asks for this command. Answer in terminal"),
    (("uncertain", "no answer"), "Delivery could not be confirmed: look at the agent's terminal"),
])
def test_what_the_server_answers_is_said(card, server, monkeypatch, capsys, answer, line):
    asks(monkeypatch, card)
    server.answer = answer
    assert tap(card, "--allow") == 1 and server.calls == [ALLOW]
    assert capsys.readouterr().out.strip() == line
    from tests.test_track_sessions import saved
    assert saved(card)["state"] == "asking"


def test_an_approval_the_server_does_not_hold_is_not_answered(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    server.waiting = None
    assert tap(card, "--allow") == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent has no approval open that Home can answer"


def test_a_message_with_allow_is_refused(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--allow", "--message", "hi") == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: a message goes only with --deny. Nothing was sent"


def test_a_dollar_inside_the_command(card, server, monkeypatch):
    command = "awk '{print $ 1}' a.txt"
    asks(monkeypatch, card, command=command)
    assert tap(card, "--allow") == 0 and server.calls == [("approve", "s1", None, command, "allow", "human")]


def test_a_tap_for_a_command_the_agent_no_longer_asks(card, server, monkeypatch, capsys):
    asks(monkeypatch, card, command="touch x")
    old = of(card)["ask"]["sha"]                      # what a page drawn now would send back
    asks(monkeypatch, card, command="rm -rf y")       # the agent asks for another command; the page is still open
    assert tap(card, "--allow", expect=old) == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent asks for another command now. Look again before you answer"


def test_the_session_is_gone(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    server.served = False
    assert tap(card, "--allow") == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent's session is gone. Answer in terminal"


def test_refusals(card, server, monkeypatch, capsys):
    assert tap(card, "--allow") == 1
    assert capsys.readouterr().out.strip() == "Not sent: the agent has no approval open that Home can answer"
    assert cli.standalone(["approve", "t_nope", "--expect", "x", "--allow"]) == 1
    assert capsys.readouterr().out.strip() == "Not sent: this is not a Full access run"
    asks(monkeypatch, card)
    monkeypatch.setenv("MUSTER_RELAY", "abc")
    assert tap(card, "--allow") == 1 and server.calls == []
    assert capsys.readouterr().out.startswith("Not sent: an agent cannot approve a command")
    monkeypatch.delenv("MUSTER_RELAY")
    server.answer = ("uncertain", "no answer")
    assert tap(card, "--allow") == 1
    assert capsys.readouterr().out.strip() == "Delivery could not be confirmed: look at the agent's terminal"


def test_allow_or_deny_is_required(card, server):
    with pytest.raises(SystemExit):
        tap(card)
    with pytest.raises(SystemExit):
        tap(card, "--allow", "--deny")
    with pytest.raises(SystemExit):
        cli.standalone(["approve", card["card"], "--allow"])   # no --expect


def test_a_stale_approval_sends_no_answer_for_an_unavailable_run(card, server, tree, monkeypatch):
    asks(monkeypatch, card)
    sha = of(card)["ask"]["sha"]
    tree["wt"].rename(tree["wt"].with_name("moved"))
    assert cli.standalone(["approve", card["card"], "--expect", sha, "--allow"]) == 1
    assert server.calls == []


def test_approval_rechecks_branch_after_inspect(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    server.on_inspect = lambda: track.git(card["cwd"], "checkout", "-b", "feat/other")
    assert tap(card, "--allow") == 1 and server.calls == []
    assert "feat/other" in capsys.readouterr().out
    assert of(card) is None


def test_native_move_during_approval_sends_nothing(card, server, monkeypatch):
    owner = {"pid": 123, "started": "start"}
    address = {"multiplexer": "herdr", "pane": "pane"}
    path = track.binding_path("herdr", "pane")
    core.save_json(path, {"owner": owner, "card": card["card"], "track": card["cwd"], "at": 1})
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    payload = {"session_id": "s1", "agent": "codex", "address": address, "native_track": True, "codex": own_server(),
               "native_reporter": 123, "at": time.time(), "hook_event_name": "PermissionRequest",
               "tool_name": "Bash", "tool_input": {"command": "touch x"}}
    track.hooked(card, "ask", payload)
    expect = of(card)["ask"]["sha"]
    server.on_inspect = lambda: core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})
    assert tap(card, "--allow", expect=expect) == 1
    assert server.calls == []
