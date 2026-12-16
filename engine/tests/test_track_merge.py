"""A ready pull request of a Full access run gets a Merge request, and the tap merges it."""
import errno
import json
import time

import pytest

from muster import cli, config, core, decisions, inbox, runs, track

NOW = 1_000_000.0
CARD = "t_fa1"
URL = "https://github.com/o/r/pull/3"
LABEL = "Merge PR #3"


RUNNING = [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}]
PASSED = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]


class Gh:
    """gh pr list, view and merge over one mutable pull request."""

    def __init__(self):
        self.pr = {"number": 3, "url": URL, "state": "OPEN", "isDraft": False, "headRefOid": "h1", "headRefName": "feat/x",
                   "baseRefName": "main", "isCrossRepository": False, "body": "", "mergeStateStatus": "CLEAN",
                   "autoMergeRequest": None, "mergeCommit": None,
                   "statusCheckRollup": [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]}
        self.merges = []

    def __call__(self, argv, env=None, **kw):
        if argv[:3] == ["gh", "pr", "list"]:
            return json.dumps([self.pr])
        if argv[:3] == ["gh", "pr", "view"]:
            return json.dumps({k: self.pr[k] for k in argv[argv.index("--json") + 1].split(",")})
        if argv[:3] == ["gh", "pr", "merge"]:
            self.merges.append(argv)
            self.pr.update(state="MERGED", mergeCommit={"oid": "c" * 40})
            return ""
        raise AssertionError(argv)


@pytest.fixture
def gh(standalone_home, tmp_path, monkeypatch):
    config.load_file()
    fake = Gh()
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    monkeypatch.setattr(core, "run", fake)
    core.save_json(runs.run_dir(CARD) / "run.json", {
        "card": CARD, "repo": "o/r", "branch": "feat/x", "base": "main", "title": "feat/x", "kind": track.KIND,
        "worktree": str(tmp_path), "launch": {"clone": "/c", "branch": "feat/x", "base": "main", "path": str(tmp_path)}})
    track.session_dir(CARD).mkdir(parents=True, exist_ok=True)
    return fake


def builds():
    return decisions.for_run_card(CARD, "build")


def sweep(now=NOW):
    assert track.sweep(now) is not False


def test_a_ready_pull_request_gets_one_merge_request(gh):
    sweep()
    sweep(NOW + 1000)
    (req,) = builds()
    assert {k: req[k] for k in ("run", "head", "pr", "base", "actions", "choices", "recommended", "hints", "review",
                                "summary", "feedback", "activation", "cycle", "proposal", "wait")} == {
        "run": {"repo": "o/r", "branch": "feat/x", "base": "main", "kind": "full-access"}, "head": "h1", "pr": URL,
        "base": "main", "actions": ["merge"], "choices": [[LABEL]], "recommended": None,
        "hints": [f"• {LABEL}: puts it into main now, as it stands."], "review": "", "summary": "", "feedback": None,
        "activation": None, "cycle": 1, "proposal": None, "wait": None}
    assert req["questions"] == [{"text": "PR #3 is ready. Merge it?", "header": "Build", "multi": False,
                                 "options": [{"label": LABEL, "description": ""}]}]


@pytest.mark.parametrize("change", [{"isDraft": True}, {"state": "CLOSED"}])
def test_no_request_unless_ready(gh, change):
    gh.pr.update(change)
    sweep()
    assert builds() == []


FAILED = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"}]
CANNOT = [({"statusCheckRollup": RUNNING}, ("ready", "nobody", "PR #3 is ready · checks running")),
          ({"mergeStateStatus": "DIRTY"}, ("waiting", "human", "PR #3 cannot merge: it conflicts with its base branch")),
          ({"statusCheckRollup": FAILED}, ("waiting", "human", "PR #3 cannot merge: the check ci did not pass"))]


def row():
    a = track.answer(runs.load(CARD), NOW)
    return a["state"], a["actor"], a["why"]


@pytest.mark.parametrize("change, said", CANNOT)
def test_a_pull_request_that_cannot_merge_now_gets_no_merge_request_until_it_can(gh, change, said):
    gh.pr.update(change)
    sweep()
    assert builds() == [] and row() == said
    gh.pr.update(statusCheckRollup=PASSED, mergeStateStatus="CLEAN")
    sweep(NOW + 1000)
    assert [r["status"] for r in builds()] == ["open"]
    assert row() == ("ready", "human", "PR #3 is ready: the merge is your decision")


