"""Bug runs at yolo: the orchestrator answers the root cause, Fix it or Record it, never Roll back and never for a
failed release."""

import pytest

import muster.adhoc as adhoc
import muster.decisions as decisions
import muster.release as release
from tests.test_orchestrator_hold import answers, logged, orch  # noqa: F401
from tests.test_pipeline_bug import CAUSE, asked, headed, report  # noqa: F401
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import advance, closed, state
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures


def bug_at(env, monkeypatch, mode):
    env["card"] = adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None,
                                   bug="It crashes on empty input.", mode=mode)["card"]
    monkeypatch.setattr(decisions, "give_prompt", lambda rid, rec, text, **_: None)
    return env


@pytest.fixture
def yolo(env, monkeypatch):
    return bug_at(env, monkeypatch, "yolo")


@pytest.fixture
def auto_bug(env, monkeypatch):
    return bug_at(env, monkeypatch, "auto")


def test_the_root_cause_is_held_for_the_orchestrator_at_yolo(yolo):
    asked(yolo)
    [req] = headed(yolo, "Root cause")
    assert req["holder"] == "orchestrator" and req["held"] is True
    assert yolo["waits"] == []


def test_fix_it_with_a_note_plans_with_the_note(yolo):
    asked(yolo)
    answers(yolo, 1, choice="Fix it", note="keep the old parser")
    advance(yolo)
    assert state(yolo)["step"] == "plan"
    from muster import runs
    assert "keep the old parser" in (runs.run_dir(yolo["card"]) / "design.md").read_text()


def test_record_it_ends_the_run_and_closes_the_orchestrator(yolo, monkeypatch):
    from muster import publish
    monkeypatch.setattr(publish, "record_check", lambda *args: "https://github.com/o/r/issues/99")
    asked(yolo)
    answers(yolo, 1, choice="Record it")
    pane = orch(yolo)["pane"]
    advance(yolo)
    assert state(yolo)["step"] is None
    assert pane in closed(yolo)


@pytest.mark.parametrize("choice", ["Roll back", "Dismiss it"])
def test_refusal_is_never_the_orchestrators(yolo, choice):
    asked(yolo)
    [req] = headed(yolo, "Root cause")
    decisions.update(req["id"], choices=[["Fix it", "Record it", "Dismiss it", "Roll back"]])
    answers(yolo, 1, choice=choice)
    advance(yolo)
    got = decisions.load(req["id"])
    assert got["status"] == "open" and got.get("holder") is None
    assert "which this run leaves to you" in got["questions"][0]["text"]
    assert len(yolo["waits"]) == 1


def test_a_failed_release_is_never_held(env, monkeypatch):
    monkeypatch.setattr(release, "can_roll_back", lambda d: True)
    monkeypatch.setattr(decisions, "give_prompt", lambda rid, rec, text, **_: None)
    env["deploy"] = {"repo": "o/r", "branch": "production", "sha": "c" * 40}
    env["card"] = adhoc.launch_run(env["clone"]["path"], "fix/not-live-ccccccc", "Not live", None,
                                   bug="A release is not live.", deploy=env["deploy"], mode="yolo")["card"]
    asked(env)
    [req] = headed(env, "Root cause")
    assert req["release"] and not req.get("holder")
    assert len(env["waits"]) == 1
    assert state(env).get("orchestrator") is None


def test_at_auto_the_root_cause_is_the_humans(auto_bug):
    asked(auto_bug)
    [req] = headed(auto_bug, "Root cause")
    assert not req.get("holder")
    assert len(auto_bug["waits"]) == 1


def test_fix_it_by_the_orchestrator_is_not_written_as_the_human_s(yolo):
    from muster import runs
    asked(yolo)
    answers(yolo, 1, choice="Fix it", note="keep the old parser")
    advance(yolo)
    design = (runs.run_dir(yolo["card"]) / "design.md").read_text()
    assert "the run's orchestrator read this root cause and chose to fix it" in design
    assert "## A note from the run's orchestrator\n\nkeep the old parser" in design
    assert "the human" not in design
