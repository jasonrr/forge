import os
import time

import pytest

from muster import core, decisions, release
from tests.test_decisions import HEAD, LINES, URL, build, rec_args, state, world  # noqa: F401 - fixture


@pytest.fixture
def told(monkeypatch):
    calls = []
    monkeypatch.setattr(release, "notice", lambda *a: calls.append(a))
    return calls


def rule(monkeypatch, *answer, error=None):
    def merge_rule(run, pr, head, by="rule"):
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
    assert len(decisions.for_run_card("t_1", "build")) == 1


@pytest.mark.parametrize("said", [{"action": "nothing"}, {"action": "send-back"},
                                  {"text": "do not merge: rename the column first"}])
def test_a_head_the_human_held_back_is_never_merged_by_the_rule(world, tmp_path, capsys, monkeypatch, told, said):
    rule(monkeypatch, "wait", "its checks pass")
    first = recommended(tmp_path, capsys)
    decisions.transition(first["id"], ("open",), "answered", answer=said)
    decisions.transition(first["id"], ("answered",), "done", outcome="done")
    rule(monkeypatch, "merge", None)
    again = recommended(tmp_path, capsys)
    assert again["id"] != first["id"] and again["status"] == "open" and again["rule"]["state"] == "ask"
    assert text(again).endswith(decisions.rule_line(again["rule"])) and "this commit" in again["rule"]["why"]
    release.merges()
    assert decisions.load(again["id"])["status"] == "open" and world.merge_calls() == []


def ruled(world):
    return build(world, {"action": "merge", "by": "rule"}, rule={"state": "merge", "why": None})


def fresh_cards(rid):
    return [r for r in decisions.for_run_card("t_1", "build") if r["id"] != rid]


def test_a_merge_by_the_rule_reads_the_rule_again_and_says_by_itself(world, monkeypatch, told):
    rid = ruled(world)
    rule(monkeypatch, "merge", None)
    decisions.execute(rid)
    assert world.merge_calls() == [["gh", "pr", "merge", URL, "--squash", "--match-head-commit", HEAD]]
    status, outcome = state(rid)
    assert status == "done" and outcome.startswith("✅ Merged by itself\n")
    [(run_card, key, title, line)] = told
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
    [(run_card, key, title, line)] = told
    assert key == "merged:" + HEAD


# -- what the review found: a card never promises what will not happen, and a merge the rule owned never fails unseen


def test_a_fresh_card_after_the_rule_let_go_drops_its_promise_and_says_why(world, monkeypatch, told):
    promise = "R\n\n" + decisions.RULE_LINES["merge"]
    rid = ruled(world)
    decisions.update(rid, questions=[{**decisions.load(rid)["questions"][0], "text": promise}])
    rule(monkeypatch, "ask", "the check ci did not pass")
    decisions.execute(rid)
    [card] = fresh_cards(rid)
    assert text(card) == "R\n\n**Needs your tap:** it does not merge by itself, because the check ci did not pass."


def test_a_fresh_card_for_a_tap_on_a_waiting_card_drops_the_wait_line(world):
    line = decisions.RULE_LINES["wait"].format(why="its checks pass")
    rid = build(world, {"action": "merge"}, rule={"state": "wait", "why": "its checks pass"})
    decisions.update(rid, questions=[{**decisions.load(rid)["questions"][0], "text": "R\n\n" + line}])
    card = decisions.fresh(decisions.load(rid))
    assert text(card) == "R" and "rule" not in card


@pytest.mark.parametrize("change, why", [
    (lambda w: w.pr.update(mergeStateStatus="DIRTY"), "the merge state is DIRTY, not clean"),
    (lambda w: setattr(w, "merge_error", "gh: exit 1\nHTTP 502"), "HTTP 502"),
    (lambda w: setattr(w, "merges_on_call", False), "Merge not confirmed"),
])
def test_a_merge_the_rule_owned_that_fails_leaves_a_fresh_card_saying_why(world, monkeypatch, told, change, why):
    rid = ruled(world)
    rule(monkeypatch, "merge", None)
    change(world)
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and outcome.startswith("Not merged by itself: ") and why in outcome
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and "rule" not in card and why in text(card)


def test_a_merge_the_rule_owned_that_cannot_read_github_leaves_a_fresh_card(world, monkeypatch, told):
    rid = ruled(world)
    world.gh_missing = True
    decisions.execute(rid)
    assert state(rid)[0] == "failed"
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and "Needs your tap" in text(card)


def test_a_merge_the_rule_owned_interrupted_and_not_merged_leaves_a_fresh_card(world, monkeypatch, told):
    rid = ruled(world)
    decisions.transition(rid, ("answered",), "executing", executing_boot="cli:1")
    world.pr.update(state="CLOSED")
    decisions.recover(decisions.load(rid))
    status, outcome = state(rid)
    assert status == "failed" and "Not merged by itself" in outcome
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and told == []


