"""The p3 notes of a plan's reviews reach the pull request when a recheck or a Skip accepts the plan (#195)."""

import pytest

import muster.core as core
import muster.pipeline as pipeline
import muster.publish as publish
import muster.runs as runs
from tests.test_pipeline_design import dz, env, findings_of, planned, reviewed  # noqa: F401 - dz and env are fixtures
from tests.test_pipeline_loop import advance, answer, requests, run, settle, state
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures


def record(p):
    return runs.run_dir(p["card"]) / "findings.jsonl"


def notes(p):
    """The texts of the plan review's comments, once the plan is accepted."""
    assert state(p)["step"] == "coder"
    return [text for marker, text in p["comments"] if marker == "plan-review"]


def noted(p):
    [text] = notes(p)
    return text


def skipped(p):
    assert len(requests(p)) == 1
    answer(p, "Skip")
    advance(p)


def full_review_then_failed_accept(p):
    """A full review with a p3 note and nothing that blocks; the accept fails, so a planner writes the plan again."""
    planned(p)
    stray = pipeline.plan_path(run(p), state(p)).with_name("stray.md")
    stray.write_text("x")  # accept_plan refuses it
    reviewed(p, ("p3",), ())
    assert state(p)["step"] == "plan"
    stray.unlink()
    planned(p)
    assert len(state(p)["sessions"]) == 2  # a full review again


def test_a_note_of_the_full_review_is_posted_after_a_clean_recheck(dz):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ())
    assert "[ambiguity] finding p3" in noted(dz) and "finding p1" not in noted(dz)


def test_a_note_is_posted_when_the_human_skips_at_the_round_limit(dz):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    for _ in range(pipeline.MAX_ROUNDS):
        planned(dz)
        reviewed(dz, ("p1",))
    skipped(dz)
    assert "[ambiguity] finding p3" in noted(dz)


def test_a_note_of_a_full_review_is_posted_when_the_accept_stops_and_the_human_skips(dz, monkeypatch):  # noqa: F811
    real = publish.publish

    def refused(*args, **kwargs):  # a refusal, not a failed push: Skip after a failed plan push ends the run
        raise core.LaunchError("the pull request is merged")
    planned(dz)
    monkeypatch.setattr(publish, "publish", refused)
    reviewed(dz, ("p3",), ())
    assert state(dz)["code"] == "refused"
    monkeypatch.setattr(publish, "publish", real)
    skipped(dz)
    assert "[ambiguity] finding p3" in noted(dz)


@pytest.mark.parametrize("skip", [False, True])
def test_the_last_reviews_notes_are_posted_when_their_line_was_not_kept(dz, monkeypatch, skip):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    for _ in range(pipeline.MAX_ROUNDS - 1 if skip else 0):
        planned(dz)
        reviewed(dz, ("p1",))
    planned(dz)
    monkeypatch.setattr(pipeline, "keep", lambda run, state, found: None)  # the disk is full
    reviewed(dz, ("p1", "p3") if skip else ("p3",))
    if skip:
        skipped(dz)
    assert "[ambiguity] finding p3" in noted(dz) and "[recheck] finding p3" in noted(dz)


def test_the_last_reviews_notes_are_posted_when_the_record_cannot_be_read(dz):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    record(dz).unlink()
    record(dz).mkdir()  # neither read nor written
    reviewed(dz, ("p3",))
    assert "[recheck] finding p3" in noted(dz)


@pytest.mark.parametrize("cut", [1, 20])  # only the newline is lost; the end of the record is lost too
def test_a_line_cut_short_does_not_hide_the_next_one(dz, cut):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ("p1",))
    record(dz).write_text(record(dz).read_text()[:-cut])  # a full disk: the next record lands on the same row
    planned(dz)
    reviewed(dz, ("p1", "p3"))
    assert len(record(dz).read_text().splitlines()) == 2  # three reviews
    planned(dz)
    reviewed(dz, ())
    assert "[ambiguity] finding p3" in noted(dz) and "[recheck] finding p3" in noted(dz)


def test_a_repeated_step_posts_each_note_once(dz, monkeypatch):  # noqa: F811
    real = pipeline.keep

    def twice(run, state, found):
        real(run, state, found)
        real(run, state, found)
    monkeypatch.setattr(pipeline, "keep", twice)
    planned(dz)
    reviewed(dz, ("p1", "p3"), ())
    planned(dz)
    reviewed(dz, ("p3",))
    assert noted(dz).count("[ambiguity] finding p3") == 1 and noted(dz).count("[recheck] finding p3") == 1


def test_a_clean_full_review_posts_no_note_of_an_older_plan(dz):  # noqa: F811
    full_review_then_failed_accept(dz)
    reviewed(dz, (), ())
    assert notes(dz) == []


def test_a_skipped_full_review_posts_no_note_of_an_older_plan(dz):  # noqa: F811
    full_review_then_failed_accept(dz)
    settle(dz)  # the reviewers left no findings files
    skipped(dz)
    assert notes(dz) == []


def test_a_full_review_whose_line_was_lost_does_not_open_the_way_to_an_older_plan(dz, monkeypatch):  # noqa: F811
    full_review_then_failed_accept(dz)
    with monkeypatch.context() as m:
        m.setattr(pipeline, "keep", lambda run, state, found: None)  # the disk is full
        reviewed(dz, ("p1",), ())
    planned(dz)
    reviewed(dz, ())
    assert notes(dz) == []


@pytest.mark.parametrize("of", [1, "#2"])  # "#2": an `of` that cannot be read is kept as 0, and blocks too
def test_a_p3_an_earlier_recheck_blocked_on_is_not_posted_as_not_fixed(dz, of):  # noqa: F811
    planned(dz)
    reviewed(dz, ("p1",), ())
    planned(dz)
    findings_of(dz, 0, "p3", extra={"of": of})
    settle(dz)
    assert state(dz)["step"] == "plan"  # the p3 was not fixed: it blocked this round
    planned(dz)
    reviewed(dz, ())
    assert "finding p3" not in "".join(notes(dz))
