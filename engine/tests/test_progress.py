import json
import os
import time

import pytest

from muster import config, decisions, launcher, progress, release, states

NOW = 1_800_000_000.0
L = "t_run1"


def hm(t):
    return time.strftime("%H:%M", time.localtime(t))


def at(kind, t, text=None):
    progress.activity(L).mkdir(parents=True, exist_ok=True)
    path = progress.activity(L) / kind
    path.write_text(text or "")
    os.utime(path, (t, t))


def launched(t=NOW - 3600, sha="abc"):
    directory = config.data_dir() / "intake" / L
    directory.mkdir(parents=True, exist_ok=True)
    at("launched", t, json.dumps({"dir": str(directory), "sha256": sha}))
    return directory


def received(directory, t, sha="abc"):
    with open(directory / "prompt-seen.jsonl", "a") as out:
        out.write(json.dumps({"sha256": sha, "at": int(t), "session": "s"}) + "\n")


def state(waits=(), ref=None, archived=False, now=NOW):
    return progress.state(L, now, list(waits), ref, archived)


def test_launch_without_confirmed_receipt_says_so():
    launched(NOW - 120)
    key, text, final = state()
    assert key == "launched" and not final
    assert text == f"Dispatched {hm(NOW - 120)} · waiting for the agent to start"


def test_a_verified_review_outranks_a_missing_receipt():
    directory = launched()
    received(directory, NOW - 60, sha="other")  # no matching receipt record
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert state() == (f"review:{NOW - 600}", "🔍 Coordinator is reviewing PR #9 · nothing to decide yet", False)


def test_a_turn_end_outranks_a_missing_receipt():
    launched()
    at("stop", NOW - 300)
    key, text, _ = state()
    assert key == "turn" and "Started" not in text  # no receipt time is made up


def test_a_prompt_that_is_not_the_brief_confirms_nothing():
    directory = launched()
    received(directory, NOW - 60, sha="other")
    at("prompt", NOW - 60)
    assert state()[0] == "launched"


def test_confirmed_receipt_without_a_tool_is_not_called_tool_activity():
    directory = launched()
    received(directory, NOW - 120)
    at("prompt", NOW - 120)
    key, text, _ = state()
    assert key == "received"
    assert text == f"Started {hm(NOW - 120)} · no tool activity yet"


def test_a_later_prompt_does_not_move_the_receipt_time():
    directory = launched()
    received(directory, NOW - 600)
    received(directory, NOW - 60, sha="later")
    at("prompt", NOW - 60)
    at("tool", NOW - 30)
    at("tool", NOW - 30 * 60)
    assert state()[1] == f"Quiet 30 min · last tool {hm(NOW - 1800)} · long tools can be quiet"
    (progress.activity(L) / "tool").unlink()
    assert state(now=NOW - 30)[1].startswith(f"Started {hm(NOW - 600)} · ")


def test_working_shows_the_last_tool_time_and_its_age():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 180)
    key, text, _ = state()
    assert key == "working"
    assert text == f"Working · last activity 3 min ago ({hm(NOW - 180)})"


def test_a_long_running_build_with_fresh_activity_is_still_working():
    directory = launched(NOW - 7200)
    received(directory, NOW - 7200)
    at("tool", NOW - 60)
    assert state()[0] == "working"


def test_silence_is_unknown_never_a_failure():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 20 * 60)
    key, text, final = state()
    assert key == "quiet" and not final and "stalled" not in text
    assert text == f"Quiet 20 min · last tool {hm(NOW - 1200)} · long tools can be quiet"


def test_no_tool_for_long_after_receipt_is_quiet_too():
    directory = launched()
    received(directory, NOW - 20 * 60)
    key, text, _ = state()
    assert key == "quiet" and text == f"Quiet 20 min · started {hm(NOW - 1200)}, no tool activity yet · long tools can be quiet"


def test_an_open_question_stays_waiting_whatever_tool_finishes():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 10)  # a parallel subagent's tool, newer than the question
    key, text, _ = state(waits=[(NOW - 300, "question"), (NOW - 100, "question"), (NOW - 50, "permission")])
    assert key == f"waiting:3:{NOW - 300}"
    assert text == f"🟡 Your decision: 2 questions, permission · since {hm(NOW - 300)}"


def test_once_the_request_ends_the_message_shows_activity_again():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 10)
    assert state(waits=[])[0] == "working"


