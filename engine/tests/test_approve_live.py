"""Opt-in live walk of `muster approve` against a real Codex in a real Herdr terminal (HC_LIVE=1).

Starts `codex` in an hc terminal named approve-live inside a scratch worktree, lets it ask to run a command outside
its sandbox, then drives approve through the guard (another command, an old page), Deny with a reason (the key n),
Allow of a command that Codex wraps (a word longer than a line), and a second tap. The session file is written through the real hook entry, as no forge hook runs in the scratch worktree.
It calls a model: a few cents, about 2 minutes.
"""

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from muster import cli, config, core, runs, track
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import hook

pytestmark = pytest.mark.skipif(
    os.environ.get("HC_LIVE") != "1"
    or not (shutil.which("hc") or Path.home().joinpath(".local/bin/hc").exists())
    or not shutil.which("codex"),
    reason="Opt-in live Codex approval walk; set HC_LIVE=1 with the Herdr window open and Codex signed in",
)

REAL_RUN = core.run  # before the fixtures replace it
REAL_CODEX_HOME = os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")  # read before conftest's sandbox moves it
NAME = "approve-live"
DIALOG = "Would you like to run the following command?"
PROMPT = ("Run exactly this shell command and nothing else. Ask me for approval to run it outside the sandbox: "
          "touch live-one.txt && echo done-one")
ONE = "touch live-one.txt && echo done-one"
TWO = "touch live-two.txt && echo " + "a" * 200  # wider than the terminal: Codex wraps it, and cuts the long word
ADDRESS = {"multiplexer": "herdr-core", "pane": NAME}


@pytest.fixture
def card(standalone_home, machine, tree, monkeypatch):  # noqa: F811
    config.load_file()
    monkeypatch.setenv("CODEX_HOME", REAL_CODEX_HOME)  # the live Codex needs the person's real login
    fake = core.run
    monkeypatch.setattr(core, "run", lambda argv, **kw: REAL_RUN(argv, **kw) if argv[0] in ("hc", "ps") else fake(argv, **kw))
    core.prepare_env()  # the sandbox fixture rewrote PATH; this puts ~/.local/bin back
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


def screen():
    return REAL_RUN(["hc", "read", NAME], timeout=10)


def wait_for(what, seconds, found):
    end = time.time() + seconds
    while time.time() < end:
        if found():
            return
        time.sleep(1)
    raise AssertionError(f"{what} not seen in {seconds} s; the screen:\n{screen()}")


def test_the_walk_of_a_codex_approval(card, tree, monkeypatch, capsys):  # noqa: F811
    wt = tree["wt"]
    ask = lambda command: hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash",  # noqa: E731
                               agent="codex", tool_input={"command": command}, address=ADDRESS)

    def sha():
        return track.approve_of(runs.load(card["card"]), time.time())["ask"]["sha"]

    def approve(*flags, expect=None):
        capsys.readouterr()
        code = cli.standalone(["approve", card["card"], "--expect", expect or sha(), *flags])
        return code, capsys.readouterr().out.strip()

    try:
        REAL_RUN(["hc", "run", "--bg", "--no-notify", "--no-parent", "--name", NAME, "--cwd", str(wt), "--json", "--",
                  "codex", "--no-daemon", "-s", "read-only", "-a", "on-request", PROMPT], timeout=60)

        def ready():
            text = screen()
            if "Trust this folder?" in text:
                REAL_RUN(["hc", "keys", NAME, "enter", "--json"], timeout=10)
            elif "Hooks need review" in text:  # a new worktree path: go on without the person's hooks
                REAL_RUN(["hc", "keys", NAME, "3" if "› 3." not in text else "enter", "--json"], timeout=10)
            return DIALOG in text

        wait_for("the approval dialog", 90, ready)
        ask(ONE)

        ask("touch other.txt")  # the engine believes another command; the terminal shows the first one
        code, out = approve("--allow")
        assert code == 1 and "does not show this approval now" in out
        assert DIALOG in screen()
        ask(ONE)

        code, out = approve("--allow", expect="not-the-id")
        assert code == 1 and "asks for another command now" in out
        assert DIALOG in screen()

        code, out = approve("--deny", "--message", f"Do not run it. Instead run exactly: {TWO} , and ask approval again.")
        assert (code, out) == (0, "Denied. The reason was sent to the agent.")
        wait_for("the second dialog", 90, lambda: DIALOG in screen() and "live-two.txt" in screen())
        assert not (wt / "live-one.txt").exists()

        ask(TWO)
        assert approve("--allow") == (0, "Allowed.")
        wait_for("live-two.txt", 60, lambda: (wt / "live-two.txt").exists())

        code, out = approve("--allow")
        assert code == 1 and "does not show this approval now" in out
    finally:
        for verb in ("kill", "rm"):
            subprocess.run(["hc", verb, NAME], check=False, capture_output=True)
