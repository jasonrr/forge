"""status says which fix round a run's plan is in (#431): a plan has no tasks to count yet."""

import pytest

from tests import steps
from tests.test_status import home, launch, one, pipeline_run  # noqa: F401 - home is a fixture

CID = "t_plan1"


def text_of(**state):
    pipeline_run(CID)
    launch(CID)
    steps.save(CID, {"design": "x.md", "tasks": [], **state})
    return one(CID)["text"]


@pytest.mark.parametrize("step", ["plan", "plan-review"])
def test_a_plan_in_a_fix_round_says_the_round_and_the_limit(home, step):  # noqa: F811
    assert text_of(step=step, plan_rounds=2).endswith(" · plan fix round 2 of 3")


def test_a_retry_at_the_limit_raises_the_limit_it_says(home):  # noqa: F811
    assert text_of(step="plan", plan_rounds=4, plan_rounds_allowed=4).endswith(" · plan fix round 4 of 4")


def test_a_round_an_older_muster_counted_and_never_ran_is_not_said(home):  # noqa: F811
    assert text_of(step="plan-review", plan_rounds=4).endswith(" · plan fix round 3 of 3")


@pytest.mark.parametrize("state", [
    {"step": "plan", "plan_rounds": 0},  # the first plan
    {"step": "plan-review"},  # a record saved before the key existed
    {"step": "coder", "plan_rounds": 2, "tasks": [{"state": "pending"}]},  # the plan is accepted: the tasks count
])
def test_no_fix_round_is_said_for_a_first_plan_or_after_the_plan(home, state):  # noqa: F811
    assert "plan fix round" not in text_of(**state)
