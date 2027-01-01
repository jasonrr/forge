"""review_rule on-tap: a pull request that only lacks a review is not refused before the tap, and a person's Merge tap
approves it, reads it again and merges it."""

import pytest

from muster import config, core, decisions, release, stopping, track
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


# -- the tap ---------------------------------------------------------------------------------------------------------

KINDS = ("adhoc", "full-access")
RUNNING = [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS"}]
FAILED = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"}]


@pytest.fixture
def tap(world, monkeypatch):
    """The rule is set and the pull request only lacks a review; tap() answers a fresh request and carries it out."""
    on_tap(world, monkeypatch)
    review_only(world)
    monkeypatch.setenv("GH_TOKEN", "t")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GH_CONFIG_DIR", "/elsewhere")

    def go(answer=None, kind="adhoc"):
        if kind == "full-access":
            world.run_dict.update(kind=kind, pane=None)
            monkeypatch.setattr(track, "branch_refusal", lambda run: None)
            monkeypatch.setattr(track, "record_presence", lambda card: "available")
        rid = build(world, answer or {"action": "merge"})
        decisions.execute(rid)
        return rid
    return go


def untouched(world):
    return world.review_calls() == [] and world.merge_calls() == []


@pytest.mark.parametrize("kind", KINDS)
def test_a_tap_approves_the_persons_pull_request_as_the_bot_then_merges(world, tap, kind):
    rid = tap(kind=kind)
    [(argv, env)] = world.review_calls()
    assert argv[2] == f"repos/{world.run_dict['repo']}/pulls/{decisions.pr_number(URL)}/reviews"
    assert "event=APPROVE" in argv and f"commit_id={HEAD}" in argv
    assert env["GH_CONFIG_DIR"] == str(core.gh_config_dir()) and env["GH_TOKEN"] == env["GITHUB_TOKEN"] == ""
    [(merge, merge_env)] = [(a, e) for a, e in world.calls if a[:3] == ["gh", "pr", "merge"]]
    assert "GH_CONFIG_DIR" not in merge_env
    assert world.calls.index((argv, env)) < world.calls.index((merge, merge_env))
    assert state(rid)[0] == "done" and "Merged" in state(rid)[1]


def test_a_tap_approves_the_bots_pull_request_as_the_person(world, tap):
    world.pr["author"] = {"login": "candor-bot"}
    rid = tap()
    [(_, env)] = world.review_calls()
    assert not {"GH_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN"} & set(env)
    assert state(rid)[0] == "done" and len(world.merge_calls()) == 1


def test_the_authors_login_matches_in_any_case(world, tap):
    world.pr["author"] = {"login": "JasonRR"}
    tap()
    [(_, env)] = world.review_calls()
    assert env["GH_CONFIG_DIR"] == str(core.gh_config_dir())


def test_without_the_rule_a_tap_approves_nothing(world, tap, monkeypatch):
    monkeypatch.setitem(config.settings, "review_rule", [])
    rid = tap()
    assert untouched(world) and "BLOCKED" in state(rid)[1]


def test_a_block_that_is_not_a_missing_review_is_not_approved(world, tap):
    world.pr["reviewDecision"] = ""
    tap()
    assert untouched(world)


@pytest.mark.parametrize("by", decisions.BY_ITSELF)
def test_an_answer_that_no_person_gave_approves_nothing(world, tap, monkeypatch, by):
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    tap({"action": "merge", "by": by})
    assert untouched(world)


def test_an_agent_that_answers_approves_nothing(world, tap, monkeypatch):
    monkeypatch.setattr(core, "agent_calling", lambda: True)
    tap()
    assert untouched(world)


def test_an_agents_answer_that_another_process_carries_out_approves_nothing(world, tap, monkeypatch):
    """The agent's own process ended after its answer was saved: the next flush carries it out (inbox.sweep)."""
    req = decisions.fresh(decisions.load(build(world, {"action": "merge"})))
    monkeypatch.setattr(core, "agent_calling", lambda: True)
    decisions.answer_part(req["id"], 0, decisions.shape(req, 0, "Merge (squash)"), 1,
                          lambda parts: decisions.compose(req, parts))
    monkeypatch.setattr(core, "agent_calling", lambda: False)
    decisions.execute(req["id"])
    assert untouched(world) and "BLOCKED" in state(req["id"])[1]


def test_a_pull_request_with_auto_merge_on_is_not_approved(world, tap):
    world.pr["autoMergeRequest"] = {"enabledAt": "2026-12-31T00:00:00Z"}
    tap()
    assert untouched(world)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("checks", [FAILED, RUNNING])
def test_a_pull_request_whose_checks_did_not_pass_is_not_approved(world, tap, kind, checks):
    world.pr["statusCheckRollup"] = checks
    tap(kind=kind)
    assert untouched(world)


@pytest.mark.parametrize("rules", [
    [], [{"type": "pull_request", "parameters": {"dismiss_stale_reviews_on_push": False}}]])
def test_nothing_is_approved_where_an_approval_outlives_a_push(world, tap, rules):
    world.rules = rules
    rid = tap()
    assert untouched(world) and "dismiss stale" in state(rid)[1]


def test_a_merge_still_blocked_after_the_review_stops(world, tap):
    world.review_effect = {"reviewDecision": "APPROVED"}
    rid = tap()
    assert len(world.review_calls()) == 1 and world.merge_calls() == []
    assert state(rid)[0] != "done" and "still BLOCKED" in state(rid)[1]


def test_a_refused_review_stops_and_is_not_tried_again(world, tap):
    world.review_error = "gh api: exit 1\nHTTP 422: Can not approve your own pull request"
    rid = tap()
    assert len(world.review_calls()) == 1 and world.merge_calls() == []
    assert "Can not approve" in state(rid)[1]


def test_a_state_unknown_after_the_review_leaves_the_card_open_and_the_next_tap_approves_nothing(world, tap):
    world.review_effect = {"reviewDecision": "APPROVED", "mergeStateStatus": "UNKNOWN"}
    rid = tap()
    assert len(world.review_calls()) == 1 and world.merge_calls() == []
    assert state(rid)[0] == "stale" and state(rid)[1].startswith("Not merged yet: GitHub is still working out")
    [card] = [r for r in decisions.for_run_card("t_1", "build") if r["id"] != rid]
    assert card["status"] == "open" and "answer" not in card
    world.pr["mergeStateStatus"] = "CLEAN"
    decisions.transition(card["id"], ("open",), "answered", answer={"action": "merge"})
    decisions.execute(card["id"])
    assert state(card["id"])[0] == "done" and len(world.merge_calls()) == 1
    assert len(world.review_calls()) == 1


def test_a_pull_request_that_merged_during_the_read_back_is_merged(world, tap):
    world.review_effect = {"reviewDecision": "APPROVED", "state": "MERGED", "mergeCommit": {"oid": "c" * 40},
                           "mergeStateStatus": "UNKNOWN"}
    rid = tap()
    assert state(rid)[0] == "done" and "Merged" in state(rid)[1]


def test_a_push_during_the_read_back_stops_the_merge(world, tap):
    world.review_effect = {"reviewDecision": "REVIEW_REQUIRED", "mergeStateStatus": "UNKNOWN", "headRefOid": "b" * 40}
    rid = tap()
    assert len(world.review_calls()) == 1 and world.merge_calls() == []
    assert "stale: PR moved to bbbbbbb" in state(rid)[1]


def test_a_read_back_that_always_fails_says_so(world, tap, monkeypatch):
    plain = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["gh", "pr", "view"] and world.review_calls():
            raise core.CommandError("gh pr view: exit 1\nHTTP 502")
        return plain(argv, env)
    monkeypatch.setattr(core, "run", run)
    rid = tap()
    assert world.merge_calls() == [] and "approved" in state(rid)[1] and "HTTP 502" in state(rid)[1]


def test_a_check_that_the_review_starts_stops_a_full_access_merge(world, tap):
    world.review_effect = {"reviewDecision": "APPROVED", "mergeStateStatus": "UNSTABLE", "statusCheckRollup": RUNNING}
    rid = tap(kind="full-access")
    assert len(world.review_calls()) == 1 and world.merge_calls() == []
    assert "checks running" in state(rid)[1]


def test_a_stop_during_the_read_back_ends_the_merge(world, tap, monkeypatch):
    def check(card):
        if world.review_calls():
            raise stopping.Cancelled(f"{card}: Stop requested")
    monkeypatch.setattr(stopping, "check", check)
    tap()
    assert len(world.review_calls()) == 1 and world.merge_calls() == []


@pytest.mark.parametrize("rule", [True, False])
def test_a_tap_reads_the_checks_of_a_sandboxed_run_only_with_the_rule(world, tap, monkeypatch, rule):
    """A token that reads the pull request and not its checks still merges where no rule needs them."""
    world.pr.update(mergeStateStatus="CLEAN", reviewDecision="")
    if not rule:
        monkeypatch.setitem(config.settings, "review_rule", [])
    tap()
    views = [a for a, _ in world.calls if a[:3] == ["gh", "pr", "view"]]
    assert any("statusCheckRollup" in a[-1] for a in views) is rule
    assert len(world.merge_calls()) == 1


@pytest.mark.parametrize("kind", KINDS)
def test_an_approval_that_does_not_count_is_given_once_and_turns_the_button_off(world, tap, kind):
    """Two reviews are required, or the login's review does not count: GitHub goes on asking for a review."""
    world.review_effect = {}
    rid = tap(kind=kind)
    assert len(world.review_calls()) == 1 and "still BLOCKED" in state(rid)[1]
    card = decisions.fresh(decisions.load(rid))
    assert "review is missing" in decisions.unready(card, presence="available")["why"]
    decisions.reading(card, world.pr)  # a later read of GitHub does not turn it on again
    assert "review is missing" in decisions.unready(card, presence="available")["why"]
    decisions.transition(card["id"], ("open",), "answered", answer={"action": "merge"})
    decisions.execute(card["id"])
    assert len(world.review_calls()) == 1 and world.merge_calls() == []


@pytest.mark.parametrize("change, why", [
    ({"headRefOid": "b" * 40}, "stale: PR moved to bbbbbbb"),
    ({"autoMergeRequest": {"enabledAt": "2026-12-31T00:00:00Z"}}, "changed while muster checked it"),
    ({"statusCheckRollup": RUNNING}, "changed while muster checked it")])
def test_a_change_while_the_rules_are_read_is_not_approved(world, tap, monkeypatch, change, why):
    plain = core.run

    def run(argv, env=None, timeout=300):
        if "/rules/branches/" in argv[2]:
            world.pr.update(change)
        return plain(argv, env)
    monkeypatch.setattr(core, "run", run)
    rid = tap()
    assert untouched(world) and why in state(rid)[1]


def test_the_rules_are_read_for_the_whole_branch_name(world):
    decisions.stale_dismissed("o/r", "release/a#1", {})
    assert world.calls[-1][0][2] == "repos/o/r/rules/branches/release/a%231"


def test_a_failed_read_of_github_keeps_the_mark_of_the_approval(world, tap):
    world.review_effect = {"mergeStateStatus": "UNKNOWN"}  # the tap ends with no reading saved for this head
    card = decisions.load(tap())
    decisions.save_check_try(card, 2e9)
    got = decisions.checks_file(card)
    assert got["approved"] == got["head"] == HEAD and got["tried"] == 2e9
