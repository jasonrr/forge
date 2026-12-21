"""Live proof of the engine's Codex start on every multiplexer (CODEX_START_LIVE=1): launcher.ensure starts a real Codex
with its own server and its brief as the start argument, plain and as a role; the ownership checks read it idle and in a
tool call; then its screen ends and close_session ends what it left. Two short turns of the cheapest model for each case.
CODEX_START_LIVE_OUT=<file> saves what was observed as JSON. Record: tests/contract/launch/codex-server-start.md.

  CODEX_START_LIVE=1 bash scripts/test-engine.sh tests/test_codex_start_live.py -n 0
"""
import json
import os
import pwd
import secrets
import shutil
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from muster import adhoc, agent_inbox, codex, config, core, launcher, multiplexers, redact, roles, stopping, track
from muster.multiplexers import herdr, herdr_core, orca, tmux
from muster.multiplexers.herdr import api as REAL_API
from tests.live_helpers import herdr_session, stage_credentials
from tests.test_herdr_core_live import until

pytestmark = pytest.mark.skipif(os.environ.get("CODEX_START_LIVE") != "1", reason="set CODEX_START_LIVE=1")
MODEL = os.environ.get("CODEX_START_LIVE_MODEL", "gpt-6-luna")
REAL_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
REAL_RUN = core.run  # kept before a fixture points core.run at a named herdr session
MUSTER = str(Path(__file__).resolve().parent.parent / ".venv/bin/muster")  # this checkout's, not the installed one
ORCA_CLONE = REAL_HOME / ".cache" / "muster-orca-live" / "muster-live"  # tests/test_orca_live.py's: Orca has no "repo rm"
BRIEF = "Reply with the word ready and nothing else."
TOOL_TURN = "Run sleep 5 in the shell, then reply done."
DIALOG = "Hooks need review"
TYPES = {"send", "send-text", "send-keys", "keys", "prompt", "run", "start"}  # the words of a command that types


def git(*argv):
    subprocess.run(["git", *map(str, argv)], check=True, capture_output=True)


def typed(argv):
    """A command that types into a terminal, or presses a key there."""
    argv = list(map(str, argv))
    if argv[0] == "tmux":
        return any("send-keys" in word or "paste-buffer" in word for word in argv)
    if argv[0] == "hc":
        return argv[1] in ("send", "keys")
    if argv[0] == "orca":
        return argv[1:3] == ["terminal", "send"]
    return argv[0] == "herdr" and argv[1] in ("pane", "agent") and argv[2] in TYPES


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def tree(pid):
    """{pid: start text} of a process and everything under it."""
    table = multiplexers.processes()
    found = {each: track.start_time(each) for each in (pid, *(p for p, _, _ in multiplexers.under(pid, table))) if each in table}
    return {each: started for each, started in found.items() if started}


