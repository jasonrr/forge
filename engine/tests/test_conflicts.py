"""A finished pull request that conflicts with its base gets a run that resolves it and lands on it. Real git in a
temporary folder, the marker check run for real; the machine, the agents and GitHub's answers are fakes."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.config as config
import muster.conflicts as conflicts
import muster.core as core
import muster.decisions as decisions
import muster.events as events
import muster.pipeline as pipeline
import muster.publish as publish
import muster.runs as runs
import muster.sandbox as sandbox
import muster.states as states
from tests import steps, stored
from tests.test_outside_push import git
from tests.test_pipeline_loop import stop_sessions
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, RUN, clone, machine  # noqa: F401 - fixtures

URL = "https://github.com/o/r/pull/7"
NASTY = "a b's $x.txt"


def commit(where, **files):
    for name, text in files.items():
        path = where / name.replace("__", ".")
        path.unlink() if text is None else path.write_text(text)
    git(where, "add", "-A")
    git(where, "commit", "-q", "-m", "c")
    return git(where, "rev-parse", "HEAD")


@pytest.fixture
def w(machine, clone, srt, tmp_path, monkeypatch):
    """A finished run whose pull request conflicts with main: in one file's text, and in one that main deleted."""
    origin, here, tree = tmp_path / "origin.git", clone["path"], tmp_path / "tree"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(here))
    git(here, "checkout", "-q", "-b", "main")
    git(here, "config", "user.name", "Op")
    git(here, "config", "user.email", "op@x")
    commit(here, **{NASTY: "one\n", "gone": "old\n", "rst": "Title\n=======\n<<<<<<< not git's\n"})
    (here / ".git" / "info" / "exclude").write_text("*.txt\n")  # tracked all the same
    git(here, "push", "-q", "origin", "main")
    git(here, "worktree", "add", "-q", "-b", "fix/x", str(tree))
    head = commit(tree, **{NASTY: "two\n", "gone": "new\n"})
    git(tree, "push", "-q", "origin", "fix/x")
    theirs = commit(here, **{NASTY: "three\n", "gone": None, "more": "m\n"})
    git(here, "push", "-q", "origin", "main")
    fake, world = core.run, machine["world"]
    s = {"machine": machine, "world": world, "here": here, "tree": tree, "origin": origin, "head": head, "theirs": theirs,
         "pr": {"url": URL, "state": "OPEN", "isDraft": False, "mergeable": "CONFLICTING", "baseRefName": "main"},
         "gh": [], "crash": None}

    def run(argv, env=None, timeout=300):
        if argv[3:] == ["remote", "get-url", "origin"]:
            return "git@github.com:o/r.git\n"
        if argv[0] == "gh" and argv[1] == "pr":
            s["gh"].append(argv)
            pr = {**s["pr"], "headRefOid": git(origin, "rev-parse", "fix/x")}
            if argv[2] == "list":
                return json.dumps([pr] if argv[argv.index("--head") + 1] == "fix/x" else [])
            assert argv[2] in ("view", "comment") and argv[3] == URL, argv
            return json.dumps({**pr, "comments": []})
        if argv[0] in ("git", "sh"):
            env = {**(env or os.environ), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
            done = subprocess.run(argv, env=env, capture_output=True, text=True)
            if done.returncode:
                raise core.CommandError(f"{' '.join(argv[:3])}: exit {done.returncode}\n{done.stderr.strip()}")
            if s["crash"] and s["crash"] in argv:
                s["crash"] = None
                raise KeyboardInterrupt
            return done.stdout
        if argv[:3] == ["herdr", "worktree", "create"]:
            out = world.handle(argv)
            git(here, "worktree", "add", "-q", argv[argv.index("--path") + 1], argv[argv.index("--branch") + 1])
            return out
        if argv[:3] == ["herdr", "worktree", "remove"]:
            assert "--force" in argv
            [path] = [p for p, each in world.worktrees.items() if each["workspace"] == argv[4]]
            del world.worktrees[path]
            git(here, "worktree", "remove", "--force", path)
            return ""
        return fake(argv, env=env)
    monkeypatch.setattr(core, "run", run)

    def walled(command, cwd, contract, directory, name):
        done = subprocess.run(["bash", "-c", f"cd '{cwd}' && {command}"], capture_output=True, text=True)
        if done.returncode:
            raise core.CommandError(done.stderr)
        return done.stdout
    monkeypatch.setattr(sandbox, "run", walled)
    monkeypatch.setattr(pipeline, "lens_text", lambda run: "- correctness: attack logic")
    monkeypatch.setattr(conflicts, "LOOK", 0)
    role = {"verify": "test -f more # with a comment", "tree_git_dir": git(tree, "rev-parse", "--absolute-git-dir"),
            "git_dir": str(here / ".git"), "git_pointer": (tree / ".git").read_text()}
    core.save_json(runs.run_dir(CARD) / "run.json",
                   {**RUN, **role, "clone": str(here), "worktree": str(tree), "closed": True})
    stored.put(CARD, "finished")
    world.live_agent(RUN["pane"], RUN["workspace"], "builder", str(tree))
    return s


def look():
    conflicts.notice(runs.load(CARD))


def made():
    """The conflict runs there are, as their records."""
    return [r for r in (runs.load(p.parent.name) for p in runs.runs_dir().glob("*/run.json")) if r.get("lands")]


def flushed(w, run):
    """Every session of the run ends its turn, then one flush."""
    for rec in pipeline.load(run["card"])["sessions"]:
        w["world"].agents[rec["pane"]]["agent_status"] = "idle"
    stop_sessions(run["card"])
    pipeline.advance(runs.load(run["card"]))
    return pipeline.load(run["card"])


def resolve(run, **files):
    for name, text in ({NASTY: "two and three\n", "gone": None} | files).items():
        path = Path(run["worktree"]) / name
        path.unlink(missing_ok=True) if text is None else path.write_text(text)


def reviewed(w, run, *severities):
    """The coder's turn ends, the reviewer reports, its turn ends."""
    state = flushed(w, run)
    assert state["step"] == "review", state["why"]
    Path(state["sessions"][0]["out"]).write_text(json.dumps({"findings": [
        {"severity": s, "verdict": "confirmed", "where": "a:1", "summary": "a note", "scenario": "x"} for s in severities]}))
    return flushed(w, run)


def ready_to_land(w):
    look()
    [run] = made()
    resolve(run)
    assert reviewed(w, run)["step"] == "land"
    return run


def tip(w):
    return git(w["origin"], "rev-parse", "fix/x")


def landed(w, run):
    """The merge is on the pull request, its review is due in the finished run's record, and the conflict run is gone."""
    due = runs.load(CARD).get("review_due") or {}
    return (due.get("head") == tip(w) and states.name_of(run["card"]) == "gone"
            and pipeline.load(run["card"])["step"] is None)


def test_a_conflict_is_resolved_in_a_copy_reviewed_and_landed_as_one_merge(w):
    old = decisions.create("build", CARD, head=w["head"])["id"]
    before = git(w["here"], "status", "--porcelain"), git(w["here"], "rev-parse", "HEAD")
    look()
    look()  # one run for this head
    [run] = made()
    assert (git(w["here"], "status", "--porcelain"), git(w["here"], "rev-parse", "HEAD")) == before
    marked = git(run["worktree"], "rev-parse", "HEAD")
    assert git(run["worktree"], "rev-parse", "HEAD^1", "HEAD^2").split() == [w["head"], w["theirs"]]
    assert "<<<<<<< " + w["head"] in (Path(run["worktree"]) / NASTY).read_text()
    brief = (runs.run_dir(run["card"]) / "brief.md").read_text()
    assert "> CONFLICT (modify/delete): gone" in brief and "reused from an earlier launch" not in brief
    state = flushed(w, run)  # nothing resolved: the check finds git's markers and says where
    assert state["step"] == "coder" and NASTY in state["feedback"] and state["tasks"][0]["rounds"] == 1
    resolve(run)
    state = reviewed(w, run)
    assert state["step"] == "land" and tip(w) == w["head"]  # nothing pushed before the review passed
    assert f"git diff {marked}..HEAD" in (runs.run_dir(run["card"]) / "brief.md").read_text()
    flushed(w, run)
    new = tip(w)
    assert git(w["origin"], "rev-parse", f"{new}^1", f"{new}^2").split() == [w["head"], w["theirs"]]
    assert git(w["origin"], "ls-tree", "--name-only", new).split("\n") == [NASTY, "more", "rst"]
    assert git(w["origin"], "show", f"{new}:{NASTY}") == "two and three"
    assert git(w["origin"], "log", "-1", "--format=%an %s", new) == "Op Merge main into fix/x"
    assert git(w["origin"], "for-each-ref", "--format=%(refname)").split() == ["refs/heads/fix/x", "refs/heads/main"]
    assert decisions.load(old)["status"] == "stale"
    assert runs.load(CARD)["review_due"] == {"head": new, "cycle": None}
    assert landed(w, run)
    assert states.standing(run["card"]) == "gone" and not Path(run["worktree"]).exists()
    assert git(w["here"], "branch", "--list", "chore/*") == "" and git(w["tree"], "rev-parse", "HEAD") == w["head"]
    assert list(runs.run_dir(run["card"]).glob("*.patch")) == []
    assert {argv[2] for argv in w["gh"]} == {"list", "view"}  # it edits and comments on nothing
    runs.flush()
    assert landed(w, run)


def test_a_merge_that_is_right_as_git_left_it_needs_no_change(w):
    git(w["tree"], "checkout", "-q", "HEAD~1", "--", NASTY)
    git(w["tree"], "commit", "-q", "-m", "back")
    git(w["tree"], "push", "-q", "origin", "fix/x")  # only the deleted file conflicts now: no marker anywhere
    look()
    [run] = made()
    assert reviewed(w, run)["step"] == "land"
    flushed(w, run)
    assert git(w["origin"], "show", "fix/x:gone") == "new"


def test_a_crash_after_the_push_lands_once(w):
    run = ready_to_land(w)
    w["crash"] = "push"
    with pytest.raises(KeyboardInterrupt):
        flushed(w, run)
    new = tip(w)
    assert new != w["head"] and not landed(w, run)
    git(w["tree"], "fetch", "-q", "origin", "fix/x")
    git(w["tree"], "merge", "-q", "--ff-only", new)  # adhoc.revised followed the branch meanwhile
    flushed(w, run)
    assert tip(w) == new and landed(w, run) and states.standing(run["card"]) == "gone"


def pushed_by_another(w):
    other = w["here"].parent / "other"
    git(w["here"].parent, "clone", "-q", "-b", "fix/x", str(w["origin"]), str(other))
    new = commit(other, theirs="t\n")
    git(other, "push", "-q", "origin", "fix/x")
    return new


def test_a_push_by_someone_else_ends_the_run_and_the_next_look_starts_from_it(w):
    run = ready_to_land(w)
    new = pushed_by_another(w)
    flushed(w, run)
    assert tip(w) == new and states.standing(run["card"]) == "gone" and not landed(w, run)
    assert decisions.for_run_card(run["card"]) == []
    look()
    assert [r["lands"]["head"] for r in made() if states.standing(r["card"]) != "gone"] == [new]


def test_a_push_github_does_not_show_yet_is_not_overwritten(w, monkeypatch):
    run = ready_to_land(w)
    monkeypatch.setattr(conflicts, "over", lambda run, state: False)
    new = pushed_by_another(w)
    flushed(w, run)
    assert tip(w) == new and states.standing(run["card"]) == "gone" and decisions.for_run_card(run["card"]) == []


def test_a_merge_elsewhere_takes_the_open_question_back(w):
    look()
    [run] = made()
    (Path(run["worktree"]) / "BLOCKED.md").write_text("Need: help\n")
    flushed(w, run)
    [req] = decisions.for_run_card(run["card"])
    assert req["choices"] == [["Retry", "Stop the pipeline"]]
    w["pr"]["state"] = "MERGED"
    flushed(w, run)
    assert decisions.load(req["id"])["status"] == "stale" and not Path(run["worktree"]).exists()


@pytest.mark.parametrize("word", ["Stop the pipeline", "skip"])
def test_stop_retains_the_copy_and_leaves_the_pull_request(w, word):
    look()
    [run] = made()
    (Path(run["worktree"]) / "BLOCKED.md").write_text("Need: help\n")
    flushed(w, run)
    [req] = decisions.for_run_card(run["card"])
    decisions.transition(req["id"], ("open",), "answered", answer={req["questions"][0]["text"]: word})
    assert flushed(w, run)["step"] == "stopped" and tip(w) == w["head"] and Path(run["worktree"]).exists()
    assert "keeps its conflicts" in states.blocked(run["card"])["text"]
    look()
    assert len(made()) == 1  # not again for this head


def test_a_copy_that_does_not_hold_the_pull_request_is_never_pushed(w):
    run = ready_to_land(w)
    state = pipeline.load(run["card"])
    state["tasks"][0]["head"] = w["theirs"]
    steps.save(run["card"], state)
    flushed(w, run)
    assert tip(w) == w["head"] and len(decisions.for_run_card(run["card"])) == 1


def test_a_refused_push_asks(w):
    run = ready_to_land(w)
    hook = w["origin"] / "hooks" / "pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho protected branch >&2; exit 1\n")
    hook.chmod(0o755)
    flushed(w, run)
    [req] = decisions.for_run_card(run["card"])
    assert "The pull request: publishing failed" in req["questions"][0]["text"]
    hook.unlink()
    decisions.transition(req["id"], ("open",), "answered", answer={req["questions"][0]["text"]: "Retry"})
    flushed(w, run)
    flushed(w, run)
    assert tip(w) != w["head"] and landed(w, run)


