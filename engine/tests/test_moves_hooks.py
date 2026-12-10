"""Hook events move a Sandboxed run through states.move: a busy lock leaves the event in the outbox, an old one is a run
problem, and a role run's done event stores finished."""

import json
import time

import muster.adhoc as adhoc
import muster.core as core
import muster.runs as runs
from tests import steps
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, board, fire, run1  # noqa: F401 - fixtures

PR = {"url": "https://github.com/o/r/pull/7", "state": "OPEN", "headRefOid": "abc", "baseRefName": "main",
      "isDraft": False}


def working(coder):
    core.save_json(coder["dir"] / "run.json", {**coder["run"], "state": {"name": "working", "since": time.time(),
                                                                          "count": 0, "next": None}})


def stored(card):
    return runs.load(card)["state"]["name"]


def test_a_blocked_note_waits_in_the_outbox_for_a_busy_lock_then_moves_to_asking(board, coder, monkeypatch):
    working(coder)
    fire(monkeypatch, "session-end")
    with steps.elsewhere(coder["dir"]):
        runs.drain(CARD)
    assert len(runs.pending(CARD)) == 1
    assert stored(CARD) == "working"
    assert board["cards"][CARD] == "ready"
    runs.flush()
    assert not runs.pending(CARD)
    assert stored(CARD) == "asking"
    assert board["cards"][CARD] == "blocked"


def test_an_entry_over_600_seconds_old_is_one_outbox_problem(board, coder, monkeypatch):
    working(coder)
    fire(monkeypatch, "session-end")
    [path] = runs.pending(CARD)
    core.save_json(path, {**json.loads(path.read_text()), "at": int(time.time()) - 601})
    monkeypatch.setattr(adhoc, "deliver", lambda run, entry: (_ for _ in ()).throw(core.CommandError("down")))
    runs.drain(CARD)
    runs.drain(CARD)  # the same entry again: one problem
    assert [p["kind"] for p in runs.load(CARD)["problems"]] == ["outbox"]


def test_a_role_runs_done_event_stores_finished(board, coder, monkeypatch):
    working(coder)
    board["prs"] = [PR]
    fire(monkeypatch, "stop")
    runs.drain(CARD)
    assert board["cards"][CARD] == "done"
    assert stored(CARD) == "finished"