def test_a_tap_merge_github_refuses_leaves_a_fresh_card(world):
    rid = build(world, {"action": "merge"})
    world.pr["mergeStateStatus"] = "BLOCKED"
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and outcome.startswith("Not merged: the merge state is BLOCKED, not clean")
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and "Needs your tap" in text(card)


def test_a_tap_merge_that_cannot_read_github_leaves_a_fresh_card(world):
    rid = build(world, {"action": "merge"})
    world.gh_missing = True
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and outcome.startswith("Not merged: ") and world.merge_calls() == []
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and "Needs your tap" in text(card)


def test_a_tap_merge_github_reads_open_after_leaves_a_fresh_card(world):
    rid = build(world, {"action": "merge"})
    world.merges_on_call = False
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and outcome.startswith("Not merged: Merge not confirmed: GitHub reads OPEN")
    [card] = fresh_cards(rid)
    assert card["status"] == "open"


def test_the_coordinator_withdraws_a_waiting_merge_by_recommending_again(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, "wait", "its checks pass")
    first = recommended(tmp_path, capsys)
    again = recommended(tmp_path, capsys, choice="send-back", feedback="Fix it.")
    assert again["id"] != first["id"] and again["status"] == "open" and "rule" not in again
    assert decisions.load(first["id"])["status"] == "stale"


def test_the_coordinator_withdraws_a_merge_the_rule_holds_for_before_the_pass_takes_it(world, tmp_path, capsys,
                                                                                         monkeypatch, told):
    rule(monkeypatch, "merge", None)
    first = recommended(tmp_path, capsys)
    again = recommended(tmp_path, capsys, choice="nothing")
    assert again["id"] != first["id"] and decisions.load(first["id"])["status"] == "stale"


def test_a_merge_already_running_cannot_be_withdrawn(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, "merge", None)
    first = recommended(tmp_path, capsys)
    decisions.transition(first["id"], ("answered",), "executing", executing_boot="cli:1")
    assert recommended(tmp_path, capsys, choice="nothing")["id"] == first["id"]


def test_a_tapped_card_is_not_withdrawn_in_a_repo_with_no_rule(world, tmp_path, capsys, monkeypatch, told):
    rule(monkeypatch, None, None)
    first = recommended(tmp_path, capsys)
    assert recommended(tmp_path, capsys, choice="nothing")["id"] == first["id"]


# -- the second review: a merge the rule owned is handed back once, waits when GitHub is still working, and is told


def test_a_merge_the_rule_owned_recovered_twice_from_one_read_leaves_one_fresh_card(world, monkeypatch, told):
    rid = ruled(world)
    decisions.transition(rid, ("answered",), "executing", executing_boot="cli:1")
    world.pr.update(state="CLOSED")
    snapshot = decisions.load(rid)
    decisions.recover(snapshot)
    decisions.recover(snapshot)  # the gateway's scan and the pass, each from what it listed
    assert len(fresh_cards(rid)) == 1


def waits_again(rid, why):
    """The request is stale and one fresh card waits for its checks, as long as the first one has."""
    old = decisions.load(rid)
    assert old["status"] == "stale" and old["outcome"].startswith("Not merged yet: ")
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and card["rule"] == {"state": "wait", "why": why}
    assert card["created_at"] == old["created_at"] and "answer" not in card
    assert text(card).endswith(decisions.RULE_LINES["wait"].format(why=why))
    return card


@pytest.mark.parametrize("merge_state", ["UNKNOWN", "BLOCKED"])
def test_a_merge_the_rule_owned_that_github_still_works_out_waits_again(world, monkeypatch, told, merge_state):
    rid = ruled(world)
    rule(monkeypatch, "merge", None)
    world.pr["mergeStateStatus"] = merge_state
    decisions.execute(rid)
    assert world.merge_calls() == [] and told == []
    waits_again(rid, f"GitHub's merge state is no longer {merge_state}")


def test_a_merge_the_rule_owned_whose_checks_run_again_waits_again(world, monkeypatch, told):
    rid = ruled(world)
    rule(monkeypatch, "wait", "its checks pass")
    decisions.execute(rid)
    assert world.merge_calls() == []
    waits_again(rid, "its checks pass")


def test_a_tap_on_a_waiting_card_while_its_checks_run_goes_back_to_waiting(world, monkeypatch, told):
    rule(monkeypatch, error=AssertionError("a tap does not read the rule"))
    rid = build(world, {"action": "merge"}, rule={"state": "wait", "why": "its checks pass"})
    world.pr["mergeStateStatus"] = "BLOCKED"
    decisions.execute(rid)
    assert world.merge_calls() == []
    waits_again(rid, "GitHub's merge state is no longer BLOCKED")


