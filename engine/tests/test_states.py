"""states: the table has one state per mix, and name() reads it."""
import itertools
import os

import pytest

from muster import core, decisions, pipeline, progress, release, runs, states, status
from tests.test_status import adhoc_run, ask, card, home, pipeline_run  # noqa: F401  (home is a fixture)

WORKING = {"kind": "P", "card": "ready", "launched": "yes", "step": "work", "ask": "no", "build": "none",
           "revising": "no", "change": "none"}
FINISHED = {**WORKING, "card": "done", "step": "finished"}


def mixes():
    for values in itertools.product(*states.FACTS.values()):
        yield dict(zip(states.FACTS, values))


def matches(alt, mix):
    return all(mix[k] in allowed for k, allowed in alt.items())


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
    assert ends == {"gone", "stopped", "recorded", "dismissed"}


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
    {**FINISHED, "build": "queued"},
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
    assert states.name({**revising, "ask": "human"}, 900)[2] is None
    deciding = {**WORKING, "step": "build"}
    assert states.name(deciding, 600)[2] == "stuck"
    waiting = {**deciding, "build": "waiting"}
    assert states.name(waiting, 600)[2] is None
    assert states.name(waiting, 3600)[2] == "stuck"


def test_said():
    line = states.said(None, "illegal", {**WORKING, "card": "done"}, 0)
    assert "No run state fits" in line and "run card done" in line
    assert "working for 16 min" in states.said("working", "stuck", WORKING, 960)


def board():
    return {c["id"]: c for c in status.cards()}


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
    pipeline.save(cid, {**pipeline.load(cid), "request": req["id"]})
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
    pipeline.save(cid, {**pipeline.load(cid), "step": "brand-new"})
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
    pipeline.save(cid, {**pipeline.load(cid), "merging": True})
    assert facts_of(cid)["build"] == "waiting"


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
    ("closed", "none"), (None, "none"), ("odd", "odd")])
def test_change_fact(home, monkeypatch, state, want):
    cid = piped()
    monkeypatch.setattr(release, "of", lambda c: None if state is None else {"state": state})
    assert facts_of(cid)["change"] == want


def test_read_without_run_json_and_changed(home):
    cid = "t_p2"
    card(cid)
    pipeline.save(cid, {"step": "review", "tasks": []})
    rec = states.read(cid, board())
    assert rec["run"] is None and rec["pipeline"]["step"] == "review"
    req = request(cid, "open")
    d = progress.activity(cid)
    d.mkdir(parents=True)
    (d / "tool").write_text("")
    os.utime(pipeline.path(cid), (100, 100))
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
