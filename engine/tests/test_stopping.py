"""Stop intent is durable even while launch owns the run lock."""

import argparse
import json
import os
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from muster import (
    adhoc,
    cli,
    config,
    core,
    decisions,
    launcher,
    multiplexers,
    pipeline,
    relay,
    release,
    runs,
    states,
    stopping,
    track,
)
from tests.test_rex import SERVER, Rex
from tests.test_role_launch_state import clone, launch, machine, srt  # noqa: F401


def test_cli_saves_stop_while_another_process_holds_launch_lock(machine, clone, srt, monkeypatch, capsys):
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
    assert json.loads(capsys.readouterr().out)["stop"] == "stopped"




@pytest.mark.parametrize(("name", "eligible"), [
    ("launching", True), ("working", True), ("asking", True), ("deciding-merge", True),
    ("launch-failed", True), ("stopped", True), ("finished", False), ("merged", False),
    ("releasing", False), ("gone", False), ("merging", False), ("finished-skipped", False),
    ("recommended", False), ("revising", False), ("dismissed", False),
])
def test_stop_eligibility(name, eligible):
    save_run(name, launch={} if name == "stopped" else {"pane": "p1"})
    if eligible:
        assert bool(stopping.request(CARD)) is (name != "stopped")
    else:
        with pytest.raises(ValueError, match="cannot stop|archived"):
            stopping.request(CARD)
    assert stopping.pending(CARD) is (eligible and name != "stopped")


CARD = "t_stop"
PR = "https://github.com/o/r/pull/1"


