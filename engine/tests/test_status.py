"""status: the one read-only picture of every live run and of what waits on a person (surface API v3)."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from muster import (
    adhoc,
    agent_inbox,
    cli,
    config,
    core,
    decisions,
    launcher,
    pipeline,
    progress,
    release,
    runs,
    states,
    status,
    track,
)
from tests import steps, stored

REAL = states.notify  # the fixture state_problems replaces it per test

PIPE, OLD, BLOCKED, FULL = "t_ad4cb79d", "t_c0b1c2d3", "t_5e6f7a8b", "t_f0a1b2c3"


@pytest.fixture
def home(standalone_home):
    config.load_file()
    return standalone_home


def adhoc_run(cid, branch="feat/status-json", **fields):
    launch = {"clone": "/c/forge", "branch": branch, "base": "main", "path": "/w/launch", "multiplexer": "herdr-core",
              "kind": "claude"}
    core.save_json(runs.run_dir(cid) / "run.json",
                   {"card": cid, "repo": "jasonrr/forge", "title": "Status JSON", "launch": launch, **fields})


def pipeline_run(cid, tasks=("done", "done", "pending", "pending", "pending")):
    adhoc_run(cid, pipeline=True, role="coder", worktree="/w/tree", pane="p1")
    steps.save(cid, {"step": "review", "pr": "u", "tasks": [{"state": s} for s in tasks]})


def full_access_run(cid, tree="/tmp", clone="/c/forge", branch="feat/full", address=None):
    launch = {"clone": str(clone), "branch": branch, "base": "main", "path": str(tree)}
    core.save_json(runs.run_dir(cid) / "run.json",
                   {"card": cid, "repo": "jasonrr/forge", "title": "Status JSON", "kind": "full-access",
                    "worktree": str(tree), "clone": str(clone), "branch": branch, "nonce": "original", "launch": launch})
    core.save_json(track.session_dir(cid) / "s1.json", {"state": "stopped", "at": time.time(), "agent": "claude",
                                                         "address": address, "ask": None, "gone": False})
    core.save_json(runs.run_dir(cid) / "pr.json", {"at": 1, "state": "draft", "number": 3, "url": "https://github.com/jasonrr/forge/pull/3",
                                                    "head": "h", "done": 1, "total": 4})


def with_inbox(cid):
    """The Claude session s1 of a Full access run has an inbox, whose reader is this process (the forge plugin's)."""
    inbox, outbox = agent_inbox.for_launch(runs.run_dir(cid), 0, unwalled_reader=True)
    (outbox / "ready.json").write_text(json.dumps({"kind": "claude", "session": "s1", "pid": os.getpid(),
                                                   "started": track.start_time(os.getpid())}))
    path = track.session_dir(cid) / "s1.json"
    core.save_json(path, {**json.loads(path.read_text()), "inbox": str(inbox), "outbox": str(outbox)})


def launch(cid):
    path = runs.run_dir(cid) / "run.json"
    core.save_json(path, {**json.loads(path.read_text()), "launched": True})


def held(cid):
    """The pipeline run waits on a question of its own."""
    steps.save(cid, {**pipeline.load(cid), "request": ask(cid)["id"]})
    stored.put(cid, "asking")


def ask(cid):
    return decisions.create(
        "question", cid, held=True, wait=None,
        run={"repo": "jasonrr/forge", "pane": "p1", "kind": "adhoc", "branch": "feat/status-json"},
        questions=[{"text": "Retry?", "header": "Pipeline", "multi": False,
                    "options": [{"label": "Retry", "description": ""}]}],
        choices=[["Retry", "Skip", "Stop the pipeline"]])


FAILED = [{"__typename": "CheckRun", "name": "engine", "status": "COMPLETED", "conclusion": "FAILURE"}]


def reviewed(cid, n=0):
    return decisions.create("build", cid, run={"repo": "jasonrr/forge", "branch": "feat/x", "base": "main"},
                            pr=f"https://github.com/jasonrr/forge/pull/{n + 1}", head="a" * 40)


def checks_view(calls, fail=None):
    def view(url, fields, env=None, timeout=None):
        calls.append(url)
        if fail:
            raise fail
        return {"headRefOid": "a" * 40, "mergeStateStatus": "CLEAN", "statusCheckRollup": FAILED}

    return view


def test_status_reads_the_checks_when_no_reading_is_saved(home, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "view", checks_view([]))
    reviewed("t_c1")
    (req,) = status.snapshot()["requests"]
    assert req["checks"]["result"] == "the check `engine` did not pass"


def test_status_with_github_unreadable_still_answers(home, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    calls = []
    monkeypatch.setattr(decisions, "view", checks_view(calls, fail=OSError("down")))
    reviewed("t_c1")
    assert status.snapshot()["requests"][0]["checks"] is None
    status.snapshot()
    assert len(calls) == 1


def test_status_asks_github_once_so_home_does_not_time_out(home, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    calls = []
    monkeypatch.setattr(decisions, "view", checks_view(calls))
    for n in range(5):
        reviewed(f"t_c{n}", n)
    status.snapshot()
    assert len(calls) == decisions.CHECKS_MOST == 1
    assert decisions.CHECKS_MOST * decisions.CHECKS_WAIT < 20  # Home stops muster status after 20 s


@pytest.mark.parametrize("actor,build", [("human", "open"), ("engine", "waiting")])
def test_a_reviewed_runs_why_carries_its_check_reading(home, monkeypatch, actor, build):
    pipeline_run("t_c1")
    req = reviewed("t_c1")
    monkeypatch.setattr(states, "check", lambda *a, **k: ("recommended", actor, None, {"build": build}, 0.0))
    line = states.why("recommended", actor)
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "the check engine did not pass",
                                                "verdict": "no", "failed": "engine", "at": time.time()})
    run = one("t_c1")
    assert (run["run_state"], run["actor"]) == ("recommended", actor)
    tail = " · the check `engine` did not pass"
    assert run["why"] == line + tail and run["text"].endswith(tail)
    old = time.time() - 900
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "running", "verdict": "wait", "failed": None,
                                                "at": old})
    run = one("t_c1")
    assert run["why"] == line + f" · checks running (read {progress.hm(old)})" and run["text"].endswith(run["why"][len(line):])
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "passed", "verdict": "green", "failed": None,
                                                "at": time.time()})
    assert one("t_c1")["why"] == line
    core.save_json(decisions.checks_path(req), {"head": "b" * 40, "result": "the check engine did not pass", "at": time.time()})
    assert one("t_c1")["why"] == line  # a reading of another head is not this request's


def test_a_full_access_run_prints_the_rows_and_every_run_a_kind(home, tmp_path):
    recorded_worktree(tmp_path, FULL)
    with_inbox(FULL)
    pipeline_run(PIPE)
    adhoc_run(OLD, role="coder")
    run = one(FULL)
    assert (run["kind"], run["run_state"], run["actor"], run["locked_in"], run["role"], run["multiplexer"]) == \
        ("full-access", "waiting", "human", False, None, None)
    assert run["tasks"] == {"done": 1, "total": 4} and run["pr"].endswith("/pull/3") and run["agent"] == "claude"
    assert run["worktree_presence"] == "available" and run["worktree_own"] is True and run["reply"] is True
    assert run["why"] == "the agent stopped and waits for your message · 1 of 4 tasks done"
    assert (one(PIPE)["kind"], one(OLD)["kind"]) == ("sandboxed", "sandboxed")


