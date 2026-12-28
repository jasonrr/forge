"""track.answer: the rows of a Full access run's state, from session files and pr.json."""

import os

import pytest

from muster import chat, config, core, progress, release, report_facts, runs, status, track

NOW = 1_000_000.0
CARD = "t_fa1"


@pytest.fixture
def run(standalone_home, tmp_path, monkeypatch):
    config.load_file()
    monkeypatch.setattr(track, "branch_refusal", lambda _: None)  # this fixture has no Git checkout
    core.save_json(runs.run_dir(CARD) / "run.json", {"card": CARD, "worktree": str(tmp_path)})
    track.session_dir(CARD).mkdir(parents=True)
    return {"card": CARD, "worktree": str(tmp_path)}


def session(name, state="stopped", age=10, **fields):
    core.save_json(track.session_dir(CARD) / f"{name}.json", {
        "state": state, "at": NOW - age, "agent": "claude", "address": None, "ask": None, "gone": False, **fields})


def pr(state, **fields):
    core.save_json(runs.run_dir(CARD) / "pr.json", {"at": NOW, "state": state, "number": 7, "url": "u", "head": "h",
                                                     "done": 0, "total": 0, **fields})


SEEN = set()  # the states answer gave in this module's tests
pytestmark = pytest.mark.xdist_group("track_rows")  # one worker runs this module, so the SEEN check at its end sees every walk


def got(run, presence="available"):
    a = track.answer(run, NOW, presence)
    SEEN.add(a["state"])
    return a["state"], a["actor"], a["why"]


@pytest.mark.parametrize("state", ["asking", "working"])
@pytest.mark.parametrize("reading", ["merged", "enrolling", "deploying", "closed", "unavailable", "unknown", "removed"])
def test_active_session_first(run, monkeypatch, state, reading):
    session("a", state)
    presence = reading if reading in ("removed", "unavailable", "unknown") else "available"
    if reading in ("enrolling", "deploying"):
        run["repo"] = "o/r"
        config.settings.update(repos=["o/r=/c@main"], deploy_branch=["o/r=production"])
        if reading == "deploying":
            monkeypatch.setattr(release, "of", lambda card: {"number": 7, "state": "deploying", "branch": "production", "sha": "c7", "base": "main"})
        reading = "merged"
    if presence == "available":
        pr(reading)
    row = track.answer(run, NOW, presence)
    assert row["state"] == ("ended" if presence == "removed" else state)
    if presence == "available":
        assert all(f"PR #7 {reading}" in row[key] for key in ("text", "why"))
    else:
        assert track.reply_to(run, NOW, presence) is None and track.approve_of(run, NOW, presence) is None


@pytest.mark.parametrize("reading", ["merged", "closed"])
def test_delivery_keeps_pr(run, monkeypatch, reading):
    from muster import decisions

    run.update(repo="o/r", kind=track.KIND)
    session("a", "asking", session="a", ask={"held": True})
    pr(reading)
    native = {"id": "q", "session": track.session_name({"session_id": "a"}), "hook_binding": True, "created_at": NOW,
              "answer": True, "delivery": {"phase": "sending", "reason": "Sending"}}
    monkeypatch.setattr(decisions, "for_run_card", lambda card: [native])
    row = status.ours(CARD, run, runs.run_dir(CARD) / "run.json", NOW, "available")
    assert row["actor"] == "engine"
    assert row["text"] == row["why"] == f"Sending · PR #7 {reading}"


def test_unknown_before_ended_session(run):
    session("a", gone=True)
    state, actor, why = got(run, "unknown")
    assert (state, actor) == ("unknown", "nobody") and "retry" in why.lower()


def test_merged(run):
    session("a")
    pr("merged")
    assert got(run) == ("merged", "human", "merged · PR #7")
    assert track.answer(run, NOW)["text"] == "Merged · PR #7"


def test_merged_waits_for_the_release_pass(run):
    run["repo"] = "o/r"
    config.settings.update(repos=["o/r=/c@main"], deploy_branch=["o/r=production"])
    pr("merged")
    assert got(run) == ("merged", "nobody", "merged · waiting for the release pass")

    config.settings["release_rule"] = ["o/r=never"]
    assert got(run) == ("merged", "human", "merged · PR #7")


OFF = "The worktree is on detached HEAD. Expected branch feat/x"


