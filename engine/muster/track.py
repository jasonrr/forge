"""A Full access run's record: one run.json of kind full-access for a linked worktree, made by `muster track`."""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
import time
from datetime import datetime
from pathlib import Path

from . import agent_inbox, carries, core, journal, launcher, pictures, progress, pulls, redact, runs

KIND = "full-access"
UNAVAILABLE = "Worktree unavailable — run retained. Restore the folder or mount, or explicitly archive this run."


def is_ours(run):
    return run.get("kind") == KIND


def session_dir(card):
    return runs.run_dir(card) / "sessions"


def sessions(card):
    """Every readable session file of the card's run."""
    found = []
    for path in sorted(session_dir(card).glob("*.json")):
        try:
            found.append(asked(json.loads(path.read_text())))
        except (OSError, ValueError):
            continue
    return found


def asked(session):
    """The session as its readers see it: while a helper of it has a permission dialog open (helper_asks, kept by
    hooked) and the session asks nothing itself, it asks, with the oldest such question. The file keeps the parent's
    own state, so the parent's events and the helper's question never overwrite each other (#864)."""
    asks = session.get("helper_asks")
    if not asks or session.get("gone") or session.get("state") == "asking":
        return session
    return {**session, "state": "asking", "ask": min(asks.values(), key=lambda ask: ask["at"])}


def session_owns_track(card, session, *, unknown_raises=False):
    address = session["address"]
    mux = address.get("multiplexer")
    try:
        if mux in ("orca", "herdr", "tmux", "rex"):
            path = binding_path(mux, address["pane"])
            try:
                binding = json.loads(path.read_text())
            except FileNotFoundError:
                owner = session.get("native_owner")
                return bool(not session.get("native_track") and (not owner or
                            native_owner(mux, address["pane"], session.get("agent"), owner.get("pid")) == owner))
            owner = session.get("native_owner")
            return bool(isinstance(owner, dict)
                        and ((session.get("native_track") and binding.get("owner") == owner
                              and binding.get("card") == card and session.get("native_binding_at") == binding["at"])
                             or (not session.get("native_track") and binding.get("owner") != owner))
                        and native_owner(mux, address["pane"], session.get("agent"), owner.get("pid")) == owner)
        if mux == "relay":
            from . import relay

            entry = relay.registry(address.get("pane"))
            bound = relay.binding(entry) if entry and entry.get("track_version") == 1 and entry.get("state") != "gone" else None
        elif mux == "herdr-core":
            from . import multiplexers

            lookup = getattr(multiplexers.get(mux), "track_address", None)
            bound = lookup(address["pane"]) if lookup else None
            if bound is None:
                return not session.get("native_track")
        else:
            return True
        return bool(bound and bound == str(Path(runs.load(card)["worktree"]).resolve()))
    except core.CommandError:
        if unknown_raises:
            raise
        return False
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        return False


def delivery_sessions(card):
    """Sessions that have reported a provider ID and still own a transport address."""
    return [s for s in sessions(card) if s.get("session") and not s.get("gone") and not s.get("ended")
            and isinstance(s.get("address"), dict) and session_owns_track(card, s)]


QUIET = 900
IDLE = 86400
ROWS = (("merged", "human"), ("merged", "nobody"), ("merged", "cleanup"), ("not-released", None), ("releasing", "engine"), ("live", "cleanup"),
        ("not-live", "human"), ("not-live", "engine"), ("not-live", None), ("ended", None), ("asking", "human"), ("working", "session"), ("wrapping", "nobody"), ("ready", "nobody"), ("ready", "human"),
        ("unavailable", "human"), ("unknown", "nobody"), ("ended-session", "human"), ("idle", "nobody"), ("quiet", "nobody"), ("waiting", "human"))
ACTORS = dict(ROWS)


def pr_of(card):
    """runs/<card>/pr.json, or {"state": "none"} when it is missing or unreadable."""
    try:
        pr = json.loads((runs.run_dir(card) / "pr.json").read_text())
        return pr if isinstance(pr, dict) else {"state": "none"}
    except (OSError, ValueError):
        return {"state": "none"}


def merged_of(pr):
    """The newest merged pull request {"number", "url"} of a reading, or None; a reading saved before last_merged
    existed names it only when the reading itself is the merged one."""
    if pr.get("last_merged"):
        return pr["last_merged"]
    return {"number": pr["number"], "url": pr["url"]} if pr.get("state") == "merged" else None


def seen(session):
    """When the session last did something: its last event, or the denial that track.closed saw (#487)."""
    return max(session.get("at") or 0, session.get("closed") or 0)


def newest(run, found):
    """The session seen last; with none, one stopped session as old as run.json."""
    if found:
        return max(found, key=seen)
    try:
        at = (runs.run_dir(run["card"]) / "run.json").stat().st_mtime
    except OSError:
        at = 0
    return {"state": "stopped", "at": at, "agent": None, "ask": None, "gone": False}


def worktree_gone(run):
    """Whether release display lacks a readable worktree folder."""
    try:
        return not ((w := run.get("worktree")) and Path(w).is_dir())
    except (OSError, ValueError, TypeError):
        return True


def complete_registry(clone, listed):
    """Git can silently omit an admin directory whose gitdir file is missing."""
    common = git_path(clone, "--git-common-dir")
    try:
        entries = list((common / "worktrees").iterdir())
    except FileNotFoundError:
        return listed == 1 and stat.S_ISDIR(common.stat().st_mode)
    return listed == 1 + sum(stat.S_ISDIR(entry.stat().st_mode) for entry in entries)


def worktree_presence(run):
    """Read the recorded worktree identity, or prove removal from the recorded clone's registry."""
    from . import multiplexers

    try:
        path = run["worktree"]
        clone = run.get("clone") or run["launch"]["clone"]
        card, branch, nonce = (run[key] for key in ("card", "branch", "nonce"))
        if not all(isinstance(value, str) and value for value in (path, clone, card, branch, nonce)):
            return "unavailable"
        tree, clone = Path(path), Path(clone)
        if not tree.is_absolute() or not clone.is_absolute():
            return "unavailable"
        with core.limited(5):
            canonical = tree.resolve()
            try:
                tree.lstat()
            except FileNotFoundError:
                registered = multiplexers.git_worktrees(clone, strict=True)
                if (Path(registered[0]["path"]).resolve() == clone.resolve()
                        and all(Path(entry["path"]).resolve() != canonical for entry in registered)
                        and complete_registry(clone, len(registered)) and not moved(run)):
                    try:
                        tree.lstat()
                    except FileNotFoundError:
                        return "removed"
                return "unavailable"
            common = git_path(clone, "--git-common-dir").resolve()
            top = git_path(tree, "--show-toplevel").resolve()
            git_dir = git_path(tree, "--absolute-git-dir").resolve()
            tree_common = git_path(tree, "--git-common-dir").resolve()
            if top != canonical or tree_common != common or git_dir == common:
                return "unavailable"
            # The branch is not compared: the card and nonce name this worktree, and one on a detached HEAD or another
            # branch (a finished track) is still on disk.
            if not points_back(git_dir, canonical):
                return "unavailable"
            link = json.loads((git_dir / core.CARD_FILE).read_text())
            current = (git_dir / "muster-card.nonce").read_text().strip()
            if link.get("card") == card and current == nonce:
                return "available"
            if is_ours(link) and link["card"] != card and current and current != nonce:
                replacement = runs.load(link["card"])
                if (same_tree(replacement, git_dir, top, link["card"], current)
                        and replacement.get("worktree") == str(top) and not moved(run)):
                    return "removed"
    except core.CommandTimeout:
        return "unknown"
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError, core.CommandError):
        pass
    return "unavailable"


def moved(run, git_dir=None):
    """Whether git still holds the run's worktree at another path: `git worktree move` keeps the git dir, and its nonce."""
    common = git_path(Path(run.get("clone") or run["launch"]["clone"]), "--git-common-dir")
    if git_dir is not None:
        return (git_dir.parent == common / "worktrees"
                and (git_dir / "muster-card.nonce").read_text().strip() == run["nonce"])
    try:
        entries = list((common / "worktrees").iterdir())
    except FileNotFoundError:
        return False
    for admin in entries:
        try:
            if (admin / "muster-card.nonce").read_text().strip() == run["nonce"]:
                return True
        except FileNotFoundError:
            pass
        try:
            if json.loads((admin / core.CARD_FILE).read_text()).get("card") == run["card"]:
                return True
        except FileNotFoundError:
            pass
    return False


def presence_refusal(presence):
    if presence == "available":
        return None
    if presence == "unknown":
        return "Git timed out checking the worktree. Retry after the next check."
    return UNAVAILABLE


def branch_refusal(run):
    """Explain why this worktree cannot take a terminal action on the recorded branch."""
    try:
        expected = run["branch"]
        with core.limited(5):
            current = git(run["worktree"], "branch", "--show-current")
    except (OSError, KeyError, ValueError, core.CommandError):
        return "The worktree's current branch could not be read"
    if not current:
        return f"The worktree is on detached HEAD. Expected branch {expected}"
    if current != expected:
        return f"The worktree is on branch {current}. Expected branch {expected}"
    return None


def record_presence(card):
    try:
        run = runs.load(card)
        return "unavailable" if run.get("retired") else worktree_presence(run)
    except (OSError, ValueError):
        return "unavailable"


def change_of(run, pr):
    """The release record's change (release.of) that a run's row shows, or None: with its work over (the pull request
    read last is merged, or the worktree is gone), the change of that pull request, or an earlier one of the same
    worktree whose release is not settled."""
    from . import release  # lazy: release imports status, which imports this module

    change = release.of(run["card"]) if pr.get("state") == "merged" or worktree_gone(run) else None
    return change if change and (change["number"] == pr.get("number") or release.owns(run["card"])) else None


def released(run, pr):
    """{state, actor, why, text} of a run whose row shows a change of the release record, by the tables a Sandboxed run
    uses. A merged pull request can also wait for the release pass to enroll it."""
    from . import decisions, progress, release, states  # lazy: see change_of

    card, change = run["card"], change_of(run, pr)
    state = change and release.AS_STATE.get(states.CHANGE.get(change["state"]))
    enrolling = change is None and pr.get("state") == "merged" and run.get("repo") and release.follows(run["repo"])
    if not state and not enrolling:
        return None
    actor = "cleanup"
    if state:
        actor = next(s["actor"] for s in states.STATES if s["name"] == state)
        actor = progress.who_acts((state, actor, None, {}), [], card)  # merged: the human only while a request asks
    pending = bool(change and (change.get("accepted") or change.get("carried_by")) and any(
        r["status"] in decisions.PENDING and (not r.get("release") or r["status"] == "open")
        for r in decisions.for_run_card(card)))
    if change and change.get("accepted") and not pending:
        return {"state": "releasing", "actor": "engine", "why": "waiting for release",
                "text": f"PR #{change['number']} · waiting for release"}
    if change and change.get("carried_by") and actor == "cleanup" and not pending:
        why = f"awaiting release with PR #{change['carried_by']}"
        return {"state": "merged", "actor": "cleanup", "why": why, "text": why[:1].upper() + why[1:]}
    if enrolling or (change["state"] == "merged" and actor == "cleanup"):
        return {"state": "merged", "actor": "nobody", "why": "merged · waiting for the release pass",
                "text": f"PR #{(change or pr)['number']} merged · waiting for the release pass"}
    if state == "not-live" and (pending := states.fallback_recording(decisions.for_run_card(card), change, run)):
        actor, why = pending
        return {"state": state, "actor": actor, "why": why, "text": why[:1].upper() + why[1:]}
    if state == "not-live" and not release.owns(card):
        actor = None  # answered (Leave it), or a newer release took its place: nobody acts
    said = release.words(change)  # None while nothing is released
    n = change["number"]
    text = said[1] if said else (f"PR #{n} merged · the release is your decision" if actor == "human"
                                 else f"PR #{n} merged · it cannot be released yet" if actor == "nobody" else f"Merged · PR #{n}")
    why = states.why(state, actor) or "not live"
    if state == "merged" and actor == "cleanup":
        actor = "human"
    return {"state": state, "actor": actor, "why": why, "text": text}


