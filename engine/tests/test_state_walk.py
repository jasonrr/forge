"""state walk: one test per move of states.MOVES, each driven through the real code.

This is the script to run after any change to a state or a move: bash scripts/test-engine.sh tests/test_state_walk.py -v.

Each walk builds a run in state A with the engine's own code, checks it reads as A, makes the move with a real function of
muster, and checks the run reads as B and the "After:" facts the move's text names. conftest.py's state_problems fixture
checks each state the tests look at; this module checks each move, and test_every_move_is_walked fails when MOVES gains a
move nobody walks. A move the code cannot make yet is in NOT_WALKED with its issue; a move the code makes to another
state than the table says is in DIFFERS with its issue and is xfail(strict, raises=AssertionError), so it fails the day
the code is fixed. An xfail walk reaches its state A in a fixture, checked by at(), so a broken setup is an error and never
reads as the known difference.
"""
import argparse
import json
import shutil
import time
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.pipeline as pipeline
import muster.runs as runs
import muster.sendback as sendback
import muster.states as states
from tests import test_conflicts as conflict_walk
from tests.test_conflicts import w  # noqa: F401 - w is a fixture
from tests.test_orchestrator_build import asked, builds, yb  # noqa: F401 - yb is a fixture
from tests.test_orchestrator_hold import answers
from tests.test_pipeline_branch import br, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_bug import asked as root_asked
from tests.test_pipeline_bug import bug  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import (
    PLAN,
    PR,
    advance,
    answer,
    closed,
    fakes,
    pipe,  # noqa: F401 - fixture
    requests,
    run,
    settle,
    state,
    stuck,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import RUN, clone, machine  # noqa: F401 - fixtures

SEEN = set()  # (state, actor) pairs that says() saw
pytestmark = pytest.mark.xdist_group("state_walk")  # one worker runs this module, so the SEEN check at its end sees every walk
WALKED = {}  # (a, b) -> the test whose walk ends in b, as the table says
DIFFERS = {}  # (a, b) -> the issue: the code makes this move to another state; differs() registers the walk, xfail
DIFFERS_TEST = {}  # (a, b) -> the name of that walk
NOT_WALKED = {}


def walks(a, b):
    """Register a walk with only fixture arguments so test_move_crash_walk can call it directly."""
    def mark(fn):
        WALKED.setdefault((a, b), fn.__name__)
        return fn
    return mark


def differs(a, b, issue, why):
    """Record that the code makes the move a -> b end elsewhere (issue), and mark the walk xfail(strict) on an
    AssertionError only: any other error in it fails."""
    def mark(fn):
        DIFFERS[(a, b)] = issue
        DIFFERS_TEST[(a, b)] = fn.__name__
        return pytest.mark.xfail(strict=True, raises=AssertionError, reason=why if why.startswith(f"issue #{issue}:") else f"issue #{issue}: {why}")(fn)
    return mark


def at(card, want):
    """An xfail walk's setup reached state want, else a RuntimeError (never an AssertionError, which reads as xfail)."""
    facts, name = states.facts(states.read(card)), states.name_of(card)
    if name != want or not states.fits(name, facts):
        raise RuntimeError(f"the setup did not reach {want}: {name} {facts}")


def state_of(cid, moving=False):
    """The run's stored state, which its records must fit. moving: read inside a call that may be an effect of a move,
    whose state is stored after its effects: then the state the move goes to."""
    facts, name = states.facts(states.read(cid)), states.name_of(cid)
    if moving and (pending := states.stored(cid)["next"]):
        name = pending["to"]
    assert states.fits(name, facts), (name, facts)  # not placed(): it compares no end state
    says(cid, name, states.placed(name, facts)[0], facts)
    return name


def says(cid, name, row_actor, facts):
    """The engine's one answer at this state: who acts, why, and words that fit both."""
    from muster import progress

    waits = progress.needs(decisions.open_requests()).get(cid, [])
    actor = progress.who_acts((name, row_actor, None, facts, 0.0), waits, cid)
    assert actor in ("human", "agent", "session", "coordinator", "engine", "cleanup", "nobody", None), actor
    why = states.why(name, actor)
    assert isinstance(why, str) and why, (name, actor)
    got = (name, row_actor, None, facts, 0.0)
    key, text, _ = progress.state(cid, time.time(), waits, False, got=got)
    assert isinstance(text, str) and text, (name, key)
    assert "no question open" not in text, (name, text)
    assert key.split(":", 1)[0] == name, (name, key, text)
    if actor == "human" and name in ("asking", "launch-failed", "finished-skipped", "recommended"):
        assert "Your decision" in text, (name, text)
    if actor != "human":
        assert "Your decision" not in text, (name, actor, text)
    SEEN.add((name, actor))


@pytest.fixture(autouse=True)
def an_old_review_due(request, monkeypatch):
    """Every walk into a state of states.ENDS_REVIEWS takes a review of an older commit along: it is due just before the
    move, and no longer after it."""
    real, made, old = states.move, set(), {"head": "old", "cycle": None}  # no walk keeps the head `old`

    def move(card, to, *a, **k):
        if (to in states.ENDS_REVIEWS and card not in made and (states.stored(card) or {}).get("name") != to
                and (runs.run_dir(card) / "run.json").is_file()):
            states.keep(card, "review_due", old)
            made.add(card)
        return real(card, to, *a, **k)
    monkeypatch.setattr(states, "move", move)
    yield
    if any(name == request.node.name and b in states.ENDS_REVIEWS for (_, b), name in WALKED.items()):
        assert made, "the walk made no move that ends the review that is due"
    for card in made:  # not None: a walk into finished leaves the review of its own head due
        assert runs.load(card).get("review_due") != old, (card, states.stored(card))


def test_every_move_is_walked():
    import re

    moves = {(a, b) for a, b, _ in states.MOVES}
    for pair in moves:
        assert sum(pair in group for group in (WALKED, DIFFERS, NOT_WALKED)) == 1, ("in none or several", pair)
    assert (set(WALKED) | set(DIFFERS) | set(NOT_WALKED)) - moves == set(), "a walk or an entry for a move MOVES lacks"
    for pair, name in WALKED.items():  # read here, not in walks(): a mark stacked above @walks comes after it
        assert not [m for m in getattr(globals()[name], "pytestmark", []) if m.name == "xfail"], (
            f"{name} is xfail: register it with differs(), not walks()")
    for pair, why in NOT_WALKED.items():
        assert re.search(r"issue #[1-9]\d*", why), pair
    for pair, issue in DIFFERS.items():
        assert isinstance(issue, int) and issue >= 1, pair
        [mark] = [m for m in globals()[DIFFERS_TEST[pair]].pytestmark if m.name == "xfail"]
        assert f"issue #{issue}" in mark.kwargs["reason"] and mark.kwargs["strict"] is True, pair
        assert mark.kwargs["raises"] is AssertionError, pair


@walks("working", "gone")
def test_conflict_working_to_gone(w):
    conflict_walk.look()
    [run] = conflict_walk.made()
    assert state_of(run["card"]) == "working" and pipeline.load(run["card"])["step"] == "coder"
    conflict_walk.resolve(run)
    assert conflict_walk.reviewed(w, run)["step"] == "land"
    assert state_of(run["card"]) == "working"
    conflict_walk.flushed(w, run)
    assert conflict_walk.tip(w) != w["head"] and conflict_walk.landed(w, run)
    assert state_of(run["card"]) == "gone"
    runs.flush()
    assert conflict_walk.landed(w, run)


@pytest.fixture(params=["C", "D"])
def launch_auxiliary(request, monkeypatch):
    """Start through conflict discovery or the deploy debugger's launch path."""
    world = request.getfixturevalue("w" if request.param == "C" else "env")

    def launch():
        if request.param == "C":
            conflict_walk.look()
            [child] = conflict_walk.made()
            return child
        try:
            return adhoc.launch_run(world["clone"]["path"], "fix/not-live-ccccccc", "Not live", None,
                                    bug="The deploy failed.", deploy=RUN_DEPLOY)
        except core.LaunchError:
            [child] = [runs.load(path.parent.name) for path in runs.runs_dir().glob("*/run.json")]
            return child

    def begin(effect):
        with monkeypatch.context() as m:
            m.setattr(pipeline, "begin", effect)
            child = launch()
        assert states.facts(states.read(child["card"]))["kind"] == request.param
        return {"card": child["card"]}
    return begin, world["world"]


def test_auxiliary_launch_recovery(launch_auxiliary, monkeypatch):
    launch, _ = launch_auxiliary
    p = launch(lambda *args: None)
    assert state_of(p["card"]) == "launching"
    with monkeypatch.context() as m:
        m.setattr(pipeline, "begin", refuse)
        assert adhoc.recover(p["card"]) == 1
    assert state_of(p["card"]) == "launch-failed"
    assert states.blocked(p["card"])["kind"] == "capability"
    assert adhoc.recover(p["card"]) == 0
    assert state_of(p["card"]) == "working"
    assert run(p)["launched"] and states.blocked(p["card"]) is None


@pytest.mark.parametrize("source", ["launching", "launch-failed", "working"])
def test_stop_auxiliary_run(launch_auxiliary, source):
    launch, world = launch_auxiliary
    if source == "launch-failed":
        world.prompt = "lost"  # retain a recorded session, as required for Stop of a failed launch
    begin = (lambda *args: None) if source == "launching" else pipeline.begin
    p = launch(begin)
    world.prompt = None
    stop_walk(p, source)
    from muster import inbox

    assert inbox.archive(argparse.Namespace(card=p["card"])) == 0
    assert state_of(p["card"]) == "gone"


@pytest.mark.parametrize("choice, target", [("Retry", "working"), ("Stop the pipeline", "stopped")])
def test_answer_auxiliary_block(launch_auxiliary, choice, target):
    launch, world = launch_auxiliary
    p = launch(pipeline.begin)
    card = p["card"]
    assert state_of(card) == "working"
    (Path(run(p)["worktree"]) / "BLOCKED.md").write_text("Need: help\n")
    if states.facts(states.read(card))["kind"] == "C":
        conflict_walk.flushed({"world": world}, run(p))
    else:
        settle({**p, "world": world})
    assert state_of(card) == "asking"
    rid = answer(p, choice)
    advance(p)
    assert state_of(card) == target
    assert decisions.load(rid)["status"] == "done"
    assert decisions.wait(card) is None and not state(p)["request"]


# -- launch ------------------------------------------------------------------------------------------------------

def launch_plan(machine, clone, srt, tmp_path, monkeypatch, begin=None):
    """A --plan launch whose last step, pipeline.begin (the first session), is the one given: None leaves it unrun.
    The run stands as launch_run saved it before any session: not blocked, launched no."""
    p = fakes(machine, srt, monkeypatch)
    clone["path"].mkdir(exist_ok=True)
    plan = clone["path"] / "plan.md"
    plan.write_text(PLAN)
    real = pipeline.begin
    monkeypatch.setattr(pipeline, "begin", begin or (lambda run, s: None))
    try:
        p["card"] = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan))["card"]
    except core.LaunchError:
        p["card"] = machine["made"][0]
    monkeypatch.setattr(pipeline, "begin", real)
    return p


