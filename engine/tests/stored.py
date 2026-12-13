"""A run's stored state, written by hand for a test. In the engine only states.move writes the name."""
import json
import time

from muster import config, decisions, runs, states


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
    """Block the test's run as the set_blocked effect does (None as kind clears it)."""
    states.block(card, None if kind is None else {"kind": kind, "text": text})


def wait(card, opened="asked", detail="The agent is waiting for you.", copy=None, key=None):
    """An open wait of the test's run, as events.open_wait leaves one. copy: the id of the card that an older muster
    posted beside it ("card")."""
    return decisions.create(decisions.WAIT, card, opened=opened, detail=detail, key=key or f"{card}:wait:1",
                            title="", ask=None, run={}, **({"card": copy} if copy else {}))


def waits(card):
    """The status of each wait the run ever had, oldest first: open, or done once it is closed."""
    found = [r for r in decisions.read_all(False, waits=True) + decisions.read_all(True, waits=True)
             if r["kind"] == decisions.WAIT and r["run_card"] == card]
    return [r["status"] for r in sorted(found, key=lambda r: r["created_at"])]


def break_waits(monkeypatch, times):
    """The next `times` waits cannot be written. Returns the list of the tries that failed."""
    real, failed = decisions.create, []

    def create(kind, *args, **fields):
        if kind == decisions.WAIT and len(failed) < times:
            failed.append(fields.get("detail"))
            raise OSError("the wait is not written")
        return real(kind, *args, **fields)
    monkeypatch.setattr(decisions, "create", create)
    return failed


def cards_of(rows, comments=None, bodies=None):
    """The card dicts files_backend.cards returns, from a test board's rows (id, title, status, key, block kind)."""
    comments, bodies = comments or {}, bodies or {}
    return [{"id": card, "title": title, "body": bodies.get(card), "status": status, "assignee": None, "created_at": 0,
             "created_by": "", "key": key, "block_kind": kind, "kinds_blocked": [], "events": 0,
             "comments": [{"body": text, "created_at": 0} for text in comments.get(card, [])]}
            for card, title, status, key, kind in rows]


def old_card(card, status="ready", key=None, text=None, kind=None, title="", folder="muster", created_at=0):
    """The file of a card as an older muster left it under <data dir>/cards/<folder>/: nothing writes one now. text: its
    last comment."""
    path = config.data_dir() / "cards" / folder / f"{card}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "id": card, "title": title, "body": "", "status": status, "assignee": None, "created_at": created_at,
        "created_by": "muster", "key": key, "block_kind": kind, "kinds_blocked": [kind] if kind else [], "events": 0,
        "comments": [] if text is None else [{"body": text, "created_at": created_at}]}))
    return card
