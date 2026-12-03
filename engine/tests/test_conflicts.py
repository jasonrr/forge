"""conflicts: a finished pull request that conflicts with its base goes back to its builder by itself. Real git; the
board, GitHub and the host are test_runs' fakes, and the typed prompt is recorded."""

import json
import os
import subprocess

import pytest

import muster.adhoc as adhoc
import muster.conflicts as conflicts
import muster.core as core
import muster.decisions as decisions
import muster.launcher as launcher
import muster.pipeline as pipeline
import muster.runs as runs
import muster.sandbox as sandbox
from tests.test_runs import CARD, PR, RUN, board, review_cards  # noqa: F401 - board: fixture

ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def git(where, *args):
    return subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          env={**os.environ, **ENV}, check=True, capture_output=True, text=True).stdout.strip()


def commit(where, branch, **files):
    for name, text in files.items():
        (where / f"{name}.py").write_text(text)
    git(where, "add", "-A")
    git(where, "commit", "-q", "-m", branch)
    git(where, "push", "-q", "origin", f"HEAD:{branch}")


class World:
    """A closed run with an open pull request. `main` changed app.py's line too, and other.py, which the branch left."""

    def __init__(self, board, tmp_path, monkeypatch, role="coder"):
        self.board, self.typed, self.refuse, self.mergeable = board, [], None, "CONFLICTING"
        origin, self.clone, self.tree, self.other = (tmp_path / n for n in ("origin.git", "clone", "tree", "other"))
        git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
        git(tmp_path, "clone", "-q", str(origin), str(self.clone))
        git(self.clone, "checkout", "-q", "-b", "main")
        for key, value in (("user.name", "Op"), ("user.email", "op@example.com")):
            git(self.clone, "config", key, value)
        commit(self.clone, "main", app="x = 1\n", other="a = 1\n")
        git(self.clone, "worktree", "add", "-q", "-b", "fix/x", str(self.tree))
        commit(self.tree, "fix/x", app="x = 2\n")
        git(tmp_path, "clone", "-q", str(origin), str(self.other))
        commit(self.other, "main", app="x = 3\n", other="a = 2\n")
        self.head = self.at()
        self.run = {**RUN, "clone": str(self.clone), "worktree": str(self.tree), "closed": True,
                    "launch": {"path": str(self.tree), "pane": RUN["pane"]}}
        if role:
            self.run.update(role=role, verify="true", git_dir=str(self.clone / ".git"),
                            git_pointer=(self.tree / ".git").read_text(),
                            tree_git_dir=git(self.tree, "rev-parse", "--absolute-git-dir"))
        core.save_json(runs.run_dir(CARD) / "run.json", self.run)
        board["cards"][CARD], board["agent"], board["cursor"] = "done", "idle", 99
        fake = core.run

        def run(argv, env=None, **more):
            if argv[0] in ("git", "sh"):
                board["calls"].append(argv)
                done = subprocess.run(argv, env={**ENV, **(env or os.environ)}, capture_output=True, text=True)
                if done.returncode:
                    raise core.CommandError(f"{argv[:3]}: exit {done.returncode}\n{done.stderr}")
                return done.stdout
            board["prs"] = [{**PR, "headRefOid": git(origin, "rev-parse", "fix/x"), "headRefName": "fix/x",
                             "isCrossRepository": False, "mergeable": self.mergeable}]
            if argv[:3] == ["gh", "pr", "view"]:
                return json.dumps({**board["prs"][0], "mergeStateStatus": "DIRTY"})
            return fake(argv)
        monkeypatch.setattr(core, "run", run)
        monkeypatch.setattr(core, "display", lambda text, prose=False: text)  # the real one needs Hermes
        monkeypatch.setattr(sandbox, "run", lambda *args: "")
        monkeypatch.setattr(decisions, "type_prompt", self.type)

    def type(self, rid, run, text):
        """As the real one: the prompt hook's evidence is what makes it delivered."""
        if not self.refuse:
            self.typed.append(text)
            launcher.prompt_seen(run["evidence_dir"], {"prompt": text})
        return self.refuse

    def at(self):
        return git(self.tree, "rev-parse", "HEAD")

    def push_outside(self):
        """Another checkout of the branch pushes a commit."""
        git(self.other, "fetch", "-q", "origin")
        git(self.other, "checkout", "-q", "-B", "fix/x", "origin/fix/x")
        commit(self.other, "fix/x", extra="e = 1\n")
        new = git(self.other, "rev-parse", "HEAD")
        git(self.other, "checkout", "-q", "main")
        return new

    def merging(self):
        return os.path.exists(os.path.join(git(self.tree, "rev-parse", "--absolute-git-dir"), "MERGE_HEAD"))

    def status(self):
        return git(self.tree, "status", "--porcelain")

    def flush(self):
        """A flush that may read GitHub again."""
        (runs.run_dir(CARD) / "conflict-read").unlink(missing_ok=True)
        runs.flush()

    def asked(self):
        return [r for r in decisions.for_ledger(CARD, "feedback") if r["status"] == "open"]

    def send(self, answer, **more):
        """A human's send-back, carried out; returns the request."""
        req = decisions.make_feedback({"ledger": CARD, "run": decisions.run_of(CARD), "head": self.at(), "base": "main",
                                       "pr": PR["url"], "cycle": 1}, "Rename it.", status="answered", answer=answer,
                                      **more)
        decisions.execute(req["id"])
        return decisions.load(req["id"])

    def stop(self, event="stop", **more):
        runs.enqueue(CARD, event, "x", **more)
        runs.drain(CARD)