def refuse(run, state):
    raise core.LaunchError("no window")


@walks("launching", "working")
def test_launching_to_working(machine, clone, srt, tmp_path, monkeypatch):
    p = launch_plan(machine, clone, srt, tmp_path, monkeypatch)
    assert state_of(p["card"]) == "launching"
    assert adhoc.recover(p["card"]) == 0
    assert state_of(p["card"]) == "working" and run(p)["launched"] is True


@walks("launching", "launch-failed")
def test_launching_to_launch_failed(machine, clone, srt, tmp_path, monkeypatch):
    p = launch_plan(machine, clone, srt, tmp_path, monkeypatch)
    assert state_of(p["card"]) == "launching"
    monkeypatch.setattr(pipeline, "begin", refuse)
    assert adhoc.recover(p["card"]) == 1
    assert state_of(p["card"]) == "launch-failed"
    assert states.blocked(p["card"])["kind"] == "capability"


@walks("launch-failed", "working")
def test_launch_failed_to_working(machine, clone, srt, tmp_path, monkeypatch):
    p = launch_plan(machine, clone, srt, tmp_path, monkeypatch, begin=refuse)
    assert state_of(p["card"]) == "launch-failed"
    assert adhoc.recover(p["card"]) == 0  # recover runs the first session itself: the run never rests in launching
    assert state_of(p["card"]) == "working"
    assert run(p)["launched"] is True and states.blocked(p["card"]) is None  # launched saved, the block cleared


# -- a pipeline run at work ----------------------------------------------------------------------------------------

@walks("working", "working")
def test_working_to_working(br, monkeypatch):
    count = states.stored(br["card"])["count"]
    assert state_of(br["card"]) == "working"
    order = []  # "saved": the steps record saved with the reviewer's session; "started": the reviewer's session starts
    real_save, real_ensure = pipeline.save, launcher.ensure

    def save(card, st):
        if any(r.get("role") == "reviewer" for r in st.get("sessions", ())):
            order.append("saved")
        real_save(card, st)

    def ensure(rec, *a, **k):
        if rec.get("role") == "reviewer":
            order.append("started")
        return real_ensure(rec, *a, **k)
    monkeypatch.setattr(pipeline, "save", save)
    monkeypatch.setattr(launcher, "ensure", ensure)
    settle(br)  # the coder's check passes: the next step starts
    assert state_of(br["card"]) == "working" and state(br)["step"] == "review"
    assert "started" in order and order.index("saved") < order.index("started")  # recorded before it starts
    assert states.stored(br["card"])["count"] > count and states.stored(br["card"])["next"] is None  # the step change was a move


@walks("asking", "asking")
def test_asking_to_asking_reserves_one_restart(pipe, monkeypatch):
    quiet_restart(pipe, monkeypatch)


def test_auxiliary_restart_reserves_one_replacement(launch_auxiliary, monkeypatch):
    launch, world = launch_auxiliary
    quiet_restart({**launch(pipeline.begin), "world": world}, monkeypatch)


def quiet_restart(pipe, monkeypatch):
    from muster import pipeline_quiet
    from tests.test_pipeline_loop import agents

    agents(pipe, "working")
    rec = state(pipe)["sessions"][0]
    directory = runs.run_dir(pipe["card"])
    launcher.append_receipt(directory, {"sha256": rec["sha256"]}, {"session_id": rec["pane"]}, rec["prompt"]["at"])
    monkeypatch.setattr(pipeline_quiet, "AFTER", 0)
    advance(pipe)
    assert state_of(pipe["card"]) == "asking"
    [req] = requests(pipe)
    decisions.answer_part(req["id"], 0, ("Restart", [1]), 1, lambda parts: decisions.compose(req, parts))

    reserved = []

    def after_reservation(*args):
        assert state_of(pipe["card"]) == "asking"
        assert states.stored(pipe["card"])["next"] is None
        new = state(pipe)["sessions"][0]
        assert new["pane"] is None and new["brief"] == rec["brief"]
        assert new["settings"] != rec["settings"]
        assert rec["pane"] not in pipe["world"].agents
        reserved.append(new["settings"])

    monkeypatch.setattr(pipeline, "ensure_sessions", after_reservation)
    advance(pipe)
    assert len(reserved) == 1


@walks("working", "asking")
def test_working_to_asking(br):
    assert state_of(br["card"]) == "working"
    stuck(br)
    assert state_of(br["card"]) == "asking"
    [req] = requests(br)
    assert req["status"] == "open" and state(br)["request"] == req["id"]
    assert decisions.wait(br["card"]) and state(br)["code"]


def stuck_run(p):
    stuck(p)
    assert state_of(p["card"]) == "asking"


@walks("asking", "working")
def test_asking_to_working(br):
    stuck_run(br)
    rid = answer(br, "Retry")
    advance(br)
    assert state_of(br["card"]) == "working"
    assert decisions.load(rid)["status"] == "done" and decisions.wait(br["card"]) is None
    s = state(br)
    assert not any(s.get(k) for k in ("request", "why", "code", "decision"))


def stop_walk(p, start):
    from muster import stopping

    card = p["card"]
    assert state_of(card) == start
    stopping.request(card)
    assert stopping.advance(card)["shutdown"] == {"phase": "stopped", "error": None}
    assert state_of(card) == "stopped"


@walks("launching", "stopped")
def test_launching_to_stopped(machine, clone, srt, tmp_path, monkeypatch):
    stop_walk(launch_plan(machine, clone, srt, tmp_path, monkeypatch), "launching")


@walks("working", "stopped")
def test_role_working_to_stopped(clone, srt):
    card = adhoc.launch_run(clone["path"], "fix/x", "Work", clone["brief"], role="coder", verify="pytest -q")["card"]
    stop_walk({"card": card}, "working")
    facts = states.facts(states.read(card))
    assert facts["kind"] == "R" and facts["step"] == "none" and facts["ask"] == "no"
    assert states.fits("stopped", facts)


@walks("launch-failed", "stopped")
def test_partial_launch_to_stopped(machine, clone, srt):
    machine["world"].prompt = "lost"
    with pytest.raises(core.LaunchError, match="launch failed at prompt"):
        adhoc.launch_run(clone["path"], "fix/x", "Work", clone["brief"], role="coder", verify="pytest -q")
    stop_walk({"card": machine["made"][0]}, "launch-failed")


@walks("deciding-merge", "stopped")
def test_deciding_merge_to_stopped(br, monkeypatch):
    from tests.test_pipeline_loop import draft_pr

    with launcher.launch_lock(runs.run_dir(br["card"])):
        states.write_state(br["card"], name="deciding-merge")
        pipeline.save(br["card"], {**state(br), "step": "deciding-merge", "pr": PR})
    draft_pr(br, monkeypatch)
    stop_walk(br, "deciding-merge")


@walks("asking", "stopped")
def test_asking_to_stopped(br, monkeypatch):
    stuck_run(br)
    from tests.test_pipeline_loop import draft_pr

    draft_pr(br, monkeypatch)
    panes = [r["pane"] for r in state(br)["sessions"]]
    answer(br, "Stop the pipeline")
    advance(br)
    from muster import stopping

    assert stopping.public(br["card"]) == {"phase": "stopped", "error": None}
    assert state_of(br["card"]) == "stopped" and state(br)["step"] == "stopped"
    assert set(panes) <= set(closed(br))


