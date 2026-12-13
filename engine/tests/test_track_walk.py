"""walk: a Full access run's rows (track.ROWS), each reached through the engine's own entries.

The entries are `muster track`, the hook events, `runs.flush()`, the tap of the Merge request and `adhoc.launch_run`; the
story reads each state through `status.snapshot()`. test_every_row_was_walked fails when track.ROWS gains a row nobody walks.
"""
import io
import json
import os
import signal
import subprocess
import threading
import time

import pytest

from muster import adhoc, cli, config, core, decisions, events, multiplexers, runs, status, track
from tests.test_events import ns
from tests.test_runs import board, clone, srt  # noqa: F401 - fixtures
from tests.test_track_merge import Gh as MergeGh
from tests.test_track_sessions import QUESTION

SEEN = set()  # the states seen(): one per row of track.ROWS
LABEL = "Merge PR #3"
ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


class Gh(MergeGh):
    """The merge test's gh over one pull request, with a list that is empty until the test opens it."""

    def __init__(self):
        super().__init__()
        self.listed = False

    def __call__(self, argv, env=None, **kw):
        if argv[:3] == ["gh", "pr", "list"]:
            assert argv[argv.index("--head") + 1] == "feat/x"
            return json.dumps([self.pr] if self.listed else [])
        return super().__call__(argv, env=env, **kw)


class Mux:
    def __init__(self):
        self.alive, self.calls, self.status = False, [], "idle"

    def agent(self, pane):
        return {"pane": pane, "agent_status": self.status} if self.alive else None  # gone unless a reply step says it lives

    def prompt(self, pane, text):
        self.calls.append(("prompt", pane, text))

    def queue(self, pane, text):
        self.calls.append(("queue", pane, text))


def sh(*argv):
    return subprocess.run(argv, check=True, capture_output=True, text=True).stdout.strip()


def real_git(argv):
    if argv[3:] == ["remote", "get-url", "origin"]:
        return "git@github.com:o/r.git\n"
    done = subprocess.run(argv, capture_output=True, text=True)
    if done.returncode:
        raise core.CommandError(f"{' '.join(argv[:3])}: exit {done.returncode}")
    return done.stdout


def seen(card, state, actor):
    [run] = [r for r in status.snapshot()["runs"] if r["card"] == card]
    assert run["kind"] == "full-access" and run["run_state"] == state and run["actor"] == actor, run
    assert (run["run_state"], run["actor"]) in track.ROWS and run["why"] and run["text"], run
    SEEN.add(state)
    return run


def hook(monkeypatch, wt, event, session, **payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"cwd": str(wt), "session_id": session, **payload})))
    assert events.hook(ns(event)) == 0


def builds(card):
    return decisions.for_run_card(card, "build")


def replies(mux, card, typed):
    """`muster reply` while the agent lives: what the multiplexer was asked to type (None: nothing)."""
    mux.alive, mux.calls, mux.status = True, [], "working" if typed == "queue" else "idle"
    code = cli.standalone(["reply", card, "--text", "go on"])
    mux.alive = False
    assert (code, mux.calls) == ((0, [(typed, "t1", "go on")]) if typed else (1, []))


def tap(req):
    cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL])
    return decisions.load(req["id"])


