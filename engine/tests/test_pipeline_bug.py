"""pipeline bug runs: `muster launch --bug` has a walled debugger find the root cause, the human is asked once to fix
it or leave it, and a fix is planned and built from it as for --design."""

import os
import time
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.events as events
import muster.intake as intake
import muster.pipeline as pipeline
import muster.publish as publish
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests import steps, stored
from tests.test_pipeline_design import PLAN, env  # noqa: F401 - fixture
from tests.test_pipeline_loop import advance, answer, brief, requests, run, settle, state
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

CAUSE = "Off by one in parse(), src/a.py:3."
REPRO = "python -c 'import a'"


@pytest.fixture
def bug(env):
    """A launched --bug run: its debugger is at work."""
    env["card"] = adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None,
                                   bug="It crashes on empty input.")["card"]
    return env


def scratch(p):
    out = runs.run_dir(p["card"]) / "scratch"
    out.mkdir(parents=True, exist_ok=True)
    return out


def report(p, cause=CAUSE, repro=REPRO):
    (scratch(p) / "root-cause.md").write_text(cause)
    (scratch(p) / "repro.sh").write_text(repro)


def asked(p, **kw):
    """The debugger's report read and the human asked."""
    report(p, **kw)
    settle(p)
    advance(p)
    assert state(p)["step"] == "root-cause"


def headed(p, header):
    return [r for r in requests(p) if r["questions"][0].get("header") == header]


def design_file(p):
    return Path(run(p)["worktree"]) / "docs" / "decisions" / state(p)["bug"]


def test_a_bug_launches_a_debugger(bug):
    p = bug
    s = state(p)
    assert s["step"] == "debug" and s["tasks"] == [] and s["bug"] == time.strftime("%Y-%m-%d") + "-x.md"
    assert run(p)["role"] == "debugger" and run(p)["pipeline"] is True
    assert s["sessions"][0]["role"] == "debugger"
    assert "It crashes on empty input." in brief(p) and "(debugger)" in brief(p)


def test_a_turn_that_ends_without_both_files_asks_retry_skip_stop(bug):
    p = bug
    settle(p)
    [req] = requests(p)
    assert req["questions"][0]["header"] == "Pipeline"
    assert "no root-cause.md file was written" in req["questions"][0]["text"]
    assert state(p)["step"] == "debug"
    answer(p, "Skip")
    advance(p)
    assert state(p)["step"] == "stopped"


def test_a_root_cause_opens_one_request_and_never_a_second(bug):
    p = bug
    report(p)
    settle(p)
    advance(p)
    advance(p)
    assert state(p)["step"] == "root-cause" and len(requests(p)) == 1
    [req] = requests(p)
    assert req["questions"][0]["header"] == "Root cause" and req["choices"] == [["Fix it", "Record it", "Dismiss it"]]
    assert CAUSE in req["questions"][0]["text"]
    assert (runs.run_dir(p["card"]) / "root-cause.md").read_text() == CAUSE
    assert stored.waits(p["card"]) == ["open"]


def test_a_secret_or_a_link_in_the_report_is_not_shown(bug, tmp_path):
    p = bug
    (tmp_path / "outside.md").write_text(CAUSE)
    os.symlink(tmp_path / "outside.md", scratch(p) / "root-cause.md")
    (scratch(p) / "repro.sh").write_text(REPRO)
    settle(p)
    assert len(headed(p, "Pipeline")) == 1 and not headed(p, "Root cause")
    answer(p, "Retry")
    advance(p)
    assert state(p)["step"] == "debug"
    asked(p, cause="The token ghp_" + "a" * 36 + " leaks.")
    [req] = headed(p, "Root cause")
    assert "[redacted]" in req["questions"][0]["text"] and "ghp_" not in req["questions"][0]["text"]


def test_leave_it_ends_the_run_as_a_debugger_run_does(bug):
    p = bug
    asked(p)
    answer(p, "Leave it")
    advance(p)
    assert states.stored(p["card"])["name"] == "dismissed" and state(p)["step"] is None and p["commits"] == []
    before = state(p)
    advance(p)
    assert state(p) == before


@pytest.mark.parametrize("typed", ["Leave it.", "leave it!", "  LEAVE  ", "Stop", "stop.", "Skip",
                                   "Stop the pipeline", "stop the pipeline.", "Dismiss it", "dismiss!", "DISMISS IT."])
def test_a_typed_refusal_leaves_it_and_builds_nothing(bug, monkeypatch, typed):
    monkeypatch.setattr(publish, "record_check", lambda *args: pytest.fail("dismissal must not publish"))
    p = bug
    asked(p)
    answer(p, typed)
    advance(p)
    assert state(p)["step"] is None and run(p)["role"] == "debugger" and p["commits"] == []