def save_run(name="working", **fields):
    core.save_json(runs.run_dir(CARD) / "run.json", {
        "card": CARD, "repo": "o/r", "role": "coder", "state": {"name": name, "count": 0, "since": 1, "next": None},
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


def test_stop_during_agent_start_preserves_pane_and_blocks_prompt(machine, clone, srt, monkeypatch):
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


def test_checked_shutdown_retries_only_on_explicit_request(monkeypatch):
    from muster import effects

    save_run(state={"name": "working", "count": 0})
    stopping.request(CARD)
    calls = []

    def close(*_):
        calls.append("close")
        if calls.count("close") == 1:
            raise RuntimeError("cannot confirm closure")

    monkeypatch.setitem(effects.EFFECTS, "stop_sessions", ("checked", close))
    monkeypatch.setitem(effects.EFFECTS, "stop_pr", ("checked", lambda *_: calls.append("pr")))
    assert stopping.advance(CARD)["shutdown"]["phase"] == "failed"
    assert not states.finish(CARD)
    assert stopping.advance(CARD)["shutdown"]["phase"] == "failed"
    assert calls == ["close"]
    assert stopping.advance(CARD, retry=True)["shutdown"]["phase"] == "stopped"
    assert calls == ["close", "close", "pr"]
    assert states.name_of(CARD) == "stopped"


@pytest.mark.parametrize("outcome", ["OPEN", "CLOSED", "MERGED", "unknown", "queue-race"])
def test_pr_shutdown_reads_queue_and_settles_merge(monkeypatch, outcome):
    from muster import pulls

    save_run(branch="fix/x", base="main", launch={})
    stopping.request(CARD)
    if outcome in ("queue-race", "MERGED"):
        decisions.create("build", CARD, head="abc", pr=PR, status="executing")
        states.write_state(CARD, name="merged" if outcome == "MERGED" else "merging")
    fields = {"id": "pr-node", "url": PR, "number": 1, "state": "OPEN", "headRefName": "fix/x",
              "baseRefName": "main", "headRefOid": "abc", "isCrossRepository": False, "isDraft": False,
              "autoMergeRequest": {"enabledAt": "now"}, "mergeQueueEntry": {"id": "queue-node", "state": "QUEUED"}}
    if outcome in ("CLOSED", "MERGED"):
        fields["state"] = outcome
    calls = []
    monkeypatch.setattr(pulls, "of_branch", lambda *a, **k: [fields.copy()])
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {"HUMAN": "yes"})

    def gh(argv, env=None):
        assert env == {"HUMAN": "yes"}
        if argv[:3] == ["gh", "api", "graphql"]:
            if "dequeuePullRequest" in argv[4]:
                assert argv[-1] == "id=pr-node"
                calls.append("dequeue")
                fields["mergeQueueEntry"] = None
                if outcome == "queue-race":
                    fields["state"] = "MERGED"
                return json.dumps({"data": {"dequeuePullRequest": {"mergeQueueEntry": {"id": "queue-node"}}}})
            data = fields.copy()
            if outcome == "unknown":
                del data["mergeQueueEntry"]
            return json.dumps({"data": {"repository": {"pullRequest": data}}})
        if argv == ["gh", "pr", "merge", PR, "--disable-auto"]:
            calls.append("disable")
            fields["autoMergeRequest"] = None
        elif argv == ["gh", "pr", "ready", PR, "--undo"]:
            calls.append("draft")
            fields["isDraft"] = True
        else:
            pytest.fail(argv)
        return ""

    monkeypatch.setattr(core, "run", gh)
    req = stopping.advance(CARD)
    phase = "merged" if outcome in ("MERGED", "queue-race") else "failed" if outcome == "unknown" else "stopped"
    assert req["shutdown"]["phase"] == phase
    assert calls == {"OPEN": ["dequeue", "disable", "draft"], "queue-race": ["dequeue"]}.get(outcome, [])
    assert states.name_of(CARD) == {"failed": "working", "merged": "merged", "stopped": "stopped"}[phase]
    if phase == "merged":
        assert any(decisions.result_of(r) == "merged" for r in decisions.for_run_card(CARD, "build"))


def test_stop_pipeline_keeps_failed_review_and_orchestrator_evidence(monkeypatch):
    from types import SimpleNamespace

    from muster import inbox, multiplexers, pi

    save_run("asking", pipeline=True, launch={})
    originals = {f"p{number}": {"pane": f"p{number}", "pid": number} for number in range(3)}
    current = originals.copy()
    current["p1"] = {"pane": "p1", "pid": 19}
    closed, revoked = [], []
    fail = True

    def session(rec, *, recheck=False):
        return rec["pane"] in current, current.get(rec["pane"])

    def close(pane):
        closed.append(pane)
        if pane == "p2" and fail:
            raise core.CommandError("the pane is busy")
        del current[pane]

    def rec(number):
        pane = f"p{number}"
        return {"pane": pane, "identity": originals[pane], "settings": pane, "role": "orchestrator" if number == 2 else "reviewer"}

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(session=session, close_tab=close))
    monkeypatch.setattr(pi, "forget", lambda _, settings=None: revoked.append(settings))
    with launcher.launch_lock(runs.run_dir(CARD)):
        pipeline.save(CARD, {"step": "work", "at": 0, "tasks": [], "sessions": [rec(0), rec(1)], "orchestrator": rec(2)})
    queued = runs.enqueue(CARD, "notification", "delivery")
    question = decisions.create("question", CARD, holder="orchestrator")
    stopping.request(CARD)
    assert stopping.advance(CARD)["shutdown"]["phase"] == "failed"
    assert closed == ["p0", "p2"] and revoked == ["p0", "p1"]
    assert pipeline.load(CARD)["sessions"] == [] and pipeline.load(CARD)["orchestrator"] == rec(2)
    assert inbox.end_run(CARD) and not states.finish(CARD)
    states.settle(CARD)
    assert not states.move(CARD, "stopped")
    assert not decisions.moved(question, ("open",), "working", "stale", {})
    assert closed == ["p0", "p2"] and decisions.load(question["id"])["status"] == "open"
    fail = False
    assert stopping.advance(CARD, retry=True)["shutdown"]["phase"] == "stopped"
    assert pipeline.load(CARD)["orchestrator"] is None and revoked == ["p0", "p1", "p2"]
    assert "p1" in current and not queued.exists() and decisions.load(question["id"])["status"] == "stale"
    assert inbox.end_run(CARD) is None
    assert states.name_of(CARD) == "gone"


