"""states.standing gives what the old card's status gave, for every mix the old table allowed
(docs/decisions/2026-12-12-one-run-record-no-cards.md, point 5)."""
import itertools

import pytest

from muster import carries, core, progress, runs, states
from tests import stored
from tests.test_runs import CARD, machine, run1  # noqa: F401 - fixtures

HELD = ("done", "blocked")
AFTER = (None,)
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
    ("dismissed", ("done",), AFTER, ("yes", "no")),
    ("deciding-merge", ("ready",), ("deciding-merge",), ("yes", "no")),
    ("finished", ("done",), AFTER, ("no",)),
    ("finished-skipped", ("blocked",), AFTER, ("yes", "no")),
    ("recommended", HELD, AFTER, ("yes", "no")),
    ("revising", ("done",), AFTER, ("yes",)),
    ("merging", HELD, AFTER, ("yes", "no")),
    ("merging", ("ready",), ("deciding-merge",), ("yes", "no")),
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


def old(monkeypatch, status, kind=None, text=None, card=CARD, reads=None):
    """carries.left as it reads an old card of this status (CARD has no id of the old shape: no file is read)."""
    rec = {"id": card, "status": status, "block_kind": kind, "comments": [] if text is None else [{"body": text}]}

    def left(asked):
        if reads is not None:
            reads.append(asked)
        return rec if asked == card else None
    monkeypatch.setattr(carries, "left", left)


def test_carry_takes_a_blocked_cards_kind_and_last_comment_once(run1, monkeypatch):
    uncarried(run1)
    reads = []
    old(monkeypatch, "blocked", "capability", "last words", reads=reads)
    states.carry(CARD)
    assert runs.load(CARD)["blocked"] == {"kind": "capability", "text": "last words"}
    assert runs.load(CARD)["carried"] is True
    n = len(reads)
    states.carry(CARD)
    assert len(reads) == n


def test_carry_moves_a_hand_archived_run_to_gone_and_not_when_refused(run1, monkeypatch):
    uncarried(run1)
    old(monkeypatch, "archived")
    real = states.move
    monkeypatch.setattr(states, "move", lambda *a, **k: False)
    states.carry(CARD)
    assert runs.load(CARD)["carried"] is False
    monkeypatch.setattr(states, "move", real)
    states.carry(CARD)
    assert states.name_of(CARD) == "gone" and runs.load(CARD)["carried"] is True


def test_carry_with_an_unreadable_card_file_sets_no_mark(run1, monkeypatch):
    uncarried(run1)

    def down(*a, **k):
        raise OSError("permission denied")

    monkeypatch.setattr(carries, "left", down)
    states.carry(CARD)
    assert runs.load(CARD)["carried"] is False


def test_a_run_made_by_start_is_carried_from_the_start():
    assert states.start("t_new", {"role": "coder"})["carried"] is True


CUT_OFF = {"to": "asking", "args": {}, "n": 1, "effects": [], "done": [], "tries": 0, "error": None}


def cut_off(run):
    with states.lock(CARD):
        runs.save_key(CARD, "carried", False)
        runs.save_key(CARD, "state", {**states.stored(CARD), "next": CUT_OFF})


def test_a_flush_finishes_a_cut_off_move_before_it_carries_a_hand_archive(run1, monkeypatch):
    cut_off(run1)
    old(monkeypatch, "archived")
    runs.flush()
    assert states.name_of(CARD) == "gone" and runs.load(CARD)["carried"] is True
    assert not [p for p in runs.load(CARD).get("problems") or [] if p["kind"] == "dropped"]


def test_a_hand_archived_run_waits_no_more(run1, monkeypatch):
    uncarried(run1)
    old(monkeypatch, "archived")
    stored.wait(CARD)
    states.carry(CARD)
    assert states.name_of(CARD) == "gone" and stored.waits(CARD) == ["done"]


def test_a_cut_off_close_of_a_wait_ends_the_old_marker_too(run1, monkeypatch):
    """The old code died in a move that closes the wait: the flush carries the marker first, so the move ends the wait."""
    stored.put(CARD, "asking")
    old(monkeypatch, "blocked", card="t_w")
    (runs.run_dir(CARD) / core.WAIT_KIND).write_text("t_w")
    with states.lock(CARD):
        runs.save_key(CARD, "state", {**states.stored(CARD), "next": {**CUT_OFF, "to": "working", "effects": ["close_wait"]}})
    runs.flush()
    assert states.name_of(CARD) == "working" and stored.waits(CARD) == ["done"]


def test_a_flush_does_not_carry_a_run_whose_move_could_not_finish(run1, monkeypatch):
    cut_off(run1)
    old(monkeypatch, "archived")
    monkeypatch.setattr(states, "finish", lambda card: False)
    runs.flush()
    assert runs.load(CARD)["carried"] is False  # settle left the move; carry waited


def test_revising_is_true_for_a_stored_revising_run_and_for_asking_with_a_revision_due(run1):
    stored.put(CARD, "revising")
    assert states.revising(CARD) is True
    stored.put(CARD, "asking")
    assert states.revising(CARD) is False
    progress.touch(CARD, "launched")
    progress.touch(CARD, "revision")
    assert states.revising(CARD) is True
    stored.put(CARD, "finished")
    assert states.revising(CARD) is False
    assert states.revising("t_none") is False


HOLDS = {"launching", "launch-failed", "working", "asking", "deciding-merge", "revising"}


@pytest.mark.parametrize("name", [s["name"] for s in states.STATES])
def test_holds_worktree(run1, name):
    stored.put(CARD, name)
    if name in states.BLOCKED:
        stored.block(CARD, "capability", "x")
    assert states.holds_worktree(CARD) is (name in HOLDS)


def test_holds_worktree_for_the_facts_beside_the_name(run1):
    from tests import steps

    stored.put(CARD, "merging")
    steps.save(CARD, {"step": "deciding-merge", "pr": "u", "tasks": []})
    assert states.standing(CARD) == "active"
    assert states.holds_worktree(CARD) is True
    stored.put(CARD, "asking")
    progress.touch(CARD, "launched")
    progress.touch(CARD, "revision")
    assert states.holds_worktree(CARD) is True
    stored.put(CARD, "finished")
    stored.block(CARD, "capability", "x")
    assert states.holds_worktree(CARD) is True  # a blocked run waits for a person


def test_holds_worktree_is_false_for_no_run_and_for_a_run_that_is_not_sandboxed_or_is_gone(run1):
    assert states.holds_worktree(None) is False and states.holds_worktree("") is False
    assert states.holds_worktree("t_none") is False
    core.save_json(runs.run_dir("t_full") / "run.json", {"kind": "full-access", "card": "t_full"})
    assert states.holds_worktree("t_full") is False
    stored.put(CARD, "working")
    with states.lock(CARD):
        runs.save_key(CARD, "retired", {"archived": True})
    assert states.holds_worktree(CARD) is False
