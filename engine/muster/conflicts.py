"""conflicts: a finished pull request that conflicts with its base goes back to its builder by itself
(docs/decisions/2026-12-03-merge-conflicts.md). The flush notices it (notice). A shut-in coder can run no git command that
writes, so muster starts the merge before any send-back is typed to it (start), and adhoc.finish commits what it resolved.
The merge in progress (MERGE_HEAD) and the feedback requests are the only state."""

import contextlib
import fcntl
import json
import os
import re
import time
from pathlib import Path

from . import config, core, decisions, events, hosts, launcher, progress, publish, runs

READ_EVERY = 5 * 60  # s between two reads of one run's pull request


def agent_of(run):
    return hosts.of(run.get("launch")).agent(run["pane"])


def notice(run):
    """The flush's look at a closed run: when GitHub says its open pull request conflicts, its idle builder gets a
    send-back, once for each head. What cannot be sent becomes a request for the human."""
    card, directory = run["card"], runs.run_dir(run["card"])
    read = directory / "conflict-read"
    if read.exists() and time.time() - read.stat().st_mtime < READ_EVERY:
        return
    if (not Path(run.get("worktree") or "/nonexistent").is_dir() or runs.owned(card)
            or (directory / core.WAIT_KIND).exists()):  # its agent waits for an answer, and a send-back is not one
        return
    agent = agent_of(run)
    if agent is None or agent.get("agent_status") not in launcher.READY:
        return
    read.touch()
    prs = json.loads(core.run(["gh", "pr", "list", "-R", run["repo"], "--head", run["branch"], "--state", "all",
                               "--json", f"{decisions.PR_FIELDS},mergeable"]))
    pr = next((pr for pr in prs if pr.get("mergeable") == "CONFLICTING"
               and not decisions.refusal(run, pr["url"], pr, pr["headRefOid"])), None)
    if pr is None or events.status(card) != "done" or left_alone(card, pr["headRefOid"]):
        return
    requests = decisions.for_ledger(card)
    if any(r["kind"] == "feedback" and (r.get("head") == pr["headRefOid"] or r["status"] in decisions.OPEN)
           or r["kind"] == "build" and r["status"] in ("answered", "executing") for r in requests):
        return
    sent = sum(r["kind"] == "feedback" and r["status"] == "done" and r.get("outcome") in decisions.SENT
               for r in requests)
    req = decisions.make_feedback(
        {"ledger": card, "run": decisions.run_of(card), "head": pr["headRefOid"], "base": run["base"], "pr": pr["url"],
         "cycle": 1 + sent}, config.prompt("build-conflict", base=run["base"]), auto="conflict", status="answered",
        answer={"action": "send"})
    decisions.execute(req["id"], f"cli:{os.getpid()}")
    req = decisions.load(req["id"])
    if req["status"] == "failed":  # nobody saw this request: whatever ended it, the human is asked (once, by _retry)
        decisions._retry(req, req["outcome"])


def left_alone(card, head):
    """Whether muster sends no conflict back for this head: the human left it open, or no agent is left to send it to."""
    return bool(decisions.skipped_pipeline(card)) or decisions.held_back(card, head)


def resolving(req, run):
    """Why a Merge tap on a conflicting pull request did not merge it, when muster has its builder resolve it; else None."""
    card, head = req["ledger"], req["head"]
    if run.get("kind") != "adhoc" or left_alone(card, head) or any(
            r["status"] not in decisions.OPEN and r.get("outcome") not in decisions.SENT
            for r in decisions.for_ledger(card, "feedback") if r.get("head") == head):  # the human said no, or it failed
        return None
    try:
        if agent_of(runs.load(card)) is None:
            return None
    except runs.ERRORS:
        return None
    return (f"the pull request conflicts with {run['base']}. Muster has the builder resolve the conflict, and a new "
            "card follows after the review")


# -- the merge muster starts in a shut-in coder's worktree -----------------------------------------------


def coder(card):
    """The run of `card` when a shut-in coder is its builder, else None."""
    if not (runs.run_dir(card) / "run.json").is_file():
        return None
    run = runs.load(card)
    return run if run.get("role") == "coder" else None


