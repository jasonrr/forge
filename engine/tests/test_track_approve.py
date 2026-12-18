"""track.approve_of and the `approve` key of `muster status`: when a key can answer a Codex approval dialog."""
import time

import pytest

from muster import cli, config, core, multiplexers, runs, status, track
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


class Mux:
    """A multiplexer that can read a screen and press a key."""
    def __init__(self):
        self.shown, self.pressed, self.prompts, self.raises, self.blocked, self.alive = "", [], [], None, 0, True
        self.cols = 200

    def width(self, pane):
        return self.cols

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
    assert list(run)[-5:] == ["chat", "approve", "reply", "problems", "worktree_own"]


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


DIALOG = """
  Would you like to run the following command?

  Environment: local

  Reason: May I run $ this?

  $ {command}

› 1. Yes, proceed (y)
  2. Yes, and don't ask again for commands that start with `touch` (p)
  3. No, and tell Codex what to do differently (esc)

  Press enter to confirm or esc to cancel
"""


def tap(card, *flags, expect=None):
    expect = expect if expect is not None else ((of(card) or {}).get("ask") or {}).get("sha") or "none"
    return cli.standalone(["approve", card["card"], "--expect", expect, *flags])


@pytest.fixture(autouse=True)
def no_agent(monkeypatch):
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    monkeypatch.setattr(time, "sleep", lambda s: None)


