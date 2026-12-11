"""Requests, release, conflict runs and cleanup change a run only through states.move: after recommend, a Merge tap, a
refused Merge, a send back, Release now and cleanup, the stored state is the state its records read, and no move is
left half done."""

import muster.core as core
import muster.decisions as decisions
import muster.launcher as launcher
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests import steps
from tests.test_crash_walk import merge_cut  # noqa: F401 - fixture
from tests.test_moves_pipeline import same
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures
from tests.test_state_walk import (  # noqa: F401 - ship, rship and recommended_run are fixtures
    PR,
    cleaner,
    deploy_run,
    finished_run,
    quiet_then_gone,
    recommend,
    recommended_run,
    release_asked,
    rship,
    ship,
    tap,
)


def test_recommend_stores_recommended(ship, tmp_path):
    finished_run(ship)
    assert same(ship["card"]) == "finished"
    recommend(ship, tmp_path)
    assert same(ship["card"]) == "recommended"


def test_a_merge_tap_stores_merged(recommended_run):
    tap(recommended_run, "merge")
    assert same(recommended_run["card"]) == "merged"


def test_a_refused_merge_stores_recommended_with_one_open_request(recommended_run):
    recommended_run["gh"].merge_error = "gh pr merge: exit 1\nthe base branch policy prohibits the merge"
    tap(recommended_run, "merge")
    assert same(recommended_run["card"]) == "recommended"
    assert len([r for r in decisions.for_run_card(recommended_run["card"], "build") if r["status"] == "open"]) == 1


def test_leave_open_stores_finished(recommended_run):
    tap(recommended_run, "nothing")
    assert same(recommended_run["card"]) == "finished"


def test_a_send_back_stores_revising(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    tap(ship, "send-back")
    assert same(ship["card"]) == "revising"


def test_an_outside_push_stores_finished(recommended_run):
    import muster.inbox as inbox

    [req] = [r for r in decisions.for_run_card(recommended_run["card"], "build") if r["status"] == "open"]
    recommended_run["gh"].prs[PR]["headRefOid"] = "h2"
    inbox.stale(req)
    assert same(recommended_run["card"]) == "finished"


def test_release_now_stores_releasing_then_live(rship, tmp_path):
    req = release_asked(rship, tmp_path)
    assert same(rship["card"]) == "merged"
    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert same(rship["card"]) == "releasing"
    rship["gh"].runs["c1"] = [deploy_run()]
    release.deploys()
    assert same(rship["card"]) == "live"


def test_a_failed_deploy_stores_not_live(rship, tmp_path):
    req = release_asked(rship, tmp_path)
    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    rship["gh"].runs["c1"] = [deploy_run("failure")]
    release.deploys()
    assert same(rship["card"]) == "not-live"


def test_cleanup_stores_gone(recommended_run, monkeypatch):
    tap(recommended_run, "merge")
    gh, sweep = cleaner(recommended_run, monkeypatch, "merged")
    quiet_then_gone(recommended_run, sweep)
    assert runs.load(recommended_run["card"])["state"]["name"] == "gone"
    assert runs.load(recommended_run["card"])["state"]["next"] is None


def test_a_tap_while_the_run_is_busy_fails_and_the_card_follows(recommended_run, monkeypatch):
    monkeypatch.setattr(decisions, "TAP_WAIT", 0)
    with steps.elsewhere(runs.run_dir(recommended_run["card"])):
        req = tap(recommended_run, "merge")
    assert req["status"] == "failed" and req["outcome"] == decisions.BUSY_TAP
    assert recommended_run["gh"].observed == []  # nothing was merged
    assert same(recommended_run["card"]) == "recommended"
    assert len([r for r in decisions.for_run_card(recommended_run["card"], "build") if r["status"] == "open"]) == 1


def test_a_merge_whose_move_to_merged_finds_the_lock_busy_is_finished_by_the_next_release_pass(recommended_run,
                                                                                               monkeypatch):
    real, raised = decisions.moved, []

    def moved(req, froms, to, *a, **k):
        if to == "merged" and not raised:
            raised.append(to)
            raise launcher.LaunchFailure("busy", "another launch or recover of this card is running")
        return real(req, froms, to, *a, **k)
    monkeypatch.setattr(decisions, "moved", moved)
    req = tap(recommended_run, "merge")
    assert raised and req["status"] == "executing" and recommended_run["gh"].prs[PR]["state"] == "MERGED"
    release.merges()  # the same boot is alive: the pass reads GitHub back all the same
    assert decisions.load(req["id"])["status"] == "done"
    assert same(recommended_run["card"]) == "merged"


def test_a_merge_its_refusal_check_stops_ends_finished(recommended_run):
    """merging > finished, through states.move (a row of MOVES)."""
    recommended_run["gh"].prs[PR]["isDraft"] = True  # made a draft after the review
    req = tap(recommended_run, "merge")
    assert req["status"] == "failed" and recommended_run["gh"].observed == []
    assert same(recommended_run["card"]) == "finished"
    assert not [r for r in decisions.for_run_card(recommended_run["card"], "build") if r["status"] == "open"]


def test_a_merge_that_raises_hands_the_card_back(recommended_run, monkeypatch):
    monkeypatch.setattr(decisions, "refusal", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("a bug")))
    req = tap(recommended_run, "merge")
    assert req["status"] == "failed" and recommended_run["gh"].observed == []
    assert same(recommended_run["card"]) == "recommended"
    assert len([r for r in decisions.for_run_card(recommended_run["card"], "build") if r["status"] == "open"]) == 1


