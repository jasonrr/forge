from tests.test_decisions import HEAD, LINES, URL, build, rec_args, state, world  # noqa: F401 - fixture
from muster import core, decisions, release

import pytest


@pytest.fixture
def told(monkeypatch):
    calls = []
    monkeypatch.setattr(release, "notice", lambda *a: calls.append(a))
    return calls


def rule(monkeypatch, *answer, error=None):
    def merge_rule(run, pr, head):
        if error:
            raise error
        return answer

    monkeypatch.setattr(release, "merge_rule", merge_rule)


def recommended(tmp_path, capsys, **kw):
    assert decisions.recommend(rec_args(tmp_path, **kw)) == 0
    return decisions.load(capsys.readouterr().out.strip())


def text(req):
    return req["questions"][0]["text"]


def test_a_recommendation_the_rule_holds_for_is_answered_not_asked(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, "merge", None)
    req = recommended(tmp_path, capsys)
    assert req["status"] == "answered" and req["answer"] == {"action": "merge", "by": "rule"}
    assert req["rule"] == {"state": "merge", "why": None}
    assert text(req).endswith(decisions.RULE_LINES["merge"])
    assert world.merge_calls() == []


def test_a_recommendation_that_waits_or_is_refused_stays_open_and_says_why(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, "wait", "its checks pass")
    req = recommended(tmp_path, capsys)
    assert req["status"] == "open"
    assert text(req).endswith("it merges without a tap once its checks pass. Your tap works too.")
    rule(monkeypatch, "ask", "src/x is outside the paths this repo lists")
    world.pr["headRefOid"] = "b" * 40
    req = recommended(tmp_path, capsys, head="b" * 40)
    assert req["status"] == "open"
    assert text(req).endswith("it does not merge by itself, because src/x is outside the paths this repo lists.")


def test_send_back_and_leave_open_never_read_the_rule(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, error=AssertionError("read the rule"))
    assert decisions.recommend(rec_args(tmp_path, choice="send-back", feedback="Fix it.")) == 0
    world.pr["headRefOid"] = "b" * 40
    assert decisions.recommend(rec_args(tmp_path, choice="nothing", head="b" * 40)) == 0


def test_a_repo_with_no_rule_gets_the_card_it_gets_today(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, None, None)
    req = recommended(tmp_path, capsys)
    assert req["status"] == "open" and "rule" not in req
    assert text(req) == "**🟡 PR #9 · T**\n**Coordinator recommends merging it.**\n\nLooks good." + LINES


def test_a_rule_that_cannot_be_checked_asks(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, error=core.CommandError("boom"))
    req = recommended(tmp_path, capsys)
    assert req["status"] == "open" and "the rule could not be checked" in text(req)


def test_a_second_recommend_for_the_same_head_makes_no_second_request(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, "merge", None)
    assert decisions.recommend(rec_args(tmp_path)) == 0
    first = capsys.readouterr().out.strip()
    assert decisions.recommend(rec_args(tmp_path)) == 0
    assert capsys.readouterr().out.strip() == first
    assert len(decisions.for_ledger("t_1", "build")) == 1


def ruled(world):
    return build(world, {"action": "merge", "by": "rule"}, rule={"state": "merge", "why": None})


def fresh_cards(rid):
    return [r for r in decisions.for_ledger("t_1", "build") if r["id"] != rid]


def test_a_merge_by_the_rule_reads_the_rule_again_and_says_by_itself(world, monkeypatch, told):
    rid = ruled(world)
    rule(monkeypatch, "merge", None)
    decisions.execute(rid)
    assert world.merge_calls() == [["gh", "pr", "merge", URL, "--squash", "--match-head-commit", HEAD]]
    status, outcome = state(rid)
    assert status == "done" and outcome.startswith("✅ Merged by itself\n")
    [(ledger, key, title, line)] = told
    assert key == "merged:" + HEAD


def test_a_rule_that_no_longer_holds_merges_nothing_and_leaves_a_fresh_card(world, monkeypatch, told):
    rid = ruled(world)
    rule(monkeypatch, "ask", "the check ci did not pass")
    decisions.execute(rid)
    assert world.merge_calls() == []
    status, outcome = state(rid)
    assert status == "failed" and "Not merged by itself: the check ci did not pass" in outcome
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and card["head"] == HEAD and "rule" not in card


def test_an_error_in_the_rule_at_the_merge_leaves_a_fresh_card(world, monkeypatch, told):
    rid = ruled(world)
    rule(monkeypatch, error=core.CommandError("boom"))
    decisions.execute(rid)
    assert world.merge_calls() == []
    status, outcome = state(rid)
    assert status == "failed" and "Not merged by itself: the rule could not be checked (boom)" in outcome
    [card] = fresh_cards(rid)
    assert card["status"] == "open"


def test_a_merge_by_the_rule_settled_after_a_crash_still_tells_once(world, monkeypatch, told):
    rid = ruled(world)
    decisions.transition(rid, ("answered",), "executing", executing_boot="cli:1")
    world.pr.update(state="MERGED", mergeCommit={"oid": "c" * 40})
    decisions.recover(decisions.load(rid))
    status, outcome = state(rid)
    assert status == "done" and outcome.startswith("✅ Merged by itself")
    [(ledger, key, title, line)] = told
    assert key == "merged:" + HEAD
