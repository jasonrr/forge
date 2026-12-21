"""revision retry: a revision after a send-back whose own stop made no review due is re-reviewed by a later flush
(issue 149; docs/decisions/2026-11-30-fewer-stops.md, change 4)."""

import time

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.progress as progress
import muster.runs as runs
import muster.states as states
from tests import stored
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import (  # noqa: F401 - machine, revised, run1: fixtures
    CARD,
    PR,
    fire,
    machine,
    review_due,
    revised,
    run1,
    sent_back,
)


def closed_then_flushed(machine):
    runs.flush()  # nothing is queued: this flush marks the finished run closed
    assert runs.load(CARD)["closed"] is True
    runs.flush()


def test_a_flush_re_reviews_a_revision_no_event_reported(revised):
    revised["agent"] = "idle"
    closed_then_flushed(revised)
    assert review_due() == {"head": "abc", "cycle": None}
    since = progress.mtimes(CARD)["review"]
    runs.flush()
    assert review_due() == {"head": "abc", "cycle": None} and progress.mtimes(CARD)["review"] == since  # one review


def test_a_gone_agent_counts_as_a_turn_that_ended(revised):
    revised["agent"] = None
    closed_then_flushed(revised)
    assert review_due() == {"head": "abc", "cycle": None}


def test_an_agent_still_at_work_is_left_to_its_own_stop(revised):
    closed_then_flushed(revised)  # the run's agent is working
    assert review_due() is None and stored.waits(CARD) == []


def test_no_new_commit_reads_neither_the_board_nor_the_pull_request_before_the_idle_clock_ends(revised):
    revised["agent"], revised["head"] = "idle", "old"  # the head that was sent back
    closed_then_flushed(revised)
    before = len(revised["calls"])
    runs.flush()
    assert [c for c in revised["calls"][before:] if c[0] not in ("git", "herdr")] == [] and review_due() is None and stored.waits(CARD) == []


def test_a_run_never_sent_back_is_not_looked_at(machine, run1):
    machine["prs"], machine["agent"] = [PR], "idle"
    stored.put(CARD, "finished")
    closed_then_flushed(machine)
    before = len(machine["calls"])
    runs.flush()
    assert machine["calls"][before:] == [] and review_due() is None and stored.waits(CARD) == []


def test_a_coders_revision_that_fails_its_end_check_logs_why(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)  # the run is finished now
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    monkeypatch.setattr(adhoc, "finish", lambda run: (None, f"the newest commits are not pushed to {PR['url']}"))
    flush_stop(monkeypatch)
    assert (f"{CARD} stop: the revision is not published and verified yet: the newest commits are not pushed to "
            f"{PR['url']}") in said


def test_a_coder_blocked_on_a_revision_opens_a_wait_with_its_reason(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)  # the run is finished now
    (coder["tree"] / "BLOCKED.md").write_text("# Blocked: I cannot edit the pull request body\nMore.\n")
    flush_stop(monkeypatch)
    assert stored.waits(CARD) == ["open"] and states.blocked(CARD) is None
    assert decisions.wait(CARD)["detail"] == "The coder is blocked: # Blocked: I cannot edit the pull request body."
    flush_stop(monkeypatch)  # a later turn end with the note still there opens no second wait
    assert stored.waits(CARD) == ["open"]


def blocked_revision(machine, coder, monkeypatch, **more):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)  # the run is finished now
    sent_back(CARD, "old")
    core.save_json(coder["dir"] / "run.json", {**runs.load(CARD), **more})  # a pipeline's own stop is the flush's
    (coder["tree"] / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert stored.waits(CARD) == ["open"]


def test_a_block_cleared_with_no_prompt_closes_its_wait(machine, coder, monkeypatch):
    blocked_revision(machine, coder, monkeypatch)
    (coder["tree"] / "BLOCKED.md").unlink()  # the human fixed it outside the pane
    flush_stop(monkeypatch)
    assert stored.waits(CARD) == ["done"]


def test_a_finished_pipelines_prompt_closes_the_blocked_notes_wait(machine, coder, monkeypatch):
    blocked_revision(machine, coder, monkeypatch, pipeline="bug")
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")
    runs.drain(CARD)
    assert stored.waits(CARD) == ["done"]


def test_a_turn_end_does_not_close_a_questions_wait(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)  # the run is finished now
    fire(monkeypatch, "notification", message="Which table?")
    flush_stop(monkeypatch)
    assert stored.waits(CARD) == ["open"]


def test_a_secret_in_the_blocked_note_is_redacted(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)
    token = "ghp_" + "a" * 36
    (coder["tree"] / "BLOCKED.md").write_text(f"push refused with {token}\n")
    flush_stop(monkeypatch)
    assert token not in decisions.wait(CARD)["detail"]


def test_once_a_request_carries_the_head_a_flush_shares_the_pull_request_read(revised):
    revised["agent"] = "idle"
    closed_then_flushed(revised)  # the review is due
    decisions.create("build", CARD, head="abc")  # the coordinator's recommendation on the revision
    stored.put(CARD, "recommended")
    before = len(revised["calls"])
    runs.flush()
    assert [c[:3] for c in revised["calls"][before:] if c[0] != "git"] == [["gh", "pr", "list"]]
    assert review_due() == {"head": "abc", "cycle": None}


def test_a_re_review_that_is_refused_logs_why(revised, monkeypatch):
    revised["agent"] = "idle"
    closed_then_flushed(revised)  # the run is closed
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, prs=None: (None, "wait", "the pull request is not ready"))
    runs.flush()
    assert f"{CARD} revised: no re-review yet: the pull request is not ready" in said


