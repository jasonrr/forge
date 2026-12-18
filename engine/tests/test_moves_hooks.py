"""Hook events move a Sandboxed run through states.move: a busy lock leaves the event in the outbox, an old one is a run
problem, and a role run's done event stores finished."""

import json
import time

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.events as events
import muster.launcher as launcher
import muster.runs as runs
import muster.states as states
from tests import steps
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, fire, machine, run1  # noqa: F401 - fixtures

PR = {"url": "https://github.com/o/r/pull/7", "state": "OPEN", "headRefOid": "abc", "baseRefName": "main",
      "isDraft": False}


def working(coder):
    core.save_json(coder["dir"] / "run.json", {**coder["run"], "state": {"name": "working", "since": time.time(),
                                                                          "count": 0, "next": None}, "carried": True})


def stored(card):
    return runs.load(card)["state"]["name"]


def test_a_blocked_note_waits_in_the_outbox_for_a_busy_lock_then_moves_to_asking(machine, coder, monkeypatch):
    working(coder)
    fire(monkeypatch, "session-end")
    with steps.elsewhere(coder["dir"]):
        runs.drain(CARD)
    assert len(runs.pending(CARD)) == 1
    assert stored(CARD) == "working"
    assert states.blocked(CARD) is None
    runs.flush()
    assert not runs.pending(CARD)
    assert stored(CARD) == "asking"
    assert states.blocked(CARD)["kind"] == "needs_input"


def test_an_entry_over_600_seconds_old_is_one_outbox_problem(machine, coder, monkeypatch):
    working(coder)
    fire(monkeypatch, "session-end")
    [path] = runs.pending(CARD)
    core.save_json(path, {**json.loads(path.read_text()), "at": int(time.time()) - 601})
    monkeypatch.setattr(adhoc, "deliver", lambda run, entry: (_ for _ in ()).throw(core.CommandError("down")))
    runs.drain(CARD)
    runs.drain(CARD)  # the same entry again: one problem
    assert [p["kind"] for p in runs.load(CARD)["problems"]] == ["outbox"]


def test_a_role_runs_done_event_stores_finished(machine, coder, monkeypatch):
    working(coder)
    machine["prs"] = [PR]
    fire(monkeypatch, "stop")
    runs.drain(CARD)
    assert stored(CARD) == "finished" and states.blocked(CARD) is None


def test_the_outbox_problem_is_cleared_when_the_queue_empties(machine, coder, monkeypatch):
    working(coder)
    fire(monkeypatch, "session-end")
    [path] = runs.pending(CARD)
    core.save_json(path, {**json.loads(path.read_text()), "at": int(time.time()) - 601})
    real = adhoc.deliver
    down = {"on": True}

    def deliver(run, entry):
        if down["on"]:
            raise core.CommandError("down")
        return real(run, entry)
    monkeypatch.setattr(adhoc, "deliver", deliver)
    runs.drain(CARD)
    assert [p["kind"] for p in runs.load(CARD)["problems"]] == ["outbox"]
    down["on"] = False
    runs.drain(CARD)
    assert not runs.pending(CARD)
    assert not runs.load(CARD).get("problems")


def test_a_wait_that_fails_to_open_keeps_the_hook_event(machine, coder, monkeypatch):
    core.save_json(coder["dir"] / "run.json", {**coder["run"], "state": {"name": "revising", "since": time.time(),
                                                                          "count": 0, "next": None}, "carried": True})
    monkeypatch.setattr(events, "open_wait", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(core.CommandError, match="no wait opened"):
        events.moved(CARD, ("revising",), "asking", {"detail": "The coder is blocked: x.", "key": "k"}, ["open_wait"])


def test_moved_reads_the_stored_state_under_the_lock(machine, coder, monkeypatch):
    working(coder)
    held = []
    real = states.stored
    monkeypatch.setattr(states, "stored", lambda card: held.append(launcher.holds(runs.run_dir(card))) or real(card))
    events.moved(CARD, ("working",), "asking", {"status": "blocked", "text": "x"}, ["set_blocked"])
    assert held and held[0] is True
