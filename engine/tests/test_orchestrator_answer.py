"""orchestrator answers: an allowed answer is applied through the request a tap answers, anything else is handed to
the human, and the run's end closes the orchestrator and posts its answers."""

import json
import os

import pytest

import muster.decisions as decisions
import muster.orchestrator as orchestrator
import muster.pipeline as pipeline
import muster.progress as progress
import muster.runs as runs
import muster.states as states
from tests import steps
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
from tests.test_pipeline_loop import PR, advance, answer, closed, pipe, requests, run, state  # noqa: F401
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

ROOT_OPTIONS = [{"label": "Fix it", "description": "Muster plans a fix from this cause, builds it and opens a pull "
                                                  "request. You approve the cause, not the plan. To add a note for "
                                                  "the fix, type it instead of tapping."},
                {"label": "Leave it", "description": "End here. Nothing is built."},
                {"label": "Merge", "description": ""}]
SEEN = ("the answer's choice 'Fix it: Muster plans a fix from this cause, builds it and opens a pull request. "
        "You approve the\u2026' is not one of the choices")


def handed_up(p, req):
    got = decisions.load(req["id"])
    assert got["status"] == "open" and got["holder"] is None
    assert req["id"] in [r["id"] for r in decisions.open_requests()]
    assert len(p["waits"]) == 1
    return text(req)


def coders(p):
    return [r["pane"] for r in state(p)["sessions"] if r["role"] == "coder"]


def test_an_allowed_skip_is_applied_as_a_tap_is(auto):
    req = stopped(auto)
    answers(auto, 1, choice="Skip", reason="the task is done already", remembered="x")
    advance(auto)
    got = decisions.load(req["id"])
    assert got["status"] == "done" and got["outcome"] == pipeline.OUTCOMES["skip"]
    [part] = [e for e in got["audit"] if e["step"] == "part"]
    assert part["by"] == "orchestrator" and part["reason"] == "the task is done already"
    assert got["answered_by"] == "orchestrator" and got["holder"] is None
    assert state(auto)["tasks"][0]["state"] == "skipped" and state(auto)["at"] == 1
    [line] = logged(auto)
    assert line["applied"] is True and line["remembered"] == "x"
    assert state(auto)["orchestrated"] == [["coder", 0]]


def test_a_retry_with_a_note_starts_a_fresh_coder_with_it(auto):
    req = stopped(auto)
    [before] = coders(auto)
    answers(auto, 1, choice="Retry", note="use the fixture in conftest")
    advance(auto)
    assert (state(auto)["note"], pipeline.note_by(state(auto))) == ("use the fixture in conftest", "orchestrator")
    [after] = coders(auto)
    assert after != before
    assert decisions.load(req["id"])["status"] == "done"


def test_ask_hands_it_to_the_human_with_its_lines(auto):
    req = stopped(auto)
    answers(auto, 1, choice="ask", reason="it needs a login", looked="BLOCKED.md", lean="Skip")
    advance(auto)
    said = handed_up(auto, req)
    assert said.startswith("The run's orchestrator did not answer this: it handed this to you, saying: it needs a login")
    assert said.index("My pick: Skip") < said.index("Details") < said.index("What it looked at (its own words): BLOCKED.md")
    assert said.count("would pick") == 0 and "Muster would pick" not in said  # one pick: the orchestrator's


def test_a_long_lean_is_cut_at_a_word_with_an_ellipsis(tmp_path):
    f = tmp_path / "a.json"
    f.write_text(json.dumps({"choice": "ask", "lean": "word " * 200}))
    got, _ = pipeline.read_answer(f, ["Retry"])
    assert got["lean"].endswith("word…") and len(got["lean"]) <= 400
    f.write_text(json.dumps({"choice": "ask", "lean": "short"}))
    assert pipeline.read_answer(f, ["Retry"])[0]["lean"] == "short"


def test_a_choice_the_mode_does_not_allow_is_handed_up(auto, monkeypatch):
    monkeypatch.setitem(orchestrator.TABLE, ("pipeline", "stuck"), {"auto": ("Retry",)})
    req = stopped(auto)
    answers(auto, 1, choice="Skip")
    advance(auto)
    assert "which this run leaves to you" in handed_up(auto, req)
    assert decisions.handed_up(decisions.load(req["id"])) == "it chose Skip, which this run leaves to you (started at mode auto)"
    assert state(auto)["tasks"][0]["state"] == "pending"


