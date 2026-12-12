"""states: the one table of the states a Sandboxed run can be in (design docs/decisions/2026-12-07-one-run-state.md).
STATES and MOVES say what should be legal, not what the code does today: where the code differs there is an issue, named
in a comment on the line that differs. A run's state is stored in run.json's "state", and move() is its one writer. name() reads the state from the records
each time; it is the check (settle, sweep), and a difference is a run problem."""
import contextlib
import json
import time

from . import effects  # fills the registry whenever states is imported

EFFECTS = effects.EFFECTS  # move()'s parameter `effects` hides the module there

# What the records are read down to (facts, below). name() takes one value of each.
FACTS = {
    "kind": ("P", "R", "C", "D"),  # a plan, design or bug run; a role run; a conflict run; a debugger run after Not live
    "card": ("ready", "blocked-capability", "blocked", "done", "archived"),  # the run card
    "launched": ("yes", "no"),
    "step": ("none", "work", "build", "finished", "stopped", "left"),  # none: a role run has no pipeline step
    "ask": ("no", "human", "agent"),  # an open question or wait card of the run, and who holds it
    "build": ("none", "open", "waiting", "executing", "merged", "queued", "left-open", "sent-back", "ended"),
    # ^ its newest build request; waiting: at yolo the merge is chosen and waits for GitHub's checks
    "revising": ("yes", "no"),  # a send-back reached the agent and no review of a new head followed
    "change": ("none", "waiting", "unreleased", "deploying", "live", "not-live", "rolled-back"),  # its release change
    "review": ("due", "none"),  # due: a pull request waits for the coordinator's review
}
PIPE = ("P", "C", "D")
AFTER = ("none", "finished")  # the step of a run whose work ended
HELD = ("done", "blocked")  # its run card: blocked is a finished run with skipped work
NO_BUILD = ("none", "ended", "sent-back", "left-open")
FRESH = {"build": ("none",), "change": ("none",)}  # before any pull request is ready


def row(name, actor, limit, *when, unbuilt=None):
    """One state: who acts next (None: an end state), the seconds it may stay unchanged (None: no limit), and the
    mixes of facts that are this state, each a dict of fact -> allowed values (a fact it leaves out may be anything).
    unbuilt: the issue whose fix lets the records show this state."""
    return {"name": name, "actor": actor, "limit": limit, "when": list(when), "unbuilt": unbuilt}


STATES = [
    row("gone", None, None, {"card": ("archived",)}),
    row("launching", "engine", 600,
        {"card": ("ready",), "launched": ("no",), "step": ("none", "work"), "ask": ("no",), "revising": ("no",), **FRESH}),
    row("launch-failed", "human", None, {"card": ("blocked-capability",), "step": ("none", "work"), **FRESH}),
    row("working", "session", 900,
        {"card": ("ready",), "launched": ("yes",), "step": ("none", "work"), "ask": ("no",), "revising": ("no",), **FRESH}),
    row("asking", "human", None,
        {"card": ("ready",), "launched": ("yes",), "step": ("none", "work"), "ask": ("human", "agent"), **FRESH},
        {"kind": ("R",), "card": ("blocked",), "launched": ("yes",), "step": ("none",), **FRESH},
        # a role that revises after a send back and ends blocked: the run card stays done and a wait card asks the human
        {"card": ("done",), "step": AFTER, "build": NO_BUILD, "revising": ("yes",), "ask": ("human", "agent"),
         "change": ("none",)}),
    row("stopped", None, None, {"kind": PIPE, "card": ("blocked",), "step": ("stopped",),
                                "build": tuple(b for b in FACTS["build"] if b != "merged")}),
    row("recorded", None, None, unbuilt=385),
    row("dismissed", None, None, {"kind": ("P", "D"), "card": ("done",), "step": ("left",)}),
    row("deciding-merge", "agent", 600,
        {"kind": ("P",), "card": ("ready",), "launched": ("yes",), "step": ("build",),
         "build": ("none", "open", "waiting", "sent-back"), "change": ("none",)}),
    row("finished", "coordinator", 3600,
        {"card": ("done",), "step": AFTER, "build": NO_BUILD, "revising": ("no",), "change": ("none",)}),
    row("finished-skipped", "human", None,
        {"kind": ("P",), "card": ("blocked",), "step": ("finished",), "build": NO_BUILD, "change": ("none",)}),
    row("recommended", "human", None, {"card": HELD, "step": AFTER, "build": ("open", "waiting"), "change": ("none",)}),
    row("revising", "session", 900,
        {"card": ("done",), "step": AFTER, "build": NO_BUILD, "revising": ("yes",), "ask": ("no",), "change": ("none",)}),
    row("merging", "engine", 600,
        {"card": HELD, "step": AFTER, "build": ("executing", "queued"), "change": ("none",)},
        {"kind": ("P",), "card": ("ready",), "step": ("build",), "build": ("executing", "queued"), "change": ("none",)}),
    row("merged", "human", None,
        {"card": HELD, "step": AFTER, "build": ("merged",), "change": ("none",)},
        {"card": HELD, "step": AFTER, "change": ("waiting", "rolled-back")},
        {"kind": PIPE, "card": ("blocked",), "step": ("stopped",), "build": ("merged",)}),  # a stopped run's draft merged by hand (#499)
    row("not-released", None, None, {"card": HELD, "step": AFTER, "change": ("unreleased",)}),
    # twice release.DEPLOY_WAIT: the release pass has its own limit first, so this tells only when that pass itself is not running
    row("releasing", "engine", 7200, {"card": HELD, "step": AFTER, "change": ("deploying",)}),
    row("live", "cleanup", None, {"card": HELD, "step": AFTER, "change": ("live",)}),
    row("not-live", "human", None, {"card": HELD, "step": AFTER, "change": ("not-live",)}),
]

