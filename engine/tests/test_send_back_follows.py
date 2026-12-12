"""A send-back finds its builder's worktree at the branch's newest commit on GitHub (issue 227). Real git, as
test_outside_push; only the typing of the prompt is a fake."""

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.runs as runs
from tests.test_outside_push import at, outside, push  # noqa: F401 - outside: fixture
from tests.test_runs import CARD, PR, board  # noqa: F401 - board: fixture


@pytest.fixture
def send(outside, monkeypatch):
    """Sends one confirmed feedback request; returns the worktree's commit at the moment the prompt is typed."""
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    typed = []
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: typed.append(at(outside)))

    def send():
        rid = decisions.create("feedback", CARD, status="answered", answer={"action": "send"}, feedback="Fix it.",
                               head="x", cycle=1, pr=PR["url"])["id"]
        decisions.execute(rid)
        assert decisions.load(rid)["outcome"] == decisions.DELIVERED
        return typed[0]
    return send


def test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed(outside, send):
    new = push(outside)
    assert send() == new


def test_the_worktree_follows_in_any_state_the_send_types_into(outside, send):
    outside["board"]["agent"] = "done"
    new = push(outside)
    assert send() == new


def test_the_worktree_of_an_agent_at_work_stays(outside, send):
    outside["board"]["agent"] = "working"
    push(outside)
    assert send() == outside["old"]


def test_the_worktree_of_an_agent_in_an_unknown_state_stays(outside, send):
    outside["board"]["agent"] = "unknown"
    push(outside)
    assert send() == outside["old"]


def test_a_worktree_that_cannot_follow_is_logged_and_the_send_goes_on(outside, send, monkeypatch):
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    (outside["tree"] / "more").write_text("mine")
    push(outside)
    assert send() == outside["old"]
    assert len(said) == 1 and said[0].startswith(f"{CARD} send-back: ")
