# Fix rounds used and fix rounds allowed

**Goal:** Issue #243. In `engine/muster/pipeline.py` one number counts the fix rounds used and also decides whether another is allowed: Retry lowers `task["rounds"]` and `state["plan_rounds"]` to `MAX_ROUNDS`, and `park` sets `task["rounds"]` to `MAX_ROUNDS` so the Deviations bullet reports the right number. Keep two numbers: rounds used (`rounds`, `plan_rounds`, never lowered) and rounds allowed (new `rounds_allowed` on a task, new `plan_rounds_allowed` in the state). Retry raises the second. A refactor: no behaviour change except that `rounds` is now the count of fix rounds that ran. Runs in progress have state files without the new keys; the code reads them with `.get(key, MAX_ROUNDS)`, so they work unchanged. No new field is written into `new_state`.

**Branch:** `chore/fix-rounds-used-allowed-2`

**Whole feature:** `bash scripts/test-engine.sh tests/test_pipeline_rounds.py tests/test_pipeline_loop.py tests/test_pipeline_park.py tests/test_pipeline_design.py tests/test_pipeline_recheck.py`

Other plans change other parts of `pipeline.py` at the same time (STEPS/advance, review steps, agent-kind checks). Touch only the lines named below: `fix`, `park` (its last two lines), `plan_fix`, and the two rounds lines in `retry`.

The rule both tasks use. Today a fix call adds 1 first and then tests `> MAX_ROUNDS`, so at a stop the counter is `MAX_ROUNDS + 1`, one more than the rounds that ran; Retry hides that by lowering it. The new rule tests first: `if used >= allowed`, stop (or park); else add 1 and go on. At a stop, used equals allowed equals the rounds that ran. Retry at a limit (used >= allowed) raises both by one: allowed + 1, and used + 1 for the round Retry grants, which runs as the coder or planner step without passing `fix`. The next failure then has used == allowed and stops, exactly as today. Retry on a stop that was not the limit (used < allowed, for example a blocked coder) changes nothing, as today.

> Note for every task: `tests/test_conflicts.py`, `tests/test_revision_retry.py`, `tests/test_outside_push.py`, `tests/test_bridge.py`, `tests/test_cards.py` and `tests/test_slack.py` cannot pass inside the sandbox (they need Hermes). No Verify names them. Do not run them and do not edit them. The coordinator runs them outside the sandbox before the merge.

## Task 1
**Task fix rounds: used and allowed**

- **Exists because:** `retry` rewrites `task["rounds"]` and `park` overwrites it with `MAX_ROUNDS` just to make a count read right; with two numbers neither is needed.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py` (`fix`, `park`, `retry`'s `step == "coder"` branch only), `engine/tests/test_pipeline_rounds.py` (new), and the assertions named in step 3.
- **Interfaces:** gives task key `rounds_allowed` (absent in old state files; read as `task.get("rounds_allowed", MAX_ROUNDS)`). `MAX_ROUNDS` and every stop message stay as they are. `deviations` reads `t["rounds"]` and is not edited. `orchestrator.py` only names the stop codes and is not edited.

Steps, test first:

1. Create `engine/tests/test_pipeline_rounds.py`. Import the fixtures and helpers as `engine/tests/test_pipeline_recheck.py` does (`pipe`, `srt`, `board`, `clone`) and from `tests.test_pipeline_loop` take `stuck`, `answer`, `advance`, `state`, `requests`. Two tests:
   - `test_retry_raises_the_rounds_allowed_and_keeps_the_rounds_used`: `stuck(pipe)`; read the task: `rounds == pipeline.MAX_ROUNDS`. `answer(pipe, "Retry")`, `advance(pipe)`; the task now has `rounds == MAX_ROUNDS + 1` and `rounds_allowed == MAX_ROUNDS + 1`, and `state["step"] == "coder"`.
   - `test_a_task_saved_before_rounds_allowed_still_stops_and_retries`: `stuck(pipe)`; edit the saved state as the old code left it (`rounds = MAX_ROUNDS + 1`, no `rounds_allowed` key) with `pipeline.save`; `answer(pipe, "Retry")`, `advance(pipe)`; assert the step is `coder` and `rounds_allowed` now exists and is at least `rounds - 1`. (A fresh state has no `rounds_allowed` key either, so the existing `stuck` tests already prove the default.)
2. Run the new file: it fails (no `rounds_allowed`).
3. In `fix`: keep the docstring; replace the counting and test with
   ```python
       task = state["tasks"][state["at"]]
       state["feedback"] = feedback
       if task["rounds"] >= task.get("rounds_allowed", MAX_ROUNDS):
           save(run["card"], state)
           if found and not any(f["severity"] == "p1" for f in found) and not run.get("lands"):
               return park(run, state, task, found)
           stop(run, state, f"task {task['n']} is still failing after {MAX_ROUNDS} fix rounds", "task-rounds")
       else:
           task["rounds"] += 1
           save(run["card"], state)
           goto(run, state, "coder")
   ```
   Keep the crash comment (the next flush judges that step again and counts one more round). The stop message still says `MAX_ROUNDS`: unchanged from today (a retried task that stops again says "3" as it does now).
4. In `park`: delete the last-but-one line `task["rounds"] = MAX_ROUNDS  # ...`; `tick(run, state, task)` stays. `rounds` is already the rounds that ran. Keep the comment's meaning in the line above `tick` only if one clause is needed, else drop it.
5. In `retry`, the `if step == "coder":` branch becomes
   ```python
       task = state["tasks"][state["at"]]
       if task["rounds"] >= task.get("rounds_allowed", MAX_ROUNDS):  # one more round
           task["rounds_allowed"] = task.get("rounds_allowed", MAX_ROUNDS) + 1
           task["rounds"] += 1
   ```
   Leave the `elif step == "plan":` branch for Task 2 (it stays as is in this task, so the suite stays green).