MERGED_OUTSIDE = ("The pull request was merged outside muster (states.outside reads GitHub). After: its open build request is "
                  "stale and a done one reads merged.")

# (from, to, the rule: when the move is allowed and what is true after it). A move that is not here is illegal: move()
# refuses it and records a run problem. Each row has a walk in tests/test_state_walk.py.
MOVES = [
    ("launching", "working", "The brief reached the agent. After: launched is saved."),
    ("launching", "launch-failed", "The launch raised. After: the run card is blocked, kind capability."),
    ("launch-failed", "working", "The human ran recover. After: the session started, launched is saved, and the run card "
                                 "is unblocked. The run is never seen in launching again."),
    ("working", "working", "The step's own check passed. After: the next step's sessions are recorded before they start."),
    ("working", "asking", "A stop with its code, a blocked note, or an idle role run. After: the question, request and "
                          "wait card all exist."),
    ("working", "finished", "The last step passed, the pull request is ready and read back, the run card is done. "
                            "After: verdict.head is the pull request's head."),
    ("working", "finished-skipped", "As finished, with a task or review skipped. After: the pull request is a draft "
                                    "and the run card is blocked."),
    ("working", "deciding-merge", "The mode is yolo and the verdict is clean."),
    ("working", "gone", "A conflict run only: it pushed its merge, or the pull request moved on."),
    ("asking", "working", "The answer is Retry, Skip or the human's own words. After: the request is done, the wait "
                          "card is archived, and request, why, code and decision are cleared."),
    ("asking", "stopped", "The answer is Stop. After: sessions are closed."),
    ("asking", "recorded", "Root cause question, answer Record it (issue #385). After: the root cause is on the run's "
                           "issue, or on a new issue."),
    ("asking", "dismissed", "Root cause question, answer Dismiss it (issue #385; the code's Leave it). After: nothing "
                            "is built and nothing is recorded."),
    ("launching", "stopped", "The human stops the run (issue #386). After, as for the answer Stop."),
    ("working", "stopped", "The human stops the run (issue #386). After: sessions are closed, the run card is blocked, "
                           "a pull request stays a draft, the work so far is kept."),
    ("deciding-merge", "stopped", "The human stops the run (issue #386). After, as for the answer Stop."),
    ("deciding-merge", "merging", "The run's own agent chose to merge."),
    ("deciding-merge", "finished", "The run's own agent gave the choice to the human. After: the run card is done."),
    ("deciding-merge", "revising", "At yolo the run's own agent sent it back, and the send-back reached the agent. After: the run card is done and the revision is due, with no review touch."),
    ("finished", "recommended", "recommend passed its refusal checks: the pull request is open, not a draft, at the "
                                "reviewed head."),
    ("finished", "revising", "A send-back retried after its first delivery failed reached the agent. After: the feedback request is done and the revision is due."),
    ("finished-skipped", "recommended", "The same, and the human asked for it."),
    ("recommended", "merging", "A Merge tap, or the merge rule. The refusal checks run again; GitHub says it can merge."),
    ("recommended", "revising", "A Send back tap. After: the feedback reached the agent."),
    ("recommended", "finished", "The pull request's head moved from outside, or the human answered Leave open. After: "
                                "the old request is stale and, for a moved head, a new review card exists (issue #377)."),
    ("revising", "finished", "The worktree's head differs from the reviewed head and Verify passes. After: a review "
                             "card for the new head."),
    ("revising", "finished", "The agent was nudged once and stopped again with no new commit, at the head sent back: it "
                             "judged nothing needs to change. After: a review card for that same head, and no revision "
                             "is due."),
    ("revising", "asking", "The role ended its turn with a blocked note, or a stalled revision's nudge was not delivered "
                           "and adhoc.stalled opened a wait card."),
    ("asking", "revising", "The human answered a role that asked during a revision, and the agent goes on with the "
                           "revision. After: the note's wait card is closed."),
    ("merging", "merged", "GitHub says merged, read back. After: the request is done; the Activate card exists when "
                          "the change needs activation."),
    ("merging", "recommended", "GitHub refused, or its answer could not be read. After: a new open build request "
                               "exists, for a human tap as for the rule (issue #378)."),
    ("merging", "finished", "A Merge tap its refusal check stopped (the pull request closed, its head moved, a draft), or a recover that cannot read GitHub. After: the build request failed, and no fresh card follows."),
    ("merging", "finished-skipped", "The same, for a run whose human skipped work (issue #492): the stored state follows the records."),
    ("merged", "releasing", "Release now. The commit's CI run passed (issue #379); the move is a fast-forward."),
    ("merged", "not-released", "A Don't release tap on a release request that lists the change: its own, a newer change's, or the standing one. Or the release pass, with no tap, for a change enrolled after such a tap named its commit. After: the change is unreleased and no standing request names it."),
    ("not-released", "releasing", "A later release moved the deploy branch past its commit. After: the change is deploying."),
    ("merged", "gone", "No deploy branch: the cleanup pass, after its quiet time."),
    ("releasing", "live", "The deploy run ended and the live check passed, or there is none."),
    ("releasing", "not-live", "The deploy run failed, or the live check failed three times over five minutes."),
    ("not-live", "merged", "A roll back deployed. After: the change is rolled-back and waits to be released again."),
    ("not-live", "live", "A fix from another run deployed, and the live check passed."),
    ("not-live", "gone", "The human answered Dismiss it (issue #385; the code's Leave it), and the cleanup pass ran."),
    ("not-released", "gone", "The cleanup pass's own rules."),
    ("live", "gone", "The cleanup pass's own rules."),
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
    ("any", "gone", "The human archived the run card by hand, or answered Stop the run to a blocked coder's question. A live session after that is a problem."),
]