@pytest.mark.parametrize("change", [c for c, _ in CANNOT] + ["working"])
def test_an_open_merge_request_goes_while_no_tap_can_merge_and_comes_back(gh, change):
    sweep()
    assert [r["status"] for r in builds()] == ["open"]
    agent = track.session_dir(CARD) / "a.json"
    if change == "working":  # the agent took the work up again at the same head (a conflict it resolves, a review)
        core.save_json(agent, {"state": "working", "at": NOW + 995, "agent": "claude", "address": None, "ask": None, "gone": False})
    else:
        gh.pr.update(change)
    sweep(NOW + 1000)
    (gone,) = builds()
    assert (gone["status"], gone["outcome"]) == ("stale", track.HELD)
    gh.pr.update(statusCheckRollup=PASSED, mergeStateStatus="CLEAN")
    if change == "working":
        core.save_json(agent, {"state": "stopped", "at": NOW + 1500, "agent": "claude", "address": None, "ask": None, "gone": False})
    sweep(NOW + 2000)
    assert sorted(r["status"] for r in builds()) == ["open", "stale"]


def test_a_working_session_makes_no_request(gh):
    core.save_json(track.session_dir(CARD) / "a.json", {"state": "working", "at": NOW - 5, "agent": "claude",
                                                         "address": None, "ask": None, "gone": False})
    sweep()
    assert builds() == []


def test_a_moved_head_supersedes_without_a_review_request(gh, monkeypatch):
    sweep()
    (old,) = builds()

    def no_review(*a, **k):
        raise AssertionError("review")

    monkeypatch.setattr(decisions, "review_card", no_review)
    gh.pr["headRefOid"] = "h2"
    assert "stale" in decisions.obsolete(old)
    sweep(NOW + 1000)
    assert {r["head"]: r["status"] for r in builds()} == {"h1": "stale", "h2": "open"}


def test_a_merged_pull_request_ends_the_request(gh):
    sweep()
    (req,) = builds()
    gh.pr["state"] = "MERGED"
    assert "MERGED" in decisions.obsolete(req)


def test_a_request_that_no_longer_stands_makes_the_next_sweep_read_the_pull_request_again(gh, monkeypatch):
    sweep()
    (req,) = builds()
    gh.pr["state"] = "MERGED"
    assert "MERGED" in decisions.obsolete(req)
    assert track.pr_of(CARD)["at"] == 0
    lists = []
    monkeypatch.setattr(core, "run", lambda argv, **kw: lists.append(argv) or gh(argv) if argv[:3] == ["gh", "pr", "list"] else gh(argv, **kw))
    sweep(NOW + 1)
    assert len(lists) == 1 and track.pr_of(CARD)["state"] == "merged"
    assert len(builds()) == 1


def test_the_tap_on_a_merged_pull_request_makes_the_next_sweep_read_it_again(gh, monkeypatch):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    gh.pr["state"] = "MERGED"
    decisions.execute(req["id"])
    assert decisions.load(req["id"])["status"] == "failed" and gh.merges == []
    lists = []
    monkeypatch.setattr(core, "run", lambda argv, **kw: lists.append(argv) or gh(argv) if argv[:3] == ["gh", "pr", "list"] else gh(argv, **kw))
    sweep(NOW + 1)
    assert len(lists) == 1 and track.pr_of(CARD)["state"] == "merged"
    assert [r["status"] for r in builds()] == ["failed"]


def disk_full_for_pr_json(monkeypatch):
    """core.save_json fails for runs/<card>/pr.json only, as on a full disk; every other file saves."""
    real = core.save_json

    def save(path, data):
        if path.name == "pr.json":
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(path, data)

    monkeypatch.setattr(core, "save_json", save)


def test_an_unwritable_pr_json_does_not_stop_a_dead_request_from_ending(gh, monkeypatch):
    sweep()
    (req,) = builds()
    gh.pr["state"] = "CLOSED"
    disk_full_for_pr_json(monkeypatch)
    assert "CLOSED" in decisions.obsolete(req)
    assert track.pr_of(CARD)["at"] == NOW  # the old reading stays: the save did not happen
    assert f"{CARD}: pull request reread not saved" in core.log_path("track").read_text()


def test_a_full_disk_that_also_fails_the_log_does_not_stop_a_dead_request_from_ending(gh, monkeypatch):
    sweep()
    (req,) = builds()
    gh.pr["state"] = "CLOSED"
    disk_full_for_pr_json(monkeypatch)

    def log(name, line):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(core, "log", log)
    assert "CLOSED" in decisions.obsolete(req)


def test_an_unwritable_pr_json_does_not_stop_a_refused_tap_from_ending(gh, monkeypatch):
    req = answered(gh)
    gh.pr["state"] = "CLOSED"
    disk_full_for_pr_json(monkeypatch)
    decisions.execute(req["id"])
    done = decisions.load(req["id"])
    assert done["status"] == "failed" and "CLOSED" in done["outcome"] and gh.merges == []
    assert f"{CARD}: pull request reread not saved" in core.log_path("track").read_text()
    decisions_log = core.log_path("decisions")  # execute caught nothing: no OSError line, or no log at all
    assert not decisions_log.exists() or "OSError" not in decisions_log.read_text()


