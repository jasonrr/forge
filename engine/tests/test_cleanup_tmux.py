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


def test_open_one_records_filename_safe_tmux_terminal(monkeypatch, tmp_path):
    import json

    from muster import cleanup

    monkeypatch.setattr(cleanup.multiplexers, "configured", lambda: tmux)
    monkeypatch.setattr(cleanup, "owned_dir", lambda: tmp_path / "owned")
    monkeypatch.setattr(tmux, "socket_path", lambda: "/tmp/socket")
    monkeypatch.setattr(tmux, "launch_direct", lambda *args, **kwargs: "%0")
    monkeypatch.setattr(tmux, "observe", lambda socket, pane: {"workspace_id": str(tmp_path), "name": "analysis"})
    monkeypatch.setattr(tmux, "verify_origin", lambda row: None)
    monkeypatch.setattr(tmux, "key", lambda row: "/tmp/socket:123:%0")
    rec = cleanup.open_one(tmp_path, "analysis")
    assert rec["terminal"].startswith("muster-")
    assert rec["pane"] == "/tmp/socket:123:%0"
    assert json.loads((tmp_path / "owned" / (rec["terminal"] + ".json")).read_text()) == rec


def test_analysis_start_refuses_busy_shell_before_native(monkeypatch):
    rec = {"pane": "saved", "workspace": "/tmp/work", "cwd": "/tmp/work"}
    row = {"pid": 42, "workspace_id": "/tmp/work", "cwd": "/tmp/work"}
    monkeypatch.setattr(tmux, "live", lambda address: row)
    monkeypatch.setattr(tmux, "processes", lambda: {42: (1, "sh"), 43: (42, "other")})
    monkeypatch.setattr(tmux, "under", lambda pid, table: [43])
    monkeypatch.setattr("muster.multiplexers.orca.foreground_pids", lambda pid, table: [42])
    with pytest.raises((NotReady, tmux.Refused)):
        tmux.analysis_start(rec)


def test_analysis_start_refuses_native_guard_failure(monkeypatch):
    proof = {"socket": "/tmp/socket", "server_pid": 1, "server_started": "a", "pane_id": "%0", "pid": 42, "started": "b"}
    address = tmux.key(proof)
    row = {**proof, "workspace_id": "/tmp/work", "cwd": "/tmp/work", "origin": "1/%0/42"}
    monkeypatch.setattr(tmux, "live", lambda address: row)
    monkeypatch.setattr(tmux, "processes", lambda: {42: (1, "sh")})
    monkeypatch.setattr(tmux, "under", lambda pid, table: [])
    monkeypatch.setattr("muster.multiplexers.orca.foreground_pids", lambda pid, table: [42])
    calls = []
    monkeypatch.setattr(tmux.shutil, "which", lambda name: "/tmp/agent path/claude")
    monkeypatch.setattr(tmux, "native", lambda *args: calls.append(args) or "muster-refused")
    with pytest.raises(tmux.Unknown):
        tmux.analysis_start({"pane": address, "workspace": "/tmp/work", "cwd": "/tmp/work"})
    assert calls and "synchronize-panes" in str(calls[0])
    assert "-- env '/tmp/agent path/claude'" in str(calls[0])


def test_cleanup_preserves_record_when_close_did_not_remove_pane(monkeypatch, tmp_path):
    from muster import cleanup

    record = tmp_path / 'record.json'
    record.write_text('{}')
    target = {'name': 'analysis', 'key': 'key', 'check': lambda now: ('fingerprint', None, None),
              'remove': lambda: (['tmux'], 'close'), 'record': record,
              'verify_remove': lambda: False}
    monkeypatch.setattr(cleanup, 'clock', lambda: 1)
    monkeypatch.setattr(cleanup.core, 'run', lambda argv: '')
    cleanup.remove(target, 'fingerprint', (1, 0), {'key': {}}, False)
    assert record.exists()


def test_close_tab_refuses_successful_command_when_pane_remains(monkeypatch):
    monkeypatch.setattr(tmux, 'live', lambda address: {'workspace_id': '/tmp/work'})
    monkeypatch.setattr(tmux, 'close_argv', lambda rec: ['tmux'])
    monkeypatch.setattr(tmux.core, 'run', lambda argv: '')
    monkeypatch.setattr(tmux, 'analysis_gone', lambda rec: False)
    with pytest.raises(NotReady):
        tmux.close_tab('saved')
