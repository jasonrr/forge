import json
import os
import time
from pathlib import Path

import pytest

from muster import adhoc, cli, config, core, decisions, events, launcher, multiplexers, pipeline, runs, states, stopping
from tests import steps
from tests.test_pipeline_branch import br, built, write  # noqa: F401 - br is a fixture
from tests.test_pipeline_bug import bug, env, report, scratch  # noqa: F401 - bug and env are fixtures
from tests.test_pipeline_loop import PLAN, advance, agents, fakes, pipe, requests, run, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401
from tests.test_runs import clone, machine  # noqa: F401


@pytest.fixture
def quiet(pipe, monkeypatch):
    agents(pipe, "working")
    monkeypatch.setattr(config, "load_file", lambda: None)
    rec = state(pipe)["sessions"][0]
    at = rec["prompt"]["at"]
    launcher.append_receipt(runs.run_dir(pipe["card"]), {"sha256": rec["sha256"]}, {"session_id": "original"}, at)
    now = [at + 899]
    monkeypatch.setattr(time, "time", lambda: now[0])
    return pipe, rec, now


def answer(req, choice, flag="--choice"):
    return cli.standalone(["decisions", "answer", req["id"], flag, choice])


def test_wait_uses_answer_time_and_requires_explicit_choice(quiet):
    pipe, rec, now = quiet
    advance(pipe)
    assert not requests(pipe)
    now[0] += 1
    advance(pipe)
    [req] = requests(pipe)
    assert req["ask"] == "quiet"
    assert req["choices"] == [["Wait", "Restart"]]
    assert not req.get("holder")
    assert answer(req, "Wait", "--text") == 1
    assert answer(req, "Wait") == 0
    now[0] += 899
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "done"
    assert state(pipe)["sessions"][0]["pane"] == rec["pane"]
    assert len(requests(pipe)) == 1
    now[0] += 1
    advance(pipe)
    assert len(requests(pipe)) == 2


def test_restart_replaces_one_session(quiet):
    pipe, rec, now = quiet
    now[0] += 1
    advance(pipe)
    [req] = requests(pipe)
    assert answer(req, "Restart") == 0
    advance(pipe)
    new = state(pipe)["sessions"][0]
    assert new["pane"] != rec["pane"]
    assert new["brief"] == rec["brief"]
    assert rec["pane"] not in pipe["world"].agents
    assert decisions.load(req["id"])["status"] == "done"


@pytest.mark.parametrize("count", [2, None])
def test_restart_keeps_the_count_a_recheck_session_confirms(quiet, count):
    pipe, rec, now = quiet
    if count:
        data = state(pipe)
        data["sessions"][0]["confirms"] = count
        steps.save(pipe["card"], data)
    now[0] += 1
    advance(pipe)
    [req] = requests(pipe)
    assert answer(req, "Restart") == 0
    advance(pipe)
    assert state(pipe)["sessions"][0].get("confirms") == count


def test_an_old_prompt_receipt_does_not_confirm_a_replacement_send(quiet):
    pipe, rec, now = quiet
    pipe["world"].agents[rec["pane"]]["agent_status"] = "idle"
    attempted = {**rec, "prompt": {"state": "sending", "at": now[0]}}
    assert launcher.delivered(attempted, runs.run_dir(pipe["card"])) is None


def ask_now(pipe, now):
    now[0] += 1
    advance(pipe)
    [req] = requests(pipe)
    return req


def test_codex_has_the_same_threshold(machine, clone, srt, tmp_path, monkeypatch):
    machine["world"].kind = "codex"
    monkeypatch.setitem(config.settings, "model_names", [f"codex:{model}=gpt-test" for model in ("haiku", "sonnet", "opus")])
    pipe = fakes(machine, srt, monkeypatch)
    clone["path"].mkdir(exist_ok=True)
    plan = clone["path"] / "plan.md"
    plan.write_text(PLAN)
    pipe["card"] = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan), agent="codex")["card"]
    agents(pipe, "working")
    at = state(pipe)["sessions"][0]["prompt"]["at"]
    now = [at + 899]
    monkeypatch.setattr(time, "time", lambda: now[0])
    advance(pipe)
    assert not requests(pipe)
    assert ask_now(pipe, now)["ask"] == "quiet"


