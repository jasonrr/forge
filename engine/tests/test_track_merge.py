"""A ready pull request of a Full access run gets a Merge request, and the tap merges it."""
import errno
import json
import time

import pytest

from muster import cli, config, core, decisions, inbox, runs, states, track
from tests.test_decisions import queue_reply
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import sh, tree  # noqa: F401 - fixture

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
                   "autoMergeRequest": None, "mergeCommit": None, "reviewDecision": "", "author": {"login": "jasonrr"},
                   "statusCheckRollup": [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]}
        self.merges = []
        self.views = []
        self.queues, self.queue_unread = None, False  # queues: what the merge call changes when GitHub queues it

    def __call__(self, argv, env=None, **kw):
        if argv[0] == "git":
            return self.git(argv, env=env, **kw)
        if argv[:3] == ["gh", "pr", "list"]:
            return json.dumps([self.pr])
        if argv[:3] == ["gh", "pr", "view"]:
            fields = argv[argv.index("--json") + 1].split(",")
            self.views.append(fields)
            return json.dumps({k: self.pr[k] for k in fields})
        if argv[:3] == ["gh", "api", "graphql"]:
            if self.queue_unread:
                raise core.CommandError("gh api graphql: exit 1")
            return queue_reply(self.pr)
        if argv[:3] == ["gh", "pr", "merge"]:
            self.merges.append(argv)
            if self.queues:
                self.pr.update(self.queues)
                return ""
            self.pr.update(state="MERGED", mergeCommit={"oid": "c" * 40})
            return ""
        raise AssertionError(argv)


@pytest.fixture
def gh(standalone_home, machine, tree, monkeypatch):
    config.load_file()
    fake = Gh()
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    fake.git = core.run
    monkeypatch.setattr(core, "run", fake)
    card = track.make(tree["wt"])
    run = runs.load(card)
    run.pop("made")
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "card": CARD})
    core.save_json(tree["main"] / ".git" / "worktrees" / tree["wt"].name / core.CARD_FILE, {"card": CARD})
    (runs.run_dir(card) / "run.json").unlink()
    track.session_dir(CARD).mkdir(parents=True, exist_ok=True)
    return fake


def builds():
    return decisions.for_run_card(CARD, "build")


def sweep(now=NOW):
    assert track.sweep(now) is not False


def test_the_sweep_keeps_the_reading_of_the_open_merge_request(gh):
    gh.pr.update(mergeStateStatus="DIRTY")
    sweep()
    (req,) = builds()

    def saved():
        got = decisions.checks_file(req)
        return got["verdict"], got["state"], got["waiting"]

    assert saved() == ("no", "DIRTY", False)
    gh.pr.update(mergeStateStatus="CLEAN", statusCheckRollup=RUNNING)
    sweep(NOW + 599)
    assert saved() == ("no", "DIRTY", False)
    sweep(NOW + 600)
    assert saved() == ("wait", "CLEAN", True)
    gh.pr.update(statusCheckRollup=PASSED)
    sweep(NOW + 659)
    assert saved()[0] == "wait"
    sweep(NOW + 660)
    assert saved() == ("green", "CLEAN", False)


def test_a_refused_merge_state_is_read_again_after_backoff_though_the_verdict_was_green(gh):
    sweep()
    (req,) = builds()
    core.save_json(decisions.checks_path(req), {**decisions.checks_file(req), "verdict": "green", "state": "BLOCKED", "at": NOW, "tried": NOW})
    gh.pr.update(mergeStateStatus="CLEAN")
    sweep(NOW + 599)
    assert decisions.checks_file(req)["state"] == "BLOCKED"
    sweep(NOW + 600)
    assert decisions.checks_file(req)["state"] == "CLEAN"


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


def test_a_working_session_makes_no_request(gh):
    core.save_json(track.session_dir(CARD) / "a.json", {"state": "working", "at": NOW - 5, "agent": "claude",
                                                         "address": None, "ask": None, "gone": False})
    sweep()
    assert builds() == []


