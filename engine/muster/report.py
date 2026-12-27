"""Read work in one project. No setup or third-party Python packages required."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit


def git(path, *args, optional=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", GIT_GRAFT_FILE=os.devnull
    )
    p = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", path, *args],
        check=False,
        env=env,
        capture_output=True,
        timeout=15,
    )
    if optional and p.returncode == 1:
        return ""
    if p.returncode:
        raise ValueError(f"git {args[0]} failed in {path} ({p.returncode})")
    return os.fsdecode(p.stdout).removesuffix("\n")


def partial(path):
    return bool(
        git(
            path,
            "config",
            "--name-only",
            "--get-regexp",
            r"^(extensions\.partialclone|remote\..*\.(promisor|partialclonefilter))$",
            optional=True,
        )
    )


def guarded_options(path):
    # As in forge_update.guarded_git_status, even a read can launch a clean filter.
    if partial(path):
        raise ValueError("partial clone, skipped object reads")
    entries = git(path, "ls-files", "-v", "--stage", "-z").split("\0")
    if any(e and (e[0] == "S" or e[0].islower() or e.startswith("160000 ", 2)) for e in entries):
        raise ValueError("hidden index entries or submodules")
    keys = git(path, "config", "-z", "--name-only", "--get-regexp", r"^filter\..*\.(clean|process)$", optional=True)
    options = ["-c", "core.filemode=true"]
    for driver in sorted({k[7 : k.rfind(".")] for k in keys.split("\0") if k}):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", driver) or git(
            path, "ls-files", "-z", "--", f":(attr:filter={driver})"
        ):
            raise ValueError("cannot safely inspect configured Git filters")
        for setting in ("clean=", "process=", "required=false"):
            options.extend(["-c", f"filter.{driver}.{setting}"])
    return options


def edits(path):
    status = git(
        path,
        *guarded_options(path),
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--ignore-submodules=dirty",
    )
    fields = iter(status.split("\0"))
    changes = []
    for item in fields:
        if item:
            change = {"status": item[:2], "path": item[3:]}
            if set(item[:2]) & {"R", "C"}:
                change["from"] = next(fields)
            changes.append(change)
    return changes


def inventory(project):
    common = Path(git(project, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    here = git(project, "rev-parse", "--show-toplevel")
    root = common.parent if common.name == ".git" else common
    result = {"root": str(root), "here": here, "base": None, "heads": [], "checkouts": [], "limitations": []}
    refs = git(here, "for-each-ref", "--format=%(refname:strip=2)%00%(objectname)%00%(upstream)", "refs/heads/")
    for line in refs.split("\n") if refs else []:
        name, tip, upstream = line.split("\0")
        result["heads"].append({"branch": name, "tip": tip, "upstream": upstream or None})
    for record in git(here, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        if not record:
            continue
        fields = dict(item.partition(" ")[::2] for item in record.split("\0"))
        if "bare" in fields:
            continue
        path = Path(fields["worktree"])
        tip = fields.get("HEAD")
        branch = fields.get("branch", "").removeprefix("refs/heads/")
        checkout = {
            "path": str(path),
            "tip": tip if tip and tip.strip("0") else None,
            "branch": branch or None,
            "helper": False,
            "edits": None,
        }
        result["checkouts"].append(checkout)
        try:
            if (
                git(path, "rev-parse", "--show-toplevel") != str(path)
                or Path(git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")) != common
            ):
                raise ValueError("checkout changed")
            if path.match(".claude/worktrees/agent-*"):
                checkout["helper"] = (Path(git(path, "rev-parse", "--absolute-git-dir")) / "CLAUDE_BASE").is_file()
            checkout["edits"] = edits(path)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            result["limitations"].append(f"{path}: {e}")
    return result


PR_FIELDS = """number title url state isDraft author{login} updatedAt mergedAt
headRepository{nameWithOwner} headRefName headRefOid baseRepository{nameWithOwner}
baseRefName baseRefOid mergeCommit{oid}"""
PAGE = "pageInfo{hasNextPage endCursor}"
READ_ERRORS = (OSError, ValueError, subprocess.TimeoutExpired)


def default_remote(remotes):
    return "origin" if "origin" in remotes else remotes[0] if len(remotes) == 1 else None


def recent(result, remote):
    path = result["here"]
    gaps = result["limitations"]
    result.update(recent=[], recent_ref=None)
    try:
        options = guarded_options(path) + ["-c", "log.showSignature=false", "-c", "core.hooksPath=/dev/null"]
        if git(path, "rev-parse", "--is-shallow-repository") != "false":
            raise ValueError("shallow history")
        branches = {h["branch"] for h in result["heads"]}
        remote = remote or default_remote(git(path, "remote").splitlines())
        prefix = f"refs/remotes/{remote or 'origin'}/"
        target = git(path, "symbolic-ref", "-q", "--", prefix + "HEAD", optional=True)
        base = result.get("github", {}).get("base") or {}
        default = base.get("name")
        if not default and target.startswith(prefix) and git(
            path, "rev-parse", "--verify", "--quiet", target, optional=True
        ):
            default = target[len(prefix):]
        if default in branches:
            ref = "refs/heads/" + default
        else:
            ref = next(("refs/heads/" + b for b in ("main", "master") if b in branches), "HEAD")
            gaps.append(f"local default branch unavailable, using fallback {ref}")
        result["recent_ref"] = ref
        log = git(
            path, *options, "log", "--first-parent", "-6", "--no-patch", "--no-notes", "--no-decorate",
            "--format=%H%x00%s", "-z", ref, "--",
        )
        if ref.startswith("refs/heads/"):
            tip = log.partition("\0")[0]
            branch = ref.removeprefix("refs/heads/")
            tracking = prefix + branch
            tracked = git(path, "rev-parse", "--verify", "--quiet", tracking, optional=True)
            if tracked and tracked != tip:
                gaps.append(f"recent history: {ref} differs from {tracking} ({tracked})")
            if base and base["name"] == branch and base["oid"] != tip:
                gaps.append(f"recent history: {ref} differs from GitHub default ({base['oid']})")
        fields = iter(log.removesuffix("\0").split("\0"))
        for revision, subject in zip(fields, fields):
            names = git(
                path, *options, "diff-tree", "--root", "--diff-merges=first-parent", "--no-commit-id",
                "--name-only", "--no-ext-diff", "--no-textconv", "--no-renames", "-r", "-z", revision, "--",
            )
            paths = names.split("\0")[:-1]
            if len(paths) > 30 or len(subject) > 300:
                gaps.append(f"recent change truncated at {revision}")
            result["recent"].append({"revision": revision, "subject": subject[:300], "paths": paths[:30]})
    except READ_ERRORS as e:
        gaps.append(f"recent history unavailable: {e}")


def remote_identity(path, remote):
    remotes = git(path, "remote").splitlines()
    if not remote:
        remote = default_remote(remotes)
    if remote not in remotes:
        raise ValueError("choose a configured --remote")
    url = git(path, "remote", "get-url", "--", remote)
    match = re.fullmatch(r"(?:git@|https://|ssh://git@)([\w.-]+)[:/]([\w.-]+/[\w.-]+)", url, re.ASCII)
    if not match:
        raise ValueError("unrecognized GitHub remote, choose --remote")
    return match[1].lower(), match[2].removesuffix(".git")


def graphql(g, query, **variables):
    args = ["gh", "api", "graphql", "--hostname", g["hostname"]]
    for key, value in {"query": query, **variables}.items():
        args.extend(["-f", f"{key}={value}"])
    p = subprocess.run(
        args, env={**os.environ, "GH_PROMPT_DISABLED": "1"}, timeout=20, check=False, capture_output=True
    )
    if not p.stdout:
        code = re.search(rb"HTTP \d{3}", p.stderr)
        raise ValueError(code[0].decode() if code else "gh failed, check host and login")
    response = json.loads(p.stdout)
    return response.get("data") or {}, bool(response.get("errors") or p.returncode)


def repository(g, fields, **variables):
    owner, name = g["repository"].split("/")
    params = "".join(f",${k}:String!" for k in variables)
    query = "query($owner:String!,$name:String!" + params + "){repository(owner:$owner,name:$name){" + fields + "}}"
    data, failed = graphql(g, query, owner=owner, name=name, **variables)
    return data.get("repository") or {}, failed


def collect(g, heads, pages, prs):
    cursor = {}
    scopes = {f"b{i}": name for i, name in enumerate(heads)}
    for page in range(1, pages + 1):
        error = None
        connections = {}
        try:
            after = ",after:$after" if cursor else ""
            if heads:
                fields = " ".join(
                    f"{key}:pullRequests(headRefName:${key},first:10,orderBy:{{field:UPDATED_AT,direction:DESC}}"
                    + after
                    + "){nodes{"
                    + PR_FIELDS
                    + "} "
                    + PAGE
                    + "}"
                    for key in scopes
                )
                connections, failed = repository(g, fields, **scopes, **cursor)
            else:
                query = (
                    "query($search:String!"
                    + (",$after:String!" if cursor else "")
                    + "){search(type:ISSUE,query:$search,first:30"
                    + after
                    + "){nodes{...on PullRequest{"
                    + PR_FIELDS
                    + "}} "
                    + PAGE
                    + "}}"
                )
                search = f"repo:{g['repository']} is:pr is:open author:{g['viewer']}"
                connections, failed = graphql(g, query, search=search, **cursor)
            if failed:
                error = "partial GitHub response"
        except READ_ERRORS as e:
            error = str(e)
        cursor = {}
        for key, scope in (scopes or {"search": "personal"}).items():
            connection = connections.get(key) or {}
            for pr in connection.get("nodes") or []:
                if pr and (pr.get("baseRepository") or {}).get("nameWithOwner") == g["repository"]:
                    prs[pr["number"]] = pr
            info = connection.get("pageInfo") or {}
            record = {"scope": scope, "page": page, "next": None}
            if error or "hasNextPage" not in info:
                record.update(error=error or "missing page", next=page)
                print(ascii(scope), ascii(record["error"]), file=sys.stderr)
            elif info["hasNextPage"]:
                record["next"] = page + 1
                if info.get("endCursor"):
                    cursor = {"after": info["endCursor"]}
            g["coverage"].append(record)
        if not cursor:
            break


def classify(result, g):
    path = result["here"]
    base = g["base"]
    try:
        if not base or partial(path) or git(path, "rev-parse", "--is-shallow-repository") != "false":
            raise ValueError("partial or shallow history")
        git(path, "cat-file", "-e", base["oid"] + "^{commit}")
    except READ_ERRORS:
        result["limitations"].append("remote base unavailable locally or history incomplete")
        base = None

    def reachable(oid):
        if base and oid:
            try:
                return git(path, "merge-base", oid, base["oid"], optional=True) == oid
            except READ_ERRORS:
                result["limitations"].append(f"ancestry unavailable for {oid}")
        return False

    for head in result["heads"]:
        matches = [
            p
            for p in g["prs"]
            if p["headRefName"] == head["branch"]
            and p["headRefOid"] == head["tip"]
            and (p.get("headRepository") or {}).get("nameWithOwner") == g["repository"]
        ]
        group = "unresolved"
        evidence = "no integration established"
        if reachable(head["tip"]):
            group, evidence = "integrated", "ancestor of default branch"
        else:
            for p in matches:
                if p["state"] == "OPEN":
                    group, evidence = "open", p["url"]
                if (
                    p["state"] == "MERGED"
                    and base
                    and p["baseRefName"] == base["name"]
                    and reachable((p.get("mergeCommit") or {}).get("oid"))
                ):
                    group, evidence = "integrated", p["url"]
                    break
        g[group].append({**head, "evidence": evidence, "prs": [p["number"] for p in matches]})


COMMENTS = """comments(last:10){pageInfo{hasPreviousPage} nodes{url body createdAt updatedAt author{login}}}"""
DETAIL = (
    PR_FIELDS
    + COMMENTS
    + """
