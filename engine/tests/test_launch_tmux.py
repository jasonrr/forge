import pytest

from muster.multiplexers import tmux


def test_direct_launch_preserves_argv_cwd_and_socket(monkeypatch):
    calls = []
    monkeypatch.setattr(tmux, "native", lambda socket, *args: calls.append((socket, args)) or "%1")
    tmux.launch_direct("/tmp/socket", "/tmp/a # b", ["agent", "one argument"])
    assert calls == [("/tmp/socket", ("new-session", "-d", "-P", "-F", "#{pane_id}", "-c", "/tmp/a ## b", "agent", "one argument"))]


def test_single_argument_never_passes_through_shell(monkeypatch):
    calls = []
    monkeypatch.setattr(tmux, "native", lambda socket, *args: calls.append(args) or "%1")
    tmux.launch_direct("/tmp/socket", "/tmp", ["agent"])
    assert calls[0][-2:] == ("env", "agent")



def test_creation_records_intent_in_native_command_list(monkeypatch):
    calls = []
    monkeypatch.setattr(tmux, "native", lambda socket, *args: calls.append(args) or "%1")
    tmux.launch_direct("/tmp/socket", "/tmp/work", ["agent", "arg"], session="muster-abc", name="worker")
    assert calls[0] == ("new-session", "-d", "-s", "muster-abc", "-P", "-F", "#{pane_id}", "-c", "/tmp/work",
                        "agent", "arg", ";", "set-option", "-pF", "-t", "=muster-abc:", "@muster-origin",
                        "#{pid}/#{pane_id}/#{pane_pid}", ";", "set-option", "-p", "-t", "=muster-abc:",
                        "@muster-name", "worker")


def test_uncertain_creation_never_adopts_or_relaunches():
    import pytest
    with pytest.raises(tmux.Unknown, match="uncertain"):
        tmux.recover_direct({"session": "muster-abc"})


def test_launch_intent_saved_before_creation_and_refuses_recovery(monkeypatch):
    monkeypatch.setattr(tmux, "PROVEN", frozenset())  # these tests start a bare stand-in with no brief
    import pytest

    from muster import launcher

    rec = {"owner": "run-1", "name": "worker", "path": "/tmp/work", "pane": None,
           "model": None, "settings": "/tmp/settings", "kind": "codex", "multiplexer": "tmux", "env": [], "workspace": "/tmp/work"}
    saved = []
    monkeypatch.setattr(tmux, "socket_path", lambda: "/tmp/socket")
    monkeypatch.setattr(tmux, "launch_direct", lambda *args, **kwargs: (_ for _ in ()).throw(tmux.Unknown("lost reply")))
    monkeypatch.setattr(launcher.core, "adapter", lambda kind: type("Adapter", (), {"command": lambda *a, **kw: ["agent"]})())
    with pytest.raises(tmux.Unknown):
        launcher.take_tmux(rec, lambda row: saved.append(row.copy()), [], [])
    assert saved[-1]["tmux_intent"]["session"].startswith("muster-")
    with pytest.raises(tmux.Unknown, match="uncertain"):
        launcher.take_tmux(rec, lambda row: None, [], [])


def test_direct_launch_never_places_environment_values_in_argv(monkeypatch, tmp_path):
    monkeypatch.setattr(tmux, "PROVEN", frozenset())  # these tests start a bare stand-in with no brief
    import pytest

    from muster import launcher
    from muster.multiplexers import Unknown

    secret = "fake-secret-value"
    rec = {"owner": "run-2", "name": "worker", "path": str(tmp_path), "pane": None,
           "model": None, "settings": str(tmp_path / "settings"), "kind": "codex", "multiplexer": "tmux"}
    monkeypatch.setenv("FAKE_SECRET", secret)
    monkeypatch.setattr(tmux, "socket_path", lambda: "/tmp/socket")
    monkeypatch.setattr(launcher.core, "adapter", lambda kind: type("Adapter", (), {"command": lambda *a, **kw: ["agent"]})())
    def launch(socket, cwd, argv, **kwargs):
        assert secret not in repr(argv)
        raise Unknown("no launch")
    monkeypatch.setattr(tmux, "launch_direct", launch)
    with pytest.raises(Unknown):
        launcher.take_tmux(rec, lambda row: None, [], [])


def test_missing_direct_agent_never_starts_a_replacement(monkeypatch):
    import pytest

    from muster import launcher

    rec = {"pane": "saved", "name": "worker", "path": "/tmp/work", "kind": "codex", "multiplexer": "tmux"}
    monkeypatch.setattr(tmux, "agent", lambda *args, **kwargs: None)
    with pytest.raises(launcher.LaunchFailure, match="cannot prove"):
        launcher.take_agent(rec, lambda row: None, [], [])


def test_recovery_removes_only_its_saved_environment_file(monkeypatch, tmp_path):
    import pytest

    from muster import launcher

    path = tmp_path / "muster-tmux-env-deadbeef"
    path.write_text("fake-secret")
    path.chmod(0o600)
    rec = {"pane": None, "multiplexer": "tmux", "settings": str(tmp_path / "settings"),
           "tmux_intent": {"session": "muster-deadbeef", "env_file": str(path)}}
    with pytest.raises(tmux.Unknown, match="uncertain"):
        launcher.take_tmux(rec, lambda row: None, [], [])
    assert not path.exists()


