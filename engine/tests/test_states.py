"""states: the table has one state per mix, and name() reads it."""
import itertools
import json
import os
from pathlib import Path

import pytest

from muster import config, core, decisions, files_backend, pipeline, progress, release, runs, states, status
from tests import steps
from tests.test_status import adhoc_run, ask, card, home, pipeline_run  # noqa: F401  (home is a fixture)

REAL = states.notify
REAL_BOARD = states.board  # conftest.py replaces states.board per test


@pytest.fixture(autouse=True)
def state_problems(monkeypatch):
    """This module tells on purpose: no SETTLE change and no failure after the test (conftest.py has both)."""
    told = []
    monkeypatch.setattr(states, "notify", lambda card, run, state, problem, facts, age: told.append(
        (card, state, problem, facts)))
    yield told
WORKING = {"kind": "P", "card": "ready", "launched": "yes", "step": "work", "ask": "no", "build": "none",
           "revising": "no", "change": "none", "review": "none"}
FINISHED = {**WORKING, "card": "done", "step": "finished", "review": "due"}


def mixes():
    for values in itertools.product(*states.FACTS.values()):
        yield dict(zip(states.FACTS, values))


def matches(alt, mix):
    return all(mix[k] in allowed for k, allowed in alt.items())


def test_every_pipeline_step_is_in_the_table():
    assert set(pipeline.STEPS) | {"finished", "stopped", "left"} == set(states.STEP)


def test_every_request_status_is_read():
    assert set(decisions.OPEN) | set(decisions.TERMINAL) == {"open", "answered", "executing", "done", "failed", "stale"}


def test_no_mix_fits_two_states():
    for mix in mixes():
        fits = [s["name"] for s in states.STATES if any(matches(a, mix) for a in s["when"])]
        assert len(fits) <= 1, (mix, fits)


def test_each_alternative_names_its_state():
    for state in states.STATES:
        for alt in state["when"]:
            mix = next((m for m in mixes() if matches(alt, m)), None)
            assert mix is not None, (state["name"], alt)
            assert states.name(mix)[0] == state["name"]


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


@pytest.mark.parametrize("mix", [
    {**WORKING, "card": "done"},
    {**WORKING, "step": "finished"},
    {**WORKING, "step": "conclude"},
    {**WORKING, "card": "blocked"},
])
def test_illegal_mixes(mix):
    assert states.name(mix) == (None, None, "illegal")


def test_stuck():
    assert states.name(WORKING, 899)[2] is None
    assert states.name(WORKING, 900) == ("working", "session", "stuck")
    asking = {**WORKING, "ask": "human"}
    assert states.name(asking, 10**6)[2] is None
    assert states.name({**WORKING, "ask": "agent"}, 600)[2] == "stuck"
    assert states.name(FINISHED, 3600)[2] == "stuck"
    assert states.name({**FINISHED, "build": "left-open"}, 3600)[2] is None
    revising = {**FINISHED, "revising": "yes"}
    assert states.name(revising, 900)[2] == "stuck"
    assert states.name({**revising, "ask": "human"}, 10**6) == ("asking", "human", None)  # a revision that ended blocked
    deciding = {**WORKING, "step": "build"}
    assert states.name(deciding, 600)[2] == "stuck"
    waiting = {**deciding, "build": "waiting"}
    assert states.name(waiting, 600)[2] is None
    assert states.name(waiting, 3600)[2] == "stuck"


def test_releasing_and_waiting_limits():
    releasing = {**FINISHED, "change": "deploying"}
    assert states.name(releasing, 7199) == ("releasing", "engine", None)
    assert states.name(releasing, 7200)[2] == "stuck"
    recommended = {**FINISHED, "build": "waiting"}
    assert states.name(recommended, 7199) == ("recommended", "human", None)
    assert states.name(recommended, 7200)[2] == "stuck"
    assert states.name({**FINISHED, "build": "open"}, 10**6)[2] is None


def test_a_merging_run_waits_longer_for_a_queued_merge():
    queued, executing = {**FINISHED, "build": "queued"}, {**FINISHED, "build": "executing"}
    assert states.name(queued, 7199) == ("merging", "engine", None)
    assert states.name(queued, 7200)[2] == "stuck"
    assert states.name(executing, 599) == ("merging", "engine", None)
    assert states.name(executing, 600)[2] == "stuck"


