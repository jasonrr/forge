"""herdr TUI's direct start (stage 4b), live in an isolated named session: the agent's pane is made with the agent in
it, and nothing is typed (HERDR_LIVE=1)."""
import hashlib
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from muster import core, launcher, multiplexers, stopping
from muster.multiplexers import clean_env, herdr
from muster.multiplexers.herdr import api as REAL_API
from tests.live_helpers import herdr_session, stage_credentials
from tests.test_herdr_core_live import LIVE_PAIRS, STAND_IN, payload, saved, until
from tests.test_herdr_live import role_process_proof

pytestmark = pytest.mark.skipif(os.environ.get("HERDR_LIVE") != "1", reason="set HERDR_LIVE=1")
TYPED = (["herdr", "pane", "run"], ["herdr", "agent", "start"], ["herdr", "pane", "send-text"],
         ["herdr", "agent", "prompt"])
REAL_RUN = core.run  # kept before the fixture points core.run at the session
PER_PANE = {"_", "SHLVL", "OLDPWD", "HERDR_PANE_ID", "HERDR_TAB_ID", "P9K_TTY", "_P9K_TTY", "_P9K_SSH_TTY"}


@pytest.fixture
def session(tmp_path, monkeypatch):
    """A clone with a linked checkout, an isolated herdr session, and core.run, api, clock and sleep pointed at that
    session. Yields (clone, checkout, workspace, name, run, restart)."""
    clone, checkout = tmp_path / "clone", tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "commit", "-q", "--allow-empty", "-m", "first"], check=True)
    subprocess.run(["git", "-C", str(clone), "worktree", "add", "-q", "-b", "fix/live", str(checkout)], check=True)
    with herdr_session(tmp_path) as (name, run, restart):
        def routed(argv, env=None, timeout=300):
            """A herdr argv goes to this session and returns herdr's stdout; any other argv (ps, git) to the real core.run."""
            if argv[0] != "herdr":
                return REAL_RUN(argv, env=env, timeout=timeout)
            if any(argv[:len(typed)] == typed for typed in TYPED):
                pytest.fail(f"typed into a pane: {' '.join(argv[:3])}")
            done = run(*argv[1:], check=False, timeout=timeout)
            if done.returncode:
                raise core.CommandError(f"{' '.join(argv[:3])}: exit {done.returncode}\n{done.stderr}")
            return done.stdout

        monkeypatch.setattr(core, "run", routed)
        monkeypatch.setattr(herdr, "api", REAL_API)
        monkeypatch.setattr(herdr, "clock", time.time)
        monkeypatch.setattr(herdr, "sleep", time.sleep)
        assert herdr.socket_path().startswith(f"{Path.home() / '.config' / 'herdr' / 'sessions' / name}/")
        workspace = herdr.open_workspace(str(checkout), "live")["workspace"]
        yield clone, checkout, workspace, name, run, restart


def claude_argv(checkout, tmp_path, role):
    if subprocess.run(["/bin/zsh", "-lic", "command -v claude"], capture_output=True).returncode:
        pytest.skip("claude is not found by /bin/zsh -lic: the wrapper is zsh")
    settings = tmp_path / "settings.json"
    settings.write_text("{}")
    return core.adapter("claude").command("haiku", [], settings, ["Read"] if role else None, cwd=str(checkout)), settings


def start_claude(name, argv, env, role, workspace, checkout, panes, pane_id=None):
    herdr.start_agent(name, "claude", pane_id, argv, env, clean=role, workspace=workspace, path=str(checkout),
                      tab="live", save_pane=panes.append)


def info(pane):
    return herdr.result("pane", "process-info", "--pane", pane)["process_info"]


