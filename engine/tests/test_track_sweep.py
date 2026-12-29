"""track.read_pr and track.sweep: what the engine reads of a Full access run's pull request and sessions."""
import argparse
import json
import os
import threading
import time
from datetime import datetime, timezone

import pytest

from muster import (
    adhoc,
    carries,
    cleanup,
    config,
    core,
    decisions,
    inbox,
    journal,
    launcher,
    multiplexers,
    release,
    runs,
    status,
    track,
)
from tests import stored

NOW = 1_000_000.0
CARD = "t_fa1"


class Gh:
    def __init__(self, prs=None, fail=False):
        self.prs, self.fail, self.calls = prs or [], fail, 0

    def __call__(self, argv, env=None, **kw):
        if argv[:3] != ["gh", "pr", "list"]:
            raise AssertionError(argv)
        self.calls += 1
        if self.fail:
            raise core.CommandError("gh pr list: exit 1\nHTTP 502")
        assert argv[argv.index("--head") + 1] == "feat/x" and argv[argv.index("-R") + 1] == "o/r"
        return json.dumps(self.prs)


def pull(number, state="OPEN", **fields):
    return {"number": number, "url": f"https://github.com/o/r/pull/{number}", "state": state, "isDraft": False,
            "headRefOid": f"h{number}", "headRefName": "feat/x", "baseRefName": "main", "isCrossRepository": False,
            "body": "", **fields}


@pytest.fixture(autouse=True)
def registry(monkeypatch, tmp_path):
    def listed(clone, *, strict):
        assert str(clone) == "/c" and strict
        return [{"path": "/c"}]

    def git(path, *argv):
        run = next(rec for _, rec in track.records(retired=True) if rec.get("worktree") == str(path))
        assert argv == ("branch", "--show-current")
        return run["branch"]

    def git_path(path, flag):
        if flag == "--git-common-dir":
            return tmp_path
        if flag == "--show-toplevel":
            return path
        run = next(rec for _, rec in track.records(retired=True) if rec.get("worktree") == str(path))
        return runs.run_dir(run["card"]) / "gitdir"

    monkeypatch.setattr(multiplexers, "git_worktrees", listed)
    monkeypatch.setattr(track, "git", git)
    monkeypatch.setattr(track, "git_path", git_path)


@pytest.fixture(autouse=True)
def no_ps(monkeypatch):
    """Keep fake process checks off the host. A test may set it again."""
    monkeypatch.setattr(track, "start_time", lambda pid: None)


@pytest.fixture
def home(standalone_home, tmp_path, monkeypatch):
    config.load_file()
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    return tmp_path


def make(card, wt, branch="feat/x", **fields):
    core.save_json(runs.run_dir(card) / "run.json", {
        "card": card, "repo": "o/r", "branch": branch, "base": "main", "kind": track.KIND, "nonce": "n", "worktree": str(wt),
        "launch": {"clone": "/c", "branch": branch, "base": "main", "path": str(wt)}, **fields})
    track.session_dir(card).mkdir(parents=True, exist_ok=True)
    git_dir = runs.run_dir(card) / "gitdir"
    core.save_json(git_dir / core.CARD_FILE, {"card": card})
    (git_dir / "gitdir").write_text(f"{wt}/.git\n")
    (git_dir / "muster-card.nonce").write_text("n")
    return runs.load(card)


def saved_pr(card=CARD):
    return json.loads((runs.run_dir(card) / "pr.json").read_text())


def session(name, state="working", age=1000, address=None, card=CARD, gone=False, **more):
    core.save_json(track.session_dir(card) / f"{name}.json", {
        "state": state, "at": NOW - age, "agent": "claude", "address": address, "ask": None, "gone": gone, **more})


def card_on_board(name="x"):
    """An id of the shape the engine draws."""
    return runs.new_id()


@pytest.fixture
def run(home, monkeypatch):
    return make(CARD, home)


def test_no_pull_request(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh())
    assert track.read_pr(run, NOW) == ({"at": NOW, "state": "none"}, 1)
    assert saved_pr() == {"at": NOW, "state": "none"}


def test_draft_counts_tasks(run, monkeypatch):
    gh = Gh([pull(4, isDraft=True, body="- [x] T1\n- [ ] T2\ntext")])
    monkeypatch.setattr(core, "run", gh)
    assert track.read_pr(run, NOW)[0] == {"at": NOW, "state": "draft", "number": 4, "url": "https://github.com/o/r/pull/4",
                                         "head": "h4", "done": 1, "total": 2}


@pytest.mark.parametrize("prs,state,number", [
    ([pull(3)], "ready", 3), ([pull(3, "MERGED")], "merged", 3), ([pull(3, "CLOSED")], "closed", 3),
    ([pull(5, "MERGED"), pull(3), pull(6, "CLOSED")], "ready", 3),
    ([pull(5, "MERGED"), pull(6, "CLOSED")], "merged", 5), ([pull(3, "MERGED"), pull(7, "CLOSED")], "merged", 3),
    ([pull(2, "CLOSED"), pull(6, "CLOSED")], "closed", 6),
    ([pull(3, isCrossRepository=True), pull(4, baseRefName="dev"), pull(5, headRefName="feat/y")], "none", None)])
def test_which_pull_request_counts(run, monkeypatch, prs, state, number):
    monkeypatch.setattr(core, "run", Gh(prs))
    got = track.read_pr(run, NOW)[0]
    assert (got["state"], got.get("number")) == (state, number)


def test_a_fresh_reading_asks_nothing_unless_forced(run, monkeypatch):
    gh = Gh([pull(3)])
    monkeypatch.setattr(core, "run", gh)
    track.read_pr(run, NOW)
    assert track.read_pr(run, NOW + 100)[1] == 0 and gh.calls == 1
    assert track.read_pr(run, NOW + 100, force=True)[1] == 1 and gh.calls == 2
    assert track.read_pr(run, NOW + 100 + decisions.CHECKS_OLD)[1] == 1


def test_a_young_merged_reading_is_not_read_again(run, monkeypatch):
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    track.read_pr(run, NOW)
    assert track.read_pr(run, NOW + 100) == (saved_pr(), 0) and gh.calls == 1


def test_an_old_merged_reading_is_not_read_once_the_worktree_is_gone(home, monkeypatch):
    run = make(CARD, home / "gone")
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    track.read_pr(run, NOW)
    assert track.read_pr(run, NOW + decisions.CHECKS_OLD) == (saved_pr(), 0) and gh.calls == 1


def test_an_old_merged_reading_sees_a_new_pull_request(run, monkeypatch):
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    assert track.read_pr(run, NOW)[0]["state"] == "merged"
    gh.prs = [pull(3, "MERGED"), pull(7, isDraft=True)]
    got, asked = track.read_pr(run, NOW + decisions.CHECKS_OLD)
    assert (got["state"], got["number"], asked) == ("draft", 7, 1) and gh.calls == 2


@pytest.mark.parametrize("worktree", ["", None])
def test_a_run_with_no_worktree_is_retained(home, monkeypatch, worktree):
    card = card_on_board()
    make(card, home, worktree=worktree)
    core.save_json(runs.run_dir(card) / "run.json", {**runs.load(card), "worktree": worktree})
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    assert "retired" not in runs.load(card)


