"""cleanup: close a workspace muster opened, once its work is finished and every pane has been quiet
for 30 minutes; warn the human about one left with unsaved work.

Cron runs it every five minutes. Every workspace with a durable owner record is covered:

  issue     a <branch_prefix><n> worktree whose <git dir>/muster-card.json names this repository,
            issue n, this worktree path and its open workspace
  run       an ad-hoc run: <data dir>/runs/<card>/run.json names repo, branch, base, worktree
            and workspace
  coding    <data dir>/workspaces/<name>.json, kind "coding", with the same fields
  analysis  <data dir>/workspaces/<name>.json, kind "analysis": a workspace with no pull request,
            opened by `hermes muster open`. herdr reuses workspace ids, so the record also names
            the workspace label and the terminal id of its first pane.

A workspace without a record is not ours and is never touched.

A coding worktree (issue, run, coding) is removed only when all of these hold:

  merged   at least one pull request from its branch, every one merged into its base from this
           repository, and HEAD is the head commit of the newest (issue: whose body has a line
           `Closes #<n>`)
  clean    `git status --porcelain --untracked-files=all` prints nothing but agent scaffolding a
           tool copied in from the main checkout (see `scaffolding`)
  pushed   HEAD is the head of a pull request, or every commit of HEAD is on a remote ref
  quiet    every pane with an agent is idle or done; every other pane runs only a shell,
           herdr-reviewr, herdr-file-view or lazygit; nothing else runs under any pane's shell but MCP or language servers
           (a job started with &, an agent's background command)

An analysis workspace needs only quiet. Closing it deletes no file.

Those facts, with each pane's agent state counter, foreground processes and visible screen, make
a fingerprint. herdr keeps no idle timestamp, so the state file records when this job first saw the
current fingerprint. Once runs no more than MAX_GAP apart, on a clock that never went backwards,
have seen the same fingerprint for IDLE seconds, everything is read again, and only if it still
matches does the multiplexer's remove (herdr: `herdr worktree remove --workspace`; orca: `orca worktree rm`) or
close (herdr: `herdr workspace close`; orca: close muster's own terminal) run, never with --force unless preserve() kept the checkout first (below). The branch stays, locally and on GitHub. Any failed check or command
drops the record, so the 30-minute window starts over. Before that remove, the scaffolding copies
are read again, backed up under backups/cleanup with a manifest, and deleted, since git refuses to
remove a checkout with untracked files; any change to them since the check keeps the workspace.

A run whose work ended without a merge (issue #34) is removed under the same clean, pushed and quiet
checks when its run card reads `archived` and no pull request from its branch is open, and nothing still owns
the run: no open, answered or executing decision request, no undelivered outbox event, no launch or recover
holding its lock. Any evidence that cannot be read completely keeps the worktree. A run whose issue was closed as
not planned or a duplicate, with no open pull request, is retired first: a neutral `retired` comment and an
archived run card, after its quiet window. A quiet run whose pull requests were all closed unmerged while its issue
stays open gets one notice asking the human to archive its run card or keep it.

Work, conversation and resources are separate. A run's work is resolved once its run card reads `done` and the newest
pull request from its branch is merged, none open (an open one is still in review). Then its open build, feedback and
design requests end, and its topic closes (conversation.finish), whatever is left of its worktree: the checks below
gate only the removal. A run with no conversation reference (topics off, always so in standalone) gets the same steps
when its newest pull request is the one its `review` activity record names; its merge is recorded in its activity
folder (progress.mark_resolved), which its status reads (issue #501). Such a run gets no kept-worktree warning today:
only a run with a conversation reference does. A resolved run with one, whose worktree is still kept a day later by
any of them, gets one warning card per blocker, in the main chat; archiving the card keeps the worktree, and that
blocker never pings again.

A finished run whose worktree is already gone, whoever removed it (issue #33), is retired too: its run card reads
`done`, its topic is still open or closed (or it has no conversation reference), a record outside the worktree (run.json, launch.json) names the path,
herdr no longer lists that path and it is not on disk, no pull request from its branch is open, and nothing still
owns the run. The gateway then deletes its topic, as for any archived run card. This includes a run cleanup just
removed: its topic closes, then is deleted on the next pass.

A finished worktree (its pull requests merged as the merged gate says, whatever its HEAD; or its run card archived) that is
not clean, not pushed or not at the merged head is preserved, then removed with --force. preserve() writes a
self-contained git bundle of HEAD and of a commit shaped like `git stash push -u` makes (the index, the tracked files
on disk, the untracked files git does not ignore) to backups/cleanup/<time>-<name>/, fetches it back into an empty
repository to check every id, writes a manifest with the one restore command, and reads the checkout again: any
change keeps it. Files git ignores (.env, build output, dependencies) are never read or kept. Nothing still owns
the run (owner_free). A conflict in progress, an intent-to-add entry, a file flagged assume-unchanged or
skip-worktree (git hides its edits), a repository inside the checkout or submodules cannot be preserved faithfully:
those, and work that is not finished, keep the worktree.

A coding worktree kept that way is never removed. Unless a pull request from its branch is open (work under way),
once per state, a card on the muster board, subscribed notify+wake and blocked, pings the human and wakes the agent
with the workspace, branch, reason and what each choice does. The card is archived when that state changes, or
when the worktree is gone from the disk; a new problem opens a new card. This job never pushes, commits, discards,
deletes a branch, merges or deploys.
"""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import sqlite3
import stat
import sys
import time
import tomllib
import traceback
from datetime import datetime
from pathlib import Path

from . import (
    cards,
    config,
    conversation,
    core,
    decisions,
    events,
    launcher,
    multiplexers,
    pi,
    progress,
    release,
    runs,
    states,
    track,
)
from .multiplexers import NotReady


def state_path():
    return config.data_dir() / "logs" / "cleanup.json"


def lock_path():
    return core.lock_path("cleanup")


def owned_dir():
    return config.data_dir() / "workspaces"


def backups_dir():
    return config.data_dir() / "backups" / "cleanup"


IDLE = 1800
OVERDUE = 86400  # s after a run's work resolved before a worktree still kept is escalated
# Cron runs every 300 s. A longer gap between two observations (sleep, cron off) is time nobody watched.
MAX_GAP = 900
# How far GitHub's merge time may run ahead of this clock before the clock is not trusted.
SKEW = 300
# Agent scaffolding files a tool copies into each new worktree.
# Only these paths may be deleted as copies, and only when `copied` proves them one.
SCAFFOLD = re.compile(r"AGENTS\.md|\.agents/.+|\.codex/.+")
# `git status --porcelain` codes of a merge conflict in progress.
UNMERGED = {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}
# Where preserve() names HEAD and the stash-shaped commit, in the clone for the bundle only and in the bundle.
REFS = "refs/muster-preserve"
FAILURES = (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, TypeError, AttributeError)
ASK_LINE = config.prompt("cleanup-warning-cue")
KEEP = ("- Keep it: leave it, or archive this warning card to clear it from the board. Nothing is removed while "
        "this stands.")
clock = time.time


def say(line):
    """One log line: whitespace folded, anything shaped like a GitHub token redacted."""
    print(core.SECRET.sub("[redacted]", " ".join(str(line).split()))[:400])


def trace(error):
    """Where an error no command or file explains came from, GitHub tokens redacted: a bug here or a damaged record."""
    if not isinstance(error, (core.CommandError, core.LaunchError, config.ConfigError, OSError)):
        print(core.SECRET.sub("[redacted]", "".join(traceback.format_exception(error))), end="")


def git(path, *args):
    return core.run(["git", "-C", path, *args])


def digest(data):
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


class Fingerprint(str):
    """digest(parts' values), carrying the evidence it was made from so a restarted quiet clock can say what moved."""
    evidence: dict | None = None


def fingerprint(**parts):
    made = Fingerprint(digest(list(parts.values())))  # the same digest as before: no clock restarts on upgrade
    made.evidence = {"parts": {k: digest(v) for k, v in parts.items() if k != "seen"}, "seen": parts["seen"]}
    return made


