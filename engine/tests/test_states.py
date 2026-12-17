"""states: the table says what the records hold in each state, and check() tests that they fit the stored one."""
import itertools
import json
import os
from pathlib import Path

import pytest

from muster import core, decisions, pipeline, progress, release, runs, states
from tests import steps, stored
from tests.test_status import adhoc_run, ask, home, pipeline_run  # noqa: F401  (home is a fixture)

REAL = states.notify


@pytest.fixture(autouse=True)
def state_problems(monkeypatch):
    """This module tells on purpose: no SETTLE change and no failure after the test (conftest.py has both)."""
    told = []
    monkeypatch.setattr(states, "notify", lambda card, run, state, problem, facts, age: told.append(
        (card, state, problem, facts)))
    yield told
WORKING = {"kind": "P", "launched": "yes", "step": "work", "ask": "no", "build": "none",
           "revising": "no", "change": "none", "review": "none"}
FINISHED = {**WORKING, "step": "none", "review": "due"}


def mixes():
    for values in itertools.product(*states.FACTS.values()):
        yield dict(zip(states.FACTS, values))


def matches(alt, mix):
    return all(mix[k] in allowed for k, allowed in alt.items())


def test_every_pipeline_step_is_in_the_table():
    assert set(pipeline.STEPS) | {None, "stopped"} == set(states.STEP)


def test_every_request_status_is_read():
    assert set(decisions.OPEN) | set(decisions.TERMINAL) == {"open", "answered", "executing", "done", "failed", "stale"}


def test_each_alternative_names_its_state():
    for state in states.STATES:
        for alt in state["when"]:
            mix = next((m for m in mixes() if matches(alt, m)), None)
            assert mix is not None, (state["name"], alt)
            assert states.fits(state["name"], mix)


def test_a_state_that_is_not_an_end_names_who_acts_next():
    ends = {s["name"] for s in states.STATES if s["actor"] is None}
    assert ends == {"gone", "stopped", "recorded", "dismissed", "not-released"}


def test_an_unbuilt_state_has_an_issue_and_no_alternative():
    unbuilt = [s for s in states.STATES if s["unbuilt"]]
    assert [(s["name"], s["unbuilt"], s["when"]) for s in unbuilt] == [("recorded", 385, [])]
    assert all(s["when"] for s in states.STATES if not s["unbuilt"])


def test_moves_join_states():
    names = {s["name"] for s in states.STATES}
    for src, dst, _ in states.MOVES:
        assert src in names | {"any"}
        assert dst in names
    froms = {m[0] for m in states.MOVES}
    for s in states.STATES:
        if s["actor"]:
            assert s["name"] in froms, s["name"]


@pytest.mark.parametrize("step", ["none", "conclude"])
def test_mixes_that_do_not_fit_working(step):
    assert not states.fits("working", {**WORKING, "step": step})


def test_stuck():
    assert states.placed("working", WORKING, 899)[1] is None
    assert states.placed("working", WORKING, 900) == ("session", "stuck")
    asking = {**WORKING, "ask": "human"}
    assert states.placed("asking", asking, 10**6)[1] is None
    assert states.placed("asking", {**WORKING, "ask": "agent"}, 600)[1] == "stuck"
    assert states.placed("finished", FINISHED, 3600)[1] == "stuck"
    assert states.placed("finished", {**FINISHED, "build": "left-open"}, 3600)[1] is None
    revising = {**FINISHED, "revising": "yes"}
    assert states.placed("revising", revising, 900)[1] == "stuck"
    assert states.placed("asking", {**revising, "ask": "human"}, 10**6) == ("human", None)  # a revision that ended blocked
    deciding = {**WORKING, "step": "deciding-merge"}
    assert states.placed("deciding-merge", deciding, 600)[1] == "stuck"
    waiting = {**deciding, "build": "waiting"}
    assert states.placed("deciding-merge", waiting, 600)[1] is None
    assert states.placed("deciding-merge", waiting, 3600)[1] == "stuck"


def test_releasing_and_waiting_limits():
    releasing = {**FINISHED, "change": "deploying"}
    assert states.placed("releasing", releasing, 7199) == ("engine", None)
    assert states.placed("releasing", releasing, 7200)[1] == "stuck"
    recommended = {**FINISHED, "build": "waiting"}
    assert states.placed("recommended", recommended, 7199) == ("human", None)
    assert states.placed("recommended", recommended, 7200)[1] == "stuck"
    assert states.placed("recommended", {**FINISHED, "build": "open"}, 10**6)[1] is None


