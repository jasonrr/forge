"""Each tmux route opens by kind and mode, only with live evidence. Offline: no tmux server is started."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from muster import config, core, launcher, multiplexers, progress, relay, roles, stopping, track
from muster.multiplexers import Refused, tmux

KINDS = ("claude", "codex", "pi", "omp")
ROLE_TEXT = "tmux role delivery has not been proven"
TERMINAL = {"socket": "/tmp/socket", "server_pid": 100, "server_started": "s", "pane_id": "%1", "pid": 200, "started": "p"}
PANE = tmux.key(TERMINAL)


class World:
    """A tmux whose one pane really runs the start argv, with a stand-in for the agent's program that saves its arguments."""

    def __init__(self, tmp_path, monkeypatch):
        self.dir, self.starts, self.saved, self.at_start = tmp_path, [], {}, None
        self.terminal, self.alive = TERMINAL, True
        self.out = tmp_path / "argv.json"
        for kind in KINDS:
            program = tmp_path / kind
            server = ("if sys.argv[1:2] == ['app-server']:\n"  # codex.start's server: binds its socket, then ends
                      f"    json.dump(sys.argv, open({str(tmp_path / 'server.json')!r}, 'w'))\n"
                      "    import socket, time\n"
                      "    socket.socket(socket.AF_UNIX).bind(sys.argv[-1][len('unix://'):])\n"
                      "    time.sleep(2)\n"
                      "    sys.exit(0)\n") if kind == "codex" else ""
            program.write_text(f"#!{sys.executable}\nimport json, sys\n{server}"
                               f"json.dump(sys.argv, open({str(self.out)!r}, 'w'))\n")
            program.chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
        monkeypatch.setattr(stopping, "check", lambda card: None)
        monkeypatch.setattr(launcher, "take_worktree", lambda *args: tmp_path)
        monkeypatch.setattr(progress, "activity", lambda card: tmp_path / "activity")
        monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
        monkeypatch.setattr(launcher, "codex_listener", lambda path: (os.getpid(), "p"))
        monkeypatch.setattr(tmux, "socket_path", lambda: "/tmp/socket")
        monkeypatch.setattr(tmux, "launch_direct", self.launch)
        monkeypatch.setattr(tmux, "observe", lambda *args, **kwargs: self.row())
        monkeypatch.setattr(tmux, "recover_direct", lambda rec: self.row())
        monkeypatch.setattr(tmux, "agent", lambda *args, **kwargs: self.agent())
        monkeypatch.setattr(tmux, "guarded_send", lambda *args, **kwargs: pytest.fail("typed into a pane"))
        now = [0.0]
        monkeypatch.setattr(launcher, "receipt_clock", lambda: now[0])
        monkeypatch.setattr(launcher, "receipt_sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))

    def row(self):
        return {**TERMINAL, "workspace_id": str(self.dir), "name": "worker", "origin": "100/%1/200"}

    def agent(self):
        return {"agent": self.kind, "name": "worker", "cwd": str(self.dir), "foreground_cwd": str(self.dir),
                "agent_status": "unknown", "terminal": self.terminal} if self.alive else None

    def launch(self, socket, cwd, argv, **kwargs):
        self.at_start = json.loads(json.dumps(self.saved))
        subprocess.run(argv, check=True)
        self.starts.append(json.loads(self.out.read_text()))
        return "%1"

    def save(self, rec):
        self.saved = json.loads(json.dumps(rec))

    def rec(self, kind, tools=None):
        self.kind = kind
        if kind == "codex":
            try:
                probe = socket.socket(socket.AF_UNIX)
                probe.bind(str(relay.sockets() / "probe.sock"))
                probe.close()
                (relay.sockets() / "probe.sock").unlink()
            except PermissionError:
                pytest.skip("this sandbox refuses a Unix socket bind")
        settings = self.dir / "settings.json"
        # What each kind's write() saves for a role: pi and omp a whole line behind a wrapper, codex its own options.
        line = {"pi": ["/usr/bin/env", "pi", "--tools", "read"],
                "omp": ["/bin/sh", "-c", multiplexers.SH_WRAPPER, str(self.dir / "omp"), "--tools", "read"]}
        settings.write_text(json.dumps({"argv": line.get(kind, ["-c", "a=1"])}))
        return {"owner": "run", "name": "worker", "path": str(self.dir), "workspace": str(self.dir), "pane": None,
                "model": "m", "settings": str(settings), "kind": kind, "multiplexer": "tmux", "env": [], "tools": tools}

    def ensure(self, rec):
        return launcher.ensure(rec, self.save, self.dir, lambda *args: "the brief", hook=["/bin/true"])

    def receipt(self, rec, at=None):
        launcher.append_receipt(self.dir, {"sha256": rec["sha256"]}, {"session_id": "one"}, at or time.time() + 60)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setitem(config.settings, "multiplexer", "tmux")
    return World(tmp_path, monkeypatch)


def prove(monkeypatch, *routes):
    monkeypatch.setattr(tmux, "PROVEN", frozenset(routes))


def refused_as_today(world, rec):
    with pytest.raises(launcher.LaunchFailure, match="not ready") as caught:
        world.ensure(rec)
    assert caught.value.kind == "busy"
    assert len(world.starts) == 1 and rec["text"] not in world.starts[0]
    assert not rec.get("prompt")


@pytest.mark.parametrize("kind", KINDS)
def test_an_empty_gate_keeps_every_route_shut(world, monkeypatch, kind):
    prove(monkeypatch)
    expected = {"agent": kind, "terminal": TERMINAL}
    with pytest.raises(Refused, match="^tmux: agent readiness and delivery are not yet proven$"):
        tmux.prompt(PANE, "text", expected_agent=expected)
    with pytest.raises(Refused, match="^tmux: queue acceptance is not yet proven$"):
        tmux.queue(PANE, "text", expected_agent=expected)
    assert roles.multiplexer_refusal(kind) == ROLE_TEXT
    rec = world.rec(kind)
    refused_as_today(world, rec)
    rec["prompt"] = {"state": "sending", "at": 1, "initial": True, "terminal": TERMINAL}
    world.receipt(rec)
    assert launcher.delivered(rec, world.dir) is None


def test_a_proven_kind_starts_with_its_brief_and_types_nothing(world, monkeypatch):
    prove(monkeypatch, ("pi", "plain"))
    monkeypatch.setattr(tmux, "prompt", lambda *args, **kwargs: pytest.fail("tmux.prompt called"))
    rec = world.rec("pi")
    start = world.launch

    def launch(*args, **kwargs):
        pane = start(*args, **kwargs)
        assert rec["text"] not in args[2]  # tmux refuses a command over about 16 KB
        world.receipt(rec)
        return pane

    monkeypatch.setattr(tmux, "launch_direct", launch)
    assert world.ensure(rec) == "working"
    assert world.starts[0][-2:] == ["--", rec["text"]]
    assert world.at_start["prompt"]["initial"] is True and world.at_start["prompt"]["state"] == "sending"
    assert world.saved["prompt"]["state"] == "working" and world.saved["prompt"]["terminal"] == TERMINAL
    assert world.ensure(world.saved) == "working"
    assert len(world.starts) == 1


def test_codex_starts_with_its_server_in_one_pane_and_saves_its_address(world, monkeypatch):
    prove(monkeypatch, ("codex", "plain"))
    rec = world.rec("codex")
    start = world.launch

    def launch(*args, **kwargs):
        pane = start(*args, **kwargs)
        world.receipt(rec)
        return pane

    monkeypatch.setattr(tmux, "launch_direct", launch)
    assert world.ensure(rec) == "working"
    socket = world.saved["codex"]["socket"]
    assert Path(socket).parent == relay.sockets() and len(socket.encode()) < 104
    assert world.saved["codex"] == {"socket": socket, "pid": os.getpid(), "started": "p"}
    assert world.starts[0][-6:] == ["--remote", f"unix://{socket}", "--cd", str(world.dir), "--", rec["text"]]
    server = json.loads((world.dir / "server.json").read_text())
    assert server[1] == "app-server" and server[-2:] == ["--listen", f"unix://{socket}"]


def test_a_short_lived_child_at_startup_does_not_end_the_launch(world, monkeypatch):
    prove(monkeypatch, ("claude", "plain"))
    looks = iter([multiplexers.Unknown("tmux: original foreground agent cannot be proven")])

    def recover(rec):
        for error in looks:
            raise error
        return world.row()

    monkeypatch.setattr(tmux, "recover_direct", recover)
    rec = world.rec("claude")
    launch = world.launch
    monkeypatch.setattr(tmux, "launch_direct", lambda *a, **kw: (launch(*a, **kw), world.receipt(rec))[0])
    assert world.ensure(rec) == "working"
    assert len(world.starts) == 1


def test_an_unproved_owner_after_a_start_with_the_brief_is_unknown_delivery(world, monkeypatch):
    prove(monkeypatch, ("pi", "plain"))

    def gone(rec):
        raise multiplexers.NotReady("tmux: pane is gone")

    monkeypatch.setattr(tmux, "recover_direct", gone)
    with pytest.raises(launcher.LaunchFailure) as caught:
        world.ensure(world.rec("pi"))
    assert caught.value.kind == "delivery-unknown"  # "refused" would tell the person that no agent has the brief


def test_a_brief_cannot_look_like_a_second_agent():
    argv = ["node", "/opt/bin/codex", "--", "run", "x", "--", "pi", "now"]
    assert multiplexers.runs(argv, "codex") and not multiplexers.runs(argv, "pi")
    assert multiplexers.runs(["node", "/x/srt", "--settings", "s", "--", "pi", "--", "text"], "pi")


def test_no_receipt_is_unknown_and_never_starts_again(world, monkeypatch):
    prove(monkeypatch, ("pi", "plain"))
    rec = world.rec("pi")
    for _ in range(2):
        with pytest.raises(launcher.LaunchFailure, match="[Ll]ook at the pane") as caught:
            world.ensure(rec)
        assert caught.value.kind == "delivery-unknown" and "--resend" not in str(caught.value)
        assert world.saved["prompt"]["state"] == "unknown"
        rec = world.saved
    with pytest.raises(launcher.LaunchFailure) as caught:
        world.ensure({**rec, "resend": True})
    assert caught.value.kind == "refused"
    assert str(caught.value) == "tmux cannot send a brief again: close the pane and launch again"
    assert "resend" not in world.saved  # a later plain recover can still find a late receipt
    world.receipt(rec)
    assert world.ensure(world.saved) == "working"
    assert len(world.starts) == 1


def test_a_start_that_failed_is_never_repeated(world, monkeypatch):
    def lost(*args, **kwargs):
        world.starts.append("lost")
        raise tmux.Unknown("lost reply")

    prove(monkeypatch, ("pi", "plain"))
    monkeypatch.setattr(tmux, "launch_direct", lost)
    monkeypatch.setattr(tmux, "recover_direct", lambda rec: (_ for _ in ()).throw(tmux.Unknown("uncertain")))
    with pytest.raises(tmux.Unknown, match="lost"):
        world.ensure(world.rec("pi"))
    assert world.saved["prompt"]["state"] == "sending"
    with pytest.raises(tmux.Unknown, match="uncertain"):
        world.ensure(world.saved)
    assert world.starts == ["lost"]


@pytest.mark.parametrize("kind, tools", [("claude", None), ("codex", None), ("omp", None), ("pi", ["Read"])])
def test_one_proven_route_opens_no_other(world, monkeypatch, kind, tools):
    prove(monkeypatch, ("pi", "plain"))
    refused_as_today(world, world.rec(kind, tools))


@pytest.mark.parametrize("kind", KINDS)
def test_a_proven_role_gives_the_brief_to_the_agent_behind_its_wrapper(world, monkeypatch, kind):
    prove(monkeypatch, (kind, "role"))
    for other in KINDS:
        assert roles.multiplexer_refusal(other) == (None if other == kind else ROLE_TEXT)
    rec = world.rec(kind, ["Read"])
    with pytest.raises(launcher.LaunchFailure) as caught:
        world.ensure(rec)
    assert caught.value.kind == "delivery-unknown"
    assert Path(world.starts[0][0]).name == kind and world.starts[0][-2:] == ["--", rec["text"]]
    world.starts.clear()
    refused_as_today(world, world.rec(kind))


def test_a_receipt_counts_only_for_the_original_terminal(world, monkeypatch):
    prove(monkeypatch, ("pi", "plain"))
    rec = {**world.rec("pi"), "pane": PANE, "terminal": TERMINAL, "sha256": "digest",
           "prompt": {"state": "unknown", "at": 1, "initial": True, "terminal": TERMINAL}}
    assert launcher.delivered(rec, world.dir) is None
    world.receipt(rec, 2)
    assert launcher.delivered(rec, world.dir) == "working"
    world.terminal = {**TERMINAL, "pid": 201}
    assert launcher.delivered(rec, world.dir) is None
    world.terminal = TERMINAL
    assert launcher.delivered({**rec, "prompt": {**rec["prompt"], "terminal": None}}, world.dir) is None
    world.alive = False
    assert launcher.delivered(rec, world.dir) is None


@pytest.fixture
def session(monkeypatch):
    """One Full access session in the pane, stopped, as its hooks recorded it."""
    saved = {"session": "one", "agent": "pi", "state": "stopped", "address": {"multiplexer": "tmux", "pane": PANE},
             "native_owner": {"pid": 200, "started": "p"}}
    monkeypatch.setattr(track, "records", lambda: [("t_run", {"card": "t_run"})])
    monkeypatch.setattr(track, "sessions", lambda card: [saved])
    monkeypatch.setattr(track, "reply_to", lambda run, now, session: saved)
    return saved


def test_a_claude_message_on_tmux_is_not_a_typed_queue():
    """Claude takes a message by its inbox on tmux too (test_track_reply.py): no typed route needs the queue proof."""
    assert not tmux.proven("claude", "queue")


def test_a_message_needs_a_proven_kind_and_no_open_dialog(session, monkeypatch):
    prove(monkeypatch, ("pi", "queue"))
    sent = []
    monkeypatch.setattr(tmux, "guarded_send", lambda *args, **kwargs: sent.append((args, kwargs)))
    expected = {"agent": "pi", "terminal": TERMINAL}

    def refuses(expected=expected):
        for send in (tmux.prompt, tmux.queue):
            with pytest.raises(Refused):
                send(PANE, "text", expected_agent=expected)
        assert not sent

    refuses(None)
    refuses({"agent": "pi"})
    refuses({"agent": "codex", "terminal": TERMINAL})
    refuses({"agent": "pi", "terminal": {**TERMINAL, "pid": 201}})  # another process than the one that reported
    for key, value in (("state", "asking"), ("state", "working"), ("session", None), ("ended", True), ("gone", True),
                       ("native_owner", None), ("address", {"multiplexer": "tmux", "pane": "other"})):
        with monkeypatch.context() as patch:
            patch.setitem(session, key, value)
            refuses()
    with monkeypatch.context() as patch:
        patch.setattr(track, "reply_to", lambda *args, **kwargs: None)  # a request is open, or nobody knows
        refuses()
        patch.setattr(track, "reply_to", lambda *args, **kwargs: (_ for _ in ()).throw(tmux.Unknown("ps")))
        refuses()
    with monkeypatch.context() as patch:
        patch.setattr(track, "sessions", lambda card: [session, session])
        refuses()

    assert tmux.prompt(PANE, "text", expected_agent=expected) == "working"
    assert sent == [((PANE, "text"), {"expected_agent": expected})]
    tmux.queue(PANE, "text", expected_agent=expected)
    assert len(sent) == 2


def test_an_uncertain_message_is_not_sent_twice(session, monkeypatch):
    prove(monkeypatch, ("pi", "queue"))
    sent = []

    def lost(*args, **kwargs):
        sent.append(args)
        raise core.CommandError("tmux: submit delivery is uncertain")

    monkeypatch.setattr(tmux, "guarded_send", lost)
    with pytest.raises(core.CommandError, match="uncertain"):
        tmux.prompt(PANE, "text", expected_agent={"agent": "pi", "terminal": TERMINAL})
    assert len(sent) == 1


def test_the_gate_is_exactly_the_recorded_evidence():
    gate = json.loads((Path(__file__).parent / "contract" / "launch" / "gate.json").read_text())["tmux"]
    assert {(kind, mode) for kind, mode in tmux.PROVEN if mode != "queue"} == {
        (kind, mode) for kind in KINDS for mode in ("plain", "role") if gate[kind][mode]["result"] == "pass"}


SRT = "node /opt/homebrew/bin/srt --settings /run/settings.srt.json -- "
ROLE_LINE = {"pi": SRT + "pi --tools read -- brief", "omp": f"{SRT}/bin/sh -c {multiplexers.SH_WRAPPER} /bin/omp --tools read -- brief"}


@pytest.fixture
def owned(monkeypatch):
    """The pane's processes as a table, for the real ownership check."""
    from muster.multiplexers import orca

    table, foreground = {}, []
    row = {**TERMINAL, "pane_id": PANE, "workspace_id": "/work", "cwd": "/work", "name": "worker", "origin": "100/%1/200"}
    monkeypatch.setattr(tmux, "pane", lambda address: row)
    monkeypatch.setattr(tmux, "native", lambda *args: "%1")
    monkeypatch.setattr(tmux, "processes", lambda: table)
    monkeypatch.setattr(multiplexers, "processes", lambda: table)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    monkeypatch.setattr(orca, "foreground_pids", lambda root, processes: foreground or [pid for pid in processes if pid >= root])

    def recover(kind, processes, tools=("Read",), front=()):
        table.clear()
        table.update({100: (1, "tmux"), **processes})
        foreground[:] = front
        return tmux.recover_direct({
            "kind": kind, "tools": tools, "pane": PANE, "terminal": TERMINAL, "name": "worker", "path": "/work",
            "tmux_intent": {"session": "muster-abc", "socket": "/tmp/socket"}})

    return recover


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_role_is_owned_through_its_sandbox_wrapper(owned, kind):
    child = {"pi": "pi", "omp": "/bin/omp --tools read -- brief"}[kind]
    wrapped = {200: (100, ROLE_LINE[kind]), 201: (200, child)}
    assert owned(kind, wrapped)
    assert tmux.agent(PANE)["agent"] == kind
    assert owned(kind, {**wrapped, 202: (201, "bash probe.sh")})
    for processes in (
            {200: (100, ROLE_LINE[kind])},  # no agent yet
            {200: (100, child)},  # a role outside its sandbox
            {**wrapped, 202: (200, "sleep 9")},  # the wrapper runs something else too
            {**wrapped, 202: (201, "codex")},
            {200: (100, f"node other.js --settings /x -- {child}"), 201: (200, child)},
            {200: (100, "zsh"), 201: (200, ROLE_LINE[kind]), 202: (201, child)}):
        with pytest.raises(multiplexers.Unknown):
            owned(kind, processes)
    with pytest.raises(multiplexers.Unknown):
        owned(kind, wrapped, front=[200])  # the agent is not in the foreground


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_plain_agent_behind_a_wrapper_is_still_refused(owned, kind):
    with pytest.raises(multiplexers.Unknown):
        owned(kind, {200: (100, ROLE_LINE[kind]), 201: (200, kind)}, tools=None)
    assert owned(kind, {200: (100, kind)}, tools=None)


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_a_role_with_its_own_sandbox_stays_the_direct_owner(owned, kind):
    assert owned(kind, {200: (100, kind)})
    with pytest.raises(multiplexers.Unknown):
        owned(kind, {200: (100, f"{SRT}{kind}"), 201: (200, kind)})


def test_only_codex_own_file_helper_is_no_second_agent(owned):
    helper = "/opt/homebrew/bin/codex --codex-run-as-fs-helper"  # a walled Codex keeps one for its whole session
    assert owned("codex", {200: (100, "codex -m x -- brief"), 201: (200, helper)})
    assert tmux.agent(PANE)["agent"] == "codex"
    for kind, processes in (
            ("codex", {200: (100, "codex"), 201: (200, helper), 202: (200, "codex")}),  # a real second agent beside it
            ("codex", {200: (100, "codex"), 201: (200, f"{helper} more")}),
            ("codex", {200: (100, "codex"), 201: (200, "codex exec --codex-run-as-fs-helper")}),
            ("codex", {200: (100, "codex"), 201: (200, "zsh"), 202: (201, helper)}),  # not Codex's direct child
            ("codex", {200: (100, "codex"), 201: (200, helper), 202: (201, helper)}),  # a helper has no helper
            ("codex", {200: (100, f"{SRT}codex"), 201: (200, helper)}),  # a wrapper is not Codex
            ("claude", {200: (100, "claude"), 201: (200, helper)})):
        with pytest.raises(multiplexers.Unknown):
            owned(kind, processes)


@pytest.mark.parametrize("kind", KINDS)
def test_the_role_evidence_came_from_the_role_launcher(kind):
    gate = json.loads((Path(__file__).parent / "contract" / "launch" / "gate.json").read_text())["tmux"]
    assert "isolated role launcher was not run" not in gate[kind]["role"]["observation"]


OLD_OBSERVATIONS = ("no credentials", "readiness and hook receipt were not established", "ended before readiness")


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("mode", ("plain", "native"))
def test_the_plain_evidence_was_made_with_a_login(kind, mode):
    row = json.loads((Path(__file__).parent / "contract" / "launch" / "gate.json").read_text())["tmux"][kind][mode]
    assert not any(old in row["observation"] for old in OLD_OBSERVATIONS)
    assert ";" in row["version"]


def test_engine_agents_rules_match_the_gate():
    text = (Path(__file__).parents[1] / "AGENTS.md").read_text()
    section = text.split("## tmux ownership", 1)[1].split("\n## ", 1)[0]
    assert "PROVEN" in section
    assert "Engine prompt delivery and roles remain unsupported" not in section
