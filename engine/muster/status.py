"""status: one read-only picture of every live run and of what waits on a person, for any surface (surface API v2).
Nothing here moves a card or answers a request; the one thing it writes is runs/<card>/checks.json, the reading of a
reviewed pull request's checks, when the sweep has left none or an old one."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, conversation, core, decisions, hermes_private, inbox, progress, runs, track

LASTING = ("failing", "orphan", "open-agent")  # kinds shown for a card that is not on the board
OWN_WAIT = 5  # seconds the git call of worktree_own may take: Home polls status, so a hung worktree must not stall it
OWN_WORKERS = 16  # worktree_own calls at once: git calls on many runs wait together, so a hung mount costs one OWN_WAIT in all


def cards(comments=True):  # comments=False reads no card: the blocked reasons are the one per-card read
    """Every card that is not archived, as inbox.reviews and inbox.blocked read one: id, title, status, key,
    block_kind, comments. Under Hermes the cards come from hermes_private.task_rows."""
    if config.standalone:
        from . import files_backend

        return [c for c in files_backend.cards(config.settings["board"]) if c["status"] != "archived"]
    found = []
    for card, title, status, key, kind in hermes_private.task_rows(core.board_db()):
        shown_comments = []
        if comments and status == "blocked":
            shown = json.loads(core.kanban("show", card, "--json"))["comments"]
            shown_comments = [{**c, "body": hermes_private.block_reason(c["body"])} for c in shown]
        found.append({"id": card, "title": title, "status": status, "key": key, "block_kind": kind, "comments": shown_comments})
    return found


def records():
    """(card, record, file) of every run: runs/<card>/run.json. An unreadable record is skipped: one bad file must not hide
    every other run."""
    for file in sorted(runs.runs_dir().glob("*/run.json")):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("repo") and isinstance(rec.get("launch"), dict):
            yield file.parent.name, rec, file


def unchecked(now):
    """Whole minutes since the last flush when that is five or more, else 0. A sandboxed run moves only when
    something runs `muster flush`. ponytail: a home that was never flushed has no file and says nothing."""
    try:
        gone = now - (runs.runs_dir() / "flush.lock").stat().st_mtime
    except OSError:
        return 0
    return int(gone // 60) if gone >= 300 else 0


def moved_at(rec):
    """The time of the run's last state move (run.json state.since), 0 with none: a hand merge touches no activity file (#500)."""
    state = rec.get("state")
    return int(state.get("since") or 0) if isinstance(state, dict) else 0


def ours(card, rec, file, now):
    """A Full access run's entry: its state, actor and why come from track.answer, not from the Sandboxed table."""
    a, launch, pr = track.answer(rec, now), rec["launch"], track.pr_of(card)
    last = track.newest(rec, track.sessions(card))
    return {"card": card, "repo": rec["repo"], "clone": launch.get("clone"), "branch": launch.get("branch"),
            "base": launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"),
            "multiplexer": None, "agent": last.get("agent"), "locked_in": False, "role": None, "state": a["state"],
            "text": a["text"], "step": None, "tasks": {"done": pr.get("done"), "total": pr["total"]} if (pr.get("total") or 0) > 0 else None,
            "pr": pr.get("url"), "title": rec.get("title") or "",
            "updated_at": int(max(track.seen(last), file.stat().st_mtime, moved_at(rec))), "release": None, "run_state": a["state"],
            "problem": None, "actor": a["actor"], "why": a["why"], "kind": "full-access",
            "reply": track.reply_to(rec, now) is not None}


def entry(card, rec, file, now, waits, requests):
    from . import pipeline, release  # lazy, as runs.flush imports it: pipeline imports adhoc at the top of the module

    launch, step, tasks, pr = rec["launch"], None, None, None
    if track.is_ours(rec):
        return ours(card, rec, file, now)
    if rec.get("pipeline"):
        state = pipeline.load(card)
        step, pr = state["step"], state.get("pr")
        tasks = {"done": sum(t["state"] == "done" for t in state["tasks"]), "total": len(state["tasks"])}
    times = progress.mtimes(card)
    if pr is None and "review" in times:
        pr = (progress.activity(card) / "review").read_text().strip() or None
    got = run_state = problem = actor = why = None
    try:
        from . import states  # lazy: states imports status

        got = states.check(card, now, requests, confirm=False)
        if got:
            run_state = got[0]
            if got[0] is not None:
                actor = progress.who_acts(got, waits.get(card, []), card)
                why = progress.why_line(got[0], actor, card, now)  # the table's line, and at recommended the check words
            # what the sweep told: a difference, or a stuck state whose actor is not a session
            shown = got and (got[2] == "differs" or got[2] == "stuck" and got[1] != "session")
            if shown and states.key(card, got[0], got[2]) in states.told(card):  # a session's agent is not asked here
                problem = states.said(got[0], got[2], got[3], got[4])
    except runs.ERRORS as error:
        runs.log(f"{card} status state: {error}")
    key, text, _ = progress.state(card, now, waits.get(card, []), conversation.load(card), False, got=got)
    updated = int(max(max(times.values(), default=file.stat().st_mtime), moved_at(rec)))
    # Only a sandboxed run that waits on muster, and not one that moved since the last flush.
    if (rec.get("pipeline") and key.split(":", 1)[0] in ("unread", "launching", "merging", "releasing", "working", "revising")
            and now - updated >= 300 and (minutes := unchecked(now))):
        text += f" · nothing has run `muster flush` for {minutes} min, so muster is not checking this run"
    if step in pipeline.PLAN_STEPS and (n := state.get("plan_rounds", 0)):  # 0: the first plan, no fix round yet
        allowed = state.get("plan_rounds_allowed", pipeline.MAX_ROUNDS)  # a Retry at the limit allows one more
        text += f" · plan fix round {min(n, allowed)} of {allowed}"  # min: an older muster counted a round that never ran
    if problem:
        text += f" · {problem}"
    return {"card": card, "repo": rec["repo"], "clone": launch.get("clone"), "branch": launch.get("branch"),
            "base": launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"),
            "multiplexer": launch.get("multiplexer") or "herdr", "agent": core.kind_of(launch),
            "locked_in": bool(rec.get("pipeline") or rec.get("role")),  # false only for the old builder
            "role": None if rec.get("pipeline") else rec.get("role"), "state": key.split(":", 1)[0], "text": text,
            "step": step, "tasks": tasks, "pr": pr, "title": rec.get("title") or "",
            "updated_at": updated, "release": release.public(card), "run_state": run_state, "problem": problem, "actor": actor, "why": why,
            "kind": "sandboxed", "reply": False}