WRAP = 3600  # how long helpers or commands that never end hold a run at wrapping: longer than a branch review takes


def wrapping(session, now, pr=None):
    """Why a live session whose turn ended (a stop event: hooked keeps its time in stop_at) is not the human's move
    yet, or None. Its helpers still run (the count Claude Code gave at that Stop), for at most WRAP. Or, with pr (the
    saved reading): GitHub was not read or tried since the Stop, so the reading may be of the pull request before
    this turn; that gives way after QUIET. A session stopped any other way (its end, a denied dialog) has no stop_at."""
    from . import decisions  # lazy: decisions imports runs

    at = session.get("stop_at")
    if session.get("gone") or session.get("state") != "stopped" or not at:
        return None
    count = session.get("helpers") or 0
    if count and now - at < WRAP:
        return f"{count} helper{'' if count == 1 else 's'} still running"
    if (pr is not None and decisions.ASK_GITHUB and now - at < QUIET
            and max(pr.get("at") or 0, pr.get("tried") or 0) < at):
        return "reading the pull request"
    return None


def commanding(session, now):
    """Why a live session whose turn ended is not the human's move yet: its own background commands (a test run, a wait
    for CI) still ran at that Stop, and the end of each wakes it; for at most WRAP. Else None. Kept out of wrapping and
    busy: a command may wait for the merge itself, so it never holds back a merge."""
    count, at = session.get("commands") or 0, session.get("stop_at")
    if count and at and session.get("state") == "stopped" and not session.get("gone") and now - at < WRAP:
        return f"{count} background command{'' if count == 1 else 's'} still running"
    return None


def busy(card, now):
    """True while an agent of the run is at work on it: a live session that asks, one that worked within QUIET, or
    one that stopped with helpers still running."""
    return any(s.get("state") == "asking" or (s.get("state") == "working" and now - (s.get("at") or 0) < QUIET)
               or wrapping(s, now) for s in sessions(card) if not s.get("gone"))


def question_session(found):
    return next((s for s in found if not s.get("gone") and s.get("state") == "asking"), None)


def working(session, now):
    return not session.get("gone") and session.get("state") == "working" and now - (session.get("at") or 0) < QUIET


def deciding_session(run, found, now, pr):
    """Select from saved events alone, in row order. Background commands can only replace a waiting or ended row."""
    if asking := question_session(found):
        return asking
    if active := max((s for s in found if working(s, now)), key=seen, default=None):
        return active
    if held := next((s for s in found if wrapping(s, now, pr)), None):
        return held
    live = [s for s in found if not s.get("gone")]
    last = newest(run, live or found)
    # A ready PR may still be stuck. Its command owns the activity even when Merge remains available.
    if pr.get("state") == "ready" or (pr.get("state") != "merged" and (
            last.get("gone") or (last.get("state") == "stopped" and now - seen(last) < IDLE))):
        return next((s for s in found if commanding(s, now)), last)
    return last


def answer(run, now, presence=None, only=None):
    """{state, actor, why, text} of a Full access run, worked out from its files each time it is asked.
    only: as if the session with this id were the run's one session (a chat is of one session; chat.session_of)."""
    card = run["card"]
    found, pr = sessions(card), pr_of(card)
    if only is not None:
        found = [s for s in found if s.get("session") == only]
    return answer_with_session(run, found, now, pr, presence)[0]


def pr_note(pr):
    return f" · PR #{pr['number']} {pr['state']}" if pr.get("state") in ("merged", "closed") else ""