@pytest.mark.parametrize("busy", ["turn", "edit", "commit", "send-back"])
def test_a_builder_at_work_is_not_disturbed(w, busy):
    agent = w["world"].agents[RUN["pane"]]

    def work():
        if busy == "turn":
            agent["agent_status"] = "working"
        elif busy == "edit":
            (w["tree"] / "gone").write_text("edit")
        elif busy == "commit":
            commit(w["tree"], mine="m")
        else:
            decisions.create("feedback", CARD, head=w["head"], status="answered")

    run = ready_to_land(w)
    work()
    assert flushed(w, run)["step"] == "land" and tip(w) == w["head"] and decisions.for_run_card(run["card"]) == []
    stored.put(run["card"], "gone")
    look()
    assert len(made()) == 1


@pytest.mark.parametrize("change", [{"mergeable": "UNKNOWN"}, {"mergeable": "MERGEABLE"}, {"isDraft": True},
                                    {"state": "CLOSED"}, {"baseRefName": "dev"}, {"isCrossRepository": True}])
def test_no_run_without_a_conflict_on_the_runs_own_open_pull_request(w, change):
    w["pr"].update(change)
    look()
    assert made() == []


def test_a_conflict_only_github_sees_is_merged_all_the_same(w):
    git(w["tree"], "reset", "-q", "--hard", "HEAD~1")
    commit(w["tree"], mine="m\n")
    git(w["tree"], "push", "-q", "--force", "origin", "fix/x")
    look()
    [run] = made()
    assert reviewed(w, run)["step"] == "land"
    flushed(w, run)
    assert git(w["origin"], "ls-tree", "--name-only", "fix/x").split("\n") == [NASTY, "mine", "more", "rst"]
    look()  # GitHub still says CONFLICTING: the branch holds all of main, so nothing starts again
    assert len(made()) == 1


