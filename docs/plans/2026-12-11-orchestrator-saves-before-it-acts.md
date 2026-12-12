# Plan: the orchestrator's answers survive a crash

**Goal:** Fix the six items of issue #261. After a crash, a sleep or a skip, muster must still send, count, read and close what the run's orchestrator decided, and say the truth about it.

The orchestrator is the agent that answers a run's questions before the human is asked.

**Design:** `docs/decisions/2026-12-11-orchestrator-saves-before-it-acts.md`

**Branch:** `fix/orchestrator-saves-before-it-acts`

**Verify (whole feature):** `f="$(mktemp "${TMPDIR:-/tmp}/repro-261.XXXXXX")" && awk '/^~~~~sh$/{p=1;next} /^~~~~$/{p=0} p{print;n++} END{exit !n}' docs/decisions/2026-12-11-orchestrator-saves-before-it-acts.md > "$f" && bash "$f"`

This command takes the script out of the design and runs it. Today 9 of its 14 tests fail, and pytest also prints 1 error from the cleanup of one of them. After Task 7 all 14 pass, with no error.

**Does this need to exist, and does it exist already?** Yes, it needs to exist: the design's script shows each fault. The parts to fix it exist already. The plan uses muster's own `decisions.for_run_card`, `decisions.execute`, `decisions.recover`, `read_answer`, `close_orchestrator` and the request's `answered_by`. The pattern is `build_merge` in `engine/muster/pipeline.py`, which looks for its own request before it makes one. The design ruled out new stored state, a package and a write-ahead layer (a log of steps written before they run). Each would add something to maintain, and no item needs it. So there is no new dependency and no new file of code.

**Records followed:**

- `docs/learnings.md`, "orchestrator (PR #173, 2026-12-01)": a step with a side effect names its replay test for each save point. Tasks 1, 2 and 3 do.
- `docs/learnings.md`: save first, and read state first on a replay, so a replay never repeats an effect.
- `docs/learnings.md`: what a run does at its end goes before the run is closed. Task 6 does this.
- `docs/decisions/2026-12-01-orchestrator.md`: one send-back in a run, 10 minutes for one question, and the human's answer wins when it comes first. The plan changes none of these.

**How the code was checked:** all code below was run on a copy of `engine/`. Every task changes `engine/muster/pipeline.py`, so do the tasks in order.

**One task more than the six items:** Task 3 repairs `hand_up`. It has the same fault as #179, in the same file, so it is fixed here and not filed for later.

**One difference from the notes in the design's script:** for #179 the notes read the answer file again after a crash. Task 2 reads the request, because the file can change after the answer was used. The result that the design asks for is the same: muster reads `answered_by`, then logs and counts.