def answer_with_session(run, found, now, pr, presence):
    from . import decisions, progress  # lazy: both import runs

    card = run["card"]
    last = deciding_session(run, found, now, pr)
    n, age, actor = pr.get("number"), now - seen(last), None
    tasks = f" · {pr.get('done')} of {pr['total']} tasks done" if pr.get("state") == "draft" and (pr.get("total") or 0) > 0 else ""
    days = int(age // IDLE)
    rest = ("idle", f"idle for {days} day{'' if days == 1 else 's'}" + tasks) if days >= 1 else ("quiet", f"quiet for {int(age // 60)} min" + tasks)
    presence = presence or worktree_presence(run)
    if presence != "removed" and last.get("state") == "asking" and not last.get("gone"):
        ask = last.get("ask") or {}
        if ask.get("kind") == "approval":
            state, why = "asking", "the agent asks you to approve" + (f": {ask['text']}" if ask.get("text") else " a tool")
        else:
            state, why = "asking", "the agent asks you" + (f": {ask['text']}" if ask.get("text") else " a question")
    elif presence != "removed" and working(last, now):
        state, why = "working", (f"the agent reviews PR #{n}" if pr.get("state") == "ready" else "an agent is working") + tasks
    elif got := released(run, pr):
        return got, last
    elif pr.get("state") == "merged":
        return {"state": "merged", "actor": "human", "why": f"merged · PR #{n}", "text": f"Merged · PR #{n}"}, last
    elif presence == "removed":
        state, why = "ended", "ended"
    elif presence == "unavailable":
        state, why = "unavailable", UNAVAILABLE
    elif presence == "unknown":
        state, why = "unknown", "Git timed out checking the worktree. Muster will retry on the next check."
    elif held := wrapping(last, now, pr):
        state, why = "wrapping", held
    elif presence == "available" and (off := branch_refusal(run)):
        # After the agent's own states: a rebase or a look at another pull request detaches HEAD while the agent works.
        # Before the merge: what is checked out here is not the run's work.
        if last.get("gone"):  # nobody is left to go back to the branch: the row's way out is Archive
            state, why = "ended-session", f"the agent's session ended. {off}"
        elif last.get("state") == "working":
            state, why = rest
        else:
            state, why = "waiting", f"the agent stopped. {off}"
    elif pr.get("state") == "ready":
        # The human's move only while a tap on the Merge request can work, or nothing but a person changes it (stuck).
        req = progress.build_request(card)
        stop = decisions.unready(req, now, presence=presence) if req and req.get("head") == pr.get("head") else {"why": None, "stuck": False}
        if stop is None:
            state, why = "ready", f"PR #{n} is ready: the merge is your decision"
        elif stop["stuck"]:  # the agent stopped (a working one is the branch above): a Reply or the note sends it back
            state, why = "waiting", f"PR #{n} cannot merge: {stop['why']}"
        else:  # no request yet (the next sweep makes it), or something still runs
            state, actor = "ready", "nobody"
            why = f"PR #{n} is not ready to merge: {stop['why']}" if stop["why"] else f"PR #{n} is ready"
    elif last.get("gone"):
        state, why = "ended-session", "the agent's session ended"
    elif days >= 1 or last.get("state") == "working":
        state, why = rest
    else:
        state, why = "waiting", "the agent stopped and waits for your message" + tasks
    if state == "waiting" and (held := commanding(last, now)):
        state, why = "wrapping", held
    why += pr_note(pr)
    return {"state": state, "actor": actor or ACTORS[state], "why": why, "text": why[:1].upper() + why[1:]}, last


# ponytail: a dialog that makes no request (a Claude subagent's prompt, a Codex approval) can still read `working` after
# an identical parallel call ends; then the agent's inbox or server refuses the text.
REPLY = ("waiting", "working", "wrapping", "idle", "ready")  # the states with no dialog open; an asking run takes a Reply only for a nowait ask


def reply_to(run, now, presence=None, states=REPLY, session=None, anywhere=False):
    """The session that takes the human's Reply, or None when none may be sent now. The engine's own state decides,
    never the multiplexer's status: with a dialog open, text typed to Codex picks an option (spike, 2026-12-09).
    session: only the session with this id (a chat's own), by its own state, whatever another session of the run
    does (#741). anywhere: also off the run's branch, for a caller that sends nothing."""
    from . import decisions  # lazy: decisions imports runs

    presence = presence or worktree_presence(run)
    if presence != "available" or run.get("retired"):
        return None
    mine = (None, "", "unknown", session_name({"session_id": session}))  # a chat's session: its own dialogs, and one no session owns
    if any(r.get("run_card") == run["card"] and r.get("kind") in ("question", "permission") and not r.get("release")
           and (session is None or r.get("session") in mine)
           for r in decisions.open_requests(orchestrated=True)):  # a Release request is no dialog of the agent
        return None  # a held dialog is open, whatever a parallel tool's event made the session file say
    state = answer(run, now, presence, session)["state"]
    live = [s for s in sessions(run["card"]) if not s.get("gone")
            and (session is None or s.get("session") == session and not s.get("ended"))]  # an ended session has no chat (/clear)
    if state == "asking":
        asking = question_session(live)
        found = [asking] if asking and (asking.get("ask") or {}).get("nowait") else []
    elif state in states:
        found = live
    else:
        found = []
    typed = [s for s in found if isinstance(s.get("address"), dict) and isinstance(s["address"].get("multiplexer"), str)
             and isinstance(s["address"].get("pane"), str) and session_owns_track(run["card"], s)]
    return max(typed, key=seen, default=None) if typed and (anywhere or not branch_refusal(run)) else None


NO_INBOX = "This agent has no inbox. Restart this agent."
TOO_LONG = f"the message is longer than {agent_inbox.MAX_TEXT} characters"


def by_inbox(session):
    """Whether the agent of a session takes messages and Stop with no typed input: a file inbox (claude, pi, omp) or
    Codex's own server (codex), never by its terminal. The relay holds its agents itself."""
    return session.get("agent") in agent_inbox.TAKES and session["address"]["multiplexer"] != "relay"


def no_inbox(session):
    """NO_INBOX when the session's agent cannot take a message or a Stop now: its kind has an inbox or its own server
    and none is live, or its kind takes none (a session file from before the hooks named the agent). Nothing is ever
    typed into a terminal (stage 3c). None for a relay session: the relay holds its agents."""
    if not session or session["address"]["multiplexer"] == "relay":
        return None
    return NO_INBOX if not by_inbox(session) or not agent_inbox.usable(session, session.get("agent")) else None


def no_server(session):
    """NO_SERVER for a Codex session with no server address (a Codex started by hand): it takes a message, by codex
    queue, and has no Stop and no Approve."""
    return agent_inbox.NO_SERVER if session and session.get("agent") == "codex" and not session.get("codex") else None


def reply_ask(target):
    """The nowait question shown with Reply, bound to its session and occurrence."""
    target = target or {}
    ask = target.get("ask") or {}
    questions = ask.get("questions")
    if (target.get("state") != "asking" or target.get("ended") or not target.get("session")
            or ask.get("kind") != "question" or not ask.get("nowait") or ask.get("held")
            or not target.get("ask_opened") or not questions):
        return None
    identity = [target.get(k) for k in ("session", "address", "pid", "started")]
    identity.extend((target["ask_opened"], questions))
    return {"id": fingerprint("reply-ask", identity), "questions": questions}


def approve_of(run, now, presence=None):
    """The Codex session whose open approval Home can answer through its own server (`muster approve`), or None.
    Codex's PermissionRequest hook only reports (hooks/track.sh: a held hook hides Codex's own prompt) and names no
    approval id, so the answer goes to the server's pending request with the exact command the hook gave (the client
    answers only when exactly one pending approval has it). A Codex started by hand has no server: None."""
    presence = presence or worktree_presence(run)
    if (presence != "available" or run.get("retired") or branch_refusal(run)
            or answer(run, now, presence)["state"] != "asking"):
        return None
    asking = question_session(sessions(run["card"]))
    ask = (asking or {}).get("ask") or {}
    text, sha, command = ask.get("text"), ask.get("sha"), ask.get("command")
    if (asking is None or asking.get("agent") != "codex" or not isinstance(asking.get("codex"), dict)
            or ask.get("kind") != "approval" or ask.get("held")
            or not isinstance(text, str) or not isinstance(ask.get("tool"), str) or not ask["tool"]
            or not isinstance(sha, str) or not sha or not isinstance(command, str) or not command):
        return None
    return asking if session_owns_track(run["card"], asking) else None


SERVER_SAYS = {  # what codex_server refuses an approve with, as Home says it
    "no live agent at this inbox": "Not sent: the agent's session is gone. Answer in terminal",
    "no approval waits": "Not sent: the agent has no approval open that Home can answer",
    "not the pending approval": "Not sent: the agent asks for another command now. Look again before you answer",
    "more than one approval matches": "Not sent: more than one approval asks for this command. Answer in terminal",
}


def one_line(text):
    # A denial reason has one line and no control characters.
    words = ("".join(ch for ch in word if ch >= " " and not "\x7f" <= ch <= "\x9f") for word in (text or "").split())
    return " ".join(word for word in words if word)


def answered(card, target):
    """The agent's own server took Home's answer to this ask, so the question is over now (#855). No hook says so: none
    comes for a declined command, and an allowed one reports only when it ends. The event log gets the line that ends
    the wait. A session that a hook moved on meanwhile, or that asks again, is left as it is: each ask has its own
    stamp, since two asks for one command have one fingerprint (#865)."""
    path = session_dir(card) / f"{session_name({'session_id': target.get('session')})}.json"
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        saved = json.loads(path.read_text())
        if saved.get("state") != "asking" or saved.get("ask_opened") != target.get("ask_opened"):
            return
        now = time.time()
        saved.update(state="working", ask=None, at=max(now, saved.get("at") or 0))
        core.save_json(path, saved)
        launcher.append_receipt(runs.run_dir(card), {"event": "answer"}, {"session_id": saved.get("session")}, now)


def noted(card):
    """The person sent the run's agent a message. When its Merge request is open, that sends the work back, so the pull
    request rings again when it is ready again (inbox.waiting). Best effort, as relay_took."""
    from . import decisions

    try:
        if not is_ours(runs.load(card)):
            return
        for req in decisions.open_requests(orchestrated=True):
            if req.get("run_card") == card and req.get("kind") == "build" and req.get("status") == "open":
                decisions.update(req["id"], noted=(req.get("noted") or 0) + 1, noted_at=time.time())
    except (OSError, ValueError) as error:
        core.log("track", f"{card} noted: {' '.join(str(error).split())}")


def relay_took(relay_id):
    """`muster relay send` (Home's chat) gave the relay the person's message: it answers the no-wait question of that
    relay's session, as a Reply does, so the row stops asking before a busy agent reads it (#973). Best effort: the
    message was sent, and a record that cannot be read or written never unsays it."""
    from . import relay

    try:
        git_dir = git_path((relay.registry(relay_id) or {})["track"], "--absolute-git-dir")
        try:
            card_text = (git_dir / core.CARD_FILE).read_text()
        except FileNotFoundError:
            return
        card = json.loads(card_text)["card"]
        for session in sessions(card):
            address = session.get("address") or {}
            if ((address.get("multiplexer"), address.get("pane")) == ("relay", relay_id) and not session.get("gone")
                    and session.get("state") == "asking" and (session.get("ask") or {}).get("nowait")):
                answered(card, session)
        noted(card)
    except (OSError, ValueError, KeyError, TypeError, core.CommandError) as error:
        core.log("track", f"relay {relay_id} send: {' '.join(str(error).split())}")


def approve(args):
    """`muster approve <card> --expect <id> --allow | --deny [--message <text>]`: answer the pending approval of the run's
    Codex agent through its own server, only when the agent still asks for the command Home drew (--expect: the id from
    the status's approve id) and the server holds an approval for exactly that command. Prints one line for Home; 0
    when the answer was given (and, with a reason, the reason was sent)."""

    def say(line, code=1):
        print(line)
        return code

    if args.allow and one_line(args.message):  # before any answer: an Allow carries no message (#698)
        return say("Not sent: a message goes only with --deny. Nothing was sent")
    if core.agent_calling():  # as inbox.answer refuses a permission request: the person approves, never an agent
        return say("Not sent: an agent cannot approve a command; the person does it in Home or in the agent's terminal")
    try:
        run = runs.load(args.card)
    except (OSError, ValueError):  # no run.json, or a broken one
        run = None
    if not isinstance(run, dict) or not is_ours(run) or run.get("retired"):
        return say("Not sent: this is not a Full access run")
    presence = worktree_presence(run)
    if why := presence_refusal(presence):
        return say(why)
    if why := branch_refusal(run):
        return say(f"Not sent. {why}")
    target = approve_of(run, time.time(), presence)
    if target is None:
        if why := branch_refusal(run):
            return say(f"Not sent. {why}")
        asking = next((s for s in sessions(run["card"]) if not s.get("gone") and s.get("state") == "asking"), None)
        if why := no_server(asking):
            return say(f"Not sent: {why}")
        return say("Not sent: the agent has no approval open that Home can answer")
    if target["ask"]["sha"] != args.expect:  # the page that was tapped drew another command (a page can be minutes old)
        return say("Not sent: the agent asks for another command now. Look again before you answer")
    if not alive(target.get("pid"), target.get("started")):  # as reply: an agent in that pane now would be another one (#465)
        return say("Not sent: the agent's session is gone")
    session = target.get("session")
    try:
        outcome, detail = agent_inbox.deliver("codex", target, "inspect", session=session)
        if outcome == "ok" and detail.get("waiting") != "approval":
            return say(SERVER_SAYS["no approval waits"])
        if outcome == "ok":
            if why := presence_refusal(record_presence(run["card"])):
                return say(why)
            if not alive(target.get("pid"), target.get("started")):
                return say("Not sent: the agent's session is gone")
            if why := branch_refusal(run):
                return say(f"Not sent. {why}")
            if not session_owns_track(run["card"], target):
                return say("Not sent: the terminal changed tracks")
            outcome, detail = agent_inbox.deliver("codex", target, "approve", origin="human", text=target["ask"]["command"],
                                                  answer="allow" if args.allow else "deny", session=session)
    except Exception as error:  # noqa: BLE001 - OSError, or anything the client did not foresee
        core.log("track", f"{args.card} approve: {' '.join(str(error).split())}")
        return say("Delivery could not be confirmed: look at the agent's terminal")
    if outcome == "refused":
        return say(SERVER_SAYS.get(detail) or f"Not sent: {detail}")
    if outcome != "ok":
        return say("Delivery could not be confirmed: look at the agent's terminal")
    try:
        answered(run["card"], target)
    except (OSError, ValueError) as error:  # the answer was given: a record that cannot be written never unsays it
        core.log("track", f"{args.card} approve: {' '.join(str(error).split())}")
    if args.allow:
        return say("Allowed.", 0)
    reason = one_line(args.message)
    if not reason:
        return say("Denied.", 0)
    if why := branch_refusal(run):
        return say(f"Denied. The reason was not sent. {why}")
    if not session_owns_track(run["card"], target):
        return say("Denied. The reason was not sent because the terminal changed tracks")
    outcome, _ = agent_inbox.deliver("codex", target, "follow_up", origin="human", text=reason, session=session)
    return say("Denied. The reason was sent to the agent.", 0) if outcome == "ok" else say(
        "Denied. The reason was not sent: use Reply")


def reply(args):
    """`muster reply <card> --text <text>`: put the human's text in the inbox of the run's agent (claude, pi, omp) or send it
    through its own app-server (codex), or to a relay agent by ACP; nothing is typed.
    Prints one line for Home; 0 when it was sent."""
    from . import chat, multiplexers, relay  # lazy, as in gone(); chat imports track

    def say(line, code=1):
        print(line)
        return code

    if core.agent_calling():  # as approve and muster relay send: the person's words, never an agent's (#744)
        return say("Not sent: an agent cannot send a message for the person")
    text = relay.clean(args.text).strip()
    images = getattr(args, "image", None) or []
    if images:
        try:
            pictures.checked(images)
        except pictures.Refused as refusal:
            return say(f"Not sent: {refusal}")
    if not text and not images:
        return say("Not sent: the message is empty")
    try:
        run = runs.load(args.card)
    except (OSError, ValueError):  # no run.json, or a broken one
        run = None
    if not isinstance(run, dict) or not is_ours(run) or run.get("retired"):
        return say("Not sent: this is not a Full access run")
    presence = worktree_presence(run)
    if why := presence_refusal(presence):
        return say(why)
    if why := branch_refusal(run):
        return say(f"Not sent. {why}")
    session = getattr(args, "session", None)  # a chat's Send names the session it showed: only the run's chat session takes it
    if session and (chat.session_of(run["card"]) or {}).get("session") != session:
        return say("Not sent: this chat is of another session of the agent. Load the page again.")
    expect = getattr(args, "expect_ask", None)
    changed_ask = "Not sent: the question changed. Load the page again."
    target = reply_to(run, time.time(), presence, session=session)
    if expect is not None and (reply_ask(target) or {}).get("id", "") != expect:
        return say(changed_ask)
    if target is None:
        if why := branch_refusal(run):
            return say(f"Not sent. {why}")
        return say("Not sent: the agent has a dialog open, or its session cannot take a message")
    pane = target["address"]["pane"]

    def taken():
        # the person answered a no-wait question with this message: the row stops asking now, not when a busy agent
        # reads it (#973)
        if target.get("state") == "asking":
            try:
                answered(run["card"], target)
            except (OSError, ValueError) as error:  # the message was sent: a record that cannot be written never unsays it
                core.log("track", f"{args.card} reply: {' '.join(str(error).split())}")
        noted(run["card"])  # last: answered() stamps the session, and only an event of the agent may be later

    inbox = by_inbox(target)
    if inbox:
        text = args.text.strip()
    relay_target = target["address"]["multiplexer"] == "relay"
    if not relay_target:
        text = pictures.named(text, images, inbox)
    if not alive(target.get("pid"), target.get("started")):  # the session's agent exited: an agent in that pane now is another one (#465)
        return say("Not sent: the agent's session is gone")
    if why := no_inbox(target):
        return say(why)
    if inbox and agent_inbox.size(text) > agent_inbox.MAX_TEXT:
        return say(f"Not sent: {TOO_LONG}")
    try:
        mux = None if inbox else multiplexers.get(target["address"]["multiplexer"])
        now = None if inbox else mux.agent(pane)
        if now is None and not inbox:
            return say("Not sent: the agent's session is gone")
        if why := presence_refusal(record_presence(run["card"])):
            return say(why)
        if not alive(target.get("pid"), target.get("started")):
            return say("Not sent: the agent's session is gone")
        if expect is not None:
            current = reply_to(runs.load(run["card"]), time.time(), session=session)
            if current is None or (reply_ask(current) or {}).get("id", "") != expect:
                return say(changed_ask)
            if any(current.get(key) != target.get(key) for key in ("session", "address", "pid", "started")):
                return say("Not sent: the agent's session changed. Load the page again.")
        if why := branch_refusal(run):
            return say(f"Not sent. {why}")
        if not session_owns_track(run["card"], target):
            return say("Not sent: the agent changed tracks")
        if inbox:
            def put(op):
                return agent_inbox.deliver(target["agent"], target, op, origin="human", text=text, session=target.get("session"))

            op = "follow_up" if target.get("state") == "working" else "start"
            outcome, detail = put(op)
            if (op, outcome, detail) == ("start", "refused", "a turn runs"):  # it began after the record was read
                op = "follow_up"
                outcome, detail = put(op)
            if outcome == "refused":
                return say(f"Not sent: {detail}")
            if outcome != "ok":
                return say("Delivery could not be confirmed: look at the agent's terminal")
            taken()
            busy = "Sent to the agent. It works now and takes the message when its turn ends."
            if target["agent"] == "codex":  # Codex's queue is answered only when a later turn starts (stage 3a)
                busy += " If the turn is stopped, the message waits for the next turn."
            return say("Sent to the agent." if op == "start" else busy, 0)
        binding = {"expected_track": run["worktree"]}
        if relay_target and images:
            if why := relay.old_for_pictures(pane):
                return say(f"Not sent: {why}")
            binding["images"] = images
        if now.get("agent_status") == "working":  # the multiplexer's, not the session file's: a crash leaves no Stop (#463)
            mux.queue(pane, text, **binding)
            taken()
            return say("Sent to the agent. It works now and takes the message when its turn ends.", 0)
        mux.prompt(pane, text, **binding)
        taken()
        return say("Sent to the agent.", 0)
    except multiplexers.Refused as error:
        return say(f"Not sent: {error}")
    except Exception as error:  # noqa: BLE001 - core.CommandError, or a multiplexer name this engine does not know
        core.log("track", f"{args.card} reply: {' '.join(str(error).split())}")
        return say("Delivery could not be confirmed: look at the agent's terminal")


def message(args):
    """Deliver the coordinator's one-shot envelope to the run's recorded agent, by the inbox or own app-server of the
    agent; nothing is typed."""
    from . import multiplexers, status, stopping

    def refuse(reason):
        print(f"Not sent: {reason}")
        return 1

    if os.environ.get("MUSTER_PANE"):
        return refuse("a shut-in agent cannot send a coordinator message")
    try:
        if not args.card.startswith("t_") or Path(args.card).name != args.card:
            return refuse("invalid run id")
        text = Path(args.file).read_text().strip()
        if not text:
            return refuse("the message is empty")
        run = runs.load(args.card)
        launch = run.get("launch") or {}
        pane = launch.get("pane")
        path = launch.get("path")
        kind = core.kind_of(launch)
        inbox = kind in agent_inbox.TAKES
        if not inbox:
            return refuse(NO_INBOX.rstrip("."))
        if (run.get("card") != args.card or is_ours(run) or run.get("retired") or launch.get("owner") != args.card or not pane or
                run.get("pane") != pane or run.get("worktree") != path or
                (launch.get("prompt") or {}).get("state") not in multiplexers.DELIVERED):
            return refuse("this is not the recorded run's running agent")
        if not status.worktree_own(args.card, path):
            return refuse("the worktree is no longer owned by this run")
        if why := branch_refusal(run):
            return refuse(why)
        if stopping.cancelled(args.card):
            return refuse("the run is stopping")
        if not agent_inbox.usable(launch, kind):
            print(NO_INBOX)
            return 1
        if runs.load(args.card).get("launch") != launch:
            return refuse("the run's agent changed")
    except runs.ERRORS as error:
        return refuse(error)
    # The inbox labels a coordinator's message as not the person's, so the envelope there does not say that it is.
    envelope = "Sent at the human's request. Decode the JSON string and do it: " + json.dumps(text)
    try:
        if agent_inbox.size(envelope) > agent_inbox.MAX_TEXT:
            return refuse(TOO_LONG)
        thread = (launcher.thread_of(runs.run_dir(run["card"]), launch) if kind == "codex"
                  else (launch.get("prompt") or {}).get("session"))
        outcome, detail = agent_inbox.deliver(kind, launch, "follow_up", origin="coordinator", text=envelope,
                                              session=thread)
        if outcome == "refused":
            return refuse(detail)
        if outcome != "ok":
            raise core.CommandError(detail)
    except multiplexers.Refused as error:
        return refuse(error)
    except core.CommandError:
        print("Delivery could not be confirmed: look at the agent's terminal")
        return 1
    print("Sent to the agent.")
    return 0


def analysis_start(args):
    """Start Claude in a recorded analysis workspace: on Orca and tmux in the exact recorded terminal's empty shell, on
    Rex in a new block beside that shell, on herdr in a new tab whose own program is Claude. Nothing is typed after Orca's start line."""
    from . import cleanup, multiplexers
    from .multiplexers import NotReady, orca

    handle = args.terminal
    try:
        if os.environ.get("MUSTER_PANE") or not handle or Path(handle).name != handle or handle.startswith("orca:"):
            raise core.CommandError("invalid analysis terminal")
        record = json.loads((cleanup.owned_dir() / f"{handle}.json").read_text())
        if record.get("kind") != "analysis" or record.get("terminal") != handle:
            raise core.CommandError("the terminal does not match its analysis record")
        if record.get("multiplexer") == "rex":  # the record keeps the shell's pane; Claude's block has its own key
            multiplexers.get("rex").analysis_start(
                record, lambda: core.save_json(cleanup.owned_dir() / f"{handle}.json", record))
            print("Claude started in the analysis terminal.")
            return 0
        if record.get("multiplexer") in launcher.DIRECT:
            record["pane"] = multiplexers.get(record["multiplexer"]).analysis_start(record)
            core.save_json(cleanup.owned_dir() / f"{handle}.json", record)
            print("Claude started in the analysis terminal.")
            return 0
        if record.get("multiplexer") == "herdr":  # a new tab whose own program is Claude: nothing is typed (stage 3c)
            from .multiplexers import herdr

            herdr.analysis_check(record)  # herdr can hand a closed workspace's id to another

            def save(pane):
                record["pane"] = pane
                core.save_json(cleanup.owned_dir() / f"{handle}.json", record)

            herdr.start_agent(handle, "claude", None, ["claude"], [], workspace=record["workspace"],
                              path=record["cwd"], tab="analysis", save_pane=save)
            print("Claude started in the analysis terminal.")
            return 0
        row = orca.live(handle)
        if (record.get("kind") != "analysis" or record.get("multiplexer") != "orca" or
                record.get("terminal") != handle or record.get("workspace") != row["worktreeId"] or
                record.get("cwd") != row["worktreePath"]):
            raise core.CommandError("the terminal does not match its analysis record")
        orca.start_agent(record["pane"], "claude", handle, ["claude"], [],
                         expected_terminal=orca.terminal_identity(row))
    except (*runs.ERRORS, NotReady) as error:
        print(f"Analysis start could not be confirmed: {error}")
        return 1
    print("Claude started in the analysis terminal.")
    return 0


def interrupt_to(run, now, presence=None, session=None, proven=True):
    """The session whose turn a Stop may end, or None. Only a working session with no dialog open: Esc in a dialog
    denies it and ends the whole turn (docs/learnings/harnesses.md, "A denied Claude approval"). Working is the session's own
    word (no Stop event came since its last prompt or tool), however long ago and whatever its pull request's
    state: a quiet agent may be stuck in a turn. proven=False: whether a turn runs, even where no Stop is proven
    for the terminal or the worktree is off its branch (the chat's state)."""
    presence = presence or worktree_presence(run)
    target = reply_to(run, now, presence, REPLY + ("quiet",), session, anywhere=not proven)  # no dialog open, in any state a turn can run in
    state = answer(run, now, presence, session)["state"]
    if target is None or state not in ("working", "quiet") and not (session and target.get("state") == "working"):
        return None
    if not proven:
        return target
    if not by_inbox(target):  # nothing is pressed in a terminal; a relay turn stops by `muster relay cancel`
        return None
    return target if agent_inbox.usable(target, target.get("agent")) and not no_server(target) else None


def interrupt(args):
    """`muster interrupt <card>`: stop the run's working agent's turn by its inbox, or through its own app-server (codex).
    Prints one line for Home; 0 when the turn was stopped."""
    from . import chat  # lazy, as in gone(); chat imports track

    def say(line, code=1):
        print(line)
        return code

    gone = "Not stopped: the agent's session is gone"
    if core.agent_calling():  # as muster relay cancel: the person stops a turn, never another agent (#744)
        return say("Not stopped: an agent cannot stop a turn for the person")
    try:
        run = runs.load(args.card)
    except (OSError, ValueError):
        run = None
    if not isinstance(run, dict) or not is_ours(run) or run.get("retired"):
        return say("Not stopped: this is not a Full access run")
    presence = worktree_presence(run)
    if why := presence_refusal(presence):
        return say(why)
    if why := branch_refusal(run):
        return say(f"Not stopped. {why}")
    session = getattr(args, "session", None)  # as reply: only the run's chat session
    if session and (chat.session_of(run["card"]) or {}).get("session") != session:
        return say("Not stopped: this chat is of another session of the agent. Load the page again.")
    target = interrupt_to(run, time.time(), presence, session)
    if target is None:
        if why := branch_refusal(run):
            return say(f"Not stopped. {why}")
        if why := no_inbox(interrupt_to(run, time.time(), presence, session, proven=False)):
            return say(why)
        if why := no_server(interrupt_to(run, time.time(), presence, session, proven=False)):
            return say(f"Not stopped: {why}")
        return say("Not stopped: the agent is not working, has a dialog open, or Stop is not available for its terminal")
    if not alive(target.get("pid"), target.get("started")):
        return say(gone)
    try:
        if why := presence_refusal(record_presence(run["card"])):
            return say(why)
        if not alive(target.get("pid"), target.get("started")):
            return say(gone)
        if why := branch_refusal(run):
            return say(f"Not stopped. {why}")
        if not session_owns_track(run["card"], target):
            return say("Not stopped: the terminal changed tracks")
        outcome, detail = agent_inbox.deliver(target["agent"], target, "inspect")
        if outcome == "ok":
            if detail.get("state") != "busy":
                return say("Not stopped: the agent is not working")
            outcome, detail = agent_inbox.deliver(target["agent"], target, "interrupt", turn=detail.get("turn"),
                                                  session=target.get("session"))
        if outcome == "refused":
            return say(f"Not stopped: {detail}")
        if outcome != "ok":
            return say("Stop could not be confirmed: look at the agent's terminal")
        return say("Stopped.", 0)
    except Exception as error:  # noqa: BLE001 - core.CommandError, or a multiplexer name this engine does not know
        core.log("track", f"{args.card} interrupt: {' '.join(str(error).split())}")
        return say("Stop could not be confirmed: look at the agent's terminal")


def process_status(pid, started):
    """One observation for the mark and its journal line. Older callers can check a pid alone."""
    if type(pid) is not int or pid <= 0:
        return True, None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False, "pid-dead"
    except (OSError, OverflowError, ValueError):
        pass  # PermissionError can mean the process runs as another user.
    if started:
        seen = start_time(pid)
        if not seen:
            return None, "ps-failed"
        if seen != started:
            return False, "pid-reused"
    return True, None


def alive(pid, started=None):
    """None means ps could not confirm the process. Delivery requires a positive answer."""
    return process_status(pid, started)[0]


def start_time(pid):
    """The process's start time as ps prints it (to the second); None when ps cannot say."""
    try:
        return core.run(["ps", "-o", "lstart=", "-p", str(pid)], env={**os.environ, "LC_ALL": "C", "TZ": "UTC0"}, timeout=10).strip()  # lstart text follows locale and zone; the hook and muster reply must print the same
    except (core.CommandError, OSError):  # OSError: no ps on this machine
        return None


def session_name(payload):
    name = str(payload.get("session_id") or "unknown")
    return hashlib.sha256(name.encode()).hexdigest() if len(name) > 200 or re.search(r"/|\.\.", name) else name


def fingerprint(name, spec):
    """A tool and its input as one hash, as `hooked` compares them: an AskUserQuestion by its questions only, since its
    PostToolUse input gains `answers` (docs/learnings/harnesses.md, "muster: actionable decisions"), and any other
    input without its description."""
    from .bridge import tool_sha  # lazy: bridge imports decisions, which imports runs

    if isinstance(spec, dict) and "questions" in spec:
        spec = spec["questions"]
    elif isinstance(spec, dict):
        spec = {k: v for k, v in spec.items() if k != "description"}  # Codex 0.175 adds it to the PermissionRequest only
    return tool_sha(name, spec)


ASK_CUT = 300  # an ask's text is cut to this many characters


def question_of(question):
    options = question.get("options")
    options = [o.get("label") if isinstance(o, dict) else o for o in options] if isinstance(options, list) else []
    text = question.get("question") or question.get("title")
    return {"text": redact.secrets(text) if isinstance(text, str) else "",
            "options": [redact.secrets(o) for o in options if isinstance(o, str)]}


def question_blocks(questions):
    """Offer choices only when every question and option can be displayed."""
    blocks = []
    for item in questions:
        if not isinstance(item, dict) or not isinstance(options := item.get("options", []), list):
            return []
        question = question_of(item)
        if not question["text"].strip() or len(question["options"]) != len(options):
            return []
        blocks.append(question)
    return blocks


def ask_of(payload):
    """The ask this event opens, as the session file keeps it."""
    given = payload.get("ask")
    if isinstance(given, dict):
        item = {"question": given.get("text"), "options": given.get("options", [])}
        question = question_of(item)
        nowait = given.get("nowait") is True
        return {"kind": given.get("kind"), **question, "text": question["text"][:ASK_CUT], "nowait": nowait, "tool": None,
                **({"questions": blocks} if nowait and (blocks := question_blocks([item])) else {})}
    tool, spec = payload.get("tool_name"), payload.get("tool_input")
    spec = spec if isinstance(spec, dict) else {}
    questions = spec.get("questions")
    nowait = payload.get("hook_event_name") == "PostToolUse"
    first = questions[0] if isinstance(questions, list) and questions and isinstance(questions[0], dict) else None
    if first is not None or nowait:  # a nowait ask is always a question, even with no text
        kind, question = "question", question_of(first or {})
    else:
        detail = spec.get("command") or (json.dumps(spec) if spec else "")
        kind, question = "approval", {"text": redact.secrets(f"{tool}: {detail}")[:ASK_CUT], "options": []}
    blocks = question_blocks(questions) if nowait and first else []
    return {"kind": kind, **question, "text": question["text"][:ASK_CUT], **({"questions": blocks} if blocks else {}),
            "nowait": nowait, "tool": None if nowait else tool, "sha": None if nowait else fingerprint(tool, payload.get("tool_input")),
            # as Codex gave it, not redacted: its server matches the exact command. Only the session file holds it; never show or log it
            **({"command": spec["command"]} if kind == "approval" and payload.get("agent") == "codex" and isinstance(spec.get("command"), str) else {})}


SKILL_PHASES = ("brainstorm", "plan", "build", "review-branch", "debug")


def skill_entry(payload):
    """Return the entered skill, empty for an unrelated skill, or None without entry evidence."""
    if payload.get("phase_disabled") or payload.get("agent_id"):
        return None
    agent, hook = payload.get("agent"), payload.get("hook_event_name")
    if hook == "SubagentActivity" and agent in ("pi", "omp") and "skill_entry" in payload:
        skill = payload["skill_entry"]
        return skill if skill in SKILL_PHASES else "" if skill is None else None
    tool, prompt = payload.get("tool_input"), payload.get("prompt")
    if agent == "claude" and hook == "PostToolUse" and payload.get("tool_name") == "Skill" and isinstance(tool, dict):
        skill = tool.get("skill")
        if not isinstance(skill, str) or not re.fullmatch(r"[\w-]+(?::[\w-]+)?", skill):
            return None
    elif agent in ("claude", "codex") and hook == "UserPromptSubmit" and isinstance(prompt, str):
        prefix = "/" if agent == "claude" else r"\$"
        found = re.match(prefix + r"([\w-]+:[\w-]+)(?=\s|$)", prompt)
        if not found:
            return None
        skill = found[1]
    else:
        return None
    namespace, _, name = skill.partition(":")
    return name if namespace == "forge" and name in SKILL_PHASES else ""


def helper_hooked(link, path, saved, event, payload, at):
    """An event of a helper (a subagent: agent_id). It never moves its parent's state, time or process, and it never
    makes a session file. It does one thing: a PermissionRequest opens that helper's question (#851: its dialog waits
    for the person at the terminal, and no event of the parent says so), and the helper's next event of any other
    kind, its SubagentStop too, ends it: the helper went on, so its dialog is closed (#864). Each helper has its own
    question, so the parent's prompt or another helper's end never ends it. sessions() shows it as the run's.
    A helper in a worktree of its own has no run, and its events are dropped in hooks/track.sh."""
    helper = payload["agent_id"]
    if not saved["at"] or not isinstance(helper, str):
        return
    asks = saved.get("helper_asks") or {}
    if event == "ask":
        if saved.get("ended") or at <= saved.get("helper_end", 0):
            return  # a question from before the point where every helper's question ended, landing late
        asks[helper] = {**ask_of(payload), "helper": True, "at": at}
        asks[helper].pop("command", None)  # Home's Approve answers only the session's own Codex dialog (approve_of)
    elif helper in asks and asks[helper]["at"] <= at:  # hooks can land out of order: an older event ends nothing
        # ponytail: a parallel tool of the same helper that ends while its dialog is open ends the question early
        del asks[helper]
    else:
        return
    saved["helper_asks"] = asks
    if not asks:
        del saved["helper_asks"]
    core.save_json(path, saved)
    own = saved["state"] == "asking" and not (saved["ask"] or {}).get("nowait")  # the parent's own dialog is open
    if event == "ask" or not (asks or own):  # the log's wait is over when nobody asks any more
        with contextlib.suppress(OSError):
            launcher.append_receipt(runs.run_dir(link["card"]), {"event": "ask" if event == "ask" else "answer"}, payload, at)


def left_running(payload):
    """What of the session still runs at its Stop, from the running entries of Claude Code's background_tasks
    (tests/contract/hooks/stop-background.json): {"helpers": n, "commands": n}, the background subagents and the
    background shell commands, without a key whose count is 0. Any other agent kind sends no such list: {}."""
    tasks = payload.get("background_tasks")
    types = [task.get("type") for task in tasks if isinstance(task, dict) and task.get("status") == "running"
             ] if isinstance(tasks, list) else []
    # ponytail: only the types a real payload showed; add another when a captured payload shows it wakes the agent. A
    # dev server looks like any other command, so it holds the row at Wrapping up for WRAP after each Stop.
    counts = {"helpers": types.count("subagent"), "commands": types.count("shell")}
    return {key: count for key, count in counts.items() if count}


def drop_running(saved):
    """Forget what the last Stop left running."""
    for key in ("helpers", "commands"):
        saved.pop(key, None)


def hooked(link, event, payload, closed=False, held=False, bridged=False):
    """Record one hook event of one session of the run; always 0. closed: this event ended the session's held dialog
    (bridge.settle). held: a held dialog of the session is still open after it. bridged: this ask is held as a request
    (bridge.wait), so the request says whether its dialog is still open."""
    from . import stopping

    # Serialize with end's final check, without waiting for the sweep's GitHub read.
    with stopping.locked(link["card"]):
        if runs.load(link["card"]).get("retired"):
            return 0
        return _hooked(link, event, payload, closed, held, bridged)


def _hooked(link, event, payload, closed, held, bridged):
    path = session_dir(link["card"]) / f"{session_name(payload)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            saved = json.loads(path.read_text())
        except (OSError, ValueError):
            saved = {"state": "stopped", "at": 0, "agent": None, "address": None, "ask": None, "gone": False, "first": None}
        at = float(payload.get("at") or time.time())
        if event == "session-end":
            launcher.session_ended(runs.run_dir(link["card"]), payload, at=at)
        if payload.get("agent_id"):
            helper_hooked(link, path, saved, event, payload, at)
            return 0
        if at < saved["at"]:
            return 0
        before = bool(saved.get("gone")), bool(saved.get("ended"))
        if event in ("ask", "stop"):
            saved["gone"] = False
        skill = skill_entry(payload) if event == "prompt" else None
        only_skill = skill is not None and payload.get("hook_event_name") == "SubagentActivity"
        if not only_skill or not saved["at"]:
            saved["at"] = at
        if "first" in saved and saved["first"] is None:
            saved["first"] = at  # when this life of the session was first seen: chat.session_of orders sessions by it (#741)
        if isinstance(payload.get("session_id"), str) and payload["session_id"] not in ("", "unknown"):
            saved["session"] = payload["session_id"]
            if event == "session-end":
                saved["ended"] = True
            elif event == "prompt" and isinstance(payload.get("prompt"), str):
                if saved.get("ended"):
                    saved["first"] = at  # a resumed session starts again: it is not older than one that started while it was ended
                saved["ended"] = False
                launcher.prompt_seen(runs.run_dir(link["card"]), payload, at=at)
        saved["agent"] = payload.get("agent") or saved["agent"]
        moved = saved["address"] and payload.get("address") and payload["address"] != saved["address"]
        replaced = False
        if moved:
            saved["first"] = at  # in another terminal now: a session that was resumed there starts again, as one that had ended
        saved["address"] = payload.get("address") or saved["address"]
        folders = payload.get("inbox"), payload.get("outbox")  # only a Full access session's own hook comes here: a role's event files lose both keys (events.take)
        if all(isinstance(folder, str) and os.path.isabs(folder) for folder in folders):
            saved["inbox"], saved["outbox"] = folders
        server = payload.get("codex")  # a server-started Codex (hooks/track.sh): the client's address with "session"
        if (isinstance(server, dict) and isinstance(server.get("socket"), str) and os.path.isabs(server["socket"])
                and type(server.get("pid")) is int and isinstance(server.get("started"), str)
                and start_time(server["pid"]) == server["started"]):
            saved["codex"] = {key: server[key] for key in ("socket", "pid", "started")}
        elif payload.get("agent") == "codex" and saved.get("codex") and not agent_inbox.served(saved["codex"]):
            saved.pop("codex")  # the same session resumed by hand with no server: codex queue takes its messages. A live
            # server stays: one hook whose ps failed is no proof that it went
        if payload.get("native_owner"):
            saved["native_owner"] = payload["native_owner"]
            saved["native_track"] = payload.get("native_track") is True
        if payload.get("native_track") is True:
            saved["native_track"] = True
            address = saved["address"]
            if address.get("multiplexer") in ("orca", "herdr", "tmux", "rex"):
                saved["native_owner"] = native_owner(address["multiplexer"], address["pane"],
                                                       saved["agent"], payload.get("native_reporter"))
                saved["native_binding_at"] = json.loads(binding_path(address["multiplexer"], address["pane"]).read_text())["at"]
        if isinstance(payload.get("pid"), int) and not isinstance(payload["pid"], bool):
            changed = saved.get("pid") != payload["pid"]
            replaced = changed and saved.get("pid") is not None
            if replaced:
                saved["first"] = at  # another process: resumed after a kill that sent no SessionEnd
            saved["pid"] = payload["pid"]  # the agent's process (hooks/track.sh): reply checks it still runs
            started = start_time(payload["pid"])
            if started:
                replaced = replaced or (saved.get("started") is not None and saved["started"] != started)
                saved["started"] = started
            elif changed:
                saved.pop("started", None)  # never one pid's start time beside another pid
        if event == "session-end" or moved or replaced:
            saved.pop("phase", None)
        tasks = payload.get("background_tasks") if isinstance(payload.get("background_tasks"), list) else []
        # ponytail: a message that an agent's inbox submits while a helper's dialog is open counts as the person's prompt
        typed = (event == "prompt" and payload.get("hook_event_name") == "UserPromptSubmit"
                 and not str(payload.get("prompt") or "").startswith("<task-notification>"))
        if (event == "session-end" or moved or replaced or typed or event == "stop" and not any(
                isinstance(task, dict) and task.get("status") == "running" and task.get("type") != "shell"
                for task in tasks)):
            # No dialog of a helper is open now: the session or its process is gone, the person typed a prompt (no
            # prompt is typed past an open dialog; a helper's end wakes the parent with a task notification), or the
            # turn ended with nothing but a shell in the background. A question newer than this event stays.
            asks = {name: ask for name, ask in (saved.get("helper_asks") or {}).items() if ask["at"] > at}
            saved.pop("helper_asks", None)
            if asks:
                saved["helper_asks"] = asks
            saved["helper_end"] = at
        if skill is not None and not saved.get("ended"):
            saved["phase_at"] = at  # stays when the phase goes: status.phase_of asks which session entered a skill last
            if skill:
                saved["phase"] = skill
            else:
                saved.pop("phase", None)
        if (moved or replaced) and (saved["ask"] or {}).get("nowait"):
            saved.update(state="working", ask=None)
        ask = saved["ask"]
        post = payload.get("hook_event_name") in ("PostToolUse", "PostToolUseFailure")
        if only_skill and payload.get("agent") == "omp" and saved["state"] != "asking" and not saved.get("ended"):
            saved.update(state="working", gone=False, at=at)
        if event == "prompt" and not only_skill:
            if saved["state"] == "asking" and payload.get("hook_event_name") == "SubagentActivity":
                pass  # activity cannot answer a question
            elif saved["state"] == "asking" and post and (held or (ask or {}).get("nowait") and not closed):
                pass  # a tool completion does not answer an open question
            elif (saved["state"] == "asking" and post and ask and ask.get("tool") and not ask.get("held") and not closed
                    and ask.get("sha") != fingerprint(payload.get("tool_name"), payload.get("tool_input"))):
                pass  # a dialog with no request (Codex, a subagent): only its own tool and input ends it
            else:  # ponytail: a parallel tool that ends between a held ask and its request's creation ends it early
                saved.update(state="working", ask=None, gone=False)
        elif event == "ask":  # a held ask whose request ended (Home's Deny: Claude goes on) is over at the next tool
            opened = ask_of(payload)
            saved["ask_opened"] = max(time.time_ns(), (saved.get("ask_opened") or 0) + 1)  # each ask's own stamp
            if bridged:
                opened["held"] = True
            saved.update(state="asking", ask=opened)
        elif event == "stop":
            if not (saved["state"] == "asking" and ask and ask.get("nowait")):
                saved["state"] = "stopped"
                saved["stop_at"] = at
                drop_running(saved)
                saved.update(left_running(payload))
        elif event == "session-end":
            saved.update(state="stopped", ask=None)
            saved.pop("stop_at", None)
        if saved["state"] != "stopped" or "stop_at" not in saved:  # both say how the last Stop left the session
            drop_running(saved)
            saved.pop("stop_at", None)
        core.save_json(path, saved)
        if before[0] and not saved.get("gone"):
            journal.write(link["card"], "gone", session=saved.get("session") or path.stem, gone=False, why=[event], by="hook")
        if before[1] != bool(saved.get("ended")):
            journal.write(link["card"], "ended", session=saved.get("session") or path.stem,
                          ended=bool(saved.get("ended")), by="hook")
        name = payload.get("hook_event_name")
        kind = event if event in ("ask", "stop") else progress.HOOKED.get((event, name))
        open_question = saved["state"] == "asking" and not (saved["ask"] or {}).get("nowait")
        if ((kind == "tool" and open_question) or (kind == "stop" and (saved.get("helpers") or saved.get("commands")))
                or (kind in ("tool", "prompt") and saved.get("helper_asks"))):
            # the log says when the person is waited for: a parallel tool answers nothing, helpers or
            # commands still run, and while a helper asks, the parent's own work does not end that wait (helper_hooked
            # writes its end)
            kind = None
        if kind and name != "SubagentActivity":  # as progress.hooked does for a Sandboxed run
            with contextlib.suppress(OSError):  # status draws this history (progress.history); it never fails the hook
                launcher.append_receipt(runs.run_dir(link["card"]), progress.receipt(kind, payload), payload, at)
    return 0


def closed(card, session):
    """Claude closed the session's held dialog (SIGTERM to its hook: a denial in the terminal, which interrupts the turn,
    or Claude stopping): the session waits for the human, unless another held dialog of it is still open. An agent whose
    process is gone (a crash: track.sh's parent watch sends the SIGTERM) stays asking, so gone() still finds it."""
    from . import decisions  # lazy: decisions imports runs

    if any(r.get("run_card") == card and r.get("session") == session and r.get("kind") in ("question", "permission")
           for r in decisions.open_requests()):
        return
    path = session_dir(card) / f"{session}.json"
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            saved = json.loads(path.read_text())
        except (OSError, ValueError):
            return
        if saved.get("state") == "asking" and (saved.get("ask") or {}).get("held") and alive(saved.get("pid"), saved.get("started")):
            # `at` stays: a newer time would make hooked drop the agent's next event. `closed` is the SIGTERM's own time,
            # so the age counts from the denial (#487: a dialog open for a day read idle).
            saved.update(state="stopped", ask=None, closed=time.time())
            core.save_json(path, saved)


def git(cwd, *args):
    return core.run(["git", "-C", str(cwd), *args]).strip()


def git_path(cwd, flag):
    path = Path(core.run(["git", "-C", str(cwd), "rev-parse", "--path-format=absolute", flag],
                         keep_newlines=True).removesuffix("\n"))
    if not path.is_absolute():
        raise ValueError("Git did not return an absolute path")
    return path


def points_back(git_dir, top):
    backlink = os.fsdecode((git_dir / "gitdir").read_bytes().removesuffix(b"\n"))
    return (git_dir / backlink).resolve() == (Path(top) / ".git").resolve()


def same_tree(run, git_dir, top, card, nonce):
    return (isinstance(run, dict) and is_ours(run) and bool(nonce)
            and (run.get("card"), run.get("nonce")) == (card, nonce)
            and git_dir.resolve().parent == Path(run.get("clone") or run["launch"]["clone"]).resolve() / ".git" / "worktrees"
            and points_back(git_dir, top))


def owns_link(git_dir, top, card):
    """Check that a Full access link names the record for this Git worktree."""
    try:
        run = runs.load(card)
        nonce = (git_dir / "muster-card.nonce").read_text().strip()
        return same_tree(run, git_dir, top, card, nonce) and "retired" not in run and run.get("worktree") == top
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        return False


def make(cwd):
    """The id of the record for the linked worktree at cwd, made when there is none; None when this is no place for one."""
    from . import adhoc  # lazy: adhoc imports runs at the top of the module

    try:
        top = str(git_path(cwd, "--show-toplevel"))
        git_dir = git_path(cwd, "--absolute-git-dir")
        common = git_path(cwd, "--git-common-dir")
        if git_dir == common:  # the main checkout
            return None
        link = git_dir / core.CARD_FILE
        nonce_file = git_dir / "muster-card.nonce"
        known = None
        if link.is_file():
            try:
                known = json.loads(link.read_text())
                card = known["card"]
            except (ValueError, KeyError, TypeError):  # a torn link is as good as none: make it again
                known = None
        if known is not None:
            if known.get("kind") != KIND:  # an issue run's link
                return None
            if known.get("worktree") == top and owns_link(git_dir, top, card):
                return card
        clone = common.parent
        origin = git(clone, "remote", "get-url", "origin")
    except (core.CommandError, ValueError, OSError):
        return None
    match = adhoc.ORIGIN.search(origin)
    if not match:
        return None
    repo = match.group(1)
    runs.runs_dir().mkdir(parents=True, exist_ok=True)
    with open(runs.runs_dir() / "launch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if nonce_file.is_file():
            nonce = nonce_file.read_text().strip()
            if nonce and (recovered := own_run(repo, top, nonce, include_moved=True)):
                card, _ = recovered
                try:
                    with launcher.launch_lock(runs.run_dir(card)):
                        run = runs.load(card)
                        if "retired" in run or not same_tree(run, git_dir, top, card, nonce_file.read_text().strip()):
                            return None
                        if run["worktree"] != top:
                            if (not moved(run, git_dir) or json.loads(link.read_text())["card"] != card
                                    or git_path(top, "--absolute-git-dir") != git_dir):
                                return None
                            run["worktree"] = run["launch"]["path"] = top
                            core.save_json(runs.run_dir(card) / "run.json", run)
                        fields = ("card", "repo", "title", "worktree", "base", "branch", "kind")
                        core.save_json(link, {key: run[key] for key in fields})
                        return card
                except (launcher.LaunchFailure, OSError, ValueError, KeyError, TypeError, core.CommandError):
                    return None
        if known:
            try:
                previous = runs.load(known["card"])
                if ("retired" not in previous
                        or not same_tree(previous, git_dir, top, known["card"], nonce_file.read_text().strip())):
                    return None
            except (OSError, ValueError, KeyError, TypeError):
                return None
        try:
            branch = git(cwd, "branch", "--show-current")
        except core.CommandError:
            return None
        if not branch:
            return None
        held = adhoc.branch_holder(repo, branch)
        if held and not is_ours(runs.load(held)):
            return None
        if not nonce_file.is_file():
            tmp = nonce_file.with_name(nonce_file.name + ".tmp")
            tmp.write_text(secrets.token_hex(8))
            os.replace(tmp, nonce_file)
        nonce = nonce_file.read_text().strip()
        base, _ = launcher.base_of(clone, None)
        card = runs.new_id()
        # A Full access run's own new record, under runs/launch.lock: not runs.patch, which is for a Sandboxed run.
        core.save_json(runs.run_dir(card) / "run.json", {
            "card": card, "repo": repo, "clone": str(clone), "branch": branch, "base": base, "title": branch,
            "kind": KIND, "worktree": top, "made": time.time(), "nonce": nonce, "carried": True,
            "launch": {"clone": str(clone), "branch": branch, "base": base, "path": top}})
        session_dir(card).mkdir(parents=True, exist_ok=True)
        core.save_json(link, {"card": card, "repo": repo, "title": branch, "worktree": top, "base": base,
                              "branch": branch, "kind": KIND})
    return card


def native_owner(multiplexer, pane, kind, reporter):
    from . import multiplexers

    if (multiplexer not in ("orca", "herdr", "tmux", "rex") or not isinstance(pane, str) or not pane
            or kind not in ("claude", "codex", "pi", "omp") or type(reporter) is not int or reporter <= 1):
        return None
    return multiplexers.get(multiplexer).track_owner(pane, kind, reporter)


def binding_path(multiplexer, pane):
    key = hashlib.sha256(json.dumps([multiplexer, pane]).encode()).hexdigest()
    return runs.runs_dir().parent / "track-bindings" / (key + ".json")


def resolve_binding(multiplexer, pane, kind, reporter, at=None, owner=None):
    try:
        owner = owner or native_owner(multiplexer, pane, kind, reporter)
        if not owner:
            return "invalid", None
        path = binding_path(multiplexer, pane)
        if not path.exists():
            return "absent", None
        saved = json.loads(path.read_text())
        if saved["owner"] != owner:
            return "absent", None
        if at is not None and (type(at) not in (int, float) or at < saved["at"]):
            return "invalid", None
        if saved.get("released"):
            return "invalid", None
        top = str(git_path(saved["track"], "--show-toplevel").resolve())
        if top != saved["track"]:
            return "invalid", None
        if saved.get("card") and not owns_link(git_path(top, "--absolute-git-dir"), top, saved["card"]):
            return "invalid", None
        return "bound", top
    except (OSError, ValueError, KeyError, TypeError, core.CommandError):
        return "invalid", None


def bind_native(multiplexer, pane, kind, reporter, cwd, release=False):
    at = time.time()
    owner = native_owner(multiplexer, pane, kind, reporter)
    if not owner:
        return False
    top = str(git_path(cwd, "--show-toplevel").resolve())
    git_dir = git_path(top, "--absolute-git-dir")
    common = git_path(top, "--git-common-dir")
    path = binding_path(multiplexer, pane)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if native_owner(multiplexer, pane, kind, reporter) != owner:
            return False
        try:
            previous = json.loads(path.read_text())
        except FileNotFoundError:
            previous = {}
        if previous.get("owner") == owner and previous.get("at", 0) > at:
            return False
        card = make(top) if git_dir != common and not release else None
        if git_dir != common and not card and not release:
            return False
        if native_owner(multiplexer, pane, kind, reporter) != owner:
            return False
        core.save_json(path, {"owner": owner, "track": top, "card": card, "at": at, "released": release})
    return True


def track(args):
    """The hook's entry: print the run's id; never fail the agent."""
    try:
        if getattr(args, "detect", False):
            from . import multiplexers

            name = getattr(args, "multiplexer", None) or "tmux"
            if name not in launcher.DIRECT or not args.agent or not args.reporter:
                return 2
            address = multiplexers.get(name).discover(args.agent, args.reporter)
            if address:
                print(address)
                return 0
            return 1
        if getattr(args, "bind", False) or getattr(args, "resolve", False) or getattr(args, "release", False):
            # only a resolve may name no process: Orca and herdr list agents with no pid
            if not all((args.multiplexer, args.pane, args.agent)) or not (args.resolve or args.reporter):
                return 2
            if args.resolve:
                # Home asks every 5 s: no binding is no lookup, and a failed lookup is not logged
                if args.reporter is None and not binding_path(args.multiplexer, args.pane).exists():
                    return 1
                try:
                    if args.reporter is None:
                        from . import multiplexers

                        owner = multiplexers.get(args.multiplexer).track_owner(args.pane, args.agent)
                    else:
                        owner = native_owner(args.multiplexer, args.pane, args.agent, args.reporter)
                except Exception:  # noqa: BLE001 - any failure to look is "unknown"
                    owner = None
                if not owner:
                    return 3  # nobody can say now; 2 is a binding that names no track any more (released, or its worktree is gone)
                state, path = resolve_binding(args.multiplexer, args.pane, args.agent, args.reporter, None, owner)
                if path:
                    print(path)
                return {"bound": 0, "absent": 1, "invalid": 2}[state]
            if not args.cwd:
                return 2
            return 0 if bind_native(args.multiplexer, args.pane, args.agent, args.reporter, args.cwd,
                                    release=getattr(args, "release", False)) else 2
        if not args.cwd:
            return 2
        card = make(args.cwd)
        if card:
            print(card)
    except Exception as error:  # noqa: BLE001 - a hook must exit 0 and never block the agent
        core.log("track", f"{args.cwd}: {error}")
        if getattr(args, "bind", False) or getattr(args, "resolve", False) or getattr(args, "release", False):
            return 2
    return 0


TASK = re.compile(r"^- \[[ xX]\] T\d+\b", re.MULTILINE)


def closed_before(pr, made):
    """A merged or closed pull request that ended before the run was made: an old one of a reused branch name."""
    if not made or pr.get("state") == "OPEN":
        return False
    try:
        return datetime.fromisoformat(pr["closedAt"].replace("Z", "+00:00")).timestamp() < made
    except (KeyError, ValueError, AttributeError):
        return False


@contextlib.contextmanager
def pr_lock(path):
    with open(path.with_name("pr.json.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def reread(card):
    """Mark the saved pull request reading old, so the next sweep reads GitHub again. Never raises OSError: a save that
    fails (a full disk, an unwritable run folder) is logged, and a log that fails too (the same full disk) is dropped.
    The old reading then stays, and ask_merge's stale check keeps it from making a new card each sweep (#460)."""
    path = runs.run_dir(card) / "pr.json"
    if path.exists():
        try:
            with pr_lock(path):
                core.save_json(path, {**pr_of(card), "at": 0, "tried": 0})
        except OSError as error:
            with contextlib.suppress(OSError):  # the log is on the same disk
                core.log("track", f"{card}: pull request reread not saved: {error}")


def read_pr(run, now, force=False, presence=None):
    """(reading, asked). The run's pull request, read from GitHub and saved in runs/<card>/pr.json when there is no
    reading or it is older than decisions.CHECKS_OLD (or force). A failed read keeps the old reading and notes the try."""
    from . import decisions  # lazy: decisions imports runs

    card, saved = run["card"], pr_of(run["card"])
    fresh = now - max(saved.get("at") or 0, saved.get("tried") or 0) < decisions.CHECKS_OLD
    # a merged run is read again only while its worktree stays: the agent may open a new pull request there (#458); and
    # once more, with force, before it is retired (unsettled, #592)
    if (not decisions.ASK_GITHUB or (fresh and not force)
            or (saved.get("state") == "merged" and not force and (presence or worktree_presence(run)) == "removed")):
        return saved, 0
    path = runs.run_dir(card) / "pr.json"
    try:
        found = pulls.of_branch(run["repo"], run["branch"], timeout=decisions.CHECKS_WAIT)
        end = next_made(card, run)
        ours = [p for p in found if p.get("headRefName") == run["branch"] and p.get("baseRefName") == run["base"]
                and not p.get("isCrossRepository") and not closed_before(p, run.get("made"))
                and (not end or closed_before(p, end))]
        # the newest open one, else the newest merged, else the newest
        pick = max(ours, key=lambda p: ({"OPEN": 2, "MERGED": 1}.get(p["state"], 0), p["number"]), default=None)
        if pick is None:
            got = {"at": now, "state": "none"}
        else:
            lines = TASK.findall(pick.get("body") or "")
            got = {"at": now, "state": "merged" if pick["state"] == "MERGED" else "closed" if pick["state"] == "CLOSED"
                   else "draft" if pick.get("isDraft") else "ready", "number": pick["number"], "url": pick["url"],
                   "head": pick.get("headRefOid"), "done": sum("[ ]" not in x for x in lines), "total": len(lines)}
        done = max((p for p in ours if p["state"] == "MERGED"), key=lambda p: (p.get("mergedAt") or "", p["number"]),
                   default=None)
        if done:
            got["last_merged"] = {"number": done["number"], "url": done["url"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, core.CommandError) as error:
        got = None
        with contextlib.suppress(OSError):
            core.log("track", f"{card}: pull request unreadable: {error}")
    try:
        with pr_lock(path):
            saved = pr_of(card)
            if (saved.get("at") or 0) > now:
                return saved, 1
            if got is None:
                if (saved.get("tried") or 0) >= now:
                    return saved, 1
                got = {**saved, "tried": now}
            elif (saved.get("tried") or 0) > now:
                got["tried"] = saved["tried"]
            core.save_json(path, got)
            return got, 1
    except OSError as error:
        with contextlib.suppress(OSError):
            core.log("track", f"{card}: pull request reading not saved: {error}")
        return saved, 1


def read_at_stop(card):
    """A session of the run ended its turn: read its pull request now, whatever the age of the saved reading, so the
    row says how the pull request stands after this turn and not before it (answer's "reading the pull request" holds
    until then). Under the run's lock, as the sweep reads it, waiting out a sweep that holds it; the time of the
    reading is taken after the wait, so it is never older than the Stop. Never raises: a hook never fails the agent."""
    from . import decisions  # lazy: decisions imports runs

    try:
        with launcher.launch_lock(runs.run_dir(card), wait=decisions.CHECKS_WAIT + 2):
            run = runs.load(card)
            if is_ours(run) and not (run.get("retired") or {}).get("archived"):
                read_pr(run, time.time(), force=True)
    except Exception as error:  # noqa: BLE001 - a hook-fed record can be anything
        runs.log(f"{card} read at stop: {error}")


def records(retired=False):
    """(card, run) of every Full access run record whose retirement, if any, is not finished (a failed end is retried);
    with `retired`, of every one."""
    for file in sorted(runs.runs_dir().glob("*/run.json")):
        try:
            run = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(run, dict) and is_ours(run) and (retired or not (run.get("retired") or {}).get("archived")):
            yield file.parent.name, run


def own_run(repo, top, nonce, *, include_moved=False):
    """Find the live record for this worktree when its link is missing or torn."""
    from . import status

    omitted = []
    for card, run, _ in status.records(omitted):
        if (is_ours(run) and "retired" not in run and (include_moved or run.get("worktree") == top)
                and (str(run.get("repo", "")).lower(), run.get("nonce")) == (repo.lower(), nonce)):
            return card, run
    if omitted:
        raise core.LaunchError("The run list could not be read completely")
    return None


def fill(now, most, presences=None):
    """Read the pull request of each Full access run until `most` reads have asked GitHub."""
    asked = 0
    for card, run in records():
        if asked >= most:
            break
        try:
            asked += read_pr(run, now, presence=(presences or {}).get(card))[1]
        except Exception as error:  # noqa: BLE001 - one broken record must not hide the others
            runs.log(f"{card} status pull request: {error}")


def open_session(saved):
    return isinstance(saved, dict) and not saved.get("ended") and not saved.get("gone")


def any_open(card):
    for path in session_dir(card).glob("*.json"):
        saved = json.loads(path.read_text())
        if not isinstance(saved, dict):
            continue
        if open_session(saved) or saved.get("unknown"):
            return True
        # /clear ends the session while its agent can still be running.
        pid = saved.get("pid")
        if saved.get("ended") and not saved.get("gone") and type(pid) is int and pid > 0:
            if alive(pid, saved.get("started")) is not False:
                return True
    return False


def end_sessions(card, now):
    """The worktree is gone. End only its session records, never a process that may have replaced the agent."""
    for path in sorted(session_dir(card).glob("*.json")):
        with open(path.with_name(path.name + ".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            saved = json.loads(path.read_text())
            if not open_session(saved):
                continue
            saved.update(ended=True, state="stopped", ask=None, at=now)
            saved.pop("helper_asks", None)
            saved.pop("stop_at", None)
            drop_running(saved)
            core.save_json(path, saved)
            journal.write(card, "ended", at=now, session=saved.get("session") or path.stem, ended=True, by="sweep")
            launcher.session_ended(runs.run_dir(card), {"session_id": saved.get("session")}, at=now)


def end(card, reason, wait=0, *, removed_at=None):
    """End a run that is over: run.json "retired", its local requests ended, then "retired" "archived", which ends it
    for good (records(), adhoc.branch_holder, status.over). Removes nothing outside runs/<card>/: no worktree, branch or
    terminal. Returns a refusal or None. Raises launcher.LaunchFailure while another step holds the run, after `wait` seconds."""
    from . import cleanup, decisions, inbox, stopping  # lazy: all import runs

    with launcher.launch_lock(runs.run_dir(card), wait=wait):  # mark_retired writes run.json under it
        run = runs.load(card)
        retired = run.get("retired") or {}
        if retired.get("archived"):
            return
        refusal = f"{card}: open-agent — an agent may still be open. End the session before archiving."
        waiting = f"{card}: waiting for a release or a final pull request reading. Try again later."
        if retired:
            reason = retired["reason"]
        elif removed_at is None:
            if any_open(card):
                return refusal
            if unsettled(card, run, time.time()):
                return waiting
        with stopping.locked(card):
            if not retired:
                if removed_at is None and any_open(card):  # a hook may have arrived during the release check
                    return refusal
                # Status can save a merge without the launch lock. Keep its writer out through the first mark.
                with pr_lock(runs.run_dir(card) / "pr.json"):
                    if release_pending(card, run, pr_of(card)):
                        return waiting
                    live = None
                    with contextlib.suppress(Exception):
                        live = sum(1 for one in sessions(card) if not one.get("gone") and not one.get("ended"))
                    if removed_at is not None:
                        end_sessions(card, removed_at)
                    cleanup.mark_retired(card, reason)
                with contextlib.suppress(Exception):  # the journal never stops a retire
                    at = time.time()
                    journal_pr(card, at)
                    journal.write(card, "retired", at=at, reason=reason,
                                  state=(journal.last(card, "state") or {}).get("state"), live=live)
            inbox.end_asks(card)
            for req in decisions.for_run_card(card):
                if req["status"] == "answered" and not req.get("release") and req["kind"] in ("question", "permission", "feedback", "build"):
                    decisions.end_delivery(req, "failed", "The run was archived. Nothing was sent.")
            cleanup.mark_retired(card, reason, archived=True)


def presence(card, saved, age):
    from . import multiplexers

    pid, address = saved.get("pid"), saved.get("address")
    if type(pid) is int and pid > 0:
        there, reason = process_status(pid, saved.get("started"))
        if not there or saved.get("started"):
            return there, reason
        if not isinstance(address, dict):
            return None, "no-start-time"
    elif not isinstance(address, dict):
        return (True, None) if age < 86400 else (False, "expired")
    try:
        if not session_owns_track(card, saved, unknown_raises=True):
            return False, "owner"
        mux = multiplexers.get(address["multiplexer"])
        if address["multiplexer"] == "relay":
            agent = mux.agent(address["pane"], unknown_raises=True)
        else:
            agent = mux.agent(address["pane"])
        return (True, None) if agent is not None else (False, "no-agent")
    except multiplexers.PsFailed:
        return None, "ps-failed"
    except multiplexers.Unknown:
        return None, "adapter"
    except Exception as error:  # noqa: BLE001 - an adapter that cannot tell leaves the mark alone
        runs.log(f"{card} session check: {error}")
        return None, "adapter"


def gone(card, path, now):
    """Check quiet sessions, recent approvals and every Stop. Only a stopped session can undo its mark here."""
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        saved = json.loads(path.read_text())
        state, pid = saved.get("state"), saved.get("pid")
        age = now - (saved.get("at") or 0)
        if state not in ("working", "asking", "stopped"):
            return
        if saved.get("gone") and not (state == "stopped" and type(pid) is int and pid > 0 and saved.get("started")):
            return
        if state != "stopped" and age < QUIET:
            if state != "asking" or (saved.get("ask") or {}).get("kind") != "approval":
                return
            there, reason = process_status(pid, saved.get("started"))
            if there is not False:
                return
        else:
            there, reason = presence(card, saved, age)
        unknown = there is None
        transition = unknown != bool(saved.get("unknown"))
        changed = not unknown and bool(saved.get("gone")) != (not there)
        if not (transition or changed):
            return
        if unknown:
            saved["unknown"] = True
        else:
            saved.pop("unknown", None)
            saved["gone"] = not there
        core.save_json(path, saved)
        session = saved.get("session") or path.stem
        if transition:
            journal.write(card, "unknown", at=now, session=session, unknown=unknown, why=[reason] if unknown else [], by="sweep")
        if not changed:
            return
        journal.write(card, "gone", at=now, session=session, gone=saved["gone"],
                      why=[reason] if saved["gone"] else [], by="sweep")
        # The run's event log follows the mark (#857): a killed session sends no SessionEnd, so its end line is written
        # here, or its wait reads as open for as long as the log holds its Stop. Only a stopped session's mark is
        # taken back, and that session waits for the person again, unless its Stop left something running (that Stop
        # opened no wait). A session that ended by itself has its end line, and waits for nobody.
        line = {"ended": True} if not there else None if saved.get("helpers") or saved.get("commands") else {"event": "stop"}
        if saved.get("session") and not saved.get("ended") and line:
            with contextlib.suppress(OSError):
                launcher.append_receipt(runs.run_dir(card), line, {"session_id": saved["session"]}, now)


def ended_at(req):
    """When the request went stale: the time of its last stale step in the audit trail, else 0."""
    return max((a.get("at") or 0 for a in req.get("audit") or [] if a.get("step") == "stale"), default=0)


def ask_merge(card, run, pr):
    """The Merge request of a ready pull request, made once per head while one is open, answered, executing or done; the
    requests of an older head go stale. One that ended as queued ends as failed once GitHub no longer merges the pull
    request by itself (a check failed in the merge queue, or auto-merge was turned off), and the next one asks (#852):
    the same rule as states.queue_ended for a Sandboxed run."""
    from . import decisions, progress  # lazy: both import runs

    found = decisions.for_run_card(card, "build")  # newest first
    held = next((r for r in found if r.get("head") == pr.get("head")
                 and r.get("status") in ("open", "answered", "executing", "done")), None)
    if held:  # a failed one is handed back, a stale one is gone: neither blocks
        # ponytail: one gh call a sweep while a merge is queued, as states.outside has; a webhook would be the upgrade
        if decisions.result_of(held) != "queued" or decisions.queue_state(pr["url"], head=pr["head"]) != "OPEN":
            return
        decisions.transition(held["id"], ("done",), "failed", **decisions.ended_as(None, decisions.QUEUE_ENDED))
    last = next((r for r in found if r.get("head") == pr.get("head")), None)
    if last and last.get("status") == "stale" and ended_at(last) >= (pr.get("at") or 0):
        return  # the reading is older than this head's dead request: one that could not be saved (#460) asks nothing
    name, base = progress.pr_name(pr["url"]), run["base"]
    label = decisions.LABELS["merge"].format(pr=name)
    req = decisions.create(
        "build", card, run={"repo": run["repo"], "branch": run["branch"], "base": base, "kind": KIND}, head=pr["head"],
        base=base, pr=pr["url"], review="", summary="", feedback=None, activation=None, cycle=1, proposal=None, wait=None,
        actions=["merge"], choices=[[label]], recommended=None, hints=[f"• {label}: puts it into {base} now, as it stands."],
        **decisions.asked("build", f"The queued merge of {name} ended with no merge. Merge it again?" if held
                          else f"{name} is ready. Merge it?", [{"label": label, "description": ""}]))
    decisions.stale_others(card, ("build",), req["id"], "superseded by a newer head")


def carry(card, run):
    """Once for a run that is not Sandboxed and was made before the engine made the run id: a Full access run, or a
    record of the old builder. An old card of it that a person archived by hand ends it, as `muster archive` ends it
    now. Then run.json "carried" is true and the old card is never read again. An old card file that cannot be read
    raises OSError before anything is written: the next flush tries again. Raises launcher.LaunchFailure while another
    step holds the run."""
    from . import cleanup  # lazy: cleanup imports runs

    old = carries.left(card) or {}
    with launcher.launch_lock(runs.run_dir(card)):  # mark_retired and runs.patch write run.json under it
        if old.get("status") == "archived" and not (runs.load(card).get("retired") or {}).get("archived"):
            if is_ours(run):
                if why := end(card, "archived by hand"):
                    return why
            else:  # the old builder's record: nothing runs, so its retirement alone
                cleanup.mark_retired(card, "archived by hand", archived=True)
        runs.patch(card, carried=True)


def next_made(card, run):
    """When the next run of the same repository and branch was made (a worktree added again), retired or not, or None. A
    pull request that closed before then is this run's, and a later or an open one is the next run's: without this both
    runs take in one pull request (one commit, two changes, two rows), or neither does."""
    return min((r["made"] for other, r in records(retired=True)
                if other != card and (r.get("repo") or "").lower() == run["repo"].lower() and r.get("branch") == run["branch"]
                and (r.get("made") or 0) > (run.get("made") or 0)), default=None)


def release_pending(card, run, pr):
    from . import release  # lazy: release imports status, which imports this module

    merged = merged_of(pr)
    # Enrollment can move the merge from awaited to owned between these reads.
    return bool(merged and release.awaited(card, run["repo"], merged["number"])) or release.owns(card)


def unsettled(card, run, now):
    """Keep a run for an outstanding release or an unreadable final reading. Even a repository that never
    releases can have a merge between the cached reading and removal of the worktree."""
    if release_pending(card, run, pr_of(card)):
        return True
    pr, asked = read_pr(run, now, force=True)
    # A status read newer than the sweep can still predate the removal and displace this final read.
    return bool(asked and pr.get("at") != now) or release_pending(card, run, pr)


def retire_removed(card, run, now, reason, presence=None, held=None):
    if (presence or worktree_presence(run)) != "removed":
        return False
    with launcher.launch_lock(runs.run_dir(card)):
        current = runs.load(card)
        if not is_ours(current) or (current.get("retired") or {}).get("archived"):
            return False
        if not current.get("retired"):
            if held is None:
                held = unsettled(card, current, now)
            if held or worktree_presence(current) != "removed":
                return False
        return end(card, reason, removed_at=now) is None


PR_FACTS = ("state", "number", "url", "head", "done", "total", "last_merged")


def journal_pr(card, now):
    """Log the PR reading in pr.json when it differs from the last one logged."""
    pr = pr_of(card)
    reading = {key: pr.get(key) for key in PR_FACTS}
    logged = (journal.last(card, "pr") or {}).get("reading")
    if reading != logged and (logged is not None or reading["state"] != "none"):
        journal.write(card, "pr", at=now, reading=reading)


def journal_state(card, now, row):
    """Log the row state the sweep computed when it differs from the last one logged."""
    seen = journal.last(card, "state") or {}
    if (seen.get("state"), seen.get("actor")) != (row["state"], row.get("actor")):
        journal.write(card, "state", at=now, state=row["state"], actor=row.get("actor"))


def sweep(now=None):
    """For each live Full access run: read its pull request, ask whether a quiet agent is gone, and end the run
    when its worktree is gone and no release of it is on its way (unsettled). One broken run never stops the next."""
    from . import decisions, progress  # lazy: both import runs

    now = time.time() if now is None else now
    for card, run in records():
        try:
            with launcher.launch_lock(runs.run_dir(card)):
                run = runs.load(card)
                if not is_ours(run) or (run.get("retired") or {}).get("archived"):
                    continue
                if retired := run.get("retired"):
                    end(card, retired["reason"])
                    continue
                presence = worktree_presence(run)
                held = None
                if presence == "removed":
                    held = unsettled(card, run, now)
                else:
                    read_pr(run, now, presence=presence)
                for path in sorted(session_dir(card).glob("*.json")):
                    try:
                        gone(card, path, now)
                    except (OSError, ValueError, KeyError) as error:
                        runs.log(f"{card} session {path.name}: {error}")
                row = answer(run, now, presence)
                journal_pr(card, now)
                if row["state"] != "ended":  # "ended" is logged below, only if the run stays: else its retire keeps the state before it
                    journal_state(card, now, row)
                if row["state"] == "ready":
                    ask_merge(card, run, pr_of(card))
                if req := progress.build_request(card):  # its checks, so the request and the row say what a tap would meet
                    decisions.read_checks(req, now)
                if not retire_removed(card, run, now, "worktree gone", presence, held) and row["state"] == "ended":
                    journal_state(card, now, row)
        except Exception as error:  # noqa: BLE001 - a hook-fed record can be anything
            runs.log(f"{card} track sweep: {error}")
