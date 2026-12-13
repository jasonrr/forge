"""runs: every run's directory and its durable event delivery. A pane's
hook saves each event to the run's outbox before any kanban call (enqueue), drain() delivers the queue in
order under the run's lock, and the flush cron retries what a hook could not deliver and checks the gateway's
acks. What a run's event means is muster.adhoc (deliver, reconcile).

One run is the directory <data dir>/runs/<card>/: run.json, lock,
brief.md, settings.json, outbox/<ns>-<event>.json and sent/<ns>-<event>.json.
"""

import contextlib
import fcntl
import functools
import json
import os
import sqlite3
import time

from . import config, core, events, launcher, multiplexers

UNACKED_AFTER = 15 * 60
ERRORS = (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, TypeError,
          AttributeError, IndexError, sqlite3.Error)


def runs_dir():
    return config.data_dir() / "runs"


def log_path():
    return core.log_path("runs")


def log(line):
    core.log("runs", line)


def run_dir(card):
    return runs_dir() / card


def ended(run_card, standing):
    """Whether the run's work ended, from states.standing: it reads ended, or blocked with its pipeline stopped or
    finished with skipped work (states.py: stopped, finished-skipped)."""
    if standing == "blocked":
        try:
            return step(load(run_card)) in ("stopped", "finished")
        except (OSError, ValueError):
            return False
    return standing == "ended"


def step(run):
    """The step of a run's steps record; None when it has none, or one that is no record."""
    state = run.get("pipeline_state")
    return state.get("step") if isinstance(state, dict) else None


def load(card):
    return json.loads((run_dir(card) / "run.json").read_text())


OWNED = ("pipeline_state", "state", "problems", "tries")  # pipeline.save writes the first, muster.states the others


def locked(card):
    if not launcher.holds(run_dir(card)):
        raise AssertionError(f"run {card}: run.json written outside its launch lock")


def patch(card, drop=(), **keys):
    """Set keys of run.json and remove those in drop, on what the disk holds now: a key another writer changed since
    the caller loaded the run is kept. The caller holds the run's launch lock."""
    locked(card)
    if owned := [k for k in (*keys, *drop) if k in OWNED]:
        raise ValueError(f"run {card}: {', '.join(owned)} is not written by runs.patch")
    run = {k: v for k, v in {**load(card), **keys}.items() if k not in drop}
    core.save_json(run_dir(card) / "run.json", run)
    return run


def save_steps(card, state):
    """pipeline.save's write: the steps record into run.json. The caller holds the run's launch lock."""
    locked(card)
    core.save_json(run_dir(card) / "run.json", {**load(card), "pipeline_state": state})


def save_key(card, key, value):
    """muster.states' write: its own key of run.json (state, problems). The caller holds the run's launch lock."""
    locked(card)
    core.save_json(run_dir(card) / "run.json", {**load(card), key: value})


def create(card, run):
    """The first write of a new run's run.json. The caller holds the run's launch lock."""
    locked(card)
    if (run_dir(card) / "run.json").exists():
        raise FileExistsError(f"run {card} exists")
    core.save_json(run_dir(card) / "run.json", run)


def enqueue(card, event, detail, **extra):
    """Save one event before any kanban call, so a failed or killed delivery is tried again. Returns its path."""
    if not (run_dir(card) / "run.json").is_file():
        raise core.LaunchError(f"no run {card}")
    ns = time.time_ns()
    path = run_dir(card) / "outbox" / f"{ns}-{event}.json"
    # The key is fixed here, so a redelivery finds the wait card the first attempt made.
    core.save_json(path, {"event": event, "detail": detail, "key": f"{card}:wait:{ns}", "at": int(time.time()),
                          **extra})
    return path


def pending(card):
    """Saved events not yet delivered, oldest first."""
    return sorted((run_dir(card) / "outbox").glob("*.json"))


def owned(card):
    """Saved events that still own the run: all but a design wake, which retries on its own and holds nothing up."""
    return [p for p in pending(card) if not p.name.endswith("-design.json")]