@pytest.mark.parametrize("typed", ["Fix it.", "fix it!", "Fix"])
def test_a_typed_fix_it_has_no_note(typed):
    assert pipeline.root_kind(typed) == "fix"


def test_fix_it_makes_the_root_cause_the_design_and_plans_it(bug):
    p = bug
    asked(p)
    answer(p, "Fix it")
    advance(p)
    s, r = state(p), run(p)
    assert s["step"] == "plan" and s["design"] == s["bug"]
    assert r["role"] == "coder" and r["design"] == "docs/decisions/" + s["bug"]
    text = design_file(p).read_text()
    assert "# Root cause: Fix the crash" in text and CAUSE in text and REPRO in text
    assert "docs/decisions/" + s["bug"] in brief(p)
    (Path(r["worktree"]) / "docs" / "plans" / s["bug"]).write_text(PLAN)
    settle(p)
    assert state(p)["step"] == "plan-review"


def test_a_typed_note_fixes_it_with_the_note_in_the_design(bug):
    p = bug
    asked(p)
    answer(p, "Keep the public API as it is")
    advance(p)
    assert design_file(p).read_text().endswith("## A note from the human\n\nKeep the public API as it is\n")


def test_a_crash_after_fix_it_was_saved_goes_on_without_asking(bug):
    p = bug
    report(p)
    settle(p)
    advance(p)
    answer(p, "Fix it")
    advance(p)
    s = state(p)
    s["step"] = "root-cause"
    s["sessions"] = []
    steps.save(p["card"], s)
    advance(p)
    assert state(p)["step"] == "plan" and state(p)["sessions"][0]["role"] == "planner"
    assert len(requests(p)) == 1


def test_a_request_answered_after_a_crash_cut_its_save_is_adopted_not_asked_again(bug):
    p = bug
    asked(p)
    s = state(p)
    s["request"] = s["why"] = None  # a crash after the request was created, before the state was saved
    steps.save(p["card"], s)
    stored.put(p["card"], "working")
    answer(p, "Leave it")
    advance(p)
    assert [r["status"] for r in requests(p)] == ["done"]
    assert state(p)["step"] is None and states.stored(p["card"])["name"] == "dismissed"


def test_a_bug_is_refused_before_any_card(env):
    with pytest.raises(core.LaunchError, match="the bug report is empty"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None, bug="  ")
    assert not env["machine"]["made"]
    env["plan_on_base"] = True
    with pytest.raises(core.LaunchError, match="is already on origin/"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None, bug="It crashes.")
    assert not env["machine"]["made"]


def test_a_long_root_cause_is_cut_to_what_the_request_shows(bug):
    p = bug
    report(p, cause="a" * 2000)
    settle(p)
    advance(p)
    kept = "a" * pipeline.ROOT_SHOWN + pipeline.ROOT_CUT
    assert (runs.run_dir(p["card"]) / "root-cause.md").read_text() == kept
    [req] = requests(p)
    assert kept in req["questions"][0]["text"]
    assert str(runs.run_dir(p["card"]) / "repro.sh") in req["questions"][0]["text"]
    answer(p, "Fix it")
    advance(p)
    assert "a" * 2000 not in design_file(p).read_text()


def test_read_bug_refuses_what_it_cannot_use(tmp_path):
    with pytest.raises(core.LaunchError, match="cannot be read"):
        adhoc.read_bug(tmp_path / "gone.md")
    (tmp_path / "blank.md").write_text(" \n")
    with pytest.raises(core.LaunchError, match="the bug report is empty"):
        adhoc.read_bug(tmp_path / "blank.md")
    (tmp_path / "big.md").write_text("x" * (pipeline.PLAN_MAX + 1))
    with pytest.raises(core.LaunchError, match="over 256 KB"):
        adhoc.read_bug(tmp_path / "big.md")
    (tmp_path / "ok.md").write_text("It crashes.")
    assert adhoc.read_bug(tmp_path / "ok.md") == "It crashes."


@pytest.mark.parametrize("branch, slug", [("fix/x", "x"), ("fix/123", "issue-123"), ("fix/a b", "a-b")])
def test_design_slug(branch, slug):
    assert adhoc.design_slug(branch) == slug


ISSUE = {"number": 12, "state": "open", "title": "Empty input crashes", "body": "Steps: run it"}


@pytest.fixture
def issue(env, monkeypatch):
    monkeypatch.setattr(intake, "issue_data", lambda repo, number: (ISSUE, []))
    return env


