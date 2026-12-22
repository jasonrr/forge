"""Every row of the engine that Home draws, in tests/contract/states/rows.json: home/states.test.js reads the same file.

A pair is [state, actor], the keys run_state and actor of `muster status --json`; an actor of null means that nobody acts.
A Full access run's pairs are track.ROWS as they stand (track.answer reads ACTORS only for a state that has one actor).
A Sandboxed run's pairs are the ones states.WHY has words for, and the ones an unfinished Record it gives (states.recording).
"""
import itertools
import json
from pathlib import Path

from muster import progress, states, track

FIXTURE = Path(__file__).resolve().parent / "contract" / "states" / "rows.json"
SAY = "update engine/tests/contract/states/rows.json, then home/states.js"


def listed(kind):
    rows = [tuple(pair) for pair in json.loads(FIXTURE.read_text())[kind]]
    assert len(rows) == len(set(rows)), f"{kind}: a pair is there twice"
    return set(rows)


def recording():
    """The pairs while a move to recorded has not finished: the engine goes on, or the human after too many tries."""
    start = {a for a, b, _ in states.MOVES if b == "recorded"}
    who = {states.recording({"next": {"to": "recorded", "effects": ["record_check"], "done": [], "tries": tries}})[0]
           for tries in (0, states.TRIES)}
    return set(itertools.product(start, who))


def test_the_full_access_rows_are_track_s():
    assert listed("full-access") == set(track.ROWS), SAY


def test_the_sandboxed_rows_are_the_state_table_s():
    assert listed("sandboxed") == set(states.WHY) | recording(), SAY


def test_no_actor_of_the_state_table_is_left_out():
    """states.WHY is a table of words. So each actor the state table can give, by any mix of all the facts, must be in it too.
    progress.who_acts also makes the human the actor of a state in progress.HELD_BY_OTHERS while a request is open."""
    mixes = [dict(zip(states.FACTS, mix)) for mix in itertools.product(*states.FACTS.values())]
    given = {(s["name"], states.acts(s["name"], s["actor"], facts)) for s in states.STATES for facts in mixes}
    given |= {(state, "human") for state in progress.HELD_BY_OTHERS}
    assert given - listed("sandboxed") == set(), SAY
