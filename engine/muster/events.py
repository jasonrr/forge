"""events: agent hooks in a muster pane turn waits and endings into kanban events.

Registered only for the run's own pane: Claude Code's --settings file (muster/claude.py write), Codex's -c hook flags
(muster/codex.py) or the extension pi and omp load with -e (muster/pi_events.ts); a no-op in any checkout
without <git dir>/muster-card.json. The gateway notifier turns each block or completion into a
Telegram ping for the human and a queued agent turn.

  notification   open a WAIT card (subscribed notify+wake, or none when muster pages it itself; blocked "<message>")
                 for a permission prompt or an AskUserQuestion (hook matchers in claude.hook_settings)
                 unless one is open or the run is gone (after its end the pull request is in
                 review, so questions still page). The wait is a request of kind "wait" (decisions.wait); its card is
                 a copy
  prompt         archive the open wait card (silent): the human answered, or (via PostToolUse,
                 registered on the same event) the agent resumed on its own
  session-end    block the run card, if it is still ready (not on /clear)

Every block reason and completion summary is written for the human to read whole: the board's
"human_notices" setting makes the gateway's Telegram ping lead with the card's title and show the
full text. Provenance (pane, branch, worktree, issue) stays on the card: its body and its links comment.

A card per wait because hermes routes a second same-kind block of one card to triage, where
unblock, block and complete all fail (tests/test_kanban_contract.py). The run card is blocked
at most once and completed once. Each event is saved to <data dir>/runs/<card>/outbox/ before any
kanban call and delivered from there in order (runs.drain, adhoc.deliver); one that does not land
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

from . import bridge, claude, config, core, decisions, states, track
from .cards import expect, status  # this module's callers read them here

PR_URL = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/\d+")
# Bytes. Each text rides in one argv (the run card comment, the wait card body), and Linux caps one argument at
# 128 KB: a body over it would fail every retry and hold the run's queue. 48 + 16 previews x 2 KB stays under.
PROPOSAL_MAX = 48 * 1024
PREVIEW_MAX = 2 * 1024
NO_APPROVAL = ("This run takes no approval request. Go on with the work. If you cannot go on, write your question to "
               "BLOCKED.md and stop.")


def log_path():
    return core.log_path("events")


def context(cwd):
    """(git dir, links) inside a muster worktree, else None."""
    try:
        git_dir = Path(core.run(["git", "-C", cwd, "rev-parse", "--absolute-git-dir"]).strip())
    except core.CommandError:
        return None
    path = git_dir / core.CARD_FILE
    return (git_dir, json.loads(path.read_text())) if path.is_file() else None


def where(link):
    """(title prefix, body reference) of a wait card: the run's repository and branch."""
    return f"{link['repo']} {link['branch']}", f"branch {link['branch']}"




def is_bridged(event, payload):
    """True when this hook event is a dialog the bridge can answer from the channel: an AskUserQuestion, or a
    permission prompt. Saved on the outbox entry so a redelivery decides the same way."""
    return event == "notification" and (payload.get("tool_name") == "AskUserQuestion"
                                        or payload.get("notification_type") == "permission_prompt")


def muster_pages(directory, link, bridged):
    """True when muster pages the human itself (its gateway sends the question with buttons), so the wait card takes
    no subscription: a Hermes ping, or a woken agent's own message, would be a second message for one decision
    (seen live: the human replied to the agent's message instead of the question's).

    Without a subscription nothing else pings, so every condition guards against a page nobody sends:
    - bridged: only a question or permission prompt gets a decision request (and its message);
      idle, reconcile and other waits have none, so Hermes must ping them.
    - a known channel (muster.channels): the gateway's buttons and replies exist only there.
    - the pane carries the PermissionRequest hook: an older pane never creates the request.
    - Hermes reports its gateway up with the platform connected: else nothing would deliver the request.
    """
    from . import channels

    if not bridged or config.settings["notify_platform"] not in channels.NAMES:
        return False
    try:
        return '"PermissionRequest"' in (directory / "settings.json").read_text() and decisions.gateway_up()
    except OSError:
        return False


def open_wait(link, detail, key, opened, ask=None, bridged=False):
    """The agent of a run waits for a person: one request of kind "wait" for the run (decisions.wait), which holds what
    opened it. A run has one open wait at most: a call while one is open makes no second one, and only finishes that
    wait's card. The check and the create are one step under a lock of their own, so of two passes only one makes it.
    The wait card (copy_wait) is a copy: when the board fails, the wait stands, this raises, and the caller's next try
    finishes the card."""
    run_card = link["card"]
    if opened not in decisions.OPENED:
        raise ValueError(f"open_wait: {opened!r} is no word of decisions.OPENED")
    standing = states.standing(run_card)
    if standing in (None, "gone"):  # ended, its pull request in review: questions still page
        return f"notification: run {run_card} is {standing or 'not read'}, no wait"
    with decisions.locked(f"{run_card}-wait"):
        wait = decisions.wait(run_card)
        if wait is None:
            name, _ = where(link)
            wait = decisions.create(
                decisions.WAIT, run_card, opened=opened, detail=detail or "The agent is waiting for you.", key=key,
                title=link.get("title") or f"{name} waiting for you", ask=ask, card=None,
                run={"repo": link.get("repo"), "pane": link.get("pane"), "kind": "adhoc", "branch": link.get("branch")})
    copy_wait(wait, link, bridged or bool(ask))
    return f"notification: wait {wait['id']} open"


