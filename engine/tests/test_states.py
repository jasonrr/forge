"""states: the table has one state per mix, and name() reads it."""
import itertools

import pytest

from muster import states

WORKING = {"kind": "P", "card": "ready", "launched": "yes", "step": "work", "ask": "no", "build": "none",
           "revising": "no", "change": "none"}
FINISHED = {**WORKING, "card": "done", "step": "finished"}


def mixes():
    for values in itertools.product(*states.FACTS.values()):
        yield dict(zip(states.FACTS, values))


def matches(alt, mix):
    return all(mix[k] in allowed for k, allowed in alt.items())


def test_no_mix_fits_two_states():
    for mix in mixes():
        fits = [s["name"] for s in states.STATES if any(matches(a, mix) for a in s["when"])]
        assert len(fits) <= 1, (mix, fits)


def test_each_alternative_names_its_state():
    for state in states.STATES:
        for alt in state["when"]:
            mix = next((m for m in mixes() if matches(alt, m)), None)
            assert mix is not None, (state["name"], alt)
            assert states.name(mix)[0] == state["name"]


def test_a_state_that_is_not_an_end_names_who_acts_next():
    ends = {s["name"] for s in states.STATES if s["actor"] is None}
    assert ends == {"gone", "stopped", "recorded", "dismissed"}


def test_an_unbuilt_state_has_an_issue_and_no_alternative():
    unbuilt = [s for s in states.STATES if s["unbuilt"]]
    assert [(s["name"], s["unbuilt"], s["when"]) for s in unbuilt] == [("recorded", 385, [])]
    assert all(s["when"] for s in states.STATES if not s["unbuilt"])


def test_moves_join_states():
    names = {s["name"] for s in states.STATES}
    for src, dst, _ in states.MOVES:
        assert src in names | {"any"}
        assert dst in names
    froms = {m[0] for m in states.MOVES}
    for s in states.STATES:
        if s["actor"]:
            assert s["name"] in froms, s["name"]


@pytest.mark.parametrize("mix", [
    {**WORKING, "card": "done"},
    {**WORKING, "step": "finished"},
    {**FINISHED, "build": "queued"},
    {**WORKING, "step": "conclude"},
    {**WORKING, "card": "blocked"},
])
def test_illegal_mixes(mix):
    assert states.name(mix) == (None, None, "illegal")


def test_stuck():
    assert states.name(WORKING, 899)[2] is None
    assert states.name(WORKING, 900) == ("working", "session", "stuck")
    asking = {**WORKING, "ask": "human"}
    assert states.name(asking, 10**6)[2] is None
    assert states.name({**WORKING, "ask": "agent"}, 600)[2] == "stuck"
    assert states.name(FINISHED, 3600)[2] == "stuck"
    assert states.name({**FINISHED, "build": "left-open"}, 3600)[2] is None
    revising = {**FINISHED, "revising": "yes"}
    assert states.name(revising, 900)[2] == "stuck"
    assert states.name({**revising, "ask": "human"}, 900)[2] is None
    deciding = {**WORKING, "step": "build"}
    assert states.name(deciding, 600)[2] == "stuck"
    waiting = {**deciding, "build": "waiting"}
    assert states.name(waiting, 600)[2] is None
    assert states.name(waiting, 3600)[2] == "stuck"


def test_said():
    line = states.said(None, "illegal", {**WORKING, "card": "done"}, 0)
    assert "No run state fits" in line and "run card done" in line
    assert "working for 16 min" in states.said("working", "stuck", WORKING, 960)
