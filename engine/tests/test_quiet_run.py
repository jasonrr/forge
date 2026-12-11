"""A working run whose agent's last command hangs gets one row in status's top-level problems list.

The design is docs/decisions/2026-12-11-a-quiet-working-run-tells-the-human.md. The asserts before the last one in the
first two tests show WHY the row was missing, layer by layer: the fix leaves each of them true."""
import os
import time

from muster import config, core, files_backend, progress, runs, states, status
from tests.test_states import board, changed, notices, piped, real_notify  # noqa: F401  (real_notify: fixture)
from tests.test_status import home  # noqa: F401  (fixture)

HUNG = 27 * 60  # the incident: 27 minutes with no tool event and no turn end


def age_everything(cid, then):
    """Make every record of the run as old as `then`: run.json, pipeline.json and each activity file."""
    d = runs.run_dir(cid)
    for f in [d / "run.json", d / "pipeline.json", *progress.activity(cid).iterdir()]:
        if f.is_file():
            os.utime(f, (then, then))


def working_quiet_run(now, quiet_for=HUNG, cid="t_p1"):
    """cid: archive needs a real card id (t_ and 8 hex digits); the default is test_states.piped()'s own."""
    cid = piped(cid)  # a pipeline run at step review (fact step=work), launched, card ready: state "working"
    progress.touch(cid, "launched", '{"dir": "/w/tree", "sha256": "x"}')
    progress.touch(cid, "tool")  # the agent's last finished tool (14:46 in the incident)
    age_everything(cid, now - quiet_for)
    return cid


def problem_rows(cid, now):
    snap = status.snapshot(now)
    [run] = [r for r in snap["runs"] if r["card"] == cid]
    return run, [p for p in snap["problems"] if p["card"] == cid]


def test_claude_run_hung_command_multiplexer_says_working(home, state_problems, monkeypatch):
    """Claude Code sends no heartbeat. The records are 27 min old, past working's limit of 900 s, so name() says
    stuck. But a hung shell keeps the multiplexer's agent_status at working, and check() drops stuck for that."""
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)  # the multiplexer reads the agent as working

    working = next(s for s in states.STATES if s["name"] == "working")
    assert now - changed(cid) >= working["limit"] == 900
    assert states.name(states.facts(states.read(cid, board())), now - changed(cid)) == ("working", "session", "stuck")
    got = states.check(cid, board(), now)
    assert got[0] == "working" and got[2] is None, got  # layer 1: live() == working cancels stuck
    states.sweep(now)  # what runs.flush calls
    assert state_problems == []  # so no stuck notice card either

    run, rows = problem_rows(cid, now)
    assert run["text"].startswith("Quiet 27 min") and run["problem"] is None, run  # the incident's exact view
    assert len(rows) == 1, f"BUG: no problems row for a run quiet {HUNG // 60} min; run text: {run['text']!r}"
    assert rows[0]["kind"] == "quiet" and rows[0]["text"] == states.quiet_text(now - HUNG), rows


def test_pi_run_hung_command_heartbeat_keeps_records_fresh(home, state_problems, monkeypatch):
    """pi and omp send a Heartbeat every 10 s while a tool runs (pi_events.ts). It touches activity/beat, and
    states.read() counts every activity file in `changed`, so the age never reaches 900 s: not even name() says
    stuck, whatever the multiplexer reads."""
    now = time.time()
    cid = working_quiet_run(now)
    os.utime(progress.activity(cid) / "launched", (now - HUNG, now - HUNG))
    progress.hooked(cid, "prompt", {"hook_event_name": "Heartbeat"})  # the real hook path; beat is now
    monkeypatch.setattr(states, "live", lambda *a: False)  # even with no multiplexer help

    assert now - changed(cid) < 60  # layer 2: the heartbeat is the newest record
    got = states.check(cid, board(), now)
    assert got[0] == "working" and got[2] is None, got
    states.sweep(now)
    assert state_problems == []

    run, rows = problem_rows(cid, now)
    assert run["text"].startswith("Quiet 27 min") and run["problem"] is None, run
    assert len(rows) == 1, f"BUG: no problems row for a run quiet {HUNG // 60} min; run text: {run['text']!r}"
    assert rows[0]["kind"] == "quiet", rows


