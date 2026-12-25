"""events: agent hooks in a muster pane turn waits and endings into the run's records.

Registered only for the run's own pane: Claude Code's --settings file (muster/claude.py write), Codex's -c hook flags
(muster/codex.py) or the extension pi and omp load with -e (muster/pi_events.ts); a no-op in any checkout
without <git dir>/muster-card.json.
  notification   open the run's wait (a request of kind "wait", decisions.wait)
                 for a permission prompt or an AskUserQuestion (hook matchers in claude.hook_settings)
                 unless one is open or the run is gone (after its end the pull request is in
                 review, so questions still page)
  prompt         end the open wait (silent): the human answered, or (via PostToolUse,
                 registered on the same event) the agent resumed on its own
  session-end    block the run (run.json "blocked"), if it is still active (not on /clear)

Every block reason is written for the human to read whole. The run is blocked
at most once and finished once. Each event is saved to <data dir>/runs/<card>/outbox/ before it is
delivered, and delivered from there in order (runs.drain, adhoc.deliver); one that does not land
in two tries stays queued, and the flush (runs.flush, every minute) delivers it. A hook never fails
the agent: the error goes to <data dir>/logs/events.log and it exits 0. A UserPromptSubmit hook's stdout
reaches the agent's context, so the only print is a denied approval request's PreToolUse decision.
"""

import contextlib
import fcntl
import io
import json
import os
import re
import stat
import sys
from pathlib import Path

from . import bridge, claude, core, decisions, launcher, states, track

PR_URL = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/\d+")
PROPOSAL_MAX = 48 * 1024  # bytes: the longest text file of a person or an agent that decisions.read_text takes
NO_APPROVAL = ("This run takes no approval request. Go on with the work. If you cannot go on, write your question to "
               "BLOCKED.md and stop.")


def log_path():
    return core.log_path("events")


def context(cwd, *, recover=False):
    """(git dir, links) inside a muster worktree, else None."""
    try:
        git_dir = Path(core.run(["git", "-C", cwd, "rev-parse", "--absolute-git-dir"]).strip())
    except core.CommandError:
        return None
    path = git_dir / core.CARD_FILE
    if not path.is_file():
        return None
    try:
        link = json.loads(path.read_text())
    except ValueError:
        if not recover:
            raise
        link = None
    if isinstance(link, dict) and link.get("card"):
        if not track.is_ours(link):
            return git_dir, link
        try:
            top = str(track.git_path(cwd, "--show-toplevel"))
        except core.CommandError:
            return None
        if track.owns_link(git_dir, top, link["card"]):
            return git_dir, link
    if recover and track.make(cwd):
        return context(cwd)
    return None


def where(link):
    """The run's repository and branch: the title of a wait whose run has none."""
    return f"{link['repo']} {link['branch']}"


def open_wait(link, detail, key, opened, ask=None):
    """The agent of a run waits for a person: one request of kind "wait" for the run (decisions.wait), which holds what
    opened it. A run has one open wait at most: a call while one is open makes no second one. The check and the create are
    one step under a lock of their own, so of two passes only one makes it."""
    run_card = link["card"]
    if opened not in decisions.OPENED:
        raise ValueError(f"open_wait: {opened!r} is no word of decisions.OPENED")
    standing = states.standing(run_card)
    if standing in (None, "gone"):  # ended, its pull request in review: questions still page
        return f"notification: run {run_card} is {standing or 'not read'}, no wait"
    with decisions.locked(f"{run_card}-wait"):
        wait = decisions.wait(run_card)
        if wait is None:
            wait = decisions.create(
                decisions.WAIT, run_card, opened=opened, detail=detail or "The agent is waiting for you.", key=key,
                title=link.get("title") or f"{where(link)} waiting for you", ask=ask,
                run={"repo": link.get("repo"), "pane": link.get("pane"), "kind": "adhoc", "branch": link.get("branch")})
    return f"notification: wait {wait['id']} open"