def test_status_shows_every_question_of_the_run_reply_target(home, tmp_path, monkeypatch):
    recorded_worktree(tmp_path, FULL)
    address = {"multiplexer": "herdr-app", "pane": "t1"}
    track.hooked({"card": FULL}, "prompt", {"session_id": "s1", "agent": "claude", "address": address})
    second = {"session_id": "s2", "agent": "codex", "address": {**address, "pane": "t2"}}
    questions = [{"title": "Color?", "options": [{"label": "Blue"}, {"label": "Red"}]},
                 {"question": "Size?", "options": ["Small"]}]
    ask = {**second, "hook_event_name": "PostToolUse", "tool_name": "request_user_input_async",
           "tool_input": {"questions": questions}}
    monkeypatch.setattr(track.time, "time_ns", lambda: 123)
    track.hooked({"card": FULL}, "ask", ask)
    run = one(FULL)
    assert run["chat"]["id"] == "s1" and run["reply"]
    fixture = Path("tests/contract/status/nowait-ask.json")
    assert run["ask"] == json.loads(fixture.read_text())

    track.hooked({"card": FULL}, "ask", ask, bridged=True)
    assert "ask" not in one(FULL)
    track.hooked({"card": FULL}, "ask", {**ask, "hook_event_name": "PermissionRequest"})
    assert "ask" not in one(FULL)
    for bad in (None, {"question": "Size?", "options": ["Small", {"label": 1}]},
                {"question": "Size?", "options": "Small"}):
        track.hooked({"card": FULL}, "ask", {**ask, "tool_input": {"questions": [questions[0], bad]}})
        assert "ask" not in one(FULL)


def one(cid):
    return next(r for r in status.snapshot()["runs"] if r["card"] == cid)


def test_a_full_access_run_with_missing_launch_identity_stays_in_status(home):
    core.save_json(runs.run_dir(FULL) / "run.json", {"card": FULL, "repo": "o/r", "kind": "full-access", "branch": "feat/x"})
    row = one(FULL)
    assert row["branch"] == "feat/x" and row["worktree_presence"] == "unavailable"
    assert row["worktree_own"] is False and row["reply"] is False


def files_world(monkeypatch):
    """Exactly what contract/status/files.json shows."""
    config.load_file()
    pipeline_run(PIPE)
    launch(PIPE)
    held(PIPE)
    adhoc_run(OLD, branch="fix/lens-cap", role="coder", launched=True,
              state={"name": "working", "since": time.time(), "count": 1, "next": None})
    progress.launched(OLD, runs.run_dir(OLD), "x")
    core.save_json(core.intake_dir() / BLOCKED / "start-failed.json",
                   {"card": BLOCKED, "repo": "o/r", "issue": 540, "title": "Lens cap", "event": 8, "what": "run start",
                    "reason": "launch failed at pane: no window"})
    recorded_worktree(config.data_dir() / "files-world", FULL)
    with_inbox(FULL)
    path = track.session_dir(FULL) / "s1.json"  # the agent's own session id: the run has a chat
    core.save_json(path, {**json.loads(path.read_text()), "session": "5f0c2a9e-0000-4000-8000-000000000001"})
    (core.intake_dir() / "t_5eed0001").mkdir(parents=True)  # a labelled issue whose agent cannot be shut in
    core.save_json(core.intake_dir() / "t_5eed0001" / "start-needed.json",
                   {"card": "t_5eed0001", "repo": "o/r", "issue": 541, "title": "Fix the label parser", "event": 9,
                    "reason": "omp cannot be shut in on Orca"})
    # a worktree removal that failed, for a card with no run record: the top-level problems row
    states.failed("t_e0f1a2b3", "worktree remove", "fatal: cannot remove the worktree: busy",
                  "fix what git says, or remove /r/wt/old by hand; muster tries again each quiet window", tries=1)
    return status.snapshot(time.time())


def release_world(monkeypatch):
    """Exactly what contract/status/release.json shows; release.of is stubbed, so no gh is read."""
    config.load_file()

    def change(cid, number, state, **fields):
        return {"card": cid, "number": number, "sha": f"c{number}", "state": state, "branch": "production",
                "base": "main", "deploy": None, **fields}

    changes = {
        "t_rel1": change("t_rel1", 7, "held"),
        "t_rel2": change("t_rel2", 9, "deploying", deploy={
            "state": "following", "sha": "c9", "run": {"url": "https://github.com/o/r/actions/runs/55"}}),
        "t_rel3": change("t_rel3", 5, "live", live_at=time.time()),
        "t_rel4": change("t_rel4", 12, "deploying", deploy={
            "state": "following", "sha": "c12", "run": {"url": "https://github.com/o/r/actions/runs/56"}})}
    monkeypatch.setattr(release, "of", changes.get)
    for cid, branch in (("t_rel1", "feat/export"), ("t_rel2", "feat/fast"), ("t_rel3", "feat/list")):
        adhoc_run(cid, branch=branch)
    _, tree, _ = recorded_worktree(config.data_dir() / "release-world", "t_rel4")
    tree.rename(tree.with_name("offline"))
    core.save_json(runs.run_dir("t_rel4") / "pr.json", {"at": 1, "state": "merged", "number": 12, "done": 4, "total": 4,
                                                        "url": "https://github.com/jasonrr/forge/pull/12", "head": "h"})

    def held(cid, header, text, labels, ask, sha, entries):
        decisions.create(
            "question", cid, held=True, wait=None,
            run={"repo": "o/r", "pane": None, "kind": "adhoc", "branch": "feat/export"},
            questions=[{"text": text, "header": header, "multi": False,
                        "options": [{"label": label, "description": ""} for label in labels]}],
            choices=[labels],
            release={"ask": ask, "repo": "o/r", "branch": "production", "sha": sha, "changes": entries})

    held("t_rel1", "Release", "**Release what is waiting (1 change)**", ["Release now"], "waiting", "c7",
         [{"number": 7, "title": "Export CSV", "sha": "c7"}])
    held("t_bug", "Root cause", "The release is not live.", ["Fix it", "Record it", "Dismiss it", "Roll back"], "not-live", "c9", [])
    held("t_fallback", "Not live", "No root cause was found.", ["Roll back", "Record it", "Dismiss it"], "not-live", "c10", [])
    return status.snapshot(time.time())


def test_a_run_has_a_release_key_that_is_null_until_it_merged_in_a_repo_that_deploys(home, monkeypatch):
    monkeypatch.setattr(release, "of", lambda run_card: None)
    pipeline_run(PIPE)
    run = one(PIPE)
    assert list(run)[-11] == "release" and run["release"] is None


def test_a_released_run_carries_its_release(home, monkeypatch):
    change = {"number": 9, "sha": "c9", "state": "deploying", "branch": "production", "base": "main",
              "deploy": {"state": "following", "sha": "c9", "run": {"url": "u"}}}
    monkeypatch.setattr(release, "of", lambda run_card: change)
    pipeline_run(PIPE)
    run = one(PIPE)
    assert run["release"] == {"branch": "production", "sha": "c9", "state": "deploying", "deploy": "u", "live_at": None,
                              "ci": None, "rollback": None, "rollback_stopped": None}
    assert run["state"] == "deploying"


