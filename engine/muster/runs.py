"""runs: every run's directory and its durable event delivery. A pane's
hook saves each event to the run's outbox before it is delivered (enqueue), drain() delivers the queue in
order under the run's lock, and the flush cron retries what a hook could not deliver. What a run's event means is
muster.adhoc (deliver, reconcile).

One run is the directory <data dir>/runs/<card>/: run.json, lock,
brief.md, settings.json and outbox/<ns>-<event>.json.
"""

import contextlib
import fcntl
import json
import os
import secrets
import time

from . import config, core, events, launcher, multiplexers

ERRORS = (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, TypeError,
          AttributeError, IndexError)


def runs_dir():
    return config.data_dir() / "runs"


def log_path():
    return core.log_path("runs")


def log(line):
    core.log("runs", line)


def run_dir(card):
    return runs_dir() / card


def new_id():
    """A new run id: "t_" and 8 hex characters, the shape of every id a card gave before the engine made them. Drawn
    again while a run folder or an intake record has it. The caller holds runs/launch.lock (adhoc.launch_run,
    track.make) or the tick lock (intake.intake), so no other launch draws at the same time."""
    while True:
        card = "t_" + secrets.token_hex(4)
        if not run_dir(card).exists() and not (core.intake_dir() / card).exists():
            return card


def ended(run_card, standing):
    """Whether the run's work ended, from states.standing: it reads ended, or blocked with its pipeline stopped or
    finished with skipped work (states.py: stopped, finished-skipped)."""
    if standing == "blocked":
        from . import decisions

        try:
            run = carry_steps(run_card, preview_if_busy=True)
            state = run.get("state")
            name = state.get("name") if isinstance(state, dict) else None
            steps = run.get("pipeline_state")
            if name in ("stopped", "finished-skipped"):
                return True
            if not isinstance(steps, dict):
                return False
            step = steps.get("step")
            return step == "stopped" or step is None and (name == "finished" or bool(decisions.skipped_pipeline(run_card)))
        except (OSError, ValueError):
            return False
    return standing == "ended"


def load(card):
    return json.loads((run_dir(card) / "run.json").read_text())


OLD_STEPS = {"build": "deciding-merge", "finished": None, "left": None}


def _step_records(run):
    """The saved pipeline record and the step patch of any pending move."""
    state = run.get("state")
    pending = state.get("next") if isinstance(state, dict) else None
    patch = ((pending or {}).get("args") or {}).get("patch")
    return [record for record in (run.get("pipeline_state"), patch) if isinstance(record, dict)]


def _rename_steps(run):
    changed = False
    for record in _step_records(run):
        step = record.get("step")
        if isinstance(step, str) and step in OLD_STEPS:
            record["step"] = OLD_STEPS[step]
            changed = True
    return changed


def carry_steps(card, *, preview_if_busy=False):
    """Carry old step names together, before a reader uses either step or replays a move."""
    run = load(card)
    if not _rename_steps(run):
        return run
    try:
        with launcher.launch_lock(run_dir(card)):
            current = load(card)
            if _rename_steps(current):
                core.save_json(run_dir(card) / "run.json", current)
            return current
    except launcher.LaunchFailure:
        if not preview_if_busy:
            raise
        return run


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


def save_steps(card, state, **keys):
    """pipeline.save's write: the steps record into run.json. The caller holds the run's launch lock."""
    locked(card)
    if owned := [k for k in keys if k in OWNED]:
        raise ValueError(f"run {card}: {', '.join(owned)} is not written by runs.save_steps")
    core.save_json(run_dir(card) / "run.json", {**load(card), **keys, "pipeline_state": state})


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
    """Save one event before it is delivered, so a failed or killed delivery is tried again. Returns its path."""
    if not (run_dir(card) / "run.json").is_file():
        raise core.LaunchError(f"no run {card}")
    ns = time.time_ns()
    path = run_dir(card) / "outbox" / f"{ns}-{event}.json"
    # The key is fixed here, so a redelivery finds the wait the first attempt made.
    core.save_json(path, {"event": event, "detail": detail, "key": f"{card}:wait:{ns}", "at": int(time.time()),
                          **extra})
    return path


def pending(card):
    """Saved events not yet delivered, oldest first."""
    return sorted((run_dir(card) / "outbox").glob("*.json"))


