import argparse
import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest

from muster import cli, config

ROOT = Path(__file__).resolve().parent.parent


def parse(argv):
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    return parser.parse_args(argv)


@pytest.mark.parametrize(
    "argv",
    [
        ["tick", "--dry-run"],
        ["release-code", "check"],
        ["release", "o/r"],
        ["recover", "c1", "--adopt"],
        ["recover", "c1", "--background"],
        ["hook", "notification"],
        ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b"],
        ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--plan", "p"],
        ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--design", "d.md"],
        ["launch", "--cwd", ".", "--title", "t", "--design", "d.md", "--issue", "12"],
        ["launch", "--cwd", ".", "--branch", "fix/x", "--title", "t", "--bug", "b.md"],
        ["open", "--cwd", ".", "--label", "x"],
        ["plan", "check", "x.md"],
        ["plan", "check", "--json", "x.md"],
        ["status", "--json"],
        ["report", "o/r"],
        ["chat", "watch", "c1"],
        ["reply", "c1", "--text", "x", "--session", "s1"],
        ["message", "c1", "--file", "message.txt"],
        ["analysis-start", "term_1"],
        ["interrupt", "c1"],
        ["interrupt", "c1", "--session", "s1"],
        ["recommend", "t_1", "--pr", "u", "--head", "h", "--choice", "send-back", "--review", "r", "--feedback", "f",
         "--activation", "a"],
    ],
)
def test_parser_accepts(argv):
    assert parse(argv).muster_command == argv[0]


def test_launch_takes_an_issue_without_a_branch():
    args = parse(["launch", "--cwd", ".", "--title", "t", "--design", "d.md", "--issue", "12"])
    assert args.issue == 12 and args.branch is None


@pytest.fixture
def stub_intake(monkeypatch):
    stub = types.SimpleNamespace(tick=lambda args: 7)
    monkeypatch.setitem(sys.modules, "muster.intake", stub)
    return stub


def test_main_returns_stub_exit_code(stub_intake, standalone_home):
    assert cli.main(parse(["tick"])) == 7


@pytest.mark.parametrize(
    "argv, module, expected",
    [(["hook", "stop"], "events", 0), (["tick"], "intake", 2)],
)
def test_main_config_error(monkeypatch, standalone_home, argv, module, expected):
    def boom(args):
        raise config.ConfigError("nope")

    stub = types.SimpleNamespace(tick=boom, hook=boom)
    monkeypatch.setitem(sys.modules, f"muster.{module}", stub)
    assert cli.main(parse(argv)) == expected


def test_main_hook_bug_never_fails_the_agent(monkeypatch, standalone_home):
    def boom(args):
        raise AttributeError("bug")

    monkeypatch.setitem(sys.modules, "muster.events", types.SimpleNamespace(hook=boom))
    assert cli.main(parse(["hook", "notification"])) == 0


def test_a_bug_in_a_subcommand_reaches_the_caller_not_swallowed(monkeypatch, standalone_home):
    def boom(args):
        raise AttributeError("bug")

    monkeypatch.setitem(sys.modules, "muster.intake", types.SimpleNamespace(tick=boom))
    with pytest.raises(AttributeError, match="bug"):  # only a hook swallows a bug (test above)
        cli.main(parse(["tick"]))


WIRED = {"release": "release.reopen", "tick": "intake.tick", "recover": "intake.recover", "launch": "adhoc.launch", "flush": "runs.flush_command",
         "hook": "events.hook", "cleanup": "cleanup.cleanup", "open": "cleanup.open_workspace",
         "recommend": "decisions.recommend",
         "decisions": "inbox.main", "card": "inbox.card_cmd", "archive": "inbox.archive", "stop": "stopping.stop",
         "activated": "decisions.activated", "plan": "pipeline.check", "release-code": "release_code.check",
         "report": "report_facts.main",
         "status": "status.main", "track": "track.track", "reply": "track.reply", "message": "track.message", "analysis-start": "track.analysis_start", "interrupt": "track.interrupt", "approve": "track.approve",
         "assistant": "assistant.main", "relay": "relay.main", "chat": "chat.command", "serve": "serve.serve"}


def test_every_subcommand_is_wired_to_its_own_function():
    assert {name: ".".join(target) for name, target in cli.SUBCOMMANDS.items()} == WIRED
    for target in WIRED.values():
        module, fn = target.split(".")
        assert callable(getattr(importlib.import_module(f"muster.{module}"), fn))


def test_configure_is_standalone_only_and_runs_before_any_settings_load(monkeypatch):
    hermes = argparse.ArgumentParser()
    cli.setup(hermes)
    with pytest.raises(SystemExit):
        hermes.parse_args(["configure"])
    from muster import configure

    monkeypatch.setattr(configure, "main", lambda args: 5)
    monkeypatch.setattr(config, "load_file", lambda: (_ for _ in ()).throw(AssertionError("loaded settings")))
    assert cli.standalone(["configure"]) == 5


def test_the_coordinate_skill_covers_the_coordinator_commands():
    text = (ROOT / "skills" / "coordinate" / "SKILL.md").read_text()
    assert text.startswith("---\nname: coordinate\ndescription: ")
    for words in ("muster launch", "--design", "--plan", "--role", "muster status", "muster recommend",
                  "never"):
        assert words in text, f"coordinate lacks {words!r}"
    for line in text.splitlines():
        assert not ("muster launch" in line and "--brief" in line and "--role" not in line), line
    for words in ("Where does it work?", "**Full access.**", "**Sandboxed.**"):
        assert words in text, f"coordinate lacks {words!r}"
    assert "How do you want to hand this over?" not in text
    assert not re.search(r"\b(supervised|walled|grade|ad[ -]hoc)\b", text, re.I)