def test_no_github_answers_from_the_file(run, monkeypatch):
    gh = Gh([pull(3)])
    monkeypatch.setattr(core, "run", gh)
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    assert track.read_pr(run, NOW) == ({"state": "none"}, 0) and gh.calls == 0


def test_a_failed_read_keeps_the_old_reading(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh([pull(3)]))
    track.read_pr(run, NOW)
    gh = Gh(fail=True)
    monkeypatch.setattr(core, "run", gh)
    got, asked = track.read_pr(run, NOW + 500)
    assert asked == 1 and got["state"] == "ready" and saved_pr()["tried"] == NOW + 500
    assert track.read_pr(run, NOW + 600)[1] == 0 and gh.calls == 1


def a_young_draft(card):
    """A saved reading the sweep still calls fresh; the time it was saved at is returned."""
    before = time.time()
    core.save_json(runs.run_dir(card) / "pr.json", {"at": before - 60, "state": "draft", "number": 7, "url": "u",
                                                    "head": "h", "done": 0, "total": 0})
    return before


def test_a_stop_reads_the_pull_request_at_once(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh([pull(7)]))
    before = a_young_draft(CARD)
    track.read_at_stop(CARD)
    assert track.pr_of(CARD)["state"] == "ready" and track.pr_of(CARD)["at"] >= before


def test_a_stop_whose_read_fails_changes_no_state(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh(fail=True))
    before = a_young_draft(CARD)
    assert track.read_at_stop(CARD) is None
    assert track.pr_of(CARD)["state"] == "draft" and track.pr_of(CARD)["tried"] >= before


def test_an_older_read_that_ends_late_keeps_the_newer_reading(run, monkeypatch):
    before = a_young_draft(CARD)
    newer = {"at": before + 5, "state": "ready", "number": 7, "url": "u", "head": "h2", "done": 0, "total": 0}

    def slow(*args, **kw):  # a Stop's read ends while this one waits for GitHub
        core.save_json(runs.run_dir(CARD) / "pr.json", newer)
        return Gh([pull(7, isDraft=True)])(*args, **kw)

    monkeypatch.setattr(core, "run", slow)
    assert track.read_pr(run, before, force=True) == (newer, 1)
    assert track.pr_of(CARD) == newer


@pytest.mark.parametrize("late_fails,newer_fails", [(False, False), (True, False), (False, True), (True, True)])
def test_late_read_preserves_newer_success_or_attempt(run, monkeypatch, late_fails, newer_fails):
    def slow(*args, **kw):
        asks(monkeypatch, [pull(7, "MERGED")], fail=newer_fails)
        track.read_pr(run, NOW + 1, force=True)
        return Gh([pull(3)], fail=late_fails)(*args, **kw)

    monkeypatch.setattr(core, "run", slow)
    got, asked = track.read_pr(run, NOW, force=True)
    assert asked and got == saved_pr()
    if newer_fails:
        assert got["tried"] == NOW + 1
        assert got.get("at") == (None if late_fails else NOW)
    else:
        assert got["at"] == NOW + 1 and got["number"] == 7 and "tried" not in got


def test_archive_waits_out_a_read_that_holds_the_run(run, monkeypatch):
    asks(monkeypatch)
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    held, let_go = threading.Event(), threading.Event()

    def reads():
        with launcher.launch_lock(runs.run_dir(CARD)):
            held.set()
            let_go.wait(5)

    reader = threading.Thread(target=reads)
    reader.start()
    assert held.wait(5)
    threading.Timer(0.5, let_go.set).start()
    assert inbox.archive(argparse.Namespace(card=CARD)) == 0
    reader.join()
    assert runs.load(CARD)["retired"]["archived"] is True


def merged(number):
    return {"number": number, "url": f"https://github.com/o/r/pull/{number}"}


@pytest.mark.parametrize("prs,state,last", [
    ([pull(5), pull(3, "MERGED")], "ready", 3),
    ([pull(3, "MERGED")], "merged", 3),
    ([pull(3, "MERGED", mergedAt="2026-01-02T00:00:00Z"), pull(7, "MERGED", mergedAt="2026-01-01T00:00:00Z")], "merged", 3),
    ([pull(3, "MERGED", mergedAt="2026-01-01T00:00:00Z"), pull(7, "MERGED", mergedAt="2026-01-02T00:00:00Z")], "merged", 7)])
def test_the_reading_names_the_newest_merged_pull_request(run, monkeypatch, prs, state, last):
    monkeypatch.setattr(core, "run", Gh(prs))
    got = track.read_pr(run, NOW)[0]
    assert got["state"] == state and got["last_merged"] == merged(last)


@pytest.mark.parametrize("prs", [[], [pull(4, isDraft=True)], [pull(3, "CLOSED")]])
def test_no_merged_pull_request_leaves_out_last_merged(run, monkeypatch, prs):
    monkeypatch.setattr(core, "run", Gh(prs))
    assert "last_merged" not in track.read_pr(run, NOW)[0]


def test_a_merged_pull_request_from_before_the_run_is_not_last_merged(home, monkeypatch):
    run = make(CARD, home, made=NOW)
    monkeypatch.setattr(core, "run", Gh([pull(3, "MERGED", closedAt="1970-01-01T00:00:00Z")]))
    assert "last_merged" not in track.read_pr(run, NOW)[0]


def test_a_failed_read_and_reread_keep_last_merged(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh([pull(5), pull(3, "MERGED")]))
    track.read_pr(run, NOW)
    monkeypatch.setattr(core, "run", Gh(fail=True))
    assert track.read_pr(run, NOW + 500)[0]["last_merged"] == merged(3)
    track.reread(CARD)
    assert saved_pr()["last_merged"] == merged(3)


def test_merged_of(home):
    assert track.merged_of({"state": "ready", "number": 5, "last_merged": merged(3)}) == merged(3)
    assert track.merged_of({"state": "merged", "number": 3, "url": "u"}) == {"number": 3, "url": "u"}
    assert track.merged_of({"state": "ready", "number": 5, "url": "u"}) is None
    assert track.merged_of({"state": "none"}) is None


class Mux:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.calls = answer, fail, []

    def agent(self, pane):
        self.calls.append(pane)
        if self.fail:
            raise core.CommandError("orca: no")
        return self.answer


def sweep_with(monkeypatch, mux):
    monkeypatch.setattr(core, "run", Gh())
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    track.sweep(NOW)


ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


@pytest.mark.parametrize("state", ["working", "asking", "stopped"])
def test_a_quiet_session_whose_agent_is_gone_is_marked(run, monkeypatch, state):
    session("a", state, 900, ADDRESS)
    mux = Mux(None)
    sweep_with(monkeypatch, mux)
    assert mux.calls == ["t1"] and track.sessions(CARD)[0]["gone"] is True


@pytest.mark.parametrize("older", [{}, {"ended": True, "pid": 4242, "started": "then"}])
def test_dead_quiet_worker_gives_way_to_a_present_session(run, monkeypatch, older):
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    session("a", "stopped", 2000, session="older", **older)
    session("b", "working", track.QUIET, ADDRESS, session="newer")
    assert track.answer(run, NOW)["state"] == "quiet"
    sweep_with(monkeypatch, Mux(None))
    assert {s["session"]: s["gone"] for s in track.sessions(CARD)} == {"older": False, "newer": True}
    assert track.answer(run, NOW)["state"] == "waiting"