def cannot():
    """The texts of the waits that say why a conflict waits."""
    return [r["detail"] for r in waits() if conflicts.CANNOT in r["detail"]]


def waits(status=None):
    found = decisions.read_all(False, waits=True) + decisions.read_all(True, waits=True)
    return [r for r in found if r.get("kind") == decisions.WAIT and r["run_card"] == CARD and status in (None, r["status"])]


def test_tell_says_once_per_head_and_closes_with_no_reason(w):
    run = runs.load(CARD)
    conflicts.tell(run, "PR #7", "b")
    assert len(waits("open")) == 1 and len(cannot()) == 1
    first = waits("open")[0]["id"]
    conflicts.tell(run, "PR #7", "b, again")
    assert [r["id"] for r in waits()] == [first] and len(cannot()) == 1  # the same head: said once
    conflicts.tell(run, "PR #8", "c")
    assert [r["status"] for r in waits() if r["id"] == first] == ["done"]
    assert len(waits("open")) == 1 and waits("open")[0]["key"] == f"{CARD}:conflicts:PR #8"
    conflicts.tell(run)
    assert waits("open") == []


def test_a_carried_conflict_is_not_told_again(w):
    run = runs.load(CARD)
    conflicts.tell(run, "PR #7 at abc", "b")
    old = waits("open")[0]
    decisions.transition(old["id"], ("open",), "done")  # as the old code left it: only the card and its marker file
    stored.old_card("t_0000c0f1", "blocked", text=old["detail"])
    (runs.run_dir(CARD) / core.WAIT_KIND).write_text("t_0000c0f1")
    events.carry_wait(CARD)
    carried = decisions.wait(CARD)
    conflicts.tell(run, "PR #7 at abc", "b")
    assert waits("open") == [carried] and len(waits()) == 2