def clean_finish(p):
    """Every step passes: the pull request is read back and the run completes (a human-mode run)."""
    to_conclude(p)
    p["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    settle(p)


@walks("working", "finished")
def test_working_to_finished(br):
    to_conclude(br)
    assert state_of(br["card"]) == "working"
    quiet = decisions.create("question", br["card"], ask="quiet", held=True, status="answered")
    release = decisions.create("question", br["card"], release={"ask": "release", "repo": "o/r"},
                               **decisions.asked("build", "Release this change?", [{"label": "Release now"}]),
                               choices=[["Release now"]])
    br["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    settle(br)
    assert state_of(br["card"]) == "finished" and states.blocked(br["card"]) is None
    assert state(br)["verdict"]["head"] == "h1"  # the fake pull request's head
    assert decisions.load(quiet["id"])["status"] == "stale"
    assert decisions.load(release["id"])["status"] == "open"


@walks("working", "finished-skipped")
def test_working_to_finished_skipped(br):
    stuck(br)
    answer(br, "Skip")
    advance(br)
    br["fail"] = None
    to_review_skipped(br)
    assert state_of(br["card"]) == "working"
    advance(br)
    assert state_of(br["card"]) == "finished-skipped"
    assert states.blocked(br["card"])["kind"] == "needs_input" and br["ready"] == 0  # the pull request stays a draft


def to_review_skipped(p):
    from tests.test_pipeline_branch import reviewed
    from tests.test_pipeline_loop import findings, to_review

    to_review(p)
    findings(p)
    settle(p)
    reviewed(p, [], [])
    assert state(p)["step"] == "conclude"


@walks("working", "deciding-merge")
def test_working_to_deciding_merge(yb):
    to_conclude(yb)
    assert state_of(yb["card"]) == "working"
    yb["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    settle(yb)
    assert state_of(yb["card"]) == "deciding-merge" and state(yb)["step"] == "deciding-merge"


@walks("deciding-merge", "finished")
def test_deciding_merge_to_finished(yb):
    asked(yb)
    assert state_of(yb["card"]) == "deciding-merge"
    answers(yb, 1, choice="ask", reason="needs a person")
    advance(yb)
    assert state_of(yb["card"]) == "finished" and states.blocked(yb["card"]) is None


@walks("asking", "recorded")
def test_asking_to_recorded(bug, monkeypatch):
    from muster import publish

    monkeypatch.setattr(publish, "record_check", lambda *args: "https://github.com/o/r/issues/99")
    root_asked(bug)
    assert state_of(bug["card"]) == "asking"
    answer(bug, "Record it")
    advance(bug)
    assert state_of(bug["card"]) == "recorded" and state(bug)["step"] is None
    assert states.blocked(bug["card"]) is None


@walks("asking", "dismissed")
def test_asking_to_dismissed(bug):
    root_asked(bug)
    assert state_of(bug["card"]) == "asking"
    answer(bug, "Dismiss it")
    advance(bug)
    assert state_of(bug["card"]) == "dismissed" and state(bug)["step"] is None
    assert states.blocked(bug["card"]) is None


# -- a finished run: review, merge, release ------------------------------------------------------------------------

import argparse  # noqa: E402

import muster.config as config  # noqa: E402
import muster.launcher as launcher  # noqa: E402
import muster.release as release  # noqa: E402
import muster.status as status  # noqa: E402
from tests import stored  # noqa: E402
from tests.test_decisions import LINES  # noqa: E402
from tests.test_release import FakeGh  # noqa: E402


def github(br, monkeypatch):
    """GitHub as test_release.FakeGh keeps it: the run's pull request (PR) is open at head h1 and `gh pr merge` merges it,
    as commit c1. gh.observed lists the run's state seen inside each merge call."""
    fake = FakeGh()
    fake.prs[PR] = {"url": PR, "number": 1, "state": "OPEN", "headRefName": "fix/x", "headRefOid": "h1",
                    "baseRefName": "main", "isDraft": False, "isCrossRepository": False, "mergeStateStatus": "CLEAN",
                    "autoMergeRequest": None, "mergeCommit": None, "title": "Build it", "statusCheckRollup": []}
    fake.observed, fake.merge_error, fake.reverting = [], None, False  # reverting: git is FakeGh's (a roll back's revert)
    fake.facts = []  # the run's facts inside each merge call
    other = core.run

    def run_(argv, env=None, timeout=300, **kwargs):
        if argv[:3] == ["gh", "pr", "merge"] and argv[3] == PR:
            fake.observed.append(state_of(br["card"], moving=True))
            fake.facts.append(states.facts(states.read(br["card"])))
            if fake.merge_error:
                raise core.CommandError(fake.merge_error)
            fake.merge(1, "Build it")
            return ""
        if argv[0] in ("gh", "/bin/sh") or (argv[0] == "git" and fake.reverting):
            return fake(argv, env=env, **kwargs)
        return other(argv, env=env)
    monkeypatch.setattr(core, "run", run_)
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    # decisions.give_prompt runs: its send reaches the fake agent's inbox, whose UserPromptSubmit hook leaves the
    # evidence give_prompt waits for (launcher.prompt_seen), as the real hook does.
    monkeypatch.setattr(decisions, "SEEN_WAIT", 1)
    br["world"].on_submit = lambda text: launcher.prompt_seen(runs.run_dir(br["card"]), {"prompt": text,
                                                                                          "session_id": "s1"})
    br["gh"] = fake
    return br


@pytest.fixture
def ship(br, monkeypatch):
    return github(br, monkeypatch)


def recommend_args(p, tmp_path, choice="merge", feedback=None):
    """The arguments of the coordinator's recommend, as the CLI gives them, on the run's pull request at head h1."""
    (tmp_path / "review.md").write_text("Looks good." + LINES)
    (tmp_path / "activation.md").write_text("none: tests only.")
    if feedback:
        (tmp_path / "feedback.md").write_text(feedback)
    args = argparse.Namespace(run_card=p["card"], pr=PR, head="h1", choice=choice, review=str(tmp_path / "review.md"),
                              feedback=str(tmp_path / "feedback.md") if feedback else None, summary=None,
                              activation=str(tmp_path / "activation.md"))
    return args


def recommend(p, tmp_path, choice="merge", feedback=None):
    """The coordinator's recommend, as the CLI runs it, on the run's pull request at the head the review read."""
    assert decisions.recommend(recommend_args(p, tmp_path, choice, feedback)) == 0
    [req] = [r for r in builds(p) if r["status"] == "open"]
    return req


def finished_run(p):
    clean_finish(p)
    assert state_of(p["card"]) == "finished"


@walks("finished", "recommended")
def test_finished_to_recommended(ship, tmp_path):
    finished_run(ship)
    req = recommend(ship, tmp_path)
    assert state_of(ship["card"]) == "recommended"
    assert req["head"] == "h1" and req["pr"] == PR


def skipped_run(p):
    """A run that finished with task 1 skipped: its pull request is a draft and its card blocked."""
    stuck(p)
    answer(p, "Skip")
    advance(p)
    p["fail"] = None
    to_review_skipped(p)
    advance(p)
    assert state_of(p["card"]) == "finished-skipped"
    p["gh"].prs[PR]["isDraft"] = True


@walks("finished-skipped", "recommended")
def test_finished_skipped_to_recommended(ship, tmp_path):
    skipped_run(ship)
    # The table's "the human asked for it" is this flag: the human's Skip answer, which recommend reads as draft_ok.
    assert decisions.skipped_pipeline(ship["card"])
    recommend(ship, tmp_path)
    assert state_of(ship["card"]) == "recommended"


def tap(p, action):
    """The human's tap on the open build request, then the engine carries it out."""
    [req] = [r for r in builds(p) if r["status"] == "open"]
    decisions.transition(req["id"], ("open",), "answered", answer={"action": action})
    decisions.execute(req["id"])
    return decisions.load(req["id"])


@walks("recommended", "merging")
def test_recommended_to_merging(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    assert state_of(ship["card"]) == "recommended"
    tap(ship, "merge")
    assert ship["gh"].observed == ["merging"]  # the run read as merging inside the merge call: the request was executing


@walks("merging", "merged")
def test_merging_to_merged(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    req = tap(ship, "merge")
    assert ship["gh"].observed == ["merging"]
    assert state_of(ship["card"]) == "merged"
    assert req["status"] == "done" and decisions.result_of(req) == "merged"


@pytest.fixture
def recommended_run(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    at(ship["card"], "recommended")
    return ship


def test_a_recommended_run_waits_until_its_merge_needs_a_decision(recommended_run):
    from muster import progress, status

    p = recommended_run
    card = p["card"]
    [req] = builds(p)
    pr = p["gh"].prs[PR]

    def shown():
        snap = status.snapshot()
        row = next(r for r in snap["runs"] if r["card"] == card)
        request = next(r for r in snap["requests"] if r["id"] == req["id"])
        assert row["run_state"] == "recommended" and decisions.load(req["id"])["status"] == "open"
        return row, request["unready"]

    pr.update(mergeStateStatus="BLOCKED", statusCheckRollup=[{"__typename": "CheckRun", "name": "ci",
                                                        "status": "IN_PROGRESS"}])
    old = time.time() - 900
    decisions.reading(req, pr, old)
    row, stop = shown()
    assert (row["actor"], stop["stuck"]) == ("nobody", False)
    assert stop["why"] in row["why"] and stop["why"] in row["text"]
    assert row["why"].endswith(f" (read {progress.hm(old)})") and row["text"].endswith(row["why"])
    assert "Your decision" not in row["text"]
    assert state_of(card) == "recommended"

    question = decisions.create("question", card, questions=[{"text": "Choose a name"}], choices=[[]])
    row, _ = shown()
    assert row["actor"] == "human" and "a request waits for you" in row["why"] and row["why"] in row["text"]
    decisions.transition(question["id"], ("open",), "done")
    assert shown()[0]["actor"] == "nobody"

    got = ("recommended", "human", None, {"build": "waiting"}, 0.0)
    assert progress.who_acts(got, [], card) == "engine"

    pr["statusCheckRollup"][0].update(status="COMPLETED", conclusion="FAILURE")
    decisions.reading(req, pr)
    row, stop = shown()
    assert (row["actor"], stop["stuck"]) == ("human", True)
    assert stop["why"] in row["why"] and stop["why"] in row["text"]
    assert "Your decision" in row["text"]

    pr.update(mergeStateStatus="CLEAN", statusCheckRollup=[])
    decisions.reading(req, pr)
    row, stop = shown()
    assert (row["actor"], stop) == ("human", None)
    assert row["why"] == states.why("recommended", "human") and "Your decision" in row["text"]


@walks("merging", "recommended")
def test_merging_to_recommended(recommended_run):
    recommended_run["gh"].merge_error = "gh pr merge: exit 1\nthe base branch policy prohibits the merge"
    tap(recommended_run, "merge")
    assert recommended_run["gh"].observed == ["merging"]
    assert state_of(recommended_run["card"]) == "recommended"
    assert [r for r in builds(recommended_run) if r["status"] == "open"]


@walks("recommended", "revising")
def test_recommended_to_revising(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    assert state_of(ship["card"]) == "recommended"
    req = tap(ship, "send-back")
    assert state_of(ship["card"]) == "revising"
    assert req["status"] == "done" and decisions.result_of(req) == "delivered"  # the feedback reached the agent


@walks("recommended", "finished")
def test_recommended_to_finished_by_leave_open(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    req = tap(ship, "nothing")
    assert state_of(ship["card"]) == "finished"
    assert req["status"] == "done" and req["outcome"].startswith("⏸ Left open")


# -- a yolo run's own agent merges ---------------------------------------------------------------------------------

REAL_VIEW = decisions.view  # yb replaces it with a fixed answer


@pytest.fixture
def yship(yb, monkeypatch):
    """yb with the real gh read (decisions.view) over ship's GitHub. The rule's own conditions (paths, checks) are
    release.merge_rule, stubbed as test_orchestrator_build does; GitHub's merge is the fake."""
    monkeypatch.setattr(decisions, "view", REAL_VIEW)
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    return github(yb, monkeypatch)


def orchestrator_merge(p):
    asked(p)
    assert state_of(p["card"]) == "deciding-merge"
    answers(p, 1, choice="merge", reason="small and tested")
    advance(p)


@walks("deciding-merge", "merging")
def test_deciding_merge_to_merging(yship):
    orchestrator_merge(yship)
    assert yship["gh"].observed == ["merging"]


def test_a_run_s_own_merge_ends_merged_in_one_call(yship):
    orchestrator_merge(yship)
    assert state_of(yship["card"]) == "merged"  # a merge happens inside one call: the look after it sees merged
    [req] = builds(yship)
    assert req["answer"] == {"action": "merge", "by": "orchestrator"} and decisions.result_of(req) == "merged"


# -- a push from outside, a revision ---------------------------------------------------------------------------------

@walks("recommended", "finished")
def test_recommended_to_finished_by_an_outside_push(ship, tmp_path):
    import muster.inbox as inbox

    finished_run(ship)
    req = recommend(ship, tmp_path)
    assert state_of(ship["card"]) == "recommended"
    ship["gh"].prs[PR]["headRefOid"] = "h2"  # someone pushed to the branch
    assert inbox.stale(req).startswith("Not shown: stale: PR moved")
    assert state_of(ship["card"]) == "finished"
    assert runs.load(ship["card"])["review_due"] == {"head": "h2", "cycle": None}


def stop_hook(p, monkeypatch):
    """The agent's turn ends: its stop hook, then the flush's drain of what the hook queued."""
    import argparse
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    adhoc.hook(argparse.Namespace(card=p["card"], event="stop", url=None))
    runs.drain(p["card"])


def sent_back_run(p, tmp_path):
    finished_run(p)
    recommend(p, tmp_path, "send-back", feedback="Rename x.")
    tap(p, "send-back")
    assert state_of(p["card"]) == "revising"


@walks("revising", "finished")
def test_revising_to_finished(ship, tmp_path, monkeypatch):
    import muster.publish as publish

    sent_back_run(ship, tmp_path)
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)  # the revision's push: recorded by pipe's fakes
    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None, None))  # the pull request's new head
    stop_hook(ship, monkeypatch)
    assert state_of(ship["card"]) == "finished"
    assert runs.load(ship["card"])["review_due"] == {"head": "h2", "cycle": None}  # a review of the new head


@walks("revising", "finished")
def test_revising_to_finished_with_no_new_commit(ship, tmp_path, monkeypatch):
    """The agent ends its turn at the head sent back and, nudged once, stops again: it judged nothing needs to change.
    The revision ends with a review due for that same head, and the coordinator's recommend at it is accepted."""
    import muster.progress as progress
    import muster.publish as publish

    sent_back_run(ship, tmp_path)
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)  # nothing new to push
    stop_hook(ship, monkeypatch)  # its turn ends with no new commit: the pull request is still at h1
    assert state_of(ship["card"]) == "revising"
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    monkeypatch.setattr(adhoc, "branch_heads", lambda run: (["git"], "h1", "h1"))  # the worktree at GitHub's head, h1
    typed = []
    monkeypatch.setattr(decisions, "give_prompt", lambda rid, run, text, **_: typed.append(text))
    ship["world"].agents[run(ship)["pane"]]["agent_status"] = "idle"  # the multiplexer: its turn is over
    adhoc.revised(run(ship))  # the flush's look starts the idle clock
    adhoc.revised(run(ship))  # idle: the nudge
    assert len(typed) == 1 and state_of(ship["card"]) == "revising"
    adhoc.revised(run(ship))  # still idle at h1: the revision ends
    assert state_of(ship["card"]) == "finished" and len(typed) == 1
    assert runs.load(ship["card"])["review_due"] == {"head": "h1", "cycle": 2}  # the same head, reviewed once more
    assert decisions.wait(ship["card"]) is None
    assert sendback.state(progress.mtimes(ship["card"])) is None  # no revision is due
    recommend(ship, tmp_path)  # at h1: no revision is due, so #398's refusal lets it through
    assert state_of(ship["card"]) == "recommended"


def test_an_undelivered_nudge_asks_the_human_and_ends_no_revision(ship, tmp_path, monkeypatch):
    """#398: the revision ends at the head sent back only when the nudge reached the agent. Its session gone, the nudge is
    not sent: the next stop opens the stalled wait, and no review of that head is due."""
    import muster.publish as publish

    sent_back_run(ship, tmp_path)
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
    stop_hook(ship, monkeypatch)
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    monkeypatch.setattr(adhoc, "branch_heads", lambda run: (["git"], "h1", "h1"))
    typed = []
    monkeypatch.setattr(decisions, "give_prompt", lambda rid, run, text, **_: typed.append(text) or
                        "Not sent: the agent's session is gone, so Muster did not send it")
    ship["world"].agents[run(ship)["pane"]]["agent_status"] = "idle"
    adhoc.revised(run(ship))  # the clock starts
    adhoc.revised(run(ship))  # the nudge, not sent
    adhoc.revised(run(ship))  # still idle at h1
    assert len(typed) == 1
    assert runs.load(ship["card"]).get("review_due") is None
    assert adhoc.opened(ship["card"], "stalled")  # the human is asked
    assert state_of(ship["card"]) == "asking"


def blocked_revision(p, tmp_path, monkeypatch):
    """A sent-back role that ended its turn blocked: its run stays done, a wait asks the human."""
    from pathlib import Path

    sent_back_run(p, tmp_path)
    (Path(run(p)["worktree"]) / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    stop_hook(p, monkeypatch)


@walks("revising", "asking")
def test_revising_to_asking(ship, tmp_path, monkeypatch):
    blocked_revision(ship, tmp_path, monkeypatch)
    assert decisions.wait(ship["card"])
    assert state_of(ship["card"]) == "asking"
    facts = states.facts(states.read(ship["card"]))
    assert states.placed("asking", facts) == ("human", None)


def prompt_hook(p, monkeypatch, text="Leave the body; rename x only."):
    """The human types into the agent's pane: its UserPromptSubmit hook. A role run's hook only saves the event."""
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": text,
                                                             "session_id": "s1"})))
    adhoc.hook(argparse.Namespace(card=p["card"], event="prompt", url=None))


@walks("asking", "revising")
def test_asking_to_revising(ship, tmp_path, monkeypatch):
    from pathlib import Path

    blocked_revision(ship, tmp_path, monkeypatch)
    assert state_of(ship["card"]) == "asking"
    wait = decisions.wait(ship["card"])["id"]
    (Path(run(ship)["worktree"]) / "BLOCKED.md").unlink()  # the agent goes on: its note is gone
    prompt_hook(ship, monkeypatch)
    runs.drain(ship["card"])  # the flush delivers the saved prompt: adhoc.deliver closes the note's wait
    assert state_of(ship["card"]) == "revising"
    assert states.placed("revising", states.facts(states.read(ship["card"]))) == ("session", None)
    assert decisions.wait(ship["card"]) is None and decisions.load(wait)["status"] == "done"


def test_a_finished_pipelines_failed_stop_with_a_newer_prompt_goes_back_to_revising(ship, tmp_path, monkeypatch):
    """Issue #171: the note's wait failed to open, and the human answered in the pane before the next try."""
    import io
    from pathlib import Path

    from muster import events

    sent_back_run(ship, tmp_path)
    card = ship["card"]
    (Path(run(ship)["worktree"]) / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    real, failed = events.open_wait, []

    def fails_once(*a, **k):
        if not failed:
            failed.append(1)
            raise core.CommandError("the wait is not written")
        return real(*a, **k)
    monkeypatch.setattr(events, "open_wait", fails_once)
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    adhoc.hook(argparse.Namespace(card=card, event="stop", url=None))  # saved only: a role's hook delivers nothing
    prompt_hook(ship, monkeypatch)  # saved behind the stop
    runs.drain(card)
    assert run(ship)["pipeline"] and failed and runs.pending(card) == []
    assert state_of(card) == "revising" and states.stored(card)["name"] == "revising"
    runs.flush()
    runs.flush()
    assert state_of(card) == "revising" and states.stored(card)["name"] == "revising"
    assert decisions.wait(card) is None and adhoc.blocked_questions(card, "open") == []


def blocked_behind(p, tmp_path, monkeypatch):
    """A real pipeline run's sent-back coder whose note arrives while a merge conflict notice is open: (that notice's
    wait, the Blocked request). Issue #171."""
    from pathlib import Path

    from muster import events

    sent_back_run(p, tmp_path)
    card = p["card"]
    events.open_wait(adhoc.as_link(run(p)), "Muster is stuck on the merge conflicts of x.",
                     f"{card}:conflicts:x", "conflicts")  # as conflicts.tell opens it: no move
    other = decisions.wait(card)["id"]
    (Path(run(p)["worktree"]) / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    stop_hook(p, monkeypatch)
    [req] = adhoc.blocked_questions(card, "open")
    assert run(p)["pipeline"] and decisions.wait(card)["id"] == other and state_of(card) == "asking"
    assert "I cannot edit the pull request body" in req["questions"][0]["text"]
    return other, req


def answer_note(req, value):
    """What muster decisions answer does for one question."""
    decisions.answer_part(req["id"], 0, decisions.shape(req, 0, value), 1, lambda parts: decisions.compose(req, parts))


@pytest.mark.parametrize("behind", [False, True], ids=["own-wait-card", "another-wait-card"])
def test_a_finished_pipelines_blocked_coder_asks_and_a_typed_answer_resumes_it(ship, tmp_path, monkeypatch, behind):
    from pathlib import Path

    card, typed = ship["card"], []
    if behind:
        req = blocked_behind(ship, tmp_path, monkeypatch)[1]
    else:
        blocked_revision(ship, tmp_path, monkeypatch)
        [req] = adhoc.blocked_questions(card, "open")

    def pane_takes(rid, to, text, since=0):
        (Path(run(ship)["worktree"]) / "BLOCKED.md").unlink()  # the agent goes on: its note is gone
        prompt_hook(ship, monkeypatch, text)
        typed.append((to["pane"], text))
    monkeypatch.setattr(decisions, "give_prompt", pane_takes)
    answer_note(req, "Leave the body")
    runs.flush()
    assert typed == [(run(ship)["pane"], "Leave the body")] and state_of(card) == "revising"
    assert states.stored(card)["name"] == "revising" and decisions.wait(card) is None
    assert decisions.load(req["id"])["status"] == "done"


def test_stop_the_run_on_a_finished_pipelines_blocked_coder_archives_it(ship, tmp_path, monkeypatch):
    other, req = blocked_behind(ship, tmp_path, monkeypatch)
    answer_note(req, adhoc.STOP)
    runs.flush()
    card = ship["card"]
    assert state_of(card) == "gone" and states.stored(card)["name"] == "gone"
    assert states.standing(card) == "gone" and decisions.load(other)["status"] == "done"
    assert decisions.load(req["id"])["outcome"] == adhoc.STOPPED


def test_a_prompt_in_the_pane_answers_a_finished_pipelines_blocked_coder(ship, tmp_path, monkeypatch):
    from pathlib import Path

    other, req = blocked_behind(ship, tmp_path, monkeypatch)
    card = ship["card"]
    (Path(run(ship)["worktree"]) / "BLOCKED.md").unlink()  # the agent goes on: its note is gone
    prompt_hook(ship, monkeypatch)  # its hook ends the question, and saves the prompt
    runs.flush()  # not runs.drain: the flush looks at the question before it delivers the prompt
    assert state_of(card) == "revising" and states.stored(card)["name"] == "revising"
    assert decisions.wait(card) is None and decisions.load(other)["status"] == "done"
    runs.flush()
    assert decisions.load(req["id"])["status"] == "stale" and state_of(card) == "revising"
    assert "blocked_request" not in run(ship)


def test_asking_after_a_revision_to_finished_in_one_flush(ship, tmp_path, monkeypatch):
    """The other exit of that asking mix: the human answers, and the agent finishes its revision before the flush
    delivers the prompt. One drain delivers the prompt, then the stop: the looks see asking, then finished."""
    from pathlib import Path

    import muster.publish as publish

    blocked_revision(ship, tmp_path, monkeypatch)
    assert state_of(ship["card"]) == "asking"
    (Path(run(ship)["worktree"]) / "BLOCKED.md").unlink()
    prompt_hook(ship, monkeypatch)
    monkeypatch.setattr(publish, "publish", lambda run, *a, **k: None)
    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None, None))
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("{}"))
    adhoc.hook(argparse.Namespace(card=ship["card"], event="stop", url=None))  # saved behind the prompt
    runs.drain(ship["card"])
    assert state_of(ship["card"]) == "finished"
    assert runs.load(ship["card"])["review_due"] == {"head": "h2", "cycle": None}


