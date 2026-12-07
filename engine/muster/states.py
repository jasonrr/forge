"""states: the one table of the states a Sandboxed run can be in (design docs/decisions/2026-12-07-one-run-state.md).
STATES and MOVES say what should be legal, not what the code does today: where the code differs there is an issue, named
in a comment on the line that differs. A run's state is worked out from its records each time and stored nowhere.
name() is pure. Nothing here repairs or stops a run."""
import json
import time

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
    "change": ("none", "waiting", "deploying", "live", "not-live", "rolled-back"),  # its release change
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
        {"kind": ("R",), "card": ("blocked",), "launched": ("yes",), "step": ("none",), **FRESH}),
    row("stopped", None, None, {"kind": PIPE, "card": ("blocked",), "step": ("stopped",)}),
    row("recorded", None, None, unbuilt=385),
    row("dismissed", None, None, {"kind": ("P", "D"), "card": ("done",), "step": ("left",)}),
    row("deciding-merge", "agent", 600,
        {"kind": ("P",), "card": ("ready",), "launched": ("yes",), "step": ("build",),
         "build": ("none", "open", "waiting"), "change": ("none",)}),
    row("finished", "coordinator", 3600,
        {"card": ("done",), "step": AFTER, "build": NO_BUILD, "revising": ("no",), "change": ("none",)}),
    row("finished-skipped", "human", None,
        {"kind": ("P",), "card": ("blocked",), "step": ("finished",), "build": NO_BUILD, "change": ("none",)}),
    row("recommended", "human", None, {"card": HELD, "step": AFTER, "build": ("open",), "change": ("none",)}),
    row("revising", "session", 900,
        {"card": ("done",), "step": AFTER, "build": NO_BUILD, "revising": ("yes",), "change": ("none",)}),
    row("merging", "engine", 600,
        {"card": HELD, "step": AFTER, "build": ("executing",), "change": ("none",)},
        {"kind": ("P",), "card": ("ready",), "step": ("build",), "build": ("executing",), "change": ("none",)}),
    row("merged", "human", None,
        {"card": HELD, "step": AFTER, "build": ("merged",), "change": ("none",)},
        {"card": HELD, "step": AFTER, "change": ("waiting", "rolled-back")}),
    row("releasing", "engine", None, {"card": HELD, "step": AFTER, "change": ("deploying",)}),
    row("live", "cleanup", None, {"card": HELD, "step": AFTER, "change": ("live",)}),
    row("not-live", "human", None, {"card": HELD, "step": AFTER, "change": ("not-live",)}),
]

# (from, to, the rule: when the move is allowed and what is true after it). A move that is not here is illegal.
# The live check does not check moves: that needs a stored last state (issue #388). Tests and the manual read this.
MOVES = [
    ("launching", "working", "The brief reached the agent. After: launched is saved."),
    ("launching", "launch-failed", "The launch raised. After: the run card is blocked, kind capability."),
    ("launch-failed", "launching", "The human ran recover."),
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
    ("finished", "recommended", "recommend passed its refusal checks: the pull request is open, not a draft, at the "
                                "reviewed head."),
    ("finished-skipped", "recommended", "The same, and the human asked for it."),
    ("recommended", "merging", "A Merge tap, or the merge rule. The refusal checks run again; GitHub says it can merge."),
    ("recommended", "revising", "A Send back tap. After: the feedback reached the agent."),
    ("recommended", "finished", "The pull request's head moved from outside, or the human answered Leave open. After: "
                                "the old request is stale and, for a moved head, a new review card exists (issue #377)."),
    ("revising", "finished", "The worktree's head differs from the reviewed head and Verify passes. After: a review "
                             "card for the new head."),
    ("revising", "asking", "The role ended its turn with a blocked note."),
    ("merging", "merged", "GitHub says merged, read back. After: the request is done; the Activate card exists when "
                          "the change needs activation."),
    ("merging", "recommended", "GitHub refused, or its answer could not be read. After: a new open build request "
                               "exists, for a human tap as for the rule (issue #378)."),
    ("merged", "releasing", "Release now. The commit's CI run passed (issue #379); the move is a fast-forward."),
    ("merged", "gone", "No deploy branch: the cleanup pass, after its quiet time."),
    ("releasing", "live", "The deploy run ended and the live check passed, or there is none."),
    ("releasing", "not-live", "The deploy run failed, or the live check failed three times over five minutes."),
    ("not-live", "releasing", "A fix or a roll back merged, and Release moved again."),
    ("not-live", "gone", "The human answered Dismiss it (issue #385; the code's Leave it), and the cleanup pass ran."),
    ("live", "gone", "The cleanup pass's own rules."),
    ("finished", "gone", "The cleanup pass's own rules."),
    ("any", "gone", "The human archived the run card by hand. A live session after that is a problem."),
]

WORDS = {"kind": "kind", "card": "run card", "launched": "launched", "step": "pipeline step", "ask": "open question",
         "build": "build request", "revising": "revision due", "change": "release change"}


STEP = {**dict.fromkeys(("debug", "plan", "plan-review", "coder", "review", "branch-review", "branch-fix",
                         "branch-rereview", "conclude", "root-cause", "land"), "work"),
        "build": "build", "finished": "finished", "stopped": "stopped", "left": "left"}
CHANGE = {"merged": "waiting", "asked": "waiting", "held": "waiting", "deploying": "deploying", "live": "live",
          "released": "live", "not-live": "not-live", "rolled-back": "rolled-back", "never": "none", "closed": "none"}
BUILD = {"open": "open", "answered": "open", "failed": "ended", "stale": "ended"}


def build_fact(pj, requests):
    """The build fact: its newest build request, or waiting when the run's own agent chose to merge."""
    if pj is not None and pj.get("merging"):
        return "waiting"  # at yolo pipeline.build_merge waits for GitHub's checks
    r = next((r for r in requests if r.get("kind") == "build"), None)
    if r is None:
        return "none"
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
    """The eight facts of FACTS, read down from the records read() returns."""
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
    from . import decisions, pipeline, progress, release, runs  # lazy: these import this module's neighbours

    directory = runs.run_dir(card)
    try:
        run = json.loads((directory / "run.json").read_text())
    except FileNotFoundError:
        run = None
    pj = pipeline.load(card) if pipeline.path(card).is_file() else None
    reqs = decisions.for_run_card(card) if requests is None else requests.get(card, [])
    times = progress.mtimes(card)
    files = [directory / "run.json", pipeline.path(card)]
    for r in reqs:
        live = decisions.root() / f"{r['id']}.json"
        files.append(live if live.is_file() else decisions.root() / "archive" / f"{r['id']}.json")
    stamps = [f.stat().st_mtime for f in files if f.is_file()] + list(times.values())
    return {"card": board.get(card), "run": run, "pipeline": pj, "requests": reqs, "change": release.of(card),
            "times": times, "wait": run is not None and bool(runs.wait_card(directory)),
            "changed": max(stamps, default=0.0)}


def limit(state, facts):
    """The seconds this state may stay unchanged for this run, or None. Four states depend on a fact."""
    if state["name"] == "deciding-merge" and facts["build"] == "waiting":
        return 3600  # the merge waits for GitHub's checks for as long as release.WAIT_MAX allows
    if state["name"] == "asking":
        return 600 if facts["ask"] == "agent" else None  # a human has no limit; the run's own agent does
    if state["name"] == "finished" and facts["build"] == "left-open":
        return None  # the human answered Leave open
    if state["name"] == "revising" and facts["ask"] != "no":
        return None  # the role is blocked and a wait card asks the human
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
