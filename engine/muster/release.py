"""release: what the engine does to a repo once a pull request is ready, when the repo's own rules ask for it (design
point 11). A role judges, code acts: every function here reads a verdict a role or GitHub gave, reads the repo's rule,
and acts with the human's own gh login (decisions.human_gh_env). In a repo with no rule set nothing here calls GitHub."""

import fcntl
import hashlib
import json
import os
import time

from . import config, core, decisions, progress, runs

GREEN = ("SUCCESS", "NEUTRAL", "SKIPPED")  # a finished check that holds no merge
CLEAN = ("CLEAN", "HAS_HOOKS")  # GitHub's merge state for "nothing holds this merge". The tap also takes UNSTABLE
WAITS = ("UNKNOWN", "BLOCKED", "UNSTABLE")  # not yet: GitHub is still working it out, or a required check still runs


def inside(path, allowed):
    """True when a repo path is one of the listed files or lies under one of the listed folders ("src/")."""
    return any(path == a or (a.endswith("/") and path.startswith(a)) for a in allowed)


def changed(repo, number):
    """Every path the pull request touches, a rename's old path too. None when GitHub's list is not the whole change."""
    pages = json.loads(core.run(["gh", "api", "--paginate", "--slurp", f"repos/{repo}/pulls/{number}/files?per_page=100"]))
    files = [f for page in pages for f in page]
    if len(files) != json.loads(core.run(["gh", "api", f"repos/{repo}/pulls/{number}"]))["changed_files"]:
        return None
    return [p for f in files for p in (f["filename"], f.get("previous_filename")) if p]


def checks(pr):
    """("green", None), ("wait", why) or ("no", why) from one read of mergeStateStatus and statusCheckRollup. GitHub
    stays the authority on checks (decisions.MERGEABLE). An entry of a shape this does not know counts as failed."""
    waiting, failed = [], []
    for c in pr.get("statusCheckRollup") or []:
        name = c.get("name") or c.get("context") or "a check"
        if c.get("__typename") == "CheckRun":
            if c.get("status") != "COMPLETED":
                waiting.append(name)
            elif c.get("conclusion") not in GREEN:
                failed.append(name)
        elif c.get("state") in ("PENDING", "EXPECTED"):
            waiting.append(name)
        elif c.get("state") != "SUCCESS":
            failed.append(name)
    state = pr.get("mergeStateStatus")
    if failed:
        return "no", f"the check {failed[0]} did not pass"
    if state in CLEAN and not waiting:
        return "green", None
    if waiting or state in WAITS:
        return "wait", "its checks pass" if waiting else f"GitHub's merge state is no longer {state}"
    return "no", f"GitHub's merge state is {state}"


def reviewer_verdict(run):
    """The pipeline's saved verdict for this run's card ({"head", "clean"}), or None: not a pipeline run, or one that
    did not finish its branch review."""
    from . import pipeline  # lazy: pipeline imports adhoc, which imports decisions

    try:
        if not runs.load(run["card"]).get("pipeline"):
            return None
        return pipeline.load(run["card"]).get("verdict")
    except (OSError, ValueError, KeyError):
        return None


def merge_rule(run, pr_url, head):
    """(word, why) for a merge recommendation on `head`. (None, None): the repo asks, nothing is read. ("merge", None):
    all conditions hold now. ("wait", why): only GitHub's checks are missing. ("ask", why): the human's tap decides.
    Called when the recommendation is recorded, on every pass while it waits, and again right before the merge."""
    repo = run["repo"]
    if config.repo_value("merge_rule", repo) != "by-itself":
        return None, None
    verdict = reviewer_verdict(run)
    if verdict is None:
        return "ask", "no reviewer checked this work"
    if not verdict["clean"]:
        return "ask", "the branch review found something to fix, or part of the work was skipped"
    if verdict["head"] != head:
        return "ask", "the pull request changed after the branch review"
    files = changed(repo, decisions.pr_number(pr_url))
    if files is None:
        return "ask", "GitHub did not list every changed file"
    outside = [f for f in files if not inside(f, config.merge_paths(repo))]
    if outside:
        more = f" (and {len(outside) - 1} more)" if len(outside) > 1 else ""
        return "ask", f"{outside[0]} is outside the paths this repo lists{more}"
    word, why = checks(decisions.view(pr_url, "mergeStateStatus,statusCheckRollup", decisions.human_gh_env()))
    return {"green": ("merge", None), "wait": ("wait", why)}.get(word, ("ask", why))


WAIT_MAX = 60 * 60  # s a by-itself merge may wait for its checks before the human's tap decides