WORDS = {"kind": "kind", "card": "run card", "launched": "launched", "step": "pipeline step", "ask": "open question",
         "build": "build request", "revising": "revision due", "change": "release change", "review": "review"}


STEP = {**dict.fromkeys(("debug", "plan", "plan-review", "coder", "review", "branch-review", "branch-fix",
                         "branch-rereview", "conclude", "root-cause", "land"), "work"),
        "build": "build", "finished": "finished", "stopped": "stopped", "left": "left"}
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
        return BUILD.get(r["status"], r["status"])  # a status nobody knows: name() calls it illegal
    outcome = r.get("outcome") or ""
    # ponytail: a request keeps no field for "merged"; the outcome's first words are the only record (issue #388)
    if outcome.startswith("✅ Merged"):
        return "merged"
    if outcome.startswith("⏳ Merge queued"):
        return "queued"
    a = r.get("answer") or {}
    return "left-open" if a.get("action") == "nothing" and "text" not in a else "sent-back"


def facts(rec):
    """The nine facts of FACTS, read down from the records read() returns."""
    from . import sendback  # lazy: keeps states free of other muster modules at import

    run, pj, card = rec["run"] or {}, rec["pipeline"], rec["card"]
    revision = sendback.state(rec["times"])
    if pj is not None and pj.get("request"):
        mine = next((r for r in rec["requests"] if r.get("id") == pj["request"]), {})
        ask = "agent" if mine.get("holder") else "human"
    else:
        ask = "human" if rec["wait"] or revision == "blocked" else "no"
    if card is None:
        card_fact = "archived"
    elif card.get("status") == "blocked" and card.get("block_kind") == "capability":
        card_fact = "blocked-capability"
    else:
        card_fact = card.get("status")
    change = rec["change"]
    return {
        "kind": "C" if run.get("lands") else "D" if run.get("deploy") else "P" if pj is not None else "R",
        "card": card_fact,
        "launched": "yes" if run.get("launched") else "no",
        "step": "none" if pj is None else STEP.get(pj["step"], pj["step"]),
        "ask": ask,
        "build": build_fact(pj, rec["requests"]),
        "revising": "no" if revision is None else "yes",
        "change": "none" if change is None else CHANGE.get(change["state"], change["state"]),
        "review": "due" if "review" in rec["times"] and not rec["resolved"] else "none",
    }


