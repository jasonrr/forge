import argparse
import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest

from muster import cli, config

ROOT = Path(__file__).resolve().parent.parent


class StubCtx:
    def get_config(self, key, default):
        return default


def parse(argv):
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    return parser.parse_args(argv)


@pytest.mark.parametrize(
    "argv",
    [
        ["tick", "--dry-run"],
        ["recover", "c1", "--adopt"],
        ["hook", "notification"],
        ["hook", "done", "https://github.com/o/r/pull/1"],
        ["hook", "duplicate", "494", "same"],
        ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b"],
        ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--plan", "p"],
        ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--design", "d.md"],
        ["launch", "--cwd", ".", "--title", "t", "--design", "d.md", "--issue", "12"],
        ["launch", "--cwd", ".", "--branch", "fix/x", "--title", "t", "--bug", "b.md"],
        ["open", "--cwd", ".", "--label", "x"],
        ["plan", "check", "x.md"],
        ["plan", "check", "--json", "x.md"],
        ["status", "--json"],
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


def test_main_returns_stub_exit_code(stub_intake):
    assert cli.main(parse(["tick"]), StubCtx()) == 7


@pytest.mark.parametrize(
    "argv, module, expected",
    [(["hook", "stop"], "events", 0), (["hook", "done"], "events", 1), (["tick"], "intake", 2)],
)
def test_main_config_error(monkeypatch, argv, module, expected):
    def boom(args):
        raise config.ConfigError("nope")

    stub = types.SimpleNamespace(tick=boom, hook=boom)
    monkeypatch.setitem(sys.modules, f"muster.{module}", stub)
    assert cli.main(parse(argv), StubCtx()) == expected


@pytest.mark.parametrize("argv, expected", [(["hook", "notification"], 0), (["hook", "done"], 1),
                                            (["hook", "duplicate", "494", "different"], 1)])
def test_main_hook_bug_never_fails_the_agent_but_done_says_so(monkeypatch, argv, expected):
    def boom(args):
        raise AttributeError("bug")

    monkeypatch.setitem(sys.modules, "muster.events", types.SimpleNamespace(hook=boom))
    assert cli.main(parse(argv), StubCtx()) == expected


def test_a_bug_in_a_subcommand_reaches_the_caller_not_swallowed(monkeypatch):
    def boom(args):
        raise AttributeError("bug")

    monkeypatch.setitem(sys.modules, "muster.intake", types.SimpleNamespace(tick=boom))
    with pytest.raises(AttributeError, match="bug"):  # only a hook swallows a bug (test above)
        cli.main(parse(["tick"]), StubCtx())


WIRED = {"tick": "intake.tick", "recover": "intake.recover", "launch": "adhoc.launch", "flush": "runs.flush_command",
         "hook": "events.hook", "cleanup": "cleanup.cleanup", "open": "cleanup.open_workspace",
         "recommend": "decisions.recommend", "recommend-design": "decisions.recommend_design",
         "decisions": "inbox.main", "card": "inbox.card_cmd", "plan": "pipeline.check",
         "status": "status.main", "track": "track.track", "reply": "track.reply"}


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


def test_root_loads_as_package_and_dispatches(monkeypatch):
    name = "hermes_plugins.muster_x"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "hermes_plugins", types.ModuleType("hermes_plugins"))
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    calls = {}

    class Ctx(StubCtx):
        def register_cli_command(self, **kw):
            calls.update(kw)

        def register_skill(self, name, path, description=""):
            calls.setdefault("skills", {})[name] = path
            calls.setdefault("descriptions", {})[name] = description

    ctx = Ctx()
    module.register(ctx)
    # The skills are the files themselves, and Hermes reads coordinate's name from its frontmatter.
    assert calls["skills"] == {"coordinate": ROOT / "skills" / "coordinate" / "SKILL.md",
                               "review": ROOT / "prompts" / "standards" / "review.md",
                               "design": ROOT / "prompts" / "standards" / "design.md"}
    coordinate = calls["skills"]["coordinate"].read_text()
    assert coordinate.startswith("---\nname: coordinate\ndescription: ")
    assert calls["descriptions"]["coordinate"] == re.search(r"^description: (.+)$", coordinate, re.M).group(1)
    assert calls["descriptions"]["review"] and calls["descriptions"]["design"]
    monkeypatch.setitem(
        sys.modules, f"{name}.muster.intake", types.SimpleNamespace(tick=lambda args: 9)
    )
    try:
        assert calls["handler_fn"](parse(["tick"])) == 9
    finally:
        for key in [k for k in sys.modules if k.startswith(f"{name}.")]:
            sys.modules.pop(key, None)


def test_every_registered_skill_is_inside_the_plugin_folder_and_covers_the_coordinator_commands(monkeypatch):
    name = "hermes_plugins.muster_y"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "hermes_plugins", types.ModuleType("hermes_plugins"))
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    calls = {}

    class Ctx(StubCtx):
        def register_cli_command(self, **kw):
            calls.update(kw)

        def register_skill(self, name, path, description=""):
            calls.setdefault("skills", {})[name] = path
            calls.setdefault("descriptions", {})[name] = description

    module.register(Ctx())
    # Hermes installs engine/ alone, so a skill outside it cannot be read.
    assert set(calls["skills"]) == {"coordinate", "review", "design"}
    for path in calls["skills"].values():
        assert path.resolve().is_relative_to(ROOT.resolve()) and path.is_file(), path
    text = calls["skills"]["coordinate"].read_text()
    for words in ("muster launch", "--design", "--plan", "--role", "muster status", "muster recommend",
                  "muster recommend-design", "never"):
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


def test_recommend_dispatches_to_decisions(monkeypatch):
    monkeypatch.setitem(sys.modules, "muster.decisions", types.SimpleNamespace(recommend=lambda args: 1))
    args = parse(["recommend", "t_1", "--pr", "u", "--head", "h", "--choice", "merge", "--review", "r",
                  "--activation", "a"])
    assert cli.main(args, StubCtx()) == 1


def test_recommend_help_names_the_summary_lines():
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    choices = next(a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    help_text = " ".join(choices["recommend"].format_help().split())
    assert "Merge triggers:" in help_text and "After merge:" in help_text


def test_recommend_design_takes_its_choices_and_dispatches_to_decisions(monkeypatch):
    with pytest.raises(SystemExit):
        parse(["recommend-design", "t_1", "--proposal", "v1:abc", "--choice", "merge", "--review", "r"])
    monkeypatch.setitem(sys.modules, "muster.decisions", types.SimpleNamespace(recommend_design=lambda args: 7))
    args = parse(["recommend-design", "t_1", "--proposal", "v1:abc", "--choice", "revise", "--review", "r",
                  "--feedback", "f"])
    assert (args.proposal, args.feedback) == ("v1:abc", "f") and cli.main(args, StubCtx()) == 7


def test_launch_takes_an_agent_kind_for_one_run():
    base = ["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b"]
    assert parse(base).agent is None
    assert parse([*base, "--agent", "omp"]).agent == "omp"
    with pytest.raises(SystemExit):
        parse([*base, "--agent", "gemini"])


def test_hook_duplicate_takes_only_same_or_different():
    assert parse(["hook", "duplicate", "494", "different"]).verdict == "different"
    with pytest.raises(SystemExit):
        parse(["hook", "duplicate", "494", "maybe"])
