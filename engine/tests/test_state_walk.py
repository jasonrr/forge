"""state walk: one test per move of states.MOVES, each driven through the real code.

This is the script to run after any change to a state or a move: bash scripts/test-engine.sh tests/test_state_walk.py -v.

Each walk builds a run in state A with the engine's own code, checks it reads as A, makes the move with a real function of
muster, and checks the run reads as B and the "After:" facts the move's text names. conftest.py's state_problems fixture
checks each state the tests look at; this module checks each move, and test_every_move_is_walked fails when MOVES gains a
move nobody walks. A move the code cannot make yet is in NOT_WALKED with its issue; a move the code makes to another
state than the table says is xfail(strict) with its issue, so it fails the day the code is fixed.
"""
import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.pipeline as pipeline
import muster.runs as runs
import muster.sendback as sendback
import muster.states as states
from tests.test_orchestrator_build import asked, builds, yb  # noqa: F401 - yb is a fixture
from tests.test_orchestrator_hold import answers
from tests.test_pipeline_bug import asked as root_asked, bug  # noqa: F401 - bug is a fixture
from tests.test_pipeline_branch import br, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_pipeline_loop import PLAN, PR, advance, answer, closed, fakes, requests, run, settle, state, stuck
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

WALKED = {}
NOT_WALKED = {
    ("asking", "recorded"): "the answer Record it does not exist yet, issue #385",
    ("recorded", "gone"): "no run reaches recorded yet, issue #385",
    ("launching", "stopped"): "no stop control exists yet, issue #386",
    ("working", "stopped"): "no stop control exists yet, issue #386",
    ("deciding-merge", "stopped"): "no stop control exists yet, issue #386",
    ("working", "gone"): "a conflict run only: the state check skips kinds C and D, issue #387",
}


def walks(a, b):
    """Record that the test walks the move a -> b."""
    def mark(fn):
        WALKED.setdefault((a, b), fn.__name__)
        return fn
    return mark


def state_of(cid):
    """The run's state as the table reads its records, which must fit one state with no problem."""
    facts = states.facts(states.read(cid, states.board()))
    name, _, problem = states.name(facts, 0)
    assert problem is None, (name, problem, facts)
    return name


def test_every_move_is_walked():
    moves = {(a, b) for a, b, _ in states.MOVES}
    assert moves - set(WALKED) - set(NOT_WALKED) == set(), "a move nobody walks"
    assert (set(WALKED) | set(NOT_WALKED)) - moves == set(), "a walk or an entry for a move MOVES lacks"
    assert not set(WALKED) & set(NOT_WALKED)


# -- launch ------------------------------------------------------------------------------------------------------

def launch_plan(board, clone, srt, tmp_path, monkeypatch, begin=None):
    """A --plan launch whose last step, pipeline.begin (the first session), is the one given: None leaves it unrun.
    The run stands as launch_run saved it before any session: card ready, launched no."""
    p = fakes(board, srt, monkeypatch)
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN)
    real = pipeline.begin
    monkeypatch.setattr(pipeline, "begin", begin or (lambda run, s: None))
    try:
        p["card"] = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan))["card"]
    except core.LaunchError:
        p["card"] = next(iter(board["cards"]))
    monkeypatch.setattr(pipeline, "begin", real)
    return p


def refuse(run, state):
    raise core.LaunchError("no window")


@walks("launching", "working")
def test_launching_to_working(board, clone, srt, tmp_path, monkeypatch):
    p = launch_plan(board, clone, srt, tmp_path, monkeypatch)
    assert state_of(p["card"]) == "launching"
    assert adhoc.recover(p["card"]) == 0
    assert state_of(p["card"]) == "working" and run(p)["launched"] is True


@walks("launching", "launch-failed")
def test_launching_to_launch_failed(board, clone, srt, tmp_path, monkeypatch):
    p = launch_plan(board, clone, srt, tmp_path, monkeypatch)
    assert state_of(p["card"]) == "launching"
    monkeypatch.setattr(pipeline, "begin", refuse)
    assert adhoc.recover(p["card"]) == 1
    assert state_of(p["card"]) == "launch-failed"
    assert board["cards"][p["card"]] == "blocked" and board["kinds"][p["card"]] == "capability"


# No issue names this: recover runs the first session itself, so the run goes launch-failed -> working in one call, and
# the table's move launch-failed -> launching never rests. The human decides: add launch-failed -> working, or make
# recover stop at launching.
@walks("launch-failed", "launching")
@pytest.mark.xfail(strict=True, reason="no issue yet: recover ends at working, never at launching")
def test_launch_failed_to_launching(board, clone, srt, tmp_path, monkeypatch):
    p = launch_plan(board, clone, srt, tmp_path, monkeypatch, begin=refuse)
    assert state_of(p["card"]) == "launch-failed"
    assert adhoc.recover(p["card"]) == 0
    assert state_of(p["card"]) == "launching"


