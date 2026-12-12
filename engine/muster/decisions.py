"""decisions: the persisted, transport-neutral request store behind questions, approvals and builds.

One JSON file per request in <data dir>/decisions/<id>.json (the fields are in
docs/plans/2026-10-08-actionable-decisions.md). Every status change goes through transition,
which holds a per-request flock and refuses a move from the wrong status: that refusal is the
guard against a double click or a replayed callback. `held`: a question asked by the flush (muster.pipeline),
which writes no alive heartbeat and is never staled for one. A request that reaches done, failed or
stale moves to decisions/archive/, where load and for_run_card still find it.
"""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

from . import cards, config, core, events, launcher, multiplexers, progress, sendback, states
from .sendback import DELIVERED

OPEN = ("open", "answered", "executing")
# An outcome's first line is the settled card's headline, the rest what follows (channels.shared.settled). Each claims
# only its evidence: delivered is not done, so nothing says the agent "is revising".
ANSWER_SENT = "Answer sent to the builder"  # a question the pane's hook answered (bridge.deliver)
TERMINAL = ("done", "failed", "stale")


def root():
    return config.data_dir() / "decisions"


def gateway_up():
    """A fresh, live gateway serving this home has the notify transport connected.

    A multiplexed profile has no status file of its own. Ask Hermes for its serving host;
    prefer the profile's adapter, otherwise use the host's shared transport (e.g. Slack).
    """
    if config.standalone:  # muster presents requests itself, through `muster decisions`
        return True
    try:
        from gateway import status
        from hermes_constants import get_hermes_home
    except ImportError:
        return False
    home = get_hermes_home()
    rec = status.read_runtime_status(home / "gateway_state.json")
    platforms = (rec or {}).get("platforms") or {}
    if status.get_runtime_status_running_pid(rec or {}, expected_home=home) is None:
        served = status.multiplexer_liveness_for_profile(home)
        if served is None:
            return False
        _, rec = served
        platforms = {**(rec.get("platforms") or {}), **status.profile_platforms_from_multiplexer(
            rec, status.profile_name_for_home(home) or "default")}
    platform = platforms.get(config.settings["notify_platform"]) or {}
    return (not status.runtime_status_is_stale(rec) and status.runtime_status_pid_is_live(rec)
            and platform.get("state") == "connected")


def move_rid(card, n):
    """A move's request id: 16 hex characters from the card and the move's number, the same on a replay."""
    return hashlib.sha256(f"{card}-m{n}".encode()).hexdigest()[:16]


def create(kind, run_card, rid=None, **fields):
    """Save a new request (`open` unless `status` says, e.g. a send-back already authorized on its card) and return it.
    rid: a move's id (move_rid): when that request exists, open or archived, it is returned and nothing
    is written."""
    now, status = time.time(), fields.pop("status", "open")
    rid = rid or secrets.token_hex(8)
    path = root() / f"{rid}.json"
    for found in (path, root() / "archive" / f"{rid}.json"):
        if found.is_file():
            return json.loads(found.read_text())
    req = {**fields, "id": rid, "kind": kind, "run_card": run_card, "status": status,
           "created_at": fields.get("created_at", now), "audit": [{"at": now, "step": status, "result": "created"}]}
    core.save_json(path, req)
    return req


def load(rid):
    """The request, from decisions/ or else decisions/archive/; FileNotFoundError if neither."""
    try:
        return json.loads((root() / f"{rid}.json").read_text())
    except FileNotFoundError:
        return json.loads((root() / "archive" / f"{rid}.json").read_text())


@contextlib.contextmanager
def locked(rid):
    path = root() / f"{rid}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save(req):
    """Write the request where it belongs: archive/ once its status is terminal."""
    if req["status"] in TERMINAL:
        core.save_json(root() / "archive" / f"{req['id']}.json", req)
        (root() / f"{req['id']}.json").unlink(missing_ok=True)  # the lock file stays: a waiter holds its inode
    else:
        core.save_json(root() / f"{req['id']}.json", req)


def transition(rid, from_statuses, to, **fields):
    """Move the request to `to` if its status is in from_statuses: (request, True), else (request, False)."""
    with locked(rid):
        req = load(rid)
        if req["status"] not in from_statuses:
            return req, False
        req.update(fields, status=to)
        req["audit"].append({"at": time.time(), "step": to, "result": fields.get("outcome") or ""})
        save(req)
        return req, True


def answer_part(rid, n, part, total, compose, by=None, reason=None):
    """Keep question n's answer [answer, chosen] in `partial`, durably: the first answer to a question wins. When
    all `total` are in, `answer = compose(parts)` and the request moves to answered. Returns (request, result),
    result one of "accepted", "completed", "duplicate" (n already has a part) or "closed" (not open).
    by: who answered when it was not a person (the run's orchestrator), with its reason; both go into the audit
    trail, and by into answered_by."""
    with locked(rid):
        req = load(rid)
        if req["status"] != "open":
            return req, "closed"
        partial = req.setdefault("partial", {})
        if str(n) in partial:
            return req, "duplicate"
        partial[str(n)] = list(part)
        req["audit"].append({"at": time.time(), "step": "part", "result": str(n),
                             **({"by": by, "reason": reason or ""} if by else {})})
        done = len(partial) == total
        if done:
            req.update(answer=compose([partial[str(i)] for i in range(total)]), status="answered",
                       **({"answered_by": by} if by else {}))
            req["audit"].append({"at": time.time(), "step": "answered", "result": ""})
        save(req)
        return req, "completed" if done else "accepted"


def update(rid, **fields):
    """Merge fields with no change of status (an archived request stays archived)."""
    with locked(rid):
        req = {**load(rid), **fields}
        save(req)
        return req


def note(rid, step, result):
    """Append an audit entry."""
    with locked(rid):
        req = load(rid)
        req["audit"].append({"at": time.time(), "step": step, "result": result})
        save(req)


def read_all(archive):
    """Every readable request in decisions/ (or archive/); a file that does not parse is logged and skipped."""
    out = []
    for path in sorted((root() / "archive" if archive else root()).glob("*.json")):
        try:
            out.append(json.loads(path.read_text()))
        except (OSError, ValueError) as error:
            core.log("decisions", f"{path.name}: unreadable, skipped: {error}")
    return out


def open_requests(orchestrated=False):
    """Requests still in play, oldest first. Not one the run's orchestrator holds (holder), unless orchestrated: no
    channel pushes it, no progress pass counts it, and no prompt typed in a pane ends it (bridge.settle), until muster
    hands it up. `muster decisions list` and status ask for those too (inbox.requests): the human may answer first."""
    return sorted((r for r in read_all(False) if r.get("status") in OPEN and (orchestrated or not r.get("holder"))),
                  key=lambda r: r.get("created_at", 0))


def for_run_card(run_card, kind=None):
    """Every request of a run card, archived ones too, newest first."""
    found = [r for r in read_all(False) + read_all(True)
             if r.get("run_card") == run_card and kind in (None, r.get("kind"))]
    return sorted(found, key=lambda r: r.get("created_at", 0), reverse=True)


def approval_slot(req):
    """The index of the question a question request's proposal pin binds (headed `Approval`, claude.APPROVAL), or
    None for a request that carries no proposal."""
    from . import claude

    if req.get("kind") != "question" or not req.get("proposal"):
        return None
    return next((n for n, q in enumerate(req["questions"]) if q.get("header") == claude.APPROVAL), None)


def stale_others(run_card, kinds, keep, why):
    """Stale the run card's other `open` requests of these kinds; `keep` is the one that stays."""
    for req in for_run_card(run_card):
        if req["kind"] in kinds and req["id"] != keep and req["status"] == "open":
            transition(req["id"], ("open",), "stale", outcome=why)


def skipped_pipeline(run_card):
    """What a finished pipeline's human skipped ("task 3"), else None: the run of `run_card` is not a pipeline, it has no
    state yet, or it did not finish with skipped work."""
    from . import pipeline, runs  # pipeline imports decisions

    try:
        if not runs.load(run_card).get("pipeline"):
            return None
        state = pipeline.load(run_card)
    except (OSError, ValueError, KeyError):
        return None
    return (pipeline.skipped(state) or None) if state.get("step") == "finished" else None


def skipper(run_card):
    """Who skipped the finished pipeline's work: the run's orchestrator when it chose a Skip, else the human."""
    from . import pipeline  # pipeline imports decisions

    try:
        return pipeline.load(run_card).get("skipped_by") or "the human"
    except (OSError, ValueError, KeyError):
        return "the human"


def run_of(run_card):
    """The run a run card stands for: an ad-hoc run's run.json, else its newest `muster links:` comment."""
    from . import runs  # runs imports events, which imports core

    run_dir = runs.run_dir(run_card)
    if (run_dir / "run.json").is_file():
        run = runs.load(run_card)
        if run.get("kind") == "full-access":
            return {"repo": run["repo"], "branch": run["branch"], "base": run["base"], "worktree": run["worktree"],
                    "pane": None, "title": run["title"], "evidence_dir": str(run_dir), "kind": "full-access",
                    "card": run_card, "multiplexer": None, "agent_kind": None}
        return {"repo": run["repo"], "branch": run["branch"], "base": run["base"], "worktree": run["launch"]["path"],
                "pane": run["launch"]["pane"], "title": run["title"], "evidence_dir": str(run_dir),
                "kind": "adhoc", "card": run_card, "multiplexer": run["launch"].get("multiplexer"),
                "agent_kind": core.kind_of(run["launch"])}
    comments = json.loads(core.kanban("show", run_card, "--json"))["comments"]
    for comment in reversed(comments):
        if comment["body"].startswith(core.LINKS_PREFIX):
            link = json.loads(comment["body"][len(core.LINKS_PREFIX):])
            return {"repo": link["repo"], "issue": link["issue"],
                    "branch": link.get("branch") or config.settings["branch_prefix"] + str(link["issue"]),
                    "base": link.get("base"), "worktree": link.get("worktree"), "pane": link.get("pane"),
                    "title": link.get("title"), "evidence_dir": link.get("launch_dir"),
                    "kind": "issue", "card": run_card, "multiplexer": link.get("multiplexer"),
                    "agent_kind": link.get("agent_kind") or "claude"}
    raise core.CommandError(f"no run found for card {run_card}")


