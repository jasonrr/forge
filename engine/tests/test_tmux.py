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


def test_track_owner_uses_observed_pane_and_reporter(monkeypatch):
    from muster import multiplexers
    from muster.multiplexers import orca

    row = {"pid": 101}
    table = {101: (1, "shell")}
    monkeypatch.setattr(tmux, "live", lambda address: row)
    monkeypatch.setattr(tmux, "pane", lambda address: row)
    monkeypatch.setattr(orca, "foreground_pids", lambda root, processes: [102])
    monkeypatch.setattr(tmux, "processes", lambda: table)
    monkeypatch.setattr(multiplexers, "track_owner", lambda *args: args)
    assert tmux.track_owner("address", "codex", 102)[:5] == ("tmux", "address", 101, table, "codex")


def test_native_owner_dispatches_to_tmux(monkeypatch):
    from muster import track

    monkeypatch.setattr(tmux, "track_owner", lambda *args: args)
    assert track.native_owner("tmux", "address", "codex", 102) == ("address", "codex", 102)


def test_discover_uses_reporter_ancestry_not_inherited_pane(monkeypatch):
    table = {100: (1, "tmux: server"), 101: (100, "zsh"), 102: (101, "codex")}
    row = {"socket": "/tmp/inner", "server_pid": 100, "server_started": "server",
           "pane_id": "%1", "pid": 101, "started": "pane"}
    monkeypatch.setenv("TMUX", "/tmp/outer,20,0")
    monkeypatch.setenv("TMUX_PANE", "%0")
    monkeypatch.setattr(tmux, "processes", lambda: table)
    monkeypatch.setattr(tmux, "server_sockets", lambda pid: ["/tmp/inner"])
    monkeypatch.setattr(tmux, "pane_ids", lambda socket: ["%1"])
    monkeypatch.setattr(tmux, "observe", lambda socket, pane: row)
    monkeypatch.setattr(tmux, "track_owner", lambda address, kind, reporter: {"pid": reporter})
    assert tmux.discover("codex", 102) == tmux.key(row)