def close_wait(run_card, event):
    """End the run's open wait, when it has one: the request ends done, with the event as its outcome. A wait opened
    before pull request 3, part 2 may name a card ("card"): it is left alone."""
    wait = decisions.wait(run_card)
    if wait is None:
        return f"{event}: no wait open"
    decisions.transition(wait["id"], ("open",), "done", outcome=event)
    return f"{event}: wait {wait['id']} closed"


def carry_wait(card):
    """Once for a run that waited when muster stopped reading the marker file runs/<card>/muster-wait (it held the id of
    a card that copied the wait): the file becomes the run's wait, and goes. What opened the wait is read from the text
    of the card, this once: nothing else says it. A card file that is gone (or an id of another shape) is carried as
    "asked", with the usual text: the run waits all the same. A card file that cannot be read raises, and the marker
    file stays for the next flush. A run that a hook gave a new wait before the first flush keeps that one. The old
    card is left as it is: nothing reads it after this. A run that is gone and an empty file (a claim that nobody
    finished) get no wait: the file only goes. The flush calls this for a Sandboxed run with a stored state; the file of
    another run stays and nothing reads it. A prompt between the upgrade and the first flush finds no wait and is not
    queued: the first tool call after the flush closes the carried wait."""
    from . import adhoc, carries, conflicts, runs  # lazy: they import this module

    path = runs.run_dir(card) / core.WAIT_KIND
    if not path.is_file():
        return
    copy = path.read_text().strip()
    if copy and states.standing(card) not in (None, "gone"):
        run = runs.load(card)
        old = carries.left(copy)  # OSError: the marker file stays for the next flush
        said = [c.get("body") or "" for c in old.get("comments") or []] if old else None
        text = "\n".join(said or [])
        # A one-time reader of an older muster's record, which has no field for this: it reads the words (kept by
        # docs/decisions/2026-12-13-facts-in-fields.md, "Cut and why"). New code saves a field and reads that.
        opened = ("stalled" if adhoc.STALLED in text else "conflicts" if conflicts.CANNOT in text
                  else "note" if run.get("role") and adhoc.note_text(run["role"]) in text else "asked")
        # conflicts.tell compares the key: without the head in it, the same conflict would be told twice
        key = f"{card}:conflicts:{text.split(conflicts.CANNOT)[-1].split('. Fix the cause')[0]}" if opened == "conflicts" else ""
        with decisions.locked(f"{card}-wait"):  # as open_wait: one wait for a run
            if decisions.wait(card) is None:
                decisions.create(decisions.WAIT, card, opened=opened, detail=said[-1] if said else "The agent is waiting for you.",
                                 key=key, title=run.get("title") or f"{where(run)} waiting for you", ask=None,
                                 run={"repo": run.get("repo"), "pane": run.get("pane"), "kind": "adhoc", "branch": run.get("branch")},
                                 created_at=path.stat().st_mtime)
    path.unlink()


def enqueue(card, event, detail, payload):
    """Save one hook event. An AskUserQuestion also saves its questions."""
    from . import runs  # lazy: runs imports events at the top of the module
    questions = claude.ask(payload) if event == "notification" else None
    return runs.enqueue(card, event, detail, ask=questions)


def deny(why):
    """A PreToolUse decision: Claude Code cancels the tool call and shows the agent the reason."""
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": why}}))
    return 0


def moved(card, froms, to, args, names):
    """states.move of the run (waiting up to 10 s for its lock) when its stored state is one of froms; else, or for a run
    with no stored state, the effects alone, as before stored states. A busy lock raises launcher.LaunchFailure and a move
    not finished raises CommandError: runs.drain keeps the saved event and the next flush tries again."""
    with decisions.run_lock(card, 10):  # the read of the stored state and the move are one step: a flush between them refuses it
        if (states.stored(card) or {}).get("name") in froms:
            if states.move(card, to, args, names, wait=10) is False:
                raise core.CommandError(f"run {card}: the move to {to} is not finished; the next flush tries again")
        else:
            for name in names:
                states.EFFECTS[name][1](card, args, 0)
        if "open_wait" in names and decisions.wait(card) is None:  # the effect logs a wait that failed: the entry stays
            raise core.CommandError(f"run {card}: no wait opened; the next flush tries again")