def rereview(run_card, run=None, again=False):
    """(review card, None) once a verified revision follows a delivered send-back, else (None, why or None).

    The run card stays `done`. The cheap local check comes first: no delivered send-back, no git or gh call.
    The review card's idempotency key holds the head, so a repeated call, retry or replay finds it.
    again: the agent was nudged and stopped again with no new commit, so the revision ends with a review card for the
    head that was sent back (states.MOVES revising to finished).
    """
    from . import adhoc, runs  # adhoc imports events, which imports decisions

    sent = sendback.delivered(for_run_card(run_card, "feedback"))
    if not sent:  # an outside push with no send-back gets its review card from obsolete()
        return None, None
    run = run or run_of(run_card)
    if not Path(run.get("worktree") or "/nonexistent").is_dir():
        core.log("decisions", f"rereview {run_card}: worktree gone")
        return None, "worktree gone"
    pr, why = adhoc.verify(run)
    if why:
        return None, why
    head = pr["headRefOid"]
    if head == sent[0].get("head"):
        if not again:
            return None, f"no new commits since the reviewed head {head[:7]}"
        why, more = "Sent back, and its agent stopped with no new commit.", {"again": True}
    else:
        why, more = "Revised after a send-back.", {}
    try:
        if (states.stored(run_card) or {}).get("name") == "asking":
            try:  # the revision the human was asked about is there now: its question ends, and the review ends the revision
                if adhoc.wait_says(runs.run_dir(run_card), adhoc.STALLED):
                    events.moved(run_card, ("asking",), "revising", {"event": "review"}, ["close_wait"])
            except core.CommandError as caught:  # the board did not answer: a saved move is finished by the next flush
                raise core.LaunchError(f"the stalled question is not closed yet: {caught}") from caught
        return review_card(run_card, run, pr["url"], head, 1 + len(sent), why, **more), None
    except core.LaunchError as caught:  # the run's lock is busy, or its move is not finished: the next pass looks again
        core.log("decisions", f"rereview {run_card}: {caught}")
        return None, f"{BUSY_RUN}: {caught}"


def review_card(run_card, run, url, head, cycle, why, again=False):
    """The card that wakes the coordinator to review a finished run's new head; the build requests for older ones end,
    and so do the review cards of older ones. Its idempotency key holds the head, so a repeat makes nothing new. again: a
    head already reviewed, reviewed once more: the key holds the review cycle too, else the first review's card is found
    and none is made. LaunchError when the run's move was saved and not finished: the next flush finishes it."""
    review = {
        "key": f"review:{run_card}:{head}" + (f":{cycle}" if again else ""),
        "title": f"{short(run)}: {progress.pr_name(url)} revised",
        "body": f"{why} run card {run_card} | {url} | head {head} | review cycle {cycle}\n{core.PROVENANCE}",
        "text": f"🔍 {progress.pr_name(url)} updated · {who()} is re-reviewing it. Nothing to decide yet; nothing is merged or "
                f"deployed. {url}"}
    builds = [r for r in for_run_card(run_card, "build") if r["status"] == "open"]
    stale = [[r["id"], ["open"], "stale", {"outcome": f"Superseded: the pull request has new commits; {who()} reviews "
                                                      "them next."}]
             for r in builds if r.get("head") != head]  # a recommendation for this head is the current one: keep it
    name = (states.stored(run_card) or {}).get("name")
    if name == "revising" or name == "recommended" and stale and len(stale) == len(builds):
        # the old request ends first (#408): the saved move posts the card again when the board refused it
        if not states.move(run_card, "finished", {"end": stale, "review": review, "name": "review", "url": url,
                                                  "at": time.time(), "keep": head},
                           ["end_request", "post_review", "touch", "end_reviews"], TAP_WAIT):
            raise core.LaunchError("the move to finished is saved and not finished; the next flush tries it again")
        return cards.post(cards.WAKE, run_card, **review)[0]  # the key finds the card the move made
    # no saved move: the card first, for the open request is what makes the next check try again
    card, ended = cards.post(cards.WAKE, run_card, **review)
    if ended or sendback.state(progress.mtimes(run_card)) is not None:  # a replay keeps "since", but a revision due ends (#409)
        progress.touch(run_card, "review", url)
    for rid, froms, to, fields in stale:
        transition(rid, tuple(froms), to, **fields)
    superseded(run_card, head)
    return card


def superseded(run_card, head, url=None):
    """`head` is the commit under review or recommended now: the review cards of the run's other commits end. With `url`,
    only while the pull request is still at `head`: a push since has a card of its own, which must stay. Never raises:
    one the board kept ends with the run's next move that ends them."""
    from . import runs  # runs imports events, which imports decisions

    try:
        if url and view(url, "headRefOid").get("headRefOid") != head:
            return
        cards.end_reviews(run_card, head)
    except runs.ERRORS as caught:
        core.log("decisions", f"{run_card}: review cards of older commits not ended: {caught}")


# -- recommend: the coordinator's review of a finished build becomes a `build` request ------------------

LABELS = {"merge": "Merge {pr}", "send-back": "Send back…", "nothing": "Leave PR open"}  # "…": the human types it
SEND_BACK = "Send back with this feedback"  # the send-back label once the feedback is on the card
LEADS = {"merge": "{who} recommends merging it.", "send-back": "{who} recommends sending it back.",
         "nothing": "{who} recommends leaving it open for now."}
RULE_LINES = {"merge": "**By itself:** this repo's merge rule holds. It is merged without a tap.",
              "wait": "**By itself:** it merges without a tap once {why}. Your tap works too.",
              "ask": "**Needs your tap:** it does not merge by itself, because {why}."}
SUMMARY_MAX = 900  # characters: the card shows this summary whole; the full review is attached as a Markdown file
PR_FIELDS = "url,state,headRefOid,headRefName,baseRefName,isDraft,isCrossRepository"  # what refusal checks
CHECK_FIELDS = "mergeStateStatus,statusCheckRollup"  # what release.checks reads
CHECKS_OLD = 180  # s: a reading (or a failed try) older than this is read again when status is asked
CHECKS_WAIT = 8  # s one read of GitHub may take when status is asked: Home gives muster status 20 s in all
CHECKS_MOST = 1  # reads of GitHub that one muster status may make: CHECKS_WAIT s each, under Home's 20 s
ASK_GITHUB = True  # False in tests (tests/conftest.py): read_checks then answers from the saved reading only
MERGEABLE = ("CLEAN", "HAS_HOOKS", "UNSTABLE")  # GitHub's mergeStateStatus; it stays the authority on checks
# who answers a build request with no tap: the repo's merge rule, a yolo run's orchestrator
BY_ITSELF = ("rule", "orchestrator")


def view(url, fields, env=None, timeout=None):
    kw = {} if timeout is None else {"timeout": timeout}
    return json.loads(core.run(["gh", "pr", "view", url, "--json", fields], env=env, **kw))


def refusal(run, url, pr, head, draft_ok=False):
    """Why `pr` (read from GitHub) is not the run's own open pull request at `head`, else None."""
    match = events.PR_URL.fullmatch(url or "")
    if not match or match.group(1).lower() != run["repo"].lower():
        return f"{url} is not a pull request of {run['repo']}"
    if pr.get("headRefName") != run["branch"]:
        return f"{url} is from branch {pr.get('headRefName')}, not {run['branch']}"
    if pr.get("baseRefName") != run["base"]:
        return f"{url} targets {pr.get('baseRefName')}, not {run['base']}"
    if pr.get("isCrossRepository"):
        return f"{url} is from a fork"
    if pr.get("isDraft") and not draft_ok:
        return f"{url} is still a draft"
    if pr.get("state") != "OPEN":
        return f"{url} is {pr.get('state')}, not OPEN"
    if pr.get("headRefOid") != head:
        return f"stale: PR moved to {str(pr.get('headRefOid'))[:7]}"
    return None


def obsolete(req):
    """Why an open build or feedback request no longer stands, else None: a build is bound to its pull request open at
    the reviewed head, a feedback to its pull request still open. An unreadable pull request is no proof either way:
    None, and a merge reads it again before acting."""
    checked = True
    try:
        pr = view(req["pr"], f"{PR_FIELDS},{CHECK_FIELDS}")
    except (OSError, ValueError, core.CommandError):  # a token that reads the pull request but not its checks
        checked = False
        try:
            pr = view(req["pr"], PR_FIELDS)
        except (OSError, ValueError, core.CommandError) as caught:
            core.log("decisions", f"{req['id']}: pull request unreadable, shown anyway: {caught}")
            return None
    if req["kind"] == "build":
        draft_ok = bool(skipped_pipeline(req["run_card"]))
        why = refusal(req["run"], req["pr"], pr, req["head"], draft_ok=draft_ok)
        if (why and req["run"].get("kind") != "full-access"
                and not refusal(req["run"], req["pr"], pr, pr.get("headRefOid"), draft_ok=draft_ok)):
            try:  # the run's own pull request at a head pushed from outside: the coordinator reviews that head
                sent = sendback.delivered(for_run_card(req["run_card"], "feedback"))
                review_card(req["run_card"], req["run"], req["pr"], pr["headRefOid"], 1 + len(sent),
                            "The pull request moved: a commit was pushed with no send-back.")
            except (OSError, ValueError, core.CommandError, core.LaunchError) as caught:  # kept open: the next check
                core.log("decisions", f"{req['id']}: no review card for the moved head yet: {caught}")
                if load(req["id"])["status"] == "open":  # else the saved move ended it, and posts the card at the next flush
                    return None
        if why and req["run"].get("kind") == "full-access":
            from . import track  # lazy: track imports this module

            track.reread(req["run_card"])
        if not why and checked:
            try:
                reading(req, pr)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as caught:  # an unsaved reading must not end the request
                core.log("decisions", f"{req['id']}: checks not saved: {caught}")

        if why and closed(req, why):
            # the human's decision (2026-12-10, closed: A): states.outside tells the human; a reopened pull request makes
            # the card work again, and a tap meanwhile is refused with a fresh card (merging > recommended)
            core.log("decisions", f"{req['id']}: pull request closed, build card kept open")
            return None
        return why
    return None if pr.get("state") == "OPEN" else f"{req['pr']} is {pr.get('state')}, not OPEN"


def checks_path(req):
    from . import runs  # lazy: runs imports this module's neighbours

    return runs.run_dir(req["run_card"]) / "checks.json"


