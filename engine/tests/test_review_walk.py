"""review walk: every kind of review of the pipeline, with every kind of finding, driven through the real code.

The table EXPECT is the design (docs/decisions/2026-12-17-stops-states-and-rechecks.md, section 3): for each pair of a
review and a finding, the places the finding goes next. A case writes one finding, advances, and asserts that the
finding is in each place of its set and in no other. Every review is started by `begin` (a recheck's session records
what it confirms), never by setting `task["fix"]` or `state["plan_recheck"]` by hand.

Places: back (a fix round started: the writer's step again, the feedback holds it), asked (a stop of the round limit),
carried (in plan_carried, and in each coder's and each first reviewer's brief), filed (an issue, the task ticked),
task-note (task["p3"]), branch-brief (the branch reviewers' notes section), plan-comment (the plan review's notes
comment), reported (the branch review's comment, and the run goes on). "stray" is never expected: the finding in a
brief of a coder or a first reviewer that carried does not hold.
"""
import json
from pathlib import Path

import pytest

import muster.pipeline as pipeline
from tests import steps
from tests.test_pipeline_branch import br, built  # noqa: F401 - br is a fixture
from tests.test_pipeline_design import dz, env, planned  # noqa: F401 - fixtures
from tests.test_pipeline_loop import (
    advance,
    findings,
    findings_of,
    pipe,  # noqa: F401 - fixture
    requests,
    settle,
    state,
    to_review,
)
from tests.test_pipeline_unfixed import issues  # noqa: F401 - fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

pytestmark = pytest.mark.xdist_group("review_walk")

MARK = "the walked finding"
REVIEWS = ["plan-first", "plan-recheck", "plan-recheck-at-limit", "task-first", "task-recheck", "task-recheck-at-limit",
           "branch", "branch-recheck"]
WITH_OF = REVIEWS[:6]  # the first and the recheck reviews of a plan or a task: a finding can name an earlier one
CASES = [(review, finding) for review in REVIEWS
         for finding in ("p1", "p2", "p3") + (("p2-of", "p3-of") if review in WITH_OF else ())]


def expect(places, *pairs):
    return {pair: set(places) for pair in pairs}


EXPECT = {
    **expect({"back"}, ("plan-first", "p1"), ("plan-first", "p2"), ("plan-first", "p2-of"),
             ("plan-recheck", "p1"), ("plan-recheck", "p2-of"), ("plan-recheck", "p3-of"),
             ("task-first", "p1"), ("task-first", "p2"), ("task-first", "p2-of"),
             ("task-recheck", "p1"), ("task-recheck", "p2-of"), ("task-recheck", "p3-of"), ("branch", "p1")),
    **expect({"asked"}, ("plan-recheck-at-limit", "p1"), ("task-recheck-at-limit", "p1")),
    **expect({"carried", "plan-comment"}, ("plan-recheck", "p2"), ("plan-recheck-at-limit", "p2"),
             ("plan-recheck-at-limit", "p2-of"), ("plan-recheck-at-limit", "p3-of")),
    **expect({"filed"}, ("task-recheck-at-limit", "p2-of"), ("task-recheck-at-limit", "p3-of")),
    **expect({"task-note", "branch-brief"}, ("task-recheck", "p2"), ("task-recheck-at-limit", "p2")),
    **expect({"task-note"}, ("task-first", "p3"), ("task-first", "p3-of"), ("task-recheck", "p3"),
             ("task-recheck-at-limit", "p3")),
    **expect({"plan-comment"}, ("plan-first", "p3"), ("plan-first", "p3-of"), ("plan-recheck", "p3"),
             ("plan-recheck-at-limit", "p3")),
    **expect({"reported"}, ("branch", "p2"), ("branch", "p3"), ("branch-recheck", "p1"), ("branch-recheck", "p2"),
             ("branch-recheck", "p3")),
}


def test_every_case_has_places():
    assert set(CASES) == set(EXPECT) and all(EXPECT[case] for case in CASES)


def put(p, i, severity, of=False):
    """Session i writes the one finding of the case."""
    finding = {"severity": severity, "verdict": "real", "where": "w.py:1", "summary": MARK, "scenario": "it breaks"}
    Path(state(p)["sessions"][i]["out"]).write_text(json.dumps({"findings": [{**finding, **({"of": 1} if of else {})}]}))