def test_a_stopped_session_whose_agent_is_gone_is_marked_at_once_and_reads_ended(run, monkeypatch):
    """The agent stopped, then the person ended its chat: no event is still to come, so there is nothing to wait for.
    The row then says the session ended, and takes no Reply."""
    session("a", "stopped", 5, ADDRESS)
    mux = Mux(None)
    sweep_with(monkeypatch, mux)
    assert mux.calls == ["t1"] and track.sessions(CARD)[0]["gone"] is True
    rec = runs.load(CARD)
    assert track.answer(rec, NOW)["state"] == "ended-session" and track.reply_to(rec, NOW) is None


@pytest.mark.parametrize("state, age, up, gone", [
    ("stopped", 5, False, True), ("working", 1000, False, True), ("working", 5, False, False),
    ("stopped", 5, True, False)])  # after /clear the session ended, and its process lives on
def test_a_session_in_no_multiplexer_is_gone_when_its_process_is(run, monkeypatch, state, age, up, gone):
    """The Claude desktop app has no terminal to ask: the run read "waiting" for good, and Home offered no Archive."""
    monkeypatch.setattr(os, "kill", killed_without_error if up else killed_no_process)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    session("a", state, age, None, session="s1", pid=4242, started="then", ended=state == "stopped")
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is gone
    assert (track.answer(runs.load(CARD), NOW)["state"] == "ended-session") is gone


@pytest.mark.parametrize("answers", [[None, None], [None, "then"]])
@pytest.mark.parametrize("state", ["working", "stopped"])
def test_a_failed_ps_ends_no_session_in_no_multiplexer(run, monkeypatch, state, answers):
    answers = list(answers)  # the parameter is shared
    monkeypatch.setattr(track, "start_time", lambda pid: answers.pop(0))
    session("a", state, 1000, None, session="s1", pid=os.getpid(), started="then")
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is False


def test_a_session_with_no_address_and_no_process_id_keeps_its_mark(run, monkeypatch):
    session("a", "stopped", 5, None, session="s1")
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is False


def log_lines(card=CARD):
    return [json.loads(line) for line in (runs.run_dir(card) / "prompt-seen.jsonl").read_text().splitlines()]


def test_a_session_marked_gone_ends_its_wait_in_the_event_log(run, monkeypatch):
    """#857: a session that ended its turn and was then killed sends no SessionEnd. The mark writes the end line, once, so
    the activity of the run stops reading as a wait for the person while a newer session works."""
    from muster import progress

    launcher.append_receipt(runs.run_dir(CARD), {"event": "stop"}, {"session_id": "s1"}, NOW - 1000)
    session("a", "stopped", 1000, ADDRESS, session="s1", pid=4242, started="then")
    monkeypatch.setattr(os, "kill", killed_no_process)
    sweep_with(monkeypatch, Mux({"agent": "claude"}))  # a newer agent is in the pane: the process of this one is gone
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is True
    assert log_lines()[1:] == [{"ended": True, "at": NOW, "session": "s1"}]
    assert progress.history(CARD, NOW + 900, full_access=True)["waiting"][-2:] == [0, 0]


def test_a_mark_taken_back_opens_the_wait_again(run, monkeypatch):
    monkeypatch.setattr(os, "kill", killed_no_process)
    session("a", "stopped", 5, ADDRESS, session="s1", pid=4242, started="then")
    sweep_with(monkeypatch, Mux(None))
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert log_lines() == [{"ended": True, "at": NOW, "session": "s1"}, {"event": "stop", "at": NOW, "session": "s1"}]


def journal_lines(kind):
    path = runs.run_dir(CARD) / "journal.jsonl"
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    return [line for line in lines if line["kind"] == kind]


def gone_lines():
    return journal_lines("gone")


def test_the_journal_has_each_mark_set_and_taken_back(run, monkeypatch):
    monkeypatch.setattr(os, "kill", killed_no_process)
    session("a", "stopped", 5, ADDRESS, session="s1", pid=4242, started="then")
    sweep_with(monkeypatch, Mux(None))
    was_set = {"kind": "gone", "at": NOW, "session": "s1", "gone": True, "why": ["pid-dead"], "by": "sweep"}
    assert gone_lines() == [was_set]
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert gone_lines() == [was_set, {**was_set, "gone": False, "why": []}]


def killed_without_error(pid, signal):
    return None


def killed_no_process(pid, signal):
    raise ProcessLookupError


@pytest.mark.parametrize("kill,seen,why", [
    (killed_no_process, None, "pid-dead"),
    (killed_without_error, "later", "pid-reused")])
def test_the_journal_says_why_a_process_reads_not_alive(run, monkeypatch, kill, seen, why):
    monkeypatch.setattr(track.os, "kill", kill)
    monkeypatch.setattr(track, "start_time", lambda pid: seen)
    session("a", "stopped", 5, ADDRESS, session="s1", pid=4242, started="then")
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert [line["why"] for line in gone_lines()] == [[why]]


def test_the_journal_says_when_the_session_does_not_own_the_track(run, monkeypatch):
    session("a", "stopped", 5, ADDRESS, session="s1", native_track=True)
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert [line["why"] for line in gone_lines()] == [["owner"]]


def test_an_unchanged_mark_writes_no_second_line(run, monkeypatch):
    session("a", "stopped", 5, ADDRESS, session="s1")
    sweep_with(monkeypatch, Mux(None))
    sweep_with(monkeypatch, Mux(None))
    assert len(gone_lines()) == 1


def test_a_journal_that_cannot_be_written_leaves_the_mark(run, monkeypatch):
    (runs.run_dir(CARD) / "journal.jsonl").mkdir()
    session("a", "stopped", 5, ADDRESS, session="s1")
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is True
    assert log_lines() == [{"ended": True, "at": NOW, "session": "s1"}]


@pytest.mark.parametrize("more", [{"ended": True}, {"helpers": 1}, {"commands": 1}])
def test_a_mark_taken_back_opens_no_wait_that_was_not_open(run, monkeypatch, more):
    """A session that ended by itself (its process lives on after /clear) waits for nobody, and a Stop that left helpers
    or background commands running opened no wait."""
    monkeypatch.setattr(os, "kill", killed_no_process)
    session("a", "stopped", 5, ADDRESS, session="s1", pid=4242, started="then", **more)
    sweep_with(monkeypatch, Mux(None))
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is False
    lines = log_lines() if (runs.run_dir(CARD) / "prompt-seen.jsonl").exists() else []
    assert lines == ([] if "ended" in more else [{"ended": True, "at": NOW, "session": "s1"}])


def test_a_stopped_session_marked_gone_is_taken_back_when_its_agent_answers_again(run, monkeypatch):
    """A multiplexer that did not list a live agent for one sweep (a pane that restarts) must not end the run's row for
    good: no event comes from an agent that waits at its prompt."""
    monkeypatch.setattr(os, "kill", killed_no_process)
    session("a", "stopped", 5, ADDRESS, pid=4242, started="then")
    sweep_with(monkeypatch, Mux(None))
    assert track.answer(runs.load(CARD), NOW)["state"] == "ended-session"
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    rec = runs.load(CARD)
    assert track.sessions(CARD)[0]["gone"] is False and track.answer(rec, NOW)["state"] == "waiting"
    assert track.reply_to(rec, NOW) is not None


