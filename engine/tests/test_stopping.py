"""Stop intent is durable even while launch owns the run lock."""

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from muster import adhoc, cli, config, core, decisions, launcher, pipeline, release, runs, states, stopping
from tests.test_role_launch_state import board, clone, launch, srt  # noqa: F401


def test_cli_saves_stop_while_another_process_holds_launch_lock(board, clone, srt, monkeypatch, capsys):
    (config.home() / "config.toml").touch()

    before = launcher.take_worktree

    def stop_during_worktree(rec, *args):
        card = rec["owner"]
        # Launch already holds the lock. Execute Stop in a distinct process.
        output = subprocess.run(
            [sys.executable, "-c",
             "import sys; from muster.cli import standalone; sys.exit(standalone(sys.argv[1:]))",
             "stop", card],
            capture_output=True, text=True, timeout=3, check=False,
        )
        assert output.returncode == 0, output.stderr
        assert json.loads(output.stdout)["stop"] == "requested"
        assert decisions.for_run_card(card, "stop")[0]["shutdown"]["phase"] == "requested"
        return before(rec, *args)

    monkeypatch.setattr(launcher, "take_worktree", stop_during_worktree)
    with pytest.raises(core.LaunchError, match="Stop requested"):
        launch(clone)
    assert states.name_of("t_wait1") == "launching"
    stored = runs.load("t_wait1")
    assert stored["worktree"] and stored["launch"]["path"] == stored["worktree"]
    assert not stored["launch"]["pane"]
    assert adhoc.recover("t_wait1", resend=True) == 1
    assert cli.standalone(["stop", "t_wait1"]) == 0
    assert len(decisions.for_run_card("t_wait1", "stop")) == 1
    assert json.loads(capsys.readouterr().out)["stop"] == "requested"




@pytest.mark.parametrize(("name", "eligible"), [
    ("launching", True), ("working", True), ("asking", True), ("deciding-merge", True),
    ("launch-failed", True), ("stopped", True), ("finished", False), ("merged", False),
    ("releasing", False), ("gone", False), ("merging", False),
])
def test_stop_eligibility(name, eligible, capsys):
    save_run(name)
    result = stopping.stop(argparse.Namespace(card=CARD))
    assert (result == 0) is eligible
    if eligible:
        assert json.loads(capsys.readouterr().out)["stop"] == ("stopped" if name == "stopped" else "requested")
    assert stopping.pending(CARD) is (eligible and name != "stopped")


CARD = "t_stop"
PR = "https://github.com/o/r/pull/1"


def save_run(name="working", **fields):
    core.save_json(runs.run_dir(CARD) / "run.json", {
        "card": CARD, "repo": "o/r", "role": "coder", "state": {"name": name},
        "launch": {"pane": "p1"}, "launched": name == "working", **fields,
    })


def test_invalid_stops_leave_no_intent_or_run_folders(monkeypatch):
    for card in ("../../other", "t_missing"):
        assert stopping.stop(argparse.Namespace(card=card)) != 0
    assert not runs.run_dir("t_missing").exists()
    assert not list(decisions.root().glob("*.json"))
    save_run(kind="full-access")
    assert stopping.stop(argparse.Namespace(card=CARD)) != 0
    save_run("launch-failed", launch={})
    assert stopping.stop(argparse.Namespace(card=CARD)) != 0
    save_run()
    monkeypatch.setenv("MUSTER_PANE", "p1")
    assert stopping.stop(argparse.Namespace(card=CARD)) != 0
    monkeypatch.delenv("MUSTER_PANE")
    (runs.run_dir(CARD) / "run.json").write_text("[", encoding="utf-8")
    assert stopping.stop(argparse.Namespace(card=CARD)) != 0
    assert not list(decisions.root().glob("*.json"))