def test_a_merging_run_waits_longer_for_a_queued_merge():
    queued, executing = {**FINISHED, "build": "queued"}, {**FINISHED, "build": "executing"}
    assert states.placed("merging", queued, 7199) == ("engine", None)
    assert states.placed("merging", queued, 7200)[1] == "stuck"
    assert states.placed("merging", executing, 599) == ("engine", None)
    assert states.placed("merging", executing, 600)[1] == "stuck"


@pytest.mark.parametrize("requests", [[], [{"id": "r1", "status": "done", "result": "merged"}],
                                      [{"id": "r1", "status": "done", "outcome": "⏳ Merge queued\nx"}]])
def test_queue_ended_moves_nothing_without_a_queued_build_request(monkeypatch, requests):
    monkeypatch.setattr(decisions, "for_run_card", lambda card, kind: requests)
    monkeypatch.setattr(states, "move", lambda *a, **k: pytest.fail("moved"))
    states.queue_ended("c", {"state": "CLOSED"})


def test_queue_ended_ends_the_queued_request_with_no_result(monkeypatch):
    req = {"id": "r1", "status": "done", "result": "queued", "outcome": "x"}
    monkeypatch.setattr(decisions, "for_run_card", lambda card, kind: [req])
    monkeypatch.setattr(decisions, "skipped_pipeline", lambda card: None)
    moved = []
    monkeypatch.setattr(states, "move", lambda card, to, args, names: moved.append((to, args["end"], names)))
    states.queue_ended("c", {"state": "CLOSED"})
    assert moved == [("finished", [["r1", ["done"], "failed",
                                    {"result": None, "outcome": "Merge queued, then GitHub did not merge it"}]],
                      ["end_request"])]


def test_a_finished_run_with_no_review_has_no_limit():
    assert states.placed("finished", {**FINISHED, "review": "none"}, 10**6) == ("coordinator", None)
    assert states.placed("finished", {**FINISHED, "review": "due"}, 3600)[1] == "stuck"


def test_every_release_change_state_is_read():
    import re
    text = (Path(__file__).parent.parent / "muster" / "release.py").read_text()
    found = set(re.findall(r'\bstate="([\w-]+)"', text)) | set(re.findall(r'\["state"\] = "([\w-]+)"', text))
    found |= set(re.findall(r'"state": "([\w-]+)"', text)) | set(re.findall(r'"state": "\w+" if \w+ else "([\w-]+)"', text))
    found |= set(release.WAITING) | set(release.OWNED)
    deploy = {"following": "deploy.state", "checking": "deploy.state", "failed": "deploy.state",
              "stuck": "deploy.state", "left": "deploy.state", "fixing": "deploy.state",
              "ask": "release rule state", "wait": "release rule state", "NONE": "a pull request's state"}
    assert found - set(deploy) <= set(states.CHANGE), found - set(deploy) - set(states.CHANGE)


def test_said():
    line = states.said("recommended", "differs", WORKING, 0)
    assert "The records do not fit recommended" in line and "build request none" in line
    assert "working for 16 min" in states.said("working", "stuck", WORKING, 960)


def facts_of(cid):
    return states.facts(states.read(cid))


def set_run(cid, **fields):
    import json
    path = runs.run_dir(cid) / "run.json"
    core.save_json(path, {**json.loads(path.read_text()), **fields})


def piped(cid="t_p1"):
    pipeline_run(cid)
    set_run(cid, launched=True)
    stored.put(cid, "working")
    return cid


def test_facts_of_a_working_pipeline_run(home):
    assert facts_of(piped()) == WORKING


def test_ask_is_human_then_agent_when_held(home):
    cid = piped()
    req = ask(cid)
    steps.save(cid, {**pipeline.load(cid), "request": req["id"]})
    assert facts_of(cid)["ask"] == "human"
    decisions.update(req["id"], holder="orchestrator")
    assert facts_of(cid)["ask"] == "agent"


def test_role_run_kind_and_step(home):
    adhoc_run("t_r1", "fix/x", role="coder", launched=True)
    f = facts_of("t_r1")
    assert (f["kind"], f["step"]) == ("R", "none")


def test_conflict_and_debugger_kinds(home):
    cid = piped()
    set_run(cid, lands="x")
    assert facts_of(cid)["kind"] == "C"
    set_run(cid, lands=None, deploy="y")
    assert facts_of(cid)["kind"] == "D"


