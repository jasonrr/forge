"""A Full access run's record: one run.json of kind full-access for a linked worktree, made by `muster track`."""
import fcntl
import json
from pathlib import Path

from . import core, launcher, runs

KIND = "full-access"


def is_ours(run):
    return run.get("kind") == KIND


def session_dir(card):
    return runs.run_dir(card) / "sessions"


def git(cwd, *args):
    return core.run(["git", "-C", str(cwd), *args]).strip()


def make(cwd):
    """The card of the record for the linked worktree at cwd, made when there is none; None when this is no place for one."""
    from . import adhoc  # lazy: adhoc imports runs at the top of the module

    try:
        top = git(cwd, "rev-parse", "--show-toplevel")
        git_dir = Path(git(cwd, "rev-parse", "--absolute-git-dir"))
        common = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        if git_dir == common:  # the main checkout
            return None
        link = git_dir / core.CARD_FILE
        known = None
        if link.is_file():
            try:
                known = json.loads(link.read_text())
                card = known["card"]
            except (ValueError, KeyError, TypeError):  # a torn link is as good as none: make it again
                known = None
        if known is not None:
            if known.get("kind") != KIND:  # an issue run's link
                return None
            if (runs.run_dir(card) / "run.json").is_file():
                return card
        branch = git(cwd, "branch", "--show-current")
        clone = common.parent
        origin = git(clone, "remote", "get-url", "origin")
    except core.CommandError:
        return None
    match = adhoc.ORIGIN.search(origin)
    if not branch or not match:
        return None
    repo = match.group(1)
    base, _ = launcher.base_of(clone, None)
    runs.runs_dir().mkdir(parents=True, exist_ok=True)
    with open(runs.runs_dir() / "launch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        held = adhoc.branch_holder(repo, branch)
        if held and not is_ours(runs.load(held)):
            return None
        card = held or json.loads(core.kanban(
            "create", "--body", f"full access run {repo} {branch}\n{core.PROVENANCE}",
            "--idempotency-key", f"track:{repo}:{branch}", "--created-by", core.CREATED_BY, "--json", "--", branch))["id"]
        core.save_json(runs.run_dir(card) / "run.json", {
            "card": card, "repo": repo, "clone": str(clone), "branch": branch, "base": base, "title": branch,
            "kind": KIND, "worktree": top,
            "launch": {"clone": str(clone), "branch": branch, "base": base, "path": top}})
        session_dir(card).mkdir(parents=True, exist_ok=True)
        core.save_json(link, {"card": card, "repo": repo, "title": branch, "worktree": top, "base": base,
                              "branch": branch, "kind": KIND})
    return card


def track(args):
    """The hook's entry: print the card; never fail the agent."""
    try:
        card = make(args.cwd)
        if card:
            print(card)
    except Exception as error:  # noqa: BLE001 - a hook must exit 0 and never block the agent
        core.log("track", f"{args.cwd}: {error}")
    return 0
