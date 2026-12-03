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
import muster.release as release
import muster.runs as runs
from tests.test_pipeline_design import PLAN, env  # noqa: F401 - fixture
from tests.test_pipeline_loop import advance, answer, brief, requests, run, settle, state
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, calls, clone  # noqa: F401 - fixtures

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
    assert req["questions"][0]["header"] == "Root cause" and req["choices"] == [["Fix it", "Leave it"]]
    assert CAUSE in req["questions"][0]["text"]
    assert (runs.run_dir(p["card"]) / "root-cause.md").read_text() == CAUSE
    assert p["waits"][-1]["bridged"] is True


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


def test_leave_it_completes_the_card_as_a_debugger_run_does(bug):
    p = bug
    asked(p)
    answer(p, "Leave it")
    advance(p)
    assert events.status(p["card"]) == "done" and state(p)["step"] == "left" and p["commits"] == []
    before = state(p)
    advance(p)
    assert state(p) == before


@pytest.mark.parametrize("typed", ["Leave it.", "leave it!", "  LEAVE  ", "Stop", "stop.", "Skip",
                                   "Stop the pipeline", "stop the pipeline."])
def test_a_typed_refusal_leaves_it_and_builds_nothing(bug, typed):
    p = bug
    asked(p)
    answer(p, typed)
    advance(p)
    assert state(p)["step"] == "left" and run(p)["role"] == "debugger" and p["commits"] == []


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
    pipeline.save(p["card"], s)
    advance(p)
    assert state(p)["step"] == "plan" and state(p)["sessions"][0]["role"] == "planner"
    assert len(requests(p)) == 1


def test_a_request_answered_after_a_crash_cut_its_save_is_adopted_not_asked_again(bug):
    p = bug
    asked(p)
    s = state(p)
    s["request"] = s["why"] = None  # the process died after the request was created, before the state was saved
    pipeline.save(p["card"], s)
    answer(p, "Leave it")
    advance(p)
    assert [r["status"] for r in requests(p)] == ["done"]
    assert state(p)["step"] == "left" and events.status(p["card"]) == "done"


def test_a_bug_is_refused_before_any_card(env):
    with pytest.raises(core.LaunchError, match="the bug report is empty"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None, bug="  ")
    assert not calls(env["board"], "create")
    env["plan_on_base"] = True
    with pytest.raises(core.LaunchError, match="is already on origin/"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None, bug="It crashes.")
    assert not calls(env["board"], "create")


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
    """"issue" marks the old builder's links file to events and bridge: an ad-hoc run's own must not reach them."""
    p = issue
    seen = []
    monkeypatch.setattr(events, "muster_pages", lambda directory, link, bridged: seen.append(link) or True)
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


def test_a_run_tied_to_an_issue_moves_it_in_the_project_and_never_fails_for_it(issue, monkeypatch, capsys):
    p = issue
    monkeypatch.setattr(intake, "project_status", lambda repo, number: "In Progress")
    card = design_launch(p)["card"]
    assert p["board"]["comments"][card].count("project: In Progress") == 1
    out, err = capsys.readouterr()  # stdout is the launch JSON's alone
    assert "project:" not in out and "o/r#12 project: In Progress" in err

    def boom(repo, number):
        raise core.CommandError("boom")
    monkeypatch.setattr(intake, "project_status", boom)
    card = design_launch(p, "feat/y")["card"]
    assert "project: failed: boom" in p["board"]["comments"][card]


def needed(p, card, status="ready"):
    """A "design needed" record for o/r#12 and its card."""
    record = core.intake_dir() / card / intake.NEEDED
    record.parent.mkdir(parents=True)
    core.save_json(record, {"card": card, "repo": "o/r", "issue": 12, "title": "T", "event": 1})
    p["board"]["cards"][card] = status


def test_a_finished_design_needed_record_is_not_the_open_one(issue):
    p = issue
    needed(p, "t_a", "done")
    core.save_json(runs.run_dir("t_a") / "run.json", {"card": "t_a", "repo": "o/r", "branch": "feat/old"})
    assert intake.issue_card("o/r", 12) is None
    needed(p, "t_b")
    assert design_launch(p)["card"] == "t_b"