def test_tell_does_not_close_a_wait_another_kind_opened(w):
    stored.wait(CARD, opened="asked", detail=conflicts.CANNOT + "PR #7. Cause: x", key=f"{CARD}:conflicts:PR #7")
    conflicts.tell(runs.load(CARD))
    assert len(waits("open")) == 1


def test_a_conflict_that_waits_for_an_hour_is_told_once_with_its_cause(w, monkeypatch):
    agent = w["world"].agents[RUN["pane"]]
    (w["tree"] / "gone").write_text("edit")
    look()
    look()
    assert cannot() == []
    monkeypatch.setattr(conflicts, "PATIENCE", 0)
    agent["agent_status"] = "working"
    look()
    assert cannot() == []  # a turn is no cause
    agent["agent_status"] = "idle"
    look()
    look()
    [text] = cannot()
    assert text.startswith(conflicts.CANNOT + "PR #7") and "has changes that are not committed" in text
    git(w["tree"], "checkout", "-q", "--", "gone")
    look()
    assert len(made()) == 1 and decisions.wait(CARD) is None


def test_the_wait_closes_when_the_human_leaves_the_pull_request_open(w, monkeypatch):
    (w["tree"] / "gone").write_text("edit")
    monkeypatch.setattr(conflicts, "PATIENCE", 0)
    look()
    assert len(cannot()) == 1
    rid = decisions.create("build", CARD, head=w["head"])["id"]
    decisions.transition(rid, ("open",), "done", answer={"action": "nothing"})
    look()
    assert decisions.wait(CARD) is None


