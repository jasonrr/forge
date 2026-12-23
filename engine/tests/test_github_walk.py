"""GitHub walk: does a run see what happens to its pull request outside muster?

Each probe is one row of a table: a run at rest in a state (built with the walk's own helpers in test_state_walk.py),
then one outside event on its pull request, given through the fake gh (test_release.FakeGh, as test_state_walk.github
wires it). Then the flush runs twice: runs.flush, then inbox.sweep (the requests' housekeeping, which
`muster flush` runs). Then each probe asserts:

- the state the table gives (muster/states.py STATES and MOVES, docs/decisions/2026-12-07-one-run-state.md);
- that the records fit the stored state (states.fits), with no problem a day later either when the table says nobody acts (no false stuck notice);
- the engine's answer for who acts (progress.who_acts, as test_state_walk.says): the table's actor for that state,
  and never the human with nothing to tap (no open request and no wait).

A pull request that ended (merged or closed) leaves nothing for anyone to review: the table's answer is finished with
nobody to act ("a pull request merged by hand that cleanup resolved", the finished row). The exception is a recommended
run's closed pull request (the human's decision of 2026-12-10, "closed: A"): its build card stays open, a run problem
says to reopen the pull request or archive the run, and a reopened pull request makes the card work again. No row of the table names a
run whose pull request was merged by hand, and this walk adds none.

A probe that shows a fault is xfail(strict, raises=AssertionError) with the issue it proves, or "new". Its setup and its
event raise RuntimeError, never AssertionError, so a broken setup is an error and never reads as the fault. The issue
bodies could not be read here (no network): each match is by the issue's words where the repository quotes them
(docs/decisions/*.md, code comments, and "a queued merge that GitHub drops" in docs/learnings/releases-and-github.md
for #852). #441, #458, #434 and #225 are not quoted anywhere in the repository, so no probe names them.
tests/test_merge_unknown.py covers a Merge tap on an UNKNOWN merge state (#150):
this walk does not repeat it.

One fix to judge against this table: one reader of pull request facts, asked on every flush.

| probe                                                  | result | issue            |
|--------------------------------------------------------|--------|------------------|
| finished, merged by hand                               | holds  | #413 (also #393) |
| finished, closed unmerged                              | fault  | new              |
| finished-skipped, merged by hand                       | holds  | new              |
| recommended, merged by hand                            | holds  | #336             |
| recommended, closed unmerged                           | holds  | decision closed: A (2026-12-10) |
| recommended, closed then reopened                      | holds  | decision closed: A (2026-12-10) |
| recommended, checks cancelled after the recommendation | holds  | #437             |
| recommended, merge queued and still queued             | holds  | #383             |
| recommended, merge queued and then the checks fail     | holds  | #383             |
| recommended, in the merge queue (no auto-merge)        | holds  | #852             |
| recommended, removed from the merge queue              | holds  | #852             |
| recommended, merge queued and then merged              | holds  | #383             |
| recommended, merge queued and then closed unmerged     | holds  | #383             |
| recommended, merge state UNKNOWN then CLEAN            | holds  | test_merge_unknown.py covers the tap (#150) |
| revising, merged by hand                               | holds  | new              |
| revising with a blocked role, merged by hand           | fault  | #397             |
| merging, merged by hand inside the merge call          | holds  | -                |
| merged, a new pull request from the same branch        | holds  | -                |
"""
import json
import time

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.inbox as inbox
import muster.runs as runs
import muster.states as states
from muster import progress
from tests.test_pipeline_branch import br  # noqa: F401 - fixture
from tests.test_pipeline_design import env  # noqa: F401 - fixture
from tests.test_pipeline_loop import PR, pipe  # noqa: F401 - pipe is a fixture
from tests.test_release import FakeGh, run_check
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_state_walk import (  # noqa: F401 - ship is a fixture
    at,
    blocked_revision,
    finished_run,
    merged_run,
    recommend,
    says,
    sent_back_run,
    ship,
    skipped_run,
    tap,
)

DAY = 24 * 3600
NOBODY = {None, "cleanup"}  # who acts when nothing is left to do: an end, or the cleanup pass
SECOND = "https://github.com/o/r/pull/2"