## Task 1
**A send-back cut by a crash is finished, and sent once (#177)**

- **Exists because:** `build_step` saves `sent_back` before it sends. After a crash between the two, muster says "it already sent this run back once", but nothing was sent.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_orchestrator_hold.py`, `engine/tests/test_orchestrator_build.py`
- **Takes:** nothing from another task.
- **Gives:** `Died` and `dies` in `engine/tests/test_orchestrator_hold.py`. Task 2 imports them. Also `pipeline.own_build(run, head, action)` and `pipeline.carry(req)`. `pipeline.send_back(run, state, ans)` now ends the Build question itself, or leaves it for the next flush.
- **Pattern to follow:** `build_merge` in `engine/muster/pipeline.py`. It looks for the request it made before it makes one. While that request is under way, it returns and saves no outcome.

The rule after this task: the build request is the record of the send. `sent_back` is saved only with the outcome, by `build_done`. On each flush (muster's regular pass over its runs), `build_step` looks for the send-back request before it reads the orchestrator's session. So a session that died after the send is not asked again.

A send-back is two requests. The build request holds the choice. `decisions._feedback_from_build` makes a feedback request from it, with `source` set to the build request's id, and that one is typed to the coder. Each of them can be cut.

| What a flush finds | What it does |
|---|---|
| no build request | makes it and sends it |
| a request with status `answered` (made, not sent) | calls `decisions.execute` |
| a request with status `executing`, left by this process or by a dead one | calls `decisions.recover`, which reads what arrived |
| a request with status `executing`, in another live process | waits for the next flush |
| both requests ended | reads the result and saves the outcome |

Three rules, and why:

- **Carry on the feedback request first.** If the build request is recovered first, it ends with "Sending", which is not a result. Then muster would say that the send-back failed, when it arrived.
- **Do this in the first flush too, not only after a crash.** `decisions.execute` can return with the request still `executing`, when the run's lock stays busy.
- **Save no outcome while a request is under way.** `build_step` never runs again after `build_outcome` is saved, so a wrong outcome would stay. The next flush tries again.

**Step 1. Write the failing tests.**

In `engine/tests/test_orchestrator_hold.py`, find:

```python
def launched(board, clone, srt, tmp_path, monkeypatch, mode):
```

Replace with:

```python
class Died(BaseException):
    """muster's process is killed: no `except Exception` of muster's runs."""


def dies(*a, **kw):
    raise Died("muster died")


def launched(board, clone, srt, tmp_path, monkeypatch, mode):
```

In `engine/tests/test_orchestrator_build.py`, find:

```python
import json

import pytest
```

Replace with:

```python
import json
import os

import pytest
```

In `engine/tests/test_orchestrator_build.py`, find:

```python
from tests.test_orchestrator_hold import answers, logged, orch  # noqa: F401
```

Replace with:

```python
from tests.test_orchestrator_hold import Died, answers, dies, logged, orch  # noqa: F401
```

In `engine/tests/test_orchestrator_build.py`, find:

```python
def test_a_second_send_back_is_the_human_s(yb, monkeypatch):
```

Replace with:

```python
def cut_send_back(p, monkeypatch, owner, name, fake=dies):
    """The orchestrator chose send-back, and muster died in owner.name."""
    asked(p)
    answers(p, 1, choice="send-back", note="rename x", reason="a name")
    with monkeypatch.context() as m:
        m.setattr(owner, name, fake)
        with pytest.raises(Died):
            advance(p)


def sent_once(p):
    """One request, its feedback sent, and the run finished with that outcome."""
    [req] = builds(p)
    assert req["status"] == "done" and req["feedback"] == "rename x"
    assert state(p)["sent_back"] is True and state(p)["step"] == "finished"
    assert logged(p)[-1]["choice"] == "send-back" and logged(p)[-1]["applied"] is True
    assert p["waits"] == []  # the human is not asked
    return req


def test_a_crash_before_the_send_back_is_made_still_sends_it_once(yb, monkeypatch):
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    cut_send_back(yb, monkeypatch, decisions, "create")
    assert builds(yb) == []
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_crash_between_the_send_back_made_and_sent_sends_that_one(yb, monkeypatch):
    cut_send_back(yb, monkeypatch, decisions, "execute")
    assert [r["status"] for r in builds(yb)] == ["answered"]
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_crash_during_the_send_back_recovers_it_and_never_sends_it_again(yb, monkeypatch):
    def cut(rid, boot=""):
        decisions.transition(rid, ("answered",), "executing", executing_boot=boot)
        raise Died

    cut_send_back(yb, monkeypatch, decisions, "execute", cut)
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    recovered = []
    monkeypatch.setattr(decisions, "recover", lambda req: (recovered.append(req["id"]), decisions.transition(
        req["id"], ("executing",), "done", outcome=sorted(sendback.SENT)[0])))
    advance(yb)
    assert recovered == [sent_once(yb)["id"]] and yb["executed"] == []


def leaves_executing(p, monkeypatch, boot=None):
    """decisions.execute returns with the request still executing, as when the run's lock stays busy."""
    def execute(rid, mine=""):
        p["executed"].append(rid)
        decisions.transition(rid, ("answered",), "executing", executing_boot=mine if boot is None else boot)
    monkeypatch.setattr(decisions, "execute", execute)
    asked(p)
    answers(p, 1, choice="send-back", note="rename x", reason="a name")


def recovers(monkeypatch, seen):
    """decisions.recover reads that the feedback arrived. A build request recovered before its feedback says Sending."""
    def recover(req):
        seen.append(req["kind"])
        decisions.transition(req["id"], ("executing",), "done", outcome=sorted(sendback.SENT)[0])
    monkeypatch.setattr(decisions, "recover", recover)


def test_a_send_back_its_own_flush_left_executing_is_recovered_at_once(yb, monkeypatch):
    leaves_executing(yb, monkeypatch)
    recovers(monkeypatch, seen := [])
    advance(yb)
    sent_once(yb)
    assert seen == ["build"]


def test_a_send_back_still_under_way_saves_no_outcome_and_is_read_again(yb, monkeypatch):
    leaves_executing(yb, monkeypatch)
    with monkeypatch.context() as m:
        m.setattr(decisions, "recover", lambda req: None)  # the lock is busy for it too
        advance(yb)
    assert state(yb)["step"] == "build" and not state(yb).get("build_outcome") and not state(yb).get("sent_back")
    assert yb["waits"] == [] and logged(yb) == []
    recovers(monkeypatch, [])
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_send_back_another_live_process_has_is_left_to_it(yb, monkeypatch):
    leaves_executing(yb, monkeypatch, boot=f"cli:{os.getppid()}")
    recovers(monkeypatch, seen := [])
    advance(yb)
    assert seen == [] and state(yb)["step"] == "build" and yb["waits"] == []
    [req] = builds(yb)
    decisions.transition(req["id"], ("executing",), "done", outcome=sorted(sendback.SENT)[0])
    advance(yb)
    sent_once(yb)


@pytest.mark.parametrize("cut", ["answered", "executing"])
def test_the_feedback_a_crash_cut_is_carried_on_before_its_build_request(yb, monkeypatch, cut):
    """The build request says Sending when it is recovered while its feedback is under way: the feedback's end counts."""
    def half(rid, boot=""):
        req, _ = decisions.transition(rid, ("answered",), "executing", executing_boot=boot)
        decisions.make_feedback(req, req["feedback"], source=rid, status=cut, answer={"action": "send"})
        raise Died

    cut_send_back(yb, monkeypatch, decisions, "execute", half)
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    recovers(monkeypatch, seen := [])
    advance(yb)
    sent_once(yb)
    [fb] = decisions.for_run_card(yb["card"], "feedback")
    assert fb["status"] == "done"
    assert (yb["executed"], seen) == (([fb["id"]], ["build"]) if cut == "answered" else ([], ["feedback", "build"]))


def test_a_send_back_whose_feedback_did_not_arrive_says_why(yb, monkeypatch):
    def execute(rid, boot=""):
        req, _ = decisions.transition(rid, ("answered",), "executing", executing_boot=boot)
        fb = decisions.make_feedback(req, req["feedback"], source=rid, status="answered", answer={"action": "send"})
        decisions.fail(fb["id"], "Delivery could not be confirmed")
        decisions.transition(rid, ("executing",), "done", outcome="Sending")
    monkeypatch.setattr(decisions, "execute", execute)
    asked(yb)
    answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    advance(yb)
    assert state(yb)["step"] == "finished" and logged(yb)[-1]["applied"] is False
    assert "its send-back did not go through: Delivery could not be confirmed" in yb["waits"][-1]["detail"]


@pytest.mark.parametrize("gone", [False, True])
def test_a_crash_after_the_send_back_reads_its_result(yb, monkeypatch, gone):
    """gone: the orchestrator's session died too. It is not asked again: what it chose is in the request."""
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    cut_send_back(yb, monkeypatch, pipeline, "build_done")
    if gone:
        yb["world"].agents.pop(orch(yb)["pane"])
    advance(yb)
    assert yb["executed"] == [sent_once(yb)["id"]]


def test_a_second_send_back_is_the_human_s(yb, monkeypatch):
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_build.py`. The new tests must fail. Some also print an error from the test's cleanup, because a request is left unfinished. Those errors go away with the fix. `test_a_second_send_back_is_the_human_s` must pass, before and after: it holds the refusal when `sent_back` is set and no request is found.

**Step 2. Make the change in `engine/muster/pipeline.py`.**

In `engine/muster/pipeline.py`, find:

```python
    got, value = heard(run, state, [o["label"] for o in BUILD_OPTIONS])
```

Replace with:

```python
    if req := own_build(run, head, "send-back"):  # a crash after it was made: that one is finished, nothing is asked
        ans = {"choice": "send-back", "note": req["feedback"], "reason": req["review"]}
        return send_back(run, state, ans)
    got, value = heard(run, state, [o["label"] for o in BUILD_OPTIONS])
```

In `engine/muster/pipeline.py`, find:

```python
        state["sent_back"] = True  # first: a crash after it sends nothing twice
        save(run["card"], state)
        return build_done(run, state, send_back(run, state, ans), ans)
```

Replace with:

```python
        return send_back(run, state, ans)
```

In `engine/muster/pipeline.py`, find:

```python
def merged_on_github(pr):
```

Replace with:

```python
def own_build(run, head, action):
    """The newest build request the run's orchestrator answered with action at this head, or None. A repeat after a
    crash reads it back before it makes one."""
    return next((r for r in decisions.for_run_card(run["card"], "build") if r.get("head") == head
                 and (r.get("answer") or {}).get("by") == "orchestrator" and r["answer"].get("action") == action), None)


def merged_on_github(pr):
```

`build_merge` has the same search twice. Use the new function there, so that there is one copy.

In `engine/muster/pipeline.py`, find:

```python
    made = [r for r in decisions.for_run_card(run["card"], "build")
            if r.get("head") == head and (r.get("answer") or {}).get("by") == "orchestrator"]
    req = made[0] if made else None
```

Replace with:

```python
    req = own_build(run, head, "merge")
```

In `engine/muster/pipeline.py`, find:

```python
        req = next((r for r in decisions.for_run_card(run["card"], "build") if r.get("head") == head
                    and (r.get("answer") or {}).get("by") == "orchestrator"), None)
```

Replace with:

```python
        req = own_build(run, head, "merge")
```

Now `send_back`. It calls `build_done` itself, as `build_merge` does.

In `engine/muster/pipeline.py`, find:

```python
def send_back(run, state, ans):
    """The orchestrator's send-back, carried out as a tap's: a build request answered send-back, which decisions sends
    to the standby coder (_feedback_from_build: the same pull request at the reviewed head). None when it was sent,
    else why not."""
    req = decisions.create(
```

Replace with:

```python
def carry(req):
    """Take a request as far as it goes now, and read it again: one that was only made is executed, and one cut
    mid-way is recovered. One that another live process has is left to it."""
    from . import inbox  # lazy: inbox imports gateway

    mine = f"cli:{os.getpid()}"
    if req["status"] == "answered":
        decisions.execute(req["id"], mine)
        req = decisions.load(req["id"])
    boot = req.get("executing_boot") or ""  # empty: a recovery started it
    if req["status"] == "executing" and (boot in ("", mine) or not inbox.running(boot)):
        decisions.recover(req)
        req = decisions.load(req["id"])
    return req


def send_back(run, state, ans):
    """The orchestrator's send-back, carried out as a tap's: a build request answered send-back, which decisions sends
    to the standby coder (_feedback_from_build: the same pull request at the reviewed head). Safe to repeat: the
    request an earlier try made is carried on, never made again. While it is under way nothing is saved, and the next
    flush reads it again; once it ended, build_done gets what became of it."""
    req = own_build(run, state["verdict"]["head"], "send-back") or decisions.create(
```

In `engine/muster/pipeline.py`, find:

```python
    decisions.execute(req["id"], f"cli:{os.getpid()}")
    done = decisions.load(req["id"])
    if sendback.arrived(done):
        return None
    return f"its send-back did not go through: {adhoc.said(done.get('outcome') or done['status'])}"
```

Replace with:

```python

    def feedback():  # the request the build request sends its note with
        return next((carry(r) for r in decisions.for_run_card(run["card"], "feedback")
                     if r.get("source") == req["id"]), None)

    feedback()  # first: a build request recovered while its feedback is under way ends as "Sending", no result
    req = carry(req)
    end = feedback() or req
    if not {req["status"], end["status"]} <= set(decisions.TERMINAL):
        return
    state["sent_back"] = True  # build_done saves it with the outcome: until then the request is the record
    build_done(run, state, None if sendback.arrived(end) else
               f"its send-back did not go through: {adhoc.said(end.get('outcome') or end['status'])}", ans)
```

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_build.py tests/test_merge_unknown.py tests/test_sendback.py`

## Task 2
**An answer the orchestrator gave stays its own after a crash (#179)**

- **Exists because:** `apply_answer` saves the answer in the request, then logs it and counts it. After a crash between these, `answer` does not read who answered. It logs "the human answered first" and does not count the answer.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_orchestrator_answer.py`
- **Takes:** `Died` and `dies` from `engine/tests/test_orchestrator_hold.py` (a `BaseException` class, and a function that raises it). They are there already.
- **Gives:** `answer(run, state, ans=None)` in `engine/muster/pipeline.py`, with the local name `asking`. Task 3 changes the same function.
- **Pattern to follow:** `build_merge` in `engine/muster/pipeline.py`: read back what was done, then record it.

The rule after this task: only `answer` logs and counts. It reads `answered_by` in the request, which is saved in the same write as the answer. Do not log or count before `answer_part`: then a crash counts one answer twice, and a human's answer in that moment is counted as the orchestrator's.

**Never read the answer file again after a crash.** The orchestrator's agent can write in that folder, so the file can change or go away. Then the log, and the pull request comment made from it, would name a choice that muster did not use. The request holds what was used: `partial["0"]` is `[the text, the chosen options]`, and the `audit` entry of step `part` holds the reason. When the orchestrator typed a note, the text is the note and the chosen options are `None`. The choice was then Retry, or Fix it for a root cause: `apply_answer` uses a note only with these two.

With no crash, `apply_answer` gives `answer` the whole answer, so the log line is as today. After a crash, the line has no `remembered` (what the orchestrator still knew from earlier questions). It also has no note that muster did not use. The request does not hold these two, and an empty field is better than a wrong one.

One small thing stays, and the design accepts it: a crash between the log line and the save can write the log line twice. The count stays right.

**Step 1. Write the failing tests, and the tests for the crash moments next to them.**

In `engine/tests/test_orchestrator_answer.py`, find:

```python
import muster.decisions as decisions
import muster.orchestrator as orchestrator
```

Replace with:

```python
import pytest

import muster.decisions as decisions
import muster.orchestrator as orchestrator
```

In `engine/tests/test_orchestrator_answer.py`, find:

```python
from tests.test_orchestrator_hold import CHOICES, STUCK, answers, ask, auto, logged, orch, stopped, text  # noqa: F401
```

Replace with:

```python
from tests.test_orchestrator_hold import (  # noqa: F401
    CHOICES,
    STUCK,
    Died,
    answers,
    ask,
    auto,
    dies,
    logged,
    orch,
    stopped,
    text,
)
```

In `engine/tests/test_orchestrator_answer.py`, find:

```python
def test_the_run_s_end_closes_the_orchestrator_and_posts_its_answers_once(auto):
```

Replace with:

```python
@pytest.mark.parametrize("after", ["the same", "changed", "gone"])
@pytest.mark.parametrize("note", ["", "try the other flag first"])
def test_a_crash_after_its_answer_is_saved_keeps_it_its_own(auto, monkeypatch, note, after):
    """after: what became of its answer file. The log says what was applied, which the request holds."""
    req = stopped(auto)
    answers(auto, 1, choice="Retry", note=note, reason="r")
    real = decisions.answer_part
    with monkeypatch.context() as m:
        m.setattr(decisions, "answer_part", lambda *a, **kw: (real(*a, **kw), dies()))  # saved, then killed
        with pytest.raises(Died):
            advance(auto)
    assert decisions.load(req["id"])["answered_by"] == "orchestrator"
    if after == "changed":
        answers(auto, 1, choice="Skip", reason="another")
    elif after == "gone":
        (runs.run_dir(auto["card"]) / "orchestrator" / "answer-1.json").unlink()
    advance(auto)
    [line] = logged(auto)
    assert (line["choice"], line["note"], line["reason"]) == ("Retry", note or None, "r")
    assert line["applied"] is True and line["handed_up"] is None
    assert state(auto)["orchestrated"] == [["coder", 0]] and state(auto)["asking"] is None
    assert state(auto)["tasks"][0]["state"] == "pending"  # it was a retry
    assert decisions.load(req["id"])["holder"] is None


def test_a_root_cause_s_note_is_read_back_as_fix_it():
    req = {"partial": {"0": ["keep the old parser", None]},
           "audit": [{"step": "part", "by": "orchestrator", "reason": "r"}]}
    assert pipeline.applied(req, {"header": pipeline.ROOT_HEADER}) == {
        "choice": "Fix it", "note": "keep the old parser", "reason": "r"}


def test_a_crash_before_its_answer_is_saved_counts_it_once(auto, monkeypatch):
    stopped(auto)
    answers(auto, 1, choice="Retry", reason="r")
    with monkeypatch.context() as m:
        m.setattr(decisions, "answer_part", dies)
        with pytest.raises(Died):
            advance(auto)
    advance(auto)
    assert state(auto)["orchestrated"] == [["coder", 0]]
    assert [line["applied"] for line in logged(auto)] == [True]


def test_a_human_who_answers_while_its_answer_is_saved_wins_and_is_not_counted(auto, monkeypatch):
    req = stopped(auto)
    answers(auto, 1, choice="Retry", reason="r")
    real = decisions.answer_part

    def late(*a, **kw):
        if kw.get("by"):
            answer(auto, "Stop the pipeline")
        return real(*a, **kw)
    monkeypatch.setattr(decisions, "answer_part", late)
    advance(auto)
    assert decisions.load(req["id"])["outcome"] == pipeline.OUTCOMES["stop"]
    assert not state(auto).get("orchestrated")
    assert [line["handed_up"] for line in logged(auto)] == ["the human answered first"]


def test_a_question_that_ends_while_its_answer_is_saved_is_cleared(auto, monkeypatch):
    req = stopped(auto)
    answers(auto, 1, choice="Retry", reason="r")
    real = decisions.answer_part

    def late(*a, **kw):
        decisions.transition(req["id"], ("open",), "stale")
        return real(*a, **kw)
    monkeypatch.setattr(decisions, "answer_part", late)
    advance(auto)
    assert state(auto)["asking"] is None and state(auto)["request"] is None
    assert not state(auto).get("orchestrated")


def test_the_run_s_end_closes_the_orchestrator_and_posts_its_answers_once(auto):
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_answer.py`. `test_a_crash_after_its_answer_is_saved_keeps_it_its_own`, `test_a_root_cause_s_note_is_read_back_as_fix_it` and `test_a_human_who_answers_while_its_answer_is_saved_wins_and_is_not_counted` must fail. The other two new tests pass today. They are there to catch a wrong fix.

**Step 2. Make the change in `engine/muster/pipeline.py`.**

First, `answer`. It takes the orchestrator's answer when `apply_answer` has it.

In `engine/muster/pipeline.py`, find:

```python
def answer(run, state):
    """Read the open request. True when it ended without an answer (bridge.settle stales it when someone types in
    the pane): it is cleared and the sessions decide what happens next."""
```

Replace with:

```python
def applied(req, asking):
    """The orchestrator's answer as the request holds it, which is what was applied. Its answer file is not read
    again: the agent can have changed it since. Typed words (apply_answer) are a Retry, or a Fix it, with that note."""
    value, chosen = req["partial"]["0"]
    reason = next((e.get("reason") for e in req["audit"] if e["step"] == "part" and e.get("by") == "orchestrator"), None)
    if chosen:
        return {"choice": value, "reason": reason}
    return {"choice": "Fix it" if asking["header"] == ROOT_HEADER else "Retry", "note": value, "reason": reason}


def answer(run, state, ans=None):
    """Read the open request. True when it ended without an answer (bridge.settle stales it when someone types in
    the pane): it is cleared and the sessions decide what happens next. ans: the orchestrator's answer that
    apply_answer just saved in it; after a crash the request tells it (applied)."""
```

When the request ended with no answer, it must clear `asking` too, because `apply_answer` will not do it any more.

In `engine/muster/pipeline.py`, find:

```python
    if req is None or req["status"] not in ("open", "answered"):
        answered(run, state)
        return True
    if req["status"] == "open":
        if req.get("holder"):
            if (state.get("asking") or {}).get("request") == req["id"]:
```

Replace with:

```python
    asking = state.get("asking") or {}
    if req is None or req["status"] not in ("open", "answered"):
        if asking.get("request") == state["request"]:
            state["asking"] = None  # saved by the move: a question that ended is never read as a later one
        answered(run, state)
        return True
    if req["status"] == "open":
        if req.get("holder"):
            if asking.get("request") == req["id"]:
```

In `engine/muster/pipeline.py`, find:

```python
    if (state.get("asking") or {}).get("request") == req["id"]:  # the human answered first: theirs stands
        log_answer(run, state["asking"], None, applied=False, handed_up="the human answered first")
        state["asking"] = None
        save(card, state)
        decisions.update(req["id"], holder=None)  # back in open_requests while it is answered, as any request is
    values = list(req["answer"].values()) if isinstance(req.get("answer"), dict) else []
```

Replace with:

```python
    if asking.get("request") == req["id"]:
        if req.get("answered_by") == "orchestrator":  # the request says whose answer it is, after a crash too
            log_answer(run, asking, ans or applied(req, asking), applied=True)
            state["orchestrated"] = [*(state.get("orchestrated") or []), asking["mark"]]
        else:  # the human answered first: theirs stands
            log_answer(run, asking, None, applied=False, handed_up="the human answered first")
        state["asking"] = None
        save(card, state)  # the count and the cleared question in one write: a replay never counts an answer twice
        decisions.update(req["id"], holder=None)  # back in open_requests while it is answered, as any request is
    values = list(req["answer"].values()) if isinstance(req.get("answer"), dict) else []
```

Then `apply_answer`.

In `engine/muster/pipeline.py`, find:

```python
    request now holds: a human who answered first wins (answer_part keeps the first answer)."""
```

Replace with:

```python
    request now holds: a human who answered first wins (answer_part keeps the first answer). answer() alone logs and
    counts it, from the request's answered_by, so a crash after the save changes neither."""
```

In `engine/muster/pipeline.py`, find:

```python
    _, result = decisions.answer_part(req["id"], 0, gateway.shape(req, 0, value), 1,
                                      lambda parts: gateway.compose(req, parts), by="orchestrator",
                                      reason=ans["reason"])
    log_answer(run, asking, ans, applied=result == "completed")
    if result == "completed":
        state["orchestrated"] = [*(state.get("orchestrated") or []), asking["mark"]]
    state["asking"] = None
    save(run["card"], state)
    decisions.update(req["id"], holder=None)
    return answer(run, state)
```

Replace with:

```python
    decisions.answer_part(req["id"], 0, gateway.shape(req, 0, value), 1,
                          lambda parts: gateway.compose(req, parts), by="orchestrator", reason=ans["reason"])
    return answer(run, state, ans)
```

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_answer.py tests/test_orchestrator_root.py tests/test_pipeline_questions.py`

## Task 3
**A question handed to the human is logged as that, after a crash too**

- **Exists because:** `hand_up` gives the question to the human in the request, then logs it, then clears `asking`. After a crash between these, muster logs "the human answered first" when the human answers. That is false: the orchestrator gave the question up, and no line says so.
- **Model:** sonnet
- **Files:** `engine/muster/pipeline.py`, `engine/muster/orchestrator.py`, `engine/tests/test_orchestrator_answer.py`
- **Takes:** from Task 2, in `answer` in `engine/muster/pipeline.py`: the local name `asking`, and the branch that logs "the human answered first". From `engine/tests/test_orchestrator_hold.py`: `Died` and `dies`, which `engine/tests/test_orchestrator_answer.py` imports already.
- **Gives:** `orchestrator.why_of(text)`.
- **Pattern to follow:** the `answered_by` branch in `answer`, in `engine/muster/pipeline.py`: the request says what was done, and `answer` records it.

`asking` in the run's state names the question that the orchestrator has. `holder` in the request says who must answer. `hand_up` sets `holder` to `None` and puts the reason above the question, in one write. So `asking` still set with no `holder` means one thing only: a hand-up was cut. A question that the human answered first still has its `holder`. No new field is necessary.

The reason is read back from the question's first line, which `orchestrator.lines` wrote. The line's `choice` and `reason` stay empty, but the text of `handed_up` holds the orchestrator's own words.

Do not log before the request is changed. Then a crash would leave a line that says "handed to the human" for a question the orchestrator can still answer.

A crash between the log line and the save can write the log line twice. The design accepts the same thing for an answer.

**Step 1. Write the failing tests.**

In `engine/tests/test_orchestrator_answer.py`, find:

```python
def test_a_question_file_that_was_never_written_is_written_before_the_session_is_prompted(auto):
```

Replace with:

```python
@pytest.mark.parametrize("human", ["after the next flush", "before the next flush", "never"])
def test_a_hand_up_cut_before_its_log_line_is_logged_as_a_hand_up(auto, monkeypatch, human):
    req = stopped(auto)
    answers(auto, 1, choice="ask", reason="it needs a login", lean="Skip")
    with monkeypatch.context() as m:
        m.setattr(pipeline, "log_answer", dies)
        with pytest.raises(Died):
            advance(auto)
    assert decisions.load(req["id"])["holder"] is None and logged(auto) == []
    if human == "before the next flush":
        answer(auto, "Stop the pipeline")
    elif human == "never":
        decisions.transition(req["id"], ("open",), "stale")  # someone typed in the pane
    advance(auto)
    if human == "after the next flush":
        assert len(auto["waits"]) == 1 and state(auto)["asking"] is None
        answer(auto, "Stop the pipeline")
        advance(auto)
    [line] = logged(auto)
    assert line["handed_up"] == "it handed this to you, saying: it needs a login"
    assert line["n"] == 1 and line["applied"] is False
    assert state(auto)["asking"] is None and not state(auto).get("orchestrated")


def test_the_reason_of_a_hand_up_is_read_back_from_its_text():
    for answer_ in ({}, {"lean": "Skip", "looked": "the diff"}):
        assert orchestrator.why_of(orchestrator.lines("it broke: x", answer_, "the question")) == "it broke: x"
    assert orchestrator.why_of("the question") is None


def test_a_question_file_that_was_never_written_is_written_before_the_session_is_prompted(auto):
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_answer.py`. The new tests must fail. `test_the_human_who_answers_first_wins` must pass, before and after: there the human did answer first.

**Step 2. Make the change in `engine/muster/orchestrator.py`.**

In `engine/muster/orchestrator.py`, find:

```python
def lines(why, answer=None, body=None, own=None):
```

Replace with:

```python
HANDED_UP = "The run's orchestrator did not answer this: "


def why_of(text):
    """The why that lines() put at the top of a question's text, or None when it has none."""
    first = text.split("\n", 1)[0]
    return first[len(HANDED_UP):] if first.startswith(HANDED_UP) else None


def lines(why, answer=None, body=None, own=None):
```

In `engine/muster/orchestrator.py`, find:

```python
    head = f"The run's orchestrator did not answer this: {why}"
```

Replace with:

```python
    head = f"{HANDED_UP}{why}"
```

**Step 3. Make the change in `engine/muster/pipeline.py`.**

In `engine/muster/pipeline.py`, find:

```python
    asking = state.get("asking") or {}
    if req is None or req["status"] not in ("open", "answered"):
```

Replace with:

```python
    asking = state.get("asking") or {}
    if req and asking.get("request") == req["id"] and not req.get("holder"):  # a crash cut hand_up after its first write
        log_answer(run, asking, None, applied=False,
                   handed_up=orchestrator.why_of(req["questions"][0]["text"]) or "it did not answer")
        state["asking"], asking = None, {}
        save(card, state)
    if req is None or req["status"] not in ("open", "answered"):
```

In `engine/muster/pipeline.py`, find:

```python
    """The question is the human's: the orchestrator's lines (orchestrator.lines) go above it and the hold is lifted.
    The caller pages."""
```

Replace with:

```python
    """The question is the human's: the orchestrator's lines (orchestrator.lines) go above it and the hold is lifted,
    in one write. answer() finishes the rest when a crash cuts it here. The caller pages."""
```

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_answer.py tests/test_orchestrator_root.py tests/test_pipeline_questions.py`

## Task 4
**An answer that is there is read after the 10 minutes (#178)**

- **Exists because:** `heard` checks the time limit before it looks for the answer file. When the machine slept, the orchestrator's answer is there, but muster throws it away and asks the human.
- **Model:** haiku
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_orchestrator_hold.py`
- **Takes:** nothing from another task.
- **Gives:** in `heard`, the local name `answer` (the path of the answer file) is now set before the `try`.
- **Pattern to follow:** the last two lines of `heard` in `engine/muster/pipeline.py`, which call `read_answer`.

Past the limit, read the file at once when it is there. Do not only skip the limit. If the session is gone, the code further down deletes the answer and asks again. If the session hangs at work, that code waits with no limit.

Also say whether the session is still at work: `rec["open"]`. `turn_ended` reads it. While it is true, muster cannot trust the Stop mark of a later step's session, and waits 25 seconds more for each one. So set it to false when the session is gone or ready. Leave it true when the session works, because its own Stop mark is still to come. Leave it as it is when the session cannot be read: that failure must not reach the `except` below, which asks a fresh session and deletes the answer.

**Step 1. Write the failing tests.**

In `engine/tests/test_orchestrator_hold.py`, find:

```python
def test_a_dialog_in_its_pane_hands_the_question_up_and_keeps_the_pane(auto):
```

Replace with:

```python
@pytest.mark.parametrize("session", ["idle", "working", "gone"])
def test_heard_reads_an_answer_that_is_there_after_orch_max(auto, session):
    """The machine slept past the limit. Whatever the session does now, its answer is used, and not asked for again."""
    stopped(auto)
    answers(auto, 1, choice="Skip", reason="done already")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)
    if session == "gone":
        auto["world"].agents.pop(orch(auto)["pane"])
    else:
        auto["world"].agents[orch(auto)["pane"]]["agent_status"] = session
    got, a = heard(auto)
    assert got == "answer" and a["choice"] == "Skip" and a["reason"] == "done already"
    assert orch(auto)["open"] is (session == "working")  # only a session at work has its Stop still to come


def test_heard_reads_a_late_answer_when_its_session_cannot_be_read(auto, monkeypatch):
    stopped(auto)
    answers(auto, 1, choice="Skip", reason="done already")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)

    def unread(rec):
        raise core.CommandError("the multiplexer is down")
    monkeypatch.setattr(pipeline.multiplexers, "of", unread)
    assert heard(auto)[0] == "answer"
    assert state(auto)["asking"]["failed"] == 0


def test_heard_says_why_a_late_answer_cannot_be_used(auto):
    stopped(auto)
    answers(auto, 1, choice="Dance")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)
    got, why = heard(auto)
    assert got == "unusable" and "is not one of the choices" in why


def test_a_dialog_in_its_pane_hands_the_question_up_and_keeps_the_pane(auto):
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_hold.py`. The new tests must fail. `test_heard_gives_up_after_orch_max` must pass, before and after: with no file, the limit still ends the wait.

**Step 2. Make the change in `heard`, in `engine/muster/pipeline.py`.**

In `engine/muster/pipeline.py`, find:

```python
    card, asking, rec = run["card"], state["asking"], state.get("orchestrator")
    try:
```

Replace with:

```python
    card, asking, rec = run["card"], state["asking"], state.get("orchestrator")
    answer = orchestrator_dir(run) / f"answer-{asking['n']}.json"
    try:
```

In `engine/muster/pipeline.py`, find:

```python
        if asking["at"] and time.time() - asking["at"] > ORCH_MAX:
```

Replace with:

```python
        if asking["at"] and time.time() - asking["at"] > ORCH_MAX:
            if os.path.lexists(answer):  # the machine slept: it answered, and nothing looked until now
                with contextlib.suppress(*runs.ERRORS):  # unread: it stays open, and its answer is used all the same
                    agent = multiplexers.of(rec).agent(rec["pane"])
                    rec["open"] = (agent is not None and agent.get("agent") == core.kind_of(rec)
                                   and agent.get("agent_status") not in multiplexers.READY)
                    save(card, state)
                got, why = read_answer(answer, choices)
                return ("answer", got) if got else ("unusable", f"its answer file cannot be used: {why}")
```

In `engine/muster/pipeline.py`, find:

```python
    answer = orchestrator_dir(run) / f"answer-{asking['n']}.json"
    seen = progress.mtimes(card)
```

Replace with:

```python
    seen = progress.mtimes(card)
```

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_hold.py`

## Task 5
**A fresh session does not restart the 10 minutes (#182)**

- **Exists because:** `ask_orchestrator` sets the start time on each call. When the first session fails, the fresh one gets 10 new minutes, so one question can wait about 20 minutes.
- **Model:** haiku
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_orchestrator_hold.py`
- **Takes:** nothing from another task.
- **Gives:** nothing to another task.
- **Pattern to follow:** `turn_ended` in `engine/muster/pipeline.py`, which compares the Stop mark with the session's own `prompt.at`.

This change has two parts, and both are necessary. The Stop mark is a file whose time says when a turn ended. All sessions of a run share it. When the start time stays old, the dead session's Stop mark is newer than it. Then muster thinks that the fresh session ended its turn with no answer. So `heard` must compare the mark with the time of the session's own prompt.

**Step 1. Write the tests.**

In `engine/tests/test_orchestrator_hold.py`, find:

```python
import json
import os

import pytest
```

Replace with:

```python
import json
import os
import time

import pytest
```

In `engine/tests/test_orchestrator_hold.py`, find:

```python
def test_heard_gives_up_after_orch_max(auto):
```

Replace with:

```python
def asked_at(p, ago):
    """The open question was asked this many seconds ago; returns that time."""
    s = state(p)
    s["asking"]["at"] = at = time.time() - ago
    steps.save(p["card"], s)
    return at


def test_a_fresh_session_keeps_the_question_s_first_start(auto):
    stopped(auto)
    first = asked_at(auto, 300)
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("wait", None)
    assert state(auto)["asking"]["failed"] == 1 and state(auto)["asking"]["at"] == first
    asked_at(auto, pipeline.ORCH_MAX + 1)
    assert heard(auto) == ("failed", "it did not answer in 10 minutes")


def test_the_dead_session_s_stop_is_not_the_fresh_one_s(auto):
    stopped(auto)
    asked_at(auto, 300)
    progress.touch(auto["card"], "stop")  # the first session's turn ended after the question, then its pane died
    os.utime(progress.activity(auto["card"]) / "stop", (time.time() - 60,) * 2)
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("wait", None)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"  # ready, and its own turn has not ended
    assert heard(auto) == ("wait", None)


def test_heard_gives_up_after_orch_max(auto):
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_hold.py`. `test_a_fresh_session_keeps_the_question_s_first_start` must fail. `test_the_dead_session_s_stop_is_not_the_fresh_one_s` passes today. It fails when only the first part below is made.

**Step 2. Make both changes in `engine/muster/pipeline.py`.**

First, `ask_orchestrator`.

In `engine/muster/pipeline.py`, find:

```python
        asking.update(at=time.time(), idle_since=None)
```

Replace with:

```python
        # A fresh session after a failed one keeps the first start: the limit is the question's, not the session's.
        # at is None when the first write failed.
        asking.update(at=asking["at"] if asking["failed"] and asking["at"] else time.time(), idle_since=None)
```

Then `heard`.

In `engine/muster/pipeline.py`, find:

```python
    if seen.get("stop", 0) < asking["at"] and not os.path.lexists(answer):
```

Replace with:

```python
    # asking["at"] can be older than this session (a fresh one keeps it): a dead session's Stop is not this one's
    since = max(asking["at"], (rec.get("prompt") or {}).get("at") or 0)
    if seen.get("stop", 0) < since and not os.path.lexists(answer):
```

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_hold.py`

## Task 6
**Skip closes the orchestrator when the final record is not published (#175)**

- **Exists because:** this path of `skip` ends the run and does not call `close_orchestrator`. The orchestrator's tab stays open for ever, and the pull request never gets the comment with its answers.
- **Model:** haiku
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_orchestrator_build.py`
- **Takes:** nothing from another task.
- **Gives:** nothing to another task.
- **Pattern to follow:** `conclude_step` and `halt` in `engine/muster/pipeline.py`. Both call `close_orchestrator(run, state)` before the run ends, because a finished run gets no more flushes.

**Step 1. Write the failing test.**

In `engine/tests/test_orchestrator_build.py`, find:

```python
def test_through_runs_flush_at_yolo(yb):
```

Replace with:

```python
def test_skip_with_the_record_not_published_closes_the_orchestrator(br):
    to_conclude(br)
    with steps.lock(br["card"]):
        s = state(br)
        pipeline.start_session(run(br), s, "orchestrator", "opus", "hi", label="orchestrator")
        s["orchestrator"]["open"] = False  # its turn is over
        pipeline.save(br["card"], s)
        pipeline.stop(run(br), state(br), "refused", "publish", unpushed="were not published")
    pane = orch(br)["pane"]
    (runs.run_dir(br["card"]) / pipeline.ORCHESTRATOR_LOG).write_text(json.dumps(
        {"n": 1, "question": "Pipeline", "class": "stuck", "choice": "Retry", "reason": "r", "handed_up": None}) + "\n")
    answer(br, "Skip")
    advance(br)
    assert state(br)["step"] == "finished"
    assert pane in closed(br) and state(br)["orchestrator"] is None
    assert len(orchestrator_comments(br)) == 1


def test_through_runs_flush_at_yolo(yb):
```

In `engine/tests/test_orchestrator_build.py`, find:

```python
from tests.test_pipeline_loop import PR, advance, agents, closed, pipe, run, settle, state  # noqa: F401
```

Replace with:

```python
from tests.test_pipeline_loop import PR, advance, agents, answer, closed, pipe, run, settle, state  # noqa: F401
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_build.py`. The new test must fail.

**Step 2. Make the change in `skip`, in `engine/muster/pipeline.py`.**

In `engine/muster/pipeline.py`, find:

```python
                f"{state['pr']}")
        answered(run, state)
        return move(run, state, "finished-skipped", {"status": "blocked", "text": text, "patch": {"step": "finished"}},
```

Replace with:

```python
                f"{state['pr']}")
        close_orchestrator(run, state)  # before the run ends, as in conclude_step: a finished run gets no more flushes
        answered(run, state)
        return move(run, state, "finished-skipped", {"status": "blocked", "text": text, "patch": {"step": "finished"}},
```

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_build.py tests/test_pipeline_branch.py`

## Task 7
**The links comment is never posted for the orchestrator's session (#183)**

- **Exists because:** `ensure_sessions` posts the run's links when `seq` (the count of sessions started) is 1, and does not ask whose session it is. If the orchestrator were the first session, the comment would come from a session that is not a step's.
- **Model:** haiku
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_orchestrator_hold.py`
- **Takes:** nothing from another task.
- **Gives:** nothing to another task.
- **Pattern to follow:** `own(rec)` in `ensure_sessions`, in `engine/muster/pipeline.py`. The lines just above use it already. It is false for the orchestrator.

No real way to reach this state was found. The test builds it by hand, and its text says so. The design asks for the guard all the same.

**Step 1. Write the failing test.**

In `engine/tests/test_orchestrator_hold.py`, find:

```python
def test_the_orchestrators_hooks_carry_its_marker_and_its_session_end_runs_nothing(auto, monkeypatch):
```

Replace with:

```python
def test_an_orchestrator_that_is_the_first_session_posts_no_links(auto, monkeypatch):
    """Issue 183. The state is made by hand (seq 0): no launch path was found that reaches it."""
    s, seen, real = state(auto), [], core.kanban
    auto["world"].agents.pop(s["sessions"][0]["pane"])  # its agent name ends in s1, the one the next session gets
    s.update(seq=0, sessions=[])
    steps.save(auto["card"], s)
    monkeypatch.setattr(core, "kanban", lambda *a, **kw: (seen.append(a), real(*a, **kw))[1])
    with steps.lock(auto["card"]):
        pipeline.start_session(run(auto), state(auto), "orchestrator", "opus", "hi", label="orchestrator")
    assert orch(auto)["prompt"]["state"] and state(auto)["seq"] == 1
    assert not [a for a in seen if a[0] == "comment" and a[2].startswith(core.LINKS_PREFIX)]


def test_the_orchestrators_hooks_carry_its_marker_and_its_session_end_runs_nothing(auto, monkeypatch):
```

Run `bash scripts/test-engine.sh tests/test_orchestrator_hold.py`. The new test must fail.

**Step 2. Make the change in `ensure_sessions`, in `engine/muster/pipeline.py`.**

In `engine/muster/pipeline.py`, find:

```python
        if state["seq"] == 1:
```

Replace with:

```python
        if state["seq"] == 1 and own(rec):  # the links are a step's session's, never the orchestrator's
```

**Step 3. Run the design's script.** It is the proof for the whole of issue #261, and this is the last task. The command is the second half of the Verify line. All 14 of its tests must pass.

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_hold.py && f="$(mktemp "${TMPDIR:-/tmp}/repro-261.XXXXXX")" && awk '/^~~~~sh$/{p=1;next} /^~~~~$/{p=0} p{print;n++} END{exit !n}' docs/decisions/2026-12-11-orchestrator-saves-before-it-acts.md > "$f" && bash "$f"`

## Not in this plan

- A change to the manual. `docs/muster/reference.md` says that you are asked when the orchestrator "does not answer within 10 minutes". That is still true.
- The second log line that a crash between the log and the save can leave. The design accepts it, and the count stays right.
- A log line for a question that muster lost track of, when a crash cuts that hand-up. The human is still asked, and no false line is written.