def checks_file(req):
    """What checks.json holds for this request's run, or {}. Kept beside the run and not on the request: states.read
    takes the request file's time as the run's last change, and a reading saved each minute would hide a stuck run."""
    try:
        got = json.loads(checks_path(req).read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return got if isinstance(got, dict) else {}


def checks_of(req):
    """{head, result, at} for the request's own head, or None: what status prints and the words read."""
    got = checks_file(req)
    if not req.get("head") or got.get("head") != req.get("head") or not got.get("result"):
        return None
    return {"head": got["head"], "result": got["result"], "at": got.get("at", 0)}


NOT_YET = "don't merge yet"  # the advice shown for a saved merge whose checks did not pass


def held_off(req):
    """The failed check that speaks against the request's saved advice to merge ("the check ci did not pass"), else None:
    other advice, no reading, checks that passed or still run, or only a merge state (release.failed_check)."""
    from . import release  # lazy: release imports decisions

    if req.get("kind") != "build" or req.get("recommended") != "merge":
        return None
    result = (checks_of(req) or {}).get("result")
    return result if release.failed_check(result) else None


def advised(req):
    """The request as a person is shown it: while a check of it failed, it recommends no button and its text
    says not to merge yet (#437). A copy: the saved `recommended` and text stay, for withdrawable and for the day the
    checks pass. Every surface reads it: inbox.requests (both Homes) and the channels."""
    why = held_off(req)
    if why is None:
        return req
    lead = re.compile(re.escape(f"**{LEADS['merge']}**").replace(re.escape("{who}"), "(.+?)"), re.MULTILINE)
    return {**req, "recommended": None, "questions": [
        {**q, "text": lead.sub(lambda m: f"**Don't merge it yet:** {why}. {m[1]} recommended merging it before that.",
                               q["text"], count=1)} for q in req.get("questions") or []]}


def reading(req, pr, now=None):
    """Save what GitHub says of the request's head's checks now. pr is one read of the pull request with headRefOid
    and CHECK_FIELDS in it. The saved reading, or None when the pull request is at another head (nothing saved)."""
    from . import release  # lazy: release imports decisions

    if req.get("kind") != "build" or not req.get("head") or pr.get("headRefOid") != req.get("head"):
        return None
    now = int(time.time() if now is None else now)
    verdict, why = release.checks(pr)
    got = {"head": req["head"], "result": {"green": "passed", "wait": "running"}.get(verdict, why), "at": now, "tried": now}
    core.save_json(checks_path(req), got)
    return checks_of(req)


def read_checks(req, now=None):
    """(reading, asked). The reading of a build request's checks, read from GitHub first when there is none for its
    head or it is older than CHECKS_OLD, so the engine can always answer. A read that failed is not tried again for
    CHECKS_OLD. reading: the new one, the old one when GitHub cannot be read, or None. asked: GitHub was asked."""
    now = time.time() if now is None else now
    have, saved = checks_of(req), checks_file(req)
    fresh = saved.get("head") == req.get("head") and now - max(saved.get("at", 0), saved.get("tried", 0)) < CHECKS_OLD
    if not ASK_GITHUB or fresh or req.get("kind") != "build" or not req.get("head") or not req.get("pr"):
        return have, False
    try:
        got = reading(req, view(req["pr"], f"headRefOid,{CHECK_FIELDS}", None, CHECKS_WAIT), now)
        if got:
            return got, True
    except (OSError, ValueError, KeyError, TypeError, AttributeError, core.CommandError) as caught:
        core.log("decisions", f"{req.get('id')}: checks unreadable: {caught}")
    try:  # no reading came: keep the old result and note the try, so the next status does not ask again at once
        keep = saved if saved.get("head") == req.get("head") else {"head": req.get("head")}
        core.save_json(checks_path(req), {**keep, "tried": int(now)})
    except OSError as caught:
        core.log("decisions", f"{req.get('id')}: checks try not saved: {caught}")
    return have, True


def read_text(path, what):
    raw = Path(path).read_bytes()
    if len(raw) > events.PROPOSAL_MAX:
        raise ValueError(f"{path} ({what}) is {len(raw)} bytes, over {events.PROPOSAL_MAX}: shorten it")
    text = core.SECRET.sub("[redacted]", raw.decode()).strip()
    if not text:
        raise ValueError(f"{path} ({what}) is empty")
    return text


def who():
    return config.settings.get("coordinator_name") or "Coordinator"


def short(run):
    from . import conversation

    return conversation.short(run.get("title") or "", run.get("repo") or "") or run.get("branch") or run.get("card")


def summary_of(args, kind, review):
    """The coordinator's card summary (`--summary`), or None: the card then shows the whole review, so a review longer
    than a summary needs one. Refused, never cut, when it is too long. A build card, summary or review, must say what a
    merge triggers and what is left after it, which no card may hide."""
    text = read_text(args.summary, "summary") if getattr(args, "summary", None) else None
    if text is None and len(review) > SUMMARY_MAX:
        raise ValueError(f"the review is {len(review)} characters, over {SUMMARY_MAX}: give the card a --summary "
                         f"(the full review is attached as a file)")
    if text is not None and len(text) > SUMMARY_MAX:
        raise ValueError(f"the summary is {len(text)} characters, over {SUMMARY_MAX}: the card shows it whole, so "
                         f"shorten it (the full review is attached as a file)")
    shown = (text or review).lower()
    if kind == "build" and not ("merge triggers" in shown and "after merge" in shown):
        raise ValueError(f"the {'summary' if text is not None else 'review (the card shows it whole)'} must say what a "
                         f"merge triggers and what is left after it (\"Merge triggers: …\" and \"After merge: …\")")
    return text


def quote(text):
    return "\n".join(f"> {line}" if line.strip() else ">" for line in text.splitlines())


def card(head, lead, feedback, reason, sending, what="feedback"):
    """A decision card's text: the subject, the recommendation, what a send-back sends (quoted, whole), the reason.
    What each button does is the request's `hints`, shown by the channel unless `button_hints` is off."""
    if not feedback:
        return f"**{head}**\n**{lead}**\n\n{reason}"
    if sending:  # "Ella recommends sending it back with this feedback:"
        said = f"**{lead[:-1]} with {'this' if what == 'feedback' else 'these'} {what}:**"
    else:
        said = f"**{lead}**\n\n**The {what} a send-back would send:**"
    return f"**{head}**\n{said}\n{quote(feedback)}\n\n**Why**\n{reason}"


def recommend(args):
    """`hermes muster recommend`: print the id of the open `build` request, or the refusal on stderr and 1."""
    core.prepare_env()
    config.require()
    try:
        if args.choice == "send-back" and not args.feedback:
            raise ValueError("--choice send-back needs --feedback FILE")
        review = read_text(args.review, "review")
        feedback = read_text(args.feedback, "feedback") if args.feedback else None
        if feedback and len(feedback) > FEEDBACK_MAX:
            raise ValueError(f"the feedback is {len(feedback)} characters, over {FEEDBACK_MAX}: the human must see "
                             f"all of it on the message, so shorten it")
        summary = summary_of(args, "build", review)
        activation = read_text(args.activation, "activation")
        if len(activation) > FEEDBACK_MAX:
            raise ValueError(f"the activation is {len(activation)} characters, over {FEEDBACK_MAX}: shorten it; the "
                             f"pull request's own Activation section can hold the rest")
        if NONE.match(activation) and not none_reason(activation):
            raise ValueError("the activation says 'none:' with no reason: say why there is nothing to activate")
        withdrawn = []
        for req in for_run_card(args.run_card, "build"):
            live = OPEN if req.get("rule") else ("open",)  # a request with no rule matches as it always did
            if req["status"] in live and req.get("head") == args.head and withdrawable(req, args.choice):
                withdrawn.append(req)
            elif req["status"] in live and req.get("head") == args.head:
                print("an open build request already exists for this head; the new text was ignored", file=sys.stderr)
                print(req["id"])
                return 0
        run = run_of(args.run_card)
        skipped = skipped_pipeline(args.run_card)
        if skipped and args.choice == "send-back":
            raise ValueError("no agent is left to send it back to: the pipeline finished with skipped work")
        if sendback.state(progress.mtimes(args.run_card)) is not None:  # states.py: revising, or asking during it
            raise ValueError("a revision is due: the work was sent back and no new head has been reviewed since; "
                             "recommend on the review card for the agent's new head")
        why = refusal(run, args.pr, view(args.pr, PR_FIELDS), args.head, draft_ok=bool(skipped))
        if why:
            raise ValueError(why)
    except (ValueError, OSError, core.CommandError) as caught:
        print(f"recommend: {caught}", file=sys.stderr)
        return 1
    from . import release  # lazy: release imports decisions

    word = why = None
    if args.choice == "merge":  # the coordinator's recommendation is one of the rule's conditions (release.merge_rule)
        try:
            word, why = release.merge_rule(run, args.pr, args.head)
        except (OSError, ValueError, KeyError, core.CommandError) as caught:  # unknown is never yes
            word, why = "ask", f"the rule could not be checked ({redact(' '.join(str(caught).split()))[:200]})"
        if word and held_back(args.run_card, args.head):
            word, why = "ask", "you already left it open or sent it back at this commit"
    order = [args.choice] + [a for a in LABELS if a != args.choice and not (skipped and a == "send-back")]
    sent = len(sendback.delivered(for_run_card(args.run_card, "feedback")))
    pr = progress.pr_name(args.pr)
    labels = {**LABELS, "merge": LABELS["merge"].format(pr=pr), **({"send-back": SEND_BACK} if feedback else {})}
    after, branch = release.after_merge(run), config.repo_value("deploy_branch", run["repo"])
    starts = {None: "Muster does not deploy.", "deploy": f"{run['base']} deploys: the deploy starts and is followed.",
              "release": f"It is then released to {branch} by itself.",
              "ask": f"You are then asked whether to release it to {branch}."}[after]
    hints = {"merge": f"puts it into {run['base']} now, as it stands. {starts}",
             "send-back": f"sends the text above to the agent, asking it to revise {pr}. Nothing is merged."
             if feedback else "type what to change below; your words go to the agent. Nothing is merged.",
             "nothing": "nothing changes."}
    # the feedback a tap sends comes first, whole (FEEDBACK_MAX); then the reason, the one part a long card may cut
    shown = summary or review
    if skipped:
        shown = (f"Skipped by {skipper(args.run_card)}: {skipped}. The pull request is a draft, and its plan file is still on the "
                 f"branch.\n\n{shown}")
    text = card(f"🟡 {pr} · {short(run)}", LEADS[args.choice].format(who=who()), feedback, shown,
                sending=args.choice == "send-back")
    if word:
        text += rule_line({"state": word, "why": why})
    for old in withdrawn:  # from the status seen: one the pass took meanwhile, or the human tapped, is not withdrawn
        if not transition(old["id"], (old["status"],), "stale", outcome="superseded by a newer recommendation")[1]:
            print("this head's merge was already answered; the new text was ignored", file=sys.stderr)
            print(old["id"])
            return 0
    fields = dict(run=run, head=args.head, base=run["base"], pr=args.pr, review=review,
                 summary=summary, feedback=feedback,
                 activation=activation, cycle=1 + sent, proposal=None, wait=None, actions=order,
                 choices=[[labels[a] for a in order]], recommended=args.choice,
                 hints=[f"• {labels[a]}: {hints[a]}" for a in order],
                 questions=[{"text": text, "header": "Build", "multi": False,
                             "options": [{"label": labels[a], "description": ""} for a in order]}],
                 **({"rule": {"state": word, "why": why}} if word else {}),
                 **({"release": {"ask": "merge", "repo": run["repo"], "branch": branch, "sha": None, "changes": []}}
                    if after else {}),
                 **({"status": "answered", "answer": {"action": "merge", "by": "rule"}} if word == "merge" else {}))
    if withdrawn or (states.stored(args.run_card) or {}).get("name") not in (None, "finished", "finished-skipped"):
        req = create("build", args.run_card, **fields)  # recommended already: the new card replaces the old, no move
        progress.touch(args.run_card, "recommended")
    else:
        try:
            done = states.move(args.run_card, "recommended", {"request": {"kind": "build", **fields},
                                                              "name": "recommended", "at": time.time()},
                               ["make_request", "touch"], TAP_WAIT)
        except launcher.LaunchFailure:
            done = False
        if done is False:
            print(f"recommend: the run is busy, or its move to recommended was refused (stored state "
                  f"{(states.stored(args.run_card) or {}).get('name')}); try again in a minute", file=sys.stderr)
            return 1
        req = for_run_card(args.run_card, "build")[0]
    stale_others(args.run_card, ("build",), req["id"], "superseded by a newer recommendation")
    superseded(args.run_card, args.head, args.pr)
    print(req["id"])
    return 0


def withdrawable(req, choice):
    """Whether a new recommendation of `choice` replaces this request for the same head: one the merge rule owns, which
    nothing has acted on yet (open, or answered by the rule and not yet merging), and the coordinator changed its mind.
    In a repo with no rule a later recommendation for the same head is ignored, as before."""
    by_rule = (req.get("answer") or {}).get("by") == "rule"
    return bool(req.get("rule")) and choice != req.get("recommended") and (
        req["status"] == "open" or (req["status"] == "answered" and by_rule))


def held_back(run_card, head):
    """True when the human answered a build request for this head with anything but a merge (Leave PR open, a send-back,
    typed words): no later recommendation lets the rule override that."""
    answers = (r.get("answer") or {} for r in for_run_card(run_card, "build") if r.get("head") == head)
    return any(a.get("by") != "rule" and ("text" in a or a.get("action") in ("nothing", "send-back")) for a in answers)


def rule_line(rule):
    """The paragraph a rule-owned card's text ends with, for its rule {"state", "why"}."""
    return "\n\n" + RULE_LINES[rule["state"]].format(why=rule["why"])


def reruled(req, rule):
    """The request's questions with the card's rule paragraph replaced by `rule`'s, or removed when `rule` is None, so
    the card never promises what the request will not do."""
    old = rule_line(req["rule"]) if req.get("rule") else ""
    first, *rest = req["questions"]
    text = first["text"].removesuffix(old) if old else first["text"]
    return [{**first, "text": text + (rule_line(rule) if rule else "")}, *rest]


# -- recommend-design: the coordinator's review of one proposal version becomes a `design` request ----------

DESIGN_LABELS = {"approve": "Approve design v{n}", "send-back": "Send back with revisions…", "nothing": "Leave pending"}
DESIGN_SEND_BACK = "Send back with these revisions"  # once the revisions are on the card
DESIGN_LEADS = {"approve": "{who} recommends approving it.", "revise": "{who} recommends sending it back.",
                "judgment": "{who}: this one is your call."}
DESIGN_CHOICE = {"approve": "approve", "revise": "send-back", "judgment": None}
PIN = re.compile(r"v(\d+):([0-9a-f]{12})")
FEEDBACK_MAX = 1500  # characters: Send back's text leads the message, so the human sees all of it before a tap


def design_card(run, n, choice, feedback, reason):
    """The card fields of a design request (actions, choices, recommended, hints, questions) for the coordinator's
    choice (approve | revise | judgment) and the revisions its send-back sends."""
    chosen = DESIGN_CHOICE[choice]
    order = [chosen] + [a for a in DESIGN_LABELS if a != chosen] if chosen else list(DESIGN_LABELS)
    labels = {**{a: label.format(n=n) for a, label in DESIGN_LABELS.items()},
              **({"send-back": DESIGN_SEND_BACK} if feedback else {})}
    hints = {"approve": "sends your approval to the builder, which then implements it. You review the pull request "
                        "before anything merges.",
             "send-back": "sends the revisions above to the builder." if feedback
             else "type them below; they go to the builder.",
             "nothing": "the builder keeps waiting."}
    # the revisions a tap sends come first, whole (FEEDBACK_MAX); a long card cuts only the reason, whole above it
    text = card(f"🟡 Design v{n} · {short(run)}", DESIGN_LEADS[choice].format(who=who()), feedback, reason,
                sending=choice == "revise", what="revisions")
    return {"actions": order, "choices": [[labels[a] for a in order]], "recommended": chosen,
            "hints": [f"• {labels[a]}: {hints[a]}" for a in order],
            "questions": [{"text": text, "header": "Design", "multi": False,
                           "options": [{"label": labels[a], "description": ""} for a in order]}]}


def recommend_design(args):
    """`hermes muster recommend-design`: print the id of the open `design` request, or the refusal on stderr and 1.

    Bound to the reviewed version: refused unless it is the run card's newest and its saved text has that hash."""
    core.prepare_env()
    config.require()
    try:
        match = PIN.fullmatch(args.proposal or "")
        if not match:
            raise ValueError("--proposal must be v<n>:<sha> from the card's heading")
        if args.choice == "revise" and not args.feedback:
            raise ValueError("--choice revise needs --feedback FILE")
        pin = {"version": int(match[1]), "sha": match[2]}
        saved = events.versions(args.run_card)
        if pin["version"] not in saved:
            raise ValueError(f"run card {args.run_card} has no Proposal v{pin['version']}")
        if saved[-1] != pin["version"]:
            raise ValueError(f"Proposal v{saved[-1]} is newer: review that one")
        text = (events.proposals(args.run_card) / f"v{pin['version']}.md").read_text()
        if hashlib.sha256(text.encode()).hexdigest()[:12] != pin["sha"]:
            raise ValueError(f"Proposal v{pin['version']} does not have hash {pin['sha']}")
        review = read_text(args.review, "review")
        feedback = read_text(args.feedback, "feedback") if args.feedback else None
        summary = summary_of(args, "design", review)
        if feedback and len(feedback) > FEEDBACK_MAX:
            raise ValueError(f"the revisions are {len(feedback)} characters, over {FEEDBACK_MAX}: the human must "
                             f"see all of them on the message, so shorten them")
        for req in for_run_card(args.run_card, "design"):
            if req["status"] == "open" and req.get("proposal") == pin:
                print("an open design request already exists for this version; the new text was ignored",
                      file=sys.stderr)
                print(req["id"])
                return 0
        given = next((approval_part(r) or r.get("outcome") or "answered" for r in for_run_card(args.run_card, "question")
                      if r.get("proposal") == pin and (answered(r) or (r["status"] == "open" and approval_part(r)))),
                     None)
        if given:  # the human answered first: their answer stands, and nothing asks them again
            progress.touch(args.run_card, "recommended")
            raise ValueError(f"the builder's approval question for Proposal v{pin['version']} was already answered "
                             f"({given}): nothing is left to decide. Post your review as a short note, no buttons")
        run = run_of(args.run_card)
    except (ValueError, OSError, core.CommandError) as caught:
        print(f"recommend-design: {caught}", file=sys.stderr)
        return 1
    req = create("design", args.run_card, run=run, proposal=pin, review=review, summary=summary, feedback=feedback,
                 wait=None, **design_card(run, pin["version"], args.choice, feedback, summary or review))
    stale_others(args.run_card, ("design",), req["id"], "superseded by a newer design review")
    progress.touch(args.run_card, "recommended")
    print(req["id"])
    return 0


# -- execute: the human's tap on a build or feedback request becomes an effect --------------------------

READBACK_WAIT = 2  # s between the read-backs after a merge call
READBACK_TRIES = 3
SEEN_WAIT = 10  # s to wait for the UserPromptSubmit hook to report a sent prompt
SEEN_POLL = 0.5
HUMAN_GH_DROP = ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR")
EXTRA = "Additional instructions from the human:"
SEND, DONT = "Send feedback to builder", "Don't send"


def human_gh_env():
    """The environment for a merge: the bot's gh credentials removed, so the human's own gh login acts."""
    return {k: v for k, v in os.environ.items() if k not in HUMAN_GH_DROP}


def redact(text):
    return core.SECRET.sub("[redacted]", str(text))


def fail(rid, why, to="failed"):
    """(request, True) when this call moved it, as transition answers: a second mover gets False."""
    return transition(rid, ("answered", "executing"), to, outcome=redact(" ".join(str(why).split()))[:500])


TAP_WAIT = 10  # s a tap waits for its run's launch lock before it is refused busy
SETTLE_WAIT = 60  # s a move after GitHub merged waits: the request stays executing when it cannot move
BUSY_TAP = "busy: another step of this run is running; tap again in a minute"
BUSY_RUN = "busy: the run's lock is held"  # rereview's why: no answer yet, the next pass looks again


def run_lock(card, wait=0):
    """The run's launch lock, or nothing for a run with no run.json (an issue run: launch_lock would make its folder)."""
    from . import runs  # runs imports events, which imports decisions

    if not (runs.run_dir(card) / "run.json").is_file():
        return contextlib.nullcontext()
    return states.lock(card, wait)


def moved(req, froms, to, end, fields, args=None, names=(), wait=0, ends=()):
    """End the request (from one of froms to `end`, with fields) and the requests of ends ([rid, froms, to, fields]) as
    the first effect of its run's move to `to`, then names' effects: True when this call moved it. Under the run's lock
    a cut-off move is finished and the request read again first, so a second mover from an older read makes neither the
    move nor its effects (#410). A run with no stored state runs the effects with no move (states.move's None). Raises
    launcher.LaunchFailure when the lock stays busy for wait seconds."""
    card = req["run_card"]
    with run_lock(card, wait):
        if (states.stored(card) or {}).get("next"):
            states.finish(card)
        if load(req["id"])["status"] not in froms:
            return False
        done = states.move(card, to, {**(args or {}), "end": [[req["id"], list(froms), end, fields], *ends]},
                           ["end_request", *names], wait)
        return done is not False and load(req["id"])["status"] == end


def settled(req, froms, end, fields, to, when, args=None, names=(), wait=SETTLE_WAIT, ends=()):
    """moved() when the run's stored state is one of `when` (or it has none); else the requests end and names' effects
    run with no move, as before stored states: a run another step owns (piped), or one whose stored state the records
    left behind, which the comparison of stored and read states tells. True when this call ended the request."""
    card = req["run_card"]
    if (states.stored(card) or {}).get("name") in when:  # none: no lock to serialize movers, transition's own guard does
        return moved(req, froms, to, end, fields, args, names, wait, ends)
    unrecorded = states.stored(card) is None
    if unrecorded:  # a crash between the two must leave the new card, not nothing: its request is found executing again
        if load(req["id"])["status"] not in froms:
            return False
        args = {**(args or {}), "rid": move_rid(card, f"r{req['id']}")}  # a second mover makes the same card (#490)
        for name in names:
            states.EFFECTS[name][1](card, args or {}, 0)
    if not transition(req["id"], froms, end, **fields)[1]:
        return False
    for rid, old, new, more in ends:
        transition(rid, tuple(old), new, **more)
    for name in names if not unrecorded else ():
        states.EFFECTS[name][1](card, args or {}, 0)
    return True


def piped(card):
    """True while the run's pipeline is at its build step: pipeline.build_finish makes the run's move out of merging, so a
    merge's request ends with no move of its own."""
    from . import pipeline  # pipeline imports decisions

    try:
        return pipeline.exists(card) and pipeline.load(card).get("step") == "build"
    except (OSError, ValueError, KeyError):
        return False


def tapped(req, end, fields, to, when):
    """A tap's first move, settled() from answered: True when made. Busy past TAP_WAIT, or refused by the run's stored
    state, the tap fails with why and the same card follows open, so the human taps again. False then, and when another
    mover took the request."""
    try:
        if settled(req, ("answered",), end, fields, to, when, wait=TAP_WAIT):
            return True
        if load(req["id"])["status"] != "answered":
            return False
        why = (f"refused: this run cannot move to {to} now (stored state "
               f"{(states.stored(req['run_card']) or {}).get('name')}); see its problems in muster status")
    except launcher.LaunchFailure:
        why = BUSY_TAP
    if fail(req["id"], why)[1]:
        fresh(req)
    return False


def execute(rid, boot=""):
    """Carry out an `answered` build or feedback request. Never raises: anything that goes wrong is `failed`, except a
    run's lock that stayed busy after the act (launcher.LaunchFailure): the request stays as it is, for recover."""
    try:
        _execute(rid, boot)
    except launcher.LaunchFailure as caught:
        core.log("decisions", f"execute {rid}: {caught}")
        req = load(rid)
        if req["status"] == "executing" and (req.get("intent") or {}).get("action") == "merge":
            unconfirmed(req)  # it may have merged: release.merges reads it back on its next pass, this boot alive or not
    except Exception as caught:  # noqa: BLE001 - a worker error must end the request, not vanish
        core.log("decisions", f"execute {rid}: {caught!r}")
        req = load(rid)
        if req["status"] == "executing" and handing(req):
            back(req, f"Not merged: {caught}. A fresh card follows for your tap", fresh_request(req))
        else:
            fail(rid, caught)


def recover(req):
    """Settle a request left `executing` by an earlier boot by reading the world back; never repeats an effect."""
    try:
        _recover(req)
    except launcher.LaunchFailure as caught:  # the run's lock stayed busy: the next pass recovers it
        core.log("decisions", f"recover {req['id']}: {caught}")
    except Exception as caught:  # noqa: BLE001
        core.log("decisions", f"recover {req['id']}: {caught!r}")
        fail(req["id"], f"interrupted; {caught}")


def amend(base, text):
    """The feedback after the human's typed words: appended, or replacing it all after `replace:`."""
    text = redact(text.strip())
    if text.lower().startswith("replace:"):
        if not text[8:].strip():
            raise ValueError("replace: needs the new feedback after it")
        return text[8:].strip()
    return f"{base}\n\n{EXTRA}\n{text}" if base else text


def make_feedback(req, text, failed=None, **extra):
    """The confirmation of a send-back: the whole text it authorizes, shown once, word for word."""
    shown = (f"**Send this to the agent? · {progress.pr_name(req['pr'])} · {short(req['run'])}**\n\n{text}\n\n"
             "Typed words are added to it; start with replace: to send only yours.")
    if failed:
        shown = f"**{failed}.** " + ("Tapping Send again fails the same way. Start the agent again in its worktree and send it there, "
                                     "or tap Don't send.\n\n" if "session is gone" in failed else "") + shown
    return create("feedback", req["run_card"], run=req["run"], head=req["head"], base=req["base"], pr=req["pr"],
                  review=req.get("review"), cycle=req["cycle"], feedback=text, wait=req.get("wait"), proposal=None,
                  actions=["send", "cancel"], choices=[[SEND, DONT]],
                  questions=[{"text": shown, "header": "Feedback", "multi": False,
                              "options": [{"label": SEND, "description": ""}, {"label": DONT, "description": ""}]}],
                  **extra)


def _execute(rid, boot):
    req = load(rid)
    if req["status"] != "answered":
        return  # a second delivery of the same tap: nothing new happens
    answer = req.get("answer") or {}
    action, text = answer.get("action"), answer.get("text")
    if req["kind"] == "design":
        _design(req, boot)
    elif req["kind"] == "build":
        if (states.stored(req["run_card"]) or {}).get("name") == "gone":  # the human archived the run: nothing here is undone by a tap
            fail(rid, "refused: the run was archived; nothing was merged or sent")
            return
        if text is None and action == "nothing":
            tapped(req, "done", {"outcome": "⏸ Left open\nNothing was merged; the pull request stays open on GitHub."},
                   "finished", ("recommended",))
        elif text is not None or action == "send-back":
            req, ok = transition(rid, ("answered",), "executing", executing_boot=boot,
                                 intent={"action": "send-back", "head": req["head"]})
            if ok:
                _feedback_from_build(req, boot)
        elif action == "merge":
            _merge(req, boot)
        else:
            fail(rid, f"unknown action {action!r}")
    elif text is None and action == "cancel":
        transition(rid, ("answered",), "done", outcome="Not sent\nYou chose not to send it; Muster sent nothing.")
    else:
        _send(req, boot)


def _design(req, boot):
    """The human's tap on a design review: the reply their approval question gets, or nothing."""
    rid, head, answer = req["id"], events.heading(req["proposal"]), req.get("answer") or {}
    if "text" not in answer and answer.get("action") == "nothing":
        transition(rid, ("answered",), "done", outcome=f"⏸ Left pending\nThe builder's question about design "
                                                       f"v{req['proposal']['version']} stays open.")
        return
    if "text" in answer or answer.get("action") == "send-back":
        revisions = amend(req.get("feedback"), answer["text"]) if "text" in answer else req.get("feedback")
        if not revisions:
            fail(rid, "no revisions were proposed; reply to the message with yours")
            return
        reply, action = config.prompt("design-reply-revise", proposal=head, revisions=revisions), "revise"
    elif answer.get("action") == "approve":
        reply, action = config.prompt("design-reply-approve", proposal=head), "approve"
    else:
        fail(rid, f"unknown action {answer.get('action')!r}")
        return
    typed = not core.adapter((req.get("run") or {}).get("agent_kind") or "claude").DIALOG
    req, ok = transition(rid, ("answered",), "executing", executing_boot=boot,
                         intent={"reply": reply, "action": action, **({"typed": True} if typed else {})},
                         **({"resolved": revisions} if action == "revise" else {}))
    if ok:
        (_type_design if typed else _answer_approval)(req)


def words(req):
    """(what the human's tap gave, what an undelivered one means): an approval and a revision request never share
    words."""
    n, intent = req["proposal"]["version"], req["intent"]
    if (intent.get("action") or ("approve" if intent["reply"].startswith("Approve") else "revise")) == "approve":
        return f"Approval of design v{n}", "Nothing was approved."
    return f"Revisions for design v{n}", "The revisions were not sent."


def approval_part(ask):
    """The answer already on an approval question's Approval part, or None."""
    slot = approval_slot(ask)
    part = (ask.get("partial") or {}).get(str(slot))
    if part:
        return part[0]
    answer = ask.get("answer") or {}
    return answer.get(ask["questions"][slot]["text"]) if slot is not None and isinstance(answer, dict) else None


def answered(ask):
    """True when an approval question was answered and not abandoned: answered, or done by delivery or the pane.
    A stale one (the builder stopped waiting) delivered nothing, whatever part it held."""
    return ask["status"] in ("answered", "done")


def _answer_approval(req):
    """Give the reviewed version's approval question this request's exact reply (intent.reply) as its Approval
    part, through the question's own first-answer-wins answer_part: the pane's bridge then delivers it as if the
    human had answered the builder's message, with any other question of it answered on its own message. Before
    the builder asks, the request waits (`executing`) and settle_design gives it once the question appears. It
    stays `executing` until the bridge settles the question. Safe to repeat, and from a stale copy: it reads the
    request again first.

    Before any open question is chosen, every ended question for the version is reconciled: one the human
    answered (here or in the pane) ends this request, their answer standing; one the builder asked after the tap
    that ended without this reply ends it undelivered. Either way no later question of the version gets it."""
    req = load(req["id"])
    rid, pin, intent = req["id"], req["proposal"], req["intent"]
    if req["status"] != "executing":
        return
    if intent.get("question"):
        # A recovery: only the question this request chose. The human may have answered it since; never pick another.
        try:
            ask = load(intent["question"])
        except (OSError, ValueError) as caught:
            fail(rid, f"the approval question it chose is unreadable ({caught}); nothing sent")
            return
        _give(req, ask)
        return
    tapped = next((a["at"] for a in req["audit"] if a["step"] == "executing"), req["created_at"])
    asks = [r for r in for_run_card(req["run_card"], "question") if r.get("proposal") == pin]
    for ended in (r for r in asks if r["status"] != "open"):
        given = approval_part(ended)
        if answered(ended) and given != intent["reply"]:  # the human answered first: that answer stands
            fail(rid, f"You already answered the builder's question about design v{pin['version']}: "
                      f"{given or ended.get('outcome') or 'answered'}. Nothing else was sent.", "stale")  # superseded
            return
        if ended.get("created_at", 0) >= tapped and given != intent["reply"]:  # asked after the tap, ended without it
            fail(rid, f"Not delivered: the builder's question ended without it. {words(req)[1]}")
            return
    ask = next((r for r in asks if r["status"] == "open"), None)
    if ask is None:
        return  # not asked yet, or asked and abandoned before the tap: settle_design gives it when the builder asks
    req = update(rid, intent={**intent, "question": ask["id"]})  # recorded first: a recovery acts on this one only
    _give(req, ask)


def _give(req, ask):
    rid, reply, slot = req["id"], req["intent"]["reply"], approval_slot(ask)
    if slot is None:
        fail(rid, "the builder's question carries no Approval question; nothing sent")
        return
    given = approval_part(ask)
    if given is None and ask["status"] == "open":
        compose = lambda parts, q=ask: {x["text"]: parts[i][0] for i, x in enumerate(q["questions"])}  # noqa: E731
        ask, result = answer_part(ask["id"], slot, [reply, None], len(ask["questions"]), compose)
        if result in ("accepted", "completed"):
            return
        given = approval_part(ask)
    if given == reply:
        return
    if given:  # another answer won: superseded only when the question was answered, else nothing reached the builder
        fail(rid, f"You already answered this on the builder's question: {given}. Nothing else was sent.",
             "stale" if answered(ask) else "failed")
    else:  # the question ended without one
        fail(rid, f"Not delivered: the builder's question ended without it. {words(req)[1]}")


def settle_design(req):
    """One gateway-scan step of an `executing` design request. Ends it when the human answered its version's
    approval question first, or the builder asked and stopped without it; gives a waiting reply once the builder
    asks; cancels it when a newer version replaced its own
    first; ends it once the bridge settles the question: delivered only on the bridge's ANSWER_SENT. Returns
    the line its card shows meanwhile, or None once it ended."""
    rid = req["id"]
    if req["status"] != "executing":
        return None
    what, nothing = words(req)
    if req["intent"].get("typed"):
        return f"{what} recorded · delivering to the builder"  # _type_design ends it
    if not req["intent"].get("question"):
        if _stale(req):
            return None
        _answer_approval(req)  # ended questions first, even with none open: never a later one after a human answer
        req = load(rid)
        if req["status"] != "executing":
            return None
        if not req["intent"].get("question"):
            return f"{what} recorded · the builder hasn't asked yet; it gets this when it does."
    ask = load(req["intent"]["question"])
    if ask["status"] == "open":
        if approval_part(ask) != req["intent"]["reply"]:
            _give(req, ask)
            return None if load(rid)["status"] != "executing" else f"{what} recorded · delivering to the builder"
        return f"{what} recorded · awaiting your other answer above"
    if ask["status"] == "answered":
        return f"{what} recorded · delivering to the builder"
    if ask["status"] == "done" and ask.get("outcome") in (ANSWER_SENT, "Sent to Claude") and approval_part(ask) == \
            req["intent"]["reply"]:
        _design_done(req)
        return None
    fail(rid, f"Not delivered: the builder's question ended without it. {nothing}")
    return None


DESIGN_FIELDS = ("run", "proposal", "review", "summary", "feedback", "wait", "actions", "choices", "recommended", "hints",
                 "questions")


def _stale(req):
    """True, with the request failed, when a newer proposal version replaced its own: nothing is sent for it."""
    newest = (events.versions(req["run_card"]) or [0])[-1]
    if newest > req["proposal"]["version"]:
        fail(req["id"], f"Design v{newest} replaced v{req['proposal']['version']} before the builder asked. "
                        f"{words(req)[1]}")
        return True
    return False


def _type_design(req, recovering=False):
    """The reply for an agent without an ask dialog (Codex, pi, omp): it asked by `hook notification` and stopped, so
    the reply is typed into its pane as its next prompt (type_prompt, as a send-back), and that prompt's hook closes
    the wait card the notification opened. A busy or gone agent is not the end: as _retry, an open copy of the request
    is offered once, so the human taps again; a reply the hook already saw is never typed again."""
    run = run_of(req["run_card"])
    if not run.get("evidence_dir"):
        fail(req["id"], f"This run predates delivery evidence; answer in the pane. {words(req)[1]}")
        return
    sha = hashlib.sha256(req["intent"]["reply"].encode()).hexdigest()
    if launcher.seen(run["evidence_dir"], sha):
        _design_done(req)  # already delivered: a newer version since does not undo it
        return
    if _stale(req):
        return
    saved = events.proposals(req["run_card"]) / f"v{req['proposal']['version']}.md"
    since = int(saved.stat().st_mtime) if saved.is_file() else int(req["created_at"])
    if launcher.other_prompt_since(run["evidence_dir"], since, sha):
        # the builder was answered in the pane since it proposed this version (even before the review made this
        # request): never type a verdict for a design already redirected
        fail(req["id"], f"Not delivered: the builder's question ended without it. {words(req)[1]}")
        return
    # a recovery cannot know whether the reply was typed before muster died: it never types again, it offers the retry
    why = "Interrupted: delivery could not be confirmed" if recovering else type_prompt(req["id"], run, req["intent"]["reply"])
    if not why:
        _design_done(req)
        return
    if not [r for r in for_run_card(req["run_card"], "design") if r.get("retry_of") == req["id"]]:
        # the retry carries the revisions as the human amended them (resolved), as _retry does for a build send-back
        fields = {k: req[k] for k in DESIGN_FIELDS if k in req}
        if req.get("resolved"):  # the card shows, and the retry sends, the revisions as amended
            fields.update(feedback=req["resolved"], **design_card(
                req["run"], req["proposal"]["version"], "revise", req["resolved"], req.get("summary") or req.get("review")))
        create("design", req["run_card"], retry_of=req["id"], **fields)
    transition(req["id"], ("executing",), "done",
               outcome=f"⚠️ Needs attention\n{why}; a retry is available below. {words(req)[1]}")


def _design_done(req):
    """End a design request whose reply reached the builder; a revision is pending in the run's message."""
    revise, n = not req["intent"]["reply"].startswith("Approve"), req["proposal"]["version"]
    transition(req["id"], ("executing",), "done", outcome=(
        f"↩️ Revisions sent\nThe builder received your revisions to design v{n}; a new version is pending."
        if revise else f"✅ Approved\nThe builder received your approval of design v{n}. Next: implementation, "
                       "then a pull request for you to review here. Nothing is merged or deployed."))
    if revise:
        progress.touch(req["run_card"], "revision")


def _feedback_from_build(req, boot=""):
    """The send-back of a build request: the feedback its card showed (with any typed words), sent at once through a
    feedback request (`_send`: delivery evidence, a retry offered on failure). The card ends with that send's outcome.
    Idempotent per build request: a recovery finds the feedback request, whose own recovery settles it."""
    answer, base = req["answer"], req.get("feedback")
    if skipped_pipeline(req["run_card"]):  # its card offers no send-back, but a typed reply reads as one
        fresh(req)
        fail(req["id"], "no agent is left to send it back to: the pipeline finished with skipped work. Nothing was "
                        "sent; a fresh card follows below")
        return
    if "text" in answer:
        text = amend(base, answer["text"])
    elif base:
        text = base
    else:
        given_up(req, "no feedback was proposed; reply to the message with your instructions")
        return
    made = [r for r in for_run_card(req["run_card"], "feedback") if r.get("source") == req["id"]]
    if not made and "hints" not in req:  # a card from before #58 never showed its feedback: confirm it first
        make_feedback(req, text, source=req["id"])
        transition(req["id"], ("executing",), "done", outcome="Feedback ready below: confirm it to send it")
        return
    if not made:
        # As a merge, and fail closed: only the pull request reviewed, read now and still open at the reviewed head.
        # (obsolete() shows a card when GitHub is unreadable; that is no proof here.)
        try:
            why = refusal(req["run"], req["pr"], view(req["pr"], PR_FIELDS), req["head"])
        except (OSError, ValueError, core.CommandError) as caught:
            fresh(req)  # unchanged as far as anyone knows: the human may tap again once GitHub answers
            fail(req["id"], f"GitHub could not confirm the pull request ({caught}). Nothing was sent; a fresh card "
                            "follows below to try again")
            return
        if closed(req, why) and (states.stored(req["run_card"]) or {}).get("name") == "recommended":
            # closed: A, as a merge: the card stays, and works again when it is reopened (a run that moved on: as before)
            fresh(req)
            fail(req["id"], f"{why}: reopen the pull request or archive the run. Nothing was sent; a fresh card "
                            "follows below")
            return
        if why:
            given_up(req, f"{why}. Nothing was sent")
            return
        fb = make_feedback(req, text, source=req["id"], status="answered", answer={"action": "send"})
        execute(fb["id"], boot)  # never raises: anything that goes wrong ends the feedback request failed
        made = [load(fb["id"])]
    fb = made[0]
    if fb["status"] == "done":
        outcome = fb.get("outcome")
    elif fb["status"] in TERMINAL:
        outcome = f"⚠️ Needs attention\n{fb.get('outcome')}"
    else:  # a recovery: the send was interrupted, and its own recovery confirms it or offers a retry
        outcome = ("⏳ Sending\nMuster was interrupted while sending your feedback. The run's status line shows when "
                   "it arrives; if it can't be confirmed, a retry appears below.")
    settled(req, ("executing",), "done", {"outcome": outcome, "resolved": text}, "finished", ("recommended",))


def closed(req, why):
    """True when a refusal says the run's pull request is CLOSED and the run has a stored state: the human's decision
    (closed: A) keeps its build card, and a tap meanwhile is refused with a fresh card."""
    return " is CLOSED" in str(why) and (states.stored(req["run_card"]) or {}).get("name") is not None


def given_up(req, why):
    """fail(), as the run's move recommended > finished: the build request it stood on ends with nothing done."""
    return settled(req, ("answered", "executing"), "failed", {"outcome": redact(" ".join(str(why).split()))[:500]},
                   "finished", ("recommended",))


def not_merged(req, why):
    """fail() of a tap's merge that will not happen, with no fresh card: the run's move merging > finished, or
    merging > finished-skipped for a run whose human skipped work (issue #492)."""
    to = "finished-skipped" if skipped_pipeline(req["run_card"]) else "finished"
    return settled(req, ("answered", "executing"), "failed", {"outcome": redact(" ".join(str(why).split()))[:500]},
                   to, merging(req["run_card"]))


def handing(req):
    """True when a merge that did not happen goes back to the human as a fresh card: its run stands stored at merging
    and the pipeline's build step does not own the move."""
    return (req.get("intent") or {}).get("action") == "merge" and merging(req["run_card"]) == ("merging",) and (
        states.stored(req["run_card"]) or {}).get("name") == "merging"


def merging(card):
    """The stored states a merge's end moves from: none while the pipeline's build step owns its moves (piped)."""
    return () if piped(card) else ("merging",)


def _merge(req, boot):
    rid, head = req["id"], req["head"]
    if not tapped(req, "executing", {"executing_boot": boot, "intent": {"action": "merge", "head": head}}, "merging",
                  () if piped(req["run_card"]) else ("recommended",)):
        return
    req = load(rid)
    by = (req.get("answer") or {}).get("by")
    by_rule = by in BY_ITSELF

    def stop(why, refused=False):  # nobody saw a request the rule answered: its failure comes back as a fresh card
        if closed(req, why):
            why = f"{why}: reopen the pull request or archive the run"
        if by_rule or refused or closed(req, why):  # GitHub refusing a tap, its answer unread, or a run's own pull request closed outside muster (closed: A): merging -> recommended. A Full access run (no stored state) whose pull request is dead (not open, moved, draft) gets no card
            handed_back(req, why, "Not merged by itself" if by_rule else "Not merged")
        else:  # a tap the refusal check stopped: merging > finished
            not_merged(req, why)
            from . import track  # lazy: track imports decisions lazily too

            track.reread(req["run_card"])  # its saved reading is of a pull request that is gone: read GitHub again

    env = human_gh_env()
    fields = ("state,headRefOid,headRefName,baseRefName,isDraft,isCrossRepository,mergeStateStatus,"
              "autoMergeRequest")
    try:
        run = run_of(req["run_card"])  # an issue run reads the board: it can fail as GitHub can
        own = run["kind"] == "full-access"
        if own:
            fields += ",statusCheckRollup"  # every re-read below judges checks too
        pr = view(req["pr"], fields, env)
    except (OSError, ValueError, KeyError, core.CommandError) as caught:
        stop(caught, refused=True)  # the answer could not be read
        return
    draft_ok = bool(skipped_pipeline(req["run_card"]))
    why = refusal(run, req["pr"], pr, head, draft_ok=draft_ok)  # before anything is changed: still the run's own?
    if not why and draft_ok and pr.get("isDraft"):  # a pipeline with skipped work left its pull request a draft
        from . import publish, runs

        try:
            publish.ready(runs.load(req["run_card"]))
        except (core.CommandError, core.LaunchError) as caught:
            stop((str(caught).strip().splitlines() or [str(caught) or "publish.ready failed"])[-1], refused=True)
            return
        read_error = None
        for attempt in range(READBACK_TRIES):  # GitHub recomputes the merge state after ready: UNKNOWN for a while
            if attempt:
                time.sleep(READBACK_WAIT)
            try:
                pr = view(req["pr"], fields, env)
                read_error = None
            except (core.CommandError, ValueError) as caught:
                read_error = caught
                continue
            if not pr.get("isDraft") and pr.get("mergeStateStatus") != "UNKNOWN":
                break
        if read_error:  # when every read failed, that failure, not the stale first read
            stop(f"could not read the pull request after marking it ready: {read_error}", refused=True)
            return
        why = refusal(run, req["pr"], pr, head)  # a fresh read: still ours, and no longer a draft
    from . import release  # lazy: release imports decisions

    waits = by_rule or (req.get("rule") or {}).get("state") == "wait"  # a card that said it merges once checks pass
    for _ in range(READBACK_TRIES - 1):  # a tap while GitHub still works the merge state out (issue 150): ask again
        if why or waits or pr.get("mergeStateStatus") != "UNKNOWN":
            break
        time.sleep(READBACK_WAIT)
        try:
            pr = view(req["pr"], fields, env)
        except (OSError, ValueError, core.CommandError):
            continue  # still unknown: the card comes back below
        why = refusal(run, req["pr"], pr, head)  # a fresh read: still the run's own?
    if not why and not waits and pr.get("mergeStateStatus") == "UNKNOWN":
        retap(req)
        return
    if not why and pr.get("mergeStateStatus") not in MERGEABLE:
        if waits and pr.get("mergeStateStatus") in release.WAITS:  # GitHub still works it out, as release.checks reads
            rewait(req, f"GitHub's merge state is no longer {pr.get('mergeStateStatus')}")
            return
        stop(f"the merge state is {pr.get('mergeStateStatus')}, not clean", refused=True)
        return
    if not why and by_rule:  # read again right before the act, in the process that acts
        try:
            word, reason = release.merge_rule(run, req["pr"], head, by=by)
        except (OSError, ValueError, KeyError, core.CommandError) as caught:  # unknown is never yes
            word, reason = "ask", f"the rule could not be checked ({' '.join(str(caught).split())[:200]})"
        if word == "wait":
            rewait(req, reason)
            return
        if word != "merge":
            why = reason if word == "ask" else "this repo no longer merges by itself"
    if why:
        stop(why)
        return
    if own:  # a Full access run merges only on passed checks
        got = reading(req, pr)
        result = got and got["result"]
        if result != "passed":
            stop("checks running" if result == "running" else result or "the checks were not read yet", refused=True)
            return
    try:
        core.run(["gh", "pr", "merge", req["pr"], "--squash", "--match-head-commit", head], env=env)
        error = None
    except core.CommandError as caught:  # it may still have merged (a timeout): GitHub's read-back decides
        error = caught
    state, read = {}, False
    for attempt in range(READBACK_TRIES):
        if attempt:
            time.sleep(READBACK_WAIT)
        try:
            state = view(req["pr"], "state,headRefOid,mergeCommit,autoMergeRequest", env)
            read = True
        except (core.CommandError, ValueError):
            continue
        if state.get("state") == "MERGED":  # maybe another head, pushed and merged elsewhere while ours ran
            head = state.get("headRefOid")
            if own:
                transition(rid, ("executing",), "done", outcome=f"Merged {progress.pr_name(req['pr'])}")
                return
            settled(req, ("executing",), "done", {"outcome": merged(req, *activate(req, head, run["repo"]), head)},
                    "merged", merging(req["run_card"]))
            if draft_ok:
                complete_skipped(req)
            if by_rule:
                ruled_notice(req, head)
            return
    if not read:  # it may have merged: unread is not "not merged". The pass reads it back (unconfirmed)
        unconfirmed(req)
    elif error:
        stop(error, refused=True)
    elif state.get("state") == "OPEN" and state.get("autoMergeRequest"):
        transition(rid, ("executing",), "done", outcome=QUEUED)
    else:
        stop(f"Merge not confirmed: GitHub reads {state.get('state') or 'unknown'}. Check the PR before tapping again",
             refused=True)


QUEUED = "⏳ Merge queued\nGitHub merges it once its checks pass; not merged yet."


def complete_skipped(req):
    """A merged pipeline with skipped work: its run card still blocks on its draft, so complete it as a normal run's is,
    for cleanup."""
    from . import adhoc, runs

    try:
        adhoc.complete(runs.load(req["run_card"]), {"url": req["pr"], "state": "MERGED"})
    except (OSError, ValueError, core.CommandError, core.LaunchError) as caught:
        core.log("decisions", f"{req['id']}: merged, but the run's card was not completed: {caught}")


def fresh(req, why=None, waits=None):
    """The same build card again, open, for a tap that could not act: the human decides again from it."""
    return create("build", req["run_card"], **{k: v for k, v in fresh_request(req, why, waits).items() if k != "kind"})


def fresh_request(req, why=None, waits=None):
    """fresh's request, as make_request takes it. It does not carry the merge rule: its rule paragraph goes, and `why`
    the rule did not merge it, when given, ends the card instead. With `waits`, the rule's wait comes back: the card
    waits for its checks again ("it merges without a tap once {waits}"), from when the first one began, so
    release.WAIT_MAX still bounds the whole wait."""
    fields = {k: req[k] for k in (  # only what it has: no `hints` on a pre-#58 card
        "run", "head", "base", "pr", "review", "summary", "feedback", "activation", "cycle", "proposal", "wait",
        "actions", "choices", "questions", "recommended", "hints", "release") if k in req}
    by = (req.get("answer") or {}).get("by")
    rule = ({"state": "wait", "why": waits, **({"by": by} if by == "orchestrator" else {})} if waits else
            {"state": "ask", "why": why} if why else None)
    if fields.get("questions"):
        fields["questions"] = reruled(req, rule)
    if waits:
        fields.update(rule=rule, **({"created_at": req["created_at"]} if "created_at" in req else {}))
    return {"kind": "build", **fields}


def handed_back(req, why, lead="Not merged by itself"):
    """A merge the rule owned did not happen. That request was never shown to anyone, so its failure is not enough: the
    same card follows, open and saying why, and the human's tap decides."""
    why = redact(" ".join(str(why).split()))[:300].rstrip(".")
    back(req, f"{lead}: {why}. A fresh card follows for your tap", fresh_request(req, why))


def back(req, why, request, to="failed"):
    """A merge that did not happen: the request ends (failed, or stale) and the same card follows open, as one move of
    the run, merging > recommended, the card with the move's id. Only the call that moves the request makes the card: a
    second mover, working from an older read, makes none (#410)."""
    settled(req, ("answered", "executing"), to, {"outcome": redact(" ".join(str(why).split()))[:500]}, "recommended",
            merging(req["run_card"]), {"request": request}, ["make_request"])


def unconfirmed(req):
    """A merge (the rule's, or a tap's) that GitHub could not be read back for: it may have merged. It stays
    `executing`, marked from when it was first unread, and release.merges reads it back on each pass (decisions.recover), which tells the
    human once if it merged. Past release.WAIT_MAX unread, the human's tap decides, told to check the pull request."""
    from . import release  # lazy: release imports decisions

    since = req.get("unconfirmed") or time.time()
    if time.time() - since <= release.WAIT_MAX:
        transition(req["id"], ("executing",), "executing", unconfirmed=since)
    else:
        by_rule = (req.get("answer") or {}).get("by") in BY_ITSELF
        handed_back(req, "GitHub could not be read to confirm the merge; check the pull request before tapping",
                    lead="Merged by itself could not be confirmed" if by_rule else "The merge could not be confirmed")


def rewait(req, why):
    """A merge the rule owns, or a tap on a card that said it merges once its checks pass, found GitHub still working
    out its checks (release.checks reads that as "wait"). Not merged yet, and not handed to the tap for good: the same
    card follows, waiting for its checks again, and the pass judges it as it judges any card that waits."""
    back(req, f"Not merged yet: {why}. A fresh card waits for its checks", fresh_request(req, waits=why), "stale")


def retap(req):
    """A tap GitHub could not judge: its merge state was still UNKNOWN after the re-reads (issue 150). Nothing was
    merged and nothing failed, so the request ends stale, not failed, and the same card follows, open with its
    buttons and its "needs your tap" paragraph, as rewait's follows for a card that waits."""
    back(req, "Not merged yet: GitHub is still working out whether this pull request can merge. The same card "
              "follows: tap it again in a moment", fresh_request(req, (req.get("rule") or {}).get("why")), "stale")


def ruled_notice(req, head):
    """The one notice of a merge the repo's rule made. release.tell keys it by head, so a replay tells once, and keeps
    it until the board takes it: the request is done, so no later pass would find it to tell again."""
    from . import release  # lazy: release imports decisions

    why = ("the run's orchestrator chose to merge it, the reviewer found nothing to fix and checks passed"
           if (req.get("answer") or {}).get("by") == "orchestrator" else
           f"the reviewer found nothing to fix, checks passed, {who()} recommended merging and the change stays "
           "inside the listed paths")
    release.tell(req["run_card"], f"merged:{head}", f"{short(req['run'])}: merged by itself",
                 f"✅ Merged by itself · {progress.pr_name(req['pr'])} · {why}")


def merged(req, kind, text, head):
    """The Merge tap's outcome: merged at `head` (GitHub's read-back), and what is known about activation (`activate`'s
    kind and text for that head). A merge proves only the merge, so it never says the change is live, nor that it is
    not; and "as reviewed" only when GitHub merged the reviewed commit."""
    after = {"steps": "Activation not verified: its steps and check are on the Activate card.",
             "unknown": "Activation unknown: no reviewed handoff matches this merge; see the Activate card.",
             "none": f"Nothing to activate: {text}.",
             "pending": f"Activation not verified: Muster could not open the Activate card yet; cleanup tries again "
                        f"when it closes the run. Steps: the pull request's Activation section, {text}"}[kind]
    how = ("as reviewed" if head == req["head"] else "but GitHub did not say which commit merged" if not head else
           "but not the reviewed commit: GitHub reports another head was merged")
    by = (req.get("answer") or {}).get("by")
    lead = {"rule": f"✅ Merged by itself\nThe reviewer found nothing to fix, checks passed, {who()} recommended "
                    "merging and the change stays inside the listed paths. ",
            "orchestrator": "✅ Merged by itself\nThe run's orchestrator chose to merge it, the reviewer found "
                            "nothing to fix and checks passed. "}.get(by, "✅ Merged\n")
    return f"{lead}Merged into {req['base']}, {how}. {after}"


# -- the activation handoff: what is left after a merge, on one Activate card per merged head -----------------

NONE = re.compile(r"none:", re.IGNORECASE)


def none_reason(text):
    """The reason after `none:`, or "" when there is none (only spaces or dots)."""
    return text[len("none:"):].strip().rstrip(".").strip()


def pr_number(url):
    found = re.search(r"/pull/(\d+)", url or "")
    return int(found[1]) if found else None


def activation_for(run_card, repo, number, head):
    """(kind, text, url) for the pull request `number` merged at `head`: the coordinator's checked handoff from a build
    request for that head ("steps", or "none" with its reason), else "unknown". A merge recommendation wins; another
    one's handoff is used but says what was recommended."""
    url = f"https://github.com/{repo}/pull/{number}"
    found = [r for r in for_run_card(run_card, "build")
             if pr_number(r.get("pr")) == number and r.get("head") == head and r.get("activation")]
    match = next((r for r in found if r.get("recommended") == "merge"), found[0] if found else None)
    if match is None:
        return "unknown", (f"Activation unknown: no reviewed handoff matches the merged commit. The agent's "
                           f"unreviewed Activation section is in {url}. Ask {who()} to check it."), url
    text = match["activation"]
    if NONE.match(text):
        if none_reason(text):
            return "none", none_reason(text), url
        return "unknown", (f"Activation unknown: the reviewed handoff said 'none:' without a reason. The agent's "
                           f"Activation section is in {url}. Ask {who()} to check it."), url
    if match.get("recommended") not in (None, "merge"):
        text = (f"{who()} recommended {match.get('recommended')}, not merge, for this commit; check before "
                f"activating.\n{text}")
    return "steps", f"Merged; activation not verified.\n{text}", url


def handoff(run_card, repo, number, head):
    """Every merge Muster learns of (the Merge tap, its recovery, cleanup.resolve): open the Activate card for that head
    unless there is nothing to activate, and record the kind for the status line. Safe to repeat, from either process:
    the card's idempotency key is the head, and the lock keeps the gateway and cron from both blocking it. Returns the
    kind."""
    kind, text, url = activation_for(run_card, repo, number, head)
    if kind == "none":
        progress.touch(run_card, "activation", "none")
        return kind
    builds = for_run_card(run_card, "build")
    run = next((r["run"] for r in builds if r.get("run")), None) or {"title": "", "repo": repo, "card": run_card}
    with locked(f"activate-{run_card}"):
        card, _ = cards.post(
            cards.ASK, run_card, f"muster-activate:{run_card}:{head}", f"Activate · {short(run)} ({progress.pr_name(url)})",
            f"Activation handoff. run card {run_card} | {url} | head {head}\n{text}\n{core.PROVENANCE}",
            # the alert shows only this reason, so "steps" carries the link on its own line ("unknown" names it already)
            text.replace("\n", f"\n{url}\n", 1) if kind == "steps" else text)
    progress.touch(run_card, "activation", f"{kind} {card}")
    return kind


def activate(req, head, repo=None):
    """The handoff for the merge a Merge tap made, at the `head` GitHub reports merged (not necessarily the reviewed
    one): (kind, text) for `merged`. Never raises: the pull request merged, so a failure here is logged and `pending`,
    and cleanup.resolve opens the card on its next pass."""
    try:
        if not head:  # nothing to match a handoff to; cleanup.resolve reads the merged head and opens the card
            raise ValueError("GitHub's read-back named no merged head")
        repo = repo or (req.get("run") or run_of(req["run_card"]))["repo"]
        number = pr_number(req["pr"])
        kind, text, _ = activation_for(req["run_card"], repo, number, head)
        handoff(req["run_card"], repo, number, head)
        return kind, text
    except Exception as caught:  # noqa: BLE001 - a side step after an irreversible merge must not fail it
        with contextlib.suppress(OSError):  # nor may an unwritable log
            core.log("decisions", f"{req['id']}: activation handoff: {caught}")
        return "pending", req.get("pr") or "the pull request"


def wire_text(req, run, text):
    tail = "\n\n" + (config.prompt("build-revision-issue", muster=config.muster_cli(), pr=req["pr"])
                      if run.get("kind") == "issue" else config.prompt("build-revision-ad-hoc"))
    return config.prompt("build-revision", request=req.get("origin") or req["id"], cycle=req["cycle"],
                         feedback=json.dumps(text + tail, ensure_ascii=True))


def _retry(req, why):
    """Fail a send and offer it again as a new feedback request (the `seen` check stops a double send)."""
    if not [r for r in for_run_card(req["run_card"], "feedback") if r.get("retry_of") == req["id"]]:
        make_feedback(req, req.get("resolved") or req["feedback"], origin=req.get("origin") or req["id"],
                      retry_of=req["id"], failed=why, prompt_sha=(req.get("intent") or {}).get("prompt_sha"))
    fail(req["id"], f"{why}; a retry is available below.")


def reconcile(req):
    """Retire an `open` retry once the hook reports its original send arrived late: True if it did."""
    sha, evidence = req.get("prompt_sha"), (req.get("run") or {}).get("evidence_dir")
    if req.get("kind") != "feedback" or req.get("status") != "open" or not sha or not evidence:
        return False
    return launcher.seen(evidence, sha) and delivered(req, ("open",))


def delivered(req, froms):
    """The feedback request reached the agent: done (from froms), and the run's status message learns the revision is
    pending. On a run at recommended that is one move, recommended > revising, which ends the build request the send-back
    came from too. True when this call ended the request."""
    ends, src = [], req.get("source")
    if src and (states.stored(req["run_card"]) or {}).get("name") == "recommended":
        ends = [[src, ["executing"], "done", {"outcome": DELIVERED, "resolved": req.get("resolved")}]]
    return settled(req, froms, "done", {"outcome": DELIVERED}, "revising", ("recommended", "finished"),  # finished > revising, deciding-merge > revising
                   {"name": "revision", "at": time.time()}, ["touch"], ends=ends)


def type_prompt(rid, run, text, since=0):
    """Type text into the run's pane as its next prompt, once, and wait for the prompt hook's evidence: None once it
    is seen, else why not. Typed only to an agent that is there and ready (multiplexers.READY): not at work, not at a
    dialog, not in a state Muster does not know. Text the hook already saw (at or after `since`, epoch seconds) is
    never typed again. run carries evidence_dir."""
    evidence, sha = run["evidence_dir"], hashlib.sha256(text.encode()).hexdigest()
    if not launcher.seen(evidence, sha, since):
        multiplexer = multiplexers.of(run)
        try:
            agent = multiplexer.agent(run["pane"]) if run.get("pane") else None
        except core.CommandError as caught:  # unknown, not gone: an Orca terminal detached by a restart
            core.log("decisions", f"{rid}: {multiplexer.NAME} agent: {caught}")
            return "Not sent: the multiplexer cannot show the agent's session right now, so Muster did not send it"
        if agent is None:
            return "Not sent: the agent's session is gone, so Muster did not send it"
        status = agent.get("agent_status")
        if status not in multiplexers.READY:
            if status in multiplexers.DELIVERED:  # at work or at a dialog: "done" is ready, so it is not here
                return "Not sent: the agent was busy, so Muster did not send it"
            return "Not sent: Muster cannot tell if the agent is ready, so Muster did not send it"
        try:
            multiplexer.prompt(run["pane"], text)
        except core.CommandError as caught:  # not proof the prompt did not arrive: the hook's evidence decides
            core.log("decisions", f"{rid}: {multiplexer.NAME} prompt: {caught}")
    end = time.monotonic() + SEEN_WAIT
    while not launcher.seen(evidence, sha, since):
        if time.monotonic() >= end:
            return "Delivery could not be confirmed"
        time.sleep(min(SEEN_POLL, max(end - time.monotonic(), 0)))
    return None


def _send(req, boot):
    rid = req["id"]
    run = run_of(req["run_card"])
    answer = req.get("answer") or {}
    final = amend(req["feedback"], answer["text"]) if "text" in answer else req["feedback"]
    wire = wire_text(req, run, final)
    sha = hashlib.sha256(wire.encode()).hexdigest()
    req, ok = transition(rid, ("answered",), "executing", executing_boot=boot, resolved=final,
                         intent={"action": "send-back", "head": req["head"], "prompt_sha": sha})
    if not ok:
        return
    if not run.get("evidence_dir"):
        fail(rid, "this run predates delivery evidence; send it in the pane")
        return
    if run["kind"] == "adhoc":
        from . import adhoc  # adhoc imports events, which imports decisions

        adhoc.catch_up(req["run_card"])
    why = type_prompt(rid, run, wire)
    if why:
        _retry(req, why)
        return
    delivered(req, ("executing",))


def _recover(req):
    rid, answer = req["id"], req.get("answer") or {}
    if req["kind"] == "design":
        if (req.get("intent") or {}).get("typed"):
            _type_design(req, recovering=True)
        else:
            _answer_approval(req)
    elif req["kind"] == "build" and ("text" in answer or answer.get("action") == "send-back"):
        _feedback_from_build(req)
    elif req["kind"] == "build":
        by_rule = answer.get("by") in BY_ITSELF
        try:
            pr = view(req["pr"], "state,headRefOid,mergeCommit,autoMergeRequest", human_gh_env())
        except (OSError, core.CommandError, ValueError):
            pr = None
        if pr and pr.get("state") == "MERGED":  # at whatever head GitHub merged: the handoff and the text follow it
            head = pr.get("headRefOid")
            settled(req, ("executing",), "done", {"outcome": merged(req, *activate(req, head), head)}, "merged",
                    merging(req["run_card"]))
            if skipped_pipeline(req["run_card"]):
                complete_skipped(req)
            if by_rule:
                ruled_notice(req, head)
            return
        if pr and pr.get("state") == "OPEN" and pr.get("autoMergeRequest"):  # queued on GitHub, as _merge reads it
            transition(rid, ("executing",), "done", outcome=QUEUED)
            return
        if (by_rule or req.get("unconfirmed")) and pr is None:  # it may have merged: read again, not called unmerged
            unconfirmed(req)
            return
        if by_rule:  # never shown to anyone: the card follows for the tap, which refuses a pull request moved on
            handed_back(req, "Muster was interrupted while merging it")
            return
        if req.get("unconfirmed"):  # a tap whose merge was not read back: read now, not merged
            handed_back(req, f"Merge not confirmed: GitHub reads {pr.get('state') or 'unknown'}. Check the PR before "
                             "tapping again", "Not merged")
            return
        if pr is None:
            not_merged(req, "interrupted; not merged (could not read the pull request)")
            return
        if pr.get("state") == "OPEN" and pr.get("headRefOid") == req["head"]:  # unchanged: the human may click again
            back(req, "interrupted; not merged", fresh_request(req))
            return
        not_merged(req, "interrupted; not merged")  # the move merging > finished, as the unreadable path makes it
    else:
        sha = (req.get("intent") or {}).get("prompt_sha")
        evidence = run_of(req["run_card"]).get("evidence_dir")
        if not sha or not evidence:
            fail(rid, "interrupted; cannot confirm delivery")
        elif launcher.seen(evidence, sha):
            delivered(req, ("executing",))
        else:
            _retry(req, "Interrupted: delivery could not be confirmed")
