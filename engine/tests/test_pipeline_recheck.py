"""pipeline recheck: the first review of a task sweeps its whole diff; a review after a fix round confirms the
earlier findings on the fix's diff (docs/decisions/2026-11-30-fewer-stops.md, change 1)."""

from muster import pipeline

TASK = {"n": 1, "title": "T", "text": "## Task 1\n**T**\n\nDo it."}
FIX = {"base": "abc1234", "feedback": "> p2 confirmed a.py:1: wrong Scenario: it breaks"}


def test_a_recheck_brief_names_the_fix_diff_the_findings_and_the_p1_rule():
    text = pipeline.recheck_brief(TASK, FIX, "/s/findings.json", "- correctness: attack")
    assert text.startswith("Review only the change `git diff abc1234..HEAD` against the task below. "
                           "Write your findings to `/s/findings.json`.")
    assert pipeline.CONFIRM in text and "only when it is a p1" in text
    assert text.index("## Lenses") < text.index(pipeline.CONFIRM) < text.index(pipeline.DATA_NOTE)
    assert text.index(pipeline.DATA_NOTE) < text.index(FIX["feedback"]) < text.index("Do it.")


def test_a_recheck_brief_carries_the_humans_ruling_above_the_findings():
    text = pipeline.recheck_brief(TASK, FIX, "/s/f.json", "- l: c", "No cache here.")
    assert text.index("## A ruling from the human") < text.index("No cache here.") < text.index(pipeline.CONFIRM)