def test_unknown_step_passes_through(home):
    cid = piped()
    steps.save(cid, {**pipeline.load(cid), "step": "brand-new"})
    assert facts_of(cid)["step"] == "brand-new"


def request(cid, status, created=None, **fields):
    req = decisions.create("build", cid, status=status, **fields)
    if created:
        req["created_at"] = created
    decisions.save(req)
    return req


BUILD = [
    ("open", {}, "open"), ("answered", {}, "open"),
    ("executing", {"intent": {"action": "merge"}}, "executing"),
    ("executing", {"intent": {"action": "send-back"}}, "open"),
    ("done", {"result": "merged", "outcome": "x"}, "merged"), ("done", {"result": "queued", "outcome": "x"}, "queued"),
    ("done", {"outcome": "✅ Merged x"}, "sent-back"),  # words with no result field say nothing
    ("answered", {"answer": {"by": "rule"}}, "waiting"), ("answered", {"answer": {"by": "orchestrator"}}, "waiting"),
    ("answered", {"answer": {"action": "merge"}}, "open"),
    ("done", {"answer": {"action": "nothing"}}, "left-open"), ("done", {"answer": {"action": "send-back"}}, "sent-back"),
    ("stale", {}, "ended"), ("failed", {}, "ended"),
]


@pytest.mark.parametrize("status_, fields, want", BUILD)
def test_build_fact(home, status_, fields, want):
    cid = piped()
    request(cid, status_, **fields)
    assert facts_of(cid)["build"] == want


def test_build_none_waiting_and_newest(home):
    cid = piped()
    assert facts_of(cid)["build"] == "none"
    request(cid, "stale", created=1)
    request(cid, "open", created=2)
    assert facts_of(cid)["build"] == "open"
    request(cid, "failed", created=3)
    assert facts_of(cid)["build"] == "ended"
    steps.save(cid, {**pipeline.load(cid), "merging": True})
    assert facts_of(cid)["build"] == "waiting"


def test_an_executing_merge_shows_while_the_run_s_own_agent_merges(home):
    """pipeline.build_merge saves merging, waits for GitHub's checks (deciding-merge), then moves to merging with the
    merge request answered by the orchestrator: from then until build_done the merge is under way, as the stored state."""
    cid = piped()
    steps.save(cid, {**pipeline.load(cid), "step": "deciding-merge", "merging": {"choice": "merge"}})
    assert facts_of(cid)["build"] == "waiting"
    assert states.fits("deciding-merge", facts_of(cid))
    request(cid, "answered", created=1, answer={"action": "merge", "by": "orchestrator"})
    assert facts_of(cid)["build"] == "executing"
    assert states.fits("merging", facts_of(cid))
    request(cid, "executing", created=2, intent={"action": "merge"})
    assert facts_of(cid)["build"] == "executing"
    assert states.fits("merging", facts_of(cid))


def test_review_is_due_with_a_review_file_until_cleanup_recorded_the_merge(home):
    """#501: cleanup records the merge in the run's activity folder (progress.mark_resolved)."""
    cid = piped()
    assert facts_of(cid)["review"] == "none"
    d = progress.activity(cid)
    d.mkdir(parents=True)
    (d / "review").write_text("")
    assert facts_of(cid)["review"] == "due"
    progress.mark_resolved(cid, 1)
    assert facts_of(cid)["review"] == "none"


def test_revising(home):
    cid = piped()
    d = progress.activity(cid)
    d.mkdir(parents=True)
    for name, t in (("review", 100), ("revision", 200)):
        (d / name).write_text("")
        os.utime(d / name, (t, t))
    assert facts_of(cid)["revising"] == "yes"
    os.utime(d / "revision", (50, 50))
    assert facts_of(cid)["revising"] == "no"


@pytest.mark.parametrize("state, want", [
    ("merged", "waiting"), ("asked", "waiting"), ("held", "waiting"), ("deploying", "deploying"), ("live", "live"),
    ("released", "live"), ("not-live", "not-live"), ("rolled-back", "rolled-back"), ("never", "none"),
    ("closed", "none"), ("unreleased", "unreleased"), (None, "none"), ("odd", "odd")])
def test_change_fact(home, monkeypatch, state, want):
    cid = piped()
    monkeypatch.setattr(release, "of", lambda c: None if state is None else {"state": state})
    assert facts_of(cid)["change"] == want