@pytest.mark.parametrize("name", ["revision.py", "revision/module.py"])
def test_untracked_work_after_same_head_stops_never_becomes_a_revision_review(gh, tree, name):
    """#412's old Full access revision completion was removed; stops now report session activity only."""
    head = sh("git", "-C", str(tree["wt"]), "rev-parse", "HEAD")
    gh.pr["headRefOid"] = head
    run = runs.load(CARD)
    payload = {"session_id": "revision", "agent": "codex", "at": time.time() - 100}
    track.hooked(run, "prompt", payload)
    runs.flush()
    assert builds() == []

    added = tree["wt"] / name
    added.parent.mkdir(parents=True, exist_ok=True)
    added.write_text("revision work\n")
    assert sh("git", "-C", str(tree["wt"]), "status", "--porcelain", "--untracked-files=all") == f"?? {name}"
    for turn in range(2):
        payload["at"] += 1
        track.hooked(run, "stop", payload)
        runs.flush()
        (req,) = builds()
        assert req["head"] == head and req["actions"] == ["merge"] and req["recommended"] is None
        assert not runs.load(CARD).get("review_due") and states.stored(CARD) is None
        payload["at"] += 1
        track.hooked(run, "prompt", payload)
    assert sh("git", "-C", str(tree["wt"]), "rev-parse", "HEAD") == head
    assert sh("git", "-C", str(tree["wt"]), "status", "--porcelain", "--untracked-files=all") == f"?? {name}"
    assert added.read_text() == "revision work\n"


def test_a_moved_head_supersedes_without_a_review_request(gh, monkeypatch):
    gh.pr.update(mergeStateStatus="DIRTY")
    sweep()
    (old,) = builds()

    def no_review(*a, **k):
        raise AssertionError("review")

    monkeypatch.setattr(decisions, "review_card", no_review)
    gh.pr["headRefOid"] = "h2"
    assert "stale" in decisions.obsolete(old)
    gh.pr.update(mergeStateStatus="CLEAN")
    sweep(NOW + 1)
    assert {r["head"]: r["status"] for r in builds()} == {"h1": "stale", "h2": "open"}
    new = next(r for r in builds() if r["head"] == "h2")
    assert decisions.checks_of(new) == {"head": "h2", "result": "passed", "at": NOW + 1}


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


IN_QUEUE = {"isInMergeQueue": True}  # as GitHub has it: a pull request in a merge queue has no autoMergeRequest
AUTO = {"autoMergeRequest": {"enabledAt": "now"}}


@pytest.mark.parametrize("queued", [IN_QUEUE, AUTO], ids=["merge-queue", "auto-merge"])
def test_a_queued_merge_that_github_drops_is_asked_again(gh, capsys, queued):
    """#852: the head does not change, and the request that queued it is done."""
    sweep()
    (req,) = builds()
    gh.queues = queued
    code, done = tap(capsys, req)
    assert code == 0 and decisions.result_of(done) == "queued"
    for i in range(2):
        sweep(NOW + 1000 * (i + 1))
    assert [r["id"] for r in builds()] == [req["id"]]  # still queued: nothing to ask
    gh.pr.update(isInMergeQueue=False, autoMergeRequest=None)
    gh.queue_unread = True
    sweep(NOW + 3000)
    assert [r["id"] for r in builds()] == [req["id"]]  # unread is not dropped
    gh.queue_unread = False
    for i in range(3):
        sweep(NOW + 1000 * (i + 4))
    fresh, old = builds()
    assert (old["id"], old["status"], old["outcome"]) == (req["id"], "failed", decisions.QUEUE_ENDED)
    assert decisions.result_of(old) is None and fresh["status"] == "open" and fresh["head"] == "h1"
    assert "ended with no merge" in fresh["questions"][0]["text"]
    gh.queues = None
    assert tap(capsys, fresh)[1]["outcome"] == "Merged PR #3"


def test_a_queued_merge_that_merged_after_the_last_reading_is_not_asked_again(gh, capsys):
    sweep()
    (req,) = builds()
    gh.queues = IN_QUEUE
    tap(capsys, req)
    sweep(NOW + 1000)
    gh.pr.update(isInMergeQueue=False, state="MERGED")
    sweep(NOW + 1001)  # the reading of a second ago is fresh and says ready
    assert track.pr_of(CARD)["state"] == "ready" and [r["id"] for r in builds()] == [req["id"]]


def test_a_push_that_ends_a_queued_merge_is_asked_about_at_the_new_head_only(gh, capsys):
    sweep()
    (req,) = builds()
    gh.queues = IN_QUEUE
    tap(capsys, req)
    sweep(NOW + 1000)
    gh.pr.update(isInMergeQueue=False, headRefOid="h2")
    sweep(NOW + 1001)  # the reading still says h1
    assert [r["id"] for r in builds()] == [req["id"]]
    sweep(NOW + 2000)
    assert [(r["head"], r["status"]) for r in builds()] == [("h2", "open"), ("h1", "done")]