# -- recommend while a revision is due: no move of the table, refused (#398) -------------------------------------

@pytest.fixture
def revising_run(ship, tmp_path):
    sent_back_run(ship, tmp_path)
    at(ship["card"], "revising")
    return ship


@pytest.fixture
def asking_revision_run(ship, tmp_path, monkeypatch):
    """The asking mix of a revision: its block is clear, revising yes, a wait asks the human."""
    blocked_revision(ship, tmp_path, monkeypatch)
    at(ship["card"], "asking")
    return ship


@pytest.mark.parametrize("merged", [False, True])
def test_ended_pull_request_clears_a_blocked_revision(asking_revision_run, merged):
    from tests.test_github_walk import hand_merge, later

    p = asking_revision_run
    if merged:
        hand_merge(p["gh"])
    else:
        p["gh"].prs[PR].update(state="CLOSED", closedAt=later())
    runs.flush()
    assert decisions.wait(p["card"]) is None
    assert states.facts(states.read(p["card"]))["ask"] == "no"
    assert state_of(p["card"]) == "finished"
    assert adhoc.blocked_questions(p["card"], *decisions.PENDING) == []
    adhoc.deliver(run(p), {"event": "ended"})  # replay has no second question or move
    runs.flush()
    assert state_of(p["card"]) == ("merged" if merged else "finished")


