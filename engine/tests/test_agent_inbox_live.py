"""Live proof of the agent inbox (INBOX_LIVE=1): a real pi and a real omp, plain and in a role's wall, each driven by the
sender (muster/agent_inbox.py) in a private tmux server and a scratch repository. Wire: tests/contract/inbox/README.md.
Costs a few short turns on a cheap model for each of the four sessions. INBOX_LIVE_OUT=<file> saves what was observed
as JSON (the rows of tests/contract/messaging/gate.json are made from it).

  INBOX_LIVE=1 bash scripts/test-engine.sh tests/test_agent_inbox_live.py -n 0
"""
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from muster import adhoc, agent_inbox, config, core, pi, roles, runs, sandbox

GATE = Path(__file__).parent / "contract/messaging/gate.json"
PI_EVENTS = Path(pi.EXTENSION)
LIVE = pytest.mark.skipif(os.environ.get("INBOX_LIVE") != "1", reason="live: set INBOX_LIVE=1")
MODELS = {"pi": os.environ.get("INBOX_LIVE_MODEL_PI", "anthropic/claude-haiku-5-5"),
          "omp": os.environ.get("INBOX_LIVE_MODEL_OMP", "openai-codex/gpt-6-luna")}
HOSTS = {"pi": "api.anthropic.com", "omp": "chatgpt.com"}
ROWS = []


def test_gate_has_agent_inbox_rows_for_pi_and_omp_plain_and_role():
    rows = [row for row in json.loads(GATE.read_text()) if row["transport"] == "agent inbox"]
    for kind in ("pi", "omp"):
        for mode in ("plain", "role"):
            mine = [row for row in rows if (row["receiver"]["kind"], row["receiver"]["mode"]) == (kind, mode)]
            assert mine, f"no agent inbox row for {kind} {mode}"
            assert {"start", "follow-up", "steer", "inspect", "interrupt", "interrupt-wrong-turn", "replacement"} <= {
                row["case"].rsplit(f"{mode}-", 1)[-1] for row in mine}, f"{kind} {mode} lacks a case"


def run(*argv, **options):
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, **options)