@pytest.mark.parametrize("rollup, words", [
    ([{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}], "checks running"),
    ([{"__typename": "CheckRun", "name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"}], "`lint` did not pass")])
def test_the_tap_is_refused_unless_checks_passed(gh, capsys, rollup, words):
    sweep()
    (req,) = builds()
    gh.pr["statusCheckRollup"] = rollup
    _, done = tap(capsys, req)
    assert "Not merged: " in done["outcome"] and words in done["outcome"]
    assert gh.merges == [] and [r["status"] for r in builds() if r["id"] != req["id"]] == ["open"]  # a fresh card to tap again


def test_cli_refuses_a_failed_check_with_the_same_literal_name_as_the_inbox(gh, capsys):
    sweep()
    (req,) = builds()
    gh.pr["statusCheckRollup"] = [{"context": "lint\t\n`[job](https://example.com)\x1b[0m\u2066 ghp_test",
                                  "state": "FAILURE"}]
    sweep(NOW + 200)
    why = r"the check ``lint `[job](https://example.com)\x1b[0m\u2066 [redacted]`` did not pass"
    (shown,) = inbox.requests()
    assert shown["unready"] == {"label": LABEL, "why": why, "stuck": True}
    assert shown["checks"]["result"] == why
    assert shown["questions"][0]["text"] == f"The agent stopped, and PR #3 cannot merge: {why}. What should it do?"
    capsys.readouterr()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL]) == 1
    assert capsys.readouterr().out == f"Not now: {why}\n"
    assert decisions.load(req["id"])["status"] == "open" and gh.merges == []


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
    for i in range(3):
        sweep(NOW + 1000 * (i + 1))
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


FAILED = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"}]


@pytest.mark.parametrize("state, rollup, interval", [
    ("CLEAN", FAILED + RUNNING, 600),
    ("DIRTY", RUNNING, 600),
    ("BEHIND", PASSED, 600),
    ("BLOCKED", PASSED, 600),
    ("UNSTABLE", PASSED, 600),
    ("CLEAN", RUNNING, 60),
    ("BLOCKED", RUNNING, 60),
    ("UNKNOWN", PASSED, 60),
    ("CLEAN", PASSED, 180),
])
def test_track_and_inbox_sweeps_share_the_check_cadence(gh, monkeypatch, state, rollup, interval):
    gh.pr.update(mergeStateStatus=state, statusCheckRollup=rollup)

    def both(now, first=sweep):
        monkeypatch.setattr(time, "time", lambda: now)
        if first is sweep:
            sweep(now)
            inbox.sweep()
        else:
            inbox.sweep()
            sweep(now)
        return [fields for fields in gh.views if "statusCheckRollup" in fields]

    assert len(both(NOW)) == 1
    (req,) = builds()
    path = decisions.root() / f"{req['id']}.json"
    before = path.stat().st_mtime_ns
    gh.pr.update(mergeStateStatus="CLEAN", statusCheckRollup=PASSED)
    assert len(both(NOW + interval - 1)) == 1
    fields = both(NOW + interval, first=inbox.sweep)
    assert len(fields) == 2 and "state" in fields[-1]
    assert decisions.checks_of(req) == {"head": "h1", "result": "passed", "at": NOW + interval}
    assert path.stat().st_mtime_ns == before


UNREADY = [  # (change to the pull request, the agent works, why, stuck)
    ({"statusCheckRollup": RUNNING}, False, "its checks still run", False),
    ({"mergeStateStatus": "DIRTY"}, False, "it conflicts with main", True),
    ({"mergeStateStatus": "BEHIND"}, False, "it is behind main", True),
    ({"statusCheckRollup": FAILED}, False, "the check `ci` did not pass", True),
    ({"mergeStateStatus": "BLOCKED"}, False, "GitHub blocks the merge: a required check or review is missing", True),
    ({}, True, "the agent works on it", False)]


@pytest.mark.parametrize("change, works, why, stuck", UNREADY)
def test_a_merge_request_says_why_its_tap_cannot_work_and_the_tap_agrees(gh, change, works, why, stuck):
    sweep()
    (req,) = builds()
    assert decisions.unready(req, NOW) is None  # passed checks, a clean merge state, no agent at work
    gh.pr.update(change)
    if works:  # on the real clock: decisions._merge asks track.busy with time.time()
        core.save_json(track.session_dir(CARD) / "a.json", {"state": "working", "at": time.time(), "agent": "claude",
                                                             "address": None, "ask": None, "gone": False})
    sweep(NOW + 200)
    assert decisions.unready(decisions.load(req["id"]), time.time() if works else NOW + 200) == {
        "label": LABEL, "why": why, "stuck": stuck}
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    assert gh.merges == []  # the tap refuses what unready named


