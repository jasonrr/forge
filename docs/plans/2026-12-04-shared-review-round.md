# Share one review round between the plan, task and branch reviews: implementation plan

- **Goal:** the four review steps in `engine/muster/pipeline.py` (`plan_review_step`, `review_step`, `branch_review_step`, `branch_rereview_step`) stop repeating the same opening: check for a blocked reviewer, read the findings, stop on an unusable file, keep them in `findings.jsonl`. One function, `round_findings`, does that part; each step keeps its own ending (fix, park, comment, go on). GitHub issue #241.
- **Branch:** `chore/shared-review-round`
- **Whole-feature verification:** `bash scripts/test-engine.sh tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_pipeline_design.py tests/test_pipeline_recheck.py tests/test_pipeline_park.py tests/test_pipeline_text.py` (all six pass on main today, offline, about 20 s; the coordinator also runs the whole engine suite outside the wall).
- **Tests outside the wall:** `tests/test_bridge.py`, `tests/test_cards.py`, `tests/test_conflicts.py`, `tests/test_outside_push.py`, `tests/test_revision_retry.py` and `tests/test_slack.py` fail inside the sandbox on main. No task runs or edits them; the coordinator runs them outside.

## What the research found

Read before starting: `engine/AGENTS.md`, and `engine/muster/pipeline.py` from `def keep` (about line 401) to `def quoted`, and from `def plan_review_step` (about line 1064) to `def skipped` (about line 1307).

- **The repeated part, as it is on main.** Each of the four steps starts with the same two lines:
  `if (reason := adhoc.blocked_reason(contract(run, "reviewer"))) is not None: return stop(run, state, f"the reviewer is blocked: {reason}", "reviewer-blocked")`,
  then reads the findings, stops with code `"findings"` when the reader gives a reason, and calls `keep(run, state, found)`. The reads differ in two ways only:
  - `plan_review_step` and `branch_review_step` read one file per session with `lens_findings(lenses, state["sessions"])`, whose reason is already a sentence (`the <lens> reviewer left no usable findings: <why>`).
  - `review_step` and `branch_rereview_step` read the one session's file with `read_findings(state["sessions"][0]["out"])` and prefix the reason with `the reviewer left no usable findings: ` and `the re-reviewer left no usable findings: ` respectively. They must not go through `lens_findings`: it would prefix every summary with `[<lens>] ` and change the stop text.
- **The endings differ on purpose and stay in their steps** (issue #241, "Keep"): a plan or task review sends any p1 or p2 back for a fix (`plan_fix`, `fix`, up to `plan_rounds_allowed` / `rounds_allowed`, then `park` for a task); the branch review sends only a p1 back and gets one fix round (`branch-fix` then `branch-rereview`, which always goes on to `conclude`). Nothing after `keep` changes in this plan.
- **`stop` and the step return value.** `advance` calls `STEPS[state["step"]](run, state)` and ignores what a step returns, so a step may call `stop` and return `None`. `stop` with code `"findings"` (in `RETRIED`) retries the step once without asking.
- **Callers.** `plan_review_step`, `review_step`, `branch_review_step`, `branch_rereview_step` are called only through the `STEPS` table at the end of `pipeline.py`. `lens_findings` is called only by the two lens steps; `read_findings` also by `lens_findings` and tests; `keep` only by the four steps. No test replaces any of them with a fake (`grep -rn "setattr(pipeline" engine/tests` names none of them), so no test file needs to change beyond the new tests below.
- **The brief functions** (`plan_review_brief`, `plan_recheck_brief`, `reviewer_brief`, `recheck_brief`, `branch_brief`) stay as they are. The issue allows a merge "only where the result is shorter". `recheck_brief` already builds on `reviewer_brief`, and the branch re-review's brief in `begin` already calls `reviewer_brief`. The other three differ in what they review (a plan file, a branch diff), in where a finding points, and in their extra sections (the adversary's rules, parked findings, the reviewed plan copy). A merged function would need a parameter for each difference, so it would be longer, and changing any wording would change the prompts. Tests that pin their text: `tests/test_pipeline_design.py`, `tests/test_pipeline_text.py`, `tests/test_pipeline_recheck.py`, `tests/test_pipeline_park.py`.
- **Test patterns followed.** The `pipe` fixture and the `to_review`, `findings`, `run`, `state` helpers of `tests/test_pipeline_loop.py`; the reviewer's blocked note as `tests/test_pipeline_branch.py::test_a_blocked_rereviewer_stops_before_reading_findings` writes it (`Path(pipeline.contract(run(p), "reviewer")["blocked"])`); a saved Skip at the plan review as `tests/test_pipeline_design.py::test_a_skip_at_the_plan_review_survives_a_crash_and_a_failed_publish` sets it up.
- **Learnings followed** (`docs/learnings.md`): a Verify names whole test files that pass inside the wall, never `-k` and never the whole suite; single-file runs, not the whole suite, in Verify lines.
- **Docs.** No file under `docs/muster/`, `AGENTS.md` or `engine/AGENTS.md` names the four steps, `lens_findings`, `keep` or the brief functions, and the stop texts and codes do not change, so no doc becomes wrong and the plan has no doc task. `docs/decisions/2026-12-03-pipeline-stop-codes.md` names `lens_findings`, which stays and still gives code `findings`; decision records are history and are not edited.