def notice(ledger, key, title, line):
    """Tell the human one thing that needs no answer: a small card, subscribed, completed with the line, as
    decisions.rereview tells them a revision arrived. The key makes a replay find the same card. Never raises.
    Unlike rereview it subscribes with the default mode (notify and wake) and expects no event: no status message
    said this, so the human is pinged and the coordinator is woken to say it in one sentence. True once the board has
    the card: a caller that must tell the human tries again on its next pass when it is False."""
    try:
        card = json.loads(core.kanban("create", "--body", f"{line}\nledger {ledger}\n{core.PROVENANCE}",
                                      "--idempotency-key", f"notice:{ledger}:{key}", "--created-by", core.CREATED_BY,
                                      "--json", "--", title))
        if card["status"] == "ready":
            core.subscribe(card["id"], ledger)
            core.kanban("complete", card["id"], "--summary", line[:200])
        return True
    except runs.ERRORS as error:
        runs.log(f"{ledger} notice {key}: {error}")
        return False


def untold():
    return config.data_dir() / "release" / "untold"


def tell(ledger, key, title, line):
    """A notice that must reach the human though nothing will ask for it again (a merge the rule made: its request is
    done). Saved to release/untold/ before it is sent and removed once the board takes it, so the retell pass sends a
    notice the board did not take; the key makes that a retry of the same card. Never raises."""
    path = untold() / f"{hashlib.sha256(f'{ledger}:{key}'.encode()).hexdigest()[:16]}.json"
    try:
        core.save_json(path, {"ledger": ledger, "key": key, "title": title, "line": line})
    except OSError as caught:
        runs.log(f"{ledger} notice {key}: not kept for a retry: {caught!r}")
    if notice(ledger, key, title, line):
        path.unlink(missing_ok=True)


def retell():
    """Send again each notice tell kept because the board did not take it."""
    for path in sorted(untold().glob("*.json")):
        try:
            entry = json.loads(path.read_text())
            if notice(entry["ledger"], entry["key"], entry["title"], entry["line"]):
                path.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError) as caught:
            runs.log(f"release retell {path.name}: {caught!r}")


def judged(req):
    """A request that waits for its checks, judged again: (request, True) once the rule answers it, else (request,
    False). When the rule no longer holds, or it still waits after WAIT_MAX, the human's tap decides: the card says so
    and `untold` marks the notice still to send. A rule that cannot be read is unknown, never yes: it waits, as checks
    do, until WAIT_MAX."""
    error = None
    try:
        word, why = merge_rule(decisions.run_of(req["ledger"]), req["pr"], req["head"])
    except (OSError, ValueError, KeyError, core.CommandError) as caught:
        word, why, error = "wait", None, caught
    if word == "merge":
        return decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge", "by": "rule"})
    if word == "wait":
        if time.time() - req.get("created_at", 0) <= WAIT_MAX:
            return req, False
        why = (f"the rule could not be checked ({decisions.redact(' '.join(str(error).split()))[:200]})" if error
               else f"its checks did not settle within {WAIT_MAX // 60} minutes")
    elif word is None:
        why = "this repo no longer merges by itself"
    rule = {"state": "ask", "why": why}
    return decisions.update(req["id"], rule=rule, questions=decisions.reruled(req, rule), untold=True), False


def merges():
    """The build requests the merge rule owns. One that waits for checks is judged again. One the rule answered is
    merged. One a dead pass left executing, or one GitHub could not be read back for (`unconfirmed`), is settled by
    reading GitHub back (decisions.recover never merges)."""
    from . import inbox  # lazy: inbox imports gateway

    for req in decisions.open_requests():
        if req["kind"] != "build" or not req.get("rule"):
            continue
        rid, ruled = req["id"], (req.get("answer") or {}).get("by") == "rule"
        try:
            if req["status"] == "open" and req["rule"]["state"] == "wait":
                req, ruled = judged(req)
            if req["status"] == "open" and req.get("untold") and notice(  # until the board takes it
                    req["ledger"], f"rule:{req['head']}", f"{decisions.short(req['run'])}: needs your tap",
                    f"⚠️ {progress.pr_name(req['pr'])} was not merged by itself: {req['rule']['why']}. It waits for "
                    "your tap."):
                decisions.update(rid, untold=False)
            if req["status"] == "answered" and ruled:
                decisions.execute(rid, f"cli:{os.getpid()}")
            elif req["status"] == "executing" and ruled and (
                    req.get("unconfirmed") or not inbox.running(req.get("executing_boot", ""))):
                req = decisions.load(rid)  # read again: a gateway scan may have settled it since the list was read
                if req["status"] == "executing":
                    decisions.recover(req)
        except Exception as caught:  # noqa: BLE001 - one request must not stop the others
            runs.log(f"release merge {rid}: {caught!r}")


PASSES = [merges, retell]  # tasks 4 to 8 add theirs


def tick():
    """One pass, from runs.flush, on both backends. Never raises. One at a time: a merge can outlast a minute."""
    try:
        folder = config.data_dir() / "release"
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "tick.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            for step in PASSES:
                try:
                    step()
                except Exception as caught:  # noqa: BLE001
                    runs.log(f"release {step.__name__}: {caught!r}")
    except OSError as caught:
        runs.log(f"release tick: {caught!r}")
