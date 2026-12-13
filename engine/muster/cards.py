"""cards: the one way muster posts a small board card about a run. Every step that follows the create is safe to
repeat, and lives here only. The wait card (events.open_wait) and a run's own card are not posted here."""

import json
import sqlite3
import time

from . import config, conversation, core

# A purpose says who hears of the card and how it ends. No mode: core.subscribe's own, notify+wake.
WAKE, TELL, TELL_AND_WAKE, ASK = "wake", "tell", "tell-and-wake", "ask"
PURPOSES = {WAKE: ({"mode": "wake"}, "done"),  # the coordinator alone: the run's status message tells the human
            TELL: ({"mode": "notify"}, "done"),  # the human alone
            TELL_AND_WAKE: ({}, "done"),
            ASK: ({}, "blocked")}  # the human must act


def review_key(key):
    """(run card, commit, cycle or None) of a review card's key `review:<run card>:<commit>[:<cycle>]`, else None."""
    parts = (key or "").split(":")
    return (parts[1], parts[2], parts[3] if len(parts) == 4 else None) if parts[0] == "review" and len(parts) in (3, 4) else None


def end_reviews(run_card, keep=None):
    """Archive the run's review cards, but those of the commit `keep`: only an archive takes one off the list of reviews
    due (inbox.reviews). Safe to repeat. Raises when the board cannot be read or a card not archived."""
    from . import status as board  # lazy: status imports this module's neighbours; renamed, status() is a function here

    try:
        live = board.cards(comments=False)
    except sqlite3.Error as error:  # Hermes's board file: the callers handle a board that does not answer as this error
        raise core.CommandError(f"the board could not be read: {error}") from error
    for c in live:
        found = review_key(c.get("key"))
        if found and found[0] == run_card and (keep is None or found[1] != keep):
            core.kanban("archive", c["id"])


def status(card):
    return json.loads(core.kanban("show", card, "--json"))["task"]["status"]


def expect(card, want, event):
    got = status(card)
    if got != want:
        raise core.CommandError(f"{event}: card {card} read back {got}, wanted {want}")


def where(run_card):
    """The run card whose conversation gets a ping, or None for the main chat: a closed topic may refuse it."""
    ref = (conversation.load(run_card) if run_card else None) or {}
    return None if ref.get("resolved_at") or ref.get("state") in ("closing", "closed") else run_card


def drop(key, card=None):
    """Archive the card that `post` made with `key`, and return its id. `card` is that id when the caller knows it.
    Without it the key finds the card, and only `create` looks a key up: it makes a card when there is none. So call
    this only when a post was begun, and save the id it returns: a second call by key makes a second card."""
    if not card:
        card = json.loads(core.kanban("create", "--body", core.PROVENANCE, "--idempotency-key", key, "--created-by",
                                      core.CREATED_BY, "--json", "--", "Ended notice"))["id"]
    if status(card) != "archived":
        core.kanban("archive", card)
    return card


def post(purpose, run_card, key, title, body, text, made=None):
    """Post a card about the run `run_card` (None: about no run) and end it with `text`: (its id, whether this call ended
    it). The key finds the card an earlier try made, and one that is no longer ready is left alone. `made` gets the id
    before anyone is subscribed, for a caller that must know a card whose next step failed. Raises when a step fails or
    the card does not read back as ended: call again with the same key."""
    mode, end = PURPOSES[purpose]
    card = json.loads(core.kanban("create", "--body", body, "--idempotency-key", key, "--created-by", core.CREATED_BY,
                                  "--json", "--", title))
    if made:
        made(card["id"])
    if card["status"] != "ready":
        return card["id"], False
    core.subscribe(card["id"], run_card if purpose == WAKE else where(run_card), **mode)
    if end == "done":
        core.kanban("complete", card["id"], "--summary", text)
    else:
        core.kanban("block", "--kind", "needs_input", card["id"], text)
    expect(card["id"], end, key)
    return card["id"], True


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