def grouped():
    """Every run card -> its requests (open and archived, newest first): one read for all runs."""
    from . import decisions  # lazy: see facts

    out = {}
    for r in sorted(decisions.read_all(False) + decisions.read_all(True), key=lambda r: r.get("created_at", 0),
                    reverse=True):
        if r.get("run_card"):
            out.setdefault(r["run_card"], []).append(r)
    return out


def read(card, board, requests=None):
    """One run's records: the run card from board, run.json, pipeline.json, its requests, release change, activity
    times, whether a wait card is open and when any of them last changed."""
    from . import (  # lazy: they import this module's neighbours
        conversation,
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
        live = decisions.root() / f"{r['id']}.json"
        files.append(live if live.is_file() else decisions.root() / "archive" / f"{r['id']}.json")
    change = release.of(card)
    if change and change.get("repo"):  # a release that moves several changes writes this file, and none of an older change's own
        files.append(release.path(change["repo"]))
    stamps = [f.stat().st_mtime for f in files if f.is_file()] + list(times.values())
    return {"card": board.get(card), "run": run, "pipeline": pj, "requests": reqs, "change": change, "times": times,
            "resolved": bool(progress.resolved_at(card, conversation.load(card))),
            "wait": run is not None and bool(runs.wait_card(directory)),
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


def name(facts, age=0.0):
    """(state, who acts next, problem) for one mix of facts whose records last changed age seconds ago. problem is
    None, "illegal" (no state fits, or a value no table knows: then the first two are None) or "stuck" (the state's
    limit passed)."""
    known = all(facts.get(k) in FACTS[k] for k in FACTS)
    found = [s for s in STATES if known and any(all(facts[k] in v for k, v in alt.items()) for alt in s["when"])]
    if len(found) != 1:
        return None, None, "illegal"
    state, most = found[0], limit(found[0], facts)
    return state["name"], state["actor"], "stuck" if most is not None and age >= most else None


def said(state, problem, facts, age):
    """The problem as one line a person reads."""
    if problem == "stuck":
        return f"{state} for {int(age // 60)} min with nobody to act"
    return "No run state fits: " + ", ".join(f"{WORDS[k]} {facts.get(k)}" for k in FACTS)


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
    ("recorded", None): "root cause recorded, no change made",
    ("dismissed", None): "dismissed, no change made",
    ("deciding-merge", "agent"): "the run's own agent decides the merge",
    ("finished", "coordinator"): "the coordinator is reviewing the pull request",
    ("finished", None): "finished, nothing to decide",
    ("finished-skipped", "human"): "finished with skipped work: your decision",
    ("recommended", "human"): "reviewed: the merge is your decision",
    ("recommended", "engine"): "it merges by itself once its checks pass",
    ("revising", "session"): "an agent is revising after a send back",
    ("merging", "engine"): "merging",
    ("merged", "human"): "merged: the release is your decision",
    ("merged", "cleanup"): "merged",
    ("not-released", None): "merged, not released",
    ("releasing", "engine"): "releasing",
    ("live", "cleanup"): "live",
    ("not-live", "human"): "not live: your decision",
}


def why(state, actor):
    """One short line for a state and the actor acts() gave, or None for a pair the table does not have."""
    return WHY.get((state, actor))


SETTLE = 120  # s the records must be unchanged before an illegal mix is told: taps and hooks write between a flush's reads


def key(card, state, problem):
    """The notice card's idempotency key."""
    return f"state:{card}:{problem}" + (f":{state}" if problem == "stuck" else "")


def told_path(card):
    from . import runs  # lazy: runs.flush calls this module

    return runs.run_dir(card) / "state-told"


def told(card):
    """The keys already told for this run. A notice card the human archives is not found again by its key, so this file
    stops the same problem posting a new card each minute. It is the only thing this feature stores."""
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


def check(card, board, now, requests=None, confirm=True):
    """(state, who acts next, problem, facts, age) for one Sandboxed run, or None for a run this check does not cover:
    one with full access, or one cleanup retired. problem: None, "illegal", "stuck", "orphan" (a pipeline.json with no
    run.json) or "open-agent" (the run card is archived and an agent still works). confirm=False reads no multiplexer:
    a stuck session is then not confirmed, and an open agent is not looked for."""
    from . import runs  # lazy: runs.flush calls this module

    try:
        run = json.loads((runs.run_dir(card) / "run.json").read_text())
    except FileNotFoundError:
        run = None
    if run is not None and (not (run.get("pipeline") or run.get("role")) or (run.get("retired") or {}).get("archived")):
        return None
    rec = read(card, board, requests)
    age = now - rec["changed"]
    if rec["run"] is None:
        if not (runs.run_dir(card) / "pipeline.json").is_file():  # left by the old code (#380)
            return None
        return None, None, "orphan" if age >= SETTLE else None, {}, age
    found = facts(rec)
    state, actor, problem = name(found, age)
    if found["kind"] in ("C", "D"):  # their rows are in the table; their check is issue #387
        problem = None
    elif problem == "illegal" and age < SETTLE:
        problem = None
    elif problem == "stuck" and actor == "session":
        if confirm and key(card, state, problem) not in told(card) and live(rec["run"], rec["pipeline"], True):
            problem = None  # an agent works, or the multiplexer could not say: unknown is never stuck
    elif state == "gone" and confirm:
        told_ = key(card, state, "open-agent") in told(card)  # a told row never waits for the age again: no flap
        if (age >= SETTLE or told_) and live(rec["run"], rec["pipeline"], told_):  # unknown keeps a told row
            problem = "open-agent"
    return state, actor, problem, found, age


def truth(card, got):
    """check()'s tuple with the stored name as the state for a run that has one: that row's actor, and stuck when the
    row's limit (limit(), on the read facts) has passed since the records last changed. got itself for a run with no
    stored name (no state, an old run's string, or unread). The read state stays the check (settle, sweep)."""
    state = stored(card)
    if got is None or state is None or state.get("name") is None:
        return got
    row_ = next((s for s in STATES if s["name"] == state["name"]), None)
    if row_ is None:  # a stored name no row has (a later muster's, a hand edit): the read state stands
        return got
    most = limit(row_, got[3]) if got[3] else row_["limit"]
    if got[2] in ("orphan", "open-agent"):
        problem = got[2]
    else:
        problem = "stuck" if most is not None and got[4] >= most else None
    return state["name"], row_["actor"], problem, got[3], got[4]


def notify(card, run, state, problem, facts, age):
    """Post the notice card for a problem, once: the key is kept in told(). Never raises."""
    try:
        from . import cards, core  # lazy: see told_path

        who = f"{run['repo'].split('/')[-1]} · {run.get('branch') or card}" if run and run.get("repo") else card
        title, line = {
            "illegal": (f"{who}: the run's records disagree",
                        said(state, problem, facts, age) + ". Nothing will move this run."),
            "stuck": (f"{who}: nothing is moving this run", said(state, problem, facts, age) + "."),
            "orphan": (f"{who}: a run with no run record",
                       "There is a pipeline.json with no run.json. No flush reads this run."),
            "open-agent": (f"{who}: archived, but an agent is still open",
                           "The run card is archived and an agent of this run still works. Close its terminal."),
        }[problem]
        k = key(card, state, problem)
        if problem in ("orphan", "open-agent"):  # a run problem: status shows it where the notice card reaches no one
            return record_problem(card, problem, f"{title}. {line}", key=k)
        if k in told(card):
            return
        worktree = (run or {}).get("worktree") or "none"
        cards.post(cards.TELL, card, k, title, f"{line}\nrun card {card}\nworktree {worktree}\n{core.PROVENANCE}",
                   line[:200])
        with open(told_path(card), "a") as out:
            out.write(k + "\n")
    except Exception as error:  # noqa: BLE001 - telling never stops a flush
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {problem}: {error}")


def board():
    from . import config, core, files_backend, hermes_private  # lazy: see told_path

    if config.standalone:  # leaves out archived cards: a missing card reads as archived
        return {c["id"]: c for c in files_backend.cards(config.settings["board"]) if c["status"] != "archived"}
    # Hermes: no comments, the check never reads them (status.cards runs kanban show for each blocked card)
    return {card: {"id": card, "status": status, "block_kind": kind}
            for card, _, status, _, kind in hermes_private.task_rows(core.board_db())}


QUIET_EVENTS = ("tool", "stop", "prompt")  # the agent's own events; never beat: a pi/omp heartbeat goes on while a command hangs


def quiet(card, got, now):
    """The time of the run's last tool, turn end or prompt when the run reads working and that time is progress.QUIET s
    or more ago, else None. got: check()'s tuple. It reads neither the heartbeat nor the multiplexer: a hung command
    keeps both busy (design docs/decisions/2026-12-11-a-quiet-working-run-tells-the-human.md). A conflict or debugger
    run is left out, as check() leaves it (issue #387)."""
    from . import progress  # lazy: see told_path

    if not got or got[0] != "working" or (got[3] or {}).get("kind") in ("C", "D"):
        return None
    times = progress.mtimes(card)
    last = max((times[k] for k in QUIET_EVENTS if k in times), default=None)
    return last if last is not None and now - last >= progress.QUIET else None


def quiet_text(last):
    """The quiet row's text. It names no age, so the same quiet spell keeps one row and one notice card."""
    from . import progress  # lazy: see told_path

    return (f"working, but no tool event, turn end or prompt since {progress.hm(last)} "
            f"({progress.QUIET // 60} min or more): a command may hang. Look at the agent's terminal.")


def sweep(now=None):
    """Check every run folder once and tell the human of each problem found, and of a working run gone quiet (quiet()).
    A row of orphan, open-agent or quiet ends when the next check no longer finds it."""
    from . import runs  # lazy: see told_path

    now = time.time() if now is None else now
    folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir())  # first: a run launched later waits a sweep
    cards = board()
    requests = grouped()
    for directory in folders:
        try:
            got = check(directory.name, cards, now, requests)
            if got and got[2]:
                try:
                    run = json.loads((directory / "run.json").read_text())
                except FileNotFoundError:
                    run = None
                notify(directory.name, run, got[0], got[2], got[3], got[4])
            for kind in ("orphan", "open-agent"):  # the next check no longer finds it: its row ends
                if (not got or got[2] != kind) and any(p["kind"] == kind for p in record(directory.name).get("problems") or []):
                    clear(directory.name, kind)
            last = quiet(directory.name, got, now)
            if last is not None:  # a row, apart from check(): live() and the heartbeat must not hide it
                # the stuck notice's key: one hang is one card, whichever of the two is told first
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
    return {**run, "state": {"name": "launching", "since": time.time(), "count": 0, "next": None}}


