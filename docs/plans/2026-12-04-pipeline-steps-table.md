# Plan: one table for every pipeline step (issue #242)

**Goal:** `STEPS` in `engine/muster/pipeline.py` lists only the steps that run an agent session. `advance` handles `build`, `root-cause`, `land` and `conclude` (when something was skipped) with separate checks. List the steps that need no session in `STEPS` too, so one table shows every step, and have `advance` call them through it. No behaviour change.

**Branch:** `chore/pipeline-steps-table-2`

**Verify the whole change:** `bash scripts/test-engine.sh tests/test_pipeline_steps.py tests/test_pipeline_loop.py tests/test_orchestrator_build.py tests/test_orchestrator_root.py tests/test_pipeline_runs.py`

Rules kept (from the issue): the order of the checks in `advance` does not change. It recovers a run after a crash, and `build` is checked before the open request. Touch only `STEPS`, `advance` and what they need: other plans change fix-round counters and agent-kind checks in the same file, so do not touch `TASK_STEPS`, `PLAN_STEPS`, `BRANCH_STEPS`, `goto`, `begin`, `turn_ended` or any step function body. Follows the existing pattern: `STEPS` is a dict of `step name -> function(run, state)`, and `TASK_STEPS` and friends are tuples of step names beside the other constants.

Facts checked on main today: every step name is one of `debug plan plan-review coder review branch-review branch-fix branch-rereview conclude` (in `STEPS`) or `build root-cause land` (not), plus the end states `finished stopped left`, which `advance` returns on first. No test patches `pipeline.build_step`, `ask_root_cause`, `conclude_step` or `conflicts.land`, so binding them in a dict at import changes nothing for the tests. `conflicts` imports `pipeline`, so `pipeline` may only import it inside a function (as `advance` does now).

> Note for every task: `tests/test_conflicts.py`, `tests/test_revision_retry.py`, `tests/test_outside_push.py`, `tests/test_bridge.py`, `tests/test_cards.py` and `tests/test_slack.py` cannot pass inside the sandbox (they need Hermes). No Verify names them. Do not run them and do not edit them. The coordinator runs them outside the sandbox before the merge.

## Task 1
**Add the three sessionless steps to STEPS**

- **Exists because:** the table cannot show every step until `build`, `root-cause` and `land` are in it; `advance` cannot call them through it until they are.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py`, new `engine/tests/test_pipeline_steps.py`.
- **Interfaces:** gives Task 2 `pipeline.STEPS["build" | "root-cause" | "land"]`, each `(run, state)`, and `pipeline.NO_SESSION`.
- **Steps, test first:**
  1. Create `engine/tests/test_pipeline_steps.py` (module docstring, `from muster import pipeline`) with one test: `set(pipeline.STEPS) == {"debug", "plan", "plan-review", "coder", "review", "branch-review", "branch-fix", "branch-rereview", "conclude", "build", "root-cause", "land"}` and `pipeline.NO_SESSION == ("build", "root-cause", "land")` and every value of `STEPS` is callable. It fails now.
  2. In `pipeline.py`, after the `BRANCH_STEPS` line add `NO_SESSION = ("build", "root-cause", "land")` with a one-line comment: steps that start no session; advance runs them as soon as the card is ready.
  3. `STEPS` is built at import, and `build_step` is defined (line ~2252) after the current `STEPS` literal (line ~1612), so the literal must move. Cut the `STEPS` literal from where it is and paste it at the very end of `pipeline.py`, after the last function. Nothing else moves; `advance` reads `STEPS` at call time, so the later position is fine.
  4. Just above that moved literal add `def land_step(run, state):` with a one-line docstring and the body `from . import conflicts  # lazy: conflicts imports pipeline` then `return conflicts.land(run, state)`. Add `"build": build_step, "root-cause": ask_root_cause, "land": land_step` to the literal; keep every existing entry.
  5. `advance` is not edited in this task.
- **Verify:** `bash scripts/test-engine.sh tests/test_pipeline_steps.py`

## Task 2
**advance calls every step through STEPS**

- **Exists because:** this is the issue: one table, with `advance` using it, so a step added later is added in one place.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py` (function `advance` only).
- **Interfaces:** takes `STEPS` and `NO_SESSION` from Task 1.
- **Steps:** a refactor, so the guard is the existing suites below, which already cover the order (`tests/test_orchestrator_build.py::test_a_replay_after_the_merge_looks_for_the_request_before_the_merge_rule`, the root-cause and land flows). Edit `advance` so that, in the same positions and the same order:
  - `if state["step"] == "build": return build_step(run, state)` becomes `return STEPS["build"](run, state)` (still before `if state["request"] and not answer(...)`; keep its comment).
  - The two checks `root-cause` and `land` (after the request check) become one: `if state["step"] in NO_SESSION: return STEPS[state["step"]](run, state)  # no session to wait for`. (`build` never reaches it: it returned above.) Remove the now-unneeded `conflicts.land` call; the lazy `from . import conflicts` inside `if run.get("lands"):` stays, it is still used by `conflicts.over`.
  - `return conclude_step(run, state)` in the `conclude and skipped(state)` check becomes `return STEPS["conclude"](run, state)`; the check stays where it is, after the `branch_skipped` check.
  - Do not reorder, merge or remove any other check (decision, status, `build_outcome`, finished, `lands`, `TASK_STEPS` next_task, `branch_skipped`). Do not touch the last line `STEPS[state["step"]](run, state)`.
- **Verify:** `bash scripts/test-engine.sh tests/test_pipeline_steps.py tests/test_pipeline_loop.py tests/test_orchestrator_build.py tests/test_orchestrator_root.py tests/test_pipeline_runs.py`

## Not in this plan

- Docs: `AGENTS.md`, `engine/AGENTS.md` and `docs/muster/` name neither `STEPS` nor these functions (grep run on main), so none becomes wrong and there is no docs task. If a reviewer finds one, fix that sentence only.
- The `STEPS` order check, `turn_ended`, and the step functions: untouched.