def test_a_started_run_ends_the_hour(w):
    (w["tree"] / "gone").write_text("edit")
    look()
    assert "since" in json.loads((runs.run_dir(CARD) / "conflicts-seen").read_text())
    git(w["tree"], "checkout", "-q", "--", "gone")
    look()
    assert made() and "since" not in json.loads((runs.run_dir(CARD) / "conflicts-seen").read_text())


def test_a_failing_git_is_told_after_an_hour_too(w, monkeypatch):
    git(w["here"], "remote", "set-url", "origin", "/nonexistent")
    look()
    assert cannot() == []
    monkeypatch.setattr(conflicts, "PATIENCE", 0)
    look()
    assert len(cannot()) == 1 and "/nonexistent" in cannot()[0]


def test_a_landing_that_waits_for_an_hour_is_told_and_lands_when_it_can(w, monkeypatch):
    run = ready_to_land(w)
    (w["tree"] / "gone").write_text("edit")
    flushed(w, run)
    flushed(w, run)
    assert cannot() == []
    monkeypatch.setattr(conflicts, "PATIENCE", 0)
    flushed(w, run)
    flushed(w, run)
    assert len(cannot()) == 1 and tip(w) == w["head"]
    w["pr"]["mergeable"] = "MERGEABLE"
    look()  # GitHub's new answer does not close the wait: the landing still waits, and would open it again
    flushed(w, run)
    assert len(cannot()) == 1 and decisions.wait(CARD)
    git(w["tree"], "checkout", "-q", "--", "gone")
    flushed(w, run)
    assert tip(w) != w["head"] and landed(w, run)


