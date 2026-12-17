"""pipeline bug runs: `muster launch --bug` has a walled debugger find the root cause, the human is asked once to fix
it, record it or dismiss it, and a fix is planned and built from it as for --design."""

import os
import time
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.events as events
import muster.intake as intake
import muster.launcher as launcher
import muster.pipeline as pipeline
import muster.publish as publish
import muster.release as release
import muster.runs as runs
import muster.states as states
from tests import steps, stored
from tests.test_pipeline_design import PLAN, env  # noqa: F401 - fixture
from tests.test_pipeline_loop import advance, answer, brief, requests, run, settle, state
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures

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


@pytest.mark.parametrize("choice", ["Dismiss it", "Leave it"])
def test_dismiss_ends_the_run_as_a_debugger_run_does(bug, choice, monkeypatch):
    def unexpected(*args):
        pytest.fail("Dismiss published evidence")
    monkeypatch.setattr(publish, "issue_comment", unexpected)
    monkeypatch.setattr(publish, "open_issue", unexpected)
    p = bug
    asked(p)
    answer(p, choice)
    advance(p)
    assert states.stored(p["card"])["name"] == "dismissed" and state(p)["step"] is None and p["commits"] == []
    before = state(p)
    advance(p)
    assert state(p) == before


@pytest.mark.parametrize("fixture, issue", [("bug", 42), ("deployed", None)])
def test_record_publishes_saved_evidence(request, fixture, issue, monkeypatch):
    p = request.getfixturevalue(fixture)
    with launcher.launch_lock(runs.run_dir(p["card"])):
        runs.patch(p["card"], issue=issue)
    asked(p, repro="echo ~~~~~")
    calls = []
    monkeypatch.setattr(publish, "issue_comment", lambda r, u, t, m: calls.append((u, t, m)))
    monkeypatch.setattr(publish, "open_issue",
                        lambda r, title, t, m, since: (calls.append((title, t, m)) or "https://issue", True))
    answer(p, "Record it")
    advance(p)
    [(target, text, marker)] = calls
    assert target == ("42" if issue else "Root cause: Not live")
    assert CAUSE in text and "~~~~~~sh\necho ~~~~~\n~~~~~~" in text and "read it before running it" in text
    assert marker == f"root-cause-{p['card']}"
    assert states.stored(p["card"])["name"] == "recorded" and state(p)["step"] is None
    assert run(p)["issue"] == issue
    if fixture == "deployed":
        assert p["released"] == [("ended", p["deploy"], "recorded")]


@pytest.mark.parametrize("name", ["root-cause.md", "repro.sh"])
def test_record_waits_for_saved_evidence(bug, name, monkeypatch):
    asked(bug)
    [req] = headed(bug, "Root cause")
    source = runs.run_dir(bug["card"]) / name
    saved = source.read_text()
    source.unlink()
    calls = []
    monkeypatch.setattr(publish, "open_issue", lambda *a: (calls.append(a) or "https://issue", True))
    sessions = state(bug)["sessions"]
    answer(bug, "Record it")
    advance(bug)
    assert not calls and decisions.load(req["id"])["status"] == "answered"
    assert state(bug)["sessions"] == sessions
    assert states.stored(bug["card"])["name"] == "asking"
    assert any(name in row["text"] for row in run(bug)["problems"])
    source.write_text(saved)
    advance(bug)
    assert len(calls) == 1 and states.stored(bug["card"])["name"] == "recorded"
    assert not any(row.get("what") == "root cause evidence" for row in run(bug)["problems"])


@pytest.mark.parametrize("matching_body", [True, False])
def test_record_replays_the_publication_snapshot(bug, monkeypatch, matching_body):
    asked(bug)
    [req] = headed(bug, "Root cause")
    attempts, creates, comments = [], [], []
    url = "https://github.com/o/r/issues/42"
    real_run = core.run

    def command(words, **kw):
        if words[:3] == ["gh", "issue", "create"]:
            creates.append(words[words.index("--body") + 1])
            raise core.CommandError("lost the answer after creating the issue")
        return real_run(words, **kw)

    def find(r, marker, since):
        attempts.append((r, marker, since))
        if creates:
            return url, creates[0] if matching_body else f"An earlier body.\n\n{marker}"
        return None

    monkeypatch.setattr(core, "run", command)
    monkeypatch.setattr(publish, "find_issue", find)
    monkeypatch.setattr(publish, "issue_comment", lambda *a: comments.append(a))
    answer(bug, "Record it")
    advance(bug)
    assert decisions.load(req["id"])["status"] == "answered"
    pending = states.stored(bug["card"])["next"]
    assert pending["to"] == "recorded"
    snapshot = pending["args"]["record"]
    (runs.run_dir(bug["card"]) / "repro.sh").write_text("changed")
    advance(bug)
    assert attempts[0] == attempts[1]
    assert creates == [f"{snapshot['text']}\n\n{publish.issue_line(snapshot['marker'])}"]
    assert comments == ([] if matching_body else [({"repo": snapshot["repo"]}, url,
                                                  snapshot["text"], snapshot["marker"])])
    assert decisions.load(req["id"])["status"] == "done"