def sent(card):
    """Delivered events still waiting for the gateway's ack."""
    return sorted((run_dir(card) / "sent").glob("*.json"))


def last_event(card):
    """Id of the card's newest blocked or completed event, read-only from the board db; 0 if none."""
    if config.standalone:
        from . import files_backend

        return files_backend.last_event(config.settings["board"], card)
    with contextlib.closing(sqlite3.connect(f"file:{core.board_db()}?mode=ro", uri=True)) as db:
        row = db.execute("SELECT max(id) FROM task_events WHERE task_id = ? AND kind IN ('blocked', 'completed')",
                         (card,)).fetchone()
    return row[0] or 0


def acked(card):
    """True once every notify+wake subscription pinged the human and claimed the wake past the card's newest event,
    and every `wake` subscription claimed its wake (it sends no ping).

    No event found is not acked: the move happened, so a missing event means we cannot tell. The
    notifier delivers an archived card's pending events, then drops its subscriptions, so an archived
    card with none left was delivered (or its chat was dropped as dead after 12 failed sends).
    """
    if config.standalone:
        return True  # no notifier exists: nobody waits for a ping
    want = last_event(card)
    subs = [s for s in json.loads(core.kanban("notify-list", card, "--json"))
            if s.get("delivery_mode") in ("notify+wake", "wake")]
    if not subs:
        return events.status(card) == "archived"
    return bool(want) and all(s.get("last_event_id", 0) >= want and (
        s["delivery_mode"] == "wake" or s.get("last_ping_event_id", 0) >= want) for s in subs)


def note(card, path, entry, error):
    """Log a failure once per distinct message, and keep it on the entry for debugging."""
    text = " ".join(str(error).split())
    if entry.get("error") != text:
        log(f"{card} {entry.get('event')}: {text}")
        with contextlib.suppress(OSError):
            core.save_json(path, {**entry, "error": text})


OUTBOX_AGE = 600  # seconds a saved event may fail before it is a run problem


def stuck(card, entry):
    """A saved event that failed and is older than OUTBOX_AGE is a run problem (posted once, by its text)."""
    from . import states  # lazy: see flush

    if time.time() - entry.get("at", time.time()) > OUTBOX_AGE:
        try:
            states.problem(card, "outbox", f"{entry['event']} waits since {entry['at']}")
        except ERRORS as error:  # a busy lock: the next flush records it
            log(f"{card} outbox problem: {error}")


def read_entry(card, path):
    """A saved event, or None after dropping a file a crash cut short (or that is no event): it would wedge the queue."""
    try:
        entry = json.loads(path.read_text())
        if isinstance(entry, dict) and "event" in entry:
            return entry
        error = "not an event"
    except ValueError as caught:
        error = caught
    log(f"{card} {path.parent.name}/{path.name}: unreadable, dropped: {error}")
    path.unlink(missing_ok=True)
    return None


def prompt_behind(card, path):
    """Whether a prompt was saved after this event: the human answered, or the agent works again (names start with the
    time they were saved)."""
    return any(p.name > path.name and p.name.endswith("-prompt.json") for p in pending(card))


