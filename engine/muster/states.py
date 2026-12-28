"""states: the one table of the states a Sandboxed run can be in (design docs/decisions/2026-12-07-one-run-state.md).
STATES and MOVES say what should be legal, not what the code does today: where the code differs there is an issue, named
in a comment on the line that differs. A run's state is stored in run.json's "state", and move() is its one writer. check() tests that
the records fit the stored state's row; a difference is a run problem (differs)."""
import contextlib
import json
import time

from . import effects  # fills the registry whenever states is imported

EFFECTS = effects.EFFECTS  # move()'s parameter `effects` hides the module there

# What the records are read down to (facts, below): one value of each.
FACTS = {
    "kind": ("P", "R", "C", "D"),  # a plan, design or bug run; a role run; a conflict run; a debugger run after Not live
    "launched": ("yes", "no"),
    "step": ("none", "work", "deciding-merge", "stopped"),  # none: there is no pipeline step
    "ask": ("no", "human", "agent"),  # an open question or wait of the run, and who holds it
    "build": ("none", "open", "waiting", "executing", "merged", "queued", "left-open", "sent-back", "ended"),
    # ^ its newest build request; waiting: at yolo the merge is chosen and waits for GitHub's checks
    "revising": ("yes", "no"),  # a send-back reached the agent and no review of a new head followed
    "change": ("none", "waiting", "unreleased", "deploying", "live", "not-live", "rolled-back"),  # its release change
    "review": ("due", "none"),  # due: a pull request waits for the coordinator's review
}
PIPE = ("P", "C", "D")
AFTER = ("none",)  # the step of a run whose work ended
NO_BUILD = ("none", "ended", "sent-back", "left-open")
FRESH = {"build": ("none",), "change": ("none",)}  # before any pull request is ready


def row(name, actor, limit, *when, unbuilt=None):
    """One state: who acts next (None: an end state), the seconds it may stay unchanged (None: no limit), and the
    mixes of facts that are this state, each a dict of fact -> allowed values (a fact it leaves out may be anything).
    unbuilt: the issue whose fix lets the records show this state."""
    return {"name": name, "actor": actor, "limit": limit, "when": list(when), "unbuilt": unbuilt}


STATES = [
    row("gone", None, None, {}),
    row("launching", "engine", 600,
        {"launched": ("no",), "step": ("none", "work"), "ask": ("no",), "revising": ("no",), **FRESH}),
    row("launch-failed", "human", None, {"step": ("none", "work"), **FRESH}),
    row("working", "session", 900,
        {"kind": PIPE, "launched": ("yes",), "step": ("work",), "ask": ("no",), "revising": ("no",), **FRESH},
        {"kind": ("R",), "launched": ("yes",), "step": AFTER, "ask": ("no",), "revising": ("no",), **FRESH}),
    row("asking", "human", None,
        {"launched": ("yes",), "step": ("none", "work"), "ask": ("human", "agent"), **FRESH},
        {"kind": ("R",), "launched": ("yes",), "step": ("none",), **FRESH},
        # a role that revises after a send back and ends blocked: a wait asks the human
        {"step": AFTER, "build": NO_BUILD, "revising": ("yes",), "ask": ("human", "agent"),
         "change": ("none",)}),
    row("stopped", None, None, {"kind": ("R",), "step": ("none",), "ask": ("no",),
                                "build": tuple(b for b in FACTS["build"] if b != "merged")},
        {"kind": PIPE, "step": ("stopped",),
                                "build": tuple(b for b in FACTS["build"] if b != "merged")}),
    row("recorded", None, None, {"step": AFTER}),
    row("dismissed", None, None, {"step": AFTER}),
    row("deciding-merge", "agent", 600,
        {"kind": ("P", "D"), "launched": ("yes",), "step": ("deciding-merge",),
         "build": ("none", "open", "waiting", "sent-back"), "change": ("none",)}),
    row("finished", "coordinator", 3600,
        {"step": AFTER, "build": NO_BUILD, "revising": ("no",), "change": ("none",)}),
    row("finished-skipped", "human", None,
        {"kind": ("P", "D"), "step": AFTER, "build": NO_BUILD, "change": ("none",)}),
    row("recommended", "human", None, {"step": AFTER, "build": ("open", "waiting"), "change": ("none",)}),
    row("revising", "session", 900,
        {"step": AFTER, "build": NO_BUILD, "revising": ("yes",), "ask": ("no",), "change": ("none",)}),
    row("merging", "engine", 600,
        {"step": AFTER, "build": ("executing", "queued"), "change": ("none",)},
        {"kind": ("P", "D"), "step": ("deciding-merge",), "build": ("executing", "queued"), "change": ("none",)}),
    row("merged", "human", None,
        {"step": AFTER, "build": ("merged",), "change": ("none",)},
        {"step": AFTER, "change": ("waiting", "rolled-back")},
        {"kind": PIPE, "step": ("stopped",), "build": ("merged",)}),  # a stopped run's draft merged by hand (#499)
    row("not-released", None, None, {"step": AFTER, "change": ("unreleased",)}),
    # twice release.DEPLOY_WAIT: the release pass has its own limit first, so this tells only when that pass itself is not running
    row("releasing", "engine", 7200, {"step": AFTER, "change": ("deploying",)}),
    row("live", "cleanup", None, {"step": AFTER, "change": ("live",)}),
    row("not-live", "human", None, {"step": AFTER, "change": ("not-live",)}),
]

MERGED_OUTSIDE = ("The pull request was merged outside muster (states.outside reads GitHub). After: its open build request is "
                  "stale and a done one reads merged.")

