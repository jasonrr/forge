"""The launcher on Rex: the real module over a stand-in server whose `rex new` really runs the start line."""
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from muster import core, launcher, multiplexers, progress, stopping
from muster.multiplexers import rex
from tests.test_rex import BLOCK, SERVER, Rex

SECRET = "fake-secret-value"
FORBIDDEN = {"send", "send-key", "write"}


class World(Rex):
    """The checkout of the record is a link: Rex reports the folder that it leads to."""

    def __init__(self, monkeypatch, tmp_path):
        super().__init__(monkeypatch, tmp_path)
        self.dir, self.out, self.saved, self.started = tmp_path, tmp_path / "started.json", {}, []
        self.env, self.lost = {}, False
        (tmp_path / "real").mkdir()
        self.path = tmp_path / "link"
        self.path.symlink_to(tmp_path / "real")
        agent = tmp_path / "claude"
        agent.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                         f"json.dump([sys.argv, dict(os.environ)], open({str(self.out)!r}, 'w'))\n")
        agent.chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
        monkeypatch.setenv("FAKE_SECRET", SECRET)
        for name in ("REX_BLOCK", "REX_BIN_DIR", "REX_SERVER", "REX_OTHER"):
            monkeypatch.setenv(name, "of-muster")
        monkeypatch.setattr(rex, "PROVEN", frozenset({("claude", "plain"), ("claude", "role")}))
        monkeypatch.setattr(multiplexers, "processes", lambda: dict(self.table))
        monkeypatch.setattr(stopping, "check", lambda card: None)
        monkeypatch.setattr(launcher, "take_worktree", self.checkout)
        monkeypatch.setattr(progress, "activity", lambda card: tmp_path / "activity")
        monkeypatch.setattr(progress, "launched", lambda *args, **kwargs: None)
        now = [0.0]
        monkeypatch.setattr(launcher, "receipt_clock", lambda: now[0])
        monkeypatch.setattr(launcher, "receipt_sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))
        self.checkouts = 0

    def checkout(self, *args):
        self.checkouts += 1
        return self.dir

    def answer(self, args):
        if args[0] != "new" or self.failures.get(("new",)):
            return super().answer(args)
        argv = args[args.index("--") + 1:]
        self.at_start = json.loads(json.dumps(self.saved))
        self.mode = stat.S_IMODE(os.stat(argv[3]).st_mode)
        self.file = json.loads(Path(argv[3]).read_text())
        code, out = super().answer(args)
        block = json.loads(out)["initial_windows"][0]["block_ids"][0]
        subprocess.run(argv, check=True, env={"PATH": os.environ["PATH"], "REX_BLOCK": block, "REX_BIN_DIR": "/rex/bin", **self.env})
        self.started.append(json.loads(self.out.read_text()))
        self.table[self.blocks[block]["pid"]] = (1, "claude")
        self.blocks[block]["cwd"] = os.path.realpath(self.blocks[block]["cwd"])
        return (1, "") if self.lost else (code, out)

    def rec(self, **change):
        settings = self.dir / "settings.json"
        settings.write_text("{}")
        return {"owner": "run", "name": "worker", "path": str(self.path), "workspace": str(self.path), "pane": None, "model": "m",
                "settings": str(settings), "kind": "claude", "multiplexer": "rex", "env": ["MUSTER_PANE=1"], "tools": None, **change}

    def save(self, rec):
        self.saved = json.loads(json.dumps(rec))

    def ensure(self, rec):
        return launcher.ensure(rec, self.save, self.dir, lambda *args: "the brief", hook=["/bin/true"])

    def take(self, rec):
        launcher.take_tmux(rec, self.save, ["/bin/true"], rec["env"])

    def news(self):
        return [argv for argv in self.calls if "new" in argv]


@pytest.fixture
def world(monkeypatch, tmp_path):
    made = World(monkeypatch, tmp_path)
    yield made
    for argv in made.calls:
        assert not FORBIDDEN & set(argv[:argv.index("--") if "--" in argv else None]), argv
        assert SECRET not in repr(argv) and "the brief" not in repr(argv)


def test_take_tmux_saves_the_block_of_the_launch(world):
    rec = world.rec(text="the brief")
    world.take(rec)
    intent = world.at_start["rex_intent"]  # saved before the session was made
    assert rex.RUN.fullmatch(intent["session"]) and intent["server"] == SERVER and "tmux_intent" not in world.saved
    assert Path(intent["env_file"]).name == "muster-rex-env-" + intent["session"].removeprefix("muster-")
    assert world.at_start["prompt"] == {**world.at_start["prompt"], "state": "sending", "initial": True}
    assert world.at_start["pane"] is None and world.mode == 0o600 and not Path(intent["env_file"]).exists()
    assert world.saved["pane"].startswith("rex:")
    assert world.saved["identity"] == {**rex.parse(world.saved["pane"]), "pane": world.saved["pane"]}
    assert world.saved["prompt"]["terminal"] == world.saved["terminal"] == rex.parse(world.saved["pane"])
    [(argv, _)] = world.started
    assert argv[-2:] == ["--", "the brief"]
    world.take(rec)  # a later recover adopts it
    assert len(world.news()) == 1


def test_a_plain_agent_gets_its_own_blocks_address_and_none_of_musters(world):
    world.take(world.rec(text="the brief"))
    assert not [name for name in world.file[0] if name.startswith("REX_")]
    _, env = world.started[0]
    assert env["REX_BLOCK"] == next(iter(world.blocks)) and env["REX_BIN_DIR"] == "/rex/bin"
    assert env["REX_SERVER"] == SERVER  # this server gave its block none
    assert "REX_OTHER" not in env and env["FAKE_SECRET"] == SECRET and env["MUSTER_PANE"] == "1"


def test_the_blocks_own_server_address_wins(world):
    world.env["REX_SERVER"] = "unix:///tmp/of-the-block"
    world.take(world.rec(text="the brief"))
    assert world.started[0][1]["REX_SERVER"] == "unix:///tmp/of-the-block"


def test_a_role_gets_no_rex_address_and_nothing_of_musters_environment(world):
    world.take(world.rec(text="the brief", tools=["Read"]))
    _, env = world.started[0]
    assert not [name for name in env if name.startswith("REX_")] and "FAKE_SECRET" not in env


def test_ensure_delivers_the_brief_once_and_reads_its_receipt(world):
    rec = world.rec()
    start = world.answer

    def answer(args):
        done = start(args)
        if args[0] == "new":
            launcher.append_receipt(world.dir, {"sha256": rec["sha256"]}, {"session_id": "one"}, time.time() + 60)
        return done

    world.answer = answer
    assert world.ensure(rec) == "working"
    assert world.ensure(world.saved) == "working"
    assert len(world.started) == 1 and world.started[0][0][-2:] == ["--", rec["text"]]
    assert world.saved["rex_hook"] == ["/bin/true"] and "tmux_hook" not in world.saved


def test_no_receipt_is_unknown_and_resend_is_refused(world):
    with pytest.raises(launcher.LaunchFailure) as caught:
        world.ensure(world.rec())
    assert caught.value.kind == "delivery-unknown"
    with pytest.raises(launcher.LaunchFailure) as caught:
        world.ensure({**world.saved, "resend": True})
    assert (caught.value.kind, str(caught.value)) == (
        "refused", "rex cannot send a brief again: close the pane and launch again")
    assert "resend" not in world.saved and len(world.started) == 1


def test_an_uncertain_start_is_never_replaced(world):
    world.lost = True
    with pytest.raises(rex.Unknown):
        world.ensure(world.rec())
    assert world.saved["rex_intent"] and not world.saved["pane"]
    world.lost = False
    with pytest.raises(rex.Unknown, match="uncertain"):
        world.ensure(world.saved)
    assert len(world.news()) == 1


def test_recovery_removes_the_environment_file_it_saved(world):
    path = world.dir / "muster-rex-env-deadbeef"
    path.write_text(SECRET)
    path.chmod(0o600)
    with pytest.raises(rex.Unknown, match="uncertain"):
        world.take(world.rec(rex_intent={"session": "muster-deadbeef", "server": SERVER, "env_file": str(path)}))
    assert not path.exists()


@pytest.mark.parametrize("kind, tools, mode", [("codex", None, "plain"), ("pi", ["Read"], "role")])
def test_a_kind_with_no_proof_starts_nothing(world, kind, tools, mode):
    rec = world.rec(kind=kind, tools=tools)
    before = sorted(world.dir.rglob("*"))
    with pytest.raises(launcher.LaunchFailure) as caught:
        world.ensure(rec)
    assert (caught.value.kind, str(caught.value)) == ("refused", f"rex has no proven start for {kind} {mode}")
    assert (world.calls, world.checkouts, world.saved) == ([], 0, {})
    assert sorted(world.dir.rglob("*")) == before


def test_a_launch_first_clears_what_ended_agents_left(world):
    world.add("muster-ab", BLOCK, 7)
    world.blocks[BLOCK]["exited"] = True
    world.take(world.rec(text="the brief"))
    assert BLOCK not in world.blocks and list(world.sessions.values()) == [world.saved["rex_intent"]["session"]]


def test_a_failed_sweep_never_fails_a_launch(world, monkeypatch):
    world.add("muster-ab", BLOCK, 7)
    world.failures[("block", "ls", "-s", "session:0")] = (1, "")
    said = []
    monkeypatch.setattr(core, "log", lambda *words: said.append(words))
    world.take(world.rec(text="the brief"))
    assert world.saved["pane"] and "sweep failed" in said[0][1]


def test_a_live_session_with_this_runs_label_is_refused_before_a_start(world):
    """Rex takes a second session of one label, where tmux refuses it."""
    rec = world.rec(text="the brief")
    world.take(rec)
    with pytest.raises(launcher.LaunchFailure, match="already") as caught:
        world.take(world.rec(text="the brief"))
    assert caught.value.kind == "refused" and len(world.started) == 1


def test_a_missing_agent_never_starts_a_replacement(world, monkeypatch):
    monkeypatch.setattr(rex, "agent", lambda *args, **kwargs: None)
    with pytest.raises(launcher.LaunchFailure, match="cannot prove the original rex agent"):
        launcher.take_agent(world.rec(pane="saved"), world.save, [], [])
    assert world.calls == []


def test_an_agent_in_another_checkout_is_not_ours(world):
    agent = {"agent": "claude", "name": "worker", "foreground_cwd": str(world.dir / "real" / "sub")}
    assert launcher.is_ours(agent, world.rec())
    for cwd in (str(world.dir), str(world.dir / "real-other"), ""):
        assert not launcher.is_ours({**agent, "foreground_cwd": cwd}, world.rec())
