"""track.interrupt_to and `muster interrupt`: Stop presses the stop key only of a working agent with no dialog open.
The agent is Codex, whose Stop is a key; Claude, pi and omp stop by their inbox (tests/test_track_reply.py)."""
import subprocess
import time

import pytest

from muster import chat, cli, config, core, decisions, multiplexers, runs, track
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import QUESTION, hook, saved

ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


class Fake:
    def __init__(self):
        self.calls, self.alive, self.raises, self.status = [], True, None, "working"

    def agent(self, pane):
        return {"pane": pane, "agent_status": self.status} if self.alive else None

    def interrupt(self, pane):
        self.calls.append(("interrupt", pane))
        if self.raises:
            raise self.raises


class Bare(Fake):
    interrupt = None


@pytest.fixture
def card(standalone_home, machine, tree, monkeypatch):  # noqa: F811
    config.load_file()
    track.make(tree["wt"])
    monkeypatch.setattr(chat, "INTERRUPT", frozenset({("herdr-core", "codex")}))
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


@pytest.fixture
def fake(monkeypatch, card):
    mux = Fake()
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    return mux


def working(monkeypatch, card, **extra):
    extra.setdefault("address", ADDRESS)
    extra.setdefault("agent", "codex")
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", **extra)


def stop(card, *more):
    return cli.standalone(["interrupt", card["card"], *more])


def check(capsys, fake, code, line, code_got, calls=()):
    assert code_got == code and capsys.readouterr().out.strip() == line and fake.calls == list(calls)


def test_a_working_agent_is_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    check(capsys, fake, 0, "Stopped.", stop(card), [("interrupt", "t1")])


def test_a_quiet_agent_is_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    path = track.session_dir(card["card"]) / "s1.json"
    core.save_json(path, saved(card) | {"at": time.time() - track.QUIET - 60})
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "quiet"
    check(capsys, fake, 0, "Stopped.", stop(card), [("interrupt", "t1")])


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


def test_a_pair_outside_the_gate_is_not_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card, address={"multiplexer": "orca", "pane": "t1"})  # the gate has herdr-core only
    check(capsys, fake, 1, NOT, stop(card))


def test_a_multiplexer_without_interrupt_is_not_stopped(card, monkeypatch, capsys):
    mux = Bare()
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    working(monkeypatch, card)
    check(capsys, mux, 1, NOT, stop(card))


def test_a_chat_stop_goes_to_its_own_session_when_a_newer_one_is_live(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    working(monkeypatch, card, session_id="s2", address={**ADDRESS, "pane": "t2"})
    check(capsys, fake, 0, "Stopped.", stop(card, "--session", "s1"), [("interrupt", "t1")])


def test_a_stop_of_a_chat_that_moved_on_presses_nothing(card, fake, monkeypatch, capsys):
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
    check(capsys, fake, 0, "Stopped.", stop(card), [("interrupt", "t1")])


def test_another_session_is_not_stopped(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    line = "Not stopped: this chat is of another session of the agent. Load the page again."
    check(capsys, fake, 1, line, stop(card, "--session", "other"))
    check(capsys, fake, 0, "Stopped.", stop(card, "--session", "s1"), [("interrupt", "t1")])


def test_no_run(standalone_home, monkeypatch, capsys):
    mux = Fake()
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    check(capsys, mux, 1, "Not stopped: this is not a Full access run", cli.standalone(["interrupt", "t_nope"]))


def test_a_gone_agent(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.alive = False
    check(capsys, fake, 1, "Not stopped: the agent's session is gone", stop(card))


def test_an_exited_agent_is_gone(card, fake, monkeypatch, capsys):
    exited = subprocess.Popen(["true"])  # noqa: S603, S607
    exited.wait()
    working(monkeypatch, card, pid=exited.pid)
    check(capsys, fake, 1, "Not stopped: the agent's session is gone", stop(card))


def test_an_agent_that_the_multiplexer_sees_idle(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.status = "idle"
    check(capsys, fake, 1, "Not stopped: the agent is not working", stop(card))


def test_a_blocked_agent(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.status = "blocked"
    check(capsys, fake, 1, "Not stopped: a dialog is open in the agent's terminal", stop(card))


def test_a_dialog_that_opens_at_the_key(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.raises = multiplexers.Blocked("dialog")
    check(capsys, fake, 1, "Not stopped: a dialog is open in the agent's terminal", stop(card), [("interrupt", "t1")])


def test_a_failed_stop_is_unconfirmed(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    fake.raises = core.CommandError("no effect")
    check(capsys, fake, 1, "Stop could not be confirmed: look at the agent's terminal", stop(card), [("interrupt", "t1")])


def test_stop_rechecks_branch_after_reading_the_terminal(card, fake, monkeypatch, capsys):
    working(monkeypatch, card)
    agent = fake.agent

    def switched(pane):
        track.git(card["cwd"], "checkout", "--detach")
        return agent(pane)

    monkeypatch.setattr(fake, "agent", switched)
    assert stop(card) == 1 and fake.calls == []
    assert "detached HEAD" in capsys.readouterr().out
    assert track.interrupt_to(runs.load(card["card"]), time.time()) is None


def test_native_move_during_interrupt_selection_presses_nothing(card, fake, monkeypatch):
    owner = {"pid": 123, "started": "start"}
    address = {"multiplexer": "orca", "pane": "pane"}
    path = track.binding_path("orca", "pane")
    core.save_json(path, {"owner": owner, "card": card["card"], "track": card["cwd"], "at": 1})
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    track.hooked(card, "prompt", {"session_id": "s1", "agent": "codex", "address": address,
                                  "native_track": True, "native_reporter": 123})
    monkeypatch.setattr(chat, "INTERRUPT", frozenset({("orca", "codex")}))
    def moved(pane):
        core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})
        return {"pane": pane, "agent_status": "working"}
    monkeypatch.setattr(fake, "agent", moved)
    assert stop(card) == 1
    assert fake.calls == []
