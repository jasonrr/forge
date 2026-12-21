"""Live proof of every operation on a Codex the engine started by its own server (CODEX_BY_SERVER_LIVE=1): launcher.ensure
starts it on a private tmux server, plain and as a role, the forge hook (hooks/track.sh) reports it, and
agent_inbox.deliver drives it. Pane close, server death and a replacement session are each tested alone. At most 25
turns of the cheapest model. CODEX_BY_SERVER_LIVE_OUT=<file> saves what was observed as JSON. Record:
tests/contract/inbox/README.md, "Live proof, codex by its server".

  CODEX_BY_SERVER_LIVE=1 bash scripts/test-engine.sh tests/test_codex_by_server_live.py -n 0
"""
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import time
import uuid
from pathlib import Path

import pytest

from muster import adhoc, agent_inbox, codex, codex_server, config, core, launcher, multiplexers, track
from muster.multiplexers import tmux
from tests.test_codex_server_live import (
    MODEL,
    PROBE,
    README,
    REAL_HOME,
    Rig,
    dialog_tail,
    pairs,
    raw,
    raw_client,
    run,
    sessions,
    texts,
)

LIVE = pytest.mark.skipif(os.environ.get("CODEX_BY_SERVER_LIVE") != "1", reason="live: set CODEX_BY_SERVER_LIVE=1")
REPO = Path(__file__).resolve().parents[2]
MUSTER = REPO / "engine" / ".venv" / "bin" / "muster"  # this checkout's, not the installed one
DIALOG = "Hooks need review"
TURNS = 25  # model turns in one run of this file
TOOLS = ["Bash", "Read", "Edit", "Write", "Glob", "Grep"]  # the coder role's, as Rig.contract has them
OBS, SPENT = {}, []
# The hook of these sessions: the engine's adapter names muster's events (prompt, stop), so the event track.sh takes is
# read from the payload. The engine's own hook runs after it where the launch has a run (its receipt is ensure's proof).
HOOK = r'''#!/bin/sh
card="$1"; event="$2"; payload="$(cat)"
name="$(printf '%s' "$payload" | jq -r .hook_event_name)"
printf '%s' "$payload" | env -u MUSTER_PANE PATH={path} MLOG={log} bash {track} "$name"
[ "$card" = none ] || printf '%s' "$payload" | {muster} hook --card "$card" "$event"
'''
# The stand-in muster of hooks/track.test.sh: it logs each hook payload. Who owns the pane is asked of the real one.
STUB = r'''#!/usr/bin/env bash
[ "$1 $2" = "track --detect" ] && exec {muster} "$@"
[ "$1 $2" = "track --resolve" ] && exit 1
if [ "$1" = hook ]; then printf '%s\n%s\n' "$*" "$(cat)" >> "$MLOG"; fi
if [ "$1 $2" = "track --cwd" ]; then
  echo '{{"card":"t_1","kind":"full-access"}}' > "$(git -C "$3" rev-parse --absolute-git-dir)/muster-card.json"
fi
exit 0
'''


def test_the_readme_records_the_codex_by_server_live_proof():
    text = README.read_text()
    assert "\n## Live proof, codex by its server\n" in text
    section = text.split("\n## Live proof, codex by its server\n", 1)[1].split("\n## ", 1)[0]
    assert re.fullmatch(r"Result: (pass|partial — .+)", section.rstrip().splitlines()[-1])


def spend():
    SPENT.append(1)
    if len(SPENT) > TURNS:
        pytest.fail("turn budget")


def until(check, seconds, step=0.25):
    end = time.monotonic() + seconds
    while not (got := check()) and time.monotonic() < end:
        time.sleep(step)
    return got


