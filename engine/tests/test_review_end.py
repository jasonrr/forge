"""A review that is due ends with its run, with a newer commit, and with its revision (#434 #408 #409). Each test drives a real move
through muster's own code, over the fake machine and the fake GitHub of tests/test_state_walk.py."""
import json
import time

import pytest

import muster.adhoc as adhoc
import muster.cleanup as cleanup
import muster.core as core
import muster.decisions as decisions
import muster.inbox as inbox
import muster.launcher as launcher
import muster.progress as progress
import muster.runs as runs
import muster.sendback as sendback
import muster.states as states
from tests import steps, stored
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, pipe  # noqa: F401 - pipe: fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, clone, machine, revised, run1, told  # noqa: F401 - fixtures, but CARD and told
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
    return [r["head"] for r in inbox.reviews() if r["run_card"] == card and r.get("head")]


def review_due(card):
    """The review that is due (run.json "review_due")."""
    return runs.load(card).get("review_due")


def fails_once(monkeypatch, name):
    """states.<name> raises at its first call, as a record that cannot be written."""
    real, calls = getattr(states, name), []

    def once(*a, **k):
        calls.append(a)
        if len(calls) == 1:
            raise core.CommandError("the disk is full")
        return real(*a, **k)
    monkeypatch.setattr(states, name, once)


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

def test_cleanup_archives_the_run_and_ends_its_review(ship, tmp_path):
    outside_push(ship, tmp_path)
    with cleanup.run_card_lock(ship["card"]):
        cleanup.retired(ship["card"], "worktree gone")
    assert states.stored(ship["card"])["name"] == "gone" and listed(ship["card"]) == []


def test_a_merge_at_a_later_commit_ends_the_review_that_is_due(ship, tmp_path):
    outside_push(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h3"  # one more push, then a person merges it
    merge_by_hand(ship)
    runs.flush()
    assert state_of(ship["card"]) == "merged" and review_due(ship["card"]) is None


def test_a_review_that_did_not_end_is_ended_by_the_next_flush(ship, tmp_path, monkeypatch):
    outside_push(ship, tmp_path)
    merge_by_hand(ship)
    fails_once(monkeypatch, "end_due")
    states.outside(ship["card"])
    assert states.stored(ship["card"])["next"]["to"] == "merged"  # saved, not lost
    states.settle(ship["card"])
    assert states.stored(ship["card"])["name"] == "merged" and review_due(ship["card"]) is None


def review_is_due(card, head="h2"):
    states.keep(card, "review_due", {"head": head, "cycle": None})


def test_a_run_with_no_stored_state_ends_its_review_when_it_is_retired(revised):
    stored.make("t_other", {})
    review_is_due(CARD)
    review_is_due("t_other")  # another run's review stays
    with steps.lock(CARD):
        runs.save_key(CARD, "state", None)
    assert states.stored(CARD) is None
    assert states.move(CARD, "gone", {"status": "archived"}, ["set_blocked"]) is None
    assert review_due(CARD) is None and review_due("t_other") == {"head": "h2", "cycle": None}


# -- a newer commit --------------------------------------------------------------------------------------------------

def test_recommending_a_newer_commit_ends_the_older_review(ship, tmp_path):
    outside_push(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h3"
    args = recommend_args(ship, tmp_path)
    args.head = "h3"
    assert decisions.recommend(args) == 0 and states.stored(ship["card"])["name"] == "recommended"
    assert listed(ship["card"]) == [] and review_due(ship["card"]) is None


def test_a_revision_ends_the_older_review_and_keeps_its_own(ship, tmp_path, monkeypatch):
    import muster.publish as publish

    sent_back_run(ship, tmp_path)
    review_is_due(ship["card"], "h0")
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None, None))
    stop_hook(ship, monkeypatch)
    assert state_of(ship["card"]) == "finished" and review_due(ship["card"]) == {"head": "h2", "cycle": None}


def test_a_second_review_of_the_same_commit_stays_due(ship, tmp_path):
    """The review of a commit reviewed once more holds the cycle: only its commit is compared."""
    sent_back_run(ship, tmp_path)
    review_is_due(ship["card"], "h0")
    decisions.review_card(ship["card"], PR, "h1", 2, again=True)
    assert state_of(ship["card"]) == "finished" and review_due(ship["card"]) == {"head": "h1", "cycle": 2}
    assert listed(ship["card"]) == ["h1"]  # the request sent back at h1 does not cover the second review


