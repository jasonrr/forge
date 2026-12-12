import time

import pytest

import muster.config as config
import muster.core as core
import muster.decisions as decisions
import muster.release as release
import muster.runs as runs
from tests.test_decisions import HEAD, URL, build, state, world  # noqa: F401 - fixture

REAL_RUN_OF = decisions.run_of  # taken at import: the world fixture fakes run_of
GREEN = [{"__typename": "CheckRun", "name": "t", "status": "COMPLETED", "conclusion": "SUCCESS"}]


@pytest.fixture
def rule(monkeypatch):
    """merge_rule's reads, faked: the run's mode, the verdict, GitHub's checks and the changed files."""
    got = {"mode": "yolo", "verdict": {"head": "h1", "clean": True}, "checks": GREEN, "state": "CLEAN",
           "changed": []}
    monkeypatch.setattr(runs, "load", lambda card: {"mode": got["mode"], "pipeline": True})
    monkeypatch.setattr(release, "reviewer_verdict", lambda run: got["verdict"])
    monkeypatch.setattr(decisions, "view", lambda url, fields, env=None: {
        "mergeStateStatus": got["state"], "statusCheckRollup": got["checks"]})
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})

    def changed(repo, number):
        got["changed"].append(number)
        return ["src/a.py"]
    monkeypatch.setattr(release, "changed", changed)
    return got


def by_orch(head="h1"):
    return release.merge_rule({"repo": "o/r", "card": "t_1"}, "https://github.com/o/r/pull/1", head, by="orchestrator")


def ran_on_disk(mode):
    """The run.json decisions.run_of reads for card t_1 (world's run), with this mode."""
    core.save_json(runs.run_dir("t_1") / "run.json", {
        "card": "t_1", "repo": "acme/app", "branch": "muster/3", "base": "main", "title": "T", "pipeline": True,
        "mode": mode, "launch": {"path": "/wt", "pane": "p_1"},
        "state": {"name": "recommended", "since": time.time(), "count": 0, "next": None}, "carried": True})


def test_an_orchestrator_merge_holds_at_yolo_with_green_checks_and_a_clean_review(rule):
    assert by_orch() == ("merge", None)
    assert rule["changed"] == []  # no merge_paths listed: the files are not read


def test_an_orchestrator_merge_asks_below_yolo(rule):
    rule["mode"] = "auto"
    assert by_orch() == ("ask", "this run does not let its orchestrator merge")


def test_an_orchestrator_merge_needs_at_least_one_check(rule):
    rule["checks"] = []
    assert by_orch() == ("ask", "the pull request has no checks, so nothing shows the change works")


def test_an_orchestrator_merge_asks_on_a_failed_check(rule):
    rule["checks"] = [{**GREEN[0], "conclusion": "FAILURE"}]
    assert by_orch() == ("ask", "the check t did not pass")


def test_an_orchestrator_merge_waits_for_a_running_check(rule):
    rule["checks"] = [{**GREEN[0], "status": "IN_PROGRESS"}]
    assert by_orch() == ("wait", "its checks pass")


def test_an_orchestrator_merge_asks_when_the_review_was_not_clean(rule):
    rule["verdict"]["clean"] = False
    assert by_orch()[0] == "ask"


def test_an_orchestrator_merge_respects_merge_paths_when_the_repo_lists_some(rule, monkeypatch):
    monkeypatch.setitem(config.settings, "merge_paths", ["o/r=docs/"])
    assert by_orch() == ("ask", "src/a.py is outside the paths this repo lists")


def test_the_rule_still_reads_nothing_in_a_repo_that_asks(rule):
    assert release.merge_rule({"repo": "o/r", "card": "t_1"}, "https://github.com/o/r/pull/1", "h1") == (None, None)


def test_the_real_merge_rechecks_an_orchestrator_merge_against_the_run_record(world, monkeypatch):
    ran_on_disk("yolo")
    monkeypatch.setattr(decisions, "run_of", REAL_RUN_OF)
    monkeypatch.setattr(release, "reviewer_verdict", lambda run: {"head": HEAD, "clean": True})
    monkeypatch.setattr(release, "tell", lambda *a: None)
    world.pr["statusCheckRollup"] = GREEN
    rid = build(world, {"action": "merge", "by": "orchestrator"}, activation="none: tests only.")
    decisions.execute(rid)
    assert world.merge_calls() == [["gh", "pr", "merge", URL, "--squash", "--match-head-commit", HEAD]]
    status, outcome = state(rid)
    assert status == "done" and outcome.startswith("✅ Merged by itself\nThe run's orchestrator chose to merge it")