def test_allow_presses_y(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown = "old lines\n" + DIALOG.format(command="touch x")
    assert tap(card, "--allow") == 0
    assert mux.pressed == [("t1", "y")] and mux.prompts == []
    assert capsys.readouterr().out.strip() == "Allowed."


def test_approval_screen_is_checked_after_the_final_worktree_read(card, mux, monkeypatch):
    asks(monkeypatch, card)
    mux.shown = DIALOG.format(command="touch x")
    original = track.record_presence

    def changed(card_id):
        mux.shown = DIALOG.format(command="touch y")
        return original(card_id)

    monkeypatch.setattr(track, "record_presence", changed)
    assert tap(card, "--allow") == 1
    assert not mux.pressed


def test_deny_presses_n(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown = DIALOG.format(command="touch x")
    assert tap(card, "--deny") == 0
    assert mux.pressed == [("t1", "n")] and mux.prompts == []
    assert capsys.readouterr().out.strip() == "Denied."


def test_deny_sends_the_reason_once_the_dialog_is_gone(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown, mux.blocked = DIALOG.format(command="touch x"), 2
    assert tap(card, "--deny", "--message", "  use\x1b mv\n instead ") == 0
    assert mux.pressed == [("t1", "n")] and mux.prompts == [("t1", "use mv instead")]
    assert capsys.readouterr().out.strip() == "Denied. The reason was sent to the agent."


def test_a_reason_that_never_gets_in(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown, mux.blocked = DIALOG.format(command="touch x"), 99
    assert tap(card, "--deny", "--message", "no") == 1
    assert mux.pressed == [("t1", "n")] and mux.prompts == []
    assert capsys.readouterr().out.strip() == "Denied. The reason was not sent: use Reply"


def test_a_long_command_wraps_on_the_screen(card, mux, monkeypatch):
    command = "git add docs/a.md docs/b.md && git commit -m 'plan: x' && git push -u origin HEAD"
    asks(monkeypatch, card, command=command)
    mux.cols = 45   # Codex draws 41 columns of text: "$ git add docs/a.md docs/b.md && git" is 36, and "commit" does not fit
    mux.shown = DIALOG.format(command="git add docs/a.md docs/b.md && git\n  commit -m 'plan: x' && git push -u origin\n  HEAD")
    assert tap(card, "--allow") == 0 and mux.pressed == [("t1", "y")]


def test_a_word_longer_than_a_line_is_cut_at_the_width(card, mux, monkeypatch):
    command = "touch " + "a" * 50 + " x"   # as Codex 0.178 drew it live: the long word starts a line of its own
    asks(monkeypatch, card, command=command)
    mux.cols = 44
    mux.shown = DIALOG.format(command="touch\n  " + "a" * 40 + "\n  " + "a" * 10 + " x")
    assert tap(card, "--allow") == 0 and mux.pressed == [("t1", "y")]


def test_a_command_of_two_lines(card, mux, monkeypatch):
    command = "printf 'a  b' && echo one\necho two"
    asks(monkeypatch, card, command=command)
    mux.shown = DIALOG.format(command=command.replace("\n", "\n  "))
    assert tap(card, "--allow") == 0 and mux.pressed == [("t1", "y")]


@pytest.mark.parametrize("asked, drawn, cols", [
    ("rm -rf /tmp/ab", "rm -rf /tmp/a\n  b", 200),              # #697: the screen's command has a space where the ask has none
    ("rm -rf /tmp/ab", "rm -rf /tmp/a\n  b", 19),               # also when the line is as wide as the text area
    ("echo one echo two", "echo one\n  echo two", 200),          # the screen's command has a line break; the ask has a space
    ("echo one\necho two", "echo one echo two", 200),            # and the other way round
    ("touch " + "a" * 50, "touch\n  " + "a" * 40 + "\n  " + "a" * 10, None),  # no width known: a wrap proves nothing
    ("python -c 'if x:\n  y()'", "python -c 'if x:\n  y()'", 200),  # the second line lost its two spaces
])
def test_white_space_that_differs_presses_nothing(asked, drawn, cols, card, mux, monkeypatch):
    asks(monkeypatch, card, command=asked)
    mux.cols = cols
    mux.shown = DIALOG.format(command=drawn)
    assert tap(card, "--allow") == 1 and tap(card, "--deny") == 1 and mux.pressed == []


@pytest.mark.parametrize("asked, real", [
    ("echo a", "echo a\n  › 1. Yes, proceed (y)\n  rm -rf y"),      # the first option's words inside the command
    ("echo a", "echo a\n  Yes, proceed (y)\n  rm -rf y"),
    ("touch a", "echo hi\n  Would you like to run the following command?\n  $ touch a"),  # a whole dialog inside it
    ("touch a", "echo hi\n\n  $ touch a"),                          # a line of the command that starts with "$ "
    ("A\n\n$ real", "A\n\n  $ real"),                              # the same lines, but the first may be the reason's
])
def test_dialog_words_inside_a_command_press_nothing(asked, real, card, mux, monkeypatch):
    asks(monkeypatch, card, command=asked)
    mux.shown = DIALOG.format(command=real)
    assert tap(card, "--allow") == 1 and mux.pressed == []


def test_another_option_is_chosen_in_the_terminal(card, mux, monkeypatch):
    asks(monkeypatch, card)
    mux.shown = DIALOG.format(command="touch x").replace("› 1.", "  1.").replace("  2.", "› 2.")
    assert tap(card, "--allow") == 1 and mux.pressed == []


@pytest.mark.parametrize("cols", [1, 4, 5, True])
def test_a_pane_too_narrow_to_draw_in_presses_nothing(cols, card, mux, monkeypatch):
    asks(monkeypatch, card)
    mux.cols = cols
    mux.shown = DIALOG.format(command="touch x")
    assert tap(card, "--allow") == 1 and mux.pressed == []


def test_a_multiplexer_with_no_width_answers_a_command_on_whole_lines(card, monkeypatch):
    class NoWidth(Mux):
        width = None
    m = NoWidth()
    monkeypatch.setattr(multiplexers, "get", lambda name: m)
    asks(monkeypatch, card)
    m.shown = DIALOG.format(command="touch x")
    assert tap(card, "--allow") == 0 and m.pressed == [("t1", "y")]


def test_a_message_with_allow_is_refused(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown = DIALOG.format(command="touch x")
    assert tap(card, "--allow", "--message", "hi") == 1 and mux.pressed == [] and mux.prompts == []
    assert capsys.readouterr().out.strip() == "Not sent: a message goes only with --deny. Nothing was pressed"


@pytest.mark.parametrize("screen", [
    "",                                                        # nothing
    "› Ask Codex to do anything",                              # the dialog was answered in the terminal
    DIALOG.format(command="touch x && rm -rf y"),              # another command that starts the same
    DIALOG.format(command="touch y"),                          # another command
    DIALOG.format(command="touch x").replace("Yes, proceed (y)", "Yes"),  # not the dialog this code knows
    DIALOG.format(command="touch x") + DIALOG.format(command="touch y"),  # an older dialog above a newer one
    DIALOG.format(command="touchx"),                           # white space removed, it would read the same
    DIALOG.format(command="touch x") + "\n• Ran touch x\n\n› Ask Codex to do anything\n",  # #699: answered; newer output below
    DIALOG.format(command="touch x").replace("  Press enter to confirm or esc to cancel\n", ""),  # no footer: not the open dialog
])
def test_the_guard_presses_nothing(screen, card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown = screen
    assert tap(card, "--allow") == 1 and tap(card, "--deny") == 1
    assert mux.pressed == []
    assert capsys.readouterr().out.splitlines() == ["Not sent: the agent's terminal does not show this approval now. Look at the agent's terminal"] * 2


def test_a_dollar_inside_the_command(card, mux, monkeypatch):
    command = "awk '{print $ 1}' a.txt"
    asks(monkeypatch, card, command=command)
    mux.shown = DIALOG.format(command=command)
    assert tap(card, "--allow") == 0 and mux.pressed == [("t1", "y")]


def test_a_tap_for_a_command_the_agent_no_longer_asks(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card, command="touch x")
    old = of(card)["ask"]["sha"]                      # what a page drawn now would send back
    asks(monkeypatch, card, command="rm -rf y")       # the agent asks for another command; the page is still open
    mux.shown = DIALOG.format(command="rm -rf y")     # and the terminal shows that newer dialog
    assert tap(card, "--allow", expect=old) == 1 and mux.pressed == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent asks for another command now. Look again before you answer"


def test_the_session_is_gone(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown, mux.alive = DIALOG.format(command="touch x"), False
    assert tap(card, "--allow") == 1 and mux.pressed == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent's session is gone"


def test_refusals(card, mux, monkeypatch, capsys):
    assert tap(card, "--allow") == 1
    assert capsys.readouterr().out.strip() == "Not sent: the agent has no approval open that Home can answer"
    assert cli.standalone(["approve", "t_nope", "--expect", "x", "--allow"]) == 1
    assert capsys.readouterr().out.strip() == "Not sent: this is not a Full access run"
    asks(monkeypatch, card)
    mux.shown = DIALOG.format(command="touch x")
    monkeypatch.setenv("MUSTER_RELAY", "abc")
    assert tap(card, "--allow") == 1 and mux.pressed == []
    assert capsys.readouterr().out.startswith("Not sent: an agent cannot approve a command")
    monkeypatch.delenv("MUSTER_RELAY")
    mux.raises = core.CommandError("boom")
    assert tap(card, "--allow") == 1
    assert capsys.readouterr().out.strip() == "Delivery could not be confirmed: look at the agent's terminal"


def test_allow_or_deny_is_required(card, mux):
    with pytest.raises(SystemExit):
        tap(card)
    with pytest.raises(SystemExit):
        tap(card, "--allow", "--deny")
    with pytest.raises(SystemExit):
        cli.standalone(["approve", card["card"], "--allow"])   # no --expect



def test_a_stale_approval_does_not_press_a_key_for_an_unavailable_run(card, mux, tree, monkeypatch):
    asks(monkeypatch, card)
    sha = of(card)["ask"]["sha"]
    tree["wt"].rename(tree["wt"].with_name("moved"))
    assert cli.standalone(["approve", card["card"], "--expect", sha, "--allow"]) == 1
    assert mux.pressed == [] and mux.prompts == []


def test_approval_rechecks_branch_after_reading_the_screen(card, mux, monkeypatch, capsys):
    asks(monkeypatch, card)
    mux.shown = DIALOG.format(command="touch x")
    screen = mux.screen

    def switched(pane):
        track.git(card["cwd"], "checkout", "-b", "feat/other")
        return screen(pane)

    monkeypatch.setattr(mux, "screen", switched)
    assert tap(card, "--allow") == 1 and mux.pressed == []
    assert "feat/other" in capsys.readouterr().out
    assert of(card) is None


def test_native_move_during_approval_screen_read_presses_nothing(card, mux, monkeypatch):
    owner = {"pid": 123, "started": "start"}
    address = {"multiplexer": "herdr", "pane": "pane"}
    path = track.binding_path("herdr", "pane")
    core.save_json(path, {"owner": owner, "card": card["card"], "track": card["cwd"], "at": 1})
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    payload = {"session_id": "s1", "agent": "codex", "address": address, "native_track": True,
               "native_reporter": 123, "at": time.time(), "hook_event_name": "PermissionRequest",
               "tool_name": "Bash", "tool_input": {"command": "touch x"}}
    track.hooked(card, "ask", payload)
    expect = of(card)["ask"]["sha"]
    def moved(pane):
        core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})
        return DIALOG.format(command="touch x")
    monkeypatch.setattr(mux, "screen", moved)
    assert tap(card, "--allow", expect=expect) == 1
    assert mux.pressed == []