def test_the_old_request_ends_though_the_new_review_is_not_recorded(ship, tmp_path, monkeypatch):
    """#408: nobody can tap a merge of h1 while the pull request is at h2, and the saved move records the review later."""
    finished_run(ship)
    req = recommend(ship, tmp_path)
    ship["gh"].prs[PR]["headRefOid"] = "h2"
    fails_once(monkeypatch, "keep")
    assert inbox.stale(req).startswith("Not shown: stale: PR moved")
    assert decisions.load(req["id"])["status"] == "stale" and review_due(ship["card"]) is None
    states.settle(ship["card"])  # the next flush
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


def test_a_push_after_the_check_keeps_its_own_review(ship, tmp_path, monkeypatch):
    """recommend checked the head at h1; h2 was pushed and its review became due before recommend ended the others."""
    outside_push(ship, tmp_path)  # h1 recommended, h2 pushed: the review of h2 is due
    monkeypatch.setattr(decisions, "view", lambda url, fields, **k: {"headRefOid": "h2"})
    decisions.superseded(ship["card"], "h1", PR)
    assert listed(ship["card"]) == ["h2"]
    decisions.superseded(ship["card"], "h2", PR)
    assert listed(ship["card"]) == ["h2"] and review_due(ship["card"]) == {"head": "h2", "cycle": None}


# -- a revision whose new commit has a review due already (#409) ------------------------------------------------------

def due(card):
    """The send-back reached the agent, as the real send records it: a revision is due."""
    progress.activity(card).mkdir(parents=True, exist_ok=True)
    progress.touch(card, "revision")
    time.sleep(0.02)  # the next file time must be later
    assert sendback.state(progress.mtimes(card)) is not None


def test_a_revision_ends_at_a_review_that_is_due_already(revised, monkeypatch):
    stored.put(CARD, "revising")
    review_is_due(CARD, "abc")
    due(CARD)
    told(monkeypatch, "stop")
    assert sendback.state(progress.mtimes(CARD)) is None


def test_a_repeated_stop_does_not_move_the_review_time(revised, monkeypatch):
    due(CARD)
    told(monkeypatch, "stop")
    since = progress.mtimes(CARD)["review"]
    time.sleep(0.02)
    told(monkeypatch, "stop")
    assert progress.mtimes(CARD)["review"] == since


def stalled_and_asked(p, tmp_path, monkeypatch):
    """Stored asking: the nudge did not reach the agent, so the human was asked. Returns the branch's head, in a list."""
    import muster.publish as publish

    sent_back_run(p, tmp_path)
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
    stop_hook(p, monkeypatch)
    heads = ["h1"]
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    monkeypatch.setattr(adhoc, "branch_heads", lambda run: (["git"], heads[0], heads[0]))
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text, **_: "Not sent: the agent's session is gone")
    p["world"].agents[run(p)["pane"]]["agent_status"] = "idle"
    for _ in range(3):  # the clock, the nudge, the question
        adhoc.revised(run(p))
    assert state_of(p["card"]) == states.stored(p["card"])["name"] == "asking"
    return heads


@pytest.mark.parametrize("posted", [True, False], ids=["review-due", "review-new"])
def test_a_stalled_revision_that_asks_ends_at_its_new_commit(ship, tmp_path, monkeypatch, posted):
    heads = stalled_and_asked(ship, tmp_path, monkeypatch)
    if posted:
        review_is_due(ship["card"])
    heads[0] = "h2"
    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None, None))
    adhoc.revised(run(ship))
    assert state_of(ship["card"]) == states.stored(ship["card"])["name"] == "finished"
    assert decisions.wait(ship["card"]) is None
    assert sendback.state(progress.mtimes(ship["card"])) is None and listed(ship["card"]) == ["h2"]