def test_review_ready_until_a_send_back_arrives():
    directory = launched()
    received(directory, NOW - 3000)
    at("prompt", NOW - 900)
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    at("tool", NOW - 590)  # the done command's own PostToolUse
    at("stop", NOW - 580)
    key, text, _ = state()
    assert key == f"review:{NOW - 600}"
    assert text == "🔍 Coordinator is reviewing PR #9 · nothing to decide yet"
    at("prompt", NOW - 60)  # the send-back
    at("tool", NOW - 30)
    assert state()[0] == "working"


def test_an_empty_review_file_still_reads():
    directory = launched()
    received(directory, NOW - 3000)
    at("review", NOW - 600)
    assert state()[1] == "🔍 Coordinator is reviewing the pull request · nothing to decide yet"


def test_a_turn_end_with_nothing_open_says_the_agent_waits_at_its_prompt():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 400)
    at("stop", NOW - 300)
    assert state() == ("turn", f"Turn ended {hm(NOW - 300)} · the agent is waiting at its prompt, no question open",
                       False)


def test_session_end():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 400)
    at("end", NOW - 300)
    assert state() == ("ended", f"Session ended {hm(NOW - 300)} · the agent is not running", False)


def test_finished_only_once_the_work_resolved():
    launched()
    assert state(ref={"state": "closed", "closed_by": "human"})[0] == "launched"  # a human's close is not finished
    assert state(ref={"state": "closing", "resolved_at": 5}) == ("finished", "✅ Finished · the pull request merged", True)
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert state(ref={"state": "closing", "resolved_at": 5})[1] == "✅ Finished · PR #9 merged"


def test_a_run_with_no_topic_reads_finished_once_cleanup_recorded_the_merge():
    """#501: with topics off a run has no conversation file; cleanup records the merge in its activity folder."""
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert progress.resolved_at(L) is None and state()[0] != "finished"
    progress.mark_resolved(L, 5)
    assert progress.resolved_at(L) == 5
    assert state() == ("finished", "✅ Finished · PR #9 merged", True)
    assert progress.resolved_at(L, {"state": "closing", "resolved_at": 7}) == 7  # a topic's own time wins


def test_the_resolved_record_makes_a_missing_activity_folder():
    assert not progress.activity(L).is_dir()
    progress.mark_resolved(L, 5)
    assert progress.resolved_at(L) == 5


def test_the_reviewed_pull_request_is_read_from_the_review_record():
    assert progress.reviewed_pr(L) is None
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert progress.reviewed_pr(L) == 9
    at("review", NOW - 60, "")
    assert progress.reviewed_pr(L) is None


def test_a_resolved_runs_final_line_is_history_and_points_at_its_activate_card():
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    resolved = {"state": "closing", "resolved_at": 5}
    lines = {}
    for activation in ("steps t_act1", "unknown t_act1", "none"):
        at("activation", NOW - 60, activation)
        lines[activation] = state(ref=resolved)
        assert lines[activation][0] == "finished" and lines[activation][2] is True
    assert lines["steps t_act1"][1] == ("✅ PR #9 merged · activation not verified at merge; current state on its "
                                       "Activate card")
    assert lines["unknown t_act1"][1] == "✅ PR #9 merged · activation unknown; current state on its Activate card"
    assert lines["none"][1] == "✅ Finished · PR #9 merged · nothing to activate"
    for line in (lines["steps t_act1"][1], lines["unknown t_act1"][1]):  # true after a verified completion too
        assert "not active" not in line and "Finished" not in line


def test_a_run_resolved_before_activation_handoffs_keeps_its_line():
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert state(ref={"state": "closing", "resolved_at": 5})[1] == "✅ Finished · PR #9 merged"


def test_archived_is_final():
    launched()
    assert state(archived=True) == ("archived", "Archived", True)
    assert state(ref={"state": "deleted"}) == ("archived", "Archived", True)
    assert state(ref={"state": "retiring"}) == ("archived", "Archived", True)


def test_due():
    saved = {"key": "working", "text": "a", "edited_at": NOW}
    assert not progress.due(saved, "working", "b", NOW + 299)
    assert progress.due(saved, "working", "b", NOW + 300)
    assert not progress.due(saved, "working", "a", NOW + 900)
    assert progress.due(saved, "turn", "a", NOW + 1)
    assert progress.due({}, "launched", "x", NOW)


