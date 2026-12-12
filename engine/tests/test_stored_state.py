"""The stored state is the truth status shows; the check (states.check) tests that the records fit it, and
`muster recover <card> --state <name>` is the way out for a run with no stored state or whose records do not fit it."""
import argparse

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.intake as intake
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests.test_cli import parse
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

REAL = states.notify  # the fixture state_problems replaces it per test


def row(card, monkeypatch):
    """The run's status row; the cards are stubbed from the test's board, since no Hermes board database runs here."""
    found = states.board().get(card)
    monkeypatch.setattr(status, "cards", lambda comments=True: [{"id": card, "title": "T", "status": found["status"],
                                                                 "key": None, "block_kind": None, "comments": []}])
    return next(r for r in status.snapshot()["runs"] if r["card"] == card)


def kinds(card):
    return [p["kind"] for p in runs.load(card).get("problems") or []]


def by_hand(card, name):
    with states.lock(card):
        states.write_state(card, name=name)


def test_status_shows_the_stored_state(br, monkeypatch):
    card = br["card"]
    assert states.stored(card)["name"] == "working"
    by_hand(card, "asking")
    got = row(card, monkeypatch)
    assert got["run_state"] == "asking" and got["actor"] == "human"
    monkeypatch.setattr(states, "notify", REAL)
    runs.flush(argparse.Namespace(once=True))
    assert any(p["kind"] == "differs" and "Stored asking" in p["text"]
               for p in runs.load(card)["problems"])
    assert row(card, monkeypatch)["run_state"] == "asking"


def test_an_unread_run_takes_recover_state(br):
    card = br["card"]
    with states.lock(card):
        states.write_state(card, name=None)
    states.problem(card, "unread", "no stored state")
    assert adhoc.recover(card, state="stopped") == 1 and states.name_of(card) is None  # the records do not fit it
    assert adhoc.recover(card, state="working") == 0
    assert states.stored(card)["name"] == "working" and "unread" not in kinds(card)


def test_recover_state_takes_a_new_name_only_when_the_records_do_not_fit_the_stored_one(br):
    card = br["card"]
    assert states.name_of(card) == "working"
    assert adhoc.recover(card, state="launch-failed") == 1  # the records fit both: the stored one stands
    assert states.name_of(card) == "working"
    by_hand(card, "asking")  # no question is open
    states.problem(card, "differs", "stored asking")
    assert adhoc.recover(card, state="finished") == 1  # the records do not fit it either
    assert adhoc.recover(card, state="nonsense") == 1
    assert adhoc.recover(card, state="gone") == 1
    assert states.name_of(card) == "asking" and "differs" in kinds(card)
    assert adhoc.recover(card, state="working") == 0
    assert states.name_of(card) == "working" and "differs" not in kinds(card)


def stateless(card, **fields):
    """The run as one from before stored states: no "state" in run.json."""
    record = {k: v for k, v in runs.load(card).items() if k != "state"}
    core.save_json(runs.run_dir(card) / "run.json", {**record, **fields})


def test_a_flush_of_a_run_with_no_stored_state_asks_for_its_name_and_does_nothing_else(br):
    card = br["card"]
    stateless(card)
    runs.enqueue(card, "prompt", "x")
    for _ in range(2):
        runs.flush()
    assert kinds(card) == ["unread"] and states.stored(card) is None
    assert f"recover {card} --state <name>" in runs.load(card)["problems"][0]["text"]
    assert runs.pending(card)
    assert adhoc.recover(card, state="recommended") == 1  # the records do not fit it
    assert adhoc.recover(card, state="gone") == 1  # muster archives a run, it does not name it gone
    assert states.stored(card) is None
    assert adhoc.recover(card, state="working") == 0
    assert states.name_of(card) == "working" and kinds(card) == []


def test_a_flush_of_a_retired_run_with_no_stored_state_tells_nothing(br):
    card = br["card"]
    stateless(card, retired={"archived": True})
    runs.flush()
    assert kinds(card) == []


def test_cli_passes_state():
    assert parse(["recover", "t_x", "--state", "stopped"]).state == "stopped"


def test_a_stored_name_no_row_has_is_shown_as_it_is(br, monkeypatch):
    card = br["card"]
    by_hand(card, "nonsense")
    got = row(card, monkeypatch)
    assert got["run_state"] == "nonsense" and got["actor"] is None and got["problem"] is None


def test_recover_state_of_a_card_with_no_run_record_is_refused(monkeypatch, capsys):
    monkeypatch.setattr(intake, "start", lambda: None)
    monkeypatch.setattr(core, "board_exists", lambda: None)
    core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True)
    args = argparse.Namespace(card="t_none", resend=False, adopt=False, state="stopped")
    assert intake.recover(args) == 1
    assert "muster recover: t_none: --state needs a run with a stored state" in capsys.readouterr().err


@pytest.mark.parametrize("name", states.BLOCKED)
def test_a_state_that_means_blocked_stands_blocked_with_no_block(name):
    assert states.standing_of(name, None, None, False) == "blocked"
    assert states.standing_of("finished", None, None, False) == "ended"


def test_a_stopped_run_with_no_block_is_not_a_finished_build(br):
    card = br["card"]
    by_hand(card, "stopped")
    assert states.blocked(card) is None and states.standing(card) == "blocked"


@pytest.fixture
def named(br, monkeypatch):
    """A run with no stored state that fits any name the test gives, with an old block."""
    card = br["card"]
    stateless(card)
    monkeypatch.setattr(states, "fits", lambda name, facts: True)
    return card


@pytest.mark.parametrize("name, kind", [("launch-failed", "capability"), ("stopped", "needs_input"),
                                        ("finished-skipped", "needs_input")])
def test_recover_state_gives_an_always_blocked_state_a_block(named, name, kind):
    assert adhoc.recover(named, state=name) == 0
    assert states.blocked(named) == {"kind": kind, "text": f"A person named this state: {name}"}


def test_recover_state_keeps_the_block_an_always_blocked_state_has(named):
    states.block(named, {"kind": "needs_input", "text": "mine"})
    assert adhoc.recover(named, state="stopped") == 0
    assert states.blocked(named)["text"] == "mine"


def test_recover_state_clears_the_block_of_a_state_that_is_never_blocked(named):
    states.block(named, {"kind": "needs_input", "text": "old"})
    assert adhoc.recover(named, state="finished") == 0
    assert states.blocked(named) is None and states.standing(named) == "ended"


def test_recover_state_keeps_the_block_of_any_other_state(named):
    states.block(named, {"kind": "needs_input", "text": "old"})
    assert adhoc.recover(named, state="asking") == 0
    assert states.blocked(named)["text"] == "old"


def test_a_queued_event_of_an_archived_run_with_no_stored_state_is_dropped(br):
    card = br["card"]
    stateless(card, retired={"archived": True})
    runs.enqueue(card, "prompt", "x")
    runs.flush()
    assert not runs.pending(card)


def test_recover_of_a_run_blocked_in_its_record_with_a_ready_card_succeeds(br):
    card = br["card"]
    states.block(card, {"kind": "capability", "text": "setup trouble"})
    assert core.kanban("show", card) and adhoc.recover(card) == 0
    assert states.blocked(card) is None