def drain(card, wait=False):
    """Deliver every saved event of one run in order, then check the acks of the delivered ones.

    A delivery failure stops the queue: a prompt must not overtake the wait it closes. A failed stop does not stop it, so
    a stop with a newer prompt behind it is dropped: tried again after that prompt, it would open a wait nobody is in
    (issue #171). The agent's next turn end sends a new stop. A process
    killed between a move and its record redelivers; every move reads state first, so none repeats.
    A card with no run.json delivers nothing. False when another hook or the flush held the lock (`wait` blocks for it
    instead).
    """
    from . import adhoc  # lazy: adhoc imports runs at the top of the module

    directory = run_dir(card)
    if not (directory / "run.json").is_file():
        return False
    with open(directory / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            return False  # the holder or the next flush delivers what is left
        run = load(card)
        for path in pending(card):
            entry = read_entry(card, path)
            if entry is None:
                continue
            try:
                ack = adhoc.deliver(run, entry)
                if ack:
                    core.save_json(directory / "sent" / path.name,
                                   {**entry, "ack": ack, "moved_at": int(time.time()), "error": None})
                path.unlink()
            except ERRORS as error:
                note(card, path, entry, error)
                if entry["event"] == "stop" and prompt_behind(card, path):
                    path.unlink()
                    log(f"{card} stop: dropped, a newer prompt shows the agent works again")
                    continue
                stuck(card, entry)
                if entry["event"] == "stop":
                    continue  # a PR check: a later ask must not wait behind it
                return True
            log(f"{card} {entry['event']}: delivered, ack {ack}")
        if not pending(card):
            from . import states  # lazy: see stuck

            try:
                states.clear(card, "outbox")  # nothing waits any more
            except ERRORS as error:  # a busy lock: the next drain clears it
                log(f"{card} outbox problem not cleared: {error}")
        for path in sent(card):
            entry = read_entry(card, path)
            if entry is None:
                continue
            try:
                if acked(entry["ack"]):
                    path.unlink()
                    log(f"{card} {entry['event']}: card {entry['ack']} acked by the gateway")
                elif time.time() - entry["moved_at"] > UNACKED_AFTER and not entry.get("warned"):
                    core.save_json(path, {**entry, "warned": True})
                    log(f"{card} {entry['event']}: gateway has not acked card {entry['ack']} after 15 min")
            except ERRORS as error:
                note(card, path, entry, error)
    return True


def closed(card):
    """Nothing left to do: the run has ended or is gone, nothing queued, every ack seen or given up."""
    from . import states  # lazy: states calls this module

    return (not pending(card) and all(json.loads(p.read_text()).get("warned") for p in sent(card))
            and states.standing(card) in ("ended", "gone"))


def multiplexer_block(card, agent, flagged, flag):
    """A block no hook reported (a logged-out agent runs none, #96): the multiplexer's word opens a wait with its reason,
    and closes it once the multiplexer shows the agent past it. `flagged` is the run record's multiplexer_blocked, saved by
    flag(value): "seen" after one flush showed the block, True once this check opened its card.

    - The card opens on the second consecutive sighting: a hook one flush late opens its own, with its questions.
    - A wait a hook opened is the hook's: not reported twice, never closed here.
    - Only a positive reading (working, or ready) ends the block: a gone pane or an unknown status is no news, and
      while the multiplexer still shows the block no second card opens, even after the human closed the first.
    The caller has checked that nothing is queued."""
    from . import adhoc, decisions  # lazy: adhoc imports runs at the top of the module

    status = (agent or {}).get("agent_status")
    wait = decisions.wait(card) is not None
    if flagged is True:
        if status in ("working", *multiplexers.READY):
            if wait:
                enqueue(card, "prompt", "the multiplexer shows the agent past its block")  # its delivery closes it
            flag(False)
    elif status == "blocked" and not wait and flagged == "seen":
        flag(True)  # first: a crash before the enqueue leaves no card, and a positive reading clears the key
        reason = agent.get("reason") and core.display(adhoc.said(agent["reason"])).rstrip(".")
        enqueue(card, "notification", f"The agent is blocked: {reason}." if reason
                else "The agent is waiting on a dialog.", opened="pane")
    elif status == "blocked" and not wait:
        flag("seen")
    elif flagged:
        flag(False)  # the sighting was not repeated, or a hook's wait reports it


AGAIN = 30  # s after its flush the standalone command flushes once more: a once-a-minute timer checks twice a minute


def flush_command(args=None):
    """`muster flush`. --once, and Hermes's own job, flush once."""
    flush(args)
    if config.standalone and AGAIN and not getattr(args, "once", False):
        time.sleep(AGAIN)
        flush(args)
    return 0


def flush(args=None):
    from . import adhoc, cards, conflicts, pipeline, states, track  # lazy: they import runs at the top of the module

    core.prepare_env()
    runs_dir().mkdir(parents=True, exist_ok=True)
    with open(runs_dir() / "flush.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        os.utime(lock.fileno())  # status reads this file's time as the last flush
        try:
            cards.carry()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the cards: {error}")
        board = functools.cache(states.board)  # one read for the pass
        for directory in sorted(p for p in runs_dir().iterdir() if p.is_dir()):
            card = directory.name
            try:
                if not (directory / "run.json").is_file():
                    continue
                if track.is_ours(load(card)):  # a Full access run: its own sweep, not the Sandboxed reconcile
                    continue
                if not (load(card).get("role") or load(card).get("pipeline")):
                    continue  # a record of the old builder (a run with no role): that kind is deleted, nothing is done for it
                if states.name_of(card) is None:  # no stored state: a run from before stored states, or one nobody could name
                    if states.standing(card) == "gone":  # archived with no stored state: its queued events are dropped
                        drain(card)
                    elif not load(card).get("retired"):
                        with contextlib.suppress(launcher.LaunchFailure):  # a busy lock: the next flush tells it
                            states.problem(card, "unread", f"no stored state: name it with `{config.muster_name()} recover "
                                                           f"{card} --state <name>`, or archive the run")
                    continue
                try:  # once: a run that waited at the change takes its marker file as its wait, before settle: a cut-off move may close it
                    events.carry_wait(card)
                except Exception as error:  # noqa: BLE001 - the carry never stops a flush
                    log(f"{card} carry of the wait: {error}")
                try:  # a cut-off move finished, a stored launching run moved on
                    states.settle(card)
                except Exception as error:  # noqa: BLE001 - the state work never stops a flush
                    log(f"{card} settle: {error}")
                try:  # once: a run live at the change takes its card's block, or its hand archive
                    states.carry(card)
                except Exception as error:  # noqa: BLE001 - the carry never stops a flush
                    log(f"{card} carry: {error}")
                try:  # a hand Archive, or the pull request merged or closed on GitHub
                    states.outside(card, None if config.standalone else board())
                except Exception as error:  # noqa: BLE001 - reading outside changes never stops a flush
                    log(f"{card} outside: {error}")
                # A shut-in pi or omp role's hook events, first: they are the evidence below, and a closed run's agent
                # can still be sent back, so its files are what queues work again.
                events.drain(directory)
                adhoc.end_wait(load(card))
                if load(card).get("blocked_request"):
                    try:  # a typed answer reaches the pane, a Stop archives the run (#436)
                        adhoc.answer_blocked(load(card))
                    except ERRORS as error:
                        log(f"{card} blocked answer: {error}")
                if load(card).get("closed") and not pending(card):
                    # A revision whose stop made no review card, or that stopped unfinished. A pull request that conflicts.
                    for look in (adhoc.revised, conflicts.notice):
                        try:
                            look(load(card))
                        except ERRORS as error:  # one that keeps failing must not hide the other
                            log(f"{card} flush: {error}")
                    continue
                drain(card)
                current = load(card)
                if current.get("pipeline"):
                    pipeline.advance(current)
                else:
                    adhoc.reconcile(current)
                drain(card)
                if closed(card):
                    with launcher.launch_lock(directory):  # relaunch saves run.json under it; busy: the next flush
                        patch(card, closed=True)
            except ERRORS as error:
                log(f"{card} flush: {error}")
        try:
            states.sweep()
        except Exception as error:  # noqa: BLE001 - the state check never stops a flush
            log(f"state check: {error}")
        try:
            from . import track  # lazy: track imports runs

            track.sweep()
        except Exception as error:  # noqa: BLE001 - the Full access sweep never stops a flush
            log(f"track sweep: {error}")
    from . import release  # lazy: release imports runs

    release.tick()  # never raises; in a repo with no rule set it reads local files only
    if config.standalone:  # no gateway scan runs the requests' housekeeping; after the lock: execute can take a while
        from . import inbox  # lazy: inbox imports gateway

        inbox.sweep()
    return 0
