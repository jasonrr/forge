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
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_GRAFT_FILE=os.devnull)
    p = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                        "-C", path, *args], check=False, env=env, capture_output=True, timeout=15)
    if optional and p.returncode == 1:
        return ""
    if p.returncode:
        raise ValueError(f"git {args[0]} failed in {path} ({p.returncode})")
    return os.fsdecode(p.stdout).removesuffix("\n")


def partial(path):
    return bool(git(path, "config", "--name-only", "--get-regexp",
                    r"^(extensions\.partialclone|remote\..*\.(promisor|partialclonefilter))$",
                    optional=True))


def guarded_options(path):
    # As in forge_update.guarded_git_status, even a read can launch a clean filter.
    if partial(path):
        raise ValueError("partial clone, skipped object reads")
    entries = git(path, "ls-files", "-v", "--stage", "-z").split("\0")
    if any(e and (e[0] == "S" or e[0].islower() or e.startswith("160000 ", 2)) for e in entries):
        raise ValueError("hidden index entries or submodules")
    keys = git(path, "config", "-z", "--name-only", "--get-regexp",
               r"^filter\..*\.(clean|process)$", optional=True)
    options = ["-c", "core.filemode=true"]
    for driver in sorted({k[7:k.rfind(".")] for k in keys.split("\0") if k}):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", driver) or git(
                path, "ls-files", "-z", "--", f":(attr:filter={driver})"):
            raise ValueError("cannot safely inspect configured Git filters")
        for setting in ("clean=", "process=", "required=false"):
            options.extend(["-c", f"filter.{driver}.{setting}"])
    return options


