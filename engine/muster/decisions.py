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

from . import config, core, events, launcher, multiplexers, orchestrator, progress, sendback, states
from .sendback import DELIVERED

OPEN = ("open", "answered", "executing")
PENDING = ("open", "answered")  # asked, and no step has taken it yet: the reads and the from-statuses of transition
ALIVE_MAX = 30  # s without a hook heartbeat before a question or permission request is stale
STALE = "Ended: the builder stopped waiting. Nothing was sent."
# An outcome's first line says what happened, the rest what follows. Each claims
# only its evidence: delivered is not done, so nothing says the agent "is revising".
ANSWER_SENT = "Answer sent to the builder"  # a question the pane's hook answered (bridge.deliver)
TERMINAL = ("done", "failed", "stale")
WAIT = "wait"  # the kind of a wait: the agent of a run waits for a person (events.open_wait makes it, close_wait ends it)
# What opened a wait, its "opened": the agent asked (a hook's notification), the multiplexer shows its pane blocked, a
# revision stopped, a role wrote a blocked note, an agent is idle and not finished, a pipeline's step asks, the Build
# question ended unsettled, a conflict run cannot start or land.
OPENED = ("asked", "pane", "stalled", "note", "idle", "step", "build", "conflicts")
RESULTS = ("merged", "queued", "delivered")  # a request's result: what its end did; no key or None for any other end


def ended_as(result, outcome=None):
    """The fields that end a request with result (one of RESULTS, or None) and its outcome, saved in one write. The
    words are the caller's, or the fixed sentence of queued and delivered. Every writer of those ends calls this, and
    result_of reads the field: no code reads the words (docs/decisions/2026-12-13-facts-in-fields.md)."""
    if result is not None and result not in RESULTS:
        raise ValueError(f"no such result: {result!r}")
    if outcome is None:
        outcome = {"queued": QUEUED, "delivered": DELIVERED}.get(result)
    if outcome is None:
        raise ValueError(f"the end {result!r} needs its words")
    return {"result": result, "outcome": outcome}


def result_of(req):
    """What the request's end did: merged, queued or delivered (ended_as), else None."""
    return req.get("result")


# A request's ask: which question it is. Code reads the ask (ask_of); a person reads the header made from it.
HEADERS = {"root-cause": "Root cause", "pipeline": "Pipeline", "quiet": "No observable progress",
           "blocked": "Blocked", "build": "Build"}


def asked(ask, text, options, **more):
    """The ask of a request that muster makes, and its one question, whose header is made from the ask. more: other keys
    of the question (own_pick, and again, which hand_up reads)."""
    return {"ask": ask, "questions": [{"text": text, **more, "header": HEADERS[ask], "multi": False, "options": options}]}


def ask_of(req):
    """Which question the request is (a key of HEADERS), or None for one that muster did not make with asked."""
    return req.get("ask")


def hand_up(req, why, ans, *, reopen=False):
    """The held question is the human's: its handed_up (why the run's orchestrator did not settle it), the lines made
    from it above the question (orchestrator.lines), and the hold lifted, in one write. The request as saved."""
    first, *rest = req["questions"]
    text = orchestrator.lines(why, ans, first["text"], first.get("own_pick"), first.get("again"))
    fields = {"holder": None, "handed_up": why, "questions": [{**first, "text": text}, *rest]}
    if reopen:
        return transition(req["id"], ("answered",), "open", **fields, partial={}, answer=None, answered_by=None)[0]
    return update(req["id"], **fields)


def handed_up(req):
    """Why the run's orchestrator handed the request to the human (hand_up), or None."""
    return req.get("handed_up")


def root():
    return config.data_dir() / "decisions"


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
    if kind == "feedback" and "feedback" in fields and "delivery_binding" not in fields:
        fields["delivery_binding"] = feedback_delivery(fields, bind_delivery(run_card))
    elif kind == "build" and "send-back" in fields.get("actions", ()) and "delivery_target" not in fields:
        fields["delivery_target"] = bind_delivery(run_card)
    req = {**fields, "id": rid, "kind": kind, "run_card": run_card, "status": status,
           "created_at": fields.get("created_at", now), "audit": [{"at": now, "step": status, "result": "created"}]}
    if kind == "feedback" and status == "answered":
        freeze_feedback(req)
    core.save_json(path, req)
    return req


def with_current_choices(req):
    """Carry an open end question forward while keeping answers and typed notes as saved."""
    if not isinstance(req, dict) or req.get("status") != "open":
        return req
    target = req.get("release")
    if ask_of(req) != "root-cause" and not (isinstance(target, dict) and target.get("ask") == "not-live"):
        return req
    choices, questions = req.get("choices"), req.get("questions")
    if (not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], list)
            or "Leave it" not in choices[0] or not isinstance(questions, list) or len(questions) != 1
            or not isinstance(questions[0], dict)):
        return req
    first = questions[0]
    previous = first.get("options")
    if (not isinstance(previous, list) or not all(isinstance(o, dict) and isinstance(o.get("label"), str)
                                                 for o in previous)
            or [o["label"] for o in previous] != choices[0]):
        return req
    options = [o for o in previous if o["label"] != "Leave it"]
    options += [{"label": "Record it", "description": "Publish the evidence in GitHub and end the run."},
                {"label": "Dismiss it", "description": "End the run without publishing the evidence."}]
    return {**req, "questions": [{**first, "options": options}], "choices": [[o["label"] for o in options]]}


def load(rid):
    """The request, from decisions/ or else decisions/archive/; FileNotFoundError if neither."""
    try:
        return with_current_choices(json.loads((root() / f"{rid}.json").read_text()))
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
        if to == "stale":
            phase = (req.get("delivery") or {}).get("phase")
            if phase in ("waiting", "sending") and req["status"] in ("answered", "executing"):
                phase = "uncertain" if phase == "sending" else "failed"
                fields["delivery"] = delivery_outcome(req, phase, fields.get("outcome") or "The request ended.")
                if req["kind"] != "permission" or phase == "uncertain":
                    to = "failed"
        req.update(fields, status=to)
        if to == "answered":
            freeze_answer(req)
        req["audit"].append({"at": time.time(), "step": req["status"], "result": fields.get("outcome") or ""})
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
        if ask_of(req) == "quiet" and (by or n != 0 or total != 1 or part not in (("Wait", [0]), ("Restart", [1]))):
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
            freeze_answer(req)
            req["audit"].append({"at": time.time(), "step": req["status"], "result": req.get("outcome", "")})
        save(req)
        return req, "completed" if done else "accepted"


def shape(req, n, value):
    """(answer for question n, chosen indexes or None for free text) from the value a person gave: a label,
    a JSON array of labels (multi-select), or free text."""
    q, choices = req["questions"][n], req["choices"][n]
    labels = [value]
    if q.get("multi") and value.startswith("["):
        try:
            labels = [str(v) for v in json.loads(value)]
        except ValueError:
            pass
    seen = shown(choices)  # what inbox.requests listed (masked): the raw choice at the same index
    labels = [choices[seen.index(label)] if label in seen else label for label in labels]  # the shown label first
    if not all(label in choices for label in labels):
        return value, None
    chosen = [choices.index(label) for label in labels]
    return ", ".join(q["options"][i]["label"] for i in chosen), chosen


def shown(labels):
    """Each label as a person is shown it (core.display: secrets hidden). Two that then read the same are told apart
    with " (2)", " (3)", ..., so a shown label names one choice (shape maps it back by its index)."""
    out = []
    for label in labels:
        text, n = core.display(label), 1
        while (text if n == 1 else f"{text} ({n})") in out:
            n += 1
        out.append(text if n == 1 else f"{text} ({n})")
    return out


def compose(req, parts):
    """The request's `answer` from the per-question answers (see decisions: the shape depends on kind)."""
    if req["kind"] == "question":
        return {q["text"]: parts[n][0] for n, q in enumerate(req["questions"])}
    chosen, text = parts[0][1], parts[0][0]
    return {"action": req["actions"][chosen[0]]} if chosen else {"text": text}  # build, feedback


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


def read_all(archive, waits=False, stops=False):
    """Every readable request in decisions/ (or archive/); a file that does not parse is logged and skipped. Not a wait
    (kind "wait") unless waits: a wait asks no question, so no list or count of requests shows it. wait() and
    waits() read the open ones. Stop records are likewise excluded from ordinary counts unless stops is set."""
    out = []
    for path in sorted((root() / "archive" if archive else root()).glob("*.json")):
        try:
            req = json.loads(path.read_text())
        except (OSError, ValueError) as error:
            core.log("decisions", f"{path.name}: unreadable, skipped: {error}")
            continue
        kind = req.get("kind") if isinstance(req, dict) else None
        if (waits or kind != WAIT) and (stops or kind != "stop"):
            out.append(with_current_choices(req))
    return out


def waits():
    """Every open wait, oldest first. A wait holds "run_card", "opened" (a word of OPENED), "detail" (the text for the
    person), "key", "title" and "ask" (the agent's questions, or None). A wait opened before pull request 3, part 2 may
    also hold "card", the id of a card: nothing reads it."""
    return sorted((r for r in read_all(False, waits=True) if isinstance(r, dict) and r.get("kind") == WAIT
                   and r.get("status") == "open"), key=lambda r: r.get("created_at", 0))


def wait(run_card):
    """The run's open wait, or None. A run has one at most (events.open_wait)."""
    return next((r for r in waits() if r.get("run_card") == run_card), None)


def open_requests(orchestrated=False):
    """Requests still in play, oldest first. Not one the run's orchestrator holds (holder), unless orchestrated: no
    progress pass counts it, and no prompt typed in a pane ends it (bridge.settle), until muster
    hands it up. `muster decisions list` and status ask for those too (inbox.requests): the human may answer first."""
    return sorted((r for r in read_all(False) if r.get("status") in OPEN and (orchestrated or not r.get("holder"))),
                  key=lambda r: r.get("created_at", 0))