def test_the_walk(standalone_home, tmp_path, monkeypatch, capsys, board_wire):
    config.load_file()
    monkeypatch.setattr(core, "kanban", board_wire)  # the board on files: run() holds none
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    gh = Gh()

    def run(argv, env=None, **kw):
        return gh(argv, env=env, **kw) if argv[0] == "gh" else real_git(argv)

    monkeypatch.setattr(core, "run", run)
    mux = Mux()
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    main, wt = tmp_path / "clone", tmp_path / "wt"
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))

    assert cli.standalone(["track", "--cwd", str(wt)]) == 0
    card = capsys.readouterr().out.strip()
    assert not list((config.data_dir() / "cards").glob("*/*.json"))  # no card is made
    hook(monkeypatch, wt, "prompt", "s1", address=ADDRESS)
    assert seen(card, "working", "session")["reply"] is True
    replies(mux, card, "queue")

    hook(monkeypatch, wt, "ask", "s1", address=ADDRESS, **QUESTION)
    assert "Which color?" in seen(card, "asking", "human")["why"]
    assert seen(card, "asking", "human")["reply"] is False
    replies(mux, card, None)
    hook(monkeypatch, wt, "prompt", "s1", address=ADDRESS)
    seen(card, "working", "session")

    looked = {}

    def tap_it():  # the human, in Home: look at the run, then tap the request
        for _ in range(500):
            if decisions.open_requests():
                looked["run"] = seen(card, "asking", "human")
                looked["requests"] = [r for r in status.snapshot()["requests"] if r.get("run_card") == card]
                return cli.standalone(["decisions", "answer", decisions.open_requests()[0]["id"], "--choice", "Red"])
            time.sleep(0.01)

    mine = signal.getsignal(signal.SIGTERM)  # bridge.wait takes SIGTERM for the process
    tapper = threading.Thread(target=tap_it)
    tapper.start()
    capsys.readouterr()
    hook(monkeypatch, wt, "permission", "s1", address=ADDRESS, **QUESTION)
    tapper.join()
    signal.signal(signal.SIGTERM, mine)
    assert looked["run"] and len(looked["requests"]) == 1
    assert '"behavior": "allow"' in capsys.readouterr().out
    hook(monkeypatch, wt, "prompt", "s1", hook_event_name="PostToolUse", tool_name="AskUserQuestion",
         tool_input={**QUESTION["tool_input"], "answers": {"Which color?": "Red"}})  # PostToolUse adds the answers
    seen(card, "working", "session")

    hook(monkeypatch, wt, "stop", "s1", address=ADDRESS)
    assert seen(card, "waiting", "human")["reply"] is True
    replies(mux, card, "prompt")
    clock[0] += 86400
    seen(card, "idle", "nobody")

    hook(monkeypatch, wt, "prompt", "s1")
    clock[0] += 900
    seen(card, "quiet", "nobody")
    hook(monkeypatch, wt, "stop", "s1")
    clock[0] += 1
    hook(monkeypatch, wt, "prompt", "s2", address=ADDRESS)
    clock[0] += 900
    runs.flush()
    seen(card, "ended-session", "human")

    clock[0] += 1
    hook(monkeypatch, wt, "prompt", "s3")
    hook(monkeypatch, wt, "stop", "s3")
    gh.listed = True
    gh.pr.update(isDraft=True, body="- [x] T1 a\n- [ ] T2 b\n")
    clock[0] += 180
    runs.flush()
    assert "1 of 2 tasks done" in seen(card, "waiting", "human")["why"]

    gh.pr["isDraft"] = False
    hook(monkeypatch, wt, "prompt", "s3")
    clock[0] += 180
    runs.flush()
    assert "reviews PR" in seen(card, "working", "session")["why"]
    assert builds(card) == []
    hook(monkeypatch, wt, "stop", "s3")
    runs.flush()
    assert seen(card, "ready", "human")["reply"] is False
    [req] = [r for r in status.snapshot()["requests"] if r["kind"] == "build"]
    assert req["actions"] == ["merge"]

    gh.pr["statusCheckRollup"] = [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}]
    refused = tap(req)
    assert "Not merged: " in refused["outcome"] and "checks running" in refused["outcome"] and gh.merges == []
    [fresh] = [r for r in builds(card) if r["status"] == "open"]
    gh.pr["statusCheckRollup"] = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]
    assert tap(fresh)["status"] == "done" and len(gh.merges) == 1
    clock[0] += 180
    runs.flush()
    seen(card, "merged", "cleanup")
    assert [r for r in decisions.read_all(False) + decisions.read_all(True) if r["kind"] == "release"] == []

    sh("git", "-C", str(main), "worktree", "remove", "--force", str(wt))
    runs.flush()
    assert card not in [r["card"] for r in status.snapshot()["runs"]]
    assert runs.load(card)["retired"]["reason"] == "worktree gone"


def test_a_removed_worktree_ends_and_a_sandboxed_launch_takes_the_branch(board, clone, srt, tmp_path, monkeypatch, capsys):  # noqa: F811
    sim = core.run
    real = tmp_path / "real"
    main, wt = real / "clone", real / "wt"

    def run(argv, env=None, **kw):
        return real_git(argv) if argv[0] == "git" and str(real) in " ".join(argv) else sim(argv, env=env)

    monkeypatch.setattr(core, "run", run)
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/y", str(wt))
    card = track.make(wt)
    sh("git", "-C", str(main), "worktree", "remove", "--force", str(wt))
    got = track.answer(runs.load(card), time.time())
    assert got["state"] == "ended" and got["actor"] is None
    SEEN.add("ended")

    launched = adhoc.launch_run(clone["path"], "feat/y", "Fix the thing", clone["brief"], role="coder", verify="true")
    assert runs.load(card)["retired"]["reason"] == "a Sandboxed run took the branch"
    on_branch = [r for r in status.snapshot()["runs"] if r["branch"] == "feat/y"]
    assert [r["card"] for r in on_branch] == [launched["card"]] and on_branch[0]["kind"] != "full-access"


def test_muster_archive_ends_a_full_access_run(standalone_home, board, clone, srt, tmp_path, monkeypatch, capsys):  # noqa: F811
    sim = core.run
    real = tmp_path / "real"
    main, wt = real / "clone", real / "wt"

    def run(argv, env=None, **kw):
        return real_git(argv) if argv[0] == "git" and str(real) in " ".join(argv) else sim(argv, env=env)

    monkeypatch.setattr(core, "run", run)
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/z", str(wt))
    card = track.make(wt)
    rec = runs.load(card)
    capsys.readouterr()
    assert cli.standalone(["archive", card]) == 0
    assert json.loads(capsys.readouterr().out) == {"card": card, "state": "gone"}
    assert card not in [r["card"] for r in status.snapshot()["runs"]]
    assert adhoc.branch_holder(rec["repo"], rec["branch"]) is None


def test_every_row_was_walked():
    if os.environ.get("PYTEST_XDIST_WORKER"):  # each worker fills its own SEEN; the serial run (scripts/test-engine.sh) checks it
        pytest.skip("SEEN is per process under pytest-xdist")
    assert SEEN == {state for state, _ in track.ROWS}