ENDS_REVIEWS = ("merged", "gone")  # a move to one of these ends every review card of the run: nothing is left to review (#434)


def legal(name, to):
    return any(row[:2] in ((name, to), ("any", to)) for row in MOVES) or (name, to) in DIFFERS_MOVES


def move(card, to, args=None, effects=(), wait=0):
    """Move the run to `to`, running effects (names of effects.EFFECTS) in order: next is saved before the first, so a
    move cut off is finished by finish(). True once moved, False when refused or not finished yet, None for a run with
    no stored state (its effects ran, nothing recorded). Raises launcher.LaunchFailure when the lock stays busy."""
    from . import runs  # lazy: see told_path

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
        if (pending := state.get("next")) is not None:
            if to in ("gone", "stopped"):  # a stuck move never blocks an archive, a cleanup or a stop
                problem(card, "dropped", f"move {pending['n']} to {pending['to']} dropped for {to}: {pending['error']}")
                write_state(card, next=None)
            elif not finish(card):
                return False
            elif pending["to"] == to:  # the retried move was the cut-off one: it is done, not asked for again
                return True
            state = stored(card)
        if not legal(state["name"], to):
            problem(card, "refused", f"{state['name']} > {to}")
            return False
        write_state(card, next={"to": to, "args": args or {}, "n": state["count"] + 1, "effects": list(effects),
                                "done": [], "tries": 0, "error": None})
        return finish(card)


