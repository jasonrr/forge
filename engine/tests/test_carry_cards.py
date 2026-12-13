import json
import os

import pytest

from muster import cards, carries, config, files_backend, inbox, launcher, runs, states
from tests import stored
from tests.test_inbox import card, home, left  # noqa: F401 - the fixture


def block(key, text, status="ready"):
    made = card(key, status)
    if status == "ready":
        left(made, "blocked", text, "needs_input")
    return made


def later(made, seconds):
    path = files_backend.root(config.settings["board"]) / f"{made['id']}.json"
    rec = json.loads(path.read_text())
    path.write_text(json.dumps({**rec, "created_at": rec["created_at"] + seconds}))


def activation(card_id="t_1"):
    return runs.load(card_id).get("activation")


def test_a_blocked_activate_card_becomes_the_runs_activation(home):  # noqa: F811
    stored.make("t_1", {})
    text = "Merged; activation not verified.\nhttps://github.com/o/r/pull/7\nrestart"
    block("muster-activate:t_1:h1", text)
    cards.carry()
    act = activation()
    assert (act["kind"], act["head"], act["title"], act["text"]) == ("steps", "h1", "muster-activate:t_1:h1", text)
    row = next(r for r in inbox.blocked() if r["card"] == "t_1:activation")
    assert row["reason"] == text  # url is None: the text is shown as it is


def test_an_activation_unknown_text_is_kind_unknown_and_a_full_access_run_is_carried(home):  # noqa: F811
    path = runs.run_dir("t_2") / "run.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"repo": "o/r", "title": "T"}))  # no role: a Full access run
    block("muster-activate:t_2:h9", "Activation unknown: check it")
    cards.carry()
    assert activation("t_2")["kind"] == "unknown"


def test_a_done_activate_card_and_a_card_with_no_run_are_not_carried(home):  # noqa: F811
    stored.make("t_1", {})
    card("muster-activate:t_1:h1", "done")
    block("muster-activate:t_9:h1", "Merged")
    cards.carry()
    assert activation() is None and not (runs.run_dir("t_9") / "run.json").exists()


def test_the_newest_live_review_card_becomes_the_review_that_is_due(home):  # noqa: F811
    stored.make("t_1", {})
    for age, key in enumerate(["review:t_1:h1", "review:t_1:h2:2"]):
        later(card(key), age)  # the board counts whole seconds: set the order
    old = card("review:t_1:h0")
    files_backend.call(config.settings["board"], ["archive", old["id"]])
    cards.carry()
    assert runs.load("t_1")["review_due"] == {"head": "h2", "cycle": 2}


def test_a_gone_run_gets_no_review_that_is_due(home):  # noqa: F811
    stored.make("t_1", {}, name="gone")
    card("review:t_1:h1")
    cards.carry()
    assert "review_due" not in runs.load("t_1")


def test_the_carry_runs_once(home):  # noqa: F811
    stored.make("t_1", {})
    block("muster-activate:t_1:h1", "Merged")
    cards.carry()
    assert (config.data_dir() / cards.CARRIED).exists()
    block("muster-activate:t_1:h2", "Merged again")
    cards.carry()
    assert activation()["head"] == "h1"


def test_an_activation_the_run_already_has_is_not_written_over(home):  # noqa: F811
    stored.make("t_1", {})
    states.keep("t_1", "activation", {"kind": "steps", "text": "new", "head": "h2"})
    block("muster-activate:t_1:h1", "old")
    cards.carry()
    assert activation()["text"] == "new"


def test_a_busy_run_keeps_the_carry_for_the_next_flush(home, monkeypatch):  # noqa: F811
    stored.make("t_1", {})
    block("muster-activate:t_1:h1", "Merged")

    def busy(run_card, wait=0):
        raise launcher.LaunchFailure("busy", "busy")

    with monkeypatch.context() as m:
        m.setattr(states, "lock", busy)
        cards.carry()
    assert not (config.data_dir() / cards.CARRIED).exists() and activation() is None
    cards.carry()
    assert (config.data_dir() / cards.CARRIED).exists() and activation()["head"] == "h1"


def test_a_second_try_brings_back_no_review_that_ended_meanwhile(home, monkeypatch):  # noqa: F811
    stored.make("t_1", {})
    stored.make("t_2", {})
    card("review:t_1:h1")
    card("review:t_2:h1")
    lock = states.lock

    def busy(run_card, wait=0):
        if run_card == "t_2":
            raise launcher.LaunchFailure("busy", "busy")
        return lock(run_card, wait)

    with monkeypatch.context() as m:
        m.setattr(states, "lock", busy)
        cards.carry()
    states.end_due("t_1")  # its card is not archived yet
    cards.carry()
    assert runs.load("t_1")["review_due"] is None and runs.load("t_2")["review_due"]["head"] == "h1"


def test_a_run_record_that_is_no_json_does_not_hold_the_carry(home):  # noqa: F811
    (runs.run_dir("t_1")).mkdir(parents=True)
    (runs.run_dir("t_1") / "run.json").write_text("{")
    card("review:t_1:h1")
    cards.carry()
    assert (config.data_dir() / cards.CARRIED).exists()


def test_left_reads_an_old_card_of_any_folder():
    stored.old_card("t_0000aa01", "archived", folder="other")
    assert carries.left("t_0000aa01")["status"] == "archived" and carries.left("t_0000aa02") is None


def test_left_reads_only_an_id_of_the_old_shape():
    folder = config.data_dir() / "cards" / "muster"
    folder.mkdir(parents=True)
    (folder / "t_wait1.json").write_text("{}")
    (config.data_dir() / "x.json").write_text("{}")
    assert carries.left("t_wait1") is None and carries.left("../x") is None


def test_left_raises_when_a_card_file_cannot_be_read():
    path = config.data_dir() / "cards" / "muster" / f"{stored.old_card('t_0000aa03')}.json"
    os.chmod(path, 0)
    try:
        if os.access(path, os.R_OK):
            pytest.skip("this user reads every file")
        with pytest.raises(OSError):
            carries.left("t_0000aa03")
    finally:
        os.chmod(path, 0o600)
