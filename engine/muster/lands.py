"""lands: what a run that resolves merge conflicts does differently in the pipeline and in publish. Such a run is marked
by run["lands"] (the finished run's card, pull request, branch, head, and the base commit merged), which conflicts.start
gives adhoc.launch_run (docs/decisions/2026-12-03-merge-conflicts.md). This module only reads the run: it imports
nothing, so pipeline, publish and adhoc import it at their top. What acts on these runs (start, land, end) is conflicts.
"""


def pr_branch(run):
    """The branch whose pull request the run works on: the finished run's, for a conflict run."""
    return (run.get("lands") or run)["branch"]


def owns_pull_request(run):
    """Whether publish pushes the run's branch, opens its pull request and writes its body. A conflict run does none of
    these: the pull request is the finished run's, and conflicts.land pushes."""
    return not run.get("lands")


def comment_marker(run, marker):
    """The marker of a comment, once per run: on the finished run's pull request, whose own comments have the same
    markers, a conflict run's names the head it merges."""
    return f"merge-{run['lands']['head'][:12]}-{marker}" if run.get("lands") else marker
