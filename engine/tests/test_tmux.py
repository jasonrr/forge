import pytest

from muster.multiplexers import Refused, Unknown, tmux


def test_delivery_refuses_without_provider_proof():
    with pytest.raises(Refused):
        tmux.prompt('pane', 'text')
    with pytest.raises(Refused):
        tmux.queue('pane', 'text')


def test_guarded_send_refuses_replaced_or_synchronized_pane(monkeypatch):
    from muster.multiplexers import orca
    address = tmux.key({"socket": "/tmp/socket", "server_pid": 100, "server_started": "server",
                        "pane_id": "%0", "pid": 101, "started": "pane"})
    calls = []
    monkeypatch.setattr(tmux, "live", lambda address: {"pid": 101})
    monkeypatch.setattr(tmux, "processes", lambda: {101: (100, "codex")})
    monkeypatch.setattr(orca, "foreground_pids", lambda *args: [101])
    monkeypatch.setattr(tmux, "native", lambda socket, *args: calls.append(args) or "muster-refused")
    with pytest.raises(Unknown):
        tmux.guarded_send(address, "hello", expected_agent={"agent": "codex", "terminal": tmux.parse(address)})
    assert "#{pane_pid}" in calls[0][4]
    assert "#{synchronize-panes}" in calls[0][4]


def test_guarded_send_refuses_wrong_agent_and_shell(monkeypatch):
    address = tmux.key({"socket": "/tmp/socket", "server_pid": 100, "server_started": "server",
                        "pane_id": "%0", "pid": 101, "started": "pane"})
    monkeypatch.setattr(tmux, "live", lambda address: {"pid": 101})
    monkeypatch.setattr(tmux, "processes", lambda: {101: (100, "sh -c codex")})
    with pytest.raises(Refused):
        tmux.guarded_send(address, "hello", expected_agent={"agent": "codex", "terminal": tmux.parse(address)})
    with pytest.raises(Refused):
        tmux.guarded_send(address, "hello", expected_agent={"agent": "other", "terminal": tmux.parse(address)})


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


def test_observe_uses_one_framed_native_query(monkeypatch):
    calls = []
    def native(socket, *args):
        calls.append(args)
        return '100\t%0\t101\t0\t/dev/ttys001\t/start \t/current \t\t'
    monkeypatch.setattr(tmux, 'native', native)
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: {100: 'server', 101: 'pane'}[pid])
    row = tmux.observe('/tmp/socket', '%0')
    assert row['workspace_id'] == '/start '
    assert row['cwd'] == '/current '
    assert row['origin'] == ''
    assert len(calls) == 1
    assert calls[0][:2] == ('list-panes', '-a')


def test_observe_framing_duplicates_and_missing_process(monkeypatch):
    line = '100\t%0\t101\t0\t/dev/tty\t/start\t/current\t\torigin'
    outputs = iter([line + '\n' + line, line, 'S\t100', line + '\textra'])
    monkeypatch.setattr(tmux, 'native', lambda *args: next(outputs))
    starts = iter(['server', 'pane', None, None])
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: next(starts))
    assert tmux.observe('/tmp/socket', '%0')['origin'] == 'origin'
    assert tmux.observe('/tmp/socket', '%0') is None
    with pytest.raises(Unknown, match='malformed'):
        tmux.observe('/tmp/socket', '%0')


def test_missing_socket_and_failed_process_query_are_unknown(monkeypatch):
    proof = {'server_pid': 100, 'server_started': 'old'}
    monkeypatch.setattr(tmux, 'native', lambda *args: (_ for _ in ()).throw(Unknown('socket')))
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: None)
    monkeypatch.setattr(tmux, 'processes', lambda: (_ for _ in ()).throw(OSError('ps')))
    with pytest.raises(Unknown):
        tmux.pane_ids('/tmp/socket', proof)


def test_absent_target_requires_original_server_evidence(monkeypatch):
    proof = {'socket': '/tmp/socket', 'server_pid': 100, 'server_started': 'server',
             'pane_id': '%0', 'pid': 101, 'started': 'pane'}
    monkeypatch.setattr(tmux, 'native', lambda *args: '')
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: 'server')
    with pytest.raises(Unknown):
        tmux.observe('/tmp/socket', '%0', proof=proof)


