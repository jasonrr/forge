"""A stopped session is acted on at the next flush: one retry without asking, and a one-minute idle clock."""
import ast
import time
from pathlib import Path

import pytest

from muster import core, launcher, pipeline, progress, runs
from tests import steps
from tests.test_pipeline_loop import (
    advance,
    agents,
    checks,
    pipe,  # noqa: F401 - fixture
    requests,
    run,
    settle,
    state,
    to_review,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures


@pytest.fixture(autouse=True)
def retries(asks_at_once, monkeypatch):
    monkeypatch.setattr(pipeline, "ONCE", True)


def test_a_session_that_ended_is_retried_once_then_asked_about(pipe):
    seq = state(pipe)["seq"]
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["step"] == "coder" and state(pipe)["seq"] == seq + 1
    assert state(pipe)["decision"] is None and state(pipe)["why"] is None
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])  # the fresh session ends too
    advance(pipe)
    [req] = requests(pipe)
    assert "a session ended before its step was done (muster already retried this step once)" in req["questions"][0]["text"]
    assert state(pipe)["seq"] == seq + 1  # no third session


def test_missing_findings_start_one_fresh_reviewer(pipe):
    to_review(pipe)
    seq = state(pipe)["seq"]
    settle(pipe)  # no findings file
    assert requests(pipe) == [] and state(pipe)["step"] == "review" and state(pipe)["seq"] == seq + 1
    settle(pipe)
    assert len(requests(pipe)) == 1


def test_a_retry_in_one_task_does_not_spend_the_next_tasks(pipe):
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    advance(pipe)
    assert state(pipe)["retried"] == [["coder", 0]]
    state_ = state(pipe)
    state_["at"] = 1
    steps.save(pipe["card"], state_)
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["retried"] == [["coder", 0], ["coder", 1]]


@pytest.mark.parametrize("code, detail, retried", [
    ("session", "a session did not start: launch failed at agent", True),
    ("publish", "remote hung up", True),
    ("nothing", "there is nothing to publish", True),
    ("report", "the debugger did not finish: report.md is empty", True),
    ("findings", "the security reviewer left no usable findings: not JSON", True),
    ("session", "these words were changed", True),  # the code decides, never the words
    ("dialog", "a session is blocked: auth: a session did not start", False),
    ("refused", "a session did not start: x", False),
    ("coder-blocked", "gh says publishing failed", False),
    ("task-rounds", "", False),
    ("unchanged", "", False),
])
def test_only_a_session_or_network_code_is_retried(pipe, code, detail, retried):
    with steps.lock(pipe["card"]):
        pipeline.stop(run(pipe), state(pipe), code, detail)
    assert (requests(pipe) == []) is retried and (state(pipe).get("retried") == [["coder", 0]]) is retried


def test_a_stop_with_the_branch_finished_is_never_retried(pipe):
    with steps.lock(pipe["card"]):
        pipeline.stop(run(pipe), state(pipe), "push-refused", "remote hung up")
    assert len(requests(pipe)) == 1 and not state(pipe).get("retried")


def test_a_retry_whose_session_does_not_start_asks_at_the_next_flush(pipe, monkeypatch):
    real = pipeline.begin
    monkeypatch.setattr(pipeline, "begin", lambda run, state: (_ for _ in ()).throw(core.LaunchError("no pane")))
    pipe["world"].agents.pop(state(pipe)["sessions"][0]["pane"])
    with pytest.raises(core.LaunchError):
        advance(pipe)  # runs.flush logs it
    assert state(pipe)["decision"] is None and state(pipe)["sessions"] == [] and requests(pipe) == []
    advance(pipe)
    assert "a session did not start: no pane (muster already retried this step once)" in requests(pipe)[0]["questions"][0]["text"]
    monkeypatch.setattr(pipeline, "begin", real)


def test_a_session_that_lost_its_connection_twice_running_is_replaced(pipe, monkeypatch):
    seq, shows = state(pipe)["seq"], [True]
    monkeypatch.setattr(pipeline, "lost", lambda rec: shows[0])
    agents(pipe, "working")
    advance(pipe)
    assert state(pipe)["sessions"][0]["lost"] is True and state(pipe)["seq"] == seq  # one sighting: a blip
    shows[0] = False
    advance(pipe)
    assert state(pipe)["sessions"][0]["lost"] is False
    shows[0] = True
    advance(pipe)
    agents(pipe, "idle")  # it recovered and went idle: the sighting does not outlive that
    advance(pipe)
    assert state(pipe)["sessions"][0]["lost"] is False and state(pipe)["seq"] == seq
    agents(pipe, "working")
    advance(pipe)
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["seq"] == seq + 1 and not state(pipe)["sessions"][0].get("lost")


