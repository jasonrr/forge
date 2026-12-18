"""pipeline rounds: a task or a plan keeps the fix rounds it used and the fix rounds it is allowed as two numbers."""

from pathlib import Path

from muster import pipeline
from tests import steps
from tests.test_pipeline_design import dz, env, run  # noqa: F401 - fixtures
from tests.test_pipeline_loop import (
    advance,
    answer,
    pipe,  # noqa: F401 - fixture
    requests,
    settle,
    state,
    stuck,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures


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
    steps.save(pipe["card"], s)
    assert len(requests(pipe)) == 1
    answer(pipe, "Retry")
    advance(pipe)
    s = state(pipe)
    task = s["tasks"][0]
    assert s["step"] == "coder" and task["rounds_allowed"] >= task["rounds"] - 1


def test_retry_after_another_stop_in_the_last_round_counts_no_new_round(pipe):
    pipe["fail"] = "E assert 1 == 2"
    for _ in range(pipeline.MAX_ROUNDS):
        settle(pipe)
    pipe["fail"], pipe["refuse"] = None, 1
    settle(pipe)  # the last round passes its check, and the push is refused
    assert state(pipe)["code"] == "publish" and state(pipe)["tasks"][0]["rounds"] == pipeline.MAX_ROUNDS
    answer(pipe, "Retry")
    advance(pipe)
    task = state(pipe)["tasks"][0]
    assert task["rounds"] == pipeline.MAX_ROUNDS and "rounds_allowed" not in task


def test_retry_after_another_stop_in_the_last_plan_round_counts_no_new_round(dz):
    for _ in range(pipeline.MAX_ROUNDS):
        settle(dz)  # no plan file: one fix round each
    Path(pipeline.contract(run(dz), "planner")["blocked"]).write_text("The design names no table.\n")
    settle(dz)  # the last round's planner stops for another reason
    assert len(requests(dz)) == 1 and state(dz)["plan_rounds"] == pipeline.MAX_ROUNDS
    answer(dz, "Retry")
    advance(dz)
    s = state(dz)
    assert s["step"] == "plan" and s["plan_rounds"] == pipeline.MAX_ROUNDS and "plan_rounds_allowed" not in s
