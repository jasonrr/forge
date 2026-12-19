import pytest

from muster.multiplexers import NotReady, tmux


def test_analysis_cleanup_refuses_replaced_or_foreign_pane(monkeypatch):
    rec = {"pane": "saved", "workspace": "/tmp/work"}
    monkeypatch.setattr(tmux, "pane", lambda address: None)
    with pytest.raises(NotReady):
        tmux.analysis_check(rec)
    monkeypatch.setattr(tmux, "pane", lambda address: {"workspace_id": "/tmp/elsewhere"})
    with pytest.raises(NotReady):
        tmux.analysis_check(rec)


def test_quiet_refuses_live_or_unknown_panes(monkeypatch):
    monkeypatch.setattr(tmux, "panes", lambda workspace: [{"pane_id": "one", "agent": "codex"}])
    with pytest.raises(NotReady):
        tmux.quiet("/tmp/work")
    monkeypatch.setattr(tmux, "panes", lambda workspace: [{"pane_id": "one", "agent": None}])
    with pytest.raises(NotReady):
        tmux.quiet("/tmp/work")


def test_close_refuses_missing_saved_pane(monkeypatch):
    monkeypatch.setattr(tmux, "pane", lambda address: None)
    with pytest.raises(NotReady):
        tmux.close_argv({"pane": "saved", "workspace": "/tmp/work"})


def test_remove_uses_git_worktree_removal(monkeypatch):
    monkeypatch.setattr(tmux.core, "run", lambda argv: "/tmp/repo/.git\n")
    assert tmux.remove_argv("/tmp/work", "/tmp/work", False) == [
        "git", "-C", "/tmp/repo/.git", "worktree", "remove", "/tmp/work"]


def test_quiet_refuses_when_server_scope_is_unproved(monkeypatch):
    monkeypatch.setattr(tmux, "panes", lambda workspace: [])
    monkeypatch.setattr("muster.multiplexers.orca.cwd_pids", lambda workspace: set())
    with pytest.raises(NotReady, match="server"):
        tmux.quiet("/tmp/work")


def test_analysis_passes_saved_pane_to_quiet(monkeypatch):
    from muster import cleanup

    seen = []
    monkeypatch.setattr(tmux, "analysis_check", lambda rec: None)
    monkeypatch.setattr(tmux, "quiet", lambda workspace, *, address: seen.append(address) or [])
    cleanup.analysis({"multiplexer": "tmux", "pane": "recorded", "workspace": "/tmp/work"})
    assert seen == ["recorded"]