@pytest.mark.parametrize("typed", ["Leave it.", "leave it!", "  LEAVE  ", "Stop", "stop.", "Skip",
                                   "Stop the pipeline", "stop the pipeline."])
def test_a_typed_refusal_leaves_it_and_builds_nothing(bug, typed):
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
    assert not env["board"]["made"]
    env["plan_on_base"] = True
    with pytest.raises(core.LaunchError, match="is already on origin/"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Fix the crash", None, bug="It crashes.")
    assert not env["board"]["made"]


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
    assert not env["board"]["made"]


def test_a_bug_run_with_no_deploy_offers_root_choices(bug):
    p = bug
    asked(p)
    [req] = requests(p)
    assert req["choices"] == [["Fix it", "Record it", "Dismiss it"]] and "release" not in req and "deploy" not in run(p)
    assert [o["label"] for o in req["questions"][0]["options"]] == ["Fix it", "Record it", "Dismiss it"]


def test_a_failed_release_offers_roll_back_first(deployed, monkeypatch):
    p = deployed
    asked(p)
    [req] = requests(p)
    q = req["questions"][0]
    assert req["choices"] == [["Roll back", "Fix it", "Record it", "Dismiss it"]]
    assert [o["label"] for o in q["options"]] == ["Roll back", "Fix it", "Record it", "Dismiss it"]
    assert ("The release of o/r to production at ccccccc is not live. The agent looking for the reason found it:"
            in q["text"])
    assert CAUSE in q["text"] and q["text"].rsplit("\n\n", 1)[1].startswith("Muster would pick Roll back: ")
    assert req["release"] == {"ask": "not-live", "repo": "o/r", "branch": "production", "sha": "c" * 40,
                              "changes": []}


def test_a_failed_release_that_cannot_roll_back_offers_root_choices(deployed, monkeypatch):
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


@pytest.mark.parametrize("said, how, step", [("Fix it", "fixing", "plan"), ("Dismiss it", "dismissed", None)])
def test_fix_and_dismiss_tell_the_release(deployed, said, how, step):
    p = deployed
    asked(p)
    answer(p, said)
    advance(p)
    assert p["released"] == [("ended", p["deploy"], how)] and state(p)["step"] == step


@pytest.mark.parametrize("said, step", [("Roll back", None), ("Dismiss it", None), ("Fix it", "plan")])
def test_a_busy_release_pass_replays_the_choice_on_the_next_flush(deployed, monkeypatch, said, step):
    p = deployed
    asked(p)
    answer(p, said)
    name = "roll_back" if said == "Roll back" else "ended"
    told = getattr(release, name)

    def busy(*args):
        raise release.Busy("a release pass is running")

    monkeypatch.setattr(release, name, busy)
    if said == "Dismiss it":
        advance(p)
        assert states.stored(p["card"])["next"]["to"] == "dismissed"
    else:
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


def test_record_publishes_a_large_script_in_full(bug, monkeypatch):
    script = ("# " + "~" * 120 + "\necho ok\n") * 489
    asked(bug, repro=script)
    saved = (runs.run_dir(bug["card"]) / "repro.sh").read_text()
    bodies = []

    def post(r, title_or_url, text, marker, *since):
        assert len(text.encode()) < 64_000
        bodies.append((text, marker))
        return "https://issue", True

    monkeypatch.setattr(publish, "open_issue", post)
    monkeypatch.setattr(publish, "issue_comment", post)
    answer(bug, "Record it")
    advance(bug)
    assert states.stored(bug["card"])["name"] == "recorded"
    assert len(bodies) > 1 and len({m for _, m in bodies}) == len(bodies)
    chunks = []
    for body, _ in bodies:
        fenced, fence = body.rsplit("\n", 1)
        chunks.append(fenced.split(f"\n{fence}sh\n", 1)[1] + "\n")
    assert "".join(chunks) == saved


def test_debugger_stop_and_skip_explain_following_rollback_choice(deployed):
    settle(deployed)
    [req] = requests(deployed)
    options = req["questions"][0]["options"]
    for option in options:
        if option["label"] in (pipeline.LABELS["stop"], pipeline.LABELS["skip"]):
            assert "Roll back" in option["description"]
