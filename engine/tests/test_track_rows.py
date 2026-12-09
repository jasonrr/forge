"""track.answer: the rows of a Full access run's state, from session files and pr.json."""
import os

import pytest

from muster import config, core, progress, runs, track

NOW = 1_000_000.0
CARD = "t_fa1"


@pytest.fixture
def run(standalone_home, tmp_path):
    config.load_file()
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


def got(run):
    a = track.answer(run, NOW)
    SEEN.add(a["state"])
    return a["state"], a["actor"], a["why"]


def test_merged(run):
    session("a", "working")
    pr("merged")
    assert got(run) == ("merged", "cleanup", "merged · PR #7")
    assert track.answer(run, NOW)["text"] == "Merged · PR #7"


def test_ended_when_the_worktree_is_gone(run, tmp_path):
    run["worktree"] = str(tmp_path / "none")
    assert got(run) == ("ended", None, "ended")


@pytest.mark.parametrize("worktree", [None, ""])
def test_ended_when_the_worktree_is_missing_or_empty(run, worktree):
    run["worktree"] = worktree
    assert got(run) == ("ended", None, "ended")
    del run["worktree"]
    assert got(run)[0] == "ended"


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


def test_ready_with_check_words(run, monkeypatch):
    session("a")
    pr("ready")
    assert got(run) == ("ready", "human", "PR #7 is ready: the merge is your decision")
    monkeypatch.setattr(progress, "checks_tail", lambda req, now: ({}, " · checks running"))
    assert got(run)[2] == "PR #7 is ready: the merge is your decision · checks running"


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
    assert got(run)[0] == "ended-session"


def test_states_are_the_rows():
    """Last in the file: SEEN holds what answer gave in every test above."""
    if os.environ.get("PYTEST_XDIST_WORKER"):  # each worker fills its own SEEN; the serial run (scripts/test-engine.sh) checks it
        pytest.skip("SEEN is per process under pytest-xdist")
    assert SEEN == {state for state, _ in track.ROWS}