def test_a_tap_on_a_card_the_rule_refused_fails_as_a_tap_does(world):
    rid = build(world, {"action": "merge"}, rule={"state": "ask", "why": "x"})
    world.pr["mergeStateStatus"] = "BLOCKED"
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and outcome.startswith("Not merged: the merge state is BLOCKED, not clean")
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and "because the merge state is BLOCKED, not clean" in text(card)


def test_a_merge_the_rule_owned_whose_run_cannot_be_read_leaves_a_fresh_card(world, monkeypatch, told):
    def lost(run_card):
        raise core.CommandError("hermes kanban show: exit 1")

    rid = ruled(world)
    monkeypatch.setattr(decisions, "run_of", lost)
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and "Not merged by itself: hermes kanban show: exit 1" in outcome
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and world.merge_calls() == []


def test_a_notice_of_a_merge_the_board_did_not_take_is_sent_on_the_next_pass(world, monkeypatch):
    calls, answers = [], [False, True]
    monkeypatch.setattr(release, "notice", lambda *a: calls.append(a) or answers.pop(0))
    rid = ruled(world)
    rule(monkeypatch, "merge", None)
    decisions.execute(rid)
    assert state(rid)[0] == "done" and len(calls) == 1
    release.retell()
    release.retell()
    assert calls == [calls[0], calls[0]] and calls[0][1] == "merged:" + HEAD


def test_the_release_tick_retells():
    assert release.retell in release.PASSES


# -- the third review: a merge the rule made that GitHub cannot read back is not called unmerged


def blind_after_merge(world, monkeypatch):
    """GitHub merges, then every `gh pr view` fails until the returned function is called."""
    real, blind = world.run, []

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["gh", "pr", "view"] and blind:
            world.calls.append((argv, env))
            raise core.CommandError("gh pr view: exit 1\nHTTP 502")
        out = real(argv, env)
        if argv[:3] == ["gh", "pr", "merge"]:
            blind.append(True)
        return out

    monkeypatch.setattr(core, "run", run)
    return blind.clear


def test_a_merge_the_rule_made_that_github_cannot_read_back_waits_and_is_told_when_read(world, monkeypatch, told):
    rid = ruled(world)
    rule(monkeypatch, "merge", None)
    see = blind_after_merge(world, monkeypatch)
    decisions.execute(rid, f"cli:{os.getpid()}")
    req = decisions.load(rid)
    assert req["status"] == "executing" and req.get("unconfirmed") and fresh_cards(rid) == [] and told == []
    release.merges()  # still blind: the pass reads again, and still says nothing
    assert decisions.load(rid)["status"] == "executing" and fresh_cards(rid) == [] and told == []
    see()
    release.merges()
    status, outcome = state(rid)
    assert status == "done" and outcome.startswith("✅ Merged by itself") and len(world.merge_calls()) == 1
    [(run_card, key, title, line)] = told
    assert key == "merged:" + HEAD and fresh_cards(rid) == []


def test_a_tap_merge_github_cannot_read_back_waits_and_is_settled_when_read(world, monkeypatch, told):
    rid = build(world, {"action": "merge"})
    see = blind_after_merge(world, monkeypatch)
    decisions.execute(rid, f"cli:{os.getpid()}")
    req = decisions.load(rid)
    assert req["status"] == "executing" and req.get("unconfirmed") and fresh_cards(rid) == []
    assert "Not merged" not in (req.get("outcome") or "")
    release.merges()  # still blind: read again next pass
    assert decisions.load(rid)["status"] == "executing" and fresh_cards(rid) == []
    see()
    release.merges()
    status, outcome = state(rid)
    assert status == "done" and outcome.startswith("✅ Merged") and fresh_cards(rid) == []
    assert len(world.merge_calls()) == 1 and told == []  # a tap: the human saw the card, no by-itself notice


def test_a_tap_merge_unconfirmed_then_read_open_leaves_a_fresh_card(world, monkeypatch, told):
    rid = build(world, {"action": "merge"})
    world.merges_on_call = False
    see = blind_after_merge(world, monkeypatch)
    decisions.execute(rid, f"cli:{os.getpid()}")
    assert decisions.load(rid)["status"] == "executing"
    see()
    release.merges()
    status, outcome = state(rid)
    assert status == "failed" and outcome.startswith("Not merged: Merge not confirmed: GitHub reads OPEN")
    [card] = fresh_cards(rid)
    assert card["status"] == "open"


