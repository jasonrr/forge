"""Read work in one project. No setup or third-party Python packages required."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def git(path, *args, optional=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_GRAFT_FILE=os.devnull)
    p = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                        "-C", path, *args], env=env, capture_output=True, timeout=15)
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
            change = dict(status=item[:2], path=item[3:])
            if set(item[:2]) & {"R", "C"}:
                change["from"] = next(fields)
            changes.append(change)
    return changes


def inventory(project):
    common = Path(git(project, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    here = git(project, "rev-parse", "--show-toplevel")
    root = common.parent if common.name == ".git" else common
    result = dict(root=str(root), here=here, base=None, heads=[], checkouts=[], limitations=[])
    refs = git(here, "for-each-ref", "--format=%(refname:strip=2)%00%(objectname)%00%(upstream)",
               "refs/heads/")
    for line in refs.split("\n") if refs else []:
        name, tip, upstream = line.split("\0")
        result["heads"].append(dict(branch=name, tip=tip, upstream=upstream or None))
    for record in git(here, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        if not record:
            continue
        fields = dict(item.partition(" ")[::2] for item in record.split("\0"))
        if "bare" in fields:
            continue
        path = Path(fields["worktree"])
        tip = fields.get("HEAD")
        branch = fields.get("branch", "").removeprefix("refs/heads/")
        checkout = dict(path=str(path), tip=tip if tip and tip.strip("0") else None,
                        branch=branch or None, helper=False, edits=None)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    try:
        result = inventory(args.project)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        parser.error(str(e))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