@pytest.mark.parametrize("change", [{"state": "CLOSED"}, {"isDraft": True}, {"headRefOid": "h2"}])
def test_an_unwritable_pr_json_makes_no_new_card_on_each_flush(gh, monkeypatch, change):
    sweep()
    gh.pr.update(change)
    disk_full_for_pr_json(monkeypatch)
    for i in range(4):  # one flush: the inbox sweep stales the dead request, then the track sweep reads the pull request
        for req in decisions.open_requests():
            inbox.stale(req)
        sweep(time.time() + 1000 * (i + 1))
    assert [(r["head"], r["status"]) for r in builds()] == [("h1", "stale")]


def tap(capsys, req):
    code = cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL])
    capsys.readouterr()
    return code, decisions.load(req["id"])


def test_the_tap_merges_and_the_next_sweep_reads_the_merge(gh, capsys, monkeypatch):
    def no_activate(*a, **k):
        raise AssertionError("activate")

    monkeypatch.setattr(decisions, "activate", no_activate)
    sweep()
    (req,) = builds()
    (listed,) = inbox.requests()
    assert {"id", "kind", "run_card", "run", "questions", "choices", "actions", "recommended", "card", "tool", "checks",
            "release"} <= set(listed)
    code, done = tap(capsys, req)
    assert code == 0 and done["status"] == "done" and done["outcome"] == "Merged PR #3"
    assert decisions.result_of(done) == "merged"
    assert gh.merges == [["gh", "pr", "merge", URL, "--squash", "--match-head-commit", "h1"]]
    sweep(NOW + 1)  # the reading of NOW is young, but the tap marked it old: the release pass after this sweep sees the merge
    assert track.pr_of(CARD)["state"] == "merged"


@pytest.mark.parametrize("rollup, words", [
    ([{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}], "checks running"),
    ([{"__typename": "CheckRun", "name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"}], "lint did not pass")])
def test_the_tap_is_refused_unless_checks_passed(gh, capsys, rollup, words):
    sweep()
    (req,) = builds()
    gh.pr["statusCheckRollup"] = rollup
    _, done = tap(capsys, req)
    assert "Not merged: " in done["outcome"] and words in done["outcome"]
    assert gh.merges == [] and [r["status"] for r in builds() if r["id"] != req["id"]] == ["open"]  # a fresh card to tap again


def test_the_tap_with_no_reading_is_refused(gh, capsys, monkeypatch):
    sweep()
    (req,) = builds()
    monkeypatch.setattr(decisions, "reading", lambda *a, **k: None)
    _, done = tap(capsys, req)
    assert "Not merged: the checks were not read yet" in done["outcome"] and gh.merges == []


@pytest.mark.parametrize("change, words", [({"isDraft": True}, "still a draft"), ({"headRefOid": "h9"}, "stale")])
def test_the_tap_is_refused_when_the_pull_request_is_not_ours_any_more(gh, change, words):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    gh.pr.update(change)
    decisions.execute(req["id"])
    assert words in decisions.load(req["id"])["outcome"] and gh.merges == []


def fails_to_merge(gh, how):
    if how == "gh":
        def refuse(argv, env=None, **kw):
            if argv[:3] == ["gh", "pr", "merge"]:
                raise core.CommandError("gh pr merge failed")
            return Gh.__call__(gh, argv, env)

        return refuse
    gh.pr["statusCheckRollup"] = RUNNING  # the refusal path: checks that have not finished
    return None


@pytest.mark.parametrize("how", ["gh", "checks"])
def test_a_failed_tap_hands_back_one_card_and_the_sweeps_make_no_more(gh, capsys, monkeypatch, how):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    refuse = fails_to_merge(gh, how)
    if refuse:
        monkeypatch.setattr(core, "run", refuse)
    decisions.execute(req["id"])
    gh.pr["statusCheckRollup"] = PASSED
    for i in range(3):  # on the clock the tap's reading was stamped with: each sweep reads the checks again
        sweep(time.time() + 1000 * (i + 1))
    old, fresh = sorted(builds(), key=lambda r: r["created_at"])
    assert old["status"] == "failed" and "Not merged: " in old["outcome"] and fresh["status"] == "open"
    assert len(builds()) == 2


def test_a_new_head_after_a_failed_tap_makes_one_new_request(gh, monkeypatch):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    gh.pr["isDraft"] = True
    decisions.execute(req["id"])
    gh.pr.update(isDraft=False, headRefOid="h2")
    for i in range(3):
        sweep(NOW + 1000 * (i + 1))
    assert sorted((r["head"], r["status"]) for r in builds()) == [("h1", "failed"), ("h2", "open")]