# (from, to, the rule: when the move is allowed and what is true after it). A move that is not here is illegal: move()
# refuses it and records a run problem. Each row has a walk in tests/test_state_walk.py.
MOVES = [
    ("launching", "working", "The brief reached the agent. After: launched is saved."),
    ("launching", "launch-failed", "The launch raised. After: run.json blocked is set, kind capability."),
    ("launch-failed", "working", "The human ran recover. After: the session started, launched is saved, and run.json "
                                 "blocked is cleared. The run is never seen in launching again."),
    ("working", "working", "The step's own check passed. After: the next step's sessions are recorded before they start."),
    ("working", "asking", "A stop with its code, a quiet pipeline session, a blocked note, or an idle role run. "
                          "After: the question, request and wait all exist."),
    ("working", "finished", "The last step passed, the pull request is ready and read back, and run.json blocked "
                            "is cleared. After: verdict.head is the pull request's head."),
    ("working", "finished-skipped", "As finished, with a task or review skipped, or with the last step not finished. "
                                    "After: run.json blocked is set, and the pull request is a draft unless the last "
                                    "step had marked it ready."),
    ("working", "deciding-merge", "The mode is yolo and the verdict is clean."),
    ("working", "gone", "A conflict run only: it pushed its merge, or the pull request moved on."),
    ("asking", "asking", "Restart was chosen for a quiet session. After: its guarded close and replacement reservation."),
    ("asking", "working", "The answer is Retry, Skip, Wait, Restart or the human's own words, or the quiet session moved on. "
                          "After: the request has ended, the wait is closed, and request, why, code and decision are cleared."),
    ("asking", "stopped", "The answer is Stop. After: sessions are closed."),
    ("asking", "recorded", "Root cause question, answer Record it. After: engine check facts are on the run's "
                           "issue, or on a new issue."),
    ("asking", "dismissed", "Root cause question, answer Dismiss it. After: nothing "
                            "is built and nothing is recorded."),
    ("launch-failed", "stopped", "Stop closes the sessions retained by the partial launch."),
    ("launching", "stopped", "The human stops the run (issue #386). After, as for the answer Stop."),
    ("working", "stopped", "The human stops the run (issue #386). After: sessions are closed, run.json blocked is set, "
                           "a pull request stays a draft, the work so far is kept."),
    ("deciding-merge", "stopped", "The human stops the run (issue #386). After, as for the answer Stop."),
    ("deciding-merge", "merging", "The run's own agent chose to merge."),
    ("deciding-merge", "finished", "The run's own agent gave the choice to the human. After: run.json blocked is cleared."),
    ("deciding-merge", "revising", "At yolo the run's own agent sent it back, and the send-back reached the agent. After: run.json blocked is cleared and the revision is due, with no review touch."),
    ("finished", "recommended", "recommend passed its refusal checks: the pull request is open, not a draft, at the "
                                "reviewed head."),
    ("finished", "revising", "A send-back retried after its first delivery failed reached the agent. After: the feedback request is done and the revision is due."),
    ("finished-skipped", "recommended", "The same, and the human asked for it."),
    ("recommended", "merging", "A Merge tap, or the merge rule. The refusal checks run again; GitHub says it can merge."),
    ("recommended", "revising", "A Send back tap. After: the feedback reached the agent."),
    ("recommended", "finished", "The pull request's head moved from outside, or the human answered Leave open. After: "
                                "the old request is stale and, for a moved head, a review is due for the new head (issue #377)."),
    ("revising", "finished", "The worktree's head differs from the reviewed head and Verify passes. After: a review "
                             "is due for the new head."),
    ("revising", "finished", "The agent was nudged once and stopped again with no new commit, at the head sent back: it "
                             "judged nothing needs to change. After: a review is due for that same head, and no "
                             "revision is due."),
    ("asking", "finished", "The pull request ended during a blocked revision. After: its wait and held Blocked question "
                            "are closed and no revision is due."),
    ("revising", "finished", "The pull request ended during a stalled revision. After: its wait is closed and no revision is due."),
    ("revising", "asking", "The role ended its turn with a blocked note, or a stalled revision's nudge was not delivered "
                           "and adhoc.stalled opened a wait."),
    ("asking", "revising", "The human answered a role that asked during a revision, and the agent goes on with the "
                           "revision. After: the note's wait is closed."),
    ("merging", "merged", "GitHub says merged, read back. After: the request is done; run.json activation is recorded "
                          "when the change needs activation."),
    ("merging", "recommended", "GitHub refused, or its answer could not be read. After: a new open build request "
                               "exists, for a human tap as for the rule (issue #378)."),
    ("merging", "finished", "A Merge tap its refusal check stopped (the pull request closed, its head moved, a draft), or a recover that cannot read GitHub. After: the build request failed, and no fresh card follows."),
    ("merging", "finished-skipped", "The same, for a run whose human skipped work (issue #492): the stored state follows the records."),
    ("merged", "releasing", "Release now. The commit's CI run passed; the move is a fast-forward."),
    ("merged", "not-released", "A Don't release tap on a release request that lists the change: its own, a newer change's, or the standing one. Or the release pass, with no tap, for a change enrolled after such a tap named its commit. After: the change is unreleased and no standing request names it."),
    ("not-released", "releasing", "A later release moved the deploy branch past its commit. After: the change is deploying."),
    ("merged", "gone", "No deploy branch: the cleanup pass, after its quiet time."),
    ("releasing", "live", "The deploy run ended and the live check passed, or there is none."),
    ("releasing", "not-live", "The deploy run failed, or the live check failed three times over five minutes."),
    ("not-live", "merged", "A roll back deployed. After: the change is rolled-back and waits to be released again."),
    ("not-live", "live", "A fix from another run deployed, and the live check passed."),
    ("not-live", "recorded", "The fallback answer Record it: engine check facts are on an issue."),
    ("not-live", "dismissed", "The fallback answer Dismiss it: no issue is posted."),
    ("not-live", "gone", "The failed deploy was settled and the cleanup pass ran."),
    ("not-released", "gone", "The cleanup pass's own rules."),
    ("live", "gone", "The cleanup pass's own rules."),
    ("working", "merged", "Pipeline only. " + MERGED_OUTSIDE + " The sessions and step end."),
    ("finished", "merged", MERGED_OUTSIDE),
    ("finished-skipped", "merged", MERGED_OUTSIDE),
    ("revising", "merged", MERGED_OUTSIDE),
    ("recommended", "merged", MERGED_OUTSIDE),
    ("stopped", "merged", MERGED_OUTSIDE),
    ("finished", "gone", "The cleanup pass's own rules."),
    ("finished-skipped", "gone", "The cleanup pass's own rules."),
    ("stopped", "gone", "The cleanup pass's own rules."),
    ("recorded", "gone", "The cleanup pass's own rules."),
    ("dismissed", "gone", "The cleanup pass's own rules."),
    ("any", "gone", "The human archived the run (muster archive), or answered Stop the run to a blocked coder's question. A live session after that is a problem."),
]

WORDS = {"kind": "kind", "launched": "launched", "step": "pipeline step", "ask": "open question",
         "build": "build request", "revising": "revision due", "change": "release change", "review": "review"}


STEP = {**dict.fromkeys(("debug", "plan", "plan-review", "coder", "review", "branch-review", "branch-fix",
                         "branch-rereview", "conclude", "root-cause", "land"), "work"),
        None: "none", "deciding-merge": "deciding-merge", "stopped": "stopped"}
CHANGE = {"merged": "waiting", "asked": "waiting", "held": "waiting", "unreleased": "unreleased", "deploying": "deploying", "live": "live",
          "released": "live", "not-live": "not-live", "rolled-back": "rolled-back", "never": "none", "closed": "none"}
BUILD = {"open": "open", "answered": "open", "failed": "ended", "stale": "ended"}


def build_fact(pj, requests):
    """The build fact: its newest build request, or waiting when the run's own agent chose to merge."""
    r = next((r for r in requests if r.get("kind") == "build"), None)
    if pj is not None and pj.get("merging"):
        got = r or {}
        if (got.get("answer") or {}).get("by") == "orchestrator" and got["answer"].get("action") == "merge" or (
                got.get("status") == "executing" and (got.get("intent") or {}).get("action") == "merge"):
            return "executing"  # its merge request exists (deciding-merge > merging): under way until build_done
        return "waiting"  # at yolo pipeline.build_merge waits for GitHub's checks; then it makes the merge request
    if r is None:
        return "none"
    if r["status"] == "answered" and (r.get("answer") or {}).get("by") in ("rule", "orchestrator"):
        return "waiting"  # the merge rule or the run's own agent chose: it waits for GitHub's checks
    if r["status"] == "executing":
        return "executing" if (r.get("intent") or {}).get("action") == "merge" else "open"
    if r["status"] != "done":
        return BUILD.get(r["status"], r["status"])  # a status nobody knows: it fits no state
    from . import decisions  # lazy: see facts

    result = decisions.result_of(r)
    if result in ("merged", "queued"):
        return result
    a = r.get("answer") or {}
    return "left-open" if a.get("action") == "nothing" and "text" not in a else "sent-back"


