"""pipeline loop: pipeline.advance moves one task through check, commit, review and fix rounds, and asks the human
when it is stuck."""

import json
import os
import time
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.core as core
import muster.decisions as decisions
import muster.events as events
import muster.launcher as launcher
import muster.pipeline as pipeline
import muster.publish as publish
import muster.runs as runs
import muster.sandbox as sandbox
import muster.states as states
from tests import steps, stored
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, fire, machine  # noqa: F401 - fixtures

PLAN = """# A plan

## Task 1
**Do part one**

- **Model:** haiku

Write part one.

**Verify:** `pytest -q tests/test_1.py`

## Task 2
**Do part two**

- **Model:** opus

Write part two.

**Verify:** `pytest -q tests/test_2.py`
"""
PR = "https://github.com/o/r/pull/1"


def fakes(machine, srt, monkeypatch):
    """Muster's git and gh steps recorded instead of run; installed before a launch, whose card the caller adds."""
    monkeypatch.setattr(pipeline, "lens_text", lambda run: "- correctness: attack logic")
    p = {"machine": machine, "world": machine["world"], "calls": [], "commits": [], "bodies": [], "comments": [],
         "waits": [], "staged": [], "plan_commits": [], "head": "base0", "fail": None, "refuse": 0, "discard": None, "ran": srt}

    def rec(name, result=None):
        def fake(run, *a, **kw):
            p["calls"].append(name)
            return result
        monkeypatch.setattr(publish, name, fake)
    for name in ("guard", "refuse_merged", "stage", "exclude_untracked"):
        rec(name)

    def commit(run, message=None, draft=False, pr_body=None):
        p["calls"].append("publish")
        if p["refuse"] > 0:
            p["refuse"] -= 1
            raise p.get("refusal") or core.CommandError("git push: exit 1")
        if message.startswith("plan: "):  # a --plan run's first commit, kept apart from the task commits
            p["plan_commits"].append(message)
            return
        p["commits"].append({"message": message, "draft": draft, "body": pr_body})
        p["head"] = f"sha{len(p['commits'])}"

    def plan_snapshot(run, copies, message, pr_body):
        included = [path for path in copies if not publish.ignored(run, path)]
        publish.stage_paths(run, add=included)
        if publish.staged(run) or publish.ahead(run):
            publish.publish(run, message, True, pr_body)
        return p["head"] if run["plan"] in included else None

    def discard(run):
        p["calls"].append("discard")
        if p["discard"]:
            raise core.LaunchError(p["discard"])

    def stage_paths(run, remove=(), add=()):
        p["calls"].append("stage_paths")
        p["staged"].append((list(remove), list(add)))

    monkeypatch.setattr(publish, "added", lambda run, path: False)
    monkeypatch.setattr(publish, "stage_paths", stage_paths)
    monkeypatch.setattr(publish, "staged", lambda run: True)
    monkeypatch.setattr(publish, "ignored", lambda run, path: False)
    monkeypatch.setattr(publish, "publish", commit)
    monkeypatch.setattr(publish, "plan_snapshot", plan_snapshot)
    monkeypatch.setattr(publish, "discard", discard)
    monkeypatch.setattr(publish, "head", lambda run: p["head"])
    monkeypatch.setattr(publish, "pr_url", lambda run: PR)
    monkeypatch.setattr(publish, "set_body", lambda run, text: p["bodies"].append(text))
    monkeypatch.setattr(publish, "comment", lambda run, text, marker: p["comments"].append((marker, text)))
    real_run, real_wait = sandbox.run, events.open_wait

    def check(command, cwd, contract, directory, name):
        if name == "verify" and p["fail"]:
            srt.append({"command": command, "name": name})
            # a CommandError as given carries the check's own stdout and stderr (sandbox.check, issue 364)
            raise p["fail"] if isinstance(p["fail"], core.CommandError) else core.CommandError(p["fail"])
        return real_run(command, cwd, contract, directory, name)

    def wait(*a, **kw):
        p["waits"].append(kw)
        return real_wait(*a, **kw)
    monkeypatch.setattr(sandbox, "run", check)
    monkeypatch.setattr(events, "open_wait", wait)
    return p


@pytest.fixture
def pipe(machine, clone, srt, tmp_path, monkeypatch):
    """A launched two-task pipeline run, with muster's git and gh steps recorded instead of run."""
    p = fakes(machine, srt, monkeypatch)
    clone["path"].mkdir(exist_ok=True)
    plan = clone["path"] / "plan.md"
    plan.write_text(PLAN)
    p["card"] = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan))["card"]
    return p


def state(p):
    return pipeline.load(p["card"])


def run(p):
    return runs.load(p["card"])


def agents(p, status):
    for rec in state(p)["sessions"]:
        p["world"].agents[rec["pane"]]["agent_status"] = status


def advance(p):
    pipeline.advance(run(p))


def settle(p):
    """Every session idle with a Stop hook since its prompt, then one flush's advance."""
    agents(p, "idle")
    stop_sessions(p["card"])
    advance(p)


def stop_sessions(card):
    for rec in pipeline.load(card)["sessions"]:
        directory = runs.run_dir(card)
        session = launcher.first_prompt_session(directory, rec)
        payload = {"session_id": session or rec["pane"]}
        if session is None:
            launcher.append_receipt(directory, {"sha256": rec["sha256"]}, payload, rec["prompt"]["at"])
        launcher.append_receipt(directory, {"event": "stop"}, payload, time.time())


