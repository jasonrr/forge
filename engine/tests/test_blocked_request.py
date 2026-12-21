"""A blocked small job asks: its coder's BLOCKED.md becomes a held question, and the human's answer reaches the pane (#436)."""

import json
import os
import time

import pytest

from muster import adhoc, core, decisions, events, progress, runs, states, status
from tests import stored
from tests.test_blocked_revision import note  # noqa: F401 - fixture
from tests.test_role_runs import coder, flush_stop, srt  # noqa: F401 - coder, srt: fixtures
from tests.test_runs import CARD, files, fire, machine, run1  # noqa: F401 - machine, run1: fixtures

NOTE = ("Doing: the parser\nStuck on: two readers disagree\n"
        "Need: pick one: A) keep both, B) drop the old, C) ask upstream\n")


def asked(machine, coder, monkeypatch):  # noqa: F811 - machine, coder: fixtures
    """The coder wrote a note and stopped, and the idle clock ran out: the request is open."""
    monkeypatch.setattr(core, "display", lambda text, prose=False: text)
    (coder["tree"] / "BLOCKED.md").write_text(NOTE)
    with_launch()
    machine["agent"] = "idle"
    runs.flush()
    idle = coder["dir"] / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - adhoc.IDLE_AFTER - 1}))
    runs.flush()
    runs.flush()


def with_launch(kind=None):
    """run.json keeps the pane under launch, as a launched run does (decisions.run_of reads it); kind: its agent's,
    none is claude's."""
    run = runs.load(CARD)
    launch = {"path": run["worktree"], "pane": run["pane"], **({"kind": kind} if kind else {})}
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": launch})


def blocked(status_=None):
    return [r for r in decisions.for_run_card(CARD, "question")
            if decisions.ask_of(r) == "blocked" and status_ in (None, r["status"])]


def answer(req, value):
    """What muster decisions answer does for one question."""
    decisions.answer_part(req["id"], 0, decisions.shape(req, 0, value), 1, lambda parts: decisions.compose(req, parts))


@pytest.fixture
def typed(monkeypatch):
    sent = []
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text, since=0: sent.append(text))
    return sent


def test_a_blocked_coder_that_stops_opens_one_held_question_with_the_whole_note(machine, coder, monkeypatch):
    asked(machine, coder, monkeypatch)
    runs.flush()  # never two
    [req] = blocked("open")
    assert states.stored(CARD)["name"] == "asking" and req["held"] and req["kind"] == "question"
    text = req["questions"][0]["text"]
    assert all(line in text for line in ("Doing: the parser", "Stuck on: two readers disagree", "A) keep both",
                                         "B) drop the old", "C) ask upstream"))
    assert [o["label"] for o in req["questions"][0]["options"]] == ["Stop the run"] and req["choices"] == [["Stop the run"]]
    assert req["id"] in [r["id"] for r in status.snapshot()["requests"]]


