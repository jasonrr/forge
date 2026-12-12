# Root cause: jasonrr/forge#261

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script builds the #183 state by hand: I found no real way to reach it.

**Fix all six items of #261, but not #179 and #182 the way the brief says.** All are in `engine/muster/pipeline.py`. I ran each one.

- **#177** (line 2454): `sent_back` is saved before the send. After a crash, muster says "already sent". Fix: look for the send-back request first, as `build_merge` does. Save `sent_back` with the outcome. No "once" effect: this can be read back.
- **#179** (2026, 2365): after a crash, `answer` does not read `answered_by`, so it logs the human. Fix: read it there, then log and count. The brief's reorder can count one answer twice.
- **#178** (2276): the limit comes before the answer file. Fix: past the limit, read the file at once if it is there.
- **#182** (2236): a retry restarts the 10 minutes, once, not for ever. Fix: keep the first `at`. Also compare the Stop mark (a turn ended) at 2298 with the session's own `prompt.at`, or the dead session's mark counts for the new one.
- **#175** (2086): Skip does not close the orchestrator. Fix: call `close_orchestrator` before `answered`.
- **#183** (755): the check does not ask whose session it is. Fix: add `and own(rec)`.

**Proof:** 6 of 6 main tests fail now. With these fixes on a copy, they pass, and so do 149 existing tests.