def test_a_recover_that_cannot_read_github_ends_finished(merge_cut, monkeypatch):
    """merging > finished, through states.move (a row of MOVES)."""
    monkeypatch.setattr(decisions, "view", lambda *a, **k: (_ for _ in ()).throw(core.CommandError("gh: no network")))
    decisions.recover(merge_cut["req"])
    assert decisions.load(merge_cut["req"]["id"])["status"] == "failed"
    assert same(merge_cut["card"]) == "finished"


def test_a_recover_with_the_pull_request_closed_ends_finished(merge_cut):
    merge_cut["gh"].prs[PR]["state"] = "CLOSED"
    decisions.recover(merge_cut["req"])
    assert decisions.load(merge_cut["req"]["id"])["status"] == "failed"
    assert same(merge_cut["card"]) == "finished"


def test_a_send_back_retried_after_a_failed_delivery_stores_revising(ship, tmp_path, monkeypatch):
    """finished > revising, through states.move (a row of MOVES)."""
    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    real, refused = decisions.type_prompt, []

    def type_prompt(rid, run, text):
        if not refused:
            refused.append(rid)
            return "Not sent: the agent was busy, so Muster did not send it"
        return real(rid, run, text)
    monkeypatch.setattr(decisions, "type_prompt", type_prompt)
    tap(ship, "send-back")
    assert same(ship["card"]) == "finished"
    [retry] = [r for r in decisions.for_run_card(ship["card"], "feedback") if r["status"] == "open"]
    decisions.transition(retry["id"], ("open",), "answered", answer={"action": "send"})
    decisions.execute(retry["id"])
    assert decisions.load(retry["id"])["status"] == "done"
    assert same(ship["card"]) == "revising"


def test_two_movers_of_a_run_with_no_stored_state_make_one_card(recommended_run, monkeypatch):
    """#490: both movers read the request open and run the effects; the second finds the first one's card."""
    card = recommended_run["card"]
    with states.lock(card):
        runs.save_key(card, "state", "launched")  # an old run: its state is a launch outcome string, stored() is None
    [req] = [r for r in decisions.for_run_card(card, "build") if r["status"] == "open"]
    fresh = {"request": decisions.fresh_request(req, "a test")}
    real = decisions.transition
    monkeypatch.setattr(decisions, "transition", lambda *a, **k: (decisions.load(req["id"]), False))  # the other mover won
    decisions.settled(req, ("open",), "failed", {"outcome": "x"}, "finished", ("recommended",), fresh, ["make_request"])
    monkeypatch.setattr(decisions, "transition", real)
    decisions.settled(req, ("open",), "failed", {"outcome": "x"}, "finished", ("recommended",), fresh, ["make_request"])
    assert len([r for r in decisions.for_run_card(card, "build") if r["status"] == "open"]) == 1
