# Re-review a push from outside the run's worktree

**Goal:** after a send-back, muster re-reviews a pull request when another checkout pushes to its branch. Today it never does (jasonrr/forge#227).

**Design:** `docs/decisions/2026-12-02-rereview-outside-push.md`

**Branch:** `fix/rereview-outside-push`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_outside_push.py tests/test_send_back_follows.py tests/test_runs.py tests/test_decisions.py`

## Why this way

Muster moves the run's worktree forward to the branch's newest commit on GitHub. The two checks the design names then work as they are. Muster moves it in two places: in the once-a-minute flush (Task 1), and just before it sends feedback to the builder (Task 2).

- **Does it need to exist?** Yes. The design's script exits 1 on this branch today.
- **What exists already?** Nothing in `engine/muster/` moves a run's worktree forward. The parts do exist, and the fix reuses them: `git_of`, `SAFE`, `HELPER`, `bot_env`, `repo_only_env`, `guard` and `pr_url` in `engine/muster/publish.py`. The fetch follows `push_revert` in `engine/muster/release.py`.
- **Other choice: read the pull request in both checks and leave the worktree behind.** `verify()` also serves first builds and pipelines, where a difference means "not pushed". It would need a second meaning. The builder's next push would also be refused, because its worktree is behind.
- **Other choice: a git package.** It adds a dependency to do what a few `git` commands do. The planner had no network, so it researched no outside package.
- **Cost:** one `git ls-remote` (it asks GitHub for a branch's newest commit) each flush, for each closed run that was sent back, until cleanup removes its worktree. One more for each send-back.

Followed: `engine/AGENTS.md` (use the native tool first); `docs/decisions/2026-11-30-fewer-stops.md` (the retry this extends); `docs/learnings.md` on `decisions.SENT`, and on Verify commands that name whole files that pass inside the wall.

The planner applied this plan's text to a fresh copy. Both Verify commands passed, and the design's script exited 0. The engine suite without `tests/test_bridge.py` had the same 53 failures inside the wall, by name, with the fix and without it.

## Task 1
**Follow the branch on GitHub, then re-review**

**Exists because:** without it, a push from another checkout after a send-back is never re-reviewed, and nobody is told.

**Model:** sonnet

**Files:**
- Create `engine/tests/test_outside_push.py`
- Change `engine/tests/test_runs.py` (the `board` fixture)
- Change `engine/tests/test_revision_retry.py` (two test names)
- Change `engine/muster/adhoc.py` (`revised`, and two new functions above it)
- Change `docs/muster/reference.md` (one paragraph)

**Interfaces:** `runs.flush()` calls `adhoc.revised(run)` for each closed run. That call does not change. New, and used by a later task too: `branch_heads(run)` returns `(git, head, tip)`, and `follow(run, git, tip)` returns True when the worktree moved, False when there is nothing to follow, and raises when it cannot move. `decisions.rereview` and `adhoc.verify` do not change.

**Background:** a "send-back" is a review that asked for changes. `revised()` compares only the worktree's own commit with the reviewed commit, so a push from another checkout looks like no change. `verify()` then also refuses, because the worktree and the pull request differ. Moving the worktree forward gets past both.

**Step 1. Write the failing test.** Create `engine/tests/test_outside_push.py` with exactly this. It uses real git, as `engine/tests/test_cleanup.py` does, and the fakes of `engine/tests/test_runs.py`:

```python
"""A push from another checkout is re-reviewed after a send-back (issue 227). Real git in a temporary folder; the board,
GitHub and the host are test_runs' fakes."""

import os
import subprocess

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.runs as runs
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

    def run(argv, env=None):
        if argv[0] != "git":
            return fake(argv, env)
        board["calls"].append(argv)
        done = subprocess.run(argv, env={**(env or os.environ), **ENV}, capture_output=True, text=True)
        if done.returncode:
            raise core.CommandError(f"{argv}: {done.stderr}")
        return done.stdout
    monkeypatch.setattr(core, "run", run)
    role = {"role": request.param, "verify": "true", "tree_git_dir": git(tree, "rev-parse", "--absolute-git-dir"),
            "git_dir": str(clone / ".git"), "git_pointer": (tree / ".git").read_text()} if request.param else {}
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, **role, "worktree": str(tree), "closed": True})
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
    assert review_cards(board) == {"t_wait1": "done", "t_wait2": "done"}