@pytest.mark.parametrize("effect", ["stop_sessions", "stop_pr", "stop_requests", "end_reviews", "stop_step"])
def test_stop_replays_after_interruption_at_each_effect(monkeypatch, effect):
    from muster import effects

    class CutOff(BaseException):
        pass

    save_run(launch={})
    stopping.request(CARD)
    kind, apply = effects.EFFECTS[effect]

    def interrupt(*args):
        apply(*args)
        raise CutOff

    monkeypatch.setitem(effects.EFFECTS, effect, (kind, interrupt))
    with pytest.raises(CutOff):
        stopping.advance(CARD)
    assert stopping.public(CARD)["phase"] == "stopping"
    monkeypatch.setitem(effects.EFFECTS, effect, (kind, apply))
    assert stopping.advance(CARD)["shutdown"]["phase"] == "stopped"


@pytest.mark.parametrize("dirty", [False, True])
def test_stop_retains_actual_worktree_until_archive(monkeypatch, tmp_path, dirty):
    from muster import cleanup, inbox, pulls
    from muster.multiplexers import herdr

    clone_dir, worktree = tmp_path / "clone", tmp_path / "worktree"

    def git(cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout

    clone_dir.mkdir()
    git(clone_dir, "init", "-b", "main")
    git(clone_dir, "config", "user.email", "muster@example.test")
    git(clone_dir, "config", "user.name", "Muster Test")
    tracked = clone_dir / "tracked"
    tracked.write_text("initial\n")
    git(clone_dir, "add", "tracked")
    git(clone_dir, "commit", "-m", "initial")
    git(clone_dir, "worktree", "add", "-b", "fix/x", str(worktree))
    (worktree / "tracked").write_text("committed work\n")
    git(worktree, "commit", "-am", "work")
    if dirty:
        (worktree / "tracked").write_text("staged\n")
        git(worktree, "add", "tracked")
        (worktree / "tracked").write_text("unstaged\n")
        (worktree / "local").write_text("untracked\n")
    before = tuple(git(worktree, *args) for args in (("status", "--porcelain"), ("diff",), ("diff", "--cached"), ("log", "-2")))
    save_run(clone=str(clone_dir), worktree=str(worktree), branch="fix/x", base="main", launch={})
    monkeypatch.setattr(pulls, "of_branch", lambda *a, **k: [])
    stopping.request(CARD)
    target = cleanup.coding_target(CARD, str(clone_dir), str(worktree), {}, run_card=CARD, multiplexer=herdr)
    for shutdown in ("requested", "stopped"):
        assert stopping.public(CARD)["phase"] == shutdown
        for dry in (True, False):
            with pytest.raises(cleanup.NotReady, match="Stop retains"):
                target["check"](0)
            assert not cleanup.settle(dry)
        assert before == tuple(git(worktree, *args) for args in (
            ("status", "--porcelain"), ("diff",), ("diff", "--cached"), ("log", "-2"),
        ))
        stopping.advance(CARD)
    assert inbox.end_run(CARD) is None and worktree.is_dir()
    assert not stopping.cancelled(CARD)


def test_malformed_branch_listing_cannot_prove_no_pr(monkeypatch):
    save_run(branch="fix/x", base="main", launch={})
    stopping.request(CARD)
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})
    monkeypatch.setattr(core, "run", lambda *a, **k: "{}")
    assert stopping.advance(CARD)["shutdown"] == {
        "phase": "failed", "error": "stop_pr: gh pr list: o/r branch fix/x returned an incomplete list",
    }


def test_stop_replays_between_clearing_step_and_launch_mirror(monkeypatch):
    from types import SimpleNamespace

    from muster import multiplexers

    class CutOff(BaseException):
        pass

    proof = {"pane": "p1", "pid": 1}
    launch = {"pane": "p1", "settings": "step-settings", "identity": proof}
    save_run(pipeline=True, launch=launch, pane="p1")
    with launcher.launch_lock(runs.run_dir(CARD)):
        pipeline.save(CARD, {"step": "work", "at": 0, "tasks": [], "sessions": [{**launch, "identity": None}]})
    alive = {"p1": proof}

    def session(rec, *, recheck=False):
        return rec["pane"] in alive, alive.get(rec["pane"])

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(session=session, close_tab=alive.pop))
    save = pipeline.save

    def interrupted(card, state):
        save(card, state)
        if not state["sessions"]:
            raise CutOff

    monkeypatch.setattr(pipeline, "save", interrupted)
    stopping.request(CARD)
    with pytest.raises(CutOff):
        stopping.advance(CARD)
    assert not alive and pipeline.load(CARD)["sessions"] == []
    assert runs.load(CARD)["launch"] == launch
    monkeypatch.setattr(pipeline, "save", save)
    assert stopping.advance(CARD)["shutdown"]["phase"] == "stopped"
    assert runs.load(CARD)["pane"] is None and runs.load(CARD)["launch"]["pane"] is None


