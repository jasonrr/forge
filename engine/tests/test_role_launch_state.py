"""A role run is stored from its launch, as a pipeline is (design
docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md): launching, then working once launched is saved, and a
failed launch's recover moves launch-failed to working. adopt stays only for runs that were live at a deploy."""

import pytest

import muster.core as core
import muster.runs as runs
import muster.states as states
from tests.test_role_runs import coder, launch, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, board, calls, clone, fire, recover, run1  # noqa: F401 - fixtures


def test_a_role_launch_stores_working_from_launching(board, clone, srt):
    run = launch(clone)
    state = states.stored(run["card"])
    assert state["name"] == "working" and state["count"] == 1 and state["next"] is None
    runs.flush()  # adopt finds a stored state and leaves it
    assert states.stored(run["card"])["count"] == 1


def test_a_failed_role_launch_stores_launch_failed_and_recover_moves_it_to_working(board, clone, srt):
    board["world"].prompt = "lost"
    with pytest.raises(core.LaunchError, match="launch failed at prompt"):
        launch(clone)
    assert states.stored("t_wait1")["name"] == "launch-failed"
    assert board["cards"]["t_wait1"] == "blocked"
    board["world"].prompt = "working"
    assert recover("t_wait1", resend=True) == 0
    assert states.stored("t_wait1")["name"] == "working"
    assert board["cards"]["t_wait1"] == "ready" and len(calls(board, "unblock")) == 1


def test_recover_refuses_a_role_run_whose_session_ended_and_it_stays_asking(board, coder, monkeypatch, capsys):
    runs.flush()  # adopt: the coder fixture's run has no stored state yet, so the records give it working
    fire(monkeypatch, "session-end")
    runs.drain(CARD)
    assert states.stored(CARD)["name"] == "asking" and board["cards"][CARD] == "blocked"
    assert recover(CARD, resend=True) == 1  # a needs_input block is a session that ended, not a launch to resume
    assert "only a run at work or one blocked by a launch failure" in capsys.readouterr().err
    assert states.stored(CARD)["name"] == "asking" and board["cards"][CARD] == "blocked"