def for_run_card(run_card, kind=None):
    """Every request of a run, archived ones too, newest first."""
    found = [r for archived in (False, True) for r in read_all(archived, stops=kind == "stop")
             if r.get("run_card") == run_card and kind in (None, r.get("kind"))]
    return sorted(found, key=lambda r: r.get("created_at", 0), reverse=True)


def stale_others(run_card, kinds, keep, why):
    """Stale the run's other `open` requests of these kinds; `keep` is the one that stays."""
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
        if (states.stored(run_card) or {}).get("name") in ("recorded", "dismissed"):
            return None
        return (pipeline.skipped(state) or None) if state.get("step") is None else None
    except (OSError, ValueError, KeyError):
        return None


def last_step_only(run_card):
    """Whether the finished pipeline skipped nothing but its last step (skipped_pipeline says it skipped something)."""
    from . import pipeline  # pipeline imports decisions

    try:
        return bool(skipped_pipeline(run_card)) and pipeline.only_last_skipped(pipeline.load(run_card))
    except (OSError, ValueError, KeyError):
        return False


def skipper(run_card):
    """Who skipped the finished pipeline's work: the run's orchestrator when it chose a Skip, else the human."""
    from . import pipeline  # pipeline imports decisions

    try:
        return pipeline.load(run_card).get("skipped_by") or "the human"
    except (OSError, ValueError, KeyError):
        return "the human"


def run_of(run_card):
    """The run an id stands for: its run.json."""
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
    raise core.CommandError(f"no run found for card {run_card}")


def rereview(run_card, run=None, again=False):
    """(the head whose review is due, None, None) once a verified revision follows a delivered send-back, else
    (None, code, why) or (None, None, None). The code is one of REREVIEWS: "busy" when the run's lock is held or its move is
    not finished, "wait" for every other reason.

    The run still stands ended. The cheap local check comes first: no delivered send-back, no git or gh call.
    The review that is due names the head, so a repeated call, retry or replay changes nothing.
    again: the agent was nudged and stopped again with no new commit, so the revision ends with a review due for the
    head that was sent back (states.MOVES revising to finished).
    """
    from . import adhoc  # adhoc imports events, which imports decisions

    sent = sendback.delivered(for_run_card(run_card, "feedback"))
    if not sent:  # an outside push with no send-back gets its review from obsolete()
        return None, None, None
    run = run or run_of(run_card)
    if not Path(run.get("worktree") or "/nonexistent").is_dir():
        core.log("decisions", f"rereview {run_card}: worktree gone")
        return None, "wait", "worktree gone"
    pr, why = adhoc.verify(run)
    if why:
        return None, "wait", why
    head = pr["headRefOid"]
    if head == sent[0].get("head"):
        if not again:
            return None, "wait", f"no new commits since the reviewed head {head[:7]}"
        more = {"again": True}
    else:
        more = {}
    try:
        if (states.stored(run_card) or {}).get("name") == "asking":
            try:  # the revision the human was asked about is there now: its question ends, and the review ends the revision
                if adhoc.opened(run_card, "stalled"):
                    events.moved(run_card, ("asking",), "revising", {"event": "review"}, ["close_wait"])
            except core.CommandError as caught:  # the move is not finished: the next flush finishes a saved one
                raise core.LaunchError(f"the stalled question is not closed yet: {caught}") from caught
        return review_card(run_card, pr["url"], head, 1 + len(sent), **more), None, None
    except core.LaunchError as caught:  # the run's lock is busy, or its move is not finished: the next pass looks again
        core.log("decisions", f"rereview {run_card}: {caught}")
        return None, "busy", f"{BUSY_RUN}: {caught}"


def review_card(run_card, url, head, cycle, again=False):
    """Tell the coordinator agent, when it polls (`reviews`, run.json "review_due"), to review a finished run's new head, and
    return that head; the build requests and the review that is due for older ones end. A repeat makes nothing new.
    again: a head already reviewed, reviewed once more: the review that is due holds the review cycle too, so the first
    review's request does not cover it. LaunchError when the run's move was saved and not finished: the next flush
    finishes it."""
    due = {"head": head, "cycle": cycle if again else None}
    builds = [r for r in for_run_card(run_card, "build") if r["status"] == "open"]
    stale = [[r["id"], ["open"], "stale", {"outcome": f"Superseded: the pull request has new commits; {who()} reviews "
                                                      "them next."}]
             for r in builds if r.get("head") != head]  # a recommendation for this head is the current one: keep it
    name = (states.stored(run_card) or {}).get("name")
    if name == "revising" or name == "recommended" and stale and len(stale) == len(builds):
        # the old request ends first (#408): the saved move records the review that is due
        if not states.move(run_card, "finished", {"end": stale, "name": "review", "url": url, "at": time.time(),
                                                  "keep": head, "due": due},
                           ["end_request", "post_review", "touch", "end_reviews"], TAP_WAIT):
            raise core.LaunchError("the move to finished is saved and not finished; the next flush tries it again")
        return head
    # no saved move: the touch, then the record. A pass killed between the two finds the review not yet due, and
    # touches again; the open request is what makes the next check try again.
    from . import runs  # lazy: runs imports events, which imports decisions

    first = runs.load(run_card).get("review_due") != due  # a review not yet due: as a card this call made
    if first or sendback.state(progress.mtimes(run_card)) is not None:  # a replay keeps "since", but a revision due ends (#409)
        progress.touch(run_card, "review", url)
    states.keep(run_card, "review_due", due)
    for rid, froms, to, fields in stale:
        transition(rid, tuple(froms), to, **fields)
    superseded(run_card, head)
    return head


def superseded(run_card, head, url=None):
    """`head` is the commit under review or recommended now: a review that is due for another commit of the run ends. With
    `url`, only while the pull request is still at `head`: a push since has a review of its own, which must stay. Never
    raises: one that stays ends with the run's next move that ends it."""
    from . import runs  # runs imports events, which imports decisions

    try:
        if url and view(url, "headRefOid").get("headRefOid") != head:
            return
        states.end_due(run_card, head, TAP_WAIT)
    except runs.ERRORS as caught:
        core.log("decisions", f"{run_card}: the review that is due for an older commit is not ended: {caught}")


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
CHECKS_SOON = 60  # s: checks still run or GitHub is still working out the merge state
CHECKS_OLD = 180  # s: a reading (or a failed try) older than this is read again when status is asked
CHECKS_STUCK = 600  # s: failed checks or a merge state that needs intervention
CHECKS_WAIT = 8  # s one read of GitHub may take when status is asked: Home gives muster status 20 s in all
CHECKS_MOST = 1  # reads of GitHub that one muster status may make: CHECKS_WAIT s each, under Home's 20 s
ASK_GITHUB = True  # False in tests (tests/conftest.py): read_checks then answers from the saved reading only
MERGEABLE = ("CLEAN", "HAS_HOOKS", "UNSTABLE")  # GitHub's mergeStateStatus; it stays the authority on checks
# who answers a build request with no tap: the repo's merge rule, a yolo run's orchestrator
BY_ITSELF = ("rule", "orchestrator")


def view(url, fields, env=None, timeout=None):
    kw = {} if timeout is None else {"timeout": timeout}
    return json.loads(core.run(["gh", "pr", "view", url, "--json", fields], env=env, **kw))


REFUSALS = ("closed", "other")  # refusal's codes: the pull request's state is CLOSED; every other reason
NOT_OPEN = "{url} is {state}, not OPEN"


def refusal(run, url, pr, head, draft_ok=False):
    """(code, why) when `pr` (read from GitHub) is not the run's own open pull request at `head`, else (None, None):
    code is one of REFUSALS, why is the sentence for a person. The pair is always true: test one of its values."""
    match = events.PR_URL.fullmatch(url or "")
    if not match or match.group(1).lower() != run["repo"].lower():
        return "other", f"{url} is not a pull request of {run['repo']}"
    if pr.get("headRefName") != run["branch"]:
        return "other", f"{url} is from branch {pr.get('headRefName')}, not {run['branch']}"
    if pr.get("baseRefName") != run["base"]:
        return "other", f"{url} targets {pr.get('baseRefName')}, not {run['base']}"
    if pr.get("isCrossRepository"):
        return "other", f"{url} is from a fork"
    if pr.get("isDraft") and not draft_ok:
        return "other", f"{url} is still a draft"
    if pr.get("state") != "OPEN":
        return "closed" if pr.get("state") == "CLOSED" else "other", NOT_OPEN.format(url=url, state=pr.get("state"))
    if pr.get("headRefOid") != head:
        return "other", f"stale: PR moved to {str(pr.get('headRefOid'))[:7]}"
    return None, None


