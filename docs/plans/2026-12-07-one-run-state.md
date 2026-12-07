# One run state for a Sandboxed run

Goal: a table of the states a Sandboxed muster run can be in, a check in the flush that tells the human once when a run's records fit no state or when nobody acts on a run for too long, and the same answer in `muster status --json`. Phase 1 of the design: plan, design, bug and role runs.

**Design:** `docs/decisions/2026-12-07-one-run-state.md`

Branch: `feat/one-run-state`

Verify the whole feature: `bash scripts/test-engine.sh && node --test herdr/mods/forge/contract.test.js && node --test home/*.test.js && bash hooks/glossary.test.sh`

Rules for every task. Code paths are relative to the repository root; the engine is under `engine/`, and `engine/AGENTS.md` binds every change there. Run engine tests only as `bash scripts/test-engine.sh tests/<file>.py` from the repository root (the script changes into `engine/`; never run pytest from the root). The design's tables were approved row by row by the human: **no task may change `FACTS`, `STATES` or `MOVES` from what Task 1 gives.** If a table row looks wrong, stop and report it. Followed: `docs/decisions/2026-12-04-notice-cards.md` (cards go through `cards.post`), `docs/decisions/2026-12-03-pipeline-stop-codes.md`, `docs/decisions/2026-11-21-standalone-muster.md`; `docs/learnings.md` lines 334 (guard a side step with `except Exception` and log it), 421 (a read that raises must not freeze the flush), 519 (a closed run never gets `advance` again), 633.

## Task 1
**The tables and the pure `name()`**

**Exists because:** without one table in code, "which mixes of records are legal" stays in people's heads, which is the defect the design fixes.

**Model:** sonnet

**Files:** new `engine/muster/states.py`; new `engine/tests/test_states.py`. Gives Task 2 and Task 3: `FACTS`, `STATES`, `MOVES`, `name(facts, age)`, `said(state, problem, facts, age)`. Module style follows `engine/muster/sendback.py` (a docstring that says what the module owns; one-sentence function docstrings; no import of another muster module at the top of the file).

**Steps, test first.**

1. Write `engine/tests/test_states.py` with these tests (they fail: the module does not exist). Two mixes are used below. The working mix is `{"kind": "P", "card": "ready", "launched": "yes", "step": "work", "ask": "no", "build": "none", "revising": "no", "change": "none"}`. The finished mix is the working mix with `card="done"` and `step="finished"`.
   - `test_no_mix_fits_two_states`: for every element of `itertools.product(*states.FACTS.values())`, build `dict(zip(states.FACTS, values))` and assert that at most one entry of `states.STATES` has an alternative that matches it (an alternative matches when `facts[k] in allowed` for each of its keys).
   - `test_each_alternative_names_its_state`: for each state and each of its alternatives, search the same product for the first mix (as a dict, `dict(zip(states.FACTS, values))`) that this alternative matches; assert there is one and that `states.name(mix)[0]` is the state's name.
   - `test_a_state_that_is_not_an_end_names_who_acts_next`: the states whose `actor` is `None` are exactly `gone`, `stopped`, `recorded`, `dismissed`.
   - `test_an_unbuilt_state_has_an_issue_and_no_alternative`: exactly one state has `unbuilt` set (`recorded`, 385) and its `when` is empty; every other state has at least one alternative.
   - `test_moves_join_states`: every `from` and `to` in `MOVES` is a state name or, for `from` only, `"any"`; every state with an actor has at least one move whose `from` is its name.
   - `test_illegal_mixes`, parametrized; each gives `(None, None, "illegal")`: (a) the working mix with `card="done"`; (b) the working mix with `step="finished"`; (c) the finished mix with `build="queued"`; (d) the working mix with `step="conclude"` (a value that is not in `FACTS["step"]`); (e) the working mix with `card="blocked"`.
   - `test_stuck`: working mix, `age=899` gives problem `None`; `age=900` gives `("working", "session", "stuck")`. Working mix with `ask="human"` (asking), `age=10**6` gives `None`; with `ask="agent"`, `age=600` gives `"stuck"`. Finished mix, `age=3600` gives `"stuck"`; with `build="left-open"` gives `None`. Finished mix with `revising="yes"` (revising), `age=900` gives `"stuck"`; with `ask="human"` too gives `None`. Working mix with `step="build"` (deciding-merge), `age=600` gives `"stuck"`; with `build="waiting"` too, `age=600` gives `None` and `age=3600` gives `"stuck"`.
   - `test_said`: `states.said(None, "illegal", <working mix with card="done">, 0)` contains `"No run state fits"` and `"run card done"`; `states.said("working", "stuck", <working mix>, 960)` contains `"working for 16 min"`.
2. Write `engine/muster/states.py` with exactly this content:

