"""A review card ends with its run, with a newer commit, and with its revision (#434 #408 #409). Each test drives a real move
through muster's own code, over the fake board and the fake GitHub of tests/test_state_walk.py."""


import muster.cards as cards
import muster.cleanup as cleanup
import muster.core as core
import muster.decisions as decisions
import muster.inbox as inbox
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, pipe  # noqa: F401 - pipe: fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, board, clone, fire, revised  # noqa: F401 - fixtures, but CARD and fire
from tests.test_state_walk import (  # noqa: F401 - ship: fixture
    finished_run,
    recommend,
    recommend_args,
    run,
    sent_back_run,
    ship,
    state_of,
    stop_hook,
)


def listed(card):
    """The commits `muster status` lists as waiting for a review of this run."""
    return [r["head"] for r in inbox.reviews(status.cards(comments=False)) if r["run_card"] == card and r.get("head")]


def live(b, card):
    """The keys of the run's review cards that are still on the board."""
    return sorted(k for k, c in b["keys"].items() if k.startswith(f"review:{card}:") and b["cards"][c] != "archived")


def outside_push(p, tmp_path):
    """Recommended at h1, then h2 is pushed from outside: the run is finished and h2 waits for its review."""
    finished_run(p)
    req = recommend(p, tmp_path)
    p["gh"].prs[PR]["headRefOid"] = "h2"
    assert inbox.stale(req) and states.stored(p["card"])["name"] == "finished"
    assert listed(p["card"]) == ["h2"]


def merge_by_hand(p):
    from tests.test_github_walk import hand_merge  # lazy: that module imports test_state_walk

    hand_merge(p["gh"])


# -- the run ends ----------------------------------------------------------------------------------------------------

def test_cleanup_archives_the_run_and_its_review_card(ship, tmp_path):
    outside_push(ship, tmp_path)
    cleanup.retire(ship["card"], "worktree gone", f"retired {ship['card']}: worktree gone")
    assert states.stored(ship["card"])["name"] == "gone" and listed(ship["card"]) == []


def test_a_run_archived_by_hand_ends_its_review_card(ship, tmp_path):
    """states.outside asks for the move to gone and names no effect."""
    outside_push(ship, tmp_path)
    core.kanban("archive", ship["card"])
    runs.flush()
    assert states.stored(ship["card"])["name"] == "gone" and listed(ship["card"]) == []


def test_a_merge_at_a_later_commit_ends_the_review_card(ship, tmp_path):
    outside_push(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h3"  # one more push, then a person merges it
    merge_by_hand(ship)
    runs.flush()
    assert state_of(ship["card"]) == "merged" and live(ship["board"], ship["card"]) == []


def test_a_review_card_the_board_kept_is_ended_by_the_next_flush(ship, tmp_path):
    outside_push(ship, tmp_path)
    merge_by_hand(ship)
    ship["board"]["fail"]["archive"] = 1
    states.outside(ship["card"], states.board())
    assert states.stored(ship["card"])["next"]["to"] == "merged"  # saved, not lost
    states.settle(ship["card"], states.board())
    assert states.stored(ship["card"])["name"] == "merged" and live(ship["board"], ship["card"]) == []


def review_card(card, head="h2"):
    return cards.post(cards.WAKE, card, f"review:{card}:{head}", "t", "b", "x")[0]


def test_a_run_with_no_stored_state_ends_its_review_card_when_it_is_retired(revised):
    review_card(CARD)
    review_card("t_other")  # another run's card stays
    assert states.stored(CARD) is None
    assert states.move(CARD, "gone", {"status": "archived"}, ["set_card"]) is None
    assert live(revised, CARD) == [] and live(revised, "t_other") == ["review:t_other:h2"]


def test_an_issue_run_with_no_run_record_ends_its_review_card_too(revised):
    revised["cards"]["t_issue"] = "done"
    review_card("t_issue")
    assert states.move("t_issue", "gone", {"status": "archived"}, ["set_card"]) is None
    assert live(revised, "t_issue") == []


def test_cleanup_ends_the_review_cards_of_a_run_already_archived(revised, capsys):
    """A run with no stored state that the human archived makes no move, and one archived before this fix left its card."""
    review_card(CARD)
    review_card("t_gone")
    revised["cards"]["t_gone"] = "archived"
    review_card("t_unknown")  # the board does not know this run card: never taken for archived
    assert cleanup.end_left_reviews(dry=True) is False and live(revised, "t_gone") == ["review:t_gone:h2"]
    assert cleanup.end_left_reviews(dry=False) is False
    assert live(revised, "t_gone") == [] and len(live(revised, CARD)) == len(live(revised, "t_unknown")) == 1


# -- a newer commit --------------------------------------------------------------------------------------------------

def test_recommending_a_newer_commit_ends_the_older_review_card(ship, tmp_path):
    outside_push(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h3"
    args = recommend_args(ship, tmp_path)
    args.head = "h3"
    assert decisions.recommend(args) == 0 and states.stored(ship["card"])["name"] == "recommended"
    assert listed(ship["card"]) == [] and live(ship["board"], ship["card"]) == []


def test_a_revision_ends_the_older_review_card_and_keeps_its_own(ship, tmp_path, monkeypatch):
    import muster.publish as publish

    sent_back_run(ship, tmp_path)
    review_card(ship["card"], "h0")
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None))
    stop_hook(ship, monkeypatch)
    assert state_of(ship["card"]) == "finished" and live(ship["board"], ship["card"]) == [f"review:{ship['card']}:h2"]


