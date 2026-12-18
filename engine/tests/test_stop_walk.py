"""stop walk: every stop of the pipeline, at every step it can fire at, answered with Retry and with Skip.

At each case the stop is made with a real code, the request is read, and the human's answer goes through the real path
(answer, act). The walk checks that the text an option shows is the text registered for the action that then runs, and that
an action with no agent starts no session. It fails when STOPS gains a code, or STEPS a step, that no case reaches, and when
an action of RETRIES or SKIPS is never the one a case expects.
"""
import pytest

import muster.pipeline as pipeline
import muster.publish as publish
from tests import steps
from tests.test_conflicts import ready_to_land, w  # noqa: F401 - w is a fixture
from tests.test_pipeline_branch import br, built, to_conclude  # noqa: F401 - br is a fixture
from tests.test_pipeline_branch import reviewed as branch_reviewed
from tests.test_pipeline_bug import bug  # noqa: F401 - fixture
from tests.test_pipeline_design import dz, env, planned  # noqa: F401 - fixtures
from tests.test_pipeline_loop import (
    advance,
    answer,
    pipe,  # noqa: F401 - fixture
    requests,
    run,
    settle,
    state,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

pytestmark = pytest.mark.xdist_group("stop_walk")

CASES = [
    ("debug", "report"), ("debug", "debugger-blocked"),
    ("plan", "planner-blocked"), ("plan", "plan-rounds"),
    ("plan-review", "plan-unpublished"), ("plan-review", "reviewer-blocked"), ("plan-review", "findings"),
    ("coder", "session"), ("coder", "publish"), ("coder", "nothing"), ("coder", "coder-blocked"),
    ("coder", "unchanged"), ("coder", "task-rounds"), ("coder", "refused"),
    ("review", "dialog"), ("review", "unfiled"), ("review", "skip-failed"),
    ("branch-review", "reviewer-blocked"),
    ("branch-fix", "branch-unchanged"), ("branch-fix", "skip-failed"),
    ("branch-rereview", "branch-check"),
    ("conclude", "conclude-refused"), ("conclude", "push-refused"), ("conclude", "unseen"),
    ("conclude", "pushed-unrecorded"), ("conclude", "pr-wrong"),
    ("land", "publish"), ("land", "refused"),
]
EXPECTED = set()  # the names of the actions that cases expected


def at(step, request, monkeypatch):
    """The fixture's run at step, its sessions idle; a RuntimeError when it is not there."""
    if step == "debug":
        p = request.getfixturevalue("bug")
    elif step in ("plan", "plan-review"):
        p = request.getfixturevalue("dz")
        if step == "plan-review":
            planned(p)
    elif step == "land":
        p = request.getfixturevalue("w")
        p["card"] = ready_to_land(p)["card"]
    else:
        p = request.getfixturevalue("br" if step in ("branch-review", "branch-fix", "branch-rereview", "conclude")
                                    else "pipe")
        if step == "review":
            settle(p)
        elif step == "branch-review":
            built(p)
        elif step in ("branch-fix", "branch-rereview"):
            built(p)
            branch_reviewed(p, ("p1",), ())
            if step == "branch-rereview":
                settle(p)
        elif step == "conclude":
            to_conclude(p)
            s = state(p)
            s["pr"] = "https://github.com/o/r/pull/1"
            steps.save(p["card"], s)
            monkeypatch.setattr(publish, "view", lambda run, fields: ("u", {"isDraft": True}))
    if state(p)["step"] != step:
        raise RuntimeError(f"the setup did not reach {step}: {state(p)['step']}")
    return p


@pytest.mark.parametrize("word", ["Retry", "Skip"])
@pytest.mark.parametrize("step, code", CASES)
def test_the_option_text_is_the_action_that_runs(step, code, word, request, monkeypatch):
    p = at(step, request, monkeypatch)
    ran = []
    for table in (pipeline.RETRIES, pipeline.SKIPS):
        for name, (fn, says) in list(table.items()):
            monkeypatch.setitem(table, name, (lambda r, s, name=name, fn=fn: (ran.append(name), fn(r, s))[1], says))
    pipeline.stop(run(p), state(p), code, "x")
    [req] = [r for r in requests(p) if r["status"] == "open"]
    options = {o["label"]: o["description"] for o in req["questions"][0]["options"]}
    retry, skip = pipeline.actions(run(p), state(p))
    if word == "Skip" and skip is None:
        assert "Skip" not in options
        return
    name = retry if word == "Retry" else skip
    EXPECTED.add(name)
    registered = (pipeline.RETRIES if word == "Retry" else pipeline.SKIPS)[name][1]
    assert options[word].startswith(registered)
    before = state(p)["seq"], [s["tab"] for s in state(p)["sessions"]]
    answer(p, word)
    advance(p)
    assert ran == [name]
    after = state(p)
    if name == "again" and step == "plan-review":  # it accepts the plan: the next session is the first coder's
        assert not [s for s in after["sessions"] if s["tab"] not in before[1] and s["role"] == "reviewer"]
    elif name == "again":
        assert after["seq"] == before[0]
    elif word == "Retry" and step not in pipeline.NO_SESSION:
        assert after["seq"] > before[0]


def test_every_stop_is_walked():
    assert set(pipeline.STOPS) <= {code for _, code in CASES}
    assert {step for step in pipeline.STEPS if step not in ("deciding-merge", "root-cause")} <= {step for step, _ in CASES}
    assert set(pipeline.RETRIES) | set(pipeline.SKIPS) <= EXPECTED


def test_a_hint_at_a_conclude_stop_runs_again_and_starts_no_agent(br, monkeypatch, request):
    """The standby agent of the last step reads no hint: the Retry text does not offer one, and typed text retries."""
    p = at("conclude", request, monkeypatch)
    pipeline.stop(run(p), state(p), "push-refused", "x")
    [req] = [r for r in requests(p) if r["status"] == "open"]
    options = {o["label"]: o["description"] for o in req["questions"][0]["options"]}
    assert options["Retry"] == pipeline.RETRIES["again"][1]
    ran, before = [], state(p)["seq"]
    monkeypatch.setitem(pipeline.RETRIES, "again", (lambda r, s: ran.append("again"), "x"))
    answer(p, "try it with this note")
    advance(p)
    assert ran == ["again"] and state(p)["seq"] == before
