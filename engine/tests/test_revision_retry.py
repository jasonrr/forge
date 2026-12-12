"""revision retry: a revision after a send-back whose own stop made no review card is re-reviewed by a later flush
(issue 149; docs/decisions/2026-11-30-fewer-stops.md, change 4)."""

import time

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.runs as runs
import muster.states as states
from tests import stored
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import (  # noqa: F401 - board, revised, run1: fixtures
    CARD,
    PR,
    block_text,
    board,
    board_database,
    calls,
    fire,
    review_cards,
    revised,
    run1,
    sent_back,
)


def closed_then_flushed(board):
    runs.flush()  # nothing is queued: this flush marks the finished run closed
    assert runs.load(CARD)["closed"] is True
    runs.flush()


def test_a_flush_re_reviews_a_revision_no_event_reported(revised):
    revised["agent"] = "idle"
    closed_then_flushed(revised)
    assert review_cards(revised) == {"t_wait1": "done"}
    create = calls(revised, "create")[0]
    assert create[create.index("--idempotency-key") + 1] == f"review:{CARD}:abc"
    runs.flush()
    assert review_cards(revised) == {"t_wait1": "done"} and len(calls(revised, "complete")) == 1  # one card, one notice


def test_a_gone_agent_counts_as_a_turn_that_ended(revised):
    revised["agent"] = None
    closed_then_flushed(revised)
    assert review_cards(revised) == {"t_wait1": "done"}


def test_an_agent_still_at_work_is_left_to_its_own_stop(revised):
    closed_then_flushed(revised)  # the board's agent is working
    assert review_cards(revised) == {}


def test_no_new_commit_reads_neither_the_board_nor_the_pull_request_before_the_idle_clock_ends(revised, monkeypatch):
    board_database(revised, monkeypatch)
    revised["agent"], revised["head"] = "idle", "old"  # the head that was sent back
    closed_then_flushed(revised)
    before = len(revised["calls"])
    runs.flush()
    assert [c for c in revised["calls"][before:] if c[0] not in ("git", "herdr")] == [] and review_cards(revised) == {}


def test_a_run_never_sent_back_is_not_looked_at(board, run1, monkeypatch):
    board_database(board, monkeypatch)
    board["cards"][CARD], board["prs"], board["agent"] = "done", [PR], "idle"
    stored.put(CARD, "finished")
    closed_then_flushed(board)
    before = len(board["calls"])
    runs.flush()
    assert board["calls"][before:] == [] and review_cards(board) == {}


