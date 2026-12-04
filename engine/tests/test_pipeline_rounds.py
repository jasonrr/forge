"""pipeline rounds: a task keeps the fix rounds it used and the fix rounds it is allowed as two numbers."""

from muster import pipeline
from tests.test_pipeline_loop import advance, answer, requests, state, stuck
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures


def test_retry_raises_the_rounds_allowed_and_keeps_the_rounds_used(pipe):
    stuck(pipe)
    assert state(pipe)["tasks"][0]["rounds"] == pipeline.MAX_ROUNDS
    answer(pipe, "Retry")
    advance(pipe)
    s = state(pipe)
    task = s["tasks"][0]
    assert task["rounds"] == pipeline.MAX_ROUNDS + 1 and task["rounds_allowed"] == pipeline.MAX_ROUNDS + 1
    assert s["step"] == "coder"


def test_a_task_saved_before_rounds_allowed_still_stops_and_retries(pipe):
    stuck(pipe)
    s = state(pipe)
    s["tasks"][0]["rounds"] = pipeline.MAX_ROUNDS + 1  # as the old code left it
    s["tasks"][0].pop("rounds_allowed", None)
    pipeline.save(pipe["card"], s)
    assert len(requests(pipe)) == 1
    answer(pipe, "Retry")
    advance(pipe)
    s = state(pipe)
    task = s["tasks"][0]
    assert s["step"] == "coder" and task["rounds_allowed"] >= task["rounds"] - 1
