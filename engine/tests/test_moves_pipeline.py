"""The pipeline's steps change a plan run only through states.move: after every pipeline.advance the stored state is the
state its records read (computed as conftest's look does), and no move is left half done."""


import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.effects as effects
import muster.events as events
import muster.pipeline as pipeline
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests import stored
from tests.test_orchestrator_build import asked, concluded, executes, yb  # noqa: F401 - yb is a fixture
from tests.test_orchestrator_hold import answers
from tests.test_pipeline_branch import br, passing, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_bug import asked as root_asked
from tests.test_pipeline_bug import bug  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, advance, answer, pipe, requests, settle, state, stuck  # noqa: F401 - pipe is a fixture
from tests.test_pipeline_runs import launch
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, board, calls, clone, run1  # noqa: F401 - fixtures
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
    [card] = board["cards"]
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


def test_stop_the_pipeline_stops_the_run(pipe):
    stuck(pipe)
    answer(pipe, "Stop the pipeline")
    advance(pipe)
    assert same(pipe["card"]) == "stopped" and state(pipe)["step"] == "stopped"


def test_conclude_finishes_the_run(br):
    to_conclude(br)
    br["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    settle(br)
    assert same(br["card"]) == "finished" and state(br)["step"] == "finished"
    assert states.blocked(br["card"]) is None and calls(br["board"], "complete") == []


def test_a_skip_at_conclude_finishes_the_run_skipped(br, monkeypatch):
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
    assert same(yb["card"]) == "deciding-merge"
    advance(yb)
    answers(yb, 1, choice="nothing", reason="fine as it is")
    advance(yb)
    assert same(yb["card"]) == "finished"


def test_at_yolo_the_agent_s_merge_is_merging_then_merged(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    executes(yb, monkeypatch, "✅ Merged by itself\nx")
    advance(yb)
    assert same(yb["card"]) == "merged"


class Died(BaseException):
    """muster's process ends here: no except Exception runs."""


def test_a_skip_by_the_orchestrator_at_conclude_keeps_who_skipped(br, monkeypatch):
    to_conclude(br)
    monkeypatch.setattr(pipeline, "record", lambda run, state: (_ for _ in ()).throw(pipeline.Unpushed("a push failed")))
    passing(br)
    settle(br)
    [req] = [r for r in requests(br) if r["status"] == "open"]
    decisions.transition(req["id"], ("open",), "answered", answer={"q": "Skip"}, answered_by="orchestrator")
    advance(br)
    assert same(br["card"]) == "finished-skipped" and state(br)["skipped_by"] == pipeline.WHO


def test_fix_it_saves_the_design_in_its_move_before_the_plan_starts(bug, monkeypatch):
    root_asked(bug)
    answer(bug, "Fix it")
    monkeypatch.setattr(pipeline, "goto", lambda run, state, step: (_ for _ in ()).throw(Died()))
    with pytest.raises(Died):
        advance(bug)
    s = state(bug)
    assert s["design"] == s["bug"] and s["note"] is None and s["request"] is None


@pytest.mark.parametrize("now, archives", [("ready", 1), ("blocked", 1), ("archived", 0), ("no such task", 0)])
def test_set_card_writes_the_card_for_an_archive_only(monkeypatch, now, archives):
    called = []

    def status(card):
        if now == "no such task":
            raise core.CommandError("no such task: t_1")
        return now
    monkeypatch.setattr(events, "status", status)
    monkeypatch.setattr(core, "kanban", lambda *a, **kw: called.append(a))
    for to in ("ready", "done", "blocked"):
        set_card("t_1", to, text="s")
    assert called == []
    set_card("t_1", "archived")
    assert called == [("archive", "t_1")] * archives


def set_card(card, status, **args):
    effects.EFFECTS["set_card"][1](card, {"status": status, **args}, 1)


def test_set_card_blocked_on_an_active_run_sets_the_block_once(run1, board, monkeypatch):
    board["cards"][CARD] = "ready"
    set_card(CARD, "blocked", kind="capability", text="need a key")
    assert runs.load(CARD)["blocked"] == {"kind": "capability", "text": "need a key"}
    saves = []
    monkeypatch.setattr(runs, "save_key", lambda *a: saves.append(a))
    set_card(CARD, "blocked", kind="capability", text="need a key")
    assert saves == []


def test_set_card_blocked_on_a_finished_run_sets_no_block(run1, board):
    stored.put(CARD, "finished")
    board["cards"][CARD] = "done"
    set_card(CARD, "blocked", text="why")
    assert "blocked" not in runs.load(CARD)


@pytest.mark.parametrize("status", ["ready", "done", "archived"])
def test_set_card_other_statuses_clear_the_block(run1, board, status):
    stored.block(CARD)
    set_card(CARD, status, text="s")
    assert not states.blocked(CARD)


def test_set_card_on_a_card_with_no_run_json_writes_no_file(board, tmp_path):
    board["cards"]["t_intake"] = "ready"
    set_card("t_intake", "blocked", text="why")
    assert not (runs.run_dir("t_intake") / "run.json").exists()


def test_at_yolo_the_agent_s_send_back_stores_revising(yship):
    """deciding-merge > revising, through states.move (a row of MOVES)."""
    asked(yship)
    answers(yship, 1, choice="send-back", note="rename x", reason="a name")
    advance(yship)
    assert same(yship["card"]) == "revising"