def log(line):
    core.log("events", line)


def hook(args):
    if args.card:
        from . import adhoc  # lazy: adhoc imports events at the top of the module
        return adhoc.hook(args)
    event = args.event
    payload = claude.payload(event, sys.stdin.read())
    core.prepare_env()
    cwd = payload.get("cwd") or os.getcwd()
    address = payload.get("address")
    id = os.environ.get("MUSTER_RELAY")
    if id:
        from . import relay

        cwd = relay.hook_track(id, payload)
        if not cwd:
            return 0
        payload["address"] = {"multiplexer": "relay", "pane": id}
    elif isinstance(address, dict) and address.get("multiplexer") == "relay":
        return 0
    address = payload.get("address") or {}
    payload.pop("native_owner", None)
    native = (payload.get("native_reporter") is not None or payload.get("native_track") is True) and address.get("multiplexer") in ("orca", "herdr", "tmux", "rex")
    if native:
        if not isinstance(address.get("pane"), str):
            return 0
        path = track.binding_path(address["multiplexer"], address["pane"])
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path.with_suffix(".lock"), "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                owner = track.native_owner(address["multiplexer"], address["pane"], payload.get("agent"),
                                           payload.get("native_reporter"))
                if not owner:
                    return 0
                state, bound = track.resolve_binding(address["multiplexer"], address["pane"], payload.get("agent"),
                                                     payload.get("native_reporter"), at=payload.get("at"), owner=owner)
                expected = "bound" if payload.get("native_track") is True else "absent"
                if (type(payload.get("at")) not in (int, float) or state != expected
                        or (state == "bound" and bound != cwd)):
                    return 0
                payload["native_owner"] = track.native_owner(address["multiplexer"], address["pane"],
                                                             payload.get("agent"), payload.get("native_reporter"))
                if payload["native_owner"] != owner:
                    return 0
                if state == "absent" and payload.get("recover_link") is True:
                    track.make(cwd)
                result = _full_access_hook(event, payload, cwd)
        except (OSError, ValueError, TypeError, core.CommandError):
            return 0
    else:
        result = _full_access_hook(event, payload, cwd)
    if event == "stop" and not payload.get("agent_id"):  # outside the binding lock above: this read takes seconds
        try:
            found = context(cwd)
            if found and found[1].get("kind") == track.KIND:
                track.read_at_stop(found[1]["card"])
        except (OSError, ValueError) as caught:  # an unreadable links file or no git: a hook never fails the agent
            log(f"read at stop: {' '.join(str(caught).split())}")
    return bridge.wait(result[0], result[1], payload, session=result[2]) if result else 0


def _full_access_hook(event, payload, cwd):
    try:
        found = context(cwd, recover=payload.get("recover_link") is True)
    except (OSError, ValueError) as caught:  # an unreadable links file or no git: a hook never fails the agent
        log(f"{event}: {' '.join(str(caught).split())}")
        return 0
    if found is None:
        return 0
    git_dir, link = found
    if link.get("kind") != track.KIND:
        return 0  # the worktree of an issue run from before: that kind of run is deleted, and its hooks do nothing
    # a Full access run: every event is reported; its own agent's dialog is also held
    session = track.session_name(payload)
    held = event == "permission" and not payload.get("agent_id")  # a subagent's dialog shows only after the hook returns
    ended, still = [], False
    try:
        if (event in ("prompt", "stop", "session-end") and payload.get("hook_event_name") != "SubagentActivity"
                and not payload.get("agent_id")):  # a helper's event ends only its own question (track.helper_hooked)
            at = payload.get("at")
            ended = bridge.settle(link["card"], payload, session=session,
                                  before=at if event == "session-end" and type(at) in (int, float) else None)
            still = any(r.get("run_card") == link["card"] and r.get("session") == session
                        and r.get("kind") in ("question", "permission") for r in decisions.open_requests())
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
        log(f"settle {event}: {' '.join(str(caught).split())}")
    try:
        track.hooked(link, "ask" if event == "permission" else event, payload, closed=bool(ended), held=still, bridged=held)
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
        log(f"track {event}: {' '.join(str(caught).split())}")
    return (git_dir, link, session) if held else None