def design_launch(p, branch="feat/x"):
    return adhoc.launch_run(p["clone"]["path"], branch, "Build it", None, design=str(p["design"]), issue=12)


def test_a_bug_with_an_issue_quotes_it_to_the_debugger(issue):
    p = issue
    p["card"] = adhoc.launch_run(p["clone"]["path"], None, "Fix the crash", None, bug="See the issue.", issue=12)["card"]
    assert run(p)["issue"] == 12 and run(p)["branch"] == "muster/12"
    assert state(p)["bug"].endswith("-issue-12.md")
    assert pipeline.ISSUE_HEADER in brief(p) and "> Steps: run it" in brief(p)
    asked(p)
    answer(p, "Fix it")
    advance(p)
    text = design_file(p).read_text()
    assert text.startswith("# Root cause: o/r#12") and "Empty input crashes" not in text


def test_a_design_with_an_issue_is_not_given_its_text(issue):
    p = issue
    p["card"] = design_launch(p)["card"]
    assert run(p)["issue"] == 12 and pipeline.ISSUE_HEADER not in brief(p)


def test_a_run_tied_to_an_issue_pages_as_any_ad_hoc_run_does(issue, monkeypatch):
    """The run's "issue" key does not reach events and bridge: they read an "issue" as another kind of record."""
    p = issue
    seen, real = [], events.open_wait
    monkeypatch.setattr(events, "open_wait", lambda link, *a, **k: seen.append(link) or real(link, *a, **k))
    p["card"] = adhoc.launch_run(p["clone"]["path"], "fix/x", "Fix the crash", None, bug="It crashes.", issue=12)["card"]
    asked(p)
    assert seen and all("issue" not in link for link in seen)
    assert run(p)["issue"] == 12


def test_an_issue_with_a_design_needed_record_gives_its_card(issue):
    p = issue
    needed(p, "t_need")
    assert design_launch(p)["card"] == "t_need"
    with pytest.raises(core.LaunchError, match="already has run t_need"):
        design_launch(p, "feat/y")


def needed(p, card):
    """A "design needed" record for o/r#12."""
    record = core.intake_dir() / card / intake.NEEDED
    record.parent.mkdir(parents=True)
    core.save_json(record, {"card": card, "repo": "o/r", "issue": 12, "title": "T", "event": 1})


def test_a_finished_design_needed_record_is_not_the_open_one(issue):
    p = issue
    needed(p, "t_a")
    stored.make("t_a", {"card": "t_a", "repo": "o/r", "branch": "feat/old", "role": "coder"}, "gone")
    assert intake.issue_card("o/r", 12) is None
    needed(p, "t_b")
    assert design_launch(p)["card"] == "t_b"


def test_a_design_needed_card_is_not_given_a_branch_another_run_holds(issue):
    p = issue
    held = adhoc.launch_run(p["clone"]["path"], "feat/x", "Build it", None, design=str(p["design"]))["card"]
    needed(p, "t_need")
    with pytest.raises(core.LaunchError, match=f"o/r feat/x already has run {held}"):
        design_launch(p)
    assert not (runs.run_dir("t_need") / "run.json").exists()
    assert design_launch(p, "feat/y")["card"] == "t_need"


def test_a_design_needed_record_is_taken_whatever_its_old_card_says(issue):
    needed(issue, "t_need")
    stored.old_card("t_need", "archived")
    assert design_launch(issue)["card"] == "t_need"


def test_the_branch_of_a_design_needed_run_is_refused_before_the_run_s_id(issue):
    p = issue
    needed(p, "t_need")
    design_launch(p)
    with pytest.raises(core.LaunchError, match="o/r feat/x already has run t_need"):
        adhoc.launch_run(p["clone"]["path"], "feat/x", "Build it", None, design=str(p["design"]))


# -- a failed release's debugger (release.investigate, task 7) -------------------------------------------------------


@pytest.fixture
def deployed(env, monkeypatch):
    """A --bug run release.investigate launched for a failed release, with the release's side recorded."""
    calls, rolls = [], [True]  # what roll_back answers: False when the release can no longer be rolled back
    monkeypatch.setattr(release, "can_roll_back", lambda d: True)
    monkeypatch.setattr(release, "roll_back", lambda d: calls.append(("roll_back", d)) or rolls[0])
    monkeypatch.setattr(release, "ended", lambda d, how: calls.append(("ended", d, how)))
    monkeypatch.setattr(release, "unfound", lambda d, why: calls.append(("unfound", d, why)))
    env["deploy"] = {"repo": "o/r", "branch": "production", "sha": "c" * 40}
    env["card"] = adhoc.launch_run(env["clone"]["path"], "fix/not-live-ccccccc", "Not live", None,
                                   bug="A release is not live.", deploy=env["deploy"])["card"]
    assert run(env)["repo"] == "o/r" and run(env)["deploy"] == env["deploy"]
    env["released"], env["rolls"] = calls, rolls
    return env


