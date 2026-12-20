"""crash walk: muster dies between two record writes of one step. Does the run read as one legal state, and does the next
flush leave it legal with no second open card or request? (issue #388 asks for a count of half-written faults.)

Each probe drives a run to the step with muster's own code, as tests/test_state_walk.py does, and makes the second write
of one pair raise Died once (a BaseException, so no handler of muster's catches it: a killed process runs none). Then:
  1. whole(): the records fit the stored state (states.fits), and states.check finds no orphan;
  2. again(): one more flush, then whole() again; one() checks, before and after it, that the run has no second open
     request (a card the human taps) of one kind.
A flush here is runs.flush, then inbox.sweep. A request a death left executing carries the boot of a dead
process (dead_boot), as the dead `muster answer` would.

A probe that finds a fault is xfail(strict, raises=AssertionError) with its issue. Its setup is a fixture checked by at(),
and crash() and again() turn any AssertionError of the setup into a RuntimeError, so a broken setup never reads as the
fault.

| probe                                                  | result | issue |
|--------------------------------------------------------|--------|-------|
| conclude_step: the block cleared, then the step saved  | holds  |       |
| conclude_step: block cleared, then the review activity | holds  |       |
| build_finish: the block cleared, then the step saved   | holds  |       |
| build_finish: the block cleared, then the wait         | holds  |       |
| handed_back: request failed, then the fresh card       | holds  |       |
| _recover: request failed, then the fresh card          | holds  |       |
| _merge: merged on GitHub, then request done            | holds  |       |
| send-back: request done, then the revision activity    | holds  |       |
| settle_failed: deploy left, then request done          | holds  |       |
| settle_failed: new question, then the release record   | holds  |       |
| cleanup step: the warning saved, then its request      | holds  |       |
| launch_run: the id drawn, then run.json                | holds  |       |
| intake: the id drawn, then the first record            | holds  |       |
| a move cut off before set_card was renamed             | holds  |       |

The launch and intake probes die before any record of the id exists: their own checks replace 1 and 2.

The four conclude_step and build_finish probes die inside one stored move (states.move): the cleared block and the step
are effects of the move to finished, its next is saved first, and the next flush finishes it (check 1 waits for that
flush). So do _recover's (the request and the fresh card are effects of merging > recommended; the card has the move's
id, so the next flush makes the one card, #410), _merge's and the send-back's.

The cleanup probe dies in a cleanup pass (cleanup.run_once), not in a flush, and its run has no stored state: its
checks are its own. After the death the entry is saved `unsent` and no request is made; the next pass makes the one
request, whose id comes from the warning (cleanup.request_id).

Seen, but not a fault by the two checks above: handed_back's death leaves no open build request, so the refused Merge
has no card for the human and the run reads finished (the hole of #378).

half-written faults: 0
"""
import subprocess

import pytest

import muster.adhoc as adhoc
import muster.cleanup as cleanup
import muster.config as config
import muster.core as core
import muster.decisions as decisions
import muster.effects as effects
import muster.inbox as inbox
import muster.pipeline as pipeline
import muster.progress as progress
import muster.release as release
import muster.runs as runs
import muster.states as states
import muster.status as status
from tests import stored
from tests import test_cleanup as tc
from tests.test_orchestrator_build import asked, yb  # noqa: F401 - yb is a fixture
from tests.test_orchestrator_hold import answers
from tests.test_pipeline_branch import br, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_loop import PLAN, PR, agents, fakes, pipe, stop_sessions  # noqa: F401 - pipe is a fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, clone, launch, machine, run1  # noqa: F401 - fixtures
from tests.test_state_walk import (  # noqa: F401 - ship, rship and recommended_run are fixtures
    RUN_DEPLOY,
    at,
    deploy_run,
    finished_run,
    recommend,
    recommended_run,
    releasing_run,
    rship,
    ship,
)


class Died(BaseException):
    """muster's process ends here: no `except Exception` of muster's runs."""


def die_once(monkeypatch, owner, name, when=lambda *a, **k: True):
    """owner.name raises Died the first time when(*args) holds; every other call runs the real one."""
    real, fired = getattr(owner, name), []

    def fake(*a, **k):
        if not fired and when(*a, **k):
            fired.append(name)
            raise Died(f"muster died in {name}")
        return real(*a, **k)
    monkeypatch.setattr(owner, name, fake)


def crash(fn, *a, **k):
    """Run fn, which must die. Anything else is a broken setup: a RuntimeError, never an AssertionError."""
    try:
        fn(*a, **k)
    except Died:
        return
    except AssertionError as error:
        raise RuntimeError(f"the setup failed: {error!r}") from error
    raise RuntimeError(f"{getattr(fn, '__name__', fn)} did not die")