def test_the_real_merge_refuses_an_orchestrator_merge_when_the_run_is_not_yolo(world, monkeypatch):
    ran_on_disk("auto")
    monkeypatch.setattr(decisions, "run_of", REAL_RUN_OF)
    monkeypatch.setattr(release, "reviewer_verdict", lambda run: {"head": HEAD, "clean": True})
    world.pr["statusCheckRollup"] = GREEN
    rid = build(world, {"action": "merge", "by": "orchestrator"}, activation="none: tests only.")
    decisions.execute(rid)
    assert world.merge_calls() == []
    status, outcome = state(rid)
    assert status == "failed" and "this run does not let its orchestrator merge" in outcome
    [fresh] = [r for r in decisions.for_run_card("t_1", "build") if r["id"] != rid]
    assert fresh["status"] == "open"


def answered(by):
    return {"answer": {"action": "merge", "by": by}, "base": "main", "head": HEAD, "pr": URL, "run_card": "t_1",
            "run": {"title": "T", "card": "t_1"}}


def test_the_merged_text_names_who_merged(world):
    assert decisions.merged(answered("orchestrator"), "none", "tests only", HEAD).startswith(
        "✅ Merged by itself\nThe run's orchestrator chose to merge it")
    assert "recommended merging" in decisions.merged(answered("rule"), "none", "tests only", HEAD)


def test_the_notice_names_who_merged(world, monkeypatch):
    told = []
    monkeypatch.setattr(release, "tell", lambda *a: told.append(a))
    decisions.ruled_notice(answered("orchestrator"), HEAD)
    decisions.ruled_notice(answered("rule"), HEAD)
    assert "the run's orchestrator chose to merge it" in told[0][-1]
    assert "recommended merging" in told[1][-1] and "orchestrator" not in told[1][-1]


def test_merges_executes_an_orchestrator_merge(monkeypatch):
    ran = []
    req = {"id": "r1", "kind": "build", "status": "answered", "rule": {"state": "merge"},
           "answer": {"action": "merge", "by": "orchestrator"}}
    monkeypatch.setattr(decisions, "open_requests", lambda: [req])
    monkeypatch.setattr(decisions, "execute", lambda rid, boot=None: ran.append(rid))
    release.merges()
    assert ran == ["r1"]


def test_an_orchestrator_merge_needs_a_check_that_passed_not_only_skipped_ones(rule):
    rule["checks"] = [{**GREEN[0], "conclusion": "SKIPPED"}, {**GREEN[0], "name": "u", "conclusion": "NEUTRAL"}]
    word, why = by_orch()
    assert word == "ask" and "passed" in why


def test_a_skipped_check_beside_a_passed_one_still_merges(rule):
    rule["checks"] = [*GREEN, {**GREEN[0], "name": "u", "conclusion": "SKIPPED"}]
    assert by_orch() == ("merge", None)


def test_a_rewaited_orchestrator_merge_is_judged_as_the_orchestrator(world, monkeypatch):
    rid = build(world, {"action": "merge", "by": "orchestrator"}, rule={"state": "merge", "why": None})
    req, _ = decisions.transition(rid, ("answered",), "executing")
    decisions.rewait(req, "GitHub's merge state is no longer BLOCKED")
    [card] = [r for r in decisions.open_requests() if r["kind"] == "build"]
    assert card["rule"]["state"] == "wait"
    seen = []
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": (seen.append(by), ("merge", None))[1])
    judged, ruled = release.judged(card)
    assert seen == ["orchestrator"] and judged["answer"] == {"action": "merge", "by": "orchestrator"}


def test_a_rewaited_orchestrator_merge_that_is_refused_keeps_the_reason_the_orchestrator_s(world, monkeypatch):
    rid = build(world, {"action": "merge", "by": "orchestrator"}, rule={"state": "merge", "why": None})
    req, _ = decisions.transition(rid, ("answered",), "executing")
    decisions.rewait(req, "GitHub's merge state is no longer BLOCKED")
    [card] = [r for r in decisions.open_requests() if r["kind"] == "build"]
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": (None, None) if by == "rule" else
                        ("ask", "a check failed"))
    judged, _ = release.judged(card)
    assert judged["rule"]["why"] == "a check failed"