6. Run the existing files and update only assertions of the rounds number that the new rule changes: after Retry from a stop at the limit `tasks[0]["rounds"]` is `MAX_ROUNDS + 1` (4), not 3. Known places: `engine/tests/test_pipeline_loop.py` in `test_retry_starts_a_fresh_coder_with_the_last_feedback` and `test_retry_after_the_round_limit_in_review_starts_a_coder_with_the_findings`. In `engine/tests/test_pipeline_park.py` the parked task's `rounds == 3` stays 3 (park no longer sets it; the rounds that ran are 3). Change nothing else.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_rounds.py tests/test_pipeline_loop.py tests/test_pipeline_park.py tests/test_pipeline_recheck.py tests/test_pipeline_questions.py tests/test_pipeline_no_waits.py`

## Task 2
**Plan fix rounds: used and allowed**

- **Exists because:** `retry` lowers `state["plan_rounds"]` to `MAX_ROUNDS` to allow another planner round; the plan's count is the same conflated number as the task's.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py` (`plan_fix` and `retry`'s `elif step == "plan":` branch only), `engine/tests/test_pipeline_rounds.py`, `engine/tests/test_pipeline_design.py`.
- **Interfaces:** takes the rule from Task 1. Gives state key `plan_rounds_allowed` (absent in old state files; read as `state.get("plan_rounds_allowed", MAX_ROUNDS)`). `new_state` is not edited. `plan_rounds` is still read with `.get("plan_rounds", 0)` as today.

Steps, test first:

1. In `engine/tests/test_pipeline_design.py`, in `test_retry_after_the_round_limit_in_the_plan_review_starts_a_planner`, change the final assertion to `s["plan_rounds"] == 4 and s["plan_rounds_allowed"] == 4`. Also in `test_pipeline_design.py`, add an old-state check by copying that retry test: before `answer(dz, "Retry")` delete `plan_rounds_allowed` from the saved state (it is absent anyway) and set `plan_rounds` to 4 as the old code left it, then assert the planner starts and `plan_rounds_allowed` exists.
2. Run `tests/test_pipeline_design.py`: the changed assertion fails.
3. In `plan_fix`:
   ```python
   def plan_fix(run, state, feedback):
       state["feedback"] = feedback
       if state.get("plan_rounds", 0) >= state.get("plan_rounds_allowed", MAX_ROUNDS):
           save(run["card"], state)
           stop(run, state, f"the plan is still failing after {MAX_ROUNDS} fix rounds", "plan-rounds")
       else:
           state["plan_rounds"] = state.get("plan_rounds", 0) + 1
           save(run["card"], state)
           goto(run, state, "plan")  # the last round's plan file is still there for the new planner to edit
   ```
4. In `retry`, the `elif step == "plan":` branch becomes
   ```python
       elif step == "plan" and state.get("plan_rounds", 0) >= state.get("plan_rounds_allowed", MAX_ROUNDS):
           state["plan_rounds_allowed"] = state.get("plan_rounds_allowed", MAX_ROUNDS) + 1  # one more round
           state["plan_rounds"] = state.get("plan_rounds", 0) + 1
   ```
5. Run `tests/test_pipeline_design.py` and update only assertions of `plan_rounds` that the rule changes (after a Retry from the limit the value is 4, not 3: line near 642 `s["plan_rounds"] == 3` in the retry test). Assertions of `plan_rounds` before any Retry (for example 1, 2, and 3 at a stop) stay as they are; if one fails, stop and report instead of changing it.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_rounds.py tests/test_pipeline_design.py`

## Not in this plan

- Docs: `AGENTS.md`, `engine/AGENTS.md` and `docs/muster/` name no rounds counter or the lines moved (`docs/muster/reference.md` says "up to three fix rounds", still true), so no docs task.
- `new_state` does not get the new keys: absent means `MAX_ROUNDS`, which is what makes in-progress runs work.
