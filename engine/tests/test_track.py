"""track: muster track makes the record of a Full access run for a linked worktree."""
import argparse
import json
import os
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
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

REAL_RUN = core.run


def sh(*argv):
    return subprocess.run(argv, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def tree(machine, tmp_path, monkeypatch):  # noqa: F811
    """A real clone with a linked worktree on feat/x; git runs for real, origin and hermes are the fake's."""
    fake = core.run

    def run(argv, env=None, **kw):
        if argv[:1] == ["git"] and argv[3:] != ["remote", "get-url", "origin"]:
            return REAL_RUN(argv, env=env, **kw)
        if argv[:1] == ["git"]:
            return "git@github.com:o/r.git\n"
        if argv[:2] == ["hc", "get"]:
            return '{"state":"live","labels":{}}'
        return fake(argv, env=env)

    monkeypatch.setattr(core, "run", run)
    main = tmp_path / "clone"
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    wt = tmp_path / "wt"
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))
    return {"main": main.resolve(), "wt": wt.resolve()}


def test_make_records_the_run(machine, tree):
    card = track.make(tree["wt"])
    top = str(tree["wt"])
    made = runs.load(card).pop("made")
    assert abs(made - time.time()) < 60
    assert runs.load(card) | {"made": None} == {
        "card": card, "repo": "o/r", "clone": str(tree["main"]), "branch": "feat/x", "base": "main",
        "title": "feat/x", "kind": "full-access", "worktree": top,
        "launch": {"clone": str(tree["main"]), "branch": "feat/x", "base": "main", "path": top}, "made": None,
        "nonce": runs.load(card)["nonce"], "carried": True}
    link = json.loads((tree["main"] / ".git" / "worktrees" / tree["wt"].name / "muster-card.json").read_text())
    assert link == {"card": card, "repo": "o/r", "title": "feat/x", "worktree": top, "base": "main",
                    "branch": "feat/x", "kind": "full-access"}
    assert track.session_dir(card).is_dir()
    assert track.make(tree["wt"]) == card
    assert machine["made"] == [card]


def test_make_draws_the_id_and_makes_no_card(machine, tree):
    card = track.make(tree["wt"])
    assert card == machine["made"][-1] and runs.load(card)["carried"] is True


def test_a_new_worktree_on_the_same_branch_gets_a_new_run(machine, tree):
    card = track.make(tree["wt"])
    track.end(card, "worktree gone")
    sh("git", "-C", str(tree["main"]), "worktree", "remove", "--force", str(tree["wt"]))
    wt2 = tree["main"].parent / "wt2"
    sh("git", "-C", str(tree["main"]), "worktree", "add", str(wt2), "feat/x")
    new = track.make(wt2.resolve())
    assert new != card and len(machine["made"]) == 2
    assert track.make(wt2.resolve()) == new


def test_a_new_worktree_on_the_same_branch_while_the_old_run_is_live_gets_a_new_run(machine, tree):
    card = track.make(tree["wt"])  # not ended: branch_holder still names it (#484)
    sh("git", "-C", str(tree["main"]), "worktree", "remove", "--force", str(tree["wt"]))
    wt2 = tree["main"].parent / "wt2"
    sh("git", "-C", str(tree["main"]), "worktree", "add", str(wt2), "feat/x")
    new = track.make(wt2.resolve())
    assert new and new != card and len(machine["made"]) == 2
    assert runs.load(new)["nonce"] != runs.load(card)["nonce"]


def test_an_unreadable_link_is_made_again(machine, tree):
    card = track.make(tree["wt"])
    link = tree["main"] / ".git" / "worktrees" / tree["wt"].name / "muster-card.json"
    for broken in ('{"card": "tru', "{}"):
        link.write_text(broken)
        assert track.make(tree["wt"]) == card
        assert json.loads(link.read_text())["kind"] == "full-access"
    assert machine["made"] == [card]