def test_hooked_maps_hook_events_and_never_raises(monkeypatch):
    launched()
    progress.hooked(L, "prompt", {"hook_event_name": "UserPromptSubmit"})
    progress.hooked(L, "prompt", {"hook_event_name": "PostToolUseFailure"})
    progress.hooked(L, "stop", {})
    progress.hooked(L, "session-end", {})
    progress.hooked(L, "notification", {})
    progress.hooked(L, "prompt", ["not", "a", "dict"])
    assert sorted(p.name for p in progress.activity(L).iterdir()) == ["end", "launched", "prompt", "stop", "tool"]
    monkeypatch.setattr(progress, "touch", lambda *args: 1 / 0)  # a failure that is not an OSError still stays inside
    progress.hooked(L, "stop", {})


def test_without_a_launched_run_nothing_is_written():
    progress.hooked("t_old", "prompt", {"hook_event_name": "PostToolUse"})
    progress.touch("t_old", "review", "url")
    assert not progress.activity("t_old").exists()


def test_tracked_skips_final_runs():
    launched()
    assert progress.tracked() == [L]
    progress.save(L, final=True)
    assert progress.tracked() == []


def test_seen_at_returns_the_matching_records_time():
    directory = launched()
    received(directory, 1234)
    assert launcher.seen_at(directory, "abc") == 1234 and launcher.seen(directory, "abc") is True
    assert launcher.seen_at(directory, "zzz") is None and launcher.seen(directory, "zzz") is False


def test_a_recover_of_a_run_from_before_the_feature_starts_no_tracking():
    progress.launched("t_old", "/d", "sha", again=True)
    assert not progress.activity("t_old").exists()
    launched()
    progress.launched(L, "/d", "sha", again=True)
    assert json.loads((progress.activity(L) / "launched").read_text())["dir"] == "/d"


def ask(rid, *headers, pin=None, partial=None, kind="question", **fields):
    return {"id": rid, "kind": kind, "run_card": L, "status": "open", "created_at": NOW - 100,
            "questions": [{"text": h, "header": h, "options": []} for h in headers], "proposal": pin,
            "partial": partial or {}, **fields}


PIN = {"version": 2, "sha": "abcdef012345"}


def test_an_approval_under_review_alone_reads_reviewing_not_needs_your_decision():
    directory = launched()
    received(directory, NOW - 3000)
    at("recommended", NOW - 900)
    at("proposal", NOW - 600, "v2")
    reqs = [ask("a", "Approval", pin=PIN)]
    assert progress.needs(reqs) == {L: []}
    assert state(waits=progress.needs(reqs)[L]) == (f"reviewing:{NOW - 600}",
                                                    "🔍 Coordinator is reviewing design v2 · nothing to decide yet", False)


def test_a_separate_question_or_permission_still_needs_your_decision_while_a_plan_is_reviewed():
    directory = launched()
    received(directory, NOW - 3000)
    at("proposal", NOW - 600, "v2")
    reqs = [ask("a", "Approval", pin=PIN), ask("q", "Which?"), ask("p", kind="permission")]
    waits = progress.needs(reqs)[L]
    assert [w for _, w in waits] == ["question", "permission"]
    assert state(waits=waits)[1] == f"🟡 Your decision: question, permission · since {hm(NOW - 100)}"


def test_a_bundled_approval_counts_only_its_other_questions_while_under_review():
    at("proposal", NOW - 600, "v2")
    assert [w for _, w in progress.needs([ask("a", "Approval", "Which?", pin=PIN)])[L]] == ["question"]
    answered = ask("a", "Approval", "Which?", pin=PIN, partial={"1": ["X", [0]]})
    assert progress.needs([answered]) == {L: []}


def test_the_open_design_review_is_the_decision_not_the_approval_it_answers():
    at("proposal", NOW - 600, "v2")
    at("recommended", NOW - 300)
    reqs = [ask("a", "Approval", pin=PIN), ask("d", "Design", kind="design", pin=PIN)]
    assert [w for _, w in progress.needs(reqs)[L]] == ["design v2"]


def test_an_approval_already_reviewed_with_no_review_card_open_needs_your_decision():
    at("proposal", NOW - 600, "v2")
    at("recommended", NOW - 300)  # reviewed; the human tapped Leave pending, so no design request is open
    assert [w for _, w in progress.needs([ask("a", "Approval", pin=PIN)])[L]] == ["question"]


