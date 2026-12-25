"""Rex for real, on a private server that each test starts and stops; never the person's own server. The tests with a
stand-in program run wherever `rex` is installed. REX_LIVE=1 runs real agents, as test_tmux_live.py does."""
import base64
import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from muster import config, core, launcher, multiplexers, progress, stopping
from muster.multiplexers import Unknown, orca, rex
from tests.live_helpers import has_reply, sandbox_evidence, stage_credentials, startup_file_evidence
from tests.test_herdr_live import role_process_proof
from tests.test_kinds_live import PROVIDER_HOSTS

LIVE = os.environ.get("REX_LIVE") == "1"
MODELS = [("claude", "haiku"), ("codex", "gpt-6-luna"), ("pi", "openai-codex/gpt-6-luna"),
          ("omp", "openai-codex/gpt-6-luna")]
DIALOGS = ("trust", "log in", "login", "sign in", "api key", "do you want")


class Server:
    """A Rex server on a socket of its own, with a short folder: a socket path is at most 104 bytes on macOS."""

    def __init__(self, root):
        self.root, self.endpoint, self.process = root, f"unix://{root}/s", None

    def command(self, *args, check=True):
        return subprocess.run(["rex", "--autostart=false", "-S", self.endpoint, *args], capture_output=True, text=True,
                              check=check, timeout=30).stdout

    def start(self):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.root), "SHELL": "/bin/sh", "TERM": "xterm",
               "USER": os.environ.get("USER", "")}
        with open(self.root / "log", "a") as log:
            self.process = subprocess.Popen(
                [shutil.which("rex"), "server", "run", "--listen", self.endpoint, "--state-dir", str(self.root / "state"),
                 "--restore=false", "--config", "/dev/null"], env=env, stdout=log, stderr=log)
        until(lambda: subprocess.run(["rex", "--autostart=false", "-S", self.endpoint, "whoami"],
                                     capture_output=True).returncode == 0)

    def stop(self):
        """By its process: `rex server stop` looks for the server's record below the default state folder, not --state-dir."""
        self.process.terminate()
        try:
            self.process.wait(20)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def screen(self, block_id):
        return self.command("block", "capture", "-b", block_id, "--trim", check=False)


def until(true, seconds=10):
    deadline = time.monotonic() + seconds
    while not (found := true()):
        assert time.monotonic() < deadline, "timeout"
        time.sleep(0.05)
    return found


@pytest.fixture
def server(request, monkeypatch):
    if not shutil.which("rex"):
        pytest.skip("rex missing")
    root = tempfile.TemporaryDirectory(dir="/tmp", prefix="rx")
    made = Server(Path(root.name))
    source, cwd = made.root / "source", made.root / "checkout"
    subprocess.run(["git", "init", "--bare", "--quiet", str(source)], check=True, capture_output=True)
    subprocess.run(["git", "clone", "--quiet", str(source), str(cwd)], check=True, capture_output=True)

    def cleanup():
        if made.process:
            made.stop()
        root.cleanup()

    request.addfinalizer(cleanup)
    made.start()
    monkeypatch.setenv("REX_SERVER", made.endpoint)
    monkeypatch.delenv("REX_BLOCK", raising=False)
    made.cwd = str(cwd.resolve())
    return made


def stand_in(folder, name, body="time.sleep(1000)"):
    program = folder / name
    program.write_text(f"#!{sys.executable}\nimport sys, time\n{body}\n")
    program.chmod(0o755)
    return str(program)


def direct(server, argv):
    block_id = rex.launch_direct(server.endpoint, server.cwd, argv, session="muster-acde", name="worker")
    row = rex.observe(server.endpoint, block_id)
    return row, rex.key(row)


