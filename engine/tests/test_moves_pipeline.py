"""The pipeline's steps change a plan run only through states.move: after every pipeline.advance the stored state is the
state its records read (computed as conftest's look does), and no move is left half done."""


import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.effects as effects
import muster.pipeline as pipeline
import muster.publish as publish
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests import steps, stored
from tests.test_orchestrator_build import asked, concluded, executes, yb  # noqa: F401 - yb is a fixture
from tests.test_orchestrator_hold import answers
from tests.test_pipeline_branch import br, passing, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_bug import asked as root_asked
from tests.test_pipeline_bug import bug  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, advance, answer, pipe, requests, settle, state, stuck  # noqa: F401 - pipe is a fixture
from tests.test_pipeline_runs import launch
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, board, clone, run1  # noqa: F401 - fixtures
from tests.test_state_walk import yship  # noqa: F401 - fixture


def same(card):
    stored = runs.load(card)["state"]
    assert stored["next"] is None, stored
    facts = states.facts(states.read(card))
    assert states.fits(stored["name"], facts), (stored, facts)
    return stored["name"]


@pytest.fixture(autouse=True)
def compared(monkeypatch):
    """Every pipeline.advance of a test here ends with records that fit the stored state."""
    real = pipeline.advance

    def advance_(run):
        try:
            return real(run)
        finally:
            same(run["card"])
    monkeypatch.setattr(pipeline, "advance", advance_)


def test_a_launch_stores_working(pipe):
    assert same(pipe["card"]) == "working" and runs.load(pipe["card"])["state"]["count"] == 1


def test_a_failed_launch_stores_launch_failed_and_recover_stores_working(board, clone, srt, tmp_path, monkeypatch):
    begin = pipeline.begin
    monkeypatch.setattr(pipeline, "begin", lambda run, state: (_ for _ in ()).throw(core.CommandError("herdr down")))
    with pytest.raises(core.LaunchError):
        launch(clone, tmp_path)
    [card] = board["made"]
    assert same(card) == "launch-failed"
    monkeypatch.setattr(pipeline, "begin", begin)
    assert adhoc.recover(card) == 0
    assert same(card) == "working"


def test_a_stop_asks_and_a_retry_works_again(pipe):
    stuck(pipe)
    assert same(pipe["card"]) == "asking"
    answer(pipe, "Retry")
    advance(pipe)
    assert same(pipe["card"]) == "working" and state(pipe)["request"] is None


def test_a_skip_works_on_with_the_next_task(pipe):
    stuck(pipe)
    answer(pipe, "Skip")
    advance(pipe)
    assert same(pipe["card"]) == "working" and state(pipe)["at"] == 1


def test_stop_the_pipeline_stops_the_run(pipe, monkeypatch):
    from tests.test_pipeline_loop import draft_pr

    stuck(pipe)
    draft_pr(pipe, monkeypatch)
    answer(pipe, "Stop the pipeline")
    advance(pipe)
    assert same(pipe["card"]) == "stopped" and state(pipe)["step"] == "stopped"


