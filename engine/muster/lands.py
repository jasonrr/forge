"""lands: what a run that resolves merge conflicts does differently in the pipeline and in publish. Such a run is marked
by run["lands"] (the finished run's card, pull request, branch, head, and the base commit merged), which conflicts.start
gives adhoc.launch_run (docs/decisions/2026-12-03-merge-conflicts.md). This module only reads the run: it imports
nothing, so pipeline and publish import it at their top. What acts on these runs (start, land, end) is conflicts.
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


def may_be_unchanged(run, task):
    """Whether a coder round that changed nothing still goes to the review: only a conflict run's first round, whose
    merge can be right as git left it (its reviewer says). A fix round must change something."""
    return bool(run.get("lands")) and not task.get("fix")


def task_name(run, task):
    """How a pull request comment names the task: a conflict run's one task by its title, on a pull request whose own
    comments already speak of Task 1."""
    return task["title"] if run.get("lands") else f"Task {task['n']}"


def may_file_unfixed(run):
    """Whether findings with no p1 left at a task's round limit may be put in an issue and the task ticked. Never in
    a conflict run: a resolution a review still blocks is not landed, the run asks instead."""
    return not run.get("lands")


STOP_SAYS = ("End the run here. The pull request stays as it is, with its conflicts. What this run changed is saved as a "
             "patch file in the run's folder.")


def stop_says(run, default):
    """What the Stop choice says: the pull request keeps its conflicts, for a conflict run."""
    return STOP_SAYS if run.get("lands") else default


def can_skip(run):
    """Whether a stop offers Skip. Never in a conflict run: half a merge is no merge, so a Skip typed anyway stops it."""
    return not run.get("lands")


def stopped_says(run):
    """What a stopped conflict run's blocked card says about the pull request; None for any other run."""
    if run.get("lands"):
        return f"The pull request keeps its conflicts: {run['lands']['pr']}. To have muster try again, archive this card."
    return None


def after_tasks(run):
    """The step after the last task when it is not the usual one: a conflict run lands, with no branch review, since
    its task's review read the whole resolution."""
    return "land" if run.get("lands") else None