def test_a_coders_revision_that_fails_its_end_check_logs_why(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the run card is done now
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    monkeypatch.setattr(adhoc, "finish", lambda run: (None, f"the newest commits are not pushed to {PR['url']}"))
    flush_stop(monkeypatch)
    assert (f"{CARD} stop: the revision is not published and verified yet: the newest commits are not pushed to "
            f"{PR['url']}") in said


def test_a_coder_blocked_on_a_revision_opens_a_wait_card_with_its_reason(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the run card is done now
    (coder["tree"] / "BLOCKED.md").write_text("# Blocked: I cannot edit the pull request body\nMore.\n")
    flush_stop(monkeypatch)
    assert review_cards(board) == {"t_wait1": "blocked"} and board["cards"][CARD] == "done"
    assert block_text(board, "t_wait1") == "The coder is blocked: # Blocked: I cannot edit the pull request body."
    flush_stop(monkeypatch)  # a later turn end with the note still there opens no second card
    assert review_cards(board) == {"t_wait1": "blocked"}


def blocked_revision(board, coder, monkeypatch, **more):
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the run card is done now
    core.save_json(coder["dir"] / "run.json", {**runs.load(CARD), **more})  # a pipeline's own stop is the flush's
    (coder["tree"] / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert review_cards(board) == {"t_wait1": "blocked"}


def test_a_block_cleared_with_no_prompt_closes_its_wait_card(board, coder, monkeypatch):
    blocked_revision(board, coder, monkeypatch)
    (coder["tree"] / "BLOCKED.md").unlink()  # the human fixed it outside the pane
    flush_stop(monkeypatch)
    assert review_cards(board)["t_wait1"] == "archived" and runs.wait_card(coder["dir"]) is None


def test_a_finished_pipelines_prompt_closes_the_blocked_notes_wait_card(board, coder, monkeypatch):
    blocked_revision(board, coder, monkeypatch, pipeline="bug")
    fire(monkeypatch, "prompt")
    runs.drain(CARD)
    assert review_cards(board)["t_wait1"] == "archived" and runs.wait_card(coder["dir"]) is None


def test_a_turn_end_does_not_close_a_questions_wait_card(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the run card is done now
    fire(monkeypatch, "notification", message="Which table?")
    flush_stop(monkeypatch)
    assert review_cards(board)["t_wait1"] == "blocked"


def test_a_secret_in_the_blocked_note_is_redacted(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)
    token = "ghp_" + "a" * 36
    (coder["tree"] / "BLOCKED.md").write_text(f"push refused with {token}\n")
    flush_stop(monkeypatch)
    assert token not in block_text(board, "t_wait1")


def test_once_a_request_carries_the_head_a_flush_reads_neither_the_board_nor_the_pull_request(revised, monkeypatch):
    board_database(revised, monkeypatch)
    revised["agent"] = "idle"
    closed_then_flushed(revised)  # the review card is made
    decisions.create("build", CARD, head="abc")  # the coordinator's recommendation on the revision
    monkeypatch.setattr(states, "settle", lambda card, cards: None)  # that request is made by hand: stored and read differ
    before = len(revised["calls"])
    runs.flush()
    assert [c for c in revised["calls"][before:] if c[0] != "git"] == [] and review_cards(revised) == {"t_wait1": "done"}


def test_a_re_review_that_is_refused_logs_why(revised, monkeypatch):
    revised["agent"] = "idle"
    closed_then_flushed(revised)  # the run is closed
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None: (None, "the pull request is not ready"))
    runs.flush()
    assert f"{CARD} revised: no re-review yet: the pull request is not ready" in said


def stopped(board, monkeypatch, typed):
    """The agent of a sent-back run is idle with no new commit, and each flush is past the idle clock."""
    board["agent"], board["head"], board["cursor"] = "idle", "old", 99  # 99: the gateway acked everything
    board["prs"] = [{**PR, "headRefOid": "old"}]
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: None if text in typed else typed.append(text))


def wait_instead(monkeypatch):
    """A revision that cannot end at the head sent back (the review card for it is not made): the human is asked."""
    real = decisions.rereview
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, again=False: real(card, run))


def test_a_stopped_revision_is_prompted_once_then_ends_with_a_review_card_for_the_same_head(revised, monkeypatch):
    """Issue 167: the run card is done, so the first build's idle page never came. Nudged once and stopped again with no
    new commit, the agent judged nothing needs to change: the coordinator reviews the head sent back once more."""
    typed = []
    stopped(revised, monkeypatch, typed)
    closed_then_flushed(revised)  # starts the clock
    assert typed == []
    runs.flush()
    assert len(typed) == 1 and "no new commits" in typed[0] and review_cards(revised) == {}
    revised["agent_seq"] = 2  # it worked, and stopped again
    runs.flush()
    runs.flush()
    assert len(typed) == 1 and review_cards(revised) == {"t_wait1": "done"} and runs.wait_card(runs.run_dir(CARD)) is None
    create = calls(revised, "create")[0]
    assert create[create.index("--idempotency-key") + 1] == f"review:{CARD}:old:2"  # the cycle: the first review's key
    runs.flush()
    revised["agent_seq"] = 3
    runs.flush()
    runs.flush()
    assert len(typed) == 1 and review_cards(revised) == {"t_wait1": "done"}  # one card


def test_a_stop_before_the_idle_clock_ends_prompts_and_pages_no_one(revised, monkeypatch):
    typed = []
    stopped(revised, monkeypatch, typed)
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 600)
    closed_then_flushed(revised)
    runs.flush()
    assert typed == [] and review_cards(revised) == {}


def test_a_merged_run_is_neither_prompted_nor_paged(revised, monkeypatch):
    typed = []
    stopped(revised, monkeypatch, typed)
    revised["prs"] = [{**PR, "state": "MERGED", "closedAt": "2026-12-01T00:00:00Z"}]
    closed_then_flushed(revised)
    for _ in range(4):
        runs.flush()
    assert typed == [] and review_cards(revised) == {}