@pytest.fixture
def world(board, tmp_path, monkeypatch):  # noqa: F811 - board: fixture
    return World(board, tmp_path, monkeypatch)


@pytest.fixture
def plain(board, tmp_path, monkeypatch):  # noqa: F811 - board: fixture
    return World(board, tmp_path, monkeypatch, role=None)


# -- the notice


@pytest.mark.parametrize("mergeable", ["MERGEABLE", "UNKNOWN"])
def test_only_a_pull_request_github_calls_conflicting_is_sent_back(world, mergeable):
    world.mergeable = mergeable
    world.flush()
    assert decisions.for_ledger(CARD) == [] and world.status() == ""
    world.mergeable = "CONFLICTING"
    world.flush()
    assert len(world.typed) == 1


def test_a_conflict_is_sent_back_once_for_each_head(world):
    world.flush()
    world.flush()
    [req] = decisions.for_ledger(CARD)
    assert (req["status"], req["outcome"], req["head"]) == ("done", decisions.DELIVERED, world.head)
    assert len(world.typed) == 1 and req["cycle"] == 1


def test_github_is_read_once_in_five_minutes(world):
    world.mergeable = "UNKNOWN"
    world.flush()
    reads = [c for c in world.board["calls"] if c[0] == "gh"]
    world.mergeable = "CONFLICTING"
    runs.flush()
    assert [c for c in world.board["calls"] if c[0] == "gh"] == reads and world.typed == []


def test_a_head_the_human_left_open_is_left_alone(world):
    rid = decisions.create("build", CARD, head=world.head, status="answered", answer={"action": "nothing"})["id"]
    decisions.transition(rid, ("answered",), "done")
    world.flush()
    assert world.typed == []


@pytest.mark.parametrize("status", ["open", "answered", "executing"])
def test_a_send_back_under_way_is_not_doubled(world, status, monkeypatch):
    decisions.create("feedback", CARD, head="another", status=status, pr=PR["url"])
    world.flush()
    assert world.typed == []


def test_a_working_agent_and_a_skipped_pipeline_are_left_alone(world, monkeypatch):
    world.board["agent"] = "working"
    world.flush()
    assert decisions.for_ledger(CARD) == []
    world.board["agent"] = "idle"
    core.save_json(runs.run_dir(CARD) / "run.json", {**world.run, "pipeline": True})
    monkeypatch.setattr(pipeline, "load", lambda card: {"step": "finished", "tasks": [{"n": 1, "state": "skipped"}],
                                                        "branch_skipped": False})
    world.flush()
    assert world.typed == []


# -- the merge, before the prompt


