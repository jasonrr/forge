"""orchestrator answers: an allowed answer is applied through the request a tap answers, anything else is handed to
the human, and the run's end closes the orchestrator and posts its answers."""

import json
import os

import muster.decisions as decisions
import muster.orchestrator as orchestrator
import muster.pipeline as pipeline
import muster.progress as progress
import muster.runs as runs
from tests.test_orchestrator_hold import (CHOICES, STUCK, answers, ask, auto, logged, orch, stopped,  # noqa: F401
                                          text)
from tests.test_pipeline_loop import PR, advance, answer, closed, requests, run, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures


def handed_up(p, req):
    got = decisions.load(req["id"])
    assert got["status"] == "open" and got["holder"] is None
    assert req["id"] in [r["id"] for r in decisions.open_requests()]
    assert len(p["waits"]) == 1
    return text(req)


def coders(p):
    return [r["pane"] for r in state(p)["sessions"] if r["role"] == "coder"]


def test_an_allowed_skip_is_applied_as_a_tap_is(auto):
    req = stopped(auto)
    answers(auto, 1, choice="Skip", reason="the task is done already", remembered="x")
    advance(auto)
    got = decisions.load(req["id"])
    assert got["status"] == "done" and got["outcome"] == pipeline.OUTCOMES["skip"]
    [part] = [e for e in got["audit"] if e["step"] == "part"]
    assert part["by"] == "orchestrator" and part["reason"] == "the task is done already"
    assert got["answered_by"] == "orchestrator" and got["holder"] is None
    assert state(auto)["tasks"][0]["state"] == "skipped" and state(auto)["at"] == 1
    [line] = logged(auto)
    assert line["applied"] is True and line["remembered"] == "x"
    assert state(auto)["orchestrated"] == [["coder", 0]]


def test_a_retry_with_a_note_starts_a_fresh_coder_with_it(auto):
    req = stopped(auto)
    [before] = coders(auto)
    answers(auto, 1, choice="Retry", note="use the fixture in conftest")
    advance(auto)
    assert state(auto)["note"] == "use the fixture in conftest"
    [after] = coders(auto)
    assert after != before
    assert decisions.load(req["id"])["status"] == "done"


def test_ask_hands_it_to_the_human_with_its_lines(auto):
    req = stopped(auto)
    answers(auto, 1, choice="ask", reason="it needs a login", looked="BLOCKED.md", lean="Skip")
    advance(auto)
    said = handed_up(auto, req)
    assert said.startswith("The run's orchestrator did not answer this: it handed this to you, saying: it needs a login")
    assert "What it looked at (its own words): BLOCKED.md" in said and "It would pick: Skip" in said


def test_a_choice_the_level_does_not_allow_is_handed_up(auto, monkeypatch):
    monkeypatch.setitem(orchestrator.TABLE, ("Pipeline", "stuck"), {"auto": ("Retry",)})
    req = stopped(auto)
    answers(auto, 1, choice="Skip")
    advance(auto)
    assert "which this run leaves to you" in handed_up(auto, req)
    assert state(auto)["tasks"][0]["state"] == "pending"


def test_an_unusable_answer_file_is_handed_up(auto, tmp_path):
    req = stopped(auto)
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"choice": "Skip"}))
    os.symlink(good, runs.run_dir(auto["card"]) / "orchestrator" / "answer-1.json")
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"
    progress.touch(auto["card"], "stop")
    advance(auto)
    assert "its answer file cannot be used" in handed_up(auto, req)


def test_a_session_that_fails_twice_hands_it_up(auto):
    req = stopped(auto)
    auto["world"].agents.pop(orch(auto)["pane"])
    advance(auto)
    assert decisions.load(req["id"])["holder"] == "orchestrator" and auto["waits"] == []
    auto["world"].agents.pop(orch(auto)["pane"])
    advance(auto)
    assert "failed twice" in handed_up(auto, req)


def test_no_answer_by_the_deadline_hands_it_up_and_keeps_the_pane(auto):
    req = stopped(auto)
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    pipeline.save(auto["card"], s)
    advance(auto)
    assert handed_up(auto, req).startswith(
        "The run's orchestrator did not answer this: it did not answer in 10 minutes")
    assert orch(auto)["pane"] not in closed(auto)


def test_the_human_who_answers_first_wins(auto):
    req = stopped(auto)
    panes = set(auto["world"].agents)
    answer(auto, "Stop the pipeline")
    answers(auto, 1, choice="Retry")
    advance(auto)
    assert state(auto)["step"] == "stopped"
    got = decisions.load(req["id"])
    assert got["outcome"] == pipeline.OUTCOMES["stop"] and got["holder"] is None
    assert not set(auto["world"].agents) - panes
    assert logged(auto)[-1]["handed_up"] == "the human answered first"


def test_the_run_s_end_closes_the_orchestrator_and_posts_its_answers_once(auto):
    s = state(auto)
    s["pr"] = PR
    pipeline.save(auto["card"], s)
    stopped(auto)
    pane = orch(auto)["pane"]
    answers(auto, 1, choice="Stop the pipeline")
    advance(auto)
    assert state(auto)["step"] == "stopped"
    assert pane in closed(auto) and state(auto)["orchestrator"] is None
    [(_, body)] = [c for c in auto["comments"] if c[0] == "orchestrator"]
    assert "Question 1" in body and "Stop the pipeline" in body
    advance(auto)
    assert len([c for c in auto["comments"] if c[0] == "orchestrator"]) == 1


def test_a_lost_question_is_handed_up(auto):
    req = stopped(auto)
    s = state(auto)
    s["asking"] = None
    pipeline.save(auto["card"], s)
    advance(auto)
    assert handed_up(auto, req).startswith(
        "The run's orchestrator did not answer this: muster lost track of the question it gave the orchestrator")


def test_a_dialog_hands_it_up_and_its_pane_stays_open_at_the_end(auto):
    req = stopped(auto)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "blocked"
    advance(auto)
    assert "its session shows a dialog" in handed_up(auto, req)
    pane = orch(auto)["pane"]
    answer(auto, "Stop the pipeline")
    advance(auto)
    assert state(auto)["step"] == "stopped" and pane not in closed(auto)


def test_at_ask_the_run_ends_as_before(ask):
    stopped(ask)
    answer(ask, "Stop the pipeline")
    advance(ask)
    assert state(ask)["step"] == "stopped"
    assert not [c for c in ask["comments"] if c[0] == "orchestrator"]
    assert not (runs.run_dir(ask["card"]) / "orchestrator.jsonl").exists()