def test_the_prepare_command_runs_on_the_bases_files_and_no_session_starts_on_them(w, monkeypatch):
    # fails on git's conflict markers, as npm ci does on a conflicted package.json
    monkeypatch.setitem(config.settings, "role_prepare", ["o/r=! grep -q '^<<<<<<< [0-9a-f]' *.txt && test ! -e gone && touch installed"])
    real, killed = sandbox.run, []

    def once(command, cwd, contract, directory, name):
        out = real(command, cwd, contract, directory, name)
        if name == "prepare" and not killed:
            killed.append(Path(cwd))
            raise core.CommandError("killed after the command")
        return out
    monkeypatch.setattr(sandbox, "run", once)
    look()
    [run] = made()
    assert states.blocked(run["card"])["kind"] == "capability" and w["world"].submitted == []
    assert adhoc.recover(run["card"]) == 0
    run = runs.load(run["card"])
    assert git(run["worktree"], "status", "--porcelain") == "?? installed"
    assert json.loads((runs.run_dir(run["card"]) / "untracked.json").read_text()) == ["?? installed"]
    resolve(run)
    reviewed(w, run)
    flushed(w, run)
    assert "installed" not in git(w["origin"], "ls-tree", "--name-only", "fix/x").split("\n")


def test_a_launch_that_was_killed_is_resumed_by_the_next_flush(w):
    look()
    [run] = made()
    state = pipeline.load(run["card"])
    steps.save(run["card"], {**state, "sessions": []})
    core.save_json(runs.run_dir(run["card"]) / "run.json",
                   {k: v for k, v in run.items() if k not in ("launched", "pane", "workspace", "worktree")})
    w["machine"]["calls"].clear()
    pipeline.advance(runs.load(run["card"]))
    assert runs.load(run["card"])["launched"] and len(pipeline.load(run["card"])["sessions"]) == 1


@pytest.mark.parametrize("choice", ["left open", "archived"])
def test_a_landing_the_human_has_since_declined_is_not_pushed(w, choice):
    run = ready_to_land(w)
    if choice == "archived":
        stored.put(CARD, "gone")
    else:
        rid = decisions.create("build", CARD, head=w["head"])["id"]
        decisions.transition(rid, ("open",), "done", answer={"action": "nothing"})
    flushed(w, run)
    assert tip(w) == w["head"] and states.standing(run["card"]) == "gone" and not landed(w, run)
    assert len(list(runs.run_dir(run["card"]).glob("discarded-*.patch"))) == 1


def test_the_reviewers_notes_go_on_the_pull_request(w):
    look()
    [run] = made()
    resolve(run)
    assert reviewed(w, run, "p3")["step"] == "land"
    [said] = [argv[-1] for argv in w["gh"] if argv[2] == "comment"]
    assert "a note" in said and said.endswith(f"<!-- muster:merge-{w['head'][:12]}-task-1-p3 -->")