def owned(card):
    """Saved events that still own the run: all but a design card, which retries on its own and holds nothing up."""
    return [p for p in pending(card) if not p.name.endswith("-design.json")]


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


def cancel_events(card):
    """Drop queued events after obtaining the same lock their admitted delivery holds."""
    with open(run_dir(card) / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("an admitted event is still being delivered; Retry stop after it settles") from None
        for path in pending(card):
            path.unlink()
            log(f"{card} {path.name}: cancelled by Stop")


def drain(card, wait=False):
    """Deliver every saved event of one run in order.

    A delivery failure stops the queue: a prompt must not overtake the wait it closes. A failed stop does not stop it, so
    a stop with a newer prompt behind it is dropped: tried again after that prompt, it would open a wait nobody is in
    (issue #171). The agent's next turn end sends a new stop. A process
    killed between a move and its record redelivers; every move reads state first, so none repeats.
    A card with no run.json delivers nothing. False when another hook or the flush held the lock (`wait` blocks for it
    instead).
    """
    from . import adhoc, stopping  # lazy: adhoc imports runs at the top of the module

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
            if stopping.cancelled(card):
                if stopping.pending(card):
                    return False
                path.unlink()
                log(f"{card} {path.name}: cancelled by Stop")
                continue
            entry = read_entry(card, path)
            if entry is None:
                continue
            try:
                adhoc.deliver(run, entry)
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
            log(f"{card} {entry['event']}: delivered")
        if not pending(card):
            from . import states  # lazy: see stuck

            try:
                states.clear(card, "outbox")  # nothing waits any more
            except ERRORS as error:  # a busy lock: the next drain clears it
                log(f"{card} outbox problem not cleared: {error}")
    return True


def closed(card):
    """Nothing left to do: the run has ended or is gone, nothing queued."""
    from . import states  # lazy: states calls this module

    return not pending(card) and states.standing(card) in ("ended", "gone")


def multiplexer_block(card, agent, flagged, flag):
    """A block no hook reported (a logged-out agent runs none, #96): the multiplexer's word opens a wait with its reason,
    and closes it once the multiplexer shows the agent past it. `flagged` is the run record's multiplexer_blocked, saved by
    flag(value): "seen" after one flush showed the block, True once this check opened its wait.

    - The wait opens on the second consecutive sighting: a hook one flush late opens its own, with its questions.
    - A wait a hook opened is the hook's: not reported twice, never closed here.
    - Only a positive reading (working, or ready) ends the block: a gone pane or an unknown status is no news, and
      while the multiplexer still shows the block no second wait opens, even after the human closed the first.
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
        flag(True)  # first: a crash before the enqueue leaves no wait, and a positive reading clears the key
        reason = agent.get("reason") and core.display(adhoc.said(agent["reason"])).rstrip(".")
        enqueue(card, "notification", f"The agent is blocked: {reason}." if reason
                else "The agent is waiting on a dialog.", opened="pane")
    elif status == "blocked" and not wait:
        flag("seen")
    elif flagged:
        flag(False)  # the sighting was not repeated, or a hook's wait reports it


AGAIN = 30  # s after its flush `muster flush` flushes once more: a once-a-minute timer checks twice a minute


def flush_command(args=None):
    """`muster flush`. --once flushes once."""
    flush(args)
    if AGAIN and not getattr(args, "once", False):
        time.sleep(AGAIN)
        flush(args)
    return 0


def flush(args=None):
    from . import (  # lazy: they import runs at the top of the module
        adhoc,
        carries,
        conflicts,
        pipeline,
        publish,
        pulls,
        release,
        states,
        stopping,
        track,
    )

    core.prepare_env()
    runs_dir().mkdir(parents=True, exist_ok=True)
    with open(runs_dir() / "flush.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        os.utime(lock.fileno())  # status reads this file's time as the last flush
        try:
            carries.carry()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the old cards: {error}")
    grouped_requests = None
    for directory in sorted(p for p in runs_dir().iterdir() if p.is_dir()):
        card = directory.name
        try:
            with launcher.launch_lock(directory):
                if not (directory / "run.json").is_file():
                    continue
                rec = load(card)
                if track.is_ours(rec) or not (rec.get("role") or rec.get("pipeline")):
                    # A Full access run (its own sweep, not the Sandboxed reconcile) or a record of the old builder
                    # (that kind is deleted): only the one-time carry of its old card.
                    if not rec.get("carried"):
                        try:
                            track.carry(card, rec)
                        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
                            log(f"{card} carry: {error}")
                    continue
                if stopping.pending(card):
                    stopping.advance(card)
                    continue
                if states.name_of(card) is None:  # no stored state: a run from before stored states, or one nobody could name
                    if states.standing(card) == "gone":  # archived with no stored state: its queued events are dropped
                        drain(card)
                    elif not load(card).get("retired"):
                        with contextlib.suppress(launcher.LaunchFailure):  # a busy lock: the next flush tells it
                            states.problem(card, "unread", f"no stored state: name it with `muster recover "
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
                prs = None
                try:  # the pull request merged or closed on GitHub
                    prs = states.outside(card)
                except Exception as error:  # noqa: BLE001 - reading outside changes never stops a flush
                    log(f"{card} outside: {error}")
                # A shut-in pi or omp role's hook events, first: they are the evidence below, and a closed run's agent
                # can still be sent back, so its files are what queues work again.
                events.drain(directory)
                current = load(card)
                if current.get("closed") and grouped_requests is None:
                    grouped_requests = states.grouped(waits=True)
                adhoc.end_wait(current, None if grouped_requests is None or not current.get("closed")
                               else grouped_requests.get(card, []))
                if load(card).get("blocked_request"):
                    try:  # an answer reaches the agent, a Stop archives the run (#436)
                        adhoc.answer_blocked(load(card))
                    except ERRORS as error:
                        log(f"{card} blocked answer: {error}")
                if load(card).get("closed") and not pending(card):
                    if states.name_of(card) in ("merged", "releasing", "live", "not-live", "not-released", "gone"):
                        continue
                    run = load(card)
                    url = release.pr_of(card, run)
                    if prs is None and url:
                        try:
                            prs = pulls.of_branch(run["repo"], run["branch"], env=publish.bot_env())
                        except core.CommandError as error:
                            log(f"{card} pull requests: {error}")
                            continue
                    if prs is not None and not any(
                        pr.get("state") == "OPEN" and (not url or pr.get("url") == url) for pr in prs
                    ):
                        continue
                    own_prs = [pr for pr in prs if pr.get("url") == url] if prs is not None and url else prs
                    if grouped_requests is None:
                        grouped_requests = states.grouped(waits=True)
                    # A revision whose stop made no review due, or that stopped unfinished. A pull request that conflicts.
                    for look, args in ((adhoc.revised, (grouped_requests.get(card, []), prs)), (conflicts.notice, (own_prs,))):
                        try:
                            look(load(card), *args)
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
                    patch(card, closed=True)
        except launcher.LaunchFailure as error:
            if error.kind != "busy":
                log(f"{card} flush: {error}")
        except Exception as error:  # noqa: BLE001 - one run never stops another or housekeeping
            log(f"{card} flush: {error}")
    from . import release  # lazy: release imports runs

    try:
        with release.held():
            release.replay_saved_states()
            states.sweep()
    except release.Busy:
        pass  # a release tick may still be applying its saved state effects
    except Exception as error:  # noqa: BLE001 - the state check never stops a flush
        log(f"state check: {error}")
    try:
        from . import track  # lazy: track imports runs

        track.sweep()
    except Exception as error:  # noqa: BLE001 - the Full access sweep never stops a flush
        log(f"track sweep: {error}")
    try:
        from . import serve  # lazy: serve imports track, which imports runs

        serve.end_removed()  # after the sweep, which archives the run of a removed worktree
    except Exception as error:  # noqa: BLE001 - a relay left behind never stops a flush
        log(f"relay sweep: {error}")
    release.tick()  # never raises; in a repo with no rule set it reads local files only
    from . import assistant, inbox, relay  # lazy: only this needs them

    inbox.sweep()  # the requests' housekeeping; after the lock: execute can take a while
    current = assistant.availability("general")
    if current["ok"] and {"runs", "github"} <= set(current["access"]):
        try:
            answer = relay.call({"op": "assistant_reviews"})
            if not answer["ok"]:
                log(f"assistant review sweep: {answer['why']}")
        except (OSError, core.CommandError) as error:
            log(f"assistant review sweep: {error}")
    return 0
