"""A Full access run's record: one run.json of kind full-access for a linked worktree, made by `muster track`."""
import fcntl
import hashlib
import json
import re
import time
from pathlib import Path

from . import core, launcher, redact, runs

KIND = "full-access"


def is_ours(run):
    return run.get("kind") == KIND


def session_dir(card):
    return runs.run_dir(card) / "sessions"


def sessions(card):
    """Every readable session file of the card's run."""
    found = []
    for path in sorted(session_dir(card).glob("*.json")):
        try:
            found.append(json.loads(path.read_text()))
        except (OSError, ValueError):
            continue
    return found


QUIET = 900
IDLE = 86400
ROWS = (("merged", "cleanup"), ("ended", None), ("asking", "human"), ("working", "session"), ("ready", "human"),
        ("ended-session", "human"), ("idle", "nobody"), ("quiet", "nobody"), ("waiting", "human"))
ACTORS = dict(ROWS)


def pr_of(card):
    """runs/<card>/pr.json, or {"state": "none"} when it is missing or unreadable."""
    try:
        pr = json.loads((runs.run_dir(card) / "pr.json").read_text())
        return pr if isinstance(pr, dict) else {"state": "none"}
    except (OSError, ValueError):
        return {"state": "none"}


def newest(run, found):
    """The session with the greatest at; with none, one stopped session as old as run.json."""
    if found:
        return max(found, key=lambda s: s.get("at") or 0)
    try:
        at = (runs.run_dir(run["card"]) / "run.json").stat().st_mtime
    except OSError:
        at = 0
    return {"state": "stopped", "at": at, "agent": None, "ask": None, "gone": False}