def guarded(what, fn, *a):
    """fn(*a), with an AssertionError (a walk helper's own assert, or the fake gh's unknown command) turned into a
    RuntimeError: only the probe's own checks may read as its fault."""
    try:
        return fn(*a)
    except AssertionError as caught:
        raise RuntimeError(f"{what} failed: {caught!r}") from caught


def flush():
    """The flush, as standalone's `muster flush` runs it: the runs, then the requests' housekeeping."""
    runs.flush()
    inbox.sweep()


def later():
    """A GitHub time a minute from now: after every record the setup wrote (adhoc.ended compares it with them)."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 60))


def hand_merge(gh):
    """A person merges the run's pull request on GitHub: FakeGh's merge, keeping the fields gh pr view and list read."""
    old = dict(gh.prs[PR])
    FakeGh.merge(gh, 1, "Build it")
    gh.prs[PR] = {**old, **gh.prs[PR], "closedAt": later()}


# -- the rows: a run at rest in a state ------------------------------------------------------------------------------

def recommended(p, tmp_path, monkeypatch):
    finished_run(p)
    recommend(p, tmp_path)


START = {  # row -> (the walk's helper that builds it, the state at() checks it reached)
    "finished": (lambda p, t, m: finished_run(p), "finished"),
    "finished-skipped": (lambda p, t, m: skipped_run(p), "finished-skipped"),
    "recommended": (recommended, "recommended"),
    "revising": (lambda p, t, m: sent_back_run(p, t), "revising"),
    "revising-blocked": (blocked_revision, "asking"),  # a sent-back role that ended its turn blocked
    "merged": (lambda p, t, m: merged_run(p, t), "merged"),
}


# -- the columns: an outside event on the pull request ---------------------------------------------------------------

def merged_by_hand(p):
    hand_merge(p["gh"])


def closed_unmerged(p):
    p["gh"].prs[PR].update(state="CLOSED", closedAt=later())


def closed_then_reopened(p):
    closed_unmerged(p)
    flush()
    p["gh"].prs[PR].update(state="OPEN", closedAt=None)


def checks_cancelled(p):
    p["gh"].prs[PR]["statusCheckRollup"] = [run_check(conclusion="CANCELLED")]


def queue(p):
    """The human taps Merge; GitHub queues it (auto-merge) while checks run."""
    gh = p["gh"]
    gh.merge = lambda number, title: gh.prs[PR].update(
        autoMergeRequest={"enabledAt": later()}, mergeStateStatus="BLOCKED",
        statusCheckRollup=[run_check(status="IN_PROGRESS", conclusion=None)])
    tap(p, "merge")


def queued_still_on(p):
    """The human taps Merge; GitHub queues it and the checks are still running at both flushes."""
    queue(p)


def queued_then_checks_fail(p):
    """A check fails: GitHub drops the auto-merge and the pull request stays open."""
    queue(p)
    gh = p["gh"]
    gh.prs[PR].update(autoMergeRequest=None, mergeStateStatus="UNSTABLE",
                      statusCheckRollup=[run_check(conclusion="FAILURE")])


def in_the_merge_queue(p):
    """The human taps Merge in a repository with a merge queue: the pull request is in it, with no auto-merge (as GitHub
    has it)."""
    gh = p["gh"]
    gh.merge = lambda number, title: gh.prs[PR].update(isInMergeQueue=True)
    tap(p, "merge")


def removed_from_the_merge_queue(p):
    """A check fails in the queue: GitHub takes the pull request out, and it stays open."""
    in_the_merge_queue(p)
    flush()
    p["gh"].prs[PR]["isInMergeQueue"] = False


def queued_then_merged(p):
    """The human taps Merge; GitHub queues it. Then the checks pass and GitHub merges it."""
    queue(p)
    hand_merge(p["gh"])
    p["gh"].prs[PR]["autoMergeRequest"] = None


def queued_then_closed(p):
    """The human taps Merge; GitHub queues it. Then the pull request is closed unmerged."""
    queue(p)
    p["gh"].prs[PR].update(state="CLOSED", closedAt=later(), autoMergeRequest=None)


def unknown_then_clean(p):
    p["gh"].prs[PR]["mergeStateStatus"] = "UNKNOWN"
    flush()
    p["gh"].prs[PR]["mergeStateStatus"] = "CLEAN"


def merged_inside_the_merge_call(p):
    """The human taps Merge; while muster's `gh pr merge` runs, a person merges the pull request, so muster's call
    fails with GitHub's 'already merged'."""
    gh = p["gh"]

    def merge(number, title):
        hand_merge(gh)
        raise core.CommandError("gh pr merge: exit 1\nPull request is already merged")
    gh.merge = merge
    tap(p, "merge")
    if gh.observed != ["merging"]:
        raise RuntimeError(f"the merge call did not run in merging: {gh.observed}")