## Task 1
**Add round_findings and use it in the task review and the branch re-review**

- **Exists because:** the blocked check, the read, the stop and the keep are written out four times; this adds the one shared copy and moves the two single-reviewer steps onto it.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py` (add `round_findings`; change `review_step` and `branch_rereview_step`), `engine/tests/test_pipeline_loop.py` (one new test).
- **Interface given to Task 2:** `round_findings(run, state, lenses=None, who="reviewer")` returns the kept findings (a list, possibly empty), or `None` after it has called `stop`. A caller must test `is None`, never truthiness: an empty list is a clean review.
- **Behaviour to keep, exactly:** the blocked check runs before any findings file is read; the stop texts and codes (`the reviewer is blocked: <reason>` / `reviewer-blocked`, `the reviewer left no usable findings: <why>` and `the re-reviewer left no usable findings: <why>` / `findings`); `keep` runs once, after a good read and before anything else the step does; everything after `keep` in both steps is unchanged.

Steps, test first:

1. Add this test at the end of `engine/tests/test_pipeline_loop.py` (`json`, `Path`, `pipeline`, `runs` are already imported there). It fails now with `AttributeError: module 'muster.pipeline' has no attribute 'round_findings'`:

```python
def test_round_findings_stops_or_keeps_and_returns_the_findings(pipe, monkeypatch):
    to_review(pipe)
    s, stops = state(pipe), []
    monkeypatch.setattr(pipeline, "stop", lambda run, state, why, code=None, unpushed=False: stops.append((why, code)))
    assert pipeline.round_findings(run(pipe), s, who="re-reviewer") is None  # no findings file yet
    assert stops == [("the re-reviewer left no usable findings: no findings file was written", "findings")]
    kept = runs.run_dir(pipe["card"]) / "findings.jsonl"
    assert not kept.exists()
    findings(pipe, "p3")
    assert [f["summary"] for f in pipeline.round_findings(run(pipe), s)] == ["finding p3"]
    assert [f["summary"] for f in pipeline.round_findings(run(pipe), s, [["simplicity", ""]])] == ["[simplicity] finding p3"]
    assert [(k["step"], k["task"]) for k in map(json.loads, kept.read_text().splitlines())] == [("review", 1)] * 2
    note = Path(pipeline.contract(run(pipe), "reviewer")["blocked"])
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("no network here\n")
    assert pipeline.round_findings(run(pipe), s) is None
    assert stops[-1][1] == "reviewer-blocked" and stops[-1][0].startswith("the reviewer is blocked: ")
    assert len(kept.read_text().splitlines()) == 2  # a blocked reviewer's findings are not kept