def test_a_later_agent_in_the_pane_never_takes_an_ended_session_back(run, monkeypatch):
    """The pane answers, but with another agent: the session's own process is over, so the run still reads ended and
    takes no Reply (a Reply would reach the later agent). The same holds for a session whose process is not known."""
    monkeypatch.setattr(os, "kill", killed_no_process)
    session("a", "stopped", 5, ADDRESS, pid=4242, started="then")
    mux = Mux({"agent": "claude"})
    sweep_with(monkeypatch, mux)  # the dead process alone marks it, whatever the pane holds
    rec = runs.load(CARD)
    assert track.sessions(CARD)[0]["gone"] is True and track.answer(rec, NOW)["state"] == "ended-session"
    sweep_with(monkeypatch, mux)
    assert track.sessions(CARD)[0]["gone"] is True and track.reply_to(rec, NOW) is None
    session("a", "stopped", 5, ADDRESS, gone=True)  # no pid (Codex, an older file): the mark is one way
    mux = Mux({"agent": "codex"})
    sweep_with(monkeypatch, mux)
    assert mux.calls == [] and track.sessions(CARD)[0]["gone"] is True and track.reply_to(rec, NOW) is None


@pytest.mark.parametrize("state", ["working", "asking"])
def test_a_crashed_session_marked_gone_is_not_asked_again(run, monkeypatch, state):
    """Its state is from before the crash: only a prompt in that session takes the mark back (hooked)."""
    session("a", state, 5000, ADDRESS, gone=True)
    mux = Mux({"agent": "claude"})
    sweep_with(monkeypatch, mux)
    assert mux.calls == [] and track.sessions(CARD)[0]["gone"] is True


def test_a_stopped_session_whose_agent_is_there_stays(run, monkeypatch):
    session("a", "stopped", 5, ADDRESS)
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is False and track.answer(runs.load(CARD), NOW)["state"] == "waiting"


def test_sessions_that_stay(run, monkeypatch):
    session("a", "working", 900, ADDRESS)
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is False


def test_no_address_or_young_or_error_means_no_change(run, monkeypatch):
    session("a", "working", 5000, None)
    session("b", "working", 899, ADDRESS)
    mux = Mux()
    sweep_with(monkeypatch, mux)
    assert mux.calls == [] and not any(s["gone"] for s in track.sessions(CARD))
    session("c", "working", 5000, ADDRESS)
    sweep_with(monkeypatch, Mux(fail=True))
    assert not any(s["gone"] for s in track.sessions(CARD))


def state_line(at=NOW):
    got = track.answer(runs.load(CARD), at)
    return {"kind": "state", "at": at, "state": got["state"], "actor": got["actor"]}


@pytest.mark.parametrize("age", [None, 299, 300])
def test_inactive_closed_pr_and_last_flush(run, monkeypatch, age):
    session("a", "stopped", 500)
    monkeypatch.setattr(core, "run", Gh([pull(3, "CLOSED")]))
    monkeypatch.setattr(status, "commit_times", lambda run: [])
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)
    track.sweep(NOW)
    before = journal_lines("state")
    if age is not None:
        lock = runs.runs_dir() / "flush.lock"
        lock.touch()
        os.utime(lock, (NOW - age, NOW - age))
    [row] = status.snapshot(NOW)["runs"]
    assert row["state"] == "waiting" and before == journal_lines("state")
    for key in ("text", "why"):
        assert "stopped" in row[key] and "PR #3 closed" in row[key]
        assert ("muster flush" in row[key]) == (age == 300)


@pytest.mark.parametrize("failure", ["deadline", "timeout", "exit"])
def test_git_failure_then_recovery(run, monkeypatch, failure):
    def fail(*args):
        if failure == "exit":
            raise core.CommandError()
        with core.limited(deadline=0 if failure == "deadline" else None):
            core.run(["sleep", "1"], timeout=0)

    with monkeypatch.context() as patch:
        patch.setattr(track, "git_path", fail)
        assert track.worktree_presence(run) == ("unavailable" if failure == "exit" else "unknown")
    assert track.worktree_presence(run) == "available"


def test_the_journal_has_each_change_of_row_state(run, monkeypatch):
    session("a", "stopped", 5, None, session="s1")
    sweep_with(monkeypatch, Mux(None))
    first = state_line()
    sweep_with(monkeypatch, Mux(None))
    assert first["state"] == "waiting" and journal_lines("state") == [first]
    session("a", "working", 5, None, session="s1")
    sweep_with(monkeypatch, Mux(None))
    assert state_line()["state"] == "working" and journal_lines("state") == [first, state_line()]


def test_the_journal_has_each_change_of_pr_reading(run, monkeypatch):
    monkeypatch.setattr(decisions, "read_checks", lambda *a, **k: None)
    monkeypatch.setattr(core, "run", Gh([pull(3)]))
    track.sweep(NOW)
    reading = {"state": "ready", "number": 3, "url": "https://github.com/o/r/pull/3", "head": "h3", "done": 0, "total": 0,
               "last_merged": None}
    opened = {"kind": "pr", "at": NOW, "reading": reading}
    assert journal_lines("pr") == [opened]
    track.sweep(NOW + decisions.CHECKS_OLD)  # read again: only `at` moved
    monkeypatch.setattr(core, "run", Gh(fail=True))
    track.sweep(NOW + 2 * decisions.CHECKS_OLD)  # a failed read: only `tried` moved
    assert saved_pr()["tried"] == NOW + 2 * decisions.CHECKS_OLD and journal_lines("pr") == [opened]
    monkeypatch.setattr(core, "run", Gh([pull(3, "MERGED")]))
    track.sweep(NOW + 3 * decisions.CHECKS_OLD)
    assert [(line["at"], line["reading"]["state"]) for line in journal_lines("pr")] == [
        (NOW, "ready"), (NOW + 3 * decisions.CHECKS_OLD, "merged")]


def test_a_run_with_no_pull_request_logs_none(run, monkeypatch):
    session("a", "stopped", 5, None, session="s1")
    sweep_with(monkeypatch, Mux(None))
    assert journal_lines("state") and journal_lines("pr") == []


def test_the_state_is_logged_before_a_merge_request_that_fails(run, monkeypatch):
    def ask_merge(*a):
        raise OSError("the request store is busy")

    monkeypatch.setattr(track, "ask_merge", ask_merge)
    monkeypatch.setattr(core, "run", Gh([pull(3)]))
    track.sweep(NOW)
    assert [line["state"] for line in journal_lines("state")] == ["ready"]


def test_the_sweep_that_retires_a_removed_worktree_logs_no_state(home, monkeypatch):
    wt = home / "wt"
    wt.mkdir()
    make(CARD, wt)
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    before = journal_lines("state")
    wt.rmdir()
    track.sweep(NOW)
    assert runs.load(CARD)["retired"]["archived"] is True and len(before) == 1 and journal_lines("state") == before