def finish(card):
    """Run the effects of the saved move that are not done yet, then store its state. False when one raised (tried again
    by the next call) or the move is past TRIES failed tries."""
    with lock(card):
        pending = (stored(card) or {}).get("next")
        if pending is None:
            return True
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
                write_state(card, next=pending)
                if pending["tries"] >= TRIES:
                    problem(card, "failing", f"move {pending['n']} to {pending['to']} failed {pending['tries']} times, last "
                                             f"{pending['error']}; muster recover {card} tries it again")
                return False
        write_state(card, name=pending["to"], since=time.time(), count=pending["n"], next=None)
        clear(card, "failing", start="move ")
        if next((s["actor"] for s in STATES if s["name"] == pending["to"]), "") is None:  # a run's end: no gh call will mend its rows
            clear(card, "failing", start="gh ")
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
                found = record(card).get("problems") or []
                old = [p for p in found if p["kind"] == "failing" and p["text"].startswith(f"{what} ")]
                if not any(p["text"] == text for p in old):
                    if old:  # the same failure with a new error text: one row and one notice card, the text replaced
                        save_record(card, "problems", [
                            {**p, "text": text, "key": p.get("key") or f"problem:failing:{p['text']}"} if p is old[0] else p
                            for p in found])
                    else:
                        problem(card, "failing", text)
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
                p["kind"] == "failing" and p["text"].startswith(f"{what} ") for p in rec.get("problems") or []):
            return
        with lock(card):
            seen = dict(record(card).get("tries") or {})
            seen.pop(what, None)
            save_record(card, "tries", seen)
            clear(card, "failing", start=f"{what} ")
    except Exception as err:  # noqa: BLE001 - a busy lock must not turn a write that worked into an error
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {what}: {err}")


