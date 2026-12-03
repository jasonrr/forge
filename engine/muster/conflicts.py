"""conflicts: a finished run's pull request that conflicts with its base gets a run of its own
(docs/decisions/2026-12-03-merge-conflicts.md). notice, from the flush, starts it: a pipeline run with one task, on a
branch that begins at the merge as git left it (marked). The pipeline asks over before each step, and land when the
review has passed. Nothing is merged in the finished run's worktree, and the conflict run's branch is never pushed.
"""

import json
import time
from pathlib import Path

from . import adhoc, config, core, decisions, events, hosts, launcher, pipeline, progress, publish, runs

LOOK = 300  # s between two looks at one run's pull request
CANNOT = "Muster cannot start on the merge conflicts of "  # opens its wait card's text (tell)
GONE = "The pull request changed, was merged or was closed, so this question no longer matters."


def notice(run):
    """The flush's look at a closed run: one conflict run for each head that conflicts. Git, GitHub or a host that
    cannot answer raises: unknown is neither yes nor no, and a later look tries again."""
    card, seen = run["card"], runs.run_dir(run["card"]) / "conflicts-seen"
    if (run.get("lands") or not Path(run.get("worktree") or "/nonexistent").is_dir()
            or seen.exists() and time.time() - seen.stat().st_mtime < LOOK):
        return
    seen.touch()
    pr = next((pr for pr in json.loads(core.run(
        ["gh", "pr", "list", "-R", run["repo"], "--head", run["branch"], "--state", "all", "--json",
         "url,state,isDraft,mergeable,headRefOid,baseRefName,isCrossRepository"], env=publish.bot_env()))
        if pr["state"] == "OPEN" and pr["baseRefName"] == run["base"] and not pr.get("isCrossRepository")), None)
    if not pr or pr["isDraft"] or pr["mergeable"] == "MERGEABLE":
        return tell(run)
    head = pr["headRefOid"]
    name = f"chore/merge-pr-{decisions.pr_number(pr['url'])}-{head[:12]}"  # one per head: what makes the run unique
    if (pr["mergeable"] != "CONFLICTING" or adhoc.branch_holder(run["repo"], name) or left_open(card, head)
            or events.status(card) != "done"):  # archived: the human ended this run
        return
    git = ["git", "-C", run["clone"], *publish.SAFE]
    core.run([*git, *publish.HELPER, "fetch", "-q", "origin", f"refs/heads/{run['base']}", f"refs/heads/{run['branch']}"],
             env=publish.bot_env())
    if not at_rest(run, head):
        return
    theirs = core.run([*git, "rev-parse", f"origin/{run['base']}"]).strip()
    commit, said = marked(git, head, theirs)
    if not commit:
        return  # git merges it: GitHub's answer is old
    core.run([*git, "branch", "-f", "--no-track", name, commit])  # refused while an earlier copy still has it
    verify = f"{{ git grep -nF -e '< {head}' -e '> {theirs}' >&2; test $? -eq 1; }}"
    if run.get("verify"):
        verify = f"( {run['verify']}\n) && {verify}"  # the newline: a command can end in a comment
    title = f"Resolve the conflicts of {progress.pr_name(pr['url'])} with {run['base']}"
    text = config.prompt("merge-conflicts", pr=pr["url"], base=run["base"], head=head, theirs=theirs,
                         conflicts="\n".join("> " + adhoc.said(line) for line in said))
    try:
        adhoc.launch_run(run["clone"], name, title, None, run["base"], agent=core.kind_of(run.get("launch")),
                         tasks=[{"n": 1, "title": title, "model": pipeline.FIX_TIER, "verify": verify, "text": text}],
                         lands={"card": card, "pr": pr["url"], "branch": run["branch"], "head": head, "base": theirs})
    except (core.LaunchError, config.ConfigError) as error:
        if adhoc.branch_holder(run["repo"], name):  # its own card is blocked and has told the human
            return runs.log(f"{card} conflicts: {error}")
        core.run([*git, "update-ref", "-d", f"refs/heads/{name}"])
        return tell(run, f"{progress.pr_name(pr['url'])} at {head[:12]}", error)
    tell(run)


def left_open(card, head):
    """Whether the human's last answer about this head was Leave PR open. Not decisions.held_back: a send-back of a
    conflict the builder cannot fix (issue 222) is no reason to leave it."""
    given = next((r["answer"] for r in decisions.for_ledger(card, "build") if r.get("head") == head and r.get("answer")), {})
    return given.get("action") == "nothing" and "text" not in given


def at_rest(run, *known):
    """Whether nothing is under way in a finished run: no turn, no send-back or merge, no edit, and no commit that the
    pull request (known) does not hold. An agent that is gone rests; a host that cannot say raises."""
    if not Path(run["worktree"]).is_dir():
        return True
    agent = hosts.of(run.get("launch")).agent(run["pane"])
    if (agent is not None and agent.get("agent_status") not in launcher.READY
            or any(r["kind"] in ("build", "feedback") and r["status"] in ("answered", "executing")
                   for r in decisions.for_ledger(run["card"]))):
        return False
    if run.get("role"):
        publish.guard(run)
    git = publish.git_of(run) if run.get("role") else ["git", "-C", run["worktree"]]
    return not (core.run([*git, "status", "--porcelain", "--untracked-files=no"]).strip()
                or core.run([*git, "rev-list", "HEAD", "--not", *known]).strip())


