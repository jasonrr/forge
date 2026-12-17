# One table for pipeline stops (pull request 1 of 3 for #728; fixes #263)

**Goal:** in `engine/muster/pipeline.py`, what Retry and Skip say and what they do come from one resolver over one table, `STOPS`, so they cannot disagree. Every stop passes a code. The conclude step stops on facts, not on a sentence.

**Design:** `docs/decisions/2026-12-17-stops-states-and-rechecks.md`

This plan builds section 1 of the design only. Sections 2 and 3 get their own plans after this pull request merges.

**Branch:** `feat/review-these-related-issues-and-come-up`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`

**Rules for every task.** Paths below are relative to `engine/` unless they start `docs/`. Run one test file with `bash scripts/test-engine.sh tests/<file>.py` from the repository root (never pytest from the root). Lint: `cd engine && uv run ruff check muster tests`. Use the words of `GLOSSARY.md`; `bash hooks/glossary.test.sh <path>` checks a file. No AI attribution in a commit message. Line numbers are of commit 5584b29d; find the code by the quoted text when a line moved.

**Followed:** `docs/decisions/2026-12-03-pipeline-stop-codes.md` (a decision reads `code`, never `why`; an exception subclass carries the code where the caller cannot know it), `docs/decisions/2026-12-13-facts-in-fields.md` (no code reads words written for a person; one-time readers of old records are marked), `docs/learnings.md` "orchestrator (PR #173)" (grep every test for an old string before changing `SKIP_SAYS` or `what_stopped`), "one-run-state (PR #390)" (a table ships with a walk and a completeness test), "a-failure-that-repeats-tells-the-human (PR #498)" (a test of conclude must assert it reached the call it probes). Pattern for the completeness test: `tests/test_pipeline_no_waits.py` `test_every_code_a_stop_passes_is_in_a_table`. Pattern for the walk: `tests/test_state_walk.py` (`walks`, `test_every_move_is_walked`).

**How a stop works today (context for every task).** `pipeline.stop(run, state, why, code=None, unpushed=False)` (:2028) saves `why`, `code`, `unpushed` in the steps record and asks a held question with options Retry, Skip, Stop the pipeline. `answer` (:2112) saves the human's `decision` and `choice`; `act` (:2229) ends with `{"skip": skip, "stop": halt}.get(word, retry)(run, state)`. `retry` (:2320) and `skip` (:2260) pick what to do by if/else on `state["step"]`. `answered(run, state)` (:2353) moves the run from asking to working and clears `request`, `why`, `code`, `decision`, `by`. After `answered` alone, the next flush finds the step's idle session, `turn_ended` is true, and the step's own function runs again with the files that are there: this is how Retry after a failed publish at the coder step works today (:2345), and this plan calls it **again**. `goto(run, state, step)` (:1911) closes the step's sessions and `begin` starts new ones: this plan calls it **fresh**.

## Task 1
**Every stop passes a code, and `STOPS` holds the codes**

**Exists because:** 11 of the 35 `stop` calls pass no code, so nothing can key a table on the code; and the codes live in two lists (`RETRIED`, `orchestrator.CLASSES`) that a third would join.

**Model:** sonnet

**Files:** `muster/pipeline.py`, `muster/conflicts.py`, `muster/orchestrator.py`, `tests/conftest.py`, `tests/test_pipeline_no_waits.py`, `tests/test_orchestrator.py`, and each test that calls or patches `pipeline.stop` or reads `RETRIED` (`tests/test_pipeline_questions.py` :26 :41 :57 :72 :76, `tests/test_pipeline_no_waits.py` :81 :87, `tests/test_orchestrator_hold.py` :57, `tests/test_orchestrator_build.py` :367, `tests/test_pipeline_loop.py` :723 :865).

**Interfaces given to Task 2 and 3:** `pipeline.Stop`, `pipeline.STOPS`, `pipeline.ONCE`, and `stop(run, state, code, detail="", unpushed=False)`.

**Steps, test first:**

1. In `tests/test_pipeline_no_waits.py`, replace `test_every_code_a_stop_passes_is_in_a_table` with a test of the same name that walks the AST of `pipeline.py` and `conflicts.py` for calls named `stop` whose first two arguments are `run, state` and asserts: (a) every such call has a third positional argument; (b) every string constant inside that third argument is a key of `pipeline.STOPS`; (c) every key of `pipeline.STOPS` is a string constant in some call's third argument, or a string constant in the body of `pipeline.publish_code`, `pipeline.plan_code` or `pipeline.code_of`, or the value of a class attribute `code = "..."` in `pipeline.py`. Skip the `def stop` itself and the local helper `stop` in `decisions.py` (do not parse that module). Run it: it fails.
2. In `pipeline.py`, beside `LABELS`, add:

```python
Stop = collections.namedtuple("Stop", "words once klass retry skip", defaults=(False, None, None, None))
# Every code a stop may pass. words: what happened, with the call's {detail}; a function (run, state, detail) where the
# words need the run, given the code too: (run, state, code, detail). once: muster does the retry action once itself before it asks (a session's or the network's
# trouble, not the work's). klass: who may answer for the human (orchestrator.TABLE): "stuck", "plan" or None, the
# human alone. retry, skip: the action, or None for the step's own (actions, Task 2).
ONCE = True  # the tests turn the one retry off to read the question (tests/conftest.py asks_at_once)
STOPS = {
    "session": Stop("{detail}", once=True),
    "dialog": Stop("{detail}"),
    "findings": Stop("{detail}", once=True),
    "report": Stop("{detail}", once=True),
    "publish": Stop("publishing failed: {detail}", once=True, retry="again"),
    "plan-unpublished": Stop("publishing the plan failed: {detail}", once=True, retry="again", skip="end"),
    "nothing": Stop("publishing failed: {detail}", once=True),
    "refused": Stop("{detail}"),
    "skip-failed": Stop("could not skip: {detail}"),
    "planner-blocked": Stop(blocked_words, klass="stuck"),
    "reviewer-blocked": Stop(blocked_words, klass="stuck"),
    "coder-blocked": Stop(blocked_words, klass="stuck"),
    "debugger-blocked": Stop(blocked_words, klass="stuck"),
    "unchanged": Stop("the agent writing the code ended its turn without changing any file.", klass="stuck"),
    "branch-unchanged": Stop(branch_unchanged_words, klass="stuck"),
    "branch-check": Stop("{detail}", klass="stuck"),
    "task-rounds": Stop(task_rounds_words, klass="stuck", retry="round"),
    "plan-rounds": Stop(plan_rounds_words, klass="plan", retry="round"),
    "unfinished": Stop("the pull request is not finished: {detail}", klass="stuck"),
}
```

   `STOPS` must sit below the four `*_words` functions it names, so put the functions directly above it. `collections` is a new import. The four `*_words` functions take `(run, state, code, detail)` and return exactly the body text that `what_stopped` (:1986) builds today for that code (`blocked_words` reads the role from `BLOCKED[code]`; never from `state["code"]`, which `stop` has not set yet when it makes the words). Define them above `STOPS`; they call `contract`, `blocked_note`, `still_open` and `subject`, which are defined later in the module, and that is fine inside a function body. `what_stopped(run, state, why, code)` becomes: `row = STOPS.get(code)`; when `row` and `callable(row.words)`, the body is `row.words(run, state, code, state.get("detail") or "")`; else the body is `reason(run, why)`. It still returns `f"{subject(state)}: {body}"`.
3. Change `stop` to `def stop(run, state, code, detail="", unpushed=False)`. First lines: `row = STOPS[code]` (a `KeyError` on an unknown code is wanted); `why = row.words(run, state, code, detail) if callable(row.words) else row.words.format(detail=detail)`. `why` is saved as today, and `retry`'s feedback line and the wait card go on reading it. Save `detail` in the steps record beside `why` and `code` everywhere `stop` saves those two (the two `state.update(...)` calls and `args["patch"].update(...)`), and add `"detail"` to the keys `answered` clears. Replace `code in RETRIED` with `ONCE and row.once`. Replace `orchestrator.classify(code, unpushed)` with `None if unpushed else row.klass`. Delete `RETRIED`. In `orchestrator.py` delete `CLASSES` and `classify`, and fix its comment; in `tests/test_orchestrator.py` delete both tests of `classify` (:25-27 and :31) and the module's local `CLASSES`, and add one test that asserts `pipeline.STOPS["plan-rounds"].klass == "plan"`, `pipeline.STOPS["task-rounds"].klass == "stuck"` and `pipeline.STOPS["session"].klass is None`.
4. Convert every call. `said` is `adhoc.said`, `last` is `adhoc.last_line`. The sentence a call passed becomes `detail`, less any part the row's words now hold:

| Call (line) | New call |
|---|---|
| :1047 | `stop(run, state, "session", f"a session did not start: {said(error)}")` |
| :1091, :1100, :1105 | `stop(run, state, "session", <the same sentence>)` |
| :1095 | `stop(run, state, "dialog", <the same sentence>)` |
| :1176 :1189 :1329 :1449 :1700 | `stop(run, state, "<role>-blocked")` with the code each has today; drop the sentence |
| :1197 | `stop(run, state, "findings", why)` |
| :1230 | `stop(run, state, "plan-rounds")` |
| :1280 :1308 :1342 :1397 :1419 :1455 :1485, `conflicts.py` :205 | `stop(run, state, "refused", said(error))` |
| :1296 | `stop(run, state, plan_code(error), last(error))` where the new `plan_code(error)` tests in this order: `"nothing"` for `publish.NothingToPublish`; `"refused"` for any other `core.LaunchError`; else (a `core.CommandError`: the push or `gh` failed) `"plan-unpublished"` |
| :1333 :1361 :1471 | `stop(run, state, publish_code(error), last(error))` |
| `conflicts.py` :203 | `pipeline.stop(run, state, "publish", last(error))` |
| :1364 | `stop(run, state, "unchanged")` |
| :1461 | `stop(run, state, "branch-check", <the same sentence>)` |
| :1473 | `stop(run, state, "branch-unchanged")` |
| :1661 | `stop(run, state, code_of(error), said(error), unpushed=<as today>)` |
| :1673 | `stop(run, state, "unfinished", why)` |
| :1706 | `stop(run, state, "report", <the same sentence>)` |
| :1832 | `stop(run, state, "task-rounds")` |
| :1900 | `stop(run, state, "task-rounds", said(error))` |
| :1906 | `stop(run, state, "task-rounds", f"its open findings could not be put in an issue: {last(error)}")` |
| :2285 | `stop(run, state, "skip-failed", said(error))` |

   New `def code_of(error): return getattr(error, "code", "conclude-refused")` (the code an exception of the conclude step carries, decision 2026-12-03), with `PublishFailed.code = "publish"`; add the row `"conclude-refused": Stop("{detail}", retry="again")` to `STOPS` (the pull request was closed or merged by hand, or the worktree's git files changed: a person puts it right, and no new agent is needed). `publish_code(error)` becomes: `"nothing"` for `publish.NothingToPublish`; `"refused"` for any other `core.LaunchError` that is not a `PublishFailed`; else `"publish"`. `task_rounds_words` appends `": " + detail` after "fix rounds" when `detail` is set. A message that began "publishing failed: " twice is a defect: `PublishFailed`'s own message (:1512) keeps its prefix, so at :1661 pass `said(error).removeprefix("publishing failed: ")` for a `PublishFailed`.
5. `tests/conftest.py` :84: `monkeypatch.setattr(pipeline, "ONCE", False)`, and fix the docstring. `tests/test_pipeline_no_waits.py` :24-29: the fixture sets `pipeline.ONCE` to `True`; delete the module's `RETRIED` name. `tests/test_pipeline_questions.py` :72 patches `RETRIED`: it patches `ONCE` to `True` now. `grep -rn "RETRIED\|classify\|CLASSES" engine/tests engine/muster docs/muster` must then find nothing but `tests/test_orchestrator.py`'s deleted lines.
6. Fix every test that calls or patches `stop` with the old argument order (the list under **Files**), and every assertion on a reworded sentence: `grep -rn "publishing failed\|could not skip\|still failing after" tests/` and read each hit. Keep each test's meaning; change only the call shape and the expected words.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_no_waits.py tests/test_pipeline_questions.py tests/test_orchestrator.py tests/test_pipeline_loop.py tests/test_conflicts.py`