def problem(card, kind, text, redo=None, key=None):
    """Record a run problem once in run.json's problems and tell the human with one notice card. Never raises after the
    record: status shows the record wherever no notice card reaches anyone (#392)."""
    assert kind in PROBLEMS, kind
    with lock(card):
        found = record(card).get("problems") or []
        k = key or f"problem:{kind}:{text}"
        mine = next((p for p in found if p["kind"] == kind and p["text"] == text), None)
        if mine is None:
            save_record(card, "problems", [*found, {"kind": kind, "text": text, "at": time.time(),
                                                    **({"redo": redo} if redo else {}), **({"key": key} if key else {})}])
        elif (mine.get("key") or k) in told(card):
            return  # recorded and told; a recorded row whose notice card failed is posted again
    try:
        from . import cards  # lazy: see told_path

        if k not in told(card):
            cards.post(cards.TELL, card, k, f"Run {card}: {kind}", f"{text}\nrun card {card}", text[:200])
            with open(told_path(card), "a") as out:
                out.write(k + "\n")
    except Exception as error:  # noqa: BLE001 - the record is kept; telling never stops a move
        with contextlib.suppress(Exception):
            from . import core

            core.log("states", f"{card} {kind}: {error}")


record_problem = problem  # notify() has a parameter named problem


def clear(card, kind, part="", start=""):
    """Remove the run problems of one kind (whose text holds part), and their keys from told(): the same problem
    again is told again (start: the text must also begin with it). A card with a run.json also loses the rows an earlier problems.json held."""
    from . import core, runs  # lazy: see told_path

    def drop(found):
        hit = [p for p in found if p["kind"] == kind and part in p["text"] and p["text"].startswith(start)]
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
        if gone := {p.get("key") or f"problem:{kind}:{p['text']}" for p in hit}:
            if kept := told(card) - gone:
                told_path(card).write_text("".join(k + "\n" for k in sorted(kept)))
            else:
                told_path(card).unlink(missing_ok=True)


def settle(card, cards):
    """What each flush does for a run with a stored state, before its other work. Finishes a move cut off (next set;
    LaunchFailure: the next flush). Moves a run still stored launching to working when it did launch (a kill between
    the two saves). Compares the stored name with the one the records read: a difference on a live run is a run problem
    of kind "differs", cleared when they agree again. cards: board(), read once per flush."""
    from . import launcher, runs  # lazy: see told_path

    try:
        state = stored(card)
        if state is None or state.get("name") is None:
            return
        if state.get("next") is not None:
            finish(card)
            state = stored(card)
        if state["next"] is not None:
            return
        if state["name"] == "launching" and runs.load(card).get("launched"):
            move(card, "working")
            state = stored(card)
        # a name no row has is not an end: compared, it is told as differs
        if state["next"] is not None or next((s["actor"] for s in STATES if s["name"] == state["name"]), "") is None:
            return  # an end state is not compared: its records are cleaned up
        if runs.pending(card):  # a hook's event waits: the records are ahead of the stored state until it is drained
            return
        got = check(card, cards, time.time(), None, confirm=False)
        read = name(got[3], 0)[0] if got and got[3] else None
        if read is not None and read != state["name"]:
            if time.time() - state["since"] >= SETTLE:  # told only when it lasts: a move's writes land one by one
                problem(card, "differs", f"stored {state['name']}, read {read}")
        else:
            clear(card, "differs")
    except launcher.LaunchFailure:
        return


ASKS = ("recommended", "finished", "finished-skipped", "revising")  # stored states whose pull request outside() reads
ENDED_ASKS = ("stopped",)  # end states whose pull request can still merge by hand: read at the slow cadence only (#499)
OUTSIDE = "outside muster"  # in the text of each problem outside() records