```

2. In `engine/muster/pipeline.py`, add this function directly above `def plan_review_step` (after `plan_step`). `lens_findings` is defined further down the module; that is fine, Python looks it up at call time.

```python
def round_findings(run, state, lenses=None, who="reviewer"):
    """The opening every review step shares: stop when the reviewer is blocked or left no usable findings, else add the
    findings to findings.jsonl and return them. None: the step stopped (an empty list is a clean review). lenses: one
    per session, read by lens_findings; None: the one session's file, its reviewer called who in the stop."""
    if (reason := adhoc.blocked_reason(contract(run, "reviewer"))) is not None:
        stop(run, state, f"the reviewer is blocked: {reason}", "reviewer-blocked")
        return None
    if lenses is None:
        found, why = read_findings(state["sessions"][0]["out"])
        why = why and f"the {who} left no usable findings: {why}"
    else:
        found, why = lens_findings(lenses, state["sessions"])
    if why:
        stop(run, state, why, "findings")
        return None
    keep(run, state, found)
    return found
```

3. Replace the opening of `review_step`. On main it is:

```python
def review_step(run, state):
    task = state["tasks"][state["at"]]
    if (reason := adhoc.blocked_reason(contract(run, "reviewer"))) is not None:
        return stop(run, state, f"the reviewer is blocked: {reason}", "reviewer-blocked")
    found, why = read_findings(state["sessions"][0]["out"])
    if why:
        return stop(run, state, f"the reviewer left no usable findings: {why}", "findings")
    keep(run, state, found)
    rechecked = task.get("fix") is not None  # ...
```

   It becomes (the lines from `rechecked = ...` to the end of the function stay exactly as they are):

```python
def review_step(run, state):
    task = state["tasks"][state["at"]]
    if (found := round_findings(run, state)) is None:
        return
    rechecked = task.get("fix") is not None  # ...
```

4. Replace the opening of `branch_rereview_step` the same way. On main its first six lines are the blocked check, `found, why = read_findings(state["sessions"][0]["out"])`, the `if why: return stop(run, state, f"the re-reviewer left no usable findings: {why}", "findings")` and `keep(run, state, found)`. They become:

```python
def branch_rereview_step(run, state):
    if (found := round_findings(run, state, who="re-reviewer")) is None:
        return
    # What it still finds is left to the coordinator and the human: one fix round, one re-review.
```

   The comment and the `try: publish.comment(...)` / `goto(run, state, "conclude")` lines after it stay as they are.

5. Run the Verify. The existing tests that hold the kept behaviour: `test_unusable_findings_stop_with_the_readers_reason` and `test_each_review_round_keeps_its_findings_in_the_run_folder` (loop), `test_a_blocked_rereviewer_stops_before_reading_findings` and `test_a_p1_gets_one_fix_round_and_one_rereview` (branch).

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_loop.py tests/test_pipeline_branch.py`

## Task 2
**Use round_findings in the plan review and the branch review**

- **Exists because:** without it two of the four steps still carry their own copy of the opening, which is what issue #241 asks to remove.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py` (change `plan_review_step` and `branch_review_step`), `engine/tests/test_pipeline_design.py` (one new test).
- **Interface taken from Task 1:** `round_findings(run, state, lenses=None, who="reviewer")` in `engine/muster/pipeline.py`: the kept findings, or `None` after a stop.
- **The one behaviour change:** in `plan_review_step` the `plan_skipped` check moves above the blocked-reviewer check, because the shared opening does the blocked check and the read together. When the human has already chosen Skip at the plan review (the plan is accepted as written), a blocked note left by a reviewer of that skipped review no longer stops the accept with a "reviewer is blocked" question; the accept runs. Nothing else changes: with `plan_skipped` false the step runs the blocked check, the read and the keep exactly as before.
- **Behaviour to keep, exactly:** the recheck is still detected by the sessions (`[rec.get("tab") for rec in state["sessions"]] == ["plan-recheck"]`, computed before the read, with its comment); the stop texts and codes; everything after `keep` in both steps.

Steps, test first:

1. Add this test to `engine/tests/test_pipeline_design.py`, directly after `test_a_skip_at_the_plan_review_survives_a_crash_and_a_failed_publish` (it uses `stuck_in_plan_review`, defined above it; `Path`, `pipeline`, `runs`, `advance`, `run`, `state` are already imported). It fails now: the blocked check runs first, so the step stops and stays at `plan-review`:

