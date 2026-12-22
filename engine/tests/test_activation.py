"""An activation lives in run.json ("activation"), and the blocked list comes from the records."""
import json

import pytest

from muster import config, core, decisions, inbox, launcher, progress, runs, states
from tests import stored
from tests.test_inbox import home, run  # noqa: F401 - home: fixture

URL = "https://github.com/o/r/pull/7"
TEXT = "Merged; activation not verified.\nrestart the service"
TITLE = "Activate · T (PR #7)"
ROW = {"card": "t_1:activation", "title": TITLE, "block_kind": "needs_input",
       "reason": f"Merged; activation not verified.\n{URL}\nrestart the service", "run_card": "t_1"}


def merge(head="h1", kind="steps"):
    decisions.record_activation("t_1", kind, TEXT, URL, head, TITLE)


def kept():
    return runs.load("t_1").get("activation")


def blocked(capsys):
    return json.loads(run(capsys, "decisions", "list", "--json")[1])["blocked"]


@pytest.fixture
def proof(tmp_path):
    file = tmp_path / "evidence.md"
    file.write_text("- curl /health: 200\n")
    return str(file)


def test_a_handoff_writes_the_activation_and_a_repeat_keeps_it(home, capsys, proof):  # noqa: F811
    stored.make("t_1", {})
    merge()
    act = kept()
    assert isinstance(act.pop("at"), float)
    assert act == {"kind": "steps", "text": TEXT, "url": URL, "head": "h1", "title": TITLE}
    assert run(capsys, "activated", "t_1", "--evidence", proof)[0] == 0
    merge()
    assert kept()["verified"] is True
    merge(kind="unknown")  # a repeat that reads the handoff another way: what the person recorded stays
    assert kept()["verified"] is True
    merge("h2")
    assert kept()["head"] == "h2" and "verified" not in kept()
    decisions.record_activation("t_none", "steps", TEXT, URL, "h1", TITLE)  # no run.json: nothing, and no folder
    assert not runs.run_dir("t_none").exists()


def test_the_handoff_records_the_activation_and_makes_no_card(home):  # noqa: F811
    stored.make("t_1", {})
    progress.activity("t_1").mkdir(parents=True, exist_ok=True)
    decisions.create("build", "t_1", pr=URL, head="h0", activation="restart the service")
    assert decisions.handoff("t_1", "o/r", 7, "h0") == "steps" and kept()["text"] == \
        "Merged. Not confirmed live. Follow the steps below.\nrestart the service"
    assert (progress.activity("t_1") / "activation").read_text() == "steps"
    assert decisions.handoff("t_1", "o/r", 7, "h1") == "unknown"
    assert (kept()["kind"], kept()["head"], kept()["url"]) == ("unknown", "h1", URL)
    decisions.create("build", "t_1", pr=URL, head="h2", activation="none: documentation only.")
    assert decisions.handoff("t_1", "o/r", 7, "h2") == "none"
    assert (kept()["kind"], kept()["text"], kept()["head"]) == ("none", "documentation only", "h2")


def test_an_activation_that_is_not_verified_is_a_row_of_blocked(home, capsys):  # noqa: F811
    stored.make("t_1", {})
    merge()
    assert blocked(capsys) == [ROW]
    stored.put("t_1", "gone")
    assert blocked(capsys) == [ROW]
    merge(kind="none")
    assert kept()["kind"] == "none" and blocked(capsys) == []
    stored.make("t_1", {"title": "T"}, "working")
    stored.block("t_1", "capability", "no window")
    merge()
    assert blocked(capsys) == [{"card": "t_1", "title": "T", "block_kind": "capability", "reason": "no window"}, ROW]