def test_a_tap_merge_unconfirmed_then_read_queued_is_queued_with_no_card(world, monkeypatch, told):
    """As _merge reads the same facts: GitHub's merge queue or auto-merge holds it, so it is queued, not refused."""
    rid = build(world, {"action": "merge"})
    world.merges_on_call = False
    see = blind_after_merge(world, monkeypatch)
    decisions.execute(rid, f"cli:{os.getpid()}")
    assert decisions.load(rid)["status"] == "executing"
    world.pr["autoMergeRequest"] = {"enabledAt": "now"}
    see()
    release.merges()
    assert state(rid) == ("done", decisions.QUEUED) and fresh_cards(rid) == []


def test_a_skipped_pipelines_merge_read_back_later_completes_the_runs_card(world, monkeypatch, told):
    """As _merge does on a merge it reads back at once: the run card, blocked on its draft, completes for cleanup."""
    from muster import adhoc, runs

    monkeypatch.setattr(decisions, "skipped_pipeline", lambda run_card: "task 3")
    monkeypatch.setattr(runs, "load", lambda run_card: {"repo": "acme/app", "run_card": run_card})
    done = []
    monkeypatch.setattr(adhoc, "complete", lambda run, pr: done.append((run["run_card"], pr)))
    rid = build(world, {"action": "merge"})
    see = blind_after_merge(world, monkeypatch)
    decisions.execute(rid, f"cli:{os.getpid()}")
    assert decisions.load(rid)["status"] == "executing" and done == []
    see()
    release.merges()
    assert state(rid)[0] == "done" and done == [("t_1", {"url": URL, "state": "MERGED"})]


def test_a_merge_the_rule_owned_recovered_while_github_cannot_be_read_waits(world, monkeypatch, told):
    rid = ruled(world)
    decisions.transition(rid, ("answered",), "executing", executing_boot="cli:999999")
    world.gh_missing = True
    decisions.recover(decisions.load(rid))
    req = decisions.load(rid)
    assert req["status"] == "executing" and req.get("unconfirmed") and fresh_cards(rid) == [] and told == []


def test_a_merge_the_rule_owned_unconfirmed_past_the_wait_goes_to_the_tap_without_saying_not_merged(world, monkeypatch,
                                                                                                      told):
    rid = ruled(world)
    decisions.transition(rid, ("answered",), "executing", executing_boot="cli:999999",
                         unconfirmed=time.time() - release.WAIT_MAX - 1)
    world.gh_missing = True
    decisions.recover(decisions.load(rid))
    status, outcome = state(rid)
    assert status == "failed" and "Not merged" not in outcome and "could not be confirmed" in outcome
    [card] = fresh_cards(rid)
    assert card["status"] == "open" and "check the pull request" in text(card)


@pytest.mark.parametrize("after, hint", [
    (None, "puts it into main now, as it stands. Muster does not deploy."),
    ("ask", "puts it into main now, as it stands. You are then asked whether to release it to production."),
    ("release", "puts it into main now, as it stands. It is then released to production by itself."),
    ("deploy", "puts it into main now, as it stands. main deploys: the deploy starts and is followed."),
])
def test_the_merge_hint_says_what_the_merge_starts(world, tmp_path, capsys, monkeypatch, told, after, hint):
    from muster import config
    rule(monkeypatch, None, None)
    monkeypatch.setattr(release, "after_merge", lambda run: after)
    branch = "main" if after == "deploy" else "production"
    monkeypatch.setitem(config.settings, "repos", ["acme/app"])
    monkeypatch.setitem(config.settings, "deploy_branch", [f"acme/app={branch}"] if after else [])
    req = recommended(tmp_path, capsys)
    assert req["hints"][0] == f"• {req['choices'][0][0]}: {hint}"
    if after:
        assert req["release"] == {"ask": "merge", "repo": "acme/app", "branch": branch, "sha": None, "changes": []}
    else:
        assert "release" not in req


def test_a_fresh_build_card_keeps_what_the_merge_starts(world, tmp_path, capsys, monkeypatch, told):
    from muster import config
    rule(monkeypatch, None, None)
    monkeypatch.setattr(release, "after_merge", lambda run: "ask")
    monkeypatch.setitem(config.settings, "repos", ["acme/app"])
    monkeypatch.setitem(config.settings, "deploy_branch", ["acme/app=production"])
    req = recommended(tmp_path, capsys)
    assert decisions.fresh(req)["release"] == req["release"]


def test_no_rule_a_second_recommendation_while_the_first_is_answered_makes_a_new_card(world, tmp_path, capsys):
    """A repo with no rule behaves as before: only an open request for the same head is the same recommendation."""
    from muster import config
    assert not config.settings.get("merge_rule")
    first = recommended(tmp_path, capsys)
    decisions.transition(first["id"], ("open",), "answered", answer={"action": "nothing"})
    second = recommended(tmp_path, capsys)
    assert second["id"] != first["id"] and second["status"] == "open"