```python
def test_a_skipped_plan_review_is_accepted_whatever_its_reviewers_left(dz):
    stuck_in_plan_review(dz)
    s = state(dz)
    s.update(plan_skipped=True, request=None, why=None, decision=None)  # the crash: after answered, before the accept
    pipeline.save(dz["card"], s)
    pipeline.events.close_wait(runs.run_dir(dz["card"]), "pipeline")  # as answered did
    note = Path(pipeline.contract(run(dz), "reviewer")["blocked"])
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("no network here\n")  # left by a reviewer of the review the human skipped
    advance(dz)
    assert state(dz)["step"] == "coder" and [c["message"] for c in dz["commits"]] == ["plan: 2026-11-28-x"]
```

2. In `engine/muster/pipeline.py`, `plan_review_step` on main starts:

```python
def plan_review_step(run, state):
    if (reason := adhoc.blocked_reason(contract(run, "reviewer"))) is not None:
        return stop(run, state, f"the reviewer is blocked: {reason}", "reviewer-blocked")
    if state.get("plan_skipped"):  # the human accepted it: a crash or a stop after their Skip must not un-accept it
        return accept_plan(run, state, [])
    # By the sessions, not by plan_recheck: a crash after plan_fix saved it, before goto cleared the two reviewers,
    # must read both again.
    rechecked = [rec.get("tab") for rec in state["sessions"]] == ["plan-recheck"]
    found, why = lens_findings([["recheck", ""]] if rechecked else PLAN_LENSES, state["sessions"])
    if why:
        return stop(run, state, why, "findings")
    keep(run, state, found)
    if blocking(found):
```

   It becomes (from `if blocking(found):` to the end of the function, unchanged):

```python
def plan_review_step(run, state):
    # The human accepted it: a crash or a stop after their Skip must not un-accept it, and a note a reviewer of the
    # skipped review left must not stop the accept.
    if state.get("plan_skipped"):
        return accept_plan(run, state, [])
    # By the sessions, not by plan_recheck: a crash after plan_fix saved it, before goto cleared the two reviewers,
    # must read both again.
    rechecked = [rec.get("tab") for rec in state["sessions"]] == ["plan-recheck"]
    if (found := round_findings(run, state, [["recheck", ""]] if rechecked else PLAN_LENSES)) is None:
        return
    if blocking(found):
```

3. `branch_review_step` on main starts with the blocked check, `found, why = lens_findings(state["lenses"], state["sessions"])`, `if why: return stop(run, state, why, "findings")` and `keep(run, state, found)`. Those lines become:

```python
def branch_review_step(run, state):
    if (found := round_findings(run, state, state["lenses"])) is None:
        return
    state["blocking"] = len(blocking(found))
```

   Everything from `state["blocking"] = ...` on stays as it is (only a p1 goes to `branch-fix`).

4. After this task no step in `pipeline.py` calls `adhoc.blocked_reason(contract(run, "reviewer"))` or `keep(` except `round_findings`: check with `/usr/bin/grep -n 'contract(run, "reviewer")\|keep(run' engine/muster/pipeline.py`. It prints three lines: `def keep(run, state, found):` and two inside `round_findings` (`clear_blocked` loops over roles and does not match).

5. Run the Verify. Existing tests that hold the kept behaviour: `test_an_unusable_findings_file_stops`, the Skip and recheck tests (design), `test_a_blocked_reviewer_stops_the_branch_review_and_the_rereview`, `test_a_simplicity_p1_is_capped_at_p2` and `test_lenses_past_the_third_are_named_in_the_comment` (branch).

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_design.py tests/test_pipeline_branch.py`

## Not in this plan

- Merging the five reviewer-brief functions: no merge is shorter (see What the research found). `recheck_brief` already uses `reviewer_brief`.
- Sharing the endings of the rounds (fix, park, comment, go on): they differ on purpose (issue #241, "Keep").
- Issue #195 (plan-review p3 notes from a full round lost after a recheck): related, but neither #241 nor its comments ask for it here.
- Docs: none names the moved code, so none changes.
