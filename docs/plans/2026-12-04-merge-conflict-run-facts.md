# Plan: gather what a merge-conflict run does differently (issue #240)

Goal: a run that resolves merge conflicts is marked by `run["lands"]` (set by `conflicts.start` through `adhoc.launch_run`). Today the pipeline and publish each test that mark where they differ. This plan moves the four differences the issue names (whether an empty change is allowed, which choices a stop offers, what follows the last task, which pull request gets the comments) into one new module, `engine/muster/lands.py`, as small named functions. No behaviour changes: every rule in `docs/decisions/2026-12-03-merge-conflicts.md` stays as it is. The issue has no comments.

Branch: `chore/merge-conflict-run-facts`

Whole-feature verify (offline, inside the sandbox): `bash scripts/test-engine.sh tests/test_lands.py tests/test_publish.py tests/test_pipeline_questions.py tests/test_pipeline_loop.py tests/test_pipeline_park.py tests/test_pipeline_design.py tests/test_pipeline_branch.py`

**Tests outside the sandbox.** `tests/test_conflicts.py` is the main test file for conflict runs (real git, a conflict run end to end), but it cannot pass inside the sandbox. No task runs or edits `tests/test_conflicts.py`, `tests/test_bridge.py`, `tests/test_cards.py`, `tests/test_outside_push.py`, `tests/test_revision_retry.py` or `tests/test_slack.py`. The coordinator runs `bash scripts/test-engine.sh tests/test_conflicts.py` and the whole engine suite outside the sandbox before the merge. Each task instead tests its new functions directly in a new file, `engine/tests/test_lands.py`, plus the existing pipeline and publish test files that cover the ordinary (not conflict) path of each line it changes.

**Why a new module and not `conflicts.py`.** The issue says "such as conflicts.py". But `conflicts.py` imports `adhoc`, `pipeline` and `publish` at its top, so those three could reach it only through a lazy import inside each function (as `pipeline.land_step` and `pipeline.halt` do now), which would add about ten more lazy imports. `lands.py` imports nothing at all (it only reads the run dict), so `pipeline`, `publish` and `adhoc` import it at their top with no cycle possible. `conflicts.py` keeps everything that acts: `notice`, `start`, `over`, `land`, `end`, `remove`. Task 1 adds a test that `lands.py` has no import statement, and that each of `muster.lands`, `muster.publish`, `muster.pipeline`, `muster.adhoc`, `muster.conflicts` imports first in a fresh interpreter (the import check for every later task too).

Followed: the lazy-import comments in `engine/muster/pipeline.py` (`advance`, `halt`, `land_step`) for why the cycle matters; `engine/muster/pulls.py` (a small module of plain functions that one concern was gathered into, issue #285) for the shape; `docs/learnings.md` entries on Verify lines (whole test files that pass inside the wall, no `-k`, no counts of failing tests). Engine rules in `engine/AGENTS.md` are untouched: no Hermes surface is involved.

## Every read of the mark, and what this plan does with it

Line numbers are main as of 5be75ee.

| Where | What it decides | This plan |
|---|---|---|
| `publish.py:65-66` `open_prs` | which branch's pull requests (the finished run's) | moved: `lands.pr_branch` (Task 1) |
| `publish.py:196` `publish` | commit only, no push, no pull request | moved: `lands.owns_pull_request` (Task 1) |
| `publish.py:221` `set_body` | the body is the finished run's: leave it | moved: `lands.owns_pull_request` (Task 1) |
| `publish.py:231-232` `comment` | comment marker prefixed with the head, on someone else's pull request | moved: `lands.comment_marker` (Task 1) |
| `pipeline.py:1196` `coder_step` | an unchanged first round passes to the review | moved: `lands.may_be_unchanged` (Task 2) |
| `pipeline.py:1224` `tick` | the p3 comment names the task by its title | moved: `lands.task_name` (Task 2) |
| `pipeline.py:1624` `fix` | p2 findings at the round limit never park | moved: `lands.parks` (Task 2) |
| `pipeline.py:1717` `finish_tasks` | after the last task: land, no branch review | moved: `lands.after_tasks` (Task 3) |
| `pipeline.py:1817` `stop` | what Stop says | moved: `lands.stop_says`, `lands.STOP_SAYS` (Task 3) |
| `pipeline.py:1818-1819` `stop` | no Skip choice | moved: `lands.can_skip` (Task 3) |
| `pipeline.py:1919` `skip` | a Skip typed anyway halts | moved: `lands.can_skip` (Task 3) |
| `pipeline.py:1978-1979` `halt` | what the blocked card says about the pull request | moved: `lands.stopped_says` (Task 3) |
| `pipeline.py:1982-1985` `halt` | the stopped run's copy is removed | left: it acts (`conflicts.remove`), so it stays a lazy call into `conflicts`; a pure module cannot call it |
| `pipeline.py:908` `advance` | a conflict run whose launch was killed is recovered by the flush | left: it acts (`core.subscribe`, `adhoc.recover`) on the run's start, not one of the four facts; a predicate for it would only rename the mark |
| `pipeline.py:932-936` `advance` | the run ends when its pull request moved on | left: already one lazy call into `conflicts.over`, which acts |
| `pipeline.py:639` `start_session` | the first session adopts the branch `conflicts.start` made | left: how the run's start is launched, owned by `conflicts.start`; a predicate would only rename the mark |
| `pipeline.py:674` `ensure_sessions.prepare` | the branch's commits are the task, not reused work | left: same start, same reason as 639 |
| `adhoc.py:491-492, 497-498` `role_prepare` | the prepare command runs on the base's files (a recorded deviation in the decision) | left: it acts with git on the worktree; a predicate would only rename the mark |
| `adhoc.py:630, 640, 824-825` `launch_run` | writes the mark | left: the one writer |
| `conflicts.py` (lines 26, 83, 152-203) | the conflict run's own module | left: it is the module that owns these runs |