def answer(run, now):
    """{state, actor, why, text} of a Full access run, worked out from its files each time it is asked."""
    from . import progress  # lazy: progress imports runs at the top of the module

    card = run["card"]
    found, pr = sessions(card), pr_of(card)
    last = newest(run, found)
    live = [s for s in found if not s.get("gone")]
    n, age = pr.get("number"), now - (last.get("at") or 0)
    tasks = f" · {pr.get('done')} of {pr['total']} tasks done" if pr.get("state") == "draft" and (pr.get("total") or 0) > 0 else ""
    asking = next((s for s in live if s.get("state") == "asking"), None)
    if pr.get("state") == "merged":
        state, why = "merged", f"merged · PR #{n}"
    elif not ((w := run.get("worktree")) and Path(w).is_dir()):
        state, why = "ended", "ended"
    elif asking:
        ask = asking.get("ask") or {}
        if ask.get("kind") == "approval":
            state, why = "asking", "the agent asks you to approve" + (f": {ask['text']}" if ask.get("text") else " a tool")
        else:
            state, why = "asking", "the agent asks you" + (f": {ask['text']}" if ask.get("text") else " a question")
    elif any(s.get("state") == "working" and now - (s.get("at") or 0) < QUIET for s in live):
        state, why = "working", (f"the agent reviews PR #{n}" if pr.get("state") == "ready" else "an agent is working") + tasks
    elif pr.get("state") == "ready":
        state = "ready"
        why = f"PR #{n} is ready: the merge is your decision" + progress.checks_tail(progress.build_request(card), now)[1]
    elif last.get("gone"):
        state, why = "ended-session", "the agent's session ended"
    elif age >= IDLE:
        days = int(age // IDLE)
        state, why = "idle", f"idle for {days} day{'' if days == 1 else 's'}" + tasks
    elif last.get("state") == "working":
        state, why = "quiet", f"quiet for {int(age // 60)} min" + tasks
    else:
        state, why = "waiting", "the agent stopped and waits for your message" + tasks
    return {"state": state, "actor": ACTORS[state], "why": why, "text": why[:1].upper() + why[1:]}


def session_name(payload):
    name = str(payload.get("session_id") or "unknown")
    return hashlib.sha256(name.encode()).hexdigest() if len(name) > 200 or re.search(r"/|\.\.", name) else name


def ask_of(payload):
    """The ask this event opens, as the session file keeps it."""
    given = payload.get("ask")
    if isinstance(given, dict):
        return {"kind": given.get("kind"), "text": redact.secrets(given.get("text"))[:300],
                "options": [redact.secrets(o) for o in given.get("options") or [] if isinstance(o, str)],
                "nowait": given.get("nowait") is True, "tool": None}
    tool, spec = payload.get("tool_name"), payload.get("tool_input")
    spec = spec if isinstance(spec, dict) else {}
    questions = spec.get("questions")
    nowait = payload.get("hook_event_name") == "PostToolUse"
    first = questions[0] if isinstance(questions, list) and questions and isinstance(questions[0], dict) else None
    if first is not None or nowait:  # a nowait ask is always a question, even with no text
        first = first or {}
        text, kind = first.get("question"), "question"
        options = [o.get("label") if isinstance(o, dict) else o for o in first.get("options") or []]
    else:
        detail = spec.get("command") or (json.dumps(spec) if spec else "")
        text, kind, options = f"{tool}: {detail}", "approval", []
    return {"kind": kind, "text": redact.secrets(text)[:300], "options": [redact.secrets(o) for o in options if isinstance(o, str)],
            "nowait": nowait, "tool": None if nowait else tool}


def hooked(link, event, payload):
    """Record one hook event of one session of the run; always 0."""
    path = session_dir(link["card"]) / f"{session_name(payload)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            saved = json.loads(path.read_text())
        except (OSError, ValueError):
            saved = {"state": "stopped", "at": 0, "agent": None, "address": None, "ask": None, "gone": False}
        at = float(payload.get("at") or time.time())
        if at < saved["at"]:
            return 0
        saved["at"] = at
        saved["agent"] = payload.get("agent") or saved["agent"]
        saved["address"] = payload.get("address") or saved["address"]
        ask = saved["ask"]
        if event == "prompt":
            if not (saved["state"] == "asking" and ask and ask.get("tool") and payload.get("hook_event_name") == "PostToolUse"
                    and payload.get("tool_name") != ask["tool"]):  # a parallel tool ended: the dialog is still open
                saved.update(state="working", ask=None, gone=False)
        elif event == "ask":
            saved.update(state="asking", ask=ask_of(payload))
        elif event == "stop":
            if not (saved["state"] == "asking" and ask and ask.get("nowait")):
                saved["state"] = "stopped"
        elif event == "session-end":
            saved.update(state="stopped", ask=None)
        core.save_json(path, saved)
    return 0


def git(cwd, *args):
    return core.run(["git", "-C", str(cwd), *args]).strip()


def make(cwd):
    """The card of the record for the linked worktree at cwd, made when there is none; None when this is no place for one."""
    from . import adhoc  # lazy: adhoc imports runs at the top of the module

    try:
        top = git(cwd, "rev-parse", "--show-toplevel")
        git_dir = Path(git(cwd, "rev-parse", "--absolute-git-dir"))
        common = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        if git_dir == common:  # the main checkout
            return None
        link = git_dir / core.CARD_FILE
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
            if (runs.run_dir(card) / "run.json").is_file():
                return card
        branch = git(cwd, "branch", "--show-current")
        clone = common.parent
        origin = git(clone, "remote", "get-url", "origin")
    except core.CommandError:
        return None
    match = adhoc.ORIGIN.search(origin)
    if not branch or not match:
        return None
    repo = match.group(1)
    base, _ = launcher.base_of(clone, None)
    runs.runs_dir().mkdir(parents=True, exist_ok=True)
    with open(runs.runs_dir() / "launch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        held = adhoc.branch_holder(repo, branch)
        if held and not is_ours(runs.load(held)):
            return None
        card = held or json.loads(core.kanban(
            "create", "--body", f"full access run {repo} {branch}\n{core.PROVENANCE}",
            "--idempotency-key", f"track:{repo}:{branch}", "--created-by", core.CREATED_BY, "--json", "--", branch))["id"]
        core.save_json(runs.run_dir(card) / "run.json", {
            "card": card, "repo": repo, "clone": str(clone), "branch": branch, "base": base, "title": branch,
            "kind": KIND, "worktree": top,
            "launch": {"clone": str(clone), "branch": branch, "base": base, "path": top}})
        session_dir(card).mkdir(parents=True, exist_ok=True)
        core.save_json(link, {"card": card, "repo": repo, "title": branch, "worktree": top, "base": base,
                              "branch": branch, "kind": KIND})
    return card


def track(args):
    """The hook's entry: print the card; never fail the agent."""
    try:
        card = make(args.cwd)
        if card:
            print(card)
    except Exception as error:  # noqa: BLE001 - a hook must exit 0 and never block the agent
        core.log("track", f"{args.cwd}: {error}")
    return 0