def test_a_copy_that_could_not_be_saved_stays_until_the_next_try(w, monkeypatch):
    look()
    [run] = made()
    resolve(run)
    (Path(run["worktree"]) / "BLOCKED.md").write_text("Need: help\n")
    flushed(w, run)
    [req] = decisions.for_run_card(run["card"])
    save = publish.set_aside
    monkeypatch.setattr(publish, "set_aside", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    decisions.transition(req["id"], ("open",), "answered", answer={req["questions"][0]["text"]: "Stop the pipeline"})
    assert flushed(w, run)["step"] == "stopped" and (Path(run["worktree"]) / NASTY).read_text() == "two and three\n"
    monkeypatch.setattr(publish, "set_aside", save)
    card = run["card"]
    stored.put(card, "gone")
    look()
    [patch] = runs.run_dir(card).glob("discarded-*.patch")
    assert "+two and three" in patch.read_text()
    assert len([r for r in made() if states.standing(r["card"]) != "gone"]) == 1


def test_a_launch_that_fails_after_its_card_closes_the_older_wait(w, monkeypatch):
    can = publish.can_push
    monkeypatch.setattr(publish, "can_push", lambda repo: False)
    look()
    assert len(cannot()) == 1
    monkeypatch.setattr(publish, "can_push", can)
    monkeypatch.setattr(pipeline, "begin", lambda *a: (_ for _ in ()).throw(core.CommandError("no multiplexer")))
    look()
    assert states.blocked(made()[0]["card"])["kind"] == "capability" and decisions.wait(CARD) is None


@pytest.mark.parametrize("action, runs_made", [("nothing", 0), ("send-back", 1)])
def test_a_head_left_open_stays_and_one_sent_back_in_vain_does_not(w, action, runs_made):
    req = decisions.create("build", CARD, head=w["head"])
    decisions.transition(req["id"], ("open",), "done", answer={"action": action})
    look()
    assert len(made()) == runs_made


def test_a_launch_that_is_refused_tells_the_human_once_and_its_wait_closes_when_it_works(w, monkeypatch):
    can = publish.can_push
    monkeypatch.setattr(publish, "can_push", lambda repo: False)
    look()
    look()
    [text] = cannot()
    assert text.startswith(conflicts.CANNOT + "PR #7") and "cannot push to o/r" in text
    assert made() == [] and git(w["here"], "branch", "--list", "chore/*") == ""
    monkeypatch.setattr(publish, "can_push", can)
    look()
    assert len(made()) == 1 and [r["status"] for r in waits()] == ["done"]


def test_the_flush_looks_at_a_closed_run_even_when_its_revision_look_fails(w, monkeypatch):
    monkeypatch.setattr(adhoc, "revised", lambda run, requests=None, prs=None: (_ for _ in ()).throw(core.CommandError("multiplexer down")))
    runs.flush()
    assert len(made()) == 1
    monkeypatch.setattr(conflicts, "LOOK", 300)
    w["gh"].clear()
    look()
    assert w["gh"] == []


def test_landing_does_not_stall_a_run_that_was_sent_back(w, monkeypatch):
    rid = decisions.create("feedback", CARD, head=w["head"], cycle=1)["id"]
    decisions.transition(rid, ("open",), "done", **decisions.ended_as("delivered"))
    monkeypatch.setattr(adhoc, "stall", lambda *a: pytest.fail("the landed merge is not the builder's to finish"))
    run = ready_to_land(w)
    flushed(w, run)
    adhoc.revised(runs.load(CARD))
    assert git(w["tree"], "rev-parse", "HEAD") == tip(w) and landed(w, run)
    assert runs.load(CARD)["review_due"] == {"head": tip(w), "cycle": None}


def test_existing_conflict_branch_refuses_incomplete_ownership(w):
    run = runs.load(CARD)
    name = "fix/conflict-test"
    git(w["here"], "branch", name)
    bad = runs.run_dir("t_bad") / "run.json"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text("{")
    before = git(w["here"], "rev-parse", name)
    why = conflicts.start(run, {"headRefOid": w["head"], "url": URL}, name)
    assert "run" in why and "read" in why
    assert git(w["here"], "rev-parse", name) == before


def test_conflict_branch_does_not_remove_another_repos_run(w, monkeypatch):
    run = runs.load(CARD)
    name = "fix/conflict-test"
    git(w["here"], "branch", name)
    other = {**run, "card": "t_other", "repo": "other/repo", "clone": "/other", "branch": name, "launch": {"branch": name}}
    core.save_json(runs.run_dir("t_other") / "run.json", other)
    removed = []
    monkeypatch.setattr(conflicts, "remove", lambda *args: removed.append(args))
    monkeypatch.setattr(conflicts, "marked", lambda *args: (_ for _ in ()).throw(RuntimeError("stop")))
    with pytest.raises(RuntimeError, match="stop"):
        conflicts.start(run, {"headRefOid": w["head"], "url": URL}, name)
    assert removed == []


@pytest.mark.parametrize("owner_clone", [None, "", 42])
def test_conflict_branch_refuses_unknown_clone_owner(w, owner_clone):
    run = runs.load(CARD)
    name = "fix/conflict-test"
    git(w["here"], "branch", name)
    core.save_json(runs.run_dir("t_unknown") / "run.json", {**run, "card": "t_unknown", "branch": name, "clone": owner_clone})
    before = git(w["here"], "rev-parse", name)
    assert conflicts.start(run, {"headRefOid": w["head"], "url": URL}, name) == "The conflict branch owner has no usable clone"
    assert git(w["here"], "rev-parse", name) == before


@pytest.mark.parametrize("change,removed", [
    ("same-id-closed", True), ("new-id-live", True), ("new-id-closed", True),
    ("new-id-owner", False), ("new-id-branch", False), ("native-failed", False), ("missing-repo", False),
])
def test_orca_conflict_removal_requires_current_workspace(tmp_path, monkeypatch, change, removed):
    from tests.fake_orca import OrcaWorld

    world = OrcaWorld(tmp_path)
    clone = str(tmp_path / "clone")
    Path(clone).mkdir()
    owner, branch = "t_conflict", "fix/conflict-test"
    tree, git_dir = world.worktree(clone, branch, str(tmp_path / "tree"), owner=owner)
    world.repos[clone] = "old-repo"
    workspace = world.wid(tree)
    handle = world.terminal(workspace, tree, "run-conflict")
    world.claude(handle, "done")
    if change.startswith("new-id"):
        world.repos[clone] = "new-repo"
        world.terminals[handle]["worktreeId"] = world.wid(tree)
    if change.endswith("closed"):
        world.close(handle)
    elif change == "new-id-owner":
        (git_dir / "muster-launch-owner.json").unlink()
    elif change == "new-id-branch":
        world.worktrees[tree]["branch"] = "fix/other"
    elif change == "missing-repo":
        del world.repos[clone]
    run = {"card": owner, "clone": clone, "branch": branch, "worktree": tree, "workspace": workspace,
           "launch": {"multiplexer": "orca", "owner": owner}}
    calls = []

    def command(argv, env=None, timeout=300):
        calls.append(argv)
        if argv[:3] == ["orca", "worktree", "rm"] and change == "native-failed":
            raise core.CommandError("orca: removal failed")
        if argv[3:5] == ["worktree", "remove"] and argv[0] == "git":
            if tree not in world.worktrees:
                raise core.CommandError("git: worktree already removed")
            del world.worktrees[tree]  # the former unsafe fallback left live terminals behind
            return ""
        if argv[3:5] == ["branch", "-D"] and argv[0] == "git":
            assert tree not in world.worktrees, "branch removal attempted without removing its checkout"
            return ""
        return world.handle(argv)

    monkeypatch.setattr(core, "run", command)
    conflicts.remove(run)
    assert (tree not in world.worktrees) is removed
    assert not any(argv[0] == "git" and argv[3:5] == ["worktree", "remove"] for argv in calls)
    if removed:
        assert handle not in world.terminals
        rid = "new-repo" if change.startswith("new-id") else "old-repo"
        assert ["orca", "worktree", "rm", "--worktree", f"id:{rid}::{tree}", "--force", "--json"] in calls
        assert ["git", "-C", clone, "branch", "-D", branch] in calls
    else:
        assert handle in world.terminals
        assert not any(argv[0] == "git" and argv[3:5] == ["branch", "-D"] for argv in calls)
