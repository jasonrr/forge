"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import argparse
import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]


def test_duplicate_holds_are_gone():
    assert not (ROOT / "muster" / "hold.py").exists()
    assert has("events", "duplicate") == []
    assert has("intake", "records", "resolved", "archive") == ["records", "resolved", "archive"]
    assert not (ROOT / "prompts" / "duplicate-report.md").exists()
    assert not (ROOT / "prompts" / "duplicate-classifier.md").exists()


def test_the_old_builders_design_flow_is_gone():
    assert has("decisions", "recommend_design", "design_card", "settle_design", "_design", "_answer_approval",
               "_give", "_type_design", "_design_done", "DESIGN_LABELS") == []
    assert has("events", "propose", "review", "proposals", "versions", "post_proposal", "attached", "disarm",
               "heading", "gate", "unsaved") == []
    assert has("inbox", "covered") == []
    assert has("core", "REVIEW_CUE") == []
    for name in ("design-reply-approve", "design-reply-revise", "design-review-cue"):
        assert not (ROOT / "prompts" / f"{name}.md").exists()
    from muster import cli
    assert "recommend-design" not in cli.SUBCOMMANDS


def test_the_issue_runs_hooks_and_poll_are_gone():
    assert has("events", "replay", "move", "AGENT_RUN") == []
    assert has("runs", "issue_runs") == []
    assert not (ROOT / "prompts" / "build-revision-issue.md").exists()
    from muster import cli
    assert not hasattr(cli, "AGENT_RUN")
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    with pytest.raises(SystemExit):
        parser.parse_args(["hook", "done", "https://github.com/o/r/pull/1"])


def test_the_issue_launch_is_gone():
    assert has("intake", "launch", "relaunch", "recover_card", "brief", "links", "intake_known") == []
    assert has("intake", "need_start", "start_needed", "unwalled_reason") == ["need_start", "start_needed", "unwalled_reason"]
    assert not (ROOT / "prompts" / "issue-dispatch.md").exists()


def test_a_run_with_no_role_is_gone():
    from muster import adhoc, core
    with pytest.raises(core.LaunchError, match="--brief needs --role"):
        adhoc.launch_run("/nowhere", "fix/x", "T", "/nowhere/brief.md")
    try:  # conflicts.notice gives tasks and no role: it fails later, on the clone that does not exist, never on the role
        adhoc.launch_run("/nowhere", "fix/x", "T", None, tasks=[{"verify": "true", "model": "sonnet"}], lands={})
    except Exception as error:  # noqa: BLE001 - any later failure will do
        assert "--brief needs --role" not in str(error)
    assert has("adhoc", "footer") == [] and has("core", "ask_text") == []
    for name in ("ad-hoc-run", "ask-the-human", "ask-the-human-plain"):
        assert not (ROOT / "prompts" / f"{name}.md").exists()


def test_the_fallback_ladder_is_gone():
    import inspect

    from muster import progress
    source = inspect.getsource(progress.state)
    for word in ('"turn"', '"launched"', '"received"', '"quiet"', "reviewing:", "revision:", "sendback.state"):
        assert word not in source, word