def test_repeated_concurrent_stops_share_one_record():
    save_run()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(stopping.request, [CARD] * 8))
    assert all(request == results[0] for request in results)
    assert decisions.for_run_card(CARD, "stop") == [results[0]]
    assert decisions.open_requests() == []
    assert CARD not in states.grouped()
    decisions.execute(results[0]["id"])
    assert stopping.load(CARD) == results[0]


def test_stop_before_first_action_prevents_it(monkeypatch, clone, srt):
    ensure = launcher.ensure

    def ensure_after_stop(rec, *args, **kwargs):
        stopping.request(rec["owner"])
        return ensure(rec, *args, **kwargs)

    monkeypatch.setattr(launcher, "ensure", ensure_after_stop)
    monkeypatch.setattr(launcher, "take_worktree", lambda *_: pytest.fail("Stop admitted worktree creation"))
    with pytest.raises(stopping.Cancelled):
        launch(clone)
    assert states.name_of("t_wait1") == "launching"


def test_stop_before_recover_replays_no_pending_moves(monkeypatch):
    save_run("launching")
    with launcher.launch_lock(runs.run_dir(CARD)):
        states.write_state(CARD, next={"to": "working"})
    stopping.request(CARD)
    monkeypatch.setattr(states, "finish", lambda *_: pytest.fail("Stop admitted move replay"))
    assert adhoc.recover(CARD) == 1
    assert states.stored(CARD)["next"]["to"] == "working"


def test_stop_during_merge_rule_prevents_automatic_merge(monkeypatch):
    save_run("deciding-merge")
    monkeypatch.setattr(pipeline, "merged_on_github", lambda *_: False)

    def rule(*args, **kwargs):
        stopping.request(CARD)
        return "merge", None

    monkeypatch.setattr(release, "merge_rule", rule)
    monkeypatch.setattr(pipeline, "move", lambda *args, **kwargs: pytest.fail("Stop admitted a merge"))
    with pytest.raises(stopping.Cancelled):
        pipeline.build_merge(runs.load(CARD), {"pr": PR, "verdict": {"head": "abc"}}, {"reason": "reviewed"})


def test_release_does_not_enroll_a_merge_if_stop_won_during_readback(monkeypatch):
    run = {"repo": "o/r", "launch": {"branch": "fix/x"}}
    save_run("deciding-merge")
    monkeypatch.setattr(release.status, "records", lambda: [(CARD, run, None)])
    monkeypatch.setattr(states, "standing", lambda *_: "ended")
    monkeypatch.setattr(release, "pr_of", lambda *_: PR)

    def merged(*_):
        stopping.request(CARD)
        return {"state": "MERGED", "number": 1, "url": PR, "title": "fix", "baseRefName": "main",
                "mergeCommit": {"oid": "abc"}, "mergedAt": "2026-12-16"}

    monkeypatch.setattr(decisions, "view", merged)
    record = {"changes": [], "base": "main", "since": "2026-12-15"}
    release.discover("o/r", record)
    assert stopping.pending(CARD)
    assert record["changes"] == []


@pytest.mark.parametrize("stop_during_submit", [False, True])
def test_final_merge_admission_and_inflight_readback(monkeypatch, stop_during_submit):
    save_run("deciding-merge")
    request = decisions.create("build", CARD, status="answered", head="abc", pr=PR, base="main",
                               answer={"action": "merge", "by": "orchestrator"})
    monkeypatch.setattr(decisions, "piped", lambda *_: True)
    monkeypatch.setattr(decisions, "run_of", lambda *_: {"kind": "adhoc", "repo": "o/r"})
    monkeypatch.setattr(decisions, "refusal", lambda *args, **kwargs: (None, None))
    monkeypatch.setattr(decisions, "activate", lambda *args: ("none", "test"))
    submitted = []

    def gh(argv, env=None):
        assert argv[:3] == ["gh", "pr", "merge"]
        assert launcher.holds(runs.run_dir(CARD))
        submitted.append(argv)
        stopping.request(CARD)

    def rule(*args, **kwargs):
        if not stop_during_submit:
            stopping.request(CARD)
        return "merge", None

    def view(*args):
        if submitted:
            return {"state": "MERGED", "headRefOid": "abc"}
        return {"state": "OPEN", "mergeStateStatus": "CLEAN"}

    monkeypatch.setattr(core, "run", gh)
    monkeypatch.setattr(decisions, "view", view)
    monkeypatch.setattr(release, "merge_rule", rule)
    if stop_during_submit:
        decisions._merge(request, "test")
        assert len(submitted) == 1
        assert decisions.result_of(decisions.load(request["id"])) == "merged"
    else:
        with pytest.raises(stopping.Cancelled):
            decisions._merge(request, "test")
        assert not submitted
    assert stopping.pending(CARD)


