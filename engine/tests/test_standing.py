"""states.standing gives what the run card's status gave, for every mix the old table allowed
(docs/decisions/2026-12-12-one-run-record-no-cards.md, point 5)."""
import itertools

import pytest

from muster import core, decisions, progress, runs, states
from tests import stored
from tests.test_runs import CARD, board, run1  # noqa: F401 - fixtures

HELD = ("done", "blocked")
AFTER = ("none", "finished")
# (stored name, the card values the table had for it, the pipeline steps and the revising values of that mix)
OLD = [
    ("gone", ("archived",), states.FACTS["step"], ("yes", "no")),
    ("launching", ("ready",), ("none", "work"), ("no",)),
    ("launch-failed", ("blocked-capability",), ("none", "work"), ("yes", "no")),
    ("working", ("ready",), ("none", "work"), ("no",)),
    ("asking", ("ready",), ("none", "work"), ("no",)),  # a question while the run is at work
    ("asking", ("blocked",), ("none",), ("yes", "no")),  # a role run whose session ended
    ("asking", ("done",), AFTER, ("yes",)),  # a role that asked during a revision
    ("stopped", ("blocked",), ("stopped",), ("yes", "no")),
    ("dismissed", ("done",), ("left",), ("yes", "no")),
    ("deciding-merge", ("ready",), ("build",), ("yes", "no")),
    ("finished", ("done",), AFTER, ("no",)),
    ("finished-skipped", ("blocked",), ("finished",), ("yes", "no")),
    ("recommended", HELD, AFTER, ("yes", "no")),
    ("revising", ("done",), AFTER, ("yes",)),
    ("merging", HELD, AFTER, ("yes", "no")),
    ("merging", ("ready",), ("build",), ("yes", "no")),
    ("merged", HELD, AFTER, ("yes", "no")),
    ("merged", ("blocked",), ("stopped",), ("yes", "no")),
    ("not-released", HELD, AFTER, ("yes", "no")),
    ("releasing", HELD, AFTER, ("yes", "no")),
    ("live", HELD, AFTER, ("yes", "no")),
    ("not-live", HELD, AFTER, ("yes", "no")),
]
WAS = {"archived": "gone", "ready": "active", "done": "ended", "blocked": "blocked", "blocked-capability": "blocked"}
CASES = [(name, card, step, revising) for name, cards, steps, revisings in OLD
         for card, step, revising in itertools.product(cards, steps, revisings)]


@pytest.mark.parametrize("name,card,step,revising", CASES)
def test_standing_is_what_the_card_said(name, card, step, revising):
    blocked = {"kind": "needs_input", "text": "why"} if card.startswith("blocked") else None
    assert states.standing_of(name, blocked, step, revising == "yes") == WAS[card]


def test_every_state_is_in_the_old_table():
    assert {s["name"] for s in states.STATES} - {"recorded"} == {row[0] for row in OLD}  # recorded has no mix (#385)


def test_no_stored_name_stands_nowhere():
    assert states.standing_of(None, None, "none", False) is None


def test_standing_of_a_retired_a_full_access_and_a_revising_run(run1):
    stored.put(CARD, "asking")
    assert states.standing(CARD) == "active"
    progress.touch(CARD, "launched")
    progress.touch(CARD, "revision")  # a send-back reached the agent: a revision is due
    assert states.standing(CARD) == "ended"
    with states.lock(CARD):
        runs.save_key(CARD, "retired", {"archived": True})
    assert states.standing(CARD) == "gone"
    core.save_json(runs.run_dir("t_full") / "run.json", {"kind": "full-access", "card": "t_full"})
    assert states.standing("t_full") is None


def uncarried(run):
    with states.lock(CARD):
        runs.save_key(CARD, "carried", False)


