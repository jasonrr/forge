"""runs: every run's directory and its durable event delivery, for issue runs and ad-hoc runs alike. A pane's
hook saves each event to the run's outbox before any kanban call (enqueue), drain() delivers the queue in
order under the run's lock, and the flush cron retries what a hook could not deliver and checks the gateway's
acks. What an ad-hoc run's event means is muster.adhoc (deliver, reconcile); an issue run's entries replay
through events.replay.

One run is the directory <data dir>/runs/<card>/: run.json, lock, the wait marker (core.WAIT_KIND),
brief.md, settings.json, outbox/<ns>-<event>.json and sent/<ns>-<event>.json. An issue run's card
(events.hook) has only lock and outbox/: its entries carry their git_dir and link, and the flush
replays them through events.replay.
"""

import contextlib
import fcntl
import functools
import json
import os
import sqlite3
import time
from pathlib import Path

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
    """Whether the run's work ended: its run card reads done, or blocked with its pipeline stopped or finished with
    skipped work (states.py: stopped, finished-skipped)."""
    if standing == "blocked":
        try:
            return step(load(run_card)) in ("stopped", "finished")
        except (OSError, ValueError):
            return False
    return standing == "done"


def step(run):
    """The step of a run's steps record; None when it has none, or one that is no record."""
    state = run.get("pipeline_state")
    return state.get("step") if isinstance(state, dict) else None


def load(card):
    return json.loads((run_dir(card) / "run.json").read_text())


OWNED = ("pipeline_state", "state", "problems")  # pipeline.save writes the first, muster.states the other two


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


def fold(card):
    """Bring in a pipeline.json the old code wrote after run.json (or before run.json had its steps record). It never
    removes pipeline.json; a torn one, or one with no run.json, is left for states.check to tell. Going back to the old
    code is safe only when an old step writes pipeline.json after run.json; one that writes run.json last makes run.json
    the newer file and the fold is skipped."""
    directory = run_dir(card)
    old, new = directory / "pipeline.json", directory / "run.json"
    if not (old.is_file() and new.is_file()):
        return  # no lock: launch_lock would make the folder
    try:
        with launcher.launch_lock(directory):
            if not (old.is_file() and new.is_file()):
                return
            run = load(card)
            try:
                state = json.loads(old.read_text())
            except ValueError:
                return
            if "pipeline_state" in run and (state == run["pipeline_state"] or old.stat().st_mtime <= new.stat().st_mtime):
                return
            core.save_json(new, {**run, "pipeline_state": state})
            log(f"{card}: pipeline.json folded into run.json")
    except launcher.LaunchFailure:
        return  # busy: the next flush folds it


def enqueue(card, event, detail, **issue):
    """Save one event before any kanban call, so a failed or killed delivery is tried again. Returns its path.

    An issue run's event (events.hook) has no run.json: it carries its git_dir and link instead.
    """
    if "git_dir" not in issue and not (run_dir(card) / "run.json").is_file():
        raise core.LaunchError(f"no run {card}")
    ns = time.time_ns()
    path = run_dir(card) / "outbox" / f"{ns}-{event}.json"
    # The key is fixed here, so a redelivery finds the wait card the first attempt made.
    core.save_json(path, {"event": event, "detail": detail, "key": f"{card}:wait:{ns}", "at": int(time.time()),
                          **issue})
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


def wait_card(directory):
    path = directory / core.WAIT_KIND
    return (path.read_text().strip() or None) if path.is_file() else None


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


