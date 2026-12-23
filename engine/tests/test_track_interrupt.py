"""track.interrupt_to and `muster interrupt`: Stop of a working Codex goes by its server (inspect, then interrupt with that turn); a Codex started by hand has no Stop; Claude, pi and omp stop by their inbox (tests/test_track_reply.py)."""
import os
import subprocess
import time

import pytest

from muster import agent_inbox, cli, config, core, decisions, runs, status, track
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import QUESTION, hook, saved

ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


class Server:
    """codex_server's inspect and interrupt for the Codex of the session. served: its server is the child of its live
    screen (agent_inbox.served); on_served runs once, at the first such check (a change while Stop reads the agent)."""

    def __init__(self):
        self.calls, self.served, self.state, self.answer, self.on_served = [], True, "busy", ("ok", {"ok": True}), None

    def inspect(self, address):
        return "ok", {"ok": True, "session": address["thread"], "state": self.state, "turn": "t-1", "waiting": None}

    def interrupt(self, address, turn):
        self.calls.append(("interrupt", address["thread"], turn))
        return self.answer

    def is_served(self, server):
        change, self.on_served = self.on_served, None
        if change:
            change()
        return self.served


@pytest.fixture
def card(standalone_home, machine, tree, monkeypatch):  # noqa: F811
    config.load_file()
    track.make(tree["wt"])
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


@pytest.fixture
def fake(monkeypatch, card):
    from muster import codex_server

    server = Server()
    monkeypatch.setattr(codex_server, "inspect", server.inspect)
    monkeypatch.setattr(codex_server, "interrupt", server.interrupt)
    monkeypatch.setattr(agent_inbox, "served", server.is_served)
    return server


