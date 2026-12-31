"""review_rule on-tap: a pull request that only lacks a review is not refused before the tap."""

import pytest

from muster import config, core, decisions, release
from tests.test_decisions import HEAD, URL, build, state, world  # noqa: F401 - world: fixture


def review_only(world, **more):
    world.pr.update(mergeStateStatus="BLOCKED", reviewDecision="REVIEW_REQUIRED", **more)
    return world.pr


def on_tap(world, monkeypatch):
    monkeypatch.setitem(config.settings, "review_rule", [f"{world.run_dict['repo']}=on-tap"])


def test_a_missing_review_alone_is_review_only(world, monkeypatch):
    repo = world.run_dict["repo"]
    assert release.review_only(repo, review_only(world)) is False
    on_tap(world, monkeypatch)
    assert release.review_only(repo, review_only(world)) is True


@pytest.mark.parametrize("change", [
    {"reviewDecision": ""}, {"reviewDecision": "CHANGES_REQUESTED"}, {"reviewDecision": "APPROVED"},
    {"mergeStateStatus": "CLEAN"},
    {"statusCheckRollup": [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS"}]},
    {"statusCheckRollup": [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"}]},
])
def test_anything_else_against_the_merge_is_not_review_only(world, monkeypatch, change):
    on_tap(world, monkeypatch)
    pr = {**review_only(world), **change}
    assert release.review_only(world.run_dict["repo"], pr) is False


@pytest.mark.parametrize("rule, verdict, result, review", [(True, "green", "passed", True),
                                                          (False, "wait", "running", False)])
def test_the_reading_and_the_button(world, monkeypatch, rule, verdict, result, review):
    if rule:
        on_tap(world, monkeypatch)
    req = decisions.load(build(world, {"action": "merge"}))
    decisions.reading(req, review_only(world))
    got = decisions.checks_file(req)
    assert (got["verdict"], got["result"], got["state"], got["review"]) == (verdict, result, "BLOCKED", review)
    stop = decisions.unready(req)
    if rule:
        assert stop is None
    else:
        assert stop["why"] == "GitHub blocks the merge: a required check or review is missing"


def test_a_run_that_cannot_be_read_still_gets_its_reading(world, monkeypatch):
    on_tap(world, monkeypatch)
    req = decisions.load(build(world, {"action": "merge"}))

    def gone(run_card):
        raise core.CommandError(f"no run found for card {run_card}")
    monkeypatch.setattr(decisions, "run_of", gone)
    decisions.reading(req, review_only(world))
    assert decisions.checks_file(req)["review"] is False


def test_a_review_only_reading_is_read_again_as_soon_as_a_passed_one(world, monkeypatch):
    on_tap(world, monkeypatch)
    req = decisions.load(build(world, {"action": "merge"}))
    decisions.reading(req, review_only(world), now=1000)
    saved = decisions.checks_file(req)
    assert decisions.checks_due(req, saved, 1000 + decisions.CHECKS_OLD)
    assert not decisions.checks_due(req, {**saved, "review": False, "verdict": "wait"}, 1000 + decisions.CHECKS_OLD)
