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


def test_only_a_conflict_runs_first_round_may_change_nothing():
    task = {"n": 1, "title": "Resolve the conflicts"}
    assert lands.may_be_unchanged(LANDS, task)  # a merge can be right as git left it: its reviewer says
    assert not lands.may_be_unchanged(LANDS, {**task, "fix": {"base": "c" * 40, "feedback": "x"}})
    assert not lands.may_be_unchanged(RUN, task)


def test_a_conflict_run_names_its_task_by_title():
    task = {"n": 1, "title": "Resolve the conflicts of PR #9 with main"}
    assert lands.task_name(RUN, task) == "Task 1"
    assert lands.task_name(LANDS, task) == "Resolve the conflicts of PR #9 with main"


def test_a_conflict_run_never_files_unfixed():
    assert lands.may_file_unfixed(RUN) and not lands.may_file_unfixed(LANDS)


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
