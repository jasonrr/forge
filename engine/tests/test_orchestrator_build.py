"""At yolo the run's orchestrator answers the Build question while the card is still ready: merge (only when muster's
own conditions hold), send back once, or leave the pull request to the coordinator and the human."""

import json

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.pipeline as pipeline
import muster.progress as progress
import muster.publish as publish
import muster.release as release
import muster.runs as runs
from tests.test_orchestrator_hold import answers, logged, orch  # noqa: F401
from tests.test_pipeline_branch import br, passing, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_loop import PR, advance, agents, closed, pipe, run, settle, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

GREEN = [{"__typename": "CheckRun", "name": "t", "status": "COMPLETED", "conclusion": "SUCCESS"}]


def at(p, decide):
    """The run's level, as launch_run would have saved it (run.json's decide, which orchestrator.level reads)."""
    r = run(p)
    r["decide"] = decide
    core.save_json(runs.run_dir(p["card"]) / "run.json", r)


@pytest.fixture
def yb(br, monkeypatch):
    at(br, "yolo")
    br["executed"] = []
    monkeypatch.setattr(pipeline, "reviewed_only", lambda run, state, head: True)
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, rec, text: None)
    monkeypatch.setattr(decisions, "view", lambda url, fields, env=None: {"mergeStateStatus": "CLEAN",
                                                                          "statusCheckRollup": GREEN})
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})
    return br


def concluded(p):
    """The conclude step's flush: the pull request checked, the verdict saved (clean), then build or finished."""
    to_conclude(p)
    p["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    settle(p)


def executes(p, monkeypatch, outcome):
    def execute(rid, boot=""):
        p["executed"].append(rid)
        decisions.transition(rid, ("answered",), "done", outcome=outcome)
    monkeypatch.setattr(decisions, "execute", execute)


def builds(p):
    return decisions.for_ledger(p["card"], "build")


def orchestrator_comments(p):
    return [text for marker, text in p["comments"] if marker == "orchestrator"]


def asked(p):
    """The conclude step, then the flush that puts the Build question to the orchestrator."""
    concluded(p)
    advance(p)


def test_build_waits_for_the_orchestrator(yb):
    concluded(yb)
    assert state(yb)["step"] == "build" and yb["completed"] == []
    assert yb["board"]["cards"][yb["card"]] == "ready"
    advance(yb)
    assert orch(yb)["role"] == "orchestrator"
    question = (runs.run_dir(yb["card"]) / "orchestrator" / "question-1.md").read_text()
    assert PR in question and "h1" in question and "t: SUCCESS" in question


def test_merge(yb, monkeypatch):
    asked(yb)
    pane = orch(yb)["pane"]
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    executes(yb, monkeypatch, "✅ Merged by itself\nx")
    advance(yb)
    [req] = builds(yb)
    assert req["answer"] == {"action": "merge", "by": "orchestrator"} and yb["executed"] == [req["id"]]
    assert state(yb)["step"] == "finished" and yb["completed"] == [PR]
    assert pane in closed(yb)
    [comment] = orchestrator_comments(yb)
    assert "merge" in comment
    advance(yb)
    assert len(builds(yb)) == 1


def test_checks_still_running_wait_then_merge(yb, monkeypatch):
    asked(yb)
    answers(yb, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("wait", "its checks pass"))
    executes(yb, monkeypatch, "✅ Merged by itself\nx")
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
    executes(yb, monkeypatch, sorted(decisions.SENT)[0])
    asked(yb)
    answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    advance(yb)
    [req] = builds(yb)
    assert req["answer"] == {"action": "send-back", "by": "orchestrator"} and req["feedback"] == "rename x"
    assert state(yb)["sent_back"] is True
    assert state(yb)["step"] == "finished" and yb["completed"] == [PR]


def test_a_second_send_back_is_the_human_s(yb, monkeypatch):
    executes(yb, monkeypatch, sorted(decisions.SENT)[0])
    concluded(yb)
    s = state(yb)
    s["sent_back"] = True
    pipeline.save(yb["card"], s)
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


def test_auto_closes_the_orchestrator_before_the_card_completes(br, monkeypatch):
    at(br, "auto")
    order = []
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: (br["comments"].append((marker, text)),
                                                                      order.append(marker)))
    wrapped = adhoc.complete
    monkeypatch.setattr(adhoc, "complete", lambda run, pr: (order.append("complete"), wrapped(run, pr))[1])
    s = state(br)
    pipeline.start_session(run(br), s, "orchestrator", "opus", "hi", label="orchestrator")
    pane = state(br)["orchestrator"]["pane"]
    (runs.run_dir(br["card"]) / pipeline.ORCHESTRATOR_LOG).write_text(json.dumps(
        {"n": 1, "question": "Pipeline", "class": "stuck", "choice": "Retry", "reason": "r", "handed_up": None}) + "\n")
    concluded(br)
    assert state(br)["step"] == "finished" and pane in closed(br)
    assert len(orchestrator_comments(br)) == 1
    assert order.index("orchestrator") < order.index("complete")


def test_through_runs_flush_at_yolo(yb):
    to_conclude(yb)
    yb["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    agents(yb, "idle")
    progress.touch(yb["card"], "stop")
    runs.flush()
    assert state(yb)["step"] == "build" and runs.load(yb["card"]).get("closed") is not True
    runs.flush()
    assert (runs.run_dir(yb["card"]) / "orchestrator" / "question-1.md").is_file()
    pane = orch(yb)["pane"]
    answers(yb, 1, choice="nothing")
    runs.flush()
    assert state(yb)["step"] == "finished" and yb["board"]["cards"][yb["card"]] == "done"
    assert pane in closed(yb) and len(orchestrator_comments(yb)) == 1
