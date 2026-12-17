"""pipeline questions: every Pipeline and Root cause question says what is stuck and why in plain words, with at most
three choices and the one muster would pick."""

import contextlib
from pathlib import Path

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.lands as lands
import muster.pipeline as pipeline
import muster.publish as publish
import tests.test_conflicts as conflicts_test
import tests.test_pipeline_design as design
from tests import steps
from tests.test_conflicts import w  # noqa: F401 - fixture
from tests.test_pipeline_branch import br, built  # noqa: F401 - fixture
from tests.test_pipeline_bug import CAUSE, asked, bug, deployed  # noqa: F401 - fixtures
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import advance, answer, pipe, requests, run, state, stuck  # noqa: F401 - fixtures
from tests.test_prompts import role_prompt
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures


def text_of(p):
    [req] = requests(p)
    return req["questions"][0]["text"]


def test_a_stop_has_three_choices_and_a_pick(pipe):
    with steps.lock(pipe["card"]):
        pipeline.stop(run(pipe), state(pipe), "unchanged")
    [req] = requests(pipe)
    q = req["questions"][0]
    assert req["choices"] == [["Retry", "Skip", "Stop the pipeline"]]
    assert [o["label"] for o in q["options"]] == ["Retry", "Skip", "Stop the pipeline"]
    assert all(o["description"] for o in q["options"])
    at = [q["text"].index(s) for s in ("What you need to decide: what the run does next.", "Task 1 of 2, *Do part one*: ",
                                       "Muster would pick Retry: ")]
    assert at == sorted(at)


def test_a_conflict_runs_stop_has_no_skip(pipe):
    lands_on = {"card": "t_0", "pr": "https://github.com/o/r/pull/9", "branch": "feat/y", "head": "a" * 40,
                "base": "b" * 40}
    with steps.lock(pipe["card"]):
        pipeline.stop({**run(pipe), "lands": lands_on}, state(pipe), "unchanged")
    [req] = requests(pipe)
    q = req["questions"][0]
    assert req["choices"] == [["Retry", "Stop the pipeline"]]
    assert [o["description"] for o in q["options"]][-1] == lands.STOP_SAYS


@pytest.mark.parametrize("where, role, words", [
    ("coder", "coder", "the agent writing the code stopped."),
    ("reviewer", "reviewer", "the agent reviewing the code stopped."),
])
def test_a_blocked_role_is_quoted_in_plain_words(pipe, where, role, words):
    note = Path(pipeline.contract(run(pipe), role)["blocked"])
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("Doing: the export\nStuck on: src/a.py:3\nNeed: the table name\nTried: grep")
    with steps.lock(pipe["card"]):
        pipeline.stop(run(pipe), state(pipe), f"{role}-blocked")
    text = text_of(pipe)
    assert words in text and f"the {role} is blocked" not in text
    assert "Doing: the export\nStuck on: src/a.py:3\nNeed: the table name\nTried: grep" in text
    assert "the agent says above what it needs" in text


def test_a_failing_check_shows_the_command_and_its_output(pipe):
    stuck(pipe)
    text = text_of(pipe)
    assert "is still failing after 3 fix rounds" in text
    assert "pytest -q tests/test_1.py" in text and "FAILED tests/test_1.py" in text


def test_after_one_retry_the_pick_says_to_look_at_the_tab(pipe, monkeypatch):
    monkeypatch.setattr(pipeline, "ONCE", True)  # conftest's asks_at_once turns it off
    s = state(pipe)
    s["retried"] = [[s["step"], s["at"]]]
    with steps.lock(pipe["card"]):
        pipeline.stop(run(pipe), s, "session", "a session ended before its step was done")
    text = text_of(pipe)
    assert "look at the agent's tab first" in text and "(muster already retried this step once)" in text
    assert requests(pipe)[0]["questions"][0]["again"] is True  # hand_up keeps the advice by it


def test_the_root_cause_question_is_plain(bug):
    asked(bug)
    [req] = requests(bug)
    text = req["questions"][0]["text"]
    assert len(req["choices"][0]) <= 3 and CAUSE in text
    assert "should muster fix this, record the evidence in GitHub, or dismiss it?" in text
    assert "Muster would pick Fix it: " in text


def test_a_release_that_can_roll_back_picks_roll_back(deployed):
    asked(deployed)
    [req] = requests(deployed)
    assert req["choices"] == [["Roll back", "Fix it", "Record it", "Dismiss it"]]
    assert "Muster would pick Roll back: " in req["questions"][0]["text"]


@pytest.mark.parametrize("name", ["role-coder", "role-debugger", "role-planner", "role-reviewer", "role-orchestrator"])
def test_every_role_prompt_has_the_plain_words_rules(name):
    text = role_prompt(name)
    assert text.count("- Use small, everyday words.") == 1
    for label in ("Doing:", "Stuck on:", "Need:", "Tried:"):
        assert (label in text) == (name != "role-orchestrator")


