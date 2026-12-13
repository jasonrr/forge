"""A role run's waits open and close through states.move (design
docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md): the idle page and the coder's question move the
stored state to asking, and the human's answer moves it back. conftest's state_problems guard also fails a test here
when a step changes the records with no move."""

import json
import time

import muster.core as core
import muster.decisions as decisions
import muster.progress as progress
import muster.runs as runs
import muster.states as states
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, board, fire, run1  # noqa: F401 - fixtures


def stored():
    return runs.load(CARD)["state"]["name"]


def idle_page(board, coder):
    """A coder that wrote BLOCKED.md and stays idle past ten minutes: four real flushes open its idle page."""
    (coder["tree"] / "BLOCKED.md").write_text("The brief names a table that does not exist.\n")
    board["agent"] = "idle"
    runs.flush()  # adopt: the coder fixture's run has no stored state yet, so the records give it working
    assert stored() == "working"
    runs.flush()
    idle = coder["dir"] / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()  # reconcile queues the idle event
    runs.flush()  # its delivery opens the wait


def test_a_blocked_coder_left_idle_moves_to_asking(board, coder):
    idle_page(board, coder)
    [wait] = decisions.waits()
    assert wait["detail"].startswith(
        "The agent has been idle for 10 minutes and is not finished: the coder is blocked: The brief names")
    problems = [p for p in runs.load(CARD).get("problems") or [] if p["kind"] == "differs"]
    assert stored() == "asking", f"run problems {problems}"


def test_the_coders_question_moves_to_asking(board, coder, monkeypatch):
    runs.flush()  # adopt: working
    assert stored() == "working"
    fire(monkeypatch, "notification", message="Claude needs your permission")
    runs.flush()
    assert decisions.wait(CARD)["detail"] == "Claude needs your permission"
    assert stored() == "asking"


def test_the_coders_question_keeps_its_questions_on_the_wait(board, coder):
    runs.flush()  # adopt: working
    runs.enqueue(CARD, "notification", "The agent asks you.",
                 ask=[{"question": "Which table?", "options": [{"label": "orders", "description": "The orders table."}]}])
    runs.drain(CARD)
    assert stored() == "asking"
    [question] = decisions.wait(CARD)["ask"]
    assert question == {"question": "Which table?", "options": [{"label": "orders", "description": "The orders table."}]}


def test_a_revising_coders_question_moves_to_asking_and_its_answer_back_to_revising(board, coder, monkeypatch):
    core.save_json(coder["dir"] / "run.json", {**coder["run"], "state": {"name": "revising", "since": time.time(),
                                                                          "count": 0, "next": None}, "carried": True})
    board["cards"][CARD] = "done"
    progress.touch(CARD, "launched")  # makes the activity folder
    progress.touch(CARD, "revision")  # a send-back reached the agent: the records read revising
    fire(monkeypatch, "notification", message="Claude needs your permission")
    runs.drain(CARD)
    assert decisions.wait(CARD)
    assert stored() == "asking"
    fire(monkeypatch, "prompt", prompt="Yes, go on.")
    runs.drain(CARD)
    assert decisions.wait(CARD) is None
    assert stored() == "revising"


def test_the_answer_after_the_idle_page_moves_back_to_working(board, coder, monkeypatch):
    idle_page(board, coder)
    assert stored() == "asking"
    (coder["tree"] / "BLOCKED.md").unlink()
    board["agent"] = "working"
    fire(monkeypatch, "prompt", prompt="The table is called orders.")  # the human's answer reaches the agent
    runs.flush()
    assert decisions.wait(CARD) is None
    assert stored() == "working"


def test_a_prompt_after_the_session_ended_leaves_the_run_asking(board, coder, monkeypatch):
    runs.flush()  # adopt: working
    fire(monkeypatch, "session-end")
    runs.drain(CARD)
    assert stored() == "asking" and states.blocked(CARD)["kind"] == "needs_input"
    # The hook drops a prompt with no wait open and nothing queued; a prompt queued behind another event is kept
    runs.enqueue(CARD, "prompt", "the human typed to the agent")
    runs.drain(CARD)  # the blocked run still asks, and no wait was open: nothing moves
    assert stored() == "asking" and states.blocked(CARD)["kind"] == "needs_input"
