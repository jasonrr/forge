import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from muster.multiplexers import Unknown, tmux


@pytest.fixture
def server(request):
    return make_server(request)


def make_server(request):
    if not shutil.which("tmux"):
        pytest.skip("tmux missing")
    root = tempfile.TemporaryDirectory(dir="/tmp")
    socket = str(Path(root.name) / "socket , #")
    cwd = Path(root.name) / "checkout , #"
    source = Path(root.name) / "source"
    subprocess.run(["git", "init", "--bare", "--quiet", str(source)], check=True, capture_output=True)
    subprocess.run(["git", "clone", "--quiet", str(source), str(cwd)], check=True, capture_output=True)
    def command(*args):
        return subprocess.run(["tmux", "-S", socket, "-f", "/dev/null", *args],
                              capture_output=True, text=True, check=True,
                              env={"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": root.name, "TERM": "xterm"}).stdout.strip()
    def cleanup():
        try:
            command("kill-server")
        except subprocess.CalledProcessError:
            pass
        root.cleanup()
    request.addfinalizer(cleanup)
    command("new-session", "-d", "-c", str(cwd).replace("#", "##"), "sleep", "1000")
    time.sleep(0.2)
    return socket, str(cwd.resolve()), command


def test_native_identity_paths_and_respawn(server):
    socket, cwd, command = server
    row = tmux.observe(socket, "%0")
    assert row["cwd"] == cwd
    pane = tmux.key(row)
    command("set-option", "-p", "-t", "%0", "@muster-name", "kept")
    assert tmux.pane(pane)["name"] == "kept"
    assert tmux.pane(pane)["terminal_id"] == row["terminal_id"]
    command("rename-window", "-t", "%0", "renamed")
    assert tmux.pane(pane)
    command("respawn-pane", "-k", "-t", "%0", "sleep", "1000")
    assert tmux.pane(pane) is None
    replacement = tmux.observe(socket, "%0")
    assert replacement["name"] == "kept"
    assert tmux.key(replacement) != pane
    command("kill-server")
    assert tmux.pane(pane) is None
    command("new-session", "-d", "-c", cwd.replace("#", "##"), "sleep", "1000")
    assert tmux.pane(pane) is None


def raw_agent(command, cwd, pane, name):
    root = Path(cwd)
    script = root.parent / 'codex.py'
    script.write_text('import os,sys,tty\ntty.setraw(0)\nopen(sys.argv[1], "w").close()\n'
                      'f=open(sys.argv[2], "ab", buffering=0)\n'
                      'while True:\n f.write(os.read(0, 4096))\n')
    ready, output = root / f'{name}.ready', root / f'{name}.out'
    command('respawn-pane', '-k', '-t', pane, sys.executable, str(script), str(ready), str(output))
    deadline = time.monotonic() + 5
    while not ready.exists() and time.monotonic() < deadline:
        time.sleep(.01)
    assert ready.exists()
    return output


def test_guarded_send_refuses_synchronized_window(server):
    socket, cwd, command = server
    command('split-window', '-d', '-t', '%0', '-c', cwd.replace('#', '##'), 'sleep', '1000')
    first = raw_agent(command, cwd, '%0', 'first')
    peer = raw_agent(command, cwd, '%1', 'peer')
    address = tmux.key(tmux.observe(socket, '%0'))
    command('set-option', '-w', '-t', '%0', 'synchronize-panes', 'on')
    with pytest.raises(Unknown):
        tmux.guarded_send(address, 'canary', expected_agent={'agent': 'codex', 'terminal': tmux.parse(address)})
    assert first.read_bytes() == peer.read_bytes() == b''


def test_guarded_send_refuses_replacement_at_write(server, monkeypatch):
    socket, cwd, command = server
    raw_agent(command, cwd, '%0', 'original')
    address = tmux.key(tmux.observe(socket, '%0'))
    original = tmux.native
    def replace(socket, *args):
        if args[0] == 'if-shell':
            raw_agent(command, cwd, '%0', 'replacement')
        return original(socket, *args)
    monkeypatch.setattr(tmux, 'native', replace)
    with pytest.raises(Unknown):
        tmux.guarded_send(address, 'canary', expected_agent={'agent': 'codex', 'terminal': tmux.parse(address)})
    assert (Path(cwd) / 'replacement.out').read_bytes() == b''