@pytest.mark.parametrize("screen, kind, said", [
    ("x\n✻ Waiting for API response · will retry in 2m 39s · check your network\n", "claude", True),
    ('LOST = re.compile(r"^[^\\w\\s●⎿] Waiting for API response · will retry in \\d", re.M)', "claude", False),
    ("I saw: Waiting for API response · will retry in 2m", "claude", False),  # quoted mid-line
    ("⎿  Waiting for API response · will retry in 2m", "claude", False),  # a tool's output
    ("● Waiting for API response · will retry in 2m", "claude", False),  # the session's own words
    ("✻ Waiting for API response · will retry in 2m 39s", "omp", False),
])
def test_lost_reads_only_claude_s_own_line(monkeypatch, screen, kind, said):
    import types

    monkeypatch.setattr(pipeline.multiplexers, "of", lambda rec: types.SimpleNamespace(screen=lambda pane: screen))
    monkeypatch.setattr(core, "kind_of", lambda rec: kind)
    assert pipeline.lost({"pane": "p"}) is said
    monkeypatch.setattr(pipeline.multiplexers, "of", lambda rec: types.SimpleNamespace())  # a multiplexer with no screen
    assert pipeline.lost({"pane": "p"}) is False


def test_the_flush_command_flushes_again_but_not_with_once(monkeypatch):
    import types

    from muster import runs

    calls, slept = [], []
    monkeypatch.setattr(runs, "flush", lambda args=None: calls.append(1))
    monkeypatch.setattr(runs.time, "sleep", slept.append)
    monkeypatch.setattr(runs, "AGAIN", 30)
    runs.flush_command(types.SimpleNamespace(once=False))
    assert len(calls) == 2 and slept == [30]
    runs.flush_command(types.SimpleNamespace(once=True))
    assert len(calls) == 3
    assert slept == [30]


def test_a_stop_about_the_work_still_asks_at_once(pipe):
    pane = state(pipe)["sessions"][0]["pane"]
    pipe["world"].agents[pane].update(agent_status="blocked", reason=None)
    advance(pipe)
    assert len(requests(pipe)) == 1  # a dialog needs a person: a fresh session would show it again


def test_an_idle_session_with_no_stop_hook_is_taken_as_ended_after_a_minute(pipe, monkeypatch):
    agents(pipe, "idle")
    advance(pipe)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + pipeline.IDLE_AFTER - 1)
    advance(pipe)
    assert checks(pipe) == []
    monkeypatch.setattr(time, "time", lambda: now + pipeline.IDLE_AFTER)
    advance(pipe)
    assert len(checks(pipe)) == 1 and state(pipe)["step"] == "review"


def test_a_tool_since_the_idle_clock_started_restarts_it(pipe, monkeypatch):
    agents(pipe, "idle")
    advance(pipe)
    since = state(pipe)["sessions"][0]["idle_since"]
    monkeypatch.setattr(pipeline, "session_seen", lambda run, rec: {"tool": since + 30})
    monkeypatch.setattr(time, "time", lambda: since + pipeline.IDLE_AFTER)
    advance(pipe)
    assert checks(pipe) == [] and state(pipe)["sessions"][0]["idle_since"] == since + pipeline.IDLE_AFTER


@pytest.mark.parametrize("kind, seen, said", [
    ("omp", {"beat": -61}, True),
    ("pi", {"beat": -61}, True),
    ("omp", {"beat": -59}, False),
    ("omp", {"beat": -300, "tool": -5}, False),  # a tool just finished
    ("omp", {"beat": -300, "prompt": -5}, False),  # a prompt just arrived
    ("omp", {"tool": -300}, False),  # no heartbeat ever: an extension that sends none is not judged
    ("claude", {"beat": -300}, False),
])
def test_a_pi_or_omp_session_with_no_heartbeat_for_a_minute_is_silent(monkeypatch, kind, seen, said):
    now = time.time()
    monkeypatch.setattr(pipeline, "session_seen", lambda run, rec: {k: now + v for k, v in seen.items()})
    assert pipeline.silent("t_x", {"kind": kind, "prompt": {"at": now - 400}}) is said
    # no heartbeat since its own prompt: the run's is an earlier session's, and this one may still wait for a token
    assert pipeline.silent("t_x", {"kind": kind, "prompt": {"at": now - 58}}) is False