def brief(p):
    """The newest session's prompt as muster wrote it (the pane receives it JSON-encoded)."""
    return (runs.run_dir(p["card"]) / "brief.md").read_text()


def checks(p):
    return [r for r in p["ran"] if r["name"] == "verify"]


def requests(p):
    return decisions.for_run_card(p["card"], "question")


def findings(p, *severities, extra=None):
    """extra: a dict merged into each finding ({"of": 1})."""
    findings_of(p, 0, *severities, extra=extra)


def findings_of(p, i, *severities, extra=None):
    """Session i's findings file."""
    Path(state(p)["sessions"][i]["out"]).write_text(json.dumps({"findings": [
        {"severity": s, "verdict": "real", "where": f"a.py:{i}", "summary": f"finding {s}", "scenario": "it breaks",
         **(extra or {})} for i, s in enumerate(severities)]}))


def closed(p):
    return [c[3] for c in p["machine"]["calls"] if c[:3] == ["herdr", "pane", "close"]]


def answer(p, value):
    [req] = [r for r in requests(p) if r["status"] == "open"]
    decisions.transition(req["id"], ("open",), "answered", answer={req["questions"][0]["text"]: value})
    return req["id"]


def to_review(p):
    settle(p)
    assert state(p)["step"] == "review"


def stuck(p):
    """Four failed checks of task 1: the fourth asks the human."""
    p["fail"] = "E assert 1 == 2\nFAILED tests/test_1.py"
    for _ in range(4):
        settle(p)
    assert len(requests(p)) == 1


def test_advance_reloads_run_json_under_the_lock(pipe, monkeypatch):
    stale = run(pipe)
    core.save_json(runs.run_dir(pipe["card"]) / "run.json", {**stale, "marker": "newer"})
    seen = []
    monkeypatch.setattr(pipeline, "ensure_sessions", lambda run, state: seen.append(run.get("marker")))
    pipeline.advance(stale)
    assert seen == ["newer"]


def test_retry_after_a_refused_publish_starts_no_new_session(pipe):
    pipe["refuse"] = 1
    settle(pipe)
    [req] = requests(pipe)
    assert state(pipe)["why"].startswith("publishing failed") and req["status"] == "open"
    seq = state(pipe)["seq"]  # one more per session started
    answer(pipe, "Retry")
    for _ in range(3):
        advance(pipe)
        if state(pipe)["step"] != "coder":
            break
    assert [c["message"] for c in pipe["commits"]] == ["Task 1: Do part one"]
    assert state(pipe)["step"] == "review" and state(pipe)["seq"] == seq + 1


def test_a_run_stopped_before_the_codes_gets_a_fresh_coder(pipe):
    pipe["refuse"] = 1
    settle(pipe)
    s = state(pipe)
    del s["code"]  # what an older muster saved: the sentence only, which no code reads (actions)
    steps.save(pipe["card"], s)
    seq = s["seq"]
    answer(pipe, "Retry")
    advance(pipe)
    assert state(pipe)["step"] == "coder" and state(pipe)["seq"] == seq + 1


def test_retry_after_nothing_to_publish_starts_a_fresh_coder(pipe):
    pipe["refuse"], pipe["refusal"] = 1, publish.NothingToPublish("the coder changed nothing: there is nothing to publish")
    settle(pipe)
    assert "nothing to publish" in state(pipe)["why"]
    seq = state(pipe)["seq"]
    answer(pipe, "Retry")
    advance(pipe)
    assert state(pipe)["step"] == "coder" and state(pipe)["seq"] == seq + 1  # else no agent would run again


def test_a_working_agent_is_left_alone_and_an_idle_one_waits_for_its_stop_hook(pipe, monkeypatch):
    advance(pipe)
    assert checks(pipe) == []
    agents(pipe, "idle")
    advance(pipe)
    advance(pipe)
    assert checks(pipe) == [] and state(pipe)["sessions"][0].get("idle_since") is not None
    agents(pipe, "working")  # it went on working: the idle clock starts over
    advance(pipe)
    assert state(pipe)["sessions"][0].get("idle_since") is None
    agents(pipe, "idle")
    advance(pipe)
    assert state(pipe)["sessions"][0].get("idle_since") is not None
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + adhoc.IDLE_AFTER)
    advance(pipe)
    assert len(checks(pipe)) == 1 and state(pipe)["step"] == "review"
    assert state(pipe)["sessions"][0].get("idle_since") is None  # a new step starts its own idle clock