def test_conclude_finishes_the_run(br):
    to_conclude(br)
    br["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    settle(br)
    assert same(br["card"]) == "finished" and state(br)["step"] is None
    assert states.blocked(br["card"]) is None


def test_a_skip_at_conclude_finishes_the_run_skipped(br, monkeypatch):
    monkeypatch.setattr(publish, "view", lambda run, fields: (PR, {"isDraft": True}))
    to_conclude(br)
    monkeypatch.setattr(pipeline, "record", lambda run, state: (_ for _ in ()).throw(pipeline.Unpushed("a push failed")))
    passing(br)
    settle(br)
    assert same(br["card"]) == "asking"
    answer(br, "Skip")
    advance(br)
    assert same(br["card"]) == "finished-skipped"


def test_at_yolo_a_clean_finish_decides_the_merge_then_finishes(yb):
    concluded(yb)
    assert same(yb["card"]) == "deciding-merge" and state(yb)["step"] == "deciding-merge"
    advance(yb)
    answers(yb, 1, choice="nothing", reason="fine as it is")
    advance(yb)
    assert same(yb["card"]) == "finished"


def test_at_yolo_the_agent_s_merge_is_merging_then_merged(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    executes(yb, monkeypatch, "merged")
    advance(yb)
    assert same(yb["card"]) == "merged"


class Died(BaseException):
    """muster's process ends here: no except Exception runs."""


def test_a_skip_by_the_orchestrator_at_conclude_keeps_who_skipped(br, monkeypatch):
    monkeypatch.setattr(publish, "view", lambda run, fields: (PR, {"isDraft": True}))
    to_conclude(br)
    monkeypatch.setattr(pipeline, "record", lambda run, state: (_ for _ in ()).throw(pipeline.Unpushed("a push failed")))
    passing(br)
    settle(br)
    [req] = [r for r in requests(br) if r["status"] == "open"]
    decisions.transition(req["id"], ("open",), "answered", answer={"q": "Skip"}, answered_by="orchestrator")
    advance(br)
    assert same(br["card"]) == "finished-skipped" and state(br)["skipped_by"] == pipeline.WHO


@pytest.mark.parametrize("choice, outcome", [("Record it", "recorded"), ("Dismiss it", "dismissed")])
def test_ending_a_root_cause_closes_saved_step_sessions(bug, monkeypatch, choice, outcome):
    [debugger] = state(bug)["sessions"]
    root_asked(bug)
    steps.save(bug["card"], {**state(bug), "sessions": [debugger]})
    closed = []
    monkeypatch.setattr(pipeline, "close_tabs", lambda r, sessions, **kw: closed.extend(sessions))
    monkeypatch.setattr(publish, "open_issue", lambda *a: ("https://issue", True))
    answer(bug, choice)
    advance(bug)
    assert closed == [debugger] and state(bug)["sessions"] == []
    assert same(bug["card"]) == outcome and state(bug)["step"] is None


def test_fix_it_saves_the_design_in_its_move_before_the_plan_starts(bug, monkeypatch):
    root_asked(bug)
    answer(bug, "Fix it")
    monkeypatch.setattr(pipeline, "goto", lambda run, state, step: (_ for _ in ()).throw(Died()))
    with pytest.raises(Died):
        advance(bug)
    s = state(bug)
    assert s["design"] == s["bug"] and s["note"] is None and s["request"] is None


def set_blocked(card, status, **args):
    effects.EFFECTS["set_blocked"][1](card, {"status": status, **args}, 1)


def test_set_blocked_blocked_on_an_active_run_sets_the_block_once(run1, board, monkeypatch):
    set_blocked(CARD, "blocked", kind="capability", text="need a key")
    assert runs.load(CARD)["blocked"] == {"kind": "capability", "text": "need a key"}
    saves = []
    monkeypatch.setattr(runs, "save_key", lambda *a: saves.append(a))
    set_blocked(CARD, "blocked", kind="capability", text="need a key")
    assert saves == []


def test_set_blocked_blocked_on_a_finished_run_sets_no_block(run1, board):
    stored.put(CARD, "finished")
    set_blocked(CARD, "blocked", text="why")
    assert "blocked" not in runs.load(CARD)


@pytest.mark.parametrize("status", ["ready", "done", "archived"])
def test_set_blocked_other_statuses_clear_the_block(run1, board, status):
    stored.block(CARD)
    set_blocked(CARD, status, text="s")
    assert not states.blocked(CARD)


def test_set_blocked_on_a_card_with_no_run_json_writes_no_file(board, tmp_path):
    set_blocked("t_intake", "blocked", text="why")
    assert not (runs.run_dir("t_intake") / "run.json").exists()


def test_at_yolo_the_agent_s_send_back_stores_revising(yship):
    """deciding-merge > revising, through states.move (a row of MOVES)."""
    asked(yship)
    answers(yship, 1, choice="send-back", note="rename x", reason="a name")
    advance(yship)
    assert same(yship["card"]) == "revising"