def obsolete(req):
    """Why an open build or feedback request no longer stands, else None: a build is bound to its pull request open at
    the reviewed head, a feedback to its pull request still open. An unreadable pull request is no proof either way:
    None, and a merge reads it again before acting."""
    now = time.time()
    checked = req["kind"] == "build" and checks_due(req, checks_file(req), now)
    try:
        if checked:
            try:
                pr = view(req["pr"], f"{PR_FIELDS},{CHECK_FIELDS}")
            except (OSError, ValueError, core.CommandError):  # a token that reads the pull request but not its checks
                save_check_try(req, now)
                checked = False
        if not checked:
            pr = view(req["pr"], PR_FIELDS)
    except (OSError, ValueError, core.CommandError) as caught:
        core.log("decisions", f"{req['id']}: pull request unreadable, shown anyway: {caught}")
        return None
    if req["kind"] == "build":
        draft_ok = bool(skipped_pipeline(req["run_card"]))
        code, why = refusal(req["run"], req["pr"], pr, req["head"], draft_ok=draft_ok)
        if (why and req["run"].get("kind") != "full-access"
                and refusal(req["run"], req["pr"], pr, pr.get("headRefOid"), draft_ok=draft_ok)[1] is None):
            try:  # the run's own pull request at a head pushed from outside: the coordinator reviews that head
                sent = sendback.delivered(for_run_card(req["run_card"], "feedback"))
                review_card(req["run_card"], req["pr"], pr["headRefOid"], 1 + len(sent))
            except (OSError, ValueError, core.CommandError, core.LaunchError) as caught:  # kept open: the next check
                core.log("decisions", f"{req['id']}: no review for the moved head yet: {caught}")
                if load(req["id"])["status"] == "open":  # else the saved move ended it, and records the review at the next flush
                    return None
        if why and req["run"].get("kind") == "full-access":
            from . import track  # lazy: track imports this module

            track.reread(req["run_card"])
        if not why and checked:
            try:
                reading(req, pr, now)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as caught:  # an unsaved reading must not end the request
                core.log("decisions", f"{req['id']}: checks not saved: {caught}")
                save_check_try(req, now)

        if closed(req, code):
            # the human's decision (2026-12-10, closed: A): states.outside tells the human; a reopened pull request makes
            # the card work again, and a tap meanwhile is refused with a fresh card (merging > recommended)
            core.log("decisions", f"{req['id']}: pull request closed, build card kept open")
            return None
        return why
    return None if pr.get("state") == "OPEN" else NOT_OPEN.format(url=req["pr"], state=pr.get("state"))


def checks_path(req):
    from . import runs  # lazy: runs imports this module's neighbours

    return runs.run_dir(req["run_card"]) / "checks.json"


def checks_file(req):
    """The saved reading for this run, with any failed check name made safe to show. Kept beside the run and not on
    the request: states.read takes the request file's time as the run's last change."""
    from . import release  # lazy: release imports decisions

    try:
        got = json.loads(checks_path(req).read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(got, dict):
        return {}
    old = old_reading(got)
    failed = got.get("failed", old.get("failed"))
    if isinstance(failed, str):
        got.update(old, failed=release.check_name(failed))
        got["result"] = release.check_failure(got["failed"])
    return got


def checks_of(req):
    """{head, result, at} for the request's own head, or None: what status prints. Code reads verdict_of."""
    got = checks_file(req)
    if not req.get("head") or got.get("head") != req.get("head") or not got.get("result"):
        return None
    return {"head": got["head"], "result": got["result"], "at": got.get("at", 0)}


def verdict_of(req):
    """(verdict, failed) of the saved reading of the request's own head (reading): verdict green, wait or no
    (release.checks), and failed the name of the check that did not pass, or None (a merge state such as BEHIND is no
    failed check). (None, None) with no reading of that head."""
    got = checks_file(req)
    if not req.get("head") or got.get("head") != req.get("head"):
        return None, None
    return got.get("verdict"), got.get("failed")


NOT_YET = "don't merge yet"  # the advice shown for a saved merge whose checks did not pass


def held_off(req):
    """The words of the failed check that speaks against the request's saved advice to merge ("the check ci did not
    pass"), else None: other advice, no reading, checks that passed or still run, or only a merge state (verdict_of
    gives no failed check)."""
    if req.get("kind") != "build" or req.get("recommended") != "merge" or verdict_of(req)[1] is None:
        return None
    return (checks_of(req) or {}).get("result")


def advised(req):
    """The request as a person is shown it: while a check of it failed, it recommends no button and its text
    says not to merge yet (#437). A copy: the saved `recommended` and text stay, for withdrawable and for the day the
    checks pass. Every surface reads it: inbox.requests (both Homes). The line swapped is the
    exact one lead() made from advised_by; a request with no advised_by keeps its text."""
    why = held_off(req)
    if why is None:
        return req
    by = advised_by(req)
    old = f"**{lead('merge', by)}**" if by else None
    new = f"**Don't merge it yet:** {why}. {by} recommended merging it before that."
    return {**req, "recommended": None, "questions": [
        {**q, "text": q["text"].replace(old, new, 1) if old else q["text"]} for q in req.get("questions") or []]}


def lead(choice, by):
    """The line of a build request's text that says who recommends what (LEADS), made from advised_by."""
    return LEADS[choice].format(who=by)


def advised_by(req):
    """Who recommended the build request (recommend saves it), or None."""
    return req.get("advised_by")


STUCK_STATE = {"DIRTY": "it conflicts with {base}", "BEHIND": "it is behind {base}"}  # GitHub's merge states no wait clears


def unready(req, now=None, *, presence=None):
    """Why a tap on the request's acting choice cannot work now, as {"label": that choice, "why": one line, "stuck":
    True when a person or agent should intervene}, else None. Saved readings only: no call to GitHub. It names
    what decisions._merge refuses (MERGEABLE; for a Full access run also the checks verdict and an agent at work) and,
    for a Release request, what release.tested refuses (no passed CI run on its commit), so a
    surface draws that button disabled and inbox.answer refuses it with the same words."""
    now = time.time() if now is None else now
    actions = req.get("actions") or []
    rel = req.get("release") or {}
    if req.get("kind") == "question" and rel.get("ask") in ("release", "waiting"):
        from . import release  # lazy: release imports this module

        got = release.ci_of(req)
        if got is None or got["kind"] == "passed":  # no reading: the pass that made the request reads CI right after it (release.ci_read)
            return None
        limit = release.DEPLOY_WAIT if got["kind"] == "runs" else release.RUN_GRACE
        stuck = got["kind"] == "failed" or release.ci_since(got, now) <= now - limit
        return {"label": release.NOW, "why": got["why"], "stuck": stuck}
    if req.get("kind") != "build" or "merge" not in actions or (req.get("rule") or {}).get("state") == "wait":
        return None
    label = ((req.get("choices") or [[]])[0] + [None] * len(actions))[actions.index("merge")]
    run = req.get("run") or {}
    own, base = run.get("kind") == "full-access", run.get("base") or req.get("base") or "its base branch"

    def no(why, stuck):
        return {"label": label, "why": why, "stuck": stuck}

    if own:
        from . import track  # lazy: track imports this module lazily too

        if (presence or track.record_presence(req["run_card"])) != "available":
            return no(track.UNAVAILABLE, True)
        if track.busy(req["run_card"], now):
            return no("the agent works on it", False)
    got = checks_file(req)
    read = bool(req.get("head")) and got.get("head") == req.get("head") and bool(got.get("verdict"))
    state = got.get("state") if read else None
    if own and read and isinstance(got.get("failed"), str):
        return no(got["result"], True)
    if state in STUCK_STATE:
        return no(STUCK_STATE[state].format(base=base), True)
    if state == "BLOCKED":
        return (no("its checks still run", False) if got.get("waiting")
                else no("GitHub blocks the merge: a required check or review is missing", True))
    if state not in (None, "UNKNOWN", "DRAFT", *MERGEABLE):
        return no(f"GitHub's merge state is {state}", True)
    if own and not read:
        return no("its checks are not read yet", False)
    if own and got["verdict"] == "wait" and got.get("waiting") is False and state != "UNKNOWN":
        return no(f"GitHub's merge state is {state}", True)  # nothing runs and nothing failed (UNSTABLE): no wait clears it
    if own and got["verdict"] != "green":
        return no("its checks still run" if got["verdict"] == "wait" else got.get("result") or "its checks did not pass",
                  got["verdict"] == "no")
    return None


def unready_text(req, text, stop):
    """The question text a person is shown while the request is unready (stop: unready()'s answer)."""
    rel = req.get("release")
    if rel:
        ask, cannot = f"Release it to {rel.get('branch')} now?", f"It cannot be released yet: {stop['why']}."
        return text.replace(ask, cannot, 1) if ask in text else f"**{cannot}**\n\n{text}"
    name = progress.pr_name(req["pr"])
    if (req.get("run") or {}).get("kind") == "full-access":  # its text is one sentence (track.ask_merge): say the other one
        if stop["stuck"]:
            return f"The agent stopped, and {name} cannot merge: {stop['why']}. What should it do?"
        return f"{name} is not ready to merge: {stop['why']}."
    return f"**Not ready to merge:** {stop['why']}.\n\n{text}"


def presented(req, now=None, *, presence=None):
    """The request as every surface is shown it: advised(), the key `unready` (unready()'s answer), and, while it is
    unready, no recommended button and a first question text that says why. A copy: the saved request keeps its text."""
    out, stop = advised(req), unready(req, now, presence=presence)
    if not stop:
        return {**out, "unready": None}
    questions = [{**q, "text": unready_text(req, q["text"], stop)} if n == 0 else q
                 for n, q in enumerate(out.get("questions") or [])]
    return {**out, "unready": stop, "recommended": None, "questions": questions}


# -- the one-time steps: facts that older records kept only in words become fields. Issue #585 deletes them: carry_facts,
# old_request, old_move, old_reading, carry_facts_2, old_question, old_move_2, states.old_problem, pipeline.old_steps,
# pipeline.old_findings and pipeline.OLD_BY_ORCH ------------------------------------------------------------------

FACTS_CARRIED = "facts-carried"  # <data dir>/facts-carried: carry_facts() ran on every record
OLD_RESULTS = (("✅ Merged", "merged"), ("Merged PR", "merged"), ("⏳ Merge queued", "queued"))  # an outcome's first words
OLD_SENT = (DELIVERED, "↩️ Sent back\nYour feedback reached the builder; revisions are pending.", "✓ Feedback delivered · revision pending", "Sent ✓")  # delivered: now, before #58, before #48
OLD_ASKS = {"Root cause": "root-cause", "Pipeline": "pipeline", "Blocked": "blocked", "Build": "build"}  # header: ask
OLD_FAILED = ("the check ", " did not pass")  # release.checks' words for a check that failed


def carry_facts():
    """Once for a data dir: each fact that older records kept only in words is written as its field, so no reader looks
    at the words (docs/decisions/2026-12-13-facts-in-fields.md). This and old_request, old_move and old_reading are the
    only code that reads those words; issue #585 deletes them once the marker is on every machine that runs muster.

    A key is written only into a record that lacks it: a key that is there, also as null, is newer than the words.
    Requests (decisions/ and decisions/archive/): result, ask, handed_up and advised_by (old_request). Each run's
    checks.json: verdict and failed (old_reading). Each run's steps record (run.json "pipeline_state"): asking.ask from
    asking.header; and a move that was cut off (run.json "state", next): the requests it still has to make or end
    (old_move). The marker is written only when every record that can be read was done: an OSError, or a run whose
    lock is busy, leaves none, and the next flush tries again. A file that does not parse is logged and skipped and
    holds nothing: save_json writes whole or not at all, so it never gets better, and read_all skips it too."""
    from . import runs  # lazy: runs imports events, which imports this module

    marker = config.data_dir() / FACTS_CARRIED
    if marker.exists():
        return
    done = True
    for path in [*sorted(root().glob("*.json")), *sorted((root() / "archive").glob("*.json"))]:
        try:
            with locked(path.stem):
                req = load(path.stem)
                more = old_request(req)
                if more:
                    save({**req, **more})
        except (ValueError, KeyError, TypeError, AttributeError) as caught:  # it does not parse, or is no request: skipped for good
            core.log("decisions", f"carry_facts: {path.name}: {caught}")
        except OSError as caught:
            core.log("decisions", f"carry_facts: {path.name}: {caught}")
            done = False
    folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir()) if runs.runs_dir().is_dir() else []
    for folder in folders:
        try:
            reading_path = folder / "checks.json"
            if reading_path.is_file():
                try:
                    got = json.loads(reading_path.read_text())
                    more = old_reading(got)
                except (ValueError, TypeError, AttributeError) as caught:  # it does not parse: skipped for good
                    core.log("decisions", f"carry_facts: {folder.name}/checks.json: {caught}")
                    more = None
                if more:  # no lock, as reading() takes none: a reading saved meanwhile is read again in CHECKS_OLD
                    core.save_json(reading_path, {**got, **more})
            if (folder / "run.json").is_file():
                with states.lock(folder.name):
                    steps = runs.load(folder.name).get("pipeline_state")
                    asking = steps.get("asking") if isinstance(steps, dict) else None
                    ask = OLD_ASKS.get(asking.get("header")) if isinstance(asking, dict) and "ask" not in asking else None
                    if ask:
                        runs.save_steps(folder.name, {**steps, "asking": {**asking, "ask": ask}})
                    pending = old_move((states.stored(folder.name) or {}).get("next"))
                    if pending:
                        states.write_state(folder.name, next=pending)
        except (ValueError, TypeError, AttributeError) as caught:  # a run.json that does not parse: skipped for good
            core.log("decisions", f"carry_facts: {folder.name}: {caught}")
        except (OSError, launcher.LaunchFailure) as caught:
            core.log("decisions", f"carry_facts: {folder.name}: {caught}")
            done = False
    if done:
        marker.write_text("")


