"""crash walk: muster dies between two record writes of one step. Does the run read as one legal state, and does the next
flush leave it legal with no second open card or request? (issue #388 asks for a count of half-written faults.)

Each probe drives a run to the step with muster's own code, as tests/test_state_walk.py does, and makes the second write
of one pair raise Died once (a BaseException, so no handler of muster's catches it: a killed process runs none). Then:
  1. whole(): states.read, states.facts and states.name find no problem, and states.check finds no orphan;
  2. again(): one more flush, then whole() again; one() checks, before and after it, that the run has no second open
     request (a card the human taps) of one kind.
A flush here is runs.flush, then inbox.sweep: runs.flush calls inbox.sweep only on the files backend, and Hermes's gateway
runs the same recovery (decisions.recover) on its scan. A request a death left executing carries the boot of a dead
process (dead_boot), as the dead `muster answer` would.

A probe that finds a fault is xfail(strict, raises=AssertionError) with its issue. Its setup is a fixture checked by at(),
and crash() and again() turn any AssertionError of the setup into a RuntimeError, so a broken setup never reads as the
fault.

| probe                                                  | result | issue |
|--------------------------------------------------------|--------|-------|
| launch_run: pipeline.json, then run.json               | fault  | #380  |
| conclude_step: run card done, then the step saved      | fault  | #391  |
| conclude_step: run card done, then the review activity | fault  | #391  |
| build_finish: run card done, then the step saved       | fault  | #391  |
| build_finish: run card done, then the wait card        | fault  | #391  |
| handed_back: request failed, then the fresh card       | holds  |       |
| _recover: fresh card, then request failed              | fault  | #410  |
| _merge: merged on GitHub, then request done            | holds  |       |
| send-back: request done, then the revision activity    | holds  |       |
| settle_failed: deploy left, then request done          | holds  |       |
| settle_failed: new question, then the release record   | holds  |       |

After the next flush: the #380 orphan stays; each #391 mix is repaired (pipeline.advance saves the step finished); the
#410 second open build card appears only then.

Seen, but not a fault by the two checks above: handed_back's death leaves no open build request, so the refused Merge
has no card for the human and the run reads finished (the hole of #378); the send-back's death loses the revision time,
so after the flush the run reads finished (build sent-back, revising no) while its agent revises.

half-written faults: 6
"""
import subprocess

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.inbox as inbox
import muster.pipeline as pipeline
import muster.progress as progress
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests.test_orchestrator_build import asked, yb  # noqa: F401 - yb is a fixture
from tests.test_orchestrator_hold import answers
from tests.test_pipeline_branch import br, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_loop import PLAN, PR, agents, fakes, pipe  # noqa: F401 - pipe is a fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures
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
    """Check 1: the run's records fit one state, and there is no pipeline.json without run.json."""
    found = states.facts(states.read(card, states.board()))
    name, _, problem = states.name(found, 0)
    assert problem is None, (name, problem, found)
    got = states.check(card, states.board(), 1e12, confirm=False)  # far in the future: past SETTLE for an orphan
    assert got is None or got[2] in (None, "stuck"), got


def one(p):
    """Check 2: no second open request (a card the human taps) of one kind for the run. A request in flight (answered,
    executing) is not open: a death leaves one beside the fresh card that replaces it."""
    shown = [r["kind"] for r in decisions.for_run_card(p["card"]) if r["status"] == "open"]
    assert len(shown) == len(set(shown)), shown


def held(p):
    """Both checks after the death, then both after one more flush."""
    whole(p["card"])
    one(p)
    again()
    whole(p["card"])
    one(p)


# -- adhoc.launch_run --------------------------------------------------------------------------------------------

@pytest.fixture
def launching(board, clone, srt, tmp_path, monkeypatch):
    """A --plan launch's world (fakes) before the launch, as test_state_walk.launch_plan has it."""
    p = fakes(board, srt, monkeypatch)
    (tmp_path / "plan.md").write_text(PLAN)
    p["plan"], p["clone"] = str(tmp_path / "plan.md"), clone["path"]
    return p


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="issue #380: a death after pipeline.json and before run.json leaves an orphan run")
def test_launch_dies_between_pipeline_json_and_run_json(launching, monkeypatch):
    die_once(monkeypatch, core, "save_json", lambda path, *a, **k: path.name == "run.json")
    crash(adhoc.launch_run, launching["clone"], "fix/x", "Build it", None, plan=launching["plan"])
    [launching["card"]] = launching["board"]["cards"]
    held(launching)


# -- pipeline.conclude_step (ask mode: the run card completes) ----------------------------------------------------

@pytest.fixture
def concluding(br):
    """The conclude step's flush is next: the pull request reads ready at h1, every session ended its turn."""
    to_conclude(br)
    br["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    agents(br, "idle")
    progress.touch(br["card"], "stop")
    at(br["card"], "working")
    return br


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="issue #391: card done with the step still conclude until the next flush")
def test_conclude_dies_between_the_run_card_and_the_step(concluding, monkeypatch):
    die_once(monkeypatch, pipeline, "save", lambda card, st: st["step"] == "finished")
    crash(pipeline.advance, runs.load(concluding["card"]))
    held(concluding)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="issue #391: card done with the step still conclude until the next flush")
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


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="issue #391: card done with the step still build until the next flush")
def test_build_finish_dies_between_the_run_card_and_the_step(left_to_coordinator, monkeypatch):
    die_once(monkeypatch, pipeline, "save", lambda card, st: st["step"] == "finished")
    crash(pipeline.advance, runs.load(left_to_coordinator["card"]))
    held(left_to_coordinator)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="issue #391: card done with the step still build until the next flush")
def test_build_finish_dies_between_the_run_card_and_the_wait_card(handed_to_human, monkeypatch):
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

    def run_(argv, env=None):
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


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="issue #410: the next recover of the executing request makes a second build card")
def test_recover_dies_between_the_fresh_card_and_the_failed_request(merge_cut, monkeypatch):
    die_once(monkeypatch, decisions, "fail")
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
    debugger found no cause: the fallback request (Roll back or Leave it) is open on the run's card."""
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


def test_settle_failed_dies_between_the_new_question_and_the_release_record(fallback, monkeypatch):
    decisions.transition(fallback["rid"], ("open",), "answered", answer={"q": "maybe"})
    die_once(monkeypatch, release, "save", lambda rec: (rec["deploy"] or {}).get("request") != fallback["rid"])
    crash(release.rollbacks)
    held(fallback)