def new_pull_request_after_merge(p):
    """After muster merged the run's pull request, someone opens a new one from the same branch."""
    p["gh"].prs[SECOND] = {**p["gh"].prs[PR], "url": SECOND, "number": 2, "state": "OPEN", "headRefOid": "h3",
                           "mergeCommit": None, "mergedAt": None, "closedAt": None, "isDraft": False,
                           "headRefName": "fix/x", "baseRefName": "main", "isCrossRepository": False}


# -- the extra fact one probe checks ---------------------------------------------------------------------------------

def failed_check_is_read(p):
    """#437: the saved checks reading for the reviewed head names the check that did not pass."""
    got = json.loads(decisions.checks_path({"run_card": p["card"]}).read_text())
    assert got["head"] == "h1" and got["result"] != "passed", got


# -- the probes ------------------------------------------------------------------------------------------------------

def probe(start, event, want, actors, reason=None, extra=None):
    marks = [pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)] if reason else []
    return pytest.param(start, event, want, actors, extra, marks=marks, id=f"{start}-{event.__name__}")


PROBES = [
    probe("finished", merged_by_hand, "merged", NOBODY),
    probe("finished", closed_unmerged, "finished", NOBODY,
          "new: a run whose pull request was closed unmerged still waits for the coordinator's review"),
    probe("finished-skipped", merged_by_hand, "merged", NOBODY),
    probe("recommended", merged_by_hand, "merged", NOBODY),
    # the human's decision (2026-12-10, closed: A): the build card stays open; a run problem tells the human
    probe("recommended", closed_unmerged, "recommended", {"human"}),
    probe("recommended", closed_then_reopened, "recommended", {"human"}),
    probe("recommended", checks_cancelled, "recommended", {"human"}, extra=failed_check_is_read),
    probe("recommended", queued_still_on, "merging", {"engine"}),
    probe("recommended", queued_then_checks_fail, "recommended", {"human"}),
    probe("recommended", in_the_merge_queue, "merging", {"engine"}),
    probe("recommended", removed_from_the_merge_queue, "recommended", {"human"}),
    probe("recommended", queued_then_merged, "merged", NOBODY),
    probe("recommended", queued_then_closed, "finished", {"coordinator"}),  # as a finished run closed unmerged is
    probe("recommended", unknown_then_clean, "recommended", {"human"}),
    probe("revising", merged_by_hand, "merged", NOBODY),
    probe("revising-blocked", merged_by_hand, "finished", NOBODY,
          "issue #397: after the pull request ended the wait closes, the run still reads asking, and nothing asks "
          "the human"),
    probe("recommended", merged_inside_the_merge_call, "merged", {"cleanup"}),
    probe("merged", new_pull_request_after_merge, "merged", {"cleanup"}),
]


@pytest.mark.parametrize("start, event, want, actors, extra", PROBES)
def test_probe(ship, tmp_path, monkeypatch, start, event, want, actors, extra):
    build, rest = START[start]
    guarded("the setup", build, ship, tmp_path, monkeypatch)
    at(ship["card"], rest)
    guarded("the event", event, ship)
    guarded("the first flush", flush)
    guarded("the second flush", flush)

    card = ship["card"]
    facts, name = states.facts(states.read(card)), states.name_of(card)
    row_actor, problem = states.placed(name, facts)
    waits = progress.needs(decisions.open_requests()).get(card, [])
    actor = progress.who_acts((name, row_actor, None, facts, 0.0), waits, card)
    assert (name, problem) == (want, None) and states.fits(name, facts), (name, problem, facts)
    says(card, name, row_actor, facts)
    assert not (actor == "human" and not waits and decisions.wait(card) is None), (
        "the human must act with nothing to tap", name, facts)
    assert actor in actors, (name, actor, facts)
    if actors <= NOBODY:
        assert states.placed(name, facts, DAY)[1] is None, ("stuck with nobody to act", name, facts)
    if extra:
        extra(ship)
