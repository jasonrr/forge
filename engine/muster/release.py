"""release: what the engine does to a repo once a pull request is ready, when the repo's own rules ask for it (design
point 11). A role judges, code acts: every function here reads a verdict a role or GitHub gave, reads the repo's rule,
and acts with the human's own gh login (decisions.human_gh_env). In a repo with no rule set nothing here calls GitHub."""

import json

from . import config, core, decisions, runs

GREEN = ("SUCCESS", "NEUTRAL", "SKIPPED")  # a finished check that holds no merge
CLEAN = ("CLEAN", "HAS_HOOKS")  # GitHub's merge state for "nothing holds this merge". The tap also takes UNSTABLE
WAITS = ("UNKNOWN", "BLOCKED", "UNSTABLE")  # not yet: GitHub is still working it out, or a required check still runs


def inside(path, allowed):
    """True when a repo path is one of the listed files or lies under one of the listed folders ("src/")."""
    return any(path == a or (a.endswith("/") and path.startswith(a)) for a in allowed)


def changed(repo, number):
    """Every path the pull request touches, a rename's old path too. None when GitHub's list is not the whole change."""
    pages = json.loads(core.run(["gh", "api", "--paginate", "--slurp", f"repos/{repo}/pulls/{number}/files?per_page=100"]))
    files = [f for page in pages for f in page]
    if len(files) != json.loads(core.run(["gh", "api", f"repos/{repo}/pulls/{number}"]))["changed_files"]:
        return None
    return [p for f in files for p in (f["filename"], f.get("previous_filename")) if p]


def checks(pr):
    """("green", None), ("wait", why) or ("no", why) from one read of mergeStateStatus and statusCheckRollup. GitHub
    stays the authority on checks (decisions.MERGEABLE). An entry of a shape this does not know counts as failed."""
    waiting, failed = [], []
    for c in pr.get("statusCheckRollup") or []:
        name = c.get("name") or c.get("context") or "a check"
        if c.get("__typename") == "CheckRun":
            if c.get("status") != "COMPLETED":
                waiting.append(name)
            elif c.get("conclusion") not in GREEN:
                failed.append(name)
        elif c.get("state") in ("PENDING", "EXPECTED"):
            waiting.append(name)
        elif c.get("state") != "SUCCESS":
            failed.append(name)
    state = pr.get("mergeStateStatus")
    if failed:
        return "no", f"the check {failed[0]} did not pass"
    if state in CLEAN and not waiting:
        return "green", None
    if waiting or state in WAITS:
        return "wait", "its checks pass" if waiting else f"GitHub's merge state is no longer {state}"
    return "no", f"GitHub's merge state is {state}"


def reviewer_verdict(run):
    """The pipeline's saved verdict for this run's card ({"head", "clean"}), or None: not a pipeline run, or one that
    did not finish its branch review."""
    from . import pipeline  # lazy: pipeline imports adhoc, which imports decisions

    try:
        if not runs.load(run["card"]).get("pipeline"):
            return None
        return pipeline.load(run["card"]).get("verdict")
    except (OSError, ValueError, KeyError):
        return None


def merge_rule(run, pr_url, head):
    """(word, why) for a merge recommendation on `head`. (None, None): the repo asks, nothing is read. ("merge", None):
    all conditions hold now. ("wait", why): only GitHub's checks are missing. ("ask", why): the human's tap decides.
    Called when the recommendation is recorded, on every pass while it waits, and again right before the merge."""
    repo = run["repo"]
    if config.repo_value("merge_rule", repo) != "by-itself":
        return None, None
    verdict = reviewer_verdict(run)
    if verdict is None:
        return "ask", "no reviewer checked this work"
    if not verdict["clean"]:
        return "ask", "the branch review found something to fix, or part of the work was skipped"
    if verdict["head"] != head:
        return "ask", "the pull request changed after the branch review"
    files = changed(repo, decisions.pr_number(pr_url))
    if files is None:
        return "ask", "GitHub did not list every changed file"
    outside = [f for f in files if not inside(f, config.merge_paths(repo))]
    if outside:
        more = f" (and {len(outside) - 1} more)" if len(outside) > 1 else ""
        return "ask", f"{outside[0]} is outside the paths this repo lists{more}"
    word, why = checks(decisions.view(pr_url, "mergeStateStatus,statusCheckRollup", decisions.human_gh_env()))
    return {"green": ("merge", None), "wait": ("wait", why)}.get(word, ("ask", why))