@pytest.mark.parametrize("requests", [[], [{"id": "r1", "status": "done", "outcome": "✅ Merged x"}]])
def test_queue_ended_moves_nothing_without_a_queued_build_request(monkeypatch, requests):
    monkeypatch.setattr(decisions, "for_run_card", lambda card, kind: requests)
    monkeypatch.setattr(states, "move", lambda *a, **k: pytest.fail("moved"))
    states.queue_ended("c", {"state": "CLOSED"})


def test_a_finished_run_with_no_review_has_no_limit():
    assert states.name({**FINISHED, "review": "none"}, 10**6) == ("finished", "coordinator", None)
    assert states.name({**FINISHED, "review": "due"}, 3600)[2] == "stuck"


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


def test_legal_move():
    from tests.state_known import legal_move

    m = states.MOVES
    assert legal_move("working", "asking", m)  # direct
    assert legal_move("asking", "finished-skipped", m)  # through working
    assert legal_move("deciding-merge", "merged", m)  # through merging
    assert not legal_move("working", "merged", m)
    assert not legal_move("launching", "finished", m)  # working passes through only from asking
    assert not legal_move("launch-failed", "finished", m)
    assert legal_move("merged", "gone", m) and legal_move("launching", "gone", m)  # anything -> gone
    no_working = [x for x in m if x[:2] != ("asking", "working")]
    assert legal_move("asking", "finished", no_working)  # through revising, one drain: the answer, then the stop
    assert not legal_move("working", "finished", [x for x in m if x[:2] != ("working", "finished")])  # only from asking


def test_said():
    line = states.said(None, "illegal", {**WORKING, "card": "done"}, 0)
    assert "No run state fits" in line and "run card done" in line
    assert "working for 16 min" in states.said("working", "stuck", WORKING, 960)


def board():
    return {c["id"]: c for c in status.cards()}


def test_board_reads_no_comments_under_hermes(home, monkeypatch):
    from muster import hermes_private
    monkeypatch.setattr(config, "standalone", False)
    monkeypatch.setattr(core, "board_db", lambda: "x.db")
    monkeypatch.setattr(hermes_private, "task_rows", lambda db: [("t_1", "T", "blocked", "k", "capability")])
    monkeypatch.setattr(core, "kanban", lambda *a, **k: pytest.fail("kanban was called"))
    assert REAL_BOARD() == {"t_1": {"id": "t_1", "status": "blocked", "block_kind": "capability"}}


def facts_of(cid):
    return states.facts(states.read(cid, board()))


def set_run(cid, **fields):
    import json
    path = runs.run_dir(cid) / "run.json"
    core.save_json(path, {**json.loads(path.read_text()), **fields})


def piped(cid="t_p1"):
    pipeline_run(cid)
    set_run(cid, launched=True)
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
    card("t_r1")
    adhoc_run("t_r1", "fix/x", role="coder", launched=True)
    f = facts_of("t_r1")
    assert (f["kind"], f["step"]) == ("R", "none")


def test_conflict_and_debugger_kinds(home):
    cid = piped()
    set_run(cid, lands="x")
    assert facts_of(cid)["kind"] == "C"
    set_run(cid, lands=None, deploy="y")
    assert facts_of(cid)["kind"] == "D"


def test_card_facts(home):
    assert states.facts(states.read("t_none", board()))["card"] == "archived"
    card("t_b1", "blocked", block_kind="capability")
    card("t_b2", "blocked", block_kind=None)
    adhoc_run("t_b1")
    adhoc_run("t_b2")
    assert facts_of("t_b1")["card"] == "blocked-capability"
    assert facts_of("t_b2")["card"] == "blocked"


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
    ("done", {"outcome": "✅ Merged x"}, "merged"), ("done", {"outcome": "⏳ Merge queued x"}, "queued"),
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
    steps.save(cid, {**pipeline.load(cid), "step": "build", "merging": {"choice": "merge"}})
    assert facts_of(cid)["build"] == "waiting"
    assert states.name(facts_of(cid))[0] == "deciding-merge"
    request(cid, "answered", created=1, answer={"action": "merge", "by": "orchestrator"})
    assert facts_of(cid)["build"] == "executing"
    assert states.name(facts_of(cid))[0] == "merging"
    request(cid, "executing", created=2, intent={"action": "merge"})
    assert facts_of(cid)["build"] == "executing"
    assert states.name(facts_of(cid))[0] == "merging"