@pytest.mark.parametrize("unverified", [False, True])
def test_muster_activated_records_the_evidence_and_ends_the_row(home, capsys, proof, unverified):  # noqa: F811
    stored.make("t_1", {})
    merge()
    # an older muster's card for an activation, named in its activity file: left as it is
    old = stored.old_card("t_0000ac01", "blocked", key="muster-activate:t_1:h1", text="activate")
    path = config.data_dir() / "cards" / "muster" / f"{old}.json"
    before = path.read_bytes()
    progress.activity("t_1").mkdir(parents=True, exist_ok=True)
    progress.touch("t_1", "activation", f"steps {old}")
    code, out, _ = run(capsys, "activated", "t_1", "--evidence", proof, *(["--unverified"] if unverified else []))
    assert code == 0 and json.loads(out) == {"card": "t_1", "activation": "reported" if unverified else "verified"}
    assert kept()["verified"] is not unverified and kept()["evidence"] == "- curl /health: 200"
    assert isinstance(kept()["verified_at"], float) and blocked(capsys) == []
    assert path.read_bytes() == before
    assert run(capsys, "activated", "t_1", "--evidence", proof)[0] == 0  # a report can be verified later
    assert kept()["verified"] is True
    code, _, err = run(capsys, "activated", "t_1", "--evidence", proof, "--unverified")  # a report never replaces a check
    assert code == 1 and "already verified" in err and kept()["verified"] is True


def test_muster_activated_refuses(home, capsys, tmp_path, proof, monkeypatch):  # noqa: F811
    path = runs.run_dir("t_1") / "run.json"

    def refused(code, *argv):
        before = path.read_text()
        got, out, err = run(capsys, "activated", *argv)
        assert got == code and not out and err.startswith("muster activated: ") and path.read_text() == before

    stored.make("t_1", {})
    refused(1, "t_1", "--evidence", proof)
    merge(kind="none")
    refused(1, "t_1", "--evidence", proof)
    merge()
    empty = tmp_path / "empty"
    empty.write_text(" \n")
    refused(2, "t_1", "--evidence", str(tmp_path / "missing"))
    refused(2, "t_1", "--evidence", str(empty))
    for unknown in ("t_2", "t_1:activation"):
        refused(1, unknown, "--evidence", proof)
        assert not runs.run_dir(unknown).exists()
    with monkeypatch.context() as patch:
        patch.setenv("MUSTER_PANE", "1")
        refused(2, "t_1", "--evidence", proof)

    def busy(card, wait=0):
        raise launcher.LaunchFailure("busy", "held")
    with monkeypatch.context() as patch:
        patch.setattr(states, "lock", busy)
        refused(1, "t_1", "--evidence", proof)
    stored.make("t_3", {})
    (runs.run_dir("t_3") / "run.json").write_text("[]")
    refused(1, "t_3", "--evidence", proof)


def failed(name="t_9", **extra):
    core.save_json(core.intake_dir() / name / "start-failed.json", {
        "card": name, "repo": "o/r", "issue": 7, "title": "Add a page", "event": 1, "what": "run start",
        "reason": "no window. To retry: ...", **extra})


def test_a_start_that_failed_is_a_row_of_blocked_until_a_run_takes_it(home, capsys):  # noqa: F811
    failed()
    row = {"card": "t_9", "title": "Add a page", "block_kind": "capability", "reason": "no window. To retry: ..."}
    assert blocked(capsys) == [row]
    stored.make("t_hand", {"repo": "O/r", "issue": 7}, "working")  # muster launch --issue 7, by hand: another card
    assert blocked(capsys) == []
    stored.put("t_hand", "gone")
    assert blocked(capsys) == [row]
    stored.make("t_9", {})
    assert blocked(capsys) == []


def test_a_bad_record_hides_no_other_row(home):  # noqa: F811
    stored.make("t_1", {})
    merge()
    failed()
    for name, text in (("t_0a", "{not json"), ("t_0b", "[]"), ("t_0c", '{"role": "coder", "activation": "x"}'),
                       ("t_0d", '{"role": "coder", "activation": {"kind": "steps", "url": "u", "text": 5}}')):
        runs.run_dir(name).mkdir(parents=True)
        (runs.run_dir(name) / "run.json").write_text(text)
    for name, text in (("t_0e", "{not json"), ("t_0f", "[]"), ("t_0g", '{"card": 5}')):
        (core.intake_dir() / name).mkdir(parents=True)
        (core.intake_dir() / name / "start-failed.json").write_text(text)
    failed("t_0h", repo=None, issue=None)  # no issue to look for: still a row
    assert [r["card"] for r in inbox.blocked()] == ["t_1:activation", "t_0h", "t_9"]