def fill_checks(now):
    """Read from GitHub the checks of each reviewed pull request that has no reading or an old one (the sweep reads
    them each minute, so with the sweep running this asks nothing). At most CHECKS_MOST reads, CHECKS_WAIT s each."""
    asked = 0
    for req in decisions.open_requests():
        if asked >= decisions.CHECKS_MOST:
            break
        if req.get("kind") == "build" and req.get("status") in ("open", "answered"):
            try:
                asked += decisions.read_checks(req, now)[1]
            except runs.ERRORS as error:
                runs.log(f"{req.get('id')} status checks: {error}")
    return asked


def worktree_own(card, path):
    """True when the run's recorded worktree exists and its git dir's card mark names this card: the launch's owner
    mark (launcher.OWNER_FILE, the check launcher.take_worktree makes) or a Full access run's link (core.CARD_FILE,
    the check track.make makes). `git worktree remove` deletes the git dir, so a new worktree on a reused branch name,
    even at the same path, has neither mark for the old card (#504). Its one git call takes at most OWN_WAIT s."""
    from . import launcher  # lazy: launcher imports states, and states imports status

    if not path or not Path(path).is_dir():
        return False
    try:
        with core.limited(OWN_WAIT):
            git_dir, owner = launcher.owner_of(path)
    except (core.CommandError, OSError, ValueError):
        return False
    if isinstance(owner, dict) and owner.get("owner") == card:
        return True
    try:
        link = json.loads((git_dir / core.CARD_FILE).read_text())
    except (OSError, ValueError):
        return False
    return isinstance(link, dict) and link.get("card") == card


def sandboxed(rec):
    return bool(rec.get("role") or rec.get("pipeline")) and not track.is_ours(rec)


def run_problems(known):
    """Every run problem a person should see, as {card, kind, text, at}. known: the ids of the cards on the board.
    A Sandboxed run that is gone, and any other run whose card is off the board, gives only the kinds that may still
    be going on (LASTING)."""
    from . import states  # lazy: states imports status

    def row(card, p):
        return {"card": card, **{k: p.get(k) for k in ("kind", "text", "at")}}

    problems = []
    for card, rec, _ in records():
        gone = states.standing(card) == "gone" if sandboxed(rec) else card not in known
        problems += [row(card, p) for p in rec.get("problems") or [] if not gone or p.get("kind") in LASTING]
    for file in sorted(runs.runs_dir().glob("*/problems.json")):  # a card with no run.json (its folder with one is read above)
        try:
            got = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(got, dict) and not (file.parent / "run.json").is_file():
            problems += [row(file.parent.name, p) for p in got.get("problems") or []]
    return problems


def snapshot(now=None):
    from . import states  # lazy: states imports status

    now = time.time() if now is None else now
    track.fill(now, decisions.CHECKS_MOST - fill_checks(now))
    live = cards(comments=False)
    known, waits, found = {c["id"] for c in live}, progress.needs(decisions.open_requests()), []
    requests = states.grouped()
    for card, rec, file in records():
        if (states.standing(card) == "gone") if sandboxed(rec) else card not in known:
            continue
        try:
            found.append({**entry(card, rec, file, now, waits, requests), "problems": rec.get("problems") or []})
        except runs.ERRORS as error:
            runs.log(f"{card} status: {error}")
    if found:  # side by side: a dead mount holding many worktrees costs one OWN_WAIT in all, not one each
        with ThreadPoolExecutor(max_workers=min(len(found), OWN_WORKERS)) as pool:
            for run, own in zip(found, pool.map(lambda r: worktree_own(r["card"], r["worktree"]), found)):
                run["worktree_own"] = own  # the last key, after problems
    return {"api": core.API, "backend": "files" if config.standalone else "hermes", "runs": found,
            "requests": inbox.requests(), "reviews": inbox.reviews(), "blocked": inbox.blocked(), "problems": run_problems(known)}


def main(args):
    core.prepare_env()
    print(json.dumps(snapshot()))
    return 0