def test_a_passing_check_commits_and_starts_the_reviewer_in_a_new_tab(pipe):
    coder = state(pipe)["sessions"][0]
    settle(pipe)
    advance(pipe)  # replay: the reviewer is working
    assert [c["message"] for c in pipe["commits"]] == ["Task 1: Do part one"]
    assert pipe["commits"][0]["draft"] is True
    assert pipe["commits"][0]["body"] == pipeline.checklist(state(pipe)["tasks"], state(pipe)["plan_link"])
    s = state(pipe)
    [reviewer] = s["sessions"]
    assert reviewer["role"] == "reviewer" and reviewer["model"] == "sonnet" and reviewer["pane"] != coder["pane"]
    assert closed(pipe) == [coder["pane"]] and s["pr"] == PR and s["tasks"][0]["base"] == "base0"
    text = brief(pipe)
    assert "git diff base0..HEAD" in text and "Write part one." in text and "Write part two." not in text
    assert len(checks(pipe)) == 1 and len(pipe["world"].submitted) == 2
    # the worktree is guarded and the pull request checked before anything runs; what the check wrote is left out
    assert pipe["calls"] == ["guard", "refuse_merged", "stage_paths", "publish",  # the plan commit comes first
                             "guard", "refuse_merged", "stage", "exclude_untracked", "publish"]


def test_a_failing_check_starts_a_new_coder_with_its_output(pipe):
    pipe["fail"] = "E assert 1 == 2\nFAILED tests/test_1.py"
    settle(pipe)
    advance(pipe)
    assert pipe["commits"] == [] and "exclude_untracked" in pipe["calls"]
    s = state(pipe)
    assert s["step"] == "coder" and s["tasks"][0]["rounds"] == 1 and s["seq"] == 2
    text = brief(pipe)
    assert "The check 'pytest -q tests/test_1.py' failed. Its output ends:\n\n> E assert 1 == 2\n> FAILED" in text
    assert "## What must be fixed before this task is done" in text


def test_a_check_that_prints_its_failures_on_stdout_gives_the_new_coder_that_output(pipe):
    """Issue 364: pytest prints its failures on stdout, and the error's own text holds only srt's header. 45 warnings
    on stderr must not push them out of the 40 lines."""
    warnings = "".join(f"DeprecationWarning {i}\n" for i in range(45))
    pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: exit 1\n",
                                     "E assert 1 == 2\nFAILED tests/test_1.py::test_x\n1 failed in 0.1s\n", warnings)
    settle(pipe)
    advance(pipe)
    text = brief(pipe)
    assert ("The check 'pytest -q tests/test_1.py' failed. Its output ends:\n\n> E assert 1 == 2\n"
            "> FAILED tests/test_1.py::test_x\n> 1 failed in 0.1s\n> DeprecationWarning 8\n") in text
    assert text.count("> DeprecationWarning ") == 37 and "srt --settings" not in text
    assert "FAILED tests/test_1.py::test_x" in (runs.run_dir(pipe["card"]) / "verify.log").read_text()


def test_a_check_that_hangs_tells_the_new_coder_it_hung(pipe):
    pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s",
                                     "collected 40 items\n....... [ 17%]\n", "")
    settle(pipe)
    advance(pipe)
    assert "Its output ends:\n\n> no answer in 300 s\n> collected 40 items\n> ....... [ 17%]" in brief(pipe)


def test_long_check_lines_do_not_push_the_failure_or_stderr_out_of_the_brief(pipe):
    """Issue 364 again: 30 long lines on stdout, then the failure, and an error on stderr. All of it must reach the
    new coder within the 4000-character cap."""
    stdout = "".join("x" * 200 + "\n" for _ in range(30)) + "FAILED tests/test_1.py::test_x\n1 failed in 0.1s\n"
    pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: exit 1\n", stdout, "Error: boom on stderr\n")
    settle(pipe)
    advance(pipe)
    quoted = "\n".join(line for line in brief(pipe).splitlines() if line.startswith("> "))
    assert len(quoted) <= 4000
    assert quoted.endswith("> FAILED tests/test_1.py::test_x\n> 1 failed in 0.1s\n> Error: boom on stderr")


@pytest.mark.parametrize("warnings", [0, 45])
def test_the_page_at_the_round_limit_shows_both_streams_of_a_long_check_output(pipe, warnings):
    """The page has less room than the brief: long build lines on stdout must not push out the error on stderr, and
    many warnings on stderr must not push out the failure on stdout."""
    stdout = "".join("x" * 200 + "\n" for _ in range(60)) + "FAILED tests/test_1.py::test_x\n"
    stderr = "".join(f"DeprecationWarning {i}\n" for i in range(warnings)) + "Error: boom on stderr\n"
    pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: exit 1\n", stdout, stderr)
    for _ in range(pipeline.MAX_ROUNDS + 1):
        settle(pipe)
        advance(pipe)
    [req] = requests(pipe)
    shown = req["questions"][0]["text"].split("What is still wrong:\n")[1].split("\n\nMuster would pick")[0]
    assert "> FAILED tests/test_1.py::test_x" in shown and "> Error: boom on stderr" in shown
    assert shown.startswith("The check 'pytest -q tests/test_1.py' failed.") and len(shown) <= 1500


def test_a_long_check_output_is_cut_to_its_last_40_lines(pipe):
    pipe["fail"] = "\n".join(f"line {i}" for i in range(60))
    settle(pipe)
    text = brief(pipe)
    assert "> line 59" in text and "> line 20" in text and "> line 19" not in text