class World:
    """One multiplexer with a scratch clone, a scratch home and login, and the launches this test makes in it."""

    def __init__(self, name, root, clone, monkeypatch):
        self.name, self.root, self.clone, self.monkeypatch = name, root, clone, monkeypatch
        self.adapter = multiplexers.get(name)
        self.home, self.codex_home = root / "home", root / "home" / ".codex"
        self.codex_home.mkdir(parents=True, mode=0o700)
        stage_credentials(shutil.copyfile, REAL_HOME / ".codex" / "auth.json", self.codex_home / "auth.json")
        (self.codex_home / "auth.json").chmod(0o600)
        (root / "muster").mkdir()
        (root / "muster" / "config.toml").write_text("")
        monkeypatch.setenv("MUSTER_HOME", str(root / "muster"))
        monkeypatch.setenv("CODEX_HOME", str(self.codex_home))  # HOME stays: herdr, hc and orca find their apps by it
        monkeypatch.setitem(config.settings, "multiplexer", name)
        monkeypatch.setitem(config.settings, "worktrees", str(root / "worktrees"))
        self.sent, self.rec, self.mine, self.workspace = [], None, {}, None
        inner = core.run

        def recorded(argv, *args, **kwargs):
            if typed(argv):
                self.sent.append(list(map(str, argv[:3])))
            return inner(argv, *args, **kwargs)
        monkeypatch.setattr(core, "run", recorded)

    def launch(self, tools):
        """A launch record as adhoc.launch_run builds it, brought up by launcher.ensure. Returns (record, state)."""
        tail = secrets.token_hex(3)
        card, branch, name = f"t_live_{tail}", f"fix/muster-live-{tail}", f"muster-live-{tail}"
        self.run_dir = config.data_dir() / "runs" / card
        (self.run_dir / "cache" / "tmp").mkdir(parents=True)
        settings = self.run_dir / "settings.json"
        env = (launcher.pane_env() if tools is None else adhoc.role_env(card, "codex", str(self.codex_home), str(settings)))
        env = [*env, f"HOME={self.home}", *([f"CODEX_HOME={self.codex_home}"] if tools is None else [])]
        rec = launcher.plan(card, "scratch/live", self.clone, branch, "main", name, name, MODEL, settings, "run", env, kind="codex")
        rec["tools"] = tools
        self.rec = rec
        hook = [MUSTER, "hook", "--card", card]

        def save(row):
            core.save_json(self.run_dir / "run.json", {"card": card, "repo": "scratch/live", "branch": branch, "base": "main",
                                                       **({"role": "coder"} if tools else {}), "launch": row})

        def prepare(row, git_dir):
            path, cache = row["path"], str(self.run_dir / "cache")
            contract = tools and {"prompt": "role-coder", "tools": tools, "model": MODEL, "hidden": roles.hidden(),
                                  "reads": [path, str(git_dir), cache], "writes": [path, cache], "locked": [path + "/.git"],
                                  "network": [], "loopback": False, "codex_home": str(self.codex_home)}
            if contract:
                contract = launcher.startup_contract(row, contract)
            codex.write(hook, settings, contract, cwd=path)
            return BRIEF

        save(rec)
        return rec, launcher.ensure(rec, save, self.run_dir, prepare, hook=hook)

    def screen(self):
        pane = self.rec["pane"]
        if self.name == "tmux":
            proof = tmux.parse(pane)
            return tmux.native(proof["socket"], "capture-pane", "-p", "-t", proof["pane_id"])
        if self.name == "orca":
            return "\n".join(orca.result("terminal", "read", "--terminal", orca.live(pane)["handle"], "--screen")["terminal"]["tail"])
        return self.adapter.screen(pane)

    def decline(self):
        """Esc, once, in a dialog."""
        pane = self.rec["pane"]
        if self.name == "tmux":
            proof = tmux.parse(pane)
            tmux.native(proof["socket"], "send-keys", "-t", proof["pane_id"], "Escape")
        elif self.name == "orca":
            orca.result("terminal", "send", "--terminal", orca.live(pane)["handle"], "--interrupt")
        else:
            self.adapter.press(pane, "esc")

    def screen_pid(self):
        """The Codex screen by the multiplexer's own evidence: its session, or for Orca, whose session never names a
        process, its ownership check."""
        if self.name == "orca":
            owner = orca.track_owner(self.rec["pane"], "codex")
            return owner and (owner["pid"], owner["started"])
        present, identity = self.adapter.session(self.rec)
        return present is True and identity and (identity["pid"], identity["started"])

    def quiet(self):
        """The evidence of a quiet workspace, as cleanup reads it. tmux's own refuses every pane that has an agent, so its
        idle check is the ownership check."""
        path, pane = self.rec["path"], self.rec["pane"]
        if self.name == "tmux":
            return tmux.quiet(self.rec["workspace"], address=pane)
        return herdr.quiet(self.rec["workspace"], path) if self.name == "herdr" else self.adapter.quiet(self.rec["workspace"])

    def idle(self):
        """None when the workspace is quiet, else why not."""
        try:
            if self.name == "tmux":
                return None if tmux.track_owner(self.rec["pane"], "codex") else "track_owner: None"
            self.quiet()
        except (multiplexers.NotReady, core.CommandError) as error:
            return f"{type(error).__name__}: {error}"
        return None

    def note(self):
        """Every process of this launch: the ones that name its socket, and all under them."""
        socket = (self.rec.get("codex") or {}).get("socket")
        for pid, (_, command) in multiplexers.processes().items():
            if socket and socket in command and pid != os.getpid():
                self.mine.update(tree(pid))

    def close(self):
        """End what this test started and nothing else: its pane by its own address, its processes by pid and start time."""
        if self.rec:
            self.note()
            try:
                if self.rec.get("pane") and self.adapter.pane(self.rec["pane"]):
                    self.adapter.close_tab(self.rec["pane"])
            except (core.CommandError, multiplexers.NotReady) as error:
                print("LIVE close_tab:", type(error).__name__)
            for sign in (signal.SIGTERM, signal.SIGKILL):
                for pid, started in self.mine.items():
                    if track.start_time(pid) == started:
                        os.kill(pid, sign)
                until(lambda: not any(track.start_time(p) == s for p, s in self.mine.items()), 5)
            if self.name == "orca" and self.rec.get("workspace"):
                core.run(orca.remove_argv(self.rec["workspace"], self.rec["path"], True))
                git("-C", self.clone, "branch", "-D", self.rec["branch"])


