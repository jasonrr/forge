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
from datetime import datetime, timezone

import pytest

from muster import adhoc, cli, config, core, decisions, events, multiplexers, publish, release, runs, status, track
from tests.test_decisions import Inbox
from tests.test_events import ns
from tests.test_release import FakeGh, deploy_run
from tests.test_runs import clone, machine, srt  # noqa: F401 - fixtures
from tests.test_track_merge import URL
from tests.test_track_merge import Gh as MergeGh
from tests.test_track_sessions import QUESTION

SEEN = set()  # the (state, actor) pairs seen(): one per row of track.ROWS
pytestmark = pytest.mark.xdist_group("track_walk")  # one worker runs this module, so the SEEN check at its end sees every walk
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
        self.alive = False

    def agent(self, pane):
        return {"pane": pane, "agent_status": "idle"} if self.alive else None  # gone unless a step says it lives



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
    SEEN.add((state, actor))
    return run


def hook(monkeypatch, wt, event, session, **payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"cwd": str(wt), "session_id": session, **payload})))
    assert events.hook(ns(event)) == 0


def builds(card):
    return decisions.for_run_card(card, "build")


def replies(box, card, expected):
    """`muster reply`: whether the agent's inbox was given the text (False: nothing)."""
    box.seen.clear()
    code = cli.standalone(["reply", card, "--text", "go on"])
    assert code == (0 if expected else 1)
    assert [c["text"] for c in box.seen if c["op"] in ("start", "follow_up")][-1:] == (["go on"] if expected else [])


def tap(req):
    cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL])
    return decisions.load(req["id"])


