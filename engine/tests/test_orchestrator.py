"""orchestrator: the mode mode, the mode table and a stop's class."""

import argparse

import pytest

import muster.adhoc as adhoc
import muster.cli as cli
import muster.core as core
import muster.orchestrator as orchestrator
import muster.pipeline as pipeline
import muster.roles as roles
import muster.runs as runs
from tests.test_pipeline_loop import PLAN, fakes
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures


def test_a_stops_class_is_its_row_in_stops():
    assert pipeline.STOPS["plan-rounds"].klass == "plan"
    assert pipeline.STOPS["task-rounds"].klass == "stuck"
    assert pipeline.STOPS["session"].klass is None
    assert pipeline.STOPS["unfiled"].klass is None


def test_the_table():
    keys = list(orchestrator.TABLE)
    assert not any(orchestrator.may_ask("ask", h, k) for h, k in keys)
    assert [key for key in keys if orchestrator.may_ask("auto", *key)] == [("pipeline", "stuck")]
    assert all(orchestrator.may_ask("yolo", *key) for key in keys) and len(keys) == 4
    assert not orchestrator.may("yolo", "root-cause", None, "Roll back")
    assert not orchestrator.may("auto", "pipeline", "plan", "Retry")
    assert orchestrator.may("yolo", "build", None, "merge")
    assert orchestrator.mode({}) == "ask"


def launch(machine, clone, srt, tmp_path, monkeypatch, text=PLAN, **kw):
    fakes(machine, srt, monkeypatch)
    clone["path"].mkdir(exist_ok=True)
    plan = clone["path"] / "plan.md"
    plan.write_text(text)
    return adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan), **kw)


def test_the_mode_is_kept_in_run_json(machine, clone, srt, tmp_path, monkeypatch):
    run = launch(machine, clone, srt, tmp_path, monkeypatch, mode="auto")
    assert runs.load(run["card"])["mode"] == "auto"


def test_no_decide_keeps_no_key(machine, clone, srt, tmp_path, monkeypatch):
    run = launch(machine, clone, srt, tmp_path, monkeypatch)
    assert "mode" not in runs.load(run["card"])


def test_an_unknown_mode_is_refused(machine, clone, srt, tmp_path, monkeypatch):
    with pytest.raises(core.LaunchError, match="ask, auto, yolo"):
        launch(machine, clone, srt, tmp_path, monkeypatch, mode="sometimes")


def test_a_brief_launch_takes_only_ask(machine, clone, srt, tmp_path, monkeypatch):
    fakes(machine, srt, monkeypatch)
    args = (clone["path"], "fix/x", "Build it", clone["brief"])
    with pytest.raises(core.LaunchError, match="--mode goes with --plan, --design or --bug"):
        adhoc.launch_run(*args, role="coder", verify="true", mode="auto")
    assert adhoc.launch_run(*args, role="coder", verify="true", mode="ask")["card"]


SONNETS = PLAN.replace("haiku", "sonnet").replace("opus", "sonnet")


@pytest.mark.parametrize("text,mode,reached", [(PLAN, "auto", True), (SONNETS, None, False)])
def test_the_model_reach_includes_the_orchestrators(machine, clone, srt, tmp_path, monkeypatch, text, mode, reached):
    seen = []
    monkeypatch.setattr(roles, "mapped_model", lambda kind, model: seen.append(model) or model)
    launch(machine, clone, srt, tmp_path, monkeypatch, text, mode=mode)
    assert (orchestrator.MODEL in seen) is reached


def test_the_cli_flag():
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    base = ["launch", "--cwd", ".", "--title", "t", "--plan", "p.md"]
    assert parser.parse_args(base + ["--mode", "yolo"]).mode == "yolo"
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--mode", "never"])


def test_an_orchestrator_runs_only_inside_a_pipeline(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="runs only inside a pipeline"):
        adhoc.launch_run(clone["path"], "fix/x", "t", clone["brief"], role="orchestrator")
