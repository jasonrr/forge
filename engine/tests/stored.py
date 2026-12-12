"""A run's stored state, written by hand for a test. In the engine only states.move writes the name."""
import json
import time

from muster import runs, states


def put(card, name):
    """Store the state name for the test's run, as a run that reached this state before the test began."""
    old = states.stored(card) or {}
    states.write_state(card, name=name, since=old.get("since", time.time()), count=old.get("count", 0), next=None)
    with states.lock(card):
        runs.save_key(card, "carried", True)


def make(card, record, name="finished"):
    """The run.json of a run that a test fakes in status.records, with the stored state name (role coder)."""
    path = runs.run_dir(card) / "run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"role": "coder", "launched": True, **record}))
    put(card, name)


def block(card, kind="needs_input", text="blocked"):
    """Block the test's run as the set_card effect does (None as kind clears it)."""
    states.block(card, None if kind is None else {"kind": kind, "text": text})