@pytest.mark.parametrize("run, failed_run, shown", [
    (None, {"url": "bad"}, "bad"),  # the first poll already found the run failed
    ({"url": "passed"}, {"url": "bad"}, "bad"),  # one workflow passed, another failed
    ({"url": "passed"}, None, "passed"),  # the deploy passed and the live check failed
])
def test_a_release_that_is_not_live_gives_the_run_that_did_not_pass(monkeypatch, run, failed_run, shown):
    change = {"sha": "c9", "state": "not-live", "branch": "production",
              "deploy": {"state": "failed", "run": run, "failed_run": failed_run}}
    monkeypatch.setattr(release, "of", lambda run_card: change)
    assert release.public(PIPE)["deploy"] == shown


@pytest.mark.parametrize("state, shown", [("asked", "merged"), ("never", None), ("closed", None)])
def test_release_prints_asked_as_merged_and_nothing_for_what_will_not_release(monkeypatch, state, shown):
    change = {"sha": "c9", "state": state, "branch": "production", "deploy": None}
    monkeypatch.setattr(release, "of", lambda run_card: change)
    assert (release.public(PIPE) or {}).get("state") == shown


def test_a_pipeline_run_is_locked_in_with_step_and_tasks(home):
    pipeline_run(PIPE, tasks=("done", "pending", "pending"))
    run = one(PIPE)
    assert run["locked_in"] is True and run["role"] is None and run["step"] == "review"
    assert run["tasks"] == {"done": 1, "total": 3} and run["pr"] == "u"


def test_an_open_question_makes_the_state_asking_without_a_suffix(home):
    pipeline_run(PIPE)
    launch(PIPE)
    held(PIPE)
    run = one(PIPE)
    assert run["state"] == "asking" and run["text"].startswith("🟡 Your decision: ")


def test_a_role_run_is_locked_in(home):
    adhoc_run(PIPE, role="debugger")
    assert (one(PIPE)["locked_in"], one(PIPE)["role"]) == (True, "debugger")