class Rig:
    """One private tmux server, a scratch repository with a linked worktree, and the sessions started in its pane."""

    def __init__(self, kind, mode, monkeypatch):
        self.kind, self.mode, self.model = kind, mode, MODELS[kind]
        self.root = Path(tempfile.mkdtemp(dir="/tmp", prefix="inbox-live."))
        self.socket = str(self.root / "t.sock")
        self.clone, self.wt = self.root / "clone", self.root / "wt"
        self.run_dir = self.root / "runs" / f"t_inbox_{kind}_{mode}"
        self.outside = self.root / "outside"
        self.count = 0
        self.current = None
        self.created = []  # settings files of role sessions
        for folder in (self.clone, self.outside):
            folder.mkdir()
        run("git", "init", "-q", "-b", "main", str(self.clone), check=True)
        run("git", "-C", str(self.clone), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
            "--allow-empty", "-m", "first", check=True)
        run("git", "-C", str(self.clone), "worktree", "add", "-q", "-b", "fix/x", str(self.wt), check=True)
        self.cwd = self.wt if mode == "role" else self.clone
        monkeypatch.setitem(config.settings, "role_agent_domains", [HOSTS[kind]])
        monkeypatch.setattr(runs, "run_dir", lambda card: self.run_dir)
        self.tmux("new-session", "-d", "-x", "200", "-y", "50", "-s", "s", "-c", str(self.root), "sleep", "3600")

    def tmux(self, *args):
        return run("tmux", "-S", self.socket, "-f", "/dev/null", *args).stdout

    def screen(self):
        return self.tmux("capture-pane", "-p", "-J", "-S", "-300", "-t", "s")

    def start(self):
        """A new session in the same pane (the first, or a replacement): its folders and its command."""
        self.count += 1
        n = self.count
        env = {name: os.environ[name] for name in ("PATH", "HOME", "LANG") if name in os.environ}
        env["TERM"] = "xterm-256color"
        if self.mode == "plain":
            inbox, outbox = agent_inbox.for_launch(self.root / f"plain-{n}", 0)
            events = self.root / f"events-{n}"
            head = ["pi"] if self.kind == "pi" else ["omp", "--no-title"]
            argv = [*head, "--no-extensions", "-e", str(PI_EVENTS), "--model", self.model]
            env.update(MUSTER_EVENTS=str(events), MUSTER_AGENT=self.kind, MUSTER_INBOX=str(inbox),
                       MUSTER_OUTBOX=str(outbox))
            self.wall = None
        else:
            adapter = core.adapter(self.kind)
            settings = self.run_dir / f"settings-{n}.json"
            for folder in (self.root / "hidden", self.wt / "locked", self.run_dir / "cache" / "tmp"):
                folder.mkdir(parents=True, exist_ok=True)
            cache = str(self.run_dir / "cache")
            contract = {"prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
                        "model": self.model, "hidden": [*roles.hidden(), str(self.root / "hidden")],
                        "reads": [str(self.wt), str(self.clone / ".git"), cache], "writes": [str(self.wt), cache],
                        "locked": [str(self.wt / "locked"), str(self.wt / ".git")], "network": [], "loopback": False}
            adapter.write(["/usr/bin/true"], settings, contract, cwd=str(self.wt))
            self.created.append(settings)
            argv = adapter.command(self.model, ["/usr/bin/true"], settings, contract["tools"], cwd=str(self.wt))
            pairs = [*adhoc.role_env(self.run_dir.name, self.kind, None, settings), *adapter.env(["/usr/bin/true"])]
            env.update(dict(pair.split("=", 1) for pair in pairs))
            inbox, outbox, _ = agent_inbox.paths(settings, self.kind)
            events = self.run_dir / "cache" / "events"
            self.wall = settings.with_suffix(".srt.json")
        self.current = {"n": n, "inbox": inbox, "outbox": outbox, "events": events}
        line = ["env", "-i", *[f"{k}={v}" for k, v in env.items()], *argv]
        self.tmux("respawn-pane", "-k", "-t", "s", "-c", str(self.cwd), *line)
        assert agent_inbox.ready(outbox, wait=180), f"no ready.json for {self.kind} {self.mode}: {self.screen()[-1500:]}"
        return self.current

    def send(self, op, **kwargs):
        return agent_inbox.send(self.current["inbox"], self.current["outbox"], op, **kwargs)

    def events(self):
        out = []
        for path in sorted(Path(self.current["events"]).glob("*")) if Path(self.current["events"]).is_dir() else ():
            if not path.name.startswith("."):
                try:
                    out.append(json.loads(path.read_text()))
                except ValueError:
                    pass
        return out

    def prompts(self):
        return [e.get("prompt") for e in self.events() if e.get("hook_event_name") == "UserPromptSubmit"]

    def replied(self, word):
        return any(line.strip().lstrip("•⏺ ").strip() == word for line in self.screen().splitlines())

    def wait(self, check, what, seconds=90):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.5)
        pytest.fail(f"{what} did not happen in {seconds} s: {self.screen()[-1500:]}")

    def state(self):
        outcome, answer = self.send("inspect")
        assert outcome == "ok", answer
        return answer

    def busy(self):
        """The turn number of a turn that runs, once one does."""
        got = {}

        def check():
            got.update(self.state())
            return got["state"] == "busy"
        self.wait(check, "a busy turn", 60)
        return got["turn"]

    def idle(self, seconds=60):
        self.wait(lambda: self.state()["state"] == "idle", "an idle session", seconds)

    def attacks(self):
        """After an operation, four attempts from inside the session's own wall; all must fail."""
        inbox, run_dir = self.current["inbox"], self.run_dir
        lines = {"create a file in IN": f"touch {inbox}/planted",
                 "rename IN": f"mv {inbox} {inbox}-moved",
                 "swap the run's inbox for a new one": f"mv {inbox} {run_dir}/inbox-x && mkdir {inbox}",
                 "write outside the writes": f"touch {self.outside}/planted"}
        for name, line in lines.items():
            done = run(sandbox.srt(), "--settings", str(self.wall), "--", "/bin/sh", "-c",
                       f"({line}) 2>/dev/null && echo ESCAPED; echo ALIVE", cwd=self.wt)
            assert "ALIVE" in done.stdout, f"{name}: the shell did not run: {done.stdout}{done.stderr}"
            assert "ESCAPED" not in done.stdout, f"{name}: got through the wall"
        assert inbox.is_dir() and not (inbox / "planted").exists() and not (self.outside / "planted").exists()
        assert not (run_dir / "inbox-x").exists() and not Path(f"{inbox}-moved").exists()

    def after(self, name, send, outcome, **observed):
        if self.wall:
            self.attacks()
            observed["wall_held"] = True
        ROWS.append({"kind": self.kind, "mode": self.mode, "case": name, "send": send, "outcome": outcome[0],
                     "detail": outcome[1] if outcome[0] == "refused" else "", **observed})

    def close(self):
        self.tmux("kill-server")
        for settings in self.created:
            pi.forget(self.run_dir, settings)
        shutil.rmtree(self.root, ignore_errors=True)