def facts(rec):
    """The eight facts of FACTS, read down from the records read() returns."""
    from . import sendback  # lazy: keeps states free of other muster modules at import

    run, pj = rec["run"] or {}, rec["pipeline"]
    revision = sendback.state(rec["times"])
    if pj is not None and pj.get("request"):
        mine = next((r for r in rec["requests"] if r.get("id") == pj["request"]), {})
        ask = "agent" if mine.get("holder") else "human"
    else:
        ask = "human" if rec["wait"] or revision == "blocked" else "no"
    change = rec["change"]
    return {
        "kind": "C" if run.get("lands") else "D" if run.get("deploy") else "P" if pj is not None else "R",
        "launched": "yes" if run.get("launched") else "no",
        "step": "none" if pj is None else STEP.get(pj["step"], pj["step"]),
        "ask": ask,
        "build": build_fact(pj, rec["requests"]),
        "revising": "no" if revision is None else "yes",
        "change": "none" if change is None else CHANGE.get(change["state"], change["state"]),
        "review": "due" if "review" in rec["times"] and not rec["resolved"] else "none",
    }


def grouped(waits=False):
    """Every run -> its requests (open and archived, newest first): one read for all runs."""
    from . import decisions  # lazy: see facts

    out = {}
    for r in sorted(decisions.read_all(False, waits=waits) + decisions.read_all(True, waits=waits), key=lambda r: r.get("created_at", 0),
                    reverse=True):
        if r.get("run_card"):
            out.setdefault(r["run_card"], []).append(r)
    return out


def read(card, requests=None):
    """One run's records: run.json, pipeline.json, its requests, release change, activity times, whether a wait is open and when any of them last changed."""
    from . import (  # lazy: they import this module's neighbours
        decisions,
        pipeline,
        progress,
        release,
        runs,
    )

    directory = runs.run_dir(card)
    try:
        run = json.loads((directory / "run.json").read_text())
    except FileNotFoundError:
        run = None
    pj = pipeline.load(card) if pipeline.exists(card) else None
    reqs = decisions.for_run_card(card) if requests is None else requests.get(card, [])
    times = progress.mtimes(card)
    files = [directory / "run.json", directory / "pipeline.json"]  # the old code's file: an orphan's age
    for r in reqs:
        files += [decisions.root() / f"{r['id']}.json", decisions.root() / "archive" / f"{r['id']}.json"]  # one of the two
    change = release.of(card)
    if change and change.get("repo"):  # a release that moves several changes writes this file, and none of an older change's own
        files.append(release.path(change["repo"]))
    wait = decisions.wait(card) if run is not None else None  # ponytail: one read of the open requests for each run
    if wait is not None:
        files.append(decisions.root() / f"{wait['id']}.json")  # its time counts for "changed", as a request's does
    stamps = list(times.values())
    for f in files:
        with contextlib.suppress(FileNotFoundError):  # no is_file() first: another process can archive the file in between
            stamps.append(f.stat().st_mtime)
    return {"run": run, "pipeline": pj, "requests": reqs, "change": change, "times": times,
            "resolved": bool(progress.resolved_at(card)),
            "wait": wait is not None,
            "changed": max(stamps, default=0.0)}


def limit(state, facts):
    """The seconds this state may stay unchanged for this run, or None. Five states depend on a fact."""
    if state["name"] == "deciding-merge" and facts["build"] == "waiting":
        return 3600  # the merge waits for GitHub's checks for as long as release.WAIT_MAX allows
    if state["name"] == "asking":
        return 600 if facts["ask"] == "agent" else None  # a human has no limit; the run's own agent does
    if state["name"] == "recommended" and facts["build"] == "waiting":
        return 7200  # twice release.WAIT_MAX: the rule gives the request back to the human first
    if state["name"] == "merging" and facts["build"] == "queued":
        return 7200  # GitHub's checks run before a queued merge: twice release.WAIT_MAX
    if state["name"] == "finished" and (facts["build"] == "left-open" or facts["review"] == "none"):
        return None  # the human answered Leave open, or no pull request waits for a review
    return state["limit"]


def name_of(card):
    """The name of the run's stored state, or None: no run.json, no stored state, or a state nobody could name."""
    return (stored(card) or {}).get("name")


def fits(state, facts):
    """Whether the records fit the stored state: each fact has a value FACTS knows, and one mix of the state's row
    allows them all. A name no row has fits nothing."""
    row_ = next((s for s in STATES if s["name"] == state), None)
    return (row_ is not None and all(facts.get(k) in FACTS[k] for k in FACTS)
            and any(all(facts[k] in v for k, v in mix.items()) for mix in row_["when"]))


ACTIVE = ("launching", "working", "deciding-merge")  # the run's own steps go on
NEVER_GO_ON = ("stopped", "finished-skipped")  # blocked, but no move goes on from them: cleanup moves them to gone (#558)
BLOCKED = ("launch-failed", *NEVER_GO_ON)  # always blocked: they stand so even before the block is saved


def standing_of(name, blocked, step, revising):
    """standing() for a stored name, the run's block (run.json "blocked"), its pipeline step and whether a revision is
    due."""
    if name is None:
        return None
    if name == "gone":
        return "gone"
    if blocked or name in BLOCKED:
        return "blocked"
    if name in ACTIVE or name == "merging" and step == "deciding-merge" or name == "asking" and not revising:
        return "active"
    return "ended"


def standing(card):
    """How a Sandboxed run stands, read from its record alone: "gone" (ended for good), "blocked" (run.json "blocked"
    is set: a person must act before the run goes on, or work was skipped), "active" (its own steps go on), "ended"
    (its steps ended and its pull request stands), or None (no Sandboxed run with a stored state). A view of the stored
    state: nothing stores it. It answers what the old card's status answered (design
    docs/decisions/2026-12-12-one-run-record-no-cards.md, point 5)."""
    from . import pipeline, runs  # lazy: see told_path

    try:
        run = runs.load(card)
    except (OSError, ValueError):
        return None
    if not isinstance(run, dict) or not (run.get("role") or run.get("pipeline")):
        return None
    if (run.get("retired") or {}).get("archived"):
        return "gone"
    state = run.get("state")
    name = state.get("name") if isinstance(state, dict) else None
    step = pipeline.load(card)["step"] if name == "merging" and pipeline.exists(card) else None
    revising = name == "asking" and in_revision(name, card)
    return standing_of(name, run.get("blocked"), step, revising)


def in_revision(name, card):
    """Whether the stored name is a run that revises after a send-back: "revising", or "asking" with a revision due.
    The one copy of that rule: standing() and revising() read it."""
    from . import progress, sendback  # lazy: see told_path

    return name == "revising" or name == "asking" and sendback.state(progress.mtimes(card)) is not None


def revising(card):
    """Whether the run revises after a send-back. Its standing reads "ended" (its pull request stands), but its agent
    still works (#559)."""
    return bool(card) and in_revision(name_of(card), card)