def test_the_walk(standalone_home, tmp_path, monkeypatch, capsys, request):
    config.load_file()
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    gh = Gh()

    def run(argv, env=None, **kw):
        return gh(argv, env=env, **kw) if argv[0] == "gh" else real_git(argv)

    monkeypatch.setattr(core, "run", run)
    mux = Mux()
    box = Inbox(tmp_path / "box")
    request.addfinalizer(lambda: (box.over.set(), box.thread.join()))

    def agent_hook(monkeypatch, wt, event, session, **payload):
        hook(monkeypatch, wt, event, session, agent="pi", **box.keys, **payload)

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
    agent_hook(monkeypatch, wt, "prompt", "s1", address=ADDRESS)
    assert seen(card, "working", "session")["reply"] is True
    replies(box, card, True)
    moved = wt.with_name("moved")
    wt.rename(moved)
    track.sweep()
    assert seen(card, "working", "session")["worktree_presence"] == "unavailable"
    clock[0] += track.QUIET
    row = seen(card, "unavailable", "human")
    assert row["worktree_presence"] == "unavailable" and row["worktree_own"] is False
    replies(box, card, False)
    moved.rename(wt)
    with monkeypatch.context() as patch:
        def timeout(*args, **kwargs):
            raise core.CommandTimeout()
        patch.setattr(track, "git_path", timeout)
        row = seen(card, "unknown", "nobody")
        assert row["worktree_presence"] == "unknown" and not row["reply"] and not row["approve"]
    assert seen(card, "quiet", "nobody")["worktree_presence"] == "available"
    agent_hook(monkeypatch, wt, "prompt", "s1", address=ADDRESS)
    assert seen(card, "working", "session")["worktree_presence"] == "available"


    agent_hook(monkeypatch, wt, "ask", "s1", address=ADDRESS, **QUESTION)
    assert "Which color?" in seen(card, "asking", "human")["why"]
    assert seen(card, "asking", "human")["reply"] is False
    replies(box, card, False)
    agent_hook(monkeypatch, wt, "prompt", "s1", address=ADDRESS)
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
    agent_hook(monkeypatch, wt, "permission", "s1", address=ADDRESS, **QUESTION)
    tapper.join()
    signal.signal(signal.SIGTERM, mine)
    assert looked["run"] and len(looked["requests"]) == 1
    assert '"behavior": "allow"' in capsys.readouterr().out
    agent_hook(monkeypatch, wt, "prompt", "s1", hook_event_name="PostToolUse", tool_name="AskUserQuestion",
         tool_input={**QUESTION["tool_input"], "answers": {"Which color?": "Red"}})  # PostToolUse adds the answers
    seen(card, "working", "session")

    agent_hook(monkeypatch, wt, "stop", "s1", address=ADDRESS)
    assert seen(card, "waiting", "human")["reply"] is True
    replies(box, card, True)
    clock[0] += 86400
    seen(card, "idle", "nobody")

    agent_hook(monkeypatch, wt, "prompt", "s1")
    clock[0] += 900
    seen(card, "quiet", "nobody")
    agent_hook(monkeypatch, wt, "stop", "s1")
    clock[0] += 1
    agent_hook(monkeypatch, wt, "prompt", "s2", address=ADDRESS)
    clock[0] += 900
    runs.flush()
    seen(card, "ended-session", "human")

    clock[0] += 1
    agent_hook(monkeypatch, wt, "prompt", "s3")
    agent_hook(monkeypatch, wt, "stop", "s3")
    gh.listed = True
    gh.pr.update(isDraft=True, body="- [x] T1 a\n- [ ] T2 b\n")
    clock[0] += 180
    runs.flush()
    assert "1 of 2 tasks done" in seen(card, "waiting", "human")["why"]

    gh.pr["isDraft"] = False
    agent_hook(monkeypatch, wt, "prompt", "s3")
    clock[0] += 180
    runs.flush()
    assert "reviews PR" in seen(card, "working", "session")["why"]
    assert builds(card) == []
    passed, gh.pr["statusCheckRollup"] = gh.pr["statusCheckRollup"], [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}]
    mux.alive = True  # its agent lives, so the sweep does not end the session: the note can be sent
    agent_hook(monkeypatch, wt, "stop", "s3", address=ADDRESS)
    runs.flush()
    os.utime(runs.runs_dir() / "flush.lock", (clock[0], clock[0]))  # use the walk’s clock for the flush too
    assert seen(card, "ready", "nobody")["why"] == "PR #3 is not ready to merge: its checks still run"
    [held] = [r for r in status.snapshot()["requests"] if r["kind"] == "build"]
    assert held["unready"]["why"] == "its checks still run" and tap(held)["status"] == "open" and gh.merges == []
    gh.pr["statusCheckRollup"] = passed
    clock[0] += 61
    runs.flush()
    assert seen(card, "ready", "human")["reply"] is True  # REPLY holds ready now
    mux.alive = False
    [req] = [r for r in status.snapshot()["requests"] if r["kind"] == "build"]
    assert req["actions"] == ["merge"]

    gh.pr["statusCheckRollup"] = [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}]
    refused = tap(req)
    assert "Not merged: " in refused["outcome"] and "checks running" in refused["outcome"] and gh.merges == []
    [fresh] = [r for r in builds(card) if r["status"] == "open"]
    gh.pr["statusCheckRollup"] = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]
    clock[0] += 61
    runs.flush()  # the sweep reads the checks again (CHECKS_SOON)
    assert tap(fresh)["status"] == "done" and len(gh.merges) == 1
    clock[0] += 180
    runs.flush()
    seen(card, "merged", "human")
    assert [r for r in decisions.read_all(False) + decisions.read_all(True) if r["kind"] == "release"] == []

    sh("git", "-C", str(main), "worktree", "remove", "--force", str(wt))
    runs.flush()
    assert card not in [r["card"] for r in status.snapshot()["runs"]]
    assert runs.load(card)["retired"]["reason"] == "worktree gone"


def test_a_removed_worktree_ends_and_a_sandboxed_launch_takes_the_branch(machine, clone, srt, tmp_path, monkeypatch, capsys):  # noqa: F811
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
    SEEN.add(("ended", None))

    launched = adhoc.launch_run(clone["path"], "feat/y", "Fix the thing", clone["brief"], role="coder", verify="true")
    assert runs.load(card)["retired"]["reason"] == "a Sandboxed run took the branch"
    on_branch = [r for r in status.snapshot()["runs"] if r["branch"] == "feat/y"]
    assert [r["card"] for r in on_branch] == [launched["card"]] and on_branch[0]["kind"] != "full-access"


