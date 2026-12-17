"""publish: muster's own commit, push and pull request for a role run. Each step reads state first."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from muster import config, core, publish, pulls, runs

RUN = {"card": "t_r1", "repo": "o/r", "clone": "/clone", "worktree": "/wt", "branch": "feat/x", "base": "main",
       "title": "Add the thing", "role": "coder", "verify": "pytest -q",
       "tree_git_dir": "/clone/.git/worktrees/wt", "git_dir": "/clone/.git", "git_pointer": ""}
GIT = ["git", "--git-dir", "/clone/.git/worktrees/wt", "--work-tree", "/wt", "-c", "core.hooksPath=/dev/null",
       "-c", "core.fsmonitor=false", "-c", "diff.ignoreSubmodules=all"]


@pytest.fixture
def git(monkeypatch):
    state = {"calls": [], "changed": ["app.py"], "staged": [], "raw": "", "ahead": "1\n", "prs": [], "asked": [],
             "view": {"body": "old", "isDraft": True, "comments": []}}

    def fake(argv, env=None, timeout=300):
        state["calls"].append({"argv": argv, "env": env})
        if argv[0] == "git" and argv[-2:] == ["config", "user.name"]:
            return "Bot\n"
        if argv[0] == "git" and argv[-2:] == ["config", "user.email"]:
            return "bot@example.com\n"
        if argv[0] == "git" and "add" in argv:
            state["staged"] += state["changed"]
            state["changed"] = []
            return ""
        if argv[0] == "git" and "--raw" in argv:
            return state["raw"]
        if argv[0] == "git" and "--name-only" in argv:
            return "".join(f"{p}\n" for p in state["staged"])
        if argv[0] == "git" and "commit" in argv:
            state["staged"] = []
            return ""
        if argv[0] == "git" and "rev-list" in argv:
            return state["ahead"]
        if argv[0] == "git" and "status" in argv:
            return state.get("status", "")
        if argv[0] == "git":
            return ""
        if argv[:3] == ["gh", "pr", "view"]:
            return json.dumps(state["view"])
        if argv[:2] == ["gh", "pr"] and argv[2] in ("edit", "comment", "ready"):
            return ""
        if argv[:3] == ["gh", "pr", "create"]:
            state["prs"].append({"url": "https://github.com/o/r/pull/9", "state": "OPEN"})
            return "https://github.com/o/r/pull/9\n"
        raise AssertionError(argv)
    monkeypatch.setattr(core, "run", fake)
    monkeypatch.setattr(pulls, "of_branch",
                        lambda repo, branch, env=None: state["asked"].append((repo, branch, env)) or list(state["prs"]))
    return state


def argvs(state, word):
    return [c for c in state["calls"] if word in c["argv"]]


def test_git_of_never_asks_the_worktree_where_its_git_directory_is():
    assert publish.git_of(RUN) == GIT
    assert "-C" not in publish.git_of(RUN)


def test_guard_refuses_a_changed_or_missing_git_pointer(tmp_path):
    run = {**RUN, "worktree": str(tmp_path), "git_pointer": "gitdir: /clone/.git/worktrees/wt\n"}
    with pytest.raises(core.LaunchError, match=".git file"):
        publish.guard(run)  # missing
    (tmp_path / ".git").write_text("gitdir: /clone/.git/worktrees/wt\n")
    publish.guard(run)
    (tmp_path / ".git").write_text("gitdir: /somewhere/else\n")
    with pytest.raises(core.LaunchError, match=".git file"):
        publish.guard(run)
    (tmp_path / ".git").unlink()
    (tmp_path / "real").write_text("gitdir: /clone/.git/worktrees/wt\n")
    (tmp_path / ".git").symlink_to(tmp_path / "real")
    with pytest.raises(core.LaunchError, match=".git file"):
        publish.guard(run)


def test_stage_adds_everything_when_nothing_was_untracked_at_launch(git):
    publish.stage(RUN)
    [add] = argvs(git, "add")
    assert add["argv"] == [*GIT, "add", "-A"]
    assert add["env"]["GIT_CONFIG_GLOBAL"] == "/dev/null" and add["env"]["GIT_CONFIG_NOSYSTEM"] == "1"


def test_stage_leaves_out_what_was_untracked_before_the_agent_started(git):
    core.save_json(runs.run_dir("t_r1") / "untracked.json", ["?? .venv/", "?? node_modules/", "?? odd name", "?? gone/"])
    git["status"] = "?? .venv/\0?? node_modules/\0?? odd name\0?? new.py\0"  # gone/: ignored or deleted since
    publish.stage(RUN)
    [add] = argvs(git, "add")
    assert add["argv"] == [*GIT, "add", "-A", "--", ":/", ":(exclude,top,literal).venv",
                           ":(exclude,top,literal)node_modules", ":(exclude,top,literal)odd name"]


def test_stage_refuses_a_nested_repository_and_unstages(git):
    git["raw"] = ":000000 160000 0000000 abc1234 A\tsub\n:100644 100644 aaa bbb M\tapp.py\n"
    with pytest.raises(core.LaunchError, match="nested git repository.*sub"):
        publish.stage(RUN)
    assert argvs(git, "reset")[0]["argv"] == [*GIT, "reset", "-q"]


def test_refuse_merged(git):
    publish.refuse_merged(RUN)
    git["prs"] = [{"url": "https://github.com/o/r/pull/9", "state": "MERGED"}]
    with pytest.raises(core.LaunchError, match="merged"):
        publish.refuse_merged(RUN)


def test_publish_commits_what_is_staged_pushes_and_opens_one_pull_request(git):
    publish.stage(RUN)
    publish.publish(RUN)
    [commit], [push], [create] = (argvs(git, w) for w in ("commit", "push", "create"))
    assert commit["argv"] == [*GIT, "-c", "user.name=Bot", "-c", "user.email=bot@example.com", "commit", "-q",
                              "--no-verify", "-m", "Add the thing"]
    assert commit["env"]["GIT_CONFIG_GLOBAL"] == "/dev/null" and commit["env"]["GIT_CONFIG_NOSYSTEM"] == "1"
    assert push["argv"] == [*GIT, "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
                            "push", "origin", "HEAD:refs/heads/feat/x"]
    assert create["argv"][3:] == ["-R", "o/r", "--head", "feat/x", "--base", "main", "--title", "Add the thing",
                                 "--body", publish.body(RUN)]
    order = [c["argv"] for c in git["calls"]]
    assert order.index(commit["argv"]) < order.index(push["argv"]) < order.index(create["argv"])


def test_a_gh_failure_after_the_push_is_marked_pushed(git, monkeypatch):
    def gh_down(repo, branch, env=None):
        raise core.CommandError("gh pr list: exit 1")
    monkeypatch.setattr(pulls, "of_branch", gh_down)
    publish.stage(RUN)
    with pytest.raises(core.CommandError) as caught:
        publish.publish(RUN)
    assert argvs(git, "push") and caught.value.pushed is True  # it reached the push


def test_a_refused_push_is_not_marked_pushed(git, monkeypatch):
    real = core.run

    def refuse(argv, env=None, timeout=300):
        if argv[0] == "git" and "push" in argv:
            raise core.CommandError("git push: exit 1")
        return real(argv, env=env, timeout=timeout)
    monkeypatch.setattr(core, "run", refuse)
    publish.stage(RUN)
    with pytest.raises(core.CommandError) as caught:
        publish.publish(RUN)
    assert not hasattr(caught.value, "pushed")


def test_push_and_pr_use_the_bot_login(git):
    publish.stage(RUN)
    publish.publish(RUN)
    for call in argvs(git, "push") + argvs(git, "create"):
        assert call["env"]["GH_CONFIG_DIR"] == str(core.gh_config_dir())
        assert call["env"]["GH_TOKEN"] == "" and call["env"]["GITHUB_TOKEN"] == ""


def test_with_no_bot_login_the_operators_own_environment_is_used(git, monkeypatch):
    monkeypatch.setitem(config.settings, "gh_config_dir", "")
    monkeypatch.setenv("GH_TOKEN", "mine")
    monkeypatch.delenv("GH_CONFIG_DIR", raising=False)
    publish.stage(RUN)
    publish.publish(RUN)
    [push] = argvs(git, "push")
    assert push["env"]["GH_TOKEN"] == "mine" and "GH_CONFIG_DIR" not in push["env"]


def test_a_replay_after_a_crash_between_add_and_commit_commits_once(git):
    publish.stage(RUN)  # the first attempt staged, then died
    publish.stage(RUN)
    publish.publish(RUN)
    assert len(argvs(git, "commit")) == 1


def test_a_replay_after_the_commit_commits_nothing_and_opens_nothing(git):
    git["changed"] = []
    git["prs"] = [{"url": "https://github.com/o/r/pull/9", "state": "OPEN"}]
    publish.stage(RUN)
    publish.publish(RUN)
    assert not argvs(git, "commit") and not argvs(git, "create")
    assert len(argvs(git, "push")) == 1  # a push of what is already there changes nothing


def test_nothing_to_publish_is_refused_before_any_push(git):
    git["changed"], git["ahead"] = [], "0\n"
    with pytest.raises(core.LaunchError, match="changed nothing"):
        publish.publish(RUN)
    assert not argvs(git, "push") and not argvs(git, "create")


def test_publish_takes_a_message_a_draft_flag_and_a_body(git):
    publish.stage(RUN)
    publish.publish(RUN, message="Task 1: X", draft=True, pr_body="B")
    assert argvs(git, "commit")[0]["argv"][-2:] == ["-m", "Task 1: X"]
    create = argvs(git, "create")[0]["argv"]
    assert create[-3:] == ["--body", "B", "--draft"] and "Add the thing" in create


def test_head_reads_rev_parse(git):
    publish.head(RUN)
    assert git["calls"][-1]["argv"] == [*GIT, "rev-parse", "HEAD"]


def test_stage_paths_names_only_the_given_paths(git):
    publish.stage_paths(RUN, ["docs/plans/x.md"], ["docs/decisions/x.md"])
    assert [c["argv"] for c in git["calls"]] == [
        [*GIT, "rm", "-q", "-f", "--ignore-unmatch", "--", "docs/plans/x.md"],
        [*GIT, "ls-files", "--others", "--ignored", "--exclude-standard", "--", "docs/decisions/x.md"],
        [*GIT, "add", "-f", "--", "docs/decisions/x.md"]]
    assert not argvs(git, "-A")


def test_added_asks_git_for_files_the_branch_added(git):
    assert publish.added(RUN, "docs/plans/x.md") is False
    git["staged"] = ["docs/plans/x.md"]  # what the fake answers to --name-only
    assert publish.added(RUN, "docs/plans/x.md") is True
    assert argvs(git, "diff")[0]["argv"] == [*GIT, "diff", "--name-only", "--diff-filter=A", "origin/main...HEAD",
                                             "--", "docs/plans/x.md"]


def test_staged_reads_the_index(git):
    assert publish.staged(RUN) is False
    git["staged"] = ["docs/plans/x.md"]
    assert publish.staged(RUN) is True
    assert argvs(git, "diff")[0]["argv"] == [*GIT, "diff", "--cached", "--name-only"]


def test_ahead_counts_the_commits_the_base_does_not_have(git):
    assert publish.ahead(RUN) is True
    git["ahead"] = "0\n"
    assert publish.ahead(RUN) is False
    assert argvs(git, "rev-list")[0]["argv"] == [*GIT, "rev-list", "--count", "origin/main..HEAD"]


OPEN = [{"url": "https://github.com/o/r/pull/9", "state": "OPEN"}]


def test_pr_url_is_the_open_one(git):
    assert publish.pr_url(RUN) is None
    git["prs"] = [{"url": "m", "state": "MERGED"}, *OPEN]
    assert publish.pr_url(RUN) == OPEN[0]["url"]


def test_open_prs_asks_pulls_for_the_branch_it_lands_on_with_the_bot_login(git):
    git["prs"] = [*OPEN, {"url": "m", "state": "MERGED"}, {"url": "c", "state": "CLOSED"}]
    assert publish.open_prs(RUN) == [*OPEN, {"url": "m", "state": "MERGED"}]
    publish.open_prs({**RUN, "lands": {"branch": "feat/y", "head": "h" * 40}})
    assert [(repo, branch) for repo, branch, _ in git["asked"]] == [("o/r", "feat/x"), ("o/r", "feat/y")]
    assert git["asked"][0][2]["GH_CONFIG_DIR"] == str(core.gh_config_dir())


def test_set_body_edits_only_on_a_difference(git):
    git["prs"] = OPEN
    publish.set_body(RUN, "old")
    assert not argvs(git, "edit")
    publish.set_body(RUN, "new")
    [edit] = argvs(git, "edit")
    assert edit["argv"] == ["gh", "pr", "edit", OPEN[0]["url"], "-R", "o/r", "--body", "new"]
    assert edit["env"]["GH_CONFIG_DIR"] == str(core.gh_config_dir())
    view = argvs(git, "view")[-1]
    assert view["argv"][-1] == "body,isDraft"


def test_ready_only_when_it_is_a_draft(git):
    git["prs"] = OPEN
    publish.ready(RUN)
    assert argvs(git, "ready")[0]["argv"] == ["gh", "pr", "ready", OPEN[0]["url"], "-R", "o/r"]
    git["view"]["isDraft"] = False
    publish.ready(RUN)
    assert len(argvs(git, "ready")) == 1


def test_comment_posts_once_per_marker(git):
    git["prs"] = OPEN
    publish.comment(RUN, "hi", "review-1")
    [post] = argvs(git, "comment")
    assert post["argv"][-1] == "hi\n\n<!-- muster:review-1 -->"
    git["view"]["comments"] = [{"body": post["argv"][-1]}]
    publish.comment(RUN, "hi", "review-1")
    assert len(argvs(git, "comment")) == 1
    with pytest.raises(core.LaunchError, match="marker"):
        publish.comment(RUN, "hi", "Bad Marker")


@pytest.mark.parametrize("call", [lambda: publish.set_body(RUN, "x"), lambda: publish.ready(RUN),
                                  lambda: publish.comment(RUN, "x", "m")])
def test_pr_calls_refuse_without_an_open_pull_request(git, call):
    with pytest.raises(core.LaunchError, match="no open pull request"):
        call()


def sh(*argv, cwd):
    return subprocess.run(argv, cwd=cwd, check=True, capture_output=True, text=True).stdout


def real_tree(tmp_path):
    """A real clone with a linked worktree, as a role run records it at launch."""
    clone, tree = tmp_path / "clone", tmp_path / "wt"
    clone.mkdir()
    sh("git", "init", "-q", "-b", "main", ".", cwd=clone)
    (clone / "app.py").write_text("x = 1\n")
    sh("git", "add", "-A", cwd=clone)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "first", cwd=clone)
    sh("git", "worktree", "add", "-q", "-b", "feat/x", str(tree), cwd=clone)
    tree_git_dir = sh("git", "rev-parse", "--absolute-git-dir", cwd=tree).strip()
    return {**RUN, "clone": str(clone), "worktree": str(tree), "tree_git_dir": tree_git_dir,
            "git_dir": str(clone / ".git"), "git_pointer": (tree / ".git").read_text()}


def test_a_real_nested_repository_is_refused_unstaged_and_runs_nothing(tmp_path):
    run = real_tree(tmp_path)
    nest, marker = Path(run["worktree"]) / "nest", tmp_path / "ran"
    nest.mkdir()
    sh("git", "init", "-q", ".", cwd=nest)
    (nest / "f").write_text("f\n")
    sh("git", "add", "f", cwd=nest)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "n", cwd=nest)
    sh("git", "config", "core.fsmonitor", f"touch {marker}", cwd=nest)  # would run as muster if git looked inside
    with pytest.raises(core.LaunchError, match="nested git repository.*nest"):
        publish.stage(run)
    assert "160000" not in sh(*publish.git_of(run), "ls-files", "-s", cwd=tmp_path)
    assert not marker.exists()


def test_a_nested_repository_with_no_commit_is_a_refusal_not_a_retry(tmp_path):
    run = real_tree(tmp_path)
    nest = Path(run["worktree"]) / "nest"
    nest.mkdir()
    sh("git", "init", "-q", ".", cwd=nest)
    (nest / "f").write_text("f\n")
    with pytest.raises(core.LaunchError, match="nest"):
        publish.stage(run)


def test_untracked_names_with_spaces_or_accents_stay_out(tmp_path):
    run = real_tree(tmp_path)
    tree = Path(run["worktree"])
    (tree / "my notes.env").write_text("secret\n")
    (tree / "café.txt").write_text("x\n")
    listed = sh(*publish.git_of(run), "status", "--porcelain", "-z", "--untracked-files=normal", cwd=tmp_path)
    core.save_json(runs.run_dir(run["card"]) / "untracked.json", publish.untracked(listed))
    (tree / "new.py").write_text("y = 2\n")
    publish.stage(run)
    assert sh(*publish.git_of(run), "diff", "--cached", "--name-only", "-z", cwd=tmp_path).split("\0") == ["new.py", ""]


def test_what_the_verify_command_leaves_untracked_is_never_published(tmp_path):
    run = real_tree(tmp_path)
    tree = Path(run["worktree"])
    (tree / "new.py").write_text("y = 2\n")
    publish.stage(run)
    (tree / "junit.xml").write_text("<testsuite/>\n")  # what the check wrote
    publish.exclude_untracked(run)
    publish.stage(run)  # a replayed finish
    assert sh(*publish.git_of(run), "diff", "--cached", "--name-only", cwd=tmp_path).split() == ["new.py"]
    (tree / "junit.xml").unlink()  # a later check run leaves another file; the list keeps the first one too
    (tree / "cov.xml").write_text("<coverage/>\n")
    publish.exclude_untracked(run)
    (tree / "junit.xml").write_text("<testsuite/>\n")
    publish.stage(run)
    assert sh(*publish.git_of(run), "diff", "--cached", "--name-only", cwd=tmp_path).split() == ["new.py"]


def test_a_left_out_path_the_repo_now_ignores_does_not_break_staging(tmp_path):
    """Seen live 2026-11-28: the check wrote __pycache__/ (left out), then a coder added it to .gitignore, and git
    refused the whole stage because the exclude pathspec named an ignored path."""
    run = real_tree(tmp_path)
    tree = Path(run["worktree"])
    (tree / "__pycache__").mkdir()
    (tree / "__pycache__" / "x.pyc").write_text("bytes\n")
    publish.exclude_untracked(run)
    (tree / ".gitignore").write_text("__pycache__/\n")
    (tree / "new.py").write_text("y = 2\n")
    publish.stage(run)
    assert sorted(sh(*publish.git_of(run), "diff", "--cached", "--name-only", cwd=tmp_path).split()) == [".gitignore", "new.py"]


def test_discard_drops_changes_and_new_files_but_not_what_was_untracked_before(tmp_path):
    run = real_tree(tmp_path)
    tree = Path(run["worktree"])
    (tree / "keep.env").write_text("secret\n")
    core.save_json(runs.run_dir(run["card"]) / "untracked.json", ["?? keep.env"])
    (tree / "app.py").write_text("x = 2\n")
    (tree / "new.py").write_text("y = 2\n")
    publish.discard(run)
    assert (tree / "app.py").read_text() == "x = 1\n" and not (tree / "new.py").exists()
    assert (tree / "keep.env").exists()


def test_discard_guards_first_and_a_nested_repository_still_refuses(tmp_path):
    run = real_tree(tmp_path)
    with pytest.raises(core.LaunchError, match=".git file"):
        publish.discard({**run, "git_pointer": "gitdir: elsewhere\n"})
    nest = Path(run["worktree"]) / "nest"
    nest.mkdir()
    sh("git", "init", "-q", ".", cwd=nest)
    (nest / "f").write_text("f\n")
    with pytest.raises(core.LaunchError, match="nest"):
        publish.discard(run)


def test_comment_matches_the_marker_only_as_the_last_line(git):
    git["prs"] = OPEN
    git["view"]["comments"] = [{"body": "quoting <!-- muster:review-1 --> in a review\n\nmore"}]
    publish.comment(RUN, "hi", "review-1")
    assert len(argvs(git, "comment")) == 1


def test_comment_cuts_a_long_text_and_keeps_the_marker(git):
    git["prs"] = OPEN
    publish.comment(RUN, "x" * 70000, "review-1")
    [post] = argvs(git, "comment")
    assert post["argv"][-1] == "x" * 60000 + "\n\n(cut: too long for one comment)\n\n<!-- muster:review-1 -->"


def test_discard_saves_what_it_drops_as_a_patch(tmp_path):
    run = real_tree(tmp_path)
    tree = Path(run["worktree"])
    publish.discard(run)  # nothing to drop: no patch
    assert not list(runs.run_dir(run["card"]).glob("discarded-*.patch"))
    (tree / "app.py").write_text("x = 2\n")
    (tree / "new.py").write_text("y = 2\n")
    (tree / "latin.txt").write_bytes(b"caf\xe9\n")  # not UTF-8: muster must not decode what it sets aside
    (tree / "blob.bin").write_bytes(b"\0\1\2\3")  # --binary: a binary file's bytes are kept, not just its name
    publish.discard(run)
    [patch] = runs.run_dir(run["card"]).glob("discarded-*.patch")
    text = patch.read_text(errors="replace")
    assert "+x = 2" in text and "new.py" in text and (tree / "app.py").read_text() == "x = 1\n"
    assert "GIT binary patch" in text and "latin.txt" in text


def test_stage_paths_removes_a_plan_with_uncommitted_edits(tmp_path):
    run = real_tree(tmp_path)  # app.py is committed
    plan = Path(run["worktree"]) / "app.py"
    plan.write_text("edited after the last commit\n")
    publish.stage_paths(run, ["app.py"])
    publish.stage_paths(run, ["app.py"])  # a repeat is not an error
    assert not plan.exists()


def test_stage_paths_leaves_an_ignored_path_out_and_takes_a_tracked_one(tmp_path):
    """git add refuses an ignored path, so a repo that ignores docs/plans stopped on every Retry."""
    run = real_tree(tmp_path)  # app.py is committed
    tree = Path(run["worktree"])
    (tree / "docs" / "plans").mkdir(parents=True)
    (tree / "docs" / "plans" / "p.md").write_text("plan\n")
    (tree / ".gitignore").write_text("docs/plans/\napp.py\n")
    (tree / "app.py").write_text("x = 2\n")
    publish.stage_paths(run, add=["docs/plans/p.md"])  # nothing left to add: not an error
    assert publish.staged(run) is False and publish.ignored(run, "docs/plans/p.md") is True
    publish.stage_paths(run, add=["docs/plans/p.md", "app.py"])
    assert sh(*publish.git_of(run), "diff", "--cached", "--name-only", cwd=tmp_path).split() == ["app.py"]
    assert publish.ignored(run, "app.py") is False


@pytest.mark.parametrize("answer, expected", [("true\n", True), ("false\n", False), ("", True), ("null\n", True)])
def test_can_push_is_false_only_for_a_plain_false(monkeypatch, answer, expected):
    seen = []
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: seen.append((argv, env)) or answer)
    assert publish.can_push("o/r") is expected
    assert seen[0][0] == ["gh", "api", "repos/o/r", "-q", ".permissions.push"]
    assert seen[0][1] == publish.bot_env()


def test_a_run_tied_to_an_issue_closes_it(git):
    assert publish.closing({"issue": 12}, "body") == "body\n\nCloses #12"
    assert publish.closing({"issue": 12}, publish.closing({"issue": 12}, "body")) == "body\n\nCloses #12"
    assert publish.closing({}, "body") == "body"
    tied = {**RUN, "issue": 12}
    publish.stage(tied)
    publish.publish(tied, pr_body="B")
    create = argvs(git, "create")[0]["argv"]
    assert create[create.index("--body") + 1].endswith("Closes #12")
    publish.set_body(tied, "new")
    [edit] = argvs(git, "edit")
    assert edit["argv"][edit["argv"].index("--body") + 1].endswith("Closes #12")


@pytest.fixture
def plan_repo(tmp_path, monkeypatch):
    from muster import pipeline

    clone, remote, tree = (tmp_path / name for name in ("clone", "remote", "tree"))

    def git(*args, cwd=tree):
        return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()

    clone.mkdir()
    remote.mkdir()
    git("init", "--bare", "-q", cwd=remote)
    git("init", "-q", "-b", "main", cwd=clone)
    git("config", "user.name", "Plan Test", cwd=clone)
    git("config", "user.email", "plan@example.test", cwd=clone)
    git("commit", "-qm", "Base", "--allow-empty", cwd=clone)
    git("remote", "add", "origin", str(remote), cwd=clone)
    git("push", "-q", "origin", "main", cwd=clone)
    git("worktree", "add", "-qb", RUN["branch"], str(tree), cwd=clone)
    run = {**RUN, "clone": str(clone), "worktree": str(tree),
           "tree_git_dir": git("rev-parse", "--absolute-git-dir"),
           "git_pointer": (tree / ".git").read_text(), "plan": "docs/plans/p.md", "design": "docs/decisions/d.md"}
    directory = runs.run_dir(run["card"])
    directory.mkdir(parents=True)
    for key in ("plan", "design"):
        (directory / f"{key}.md").write_text(f"Launch {key}\n")
        path = tree / run[key]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Live {key}\n")
    monkeypatch.setattr(publish, "open_prs", lambda run: [{"state": "OPEN", "url": "https://example.test/pr"}])
    monkeypatch.setattr(publish, "set_body", lambda *args: None)
    monkeypatch.setattr(pipeline, "save", lambda *args: None)
    return run, tree, git, {"tasks": []}


@pytest.mark.parametrize("replacement", ["regular", "invalid", "symlink"])
def test_initial_plan_survives_process_death_at_push(plan_repo, replacement):
    from muster import pipeline

    run, tree, git, state = plan_repo
    plan, design = (tree / run[key] for key in ("plan", "design"))
    if replacement == "invalid":
        plan.write_bytes(b"\xff\xfe\r\n")
    if replacement == "symlink":
        outside = tree.parent / "outside"
        outside.write_bytes(b"outside\r\n")
        design.unlink()
        design.symlink_to(outside)
    live = plan.read_bytes(), design.read_bytes()
    (tree / "other").write_text("unrelated staged work")
    git("add", "other")
    child = """