def test_review_is_due_with_a_review_file_unless_resolved(home):
    from muster import conversation
    cid = piped()
    assert facts_of(cid)["review"] == "none"
    d = progress.activity(cid)
    d.mkdir(parents=True)
    (d / "review").write_text("")
    assert facts_of(cid)["review"] == "due"
    conversation.update(cid, resolved_at=1)
    assert facts_of(cid)["review"] == "none"


def test_review_is_not_due_once_cleanup_recorded_the_merge_of_a_run_with_no_topic(home):
    """#501: a run with no conversation file has its merge recorded in its activity folder (progress.mark_resolved)."""
    cid = piped()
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
    card(cid)
    core.save_json(runs.run_dir(cid) / "pipeline.json", {"step": "review", "tasks": []})  # the old code's orphan (#380)
    rec = states.read(cid, board())
    assert rec["run"] is None and rec["pipeline"] is None
    req = request(cid, "open")
    d = progress.activity(cid)
    d.mkdir(parents=True)
    (d / "tool").write_text("")
    os.utime(runs.run_dir(cid) / "pipeline.json", (100, 100))
    os.utime(d / "tool", (300, 300))
    os.utime(decisions.root() / f"{req['id']}.json", (200, 200))
    assert states.read(cid, board())["changed"] == 300
    os.utime(d / "tool", (50, 50))
    assert states.read(cid, board())["changed"] == 200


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
    return states.read(cid, board())["changed"]


def notices():
    return [c for c in files_backend.cards(config.settings["board"]) if (c["key"] or "").startswith("state:")]


def mixed(cid="t_p1"):
    """A pipeline run whose run card is done while its step is still work: no state fits."""
    piped(cid)
    card(cid, "done")
    return cid


def test_a_working_run_tells_nothing(home, state_problems):
    cid = piped()
    states.sweep(changed(cid) + 1)
    assert state_problems == []


def test_an_illegal_mix_is_told_once_even_after_the_card_is_archived(home, real_notify):
    cid = mixed()
    now = changed(cid) + 121
    states.sweep(now)
    [one] = notices()
    assert one["key"] == f"state:{cid}:illegal" and one["status"] == "done"
    assert "run card done" in one["body"] and "pipeline step work" in one["body"] and core.PROVENANCE in one["body"]
    states.sweep(now)
    assert len(notices()) == 1
    core.kanban("archive", one["id"])
    states.sweep(now)
    assert len(notices()) == 1 and states.told(cid) == {f"state:{cid}:illegal"}


def test_an_illegal_mix_inside_the_settle_time_is_not_told(home, state_problems):
    cid = mixed()
    states.sweep(changed(cid) + 60)
    assert state_problems == []


def test_a_stuck_working_run_is_told_when_no_agent_works(home, state_problems, monkeypatch):
    cid = piped()
    now = changed(cid) + 901
    monkeypatch.setattr(states, "live", lambda *a: False)
    states.sweep(now)
    assert [(c, s, p) for c, s, p, _ in state_problems] == [(cid, "working", "stuck")]


def test_the_stuck_card_key_holds_the_state(home, real_notify, monkeypatch):
    cid = piped()
    monkeypatch.setattr(states, "live", lambda *a: False)
    states.sweep(changed(cid) + 901)
    assert [c["key"] for c in notices()] == [f"state:{cid}:stuck:working"]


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
    assert states.check(cid, board(), now)[2] == "stuck"


def test_a_told_open_agent_is_read_again_at_any_age(home, monkeypatch):
    cid = gone()
    (runs.run_dir(cid) / "state-told").write_text(f"state:{cid}:open-agent\n")
    monkeypatch.setattr(states, "live", lambda run, pj, unknown: True)
    assert states.check(cid, board(), changed(cid) + 1)[2] == "open-agent"
    monkeypatch.setattr(states, "live", lambda run, pj, unknown: unknown)
    assert states.check(cid, board(), changed(cid) + 1)[2] == "open-agent"  # unknown keeps the row
    monkeypatch.setattr(states, "live", lambda run, pj, unknown: False)
    assert states.check(cid, board(), changed(cid) + 1)[2] is None


def test_an_unreadable_told_file_is_an_empty_set(home):
    cid = piped()
    (runs.run_dir(cid) / "state-told").mkdir()
    assert states.told(cid) == set()


def test_confirm_false_reads_no_multiplexer(home, monkeypatch):
    cid = piped()
    monkeypatch.setattr(states, "live", lambda *a: pytest.fail("live was called"))
    assert states.check(cid, board(), changed(cid) + 901, confirm=False)[2] == "stuck"


