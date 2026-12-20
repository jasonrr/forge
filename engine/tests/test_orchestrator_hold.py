import argparse
import json
import os
import time

import pytest

import muster.adhoc as adhoc
import muster.bridge as bridge
import muster.core as core
import muster.decisions as decisions
import muster.inbox as inbox
import muster.orchestrator as orchestrator  # noqa: F401 - for the tasks that import from here
import muster.pipeline as pipeline
import muster.progress as progress
import muster.runs as runs
from tests import steps
from tests.test_pipeline_loop import PLAN, PR, advance, answer, closed, fakes, requests, run, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

STUCK = "the coder changed nothing for this task"
CHOICES = ["Retry", "Skip", "Stop the pipeline"]


class Died(BaseException):
    """muster's process is killed: no `except Exception` of muster's runs."""


def dies(*a, **kw):
    raise Died("muster died")


def launched(machine, clone, srt, tmp_path, monkeypatch, mode):
    p = fakes(machine, srt, monkeypatch)
    clone["path"].mkdir(exist_ok=True)
    plan = clone["path"] / "plan.md"
    plan.write_text(PLAN)
    p["card"] = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan), mode=mode)["card"]
    p["typed"] = []  # later questions are typed into the live session (decisions.type_prompt): recorded here
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, rec, text, **_: p["typed"].append((rec["pane"], text)))
    return p


@pytest.fixture
def auto(machine, clone, srt, tmp_path, monkeypatch):
    return launched(machine, clone, srt, tmp_path, monkeypatch, "auto")


@pytest.fixture
def ask(machine, clone, srt, tmp_path, monkeypatch):
    return launched(machine, clone, srt, tmp_path, monkeypatch, None)


def stopped(p, code="unchanged", detail=""):
    """The run stops with code, as test_pipeline_no_waits.py:65-67 stops one directly; the request it opened."""
    with steps.lock(p["card"]):
        pipeline.stop(run(p), state(p), code, detail)
    [req] = [r for r in requests(p) if r["status"] == "open"]
    return req


def orch(p):
    return state(p)["orchestrator"]


def answers(p, n, **fields):
    """The orchestrator writes answer-<n>.json and ends its turn."""
    body = {"choice": "", "note": "", "reason": "", "remembered": "", **fields}
    (runs.run_dir(p["card"]) / "orchestrator" / f"answer-{n}.json").write_text(json.dumps(body))
    p["world"].agents[orch(p)["pane"]]["agent_status"] = "idle"
    progress.touch(p["card"], "stop")


def logged(p):
    path = runs.run_dir(p["card"]) / "orchestrator.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def text(req):
    return decisions.load(req["id"])["questions"][0]["text"]


def heard(p):
    with steps.lock(p["card"]):
        return pipeline.heard(run(p), state(p), CHOICES)


def test_a_stuck_question_at_auto_is_held_for_the_orchestrator_and_put_to_its_session(auto):
    before = run(auto)
    req = stopped(auto)
    assert req["holder"] == "orchestrator" and req["held"] is True
    assert auto["waits"] == []
    assert req["id"] not in [r["id"] for r in decisions.open_requests()]
    assert orch(auto)["role"] == "orchestrator" and orch(auto) not in state(auto)["sessions"]
    question = runs.run_dir(auto["card"]) / "orchestrator" / "question-1.md"
    assert question.is_file()
    assert "question-1.md" in (runs.run_dir(auto["card"]) / "brief.md").read_text()
    assert run(auto)["pane"] == before["pane"] and run(auto)["launch"] == before["launch"]
    bridge.settle(auto["card"], {"hook_event_name": "UserPromptSubmit"})
    assert decisions.load(req["id"])["status"] == "open"


def test_a_held_question_is_listed_for_the_human_who_may_answer_it_first(auto):
    req = stopped(auto)
    [listed] = [r for r in inbox.requests() if r["id"] == req["id"]]
    assert listed["with"] == "the run's orchestrator"
    answer(auto, "Stop the pipeline")
    assert decisions.load(req["id"])["status"] == "answered"


def test_at_ask_nothing_changes(ask):
    req = stopped(ask)
    assert state(ask).get("orchestrator") is None
    assert not (runs.run_dir(ask["card"]) / "orchestrator" / "question-1.md").exists()
    assert "holder" not in req
    assert req["id"] in [r["id"] for r in decisions.open_requests()]
    assert decisions.open_requests() == decisions.open_requests(orchestrated=True)
    assert req["choices"] == [CHOICES] and [o["label"] for o in req["questions"][0]["options"]] == CHOICES
    assert len(ask["waits"]) == 1


def test_a_reason_the_table_does_not_name_is_the_human_s(auto):
    req = stopped(auto, "dialog", "a session shows a dialog (an expired login?): look at its tab")
    assert "holder" not in req and len(auto["waits"]) == 1 and state(auto).get("orchestrator") is None


