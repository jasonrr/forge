# One rule for a run's worktree, and Remove worktree on an empty track

**Goal:** cleanup asks "does this run still hold its worktree?" in one place (`states.holds_worktree`), so a stopped or skipped run is asked about work that cannot be backed up (#674) and the rule for a revising run has one copy (#673); Web Home offers "Remove worktree" on an empty track (#663).

**Design:** `docs/decisions/2026-12-16-one-rule-for-a-runs-worktree.md`

**Branch:** `feat/674-673-663-the-fixes-must-not-leave-new`

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/glossary.test.sh`

Rules for every task (from `AGENTS.md`, `engine/AGENTS.md`, `home/AGENTS.md`, `GLOSSARY.md`):

- Engine tests run only through `bash scripts/test-engine.sh <pytest arguments>` from the repository root (it runs pytest inside `engine/`, so test paths are `tests/<file>.py`). Never run pytest from the repository root.
- Engine lint must stay clean: `cd engine && uv run ruff check muster tests`.
- New text and names use the words of `GLOSSARY.md`; `bash hooks/glossary.test.sh` must pass.
- No commit message carries AI attribution.
- Prior art followed: `docs/learnings.md` "muster: revising stands ended (2026-12-16)" and "cleanup-live-run (2026-12-16)" (a guard that must hold for every removal goes right before `remove()`), and the bullet "A walk enters where the engine enters (the flush, the tap, the CLI verb)".

## Task 1
**states: `revising` and `holds_worktree`**

- **Exists because:** the rule for a revising run lives in `states.standing` and again in `cleanup.live` (#673); a second list goes stale and cleanup then asks to remove a working agent's worktree (#559).
- **Model:** sonnet
- **Files:** `engine/muster/states.py`, `engine/tests/test_standing.py`.
- **Interfaces given:** `states.revising(card) -> bool`, `states.holds_worktree(card) -> bool`. Task 2 and Task 3 call them.

Steps:

1. Read `engine/muster/states.py` lines 285-337 (`name_of`, `ACTIVE`, `NEVER_GO_ON`, `BLOCKED`, `standing_of`, `standing`) and `engine/tests/test_standing.py` whole. That file imports `CARD, board, run1` from `tests.test_runs` (`run1` is a fixture that makes the run `CARD` with a role): the new tests take `run1` and store a state with `stored.put(CARD, name)` (`tests/stored.py`; `stored.block(CARD, kind, text)` sets run.json `blocked`, `stored.wait(CARD)` opens a wait). A revision is made due with `progress.touch(CARD, "revision")`, as that file already does. For "a card with no run.json" use the card name `"t_none"`.
2. Failing tests first, in `engine/tests/test_standing.py`, each taking `run1` (a run with neither `role` nor `pipeline` in run.json is not Sandboxed and stands `None`):
   - `test_revising_is_true_for_a_stored_revising_run_and_for_asking_with_a_revision_due`: stored `revising` gives `states.revising(card) is True`; stored `asking` with the revision file gives True; stored `asking` without it gives False; stored `finished` with the revision file gives False; a card with no run.json gives False.
   - `test_holds_worktree`: parametrized over every name in `states.STATES` (`[s["name"] for s in states.STATES]`), each stored with `stored.put` and, for a name in `states.BLOCKED`, `stored.block(card, "capability", "x")`. Expected True exactly for the names in `{"launching", "launch-failed", "working", "asking", "deciding-merge", "revising"}`; False for every other name. This reads the stored name of a run with no pipeline.json: `merging` is the one name whose standing also depends on a fact (`standing_of`: `merging` with pipeline step `build` stands `active`). So add one more case: stored `merging` with a pipeline at step `build` gives True. Make the pipeline as `pipeline_run` in `engine/tests/test_status.py` (lines 44-46) does: `from tests import steps`, then `steps.save(CARD, {"step": "build", "pr": "u", "tasks": []})`; assert `states.standing(CARD) == "active"` first, so the case proves its own fixture (if `standing` still reads `ended`, read `pipeline.exists` and give the run what it needs). Add: stored `asking` with a revision due gives True; stored `finished` with `stored.block(card, "capability", "x")` gives True (a blocked run waits for a person); `states.holds_worktree(None)`, `states.holds_worktree("")` and a card with no run.json give False; a run with no `role` and no `pipeline` gives False; a run whose run.json has `"retired": {"archived": True}` gives False.
   - If `engine/tests/conftest.py`'s `state_problems` fails one of these cases only because the records were stored by hand and do not fit the state's row, list that test's node id in `engine/tests/state_known.py` `DIFFERS_ARTIFICIAL` with the reason `"the test stores each state by hand"`, as its existing five entries do. A node id there has the shape `tests/<file>.py::<test>[<param>]`, with no `engine/` prefix. conftest also fails an entry that is listed and not seen, so list only ids that fail. Do not weaken conftest.
   - Run `bash scripts/test-engine.sh tests/test_standing.py` and see the new tests fail with AttributeError.
3. Implementation in `engine/muster/states.py`, placed right after `standing`:

```python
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
```

   In `standing`, replace the line `revising = name == "asking" and sendback.state(progress.mtimes(card)) is not None` with `revising = name == "asking" and in_revision(name, card)`, and that function's lazy import becomes `from . import pipeline, runs  # lazy: see told_path` (nothing else in it uses `progress` or `sendback`). `in_revision` must be defined above `standing` or below it: Python resolves it at call time, either is fine; keep the three new functions together. Check that no other name `revising` or `in_revision` exists at module level in `states.py` (`rg -n "^def (revising|in_revision|holds_worktree)|^revising" engine/muster/states.py`); the local variable `revising` inside `standing` shadows the new function there, which is fine because `standing` calls `in_revision`, not `revising`.
4. Run the tests again, then `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_standing.py tests/test_states.py`

## Task 2
**cleanup: one rule in all four places; `cleanup.live` deleted**

- **Exists because:** a run at `stopped` or `finished-skipped` whose merged worktree cannot be backed up stays for ever and nobody is told, because the warning path and `answered` use a different test from the removal guard (#674).
- **Model:** sonnet
- **Files:** `engine/muster/cleanup.py`, `engine/tests/test_cleanup.py`, `docs/learnings.md`.
- **Interfaces taken:** `states.holds_worktree(card)` from Task 1 (True when cleanup must neither remove the run's worktree nor ask about it).

Steps:

1. Read in `engine/muster/cleanup.py`: the module docstring, `live` (about line 642), `answered` (about 653), `step` (about 711-790). Read in `engine/tests/test_cleanup.py`: `World` and the `world` fixture (lines 40-230), helpers `standing` (281), `launched` (562), `unfinished` (502), `cleanup_requests` (508), `tap` (514), `window` (242), `removes` (249), and the tests at lines 569-707. `World`'s default pull request is merged.
2. Failing tests first, in `engine/tests/test_cleanup.py`, right after `test_a_live_runs_work_that_cannot_be_preserved_is_kept_after_its_merge`:

```python
def test_a_stopped_runs_merged_work_that_cannot_be_preserved_asks_the_person(world, monkeypatch):
    """#674: stopped stands blocked but never goes on, so the person is asked, as the module docstring says."""
    launched(world, "stopped")
    stored.block("t_1", "capability", "stopped by the human")
    world.status = " M b.py\n"
    monkeypatch.setattr(cleanup, "unpreservable", lambda path, rest: "cannot preserve: b.py is marked assume-unchanged")
    window(world, runs=12)
    (req,) = cleanup_requests()
    assert req["status"] == "open" and req["choices"] == [["Keep it"]] and removes(world) == []


def test_back_up_and_remove_archives_a_run_that_stopped_meanwhile(world):
    """#674: answered() uses the same rule as the removal guard. The request is made while the run is finished (its
    pull request closed unmerged, unsaved work), so this test reaches answered() before and after the fix."""
    launched(world, "finished")
    unfinished(world)
    window(world)
    (req,) = cleanup_requests()
    stored.put("t_1", "stopped")
    stored.block("t_1", "capability", "stopped by the human")
    got = tap(req["id"], "Back up and remove")
    assert (got["status"], got["outcome"]) == ("done", cleanup.REMOVING) and states.standing("t_1") == "gone"
```

   Adapt only what the file's helpers need (for example how `cleanup_requests()` returns rows, or how `world.status` is set: follow `test_a_live_runs_work_that_cannot_be_preserved_is_kept_after_its_merge` for the first and `test_back_up_and_remove_never_archives_a_run_that_is_live_again` (about line 661) for the second, line by line; the first test keeps `World`'s default merged pull request, the second closes it unmerged with `unfinished`). The assertions stay: one open request with the single choice Keep it and nothing removed; and status `done` with outcome `cleanup.REMOVING` and standing `gone`. If conftest's `state_problems` fails a test because `stopped` was stored by hand, list its node id in `engine/tests/state_known.py` `DIFFERS_ARTIFICIAL` with the reason `"the test stores stopped by hand"`. Run `bash scripts/test-engine.sh tests/test_cleanup.py` and see both fail: the first at `(req,) = cleanup_requests()` with "not enough values to unpack" (no request was made; the log says "its run is live"), the second with status `stale` and outcome `cleanup.LIVE`. A reviewer applied both to this code: they fail so before the change, pass after it, and need no `DIFFERS_ARTIFICIAL` entry.
3. Implementation in `engine/muster/cleanup.py`:
   - Delete the function `live`.
   - In `answered`: `if live(req["run_card"]):` becomes `if states.holds_worktree(req["run_card"]):`.
   - In `step`: `alive = live(target.get("run_card"))` becomes `alive = states.holds_worktree(target.get("run_card"))`.
   - In `step`'s removal guard: `if live(run_card) and (states.stored(run_card) or {}).get("name") not in states.NEVER_GO_ON:` becomes `if states.holds_worktree(run_card):`. Keep it where it is, under the lock, right before `remove()`. Replace the two comment lines above it with: `# Read again under the lock: a merged pull request alone never removes the workspace of a run that still holds it (#558; states.holds_worktree is the one rule).`
   - `rg -n "\blive\(" engine/muster/cleanup.py` must then print nothing. `rg -n '"revising"|"asking"' engine/muster/cleanup.py` must print no line of code (comments and docstrings may name them).
   - One effect to know, wanted: the early `forget` at the top of `step` (`if alive and held ...`) no longer ends the warning of a stopped or skipped run, so its request stays open until answered.
   - Module docstring: where it says a run "that goes on (states.standing active or blocked, not stopped or finished-skipped) keeps its worktree", say that the rule is `states.holds_worktree`. In the paragraph that starts "A coding worktree kept that way is never removed", add one sentence: `A run at stopped or finished-skipped holds nothing, so it is asked like any other (#674).`
4. `docs/learnings.md`: in the bullet under `## muster: revising stands ended (2026-12-16)` (about line 1147), replace the words `` `cleanup.live` also reads the stored name (#559) `` with `` `states.holds_worktree` is the one check that knows (#559) `` (the function it names is deleted). Then add one bullet as the last line of the section `## cleanup-live-run (2026-12-16)`, directly before the next `## ` heading, with no blank line added (the file's sections have none before a heading only where they already have none: keep the spacing as it is): `- muster: cleanup asked "does this run still hold its worktree" in three places with three tests (cleanup.live, the removal guard, answered) → a stopped run's merged worktree that could not be backed up stayed for ever with no request (#674). One question gets one function in states (holds_worktree), and tests/test_cleanup_walk.py drives every stored state through it.`
5. Run the Verify command and ruff. Every test that passed before must still pass; do not change an existing test's assertions.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py`

## Task 3
**The other readers of an ended run: `inbox.reviews` skips a revising run**

- **Exists because:** #673 names `inbox.py`, `cleanup.vanished` and `cleanup.resolve` as readers of `standing == "ended"` that may be blind to a revising run; `inbox.reviews` would list a build review for a revising run that no build request covers, while its agent still changes the code. In a real run a send-back answers a build request, so that request usually covers it already: the guard is a defence that costs one clause and closes #673's question.
- **Model:** sonnet
- **Files:** `engine/muster/inbox.py`, `engine/muster/cleanup.py`, `engine/tests/test_inbox.py`.
- **Interfaces taken:** `states.revising(card) -> bool` from Task 1.

Steps:

1. Read `engine/muster/inbox.py` `reviews` (lines 76-100) and `reviewed_run` in the same file; read `engine/tests/test_inbox.py` `test_a_revised_run_is_a_review_until_its_head_has_a_request` (about line 265) for the pattern (`stored.make`, `run(capsys, "decisions", "list", "--json")`).
2. Failing test first, in `engine/tests/test_inbox.py` after that test: `test_a_run_that_revises_is_no_review_until_its_revision_ends(home, capsys)`. It takes the `home` fixture, as its neighbour does. `stored.make("t_1", {}, "finished")` makes a run that `reviewed_run` accepts (it refuses only `role == "debugger"`), with no `review_due` and no build request: assert the reviews list holds one build row for it (this is today's behaviour and must pass before the change: it proves the fixture). Then `stored.put("t_1", "revising")` and `progress.touch("t_1", "revision")` (add `progress` to the file's `from muster import ...` line): assert the reviews list is `[]`. This second assertion fails before the change.
3. Implementation, `engine/muster/inbox.py`: the line `elif standing == "ended" and not mine:  # an ended run no build request covers yet` becomes `elif standing == "ended" and not mine and not states.revising(led):  # an ended run no build request covers yet; a revision's review is due when it ends (revising > finished)`.
4. Comments only, `engine/muster/cleanup.py`:
   - In `vanished`, above `if not runs.ended(run_card, standing):`: `# A revising run stands ended too. Right here: its worktree is gone, so its agent has nothing left to revise.`
   - In `resolve`, extend the comment on `if states.standing(run_card) != "ended":`'s `continue` line to: `# active, blocked, gone, or no Sandboxed run with a stored state. A revising run stands ended: its merge is the move revising > merged.`
5. Run the Verify command and ruff.

**Verify:** `bash scripts/test-engine.sh tests/test_inbox.py tests/test_cleanup.py`

## Task 4
**The walk: every stored state through the real cleanup pass**

- **Exists because:** a new state, or a change to `standing`, must fail a test until someone says what cleanup does with that state's worktree; without it the next gap is found in a review again (the human's rule: the fixes must not leave new issues).
- **Model:** sonnet
- **Files:** new `engine/tests/test_cleanup_walk.py`; `engine/tests/state_known.py` only if conftest needs it.
- **Interfaces taken:** `states.holds_worktree` (Task 1), cleanup as Task 2 left it. Follows the pattern of `engine/tests/test_state_walk.py` (`test_every_move_is_walked`, lines 143-159) and enters where the engine enters: `cleanup.run_once` through the `window` helper, and `cleanup.answered` through `tap`.

Steps:

1. Read `engine/tests/test_cleanup.py` lines 1-300 and 500-710. Import its helpers rather than copying them: `from tests.test_cleanup import World, world, cleanup_state, standing, launched, unfinished, cleanup_requests, tap, window, removes  # noqa: F401  (world and cleanup_state are fixtures)`. `engine/tests/test_states.py` line 11 imports fixtures from another test module the same way.
2. Write `engine/tests/test_cleanup_walk.py`:

```python
"""The cleanup walk: every stored state of states.STATES goes through the real cleanup pass, and the table below says
what cleanup does with that state's worktree. A state the table lacks fails test_every_state_is_walked: a new state
cannot ship until someone says whether its run still holds its worktree (states.holds_worktree; #674, #673)."""
import pytest

from muster import cleanup, progress, states
from tests import stored
from tests.test_cleanup import (  # noqa: F401  (world and cleanup_state are fixtures)
    cleanup_requests,
    cleanup_state,
    launched,
    removes,
    tap,
    unfinished,
    window,
    world,
)

HOLDS = "holds"  # the run holds its worktree: nothing is removed and nobody is asked
FREE = "free"    # it holds nothing: a merged clean worktree is removed, and unsaved work asks the person
# Every name of states.STATES. "asking+revision" is asking with a revision due (it stands ended, and still holds).
WALK = {
    "gone": FREE, "launching": HOLDS, "launch-failed": HOLDS, "working": HOLDS, "asking": HOLDS, "stopped": FREE,
    "recorded": FREE, "dismissed": FREE, "deciding-merge": HOLDS, "finished": FREE, "finished-skipped": FREE,
    "recommended": FREE, "revising": HOLDS, "merging": FREE, "merged": FREE, "not-released": FREE, "releasing": FREE,
    "live": FREE, "not-live": FREE,
}
# The table reads the stored name of a run with no pipeline. Two names also depend on a fact, and each has its own case:
# asking with a revision due stands ended and still holds; merging at the pipeline step build stands active and holds.
FACT_CASES = {"asking+revision": HOLDS, "merging+build": HOLDS}
CASES = [*WALK, *FACT_CASES]


def put(world, case):
    """Store the state by hand, with what makes it stand as it does in a real run."""
    name = case.split("+")[0]
    launched(world, name)
    if name in states.BLOCKED:
        stored.block("t_1", "capability", "by hand")
    if name == "revising" or case.endswith("+revision"):
        d = progress.activity("t_1")
        d.mkdir(parents=True, exist_ok=True)
        (d / "revision").write_text("")
    if name == "asking":
        stored.wait("t_1")
    if case.endswith("+build"):
        at_build("t_1")
    return FACT_CASES.get(case, WALK[name])


def test_every_state_is_walked():
    assert {s["name"] for s in states.STATES} == set(WALK)


@pytest.mark.parametrize("case", CASES)
def test_the_rule_matches_the_table(world, case):
    assert states.holds_worktree("t_1") is False  # no stored state yet
    want = put(world, case)  # on its own line: the state must be stored before the rule is read
    assert states.holds_worktree("t_1") is (want == HOLDS)


@pytest.mark.parametrize("case", CASES)
def test_a_merged_clean_worktree(world, case):
    """The removal guard: removed exactly when the run holds nothing."""
    want = put(world, case)
    window(world, runs=12)
    assert cleanup_requests() == []
    assert (removes(world) == []) is (want == HOLDS)


@pytest.mark.parametrize("case", CASES)
def test_merged_work_that_cannot_be_preserved(world, monkeypatch, case):
    """The warning path: the person is asked exactly when the run holds nothing; nothing is ever removed."""
    want = put(world, case)
    world.status = " M b.py\n"
    monkeypatch.setattr(cleanup, "unpreservable", lambda path, rest: "cannot preserve: b.py is marked assume-unchanged")
    window(world, runs=12)
    assert removes(world) == []
    assert [r["choices"] for r in cleanup_requests()] == ([] if want == HOLDS else [[["Keep it"]]])


@pytest.mark.parametrize("case", [c for c in CASES if c != "gone"])
def test_back_up_and_remove_answered_after_the_state_changed(world, case):
    """answered(): a tap on Back up and remove archives the run exactly when it holds nothing by then."""
    launched(world, "finished")
    unfinished(world)
    window(world, runs=12)
    (req,) = cleanup_requests()
    want = put(world, case)
    got = tap(req["id"], "Back up and remove")
    assert (got["status"], got["outcome"]) == (("stale", cleanup.LIVE) if want == HOLDS else ("done", cleanup.REMOVING))
```

   `at_build(card)` is the one helper to write: it gives the run a pipeline.json whose step is `build`, so `states.standing` reads `merging` as `active`. Write it as `pipeline_run` in `engine/tests/test_status.py` (lines 44-46) makes a pipeline: `from tests import steps`, then `def at_build(card): steps.save(card, {"step": "build", "pr": "u", "tasks": []})`. `test_the_rule_matches_the_table[merging+build]` fails if that does not make `states.standing` read `active`: then read `pipeline.exists` and give the run what it needs. In `put`, use `progress.touch("t_1", "revision")` in place of the three lines that write the revision file if you prefer: both make a revision due.
3. Run `bash scripts/test-engine.sh tests/test_cleanup_walk.py`. A reviewer ran this file's first four tests (without the `merging+build` case) against Tasks 1 and 2 applied: every assertion passed, and 18 tests then failed only at conftest's teardown ("stored <state> but the records do not fit it"): the states `launching`, `deciding-merge`, `finished-skipped`, `recommended`, `merging`, `merged`, `releasing`, `live` and `not-live`, each in `test_a_merged_clean_worktree` and in `test_merged_work_that_cannot_be_preserved`. Expect the same, plus whatever `merging+build` adds. The table's HOLDS and FREE values are the design and must not change to make a test pass: `HOLDS` is exactly `launching, launch-failed, working, asking, deciding-merge, revising` (and `asking` with a revision due). What may need adapting is only the scaffolding, and each adaptation gets a one-line comment that says why:
   - A helper's real signature or return shape (read it in `test_cleanup.py`). `put` calls `launched` a second time in the last test: if `launched` cannot run twice on one run, use `stored.put("t_1", name)` there.
   - conftest's `state_problems` failing a case because records stored by hand do not fit the state's row (`engine/tests/conftest.py` lines 114-232): add exactly the node ids that fail at teardown to `engine/tests/state_known.py` `DIFFERS_ARTIFICIAL` (shape `tests/test_cleanup_walk.py::<test>[<case>]`), reason `"the cleanup walk stores each state by hand"`. conftest also fails an entry that is listed and not seen, so never list an id that passes: build the entries from an explicit tuple of the failing case names for each test, not from all of `CASES`.
   - A FREE state for which the real pass does something else than "removed" or "asked" for a reason that is not the rule (the reviewer's run found none; `inbox.end_run` refusing an archive in the last test, which leaves the request `answered` with an outcome that starts "Not removed yet", would be one): keep the state in the walk, give that case its own expected value in the test with a comment that names the function that decides it, and say so in your report. Never drop a state from `WALK`. If a HOLDS state is removed or asked, or a FREE state at `stopped`, `finished-skipped` or `finished` is neither removed nor asked, that is a bug in Task 1 or Task 2: stop and report it, do not edit the table.
4. Prove the walk can fail (the learnings rule "its review mutates the engine to see the walk fail"): temporarily change `holds_worktree` in `engine/muster/states.py` so the `blocked` branch returns `True`, run the walk, see `stopped` cases fail, and restore the file (`git diff engine/muster/states.py` must be empty afterwards). Say in your report which tests failed.
5. Run ruff.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup_walk.py tests/test_cleanup.py`

## Task 5
**Web Home: "Remove worktree" on an empty track**

- **Exists because:** an archived Full access run that made no commit leaves a track whose only step is Start, and the person must run `git worktree remove` by hand (#663). The same holds for any empty worktree.
- **Model:** sonnet
- **Files:** `home/model.js`, `home/actions.js`, `home/server.js`, `home/row-action.test.js`, `home/model.test.js`, `home/load.test.js`, `home/AGENTS.md`. Read `home/AGENTS.md` first: its rules apply.
- **Interfaces:** `rowAction(lane, row, here)` gains the field `remove`: `null`, or a step `{ kind: "remove", label: "Remove worktree", task, model: "haiku" }`. `rowAction`'s only consumers are in `home/` (`server.js`, `actions.js` and tests).

Steps:

1. Read `home/model.js` lines 384-427 (`removeTask`, `nextStep`, `STEP_KINDS`, `rowStep`, `rowAction`), `home/actions.js` `step` (lines 129-135), `home/server.js` `actOf` (51-67), `actions` (113-118) and `POST /next` (406-421), `home/row-action.test.js` whole, `home/load.test.js` lines 667-680.
2. Failing tests first:
   - `home/row-action.test.js`: a new `test("an empty track also offers Remove worktree", ...)` using the file's `track(over)` fixture and its flight lane (add `removeTask` to the file's import from `./model.js`, and `removeAct` to its import from `./server.js`). `rowAction` on a row of `track({ ahead: 0 })` gives `step.kind === "agent"`, `step.label === "Start"`, and `remove` deep-equal to `{ kind: "remove", label: "Remove worktree", task: removeTask(item), model: "haiku" }`; `remove.task` matches `/no commit of its own/` and `/git worktree remove "\/w\/x"/` and does not match `/merged/`. Each of these gives `remove === null`: `track()` (ahead unknown), `track({ ahead: null })`, `track({ ahead: 1 })`, `track({ ahead: 0, pr: { number: 1, isDraft: true, url: "u" } })`, `track({ ahead: 0, agents: [{ status: "idle", address: "a" }] })`, `track({ ahead: 0, run: <any run object the file already uses> })`, `track({ ahead: 0, merged: true })` (its step is already the remove step), and a backlog row with no item. Also assert with `actOf` (as lines 78-91 do, `up: true`) that the step web Home draws for `track({ ahead: 0 })` is still the Start post `a`, and that `removeAct(a, rowAction(lane, row, here))` deep-equals `{ label: "Remove worktree", post: "/next", fields: { ...a.fields, step: "Remove worktree" } }`; that `removeAct` gives `null` for `track()` (not empty), for `a === null`, and for `a = { label: "Started", done: true }` (the tap is remembered: no second button).
   - `home/model.test.js`, in or beside `test("nextStep: pr, focus, remove, agent")`: `removeTask` of a merged track still starts `This branch is merged.`; of a track with `merged: false` it starts `This branch has no commit of its own.`.
   - `home/load.test.js`, after line 680, with the same helpers (`aTrack`, `engineOf`, `onBranch`, `rowOf`, `openedBy`): for `const empty = aTrack({ ahead: 0, merged: false, pr: null, run: null, agents: [] })` (every field `isEmpty` reads, given outright), `e.L.step(rowOf(empty), { ...e.o, label: "Remove worktree", branch: "feat/x" })` gives `done.folder === "/r"` and the opened agent's text matches `/git worktree remove "\/w\/x"/`; `label: "Start"` on the same row still starts the agent step in the worktree; `label: "Remove worktree"` on `aTrack({ ahead: 1, merged: false, pr: null, run: null, agents: [] })` (not empty) is refused with the existing "This row changed" text.
   - Run `node --test home/*.test.js` and see the new tests fail.
3. Implementation, `home/model.js`:

```js
// What an agent is told to do with a track's worktree that can go: a merged track's, or an empty one's (isEmpty).
export const removeTask = (t) => `${t.merged ? "This branch is merged." : "This branch has no commit of its own."} Run: git worktree remove "${t.path}" (never --force; if it refuses, say why and stop), then git branch -d ${t.branch} (never -D; if it refuses, say why and stop). Then stop.`;
const removeStep = (t) => ({ kind: "remove", label: "Remove worktree", task: removeTask(t), model: "haiku" }); // two git commands: the cheapest model does them
// An empty track: a worktree with no commit of its own, no pull request, no agent and no run (an archived run is not listed). Unknown ahead (null) is not empty.
// Its files may still be unsaved: git worktree remove refuses those, and the agent says so (#663).
export const isEmpty = (t) => !!t?.path && !t.merged && t.ahead === 0 && !t.pr && !t.run && !(t.agents ?? []).length;
```

   In `nextStep`, the merged line becomes `if (t.merged) return removeStep(t);`. Keep `removeTask`'s existing sentence for a merged track byte-for-byte except the added `; if it refuses, say why and stop` after `never -D` (update any test that compares the whole string). In `rowAction`: the no-item return gains `remove: null`; the other return becomes

```js
  const step = rowStep(lane, it);
  return { ask: row.requests?.length ? "answer" : row.approve ? "approve" : row.reply ? "reply" : null, step, remove: step?.kind === "agent" && isEmpty(it) ? removeStep(it) : null, archive: archivable(it.run, it.requests ?? []), retry: retryable(it.run, it.requests ?? []) };
```

   Update the comment above `rowAction` ("Gives { ask, step, archive, retry }") to name `remove`: `remove: a second step, "Remove worktree", for an empty track whose step is an agent step (isEmpty), else null.`
4. Implementation, `home/actions.js` `step`: it reads only `rowAction(...).step` today. Change its first line so the tapped label picks between the two:

```js
    const read = await this.loadMuster(on, call, true), at = find(), a = at ? rowAction(at.lane, at.row) : null, s = a ? (a.remove && a.remove.label === label ? a.remove : a.step) : null;
```

   The rest of the function stays as it is (the `AGENT_STEPS` check, the label check, `folder`, `startAgent`).
5. Implementation, `home/server.js`: beside `actOf`, one exported pure function (the test reads it; `server.test.js` has no test that draws a real row through `actions`, so the rule lives where a test can reach it):

```js
// The second button of an empty track (rowAction's remove), or null: drawn only while the row's own step is still a live post to /next (not "Started", not a link).
export const removeAct = (a, o) => (o?.remove && a?.post === "/next" ? { label: o.remove.label, post: "/next", fields: { ...a.fields, step: o.remove.label } } : null);
```

   In `actions`, after `const step = ...`:

```js
  const r = removeAct(a, o), remove = r ? post(r.post, { ...r.fields, ...extra }, r.label, "nokey", null, pick()) : ""; // nokey: Enter never presses it (home.js); pick(): the same agent menu as the step's form
  return step + remove + (o.retry ? post("/retry", f, RETRY.label) : "") + (o.archive ? post("/archive", f, "Archive") : "");
```

   `POST /next` needs no change: it finds the row by key, requires that `actOf` still draws a `/next` post for it, and passes the form's `step` label to `core.step`. The tap is remembered under the same `tapKey` as Start, so for a minute neither button is drawn again; that is wanted. The Track page draws its rail with the same `actions`, so it gets the button with no change.
6. `home/AGENTS.md`: in the sentence "The model decides each row's action (`rowAction`: Answer or Reply, the row's step, and whether Archive and Try again are offered)", add `, and a second step "Remove worktree" for an empty track (`isEmpty`: no commit of its own, no pull request, no agent, no run)` before the closing parenthesis.
7. Run `node --test home/*.test.js` and `bash hooks/glossary.test.sh`.

**Verify:** `node --test home/*.test.js`

## Not in this plan

- A check for an agent session that the multiplexer does not list, before Remove worktree is offered. Accepted: the person taps the button on a row they see; a worktree with unsaved files is refused by git; a clean worktree with no commit of its own holds no work. The merged track's button has the same limit today.

- A column "holds its worktree" in `states.STATES`, and Archive asking about the worktree: offered to the human and not chosen (see the design).
- The other readers of `standing == "ended"` outside cleanup and inbox (`conflicts.py`, `adhoc.py`, `intake.py`): #673 names none of them and none was traced to a failure.