def test_read_without_run_json_and_changed(home):
    cid = "t_p2"
    core.save_json(runs.run_dir(cid) / "pipeline.json", {"step": "review", "tasks": []})  # the old code's orphan (#380)
    rec = states.read(cid)
    assert rec["run"] is None and rec["pipeline"] is None
    req = request(cid, "open")
    d = progress.activity(cid)
    d.mkdir(parents=True)
    (d / "tool").write_text("")
    os.utime(runs.run_dir(cid) / "pipeline.json", (100, 100))
    os.utime(d / "tool", (300, 300))
    os.utime(decisions.root() / f"{req['id']}.json", (200, 200))
    assert states.read(cid)["changed"] == 300
    os.utime(d / "tool", (50, 50))
    assert states.read(cid)["changed"] == 200


@pytest.mark.parametrize("when", ["listed", "checked"])
def test_a_request_archived_while_the_records_are_read_still_counts(home, monkeypatch, when):
    """Another process moves the request's file after read() listed it, or right after an is_file() of it."""
    cid = piped()
    live = decisions.root() / f"{request(cid, 'open')['id']}.json"
    later = changed(cid) + 500
    os.utime(live, (later, later))
    listed, is_file = [], Path.is_file

    def move():
        (decisions.root() / "archive").mkdir(exist_ok=True)
        live.rename(decisions.root() / "archive" / live.name)

    def of(card):
        listed.append(card)
        if when == "listed":
            move()

    def checked(path, **k):
        found = is_file(path, **k)
        if found and listed and path == live:
            move()
        return found

    monkeypatch.setattr(release, "of", of)
    monkeypatch.setattr(Path, "is_file", checked)
    assert states.read(cid)["changed"] == later


def test_grouped_matches_for_run_card(home):
    a, b = piped("t_g1"), piped("t_g2")
    request(a, "open", created=1)
    request(a, "done", created=2)
    request(b, "stale", created=3)
    got = states.grouped()
    assert got[a] == decisions.for_run_card(a) and got[b] == decisions.for_run_card(b)


@pytest.fixture
def real_notify(monkeypatch, state_problems):
    monkeypatch.setattr(states, "notify", REAL)


def changed(cid):
    return states.read(cid)["changed"]


def mixed(cid="t_p1"):
    """A pipeline run stored recommended with no build request: its records do not fit."""
    piped(cid)
    stored.put(cid, "recommended")
    return cid


def test_a_working_run_tells_nothing(home, state_problems):
    cid = piped()
    states.sweep(changed(cid) + 1)
    assert state_problems == []


def differences(cid):
    return [p for p in states.record(cid).get("problems") or [] if p["kind"] == "differs"]


def test_a_difference_is_told_once_and_makes_no_card(home, real_notify):
    cid = mixed()
    now = changed(cid) + 121
    states.sweep(now)
    [told] = differences(cid)
    assert told["key"] == f"state:{cid}:differs"
    assert "Stored recommended, and the records do not fit it" in told["text"]
    assert f"recover {cid} --state <name>" in told["text"]
    states.sweep(now)
    assert differences(cid) == [told] and states.told(cid) == {f"state:{cid}:differs"}


def test_a_difference_inside_the_settle_time_is_not_told(home, state_problems):
    cid = mixed()
    states.sweep(changed(cid) + 60)
    assert state_problems == []


def test_a_stuck_working_run_is_told_when_no_agent_works(home, state_problems, monkeypatch):
    cid = piped()
    now = changed(cid) + 901
    monkeypatch.setattr(states, "live", lambda *a: False)
    states.sweep(now)
    assert [(c, s, p) for c, s, p, _ in state_problems] == [(cid, "working", "stuck")]


def test_a_stuck_state_is_told_once_by_its_key_and_makes_no_card(home, real_notify, monkeypatch):
    cid = piped()
    monkeypatch.setattr(states, "live", lambda *a: False)
    now = changed(cid) + 901
    states.sweep(now)
    states.sweep(now)
    assert states.key(cid, "working", "stuck") in states.told(cid)
    assert states.told_path(cid).read_text() == f"state:{cid}:stuck:working\n"


def test_a_working_agent_is_not_stuck(home, state_problems, monkeypatch):
    cid = piped()
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(changed(cid) + 901)
    assert state_problems == []


def test_a_told_stuck_run_is_not_asked_again(home, monkeypatch):
    cid = piped()
    now = changed(cid) + 901
    core.save_json(runs.run_dir(cid) / "state-told", {})  # replaced just below
    (runs.run_dir(cid) / "state-told").write_text(f"state:{cid}:stuck:working\n")
    monkeypatch.setattr(states, "live", lambda *a: pytest.fail("live was called"))
    assert states.check(cid, now)[2] == "stuck"


