"""track: muster track makes the record of a Full access run for a linked worktree."""
import json
import subprocess
import time

import pytest

import muster.adhoc as adhoc
import muster.cli as cli
import muster.core as core
import muster.pipeline as pipeline
import muster.runs as runs
import muster.track as track
from tests import stored
from tests.test_runs import board, clone  # noqa: F401 - fixtures


def sh(*argv):
    return subprocess.run(argv, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def tree(board, tmp_path, monkeypatch):  # noqa: F811
    """A real clone with a linked worktree on feat/x; git runs for real, origin and hermes are the board's."""
    fake = core.run

    def run(argv, env=None, **kw):
        if argv[:1] == ["git"] and argv[3:] != ["remote", "get-url", "origin"]:
            return subprocess.run(argv, check=True, capture_output=True, text=True).stdout \
                if _ok(argv) else _fail(argv)
        if argv[:1] == ["git"]:
            return "git@github.com:o/r.git\n"
        return fake(argv, env=env)

    def _ok(argv):
        return subprocess.run(argv, capture_output=True).returncode == 0

    def _fail(argv):
        raise core.CommandError(f"{' '.join(argv[:3])}: exit 1")
    monkeypatch.setattr(core, "run", run)
    main = tmp_path / "clone"
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    wt = tmp_path / "wt"
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))
    return {"main": main.resolve(), "wt": wt.resolve()}


def test_make_records_the_run(board, tree):
    card = track.make(tree["wt"])
    top = str(tree["wt"])
    made = runs.load(card).pop("made")
    assert abs(made - time.time()) < 60
    assert runs.load(card) | {"made": None} == {
        "card": card, "repo": "o/r", "clone": str(tree["main"]), "branch": "feat/x", "base": "main",
        "title": "feat/x", "kind": "full-access", "worktree": top,
        "launch": {"clone": str(tree["main"]), "branch": "feat/x", "base": "main", "path": top}, "made": None,
        "nonce": runs.load(card)["nonce"]}
    link = json.loads((tree["main"] / ".git" / "worktrees" / "wt" / "muster-card.json").read_text())
    assert link == {"card": card, "repo": "o/r", "title": "feat/x", "worktree": top, "base": "main",
                    "branch": "feat/x", "kind": "full-access"}
    assert track.session_dir(card).is_dir()
    assert track.make(tree["wt"]) == card
    assert len(board["cards"]) == 1


def test_a_new_worktree_on_the_same_branch_gets_a_new_card(board, tree):
    card = track.make(tree["wt"])
    board["cards"][card] = "archived"
    sh("git", "-C", str(tree["main"]), "worktree", "remove", "--force", str(tree["wt"]))
    wt2 = tree["main"].parent / "wt2"
    sh("git", "-C", str(tree["main"]), "worktree", "add", str(wt2), "feat/x")
    new = track.make(wt2.resolve())
    assert new != card and len(board["cards"]) == 2
    assert track.make(wt2.resolve()) == new


def test_a_new_worktree_on_the_same_branch_while_the_old_card_is_live_gets_a_new_card(board, tree):
    card = track.make(tree["wt"])  # not archived: branch_holder still names it (#484)
    sh("git", "-C", str(tree["main"]), "worktree", "remove", "--force", str(tree["wt"]))
    wt2 = tree["main"].parent / "wt2"
    sh("git", "-C", str(tree["main"]), "worktree", "add", str(wt2), "feat/x")
    new = track.make(wt2.resolve())
    assert new and new != card and len(board["cards"]) == 2
    assert runs.load(new)["nonce"] != runs.load(card)["nonce"]


def test_an_unreadable_link_is_made_again(board, tree):
    card = track.make(tree["wt"])
    link = tree["main"] / ".git" / "worktrees" / "wt" / "muster-card.json"
    for broken in ('{"card": "tru', "{}"):
        link.write_text(broken)
        assert track.make(tree["wt"]) == card
        assert json.loads(link.read_text())["kind"] == "full-access"
    assert len(board["cards"]) == 1


def test_no_record_elsewhere(board, tree, tmp_path):
    assert track.make(tree["main"]) is None
    plain = tmp_path / "plain"
    plain.mkdir()
    assert track.make(plain) is None
    sh("git", "-C", str(tree["wt"]), "checkout", "--detach")
    assert track.make(tree["wt"]) is None
    assert board["cards"] == {}


def test_a_sandboxed_run_on_the_branch_blocks_it(board, tree):
    core.save_json(runs.run_dir("t_s1") / "run.json", {"card": "t_s1", "repo": "o/r", "branch": "feat/x", "role": "coder"})
    board["cards"]["t_s1"] = "ready"
    stored.put("t_s1", "working")
    assert track.make(tree["wt"]) is None


def test_flush_leaves_it_alone(board, tree, monkeypatch):
    card = track.make(tree["wt"])
    for mod, name in ((adhoc, "end_wait"), (adhoc, "reconcile"), (pipeline, "advance")):
        monkeypatch.setattr(mod, name, lambda *a, **k: pytest.fail(name))
    runs.flush()
    assert runs.load(card)["kind"] == "full-access"


def test_cli(board, tree, capsys, monkeypatch):
    monkeypatch.setattr("muster.config.load_file", lambda: None)  # the board's settings stay
    assert cli.standalone(["track", "--cwd", str(tree["wt"])]) == 0
    assert capsys.readouterr().out.strip() == next(iter(board["cards"]))
    assert cli.standalone(["track", "--cwd", "/nonexistent"]) == 0
    assert capsys.readouterr().out == ""