@pytest.mark.parametrize("mode", ["plain", "role"])
def test_claude_starts_directly_is_named_and_a_finished_pane_is_made_again(session, tmp_path, mode):
    _, checkout, workspace, *_ = session
    role = mode == "role"
    argv, _settings = claude_argv(checkout, tmp_path, role)
    panes = []
    start_claude("live-claude", argv, ["FORGE_LIVE=1"], role, workspace, checkout, panes)
    # Claude stays at its trust dialog (blocked): accepting would write a trust entry in the person's own config.
    found = herdr.agent("live-claude")
    print("LIVE agent keys:", sorted(found), "name:", found.get("name"), "status:", found.get("agent_status"),
          "kind:", found.get("agent"))
    assert found and found.get("name") == "live-claude" and found.get("pane_id") == panes[-1]
    assert found.get("agent_status") == "blocked"
    assert herdr.labelled(workspace, "live-claude", str(checkout)) == panes[-1]
    process = info(panes[-1])
    group = process["foreground_processes"]
    assert len(group) == 1 and multiplexers.runs(herdr.words(group[0]), "claude")
    parent = subprocess.run(["ps", "-o", "ppid=", "-p", str(group[0]["pid"])], capture_output=True, text=True).stdout
    assert parent.strip() == str(process["shell_pid"])
    print("LIVE shell_pid command:", multiplexers.processes()[process["shell_pid"]][1][:60])
    print("LIVE pane cwd:", herdr.pane(panes[-1]).get("cwd"), "checkout:", checkout)
    old = panes[-1]
    os.kill(group[0]["pid"], signal.SIGTERM)  # the pid is from this pane's own process-info
    assert until(lambda: herdr.own_shell(old), 15)  # the login shell stays
    print("LIVE after exit foreground:", [herdr.words(p) for p in info(old)["foreground_processes"]])
    start_claude("live-claude", argv, ["FORGE_LIVE=1"], role, workspace, checkout, panes, old)
    assert panes[-1] != old and herdr.pane(old) is None
    again = herdr.agent("live-claude")
    assert again and again.get("name") == "live-claude" and again.get("pane_id") == panes[-1]
    herdr.close_tab(panes[-1])


def test_a_60_kb_argument_passes_byte_exact(session, tmp_path):
    _, checkout, workspace, *_ = session
    out = tmp_path / "bytes.sha"
    code = "import hashlib,sys; open(sys.argv[1],'w').write(hashlib.sha256(sys.argv[2].encode()).hexdigest())"
    herdr.make(workspace, str(checkout), "live", "live-bytes",
               multiplexers.start_line([sys.executable, "-c", code, str(out), payload()], [], False))
    got = until(lambda: out.exists() and out.read_text(), 30)
    assert got == hashlib.sha256(payload().encode()).hexdigest()


@pytest.mark.parametrize("mode", ["plain", "role"])
def test_the_environment_equals_herdrs_typed_lines_in_a_real_pane(session, tmp_path, mode):
    _, checkout, workspace, _, run, _ = session
    role = mode == "role"
    typed_file, direct_file = tmp_path / "typed.json", tmp_path / "direct.json"
    try:
        made = json.loads(run("tab", "create", "--workspace", workspace, "--cwd", str(checkout), "--label", "typed",
                              *(a for p in LIVE_PAIRS for a in ("--env", p)), "--no-focus").stdout)["result"]
        pane = made["root_pane"]["pane_id"]
        assert until(lambda: herdr.own_shell(pane), 30)
        if role:
            run("pane", "run", pane, f"exec {clean_env(LIVE_PAIRS)} /bin/zsh -f")
            assert until(lambda: [herdr.words(p) for p in info(pane)["foreground_processes"]] == [["/bin/zsh", "-f"]], 30)
        run("pane", "run", pane, shlex.join([sys.executable, "-c", STAND_IN, str(typed_file)]))
        herdr.make(workspace, str(checkout), "live", "direct",
                   multiplexers.start_line([sys.executable, "-c", STAND_IN, str(direct_file)], LIVE_PAIRS, role))
        before, after = saved(typed_file), saved(direct_file)
    finally:  # the dumps hold the person's secrets: gone first
        for path in (typed_file, direct_file):
            for p in (path, Path(f"{path}.tmp")):
                p.unlink(missing_ok=True)
    whole = "PATH" in before and "PATH" in after  # a bool, so a failure never prints an environment
    assert whole
    kept = {k for k in {*before, *after} if k not in PER_PANE}
    differ = sorted(k for k in kept if before.get(k) != after.get(k))  # names only
    print("LIVE environments differ in:", differ)
    # The typed control runs under a middle `zsh -f`, which sets LOGNAME and PWD itself; the direct role start has neither
    # (PWD would equal the cwd). A known difference, as tests/test_herdr_core_start.py pins LOGNAME.
    assert differ == (["LOGNAME", "PWD"] if role else []), f"environments differ in {differ}"


