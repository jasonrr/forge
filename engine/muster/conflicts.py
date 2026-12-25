"""conflicts: a finished run's pull request that conflicts with its base gets a run of its own
(docs/decisions/2026-12-03-merge-conflicts.md). notice, from the flush, starts it: a pipeline run with one task, on a
branch that begins at the merge as git left it (marked). The pipeline asks over before each step, and land when the
review has passed. Nothing is merged in the finished run's worktree, and the conflict run's branch is never pushed.
"""

import contextlib
import time
from pathlib import Path

from . import (
    adhoc,
    config,
    core,
    decisions,
    events,
    launcher,
    multiplexers,
    pipeline,
    progress,
    publish,
    pulls,
    runs,
    sendback,
    states,
    status,
)

LOOK = 300  # s between two looks at one run's pull request
PATIENCE = 3600  # s a conflict waits for a cause that is not a running agent before the human is told (tell)
CANNOT = "Muster is stuck on the merge conflicts of "  # opens its wait's text (tell)
GONE = "This question no longer matters: the pull request moved on, or you left it open."


def notice(run, prs=None):
    """The flush's look at a closed run: one conflict run for each head that conflicts. Whatever keeps it from starting
    for PATIENCE is told once; a launch that is refused is told at once."""
    card, path, now = run["card"], runs.run_dir(run["card"]) / "conflicts-seen", time.time()
    seen = adhoc.read_idle(path)  # {at: the last look, head: the head that conflicts, since: for how long}
    if (run.get("lands") or not Path(run.get("worktree") or "/nonexistent").is_dir() or now - seen.get("at", 0) < LOOK):
        return
    core.save_json(path, {**seen, "at": now})  # first: a look that fails waits for its turn too
    if prs is None:
        prs = pulls.of_branch(run["repo"], run["branch"], env=publish.bot_env())
    pr = next((pr for pr in prs
               if pr["state"] == "OPEN" and pr["baseRefName"] == run["base"]), None)
    if not pr:
        return tell(run)
    head = pr["headRefOid"]
    name = f"chore/merge-pr-{decisions.pr_number(pr['url'])}-{head[:12]}"  # one per head: what makes the run unique
    if adhoc.branch_holder(run["repo"], name):
        return  # its landing may take time: the run's wait says so (land)
    if pr["isDraft"] or pr["mergeable"] == "MERGEABLE" or left_open(card, head):
        return tell(run)
    if pr["mergeable"] != "CONFLICTING" or states.standing(card) != "ended":  # gone: the human ended this run
        return
    since = seen["since"] if seen.get("head") == head else now
    try:
        why = start(run, pr, name)
    except (core.LaunchError, config.ConfigError) as error:  # refused: it will not pass by itself
        why, since = error, 0
    except runs.ERRORS as error:
        why = error
    if why is None:
        core.save_json(path, {"at": now})
        return tell(run)
    core.save_json(path, {"at": now, "head": head, "since": now if why == "" else since})
    if why:
        runs.log(f"{card} conflicts: {why}")
        if now - since >= PATIENCE:
            tell(run, f"{progress.pr_name(pr['url'])} at {head[:12]}", why)


def start(run, pr, name):
    """Start the conflict run on the branch `name`: None once it has its card, else why not (as unrest says it)."""
    head, git = pr["headRefOid"], ["git", "-C", run["clone"], *publish.SAFE]
    core.run([*git, *publish.HELPER, "fetch", "-q", "origin", f"refs/heads/{run['base']}", f"refs/heads/{run['branch']}"],
             env=publish.bot_env())
    if (why := unrest(run, head)) is not None:
        return why
    theirs = core.run([*git, "rev-parse", f"origin/{run['base']}"]).strip()
    if not core.run([*git, "rev-list", "-n1", theirs, "--not", head]).strip():  # or each landing could start another
        return f"GitHub reports a conflict, but the branch already holds all of {run['base']}"
    if core.run([*git, "branch", "--list", name]).strip():  # an earlier try's copy that could not be removed
        omitted = []
        records = list(status.records(omitted, all_runs=True))
        if omitted:
            return "The run list could not be read completely"
        for card, old, _ in records:
            if old.get("branch") == name and old["repo"].lower() == run["repo"].lower():
                if not isinstance(old.get("clone"), str) or not old["clone"].strip():
                    return "The conflict branch owner has no usable clone"
                if old["clone"] == run["clone"]:
                    remove(old, pipeline.load(card))
    commit, said = marked(git, head, theirs)
    core.run([*git, "branch", "-f", "--no-track", name, commit])  # refused while a copy still has it
    verify = f"{{ git grep -nF -e '< {head}' -e '> {theirs}' >&2; test $? -eq 1; }}"
    if run.get("verify"):
        verify = f"( {run['verify']}\n) && {verify}"  # the newline: a command can end in a comment
    title = f"Resolve the conflicts of {progress.pr_name(pr['url'])} with {run['base']}"
    text = config.prompt("merge-conflicts", pr=pr["url"], base=run["base"], head=head, theirs=theirs,
                         conflicts="\n".join("> " + adhoc.said(line) for line in said) or "> none: git could merge it")
    try:
        adhoc.launch_run(run["clone"], name, title, None, run["base"], agent=core.kind_of(run.get("launch")),
                         tasks=[{"n": 1, "title": title, "model": pipeline.FIX_MODEL, "verify": verify, "text": text}],
                         lands={"card": run["card"], "pr": pr["url"], "branch": run["branch"], "head": head, "base": theirs})
    except (core.LaunchError, config.ConfigError) as error:
        if not adhoc.branch_holder(run["repo"], name):
            core.run([*git, "update-ref", "-d", f"refs/heads/{name}"])
            raise
        runs.log(f"{run['card']} conflicts: {error}")  # its own run is blocked, and its row says why