@pytest.mark.parametrize("agent", [
    {"agent": "claude", "name": "worker", "foreground_cwd": "/tmp/work"},
    {"agent": "codex", "name": "worker", "foreground_cwd": "/tmp/elsewhere"},
])
def test_direct_agent_refuses_wrong_kind_or_checkout(agent):
    from muster import launcher

    rec = {"pane": "saved", "name": "worker", "path": "/tmp/work", "kind": "codex"}
    with pytest.raises(launcher.LaunchFailure, match="not in|not codex"):
        launcher.check_agent(rec, agent)


def test_fresh_launch_refuses_replaced_process_before_saving(monkeypatch, tmp_path):
    monkeypatch.setattr(tmux, "PROVEN", frozenset())  # these tests start a bare stand-in with no brief
    from muster import launcher

    rec = {"owner": "run-origin", "name": "worker", "path": str(tmp_path), "pane": None,
           "model": None, "settings": str(tmp_path / "settings"), "kind": "codex", "multiplexer": "tmux"}
    row = {"socket": "/tmp/socket", "server_pid": 100, "server_started": "s", "pane_id": "%1",
           "pid": 201, "started": "p", "workspace_id": str(tmp_path), "name": "worker", "origin": "100/%1/200"}
    monkeypatch.setattr(tmux, "socket_path", lambda: "/tmp/socket")
    monkeypatch.setattr(launcher.core, "adapter", lambda kind: type("Adapter", (), {"command": lambda *a, **kw: ["agent"]})())
    def launch(socket, cwd, argv, **kwargs):
        __import__("os").unlink(argv[3])
        return "%1"
    monkeypatch.setattr(tmux, "launch_direct", launch)
    monkeypatch.setattr(tmux, "observe", lambda *args, **kwargs: row)
    monkeypatch.setattr(tmux, "field", lambda *args: "100/%1/200")
    with pytest.raises(tmux.Unknown, match="origin"):
        launcher.take_tmux(rec, lambda saved: None, [], [])
    assert rec["pane"] is None


def test_origin_refuses_mismatched_observation():
    row = {"server_pid": 100, "pane_id": "%1", "pid": 200, "origin": "100/%1/201"}
    with pytest.raises(tmux.Unknown, match="origin"):
        tmux.verify_origin(row)


def test_ensure_prepares_once_before_direct_launch(monkeypatch, tmp_path):
    from muster import launcher, progress, stopping

    calls = []
    saved = {}
    rec = {"owner": "run", "name": "worker", "multiplexer": "tmux", "env": [], "kind": "codex"}
    monkeypatch.setattr(stopping, "check", lambda card: None)
    monkeypatch.setattr(launcher, "take_worktree", lambda *args: tmp_path)
    monkeypatch.setattr(launcher.core, "adapter", lambda kind: type("Adapter", (), {"env": lambda *args: []})())
    monkeypatch.setattr(progress, "activity", lambda card: tmp_path)
    monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
    def take(rec, save, hook, env):
        assert saved["text"] == rec["text"] and saved["sha256"] == rec["sha256"]
        assert hook == ["original-hook"]
        calls.append("launch")
        if calls.count("launch") == 1:
            raise RuntimeError("before intent")
    monkeypatch.setattr(launcher, "take_tmux", take)
    monkeypatch.setattr(launcher, "take_agent", lambda *args: {})
    monkeypatch.setattr(launcher, "send_prompt", lambda *args: "working")
    def prepare(*args):
        calls.append("prepare")
        return "brief"
    with pytest.raises(RuntimeError, match="before intent"):
        launcher.ensure(rec, saved.update, tmp_path, prepare, hook=["original-hook"])
    launcher.ensure(saved.copy(), saved.update, tmp_path, prepare, hook=["new-hook"])
    assert calls == ["prepare", "launch", "launch"]


@pytest.mark.parametrize("status", ["working", "blocked", "idle"])
@pytest.mark.parametrize("receipt_session", [None, "other", "owner"])
def test_unbound_tmux_receipt_cannot_settle_delivery(monkeypatch, tmp_path, status, receipt_session):
    from muster import launcher

    terminal = {"pane_id": "%1"}
    mux = type("Mux", (), {"NAME": "tmux", "agent": staticmethod(lambda pane: {
        "terminal": terminal, "agent_status": status}), "same_incarnation": staticmethod(lambda a, b: a == b)})()
    monkeypatch.setattr(launcher.multiplexers, "of", lambda rec: mux)
    rec = {"pane": "tmux:probe", "sha256": "digest", "prompt": {"terminal": terminal, "at": 1}}
    if receipt_session:
        launcher.append_receipt(tmp_path, {"sha256": "digest"}, {"session_id": receipt_session}, 2)
    assert launcher.delivered(rec, tmp_path) is None