def test_a_removed_worktree_merged_and_not_released_logs_its_state(settled, monkeypatch):
    asks(monkeypatch, [pull(3, "MERGED")])
    track.sweep(NOW)
    assert [line["state"] for line in journal_lines("state")] == ["not-released"]


def test_a_removed_worktree_held_with_its_row_ended_logs_it_once(deploys, monkeypatch):
    monkeypatch.setattr(core, "run", Gh(fail=True))
    assert not ended() and not ended(NOW + 60)
    assert [(line["at"], line["state"]) for line in journal_lines("state")] == [(NOW, "ended")]


def test_a_status_read_writes_no_journal(run, monkeypatch):
    session("a", "stopped", 5, None, session="s1")
    monkeypatch.setattr(core, "run", Gh([pull(3, isDraft=True)]))
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)  # its git call is not the subject
    monkeypatch.setattr(status, "commit_times", lambda run: [])  # nor is this one
    assert [row["card"] for row in status.snapshot(NOW)["runs"]] == [CARD]
    assert not (runs.run_dir(CARD) / "journal.jsonl").exists()


def retired_lines():
    return [{key: value for key, value in line.items() if key != "at"} for line in journal_lines("retired")]


def all_lines():
    return [json.loads(line) for line in (runs.run_dir(CARD) / "journal.jsonl").read_text().splitlines()]