def test_a_working_session_gone_silent_is_replaced_once_then_asked_about(pipe, monkeypatch):
    seq = state(pipe)["seq"]
    agents(pipe, "working")
    rec = state(pipe)["sessions"][0]
    payload = {"session_id": rec["pane"]}
    launcher.append_receipt(runs.run_dir(pipe["card"]), {"sha256": rec["sha256"]}, payload, rec["prompt"]["at"])
    progress.hooked(pipe["card"], "prompt", {**payload, "hook_event_name": "Heartbeat"})
    real = pipeline.silent
    monkeypatch.setattr(pipeline, "silent", lambda card, rec: real(card, {**rec, "kind": "omp"}))
    advance(pipe)
    assert state(pipe)["seq"] == seq  # a heartbeat just now
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + pipeline.SILENT_AFTER + 1)
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["seq"] == seq + 1
    monkeypatch.setattr(pipeline, "silent", lambda card, rec: True)
    assert requests(pipe) == [] and state(pipe)["seq"] == seq + 1
    agents(pipe, "working")
    advance(pipe)
    [req] = requests(pipe)
    assert "a session lost its connection to the model (muster already retried" in req["questions"][0]["text"]


def test_a_silent_session_that_is_ready_is_left_to_the_idle_clock(pipe, monkeypatch):
    seq = state(pipe)["seq"]
    agents(pipe, "idle")
    monkeypatch.setattr(pipeline, "silent", lambda card, rec: True)
    advance(pipe)
    assert requests(pipe) == [] and state(pipe)["seq"] == seq


def test_a_heartbeat_since_the_idle_clock_started_restarts_it(pipe, monkeypatch):
    agents(pipe, "idle")
    advance(pipe)
    since = state(pipe)["sessions"][0]["idle_since"]
    monkeypatch.setattr(pipeline, "session_seen", lambda run, rec: {"beat": since + 30})
    monkeypatch.setattr(time, "time", lambda: since + pipeline.IDLE_AFTER)
    advance(pipe)
    assert checks(pipe) == [] and state(pipe)["sessions"][0]["idle_since"] == since + pipeline.IDLE_AFTER


def test_every_code_a_stop_passes_is_in_a_table():
    """A mistyped code would go to the human with no error, as a reworded sentence did."""
    base = Path(pipeline.__file__).parent
    coders = ("publish_code", "plan_code", "code_of")
    used, seen = set(), set()

    def strings(node):
        return {c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and isinstance(c.value, str)}

    for module in ("pipeline", "conflicts"):
        tree = ast.parse((base / f"{module}.py").read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None)) == "stop" \
                    and [getattr(a, "id", None) for a in node.args[:2]] == ["run", "state"]:
                assert len(node.args) > 2, f"{module}.py:{node.lineno}: a stop with no code"
                code = node.args[2]
                if isinstance(code, ast.Call):
                    assert getattr(code.func, "id", None) in coders, f"{module}.py:{node.lineno}: not a known code function"
                else:
                    assert isinstance(code, ast.Constant) and isinstance(code.value, str), \
                        f"{module}.py:{node.lineno}: the code is not a string constant"
                    seen.add(code.value)
        if module == "pipeline":
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name in coders:
                    used |= {v for r in ast.walk(node) if isinstance(r, ast.Return) and r.value for v in strings(r.value)}
                if isinstance(node, ast.ClassDef):
                    used |= {n.value.value for n in node.body if isinstance(n, ast.Assign)
                             and [getattr(t, "id", None) for t in n.targets] == ["code"]
                             and isinstance(n.value, ast.Constant)}
    assert seen <= set(pipeline.STOPS), seen - set(pipeline.STOPS)
    assert set(pipeline.STOPS) <= seen | used, set(pipeline.STOPS) - seen - used


def test_a_second_stop_of_a_step_that_ran_again_does_not_offer_a_hint_to_a_fresh_agent():
    again = pipeline.retry_because("pr-wrong", again=True, action="again")
    assert "did this step again once" in again and "hint" not in again
    assert "hint" in pipeline.retry_because("session", again=True)  # a fresh agent was tried: the hint is still offered


def test_startup_dialog_asks_without_automatic_retry(pipe, monkeypatch):
    def blocked(*args):
        raise launcher.LaunchFailure("readiness", "a session is waiting at a start-up dialog: look at its tab")
    monkeypatch.setattr(pipeline, "ensure_sessions", blocked)
    advance(pipe)
    assert requests(pipe)
    assert not state(pipe).get("retried")
    assert "start-up dialog" in requests(pipe)[0]["questions"][0]["text"]