~~~python
"""states: the one table of the states a Sandboxed run can be in (design docs/decisions/2026-12-07-one-run-state.md).
STATES and MOVES say what should be legal, not what the code does today: where the code differs there is an issue, named
in a comment on the line that differs. A run's state is worked out from its records each time and stored nowhere.
name() is pure. Nothing here repairs or stops a run."""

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
~~~

3. Run the tests; all pass. If `test_no_mix_fits_two_states` fails, do not edit the table: stop and report the mix and the two states.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py`

## Task 2
**Read a run's records down to facts**

**Exists because:** `name()` takes eight small facts; without one function that reads the five records down to them, each caller would read the records its own way.

**Model:** sonnet

**Files:** `engine/muster/states.py` (add `STEP`, `CHANGE`, `facts(rec)`, `read(card, board)`), `engine/tests/test_states.py` (add tests). Takes from Task 1: `FACTS`. Gives Task 3 and Task 4: `grouped()`, and `read(card, board, requests=None)` returning the dict `rec` below, and `facts(rec)` returning a dict with the eight keys of `FACTS`. An import of another muster module goes **inside** the function that needs it, with a `# lazy:` comment, as `engine/muster/progress.py:216` and `engine/muster/status.py:50` do (a top-level import would cycle). `json` and `time` are imported at the top.

`rec` is `{"card": <the run card's dict from the board map, or None>, "run": <run.json as a dict, or None>, "pipeline": <pipeline.json as a dict, or None>, "requests": <the run's requests, newest first>, "change": <what release.of(card) returns>, "times": <what progress.mtimes(card) returns>, "wait": <bool>, "changed": <float, epoch seconds>}`.

**Steps, test first.**

1. Tests. Build each world with the helpers `engine/tests/test_status.py` lines 21-60 already has (`card`, `adhoc_run`, `pipeline_run`, `ask`) and its `home` fixture (line 16): import them with `from tests.test_status import ...`, as `engine/tests/test_pipeline_runs.py` lines 16-17 imports `from tests.test_runs` (naming `home` in the import makes the fixture usable here). `pipeline_run(cid, tasks)` writes a run with `role="coder"`, `pipeline=True` and step `review` and does not set `launched`: save `launched: True` into its `run.json` afterwards with `core.save_json`. For a role run use `adhoc_run(cid, branch, role="coder", launched=True)` (no `pipeline` key and no `pipeline.json`). Make the board map as `{c["id"]: c for c in status.cards()}`. Tests of `states.facts(states.read(cid, board))`:
   - a pipeline run at step `review`, card ready, `launched: True` in `run.json`: the result equals the working mix of Task 1;
   - the same after `ask(cid)` with `pipeline.json`'s `request` set to that request's id: `ask == "human"`; with `holder="orchestrator"` saved on the request: `"agent"`;
   - a role run (`run.json` with `role: "coder"`, no `pipeline` key, no `pipeline.json`): `kind == "R"`, `step == "none"`;
   - `run.json` with a truthy `lands`: `"C"`; with a truthy `deploy`: `"D"`;
   - a card id the board map does not hold: `card == "archived"`; a blocked card whose `block_kind` is `"capability"`: `"blocked-capability"`; any other blocked card: `"blocked"`;
   - `pipeline.json` with `"step": "brand-new"`: `step == "brand-new"` and nothing raises;
   - `build`, one case each, with build requests made as the `build` helper of `engine/tests/test_decisions.py` makes them and then saved with the fields named: status `open` gives `"open"`; `answered` gives `"open"`; `executing` with `intent={"action": "merge"}` gives `"executing"`; `executing` with `intent={"action": "send-back"}` gives `"open"`; `done` with an `outcome` that starts `"✅ Merged"` gives `"merged"`; `done` with an `outcome` that starts `"⏳ Merge queued"` gives `"queued"`; `done` with `answer={"action": "nothing"}` gives `"left-open"`; `done` with `answer={"action": "send-back"}` gives `"sent-back"`; `stale` gives `"ended"`; `failed` gives `"ended"`; no build request gives `"none"`; `pipeline.json` with a truthy `merging` gives `"waiting"` whatever the requests are; with two build requests the newer one decides;
   - `revising`: with the activity file `revision` newer than `review`: `"yes"`; older: `"no"` (write the files under `progress.activity(cid)` and set their times with `os.utime`);
   - `change`: monkeypatch `release.of` to return `{"state": s}`: `merged`, `asked`, `held` give `"waiting"`; `deploying` gives `"deploying"`; `live`, `released` give `"live"`; `not-live` gives `"not-live"`; `rolled-back` gives `"rolled-back"`; `never`, `closed` give `"none"`; `None` (no change) gives `"none"`; an unknown word gives that word;
   - `read` for a run folder with `pipeline.json` and no `run.json`: `rec["run"] is None` and `rec["pipeline"]` is the dict; `rec["changed"]` equals the newest mtime among `run.json`, `pipeline.json`, the activity files and the run's request files (set them with `os.utime` and compare).