def test_a_sandboxed_launch_waits_for_the_release_of_a_merged_run(machine, clone, srt, tmp_path, monkeypatch):  # noqa: F811
    sim = core.run
    real = tmp_path / "real"
    main, wt = real / "clone", real / "wt"

    def run(argv, env=None, **kw):
        return real_git(argv) if argv[0] == "git" and str(real) in " ".join(argv) else sim(argv, env=env)

    monkeypatch.setattr(core, "run", run)
    config.settings.update(repos=[f"o/r={main}@main"], deploy_branch=["o/r=production"])
    core.save_json(release.path("o/r"), release.load("o/r"))
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/y", str(wt))
    card = track.make(wt)
    core.save_json(runs.run_dir(card) / "pr.json", {"at": time.time(), "state": "merged", "number": 3, "url": URL})
    sh("git", "-C", str(main), "worktree", "remove", "--force", str(wt))

    with pytest.raises(core.LaunchError, match=f"already has run {card}") as refused:
        adhoc.launch_run(clone["path"], "feat/y", "Fix the thing", clone["brief"], role="coder", verify="true")
    assert "release" in str(refused.value) and "new branch" in str(refused.value)
    assert "retired" not in runs.load(card) and card in [r["card"] for r in status.snapshot()["runs"]]

    rec = release.load("o/r")
    rec["changes"] = [{"card": card, "number": 3, "sha": "c3", "state": "unreleased"}]
    core.save_json(release.path("o/r"), rec)
    adhoc.launch_run(clone["path"], "feat/y", "Fix the thing", clone["brief"], role="coder", verify="true")
    assert runs.load(card)["retired"]["reason"] == "a Sandboxed run took the branch"


def test_muster_archive_ends_a_full_access_run(standalone_home, machine, clone, srt, tmp_path, monkeypatch, capsys):  # noqa: F811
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


class ReleaseGh(FakeGh):
    """The release tests' GitHub, with the pull request of the run's branch, which `gh pr merge` merges."""

    def __init__(self):
        super().__init__()
        self.opens(3)

    def opens(self, number):
        url = URL.replace("/3", f"/{number}")
        self.prs[url] = {**MergeGh().pr, "number": number, "url": url, "title": f"Change {number}", "headRefOid": f"h{number}"}

    def merge(self, number, title):
        url = URL.replace("/3", f"/{number}")
        old = self.prs[url]
        super().merge(number, title)
        self.prs[url] = {**old, **self.prs[url]}

    def __call__(self, argv, env=None, **kw):
        if argv[:3] == ["gh", "pr", "merge"]:
            self.merge(self.prs[argv[3]]["number"], self.prs[argv[3]]["title"])
            return ""
        return super().__call__(argv, env=env, **kw)


@pytest.fixture
def ships(standalone_home, tmp_path, monkeypatch, capsys):
    """A Full access run with a ready pull request, in a repository that deploys from production and asks first."""
    main, wt = tmp_path / "clone", tmp_path / "wt"
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))
    path = standalone_home / "config.toml"
    kept = [line for line in path.read_text().splitlines() if not line.startswith("repos ")]
    path.write_text("\n".join([*kept, f'repos = ["o/r={main}@main"]', 'deploy_branch = ["o/r=production"]',
                               'live_check = ["o/r=true"]', ""]))
    config.load_file()
    gh, clock = ReleaseGh(), [time.time()]
    monkeypatch.setattr(core, "run", lambda argv, env=None, **kw: real_git(argv) if argv[0] == "git" else gh(argv, env=env))
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    monkeypatch.setattr(time, "time", lambda: clock[0])

    def no_debugger(*a, **k):
        raise core.LaunchError("no srt")

    monkeypatch.setattr(adhoc, "launch_run", no_debugger)  # so a failed deploy asks Roll back, Record it or Dismiss it
    card = track.make(wt)
    runs.flush()  # the release record starts here: a merge before it is not asked about
    assert builds(card)[0]["status"] == "open"
    return {"gh": gh, "clock": clock, "card": card, "main": main, "wt": wt}


