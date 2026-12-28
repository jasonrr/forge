"""journal.write and journal.last: a run's record of its changes."""
import json

import pytest

from muster import journal, runs

CARD = "t_fa1"


@pytest.fixture
def path():
    runs.run_dir(CARD).mkdir(parents=True)
    return runs.run_dir(CARD) / journal.NAME


def test_write_gives_one_json_line(path):
    journal.write(CARD, "state", at=12.5, state="working")
    [line] = path.read_text().splitlines()
    assert json.loads(line) == {"kind": "state", "at": 12.5, "state": "working"}


def test_last_is_the_newest_line_of_the_kind(path):
    journal.write(CARD, "state", at=1, state="working")
    journal.write(CARD, "state", at=2, state="done")
    journal.write(CARD, "gone", at=3)
    assert [json.loads(line)["at"] for line in path.read_text().splitlines()] == [1, 2, 3]
    assert journal.last(CARD, "state") == {"kind": "state", "at": 2, "state": "done"}


def test_last_is_none_without_a_file(path):
    assert journal.last(CARD, "state") is None


def test_last_skips_a_bad_line(path):
    journal.write(CARD, "state", at=1)
    with path.open("a") as file:
        file.write('{"kind": "state", \n[1]\n')
    assert journal.last(CARD, "state") == {"kind": "state", "at": 1}


def test_a_journal_that_cannot_be_opened_is_dropped(path):
    path.mkdir()
    journal.write(CARD, "state")
    assert journal.last(CARD, "state") is None


def test_a_fact_json_cannot_encode_writes_nothing(path):
    journal.write(CARD, "state", seen={1})
    assert not path.exists()