def holds_worktree(card):
    """Whether the run still holds its worktree: its own steps go on, a person must act before it goes on, or it
    revises. The one answer for cleanup: it neither removes such a worktree nor asks a person about it. A run at
    stopped or finished-skipped (NEVER_GO_ON) stands blocked but never goes on, so it holds nothing (#558, #674).
    False for no card, no Sandboxed run with a stored state, and a run that is gone."""
    if not card:
        return False
    how = standing(card)
    if how == "active":
        return True
    if how == "blocked":
        return name_of(card) not in NEVER_GO_ON
    return how == "ended" and revising(card)


def block(card, why):
    """Set run.json "blocked" to why ({"kind", "text"}: a person must act, and what the run's row says), or clear it
    (None). Nothing for a card with no run.json. standing() reads it, and status builds its blocked list from it."""
    from . import runs  # lazy: see told_path

    if not (runs.run_dir(card) / "run.json").is_file():
        return
    with lock(card):
        if (runs.load(card).get("blocked") or None) != why:
            runs.save_key(card, "blocked", why)


def blocked(card):
    """The run's block, run.json "blocked" ({"kind", "text"}), or None."""
    from . import runs  # lazy: see told_path

    try:
        return runs.load(card).get("blocked") or None
    except (OSError, ValueError):
        return None


def keep(card, key, value, wait=0):
    """Save one fact of a run in run.json under the run's lock: run.json[key] = value. Its keys: "review_due" (the review
    that is due: {"head": the commit, "cycle": the review cycle when that commit is reviewed once more, else None};
    inbox.reviews lists it until a build request covers it) and "activation" (decisions.record_activation). Nothing for
    a card with no run.json. Safe to repeat. A busy lock raises launcher.LaunchFailure after wait seconds."""
    from . import runs  # lazy: see told_path

    if not (runs.run_dir(card) / "run.json").is_file():
        return
    with lock(card, wait):
        if runs.load(card).get(key) != value:
            runs.save_key(card, key, value)


def end_due(card, head=None, wait=0):
    """The review that is due ends (run.json "review_due"), but the one of the commit `head` when given. Nothing for a card
    with no run.json. The check is made under the run's lock, so a newer review that is due meanwhile is not lost."""
    from . import runs  # lazy: see told_path

    if not (runs.run_dir(card) / "run.json").is_file():
        return
    with lock(card, wait):
        due = runs.load(card).get("review_due")
        if due and due.get("head") != head:
            runs.save_key(card, "review_due", None)


def carry(card):
    """Once for a Sandboxed run that was live when muster stopped reading old cards: its old card's block (its kind and
    last comment) goes into run.json "blocked", and an old card that was archived by hand is the move to gone. Then
    run.json "carried" is true and the old card is never read again; a run with no old card is carried at once. A busy
    lock, or a card file that cannot be read (carries.left raises OSError): the next flush."""
    from . import carries, launcher, runs  # lazy: see told_path

    try:
        run = runs.load(card)
    except (OSError, ValueError):
        return
    if run.get("carried") or name_of(card) in (None, "gone") or (stored(card) or {}).get("next"):
        return  # a move cut off: settle finishes it first, the next flush carries
    try:
        with lock(card):
            run = runs.load(card)  # again under the lock: the block and the mark as they are now
            old = carries.left(card) or {}
            if old.get("status") == "blocked" and not run.get("blocked"):
                said_ = old.get("comments") or []  # the last comment: what status showed as the reason
                block(card, {"kind": old.get("block_kind") or "needs_input",
                             "text": said_[-1].get("body") or "" if said_ else ""})
            if old.get("status") == "archived" and move(card, "gone", None, ["close_wait"]) is False:
                return  # refused or not finished: not carried yet, the next flush tries again
            runs.save_key(card, "carried", True)
    except (launcher.LaunchFailure, OSError, ValueError, KeyError, TypeError):
        return


def placed(state, facts, age=0.0):
    """(who acts next, problem) for a stored state name, the facts of its records, and the seconds since the records
    last changed. problem: None, "differs" (the records do not fit the state's row) or "stuck" (the row's limit
    passed). An end state is not compared, as its records are cleaned up, and a name no row has is not judged: both
    give (None, None)."""
    row_ = next((s for s in STATES if s["name"] == state), None)
    if row_ is None or row_["actor"] is None:
        return None, None
    if not fits(state, facts):
        return row_["actor"], "differs"
    most = limit(row_, facts)
    return row_["actor"], "stuck" if most is not None and age >= most else None


def said(state, problem, facts, age):
    """The problem as one line a person reads."""
    if problem == "stuck":
        return f"{state} for {int(age // 60)} min with nobody to act"
    return f"The records do not fit {state}: " + ", ".join(f"{WORDS[k]} {facts.get(k)}" for k in FACTS)


def acts(state, actor, facts):
    """Who really acts now: the row's actor, made exact by a fact where the table's row names two."""
    if state == "asking" and facts.get("ask") == "agent":
        return "agent"  # at auto or yolo the run's own agent answers
    if state == "recommended" and facts.get("build") == "waiting":
        return "engine"  # the merge rule or the run's own agent chose: it waits for GitHub's checks
    if state == "finished" and (facts.get("build") == "left-open" or facts.get("review") == "none"):
        return None  # the human answered Leave open, or no pull request waits for a review (see limit())
    if state == "merged" and facts.get("change") == "none":
        return "cleanup"  # the repo names no deploy branch: no Release request, the cleanup pass acts
    return actor


WHY = {
    ("gone", None): "archived",
    ("launching", "engine"): "starting the agent",
    ("launch-failed", "human"): "the launch failed: recover it or archive it",
    ("working", "session"): "an agent is working",
    ("asking", "human"): "a question waits for you",
    ("asking", "agent"): "the run's own agent is answering a question",
    ("asking", "coordinator"): "the coordinator is reviewing the design",
    ("working", "human"): "a request waits for you",
    ("revising", "human"): "a request waits for you",
    ("finished", "human"): "a request waits for you",
    ("stopped", None): "stopped, nobody acts",
    ("recorded", None): "engine check facts recorded, no change made",
    ("dismissed", None): "dismissed, no change made",
    ("deciding-merge", "agent"): "the run's own agent decides the merge",
    ("finished", "coordinator"): "the pull request is due for review",
    ("finished", None): "finished, nothing to decide",
    ("finished-skipped", "human"): "ended with work skipped or its last step not finished: your decision",
    ("recommended", "human"): "reviewed: the merge is your decision",
    ("recommended", "nobody"): "waiting to merge",
    ("recommended", "engine"): "it merges by itself once its checks pass",
    ("revising", "session"): "an agent is revising after a send back",
    ("merging", "engine"): "merging",
    ("merged", "human"): "merged: the release is your decision",
    ("merged", "nobody"): "merged: it cannot be released yet, CI has no result",
    ("merged", "cleanup"): "merged",
    ("not-released", None): "merged, not released",
    ("releasing", "engine"): "releasing",
    ("live", "cleanup"): "live",
    ("not-live", "human"): "not live: your decision",
}