def test_stop_during_conclude_verify_leaves_orchestrator_for_checked_shutdown(monkeypatch):
    save_run(pipeline=True, launch={})
    rec = {"pane": "orchestrator", "dialog": True}
    state = {**pipeline.new_state([]), "orchestrator": rec, "step": "conclude", "blocking": None}
    monkeypatch.setattr(pipeline, "record", lambda *_: None)
    monkeypatch.setattr(pipeline.publish, "ready", lambda *_: None)

    def verify(*_):
        stopping.request(CARD)
        return {"headRefOid": "reviewed"}, None, None

    monkeypatch.setattr(adhoc, "verified", verify)
    monkeypatch.setattr(pipeline, "close_orchestrator", lambda *_: pytest.fail("unchecked close after Stop"))
    with launcher.launch_lock(runs.run_dir(CARD)), pytest.raises(stopping.Cancelled):
        pipeline.conclude_step(runs.load(CARD), state)
    assert state["orchestrator"] == rec and states.name_of(CARD) == "working"


@pytest.mark.parametrize("target", ["finished", "finished-skipped", "recommended", "revising", "dismissed"])
def test_accepted_stop_settles_after_admitted_move_finishes(monkeypatch, tmp_path, target):
    from muster import effects

    work = tmp_path / "work"
    work.mkdir()
    edited = work / "edited"
    edited.write_text("keep this edit")
    save_run(worktree=str(work), launch={})
    stopping.request(CARD)
    states.write_state(CARD, name=target)
    calls = []

    def close(*_):
        calls.append("close")
        if len(calls) == 1:
            raise RuntimeError("uncertain closure")

    monkeypatch.setitem(effects.EFFECTS, "stop_sessions", ("checked", close))
    monkeypatch.setitem(effects.EFFECTS, "stop_pr", ("checked", lambda *_: None))
    failed = stopping.advance(CARD)
    assert failed["shutdown"] == {"phase": "failed", "error": "stop_sessions: uncertain closure"}
    assert stopping.advance(CARD) == failed and calls == ["close"]
    assert stopping.advance(CARD, retry=True)["shutdown"]["phase"] == "stopped"
    assert calls == ["close", "close"] and states.name_of(CARD) == "stopped"
    assert edited.read_text() == "keep this edit"


def test_stop_during_failed_ordinary_orchestrator_close_retains_ownership(monkeypatch):
    from types import SimpleNamespace

    from muster import multiplexers, pi

    save_run(pipeline=True, launch={})
    record = {"pane": "orch", "settings": "settings", "kind": "pi"}
    state = {**pipeline.new_state([]), "orchestrator": record}

    def close(_):
        stopping.request(CARD)
        raise core.CommandError("transport broke")

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(close_tab=close))
    monkeypatch.setattr(pi, "forget", lambda *_: pytest.fail("revoked an uncertain session credential"))
    with launcher.launch_lock(runs.run_dir(CARD)), pytest.raises(stopping.Cancelled):
        pipeline.save(CARD, state)
        pipeline.close_orchestrator(runs.load(CARD), state)
    assert pipeline.load(CARD)["orchestrator"] == record


def test_stop_during_failed_goto_closure_preserves_sessions(monkeypatch):
    from types import SimpleNamespace

    from muster import multiplexers

    rec = {"pane": "reviewer", "kind": "claude"}
    state = {**pipeline.new_state([]), "sessions": [rec]}
    save_run(pipeline=True, launch={})

    def close(_):
        stopping.request(CARD)
        raise core.CommandError("transport broke")

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(close_tab=close))
    monkeypatch.setattr(pipeline, "clear_blocked", lambda *_: None)
    monkeypatch.setattr(pipeline, "begin", lambda *_: None)
    with launcher.launch_lock(runs.run_dir(CARD)):
        pipeline.save(CARD, state)
        pipeline.goto(runs.load(CARD), state, "review")
    assert stopping.pending(CARD)
    assert pipeline.load(CARD)["sessions"] == [rec]