def test_flush_advances_stop_before_run_progress(monkeypatch):
    save_run()
    stopping.request(CARD)
    advanced = []
    monkeypatch.setattr(stopping, "advance", advanced.append)
    monkeypatch.setattr(states, "settle", lambda *_: pytest.fail("flush admitted a run move"))
    monkeypatch.setattr(runs, "drain", lambda *_: pytest.fail("flush admitted event delivery"))
    monkeypatch.setattr(adhoc, "reconcile", lambda *_: pytest.fail("flush admitted role reconcile"))
    assert runs.flush() == 0
    assert advanced == [CARD]


def test_stop_during_agent_start_preserves_pane_and_blocks_prompt(board, clone, srt, monkeypatch):
    start = launcher.take_agent

    def admit_then_stop(rec, *args):
        agent = start(rec, *args)
        stopping.request(rec["owner"])
        return agent

    monkeypatch.setattr(launcher, "take_agent", admit_then_stop)
    monkeypatch.setattr(launcher, "send_prompt", lambda *_: pytest.fail("Stop admitted the first prompt"))
    with pytest.raises(stopping.Cancelled):
        launch(clone)
    run = runs.load("t_wait1")
    assert run["pane"] and run["launch"]["pane"] == run["pane"]
    assert run["launch"]["step"] == "agent"
    assert run["launch"]["prompt"] is None


@pytest.mark.parametrize("request_status", ["answered", "executing"])
def test_pending_stop_allows_merge_replay_readback_without_advancing_the_move(monkeypatch, request_status):
    from muster import effects

    save_run("deciding-merge")
    request = decisions.create("build", CARD, decisions.move_rid(CARD, 1), status=request_status,
                               head="abc", pr=PR, answer={"action": "merge"})
    stopping.request(CARD)
    reads = []

    def read_only(pr):
        reads.append(pr)
        return True

    monkeypatch.setattr(pipeline, "merged_on_github", read_only)
    monkeypatch.setattr(decisions, "execute", lambda *_: pytest.fail("Stop admitted merge replay"))
    with pytest.raises(stopping.Cancelled):
        effects.merge_request(CARD, {"request": request}, 1)
    assert reads == [PR]
    assert decisions.load(request["id"]) == request
    assert states.name_of(CARD) == "deciding-merge"


@pytest.mark.parametrize("ready", [False, True])
def test_stop_during_orchestrator_prompt_lookup_preserves_its_session(monkeypatch, ready):
    from types import SimpleNamespace

    from muster import multiplexers

    save_run("working")
    rec = {"pane": "p1"}
    state = {"orchestrator": rec, "asking": {"n": 1, "at": None, "failed": 1}}

    def agent(_):
        stopping.request(CARD)
        return {"agent_status": "idle"} if ready else None

    def prompt(*_):
        pytest.fail("Stop admitted an orchestrator prompt")

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(agent=agent, prompt=prompt))
    monkeypatch.setattr(pipeline, "close_tabs", lambda *_: pytest.fail("Stop admitted unchecked session closure"))
    with launcher.launch_lock(runs.run_dir(CARD)), pytest.raises(stopping.Cancelled):
        pipeline.ask_orchestrator(runs.load(CARD), state)
    assert state["orchestrator"] == rec
    assert state["asking"]["failed"] == 1