def test_a_retire_logs_the_row_state_before_it_and_the_live_sessions(run, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    session("b", gone=True)
    session("c", ended=True)
    journal.write(CARD, "state", state="waiting")
    track.end(CARD, "archived by hand")
    assert retired_lines() == [{"kind": "retired", "reason": "archived by hand", "state": "waiting", "live": 0}]
    track.end(CARD, "archived by hand")
    assert len(journal_lines("retired")) == 1


def test_a_retire_with_no_row_state_logged_says_none(run, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    track.end(CARD, "archived by hand")
    assert retired_lines() == [{"kind": "retired", "reason": "archived by hand", "state": None, "live": 0}]


def test_a_merge_saved_before_a_retire_is_logged_before_it(run, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    journal.write(CARD, "pr", reading={"state": "ready"})
    core.save_json(runs.run_dir(CARD) / "pr.json", {"at": NOW, "state": "merged", "number": 3, "url": "u", "head": "h3"})
    track.end(CARD, "archived by hand")
    assert [(line["kind"], (line.get("reading") or {}).get("state")) for line in all_lines()] == [
        ("pr", "ready"), ("pr", "merged"), ("retired", None)]


def test_a_merge_first_read_by_the_retiring_sweep_is_logged_before_the_retire(home, monkeypatch):
    wt = home / "wt"
    wt.mkdir()
    make(CARD, wt)
    monkeypatch.setattr(decisions, "read_checks", lambda *a, **k: None)
    monkeypatch.setattr(core, "run", Gh([pull(3)]))
    track.sweep(NOW)
    monkeypatch.setattr(core, "run", Gh([pull(3, "MERGED")]))
    wt.rmdir()
    track.sweep(NOW + decisions.CHECKS_OLD)
    assert [(line["kind"], (line.get("reading") or {}).get("state")) for line in all_lines()
            if line["kind"] in ("pr", "retired")] == [("pr", "ready"), ("pr", "merged"), ("retired", None)]


def test_a_journal_that_cannot_be_written_leaves_the_retire(run, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    (runs.run_dir(CARD) / "journal.jsonl").mkdir()
    track.end(CARD, "archived by hand")
    assert runs.load(CARD)["retired"]["archived"] is True


def test_a_session_file_that_is_no_object_leaves_the_retire(run, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    track.session_dir(CARD).mkdir(parents=True, exist_ok=True)
    (track.session_dir(CARD) / "z.json").write_text("[]")
    track.end(CARD, "archived by hand")
    assert runs.load(CARD)["retired"]["archived"] is True
    assert retired_lines() == [{"kind": "retired", "reason": "archived by hand", "state": None, "live": None}]


def test_a_run_whose_worktree_is_gone_is_archived(home, monkeypatch):
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    assert runs.load(card)["retired"] == {"reason": "worktree gone", "at": runs.load(card)["retired"]["at"], "archived": True}
    assert status.snapshot(NOW)["runs"] == []


@pytest.fixture
def deploys(home, monkeypatch):
    """A run whose worktree is gone and whose draft was read a moment ago, in a repository that deploys from production."""
    config.settings.update(repos=["o/r=/c@main"], deploy_branch=["o/r=production"])
    make(CARD, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh([pull(3, isDraft=True)]))
    track.read_pr(runs.load(CARD), NOW - 1)


def ended(now=NOW):
    track.sweep(now)
    return bool((runs.load(CARD).get("retired") or {}).get("archived"))


@pytest.mark.parametrize("releases", [False, True])
def test_a_fresh_empty_read_does_not_hide_the_last_merge(home, monkeypatch, releases):
    if releases:
        config.settings.update(repos=["o/r=/c@main"], deploy_branch=["o/r=production"])
    wt = home / "wt"
    wt.mkdir()
    run = make(CARD, wt)
    asks(monkeypatch)
    track.read_pr(run, NOW - 1)
    wt.rmdir()
    gh = asks(monkeypatch, [pull(3, "MERGED")])
    assert ended() is not releases
    assert gh.calls == 1 and saved_pr()["state"] == "merged"
    assert [line["reading"]["state"] for line in journal_lines("pr")] == ["merged"]
    if not releases:
        assert all_lines()[-1]["kind"] == "retired"


def test_a_status_read_after_the_sweep_started_cannot_hide_a_merge(home, monkeypatch):
    wt = home / "wt"
    wt.mkdir()
    run = make(CARD, wt)
    asks(monkeypatch)
    track.read_pr(run, NOW + 1)  # status while the sweep looks at an earlier run
    wt.rmdir()
    gh = asks(monkeypatch, [pull(3, "MERGED")])
    assert not ended(NOW) and gh.calls == 1
    assert saved_pr() == {"at": NOW + 1, "state": "none"}
    assert ended(NOW + 2) and gh.calls == 2
    assert [line["reading"]["state"] for line in journal_lines("pr")] == ["merged"]


def test_failed_first_read_is_only_tried_once_per_sweep(home, monkeypatch):
    make(CARD, home / "nowhere")
    gh = asks(monkeypatch, fail=True)
    assert not ended() and gh.calls == 1
    gh.fail = False
    assert ended(NOW + 1) and gh.calls == 2


def test_a_merge_directly_before_the_worktree_went_is_read_and_keeps_the_run(deploys, monkeypatch):
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    assert not ended() and saved_pr()["state"] == "merged" and gh.calls == 1
    assert not ended(NOW + 60) and gh.calls == 1  # merged is final: it waits for the release pass, and asks GitHub nothing
    rec = release.load("o/r")
    rec["changes"] = [{"card": CARD, "number": 3, "sha": "c3", "state": "unreleased"}]
    core.save_json(release.path("o/r"), rec)
    assert ended(NOW + 120) and gh.calls == 2  # settled: GitHub is read once more before the run is retired


def test_a_read_that_fails_keeps_the_run_until_one_works(deploys, monkeypatch):
    monkeypatch.setattr(core, "run", Gh(fail=True))
    assert not ended() and not ended(NOW + 60)
    monkeypatch.setattr(core, "run", Gh([pull(3, isDraft=True)]))
    assert ended(NOW + 120)  # it is a draft still: the run ends as before


@pytest.mark.parametrize("settings", [{"deploy_branch": []}, {"release_rule": ["o/r=never"]}])
def test_a_repository_that_never_releases_waits_for_a_final_read(deploys, monkeypatch, settings):
    config.settings.update(settings)
    gh = Gh(fail=True)
    monkeypatch.setattr(core, "run", gh)
    assert not ended() and gh.calls == 1
    gh.fail = False
    assert ended(NOW + 60) and gh.calls == 2


def change(state, number=3):
    rec = release.load("o/r")
    rec["changes"] = [{"card": CARD, "number": number, "sha": f"c{number}", "state": state}]
    core.save_json(release.path("o/r"), rec)


@pytest.fixture
def settled(deploys, monkeypatch):
    """The same run, with merged #3 as its reading and the release of #3 settled."""
    monkeypatch.setattr(core, "run", Gh([pull(3, "MERGED")]))
    track.read_pr(runs.load(CARD), NOW - 1, force=True)
    assert saved_pr()["number"] == 3
    change("unreleased")


def asks(monkeypatch, *args, **kw):
    gh = Gh(*args, **kw)
    monkeypatch.setattr(core, "run", gh)
    return gh


def test_a_pull_request_merged_after_the_last_read_keeps_the_run(settled, monkeypatch):
    """Issue #592: #9 opened and merged after the reading that says #3 is merged, and then the worktree went."""
    gh = asks(monkeypatch, [pull(3, "MERGED"), pull(9, "MERGED")])
    assert not ended() and saved_pr()["number"] == 9 and gh.calls == 1


def test_a_settled_run_is_retired_after_one_more_read(settled, monkeypatch):
    gh = asks(monkeypatch, [pull(3, "MERGED")])
    assert ended() and gh.calls == 1


def test_a_settled_run_stays_while_github_cannot_be_read(settled, monkeypatch):
    asks(monkeypatch, fail=True)
    assert not ended() and saved_pr()["number"] == 3
    asks(monkeypatch, [pull(3, "MERGED")])
    assert ended(NOW + 60)


@pytest.mark.parametrize("settings", [{"deploy_branch": []}, {"release_rule": ["o/r=never"]}])
def test_a_merged_run_of_a_repository_that_never_releases_waits_for_a_final_read(settled, monkeypatch, settings):
    config.settings.update(settings)
    gh = asks(monkeypatch, fail=True)
    assert not ended() and gh.calls == 1
    gh.fail = False
    assert ended(NOW + 60) and gh.calls == 2


def test_a_run_whose_release_is_not_settled_asks_github_nothing(settled, monkeypatch):
    change("asked")
    gh = asks(monkeypatch, fail=True)
    assert not ended() and gh.calls == 0


def test_with_github_off_a_settled_run_is_retired_by_its_reading(settled, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    gh = asks(monkeypatch, fail=True)
    assert ended() and gh.calls == 0


def two_runs(home, other, branch="feat/x", repo="o/r"):
    """CARD made at 100, and a second run with its worktree and a fresh reading, made at `other`."""
    make(CARD, home / "nowhere", made=100)
    make("t_fa2", home, branch, made=other, repo=repo)
    core.save_json(runs.run_dir("t_fa2") / "pr.json", {"at": NOW, "state": "none"})


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize("reading", ["merged", "draft"])
@pytest.mark.parametrize("archived", [False, True], ids=["younger-lives", "younger-archived"])
@pytest.mark.parametrize("at, older", [(150, True), (200, False), (250, False)])
def test_a_pull_request_is_the_run_s_that_the_branch_had_when_it_merged(home, request, monkeypatch, reading, archived, at, older):
    """Two runs of one branch, made at 100 and 200: #9 merged `at`, and one of them takes it in, never both (#595)."""
    request.getfixturevalue("settled" if reading == "merged" else "deploys")
    two_runs(home, 200, repo="O/R")
    if archived:
        core.save_json(runs.run_dir("t_fa2") / "run.json",
                       {**runs.load("t_fa2"), "retired": {"reason": "worktree gone", "archived": True}})
    asks(monkeypatch, [pull(3, "MERGED", closedAt=stamp(120), mergedAt=stamp(120)),
                       pull(9, "MERGED", closedAt=stamp(at), mergedAt=stamp(at))])
    ended()
    assert saved_pr()["number"] == saved_pr()["last_merged"]["number"] == (9 if older else 3)
    young = {**runs.load("t_fa2"), "repo": "o/r"}  # the fake GitHub knows the repository by this name only
    assert track.read_pr(young, NOW + 900, force=True)[0].get("number") == (None if older else 9)


def test_an_open_pull_request_is_the_youngest_run_s(home, deploys, monkeypatch):
    two_runs(home, 200)
    asks(monkeypatch, [pull(9)])
    assert track.read_pr(runs.load(CARD), NOW, force=True)[0]["state"] == "none"
    assert track.read_pr(runs.load("t_fa2"), NOW + 900, force=True)[0]["number"] == 9


@pytest.mark.parametrize("other, branch, repo", [(50, "feat/x", "o/r"), (100, "feat/x", "o/r"), (200, "feat/y", "o/r"),
                                                 (200, "feat/x", "o/other")])
def test_a_run_that_is_not_a_younger_one_of_the_branch_changes_nothing(home, settled, monkeypatch, other, branch, repo):
    two_runs(home, other, branch, repo)
    gh = asks(monkeypatch, [pull(3, "MERGED"), pull(9, "MERGED")])
    assert not ended() and gh.calls == 1 and saved_pr()["number"] == 9


def test_a_failed_end_is_tried_again(home, monkeypatch):
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    real, tries = inbox.end_asks, []

    def end_asks(*a, **k):
        tries.append(a)
        if len(tries) == 1:
            raise OSError("the request store is busy")
        return real(*a, **k)
    monkeypatch.setattr(inbox, "end_asks", end_asks)
    track.sweep(NOW)
    assert "archived" not in runs.load(card)["retired"]
    track.sweep(NOW)
    assert runs.load(card)["retired"]["archived"] is True


def test_an_old_run_whose_card_was_archived_by_hand_ends_once(home, monkeypatch):
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    run = make("t_0000fa01", home)
    stored.old_card("t_0000fa01", "archived")
    track.carry("t_0000fa01", run)
    got = runs.load("t_0000fa01")
    assert got["retired"]["reason"] == "archived by hand" and got["retired"]["archived"] is True
    assert got["carried"] is True and "t_0000fa01" not in [c for c, _ in track.records()]
    assert adhoc.branch_holder("o/r", "feat/x") is None


def test_an_old_run_with_a_live_card_or_none_is_carried_and_stays(home):
    stored.old_card("t_0000fa02", "ready")
    for card, branch in (("t_0000fa02", "feat/x"), ("t_0000fa03", "feat/y")):  # the second has no card file
        track.carry(card, make(card, home, branch=branch))
        assert runs.load(card)["carried"] is True and "retired" not in runs.load(card)


def test_an_old_card_that_cannot_be_read_writes_nothing(home, monkeypatch):
    make("t_0000fa04", home)

    def busy(card):
        raise OSError("busy")
    monkeypatch.setattr(carries, "left", busy)
    with pytest.raises(OSError):
        track.carry("t_0000fa04", runs.load("t_0000fa04"))
    assert "carried" not in runs.load("t_0000fa04")


def test_one_broken_run_does_not_stop_the_next(home, monkeypatch):
    (runs.run_dir("t_bad")).mkdir(parents=True)
    (runs.run_dir("t_bad") / "run.json").write_text("{")
    make("t_bad2", home / "nowhere", branch=None)
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    assert runs.load(card)["retired"]["archived"] is True


def test_status_asks_github_at_most_once_for_everything(home, monkeypatch):
    for card in ("t_a", "t_b"):
        make(card, home)
    gh = Gh([pull(3)])
    monkeypatch.setattr(core, "run", gh)
    monkeypatch.setattr(multiplexers, "get", lambda name: pytest.fail("status asks no multiplexer"))
    track.fill(NOW, decisions.CHECKS_MOST)
    assert gh.calls == 1
    track.fill(NOW, 0)
    assert gh.calls == 1
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)  # its git call is not the subject
    monkeypatch.setattr(status, "commit_times", lambda run: [])  # nor is this one
    status.snapshot(NOW + 1000)
    assert gh.calls == 2


def test_flush_runs_the_track_sweep(standalone_home, monkeypatch):
    config.load_file()
    seen = []
    monkeypatch.setattr(track, "sweep", lambda: seen.append(1))
    runs.flush()
    assert seen == [1]


def test_cleanup_leaves_a_full_access_run(home, monkeypatch):
    wt = home / "wt"
    wt.mkdir()
    make(CARD, wt)
    cleanup.run_once(dry=False)
    assert wt.is_dir() and (runs.run_dir(CARD) / "run.json").is_file() and "retired" not in runs.load(CARD)


def test_expected_unknown_session_observations_preserve_state_without_log_spam(run, monkeypatch):
    address = {"multiplexer": "orca", "pane": "term_old"}
    session("a", "stopped", 5000, address)
    logs = []
    monkeypatch.setattr(runs, "log", logs.append)

    class UnknownMux(Mux):
        def agent(self, pane):
            raise multiplexers.Unknown("orca: hidden")

    for _ in range(3):
        sweep_with(monkeypatch, UnknownMux())
        assert track.sessions(CARD)[0]["gone"] is False
    assert not any("session check" in log for log in logs)
    sweep_with(monkeypatch, Mux(fail=True))
    assert any("session check" in log for log in logs)
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is False
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is True
    sweep_with(monkeypatch, UnknownMux())
    assert track.sessions(CARD)[0]["gone"] is True


def test_raw_orca_handle_can_change_while_the_original_process_survives(run, monkeypatch):
    address = {"multiplexer": "orca", "pane": "term_old"}
    session("a", "stopped", 5000, address, pid=4242, started="then")
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is False
    monkeypatch.setattr(os, "kill", killed_no_process)
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"] is True


@pytest.mark.parametrize("state", ["working", "asking"])
def test_live_raw_orca_session_survives_restart_and_reattachment(run, tmp_path, monkeypatch, state):
    from tests.fake_orca import OrcaWorld

    world = OrcaWorld(tmp_path)
    handle = world.terminal(f"repo::{tmp_path}", str(tmp_path), "run-x")
    world.claude(handle, "working")
    pid = world.terminals[handle]["agent_pid"]
    session("a", state, 5000, {"multiplexer": "orca", "pane": handle}, pid=pid, started="then")
    monkeypatch.setattr(core, "run", lambda argv, **kw: world.handle(argv))
    monkeypatch.setattr(os, "kill", lambda pid, sig: None if pid in world.procs else killed_no_process(pid, sig))
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    path = track.session_dir(CARD) / "a.json"
    world.restart()
    track.gone(CARD, path, NOW)
    assert not track.sessions(CARD)[0]["gone"]
    world.adopt()
    track.gone(CARD, path, NOW)
    assert not track.sessions(CARD)[0]["gone"]
    world.close(next(iter(world.terminals)))
    track.gone(CARD, path, NOW)
    assert track.sessions(CARD)[0]["gone"]


def test_unknown_native_owner_does_not_mark_session_gone(run, monkeypatch):
    address = {"multiplexer": "orca", "pane": "term_old"}
    session("a", "stopped", 5000, address)
    path = track.session_dir(CARD) / "a.json"
    saved = json.loads(path.read_text())
    owner = {"pid": 4242, "started": "then"}
    saved.update(agent="claude", native_track=True, native_owner=owner, native_binding_at=1)
    core.save_json(path, saved)
    core.save_json(track.binding_path("orca", "term_old"), {"owner": owner, "card": CARD, "at": 1})
    monkeypatch.setattr(track, "native_owner", lambda *args: (_ for _ in ()).throw(multiplexers.Unknown("hidden")))
    track.gone(CARD, path, NOW)
    assert track.sessions(CARD)[0]["gone"] is False


def test_archive_waits_for_release_and_legacy_carry_retries(settled, monkeypatch):
    change("asked")
    assert inbox.archive(argparse.Namespace(card=CARD)) == 1
    assert "retired" not in runs.load(CARD)
    stored.old_card("t_0000fa02", "archived")
    old = make("t_0000fa02", runs.run_dir(CARD))
    session("a", card=old["card"])
    assert "open-agent" in track.carry(old["card"], old)
    assert runs.load(old["card"]) == old


def test_hook_during_archive_prevents_retirement(run, monkeypatch):
    def check(*args):
        track.hooked(run, "prompt", {"session_id": "s", "prompt": "hello"})
        return False

    monkeypatch.setattr(track, "unsettled", check)
    assert inbox.archive(argparse.Namespace(card=CARD)) == 1
    assert "retired" not in runs.load(CARD)


def test_partial_archive_finishes_before_checking_new_evidence(run, monkeypatch):
    asks(monkeypatch)
    real = inbox.end_asks
    with monkeypatch.context() as patch:
        def fail(card):
            raise OSError("busy")

        patch.setattr(inbox, "end_asks", fail)
        assert inbox.archive(argparse.Namespace(card=CARD)) == 1
    before = runs.load(CARD)["retired"]
    track.hooked(run, "prompt", {"session_id": "late", "prompt": "ignored"})
    assert not track.sessions(CARD)
    session("changed")
    calls = []
    monkeypatch.setattr(inbox, "end_asks", lambda card: calls.append(card) or real(card))
    monkeypatch.setattr(track, "worktree_presence", lambda run: pytest.fail("already retired"))
    assert ended() and ended()
    assert runs.load(CARD)["retired"] == {**before, "archived": True}
    assert len(retired_lines()) == 1 and calls == [CARD]


def test_removed_sessions_end_before_retire_but_unavailable_stays(home, monkeypatch):
    make(CARD, home / "missing")
    session("a", session="s", state="asking", helper_asks={"q": {"at": 1}})
    session("b", gone=True)
    asks(monkeypatch)
    with monkeypatch.context() as patch:
        patch.setattr(track, "worktree_presence", lambda run: "unavailable")
        assert not ended()
        assert not journal_lines("ended")
    assert ended() and ended()
    assert [line["kind"] for line in all_lines() if line["kind"] in ("ended", "retired")] == ["ended", "retired"]
    assert journal_lines("ended")[0]["session"] == "s"
    first = track.sessions(CARD)[0]
    assert first["ended"] and first["state"] == "stopped" and not first.get("helper_asks")
    assert retired_lines()[0]["live"] == 1


@pytest.mark.parametrize("evidence", [{"ended": True, "pid": 42}, {"gone": True, "unknown": True}])
def test_archive_refuses_a_live_process_after_clear_or_uncertain_stop(run, monkeypatch, evidence):
    monkeypatch.setattr(track, "alive", lambda *args: True)
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    session("a", state="stopped", **evidence)
    assert "open-agent" in track.end(CARD, "archived by hand")
    assert "retired" not in runs.load(CARD)


@pytest.mark.parametrize("removed", [False, True])
def test_status_saves_a_merge_between_final_read_and_first_mark(deploys, monkeypatch, removed):
    run = runs.load(CARD)
    gh = asks(monkeypatch)
    previous = track.unsettled

    def check(*args):
        assert not previous(*args)
        gh.prs = [pull(9, "MERGED")]
        track.read_pr(run, args[2] + 1, force=True)
        assert release.awaited(CARD, run["repo"], 9)
        return False

    monkeypatch.setattr(track, "unsettled", check)
    if removed:
        assert not track.retire_removed(CARD, run, NOW, "worktree gone")
    else:
        assert inbox.archive(argparse.Namespace(card=CARD)) == 1
    assert "retired" not in runs.load(CARD)


def test_release_enrolled_while_checking_the_merge_still_holds_retirement(deploys, monkeypatch):
    awaited = release.awaited

    def enroll(*args):
        change("asked")
        return awaited(*args)

    monkeypatch.setattr(release, "awaited", enroll)
    assert track.release_pending(CARD, runs.load(CARD), {"state": "merged", "number": 3, "url": "u"})


def test_live_process_wins_over_missing_pane(run, monkeypatch):
    session("a", "working", 1000, {"multiplexer": "herdr-core", "pane": "term_old"}, pid=4242, started="then")
    monkeypatch.setattr(os, "kill", lambda *args: None)
    monkeypatch.setattr(track, "start_time", lambda pid: "then")
    mux = Mux(None)
    sweep_with(monkeypatch, mux)
    assert not mux.calls and not track.sessions(CARD)[0]["gone"]


@pytest.mark.parametrize("state", ["asking", "working"])
@pytest.mark.parametrize("result", ["then", "later"])
def test_unknown_process_then_known(run, monkeypatch, state, result):
    session("a", state, 1000, ADDRESS, pid=42, started="then", session="s")
    monkeypatch.setattr(os, "kill", killed_without_error)
    samples = [None, "", result]
    monkeypatch.setattr(track, "start_time", lambda pid: samples.pop(0))
    mux = Mux({"agent": "claude"})
    for remaining in (2, 1, 0):
        sweep_with(monkeypatch, mux)
        assert len(samples) == remaining and not mux.calls
        assert track.sessions(CARD)[0]["gone"] == (not remaining and result == "later")
    lines = journal_lines("unknown")
    assert [line["unknown"] for line in lines] == [True, False]
    assert lines[0]["why"] == ["ps-failed"]
    assert [line["why"] for line in gone_lines()] == ([["pid-reused"]] if result == "later" else [])


@pytest.mark.parametrize("age", [86399, 86400])
def test_old_unaddressed_session(run, monkeypatch, age):
    session("a", "working", age)
    sweep_with(monkeypatch, Mux())
    assert (track.answer(runs.load(CARD), NOW)["state"] == "ended-session") == (age == 86400)


def test_unverified_process_cannot_restore_a_session(run, monkeypatch):
    session("a", "stopped", 5, ADDRESS, pid=42, gone=True)
    monkeypatch.setattr(os, "kill", killed_without_error)
    monkeypatch.setattr(track, "start_time", lambda pid: "replacement")
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"]
    session("a", "working", 1000, ADDRESS, pid=42)
    sweep_with(monkeypatch, Mux(None))
    assert track.sessions(CARD)[0]["gone"]


@pytest.mark.parametrize("sample", [0, 1, "table", "desktop", "relay", "foreground"])
def test_failed_owner_ps_is_unknown(run, monkeypatch, sample):
    from muster.multiplexers import herdr_core, orca, relay

    address = {"multiplexer": "tmux", "pane": "t1"}
    owner = {"pid": 42, "started": "then"}
    table = {42: (1, "claude")}
    readings = iter(["then", None] if sample == 1 else [None, None])

    class Native(Mux):
        def track_owner(self, pane, kind, reporter):
            if sample == "foreground":
                orca.foreground_pids(42, table)
            if sample == "table":
                multiplexers.processes()
            return multiplexers.track_owner("tmux", pane, 42, table, kind, reporter)

    mux = Native()
    if sample == "desktop":
        mux = herdr_core
        address = ADDRESS
        monkeypatch.setattr(mux, "get", lambda pane: {"foreground": {"pid": 42}})
        monkeypatch.setattr(mux, "labels", lambda t: {"forge.track": "/wt", "forge.track-owner": json.dumps({**owner, "path": "/wt"})})
    elif sample == "relay":
        mux = relay
        address = {"multiplexer": "relay", "pane": "r"}
        monkeypatch.setattr(relay.process, "registry", lambda pane: {**owner, "track_version": 1, "state": "working"})
        monkeypatch.setattr(relay.process, "binding", lambda entry: str(runs.load(CARD)["worktree"]))
        monkeypatch.setattr(os, "kill", killed_without_error)
    elif sample != "table":
        monkeypatch.setattr(multiplexers, "processes", lambda: table)
    session("a", "stopped", 1, address, native_owner=owner, native_track=sample == "desktop")
    monkeypatch.setattr(track, "start_time", lambda pid: next(readings))
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    monkeypatch.setattr(core, "run", lambda *a, **kw: (_ for _ in ()).throw(core.CommandError("ps")))
    track.gone(CARD, track.session_dir(CARD) / "a.json", NOW)
    assert not track.sessions(CARD)[0]["gone"]
    assert [line["why"] for line in journal_lines("unknown")] == [["ps-failed"]]


@pytest.mark.parametrize("process,marked", [((False, "pid-dead"), True), ((False, "pid-reused"), True),
                                             ((True, None), False), ((None, "ps-failed"), False)])
def test_recent_approval_checks_only_a_proven_dead_process(run, monkeypatch, process, marked):
    session("a", "asking", 5, ADDRESS, pid=42, started="then", session="old", ask={"kind": "approval"})
    session("b", "working", 1, ADDRESS, pid=43, started="later", session="new")
    monkeypatch.setattr(track, "process_status", lambda pid, started: process if pid == 42 else (True, None))
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is marked


def test_recent_other_question_keeps_its_wait(run, monkeypatch):
    session("a", "asking", 5, ADDRESS, pid=42, started="then", ask={"kind": "question"})
    monkeypatch.setattr(track, "process_status", lambda *args: (False, "pid-dead"))
    sweep_with(monkeypatch, Mux())
    assert not track.sessions(CARD)[0]["gone"]