def test_deploy_goes_with_bug(env):
    with pytest.raises(core.LaunchError, match="deploy goes with bug"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None, design=str(env["design"]),
                         deploy={"repo": "o/r", "branch": "production", "sha": "c" * 40})
    assert not env["machine"]["made"]


def test_a_bug_run_with_no_deploy_offers_three_choices(bug):
    p = bug
    asked(p)
    [req] = requests(p)
    assert req["choices"] == [["Fix it", "Record it", "Dismiss it"]] and "release" not in req and "deploy" not in run(p)
    assert [o["label"] for o in req["questions"][0]["options"]] == ["Fix it", "Record it", "Dismiss it"]


def test_a_failed_release_offers_roll_back_last(deployed, monkeypatch):
    p = deployed
    asked(p)
    [req] = requests(p)
    q = req["questions"][0]
    assert req["choices"] == [["Fix it", "Record it", "Dismiss it", "Roll back"]]
    assert [o["label"] for o in q["options"]] == ["Fix it", "Record it", "Dismiss it", "Roll back"]
    assert q["text"].startswith("What you need to decide: should muster fix this?\n\nThe release of o/r to production "
                               "at ccccccc is not live. The agent looking for the reason found it:")
    assert CAUSE in q["text"] and q["text"].rsplit("\n\n", 1)[1].startswith("Muster would pick Roll back: ")
    assert req["release"] == {"ask": "not-live", "repo": "o/r", "branch": "production", "sha": "c" * 40,
                              "changes": []}


def test_a_failed_release_that_cannot_roll_back_offers_three(deployed, monkeypatch):
    p = deployed
    monkeypatch.setattr(release, "can_roll_back", lambda d: False)
    asked(p)
    [req] = requests(p)
    assert req["choices"] == [["Fix it", "Record it", "Dismiss it"]] and req["release"]["ask"] == "not-live"
    assert req["questions"][0]["text"].rsplit("\n\n", 1)[1].startswith("Muster would pick Fix it: ")


def test_roll_back_starts_the_revert_and_ends_the_run_as_leave_it_does(deployed):
    p = deployed
    asked(p)
    rid = answer(p, "Roll back")
    advance(p)
    assert p["released"] == [("roll_back", p["deploy"])]
    assert state(p)["step"] is None and states.stored(p["card"])["name"] == "dismissed" and p["commits"] == []
    assert pipeline.decisions.load(rid)["outcome"] == "Rolling back"
    advance(p)
    assert p["released"] == [("roll_back", p["deploy"])]


@pytest.mark.parametrize("said, how, step", [("Fix it", "fixing", "plan"), ("Leave it", "left", None)])
def test_fix_it_and_leave_it_tell_the_release(deployed, said, how, step):
    p = deployed
    asked(p)
    answer(p, said)
    advance(p)
    assert p["released"] == [("ended", p["deploy"], how)] and state(p)["step"] == step


@pytest.mark.parametrize("said, step", [("Roll back", None), ("Leave it", None), ("Fix it", "plan")])
def test_a_busy_release_pass_replays_the_choice_on_the_next_flush(deployed, monkeypatch, said, step):
    p = deployed
    asked(p)
    answer(p, said)
    name = "roll_back" if said == "Roll back" else "ended"
    told = getattr(release, name)

    def busy(*args):
        raise release.Busy("a release pass is running")

    monkeypatch.setattr(release, name, busy)
    with pytest.raises(release.Busy):  # runs.flush logs it: a core.LaunchError
        advance(p)
    assert p["released"] == [] and state(p)["step"] == "root-cause"
    monkeypatch.setattr(release, name, told)
    advance(p)
    assert len(p["released"]) == 1 and state(p)["step"] == step and states.blocked(p["card"]) is None


def test_a_typed_roll_back_on_a_run_with_no_deploy_is_a_note(bug):
    p = bug
    asked(p)
    answer(p, "roll back")
    advance(p)
    assert state(p)["step"] == "plan"
    assert design_file(p).read_text().endswith("## A note from the human\n\nroll back\n")


def test_a_roll_back_that_can_no_longer_be_made_asks_again(deployed, monkeypatch):
    p = deployed
    asked(p)
    p["rolls"][0] = False
    rid = answer(p, "Roll back")
    advance(p)
    assert pipeline.decisions.load(rid)["outcome"].startswith("Not rolled back")
    assert p["released"] == [("roll_back", p["deploy"])] and state(p)["step"] == "root-cause"
    monkeypatch.setattr(release, "can_roll_back", lambda d: False)
    advance(p)
    [req] = [r for r in headed(p, "Root cause") if r["status"] == "open"]
    assert req["id"] != rid and req["choices"] == [["Fix it", "Record it", "Dismiss it"]]