def test_a_stalled_question_that_does_not_close_is_tried_again(ship, tmp_path, monkeypatch):
    """The run's lock is busy when the question is closed: rereview says why and raises nothing, and the next flush ends
    the revision."""
    heads = stalled_and_asked(ship, tmp_path, monkeypatch)
    heads[0] = "h2"
    ship["verify"] += [({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None, None)] * 2
    real, raised = states.move, []

    def busy_once(card, *a, **k):
        if not raised:
            raised.append(card)
            raise launcher.LaunchFailure("busy", "another launch or recover of this card is running")
        return real(card, *a, **k)
    monkeypatch.setattr(states, "move", busy_once)
    card, code, why = decisions.rereview(ship["card"], run(ship))
    assert raised == [ship["card"]]
    assert card is None and code == "busy"
    assert states.stored(ship["card"])["name"] == "asking" and listed(ship["card"]) == []
    states.settle(ship["card"])  # the next flush: a saved move first, then the look at the revision
    adhoc.revised(run(ship))
    assert states.stored(ship["card"])["name"] == "finished" and listed(ship["card"]) == ["h2"]
    assert decisions.wait(ship["card"]) is None


# -- the advice follows the checks (#437) ------------------------------------------------------------------------------

def recommended_then(p, tmp_path, change):
    """Recommended for merge, then `change` happens on GitHub and muster reads the checks. The request's id."""
    finished_run(p)
    req = recommend(p, tmp_path)
    change(p)
    runs.flush()
    inbox.sweep()  # reads the checks, as each flush of a standalone muster does
    return req["id"]


def cancelled_checks(p, tmp_path):
    from tests.test_github_walk import checks_cancelled  # lazy: that module imports test_state_walk

    return recommended_then(p, tmp_path, checks_cancelled)


def shown(card):
    """(the run's status line, its request as `muster status` prints it)."""
    got = states.check(card, time.time(), None, confirm=False)
    waits = progress.needs(decisions.open_requests()).get(card, [])
    [req] = inbox.requests()
    return progress.state(card, time.time(), waits, False, got=got)[1], req


def test_a_failed_check_takes_the_advice_to_merge_back(ship, tmp_path):
    rid = cancelled_checks(ship, tmp_path)
    line, req = shown(ship["card"])
    assert line.endswith(" · reviewed: don't merge yet · the check `ci` did not pass")
    assert req["recommended"] is None and req["actions"][0] == "merge"  # no main button, and the human can still merge
    text = req["questions"][0]["text"]
    assert ("**Don't merge it yet:** the check `ci` did not pass. Coordinator recommended merging it before that."
            in text.splitlines()) and "recommends merging" not in text
    saved = decisions.load(rid)
    assert saved["recommended"] == "merge" and "**Coordinator recommends merging it.**" in saved["questions"][0]["text"]
    assert decisions.advised_by(saved) == "Coordinator"


def test_the_advice_to_merge_comes_back_when_the_checks_pass(ship, tmp_path):
    rid = cancelled_checks(ship, tmp_path)
    saved = json.loads(decisions.checks_path(decisions.load(rid)).read_text())
    for result, verdict in (("passed", "green"), ("running", "wait")):
        core.save_json(decisions.checks_path(decisions.load(rid)),
                       {**saved, "result": result, "verdict": verdict, "failed": None})
        line, req = shown(ship["card"])
        assert "reviewed: merge" in line and req["recommended"] == "merge"
        assert "**Coordinator recommends merging it.**" in req["questions"][0]["text"]


@pytest.mark.parametrize("merge_state", ["BEHIND", "DIRTY", "BLOCKED", "UNKNOWN"])
def test_a_merge_state_its_tap_refuses_takes_the_button_and_says_why(ship, tmp_path, merge_state):
    """GitHub holds the merge, but no check failed: the line may say so. A state the Merge tap refuses (BEHIND, DIRTY,
    BLOCKED) leaves no recommended button and the text says why; UNKNOWN keeps the advice."""
    rid = recommended_then(ship, tmp_path, lambda p: p["gh"].prs[PR].update(mergeStateStatus=merge_state))
    said = {"BEHIND": "GitHub's merge state is BEHIND", "DIRTY": "GitHub's merge state is DIRTY"}.get(merge_state, "running")
    assert decisions.checks_of(decisions.load(rid))["result"] == said
    line, req = shown(ship["card"])
    why = {"BEHIND": "it is behind main", "DIRTY": "it conflicts with main", "BLOCKED": "GitHub blocks the merge: a required check or review is missing"}.get(merge_state)
    text = req["questions"][0]["text"]
    if why:
        assert line == f"🟡 Your decision: PR #1 cannot merge yet: {why}"
        assert req["recommended"] is None and text.startswith(f"**Not ready to merge:** {why}.\n\n")
        assert req["unready"] == {"label": req["choices"][0][0], "why": why, "stuck": True}
    else:
        assert "reviewed: merge · " in line
        assert req["recommended"] == "merge" and not text.startswith("**Not ready")
    assert "**Coordinator recommends merging it.**" in text


def test_other_advice_is_shown_as_saved_whatever_the_checks_say(ship, tmp_path):
    finished_run(ship)
    req = recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    core.save_json(decisions.checks_path(req), {"head": "h1", "result": "the check ci did not pass", "verdict": "no",
                                                "failed": "ci", "at": time.time()})
    assert decisions.advised(decisions.load(req["id"])) == decisions.load(req["id"])
    line, req = shown(ship["card"])
    assert "reviewed: send-back · the check `ci` did not pass" in line and req["recommended"] == "send-back"
