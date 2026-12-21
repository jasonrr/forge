"""codex.start: the one-pane start line of a Codex agent (/bin/sh runs multiplexers.CODEX_START): the server in the
background on its socket, then the Codex screen as what the shell execs. Run here for real with a stand-in codex."""
import json
import os
import signal
import socket
import subprocess
import sys
import time

import pytest

from muster import codex, multiplexers, relay

STAND_IN = """#!{python}
import json, os, socket, sys, time
out = {out!r}
if sys.argv[1:2] == ["app-server"]:
    open(os.path.join(out, "server.pid"), "w").write(str(os.getpid()))
    json.dump(sys.argv, open(os.path.join(out, "server.json"), "w"))
    if {mode!r} == "binds":
        socket.socket(socket.AF_UNIX).bind(sys.argv[-1][len("unix://"):])
        time.sleep(2)
    elif {mode!r} == "hangs":
        time.sleep(60)
    else:
        print("no listener", file=sys.stderr)
    sys.exit(0)
json.dump(sys.argv, open(os.path.join(out, "screen.json"), "w"))
"""


@pytest.fixture
def place(tmp_path):
    """tmp_path, and a socket path in relay.sockets(): tmp_path is longer than the 104 bytes a socket path may have."""
    path = relay.sockets() / f"t-{os.getpid()}.sock"
    try:
        probe = socket.socket(socket.AF_UNIX)
        probe.bind(str(path))
        probe.close()
        path.unlink()
    except PermissionError:
        pytest.skip("this sandbox refuses a Unix socket bind")
    yield tmp_path, path
    path.unlink(missing_ok=True)


def stand_in(tmp_path, mode="binds", fast=False):
    """PATH with a stand-in codex; fast: also a sleep that returns at once, so the 300 waits of the start line end soon."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    program = folder / "codex"
    program.write_text(STAND_IN.format(python=sys.executable, out=str(tmp_path), mode=mode))
    program.chmod(0o755)
    if fast:
        (folder / "sleep").write_text("#!/bin/sh\nexit 0\n")
        (folder / "sleep").chmod(0o755)
    return {"PATH": f"{folder}:/usr/bin:/bin"}


def gone(pid):
    """True once pid is no process (the server, reparented and reaped when the start line ends), within 5 s."""
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


def server_pid(tmp_path):
    for _ in range(100):
        if (tmp_path / "server.pid").exists() and (tmp_path / "server.pid").read_text():
            return int((tmp_path / "server.pid").read_text())
        time.sleep(0.1)
    pytest.fail("the stand-in server never started")


@pytest.mark.parametrize("tools", [None, ["Read"]])
def test_the_server_gets_every_pair_and_the_screen_its_whole_command(place, tools):
    tmp_path, path = place
    settings = tmp_path / "settings-1.json"
    settings.write_text(json.dumps({"argv": ["-c", 'default_permissions="muster"', "--disable", "plugins"]}))
    log = tmp_path / "settings-1.codex.log"
    screen = codex.command("m", ["muster", "hook"], str(settings), tools, cwd=str(tmp_path))
    argv = codex.start("m", ["muster", "hook"], str(settings), tools, cwd=str(tmp_path), socket=str(path), log=str(log))
    assert argv[:4] == ["/bin/sh", "-c", multiplexers.CODEX_START, "sh"] and argv[4:6] == [str(path), str(log)]
    assert "--no-daemon" not in argv  # Codex refuses --no-daemon with --remote (live 2026-12-21)
    path.symlink_to(tmp_path / "gone")  # the listen link a killed server left: the start removes it first
    done = subprocess.run([*argv, "--", "-the brief"], env=stand_in(tmp_path), timeout=60)
    assert done.returncode == 0
    server = json.loads((tmp_path / "server.json").read_text())
    plain = [] if tools else ["-c", 'sandbox_mode="danger-full-access"', "-c", 'approval_policy="never"']
    assert server[1:] == ["app-server", *codex.pairs(screen), "-c", 'model="m"', *plain, "--listen", f"unix://{path}"]
    assert ("--disable" in server) == bool(tools)  # a role's wall and what it turns off are on the server too
    assert json.loads((tmp_path / "screen.json").read_text())[1:] == [
        *screen[1:], "--remote", f"unix://{path}", "--cd", str(tmp_path), "--", "-the brief"]
    assert log.stat().st_mode & 0o777 == 0o600


def test_a_server_that_never_listens_ends_the_start_with_its_log(place):
    tmp_path, path = place
    argv = codex.start("m", ["muster", "hook"], None, cwd=str(tmp_path), socket=str(path), log=str(tmp_path / "s.log"))
    done = subprocess.run(argv, env=stand_in(tmp_path, "ends"), capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "no listener" in done.stdout
    assert not (tmp_path / "screen.json").exists()


def test_a_start_that_times_out_ends_its_server(place):
    tmp_path, path = place
    argv = codex.start("m", ["muster", "hook"], None, cwd=str(tmp_path), socket=str(path), log=str(tmp_path / "s.log"))
    done = subprocess.run(argv, env=stand_in(tmp_path, "hangs", fast=True), capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and not (tmp_path / "screen.json").exists()
    assert gone(server_pid(tmp_path))


@pytest.mark.parametrize("sign", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_start_stopped_while_it_waits_ends_its_server_and_itself(place, sign):
    tmp_path, path = place
    argv = codex.start("m", ["muster", "hook"], None, cwd=str(tmp_path), socket=str(path), log=str(tmp_path / "s.log"))
    start = subprocess.Popen(argv, env=stand_in(tmp_path, "hangs"), stdout=subprocess.DEVNULL)
    server = server_pid(tmp_path)
    start.send_signal(sign)
    assert start.wait(timeout=10) == 1  # the trap ends the server, then exits: the shell does not go on waiting
    assert gone(server) and not (tmp_path / "screen.json").exists()


def test_the_start_line_before_its_exec_is_a_start_in_progress():
    argv = codex.start("m", ["h"], None, cwd="/w", socket="/tmp/s.sock", log="/tmp/s.log")
    assert multiplexers.starting(argv) and not multiplexers.starting(["codex", "-m", "m"])
    assert multiplexers.starting(" ".join(argv).split())  # herdr's cmdline split on spaces when it gives no argv
    assert " ".join(multiplexers.CODEX_START.split()) == multiplexers.CODEX_START
    assert multiplexers.starting(["/bin/zsh", "-lic", multiplexers.AFTER, "/bin/zsh", "codex"])  # 4b's wrapper still


def test_pairs_are_every_c_and_disable_pair_and_nothing_else():
    argv = ["codex", "-m", "m", "-c", "a=1", "--disable", "plugins", "--dangerously-bypass-hook-trust", "-c", "b=2"]
    assert codex.pairs(argv) == ["-c", "a=1", "--disable", "plugins", "-c", "b=2"]
