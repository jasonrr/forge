"""move crash walk: muster dies at every kill point of every move of states.MOVES, made by its walk in
tests/test_state_walk.py. Point 0 is right after the move's next is saved; point i right after effect i and its done
save. After each death one flush (runs.flush, then inbox.sweep) finishes the move: the stored state then names the
state the records read, next is null, and the run has no second open request of one kind.

A pair with no move through states.move fails its point 0: the code makes that move with no stored next to finish.
"""
import inspect

import pytest

import muster.states as states
from tests import test_state_walk
from tests.test_conflicts import w  # noqa: F401
from tests.test_crash_walk import Died, again, one
from tests.test_orchestrator_build import yb  # noqa: F401 - fixtures the walks use, and the fixtures they use
from tests.test_pipeline_branch import br  # noqa: F401
from tests.test_pipeline_bug import bug  # noqa: F401
from tests.test_pipeline_design import env  # noqa: F401
from tests.test_pipeline_loop import pipe  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401
from tests.test_runs import clone, machine  # noqa: F401
from tests.test_state_walk import not_live, recommended_run, revising_run, rship, ship, skipped, stopped, yship  # noqa: F401

PAIRS = sorted({(a, b) for a, b, _ in states.MOVES})
KILLS = range(9)
KNOWN = {  # pair -> the issue: the code makes this move with no states.move, so its point 0 is xfail(strict)
}
CASES = [pytest.param(pair, k, id=f"{'-'.join(pair)}-{k}", marks=[pytest.mark.xfail(
    strict=True, raises=AssertionError, reason=KNOWN[pair])] if k == 0 and pair in KNOWN else [])
    for pair in PAIRS for k in KILLS]


def killer(monkeypatch, a, b, k):
    """Patch states.finish to raise Died at kill point k of the first move a -> b. Returns the killed card and the first match, each in a list."""
    real_finish, real_write = states.finish, states.write_state
    killed = []
    matched = []

    def finish(card):
        state = states.stored(card) or {}
        pending = state.get("next")
        if matched or pending is None or pending["to"] != b or a not in ("any", state.get("name")):
            return real_finish(card)
        matched.append((card, pending["n"], len(pending["effects"])))
        if k == 0:
            killed.append(card)
            raise Died("muster died after next was saved")

        def write_state(card_, **fields):
            real_write(card_, **fields)
            nxt = fields.get("next")
            if card_ == card and nxt and "inflight" not in nxt and len(nxt["done"]) == k:
                killed.append(card)
                raise Died(f"muster died after effect {k}")
        monkeypatch.setattr(states, "write_state", write_state)
        try:
            return real_finish(card)
        finally:
            monkeypatch.setattr(states, "write_state", real_write)
    monkeypatch.setattr(states, "finish", finish)
    return killed, matched


@pytest.mark.parametrize(("pair", "k"), CASES)
def test_a_death_at_each_kill_point_is_finished_by_the_next_flush(pair, k, request, monkeypatch):
    if why := test_state_walk.NOT_WALKED.get(pair) or test_state_walk.DIFFERS.get(pair):
        pytest.skip(str(why))
    walk = getattr(test_state_walk, test_state_walk.WALKED[pair])
    args = {name: request.getfixturevalue(name) for name in inspect.signature(walk).parameters}
    killed, matched = killer(monkeypatch, *pair, k)
    try:
        walk(**args)
    except Died:
        pass
    assert matched, f"{walk.__name__} never made the move {pair[0]} > {pair[1]} through states.move"
    [(card, number, effects)] = matched
    assert set(range(effects + 1)) <= set(KILLS), (pair, effects, KILLS)
    if k > effects:
        pytest.skip("past the move's last effect")
    assert killed, f"{pair} did not interrupt at point {k}"
    again()
    stored, facts = states.stored(card), states.facts(states.read(card))
    assert stored["count"] >= number, (stored, number)
    assert stored["next"] is None and states.fits(stored["name"], facts), (stored, facts)
    one({"card": card})


def test_every_move_has_a_kill_point():
    """Each pair of MOVES has a walk, so its point 0 runs (and fails when no kill fires), or a named reason not to.
    Read from the tables, not from the other cases' outcomes: pytest-xdist runs those on other workers."""
    allowed = {**test_state_walk.NOT_WALKED, **test_state_walk.DIFFERS, **KNOWN}
    bad = [p for p in PAIRS if p not in allowed and p not in test_state_walk.WALKED]
    assert not bad, bad
