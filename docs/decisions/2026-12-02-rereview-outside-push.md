# Root cause: jasonrr/forge#227

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# A push from outside the run's worktree is never re-reviewed

**Cause:** muster decides if there is new work from the run's own worktree (its local copy of the branch). It does not look at the pull request. A push from another checkout does not move that worktree, so muster sees nothing new.

**Fix I recommend:** when GitHub has a newer commit, move the worktree forward to it. Then the checks that exist today work as they are.

## What happens

Two checks stop the re-review. A fix must get past both.

1. `engine/muster/adhoc.py:265-267`, in `revised()`. It reads `git rev-parse HEAD` in the worktree. The send-back request already has that commit, so the function returns. It never asks GitHub.
2. `engine/muster/adhoc.py:75-76`, in `verify()`. `decisions.rereview()` calls it at `engine/muster/decisions.py:261`. It needs the worktree and the pull request to be at the same commit. If they differ, it says "the newest commits are not pushed". Here that is wrong: the worktree is behind, not ahead.

No other step repairs this. For a closed run, the flush (muster's once-a-minute job) calls only `revised()` (`engine/muster/runs.py:296-298`).

## Evidence

Run `repro.sh` from the worktree root. It uses real git, and fakes for the board, GitHub and the host. It exits 1 while the bug is there and 0 when it is fixed.

- **Bug:** another clone pushes. The flush makes one call, `git rev-parse HEAD`, and stops. No re-review card is made.
- **Control:** the same push, but the worktree is moved

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/bash
# Run from the worktree root. Exit 0: the re-review opened. Exit 1: the bug.
# Real git in a throwaway folder; the board, GitHub and the host are the test suite's fakes. No network.
set -u
root=$(pwd)
[ -f "$root/engine/muster/adhoc.py" ] || { echo "run this from the worktree root"; exit 2; }
python="$root/engine/.venv/bin/python"; [ -x "$python" ] || python=python3
dir=$(mktemp -d "${TMPDIR:-/tmp}/rereview.XXXXXX") || exit 2
trap 'rm -rf "$dir"' EXIT
# A quoted string, not a here-document: macOS bash cannot make its temp file inside a role's wall.
printf '%s\n' 'import json
import os
import subprocess

import muster.adhoc as adhoc
import muster.core as core
import muster.runs as runs
import pytest
from tests.test_runs import CARD, PR, RUN, board, review_cards, sent_back  # noqa: F401 - board: fixture

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "a",
       "GIT_AUTHOR_EMAIL": "a@a", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@a"}


def git(where, *args):
    return subprocess.run(["git", "-C", str(where), *args], env=ENV, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def pushed_outside(board, tmp_path, monkeypatch):
    """Reviewed and sent back at `old`; then another clone pushes `new` to the same branch."""
    origin, tree, other = tmp_path / "origin.git", tmp_path / "tree", tmp_path / "other"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(tree))
    git(tree, "checkout", "-q", "-b", "main")
    git(tree, "commit", "-q", "--allow-empty", "-m", "base")
    git(tree, "push", "-q", "origin", "main")
    git(tree, "checkout", "-q", "-b", "fix/x")
    git(tree, "commit", "-q", "--allow-empty", "-m", "reviewed")
    git(tree, "push", "-q", "origin", "fix/x")
    old = git(tree, "rev-parse", "HEAD")
    git(tmp_path, "clone", "-q", "-b", "fix/x", str(origin), str(other))
    git(other, "commit", "-q", "--allow-empty", "-m", "pushed from outside")
    git(other, "push", "-q", "origin", "fix/x")
    new = git(other, "rev-parse", "HEAD")

    fake, pr = core.run, {**PR, "headRefOid": new, "headRefName": "fix/x", "isCrossRepository": False}

    def run(argv, env=None, **more):
        if argv[0] == "git":
            board["calls"].append(argv)
            done = subprocess.run(argv, env={**ENV, **(env or {})}, capture_output=True, text=True)
            if done.returncode:
                raise core.CommandError(f"{argv}: {done.stderr}")
            return done.stdout
        if argv[:3] == ["gh", "pr", "view"]:
            board["calls"].append(argv)
            return json.dumps(pr)
        return fake(argv, env)
    monkeypatch.setattr(core, "run", run)
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "worktree": str(tree)})
    board["cards"][CARD], board["prs"], board["agent"] = "done", [pr], "idle"
    sent_back(CARD, old)
    return board, tree, old, new


def flush(board):
    runs.flush()  # marks the finished run closed
    assert runs.load(CARD)["closed"] is True
    start = len(board["calls"])
    runs.flush()
    print("calls in the retry flush:", [" ".join(c[:1] + c[-2:]) if c[0] == "git" else " ".join(c[:3])
                                         for c in board["calls"][start:]])


def test_control_worktree_fast_forwarded_by_hand(pushed_outside):
    board, tree, old, new = pushed_outside
    git(tree, "pull", "-q", "--ff-only", "origin", "fix/x")
    flush(board)
    assert review_cards(board) == {"t_wait1": "done"}


def test_bug_worktree_still_at_the_old_commit(pushed_outside):
    board, tree, old, new = pushed_outside
    print(f"worktree {old[:7]}, pull request {new[:7]}")
    print("second gate, adhoc.verify:", adhoc.verify(runs.load(CARD)))
    flush(board)
    assert review_cards(board) == {"t_wait1": "done"}, "no re-review card for the new pull request head"' > "$dir/test_outside_push.py"
cd "$dir" || exit 2
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/engine${PYTHONPATH:+:$PYTHONPATH}" "$python" -m pytest -q -p no:cacheprovider -p tests.conftest \
  --rootdir "$dir" --confcutdir "$dir" --basetemp "$dir/tmp" --tb=line -rA test_outside_push.py
~~~~

## Deviations

- T1 commit f1a2db4 — deviation: none — parked: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 58bb0ca — deviation: 1 fix round after a failed check or a review finding — parked: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