def again():
    """One more flush, after the death: runs.flush, then the request recovery (inbox.sweep)."""
    try:
        runs.flush()
        inbox.sweep()
    except AssertionError as error:
        raise RuntimeError(f"the flush failed: {error!r}") from error


def dead_boot():
    """The executing_boot of a `muster answer` process that has ended."""
    child = subprocess.Popen(["true"])
    child.wait()
    return f"cli:{child.pid}"


def whole(card):
    """Check 1: the run's records fit its stored state, and there is no pipeline.json without run.json (a file the old code
    left). A run whose stored move a death cut off (its next is saved) is checked after the flush, which finishes the
    move first."""
    if (states.stored(card) or {}).get("next"):
        return
    found, name = states.facts(states.read(card)), states.name_of(card)
    assert states.fits(name, found), (name, found)
    got = states.check(card, 1e12, confirm=False)  # far in the future: past SETTLE for an orphan
    assert got is None or got[2] in (None, "stuck"), got


def one(p):
    """Check 2: no second open request (a card the human taps) of one kind for the run. A request in flight (answered,
    executing) is not open: a death leaves one beside the fresh card that replaces it."""
    shown = [r["kind"] for r in decisions.for_run_card(p["card"]) if r["status"] == "open"]
    assert len(shown) == len(set(shown)), shown


def held(p):
    """Both checks after the death, then both after one more flush, which leaves no stored move unfinished."""
    whole(p["card"])
    one(p)
    again()
    assert not (states.stored(p["card"]) or {}).get("next"), states.stored(p["card"])
    whole(p["card"])
    one(p)


# -- pipeline.conclude_step (ask mode: the run finishes) ----------------------------------------------------------

