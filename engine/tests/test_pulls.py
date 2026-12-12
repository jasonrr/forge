"""pulls: the one reader of a branch's pull requests. A fork's pull request with the same branch name is never the run's."""

import json

import pytest

from muster import adhoc, core, launcher, publish, pulls, release

OWN = {"number": 9, "url": "https://github.com/o/r/pull/9", "state": "OPEN", "isCrossRepository": False}
FORK_OPEN = {"number": 10, "url": "https://github.com/o/r/pull/10", "state": "OPEN", "isCrossRepository": True}
FORK_MERGED = {"number": 11, "url": "https://github.com/o/r/pull/11", "state": "MERGED", "isCrossRepository": True}


@pytest.fixture
def gh(monkeypatch):
    """core.run as gh: `gh pr list` answers gh["prs"], cut at its --limit (default 30); git answers HEAD "h1" and a clean tree."""
    seen = {"calls": [], "prs": []}

    def fake(argv, env=None, **_):
        seen["calls"].append((argv, env))
        if argv[:3] == ["gh", "pr", "list"]:
            limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 30
            return json.dumps(seen["prs"][:limit])
        if argv[0] == "git":
            return "h1\n" if "rev-parse" in argv else ""
        raise AssertionError(argv)
    monkeypatch.setattr(core, "run", fake)
    return seen


@pytest.mark.parametrize("fork", [FORK_OPEN, FORK_MERGED])
def test_a_forks_pull_request_with_the_same_branch_name_is_never_the_runs(gh, fork):
    gh["prs"] = [fork, OWN]
    assert pulls.of_branch("o/r", "feat/x") == [OWN]


def test_newer_fork_pull_requests_never_hide_the_runs_own(gh):
    gh["prs"] = [FORK_OPEN] * 30 + [OWN]  # newest first; gh stops at 30 unless asked for more
    assert pulls.of_branch("o/r", "feat/x") == [OWN]


def test_a_list_cut_at_the_limit_is_unknown_never_none(gh, monkeypatch):
    monkeypatch.setattr(pulls, "LIMIT", 2)
    gh["prs"] = [FORK_OPEN, FORK_MERGED, OWN]
    with pytest.raises(core.CommandError):
        pulls.of_branch("o/r", "feat/x")


def test_a_pull_request_with_no_fork_field_is_the_repositorys_own(gh):
    gh["prs"] = [{"url": "u", "state": "OPEN"}]
    assert pulls.of_branch("o/r", "feat/x") == [{"url": "u", "state": "OPEN"}]


def test_it_asks_gh_for_every_state_of_the_branch_in_the_runs_repository(gh):
    env = {"GH_CONFIG_DIR": "/bot"}
    pulls.of_branch("o/r", "feat/x", env=env)
    [(argv, used)] = gh["calls"]
    assert argv == ["gh", "pr", "list", "-R", "o/r", "--head", "feat/x", "--state", "all", "--limit", str(pulls.LIMIT),
                    "--json", pulls.FIELDS]
    assert used is env
    assert {"isCrossRepository", "number", "url", "state", "title", "isDraft", "headRefOid", "baseRefName",
            "closedAt", "mergedAt", "mergeCommit", "mergeable", "autoMergeRequest", "body",
            "headRefName"} == set(pulls.FIELDS.split(","))


def test_a_merged_fork_pull_request_does_not_stop_a_run_publishing(gh):
    run = {"repo": "o/r", "branch": "feat/x"}
    gh["prs"] = [FORK_MERGED, FORK_OPEN, OWN]
    publish.refuse_merged(run)  # raised "the pull request is merged" before
    assert publish.pr_url(run) == OWN["url"]  # was the fork's


def test_an_open_fork_pull_request_does_not_make_a_finished_run_look_unfinished(gh):
    own = {**OWN, "headRefOid": "h1", "baseRefName": "main", "isDraft": False}
    gh["prs"] = [{**FORK_OPEN, "headRefOid": "evil", "baseRefName": "main", "isDraft": False}, own]
    run = {"repo": "o/r", "branch": "feat/x", "base": "main", "worktree": "/wt", "tree_git_dir": "/git"}
    assert adhoc.verify(run) == (own, None)  # was (None, "2 pull requests are open from this branch")


def test_a_fork_pull_request_does_not_refuse_a_relaunch(gh):
    gh["prs"] = [FORK_MERGED, FORK_OPEN]
    assert launcher.pull_requests("o/r", "feat/x") == []  # named both fork urls before


def test_a_newer_fork_pull_request_is_not_the_runs_release_change(gh):
    gh["prs"] = [FORK_MERGED, {**OWN, "state": "MERGED"}]
    assert release.by_branch("o/r", "feat/x")["number"] == OWN["number"]  # was the fork's 11