@pytest.mark.parametrize("hook", ["UserPromptSubmit", "PostToolUse", "PostToolUseFailure", "SubagentActivity"])
@pytest.mark.parametrize("filed", [False, True])
def test_only_the_target_progress_stales_the_question(quiet, hook, filed):
    pipe, _, now = quiet
    req = ask_now(pipe, now)
    directory = runs.run_dir(pipe["card"])
    folder = directory / "cache" / "events"
    folder.mkdir(parents=True, exist_ok=True)

    def deliver(session, **extra):
        now[0] += 1
        payload = {"hook_event_name": hook, "session_id": session, "prompt": "continue", **extra}
        if filed:
            name = f"{round(now[0] * 1000) * 10**6:021d}-prompt"
            (folder / name).write_text(json.dumps(payload))
            fd = os.open(folder, os.O_RDONLY)
            try:
                events.take(pipe["card"], fd, name)
            finally:
                os.close(fd)
        else:
            from io import StringIO

            adhoc.handle(pipe["card"], "prompt", StringIO(json.dumps(payload)))

    deliver("orchestrator")
    deliver("original", agent_id="subagent")
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "open"
    deliver("original")
    assert decisions.load(req["id"])["status"] == "open"
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    assert states.name_of(pipe["card"]) == "working"


def test_finished_target_obsoletes_a_restart(quiet):
    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Restart") == 0
    agents(pipe, "idle")
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    assert rec["pane"] in pipe["world"].agents


def test_known_replaced_target_is_left_alone(quiet):
    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Restart") == 0
    world = pipe["world"]
    world.live_agent(rec["pane"], rec["workspace"], "someone-else", rec["path"], "working")
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    advance(pipe)
    assert len(requests(pipe)) == 1
    assert world.agents[rec["pane"]]["name"] == "someone-else"
    assert len(world.submitted) == 1


def test_forged_and_agent_answers_are_refused(quiet, monkeypatch):
    pipe, _, now = quiet
    req = ask_now(pipe, now)
    with monkeypatch.context() as env:
        env.setenv("MUSTER_RELAY", "test")
        assert answer(req, "Restart") == 1
    _, result = decisions.answer_part(req["id"], 0, ("Restart", [1]), 1, lambda parts: {}, by="orchestrator")
    assert result == "closed"
    decisions.transition(req["id"], ("open",), "answered", answered_by="orchestrator",
                         partial={"0": ["Restart", [1]]})
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    assert len(pipe["world"].submitted) == 1


def test_working_with_an_old_stop_still_asks(quiet):
    pipe, _, now = quiet
    launcher.append_receipt(runs.run_dir(pipe["card"]), {"event": "stop"}, {"session_id": "original"}, now[0])
    now[0] += 899
    advance(pipe)
    assert not requests(pipe)
    assert ask_now(pipe, now)["ask"] == "quiet"


@pytest.mark.parametrize("point", ["before-close", "after-close", "after-reserve", "after-send"])
def test_restart_replays_one_replacement_after_a_crash(quiet, point, monkeypatch):
    pipe, old, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Restart") == 0
    world = pipe["world"]
    if point == "before-close":
        world.crash = lambda argv: argv[:3] == ["herdr", "pane", "close"]
    elif point == "after-close":
        world.crash_after = lambda argv: argv[:3] == ["herdr", "pane", "close"]
    elif point == "after-send":
        world.crash_after = lambda argv: argv[:2] == ["inbox", "start"]  # the replacement's brief, by its inbox

    with monkeypatch.context() as patch:
        if point == "after-reserve":
            def halt(*args):
                raise KeyboardInterrupt
            patch.setattr(pipeline, "ensure_sessions", halt)
        with pytest.raises(KeyboardInterrupt):
            advance(pipe)
    world.crash = None
    if point == "after-close":
        launcher.session_ended(runs.run_dir(pipe["card"]), {"session_id": "original"}, at=now[0])
        assert launcher.first_prompt_session(runs.run_dir(pipe["card"]), old) is None
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "done"
    assert state(pipe)["seq"] == 2
    assert len(world.agents) == 1
    assert len(world.submitted) == 2