def test_a_torn_link_finds_its_run_by_its_nonce_among_two_live_runs(machine, tree):
    """Two live Full access runs on one branch (an old worktree's and this one's): a torn link file finds this
    worktree's run by its nonce, never the first run of the branch, and no third record is made."""
    card = track.make(tree["wt"])
    old = "t_0000f001"  # sorts before t_wait1: branch_holder names it first
    core.save_json(runs.run_dir(old) / "run.json", {**runs.load(card), "card": old, "nonce": "0" * 16})
    link = tree["main"] / ".git" / "worktrees" / tree["wt"].name / "muster-card.json"
    link.write_text('{"card": "tru')
    assert track.make(tree["wt"]) == card
    assert machine["made"] == [card] and sorted(p.parent.name for p in runs.runs_dir().glob("*/run.json")) == [old, card]


def test_no_record_elsewhere(machine, tree, tmp_path):
    assert track.make(tree["main"]) is None
    plain = tmp_path / "plain"
    plain.mkdir()
    assert track.make(plain) is None
    sh("git", "-C", str(tree["wt"]), "checkout", "--detach")
    assert track.make(tree["wt"]) is None
    assert machine["made"] == []


def test_a_sandboxed_run_on_the_branch_blocks_it(machine, tree):
    core.save_json(runs.run_dir("t_s1") / "run.json", {"card": "t_s1", "repo": "o/r", "branch": "feat/x", "role": "coder"})
    stored.put("t_s1", "working")
    assert track.make(tree["wt"]) is None


def test_flush_leaves_it_alone(machine, tree, monkeypatch):
    card = track.make(tree["wt"])
    for mod, name in ((adhoc, "end_wait"), (adhoc, "reconcile"), (pipeline, "advance")):
        monkeypatch.setattr(mod, name, lambda *a, **k: pytest.fail(name))
    runs.flush()
    assert runs.load(card)["kind"] == "full-access"


def test_cli(machine, tree, capsys, monkeypatch):
    monkeypatch.setattr("muster.config.load_file", lambda: None)  # the loaded settings stay
    assert cli.standalone(["track", "--cwd", str(tree["wt"])]) == 0
    assert capsys.readouterr().out.strip() == machine["made"][-1]
    assert cli.standalone(["track", "--cwd", "/nonexistent"]) == 0
    assert capsys.readouterr().out == ""


def test_sweep_retains_a_registered_worktree_until_it_returns_or_is_removed(machine, tree):
    spaced = tree["wt"].with_name("wt with spaces")
    sh("git", "-C", str(tree["main"]), "worktree", "move", str(tree["wt"]), str(spaced))
    tree["wt"] = spaced
    card = track.make(tree["wt"])
    moved = tree["wt"].with_name("moved")
    tree["wt"].rename(moved)
    for _ in range(2):
        track.sweep()
        assert card in dict(track.records())
        assert track.worktree_presence(runs.load(card)) == "unavailable"
    moved.rename(tree["wt"])
    assert track.worktree_presence(runs.load(card)) == "available"
    sh("git", "-C", str(tree["main"]), "worktree", "remove", str(tree["wt"]))
    assert track.worktree_presence(runs.load(card)) == "removed"
    track.sweep()
    assert card not in dict(track.records())


def test_a_carriage_return_in_a_registered_path_cannot_prove_removal(machine, tree):
    path = tree["wt"].with_name("work\rtree")
    sh("git", "-C", str(tree["main"]), "worktree", "move", str(tree["wt"]), str(path))
    card = track.make(path)
    run = runs.load(card)
    offline = path.with_name("offline")
    path.rename(offline)
    assert track.worktree_presence(run) == "unavailable"
    offline.rename(path)
    assert track.worktree_presence(run) == "available"


def test_a_relative_gitdir_link_matches_the_original_worktree(machine, tree):
    card = track.make(tree["wt"])
    admin = tree["main"] / ".git" / "worktrees" / tree["wt"].name
    (admin / "gitdir").write_text(os.path.relpath(tree["wt"] / ".git", admin) + "\n")
    assert track.worktree_presence(runs.load(card)) == "available"


def test_git_can_omit_an_unreadable_registration_without_proving_removal(machine, tree):
    card = track.make(tree["wt"])
    tree["wt"].rename(tree["wt"].with_name("offline"))
    (tree["main"] / ".git" / "worktrees" / tree["wt"].name / "gitdir").unlink()
    assert track.worktree_presence(runs.load(card)) == "unavailable"
    track.sweep()
    assert card in dict(track.records())