@pytest.mark.parametrize("fields, state, actor, why", [
    ({"state": "working"}, "working", "session", "an agent is working"),
    ({"state": "asking", "ask": {"kind": "question", "text": "Red?"}}, "asking", "human", "the agent asks you: Red?"),
    ({"stop_at": NOW - 10, "helpers": 1}, "wrapping", "nobody", "1 helper still running"),
    ({"state": "working", "age": track.QUIET + 60}, "quiet", "nobody", "quiet for 16 min"),
    ({"state": "working", "age": 3 * track.IDLE}, "idle", "nobody", "idle for 3 days"),
    ({}, "waiting", "human", f"the agent stopped. {OFF}"),
    ({"gone": True}, "ended-session", "human", f"the agent's session ended. {OFF}"),
])
@pytest.mark.parametrize("number", [None, 7])
def test_off_its_branch_the_agent_still_decides_the_row(run, monkeypatch, fields, state, actor, why, number):
    """An agent that rebases or works on another pull request detaches HEAD: that alone never needs the person."""
    monkeypatch.setattr(track, "branch_refusal", lambda _: OFF)
    session("a", **fields)
    if number:
        pr("ready", at=NOW)
        why = why.replace("an agent is working", "the agent reviews PR #7")
    assert got(run) == (state, actor, why)


def test_ended_when_the_worktree_is_gone(run, tmp_path):
    run["worktree"] = str(tmp_path / "none")
    assert got(run, "removed") == ("ended", None, "ended")


@pytest.mark.parametrize("worktree", [None, ""])
def test_unavailable_when_the_worktree_is_missing_or_empty(run, worktree):
    run["worktree"] = worktree
    assert got(run, "unavailable") == ("unavailable", "human", track.UNAVAILABLE)
    del run["worktree"]
    assert got(run, "unavailable")[0] == "unavailable"


@pytest.mark.parametrize("ask", [None, {}, {"kind": "question"}, {"kind": "question", "text": ""}])
def test_asking_without_text(run, ask):
    session("a", "asking", ask=ask)
    assert got(run)[2] == "the agent asks you a question"
    session("a", "asking", ask={**(ask or {}), "kind": "approval"})
    assert got(run)[2] == "the agent asks you to approve a tool"


def test_asking_and_approval(run):
    session("a", "asking", ask={"kind": "question", "text": "Which?"})
    assert got(run) == ("asking", "human", "the agent asks you: Which?")
    session("a", "asking", ask={"kind": "approval", "text": "Bash: ls"})
    assert got(run)[2] == "the agent asks you to approve: Bash: ls"


def test_working_and_reviewing(run):
    session("a", "working")
    assert got(run) == ("working", "session", "an agent is working")
    pr("ready")
    assert got(run)[2] == "the agent reviews PR #7"


def test_ready_says_who_acts_from_the_merge_request(run, monkeypatch):
    from muster import decisions

    session("a")
    pr("ready")
    monkeypatch.setattr(progress, "build_request", lambda card: None)
    assert got(run) == ("ready", "nobody", "PR #7 is ready")  # the sweep has not made the request yet: nothing to tap
    monkeypatch.setattr(progress, "build_request", lambda card: {"head": "old"})  # the request of a head that moved on
    assert got(run) == ("ready", "nobody", "PR #7 is ready")
    monkeypatch.setattr(progress, "build_request", lambda card: {"head": "h"})
    monkeypatch.setattr(decisions, "unready", lambda req, now=None, **kw: None)
    assert got(run) == ("ready", "human", "PR #7 is ready: the merge is your decision")
    monkeypatch.setattr(decisions, "unready", lambda req, now=None, **kw: {"label": "M", "why": "its checks still run", "stuck": False})
    assert got(run) == ("ready", "nobody", "PR #7 is not ready to merge: its checks still run")
    monkeypatch.setattr(decisions, "unready", lambda req, now=None, **kw: {"label": "M", "why": "it conflicts with main", "stuck": True})
    assert got(run) == ("waiting", "human", "PR #7 cannot merge: it conflicts with main")


def test_ended_session(run):
    session("a", "working", gone=True)
    assert got(run) == ("ended-session", "human", "the agent's session ended")


def test_idle_and_quiet_and_waiting(run):
    session("a", "stopped", age=86400)
    assert got(run) == ("idle", "nobody", "idle for 1 day")
    session("a", "stopped", age=3 * 86400)
    assert got(run)[2] == "idle for 3 days"
    session("a", "working", age=1000)
    assert got(run) == ("quiet", "nobody", "quiet for 16 min")
    session("a", "stopped")
    assert got(run) == ("waiting", "human", "the agent stopped and waits for your message")


