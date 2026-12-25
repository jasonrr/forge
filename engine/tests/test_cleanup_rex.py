"""Cleanup on Rex: a live agent block keeps its checkout or workspace; one whose program ended does not."""
import json
import subprocess
from argparse import Namespace

import pytest

from muster import cleanup, conflicts, core, runs, track
from muster.multiplexers import NotReady, rex
from tests.test_rex import ADDRESS, BLOCK, Rex

RUN = core.run


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = Rex(monkeypatch, tmp_path)
    monkeypatch.setattr(core, "run", lambda argv, *args, **options: (fake.run if argv[0] == "rex" else RUN)(argv, *args, **options))
    monkeypatch.setattr(cleanup.multiplexers, "configured", lambda: rex)
    return fake


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def checkout(server, monkeypatch, tmp_path):
    """The record of a merged run's checkout, with its agent in a block."""
    clone, tree = tmp_path / "clone", tmp_path / "tree"
    clone.mkdir()
    git(clone, "init", "-q", "-b", "main")
    git(clone, "commit", "-q", "--allow-empty", "-m", "one")
    git(clone, "worktree", "add", "-q", "-b", "fix/x", str(tree))
    monkeypatch.setattr(cleanup, "pull_requests", lambda repo, branch: [
        {"number": 1, "state": "closed", "merged_at": "2026-01-01T00:00:00Z", "base": {"ref": "main"},
         "head": {"ref": branch, "sha": git(tree, "rev-parse", "HEAD"), "repo": {"full_name": repo}}}])
    server.add("muster-ab", BLOCK, 7, cwd=str(tree.resolve()))
    record = cleanup.owned_dir() / "x.json"
    core.save_json(record, {"kind": "coding", "multiplexer": "rex", "repo": "o/r", "clone": str(clone), "branch": "fix/x",
                            "base": "main", "worktree": str(tree.resolve()), "workspace": str(tree.resolve()),
                            "pane": rex.key(ADDRESS)})
    return record, tree


def test_a_live_agent_block_keeps_the_checkout_until_it_exits(server, checkout):
    record, tree = checkout
    [target], failed = cleanup.targets()
    now = cleanup.clock()
    with pytest.raises(NotReady, match="busy"):
        target["check"](now)
    assert not failed and tree.is_dir() and record.exists()
    server.blocks[BLOCK]["exited"] = True
    fingerprint, warning, gate = target["check"](now)
    assert (warning, gate) == (None, None)
    assert cleanup.remove(target, fingerprint, (now, 0), {target["key"]: {}}, False) is False
    assert not tree.exists() and not record.exists()


def test_the_conflict_copy_of_a_live_agent_stays(server, checkout, monkeypatch):
    _, tree = checkout
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    run = {"card": "t_1", "clone": str(tree.parent / "clone"), "worktree": str(tree), "workspace": str(tree), "branch": "fix/x",
           "pane": rex.key(ADDRESS), "launch": {"multiplexer": "rex"}}
    conflicts.remove(run)
    assert tree.is_dir() and "left to cleanup" in said[0]
    server.blocks[BLOCK]["exited"] = True
    conflicts.remove(run)
    assert not tree.exists()


def test_an_analysis_workspace_from_open_to_removal(server, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(rex.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(rex, "track_owner", lambda address, kind, reporter=None, *, role=False: {"pid": 1})
    rec = cleanup.open_one(tmp_path, "analysis")
    record = cleanup.owned_dir() / f"{rec['terminal']}.json"
    assert json.loads(record.read_text()) == rec and rec["multiplexer"] == "rex"
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    assert track.analysis_start(Namespace(terminal=rec["terminal"])) == 0
    saved = json.loads(record.read_text())
    claude = saved["agent_pane"]
    assert saved["pane"] == rec["pane"] and claude != rex.parse(rec["pane"])["block_id"]
    del server.blocks[claude]  # Claude exited cleanly: it starts again beside the same shell
    assert track.analysis_start(Namespace(terminal=rec["terminal"])) == 0
    saved = json.loads(record.read_text())
    assert saved["pane"] == rec["pane"] and saved["agent_pane"] != claude
    [target], _ = cleanup.targets()
    with pytest.raises(NotReady):
        target["check"](cleanup.clock())
    server.blocks[saved["agent_pane"]]["exited"] = True
    now = cleanup.clock()
    fingerprint, *_ = target["check"](now)
    server.failures[("kill",)] = (0, "")  # the session stays although the command succeeded
    cleanup.remove(target, fingerprint, (now, 0), {target["key"]: {}}, False)
    assert record.exists()
    server.failures.clear()
    cleanup.remove(target, fingerprint, (now, 0), {target["key"]: {}}, False)
    assert not record.exists() and server.sessions == {}


def test_a_workspace_closed_by_hand_drops_its_record(server, tmp_path):
    cleanup.open_one(tmp_path, "analysis")
    server.sessions.clear()
    assert cleanup.targets() == ([], False)
    assert not list(cleanup.owned_dir().glob("*.json"))


def test_quiet_and_close_refuse_what_they_cannot_name(server):
    with pytest.raises(NotReady, match="server"):
        rex.quiet("/tmp/work", address=None)
    with pytest.raises(NotReady):
        rex.close_argv({"pane": rex.key(ADDRESS), "terminal": "muster-analysis-ab"})


def test_remove_uses_git_worktree_removal(monkeypatch):
    monkeypatch.setattr(rex.core, "run", lambda argv: "/tmp/repo/.git\n")
    assert rex.remove_argv("/tmp/work", "/tmp/work", False) == ["git", "-C", "/tmp/repo/.git", "worktree", "remove", "/tmp/work"]


def test_detect_asks_the_named_multiplexer(monkeypatch, capsys):
    asked = []
    for module in (rex, cleanup.multiplexers.get("tmux")):
        monkeypatch.setattr(module, "discover", lambda kind, reporter, name=module.NAME: asked.append(name) or f"{name}:x")
    args = {"detect": True, "agent": "claude", "reporter": 7, "cwd": None}
    assert track.track(Namespace(**args, multiplexer="rex")) == 0
    assert track.track(Namespace(**args, multiplexer=None)) == 0
    assert asked == ["rex", "tmux"] and capsys.readouterr().out.split() == ["rex:x", "tmux:x"]
