"""cards: what is left of the small board cards about a run: the key of an old review card, a card's status, and the
one-time carry of the cards an older muster posted into run.json."""

import json
import sqlite3
import time

from . import config, core


def review_key(key):
    """(run card, commit, cycle or None) of a review card's key `review:<run card>:<commit>[:<cycle>]`, else None."""
    parts = (key or "").split(":")
    return (parts[1], parts[2], parts[3] if len(parts) == 4 else None) if parts[0] == "review" and len(parts) in (3, 4) else None


def status(card):
    return json.loads(core.kanban("show", card, "--json"))["task"]["status"]


def expect(card, want, event):
    got = status(card)
    if got != want:
        raise core.CommandError(f"{event}: card {card} read back {got}, wanted {want}")


CARRIED = "cards-carried"  # <data dir>/cards-carried: carry() ran


def carry():
    """Once for a data dir, when muster stops reading these cards: a blocked Activate card becomes run.json "activation",
    and the newest live review card of a run that is not gone becomes run.json "review_due". Only a run with a run.json
    (a Full access run too), and only a key the run does not have yet. Then the marker is written and the board is never
    read for this again. A board that cannot be read or a busy run: no marker, and the next flush tries again. A cleanup
    warning needs no carry: the cleanup pass makes the request of a warning that stands."""
    from . import launcher, runs, states
    from . import status as board  # lazy; renamed, status() is a function here

    marker = config.data_dir() / CARRIED
    if marker.exists():
        return
    try:
        live = board.cards()
    except (sqlite3.Error, core.CommandError, OSError, ValueError):
        return
    found = {}  # (run card, key of run.json): its value. live is oldest first, so the newest card wins
    for c in live:
        key = c.get("key") or ""
        parts, review = key.split(":"), review_key(key)
        if key.startswith("muster-activate:") and len(parts) == 3 and c.get("status") == "blocked":
            reason = c["comments"][-1]["body"] if c.get("comments") else ""
            found[parts[1], "activation"] = {
                "kind": "unknown" if reason.startswith("Activation unknown") else "steps", "text": reason, "url": None,
                "head": parts[2], "title": c.get("title") or "", "at": time.time()}
        elif review:
            cycle = review[2] or ""
            found[review[0], "review_due"] = {"head": review[1], "cycle": int(cycle) if cycle.isdigit() else None}
    done = True
    for (run_card, name), value in found.items():
        if not (runs.run_dir(run_card) / "run.json").is_file():
            continue
        try:
            with states.lock(run_card):
                # a key the run has, also one that ended (None), is newer than the card: a second try brings nothing back
                if name not in runs.load(run_card) and not (name == "review_due" and states.standing(run_card) == "gone"):
                    states.keep(run_card, name, value)
        except ValueError:
            continue  # a run.json that is no JSON: no later try reads it either
        except (launcher.LaunchFailure, OSError):
            done = False
    if done:
        marker.write_text("")
