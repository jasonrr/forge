"""A push from another checkout is re-reviewed after a send-back (issue 227). Real git in a temporary folder; the board,
GitHub and the multiplexer are test_runs' fakes."""

import os
import subprocess

import pytest

import muster.adhoc as adhoc
import muster.conflicts as conflicts
import muster.core as core
import muster.decisions as decisions
import muster.runs as runs
import muster.states as states
from tests.test_runs import CARD, PR, RUN, board, calls, review_cards, sent_back  # noqa: F401 - board: fixture

ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "a",
       "GIT_AUTHOR_EMAIL": "a@a", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@a"}


def git(where, *args):
    return subprocess.run(["git", "-C", str(where), *args], env={**os.environ, **ENV}, check=True, capture_output=True,
                          text=True).stdout.strip()


def commit(where, name):
    (where / name).write_text(name)
    git(where, "add", name)
    git(where, "commit", "-q", "-m", name)
    return git(where, "rev-parse", "HEAD")


@pytest.fixture(params=[None, "coder"], ids=["plain", "role"])
def outside(request, board, tmp_path, monkeypatch):
    """A closed run, reviewed and sent back at `old`, its agent idle. `other` is a second clone of its branch."""
    origin, clone, tree, other = (tmp_path / name for name in ("origin.git", "clone", "tree", "other"))
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    git(clone, "checkout", "-q", "-b", "main")
    commit(clone, "base")
    git(clone, "worktree", "add", "-q", "-b", "fix/x", str(tree))  # as a run's: its .git is a file
    old = commit(tree, "reviewed")
    git(tree, "push", "-q", "origin", "fix/x")
    git(tmp_path, "clone", "-q", "-b", "fix/x", str(origin), str(other))
    fake = core.run

    def run(argv, env=None, timeout=300):
        if argv[0] != "git":
            return fake(argv, env)
        board["calls"].append(argv)
        done = subprocess.run(argv, env={**(env or os.environ), **ENV}, capture_output=True, text=True)
        if done.returncode:
            raise core.CommandError(f"{argv}: {done.stderr}")
        return done.stdout
    monkeypatch.setattr(core, "run", run)
    monkeypatch.setattr(conflicts, "notice", lambda run: None)  # tests/test_conflicts.py
    monkeypatch.setattr(states, "settle", lambda card, cards: None)  # these tests make requests by hand: stored and read differ
    # states.board as Hermes's reads it: one read of the board database, no command (conftest's FakeBoard runs kanban show
    # for each card, which a real flush never does)
    monkeypatch.setattr(states, "board", lambda: {c: {"id": c, "status": s, "block_kind": board["kinds"].get(c)}
                                                  for c, s in board["cards"].items() if s != "archived"})
    role = {"role": request.param, "verify": "true", "tree_git_dir": git(tree, "rev-parse", "--absolute-git-dir"),
            "git_dir": str(clone / ".git"), "git_pointer": (tree / ".git").read_text()} if request.param else {}
    # stored state as a launch writes it: a run with none is adopted, which reads the board once
    core.save_json(runs.run_dir(CARD) / "run.json", states.start(CARD, {**RUN, **role, "worktree": str(tree), "closed": True}))
    board["cards"][CARD], board["prs"], board["agent"] = "done", [{**PR, "headRefOid": old}], "idle"
    sent_back(CARD, old)
    return {"board": board, "clone": clone, "tree": tree, "other": other, "old": old}


def push(outside, name="more", *flags):
    """Another checkout pushes a commit; GitHub's pull request shows it."""
    new = commit(outside["other"], name)
    git(outside["other"], "push", "-q", *flags, "origin", "fix/x")
    outside["board"]["prs"][0]["headRefOid"] = new
    return new


def at(outside):
    return git(outside["tree"], "rev-parse", "HEAD")


def test_a_push_from_another_checkout_is_re_reviewed_once(outside):
    board, new = outside["board"], push(outside)
    runs.flush()
    assert review_cards(board) == {"t_wait1": "done"} and at(outside) == new
    create = calls(board, "create")[0]
    assert create[create.index("--idempotency-key") + 1] == f"review:{CARD}:{new}"
    runs.flush()
    assert review_cards(board) == {"t_wait1": "done"} and len(calls(board, "complete")) == 1


def test_a_second_push_after_the_recommendation_is_re_reviewed_too(outside):
    board = outside["board"]
    first = push(outside)
    runs.flush()
    decisions.create("build", CARD, head=first)
    push(outside, "again")
    runs.flush()
    assert review_cards(board) == {"t_wait1": "archived", "t_wait2": "done"}  # the older commit's card ended (#434)


def test_no_new_push_reads_neither_the_board_nor_the_pull_request(outside):
    board = outside["board"]
    runs.flush()
    assert [c for c in board["calls"] if c[0] not in ("git", "herdr")] == [] and review_cards(board) == {}


def test_a_push_already_recommended_on_is_followed_and_makes_no_second_card(outside):
    """A send-back on that commit must find it in the worktree."""
    new = push(outside)
    decisions.create("build", CARD, head=new)
    runs.flush()
    assert review_cards(outside["board"]) == {} and at(outside) == new