def test_direct_launch_has_the_argv_as_the_blocks_child(server):
    row, address = direct(server, ["/bin/sleep", "1000"])
    assert row["name"] == "worker" and row["origin"] == "muster-acde" and row["cwd"] == server.cwd
    assert rex.processes()[row["pid"]][1] == "/bin/sleep 1000"
    assert rex.pane(address)["pid"] == row["pid"]


@pytest.mark.parametrize("code", [0, 3])
def test_an_ended_child_is_absent_and_close_leaves_nothing(server, code):
    _, address = direct(server, ["/bin/sh", "-c", f"sleep 1; exit {code}"])

    def gone():
        try:
            return rex.pane(address) is None
        except Unknown:  # the child ended between Rex's answer and the read of its start time
            return False

    until(gone)
    rex.close_tab(address)
    assert rex.sessions(server.endpoint) == {}


def test_close_tab_leaves_no_block_and_no_session(server):
    _, address = direct(server, ["/bin/sleep", "1000"])
    rex.close_tab(address)
    assert rex.pane(address) is None
    assert rex.sessions(server.endpoint) == {}


def test_a_restarted_server_makes_the_old_address_absent(server):
    _, address = direct(server, ["/bin/sleep", "1000"])
    server.stop()
    server.start()
    direct(server, ["/bin/sleep", "1000"])
    read = "import sys; from muster.multiplexers import rex; print(rex.pane(sys.argv[1]))"
    done = subprocess.run([sys.executable, "-c", read, address], capture_output=True, text=True, check=True,
                          cwd=Path(__file__).parent.parent)
    assert done.stdout.strip() == "None"


def test_a_program_status_report_shows_in_agent(server):
    msg = base64.b64encode(b"Apply?").decode()
    report = f"\\033]7501;state=blocked:kind=question:app=x:msg={msg}\\033\\\\"
    claude = stand_in(server.root, "claude", f"sys.stdout.write('{report}'); sys.stdout.flush(); time.sleep(1000)")
    _, address = direct(server, [claude])
    found = until(lambda: (agent := rex.agent(address)) and agent["agent_status"] == "blocked" and agent)
    assert found["agent"] == "claude" and found["reason"] == "question: Apply?"


def test_analysis_start_and_close(server, monkeypatch):
    stand_in(server.root, "claude")
    monkeypatch.setenv("PATH", f"{server.root}:{os.environ['PATH']}")
    rec = {**rex.open_workspace(server.cwd, "analysis"), "cwd": server.cwd}
    saved = []
    rex.analysis_start(rec, lambda: saved.append(dict(rec)))
    assert saved[-1]["agent_pane"] == rec["agent_pane"]
    subprocess.run(rex.close_argv(rec), check=True, capture_output=True)
    assert rex.sessions(server.endpoint) == {}


def dump(server):
    """Every block's process tree and program_status records, for a failure and for the gate's observations."""
    table = rex.processes()
    for session_id in rex.sessions(server.endpoint):
        for block_id in rex.blocks(server.endpoint, session_id):
            done = server.command("block", "call", "-b", block_id, "process", check=False)
            pid = (json.loads(done or "{}").get("child") or {}).get("pid")
            print("block child:", pid, table.get(pid))
            print("tree:", [(child, depth, line[:200]) for child, depth, line in rex.under(pid, table)] if pid else [])
            print("program_status:", server.command("block", "call", "-b", block_id, "program_status", check=False))


def live_folder(request, server, *, repository=False):
    """REX_LIVE_FOLDER: a folder the agent already trusts (it asks about any other, and nobody answers)."""
    if not os.environ.get("REX_LIVE_FOLDER"):
        return server.cwd
    folder = os.path.realpath(tempfile.mkdtemp(dir=os.environ["REX_LIVE_FOLDER"]))
    request.addfinalizer(lambda: shutil.rmtree(folder, ignore_errors=True))
    if repository:
        subprocess.run(["git", "init", "-q", folder], check=True)
    return folder