def edits(path):
    status = git(path, *guarded_options(path), "status", "--porcelain=v1", "-z",
                 "--untracked-files=all", "--ignore-submodules=all")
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
    refs = git(here, "for-each-ref", "--format=%(refname:strip=2)%00%(objectname)%00%(upstream)",
               "refs/heads/")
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
        checkout = {"path": str(path), "tip": tip if tip and tip.strip("0") else None,
                        "branch": branch or None, "helper": False, "edits": None}
        result["checkouts"].append(checkout)
        try:
            if git(path, "rev-parse", "--show-toplevel") != str(path) or Path(
                    git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")) != common:
                raise ValueError("checkout changed")
            if path.match(".claude/worktrees/agent-*"):
                checkout["helper"] = (Path(git(path, "rev-parse", "--absolute-git-dir")) /
                                      "CLAUDE_BASE").is_file()
            checkout["edits"] = edits(path)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            result["limitations"].append(f"{path}: {e}")
    return result


PR_FIELDS = """number title url state isDraft author{login} updatedAt mergedAt
headRepository{nameWithOwner} headRefName headRefOid baseRepository{nameWithOwner}
baseRefName baseRefOid mergeCommit{oid}"""
PAGE = "pageInfo{hasNextPage endCursor}"
READ_ERRORS = (OSError, ValueError, subprocess.TimeoutExpired)


def remote_identity(path, remote):
    remotes = git(path, "remote").splitlines()
    if not remote:
        remote = "origin" if "origin" in remotes else remotes[0] if len(remotes) == 1 else None
    if remote not in remotes:
        raise ValueError("choose a configured --remote")
    url = git(path, "remote", "get-url", "--", remote)
    match = re.fullmatch(r"(?:git@|https://|ssh://git@)([\w.-]+)[:/]([\w.-]+/[\w.-]+)", url, re.ASCII)
    if not match:
        raise ValueError("unrecognized GitHub remote, choose --remote")
    return match[1].lower(), match[2].removesuffix(".git")


def graphql(g, query, **variables):
    args = ["gh", "api", "graphql", "--hostname", g["host"]]
    for key, value in {"query":query, **variables}.items():
        args.extend(["-f", f"{key}={value}"])
    p = subprocess.run(args, env={**os.environ,"GH_PROMPT_DISABLED":"1"}, timeout=20,
                       check=False, capture_output=True)
    if not p.stdout:
        code = re.search(rb"HTTP \d{3}", p.stderr)
        raise ValueError(code[0].decode() if code else "gh failed, check host and login")
    response = json.loads(p.stdout)
    return response.get("data") or {}, bool(response.get("errors") or p.returncode)


def repository(g, fields, **variables):
    owner, name = g["repository"].split("/")
    params = "".join(f",${k}:String!" for k in variables)
    query = ("query($owner:String!,$name:String!" + params + "){repository(owner:$owner,name:$name){"
             + fields + "}}")
    data, failed = graphql(g, query, owner=owner, name=name, **variables)
    return data.get("repository") or {}, failed


def collect(g, heads, pages, prs):
    cursor = {}
    scopes = {f"b{i}":name for i,name in enumerate(heads)}
    for page in range(1, pages+1):
        error = None
        connections = {}
        try:
            after = ",after:$after" if cursor else ""
            if heads:
                fields = " ".join(
                    f"{key}:pullRequests(headRefName:${key},first:10,orderBy:{{field:UPDATED_AT,direction:DESC}}"
                    + after + "){nodes{" + PR_FIELDS + "} " + PAGE + "}" for key in scopes)
                connections, failed = repository(g, fields, **scopes, **cursor)
            else:
                query = ("query($search:String!" + (",$after:String!" if cursor else "")
                         + "){search(type:ISSUE,query:$search,first:30" + after
                         + "){nodes{...on PullRequest{" + PR_FIELDS + "}} " + PAGE + "}}")
                search = f"repo:{g['repository']} is:pr is:open author:{g['viewer']}"
                connections, failed = graphql(g, query, search=search, **cursor)
            if failed:
                error = "partial GitHub response"
        except READ_ERRORS as e:
            error = str(e)
        cursor = {}
        for key, scope in (scopes or {"search":"personal"}).items():
            connection = connections.get(key) or {}
            for pr in connection.get("nodes") or []:
                if pr and (pr.get("baseRepository") or {}).get("nameWithOwner") == g["repository"]:
                    prs[pr["number"]] = pr
            info = connection.get("pageInfo") or {}
            record = {"scope":scope, "page":page, "next":None}
            if error or "hasNextPage" not in info:
                record.update(error=error or "missing page", next=page)
                print(scope, record["error"], file=sys.stderr)
            elif info["hasNextPage"]:
                record["next"] = page+1
                if info.get("endCursor"):
                    cursor = {"after":info["endCursor"]}
            g["coverage"].append(record)
        if not cursor:
            break


def classify(result, g):
    path = result["here"]
    base = g["base"]
    try:
        if not base or partial(path) or git(path,"rev-parse","--is-shallow-repository") != "false":
            raise ValueError("partial or shallow history")
        git(path,"cat-file","-e",base["oid"]+"^{commit}")
    except READ_ERRORS:
        result["limitations"].append("remote base unavailable locally or history incomplete")
        base = None

    def reachable(oid):
        if base and oid:
            try:
                return git(path,"merge-base",oid,base["oid"],optional=True) == oid
            except READ_ERRORS:
                result["limitations"].append(f"ancestry unavailable for {oid}")
        return False

    for head in result["heads"]:
        matches = [p for p in g["prs"] if p["headRefName"] == head["branch"]
                   and p["headRefOid"] == head["tip"]
                   and (p.get("headRepository") or {}).get("nameWithOwner") == g["repository"]]
        group = "unresolved"
        evidence = "no integration established"
        if reachable(head["tip"]):
            group, evidence = "integrated", "ancestor of default branch"
        else:
            for p in matches:
                if p["state"] == "OPEN":
                    group, evidence = "open", p["url"]
                if (p["state"] == "MERGED" and base and p["baseRefName"] == base["name"]
                        and reachable((p.get("mergeCommit") or {}).get("oid"))):
                    group, evidence = "integrated", p["url"]
                    break
        g[group].append({**head, "evidence":evidence, "prs":[p["number"] for p in matches]})


def github(result, args):
    g = result["github"] = {"host":None,"repository":None,"viewer":None,"base":None,
                            "prs":[],"coverage":[],"integrated":[],"open":[],"unresolved":[]}
    g["host"], g["repository"] = remote_identity(result["here"],args.remote)
    owner,name = g["repository"].split("/")
    data, failed = graphql(g, """query($owner:String!,$name:String!){viewer{login}
        repository(owner:$owner,name:$name){nameWithOwner url defaultBranchRef{name target{oid}}}}""",
                           owner=owner,name=name)
    repo = data.get("repository") or {}
    g["viewer"] = (data.get("viewer") or {}).get("login")
    if (failed or not g["viewer"] or urlsplit(repo.get("url","")).hostname != g["host"]
            or repo["nameWithOwner"].lower() != g["repository"].lower()):
        raise ValueError("could not verify GitHub host, repository and login")
    g["repository"] = repo["nameWithOwner"]
    ref = repo.get("defaultBranchRef")
    if ref:
        g["base"] = {"name":ref["name"],"oid":ref["target"]["oid"]}
    else:
        result["limitations"].append("default branch unknown")
    names = [h["branch"] for h in result["heads"]]
    prs = {}
    if args.head:
        if args.head not in names:
            raise ValueError("--head must be a local branch")
        collect(g,[args.head],args.page or 1,prs)
    else:
        collect(g,[],args.page or 1,prs)
        if not args.page:
            for i in range(0,len(names),10):
                collect(g,names[i:i+10],1,prs)
    g["prs"] = list(prs.values())
    classify(result,g)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--github",action="store_true")
    parser.add_argument("--remote")
    parser.add_argument("--page",type=int)
    parser.add_argument("--head")
    args = parser.parse_args()
    if args.page is not None and args.page < 1:
        parser.error("--page must be positive")
    try:
        result = inventory(args.project)
    except READ_ERRORS as e:
        parser.error(str(e))
    if args.github:
        try:
            github(result,args)
        except READ_ERRORS as e:
            print(e,file=sys.stderr)
            result["limitations"].append(str(e))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
