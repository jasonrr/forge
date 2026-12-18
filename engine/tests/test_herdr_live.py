"""Opt-in Herdr session isolation and direct-exec observation."""
import json
import os
import secrets
import shutil
import subprocess
import time

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("HERDR_LIVE") != "1", reason="set HERDR_LIVE=1")


def test_named_session_direct_exec(tmp_path):
    assert shutil.which("herdr")
    session = "muster-proof-" + secrets.token_hex(6)
    env = {**os.environ, "HERDR_CONFIG_PATH": str(tmp_path / "config.toml")}
    prefix = ["herdr", "--session", session]
    server = subprocess.Popen([*prefix, "server"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def command(*args):
        return subprocess.run([*prefix, *args], env=env, capture_output=True, text=True, timeout=15, check=True).stdout

    try:
        for _ in range(50):
            status = subprocess.run([*prefix, "status", "server"], env=env, capture_output=True, text=True, timeout=5)
            if "status: running" in status.stdout:
                break
            time.sleep(0.1)
        else:
            pytest.fail("named server did not start")
        assert f"/sessions/{session}/herdr.sock" in status.stdout
        made = json.loads(command("workspace", "create", "--cwd", str(tmp_path), "--no-focus"))
        pane = made["result"]["root_pane"]["pane_id"]
        for _ in range(50):
            info = json.loads(command("pane", "process-info", "--pane", pane))["result"]["process_info"]
            if len(info["foreground_processes"]) == 1 and info["foreground_processes"][0]["pid"] == info["shell_pid"]:
                break
            time.sleep(0.1)
        else:
            pytest.fail("shell did not settle")
        command("pane", "run", pane, "exec env -i PATH=/usr/bin:/bin /bin/sleep 10")
        for _ in range(50):
            info = json.loads(command("pane", "process-info", "--pane", pane))["result"]["process_info"]
            if any(p["argv0"] == "sleep" for p in info["foreground_processes"]):
                break
            time.sleep(0.1)
        else:
            pytest.fail("direct exec did not become foreground")
    finally:
        subprocess.run(["herdr", "session", "stop", session, "--json"], env=env, capture_output=True, timeout=15)
        server.wait(timeout=15)
        subprocess.run(["herdr", "session", "delete", session, "--json"], env=env, capture_output=True, timeout=15)