def old_request(req):
    """The fields an older request kept only in words, for each key it lacks (carry_facts): result from an outcome's
    first words, ask from a question's header, handed_up from the first line the run's orchestrator put above it, and
    advised_by from the lead line of a build request that recommends a merge."""
    out, outcome = {}, req.get("outcome") or ""
    first = (req.get("questions") or [{}])[0]
    if "result" not in req and req.get("status") == "done":
        got = "delivered" if outcome in OLD_SENT else next((r for words, r in OLD_RESULTS if outcome.startswith(words)), None)
        if got:
            out["result"] = got
    if "ask" not in req and (req.get("held") or req.get("kind") == "build") and first.get("header") in OLD_ASKS:
        out["ask"] = OLD_ASKS[first["header"]]
    line = (first.get("text") or "").split("\n", 1)[0]
    if "handed_up" not in req and req.get("held") and line.startswith(orchestrator.HANDED_UP):
        out["handed_up"] = line[len(orchestrator.HANDED_UP):]
    if "advised_by" not in req and req.get("kind") == "build" and req.get("recommended") == "merge":
        found = re.search(re.escape(f"**{LEADS['merge']}**").replace(re.escape("{who}"), "(.+?)"), first.get("text") or "")
        if found:  # the pattern advised() ran over this text before advised_by was saved
            out["advised_by"] = found[1]
    return out


def old_move(pending):
    """A saved move (run.json "state", next) whose args make or end a request with no fields (carry_facts), with those
    fields added, because finish() runs the args as they were saved. None when there is none, or it lacks nothing."""
    args = (pending or {}).get("args") or {}
    more = dict(args)
    if args.get("request"):
        more["request"] = {**args["request"], **old_request(args["request"])}
    if args.get("end"):
        more["end"] = [[rid, froms, to, {**fields, **old_request({**fields, "status": to})}]
                       for rid, froms, to, fields in args["end"]]
    return None if more == args else {**pending, "args": more}


def old_reading(got):
    """verdict and failed of an older checks reading, from the words of its result, for each key it lacks (carry_facts).
    A file with no result (only a failed try) gets none."""
    result, out = got.get("result"), {}
    if not isinstance(result, str):
        return out
    if "verdict" not in got:
        out["verdict"] = {"passed": "green", "running": "wait"}.get(result, "no")
    if "failed" not in got:
        named = result.startswith(OLD_FAILED[0]) and result.endswith(OLD_FAILED[1])
        out["failed"] = result[len(OLD_FAILED[0]):-len(OLD_FAILED[1])] if named else None
    return out


FACTS_CARRIED_2 = "facts-carried-2"  # <data dir>/facts-carried-2: carry_facts_2() ran on every record


def carry_facts_2():
    """Once for a data dir, apart from carry_facts and its marker, which machines already have (pull request 2 of
    docs/decisions/2026-12-13-facts-in-fields.md): the facts of problem rows, held questions, steps records and
    findings that older records kept only in words are written as fields. This, old_question, old_move_2,
    states.old_problem, pipeline.old_steps and pipeline.old_findings are the only code that reads those words.

    The rules of carry_facts: a key is written only into a record that lacks it; the marker is written only when every
    record that can be read was done (an OSError or a busy run lock leaves none, and the next flush tries again); a
    file that does not parse is logged and skipped, holds nothing, and stops no other file. Requests (decisions/ and
    decisions/archive/): a held question's again (old_question). In each run's folder: the problem rows of
    problems.json and run.json, key and what (states.old_problem); run.json's steps record ("pipeline_state"), note_by
    and choice (pipeline.old_steps); a move that was cut off (run.json "state", next), the patch of the steps record
    and the request its args hold (old_move_2); findings.jsonl, each finding's lens (pipeline.old_findings)."""
    from . import pipeline, runs  # lazy: runs imports events, which imports this module; pipeline imports this one

    marker = config.data_dir() / FACTS_CARRIED_2
    if marker.exists():
        return
    done = True
    for path in [*sorted(root().glob("*.json")), *sorted((root() / "archive").glob("*.json"))]:
        try:
            with locked(path.stem):
                req = load(path.stem)
                more = old_question(req)
                if more:
                    save({**req, **more})
        except (ValueError, KeyError, TypeError, AttributeError) as caught:  # it does not parse, or is no request: skipped for good
            core.log("decisions", f"carry_facts_2: {path.name}: {caught}")
        except OSError as caught:
            core.log("decisions", f"carry_facts_2: {path.name}: {caught}")
            done = False
    folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir()) if runs.runs_dir().is_dir() else []
    for folder in folders:
        card = folder.name
        extra, found = states.extra_path(card), folder / "findings.jsonl"
        for name in ("problems.json", "run.json", "findings.jsonl"):
            try:
                if name == "problems.json" and extra.is_file():
                    with states.lock(card):
                        got = json.loads(extra.read_text())
                        rows = got.get("problems") or []
                        more = [{**p, **states.old_problem(p)} if isinstance(p, dict) else p for p in rows]
                        if more != rows:
                            core.save_json(extra, {**got, "problems": more})
                elif name == "run.json" and (folder / name).is_file():
                    with states.lock(card):
                        run = runs.load(card)
                        rows = run.get("problems") or []
                        more = [{**p, **states.old_problem(p)} if isinstance(p, dict) else p for p in rows]
                        if more != rows:
                            states.save_record(card, "problems", more)
                        steps = run.get("pipeline_state") if isinstance(run.get("pipeline_state"), dict) else {}
                        # the move before the record it patches: old_steps reads in the record whose a note with no
                        # mark is, and a crash between the two writes must not change what it reads there
                        pending = old_move_2((states.stored(card) or {}).get("next"), run, steps)
                        if pending:
                            states.write_state(card, next=pending)
                        if steps and pipeline.old_steps(steps, run):
                            runs.save_steps(card, {**steps, **pipeline.old_steps(steps, run)})
                elif name == "findings.jsonl" and found.is_file():
                    with states.lock(card):  # keep() appends to it under this lock
                        text = pipeline.old_findings(found.read_text())
                        if text is not None:
                            core.save_text(found, text)  # whole or not at all
            except (ValueError, TypeError, AttributeError) as caught:  # it does not parse: skipped for good
                core.log("decisions", f"carry_facts_2: {card}/{name}: {caught}")
            except (OSError, launcher.LaunchFailure) as caught:
                core.log("decisions", f"carry_facts_2: {card}/{name}: {caught}")
                done = False
    if done:
        marker.write_text("")