def recording(whole, *, full_access=False):
    """Who acts and why while a saved Record it move is unfinished."""
    pending = (whole or {}).get("next") or {}
    if pending.get("to") != "recorded":
        return None
    action = "recover it" if full_access else "recover it or archive it"
    if "record_check" not in pending["effects"] or "record_check" in pending["done"]:
        if pending["tries"] >= TRIES:
            return "human", f"could not finish Record it: {action}"
        return "engine", "finishing Record it"
    if pending["tries"] >= TRIES:
        return "human", f"recording engine check facts failed: {action}"
    return "engine", ("retrying publication of engine check facts" if pending["tries"]
                      else "recording engine check facts")


def fallback_recording(requests, change, run):
    """The answered fallback's frozen publication is still due."""
    from . import track

    deploy = (change or {}).get("deploy") or {}
    for req in requests:
        if req["id"] == deploy.get("request") and req["status"] == "answered":
            tries = (run.get("tries") or {}).get(f"record_check:{req['id']}", {}).get("n", 0)
            if not req.get("record") and not tries:
                continue
            return recording({"next": {"to": "recorded", "effects": ["record_check"],
                                       "done": ["record_check"] if req.get("outcome") else [], "tries": tries}},
                             full_access=track.is_ours(run))
    return None


def applying_answer(whole, rec):
    if whole.get("name") != "asking":
        return None
    if pending := whole.get("next"):
        patch = (pending.get("args") or {}).get("patch") or {}
        # answered() clears both keys when its move ends the request.
        if "request" in patch and "decision" in patch and patch["request"] is None and patch["decision"] is None:
            if pending["tries"] >= TRIES:
                return "human", "could not finish the request: recover it or archive it"
            return "engine", "finishing the request"
        return None
    pj = rec["pipeline"] or {}
    rid = pj.get("request")
    if rid and (pj.get("decision") or any(r["id"] == rid and r["status"] == "answered" for r in rec["requests"])):
        return "engine", "applying the answer"
    return None


def why(state, actor):
    """One short line for a state and the actor acts() gave, or None for a pair the table does not have."""
    return WHY.get((state, actor))


SETTLE = 120  # s a stored state must be old before a difference is told: taps and hooks write between a flush's reads


def key(card, state, problem):
    """The key of a told problem, one line of told()."""
    return f"state:{card}:{problem}" + (f":{state}" if problem == "stuck" else "")


def told_path(card):
    from . import runs  # lazy: runs.flush calls this module

    return runs.run_dir(card) / "state-told"


def told(card):
    """The keys of the problems already told for this run, once each: status shows the line of a stuck state from then
    on (status.entry), and check() keeps a told row without asking for its age or its agent again."""
    try:
        return set(told_path(card).read_text().split("\n")) - {""}
    except (OSError, ValueError):  # missing, a directory, or not UTF-8: one bad file must not fail every check
        return set()


def live(run, pj, unknown):
    """Whether an agent of the run is working; unknown when the multiplexer cannot say."""
    from . import core, multiplexers  # lazy: see told_path

    try:
        if pj is not None:
            recs = [*pj.get("sessions", ()), *([pj["orchestrator"]] if pj.get("orchestrator") else [])]
            agents = [multiplexers.of(rec).agent(rec["pane"]) for rec in recs if rec.get("pane")]
        else:
            agents = [multiplexers.of(run.get("launch")).agent(run["pane"])] if run.get("pane") else []
    except core.CommandError:
        return unknown
    return any(a and a.get("agent_status") == "working" for a in agents)


def check(card, now, requests=None, confirm=True):
    """(state, who acts next, problem, facts, age, activity) for one Sandboxed run, or None for a run this check does not cover:
    one with Full access, or one cleanup retired. state is the stored name: None for a run with no stored state, and
    then nobody acts and no problem is told here (the flush tells unread). problem: None, "differs" (the records do not
    fit the stored state's row, the state was stored SETTLE s ago or more, no move is cut off and no hook event
    waits), "stuck" (the state's limit passed), "orphan" (a pipeline.json with no run.json) or "open-agent" (the run is
    gone and an agent still works). confirm=False reads no multiplexer: a stuck session is then not confirmed, and an
    open agent is not looked for. activity is the saved answer or unfinished publication's reason, if one is under way."""
    from . import runs  # lazy: runs.flush calls this module

    try:
        run = json.loads((runs.run_dir(card) / "run.json").read_text())
    except FileNotFoundError:
        run = None
    if run is not None and (not (run.get("pipeline") or run.get("role")) or (run.get("retired") or {}).get("archived")):
        return None
    rec = read(card, requests)
    age = now - rec["changed"]
    if rec["run"] is None:
        if not (runs.run_dir(card) / "pipeline.json").is_file():  # left by the old code (#380)
            return None
        return None, None, "orphan" if age >= SETTLE else None, {}, age, None
    found = facts(rec)
    whole = rec["run"].get("state")
    whole = whole if isinstance(whole, dict) else {}
    state = whole.get("name")
    actor, problem = placed(state, found, age)
    if state == "gone":
        if confirm:
            told_ = key(card, state, "open-agent") in told(card)  # a told row never waits for the age again: no flap
            if (age >= SETTLE or told_) and live(rec["run"], rec["pipeline"], told_):  # unknown keeps a told row
                problem = "open-agent"
    elif problem == "differs":
        # told only when it lasts: a move's writes land one by one, and a hook's event that waits is ahead of the state
        if now - (whole.get("since") or 0) < SETTLE or whole.get("next") is not None or runs.pending(card):
            problem = None
    elif problem == "stuck" and actor == "session":
        if confirm and key(card, state, problem) not in told(card) and live(rec["run"], rec["pipeline"], True):
            problem = None  # an agent works, or the multiplexer could not say: unknown is never stuck
    if problem is None and (pending := recording(whole) or applying_answer(whole, rec)
                            or (state == "not-live" and fallback_recording(rec["requests"], rec["change"], rec["run"]))):
        return state, pending[0], None, found, age, pending[1]
    return state, actor, problem, found, age, None


def notify(card, run, state, problem, facts, age):
    """Tell a problem once: a run problem is recorded in run.json "problems"; a stuck state's key goes into told(), and
    from then on status shows its line. Never raises."""
    try:
        who = f"{run['repo'].split('/')[-1]} · {run.get('branch') or card}" if run and run.get("repo") else card
        title, line = {
            "differs": (f"{who}: the run's records do not fit its stored state",
                        f"Stored {state}, and the records do not fit it. The check reports this mismatch without stopping the run. Name its state with "
                        f"`muster recover {card} --state <name>`, or archive the run."),
            "stuck": (f"{who}: nothing is moving this run", said(state, problem, facts, age) + "."),
            "orphan": (f"{who}: a run with no run record",
                       "There is a pipeline.json with no run.json. No flush reads this run."),
            "open-agent": (f"{who}: archived, but an agent is still open",
                           "The run is archived and an agent of it still works. Close its terminal."),
        }[problem]
        k = key(card, state, problem)
        if problem in ("orphan", "open-agent", "differs"):  # a run problem: status shows its row
            # the stored name changed and the records still do not fit: the row of the same key, its text replaced
            return record_problem(card, problem, f"{title}. {line}", key=k)
        if k in told(card):
            return
        with open(told_path(card), "a") as out:  # status shows the line of a told problem (status.entry)
            out.write(k + "\n")
    except Exception as error:  # noqa: BLE001 - telling never stops a flush
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {problem}: {error}")