def passes(s, seconds=180):
    s["clock"][0] += seconds
    runs.flush()
    os.utime(runs.runs_dir() / "flush.lock", (time.time(), time.time()))


def asked(card, choice):
    """Answer the run's one open release question, as Home does."""
    [req] = [r for r in decisions.for_run_card(card, "question") if r["status"] == "open"]
    cli.standalone(["decisions", "answer", req["id"], "--choice", choice])


def test_the_walk_of_a_release_that_waits_for_ci(ships):
    s, card = ships, ships["card"]
    s["gh"].ci["c3"] = [deploy_run("in_progress", "")]
    assert tap(builds(card)[0])["status"] == "done"
    passes(s, 1)
    run = seen(card, "merged", "nobody")
    assert run["text"] == "PR #3 merged · it cannot be released yet"
    [req] = [r for r in status.snapshot()["requests"] if r["release"]]
    assert req["unready"] == {"label": release.NOW, "why": "CI still runs on c3", "stuck": False}
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", release.NOW]) == 1
    del s["gh"].ci["c3"]
    passes(s, 60)
    assert seen(card, "merged", "human")["text"] == "PR #3 merged · the release is your decision"
    asked(card, release.NOW)
    passes(s, 0)
    seen(card, "releasing", "engine")


def test_the_walk_of_a_merge_that_the_queue_drops(ships):
    """#852: GitHub queues the merge, then takes the pull request out of its queue. The head does not change."""
    s, card = ships, ships["card"]
    s["gh"].merge = lambda number, title: s["gh"].prs[URL].update(isInMergeQueue=True)
    assert decisions.result_of(tap(builds(card)[0])) == "queued"
    passes(s)
    seen(card, "ready", "nobody")
    assert len(builds(card)) == 1
    s["gh"].prs[URL]["isInMergeQueue"] = False
    passes(s)
    seen(card, "ready", "human")
    assert [r["status"] for r in builds(card)] == ["open", "failed"]
    passes(s)
    assert len(builds(card)) == 2
    del s["gh"].merge
    assert decisions.result_of(tap(builds(card)[0])) == "merged"


def remove(s):
    sh("git", "-C", str(s["main"]), "worktree", "remove", "--force", str(s["wt"]))


def ends(s, gone):
    """The release is settled: a run whose worktree is gone is retired by the next sweep, any other keeps its row."""
    passes(s)
    assert (s["card"] in [r["card"] for r in status.snapshot()["runs"]]) is not gone
    assert bool((runs.load(s["card"]).get("retired") or {}).get("archived")) is gone


@pytest.mark.parametrize("gone", [False, True], ids=["worktree-stays", "worktree-gone"])
@pytest.mark.parametrize("by", ["tap", "github"])
@pytest.mark.parametrize("end", ["live", "not-live", "not-live-record", "not-released"])
def test_the_walk_of_a_release(ships, end, by, gone, monkeypatch):
    s, card = ships, ships["card"]
    if by == "tap":
        assert tap(builds(card)[0])["status"] == "done"
    else:  # the agent's own `gh pr merge`, or a person on GitHub
        s["gh"].merge(3, "Change 3")
    if gone:
        remove(s)
    passes(s, 1 if by == "tap" or gone else 180)  # the tap and the lost worktree need no wait for an old reading
    run = seen(card, "merged", "human")
    assert run["text"] == "PR #3 merged · the release is your decision" and run["release"]["state"] == "merged"
    assert [r["run_card"] for r in status.snapshot()["requests"] if r["release"]] == [card]

    if end == "not-released":
        asked(card, release.DONT)
        release.tick()
        assert seen(card, "not-released", None)["text"] == "⏸ PR #3 merged · not released"
        ends(s, gone)
        return
    asked(card, release.NOW)
    passes(s, 0)
    assert s["gh"].branches["production"][-1] == "c3"
    assert "following the deploy" in seen(card, "releasing", "engine")["text"]
    if end == "live":
        s["gh"].runs["c3"] = [deploy_run()]
        release.tick()
        run = seen(card, "live", "cleanup")
        assert run["text"].startswith("✅ Live · PR #3 on production · checked ") and run["release"]["state"] == "live"
        assert run["updated_at"] == int(s["clock"][0])
    else:
        s["gh"].runs["c3"] = [deploy_run(conclusion="failure", n=55)]  # FakeGh has the log of run 55
        passes(s, 0)
        passes(s, 0)
        assert seen(card, "not-live", "human")["text"].startswith("⚠️ Not live · PR #3 on production")
        if end == "not-live-record":
            calls = []

            def post(owner, record):
                calls.append(record)
                if len(calls) == 1:
                    raise core.LaunchError("GitHub unavailable")
                return "https://github.com/o/r/issues/42"

            monkeypatch.setattr(publish, "record_check", post)
            asked(card, release.RECORD)
            release.tick()
            run = seen(card, "not-live", "engine")
            assert run["why"] == "retrying publication of engine check facts"
            assert run["text"] == "Retrying publication of engine check facts"
            release.tick()
            assert len(calls) == 2 and calls[0] == calls[1]
        else:
            asked(card, release.DISMISS)
            release.tick()
        seen(card, "not-live", None)
    ends(s, gone)


