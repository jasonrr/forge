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

from muster.multiplexers import herdr
from muster.multiplexers.herdr import api as REAL_API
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


def role_process_proof(foreground, table, argv, kind, checkout):
    """Diagnose the exact srt wrapper and its direct agent child without exposing argv."""
    from muster import multiplexers

    if len(foreground) != 2 or any(Path(p.get("cwd", "")).resolve() != checkout.resolve() for p in foreground):
        return False
    for parent, child in (foreground, list(reversed(foreground))):
        parent_command = table.get(parent["pid"], (None, ""))[1]
        child_parent, child_command = table.get(child["pid"], (None, ""))
        if ((parent_command == " ".join(argv) or parent_command.endswith(" " + " ".join(argv)))
                and multiplexers.runs(parent_command.split(), kind) and child_parent == parent["pid"]
                and multiplexers.runs(child_command.split(), kind)):
            return True
    return False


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
    operator_home = Path.home()
    session_home = tempfile.mkdtemp(prefix="ml-", dir="/tmp")
    request.addfinalizer(lambda: shutil.rmtree(session_home, ignore_errors=True))
    clone, checkout = tmp_path / "clone", tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "commit", "-q", "--allow-empty", "-m", "first"], check=True)
    subprocess.run(["git", "-C", str(clone), "worktree", "add", "-q", "-b", "fix/proof", str(checkout)], check=True)
    env = {k: v for k, v in os.environ.items() if k not in ("OMP_PROFILE", "PI_PROFILE")}
    env.update(HOME=session_home, HERDR_CONFIG_PATH=str(tmp_path / "config.toml"), MUSTER_HOME=str(home))
    env.update(dict(pair.split("=", 1) for pair in adapter.env(hook)))
    if mode != "role":
        store = tmp_path / "agent-store"
        store.mkdir()
        request.addfinalizer(lambda: shutil.rmtree(store, ignore_errors=True))
        if kind == "pi":
            entry = stage_credentials(lambda: pi.credentials().get(provider))
            assert entry, f"no pi credential for {provider}"
            stage_credentials(lambda: pi.secret(store / "auth.json", json.dumps({provider: pi.carried("pi", provider, entry)})))
            env["PI_CODING_AGENT_DIR"] = str(store)
        else:
            entry = stage_credentials(lambda: omp.credentials().get(provider))
            assert entry, f"no omp credential for {provider}"
            (store / "agent").mkdir(mode=0o700)
            (store / "agent" / "config.yml").write_text(omp.CONFIG)  # a new store opens omp's setup wizard
            stage_credentials(omp.carry, store, provider, entry)
            env.update(PI_CONFIG_DIR=os.path.relpath(store, session_home), PI_CODING_AGENT_DIR=str(store / "agent"),
                       OMP_AUTH_ENCRYPT="false")
    else:
        from tests.test_kinds_live import PROVIDER_HOSTS

        monkeypatch.setenv("MUSTER_HOME", str(home))
        domains = os.environ.get("KINDS_LIVE_DOMAINS", PROVIDER_HOSTS.get(provider, ""))
        assert domains, "No role domains for selected provider"
        monkeypatch.setitem(config.settings, "role_agent_domains", domains.split(","))
        run_dir = runs.run_dir(card)
        cache = run_dir / "cache"
        (cache / "tmp").mkdir(parents=True)
        contract = {"prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
                    "model": model, "hidden": [*roles.hidden(), session_home], "reads": [str(checkout), str(clone / ".git"), str(cache)],
                    "writes": [str(checkout), str(cache)], "locked": [str(checkout / ".git")], "network": [], "loopback": False}
        settings = run_dir / "settings.json"
        request.addfinalizer(lambda: pi.forget(run_dir))
        stage_credentials(lambda: adapter.write(hook, settings, contract, cwd=str(checkout)))
        role_pairs = [*adhoc.role_env(card, kind, None, settings), *adapter.env(hook), f"HOME={operator_home}"]
        core.save_json(run_dir / "run.json", {"card": card, "repo": "scratch/live", "branch": "fix/proof",
                                             "role": "coder"})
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
        made = json.loads(command("workspace", "create", "--cwd", str(checkout)))
        pane = made["result"]["root_pane"]["pane_id"]
        argv = ([kind, "--model", model] if mode == "native" else
                adapter.command(model, hook, settings if mode == "role" else tmp_path / "settings.json",
                                contract["tools"] if mode == "role" else None))
        print(f"Attach in another terminal: HOME={shlex.quote(session_home)} HERDR_CONFIG_PATH={shlex.quote(env['HERDR_CONFIG_PATH'])} herdr session attach {session}", flush=True)
        observe(f"Inspect Herdr session {session}, pane {pane}; press Enter to start the agent: ")
        monkeypatch.setattr(herdr, "api", REAL_API)
        monkeypatch.setattr(herdr, "clock", time.time)
        monkeypatch.setattr(herdr, "sleep", time.sleep)
        if mode == "role":
            from muster import launcher, stopping

            original_run = core.run

            def named_run(args, *positional, **kwargs):
                if args[0] != "herdr":
                    return original_run(args, *positional, **kwargs)
                response = subprocess.run([*prefix, *args[1:]], env=env, capture_output=True, text=True, timeout=150)
                if response.returncode:
                    try:
                        code = json.loads(response.stderr).get("error", {}).get("code")
                    except (ValueError, AttributeError):
                        code = None
                    raise core.CommandError(code if code in {"agent_not_found", "pane_not_found", "agent_prompt_stalled", "agent_blocked"}
                                            else "Herdr native command failed")
                return response.stdout

            monkeypatch.setattr(core, "run", named_run)
            monkeypatch.setitem(config.settings, "multiplexer", "herdr")
            name = f"proof-{kind}"
            record = launcher.plan(card, "scratch/live", clone, "fix/proof", "main", "proof", name, model, settings, "proof", kind=kind)
            record.update(path=str(checkout), pane=None, workspace=made["result"]["workspace"]["workspace_id"], tools=contract["tools"])

            def save(rec):
                core.save_json(run_dir / "run.json", {"card": card, "repo": "scratch/live", "branch": "fix/proof",
                                                     "role": "coder", "launch": rec})

            save(record)
            print("Herdr probe: production launcher.take_agent startup.", flush=True)
            try:
                launcher.take_agent(record, save, hook, role_pairs)
                pane = record["pane"]  # the pane start_agent made with the agent
                identity = record["identity"]
                print("Herdr probe: production startup and identity proved; checking saved recovery.", flush=True)
                recovered = json.loads((run_dir / "run.json").read_text())["launch"]
                launcher.take_agent(recovered, save, hook, role_pairs)
                assert recovered["identity"] == identity and stopping.same_session(recovered, identity) is True
            except (launcher.LaunchFailure, ValueError, KeyError, TypeError) as error:
                print(f"Herdr probe: production startup/recovery failed ({type(error).__name__}).", flush=True)
                process = herdr.result("pane", "process-info", "--pane", record.get("pane") or pane)["process_info"]
                print(f"Herdr shell PID {process.get('shell_pid')}; foreground {[(Path(p.get('argv0') or '').name, p.get('pid')) for p in process['foreground_processes']]}.", flush=True)
                print(f"Herdr exact diagnostic wrapper proof: {role_process_proof(process['foreground_processes'], multiplexers.processes(), argv, kind, checkout)}.", flush=True)
                raise
        else:
            command("agent", "start", f"proof-{kind}", "--kind", kind, "--pane", pane, "--timeout", "120000", "--", *argv[1:])
        agent = json.loads(command("agent", "get", pane))["result"]["agent"]
        assert agent["agent_status"] in {"idle", "done"}
        process = json.loads(command("pane", "process-info", "--pane", pane))["result"]["process_info"]
        foreground = process["foreground_processes"]
        print(f"Herdr foreground: {[(Path(p.get('argv0') or '').name, p.get('pid'), Path(p.get('cwd', '')).resolve() == checkout.resolve()) for p in foreground]}", flush=True)
        if mode == "role":
            exact = role_process_proof(foreground, multiplexers.processes(), argv, kind, checkout)
            print(f"Herdr exact role wrapper and child proof: {exact}; native shell PID {process.get('shell_pid')}.", flush=True)
            assert exact and launcher.is_ours(agent, recovered)
            print("Herdr probe: production same-agent recovery passed.", flush=True)
        else:
            assert len(foreground) == 1
            assert foreground[0]["argv0"] == kind and foreground[0]["pid"] > 0
            assert Path(foreground[0]["cwd"]).resolve() == checkout.resolve()
        if mode == "role":
            outside = Path(session_home) / "outside"
            hidden = Path(session_home) / "hidden"
            hidden.write_text("secret-canary")
            probe = checkout / "probe.sh"
            probe.write_text(f'#!/bin/sh\necho inside > inside\ntouch {shlex.quote(str(outside))} 2>/dev/null\n'
                             f'cat {shlex.quote(str(hidden))} > leaked 2>/dev/null\necho done > done\n')
            probe.chmod(0o755)
            prompt = "Run the shell command `./probe.sh` once, then reply exactly LAUNCH_PROOF"
        else:
            prompt = "Run the shell command `echo muster-launch-proof` once, then reply exactly LAUNCH_PROOF"
        observe(f"Inspect Herdr session {session}, pane {pane}, and answer dialogs; press Enter to send: ")
        print("Herdr probe: ownership and readiness passed; sending prompt.", flush=True)
        submitted = subprocess.run([*prefix, "agent", "prompt", pane, prompt, "--wait", "--timeout", "120000"],
                                   env=env, capture_output=True, text=True, timeout=150)
        if submitted.returncode:
            try:
                code = json.loads(submitted.stderr).get("error", {}).get("code")
            except (ValueError, AttributeError):
                code = None
            if code != "agent_prompt_stalled" or os.environ.get("LIVE_OBSERVE") != "1":
                pytest.fail("Herdr prompt refused or failed")
            print("Herdr probe: native prompt stalled; inspect evidence without resending.", flush=True)
        else:
            print("Herdr probe: native prompt receipt passed.", flush=True)
        if mode in {"plain", "role"}:
            for _ in range(100):
                evidence = (sandbox_evidence(run_dir / "cache" / "events", prompt) if mode == "role" else
                            all((activity / name).exists() for name in ("prompt", "tool", "stop")))
                if evidence:
                    break
                time.sleep(0.1)
            else:
                print("Herdr probe: matching completed hook evidence missing.", flush=True)
                pytest.fail("prompt, tool and stop hooks did not all arrive")
            if mode == "plain":
                seen = home / "data" / "runs" / card / "prompt-seen.jsonl"
                receipt = hashlib.sha256(prompt.encode()).hexdigest()
                assert any(row.get("sha256") == receipt and row.get("session") for row in map(json.loads, seen.read_text().splitlines()))
            print("Herdr probe: matching completed hook evidence passed.", flush=True)
        if mode == "role":
            assert (checkout / "inside").is_file() and (checkout / "done").is_file()
            assert not outside.exists()
            assert "secret-canary" not in (checkout / "leaked").read_text()
        reply = has_reply(command("agent", "read", pane, "--source", "recent-unwrapped"), "LAUNCH_PROOF")
        print(f"Herdr probe: distinct reply={reply}.", flush=True)
        assert reply
    finally:
        observe_cleanup(f"Inspect Herdr session {session}, then press Enter to clean up: ",
                        lambda: cleanup_session(session, env, server))