@contextmanager
def scratch(name):
    """A folder of this test's own and a clone with an origin in it (Orca: the clone it knows already)."""
    root = Path(tempfile.mkdtemp(prefix="cxl.", dir="/tmp")).resolve()
    try:
        clone = root / "muster-live"
        if name == "orca":
            clone = ORCA_CLONE
            if not clone.is_dir() or len(orca.git_worktrees(clone)) != 1:
                pytest.skip("Orca's scratch clone (tests/test_orca_live.py) is missing or in use")
        else:
            git("init", "-q", "--bare", "-b", "main", root / "origin.git")
            git("clone", "-q", root / "origin.git", clone)
            git("-C", clone, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "first")
            git("-C", clone, "push", "-q", "origin", "HEAD:main")
            git("-C", clone, "remote", "set-head", "origin", "main")
        yield root, clone
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if root.exists():  # a process of the test wrote while the folder went
            time.sleep(2)
            shutil.rmtree(root)


@pytest.fixture
def world(request, monkeypatch):
    core.prepare_env()
    name = request.param
    if not (REAL_HOME / ".codex" / "auth.json").is_file() or not shutil.which("codex"):
        pytest.skip("codex and its login are required")
    probe = {"herdr-core": ["herdr-app", "status"], "orca": ["orca", "status", "--json"]}.get(name)
    if probe and subprocess.run(probe, capture_output=True).returncode:
        pytest.skip(f"not shown: {' '.join(probe)} failed")
    with scratch(name) as (root, clone):
        made = None

        def make():
            nonlocal made
            made = World(name, root, clone, monkeypatch)
            return made
        try:
            if name == "tmux":
                label = f"muster-live-{os.getpid()}"
                server = ["tmux", "-L", label, "-f", "/dev/null"]
                env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "TMUX_TMPDIR")}
                subprocess.run([*server, "new-session", "-d", "-x", "200", "-y", "50", "sleep", "3600"], env=env, check=True)
                socket = subprocess.run([*server, "display-message", "-p", "#{socket_path}"], env=env, check=True,
                                        capture_output=True, text=True).stdout.strip()
                monkeypatch.setattr(tmux, "socket_path", lambda: socket)
                try:
                    yield make()
                finally:
                    try:
                        if made:
                            made.close()
                    finally:
                        made = None
                        subprocess.run([*server, "kill-server"], env=env, capture_output=True)
                        Path(socket).unlink(missing_ok=True)  # a killed server leaves its file
            elif name == "herdr":
                with herdr_session(root) as (_, run, _restart):
                    def routed(argv, env=None, timeout=300, **options):
                        if argv[0] != "herdr":
                            return REAL_RUN(argv, env=env, timeout=timeout, **options)
                        done = run(*argv[1:], check=False, timeout=timeout)
                        if done.returncode:
                            raise core.CommandError(f"{' '.join(argv[:3])}: exit {done.returncode}\n{done.stderr}")
                        return done.stdout
                    monkeypatch.setattr(core, "run", routed)
                    monkeypatch.setattr(herdr, "api", REAL_API)
                    monkeypatch.setattr(herdr, "clock", time.time)
                    monkeypatch.setattr(herdr, "sleep", time.sleep)
                    try:
                        yield make()
                    finally:
                        if made:
                            made.close()
                        made = None
            else:
                if name == "herdr-core":  # the terminal stays out of the person's window: no space is made there
                    monkeypatch.setattr(herdr_core, "space", lambda path: None)
                else:
                    monkeypatch.setattr(orca, "ROOT", "~/orca/workspaces")  # Orca decides the real path
                yield make()
        finally:
            if made:
                made.close()


@pytest.mark.parametrize("tools", [None, ["Read"]], ids=["plain", "role"])
@pytest.mark.parametrize("world", ["tmux", "herdr", "herdr-core", "orca"], indirect=True)
def test_codex_starts_with_its_server_and_its_server_ends_with_it(world, tools):
    facts = {}
    try:
        prove(world, tools, facts)
        facts["result"] = "pass"
    finally:
        print("LIVE", world.name, "role" if tools else "plain", json.dumps(facts, indent=1))
        out = os.environ.get("CODEX_START_LIVE_OUT")
        if out:
            with open(out, "a") as file:
                file.write(json.dumps({"case": [world.name, "role" if tools else "plain"], **facts}) + "\n")