QUIET_EVENTS = ("tool", "stop", "prompt")  # the agent's own events; never beat: a pi/omp heartbeat goes on while a command hangs


def quiet(card, got, now):
    """The time of the run's last tool, turn end or prompt when the run reads working and that time is progress.QUIET s
    or more ago, else None. got: check()'s tuple. It reads neither the heartbeat nor the multiplexer: a hung command
    keeps both busy (design docs/decisions/2026-12-11-a-quiet-working-run-tells-the-human.md)."""
    from . import progress  # lazy: see told_path

    if not got or got[0] != "working":
        return None
    times = progress.mtimes(card)
    last = max((times[k] for k in QUIET_EVENTS if k in times), default=None)
    return last if last is not None and now - last >= progress.QUIET else None


def quiet_text(last):
    """The quiet row's text. It names no age, so the same quiet spell keeps one row."""
    from . import progress  # lazy: see told_path

    return (f"working, but no tool event, turn end or prompt since {progress.hm(last)} "
            f"({progress.QUIET // 60} min or more): a command may hang. Look at the agent's terminal.")


def sweep(now=None):
    """Check every run folder once and tell the human of each problem found, and of a working run gone quiet (quiet()).
    A row of orphan, open-agent, differs or quiet ends when the next check no longer finds it."""
    from . import runs  # lazy: see told_path

    now = time.time() if now is None else now
    folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir())  # first: a run launched later waits a sweep
    requests = grouped()
    for directory in folders:
        try:
            with lock(directory.name):
                got = check(directory.name, now, requests)
                if got and got[2]:
                    try:
                        run = json.loads((directory / "run.json").read_text())
                    except FileNotFoundError:
                        run = None
                    notify(directory.name, run, got[0], got[2], got[3], got[4])
                for kind in ("orphan", "open-agent", "differs"):  # the next check no longer finds it: its row ends
                    if (not got or got[2] != kind) and any(p["kind"] == kind for p in record(directory.name).get("problems") or []):
                        clear(directory.name, kind)
                last = quiet(directory.name, got, now)
                if last is not None:  # a row, apart from check(): live() and the heartbeat must not hide it
                    # the stuck problem's key: one hang is told once, whichever of the two is first
                    problem(directory.name, "quiet", quiet_text(last), key=key(directory.name, "working", "stuck"))
                elif any(p["kind"] == "quiet" for p in record(directory.name).get("problems") or []):
                    clear(directory.name, "quiet")  # an event came, or the run left working: its row ends
        except Exception as error:  # noqa: BLE001 - one run's check never hides another's
            runs.log(f"{directory.name} state check: {error}")


# A move the code makes today that MOVES does not have -> its open issue: move() allows it and records nothing. Started
# from tests/test_state_walk.py's DIFFERS, which is empty: a move found that has no issue goes to the human, not here.
DIFFERS_MOVES = {}
TRIES = 5  # failed tries of one outside command (or of a move) before the human is told and the command backs off
BACKOFF = 3600  # seconds a command that failed TRIES times is left alone
PROBLEMS = ("refused", "failing", "lost", "dropped", "outbox", "differs", "unread", "orphan", "open-agent", "quiet")


def lock(card, wait=0):
    from . import launcher, runs  # lazy: see told_path

    return launcher.launch_lock(runs.run_dir(card), wait)


def stored(card):
    """run.json's state, or None for a run that has none: no run.json (an intake record, an issue run), or an old run's
    launch outcome string."""
    from . import runs  # lazy: see told_path

    try:
        got = runs.load(card).get("state")
    except FileNotFoundError:
        return None
    return got if isinstance(got, dict) else None


def write_state(card, **fields):
    """The only writer of run.json's state."""
    from . import runs  # lazy: see told_path

    with lock(card):
        runs.save_key(card, "state", {**(stored(card) or {}), **fields})


def start(card, run):
    """A new run's record with its first stored state."""
    return {**run, "carried": True,
            "state": {"name": "launching", "since": time.time(), "count": 0, "next": None}}


ENDS_REVIEWS = ("merged", "gone")  # a move to one of these ends the review that is due: nothing is left to review (#434)


def legal(name, to):
    return any(row[:2] in ((name, to), ("any", to)) for row in MOVES) or (name, to) in DIFFERS_MOVES


def move(card, to, args=None, effects=(), wait=0):
    """Move the run to `to`, running effects (names of effects.EFFECTS) in order: next is saved before the first, so a
    move cut off is finished by finish(). True once moved, False when refused or not finished yet, None for a run with
    no stored state (its effects ran, nothing recorded). Raises launcher.LaunchFailure when the lock stays busy."""
    from . import runs, stopping  # lazy: see told_path

    if to in ("finished", "finished-skipped", "merged", "gone"):
        effects = [*effects, "end_pipeline_questions"]
    if to in ENDS_REVIEWS:  # here, not in each caller: one that names no effect ends them too, and a run with no stored state
        effects = [*effects, "end_reviews"]
    if not (runs.run_dir(card) / "run.json").is_file():  # no lock: launch_lock would make the folder
        for name in effects:
            EFFECTS[name][1](card, args or {}, 0)
        return None
    with lock(card, wait):
        state = stored(card)
        if state is None or state.get("name") is None:
            for name in effects:
                EFFECTS[name][1](card, args or {}, 0)
            return None
        number = state["count"] + 1
        if (pending := state.get("next")) is not None:
            if (pending.get("args") or {}).get("stop_rid") == stopping.rid_of(card):
                return finish(card) if to == "stopped" else False
            if to in ("gone", "stopped"):  # a stuck move never blocks an archive, a cleanup or a stop
                problem(card, "dropped", f"move {pending['n']} to {pending['to']} dropped for {to}: {pending['error']}")
                if (args or {}).get("stop_rid"):
                    number = max(number, pending["n"] + 1)
                else:
                    write_state(card, next=None)
            elif not finish(card):
                return False
            elif pending["to"] == to:  # the retried move was the cut-off one: it is done, not asked for again
                return True
            state = stored(card)
            number = max(number, state["count"] + 1)
        # A move admitted before Stop was saved can reach one of these states while it holds the run lock.
        settling_stop = (
            to == "stopped" and (args or {}).get("stop_rid") == stopping.rid_of(card) and stopping.pending(card)
            and state["name"] in ("finished", "finished-skipped", "recommended", "revising",
                                  "recorded", "dismissed", "merging", "merged")
        )
        if not settling_stop and not legal(state["name"], to):
            problem(card, "refused", f"{state['name']} > {to}")
            return False
        write_state(card, next={"to": to, "args": args or {}, "n": number, "effects": list(effects),
                                "done": [], "tries": 0, "error": None})
        return finish(card)


