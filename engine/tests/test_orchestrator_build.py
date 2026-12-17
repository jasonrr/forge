"""At yolo the run's orchestrator answers the Build question while the card is still ready: merge (only when muster's
own conditions hold), send back once, or leave the pull request to the coordinator and the human."""

import json
import os

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.effects as effects
import muster.pipeline as pipeline
import muster.publish as publish
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests import steps
from tests.test_decisions import rec_args, world  # noqa: F401
from tests.test_orchestrator_hold import Died, answers, dies, logged, orch  # noqa: F401
from tests.test_pipeline_branch import br, passing, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_loop import PR, advance, agents, answer, closed, pipe, run, settle, state, stop_sessions  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

GREEN = [{"__typename": "CheckRun", "name": "t", "status": "COMPLETED", "conclusion": "SUCCESS"}]


def at(p, mode):
    """The run's mode, as launch_run would have saved it (run.json's mode, which orchestrator.mode reads)."""
    r = run(p)
    r["mode"] = mode
    core.save_json(runs.run_dir(p["card"]) / "run.json", r)


@pytest.fixture
def yb(br, monkeypatch):
    at(br, "yolo")
    br["executed"] = []
    br["github"] = "OPEN"  # the pull request's state as the fake gh reads it; an exception is a gh that fails
    monkeypatch.setattr(pipeline, "reviewed_only", lambda run, state, head: True)
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, rec, text: None)

    def view(url, fields, env=None):
        if isinstance(br["github"], Exception):
            raise br["github"]
        return {"state": br["github"], "mergeStateStatus": "CLEAN", "statusCheckRollup": GREEN}
    monkeypatch.setattr(decisions, "view", view)
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})
    return br