def old_question(req):
    """again of an older question whose own_pick holds orchestrator.AGAIN, the advice muster gave once the step had
    failed after its one fresh try, for each question that lacks it (carry_facts_2). {} when none lacks it."""
    questions = req.get("questions") or []
    if not isinstance(questions, list):  # another shape: left as it is
        return {}
    more = [{**q, "again": True} if isinstance(q, dict) and "again" not in q
            and orchestrator.AGAIN in (q.get("own_pick") or "") else q for q in questions]
    return {"questions": more} if more != questions else {}


def old_move_2(pending, run, steps):
    """A saved move (run.json "state", next) whose args make a question with no again (old_question) or patch the steps
    record with a note or a decision that has no note_by or choice (pipeline.old_steps; steps: the record it patches),
    with those added, because finish() runs the args as they were saved (carry_facts_2). None when there is none, or it
    lacks nothing."""
    from . import pipeline  # lazy: pipeline imports this module

    args = (pending or {}).get("args") or {}
    more = dict(args)
    if isinstance(args.get("request"), dict):
        more["request"] = {**args["request"], **old_question(args["request"])}
    if isinstance(args.get("patch"), dict):
        more["patch"] = {**args["patch"], **pipeline.old_steps(args["patch"], run, steps)}
    return None if more == args else {**pending, "args": more}


def reading(req, pr, now=None):
    """Save what GitHub says of the request's head's checks now. pr is one read of the pull request with headRefOid
    and CHECK_FIELDS in it. The saved reading, or None when the pull request is at another head (nothing saved)."""
    from . import release  # lazy: release imports decisions

    if req.get("kind") != "build" or not req.get("head") or pr.get("headRefOid") != req.get("head"):
        return None
    now = int(time.time() if now is None else now)
    verdict, why = release.checks(pr)
    waiting, failed = release.rollup(pr)
    got = {"head": req["head"], "result": {"green": "passed", "wait": "running"}.get(verdict, why), "verdict": verdict,
           "failed": failed[0] if failed else None, "at": now, "tried": now,
           "state": pr.get("mergeStateStatus"), "waiting": bool(waiting)}
    core.save_json(checks_path(req), got)
    return checks_of(req)


def checks_due(req, saved, now):
    """Whether this head can read its checks again, from the saved reading and last attempt."""
    if not req.get("head"):
        return False
    if saved.get("head") != req["head"]:
        return True
    at, tried = saved.get("at", 0), saved.get("tried", 0)
    if tried > at or not saved.get("result"):
        return now - tried >= CHECKS_OLD
    saved = {**saved, **old_reading(saved)}
    verdict, state, waiting = saved.get("verdict"), saved.get("state"), saved.get("waiting")
    if (saved.get("failed") or verdict == "no"
            or state not in (None, "UNKNOWN", "DRAFT", "BLOCKED", *MERGEABLE)
            or (state == "BLOCKED" and not waiting)
            or (verdict == "wait" and waiting is False and state != "UNKNOWN")):
        return now - at >= CHECKS_STUCK
    return now - at >= (CHECKS_SOON if verdict == "wait" or waiting else CHECKS_OLD)


def save_check_try(req, now):
    """Keep the old result for this head and note the failed try."""
    saved = checks_file(req)
    if max(saved.get("at", 0), saved.get("tried", 0)) > now:
        return  # another read finished while this one was waiting
    if saved.get("head") != req["head"]:
        saved = {"head": req["head"]}
    try:
        core.save_json(checks_path(req), {**saved, "tried": int(now)})
    except OSError as caught:
        core.log("decisions", f"{req.get('id')}: checks try not saved: {caught}")


def read_checks(req, now=None):
    """(reading, asked). Read from GitHub when due. The reading is the new one, the old one on a failed read, or None.
    A failed read is not tried again for CHECKS_OLD. asked: GitHub was asked."""
    now = time.time() if now is None else now
    have = checks_of(req)
    if not ASK_GITHUB or req.get("kind") != "build" or not req.get("pr") or not checks_due(req, checks_file(req), now):
        return have, False
    try:
        got = reading(req, view(req["pr"], f"headRefOid,{CHECK_FIELDS}", None, CHECKS_WAIT), now)
        if got:
            return got, True
    except (OSError, ValueError, KeyError, TypeError, AttributeError, core.CommandError) as caught:
        core.log("decisions", f"{req.get('id')}: checks unreadable: {caught}")
    save_check_try(req, now)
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
    return progress.short(run.get("title") or "", run.get("repo") or "") or run.get("branch") or run.get("card")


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
    What each button does is the request's `hints`."""
    if not feedback:
        return f"**{head}**\n**{lead}**\n\n{reason}"
    if sending:  # "Ella recommends sending it back with this feedback:"
        said = f"**{lead[:-1]} with {'this' if what == 'feedback' else 'these'} {what}:**"
    else:
        said = f"**{lead}**\n\n**The {what} a send-back would send:**"
    return f"**{head}**\n{said}\n{quote(feedback)}\n\n**Why**\n{reason}"


