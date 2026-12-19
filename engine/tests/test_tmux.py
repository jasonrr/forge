import pytest

from muster.multiplexers import Unknown, tmux


def test_address_roundtrip_and_rejects_best_match_targets():
    row = {"socket": "/tmp/a ,# socket", "server_pid": 100, "server_started": "server",
           "pane_id": "%0", "pid": 101, "started": "pane"}
    assert tmux.parse(tmux.key(row)) == row
    with pytest.raises(Unknown):
        tmux.key({**row, "pane_id": "0"})
    with pytest.raises(Unknown):
        tmux.parse("%0")


def test_existing_branch_and_git_checkout_reused(tmp_path):
    import subprocess

    clone = tmp_path / "clone"
    clone.mkdir()
    path = tmp_path / "adopted , #"
    def git(*args):
        return subprocess.run(["git", "-C", str(clone), *args], check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-b", "main")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "initial")
    git("branch", "feature")
    tip = git("rev-parse", "feature")
    assert tmux.create_worktree(clone, "feature", "main", str(path), "label") == {"workspace": str(path), "path": str(path)}
    assert tmux.open_worktree(clone, str(path), "label") == str(path)
    assert git("rev-parse", "feature") == tip
    assert next(row for row in tmux.worktrees(clone) if row["branch"] == "feature")["path"] == str(path)