@pytest.mark.parametrize("header, what", [("Release", "release"), ("Root cause", "root cause"), ("Not live", "not live"),
                                          ("Pipeline", "question")])
def test_a_held_question_is_named_by_what_it_asks(header, what):
    assert [w for _, w in progress.needs([ask("a", header, held=True)])[L]] == [what]


def test_build_and_feedback_requests_name_what_waits():
    reqs = [ask("b", "Build", kind="build", pr="https://github.com/o/r/pull/47"), ask("f", "Feedback", kind="feedback")]
    assert [w for _, w in progress.needs(reqs)[L]] == ["PR #47", "feedback to send"]


def test_delivered_feedback_reads_revision_pending_until_the_revision_is_reviewed():
    directory = launched()
    received(directory, NOW - 3000)
    at("review", NOW - 900, "https://github.com/o/r/pull/9")
    at("recommended", NOW - 800)
    assert state()[1] == "PR #9 open · Coordinator reviewed it"
    at("prompt", NOW - 600)
    at("revision", NOW - 600)
    at("tool", NOW - 120)
    assert state() == (f"revision:{NOW - 600}", f"↩️ Feedback delivered {hm(NOW - 600)} · revisions pending · last "
                                                f"activity 2 min ago ({hm(NOW - 120)})", False)
    at("review", NOW - 60, "https://github.com/o/r/pull/9")  # the revision, verified
    assert state()[1] == "🔍 Coordinator is reviewing PR #9 · nothing to decide yet"


def test_a_decision_outlives_the_builders_session():
    directory = launched()
    received(directory, NOW - 3000)
    at("end", NOW - 300)
    assert state(waits=[(NOW - 100, "PR #9")])[1] == f"🟡 Your decision: PR #9 · since {hm(NOW - 100)}"


def released_change(state, deploy=None, branch="production", **fields):
    """A change as release.of returns it for L."""
    return {"card": L, "number": 7, "pr": "https://github.com/o/r/pull/7", "sha": "c7", "title": "Export CSV",
            "merged_at": "2027-01-15T08:00:00Z", "state": state, "request": None, "decision": None, "repo": "o/r",
            "branch": branch, "base": "main", "deploy": deploy and {"sha": "c7", "cards": [L], "moved_at": NOW - 600,
                                                                     "state": deploy, "run": None, "tries": 0},
            **fields}


@pytest.mark.parametrize("change, key, start, final, end", [
    (released_change("held"), "held", "⏸ PR #7 merged · held for later", False, ""),
    (released_change("deploying", "following"), "deploying", "🚀 PR #7 released to production", False,
     "following the deploy"),
    (released_change("deploying", "checking"), "deploying", "🚀 PR #7 released to production", False,
     "running the live check"),
    (released_change("deploying", "following", branch="main"), "deploying", "🚀 PR #7 merged · main deploys", False,
     "following the deploy"),
    (released_change("live", "live", live_at=NOW - 60), "live", "✅ Live · PR #7 on production · checked ", True,
     hm(NOW - 60)),
    (released_change("released", "released"), "finished", "✅ PR #7 released to production · not checked live", True,
     ""),
    (released_change("not-live", "failed"), "not-live", "⚠️ Not live · PR #7 on production", False, ""),
    (released_change("not-live", "left"), "not-live", "⚠️ Not live · PR #7 on production", True, ""),
    (released_change("rolled-back"), "rolled-back", "↩️ Rolled back · PR #7", True, ""),
])
def test_a_released_run_says_where_its_release_is(monkeypatch, change, key, start, final, end):
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: change if run_card == L else None)
    got_key, text, got_final = state()
    assert (got_key.split(":")[0], got_final) == (key, final)
    assert text.startswith(start) and text.endswith(end)


def test_a_released_runs_key_changes_as_its_deploy_moves(monkeypatch):
    launched()
    keys = []
    for deploy in ("following", "checking"):
        monkeypatch.setattr(release, "of", lambda run_card, d=deploy: released_change("deploying", d))
        keys.append(state()[0])
    assert keys[0] != keys[1]