@contextlib.contextmanager
def locked(card):
    """The run's own lock: no merge starts or ends while a finish checks and commits the worktree (runs.drain)."""
    with open(runs.run_dir(card) / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def files(run, other):
    """The files that conflict when `other` is merged into HEAD. Computed from the two commits, so it is the same before
    the merge, during it, and after a finish staged everything."""
    out = core.run(["sh", "-c", '"$@" || [ $? -eq 1 ]', "sh",  # 1: it conflicts, and core.run drops a failure's output
                    *publish.git_of(run), "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", "HEAD",
                    other], env=publish.repo_only_env())
    return [name for name in out.split("\0")[1:] if name]


def begin(run):
    """Start the merge of the base and leave its conflict markers in the worktree: the conflicting files, [] when
    nothing conflicts. A merge already started is left as it is. Raises, with the worktree as it was, when git or the
    agent's state does not allow it."""
    publish.guard(run)
    with locked(run["card"]):
        git, base = publish.git_of(run), f"origin/{run['base']}"
        if not publish.merging(run):
            # --no-recurse-submodules: no git starts inside a directory the role made
            core.run([*git, *publish.HELPER, "fetch", "-q", "--no-recurse-submodules", "origin", run["base"]],
                     env=publish.bot_env())
            if not files(run, base):
                return []
            agent = agent_of(run)
            if agent is None or agent.get("agent_status") in ("working", "blocked"):
                raise core.LaunchError("the builder's session is gone" if agent is None else "the builder was busy")
            try:
                core.run([*git, "merge", "-q", "--no-commit", "--no-ff", "--no-autostash", "--no-overwrite-ignore",
                          base], env=publish.repo_only_env())
            except core.CommandError:  # a conflict too; a merge git refused has no MERGE_HEAD and changed nothing
                if not publish.merging(run):
                    raise
        return files(run, "MERGE_HEAD")


def tail(base, names):
    """How a shut-in coder's revision ends, after the merge it must resolve first."""
    merge = config.prompt("build-revision-conflict", base=base, files="\n".join(f"- `{n}`" for n in names))
    return (merge + "\n\n" if names else "") + config.prompt("build-revision-role")


def start(card):
    """Before a send-back is typed: (the prompt's tail, None), or (None, why) when the merge could not start. (None,
    None) for a builder that merges and pushes itself."""
    run = coder(card)
    if run is None:
        return None, None
    try:
        return tail(run["base"], begin(run)), None
    except runs.ERRORS as error:
        return None, f"Not sent: muster could not merge {run['base']} into the worktree first: {error}"


def abort(card):
    """The human chose not to send: undo the merge muster started. The coder's edits are set aside as a patch first: git
    ends no merge over a file edited since it was staged. An agent at work keeps its merge."""
    run = coder(card)
    if run is None or not publish.merging(run):
        return
    with locked(card):
        agent = agent_of(run)
        if agent is not None and agent.get("agent_status") in ("working", "blocked"):
            return
        publish.guard(run)
        core.run([*publish.git_of(run), "add", "-u"], env=publish.repo_only_env())
        publish.set_aside(run)
        core.run([*publish.git_of(run), "merge", "--abort"], env=publish.repo_only_env())


def refuse_markers(run):
    """Raises LaunchError while a file that conflicted still has the markers git wrote: `add -A` would call it resolved."""
    if not publish.merging(run):
        return
    marker = re.compile(rb"^(<{7,} HEAD|>{7,} origin/%s)\r?$" % re.escape(run["base"].encode()), re.M)
    for name in files(run, "MERGE_HEAD"):
        path = Path(run["worktree"]) / name
        if path.is_file() and not path.is_symlink() and marker.search(path.read_bytes()):
            raise core.LaunchError(f"{name} still has conflict markers")


# -- a failure asks --------------------------------------------------------------------------------------


def question(req, why):
    """What the human reads above the text of a conflict's send-back: the decision, what happened, the choices."""
    why = decisions.redact(" ".join(str(why).split()))[:500].rstrip(".")
    return (f"**Should the builder fix the merge conflict? · {progress.pr_name(req['pr'])} · "
            f"{decisions.short(req['run'])}**\n\n"
            f"The pull request cannot merge: {req['base']} changed the same lines. The builder has not fixed it. "
            f"Reason: {why}.\n\n"
            f"• {decisions.SEND}: the builder gets the text below and tries again. I would pick this.\n"
            f"• {decisions.DONT}: the pull request stays open, and a person must fix the conflict. Muster undoes a merge "
            "it started.")


def ask(run, why):
    """A conflict's builder stopped without finishing: one request with choices for each send-back, beside the wait card.
    Any send-back of a merge in progress is a conflict's."""
    requests = decisions.for_ledger(run["card"], "feedback")
    sent = next((r for r in requests if r["status"] == "done" and r.get("outcome") in decisions.SENT), None)
    if (sent is None or not (sent.get("auto") or run.get("role") and publish.merging(run))
            or any(r.get("retry_of") == sent["id"] for r in requests)):
        return
    decisions.make_feedback({**sent, "cycle": sent["cycle"] + 1}, sent.get("resolved") or sent["feedback"],
                            lead=question(sent, why), retry_of=sent["id"], auto="conflict")