def outside(card, cards):
    """Changes no step of muster's made, read once a flush (design: "Changes no step made"). The run card archived by
    hand is the move any > gone. The run's pull request merged on GitHub is the move to merged. Closed, or a newer pull
    request on the branch, has no row in MOVES (#413 #441 #458 #225): a run problem, and the stored state stays; it is
    cleared once the pull request is open again. An end state is skipped, except one of ENDED_ASKS (a stopped run whose
    draft a person merged, #499): read every tenth minute, and only a merge acts (its draft closed is how it ends).
    cards: board(), read once per flush."""
    from . import cards as cards_  # lazy: see told_path; renamed, the parameter is cards
    from . import core, pulls, release, runs

    state = stored(card)
    if state is None or state.get("name") is None:
        return  # no stored state, or unread
    ended = state["name"] in ENDED_ASKS
    if not ended and next((s["actor"] for s in STATES if s["name"] == state["name"]), "") is None:
        return  # an end state (a name no row has is not one)
    if (cards.get(card) or {}).get("status", "archived") == "archived":  # board() leaves archived cards out
        try:  # confirmed by one read of the card itself: gone is an end, and a board read can miss a card
            archived = cards_.status(card) == "archived"
        except core.CommandError:
            archived = False  # unknown to the board: not a hand Archive
        if archived:
            move(card, "gone")  # drops a stuck move, as for any archive
        return
    if state.get("next") is not None:
        return  # a move cut off: settle finishes it first
    run = runs.load(card)
    queued = state["name"] == "merging" and facts(read(card, cards))["build"] == "queued"  # never during a Merge tap
    url = release.pr_of(card, run) if state["name"] in ASKS + ENDED_ASKS or queued else None
    if not url:
        return
    now = time.time()
    # ponytail: one gh call a flush for a recommended run, and for the others in their first hour; then every tenth
    # minute, and for an ended run always every tenth minute; a queued merge is read each flush. A webhook would be the upgrade.
    if (ended or state["name"] not in ("recommended", "merging") and now - state["since"] >= 3600) and int(now // 60) % 10:
        return
    try:
        found = pulls.of_branch(run["repo"], run["launch"]["branch"])
    except core.CommandError:
        return  # GitHub unread: the next flush asks again
    number = int(url.rstrip("/").rsplit("/", 1)[-1])
    mine = next((p for p in found if p["number"] == number), None)
    if mine is None:
        return
    newest = max(found, key=lambda p: p["number"])
    with lock(card):  # GitHub took seconds: a Merge tap may have moved the run meanwhile
        again = stored(card)
        if again is None or again.get("name") != state["name"] or again.get("next") is not None:
            return
        if mine["state"] == "MERGED":
            if move(card, "merged", {"url": mine["url"], "head": mine.get("headRefOid"), "base": mine.get("baseRefName")},
                    ["note_merged"]):
                clear(card, "refused", OUTSIDE)
        elif queued:
            queue_ended(card, mine)
        elif ended:
            return  # a stopped run's draft closed, or a newer pull request: the run is meant to end
        elif newest["number"] != number:
            problem(card, "refused", f"pull request {newest['number']} {newest['state']} {OUTSIDE}: a newer pull request is "
                                     "on the branch; archive the run")
        elif mine["state"] == "CLOSED":
            problem(card, "refused", f"pull request {number} CLOSED {OUTSIDE}: reopen the pull request or archive the run")
        else:
            clear(card, "refused", OUTSIDE)


def queue_ended(card, pr):
    """A queued merge whose pull request is still not merged: GitHub dropped the queue (open) or the pull request closed.
    The same moves as a refused Merge: merging > recommended with a fresh build request, merging > finished. Caller holds
    lock(card). A pull request still queued is left."""
    from . import decisions

    req = next((r for r in decisions.for_run_card(card, "build")
                if r["status"] == "done" and (r.get("outcome") or "").startswith("⏳ Merge queued")), None)
    if req is None:
        return
    end = [[req["id"], ["done"], "failed", {"outcome": "Merge queued, then GitHub did not merge it"}]]
    if pr["state"] == "CLOSED":
        move(card, "finished-skipped" if decisions.skipped_pipeline(card) else "finished", {"end": end}, ["end_request"])
    elif not pr.get("autoMergeRequest"):
        why = "GitHub dropped the queued merge (its checks failed, or the queue was cancelled)"
        move(card, "recommended", {"end": end, "request": decisions.fresh_request(req, why)},
             ["end_request", "make_request"])


def adopt(card):
    """Give a Sandboxed run that was live at the deploy its first stored state, read from its records: None, with an
    unread problem, when no single row fits. Skipped while another holder has the lock: the next flush adopts it."""
    from . import launcher, pipeline, runs  # lazy: see told_path

    try:
        run = runs.load(card)
    except FileNotFoundError:
        return
    if isinstance(run.get("state"), dict) or not (run.get("pipeline") or run.get("role")):
        return
    try:
        with lock(card):
            if stored(card) is not None:
                return
            if repair := getattr(pipeline, "repair", None):
                repair(card)
            got = check(card, board(), time.time(), None, confirm=False)
            if got is None:
                return  # one cleanup retired
            name_ = name(got[3], 0)[0] if got[3] else None
            write_state(card, name=name_, since=time.time(), count=0, next=None)
            if name_ is None:
                problem(card, "unread", f"records read {got[2]}")
    except launcher.LaunchFailure:
        return