def left_open(card, head):
    """Whether the human's last answer about this head was Leave PR open. Not decisions.held_back: a send-back of a
    conflict the coder cannot fix (issue 222) is no reason to leave it."""
    given = next((r["answer"] for r in decisions.for_run_card(card, "build") if r.get("head") == head and r.get("answer")), {})
    return given.get("action") == "nothing" and "text" not in given


def unrest(run, *known):
    """Why a finished run is not at rest: "" while its agent is in a turn or at a dialog, words for anything else under
    way (a send-back or a merge, an edit, a commit the pull request, known, does not hold, or a multiplexer that cannot say).
    None when it rests, also with its agent gone."""
    tree = run["worktree"]
    if not Path(tree).is_dir():
        return None
    try:
        agent = multiplexers.of(run.get("launch")).agent(run["pane"])
        if agent is not None and agent.get("agent_status") not in launcher.READY:
            return ""
        if any(r["kind"] in ("build", "feedback") and r["status"] in ("answered", "executing")
               for r in decisions.for_run_card(run["card"])):
            return "a send-back or a merge of the pull request has not finished"
        publish.guard(run)
        git = publish.git_of(run)
        if core.run([*git, "status", "--porcelain", "--untracked-files=no"]).strip():
            return f"{tree} has changes that are not committed"
        if core.run([*git, "rev-list", "-n1", "HEAD", "--not", *known]).strip():
            return f"{tree} has commits that are not on the pull request"
    except runs.ERRORS as error:
        return adhoc.said(error)
    return None


def marked(git, head, theirs):
    """(commit, git's conflict messages): the merge of two commits as git leaves it, conflict markers included, as a
    commit with both parents. Only objects are written."""
    # Exit 1 is a merge with conflicts, and core.run drops a failure's output.
    tree, *rest = core.run(["sh", "-c", '"$@" || [ $? -eq 1 ]', "sh", *git, "merge-tree", "--write-tree", "--name-only",
                            "-z", head, theirs], env=publish.repo_only_env()).split("\0")
    commit = core.run([*git, "-c", "user.name=muster", "-c", "user.email=muster@localhost", "commit-tree", tree,
                       "-p", head, "-p", theirs, "-m", "The merge with its conflicts (never pushed)"],
                      env=publish.repo_only_env()).strip()
    return commit, [line for line in rest if line.startswith("CONFLICT") and "): " in line]


def tell(run, what=None, why=None):
    """Say once per head, with a wait of the finished run, why its conflict run cannot start or land; with no reason, or
    for a new head, the wait that said so closes. The wait's key names the head."""
    card, key = run["card"], f"{run['card']}:conflicts:{what}"
    wait = decisions.wait(card)
    if wait is not None and wait.get("opened") == "conflicts" and not (why and wait.get("key") == key):
        events.close_wait(card, "conflicts")
    if why:
        events.open_wait(adhoc.as_link(run),
                         f"{CANNOT}{what}. Fix the cause and it tries again by itself, or merge {run['base']} into "
                         f"{run['branch']} yourself.\nCause: {core.display(decisions.redact(adhoc.said(why)))}",
                         key, "conflicts")


def over(run, state):
    """True, with the run ended and nobody asked, when its pull request is no longer open at the commit it merges (or at
    the merge it pushed), or the human has left it open there or archived the finished run."""
    lands = run["lands"]
    pr = decisions.view(lands["pr"], "state,headRefOid", publish.bot_env())
    if pr["state"] == "OPEN" and (pr["headRefOid"] == state.get("merge") or pr["headRefOid"] == lands["head"]
                                  and states.standing(lands["card"]) == "ended" and not left_open(lands["card"], lands["head"])):
        return False
    end(run, state)
    return True


def land(run, state):
    """The reviewed tree becomes one merge commit on the pull request. Safe to repeat: its id is saved before the push,
    and git calls a push of what is already there up to date."""
    parent = run["lands"]["card"]
    try:
        with decisions.run_lock(parent):
            if not land_parent(run, state):
                return
    except core.LaunchError as error:
        runs.log(f"{run['card']} conflicts: parent is busy: {error}")
        return
    end(run, state, landed=True)