def recommend(args):
    """`muster recommend`: print the id of the open `build` request, or the refusal on stderr and 1."""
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
                             "recommend on the review for the agent's new head")
        _, why = refusal(run, args.pr, view(args.pr, PR_FIELDS), args.head, draft_ok=bool(skipped))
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
        if last_step_only(args.run_card):  # its pull request may be ready, and the record removed the plan file
            line = (f"Skipped by {skipper(args.run_card)}: the last step, which did not finish. Look at the pull request "
                    "before you merge: it may be a draft or ready.")
        else:
            line = (f"Skipped by {skipper(args.run_card)}: {skipped}. The pull request is a draft, and its plan file is "
                    "still on the branch.")
        shown = f"{line}\n\n{shown}"
    by = who()
    text = card(f"🟡 {pr} · {short(run)}", lead(args.choice, by), feedback, shown,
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
                 delivery_target=bind_delivery(args.run_card),
                 choices=[[labels[a] for a in order]], recommended=args.choice, advised_by=by,
                 hints=[f"• {labels[a]}: {hints[a]}" for a in order],
                 **asked("build", text, [{"label": labels[a], "description": ""} for a in order]),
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


FEEDBACK_MAX = 1500  # characters: Send back's text leads the message, so the human sees all of it before a tap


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
BUSY_RUN = "busy: the run's lock is held"  # the words of rereview's busy why; code "busy" is the fact
REREVIEWS = ("busy", "wait")  # rereview's codes: busy, the next pass looks again; wait, nothing to review yet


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
    run with no move, as before stored states: a run another step owns (piped), or one whose stored state is
    another (states.check tells differs when the records do not fit it). True when this call ended the request."""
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
    """True while the run's pipeline is at its deciding-merge step: pipeline.build_finish makes the run's move out of merging, so a
    merge's request ends with no move of its own."""
    from . import pipeline  # pipeline imports decisions

    try:
        return pipeline.exists(card) and pipeline.load(card).get("step") == "deciding-merge"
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
    from . import stopping

    try:
        _execute(rid, boot)
    except stopping.Cancelled:
        return
    except launcher.LaunchFailure as caught:
        core.log("decisions", f"execute {rid}: {caught}")
        req = load(rid)
        if req["status"] == "executing" and (req.get("intent") or {}).get("action") == "merge":
            unconfirmed(req)  # it may have merged: release.merges reads it back on its next pass, this boot alive or not
    except Exception as caught:  # noqa: BLE001 - a worker error must end the request, not vanish
        core.log("decisions", f"execute {rid}: {caught!r}")
        req = load(rid)
        if req["status"] == "executing" and (req.get("intent") or {}).get("action") == "merge":
            unconfirmed(req)
        elif req["status"] in ("answered", "executing") and req["kind"] == "build" and (req.get("answer") or {}).get("action") == "merge" and (req.get("answer") or {}).get("by") in BY_ITSELF:
            handed_back(req, caught)
        elif req["kind"] == "feedback":
            if req["status"] == "executing":
                end_delivery(req, "uncertain", "Delivery could not be confirmed")
            elif req["status"] == "answered":
                end_delivery(req, "failed", redact(str(caught)))
        else:
            fail(rid, caught)


def recover(req):
    """Settle a request left `executing` by an earlier boot by reading the world back; never repeats an effect."""
    if req["kind"] == "stop":
        return
    try:
        with run_lock(req["run_card"]):
            if not states.held(req["run_card"]):
                _recover(req)
    except launcher.LaunchFailure as caught:  # the run's lock stayed busy: the next pass recovers it
        core.log("decisions", f"recover {req['id']}: {caught}")
    except Exception as caught:  # noqa: BLE001
        core.log("decisions", f"recover {req['id']}: {caught!r}")
        if req["kind"] == "feedback":
            end_delivery(req, "uncertain", "Delivery could not be confirmed")
        elif (req.get("intent") or {}).get("action") == "merge":
            unconfirmed(req)
        elif (req["kind"] == "build" and (req.get("answer") or {}).get("action") == "merge"
              and (req.get("answer") or {}).get("by") in BY_ITSELF):
            handed_back(req, caught)
        else:
            fail(req["id"], f"interrupted; {caught}")


def amend(base, text):
    """The feedback after the human's typed words: appended, or replacing it all after `replace:`."""
    text = redact(text.strip())
    if text.lower().startswith("replace:"):
        if not text[8:].strip():
            raise ValueError("replace: needs the new feedback after it")
        return text[8:].strip()
    return f"{base}\n\n{EXTRA}\n{text}" if base else text


def make_feedback(req, text, **extra):
    """The confirmation of a send-back: the whole text it authorizes, shown once, word for word."""
    shown = (f"**Send this to the agent? · {progress.pr_name(req['pr'])} · {short(req['run'])}**\n\n{text}\n\n"
             "Typed words are added to it; start with replace: to send only yours.")
    target = req.get("delivery_target") if req.get("kind") == "build" else bind_delivery(req["run_card"])
    delivery = feedback_delivery({**req, "feedback": text}, target)
    return create("feedback", req["run_card"], run=req["run"], head=req["head"], base=req["base"], pr=req["pr"],
                  review=req.get("review"), cycle=req["cycle"], feedback=text, wait=req.get("wait"), proposal=None, delivery_binding=delivery,
                  actions=["send", "cancel"], choices=[[SEND, DONT]],
                  questions=[{"text": shown, "header": "Feedback", "multi": False,
                              "options": [{"label": SEND, "description": ""}, {"label": DONT, "description": ""}]}],
                  **extra)


def _execute(rid, boot):
    req = load(rid)
    from . import stopping

    if req["status"] != "answered" or req["kind"] == "stop" or states.held(req["run_card"]):
        return
    answer = req.get("answer") or {}
    action, text = answer.get("action"), answer.get("text")
    cancels = req["kind"] != "build" and text is None and action == "cancel"
    if req["kind"] == "feedback" and not cancels:
        _send(req, boot)
        return
    stopping.check(req["run_card"])
    if not cancels and states.standing(req["run_card"]) == "gone":  # the human archived the run: nothing here is undone by a tap
        fail(rid, "refused: the run was archived; nothing was merged or sent")
        return
    if req["kind"] == "build":
        if text is None and action == "nothing":
            tapped(req, "done", {"outcome": "⏸ Left open\nNothing was merged; the pull request stays open on GitHub."},
                   "finished", ("recommended",))
        elif text is not None or action == "send-back":
            req, ok = transition(rid, ("answered",), "executing", executing_boot=boot,
                                 intent={"action": "send-back", "head": req["head"]})
            if ok:
                with run_lock(req["run_card"]):
                    _feedback_from_build(req, boot)
        elif action == "merge":
            _merge(req, boot)
        else:
            fail(rid, f"unknown action {action!r}")
    elif cancels:
        transition(rid, ("answered",), "done", outcome="Not sent\nYou chose not to send it; Muster sent nothing.")


def _feedback_from_build(req, boot=""):
    """The send-back of a build request: the feedback its card showed (with any typed words), sent at once through a
    feedback request (`_send` checks delivery evidence). The card ends with that send's outcome.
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
            code, why = refusal(req["run"], req["pr"], view(req["pr"], PR_FIELDS), req["head"])
        except (OSError, ValueError, core.CommandError) as caught:
            fresh(req)  # unchanged as far as anyone knows: the human may tap again once GitHub answers
            fail(req["id"], f"GitHub could not confirm the pull request ({caught}). Nothing was sent; a fresh card "
                            "follows below to try again")
            return
        if closed(req, code) and (states.stored(req["run_card"]) or {}).get("name") == "recommended":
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
    fb, result = made[0], None
    if fb["status"] == "done":  # the build request says delivered only when its send did
        outcome, result = fb.get("outcome") or "", result_of(fb)
    elif fb["status"] in TERMINAL:
        outcome = f"⚠️ Needs attention\n{fb.get('outcome')}"
    else:
        return
    settled(req, ("executing",), "done", {**ended_as(result, outcome), "resolved": text}, "finished", ("recommended",))


def closed(req, code):
    """True when a refusal's code says the run's pull request is closed and the run has a stored state: the human's decision
    (closed: A) keeps its build card, and a tap meanwhile is refused with a fresh card."""
    return code == "closed" and (states.stored(req["run_card"]) or {}).get("name") is not None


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
    and the pipeline's deciding-merge step does not own the move."""
    return (req.get("intent") or {}).get("action") == "merge" and merging(req["run_card"]) == ("merging",) and (
        states.stored(req["run_card"]) or {}).get("name") == "merging"


def merging(card):
    """The stored states a merge's end moves from: none while the pipeline's deciding-merge step owns its moves (piped)."""
    return () if piped(card) else ("merging",)


def _merge(req, boot):
    from . import stopping

    card = req["run_card"]
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(run_lock(card, TAP_WAIT))
        except launcher.LaunchFailure:
            stopping.check(card)
            if states.held(card):
                return
            if fail(req["id"], BUSY_TAP)[1]:
                fresh(req)
            return
        _merge_locked(req, boot)


def _merge_locked(req, boot):
    from . import stopping

    stopping.check(req["run_card"])
    if states.held(req["run_card"]):
        return
    rid, head = req["id"], req["head"]
    if not tapped(req, "executing", {"executing_boot": boot, "intent": {"action": "merge", "head": head}}, "merging",
                  () if piped(req["run_card"]) else ("recommended",)):
        return
    req = load(rid)
    by = (req.get("answer") or {}).get("by")
    by_rule = by in BY_ITSELF

    # code: refusal's, given only with refusal's own sentence
    def stop(why, refused=False, code=None):  # nobody saw a request the rule answered: its failure comes back as a fresh card
        shut = closed(req, code)
        if shut:
            why = f"{why}: reopen the pull request or archive the run"
        if by_rule or refused or shut:  # GitHub refusing a tap, its answer unread, or a run's own pull request closed outside muster (closed: A): merging -> recommended. A Full access run (no stored state) whose pull request is dead (not open, moved, draft) gets no card
            handed_back(req, why, "Not merged by itself" if by_rule else "Not merged")
        else:  # a tap the refusal check stopped: merging > finished
            not_merged(req, why)
            from . import track  # lazy: track imports decisions lazily too

            track.reread(req["run_card"])  # its saved reading is of a pull request that is gone: read GitHub again

    env = human_gh_env()
    fields = ("state,headRefOid,headRefName,baseRefName,isDraft,isCrossRepository,mergeStateStatus,"
              "autoMergeRequest")
    try:
        run = run_of(req["run_card"])
        own = run["kind"] == "full-access"
        if own:
            fields += ",statusCheckRollup"  # every re-read below judges checks too
        pr = view(req["pr"], fields, env)
    except (OSError, ValueError, KeyError, core.CommandError) as caught:
        stop(caught, refused=True)  # the answer could not be read
        return
    draft_ok = bool(skipped_pipeline(req["run_card"]))
    code, why = refusal(run, req["pr"], pr, head, draft_ok=draft_ok)  # before anything is changed: still the run's own?
    if not why and draft_ok and pr.get("isDraft"):  # a pipeline with skipped work left its pull request a draft
        from . import publish, runs

        stopping.check(req["run_card"])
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
        code, why = refusal(run, req["pr"], pr, head)  # a fresh read: still ours, and no longer a draft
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
        code, why = refusal(run, req["pr"], pr, head)  # a fresh read: still the run's own?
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
        stop(why, code=code)
        return
    if own:  # a Full access run merges only on passed checks
        from . import track  # lazy: track imports this module lazily too

        if track.busy(req["run_card"], time.time()):
            stop("the agent works on it", refused=True)
            return
        got = reading(req, pr)
        verdict = verdict_of(req)[0] if got else None
        if verdict != "green":
            stop("checks running" if verdict == "wait" else got and got["result"] or "the checks were not read yet",
                 refused=True)
            return
    if own and track.record_presence(req["run_card"]) != "available":
        stop(track.UNAVAILABLE, refused=True)
        return
    stopping.check(req["run_card"])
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
                transition(rid, ("executing",), "done", **ended_as("merged", f"Merged {progress.pr_name(req['pr'])}"))
                from . import track  # lazy: track imports decisions lazily too

                track.reread(req["run_card"])  # the next sweep reads the merge, and its release is followed at once
                return
            settled(req, ("executing",), "done", ended_as("merged", merged(req, *activate(req, head, run["repo"]), head)),
                    "merged", merging(req["run_card"]))
            if draft_ok:
                complete_skipped(req)
            return
    if not read:  # it may have merged: unread is not "not merged". The pass reads it back (unconfirmed)
        unconfirmed(req)
    elif error:
        stop(error, refused=True)
    elif state.get("state") == "OPEN" and state.get("autoMergeRequest"):
        transition(rid, ("executing",), "done", **ended_as("queued"))
    else:
        stop(f"Merge not confirmed: GitHub reads {state.get('state') or 'unknown'}. Check the PR before tapping again",
             refused=True)


QUEUED = "⏳ Merge queued\nGitHub merges it once its checks pass; not merged yet."
MERGED_OUTSIDE = "✅ Merged outside muster\n{url} was merged on GitHub, not by muster."  # effects.note_merged's words


def complete_skipped(req):
    """A merged pipeline with skipped work: the run still stands blocked on its draft, so complete it as a normal run is:
    its block is cleared and its wait closed, for cleanup."""
    from . import adhoc, runs

    try:
        adhoc.complete(runs.load(req["run_card"]), {"url": req["pr"], "state": "MERGED"})
        states.worked(req["run_card"], "complete after merge")  # a failing row of an earlier try goes
    except (OSError, ValueError, core.CommandError, core.LaunchError) as caught:
        core.log("decisions", f"{req['id']}: merged, but the run was not completed: {caught}")
        states.failed(req["run_card"], "complete after merge", caught,
                      "the pull request is merged; look at the run, then archive it", tries=1)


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
        "actions", "choices", "ask", "questions", "recommended", "advised_by", "hints", "release", "delivery_target") if k in req}
    dropped = None
    if "send-back" in fields.get("actions", []) and skipped_pipeline(req["run_card"]):  # no agent is left to take it
        i = dropped = fields["actions"].index("send-back")
        n = len(fields["actions"])
        for key in ("actions", "hints"):
            if len(fields.get(key, [])) == n:
                fields[key] = fields[key][:i] + fields[key][i + 1:]
        if fields.get("choices"):
            fields["choices"] = [c[:i] + c[i + 1:] for c in fields["choices"]]
        if fields.get("recommended") == "send-back":
            fields["recommended"] = fields["actions"][0]
    by = (req.get("answer") or {}).get("by")
    rule = ({"state": "wait", "why": waits, **({"by": by} if by == "orchestrator" else {})} if waits else
            {"state": "ask", "why": why} if why else None)
    if fields.get("questions"):
        fields["questions"] = reruled(req, rule)
        if dropped is not None:  # questions keeps its own copy of the options, in the order of choices
            fields["questions"] = [{**q, "options": q["options"][:dropped] + q["options"][dropped + 1:]}
                                   for q in fields["questions"]]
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