@pytest.mark.parametrize("said", ["Stop", "Skip"])
def test_a_debugger_stopped_before_a_root_cause_tells_the_release(deployed, said):
    p = deployed
    settle(p)
    answer(p, said)
    advance(p)
    assert state(p)["step"] == "stopped"
    assert p["released"] == [("unfound", p["deploy"], "the debugger was stopped before it found one")]


def test_a_bug_run_with_no_deploy_stops_as_before(bug, monkeypatch):
    monkeypatch.setattr(release, "unfound", lambda d, why: pytest.fail("no release to tell"))
    p = bug
    settle(p)
    answer(p, "Stop")
    advance(p)
    assert state(p)["step"] == "stopped"


@pytest.mark.parametrize("step, value, deploy, want", [
    ("coder", "Retry", None, "retry"), ("coder", "Skip", None, "skip"), ("coder", "Stop the pipeline", None, "stop"),
    ("coder", " stop ", None, "stop"), ("coder", "Retry.", None, "note"), ("coder", "Leave it", None, "note"),
    ("root-cause", "Fix it", None, "fix"), ("root-cause", "leave.", None, "dismiss"), ("root-cause", "Skip", None, "dismiss"),
    ("root-cause", "Roll back", None, "note"), ("root-cause", "Roll back", {"repo": "o/r"}, "roll-back"),
    ("root-cause", "rollback!", {"repo": "o/r"}, "roll-back"), ("root-cause", "use the cache", None, "note")])
def test_choice_of_reads_a_tapped_label_or_typed_words(step, value, deploy, want):
    assert pipeline.choice_of({"deploy": deploy}, {"step": step}, value) == want


def test_a_tapped_option_is_its_choice_whatever_its_words(monkeypatch):
    monkeypatch.setattr(pipeline, "LABELS", {k: f"Other words: {k}" for k in pipeline.LABELS})
    assert pipeline.choice_of({}, {"step": "coder"}, "Other words: stop") == "stop"
    assert pipeline.choice_of({}, {"step": "root-cause"}, "Other words: dismiss") == "dismiss"
    assert pipeline.choice_of({}, {"step": "coder"}, "Stop the pipeline") == "stop"  # typed words are still read


def test_the_steps_record_keeps_the_choice_of_the_answer(bug):
    asked(bug)
    answer(bug, "Leave it")
    advance(bug)
    assert state(bug)["choice"] == "dismiss" and state(bug)["step"] is None


def test_debugger_stop_and_skip_explain_following_rollback_choice(deployed):
    settle(deployed)
    [req] = requests(deployed)
    options = req["questions"][0]["options"]
    for option in options:
        if option["label"] in (pipeline.LABELS["stop"], pipeline.LABELS["skip"]):
            assert "Roll back" in option["description"]


@pytest.mark.parametrize("value", ["Record it", "record!", "RECORD IT."])
def test_record_publishes_only_the_selected_check_facts(bug, monkeypatch, value):
    calls = []
    url = "https://github.com/o/r/issues/99"
    monkeypatch.setattr(publish, "record_check", lambda owner, record: calls.append((owner, record)) or url)
    states.keep(bug["card"], "issue", 99)
    asked(bug)
    req, = requests(bug)
    assert req["questions"][0]["options"][1] == {"label": "Record it", "description": "Publish engine check facts in an issue."}
    assert state(bug)["check_facts"]["received_at"] > 0
    assert state(bug)["check_facts"].get("at") is None
    rid = req["id"]
    part = pipeline.decisions.shape(req, 0, value)
    assert part[1] == ([1] if value == "Record it" else None)
    pipeline.decisions.answer_part(rid, 0, part, 1, lambda parts: pipeline.decisions.compose(req, parts))
    advance(bug)
    assert states.name_of(bug["card"]) == "recorded" and state(bug)["step"] is None
    assert pipeline.decisions.load(rid)["status"] == "done"
    owner, selected = calls[0]
    assert owner["repo"] == "o/r" and selected["issue"] == url
    assert selected["facts"] == state(bug)["check_facts"]
    advance(bug)
    assert len(calls) == 1


def legacy_question(p):
    asked(p)
    req, = requests(p)
    q = req["questions"][0]
    q["options"] = [q["options"][0], {"label": "Leave it", "description": "End here."}]
    pipeline.decisions.update(req["id"], choices=[["Fix it", "Leave it"]], questions=[q])
    return req["id"]


