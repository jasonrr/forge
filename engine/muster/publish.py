"""publish: a role run's commit, push and pull request, made by muster in its own process.

A role cannot write the git directory or the worktree's .git file, and holds no login. Muster still trusts neither:
its git commands on a role worktree name the git directory recorded at launch (git_of), hooks are off, and a commit
reads only the clone's own config. Every step reads state first, so a replayed finish repeats nothing.
"""

import datetime
import json
import os
import re
import tempfile
import time
import urllib.parse
from pathlib import Path

from . import config, core, lands, pulls, runs

SAFE = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "diff.ignoreSubmodules=all"]
COMMENT_MAX = 60000  # GitHub refuses a comment over 65,536 characters
HELPER = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]


def git_of(run):
    """git for a role worktree: the git directory recorded before the agent ran, never what its .git file says now.
    diff.ignoreSubmodules: status must not start a git process inside a directory the role made."""
    return ["git", "--git-dir", run["tree_git_dir"], "--work-tree", run["worktree"], *SAFE]


def guard(run):
    """Raises LaunchError unless the worktree's .git file is the one recorded at launch. The wall denies writing it;
    this is the second check, before muster runs anything on the worktree."""
    pointer = Path(run["worktree"]) / ".git"
    now = pointer.read_text(errors="replace") if pointer.is_file() and not pointer.is_symlink() else None
    if now != run["git_pointer"] and not (now is None and run["git_pointer"] == "" and not pointer.exists()):
        raise core.LaunchError("the worktree's .git file was changed: nothing is run or published")


