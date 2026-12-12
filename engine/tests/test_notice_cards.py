"""cards: posting a small board card about a run, on the real file run card
(docs/decisions/2026-12-04-notice-cards.md)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from muster import cards, config, conversation, core, files_backend


@pytest.fixture(autouse=True)
def home(standalone_home):
    config.load_file()  # the file run card, under MUSTER_HOME
    return standalone_home


def post(purpose=cards.ASK, run_card="t_1", key="k", **more):
    return cards.post(purpose, run_card, key, "Title", "Body", "Text", **more)


def subs(card):
    return [(s["delivery_mode"], s["thread_id"]) for s in json.loads(core.kanban("notify-list", card, "--json"))]


def topic(**fields):
    conversation.update("t_1", platform="telegram", thread_id="790", **fields)


@pytest.mark.parametrize("purpose, mode, end", [(cards.WAKE, "wake", "done"), (cards.TELL, "notify", "done"),
                                                (cards.TELL_AND_WAKE, "notify+wake", "done"),
                                                (cards.ASK, "notify+wake", "blocked")])
def test_a_purpose_says_who_hears_and_how_the_card_ends(purpose, mode, end):
    card, ended = post(purpose)
    task = json.loads(core.kanban("show", card, "--json"))["task"]
    assert ended and (task["status"], task["title"], task["created_by"]) == (end, "Title", "muster")
    assert task["block_kind"] == ("needs_input" if end == "blocked" else None)
    assert subs(card) == [(mode, None)]


def test_a_replay_finds_the_card_and_leaves_it_alone():
    card, _ = post()
    assert post() == (card, False)


def test_a_card_whose_subscription_failed_is_known_and_ended_by_the_next_try(monkeypatch):
    made, subscribe = [], core.subscribe

    def fails(card, run_card=None):
        raise core.LaunchError("the notify+wake subscription did not read back")

    monkeypatch.setattr(core, "subscribe", fails)
    with pytest.raises(core.LaunchError):
        post(made=made.append)
    monkeypatch.setattr(core, "subscribe", subscribe)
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


def test_drop_by_key_finds_a_card_whose_post_stopped_after_the_create(monkeypatch):
    def dies(card, run_card=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(core, "subscribe", dies)
    with pytest.raises(KeyboardInterrupt):
        post()
    card = cards.drop("k")
    assert cards.status(card) == "archived" and titles() == ["Title"]


def test_drop_by_key_with_no_card_leaves_none_open_and_tells_nobody():
    """The caller stopped after it saved the key and before the post: only `create` looks a key up, so one is made."""
    card = cards.drop("k")
    assert cards.status(card) == "archived" and titles() == ["Ended notice"] and subs(card) == []


@pytest.mark.parametrize("purpose, fields, thread", [
    (cards.ASK, {"state": "open"}, "790"),
    (cards.ASK, {"state": "open", "resolved_at": 1.0}, None),
    (cards.TELL, {"state": "closing"}, None),
    (cards.TELL_AND_WAKE, {"state": "closed"}, None),
    (cards.WAKE, {"state": "closed"}, "790")])  # no ping to refuse: the coordinator's turn stays in the run's thread
def test_a_ping_never_goes_to_a_closed_topic(purpose, fields, thread):
    topic(**fields)
    assert [t for _, t in subs(post(purpose)[0])] == [thread]


def test_a_card_about_no_run_goes_to_the_main_chat():
    assert subs(post(run_card=None)[0]) == [("notify+wake", None)]


@pytest.mark.parametrize("module", ["cards", "events", "decisions", "intake", "hold", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)