# A shut-in pi or omp role's events (pi_events.ts, MUSTER_EVENTS): the hook names each file may carry, per event.
WALLED = {"prompt": ("UserPromptSubmit", "PostToolUse", "PostToolUseFailure", "Heartbeat", "SubagentActivity"),
          "stop": ("Stop",), "session-end": ("SessionEnd",)}
EVENT_FILE = re.compile(r"[0-9]{21}-(prompt|stop|session-end)")
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENTS = 200  # per pass: a flood waits for the next flush, it never holds this one
MAX_LISTED = 1000  # names one pass reads from the folder; more blocks the run instead of sorting an unbounded list


def blocked(card, kind, why):
    """A shut-in role's event folder muster will not read: logged, and the run blocked with the reason (run.json
    "blocked"), once."""
    log(f"{card}: {why}")
    with contextlib.suppress(Exception):
        if states.standing(card) == "active":
            states.block(card, {"kind": "needs_input", "text": why})


def walled(run):
    """True for a run whose pi or omp role is shut in: its hook events arrive as files (drain), never from its pane."""
    return bool(run.get("role") or run.get("pipeline")) and core.adapter(core.kind_of(run.get("launch"))).EVENT_FILES


def drain(directory):
    """Feeds a shut-in pi or omp role's event files through `muster hook`'s own code (adhoc.handle), oldest first,
    each deleted as it is taken. Called at the start of every flush pass (runs.flush) and inside every wait for prompt
    evidence (launcher.seen).

    Cut test: without it such a role has no prompt evidence, no stop and no session end (`muster hook` cannot run
    inside srt). The folder is the agent's to write, so every file is hostile: the folder is opened without following
    a link (a link blocks the run, with the reason), at most MAX_LISTED names are read from it (more blocks the run),
    only regular files with one link, at most MAX_EVENT_BYTES, named for a whitelisted event, are read, without
    following a link or waiting on a FIFO; the payload is rebuilt from a whitelist (take); malformed ones are dropped
    and logged; an OSError costs only that file.

    A launch's wait, a recover and the flush can each call this at once, so one at a time holds a non-blocking flock
    on <run>/events.lock (the run folder, which no role writes); a second caller returns at once, and the events reach
    the outbox in the order they were written. An event taken and then lost to a crash before it reached the outbox
    is accepted, as for a hook killed mid-run. False means the current pass could not take all events."""
    from . import pi  # lazy, as adhoc's is in take

    directory = Path(directory)
    card = directory.name
    try:
        run = json.loads((directory / "run.json").read_text())
        kind = core.kind_of(run.get("launch"))
        filed = walled(run)
    except (OSError, ValueError, AttributeError):
        return
    if not filed:
        return
    with open(directory / "events.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False  # another process is taking this run's events, in order
        try:
            cache = os.open(directory / "cache", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                folder = os.open("events", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=cache)
            finally:
                os.close(cache)
        except FileNotFoundError:
            return  # no event yet
        except OSError as error:  # a link (ELOOP), not a folder (ENOTDIR), unreadable: never followed
            blocked(card, kind, f"a {kind} role that is shut in reports its turns only through "
                                f"{directory / 'cache' / 'events'}, which is not a plain folder muster can read "
                                f"({error.strerror}), so none of its events are taken. Look at that path")
            return False
        try:
            names, seen = [], 0
            with os.scandir(folder) as entries:
                for entry in entries:
                    seen += 1
                    if seen > MAX_LISTED:
                        break
                    if not entry.name.startswith("."):
                        names.append(entry.name)
            if seen > MAX_LISTED:
                blocked(card, kind, f"a {kind} role that is shut in has written more than {MAX_LISTED} files into "
                                    f"{directory / 'cache' / 'events'}, more than its turns could make, so none of its "
                                    f"events are taken. Look at that folder, then empty it")
                return False
            for name in sorted(names)[:MAX_EVENTS]:
                try:
                    fed = take(card, folder, name)
                except OSError as error:
                    log(f"{card}: event {name!r}: {error}")
                    continue
                if fed == ("session-end", "quit") and not run.get("pipeline"):
                    pi.forget(directory)  # its one session is over: its credential goes (pipeline.close_tabs does a session's)
            return len(names) <= MAX_EVENTS
        finally:
            os.close(folder)


def take(card, folder, name):
    """One event file, claimed by unlinking it (a second drain finds it gone), fed to adhoc.handle with its payload
    rebuilt from WALLED: hook_event_name, a UserPromptSubmit's prompt, a session end's reason as quit or clear,
    and the native session ID with the event file's time when the ID is valid.
    A UserPromptSubmit ends the requests asked before the time in its name (bridge.settle), not one asked since.
    It never ends the question the pipeline holds (run.json's pipeline_state request), because the file is the role's word, so on
    pi and omp a person who types into the pane does not end a pipeline stop question; they tap a button.
    Returns (event, reason) when fed, else None. Every descriptor it opens is closed, whatever the entry is; a folder
    is removed when it is empty and left otherwise."""
    from . import adhoc, pipeline  # lazy: both import events at the top of the module

    match = EVENT_FILE.fullmatch(name)
    raw, why = None, None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except OSError as error:  # a link (ELOOP), gone, unreadable
        why = error.strerror
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name, dir_fd=folder)
    else:
        try:
            info = os.fstat(fd)
            if stat.S_ISDIR(info.st_mode):
                why = "a folder"
                with contextlib.suppress(OSError):
                    os.rmdir(name, dir_fd=folder)
            else:
                why = ("not an event name" if not match else "not a regular file" if not stat.S_ISREG(info.st_mode)
                       else "more than one link" if info.st_nlink != 1
                       else f"over {MAX_EVENT_BYTES} bytes" if info.st_size > MAX_EVENT_BYTES else None)
                try:
                    os.unlink(name, dir_fd=folder)
                except FileNotFoundError:
                    return None  # another drain took it first
                if not why:
                    raw = os.read(fd, MAX_EVENT_BYTES + 1)  # one read, as pipeline._read_file does
        finally:
            os.close(fd)
    try:
        if why:
            raise ValueError(why)
        if len(raw) > MAX_EVENT_BYTES:
            raise ValueError(f"over {MAX_EVENT_BYTES} bytes")  # it grew after fstat
        payload = json.loads(raw)
        if not isinstance(payload, dict) or payload.get("hook_event_name") not in WALLED[match.group(1)]:
            raise ValueError("not this event's payload")
    except (ValueError, RecursionError) as error:
        log(f"{card}: event {name!r} dropped: {error}")
        return None
    event, clean = match.group(1), {"hook_event_name": payload["hook_event_name"]}
    if event == "session-end" and payload.get("orchestrator") is True:
        return None  # issue 174: the orchestrator's end is not the coder's; a finish would publish a standby coder's half-done work
    if clean["hook_event_name"] == "UserPromptSubmit" and isinstance(payload.get("prompt"), str):
        clean["prompt"] = payload["prompt"]
    if event == "session-end":
        clean["reason"] = "quit" if payload.get("reason") == "quit" else "clear"
    if payload.get("agent_id"):
        clean["agent_id"] = True
    session_id = payload.get("session_id")
    if launcher.valid_session(session_id) and track.session_name(payload) == session_id:
        clean.update(session_id=session_id, at=int(name[:15]) / 1000)
    if clean["hook_event_name"] == "UserPromptSubmit":
        try:  # the name starts with the milliseconds it was written at (pi_events.ts)
            held = None
            with contextlib.suppress(FileNotFoundError):  # an ad-hoc run has no pipeline state
                held = pipeline.load(card).get("request")
            bridge.settle(card, clean, before=int(name[:15]) / 1000, keep=held, unbound=True)
        except Exception as error:  # noqa: BLE001 - the prompt is still fed
            log(f"{card}: event {name!r} settle: {error}")
    adhoc.handle(card, event, io.StringIO(json.dumps(clean)))
    return event, clean.get("reason")