def land_parent(run, state):
    lands, finished = run["lands"], runs.load(run["lands"]["card"])
    if (why := unrest(finished, lands["head"], *filter(None, [state.get("merge")]))) is not None:
        if not why or not state["idle_since"]:
            state["idle_since"] = time.time()
            pipeline.save(run["card"], state)
        elif time.time() - state["idle_since"] >= PATIENCE:
            tell(finished, f"{progress.pr_name(lands['pr'])} at {lands['head'][:12]}", why)
        return  # the next flush looks again
    try:
        publish.guard(run)
        git = publish.git_of(run)
        ref, reviewed = f"refs/heads/{lands['branch']}", state["tasks"][0]["head"]
        try:
            if not state.get("merge"):
                # A copy that a multiplexer cut from the base would pass for a resolution, and drop the pull request's changes.
                core.run([*git, "merge-base", "--is-ancestor", lands["head"], reviewed], env=publish.repo_only_env())
                state["merge"] = core.run(
                    [*git, *publish.author(run), "commit-tree", f"{reviewed}^{{tree}}", "-p", lands["head"], "-p",
                     lands["base"], "-m", f"Merge {run['base']} into {lands['branch']}"], env=publish.repo_only_env()).strip()
                pipeline.save(run["card"], state)
            core.run([*git, *publish.HELPER, "push", f"--force-with-lease={ref}:{lands['head']}", "origin",
                      f"{state['merge']}:{ref}"], env={**publish.bot_env(), "LC_ALL": "C"})
        except core.CommandError as error:
            if "stale info" in str(error):  # someone pushed: the next look starts from their head
                return end(run, state)
            return pipeline.stop(run, state, "publish", adhoc.last_line(error))
    except core.LaunchError as error:
        return pipeline.stop(run, state, "refused", adhoc.said(error))
    cycle = 1 + len(sendback.delivered(decisions.for_run_card(lands["card"], "feedback")))
    try:
        decisions.review_card(lands["card"], lands["pr"], state["merge"], cycle)
    except core.LaunchError as error:  # the finished run's lock is busy: the next flush lands again, an up-to-date push
        runs.log(f"{run['card']} conflicts: no review due yet: {error}")
        return
    return True


def end(run, state, landed=False):
    """Archived, not done: no pull request of its own waits for a review, and a head that conflicts again gets a new
    run. cleanup removes what remove could not."""
    asks = [[r["id"], list(decisions.PENDING), "stale", {"outcome": GONE}]
            for r in decisions.for_run_card(run["card"], "question") if r["status"] in decisions.PENDING]
    pipeline.answered(run, state, "gone", {"end": asks, "status": "archived", "patch": {"step": None}},
                      ["close_sessions", "end_request", "set_blocked"])
    remove(run, None if landed else state)


def remove(run, state=None):
    """The run's copy goes: its worktree and its branch. With state, what its agents changed is first saved as a patch in
    the run's folder; a copy that cannot be saved stays."""
    card, tree, git = run["card"], run.get("worktree"), ["git", "-C", run["clone"]]
    try:
        multiplexer = multiplexers.of(run.get("launch"))
        if tree and Path(tree).is_dir():
            workspace = run.get("workspace")
            if multiplexer.NAME == "orca":
                entries = [wt for wt in multiplexer.worktrees(run["clone"]) if wt["path"] == tree
                           and wt["is_linked_worktree"] and wt["branch"] == run["branch"] and wt["prunable"] is None]
                current = entries[0]["open_workspace_id"] if len(entries) == 1 else None
                owner = (run.get("launch") or {}).get("owner")
                if not current or not workspace or owner != card:
                    raise core.CommandError("Orca conflict checkout identity cannot be confirmed")
                if current == workspace:
                    _, marker = launcher.owner_of(tree)
                    verified = marker and (marker.get("owner"), marker.get("branch")) == (owner, run["branch"])
                else:
                    verified = multiplexer.re_registered(workspace, current, clone=run["clone"],
                                                         branch=run["branch"], owner=owner)
                if not verified:
                    raise core.CommandError("Orca conflict checkout identity cannot be confirmed")
                workspace = current
            if state and (runs.run_dir(card) / "prepared").exists():  # else no agent has worked in it
                publish.set_aside(run, state["tasks"][0]["base"] or "HEAD")
            if multiplexer.NAME in launcher.DIRECT:
                try:
                    multiplexer.quiet(workspace, address=run.get("pane"))
                except multiplexers.NotReady as error:
                    raise core.CommandError(str(error)) from error
            if multiplexer.NAME == "orca":
                core.run(multiplexer.remove_argv(workspace, tree, True))
            else:
                with contextlib.suppress(*runs.ERRORS):  # a workspace closed by hand: git removes the rest
                    core.run(multiplexer.remove_argv(workspace, tree, True))
        if multiplexer.NAME != "orca":
            with contextlib.suppress(core.CommandError):  # the multiplexer removed it
                core.run([*git, "worktree", "remove", "--force", tree or "-"])
        core.run([*git, "branch", "-D", run["branch"]])  # refused while a worktree still has it
    except runs.ERRORS as error:
        runs.log(f"{card} conflicts: its copy is left to cleanup: {error}")