def test_open_legacy_question_upgrades_in_place(bug):
    rid = legacy_question(bug)
    advance(bug)
    req, = requests(bug)
    assert req["id"] == rid and req["choices"] == [["Fix it", "Record it", "Dismiss it"]]


def test_concurrent_legacy_answer_is_not_overwritten(bug, monkeypatch):
    rid = legacy_question(bug)
    transition = pipeline.decisions.transition

    def race(id_, froms, to, **fields):
        if id_ == rid and to == "open":
            answer(bug, "Leave it")
        return transition(id_, froms, to, **fields)

    monkeypatch.setattr(pipeline.decisions, "transition", race)
    advance(bug)
    advance(bug)
    req, = requests(bug)
    assert req["id"] == rid and req["status"] == "done" and req["choices"] == [["Fix it", "Leave it"]]
    assert states.name_of(bug["card"]) == "dismissed"


def test_saved_internal_leave_replays_as_dismissal(bug, monkeypatch):
    monkeypatch.setattr(publish, "record_check", lambda *args: pytest.fail("dismissal must not publish"))
    rid = legacy_question(bug)
    answer(bug, "Leave it")
    steps.save(bug["card"], {**state(bug), "decision": "Leave it", "choice": "leave"})
    advance(bug)
    assert states.name_of(bug["card"]) == "dismissed"
    assert pipeline.decisions.load(rid)["choices"] == [["Fix it", "Leave it"]]


def test_queued_answer_does_not_hide_a_record_mismatch(bug, monkeypatch):
    monkeypatch.setattr(pipeline.decisions, "human_gh_env", lambda: {})
    asked(bug)
    answer(bug, "Fix it")
    card, before = bug["card"], state(bug)
    steps.save(card, {**before, "step": "stopped"})
    try:
        now = time.time() + states.SETTLE + 1000
        assert not runs.pending(card)
        assert states.placed("asking", states.facts(states.read(card)), 1000)[1] == "differs"
        got = states.check(card, now, confirm=False)
        assert got[2] == "differs" and got[5] is None
    finally:
        steps.save(card, before)


@pytest.mark.parametrize("cancel", [None, "stop", "archive"])
def test_pending_record_replays_selected_facts_and_target(deployed, monkeypatch, cancel):
    from argparse import Namespace

    from muster import inbox, stopping

    p = deployed
    old = {**p["deploy"], "check_facts": {"check": "live check", "at": 1, "exit_code": 5}}
    states.keep(p["card"], "deploy", old)
    states.keep(p["card"], "issue", 42)
    calls = []

    def record(owner, selected):
        calls.append(selected)
        if len(calls) == 1:
            raise core.CommandError("outage")
        return "https://github.com/o/r/issues/42"

    monkeypatch.setattr(publish, "record_check", record)
    asked(p)
    assert state(p)["check_facts"]["at"] == 1
    assert state(p)["check_facts"]["received_at"] > 1
    rid = answer(p, "Record it")
    advance(p)
    assert states.name_of(p["card"]) == "asking"
    assert pipeline.decisions.load(rid)["status"] == "answered"
    pending = states.stored(p["card"])["next"]
    assert pending["to"] == "recorded"
    assert pending["args"]["record"] == calls[0]
    states.keep(p["card"], "issue", 43)
    states.keep(p["card"], "deploy", {**old, "check_facts": {"at": 99}})
    steps.save(p["card"], {**state(p), "check_facts": {"at": 100}})
    if cancel == "stop":
        stopping.request(p["card"])
        stopping.advance(p["card"])
        assert states.name_of(p["card"]) == "stopped"
    elif cancel == "archive":
        assert inbox.archive(Namespace(card=p["card"])) == 0
        assert states.name_of(p["card"]) == "gone"
    else:
        advance(p)
        assert states.name_of(p["card"]) == "recorded"
        assert calls[0] == calls[1] and calls[1]["issue"].endswith("/42")
        assert p["released"] == [("ended", p["deploy"], "left")]
    if cancel:
        assert len(calls) == 1


@pytest.mark.parametrize("cut", ["before", "after"])
def test_record_crash_replays_checked_publication(bug, monkeypatch, cut):
    published = set()
    calls = []
    def record(owner, selected):
        calls.append(selected)
        if len(calls) == 1 and cut == "before":
            raise KeyboardInterrupt()
        published.add(selected["marker"])
        if len(calls) == 1 and cut == "after":
            raise KeyboardInterrupt()
        return "https://github.com/o/r/issues/99"
    monkeypatch.setattr(publish, "record_check", record)
    asked(bug)
    answer(bug, "Record it")
    with pytest.raises(KeyboardInterrupt):
        advance(bug)
    assert states.name_of(bug["card"]) == "asking"
    advance(bug)
    assert calls[0] == calls[1] and len(published) == 1
    assert states.name_of(bug["card"]) == "recorded"