@pytest.mark.parametrize("output", ["", "worktree /c\0\0", "worktree /c\0branch refs/heads/main\0"])
def test_bad_registry_output_cannot_prove_removal(machine, tree, monkeypatch, output):
    card = track.make(tree["wt"])
    tree["wt"].rename(tree["wt"].with_name("moved"))
    monkeypatch.setattr(core, "run", lambda *args, **kwargs: output)
    assert track.worktree_presence(runs.load(card)) == "unavailable"


def test_a_copied_link_cannot_resume_the_original_run(machine, tree):
    card = track.make(tree["wt"])
    moved = tree["wt"].with_name("moved")
    sh("git", "-C", str(tree["main"]), "worktree", "move", str(tree["wt"]), str(moved))
    tree["wt"].mkdir()
    (tree["wt"] / ".git").write_text((moved / ".git").read_text())
    assert track.worktree_presence(runs.load(card)) == "unavailable"


def test_a_worktree_off_its_branch_is_still_the_runs_worktree(machine, tree):
    card = track.make(tree["wt"])
    sh("git", "-C", str(tree["wt"]), "checkout", "--detach")
    assert track.worktree_presence(runs.load(card)) == "available"


def test_sweep_rechecks_removal_after_the_release_read(machine, tree, monkeypatch):
    card = track.make(tree["wt"])
    sh("git", "-C", str(tree["main"]), "worktree", "remove", str(tree["wt"]))

    def restore(*args):
        tree["wt"].mkdir()
        return False

    monkeypatch.setattr(track, "unsettled", restore)
    track.sweep()
    assert "retired" not in runs.load(card)


def test_a_registered_canonical_alias_is_unavailable_until_restored(machine, tree):
    card = track.make(tree["wt"])
    alias = tree["main"].parent / "alias"
    alias.symlink_to(tree["main"].parent, target_is_directory=True)
    run = {**runs.load(card), "worktree": str(alias / tree["wt"].name)}
    assert track.worktree_presence(run) == "available"
    moved = tree["wt"].with_name("moved")
    tree["wt"].rename(moved)
    assert track.worktree_presence(run) == "unavailable"
    moved.rename(tree["wt"])
    assert track.worktree_presence(run) == "available"


@pytest.mark.parametrize("tool", ["AskUserQuestion", "Bash"])
@pytest.mark.parametrize("held", [True, False])
def test_subagent_activity_preserves_asking(machine, tool, held):
    link = {"card": "t_abc123", "kind": track.KIND}
    core.save_json(runs.run_dir(link["card"]) / "run.json", link)
    payload = {"session_id": "native", "tool_name": tool, "tool_input": {}}
    track.hooked(link, "ask", payload, bridged=held)
    path = track.session_dir(link["card"]) / f'{track.session_name(payload)}.json'
    before = json.loads(path.read_text())
    track.hooked(link, "prompt", {"session_id": "native", "hook_event_name": "SubagentActivity"})
    after = json.loads(path.read_text())
    assert after["state"] == "asking"
    assert after["ask"] == before["ask"]


@pytest.mark.parametrize("checkout", [("--detach",), ("-b", "feat/other")])
def test_torn_link_recovers_original_run_off_branch(machine, tree, checkout):
    card = track.make(tree["wt"])
    run_file = runs.run_dir(card) / "run.json"
    original = run_file.read_bytes()
    link = track.git_path(tree["wt"], "--absolute-git-dir") / core.CARD_FILE
    original_link = json.loads(link.read_text())
    link.write_text("{")
    sh("git", "-C", str(tree["wt"]), "checkout", *checkout)
    assert track.make(tree["wt"]) == card
    assert run_file.read_bytes() == original
    assert json.loads(link.read_text()) == original_link
    assert machine["made"] == [card]