def test_an_open_request_still_outranks_the_release(monkeypatch):
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: released_change("held"))
    waits = [(NOW - 100, "question")]
    for ref in (None, {"state": "closing", "resolved_at": 5}):
        key, _, final = state(waits=waits, ref=ref)
        assert key.startswith("waiting:") and not final


def test_a_run_with_no_release_reads_as_before(monkeypatch):
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: None)
    assert state(ref={"state": "closing", "resolved_at": 5}) == ("finished", "✅ Finished · the pull request merged", True)
    assert state(waits=[(NOW - 100, "question")], ref={"state": "closing", "resolved_at": 5})[0] == "finished"


def test_two_observations_in_one_instant_keep_their_order(monkeypatch):
    progress.touch("t_tie", "launched", "{}")
    for n, kind in ((1_000_000_001_000, "review"), (1_000_000_002_000, "revision")):
        monkeypatch.setattr(progress.time, "time_ns", lambda n=n: n)
        progress.touch("t_tie", kind)
    times = progress.mtimes("t_tie")
    assert times["review"] < times["revision"] < 1001  # the two times above, about 1000 s after 1970


PR_URL = "https://github.com/o/r/pull/7"


def told(got, m=None, waits=()):
    return progress.told(got, L, NOW, list(waits), m or {}, lambda kind: PR_URL if kind == "review" else "", None, "Bean")


def test_told_gives_each_state_its_own_words(monkeypatch):
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    key, text, _ = told(("asking", "human", None, {"ask": "agent"}, 0.0))
    assert text == "The run's own agent is answering a question" and key.startswith("asking")
    assert told(("asking", "human", None, {"ask": "human"}, 0.0), waits=[(1000.0, "Pipeline question")])[1].startswith(
        "🟡 Your decision: Pipeline question")
    assert told(("finished", "coordinator", None, {"build": "none", "review": "due"}, 0.0), {"review": 5.0})[1] == (
        f"🔍 Bean is reviewing {progress.pr_name(PR_URL)} · nothing to decide yet")
    key, text, _ = told(("working", "session", None, {}, 0.0), {"tool": NOW - 60})
    assert key == "working" and text.startswith(progress.WORKING)
    for s in states.STATES:
        key, text, final = told((s["name"], s["actor"], None, {}, 0.0))
        assert key.startswith(s["name"]) and text and "no question open" not in text and final in (True, False)


def test_who_acts_names_the_human_when_an_open_request_waits(monkeypatch):
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    waits = [(1000.0, "permission")]
    for state, row in (("working", "session"), ("revising", "session"), ("finished", "coordinator")):
        got = (state, row, None, {"build": "none", "review": "due"}, 0.0)
        assert progress.who_acts(got, waits, L) == "human"
        assert progress.who_acts(got, [], L) == states.acts(state, row, got[3])
        key, text, _ = told(got, waits=waits)
        assert key.startswith(state) and text.startswith("🟡 Your decision: permission"), (state, key, text)
        assert states.why(state, "human")


def test_a_design_the_coordinator_has_not_reviewed_is_the_coordinators(monkeypatch):
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    launched()
    at("proposal", NOW - 100)
    got = ("asking", "human", None, {"ask": "human"}, 0.0)
    assert progress.who_acts(got, [], L) == "coordinator" and states.why("asking", "coordinator")
    key, text, _ = told(got, {"proposal": NOW - 100})
    assert key.startswith("asking") and "is reviewing" in text and "Your decision" not in text
    at("recommended", NOW - 50)
    assert progress.who_acts(got, [], L) == "human"


def test_a_merged_run_is_the_humans_only_with_its_own_release_request(monkeypatch):
    got = ("merged", "human", None, {"change": "waiting"}, 0.0)
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    assert progress.who_acts(got, [], L) == "cleanup"  # the newest run's request releases this change too
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [
        {"status": "open", "kind": "question", "release": {"ask": "waiting"}}])
    assert progress.who_acts(got, [], L) == "human"


def test_recommended_says_a_check_that_did_not_pass(monkeypatch):
    req = {"id": "r1", "run_card": L, "kind": "build", "status": "open", "recommended": "merge", "head": "abc"}
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [req])
    got = ("recommended", "human", None, {"build": "open"}, 0.0)
    for result, at, tail, key in (
            ("the check engine did not pass", NOW, " · reviewed: don't merge yet · the check engine did not pass",
             ":the check engine did not pass"),
            ("running", NOW, " · reviewed: merge · checks running", ":running"),
            ("passed", NOW, " · reviewed: merge", ":passed"),
            (None, NOW, " · reviewed: merge", ":None"),
            ("the check engine did not pass", NOW - 900,
             f" · reviewed: don't merge yet · the check engine did not pass (read {progress.hm(NOW - 900)})", None)):
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: (
            {"head": "abc", "result": result, "at": at} if result else None))
        k, text, _ = told(got)
        assert text.endswith(tail) and (key is None or k.endswith(key))


