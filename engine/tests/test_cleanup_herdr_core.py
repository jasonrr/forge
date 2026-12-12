import json
import os

import pytest

import muster.cleanup as cleanup
import muster.config as config
import muster.core as core
from tests.fake_herdr_core import HcWorld
from tests.test_cleanup import (  # noqa: F401 (cleanup_state: the autouse fixture)
    BASE,
    World,
    cleanup_state,
    main,
    standing,
    window,
)


class HcCleanupWorld(World):
    """test_cleanup's World with the worktree in herdr-core: hc, herdr-app, sh, ps, `git worktree list --porcelain`
    and `git rev-parse --path-format=absolute --git-common-dir` go to an HcWorld that holds the same checkout."""

    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        self.herdr = False  # a herdr-recorded worktree: ps is the parent's; discovery still runs through herdr-core
        self.inner = HcWorld(tmp_path / "hc")
        self.inner.worktrees[self.path] = {"branch": self.branch, "clone": str(self.clone),
                                           "git_dir": str(self.git_dir), "workspace": None}
        made = json.loads(self.inner.handle(["herdr-app", "do", "space.new", "--name", "x", "--folder", self.path]))
        self.address = self.inner.term("run-15", self.path, {"muster.path": self.path,
                                                             "herdr.space": made["space"]})
        self.inner.hc_claude(self.address, "done")
        self.card.update(multiplexer="herdr-core", workspace=self.path, launch={})  # launch: status lists the run by it
        self._write_card()

    def run(self, argv, env=None, timeout=300):
        to_inner = (argv[3:6] == ["worktree", "list", "--porcelain"]
                    or argv[3:] == ["rev-parse", "--path-format=absolute", "--git-common-dir"]
                    or argv[0] in ("hc", "herdr-app", "sh") or (not self.herdr and argv[0] == "ps"))
        if to_inner:
            self.calls.append(argv)
            if argv[:2] == ["sh", "-c"] and "worktree remove" in argv[2]:
                self.removed = True
            return self.inner.handle(argv)
        return super().run(argv, env)


def removes(world):
    return [c for c in world.calls if c[:2] == ["sh", "-c"]]


@pytest.fixture
def world(tmp_path, monkeypatch):
    (tmp_path / "hc").mkdir()
    w = HcCleanupWorld(tmp_path)
    monkeypatch.setattr(core, "run", w.run)
    monkeypatch.setattr(core, "subscribe", lambda card, run_card=None: (w.subscribed.append(card),
                                                                      w.run_cards.append(run_card)))
    monkeypatch.setitem(config.settings, "multiplexer", "herdr-core")
    t = [BASE]
    w.t = t
    monkeypatch.setattr(cleanup, "clock", lambda: t[0])
    return w


def test_a_merged_quiet_worktree_is_removed_after_the_window(world):
    window(world)
    assert len(removes(world)) == 1
    assert world.inner.spaces == {}
    assert not [t for t in world.inner.hc.values()
                if t["state"] == "live" and t["labels"].get("muster.path") == world.path]
    assert world.path not in world.inner.worktrees


def test_a_working_agent_keeps_the_worktree(world):
    world.inner.hc[world.address]["status"]["state"] = "working"
    window(world)
    assert removes(world) == []


def test_a_herdr_worktree_is_still_cleaned_after_switching_to_herdr_core(world):
    world.herdr = True
    world.card.pop("multiplexer")
    world.card["workspace"] = "wR"
    world._write_card()
    window(world)
    assert [c for c in world.calls if c[:3] == ["herdr", "worktree", "remove"]] == [
        ["herdr", "worktree", "remove", "--workspace", "wR"]]
    assert removes(world) == []


def test_an_analysis_workspace_closes_only_its_terminal(world, tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    assert main(["open", "--cwd", str(folder), "--label", "notes"]) == 0
    rec = json.loads(next((config.data_dir() / "workspaces").glob("*.json")).read_text())
    assert rec["multiplexer"] == "herdr-core"
    window(world)
    assert rec["pane"] in removes(world)[-1][2]
    assert rec["pane"] not in [t["name"] for t in world.inner.hc.values() if t["state"] == "live"]
    assert world.inner.spaces
    assert any(t["state"] == "live" and t["cwd"] == str(folder) for t in world.inner.hc.values())


@pytest.fixture
def stuck(world, standalone_home, monkeypatch):
    """herdr-core's `git worktree remove` fails each time, in standalone muster (status reads the files)."""
    config.load_file()
    world._write_card()  # into the standalone data folder
    standing(world, "finished")  # status shows a Sandboxed run's rows by its stored state
    inner = world.run

    def run(argv, env=None, timeout=300):
        if argv[:2] == ["sh", "-c"] and "worktree remove" in argv[2]:
            raise core.CommandError("fatal: cannot remove the worktree: busy")
        return inner(argv, env)
    monkeypatch.setattr(core, "run", run)
    return world


def test_a_failed_removal_shows_a_row_until_the_worktree_is_gone(stuck):
    import muster.status as status

    def rows():
        return [p for p in status.snapshot()["problems"] if p["card"] == stuck.card["card"]]

    os.makedirs(stuck.path)
    window(stuck)
    assert len(rows()) == 1 and "worktree remove" in rows()[0]["text"]
    del stuck.inner.worktrees[stuck.path]  # removed by hand
    os.rmdir(stuck.path)
    assert main([]) == 0
    assert rows() == []


def test_a_worktree_git_lists_as_prunable_is_not_checked(world, capsys):
    world.inner.worktrees[world.path]["prunable"] = True  # its folder was deleted by hand
    window(world)
    out = capsys.readouterr().out
    assert removes(world) == [] and "check failed" not in out and world.path not in out


LOCKED = "fatal: cannot remove a locked working tree, lock reason: held\nuse 'remove -f -f' to override or unlock first"


def test_a_locked_worktree_keeps_its_terminals(world, capsys):
    """git refuses a locked worktree (git 2.54: exit 128, even with one --force): muster asks git's listing first."""
    world.inner.worktrees[world.path]["locked"] = "held"  # git's listing says `locked held`
    inner_git = world.inner.git

    def git(where, args):
        if args[:2] == ["worktree", "remove"]:
            raise core.CommandError(f"git worktree remove: exit 128\n{LOCKED}")
        return inner_git(where, args)
    world.inner.git = git
    window(world)
    assert world.path in world.inner.worktrees and removes(world) == []
    live = [t for t in world.inner.hc.values() if t["state"] == "live" and t["labels"].get("muster.path") == world.path]
    assert live, "muster ended the run's terminals before git refused the removal"
    assert "git has the worktree locked (held)" in capsys.readouterr().out