## Task 1

**`lands.py` with the pull request facts, used by publish**

- **Exists because:** publish tests the mark in four places for one fact (the pull request is the finished run's); without one named place the next change to conflict runs has to find them all again (issue #240).
- **Model:** sonnet
- **Files:** create `engine/muster/lands.py`; create `engine/tests/test_lands.py`; edit `engine/muster/publish.py` (`open_prs`, `publish`, `set_body`, `comment` and the import line). `engine/tests/test_publish.py` may be edited only if a test there needs it (its fakes replace `pulls.of_branch` and `core.run`, whose calls do not change).
- **Interfaces:** gives `lands.pr_branch(run) -> str`, `lands.owns_pull_request(run) -> bool`, `lands.comment_marker(run, marker) -> str`. Every function takes the run dict as `run.json` holds it; `run["lands"]` is `{"card", "pr", "branch", "head", "base"}` when set (`conflicts.start`). Signatures of the publish functions do not change.
- **Cycle:** `lands.py` has no import statement at all; `publish.py` adds `lands` to its existing `from . import config, core, pulls, runs` line (keep it sorted: `config, core, lands, pulls, runs`).

Steps, test first:

1. Write `engine/tests/test_lands.py`:

```python
"""lands: what a run that resolves merge conflicts does differently (docs/decisions/2026-12-03-merge-conflicts.md).
tests/test_conflicts.py runs these runs end to end; it runs outside the sandbox."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import muster.lands as lands

RUN = {"branch": "feat/x", "card": "t_1"}
LANDS = {**RUN, "branch": "chore/merge-pr-9-abc", "lands": {"card": "t_0", "pr": "https://github.com/o/r/pull/9",
                                                            "branch": "feat/y", "head": "a" * 40, "base": "b" * 40}}


def test_lands_imports_nothing():
    tree = ast.parse(Path(lands.__file__).read_text())
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


@pytest.mark.parametrize("module", ["lands", "publish", "pipeline", "adhoc", "conflicts"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)


def test_the_pull_request_is_the_finished_runs():
    assert lands.pr_branch(RUN) == "feat/x"
    assert lands.pr_branch(LANDS) == "feat/y"
    assert lands.owns_pull_request(RUN) and not lands.owns_pull_request(LANDS)


def test_a_comment_marker_names_the_head_on_another_runs_pull_request():
    assert lands.comment_marker(RUN, "task-1-p3") == "task-1-p3"
    assert lands.comment_marker(LANDS, "task-1-p3") == "merge-aaaaaaaaaaaa-task-1-p3"
```

   It fails: there is no `muster.lands`.

2. Create `engine/muster/lands.py`:

```python
"""lands: what a run that resolves merge conflicts does differently in the pipeline and in publish. Such a run is marked
by run["lands"] (the finished run's card, pull request, branch, head, and the base commit merged), which conflicts.start
gives adhoc.launch_run (docs/decisions/2026-12-03-merge-conflicts.md). This module only reads the run: it imports
nothing, so pipeline, publish and adhoc import it at their top. What acts on these runs (start, land, end) is conflicts.
"""


def pr_branch(run):
    """The branch whose pull request the run works on: the finished run's, for a conflict run."""
    return (run.get("lands") or run)["branch"]


def owns_pull_request(run):
    """Whether publish pushes the run's branch, opens its pull request and writes its body. A conflict run does none of
    these: the pull request is the finished run's, and conflicts.land pushes."""
    return not run.get("lands")


def comment_marker(run, marker):
    """The marker of a comment, once per run: on the finished run's pull request, whose own comments have the same
    markers, a conflict run's names the head it merges."""
    return f"merge-{run['lands']['head'][:12]}-{marker}" if run.get("lands") else marker
```

3. In `engine/muster/publish.py`:
   - `open_prs`: replace `(run.get("lands") or run)["branch"]` with `lands.pr_branch(run)`. Docstring: `"""The pull requests the run works on (lands.pr_branch)."""`.
   - `publish`: the early return `if run.get("lands"): return` (two lines) becomes `if not lands.owns_pull_request(run): return` (two lines). The commit before it stays where it is.
   - `set_body`: the early return `if run.get("lands"): return  # the pull request is another run's` (two lines) becomes `if not lands.owns_pull_request(run): return` (two lines).
   - `comment`: replace the two lines `if run.get("lands"): ...` / `marker = f"merge-..."` with `marker = lands.comment_marker(run, marker)`, before the `re.fullmatch` check, as now.
   - After this, `grep -n 'lands"' engine/muster/publish.py` finds nothing.

Behaviour to keep: a conflict run still commits in `publish` and returns before `ahead` (so no `NothingToPublish` for it); its marker is still checked against `[a-z0-9-]+` after the prefix is added.

**Verify:** `bash scripts/test-engine.sh tests/test_lands.py tests/test_publish.py`

## Task 2

**The coder and review differences: an empty first round, the task's name, no parking**

- **Exists because:** the issue's note: a conflict run also goes through the coder and review steps, and three lines there test the mark; `state["step"] == "land"` cannot replace them.
- **Model:** sonnet
- **Files:** `engine/muster/lands.py` (add three functions), `engine/tests/test_lands.py` (add tests), `engine/muster/pipeline.py` (`coder_step` near line 1195, `tick` near line 1224, `fix` near line 1624, and the top `from . import (...)` list).
- **Interfaces:** takes `lands.py` from Task 1. Gives `lands.may_be_unchanged(run, task) -> bool`, `lands.task_name(run, task) -> str`, `lands.parks(run) -> bool`. `task` is one entry of `state["tasks"]` (keys `n`, `title`, and `fix` once a review blocked it).
- **Cycle:** add `lands` to pipeline's existing top `from . import (adhoc, config, core, ...)` list in alphabetical place. `lands` imports nothing, so no cycle; `test_each_module_imports_first_with_no_cycle` from Task 1 proves it for `pipeline` and `conflicts`.

Steps, test first:

1. Add to `engine/tests/test_lands.py`:

```python
def test_only_a_conflict_runs_first_round_may_change_nothing():
    task = {"n": 1, "title": "Resolve the conflicts"}
    assert lands.may_be_unchanged(LANDS, task)  # a merge can be right as git left it: its reviewer says
    assert not lands.may_be_unchanged(LANDS, {**task, "fix": {"base": "c" * 40, "feedback": "x"}})
    assert not lands.may_be_unchanged(RUN, task)


def test_a_conflict_run_names_its_task_by_title():
    task = {"n": 1, "title": "Resolve the conflicts of PR #9 with main"}
    assert lands.task_name(RUN, task) == "Task 1"
    assert lands.task_name(LANDS, task) == "Resolve the conflicts of PR #9 with main"


def test_a_conflict_run_never_parks():
    assert lands.parks(RUN) and not lands.parks(LANDS)
```

   They fail: the functions do not exist.

2. Add to `engine/muster/lands.py`:

```python
def may_be_unchanged(run, task):
    """Whether a coder round that changed nothing still goes to the review: only a conflict run's first round, whose
    merge can be right as git left it (its reviewer says). A fix round must change something."""
    return bool(run.get("lands")) and not task.get("fix")


def task_name(run, task):
    """How a pull request comment names the task: a conflict run's one task by its title, on a pull request whose own
    comments already speak of Task 1."""
    return task["title"] if run.get("lands") else f"Task {task['n']}"


def parks(run):
    """Whether findings with no p1 left at a task's round limit may be parked in an issue and the task ticked. Never in
    a conflict run: a resolution a review still blocks is not landed, the run asks instead."""
    return not run.get("lands")
```

3. In `engine/muster/pipeline.py`:
   - `coder_step`: the condition

```python
    if publish.head(run) == (task["fix"]["base"] if task.get("fix") else task["base"]) and (
            task.get("fix") or not run.get("lands")):  # a merge can be right as git left it: its reviewer says
```

     becomes

```python
    if (publish.head(run) == (task["fix"]["base"] if task.get("fix") else task["base"])
            and not lands.may_be_unchanged(run, task)):
```

     (same truth table: stop when unchanged and (a fix round, or not a conflict run)).
   - `tick`: `f"{task['title'] if run.get('lands') else f'Task {n}'}: notes from the review, not fixed"` becomes `f"{lands.task_name(run, task)}: notes from the review, not fixed"`. The marker argument `f"task-{n}-p3"` is unchanged.
   - `fix`: `and not run.get("lands")` becomes `and lands.parks(run)`.

Behaviour to keep: an ordinary run's unchanged round still stops with code `unchanged`; its p3 comment still starts `Task 1: notes from the review, not fixed` (asserted in `tests/test_pipeline_loop.py` and `tests/test_pipeline_park.py`); it still parks at the round limit with no p1.

**Verify:** `bash scripts/test-engine.sh tests/test_lands.py tests/test_pipeline_loop.py tests/test_pipeline_park.py`

## Task 3

**The stop and the end: no Skip, what Stop says, what follows the last task**

- **Exists because:** the issue names "which choices a stop offers" and "what follows the last task"; five lines in `stop`, `skip`, `halt` and `finish_tasks` test the mark for them, and `LANDS_STOP_SAYS` sits apart from them in pipeline's constants.
- **Model:** sonnet
- **Files:** `engine/muster/lands.py` (add `STOP_SAYS` and four functions), `engine/tests/test_lands.py`, `engine/tests/test_pipeline_questions.py` (one new test), `engine/muster/pipeline.py` (remove `LANDS_STOP_SAYS` at line 49-50; `finish_tasks` near 1717; `stop` near 1817-1819; `skip` near 1919; `halt` near 1978-1980).
- **Interfaces:** takes `lands.py` and pipeline's `lands` import from Tasks 1-2. Gives `lands.STOP_SAYS: str`, `lands.stop_says(run, default) -> str`, `lands.can_skip(run) -> bool`, `lands.stopped_says(run) -> str | None`, `lands.after_tasks(run) -> str | None` (the step that follows the last task, or None for the usual branch review or conclude). Nothing outside `pipeline.py` reads `pipeline.LANDS_STOP_SAYS` (checked with `rg LANDS_STOP_SAYS` over the whole repository); after the task nothing reads it at all.
- **Cycle:** none added: pipeline already imports `lands` at its top (Task 2), and `lands` still imports nothing. The lazy `from . import conflicts` inside `halt` stays as it is.

Steps, test first:

1. Add to `engine/tests/test_lands.py`:

```python
def test_a_conflict_runs_stop_offers_no_skip_and_says_the_pull_request_keeps_its_conflicts():
    assert lands.can_skip(RUN) and not lands.can_skip(LANDS)  # half a merge is no merge
    assert lands.stop_says(RUN, "usual") == "usual"
    assert lands.stop_says(LANDS, "usual") == lands.STOP_SAYS == (
        "End the run here. The pull request stays as it is, with its conflicts. What this run changed is saved as a "
        "patch file in the run's folder.")
    assert lands.stopped_says(RUN) is None
    assert lands.stopped_says(LANDS) == ("The pull request keeps its conflicts: https://github.com/o/r/pull/9. To have "
                                         "muster try again, archive this card.")


def test_a_conflict_run_lands_after_its_task():
    assert lands.after_tasks(LANDS) == "land"  # the task's review read the whole resolution
    assert lands.after_tasks(RUN) is None
```

   And to `engine/tests/test_pipeline_questions.py`, after `test_a_stop_has_three_choices_and_a_pick` (same fixtures, `import muster.lands as lands` added to its imports):

```python
def test_a_conflict_runs_stop_has_no_skip(pipe):
    lands_on = {"card": "t_0", "pr": "https://github.com/o/r/pull/9", "branch": "feat/y", "head": "a" * 40,
                "base": "b" * 40}
    pipeline.stop({**run(pipe), "lands": lands_on}, state(pipe), "the coder changed nothing for this task", "unchanged")
    [req] = requests(pipe)
    q = req["questions"][0]
    assert req["choices"] == [["Retry", "Stop the pipeline"]]
    assert [o["description"] for o in q["options"]][-1] == lands.STOP_SAYS
```

   The `lands` tests fail: the functions do not exist. The `test_pipeline_questions.py` test passes on main already (it pins today's behaviour through the refactor); if `stop` reads the run back from disk anywhere instead of using the dict it is given, save the run with the mark first (`core.save_json(runs.run_dir(card) / "run.json", ...)`, as `pipeline.set_verify` does) rather than changing `stop`.

2. Add to `engine/muster/lands.py` (the text of `STOP_SAYS` is moved from `pipeline.LANDS_STOP_SAYS` unchanged):

```python
STOP_SAYS = ("End the run here. The pull request stays as it is, with its conflicts. What this run changed is saved as a "
             "patch file in the run's folder.")


def stop_says(run, default):
    """What the Stop choice says: the pull request keeps its conflicts, for a conflict run."""
    return STOP_SAYS if run.get("lands") else default


def can_skip(run):
    """Whether a stop offers Skip. Never in a conflict run: half a merge is no merge, so a Skip typed anyway stops it."""
    return not run.get("lands")


def stopped_says(run):
    """What a stopped conflict run's blocked card says about the pull request; None for any other run."""
    if run.get("lands"):
        return f"The pull request keeps its conflicts: {run['lands']['pr']}. To have muster try again, archive this card."
    return None


def after_tasks(run):
    """The step after the last task when it is not the usual one: a conflict run lands, with no branch review, since
    its task's review read the whole resolution."""
    return "land" if run.get("lands") else None
```

3. In `engine/muster/pipeline.py`:
   - Delete the `LANDS_STOP_SAYS = (...)` constant (two lines).
   - `finish_tasks`: the two lines `if run.get("lands"):  # the task's review read the whole resolution` / `return goto(run, state, "land")` become `if step := lands.after_tasks(run):` / `return goto(run, state, step)`.
   - `stop`: the Stop option's description becomes `lands.stop_says(run, STOP_SAYS)`; the two lines `if run.get("lands"):` / `del options[1]  # half a merge is no merge` become `if not lands.can_skip(run):` / `del options[1]  # half a merge is no merge`.
   - `skip`: `if state["step"] == "debug" or run.get("lands"):` becomes `if state["step"] == "debug" or not lands.can_skip(run):` (comment kept).
   - `halt`: the `pr = (...)` expression becomes `pr = lands.stopped_says(run) or (f"The pull request stays a draft: {state['pr']}" if state["pr"] else "No pull request was opened." + saved(card))` (wrapped to the line length). The block after it, `if run.get("lands"): from . import conflicts ... conflicts.remove(run, state)`, stays as it is: it acts, and only `conflicts` can.
   - After this, `grep -n 'lands' engine/muster/pipeline.py` finds only lines 639, 674, 908, 932, the `halt` block that calls `conflicts.remove`, the `land_step` lazy import, and the new `lands.` calls (see the table above for why each stays).

Behaviour to keep: an ordinary stop offers `Retry`, `Skip`, `Stop the pipeline` with `STOP_SAYS` (asserted in `tests/test_pipeline_questions.py`); a halted ordinary run's card ends `No pull request was opened.` plus the saved drafts (asserted in `tests/test_pipeline_design.py`); an ordinary run goes to `branch-review` or `conclude` after its last task (`tests/test_pipeline_branch.py`).

**Verify:** `bash scripts/test-engine.sh tests/test_lands.py tests/test_pipeline_questions.py tests/test_pipeline_loop.py tests/test_pipeline_design.py tests/test_pipeline_branch.py`

## Task 4

**Name `lands` in the manual's module map**

- **Exists because:** `docs/muster/architecture.md`'s module map lists `conflicts` as the place for these runs; with no row for `lands` a reader looks for the four differences in the wrong module.
- **Model:** haiku
- **Files:** `docs/muster/architecture.md` only. Nothing else becomes wrong: `AGENTS.md` and `engine/AGENTS.md` name neither module, `docs/muster/reference.md` describes `run.json`'s `lands` key, which does not change, and the decision file names no function.
- **Interfaces:** none.

Steps:

1. In the `## Module map` table, right after the row of the `conflicts` module, add this row:

```markdown
| `lands` | What a conflict run (`run["lands"]`) does differently in the pipeline and in publish: the pull request it works on, an empty first round, no Skip, and landing after its task. Reads the run only and imports nothing |
```

**Verify:** `/usr/bin/grep -n '^| .lands. | What a conflict run' docs/muster/architecture.md`

## Not in this plan

- The reads left in place (table above). Gathering those too would need either predicates that only rename the mark or moving acting code (git, kanban) into a module that today acts on nothing; say so if you want it.
- Any change to `conflicts.py`, to the decision's behaviour, or to the `lands` key in `run.json`.