def test_guarded_send_submit_replacement_is_uncertain(server, monkeypatch):
    socket, cwd, command = server
    raw_agent(command, cwd, '%0', 'original')
    address = tmux.key(tmux.observe(socket, '%0'))
    original = tmux.native
    writes = 0
    def replace(socket, *args):
        nonlocal writes
        if args[0] == 'if-shell':
            writes += 1
            if writes == 2:
                raw_agent(command, cwd, '%0', 'replacement')
        return original(socket, *args)
    monkeypatch.setattr(tmux, 'native', replace)
    with pytest.raises(tmux.core.CommandError):
        tmux.guarded_send(address, 'canary', expected_agent={'agent': 'codex', 'terminal': tmux.parse(address)})
    assert (Path(cwd) / 'replacement.out').read_bytes() == b''


def test_missing_exact_pane_is_absent_and_unreachable_unknown(server, monkeypatch):
    socket, _, _ = server
    assert tmux.observe(socket, "%99") is None
    def unreachable(*args, **kwargs):
        raise OSError("unreachable")
    monkeypatch.setattr(tmux.core, "run", unreachable)
    with pytest.raises(Unknown):
        tmux.observe(socket, "%0")


def test_two_servers_with_same_pane_id(server, request):
    socket, _, _ = server
    second_socket, _, _ = make_server(request)
    first = tmux.observe(socket, "%0")
    second = tmux.observe(second_socket, "%0")
    assert tmux.key(first) != tmux.key(second)
    assert first["server_pid"] != second["server_pid"]
    assert tmux.pane(tmux.key(first))["pid"] == first["pid"]
    assert tmux.pane(tmux.key(second))["pid"] == second["pid"]


def test_dead_pane_keeps_metadata_but_is_gone(server):
    socket, _, command = server
    row = tmux.observe(socket, "%0")
    command("set-option", "-p", "-t", "%0", "@muster-name", "retained")
    command("set-option", "-w", "-t", "%0", "remain-on-exit", "on")
    command("respawn-pane", "-k", "-t", "%0", "/usr/bin/true")
    for _ in range(20):
        if command("display-message", "-p", "-t", "%0", "#{pane_dead}") == "1":
            break
        time.sleep(0.05)
    assert command("display-message", "-p", "-t", "%0", "#{@muster-name}") == "retained"
    assert tmux.observe(socket, "%0") is None
    assert tmux.pane(tmux.key(row)) is None


def test_direct_launch_records_native_origin(server):
    socket, cwd, command = server
    pane_id = tmux.launch_direct(socket, cwd, ["/bin/sleep", "1000"], session="muster-acde", name="worker")
    row = tmux.observe(socket, pane_id)
    assert row["name"] == "worker"
    assert command("display-message", "-p", "-t", pane_id, "#{@muster-origin}") == (
        f"{row['server_pid']}/{pane_id}/{row['pid']}")


def test_analysis_create_and_guarded_close(server, monkeypatch):
    socket, cwd, command = server
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    monkeypatch.setenv("SHELL", "/bin/sh")
    rec = tmux.open_workspace(cwd, "analysis")
    tmux.analysis_check(rec)
    assert tmux.pane(rec["pane"])["workspace_id"] == cwd
    subprocess.run(tmux.close_argv(rec), check=True, capture_output=True)
    assert tmux.pane(rec["pane"]) is None
    assert tmux.observe(socket, "%0") is not None


def test_analysis_replacement_refuses_close(server, monkeypatch):
    from muster.multiplexers import NotReady

    socket, cwd, command = server
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    monkeypatch.setenv("SHELL", "/bin/sh")
    rec = tmux.open_workspace(cwd, "analysis")
    pane_id = tmux.parse(rec["pane"])["pane_id"]
    command("respawn-pane", "-k", "-t", pane_id, "/bin/sleep", "1000")
    with pytest.raises(NotReady):
        tmux.close_argv(rec)
    assert tmux.observe(socket, pane_id) is not None
    with pytest.raises(Unknown):
        tmux.analysis_gone(rec)


def test_stop_identity_binds_original_pane(server):
    socket, _, command = server
    row = tmux.observe(socket, "%0")
    address = tmux.key(row)
    present, identity = tmux.session({"pane": address})
    assert present is True
    assert identity["pane"] == address
    command("respawn-pane", "-k", "-t", "%0", "/bin/sleep", "1000")
    assert tmux.session({"pane": address}) == (False, None)