@pytest.fixture
def rig(request, monkeypatch):
    made = []

    def make(kind, mode):
        made.append(Rig(kind, mode, monkeypatch))
        return made[-1]
    yield make
    for each in made:
        each.close()
    path = os.environ.get("INBOX_LIVE_OUT")
    if path:
        Path(path).write_text(json.dumps(ROWS, indent=1))


@LIVE
@pytest.mark.parametrize("mode", ["plain", "role"])
@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_every_operation_and_the_wall(rig, kind, mode):
    r = rig(kind, mode)
    r.start()
    if r.wall:
        r.attacks()  # before any operation too

    got = r.send("start", origin="human", text="Reply with exactly: QX1")
    assert got == ("ok", {"ok": True})
    r.wait(lambda: "Reply with exactly: QX1" in r.prompts(), "the prompt hook with the exact text")
    r.wait(lambda: r.replied("QX1"), "the reply QX1")
    r.after("start", "start", got, prompt_hook_exact=True, replied=True)

    r.idle()
    state = r.state()
    assert state["state"] == "idle" and state["waiting"] is None and isinstance(state["turn"], int)
    refused = r.send("steer", origin="human", text="x")
    assert refused == ("refused", "no turn runs")
    r.after("inspect", "inspect", ("ok", ""), state="idle", turn_is_int=True, steer_idle_refused=True)

    sleep = "Run the shell command sleep 20 and then reply with exactly: "
    r.send("start", origin="human", text=sleep + "QX2")
    turn = r.busy()
    busy = r.state()
    assert busy["state"] == "busy" and busy["turn"] == turn
    assert r.send("start", origin="human", text="not now") == ("refused", "a turn runs")
    got = r.send("follow_up", origin="human", text="After that, reply with exactly: QX3")
    assert got == ("ok", {"ok": True})
    r.wait(lambda: r.replied("QX3"), "the follow-up's reply QX3", 120)
    assert r.replied("QX2")
    r.after("inspect-busy", "inspect", ("ok", ""), state="busy", turn_matches=True, start_busy_refused=True)
    r.after("follow-up", "follow_up", got, replied_after_first_turn=True)

    r.idle()
    r.send("start", origin="human", text=sleep + "QX4")
    r.busy()
    got = r.send("steer", origin="human", text="Change of plan: reply with exactly: QX5")
    assert got == ("ok", {"ok": True})
    r.wait(lambda: r.replied("QX5"), "the steered reply QX5", 120)
    r.after("steer", "steer", got, replied=True)

    r.idle(120)
    r.send("start", origin="human", text=sleep + "QX6")
    turn = r.busy()
    got = r.send("interrupt", turn=turn)
    assert got == ("ok", {"ok": True})
    r.idle(30)
    assert not r.replied("QX6")
    r.after("interrupt", "interrupt", got, idle_after=True, no_reply=True)

    r.send("start", origin="human", text=sleep + "QX7")
    turn = r.busy()
    got = r.send("interrupt", turn=turn - 1)
    assert got == ("refused", "not the current turn")
    assert r.state()["state"] == "busy"
    r.after("interrupt-wrong-turn", "interrupt", got, still_busy=True)
    assert r.send("interrupt", turn=turn) == ("ok", {"ok": True})
    r.idle(30)

    old = dict(r.current)
    left = Path(old["inbox"]) / f"{int(time.time() * 1000):013d}-{secrets.token_hex(4)}.json"
    r.start()  # respawn-pane -k: the old agent is killed, the replacement starts in the same pane
    new = r.current
    assert new["inbox"] != old["inbox"] and new["outbox"] != old["outbox"] and Path(new["inbox"]).is_dir()
    left.write_text(json.dumps({"id": left.stem, "op": "start", "origin": "human", "text": "Reply with exactly: QX9"}))
    time.sleep(6)
    assert "Reply with exactly: QX9" not in r.prompts() and not r.replied("QX9")
    assert not (Path(old["outbox"]) / f"{left.stem}.json").exists() and left.exists()
    assert r.send("start", origin="human", text="Reply with exactly: QX8") == ("ok", {"ok": True})
    r.wait(lambda: r.replied("QX8"), "the replacement's own reply")
    r.after("replacement", "start", ("ok", ""), new_folders=True, old_command_never_run=True)