# -- a pipeline run at work ----------------------------------------------------------------------------------------

@walks("working", "working")
def test_working_to_working(br):
    assert state_of(br["card"]) == "working"
    before = len(state(br)["sessions"])
    settle(br)  # the coder's check passes: the next step starts
    assert state_of(br["card"]) == "working" and state(br)["step"] == "review"
    [reviewer] = state(br)["sessions"]  # the next step's session is recorded
    assert reviewer["role"] == "reviewer" and before == 1


@walks("working", "asking")
def test_working_to_asking(br):
    assert state_of(br["card"]) == "working"
    stuck(br)
    assert state_of(br["card"]) == "asking"
    [req] = requests(br)
    assert req["status"] == "open" and state(br)["request"] == req["id"]
    assert runs.wait_card(runs.run_dir(br["card"])) and state(br)["code"]


def stuck_run(p):
    stuck(p)
    assert state_of(p["card"]) == "asking"


@walks("asking", "working")
def test_asking_to_working(br):
    stuck_run(br)
    rid = answer(br, "Retry")
    advance(br)
    assert state_of(br["card"]) == "working"
    assert decisions.load(rid)["status"] == "done" and runs.wait_card(runs.run_dir(br["card"])) is None
    s = state(br)
    assert not any(s.get(k) for k in ("request", "why", "code", "decision"))


@walks("asking", "stopped")
def test_asking_to_stopped(br):
    stuck_run(br)
    panes = [r["pane"] for r in state(br)["sessions"]]
    answer(br, "Stop the pipeline")
    advance(br)
    assert state_of(br["card"]) == "stopped" and state(br)["step"] == "stopped"
    assert set(panes) <= set(closed(br))


def clean_finish(p):
    """Every step passes: the pull request is read back and the run card completes (a human-mode run)."""
    to_conclude(p)
    p["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    settle(p)


@walks("working", "finished")
def test_working_to_finished(br):
    to_conclude(br)
    assert state_of(br["card"]) == "working"
    br["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    settle(br)
    assert state_of(br["card"]) == "finished" and br["board"]["cards"][br["card"]] == "done"
    assert state(br)["verdict"]["head"]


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
    assert br["board"]["cards"][br["card"]] == "blocked" and br["ready"] == 0  # the pull request stays a draft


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
    yb["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h1"}, None))
    settle(yb)
    assert state_of(yb["card"]) == "deciding-merge" and state(yb)["step"] == "build"


@walks("deciding-merge", "finished")
def test_deciding_merge_to_finished(yb):
    asked(yb)
    assert state_of(yb["card"]) == "deciding-merge"
    answers(yb, 1, choice="ask", reason="needs a person")
    advance(yb)
    assert state_of(yb["card"]) == "finished" and yb["board"]["cards"][yb["card"]] == "done"


@walks("asking", "dismissed")
def test_asking_to_dismissed(bug):
    root_asked(bug)
    assert state_of(bug["card"]) == "asking"
    answer(bug, "Leave it")
    advance(bug)
    assert state_of(bug["card"]) == "dismissed" and state(bug)["step"] == "left"
    assert bug["board"]["cards"][bug["card"]] == "done"


# -- a finished run: review, merge, release ------------------------------------------------------------------------

from tests.test_release import FakeGh  # noqa: E402
import argparse  # noqa: E402
import muster.config as config  # noqa: E402
import muster.launcher as launcher  # noqa: E402
import muster.release as release  # noqa: E402
import muster.status as status  # noqa: E402
from tests.test_decisions import LINES  # noqa: E402


def github(br, monkeypatch):
    """GitHub as test_release.FakeGh keeps it: the run's pull request (PR) is open at head h1 and `gh pr merge` merges it,
    as commit c1. gh.observed lists the run's state seen inside each merge call."""
    fake = FakeGh()
    fake.prs[PR] = {"url": PR, "number": 1, "state": "OPEN", "headRefName": "fix/x", "headRefOid": "h1",
                    "baseRefName": "main", "isDraft": False, "isCrossRepository": False, "mergeStateStatus": "CLEAN",
                    "autoMergeRequest": None, "mergeCommit": None, "title": "Build it", "statusCheckRollup": []}
    fake.observed, fake.merge_error, fake.reverting = [], None, False  # reverting: git is FakeGh's (a roll back's revert)
    other = core.run

    def run_(argv, env=None):
        if argv[:3] == ["gh", "pr", "merge"] and argv[3] == PR:
            fake.observed.append(state_of(br["card"]))
            if fake.merge_error:
                raise core.CommandError(fake.merge_error)
            fake.merge(1, "Build it")
            return ""
        if argv[0] in ("gh", "/bin/sh") or (argv[0] == "git" and fake.reverting):
            return fake(argv, env=env)
        return other(argv, env=env)
    monkeypatch.setattr(core, "run", run_)
    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, rec, text: None)
    monkeypatch.setattr(decisions, "READBACK_WAIT", 0)
    br["gh"] = fake
    return br


