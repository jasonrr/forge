"""A ready pull request of a Full access run gets a Merge request, and the tap merges it."""
import json

import pytest

from muster import cli, config, core, decisions, inbox, launcher, runs, track

NOW = 1_000_000.0
CARD = "t_fa1"
URL = "https://github.com/o/r/pull/3"
LABEL = "Merge PR #3"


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
    monkeypatch.setattr(launcher, "card_status", lambda card: "ready")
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


def test_a_working_session_makes_no_request(gh):
    core.save_json(track.session_dir(CARD) / "a.json", {"state": "working", "at": NOW - 5, "agent": "claude",
                                                         "address": None, "ask": None, "gone": False})
    sweep()
    assert builds() == []


def test_a_moved_head_supersedes_without_a_review_card(gh, monkeypatch):
    sweep()
    (old,) = builds()

    def no_review(*a, **k):
        raise AssertionError("review card")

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


def tap(capsys, req):
    code = cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL])
    capsys.readouterr()
    return code, decisions.load(req["id"])


def test_the_tap_merges_and_no_release_follows(gh, capsys, monkeypatch):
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
    assert gh.merges == [["gh", "pr", "merge", URL, "--squash", "--match-head-commit", "h1"]]
    assert track.read_pr(runs.load(CARD), NOW, force=True)[0]["state"] == "merged"
    assert [r for r in decisions.read_all(False) + decisions.read_all(True) if r["kind"] == "release"] == []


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
    gh.pr["isDraft"] = True  # the refusal path: the pull request is not ready any more
    return None


@pytest.mark.parametrize("how", ["gh", "draft"])
def test_a_failed_tap_hands_back_one_card_and_the_sweeps_make_no_more(gh, capsys, monkeypatch, how):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    refuse = fails_to_merge(gh, how)
    if refuse:
        monkeypatch.setattr(core, "run", refuse)
    decisions.execute(req["id"])
    gh.pr["isDraft"] = False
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
    assert sorted((r["head"], r["status"]) for r in builds()) == [("h1", "failed"), ("h1", "stale"), ("h2", "open")]