def own_server():
    return {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": track.start_time(os.getpid())}


def working(monkeypatch, card, **extra):
    extra.setdefault("address", ADDRESS)
    extra.setdefault("agent", "codex")
    extra.setdefault("codex", own_server())
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", **extra)


def stop(card, *more):
    return cli.standalone(["interrupt", card["card"], *more])


def check(capsys, fake, code, line, code_got, calls=()):
    assert code_got == code and capsys.readouterr().out.strip() == line and fake.calls == list(calls)


STOPPED = [("interrupt", "s1", "t-1")]


def test_a_working_agent_is_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    check(capsys, fake, 0, "Stopped.", stop(card), STOPPED)


def test_a_quiet_agent_is_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    path = track.session_dir(card["card"]) / "s1.json"
    core.save_json(path, saved(card) | {"at": time.time() - track.QUIET - 60})
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "quiet"
    check(capsys, fake, 0, "Stopped.", stop(card), STOPPED)


def test_off_its_branch_the_row_and_the_chat_say_working_and_why_nothing_is_sent(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    track.git(card["cwd"], "checkout", "--detach")
    [row] = [r for r in status.snapshot()["runs"] if r["card"] == card["card"]]
    assert (row["state"], row["actor"], row["chat"]["state"]) == ("working", "session", "working")
    for told in (row, row["chat"]):
        assert told["reply"] is False and "detached HEAD" in told["reply_why"]
    assert row["chat"]["interrupt"] is False
    assert stop(card) == 1 and fake.calls == [] and "detached HEAD" in capsys.readouterr().out
    hook(monkeypatch, card, "ask", **QUESTION)
    [row] = [r for r in status.snapshot()["runs"] if r["card"] == card["card"]]
    assert row["state"] == "asking" and row["reply"] is False and "detached HEAD" in row["reply_why"]


NOT = "Not stopped: the agent is not working, has a dialog open, or Stop is not available for its terminal"


def test_a_waiting_agent_is_not_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    hook(monkeypatch, card, "stop")
    check(capsys, fake, 1, NOT, stop(card))


def test_an_asking_agent_is_not_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    hook(monkeypatch, card, "ask", **QUESTION)
    assert saved(card)["state"] == "asking"
    check(capsys, fake, 1, NOT, stop(card))


def test_an_open_request_is_not_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    decisions.create("permission", card["card"], questions=[], choices=[])
    check(capsys, fake, 1, NOT, stop(card))


def test_a_chat_stop_goes_to_its_own_session_when_a_newer_one_is_live(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    working(monkeypatch, card, session_id="s2", address={**ADDRESS, "pane": "t2"})
    check(capsys, fake, 0, "Stopped.", stop(card, "--session", "s1"), STOPPED)


def test_a_stop_of_a_chat_that_moved_on_sends_nothing(card, fake, monkeypatch, capsys):
    working(monkeypatch, card, session_id="old", agent="codex")
    working(monkeypatch, card, session_id="new", agent="codex")  # the next agent in the same terminal
    line = "Not stopped: this chat is of another session of the agent. Load the page again."
    check(capsys, fake, 1, line, stop(card, "--session", "old"))


def test_an_agent_cannot_stop_a_turn(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    for name in ("MUSTER_RELAY", "MUSTER_PANE"):
        monkeypatch.setenv(name, "abc")
        check(capsys, fake, 1, "Not stopped: an agent cannot stop a turn for the person", stop(card))
        monkeypatch.delenv(name)
    check(capsys, fake, 0, "Stopped.", stop(card), STOPPED)


def test_another_session_is_not_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    line = "Not stopped: this chat is of another session of the agent. Load the page again."
    check(capsys, fake, 1, line, stop(card, "--session", "other"))
    check(capsys, fake, 0, "Stopped.", stop(card, "--session", "s1"), STOPPED)


def test_no_run(standalone_home, monkeypatch, capsys):
    server = Server()
    check(capsys, server, 1, "Not stopped: this is not a Full access run", cli.standalone(["interrupt", "t_nope"]))


def test_a_gone_agent(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.served = False
    check(capsys, fake, 1, track.NO_INBOX, stop(card))


def test_an_exited_agent_is_gone(card, fake, monkeypatch, capsys):
    exited = subprocess.Popen(["true"])  # noqa: S603, S607
    exited.wait()
    working(monkeypatch, card, pid=exited.pid)
    check(capsys, fake, 1, "Not stopped: the agent's session is gone", stop(card))


def test_an_agent_whose_server_says_idle(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.state = "idle"
    check(capsys, fake, 1, "Not stopped: the agent is not working", stop(card))


def test_a_blocked_agent(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.answer = ("refused", "a permission request waits")
    check(capsys, fake, 1, "Not stopped: a permission request waits", stop(card), STOPPED)


def test_a_failed_stop_is_unconfirmed(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.answer = ("uncertain", "no answer")
    check(capsys, fake, 1, "Stop could not be confirmed: look at the agent's terminal", stop(card), STOPPED)


def test_stop_rechecks_branch_after_reading_the_terminal(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.on_served = lambda: track.git(card["cwd"], "checkout", "--detach")
    assert stop(card) == 1 and fake.calls == []
    assert "detached HEAD" in capsys.readouterr().out
    assert track.interrupt_to(runs.load(card["card"]), time.time()) is None


def test_native_move_during_interrupt_selection_sends_nothing(card, fake, monkeypatch):
    owner = {"pid": 123, "started": "start"}
    address = {"multiplexer": "orca", "pane": "pane"}
    path = track.binding_path("orca", "pane")
    core.save_json(path, {"owner": owner, "card": card["card"], "track": card["cwd"], "at": 1})
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    track.hooked(card, "prompt", {"session_id": "s1", "agent": "codex", "address": address, "codex": own_server(),
                                  "native_track": True, "native_reporter": 123})
    fake.on_served = lambda: core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})
    assert stop(card) == 1
    assert fake.calls == []


def test_a_codex_started_by_hand_is_not_stopped_and_says_why(card, fake, monkeypatch, capsys):
    working(monkeypatch, card, codex=None)  # no server address: hooked saves none
    assert "codex" not in saved(card)
    check(capsys, fake, 1, "Not stopped: " + agent_inbox.NO_SERVER, stop(card))
    assert track.interrupt_to(runs.load(card["card"]), time.time()) is None


def test_a_session_with_no_agent_kind_is_not_stopped_and_says_why(card, fake, monkeypatch, capsys):
    working(monkeypatch, card, agent=None, codex=None)
    check(capsys, fake, 1, track.NO_INBOX, stop(card))