@pytest.mark.parametrize("state", ["CLEAN", "HAS_HOOKS"])
def test_a_merge_request_whose_tap_can_work_is_not_unready_and_the_tap_merges(gh, state):
    gh.pr.update(mergeStateStatus=state)
    sweep()
    (req,) = builds()
    assert decisions.unready(req, NOW) is None
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    assert len(gh.merges) == 1


def test_a_sandboxed_merge_request_is_unready_only_on_a_merge_state_its_tap_refuses(gh):
    req = {"id": "r1", "kind": "build", "run_card": CARD, "head": "h1", "actions": ["merge", "send-back"],
           "choices": [["Merge PR #3", "Send it back"]], "run": {"kind": "adhoc", "base": "main"}}

    def saved(**keys):
        core.save_json(decisions.checks_path(req), {"head": "h1", "result": "x", "verdict": "wait", "failed": None,
                                                    "waiting": False, **keys})

    saved(state="UNSTABLE", verdict="no", failed="lint")  # its tap takes UNSTABLE: GitHub decides on checks
    assert decisions.unready(req) is None
    saved(state="CLEAN", waiting=True)
    assert decisions.unready(req) is None
    saved(state="DIRTY")
    assert decisions.unready(req) == {"label": "Merge PR #3", "why": "it conflicts with main", "stuck": True}
    saved(state="BLOCKED", waiting=True)
    assert decisions.unready(req) == {"label": "Merge PR #3", "why": "its checks still run", "stuck": False}
    assert decisions.unready({**req, "rule": {"state": "wait"}}) is None  # it merges by itself: the engine acts
    saved(head="h0", state="DIRTY")  # a reading of another head says nothing
    assert decisions.unready(req) is None
    assert decisions.unready({**req, "actions": ["send-back"], "choices": [["Send it back"]]}) is None


def test_an_unready_merge_request_is_listed_with_its_reason_and_its_answer_is_refused(gh, capsys):
    sweep()
    (req,) = builds()
    (listed,) = inbox.requests()
    assert listed["unready"] is None and listed["questions"][0]["text"] == "PR #3 is ready. Merge it?"
    assert list(listed).index("card") + 1 == list(listed).index("unready") == list(listed).index("tool") - 1
    gh.pr.update(statusCheckRollup=RUNNING)
    sweep(NOW + 200)
    (listed,) = inbox.requests()
    assert listed["unready"] == {"label": LABEL, "why": "its checks still run", "stuck": False}
    assert listed["questions"][0]["text"] == "PR #3 is not ready to merge: its checks still run."
    assert decisions.load(req["id"])["questions"][0]["text"] == "PR #3 is ready. Merge it?"  # the saved text stays
    capsys.readouterr()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL]) == 1
    assert capsys.readouterr().out.strip() == "Not now: its checks still run"
    assert decisions.load(req["id"])["status"] == "open" and gh.merges == []
    assert cli.standalone(["decisions", "answer", req["id"], "--text", LABEL]) == 1  # a note equal to the label is that choice
    assert capsys.readouterr().out.strip() == "Not now: its checks still run"
    assert decisions.load(req["id"])["status"] == "open" and gh.merges == []
    gh.pr.update(statusCheckRollup=PASSED, mergeStateStatus="DIRTY")
    sweep(NOW + 400)
    (listed,) = inbox.requests()
    assert listed["questions"][0]["text"] == ("The agent stopped, and PR #3 cannot merge: it conflicts with main. "
                                              "What should it do?")



def test_a_stale_merge_answer_does_not_merge_an_unavailable_run(gh, tree):
    req = answered(gh)
    tree["wt"].rename(tree["wt"].with_name("moved"))
    assert decisions.unready(req)["why"] == track.UNAVAILABLE
    decisions.execute(req["id"])
    assert gh.merges == []


def test_worktree_timeout_keeps_merge_waiting(gh, monkeypatch):
    req = answered(gh)
    stop = decisions.unready(req, presence="unknown")
    assert not stop["stuck"] and "retry" in stop["why"].lower() and "archive" not in stop["why"].lower()
    monkeypatch.setattr(track, "record_presence", lambda card: "unknown")
    decisions.execute(req["id"])
    assert gh.merges == []
    assert "retry" in decisions.load(req["id"])["outcome"].lower()