@pytest.mark.parametrize("off", [None, OFF])
@pytest.mark.parametrize("older, state", [
    ({"pid": 1}, "waiting"), ({"address": {"multiplexer": "tmux", "pane": "p"}}, "waiting"),
    ({"pid": 1, "state": "working"}, "quiet"),
    ({"pid": 1, "ended": True}, "waiting"),  # /clear leaves the process present
    ({}, "waiting")])  # the sweep marks it gone after a day
def test_a_newer_session_that_ended_does_not_end_the_run_of_an_older_one(run, monkeypatch, off, older, state):
    monkeypatch.setattr(track, "branch_refusal", lambda _: off)
    session("a", age=1000, **older)
    session("b", age=5, gone=True, pid=2)
    assert got(run)[0] == state


@pytest.mark.parametrize("older,newer,row", [
    ({"age": 1000, "closed": NOW - 50}, {"state": "working", "gone": True}, "waiting"),
    ({"state": "working", "age": 1000}, {"gone": True}, "quiet"),
    ({"state": "asking"}, {"state": "working"}, "asking"),
    ({"state": "working"}, {}, "working"),
    ({"helpers": 1, "stop_at": NOW - 20}, {}, "wrapping"),
    ({"commands": 1, "stop_at": NOW - 20}, {}, "wrapping"),
    (None, None, "waiting"),
])
def test_deciding_session(run, monkeypatch, older, newer, row):
    monkeypatch.setattr(track.time, "time", lambda: NOW)
    run.update(repo="o/r", kind=track.KIND)
    file = runs.run_dir(CARD) / "run.json"
    os.utime(file, (NOW - 2000, NOW - 2000))
    if older is not None:
        session("a", **{"age": 20, "address": {"multiplexer": "tmux", "pane": "p"}, **older})
        session("b", agent="codex", **newer)
    assert got(run)[0] == row
    entry = status.ours(CARD, run, file, NOW, "available")
    assert entry["state"] == row
    selected = track.deciding_session(run, track.sessions(CARD), NOW, track.pr_of(CARD))
    assert entry["agent"] == selected["agent"] == ("claude" if older is not None else None)
    assert entry["updated_at"] == (older.get("closed", NOW - older.get("age", 20)) if older is not None else NOW - 2000)
    assert report_facts.run_row(CARD, run, file)["last_session_state"] == (older or {}).get("state", "stopped")
    os.utime(file, (NOW, NOW))
    assert status.ours(CARD, run, file, NOW, "available")["updated_at"] == NOW


@pytest.mark.parametrize("off,stuck,row", [(OFF, False, "wrapping"), (None, True, "wrapping"), (None, False, "ready")])
def test_ready_pr_keeps_the_command_session_even_when_merge_wins(run, monkeypatch, off, stuck, row):
    from muster import decisions

    monkeypatch.setattr(track.time, "time", lambda: NOW)
    monkeypatch.setattr(track, "branch_refusal", lambda _: off)
    monkeypatch.setattr(progress, "build_request", lambda card: {"head": "h"})
    monkeypatch.setattr(decisions, "unready", lambda *a, **kw: {"stuck": True, "why": "conflict"} if stuck else None)
    run.update(repo="o/r", kind=track.KIND)
    file = runs.run_dir(CARD) / "run.json"
    os.utime(file, (NOW - 2000, NOW - 2000))
    session("a", age=1500, commands=1, stop_at=NOW - 1500)
    session("b", "working", age=1000, agent="codex", gone=bool(off))
    pr("ready")
    entry = status.ours(CARD, run, file, NOW, "available")
    assert (entry["state"], entry["agent"], entry["updated_at"]) == (row, "claude", NOW - 1500)
    assert report_facts.run_row(CARD, run, file)["last_session_state"] == "stopped"