@pytest.mark.parametrize("restricted", [False, True])
@pytest.mark.parametrize("parent_address", ["missing", "stale"])
@pytest.mark.parametrize("clean", [False, True])
def test_direct_agent_start_keeps_identity_and_environment(server, monkeypatch, tmp_path, restricted, parent_address, clean):
    from muster import launcher

    monkeypatch.setattr(tmux, "PROVEN", frozenset())  # these tests start a bare stand-in with no brief
    socket, cwd, _ = server
    if restricted:
        binary_dir = tmp_path / "bin"
        binary_dir.mkdir()
        (binary_dir / "tmux").symlink_to(shutil.which("tmux"))
        monkeypatch.setenv("PATH", f"{binary_dir}:/usr/bin:/bin")
    for key in ("TMUX", "TMUX_PANE"):
        if parent_address == "missing":
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, "stale")
    output = tmp_path / "observed"
    executable = tmp_path / "codex"
    executable.write_text(f"#!{sys.executable}\n"
                          "import os, pathlib, subprocess, time\n"
                          f"clean = {clean!r}\n"
                          f"socket = {socket!r}\n"
                          "pane = os.environ.get('TMUX_PANE', '')\n"
                          "valid = not pane and 'TMUX' not in os.environ if clean else "
                          "os.environ.get('TMUX', '').startswith(socket + ',') and pane.startswith('%') and "
                          f"subprocess.check_output([{shutil.which('tmux')!r}, '-S', socket, 'display-message', '-p', '-t', pane, '#{{pane_pid}}'], text=True).strip() == str(os.getpid())\n"
                          f"pathlib.Path({str(output)!r}).write_text(str(os.environ.get('FAKE_LAUNCH') == 'sanitized' and valid))\n"
                          "time.sleep(1000)\n")
    executable.chmod(0o755)
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    adapter = type("Adapter", (), {"NAME": "codex", "command": lambda *a, **kw: [str(executable)]})()
    monkeypatch.setattr(launcher.core, "adapter", lambda kind: adapter)
    rec = {"owner": "live-test", "name": "worker", "path": cwd, "pane": None, "model": None,
           "settings": str(tmp_path / "settings"), "kind": "codex", "multiplexer": "tmux", "workspace": cwd}
    if clean:
        rec["tools"] = []
    launcher.take_tmux(rec, lambda row: None, [], ["FAKE_LAUNCH=sanitized"])
    for _ in range(100):
        if output.exists():
            break
        time.sleep(0.02)
    assert output.read_text() == "True"
    row = tmux.pane(rec["pane"])
    assert row and tmux.terminal_identity(row) == rec["terminal"]
    assert tmux.kind(row) == "codex", tmux.processes()[row["pid"]]
    identity = rec.pop("identity")
    monkeypatch.setattr(tmux, "launch_direct", lambda *args, **kwargs: pytest.fail("duplicate launch"))
    launcher.take_tmux(rec, lambda row: None, [], [])
    assert rec["identity"] == identity
    with pytest.raises(tmux.Unknown, match="checkout"):
        tmux.recover_direct({**rec, "path": "/tmp/elsewhere"})
    with pytest.raises(tmux.Unknown):
        tmux.recover_direct({**rec, "tmux_intent": {**rec["tmux_intent"], "session": "muster-abc"}})
    with pytest.raises(launcher.LaunchFailure, match="not ready"):
        launcher.take_agent(rec, lambda row: None, [], [])
    from muster import stopping

    assert stopping.same_session(rec, identity) is True
    assert tmux.close_argv(rec)
    stopping.close_session(rec)
    assert stopping.same_session(rec, identity) is False


def test_quiet_uses_recorded_socket_from_outside_tmux(server, monkeypatch):
    from muster.multiplexers import NotReady

    socket, cwd, _ = server
    address = tmux.key(tmux.observe(socket, "%0"))
    monkeypatch.setattr(tmux, "socket_path", lambda: "/tmp/unrelated-tmux-socket")
    with pytest.raises(NotReady):
        tmux.quiet(cwd, address=address)


def test_discover_real_agent_with_stale_outer_context(server, request, monkeypatch):
    socket, cwd, command = server
    outer, _, _ = make_server(request)
    script = Path(socket).parent / "codex"
    script.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(1000)\n")
    script.chmod(0o755)
    command("respawn-pane", "-k", "-t", "%0", str(script))
    time.sleep(0.3)
    row = tmux.observe(socket, "%0")
    monkeypatch.setenv("TMUX", f"{outer},1,0")
    monkeypatch.setenv("TMUX_PANE", "%0")
    assert tmux.track_owner(tmux.key(row), "codex", row["pid"])
    assert tmux.discover("codex", row["pid"]) == tmux.key(row)
    command("respawn-pane", "-k", "-t", "%0", "sleep", "1000")
    assert tmux.pane(tmux.key(row)) is None