@pytest.mark.parametrize("archived", [False, True])
def test_torn_link_never_recovers_a_retired_run(machine, tree, archived):
    card = track.make(tree["wt"])
    run_file = runs.run_dir(card) / "run.json"
    run = runs.load(card) | {"retired": {"archived": archived}}
    core.save_json(run_file, run)
    link = track.git_path(tree["wt"], "--absolute-git-dir") / core.CARD_FILE
    link.unlink()
    assert track.make(tree["wt"]) != card
    assert runs.load(card) == run


def test_a_mispointed_link_recovers_its_own_run(machine, tree):
    original = track.make(tree["wt"])
    other_tree = tree["wt"].with_name("other")
    sh("git", "-C", str(tree["main"]), "worktree", "add", "-b", "feat/other", str(other_tree))
    other = track.make(other_tree)
    records = {card: (runs.run_dir(card) / "run.json").read_bytes() for card in (original, other)}
    link = track.git_path(tree["wt"], "--absolute-git-dir") / core.CARD_FILE
    other_link = track.git_path(other_tree, "--absolute-git-dir") / core.CARD_FILE
    link.write_bytes(other_link.read_bytes())
    assert track.make(tree["wt"]) == original
    assert json.loads(link.read_text())["card"] == original
    assert json.loads(other_link.read_text())["card"] == other
    assert {card: (runs.run_dir(card) / "run.json").read_bytes() for card in records} == records
    assert machine["made"] == [original, other]


def test_native_binding_follows_explicit_moves(machine, tree, monkeypatch):
    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    assert track.resolve_binding("orca", "p", "codex", 42) == ("absent", None)
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    assert track.resolve_binding("orca", "p", "codex", 42) == ("bound", str(tree["wt"]))
    assert track.bind_native("orca", "p", "codex", 42, tree["main"])
    assert track.resolve_binding("orca", "p", "codex", 42) == ("bound", str(tree["main"]))
    owner["started"] = "replacement"
    assert track.resolve_binding("orca", "p", "codex", 42) == ("absent", None)


def test_resolve_with_no_reporter_finds_the_same_owners_binding(machine, tree, monkeypatch, capsys):
    from muster import multiplexers

    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda mux, pane, kind, reporter: owner if reporter else None)
    monkeypatch.setattr(multiplexers.get("orca"), "track_owner", lambda pane, kind, reporter=None: dict(owner))
    args = argparse.Namespace(resolve=True, multiplexer="orca", pane="p", agent="codex", reporter=None, cwd=None)
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    assert track.track(args) == 0
    assert capsys.readouterr().out == f"{tree['wt']}\n"
    owner.update(pid=43, started="new")
    assert track.track(args) == 1


def test_native_binding_refuses_unverified_reporter(machine, tree, monkeypatch):
    monkeypatch.setattr(track, "native_owner", lambda *args: None)
    assert not track.bind_native("orca", "p", "codex", 42, tree["wt"])
    assert track.resolve_binding("orca", "p", "codex", 42) == ("invalid", None)
    assert not (runs.runs_dir().parent / "track-bindings").exists()


def test_native_binding_refuses_issue_run(machine, tree, monkeypatch):
    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    gd = track.git_path(tree["wt"], "--absolute-git-dir")
    core.save_json(gd / core.CARD_FILE, {"kind": "issue", "card": "t_12345678"})
    assert not track.bind_native("orca", "p", "codex", 42, tree["wt"])
    assert track.resolve_binding("orca", "p", "codex", 42) == ("absent", None)


def test_native_binding_detects_replaced_worktree_link(machine, tree, monkeypatch):
    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    gd = track.git_path(tree["wt"], "--absolute-git-dir")
    (gd / "muster-card.nonce").write_text("different")
    assert track.resolve_binding("orca", "p", "codex", 42) == ("invalid", None)


def test_older_bind_cannot_replace_newer_binding(machine, tree, monkeypatch):
    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    monkeypatch.setattr(track.time, "time", lambda: 200)
    assert track.bind_native("orca", "p", "codex", 42, tree["main"])
    monkeypatch.setattr(track.time, "time", lambda: 100)
    assert not track.bind_native("orca", "p", "codex", 42, tree["wt"])
    assert track.resolve_binding("orca", "p", "codex", 42) == ("bound", str(tree["main"]))