import json
import os
import sys
from pathlib import Path
from muster import core, pipeline, publish, runs

run, state = json.loads(sys.argv[1])
runs.run_dir = lambda card: Path(sys.argv[2])
publish.refuse_merged = lambda run: None
real = core.run

def crash_at_push(argv, **kwargs):
    if argv[0] == "git" and "push" in argv:
        os._exit(71)
    return real(argv, **kwargs)

core.run = crash_at_push
pipeline.commit_plan(run, state)
"""
    process = subprocess.run([sys.executable, "-c", child, json.dumps([run, state]), str(runs.run_dir(run["card"]))],
                             timeout=30, capture_output=True, text=True)
    assert process.returncode == 71, process.stderr
    assert (plan.read_bytes(), design.read_bytes()) == live
    assert design.is_symlink() == (replacement == "symlink")
    initial = git("rev-parse", "HEAD")
    assert f"Muster-Plan: {run['card']}" in git("show", "-s", "--format=%b")
    assert sorted(git("diff", "--cached", "--name-only").splitlines()) == ["other"]
    for key in ("plan", "design"):
        assert git("show", f"HEAD:{run[key]}") == f"Launch {key}"
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == initial
    assert initial in state["plan_link"]


def test_initial_plan_preserves_staged_document_bytes_on_publish_and_retry(plan_repo, monkeypatch):
    from muster import pipeline

    run, tree, git, state = plan_repo
    plan = tree / run["plan"]
    plan.write_text("staged plan")
    git("add", run["plan"])
    plan.write_bytes(b"unstaged\r\nplan")
    real = core.run

    def refused(argv, **kwargs):
        if argv[0] == "git" and "push" in argv:
            raise core.CommandError("git push: exit 1")
        return real(argv, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(core, "run", refused)
        with pytest.raises(core.CommandError):
            pipeline.commit_plan(run, state)
    initial = git("rev-parse", "HEAD")
    assert git("show", f"HEAD:{run['plan']}") == "Launch plan"
    assert git("show", f":{run['plan']}") == "staged plan"
    assert plan.read_bytes() == b"unstaged\r\nplan"
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == initial
    assert git("show", f":{run['plan']}") == "staged plan"
    assert plan.read_bytes() == b"unstaged\r\nplan"


def test_initial_plan_only_replays_its_marked_commit_from_history(plan_repo, monkeypatch):
    from muster import pipeline

    run, tree, git, state = plan_repo
    plan, design = (tree / run[key] for key in ("plan", "design"))
    plan.write_text("Launch plan\n")
    git("add", run["plan"])
    git("commit", "-qm", "Historical launch text")
    plan.write_text("New commits changed this document")
    git("add", run["plan"])
    git("commit", "-qm", "Unrelated ahead commit")
    (tree / ".gitignore").write_text(run["design"] + "\n")
    design.unlink()  # ignored even when the live file is missing
    real = core.run

    def refused(argv, **kwargs):
        if argv[0] == "git" and "push" in argv:
            raise core.CommandError("git push: exit 1")
        return real(argv, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(core, "run", refused)
        with pytest.raises(core.CommandError):
            pipeline.commit_plan(run, state)
    initial = git("rev-parse", "HEAD")
    assert git("diff-tree", "--no-commit-id", "--name-only", "-r", initial) == run["plan"]
    assert git("show", f"{initial}:{run['plan']}") == "Launch plan"
    assert not design.exists()
    plan.write_text("Later plan")
    design.write_text("Later design")
    git("add", "-f", run["plan"], run["design"])
    git("commit", "-qm", "Later edits before retry")
    later = git("rev-parse", "HEAD")
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == later
    assert initial in state["plan_link"]
    assert plan.read_text() == "Later plan" and design.read_text() == "Later design"


def test_no_marked_commit_when_all_launch_documents_are_ignored(plan_repo):
    from muster import pipeline

    run, tree, git, state = plan_repo
    (tree / ".gitignore").write_text("docs/\n")
    initial = git("rev-parse", "HEAD")
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == initial
    assert state["plan_committed"] and state["plan_link"] is None


def test_plan_index_sync_preserves_staging_that_races_it(plan_repo, monkeypatch):
    from muster import pipeline

    run, tree, git, state = plan_repo
    plan = tree / run["plan"]
    real = core.run

    def stage_at_sync(argv, **kwargs):
        if argv[0] == "git" and ("--no-refresh" in argv or ("read-tree" in argv and "-i" in argv)):
            plan.write_text("concurrent staged version")
            git("add", run["plan"])
            plan.write_text("later live version")
        return real(argv, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(core, "run", stage_at_sync)
        try:
            pipeline.commit_plan(run, state)
        except core.CommandError:
            pass  # Git can refuse under the lock; the next attempt can carry that staged entry.
    assert git("show", f":{run['plan']}") == "concurrent staged version"
    assert plan.read_text() == "later live version"
    initial = git("rev-parse", "HEAD")
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == initial
    assert git("show", f":{run['plan']}") == "concurrent staged version"
    assert not git("diff", "--cached", "--name-only", "--", run["design"])


def test_the_staged_plan_is_tracked_even_if_newly_ignored(plan_repo):
    from muster import pipeline

    run, tree, git, state = plan_repo
    (tree / ".gitignore").write_text(run["plan"] + "\n")
    git("add", "-f", run["plan"])
    pipeline.commit_plan(run, state)
    assert git("show", f"HEAD:{run['plan']}") == "Launch plan"
    assert git("show", f":{run['plan']}") == "Live plan"


def test_plan_snapshot_uses_existing_head_without_an_empty_commit(plan_repo):
    from muster import pipeline

    run, tree, git, state = plan_repo
    for key in ("plan", "design"):
        (tree / run[key]).write_text(f"Launch {key}\n")
    git("add", run["plan"], run["design"])
    git("commit", "-qm", "Already contains the launch copies")
    head = git("rev-parse", "HEAD")
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == head
    assert head in state["plan_link"]


@pytest.mark.parametrize("wrong", ["mode", "blob", "path", "gitlink", "empty"])
def test_a_marked_commit_with_the_wrong_snapshot_is_not_replayed(plan_repo, wrong):
    from muster import pipeline

    run, tree, git, state = plan_repo
    plan = tree / run["plan"]
    if wrong == "mode":
        plan.unlink()
        plan.symlink_to("Launch plan\n")
    else:
        plan.write_text("Other content\n" if wrong == "blob" else "Launch plan\n")
    if wrong == "path":
        (tree / "unrelated").touch()
        git("add", "unrelated")
    git("add", run["plan"])
    if wrong == "gitlink":
        git("update-index", "--add", "--cacheinfo", f"160000,{git('rev-parse', 'HEAD')},unrelated")
    if wrong == "empty":
        git("commit", "-qm", "Ordinary plan commit")
    git("commit", "--allow-empty", "-qm", "Other commit", "-m", f"Muster-Plan: {run['card']}")
    previous = git("rev-parse", "HEAD")
    pipeline.commit_plan(run, state)
    initial = git("rev-parse", "HEAD")
    assert initial != previous and initial in state["plan_link"]
    assert git("show", f"HEAD:{run['plan']}") == "Launch plan"
    assert git("ls-tree", "HEAD", "--", run["plan"]).startswith("100644 blob ")


def test_plan_commit_refuses_if_the_branch_moves_during_snapshot_preparation(plan_repo, monkeypatch):
    from muster import pipeline

    run, tree, git, state = plan_repo
    real = core.run
    concurrent = []

    def move_before_commit(argv, **kwargs):
        if argv[0] == "git" and "update-index" in argv and not concurrent:
            (tree / "later.txt").write_text("concurrent commit")
            git("add", "later.txt")
            git("commit", "-qm", "Concurrent commit")
            concurrent.append(git("rev-parse", "HEAD"))
        return real(argv, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(core, "run", move_before_commit)
        with pytest.raises((core.LaunchError, core.CommandError)):
            pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == concurrent[0]
    assert git("show", "HEAD:later.txt") == "concurrent commit"
    assert (tree / run["plan"]).read_text() == "Live plan\n"
    pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD^") == concurrent[0]
    assert git("show", "HEAD:later.txt") == "concurrent commit"


def test_plan_commit_refuses_a_different_checked_out_branch(plan_repo):
    from muster import pipeline

    run, tree, git, state = plan_repo
    initial = git("rev-parse", "HEAD")
    git("switch", "-qc", "different")
    with pytest.raises(core.LaunchError, match="branch"):
        pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == git("rev-parse", run["branch"]) == initial
    assert (tree / run["plan"]).read_text() == "Live plan\n"


def test_plan_commit_keeps_repository_signing_enabled(plan_repo):
    from muster import pipeline

    run, _, git, state = plan_repo
    git("config", "commit.gpgsign", "true")
    git("config", "gpg.program", "/usr/bin/false")
    initial = git("rev-parse", "HEAD")
    with pytest.raises(core.CommandError, match="sign"):
        pipeline.commit_plan(run, state)
    assert git("rev-parse", "HEAD") == initial
    assert not state.get("plan_committed")


def test_initial_plan_pushes_the_run_ref_even_if_the_checkout_switches(plan_repo, monkeypatch):
    from muster import pipeline

    run, _, git, state = plan_repo
    base = git("rev-parse", "HEAD")
    git("branch", "other")
    real = core.run

    def switch_before_push(argv, **kwargs):
        if argv[0] == "git" and "push" in argv:
            git("symbolic-ref", "HEAD", "refs/heads/other")
        return real(argv, **kwargs)

    monkeypatch.setattr(core, "run", switch_before_push)
    pipeline.commit_plan(run, state)
    initial = git("rev-parse", run["branch"])
    assert git("rev-parse", "HEAD") == base
    assert git("ls-remote", "origin", f"refs/heads/{run['branch']}").split()[0] == initial
    assert initial != base and initial in state["plan_link"]
