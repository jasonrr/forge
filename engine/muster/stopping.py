"""Durable Stop intent lives in the existing decisions store."""
import hashlib
import json
import os

from . import core


class Cancelled(core.LaunchError):
    """Stop won admission of the next action."""


def rid_of(card):
    return hashlib.sha256(f"{card}-stop".encode()).hexdigest()[:16]


def load(card):
    from . import decisions

    try:
        return decisions.load(rid_of(card))
    except FileNotFoundError:
        return None


def pending(card):
    req = load(card)
    return req is not None and req["status"] in ("answered", "executing") and not archived(card)


def archived(card):
    from . import runs

    try:
        run = runs.load(card)
    except FileNotFoundError:
        return True
    state = run.get("state")
    return (isinstance(state, dict) and state.get("name") == "gone") or bool((run.get("retired") or {}).get("archived"))


def cancelled(card):
    req = load(card)
    if req is None or archived(card):
        return False
    return req["status"] in ("answered", "executing") or (
        req["status"] == "done" and req["shutdown"]["phase"] in ("stopped", "merged")
    )


def locked(card):
    from . import decisions

    return decisions.locked(rid_of(card))


def check(card):
    if cancelled(card):
        raise Cancelled(f"{card}: Stop requested")


def request(card):
    from . import decisions, inbox, pipeline, runs, states, status

    if os.environ.get("MUSTER_PANE"):
        raise ValueError("an agent pane cannot stop a run")
    if not inbox.RUN_ID.fullmatch(card):
        raise ValueError(f"{card}: not a run id")
    with locked(card):
        run = runs.load(card)  # no run lock until intent has been saved
        if not isinstance(run, dict) or not status.sandboxed(run):
            raise ValueError(f"{card}: Stop requires a Sandboxed run")
        name = states.name_of(card)
        if name == "gone" or (run.get("retired") or {}).get("archived"):
            raise ValueError(f"{card}: the run is archived")
        if (req := load(card)) is not None:
            return req
        if name == "stopped":
            return None
        if name == "launch-failed":
            state = pipeline.load(card) if run.get("pipeline") else {}
            sessions = [run.get("launch"), *state.get("sessions", ()), state.get("orchestrator")]
            if not any(rec and rec.get("pane") for rec in sessions):
                raise ValueError(f"{card}: the failed launch owns no session")
        elif name not in ("launching", "working", "asking", "deciding-merge"):
            raise ValueError(f"{card}: cannot stop a run in state {name or 'unknown'}")
        return decisions.create("stop", card, rid_of(card), status="answered",
                                shutdown={"phase": "requested", "error": None})


def advance(card, retry=False):
    """Acknowledge the durable intent while shutdown is pending."""
    from . import decisions, launcher

    try:
        with decisions.run_lock(card):
            return load(card)
    except launcher.LaunchFailure:
        return load(card)


def stop(args):
    from . import inbox

    card = args.card
    try:
        req = request(card)
        if req is not None:
            req = advance(card, retry=True)
    except FileNotFoundError:
        return inbox.fail(f"{card}: no run record", 1)
    except (OSError, ValueError) as error:
        return inbox.fail(str(error), 1)
    shutdown = req["shutdown"] if req else {"phase": "stopped", "error": None}
    phase = shutdown["phase"]
    outcome = phase if phase in ("failed", "stopped", "merged") else "requested"
    text = {
        "requested": "Stop requested",
        "failed": "Stopping failed",
        "stopped": "Stopped",
        "merged": "Merge already completed; sessions closed; worktree retained",
    }[outcome]
    if shutdown.get("error"):
        text += f" — {shutdown['error']}"
    print(json.dumps({"card": card, "stop": outcome, "text": text}))
    return int(outcome == "failed")