def test_question_targets_and_pinned_chat(run, monkeypatch):
    session("b", session="new", first=1, address={"multiplexer": "tmux", "pane": "p"})
    def asking(**ask):
        session("a", "asking", age=20, session="old", first=2, agent="codex", codex={},
                address={"multiplexer": "tmux", "pane": "q"}, ask=ask)

    asking(kind="question", nowait=True)
    assert track.reply_to(run, NOW, "available")["session"] == "old"
    assert chat.session_of(CARD)["session"] == "new"
    assert track.reply_to(run, NOW, "available", session="new")["session"] == "new"
    asking(kind="approval", tool="Bash", text="ls", command="ls", sha="abc")
    assert track.approve_of(run, NOW, "available")["session"] == "old"
    monkeypatch.setattr(track, "session_owns_track", lambda card, s: s["session"] == "new")
    assert track.approve_of(run, NOW, "available") is None
    asking(kind="question", nowait=True)
    assert track.reply_to(run, NOW, "available") is None


def test_no_session_counts_as_one_stopped(run):
    assert got(run)[:2] == ("waiting", "human")


def test_draft_task_count_on_rows_4_7_8_9(run):
    pr("draft", done=2, total=5)
    tail = " · 2 of 5 tasks done"
    session("a", "working")
    assert got(run)[2] == "an agent is working" + tail
    session("a", "working", age=1000)
    assert got(run)[2] == "quiet for 16 min" + tail
    session("a", "stopped", age=86400)
    assert got(run)[2] == "idle for 1 day" + tail
    session("a", "stopped")
    assert got(run)[2] == "the agent stopped and waits for your message" + tail


def test_two_sessions(run):
    session("a")
    session("b", "asking", ask={"kind": "question", "text": "Q"})
    assert got(run)[0] == "asking"
    session("b", "working")
    assert got(run)[0] == "working"
    session("a", "stopped", gone=True)
    assert got(run)[0] == "working"
    session("a", "stopped", age=100, gone=True)
    session("b", "stopped", age=10)
    assert got(run)[0] == "waiting"
    session("a", "working", age=1000)
    session("b", "stopped", age=2000)
    pr("ready")
    assert got(run)[0] == "ready"
    pr("none")
    session("a", "stopped", age=1000)
    session("b", "asking", age=5, gone=True, ask={"kind": "question", "text": "Q"})
    assert got(run)[0] == "waiting"
    session("a", "stopped", age=1000, gone=True)
    assert got(run)[0] == "ended-session"
    assert track.deciding_session(run, track.sessions(CARD), NOW, {})["at"] == NOW - 5


@pytest.mark.parametrize("state, owned, row, text", [
    ("merged", True, ("merged", "nobody", "merged · waiting for the release pass"), "PR #7 merged · waiting for the release pass"),
    ("asked", True, ("merged", "human", "merged"), "Merged · PR #7"),  # no request of its own is open
    ("held", False, ("merged", "human", "merged"), "⏸ PR #7 merged · held for later"),
    ("rolled-back", False, ("merged", "human", "merged"), "↩️ Rolled back · PR #7 · reverted on production"),
    ("unreleased", False, ("not-released", None, "merged, not released"), "⏸ PR #7 merged · not released"),
    ("deploying", True, ("releasing", "engine", "releasing"), "🚀 PR #7 released to production · following the deploy"),
    ("released", False, ("live", "cleanup", "live"), "✅ PR #7 released to production · not checked live"),
    ("not-live", True, ("not-live", "human", "not live: your decision"), "⚠️ Not live · PR #7 on production"),
    ("not-live", False, ("not-live", None, "not live"), "⚠️ Not live · PR #7 on production"),
    ("never", False, ("merged", "human", "merged · PR #7"), "Merged · PR #7"),
    ("closed", False, ("merged", "human", "merged · PR #7"), "Merged · PR #7")])
def test_a_merged_pull_request_reads_its_release(run, monkeypatch, state, owned, row, text):
    change = {"card": CARD, "number": 7, "sha": "c7", "state": state, "branch": "production", "base": "main", "deploy": None}
    monkeypatch.setattr(release, "of", lambda card: change)
    monkeypatch.setattr(release, "owns", lambda card: owned)
    pr("merged")
    assert got(run) == row and track.answer(run, NOW, "available")["text"] == text
    pr("merged", number=8)  # the worktree's next pull request: the change before it shows until it is settled
    assert got(run) == (row if owned else ("merged", "human", "merged · PR #8"))
    pr("draft", number=8)
    assert got(run)[0] == "waiting"
    run["worktree"] = None
    assert got(run, "unavailable") == (row if owned else ("unavailable", "human", track.UNAVAILABLE))

