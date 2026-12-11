"""A role run's wait cards open and close through states.move (design
docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md): the idle page and the coder's question move the
stored state to asking, and the human's answer moves it back. conftest's state_problems guard also fails a test here
when a step changes the records with no move."""

import json
import time

import muster.runs as runs
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, block_text, board, fire, run1  # noqa: F401 - fixtures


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
    runs.flush()  # its delivery opens the wait card


def test_a_blocked_coder_left_idle_moves_to_asking(board, coder):
    idle_page(board, coder)
    assert board["blocks"] == {"t_wait1": 1}
    assert block_text(board, "t_wait1").startswith(
        "The agent has been idle for 10 minutes and is not finished: the coder is blocked: The brief names")
    problems = [p for p in runs.load(CARD).get("problems") or [] if p["kind"] == "differs"]
    assert stored() == "asking", f"run problems {problems}"