def test_delayed_hook_cannot_write_new_track(machine, tree, monkeypatch):
    import argparse
    import io
    import sys

    from muster import events

    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    old_at = time.time() - 10
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    card = track.make(tree["wt"])
    payload = {"cwd": str(tree["wt"]), "address": {"multiplexer": "orca", "pane": "p"}, "agent": "codex",
               "native_track": True, "native_reporter": 42, "session_id": "session", "at": old_at}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    assert events.hook(argparse.Namespace(card=None, event="prompt")) == 0
    assert not (track.session_dir(card) / "session.json").exists()
    payload["at"] = time.time() + 1
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    assert events.hook(argparse.Namespace(card=None, event="prompt")) == 0
    assert (track.session_dir(card) / "session.json").exists()


def test_replacement_is_unbound_but_old_reporter_is_invalid(machine, tree, monkeypatch):
    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "old"}
    monkeypatch.setattr(track, "native_owner", lambda mux, pane, kind, reporter: owner if reporter == owner["pid"] else None)
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    owner.update(pid=43, started="new")
    assert track.resolve_binding("orca", "p", "codex", 43) == ("absent", None)
    assert track.resolve_binding("orca", "p", "codex", 42) == ("invalid", None)


def test_binding_is_outside_run_scans(machine, tree, monkeypatch):
    from muster import status

    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    omitted = []
    found = list(status.records(omitted))
    assert len(found) == 1 and not omitted
    assert not (runs.runs_dir() / "bindings").exists()


def test_replacement_unbound_hook_owns_its_session_until_it_binds(machine, tree, monkeypatch):
    import argparse
    import io
    import sys

    from muster import events

    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "old"}
    monkeypatch.setattr(track, "native_owner", lambda mux, pane, kind, reporter: owner.copy() if reporter == owner["pid"] else None)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    card = track.make(tree["wt"])
    old = {"cwd": str(tree["wt"]), "address": {"multiplexer": "orca", "pane": "p"}, "agent": "codex",
           "native_track": True, "native_reporter": 42, "session_id": "old", "at": time.time() + 1}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(old)))
    events.hook(argparse.Namespace(card=None, event="prompt"))
    old_session = track.sessions(card)[0]
    owner.update(pid=43, started="new")
    payload = {**old, "native_track": False, "native_reporter": 43, "session_id": "new", "at": time.time() + 2}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    events.hook(argparse.Namespace(card=None, event="prompt"))
    new_session = next(s for s in track.sessions(card) if s["session"] == "new")
    assert not track.session_owns_track(card, old_session)
    assert track.session_owns_track(card, new_session)
    assert track.bind_native("orca", "p", "codex", 43, tree["main"])
    assert not track.session_owns_track(card, new_session)
    monkeypatch.setattr(track, "make", lambda *_: pytest.fail("stale hook created a run"))
    payload["recover_link"] = True
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    events.hook(argparse.Namespace(card=None, event="stop"))
    assert next(s for s in track.sessions(card) if s["session"] == "new")["state"] == "working"


def test_unbound_hook_creates_its_run_only_after_native_validation(machine, tree, monkeypatch):
    import argparse
    import io
    import sys

    from muster import events

    owner = {"multiplexer": "orca", "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    payload = {"cwd": str(tree["wt"]), "address": {"multiplexer": "orca", "pane": "p"}, "agent": "codex",
               "native_reporter": 42, "session_id": "session", "at": time.time(), "recover_link": True}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    events.hook(argparse.Namespace(card=None, event="prompt"))
    card = track.make(tree["wt"])
    assert track.sessions(card)[0]["native_owner"] == owner


def test_unbound_hook_rejects_owner_change_during_validation(machine, tree, monkeypatch):
    import argparse
    import io
    import sys

    from muster import events

    identities = iter([{"pid": 42, "started": "old"}, {"pid": 42, "started": "new"}])
    monkeypatch.setattr(track, "native_owner", lambda *args: next(identities))
    monkeypatch.delenv("MUSTER_RELAY", raising=False)
    payload = {"cwd": str(tree["wt"]), "address": {"multiplexer": "orca", "pane": "p"}, "agent": "codex",
               "native_reporter": 42, "session_id": "session", "at": time.time(), "recover_link": True}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    events.hook(argparse.Namespace(card=None, event="prompt"))
    assert not list(runs.runs_dir().glob("*/run.json"))