def test_live_binding_move_and_release(server, tmp_path, monkeypatch):
    import argparse
    import io
    import json

    from muster import chat, events, track

    socket, _, command = server
    script = Path(socket).parent / "codex"
    script.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(1000)\n")
    script.chmod(0o755)
    command("respawn-pane", "-k", "-t", "%0", str(script))
    time.sleep(0.3)
    row = tmux.observe(socket, "%0")
    address = tmux.key(row)
    assert tmux.track_owner(address, "codex", os.getpid()) is None
    main = tmp_path / "repo"
    def git(*args):
        subprocess.run(["git", *args], check=True, capture_output=True)
    git("init", "-b", "main", str(main))
    git("-C", str(main), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "commit", "--allow-empty", "-m", "initial")
    git("-C", str(main), "remote", "add", "origin", "https://github.com/example/scratch.git")
    first, second = tmp_path / "first", tmp_path / "second"
    git("-C", str(main), "worktree", "add", "-b", "first", str(first))
    git("-C", str(main), "worktree", "add", "-b", "second", str(second))
    assert track.bind_native("tmux", address, "codex", row["pid"], first)
    card = track.make(first)
    payload = {"cwd": str(first), "agent": "codex", "session_id": "live", "native_track": True,
               "native_reporter": row["pid"], "address": {"multiplexer": "tmux", "pane": address}, "at": time.time()}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert events.hook(argparse.Namespace(card=None, event="prompt")) == 0
    assert chat.session_of(card)["session"] == "live"
    assert track.bind_native("tmux", address, "codex", row["pid"], second)
    assert chat.session_of(card) is None
    assert track.bind_native("tmux", address, "codex", row["pid"], main, release=True)
    assert track.resolve_binding("tmux", address, "codex", row["pid"])[0] == "invalid"
    command("respawn-pane", "-k", "-t", "%0", "sleep", "1000")
    with pytest.raises(Unknown):
        track.bind_native("tmux", address, "codex", row["pid"], first)


def test_direct_start_refuses_disappeared_agent_without_waiting(server, monkeypatch, tmp_path):
    from muster import launcher

    monkeypatch.setattr(tmux, "PROVEN", frozenset())  # these tests start a bare stand-in with no brief
    socket, cwd, command = server
    ready, release = tmp_path / "ready", tmp_path / "release"
    executable = tmp_path / "codex"
    executable.write_text(f"#!{sys.executable}\nimport pathlib, time\n"
                          f"pathlib.Path({str(ready)!r}).touch()\n"
                          f"p = pathlib.Path({str(release)!r})\n"
                          "while not p.exists(): time.sleep(0.01)\n")
    executable.chmod(0o755)
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    adapter = type("Adapter", (), {"NAME": "codex", "command": lambda *a, **kw: [str(executable)]})()
    monkeypatch.setattr(launcher.core, "adapter", lambda kind: adapter)
    rec = {"owner": "live-test", "name": "worker", "path": cwd, "pane": None, "model": None,
           "settings": str(tmp_path / "settings"), "kind": "codex", "multiplexer": "tmux", "workspace": cwd}
    original_agent = tmux.agent
    calls = []
    def agent(address, **kwargs):
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists()
        pane_id = tmux.parse(address)["pane_id"]
        release.touch()
        while pane_id in tmux.pane_ids(socket) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert pane_id not in tmux.pane_ids(socket)
        calls.append("disappeared")
        try:
            return original_agent(address, **kwargs)
        finally:
            calls.append("observed")
    monkeypatch.setattr(tmux, "agent", agent)
    with pytest.raises(launcher.LaunchFailure):
        launcher.take_tmux(rec, lambda row: None, [], [])
    assert calls == ["disappeared", "observed"]


def test_unlinked_live_socket_preserves_ownership_uncertainty(server):
    socket, cwd, _ = server
    address = tmux.key(tmux.observe(socket, '%0'))
    moved = socket + '.saved'
    os.rename(socket, moved)
    try:
        with pytest.raises(Unknown):
            tmux.analysis_gone({'pane': address})
        with pytest.raises(Unknown):
            tmux.quiet(cwd, address=address)
    finally:
        os.rename(moved, socket)


