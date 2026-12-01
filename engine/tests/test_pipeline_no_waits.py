"""A stopped session is acted on at the next flush: one retry without asking, and a one-minute idle clock."""
import time

import pytest

from muster import pipeline, progress
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_pipeline_loop import advance, agents, checks, requests, settle, state, to_review
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

RETRIED = pipeline.RETRIED  # read at import, before conftest's asks_at_once empties it


@pytest.fixture(autouse=True)
def retries(asks_at_once, monkeypatch):
    monkeypatch.setattr(pipeline, "RETRIED", RETRIED)


def test_a_session_that_ended_is_retried_once_then_asked_about(pipe):
    seq = state(pipe)["seq"]
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["step"] == "coder" and state(pipe)["seq"] == seq + 1
    assert state(pipe)["decision"] is None and state(pipe)["why"] is None
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])  # the fresh session ends too
    advance(pipe)
    [req] = requests(pipe)
    assert "a session ended before its step was done (muster already retried this step once)" in req["questions"][0]["text"]
    assert state(pipe)["seq"] == seq + 1  # no third session


def test_missing_findings_start_one_fresh_reviewer(pipe):
    to_review(pipe)
    seq = state(pipe)["seq"]
    settle(pipe)  # no findings file
    assert requests(pipe) == [] and state(pipe)["step"] == "review" and state(pipe)["seq"] == seq + 1
    settle(pipe)
    assert len(requests(pipe)) == 1


def test_a_retry_in_one_task_does_not_spend_the_next_tasks(pipe):
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    advance(pipe)
    assert state(pipe)["retried"] == ["coder", 0]
    state_ = state(pipe)
    state_["at"] = 1
    pipeline.save(pipe["card"], state_)
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["retried"] == ["coder", 1]


def test_a_stop_about_the_work_still_asks_at_once(pipe):
    pane = state(pipe)["sessions"][0]["pane"]
    pipe["world"].agents[pane].update(agent_status="blocked", reason=None)
    advance(pipe)
    assert len(requests(pipe)) == 1  # a dialog needs a person: a fresh session would show it again


def test_an_idle_session_with_no_stop_hook_is_taken_as_ended_after_a_minute(pipe, monkeypatch):
    agents(pipe, "idle")
    advance(pipe)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + pipeline.IDLE_AFTER - 1)
    advance(pipe)
    assert checks(pipe) == []
    monkeypatch.setattr(time, "time", lambda: now + pipeline.IDLE_AFTER)
    advance(pipe)
    assert len(checks(pipe)) == 1 and state(pipe)["step"] == "review"


def test_a_tool_since_the_idle_clock_started_restarts_it(pipe, monkeypatch):
    agents(pipe, "idle")
    advance(pipe)
    since = state(pipe)["idle_since"]
    monkeypatch.setattr(progress, "mtimes", lambda card: {"tool": since + 30})
    monkeypatch.setattr(time, "time", lambda: since + pipeline.IDLE_AFTER)
    advance(pipe)
    assert checks(pipe) == [] and state(pipe)["idle_since"] == since + pipeline.IDLE_AFTER