def test_the_worktree_of_an_agent_at_work_does_not_move(outside):
    outside["board"]["agent"] = "working"
    push(outside)
    runs.flush()
    assert review_cards(outside["board"]) == {} and at(outside) == outside["old"]


def test_a_merged_pull_request_is_not_re_reviewed(outside):
    push(outside)
    outside["board"]["prs"][0]["state"] = "MERGED"
    runs.flush()
    assert review_cards(outside["board"]) == {} and at(outside) == outside["old"]


def test_a_branch_deleted_on_github_is_no_error(outside, monkeypatch):
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    git(outside["other"], "push", "-q", "origin", ":fix/x")
    runs.flush()
    assert said == [] and review_cards(outside["board"]) == {}


def test_a_worktree_on_another_branch_does_not_move(outside):
    git(outside["tree"], "checkout", "-q", "-b", "side")
    push(outside)
    runs.flush()
    assert review_cards(outside["board"]) == {} and at(outside) == outside["old"]


def not_followed(outside, monkeypatch):
    """One flush that leaves the worktree where it is, makes no card and logs one reason: that reason."""
    said, head = [], at(outside)
    monkeypatch.setattr(runs, "log", said.append)
    runs.flush()
    assert at(outside) == head and review_cards(outside["board"]) == {}
    assert len(said) == 1 and said[0].startswith(f"{CARD} flush: ")
    return said[0]


def test_an_untracked_file_in_the_way_is_kept_and_logged(outside, monkeypatch):
    (outside["tree"] / "more").write_text("mine")
    push(outside)
    not_followed(outside, monkeypatch)
    assert (outside["tree"] / "more").read_text() == "mine"


def test_an_ignored_file_in_the_way_is_kept_and_logged(outside, monkeypatch):
    with open(outside["clone"] / ".git" / "info" / "exclude", "a") as exclude:
        exclude.write("more\n")
    (outside["tree"] / "more").write_text("mine")
    push(outside)
    not_followed(outside, monkeypatch)
    assert (outside["tree"] / "more").read_text() == "mine"


def test_an_edit_in_the_way_is_not_stashed_and_is_logged(outside, monkeypatch):
    git(outside["clone"], "config", "merge.autoStash", "true")
    (outside["tree"] / "reviewed").write_text("mine")
    (outside["other"] / "reviewed").write_text("theirs")
    git(outside["other"], "add", "reviewed")
    push(outside)
    not_followed(outside, monkeypatch)
    assert (outside["tree"] / "reviewed").read_text() == "mine" and git(outside["tree"], "stash", "list") == ""


def test_a_rewritten_branch_is_not_followed_and_is_logged(outside, monkeypatch):
    git(outside["other"], "commit", "-q", "--amend", "-m", "rewritten")
    push(outside, "more", "--force")
    not_followed(outside, monkeypatch)


def test_a_branch_reset_to_an_older_commit_is_not_followed_and_is_logged(outside, monkeypatch):
    git(outside["other"], "reset", "-q", "--hard", "HEAD~1")
    git(outside["other"], "push", "-q", "--force", "origin", "fix/x")
    outside["board"]["prs"][0]["headRefOid"] = git(outside["other"], "rev-parse", "HEAD")
    assert "or the branch was reset there" in not_followed(outside, monkeypatch)


def prompts(outside, monkeypatch):
    """What the idle clock types to the stopped builder in three flushes, each past the clock."""
    typed, run = [], runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    monkeypatch.setattr(adhoc, "finish", lambda run: (None, "not finished"))
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: typed.append(text))
    outside["board"]["cursor"] = 99  # the gateway acked everything
    for _ in range(3):
        runs.flush()
    return typed


def test_a_builder_stopped_with_unpushed_commits_is_still_prompted(outside, monkeypatch):
    commit(outside["tree"], "unpushed")
    assert len(prompts(outside, monkeypatch)) == 1


def test_a_stopped_builder_is_still_prompted_when_git_cannot_read_github(outside, monkeypatch):
    git(outside["tree"], "remote", "set-url", "origin", "/nonexistent")
    assert len(prompts(outside, monkeypatch)) == 1


def test_a_stopped_builder_is_not_prompted_about_a_push_already_recommended_on(outside, monkeypatch):
    (outside["tree"] / "more").write_text("mine")  # in the way: the worktree cannot follow
    decisions.create("build", CARD, head=push(outside))
    assert prompts(outside, monkeypatch) == [] and review_cards(outside["board"]) == {}


def test_a_stopped_builder_is_not_prompted_about_a_branch_reset_on_github(outside, monkeypatch):
    git(outside["other"], "reset", "-q", "--hard", "HEAD~1")
    git(outside["other"], "push", "-q", "--force", "origin", "fix/x")
    assert prompts(outside, monkeypatch) == [] and review_cards(outside["board"]) == {}


@pytest.mark.parametrize("outside", ["coder"], indirect=True)
def test_a_role_worktree_whose_git_file_changed_does_not_move(outside):
    core.save_json(runs.run_dir(CARD) / "run.json", {**runs.load(CARD), "git_pointer": "gitdir: /recorded\n"})
    push(outside)
    runs.flush()
    assert at(outside) == outside["old"] and review_cards(outside["board"]) == {}