def test_a_legacy_stopped_state_cannot_confirm_a_recorded_owner(capsys):
    save_run("stopped")
    assert stopping.stop(argparse.Namespace(card=CARD)) == 1
    assert "session" in capsys.readouterr().err
    assert stopping.load(CARD) is None


def test_pipeline_stop_answer_waits_for_checked_shutdown(monkeypatch):
    from types import SimpleNamespace

    from muster import multiplexers

    save_run("asking", launch={"pane": "p1", "identity": {"pane": "p1", "pid": 1}})
    present = [True]
    fail = [True]
    def session(rec, *, recheck=False):
        return present[0], {"pane": "p1", "pid": 1} if present[0] else None
    def close(pane):
        if fail[0]:
            raise core.CommandError("busy")
        present[0] = False
    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(session=session, close_tab=close))
    question = decisions.create("question", CARD, status="answered")
    pipeline.act(runs.load(CARD), {"step": "work", "choice": "stop", "request": question["id"]})
    assert stopping.public(CARD)["phase"] == "failed"
    assert decisions.load(question["id"])["status"] == "answered"
    fail[0] = False
    assert stopping.advance(CARD, retry=True)["shutdown"]["phase"] == "stopped"
    assert decisions.load(question["id"])["outcome"] == "Stopped"


@pytest.mark.parametrize("source_kind", ["missing", "other_run"])
def test_stop_ignores_missing_or_foreign_source(source_kind):
    save_run("asking", launch={})
    source = decisions.create("question", "t_other", status="answered")
    stopping.request(CARD, source=source["id"] if source_kind == "other_run" else "missing")
    assert stopping.advance(CARD)["shutdown"]["phase"] == "stopped"
    assert decisions.load(source["id"])["status"] == "answered"


SOCKET = "codex-0123456789abcdef.sock"


@pytest.fixture
def server(tmp_path, monkeypatch):
    """A real process standing in for a Codex server, its listen link in a stand-in relay.sockets(), and its record."""
    child = subprocess.Popen(["sleep", "30"])
    link = tmp_path / SOCKET
    link.symlink_to(tmp_path / "gone")
    monkeypatch.setattr(relay, "sockets", lambda: tmp_path)
    monkeypatch.setattr(track, "start_time", lambda pid: "S" if pid == child.pid else None)
    yield child, link, {"codex": {"socket": str(link), "pid": child.pid, "started": "S"}}
    child.kill()
    child.wait()


def line(link):
    return f"codex app-server -c a=1 --listen unix://{link}"


def test_a_server_its_screen_left_behind_is_ended_and_its_link_removed(server, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})  # F1: parent 1
    stopping.end_codex_server(rec)
    assert child.wait(timeout=5) == -signal.SIGTERM and not os.path.lexists(link)


def test_a_server_under_its_live_screen_is_left_alone(server, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {
        900: (1, f"codex -m m --remote unix://{link}"), child.pid: (900, line(link))})
    stopping.end_codex_server(rec)
    assert child.poll() is None and os.path.lexists(link)


def test_a_link_that_is_not_ours_is_left_alone(server, tmp_path, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / SOCKET).symlink_to(tmp_path / "gone")
    stopping.end_codex_server({"codex": {**rec["codex"], "socket": str(other / SOCKET)}})
    stopping.end_codex_server({"codex": {**rec["codex"], "socket": str(tmp_path / "serve.sock")}})
    assert child.poll() is None and os.path.lexists(other / SOCKET)


def test_a_server_found_by_its_socket_when_its_pid_was_not_saved(server, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})
    monkeypatch.setattr(relay, "server_pid", lambda path: child.pid)
    stopping.end_codex_server({"codex": {"socket": str(link)}})
    assert child.wait(timeout=5) == -signal.SIGTERM and not os.path.lexists(link)