def test_an_unusable_answer_file_is_handed_up(auto, tmp_path):
    req = stopped(auto)
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"choice": "Skip"}))
    os.symlink(good, runs.run_dir(auto["card"]) / "orchestrator" / "answer-1.json")
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"
    progress.touch(auto["card"], "stop")
    advance(auto)
    assert "its answer file cannot be used" in handed_up(auto, req)


def test_a_session_that_fails_twice_hands_it_up(auto):
    req = stopped(auto)
    auto["world"].agents.pop(orch(auto)["pane"])
    advance(auto)
    assert decisions.load(req["id"])["holder"] == "orchestrator" and auto["waits"] == []
    auto["world"].agents.pop(orch(auto)["pane"])
    advance(auto)
    assert "failed twice" in handed_up(auto, req)


def test_no_answer_by_the_deadline_hands_it_up_and_keeps_the_pane(auto):
    req = stopped(auto)
    s = state(auto)
    s["asking"]["at"] -= pipeline.ORCH_MAX + 1
    steps.save(auto["card"], s)
    advance(auto)
    assert handed_up(auto, req).startswith(
        "The run's orchestrator did not answer this: it did not answer in 10 minutes")
    assert orch(auto)["pane"] not in closed(auto)


def test_the_human_who_answers_first_wins(auto):
    req = stopped(auto)
    panes = set(auto["world"].agents)
    answer(auto, "Stop the pipeline")
    answers(auto, 1, choice="Retry")
    advance(auto)
    assert state(auto)["step"] == "stopped"
    got = decisions.load(req["id"])
    assert got["outcome"] == pipeline.OUTCOMES["stop"] and got["holder"] is None
    assert not set(auto["world"].agents) - panes
    assert logged(auto)[-1]["handed_up"] == "the human answered first"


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
    assert pipeline.applied(req, {"ask": "root-cause"}) == {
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


def test_the_run_s_end_closes_the_orchestrator_and_posts_its_answers_once(auto, monkeypatch):
    from tests.test_pipeline_loop import draft_pr

    draft_pr(auto, monkeypatch)
    s = state(auto)
    s["pr"] = PR
    steps.save(auto["card"], s)
    stopped(auto)
    pane = orch(auto)["pane"]
    answers(auto, 1, choice="Stop the pipeline")
    advance(auto)
    assert state(auto)["step"] == "stopped"
    assert pane in closed(auto) and state(auto)["orchestrator"] is None
    [(_, body)] = [c for c in auto["comments"] if c[0] == "orchestrator"]
    assert "Question 1" in body and "Stop the pipeline" in body
    advance(auto)
    assert len([c for c in auto["comments"] if c[0] == "orchestrator"]) == 1


def test_a_lost_question_is_handed_up(auto):
    req = stopped(auto)
    s = state(auto)
    s["asking"] = None
    steps.save(auto["card"], s)
    advance(auto)
    assert handed_up(auto, req).startswith(
        "The run's orchestrator did not answer this: muster lost track of the question it gave the orchestrator")


def test_a_dialog_hands_it_up_and_stop_closes_its_pane(auto):
    req = stopped(auto)
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "blocked"
    advance(auto)
    assert "its session shows a dialog" in handed_up(auto, req)
    pane = orch(auto)["pane"]
    answer(auto, "Stop the pipeline")
    advance(auto)
    assert state(auto)["step"] == "stopped" and pane in closed(auto)


def test_at_ask_the_run_ends_as_before(ask):
    stopped(ask)
    answer(ask, "Stop the pipeline")
    advance(ask)
    assert state(ask)["step"] == "stopped"
    assert not [c for c in ask["comments"] if c[0] == "orchestrator"]
    assert not (runs.run_dir(ask["card"]) / "orchestrator.jsonl").exists()


def test_the_orchestrator_s_stop_is_never_a_coder_s_turn_end(auto):
    stopped(auto)
    answer(auto, "Retry")  # the human answers first; the orchestrator is still at work
    advance(auto)
    pane = state(auto)["sessions"][-1]["pane"]
    assert state(auto)["orchestrator"] and state(auto)["sessions"][-1]["role"] == "coder"
    auto["world"].agents[pane]["agent_status"] = "idle"
    auto["world"].agents[orch(auto)["pane"]]["agent_status"] = "idle"
    progress.touch(auto["card"], "stop")  # the orchestrator's Stop hook: the same marker
    with steps.lock(auto["card"]):
        assert pipeline.turn_ended(run(auto), state(auto)) is False


def test_a_hand_up_cut_before_asking_is_cleared_still_pages_the_human(auto):
    req = stopped(auto)
    decisions.update(req["id"], holder=None)  # hand_up's first write; the stop came before state["asking"] = None
    assert state(auto)["asking"]["request"] == req["id"]
    advance(auto)
    assert len(auto["waits"]) == 1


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


def test_a_hand_up_cut_before_its_log_line_logs_the_reason_it_saved(auto, monkeypatch):
    req = stopped(auto)
    answers(auto, 1, choice="ask", reason="it needs a login", lean="Skip")
    with monkeypatch.context() as m:
        m.setattr(pipeline, "log_answer", dies)
        with pytest.raises(Died):
            advance(auto)
    saved = decisions.load(req["id"])
    first = saved["questions"][0]
    decisions.update(req["id"], questions=[{**first, "text": "the question, with no line above it"}])
    advance(auto)
    answer(auto, "Stop the pipeline")
    advance(auto)
    [line] = logged(auto)
    assert line["handed_up"] == decisions.handed_up(saved) == "it handed this to you, saying: it needs a login"
    assert not hasattr(orchestrator, "why_of")  # the reason is the field: the text is not read


def test_a_question_file_that_was_never_written_is_written_before_the_session_is_prompted(auto):
    stopped(auto)
    question = runs.run_dir(auto["card"]) / "orchestrator" / "question-1.md"
    s = state(auto)
    s["orchestrator"] = None  # muster died between saving asking and the session
    steps.save(auto["card"], s)
    question.unlink()
    advance(auto)
    assert question.is_file() and "Retry" in question.read_text()
    assert orch(auto)["role"] == "orchestrator"


def test_a_write_that_fails_once_is_retried(auto, monkeypatch):
    real, calls = pipeline.write_question, []

    def write_question(*a):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("disk full")
        return real(*a)
    monkeypatch.setattr(pipeline, "write_question", write_question)
    stopped(auto)
    assert (runs.run_dir(auto["card"]) / "orchestrator" / "question-1.md").is_file()


def test_the_orchestrator_s_skip_stop_and_retry_are_not_the_human_s(auto, monkeypatch):
    stopped(auto)
    answers(auto, 1, choice="Retry", note="use the fixture")
    advance(auto)
    note = state(auto)["note"]
    brief = pipeline.coder_brief(state(auto)["tasks"][0], None, note, pipeline.note_by(state(auto)))
    assert "## A note from the run's orchestrator" in brief and "from the human" not in brief
    assert "use the fixture" in brief

    stopped(auto)
    answers(auto, 2, choice="Skip")
    advance(auto)
    assert "skipped by the run's orchestrator" in pipeline.checklist(state(auto)["tasks"])
    assert "skipped by the human" not in pipeline.checklist(state(auto)["tasks"])


def test_the_orchestrator_s_stop_is_not_called_the_human_s(auto):
    stopped(auto)
    answers(auto, 1, choice="Stop the pipeline")
    advance(auto)
    text = states.blocked(auto["card"])["text"]
    assert "stopped by the run's orchestrator" in text and "by the human" not in text


def test_a_brief_names_who_wrote_the_note_from_note_by():
    assert "## A note from the run's orchestrator\n\nx" in pipeline.coder_brief({"text": "T"}, None, "x", "orchestrator")
    assert "## A note from the human\n\nx" in pipeline.coder_brief({"text": "T"}, None, "x", "human")
    assert "## A note from the human\n\nx" in pipeline.coder_brief({"text": "T"}, None, "x")


def test_the_card_of_a_skip_the_orchestrator_chose_names_it(auto):
    stopped(auto)
    answers(auto, 1, choice="Skip")
    advance(auto)
    assert decisions.skipper(auto["card"]) == pipeline.WHO


def test_only_musters_own_pick_paragraph_is_dropped():
    agent = "Muster would pick nothing: this is the agent's own paragraph."
    own = f"Muster would pick Retry: {pipeline.retry_because('session', again=True)}"
    said = orchestrator.lines("why", {"lean": "Skip"}, f"Stopped.\n\n{agent}\n\n{own}", own, again=True)
    assert agent in said and own not in said
    assert "look at the agent's tab first" in said
    # the advice is kept by the question's again, never by the words of the pick
    assert "look at the agent's tab first" not in orchestrator.lines("why", {"lean": "Skip"}, f"Stopped.\n\n{own}", own)
    assert own in orchestrator.lines("why", {}, f"Stopped.\n\n{own}", own)  # no other pick: muster's stays


def test_the_pick_comes_before_what_it_looked_at_with_no_body():
    said = orchestrator.lines("why", {"lean": "merge", "looked": "the diff"})
    assert said.index("My pick: merge") < said.index("Details") < said.index("What it looked at")


def test_the_cap_cuts_at_any_whitespace_and_redaction_never_cuts_silently(tmp_path):
    assert pipeline._words("one\ntwo\nthree", 10) == "one\ntwo…"
    assert pipeline._words("one\ttwo three", 9) == "one\ttwo…"
    f = tmp_path / "a.json"
    note = "see gho_" + "x" * 36 + " then do not merge"
    for note_text in ("see gho_x then do not merge", note):
        f.write_text(json.dumps({"choice": "ask", "note": note_text}))
        got = pipeline.read_answer(f, ["Retry"])[0]["note"]
        assert got.endswith("then do not merge")


def test_a_label_copied_with_backticks_or_its_description_is_that_choice(tmp_path):
    labels = [o["label"] for o in ROOT_OPTIONS]
    f = tmp_path / "a.json"

    def read(choice, choices=labels):
        f.write_text(json.dumps({"choice": choice, "reason": "r"}))
        return pipeline.read_answer(f, choices)

    old = f"Fix it: {ROOT_OPTIONS[0]['description']}"  # the line the old question file showed, copied whole
    assert read(old)[0]["choice"] == "Fix it"
    assert read(old, ["Leave it"]) == (None, SEEN)  # only a listed label is taken: the report's exact refusal
    for label in labels:
        assert read(f"`{label}`")[0]["choice"] == label  # copied from the sentence that names the labels
        assert read(f"`{label}`: what it does")[0]["choice"] == label
    assert read("`ask`")[0]["choice"] == "ask"
    for wrong in ("fix it: x", "Fix it:x", "Fix it x", "``", "`Fix it", "Fix it`", "``Fix it``", "Fix: it"):
        assert read(wrong)[0] is None, wrong  # case-sensitive, and the ": " or one whole pair of backticks
    assert read("A: B: c", ["A", "A: B"]) == (None, "the answer's choice 'A: B: c' is not one of the choices")
    assert read("A: B", ["A", "A: B"])[0]["choice"] == "A: B"  # an exact label wins over a prefix


def test_the_question_file_shows_each_label_alone_and_names_it_in_backticks(pipe, tmp_path):
    labels = [o["label"] for o in ROOT_OPTIONS]
    question = {"header": "Root cause", "text": "q", "options": ROOT_OPTIONS}
    text = pipeline.write_question(run(pipe), state(pipe), 1, question)[0].read_text()
    lines = text.splitlines()
    assert "`Fix it`, `Leave it`, `Merge`" in text  # the labels, marked, in the sentence above the list
    assert "Write the label only" in text
    f = tmp_path / "copied.json"
    for o in ROOT_OPTIONS:
        at = lines.index(f"- {o['label']}")  # the label alone on its line
        under = lines[at + 1]
        if o["description"]:
            assert under == f"  {o['description']}"
        else:
            assert not under.startswith("  ")  # an empty description adds no line
        assert f"{o['label']}: " not in text
        f.write_text(json.dumps({"choice": lines[at][2:], "reason": "r"}))  # the line copied whole, "- " dropped
        assert pipeline.read_answer(f, labels)[0]["choice"] == o["label"]
