"""states.failed / due / worked: one rule to count an outside command's failures, back off, tell and clear."""

import muster.cards as cards
import muster.runs as runs
import muster.states as states
from tests.test_move import run  # noqa: F401 - fixture
from tests.test_runs import CARD, board  # noqa: F401 - fixture


def failing(card=CARD):
    return [p for p in states.record(card).get("problems") or [] if p["kind"] == "failing"]


def fail(n, what="gh tick", error="boom\nlast line", card=CARD, **kw):
    for _ in range(n):
        states.failed(card, what, error, "do x", **kw)


def test_the_fifth_failure_tells_and_backs_off(run):
    fail(4)
    assert failing() == [] and states.due(CARD, "gh tick")
    fail(1)
    assert len(failing()) == 1 and "gh tick" in failing()[0]["text"] and "last line" in failing()[0]["text"]
    assert not states.due(CARD, "gh tick")


def test_after_the_backoff_it_is_due_and_keeps_one_row(run, monkeypatch):
    fail(5)
    later = states.time.time() + states.BACKOFF + 1
    monkeypatch.setattr(states.time, "time", lambda: later)
    assert states.due(CARD, "gh tick")
    fail(1)
    assert len(failing()) == 1


def test_a_changed_error_replaces_the_row(run):
    fail(5)
    fail(1, error="other\nnew line")
    assert len(failing()) == 1 and "new line" in failing()[0]["text"]


def test_a_move_that_works_keeps_a_gh_row(run):
    fail(5)
    assert states.move(CARD, "working", {}, ()) is True
    assert len(failing()) == 1


def test_worked_clears_the_row_the_tries_and_the_told_key(run):
    fail(5)
    key = f"problem:failing:{failing()[0]['text']}"
    assert key in states.told(CARD)
    states.worked(CARD, "gh tick")
    assert failing() == [] and states.due(CARD, "gh tick")
    assert not runs.load(CARD).get("tries") and key not in states.told(CARD)


def test_one_try_is_enough_when_asked(run):
    fail(1, tries=1)
    assert len(failing()) == 1


def test_a_card_with_no_run_keeps_problems_json(board):
    card = "t_norun"
    fail(1, card=card, tries=1)
    path = runs.run_dir(card) / "problems.json"
    assert path.is_file() and len(failing(card)) == 1
    states.worked(card, "gh tick")
    assert not path.exists()


def test_worked_and_due_make_no_folder(board):
    card = "t_nofolder"
    assert states.due(card, "gh tick")
    states.worked(card, "gh tick")
    assert not runs.run_dir(card).exists()


def test_a_keyed_problem_posts_with_its_key_and_clear_forgets_it(board, monkeypatch):
    card, posted = "t_orphan", []
    monkeypatch.setattr(cards, "post", lambda *a, **k: posted.append(a))
    states.problem(card, "orphan", "gone", key="state:X:orphan")
    assert posted[0][2] == "state:X:orphan" and "state:X:orphan" in states.told(card)
    states.clear(card, "orphan")
    assert "state:X:orphan" not in states.told(card)
