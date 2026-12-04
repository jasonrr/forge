"""pulls: the pull requests of a run's branch, as GitHub has them. Every read of a branch's pull requests asks here.

One rule lives here: a pull request whose head is in another repository (a fork with a branch of the same name) is
never the run's. `gh pr list --head` matches the branch name only, in any repository.
"""

import json

from . import core

# The union of what the callers read, and the fork flag. A pull request with no flag is the repository's own.
FIELDS = ("number,url,state,title,isDraft,headRefOid,baseRefName,closedAt,mergedAt,mergeCommit,mergeable,"
          "isCrossRepository")


def of_branch(repo, branch, env=None):
    """The pull requests from `branch` of `repo` itself, in every state, newest first. Raises CommandError when gh
    cannot answer: unknown is never "none"."""
    # gh stops at 30 unless told, before the fork filter below: forks could push the run's own pull request off.
    found = json.loads(core.run(["gh", "pr", "list", "-R", repo, "--head", branch, "--state", "all", "--limit", "1000",
                                 "--json", FIELDS], env=env))
    return [pr for pr in found if not pr.get("isCrossRepository")]