def test_at_the_cap_the_question_is_the_human_s_and_says_why(auto):
    s = state(auto)
    s["orchestrated"] = [[s["step"], s["at"]]] * 2
    steps.save(auto["card"], s)
    req = stopped(auto)
    assert "holder" not in req
    assert text(req).startswith("What you need to decide: what the run does next.\n\n"
                                "The run's orchestrator did not answer this: it already answered this step 2 times\n\n")
    assert len(auto["waits"]) == 1 and state(auto).get("orchestrator") is None


def test_when_its_session_cannot_start_the_question_is_handed_up(auto, monkeypatch):
    def boom(*a, **kw):
        raise core.LaunchError("no pane")
    monkeypatch.setattr(pipeline, "start_session", boom)
    req = stopped(auto)
    assert decisions.load(req["id"])["holder"] is None
    assert "its session failed twice" in text(req)
    assert len(auto["waits"]) == 1
    assert "failed twice" in logged(auto)[-1]["handed_up"]


def test_heard_waits_while_it_works(auto):
    stopped(auto)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "working"
    assert heard(auto) == ("wait", None)


def test_heard_reads_its_answer(auto):
    stopped(auto)
    answers(auto, 1, choice="Skip", reason="done already")
    got, a = heard(auto)
    assert got == "answer" and a["choice"] == "Skip" and a["reason"] == "done already"


def test_heard_refuses_an_answer_file_that_is_a_link(auto, tmp_path):
    stopped(auto)
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"choice": "Skip"}))
    os.symlink(good, runs.run_dir(auto["card"]) / "orchestrator" / "answer-1.json")
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"
    progress.touch(auto["card"], "stop")
    got, why = heard(auto)
    assert got == "unusable" and why.startswith("its answer file cannot be used")


def test_heard_asks_a_fresh_session_once_when_its_session_ends(auto):
    stopped(auto)
    question = runs.run_dir(auto["card"]) / "orchestrator" / "question-1.md"
    q = question.read_text()
    pane, seq = orch(auto)["pane"], state(auto)["seq"]
    auto["world"].agents.pop(pane)
    assert heard(auto) == ("wait", None)
    assert orch(auto)["pane"] != pane and state(auto)["seq"] == seq + 1
    assert pane in closed(auto) and question.read_text() == q
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("failed", "its session failed twice (its session ended)")


def asked_at(p, ago):
    """The open question was asked this many seconds ago; returns that time."""
    s = state(p)
    s["asking"]["at"] = at = time.time() - ago
    steps.save(p["card"], s)
    return at


def test_a_fresh_session_keeps_the_question_s_first_start(auto):
    stopped(auto)
    first = asked_at(auto, 300)
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("wait", None)
    assert state(auto)["asking"]["failed"] == 1 and state(auto)["asking"]["at"] == first
    asked_at(auto, pipeline.ORCH_MAX + 1)
    assert heard(auto) == ("failed", "it did not answer in 10 minutes")


def test_the_dead_session_s_stop_is_not_the_fresh_one_s(auto):
    stopped(auto)
    asked_at(auto, 300)
    progress.touch(auto["card"], "stop")  # the first session's turn ended after the question, then its pane died
    os.utime(progress.activity(auto["card"]) / "stop", (time.time() - 60,) * 2)
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("wait", None)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"  # ready, and its own turn has not ended
    assert heard(auto) == ("wait", None)


def test_heard_gives_up_after_orch_max(auto):
    stopped(auto)
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)
    assert heard(auto) == ("failed", "it did not answer in 10 minutes")


@pytest.mark.parametrize("session", ["idle", "working", "gone"])
def test_heard_reads_an_answer_that_is_there_after_orch_max(auto, session):
    """The machine slept past the limit. Whatever the session does now, its answer is used, and not asked for again."""
    stopped(auto)
    answers(auto, 1, choice="Skip", reason="done already")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)
    if session == "gone":
        auto["world"].agents.pop(orch(auto)["pane"])
    else:
        auto["world"].agents[orch(auto)["pane"]]["agent_status"] = session
    got, a = heard(auto)
    assert got == "answer" and a["choice"] == "Skip" and a["reason"] == "done already"
    assert orch(auto)["open"] is (session == "working")  # only a session at work has its Stop still to come


def test_heard_reads_a_late_answer_when_its_session_cannot_be_read(auto, monkeypatch):
    stopped(auto)
    answers(auto, 1, choice="Skip", reason="done already")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)

    def unread(rec):
        raise core.CommandError("the multiplexer is down")
    monkeypatch.setattr(pipeline.multiplexers, "of", unread)
    assert heard(auto)[0] == "answer"
    assert state(auto)["asking"]["failed"] == 0


def test_heard_says_why_a_late_answer_cannot_be_used(auto):
    stopped(auto)
    answers(auto, 1, choice="Dance")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)
    got, why = heard(auto)
    assert got == "unusable" and "is not one of the choices" in why