def test_the_merge_is_started_and_the_prompt_names_the_files(world):
    world.flush()
    assert "<<<<<<< HEAD" in (world.tree / "app.py").read_text() and world.merging()
    assert "app.py" in world.typed[0] and "other.py" not in world.typed[0] and "Push the revision" not in world.typed[0]


def test_a_humans_send_back_starts_the_merge_too_and_a_repeat_types_the_same_files(world):
    assert world.send({"action": "send"})["outcome"] == decisions.DELIVERED
    world.send({"action": "send"})
    assert "Rename it." in world.typed[0]
    assert all("app.py" in text for text in world.typed) and len(world.typed) == 2


def test_a_send_back_with_no_conflict_starts_no_merge(world):
    git(world.other, "revert", "--no-edit", "HEAD")
    git(world.other, "push", "-q", "origin", "main")
    world.send({"action": "send"})
    assert len(world.typed) == 1 and "app.py" not in world.typed[0] and not world.merging()


def test_uncommitted_work_stops_the_merge_but_not_a_humans_send_back(world):
    """A check that failed leaves the coder's work staged, and git merges over nothing staged."""
    (world.tree / "app.py").write_text("x = 9\n")
    git(world.tree, "add", "-A")
    before = world.status()
    assert world.send({"text": "And add a test."})["outcome"] == decisions.DELIVERED
    assert world.status() == before and not world.merging() and world.asked() == []
    assert "And add a test." in world.typed[0] and "Do not commit or push" in world.typed[0]


def test_an_agent_at_work_gets_no_merge_under_it(world):
    world.board["agent"] = "working"
    world.send({"action": "send"})
    assert not world.merging()


def test_the_answer_to_musters_own_question_reaches_the_coder(world):
    (world.tree / "other.py").write_text("mine\n")
    world.flush()
    [req] = world.asked()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "send"})
    decisions.execute(req["id"])
    assert len(world.typed) == 1 and world.asked() == [] and not world.merging()


def test_no_merge_starts_on_a_commit_that_is_not_the_pull_requests(world):
    (world.tree / "extra.py").write_text("mine\n")  # in the way: the worktree cannot follow
    world.push_outside()
    world.flush()
    assert world.at() == world.head and not world.merging() and world.typed == [] and len(world.asked()) == 1