def test_a_told_open_agent_is_read_again_at_any_age(home, monkeypatch):
    cid = gone()
    (runs.run_dir(cid) / "state-told").write_text(f"state:{cid}:open-agent\n")
    monkeypatch.setattr(states, "live", lambda run, pj, unknown: True)
    assert states.check(cid, changed(cid) + 1)[2] == "open-agent"
    monkeypatch.setattr(states, "live", lambda run, pj, unknown: unknown)
    assert states.check(cid, changed(cid) + 1)[2] == "open-agent"  # unknown keeps the row
    monkeypatch.setattr(states, "live", lambda run, pj, unknown: False)
    assert states.check(cid, changed(cid) + 1)[2] is None


def test_an_unreadable_told_file_is_an_empty_set(home):
    cid = piped()
    (runs.run_dir(cid) / "state-told").mkdir()
    assert states.told(cid) == set()


def test_confirm_false_reads_no_multiplexer(home, monkeypatch):
    cid = piped()
    monkeypatch.setattr(states, "live", lambda *a: pytest.fail("live was called"))
    assert states.check(cid, changed(cid) + 901, confirm=False)[2] == "stuck"


def test_a_finished_run_is_stuck_for_the_coordinator_without_a_live_check(home, state_problems, monkeypatch):
    cid = piped()
    stored.put(cid, "finished")
    steps.save(cid, {"step": None, "pr": "u", "tasks": []})
    d = progress.activity(cid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "review").write_text("")
    monkeypatch.setattr(states, "live", lambda *a: pytest.fail("live was called"))
    states.sweep(changed(cid) + 3601)
    assert [(c, s, p) for c, s, p, _ in state_problems] == [(cid, "finished", "stuck")]


def test_full_access_runs_are_not_checked_but_conflict_runs_are(home, state_problems):
    full, lands = mixed("t_f0000001"), mixed("t_1a000001")
    path = runs.run_dir(full) / "run.json"
    core.save_json(path, {k: v for k, v in json.loads(path.read_text()).items() if k not in ("pipeline", "role")})
    set_run(lands, lands="x")
    states.sweep(max(changed(full), changed(lands)) + 1000)
    assert [(card, name, problem) for card, name, problem, _ in state_problems] == [(lands, "recommended", "differs")]


def test_a_retired_run_is_not_read(home, monkeypatch):
    cid = mixed()
    set_run(cid, retired={"archived": True})
    monkeypatch.setattr(states, "read", lambda *a: pytest.fail("read was called"))
    assert states.check(cid, 10**10) is None


def test_a_pipeline_with_no_run_record_is_an_orphan(home, state_problems):
    cid = "t_0b000001"
    core.save_json(runs.run_dir(cid) / "pipeline.json", {"step": "review", "tasks": []})  # the old code's orphan (#380)
    states.sweep(changed(cid) + 1)
    assert state_problems == []
    states.sweep(changed(cid) + 121)
    assert [(c, p) for c, _, p, _ in state_problems] == [(cid, "orphan")]


def gone(cid="t_6e000001"):
    """An archived run."""
    piped(cid)
    stored.put(cid, "gone")
    return cid


@pytest.mark.parametrize("working, delta, told_it", [(True, 121, True), (False, 121, False), (True, 1, False)])
def test_an_archived_run_card_with_an_open_agent(home, state_problems, monkeypatch, working, delta, told_it):
    cid = gone()
    monkeypatch.setattr(states, "live", lambda *a: working)
    states.sweep(changed(cid) + delta)
    assert [(c, p) for c, _, p, _ in state_problems] == ([(cid, "open-agent")] if told_it else [])


def test_sweep_lists_the_folders_before_it_reads_the_requests(home, state_problems, monkeypatch):
    first = piped("t_a0000001")
    now = changed(first) + 10**6
    monkeypatch.setattr(states, "live", lambda *a: True)
    real = states.grouped

    def grouped():
        mixed("t_1a7e0001")
        return real()

    monkeypatch.setattr(states, "grouped", grouped)
    states.sweep(now)
    assert state_problems == []


def test_one_runs_failing_check_does_not_hide_the_next(home, state_problems, monkeypatch):
    bad, good = mixed("t_b0000001"), mixed("t_b0000002")
    real = states.read

    def read(cid, *a, **k):
        if cid == bad:
            raise ValueError("boom")
        return real(cid, *a, **k)

    monkeypatch.setattr(states, "read", read)
    states.sweep(changed(good) + 121)
    assert [c for c, *_ in state_problems] == [good] and bad in runs.log_path().read_text()