def copy_wait(wait, link, pages):
    """The wait card: the board's copy of an open wait, written until pull request 3. Nothing reads it to decide. Its id
    is kept on the request ("card"). Safe to repeat: a card that exists is subscribed and blocked only while it is
    still ready, so a card whose subscribe or block failed is finished, and a card that a person closed is left."""
    from . import runs  # lazy: runs imports this module

    run_card, card = link["card"], wait.get("card")
    if not card:
        _, ref = where(link)
        card = json.loads(core.kanban(
            "create", "--body",
            f"Waiting for you. run card {run_card} | {ref} | pane {link['pane']} | "
            f"worktree {link['worktree']}\n{link.get('provenance', core.PROVENANCE)}"
            + asked(wait.get("ask")),
            "--idempotency-key", wait["key"], "--created-by", core.CREATED_BY, "--json",
            "--", wait["title"]))["id"]
        decisions.update(wait["id"], card=card)
    if status(card) != "ready":
        return
    if not muster_pages(runs.run_dir(run_card), link, pages):
        core.subscribe(card, run_card)
    # "--": the agent's question may start with "--" (e.g. "--kind=..."); argparse would read it as a flag.
    core.kanban("block", "--kind", "needs_input", "--", card, wait["detail"])
    expect(card, "blocked", "notification")


def close_wait(run_card, event):
    """End the run's open wait, when it has one. Its card (the copy) is archived first: a board that fails keeps the
    wait open, and the caller's next try closes both. Then the request ends (done, with the event as its outcome)."""
    wait = decisions.wait(run_card)
    if wait is None:
        return f"{event}: no wait open"
    card = wait.get("card")
    if card:
        try:
            drop_card(card, event)
        except core.CommandError as error:
            if "no such task" not in str(error):  # a card the board lost: nothing to archive, and the wait ends
                raise
    decisions.transition(wait["id"], ("open",), "done", outcome=event)
    return f"{event}: wait {wait['id']} closed"


def drop_card(card, event):
    if status(card) != "archived":
        core.kanban("archive", card)
    expect(card, "archived", event)


def carry_wait(card):
    """Once for a run that waited when muster stopped reading the marker file runs/<card>/muster-wait (it held the id of
    the run's wait card): the file becomes the run's wait, and goes. What opened the wait is read from the text of the
    card, this once: nothing else says it. A card that the board lost is carried as "asked", with the usual text: the run
    waits all the same. A board that does not answer raises, and the file stays for the next flush. A run that a hook
    gave a new wait before the first flush keeps that one, and the old card is archived. A run that is gone and an empty
    file (a claim that nobody finished) get no wait: the file only goes. The flush calls this for a Sandboxed run with a stored state; the file of another run stays
    and nothing reads it. A prompt between the upgrade and the first flush finds no wait and is not queued: the first
    tool call after the flush closes the carried wait."""
    from . import adhoc, conflicts, runs  # lazy: they import this module

    path = runs.run_dir(card) / core.WAIT_KIND
    if not path.is_file():
        return
    copy = path.read_text().strip()
    if copy and states.standing(card) not in (None, "gone"):
        run = runs.load(card)
        try:
            said = [c["body"] for c in json.loads(core.kanban("show", copy, "--json"))["comments"]]
        except core.CommandError as error:
            if "no such task" not in str(error):
                raise
            said = None
        text = "\n".join(said or [])
        opened = ("stalled" if adhoc.STALLED in text else "conflicts" if conflicts.CANNOT in text
                  else "note" if run.get("role") and adhoc.note_text(run["role"]) in text else "asked")
        # conflicts.tell compares the key: without the head in it, the same conflict would be told twice
        key = f"{card}:conflicts:{text.split(conflicts.CANNOT)[-1].split('. Fix the cause')[0]}" if opened == "conflicts" else ""
        name, _ = where(adhoc.as_link(run))
        with decisions.locked(f"{card}-wait"):  # as open_wait: one wait for a run
            wait = decisions.wait(card)
            if wait is None:
                decisions.create(decisions.WAIT, card, opened=opened, detail=said[-1] if said else "The agent is waiting for you.",
                                 key=key, title=run.get("title") or f"{name} waiting for you", ask=None, card=copy,
                                 run={"repo": run.get("repo"), "pane": run.get("pane"), "kind": "adhoc", "branch": run.get("branch")},
                                 created_at=path.stat().st_mtime)
        if wait is not None and wait.get("card") != copy and said is not None:
            drop_card(copy, "carry")
    path.unlink()


