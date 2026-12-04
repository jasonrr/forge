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