body createdAt closedAt reviewDecision
reviewRequests(first:20){pageInfo{hasNextPage} nodes{requestedReviewer{__typename
 ...on User{login} ...on Team{slug} ...on Bot{login} ...on Mannequin{login}}}}
reviews(last:10){pageInfo{hasPreviousPage} nodes{url body state submittedAt author{login} commit{oid}}}
closingIssuesReferences(first:5){pageInfo{hasNextPage} nodes{number repository{nameWithOwner}}}
commits(last:1){nodes{commit{oid statusCheckRollup{state contexts(first:30){
 pageInfo{hasNextPage} nodes{__typename ...on CheckRun{name status conclusion detailsUrl completedAt}
 ...on StatusContext{context state targetUrl createdAt}}}}}}}
"""
)


def selected_diff(path, detail, filename):
    if any(part in ("", ".", "..") for part in filename.split("/")):
        raise ValueError("expected a repository-relative file")
    options = guarded_options(path)
    base, head = detail["baseRefOid"], detail["headRefOid"]
    if not all(re.fullmatch("[0-9a-f]{40}", oid or "") for oid in (base, head)):
        raise ValueError("revision unknown")
    if git(path, "rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("shallow history")
    ancestor = git(path, "merge-base", base, head)
    # Literal pathspecs also match directories. Require a regular file at either revision.
    modes = [git(path, "ls-tree", "-z", oid, "--", ":(literal)" + filename) for oid in (ancestor, head)]
    if not any(modes) or any(m and not m.startswith("100") for m in modes):
        raise ValueError("expected a regular tracked file")
    patch = git(
        path,
        *options,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--no-color",
        ancestor,
        head,
        "--",
        ":(literal)" + filename,
    )
    return {
        "base": ancestor,
        "head": head,
        "path": filename,
        "patch": patch[:16000],
        "truncated": len(patch) > 16000,
    }


def detail_report(result, g, number, filename):
    repo, failed = repository(g, "pullRequest(number:" + str(number) + "){" + DETAIL + "}")
    d = repo.get("pullRequest")
    if not d or d["number"] != number or (d.get("baseRepository") or {}).get("nameWithOwner") != g["repository"]:
        raise ValueError("selected pull request unavailable")
    g["detail"] = d
    coverage = g["coverage"]
    coverage.append({"scope": f"PR #{number}", "error": "partial response" if failed else None})
    commits = (d.pop("commits", None) or {}).get("nodes") or []
    commit = (commits[-1] or {}).get("commit") if commits else None
    current = commit and commit.get("oid") == d["headRefOid"]
    d["checksRead"] = bool(current and not failed and "statusCheckRollup" in commit)
    d["checks"] = commit.get("statusCheckRollup") if current else None
    if d["checks"]:
        d["checks"]["oid"] = commit["oid"]
    if not d["checksRead"]:
        coverage.append({"scope": "checks", "error": "incomplete or head changed"})
    d["linked"] = []
    for link in (d.get("closingIssuesReferences") or {}).get("nodes") or []:
        if not link or (link.get("repository") or {}).get("nameWithOwner") != g["repository"]:
            coverage.append({"scope": "linked issue", "error": "outside repository or unavailable"})
            continue
        n = int(link["number"])
        fields = (
            "issue(number:" + str(n) + "){number url title state body createdAt updatedAt closedAt "
            "labels(first:30){pageInfo{hasNextPage} nodes{name}} " + COMMENTS + "}"
        )
        try:
            records, partial_read = repository(g, fields)
            issue = records.get("issue")
            if not issue:
                raise ValueError("issue unavailable")
            labels = (issue.get("labels") or {}).get("nodes") or []
            paused = issue["title"].startswith("Paused:") or any(
                label and label["name"] == "paused" for label in labels
            )
            match = re.search(r"^Branch: `([A-Za-z0-9][A-Za-z0-9._/-]*)`", issue.get("body") or "", re.MULTILINE)
            issue["pausedBranch"] = match[1] if paused and match else None
            d["linked"].append(issue)
            if partial_read:
                coverage.append({"scope": f"issue #{n}", "error": "partial response"})
        except READ_ERRORS as e:
            coverage.append({"scope": f"issue #{n}", "error": str(e)})
    if filename is not None:
        try:
            d["diff"] = selected_diff(result["here"], d, filename)
        except READ_ERRORS as e:
            coverage.append({"scope": "diff", "error": str(e)})


def github(result, args):
    g = result["github"] = {
        "hostname": None,
        "repository": None,
        "viewer": None,
        "base": None,
        "prs": [],
        "coverage": [],
        "integrated": [],
        "open": [],
        "unresolved": [],
    }
    g["hostname"], g["repository"] = remote_identity(result["here"], args.remote)
    if g["hostname"] != args.hostname.lower():
        raise ValueError(f"local only: confirm GitHub Enterprise hostname {g['hostname']} before using --hostname")
    owner, name = g["repository"].split("/")
    data, failed = graphql(
        g,
        """query($owner:String!,$name:String!){viewer{login}
        repository(owner:$owner,name:$name){nameWithOwner url defaultBranchRef{name target{oid}}}}""",
        owner=owner,
        name=name,
    )
    repo = data.get("repository") or {}
    g["viewer"] = (data.get("viewer") or {}).get("login")
    if (
        failed
        or not g["viewer"]
        or urlsplit(repo.get("url", "")).hostname != g["hostname"]
        or repo["nameWithOwner"].lower() != g["repository"].lower()
    ):
        raise ValueError("could not verify GitHub host, repository and login")
    g["repository"] = repo["nameWithOwner"]
    ref = repo.get("defaultBranchRef")
    if ref:
        g["base"] = {"name": ref["name"], "oid": ref["target"]["oid"]}
    else:
        result["limitations"].append("default branch unknown")
    if args.pr:
        detail_report(result, g, args.pr, args.path)
        return
    names = [h["branch"] for h in result["heads"]]
    prs = {}
    if args.head:
        if args.head not in names:
            raise ValueError("--head must be a local branch")
        collect(g, [args.head], args.page or 1, prs)
    else:
        collect(g, [], args.page or 1, prs)
        if not args.page:
            for i in range(0, len(names), 10):
                collect(g, names[i : i + 10], 1, prs)
    g["prs"] = list(prs.values())
    classify(result, g)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--recent", action="store_true")
    parser.add_argument("--github", action="store_true")
    parser.add_argument("--remote")
    parser.add_argument("--hostname", default="github.com", help="expected GitHub server for this remote")
    parser.add_argument("--page", type=int)
    parser.add_argument("--head")
    parser.add_argument("--pr", type=int)
    parser.add_argument("--path")
    args = parser.parse_args()
    if args.pr is not None and (args.pr < 1 or args.head or args.page or not args.github):
        parser.error("use --github --pr NUMBER without --head or --page")
    if args.path is not None and not args.pr:
        parser.error("--path requires --pr")
    if args.page is not None and args.page < 1:
        parser.error("--page must be positive")
    try:
        result = inventory(args.project)
    except READ_ERRORS as e:
        parser.error(ascii(str(e)))
    if args.github:
        try:
            github(result, args)
        except READ_ERRORS as e:
            print(ascii(str(e)), file=sys.stderr)
            result["limitations"].append(str(e))
    if args.recent:
        recent(result, args.remote)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
