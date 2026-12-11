"""A blocked small job asks: its coder's BLOCKED.md becomes a held question, and the human's answer reaches the pane (#436)."""

import json
import time

import pytest

from muster import adhoc, core, decisions, gateway, runs, states, status
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import CARD, board, calls, run1  # noqa: F401 - board, run1: fixtures

NOTE = ("Doing: the parser\nStuck on: two readers disagree\n"
        "Need: pick one: A) keep both, B) drop the old, C) ask upstream\n")


def asked(board, coder, monkeypatch):  # noqa: F811 - board, coder: fixtures
    """The coder wrote a note and stopped, and the idle clock ran out: the request is open."""
    monkeypatch.setattr(core, "display", lambda text, prose=False: text)
    (coder["tree"] / "BLOCKED.md").write_text(NOTE)
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    board["agent"] = "idle"
    runs.flush()
    idle = coder["dir"] / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - adhoc.IDLE_AFTER - 1}))
    runs.flush()
    runs.flush()


def blocked(status_=None):
    return [r for r in decisions.for_run_card(CARD, "question")
            if r["questions"][0]["header"] == adhoc.BLOCKED_HEADER and status_ in (None, r["status"])]


def answer(req, value):
    """What muster decisions answer does for one question."""
    decisions.answer_part(req["id"], 0, gateway.shape(req, 0, value), 1, lambda parts: gateway.compose(req, parts))


@pytest.fixture
def typed(monkeypatch):
    sent = []
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: sent.append(text))
    return sent


def test_a_blocked_coder_that_stops_opens_one_held_question_with_the_whole_note(board, coder, monkeypatch):
    asked(board, coder, monkeypatch)
    runs.flush()  # never two
    [req] = blocked("open")
    assert states.stored(CARD)["name"] == "asking" and req["held"] and req["kind"] == "question"
    text = req["questions"][0]["text"]
    assert all(line in text for line in ("Doing: the parser", "Stuck on: two readers disagree", "A) keep both",
                                         "B) drop the old", "C) ask upstream"))
    assert [o["label"] for o in req["questions"][0]["options"]] == ["Stop"] and req["choices"] == [["Stop"]]
    monkeypatch.setattr(status, "cards", lambda comments=True: [{"id": CARD, "title": "Fix the thing", "status": "ready"}])
    assert req["id"] in [r["id"] for r in status.snapshot()["requests"]]


def test_a_typed_answer_reaches_the_pane_and_the_run_goes_back_to_work(board, coder, typed, monkeypatch):
    asked(board, coder, monkeypatch)
    [req] = blocked("open")
    answer(req, "Take A")
    runs.flush()
    assert typed == ["Take A"] and states.stored(CARD)["name"] == "working"
    assert [r["status"] for r in blocked()] == ["done"] and not runs.wait_card(runs.run_dir(CARD))


def test_stop_archives_the_run_and_types_nothing(board, coder, typed, monkeypatch):
    asked(board, coder, monkeypatch)
    [req] = blocked("open")
    answer(req, "Stop")
    runs.flush()
    assert typed == [] and states.stored(CARD)["name"] == "gone" and board["cards"][CARD] == "archived"
    assert [r["status"] for r in blocked()] == ["done"]


def test_an_answer_the_pane_cannot_take_asks_again_with_the_reason(board, coder, monkeypatch):
    asked(board, coder, monkeypatch)
    [req] = blocked("open")
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: "Not sent: the agent's session is gone")
    answer(req, "Take A")
    runs.flush()
    runs.flush()
    [again] = blocked("open")
    assert again["id"] != req["id"] and states.stored(CARD)["name"] == "asking"
    assert again["questions"][0]["text"].startswith("**Not sent: the agent's session is gone.**")
    assert decisions.load(req["id"])["status"] == "done"


def test_a_run_that_left_asking_another_way_keeps_no_request(board, coder, monkeypatch):
    asked(board, coder, monkeypatch)
    from tests.test_runs import fire
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # the human typed in the pane
    runs.flush()
    assert states.stored(CARD)["name"] == "working" and [r["status"] for r in blocked()] == ["stale"]