def test_the_merge_has_the_operators_identity(world, tmp_path, monkeypatch):
    for key in ("user.name", "user.email"):
        git(world.clone, "config", "--unset", key)
    git(world.clone, "config", "user.useConfigOnly", "true")
    (tmp_path / "global").write_text("[user]\nname = Op\nemail = op@example.com\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "global"))
    world.flush()
    assert world.merging() and len(world.typed) == 1


def test_a_send_back_is_taken_before_anything_else_is_done_for_it(world, monkeypatch):
    """Two processes can run one answered request: the one that did not take it must not fail the other's live send."""
    seen = []
    monkeypatch.setattr(adhoc, "catch_up", lambda card: seen.append(decisions.for_ledger(card)[0]["status"]))
    world.send({"action": "send"})
    assert seen == ["executing"]


def test_a_send_back_cut_off_before_its_prompt_was_fixed_is_offered_again(world, monkeypatch):
    def die(card):
        raise KeyboardInterrupt
    monkeypatch.setattr(adhoc, "catch_up", die)
    with pytest.raises(KeyboardInterrupt):
        world.send({"text": "And add a test."})
    [req] = decisions.for_ledger(CARD)
    assert req["status"] == "executing"
    decisions.recover(req)
    [again] = world.asked()
    assert "And add a test." in again["feedback"]


@pytest.mark.parametrize("stuck", ["tree", "prompt", "crash"])
def test_an_automatic_send_back_that_fails_asks_the_human_and_says_why(world, stuck, monkeypatch):
    if stuck == "tree":
        (world.tree / "other.py").write_text("mine\n")
    elif stuck == "prompt":
        world.refuse = "Not sent: the builder was busy"
    else:
        monkeypatch.setattr(decisions, "wire_text", lambda *args: 1 / 0)
    world.flush()
    world.flush()
    [req] = world.asked()
    text = req["questions"][0]["text"]
    assert text.startswith("**Should the builder fix the merge conflict?")
    assert "conflicts with main" in text and "same lines" not in text  # true for a deleted file too
    assert {"tree": "uncommitted", "prompt": "the builder was busy", "crash": "division by zero"}[stuck] in text


def test_a_full_access_builder_is_told_and_its_worktree_is_untouched(plain):
    plain.flush()
    plain.flush()
    assert len(plain.typed) == 1 and "origin/main" in plain.typed[0] and "Push the revision" in plain.typed[0]
    assert plain.status() == "" and not plain.merging()


# -- the end of the coder's turn


def test_a_file_that_still_holds_markers_is_never_committed(world):
    world.flush()
    for _ in range(2):
        world.stop()
        git(world.tree, "add", "-A")  # a finish that crashed after it staged
    assert world.at() == world.head and "still has conflict markers" in runs.log_path().read_text()


def test_the_markers_of_a_renamed_file_are_refused(world):
    """git adds the path to both labels: "<<<<<<< HEAD:app.py"."""
    same = "".join(f"line {n}\n" for n in range(20))
    git(world.other, "checkout", "-q", "-B", "fix/x", "origin/main")
    commit(world.other, "main", app=f"{same}x = 1\n")
    git(world.tree, "fetch", "-q", "origin")
    git(world.tree, "reset", "-q", "--hard", "origin/main")
    (world.tree / "app.py").write_text(f"{same}x = 2\n")
    git(world.tree, "commit", "-qam", "ours")
    git(world.tree, "push", "-q", "-f", "origin", "fix/x")
    git(world.other, "mv", "app.py", "new.py")
    commit(world.other, "main", new=f"{same}x = 3\n")
    head = world.at()
    world.flush()
    assert "<<<<<<< HEAD:app.py" in (world.tree / "new.py").read_text()
    world.stop()
    assert world.at() == head


def test_marker_text_in_a_file_that_did_not_conflict_is_no_marker(world):
    commit(world.other, "main", other="<<<<<<< HEAD\n")
    world.flush()
    (world.tree / "app.py").write_text("x = 5\n")
    world.stop()
    assert world.at() != world.head


@pytest.mark.parametrize("text", ["x = 5\n", "x = 2\n"], ids=["both", "ours"])
def test_a_resolved_conflict_is_a_merge_commit_and_is_reviewed_again(world, text):
    git(world.other, "checkout", "-q", "HEAD~1", "--", "other.py")
    commit(world.other, "main")  # only app.py differs: resolved to our side, the index is HEAD's
    world.flush()
    (world.tree / "app.py").write_text(text)
    world.stop()
    parents = git(world.tree, "rev-list", "--parents", "-n1", "HEAD").split()[1:]
    assert parents == [world.head, git(world.other, "rev-parse", "HEAD")] and not world.merging()
    assert (world.tree / "app.py").read_text() == text and review_cards(world.board) == {"t_wait1": "done"}


# -- a failure asks


def test_a_coder_that_stops_blocked_makes_one_request_with_choices(world):
    world.flush()
    (world.tree / "BLOCKED.md").write_text("Two rules disagree\n")
    world.stop()
    world.stop()
    [req] = world.asked()
    assert "Two rules disagree" in req["questions"][0]["text"] and req["choices"] == [[decisions.SEND, decisions.DONT]]
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "send"})
    decisions.execute(req["id"])
    assert len(world.typed) == 2 and "app.py" in world.typed[1]


@pytest.mark.parametrize("kind", ["world", "plain"])
def test_a_builder_that_stays_stopped_makes_one_request_with_choices(kind, request):
    world = request.getfixturevalue(kind)
    world.flush()
    world.stop("stalled", nudge=None)
    world.stop("stalled", nudge=None)
    assert len(world.asked()) == 1


def test_a_blocked_revision_with_no_conflict_makes_no_request(world):
    world.mergeable = "MERGEABLE"
    git(world.other, "revert", "--no-edit", "HEAD")
    git(world.other, "push", "-q", "origin", "main")
    world.send({"action": "send"})
    (world.tree / "BLOCKED.md").write_text("No\n")
    world.stop()
    assert world.asked() == []