def marked(git, head, theirs):
    """(commit, git's conflict messages): the merge of two commits as git leaves it, conflict markers included, as a
    commit with both parents. (None, []) when nothing conflicts. Only objects are written."""
    # The exit code is the answer (1: conflicts, even with no file named), and core.run drops a failure's output.
    tree, *rest, code = core.run(
        ["sh", "-c", '"$@"; code=$?; [ $code -le 1 ] && printf %s "$code"', "sh", *git, "merge-tree", "--write-tree",
         "--name-only", "-z", head, theirs], env=publish.repo_only_env()).split("\0")
    if code.strip() == "0":
        return None, []
    commit = core.run([*git, "-c", "user.name=muster", "-c", "user.email=muster@localhost", "commit-tree", tree,
                       "-p", head, "-p", theirs, "-m", "The merge with its conflicts (never pushed)"],
                      env=publish.repo_only_env()).strip()
    return commit, [line for line in rest if line.startswith("CONFLICT") and "): " in line]


def tell(run, what=None, why=None):
    """Say once per head, on the finished run's card, why its conflict run cannot start; with no reason, or for a new
    head, the card that said so closes."""
    directory = runs.run_dir(run["card"])
    if adhoc.wait_says(directory, CANNOT) and not (why and adhoc.wait_says(directory, what)):
        events.close_wait(directory, "conflicts")
    if why:
        events.open_wait(directory, adhoc.as_link(run),
                         f"{CANNOT}{what}. Fix the cause and it tries again by itself, or merge {run['base']} into "
                         f"{run['branch']} yourself.\nCause: {core.display(decisions.redact(adhoc.said(why)))}",
                         f"{run['card']}:conflicts:{what}")


def over(run, state):
    """True, with the run ended and nobody asked, when its pull request is no longer open at the commit it merges (or
    at the merge it pushed)."""
    pr = decisions.view(run["lands"]["pr"], "state,headRefOid", publish.bot_env())
    if pr["state"] == "OPEN" and pr["headRefOid"] in (run["lands"]["head"], state.get("merge")):
        return False
    end(run, state)
    return True


def land(run, state):
    """The reviewed tree becomes one merge commit on the pull request. Safe to repeat: its id is saved before the push,
    and git calls a push of what is already there up to date."""
    lands, finished = run["lands"], runs.load(run["lands"]["card"])
    try:
        if not at_rest(finished, lands["head"], *filter(None, [state.get("merge")])):
            return  # the next flush looks again
        publish.guard(run)
        git = publish.git_of(run)
        ref, reviewed = f"refs/heads/{lands['branch']}", state["tasks"][0]["head"]
        try:
            if not state.get("merge"):
                # A copy that a host cut from the base would pass for a resolution, and drop the pull request's changes.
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
            return pipeline.stop(run, state, f"publishing failed: {adhoc.last_line(error)}")
    except core.LaunchError as error:
        return pipeline.stop(run, state, adhoc.said(error))
    cycle = 1 + sum(r["status"] == "done" and r.get("outcome") in decisions.SENT
                    for r in decisions.for_ledger(lands["card"], "feedback"))
    decisions.review_card(lands["card"], finished, lands["pr"], state["merge"], cycle, "Its merge conflicts are resolved.")
    # The review card only wakes an agent. This one only pings the human, who may have no agent there.
    pr = progress.pr_name(lands["pr"])
    card = json.loads(core.kanban(
        "create", "--body", f"Merge conflicts resolved. ledger {lands['card']} | {lands['pr']}\n{core.PROVENANCE}",
        "--idempotency-key", f"landed:{lands['card']}:{state['merge']}", "--created-by", core.CREATED_BY, "--json", "--",
        f"{decisions.short(finished)}: {pr} can merge again"))
    if card["status"] == "ready":
        core.subscribe(card["id"], lands["card"], mode="notify")
        core.kanban("complete", card["id"], "--summary", f"✅ {pr} can merge again: its conflicts with {run['base']} are "
                                                         f"resolved. Read the new version before you merge it. {lands['pr']}")
    end(run, state)


def end(run, state):
    """Archived, not done: no pull request of its own waits for a review, and a head that conflicts again gets a new
    run. cleanup removes what remove could not."""
    pipeline.close_sessions(run, state)
    for req in decisions.for_ledger(run["card"], "question"):
        decisions.transition(req["id"], ("open", "answered"), "stale", outcome=GONE)
    pipeline.answered(run, state)
    core.kanban("archive", run["card"])
    state["step"] = "finished"
    pipeline.save(run["card"], state)
    remove(run)


def remove(run):
    """The run's copy goes, with whatever is in it: its worktree and its branch."""
    try:
        if Path(run["worktree"]).is_dir():
            core.run(hosts.of(run["launch"]).remove_argv(run["workspace"], run["worktree"], True))
        core.run(["git", "-C", run["clone"], "update-ref", "-d", f"refs/heads/{run['branch']}"])
    except runs.ERRORS as error:
        runs.log(f"{run['card']} conflicts: its copy is left to cleanup: {error}")