def test_wrapping_while_helpers_run(run):
    session("s1", helpers=3, stop_at=NOW - 10)
    assert got(run) == ("wrapping", "nobody", "3 helpers still running")
    session("s1", helpers=1, stop_at=NOW - 10)
    assert got(run)[2] == "1 helper still running"
    session("s1", helpers=1, age=track.QUIET + 60, stop_at=NOW - track.QUIET - 60)  # reviewers take longer than QUIET
    assert got(run)[0] == "wrapping"


def test_a_background_command_takes_the_place_of_the_agent_waits_for_you_only(run, monkeypatch):
    """The command may wait for the merge itself (gh event listen), so it never takes a Merge away (review of PR #936)."""
    from muster import decisions, progress

    session("s1", commands=2, stop_at=NOW - 10)
    assert got(run) == ("wrapping", "nobody", "2 background commands still running")
    assert not track.busy(CARD, NOW)
    pr("ready", head="h")
    monkeypatch.setattr(progress, "build_request", lambda card: {"head": "h"})
    monkeypatch.setattr(decisions, "unready", lambda req, now=None, **kw: None)
    assert got(run)[:2] == ("ready", "human")
    monkeypatch.setattr(decisions, "unready", lambda req, now=None, **kw: {"label": "M", "why": "it conflicts with main", "stuck": True})
    assert got(run) == ("wrapping", "nobody", "2 background commands still running")  # the agent may be at the fix
    session("s1", commands=2, stop_at=NOW - 10, gone=True)
    assert got(run)[0] == "waiting"


def test_wrapping_wins_over_a_ready_pull_request(run):
    pr("ready")
    session("s1", helpers=2, stop_at=NOW - 10)
    assert got(run)[:2] == ("wrapping", "nobody")


def test_wrapping_ends_by_itself(run):
    # a helper that never reported: the row does not stay for ever
    session("s1", helpers=2, age=track.WRAP + 1, stop_at=NOW - track.WRAP - 1)
    assert got(run)[0] != "wrapping"


def test_a_question_and_a_working_session_win_over_wrapping(run):
    session("s1", helpers=2, stop_at=NOW - 10)
    session("s2", state="working")
    assert got(run)[0] == "working"
    session("s2", state="asking", ask={"kind": "question", "text": "which?"})
    assert got(run)[:2] == ("asking", "human")


def test_a_gone_session_does_not_wrap(run):
    session("s1", helpers=2, stop_at=NOW - 10, gone=True)
    assert got(run)[0] != "wrapping"


def test_wrapping_while_the_pull_request_reading_is_older_than_the_stop(run, monkeypatch):
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    session("s1", age=10, stop_at=NOW - 10)
    pr("draft", at=NOW - 60)
    assert got(run) == ("wrapping", "nobody", "reading the pull request")
    pr("draft", at=NOW - 60, tried=NOW - 5)  # a read was tried after the Stop and failed: the old reading stands
    assert got(run)[:2] == ("waiting", "human")
    pr("draft", at=NOW - 5)
    assert got(run)[:2] == ("waiting", "human")
    session("s1", age=track.QUIET + 1, stop_at=NOW - track.QUIET - 1)  # no read came: the rule gives way after QUIET
    pr("draft", at=NOW - track.QUIET - 60)
    assert got(run)[0] != "wrapping"


def test_a_session_that_stopped_without_a_stop_event_does_not_wrap(run, monkeypatch):
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    session("s1", age=10)  # a session end or a denied dialog: stopped, with no stop_at
    pr("draft", at=NOW - 60)
    assert got(run)[:2] == ("waiting", "human")
    session("s1", age=10, helpers=2)
    assert got(run)[:2] == ("waiting", "human")


def test_no_wrapping_for_the_reading_where_github_is_not_asked(run, monkeypatch):
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    session("s1", age=10, stop_at=NOW - 10)
    pr("draft", at=NOW - 60)
    assert got(run)[:2] == ("waiting", "human")


def test_busy_while_helpers_run(run):
    session("s1", helpers=1, stop_at=NOW - 10)
    assert track.busy(CARD, NOW)
    session("s1", stop_at=NOW - 10)
    assert not track.busy(CARD, NOW)


def test_a_reply_can_be_sent_while_wrapping():
    assert "wrapping" in track.REPLY


def test_states_are_the_rows(whole_module):
    """Last in the file: SEEN holds what answer gave in every test above."""
    assert SEEN == {state for state, _ in track.ROWS}
