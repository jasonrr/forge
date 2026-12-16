"""track.approve_of and the `approve` key of `muster status`: when a key can answer a Codex approval dialog."""
import time

import pytest

from muster import config, multiplexers, runs, status, track
from tests.test_runs import board, clone  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import hook

ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


@pytest.fixture
def card(standalone_home, board, tree):  # noqa: F811 - the home first, so the record lands in it
    config.load_file()
    track.make(tree["wt"])
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


def snap(card):
    [run] = [r for r in status.snapshot()["runs"] if r["card"] == card["card"]]
    return run


class Mux:
    """A multiplexer that can read a screen and press a key."""
    def __init__(self):
        self.shown, self.pressed, self.prompts, self.raises, self.blocked, self.alive = "", [], [], None, 0, True

    def agent(self, pane):
        return {"pane": pane, "agent_status": "blocked"} if self.alive else None

    def screen(self, pane):
        return self.shown

    def press(self, pane, key):
        if self.raises:
            raise self.raises
        self.pressed.append((pane, key))

    def prompt(self, pane, text):
        if self.blocked:
            self.blocked -= 1
            raise multiplexers.Blocked("dialog")
        self.prompts.append((pane, text))


@pytest.fixture
def mux(monkeypatch, card):
    m = Mux()
    monkeypatch.setattr(multiplexers, "get", lambda name: m)
    return m


def asks(monkeypatch, card, command="touch x", agent="codex", **extra):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent=agent, address=ADDRESS, **extra)
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent=agent,
         tool_input={"command": command, "description": "why"}, address=ADDRESS, **extra)


def of(card):
    return track.approve_of(runs.load(card["card"]), time.time())


def test_a_codex_approval_with_a_terminal_can_be_answered(card, mux, monkeypatch):
    asks(monkeypatch, card)
    ask = of(card)["ask"]
    assert ask["text"] == "Bash: touch x" and isinstance(ask["sha"], str) and ask["sha"]
    run = snap(card)
    assert run["approve"] == {"text": "Bash: touch x", "id": ask["sha"]} and run["reply"] is False
    assert list(run)[-4:] == ["approve", "reply", "problems", "worktree_own"]


def test_no_approval_no_key(card, mux, monkeypatch):
    assert of(card) is None and snap(card)["approve"] is None      # no session at all
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent="codex", address=ADDRESS)
    assert of(card) is None                                        # working
    hook(monkeypatch, card, "stop", agent="codex", address=ADDRESS)
    assert of(card) is None and snap(card)["approve"] is None      # waiting


def test_only_codex(card, mux, monkeypatch):
    asks(monkeypatch, card, agent="claude")
    assert of(card) is None


def test_a_session_with_no_terminal_address(card, mux, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent="codex",
         tool_input={"command": "touch x"})
    assert of(card) is None


def test_a_multiplexer_that_cannot_press(card, monkeypatch):
    class NoPress:
        def screen(self, pane):
            return ""
    monkeypatch.setattr(multiplexers, "get", lambda name: NoPress())
    asks(monkeypatch, card)
    assert of(card) is None and snap(card)["approve"] is None


def test_an_unknown_multiplexer_name(card, monkeypatch):
    asks(monkeypatch, card)

    def boom(name):
        raise config.ConfigError("no such multiplexer")
    monkeypatch.setattr(multiplexers, "get", boom)
    assert of(card) is None


def test_a_command_too_long_to_show_whole(card, mux, monkeypatch):
    asks(monkeypatch, card, command="echo " + "a" * 400)   # the ask's text is cut at 300 characters
    assert of(card) is None and snap(card)["approve"] is None


def test_two_commands_have_two_ids(card, mux, monkeypatch):
    asks(monkeypatch, card, command="touch x")
    first = snap(card)["approve"]["id"]
    asks(monkeypatch, card, command="touch y")
    assert snap(card)["approve"] == {"text": "Bash: touch y", "id": of(card)["ask"]["sha"]} and snap(card)["approve"]["id"] != first


def test_the_tools_own_end_closes_it(card, mux, monkeypatch):
    asks(monkeypatch, card)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="Bash", agent="codex",
         tool_input={"command": "touch x"}, address=ADDRESS)
    assert of(card) is None