def drain(card, wait=False):
    """Deliver every saved event of one run in order, then check the acks of the delivered ones.

    A delivery failure stops the queue: a prompt must not overtake the wait it closes. A process
    killed between a move and its record redelivers; every move reads state first, so none repeats.
    An issue run's events (no run.json) are replayed by events.replay and need no ack. False when
    another hook or the flush held the lock (`wait` blocks for it instead).
    """
    from . import adhoc  # lazy: adhoc imports runs at the top of the module

    directory = run_dir(card)
    with open(directory / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            return False  # the holder or the next flush delivers what is left
        run = load(card) if (directory / "run.json").is_file() else None
        for path in pending(card):
            entry = read_entry(card, path)
            if entry is None:
                continue
            if entry.get("unfinished"):  # the agent was told why once; it reruns done after fixing it
                path.unlink()
                log(f"{card} {entry['event']}: dropped after reporting: {entry.get('error')}")
                continue
            try:
                ack = adhoc.deliver(run, entry) if run else events.replay(entry)
                if ack:
                    core.save_json(directory / "sent" / path.name,
                                   {**entry, "ack": ack, "moved_at": int(time.time()), "error": None})
                path.unlink()
            except events.Unfinished as error:
                note(card, path, entry, error)
                core.save_json(path, {**entry, "error": " ".join(str(error).split()), "unfinished": True})
                return True
            except ERRORS as error:
                note(card, path, entry, error)
                stuck(card, entry)
                if entry["event"] in ("stop", "design"):
                    continue  # a PR check, or the coordinator's wake: a later ask must not wait behind it
                return True
            log(f"{card} {entry['event']}: delivered, ack {ack}")
        if run and not pending(card):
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
    """Nothing left to do: the run card is done or archived, nothing queued, every ack seen or given up."""
    return (not pending(card) and all(json.loads(p.read_text()).get("warned") for p in sent(card))
            and events.status(card) in ("done", "archived"))


def multiplexer_block(card, directory, agent, flagged, flag, **issue):
    """A block no hook reported (a logged-out agent runs none, #96): the multiplexer's word opens a wait card with its reason,
    and closes it once the multiplexer shows the agent past it. `flagged` is the run record's multiplexer_blocked, saved by
    flag(value): "seen" after one flush showed the block, True once this check opened its card.

    - The card opens on the second consecutive sighting: a hook one flush late opens its own, with its questions.
    - A wait a hook opened is the hook's: not reported twice, never closed here.
    - Only a positive reading (working, or ready) ends the block: a gone pane or an unknown status is no news, and
      while the multiplexer still shows the block no second card opens, even after the human closed the first.
    The caller has checked that nothing is queued. directory holds the run's wait marker; issue as for enqueue."""
    from . import adhoc  # lazy: adhoc imports runs at the top of the module

    status = (agent or {}).get("agent_status")
    wait = (directory / core.WAIT_KIND).exists()
    if flagged is True:
        if status in ("working", *multiplexers.READY):
            if wait:
                enqueue(card, "prompt", "the multiplexer shows the agent past its block", **issue)  # its delivery closes it
            flag(False)
    elif status == "blocked" and not wait and flagged == "seen":
        flag(True)  # first: a crash before the enqueue leaves no card, and a positive reading clears the key
        reason = agent.get("reason") and core.display(adhoc.said(agent["reason"])).rstrip(".")
        enqueue(card, "notification", f"The agent is blocked: {reason}." if reason
                else "The agent is waiting on a dialog.", **issue)
    elif status == "blocked" and not wait:
        flag("seen")
    elif flagged:
        flag(False)  # the sighting was not repeated, or a hook's wait reports it


def issue_runs():
    """multiplexer_block for every live issue run: its hooks are its only other signal. Before the flush's loop, so what it
    queues is delivered by the same flush."""
    # ponytail: one board read a minute per issue run whose worktree is still there (cleanup removes it once merged).
    for record in sorted(core.intake_dir().glob("*/launch.json")):
        card = record.parent.name
        try:
            with launcher.launch_lock(record.parent):  # a launch or recover saves launch.json under it
                rec = json.loads(record.read_text())
                launch = rec.get("launch") or {}
                if (rec.get("retired") or not launch.get("pane") or not launch.get("path")
                        or not Path(launch["path"]).is_dir() or pending(card) or events.status(card) != "ready"):
                    continue
                if not (found := events.context(launch["path"])):
                    continue
                git_dir, link = found

                def flag(on):
                    core.save_json(record, {**json.loads(record.read_text()), "multiplexer_blocked": on})
                agent = multiplexers.of(launch).agent(launch["pane"])
                # Codex registers no SessionEnd hook (muster/codex.py): the multiplexer's word is its only end signal.
                if (agent is None and not core.adapter(core.kind_of(launch)).SESSION_END
                        and not ((git_dir / core.WAIT_KIND).exists() and not rec.get("multiplexer_blocked"))):
                    enqueue(card, "session-end", "the pane's agent is gone", git_dir=str(git_dir), link=link)
                    continue
                multiplexer_block(card, git_dir, agent, rec.get("multiplexer_blocked"), flag, git_dir=str(git_dir), link=link)
        except launcher.LaunchFailure:
            continue  # busy: a launch or recover holds it; the next flush looks
        except ERRORS as error:
            log(f"{card} multiplexer check: {error}")


AGAIN = 30  # s after its flush the standalone command flushes once more: a once-a-minute timer checks twice a minute


def flush_command(args=None):
    """`muster flush`. --once, and Hermes's own job, flush once."""
    flush(args)
    if config.standalone and AGAIN and not getattr(args, "once", False):
        time.sleep(AGAIN)
        flush(args)
    return 0


def flush(args=None):
    from . import adhoc, conflicts, pipeline, states, track  # lazy: they import runs at the top of the module

    core.prepare_env()
    runs_dir().mkdir(parents=True, exist_ok=True)
    with open(runs_dir() / "flush.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        os.utime(lock.fileno())  # status reads this file's time as the last flush
        issue_runs()
        board = functools.cache(states.board)  # one read for the pass
        for directory in sorted(p for p in runs_dir().iterdir() if p.is_dir()):
            card = directory.name
            try:
                fold(card)  # before anything reads the run
                try:
                    states.adopt(card)  # a run live at the deploy gets its first stored state
                except ERRORS as error:  # a run adopt cannot read still flushes as before
                    log(f"{card} adopt: {error}")
                if not (directory / "run.json").is_file():
                    if pending(card):
                        drain(card)  # an issue run's hook events (events.hook): nothing to reconcile
                    continue
                if track.is_ours(load(card)):  # a Full access run: its own sweep, not the Sandboxed reconcile
                    continue
                try:  # a cut-off move finished, a stored launching run moved on, stored and read compared
                    states.settle(card, board())
                except Exception as error:  # noqa: BLE001 - the state work never stops a flush
                    log(f"{card} settle: {error}")
                try:  # a hand Archive, or the pull request merged or closed on GitHub
                    states.outside(card, board())
                except Exception as error:  # noqa: BLE001 - reading outside changes never stops a flush
                    log(f"{card} outside: {error}")
                # A shut-in pi or omp role's hook events, first: they are the evidence below, and a closed run's agent
                # can still be sent back, so its files are what queues work again.
                events.drain(directory)
                adhoc.end_wait(load(card))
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