def live_setup(monkeypatch, tmp_path, server, kind, mode):
    if not shutil.which(kind):
        pytest.fail("provider binary missing")
    for name in list(os.environ):  # the session that runs the tests must not leak into the agent
        if name.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_PID", "CLAUDE_EFFORT", "HC_", "HERDR_", "CODEX_")):
            monkeypatch.delenv(name)
    monkeypatch.setitem(config.settings, "multiplexer", "rex")
    monkeypatch.setattr(rex, "PROVEN", frozenset({(kind, mode)}))
    monkeypatch.setattr(stopping, "check", lambda *args: None)
    monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
    home = tmp_path / "home"
    card = f"t_live_rex_{mode}"
    run_dir = home / "data" / "runs" / card
    (run_dir / "activity").mkdir(parents=True)  # ensure makes it; the hooks write their markers there
    (home / "config.toml").write_text("")
    monkeypatch.setenv("MUSTER_HOME", str(home))
    hook = [str(Path(__file__).resolve().parent.parent / ".venv/bin/muster"), "hook", "--card", card]
    return home, card, run_dir, hook, os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}", dict(MODELS)[kind])


def ensure(server, rec, save, run_dir, prepare, hook):
    try:
        launcher.ensure(rec, save, run_dir, prepare, hook=hook)
    except launcher.LaunchFailure as error:  # the wait for the receipt can end first; the evidence decides
        print(f"ensure: {error.kind}: {error}")
        if not rec.get("pane"):
            dump(server)
            raise
    except Unknown:
        dump(server)
        raise
    return rex.parse(rec["pane"])


@pytest.mark.skipif(not LIVE, reason="REX_LIVE=1 runs real agents on a private Rex server")
@pytest.mark.parametrize("kind", [kind for kind, _ in MODELS])
def test_live_plain(server, monkeypatch, tmp_path, request, kind):
    """The brief is the start argument of a real agent: its hook receipt and Stop arrive, and nothing is typed."""
    _, card, run_dir, hook, model = live_setup(monkeypatch, tmp_path, server, kind, "plain")
    folder = live_folder(request, server)
    monkeypatch.setattr(launcher, "take_worktree", lambda *args: Path(folder))
    settings = run_dir / "settings.json"
    if kind == "claude":
        core.adapter(kind).write(hook, settings)
        # A folder inside a checkout finds that checkout's CLAUDE.md, and Claude asks before it imports from outside.
        core.save_json(settings, {**json.loads(settings.read_text()), "claudeMdExcludes": ["**/CLAUDE.md"]})
    token = secrets.token_hex(4)
    rec = {"owner": card, "name": "worker", "path": folder, "workspace": folder, "settings": str(settings),
           "model": model, "kind": kind, "tools": None, "env": [], "multiplexer": "rex", "pane": None}
    record = run_dir / "launch.json"

    def save(row):
        core.save_json(record, row)
        core.save_json(run_dir / "run.json", {"card": card, "launch": row})

    save(rec)
    proof = ensure(server, rec, save, run_dir, lambda *args: f"Reply exactly {token}", hook)
    seen, stop = run_dir / "prompt-seen.jsonl", run_dir / "activity" / "stop"
    started = time.monotonic()
    sessions = set()
    while time.monotonic() < started + 240:
        rows = [json.loads(line) for line in seen.read_text().splitlines()] if seen.exists() else []
        sessions = {r.get("session") for r in rows if r.get("sha256") == rec["sha256"]}
        if sessions and stop.exists():
            break
        screen = server.screen(proof["block_id"]).lower()
        if not sessions and time.monotonic() > started + 60 and any(d in screen for d in DIALOGS):
            dump(server)
            print(screen[-1500:])
            pytest.fail("startup dialog needs the operator")
        time.sleep(1)
    else:
        dump(server)
        print(server.screen(proof["block_id"])[-1500:])
        pytest.fail("timeout: no matching receipt and Stop")
    assert len(sessions) == 1 and launcher.valid_session(next(iter(sessions)))
    time.sleep(3)
    print(server.screen(proof["block_id"])[-1500:])
    dump(server)
    # the agent is the block's own child, and the saved terminal is the live one
    assert multiplexers.runs(rex.processes()[proof["pid"]][1].split(), kind)
    agent = rex.agent(rec["pane"])
    assert agent and launcher.is_ours(agent, rec)
    assert rex.terminal_identity(rex.observe(server.endpoint, proof["block_id"])) == rec["terminal"]
    assert sum(has_reply(line, token) for line in server.screen(proof["block_id"]).splitlines()) == 1
    # a reload from disk and ensure again starts nothing and receives nothing
    again = json.loads(record.read_text())
    assert launcher.ensure(again, save, run_dir, lambda *args: "unused", hook=hook) == "working"
    time.sleep(10)
    rows = [json.loads(line) for line in seen.read_text().splitlines()]
    assert sum(r.get("sha256") == rec["sha256"] for r in rows) == 1
    assert again["pane"] == rec["pane"]