def test_no_new_push_reads_neither_the_board_nor_the_pull_request(outside):
    board = outside["board"]
    runs.flush()
    assert [c for c in board["calls"] if c[0] != "git"] == [] and review_cards(board) == {}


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


@pytest.mark.parametrize("outside", ["coder"], indirect=True)
def test_a_role_worktree_whose_git_file_changed_does_not_move(outside):
    core.save_json(runs.run_dir(CARD) / "run.json", {**runs.load(CARD), "git_pointer": "gitdir: /recorded\n"})
    push(outside)
    runs.flush()
    assert at(outside) == outside["old"] and review_cards(outside["board"]) == {}
```

Run `bash scripts/test-engine.sh tests/test_outside_push.py`. Expect 16 failures and 11 passes.

**Step 2. Teach the fake git one command.** In `engine/tests/test_runs.py`, in the `board` fixture's `fake_run`, find these lines:

```python
                return state["dirty"]
            raise AssertionError(argv)
```

Put two lines between them, so they read:

```python
                return state["dirty"]
            if argv[-3:-1] == ["ls-remote", "origin"]:  # no push from another checkout
                return f"{state['head']}\t{argv[-1]}\n"
            raise AssertionError(argv)
```

**Step 3. Write the fix.** In `engine/muster/adhoc.py`, replace the whole `revised` function with these three functions. Keep two blank lines before and after them:

```python
def branch_heads(run):
    """(git, head, tip): the run's git command, its worktree's commit, and its branch's newest commit on GitHub (the
    worktree's own when the branch is deleted there)."""
    git = publish.git_of(run) if run.get("role") else ["git", "-C", run["worktree"]]  # as verify
    head = core.run([*git, "rev-parse", "HEAD"]).strip()
    listed = core.run([*git, *publish.HELPER, "ls-remote", "origin", f"refs/heads/{run['branch']}"],
                      env=publish.bot_env()).split()
    return git, head, listed[0] if listed else head


def follow(run, git, tip):
    """Move the run's worktree forward to `tip`, the commit its branch has on GitHub (issue 227). False when there is
    nothing to follow: no open pull request (a merged one is not re-reviewed), or the worktree is on another branch.
    Raises when the worktree cannot move, and changes nothing. --ff-only: the branch was rewritten. --no-autostash and
    --no-overwrite-ignore: an uncommitted change or an ignored file (a .env) is in the way; git's defaults would stash
    the one and overwrite the other."""
    branch = f"refs/heads/{run['branch']}"
    if core.run([*git, "rev-parse", "--symbolic-full-name", "HEAD"]).strip() != branch or not publish.pr_url(run):
        return False
    if run.get("role"):
        publish.guard(run)
    core.run([*git, *publish.SAFE, *publish.HELPER, "fetch", "-q", "origin", branch], env=publish.bot_env())
    core.run([*git, *publish.SAFE, "merge", "-q", "--ff-only", "--no-autostash", "--no-overwrite-ignore", tip],
             env=publish.repo_only_env() if run.get("role") else None)
    if core.run([*git, "rev-parse", "HEAD"]).strip() != tip:  # git calls an older commit "already up to date"
        raise core.LaunchError(f"the worktree has commits that {run['branch']} on GitHub does not have: they are not "
                               f"pushed, or the branch was reset there")
    return True