def test_a_typed_answer_reaches_the_pane_and_the_run_goes_back_to_work(machine, coder, typed, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    answer(req, "Take A")
    runs.flush()
    assert typed == ["Take A"] and states.stored(CARD)["name"] == "working"
    assert [r["status"] for r in blocked()] == ["done"] and decisions.wait(CARD) is None


def test_stop_archives_the_run_and_types_nothing(machine, coder, typed, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    answer(req, "Stop the run")
    runs.flush()
    assert typed == [] and states.stored(CARD)["name"] == "gone"
    assert [r["status"] for r in blocked()] == ["done"]


def test_an_answer_the_pane_cannot_take_asks_again_with_the_reason(machine, coder, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text, since=0: "Not sent: the agent's session is gone")
    answer(req, "Take A")
    runs.flush()
    runs.flush()
    [again] = blocked("open")
    assert again["id"] != req["id"] and states.stored(CARD)["name"] == "asking"
    assert again["questions"][0]["text"].startswith("**Not sent: the agent's session is gone.**")
    assert decisions.load(req["id"])["status"] == "done"


def test_a_run_that_left_asking_another_way_keeps_no_request(machine, coder, monkeypatch):
    asked(machine, coder, monkeypatch)
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # the human typed in the pane
    runs.flush()
    assert states.stored(CARD)["name"] == "working" and [r["status"] for r in blocked()] == ["stale"]


def test_a_stop_tapped_after_a_prompt_moved_the_run_still_archives_it(machine, coder, typed, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    states.write_state(CARD, name="working")  # a prompt hook moved the run; the bridge has not ended the request yet
    answer(req, "Stop the run")
    runs.flush()
    assert states.stored(CARD)["name"] == "gone" and [r["status"] for r in blocked()] == ["done"]


def test_the_typed_word_stop_is_typed_not_a_stop(machine, coder, typed, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    answer(req, "Stop")  # through shape: only the option's own label is a tap
    runs.flush()
    assert typed == ["Stop"] and states.stored(CARD)["name"] == "working"


def test_a_stop_tapped_after_the_run_finished_ends_stale_and_archives_nothing(machine, coder, typed, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    states.write_state(CARD, name="finished")
    answer(req, "Stop the run")
    runs.flush()
    assert states.stored(CARD)["name"] == "finished"
    assert [r["status"] for r in blocked()] == ["stale"] and typed == []


def test_an_answer_that_repeats_an_earlier_prompt_is_still_typed(machine, coder, monkeypatch):
    import hashlib
    asked(machine, coder, monkeypatch)
    with_launch("codex")
    monkeypatch.setattr(decisions, "_inbox_of", lambda run: None)  # the typed route, which stage 3c deletes with this test
    [req] = blocked("open")
    evidence = decisions.run_of(CARD)["evidence_dir"]
    sha = hashlib.sha256(b"ok").hexdigest()
    old = time.time() - 3600  # the human typed "ok" in this pane long before the request
    os.makedirs(evidence, exist_ok=True)
    with open(os.path.join(evidence, "prompt-seen.jsonl"), "a") as seen:
        seen.write(json.dumps({"at": old, "sha256": sha}) + "\n")
    typed_text = []
    monkeypatch.setattr(decisions.time, "sleep", lambda s: None)
    monkeypatch.setattr(decisions, "SEEN_WAIT", 0)
    monkeypatch.setattr(decisions.multiplexers, "of", lambda run: type("M", (), {
        "NAME": "fake", "agent": lambda self, pane: {"agent": "codex", "agent_status": "idle"},
        "prompt": lambda self, pane, text: typed_text.append(text)})())
    answer(req, "ok")
    runs.flush()
    assert typed_text == ["ok"]  # the old line is not evidence for this answer


def test_a_typed_answer_the_agent_saw_before_a_hook_moved_the_run_ends_sent(machine, coder, monkeypatch):
    asked(machine, coder, monkeypatch)
    [req] = blocked("open")
    states.write_state(CARD, name="working")
    events.close_wait(CARD, "prompt")
    monkeypatch.setattr(adhoc.launcher, "seen", lambda evidence, sha, since=0: True)
    answer(req, "Take A")
    runs.flush()
    [done] = blocked()
    assert done["status"] == "done" and done["outcome"] == adhoc.SENT


def test_a_kill_after_the_pane_took_the_answer_finishes_the_move_without_typing_again(machine, coder, monkeypatch):
    asked(machine, coder, monkeypatch)
    with_launch("codex")
    monkeypatch.setattr(decisions, "_inbox_of", lambda run: None)  # the typed route, which stage 3c deletes with this test
    [req] = blocked("open")
    seen = []
    monkeypatch.setattr(adhoc.launcher, "seen", lambda evidence, sha, since=0: bool(seen))  # the hook's evidence, once typed
    monkeypatch.setattr(decisions.time, "sleep", lambda s: None)
    typed_text = []
    monkeypatch.setattr(decisions.multiplexers, "of", lambda run: type("M", (), {
        "NAME": "fake", "agent": lambda self, pane: {"agent": "codex", "agent_status": "idle"},
        "prompt": lambda self, pane, text: typed_text.append(text) or seen.append(1)})())
    answer(req, "Take A")
    real, failed = adhoc.events.moved, []

    def killed_once(*a, **k):
        if not failed:
            failed.append(1)
            raise core.CommandError("killed")
        return real(*a, **k)
    monkeypatch.setattr(adhoc.events, "moved", killed_once)
    runs.flush()  # typed, the move not done
    assert typed_text == ["Take A"] and states.stored(CARD)["name"] == "asking"
    runs.flush()
    assert typed_text == ["Take A"] and states.stored(CARD)["name"] == "working"
    assert [r["status"] for r in blocked()] == ["done"]


def test_a_run_with_no_blocked_request_reads_no_decisions(machine, coder, monkeypatch):
    reads = []
    monkeypatch.setattr(adhoc, "blocked_questions", lambda *a, **k: reads.append(a) or [])
    runs.flush()
    assert reads == [] and "blocked_request" not in runs.load(CARD)


def test_the_mark_is_dropped_when_the_request_ends(machine, coder, typed, monkeypatch):
    asked(machine, coder, monkeypatch)
    assert runs.load(CARD)["blocked_request"]
    answer(blocked("open")[0], "Stop the run")
    runs.flush()
    assert "blocked_request" not in runs.load(CARD)
    reads = []
    monkeypatch.setattr(adhoc, "blocked_questions", lambda *a, **k: reads.append(a) or [])
    runs.flush()  # a gone run does no read
    assert reads == []


def test_a_sent_back_coder_that_writes_a_note_asks_the_human_and_the_answer_resumes_the_revision(note, typed, monkeypatch):
    def pane_takes(rid, run, text, since=0):  # the pane's prompt hook marks the typed words, as the real one does
        typed.append(text)
        progress.touch(CARD, "prompt")
        os.utime(progress.activity(CARD) / "prompt", (time.time() + 5,) * 2)
    monkeypatch.setattr(decisions, "type_prompt", pane_takes)
    with_launch()
    states.write_state(CARD, name="revising", since=time.time(), count=3, next=None)
    note.write_text(NOTE)
    flush_stop(monkeypatch)
    [req] = blocked("open")
    assert states.stored(CARD)["name"] == "asking" and req["held"] and not req.get("holder")
    assert "Stuck on: two readers disagree" in req["questions"][0]["text"]
    runs.flush()  # never two
    assert len(blocked()) == 1
    answer(req, "Take A")
    runs.flush()
    assert typed == ["Take A"] and states.stored(CARD)["name"] == "revising" and [r["status"] for r in blocked()] == ["done"]
    note.unlink()  # the agent goes on: its note is gone


def test_a_sent_back_coder_in_yolo_mode_still_asks_the_human(note, monkeypatch):
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "mode": "yolo"})
    states.write_state(CARD, name="revising", since=time.time(), count=3, next=None)
    note.write_text(NOTE)
    flush_stop(monkeypatch)
    [req] = blocked("open")
    assert not req.get("holder")


def revising(pipeline):
    """The sent-back coder of the note fixture, stored as revising; a finished pipeline run's coder when pipeline is true."""
    with_launch()
    if pipeline:
        core.save_json(runs.run_dir(CARD) / "run.json", {**runs.load(CARD), "pipeline": True})
    states.write_state(CARD, name="revising", since=time.time(), count=3, next=None)
    runs.drain(CARD)  # nothing is queued: conftest's look sees the revision before a test changes it


BOTH = pytest.mark.parametrize("pipeline", [False, True], ids=["small-job", "pipeline"])


@BOTH
def test_a_failed_stop_with_a_newer_prompt_opens_no_late_wait(note, machine, monkeypatch, pipeline):  # noqa: F811
    """#171: the human answered in the pane, so the old stop must not say "blocked" at the next flush."""
    revising(pipeline)
    note.write_text(NOTE)
    fire(monkeypatch, "stop")
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")
    failed = stored.break_waits(monkeypatch, 1)
    runs.drain(CARD)
    assert len(failed) == 1  # the stop did fail
    assert files(runs.run_dir(CARD), "outbox") == [] and states.stored(CARD)["name"] == "revising"
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == [] and states.stored(CARD)["name"] == "revising" and blocked("open") == []
    assert "stop: dropped, a newer prompt shows the agent works again" in runs.log_path().read_text()


@BOTH
def test_a_failed_stop_with_no_newer_prompt_is_tried_again(note, machine, monkeypatch, pipeline):  # noqa: F811
    revising(pipeline)
    note.write_text(NOTE)
    runs.enqueue(CARD, "prompt", "")  # older than the stop: no reason to drop it
    fire(monkeypatch, "stop")
    failed = stored.break_waits(monkeypatch, 1)
    runs.drain(CARD)
    assert len(failed) == 1 and stored.waits(CARD) == []
    assert [n.split("-", 1)[1] for n in files(runs.run_dir(CARD), "outbox")] == ["stop.json"]
    runs.drain(CARD)
    assert stored.waits(CARD) == ["open"] and states.stored(CARD)["name"] == "asking"
    assert files(runs.run_dir(CARD), "outbox") == []


def test_a_failed_question_with_a_newer_prompt_stays_queued(machine, run1, monkeypatch):  # noqa: F811
    runs.enqueue(CARD, "notification", "Which?")
    runs.enqueue(CARD, "prompt", "")
    stored.break_waits(monkeypatch, 9)  # fails every try
    runs.drain(CARD)
    assert [n.split("-", 1)[1] for n in files(run1, "outbox")] == ["notification.json", "prompt.json"]


# Issue #171: the note arrives while another wait is open. A run has one wait, so the question carries the note.

@pytest.fixture(params=[False, True], ids=["small-job", "pipeline"])
def behind(request, note, machine, monkeypatch):  # noqa: F811 - note, machine: fixtures
    """The open Blocked request of a sent-back coder whose stop found another wait open."""
    revising(request.param)
    events.open_wait(adhoc.as_link(runs.load(CARD)), "Muster is stuck on the merge conflicts of x.",
                     f"{CARD}:conflicts:x", "conflicts")  # as conflicts.tell opens it: no move
    other = decisions.wait(CARD)["id"]
    note.write_text(NOTE)
    flush_stop(monkeypatch)
    assert runs.pending(CARD) == [] and decisions.wait(CARD)["id"] == other and stored.waits(CARD) == ["open"]
    assert states.stored(CARD)["name"] == "asking"
    [req] = blocked("open")
    return req


def test_a_note_behind_another_wait_reaches_the_human_whole(behind):
    text = behind["questions"][0]["text"]
    assert behind["held"] and not behind.get("holder") and all(line in text for line in NOTE.splitlines())
    runs.flush()  # never two
    assert [r["id"] for r in blocked()] == [behind["id"]] and runs.load(CARD)["blocked_request"]


def test_a_typed_answer_behind_another_wait_resumes_the_revision(behind, machine, note, monkeypatch):  # noqa: F811
    sent = []

    def pane_takes(rid, run, text, since=0):  # the pane's prompt hook marks the typed words, as the real one does
        sent.append(text)
        progress.touch(CARD, "prompt")
        os.utime(progress.activity(CARD) / "prompt", (time.time() + 5,) * 2)
    monkeypatch.setattr(decisions, "type_prompt", pane_takes)
    answer(behind, "Take A")
    runs.flush()
    assert sent == ["Take A"] and states.stored(CARD)["name"] == "revising" and stored.waits(CARD) == ["done"]
    assert [(r["status"], r["outcome"]) for r in blocked()] == [("done", adhoc.SENT)]
    assert "blocked_request" not in runs.load(CARD)


def test_stop_the_run_behind_another_wait_archives_the_run(behind, machine, typed):  # noqa: F811
    answer(behind, "Stop the run")
    runs.flush()
    assert typed == [] and states.stored(CARD)["name"] == "gone"
    assert states.standing(CARD) == "gone" and stored.waits(CARD) == ["done"]
    assert [(r["status"], r["outcome"]) for r in blocked()] == [("done", adhoc.STOPPED)]


def test_a_prompt_in_the_pane_behind_another_wait_answers_the_note(behind, machine, typed, monkeypatch):  # noqa: F811
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # its hook ends the question, and saves the prompt
    runs.flush()  # not runs.drain: the flush looks at the question before it delivers the prompt
    assert states.stored(CARD)["name"] == "revising" and stored.waits(CARD) == ["done"]
    runs.flush()
    assert [r["status"] for r in blocked()] == ["stale"] and typed == [] and "blocked_request" not in runs.load(CARD)


def test_a_finished_pipelines_prompt_leaves_another_wait_open_when_no_note_asks(note, machine, monkeypatch):  # noqa: F811
    revising(True)
    events.open_wait(adhoc.as_link(runs.load(CARD)), "Muster is stuck on the merge conflicts of x.",
                     f"{CARD}:conflicts:x", "conflicts")
    states.write_state(CARD, name="asking")  # the records read asking while the wait is open
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")
    runs.drain(CARD)
    assert stored.waits(CARD) == ["open"] and states.stored(CARD)["name"] == "asking"


def test_a_question_that_was_not_saved_makes_a_prompt_close_no_other_wait(note, machine, monkeypatch):  # noqa: F811
    """The mark is set before the move that makes the request. The move fails, so the mark stays with no request."""
    revising(True)
    events.open_wait(adhoc.as_link(runs.load(CARD)), "Muster is stuck on the merge conflicts of x.",
                     f"{CARD}:conflicts:x", "conflicts")
    note.write_text(NOTE)
    fire(monkeypatch, "stop")
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")

    def fails(*a, **k):
        raise OSError("disk full")
    with monkeypatch.context() as broken:
        broken.setattr(decisions, "create", fails)
        runs.drain(CARD)
    assert runs.load(CARD)["blocked_request"] and blocked() == [] and runs.pending(CARD) == []
    assert stored.waits(CARD) == ["open"] and states.stored(CARD)["name"] == "revising"