def asked(questions):
    """Every question and option exactly as the agent wrote them, for the wait card body."""
    lines = []
    for q in questions or []:
        lines.append(f"\n\n## {q.get('question', '')}" + (" (any number of options)" if q.get("multiSelect") else ""))
        for option in q.get("options") or []:
            if isinstance(option, dict):
                lines.append(f"\n- {option.get('label', '')}: {option.get('description', '')}")
                if option.get("preview"):
                    preview = str(option["preview"])
                    cut = "\n[preview cut at 2 KB; the whole of it is in the pane]" if len(preview) > PREVIEW_MAX else ""
                    lines.append("\n" + "\n".join("    " + line for line in (preview[:PREVIEW_MAX] + cut).splitlines()))
    return "".join(lines)


def enqueue(card, event, detail, payload):
    """Save one hook event. An AskUserQuestion also saves its questions."""
    from . import runs  # lazy: runs imports events at the top of the module
    questions = claude.ask(payload) if event == "notification" else None
    return runs.enqueue(card, event, detail, ask=questions, bridged=is_bridged(event, payload))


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
        wait = decisions.wait(card)
        if "open_wait" in names and not (wait and wait.get("card")):  # the effect logs a failed card: the entry stays
            raise core.CommandError(f"run {card}: no wait card opened; the next flush tries again")


def log(line):
    core.log("events", line)


def hook(args):
    if args.card:
        from . import adhoc  # lazy: adhoc imports events at the top of the module
        return adhoc.hook(args)
    event = args.event
    payload = claude.payload(event, sys.stdin.read())
    if claude.ignore(event, payload):
        return 0  # /clear ends a session, but the agent keeps working in the same pane
    core.prepare_env()
    try:
        found = context(payload.get("cwd") or os.getcwd())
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
        if event in ("prompt", "stop"):  # the terminal may have ended a dialog a held hook still has open
            ended = bridge.settle(link["card"], payload, session=session)
            still = any(r.get("run_card") == link["card"] and r.get("session") == session
                        and r.get("kind") in ("question", "permission") for r in decisions.open_requests())
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
        log(f"settle {event}: {' '.join(str(caught).split())}")
    try:
        track.hooked(link, "ask" if event == "permission" else event, payload, closed=bool(ended), held=still, bridged=held)
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
        log(f"track {event}: {' '.join(str(caught).split())}")
    return bridge.wait(git_dir, link, payload, session=session) if held else 0


# A shut-in pi or omp role's events (pi_events.ts, MUSTER_EVENTS): the hook names each file may carry, per event.
WALLED = {"prompt": ("UserPromptSubmit", "PostToolUse", "Heartbeat"), "stop": ("Stop",), "session-end": ("SessionEnd",)}
EVENT_FILE = re.compile(r"[0-9]{21}-(prompt|stop|session-end)")
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENTS = 200  # per pass: a flood waits for the next flush, it never holds this one
MAX_LISTED = 1000  # names one pass reads from the folder; more blocks the run instead of sorting an unbounded list


def blocked(card, kind, why):
    """A shut-in role's event folder muster will not read: logged, and the run blocked with the reason, once."""
    log(f"{card}: {why}")
    with contextlib.suppress(Exception):
        if states.standing(card) == "active":
            states.block(card, {"kind": "needs_input", "text": why})
            core.kanban("block", "--kind", "needs_input", card, why)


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
    is accepted, as for a hook killed mid-run."""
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
            return  # another process is taking this run's events, in order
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
            return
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
                return
            for name in sorted(names)[:MAX_EVENTS]:
                try:
                    fed = take(card, folder, name)
                except OSError as error:
                    log(f"{card}: event {name!r}: {error}")
                    continue
                if fed == ("session-end", "quit") and not run.get("pipeline"):
                    pi.forget(directory)  # its one session is over: its credential goes (pipeline.close_tabs does a session's)
        finally:
            os.close(folder)


def take(card, folder, name):
    """One event file, claimed by unlinking it (a second drain finds it gone), fed to adhoc.handle with its payload
    rebuilt from WALLED: hook_event_name, a UserPromptSubmit's prompt, a session end's reason as quit or clear.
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
    if clean["hook_event_name"] == "UserPromptSubmit":
        try:  # the name starts with the milliseconds it was written at (pi_events.ts)
            held = None
            with contextlib.suppress(FileNotFoundError):  # an ad-hoc run has no pipeline state
                held = pipeline.load(card).get("request")
            bridge.settle(card, clean, before=int(name[:15]) / 1000, keep=held)
        except Exception as error:  # noqa: BLE001 - the prompt is still fed
            log(f"{card}: event {name!r} settle: {error}")
    adhoc.handle(card, event, io.StringIO(json.dumps(clean)))
    return event, clean.get("reason")