def test_an_archived_or_unreadable_run_is_left_out(home, capsys):
    adhoc_run(PIPE, role="coder")
    stored.put(PIPE, "gone")
    runs.run_dir(OLD).mkdir(parents=True)
    (runs.run_dir(OLD) / "run.json").write_text("{not json")
    assert cli.standalone(["status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["runs"] == []


def test_decisions_list_prints_the_run_problems_status_does(home, capsys):
    pipeline_run(PIPE)
    stored.put(PIPE, "working")
    states.problem(PIPE, "refused", "x")
    assert cli.standalone(["decisions", "list", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)["problems"]
    assert [(p["card"], p["kind"], p["text"]) for p in got] == [(PIPE, "refused", "x")]
    assert got == status.snapshot()["problems"]


def test_a_run_is_listed_by_its_stored_state_not_its_card(home):
    pipeline_run(PIPE)
    stored.put(PIPE, "working")
    adhoc_run(OLD, branch="fix/x", role="coder", worktree="/w/x")
    stored.put(OLD, "gone")
    assert [r["card"] for r in status.snapshot()["runs"]] == [PIPE]


def test_status_prints_one_object_with_the_api(home, capsys):
    assert cli.standalone(["status", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert list(out) == ["api", "backend", "runs", "complete", "omitted", "releases", "requests", "reviews", "blocked", "problems", "repos"]
    assert out["api"] == 3 and out["backend"] == "files"


def test_status_lists_each_configured_repository_that_has_a_clone(home, monkeypatch):
    found = config.repos()
    assert status.snapshot()["repos"] == [{"repo": slug, "path": str(clone)} for slug, (clone, _, _) in found.items()]
    first = next(iter(found))
    shutil.rmtree(found[first][0])
    assert first not in [r["repo"] for r in status.snapshot()["repos"]]  # no folder: not listed
    assert status.is_clone(Path("/nonexistent/x")) is False
    bare = found[first][0]
    bare.mkdir()  # the folder is back, with no git data: not a clone
    assert first not in [r["repo"] for r in status.snapshot()["repos"]]
    (bare / ".git").write_text("gitdir: elsewhere")  # a linked worktree's file
    assert first in [r["repo"] for r in status.snapshot()["repos"]]
    monkeypatch.setattr(Path, "exists", lambda self: (_ for _ in ()).throw(PermissionError("no")))
    assert status.is_clone(found[first][0]) is False  # a folder that cannot be read is not listed, and the status still prints


def test_a_wait_is_under_blocked_not_under_requests(home, capsys):
    stored.make(PIPE, {"title": "T"}, "working")
    req = stored.wait(PIPE, opened="idle", detail="idle")
    assert cli.standalone(["status", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [r["card"] for r in out["blocked"]] == [req["id"]] and out["blocked"][0]["run_card"] == PIPE
    assert req["id"] not in [r["id"] for r in out["requests"]]


def test_decisions_list_and_launch_carry_the_api(home, capsys, monkeypatch):
    assert cli.standalone(["decisions", "list", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert list(out)[0] == "api" and out["api"] == 3
    monkeypatch.setattr(adhoc, "launch_run", lambda *args, **kwargs: {"card": "t_1"})
    assert cli.standalone(["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b.md",
                           "--role", "coder", "--verify", "x"]) == 0
    assert json.loads(capsys.readouterr().out) == {"api": 3, "card": "t_1"}


def test_a_pipeline_run_nothing_has_flushed_for_five_minutes_says_so(home):
    pipeline_run(PIPE)
    assert "muster flush" not in one(PIPE)["text"]  # a home never flushed says nothing
    runs.flush()
    assert "muster flush" not in one(PIPE)["text"]
    later = time.time() + 12 * 60
    run = next(r for r in status.snapshot(later)["runs"] if r["card"] == PIPE)
    assert run["text"].endswith(" · nothing has run `muster flush` for 12 min, so muster is not checking this run")
    progress.touch(PIPE, "launched")  # a run that moved since the last flush is not called unchecked
    os.utime(progress.activity(PIPE) / "launched", (later - 60, later - 60))
    assert "muster flush" not in next(r for r in status.snapshot(later)["runs"] if r["card"] == PIPE)["text"]


def working_run(cid="t_w1"):
    pipeline_run(cid)
    steps.save(cid, {"step": "coder", "tasks": [{"state": "pending"}]})
    launch(cid)
    stored.put(cid, "working")
    return cid


def test_a_covered_working_run_nothing_flushed_for_is_called_unchecked(home):
    cid = working_run()
    runs.flush()
    later = time.time() + 12 * 60
    run = next(r for r in status.snapshot(later)["runs"] if r["card"] == cid)
    assert run["run_state"] == "working" and "nothing has run `muster flush` for 12 min" in run["text"]


@pytest.mark.parametrize("name", ["deciding-merge", "merging"])
def test_status_can_read_a_legacy_step_while_the_run_is_locked(home, monkeypatch, name):
    cid = working_run()
    stored.put(cid, name)
    steps.save(cid, {**pipeline.load(cid), "step": "build"})

    def busy(*args, **kwargs):
        raise launcher.LaunchFailure("busy", "another launch or recover of this card is running")

    with monkeypatch.context() as locked:
        locked.setattr(launcher, "launch_lock", busy)
        assert one(cid)["run_state"] == name
        assert pipeline.load(cid)["step"] == "deciding-merge"
        assert runs.load(cid)["pipeline_state"]["step"] == "build"
    assert pipeline.load(cid)["step"] == "deciding-merge"
    assert runs.load(cid)["pipeline_state"]["step"] == "deciding-merge"


def test_a_working_run_has_a_state_and_no_problem(home):
    run = one(working_run())
    assert run["run_state"] == "working" and run["problem"] is None
    assert run["pane"] == "p1" and list(run)[5:7] == ["worktree", "pane"]
    assert list(run)[-10:] == ["run_state", "problem", "actor", "why", "kind", "chat", "approve", "reply", "problems", "worktree_own"]

def test_a_covered_run_says_who_acts_and_why(home):
    cid = working_run()
    run = one(cid)
    assert isinstance(run["run_state"], str)
    assert run["why"] is not None and run["why"].startswith(states.why(run["run_state"], run["actor"]))
    assert run["why"] == progress.why_line(run["run_state"], run["actor"], cid, time.time())

def test_a_run_that_is_not_covered_has_no_actor(home):
    adhoc_run(OLD)
    run = one(OLD)
    assert run["run_state"] is None and run["actor"] is None and run["why"] is None
    assert run["state"] == "unread"

def test_a_problem_shows_once_the_sweep_told_it(home, monkeypatch):
    cid = working_run()
    stored.put(cid, "recommended")  # it has no build request
    now = states.read(cid)["changed"] + 121
    monkeypatch.setattr(states, "live", lambda *a: pytest.fail("status reads the multiplexer"))
    before = status.snapshot(now)["runs"][0]
    assert before["run_state"] == "recommended" and before["problem"] is None and "do not fit" not in before["text"]
    monkeypatch.setattr(states, "notify", REAL)
    states.sweep(now)
    after = status.snapshot(now)["runs"][0]
    assert after["problem"].startswith("The records do not fit recommended") and after["text"] == before["text"] + " · " + after["problem"]


def test_a_told_stuck_session_run_shows_no_problem_but_a_finished_one_does(home, monkeypatch):
    cid = working_run()
    now = states.read(cid)["changed"] + 901
    monkeypatch.setattr(states, "live", lambda *a: False)
    monkeypatch.setattr(states, "notify", REAL)
    states.sweep(now)
    assert states.told(cid)
    assert status.snapshot(now)["runs"][0]["problem"] is None
    stored.put(cid, "finished")
    steps.save(cid, {"step": None, "pr": "u", "tasks": []})
    d = progress.activity(cid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "review").write_text("")
    now = states.read(cid)["changed"] + 3601
    states.sweep(now)
    assert "finished for 60 min" in status.snapshot(now)["runs"][0]["problem"]


def test_a_state_check_that_raises_still_returns_the_entry(home, monkeypatch):
    cid = working_run()

    def boom(*a, **k):
        raise ValueError("bad")

    monkeypatch.setattr(states, "check", boom)
    run = one(cid)
    assert run["run_state"] is None and run["problem"] is None


def real_worktree(tmp_path):
    """A real clone with a linked worktree on feat/x at tmp_path/wt. Returns (clone, worktree, the worktree's git dir)."""
    main, wt = tmp_path / "clone", tmp_path / "wt"
    subprocess.run(["git", "init", "-q", "-b", "main", str(main)], check=True)
    subprocess.run(["git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"],
                   check=True)
    subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "-b", "feat/x", str(wt)], check=True)
    return main, wt.resolve(), main / ".git" / "worktrees" / "wt"


def recorded_worktree(tmp_path, card):
    tmp_path.mkdir(parents=True, exist_ok=True)
    main, tree, git_dir = real_worktree(tmp_path)
    full_access_run(card, tree, main, "feat/x", {"multiplexer": "herdr-app", "pane": "t1"})
    core.save_json(git_dir / core.CARD_FILE, {"card": card, "kind": "full-access"})
    (git_dir / "muster-card.nonce").write_text("original")
    return main, tree, git_dir


def test_worktree_own_is_true_only_when_the_worktree_s_card_mark_names_the_run(home, tmp_path):
    _, wt, git_dir = real_worktree(tmp_path)
    assert status.worktree_own("t_a", str(wt)) is False  # no mark: a worktree no run made
    core.save_json(git_dir / launcher.OWNER_FILE, {"owner": "t_a", "branch": "feat/x"})  # a launch's mark
    assert status.worktree_own("t_a", str(wt)) is True
    assert status.worktree_own("t_b", str(wt)) is False
    (git_dir / launcher.OWNER_FILE).unlink()
    (git_dir / core.CARD_FILE).write_text(json.dumps({"card": "t_b", "kind": "full-access"}))  # a Full access run's mark
    assert status.worktree_own("t_b", str(wt)) is True
    assert status.worktree_own("t_a", str(wt)) is False
    (git_dir / core.CARD_FILE).write_text('{"card": "t_')  # a torn mark names no card
    assert status.worktree_own("t_b", str(wt)) is False
    assert status.worktree_own("t_a", str(tmp_path / "gone")) is False
    assert status.worktree_own("t_a", None) is False


def commit(tree, ago=0):
    when = f"@{int(time.time()) - ago} +0000"
    subprocess.run(["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c"],
                   check=True, env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})


def test_every_run_carries_its_last_two_hours(home):
    working_run()
    full_access_run(FULL)
    now = time.time()
    for cid, own in (("t_w1", False), (FULL, True)):
        launcher.append_receipt(runs.run_dir(cid), {"event": "tool", "failed": True}, {"session_id": "s1"}, now - 30)
        launcher.append_receipt(runs.run_dir(cid), {"event": "stop"}, {"session_id": "s1"}, now - 20)
        run = next(r for r in status.snapshot(now)["runs"] if r["card"] == cid)
        assert run["activity"] == progress.history(cid, now, full_access=own)
        # only a Full access run waits for the person after its agent's stop
        assert [run["activity"][key][-1] for key in ("tools", "failed", "waiting", "commits")] == [1, 1, int(own), 0]


def test_activity_counts_the_branch_s_own_commits(home, tmp_path):
    main, tree, _ = recorded_worktree(tmp_path, FULL)
    subprocess.run(["git", "-C", str(main), "update-ref", "refs/remotes/origin/main", "main"], check=True)
    assert sum(one(FULL)["activity"]["commits"]) == 0  # the commit of main under the branch is not the run's
    commit(tree, ago=3 * 3600)
    commit(tree, ago=1000)
    commit(tree)
    got = one(FULL)["activity"]["commits"]
    assert got[-1] == 1 and got[-4] == 1 and sum(got) == 2
    subprocess.run(["git", "-C", str(main), "worktree", "remove", "--force", str(tree)], check=True)
    assert sum(one(FULL)["activity"]["commits"]) == 0


def test_a_commit_read_that_fails_gives_zeros_and_has_a_short_limit(home, tmp_path, monkeypatch):
    main, _, _ = recorded_worktree(tmp_path, FULL)
    original, limits = core.run, []

    def hung(argv, *args, **kwargs):
        if "log" in argv:
            limits.append((argv[2], "--no-show-signature" in argv, core.LIMIT.get()))
            raise core.CommandError("git -C x: no answer in 5 s")
        return original(argv, *args, **kwargs)

    monkeypatch.setattr(core, "run", hung)
    run = one(FULL)
    assert run["activity"]["commits"] == [0] * 24 and run["worktree_own"] is True
    assert limits == [(str(main), True, status.OWN_WAIT)]  # the clone, never what the worktree's .git file names; no gpg


def test_worktree_own_gives_its_git_call_a_short_limit(home, tmp_path, monkeypatch):
    """Home polls status: a worktree whose git hangs (a dead mount, a lock) costs at most OWN_WAIT s, then reads false."""
    _, wt, _ = real_worktree(tmp_path)
    seen = []

    def hung(path):
        seen.append(core.LIMIT.get())
        raise core.CommandError("git -C x: no answer in 5 s")

    monkeypatch.setattr(launcher, "owner_of", hung)
    assert status.worktree_own("t_a", str(wt)) is False
    assert seen == [status.OWN_WAIT] and status.OWN_WAIT <= 5


def test_a_new_worktree_on_the_reused_branch_name_is_not_the_old_run_s(home, tmp_path):
    """#504: the old run's worktree is removed, and a new one is made at the same path on the same branch."""
    main, wt, _ = recorded_worktree(tmp_path, FULL)
    assert one(FULL)["worktree_own"] is True
    subprocess.run(["git", "-C", str(main), "worktree", "remove", "--force", str(wt)], check=True)
    subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", str(wt), "feat/x"], check=True)
    assert one(FULL)["worktree_own"] is False
    assert one(FULL)["worktree_presence"] == "unavailable"
    assert list(one(FULL))[-2:] == ["problems", "worktree_own"]


def test_hung_worktrees_cost_one_wait_in_all_not_one_each(home, tmp_path, monkeypatch):
    """A dead mount holds many worktrees: their git calls run side by side, so the status poll waits for the slowest, not the sum."""
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    cids = [f"t_{n:08x}" for n in range(6)]
    for cid in cids:
        full_access_run(cid, tree=tmp_path / cid, clone=tmp_path / "clone")
        decisions.create("build", cid, run={"kind": "full-access"}, actions=["merge"], choices=[["Merge"]])
    pipeline_run(PIPE)

    original = core.run
    limits = []

    def slow(argv, *args, **kwargs):
        if argv[3:5] == ["worktree", "list"]:
            limits.append(core.LIMIT.get())
            time.sleep(0.5)
            raise core.CommandError("git -C x: no answer in 5 s")
        return original(argv, *args, **kwargs)

    monkeypatch.setattr(core, "run", slow)
    start = time.monotonic()
    snapshot = status.snapshot()
    runs_found = {r["card"]: r for r in snapshot["runs"]}
    assert len(snapshot["requests"]) == 6
    assert all(req["unready"]["why"] == track.UNAVAILABLE for req in snapshot["requests"])
    assert set(runs_found) == {*cids, PIPE}
    assert limits == [status.OWN_WAIT] * 6
    for cid in cids:
        run = runs_found[cid]
        assert run["worktree_presence"] == "unavailable" and run["worktree_own"] is False
        assert run["text"] == track.UNAVAILABLE and run["reply"] is False and run["approve"] is None
    assert time.monotonic() - start < 2  # in series: 6 x 0.5 = 3 s


def test_a_run_is_dated_no_earlier_than_its_last_state_move(home):
    cid = working_run()
    folder = progress.activity(cid)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "review").write_text("u")
    old = time.time() - 8 * 86400
    for file in folder.iterdir():
        os.utime(file, (old, old))
    since = time.time()
    states.write_state(cid, since=since)
    assert one(cid)["updated_at"] == int(since)


def test_a_full_access_run_is_dated_by_a_denial_its_session_saw(home, tmp_path):
    """Review of PR #523: track.closed writes only the session file, so its time counts here too."""
    full_access_run(cid := "t_denied", tree=str(tmp_path))
    old, closed = time.time() - 2 * 86400, time.time()
    core.save_json(track.session_dir(cid) / "s1.json", {"state": "stopped", "at": old, "closed": closed, "agent": "claude",
                                                        "address": None, "ask": None, "gone": False})
    states.write_state(cid, since=old)
    for file in runs.run_dir(cid).iterdir():
        if file.is_file():
            os.utime(file, (old, old))
    assert one(cid)["updated_at"] == int(closed)


def test_moved_at_is_zero_for_a_run_with_no_state_dict():
    assert status.moved_at({}) == 0 and status.moved_at({"state": "launched"}) == 0
    assert status.moved_at({"state": {"since": 1234.9}}) == 1234


def merged_run(name, change_state=None, deploy=None):
    """A Sandboxed run in the stored state `name` whose pull request #70 merged with steps to activate. With
    `change_state`, its repo's real release record holds its change in that state; with None there is no record."""
    repo, url = "jasonrr/forge", "https://github.com/jasonrr/forge/pull/70"
    adhoc_run(PIPE, pipeline=True, role="coder", launched=True, worktree="/w/gone",
              state={"name": name, "since": time.time(), "count": 1, "next": None})
    steps.save(PIPE, {"step": None, "pr": url, "tasks": []})
    progress.launched(PIPE, runs.run_dir(PIPE), "x")
    progress.touch(PIPE, "review", url)
    progress.touch(PIPE, "activation", "steps t_act1")
    req = decisions.create("build", PIPE, run={"repo": repo, "branch": "feat/x", "base": "main"}, pr=url, head="a" * 40)
    decisions.transition(req["id"], ("open",), "done", outcome="✅ Merged\nMerged into main.")
    if change_state is None:
        return
    config.settings.update(repos=[f"{repo}=/c/forge"], deploy_branch=[f"{repo}=production"])
    rec = release.load(repo)
    rec.update(branch="production", base="main",
               deploy=deploy and {"sha": "c70", "cards": [PIPE], "branch": "production", **deploy},
               changes=[{"card": PIPE, "number": 70, "sha": "c70", "state": change_state, "title": "T", "request": None,
                         "decision": None, "merged_at": "2026-12-11T21:00:00Z", "live_at": time.time()}])
    core.save_json(release.path(repo), rec)


@pytest.mark.parametrize("name, change_state, deploy, text", [
    ("live", "live", {"state": "live"}, "✅ Live · PR #70 on production · checked "),
    ("not-released", "unreleased", None, "⏸ PR #70 merged · not released"),
    ("not-live", "not-live", {"state": "left"}, "⚠️ Not live · PR #70 on production"),
    ("merged", "held", None, "✅ PR #70 merged"),
])
def test_cleanup_s_record_does_not_change_the_row_of_a_run_with_a_release(home, name, change_state, deploy, text):
    """Cleanup records the merge once the release is settled. The row keeps the words of the run's stored state."""
    merged_run(name, change_state, deploy)
    assert not release.owns(PIPE)  # settled, so cleanup.resolve goes on to write its record
    before = one(PIPE)
    progress.mark_resolved(PIPE, time.time())
    after = one(PIPE)
    assert (before["state"], before["run_state"]) == (name, name) and before["text"].startswith(text)
    assert [after[k] for k in ("state", "run_state", "text")] == [before[k] for k in ("state", "run_state", "text")]


def test_a_merged_run_with_no_release_still_points_at_its_activation_row_after_cleanup(home):
    merged_run("merged")
    assert one(PIPE)["release"] is None
    progress.mark_resolved(PIPE, time.time())
    run = one(PIPE)
    assert (run["run_state"], run["state"]) == ("merged", "merged")
    assert run["text"] == "✅ PR #70 merged · not confirmed live at merge; current state in its Make it live row"


@pytest.mark.parametrize("full", [True, False], ids=["full-access", "old-builder"])
def test_a_run_that_is_not_sandboxed_shows_until_its_retirement_is_finished(home, full):
    full_access_run(OLD) if full else adhoc_run(OLD)
    rec = {**runs.load(OLD), "problems": [{"kind": "refused", "text": "r", "at": 1}, {"kind": "failing", "text": "f", "at": 1}]}

    def seen(retired):
        core.save_json(runs.run_dir(OLD) / "run.json", {**rec, **({"retired": retired} if retired else {})})
        snap = status.snapshot()
        return [r["card"] for r in snap["runs"]], sorted(p["kind"] for p in snap["problems"] if p["card"] == OLD)

    assert seen(None) == ([OLD], ["failing", "refused"])
    assert seen({"reason": "r", "at": 1}) == ([OLD], ["failing", "refused"])
    assert seen({"reason": "r", "at": 1, "archived": True}) == ([], ["failing"])  # LASTING


@pytest.mark.parametrize(("phase", "actor"), [
    ("requested", "engine"), ("stopping", "engine"), ("failed", "human"), ("stopped", None), ("merged", None),
])
def test_stop_status_preserves_run_state_and_hides_original_question(home, phase, actor):
    from muster import stopping

    pipeline_run(PIPE)
    held(PIPE)
    stored.put(PIPE, phase if phase in ("stopped", "merged") else "asking")
    error = "session closure uncertain" if phase == "failed" else None
    rid_of_stop = stopping.rid_of(PIPE)
    decisions.create("stop", PIPE, rid_of_stop,
                     status="done" if phase in ("stopped", "merged") else "executing",
                     shutdown={"phase": phase, "error": error})
    if phase == "stopped":
        decisions.update(rid_of_stop, pr_state="OPEN", pr_url="u")
    if phase == "merged":
        decisions.update(rid_of_stop, merged_pr="u")
    snapshot = status.snapshot()
    run, = snapshot["runs"]
    assert run["run_state"] == (phase if phase in ("stopped", "merged") else "asking")
    assert run["stop"] == {"phase": phase, "error": error}
    assert run["actor"] == actor
    assert snapshot["requests"] == []
    if phase == "stopped":
        assert "PR is draft" in run["text"]
    if phase == "merged":
        assert "Merge already completed" in run["text"] and "draft" not in run["text"]


def test_stop_eligibility_reflects_partial_launch_ownership(home):
    adhoc_run(PIPE, role="coder")
    stored.put(PIPE, "launch-failed")
    assert not status.snapshot()["runs"][0].get("can_stop")
    with states.lock(PIPE):
        runs.patch(PIPE, pane="p1")
    assert status.snapshot()["runs"][0]["can_stop"]


def test_phase_follows_the_terminal_or_relay_owner(home, tmp_path, monkeypatch):
    from muster import relay
    from muster.multiplexers import herdr_core

    monkeypatch.setattr(herdr_core, "track_address", lambda pane: None)

    _, worktree, _ = recorded_worktree(tmp_path, FULL)
    link = {"card": FULL}
    terminal = {"multiplexer": "herdr-core", "pane": "t1"}
    relayed = {"multiplexer": "relay", "pane": "ab12cd34"}
    pid = os.getpid()
    started = track.start_time(pid)
    registry = relay.folder() / "ab12cd34.json"

    def bind(path, session):
        core.save_json(registry, {"id": "ab12cd34", "session": "r1", "pid": pid, "started": started,
                                  "track": str(path), "track_version": 1, "state": "idle",
                                  "hook_owner": {"session": session, "pid": pid, "started": started}})

    def enter(session, address, skill, run=link):
        track.hooked(run, "prompt", {"session_id": session, "agent": "claude", "pid": pid,
                                     "address": address, "hook_event_name": "UserPromptSubmit",
                                     "prompt": "/forge:" + skill})

    enter("s1", terminal, "plan")
    enter("child", terminal, "build")
    assert one(FULL)["phase"] == "plan"

    bind(worktree, "r1")
    enter("r1", relayed, "brainstorm")
    enter("relay-child", relayed, "debug")
    assert one(FULL)["phase"] == "brainstorm"
    track.hooked(link, "session-end", {"session_id": "r1", "address": relayed})
    assert "phase" not in one(FULL)

    bind(worktree, "r2")
    enter("r2", relayed, "debug")
    assert one(FULL)["phase"] == "debug"  # the hook owner reset while the ACP id stayed r1

    other = "t_moved"
    _, destination, _ = recorded_worktree(tmp_path / "other", other)
    enter("r2", relayed, "build", {"card": other})
    assert "phase" not in one(other)
    bind(destination, "r2")
    assert one(FULL)["phase"] == "plan"
    assert one(other)["phase"] == "build"


def test_phase_is_the_last_skill_entered_when_a_build_agent_opens_beside_the_plan_agent(home, tmp_path, monkeypatch):
    from muster.multiplexers import herdr_core

    monkeypatch.setattr(herdr_core, "track_address", lambda pane: None)
    recorded_worktree(tmp_path, FULL)
    pid = os.getpid()

    def event(session, pane, at, name="prompt", prompt="go on", **more):
        track.hooked({"card": FULL}, name, {"session_id": session, "agent": "claude", "pid": pid, "at": at, "address": {
            "multiplexer": "herdr-core", "pane": pane}, "hook_event_name": "UserPromptSubmit", "prompt": prompt, **more})

    event("planner", "t1", 1, prompt="/forge:plan")
    event("builder", "t2", 2)
    assert one(FULL)["phase"] == "plan"  # the new agent has entered no skill yet
    event("builder", "t2", 3, prompt="/forge:build")
    event("reviewer", "t3", 4)
    event("child", "t2", 5, prompt="/forge:debug")  # a child in the builder's pane, whose process still runs
    event("planner", "t1", 6)  # the planner's own later events enter no skill
    assert one(FULL)["phase"] == "build"
    assert one(FULL)["chat"]["id"] == "planner"  # the chat stays with the first pane (#741)
    event("builder", "t2", 7, prompt="/other:skill")
    assert "phase" not in one(FULL)  # not "plan" again
    event("builder", "t2", 8, prompt="/forge:review-branch")
    assert one(FULL)["phase"] == "review-branch"
    event("builder", "t2", 9, name="session-end")
    event("reviewer", "t2", 10)
    assert "phase" not in one(FULL)  # the build is over, and the planner that is still open does not plan
    event("planner", "t1", 11, prompt="/forge:debug")
    assert one(FULL)["phase"] == "debug"


@pytest.mark.parametrize("over", ["cleared", "relay forgotten", "two Codex sessions in one pane"])
def test_an_older_agents_phase_does_not_come_back(home, tmp_path, monkeypatch, over):
    from muster import relay
    from muster.multiplexers import herdr_core

    monkeypatch.setattr(herdr_core, "track_address", lambda pane: None)
    _, worktree, _ = recorded_worktree(tmp_path, FULL)
    pid, started = os.getpid(), track.start_time(os.getpid())
    registry = relay.folder() / "ab12cd34.json"
    terminal, codex = {"multiplexer": "herdr-core", "pane": "t1"}, {"multiplexer": "herdr-core", "pane": "t2"}
    relayed = {"multiplexer": "relay", "pane": "ab12cd34"}

    def bind(session):
        core.save_json(registry, {"id": "ab12cd34", "session": "r", "pid": pid, "started": started, "track": str(worktree),
                                  "track_version": 1, "state": "idle",
                                  "hook_owner": {"session": session, "pid": pid, "started": started}})

    def event(session, address, at, prompt="go on", name="prompt", **who):
        track.hooked({"card": FULL}, name, {"session_id": session, "at": at, "address": address,
                     "hook_event_name": "UserPromptSubmit", "prompt": prompt, **(who or {"agent": "claude", "pid": pid})})

    event("planner", terminal, 1, "/forge:plan")
    if over == "two Codex sessions in one pane":
        event("c1", codex, 2, agent="codex")
        event("c2", codex, 3, "$forge:build", agent="codex")
    else:
        bind("r1")
        event("r1", relayed, 2, "/forge:build")
        assert one(FULL)["phase"] == "build"
        if over == "cleared":
            event("r1", relayed, 3, name="session-end")
            bind("r2")
            event("r2", relayed, 4)
        else:
            registry.unlink()
    assert "phase" not in one(FULL)


def test_a_session_saved_before_phase_at_counts_from_its_start(home, tmp_path, monkeypatch):
    from muster.multiplexers import herdr_core

    monkeypatch.setattr(herdr_core, "track_address", lambda pane: None)
    recorded_worktree(tmp_path, FULL)
    for at, (session, skill) in enumerate([("a-planner", "plan"), ("b-builder", "build")], 1):
        track.hooked({"card": FULL}, "prompt", {"session_id": session, "agent": "claude", "pid": os.getpid(), "at": at, "address": {
            "multiplexer": "herdr-core", "pane": session}, "hook_event_name": "UserPromptSubmit", "prompt": "/forge:" + skill})
        path = track.session_dir(FULL) / f"{track.session_name({'session_id': session})}.json"
        core.save_json(path, {k: v for k, v in json.loads(path.read_text()).items() if k != "phase_at"})
    assert one(FULL)["phase"] == "build"


def test_phase_stays_unknown_when_terminal_cannot_distinguish_sessions(home, tmp_path, monkeypatch):
    from muster.multiplexers import herdr_core

    monkeypatch.setattr(herdr_core, "track_address", lambda pane: None)
    recorded_worktree(tmp_path, FULL)
    link = {"card": FULL}
    for session, skill in [("s1", "plan"), ("s2", "build")]:
        track.hooked(link, "prompt", {"session_id": session, "agent": "codex", "address": {
            "multiplexer": "herdr-core", "pane": "t1"}, "hook_event_name": "UserPromptSubmit",
            "prompt": "$forge:" + skill})
    assert "phase" not in one(FULL)


@pytest.mark.parametrize("state", ["live", "not-live"])
@pytest.mark.parametrize("archived", [False, True])
def test_status_retains_release_for_missing_run(home, monkeypatch, state, archived):
    rec = {"repo": "o/r", "branch": "production", "base": "main", "deploy": None,
           "changes": [{"card": "t_missing", "number": 7, "pr": "u", "sha": "c7", "state": state}]}
    monkeypatch.setattr(release, "every", lambda: [("o/r", rec)])
    if archived:
        monkeypatch.setattr(status, "records", lambda *args, **kwargs: iter([("t_missing", {"kind": "full-access", "retired": {"archived": True}}, None)]))
    assert release.archived({"t_missing"}) == []
    result = status.snapshot()
    [row] = result["releases"]
    assert row["card"] == "t_missing" and row["state"] == state and row["pr"] == "u"
    assert all(r["card"] != "t_missing" for r in result["runs"])


@pytest.mark.parametrize("with_deploy", [False, "forward", "rollback"])
def test_archived_release_rows_keep_each_prs_own_outcome(home, monkeypatch, with_deploy):
    rec = {"repo": "o/r", "branch": "production", "base": "main", "deploy": None,
           "changes": [{"card": "t_missing", "number": n, "pr": f"u{n}", "sha": f"c{n}", "state": state}
                       for n, state in ((7, "not-live"), (9, "live"))]}
    monkeypatch.setattr(release, "every", lambda: [("o/r", rec)])
    if with_deploy:
        rec["deploy"] = {"cards": ["t_missing"], "sha": "c9", "commits": ["c9"],
                         "state": "live", "run": {"url": "new-deploy"}, "rollback": with_deploy == "rollback"}
        if with_deploy == "rollback":
            rec["deploy"]["sha"] = "r90"
            rec["reverts"] = [{"sha": "r90", "commits": ["c9"]}]
    rows = release.archived(set())
    assert rows[0]["deploy"] is None
    assert rows[1]["deploy"] == ("new-deploy" if with_deploy else None)
    assert [(r["number"], r["sha"], r["state"]) for r in rows] == [(7, "c7", "not-live"), (9, "c9", "live")]


def test_manual_push_carried_change_keeps_deploy_facts(home):
    rec = {"repo": "o/r", "branch": "production", "base": "main", "deploy": {
        "cards": ["t7", "t9"], "sha": "c9", "commits": ["c9"], "rollback": False},
        "changes": [{"card": "t7", "sha": "c7"}, {"card": "t9", "sha": "c9"}]}
    assert release.recorded(rec, rec["changes"][0])["deploy"] is rec["deploy"]


def test_exact_membership_excludes_older_pr_even_for_rollback(home):
    rec = {"repo": "o/r", "branch": "production", "base": "main", "deploy": {
        "cards": ["same"], "sha": "r90", "commits": ["r90"], "rollback": True, "change_shas": ["c9"]},
        "changes": [{"card": "same", "sha": "c7"}, {"card": "same", "sha": "c9"}]}
    assert release.recorded(rec, rec["changes"][0])["deploy"] is None
    assert release.recorded(rec, rec["changes"][1])["deploy"] is rec["deploy"]


def test_status_reports_incomplete_records_and_recovers(home, capsys):
    adhoc_run(OLD)
    bad = runs.run_dir(BLOCKED) / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{")
    assert status.main(None) == 0
    result = json.loads(capsys.readouterr().out)
    assert [r["card"] for r in result["runs"]] == [OLD]
    assert result["complete"] is False
    assert len(result["omitted"]) == 1
    bad.unlink()
    result = status.snapshot()
    assert result["complete"] is True
    assert result["omitted"] == []


def test_status_reports_projection_failure_and_empty_scan(home, monkeypatch):
    assert status.snapshot()["complete"] is True
    adhoc_run(OLD)
    adhoc_run(BLOCKED)
    original = status.entry

    def project(card, *args, **kwargs):
        if card == BLOCKED:
            raise FileNotFoundError("run disappeared")
        return original(card, *args, **kwargs)

    monkeypatch.setattr(status, "entry", project)
    result = status.snapshot()
    assert [r["card"] for r in result["runs"]] == [OLD]
    assert result["complete"] is False
    assert len(result["omitted"]) == 1


def test_status_reports_failure_filtering_a_run(home, monkeypatch):
    adhoc_run(OLD)
    adhoc_run(BLOCKED)
    original = status.over

    def over(card, rec):
        if card == BLOCKED:
            raise OSError("cannot inspect run")
        return original(card, rec)

    monkeypatch.setattr(status, "over", over)
    result = status.snapshot()
    assert [r["card"] for r in result["runs"]] == [OLD]
    assert result["complete"] is False
    assert len(result["omitted"]) == 1


def test_status_reports_unreadable_run_directory(home, monkeypatch):
    original = Path.iterdir

    def iterdir(path):
        if path == runs.runs_dir():
            raise PermissionError("denied")
        return original(path)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    result = status.snapshot()
    assert result["complete"] is False
    assert len(result["omitted"]) == 1


def test_status_reports_presence_projection_failure(home, monkeypatch):
    full_access_run(FULL)
    adhoc_run(OLD)
    monkeypatch.setattr(track, "worktree_presence", lambda rec: (_ for _ in ()).throw(OSError("unavailable")))
    result = status.snapshot()
    assert [r["card"] for r in result["runs"]] == [OLD]
    assert result["complete"] is False
    assert len(result["omitted"]) == 1


def test_ownership_readers_refuse_incomplete_absence(home):
    bad = runs.run_dir(BLOCKED) / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{")
    with pytest.raises(core.LaunchError, match="run.*read"):
        adhoc.branch_holder("jasonrr/forge", "fix/missing")
    with pytest.raises(core.LaunchError, match="run.*read"):
        track.own_run("jasonrr/forge", "/tmp/missing", "nonce")
    full_access_run(FULL)
    assert adhoc.branch_holder("jasonrr/forge", "feat/full") == FULL
    assert track.own_run("jasonrr/forge", "/tmp", "original")[0] == FULL


def test_release_investigation_refuses_incomplete_scan_and_ignores_full_access(home, monkeypatch):
    rec = {"deploy": {"sha": "abcdef123456"}}
    monkeypatch.setattr(release, "cards_of", lambda rec: ([], None))
    bad = runs.run_dir(BLOCKED) / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{")
    full_access_run(FULL, branch="fix/not-live-abcdef1")
    with pytest.raises(core.LaunchError, match="run.*read"):
        release.investigate("jasonrr/forge", rec)


def test_relay_refuses_incomplete_scan_for_missing_link(home, tmp_path, monkeypatch):
    from muster import events, relay

    (tmp_path / ".git").write_text("gitdir: elsewhere")
    monkeypatch.setattr(events, "context", lambda path: None)
    bad = runs.run_dir(BLOCKED) / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{")
    obj = object.__new__(relay.Relay)
    obj.track = str(tmp_path)
    assert "could not be read" in obj.branch_refusal()


def test_status_reports_run_file_permission_error(home, monkeypatch):
    adhoc_run(OLD)
    path = runs.run_dir(OLD) / "run.json"
    original = Path.read_text
    monkeypatch.setattr(Path, "exists", lambda self: False if self == path else True)
    def read_text(self, *args, **kwargs):
        if self == path:
            raise PermissionError("denied")
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", read_text)
    result = status.snapshot()
    assert result["complete"] is False


def test_invalid_run_record_shape_makes_ownership_unknown(home):
    bad = runs.run_dir(BLOCKED) / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("[]")
    assert status.snapshot()["complete"] is False
    with pytest.raises(core.LaunchError, match="run.*read"):
        adhoc.branch_holder("jasonrr/forge", "fix/missing")


def test_malformed_problems_omit_only_the_affected_run(home):
    adhoc_run(OLD)
    adhoc_run(BLOCKED, problems=[1])
    result = status.snapshot()
    assert [r["card"] for r in result["runs"]] == [OLD]
    assert result["complete"] is False
    assert len(result["omitted"]) == 1


def test_record_disappearing_after_stat_is_omitted(home, monkeypatch):
    adhoc_run(OLD)
    path = runs.run_dir(OLD) / "run.json"
    original = Path.read_text

    def read_text(self, *args, **kwargs):
        if self == path:
            raise FileNotFoundError("disappeared")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    omitted = []
    assert list(status.records(omitted)) == []
    assert len(omitted) == 1


@pytest.mark.parametrize("record", [{"repo": 123, "launch": {}}, {"repo": "o/r", "role": "coder"},
                                   {"repo": "o/r", "pipeline": True, "launch": None},
                                   {"repo": "o/r", "role": "coder", "launch": {}}])
def test_malformed_ownership_record_is_omitted(home, record):
    core.save_json(runs.run_dir(OLD) / "run.json", record)
    omitted = []
    assert list(status.records(omitted)) == []
    assert len(omitted) == 1


def test_relay_refuses_when_git_link_cannot_be_stated(home, tmp_path, monkeypatch):
    from muster import events, relay

    monkeypatch.setattr(events, "context", lambda path: None)
    original = Path.stat

    def stat(self, *args, **kwargs):
        if self == tmp_path / ".git":
            raise PermissionError("denied")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    obj = object.__new__(relay.Relay)
    obj.track = str(tmp_path)
    assert "could not be read" in obj.branch_refusal()


def test_closed_session_with_live_run_and_missing_launch_is_incomplete(home):
    adhoc_run(OLD, role="coder", closed=True)
    path = runs.run_dir(OLD) / "run.json"
    record = json.loads(path.read_text())
    del record["launch"]
    core.save_json(path, record)
    stored.put(OLD, "finished")
    assert status.snapshot()["complete"] is False


def test_dangling_run_record_is_incomplete(home, capsys):
    bad = runs.run_dir(BLOCKED) / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.symlink_to(bad.parent / "missing")
    assert status.main(None) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["complete"] is False
    assert len(result["omitted"]) == 1


def test_native_phase_follows_a_move(home, tmp_path, monkeypatch):
    _, first, _ = recorded_worktree(tmp_path, FULL)
    other = "t_native_other"
    _, second, _ = recorded_worktree(tmp_path / "second", other)
    owner = {"pid": 123, "started": "start"}
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    address = {"multiplexer": "orca", "pane": "term"}
    path = track.binding_path("orca", "term")
    def enter(card, checkout, phase, at):
        core.save_json(path, {"owner": owner, "card": card, "track": str(checkout), "at": at})
        track.hooked({"card": card}, "prompt", {"session_id": "s", "agent": "claude", "address": address,
                     "native_track": True, "native_reporter": 123, "at": at + 1,
                     "hook_event_name": "UserPromptSubmit", "prompt": "/forge:" + phase})

    enter(FULL, first, "plan", 1)
    assert one(FULL)["phase"] == "plan"
    enter(other, second, "build", 3)
    assert "phase" not in one(FULL)
    assert one(other)["phase"] == "build"


@pytest.mark.parametrize("agent", ["pi", "claude"])
def test_a_session_on_tmux_takes_send_and_stop_by_its_inbox(home, tmp_path, monkeypatch, agent):
    recorded_worktree(tmp_path, FULL)
    inbox, outbox = agent_inbox.for_launch(tmp_path / "box", 1)
    event = {"session_id": "s1", "agent": agent, "address": {"multiplexer": "tmux", "pane": "tmux:1"}}
    track.hooked({"card": FULL}, "prompt", event)
    asked = []
    real = track.no_inbox
    monkeypatch.setattr(track, "no_inbox", lambda s: asked.append(s and s["session"]) or real(s))
    run = one(FULL)
    assert asked.count("s1") == 1  # one ps for the row, its reply and its chat
    monkeypatch.setattr(track, "no_inbox", real)
    why = "This agent has no inbox. Restart this agent."
    assert (run["reply"], run["reply_why"]) == (False, why)
    assert run["chat"] == {"id": "s1", "agent": agent, "lines": True, "interrupt": False, "state": "working",
                           "reply": False, "reply_why": why}
    (outbox / "ready.json").write_text(json.dumps({"pid": os.getpid(), "started": None}))
    track.hooked({"card": FULL}, "prompt", {**event, "inbox": str(inbox), "outbox": str(outbox)})
    run = one(FULL)
    assert run["reply"] is True and "reply_why" not in run
    assert run["chat"] == {"id": "s1", "agent": agent, "lines": True, "interrupt": True, "state": "working", "reply": True}