def test_old_ended_event_after_reopening_preserves_revision(asking_revision_run):
    from muster import progress
    from tests.test_github_walk import later

    p = asking_revision_run
    card = p["card"]
    wait = decisions.wait(card)
    questions = adhoc.blocked_questions(card, *decisions.PENDING)
    revision = progress.activity(card) / "revision"
    assert revision.exists() and questions
    p["gh"].prs[PR].update(state="CLOSED", closedAt=later())
    runs.enqueue(card, "ended", "the pull request was merged or closed")
    p["gh"].prs[PR].update(state="OPEN", closedAt=None)
    runs.drain(card)
    assert state_of(card) == "asking"
    assert decisions.wait(card) == wait
    assert revision.exists()
    assert adhoc.blocked_questions(card, *decisions.PENDING) == questions


@pytest.mark.parametrize("newer", ["wait", "revision"])
def test_old_ended_event_preserves_newer_work(asking_revision_run, newer):
    import os

    from muster import progress

    p = asking_revision_run
    card = p["card"]
    closed = int(time.time()) + 60
    p["gh"].prs[PR].update(state="CLOSED", closedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(closed)))
    wait = decisions.wait(card)
    wait["created_at"] = closed + (10 if newer == "wait" else -10)
    decisions.save(wait)
    revision = progress.activity(card) / "revision"
    stamp = closed + (10 if newer == "revision" else -10)
    os.utime(revision, (stamp, stamp))
    questions = adhoc.blocked_questions(card, *decisions.PENDING)
    runs.enqueue(card, "ended", "the pull request was merged or closed")
    runs.drain(card)
    assert state_of(card) == "asking"
    assert decisions.wait(card) == wait
    assert revision.exists()
    assert adhoc.blocked_questions(card, *decisions.PENDING) == questions


@walks("asking", "finished")
def test_asking_revision_to_finished_on_closed_pull_request(ship, tmp_path, monkeypatch):
    blocked_revision(ship, tmp_path, monkeypatch)
    test_ended_pull_request_clears_a_blocked_revision(ship, False)


def test_recommend_while_revising_is_refused(revising_run, tmp_path):
    assert decisions.recommend(recommend_args(revising_run, tmp_path)) != 0  # at the reviewed head, h1
    assert state_of(revising_run["card"]) == "revising"


def test_recommend_while_asking_during_a_revision_is_refused(asking_revision_run, tmp_path):
    assert decisions.recommend(recommend_args(asking_revision_run, tmp_path)) != 0
    assert state_of(asking_revision_run["card"]) == "asking"


# -- release -------------------------------------------------------------------------------------------------------

import time  # noqa: E402

CHECK = "true"  # the repo's live check: FakeGh answers a /bin/sh -c command with its own exit status
RUN_DEPLOY = {"repo": "o/r", "branch": "production", "sha": "c1"}


@pytest.fixture
def rship(ship, clone, monkeypatch):
    """ship, in a repo that deploys from production and asks before releasing. The run's card is the only run the release
    pass knows; GitHub is FakeGh."""
    monkeypatch.setitem(config.settings, "repos", [f"o/r={clone['path']}"])
    monkeypatch.setitem(config.settings, "deploy_branch", ["o/r=production"])
    monkeypatch.setitem(config.settings, "live_check", [f"o/r={CHECK}"])
    monkeypatch.setattr(launcher, "base_of", lambda clone, configured=None: ("main", None))
    return ship


def merged_run(p, tmp_path):
    finished_run(p)
    recommend(p, tmp_path)
    tap(p, "merge")
    assert state_of(p["card"]) == "merged"


def release_asked(p, tmp_path):
    """Merged, and the release pass has enrolled the run and asked Release now."""
    merged_run(p, tmp_path)
    release.releases()
    [req] = [r for r in decisions.for_run_card(p["card"], "question") if r["status"] == "open"]
    assert req["release"]["ask"] == "release" and state_of(p["card"]) == "merged"
    return req


def releasing_run(p, tmp_path):
    req = release_asked(p, tmp_path)
    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    return req


def deploy_run(conclusion="success"):
    return {"databaseId": 1, "status": "completed", "conclusion": conclusion, "workflowName": "deploy",
            "url": "https://github.com/o/r/actions/runs/1"}


@walks("merged", "releasing")
def test_merged_to_releasing(rship, tmp_path):
    req = release_asked(rship, tmp_path)
    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert state_of(rship["card"]) == "releasing"
    assert decisions.load(req["id"])["outcome"].startswith("🚀 Releasing")
    assert rship["gh"].branches["production"] == ["c0", "c1"]  # a fast-forward to the merge commit
    # the commit's CI run was read (release.tested): gh run list on main for c1
    assert any(argv[:3] == ["gh", "run", "list"] and argv[argv.index("--commit") + 1] == "c1"
               and argv[argv.index("--branch") + 1] == "main" for argv, _ in rship["gh"].calls)


