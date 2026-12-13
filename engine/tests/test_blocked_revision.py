"""blocked revision: only the coder's own blocked note makes a sent-back run read as waiting for the human (issue 226)."""

import os
import time

import pytest

from muster import adhoc, core, decisions, events, progress, runs, states
from tests import stored
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import CARD, PR, board, fire, run1  # noqa: F401 - board, run1: fixtures


def state():
    return (states.stored(CARD) or {}).get("name")


@pytest.fixture
def note(board, coder, monkeypatch):  # noqa: F811 - board, coder: fixtures
    """The path of the blocked note of a coder that was sent back and worked since. Its revision has no new review."""
    monkeypatch.setattr(core, "display", lambda text, prose=False: text)  # the real one needs Hermes
    progress.activity(CARD).mkdir(parents=True)
    board["prs"] = [PR]
    flush_stop(monkeypatch)  # the run card is done now
    board["prs"] = []  # so no later stop verifies: muster has not published the revision yet
    for kind, ago in (("stop", 100), ("review", 90), ("recommended", 80), ("prompt", 60), ("revision", 60), ("tool", 30)):
        progress.touch(CARD, kind)
        os.utime(progress.activity(CARD) / kind, (time.time() - ago,) * 2)
    states.write_state(CARD, name="revising", since=time.time(), count=3, next=None)  # the run the sent-back coder is in
    assert state() == "revising"
    return coder["tree"] / "BLOCKED.md"


def test_a_coder_blocked_on_a_revision_needs_the_human_until_it_works_again(note, monkeypatch):
    note.write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert state() == "asking"
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # the human answered in the pane
    runs.flush()
    assert state() == "revising"


def test_a_revision_that_ended_with_no_note_reads_revision_until_it_is_reviewed(note, monkeypatch):
    fire(monkeypatch, "stop")
    assert state() == "revising"  # the stop is saved, and muster has not handled it yet
    runs.drain(CARD)
    assert state() == "revising"  # handled, and not published


def test_the_text_of_a_wait_decides_nothing(note):
    run = runs.load(CARD)
    stored.wait(CARD, opened="asked", detail=adhoc.STALLED + "x.")
    adhoc.close_note_wait(run, runs.run_dir(CARD), "stop")
    assert decisions.wait(CARD) is not None  # the text says stalled, the wait does not
    events.close_wait(CARD, "test")
    stored.wait(CARD, opened="stalled", detail="Something else.", key=f"{CARD}:wait:2")
    adhoc.close_note_wait(run, runs.run_dir(CARD), "stop")
    assert decisions.wait(CARD) is None


def blocked(*status):
    return [r for r in decisions.for_run_card(CARD, "question")
            if r["questions"][0]["header"] == adhoc.BLOCKED_HEADER and (not status or r["status"] in status)]


def test_another_kinds_open_wait_card_is_not_a_block(note, monkeypatch):
    fire(monkeypatch, "notification", message="Which table?")
    flush_stop(monkeypatch)
    wait = runs.wait_card(runs.run_dir(CARD))
    assert wait and blocked() == []  # a question of the agent's is no blocked note: the human is not asked about one
    note.write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert state() == "asking" and len(blocked("open")) == 1
    note.unlink()
    flush_stop(monkeypatch)
    assert runs.wait_card(runs.run_dir(CARD)) == wait  # the other kind's card is not closed by the note going