def test_legacy_record_keeps_missing_receipt_unknown(bug, monkeypatch):
    rid = legacy_question(bug)
    s = state(bug)
    del s["check_facts"]
    steps.save(bug["card"], s)
    observed = []
    monkeypatch.setattr(publish, "record_check",
                        lambda owner, record: observed.append(record["facts"]) or "https://github.com/o/r/issues/99")
    advance(bug)
    assert answer(bug, "Record it") == rid
    advance(bug)
    assert states.name_of(bug["card"]) == "recorded"
    assert observed == [dict.fromkeys(("check", "at", "received_at", "exit_code", "run_id", "link"))]


def test_invalid_returned_issue_url_leaves_record_pending(bug, monkeypatch):
    monkeypatch.setattr(publish, "open_issue", lambda *args: ("https://evil.test/o/r/issues/99", True))
    asked(bug)
    rid = answer(bug, "Record it")
    advance(bug)
    assert states.name_of(bug["card"]) == "asking"
    assert pipeline.decisions.load(rid)["status"] == "answered"
    assert states.stored(bug["card"])["next"]["error"] == "record_check: Invalid issue URL"


def test_record_publication_retry_and_recovery_status(bug, monkeypatch):
    from muster import status

    def fail(*args):
        raise core.CommandError("outage")

    monkeypatch.setattr(publish, "record_check", fail)
    asked(bug)
    rid = answer(bug, "Record it")
    advance(bug)

    def row():
        snap = status.snapshot()
        assert not any(r["id"] == rid for r in snap["requests"])
        return next(r for r in snap["runs"] if r["card"] == bug["card"])

    got = row()
    assert got["run_state"] == "asking" and got["can_stop"]
    assert got["actor"] == "engine"
    assert got["why"] == "retrying publication of engine check facts"
    assert got["text"] == "Retrying publication of engine check facts"
    assert states.check(bug["card"], time.time(), confirm=False)[1] == "engine"
    for _ in range(states.TRIES - 1):
        advance(bug)
    got = row()
    assert got["run_state"] == "asking" and got["can_stop"]
    assert got["actor"] == "human"
    assert got["why"] == "recording engine check facts failed: recover it or archive it"
    assert got["text"] == "Recording engine check facts failed: recover it or archive it"
    assert states.check(bug["card"], time.time(), confirm=False)[1] == "human"


@pytest.mark.parametrize("succeeds", [False, True])
def test_one_status_row_keeps_its_record_retry_projection(bug, monkeypatch, succeeds):
    from muster import progress, status

    calls = 0

    def record(*args):
        nonlocal calls
        calls += 1
        if succeeds and calls == states.TRIES:
            return "https://github.com/o/r/issues/99"
        raise core.CommandError("outage")

    monkeypatch.setattr(publish, "record_check", record)
    asked(bug)
    answer(bug, "Record it")
    for _ in range(states.TRIES - 1):
        advance(bug)
    real = progress.who_acts

    def interleaved(*args, **kwargs):
        actor = real(*args, **kwargs)
        if calls == states.TRIES - 1:
            advance(bug)
        return actor

    monkeypatch.setattr(progress, "who_acts", interleaved)
    row = next(r for r in status.snapshot()["runs"] if r["card"] == bug["card"])
    assert calls == states.TRIES
    assert row["actor"] == "engine" and row["run_state"] == "asking"
    assert row["why"] == "retrying publication of engine check facts"
    assert row["text"] == "Retrying publication of engine check facts"
    next_row = next(r for r in status.snapshot()["runs"] if r["card"] == bug["card"])
    assert next_row["actor"] == (None if succeeds else "human")
    assert next_row["run_state"] == ("recorded" if succeeds else "asking")


@pytest.mark.parametrize("value", ["Record it", "Fix it", "Dismiss it"])
@pytest.mark.parametrize("saved", [False, True])
def test_answer_queued_before_a_move_is_applying(bug, monkeypatch, value, saved):
    from muster import status

    asked(bug)
    rid = answer(bug, value)
    if saved:
        def crash(*args):
            raise KeyboardInterrupt()
        monkeypatch.setattr(pipeline, "act", crash)
        with pytest.raises(KeyboardInterrupt):
            advance(bug)
    assert states.stored(bug["card"])["next"] is None
    got = status.snapshot()
    assert not any(r["id"] == rid for r in got["requests"])
    row = next(r for r in got["runs"] if r["card"] == bug["card"])
    assert row["run_state"] == "asking" and row["can_stop"]
    assert row["actor"] == "engine"
    assert row["why"] == "applying the answer" and row["text"] == "Applying the answer"