def drive_plan(p, review, severity, of):
    planned(p)
    if review == "plan-first":
        put(p, 0, severity, of)
        findings_of(p, 1)
    else:
        findings_of(p, 0, "p2")  # a first review with a p2: the plan goes back, and the recheck confirms it
        findings_of(p, 1)
        settle(p)
        planned(p)
        assert [r["tab"] for r in state(p)["sessions"]] == ["plan-recheck"]
        if review == "plan-recheck-at-limit":
            s = state(p)
            s["plan_rounds"] = pipeline.MAX_ROUNDS
            steps.save(p["card"], s)
        put(p, 0, severity, of)
    settle(p)


def drive_task(p, review, severity, of):
    to_review(p)
    if review != "task-first":
        for _ in range(pipeline.MAX_ROUNDS if review == "task-recheck-at-limit" else 1):
            findings(p, "p2", extra={"of": 1})  # the first review's "of" is dropped
            settle(p)
            settle(p)
            assert state(p)["step"] == "review" and state(p)["tasks"][0].get("fix")
    put(p, 0, severity, of)
    settle(p)


def drive_branch(p, review, severity):
    built(p)
    if review == "branch":
        put(p, 0, severity)
        findings_of(p, 1)
        settle(p)
        return
    findings_of(p, 0, "p1")
    findings_of(p, 1)
    settle(p)
    advance(p)
    settle(p)  # the fix coder
    advance(p)
    assert state(p)["step"] == "branch-rereview"
    put(p, 0, severity)
    settle(p)
    advance(p)


def drive_on(p, seen):
    """Task after task, each review clean, to the branch review: the briefs of the coders, of the first reviewers and
    of the branch reviewers that the finding could have reached."""
    for _ in range(8):
        s = state(p)
        if s["step"] == "branch-review":
            seen["branch"] = [r["brief"] for r in s["sessions"]]
            return
        if s["step"] not in ("coder", "review"):
            return
        seen["coder" if s["step"] == "coder" else "reviewer"] += [r["brief"] for r in s["sessions"]]
        if s["step"] == "review":
            findings(p)
        settle(p)


def section(text, heading):
    return text.split(heading, 1)[1].split("\n## ", 1)[0] if heading in text else ""


def walk(review, finding, request, monkeypatch):
    """The set of places the case's finding is in."""
    severity, _, of = finding.partition("-")
    seen, made = {"coder": [], "reviewer": [], "branch": []}, []
    if review.startswith("plan"):
        p = request.getfixturevalue("dz")
        monkeypatch.setattr(pipeline, "review_lenses", lambda run: "## Lenses\n- correctness: attack\n- invariants: rules\n")
        drive_plan(p, review, severity, bool(of))
    elif review.startswith("task"):
        p = request.getfixturevalue("pipe")
        made = request.getfixturevalue("issues")
        drive_task(p, review, severity, bool(of))
    else:
        p = request.getfixturevalue("br")
        drive_branch(p, review, severity)
    s = state(p)
    places = {
        "back": s["step"] in ("plan", "coder", "branch-fix") and MARK in (s.get("feedback") or ""),
        "asked": bool([r for r in requests(p) if r["status"] == "open"]) and s.get("code") in ("plan-rounds", "task-rounds"),
    }
    if not (places["back"] or places["asked"]):
        drive_on(p, seen)
    s = state(p)
    briefs = seen["coder"] + seen["reviewer"]
    marker = "branch-review" if review == "branch" else "branch-rereview"
    places.update({
        "carried": any(MARK in f["summary"] for f in s.get("plan_carried") or []) and bool(seen["coder"]) and bool(seen["reviewer"])
                   and all(MARK in section(b, "## Notes from earlier reviews") for b in seen["coder"])
                   and all(MARK in section(b, "## Notes from the plan review") for b in seen["reviewer"]),
        "filed": any(MARK in text for _, text in made) and any(t["state"] == "done" and t.get("issue") for t in s["tasks"]),
        "task-note": any(MARK in f["summary"] for t in s.get("tasks") or [] for f in t.get("p3", [])),
        "branch-brief": bool(seen["branch"]) and all(MARK in section(b, "## Notes left by the task reviews")
                                                      for b in seen["branch"]),
        "plan-comment": any(m == "plan-review" and MARK in text for m, text in p["comments"]),
        "reported": s["step"] == "conclude" and any(m == marker and MARK in text for m, text in p["comments"]),
    })
    places["stray"] = any(MARK in b for b in briefs) and not places["carried"]
    if (review, finding) == ("branch", "p2"):
        assert s["blocking"] == 1  # the verdict is not clean
    return {name for name, here in places.items() if here}


@pytest.mark.parametrize("review, finding", CASES)
def test_a_finding_goes_where_the_design_says_and_nowhere_else(review, finding, request, monkeypatch):
    assert walk(review, finding, request, monkeypatch) == EXPECT[review, finding]
