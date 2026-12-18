"""states.failed / due / worked: one rule to count an outside command's failures, back off, tell and clear."""

import json

import pytest

import muster.config as config
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests.test_move import run  # noqa: F401 - fixture
from tests.test_runs import CARD, machine  # noqa: F401 - fixture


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
    key = failing()[0]["key"]
    assert key == "problem:failing:gh tick"  # made from its what: a new error text changes the text, never the key
    assert key in states.told(CARD)
    states.worked(CARD, "gh tick")
    assert failing() == [] and states.due(CARD, "gh tick")
    assert not runs.load(CARD).get("tries") and key not in states.told(CARD)


def test_one_try_is_enough_when_asked(run):
    fail(1, tries=1)
    assert len(failing()) == 1


def test_a_card_with_no_run_keeps_problems_json(machine):
    card = "t_norun"
    fail(1, card=card, tries=1)
    path = runs.run_dir(card) / "problems.json"
    assert path.is_file() and len(failing(card)) == 1
    states.worked(card, "gh tick")
    assert not path.exists()


def test_worked_and_due_make_no_folder(machine):
    card = "t_nofolder"
    assert states.due(card, "gh tick")
    states.worked(card, "gh tick")
    assert not runs.run_dir(card).exists()


def test_a_keyed_problem_is_told_by_its_key_and_clear_forgets_it(machine):
    card = "t_orphan"
    states.problem(card, "orphan", "gone", key="state:X:orphan")
    assert states.told(card) == {"state:X:orphan"}
    states.clear(card, "orphan")
    assert "state:X:orphan" not in states.told(card)


@pytest.fixture
def home(standalone_home):
    config.load_file()
    return standalone_home


def shown(card):
    return [p["kind"] for p in status.snapshot()["problems"] if p["card"] == card]


def run_json(card, *problems):
    """A run.json of a run that ended for good, holding these problems."""
    path = runs.run_dir(card) / "run.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"repo": "o/r", "launch": {}, "retired": {"reason": "r", "at": 1, "archived": True}, "problems": [
        {"kind": k, "text": f"{k} text", "at": 1} for k in problems]}))


def test_an_archived_run_still_shows_a_failing_row(home):
    run_json("t_gone", "failing", "dropped")
    assert shown("t_gone") == ["failing"]


def test_a_card_with_only_problems_json_shows_its_row(home):
    states.failed("t_norun2", "gh tick", "boom", "do x", tries=1)
    assert shown("t_norun2") == ["failing"]
    states.worked("t_norun2", "gh tick")
    assert shown("t_norun2") == []


def test_a_bad_problems_json_hides_no_other(home):
    states.failed("t_norun3", "gh tick", "boom", "do x", tries=1)
    bad = runs.run_dir("t_bad") / "problems.json"
    bad.parent.mkdir(parents=True)
    bad.write_text("{")
    assert shown("t_norun3") == ["failing"]


def test_a_move_that_works_keeps_the_worktree_remove_row(run):
    fail(1, what="worktree remove", error="busy", tries=1)
    assert states.move(CARD, "working", {}, ()) is True
    assert len(failing()) == 1 and failing()[0]["text"].startswith("worktree remove keeps failing")


def test_clear_gone_clears_only_when_the_folder_is_gone(run, tmp_path):
    from muster import cleanup

    folder = tmp_path / "wt"
    folder.mkdir()
    fail(1, what="worktree remove", error="busy", tries=1, path=str(folder))
    cleanup.clear_gone()
    assert len(failing()) == 1
    folder.rmdir()
    cleanup.clear_gone()
    assert failing() == [] and not runs.load(CARD).get("tries")


def test_a_worktree_with_no_run_card_counts_nothing(monkeypatch):
    from muster import cleanup

    calls = []
    monkeypatch.setattr(states, "failed", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(states, "worked", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(cleanup.core, "run", lambda argv, **k: None)
    target = {"name": "n", "key": "/x", "check": lambda now: ("f", None, None), "remove": lambda: (["x"], "do"),
              "run_card": None, "link": {}}
    monkeypatch.setattr(cleanup, "clock", lambda: 5)
    assert cleanup.remove(target, "f", (5, 0), {"/x": 1}, False) is False
    assert calls == []


def test_a_key_whose_write_failed_is_written_again(run):
    states.told_path(CARD).mkdir()  # the write of the key raises
    states.problem(CARD, "failing", "x keeps failing: y")
    assert states.told(CARD) == set() and len(failing()) == 1
    states.told_path(CARD).rmdir()
    for _ in range(2):
        states.problem(CARD, "failing", "x keeps failing: y")
    assert states.told_path(CARD).read_text() == "problem:failing:x keeps failing: y\n" and len(failing()) == 1


def test_a_changing_error_keeps_one_row_told_once(run):
    for i in range(8):
        fail(1, error=f"request {i}", tries=1)
    assert len(failing()) == 1 and "request 7" in failing()[0]["text"] and len(states.told(CARD)) == 1
    states.worked(CARD, "gh tick")
    assert failing() == [] and not states.told(CARD)


def test_a_gh_row_ends_with_the_run(run):
    fail(5)
    assert len(failing()) == 1
    assert states.move(CARD, "gone", {}, ()) is True
    assert failing() == [] and "gh tick" not in (runs.load(CARD).get("tries") or {})


def test_every_row_keeps_a_key_and_a_failing_row_its_what(run):
    states.problem(CARD, "refused", "x")
    fail(1, tries=1)
    rows = {p["kind"]: p for p in states.record(CARD)["problems"]}
    assert rows["refused"]["key"] == "problem:refused:x" and "what" not in rows["refused"]
    assert rows["failing"]["what"] == "gh tick" and rows["failing"]["key"] == "problem:failing:gh tick"
    assert states.told(CARD) == {"problem:refused:x", "problem:failing:gh tick"}


def test_a_row_is_found_by_its_what_never_by_its_text(run):
    """The text of "gh tick two"'s row starts with "gh tick ": a reading of the words took it for "gh tick"'s."""
    fail(1, what="gh tick", tries=1)
    fail(1, what="gh tick two", tries=1)
    states.worked(CARD, "gh tick")
    assert [p["what"] for p in failing()] == ["gh tick two"]


def test_clear_finds_rows_by_what_or_key(run):
    fail(1, what="gh tick", tries=1)
    fail(1, what="gh ready", tries=1)
    states.problem(CARD, "orphan", "gone", key="state:X:orphan")
    states.clear(CARD, "failing", what="gh ready")
    assert [p["what"] for p in failing()] == ["gh tick"]
    states.clear(CARD, "orphan", key="state:Y:orphan")
    assert [p["kind"] for p in states.record(CARD)["problems"]] == ["failing", "orphan"]
    states.clear(CARD, "orphan", key="state:X:orphan")
    assert [p["kind"] for p in states.record(CARD)["problems"]] == ["failing"]
    assert states.told(CARD) == {"problem:failing:gh tick"}


def test_the_same_key_keeps_one_row_with_the_newer_text(run):
    states.problem(CARD, "differs", "stored asking", key="state:X:differs")
    states.problem(CARD, "differs", "stored working", key="state:X:differs")
    [row] = [p for p in states.record(CARD)["problems"] if p["kind"] == "differs"]
    assert row["text"] == "stored working" and states.told(CARD) == {"state:X:differs"}