@pytest.mark.parametrize("agent", ["idle", "working", "herdr-down"])
def test_dont_send_only_closes_the_request(world, agent):
    world.flush()
    (world.tree / "app.py").write_text("x = 5\n")
    world.board["agent"] = agent
    assert world.send({"action": "cancel"})["status"] == "done"
    assert world.merging() and (world.tree / "app.py").read_text() == "x = 5\n"
    world.board["agent"] = "idle"
    world.send({"action": "send"})  # the next send-back goes on with it
    assert "app.py" in world.typed[-1] and (world.tree / "app.py").read_text() == "x = 5\n"


def test_the_re_review_ends_an_open_conflict_question(world):
    world.flush()
    (world.tree / "BLOCKED.md").write_text("Two rules disagree\n")
    world.stop()
    assert len(world.asked()) == 1
    (world.tree / "BLOCKED.md").unlink()
    (world.tree / "app.py").write_text("x = 5\n")
    world.stop()
    assert world.at() != world.head and world.asked() == []


def test_a_merge_tap_on_a_conflict_says_so_in_plain_words(world):
    req = decisions.create("build", CARD, run=decisions.run_of(CARD), head=world.head, base="main", pr=PR["url"],
                           status="answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    assert decisions.load(req["id"])["outcome"] == "the pull request conflicts with main, so GitHub cannot merge it"


# -- the builder's session is gone


@pytest.mark.parametrize("kind", ["world", "plain"])
def test_a_gone_session_asks_once_for_each_head_and_offers_no_send(kind, request):
    world = request.getfixturevalue(kind)
    world.board["agent"] = None
    world.flush()
    world.flush()
    [req] = decisions.for_ledger(CARD)
    text = req["questions"][0]["text"]
    assert req["choices"] == [[conflicts.BY_HAND, conflicts.LEAVE]] and "`origin/main` into `fix/x`" in text
    assert decisions.SEND not in text and world.typed == []
    decisions.transition(req["id"], ("open",), "answered", answer={"action": req["actions"][0]})
    decisions.execute(req["id"])
    world.flush()
    [req] = decisions.for_ledger(CARD)
    assert req["status"] == "done" and world.typed == [] and not world.merging()


def test_a_new_head_that_still_conflicts_asks_anew_and_ends_the_old_question(world):
    world.board["agent"] = None
    world.flush()
    world.push_outside()
    world.flush()
    new, old = decisions.for_ledger(CARD)
    assert (new["status"], old["status"]) == ("open", "stale") and new["head"] != old["head"]


def test_a_host_that_cannot_answer_is_not_a_gone_session(world):
    world.board["agent"] = "herdr-down"
    world.flush()
    assert decisions.for_ledger(CARD) == []


def test_no_command_reopens_a_finished_runs_session(world, capsys):
    """conflicts.request says so: when recover learns to, that text must name it."""
    world.board["agent"] = None
    for how in ({}, {"resend": True}, {"adopt": True}):
        assert adhoc.recover(CARD, **how) == 1
        assert f"card {CARD} is done; only a ready card" in capsys.readouterr().err


# -- a push from another checkout (issue 227)


def test_the_merge_starts_from_a_commit_pushed_from_another_checkout(world):
    new = world.push_outside()
    world.send({"action": "send"})
    assert world.at() == new and world.merging() and "app.py" in world.typed[0]


def quiet(world, monkeypatch, flushes=3):
    """What some flushes log, each past the idle clock."""
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    for _ in range(flushes):
        world.flush()
    return said


def test_an_outside_push_during_a_merge_asks_once_and_touches_nothing(world, monkeypatch):
    world.flush()
    (world.tree / "app.py").write_text("x = 5\n")
    new = world.push_outside()
    said = quiet(world, monkeypatch)
    assert said == [] and world.merging() and world.at() == world.head and len(world.typed) == 1
    assert (world.tree / "app.py").read_text() == "x = 5\n"
    [req] = world.asked()
    text = req["questions"][0]["text"]
    assert req["head"] == new and f"git -C {world.tree} merge --abort" in text and "drops the coder's edits" in text
    assert decisions.SEND not in text
    (world.tree / "other.py").write_text("a = 9\n")  # merged with no conflict, then edited
    with pytest.raises(subprocess.CalledProcessError):
        git(world.tree, "merge", "--abort")
    assert f"git -C {world.tree} reset --hard" in text
    git(world.tree, "reset", "--hard")
    assert not world.merging() and world.status() == ""


def test_a_merge_under_way_after_an_outside_push_is_not_reviewed_or_logged(world, monkeypatch):
    """The send-back names the old head, and the worktree is at the pushed one."""
    old = world.head
    new = world.push_outside()
    req = decisions.make_feedback({"ledger": CARD, "run": decisions.run_of(CARD), "head": old, "base": "main",
                                   "pr": PR["url"], "cycle": 1}, "Rename it.", status="answered",
                                  answer={"action": "send"})
    decisions.execute(req["id"])
    (world.tree / "app.py").write_text("x = 2\n")
    git(world.tree, "checkout", "-q", "HEAD", "--", "app.py", "other.py")  # the index is HEAD's: nothing is dirty
    assert quiet(world, monkeypatch) == [] and review_cards(world.board) == {} and world.at() == new


def test_a_merge_whose_prompt_never_arrived_is_neither_logged_nor_paged(world, monkeypatch):
    monkeypatch.setattr(adhoc, "IDLE_AFTER", 0)
    sent = world.send({"action": "send"})
    (runs.run_dir(CARD) / "prompt-seen.jsonl").unlink()
    assert sent["status"] == "done" and world.merging()
    assert quiet(world, monkeypatch, 4) == [] and review_cards(world.board) == {}


def test_a_send_back_that_was_not_sent_leaves_no_merge(world):
    """Not sent, then Don't send, then a person pushes a fix: the worktree follows it."""
    world.refuse = "Not sent: the builder was busy"
    world.flush()
    assert not world.merging() and world.status() == ""
    [req] = world.asked()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "cancel"})
    decisions.execute(req["id"])
    world.push_outside()
    world.mergeable = "MERGEABLE"
    world.flush()
    assert not world.merging() and world.status() == "" and world.asked() == []