## Task 2
**One resolver picks the Retry and Skip action, and their words**

**Exists because:** `retry` and `skip` choose by step name while `SKIP_SAYS` and `RETRY_SAYS` are fixed strings, so the option text and the action disagree: Retry says "fresh agent" where none starts, Retry after a failed plan publish runs both plan reviewers again, Skip at a branch step shows the task text (#263 items b and e, and three more of the kind).

**Model:** opus

**Files:** `muster/pipeline.py`, `muster/lands.py` (read only), `tests/test_pipeline_questions.py`, and the tests that assert option text (`tests/test_pipeline_design.py` :652, `tests/test_pipeline_loop.py` :847, `tests/test_pipeline_branch.py` :573-594). A session started is counted by `state(p)["seq"]`, which grows by one for each session started (`tests/test_pipeline_loop.py` :214).

**Interfaces taken from Task 1:** `STOPS`, `Stop`, `stop(run, state, code, detail="", unpushed=False)`. **Given to Task 3 and 4:** `actions(run, state)`, `RETRIES`, `SKIPS`, `STEP_SKIP`.

**Steps, test first:**

1. Add to `tests/test_pipeline_questions.py` (it already calls `pipeline.stop` on a fixture run; copy its setup):
   - `test_retry_after_a_failed_plan_publish_starts_no_reviewer`: drive the `env` fixture of `tests/test_pipeline_design.py` to plan-review with both reviewers idle and their findings files written clean (`planned`, then `reviewed(p, *per_lens)` of that file, :135, without the advance that accepts), make the fake publish refuse once, advance: the run stops with code `plan-unpublished`. The Retry option's description is `pipeline.RETRIES["again"][1]` with no `pipeline.HINT`; answer "Retry", advance once: `seq` did not change and the step is `coder` (the plan was accepted). Run the same test a second time for a recheck round (one `plan-recheck` session, `state["plan_recheck"]` set before the clean recheck): `seq` must not change there either.
   - `test_skip_at_the_branch_review_says_branch_not_task`: at step branch-review (`br` fixture of `tests/test_pipeline_branch.py`), `pipeline.stop(run, state, "refused", "x")`: the Skip description is `pipeline.SKIPS["skip-branch"][1]`.
   - `test_a_conflict_run_offers_no_skip`: with the `w` fixture of `tests/test_conflicts.py` at step land, `pipeline.actions(run, state)` returns `("again", None)` and the request has two options.
   - `test_a_typed_hint_starts_a_fresh_agent`: at step coder, `pipeline.stop(run, state, "publish", "x")`: the Retry description ends with `pipeline.HINT`; answer "Use the fixture.", advance: `seq` grew by one and `state["note"] == "Use the fixture."`.
   Run them: they fail.
2. In `pipeline.py`, below `STOPS`:

```python
HINT = " To give an agent a hint, type the hint instead of tapping: a fresh agent then runs the step with it."
STEP_SKIP = {"debug": "end", "plan": "end", "plan-review": "use-plan", "coder": "skip-task", "review": "skip-task",
             "branch-review": "skip-branch", "branch-fix": "skip-branch", "branch-rereview": "skip-branch",
             "conclude": "skip-branch"}


def actions(run, state):
    """(retry, skip): the names of what Retry and Skip do at the stop this run is at. skip is None when the stop
    offers no Skip. The one place the option texts (stop) and the answer (retry, skip) read, so they agree. A record
    with a code this muster does not know (an older muster's stop) gets the step's own actions."""
    row, step = STOPS.get(state.get("code")) or Stop("{detail}"), state["step"]
    session = step not in NO_SESSION
    again = row.retry == "again" or not session or bool(step == "plan-review" and state.get("plan_skipped"))
    retry = "again" if again else row.retry or "fresh"
    skip = row.skip or STEP_SKIP.get(step)
    return retry, skip if lands.can_skip(run) else None
```

   `"conclude": "skip-branch"` keeps today's behaviour for this task; Task 3 changes it. Also add `def hinted(state): return state["step"] not in NO_SESSION and state["step"] != "plan-review"` with the docstring "Whether a typed hint at this stop gets a fresh agent: the step has one, and it is not the plan review, whose agents only read." 
3. Split today's `retry` and `skip` bodies into functions `(run, state)`, each doing exactly what its branch does today, and register them with their words:
   - `fresh`: the body of `retry` from `step = state["step"]` to the end, without the `plan_skipped` branch, without the `refused` lines (:2341-2346, the one-time reader of an older record is dropped: a record that old gets `fresh`), keeping the round-limit bump and the `feedback` line.
   - `again`: `answered(run, state)`; then, only when `state["step"] == "plan-review"`, `return accept_plan(run, state, [])`, as today's `plan_skipped` branch of `retry` does (:2326). The accept is called here and not left to the next flush, because `advance` would count the review's sessions again and could start a reviewer. With `[]`, `plan_notes` reads the notes from the sessions' files.
   - `skip_task`: the task part of `skip` (discard, mark the task skipped, body update, `answered`, `next_task`).
   - `skip_branch`: discard only at branch-fix, `branch_skipped = True`, save, `answered`, `goto(run, state, "conclude")`. Keep the `unpushed` branch of `skip` (:2272-2278) at the top of `skip_branch` for this task; Task 3 moves it.
   - `use_plan`: the plan-review branch (`plan_skipped = True`, save, `answered`, `accept_plan(run, state, [])`).
   - `end`: `halt(run, state)`.
   Define the six functions first, then the two dicts below them, then `retry` and `skip`; all of it sits where `retry` and `skip` are now (after `answered` is fine: a function body resolves names when it runs). `actions`, `HINT` and `STEP_SKIP` go below `STOPS`.
   A failed `publish.discard` in `skip_task` or `skip_branch` does `answered(run, state)` then `stop(run, state, "skip-failed", adhoc.said(error))`, as :2283-2285 does now.

```python
RETRIES = {
    "fresh": (fresh, "Run this step again with a fresh agent. To give it a hint, type the hint instead of tapping."),
    "round": (fresh, "Give it one more fix round, with a fresh agent. To give it a hint, type the hint instead of "
                     "tapping."),
    "again": (again, "Do this step again with the work that is already there. No new agent starts."),
}
SKIPS = {
    "skip-task": (skip_task, "Leave this task undone and go on to the next one. What this step changed is saved as a "
                             "patch file in the run's folder. The pull request stays a draft."),
    "skip-branch": (skip_branch, "Leave the rest of the branch review undone and finish. What a branch fix changed is "
                                 "saved as a patch file in the run's folder. The pull request stays a draft."),
    "use-plan": (use_plan, "Use the plan as it is and start building it. The pull request stays a draft."),
    "end": (end, "There is nothing to go on with after this step, so this ends the run, like Stop."),
}


def retry(run, state):
    name = actions(run, state)[0]
    if chosen(state) != "retry":  # the human's own words: a hint needs an agent to read it
        state["note"] = adhoc.said(state["decision"], 2000)
        state["note_by"] = "orchestrator" if state.get("by") == "orchestrator" else "human"  # saved with the note
        if name == "again" and hinted(state):
            name = "fresh"
    RETRIES[name][0](run, state)


def skip(run, state):
    if state.get("by") == "orchestrator":
        state["skipped_by"] = WHO
    SKIPS[actions(run, state)[1] or "end"][0](run, state)
```

4. In `stop`, build the options from the resolver, in place of `RETRY_SAYS` and `SKIP_SAYS`:

```python
        retry_name, skip_name = actions(run, state)
        says = RETRIES[retry_name][1] + (HINT if retry_name == "again" and hinted(state) else "")
        options = [{"label": LABELS["retry"], "description": says}]
        if skip_name:
            options.append({"label": LABELS["skip"], "description": SKIPS[skip_name][1]})
        options.append({"label": LABELS["stop"], "description": lands.stop_says(run, STOP_SAYS)})
```

   `actions` reads `state["code"]`, so this runs after the `state.update(why=why, code=code, ...)` line. For this task only, when `unpushed` is set, the Skip description stays `SKIP_SAYS["unpushed"].format(what=unpushed)`: keep that one entry as a constant `UNPUSHED_SAYS` and delete the rest of `SKIP_SAYS`, `RETRY_SAYS`, and the `del options[1]` line. `retry_because(code, again=False)` gains a third, optional parameter `action="fresh"` (its three callers in `tests/test_carry_facts.py` :208 :260 and `tests/test_orchestrator_answer.py` :404 do not change; `again` there still means "muster already retried once"). `stop` passes `action=retry_name`. For `action == "again"` its last sentence is "the step can run again as soon as what stopped it is put right." in place of "a fresh agent often gets past this. To give it a hint, type the hint instead of tapping."; the blocked and `again=True` sentences stay.
5. Fix the tests that assert the old texts (the list under **Files**; also `grep -rn "SKIP_SAYS\|RETRY_SAYS\|fresh agent\|Leave this task undone" tests/`). A test that asserted Retry after a failed publish at the coder step starts no agent must still pass unchanged.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_questions.py tests/test_pipeline_design.py tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_orchestrator_answer.py tests/test_conflicts.py`

## Task 3
**The conclude step stops on facts**

**Exists because:** after the push, a `gh` failure is reported as "could not be pushed" (#263 c); a pull request that GitHub has not shown yet stops a finished run after 4 seconds (#263 d); an answer that cannot change is read three times (#263 f); Skip then says the pull request stays a draft and the branch review was skipped when it is ready and the review ran (#263 a); and `unpushed` holds words that Skip prints, so an old record prints "record True" (#263 g).

**Model:** sonnet

**Files:** `muster/pipeline.py`, `muster/publish.py`, `muster/adhoc.py`, `muster/states.py` (two texts), `GLOSSARY.md` (at the repository root, one line), `tests/test_pipeline_branch.py`, `tests/test_pipeline_no_waits.py`, `tests/test_orchestrator_build.py`, and the test file that already tests `publish.publish` with a fake `core.run` (find it with `grep -rln "publish.publish(" engine/tests`).

**Interfaces taken:** `STOPS`, `Stop`, `actions`, `SKIPS`, `STEP_SKIP`, `again` (Tasks 1 and 2). **Given to Task 4:** the codes `push-refused`, `unseen`, `pushed-unrecorded`, `pr-wrong`; `SKIPS["finish-as-is"]`; `stop(run, state, code, detail="")` with no `unpushed`.

**Steps, test first:**

1. The `br` fixture of `tests/test_pipeline_branch.py` patches `adhoc.verify` (:63-68) and replaces `publish.publish` whole (:563-575). Change the fixture's fake to a fake of `adhoc.verified` that returns `(pr, code, why)`; `br["verify"]` then holds such tuples, `passing()` gives `(pr, None, None)`, and each existing user of `br["verify"]` gets the code that fits its sentence (`"draft"`, `"behind"`, `"many-prs"`, `"wrong-base"`, `"no-pr"`, `"dirty"`). `br["verify_calls"]` counts the reads. Then add these tests; each must assert it reached the call it probes:
   - In the file that tests `publish.publish`: `test_a_gh_failure_after_the_push_is_marked_pushed`: the fake `core.run` lets `git push` pass and raises `core.CommandError` on the `gh pr list` that `open_prs` runs; `publish.publish` raises a `CommandError` whose `pushed` is `True`. And a refused `git push` raises one with no `pushed` attribute.
   - `test_a_gh_failure_after_the_push_is_not_a_refused_push` (`br`): the fake `publish.publish` raises a `core.CommandError("gh: x")` with `pushed = True` set on it; the run stops with `state["code"] == "pushed-unrecorded"` and the question text does not contain "could not be pushed".
   - `test_a_read_back_that_can_change_does_not_stop_the_run`: every read gives `(None, "draft", "u is still a draft")`; after one `advance` the run has no request and `states.record(card)["tries"]["gh ready"]["n"] == 1`; a later advance with a good read finishes the run and clears the tries. With `states.TRIES` patched to 2, the second failing advance stops the run with code `pr-wrong`.
   - `test_a_read_back_that_cannot_change_stops_at_once`: the read gives `(None, "many-prs", "2 pull requests are open from this branch")`; the run stops with code `pr-wrong` and `br["verify_calls"] == 1`.
   - `test_skip_at_conclude_says_what_the_pull_request_is`: `monkeypatch.setattr(publish, "view", lambda run, fields: ("u", {"isDraft": False}))`; stop at `pr-wrong`; answer "Skip"; the run's state is finished-skipped and the block text contains "is ready" and neither "stays a draft" nor "skipped". Then the same with `{"isDraft": True}`: "is a draft".
   Run them: they fail.
2. `publish.py` `publish` (:192): wrap the two lines after the push so the caller can tell what failed:

```python
    core.run([*git, *HELPER, "push", "origin", f"HEAD:refs/heads/{run['branch']}"], env=bot_env())
    try:
        if not open_prs(run):
            core.run([...the gh pr create call, unchanged...], env=bot_env())
    except core.CommandError as error:
        error.pushed = True  # the push worked: only the pull request could not be read or opened
        raise
```

3. `adhoc.py`: rename `verify`'s body to `def verified(run)`, returning `(pr, code, why)`: `(pr, None, None)` when finished; codes `"no-pr"`, `"many-prs"`, `"wrong-base"`, `"draft"`, `"behind"` (the newest commits are not pushed), `"dirty"`, each with today's sentence. Add `WAITS = ("draft", "behind")  # GitHub can be late to show a push or a ready mark` and keep `def verify(run): pr, _, why = verified(run); return pr, why` with today's docstring, so `adhoc.py` :738 and `decisions.py` :361 do not change.
4. `pipeline.py`:
   - `PublishFailed` gets `code = "publish"`; `publishing()` sets `pushed = getattr(error, "pushed", False)` on the `PublishFailed` it raises.
   - `class Unpushed(core.LaunchError)`: `code = "push-refused"`; delete `block`. `class Unseen(Unpushed)`: `code = "unseen"`; delete `block` and keep its message. New `class Unrecorded(core.LaunchError)`: `code = "pushed-unrecorded"`, docstring "record's push worked, and the pull request could not then be read or opened."
   - In `record`, the last `except core.LaunchError as error:` raises `Unrecorded(str(error))` when `getattr(error, "pushed", False)`, else `Unpushed(str(error))`. Only a `PublishFailed` made by `publishing()` can carry `pushed`; a `NothingToPublish` or another `LaunchError` stays `Unpushed`, as today.
   - Add the rows to `STOPS`:

```python
    "push-refused": Stop("the last commit (it removes the plan and notes what changed from it) could not be pushed: "
                         "{detail}", retry="again"),
    "unseen": Stop("{detail}", retry="again"),
    "pushed-unrecorded": Stop("the last commit was pushed, and GitHub then did not answer about the pull request: "
                              "{detail}", retry="again"),
    "pr-wrong": Stop("the pull request is not finished: {detail}", klass="stuck", retry="again"),
```

     and delete the row `"unfinished"` (`pr-wrong` keeps its class, so the run's own agent may still answer it at auto and yolo; the three codes above it are the human's alone, as a stop with `unpushed` was).
   - `conclude_step` (:1629): the `except core.LaunchError` branch becomes `return stop(run, state, code_of(error), adhoc.said(error).removeprefix("publishing failed: "))` (`code_of` is Task 1's). Move `states.worked(card, what)` to after a good read back. Replace the read-back loop's end:

```python
        for attempt in range(READBACK_TRIES):  # GitHub can take a moment to show the push and the ready mark
            if attempt:
                time.sleep(READBACK_WAIT)
            stopping.check(card)
            try:
                pr, code, why = adhoc.verified(run)
            except core.CommandError as error:
                code, why = "unread", str(error)
            stopping.check(card)
            if code not in (*adhoc.WAITS, "unread"):
                break
        if code in (*adhoc.WAITS, "unread"):  # it can still change: the next flush reads again, with the back-off
            runs.log(f"{card} pipeline: the pull request not read back as finished yet: {why}")
            states.failed(card, what, why, "check the pull request on GitHub; muster reads it again each hour")
            if code in adhoc.WAITS and not states.due(card, what):  # five flushes on: this is no longer lateness
                states.worked(card, what)  # or the step would wait out the back-off after the human's Retry
                return stop(run, state, "pr-wrong", why)
            return
        if code:
            return stop(run, state, "pr-wrong", why)
        states.worked(card, what)
```

     `what` is the same `"gh ready"` the function already uses. A pull request that GitHub cannot be asked about (`unread`) waits with the back-off and one `failing` row, as a failed `gh pr ready` does (`states.failed`, `muster/states.py` :876). One that stays a draft or behind for `states.TRIES` flushes is asked about.
   - `stop`: drop the `unpushed` parameter, its two uses in `state.update`, `args["patch"]`, the `UNPUSHED_SAYS` branch and the `not unpushed and` test (a row's `once` says it now). Leave any `unpushed` key an old record holds unread.
   - New skip action, registered as `SKIPS["finish-as-is"]`, and `STEP_SKIP["conclude"] = "finish-as-is"`:

```python
def finish_as_is(run, state):
    """Skip at the conclude step: every review ran, so nothing is skipped. The run ends with the pull request as
    GitHub has it, and the words say which that is."""
    try:
        _, now = publish.view(run, "isDraft")
        is_now = "is a draft" if now["isDraft"] else "is ready"
    except (core.CommandError, core.LaunchError):
        is_now = "could not be read"
    text = (f"The run ended at its last step, which did not finish ({state['why']}). "
            f"The pull request {is_now}: {state['pr'] or 'none was opened.'}")
    close_orchestrator(run, state)  # before the run ends, as in conclude_step: a finished run gets no more flushes
    answered(run, state)
    return move(run, state, "finished-skipped", {"status": "blocked", "text": text, "patch": {"step": "finished"}},
                ["set_blocked", "save_step"])
```

     Its option text: "End the run here, with the pull request as it is now. Muster reads the pull request and tells you whether it is a draft or ready." Read `state["why"]` into a local before `answered`, which clears it. Delete the `unpushed` branch that Task 2 left at the top of `skip_branch`.
5. `finished-skipped` is now also the end of a run whose last step did not finish, so two texts change. `muster/states.py`: the `MOVES` text of `("working", "finished-skipped")` at :96 becomes "As finished, with a task or review skipped, or with the last step not finished. After: run.json blocked is set, and the pull request is a draft unless the last step had marked it ready."; add the pair `("asking", "finished-skipped")` to `MOVES` only if `tests/test_state_walk.py`'s completeness test or the conftest compare fails without it (today's Skip at an unpushed record already makes that move, so it should be there). The label at :504 becomes "ended with work skipped or its last step not finished: your decision". `GLOSSARY.md` line 53 becomes "- finished-skipped: the run ended with a task or a review skipped, or with its last step not finished. Its block text says how the pull request stands." Run `bash hooks/glossary.test.sh GLOSSARY.md` and fix any test that asserts the old label (`grep -rn "finished with skipped work" engine home`).
6. Fix the tests that pass `unpushed=` or assert its words (`tests/test_pipeline_no_waits.py` :81 :87, `tests/test_orchestrator_build.py` :367, `tests/test_pipeline_branch.py` :573-594): each becomes the same case with the code `push-refused` and the new block text. Task 1's AST test passes unchanged: three new codes are `code` class attributes and `pr-wrong` is a literal in `conclude_step`.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_branch.py tests/test_pipeline_no_waits.py tests/test_orchestrator_build.py tests/test_pipeline_questions.py`

## Task 4
**A walk of every stop and every answer**

**Exists because:** a new row of `STOPS`, or a new step, can again show one text and run another action, and no test would see it: the 13 faults this plan fixes were all of that kind.

**Model:** sonnet

**Files:** new `tests/test_stop_walk.py`. No change to `muster/`; a fault the walk finds is fixed in `muster/pipeline.py` in this task and named in the commit message.

**Interfaces taken:** `STOPS`, `actions`, `RETRIES`, `SKIPS`, `STEP_SKIP`, `NO_SESSION`, `stop` (Tasks 1 to 3). Fixtures and helpers imported from the pipeline tests exactly as `tests/test_state_walk.py` :26-47 imports them (copy that import block, with its aliases for names that clash, such as the two `reviewed` helpers, and its `# noqa: F401` marks); the ones this walk needs are: `pipe`, `state`, `run`, `advance`, `answer`, `requests` from `tests/test_pipeline_loop.py`; `br` and `to_conclude` from `tests/test_pipeline_branch.py`; `env`, `planned`, `reviewed` from `tests/test_pipeline_design.py`; `bug` from `tests/test_pipeline_bug.py`; `w` from `tests/test_conflicts.py`.

**Steps:**

1. `pytestmark = pytest.mark.xdist_group("stop_walk")`. A helper `at(step)` per step that drives the right fixture to that step with its session idle, and raises `RuntimeError` when the run is not at that step (as `test_state_walk.py`'s `at()` does): debug (`bug`), plan and plan-review (`env`), coder and review (`pipe`), branch-review, branch-fix, branch-rereview and conclude (`br`), land (`w`).
2. `CASES`: a list of `(step, code)` holding every key of `STOPS` at least once and every step above at least once. Use each code at a step where the code can fire (the table in Task 1 names the function, so the step): `("coder", "session")`, `("review", "dialog")`, `("conclude", "conclude-refused")`, and for example `("plan-review", "plan-unpublished")`, `("coder", "publish")`, `("land", "publish")`, `("conclude", "pr-wrong")`, `("conclude", "push-refused")`, `("debug", "report")`, `("plan", "plan-rounds")`, `("coder", "task-rounds")`.
3. One parametrized test over `CASES` × (`"Retry"`, `"Skip"`): wrap each function in `pipeline.RETRIES` and `pipeline.SKIPS` (monkeypatch the dict entries) so a call appends its name to a list and then calls the real function; a session started is counted by the steps record's `seq` (`state(p)["seq"]`, one more for each session started). Then: drive to the step; `pipeline.stop(run, state, code, "x")`; read the open request; assert the option's description starts with the text registered for the name `pipeline.actions(run, state)` gives; when the stop offers no Skip, assert the request has no Skip option and skip that half; answer by label with `answer(...)` and `advance(...)` (the real path: `answer`, `act`); assert the one name recorded is that same name (a case at conclude sets `state["pr"]` and patches `publish.view` as Task 3's test does), and that `"again"` started no session and `"fresh"` or `"round"` started at least one where the step is not in `NO_SESSION`. The test turns `pipeline.ONCE` off (conftest does).
4. `test_every_stop_is_walked`: every key of `pipeline.STOPS` is in `CASES`; every step in `pipeline.STEPS` that a stop can fire at (all but `build` and `root-cause`) is in `CASES`; every name in `RETRIES` and `SKIPS` was the expected action of at least one case.

**Verify:** `bash scripts/test-engine.sh tests/test_stop_walk.py`

## Task 5
**The manual says what Retry and Skip do now**

**Exists because:** `docs/muster/reference.md` tells the human that Retry starts a fresh agent and that Skip at the last step leaves a draft; both are no longer always true, and the manual is where a person looks when a question's text is not enough.

**Model:** sonnet

**Files:** `docs/muster/reference.md` (lines 195-197, 220-238, 358 at commit 5584b29d).

**Steps:**

1. Read `engine/muster/pipeline.py`'s `STOPS`, `STEP_SKIP`, `RETRIES` and `SKIPS` as they are after Task 3. Rewrite the three passages so that they say: a stop has a code, and the code with the step decides what Retry and Skip do; the three Retry actions and five Skip actions, each in one line, in the words of their option texts; "No new agent starts" for a stop after the work was done (a failed publish, the last step, a conflict run's push); a typed hint always gets a fresh agent where the step has one; Skip at the last step ends the run with the pull request as it is and says whether it is a draft or ready; a read back that GitHub has not caught up with is tried again each flush and becomes a `failing` row after 5 tries, not a question. Add one line: `pipeline.STOPS` in `engine/muster/pipeline.py` is the list of codes.
2. `bash hooks/glossary.test.sh docs/muster/reference.md` passes.

**Verify:** `grep -q "No new agent starts" docs/muster/reference.md && grep -q "pipeline.STOPS" docs/muster/reference.md && bash hooks/glossary.test.sh docs/muster/reference.md`

## Not in this plan

- Sections 2 and 3 of the design (state names, Record it and Dismiss it, the check for conflict and debugger runs, the hold, the rule for what blocks, the small items of #265): their own plans, after this pull request merges. Issue #728 stays open until then.
- The rounds rule of `fresh` (`at_limit`, `plan_at_limit`): section 3 changes it.