def finish(card):
    """Run the effects of the saved move that are not done yet, then store its state. False when one raised (tried again
    by the next call) or the move is past TRIES failed tries."""
    from . import runs, stopping

    with lock(card):
        try:
            state = runs.carry_steps(card).get("state")
        except FileNotFoundError:
            return True
        pending = state.get("next") if isinstance(state, dict) else None
        if pending is None:
            return True
        stop_rid = (pending.get("args") or {}).get("stop_rid")
        if stop_rid == stopping.rid_of(card) and stopping.public(card)["phase"] == "failed":
            return False
        if pending["tries"] >= TRIES:
            return False
        if lost := pending.pop("inflight", None):
            problem(card, "lost", f"{lost} of move {pending['n']} to {pending['to']} may not have happened; muster recover {card} "
                                  f"--resend does it again", redo={"effect": lost, "args": pending["args"], "n": pending["n"]})
            write_state(card, next=pending)
        for name in [e for e in pending["effects"] if e not in pending["done"]]:
            kind, fn = effects.EFFECTS[name]
            try:
                if kind == "once":  # saved first: a crash after this save loses it, and the next finish tells
                    pending["done"].append(name)
                    write_state(card, next={**pending, "inflight": name})
                    fn(card, pending["args"], pending["n"])
                else:
                    fn(card, pending["args"], pending["n"])
                    pending["done"].append(name)
                write_state(card, next=pending)
            except Exception as error:  # noqa: BLE001 - any failure of an effect is the move's error; a kill passes
                pending["tries"] += 1
                pending["error"] = f"{name}: {error}"
                if kind == "once":
                    pending["inflight"] = name  # it may have happened: at most once
                if stop_rid == stopping.rid_of(card):
                    if name == "stop_sessions" and isinstance(error, stopping.Unconfirmed):
                        pending["unconfirmed"] = pending.get("unconfirmed", 0) + 1
                    else:
                        pending.pop("unconfirmed", None)
                    stopping.phase(stop_rid, "failed", pending["error"])
                write_state(card, next=pending)
                if pending["tries"] >= TRIES:
                    problem(card, "failing", f"move {pending['n']} to {pending['to']} failed {pending['tries']} times, last "
                                             f"{pending['error']}; muster recover {card} tries it again", what="move")
                return False
        target = pending["to"]
        if stop_rid == stopping.rid_of(card) and stopping.load(card).get("merged_pr"):
            target = "merged"
        write_state(card, name=target, since=time.time(), count=pending["n"], next=None)
        clear(card, "failing", what="move")
        if next((s["actor"] for s in STATES if s["name"] == pending["to"]), "") is None:  # a run's end: no gh call will mend its rows
            gh = {p.get("what") for p in record(card).get("problems") or [] if str(p.get("what")).startswith("gh ")}
            for what in sorted(gh):  # each gh command's failing row, found by its what
                clear(card, "failing", what=what)
            save_record(card, "tries", {k: v for k, v in (record(card).get("tries") or {}).items() if not k.startswith("gh ")})
        return True


def extra_path(card):
    from . import runs  # lazy: see told_path

    return runs.run_dir(card) / "problems.json"


def record(card):
    """run.json, or problems.json for a card with no run.json ({} when it has neither). Caller holds lock(card)."""
    from . import runs  # lazy: see told_path

    if (runs.run_dir(card) / "run.json").is_file():
        return runs.load(card)
    try:
        got = json.loads(extra_path(card).read_text())
    except (OSError, ValueError):  # missing or unreadable: one bad file must not fail a flush
        return {}
    return got if isinstance(got, dict) else {}


def save_record(card, key, value):
    """Write one of muster.states' keys where record() read it. problems.json is removed once it holds nothing."""
    from . import core, runs  # lazy: see told_path

    if (runs.run_dir(card) / "run.json").is_file():
        runs.save_key(card, key, value)
        return
    data = {k: v for k, v in {**record(card), key: value}.items() if v}
    if data:
        core.save_json(extra_path(card), data)
    else:
        extra_path(card).unlink(missing_ok=True)


def failed(card, what, error, todo, tries=TRIES, path=None):
    """One failed try of the outside command named `what`. From the `tries`th try on, one `failing` row tells the human
    (the same failure keeps one row, its text changing in place) and due() says no for BACKOFF seconds. path: a folder
    whose removal ends the failure (cleanup.clear_gone). Never raises."""
    try:
        with lock(card):
            seen = dict(record(card).get("tries") or {})
            mine = {**seen.get(what, {}), "at": time.time(), "limit": tries, **({"path": path} if path else {})}
            mine["n"] = mine.get("n", 0) + 1
            save_record(card, "tries", {**seen, what: mine})
            if mine["n"] >= tries:
                lines = [x.strip() for x in str(error).splitlines() if x.strip()]
                text = f"{what} keeps failing: {lines[-1][:200] if lines else ''}; {todo}"
                problem(card, "failing", text, what=what)  # found by its what: a new error text replaces the text
    except Exception as err:  # noqa: BLE001 - counting a failure never turns it into a second one
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {what}: {err}")


def due(card, what):
    """False while `what` has failed its limit of tries less than BACKOFF seconds ago. True on any doubt."""
    try:
        t = (record(card).get("tries") or {}).get(what)
        return not (t and t["n"] >= t["limit"] and time.time() - t["at"] < BACKOFF)
    except Exception:  # noqa: BLE001 - when unsure, try
        return True


def worked(card, what):
    """`what` worked: forget its failures and clear its row. Never raises."""
    try:
        rec = record(card)
        if what not in (rec.get("tries") or {}) and not any(
                p["kind"] == "failing" and p.get("what") == what for p in rec.get("problems") or []):
            return
        with lock(card):
            seen = dict(record(card).get("tries") or {})
            seen.pop(what, None)
            save_record(card, "tries", seen)
            clear(card, "failing", what=what)
    except Exception as err:  # noqa: BLE001 - a busy lock must not turn a write that worked into an error
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {what}: {err}")


def same(p, kind, what=None, key=None):
    """Whether the problem row p is of kind and, for each one given, has this what and this key. A row is never found by
    its text: those are words for a person (docs/decisions/2026-12-13-facts-in-fields.md)."""
    return p["kind"] == kind and (what is None or p.get("what") == what) and (key is None or p.get("key") == key)


def problem(card, kind, text, redo=None, key=None, what=None):
    """Record a run problem once in run.json's problems, and its key in told() (status reads both, #392). Every row
    keeps its key: key, or one made from the kind and what or else the text. what: the outside command a failing row
    names (failed), "move" for a move's (finish), OUTSIDE_ROW for outside()'s. A row is found by its kind with its what,
    or else with its key: the same problem keeps one row, its text replaced in place. Never raises after the record."""
    assert kind in PROBLEMS, kind
    with lock(card):
        found = record(card).get("problems") or []
        k = key or f"problem:{kind}:{what or text}"
        mine = next((p for p in found if same(p, kind, what, None if what else k)), None)
        if mine is None:
            save_record(card, "problems", [*found, {"kind": kind, "text": text, "at": time.time(), "key": k,
                                                    **({"what": what} if what else {}),
                                                    **({"redo": redo} if redo else {})}])
        else:
            if mine["text"] != text:  # the same problem, said anew: one row
                save_record(card, "problems", [{**p, "text": text} if p is mine else p for p in found])
            k = mine.get("key", k)
            if k in told(card):
                return  # recorded and told; the key of a recorded row that could not be written is written again
    try:
        if k not in told(card):
            with open(told_path(card), "a") as out:
                out.write(k + "\n")
    except Exception as error:  # noqa: BLE001 - the record is kept; telling never stops a move
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {kind}: {error}")