@pytest.fixture
def ship(br, monkeypatch):
    return github(br, monkeypatch)


def recommend(p, tmp_path, choice="merge", feedback=None):
    """The coordinator's recommend, as the CLI runs it, on the run's pull request at the head the review read."""
    (tmp_path / "review.md").write_text("Looks good." + LINES)
    (tmp_path / "activation.md").write_text("none: tests only.")
    if feedback:
        (tmp_path / "feedback.md").write_text(feedback)
    args = argparse.Namespace(run_card=p["card"], pr=PR, head="h1", choice=choice, review=str(tmp_path / "review.md"),
                              feedback=str(tmp_path / "feedback.md") if feedback else None, summary=None,
                              activation=str(tmp_path / "activation.md"))
    assert decisions.recommend(args) == 0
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
    assert req["status"] == "done" and req["outcome"].startswith("✅ Merged")


# issue #378: a refused Merge tap fails the request and makes no new one, so the run reads finished
@walks("merging", "recommended")
@pytest.mark.xfail(strict=True, reason="issue #378: a refused Merge tap leaves no open build request")
def test_merging_to_recommended(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path)
    ship["gh"].merge_error = "gh pr merge: exit 1\nthe base branch policy prohibits the merge"
    tap(ship, "merge")
    assert ship["gh"].observed == ["merging"]
    assert state_of(ship["card"]) == "recommended"
    assert [r for r in builds(ship) if r["status"] == "open"]


@walks("recommended", "revising")
def test_recommended_to_revising(ship, tmp_path):
    finished_run(ship)
    recommend(ship, tmp_path, "send-back", feedback="Rename x.")
    assert state_of(ship["card"]) == "recommended"
    req = tap(ship, "send-back")
    assert state_of(ship["card"]) == "revising"
    assert req["status"] == "done" and req["outcome"] in sendback.SENT  # the feedback reached the agent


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


# No issue names this: pipeline.build_merge saves pipeline.json's merging before it merges, and states.build_fact reads
# that as build waiting first, so the merge's own request, executing, never shows: the run reads deciding-merge for the
# whole merge. The table's second merging row (kind P, card ready, step build, build executing) is never reached.
@walks("deciding-merge", "merging")
@pytest.mark.xfail(strict=True, reason="no issue yet: states.build_fact hides the executing merge request behind merging")
def test_deciding_merge_to_merging(yship):
    orchestrator_merge(yship)
    assert yship["gh"].observed == ["merging"]


def test_a_run_s_own_merge_ends_merged_in_one_call(yship):
    orchestrator_merge(yship)
    assert state_of(yship["card"]) == "merged"  # a merge happens inside one call: the look after it sees merged
    [req] = builds(yship)
    assert req["answer"] == {"action": "merge", "by": "orchestrator"} and req["outcome"].startswith("✅ Merged")


# -- a push from outside, a revision ---------------------------------------------------------------------------------

# issue #377: the stale request ends, and no review card for the pushed head is made
@pytest.mark.xfail(strict=True, reason="issue #377: an outside push leaves no review card")
def test_recommended_to_finished_by_an_outside_push(ship, tmp_path):
    import muster.inbox as inbox

    finished_run(ship)
    req = recommend(ship, tmp_path)
    assert state_of(ship["card"]) == "recommended"
    ship["gh"].prs[PR]["headRefOid"] = "h2"  # someone pushed to the branch
    assert inbox.stale(req).startswith("Not shown: stale: PR moved")
    assert state_of(ship["card"]) == "finished"
    assert f"review:{ship['card']}:h2" in ship["board"]["keys"]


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
    ship["verify"].append(({"url": PR, "state": "OPEN", "headRefOid": "h2"}, None))  # the pull request's new head
    stop_hook(ship, monkeypatch)
    assert state_of(ship["card"]) == "finished"
    assert any(k.startswith(f"review:{ship['card']}:h2") for k in ship["board"]["keys"])  # a review card, new head