def test_a_finished_run_is_stuck_for_the_coordinator_without_a_live_check(home, state_problems, monkeypatch):
    cid = piped()
    card(cid, "done")
    steps.save(cid, {"step": "finished", "pr": "u", "tasks": []})
    d = progress.activity(cid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "review").write_text("")
    monkeypatch.setattr(states, "live", lambda *a: pytest.fail("live was called"))
    states.sweep(changed(cid) + 3601)
    assert [(c, s, p) for c, s, p, _ in state_problems] == [(cid, "finished", "stuck")]


def test_full_access_and_conflict_runs_are_not_checked(home, state_problems):
    full, lands = mixed("t_f0000001"), mixed("t_1a000001")
    path = runs.run_dir(full) / "run.json"
    core.save_json(path, {k: v for k, v in json.loads(path.read_text()).items() if k not in ("pipeline", "role")})
    set_run(lands, lands="x")
    states.sweep(max(changed(full), changed(lands)) + 1000)
    assert state_problems == []


def test_a_retired_run_is_not_read(home, monkeypatch):
    cid = mixed()
    set_run(cid, retired={"archived": True})
    monkeypatch.setattr(states, "read", lambda *a: pytest.fail("read was called"))
    assert states.check(cid, board(), 10**10) is None


def test_a_pipeline_with_no_run_record_is_an_orphan(home, state_problems):
    cid = "t_0b000001"
    card(cid)
    core.save_json(runs.run_dir(cid) / "pipeline.json", {"step": "review", "tasks": []})  # the old code's orphan (#380)
    states.sweep(changed(cid) + 1)
    assert state_problems == []
    states.sweep(changed(cid) + 121)
    assert [(c, p) for c, _, p, _ in state_problems] == [(cid, "orphan")]


def gone(cid="t_6e000001"):
    """A run whose card is not on the board."""
    piped(cid)
    core.kanban("archive", cid)
    return cid


@pytest.mark.parametrize("working, delta, told_it", [(True, 121, True), (False, 121, False), (True, 1, False)])
def test_an_archived_run_card_with_an_open_agent(home, state_problems, monkeypatch, working, delta, told_it):
    cid = gone()
    monkeypatch.setattr(states, "live", lambda *a: working)
    states.sweep(changed(cid) + delta)
    assert [(c, p) for c, _, p, _ in state_problems] == ([(cid, "open-agent")] if told_it else [])


def test_sweep_lists_the_folders_before_it_reads_the_board(home, state_problems, monkeypatch):
    first = piped("t_a0000001")
    now = changed(first) + 10**6
    monkeypatch.setattr(states, "live", lambda *a: True)
    real = status.cards

    def cards():
        mixed("t_1a7e0001")
        return real()

    monkeypatch.setattr(status, "cards", cards)
    states.sweep(now)
    assert state_problems == []


def test_sweep_reads_the_board_through_states_board(home, state_problems, monkeypatch):
    cid = mixed("t_b0000003")
    seen = []
    monkeypatch.setattr(states, "board", lambda: seen.append(1) or {})
    states.sweep(changed(cid) + 121)
    assert seen == [1]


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


DIFFERENCES = {375: "pipeline.py", 376: "progress.py", 379: "release.py",
               381: "pipeline.py", 385: "pipeline.py", 386: "pipeline.py",
               397: "adhoc.py"}


@pytest.mark.parametrize("issue,name", DIFFERENCES.items())
def test_each_difference_has_its_comment(issue, name):
    lines = (Path(__file__).parent.parent / "muster" / name).read_text().splitlines()
    assert any("muster/states.py" in line and f"issue #{issue}" in line for line in lines)


def test_the_steps_point_at_the_table():
    lines = (Path(__file__).parent.parent / "muster" / "pipeline.py").read_text().splitlines()[:60]
    assert any(line.lstrip().startswith("#") and "muster/states.py" in line for line in lines)


def test_changed_counts_the_release_record_of_a_run_with_a_change(home, monkeypatch):
    """A release that moves several changes at once writes the repo's release record, not an older change's files."""
    cid = piped()
    monkeypatch.setattr(release, "of", lambda c: {"state": "deploying", "repo": "o/r"})
    before = states.read(cid, board())["changed"]
    release.path("o/r").parent.mkdir(parents=True, exist_ok=True)
    release.path("o/r").write_text("{}")
    os.utime(release.path("o/r"), (before + 500, before + 500))
    assert states.read(cid, board())["changed"] == before + 500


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