def revised(run):
    """The flush's retry of a re-review (issue 149). A revision's own stop can miss it: right after the push GitHub
    still shows the pull request's old head, so finish fails once, and an idle pane sends no later event. A push from
    another checkout has no stop at all (issue 227): the worktree follows it here. Called for a closed run each flush.
    What ends it early: no worktree, no delivered send-back (both local), or a worktree at its branch's newest commit
    on GitHub (one `git ls-remote`) that a request of this card (open or archived) already carries: the send-back
    itself while there is no revision, the recommendation once the revision is reviewed.
    What is left: from a revision's commit until a recommendation carries its head, each flush reads the board, the
    host and GitHub once, and decisions.rereview repeats its create, which its key makes one card.
    ponytail: a revision nobody recommends on, or a worktree that cannot follow, keeps those reads until cleanup
    removes the worktree."""
    card = run["card"]
    if not Path(run.get("worktree") or "/nonexistent").is_dir():
        return
    requests = decisions.for_ledger(card)
    if not any(r["kind"] == "feedback" and r["status"] == "done" and r.get("outcome") in decisions.SENT
               for r in requests):
        return
    git, head, tip = branch_heads(run)
    seen = {r.get("head") for r in requests}
    if head == tip and head in seen:
        return
    if events.status(card) != "done":
        return
    # A delivered send-back moves no card (the ledger stays done), so only the host says whether a turn is running.
    agent = hosts.of(run.get("launch")).agent(run["pane"])
    if agent is not None and agent.get("agent_status") not in launcher.READY:
        return  # mid-turn: its own stop publishes and re-reviews
    if head != tip and follow(run, git, tip):
        head = tip
    if head in seen:
        return
    _, why = decisions.rereview(card, run)
    if why:
        runs.log(f"{card} revised: no re-review yet: {why}")
```

Keep these points:
- The worktree moves only after the host shows that the agent is not at work.
- Keep all three merge flags. Without `--no-overwrite-ignore`, git replaces an ignored file (for example `.env`) and says nothing. Without `--no-autostash`, a user's `merge.autoStash` setting can leave conflict markers in the worktree.
- When git refuses, the error goes up to `runs.flush`, which logs it. Do not catch it.
- The worktree also follows a commit that a request already carries, so that a send-back on it finds it there. That makes no second review card.
- A merged or closed pull request is not followed. Its card would say "nothing is merged".

**Step 4. Correct two test names.** A flush now asks GitHub for the branch's commit through git, so two names in `engine/tests/test_revision_retry.py` are no longer true. Change only the names:
- `test_no_new_commit_reads_neither_the_board_nor_github` becomes `test_no_new_commit_reads_neither_the_board_nor_the_pull_request`
- `test_once_a_request_carries_the_head_a_flush_makes_no_outside_call` becomes `test_once_a_request_carries_the_head_a_flush_reads_neither_the_board_nor_the_pull_request`

Run `bash scripts/test-engine.sh tests/test_revision_retry.py`. Inside the wall, some tests fail with `No module named 'agent'`, with or without this change. No other test may fail.

**Step 5. Update the manual.** In `docs/muster/reference.md`, the paragraph that starts `**Re-review.**` ends with these lines:

```text
A revision whose own turn end missed this (GitHub can show the old head for a moment after a push) is picked up by a
later flush, once the builder's turn has ended.
```

Add these lines directly after them, in the same paragraph:

```text
So is a push to an ad-hoc run's branch from another checkout: once the agent is not at work, muster moves the run's
worktree forward to the pushed commit. It does not follow a branch whose history was rewritten (a force push), and it
does not overwrite an uncommitted change or an ignored file: it logs the reason and leaves the worktree as it is.
```

**Step 6. Run the design's own script.** It must print `exit 0`:

```sh
awk '/^~~~~sh$/{f=1;next} /^~~~~$/{f=0} f' docs/decisions/2026-12-02-rereview-outside-push.md > "$TMPDIR/repro.sh"
bash "$TMPDIR/repro.sh"; echo "exit $?"
```

**Verify:** `bash scripts/test-engine.sh tests/test_outside_push.py tests/test_runs.py`

## Task 2
**Follow the branch before a send-back is typed**

**Exists because:** without it, feedback on a commit that another checkout pushed reaches a builder whose worktree lacks that commit, and GitHub refuses the builder's push. The flush cannot cover this: it skips a run that was never sent back, and the human can tap before the next flush.

**Model:** sonnet

**Files:**
- Create `engine/tests/test_send_back_follows.py`
- Change `engine/muster/adhoc.py` (a new `catch_up` after `revised`)
- Change `engine/muster/decisions.py` (`_send`)

**Interfaces:** takes two functions that are already in `engine/muster/adhoc.py`. `branch_heads(run)` returns `(git, head, tip)`: the run's git command, the worktree's commit, and the branch's newest commit on GitHub. `follow(run, git, tip)` moves the worktree forward to `tip`, or raises and changes nothing. Gives `catch_up(card)`, which returns nothing and never raises. The test reuses the `outside` fixture, `push` and `at` in `engine/tests/test_outside_push.py`.

**Background:** a "send-back" is a review that asked for changes. `decisions._send` types its text into the builder's pane with `type_prompt`.

**Step 1. Write the failing test.** Create `engine/tests/test_send_back_follows.py` with exactly this:

```python
"""A send-back finds its builder's worktree at the branch's newest commit on GitHub (issue 227). Real git, as
test_outside_push; only the typing of the prompt is a fake."""