def test_a_second_pull_request_of_the_worktree_is_released_after_the_first(ships):
    s, card = ships, ships["card"]
    tap(builds(card)[0])
    passes(s)
    s["gh"].opens(5)  # the agent goes on in the same worktree while PR #3 waits for its answer
    passes(s)
    run = seen(card, "ready", "human")
    assert run["release"] is None and run["pr"].endswith("/5")
    s["gh"].merge(5, "Change 5")
    remove(s)
    passes(s)
    run = seen(card, "merged", "human")  # the first one's Release request is still open
    assert "PR #3" in run["text"] and run["pr"].endswith("/3")
    assert [c["number"] for c in release.load("o/r")["changes"]] == [3]
    asked(card, release.NOW)
    passes(s)
    s["gh"].runs["c3"] = [deploy_run()]
    passes(s)
    passes(s)
    assert [(c["number"], c["state"]) for c in release.load("o/r")["changes"]] == [(5, "asked")]
    assert release.load("o/r")["deploy"]["cards"] == []
    assert "PR #5" in seen(card, "merged", "human")["text"]
    asked(card, release.NOW)
    passes(s, 0)
    s["gh"].runs["c5"] = [deploy_run(n=2)]
    release.tick()
    assert "PR #5" in seen(card, "live", "cleanup")["text"]


@pytest.mark.parametrize("gone", [False, True], ids=["worktree-stays", "worktree-gone"])
def test_a_merge_and_a_new_pull_request_before_the_next_read_still_ask_about_the_merge(ships, gone):
    """Issue #591: PR #3 merged on GitHub and PR #5 opened before the run's reading saw the merge."""
    s, card = ships, ships["card"]
    s["gh"].merge(3, "Change 3")
    s["gh"].opens(5)
    if gone:
        remove(s)
    passes(s)
    assert [(c["number"], c["state"]) for c in release.load("o/r")["changes"]] == [(3, "asked")]
    [req] = [r for r in decisions.for_run_card(card, "question") if r["status"] == "open"]
    assert "PR #3 is merged into main." in req["questions"][0]["text"]
    assert not (runs.load(card).get("retired") or {}).get("archived")
    run = seen(card, "merged", "human") if gone else seen(card, "ready", "human")
    assert ("PR #3" in run["text"]) if gone else (run["pr"].endswith("/5") and run["release"] is None)


