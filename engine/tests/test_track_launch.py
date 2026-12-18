"""A Sandboxed launch on a branch ends that branch's Full access record, once its worktree is gone."""
import pytest

from muster import adhoc, core, launcher, runs, status, track
from tests.test_runs import clone, launch, machine, srt  # noqa: F401 - fixtures

CARD = "t_fa1"


@pytest.fixture(autouse=True)
def registry(machine, clone, monkeypatch, tmp_path):
    run = core.run

    def git(argv, **kw):
        if argv == ["git", "-C", "/c", "worktree", "list", "--porcelain", "-z"]:
            return f"worktree /c\0HEAD {'a' * 40}\0branch refs/heads/main\0\0"
        if argv == ["git", "-C", "/c", "rev-parse", "--path-format=absolute", "--git-common-dir"]:
            return str(tmp_path) + "\n"
        return run(argv, **kw)

    monkeypatch.setattr(core, "run", git)


def full_access(machine, worktree):
    core.save_json(runs.run_dir(CARD) / "run.json", {
        "card": CARD, "repo": "o/r", "branch": "fix/x", "base": "main", "kind": track.KIND, "nonce": "n", "worktree": str(worktree),
        "launch": {"clone": "/c", "branch": "fix/x", "base": "main", "path": str(worktree)}})


def test_a_launch_ends_the_record_of_a_removed_worktree(machine, clone, srt, tmp_path):  # noqa: F811
    full_access(machine, tmp_path / "gone")
    run = launch(clone)
    assert runs.load(CARD)["retired"]["archived"] is True
    assert runs.load(CARD)["retired"]["reason"] == "a Sandboxed run took the branch"
    assert [r["card"] for r in status.snapshot()["runs"]] == [run["card"]]


@pytest.mark.parametrize("waits", [True, False])
def test_a_launch_is_refused_while_the_release_of_the_gone_record_is_not_settled(machine, clone, srt, tmp_path, monkeypatch, waits):  # noqa: F811
    full_access(machine, tmp_path / "gone")
    monkeypatch.setattr(track, "unsettled", lambda card, run, now: waits)
    if not waits:
        assert launch(clone)["card"] != CARD
        assert runs.load(CARD)["retired"]["archived"] is True
        return
    with pytest.raises(core.LaunchError, match="already has run " + CARD) as refused:
        launch(clone)
    assert "release" in str(refused.value) and "new branch" in str(refused.value)
    assert "retired" not in runs.load(CARD)


def test_a_launch_ends_every_gone_record_of_the_branch(machine, clone, srt, tmp_path):  # noqa: F811
    full_access(machine, tmp_path / "gone")
    # a second Full access run of the branch (a re-added worktree), also gone
    core.save_json(runs.run_dir("t_fa0") / "run.json", {**runs.load(CARD), "card": "t_fa0", "worktree": str(tmp_path / "gone0")})
    run = launch(clone)
    assert run["card"] not in (CARD, "t_fa0")
    assert all(runs.load(c)["retired"]["archived"] for c in (CARD, "t_fa0"))


def test_a_launch_leaves_the_record_while_its_worktree_is_there(machine, clone, srt, tmp_path):  # noqa: F811
    (tmp_path / "wt").mkdir()
    full_access(machine, tmp_path / "wt")
    with pytest.raises(core.LaunchError, match="already has run " + CARD):
        launch(clone)
    assert "retired" not in runs.load(CARD)


def test_a_full_access_run_holds_its_branch_until_its_retirement_is_finished(machine, tmp_path):  # noqa: F811
    (tmp_path / "wt").mkdir()
    full_access(machine, tmp_path / "wt")
    assert adhoc.branch_holder("o/r", "fix/x") == CARD
    for retired, holder in (({"reason": "r", "at": 1}, CARD), ({"reason": "r", "at": 1, "archived": True}, None)):
        with launcher.launch_lock(runs.run_dir(CARD)):
            runs.patch(CARD, retired=retired)
        assert adhoc.branch_holder("o/r", "fix/x") == holder


def test_a_registered_but_missing_worktree_keeps_its_branch(machine, clone, srt, tmp_path, monkeypatch):  # noqa: F811
    missing = tmp_path / "missing"
    full_access(machine, missing)
    original = core.run

    def git(argv, **kw):
        output = original(argv, **kw)
        if argv == ["git", "-C", "/c", "worktree", "list", "--porcelain", "-z"]:
            return output + f"worktree {missing}\0HEAD {'a' * 40}\0branch refs/heads/fix/x\0prunable\0\0"
        return output

    monkeypatch.setattr(core, "run", git)
    with pytest.raises(core.LaunchError, match="Restore the folder or mount"):
        launch(clone)
    assert "retired" not in runs.load(CARD)