@pytest.fixture
def concluding(br):
    """The conclude step's flush is next: the pull request reads ready at h1, every session ended its turn."""
    to_conclude(br)
    br["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None, None))
    agents(br, "idle")
    stop_sessions(br["card"])
    at(br["card"], "working")
    return br


def test_conclude_dies_between_the_run_card_and_the_step(concluding, monkeypatch):
    die_once(monkeypatch, pipeline, "save", lambda card, st: st["step"] is None)
    crash(pipeline.advance, runs.load(concluding["card"]))
    held(concluding)


def test_conclude_dies_between_the_run_card_and_the_review_activity(concluding, monkeypatch):
    die_once(monkeypatch, progress, "touch", lambda card, kind, *a: kind == "review")
    crash(pipeline.advance, runs.load(concluding["card"]))
    held(concluding)


# -- pipeline.build_finish (yolo: the orchestrator answered the Build question) ----------------------------------

def build_answered(p, **fields):
    asked(p)
    answers(p, 1, **fields)
    at(p["card"], "deciding-merge")
    return p


@pytest.fixture
def left_to_coordinator(yb):
    return build_answered(yb, choice="nothing", reason="fine as it is")


@pytest.fixture
def handed_to_human(yb):
    return build_answered(yb, choice="ask", reason="needs a person")


def test_build_finish_dies_between_the_run_card_and_the_step(left_to_coordinator, monkeypatch):
    die_once(monkeypatch, pipeline, "save", lambda card, st: st["step"] is None)
    crash(pipeline.advance, runs.load(left_to_coordinator["card"]))
    held(left_to_coordinator)


def test_build_finish_dies_between_the_block_and_the_wait(handed_to_human, monkeypatch):
    die_once(monkeypatch, pipeline.events, "open_wait")
    crash(pipeline.advance, runs.load(handed_to_human["card"]))
    held(handed_to_human)


# -- decisions: a Merge tap and its recovery ---------------------------------------------------------------------

def tapped(p, action, boot=""):
    """The human's tap on the open build request, then the engine carries it out (it must die). Returns the request."""
    [req] = [r for r in decisions.for_run_card(p["card"], "build") if r["status"] == "open"]
    decisions.transition(req["id"], ("open",), "answered", answer={"action": action})
    crash(decisions.execute, req["id"], boot)
    return decisions.load(req["id"])


def test_handed_back_dies_between_the_failed_request_and_the_fresh_card(recommended_run, monkeypatch):
    recommended_run["gh"].merge_error = "gh pr merge: exit 1\nthe base branch policy prohibits the merge"
    die_once(monkeypatch, decisions, "create")
    assert tapped(recommended_run, "merge")["status"] == "failed"
    held(recommended_run)


@pytest.fixture
def merge_cut(recommended_run, monkeypatch):
    """A Merge tap whose process died inside `gh pr merge`, before GitHub merged: the request is left executing."""
    real = core.run

    def run_(argv, env=None, timeout=300):
        if argv[:3] == ["gh", "pr", "merge"]:
            raise Died("muster died in gh pr merge")
        return real(argv, env=env)
    monkeypatch.setattr(core, "run", run_)
    req = tapped(recommended_run, "merge", dead_boot())
    monkeypatch.setattr(core, "run", real)
    if req["status"] != "executing":
        raise RuntimeError(f"the setup did not leave the merge executing: {req['status']}")
    at(recommended_run["card"], "merging")
    recommended_run["req"] = req
    return recommended_run


def test_recover_dies_between_the_failed_request_and_the_fresh_card(merge_cut, monkeypatch):
    die_once(monkeypatch, decisions, "create")
    crash(decisions.recover, merge_cut["req"])
    held(merge_cut)


def test_merge_dies_between_github_s_merge_and_the_done_request(recommended_run, monkeypatch):
    die_once(monkeypatch, decisions, "transition", lambda rid, froms, to, **k: to == "done")
    req = tapped(recommended_run, "merge", dead_boot())
    if req["status"] != "executing" or recommended_run["gh"].prs[PR]["state"] != "MERGED":
        raise RuntimeError(f"the setup did not merge and die: {req['status']}")
    held(recommended_run)


# -- the send-back delivery --------------------------------------------------------------------------------------

@pytest.fixture
def send_back(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    at(ship["card"], "recommended")
    return ship


def test_send_back_dies_between_the_delivered_request_and_the_revision_activity(send_back, monkeypatch):
    die_once(monkeypatch, progress, "touch", lambda card, kind, *a: kind == "revision")
    tapped(send_back, "send-back", dead_boot())
    if not [r for r in decisions.for_run_card(send_back["card"], "feedback") if r["status"] == "done"]:
        raise RuntimeError("the setup did not deliver the feedback")
    held(send_back)


# -- release.settle_failed: the answer to the Not live fallback --------------------------------------------------

@pytest.fixture
def fallback(rship, tmp_path):
    """Not live, as test_state_walk.not_live_run makes it, with deploy run 55 (the one whose log FakeGh prints). The
    debugger found no cause: the fallback request is open on the run's card."""
    releasing_run(rship, tmp_path)
    rship["gh"].runs["c1"] = [{**deploy_run("failure"), "databaseId": 55}]
    release.deploys()
    at(rship["card"], "not-live")
    release.unfound(RUN_DEPLOY, "the debugger found no cause")
    release.rollbacks()
    rid = release.load("o/r")["deploy"].get("request")
    if not rid or decisions.load(rid)["run_card"] != rship["card"]:
        raise RuntimeError(f"the setup did not open the fallback request: {release.load('o/r')['deploy']}")
    at(rship["card"], "not-live")
    rship["rid"] = rid
    return rship


def test_settle_failed_dies_between_the_left_deploy_and_the_done_request(fallback, monkeypatch):
    decisions.transition(fallback["rid"], ("open",), "answered", answer={"q": release.LEAVE})
    die_once(monkeypatch, release, "end")
    crash(release.rollbacks)
    held(fallback)



@pytest.mark.parametrize("choice, final", [("Record it", "recorded"), ("Dismiss it", "dismissed")])
def test_fallback_dies_after_release_acknowledgment_before_request_end(fallback, monkeypatch, choice, final):
    from muster import publish

    calls = []
    def post(owner, record):
        calls.append(record)
        return "https://github.com/o/r/issues/99"
    monkeypatch.setattr(publish, "record_check", post)
    rid = fallback["rid"]
    decisions.transition(rid, ("open",), "answered", answer={"q": choice})
    die_once(monkeypatch, decisions, "transition", lambda req, froms, to, **fields: req == rid and to == "done")
    crash(release.rollbacks)
    assert release.load("o/r")["deploy"]["state"] == "left"
    journal = states.stored(fallback["card"])["next"]
    assert journal["to"] == final and "record_check" not in journal["effects"]
    held(fallback)
    assert states.name_of(fallback["card"]) == final and decisions.load(rid)["status"] == "done"
    assert len(calls) == (1 if choice == "Record it" else 0)

def test_settle_failed_dies_between_the_new_question_and_the_release_record(fallback, monkeypatch):
    decisions.transition(fallback["rid"], ("open",), "answered", answer={"q": "maybe"})
    die_once(monkeypatch, release, "save", lambda rec: (rec["deploy"] or {}).get("request") != fallback["rid"])
    crash(release.rollbacks)
    held(fallback)


# -- cleanup.step: the warning saved, then its request ---------------------------------------------------------------

@pytest.fixture
def warning_due(tmp_path, monkeypatch):
    """tests/test_cleanup.py's world: unsaved work in a worktree whose pull request closed unmerged, five quiet passes
    run. The next pass saves the warning and makes its request."""
    clone = tmp_path / "clone"
    clone.mkdir()
    monkeypatch.setitem(config.settings, "repos", [f"{tc.REPO}={clone}"])
    cleanup.lock_path().parent.mkdir(parents=True, exist_ok=True)
    w = tc.World(tmp_path)
    monkeypatch.setattr(core, "run", w.run)
    w.t = [tc.BASE]
    monkeypatch.setattr(cleanup, "clock", lambda: w.t[0])
    tc.unfinished(w)
    tc.window(w, runs=5)
    if tc.saved_warnings() or tc.cleanup_requests():
        raise RuntimeError(f"the setup warned too early: {tc.saved_warnings()}")
    return w


def test_cleanup_dies_between_the_saved_warning_and_its_request(warning_due, monkeypatch):
    die_once(monkeypatch, decisions, "create", lambda kind, *a, **k: kind == "cleanup")
    crash(tc.tick, warning_due, 5)
    sig = tc.saved_warnings()[warning_due.path]["sig"]
    assert tc.cleanup_requests() == [] and tc.saved_warnings()[warning_due.path]["unsent"] is True
    try:
        tc.tick(warning_due, 5)
    except AssertionError as error:
        raise RuntimeError(f"the next pass failed: {error!r}") from error
    [req] = tc.cleanup_requests()
    assert req["status"] == "open" and req["id"] == cleanup.request_id(sig)
    assert tc.saved_warnings()[warning_due.path] == {"sig": sig, "request": req["id"]}


def test_launch_dies_between_the_id_and_the_run_record(machine, clone, srt, monkeypatch):  # noqa: F811
    """A launch killed after it drew its id and before runs.create: runs/<id>/ holds only its launch.lock and the
    session's empty inbox folders (agent_inbox.paths, made with its env pairs). Nothing reads
    it, nothing is told, and the next launch on the branch draws a new id and starts."""
    real = runs.create

    def create(card, run):
        raise Died()
    monkeypatch.setattr(runs, "create", create)
    with pytest.raises(Died):
        launch(clone)
    [left] = machine["made"]
    assert sorted(p.name for p in runs.run_dir(left).iterdir()) == ["inbox-0", "launch.lock", "outbox-0"]
    assert not [*(runs.run_dir(left) / "inbox-0").iterdir(), *(runs.run_dir(left) / "outbox-0").iterdir()]
    monkeypatch.setattr(runs, "create", real)
    runs.flush()
    states.sweep()
    cleanup.clear_gone()
    snap = status.snapshot()
    assert left not in [r["card"] for r in snap["runs"]] + [p["card"] for p in snap["problems"]]
    assert left not in [b["card"] for b in snap["blocked"]] and adhoc.branch_holder("o/r", "fix/x") is None
    again = launch(clone)
    assert again["card"] != left and states.standing(again["card"]) == "active"


def test_tick_dies_between_the_id_and_the_first_record(tmp_path, monkeypatch, capsys):
    """A tick killed after it drew the id of a label event and before need_design's record: nothing names the id, so
    the next tick draws a new one and records the event once. muster archive of that id ends its row."""
    import argparse

    import muster.intake as intake
    from tests.test_core import start_run, tick

    calls = []
    start_run(tmp_path, monkeypatch, calls)  # a labelled feature: it needs a design
    drawn = iter(["t_0000dead", "t_0000a11e"])
    monkeypatch.setattr(runs, "new_id", lambda: next(drawn))
    real = intake.need_design

    def need_design(*a):
        raise Died()
    monkeypatch.setattr(intake, "need_design", need_design)
    with pytest.raises(Died):
        tick()
    assert not (core.intake_dir() / "t_0000dead").exists()
    monkeypatch.setattr(intake, "need_design", real)
    assert tick() == 0 and tick() == 0  # the second tick takes the record's id again: no third id is drawn
    assert [r["card"] for r in inbox.reviews() if r["kind"] == "design-needed"] == ["t_0000a11e"]
    assert inbox.archive(argparse.Namespace(card="t_0000a11e")) == 0
    assert [r for r in inbox.reviews() if r["kind"] == "design-needed"] == []


def test_a_move_cut_off_before_the_rename_settles_by_its_old_name(run1):  # noqa: F811
    """A move that a crash cut off before set_card was named set_blocked names set_card in its journal: settle finishes
    it by that name."""
    stored.put(CARD, "working")
    states.write_state(CARD, next={"to": "asking", "args": {"status": "blocked", "kind": "needs_input", "text": "why"},
                                   "n": 2, "effects": ["set_card"], "done": [], "tries": 0, "error": None})
    states.settle(CARD)
    assert states.stored(CARD)["name"] == "asking" and states.blocked(CARD) == {"kind": "needs_input", "text": "why"}
    assert states.stored(CARD)["next"] is None
    assert effects.EFFECTS["set_card"] is effects.EFFECTS["set_blocked"]