@pytest.mark.parametrize("gone", [False, True], ids=["worktree-stays", "worktree-gone"])
def test_a_second_pull_request_takes_the_place_of_a_first_whose_release_was_refused(ships, gone):
    """Issue #590: CI failed on PR #3's commit, and the agent fixes it with PR #5 from the same worktree."""
    s, card = ships, ships["card"]
    tap(builds(card)[0])
    passes(s)
    s["gh"].ci["c3"] = [deploy_run(conclusion="failure")]
    asked(card, release.NOW)
    passes(s)
    assert s["gh"].branches["production"] == ["c0"]
    [run] = status.snapshot()["runs"]
    assert run["text"] == "⏸ PR #3 merged · held for later"
    s["gh"].opens(5)
    passes(s)
    s["gh"].merge(5, "Change 5")
    s["gh"].ci["c5"] = [deploy_run(n=2)]
    if gone:
        remove(s)
    for _ in range(3):
        passes(s)
    assert [(c["number"], c["state"]) for c in release.load("o/r")["changes"]] == [(5, "asked")]
    [req] = [r for r in decisions.open_requests() if r["kind"] == "question"]
    assert req["run_card"] == card and "PR #5 is merged into main." in req["questions"][0]["text"]
    assert "PR #5" in seen(card, "merged", "human")["text"]
    asked(card, release.NOW)
    passes(s, 0)
    assert s["gh"].branches["production"][-1] == "c5"
    assert "PR #5" in seen(card, "releasing", "engine")["text"]
    s["gh"].runs["c5"] = [deploy_run()]
    release.tick()
    assert "PR #5" in seen(card, "live", "cleanup")["text"]
    ends(s, gone)


def test_a_second_run_in_the_repository_with_a_held_change_goes_with_the_release_of_the_new_pull_request(ships):
    """Issue #590 with another run in the repository: its held change goes out with PR #5, and one request asks."""
    s, card = ships, ships["card"]
    wt2 = s["wt"].parent / "wt2"
    sh("git", "-C", str(s["main"]), "worktree", "add", "-b", "feat/y", str(wt2))
    other = track.make(wt2)
    wt3 = s["wt"].parent / "wt3"
    sh("git", "-C", str(s["main"]), "worktree", "add", "-b", "feat/z", str(wt3))
    third = track.make(wt3)
    assert other and third and len({card, other, third}) == 3
    tap(builds(card)[0])
    passes(s)
    s["gh"].branches["main"].append("c4")  # the other run's PR #4 was merged and its release held for later
    s["gh"].messages["c4"] = "Change 4 (#4)"
    rec = release.load("o/r")
    s["gh"].branches["main"].append("c2")
    s["gh"].messages["c2"] = "Change 2 (#2)"
    rec["changes"].append({"card": third, "number": 2, "pr": URL.replace("/3", "/2"), "sha": "c2", "title": "Change 2",
                           "run_branch": "feat/z", "merged_at": None, "state": "held", "request": None, "decision": None})
    rec["changes"].append({"card": other, "number": 4, "pr": URL.replace("/3", "/4"), "sha": "c4", "title": "Change 4",
                           "run_branch": "feat/y", "merged_at": None, "state": "held", "request": None, "decision": None})
    core.save_json(release.path("o/r"), rec)
    s["gh"].ci["c3"] = [deploy_run(conclusion="failure")]
    asked(card, release.NOW)
    passes(s)
    assert s["gh"].branches["production"] == ["c0"]
    s["gh"].opens(5)
    passes(s)
    s["gh"].merge(5, "Change 5")
    s["gh"].ci["c5"] = [deploy_run(n=2)]
    for _ in range(3):
        passes(s)
    assert {c["number"]: c["state"] for c in release.load("o/r")["changes"]} == {2: "held", 4: "held", 5: "asked"}
    [req] = [r for r in decisions.open_requests() if r["kind"] == "question"]
    assert req["run_card"] == card and "PR #5 is merged into main." in req["questions"][0]["text"]
    assert req["release"]["sha"] == "c5" and {"c2", "c4", "c5"} <= {c["sha"] for c in req["release"]["changes"]}
    assert release.of(third)["carried_by"] == 5
    carried = release.of(other)
    assert carried["carried_by"] == 5
    core.save_json(runs.run_dir(other) / "pr.json", {"at": s["clock"][0], "state": "merged", "number": 4, "url": URL.replace("/3", "/4")})
    assert "PR #5" in seen(other, "merged", "cleanup")["text"]
    asked(card, release.NOW)
    assert release.of(other)["carried_by"] == 5
    assert "waiting" in seen(card, "releasing", "engine")["text"].lower()
    rec = release.load("o/r")
    target = next(c for c in rec["changes"] if c["number"] == 5)
    # A merge queue can merge both in the same second. The request proves membership.
    next(c for c in rec["changes"] if c["number"] == 4)["merged_at"] = target["merged_at"]
    release.settle_asked("o/r", rec, target)
    assert "waiting" in seen(card, "releasing", "engine")["text"].lower()
    assert release.of(other)["carried_by"] == 5
    passes(s, 0)
    assert s["gh"].branches["production"][-1] == "c5"
    s["gh"].runs["c5"] = [deploy_run()]
    release.tick()
    assert {c["number"]: c["state"] for c in release.load("o/r")["changes"]} == {2: "live", 4: "live", 5: "live"}
    assert "PR #5" in seen(card, "live", "cleanup")["text"]


