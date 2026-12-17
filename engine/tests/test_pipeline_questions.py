"""pipeline questions: every Pipeline and Root cause question says what is stuck and why in plain words, with at most
three choices and the one muster would pick."""

from pathlib import Path

import pytest

import muster.lands as lands
import muster.pipeline as pipeline
from tests import steps
from tests.test_pipeline_bug import CAUSE, asked, bug, deployed  # noqa: F401 - fixtures
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import pipe, requests, run, state, stuck  # noqa: F401 - fixtures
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
    assert "What you need to decide: should muster fix this?" in text and "Muster would pick Fix it: " in text


def test_a_release_that_can_roll_back_picks_roll_back(deployed):
    asked(deployed)
    [req] = requests(deployed)
    assert req["choices"] == [["Roll back", "Fix it", "Leave it"]]
    assert "Muster would pick Roll back: " in req["questions"][0]["text"]


@pytest.mark.parametrize("name", ["role-coder", "role-debugger", "role-planner", "role-reviewer", "role-orchestrator"])
def test_every_role_prompt_has_the_plain_words_rules(name):
    text = role_prompt(name)
    assert text.count("- Use small, everyday words.") == 1
    for label in ("Doing:", "Stuck on:", "Need:", "Tried:"):
        assert (label in text) == (name != "role-orchestrator")


def test_a_rounds_detail_that_ends_in_a_period_does_not_double_it(pipe):
    words = pipeline.task_rounds_words(run(pipe), state(pipe), "task-rounds", "the pull request is closed.")
    assert "fix rounds: the pull request is closed. Its check is:" in words