def concluded(p):
    """The conclude step's flush: the pull request checked, the verdict saved (clean), then build or finished."""
    to_conclude(p)
    p["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    settle(p)


def executes(p, monkeypatch, result):
    """decisions.execute ends the request with result (decisions.ended_as): merged or delivered."""
    def execute(rid, boot=""):
        p["executed"].append(rid)
        if result == "merged":
            p["github"] = "MERGED"
        decisions.transition(rid, ("answered",), "done", **decisions.ended_as(result, f"ended {result}"))
    monkeypatch.setattr(decisions, "execute", execute)


def builds(p):
    return decisions.for_run_card(p["card"], "build")


def orchestrator_comments(p):
    return [text for marker, text in p["comments"] if marker == "orchestrator"]


def asked(p):
    """The conclude step, then the flush that puts the Build question to the orchestrator."""
    concluded(p)
    advance(p)


def test_build_waits_for_the_orchestrator(yb):
    concluded(yb)
    assert state(yb)["step"] == "build" and yb["completed"] == []
    assert states.standing(yb["card"]) == "active"
    advance(yb)
    assert orch(yb)["role"] == "orchestrator"
    question = (runs.run_dir(yb["card"]) / "orchestrator" / "question-1.md").read_text()
    assert PR in question and "h1" in question and "t: SUCCESS" in question


def test_merge(yb, monkeypatch):
    asked(yb)
    pane = orch(yb)["pane"]
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    executes(yb, monkeypatch, "merged")
    advance(yb)
    [req] = builds(yb)
    assert req["answer"] == {"action": "merge", "by": "orchestrator"} and yb["executed"] == [req["id"]]
    assert state(yb)["step"] == "finished" and yb["completed"] == [PR]
    assert pane in closed(yb)
    [comment] = orchestrator_comments(yb)
    assert "merge" in comment
    assert logged(yb)[-1]["applied"] is True
    advance(yb)
    assert len(builds(yb)) == 1


def test_merge_handed_back_is_not_logged_as_applied(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    monkeypatch.setattr(decisions, "execute", lambda rid, boot="":
                        decisions.handed_back(decisions.load(rid), "head changed"))
    advance(yb)
    assert {req["status"] for req in builds(yb)} == {"failed", "open"}
    assert logged(yb)[-1]["applied"] is False


def test_checks_still_running_wait_then_merge(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("wait", "its checks pass"))
    executes(yb, monkeypatch, "merged")
    advance(yb)
    assert state(yb)["step"] == "build" and state(yb)["merging"] and builds(yb) == []
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    advance(yb)
    assert len(builds(yb)) == 1 and state(yb)["step"] == "finished"


def test_checks_that_never_settle_leave_it_to_the_human(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("wait", "its checks pass"))
    advance(yb)
    monkeypatch.setattr(release, "WAIT_MAX", -1)
    advance(yb)
    assert builds(yb) == [] and state(yb)["step"] == "finished" and yb["completed"] == [PR]
    assert yb["waits"][-1]["key"] == f"{yb['card']}:pipeline:build"
    assert "its checks did not settle within" in yb["waits"][-1]["detail"]


def test_send_back_once(yb, monkeypatch):
    executes(yb, monkeypatch, "delivered")
    asked(yb)
    answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    advance(yb)
    [req] = builds(yb)
    assert req["answer"] == {"action": "send-back", "by": "orchestrator"} and req["feedback"] == "rename x"
    assert state(yb)["sent_back"] is True
    assert state(yb)["step"] == "finished" and yb["completed"] == [PR]


def cut_send_back(p, monkeypatch, owner, name, fake=dies):
    """The orchestrator chose send-back, and muster died in owner.name."""
    asked(p)
    answers(p, 1, choice="send-back", note="rename x", reason="a name")
    with monkeypatch.context() as m:
        m.setattr(owner, name, fake)
        with pytest.raises(Died):
            advance(p)


def sent_once(p):
    """One request, its feedback sent, and the run finished with that outcome."""
    [req] = builds(p)
    assert req["status"] == "done" and req["feedback"] == "rename x"
    assert state(p)["sent_back"] is True and state(p)["step"] == "finished"
    assert logged(p)[-1]["choice"] == "send-back" and logged(p)[-1]["applied"] is True
    assert p["waits"] == []  # the human is not asked
    return req


def test_a_crash_before_the_send_back_is_made_still_sends_it_once(yb, monkeypatch):
    executes(yb, monkeypatch, "delivered")
    cut_send_back(yb, monkeypatch, decisions, "create")
    assert builds(yb) == []
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_crash_between_the_send_back_made_and_sent_sends_that_one(yb, monkeypatch):
    cut_send_back(yb, monkeypatch, decisions, "execute")
    assert [r["status"] for r in builds(yb)] == ["answered"]
    executes(yb, monkeypatch, "delivered")
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_crash_during_the_send_back_recovers_it_and_never_sends_it_again(yb, monkeypatch):
    def cut(rid, boot=""):
        decisions.transition(rid, ("answered",), "executing", executing_boot=boot)
        raise Died

    cut_send_back(yb, monkeypatch, decisions, "execute", cut)
    executes(yb, monkeypatch, "delivered")
    recovered = []
    monkeypatch.setattr(decisions, "recover", lambda req: (recovered.append(req["id"]), decisions.transition(
        req["id"], ("executing",), "done", **decisions.ended_as("delivered"))))
    advance(yb)
    assert recovered == [sent_once(yb)["id"]] and yb["executed"] == []


def leaves_executing(p, monkeypatch, boot=None):
    """decisions.execute returns with the request still executing, as when the run's lock stays busy."""
    def execute(rid, mine=""):
        p["executed"].append(rid)
        decisions.transition(rid, ("answered",), "executing", executing_boot=mine if boot is None else boot)
    monkeypatch.setattr(decisions, "execute", execute)
    asked(p)
    answers(p, 1, choice="send-back", note="rename x", reason="a name")


def recovers(monkeypatch, seen):
    """decisions.recover reads that the feedback arrived. A build request recovered before its feedback says Sending."""
    def recover(req):
        seen.append(req["kind"])
        decisions.transition(req["id"], ("executing",), "done", **decisions.ended_as("delivered"))
    monkeypatch.setattr(decisions, "recover", recover)


def test_a_send_back_its_own_flush_left_executing_is_recovered_at_once(yb, monkeypatch):
    leaves_executing(yb, monkeypatch)
    recovers(monkeypatch, seen := [])
    advance(yb)
    sent_once(yb)
    assert seen == ["build"]


def test_a_send_back_still_under_way_saves_no_outcome_and_is_read_again(yb, monkeypatch):
    leaves_executing(yb, monkeypatch)
    with monkeypatch.context() as m:
        m.setattr(decisions, "recover", lambda req: None)  # the lock is busy for it too
        advance(yb)
    assert state(yb)["step"] == "build" and not state(yb).get("build_outcome") and not state(yb).get("sent_back")
    assert yb["waits"] == [] and logged(yb) == []
    recovers(monkeypatch, [])
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_send_back_another_live_process_has_is_left_to_it(yb, monkeypatch):
    leaves_executing(yb, monkeypatch, boot=f"cli:{os.getppid()}")
    recovers(monkeypatch, seen := [])
    advance(yb)
    assert seen == [] and state(yb)["step"] == "build" and yb["waits"] == []
    [req] = builds(yb)
    decisions.transition(req["id"], ("executing",), "done", **decisions.ended_as("delivered"))
    advance(yb)
    sent_once(yb)


@pytest.mark.parametrize("cut", ["answered", "executing"])
def test_the_feedback_a_crash_cut_is_carried_on_before_its_build_request(yb, monkeypatch, cut):
    """The build request says Sending when it is recovered while its feedback is under way: the feedback's end counts."""
    def half(rid, boot=""):
        req, _ = decisions.transition(rid, ("answered",), "executing", executing_boot=boot)
        decisions.make_feedback(req, req["feedback"], source=rid, status=cut, answer={"action": "send"})
        raise Died

    cut_send_back(yb, monkeypatch, decisions, "execute", half)
    executes(yb, monkeypatch, "delivered")
    recovers(monkeypatch, seen := [])
    advance(yb)
    sent_once(yb)
    [fb] = decisions.for_run_card(yb["card"], "feedback")
    assert fb["status"] == "done"
    assert (yb["executed"], seen) == (([fb["id"]], ["build"]) if cut == "answered" else ([], ["feedback", "build"]))


def test_a_send_back_whose_feedback_did_not_arrive_says_why(yb, monkeypatch):
    def execute(rid, boot=""):
        req, _ = decisions.transition(rid, ("answered",), "executing", executing_boot=boot)
        fb = decisions.make_feedback(req, req["feedback"], source=rid, status="answered", answer={"action": "send"})
        decisions.fail(fb["id"], "Delivery could not be confirmed")
        decisions.transition(rid, ("executing",), "done", outcome="Sending")
    monkeypatch.setattr(decisions, "execute", execute)
    asked(yb)
    answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    advance(yb)
    assert state(yb)["step"] == "finished" and logged(yb)[-1]["applied"] is False
    assert "its send-back did not go through: Delivery could not be confirmed" in yb["waits"][-1]["detail"]


@pytest.mark.parametrize("gone", [False, True])
def test_a_crash_after_the_send_back_reads_its_result(yb, monkeypatch, gone):
    """gone: the orchestrator's session died too. It is not asked again: what it chose is in the request."""
    executes(yb, monkeypatch, "delivered")
    cut_send_back(yb, monkeypatch, pipeline, "build_done")
    if gone:
        yb["world"].agents.pop(orch(yb)["pane"])
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_second_send_back_is_the_human_s(yb, monkeypatch):
    executes(yb, monkeypatch, "delivered")
    concluded(yb)
    s = state(yb)
    s["sent_back"] = True
    steps.save(yb["card"], s)
    advance(yb)
    answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    advance(yb)
    assert builds(yb) == []
    assert "it already sent this run back once" in yb["waits"][-1]["detail"]


def test_ask_hands_it_to_the_human(yb):
    asked(yb)
    answers(yb, 1, choice="ask", reason="needs a person")
    advance(yb)
    assert builds(yb) == [] and state(yb)["step"] == "finished" and yb["completed"] == [PR]
    [wait] = yb["waits"]
    assert wait["detail"].startswith("The run's orchestrator did not answer this: it handed this to you, saying: "
                                     "needs a person")


def test_nothing_leaves_it_to_the_coordinator(yb):
    asked(yb)
    answers(yb, 1, choice="nothing", reason="fine as it is")
    advance(yb)
    assert builds(yb) == [] and yb["waits"] == [] and state(yb)["step"] == "finished"
    assert logged(yb)[-1]["choice"] == "nothing" and logged(yb)[-1]["applied"] is True


def test_not_clean_at_yolo_finishes_as_before(yb, monkeypatch):
    monkeypatch.setattr(pipeline, "reviewed_only", lambda run, state, head: False)
    concluded(yb)
    assert state(yb)["step"] == "finished" and yb["completed"] == [PR]
    assert state(yb).get("orchestrator") is None
    assert not (runs.run_dir(yb["card"]) / "orchestrator" / "question-1.md").exists()


def test_auto_closes_the_orchestrator_before_the_run_finishes(br, monkeypatch):
    at(br, "auto")
    order = []
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: (br["comments"].append((marker, text)),
                                                                      order.append(marker)))
    kind, wrapped = effects.EFFECTS["set_blocked"]
    monkeypatch.setitem(effects.EFFECTS, "set_blocked", (kind, lambda card, args, n: (
        order.append("complete" if args["status"] == "done" else args["status"]), wrapped(card, args, n))[1]))
    s = state(br)
    with steps.lock(br["card"]):
        pipeline.start_session(run(br), s, "orchestrator", "opus", "hi", label="orchestrator")
    s["orchestrator"]["open"] = False  # its turn is over
    steps.save(br["card"], s)
    pane = state(br)["orchestrator"]["pane"]
    (runs.run_dir(br["card"]) / pipeline.ORCHESTRATOR_LOG).write_text(json.dumps(
        {"n": 1, "question": "Pipeline", "class": "stuck", "choice": "Retry", "reason": "r", "handed_up": None}) + "\n")
    concluded(br)
    assert state(br)["step"] == "finished" and pane in closed(br)
    assert len(orchestrator_comments(br)) == 1
    assert order.index("orchestrator") < order.index("complete")


def test_skip_with_the_record_not_published_closes_the_orchestrator(br, monkeypatch):
    monkeypatch.setattr(publish, "view", lambda run, fields: (PR, {"isDraft": True}))
    to_conclude(br)
    with steps.lock(br["card"]):
        s = state(br)
        pipeline.start_session(run(br), s, "orchestrator", "opus", "hi", label="orchestrator")
        s["orchestrator"]["open"] = False  # its turn is over
        pipeline.save(br["card"], s)
        pipeline.stop(run(br), state(br), "push-refused", "refused")
    pane = orch(br)["pane"]
    (runs.run_dir(br["card"]) / pipeline.ORCHESTRATOR_LOG).write_text(json.dumps(
        {"n": 1, "question": "Pipeline", "class": "stuck", "choice": "Retry", "reason": "r", "handed_up": None}) + "\n")
    answer(br, "Skip")
    advance(br)
    assert state(br)["step"] == "finished"
    assert pane in closed(br) and state(br)["orchestrator"] is None
    assert len(orchestrator_comments(br)) == 1


def test_through_runs_flush_at_yolo(yb):
    to_conclude(yb)
    yb["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    agents(yb, "idle")
    stop_sessions(yb["card"])
    runs.flush()
    assert state(yb)["step"] == "build" and runs.load(yb["card"]).get("closed") is not True
    runs.flush()
    assert (runs.run_dir(yb["card"]) / "orchestrator" / "question-1.md").is_file()
    pane = orch(yb)["pane"]
    answers(yb, 1, choice="nothing")
    runs.flush()
    assert state(yb)["step"] == "finished" and states.blocked(yb["card"]) is None
    assert pane in closed(yb) and len(orchestrator_comments(yb)) == 1


def completes_once_failing(p, monkeypatch):
    """The run's block or completion fails the first time ("busy"): the move is finished by the next flush."""
    (kind, real), calls = effects.EFFECTS["set_blocked"], []

    def set_blocked(card, args, n):
        calls.append(args)
        if len(calls) == 1:
            raise core.CommandError("busy")
        return real(card, args, n)
    monkeypatch.setitem(effects.EFFECTS, "set_blocked", (kind, set_blocked))


@pytest.mark.parametrize("choice, fields", [("ask", {"reason": "needs a person"}),
                                            ("nothing", {"reason": "fine"})])
def test_a_failed_complete_never_asks_the_build_question_again(yb, monkeypatch, choice, fields):
    asked(yb)
    answers(yb, 1, choice=choice, **fields)
    completes_once_failing(yb, monkeypatch)
    advance(yb)
    assert state(yb)["step"] == "build" and runs.load(yb["card"])["state"]["next"]["error"] == "set_blocked: busy"
    advance(yb)
    assert state(yb).get("asked") == 1 and not (runs.run_dir(yb["card"]) / "orchestrator" / "question-2.md").exists()
    assert builds(yb) == [] and state(yb)["step"] == "finished" and yb["completed"] == [PR]
    assert len(yb["waits"]) == (choice == "ask")


def test_a_stop_after_complete_still_opens_the_wait_card(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="ask", reason="needs a person")
    real, calls = pipeline.events.open_wait, []

    def open_wait(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("muster died")
        return real(*a, **kw)
    monkeypatch.setattr(pipeline.events, "open_wait", open_wait)
    advance(yb)  # the move to finished fails at its wait, after the block is cleared
    assert state(yb)["step"] == "build" and runs.load(yb["card"])["state"]["next"]["done"] == ["set_blocked", "close_wait",
                                                                                                "touch"]
    advance(yb)
    assert state(yb)["step"] == "finished" and len(yb["waits"]) == 1
    assert yb["waits"][0]["detail"].startswith("The run's orchestrator did not answer this")


def test_a_replay_after_the_merge_looks_for_the_request_before_the_merge_rule(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    executes(yb, monkeypatch, "merged")
    real, calls = pipeline.build_done, []

    def build_done(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("muster died")
        return real(*a, **kw)
    monkeypatch.setattr(pipeline, "build_done", build_done)
    with pytest.raises(RuntimeError):
        advance(yb)
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("wait", "GitHub reads UNKNOWN"))
    advance(yb)
    assert len(builds(yb)) == 1 and state(yb)["step"] == "finished" and yb["completed"] == [PR]
    assert yb["waits"] == [] and state(yb).get("merging") is None


def test_a_death_after_the_merge_records_it_merged_as_github_reads_it(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))

    class Died(BaseException):  # a killed process: no handler of muster's runs (the merge is an effect of the move)
        pass

    def execute(rid, boot=""):  # gh merged it, then muster died before the request was done
        decisions.transition(rid, ("answered",), "executing")
        yb["github"] = "MERGED"
        raise Died("muster died")
    monkeypatch.setattr(decisions, "execute", execute)
    with pytest.raises(Died):
        advance(yb)
    advance(yb)
    [req] = builds(yb)  # recovered as GitHub reads it before the move to merged: stored and read agree
    assert req["status"] == "done" and req["outcome"].startswith("✅ Merged") and state(yb)["step"] == "finished"
    assert state(yb)["build_outcome"]["merged"] is True and logged(yb)[-1]["applied"] is True
    assert runs.load(yb["card"])["state"]["name"] == "merged"


def test_a_merge_github_cannot_read_back_waits_then_is_recorded_once_confirmed(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))

    def execute(rid, boot=""):  # the merge may have happened; GitHub cannot be read to say
        decisions.transition(rid, ("answered",), "executing", unconfirmed=1.0)
        yb["github"] = core.CommandError("gh: timeout")
    monkeypatch.setattr(decisions, "execute", execute)
    advance(yb)
    assert state(yb)["step"] == "build" and "build_outcome" not in state(yb)
    yb["github"] = "MERGED"
    advance(yb)
    assert len(builds(yb)) == 1 and state(yb)["step"] == "finished"
    assert state(yb)["build_outcome"]["merged"] is True and logged(yb)[-1]["applied"] is True


def test_a_merge_by_hand_during_the_wait_is_recorded_merged(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("wait", "GitHub reads UNKNOWN"))
    advance(yb)
    assert state(yb)["step"] == "build"
    yb["github"] = "MERGED"  # a person merged it by hand
    advance(yb)
    assert builds(yb) == [] and state(yb)["step"] == "finished" and yb["waits"] == []
    assert state(yb)["build_outcome"]["merged"] is True


def test_a_skip_card_names_the_orchestrator_that_skipped(world, tmp_path, capsys, monkeypatch):
    world.pr["isDraft"] = True
    monkeypatch.setattr(decisions, "skipped_pipeline", lambda run_card: "task 3")
    monkeypatch.setattr(decisions, "skipper", lambda run_card: pipeline.WHO)
    assert decisions.recommend(rec_args(tmp_path)) == 0
    req = decisions.load(capsys.readouterr().out.strip())
    assert "Skipped by the run's orchestrator: task 3." in req["questions"][0]["text"]


def test_the_merge_effect_raises_while_github_cannot_be_read(monkeypatch):
    """Unread is never \"not merged\": the effect fails its try, so finish runs it again, and never executes the merge."""
    req = {"id": decisions.move_rid("c", 1), "status": "answered", "pr": PR, "head": "h1", "answer": {"by": "orchestrator"}}
    executed = []
    monkeypatch.setattr(decisions, "for_run_card", lambda card, kind=None: [req])
    monkeypatch.setattr(decisions, "execute", lambda rid, boot="": executed.append(rid))
    monkeypatch.setattr(pipeline, "merged_on_github", lambda pr: None)
    with pytest.raises(RuntimeError):
        effects.EFFECTS["merge_request"][1]("c", {"request": req}, 1)
    monkeypatch.setattr(pipeline, "merged_on_github", lambda pr: False)
    effects.EFFECTS["merge_request"][1]("c", {"request": req}, 1)
    assert executed == [decisions.move_rid("c", 1)]
