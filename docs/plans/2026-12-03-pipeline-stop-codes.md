# Plan: a pipeline stop carries a reason code

**Goal:** muster decides what to do after a pipeline stop from a reason code, not from the words of its own message.

**Design:** `docs/decisions/2026-12-03-pipeline-stop-codes.md`

**Branch:** `feat/muster-give-a-pipeline-stop-a-reason-cod`

**Verify the whole feature:** `bash scripts/test-engine.sh`

Followed: `launcher.LaunchFailure` (a failure that carries its kind), `pipeline.Unpushed` (a `LaunchError` subclass told apart with `isinstance`), `docs/learnings.md` line 286 (a reworded string that was a state marker) and line 524 (list every test that holds an old string), `docs/decisions/2026-12-01-no-waits.md` and `docs/decisions/2026-12-01-orchestrator.md`. `engine/AGENTS.md` applies.

## Task 1
**Stops carry a code, and every decision reads it**

- **Exists because:** today a reworded message changes what is retried and who answers, with no error.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py`, `engine/muster/orchestrator.py`, `engine/muster/publish.py`, `engine/muster/conflicts.py`, `engine/tests/test_orchestrator.py`, `engine/tests/test_orchestrator_hold.py`, `engine/tests/test_orchestrator_answer.py`, `engine/tests/test_pipeline_no_waits.py`, `engine/tests/test_pipeline_questions.py`, `engine/tests/test_pipeline_loop.py`, `docs/decisions/2026-12-01-orchestrator.md`, `docs/decisions/2026-12-01-no-waits.md`.
- **Interfaces:** `pipeline.stop(run, state, why, code=None, unpushed=False)`, `pipeline.what_stopped(run, state, why, code)`, `pipeline.retry_because(code, again=False)`, `orchestrator.classify(code, unpushed=False)`, `publish.NothingToPublish`. Nothing outside the files above calls them.
- **Never change a sentence.** Every `why` text stays word for word as it is. Read the design's table first. Line numbers below are from before the edit.

### Step 1: tests first

`test_orchestrator.py`: replace the `CLASSES` dict and its two classify tests (keep the rest):

~~~python
CLASSES = {
    "plan": ["plan-rounds"],
    "stuck": ["coder-blocked", "reviewer-blocked", "planner-blocked", "debugger-blocked", "unchanged", "task-rounds",
              "branch-check", "branch-unchanged", "unfinished"],
    None: ["session", "findings", "report", "publish", "nothing", None, "a code added later"],
}


@pytest.mark.parametrize("code,klass", [(c, k) for k, cs in CLASSES.items() for c in cs])
def test_classify(code, klass):
    assert orchestrator.classify(code) == klass


def test_a_finished_branch_that_could_not_be_pushed_is_the_humans():
    assert orchestrator.classify("unfinished", unpushed="could not be pushed") is None
~~~

`test_pipeline_no_waits.py`: replace the parametrized test at lines 53-67 and the `pipeline.stop` call of the test after it, and add the last test. Add `import ast`, `from pathlib import Path`, and `orchestrator` and `publish` (from `muster`) to the imports.

~~~python
@pytest.mark.parametrize("why, code, retried", [
    ("a session did not start: launch failed at agent", "session", True),
    ("publishing failed: remote hung up", "publish", True),
    ("publishing failed: there is nothing to publish", "nothing", True),
    ("the debugger did not finish: report.md is empty", "report", True),
    ("the security reviewer left no usable findings: not JSON", "findings", True),
    ("these words were changed", "session", True),  # the code decides, never the words
    ("a session did not start: x", None, False),
    ("the coder is blocked: gh says publishing failed", "coder-blocked", False),
    ("a session is blocked: auth: a session did not start", None, False),
    ("task 1 is still failing after 3 fix rounds", "task-rounds", False),
    ("the coder changed nothing for this task", "unchanged", False),
])
def test_only_a_session_or_network_code_is_retried(pipe, why, code, retried):
    pipeline.stop(run(pipe), state(pipe), why, code)
    assert (requests(pipe) == []) is retried and (state(pipe).get("retried") == [["coder", 0]]) is retried


def test_a_stop_with_the_branch_finished_is_never_retried(pipe):
    pipeline.stop(run(pipe), state(pipe), "publishing failed: remote hung up", "publish", unpushed="the record")
    assert len(requests(pipe)) == 1 and not state(pipe).get("retried")


def test_every_code_a_stop_passes_is_in_a_table():
    """A mistyped code would go to the human with no error, as a reworded sentence did."""
    used = {pipeline.publish_code(e) for e in (core.CommandError("x"), publish.NothingToPublish("x"))}
    for module in ("pipeline", "conflicts"):
        for node in ast.walk(ast.parse((Path(pipeline.__file__).parent / f"{module}.py").read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None)) == "stop":
                used |= {c.value for arg in node.args[3:4] for c in ast.walk(arg)
                         if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    assert used == set(RETRIED) | set(orchestrator.CLASSES)
~~~

`test_pipeline_questions.py`: pass `"unchanged"` as the fourth argument at line 24 and `f"{role}-blocked"` at line 43. Replace the test at line 57:

~~~python
def test_after_one_retry_the_pick_says_to_look_at_the_tab(pipe, monkeypatch):
    monkeypatch.setattr(pipeline, "RETRIED", ("session",))  # conftest's asks_at_once empties it
    s = state(pipe)
    s["retried"] = [[s["step"], s["at"]]]
    pipeline.stop(run(pipe), s, "a session ended before its step was done", "session")
    text = text_of(pipe)
    assert "look at the agent's tab first" in text and "(muster already retried this step once)" in text
~~~

`test_orchestrator_hold.py`: `def stopped(p, why=STUCK, code="unchanged"):` passes `code` on to `pipeline.stop`; the call at line 111 (the dialog) passes `None` as `code`.

`test_orchestrator_answer.py` line 257: `pipeline.retry_because('session', again=True)` in place of the old call.

`test_pipeline_loop.py`: line 214 raises `publish.NothingToPublish(...)` with the same text (import `muster.publish as publish` if the file does not have it). Add after `test_retry_after_a_refused_publish_starts_no_new_session`:

~~~python
def test_a_run_stopped_before_the_codes_still_publishes_again(pipe):
    pipe["refuse"] = 1
    settle(pipe)
    s = state(pipe)
    del s["code"]  # what an older muster saved: the sentence only
    pipeline.save(pipe["card"], s)
    seq = s["seq"]
    answer(pipe, "Retry")
    for _ in range(3):
        advance(pipe)
        if state(pipe)["step"] != "coder":
            break
    assert state(pipe)["step"] == "review" and state(pipe)["seq"] == seq + 1
~~~

Run the Verify command: it fails.

### Step 2: orchestrator.py

Replace `CLASSES` with its comment, and `classify`; remove `import re`:

~~~python
# A Pipeline stop's class, by the reason code pipeline.stop was given. A code that is not here, or none, is the human's:
# a session or the network failing, a dialog, and any code added later until it is listed here.
CLASSES = {"plan-rounds": "plan", **dict.fromkeys(
    ("coder-blocked", "reviewer-blocked", "planner-blocked", "debugger-blocked", "unchanged", "task-rounds",
     "branch-check", "branch-unchanged", "unfinished"), "stuck")}


def classify(code, unpushed=False):
    """"stuck", "plan" or None (the human's) for a Pipeline stop's code. A stop with the branch finished
    (pipeline.stop's unpushed: the final record is not published) is always the human's."""
    return None if unpushed else CLASSES.get(code)
~~~

### Step 3: publish.py

Above `publish`, and raised with the same message at line 197:

~~~python
class NothingToPublish(core.LaunchError):
    """The branch has no commit to push: the role changed nothing."""
~~~

### Step 4: pipeline.py

1. `RETRIED = ("session", "findings", "report", "publish", "nothing")`, keeping its comment. Replace `_BLOCKED_HEAD` with `BLOCKED = {f"{role}-blocked": role for role in ROLE_WORDS}`.
2. Add `"code": None,` after `"why": None,` in `new_state`. In `answer` (line 1851) write `state["request"] = state["why"] = state["code"] = None`. In `answered` add `code=None` beside `why=None`.
3. Beside `publishing`:

~~~python
class PublishFailed(core.LaunchError):
    """publishing()'s failure, so the step that stops on it knows its code."""


def publish_code(error):
    """The code of a stop on what publish.publish raised."""
    return "nothing" if isinstance(error, publish.NothingToPublish) else "publish"
~~~

   `publishing()` raises `PublishFailed` in place of `core.LaunchError`, same message.
4. Give each stop its code as the fourth positional argument:

| Lines | Code |
|---|---|
| 963, 976, 985, 990 | `"session"` |
| 1060 | `"planner-blocked"` |
| 1070, 1190, 1229, 1296 | `"reviewer-blocked"` |
| 1154, 1265 | `"coder-blocked"` |
| 1489 | `"debugger-blocked"` |
| 1078, 1193, 1232, 1299 | `"findings"` |
| 1094 | `"plan-rounds"` |
| 1126, 1158, 1179, 1287 | `publish_code(error)` |
| 1182 | `"unchanged"` |
| 1277 | `"branch-check"` |
| 1289 | `"branch-unchanged"` |
| 1456 | `"publish" if isinstance(error, PublishFailed) else None`, before `unpushed=` (`record` raises it from its first `with publishing()`) |
| 1464 | `"unfinished"` |
| 1495 | `"report"` |
| 1621, 1664 | `"task-rounds"` |

   Every other stop keeps no code: 980 (both sentences), 1110, 1135, 1167, 1216, 1240, 1271, 1305, 1669, 1936.
5. `what_stopped(run, state, why, code)`: drop `head`; the branches test `role := BLOCKED.get(code)` (then `role` in place of `role[1]`), `code == "task-rounds"`, `code == "plan-rounds"`, `code == "unchanged"` and `code == "branch-unchanged"`. The bodies do not change.
6. `retry_because(code, again=False)`: `if again:` and `if code in BLOCKED:`. The returned texts do not change.
7. In `stop`: the new signature; the comment above `mark` keeps only its sentence about `unpushed`; then

~~~python
    mark, again = [state["step"], state["at"]], False
    if not unpushed and code in RETRIED:
        spent = state.get("retried") or []  # get: a run started before this key existed
        if mark not in spent:
            runs.log(f"{card} pipeline: retried once without asking at {where(state)}: {adhoc.said(why)}")
            state.update(why=why, code=code, unpushed=unpushed, decision="Retry", retried=[*spent, mark])
            save(card, state)  # the decision is saved first, as a human's is: a crash here repeats the retry, once
            return act(run, state)
        why, again = why + " (muster already retried this step once)", True
    state.update(why=why, code=code, unpushed=unpushed)  # unpushed: what Skip means at this stop (skip)
    save(card, state)
    klass = orchestrator.classify(code, unpushed)
~~~

   and further down `retry_because(code, again)` and `what_stopped(run, state, why, code)`.
8. In `retry`, replace the whole three-line `if (...)` condition at lines 1993-1995 (its body, `return answered(run, state)`, stays) with:

~~~python
    refused = state["code"] == "publish" if "code" in state else (  # absent: stopped by a muster that saved no code
        (state["why"] or "").startswith("publishing failed") and "nothing to publish" not in state["why"])
    if kind(decision) == "retry" and step in ("coder", "branch-fix") and refused:  # the work is in the worktree: publish it again
~~~

### Step 5: conflicts.py and the decision

`conflicts.py` line 191 passes `"publish"`. Line 193 keeps no code. In `docs/decisions/2026-12-01-orchestrator.md`, after the sentence "The class of a Pipeline question is read from muster's own words before the first colon of the reason, as `RETRIED` is.", add: "(Changed in #239: both are read from the stop's reason code.)"

Add the same note in `docs/decisions/2026-12-01-no-waits.md` after the sentence that says `RETRIED` matches only muster's own words before the first colon: "(Changed in #239: it matches the stop's reason code.)"

Then run the Verify command again: it passes. Run `bash scripts/test-engine.sh` once too and report its last line.

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator.py tests/test_orchestrator_hold.py tests/test_orchestrator_answer.py tests/test_pipeline_no_waits.py tests/test_pipeline_questions.py tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_pipeline_design.py tests/test_pipeline_bug.py tests/test_pipeline_recheck.py tests/test_conflicts.py tests/test_publish.py`