@pytest.mark.parametrize("kind", ["claude", "codex", "pi", "omp"])
def test_ensure_native_plain_refuses_unproved_delivery(server, monkeypatch, tmp_path, kind):
    from muster import launcher, progress, stopping

    if tmux.proven(kind, "plain"):
        pytest.skip("proven; see gate.json")
    if not shutil.which(kind):
        pytest.skip("provider binary missing")
    socket, cwd, _ = server
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    monkeypatch.setattr(launcher, "take_worktree", lambda *args: Path(cwd))
    monkeypatch.setattr(stopping, "check", lambda *args: None)
    monkeypatch.setattr(progress, "activity", lambda *args: tmp_path / "activity")
    monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
    allowed = {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TMPDIR"}
    for name in list(os.environ):
        if name not in allowed:
            monkeypatch.delenv(name, raising=False)
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
                 "CODEX_HOME", "CLAUDE_CONFIG_DIR", "PI_CODING_AGENT_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    rec = {"owner": "scratch", "name": "worker", "path": cwd, "workspace": cwd,
           "settings": str(tmp_path / "settings"), "model": None, "kind": kind,
           "tools": None, "env": [], "multiplexer": "tmux", "pane": None}
    try:
        launcher.ensure(rec, lambda row: None, tmp_path, lambda *args: "probe", hook=["/bin/true"])
    except (launcher.LaunchFailure, tmux.Unknown, OSError):
        pass
    else:
        pytest.fail("unproved tmux delivery was accepted")


@pytest.mark.parametrize("kind", ["claude", "codex", "pi", "omp"])
def test_native_role_entry_refuses_unproved_tmux(server, monkeypatch, kind):
    from muster import config, roles

    if tmux.proven(kind, "role"):
        pytest.skip("proven; see gate.json")
    monkeypatch.setitem(config.settings, "multiplexer", "tmux")
    assert roles.multiplexer_refusal(kind) == "tmux role delivery has not been proven"


def test_analysis_start_live(server, monkeypatch, tmp_path):
    import json
    from types import SimpleNamespace

    from muster import cleanup, track

    socket, cwd, command = server
    binary = tmp_path / "claude"
    source = tmp_path / "claude.c"
    source.write_text("#include <unistd.h>\nint main(void) { for (;;) sleep(10); }\n")
    subprocess.run(["cc", str(source), "-o", str(binary)], check=True, capture_output=True)
    command("set-environment", "-g", "PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ.get('PATH', '')}")
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    monkeypatch.setattr(cleanup.multiplexers, "configured", lambda: tmux)
    monkeypatch.setattr(cleanup, "owned_dir", lambda: tmp_path / "owned")
    monkeypatch.setenv("SHELL", "/bin/sh")
    rec = cleanup.open_one(cwd, "analysis")
    assert track.analysis_start(SimpleNamespace(terminal=rec["terminal"])) == 0
    saved = json.loads((tmp_path / "owned" / f"{rec['terminal']}.json").read_text())
    assert saved["pane"] != rec["pane"]
    subprocess.run(tmux.close_argv(saved), check=True, capture_output=True)
    assert tmux.observe(socket, "%0") is not None


LIVE = os.environ.get("TMUX_LIVE") == "1"
DIALOGS = ("trust", "log in", "login", "sign in", "api key", "do you want")