def moved(old, new):
    """What differs between two evidence records: part names, and each pane entry (keyed by its first field) as
    old -> new."""
    if not isinstance(old, dict):
        return "no evidence from the last run"
    names = [k for k in new["parts"] if old.get("parts", {}).get(k) != new["parts"][k]]
    def by_id(seen):
        return {str(e[0] if isinstance(e, list) and e else i): e for i, e in enumerate(seen or [])}
    was, now = by_id(old.get("seen")), by_id(new["seen"])
    names += [f"seen {k}: {json.dumps(was.get(k))} -> {json.dumps(now.get(k))}"
              for k in sorted(was.keys() | now.keys()) if was.get(k) != now.get(k)]
    return "; ".join(names) or "nothing in the evidence"


def logged(line):
    say(line)
    core.log("cleanup", core.SECRET.sub("[redacted]", line))


FACTS = ("locked", "prunable")  # what git's own listing says of a worktree (multiplexers.git_worktrees)


def listed(clone, multiplexer):
    """The multiplexer's linked worktrees of the clone, each with git's `locked` and `prunable` facts, asked of git
    when the multiplexer's own listing lacks them (herdr's). A prunable entry, a folder deleted by hand that git still
    lists, is gone: it is left out. Cleanup never runs `git worktree prune`: it writes the clone's git dir."""
    found = [w for w in multiplexer.worktrees(clone) if w.get("is_linked_worktree")]
    if any(not all(k in w for k in FACTS) for w in found):
        said = {os.path.realpath(w["path"]): w for w in multiplexers.git_worktrees(clone)}
        found = [w if all(k in w for k in FACTS) else with_facts(w, said) for w in found]
    return [w for w in found if w.get("prunable") is None]


def with_facts(wt, said):
    """The multiplexer's entry with git's facts, matched by real path: a symlinked or trailing-slash spelling names the
    same folder. An entry git does not list is `unlisted`: its facts are unknown, so its check keeps it."""
    path = wt.get("path")
    mine = said.get(os.path.realpath(path)) if isinstance(path, str) and path else None
    if mine is None:
        return {**wt, "locked": None, "prunable": None, "unlisted": True}
    return {**wt, **{k: mine[k] for k in FACTS}}


def find(clone, path, multiplexer):
    """The multiplexer's current entry for this checkout. NotReady when it no longer lists it."""
    wt = next((w for w in listed(clone, multiplexer) if w.get("path") == path), None)
    if wt is None:
        raise NotReady(f"{multiplexer.NAME} no longer lists {path}")
    return wt


def intake_link(repo, wt, multiplexer):
    """An issue worktree's link, from the card the launch left in its git dir."""
    path, workspace = wt["path"], wt.get("open_workspace_id")
    card = json.loads(Path(git(path, "rev-parse", "--absolute-git-dir").strip(), core.CARD_FILE).read_text())
    number = card.get("issue")
    if (not isinstance(number, int)
            or (card.get("repo"), card.get("worktree"), card.get("workspace")) != (repo, path, workspace)):
        raise NotReady(f"card names {card.get('repo')}#{number} {card.get('worktree')} {card.get('workspace')}; "
                       f"{multiplexer.NAME} has {wt.get('branch')} {path} {workspace}")
    return {"repo": repo, "branch": f"{config.settings['branch_prefix']}{number}",
            "base": card.get("base", "main"),  # cards from before the base was recorded
            "worktree": path, "workspace": workspace, "issue": number,
            "card": {k: v for k, v in card.items() if k != "multiplexer"}}