@pytest.mark.parametrize("code, why, clock", [("busy", "Other words", 0), ("wait", decisions.BUSY_RUN + ": x", 1)])
def test_a_busy_re_review_leaves_the_idle_clock_alone(revised, monkeypatch, code, why, clock):
    revised["agent"] = "idle"
    stalls = []
    monkeypatch.setattr(adhoc, "stall", lambda *a: stalls.append(a))
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, prs=None: (None, code, why))
    closed_then_flushed(revised)
    stalls.clear()
    runs.flush()
    assert len(stalls) == clock


def stopped(machine, monkeypatch, typed):
    """The agent of a sent-back run is idle with no new commit, and each flush is past the idle clock."""
    machine["agent"], machine["head"] = "idle", "old"
    machine["prs"] = [{**PR, "headRefOid": "old"}]
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    monkeypatch.setattr(decisions, "give_prompt", lambda rid, run, text, **_: None if text in typed else typed.append(text))


def wait_instead(monkeypatch):
    """A revision that cannot end at the head sent back (no review of it becomes due): the human is asked."""
    real = decisions.rereview
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, again=False, prs=None: real(card, run, prs=prs))


def test_a_stopped_revision_is_prompted_once_then_ends_with_a_review_of_the_same_head(revised, monkeypatch):
    """Issue 167: the run is done, so the first build's idle page never came. Nudged once and stopped again with no
    new commit, the agent judged nothing needs to change: the coordinator reviews the head sent back once more."""
    typed = []
    stopped(revised, monkeypatch, typed)
    closed_then_flushed(revised)  # starts the clock
    assert typed == []
    runs.flush()
    assert len(typed) == 1 and "no new commits" in typed[0] and review_due() is None
    revised["agent_seq"] = 2  # it worked, and stopped again
    runs.flush()
    runs.flush()
    again = {"head": "old", "cycle": 2}  # the cycle: the first review's request does not cover it
    assert len(typed) == 1 and review_due() == again and decisions.wait(CARD) is None
    runs.flush()
    revised["agent_seq"] = 3
    runs.flush()
    runs.flush()
    assert len(typed) == 1 and review_due() == again and stored.waits(CARD) == []


def test_a_stop_before_the_idle_clock_ends_prompts_and_pages_no_one(revised, monkeypatch):
    typed = []
    stopped(revised, monkeypatch, typed)
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 600)
    closed_then_flushed(revised)
    runs.flush()
    assert typed == [] and review_due() is None and stored.waits(CARD) == []


def test_a_merged_run_is_neither_prompted_nor_paged(revised, monkeypatch):
    typed = []
    stopped(revised, monkeypatch, typed)
    revised["prs"] = [{**PR, "state": "MERGED", "closedAt": "2026-12-01T00:00:00Z"}]
    closed_then_flushed(revised)
    for _ in range(4):
        runs.flush()
    assert typed == [] and review_due() is None and stored.waits(CARD) == []


def test_a_stopped_coders_prompt_says_why_its_revision_was_not_published(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)  # the run is finished now
    typed = []
    stopped(machine, monkeypatch, typed)
    rid = decisions.create("feedback", CARD, head="old")["id"]
    decisions.transition(rid, ("open",), "done", **decisions.ended_as("delivered"))
    monkeypatch.setattr(adhoc, "finish", lambda run: (None, "the verify command failed: 1 failed"))
    closed_then_flushed(machine)
    runs.flush()
    assert len(typed) == 1 and "the verify command failed: 1 failed" in typed[0]
    runs.flush()
    assert "the verify command failed: 1 failed" in decisions.wait(CARD)["detail"]