@pytest.mark.parametrize("problem", ["uncertain", "close-failure"])
def test_restart_failure_leaves_original_and_pending_intent(quiet, monkeypatch, problem):
    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Restart") == 0
    with monkeypatch.context() as patch:
        if problem == "uncertain":
            patch.setattr(stopping, "same_session", lambda *args: None)
        else:
            def fail(*args):
                raise core.CommandError("could not close")
            patch.setattr(multiplexers.of(rec), "close_tab", fail)
        advance(pipe)
    assert states.stored(pipe["card"])["next"]["error"]
    assert rec["pane"] in pipe["world"].agents
    assert len(pipe["world"].submitted) == 1
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "done"


def test_restart_preserves_siblings_findings_and_dirty_work(quiet):
    pipe, old, now = quiet
    run_record, before = run(pipe), state(pipe)
    siblings = []
    with launcher.launch_lock(runs.run_dir(pipe["card"])):
        for label in ("branch-correctness", "branch-security"):
            siblings.append(pipeline.start_session(run_record, before, "reviewer", "opus", "review", label=label))
    agents(pipe, "working")
    findings = runs.run_dir(pipe["card"]) / "scratch" / "findings.json"
    findings.write_text("existing findings")
    dirty = Path(old["path"]) / "dirty.txt"
    dirty.write_text("uncommitted")
    req = ask_now(pipe, now)
    assert req["quiet_target"]["pane"] == old["pane"]
    advance(pipe)
    assert len(requests(pipe)) == 1
    assert answer(req, "Restart") == 0
    advance(pipe)
    saved = state(pipe)
    assert saved["sessions"][1:] == siblings
    assert all(rec["pane"] in pipe["world"].agents for rec in siblings)
    assert saved["sessions"][0]["pane"] != old["pane"]
    assert dirty.read_text() == "uncommitted"
    assert findings.read_text() == "existing findings"


def test_completion_ends_a_saved_restart_but_keeps_release_question(quiet):
    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    release = decisions.create("question", pipe["card"], release={"ask": "release", "repo": "o/r"})
    assert answer(req, "Restart") == 0
    assert states.move(pipe["card"], "finished", {"patch": {"step": None}}, ["close_wait", "save_step"])
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    assert decisions.load(release["id"])["status"] == "open"
    assert rec["pane"] in pipe["world"].agents


def test_wait_audit_survives_a_crash_before_the_answer_is_ended(quiet, monkeypatch):
    from muster import effects

    pipe, _, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Wait") == 0
    answered = now[0]
    kind, _ = effects.EFFECTS["end_request"]

    def halt(*args):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setitem(effects.EFFECTS, "end_request", (kind, halt))
        now[0] += 400
        with pytest.raises(KeyboardInterrupt):
            advance(pipe)
    assert state(pipe)["sessions"][0]["quiet_wait"] == answered
    now[0] += 499
    advance(pipe)
    assert state(pipe)["sessions"][0]["quiet_wait"] == answered
    assert len(requests(pipe)) == 1
    now[0] += 1
    advance(pipe)
    assert len(requests(pipe)) == 2