def test_carry_takes_a_blocked_cards_kind_and_last_comment_once(run1, board, monkeypatch):
    uncarried(run1)
    board["cards"][CARD] = "blocked"
    board["kinds"][CARD] = "capability"
    reads = []
    real = core.kanban
    monkeypatch.setattr(core, "kanban", lambda *a, **k: (reads.append(a), real(*a, **k))[1])
    board["comments"][CARD] = ["first", "last words"]
    states.carry(CARD)
    assert runs.load(CARD)["blocked"] == {"kind": "capability", "text": "last words"}
    assert runs.load(CARD)["carried"] is True
    n = len(reads)
    states.carry(CARD)
    assert len(reads) == n


def test_carry_moves_a_hand_archived_run_to_gone_and_not_when_refused(run1, board, monkeypatch):
    uncarried(run1)
    board["cards"][CARD] = "archived"
    real = states.move
    monkeypatch.setattr(states, "move", lambda *a, **k: False)
    states.carry(CARD)
    assert runs.load(CARD)["carried"] is False
    monkeypatch.setattr(states, "move", real)
    states.carry(CARD)
    assert states.name_of(CARD) == "gone" and runs.load(CARD)["carried"] is True


def test_carry_with_an_unreadable_board_sets_no_mark(run1, board, monkeypatch):
    uncarried(run1)

    def down(*a, **k):
        raise core.CommandError("board down")

    monkeypatch.setattr(core, "kanban", down)
    states.carry(CARD)
    assert runs.load(CARD)["carried"] is False


def test_a_run_made_by_start_is_carried_from_the_start():
    assert states.start("t_new", {"role": "coder"})["carried"] is True


CUT_OFF = {"to": "asking", "args": {}, "n": 1, "effects": [], "done": [], "tries": 0, "error": None}


def cut_off(run):
    with states.lock(CARD):
        runs.save_key(CARD, "carried", False)
        runs.save_key(CARD, "state", {**states.stored(CARD), "next": CUT_OFF})


def test_a_flush_finishes_a_cut_off_move_before_it_carries_a_hand_archive(run1, board):
    cut_off(run1)
    board["cards"][CARD] = "archived"
    runs.flush()
    assert states.name_of(CARD) == "gone" and runs.load(CARD)["carried"] is True
    assert not [p for p in runs.load(CARD).get("problems") or [] if p["kind"] == "dropped"]


def test_a_hand_archived_run_waits_no_more(run1, board):
    uncarried(run1)
    board["cards"].update({CARD: "archived", "t_w": "blocked"})
    stored.wait(CARD, copy="t_w")
    states.carry(CARD)
    assert states.name_of(CARD) == "gone" and decisions.wait(CARD) is None and board["cards"]["t_w"] == "archived"


def test_a_run_archived_on_the_hermes_board_waits_no_more(run1, board):
    board["cards"].update({CARD: "archived", "t_w": "blocked"})
    stored.wait(CARD, copy="t_w")
    states.outside(CARD, {})  # board() leaves archived cards out
    assert states.name_of(CARD) == "gone" and decisions.wait(CARD) is None and board["cards"]["t_w"] == "archived"


def test_a_cut_off_close_of_a_wait_ends_the_old_marker_too(run1, board):
    """The old code died in a move that closes the wait: the flush carries the marker first, so the move ends the wait."""
    stored.put(CARD, "asking")
    board["cards"]["t_w"] = "blocked"
    (runs.run_dir(CARD) / core.WAIT_KIND).write_text("t_w")
    with states.lock(CARD):
        runs.save_key(CARD, "state", {**states.stored(CARD), "next": {**CUT_OFF, "to": "working", "effects": ["close_wait"]}})
    runs.flush()
    assert states.name_of(CARD) == "working" and decisions.wait(CARD) is None and board["cards"]["t_w"] == "archived"


def test_a_flush_does_not_carry_a_run_whose_move_could_not_finish(run1, board, monkeypatch):
    cut_off(run1)
    board["cards"][CARD] = "archived"
    monkeypatch.setattr(states, "finish", lambda card: False)
    runs.flush()
    assert runs.load(CARD)["carried"] is False  # settle left the move; carry waited