def test_sentinel_proves_absence_and_rejects_conflicting_servers(monkeypatch):
    proof = {'socket': '/tmp/socket', 'server_pid': 100, 'server_started': 'server',
             'pane_id': '%0', 'pid': 101, 'started': 'pane'}
    responses = iter(['S\t100\nS\t100', 'S\t100\nS\t200'])
    monkeypatch.setattr(tmux, 'native', lambda *args: next(responses))
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: 'server')
    assert tmux.observe('/tmp/socket', '%0', proof=proof) is None
    with pytest.raises(Unknown, match='conflicting'):
        tmux.observe('/tmp/socket', '%0', proof=proof)


def test_empty_pane_list_requires_affirmative_server_loss(monkeypatch):
    proof = {'server_pid': 100, 'server_started': 'old'}
    monkeypatch.setattr(tmux, 'native', lambda *args: '')
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: None)
    monkeypatch.setattr(tmux, 'processes', lambda: (_ for _ in ()).throw(OSError('ps')))
    with pytest.raises(Unknown):
        tmux.pane_ids('/tmp/socket', proof)


def test_failed_process_check_preserves_cleanup_uncertainty(monkeypatch):
    proof = {'socket': '/tmp/socket', 'server_pid': 100, 'server_started': 'server',
             'pane_id': '%0', 'pid': 101, 'started': 'pane'}
    address = tmux.key(proof)
    monkeypatch.setattr(tmux, 'native', lambda *args: (_ for _ in ()).throw(Unknown('socket')))
    monkeypatch.setattr(tmux.track, 'start_time', lambda pid: None)
    monkeypatch.setattr(tmux, 'processes', lambda: (_ for _ in ()).throw(OSError('ps')))
    with pytest.raises(Unknown):
        tmux.analysis_gone({'pane': address})
    with pytest.raises(Unknown):
        tmux.quiet('/tmp/work', address=address)


def test_discover_valid_native_pair_without_lsof(monkeypatch):
    row = {"socket": "/tmp/inner", "server_pid": 100, "server_started": "server",
           "pane_id": "%1", "pid": 101, "started": "pane"}
    monkeypatch.setenv("TMUX", "/tmp/inner,100,0")
    monkeypatch.setenv("TMUX_PANE", "%1")
    monkeypatch.setattr(tmux, "observe", lambda socket, pane: row)
    monkeypatch.setattr(tmux, "track_owner", lambda address, kind, reporter: {"pid": reporter})
    monkeypatch.setattr(tmux, "server_sockets", lambda pid: [])
    monkeypatch.setattr(tmux, "processes", lambda: {102: (101, "codex"), 101: (100, "shell"), 100: (1, "tmux")})
    assert tmux.discover("codex", 102) == tmux.key(row)


def test_discover_rejects_stale_server_and_ambiguous_fallback(monkeypatch):
    row = {"socket": "/tmp/inner", "server_pid": 100, "server_started": "server",
           "pane_id": "%1", "pid": 101, "started": "pane"}
    monkeypatch.setenv("TMUX", "/tmp/inner,99,0")
    monkeypatch.setenv("TMUX_PANE", "%1")
    monkeypatch.setattr(tmux, "processes", lambda: {102: (101, "codex"), 101: (100, "shell"), 100: (1, "tmux")})
    monkeypatch.setattr(tmux, "observe", lambda socket, pane: {**row, "socket": socket, "pane_id": pane})
    monkeypatch.setattr(tmux, "track_owner", lambda *args: {"pid": 102})
    monkeypatch.setattr(tmux, "server_sockets", lambda pid: [])
    assert tmux.discover("codex", 102) is None
    monkeypatch.setattr(tmux, "server_sockets", lambda pid: ["/tmp/inner"] if pid == 100 else [])
    monkeypatch.setattr(tmux, "pane_ids", lambda socket: ["%1", "%2"])
    assert tmux.discover("codex", 102) is None


def test_linux_server_sockets_preserves_spaces(monkeypatch, tmp_path):
    fd = tmp_path / '123' / 'fd'
    fd.mkdir(parents=True)
    (fd / '3').symlink_to('socket:[456]')
    (tmp_path / 'net').mkdir()
    (tmp_path / 'net' / 'unix').write_text('Num RefCount Protocol Flags Type St Inode Path\n000: 2 0 0 1 01 456 /tmp/socket , #\n')
    monkeypatch.setattr(tmux, 'PROC', tmp_path, raising=False)
    monkeypatch.setattr(tmux.sys, 'platform', 'linux')
    assert tmux.server_sockets(123) == ['/tmp/socket , #']