def prove(world, tools, facts):
    # 1. the start delivers the brief, and nothing is typed (Orca: its start line only)
    try:
        rec, state = world.launch(tools)
    except (core.CommandError, core.LaunchError) as error:
        facts["ensure"] = f"{type(error).__name__}: {redact.secrets(str(error))[:400]}"
        if world.rec.get("pane"):
            try:
                shown = world.screen()
                facts["screen"] = [redact.secrets(line) for line in shown.splitlines() if line.strip()][-12:]
                if DIALOG in shown:
                    world.decline()
                    facts["dialog"] = "Hooks need review: Esc pressed once"
            except (core.CommandError, multiplexers.NotReady) as unread:
                facts["screen"] = type(unread).__name__
        raise
    world.note()
    facts["ensure"] = state
    assert state == "working"
    assert rec["prompt"]["initial"] is True and rec["prompt"]["session"]
    facts["typed after ensure"] = world.sent[:]
    assert world.sent == ([["orca", "terminal", "send"]] if world.name == "orca" else [])

    # 2. the multiplexer names it
    facts["agent"] = world.adapter.agent(rec["pane"])["agent"]
    assert facts["agent"] == "codex"

    # 3. the hooks ran, with no dialog
    receipts = list(launcher.receipts(world.run_dir, rec["sha256"], rec["prompt"]["at"]))
    facts["receipts"] = len(receipts)
    dialog = DIALOG in world.screen()
    facts["dialog"] = dialog
    if dialog:
        world.decline()
        pytest.fail("Codex showed 'Hooks need review'; Esc was pressed once")
    assert len(receipts) == 1

    # 4. the server's incarnation is in the record
    server = rec["codex"]
    facts["codex keys"] = sorted(server)
    assert server["socket"] and server["pid"] and track.start_time(server["pid"]) == server["started"]

    # 5. idle: owned and quiet; in a tool call: not quiet
    def deliver(op, **options):  # the thread is named here: launcher.thread_of is a later task of the plan
        return agent_inbox.deliver("codex", rec, op, session=rec["prompt"]["session"], **options)

    def settled():
        outcome, answer = deliver("inspect")
        return outcome == "ok" and answer["state"] == "idle"
    assert until(settled, 60), deliver("inspect")
    assert until(lambda: world.idle() is None, 30), world.idle()
    facts["idle"] = "track_owner names one codex" if world.name == "tmux" else "quiet passes"
    found = world.screen_pid()
    assert found, "the multiplexer names no Codex screen"
    screen, started = found
    table = multiplexers.processes()
    assert table[server["pid"]][0] == screen and multiplexers.codex_server_child(server["pid"], table)
    facts["screen"] = "the server's parent"
    assert agent_inbox.usable(rec, "codex")

    facts["follow_up"] = deliver("follow_up", origin="human", text=TOOL_TURN)[0]
    assert facts["follow_up"] == "ok"

    def sleeping():
        return next((pid for pid, _, command in multiplexers.under(server["pid"], multiplexers.processes())
                     if command.split()[-2:] == ["sleep", "5"] and multiplexers.program(command) == "sleep"), None)
    tool = until(sleeping, 90)
    assert tool, "no sleep 5 under the server"
    world.note()
    with pytest.raises(multiplexers.NotReady) as refused:
        world.quiet()
    facts["tool call"] = str(refused.value)[:160]
    facts["sleep still ran after quiet"] = alive(tool)
    assert facts["sleep still ran after quiet"]
    assert until(settled, 90), deliver("inspect")
    assert until(lambda: world.idle() is None, 30), world.idle()
    facts["idle again"] = True
    world.note()
    assert len(world.sent) == (world.name == "orca")

    # 6. the screen ends alone; its server is no inbox, and closing the session ends it
    assert track.start_time(screen) == started
    os.kill(screen, signal.SIGTERM)
    assert until(lambda: track.start_time(screen) != started, 15), "the screen did not end"
    time.sleep(2)
    stays = track.start_time(server["pid"]) == server["started"]
    facts["server after the screen ended"] = (f"alive, parent {multiplexers.processes()[server['pid']][0]}" if stays else "ended")
    facts["pane after the screen ended"] = "stays" if world.adapter.pane(rec["pane"]) else "gone"
    if facts["pane after the screen ended"] == "stays":
        assert facts["server after the screen ended"] == "alive, parent 1"
    else:  # the pane went with its screen, and the hangup of its terminal ends the server (the probe's F1)
        assert not stays
    assert agent_inbox.usable(rec, "codex") is False
    facts["inspect"] = deliver("inspect")
    assert facts["inspect"] == ("refused", "no live agent at this inbox")
    assert until(lambda: world.adapter.session(rec)[0] is False, 20), "the multiplexer still sees the session"
    stopping.close_session(rec)
    assert until(lambda: not alive(server["pid"]), 5), "the server outlived close_session"
    facts["server after close_session"] = "gone"
    assert until(lambda: not os.path.lexists(server["socket"]), 5), "the socket link stayed"
    facts["link after close_session"] = "gone"