def test_a_younger_run_on_the_branch_takes_the_pull_request_and_the_older_run_never_does(ships):
    """Issue #592: PR #3 is live, the worktree is made again on the branch, and PR #9 opens and merges after that."""
    s, card = ships, ships["card"]
    tap(builds(card)[0])
    passes(s)
    asked(card, release.NOW)
    passes(s, 0)
    s["gh"].runs["c3"] = [deploy_run()]
    release.tick()
    assert "PR #3" in seen(card, "live", "cleanup")["text"]
    remove(s)
    again = s["wt"].parent / "wt-again"  # a new folder: the older run's own folder stays gone
    sh("git", "-C", str(s["main"]), "worktree", "add", str(again), "feat/x")
    s["clock"][0] += 600
    younger = track.make(again)
    assert younger and younger != card
    assert runs.load(younger)["made"] > runs.load(card)["made"]
    s["clock"][0] += 600
    s["gh"].opens(9)
    s["gh"].merge(9, "Change 9")
    for _ in range(4):
        passes(s)
    assert (runs.load(card).get("retired") or {}).get("archived")
    old = track.pr_of(card)
    assert old.get("number") != 9 and (old.get("last_merged") or {}).get("number") != 9
    assert [(c["card"], c["state"]) for c in release.load("o/r")["changes"] if c["number"] == 9] == [(younger, "asked")]
    [req] = [r for r in decisions.open_requests() if r["kind"] == "question"]
    assert req["run_card"] == younger and "PR #9 is merged into main." in req["questions"][0]["text"]
    assert "PR #9" in seen(younger, "merged", "human")["text"]


def test_a_merge_before_the_worktree_was_made_again_is_the_older_run_s(ships):
    """PR #3 merges and the worktree is made again on the branch before the next read: the older run asks about it."""
    s, card = ships, ships["card"]
    s["gh"].merge(3, "Change 3")
    s["gh"].prs[URL]["closedAt"] = datetime.fromtimestamp(s["clock"][0] + 10, timezone.utc).isoformat()
    remove(s)
    again = s["wt"].parent / "wt-again"
    sh("git", "-C", str(s["main"]), "worktree", "add", str(again), "feat/x")
    s["clock"][0] += 60  # the older run's reading is fresh still
    younger = track.make(again)
    assert younger and younger != card
    passes(s, 0)
    passes(s)
    assert [(c["card"], c["number"], c["state"]) for c in release.load("o/r")["changes"]] == [(card, 3, "asked")]
    assert track.pr_of(younger) == {"at": s["clock"][0], "state": "none"}
    asked(card, release.NOW)
    passes(s, 0)
    s["gh"].runs["c3"] = [deploy_run()]
    release.tick()
    passes(s)
    assert (runs.load(card).get("retired") or {}).get("archived")
    assert [c["number"] for c in release.load("o/r")["changes"]] == [3]


