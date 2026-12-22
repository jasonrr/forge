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


def state(waits=(), archived=False, now=NOW):
    return progress.state(L, now, list(waits), archived)


def test_merged_only_once_the_work_resolved():
    launched()
    assert state()[0] != "merged"
    progress.mark_resolved(L, 5)
    assert state() == ("merged", "✅ Finished · the pull request merged", True)
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert state()[1] == "✅ Finished · PR #9 merged"


def test_a_run_reads_merged_once_cleanup_recorded_the_merge():
    """#501: cleanup records the merge in its activity folder."""
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    assert progress.resolved_at(L) is None and state()[0] != "merged"
    progress.mark_resolved(L, 5)
    assert progress.resolved_at(L) == 5
    assert state() == ("merged", "✅ Finished · PR #9 merged", True)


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


def test_a_resolved_runs_final_line_is_history_and_points_at_its_activation_row():
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    progress.mark_resolved(L, 5)
    lines = {}
    for activation in ("steps t_act1", "unknown t_act1", "none"):
        at("activation", NOW - 60, activation)
        lines[activation] = state()
        assert lines[activation][0] == "merged" and lines[activation][2] is True
    assert lines["steps t_act1"][1] == ("✅ PR #9 merged · not confirmed live at merge; current state in its "
                                       "Make it live row")
    assert lines["unknown t_act1"][1] == "✅ PR #9 merged · not confirmed live, no reviewed steps; current state in its Make it live row"
    assert lines["none"][1] == "✅ Finished · PR #9 merged · nothing to activate"
    for line in (lines["steps t_act1"][1], lines["unknown t_act1"][1]):  # true after a verified completion too
        assert "not active" not in line and "Finished" not in line


def test_a_run_resolved_before_activation_handoffs_keeps_its_line():
    launched()
    at("review", NOW - 600, "https://github.com/o/r/pull/9")
    progress.mark_resolved(L, 5)
    assert state()[1] == "✅ Finished · PR #9 merged"


def test_a_runs_short_title_drops_a_repo_tag_and_is_cut_at_a_word():
    assert progress.short("muster: fix the lock", "o/app") == progress.short("[app] fix the lock", "o/app") == "fix the lock"
    assert progress.short("docs: fix the lock", "o/app") == "docs: fix the lock"
    assert progress.short("word " * 20) == "word " * 8 + "word…"


def test_archived_is_final():
    launched()
    assert state(archived=True) == ("archived", "Archived", True)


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


def lines(run_card=L):
    return [json.loads(line) for line in (progress.activity(run_card).parent / "prompt-seen.jsonl").read_text().splitlines()]


def test_a_failed_tool_is_marked_in_the_run_s_event_log():
    launched()
    for name in ("PostToolUse", "PostToolUseFailure"):
        progress.hooked(L, "prompt", {"hook_event_name": name, "session_id": "s", "at": NOW})
    assert lines() == [{"event": "tool", "at": NOW, "session": "s"},
                       {"event": "tool", "failed": True, "at": NOW, "session": "s"}]