def test_recommend_needs_a_valid_choice():
    with pytest.raises(SystemExit):
        parse(["recommend", "t_1", "--pr", "u", "--head", "h", "--choice", "ship", "--review", "r"])


def test_recommend_dispatches_to_decisions(monkeypatch, standalone_home):
    monkeypatch.setitem(sys.modules, "muster.decisions", types.SimpleNamespace(recommend=lambda args: 1))
    args = parse(["recommend", "t_1", "--pr", "u", "--head", "h", "--choice", "merge", "--review", "r",
                  "--activation", "a"])
    assert cli.main(args) == 1


def test_recommend_help_names_the_summary_lines():
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    choices = next(a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    help_text = " ".join(choices["recommend"].format_help().split())
    assert "Merge triggers:" in help_text and "After merge:" in help_text


def test_launch_takes_an_agent_kind_for_one_run():
    base = ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b"]
    assert parse(base).agent is None
    assert parse([*base, "--agent", "omp"]).agent == "omp"
    with pytest.raises(SystemExit):
        parse([*base, "--agent", "gemini"])


@pytest.mark.parametrize("sig", ["SIGTERM", "SIGHUP"])
def test_main_signal_kills_running_command_group(tmp_path, sig):
    import os
    import signal
    import subprocess
    import time

    pidfile = tmp_path / "child"
    script = '''
import argparse, sys, types
from muster import cli, config, core
config.load_file = lambda: None
sys.modules["muster.intake"] = types.SimpleNamespace(tick=lambda args: core.run(
    [sys.executable, "-c", "import os,time; open(%r, 'w').write(str(os.getpid())); time.sleep(60)"]))
cli.main(argparse.Namespace(muster_command="tick"))
''' % str(pidfile)
    proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 10
        # The child makes the file first and writes its pid after, so wait for the text.
        while not (pidfile.exists() and pidfile.read_text()) and time.monotonic() < deadline:
            time.sleep(0.01)
        child = int(pidfile.read_text())
        os.kill(proc.pid, getattr(signal, sig))
        proc.wait(timeout=5)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                break
            time.sleep(0.01)
        else:
            os.kill(child, signal.SIGKILL)
            pytest.fail("child survived CLI signal")
    finally:
        if proc.poll() is None:
            proc.terminate()  # the CLI ends its child too; a kill would leave the child running
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def test_track_resolve_with_no_reporter(monkeypatch, tmp_path):
    from muster import core, multiplexers, track

    calls, logged = [], []
    binding = tmp_path / "binding.json"
    monkeypatch.setattr(track, "binding_path", lambda *args: binding)
    monkeypatch.setattr(core, "log", lambda *args: logged.append(args))

    def lookup(pane, kind, reporter=None):
        calls.append((pane, kind, reporter))
        raise core.CommandError("gone")

    monkeypatch.setattr(multiplexers.get("orca"), "track_owner", lookup)
    identity = ["--multiplexer", "orca", "--pane", "p", "--agent", "codex"]
    assert track.track(parse(["track", "--resolve", *identity])) == 1
    assert not calls
    binding.write_text("{}")
    assert track.track(parse(["track", "--resolve", *identity])) == 3
    assert calls == [("p", "codex", None)] and not logged
    monkeypatch.setattr(multiplexers.get("orca"), "track_owner", lambda *args: None)
    assert track.track(parse(["track", "--resolve", *identity])) == 3
    # a binding that was released: muster knows that this terminal has no track
    monkeypatch.setattr(multiplexers.get("orca"), "track_owner", lambda *args: {"pid": 7})
    binding.write_text('{"owner": {"pid": 7}, "track": "/gone", "at": 1, "released": true}')
    assert track.track(parse(["track", "--resolve", *identity])) == 2
    for missing in (identity[2:], identity[:2] + identity[4:], identity[:4]):
        assert track.track(parse(["track", "--resolve", *missing])) == 2
    with pytest.raises(SystemExit) as refused:
        parse(["track", "--resolve", "--multiplexer", "nope", *identity[2:]])
    assert refused.value.code == 2
    assert track.track(parse(["track", "--bind", "--cwd", "/checkout", *identity])) == 2
    assert track.track(parse(["track", "--release", "--cwd", "/checkout", *identity])) == 2
    assert not logged


def test_track_binding_cli_contract(monkeypatch, capsys):
    from muster import track

    identity = ["--multiplexer", "orca", "--pane", "p", "--agent", "codex", "--reporter", "42"]
    monkeypatch.setattr(track, "native_owner", lambda *args: None)
    assert track.track(parse(["track", "--resolve", *identity])) == 3
    monkeypatch.setattr(track, "native_owner", lambda *args: {"pid": 42})
    monkeypatch.setattr(track, "resolve_binding", lambda *args: ("bound", "/checkout"))
    assert track.track(parse(["track", "--resolve", *identity])) == 0
    assert capsys.readouterr().out == "/checkout\n"
    monkeypatch.setattr(track, "resolve_binding", lambda *args: ("absent", None))
    assert track.track(parse(["track", "--resolve", *identity])) == 1
    monkeypatch.setattr(track, "resolve_binding", lambda *args: ("invalid", None))
    assert track.track(parse(["track", "--resolve", *identity])) == 2
    monkeypatch.setattr(track, "bind_native", lambda *args, **kwargs: True)
    assert track.track(parse(["track", "--bind", "--cwd", "/checkout", *identity])) == 0
    monkeypatch.setattr(track, "bind_native", lambda *args, **kwargs: kwargs.get("release") is True)
    assert track.track(parse(["track", "--release", "--cwd", "/checkout", *identity])) == 0