def test_state_uses_the_table_for_a_covered_run():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 500)
    at("prompt", NOW - 400)
    at("stop", NOW - 100)
    assert progress.state(L, NOW, [], None, False)[0] == "turn"
    assert progress.state(L, NOW, [], None, False, got=("working", "session", None, {}, 0.0))[0] == "working"
    assert progress.state(L, NOW, [], None, False, got=(None, None, "illegal", {}, 0.0))[0] == "turn"


def test_checks_tail_gives_the_words_of_a_reading(monkeypatch):
    req = {"id": "r1", "run_card": L, "kind": "build", "status": "open", "head": "abc"}
    for result, at, tail in (("the check engine did not pass", NOW, " · the check engine did not pass"),
                             ("running", NOW, " · checks running"),
                             ("passed", NOW, ""),
                             (None, NOW, ""),
                             ("running", NOW - 600, f" · checks running (read {hm(NOW - 600)})")):
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: (
            {"head": "abc", "result": result, "at": at} if result else None))
        reading, got = progress.checks_tail(req, NOW)
        assert got == tail and reading == ({"head": "abc", "result": result, "at": at} if result else {})
    assert progress.checks_tail(None, NOW) == ({}, "")


def test_build_request_is_the_open_or_answered_build_request(monkeypatch):
    reqs = [{"id": "q", "kind": "question", "status": "open"}, {"id": "b0", "kind": "build", "status": "done"},
            {"id": "b1", "kind": "build", "status": "answered"}]
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: reqs)
    assert progress.build_request(L)["id"] == "b1"
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: reqs[:2])
    assert progress.build_request(L) is None


def test_why_line_carries_the_same_check_words_as_the_text(monkeypatch):
    req = {"id": "r1", "run_card": L, "kind": "build", "status": "open", "recommended": "merge", "head": "abc"}
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [req])
    for result, at in (("the check engine did not pass", NOW), ("running", NOW), ("the check engine did not pass", NOW - 900)):
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: {"head": "abc", "result": result, "at": at})
        tail = progress.checks_tail(req, NOW)[1]
        assert tail
        for actor, build in (("human", "open"), ("engine", "waiting")):
            line = progress.why_line("recommended", actor, L, NOW)
            assert line == states.why("recommended", actor) + tail
            _, text, _ = told(("recommended", actor, None, {"build": build}, 0.0))
            assert text.endswith(tail)
    assert progress.why_line("working", "session", L, NOW) == states.why("working", "session")  # no tail off recommended
    assert progress.why_line("recommended", "agent", L, NOW) is None  # a pair the table lacks stays None
    monkeypatch.setattr(decisions, "checks_of", lambda r: {"head": "abc", "result": "passed", "at": NOW})
    assert progress.why_line("recommended", "human", L, NOW) == states.why("recommended", "human")


@pytest.mark.parametrize("name, actor, change, key, final", [
    ("live", None, released_change("live", "live", live_at=NOW - 60), "live:live:c7", True),
    ("not-released", None, released_change("unreleased"), "not-released:unreleased:c7", True),
    ("not-live", "human", released_change("not-live", "left"), "not-live:not-live:left:c7", True),
    ("merged", "human", released_change("held"), "merged:done", True),
    ("releasing", "engine", released_change("deploying", "following"), "releasing:deploying:following:c7", False),
])
def test_cleanup_s_record_ends_the_message_of_a_run_whose_release_is_settled(monkeypatch, name, actor, change, key, final):
    """The gateway stops reading a run once its line is final. A release that moves again is not settled: not final."""
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: change)
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    got = (name, actor, None, {}, 0.0)
    before = progress.state(L, NOW, [], None, False, got=got)
    after = progress.state(L, NOW, [], {"state": "closing", "resolved_at": 5}, False, got=got)
    assert before[2] is (name in ("live", "not-live"))
    assert after == (key, before[1], final)