def test_closing_a_codex_session_ends_what_its_screen_left(server, monkeypatch):
    child, link, rec = server
    answers = iter([True, False])
    monkeypatch.setattr(stopping, "same_session", lambda rec, identity: next(answers))
    monkeypatch.setattr(multiplexers, "of", lambda rec: argparse.Namespace(NAME="tmux", close_tab=lambda pane: None))
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})
    stopping.close_session({"pane": "p", "identity": {"pane": "p"}, **rec})
    assert child.wait(timeout=5) == -signal.SIGTERM and not os.path.lexists(link)


def test_stop_ends_a_rex_launch_that_saved_no_pane(monkeypatch, tmp_path):
    fake = Rex(monkeypatch, tmp_path)
    other = fake.add("work", "block:00000000-0000-0000-0000-000000000009", 9)
    fake.add("muster-ab", "block:00000000-0000-0000-0000-000000000001", 7)
    rec = {"multiplexer": "rex", "rex_intent": {"session": "muster-ab", "server": SERVER}}
    fake.failures[("kill",)] = (1, "")
    with pytest.raises(RuntimeError, match="cannot be confirmed"):
        stopping.close_session(rec)
    fake.failures = {("ls",): (1, "")}
    with pytest.raises(RuntimeError, match="cannot be confirmed"):
        stopping.close_session(rec)
    fake.failures.clear()
    stopping.close_session(rec)
    assert fake.sessions == {other: "work"}
    stopping.close_session(rec)  # no session with the label: already gone
    fake.add("muster-ab", "block:00000000-0000-0000-0000-000000000002", 8)
    fake.sessions["session:9"] = "muster-ab"
    with pytest.raises(RuntimeError, match="cannot be confirmed"):
        stopping.close_session(rec)
    assert not [argv for argv in fake.calls if "kill" in argv and other in argv]


def test_stop_leaves_a_tmux_launch_that_saved_no_pane(monkeypatch):
    monkeypatch.setattr(core, "run", lambda *args, **options: pytest.fail("no call to tmux"))
    stopping.close_session({"multiplexer": "tmux", "tmux_intent": {"session": "muster-ab", "socket": "/tmp/s"}})


def test_mixed_stop_failure_never_allows_archive(monkeypatch):
    from types import SimpleNamespace

    (config.home() / "config.toml").touch()
    save_run(pipeline=True, launch={})
    records = [{"pane": pane, "identity": {"pane": pane}} for pane in ("unknown", "busy")]
    with launcher.launch_lock(runs.run_dir(CARD)):
        pipeline.save(CARD, {"step": "work", "at": 0, "tasks": [], "sessions": records})

    def close(pane):
        assert pane == "busy"
        raise core.CommandError("busy")

    def session(rec, **kw):
        return (True, rec["identity"]) if rec["pane"] == "busy" else (None, None)

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(session=session, close_tab=close))
    stopping.request(CARD)
    for _ in range(3):
        error = stopping.advance(CARD, retry=True)["shutdown"]["error"]
        assert "identity" in error and "busy" in error
    assert cli.standalone(["archive", CARD]) == 1
    assert stopping.pending(CARD) and pipeline.load(CARD)["sessions"] == records


def test_refused_archive_keeps_unknown_sibling_for_retry(monkeypatch):
    from types import SimpleNamespace

    (config.home() / "config.toml").touch()
    save_run(pipeline=True, launch={})
    records = [{"pane": pane, "identity": {"pane": pane}} for pane in ("a", "b")]
    with launcher.launch_lock(runs.run_dir(CARD)):
        pipeline.save(CARD, {"step": "work", "at": 0, "tasks": [], "sessions": records})
    live, closed = set(), []

    def session(rec, **kw):
        if rec["pane"] in closed:
            return False, None
        return (True, rec["identity"]) if rec["pane"] in live else (None, None)

    monkeypatch.setattr(multiplexers, "of", lambda _: SimpleNamespace(session=session, close_tab=closed.append))
    stopping.request(CARD)
    for _ in range(3):
        assert stopping.advance(CARD, retry=True)["shutdown"]["phase"] == "failed"
    live.add("b")
    assert cli.standalone(["archive", CARD]) == 1
    assert not closed and pipeline.load(CARD)["sessions"] == records
    live.add("a")
    assert stopping.advance(CARD, retry=True)["shutdown"]["phase"] == "stopped"
    assert closed == ["a", "b"]