# No issue names this: the table says the role's blocked note ends in asking, but its run card stays done and its wait
# card makes ask human, and the revising row has no limit for that (states.limit), so the run reads revising.
@walks("revising", "asking")
@pytest.mark.xfail(strict=True, reason="no issue yet: a blocked note in a revision leaves the run revising, not asking")
def test_revising_to_asking(ship, tmp_path, monkeypatch):
    from pathlib import Path

    sent_back_run(ship, tmp_path)
    (Path(run(ship)["worktree"]) / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    stop_hook(ship, monkeypatch)
    assert runs.wait_card(runs.run_dir(ship["card"]))  # the wait card exists
    assert state_of(ship["card"]) == "asking"


# -- release -------------------------------------------------------------------------------------------------------

import time  # noqa: E402

CHECK = "true"  # the repo's live check: FakeGh answers a /bin/sh -c command with its own exit status
RUN_DEPLOY = {"repo": "o/r", "branch": "production", "sha": "c1"}


@pytest.fixture
def rship(ship, clone, monkeypatch):
    """ship, in a repo that deploys from production and asks before releasing. The run's card is the only run the release
    pass knows (the board's list of done cards, status.cards, is the fake's); GitHub is FakeGh."""
    monkeypatch.setitem(config.settings, "repos", [f"o/r={clone['path']}"])
    monkeypatch.setitem(config.settings, "deploy_branch", ["o/r=production"])
    monkeypatch.setitem(config.settings, "live_check", [f"o/r={CHECK}"])
    cards = ship["board"]["cards"]
    monkeypatch.setattr(status, "cards", lambda: [{"id": c, "status": s} for c, s in cards.items() if s != "archived"])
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
    rship["gh"].runs["c1"] = [deploy_run("failure")]
    release.deploys()
    assert state_of(rship["card"]) == "not-live"


def not_live_run(p, tmp_path, monkeypatch):
    releasing_run(p, tmp_path)
    p["gh"].runs["c1"] = [deploy_run("failure")]
    release.deploys()
    assert state_of(p["card"]) == "not-live"


# No issue names this: a roll back leaves the change not-live while its revert is deployed (release.begin_deploy moves no
# change's state when given the failed deploy's cards), then rolled-back, which the table reads as merged; a fix is
# another run, and the deploy that carries it makes this change live. No code path reads releasing for the failed change.
@walks("not-live", "releasing")
@pytest.mark.xfail(strict=True, reason="no issue yet: no release of a fix or a roll back reads releasing for the failed change")
def test_not_live_to_releasing(rship, tmp_path, monkeypatch):
    not_live_run(rship, tmp_path, monkeypatch)
    rship["gh"].reverting = True
    assert release.roll_back(RUN_DEPLOY)
    for _ in range(12):
        release.tick()
        d = release.load("o/r")["deploy"]
        if d["rollback"] and d["state"] in release.FOLLOWED:
            break
    assert d["rollback"] and d["state"] in release.FOLLOWED  # the revert is released and followed
    assert state_of(rship["card"]) == "releasing"


# -- the cleanup pass retires a finished run -----------------------------------------------------------------------

import muster.cleanup as cleanup  # noqa: E402


def retire(p):
    """What the cleanup pass does to a run it has judged done with (its own rules, test_cleanup.py): record it retired,
    say so on the run card, archive the card."""
    card = p["card"]
    cleanup.retire(card, "test", f"retired {card}: the walk")
    assert runs.load(card)["retired"]["archived"] is True
    assert state_of(card) == "gone"


@walks("finished", "gone")
def test_finished_to_gone(br):
    finished_run(br)
    retire(br)


@walks("finished-skipped", "gone")
def test_finished_skipped_to_gone(ship):
    skipped_run(ship)
    retire(ship)


@walks("stopped", "gone")
def test_stopped_to_gone(br):
    stuck_run(br)
    answer(br, "Stop the pipeline")
    advance(br)
    assert state_of(br["card"]) == "stopped"
    retire(br)


@walks("dismissed", "gone")
def test_dismissed_to_gone(bug):
    root_asked(bug)
    answer(bug, "Leave it")
    advance(bug)
    assert state_of(bug["card"]) == "dismissed"
    retire(bug)


@walks("merged", "gone")
def test_merged_to_gone(ship, tmp_path):
    merged_run(ship, tmp_path)  # no deploy branch: nothing releases it
    retire(ship)


@walks("live", "gone")
def test_live_to_gone(rship, tmp_path):
    releasing_run(rship, tmp_path)
    rship["gh"].runs["c1"] = [deploy_run()]
    release.deploys()
    assert state_of(rship["card"]) == "live"
    retire(rship)


@walks("not-live", "gone")
def test_not_live_to_gone(rship, tmp_path, monkeypatch):
    not_live_run(rship, tmp_path, monkeypatch)
    release.ended(RUN_DEPLOY, "left")  # the answer Leave it: the code's Dismiss it (issue #385)
    assert state_of(rship["card"]) == "not-live"
    retire(rship)


@walks("any", "gone")
def test_any_to_gone_by_hand(br):
    assert state_of(br["card"]) == "working"
    core.kanban("archive", br["card"])  # the human archives the run card
    assert state_of(br["card"]) == "gone"