def test_what_herdr_keeps_on_disk_and_after_a_restart(session, tmp_path):
    """Records what the session's files hold, and proves that a recovery after a herdr restart can make the agent again."""
    _, checkout, workspace, name, run, restart = session
    argv, settings = claude_argv(checkout, tmp_path, False)
    canary = f"FORGE_CANARY={secrets.token_hex(8)}"
    panes = []
    start_claude("live-disk", argv, [canary], False, workspace, checkout, panes)
    assert herdr.agent("live-disk")
    folder = str(Path.home() / ".config" / "herdr" / "sessions" / name)
    for label, text in (("canary", canary.split("=", 1)[1]), ("argv", str(settings))):
        hit = subprocess.run(["grep", "-rlF", "--", text, folder], capture_output=True, text=True).stdout.split()
        print(f"LIVE session files holding the {label}:", [Path(p).name for p in hit] or "none")
    restart()
    for space in json.loads(run("workspace", "list").stdout)["result"]["workspaces"]:
        listed = json.loads(run("pane", "list", "--workspace", space["workspace_id"], check=False).stdout or "{}")
        print("LIVE after restart, workspace", space.get("label"), "pane labels:",
              [p.get("label") for p in listed.get("result", {}).get("panes", [])])
    pane = herdr.labelled(workspace, "live-disk", str(checkout))
    assert pane and until(lambda: herdr.own_shell(pane), 15)
    assert herdr.keep(pane, "claude") == "remake"  # so a recovery after a herdr restart makes the agent again
    agents = json.loads(run("agent", "list", check=False).stdout or "{}").get("result", {}).get("agents", [])
    print("LIVE after restart, claude agents:", sum("claude" in json.dumps(a) for a in agents))
    print("LIVE after restart, a process holds the canary:",
          any("FORGE_CANARY" in line[1] for line in multiplexers.processes().values()))


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_pi_or_omp_role_starts_directly_through_the_launcher(session, tmp_path, monkeypatch, request, kind):
    """The role setup of tests/test_herdr_live.py::test_interactive_launch, copied (its lines 98-113 for the model,
    home, card, hook and homes, 138-155 for the role, 205-214 for the record and save, 216-222 for the two starts), with
    no pane in the record: start_agent makes it."""
    from muster import adhoc, config, pi, roles, runs
    from tests.test_kinds_live import PROVIDER_HOSTS

    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}")
    if not model or "/" not in model or not shutil.which("srt"):
        pytest.skip(f"set KINDS_LIVE_MODEL_{kind.upper()} to provider/model, with srt on PATH")
    clone, checkout, workspace, _, _, _ = session
    home = tmp_path / "home"
    home.mkdir()
    card = f"t_live_{kind}"
    (home / "data" / "runs" / card / "activity").mkdir(parents=True)
    (home / "config.toml").write_text("")
    muster = str(Path(__file__).resolve().parent.parent / ".venv/bin/muster")
    hook = [muster, "hook", "--card", card]
    adapter = core.adapter(kind)
    provider = model.split("/", 1)[0]
    operator_home = Path.home()
    session_home = tempfile.mkdtemp(prefix="ml-", dir="/tmp")
    request.addfinalizer(lambda: shutil.rmtree(session_home, ignore_errors=True))
    monkeypatch.setenv("MUSTER_HOME", str(home))
    domains = os.environ.get("KINDS_LIVE_DOMAINS", PROVIDER_HOSTS.get(provider, ""))
    assert domains, "No role domains for selected provider"
    monkeypatch.setitem(config.settings, "role_agent_domains", domains.split(","))
    run_dir = runs.run_dir(card)
    cache = run_dir / "cache"
    (cache / "tmp").mkdir(parents=True)
    contract = {"prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"], "model": model,
                "hidden": [*roles.hidden(), session_home], "reads": [str(checkout), str(clone / ".git"), str(cache)],
                "writes": [str(checkout), str(cache)], "locked": [str(checkout / ".git")], "network": [],
                "loopback": False}
    settings = run_dir / "settings.json"
    request.addfinalizer(lambda: pi.forget(run_dir))
    stage_credentials(lambda: adapter.write(hook, settings, contract, cwd=str(checkout)))
    role_pairs = [*adhoc.role_env(card, kind, None, settings), *adapter.env(hook), f"HOME={operator_home}"]
    monkeypatch.setitem(config.settings, "multiplexer", "herdr")
    record = launcher.plan(card, "scratch/live", clone, "fix/live", "main", "proof", f"proof-{kind}", model, settings,
                           "proof", kind=kind)
    record.update(path=str(checkout), pane=None, workspace=workspace, tools=contract["tools"])

    def save(rec):
        core.save_json(run_dir / "run.json", {"card": card, "repo": "scratch/live", "branch": "fix/live",
                                             "role": "coder", "launch": rec})

    save(record)
    launcher.take_agent(record, save, hook, role_pairs)
    pane, identity = record["pane"], record["identity"]
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    assert identity and record["role_shell"]["pid"] == info["shell_pid"]
    assert herdr.agent(pane)["name"] == f"proof-{kind}"
    argv = adapter.command(model, hook, settings, contract["tools"], cwd=str(checkout))
    assert role_process_proof(info["foreground_processes"], multiplexers.processes(), argv, kind, checkout)
    recovered = json.loads((run_dir / "run.json").read_text())["launch"]
    launcher.take_agent(recovered, save, hook, role_pairs)
    assert recovered["identity"] == identity and stopping.same_session(recovered, identity) is True