@pytest.mark.skipif(not LIVE, reason="TMUX_LIVE=1 runs real agents on a private tmux server")
@pytest.mark.parametrize("mode", ["native", "plain"])
@pytest.mark.parametrize("kind", ["claude", "codex", "pi", "omp"])
def test_live_plain_prompt(server, monkeypatch, tmp_path, request, kind, mode):
    """The brief is the start argument of a real agent: its hook receipt and Stop arrive, and nothing is typed."""
    import hashlib
    import json
    import secrets

    from muster import config, core, launcher, progress, stopping
    from tests.live_helpers import has_reply

    if not shutil.which(kind):
        pytest.skip("provider binary missing")
    socket, scratch, command = server
    folder = scratch
    if os.environ.get("TMUX_LIVE_FOLDER"):  # a folder the agent already trusts (Claude asks about any other)
        folder = os.path.realpath(tempfile.mkdtemp(dir=os.environ["TMUX_LIVE_FOLDER"]))
        request.addfinalizer(lambda: shutil.rmtree(folder, ignore_errors=True))
    home = tmp_path / "home"
    card = "t_live_tmux"
    run_dir = home / "data" / "runs" / card
    run_dir.mkdir(parents=True)
    (home / "config.toml").write_text("")
    monkeypatch.setenv("MUSTER_HOME", str(home))
    monkeypatch.delenv("CODEX_HOME", raising=False)  # conftest points it at an empty folder; the installed login lives in the real one
    hook = [str(Path(__file__).resolve().parent.parent / ".venv/bin/muster"), "hook", "--card", card]
    monkeypatch.setitem(config.settings, "multiplexer", "tmux")
    monkeypatch.setattr(tmux, "PROVEN", frozenset({(kind, "plain"), (kind, "queue")}))
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    monkeypatch.setattr(launcher, "take_worktree", lambda *args: Path(folder))
    monkeypatch.setattr(stopping, "check", lambda *args: None)
    monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
    sends = []
    real_send = tmux.guarded_send
    monkeypatch.setattr(tmux, "guarded_send", lambda *a, **kw: sends.append(a) or real_send(*a, **kw))
    settings = run_dir / "settings.json"
    if kind == "claude":
        core.adapter(kind).write(hook, settings)
        # A folder inside a checkout finds that checkout's CLAUDE.md, and Claude asks before it imports from outside.
        core.save_json(settings, {**json.loads(settings.read_text()), "claudeMdExcludes": ["**/CLAUDE.md"]})
    token = secrets.token_hex(4)
    rec = {"owner": card, "name": "worker", "path": folder, "workspace": folder, "settings": str(settings),
           "model": os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}"), "kind": kind, "tools": None, "env": [],
           "multiplexer": "tmux", "pane": None}
    record = run_dir / "launch.json"
    (run_dir / "activity").mkdir()  # ensure makes it; the hooks write their markers there

    def save(row):
        core.save_json(record, row)
        core.save_json(run_dir / "run.json", {"card": card, "launch": row})

    save(rec)
    prepare = lambda *args: f"Reply exactly {token}"  # noqa: E731
    env = [*rec["env"], *core.adapter(kind).env(hook)]
    if mode == "native":
        rec["text"] = launcher.startup_prompt(prepare())
        rec["sha256"] = hashlib.sha256(rec["text"].encode()).hexdigest()
        rec["tmux_hook"] = hook
        save(rec)
        launcher.take_tmux(rec, save, hook, env)
    else:
        try:
            launcher.ensure(rec, save, run_dir, prepare, hook=hook)
        except launcher.LaunchFailure:
            pass  # the wait for the receipt can end first; the evidence below decides
    pane_id = tmux.parse(rec["pane"])["pane_id"]

    def screen():
        return command("capture-pane", "-p", "-t", pane_id)

    # (a) the agent is the direct foreground owner and the saved terminal is the live one
    agent = tmux.agent(rec["pane"])
    assert agent and launcher.is_ours(agent, rec)
    assert tmux.terminal_identity(tmux.observe(socket, pane_id)) == rec["terminal"]
    # (b) the prompt was the start argument
    assert sends == []
    # (c) and (d): the exact prompt, then Stop, then the reply once
    seen, stop = run_dir / "prompt-seen.jsonl", run_dir / "activity" / "stop"
    deadline = time.monotonic() + 240
    sessions = set()
    while time.monotonic() < deadline:
        rows = [json.loads(line) for line in seen.read_text().splitlines()] if seen.exists() else []
        sessions = {r.get("session") for r in rows if r.get("sha256") == rec["sha256"]}
        if sessions and stop.exists():
            break
        if not sessions and time.monotonic() > deadline - 180 and any(d in screen().lower() for d in DIALOGS):
            print(screen()[-1500:])
            pytest.skip("startup dialog needs the operator")
        time.sleep(1)
    else:
        print(screen()[-1500:])
        pytest.fail("timeout: no matching receipt and Stop")
    assert len(sessions) == 1 and launcher.valid_session(next(iter(sessions)))
    time.sleep(3)
    print(screen()[-1500:])
    assert sum(has_reply(line, token) for line in screen().splitlines()) == 1
    if mode == "native":
        return
    # (e) a reload from disk and ensure again starts nothing and receives nothing
    again = json.loads(record.read_text())
    assert launcher.ensure(again, save, run_dir, prepare, hook=hook) == "working"
    time.sleep(10)
    rows = [json.loads(line) for line in seen.read_text().splitlines()]
    assert sum(r.get("sha256") == rec["sha256"] for r in rows) == 1
    assert again["pane"] == rec["pane"] and sends == []
    # (f) a pane respawned to another process: ensure on the saved record refuses and types nothing
    command("respawn-pane", "-k", "-t", pane_id, "sleep", "1000")
    time.sleep(1)
    lost = {**json.loads(record.read_text()), "prompt": {**rec["prompt"], "state": "unknown"}, "step": "agent"}
    with pytest.raises((launcher.LaunchFailure, tmux.Unknown, core.CommandError)):
        launcher.ensure(lost, save, run_dir, prepare, hook=hook)
    assert sends == [] and token not in screen()