@pytest.mark.parametrize("value,target", [("Fix it", "working"), ("Dismiss it", "dismissed")])
@pytest.mark.parametrize("cut", ["first effect", "commit state"])
def test_answer_completion_move_crash_status(bug, monkeypatch, value, target, cut):
    from muster import effects, status

    asked(bug)
    rid = answer(bug, value)
    with monkeypatch.context() as patch:
        def crash(*args, **kwargs):
            raise KeyboardInterrupt()
        if cut == "first effect":
            effect = "close_wait" if value == "Fix it" else "close_sessions"
            patch.setitem(effects.EFFECTS, effect, ("checked", crash))
        else:
            real = states.write_state

            def write_state(card, **fields):
                if fields.get("name") == target and "next" in fields and fields["next"] is None:
                    crash()
                return real(card, **fields)

            patch.setattr(states, "write_state", write_state)
        with pytest.raises(KeyboardInterrupt):
            advance(bug)
    whole = states.stored(bug["card"])
    journal = whole["next"]
    assert whole["name"] == "asking" and journal["to"] == target and journal["tries"] == 0
    assert (len(journal["done"]) == len(journal["effects"])) == (cut == "commit state")
    got = status.snapshot()
    assert not any(r["id"] == rid for r in got["requests"])
    row = next(r for r in got["runs"] if r["card"] == bug["card"])
    assert row["actor"] == "engine"
    assert row["why"] == "finishing the request" and row["text"] == "Finishing the request"
    assert adhoc.recover(bug["card"]) == 0
    advance(bug)
    assert states.name_of(bug["card"]) == target


@pytest.mark.parametrize("value,target", [("Fix it", "working"), ("Dismiss it", "dismissed")])
@pytest.mark.parametrize("effect", ["close_wait", "save_step"])
def test_answer_completion_move_retry_and_recovery_status(bug, monkeypatch, value, target, effect):
    from muster import effects, status

    asked(bug)
    rid = answer(bug, value)
    original = effects.EFFECTS[effect]

    def failure(*args):
        raise core.CommandError("outage")

    monkeypatch.setitem(effects.EFFECTS, effect, ("checked", failure))
    for n in range(1, states.TRIES + 1):
        advance(bug)
        journal = states.stored(bug["card"])["next"]
        assert journal["to"] == target and journal["tries"] == n
        got = status.snapshot()
        assert not any(r["id"] == rid for r in got["requests"])
        row = next(r for r in got["runs"] if r["card"] == bug["card"])
        assert row["can_stop"]
        if n < states.TRIES:
            assert row["actor"] == "engine"
            assert row["why"] == "finishing the request" and row["text"] == "Finishing the request"
        else:
            assert row["actor"] == "human"
            assert row["why"] == "could not finish the request: recover it or archive it"
            assert row["text"] == "Could not finish the request: recover it or archive it"
    monkeypatch.setitem(effects.EFFECTS, effect, original)
    assert adhoc.recover(bug["card"]) == 0
    advance(bug)
    assert states.name_of(bug["card"]) == target


@pytest.mark.parametrize("issue", [0, -1])
def test_launch_refuses_nonpositive_issue_before_starting(env, issue):
    with pytest.raises(core.LaunchError, match="positive"):
        adhoc.launch_run(env["clone"]["path"], "fix/invalid", "Fix the crash", None, bug="A bug", issue=issue)


@pytest.mark.parametrize("issue", [0, -1, "https://github.com/foreign/repo/issues/4"])
def test_root_record_with_invalid_saved_issue_finishes(bug, monkeypatch, issue):
    states.keep(bug["card"], "issue", issue)
    posts = []
    monkeypatch.setattr(publish, "open_issue", lambda owner, *args: posts.append(owner) or
                        ("https://github.com/o/r/issues/99", True))
    asked(bug)
    answer(bug, "Record it")
    advance(bug)
    assert states.name_of(bug["card"]) == "recorded"
    assert posts == [{"repo": "o/r"}]


def test_redacts_root_cause_before_display_cut(bug):
    url = "postgres://bob:ZZZZZ@db.example/x"
    report(bug, cause="useful " + "a" * (pipeline.ROOT_SHOWN - len("useful postgres://bob:") - 3) + url)
    settle(bug)
    shown = (runs.run_dir(bug["card"]) / "root-cause.md").read_text()
    assert "useful" in shown and "Z" not in shown and "Z" not in core.display(shown)