def test_a_crash_after_request_creation_adopts_the_same_question(quiet, monkeypatch):
    pipe, _, now = quiet
    real = decisions.create

    def interrupt(*args, **kwargs):
        real(*args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(decisions, "create", interrupt)
        with pytest.raises(KeyboardInterrupt):
            ask_now(pipe, now)
    [pending] = requests(pipe)
    advance(pipe)
    [req] = requests(pipe)
    assert req["id"] == pending["id"] == state(pipe)["request"]


@pytest.mark.parametrize("change", ["replacement", "progress"])
def test_revalidate_after_restart_is_journaled(quiet, monkeypatch, change):
    from muster import effects

    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Restart") == 0
    world = pipe["world"]
    kind, resume = effects.EFFECTS["restart_session"]

    def outside_change(card, args, n):
        if change == "replacement":
            world.live_agent(rec["pane"], rec["workspace"], "replacement", rec["path"], "working")
        else:
            launcher.append_receipt(runs.run_dir(card), {"event": "tool"}, {"session_id": "original"}, now[0])
        resume(card, args, n)

    monkeypatch.setitem(effects.EFFECTS, "restart_session", (kind, outside_change))
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    assert rec["pane"] in world.agents
    assert len(world.submitted) == 1


def test_stop_prevents_an_answer(quiet, monkeypatch):
    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    monkeypatch.setattr(stopping, "cancelled", lambda card: True)
    assert answer(req, "Restart") == 1
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "open"
    assert rec["pane"] in pipe["world"].agents


def test_archiving_before_processing_an_answer_cancels_restart(quiet):
    from muster import inbox

    pipe, rec, now = quiet
    req = ask_now(pipe, now)
    assert answer(req, "Restart") == 0
    assert inbox.end_run(pipe["card"]) is None
    advance(pipe)
    assert decisions.load(req["id"])["status"] == "stale"
    assert rec["pane"] not in pipe["world"].agents
    assert len(pipe["world"].submitted) == 1


def test_next_quiet_reviewer_is_selected_without_extending_its_clock(quiet):
    pipe, old, now = quiet
    before = state(pipe)
    with launcher.launch_lock(runs.run_dir(pipe["card"])):
        at = now[0]
        now[0] = old["prompt"]["at"]
        sibling = pipeline.start_session(run(pipe), before, "reviewer", "opus", "review", label="branch-security")
        now[0] = at
    agents(pipe, "working")
    req = ask_now(pipe, now)
    assert req["quiet_target"]["pane"] == old["pane"]
    advance(pipe)
    assert len(requests(pipe)) == 1
    assert answer(req, "Wait") == 0
    advance(pipe)
    advance(pipe)
    latest = next(r for r in requests(pipe) if r["status"] == "open")
    assert latest["quiet_target"]["pane"] == sibling["pane"]


def choose_restart(p, monkeypatch):
    agents(p, "working")
    rec = state(p)["sessions"][0]
    directory = runs.run_dir(p["card"])
    if launcher.first_prompt_session(directory, rec) is None:
        launcher.append_receipt(directory, {"sha256": rec["sha256"]}, {"session_id": rec["pane"]}, rec["prompt"]["at"])
    now = [rec["prompt"]["at"] + 899]
    monkeypatch.setattr(time, "time", lambda: now[0])
    monkeypatch.setattr(config, "load_file", lambda: None)
    req = ask_now(p, now)
    assert req["quiet_target"]["pane"] == rec["pane"]
    assert answer(req, "Restart") == 0
    return rec, req


@pytest.mark.parametrize("crash", [None, "before-reservation", "after-send"])
def test_restart_refreshes_only_the_selected_reviewers_output(br, monkeypatch, crash):
    built(br)
    old, req = choose_restart(br, monkeypatch)
    _, sibling = state(br)["sessions"]
    write(old, "p1")
    write(sibling)
    result = Path(old["out"])
    other_result = Path(sibling["out"])
    other_text = other_result.read_text()
    dirty = Path(old["path"]) / "dirty.txt"
    dirty.write_text("edits in progress")
    world = br["world"]

    if crash == "before-reservation":
        save = pipeline.save

        def interrupt(card, steps):
            if steps.get("quiet_restart"):
                raise KeyboardInterrupt
            save(card, steps)

        with monkeypatch.context() as patch:
            patch.setattr(pipeline, "save", interrupt)
            with pytest.raises(KeyboardInterrupt):
                advance(br)
        assert not result.exists()
    elif crash == "after-send":
        def replacement_output(text):
            assert not result.exists()
            write(old)

        world.on_submit = replacement_output
        world.crash_after = lambda argv: argv[:2] == ["inbox", "start"]  # the replacement's brief, by its inbox
        with pytest.raises(KeyboardInterrupt):
            advance(br)
    advance(br)
    assert decisions.load(req["id"])["status"] == "done"
    current, untouched = state(br)["sessions"]
    assert current["out"] == old["out"] and current["tab"] == old["tab"]
    assert untouched == sibling and other_result.read_text() == other_text
    assert dirty.read_text() == "edits in progress"
    if crash == "after-send":
        assert json.loads(result.read_text()) == {"findings": []}
    else:
        assert not result.exists()


def test_restart_clears_an_old_debugger_report(bug, monkeypatch):
    _, req = choose_restart(bug, monkeypatch)
    report(bug)
    advance(bug)
    assert decisions.load(req["id"])["status"] == "done"
    assert not (scratch(bug) / "root-cause.md").exists()
    assert not (scratch(bug) / "repro.sh").exists()