2. Implement in `states.py`. The two maps:

~~~python
STEP = {**dict.fromkeys(("debug", "plan", "plan-review", "coder", "review", "branch-review", "branch-fix",
                         "branch-rereview", "conclude", "root-cause", "land"), "work"),
        "build": "build", "finished": "finished", "stopped": "stopped", "left": "left"}
CHANGE = {"merged": "waiting", "asked": "waiting", "held": "waiting", "deploying": "deploying", "live": "live",
          "released": "live", "not-live": "not-live", "rolled-back": "rolled-back", "never": "none", "closed": "none"}
~~~

   `facts(rec)`, in this order:
   - `run = rec["run"] or {}`, `pj = rec["pipeline"]`.
   - `kind`: `"C"` if `run.get("lands")`, else `"D"` if `run.get("deploy")`, else `"P"` if `pj is not None`, else `"R"`.
   - `card`: `"archived"` when `rec["card"] is None`; `"blocked-capability"` when its `status` is `"blocked"` and its `block_kind` is `"capability"`; else its `status`.
   - `launched`: `"yes"` when `run.get("launched")`, else `"no"`.
   - `step`: `"none"` when `pj is None`, else `STEP.get(pj["step"], pj["step"])`.
   - `revision = sendback.state(rec["times"])` (`engine/muster/sendback.py:26`); `revising` is `"yes"` when it is not `None`, else `"no"`.
   - `ask`: when `pj` has a truthy `request`: `"agent"` if the request in `rec["requests"]` with that `id` has a truthy `holder`, else `"human"`. Otherwise `"human"` when `rec["wait"]` or `revision == "blocked"`, else `"no"`.
   - `build`: `"waiting"` when `pj` has a truthy `merging` (at yolo the run's own agent chose to merge and `pipeline.build_merge` waits for GitHub's checks). Else take the first request in `rec["requests"]` whose `kind` is `"build"` (the list is newest first); none gives `"none"`. By its `status`: `open` or `answered` gives `"open"`; `executing` gives `"executing"` when `(r.get("intent") or {}).get("action") == "merge"`, else `"open"`; `failed` or `stale` gives `"ended"`; `done` gives `"merged"` when `(r.get("outcome") or "").startswith("✅ Merged")`, `"queued"` when it starts with `"⏳ Merge queued"`, `"left-open"` when `a = r.get("answer") or {}` has `a.get("action") == "nothing" and "text" not in a` (the same test as `engine/muster/conflicts.py:94`), else `"sent-back"`. Put this comment above the two `startswith` tests: `# ponytail: a request keeps no field for "merged"; the outcome's first words are the only record (issue #388)`.
   - `change`: `"none"` when `rec["change"] is None`, else `CHANGE.get(s, s)` with `s = rec["change"]["state"]`.

   `read(card, board, requests=None)`: lazy-import `decisions, pipeline, progress, release, runs`. `directory = runs.run_dir(card)`. `run`: `json.loads((directory / "run.json").read_text())`, or `None` on `FileNotFoundError` only. `pipeline`: `pipeline.load(card)` when `pipeline.path(card).is_file()` (`engine/muster/pipeline.py` lines 599-603), else `None`. `requests`: `requests[card]` when the argument `requests` is given (a dict of run card to that run's requests, newest first; a card it does not hold has none), else `decisions.for_run_card(card)` (`engine/muster/decisions.py:172`; open and archived, newest first). Add `grouped()` beside it: one pass that returns that dict for every run, built from the same two reads `for_run_card` makes (read its body at `decisions.py` lines 172-176 and group by `run_card` where it filters, keeping its newest-first order). Test: `states.grouped()[cid] == decisions.for_run_card(cid)` for two runs with requests, one of them archived. `change`: `release.of(card)` (`engine/muster/release.py:161`). `times`: `progress.mtimes(card)`. `wait`: `bool(runs.wait_card(directory))` (`runs.wait_card` in `engine/muster/runs.py` reads the wait marker `runs/<card>/<core.WAIT_KIND>`; an empty marker is a cleared one). When `run` is `None`, `wait` is `False`. `changed`: the newest `st_mtime` among `directory / "run.json"`, `pipeline.path(card)`, the values of `times`, and each request's file (`decisions.root() / f"{id}.json"`, else `decisions.root() / "archive" / f"{id}.json"`, as `engine/muster/decisions.py` lines 79-97 store them); skip a file that is missing; `0.0` when none exists. `card`: `board.get(card)`.
3. Run the tests.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py`

## Task 3
**The sweep: check each Sandboxed run in the flush and tell the human once**

**Exists because:** a table nobody runs finds nothing; the flush is the one job that sees every run each minute.

**Model:** sonnet

**Files:** `engine/muster/states.py` (add `SETTLE`, `told`, `live`, `check`, `notify`, `sweep`), `engine/muster/runs.py` (one call), `engine/tests/conftest.py` (one autouse fixture), `engine/tests/test_states.py`, `engine/tests/test_notice_cards.py` (add `"states"` to the parametrize list at about line 84, the modules that must import first with no cycle). Takes from Task 2: `read`, `facts`; from Task 1: `name`, `said`. Gives Task 4: `check`, `told`, `key`. Gives Task 5: `notify` as the one place a problem is told, and `SETTLE`.

Interfaces:
- `check(card, board, now, requests=None, confirm=True)` returns `None` for a run the check does not cover, else the tuple `(state, actor, problem, facts, age)` where `problem` is `None`, `"illegal"`, `"stuck"`, `"orphan"` or `"open-agent"`. `confirm=False` (status uses it) makes no multiplexer read.
- `key(card, state, problem)` is the notice card's idempotency key: `f"state:{card}:{problem}"`, plus `f":{state}"` when the problem is `stuck`.
- `told(card)` returns the set of keys already told for this run, read from the file `runs/<card>/state-told` (one key a line; a missing file is an empty set). A notice card the human archives is not found again by its key (`engine/muster/files_backend.py:121` skips archived cards), so without this file the same problem would post a new card every minute. This file is the only thing this feature stores, and it is not the run's state.
- `notify(card, run, state, problem, facts, age)` posts the notice card and returns nothing; it never raises. `run` is the run's `run.json` dict or `None`.
- `sweep(now=None)` checks every folder under `runs.runs_dir()`.

**Steps, test first.**

1. In `engine/tests/conftest.py`, beside `flush_once` (about line 80), add an autouse fixture `state_problems(monkeypatch)`: `told = []`; `monkeypatch.setattr(states, "notify", lambda card, run, state, problem, facts, age: told.append((card, state, problem, facts)))`; `yield told` (import `states` with `from muster import states`, as the file imports `runs` and `pipeline`). So no existing test gets a new card on its board. The same fixture also holds a module-level set `NO_SWEEP = set()` in `conftest.py`: when `request.module.__name__` is in it, the fixture replaces `states.sweep` with a function that does nothing (the fixture takes `request` too). In `engine/tests/test_states.py`, read `REAL = states.notify` at import time of the test module, and give the tests that need the real function a fixture `real_notify(monkeypatch, state_problems)` that does `monkeypatch.setattr(states, "notify", REAL)`.
2. Tests (files backend: the `home` fixture and helpers of `engine/tests/test_status.py`; read cards back with `files_backend.cards(config.settings["board"])`, where a card's idempotency key is its `key` field; pass `now` to `sweep` and `check` to age a run, computed from `states.read(cid, board)["changed"]`):
   - a working pipeline run (card ready, `launched: True`, step `coder`), `now = changed + 1`: `states.sweep(now)` tells nothing;
   - the same run with its run card set to `done` and `now = changed + 121`: with `real_notify`, one new card exists whose idempotency key is `state:<cid>:illegal`, its status is `done`, and its body holds `run card done`, `pipeline step work` and `core.PROVENANCE`; a second `sweep` makes no second card; after the card is archived (`core.kanban("archive", id)`) a third `sweep` still makes none, and `states.told(cid)` holds the key;
   - the same mix with `now = changed + 60`: nothing is told;
   - a working run with `now = changed + 901` and `states.live` monkeypatched to return `False`: told `"stuck"` with state `"working"`; with `real_notify` the card's key is `state:<cid>:stuck:working`; with `live` returning `True`: nothing; once told (the key is in `states.told(cid)`), `check` returns `"stuck"` without calling `live`; `check(..., confirm=False)` never calls `live` and returns `"stuck"`;
   - a finished run (card done, step `finished`, `launched: True`), `now = changed + 3601`: told `"stuck"`, and `states.live` is never called (its actor is the coordinator);
   - `run.json` with neither `pipeline` nor `role` (a run with full access) in an illegal mix, aged: nothing; `run.json` with `lands` in an illegal mix, aged: nothing (issue #387); `run.json` with `retired: {"archived": True}`: `check` returns `None` and `states.read` is never called;
   - a folder with `pipeline.json` and no `run.json`, `now = changed + 121`: told `"orphan"`; `now = changed + 1`: nothing;
   - a Sandboxed run whose card id the board map does not hold, not retired, `now = changed + 121`, `live` returning `True`: told `"open-agent"`; `live` returning `False`: nothing; `now = changed + 1` with `live` returning `True`: nothing;
   - `sweep` lists the run folders before it reads the board: a run folder made after the listing is not checked (monkeypatch `status.cards` to create a second run's folder when called; that run is not told);
   - two runs, `states.read` monkeypatched to raise `ValueError` for the first: the second is still checked, and `runs.log_path().read_text()` (as `engine/tests/test_runs.py` reads the log) holds the first card's id;
   - `runs.flush()` calls `states.sweep` once (monkeypatch it with a counter), and a `sweep` that raises `RuntimeError` does not make `flush` raise.
3. Implement in `states.py`:
   - `SETTLE = 120  # s the records must be unchanged before an illegal mix is told: taps and hooks write between a flush's reads`.
   - `live(run, pj, unknown)`: whether an agent of the run is working. Call the multiplexer as the code already does: for a pipeline run, for each record `rec` in `pj["sessions"]` and, when `pj.get("orchestrator")` is a record with a `pane`, for it too (`engine/muster/pipeline.py` about line 691 walks both): `multiplexers.of(rec).agent(rec["pane"])` (as `turn_ended`, `pipeline.py` about line 960); for a role run: `multiplexers.of(run.get("launch")).agent(run["pane"])` (as `reconcile`, `engine/muster/adhoc.py` about line 285), when `run` has a `pane`. `multiplexers.of(...).agent(...)` returns `None` (the agent is gone) or a dict with `agent_status`. Return `True` when any agent's `agent_status` is `"working"`; return `unknown` when a call raises `core.CommandError`; else `False`. No sessions and no pane: `False`.
   - `check`, exactly:

~~~python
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
        if rec["pipeline"] is None:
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
    elif state == "gone" and confirm and age >= SETTLE and live(rec["run"], rec["pipeline"], False):
        problem = "open-agent"
    return state, actor, problem, found, age
~~~

   - `notify(card, run, state, problem, facts, age)`, following `notice` in `engine/muster/release.py` (lines 115-127) but with `cards.TELL`. `who` is the last part of `run["repo"]` after `/`, then `" · "`, then `run.get("branch") or card`, when `run` has a `repo`; else `card`. Title and first line by problem:
     - `illegal`: title `f"{who}: the run's records disagree"`; line `said(state, problem, facts, age) + ". Nothing will move this run."`
     - `stuck`: title `f"{who}: nothing is moving this run"`; line `said(state, problem, facts, age) + "."`
     - `orphan`: title `f"{who}: a run with no run record"`; line `"There is a pipeline.json with no run.json. No flush reads this run."`
     - `open-agent`: title `f"{who}: archived, but an agent is still open"`; line `"The run card is archived and an agent of this run still works. Close its terminal."`

     Key: `key(card, state, problem)`. When the key is in `told(card)`, return at once: nothing is posted. Body: the line, then a new line and `run card {card}`, then a new line and `worktree {worktree}` with `worktree = (run or {}).get("worktree") or "none"`, then a new line and `core.PROVENANCE`. Call `cards.post(cards.TELL, card, key, title, body, line[:200])`, and when it returns without raising, append the key and a new line to `runs/<card>/state-told`. Wrap the whole body of `notify` in `try` / `except Exception as error:  # noqa: BLE001 - telling never stops a flush`, and log with `core.log("states", f"{card} {problem}: {error}")` inside its own `contextlib.suppress(Exception)` (learning line 334). `cards`, `core` are lazy imports inside the function.
   - `sweep(now=None)`: lazy-import `runs, status`; `now = time.time() if now is None else now`. In this order: `folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir())` first (a run launched after this line is left for the next sweep, so its card cannot be missing from the board read that follows); then `board = {c["id"]: c for c in status.cards()}` (one read of the board for every run, `engine/muster/status.py:10`; it leaves out archived cards, so a missing card reads as archived); then `requests = grouped()` (one read of the requests for every run). For each `directory` in `folders`: `got = check(directory.name, board, now, requests)`; when `got` and `got[2]`: read `run.json` again for `notify` (`None` when the file is missing) and call `notify(directory.name, run, got[0], got[2], got[3], got[4])`. Each run goes in its own `try` / `except Exception as error:  # noqa: BLE001 - one run's check never hides another's` that logs `runs.log(f"{directory.name} state check: {error}")` and goes on. Call `notify` by its module-level name, so the conftest fixture's replacement is the one called.
   - `engine/muster/runs.py`, in `flush`: after the `for directory in sorted(...)` loop ends and still inside the `with open(runs_dir() / "flush.lock", "w") as lock:` block (so before `release.tick()`), add:

~~~python
        try:
            from . import states  # lazy: states reads the board through status, which imports runs

            states.sweep()
        except Exception as error:  # noqa: BLE001 - the state check never stops a flush
            log(f"state check: {error}")
~~~

4. Run the Verify command. If a test outside `test_states.py` fails only because the sweep's own read of the board is a call that test counts, do not change what the test expects and do not change `sweep`: add that test module's `__name__` to `NO_SWEEP` in `conftest.py` with a comment saying which count it protects, and name the module in your report. Any other failure outside `test_states.py`: stop and report it.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py tests/test_runs.py tests/test_notice_cards.py tests/test_pipeline_runs.py`

## Task 4
**`muster status --json` shows the run state and the problem**

**Exists because:** the human chose that a problem also shows in status and in both Homes, and Home shows a run's `text`.

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/hermes.json`, `engine/tests/contract/status/release.json`, `herdr/mods/forge/contract.test.js`, `docs/muster/reference.md`. Takes from Task 3: `states.check(card, board, now, requests, confirm)`, `states.told`, `states.key`; from Task 2: `states.grouped`; from Task 1: `states.said`. Status shows a problem only when it holds now **and** the sweep already told it (its key is in `states.told(card)`): so status and the notice cards never disagree, status makes no multiplexer read, and a test fixture that is only old does not grow a new line of text.

**Steps, test first.**

1. Tests in `engine/tests/test_status.py`: (a) a working pipeline run's entry (card ready, `launched: True`, step `coder`) has `run_state == "working"` and `problem is None`, and its `text` is what it was before this task; (b) a pipeline run at step `coder` (`launched: True`) whose card is `blocked` with no block kind, read with `status.snapshot(now=<changed + 121>)`: before any sweep, `run_state is None` and `problem is None` and `text` is unchanged; after `states.sweep(<the same now>)` with the real `notify`, `problem` starts with `"No run state fits"` and `text` ends with `" · " + problem`; (b2) `states.live` monkeypatched to raise `AssertionError`: `status.snapshot` never calls it; (c) a run with full access (no `pipeline`, no `role`): both are `None`; (d) `states.check` monkeypatched to raise `ValueError`: the entry is still returned and both are `None`.
2. `engine/muster/status.py`: `entry(card, rec, file, now, waits)` (its one caller is `snapshot`, line 83) takes two more arguments, `board` (the map of card id to card) and `requests` (`states.grouped()`, read once in `snapshot`); `snapshot` passes `{c["id"]: c for c in live}` and that dict. In `entry`, after `text` is final (after the "nothing has run `muster flush`" words are added): `run_state = problem = None`; then in a `try`: lazy-import `states`; `got = states.check(card, board, now, requests, confirm=False)`; when `got`: `run_state = got[0]`; when `got[2]` and `states.key(card, got[0], got[2]) in states.told(card)`: `problem` is `states.said(got[0], got[2], got[3], got[4])` for `illegal` and `stuck`, the text `"a pipeline.json with no run.json"` for `orphan`, and `"archived, but an agent is still open"` for `open-agent`; then `text += f" · {problem}"`. `except runs.ERRORS as error: runs.log(f"{card} status state: {error}")`. Add the two keys **after** `"release"` in the returned dict: `"run_state": run_state, "problem": problem`.
3. The three fixtures: add `"run_state"` and `"problem"` as the last two keys of every run object, with the values `status.snapshot()` gives in the three worlds `files_world`, `hermes_world` and `release_world` of `engine/tests/test_status.py` (lines 61, 74, 87; `engine/tests/test_contract.py` lines 90-100 builds them and compares shapes only, so print the two values from a throwaway test and delete it). `problem` is `null` in each. `run_state` is a string or `null` as the world gives it. `herdr/mods/forge/contract.test.js` about line 74: add `"run_state", "problem"` at the end of the `RUN` array. No API number changes (`core.API` stays 3: the change adds fields and renames none; the rule is `docs/decisions/2026-11-29-forge-muster-merge.md` line 237). `docs/muster/reference.md` near line 595 ("A run's keys are …"): add `run_state` (the run's state from `engine/muster/states.py`; null when no state fits or the run has full access) and `problem` (one line, or null).
4. Run the Verify command, then `node --test home/*.test.js` and `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js`; all pass.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_states.py && node --test herdr/mods/forge/contract.test.js`

## Task 5
**Tie the table to the code: no existing test may end in an illegal mix, and no new step may skip the table**

**Exists because:** a table that no test compares with the real steps can describe code that does not exist; and an agent that adds a step in `pipeline.py` without reading the table must get a red test.

**Model:** sonnet

**Files:** `engine/tests/conftest.py`, new `engine/tests/state_known.py`, `engine/tests/test_states.py`. Takes from Task 3: the `state_problems` fixture and `states.SETTLE`.

**Steps, test first.**

1. `engine/tests/test_states.py`, two drift tests. `test_every_pipeline_step_is_in_the_table`: `set(pipeline.STEPS) | {"finished", "stopped", "left"} == set(states.STEP)` (`pipeline.STEPS` is the dict near the end of `engine/muster/pipeline.py`, about line 2413). `test_every_request_status_is_read`: `set(decisions.OPEN) | set(decisions.TERMINAL) == {"open", "answered", "executing", "done", "failed", "stale"}` (the six that `states.facts` reads; a new status fails here until `facts` and the design handle it).
2. New `engine/tests/state_known.py` with two dicts. `KNOWN = {}` maps a test's node id (`request.node.nodeid`) to an issue number: the test ends in a mix that is illegal because of a hole the design lists (#377 a stale build request and no new review card, #378, #380, #381 a run card moved by hand, #382, #383 a queued merge, #384, #385, #386). `ARTIFICIAL = {}` maps a node id to one sentence: the test writes records no run can have (a half-built fixture, a monkeypatched step). The module's docstring states both rules, and that the fix for an issue removes its `KNOWN` lines.
3. `engine/tests/conftest.py`, change `state_problems` to take `request` too: also `monkeypatch.setattr(states, "SETTLE", 0)`; after the `yield`: `illegal = [t for t in told if t[2] in ("illegal", "orphan")]`. When `illegal` is not empty and `request.node.nodeid` is in neither dict: `pytest.fail` with the card, the facts, and this text: "add this test to KNOWN with its issue, or to ARTIFICIAL with the reason (tests/state_known.py); if the mix is legal and a real run reaches it, the table is wrong: stop and report". When the node id is in a dict and `illegal` is empty: `pytest.fail("no longer illegal: remove it from tests/state_known.py")`. `stuck` and `open-agent` never fail a test. The tests of `test_states.py` tell on purpose, so that module defines its own autouse fixture with the same name, which pytest takes over conftest's: `@pytest.fixture(autouse=True)` / `def state_problems(monkeypatch):` / `told = []` / `monkeypatch.setattr(states, "notify", lambda card, run, state, problem, facts, age: told.append((card, state, problem, facts)))` / `yield told` (no `SETTLE` change, no failure after the test). `real_notify` keeps depending on it.
4. Run the whole engine suite once: `bash scripts/test-engine.sh` (about 190 s). For each failing test decide which dict it belongs in and add it. Rules: never edit `FACTS`, `STATES`, `MOVES`, `STEP`, `CHANGE`, `facts` or `name` here; never change what an existing test asserts. How to sort a failing test: it is `ARTIFICIAL` when the test wrote `run.json`, `pipeline.json`, a request or a card by hand, or monkeypatched a step, so that the records skip something a real launch writes (name what is skipped in the sentence, for example "run.json written with no launched"); it is `KNOWN` when the test drove muster's own functions (`adhoc.launch_run`, `runs.flush`, `pipeline.advance`, a `decisions` answer) to that mix and the mix is one of the listed holes; anything else (muster's own functions reach a mix that is not a listed hole) is a defect of the approved table or a new hole: stop and report the test, the facts and the path. The build's reviewer reads every `ARTIFICIAL` sentence. When done, report the size of each dict and every node id in `KNOWN` with its issue.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py tests/test_runs.py tests/test_pipeline_runs.py tests/test_pipeline_loop.py tests/test_outside_push.py tests/test_revision_retry.py tests/test_conflicts.py tests/test_events.py tests/test_orchestrator_build.py tests/test_inbox.py tests/test_status.py tests/test_decisions.py tests/test_release.py`

## Task 6
**Point the code back at the table: a comment at each difference, the glossary, the manual**

**Exists because:** an agent will read `pipeline.py` without the table; the human asked that each place where the code differs says so on its own line, with the issue.

**Model:** sonnet

**Files:** `engine/muster/pipeline.py`, `engine/muster/progress.py`, `engine/muster/decisions.py`, `engine/muster/adhoc.py`, `engine/muster/release.py` (comments only: no behaviour changes), `GLOSSARY.md`, `docs/muster/architecture.md`, `docs/muster/reference.md`, `engine/tests/test_states.py`.

**Steps, test first.**

1. In `engine/tests/test_states.py`: `test_each_difference_has_its_comment`, parametrized over `{375: "pipeline.py", 376: "progress.py", 377: "decisions.py", 378: "decisions.py", 379: "release.py", 380: "adhoc.py", 381: "pipeline.py", 382: "pipeline.py", 383: "decisions.py", 384: "decisions.py", 385: "pipeline.py", 386: "pipeline.py"}`: the file under `engine/muster/` has one line that holds both `muster/states.py` and `issue #<n>`. And `test_the_steps_point_at_the_table`: a comment line within the first 60 lines of `engine/muster/pipeline.py` holds `muster/states.py`.
2. Add one comment at each place below. Line numbers are of `origin/main` at commit 72409fb and may have moved: find each place by the function named. Each comment goes on its own line above the code line, indented as that line is. Keep `muster/states.py` and `issue #<n>` on the same comment line; if the line is longer than the file's limit (120), move the words before `(muster/states.py)` to a comment line above it.
   - `pipeline.py` lines 33-36 (`TASK_STEPS` to `NO_SESSION`), above them, two lines: `# Every step here has a row in muster/states.py (STEP): a new step fails tests/test_states.py until it is there.` and `# run state: deciding-merge (muster/states.py); the code calls that step "build", issue #375`
   - `progress.py` about line 227 (the `return "finished", ...` lines for a merged run): `# run state: merged or live (muster/states.py); this key "finished" is not the state finished, issue #376`
   - `decisions.py`, `rereview`, at its early return when no send-back was delivered (about lines 252-264); and `adhoc.py`, `revised`, at its early return for the same reason (about lines 365-374): `# run state: recommended -> finished (muster/states.py); an outside push leaves no review card, issue #377`
   - `decisions.py`, `_merge`, at the line that sets `why` to "the merge state is …, not clean" (about 1020) and at the `stop(f"Merge not confirmed: …")` line (about 1069): `# run state: merging -> recommended (muster/states.py); a human tap gets no new build request, issue #378`
   - `release.py`, `tested` (about 460): `# run state: merged -> releasing (muster/states.py); this checks a run exists, not that it passed, issue #379`
   - `adhoc.py`, `launch_run`, at `pipeline.save` before `run.json` is saved (about 829-831): `# run state: none fits a pipeline.json with no run.json (muster/states.py tells it as "orphan"), issue #380`
   - `pipeline.py`, `advance`, at `if status != "ready":` (about 928): `# run state: none fits a run card moved by hand mid-run (muster/states.py); the run freezes here, issue #381`
   - `pipeline.py`, the `except core.CommandError` branches that log and return in `accept_plan` (about 1149) and `tick` (about 1226): `# run state: working (muster/states.py); this retry has no limit and tells nobody, issue #382`
   - `decisions.py`, the transition whose outcome starts "⏳ Merge queued" (about 1066): `# run state: none fits "queued" (muster/states.py); nothing watches the pull request after this, issue #383`
   - `decisions.py`, `type_prompt`, the branch for a gone agent (about 1283-1289): `# run state: revising (muster/states.py); with the agent gone nobody acts and each retry fails, issue #384`
   - `pipeline.py`, `ROOT_CHOICES` (line 55) and, in `leave`, the line `state["step"] = "left"` (about 1584); `release.py`, the line `NOT_LIVE, BACK, LEAVE = ...` (about 1130): `# run state: recorded or dismissed (muster/states.py); the code has one answer, Leave it, issue #385`
   - `pipeline.py`, `halt` (about 1967), above the `def`: `# run state: stopped (muster/states.py); only the answer Stop reaches this, issue #386`
3. `GLOSSARY.md`: under `### Work`, after the entry `**Step**:`, add the entry `**Run state**:` with this text on the next line: "Where a Sandboxed run is, worked out from its records by `engine/muster/states.py`. One of: launching, launch-failed, working, asking, stopped, recorded, dismissed, deciding-merge, finished, finished-skipped, recommended, revising, merging, merged, releasing, live, not-live, gone. The design `docs/decisions/2026-12-07-one-run-state.md` gives each one meaning." Follow the file's entry format (a bold term on its own line ending in a colon, the sentence on the next line, a blank line after). Do not edit the entries `**Live**` or `**Stop**`.
4. `docs/muster/architecture.md`, the module map table (about lines 55-92): add a row after the `sendback` row, first cell `states` in backticks as the other rows have it, second cell "The table of a Sandboxed run's states and moves, and the check that tells the human when a run's records fit none or nobody acts". `docs/muster/reference.md`, under `## During a run` (about line 274), add one paragraph: "Each flush checks every Sandboxed run against the table of run states in `engine/muster/states.py` (the only copy). A run whose records fit no state, or that stays in a state past its limit with nobody to act, gets one notice card. muster repairs nothing."
5. Run the Verify command.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py && bash hooks/glossary.test.sh`

## Not in this plan

- The check for conflict runs and debugger runs (issue #387). Their rows are in `STATES`; `check` returns no problem for them.
- A fix for any of #375 to #386. This plan only finds them, names them in comments, and lists their tests in `KNOWN`.
- A stored state field (issue #388) and stopping a run on a problem (issue #389).
- Any change to Home: it shows the problem through the run's `text`.
- A time limit on the sweep's multiplexer read. A first read for a run past its limit can take as long as `core.run` allows, as `pipeline.advance`'s own read can; a problem that was told is not read again.