import pytest

import muster.core as core
import muster.decisions as decisions
import muster.runs as runs
from tests.test_outside_push import at, outside, push  # noqa: F401 - outside: fixture
from tests.test_runs import CARD, PR, board  # noqa: F401 - board: fixture


@pytest.fixture
def send(outside, monkeypatch):
    """Sends one confirmed feedback request; returns the worktree's commit at the moment the prompt is typed."""
    run = runs.load(CARD)
    core.save_json(runs.run_dir(CARD) / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    typed = []
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text: typed.append(at(outside)))

    def send():
        rid = decisions.create("feedback", CARD, status="answered", answer={"action": "send"}, feedback="Fix it.",
                               head="x", cycle=1, pr=PR["url"])["id"]
        decisions.execute(rid)
        assert decisions.load(rid)["outcome"] == decisions.DELIVERED
        return typed[0]
    return send


def test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed(outside, send):
    new = push(outside)
    assert send() == new


def test_the_worktree_of_an_agent_at_work_stays(outside, send):
    outside["board"]["agent"] = "working"
    push(outside)
    assert send() == outside["old"]


def test_a_worktree_that_cannot_follow_is_logged_and_the_send_goes_on(outside, send, monkeypatch):
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    (outside["tree"] / "more").write_text("mine")
    push(outside)
    assert send() == outside["old"]
    assert len(said) == 1 and said[0].startswith(f"{CARD} send-back: ")
```

Run `bash scripts/test-engine.sh tests/test_send_back_follows.py`. Expect 4 failures and 2 passes.

**Step 2. Write the function.** In `engine/muster/adhoc.py`, add this between `revised` and `footer`, with two blank lines before and after it:

```python
def catch_up(card):
    """Before a send-back is typed: the builder starts from its branch's newest commit on GitHub, or its push is
    refused. An agent at work is left alone (the send refuses it too). Never raises: the send goes on, and the log says
    why the worktree stayed."""
    try:
        run = runs.load(card)
        if not Path(run.get("worktree") or "/nonexistent").is_dir():
            return
        agent = hosts.of(run.get("launch")).agent(run["pane"])
        if agent is None or agent.get("agent_status") not in launcher.READY:
            return
        git, head, tip = branch_heads(run)
        if head != tip:
            follow(run, git, tip)
    except runs.ERRORS as error:
        runs.log(f"{card} send-back: the worktree does not follow its branch: {error}")
```

**Step 3. Call it.** In `engine/muster/decisions.py`, in `_send`, find this line (`_send` has it once):

```python
    why = type_prompt(rid, run, wire)
```

Put these lines directly above it. The import is inside the function, as in `rereview`:

```python
    if run["kind"] == "adhoc":
        from . import adhoc  # adhoc imports events, which imports decisions

        adhoc.catch_up(req["ledger"])
```

**Verify:** `bash scripts/test-engine.sh tests/test_send_back_follows.py tests/test_decisions.py`

## Not in this plan

- **A force push from outside.** The design moves the worktree forward. A rewritten branch has no forward move, and a reset could drop work. Muster logs the reason each flush and makes no re-review card.
- **Runs of the old issue builder** (they have no `run.json`). The flush does not call `revised()` for them. Their builder reports a revision with `hook done`.
