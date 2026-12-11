"""The stored state is the truth status shows; the records' read state is the check (states.truth, settle), and
`muster recover <card> --state <name>` is the way out for an unread run or one whose stored name differs."""
import argparse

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
    runs.flush(argparse.Namespace(once=True))
    assert any(p["kind"] == "differs" and p["text"] == "stored asking, read working"
               for p in runs.load(card)["problems"])
    assert row(card, monkeypatch)["run_state"] == "asking"


def test_an_unread_run_takes_recover_state(br):
    card = br["card"]
    with states.lock(card):
        states.write_state(card, name=None)
    states.problem(card, "unread", "records read x")
    assert adhoc.recover(card, state="stopped") == 0
    assert states.stored(card)["name"] == "stopped" and "unread" not in kinds(card)


def test_recover_state_takes_only_the_read_name(br):
    card = br["card"]
    by_hand(card, "asking")
    states.problem(card, "differs", "stored asking, read working")
    assert adhoc.recover(card, state="finished") == 1
    assert states.stored(card)["name"] == "asking"
    assert adhoc.recover(card, state="working") == 0
    assert states.stored(card)["name"] == "working" and "differs" not in kinds(card)
    assert adhoc.recover(card, state="nonsense") == 1


def test_cli_passes_state():
    assert parse(["recover", "t_x", "--state", "stopped"]).state == "stopped"


def test_a_stored_name_no_row_has_is_shown_as_read(br, monkeypatch):
    card = br["card"]
    by_hand(card, "nonsense")
    assert row(card, monkeypatch)["run_state"] == "working"


def test_recover_state_of_a_card_with_no_run_record_is_refused(monkeypatch, capsys):
    monkeypatch.setattr(intake, "start", lambda: None)
    monkeypatch.setattr(core, "board_exists", lambda: None)
    core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True)
    args = argparse.Namespace(card="t_none", resend=False, adopt=False, state="stopped")
    assert intake.recover(args) == 1
    assert "muster recover: t_none: --state needs a run with a stored state" in capsys.readouterr().err