def test_a_pull_request_opened_and_merged_after_the_last_read_is_released_when_the_worktree_is_gone(ships):
    """Issue #592: PR #3 is live, and PR #9 opens and merges and the worktree goes before the next read."""
    s, card = ships, ships["card"]
    tap(builds(card)[0])
    passes(s)
    asked(card, release.NOW)
    passes(s, 0)
    s["gh"].runs["c3"] = [deploy_run()]
    release.tick()
    assert "PR #3" in seen(card, "live", "cleanup")["text"]
    s["gh"].opens(9)
    s["gh"].merge(9, "Change 9")
    remove(s)
    passes(s)
    assert not (runs.load(card).get("retired") or {}).get("archived")
    passes(s)
    assert [(c["number"], c["state"]) for c in release.load("o/r")["changes"]] == [(9, "asked")]
    assert "PR #9" in seen(card, "merged", "human")["text"]
    asked(card, release.NOW)
    passes(s, 0)
    assert s["gh"].branches["production"][-1] == "c9"
    s["gh"].runs["c9"] = [deploy_run(n=2)]
    release.tick()
    assert "PR #9" in seen(card, "live", "cleanup")["text"]
    ends(s, True)


def test_a_release_outlives_a_worktree_that_went_with_a_second_pull_request_open(ships):
    s, card = ships, ships["card"]
    tap(builds(card)[0])
    passes(s)
    s["gh"].opens(5)
    passes(s)
    remove(s)
    passes(s)
    assert "PR #3" in seen(card, "merged", "human")["text"]
    asked(card, release.NOW)
    passes(s, 0)
    s["gh"].runs["c3"] = [deploy_run()]
    release.tick()
    assert status.snapshot()["runs"][0]["pr"].endswith("/5")  # settled: the row is the open pull request's, and ends
    ends(s, True)


def test_a_turn_that_ends_with_helpers_running_wraps_up(standalone_home, tmp_path, monkeypatch, capsys):
    config.load_file()
    monkeypatch.setattr(core, "run", lambda argv, env=None, **kw: "[]" if argv[0] == "gh" else real_git(argv))
    main, wt = tmp_path / "clone", tmp_path / "wt"
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/x", str(wt))
    assert cli.standalone(["track", "--cwd", str(wt)]) == 0
    card = capsys.readouterr().out.strip()
    hook(monkeypatch, wt, "prompt", "s1")
    seen(card, "working", "session")
    hook(monkeypatch, wt, "stop", "s1", background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}])
    seen(card, "wrapping", "nobody")
    hook(monkeypatch, wt, "prompt", "s1")
    seen(card, "working", "session")
    hook(monkeypatch, wt, "stop", "s1", background_tasks=[])
    seen(card, "waiting", "human")


def test_every_row_was_walked(whole_module):
    assert SEEN == set(track.ROWS)


@pytest.mark.parametrize("change", ["archive", "partial", "move", "reuse", "replace"])
def test_hook_after_worktree_change(ships, monkeypatch, change):
    card, wt, main = ships["card"], ships["wt"], ships["main"]
    if change == "archive":
        track.end(card, "archived")
    elif change == "partial":
        core.save_json(runs.run_dir(card) / "run.json", runs.load(card) | {"retired": {"archived": False}})
    elif change == "replace":
        sh("git", "-C", main, "worktree", "remove", wt)
        sh("git", "-C", main, "worktree", "add", wt, "feat/x")
    else:
        new = wt.with_name("new")
        sh("git", "-C", main, "worktree", "move", wt, new)
        sh("git", "-C", new, "checkout", "--detach")
        if change == "reuse":
            sh("git", "-C", main, "worktree", "add", wt, "feat/x")
            assert track.make(wt) != card
        track.sweep()
        assert "retired" not in runs.load(card)
        wt = new
    hook(monkeypatch, wt, "prompt", "fresh", recover_link=True, agent="pi", address=ADDRESS)
    _, link = events.context(wt)
    current = link["card"]
    assert track.sessions(current)[0]["session"] == "fresh"
    assert (current == card) == (change in ("move", "reuse"))
    assert link["worktree"] == runs.load(current)["launch"]["path"] == str(wt.resolve())
    assert track.worktree_presence(runs.load(current)) == "available"
    if change == "replace":
        assert track.worktree_presence(runs.load(card)) == "removed"