def test_a_stopped_coders_prompt_says_why_its_revision_was_not_published(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the run card is done now
    typed = []
    stopped(board, monkeypatch, typed)
    rid = decisions.create("feedback", CARD, head="old")["id"]
    decisions.transition(rid, ("open",), "done", outcome=decisions.DELIVERED)
    monkeypatch.setattr(adhoc, "finish", lambda run: (None, "the verify command failed: 1 failed"))
    closed_then_flushed(board)
    runs.flush()
    assert len(typed) == 1 and "the verify command failed: 1 failed" in typed[0]
    runs.flush()
    assert "the verify command failed: 1 failed" in block_text(board, "t_wait1")


def ended(board, state, at):
    board["prs"] = [{**PR, "state": state, "closedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))}]


def test_the_end_of_the_pull_request_closes_the_open_wait_card(board, coder, monkeypatch):
    """Issue 170: the human merged or closed it and typed nothing, also after the run card was archived."""
    for n, (state, run_card) in enumerate([("MERGED", "done"), ("CLOSED", "done"), ("MERGED", "archived")], 1):
        board["cards"][CARD] = "ready"
        board["prs"] = [PR]
        flush_stop(monkeypatch)
        (coder["tree"] / "BLOCKED.md").write_text("I am stuck\n")
        flush_stop(monkeypatch)
        runs.flush()
        assert board["cards"][f"t_wait{n}"] == "blocked"  # its pull request is open
        board["cards"][CARD] = run_card
        ended(board, state, time.time() + 5)
        runs.flush()
        assert board["cards"][f"t_wait{n}"] == "archived" and runs.wait_card(coder["dir"]) is None
        if run_card == "done":
            fire(monkeypatch, "session-end", reason="logout")  # the note is still there, and no agent can answer
            runs.drain(CARD)
            assert runs.wait_card(coder["dir"]) is None
        (coder["tree"] / "BLOCKED.md").unlink()


def test_a_question_asked_after_the_merge_keeps_its_wait_card(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)
    fire(monkeypatch, "notification", message="Which table?")
    runs.drain(CARD)
    ended(board, "MERGED", time.time() - 60)
    runs.flush()
    assert board["cards"]["t_wait1"] == "blocked"


def test_github_down_does_not_hold_up_a_run_with_an_open_wait(board, coder, monkeypatch):
    board["prs"] = [PR]
    flush_stop(monkeypatch)
    fire(monkeypatch, "notification", message="Which table?")
    runs.drain(CARD)
    fire(monkeypatch, "prompt")
    board["gh_fail"] = 5
    runs.flush()
    assert board["cards"]["t_wait1"] == "archived"


def test_a_finished_revision_closes_its_stalled_wait_card_with_no_prompt(revised, monkeypatch):
    for n, by in enumerate(("stop", "flush")):
        typed = []
        stopped(revised, monkeypatch, typed)
        wait_instead(monkeypatch)
        sent_back(CARD, revised["head"])
        closed_then_flushed(revised)
        for _ in range(3):
            runs.flush()
        wait = runs.wait_card(runs.run_dir(CARD))
        assert revised["cards"][wait] == "blocked"
        revised["head"] = f"new{n}"
        revised["prs"] = [{**PR, "headRefOid": f"new{n}"}]
        flush_stop(monkeypatch) if by == "stop" else runs.flush()
        assert revised["cards"][wait] == "archived", by


def test_a_secret_in_the_reason_is_redacted_on_the_card(revised, monkeypatch):
    token = "ghp_" + "a" * 36
    stopped(revised, monkeypatch, [])
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, again=False: (None, f"refused with {token}"))
    closed_then_flushed(revised)
    for _ in range(3):
        runs.flush()
    assert token not in block_text(revised, "t_wait1") and "refused with" in block_text(revised, "t_wait1")


def test_a_merge_does_not_close_an_unfinished_runs_question(board, run1, monkeypatch):
    board["agent"] = "working"
    fire(monkeypatch, "notification", message="Drop the old table too?")
    ended(board, "MERGED", time.time() + 5)
    runs.flush()
    assert board["cards"]["t_wait1"] == "blocked"


def test_a_re_review_leaves_a_blocked_notes_wait_card_open(board, coder, monkeypatch):
    blocked_revision(board, coder, monkeypatch)
    sent_back(CARD, "old")
    board["agent"], board["cursor"] = "idle", 99
    closed_then_flushed(board)
    assert board["cards"]["t_wait1"] == "blocked" and review_cards(board)["t_wait2"] == "done"


def test_a_reopened_pull_requests_stopped_revision_is_asked_about_again(revised, monkeypatch):
    typed = []
    stopped(revised, monkeypatch, typed)
    wait_instead(monkeypatch)
    closed_then_flushed(revised)
    for _ in range(3):
        runs.flush()
    assert revised["cards"]["t_wait1"] == "blocked"
    ended(revised, "CLOSED", time.time() + 5)
    for _ in range(4):
        runs.flush()
    assert len(typed) == 1 and review_cards(revised) == {"t_wait1": "archived"}
    revised["prs"] = [{**PR, "headRefOid": "old"}]
    for _ in range(4):
        runs.flush()
    assert len(typed) == 1 and review_cards(revised) == {"t_wait1": "archived", "t_wait2": "blocked"}
