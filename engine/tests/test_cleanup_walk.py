"""The cleanup walk: every stored state of states.STATES goes through the real cleanup pass, and the table below says
what cleanup does with that state's worktree. A state the table lacks fails test_every_state_is_walked: a new state
cannot ship until someone says whether its run still holds its worktree (states.holds_worktree; #674, #673)."""
import pytest

from muster import cleanup, progress, states
from tests import steps, stored
from tests.test_cleanup import (  # noqa: F401  (world and cleanup_state are fixtures)
    cleanup_requests,
    cleanup_state,
    launched,
    removes,
    tap,
    unfinished,
    window,
    world,
)

HOLDS = "holds"  # the run holds its worktree: nothing is removed and nobody is asked
FREE = "free"    # it holds nothing: a merged clean worktree is removed, and unsaved work asks the person
# Every name of states.STATES. "asking+revision" is asking with a revision due (it stands ended, and still holds).
WALK = {
    "gone": FREE, "launching": HOLDS, "launch-failed": HOLDS, "working": HOLDS, "asking": HOLDS, "stopped": FREE,
    "recorded": FREE, "dismissed": FREE, "deciding-merge": HOLDS, "finished": FREE, "finished-skipped": FREE,
    "recommended": FREE, "revising": HOLDS, "merging": FREE, "merged": FREE, "not-released": FREE, "releasing": FREE,
    "live": FREE, "not-live": FREE,
}
# The table reads the stored name of a run with no pipeline. Two names also depend on a fact, and each has its own case:
# asking with a revision due stands ended and still holds; merging at the pipeline step build stands active and holds.
FACT_CASES = {"asking+revision": HOLDS, "merging+build": HOLDS}
CASES = [*WALK, *FACT_CASES]


def at_build(card):
    """A pipeline whose step is build, so states.standing reads merging as active."""
    steps.save(card, {"step": "deciding-merge", "pr": "u", "tasks": []})


def put(world, case):
    """Store the state by hand, with what makes it stand as it does in a real run."""
    name = case.split("+")[0]
    launched(world, name)
    if name in states.BLOCKED:
        stored.block("t_1", "capability", "by hand")
    if name == "revising" or case.endswith("+revision"):
        d = progress.activity("t_1")
        d.mkdir(parents=True, exist_ok=True)
        (d / "revision").write_text("")
    if name == "asking":
        stored.wait("t_1")
    if case.endswith("+build"):
        at_build("t_1")
    return FACT_CASES.get(case, WALK[name])


def test_every_state_is_walked():
    assert {s["name"] for s in states.STATES} == set(WALK)


@pytest.mark.parametrize("case", CASES)
def test_the_rule_matches_the_table(world, case):
    assert states.holds_worktree("t_1") is False  # no stored state yet
    want = put(world, case)  # on its own line: the state must be stored before the rule is read
    assert states.holds_worktree("t_1") is (want == HOLDS)


@pytest.mark.parametrize("case", CASES)
def test_a_merged_clean_worktree(world, case):
    """The removal guard: removed exactly when the run holds nothing."""
    want = put(world, case)
    window(world, runs=12)
    assert cleanup_requests() == []
    assert (removes(world) == []) is (want == HOLDS)


@pytest.mark.parametrize("case", CASES)
def test_merged_work_that_cannot_be_preserved(world, monkeypatch, case):
    """The warning path: the person is asked exactly when the run holds nothing; nothing is ever removed."""
    want = put(world, case)
    world.status = " M b.py\n"
    monkeypatch.setattr(cleanup, "unpreservable", lambda path, rest: "cannot preserve: b.py is marked assume-unchanged")
    window(world, runs=12)
    assert removes(world) == []
    assert [r["choices"] for r in cleanup_requests()] == ([] if want == HOLDS else [[["Keep it"]]])


@pytest.mark.parametrize("case", [c for c in CASES if c != "gone"])
def test_back_up_and_remove_answered_after_the_state_changed(world, case):
    """answered(): a tap on Back up and remove archives the run exactly when it holds nothing by then."""
    launched(world, "finished")
    unfinished(world)
    window(world, runs=12)
    (req,) = cleanup_requests()
    want = put(world, case)
    got = tap(req["id"], "Back up and remove")
    assert (got["status"], got["outcome"]) == (("stale", cleanup.LIVE) if want == HOLDS else ("done", cleanup.REMOVING))