record_problem = problem  # notify() has a parameter named problem


def clear(card, kind, what=None, key=None):
    """Remove the run problems of one kind (with this what, and this key, for each one given: same), and their keys
    from told(): the same problem again is told again. A run with a run.json also loses the rows an earlier
    problems.json held."""
    from . import core, runs  # lazy: see told_path

    def drop(found):
        hit = [p for p in found if same(p, kind, what, key)]
        return hit, [p for p in found if p not in hit]

    with lock(card):
        hit, rest = drop(record(card).get("problems") or [])
        if hit:
            save_record(card, "problems", rest)
        if (runs.run_dir(card) / "run.json").is_file() and extra_path(card).is_file():
            try:
                extra = json.loads(extra_path(card).read_text())
                more, rest = drop(extra.get("problems") or [])
                data = {k: v for k, v in {**extra, "problems": rest}.items() if v}
                if data and more:
                    core.save_json(extra_path(card), data)
                elif not data:
                    extra_path(card).unlink(missing_ok=True)
                hit += more
            except (OSError, ValueError, AttributeError):  # one bad file must not fail a flush
                pass
        if gone := {p["key"] for p in hit if p.get("key")}:
            if kept := told(card) - gone:
                told_path(card).write_text("".join(k + "\n" for k in sorted(kept)))
            else:
                told_path(card).unlink(missing_ok=True)


def settle(card):
    """What each flush does for a run with a stored state, before its other work. Finishes a move cut off (next set;
    LaunchFailure: the next flush). Moves a run still stored launching to working when it did launch (a kill between
    the two saves)."""
    from . import launcher, runs  # lazy: see told_path

    try:
        run = runs.carry_steps(card)
        state = run.get("state")
        if not isinstance(state, dict) or state.get("name") is None:
            return
        if state.get("next") is not None:
            finish(card)
            state = stored(card)
        if state["next"] is not None:
            return
        if state["name"] == "launching" and runs.load(card).get("launched"):
            move(card, "working")
    except (FileNotFoundError, launcher.LaunchFailure):
        return


ASKS = ("recommended", "finished", "finished-skipped", "revising")  # stored states whose pull request outside() reads
ENDED_ASKS = ("stopped",)  # end states whose pull request can still merge by hand: read at the slow cadence only (#499)
OUTSIDE = "outside muster"  # words in the text of each problem outside() records
OUTSIDE_ROW = "pull request"  # the what of each refused row outside() records: clear() finds the rows by it


def outside(card):
    """Changes no step of muster's made, read once a flush (design: "Changes no step made"). The run's
    card is not read: `muster archive` is the move any > gone. The run's pull request merged on GitHub is the move to
    merged. Closed, or a newer pull request on the branch, has no row in MOVES (#413 #441 #458 #225): a run problem,
    and the stored state stays; it is cleared once the pull request is open again. An end state is skipped, except one
    of ENDED_ASKS (a stopped run whose draft a person merged, #499): read every tenth minute, and only a merge acts (its
    draft closed is how it ends). A working pipeline also acts only on a merge, at the ordinary cadence."""
    from . import core, decisions, publish, pulls, release, runs  # lazy: see told_path

    state = stored(card)
    if state is None or state.get("name") is None:
        return  # no stored state, or unread
    ended = state["name"] in ENDED_ASKS
    if not ended and next((s["actor"] for s in STATES if s["name"] == state["name"]), "") is None:
        return  # an end state (a name no row has is not one)
    if state.get("next") is not None:
        return  # a move cut off: settle finishes it first
    run = runs.load(card)
    queued = state["name"] == "merging" and facts(read(card))["build"] == "queued"  # never during a Merge tap
    working = state["name"] == "working" and run.get("pipeline")
    url = release.pr_of(card, run) if state["name"] in ASKS + ENDED_ASKS or queued or working else None
    if not url:
        return
    now = time.time()
    # ponytail: one gh call a flush for a recommended run, and for the others in their first hour; then every tenth
    # minute, and for an ended run always every tenth minute; a queued merge is read each flush. A webhook would be the upgrade.
    if (ended or state["name"] not in ("recommended", "merging") and now - state["since"] >= 3600) and int(now // 60) % 10:
        return
    try:
        found = pulls.of_branch(run["repo"], run["launch"]["branch"], env=publish.bot_env())
    except core.CommandError:
        return  # GitHub unread: the next flush asks again
    number = int(url.rstrip("/").rsplit("/", 1)[-1])
    mine = next((p for p in found if p["number"] == number), None)
    if mine is None:
        return found
    if queued and mine["state"] == "OPEN" and (
            mine.get("autoMergeRequest") or decisions.queue_state(mine["url"], publish.bot_env()) != "OPEN"):
        return found  # still queued, or not read: the next flush asks again
    newest = max(found, key=lambda p: p["number"])
    with lock(card):  # GitHub took seconds: a Merge tap may have moved the run meanwhile
        again = stored(card)
        if again is None or again.get("name") != state["name"] or again.get("next") is not None:
            return found
        if mine["state"] == "MERGED":
            args = {"url": mine["url"], "head": mine.get("headRefOid"), "base": mine.get("baseRefName")}
            names = ["note_merged"]
            if working:
                if mine.get("url") != url or release.pr_of(card, runs.load(card)) != url:
                    return found
                args.update(close_orchestrator=True, patch={"step": None})
                names = ["close_sessions", "save_step", "note_merged"]
            if move(card, "merged", args, names):
                clear(card, "refused", what=OUTSIDE_ROW)
        elif queued:
            queue_ended(card, mine)
        elif ended or working:
            return found  # only a merge acts on a working or stopped run's draft
        elif newest["number"] != number:
            problem(card, "refused", f"pull request {newest['number']} {newest['state']} {OUTSIDE}: a newer pull request is "
                                     "on the branch; archive the run", what=OUTSIDE_ROW)
        elif mine["state"] == "CLOSED":
            problem(card, "refused", f"pull request {number} CLOSED {OUTSIDE}: reopen the pull request or archive the run",
                    what=OUTSIDE_ROW)
        else:
            clear(card, "refused", what=OUTSIDE_ROW)

    return found


def queue_ended(card, pr):
    """A queued merge whose pull request is still not merged: GitHub dropped the queue (open) or the pull request closed.
    The same moves as a refused Merge: merging > recommended with a fresh build request, merging > finished. Caller holds
    lock(card), and calls it only for a pull request that is no longer queued (decisions.queue_state)."""
    from . import decisions

    req = next((r for r in decisions.for_run_card(card, "build")
                if r["status"] == "done" and decisions.result_of(r) == "queued"), None)
    if req is None:
        return
    end = [[req["id"], ["done"], "failed", decisions.ended_as(None, decisions.QUEUE_ENDED)]]
    if pr["state"] == "CLOSED":
        move(card, "finished-skipped" if decisions.skipped_pipeline(card) else "finished", {"end": end}, ["end_request"])
    else:
        why = "GitHub dropped the queued merge (its checks failed, or the queue was cancelled)"
        move(card, "recommended", {"end": end, "request": decisions.fresh_request(req, why)},
             ["end_request", "make_request"])