@pytest.mark.parametrize("mux", ["orca", "herdr", "tmux", "rex"])
def test_native_release_suppresses_linked_checkout(machine, tree, monkeypatch, mux):
    owner = {"multiplexer": mux, "pane": "p", "pid": 42, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    assert track.bind_native(mux, "p", "codex", 42, tree["main"])
    assert track.bind_native(mux, "p", "codex", 42, tree["wt"], release=True)
    assert track.resolve_binding(mux, "p", "codex", 42) == ("invalid", None)
    assert not (track.git_path(tree["wt"], "--absolute-git-dir") / core.CARD_FILE).exists()
    assert track.bind_native(mux, "p", "codex", 42, tree["wt"])
    assert track.resolve_binding(mux, "p", "codex", 42) == ("bound", str(tree["wt"]))


def test_return_to_separate_git_dir_main(machine, tree, tmp_path, monkeypatch):
    main = tmp_path / "separate main"
    sh("git", "init", "--separate-git-dir", str(tmp_path / "other git"), str(main))
    monkeypatch.setattr(track, "native_owner", lambda *args: {"pid": 42})
    assert track.bind_native("orca", "p", "codex", 42, tree["wt"])
    assert track.bind_native("orca", "p", "codex", 42, main)
    assert track.resolve_binding("orca", "p", "codex", 42) == ("bound", str(main.resolve()))


@pytest.mark.parametrize("damage", ["nonce", "missing", "backlink", "clone", "card", "no_link"])
def test_move_requires_matching_identity(machine, tree, damage):
    wt = tree["wt"]
    card = track.make(wt)
    admin = track.git_path(wt, "--absolute-git-dir")
    new = wt.with_name("new")
    sh("git", "-C", tree["main"], "worktree", "move", wt, new)
    if damage == "nonce":
        (admin / "muster-card.nonce").write_text("wrong")
    elif damage == "missing":
        (admin / "muster-card.nonce").unlink()
    elif damage == "no_link":
        (admin / core.CARD_FILE).unlink()
    elif damage == "backlink":
        (admin / "gitdir").write_text(str(wt / ".git"))
    elif damage == "clone":
        other = wt.with_name("other")
        sh("git", "clone", tree["main"], other)
        core.save_json(runs.run_dir(card) / "run.json", runs.load(card) | {"clone": str(other)})
    else:
        core.save_json(admin / core.CARD_FILE, {"kind": track.KIND, "card": "t_0000f001"})
    assert track.make(new) is None
    assert runs.load(card)["worktree"] == str(wt)
    assert machine["made"] == [card]


def test_archiving_a_replacement_keeps_the_old_tree_removed(machine, tree):
    wt = tree["wt"]
    old = runs.load(track.make(wt))
    sh("git", "-C", tree["main"], "worktree", "remove", wt)
    sh("git", "-C", tree["main"], "worktree", "add", wt, "feat/x")
    new = track.make(wt)
    assert track.worktree_presence(old) == "removed"
    track.end(new, "archived")
    assert track.worktree_presence(old) == "removed"
    assert not track.owns_link(track.git_path(wt, "--absolute-git-dir"), str(wt), new)


def test_a_torn_sibling_link_does_not_block_a_move(machine, tree, monkeypatch):
    wt = tree["wt"]
    card = track.make(wt)
    sibling = wt.with_name("another")
    sh("git", "-C", tree["main"], "worktree", "add", "-b", "feat/y", sibling)
    track.make(sibling)
    admin = track.git_path(sibling, "--absolute-git-dir")
    (admin / core.CARD_FILE).write_text("{")
    new = wt.with_name("new")
    sh("git", "-C", tree["main"], "worktree", "move", wt, new)
    iterdir = track.Path.iterdir
    monkeypatch.setattr(track.Path, "iterdir", lambda path: iter(sorted(iterdir(path))))
    assert track.make(new) == card
    assert track.worktree_presence(runs.load(card)) == "available"
