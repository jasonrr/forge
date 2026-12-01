"""orchestrator: the decide level, the level table and the question classifier."""

import argparse

import pytest

import muster.adhoc as adhoc
import muster.cli as cli
import muster.core as core
import muster.orchestrator as orchestrator
import muster.roles as roles
import muster.runs as runs
from tests.test_pipeline_loop import PLAN, fakes
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

CLASSES = {
    "plan": ["the plan is still failing after 3 fix rounds"],
    "stuck": [
        "the coder is blocked: x", "the reviewer is blocked: x", "the planner is blocked: x",
        "the debugger is blocked: x", "the coder changed nothing for this task",
        "task 2 is still failing after 3 fix rounds", "task 2 is still failing after 3 fix rounds: gh said no",
        "after the branch fix, the check of task 1 failed: FAILED t.py",
        "the branch fix changed nothing: the branch review's p1 findings are still open",
        "the pull request is not finished: x is still a draft",
    ],
    None: [
        "a session did not start: x", "a session ended before its step was done",
        "a session ended before its step was done (muster already retried this step once)",
        "a session is blocked: the coder is blocked",
        "a session shows a dialog (an expired login?): look at its tab",
        "a session lost its connection to the model", "the reviewer left no usable findings: x",
        "the re-reviewer left no usable findings: x", "publishing failed: x", "the debugger did not finish: x",
        "the run has no open pull request", "could not skip: x",
        "task 1 is still failing after 3 fix rounds, and its open findings could not be parked in an issue: x",
    ],
}


@pytest.mark.parametrize("why,klass", [(w, k) for k, ws in CLASSES.items() for w in ws])
def test_classify(why, klass):
    assert orchestrator.classify(why) == klass


def test_a_finished_branch_that_could_not_be_pushed_is_the_humans():
    assert orchestrator.classify("the pull request is not finished: x", unpushed="could not be pushed") is None


def test_the_table():
    keys = list(orchestrator.TABLE)
    assert not any(orchestrator.may_ask("ask", h, k) for h, k in keys)
    assert [key for key in keys if orchestrator.may_ask("auto", *key)] == [("Pipeline", "stuck")]
    assert all(orchestrator.may_ask("yolo", *key) for key in keys) and len(keys) == 4
    assert not orchestrator.may("yolo", "Root cause", None, "Roll back")
    assert not orchestrator.may("auto", "Pipeline", "plan", "Retry")
    assert orchestrator.may("yolo", "Build", None, "merge")
    assert orchestrator.level({}) == "ask"


def launch(board, clone, srt, tmp_path, monkeypatch, text=PLAN, **kw):
    fakes(board, srt, monkeypatch)
    plan = tmp_path / "plan.md"
    plan.write_text(text)
    return adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan), **kw)


def test_the_level_is_kept_in_run_json(board, clone, srt, tmp_path, monkeypatch):
    run = launch(board, clone, srt, tmp_path, monkeypatch, decide="auto")
    assert runs.load(run["card"])["decide"] == "auto"


def test_no_decide_keeps_no_key(board, clone, srt, tmp_path, monkeypatch):
    run = launch(board, clone, srt, tmp_path, monkeypatch)
    assert "decide" not in runs.load(run["card"])


def test_an_unknown_level_is_refused(board, clone, srt, tmp_path, monkeypatch):
    with pytest.raises(core.LaunchError, match="ask, auto, yolo"):
        launch(board, clone, srt, tmp_path, monkeypatch, decide="sometimes")


def test_a_brief_launch_takes_only_ask(board, clone, srt, tmp_path, monkeypatch):
    fakes(board, srt, monkeypatch)
    args = (clone["path"], "fix/x", "Build it", clone["brief"])
    with pytest.raises(core.LaunchError, match="--decide goes with --plan, --design or --bug"):
        adhoc.launch_run(*args, role="coder", verify="true", decide="auto")
    assert adhoc.launch_run(*args, role="coder", verify="true", decide="ask")["card"]


SONNETS = PLAN.replace("haiku", "sonnet").replace("opus", "sonnet")


@pytest.mark.parametrize("text,decide,reached", [(PLAN, "auto", True), (SONNETS, None, False)])
def test_the_tier_reach_includes_the_orchestrators(board, clone, srt, tmp_path, monkeypatch, text, decide, reached):
    seen = []
    monkeypatch.setattr(roles, "tier", lambda kind, model: seen.append(model) or model)
    launch(board, clone, srt, tmp_path, monkeypatch, text, decide=decide)
    assert (orchestrator.TIER in seen) is reached


def test_the_cli_flag():
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    base = ["launch", "--cwd", ".", "--title", "t", "--plan", "p.md"]
    assert parser.parse_args(base + ["--decide", "yolo"]).decide == "yolo"
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--decide", "never"])


def test_an_orchestrator_runs_only_inside_a_pipeline(board, clone, srt):
    with pytest.raises(core.LaunchError, match="runs only inside a pipeline"):
        adhoc.launch_run(clone["path"], "fix/x", "t", clone["brief"], role="orchestrator")