def test_a_design_needed_card_is_not_given_a_branch_another_run_holds(issue):
    p = issue
    held = adhoc.launch_run(p["clone"]["path"], "feat/x", "Build it", None, design=str(p["design"]))["card"]
    needed(p, "t_need")
    with pytest.raises(core.LaunchError, match=f"o/r feat/x already has run {held}"):
        design_launch(p)
    assert p["board"]["cards"]["t_need"] == "ready" and not (runs.run_dir("t_need") / "run.json").exists()
    assert design_launch(p, "feat/y")["card"] == "t_need"


@pytest.mark.parametrize("status", ["ready", "done"])
def test_the_branch_of_a_design_needed_run_is_refused_before_any_card(issue, status):
    p = issue
    needed(p, "t_need")
    design_launch(p)
    p["board"]["cards"]["t_need"] = status  # keyed by no run:<repo>:<branch>, so the create would not find it
    cards = dict(p["board"]["cards"])
    with pytest.raises(core.LaunchError, match="o/r feat/x already has run t_need"):
        adhoc.launch_run(p["clone"]["path"], "feat/x", "Build it", None, design=str(p["design"]))
    assert p["board"]["cards"] == cards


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
    assert not calls(env["board"], "create")


def test_a_bug_run_with_no_deploy_keeps_its_two_choices(bug):
    p = bug
    asked(p)
    [req] = requests(p)
    assert req["choices"] == [["Fix it", "Leave it"]] and "release" not in req and "deploy" not in run(p)
    assert [o["label"] for o in req["questions"][0]["options"]] == ["Fix it", "Leave it"]


def test_a_failed_release_offers_roll_back_first(deployed, monkeypatch):
    p = deployed
    asked(p)
    [req] = requests(p)
    q = req["questions"][0]
    assert req["choices"] == [["Roll back", "Fix it", "Leave it"]]
    assert [o["label"] for o in q["options"]] == ["Roll back", "Fix it", "Leave it"]
    assert q["text"].startswith("What you need to decide: should muster fix this?\n\nThe release of o/r to production "
                               "at ccccccc is not live. The agent looking for the reason found it:")
    assert CAUSE in q["text"] and q["text"].rsplit("\n\n", 1)[1].startswith("Muster would pick Roll back: ")
    assert req["release"] == {"ask": "not-live", "repo": "o/r", "branch": "production", "sha": "c" * 40,
                              "changes": []}


def test_a_failed_release_that_cannot_roll_back_offers_two(deployed, monkeypatch):
    p = deployed
    monkeypatch.setattr(release, "can_roll_back", lambda d: False)
    asked(p)
    [req] = requests(p)
    assert req["choices"] == [["Fix it", "Leave it"]] and req["release"]["ask"] == "not-live"
    assert req["questions"][0]["text"].rsplit("\n\n", 1)[1].startswith("Muster would pick Fix it: ")


def test_roll_back_starts_the_revert_and_ends_the_run_as_leave_it_does(deployed):
    p = deployed
    asked(p)
    rid = answer(p, "Roll back")
    advance(p)
    assert p["released"] == [("roll_back", p["deploy"])]
    assert state(p)["step"] == "left" and events.status(p["card"]) == "done" and p["commits"] == []
    assert pipeline.decisions.load(rid)["outcome"] == "Rolling back"
    advance(p)
    assert p["released"] == [("roll_back", p["deploy"])]


@pytest.mark.parametrize("said, how, step", [("Fix it", "fixing", "plan"), ("Leave it", "left", "left")])
def test_fix_it_and_leave_it_tell_the_release(deployed, said, how, step):
    p = deployed
    asked(p)
    answer(p, said)
    advance(p)
    assert p["released"] == [("ended", p["deploy"], how)] and state(p)["step"] == step


@pytest.mark.parametrize("said, step", [("Roll back", "left"), ("Leave it", "left"), ("Fix it", "plan")])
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
    assert len(p["released"]) == 1 and state(p)["step"] == step and events.status(p["card"]) != "blocked"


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
    assert req["id"] != rid and req["choices"] == [["Fix it", "Leave it"]]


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