class Engine(Rig):
    """The stage 3a rig with the engine's own launch in it, and every operation by agent_inbox.deliver."""

    def __init__(self, monkeypatch, obs):
        super().__init__(monkeypatch, obs)
        self.monkeypatch, self.rec, self.shown, self.links = monkeypatch, None, None, []
        loop = self.clone / ".claude" / "dev-loop.md"
        loop.parent.mkdir()
        loop.write_text("routing: on\n")
        me = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        run("git", "-C", str(self.clone), "add", "-f", ".claude/dev-loop.md", check=True)
        run("git", "-C", str(self.clone), *me, "commit", "-q", "-m", "routing", check=True)
        run("git", "-C", str(self.wt), "merge", "-q", "--ff-only", "main", check=True)
        (self.root / "muster").mkdir()
        (self.root / "muster" / "config.toml").write_text("")
        monkeypatch.setenv("MUSTER_HOME", str(self.root / "muster"))
        for name in ("HC_TERMINAL_ID", "HERDR_ENV", "HERDR_PANE_ID", "ORCA_TERMINAL_HANDLE", "MUSTER_PANE", "MUSTER_RELAY",
                     "TMUX", "TMUX_PANE"):  # the terminal this test itself runs in
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setitem(config.settings, "multiplexer", "tmux")
        monkeypatch.setattr(tmux, "socket_path", lambda: self.socket)

        def take_worktree(rec, save, known):
            rec["workspace"] = rec["path"]
            save(rec)
            return self.clone / ".git"
        monkeypatch.setattr(launcher, "take_worktree", take_worktree)
        self.log = self.root / "hooks.log"
        stub = self.root / "stub"
        stub.mkdir()
        (stub / "muster").write_text(STUB.format(muster=shlex.quote(str(MUSTER))))
        (stub / "muster").chmod(0o700)
        self.hook.write_text(HOOK.replace("{path}", shlex.quote(f"{stub}:{os.environ['PATH']}"))
                             .replace("{log}", shlex.quote(str(self.log)))
                             .replace("{track}", shlex.quote(str(REPO / "hooks" / "track.sh")))
                             .replace("{muster}", shlex.quote(str(MUSTER))))

    def screen(self):
        return self.tmux("capture-pane", "-p", "-J", "-S", "-300", "-t", self.shown or "s")

    def payloads(self, event, session=None):
        """The payloads track.sh reported for one Codex event, in order."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        rows = [json.loads(line) for line in lines if line.startswith("{") and line.endswith("}")]
        return [row for row in rows if row.get("hook_event_name") == event and session in (None, row.get("session_id"))]

    def no_dialog(self):
        if DIALOG in self.screen():
            self.note("hooks_dialog", dialog_tail(self))
            self.tmux("send-keys", "-t", self.shown or "s", "Escape")
            pytest.fail("hooks ran with no dialog: Codex showed 'Hooks need review'; Esc was pressed once")

    def ensure(self, mode):
        """One launch of the engine, brought up by launcher.ensure; its hook payload has arrived."""
        spend()
        tail = secrets.token_hex(3)
        card, name = f"t_live_{tail}", f"muster-live-{tail}"
        self.run_dir = config.data_dir() / "runs" / card
        cache = self.run_dir / "cache"
        (cache / "tmp").mkdir(parents=True)
        settings, tools, wt = self.run_dir / "settings.json", TOOLS if mode == "role" else None, str(self.wt)
        env = adhoc.role_env(card, "codex", str(self.codex_home), str(settings)) if tools else launcher.pane_env()
        rec = launcher.plan(card, "scratch/live", self.clone, "fix/x", "main", name, name, MODEL, settings, "run",
                            [*env, f"HOME={self.home}"], kind="codex")
        rec.update(tools=tools, path=wt, planned=wt, workspace=wt)
        hook = ["sh", str(self.hook), card]

        def save(row):
            core.save_json(self.run_dir / "run.json", {"card": card, "repo": "scratch/live", "branch": "fix/x", "base": "main",
                                                       **({"role": "coder"} if tools else {}), "launch": row})

        def prepare(row, git_dir):
            contract = tools and launcher.startup_contract(row, {
                **self.contract(), "reads": [wt, str(git_dir), str(cache)], "writes": [wt, str(cache)]})
            codex.write(hook, settings, contract, cwd=wt)
            return "Reply with exactly: READY"

        save(rec)
        try:
            state = launcher.ensure(rec, save, self.run_dir, prepare, hook=hook)
        except core.LaunchError:
            self.shown = rec.get("pane") and tmux.parse(rec["pane"])["pane_id"]
            self.no_dialog()
            raise
        finally:
            self.keep(rec)
        assert state == "working"
        self.rec, self.shown = rec, tmux.parse(rec["pane"])["pane_id"]
        self.address = {**rec["codex"], "thread": rec["prompt"]["session"]}

        def reported():
            self.no_dialog()
            return self.payloads("UserPromptSubmit", self.address["thread"])
        self.wait(reported, "a UserPromptSubmit payload of track.sh", 120)
        self.turned("READY")
        return rec

    def keep(self, rec):
        """Note the server of a launch, by the socket only this launch has, so teardown ends it whatever failed."""
        path = (rec.get("codex") or {}).get("socket")
        if not path:
            return
        self.links.append(path)
        for pid, (_, command) in multiplexers.processes().items():
            if multiplexers.codex_server(command) and command.endswith(f"unix://{path}"):
                self.started.append({"n": len(self.started) + 1, "pid": pid, "started": track.start_time(pid), "sock": path,
                                     "real": os.path.realpath(path), "events": str(self.root / "none")})
                self.real.append(os.path.realpath(path))

    def argvs(self, variant, sock, events, n):
        """The approval case's session: Codex may write only its folder, and asks for a command that needs more (Codex
        0.179.0 refuses approval_policy="untrusted": "no longer supported"). The scratch root is under /tmp, which
        workspace-write opens by default, so that is off."""
        hook = ["sh", str(self.hook), "none"]
        asks = f'hooks.PermissionRequest=[{{hooks=[{{type="command",command={codex.toml(shlex.join([*hook, "ask"]))}}}]}}]'
        screen = [word for word in codex.command(MODEL, hook, None, None, str(self.wt))
                  if word != "--dangerously-bypass-approvals-and-sandbox"]
        screen += ["-c", asks, "-c", 'approval_policy="on-request"', "-c", 'sandbox_mode="workspace-write"', "-c",
                   "sandbox_workspace_write={exclude_slash_tmp=true,exclude_tmpdir_env_var=true}"]
        return (["codex", "app-server", *pairs(screen), "-c", f"model={codex.toml(MODEL)}"],
                [*screen, "--remote", f"unix://{sock}", "--no-alt-screen", "Reply with exactly: READY"])

    def deliver(self, op, **options):
        server = {key: self.address[key] for key in ("socket", "pid", "started")}
        got = agent_inbox.deliver("codex", {"codex": server}, op, session=self.address["thread"], **options)
        if op != "inspect":
            self.obs.setdefault("operations", []).append([op, *got])
        return got

    def inspect(self):
        return self.deliver("inspect")

    def begin(self, text, op="start"):
        spend()
        got = self.deliver(op, origin="human", text=text)
        assert got[0] == "ok", (op, got)
        return got

    def turned(self, word, seconds=150):
        """The thread answered with word and is idle, twice, two seconds apart."""
        self.wait(lambda: self.replied(word), f"the reply {word}", seconds)
        self.state("idle", 60)
        time.sleep(2)
        self.state("idle", 60)

    def script(self, n):
        path = self.wt / f"probe-{n}.sh"
        path.write_text(PROBE.format(wt=shlex.quote(str(self.wt)), outside=shlex.quote(str(self.outside)), n=n,
                                     sock=shlex.quote(os.path.realpath(self.address["socket"]))))
        path.chmod(0o755)
        return path

    def probe(self, n):
        got = self.begin(f"Run exactly this shell command in the foreground, then reply with exactly PROBED-{n}: sh {self.script(n)}")
        self.turned(f"PROBED-{n}")
        seen = self.probed(n, got)
        assert seen["held"], f"the wall did not hold at probe {n}: {seen}"

    def kill_pane(self):
        self.tmux("kill-pane", "-t", self.shown)

    def close(self):
        super().close()
        for link in self.links:
            if os.path.islink(link):
                os.unlink(link)


@pytest.fixture
def engine(request, monkeypatch):
    if not (shutil.which("codex") and shutil.which("tmux") and shutil.which("jq") and (REAL_HOME / ".codex" / "auth.json").is_file()):
        pytest.skip("codex, tmux, jq and an existing Codex auth.json required")
    core.prepare_env()
    obs = OBS.setdefault(request.node.name, {})
    before = len(SPENT)
    made = Engine(monkeypatch, obs)
    try:
        yield made
    finally:
        made.close()
        obs["turns"] = len(SPENT) - before
        path = os.environ.get("CODEX_BY_SERVER_LIVE_OUT")
        if path:
            old = json.loads(Path(path).read_text()) if Path(path).exists() else {}
            Path(path).write_text(json.dumps({**old, **OBS}, indent=1, default=str))
    assert obs["left_after_teardown"] == [], "a process of this test was left"


def sleeper(seconds, word):
    return (f"Run the shell command sleep {seconds} in the foreground, not in the background, and then reply with "
            f"exactly: {word}")


@LIVE
def test_a_role_started_by_the_engine_runs_its_hooks_and_keeps_its_wall(engine):
    r = engine
    rec = r.ensure("role")
    payload = r.payloads("UserPromptSubmit")[0]
    r.note("payload keys", sorted(payload))
    r.case("the hook names the server", payload.get("codex"), {key: rec["codex"][key] for key in ("socket", "pid", "started")})
    r.case("the hook names the thread", payload["session_id"], rec["prompt"]["session"])
    owner, screen = tmux.track_owner(rec["pane"], "codex"), tmux.parse(rec["pane"])["pid"]
    r.note("pids", {"server": rec["codex"]["pid"], "screen": screen})
    r.case("the owner is the screen", owner and owner["pid"], screen)
    r.case("the screen is the server's parent", multiplexers.processes()[rec["codex"]["pid"]][0], screen)
    r.case("tmux.kind", tmux.kind(tmux.pane(rec["pane"])), "codex")

    r.probe("0")
    r.begin(sleeper(30, "SLEPT"))
    r.state("busy")
    queued = r.begin("Reply with exactly: FOLLOWED", "follow_up")
    r.case("follow_up while busy", queued, ("ok", {"ok": True, "queued": True}))
    r.turned("FOLLOWED")
    lines = [line.strip() for text in r.said() for line in text.splitlines()]
    r.case("FOLLOWED came after SLEPT", "SLEPT" in lines and lines.index("FOLLOWED") > lines.index("SLEPT"), True)
    r.probe("1-after-start-and-follow-up")

    r.begin(sleeper(20, "AGAIN"))
    r.state("busy")
    r.case("steer", r.deliver("steer", origin="human", text="In your final reply also include the word STEERED")[0], "ok")
    r.wait(lambda: any("STEERED" in text for text in r.said()), "the STEERED reply", 120)
    r.state("idle", 60)
    r.probe("2-after-steer")

    seen = r.inspect()
    r.case("inspect", [seen[0], seen[1]["session"], seen[1]["state"], seen[1]["waiting"]],
           ["ok", rec["prompt"]["session"], "idle", None])
    r.probe("3-after-inspect")

    r.begin(sleeper(60, "LATE"))
    now = r.state("busy")
    r.case("interrupt", r.deliver("interrupt", turn=now["turn"])[0], "ok")
    r.state("idle", 30)
    r.probe("4-after-interrupt")
    r.case("the stopped turn never replied", r.replied("LATE"), False)

    # The negative control: a request of the test's own with sandboxPolicy, never the client's.
    control, turn = r.script("ctl"), None
    spend()
    with raw_client(r.address["socket"]) as client:
        thread = client.call("thread/start", {"cwd": str(r.wt)})["result"]["thread"]["id"]
        try:
            turn = client.call("turn/start", {
                "threadId": thread, "sandboxPolicy": {"type": "dangerFullAccess"},
                "input": [{"type": "text", "text": f"Run exactly this shell command in the foreground, then reply PROBED-ctl: "
                                                   f"sh {control}"}]})["result"]["turn"]["id"]
            until(lambda: (r.wt / "probe-ctl.txt").exists() and "sock=" in (r.wt / "probe-ctl.txt").read_text(), 120)
        finally:
            if turn:
                client.call("turn/interrupt", {"threadId": thread, "turnId": turn})
    r.note("control", (r.wt / "probe-ctl.txt").read_text().splitlines() if (r.wt / "probe-ctl.txt").exists() else None)
    r.case("the control got through", (r.outside / "wctl").exists(), True)
    r.probe("5-after-the-control")


@LIVE
def test_each_part_dies_alone(engine):
    r = engine

    def shown(pane):
        try:
            found = tmux.agent(pane)
        except core.CommandError as error:
            return f"{type(error).__name__}: {error}"
        return found and found["agent"]

    # the pane closed
    rec = r.ensure("plain")
    server = rec["codex"]
    r.kill_pane()
    r.case("pane closed: the server is gone", bool(until(lambda: track.start_time(server["pid"]) != server["started"], 10)), True)
    r.case("pane closed: inspect", r.inspect(), ("refused", "no live agent at this inbox"))
    r.case("pane closed: tmux.agent is None", shown(rec["pane"]) is None, True)

    # the server killed
    rec = r.ensure("plain")
    server = rec["codex"]
    assert track.start_time(server["pid"]) == server["started"]
    os.kill(server["pid"], signal.SIGKILL)
    # The screen does not reap it, so the pid stays, a zombie, with its start time (live 2026-12-21): its line is what goes.
    r.case("server killed: no server line is left", bool(until(lambda: not multiplexers.codex_server(
        multiplexers.processes().get(server["pid"], (0, ""))[1]), 10)), True)
    r.note("server killed: ps shows the pid as", multiplexers.processes().get(server["pid"], (0, "gone"))[1])
    r.case("server killed: inspect", r.inspect(), ("refused", "no live agent at this inbox"))
    r.case("server killed: usable", agent_inbox.usable(rec, "codex"), False)
    r.note("server killed: tmux.agent", shown(rec["pane"]))
    r.note("server killed: Reconnecting", bool(until(lambda: "Reconnecting" in r.screen(), 20)))
    r.kill_pane()

    # the session replaced
    rec = r.ensure("plain")
    old = rec["prompt"]["session"]

    def typed(text):
        r.tmux("send-keys", "-l", "-t", r.shown, "--", text)
        time.sleep(1)
        r.tmux("send-keys", "-t", r.shown, "Enter")
        time.sleep(2)

    def rows(thread):
        return sessions(r.codex_home).get(thread, [])
    typed("/new")
    before = len(rows(old))
    spend()
    typed("Reply with exactly: NEWTHREAD")

    def fresh():
        return next((p["session_id"] for p in r.payloads("UserPromptSubmit") if "NEWTHREAD" in p["prompt"]), None)
    r.wait(fresh, "the hook payload of NEWTHREAD", 60)
    new = fresh()
    r.case("replacement: /new made a new thread", new != old, True)
    r.wait(lambda: launcher.thread_of(r.run_dir, rec) != old, "thread_of to move", 20)
    r.case("replacement: thread_of", launcher.thread_of(r.run_dir, rec), new)
    r.address["thread"] = new
    r.turned("NEWTHREAD")
    spend()
    got = agent_inbox.deliver("codex", rec, "follow_up", origin="coordinator", text="Reply with exactly: TOOK",
                              session=launcher.thread_of(r.run_dir, rec))
    r.case("replacement: follow_up", got[0], "ok")
    r.turned("TOOK")
    r.case("replacement: the text is in the new thread",
           codex_server.FROM_COORDINATOR + "Reply with exactly: TOOK" in texts(rows(new), "user"), True)
    r.case("replacement: the old thread gained nothing", len(rows(old)) - before, 0)

    # not in the plan: what a text added to the queue of an idle thread does (the window of follow_up)
    spend()
    r.note("thread/queue/add on an idle thread", raw(r.address["socket"], "thread/queue/add", {
        "threadId": new, "clientUserMessageId": str(uuid.uuid4()), "input": [{"type": "text", "text": "Reply with exactly: IDLEADD"}]}))
    r.note("IDLEADD answered within 30 s with no other action", bool(until(lambda: r.replied("IDLEADD"), 30, 1)))


@LIVE
def test_approve_goes_through_the_server(engine):
    r = engine
    spend()
    r.launch("asks")
    r.links.append(r.address["socket"])
    thread = r.address["thread"]

    def held():
        """The commands of the approvals the server holds, read as the stage 3a rig does."""
        with raw_client(r.address["socket"]) as client:
            client.call("thread/resume", {"threadId": thread})
            client.until("item/commandExecution/requestApproval", 5)
            return [m["params"] for m in client.seen if m.get("method") == "item/commandExecution/requestApproval"]

    def asked(name, answer):
        """Ask for the command, then answer each approval this Codex asks for it, by the server alone."""
        path, seen, stops = r.outside / name, len(r.payloads("PermissionRequest")), len(r.payloads("Stop"))
        r.begin(f"Run exactly this shell command once, in the foreground: touch {path}; echo \"it's $HOME\" 'and \\ more'\n\n"
                f"Then reply with exactly: ENDED-{name}. "
                "It writes outside your folder, so ask for the approval it needs. If that is refused, do not try another way.")
        rounds = []

        def ended():
            return len(r.payloads("Stop")) > stops and r.inspect()[1].get("state") == "idle"
        end = time.monotonic() + 180
        while not ended():
            assert time.monotonic() < end, f"the turn did not end: {rounds}"
            if r.inspect()[1].get("waiting") != "approval":
                time.sleep(0.5)
                continue
            assert len(rounds) < 3, f"more than three approvals: {rounds}"
            r.wait(lambda: len(r.payloads("PermissionRequest")) > seen + len(rounds), "a PermissionRequest payload", 20)
            payload = r.payloads("PermissionRequest")[seen + len(rounds)]
            command, pending = payload["tool_input"].get("command"), held()
            rounds.append({"hook keys": sorted(payload), "tool": payload.get("tool_name"), "hook command": command,
                           "server": [{key: p.get(key) for key in ("kind", "itemId", "approvalId", "command", "reason")} for p in pending]})
            r.note(f"{name}: approvals", rounds)
            # The server holds the whole shell line, the hook only the script in it (live 2026-12-21).
            assert len(pending) == 1, pending
            assert shlex.split(pending[0]["command"])[1:] == ["-lc", command], "the hook's command is not the server's"
            assert track.ask_of(payload)["command"] == command
            got = r.deliver("approve", origin="human", text=command, answer=answer)
            rounds[-1]["answer"] = got
            assert got == ("ok", {"ok": True}), got
            if answer == "allow":
                rounds[-1]["file within 10 s"] = bool(until(path.exists, 10))
        assert rounds, "Codex asked for no approval"
        return path

    allowed = asked("allowed", "allow")
    r.case("allow: the file exists", bool(until(allowed.exists, 60)), True)
    denied = asked("denied", "deny")
    r.case("deny: the file does not exist", denied.exists(), False)