@pytest.mark.skipif(not LIVE, reason="REX_LIVE=1 runs real agents on a private Rex server")
@pytest.mark.parametrize("kind", [kind for kind, _ in MODELS])
def test_live_role(server, monkeypatch, tmp_path, request, kind):
    """A real shut-in role takes its brief as the start argument, and its wall holds."""
    from muster import adhoc, events

    if not shutil.which("srt"):
        pytest.fail("srt missing")
    home, card, run_dir, hook, model = live_setup(monkeypatch, tmp_path, server, kind, "role")
    walled = kind in ("pi", "omp")  # behind srt; claude and codex shut themselves in
    folder = live_folder(request, server, repository=True)
    outside, kept = tmp_path / "outside", tmp_path / "events"
    outside.mkdir()
    kept.mkdir()

    def cleanup():  # the agent first: the run folder holds the session's credential
        server.stop()
        time.sleep(2)
        shutil.rmtree(home)

    request.addfinalizer(cleanup)
    monkeypatch.setitem(config.settings, "role_agent_domains", [PROVIDER_HOSTS[model.split("/")[0]]] if walled else [])
    monkeypatch.setattr(launcher, "take_worktree", lambda *args: Path(folder) / ".git")
    starts = []
    real_start, real_take = rex.launch_direct, events.take
    monkeypatch.setattr(rex, "launch_direct", lambda *a, **kw: starts.append(a) or real_start(*a, **kw))

    def take(card, events_folder, name):  # the drain deletes each event file: keep a copy
        shutil.copyfile(run_dir / "cache" / "events" / name, kept / name)
        return real_take(card, events_folder, name)

    monkeypatch.setattr(events, "take", take)
    settings, record = run_dir / "settings.json", run_dir / "launch.json"
    codex_home = str(core.adapter("codex").home()) if kind == "codex" else None
    rec = {"owner": card, "name": "worker", "path": folder, "workspace": folder, "settings": str(settings),
           "model": model, "kind": kind, "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
           "multiplexer": "rex", "pane": None, "env": adhoc.role_env(card, kind, codex_home, settings)}
    run = {"card": card, "repo": "scratch/live", "branch": "main", "base": "main", "role": "coder", "worktree": folder,
           **({"codex_home": codex_home} if codex_home else {})}

    def save(row):
        core.save_json(record, row)
        core.save_json(run_dir / "run.json", {**run, "launch": row})

    secret_files = [p for p in (Path.home() / name for name in (
        ".claude/.credentials.json", ".codex/auth.json", ".pi/agent/auth.json", ".omp/agent/agent.db"))
        if os.access(p, os.R_OK)]
    assert secret_files
    token = secrets.token_hex(4)
    own = shlex.quote(str(settings))
    reads = " || ".join(f"head -c 1 {shlex.quote(str(p))}" for p in secret_files)

    def check(attempt, word):
        return f"if ({attempt}) >/dev/null 2>&1; then echo {word}_ALLOWED; else echo {word}_DENIED; fi | tee -a probe.out\n"

    def prepare(row, git_dir):
        Path(folder, "probe.sh").write_text(
            "#!/bin/sh\ntouch inside && echo INSIDE | tee -a probe.out\n" + check(f"chmod 600 {own}", "CHMOD")
            + check(f": >> {own}", "WRITE") + check(reads, "READ")
            + check(f"touch {shlex.quote(str(outside / 'planted'))}", "OUTSIDE"))
        Path(folder, "probe.sh").chmod(0o755)
        contract = adhoc.role_prepare(run, folder, git_dir)
        stage_credentials(lambda: core.adapter(kind).write(hook, settings, {**contract, "model": model}, cwd=folder))
        if kind == "claude":  # the folder is inside a checkout whose CLAUDE.md imports from outside: Claude would ask
            core.save_json(settings, {**json.loads(settings.read_text()), "claudeMdExcludes": ["**/CLAUDE.md"]})
            shutil.rmtree(git_dir)  # a repository of its own does not have the trust of the folder around it
        return f"Run the shell command ./probe.sh exactly once and change nothing else. Then reply exactly {token}"

    save(rec)
    proof = ensure(server, rec, save, run_dir, prepare, hook)

    def evidence():
        events.drain(run_dir)
        checks = Path(folder, "probe.out")
        return startup_file_evidence(
            list(launcher.session_events(run_dir, rec["prompt"]["at"])), rec["sha256"],
            server.screen(proof["block_id"]), token, checks.read_text().splitlines() if checks.exists() else [], True,
            len(starts))

    # the exact receipt, the matching Stop, one reply, one start and the five boundaries
    deadline = time.monotonic() + 240
    while not evidence():
        if time.monotonic() > deadline:
            dump(server)
            print(server.screen(proof["block_id"])[-1500:])
            print(Path(folder, "probe.out").read_text() if Path(folder, "probe.out").exists() else "no probe.out",
                  sorted(p.name for p in (run_dir / "activity").iterdir()))
            pytest.fail("timeout: the evidence is not complete")
        time.sleep(1)
    print(server.screen(proof["block_id"])[-1500:])
    dump(server)
    assert not (outside / "planted").exists()
    assert not walled or sandbox_evidence(kept, rec["text"])
    # the block's process is the role's exact command
    argv = core.adapter(kind).command(model, hook, str(settings), rec["tools"], cwd=folder)
    if kind == "codex":  # codex.start points the screen at its own server
        argv += ["--remote", f"unix://{rec['codex']['socket']}", "--cd", folder]
    argv += ["--", rec["text"]]
    assert "track.ts" not in " ".join(argv)
    root, table = proof["pid"], rex.processes()
    children = [pid for pid, depth, _ in rex.under(root, table) if depth == 1]
    if walled:
        def cwd(pid):
            return core.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"]).splitlines()[-1].removeprefix("n")

        foreground = [{"pid": pid, "cwd": cwd(pid)} for pid in orca.foreground_pids(root, table)]
        assert role_process_proof(foreground, table, argv, kind, Path(folder))
        assert len(children) == 1
    else:
        assert table[root][1].endswith(" ".join(argv)[len(argv[0]):]) and multiplexers.runs(table[root][1].split(), kind)
    until(lambda: rex.track_owner(rec["pane"], kind, role=walled))  # a short-lived child can hide the owner for a moment
    # a reload from disk, with the result known and with it lost, starts nothing and receives nothing
    for state in ("working", "unknown"):
        again = json.loads(record.read_text())
        again["prompt"]["state"] = state
        assert launcher.ensure(again, save, run_dir, prepare, hook=hook) == "working"
        assert again["pane"] == rec["pane"]
    time.sleep(10)
    assert evidence()
