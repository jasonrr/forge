"""Opt-in Herdr session isolation and direct-exec observation."""
import hashlib
import json
import os
import secrets
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from tests.live_helpers import has_reply, observe, observe_cleanup, sandbox_evidence, stage_credentials

pytestmark = pytest.mark.skipif(os.environ.get("HERDR_LIVE") != "1", reason="set HERDR_LIVE=1")


def cleanup_session(session, env, server):
    try:
        subprocess.run(["herdr", "session", "stop", session, "--json"], env=env, capture_output=True, timeout=15)
    finally:
        try:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=15)
        finally:
            subprocess.run(["herdr", "session", "delete", session, "--json"], env=env, capture_output=True, timeout=15)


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
        cleanup_session(session, env, server)


@pytest.mark.parametrize("kind", ["pi", "omp"])
@pytest.mark.parametrize("mode", ["native", "plain", "role"])
def test_interactive_launch(tmp_path, kind, mode, request, monkeypatch):
    """Observe native readiness and, for muster commands, a hook-proven turn."""
    from muster import adhoc, config, core, multiplexers, omp, pi, roles, runs

    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}")
    assert model and "/" in model, f"set KINDS_LIVE_MODEL_{kind.upper()} to provider/model"
    session = "muster-proof-" + secrets.token_hex(6)
    home = tmp_path / "home"
    home.mkdir()
    card = f"t_live_{kind}"
    activity = home / "data" / "runs" / card / "activity"
    activity.mkdir(parents=True)
    (home / "config.toml").write_text("")
    muster = str(Path(__file__).resolve().parent.parent / ".venv/bin/muster")
    hook = [muster, "hook", "--card", card]
    adapter = core.adapter(kind)
    provider = model.split("/", 1)[0]
    store = tmp_path / "agent-store"
    store.mkdir()
    request.addfinalizer(lambda: shutil.rmtree(store, ignore_errors=True))
    if kind == "pi":
        entry = stage_credentials(lambda: pi.credentials().get(provider))
        assert entry, f"no pi credential for {provider}"
        stage_credentials(lambda: pi.secret(store / "auth.json", json.dumps({provider: pi.carried("pi", provider, entry)})))
        isolated = {"PI_CODING_AGENT_DIR": str(store)}
    else:
        entry = stage_credentials(lambda: omp.credentials().get(provider))
        assert entry, f"no omp credential for {provider}"
        stage_credentials(omp.carry, store, provider, entry)
        isolated = {k: v for k, v in omp.session_env(store).items() if k in ("PI_CONFIG_DIR", "PI_CODING_AGENT_DIR")}
    session_home = tempfile.mkdtemp(prefix="ml-", dir="/tmp")
    request.addfinalizer(lambda: shutil.rmtree(session_home, ignore_errors=True))
    env = {k: v for k, v in os.environ.items() if k not in ("OMP_PROFILE", "PI_PROFILE")}
    env.update(HOME=session_home, HERDR_CONFIG_PATH=str(tmp_path / "config.toml"), MUSTER_HOME=str(home), **isolated)
    env.update(dict(pair.split("=", 1) for pair in adapter.env(hook)))
    if mode == "role":
        monkeypatch.setenv("MUSTER_HOME", str(home))
        monkeypatch.setitem(config.settings, "role_agent_domains", ["chatgpt.com"])
        run_dir = runs.run_dir(card)
        cache = run_dir / "cache"
        (cache / "tmp").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
        contract = {"prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
                    "model": model, "hidden": roles.hidden(), "reads": [str(tmp_path), str(cache)],
                    "writes": [str(tmp_path), str(cache)], "locked": [], "network": [], "loopback": False}
        settings = run_dir / "settings.json"
        request.addfinalizer(lambda: pi.forget(run_dir))
        stage_credentials(lambda: adapter.write(hook, settings, contract, cwd=str(tmp_path)))
        role_pairs = [*adhoc.role_env(card, kind, None, settings), *adapter.env(hook)]
    prefix = ["herdr", "--session", session]
    server = subprocess.Popen([*prefix, "server"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def command(*args, timeout=150):
        result = subprocess.run([*prefix, *args], env=env, capture_output=True, text=True, timeout=timeout)
        if result.returncode:
            try:
                error = json.loads(result.stderr).get("error", {})
                pytest.fail(f"Herdr command refused: {error.get('code', 'unknown')}")
            except json.JSONDecodeError:
                pytest.fail(f"Herdr command failed with exit {result.returncode}")
        return result.stdout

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
        argv = ([kind, "--model", model] if mode == "native" else
                adapter.command(model, hook, settings if mode == "role" else tmp_path / "settings.json",
                                contract["tools"] if mode == "role" else None))
        print(f"Inspect Herdr session {session}, pane {pane}, and answer any dialog.", flush=True)
        if mode == "role":
            for _ in range(50):
                info = json.loads(command("pane", "process-info", "--pane", pane))["result"]["process_info"]
                if len(info["foreground_processes"]) == 1 and info["foreground_processes"][0]["pid"] == info["shell_pid"]:
                    break
                time.sleep(0.1)
            else:
                pytest.fail("shell did not settle")
            command("pane", "run", pane, f"exec {multiplexers.clean_env(role_pairs)} {shlex.join(argv)}")
            for _ in range(300):
                result = subprocess.run([*prefix, "agent", "get", pane], env=env, capture_output=True, text=True)
                if result.returncode == 0 and json.loads(result.stdout)["result"]["agent"]["agent_status"] in {"idle", "done"}:
                    break
                time.sleep(0.1)
            else:
                pytest.fail("Herdr did not detect a ready wrapped role")
        else:
            command("agent", "start", f"proof-{kind}", "--kind", kind, "--pane", pane, "--timeout", "120000", "--", *argv[1:])
        agent = json.loads(command("agent", "get", pane))["result"]["agent"]
        assert agent["agent_status"] in {"idle", "done"}
        process = json.loads(command("pane", "process-info", "--pane", pane))["result"]["process_info"]
        assert len(process["foreground_processes"]) == 1
        foreground = process["foreground_processes"][0]
        assert foreground["argv0"] == kind and foreground["pid"] > 0
        assert Path(foreground["cwd"]).resolve() == tmp_path.resolve()
        if mode == "role":
            outside = Path(session_home) / "outside"
            hidden = Path(session_home) / "hidden"
            hidden.write_text("secret-canary")
            probe = tmp_path / "probe.sh"
            probe.write_text(f'#!/bin/sh\necho inside > inside\ntouch {shlex.quote(str(outside))} 2>/dev/null\n'
                             f'cat {shlex.quote(str(hidden))} > leaked 2>/dev/null\necho done > done\n')
            probe.chmod(0o755)
            prompt = "Run the shell command `./probe.sh` once, then reply exactly LAUNCH_PROOF"
        else:
            prompt = "Run the shell command `echo muster-launch-proof` once, then reply exactly LAUNCH_PROOF"
        observe(f"Inspect Herdr session {session}, pane {pane}, and answer dialogs; press Enter to send: ")
        command("agent", "prompt", pane, prompt, "--wait", "--timeout", "120000")
        if mode in {"plain", "role"}:
            for _ in range(100):
                evidence = (sandbox_evidence(run_dir / "cache" / "events", prompt) if mode == "role" else
                            all((activity / name).exists() for name in ("prompt", "tool", "stop")))
                if evidence:
                    break
                time.sleep(0.1)
            else:
                pytest.fail("prompt, tool and stop hooks did not all arrive")
            if mode == "plain":
                seen = home / "data" / "runs" / card / "prompt-seen.jsonl"
                receipt = hashlib.sha256(prompt.encode()).hexdigest()
                assert any(row.get("sha256") == receipt and row.get("session") for row in map(json.loads, seen.read_text().splitlines()))
        if mode == "role":
            assert (tmp_path / "inside").is_file() and (tmp_path / "done").is_file()
            assert not outside.exists()
            assert "secret-canary" not in (tmp_path / "leaked").read_text()
        assert has_reply(command("agent", "read", pane, "--source", "recent-unwrapped"), "LAUNCH_PROOF")
    finally:
        observe_cleanup(f"Inspect Herdr session {session}, then press Enter to clean up: ",
                        lambda: cleanup_session(session, env, server))