def repo_only_env():
    """git reads the clone's config and nothing from the operator's home or the machine."""
    return {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def bot_env():
    """The bot's gh login when one is configured (as launcher.pane_env gives an agent), else the operator's own."""
    if not config.settings["gh_config_dir"]:
        return dict(os.environ)
    return {**os.environ, "GH_CONFIG_DIR": str(core.gh_config_dir()), "GH_TOKEN": "", "GITHUB_TOKEN": ""}


def can_push(repo):
    """False only when gh says the login has no push permission; an answer with no permissions object says nothing."""
    return core.run(["gh", "api", f"repos/{repo}", "-q", ".permissions.push"], env=bot_env()).strip() != "false"


def body(run):
    return (f"Written by a muster {run['role']} run (card {run['card']}), which had no network and no GitHub login. "
            f"Muster ran `{run['verify']}` inside the same wall, then made this commit and pull request itself.")


def closing(run, text):
    """The pull request body of a run tied to an issue ends `Closes #n`, so the merge closes it."""
    line = f"Closes #{run['issue']}" if run.get("issue") else ""
    return text if not line or text.rstrip().endswith(line) else f"{text.rstrip()}\n\n{line}"


def open_prs(run):
    """The pull requests the run works on (lands.pr_branch)."""
    return [pr for pr in pulls.of_branch(run["repo"], lands.pr_branch(run), env=bot_env())
            if pr["state"] in ("OPEN", "MERGED")]


def refuse_merged(run):
    if any(pr["state"] == "MERGED" for pr in open_prs(run)):
        raise core.LaunchError("the pull request is merged: nothing more is published from this run")


def untracked(listed):
    """The untracked entries of `git status --porcelain -z`: "?? <path>", unquoted, whatever the name holds."""
    return [entry for entry in listed.split("\0") if entry.startswith("?? ")]


def exclude_untracked(run):
    """Add what is untracked now to the list stage leaves out. Called after the verify command: what the check
    wrote (a junit.xml, a coverage report) is never published, by this finish or a replayed one."""
    path = runs.run_dir(run["card"]) / "untracked.json"
    before = json.loads(path.read_text()) if path.is_file() else []
    now = untracked(core.run([*git_of(run), "status", "--porcelain", "-z", "--untracked-files=normal"],
                             env=repo_only_env()))
    core.save_json(path, list(dict.fromkeys(before + now)))


def stage(run):
    """Stage what the role changed. Paths that were untracked before the agent started stay out (role_prepare's
    list: a .venv, node_modules). A nested repository is refused: git would record it as a submodule."""
    git = git_of(run)
    listed = runs.run_dir(run["card"]) / "untracked.json"
    before = json.loads(listed.read_text()) if listed.is_file() else []
    if before:
        # Only what is still untracked is named: git refuses the whole add when an exclude names a path the repo
        # ignores by now (the check wrote __pycache__/, then a coder added it to .gitignore; seen live 2026-11-28).
        # An ignored path is not staged anyway.
        now = set(untracked(core.run([*git, "status", "--porcelain", "-z", "--untracked-files=normal"],
                                     env=repo_only_env())))
        before = [line for line in before if line in now]
    skip = [f":(exclude,top,literal){line[3:].rstrip('/')}" for line in before]
    try:
        core.run([*git, "add", "-A", *(["--", ":/", *skip] if skip else [])], env=repo_only_env())
    except core.CommandError as error:  # a nested repository with no commit: git refuses it, and will again
        raise core.LaunchError(f"git could not stage the changes: {' '.join(str(error).split())[-300:]}") from None
    # --ignore-submodules=none: SAFE hides gitlinks from diffs, and this one must see them. A cached diff compares
    # the index with HEAD only; it starts no git inside the nested repository.
    raw = core.run([*git, "diff", "--cached", "--raw", "--no-renames", "--ignore-submodules=none"],
                   env=repo_only_env())
    nested = [line.split("\t", 1)[-1] for line in raw.splitlines() if line.split()[1:2] == ["160000"]]
    if nested:
        core.run([*git, "reset", "-q"], env=repo_only_env())
        raise core.LaunchError(f"a nested git repository cannot be published: {nested[0][:200]}")


def added(run, path):
    """Whether this branch added `path`: it is in HEAD and not on origin/<base>. Forge's rule for the plan it removes."""
    return bool(core.run([*git_of(run), "diff", "--name-only", "--diff-filter=A", f"origin/{run['base']}...HEAD",
                          "--", path], env=repo_only_env()).strip())


def ignored(run, path):
    """Whether .gitignore (or the clone's exclude file) keeps the file at `path` off the branch. A tracked file is not
    ignored, whatever the rules say."""
    return bool(core.run([*git_of(run), "ls-files", "--others", "--ignored", "--exclude-standard", "--", path],
                         env=repo_only_env()).strip())


def stage_paths(run, remove=(), add=()):
    """Stage exactly these paths, never `add -A`: `remove` leaves the branch, `add` is taken as the worktree has it.
    -f: a removed path goes even with uncommitted edits (a check or the standby coder wrote it), which git rm would
    refuse on every try. --ignore-unmatch: a repeat after a try that removed it and did not commit is not an error.
    An ignored path in `add` stays out, as everywhere muster publishes: git add would refuse it on every try. add -f:
    git can also refuse a tracked file that sits in an ignored directory."""
    git = git_of(run)
    for path in remove:
        core.run([*git, "rm", "-q", "-f", "--ignore-unmatch", "--", path], env=repo_only_env())
    if add := [path for path in add if not ignored(run, path)]:
        core.run([*git, "add", "-f", "--", *add], env=repo_only_env())


def staged(run):
    """Whether the index holds anything a commit would take."""
    return bool(core.run([*git_of(run), "diff", "--cached", "--name-only"], env=repo_only_env()).strip())


def ahead(run, ref="HEAD"):
    """Whether the ref holds a commit origin/<base> does not: something to push."""
    return core.run([*git_of(run), "rev-list", "--count", f"origin/{run['base']}..{ref}"],
                    env=repo_only_env()).strip() != "0"


def head(run):
    return core.run([*git_of(run), "rev-parse", "HEAD"], env=repo_only_env()).strip()


def set_aside(run, since="HEAD"):
    """Stage what the role changed and save everything since a commit as one patch in the run's folder. guard first, as
    every muster git command on a role worktree."""
    guard(run)
    stage(run)
    # Set aside, never lost: the human may have wanted a line of it. git writes the file itself (--output): a
    # dropped file need not be UTF-8, and muster never decodes it.
    directory = runs.run_dir(run["card"])
    directory.mkdir(parents=True, exist_ok=True)
    patch = directory / f"discarded-{time.time_ns()}.patch"
    core.run([*git_of(run), "diff", "--cached", "--binary", f"--output={patch}", since], env=repo_only_env())
    if patch.is_file() and not patch.stat().st_size:
        patch.unlink()


def discard(run):
    """Drop what a commit would have taken (a skipped task's files). Untracked-at-launch paths are never staged, so
    they survive."""
    set_aside(run)
    core.run([*git_of(run), "reset", "-q", "--hard", "HEAD"], env=repo_only_env())


def author(run):
    """The author is the operator's, read from their own config; the commit itself reads only the clone's."""
    return [arg for key in ("user.name", "user.email")
            for arg in ("-c", f"{key}={core.run(['git', '-C', run['clone'], 'config', key]).strip()}")]


class NothingToPublish(core.LaunchError):
    """The branch has no commit to push: the role changed nothing."""


def publish(run, message=None, draft=False, pr_body=None):
    """Commit what is staged, push it and open the pull request. A conflict run only commits: conflicts.land pushes."""
    git = git_of(run)
    if core.run([*git, "diff", "--cached", "--name-only"], env=repo_only_env()).strip():
        core.run([*git, *author(run), "commit", "-q", "--no-verify", "-m", message or run["title"]], env=repo_only_env())
    _push(run, draft, pr_body)


def _tree_entries(git, env, rev, paths):
    rows = core.run([*git, "ls-tree", rev, "--", *paths], env=env).splitlines()
    return {path: info.split() for row in rows for info, path in [row.split("\t", 1)]}


def _plan_commit(git, env, ref, marker, copies):
    candidates = core.run([*git, "log", "--format=%H", "--fixed-strings", f"--grep={marker}", ref], env=env)
    if not candidates:
        return None, None, []
    expected = {path: core.run([*git, "hash-object", "--no-filters", str(copy)], env=env).strip()
                for path, copy in copies.items()}
    for commit in candidates.splitlines():
        body = core.run([*git, "show", "-s", "--format=%b", commit], env=env)
        if marker not in body.splitlines():
            continue
        parents = core.run([*git, "rev-list", "--parents", "-n", "1", commit], env=env).split()
        if len(parents) != 2:
            continue
        parent = parents[1]
        entries = _tree_entries(git, env, commit, copies)
        changed = core.run([*git, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                            "--ignore-submodules=none", "-r", parent, commit], env=env).splitlines()
        if changed and set(changed) <= entries.keys() and all(
                mode in ("100644", "100755") and kind == "blob" and oid == expected[path]
                for path, (mode, kind, oid) in entries.items()):
            return commit, parent, list(entries)
    return None, None, []


def _ignored_in_index(git, env, path):
    try:
        core.run([*git, "check-ignore", "--quiet", "--", path], env=env)
    except core.CommandError as error:
        if not str(error).partition("\n")[0].endswith(": exit 1"):
            raise
        return False
    return True


def _sync_plan_index(git, env, ref, commit, parent, paths):
    """Advance baseline index entries for the documents, keeping intentional staging and later edits."""
    before = _tree_entries(git, env, parent, paths)
    initial = _tree_entries(git, env, commit, paths)
    current = _tree_entries(git, env, ref, paths)
    sync = {}
    for path in paths:
        entry = before.get(path)
        if initial[path] == entry or initial[path] != current.get(path):
            continue
        baseline = f"{entry[0]} {entry[2]} 0\t{path}\n" if entry else ""
        staged_entry = core.run([*git, "ls-files", "--stage", "--", path], env=env)
        if staged_entry == baseline:
            sync[path] = initial[path]
    if not sync:
        return
    # Git compares and takes the index lock during the two-tree merge. A concurrent staged change can refuse
    # the merge rather than being discarded by a path reset.
    with tempfile.TemporaryDirectory() as folder:
        alt = {**env, "GIT_INDEX_FILE": str(Path(folder) / "index")}
        core.run([*git, "read-tree", parent], env=alt)
        for path, (mode, _, oid) in sync.items():
            core.run([*git, "update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}"], env=alt)
        desired = core.run([*git, "write-tree"], env=alt).strip()
        _check_plan_branch(git, env, ref)
        core.run([*git, "read-tree", "-i", "-m", parent, desired], env=env)


def _check_plan_branch(git, env, ref):
    current = core.run([*git, "rev-parse", "--symbolic-full-name", "HEAD"], env=env).strip()
    if current != ref:
        raise core.LaunchError(f"the worktree is no longer on the run's branch {ref.removeprefix('refs/heads/')}")


def plan_snapshot(run, copies, message, pr_body):
    """Commit the launch copies through a disposable Git index, then publish or replay the branch."""
    git, env = git_of(run), repo_only_env()
    env.pop("GIT_INDEX_FILE", None)
    ref = f"refs/heads/{run['branch']}"
    _check_plan_branch(git, env, ref)
    marker = f"Muster-Plan: {run['card']}"
    commit, parent, included = _plan_commit(git, env, ref, marker, copies)
    if not commit:
        parent = core.run([*git, "rev-parse", ref], env=env).strip()
        with tempfile.TemporaryDirectory() as folder:
            alt = {**env, "GIT_INDEX_FILE": str(Path(folder) / "index")}
            core.run([*git, "read-tree", parent], env=alt)
            old = _tree_entries(git, env, parent, copies)
            included = [path for path in copies if path in old or not _ignored_in_index(git, env, path)]
            for path in included:
                oid = core.run([*git, "hash-object", "-w", "--no-filters", str(copies[path])], env=alt).strip()
                mode = "100755" if old.get(path, [""])[0] == "100755" else "100644"
                core.run([*git, "update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}"], env=alt)
            if included and core.run([*git, "diff", "--cached", "--name-only", parent], env=alt).strip():
                tree = core.run([*git, "write-tree"], env=alt).strip()
                sign = core.run([*git, "config", "--type=bool", "--default=false", "--get", "commit.gpgsign"],
                                env=env).strip() == "true"
                commit = core.run([*git, *author(run), "commit-tree", tree, "-p", parent,
                                   *(["-S"] if sign else []), "-m", message, "-m", marker], env=alt).strip()
                _check_plan_branch(git, env, ref)
                # The alternate index was seeded from parent. Git must refuse if the branch advanced since then.
                core.run([*git, "update-ref", "--no-deref", "-m", f"commit: {message}", ref, commit, parent], env=env)
    if commit:
        _sync_plan_index(git, env, ref, commit, parent, included)
    if commit or ahead(run, ref):
        _push(run, True, pr_body, ref)
    return (commit or parent) if run["plan"] in included else None


def _push(run, draft, pr_body, ref="HEAD"):
    if not lands.owns_pull_request(run):
        return
    if not ahead(run, ref):
        raise NothingToPublish(f"the {run['role']} changed nothing: there is nothing to publish")
    core.run([*git_of(run), *HELPER, "push", "origin", f"{ref}:refs/heads/{run['branch']}"], env=bot_env())
    try:
        if not open_prs(run):
            core.run(["gh", "pr", "create", "-R", run["repo"], "--head", run["branch"], "--base", run["base"],
                      "--title", run["title"], "--body", closing(run, pr_body if pr_body is not None else body(run)),
                      *(["--draft"] if draft else [])], env=bot_env())
    except core.CommandError as error:
        error.pushed = True  # the push worked: only the pull request could not be read or opened
        raise


def pr_url(run):
    """The url of the branch's one open pull request."""
    return next((pr["url"] for pr in open_prs(run) if pr["state"] == "OPEN"), None)


def view(run, fields):
    """(url, gh pr view json) of the open pull request."""
    url = pr_url(run)
    if url is None:
        raise core.LaunchError("the run has no open pull request")
    return url, json.loads(core.run(["gh", "pr", "view", url, "-R", run["repo"], "--json", fields], env=bot_env()))


def set_body(run, text):
    if not lands.owns_pull_request(run):
        return
    text = closing(run, text)
    url, now = view(run, "body,isDraft")
    if now["body"] != text:
        core.run(["gh", "pr", "edit", url, "-R", run["repo"], "--body", text], env=bot_env())


def comment(run, text, marker):
    """Post once per marker: a replay reads the comments back first."""
    marker = lands.comment_marker(run, marker)
    if not re.fullmatch(r"[a-z0-9-]+", marker):
        raise core.LaunchError(f"bad comment marker: {marker[:50]}")
    line = f"<!-- muster:{marker} -->"
    url, now = view(run, "comments")
    if not any(c["body"].rstrip().endswith(line) for c in now["comments"]):  # our marker is the last line
        if len(text) > COMMENT_MAX:
            text = text[:COMMENT_MAX] + "\n\n(cut: too long for one comment)"
        core.run(["gh", "pr", "comment", url, "-R", run["repo"], "--body", f"{text}\n\n{line}"], env=bot_env())


def issue_line(marker):
    """The last line of an issue body muster opens: the marker it is found by again."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", marker):
        raise core.LaunchError(f"bad issue marker: {marker[:50]}")
    return f"<!-- muster:{marker} -->"


def find_issue(run, line, since):
    """(url, body) of the issue, in any state, that the publishing login opened in the run's repository, that was
    last changed at or after `since` (ISO 8601, UTC), and whose body ends with `line`; else None. REST, not
    `gh issue list` (GraphQL, whose quota is far smaller: intake.intake) and not search (its index lags a new issue).
    --paginate reads every page, so the answer is never cut; `since` keeps the pages few. Raises CommandError when
    gh cannot answer: unknown is never "none"."""
    login = core.run(["gh", "api", "user", "-q", ".login"], env=bot_env()).strip()
    if not login:
        raise core.CommandError("gh api user: printed no login")
    query = urllib.parse.urlencode({"creator": login, "state": "all", "since": since, "per_page": 100})
    out = core.run(["gh", "api", "--paginate", "--jq", ".[]", f"repos/{run['repo']}/issues?{query}"], env=bot_env())
    for issue in (json.loads(each) for each in out.splitlines() if each.strip()):
        text = issue.get("body") or ""
        if "pull_request" not in issue and text.rstrip().endswith(line):  # the endpoint lists pull requests too
            return issue["html_url"], text
    return None


def open_issue(run, title, text, marker, since):
    """The issue of this marker in the run's repository, opened by the login that publishes, once per marker: the
    marker is the body's last line, and every try reads back first the login's issues changed since `since` (a time
    the caller saved before its first try). So a try whose gh issue create lost its answer after GitHub made the
    issue opens no second one (#258). Returns (url, holds): holds is False when the issue was found again with
    another body (an earlier try's findings), so the caller must still add `text` to it."""
    line = issue_line(marker)
    full = f"{text}\n\n{line}"
    if found := find_issue(run, line, since):
        url, now = found
        return url, now.replace("\r\n", "\n").rstrip() == full
    out = core.run(["gh", "issue", "create", "-R", run["repo"], "--title", title, "--body", full], env=bot_env())
    lines = out.strip().splitlines()
    if not lines or not lines[-1].startswith("https://"):
        raise core.CommandError("gh issue create: printed no issue URL")
    return lines[-1].strip(), True


def issue_comment(run, url, text, marker):
    """One more comment on an issue of the run's repository, by the login that publishes. Once per marker: a replay
    reads the issue's comments back first (#258)."""
    line = f"<!-- muster:{marker} -->"
    seen = json.loads(core.run(["gh", "issue", "view", url, "-R", run["repo"], "--json", "comments"], env=bot_env()))
    if not any(c["body"].rstrip().endswith(line) for c in seen["comments"]):
        core.run(["gh", "issue", "comment", url, "-R", run["repo"], "--body", f"{text}\n\n{line}"], env=bot_env())



def check_link(repo, url, issue_only=False):
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return None
    if not isinstance(url, str):
        return None
    kinds = r"issues" if issue_only else r"(?:issues|pull|actions/runs)"
    match = re.fullmatch(r"https://github\.com/" + re.escape(repo) + r"/(" + kinds + r")/([1-9][0-9]*)", url,
                         re.IGNORECASE)
    return f"https://github.com/{repo}/{match[1].lower()}/{match[2]}" if match else None


def check_facts(repo, facts):
    facts = facts if isinstance(facts, dict) else {}
    check = facts.get("check") if facts.get("check") in ("live check", "deploy workflow") else "not observed"
    def stamp(value):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                return datetime.datetime.fromtimestamp(value, datetime.timezone.utc).isoformat()
            except (ValueError, OverflowError, OSError):
                pass
        return "not observed"
    code = facts.get("exit_code")
    code = str(code) if type(code) is int else "not captured"
    run_id = facts.get("run_id")
    run_id = str(run_id) if type(run_id) is int and run_id > 0 else "not observed"
    link = check_link(repo, facts.get("link"))
    if link and "/actions/runs/" in link and check == "deploy workflow":
        if run_id == "not observed" or not link.endswith(f"/{run_id}"):
            link = None
    link = link or "not observed"
    body = (f"Check: {check}\nObserved: {stamp(facts.get('at'))}\n"
            f"Debugger receipt: {stamp(facts.get('received_at'))}\nExit code: {code}\n"
            f"Workflow run ID: {run_id}\nLink: {link}")
    return "Engine check facts", body


def record_check(run, record):
    title, body = check_facts(run["repo"], record.get("facts"))
    marker = record["marker"]
    if not isinstance(marker, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", marker):
        raise core.LaunchError("Invalid publication marker")
    target = record.get("issue")
    if target is not None:
        url = check_link(run["repo"], target, issue_only=True)
        if not url:
            raise core.LaunchError("Invalid issue URL")
        issue_comment(run, url, body, marker)
    else:
        url, holds = open_issue(run, title, body, marker, record["since"])
        url = check_link(run["repo"], url, issue_only=True)
        if not url:
            raise core.LaunchError("Invalid issue URL")
        if not holds:
            issue_comment(run, url, body, marker)
    return url

def ready(run):
    url, now = view(run, "body,isDraft")
    if now["isDraft"]:
        core.run(["gh", "pr", "ready", url, "-R", run["repo"]], env=bot_env())