**Ruled out:** new state, a package, a write-ahead layer. None is needed. Details are at the top of `repro.sh`.

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Issue 261: tests for each item, and for the crash moments next to it. Run from the worktree root. Exits non-zero
# while any item's bug is there. It writes only to a temporary folder, uses the suite's fakes, and needs no network.
# A "crash" is a simulated kill (a BaseException), not a killed process.
#
# NOTES FOR THE FIX (lines are in engine/muster/pipeline.py at 2509045). All of it was tried on a copy.
# #177 build_step saves sent_back (2454-2455) before send_back makes the request (2456); a replay stops at 2450.
#   A crash after the send, before build_done saves, gives the same wrong line though the feedback went out. A crash
#   between decisions.create and decisions.execute leaves an answered request that this step never sends.
#   Fix: find the build request with this head and answer {"action": "send-back", "by": "orchestrator"} first. None:
#   create and execute. answered: execute. executing: decisions.recover. Ended: read its result. Set sent_back in
#   memory and let build_done save it with build_outcome. Keep the refusal when sent_back is set and no request is found.
# #179 apply_answer: answer_part (2365), log (2368), count and asking=None saved (2370-2372). A replay enters answer()
#   at 2026 and logs "the human answered first". Literal reorder (save and log first): one answer is counted twice, and
#   a human's answer in that moment is counted and logged as the orchestrator's.
#   Fix: in answer(), when req["answered_by"] == "orchestrator", read answer-<n>.json again with read_answer, log it as
#   applied and add asking["mark"] to orchestrated. apply_answer then only calls answer_part and answer(), so one place
#   does it. Left over: a crash between the log line and the save can write the log line twice; the count stays right.
# #178 heard: limit (2276), answer file (2296). Fix: past the limit, with the file there, return read_answer's result at
#   once. Only skipping the limit when the file is there is not enough: with the session gone, the answer is deleted
#   (2235) and asked again; with a session stuck at work, it waits with no limit.
# #182 ask_orchestrator sets at on every call (2236). The second failure ends it (2260), so the wait is at most about
#   20 minutes. Fix: keep at when failed > 0 and at is set (it is None when the first write failed). At 2298 compare the
#   stop mark with max(asking["at"], rec["prompt"]["at"]), which is saved already.
# #175 skip (2086-2091): close_orchestrator(run, state) before answered, as conclude_step does (1557). Today the tab
#   stays open and the pull request never gets the orchestrator's answers comment.
# #183 ensure_sessions (755). The orchestrator starts only from advance, which needs launched, which is saved only after
#   a first session took seq 1. So no real path was found. The guard is: state["seq"] == 1 and own(rec).
set -euo pipefail
root="$PWD"
[ -f "$root/engine/muster/pipeline.py" ] || { echo "run this from the repository root" >&2; exit 2; }
py=""
for c in "${HERMES_PYTHON:-}" "$HOME/.hermes/hermes-agent/.venv/bin/python" "$HOME/.hermes/hermes-agent/venv/bin/python" "$root/engine/.venv/bin/python"; do
  if [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import pytest' 2>/dev/null; then py="$c"; break; fi
done
[ -n "$py" ] || { echo "no Python with pytest" >&2; exit 2; }
tmp="$(mktemp -d "${TMPDIR:-/tmp}/repro-261.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/test_issue_261.py" <<'PY'
import os
import time

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.pipeline as pipeline
import muster.progress as progress
import muster.sendback as sendback
from tests import steps
from tests.test_decisions import rec_args, world  # noqa: F401
from tests.test_orchestrator_build import asked, builds, executes, yb  # noqa: F401
from tests.test_orchestrator_hold import answers, auto, heard, logged, orch, stopped  # noqa: F401
from tests.test_pipeline_branch import br, passing, to_conclude  # noqa: F401
from tests.test_pipeline_loop import PR, advance, answer, closed, pipe, requests, run, settle, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401
from tests.test_runs import board, clone  # noqa: F401


class Died(BaseException):
    """The process is killed: no handler of muster's runs."""


def dies(*a, **kw):
    raise Died("muster died")


def test_177_a_crash_before_the_send_still_sends_once(yb, monkeypatch):
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    asked(yb)
    answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    with monkeypatch.context() as m:
        m.setattr(decisions, "create", dies)  # killed just before the send-back's request is made
        with pytest.raises(Died):
            advance(yb)
    assert builds(yb) == []  # nothing was sent
    advance(yb)
    assert len(builds(yb)) == 1, f"never sent; it says: {logged(yb)[-1]['handed_up']}"


def test_179_a_crash_after_the_answer_is_saved_keeps_it_the_orchestrator_s(auto, monkeypatch):
    req = stopped(auto)
    answers(auto, 1, choice="Retry", reason="r")
    real = decisions.answer_part
    with monkeypatch.context() as m:
        m.setattr(decisions, "answer_part", lambda *a, **kw: (real(*a, **kw), dies()))  # saved, then killed
        with pytest.raises(Died):
            advance(auto)
    assert decisions.load(req["id"])["answered_by"] == "orchestrator"
    advance(auto)
    assert (logged(auto)[-1]["handed_up"], state(auto).get("orchestrated")) == (None, [["coder", 0]])


def test_178_an_answer_that_is_there_is_read_after_the_limit(auto):
    stopped(auto)
    answers(auto, 1, choice="Skip", reason="done already")
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1  # the machine slept
    steps.save(auto["card"], s)
    assert heard(auto)[0] == "answer"


def test_182_a_fresh_session_keeps_the_first_start_time(auto):
    stopped(auto)
    s = state(auto)
    s["asking"]["at"] = first = time.time() - 300
    steps.save(auto["card"], s)
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("wait", None)
    assert state(auto)["asking"]["failed"] == 1 and state(auto)["asking"]["at"] == first


def test_175_skip_with_the_record_not_published_closes_the_orchestrator(br):
    to_conclude(br)
    s = state(br)
    with steps.lock(br["card"]):
        pipeline.start_session(run(br), s, "orchestrator", "opus", "hi", label="orchestrator")
        s["orchestrator"]["open"] = False
        pipeline.save(br["card"], s)
        pane = s["orchestrator"]["pane"]
        pipeline.stop(run(br), state(br), "refused", "publish", unpushed="were not published")
    answer(br, "Skip")
    advance(br)
    assert state(br)["step"] == "finished"
    assert pane in closed(br) and state(br)["orchestrator"] is None


def test_183_an_orchestrator_that_is_the_first_session_posts_no_links(auto, monkeypatch):
    """The state is made by hand (seq 0): no launch path was found that reaches it."""
    s, seen, real = state(auto), [], core.kanban
    auto["world"].agents.pop(s["sessions"][0]["pane"])  # its agent name ends in s1, the one the next session gets
    s.update(seq=0, sessions=[])
    steps.save(auto["card"], s)
    monkeypatch.setattr(core, "kanban", lambda *a, **kw: (seen.append(a), real(*a, **kw))[1])
    with steps.lock(auto["card"]):
        pipeline.start_session(run(auto), state(auto), "orchestrator", "opus", "hi", label="orchestrator")
    assert not [a for a in seen if a[0] == "comment" and a[2].startswith(core.LINKS_PREFIX)]


# The crash moments next to each item. Some pass today: they fail with a literal reorder.


def test_177b_crash_after_the_send_before_the_outcome_does_not_send_twice(yb, monkeypatch):
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    asked(yb); answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    with monkeypatch.context() as m:
        m.setattr(pipeline, "build_done", dies)
        with pytest.raises(Died): advance(yb)
    assert len(builds(yb)) == 1
    advance(yb)
    assert len(builds(yb)) == 1 and len(yb["executed"]) == 1 and logged(yb)[-1]["applied"] is True


def test_177c_crash_between_create_and_execute(yb, monkeypatch):
    asked(yb); answers(yb, 1, choice="send-back", note="rename x", reason="a name")
    with monkeypatch.context() as m:
        m.setattr(decisions, "execute", dies)
        with pytest.raises(Died): advance(yb)
    [r] = builds(yb); assert r["status"] == "answered"
    executes(yb, monkeypatch, sorted(sendback.SENT)[0])
    advance(yb)
    assert len(builds(yb)) == 1 and yb["executed"] == [r["id"]] and logged(yb)[-1]["applied"] is True


def test_179b_crash_before_the_answer_is_saved_counts_once(auto, monkeypatch):
    stopped(auto); answers(auto, 1, choice="Retry", reason="r")
    with monkeypatch.context() as m:
        m.setattr(decisions, "answer_part", dies)
        with pytest.raises(Died): advance(auto)
    advance(auto)
    assert state(auto)["orchestrated"] == [["coder", 0]]
    assert [l["applied"] for l in logged(auto)] == [True]


def test_179c_a_human_who_answers_in_the_window_is_not_counted(auto, monkeypatch):
    stopped(auto); answers(auto, 1, choice="Retry", reason="r")
    real = decisions.answer_part
    def late(*a, **kw):
        if kw.get("by"): answer(auto, "Stop the pipeline")
        return real(*a, **kw)
    monkeypatch.setattr(decisions, "answer_part", late)
    advance(auto)
    assert not state(auto).get("orchestrated") and all(not l["applied"] for l in logged(auto))


def test_182b_the_dead_sessions_stop_is_not_the_fresh_ones(auto):
    stopped(auto)
    s = state(auto); s["asking"]["at"] = time.time() - 300; steps.save(auto["card"], s)
    progress.touch(auto["card"], "stop")  # the first session's Stop hook, then its pane dies
    f = progress.activity(auto["card"]) / "stop"; os.utime(f, (time.time()-60,)*2)
    auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto) == ("wait", None)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"  # ready, its turn not begun or its hook late
    assert heard(auto) == ("wait", None)