def test_a_run_quiet_less_than_quiet_gets_no_row(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now, progress.QUIET - 60)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert problem_rows(cid, now)[1] == []


def test_a_newer_turn_end_or_prompt_counts_as_an_event(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    progress.touch(cid, "prompt")  # a typed reply a minute ago: the agent is not hung on the old tool
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert problem_rows(cid, now)[1] == []


def test_a_run_with_no_tool_turn_end_or_prompt_gets_no_row(home, monkeypatch):
    """Only launched (and the heartbeat) exist: the launch's own checks cover a run that never started."""
    now = time.time()
    cid = piped()
    progress.touch(cid, "launched", '{"dir": "/w/tree", "sha256": "x"}')
    age_everything(cid, now - HUNG)
    progress.touch(cid, "beat")
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert states.quiet(cid, states.check(cid, board(), now), now) is None
    assert problem_rows(cid, now)[1] == []


def test_a_quiet_run_that_check_calls_stuck_gets_one_card(home, real_notify, monkeypatch):
    """No agent works (live() False): check() says stuck and notify() posts its card. The quiet row shares that card's
    key, so the human gets one card and one problems row for one hang."""
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: False)
    assert states.check(cid, board(), now)[2] == "stuck"
    states.sweep(now)
    states.sweep(now + 60)
    assert [c["key"] for c in notices()] == [f"state:{cid}:stuck:working"]
    assert [c for c in files_backend.cards(config.settings["board"]) if (c["key"] or "").startswith("problem:")] == []
    assert [p["kind"] for p in problem_rows(cid, now)[1]] == ["quiet"]


def quiet_rows(cid):
    """The quiet rows in run.json: status lists no row of an archived run's card, so read the record itself."""
    return [p for p in states.record(cid).get("problems") or [] if p["kind"] == "quiet"]


def quiet_notices(cid):
    """The quiet row's notice cards: it shares the stuck notice's key (Task 1), and posts no problem:quiet: key."""
    return [c for c in files_backend.cards(config.settings["board"])
            if c["key"] == states.key(cid, "working", "stuck") or (c["key"] or "").startswith("problem:quiet:")]


def test_the_quiet_row_ends_at_the_next_tool_event(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert len(problem_rows(cid, now)[1]) == 1
    progress.touch(cid, "tool")  # the command ended: the agent's next tool event
    states.sweep(time.time())
    assert problem_rows(cid, time.time())[1] == [] and quiet_rows(cid) == []
    assert states.key(cid, "working", "stuck") not in states.told(cid)  # a later quiet spell is told again


def test_the_quiet_row_ends_when_the_run_leaves_working(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now, cid="t_6e000002")  # the files board archives only a real card id
    monkeypatch.setattr(states, "live", lambda *a: False)
    states.sweep(now)
    assert len(quiet_rows(cid)) == 1
    core.kanban("archive", cid)  # the human archived the run card: the run reads gone
    states.sweep(now)
    assert quiet_rows(cid) == []


def test_the_same_quiet_spell_is_one_row_and_one_notice(home, real_notify, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    states.sweep(now + 60)
    states.sweep(now + 120)
    assert len(quiet_rows(cid)) == 1 and len(quiet_notices(cid)) == 1


def test_a_new_quiet_spell_after_an_event_is_told_again(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    progress.touch(cid, "tool")
    states.sweep(time.time())
    assert quiet_rows(cid) == []
    later = time.time() + HUNG  # the next command hangs too
    states.sweep(later)
    [row] = quiet_rows(cid)
    assert row["text"] == states.quiet_text(progress.mtimes(cid)["tool"])
