import json
import os

import pytest

from muster import carries, config, inbox, launcher, runs, states
from tests import stored


@pytest.fixture
def home(standalone_home):
    config.load_file()
    return standalone_home


def activation(card_id="t_1"):
    return runs.load(card_id).get("activation")


def test_a_blocked_activate_card_becomes_the_runs_activation(home):
    stored.make("t_1", {})
    text = "Merged; activation not verified.\nhttps://github.com/o/r/pull/7\nrestart"
    stored.old_card("t_0000ca01", "blocked", key="muster-activate:t_1:h1", text=text, kind="needs_input",
                    title="muster-activate:t_1:h1")
    carries.carry()
    act = activation()
    assert (act["kind"], act["head"], act["title"], act["text"]) == ("steps", "h1", "muster-activate:t_1:h1", text)
    row = next(r for r in inbox.blocked() if r["card"] == "t_1:activation")
    assert row["reason"] == text  # url is None: the text is shown as it is


def test_an_activation_unknown_text_is_kind_unknown_and_a_full_access_run_is_carried(home):
    path = runs.run_dir("t_2") / "run.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"repo": "o/r", "title": "T"}))  # no role: a Full access run
    stored.old_card("t_0000ca01", "blocked", key="muster-activate:t_2:h9", text="Activation unknown: check it", kind="needs_input")
    carries.carry()
    assert activation("t_2")["kind"] == "unknown"


def test_a_done_activate_card_and_a_card_with_no_run_are_not_carried(home):
    stored.make("t_1", {})
    stored.old_card("t_0000ca01", "done", key="muster-activate:t_1:h1")
    stored.old_card("t_0000ca02", "blocked", key="muster-activate:t_9:h1", text="Merged", kind="needs_input")
    carries.carry()
    assert activation() is None and not (runs.run_dir("t_9") / "run.json").exists()


def test_the_newest_live_review_card_becomes_the_review_that_is_due(home):
    stored.make("t_1", {})
    stored.old_card("t_0000ca02", key="review:t_1:h1", created_at=1)
    stored.old_card("t_0000ca01", key="review:t_1:h2:2", created_at=2)
    stored.old_card("t_0000ca03", "archived", key="review:t_1:h0", created_at=3)
    carries.carry()
    assert runs.load("t_1")["review_due"] == {"head": "h2", "cycle": 2}


def test_a_gone_run_gets_no_review_that_is_due(home):
    stored.make("t_1", {}, name="gone")
    stored.old_card("t_0000ca01", key="review:t_1:h1")
    carries.carry()
    assert "review_due" not in runs.load("t_1")


def test_the_carry_runs_once(home):
    stored.make("t_1", {})
    stored.old_card("t_0000ca01", "blocked", key="muster-activate:t_1:h1", text="Merged", kind="needs_input")
    carries.carry()
    assert (config.data_dir() / carries.CARRIED).exists()
    stored.old_card("t_0000ca02", "blocked", key="muster-activate:t_1:h2", text="Merged again", kind="needs_input")
    carries.carry()
    assert activation()["head"] == "h1"


def test_an_activation_the_run_already_has_is_not_written_over(home):
    stored.make("t_1", {})
    states.keep("t_1", "activation", {"kind": "steps", "text": "new", "head": "h2"})
    stored.old_card("t_0000ca01", "blocked", key="muster-activate:t_1:h1", text="old", kind="needs_input")
    carries.carry()
    assert activation()["text"] == "new"


def test_a_busy_run_keeps_the_carry_for_the_next_flush(home, monkeypatch):
    stored.make("t_1", {})
    stored.old_card("t_0000ca01", "blocked", key="muster-activate:t_1:h1", text="Merged", kind="needs_input")

    def busy(run_card, wait=0):
        raise launcher.LaunchFailure("busy", "busy")

    with monkeypatch.context() as m:
        m.setattr(states, "lock", busy)
        carries.carry()
    assert not (config.data_dir() / carries.CARRIED).exists() and activation() is None
    carries.carry()
    assert (config.data_dir() / carries.CARRIED).exists() and activation()["head"] == "h1"


def test_a_second_try_brings_back_no_review_that_ended_meanwhile(home, monkeypatch):
    stored.make("t_1", {})
    stored.make("t_2", {})
    stored.old_card("t_0000ca01", key="review:t_1:h1")
    stored.old_card("t_0000ca02", key="review:t_2:h1")
    lock = states.lock

    def busy(run_card, wait=0):
        if run_card == "t_2":
            raise launcher.LaunchFailure("busy", "busy")
        return lock(run_card, wait)

    with monkeypatch.context() as m:
        m.setattr(states, "lock", busy)
        carries.carry()
    states.end_due("t_1")  # its card is not archived yet
    carries.carry()
    assert runs.load("t_1")["review_due"] is None and runs.load("t_2")["review_due"]["head"] == "h1"


def test_a_run_record_that_is_no_json_does_not_hold_the_carry(home):
    (runs.run_dir("t_1")).mkdir(parents=True)
    (runs.run_dir("t_1") / "run.json").write_text("{")
    stored.old_card("t_0000ca01", key="review:t_1:h1")
    carries.carry()
    assert (config.data_dir() / carries.CARRIED).exists()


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


def test_all_left_reads_every_folder_oldest_first_and_skips_what_is_no_card():
    stored.old_card("t_0000ca01", created_at=2)
    stored.old_card("t_0000ca02", created_at=1, folder="other")
    stored.old_card("t_0000ca03", "archived")
    folder = config.data_dir() / "cards" / "muster"
    (folder / "t_0000ca09.json").write_text('{"id": "t_0000ca09"}')
    (folder / "t_0000ca0a.json").write_text('{"id": "t_0000ca0a", "created_at": "x"}')
    (folder / "t_0000ca0b.json").write_text("{")
    assert [c["id"] for c in carries.all_left()] == ["t_0000ca02", "t_0000ca01"]


def test_all_left_skips_a_card_file_it_cannot_read():
    stored.old_card("t_0000ca01")
    path = config.data_dir() / "cards" / "muster" / f"{stored.old_card('t_0000ca02')}.json"
    os.chmod(path, 0)
    try:
        if os.access(path, os.R_OK):
            pytest.skip("this user reads every file")
        assert [c["id"] for c in carries.all_left()] == ["t_0000ca01"]
    finally:
        os.chmod(path, 0o600)


def uncarried(card):
    """The run.json of a run made before the change: it has no key "carried"."""
    path = runs.run_dir(card) / "run.json"
    rec = json.loads(path.read_text())
    del rec["carried"]
    path.write_text(json.dumps(rec))


def test_a_sandboxed_run_with_no_old_card_is_carried_at_once():
    stored.make("t_0000ca03", {})
    uncarried("t_0000ca03")
    states.carry("t_0000ca03")
    assert runs.load("t_0000ca03")["carried"] is True and "blocked" not in runs.load("t_0000ca03")


def test_a_blocked_old_card_gives_its_kind_and_last_comment():
    stored.make("t_0000ca04", {}, "working")
    uncarried("t_0000ca04")
    stored.old_card("t_0000ca04", "blocked", text="need a key", kind="capability")
    states.carry("t_0000ca04")
    assert states.blocked("t_0000ca04") == {"kind": "capability", "text": "need a key"}
    assert runs.load("t_0000ca04")["carried"] is True