def test_182c_two_failures_end_it_so_the_clock_restarts_once(auto):
    stopped(auto)
    auto["world"].agents.pop(orch(auto)["pane"]); assert heard(auto) == ("wait", None)
    auto["world"].agents.pop(orch(auto)["pane"]); assert heard(auto)[0] == "failed"


def _late(auto):
    stopped(auto); answers(auto, 1, choice="Skip", reason="done")
    s = state(auto); s["asking"]["at"] -= pipeline.ORCH_MAX + 1; steps.save(auto["card"], s)


def test_178b_late_answer_there_and_pane_gone(auto):
    _late(auto); auto["world"].agents.pop(orch(auto)["pane"])
    assert heard(auto)[0] == "answer"


def test_178c_late_answer_there_and_session_still_working(auto):
    _late(auto); auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "working"
    assert heard(auto)[0] != "wait"
PY
cd "${ENGINE:-$root/engine}"
env -u MUSTER_PANE PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD" "$py" -m pytest -q -p no:cacheprovider -p tests.conftest \
  --rootdir="$tmp" --tb=short "$tmp/test_issue_261.py" "$@"
~~~~

## Deviations

- T1 commit fab6bd1 — deviation: none — not fixed: none
- T2 commit f3d8ffa — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- T3 commit 1b3ca79 — deviation: none — not fixed: none
- T4 commit 8f5c9c3 — deviation: none — not fixed: none
- T5 commit 58c00f5 — deviation: none — not fixed: none
- T6 commit 574106d — deviation: none — not fixed: none
- T7 commit 9598490 — deviation: none — not fixed: none