def test_flush_sweeps_once_and_survives_a_failing_sweep(home, monkeypatch):
    calls = []
    monkeypatch.setattr(states, "sweep", lambda now=None: calls.append(1))
    runs.flush()
    assert calls == [1]

    def boom(now=None):
        raise RuntimeError("no")

    monkeypatch.setattr(states, "sweep", boom)
    assert runs.flush() == 0


def test_the_steps_point_at_the_table():
    lines = (Path(__file__).parent.parent / "muster" / "pipeline.py").read_text().splitlines()[:60]
    assert any(line.lstrip().startswith("#") and "muster/states.py" in line for line in lines)


def test_changed_counts_the_release_record_of_a_run_with_a_change(home, monkeypatch):
    """A release that moves several changes at once writes the repo's release record, not an older change's files."""
    cid = piped()
    monkeypatch.setattr(release, "of", lambda c: {"state": "deploying", "repo": "o/r"})
    before = states.read(cid)["changed"]
    release.path("o/r").parent.mkdir(parents=True, exist_ok=True)
    release.path("o/r").write_text("{}")
    os.utime(release.path("o/r"), (before + 500, before + 500))
    assert states.read(cid)["changed"] == before + 500


def test_acts_refines_the_rows_that_name_two_actors():
    assert states.acts("asking", "human", {"ask": "agent"}) == "agent"
    assert states.acts("asking", "human", {"ask": "human"}) == "human"
    assert states.acts("recommended", "human", {"build": "waiting"}) == "engine"
    assert states.acts("recommended", "human", {"build": "open"}) == "human"
    assert states.acts("finished", "coordinator", {"build": "left-open", "review": "due"}) is None
    assert states.acts("finished", "coordinator", {"build": "none", "review": "none"}) is None
    assert states.acts("finished", "coordinator", {"build": "none", "review": "due"}) == "coordinator"
    assert states.acts("merged", "human", {"change": "none"}) == "cleanup"
    assert states.acts("merged", "human", {"change": "waiting"}) == "human"
    assert states.acts("working", "session", {}) == "session"


def test_every_row_and_refined_actor_has_a_sentence():
    for s in states.STATES:
        assert isinstance(states.why(s["name"], s["actor"]), str) and states.why(s["name"], s["actor"])
    for pair in [("asking", "agent"), ("recommended", "engine"), ("finished", None), ("merged", "cleanup")]:
        assert states.why(*pair)
    assert states.why(None, None) is None
    names = {s["name"] for s in states.STATES}
    assert all(name in names for name, _ in states.WHY)


@pytest.mark.parametrize("old, new, name", [
    ("build", "deciding-merge", "deciding-merge"),
    ("finished", None, "finished-skipped"),
    ("left", None, "dismissed"),
])
def test_load_carries_the_saved_step(home, old, new, name):
    cid = piped()
    stored.put(cid, name)
    steps.save(cid, {**pipeline.load(cid), "step": old, "last_skipped": old == "finished"})
    before = runs.load(cid)
    assert pipeline.load(cid)["step"] == new
    before["pipeline_state"]["step"] = new
    assert runs.load(cid) == before


@pytest.mark.parametrize("entry", ["settle", "advance"])
def test_old_step_is_carried_before_move_replay(home, monkeypatch, entry):
    cid = piped()
    steps.save(cid, {**pipeline.load(cid), "step": "build"})
    pending = {"to": "finished", "args": {"patch": {"step": "finished"}}, "n": 4,
               "effects": ["set_blocked", "save_step"], "done": ["set_blocked"], "tries": 0, "error": None}
    states.write_state(cid, name="deciding-merge", count=3, next=pending)
    checked = []
    _, save = states.effects.EFFECTS["save_step"]

    def inspect(card, args, n):
        assert runs.load(card)["pipeline_state"]["step"] == "deciding-merge"
        assert states.stored(card)["next"] == {**pending, "args": {"patch": {"step": None}}}
        assert n == 4
        checked.append(card)
        save(card, args, n)

    monkeypatch.setitem(states.effects.EFFECTS, "set_blocked", ("checked", lambda *a: pytest.fail("done effect repeated")))
    monkeypatch.setitem(states.effects.EFFECTS, "save_step", ("checked", inspect))
    if entry == "settle":
        states.settle(cid)
    else:
        pipeline.advance(runs.load(cid))
    assert checked == [cid]
    assert states.stored(cid)["name"] == "finished"
    assert states.stored(cid)["count"] == 4 and states.stored(cid)["next"] is None
    assert runs.load(cid)["pipeline_state"]["step"] is None
    # A stale answer in the saved record cannot restart a pipeline whose work ended.
    steps.save(cid, {**pipeline.load(cid), "decision": "Retry"})
    monkeypatch.setattr(pipeline, "act", lambda *a: pytest.fail("ended step restarted"))
    pipeline.advance(runs.load(cid))
    assert runs.load(cid)["pipeline_state"]["step"] is None