@walks("merged", "releasing")
def test_merged_to_releasing_needs_a_ci_run_that_passed(rship, tmp_path):
    """Issue #379: a tap on a commit whose CI run failed moves nothing. Run again and passed, the next tap releases it."""
    rid = release_asked(rship, tmp_path)["id"]
    rship["gh"].ci["c1"] = [deploy_run("failure")]
    decisions.transition(rid, ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert state_of(rship["card"]) == "merged" and rship["gh"].branches["production"] == ["c0"]
    rship["gh"].ci["c1"] = [deploy_run()]
    decisions.transition(release.load("o/r")["standing"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert state_of(rship["card"]) == "releasing" and rship["gh"].branches["production"] == ["c0", "c1"]


def not_released_run(p, tmp_path, standing=False):
    """Don't release on the request the merge made, or (`standing`) on the one a refused release leaves."""
    rid = release_asked(p, tmp_path)["id"]
    if standing:
        p["gh"].untested.add("c1")
        decisions.transition(rid, ("open",), "answered", answer={"q": release.NOW})
        release.releases()
        rid = release.load("o/r")["standing"]
        assert state_of(p["card"]) == "merged"
    decisions.transition(rid, ("open",), "answered", answer={"q": release.DONT})
    release.releases()
    assert state_of(p["card"]) == "not-released" and release.load("o/r")["standing"] is None


@walks("merged", "not-released")
def test_merged_to_not_released(rship, tmp_path):
    not_released_run(rship, tmp_path)


@walks("merged", "not-released")
def test_merged_to_not_released_from_the_standing_request(rship, tmp_path):
    not_released_run(rship, tmp_path, standing=True)


def next_merge(p, monkeypatch):
    """Another run's pull request merges after this one's and the release pass asks about it: its open request."""
    import muster.progress as progress

    fix = {"repo": "o/r", "title": "Fix it", "launch": {"base": "main", "branch": "fix/it"}}
    real_records = status.records
    monkeypatch.setattr(status, "records", lambda *args, **kwargs: [*real_records(*args, **kwargs), ("t_fix", fix, None)])
    stored.make("t_fix", fix)
    progress.touch("t_fix", "launched")
    progress.touch("t_fix", "review", FIX)
    progress.mark_resolved("t_fix", time.time())  # its stored state must fit the records the release pass moves it on
    p["gh"].merge(2, "Fix it")
    release.releases()
    [req] = [r for r in decisions.for_run_card("t_fix", "question") if r["status"] == "open"]
    assert {"c1", "c2"} <= {e["sha"] for e in req["release"]["changes"]}
    return req


def no_release_asked(p):
    """No release request is open, and none comes on the next pass."""
    release.releases()
    assert release.load("o/r")["standing"] is None
    assert not [r for r in decisions.open_requests() if r.get("release") and r["status"] == "open"]


@walks("merged", "not-released")
def test_merged_to_not_released_from_a_newer_request(rship, tmp_path, monkeypatch):
    """The change waits as held, with no request of its own: the answer on the newer request that lists it moves it."""
    own = release_asked(rship, tmp_path)["id"]
    newer = next_merge(rship, monkeypatch)
    assert decisions.load(own)["status"] == "stale" and release.of(rship["card"])["state"] == "held"
    assert state_of(rship["card"]) == "merged"
    decisions.transition(newer["id"], ("open",), "answered", answer={"q": release.DONT})
    release.releases()
    assert state_of(rship["card"]) == "not-released"
    no_release_asked(rship)


@walks("merged", "not-released")
@pytest.mark.parametrize("standing", [False, True])
def test_merged_to_not_released_when_the_run_is_enrolled_after_the_answer(rship, tmp_path, monkeypatch, standing):
    """No tap moves it: the answer named its commit before the release pass knew the run, so take() moves it."""
    merged_run(rship, tmp_path)
    unread = rship["gh"].prs.pop(PR)  # GitHub does not give its pull request yet, so the pass does not enroll it
    rid = next_merge(rship, monkeypatch)["id"]
    if standing:
        rship["gh"].untested.add("c2")
        decisions.transition(rid, ("open",), "answered", answer={"q": release.NOW})
        release.releases()  # refused: the standing request lists the commit too
        rid = release.load("o/r")["standing"]
    decisions.transition(rid, ("open",), "answered", answer={"q": release.DONT})
    release.releases()
    assert release.of(rship["card"]) is None and state_of(rship["card"]) == "merged"
    rship["gh"].prs[PR] = unread
    release.releases()
    assert release.of(rship["card"])["state"] == "unreleased" and state_of(rship["card"]) == "not-released"
    no_release_asked(rship)


@walks("not-released", "releasing")
def test_not_released_to_releasing(rship, tmp_path, monkeypatch):
    not_released_run(rship, tmp_path)
    req = next_merge(rship, monkeypatch)
    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()
    assert release.load("o/r")["deploy"]["sha"] == "c2" and state_of(rship["card"]) == "releasing"


@walks("releasing", "live")
def test_releasing_to_live(rship, tmp_path):
    releasing_run(rship, tmp_path)
    assert state_of(rship["card"]) == "releasing"
    rship["gh"].runs["c1"] = [deploy_run()]
    release.deploys()
    assert state_of(rship["card"]) == "live"


@walks("releasing", "not-live")
def test_releasing_to_not_live(rship, tmp_path):
    releasing_run(rship, tmp_path)
    assert state_of(rship["card"]) == "releasing"
    rship["gh"].runs["c1"] = [{**deploy_run("failure"), "databaseId": 55}]
    release.deploys()
    assert state_of(rship["card"]) == "not-live"


def not_live_run(p, tmp_path, monkeypatch):
    releasing_run(p, tmp_path)
    p["gh"].runs["c1"] = [{**deploy_run("failure"), "databaseId": 55}]
    release.deploys()
    assert state_of(p["card"]) == "not-live"


@pytest.fixture
def not_live(rship, tmp_path, monkeypatch):
    not_live_run(rship, tmp_path, monkeypatch)
    at(rship["card"], "not-live")
    return rship



def fallback_answer(p, choice):
    release.unfound(RUN_DEPLOY, "the debugger found no cause")
    release.rollbacks()
    rid = release.load("o/r")["deploy"]["request"]
    req = decisions.load(rid)
    assert choice in req["choices"][0]
    decisions.transition(rid, ("open",), "answered", answer={"q": choice})
    release.rollbacks()
    return rid


@walks("not-live", "recorded")
def test_not_live_to_recorded(not_live, monkeypatch):
    from muster import publish

    monkeypatch.setattr(publish, "record_check", lambda *args: "https://github.com/o/r/issues/99")
    rid = fallback_answer(not_live, "Record it")
    assert decisions.load(rid)["status"] == "done"
    assert state_of(not_live["card"]) == "recorded" and state(not_live)["step"] is None
    assert release.load("o/r")["deploy"]["state"] == "left"


@walks("not-live", "dismissed")
def test_not_live_to_dismissed(not_live, monkeypatch):
    from muster import publish

    monkeypatch.setattr(publish, "record_check", lambda *args: pytest.fail("Dismiss it published"))
    rid = fallback_answer(not_live, "Dismiss it")
    assert decisions.load(rid)["status"] == "done"
    assert state_of(not_live["card"]) == "dismissed" and state(not_live)["step"] is None
    assert release.load("o/r")["deploy"]["state"] == "left"


def test_pending_fallback_record_can_archive_and_keep_release_request(not_live, monkeypatch):
    from muster import inbox, publish

    calls = []
    def post(owner, record):
        calls.append(record)
        if len(calls) == 1:
            raise core.LaunchError("GitHub unavailable")
        return "https://github.com/o/r/issues/99"
    monkeypatch.setattr(publish, "record_check", post)
    rid = fallback_answer(not_live, "Record it")
    assert decisions.load(rid)["status"] == "answered"
    card = not_live["card"]
    assert states.stored(card)["next"] is None
    assert inbox.archive(argparse.Namespace(card=card)) == 0
    assert states.name_of(card) == "gone" and decisions.load(rid)["status"] == "answered"
    release.rollbacks()
    assert states.name_of(card) == "gone" and decisions.load(rid)["status"] == "done"
    assert calls[0] == calls[1] and state(not_live)["sessions"] == []

@walks("not-live", "merged")
def test_not_live_to_merged(rship, tmp_path, monkeypatch):
    not_live_run(rship, tmp_path, monkeypatch)
    rship["gh"].reverting = True
    assert release.roll_back(RUN_DEPLOY)  # the human's Roll back
    for _ in range(12):  # the pass reverts, releases the revert and follows its deploy
        release.tick()
        d = release.load("o/r")["deploy"]
        if d["rollback"] and d["state"] in release.FOLLOWED:
            break
    else:
        raise AssertionError(f"the revert was not released and followed: {d}")
    assert state_of(rship["card"]) == "not-live"  # while the revert deploys, the change stays not-live
    rship["gh"].runs[d["sha"]] = [deploy_run()]
    release.deploys()  # the revert's deploy passed and the live check passed
    assert state_of(rship["card"]) == "merged"
    assert release.of(rship["card"])["state"] == "rolled-back"  # waits to be released again


FIX = "https://github.com/o/r/pull/2"


@walks("not-live", "live")
def test_not_live_to_live(rship, tmp_path, monkeypatch):
    import muster.progress as progress

    not_live_run(rship, tmp_path, monkeypatch)
    # a fix from another run: its card is done, its pull request merged after this one, and the release pass enrolls it
    fix = {"repo": "o/r", "title": "Fix it", "launch": {"base": "main", "branch": "fix/it"}}
    real_records = status.records
    monkeypatch.setattr(status, "records", lambda *args, **kwargs: [*real_records(*args, **kwargs), ("t_fix", fix, None)])
    stored.make("t_fix", fix)
    progress.touch("t_fix", "launched")
    progress.touch("t_fix", "review", FIX)
    progress.mark_resolved("t_fix", time.time())  # its stored state must fit the records the release pass moves it on
    rship["gh"].merge(2, "Fix it")
    release.releases()
    [req] = [r for r in decisions.for_run_card("t_fix", "question") if r["status"] == "open"]
    decisions.transition(req["id"], ("open",), "answered", answer={"q": release.NOW})
    release.releases()  # Release now: production moves to the fix's merge commit
    assert release.load("o/r")["deploy"]["sha"] == "c2" and state_of(rship["card"]) == "not-live"
    rship["gh"].runs["c2"] = [deploy_run()]
    release.deploys()  # the fix's deploy passed and the live check passed
    assert state_of(rship["card"]) == "live" and release.of(rship["card"])["state"] == "live"


# -- the cleanup pass retires a finished run -----------------------------------------------------------------------

import muster.cleanup as cleanup  # noqa: E402
import muster.multiplexers.herdr as herdr  # noqa: E402

MINUTE = 60


def cleaner(p, monkeypatch, pr="open"):
    """The cleanup pass as cron runs it (cleanup.cleanup: its quiet clock, its targets, the merged gate, the removal and
    settle's retirement) over this run's world. Faked beneath it: GitHub's list of the branch's pull requests
    (gh["pr"]: "open", "merged" or None for none), herdr's worktree removal, and herdr's pane evidence (always quiet,
    so only the pass's own clock decides). sweep(minutes) moves cleanup's clock, runs one pass and returns the state."""
    gh, t, world = {"pr": pr}, [time.time()], p["world"]
    merged_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t[0] - MINUTE))
    monkeypatch.setattr(cleanup, "clock", lambda: t[0])
    monkeypatch.setattr(herdr, "quiet", lambda workspace, path=None: [["claude", "idle", 1]])
    other = core.run

    def run_(argv, env=None, timeout=300):
        if argv[:2] == ["gh", "api"] and "/pulls?head=" in argv[-1]:
            r = run(p)
            pulls = [] if gh["pr"] is None else [{
                "number": 1, "state": "open" if gh["pr"] == "open" else "closed", "body": "",
                "merged_at": merged_at if gh["pr"] == "merged" else None,
                "base": {"ref": r["base"]}, "head": {"ref": r["branch"], "sha": p["machine"]["head"],
                                                     "repo": {"full_name": r["repo"]}}}]
            return json.dumps([pulls])
        if argv[:1] == ["git"] and argv[3:] == ["ls-files", "-v", "-z"]:
            return ""  # no index flags (skip-worktree, assume-unchanged)
        if argv[:1] == ["git"] and argv[3:] == ["ls-files", "--stage", "-z"]:
            return ""  # no submodules
        if argv[:3] == ["herdr", "worktree", "remove"]:
            workspace = argv[argv.index("--workspace") + 1]
            path = next(k for k, v in world.worktrees.items() if v["workspace"] == workspace)
            del world.worktrees[path]
            shutil.rmtree(path)
            return json.dumps({"result": {"type": "worktree_removed"}})
        return other(argv, env=env)
    monkeypatch.setattr(core, "run", run_)

    def sweep(minutes=5):
        t[0] += minutes * MINUTE
        if cleanup.cleanup(argparse.Namespace(dry_run=False)) != 0:  # a check failed: never the known difference
            raise RuntimeError("the cleanup pass failed a check")
        return state_of(p["card"])
    return gh, sweep


def kept(sweep, passes=8):
    """The states the run reads after passes five minutes apart: more than cleanup.IDLE in all."""
    return {sweep() for _ in range(passes)}


def quiet_then_gone(p, sweep):
    """The pass keeps the run through its quiet time (cleanup.IDLE, from the first pass whose evidence is new) and
    retires it at the end of it: the worktree is removed, and settle retires the run whose worktree is gone."""
    was = state_of(p["card"])
    assert kept(sweep, cleanup.IDLE // (5 * MINUTE)) == {was}  # the first pass starts the clock; 25 quiet minutes
    assert sweep() == "gone"
    assert runs.load(p["card"])["retired"]["archived"] is True


@walks("finished", "gone")
def test_finished_to_gone(br, monkeypatch):
    finished_run(br)
    gh, sweep = cleaner(br, monkeypatch, "open")
    assert kept(sweep) == {"finished"}  # its pull request is open: work under way, never removed
    gh["pr"] = "merged"  # a person merged it on GitHub: no build request, so the run still reads finished
    quiet_then_gone(br, sweep)


@pytest.fixture
def skipped(ship):
    skipped_run(ship)
    at(ship["card"], "finished-skipped")
    return ship


@pytest.fixture
def stopped(br):
    from muster import events

    # Historical stopped runs remain eligible for the old cleanup and outside-merge walks.
    stuck_run(br)
    card = br["card"]
    with launcher.launch_lock(runs.run_dir(card)):
        pipeline.close_sessions(run(br), state(br))
        decisions.transition(state(br)["request"], ("open",), "done")
        events.close_wait(card, "pipeline")
        pipeline.save(card, {**state(br), "request": None, "step": "stopped"})
        states.block(card, {"kind": "needs_input", "text": "Stopped"})
        states.write_state(card, name="stopped")
    at(br["card"], "stopped")
    return br


@walks("finished-skipped", "gone")
def test_finished_skipped_to_gone(skipped, monkeypatch):
    gh, sweep = cleaner(skipped, monkeypatch, "open")
    assert kept(sweep) == {"finished-skipped"}  # its draft is open
    gh["pr"] = "merged"
    quiet_then_gone(skipped, sweep)


@walks("stopped", "gone")
def test_stopped_to_gone(stopped, monkeypatch):
    gh, sweep = cleaner(stopped, monkeypatch, "open")
    assert kept(sweep) == {"stopped"}  # its pull request is open
    gh["pr"] = "merged"
    quiet_then_gone(stopped, sweep)


@walks("recorded", "gone")
def test_recorded_to_gone(bug, monkeypatch):
    test_asking_to_recorded(bug, monkeypatch)
    gh, sweep = cleaner(bug, monkeypatch, None)
    assert kept(sweep) == {"recorded"}
    r = run(bug)
    core.run(herdr.remove_argv(r["workspace"], r["worktree"], False))
    assert sweep() == "gone"
    assert runs.load(bug["card"])["retired"]["archived"] is True


@walks("dismissed", "gone")
def test_dismissed_to_gone(bug, monkeypatch):
    root_asked(bug)
    answer(bug, "Dismiss it")
    advance(bug)
    assert state_of(bug["card"]) == "dismissed"
    gh, sweep = cleaner(bug, monkeypatch, None)  # nothing is built: no pull request
    assert kept(sweep) == {"dismissed"}  # no pull request: the worktree is kept, and with it the run
    r = run(bug)
    core.run(herdr.remove_argv(r["workspace"], r["worktree"], False))  # the human removes the worktree
    assert sweep() == "gone"  # settle: a done run whose worktree is gone, whoever removed it (issue #33)
    assert runs.load(bug["card"])["retired"]["archived"] is True


def test_an_asking_run_whose_worktree_is_removed_stays(br, monkeypatch):
    """settle retires only a run whose work ended (runs.ended): a blocked run that is neither stopped nor finished with
    skipped work is kept, its worktree gone or not."""
    stuck_run(br)
    at(br["card"], "asking")
    gh, sweep = cleaner(br, monkeypatch, None)
    r = run(br)
    core.run(herdr.remove_argv(r["workspace"], r["worktree"], False))
    assert kept(sweep, 2) == {"asking"}
    assert not runs.load(br["card"]).get("retired")


@walks("merged", "gone")
def test_merged_to_gone(ship, tmp_path, monkeypatch):
    merged_run(ship, tmp_path)  # no deploy branch: nothing releases it
    gh, sweep = cleaner(ship, monkeypatch, "merged")
    quiet_then_gone(ship, sweep)


@walks("live", "gone")
def test_live_to_gone(rship, tmp_path, monkeypatch):
    releasing_run(rship, tmp_path)
    rship["gh"].runs["c1"] = [deploy_run()]
    release.deploys()
    assert state_of(rship["card"]) == "live"
    gh, sweep = cleaner(rship, monkeypatch, "merged")
    quiet_then_gone(rship, sweep)


@walks("not-released", "gone")
def test_not_released_to_gone(rship, tmp_path, monkeypatch):
    not_released_run(rship, tmp_path)
    gh, sweep = cleaner(rship, monkeypatch, "merged")
    quiet_then_gone(rship, sweep)


@walks("not-live", "gone")
def test_not_live_to_gone_after_fallback_leave_it(not_live, monkeypatch):
    gh, sweep = cleaner(not_live, monkeypatch, "merged")
    with monkeypatch.context() as m:
        m.setattr(adhoc, "launch_run", lambda *args, **kwargs: refuse(None, None))
        release.rollbacks()
    rec = release.load("o/r")
    rid = rec["deploy"].pop("request")
    release.save(rec)  # a crash after writing the question, before saving its id
    assert kept(sweep) == {"not-live"}
    request = decisions.load(rid)
    choices = [[release.BACK, release.LEAVE]]
    q = request["questions"][0]
    decisions.transition(rid, ("open",), "open", choices=choices,
                         questions=[{**q, "options": [{"label": label, "description": ""} for label in choices[0]]}])
    label = release.LEAVE
    _, accepted = decisions.transition(rid, ("open",), "answered", answer={request["questions"][0]["text"]: label})
    assert accepted
    release.rollbacks()
    release.rollbacks()
    assert decisions.load(rid)["outcome"] == "Left as it is"
    assert release.load("o/r")["deploy"]["state"] == "left"
    assert state_of(not_live["card"]) == "not-live"
    assert sweep() == "gone"
    assert runs.load(not_live["card"])["retired"]["archived"] is True


def never_released(p, want):
    """A run whose pull request a person merged by hand is never enrolled: no change, no Release question (#395)."""
    release.releases()
    assert release.of(p["card"]) is None
    assert not [r for r in decisions.for_run_card(p["card"], "question") if r.get("release")]
    assert state_of(p["card"]) == want


def test_a_stopped_run_in_a_deploy_repo_is_never_enrolled_and_gone(stopped, rship, monkeypatch):
    """#395 in a repo that names a deploy branch: a stopped run whose pull request was merged by hand is not enrolled in
    a release (it goes out with the next one), and cleanup retires it all the same."""
    gh, sweep = cleaner(rship, monkeypatch, "open")
    assert kept(sweep) == {"stopped"}  # its pull request is open
    gh["pr"] = "merged"
    rship["gh"].merge(1, "Build it")
    never_released(rship, "stopped")
    quiet_then_gone(rship, sweep)
    never_released(rship, "gone")


def test_a_finished_skipped_run_in_a_deploy_repo_is_never_enrolled_and_gone(skipped, rship, monkeypatch):
    """#395: the same for a run finished with skipped work: merged by hand, it never reads merged and asks nothing."""
    gh, sweep = cleaner(rship, monkeypatch, "open")
    assert kept(sweep) == {"finished-skipped"}  # its draft is open
    gh["pr"] = "merged"
    rship["gh"].merge(1, "Build it")
    never_released(rship, "finished-skipped")
    quiet_then_gone(rship, sweep)
    never_released(rship, "gone")


def test_a_finished_skipped_run_merged_by_a_tap_gets_its_release_when_it_was_not_completed(skipped, rship,
                                                                                             tmp_path, monkeypatch):
    """#378: muster's own Merge tap merged a run finished with skipped work, and completing it raised (only logged,
    nothing retries it). The run reads merged and still has its block: it is enrolled and asked about once, and
    cleanup keeps it until its release settles. The hand merges of #395 stay out: they made no build request."""
    recommend(rship, tmp_path)
    real, raised = adhoc.complete, []

    def complete(run, pr):
        if not raised:
            raised.append(run["card"])
            raise core.CommandError("the machine could not be written")
        return real(run, pr)
    monkeypatch.setattr(adhoc, "complete", complete)
    import muster.publish as publish

    monkeypatch.setattr(publish, "ready", lambda run: rship["gh"].prs[PR].update(isDraft=False))  # FakeGh has no pr ready
    tap(rship, "merge")
    assert raised == [rship["card"]] and states.blocked(rship["card"]) is not None
    assert state_of(rship["card"]) == "merged"
    gh, sweep = cleaner(rship, monkeypatch, "merged")
    assert kept(sweep) == {"merged"}  # not enrolled yet: release.awaited holds it
    release.releases()
    release.releases()
    asked_ = [r for r in decisions.for_run_card(rship["card"], "question") if r.get("release")]
    assert len(asked_) == 1 and asked_[0]["release"]["ask"] == "release" and release.of(rship["card"])
    assert kept(sweep) == {"merged"}  # its Release question is open: the release is not settled


def test_not_live_to_gone_after_debugger_leave_it(not_live, monkeypatch):
    from muster import publish

    monkeypatch.setattr(publish, "can_push", lambda repo: True)
    release.rollbacks()
    card = release.load("o/r")["deploy"]["bug"]
    p = {**not_live, "card": card}
    assert state_of(card) == "working"
    root_asked(p)
    assert state_of(card) == "asking"
    rid = answer(p, "Dismiss it")
    advance(p)
    advance(p)
    assert decisions.load(rid)["status"] == "done"
    assert decisions.load(rid)["outcome"] == "Left as it is"
    assert state_of(card) == "dismissed" and state(p)["step"] is None
    assert release.load("o/r")["deploy"]["state"] == "left"
    gh, sweep = cleaner(not_live, monkeypatch, "merged")
    assert state_of(not_live["card"]) == "not-live"
    quiet_then_gone(not_live, sweep)
    release.releases()  # discover the ended debugger has no pull request to release
    assert not release.awaited(card, run(p)["repo"])
    gh, sweep = cleaner(p, monkeypatch, None)
    assert kept(sweep) == {"dismissed"}
    r = run(p)
    core.run(herdr.remove_argv(r["workspace"], r["worktree"], False))
    assert sweep() == "gone" and runs.load(card)["retired"]["archived"]


@pytest.mark.parametrize("skip", [False, True])
def test_fixed_deploy_debugger_can_build(env, monkeypatch, skip):
    from muster import publish
    from tests.test_orchestrator_build import GREEN
    from tests.test_pipeline_design import reviewed

    mode = "ask" if skip else "yolo"
    env["card"] = adhoc.launch_run(env["clone"]["path"], "fix/not-live-ccccccc", "Not live", None,
                                  bug="The deploy failed.", deploy={**RUN_DEPLOY, "sha": "c" * 40}, mode=mode)["card"]
    card = env["card"]
    root_asked(env)
    answer(env, "Fix it")
    advance(env)
    assert state_of(card) == "working" and state(env)["step"] == "plan"
    (Path(run(env)["worktree"]) / "docs" / "plans" / state(env)["bug"]).write_text(PLAN)
    settle(env)
    reviewed(env, ())
    assert state(env)["step"] == "coder"
    monkeypatch.setattr(pipeline, "committed", lambda run_, path: (Path(run_["worktree"]) / path).read_text())
    monkeypatch.setattr(pipeline, "review_lenses", lambda run: "## Lenses\n- correctness: attack\n- invariants: rules")
    if skip:
        env["fail"] = "E assert 1 == 2"
        for _ in range(4):
            settle(env)
        assert state_of(card) == "asking"
        answer(env, "Skip")
        advance(env)
        env["fail"] = None
        to_review_skipped(env)
        advance(env)
        assert state_of(card) == "finished-skipped"
        return

    def verified(run):
        return {"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None

    monkeypatch.setattr(publish, "ready", lambda run: None)
    monkeypatch.setattr(adhoc, "verified", verified)
    monkeypatch.setattr(pipeline, "reviewed_only", lambda *args: True)
    github = {"state": "OPEN", "mergeStateStatus": "CLEAN", "statusCheckRollup": GREEN}
    monkeypatch.setattr(decisions, "view", lambda *args, **kwargs: github)
    to_conclude(env)
    settle(env)
    assert state_of(card) == "deciding-merge"
    advance(env)
    answers(env, 1, choice="merge", reason="small and tested")
    monkeypatch.setattr(release, "merge_rule", lambda *args, **kwargs: ("merge", None))
    executed = []

    def execute(rid, boot=""):
        executed.append((states.stored(card)["next"]["to"], states.facts(states.read(card))))
        github["state"] = "MERGED"
        decisions.transition(rid, ("answered",), "done", **decisions.ended_as("merged", "Merged"))

    monkeypatch.setattr(decisions, "execute", execute)
    advance(env)
    [(target, facts)] = executed
    assert target == "merging" and states.fits(target, facts), (target, facts)
    assert state_of(card) == "merged"


# -- each limit, read at its age ------------------------------------------------------------------------------------

LIMITED = ("launching", "working", "deciding-merge", "finished", "revising", "merging", "releasing")


def facts_in(name, request, tmp_path, monkeypatch):
    """The facts of a real run in state name, built as the walks above build it."""
    get = request.getfixturevalue
    if name == "launching":
        p = launch_plan(get("machine"), get("clone"), get("srt"), tmp_path, monkeypatch)
    elif name == "working":
        p = get("br")
    elif name == "deciding-merge":
        p = get("yb")
        asked(p)
    elif name == "finished":
        p = get("br")
        finished_run(p)
    elif name == "revising":
        p = get("ship")
        sent_back_run(p, tmp_path)
    elif name == "merging":  # merging rests only inside the merge call: the facts github() read there
        p = get("ship")
        finished_run(p)
        recommend(p, tmp_path)
        tap(p, "merge")
        [facts] = p["gh"].facts
        return facts
    else:
        p = get("rship")
        releasing_run(p, tmp_path)
    facts = states.facts(states.read(p["card"]))
    assert states.name_of(p["card"]) == name and states.fits(name, facts), (name, facts)
    return facts


def test_limited_lists_every_state_with_a_limit():
    assert {s["name"] for s in states.STATES if s["limit"] is not None} == set(LIMITED)


@pytest.mark.parametrize("name", LIMITED)
def test_a_run_is_stuck_at_its_state_s_limit_and_not_a_second_before(name, request, tmp_path, monkeypatch):
    facts = facts_in(name, request, tmp_path, monkeypatch)
    row = next(s for s in states.STATES if s["name"] == name)
    most = states.limit(row, facts)
    assert most is not None, (name, facts)
    assert states.placed(name, facts, most - 1) == (row["actor"], None)
    assert states.placed(name, facts, most) == (row["actor"], "stuck")


@walks("any", "gone")
def test_any_to_gone_by_muster_archive(br):
    import argparse

    from muster import inbox

    assert state_of(br["card"]) == "working"
    assert inbox.archive(argparse.Namespace(card=br["card"])) == 0
    assert state_of(br["card"]) == "gone" and states.stored(br["card"])["name"] == "gone"
    assert states.standing(br["card"]) == "gone"


def test_a_run_live_at_the_change_carries_its_old_card_once(machine, monkeypatch):  # noqa: F811
    """A Sandboxed run that was live when the engine stopped reading cards: one flush takes its old card's block, and
    the old card is never read again."""
    old = "t_0000ca20"  # an id an old card gave
    core.save_json(runs.run_dir(old) / "run.json", {**RUN, "card": old, "state": {
        "name": "working", "since": time.time(), "count": 0, "next": None}})  # no "carried": made before the change
    stored.old_card(old, "blocked", text="need a key", kind="capability")
    for mod, name in ((adhoc, "end_wait"), (adhoc, "reconcile"), (pipeline, "advance")):
        monkeypatch.setattr(mod, name, lambda *a, **k: None)  # not the subject
    runs.flush()
    assert states.blocked(old) == {"kind": "capability", "text": "need a key"} and runs.load(old)["carried"] is True
    stored.old_card(old, "archived")  # read again, it would move the run to gone
    runs.flush()
    assert states.stored(old)["name"] == "working"


def merged_outside(p):
    from tests.test_github_walk import hand_merge  # lazy: that module imports this one

    hand_merge(p["gh"])
    runs.flush()
    assert state_of(p["card"]) == "merged" and states.stored(p["card"])["name"] == "merged"
    assert decisions.result_of(builds(p)[0]) == "merged"  # effects.note_merged's request, the newest


@walks("working", "merged")
def test_working_to_merged_outside(ship):
    from tests.test_pipeline_loop import to_review

    to_review(ship)
    merged_outside(ship)


@walks("finished", "merged")
def test_finished_to_merged_outside(ship):
    finished_run(ship)
    merged_outside(ship)


@walks("recommended", "merged")
def test_recommended_to_merged_outside(recommended_run):
    merged_outside(recommended_run)


@walks("finished-skipped", "merged")
def test_finished_skipped_to_merged_outside(skipped):
    merged_outside(skipped)


@walks("revising", "merged")
def test_revising_to_merged_outside(revising_run):
    merged_outside(revising_run)


@walks("stopped", "merged")
def test_stopped_to_merged_outside(stopped, monkeypatch):
    github(stopped, monkeypatch)
    card = stopped["card"]
    assert release.pr_of(card, runs.load(card)) == PR  # its draft
    stopped["gh"].prs[PR]["isDraft"] = True
    now = time.time()
    monkeypatch.setattr(states.time, "time", lambda: now + 600 - now % 600)  # a stopped run reads GitHub every tenth minute
    merged_outside(stopped)
    assert not [r for r in builds(stopped) if r["status"] in ("open", "answered")]


@walks("merging", "finished")
def test_merging_to_finished(recommended_run):
    from tests.test_moves_requests import test_a_merge_its_refusal_check_stops_ends_finished as walk

    walk(recommended_run)


@walks("merging", "finished-skipped")
def test_merging_to_finished_skipped(ship, tmp_path):
    skipped_run(ship)
    recommend(ship, tmp_path)
    assert state_of(ship["card"]) == "recommended"
    ship["gh"].prs[PR]["headRefOid"] = "h2"  # its head moved after the review: the refusal check stops the tap
    req = tap(ship, "merge")
    assert req["status"] == "failed" and ship["gh"].observed == []
    assert state_of(ship["card"]) == "finished-skipped"
    assert not [r for r in builds(ship) if r["status"] == "open"]  # After: no fresh card follows


@walks("finished", "revising")
def test_finished_to_revising(ship):
    finished_run(ship)
    card = ship["card"]
    feedback = decisions.create("feedback", card, run=decisions.run_of(card), pr=PR, head="h1", cycle=1,
                                feedback="Rename x.", status="answered", answer={"action": "send"})
    decisions.execute(feedback["id"])
    assert decisions.load(feedback["id"])["delivery"]["phase"] == "delivered"
    assert state_of(card) == "revising"


@walks("deciding-merge", "revising")
def test_deciding_merge_to_revising(yship):
    from tests.test_moves_pipeline import test_at_yolo_the_agent_s_send_back_stores_revising as walk

    walk(yship)


def test_the_walk_saw_who_acts(whole_module):
    assert ("asking", "human") in SEEN
    assert ("recommended", "human") in SEEN
    assert ("recommended", "nobody") in SEEN
    assert ("finished", "coordinator") in SEEN
    assert len(SEEN) >= 10, SEEN


def ended_as_is(p, monkeypatch):
    """A run whose last step stopped at pr-wrong and the human skipped it: finished-skipped, its pull request a draft."""
    import muster.publish as publish

    monkeypatch.setattr(publish, "view", lambda run, fields: (PR, {"isDraft": True}))
    p["verify"] = [(None, "many-prs", "2 pull requests are open from this branch")]
    to_conclude(p)
    settle(p)
    assert pipeline.load(p["card"])["code"] == "pr-wrong"  # it reached the stop
    answer(p, "Skip")
    advance(p)
    assert state_of(p["card"]) == "finished-skipped"
    p["gh"].prs[PR]["isDraft"] = True


def test_a_run_ended_as_is_counts_as_one_with_skipped_work(ship, monkeypatch):
    ended_as_is(ship, monkeypatch)
    assert pipeline.skipped(pipeline.load(ship["card"])) == "the last step"
    assert decisions.skipped_pipeline(ship["card"]) == "the last step"


def test_a_run_ended_as_is_is_merged_as_a_draft_and_its_block_cleared(ship, tmp_path, monkeypatch):
    import muster.publish as publish

    ended_as_is(ship, monkeypatch)
    recommend(ship, tmp_path)
    monkeypatch.setattr(publish, "ready", lambda run: ship["gh"].prs[PR].update(isDraft=False))  # FakeGh has no pr ready
    assert states.blocked(ship["card"]) is not None
    tap(ship, "merge")
    assert state_of(ship["card"]) == "merged" and states.blocked(ship["card"]) is None