def ended(machine, state, at):
    machine["prs"] = [{**PR, "state": state, "closedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))}]


def test_the_end_of_the_pull_request_closes_the_open_wait(machine, coder, monkeypatch):
    """Issue 170: the human merged or closed it and typed nothing."""
    for n, state in enumerate(("MERGED", "CLOSED"), 1):
        machine["prs"] = [PR]
        flush_stop(monkeypatch)
        (coder["tree"] / "BLOCKED.md").write_text("I am stuck\n")
        flush_stop(monkeypatch)
        runs.flush()
        assert decisions.wait(CARD)  # its pull request is open
        ended(machine, state, time.time() + 5)
        runs.flush()
        assert stored.waits(CARD) == ["done"] * n
        fire(monkeypatch, "session-end", reason="logout")  # the note is still there, and no agent can answer
        runs.drain(CARD)
        assert decisions.wait(CARD) is None
        (coder["tree"] / "BLOCKED.md").unlink()


def test_a_question_asked_after_the_merge_keeps_its_wait(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)
    fire(monkeypatch, "notification", message="Which table?")
    runs.drain(CARD)
    ended(machine, "MERGED", time.time() - 60)
    runs.flush()
    assert stored.waits(CARD) == ["open"]


def test_github_down_does_not_hold_up_a_run_with_an_open_wait(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)
    fire(monkeypatch, "notification", message="Which table?")
    runs.drain(CARD)
    fire(monkeypatch, "prompt")
    machine["gh_fail"] = 5
    runs.flush()
    assert stored.waits(CARD) == ["done"]


def test_a_finished_revision_closes_its_stalled_wait_with_no_prompt(revised, monkeypatch):
    for n, by in enumerate(("stop", "flush")):
        typed = []
        stopped(revised, monkeypatch, typed)
        wait_instead(monkeypatch)
        sent_back(CARD, revised["head"])
        closed_then_flushed(revised)
        for _ in range(3):
            runs.flush()
        wait = decisions.wait(CARD)["id"]
        revised["head"] = f"new{n}"
        revised["prs"] = [{**PR, "headRefOid": f"new{n}"}]
        flush_stop(monkeypatch) if by == "stop" else runs.flush()
        assert decisions.load(wait)["status"] == "done" and decisions.wait(CARD) is None, by


def test_a_secret_in_the_reason_is_redacted_on_the_card(revised, monkeypatch):
    token = "ghp_" + "a" * 36
    stopped(revised, monkeypatch, [])
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, again=False, prs=None: (None, "wait", f"refused with {token}"))
    closed_then_flushed(revised)
    for _ in range(3):
        runs.flush()
    assert token not in decisions.wait(CARD)["detail"] and "refused with" in decisions.wait(CARD)["detail"]


@pytest.mark.parametrize("code, why, asked", [("busy", "Other words", False), ("wait", decisions.BUSY_RUN + ": x", True)])
def test_a_stalled_revision_asks_by_the_code_not_the_words(revised, monkeypatch, code, why, asked):
    stopped(revised, monkeypatch, [])
    monkeypatch.setattr(decisions, "rereview", lambda card, run=None, again=False, prs=None: (None, code, why))
    closed_then_flushed(revised)
    for _ in range(3):
        runs.flush()
    assert (decisions.wait(CARD) is not None) == asked


def test_a_merge_does_not_close_an_unfinished_runs_question(machine, run1, monkeypatch):
    machine["agent"] = "working"
    fire(monkeypatch, "notification", message="Drop the old table too?")
    ended(machine, "MERGED", time.time() + 5)
    runs.flush()
    assert stored.waits(CARD) == ["open"]


def test_a_re_review_leaves_a_blocked_notes_wait_open(machine, coder, monkeypatch):
    blocked_revision(machine, coder, monkeypatch)
    machine["agent"] = "idle"
    closed_then_flushed(machine)
    assert stored.waits(CARD) == ["open"] and review_due() is not None


def test_a_reopened_pull_requests_stopped_revision_is_asked_about_again(revised, monkeypatch):
    typed = []
    stopped(revised, monkeypatch, typed)
    wait_instead(monkeypatch)
    closed_then_flushed(revised)
    for _ in range(3):
        runs.flush()
    assert stored.waits(CARD) == ["open"]
    ended(revised, "CLOSED", time.time() + 5)
    for _ in range(4):
        runs.flush()
    assert len(typed) == 1 and stored.waits(CARD) == ["done"]
    revised["prs"] = [{**PR, "headRefOid": "old"}]
    for _ in range(4):
        runs.flush()
    assert len(typed) == 1 and stored.waits(CARD) == ["done", "open"]