def test_a_second_review_of_the_same_commit_keeps_its_card(ship, tmp_path):
    """The key of a commit reviewed once more ends in the cycle: only its commit is compared."""
    sent_back_run(ship, tmp_path)
    review_card(ship["card"], "h0")
    decisions.review_card(ship["card"], decisions.run_of(ship["card"]), PR, "h1", 2, "Sent back.", again=True)
    assert state_of(ship["card"]) == "finished" and live(ship["board"], ship["card"]) == [f"review:{ship['card']}:h1:2"]
    assert listed(ship["card"]) == ["h1"]  # the request sent back at h1 does not cover the second review


def test_the_old_request_ends_though_the_board_refuses_the_new_card(ship, tmp_path):
    """#408: nobody can tap a merge of h1 while the pull request is at h2, and the saved move posts the card later."""
    finished_run(ship)
    req = recommend(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h2"
    ship["board"]["fail"]["create"] = 1
    assert inbox.stale(req).startswith("Not shown: stale: PR moved")
    assert decisions.load(req["id"])["status"] == "stale" and live(ship["board"], ship["card"]) == []
    states.settle(ship["card"], states.board())  # the next flush
    assert state_of(ship["card"]) == "finished" and listed(ship["card"]) == ["h2"]


def test_a_busy_run_keeps_the_old_request_open(ship, tmp_path, monkeypatch):
    """No move was saved, so the open request is still what makes the next check try again."""
    from tests import steps

    finished_run(ship)
    req = recommend(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h2"
    monkeypatch.setattr(decisions, "TAP_WAIT", 0)
    with steps.elsewhere(runs.run_dir(ship["card"])):
        assert inbox.stale(req) is None
    assert decisions.load(req["id"])["status"] == "open"
    assert inbox.stale(req) and listed(ship["card"]) == ["h2"]


def test_a_push_after_the_check_keeps_its_own_review_card(ship, tmp_path, monkeypatch):
    """recommend checked the head at h1; h2 was pushed and its card posted before recommend ended the others."""
    outside_push(ship, tmp_path)  # h1 recommended, h2 pushed: the card of h2 waits
    monkeypatch.setattr(decisions, "view", lambda url, fields, **k: {"headRefOid": "h2"})
    decisions.superseded(ship["card"], "h1", PR)
    assert listed(ship["card"]) == ["h2"]
    decisions.superseded(ship["card"], "h2", PR)
    assert listed(ship["card"]) == ["h2"] and live(ship["board"], ship["card"]) == [f"review:{ship['card']}:h2"]