def merged(req, kind, text, head, *, recovered=False):
    """The Merge tap's outcome: merged at `head` (GitHub's read-back), and what is known about activation (`activate`'s
    kind and text for that head). A merge proves only the merge, so it never says the change is live, nor that it is
    not; and "as reviewed" only when GitHub merged the reviewed commit."""
    after = {"steps": "Activation not verified: its steps and check are in its activation row under blocked.",
             "unknown": "Activation unknown: no reviewed handoff matches this merge; see its activation row under blocked.",
             "none": f"Nothing to activate: {text}.",
             "pending": f"Activation not verified: Muster could not record the activation yet; cleanup tries again "
                        f"when it closes the run. Steps: the pull request's Activation section, {text}"}[kind]
    how = ("as reviewed" if head == req["head"] else "but GitHub did not say which commit merged" if not head else
           "but not the reviewed commit: GitHub reports another head was merged")
    by = (req.get("answer") or {}).get("by") if not recovered and head and head == req["head"] else None
    lead = {"rule": f"✅ Merged by itself\nThe reviewer found nothing to fix, checks passed, {who()} recommended "
                    "merging and the change stays inside the listed paths. ",
            "orchestrator": "✅ Merged by itself\nThe run's orchestrator chose to merge it, the reviewer found "
                            "nothing to fix and checks passed. "}.get(by, "✅ Merged\n")
    return f"{lead}Merged into {req['base']}, {how}. {after}"


# -- the activation handoff: what is left after a merge, one activation record per merged head -----------------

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


def activation_reason(act):
    """What a person reads for an activation that is not verified: the handoff, with the pull request's link on its own
    line after the first line when the handoff has steps (run.json "activation")."""
    text, url = act.get("text") or "", act.get("url")
    return text.replace("\n", f"\n{url}\n", 1) if act.get("kind") == "steps" and url else text


def record_activation(run_card, kind, text, url, head, title):
    """run.json "activation": the handoff of the merge at head. Safe to repeat: the same kind for the same head keeps the
    record, and what `muster activated` wrote for that head stays also when the repeat reads another kind. Nothing for a
    card with no run.json."""
    from . import runs

    if not (runs.run_dir(run_card) / "run.json").is_file():
        return
    with states.lock(run_card, TAP_WAIT):  # states.keep takes it again: it is re-entrant
        old = runs.load(run_card).get("activation") or {}
        if old.get("head") != head or old.get("kind") != kind and "verified" not in old:
            states.keep(run_card, "activation", {"kind": kind, "text": text, "url": url, "head": head, "title": title,
                                                 "at": time.time()})


def handoff(run_card, repo, number, head):
    """Every merge Muster learns of (the Merge tap, its recovery, cleanup.resolve): record the handoff of that head in
    run.json "activation" (inbox.blocked lists it until it is verified) and its kind in the activity file, for the status
    line. Safe to repeat, from either process. Returns the kind."""
    kind, text, url = activation_for(run_card, repo, number, head)
    builds = for_run_card(run_card, "build")
    run = next((r["run"] for r in builds if r.get("run")), None) or {"title": "", "repo": repo, "card": run_card}
    title = f"Activate · {short(run)} ({progress.pr_name(url)})"
    record_activation(run_card, kind, text, url, head, title)
    progress.touch(run_card, "activation", kind)
    return kind


def activated(args):
    """`muster activated <run> --evidence FILE [--unverified]`: record that the merged change of this run is active, with
    the evidence (the command of the live check and its output), or with --unverified that the human reported it done
    and why it could not be checked. The row under blocked ends. 0, or the refusal on stderr: 2 for a bad
    call, 1 for a run with nothing to activate or a busy run."""
    from . import runs

    def refuse(message, code):
        print(f"muster activated: {message}", file=sys.stderr)
        return code

    if os.environ.get("MUSTER_PANE"):
        return refuse("an agent pane cannot record an activation", 2)
    try:
        evidence = read_text(args.evidence, "evidence")
    except (OSError, ValueError) as error:
        return refuse(error, 2)
    if not (runs.run_dir(args.card) / "run.json").is_file():  # before the lock: the lock would make the folder
        return refuse(f"{args.card}: no run record; give the run's id (the run_card of the row)", 1)
    try:
        with states.lock(args.card, TAP_WAIT):
            act = runs.load(args.card).get("activation") or {}
            if act.get("kind") not in ("steps", "unknown"):
                return refuse(f"{args.card}: no activation waits for this run", 1)
            if args.unverified and act.get("verified") is True:  # Home's Done after the coordinator's check: keep the check
                return refuse(f"{args.card}: its activation is already verified; a report does not replace the check", 1)
            states.keep(args.card, "activation", {**act, "verified": not args.unverified, "evidence": evidence,
                                                  "verified_at": time.time()})
    except (OSError, ValueError, AttributeError):  # AttributeError: JSON that is no object
        return refuse(f"{args.card}: its run record cannot be read", 1)
    except launcher.LaunchFailure:
        return refuse(f"{args.card}: a launch, a recover or a flush holds the run; try again", 1)
    print(json.dumps({"card": args.card, "activation": "reported" if args.unverified else "verified"}))
    return 0


def activate(req, head, repo=None):
    """The handoff for the merge a Merge tap made, at the `head` GitHub reports merged (not necessarily the reviewed
    one): (kind, text) for `merged`. Never raises: the pull request merged, so a failure here is logged and `pending`,
    and cleanup.resolve records it on its next pass."""
    try:
        if not head:  # nothing to match a handoff to; cleanup.resolve reads the merged head and records it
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
    tail = "\n\n" + config.prompt("build-revision-ad-hoc")
    return config.prompt("build-revision", request=req.get("origin") or req["id"], cycle=req["cycle"],
                         feedback=json.dumps(text + tail, ensure_ascii=True))


FRESH_DELIVERY = "Open the original session and obtain a fresh request for the current revision."
INSPECT_DELIVERY = "Inspect the original session before sending anything again."


def delivery_record(card, target=None, *, drain=True, presence=None):
    """The exact tracked Full access session or the original role launch and its first prompt."""
    from . import runs, stopping, track

    run = run_of(card)
    if run["kind"] != "full-access":
        launch = runs.load(card)["launch"]
        if drain and events.drain(run["evidence_dir"]) is False:
            raise core.CommandError("The role's session evidence is still being read.")
        session = launcher.first_prompt_session(run["evidence_dir"], launch)
        return launch, launch.get("identity"), session
    if (presence or track.record_presence(card)) != "available":
        raise core.CommandError(track.UNAVAILABLE)
    if why := track.branch_refusal(run):
        raise core.CommandError(why)
    found = []
    for entry in track.delivery_sessions(card):
        address = entry["address"]
        if target and (address.get("pane"), address.get("multiplexer")) != (target["pane"], target["multiplexer"]):
            continue
        mux = multiplexers.get(address["multiplexer"])
        agent = mux.agent(address["pane"])
        if not agent or not agent.get("name") or agent.get("agent") != entry.get("agent"):
            continue
        rec = {**address, "kind": entry["agent"], "name": agent["name"], "path": run["worktree"]}
        identity = stopping.session_identity(rec)
        if identity and (identity.get("session") == entry["session"] or (
            entry.get("pid") and entry.get("started") and entry["pid"] == identity.get("pid")
            and entry["started"] == identity.get("started") and track.alive(entry["pid"], entry["started"])
        )):
            found.append((rec, identity, entry["session"]))
    return found[0] if len(found) == 1 else ({}, None, None)


def delivery_target(rec, identity, session):
    return {"session": session, "incarnation": identity, "pane": rec.get("pane"),
            "multiplexer": rec.get("multiplexer"), "agent_kind": core.kind_of(rec) if rec else None}


def bind_delivery(card):
    try:
        return delivery_target(*delivery_record(card))
    except (OSError, TypeError, ValueError, KeyError, core.CommandError):
        return delivery_target({}, None, None)


def text_sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def feedback_delivery(req, target=None):
    return {"phase": "waiting", "target": target or delivery_target({}, None, None),
            "revision": {"kind": "feedback", "pr": req.get("pr"), "head": req.get("head"),
                         "text_sha": text_sha(req.get("feedback") or "")},
            "prompt_sha": None, "attempt_at": None, "reason": "Answer waiting for delivery", "action": ""}


LEGACY_DESIGN = "The original design approval hook cannot be verified."


def design_bound(req):
    return req.get("kind") == "design" or req.get("proposal") is not None


def freeze_answer(req):
    if req["kind"] == "feedback":
        freeze_feedback(req)
    elif (binding := req.get("hook_binding")) is not None:
        req["delivery"] = binding
    elif design_bound(req):
        # f6a0ddbe removed the original design producer. Its surviving answers have no native owner.
        req.update(status="failed", outcome=LEGACY_DESIGN, delivery=delivery_outcome(req, "failed", LEGACY_DESIGN))


def freeze_feedback(req):
    answer = req.get("answer") or {}
    if answer.get("action") == "cancel" or "wire" in req:
        return
    delivery = req.get("delivery") or req.get("delivery_binding") or feedback_delivery(req)
    try:
        final = amend(req["feedback"], answer["text"]) if "text" in answer else req["feedback"]
        wire = wire_text(req, req.get("run"), final)
    except (ValueError, KeyError) as caught:
        req["delivery"] = {**delivery, "reason": str(caught)}
        return
    req.update(resolved=final, wire=wire, delivery={**delivery, "prompt_sha": text_sha(wire)})