def regular(root, rel):
    """The bytes of root/rel, or None unless it is a regular file reached through no symlink."""
    parts = Path(rel).parts
    if not parts or Path(rel).is_absolute() or any(part in (".", "..") for part in parts):
        return None
    path = Path(root)
    for part in parts[:-1]:
        path = path / part
        if not stat.S_ISDIR(os.lstat(path).st_mode):
            return None
    fd = os.open(path / parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        return handle.read() if stat.S_ISREG(os.fstat(fd).st_mode) else None


def mcp_only(data, roots):
    """True when this .codex/config.toml holds nothing but MCP servers whose command and args are
    the ones each root's .mcp.json names: the config a tool generates from .mcp.json."""
    servers = tomllib.loads(data.decode())
    if list(servers) != ["mcp_servers"] or not servers["mcp_servers"]:
        return False
    sources = [json.loads(regular(root, ".mcp.json"))["mcpServers"] for root in roots]
    return all(server == {"command": source[name]["command"], "args": source[name]["args"]}
               for name, server in servers["mcp_servers"].items() for source in sources)


def copied(path, clone, rel):
    """sha256 of the worktree's file when it is a copy of the main checkout's: the same bytes;
    .codex/hooks.json the same JSON once this worktree's path reads as main's; .codex/config.toml,
    which main does not have, generated from .mcp.json. None otherwise, or on any doubt."""
    try:
        mine = regular(path, rel)
        if mine is None:
            return None
        theirs = regular(clone, rel) if os.path.lexists(Path(clone, rel)) else None
        same = (mine == theirs
                or (rel == ".codex/hooks.json" and theirs is not None
                    and json.loads(mine.decode().replace(str(path), str(clone))) == json.loads(theirs))
                or (rel == ".codex/config.toml" and not os.path.lexists(Path(clone, rel))
                    and mcp_only(mine, (path, clone))))
        return hashlib.sha256(mine).hexdigest() if same else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def scaffolding(path, clone, status):
    """(copies, rest): the untracked scaffolding files that are verified copies, as sorted
    [path, sha256] pairs, and every other line of `git status --porcelain`."""
    copies, rest = [], []
    for line in status.splitlines():
        sha = line.startswith("?? ") and SCAFFOLD.fullmatch(line[3:]) and copied(path, clone, line[3:])
        if sha:
            copies.append([line[3:], sha])
        else:
            rest.append(line)
    return sorted(copies), rest


def clear(link, clone, copies):
    """Back up and delete the scaffolding copies the check found, read again first: anything else
    untracked or changed keeps them all. The backup's path."""
    path = link["worktree"]
    now, rest = scaffolding(path, clone, git(path, "status", "--porcelain", "--untracked-files=all"))
    if rest or now != copies:
        raise NotReady("scaffolding changed right before removal")
    backup = backups_dir() / f"{int(clock())}-{Path(path).name}"
    for rel, sha in copies:
        (backup / "files" / rel).parent.mkdir(parents=True, exist_ok=True)
        (backup / "files" / rel).write_bytes(regular(path, rel))
        if hashlib.sha256((backup / "files" / rel).read_bytes()).hexdigest() != sha:
            raise NotReady(f"scaffolding changed right before removal: {rel}")
    (backup / "manifest.json").write_text(json.dumps({
        "worktree": path, "clone": str(clone), "branch": link["branch"], "workspace": link["workspace"],
        "files": copies, "restore": f"mkdir -p {path} && cp -Rp {backup}/files/. {path}/"}, indent=2))
    for rel, sha in copies:
        data = regular(path, rel)
        if data is None or hashlib.sha256(data).hexdigest() != sha:
            raise NotReady(f"scaffolding changed right before removal: {rel}")
        Path(path, rel).unlink()
    for rel, _ in copies:  # the directories they leave empty
        for parent in Path(rel).parents:
            if str(parent) != ".":
                try:
                    Path(path, parent).rmdir()
                except OSError:
                    break
    return backup


def submodules(path):
    """Why git refuses to remove this worktree without --force, or None. git 2.54 refuses (validate_no_submodules in
    builtin/worktree.c) when a submodule in the worktree's index is checked out (its folder has a `.git`), or when the
    worktree's own git dir has a `modules` folder. A `.gitmodules` file alone, or submodules never initialised, do not
    stop it."""
    for entry in git(path, "ls-files", "--stage", "-z").split("\0"):
        mode, _, name = entry.partition("\t")
        if mode.startswith("160000 ") and os.path.lexists(Path(path, name, ".git")):
            return f"submodule {name} is checked out"
    modules = Path(git(path, "rev-parse", "--absolute-git-dir").strip(), "modules")
    if modules.is_dir():
        return f"its git dir holds submodules ({modules})"
    return None


def unpreservable(path, rest):
    """Why preserve() could not keep the checkout faithfully, from these `git status --porcelain` lines and the index's
    flags, or None."""
    for line in rest:
        if line[:2] in UNMERGED:
            return f"cannot preserve: {line[3:]} has a merge conflict"
        if line[:2] == " A":
            return f"cannot preserve: {line[3:]} is only marked to add (git add -N)"
        if line.startswith("?? ") and line.endswith("/"):
            return f"cannot preserve: {line[3:]} is a repository inside the checkout"
    if rest and os.path.lexists(Path(path, ".gitmodules")):
        return "cannot preserve: the checkout has submodules"
    # git status and `git add -u` skip a file flagged assume-unchanged (a lowercase tag) or skip-worktree (S), so
    # neither the status above nor snapshot() sees its edits (issue #49).
    for line in git(path, "ls-files", "-v", "-z").split("\0"):
        if line[:1].islower() or line[:1] == "S":
            return f"cannot preserve: {line[2:]} is marked assume-unchanged or skip-worktree, so git hides its edits"
    return None


def snapshot(path, scratch):
    """The checkout as git ids: HEAD and the trees of the index, the tracked files on disk and the untracked files git
    does not ignore. Writes git objects and files in scratch only: never the checkout, its index or a ref."""
    index = git(path, "rev-parse", "--path-format=absolute", "--git-path", "index").strip()
    found = {"head": git(path, "rev-parse", "HEAD").strip()}
    listing = git(path, "ls-files", "--others", "--exclude-standard", "-z")
    (scratch / "untracked").write_text(listing)
    for name, add in (("index", None), ("work", ["add", "-u"]),
                      ("untracked", listing and ["add", f"--pathspec-from-file={scratch / 'untracked'}",
                                                 "--pathspec-file-nul"])):
        env = {**os.environ, "GIT_INDEX_FILE": str(scratch / f"{name}.index")}
        if name != "untracked":
            shutil.copyfile(index, env["GIT_INDEX_FILE"])
        if add:
            core.run(["git", "-C", path, *add], env=env)
        found[name] = core.run(["git", "-C", path, "write-tree"], env=env).strip()
    return found, [rel for rel in listing.split("\0") if rel]


def earlier_backup(link, ids, untracked):
    """A finished backup of this checkout that holds exactly these ids, its bundle intact, or None. A removal that
    failed after preserve() tries again each quiet window: an unchanged checkout needs no second backup (#255)."""
    root, name = backups_dir(), Path(link["worktree"]).name
    if not root.is_dir():
        return None
    for folder in sorted(root.iterdir(), reverse=True):
        if folder.name.startswith(".") or not folder.name.endswith(f"-{name}"):
            continue
        with contextlib.suppress(OSError, ValueError, AttributeError):
            made = json.loads((folder / "manifest.json").read_text())
            if ((made.get("worktree"), made.get("branch"), made.get("ids"), made.get("untracked"))
                    == (link["worktree"], link["branch"], ids, untracked)
                    and hashlib.sha256((folder / "repo.bundle").read_bytes()).hexdigest() == made.get("bundle_sha256")):
                return folder
    return None


def preserve(link):
    """Keep everything removing the checkout would lose, but what git ignores, outside the repository: a bundle of
    HEAD's history and of a commit shaped as `git stash push -u` makes, fetched back into an empty repository to check
    every id, and a manifest with the one restore command. Read again after: any change keeps the checkout.
    An earlier backup that holds exactly this checkout is returned, and nothing new is written.
    The backup's path; on a failure no backup."""
    path, branch = link["worktree"], link["branch"]
    final = backups_dir() / f"{int(clock())}-{Path(path).name}"
    tmp = final.with_name(f".tmp-{final.name}")
    tmp.mkdir(parents=True, mode=0o700)
    try:
        ids, untracked = snapshot(path, tmp)
        kept = earlier_backup(link, ids, untracked)
        if kept:
            shutil.rmtree(tmp)
            return kept
        who = ["-c", "user.name=muster", "-c", "user.email=muster@localhost", "commit-tree"]
        head = ids["head"]
        index = git(path, *who, ids["index"], "-p", head, "-m", f"index on {branch}").strip()
        loose = git(path, *who, ids["untracked"], "-m", f"untracked files on {branch}").strip()
        wip = git(path, *who, ids["work"], "-p", head, "-p", index, "-p", loose, "-m", f"WIP on {branch}").strip()
        bundle = tmp / "repo.bundle"
        try:  # git bundle names refs only, never a bare id; cleanup's lock keeps these to one pass
            git(path, "update-ref", f"{REFS}/head", head)
            git(path, "update-ref", f"{REFS}/wip", wip)
            git(path, "bundle", "create", "-q", str(bundle), f"{REFS}/head", f"{REFS}/wip")
        finally:
            for name in ("head", "wip"):
                with contextlib.suppress(*FAILURES):
                    git(path, "update-ref", "-d", f"{REFS}/{name}")
        check = tmp / "check"
        core.run(["git", "init", "-q", str(check)])
        core.run(["git", "-C", str(check), "fetch", "-q", str(bundle), f"{REFS}/*:{REFS}/*"])
        back = core.run(["git", "-C", str(check), "rev-parse", f"{REFS}/head", f"{REFS}/wip^1", f"{REFS}/wip^{{tree}}",
                         f"{REFS}/wip^2^{{tree}}", f"{REFS}/wip^3^{{tree}}"]).split()
        if back != [head, head, ids["work"], ids["index"], ids["untracked"]]:
            raise NotReady("preservation failed: the bundle does not read back")
        shutil.rmtree(check)
        for leftover in tmp.glob("untracked*"):
            leftover.unlink()
        for leftover in tmp.glob("*.index"):
            leftover.unlink()
        q = shlex.quote
        (tmp / "manifest.json").write_text(json.dumps({
            "repo": link["repo"], "worktree": path, "branch": branch, "workspace": link["workspace"],
            "head": head, "wip": wip, "ids": ids, "untracked": untracked,
            "bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(), "bundle_bytes": bundle.stat().st_size,
            "excluded": "files git ignores (.env, local config, build output, dependencies) were not kept",
            "restore": (f"mkdir {q(path)} && git -C {q(path)} init -q && git -C {q(path)} fetch -q "
                        f"{q(str(final / 'repo.bundle'))} '{REFS}/*:{REFS}/*' && git -C {q(path)} switch -q -c "
                        f"{q(branch)} {REFS}/head && git -C {q(path)} stash apply --index {REFS}/wip"),
            "note": "Restores a standalone repository at the path (or any new path), needing neither the clone nor "
                    "GitHub. Add a remote or a worktree by hand."}, indent=2))
        os.replace(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    again = final / ".check"
    again.mkdir()
    try:
        if snapshot(path, again) != (ids, untracked):
            raise NotReady(f"changed right after preservation (backup {final} kept)")
    finally:
        shutil.rmtree(again, ignore_errors=True)
    return final


def merged_gate(link, prs, head, now, exact=True):
    """Why this worktree's pull requests do not allow removal yet, or None. exact=False: whatever HEAD is."""
    repo, branch, base = link["repo"], link["branch"], link["base"]
    if not prs:
        return f"no pull request from {branch}"
    for pr in prs:
        if (not pr["merged_at"] or pr["base"]["ref"] != base or pr["head"]["ref"] != branch
                or pr["head"]["repo"]["full_name"].lower() != repo.lower()):
            return f"PR #{pr['number']} is not merged from {branch} into {base}"
        if datetime.fromisoformat(pr["merged_at"].replace("Z", "+00:00")).timestamp() > now + SKEW:
            return f"PR #{pr['number']} merged after this clock's now: clock not trusted"
    newest = max(prs, key=lambda pr: pr["merged_at"])
    if "issue" in link and not re.search(rf"(?m)^Closes #{link['issue']}\s*$", newest["body"] or ""):
        return f"PR #{newest['number']} has no line 'Closes #{link['issue']}'"
    if exact and head != newest["head"]["sha"]:
        return f"HEAD {head[:12]} is not the merged head {newest['head']['sha'][:12]}"
    return None


def pull_requests(repo, branch):
    """Every pull request from the branch, all pages. NotReady unless the lookup is complete."""
    out = core.run(["gh", "api", "--paginate", "--slurp",
                    f"repos/{repo}/pulls?head={repo.split('/')[0]}:{branch}&state=all&per_page=100"])
    try:
        pages = json.loads(out)
    except ValueError:
        raise NotReady("pull request lookup incomplete: not JSON") from None
    if not (isinstance(pages, list) and all(isinstance(page, list) for page in pages)
            and all(isinstance(pr, dict) for page in pages for pr in page)):
        raise NotReady("pull request lookup incomplete: not a list of pages")
    return [pr for page in pages for pr in page]


def run_card_status(run_card):
    """The run card's board status, or None when unknown (a missing card is never `archived`)."""
    try:
        return events.status(run_card)
    except FAILURES:
        return None


def owner_free(run_card):
    """NotReady while anything still owns the run: an open decision request or an undelivered outbox event.
    Unreadable evidence counts as an owner. Terminal requests are the only ones archived, so only decisions/ is read."""
    try:
        if release.owns(run_card):
            raise NotReady("its release is not settled")
        for path in sorted(decisions.root().glob("*.json")):
            req = json.loads(path.read_text())
            if req.get("kind") == "design" and req.get("status") == "open":
                continue  # advisory: nothing waits on an untapped design review (stale_requests ends it)
            if req.get("run_card") == run_card and req.get("status") in decisions.OPEN:
                raise NotReady(f"decision request {req.get('id') or path.stem} is {req.get('status')}")
        if runs.owned(run_card):
            raise NotReady("an outbox event is not delivered yet")
    except (OSError, ValueError, AttributeError) as error:
        trace(error)
        raise NotReady(f"run ownership unknown: {error}") from None


def coding(link, wt, now, clone, run_card=None, multiplexer=None):
    """(fingerprint, warning, gate, copies, retire, keep) of a quiet tracked worktree. warning is (reason, signature),
    or (reason, signature, "stranded"), when the human must decide; gate says why the pull requests do not allow
    removal yet; copies are the scaffolding files to delete before removal; retire is the closed issue's
    (reason, comment) when the run should be retired first; keep: preserve() it, then remove it with --force."""
    multiplexer = multiplexer or multiplexers.get("herdr")
    path, workspace = wt["path"], wt.get("open_workspace_id")
    if not workspace or (link["worktree"], link["workspace"], link["branch"]) != (path, workspace, wt.get("branch")):
        raise NotReady(f"record names {link['branch']} {link['worktree']} {link['workspace']}; "
                       f"{multiplexer.NAME} has {wt.get('branch')} {path} {workspace}")
    repo, branch = link["repo"], link["branch"]
    head = git(path, "rev-parse", "HEAD").strip()
    status = git(path, "status", "--porcelain", "--untracked-files=all")
    prs = pull_requests(repo, branch)
    copies, rest = scaffolding(path, clone, status)
    problems = []
    if rest:
        names = ", ".join(line[3:] for line in rest[:5]) + (", ..." if len(rest) > 5 else "")
        problems.append(f"{len(rest)} uncommitted or untracked files: {names}")
    # A squash merge leaves a PR head on no remote ref once its branch is pruned, so a PR head counts as pushed.
    if (head not in {pr["head"]["sha"] for pr in prs}
            and git(path, "rev-list", "--count", "HEAD", "--not", "--remotes").strip() != "0"):
        problems.append(f"local commits not pushed (HEAD {head[:12]})")
    hard = unpreservable(path, rest)
    if hard:
        problems.append(hard)
    seen = multiplexer.quiet(workspace)
    # An open pull request is work still under way: its own run pages for it.
    under_way = any(pr.get("state") == "open" for pr in prs)
    warning = ("; ".join(problems), digest([link, head, status])) if problems and not under_way else None
    prs_seen = [[pr["number"], pr["merged_at"], pr["head"]["sha"]] for pr in prs]
    gate, retire, standing = merged_gate(link, prs, head, now), None, None
    if gate and run_card and not under_way:
        standing = run_card_status(run_card)
        if standing == "archived":
            owner_free(run_card)
            gate = None
        elif standing is not None and "issue" in link:
            retire, notice = closure(link, prs, run_card)
            if notice and not warning:
                warning = (notice, digest([link, "closed-unmerged", prs_seen]), "stranded")
            if retire:
                owner_free(run_card)
        elif standing is None:
            gate = f"{gate}; run card {run_card} status unknown"
    # Finished work kept only by what preserve() keeps: preserved, then removed.
    finished = not under_way and (standing == "archived" or merged_gate(link, prs, head, now, exact=False) is None)
    keep = bool(finished and not hard and not retire and (problems or gate))
    if keep:
        if run_card:
            owner_free(run_card)
        warning = gate = None
    return (fingerprint(link=link, head=head, status=status, copies=copies, prs=prs_seen, seen=seen, standing=standing),
            warning, gate, copies, retire, keep)


def closure(link, prs, run_card):
    """(retire, notice) for a run with no open pull request whose run card is not archived. retire is (reason,
    comment) when its issue was closed as not planned or a duplicate; notice when every pull request closed
    unmerged and the issue did not close that way. Unreadable issue: neither."""
    try:
        issue = json.loads(core.run(["gh", "api", f"repos/{link['repo']}/issues/{link['issue']}"]))
        state, reason = issue["state"], issue.get("state_reason")
    except FAILURES:
        return None, None
    closed = [pr for pr in prs if not pr.get("merged_at")]
    listed = ", ".join(f"#{pr['number']}" for pr in closed)
    if state == "closed" and reason in ("not_planned", "duplicate"):
        prs_line = f"PR {listed} closed unmerged" if closed else "no pull request"
        return (reason, f"retired {run_card}: {link['repo']}#{link['issue']} closed ({reason}); {prs_line}; "
                        f"no open PR; branch kept"), None
    if prs and len(closed) == len(prs):
        return None, f"PR {listed} closed unmerged"
    return None, None


def analysis(rec):
    """(fingerprint, None, None) of a quiet analysis workspace that is still the recorded one."""
    multiplexer = multiplexers.of(rec)
    multiplexer.analysis_check(rec)
    return fingerprint(record=rec, seen=multiplexer.quiet(rec["workspace"])), None, None


def warning_key(signature):
    return f"muster-cleanup:{signature}"


def escalate(link, reason, signature, made, run_card=None, stranded=False, overdue=False):
    """Open (or find) this state's warning card, subscribed notify+wake and blocked once. Its id, which `made` also gets
    before the card is subscribed. `stranded`: the run's pull requests all closed unmerged, so the question is whether
    to retire it, not what to do with work. `overdue`: the run's work resolved a day ago and `reason` still keeps its
    worktree. A resolved run's card goes to the main chat: its topic stays closed."""
    where = (f"workspace {link.get('workspace')} | {link.get('repo')} {link.get('branch')} | "
             f"worktree {link.get('worktree')}")
    name = str(link.get("repo")).split("/")[-1]
    if overdue:
        body = (f"Cleanup overdue. {where}\nThe work on run card {run_card} resolved over a day ago; its worktree is "
                f"still kept: {reason}.\nRecommended: clear that blocker and cleanup removes the worktree by itself; or, once "
                f"nothing in it is needed, remove it by hand. Archive this card to keep it: this blocker does not ping "
                f"again.")
        title, block = f"Work finished · workspace kept in {name}", (
            f"The work resolved over a day ago, but cleanup kept its workspace: {reason}.\n"
            f"- Clear that blocker: cleanup then removes the workspace by itself. The branch is kept.\n"
            f"- Remove the workspace by hand, once nothing in it is needed.\n{KEEP}\n"
            f"Herdr workspace: {link.get('workspace')}.")
    elif stranded:
        body = (f"Cleanup notice. {where}\n{reason}.\nDecision for the human: archive run card {run_card} to retire "
                f"this workspace (cleanup then removes it; the branch stays), or keep it.")
        title, block = f"Workspace kept · pull request closed in {name}", (
            f"{reason}.\n- Retire the run: archive its run card {run_card}. That ends its open prompts, deletes its "
            f"Telegram topic (on Slack, marks its thread archived), and lets cleanup remove the workspace. The branch "
            f"is kept.\n{KEEP}\nHerdr workspace: {link['workspace']}.")
    else:
        body = (f"Cleanup warning. {where}\nNot removed: {reason}.\nDecision for the human: push or commit the "
                f"work, discard it, or keep the workspace? Cleanup waits until the checkout is clean and pushed.")
        if "cannot preserve" in reason:
            choices = ("- Resolve that in the workspace: once the work is finished (its pull request merged, or its "
                       "run card archived), cleanup backs up what is left and removes the workspace. The branch is "
                       "kept.")
        else:
            choices = ("- Commit and push it, and open a pull request: the work carries on. Nothing is removed.\n"
                       + (f"- Archive its run card {run_card}: cleanup then backs up the unsaved work (its "
                          f"manifest.json holds the restore command) and removes the workspace. The branch is kept."
                          if run_card else "- Discard it in the workspace."))
        title, block = f"Workspace kept · unsaved work in {name}", (
            f"Cleanup kept this workspace: {reason}. No pull request from its branch is open.\n{choices}\n{KEEP}\n"
            f"Herdr workspace: {link['workspace']}.")
    return cards.post(cards.ASK, run_card, warning_key(signature), title, f"{body}\n{ASK_LINE}\n{core.PROVENANCE}",
                      block, made=made)[0]


def begin(warned, key, entry):
    """Save the warning before its card is posted, so a crash cannot lose `sig`, which makes the key that finds the card.
    It cannot be worked out again once the worktree is gone. The quiet clocks in the file stay as they are."""
    warned[key] = {**entry, "unsent": True}
    try:
        old = json.loads(state_path().read_text())
    except (OSError, ValueError):
        old = {}
    core.save_json(state_path(), {**(old if isinstance(old, dict) else {}), "warned": warned})


def unsent(warned, key, entry):
    """escalate's `made`: the warning is kept before anyone is subscribed, so a card whose subscription failed is still
    archived when its state changes (forget). `unsent` until escalate returns: the next pass tries the same card."""
    return lambda card: warned.update({key: {**entry, "card": card, "unsent": True}})


def sent(warned, key, signature):
    """Whether the human already has this exact warning."""
    held = warned.get(key, {})
    return held.get("sig") == signature and not held.get("unsent")


def step(target, state, dry):
    """One target, one run. Records its fingerprint only while every check passes. True on a failed command."""
    name, key, check = target["name"], target["key"], target["check"]
    old, new, warned = state
    now = clock()
    try:
        fingerprint, warning, gate = check(now)
    except NotReady as why:
        (logged if key in old else say)(f"{name}: kept, {why}" + ("; quiet clock dropped" if key in old else ""))
        return overdue(target, str(why), warned, dry)
    except FAILURES as error:
        (logged if key in old else say)(f"{name}: kept, check failed: {error}"
                                        + ("; quiet clock dropped" if key in old else ""))
        trace(error)
        return True
    held = warned.get(key, {})
    if held and (warning[1] != held["sig"] if warning else not (gate and held.get("overdue"))) and not dry:
        forget(name, key, warned)  # an overdue card stays while its gate still keeps the worktree
    was = old.get(key) if isinstance(old.get(key), dict) else {}
    since, last = was.get("since"), was.get("seen")
    watched = (was.get("fingerprint") == fingerprint
               and all(isinstance(t, (int, float)) for t in (since, last))
               and since <= last <= now <= last + MAX_GAP)
    evidence = getattr(fingerprint, "evidence", None)
    if not watched:
        new[key] = {"fingerprint": fingerprint, "since": now, "seen": now, "evidence": evidence}
        if not was:
            say(f"{name}: kept, quiet clock starts now")
        elif was.get("fingerprint") != fingerprint and evidence:
            logged(f"{name}: kept, quiet clock restarts: {moved(was.get('evidence'), evidence)}")
        else:
            logged(f"{name}: kept, quiet clock restarts: last seen {since=} {last=}, now {now}")
        return False
    new[key] = {"fingerprint": fingerprint, "since": since, "seen": now, "evidence": evidence}
    if now - since < IDLE:
        say(f"{name}: kept, quiet {int(now - since) // 60} of {IDLE // 60} min")
        return False
    if warning:
        reason, signature, *kind = warning
        if sent(warned, key, signature):
            return False
        if dry:
            say(f"{name}: would warn the human: {reason}")
            return False
        try:
            begin(warned, key, {"sig": signature})
            card = escalate(target["link"], reason, signature, unsent(warned, key, {"sig": signature}),
                            run_card_of(target), stranded=bool(kind))
        except FAILURES as error:
            say(f"{name}: kept, {reason}; warning failed: {error}")
            trace(error)
            return True
        warned[key] = {"sig": signature, "card": card}
        say(f"{name}: kept, {reason}; human warned on card {card}")
        return False
    run_card = run_card_of(target)
    if target.get("retire"):
        reason, comment = target["retire"][0]
        if dry:
            say(f"{name}: would retire run card {run_card}: issue closed ({reason})")
            return False
        try:
            retire(run_card, reason, comment)
        except launcher.LaunchFailure:
            say(f"{name}: kept, a launch or recover holds the run")
            return False
        except FAILURES as error:
            say(f"{name}: retiring run card {run_card} failed: {error}")
            trace(error)
            return True
        say(f"{name}: run card {run_card} retired: issue closed ({reason}); removal waits for a quiet window")
        return False
    if gate:
        say(f"{name}: kept, {gate}")
        return overdue(target, gate, warned, dry)
    try:
        with run_card_lock(run_card) if run_card else contextlib.nullcontext():
            return remove(target, fingerprint, (now, since), new, dry)
    except launcher.LaunchFailure:
        say(f"{name}: kept, a launch or recover holds the run")
        return False


def end_warning(held):
    """Archive a saved warning's card, found by its key when its id was never saved. Its id."""
    return cards.drop(warning_key(held["sig"]), held.get("card"))


def forget(name, key, warned):
    """Archive the target's warning card: the state it warned about changed."""
    held = warned.pop(key)
    try:
        say(f"{name}: state changed; warning card {end_warning(held)} archived")
    except FAILURES as error:  # the card is only a notice: forget it rather than stall this target
        say(f"{name}: state changed; archiving warning card {held.get('card') or held['sig']} failed, archive it by "
            f"hand: {error}")
        trace(error)


def gone(path):
    """True only on proof that the folder was removed: the disk says it is not there, and the folder that held it is. An
    unmounted disk takes both away, and a folder that cannot be read proves nothing (os.path.lexists is False for each)."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return os.path.isdir(os.path.dirname(path))
    except OSError:
        return False
    return False


def forget_gone(warned, found):
    """Archive the warning card of each worktree that is gone from the disk: no target visits it any more, so `forget`
    never runs for it. A folder that is still there keeps its warning: a worktree list that failed names no target either.
    A failed archive keeps the entry, so the next pass tries again. True on a failure."""
    visited, failed = {target["key"] for target in found}, False
    for key in [k for k in warned if k not in visited and gone(k)]:
        try:
            card = end_warning(warned[key])
        except FAILURES as error:
            say(f"{key}: worktree gone; archiving its warning card failed, the next pass tries again: {error}")
            trace(error)
            failed = True
            continue
        del warned[key]
        say(f"{key}: worktree gone; warning card {card} archived")
    return failed


def resolved(run_card):
    """When the run's work resolved (conversation.json `resolved_at`), or None."""
    with contextlib.suppress(OSError, ValueError, AttributeError):
        return (conversation.load(run_card) or {}).get("resolved_at") if run_card else None
    return None


def overdue(target, why, warned, dry):
    """`why` keeps a resolved run's worktree: past OVERDUE, one warning card per blocker. True on a failed command."""
    name, key = target["name"], target["key"]
    # A worktree whose owner record no longer matches still names its run by path (never by a reusable workspace id)
    run_card = run_card_of(target) or next((r["run_card"] for r in conversation.every() if r.get("resolved_at")
                                        and (provenance(r["run_card"]) or {}).get("worktree") == key), None)
    at = resolved(run_card)
    if not at or clock() - at < OVERDUE:
        return False
    signature = digest([key, "overdue", why])
    if sent(warned, key, signature):
        return False
    if dry:
        say(f"{name}: would warn the human: worktree kept a day after its work resolved: {why}")
        return False
    if key in warned and warned[key]["sig"] != signature:  # the same one is unsent: escalate finds its card
        forget(name, key, warned)
    try:
        link = {**(provenance(run_card) or {}), **target.get("link", {})}
        begin(warned, key, {"sig": signature, "overdue": True})
        card = escalate(link, why, signature, unsent(warned, key, {"sig": signature, "overdue": True}), run_card,
                        overdue=True)
    except FAILURES as error:
        say(f"{name}: escalating the kept worktree failed: {error}")
        trace(error)
        return True
    warned[key] = {"sig": signature, "card": card, "overdue": True}
    say(f"{name}: kept a day after its work resolved; human warned on card {card}")
    return False


def remove(target, fingerprint, times, new, dry):
    """Read everything again, right before removing: any change since the check keeps the workspace. Runs under
    the run's launch lock, so no launch or recover starts in between."""
    name, key, check = target["name"], target["key"], target["check"]
    run_card = run_card_of(target)
    now, since = times
    held = new.pop(key)
    try:
        later = clock()
        if not now <= later <= now + MAX_GAP or check(later) != (fingerprint, None, None):
            say(f"{name}: kept, changed on the recheck")
            return False
    except NotReady as why:
        say(f"{name}: kept, recheck: {why}")
        return False
    except FAILURES as error:
        say(f"{name}: kept, recheck failed: {error}")
        trace(error)
        return True
    try:
        argv, what = target["remove"]()
    except NotReady as why:
        say(f"{name}: kept, {why}")
        return False
    except FAILURES as error:
        say(f"{name}: remove failed: {error}")
        trace(error)
        return True
    if dry:
        say(f"{name}: would {what}")
        new[key] = held
        return False
    try:
        if target.get("clear"):
            backup = target["clear"]()
            if backup:
                say(f"{name}: backed up to {backup}")
        core.run(argv)
        if target.get("record"):
            target["record"].unlink(missing_ok=True)
    except NotReady as why:
        say(f"{name}: kept, {why}")
        return False
    except FAILURES as error:
        say(f"{name}: {what} failed: {error}")
        trace(error)
        if run_card:
            states.failed(run_card, "worktree remove", error,
                          f"fix what git says, or remove {name} by hand; muster tries again each quiet window", tries=1,
                          path=key)
        return True
    say(f"{name}: did {what}; branch kept")
    if run_card:
        states.worked(run_card, "worktree remove")
    if run_card:  # the run is finished: the gateway closes its topic, keeping its history
        try:
            conversation.finish(run_card)
        except OSError as error:
            say(f"{name}: closing the run's topic failed: {error}")
    return False


def card_of(link):
    card = link.get("card")
    return card.get("card") if isinstance(card, dict) else None


def run_card_of(target):
    """The run's run card: a run record's directory, or an issue worktree's card file (link["card"])."""
    return target.get("run_card") or card_of(target.get("link", {}))


def run_card_lock(run_card):
    """The lock a launch or recover of this run holds: the ad-hoc run's directory, else the intake record's.
    A no-op when the run has neither (nothing could be launching it)."""
    for directory in (runs.run_dir(run_card), core.intake_dir() / run_card):
        if directory.is_dir() and (directory != runs.run_dir(run_card) or (directory / "run.json").is_file()):
            return launcher.launch_lock(directory)
    return contextlib.nullcontext()


def retire(run_card, reason, comment):
    with run_card_lock(run_card):
        retired(run_card, reason, comment)


def retired(run_card, reason, comment):
    """Record the run as retired, say so once on its run card, archive it. Each part reads state first, so a
    failure is finished by the next run. The caller holds the run's launch lock."""
    mark_retired(run_card, reason)
    shown = json.loads(core.kanban("show", run_card, "--json")).get("comments", [])
    if not any((c.get("body") or "").startswith(f"retired {run_card}:") for c in shown):
        core.kanban("comment", run_card, comment)
    pi.forget(runs.run_dir(run_card))  # every pi or omp session's credential goes; the run directory stays
    if states.move(run_card, "gone", {"status": "archived"}, ["set_card"]) is False:  # any > gone; no stored state: set_card alone
        raise core.CommandError(f"run {run_card}: the archive is not finished; the next pass tries again")
    mark_retired(run_card, reason, archived=True)


def mark_retired(run_card, reason, *, archived=False):
    """Keep retirement in the existing owner records; only a completed archive permits skipping the run card.
    Old intake markers predate that flag and may represent an interrupted retirement. Caller holds the launch lock."""
    for record in (runs.run_dir(run_card) / "run.json", core.intake_dir() / run_card / "launch.json"):
        if record.is_file():
            rec = json.loads(record.read_text())
            if record.name == "launch.json" and not isinstance(rec.get("launch"), dict):
                continue
            if not rec.get("retired"):
                rec["retired"] = {"reason": reason, "at": int(clock())}
            if archived:
                rec["retired"]["archived"] = True
            if record.name == "run.json":
                runs.patch(run_card, retired=rec["retired"])
            else:
                core.save_json(record, rec)


def retirement_complete(run_card):
    for record in (runs.run_dir(run_card) / "run.json", core.intake_dir() / run_card / "launch.json"):
        if record.is_file():
            marker = json.loads(record.read_text()).get("retired")
            if isinstance(marker, dict) and marker.get("archived") is True:
                return True
    return False


def provenance(run_card):
    """Where a run lived, from its records outside the worktree: {repo, clone, branch, worktree}, or None when
    no record says a worktree was made (an ad-hoc run's run.json, else the intake launch record)."""
    try:
        rec = runs.load(run_card)
        found = {k: rec.get(k) for k in ("repo", "clone", "branch", "worktree")}
        made = rec.get("workspace")
    except FileNotFoundError:
        try:
            rec = json.loads((core.intake_dir() / run_card / "launch.json").read_text())
        except FileNotFoundError:
            return None
        launch = rec.get("launch") if isinstance(rec.get("launch"), dict) else {}
        found = {"repo": rec.get("repo"), "clone": launch.get("clone"), "branch": launch.get("branch"),
                 "worktree": launch.get("path")}
        made = launch.get("workspace")
    return found if made and all(isinstance(v, str) and v for v in found.values()) else None


def vanished(run_card, link):
    """NotReady unless the run is finished and nothing of it is left to clean: its run card reads done, its worktree
    is gone from herdr's listing and from disk (judged by path, never by a workspace id herdr may reuse), no pull
    request from its branch is open, and nothing still owns it."""
    standing = run_card_status(run_card)
    if not runs.ended(run_card, standing):
        raise NotReady(f"run card {run_card} is not done")
    if any(w.get("path") == link["worktree"] for w in listed(link["clone"], multiplexers.configured())) or os.path.lexists(link["worktree"]):
        raise NotReady(f"worktree {link['worktree']} still exists")
    if any(pr.get("state") == "open" for pr in pull_requests(link["repo"], link["branch"])):
        raise NotReady(f"a pull request from {link['branch']} is open")
    owner_free(run_card)
    # a done card the release pass has not enrolled yet; it never enrolls a stopped or finished-skipped run (#395), but
    # does one muster's Merge tap merged whose card stayed blocked (#378)
    if (standing == "done" or release.tapped(run_card)) and release.awaited(run_card, link["repo"]):
        raise NotReady("its release is not settled")


def ours_file(file):
    """True when this record is a Full access run's."""
    try:
        return track.is_ours(json.loads(file.read_text()))
    except (OSError, ValueError, AttributeError):
        return False


def settle(dry):
    """Retire every finished run whose worktree is already gone, whoever removed it (issue #33), with a chat
    topic (open or closed) or with no conversation reference at all; a topic in fallback or deleted is left alone:
    targets() finds runs only through worktrees that still exist, and the gateway deletes a topic only once its run card reads
    archived. The check runs again under the run's launch lock, right before the retirement. True on a failure."""
    failed = False
    refs = {ref["run_card"]: ref for ref in conversation.every()}
    recorded = {f.parent.name for f in [*runs.runs_dir().glob("*/run.json"), *core.intake_dir().glob("*/launch.json")]
                if not ours_file(f)}  # track.end retires a Full access run
    for run_card in sorted(refs.keys() | recorded):  # a run with no chat channel has no reference, and is retired all the same
        ref = refs.get(run_card, {"state": "open"})
        try:
            if ref.get("state") not in ("open", "closed") or retirement_complete(run_card):
                continue
            standing = run_card_status(run_card)
            if standing == "archived" and not dry:
                with run_card_lock(run_card):
                    if run_card_status(run_card) == "archived":
                        mark_retired(run_card, "run card archived", archived=True)
            if not runs.ended(run_card, standing):
                continue  # no topic left to retire, or not finished: nothing to say every five minutes
            link = provenance(run_card)
            if link is None:
                if run_card in refs:  # a run with no conversation reference continues silently, not a line every five minutes
                    say(f"{run_card}: kept, no record names its worktree")
                continue
            if os.path.lexists(link["worktree"]):
                continue  # still checked out: targets() owns it
            vanished(run_card, link)
            comment = f"retired {run_card}: worktree {link['worktree']} already gone; no open PR; branch kept"
            if dry:
                say(f"{run_card}: would retire run card {run_card}: worktree {link['worktree']} already gone")
                continue
            with run_card_lock(run_card):
                vanished(run_card, link)
                retired(run_card, "worktree gone", comment)
            say(f"{run_card}: run card retired: worktree {link['worktree']} already gone")
        except NotReady as why:
            say(f"{run_card}: kept, {why}")
        except launcher.LaunchFailure:
            say(f"{run_card}: kept, a launch or recover holds the run")
        except FAILURES as error:
            say(f"{run_card}: kept, check failed: {error}")
            trace(error)
            failed = True
    return failed


def resolve(dry):
    """Resolve every run whose work is done: its run card reads done and the newest pull request from its branch
    merged, none open. Nothing about its worktree holds this. The merge's activation handoff comes first (also for a
    merge made outside the Merge button), then its open build, feedback and design requests end, so no saved
    approval outlives the work. A run with a conversation reference gets `resolved_at` and its topic closes. A run
    with none (topics off, always so in standalone: issue #501) gets the `resolved` activity record
    (progress.mark_resolved), which progress.state and states.read read the same way; its newest pull request must be
    the one its own `review` record names, so a reused branch name never hands it an older run's merge. True on a
    failure."""
    failed = False
    refs = {ref["run_card"]: ref for ref in conversation.every()}
    recorded = {f.parent.name for f in [*runs.runs_dir().glob("*/run.json"), *core.intake_dir().glob("*/launch.json")]
                if not ours_file(f)}  # as settle(): track.end ends a Full access run
    for run_card in sorted(refs.keys() | recorded):
        ref = refs.get(run_card)
        try:
            if ref is None:
                if progress.resolved_at(run_card) or retirement_complete(run_card):
                    continue  # recorded already, or retired: nothing left to resolve
            elif ref.get("resolved_at"):
                if ref.get("state") == "open" and not ref.get("resumed") and not dry:
                    conversation.finish(run_card)  # reopened for a late request, or remade: closed again
                    say(f"{run_card}: work resolved earlier; its topic closes again")
                continue
            elif ref.get("state") not in ("open", "closing", "closed", "fallback"):
                continue
            if run_card_status(run_card) != "done":
                continue  # running, archived (the gateway retires it) or unknown
            verified = progress.reviewed_pr(run_card) if ref is None else None
            if ref is None and verified is None:
                continue  # no pull request this run verified: nothing of its own can have merged, no GitHub call
            link = provenance(run_card)
            if link is None:
                if ref is None and dry:  # a wet pass runs every five minutes: it stays silent, as settle() does
                    say(f"{run_card}: would not resolve: no record names its workspace, so cleanup cannot find its "
                        f"pull request")
                continue
            prs = pull_requests(link["repo"], link["branch"])
            newest = max(prs, key=lambda pr: pr["number"]) if prs else None
            if not newest or not newest.get("merged_at") or any(pr.get("state") == "open" for pr in prs):
                continue  # in review, or closed unmerged: the human's call
            if ref is None and newest["number"] != verified:
                if dry:  # a reused branch name: the merge is another run's
                    say(f"{run_card}: would not resolve: PR #{newest['number']} is not the pull request this run "
                        f"verified")
                continue
            if dry:
                say(f"{run_card}: would resolve: PR #{newest['number']} merged; "
                    + ("would close its topic" if ref is not None else "would record it (no topic)"))
                continue
            try:  # before its requests end: a merge outside the Merge button gets the same handoff, read from them
                kind = decisions.handoff(run_card, link["repo"], newest["number"], newest["head"]["sha"])
            except Exception as error:  # noqa: BLE001 - unresolved, retried next pass
                say(f"{run_card}: not resolved yet, activation handoff failed: {error}")
                trace(error)
                failed = True
                continue
            for req in decisions.for_run_card(run_card):
                if req["kind"] in ("build", "feedback", "design") and req["status"] == "open":
                    decisions.transition(req["id"], ("open",), "stale",
                                         outcome=f"The work is resolved: PR #{newest['number']} merged")
            cards.end_reviews(run_card)  # a run with no stored state makes no move to merged, which ends them
            if release.owns(run_card) or release.awaited(run_card, link["repo"]):
                say(f"{run_card}: PR #{newest['number']} merged; "
                    + ("its topic stays open until its release is settled" if ref is not None
                       else "recorded once its release is settled"))
                continue
            if ref is None:
                progress.mark_resolved(run_card, clock())
                say(f"{run_card}: work resolved, PR #{newest['number']} merged; activation {kind}; no topic to close, "
                    f"its worktree is cleaned up separately")
                continue
            conversation.update(run_card, resolved_at=clock())
            conversation.finish(run_card)
            say(f"{run_card}: work resolved, PR #{newest['number']} merged; activation {kind}; its topic closes, its "
                f"worktree is cleaned up separately")
        except NotReady as why:
            say(f"{run_card}: not resolved yet, {why}")
        except FAILURES as error:
            say(f"{run_card}: resolve check failed: {error}")
            trace(error)
            failed = True
    return failed


def coding_target(name, repo, clone, path, link=None, record=None, run_card=None, *, multiplexer):
    """A worktree whose link is known up front (run, coding) or read from its card each check (intake)."""
    held, copies, retire, keep = dict(link or {}), [], [], [False]

    def check(now):
        wt = find(clone, path, multiplexer)
        if wt.get("unlisted"):  # git's facts are unknown: never back it up or end its terminals on a guess
            raise NotReady(f"git does not list {path} as a worktree of {clone}, so cleanup cannot ask git about it")
        reason = wt.get("locked")
        if reason is not None:  # git refuses to remove it: never back it up or end its terminals first
            raise NotReady(f"git has the worktree locked{f' ({reason})' if reason else ''}; "
                           f"run `git worktree unlock` on it to let cleanup remove it")
        if link is None:
            held.clear()
            held.update(intake_link(repo, wt, multiplexer))
        fingerprint, warning, gate, copies[:], why, keep[0] = coding(held, wt, now, clone, run_card or card_of(held),
                                                                     multiplexer=multiplexer)
        retire[:] = [why] if why else []
        if gate is None and warning is None and not why and not keep[0]:
            refused = submodules(path)
            if refused:  # git would refuse the removal only after remove() deleted copies and ended terminals
                raise NotReady(f"git removes the checkout only with --force: {refused}; cleanup forces only a "
                               f"checkout it has backed up")
        return fingerprint, warning, gate

    def remove():
        if keep[0]:  # preserve() checked the checkout against its backup last
            return (multiplexer.remove_argv(held["workspace"], path, True),
                    f"remove worktree {path} and workspace {held['workspace']}, after preserving it")
        also = f", after deleting {len(copies)} agent scaffolding copies" if copies else ""
        return (multiplexer.remove_argv(held["workspace"], path, False),
                f"remove worktree {path} and workspace {held['workspace']}{also}")
    return {"name": name, "key": path, "link": held, "check": check, "remove": remove, "record": record,
            "run_card": run_card, "retire": retire,
            "clear": lambda: preserve(held) if keep[0] else copies and clear(held, clone, list(copies))}


def targets(dry=False):
    """Every workspace with an owner record, and whether a listing failed."""
    found, failed, paths, lists = [], False, set(), {}

    def worktrees(label, clone, multiplexer):
        """The multiplexer's worktrees of a clone, listed once per run; None when the listing failed."""
        key = (str(clone), multiplexer.NAME)
        if key not in lists:
            try:
                lists[key] = listed(clone, multiplexer)
            except FAILURES as error:
                say(f"{label}: worktree list failed: {error}")
                trace(error)
                lists[key] = None
        return lists[key]

    prefix = config.settings["branch_prefix"]
    discover = multiplexers.configured()
    for repo, (clone, _, _) in config.repos().items():
        if worktrees(repo, clone, discover) is None:
            failed = True
            continue
        for wt in worktrees(repo, clone, discover):
            branch = wt.get("branch") or ""
            if not branch.startswith(prefix):
                continue
            if not wt.get("path"):  # a malformed herdr entry: name it, keep going
                say(f"{repo}: {wt.get('path')}: kept, herdr lists no path")
                failed = True
                continue
            if (wt.get("locked") is not None or wt.get("unlisted")) and not os.path.isdir(wt["path"]):
                # Its folder is gone and git keeps it (locked) or does not list it, so no git command runs in it.
                # Its check says why it is kept, and tells the human when overdue: no pass fails on it (#255).
                paths.add(wt["path"])
                found.append(coding_target(f"{repo}#{branch[len(prefix):]}", repo, clone, wt["path"],
                                           multiplexer=discover))
                continue
            try:
                card_file = Path(git(wt["path"], "rev-parse", "--absolute-git-dir").strip(), core.CARD_FILE)
                if not card_file.is_file():
                    continue  # the user's own branch, or a run's: not an issue worktree
            except FAILURES as error:
                say(f"{repo}: {wt['path']}: kept, check failed: {error}")
                trace(error)
                failed = True
                continue
            paths.add(wt["path"])  # claimed even when its card is unreadable: no record may take it over
            try:
                multiplexer = multiplexers.of(json.loads(card_file.read_text()))
            except config.ConfigError as error:
                say(f"{repo}: {wt['path']}: kept, {error}")
                failed = True
                continue
            except FAILURES:
                multiplexer = multiplexers.get("herdr")  # its check reads the card again and raises
            found.append(coding_target(f"{repo}#{branch[len(prefix):]}", repo, clone, wt["path"], multiplexer=multiplexer))
    # Newest first: a branch reused after its old card was archived is claimed by its current run.
    records = sorted(runs.runs_dir().glob("*/run.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for record in records + sorted(owned_dir().glob("*.json")):
        try:
            rec = json.loads(record.read_text())
            owned = record.parent == owned_dir()
            if track.is_ours(rec):  # a Full access run's worktree and branch are the human's: never cleaned
                continue
            if owned and rec.get("kind") == "analysis":
                if multiplexers.of(rec).analysis_gone(rec):
                    if not dry:
                        record.unlink()
                    say(f"{record.name}: workspace {rec['workspace']} is gone; record dropped")
                    continue
                found.append({
                    "name": f"{rec['workspace']} {rec['label']}", "key": f"{rec['workspace']}:{rec['terminal']}",
                    "check": lambda now, rec=rec: analysis(rec), "record": record,
                    "remove": lambda rec=rec: (multiplexers.of(rec).close_argv(rec),
                                               f"close workspace {rec['workspace']} ({rec['label']})")})
            elif (not owned or rec.get("kind") == "coding") and rec.get("worktree") and rec.get("workspace"):
                multiplexer = multiplexers.of(rec)
                listing = worktrees(rec["repo"], rec["clone"], multiplexer)
                if listing is None:
                    failed = True
                    continue
                # Removed already (most finished runs), or seen under another record: nothing to do.
                if rec["worktree"] in paths or not any(w.get("path") == rec["worktree"] for w in listing):
                    continue
                paths.add(rec["worktree"])
                link = {k: rec[k] for k in ("repo", "branch", "base", "worktree", "workspace")}
                found.append(coding_target(f"{rec['repo']} {rec['branch']}", rec["repo"], rec["clone"],
                                           rec["worktree"], link, record if owned else None,
                                           None if owned else record.parent.name, multiplexer=multiplexer))
        except (*FAILURES, config.ConfigError) as error:
            say(f"{record}: kept, unreadable: {error}")
            trace(error)
            failed = True
    return found, failed


def clear_gone():
    """A worktree removed by hand is no target any more: its run's "worktree remove" row would stay for ever. It goes
    when the folder it names is gone from the disk."""
    for folder in runs.runs_dir().glob("*"):
        if not folder.is_dir():
            continue
        try:  # read with no lock first: most folders hold no such row, and the lock would make a launch.lock in each
            path = ((states.record(folder.name).get("tries") or {}).get("worktree remove") or {}).get("path")
            if path and not os.path.exists(path):
                states.worked(folder.name, "worktree remove")  # drops its count too
        except FAILURES as error:
            say(f"{folder.name}: row not cleared: {error}")


def end_left_reviews(dry):
    """End the review cards of every run whose run card is archived, however it was: a run with no stored state that the
    human archived makes no move to gone, and runs archived before that move ended review cards left theirs (#434).
    True on a failure."""
    from . import status  # lazy: scaffolding() and coding() have a local of this name

    try:
        live = status.cards(comments=False)
    except (*FAILURES, sqlite3.Error) as error:
        say(f"review cards: the board could not be read: {error}")
        return True
    failed, known = False, {c["id"] for c in live}
    for run_card in sorted({found[0] for c in live if (found := cards.review_key(c.get("key")))} - known):
        if run_card_status(run_card) != "archived":
            continue  # unknown to the board: never taken for archived
        if dry:
            say(f"{run_card}: would end its review cards: its run card is archived")
            continue
        try:
            cards.end_reviews(run_card)
            say(f"{run_card}: its review cards ended: its run card is archived")
        except FAILURES as error:
            say(f"{run_card}: its review cards are not ended: {error}")
            failed = True
    return failed


def run_once(dry):
    try:
        old = json.loads(state_path().read_text())
    except FileNotFoundError:
        old = {}
    except (OSError, ValueError):
        say(f"{state_path()} unreadable: every quiet clock starts over")
        old = {}
    if not isinstance(old, dict):
        old = {}
    quiet_old = old.get("quiet") if isinstance(old.get("quiet"), dict) else {}
    warned = old.get("warned") if isinstance(old.get("warned"), dict) else {}
    # Only targets seen this run carry a quiet record forward: a removed one drops out by itself.
    new = {}
    failed = resolve(dry)  # first: a resolved run's stale requests no longer hold its removal
    found, listing_failed = targets(dry)
    failed = failed or listing_failed
    for target in found:
        try:
            if step(target, (quiet_old, new, warned), dry):
                failed = True
        except FAILURES as error:
            say(f"{target['name']}: kept, {error}")
            trace(error)
            failed = True
    if not dry:
        clear_gone()
        failed = forget_gone(warned, found) or failed
    failed = settle(dry) or failed
    failed = end_left_reviews(dry) or failed  # last: after the runs this pass archived
    try:
        state_path().parent.mkdir(parents=True, exist_ok=True)
        tmp = state_path().with_suffix(".tmp")
        tmp.write_text(json.dumps({"quiet": new, "warned": warned}))
        os.replace(tmp, state_path())
    except OSError as error:  # the old file stays; the next run judges from it or starts over
        say(f"state not saved: {error}")
        failed = True
    return 1 if failed else 0


def open_one(cwd, label):
    """An analysis workspace: open it and record its owner, so cleanup may close it later."""
    cwd = str(Path(cwd).expanduser().resolve())
    multiplexer = multiplexers.configured()
    made = multiplexer.open_workspace(cwd, label)
    rec = {"kind": "analysis", "multiplexer": multiplexer.NAME, "workspace": made["workspace"], "label": label, "cwd": cwd,
           "terminal": made["terminal"], "pane": made["pane"], "created": int(clock())}
    owned_dir().mkdir(parents=True, exist_ok=True)
    tmp = owned_dir() / f".{rec['terminal']}.tmp"
    tmp.write_text(json.dumps(rec))
    os.replace(tmp, owned_dir() / f"{rec['terminal']}.json")
    print(json.dumps(rec))
    return rec


def cleanup(args):
    core.prepare_env()
    config.require()
    lock_path().parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path(), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        return run_once(args.dry_run)


def open_workspace(args):
    core.prepare_env()
    config.require()
    try:
        open_one(args.cwd, args.label)
    except FAILURES as error:
        print(f"open failed: {error}", file=sys.stderr)
        return 1
    return 0
