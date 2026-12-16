"""pulls: the pull requests of a run's branch, as GitHub has them. Every read of a branch's pull requests asks here.

One rule lives here: a pull request whose head is in another repository (a fork with a branch of the same name) is
never the run's. `gh pr list --head` matches the branch name only, in any repository.
"""

import json

from . import core

# The union of what the callers read, and the fork flag. A pull request with no flag is the repository's own.
FIELDS = ("number,url,state,title,isDraft,headRefOid,baseRefName,closedAt,mergedAt,mergeCommit,mergeable,"
          "isCrossRepository,autoMergeRequest,body,headRefName")

# gh stops at 30 unless told, and the fork filter runs after that cut. So ask for far more than a branch can have.
LIMIT = 100_000


def of_branch(repo, branch, env=None, timeout=300):
    """The pull requests from `branch` of `repo` itself, in every state, newest first. Raises CommandError when gh
    cannot answer, or the list reaches LIMIT and so may be cut: unknown is never "none"."""
    found = json.loads(core.run(["gh", "pr", "list", "-R", repo, "--head", branch, "--state", "all",
                                 "--limit", str(LIMIT), "--json", FIELDS], env=env, timeout=timeout))
    if not isinstance(found, list) or any(not isinstance(pr, dict) for pr in found):
        raise core.CommandError(f"gh pr list: {repo} branch {branch} returned an incomplete list")
    if len(found) >= LIMIT:
        raise core.CommandError(f"gh pr list: {repo} branch {branch} has {LIMIT} or more pull requests")
    return [pr for pr in found if not pr.get("isCrossRepository")]