@pytest.mark.parametrize("name, step", [("recommended", None), ("merged", None), ("merged", "stopped")])
def test_a_blocked_pipeline_still_ended_after_its_pull_request_advanced(home, name, step):
    cid = piped()
    stored.put(cid, name)
    stored.block(cid, "needs_input", "work ended with a block")
    steps.save(cid, {**pipeline.load(cid), "step": step, "last_skipped": step is None, "branch_skipped": False})
    assert states.standing(cid) == "blocked"
    assert runs.ended(cid, "blocked")


@pytest.fixture(params=["C", "D"])
def auxiliary_run(home, request):
    card = "t_a0a0a0a0"
    adhoc_run(card, pipeline=True, launched=True, **{"lands" if request.param == "C" else "deploy": {"head": "h"}})
    steps.save(card, {"step": "coder"})
    stored.put(card, "working")
    return card, request.param


@pytest.mark.parametrize(("name", "step", "launched", "question"), [
    ("launching", None, False, False),
    ("launching", "coder", False, False),
    ("launch-failed", None, False, False),
    ("launch-failed", "coder", False, False),
    ("working", "coder", True, False),
    ("asking", "coder", True, True),
    ("stopped", "stopped", True, False),
    ("gone", None, True, False),
])
def test_conflict_and_debugger_rows(auxiliary_run, name, step, launched, question):
    card, kind = auxiliary_run
    set_run(card, launched=launched)
    stored.put(card, name)
    steps.save(card, {"step": step, **({"request": ask(card)["id"]} if question else {})})
    found = states.check(card, changed(card), confirm=False)
    assert found[0] == name and found[2] is None and found[3]["kind"] == kind
    assert states.fits(name, found[3])
    if name == "gone":  # cleanup can leave any mix of earlier facts
        return
    if name == "launching":
        set_run(card, launched=True)
    else:
        steps.save(card, {"step": "coder" if name == "stopped" else "stopped"})
    invalid = states.check(card, states.stored(card)["since"] + states.SETTLE + 1, confirm=False)
    assert not states.fits(name, invalid[3])
    if name != "stopped":  # placed() does not compare an end state's facts
        assert invalid[2] == "differs"


def test_dismissed_debugger_has_no_work_step(home):
    name = "dismissed"
    card = piped()
    set_run(card, deploy={"repo": "o/r", "branch": "production", "sha": "h"})
    steps.save(card, {"step": None})
    stored.put(card, name)
    got = states.check(card, changed(card), confirm=False)
    assert got[:3] == (name, None, None)
    assert got[3]["kind"] == "D" and states.fits(name, got[3])
    steps.save(card, {"step": "debug"})
    assert not states.fits(name, facts_of(card))


@pytest.mark.parametrize(("name", "step", "pending"), [
    ("deciding-merge", "deciding-merge", None),
    ("merging", "deciding-merge", "answered"),
    ("finished-skipped", None, None),
])
def test_a_debugger_fix_uses_pipeline_rows(home, name, step, pending):
    card = piped()
    set_run(card, deploy={"repo": "o/r", "branch": "production", "sha": "h"})
    steps.save(card, {"step": step, **({"merging": {"choice": "merge"}} if pending else {})})
    if pending:
        request(card, pending, answer={"action": "merge", "by": "orchestrator"})
    stored.put(card, name)
    now = states.stored(card)["since"] + states.SETTLE + 1
    assert states.check(card, now, confirm=False)[2] is None
    steps.save(card, {"step": "stopped"})
    assert states.check(card, now, confirm=False)[2] == "differs"


def test_auxiliary_run_carries_an_old_archive_once(auxiliary_run):
    card, _ = auxiliary_run
    set_run(card, carried=False)
    stored.old_card(card, status="archived")
    states.carry(card)
    gone = states.stored(card)
    assert gone["name"] == "gone" and runs.load(card)["carried"]
    states.carry(card)
    assert states.stored(card) == gone


