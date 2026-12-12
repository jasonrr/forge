"""A Sandboxed launch on a branch ends that branch's Full access record, once its worktree is gone."""
import pytest

from muster import core, launcher, runs, status, track
from tests.test_runs import board, clone, launch, srt  # noqa: F401 - fixtures

CARD = "t_fa1"


def full_access(board, worktree):
    board["cards"][CARD] = "ready"
    core.save_json(runs.run_dir(CARD) / "run.json", {
        "card": CARD, "repo": "o/r", "branch": "fix/x", "base": "main", "kind": track.KIND, "worktree": str(worktree),
        "launch": {"clone": "/c", "branch": "fix/x", "base": "main", "path": str(worktree)}})


def test_a_launch_ends_the_record_of_a_removed_worktree(board, clone, srt, tmp_path, monkeypatch):  # noqa: F811
    full_access(board, tmp_path / "gone")
    run = launch(clone)
    monkeypatch.setattr(status, "cards", lambda comments=True: [
        {"id": c, "title": "T", "status": s, "key": None, "block_kind": None, "comments": []}
        for c, s in board["cards"].items() if s != "archived"])
    assert launcher.card_status(CARD) == "archived"
    assert runs.load(CARD)["retired"]["reason"] == "a Sandboxed run took the branch"
    assert [r["card"] for r in status.snapshot()["runs"]] == [run["card"]]


def test_a_launch_ends_every_gone_record_of_the_branch(board, clone, srt, tmp_path):  # noqa: F811
    full_access(board, tmp_path / "gone")
    board["cards"]["t_fa0"] = "ready"  # a second Full access card of the branch (a re-added worktree), also gone
    core.save_json(runs.run_dir("t_fa0") / "run.json", {**runs.load(CARD), "card": "t_fa0", "worktree": str(tmp_path / "gone0")})
    run = launch(clone)
    assert run["card"] not in (CARD, "t_fa0")
    assert {launcher.card_status(c) for c in (CARD, "t_fa0")} == {"archived"}


def test_a_launch_leaves_the_record_while_its_worktree_is_there(board, clone, srt, tmp_path):  # noqa: F811
    (tmp_path / "wt").mkdir()
    full_access(board, tmp_path / "wt")
    with pytest.raises(core.LaunchError, match="already has run " + CARD):
        launch(clone)
    assert launcher.card_status(CARD) != "archived" and "retired" not in runs.load(CARD)
