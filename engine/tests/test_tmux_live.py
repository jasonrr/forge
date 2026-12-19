import shutil
import subprocess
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
    cwd.mkdir()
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
