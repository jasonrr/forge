"""cards: posting a small board card about a run, on the real file run card
(docs/decisions/2026-12-04-notice-cards.md)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from muster import cards, config, core, files_backend


@pytest.fixture(autouse=True)
def home(standalone_home):
    config.load_file()  # the file run card, under MUSTER_HOME
    return standalone_home


def post(purpose=cards.ASK, run_card="t_1", key="k", **more):
    return cards.post(purpose, run_card, key, "Title", "Body", "Text", **more)


@pytest.mark.parametrize("purpose, end", [(cards.WAKE, "done"), (cards.TELL, "done"), (cards.TELL_AND_WAKE, "done"),
                                          (cards.ASK, "blocked")])
def test_a_purpose_says_how_the_card_ends(purpose, end):
    card, ended = post(purpose)
    task = json.loads(core.kanban("show", card, "--json"))["task"]
    assert ended and (task["status"], task["title"], task["created_by"]) == (end, "Title", "muster")
    assert task["block_kind"] == ("needs_input" if end == "blocked" else None)


def test_a_replay_finds_the_card_and_leaves_it_alone():
    card, _ = post()
    assert post() == (card, False)


def test_a_card_whose_block_failed_is_known_and_ended_by_the_next_try(monkeypatch):
    made, kanban = [], core.kanban

    def fails(verb, *args):
        if verb == "block":
            raise core.CommandError("block failed")
        return kanban(verb, *args)

    monkeypatch.setattr(core, "kanban", fails)
    with pytest.raises(core.CommandError):
        post(made=made.append)
    monkeypatch.setattr(core, "kanban", kanban)
    assert cards.status(made[0]) == "ready"
    assert post() == (made[0], True)


def test_a_card_that_does_not_read_back_as_ended_raises(monkeypatch):
    kanban = core.kanban
    monkeypatch.setattr(core, "kanban", lambda verb, *a: "" if verb == "block" else kanban(verb, *a))
    with pytest.raises(core.CommandError, match="k: card t_.* read back ready, wanted blocked"):
        post()


def titles():
    return [rec["title"] for rec in files_backend.cards(config.settings["board"])]


@pytest.mark.parametrize("known", [True, False])
def test_drop_archives_the_card_its_key_posted(known):
    card, _ = post()
    assert cards.drop("k", card if known else None) == card
    assert cards.status(card) == "archived" and titles() == ["Title"]  # no second card
    assert cards.drop("k", card) == card and titles() == ["Title"]  # a repeat with the id does nothing


def test_drop_by_key_finds_a_card_whose_post_stopped_after_the_create():
    def dies(card):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        post(made=dies)
    card = cards.drop("k")
    assert cards.status(card) == "archived" and titles() == ["Title"]


def test_drop_by_key_with_no_card_leaves_none_open():
    """The caller stopped after it saved the key and before the post: only `create` looks a key up, so one is made."""
    card = cards.drop("k")
    assert cards.status(card) == "archived" and titles() == ["Ended notice"]


@pytest.mark.parametrize("module", ["cards", "events", "decisions", "intake", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)
