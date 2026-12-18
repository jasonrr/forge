"""pipeline recheck: the first review of a task sweeps its whole diff; a review after a fix round confirms the
earlier findings on the fix's diff (docs/decisions/2026-11-30-fewer-stops.md, change 1)."""

from muster import pipeline, publish
from tests import steps
from tests.test_pipeline_loop import (
    brief,
    findings,
    pipe,  # noqa: F401 - fixture
    settle,
    state,
    to_review,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

TASK = {"n": 1, "title": "T", "text": "## Task 1\n**T**\n\nDo it."}
FIX = {"base": "abc1234", "feedback": "> p2 confirmed a.py:1: wrong Scenario: it breaks"}


def test_a_recheck_brief_names_the_fix_diff_the_findings_and_the_p1_rule():
    text = pipeline.recheck_brief(TASK, FIX, "/s/findings.json", "- correctness: attack")
    assert text.startswith("Review only the change `git diff abc1234..HEAD` against the task below. "
                           "Write your findings to `/s/findings.json`.")
    assert pipeline.CONFIRM in text and pipeline.RECHECK_RULE in text
    assert text.index("## Lenses") < text.index(pipeline.CONFIRM) < text.index(pipeline.DATA_NOTE)
    assert text.index(pipeline.DATA_NOTE) < text.index(FIX["feedback"]) < text.index("Do it.")


def test_a_recheck_brief_carries_the_humans_ruling_above_the_findings():
    text = pipeline.recheck_brief(TASK, FIX, "/s/f.json", "- l: c", "No cache here.")
    assert text.index("## A ruling from the human") < text.index("No cache here.") < text.index(pipeline.CONFIRM)


def fixed(p, *severities):
    """The reviewer reports these, a coder fixes them and its check passes: the next review has started."""
    findings(p, *severities)
    settle(p)
    assert state(p)["step"] == "coder"
    settle(p)
    assert state(p)["step"] == "review"


def test_the_first_review_sweeps_the_whole_task(pipe):
    to_review(pipe)
    text = brief(pipe)
    assert "git diff base0..HEAD" in text and pipeline.CONFIRM not in text and "Write part one." in text


def test_a_review_after_a_fix_round_confirms_the_findings_on_the_fix_diff(pipe):
    to_review(pipe)  # the task's commit is sha1
    fixed(pipe, "p2", "p3")
    task = state(pipe)["tasks"][0]
    assert task["fix"] == {"base": "sha1", "feedback": "> 1. p2 real a.py:0: finding p2 Scenario: it breaks"}
    text = brief(pipe)
    assert "git diff sha1..HEAD" in text and "git diff base0..HEAD" not in text
    assert pipeline.CONFIRM in text and "> 1. p2 real a.py:0: finding p2" in text and "finding p3" not in text
    assert "Write part one." in text  # the task the findings are about


def test_each_later_round_starts_from_the_commit_the_last_review_read(pipe):
    to_review(pipe)
    fixed(pipe, "p2")  # reviewed at sha1, fixed in sha2
    fixed(pipe, "p1")  # reviewed at sha2, fixed in sha3
    assert state(pipe)["tasks"][0]["fix"]["base"] == "sha2"
    assert "git diff sha2..HEAD" in brief(pipe) and "> 1. p1 real a.py:0: finding p1" in brief(pipe)


def test_a_failed_check_between_two_reviews_keeps_the_findings_to_confirm(pipe):
    to_review(pipe)
    findings(pipe, "p2")
    settle(pipe)  # back to a coder
    pipe["fail"] = "FAILED tests/test_1.py"
    settle(pipe)  # its check fails: another coder, told of the check
    assert state(pipe)["step"] == "coder" and "The check" in brief(pipe)
    pipe["fail"] = None
    settle(pipe)
    assert state(pipe)["step"] == "review"
    assert "git diff sha1..HEAD" in brief(pipe) and "> 1. p2 real a.py:0: finding p2" in brief(pipe)


def test_a_check_that_failed_before_any_review_still_gets_a_full_sweep(pipe):
    pipe["fail"] = "FAILED tests/test_1.py"
    settle(pipe)
    pipe["fail"] = None
    settle(pipe)
    assert state(pipe)["step"] == "review" and state(pipe)["tasks"][0]["rounds"] == 1
    assert "git diff base0..HEAD" in brief(pipe) and pipeline.CONFIRM not in brief(pipe)


def test_a_clean_recheck_ticks_the_task(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    findings(pipe)
    settle(pipe)
    assert state(pipe)["tasks"][0]["state"] == "done" and state(pipe)["at"] == 1


def test_the_p3_notes_of_a_review_that_sent_the_task_to_a_fix_round_survive_the_recheck(pipe):
    to_review(pipe)
    fixed(pipe, "p2", "p3")
    findings(pipe)
    settle(pipe)
    task = state(pipe)["tasks"][0]
    assert [f["summary"] for f in task["p3"]] == ["finding p3"]
    assert "finding p3" in pipe["comments"][-1][1] and pipe["comments"][-1][0] == "task-1-p3"


def test_a_fix_round_that_commits_nothing_asks_the_human_instead_of_a_recheck(pipe, monkeypatch):
    to_review(pipe)
    findings(pipe, "p2")
    settle(pipe)
    monkeypatch.setattr(publish, "publish", lambda run, **kw: None)  # the head stays at the fix's base
    settle(pipe)
    assert state(pipe)["step"] == "coder" and "ended its turn without changing any file" in state(pipe)["why"]


def test_a_recheck_brief_numbers_the_findings_it_confirms(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    text = brief(pipe)
    assert "> 1. p2 " in text and pipeline.RECHECK_RULE in text


def test_a_new_p2_in_a_recheck_is_a_note_and_the_task_is_done(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    findings(pipe, "p2")
    settle(pipe)
    task = state(pipe)["tasks"][0]
    assert task["state"] == "done" and [f["severity"] for f in task["p3"]] == ["p2"]


def test_a_p2_that_is_not_fixed_sends_the_task_back(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    findings(pipe, "p2", extra={"of": 1})
    settle(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["tasks"][0]["state"] != "done"
    assert s["tasks"][0]["fix"]["feedback"].startswith("> 1. p2 ")


def test_a_p2_with_an_of_that_cannot_be_read_sends_the_task_back(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    findings(pipe, "p2", extra={"of": "#2"})
    settle(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["tasks"][0]["state"] != "done"


def test_a_new_p1_in_a_recheck_sends_the_task_back(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    findings(pipe, "p1")
    settle(pipe)
    assert state(pipe)["step"] == "coder" and state(pipe)["tasks"][0]["state"] != "done"


def test_a_recheck_of_a_run_from_before_the_numbers_keeps_the_old_rule(pipe):
    to_review(pipe)
    fixed(pipe, "p2")
    s = state(pipe)
    s["tasks"][0]["fix"]["feedback"] = pipeline.quoted([
        {"severity": "p2", "verdict": "real", "where": "a.py:0", "summary": "finding p2", "scenario": "it breaks"}])
    s["sessions"][0]["confirms"] = 0  # the session a run started before the numbers
    steps.save(pipe["card"], s)
    findings(pipe, "p2")
    settle(pipe)
    assert state(pipe)["step"] == "coder" and state(pipe)["tasks"][0]["state"] != "done"


def crashed_send_back(pipe, monkeypatch):
    """Advance once with goto dying: review_step has saved the round (fix), the sessions are not cleared."""
    real = pipeline.goto

    def die(run, state, step):
        raise RuntimeError("killed")
    monkeypatch.setattr(pipeline, "goto", die)
    try:
        settle(pipe)
    except RuntimeError:
        pass
    monkeypatch.setattr(pipeline, "goto", real)
    assert state(pipe)["step"] == "review"


def test_a_first_review_repeated_after_a_crash_still_sends_the_task_back(pipe, monkeypatch):
    to_review(pipe)
    findings(pipe, "p2")
    crashed_send_back(pipe, monkeypatch)
    assert state(pipe)["tasks"][0]["fix"]  # the next round's feedback is saved: a repeat must not read it as a recheck
    settle(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["tasks"][0]["state"] != "done" and not s["tasks"][0]["p3"]


def test_a_recheck_repeated_after_a_crash_still_sends_the_task_back(pipe, monkeypatch):
    to_review(pipe)
    fixed(pipe, "p2", "p2", "p2")
    findings(pipe, "p2", extra={"of": 3})
    crashed_send_back(pipe, monkeypatch)
    settle(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["tasks"][0]["state"] != "done" and not s["tasks"][0]["p3"]