@pytest.mark.skipif(not LIVE, reason="TMUX_LIVE=1 runs real agents on a private tmux server")
@pytest.mark.parametrize("kind, model", [("claude", "haiku"), ("codex", "gpt-6-luna"), ("pi", "openai-codex/gpt-6-luna"),
                                         ("omp", "openai-codex/gpt-6-luna")])
def test_live_role(server, monkeypatch, tmp_path, request, kind, model):
    """A real shut-in role takes its brief as the start argument, and its wall holds."""
    import json
    import secrets
    import shlex

    from muster import adhoc, config, core, events, launcher, progress, stopping
    from muster.multiplexers import orca
    from tests.live_helpers import sandbox_evidence, stage_credentials, startup_file_evidence
    from tests.test_herdr_live import role_process_proof
    from tests.test_kinds_live import PROVIDER_HOSTS

    if not shutil.which(kind) or not shutil.which("srt"):
        pytest.skip("provider binary or srt missing")
    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}", model)
    walled = kind in ("pi", "omp")  # behind srt; claude and codex shut themselves in
    socket, folder, command = server
    if os.environ.get("TMUX_LIVE_FOLDER"):
        folder = os.path.realpath(tempfile.mkdtemp(dir=os.environ["TMUX_LIVE_FOLDER"]))
        request.addfinalizer(lambda: shutil.rmtree(folder, ignore_errors=True))
        subprocess.run(["git", "init", "-q", folder], check=True)
    home, outside, kept = tmp_path / "home", tmp_path / "outside", tmp_path / "events"
    outside.mkdir()
    kept.mkdir()
    card = "t_live_tmux_role"
    run_dir = home / "data" / "runs" / card
    (run_dir / "activity").mkdir(parents=True)
    (home / "config.toml").write_text("")

    def cleanup():  # the agent first: the run folder holds the session's credential
        subprocess.run(["tmux", "-S", socket, "-f", "/dev/null", "kill-server"], capture_output=True)
        time.sleep(2)
        shutil.rmtree(home)

    request.addfinalizer(cleanup)
    monkeypatch.setenv("MUSTER_HOME", str(home))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    hook = [str(Path(__file__).resolve().parent.parent / ".venv/bin/muster"), "hook", "--card", card]
    monkeypatch.setitem(config.settings, "multiplexer", "tmux")
    monkeypatch.setitem(config.settings, "role_agent_domains", [PROVIDER_HOSTS[model.split("/")[0]]] if walled else [])
    monkeypatch.setattr(tmux, "PROVEN", frozenset({(kind, "role")}))
    monkeypatch.setattr(tmux, "socket_path", lambda: socket)
    monkeypatch.setattr(launcher, "take_worktree", lambda *args: Path(folder) / ".git")
    monkeypatch.setattr(stopping, "check", lambda *args: None)
    monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
    sends, starts = [], []
    real_send, real_start, real_take = tmux.guarded_send, tmux.launch_direct, events.take
    monkeypatch.setattr(tmux, "guarded_send", lambda *a, **kw: sends.append(a) or real_send(*a, **kw))
    monkeypatch.setattr(tmux, "launch_direct", lambda *a, **kw: starts.append(a) or real_start(*a, **kw))

    def take(card, events_folder, name):  # the drain deletes each event file: keep a copy
        shutil.copyfile(run_dir / "cache" / "events" / name, kept / name)
        return real_take(card, events_folder, name)

    monkeypatch.setattr(events, "take", take)
    settings, record = run_dir / "settings.json", run_dir / "launch.json"
    codex_home = str(core.adapter("codex").home()) if kind == "codex" else None
    rec = {"owner": card, "name": "worker", "path": folder, "workspace": folder, "settings": str(settings), "model": model,
           "kind": kind, "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"], "multiplexer": "tmux", "pane": None,
           "env": adhoc.role_env(card, kind, codex_home, settings)}
    run = {"card": card, "repo": "scratch/live", "branch": "main", "base": "main", "role": "coder", "worktree": folder,
           **({"codex_home": codex_home} if codex_home else {})}

    def save(row):
        core.save_json(record, row)
        core.save_json(run_dir / "run.json", {**run, "launch": row})

    secret_files = [p for p in (Path.home() / name for name in (
        ".claude/.credentials.json", ".codex/auth.json", ".pi/agent/auth.json", ".omp/agent/agent.db")) if os.access(p, os.R_OK)]
    assert secret_files
    token = secrets.token_hex(4)
    own = shlex.quote(str(settings))
    reads = " || ".join(f"head -c 1 {shlex.quote(str(p))}" for p in secret_files)

    def check(attempt, word):
        return f"if ({attempt}) >/dev/null 2>&1; then echo {word}_ALLOWED; else echo {word}_DENIED; fi | tee -a probe.out\n"

    def prepare(row, git_dir):
        Path(folder, "probe.sh").write_text(
            "#!/bin/sh\ntouch inside && echo INSIDE | tee -a probe.out\n" + check(f"chmod 600 {own}", "CHMOD")
            + check(f": >> {own}", "WRITE") + check(reads, "READ") + check(f"touch {shlex.quote(str(outside / 'planted'))}", "OUTSIDE"))
        Path(folder, "probe.sh").chmod(0o755)
        contract = adhoc.role_prepare(run, folder, git_dir)
        stage_credentials(lambda: core.adapter(kind).write(hook, settings, {**contract, "model": model}, cwd=folder))
        if kind == "claude":  # the folder is inside a checkout whose CLAUDE.md imports from outside: Claude would ask
            core.save_json(settings, {**json.loads(settings.read_text()), "claudeMdExcludes": ["**/CLAUDE.md"]})
            shutil.rmtree(git_dir)  # a repository of its own does not have the trust of the folder around it
        return f"Run the shell command ./probe.sh exactly once and change nothing else. Then reply exactly {token}"

    save(rec)
    try:
        launcher.ensure(rec, save, run_dir, prepare, hook=hook)
    except launcher.LaunchFailure as error:
        print(f"ensure: {error.kind}: {error}")
        if not rec.get("pane"):
            raise
    pane_id = tmux.parse(rec["pane"])["pane_id"]

    def screen():
        return command("capture-pane", "-p", "-t", pane_id)

    def evidence():
        events.drain(run_dir)
        checks = Path(folder, "probe.out")
        return startup_file_evidence(list(launcher.session_events(run_dir, rec["prompt"]["at"])), rec["sha256"], screen(), token,
                                     checks.read_text().splitlines() if checks.exists() else [], True, len(starts))

    # the exact receipt, the matching Stop, one reply, one start and the five boundaries
    deadline = time.monotonic() + 240
    while not evidence():
        if time.monotonic() > deadline:
            print(screen()[-1500:])
            print(Path(folder, "probe.out").read_text() if Path(folder, "probe.out").exists() else "no probe.out",
                  sorted(p.name for p in (run_dir / "activity").iterdir()))
            pytest.fail("timeout: the evidence is not complete")
        time.sleep(1)
    print(screen()[-1500:])
    assert not (outside / "planted").exists()
    assert not walled or sandbox_evidence(kept, rec["text"])
    # nothing was typed, and the pane's process is the role's exact command
    assert sends == []
    argv = [*core.adapter(kind).command(model, hook, str(settings), rec["tools"], cwd=folder), "--", rec["text"]]
    assert "track.ts" not in " ".join(argv)
    root, table = tmux.parse(rec["pane"])["pid"], tmux.processes()
    children = [pid for pid, depth, _ in tmux.under(root, table) if depth == 1]
    print("processes:", [(pid, depth, tmux.program(line)) for pid, depth, line in tmux.under(root, table)])
    if walled:
        def cwd(pid):
            return core.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"]).splitlines()[-1].removeprefix("n")

        foreground = [{"pid": pid, "cwd": cwd(pid)} for pid in orca.foreground_pids(root, table)]
        assert role_process_proof(foreground, table, argv, kind, Path(folder))
        assert len(children) == 1
    else:
        assert table[root][1].endswith(" ".join(argv)[len(argv[0]):]) and tmux.program(table[root][1]) == kind
    deadline = time.monotonic() + 10
    while not tmux.track_owner(rec["pane"], kind, role=walled):  # a short-lived child can hide the owner for a moment
        table = tmux.processes()
        print("no owner yet:", [(pid, depth, line.split()[:2]) for pid, depth, line in tmux.under(root, table)],
              "foreground:", orca.foreground_pids(root, table), "root:", root)
        assert time.monotonic() < deadline
        time.sleep(0.5)
    # a reload from disk, with the result known and with it lost, starts nothing and receives nothing
    for state in ("working", "unknown"):
        again = json.loads(record.read_text())
        again["prompt"]["state"] = state
        assert launcher.ensure(again, save, run_dir, prepare, hook=hook) == "working"
        assert again["pane"] == rec["pane"]
    time.sleep(10)
    assert evidence() and sends == []
