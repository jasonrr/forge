"""blocked revision: only the coder's own blocked note makes a sent-back run read as waiting for the human (issue 226)."""

import os
import time

import pytest

from muster import core, progress, runs
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import CARD, PR, board, fire, run1  # noqa: F401 - board, run1: fixtures


def state():
    return progress.state(CARD, time.time(), [], None, False)[0].rsplit(":", 1)[0]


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
    assert state() == "revision"
    return coder["tree"] / "BLOCKED.md"


def test_a_coder_blocked_on_a_revision_needs_the_human_until_it_works_again(note, monkeypatch):
    note.write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert state() == "waiting:blocked"
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # the human answered in the pane
    assert state() == "revision"


def test_a_revision_that_ended_with_no_note_reads_revision_until_it_is_reviewed(note, monkeypatch):
    fire(monkeypatch, "stop")
    assert state() == "revision"  # the stop is saved, and muster has not handled it yet
    runs.drain(CARD)
    assert state() == "revision"  # handled, and not published


def test_another_kinds_open_wait_card_is_not_a_block(note, monkeypatch):
    fire(monkeypatch, "notification", message="Which table?")
    flush_stop(monkeypatch)
    wait = runs.wait_card(runs.run_dir(CARD))
    assert wait and state() == "revision"
    note.write_text("I cannot edit the pull request body\n")
    flush_stop(monkeypatch)
    assert state() == "waiting:blocked"
    note.unlink()
    flush_stop(monkeypatch)
    assert runs.wait_card(runs.run_dir(CARD)) == wait and state() == "revision"