def test_conflict_and_debugger_mismatches_are_checked(auxiliary_run):
    card, kind = auxiliary_run
    now = states.stored(card)["since"] + states.SETTLE + 1
    assert states.check(card, now, confirm=False)[2:4] == (None, {**WORKING, "kind": kind})
    steps.save(card, {"step": None})
    assert states.check(card, now, confirm=False)[2] == "differs"


def test_conflict_and_debugger_can_go_quiet(auxiliary_run):
    card, _ = auxiliary_run
    activity = progress.activity(card)
    activity.mkdir(parents=True)
    tool = activity / "tool"
    tool.touch()
    last = tool.stat().st_mtime
    now = last + progress.QUIET + 1
    assert states.quiet(card, states.check(card, now, confirm=False), now) == last


@pytest.mark.parametrize("name", ["finished", "gone"])
def test_progress_keeps_the_stored_state_after_cleanup_saw_a_merge(home, name):
    card = piped()
    progress.mark_resolved(card, 1)
    got = (name, states.placed(name, FINISHED)[0], None, FINISHED, 0)
    assert progress.state(card, 2, [], False, got=got)[0].split(":")[0] == name


@pytest.mark.parametrize("entry", ["settle", "advance", "flush"])
def test_confirmed_difference_preserves_pending_move(home, monkeypatch, entry):
    card = piped()
    pending = {"to": "finished", "args": {}, "n": 4, "effects": ["close_sessions"], "done": [], "tries": 0, "error": None}
    states.write_state(card, name="deciding-merge", count=3, next=pending)
    states.problem(card, "differs", "Confirmed mismatch")
    effects = []
    monkeypatch.setitem(states.effects.EFFECTS, "close_sessions", ("checked", lambda *a: effects.append(a)))
    if entry == "settle":
        states.settle(card)
    elif entry == "advance":
        pipeline.advance(runs.load(card))
    else:
        runs.flush()
    assert not effects
    assert states.stored(card)["next"] == pending
    assert differences(card)
    if entry == "flush":
        # Once corrected, one flush clears the hold and the next replays the move.
        states.write_state(card, name="working")
        runs.flush()
        assert not differences(card) and states.stored(card)["next"] == pending
        assert not effects
        runs.flush()
        assert [effect[0] for effect in effects] == [card]
        assert states.stored(card)["next"] is None


def test_confirmed_difference_holds_launch_repair_until_sweep(home):
    card = piped()
    states.write_state(card, name="launching")
    states.problem(card, "differs", "Confirmed mismatch")
    states.settle(card)
    assert states.name_of(card) == "launching"
    states.write_state(card, name="working")
    states.sweep()
    assert not differences(card)


def test_held_pipeline_keeps_its_answer_and_sessions_until_recovered(home, monkeypatch):
    from muster import adhoc

    card = piped()
    req = ask(card)["id"]
    decisions.transition(req, ("open",), "answered", answer={"q": "Retry"})
    steps.save(card, {**pipeline.load(card), "decision": {"action": "retry"}, "request": req})
    states.write_state(card, name="launching")
    states.problem(card, "differs", "Confirmed mismatch")
    acted = []
    monkeypatch.setattr(pipeline, "act", lambda run, state: acted.append(state["decision"]))
    monkeypatch.setattr(pipeline, "close_sessions", lambda *a: pytest.fail("closed held sessions"))
    monkeypatch.setattr(pipeline, "close_orchestrator", lambda *a: pytest.fail("closed held orchestrator"))
    pipeline.advance(runs.load(card))
    assert not acted
    assert decisions.load(req)["status"] == "answered"
    assert adhoc.recover(card, state="asking") == 0
    assert not differences(card)
    pipeline.advance(runs.load(card))
    assert acted == [{"action": "retry"}]


def test_explicit_archive_ends_a_confirmed_hold(home, monkeypatch):
    from muster import inbox

    card = piped()
    req = ask(card)["id"]
    states.problem(card, "differs", "Confirmed mismatch")
    closed = []
    monkeypatch.setattr(pipeline, "close_orchestrator", lambda *a: closed.append("orchestrator"))
    monkeypatch.setitem(states.effects.EFFECTS, "close_sessions", ("checked", lambda *a: closed.append("sessions")))
    assert inbox.end_run(card) is None
    assert states.name_of(card) == "gone"
    assert not states.held(card)
    assert closed == ["orchestrator", "sessions"]
    assert decisions.load(req)["status"] == "stale"