def test_a_sandboxed_run_logs_the_question_to_the_person():
    launched()
    progress.hooked(L, "notification", {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s", "at": NOW})
    progress.hooked(L, "notification", {"hook_event_name": "Notification", "session_id": "s", "at": NOW})
    progress.hooked(L, "permission", {"hook_event_name": "PermissionRequest", "session_id": "s", "agent_id": "a1", "at": NOW})
    progress.hooked(L, "permission", {"hook_event_name": "PermissionRequest", "session_id": "s", "at": NOW})
    assert lines() == [{"event": "ask", "at": NOW, "session": "s"}]
    assert [p.name for p in progress.activity(L).iterdir()] == ["launched"]  # no activity file: only the log has it


def log(*events, session="s"):
    """Lines as append_receipt writes them: (seconds before NOW, event), (seconds, "tool", True) for a failed tool, or
    (seconds, "ended") for the end of the session."""
    return [json.dumps({**({"ended": True} if kind == "ended" else {"event": kind}), **({"failed": True} if failed else {}),
                        "at": NOW - ago, "session": session}) for ago, kind, *failed in events]


def filled(**at):
    """24 zeros with the named buckets set: filled(b23=2) is a 2 in the newest bucket."""
    return [at.get(f"b{n}", 0) for n in range(24)]


def test_recent_counts_events_in_24_five_minute_buckets_ending_now():
    got = progress.recent(log((7300, "tool"), (7200, "tool"), (650, "prompt"), (320, "tool", True), (10, "tool"), (0, "tool"), (5, "beat")), NOW)
    assert got == {"step": 300, "end": int(NOW), "tools": filled(b0=1, b21=1, b22=1, b23=2), "failed": filled(b22=1),
                   "waiting": filled(), "commits": filled()}
    assert progress.recent([], NOW + 0.2)["end"] == int(NOW) + 1  # a whole second, never before now


def waits(lines, full_access=True):
    return progress.recent(lines, NOW, full_access=full_access)["waiting"]


def test_recent_marks_each_bucket_a_wait_touches():
    assert waits(log((1000, "tool"), (950, "stop"), (400, "prompt"))) == filled(b20=1, b21=1, b22=1)
    # a second ask does not start the wait again, a heartbeat does not end it, and an open wait goes on to now
    assert waits(log((700, "ask"), (650, "ask"), (600, "beat"))) == filled(b21=1, b22=1, b23=1)
    assert waits(log((9000, "stop"))) == [1] * 24  # it began before the window
    assert waits(log((400, "prompt"), (950, "stop"))) == filled(b20=1, b21=1, b22=1)  # lines out of order


def test_an_ended_session_waits_for_nobody():
    assert waits(log((1000, "stop"), (950, "ended"))) == filled(b20=1)
    assert waits(log((90000, "stop"), (89990, "ended"))) == filled()  # a day later


def test_each_session_of_a_run_has_its_own_wait():
    # the prompt, the tool calls and the end of session t do not end the wait of s
    other = log((950, "prompt"), (400, "tool"), (350, "stop"), (340, "ended"), session="t")
    assert waits(log((1000, "stop")) + other) == filled(b20=1, b21=1, b22=1, b23=1)
    # and a bucket is marked when either waits
    assert waits(log((1000, "stop"), (950, "prompt")) + log((500, "stop"), (400, "prompt"), session="t")) == filled(b20=1, b22=1)


def test_a_sandboxed_run_waits_only_on_a_question():
    assert waits(log((1000, "stop")), full_access=False) == filled()  # the engine reviews now
    assert waits(log((1000, "ask"), (950, "tool"), (940, "stop")), full_access=False) == filled(b20=1)
    assert waits(log((1000, "ask"), (950, "stop")), full_access=False) == filled(b20=1)  # no dialog is open after a Stop
    assert waits(log((500, "ask")), full_access=False) == filled(b22=1, b23=1)


def test_recent_skips_what_it_cannot_read():
    bad = ["", '{"event": "tool", "at"', "[1]", "7", "null", '{"event": "tool"}', '{"event": "tool", "at": "x"}',
           '{"event": "tool", "at": true}', '{"event": "tool", "at": NaN}', '{"event": ["tool"], "at": 5}',
           json.dumps({"sha256": "abc", "at": NOW}), json.dumps({"ended": True, "at": NOW}), *log((-60, "tool"))]
    assert progress.recent(bad, NOW) == progress.recent([], NOW)


def test_history_reads_the_tail_of_the_run_s_file_and_never_raises(monkeypatch):
    launched()
    path = progress.activity(L).parent / "prompt-seen.jsonl"
    assert progress.history(L, NOW) == progress.recent([], NOW)  # no file yet
    path.write_text("\n".join(log((900, "tool"), (20, "tool"), (10, "tool"))) + "\n")
    assert sum(progress.history(L, NOW)["tools"]) == 3
    monkeypatch.setattr(progress, "TAIL", 150)  # two whole lines and a piece of the first
    assert progress.history(L, NOW)["tools"] == filled(b23=2)
    path.unlink()
    path.mkdir()
    assert progress.history(L, NOW) == progress.recent([], NOW)


def test_without_a_launched_run_nothing_is_written():
    progress.hooked("t_old", "prompt", {"hook_event_name": "PostToolUse"})
    progress.touch("t_old", "review", "url")
    assert not progress.activity("t_old").exists()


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


def ask(rid, *headers, partial=None, kind="question", **fields):
    return {"id": rid, "kind": kind, "run_card": L, "status": "open", "created_at": NOW - 100,
            "questions": [{"text": h, "header": h, "options": []} for h in headers],
            "partial": partial or {}, **fields}


def test_an_open_question_and_an_open_permission_need_your_decision():
    reqs = [ask("q", "Which?"), ask("p", kind="permission")]
    assert [w for _, w in progress.needs(reqs)[L]] == ["question", "permission"]


@pytest.mark.parametrize("fields, what", [
    ({"release": {"ask": "release"}}, "release"), ({"release": {"ask": "waiting"}}, "release"),
    ({"ask": "root-cause"}, "root cause"), ({"ask": "root-cause", "release": {"ask": "not-live"}}, "root cause"),
    ({"release": {"ask": "not-live"}}, "not live"), ({"ask": "pipeline"}, "question"), ({"ask": "blocked"}, "question"),
    ({}, "question")])
def test_a_held_question_is_named_by_what_it_asks(fields, what):
    """By its ask or its release's ask, never by its header: these all say "Root cause"."""
    assert [w for _, w in progress.needs([ask("a", "Root cause", held=True, **fields)])[L]] == [what]


def test_a_cleanup_request_is_no_wait_of_its_run():
    """It asks about a kept worktree, not about the run: `muster status` lists it under requests only."""
    assert progress.needs([ask("c", "Workspace kept in r", kind="cleanup")]) == {}


def test_build_and_feedback_requests_name_what_waits():
    reqs = [ask("b", "Build", kind="build", pr="https://github.com/o/r/pull/47"), ask("f", "Feedback", kind="feedback")]
    assert [w for _, w in progress.needs(reqs)[L]] == ["PR #47", "feedback to send"]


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
    (released_change("released", "released"), "merged", "✅ PR #7 released to production · not checked live", True,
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
    for resolved in (False, True):
        if resolved:
            progress.mark_resolved(L, 5)
        key, text, final = progress.state(L, NOW, waits, False, got=("asking", "human", None, {}, 0.0))
        assert key.startswith("asking") and text.startswith("🟡 Your decision") and not final


def test_a_run_with_no_release_reads_as_before(monkeypatch):
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: None)
    progress.mark_resolved(L, 5)
    assert state() == ("merged", "✅ Finished · the pull request merged", True)
    assert state(waits=[(NOW - 100, "question")])[0] == "merged"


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


def test_recorded_words_name_the_facts_published(monkeypatch):
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    assert states.why("recorded", None) == "engine check facts recorded, no change made"
    assert told(("recorded", None, None, {}, 0.0))[1] == "Engine check facts recorded · no change made"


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


def test_a_merged_run_is_the_humans_only_with_its_own_release_request(monkeypatch):
    got = ("merged", "human", None, {"change": "waiting"}, 0.0)
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    assert progress.who_acts(got, [], L) == "cleanup"  # the newest run's request releases this change too
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [
        {"status": "open", "kind": "question", "release": {"ask": "waiting"}}])
    assert progress.who_acts(got, [], L) == "human"


def reading(monkeypatch, result, at):
    """decisions.checks_of and decisions.verdict_of for one saved reading of the head abc (result None: none)."""
    verdict = None if result is None else {"passed": "green", "running": "wait"}.get(result, "no")
    failed = "engine" if result == "the check engine did not pass" else None
    monkeypatch.setattr(decisions, "checks_of", lambda r: {"head": "abc", "result": result, "at": at} if result else None)
    monkeypatch.setattr(decisions, "verdict_of", lambda r: (verdict, failed))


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
        reading(monkeypatch, result, at)
        k, text, _ = told(got)
        assert text.endswith(tail) and (key is None or k.endswith(key))


def test_state_uses_the_table_for_a_covered_run():
    directory = launched()
    received(directory, NOW - 3000)
    at("tool", NOW - 500)
    at("prompt", NOW - 400)
    at("stop", NOW - 100)
    assert progress.state(L, NOW, [], False, got=("working", "session", None, {}, 0.0))[0] == "working"


def test_a_run_with_no_stored_state_says_only_that_and_an_open_request():
    launched()
    assert progress.state(L, NOW, [], False) == ("unread", "No stored state for this run", False)
    assert progress.state(L, NOW, [(100.0, "question")], False)[0].startswith("waiting:1:")


def test_checks_tail_gives_the_words_of_a_reading(monkeypatch):
    req = {"id": "r1", "run_card": L, "kind": "build", "status": "open", "head": "abc"}
    for result, at, tail in (("the check engine did not pass", NOW, " · the check engine did not pass"),
                             ("running", NOW, " · checks running"),
                             ("passed", NOW, ""),
                             (None, NOW, ""),
                             ("running", NOW - 600, f" · checks running (read {hm(NOW - 600)})")):
        reading(monkeypatch, result, at)
        saved, got = progress.checks_tail(req, NOW)
        assert got == tail and saved == ({"head": "abc", "result": result, "at": at} if result else {})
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
        reading(monkeypatch, result, at)
        tail = progress.checks_tail(req, NOW)[1]
        assert tail
        for actor, build in (("human", "open"), ("engine", "waiting")):
            line = progress.why_line("recommended", actor, L, NOW)
            assert line == states.why("recommended", actor) + tail
            _, text, _ = told(("recommended", actor, None, {"build": build}, 0.0))
            assert text.endswith(tail)
    assert progress.why_line("working", "session", L, NOW) == states.why("working", "session")  # no tail off recommended
    assert progress.why_line("recommended", "agent", L, NOW) is None  # a pair the table lacks stays None
    reading(monkeypatch, "passed", NOW)
    assert progress.why_line("recommended", "human", L, NOW) == states.why("recommended", "human")


@pytest.mark.parametrize("name, actor, change, key, final", [
    ("live", None, released_change("live", "live", live_at=NOW - 60), "live:live:c7", True),
    ("not-released", None, released_change("unreleased"), "not-released:unreleased:c7", True),
    ("not-live", "human", released_change("not-live", "left"), "not-live:not-live:left:c7", True),
    ("merged", "human", released_change("held"), "merged:done", True),
    ("releasing", "engine", released_change("deploying", "following"), "releasing:deploying:following:c7", False),
])
def test_cleanup_s_record_ends_the_message_of_a_run_whose_release_is_settled(monkeypatch, name, actor, change, key, final):
    """A run's line is final once nothing moves it any more. A release that moves again is not settled: not final."""
    launched()
    monkeypatch.setattr(release, "of", lambda run_card: change)
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [])
    got = (name, actor, None, {}, 0.0)
    before = progress.state(L, NOW, [], False, got=got)
    progress.mark_resolved(L, 5)
    after = progress.state(L, NOW, [], False, got=got)
    assert before[2] is (name in ("live", "not-live"))
    assert after == (key, before[1], final)