def answered(gh):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    return req


@pytest.mark.parametrize("change, words", [
    ({"state": "MERGED"}, "MERGED"), ({"state": "CLOSED"}, "CLOSED"), ({"headRefOid": "h9"}, "stale"),
    ({"isDraft": True}, "still a draft"), ({"baseRefName": "dev"}, "targets dev"),
    ({"headRefName": "other"}, "from branch other"), ({"isCrossRepository": True}, "from a fork")])
def test_a_tap_on_a_dead_pull_request_ends_the_request_with_no_fresh_card(gh, change, words):
    req = answered(gh)
    gh.pr.update(change)
    decisions.execute(req["id"])
    done = decisions.load(req["id"])
    assert done["status"] == "failed" and words in done["outcome"] and gh.merges == []
    assert [r["id"] for r in builds()] == [req["id"]]


@pytest.mark.parametrize("change", [{"mergeStateStatus": "BEHIND"}, {"statusCheckRollup": RUNNING}])
def test_a_tap_refused_on_checks_or_merge_state_hands_back_a_fresh_card(gh, change):
    req = answered(gh)
    gh.pr.update(change)
    decisions.execute(req["id"])
    assert gh.merges == [] and [r["status"] for r in builds() if r["id"] != req["id"]] == ["open"]


def test_a_github_read_failure_hands_back_a_fresh_card(gh, monkeypatch):
    req = answered(gh)

    def down(argv, env=None, **kw):
        raise core.CommandError("gh: HTTP 502")

    monkeypatch.setattr(core, "run", down)
    decisions.execute(req["id"])
    assert [r["status"] for r in builds() if r["id"] != req["id"]] == ["open"]


def test_a_draft_refusal_then_ready_again_makes_one_request(gh):
    req = answered(gh)
    gh.pr["isDraft"] = True
    decisions.execute(req["id"])
    for i in range(2):
        sweep(NOW + 1000 * (i + 1))
    assert [r["status"] for r in builds()] == ["failed"]
    gh.pr["isDraft"] = False
    for i in range(3):
        sweep(NOW + 5000 * (i + 1))
    assert sorted(r["status"] for r in builds()) == ["failed", "open"]


def test_a_stale_request_at_the_same_head_does_not_block_a_new_one(gh):
    sweep()
    gh.pr["isDraft"] = True
    sweep(NOW + 1000)
    decisions.stale_others(CARD, ("build",), None, "the pull request is a draft")
    gh.pr["isDraft"] = False
    for i in range(3):  # on the clock the stale step was stamped with: the readings are newer than it
        sweep(time.time() + 5000 * (i + 1))
    assert sorted(r["status"] for r in builds()) == ["open", "stale"]


def test_a_reading_older_than_a_dead_request_makes_no_new_card(gh):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "stale", outcome="Not shown: the pull request is CLOSED")
    sweep(NOW + 1)  # the reading of NOW is still fresh: it was taken before the request went stale
    assert [r["status"] for r in builds()] == ["stale"]


def test_a_merge_state_that_settles_is_read_with_the_checks(gh, monkeypatch):
    req = answered(gh)
    gh.pr["statusCheckRollup"] = RUNNING
    views = []

    def unsure(argv, env=None, **kw):
        if argv[:3] == ["gh", "pr", "view"] and "mergeStateStatus" in argv[argv.index("--json") + 1]:
            views.append(argv)
            out = json.loads(Gh.__call__(gh, argv, env))
            return json.dumps({**out, "mergeStateStatus": "UNKNOWN" if len(views) == 1 else "CLEAN"})
        return Gh.__call__(gh, argv, env)

    monkeypatch.setattr(core, "run", unsure)
    decisions.execute(req["id"])
    assert len(views) == 2 and gh.merges == []
    assert "checks running" in decisions.load(req["id"])["outcome"]


def old_pr(gh, closed, made=NOW):
    core.save_json(runs.run_dir(CARD) / "run.json", {**runs.load(CARD), "made": made})
    gh.pr.update(state="MERGED", closedAt=closed)
    return track.read_pr(runs.load(CARD), NOW, force=True)[0]


def test_a_pull_request_merged_before_the_run_was_made_is_not_the_runs(gh):
    assert old_pr(gh, "1970-01-02T00:00:00Z")["state"] == "none"


def test_a_pull_request_merged_after_the_run_was_made_is_merged(gh):
    assert old_pr(gh, "1970-01-20T00:00:00Z")["state"] == "merged"


def test_a_record_with_no_made_time_keeps_reading_any_merged_pull_request(gh):
    gh.pr.update(state="MERGED", closedAt="1970-01-02T00:00:00Z")
    assert track.read_pr(runs.load(CARD), NOW, force=True)[0]["state"] == "merged"