def test_a_p2_finding_goes_back_to_a_coder(pipe):
    to_review(pipe)
    findings(pipe, "p2")
    settle(pipe)
    advance(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["tasks"][0]["rounds"] == 1 and s["sessions"][0]["role"] == "coder"
    assert "> 1. p2 real a.py:0: finding p2 Scenario: it breaks" in brief(pipe)
    settle(pipe)  # the fix passes its check: the next reviewer reads the fix, from the commit the findings were about
    assert state(pipe)["step"] == "review" and "git diff sha1..HEAD" in brief(pipe)


def test_a_p3_only_review_ticks_the_task_and_starts_the_next(pipe):
    to_review(pipe)
    findings(pipe, "p3")
    settle(pipe)
    advance(pipe)
    assert "- [x] T1 — `Do part one`" in pipe["bodies"][-1] and "- [ ] T2" in pipe["bodies"][-1]
    assert [m for m, _ in pipe["comments"]] == ["task-1-p3"]
    assert pipe["comments"][0][1].startswith("Task 1: notes from the review, not fixed")
    s = state(pipe)
    assert s["tasks"][0]["state"] == "done" and s["at"] == 1 and s["step"] == "coder"
    assert s["sessions"][0]["model"] == "opus" and run(pipe)["verify"] == "pytest -q tests/test_2.py"
    assert "Write part two." in brief(pipe)


def test_a_failed_tick_is_repeated_by_the_next_flush(pipe, monkeypatch):
    to_review(pipe)
    findings(pipe)
    monkeypatch.setattr(publish, "set_body", lambda run, text: (_ for _ in ()).throw(core.CommandError("gh: 502")))
    settle(pipe)
    assert state(pipe)["tasks"][0]["state"] == "pending" and state(pipe)["step"] == "review"
    monkeypatch.setattr(publish, "set_body", lambda run, text: pipe["bodies"].append(text))
    advance(pipe)
    assert state(pipe)["tasks"][0]["state"] == "done" and len(pipe["bodies"]) == 2  # the plan link, then the tick


def test_a_fourth_failure_asks_the_human_once(pipe):
    stuck(pipe)
    s = state(pipe)
    seq = s["seq"]
    [req] = requests(pipe)
    labels = [pipeline.LABELS[c] for c in ("retry", "skip", "stop")]
    assert req["held"] and req["status"] == "open" and req["choices"] == [labels]
    assert [o["label"] for o in req["questions"][0]["options"]] == labels
    assert decisions.ask_of(req) == "pipeline" and req["questions"][0]["header"] == decisions.HEADERS["pipeline"]
    assert "Task 1 of 2, *Do part one*" in req["questions"][0]["text"]
    assert "still failing after 3 fix rounds" in req["questions"][0]["text"]
    assert s["request"] == req["id"] and s["step"] == "coder" and len(s["sessions"]) == 1
    assert stored.waits(pipe["card"]) == ["open"]
    advance(pipe)
    settle(pipe)
    assert len(requests(pipe)) == 1 and state(pipe)["seq"] == seq


def test_a_request_left_by_an_old_crash_is_adopted(pipe):
    stuck(pipe)
    s = state(pipe)
    rid, s["request"] = s["request"], None  # a crash between the request and this save
    steps.save(pipe["card"], s)
    stored.put(pipe["card"], "working")
    advance(pipe)
    assert [r["id"] for r in requests(pipe)] == [rid] and state(pipe)["request"] == rid


def test_retry_starts_a_fresh_coder_with_the_last_feedback(pipe):
    stuck(pipe)
    rid = answer(pipe, "Retry")
    advance(pipe)
    advance(pipe)
    assert decisions.load(rid)["status"] == "done" and stored.waits(pipe["card"]) == ["done"]
    s = state(pipe)
    assert s["request"] is None and s["decision"] is None and s["tasks"][0]["rounds"] == 4 and s["seq"] == 5
    assert "FAILED tests/test_1.py" in brief(pipe)
    assert "A note from the human" not in brief(pipe)


def test_a_typed_answer_retries_with_the_note(pipe):
    stuck(pipe)
    answer(pipe, "Use the  fixture in conftest.")
    advance(pipe)
    text = brief(pipe)
    assert "FAILED tests/test_1.py" in text and "## A note from the human\n\nUse the fixture in conftest.\n" in text
    assert decisions.load(requests(pipe)[0]["id"])["outcome"] == "Retrying with your note"


def test_a_note_reaches_the_reviewer_of_the_same_task(pipe):
    stuck(pipe)
    answer(pipe, "Use the fixture.")
    advance(pipe)
    pipe["fail"] = None
    settle(pipe)
    assert state(pipe)["step"] == "review"
    assert "## A ruling from the human\n\nUse the fixture." in brief(pipe)


def test_a_plain_retry_keeps_the_note(pipe):
    stuck(pipe)
    answer(pipe, "Use the fixture.")
    advance(pipe)
    settle(pipe)
    assert len([r for r in requests(pipe) if r["status"] == "open"]) == 1
    answer(pipe, "Retry")
    advance(pipe)
    assert "## A note from the human\n\nUse the fixture." in brief(pipe)


def test_a_note_does_not_reach_the_branch_review(pipe, monkeypatch):
    monkeypatch.setattr(pipeline, "review_lenses", lambda run: None)
    s = state(pipe)
    s["tasks"][0]["state"], s["at"] = "done", 1
    steps.save(pipe["card"], s)
    stuck(pipe)
    answer(pipe, "Use the fixture.")
    advance(pipe)
    settle(pipe)
    answer(pipe, "Skip")
    advance(pipe)
    advance(pipe)
    assert state(pipe)["step"] == "branch-review" and state(pipe)["note"] is None
    assert "Use the fixture." not in brief(pipe)


@pytest.mark.parametrize("word", ["Skip", "SKIP", " skip "])
def test_skip_discards_and_starts_the_next_task(pipe, word):
    stuck(pipe)
    s = state(pipe)
    s["pr"] = PR  # opened by an earlier task
    steps.save(pipe["card"], s)
    answer(pipe, word)
    advance(pipe)
    advance(pipe)
    s = state(pipe)
    assert pipe["calls"].count("discard") == 1 and s["tasks"][0]["state"] == "skipped" and s["at"] == 1
    assert "skipped by the human" in pipe["bodies"][-1] and "Write part two." in brief(pipe)
    assert requests(pipe)[0]["outcome"] == "Skipped"


def test_a_skip_that_cannot_clean_the_tree_asks_again(pipe):
    stuck(pipe)
    first = state(pipe)["request"]
    pipe["discard"] = "the worktree's .git file was changed"
    answer(pipe, "Skip")
    advance(pipe)
    s = state(pipe)
    assert s["at"] == 0 and s["tasks"][0]["state"] == "pending" and s["request"] not in (None, first)
    text = decisions.load(s["request"])["questions"][0]["text"]
    assert "could not skip: the worktree's .git file was changed" in text


def draft_pr(p, monkeypatch):
    """Read the draft that publish.pr_url in this fixture recorded."""
    pr = {"id": "example-pr", "number": 1, "url": PR, "state": "OPEN", "isDraft": True,
          "autoMergeRequest": None, "mergeQueueEntry": None, "headRefName": "fix/x", "headRefOid": "head",
          "baseRefName": "main", "isCrossRepository": False}
    p["machine"]["prs"] = [pr]
    real = core.run

    def readback(argv, env=None, timeout=300):
        if argv[:3] == ["gh", "api", "graphql"]:
            return json.dumps({"data": {"repository": {"pullRequest": pr}}})
        return real(argv, env=env, timeout=timeout)

    monkeypatch.setattr(decisions, "human_gh_env", lambda: {})
    monkeypatch.setattr(core, "run", readback)


def test_stop_the_pipeline_blocks_and_ends_the_run(pipe, monkeypatch):
    stuck(pipe)
    draft_pr(pipe, monkeypatch)
    pane = state(pipe)["sessions"][0]["pane"]
    answer(pipe, "Stop the pipeline")
    advance(pipe)
    s = state(pipe)
    assert s["step"] == "stopped" and s["sessions"] == [] and pane in closed(pipe)
    assert states.blocked(pipe["card"])["kind"] == "needs_input"
    before = (len(pipe["machine"]["calls"]), s)
    advance(pipe)
    assert (len(pipe["machine"]["calls"]), state(pipe)) == before


def test_a_saved_decision_is_replayed_without_asking_again(pipe):
    stuck(pipe)
    rid = answer(pipe, "Retry")
    decisions.transition(rid, ("answered",), "done", outcome="Retrying")
    s = state(pipe)
    s["decision"], s["choice"] = "Retry", "retry"  # answer saves both in one write
    steps.save(pipe["card"], s)
    seq = s["seq"]
    advance(pipe)
    advance(pipe)
    assert state(pipe)["seq"] == seq + 1 and len(requests(pipe)) == 1 and state(pipe)["request"] is None


def test_a_request_staled_from_outside_lets_the_sessions_decide(pipe):
    stuck(pipe)
    rid = state(pipe)["request"]
    decisions.transition(rid, ("open",), "stale", outcome="someone typed in the pane")
    agents(pipe, "working")
    advance(pipe)
    assert state(pipe)["request"] is None and len(requests(pipe)) == 1
    assert stored.waits(pipe["card"]) == ["done"]  # its wait is closed with it
    settle(pipe)
    new = state(pipe)["request"]
    assert new and new != rid and len(requests(pipe)) == 2


def test_a_crash_before_the_reviewer_started_is_repaired(pipe):
    s = state(pipe)
    s.update(step="review", sessions=[])
    s["tasks"][0]["base"] = "base0"
    steps.save(pipe["card"], s)
    advance(pipe)
    assert state(pipe)["sessions"][0]["role"] == "reviewer" and checks(pipe) == []


def test_a_crash_after_a_skip_was_saved_moves_on(pipe):
    s = state(pipe)
    s["tasks"][0]["state"] = "skipped"
    steps.save(pipe["card"], s)
    advance(pipe)
    assert state(pipe)["at"] == 1 and "Write part two." in brief(pipe) and requests(pipe) == []


def test_a_blocked_note_stops_with_its_first_line_and_a_retry_deletes_it(pipe):
    note = Path(run(pipe)["worktree"]) / "BLOCKED.md"
    note.write_text("\nThe table   does not exist.\nMore.\n")
    settle(pipe)
    q = requests(pipe)[0]["questions"][0]["text"]
    assert "the agent writing the code stopped." in q and "The table does not exist." in q
    assert checks(pipe) == []
    answer(pipe, "Retry")
    advance(pipe)
    assert not note.exists() and state(pipe)["seq"] == 2
    assert "> the agent writing the code stopped. The table does not exist." in brief(pipe)  # why it stopped reaches the new coder


@pytest.mark.parametrize("make, why", [
    (lambda out: None, "no findings file was written"),
    (lambda out: out.write_text("x" * (pipeline.FINDINGS_MAX + 1)), "the findings file is over 64 KB"),
    (lambda out: os.symlink(out.with_name("real.json"), out), "no findings file was written"),
])
def test_unusable_findings_stop_with_the_readers_reason(pipe, make, why):
    to_review(pipe)
    out = Path(state(pipe)["sessions"][0]["out"])
    out.with_name("real.json").write_text(json.dumps({"findings": []}))
    make(out)
    settle(pipe)
    assert f"the reviewer left no usable findings: {why}" in requests(pipe)[0]["questions"][0]["text"]


@pytest.mark.parametrize("change, why", [
    ("gone", "a session ended before its step was done"),
    ("blocked", "a session shows a dialog (an expired login?): look at its tab"),
    ("auth", "a session is blocked: auth: Login reached its time limit"),
    ("shell", "a session ended before its step was done"),
])
def test_a_gone_or_stuck_agent_stops(pipe, change, why):
    pane = state(pipe)["sessions"][0]["pane"]
    if change == "gone":
        pipe["world"].agents.pop(pane)
    elif change == "shell":  # the agent exited and the pane is a bare shell
        pipe["world"].agents[pane]["agent"] = "zsh"
    else:  # a multiplexer with a reason (herdr-core's hc status kind and msg) gives it
        pipe["world"].agents[pane].update(agent_status="blocked", reason=None if change == "blocked"
                                          else "auth: Login reached its time limit")
    advance(pipe)
    assert why in requests(pipe)[0]["questions"][0]["text"]


def test_a_launch_failure_stops(pipe, monkeypatch):
    monkeypatch.setattr(pipeline, "ensure_sessions",
                        lambda run, state: (_ for _ in ()).throw(core.LaunchError("launch failed at agent")))
    advance(pipe)
    assert "a session did not start: launch failed at agent" in requests(pipe)[0]["questions"][0]["text"]


def test_the_last_tick_calls_finish_tasks_once(pipe, monkeypatch):
    finished = []

    def finish(run, state):
        finished.append(state["at"])
        pipeline.close_sessions(run, state)
        state["step"] = "branch-review"
        steps.save(run["card"], state)
    monkeypatch.setattr(pipeline, "finish_tasks", finish)
    for _ in range(2):
        to_review(pipe)
        findings(pipe)
        settle(pipe)
    advance(pipe)
    assert finished == [2] and [t["state"] for t in state(pipe)["tasks"]] == ["done", "done"]
    assert [c["message"] for c in pipe["commits"]] == ["Task 1: Do part one", "Task 2: Do part two"]


def test_finish_tasks_moves_to_the_branch_phase(pipe, monkeypatch):
    monkeypatch.setattr(pipeline, "review_lenses", lambda run: None)
    s = state(pipe)
    for t in s["tasks"]:
        t["state"] = "done"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(pipeline, "begin", lambda run, state: None)
        with launcher.launch_lock(runs.run_dir(pipe["card"])):
            pipeline.finish_tasks(run(pipe), s)
    s = state(pipe)
    assert s["step"] == "branch-review" and s["at"] == 2 and s["sessions"] == [] and len(s["lenses"]) == 3


def stuck_in_review(p):
    """Four reviews of task 1 with a p1: the fourth asks the human, with the step still at review."""
    for _ in range(4):
        to_review(p)
        findings(p, "p1")
        settle(p)
    assert len(requests(p)) == 1 and state(p)["step"] == "review" and state(p)["feedback"]


def test_retry_after_the_round_limit_in_review_starts_a_coder_with_the_findings(pipe):
    stuck_in_review(pipe)
    answer(pipe, "Retry")
    advance(pipe)
    s = state(pipe)
    assert s["step"] == "coder" and s["sessions"][0]["role"] == "coder" and s["tasks"][0]["rounds"] == 4
    assert "> 1. p1 real a.py:0: finding p1 Scenario: it breaks" in brief(pipe)


def test_retry_in_review_without_findings_restarts_the_reviewer(pipe):
    to_review(pipe)
    settle(pipe)  # no findings file
    assert state(pipe)["feedback"] is None and len(requests(pipe)) == 1
    answer(pipe, "Retry")
    advance(pipe)
    s = state(pipe)
    assert s["step"] == "review" and s["sessions"][0]["role"] == "reviewer" and s["tasks"][0]["rounds"] == 0


def test_a_page_that_failed_is_retried_while_the_request_is_open(pipe, monkeypatch):
    real = events.open_wait
    monkeypatch.setattr(events, "open_wait", lambda *a, **kw: (_ for _ in ()).throw(core.CommandError("hermes down")))
    stuck(pipe)
    assert stored.waits(pipe["card"]) == []
    monkeypatch.setattr(events, "open_wait", real)
    advance(pipe)
    advance(pipe)
    assert stored.waits(pipe["card"]) == ["open"]


def test_a_crash_before_the_answer_was_closed_closes_it_and_a_later_stop_asks_anew(pipe):
    stuck(pipe)
    rid = answer(pipe, "Retry")
    s = state(pipe)
    s["decision"], s["choice"] = "Retry", "retry"  # saved, then a crash before decisions.transition
    steps.save(pipe["card"], s)
    advance(pipe)
    assert decisions.load(rid)["status"] == "done" and decisions.load(rid)["outcome"] == "Retrying"


def test_a_stop_never_adopts_an_answered_request(pipe):
    stuck(pipe)
    rid = answer(pipe, "Skip")
    s = state(pipe)
    s["request"] = None  # an older stop's answer left behind
    steps.save(pipe["card"], s)
    stored.put(pipe["card"], "working")
    with launcher.launch_lock(runs.run_dir(pipe["card"])):
        pipeline.stop(run(pipe), state(pipe), "refused", "something else")
    new = state(pipe)["request"]
    assert new != rid and decisions.load(new)["status"] == "open"


def test_a_stop_that_blocked_the_run_then_crashed_finishes(pipe, monkeypatch):
    stuck(pipe)
    draft_pr(pipe, monkeypatch)
    answer(pipe, "Stop the pipeline")
    s = state(pipe)
    s["decision"], s["choice"] = "Stop the pipeline", "stop"
    steps.save(pipe["card"], s)
    states.block(pipe["card"], {"kind": "needs_input", "text": "stopped"})  # then a crash before step="stopped"
    advance(pipe)
    assert state(pipe)["step"] == "stopped" and state(pipe)["request"] is None
    assert "The pull request stays a draft" in states.blocked(pipe["card"])["text"]


def test_a_crash_mid_transition_never_leaves_the_next_task_in_the_old_step(pipe, monkeypatch):
    to_review(pipe)
    findings(pipe)
    real = pipeline.save

    def save(card, s):  # a crash right after a save that moved "at" but not the step
        real(card, s)
        if s["at"] == 1 and s["step"] == "review":
            raise RuntimeError("crash")
    monkeypatch.setattr(pipeline, "save", save)
    try:
        settle(pipe)
    except RuntimeError:
        pass
    monkeypatch.setattr(pipeline, "save", real)
    advance(pipe)
    s = state(pipe)
    assert s["at"] == 1 and s["step"] == "coder" and s["sessions"][0]["model"] == "opus"
    assert "Write part two." in brief(pipe)


def test_a_task_step_past_the_last_task_moves_to_the_branch_phase(pipe, monkeypatch):
    s = state(pipe)
    for t in s["tasks"]:
        t["state"] = "done"
    s.update(step="review", at=2, sessions=[])
    steps.save(pipe["card"], s)
    seen = []
    monkeypatch.setattr(pipeline, "finish_tasks", lambda run, state: seen.append(state["at"]))
    advance(pipe)
    assert seen == [2]


def test_a_prompt_event_leaves_the_pipelines_wait_alone(pipe, monkeypatch):
    stuck(pipe)  # the wait is open
    seen = []
    monkeypatch.setattr(events, "close_wait", lambda *a, **kw: seen.append(a))
    fire(monkeypatch, "prompt", card=pipe["card"])
    assert runs.pending(pipe["card"])  # a PostToolUse of another session is queued
    runs.drain(pipe["card"])
    assert runs.pending(pipe["card"]) == [] and seen == []


def test_every_new_step_starts_without_either_blocked_note_and_never_follows_a_link(pipe):
    r = run(pipe)
    coder, reviewer = (Path(pipeline.contract(r, role)["blocked"]) for role in ("coder", "reviewer"))
    target = coder.parent / "target.txt"
    target.write_text("keep")
    reviewer.parent.mkdir(parents=True, exist_ok=True)
    coder.symlink_to(target)
    reviewer.write_text("stale")
    with launcher.launch_lock(runs.run_dir(pipe["card"])):
        pipeline.goto(r, state(pipe), "coder")
    assert not coder.is_symlink() and not reviewer.exists() and target.read_text() == "keep"
    coder.symlink_to(coder.parent / "nowhere.txt")  # a dangling link is removed too
    with launcher.launch_lock(runs.run_dir(pipe["card"])):
        pipeline.goto(r, state(pipe), "coder")
    assert not coder.is_symlink()


def test_a_note_typed_for_one_task_does_not_reach_the_next_task(pipe):
    s = state(pipe)
    s["note"], s["tasks"][0]["state"] = "typed for task one", "skipped"
    steps.save(pipe["card"], s)
    advance(pipe)
    assert state(pipe)["at"] == 1 and state(pipe)["note"] is None and "typed for task one" not in brief(pipe)


def test_a_tick_on_a_pull_request_closed_by_hand_asks_the_human(pipe, monkeypatch):
    def gone(run, text):
        raise core.LaunchError("the run has no open pull request")
    to_review(pipe)
    monkeypatch.setattr(publish, "set_body", gone)  # closed after the plan commit linked the checklist
    findings(pipe)
    settle(pipe)
    [req] = requests(pipe)
    assert "the run has no open pull request" in req["questions"][0]["text"]
    assert state(pipe)["tasks"][0]["state"] == "pending"


def test_a_tick_that_gh_briefly_refuses_is_repeated(pipe, monkeypatch):
    def flaky(run, text):
        raise core.CommandError("gh pr view: exit 1")
    to_review(pipe)
    monkeypatch.setattr(publish, "set_body", flaky)
    findings(pipe)
    settle(pipe)
    assert requests(pipe) == [] and state(pipe)["tasks"][0]["state"] == "pending"


def test_a_plan_link_that_gh_briefly_refuses_waits_for_the_tick(pipe, monkeypatch):
    def flaky(run, text):
        raise core.CommandError("gh pr view: exit 1")
    monkeypatch.setattr(publish, "set_body", flaky)  # only the plan link: the plan commit is already pushed
    to_review(pipe)  # the finished coder is still judged
    assert requests(pipe) == [] and state(pipe)["plan_committed"] is True
    assert [c["message"] for c in pipe["commits"]] == ["Task 1: Do part one"]
    monkeypatch.setattr(publish, "set_body", lambda run, text: pipe["bodies"].append(text))
    findings(pipe)
    settle(pipe)
    assert f"({state(pipe)['plan_link']}#task-1)" in pipe["bodies"][-1]


def test_the_skip_option_says_what_happens_to_the_uncommitted_changes(pipe):
    stuck(pipe)
    options = requests(pipe)[0]["questions"][0]["options"]
    assert options[1]["description"] == pipeline.SKIPS["skip-task"][1]


def test_each_review_round_keeps_its_findings_in_the_run_folder(pipe):
    to_review(pipe)
    findings(pipe, "p2")
    settle(pipe)  # the reviewer's p2 sends the task back to a coder
    settle(pipe)  # the fix passes its check
    findings(pipe, "p3")
    settle(pipe)
    kept = [json.loads(line) for line in (runs.run_dir(pipe["card"]) / "findings.jsonl").read_text().splitlines()]
    assert [(k["step"], k["task"], [f["severity"] for f in k["findings"]]) for k in kept] == [
        ("review", 1, ["p2"]), ("review", 1, ["p3"])]


def test_round_findings_stops_or_keeps_and_returns_the_findings(pipe, monkeypatch):
    to_review(pipe)
    s, stops = state(pipe), []
    monkeypatch.setattr(pipeline, "stop", lambda run, state, code, detail="": stops.append((code, detail)))
    assert pipeline.round_findings(run(pipe), s, who="re-reviewer") is None  # no findings file yet
    assert stops == [("findings", "the re-reviewer left no usable findings: no findings file was written")]
    kept = runs.run_dir(pipe["card"]) / "findings.jsonl"
    assert not kept.exists()
    findings(pipe, "p3")
    assert [f["summary"] for f in pipeline.round_findings(run(pipe), s)] == ["finding p3"]
    lensed = pipeline.round_findings(run(pipe), s, [["simplicity", ""]])
    assert [(f["summary"], pipeline.lens_of(f)) for f in lensed] == [("[simplicity] finding p3", "simplicity")]
    assert [(k["step"], k["task"]) for k in map(json.loads, kept.read_text().splitlines())] == [("review", 1)] * 2
    note = Path(pipeline.contract(run(pipe), "reviewer")["blocked"])
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("no network here\n")
    assert pipeline.round_findings(run(pipe), s) is None
    assert stops[-1][0] == "reviewer-blocked"
    assert len(kept.read_text().splitlines()) == 2  # a blocked reviewer's findings are not kept


NOTE_P2 = {"severity": "p2", "verdict": "real", "where": "a.py:1", "summary": "an old note", "scenario": "it breaks"}


def test_a_coder_of_a_task_gets_its_p2_notes_and_not_its_p3_notes(pipe):
    to_review(pipe)
    findings(pipe, "p1")
    settle(pipe)
    for held, heading in (([NOTE_P2], True), ([{**NOTE_P2, "severity": "p3"}], False)):
        s = state(pipe)
        s.update(step="coder", sessions=[])
        s["tasks"][0]["p3"] = held
        steps.save(pipe["card"], s)
        advance(pipe)
        assert ("## Notes from earlier reviews" in brief(pipe)) is heading
        assert (pipeline.quoted(held) in brief(pipe)) is heading


@pytest.mark.parametrize("count, said", [(25, "(5 more are in the pull request's comments.)"), (20, None)])
def test_carried_quotes_at_most_twenty_findings(count, said):
    found = [{"severity": "p2", "summary": f"finding {n}", "where": "a:1", "scenario": "s"} for n in range(count)]
    text = pipeline._carried("Notes", "Rule.", found)
    assert text.count("> ") == 20 and "finding 19" in text and "finding 20" not in text
    assert (said in text) if said else "more are in" not in text


def test_carried_quotes_the_most_severe_first():
    found = [{"severity": "p3" if n < 20 else "p2", "summary": f"finding {n}", "where": "a:1", "scenario": "s"}
             for n in range(25)]
    text = pipeline._carried("Notes", "Rule.", found)
    assert all(f"finding {n}" in text for n in range(20, 25)) and "finding 19" not in text


def test_task_commit_redacts_title_before_cut(pipe):
    s = state(pipe)
    s["tasks"][0]["title"] = "useful " + "a" * (72 - len("Task 1: useful postgres://bob:") - 3) + "postgres://bob:ZZZZZ@db.example/x"
    with launcher.launch_lock(runs.run_dir(pipe["card"])):
        pipeline.save(pipe["card"], s)
    settle(pipe)
    shown = pipe["commits"][0]["message"]
    assert "useful" in shown and "Z" not in shown and "Z" not in core.display(shown)