def test_a_merge_that_was_there_before_a_send_stays_when_the_send_fails(world):
    world.flush()
    (world.tree / "app.py").write_text("x = 5\n")
    world.refuse = "Not sent: the builder was busy"
    world.send({"action": "send"})
    assert world.merging() and (world.tree / "app.py").read_text() == "x = 5\n"


def test_an_unconfirmed_merge_the_human_declines_asks_once(world):
    world.refuse = "Delivery could not be confirmed"
    world.flush()
    assert world.merging()
    for questions in (1, 1, 0):  # the retry, then one question about the merge, then nothing more for this head
        assert len(world.asked()) == questions
        for req in world.asked():
            decisions.transition(req["id"], ("open",), "answered", answer={"action": "cancel"})
            decisions.execute(req["id"])
        world.flush()


def test_a_declined_question_about_a_delivered_merge_is_not_asked_again(world):
    world.flush()
    (world.tree / "BLOCKED.md").write_text("Two rules disagree\n")
    world.stop()
    [req] = world.asked()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "cancel"})
    decisions.execute(req["id"])
    world.flush()
    assert world.asked() == []


def test_a_question_about_an_older_head_ends_during_a_merge(world):
    world.flush()
    (world.tree / "BLOCKED.md").write_text("Two rules disagree\n")
    world.stop()  # a wait card is open too
    [old] = world.asked()
    new = world.push_outside()
    world.flush()
    assert decisions.load(old["id"])["status"] == "stale" and [r["head"] for r in world.asked()] == [new]


def test_a_late_stop_never_commits_a_conflict_no_one_was_told_about(world):
    """A file deleted on the base has no markers: git's own choice would pass the check."""
    git(world.other, "rm", "-q", "app.py")
    git(world.other, "commit", "-q", "-m", "gone")
    git(world.other, "push", "-q", "origin", "main")
    world.refuse = "Delivery could not be confirmed"
    world.flush()
    assert world.merging() and "<<<<" not in (world.tree / "app.py").read_text()
    world.stop()
    assert world.at() == world.head and world.merging()
    world.refuse = None
    [req] = world.asked()
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "send"})
    decisions.execute(req["id"])
    world.stop()
    assert world.at() != world.head and not world.merging()