def test_a_dialog_in_its_pane_hands_the_question_up_and_keeps_the_pane(auto):
    stopped(auto)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "blocked"
    assert heard(auto) == ("failed", "its session shows a dialog: look at its tab")
    assert orch(auto)["pane"] not in closed(auto) and orch(auto)["dialog"] is True
    assert pipeline.holds(run(auto), state(auto), "pipeline", "stuck") == (
        False, "its session shows a dialog: look at its tab")


def test_open_requests_leaves_out_a_held_request_and_answer_part_records_who(tmp_path):
    rid = decisions.create("question", "c1", holder="orchestrator", questions=[{"text": "q"}])["id"]
    assert rid not in [r["id"] for r in decisions.open_requests()]
    assert rid in [r["id"] for r in decisions.open_requests(orchestrated=True)]
    decisions.update(rid, holder=None)
    assert rid in [r["id"] for r in decisions.open_requests()]
    req, result = decisions.answer_part(rid, 0, ["Skip", "Skip"], 1, lambda parts: {"q": parts[0][0]},
                                        by="orchestrator", reason="r")
    [part] = [e for e in req["audit"] if e["step"] == "part"]
    assert result == "completed" and part["by"] == "orchestrator" and part["reason"] == "r"
    assert req["answered_by"] == "orchestrator"
    other = decisions.create("question", "c2", questions=[{"text": "q"}])["id"]
    req, _ = decisions.answer_part(other, 0, ["Skip", "Skip"], 1, lambda parts: {"q": parts[0][0]})
    [part] = [e for e in req["audit"] if e["step"] == "part"]
    assert "by" not in part and "reason" not in part and "answered_by" not in req


def test_a_question_whose_first_put_died_is_asked_again_in_the_live_session(auto, monkeypatch):
    stopped(auto)
    answers(auto, 1, choice="Retry")
    advance(auto)
    real = pipeline.write_question

    def dies(*a, **kw):
        raise RuntimeError("muster died")
    monkeypatch.setattr(pipeline, "write_question", dies)
    with pytest.raises(RuntimeError):
        stopped(auto)
    monkeypatch.setattr(pipeline, "write_question", real)
    assert state(auto)["asking"]["at"] is None and orch(auto)
    assert heard(auto) == ("wait", None)
    assert (runs.run_dir(auto["card"]) / "orchestrator" / "question-2.md").is_file()
    assert state(auto)["asking"]["at"] and auto["typed"][-1][0] == orch(auto)["pane"]


def test_the_orchestrator_s_session_is_saved_open(auto, monkeypatch):
    seen = []
    real = pipeline.save
    monkeypatch.setattr(pipeline, "save", lambda card, st: (
        seen.append(st["orchestrator"].get("open")) if st.get("orchestrator") else None, real(card, st))[1])
    stopped(auto)
    assert seen[0] is True


def test_an_orchestrator_can_be_the_first_session(auto):
    """Issue 183. The state is made by hand (seq 0): no launch path was found that reaches it."""
    s = state(auto)
    auto["world"].agents.pop(s["sessions"][0]["pane"])  # its agent name ends in s1, the one the next session gets
    s.update(seq=0, sessions=[])
    steps.save(auto["card"], s)
    with steps.lock(auto["card"]):
        pipeline.start_session(run(auto), state(auto), "orchestrator", "opus", "hi", label="orchestrator")
    assert orch(auto)["prompt"]["state"] and state(auto)["seq"] == 1


def test_the_orchestrators_hooks_carry_its_marker_and_its_session_end_runs_nothing(auto, monkeypatch):
    """Issue 174: every session of a card writes the same hook, so a session end after a send-back (the card done, the
    standby coder editing) could not be told from the coder's and ran finish. The orchestrator's names itself."""
    stopped(auto)
    commands = [h["hooks"][0]["command"] for hs in json.loads(open(orch(auto)["settings"]).read())["hooks"].values()
                for h in hs if "permission" not in h["hooks"][0]["command"]]
    assert commands and all("--orchestrator" in c for c in commands)
    assert not any("--orchestrator" in c for c in open(runs.run_dir(auto["card"]) / "settings.json").read().split('"'))
    calls = []
    monkeypatch.setattr(adhoc, "finish", lambda r: calls.append(r) or (None, "x"))
    ns = argparse.Namespace(card=auto["card"], event="session-end", orchestrator=True, url=None)
    assert adhoc.hook(ns) == 0 and not calls and not runs.pending(auto["card"])


def test_new_unbound_orchestrator_prompt_restarts_readiness_clock(auto):
    stopped(auto)
    s = state(auto)
    s['asking']['idle_since'] = time.time() - pipeline.IDLE_AFTER - 10
    s['orchestrator']['prompt']['at'] = time.time()
    auto['world'].agents[s['orchestrator']['pane']]['agent_status'] = 'idle'
    steps.save(auto['card'], s)
    assert heard(auto) == ('wait', None)
    assert state(auto)['asking']['idle_since'] > s['asking']['idle_since']