def delivery_outcome(req, phase, reason):
    action = {"uncertain": INSPECT_DELIVERY, "failed": FRESH_DELIVERY}.get(phase, "")
    base = req.get("delivery")
    if base is None:
        base = (feedback_delivery(req) if req.get("kind") == "feedback" else
                {"target": None, "revision": None, "prompt_sha": None, "attempt_at": None})
    return {**base, "phase": phase, "reason": reason, "action": action}


def end_delivery(req, phase, reason):
    return transition(req["id"], (req["status"],), "failed", outcome=reason,
                      delivery=delivery_outcome(req, phase, reason))[1]


def delivery_seen(req):
    delivery = req.get("delivery") or {}
    target = delivery.get("target") or {}
    at, sha = delivery.get("attempt_at"), delivery.get("prompt_sha")
    evidence = (req.get("run") or {}).get("evidence_dir")
    return at and sha and evidence and target.get("session") and launcher.seen(evidence, sha, at, target["session"])


def settle_delivery(req):
    """Read back an admitted dispatch, including receipts that arrive after a restart."""
    if delivery_seen(req):
        return delivered(req, (req["status"],))
    if req["status"] == "executing":
        return end_delivery(req, "uncertain", "Delivery could not be confirmed")
    return False


def reconcile(req):
    """Read archived uncertain feedback without making another dispatch."""
    return (req.get("kind") == "feedback" and req.get("status") == "failed"
            and (req.get("delivery") or {}).get("phase") == "uncertain"
            and not states.held(req["run_card"]) and settle_delivery(req))


def delivered(req, froms):
    """The feedback request reached the agent: done (from froms), and the run's status message learns the revision is
    pending. On a run at recommended that is one move, recommended > revising, which ends the build request the send-back
    came from too. True when this call ended the request."""
    from . import stopping

    fields = {**ended_as("delivered"), "delivery": delivery_outcome(
        req, "delivered", "The original session's prompt hook observed the answer.")}
    if stopping.cancelled(req["run_card"]) or states.name_of(req["run_card"]) == "stopped":
        return transition(req["id"], froms, "done", **fields)[1]
    ends, src = [], req.get("source")
    if src and (states.stored(req["run_card"]) or {}).get("name") == "recommended":
        ends = [[src, ["executing"], "done", {**ended_as("delivered"), "resolved": req.get("resolved")}]]
    return settled(req, froms, "done", fields, "revising", ("recommended", "finished"),
                   {"name": "revision", "at": time.time()}, ["touch"], ends=ends)


def type_prompt(rid, run, text, since=0):
    """Type text into the run's pane as its next prompt, once, and wait for the prompt hook's evidence: None once it
    is seen, else why not. Typed only to an agent that is there and ready (multiplexers.READY): not at work, not at a
    dialog, not in a state Muster does not know. Text the hook already saw (at or after `since`, epoch seconds) is
    never typed again. run carries evidence_dir."""
    from . import stopping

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
        card = run["card"]
        with stopping.locked(card):
            stopping.check(card)
        try:
            multiplexer.prompt(run["pane"], text)
        except core.CommandError as caught:  # not proof the prompt did not arrive: the hook's evidence decides
            core.log("decisions", f"{rid}: {multiplexer.NAME} prompt: {caught}")
    return None if wait_for_prompt(evidence, sha, since) else "Delivery could not be confirmed"


def wait_for_prompt(evidence, sha, since, session=None):
    end = time.monotonic() + SEEN_WAIT
    scope = () if session is None else (session,)
    while not launcher.seen(evidence, sha, since, *scope):
        remaining = end - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(SEEN_POLL, remaining))
    return True


def current_delivery(card, target, evidence, bound_at, *, drain=True):
    from . import stopping, track

    try:
        if launcher.ended_at(evidence, target["session"], bound_at) is not None:
            return False
        presence = track.record_presence(card) if track.is_ours(run_of(card)) else None
        if presence is not None and presence != "available":
            if any(s.get("session") == target["session"] for s in track.delivery_sessions(card)):
                return None
            return False
        rec, identity, session = delivery_record(card, target, drain=drain, presence=presence)
        if delivery_target(rec, identity, session) != target:
            return False
        return stopping.same_session(rec, identity)
    except (OSError, TypeError, ValueError, KeyError, core.CommandError):
        return None


def _send(req, boot):
    from . import adhoc, stopping

    card, rid = req["run_card"], req["id"]
    with run_lock(card):
        req = load(rid)
        if req["status"] != "answered":
            return
        delivery = req.get("delivery") or feedback_delivery(req)
        target, revision = delivery["target"], delivery["revision"]
        wire = req.get("wire")
        if stopping.cancelled(card) or states.name_of(card) == "stopped":
            end_delivery(req, "failed", "The run is stopping. The answer was cancelled.")
            return
        if states.standing(card) == "gone":
            end_delivery(req, "failed", "The run was archived. The answer was cancelled.")
            return
        if not target.get("incarnation") or not target.get("session"):
            end_delivery(req, "failed", "The original agent's session could not be verified.")
            return
        if not wire or text_sha(wire) != delivery["prompt_sha"]:
            end_delivery(req, "failed", delivery["reason"] if not wire else "The saved answer changed.")
            return
        if revision != feedback_delivery(req)["revision"]:
            end_delivery(req, "failed", "The saved feedback revision changed.")
            return
        if any((r["created_at"], r["id"]) > (req["created_at"], rid) and r.get("pr") == revision["pr"]
               for r in for_run_card(card, "feedback")):
            end_delivery(req, "failed", "A newer feedback request superseded this answer.")
            return
        run = req["run"]
        if not run.get("evidence_dir"):
            end_delivery(req, "failed", "This run has no delivery evidence.")
            return
        try:
            _, why = refusal(run, revision["pr"], view(revision["pr"], PR_FIELDS), revision["head"])
        except (OSError, ValueError, core.CommandError):
            return
        if why:
            end_delivery(req, "failed", why)
            return
        bound_at = req["created_at"]
        if req.get("source"):
            with contextlib.suppress(FileNotFoundError):
                bound_at = min(bound_at, load(req["source"])["created_at"])
        current = current_delivery(card, target, run["evidence_dir"], bound_at)
        if current is False:
            end_delivery(req, "failed", "The original agent's session is gone or was replaced.")
        if current is not True:
            return
        mux, pane = multiplexers.of(target), target["incarnation"]["pane"]
        try:
            agent = mux.agent(pane)
        except core.CommandError:
            return
        if agent is None:
            end_delivery(req, "failed", "The original agent's session is gone.")
            return
        if agent.get("agent_status") not in multiplexers.READY:
            return
        if run["kind"] == "adhoc":
            adhoc.catch_up(card)
        if events.drain(run["evidence_dir"]) is False:
            return
        with stopping.locked(card):
            if stopping.cancelled(card):
                end_delivery(req, "failed", "The run is stopping. The answer was cancelled.")
                return
            current = current_delivery(card, target, run["evidence_dir"], bound_at, drain=False)
            if current is False:
                end_delivery(req, "failed", "The original agent's session is gone or was replaced.")
            if current is not True:
                return
            req, ok = transition(rid, ("answered",), "executing", executing_boot=boot,
                                 delivery={**delivery, "phase": "sending", "attempt_at": time.time(),
                                           "reason": "Sending the answer to the original session"})
        if not ok:
            return
        try:
            binding = {"expected_track": run["worktree"]} if target["multiplexer"] == "relay" else {}
            mux.prompt(pane, wire, **binding)
        except multiplexers.Blocked:
            end_delivery(req, "failed", "A dialog blocked delivery before the answer was sent.")
            return
        except Exception as caught:  # noqa: BLE001 - a transport exception leaves the dispatch ambiguous
            core.log("decisions", f"{rid}: {mux.NAME} prompt: {caught}")
        if wait_for_prompt(run["evidence_dir"], delivery["prompt_sha"], req["delivery"]["attempt_at"], target["session"]):
            delivered(req, ("executing",))
        else:
            end_delivery(req, "uncertain", "Delivery could not be confirmed")



def _recover(req):
    from . import stopping

    if req["kind"] == "feedback":
        with run_lock(req["run_card"]):
            latest = load(req["id"])
            if latest["status"] == "executing":
                settle_delivery(latest)
        return
    if stopping.cancelled(req["run_card"]):
        return
    rid, answer = req["id"], req.get("answer") or {}
    if req["kind"] == "build" and ("text" in answer or answer.get("action") == "send-back"):
        with run_lock(req["run_card"]):
            latest = load(rid)
            if latest["status"] == "executing":
                _feedback_from_build(latest)
    elif req["kind"] == "build":
        by_rule = answer.get("by") in BY_ITSELF
        try:
            pr = view(req["pr"], "state,headRefOid,mergeCommit,autoMergeRequest", human_gh_env())
        except (OSError, core.CommandError, ValueError):
            pr = None
        if pr and pr.get("state") == "MERGED":  # at whatever head GitHub merged: the handoff and the text follow it
            head = pr.get("headRefOid")
            settled(req, ("executing",), "done", ended_as("merged", merged(req, *activate(req, head), head, recovered=True)), "merged",
                    merging(req["run_card"]))
            if skipped_pipeline(req["run_card"]):
                complete_skipped(req)
            return
        if pr and pr.get("state") == "OPEN" and pr.get("autoMergeRequest"):  # queued on GitHub, as _merge reads it
            transition(rid, ("executing",), "done", **ended_as("queued"))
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
        fail(rid, "interrupted; cannot confirm delivery")