def options_of(p):
    [req] = [r for r in requests(p) if r["status"] == "open"]
    return {o["label"]: o["description"] for o in req["questions"][0]["options"]}


@pytest.mark.parametrize("recheck", [False, True])
def test_retry_after_a_failed_plan_publish_starts_no_reviewer(env, monkeypatch, recheck):
    env["card"] = design.launch(env)["card"]
    design.planned(env)
    if recheck:
        design.reviewed(env, ("p1",), ())
        design.planned(env)  # the planner's revision: one recheck reviewer
        assert state(env)["plan_recheck"] and [r["tab"] for r in state(env)["sessions"]] == ["plan-recheck"]
    accept, refusals = publish.publish, [1]

    def once(run, message=None, draft=False, pr_body=None):
        if refusals:
            refusals.pop()
            raise core.CommandError("git push: exit 1\nrejected")
        return accept(run, message, draft, pr_body)
    monkeypatch.setattr(publish, "publish", once)
    design.reviewed(env, ()) if recheck else design.reviewed(env, (), ())
    s = state(env)
    assert s["step"] == "plan-review" and s["code"] == "plan-unpublished"
    assert options_of(env)["Retry"] == pipeline.RETRIES["again"][1]
    seq = s["seq"]
    answer(env, "Retry")
    advance(env)
    s = state(env)
    # the plan was accepted and only task 1's coder started: no reviewer ran again
    assert s["step"] == "coder" and s["seq"] == seq + 1 and [r["role"] for r in s["sessions"]] == ["coder"]


def stopped_at_the_plan_publish(env, monkeypatch, recheck):
    """A plan review that came back clean and whose publish was refused once: the run waits at plan-unpublished."""
    env["card"] = design.launch(env)["card"]
    design.planned(env)
    if recheck:
        design.reviewed(env, ("p1",), ())
        design.planned(env)
    accept, refusals = publish.publish, [1]

    def once(run, message=None, draft=False, pr_body=None):
        if refusals:
            refusals.pop()
            raise core.CommandError("git push: exit 1\nrejected")
        return accept(run, message, draft, pr_body)
    monkeypatch.setattr(publish, "publish", once)
    design.reviewed(env, ()) if recheck else design.reviewed(env, (), ())
    assert state(env)["code"] == "plan-unpublished"


@pytest.mark.parametrize("recheck", [False, True])
def test_a_crash_after_retry_cleared_the_answer_accepts_the_plan_without_a_review(env, monkeypatch, recheck):
    stopped_at_the_plan_publish(env, monkeypatch, recheck)
    real, dead = pipeline.accept_plan, [1]

    def crash(run, state, found):
        if dead:
            dead.pop()
            raise RuntimeError("killed after the answer was cleared")
        return real(run, state, found)
    monkeypatch.setattr(pipeline, "accept_plan", crash)
    answer(env, "Retry")
    with contextlib.suppress(RuntimeError):
        advance(env)
    s = state(env)
    assert s["step"] == "plan-review" and not s["decision"] and s["plan_accepting"]
    seq = s["seq"]
    advance(env)
    s = state(env)
    assert s["step"] == "coder" and s["seq"] == seq + 1 and [r["role"] for r in s["sessions"]] == ["coder"]
    assert not s.get("plan_accepting")


def test_a_plan_sent_back_to_the_planner_is_no_longer_accepting(env):
    env["card"] = design.launch(env)["card"]
    design.planned(env)
    s = state(env)
    s["plan_accepting"] = True
    with steps.lock(env["card"]):
        pipeline.plan_fix(run(env), s, "> fix it")
    assert not state(env).get("plan_accepting")


def test_skip_at_the_branch_review_says_branch_not_task(br):
    built(br)
    with steps.lock(br["card"]):
        pipeline.stop(run(br), state(br), "refused", "x")
    assert options_of(br)["Skip"] == pipeline.SKIPS["skip-branch"][1]


def test_a_conflict_run_offers_no_skip(w):
    land = conflicts_test.ready_to_land(w)
    s = pipeline.load(land["card"])
    assert pipeline.actions(land, s) == ("again", None)
    with steps.lock(land["card"]):
        pipeline.stop(land, s, "refused", "x")
    [req] = decisions.for_run_card(land["card"], "question")
    assert len(req["questions"][0]["options"]) == 2


def test_a_typed_hint_starts_a_fresh_agent(pipe):
    with steps.lock(pipe["card"]):
        pipeline.stop(run(pipe), state(pipe), "publish", "x")
    assert options_of(pipe)["Retry"].endswith(pipeline.HINT)
    seq = state(pipe)["seq"]
    answer(pipe, "Use the fixture.")
    advance(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["seq"] == seq + 1 and s["note"] == "Use the fixture."


def test_a_rounds_detail_that_ends_in_a_period_does_not_double_it(pipe):
    words = pipeline.task_rounds_words(run(pipe), state(pipe), "task-rounds", "the pull request is closed.")
    assert "fix rounds: the pull request is closed. Its check is:" in words
