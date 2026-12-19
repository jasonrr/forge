"""orca: muster's runs in Orca: a checkout, a terminal titled with the agent's name, Claude typed into it.

Every shape here was checked live on 2026-11-12 (docs/plans/2026-11-12-orca-host.md, "Live check"), and the live
test passed again on 2026-12-02 (CLI and app 1.4.287). A CLI newer than the running app made `orca worktree rm` hang
(1.4.272 against 1.4.259): compare `orca --version` with `orca status --json` first. Orca's terminal handles go stale
when Orca restarts, and its rows come back orphaned (no title, no agent, recordedPaneKey = the old
tab:leaf), so muster's pane is its own durable key, "orca:<worktree id>#<title>#<tab id>:<leaf id>", resolved on
every call. An orphaned match is unknown, never gone. Orca's agent detection rides on its wrapper around `claude`
in its shells (a shim first on the shell's PATH), so Claude is typed into a shell; a role run's `env -i` line keeps
that PATH (multiplexers.clean_env).
"""

import hashlib
import json
import os
import secrets
import shlex
import time
from pathlib import Path

from .. import config, core
from . import (
    INTERPRETERS,
    QUIET,
    READY,
    SHELLS,
    Blocked,
    NotReady,
    Refused,
    Unknown,
    clean_env,
    git_worktrees,
    helper,
    processes,
    program,
    runs,
    under,
    wrapped,
)

NAME = "orca"
ROOT = "~/orca/workspaces"  # Orca's default workspace directory: <ROOT>/<clone dir name>/<worktree name>
# Orca's agent states (live check) -> muster's. Anything else passes through prefixed: never ready, never delivered.
STATE = {"working": "working", "waiting": "blocked", "done": "done", "idle": "idle"}
TITLE_WAIT = 5    # s a new terminal takes to show its pane title (about 1 s observed)
START_WAIT = 120  # s Claude may take to be ready (herdr's start --timeout 120000)
FIND_WAIT = 60    # s Orca may take to find a checkout git made (about 16 s observed; no rescan command)
SUBMIT_WAIT = 30
clock, sleep = time.time, time.sleep  # tests replace both


def result(*args):
    return json.loads(core.run(["orca", *args, "--json"]))["result"]


def known_repo(clone):
    """Orca's id for a clone or folder, or None when Orca does not know it (nothing is added)."""
    try:
        return result("repo", "show", "--repo", f"path:{clone}")["repo"]["id"]
    except core.CommandError as error:
        if "repo_not_found" not in str(error):
            raise
    return None


def repo_id(clone):
    """Orca's id for a clone or folder, adding it to Orca the first time."""
    return known_repo(clone) or result("repo", "add", "--path", str(clone))["repo"]["id"]


def worktree_path(clone, branch):
    """Where Orca puts a worktree named after the branch; git's checkout for an existing branch goes there too."""
    return str(Path(ROOT).expanduser() / Path(clone).name / branch.replace("/", "-"))


def worktrees(clone):
    """Every git worktree of the clone, from git: Orca's own list leaves out checkouts it did not create. Read-only:
    a clone Orca does not know yet, or cannot be asked (not running), has no workspace open (open_workspace_id None),
    so cleanup of every multiplexer's worktrees still runs."""
    try:
        rid = known_repo(clone)
    except core.CommandError:
        rid = None
    return [{**wt, "open_workspace_id": f"{rid}::{wt['path']}" if rid else None} for wt in git_worktrees(clone)]


def create_worktree(clone, branch, base, path, label):
    """Orca's own create for a new branch. An existing branch gets git's checkout at the same place, since Orca
    renames a branch with commits of its own (muster/3 -> muster/3-2); open_tab makes such a checkout visible in
    Orca. label: unused (Orca names the worktree by its directory). Setup hooks are skipped: agents own
    dependency setup (#69)."""
    rid = repo_id(clone)
    try:
        core.run(["git", "-C", str(clone), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"])
    except core.CommandError:
        made = result("worktree", "create", "--repo", f"id:{rid}", "--name", Path(path).name, "--branch", branch,
                      "--base-branch", f"origin/{base}", "--setup", "skip", "--no-parent")["worktree"]
        return {"workspace": made["id"], "path": made["path"]}
    core.run(["git", "-C", str(clone), "worktree", "add", path, branch])
    return {"workspace": f"{rid}::{path}", "path": path}


def open_worktree(clone, path, label):
    """Orca needs no open: a checkout's workspace is its id (open_tab makes a git-made checkout visible)."""
    return f"{repo_id(clone)}::{path}"


def key(workspace, title, pane_key):
    return f"orca:{workspace}#{title}#{pane_key}"


def parse(pane):
    """(workspace, title, tab:leaf) of a pane key; the workspace may hold '#', the other two never do."""
    workspace, title, pane_key = pane.removeprefix("orca:").rsplit("#", 2)
    return workspace, title, pane_key


def terminals(workspace=None):
    """Orca's terminal rows, orphaned ones included."""
    listed = result("terminal", "list", "--limit", "10000", *(["--worktree", f"id:{workspace}"] if workspace else []))
    if listed.get("truncated"):
        raise Unknown("orca: terminal list is incomplete")
    return [t for t in listed["terminals"] if workspace is None or t.get("worktreeId") == workspace]


def agents(workspace):
    """tab:leaf -> Orca's agent row, for the workspace's agents that a window shows."""
    listed = result("worktree", "ps", "--limit", "10000")
    if listed.get("truncated"):
        raise Unknown("orca: agent list is incomplete")
    for w in listed["worktrees"]:
        if w.get("worktreeId") == workspace:
            return {a["paneKey"]: a for a in w.get("agents") or [] if a.get("paneKey")}
    raise Unknown(f"orca: workspace {workspace} missing from agent list")


def own(row):
    return f"{row['tabId']}:{row['leafId']}"


def shown(row):
    """The name a live terminal shows: its pane title, or, on `orca serve` (no pane titles, even with a window attached;
    live check 2026-11-13), the tab title `terminal create --title` set. A running agent repaints the tab title, so
    this only finds a terminal by name before its agent starts; the pane key (tab:leaf) is the identity."""
    return None if row.get("orphaned") else row.get("paneTitle") or row.get("title")


def re_registered(old, new, *, clone, branch, owner, pane=None):
    """Prove a repo ID changed while the linked checkout stayed registered."""
    if not (clone and branch and owner) or "::" not in old or "::" not in new:
        return False
    old_id, old_path = old.split("::", 1)
    new_id, path = new.split("::", 1)
    if os.path.realpath(old_path) != os.path.realpath(path):
        return False
    repos = result("repo", "list")["repos"]
    if any(repo["id"] == old_id for repo in repos):
        return False
    matches = [repo for repo in repos if repo["id"] == new_id]
    if len(matches) != 1:
        return False
    native_clone = matches[0]["path"]
    if os.path.realpath(clone) != os.path.realpath(native_clone):
        return False
    if sum(os.path.realpath(repo["path"]) == os.path.realpath(native_clone) for repo in repos) != 1:
        return False
    entries = [wt for wt in git_worktrees(native_clone)
               if wt["is_linked_worktree"] and os.path.realpath(wt["path"]) == os.path.realpath(path)
               and wt["prunable"] is None and wt["branch"] == branch]
    if len(entries) != 1:
        return False
    from .. import launcher

    _, marker = launcher.owner_of(path)
    if not marker or (marker.get("owner"), marker.get("branch")) != (owner, branch):
        return False
    if pane:
        candidates = terminals(new)
        if pane.startswith("orca:"):
            _, _, pane_key = parse(pane)
            candidates = [row for row in candidates if own(row) == pane_key or row.get("recordedPaneKey") == pane_key]
        else:
            candidates = [row for row in candidates if row["handle"] == pane]
        if len(candidates) != 1:
            return False
    return True


def recorded_owner(pane, path):
    """The run whose launch or pipeline session recorded this exact pane."""
    from .. import launcher, runs

    try:
        _, marker = launcher.owner_of(path)
        owner = (marker or {}).get("owner")
        if not isinstance(owner, str) or not owner.startswith("t_") or Path(owner).name != owner:
            return None
        run = runs.load(owner)
        if run["card"] != owner:
            return None
        state = run.get("pipeline_state") or {}
        records = [run.get("launch"), *state.get("sessions", []), state.get("orchestrator")]
        for rec in records:
            if (rec and rec.get("pane") == pane and rec.get("multiplexer") == NAME
                    and (rec["owner"], rec["clone"], rec["branch"]) == (owner, run["clone"], run["branch"])
                    and os.path.realpath(rec["path"]) == os.path.realpath(path)):
                return {"clone": rec["clone"], "branch": rec["branch"], "owner": owner}
    except (core.CommandError, OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def find(pane):
    """Orca's terminal row for a pane key (orphaned or not) or a terminal handle (a Full access session's address), or None."""
    if not pane.startswith("orca:"):
        listed = terminals()
        rows = [t for t in listed if t.get("handle") == pane]
        if not rows and any(t.get("orphaned") for t in listed):
            raise Unknown("orca: a detached terminal may have replaced the old handle")
        return rows[0] if rows else None
    workspace, title, pane_key = parse(pane)
    rows = [t for t in terminals(workspace) if own(t) == pane_key or t.get("recordedPaneKey") == pane_key]
    if not rows and "::" in workspace and not any(repo["id"] == workspace.split("::", 1)[0]
                                                   for repo in result("repo", "list")["repos"]):
        owner = recorded_owner(pane, workspace.split("::", 1)[1])
        if owner:
            candidates = [t for t in terminals() if own(t) == pane_key or t.get("recordedPaneKey") == pane_key]
            rows = [t for t in candidates if re_registered(workspace, t["worktreeId"], **owner)]
        if not rows:
            raise core.CommandError(f"orca: checkout identity for {pane} cannot be confirmed")
    if len({t["handle"] for t in rows}) > 1:
        raise core.CommandError(f"orca: {len(rows)} terminals in {workspace} match {title}; close the extra one")
    return rows[0] if rows else None


def live(pane):
    """The pane's row when a window shows it. Raises (unknown, try later) when it is orphaned or gone."""
    row = find(pane)
    if row is None:
        raise core.CommandError(f"orca: no terminal for {pane}")
    if row.get("orphaned"):
        raise Unknown(f"orca: the terminal for {pane} is detached from Orca's window (Orca restarted?); "
                                f"open its workspace in Orca")
    if row.get("connected") is False:
        raise Unknown(f"orca: the terminal for {pane} is disconnected")
    return row


def pane(pane_id):
    row = find(pane_id)
    return {"pane_id": pane_id, "workspace_id": row["worktreeId"]} if row else None


def panes(workspace):
    rows = terminals(workspace)
    if not rows:
        return []
    try:
        showing = agents(workspace)
        empty = observed_empty_shells(workspace, [t for t in rows if own(t) not in showing])
    except Unknown:
        showing, empty = {}, set()
    return [{"pane_id": key(workspace, shown(t) or t["handle"], own(t)), "workspace_id": workspace,
             "terminal_id": t["ptyId"],
             "agent": (showing.get(own(t)) or {}).get("agentType") or
             ("unknown" if own(t) not in empty or t.get("orphaned") or t.get("connected") is False else None)}
            for t in rows]


def open_tab(workspace, path, label, env, title, *, creation=None):
    """A shell titled with the agent's name. A titled shell left by a crash after create is reused; env is applied
    when Claude starts (start_agent). A checkout git made outside Orca is visible to Orca (terminal create, worktree
    ps) only while its repo shows external worktrees, so that is set first (idempotent; recovery and --adopt reach
    here without create_worktree), and only once Orca has found it (about 16 s after git adds it, live check
    2026-11-14), so open_tab waits for that. path, label: unused (the workspace is the checkout)."""
    rows = [t for t in terminals(workspace) if shown(t) == title and t.get("connected") is not False]
    if len(rows) > 1:
        raise core.CommandError(f"orca: {len(rows)} terminals in {workspace} match {title}; close the extra one")
    if rows:
        return key(workspace, title, own(rows[0]))
    result("repo", "set", "--repo", f"id:{workspace.split('::', 1)[0]}", "--external-worktree-visibility", "show")
    deadline = clock() + FIND_WAIT
    while workspace not in {w.get("id") for w in result("worktree", "list", "--limit", "10000")["worktrees"]}:
        if clock() >= deadline:
            raise core.CommandError(f"orca: {workspace} not found by Orca within {FIND_WAIT} s")
        sleep(1)
    made = result("terminal", "create", "--worktree", f"id:{workspace}", "--title", title)["terminal"]
    pane_id = key(workspace, title, made["paneKey"])
    if creation is not None and isinstance(made.get("processId"), int):
        from .. import track

        started = track.start_time(made["processId"])
        if started:
            creation.update(made, started=started)
    deadline = clock() + TITLE_WAIT
    while shown(find(pane_id) or {}) != title:
        if clock() >= deadline:
            try:
                result("terminal", "set-pane-title", "--terminal", made["handle"], "--title", title)
            except core.CommandError as error:
                if "terminal_handle_stale" not in str(error):
                    raise
                # The pane key finds the terminal without a title; only a name lookup (crash recovery) needs it.
            break
        sleep(0.5)
    return pane_id


def close_tab(pane):
    if find(pane) is None:
        return
    core.run(close_argv({"pane": pane}))


def agent(target, *, workspace=None, creation=None):
    """The agent at an exact address, or under a title in workspace for launch recovery, in herdr's shape.
    Raises when Orca cannot tell (an orphaned terminal). A pane key retains its original title."""
    if workspace is None:
        row = find(target)
    else:
        # ponytail: an orphaned terminal has no title, so a name lookup cannot see it. Every fresh launch looks its
        # name up, so raising on any orphan would stall all launches after an Orca restart. The miss only matters
        # after a crash between open_tab and its save AND an Orca restart; record the workspace with the name if
        # that ever happens.
        rows = [t for t in terminals(workspace) if shown(t) == target and t.get("connected") is not False]
        if len(rows) > 1:
            raise core.CommandError(f"orca: {len(rows)} terminals in Orca are titled {target}; close the extra one")
        row = rows[0] if rows else None
    if row is None:
        return None
    if row.get("orphaned") or row.get("connected") is False:
        raise Unknown(f"orca: the terminal for {target} is detached or disconnected")
    if creation and not same_created_terminal(row, creation):
        raise Unknown(f"orca: the new terminal for {target} has changed")
    try:
        showing = agents(row["worktreeId"])
    except Unknown:
        if fresh_shell(row, creation):
            return None
        raise
    found = showing.get(own(row))
    if not found:
        empty = (fresh_shell(row, creation) if creation else
                 own(row) in observed_empty_shells(row["worktreeId"], [row]))
        if not empty:
            raise Unknown(f"orca: agent visibility in {target} is uncertain")
        return None
    state = found.get("state")
    workspace = row["worktreeId"]
    pane_id = target if target.startswith("orca:") else key(workspace, shown(row), own(row))
    return {"agent": found.get("agentType"), "name": parse(pane_id)[1], "cwd": row.get("worktreePath"),
            "foreground_cwd": None, "agent_status": STATE.get(state, f"orca-{state}"),
            "state_change_seq": found.get("stateStartedAt"), "completion_seq": None,
            "pane_id": pane_id, "workspace_id": workspace,
            "terminal": terminal_identity(row)}


def session(rec, *, recheck=False):
    # A resumed conversation keeps its Orca session ID, and a booting process may not have reported yet.
    # shortcut: require the recorded runtime location to be absent until Orca exposes process incarnation.
    try:
        present = find(rec["pane"]) is not None
    except Unknown:
        return None, None
    return (None if present else False), None


def start_agent(name, kind, pane_id, argv, env, clean=False, *, creation=None, expected_terminal=None):
    """Replace the pane's shell with the agent, using clean_env for a clean launch,
    then wait until the agent is ready or shows a dialog (herdr's start contract)."""
    row = live(pane_id)
    if expected_terminal is not None and not same_incarnation(expected_terminal, terminal_identity(row)):
        raise Unknown(f"orca: the terminal for {pane_id} changed before agent start")
    empty = (fresh_shell(row, creation) if creation else
             own(row) in observed_empty_shells(row["worktreeId"], [row]))
    if not empty:
        raise Unknown(f"orca: the shell for {pane_id} can no longer be confirmed empty")
    line = " ".join(shlex.quote(a) for a in argv)
    if clean:
        line = "exec " + clean_env(env) + " " + line
    else:
        # env bypasses Orca shell functions, which keep the interactive zsh process alive.
        line = "exec env " + line
        if env:
            line = "export " + " ".join(shlex.quote(pair) for pair in env) + "; " + line
    result("terminal", "send", "--terminal", row["handle"], "--text", line, "--enter")
    deadline = clock() + START_WAIT
    while clock() < deadline:
        try:
            now = agent(row["handle"])
            current = live(row["handle"])
            if (now and now["agent"] == kind and now["agent_status"] in (*READY, "blocked")
                    and same_incarnation(terminal_identity(row), terminal_identity(current))
                    and owned_agent(current, kind)):
                return
        except Unknown:
            pass
        sleep(1)
    raise core.CommandError(f"orca: {kind} was not ready in {pane_id} within {START_WAIT} s")


def terminal_identity(row):
    return {field: row.get(field) for field in ("handle", "incarnationId", "ptyId", "worktreeId", "tabId", "leafId")}


def same_incarnation(saved, current):
    """A native incarnation can regain a handle or workspace address after reconnection."""
    return bool(saved and current and all(saved.get(field) and saved[field] == current.get(field)
                                          for field in ("incarnationId", "ptyId")))


def guarded_send(pane_id, text, *, wait=False, expected_agent=None):
    """Send only to the observed incarnation of an agent-owned terminal."""
    try:
        now = agent(pane_id)
        if now is None:
            raise Refused(f"orca: no agent in {pane_id}; nothing sent")
        identity = now["terminal"]
        if expected_agent is not None and expected_agent.get("terminal") != identity:
            raise Refused(f"orca: the agent terminal changed in {pane_id}; nothing sent")
        row = live(identity["handle"])
        if (not all(identity.values()) or terminal_identity(row) != identity or row.get("writable") is not True
                or not owned_agent(row, now["agent"])):
            raise Refused(f"orca: cannot prove agent ownership of {pane_id}; nothing sent. "
                          "Send in the agent's terminal, or restart it with an agent-owned terminal")
        if now["agent_status"] == "blocked":
            raise Blocked(f"orca: a dialog is open in {pane_id}")
    except (Refused, Blocked):
        raise
    except core.CommandError as error:
        raise Refused(f"{error}; nothing sent") from None
    try:
        sent = result("terminal", "send", "--terminal", identity["handle"], "--text", text, "--enter",
                      *(["--wait-submit", str(SUBMIT_WAIT)] if wait else []))["send"]
    except core.CommandError as error:
        if "agent_prompt_blocked" in str(error):
            raise Blocked(str(error)) from None
        # Only a native refusal with explicit no-effects proof establishes non-delivery.
        try:
            failure = json.loads(error.stdout).get("error", {})
        except ValueError:
            failure = {}
        if (failure.get("data") or {}).get("effectsApplied") is False and failure.get("code") in ("terminal_not_writable", "terminal_handle_stale"):
            raise Refused(f"orca: terminal exited or changed; nothing sent ({pane_id})") from None
        raise
    proof = sent.get("prompt") or {}
    if (sent.get("accepted") is not True or proof.get("processIncarnation") != identity["incarnationId"]
            or "input_accepted" not in (proof.get("stages") or [])):
        raise core.CommandError(f"orca: delivery to {pane_id} could not be confirmed")
    return proof


class AcceptedWithoutTurn(core.CommandError):
    """Native input acceptance for the exact agent, without confirmed turn start."""


def prompt(pane_id, text, *, expected_agent=None, receipt_wait=False):
    """A proven turn start is delivered even when the subsequent state read fails."""
    proof = guarded_send(pane_id, text, wait=True, expected_agent=expected_agent)
    if "turn_started" not in (proof.get("stages") or []):
        if receipt_wait:
            raise AcceptedWithoutTurn(f"orca: the prompt to {pane_id} was accepted without confirmed turn start")
        raise core.CommandError(f"orca: the prompt to {pane_id} was accepted; no turn start was seen in {SUBMIT_WAIT} s")
    try:
        now = agent(pane_id)
    except core.CommandError:
        return "working"
    return "blocked" if now and now["agent_status"] == "blocked" else "working"


def queue(pane_id, text, *, expected_agent=None):
    """An accepted queue receipt is enough; never retry an uncertain write."""
    guarded_send(pane_id, text, expected_agent=expected_agent)


def interrupt(pane_id):
    """Press the stop key: `orca terminal send --interrupt` with no text (one Esc byte; gate.json, 2026-12-17), only
    when the agent works now (Esc in a dialog denies it)."""
    row = live(pane_id)
    now = agent(pane_id)
    if now is None:
        raise core.CommandError(f"orca: no agent in {pane_id}; nothing pressed")
    if now["agent_status"] != "working":
        raise Blocked(f"orca: {pane_id} is not working; nothing pressed")
    result("terminal", "send", "--terminal", row["handle"], "--interrupt")


def remove_argv(workspace, path, force):
    """Orca's rm takes Orca-made and git-made checkouts alike, closes their terminals and keeps the branch."""
    return ["orca", "worktree", "rm", "--worktree", f"id:{workspace}", *(["--force"] if force else []), "--json"]


def cwd_pids(path):
    """pids of processes whose working directory is the checkout or inside it."""
    found, pid, roots = set(), None, {path, os.path.realpath(path)}  # lsof prints resolved paths
    for line in core.run(["lsof", "-a", "-d", "cwd", "-Fpn"]).splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("n") and any(line[1:] == r or line[1:].startswith(r + "/") for r in roots):
            found.add(pid)
    return found


def same_created_terminal(row, creation):
    return all(row.get(field) == creation.get(field) for field in ("handle", "ptyId", "worktreeId"))


def fresh_shell(row, creation):
    """The native create reply identifies its login process while this launch is in progress."""
    if not creation or not same_created_terminal(row, creation):
        return False
    pid = creation.get("processId")
    if not isinstance(pid, int) or not row.get("ptyId"):
        return False
    from .. import track

    if not creation.get("started") or track.start_time(pid) != creation["started"]:
        return False
    table = processes()
    if program(table.get(pid, (0, ""))[1]) != "login":
        return False
    children = under(pid, table)
    return (len(children) == 1 and children[0][1] == 1
            and program(children[0][2]) in SHELLS)


def terminal_processes(workspace, rows):
    """Map exact live PTY and pane keys to the login's current process tree."""
    from .. import track

    snapshot = result("diagnostics", "memory")
    sessions = [session for worktree in snapshot["worktrees"] if worktree["worktreeId"] == workspace
                for session in worktree["sessions"]]
    for row in rows:
        if row.get("orphaned") or row.get("connected") is False:
            continue
        matches = [s for s in sessions if s.get("sessionId") == row.get("ptyId") and s.get("paneKey") == own(row)]
        if len(matches) != 1 or not isinstance(matches[0].get("pid"), int):
            continue
        pid = matches[0]["pid"]
        started = track.start_time(pid)
        if not started:
            continue
        table = processes()
        if program(table.get(pid, (0, ""))[1]) == "login" and track.start_time(pid) == started:
            yield row, pid, table


def observed_empty_shells(workspace, rows):
    """Orca's native memory census identifies each terminal's login PID by its PTY and pane key."""
    if not rows:
        return set()
    empty = set()
    for row, pid, table in terminal_processes(workspace, rows):
        children = under(pid, table)
        if len(children) == 1 and children[0][1] == 1 and program(children[0][2]) in SHELLS:
            empty.add(own(row))
    return empty


def owned_agent(row, kind):
    """The login has replaced its only direct child with the agent or its known sandbox wrapper."""
    for _, pid, table in terminal_processes(row["worktreeId"], [row]):
        children = [(p, command) for p, depth, command in under(pid, table) if depth == 1]
        if len(children) != 1:
            continue
        argv = children[0][1].split()
        if not argv:
            continue
        head = program(argv[0])
        interpreter = INTERPRETERS.fullmatch(head)
        if head == kind or (interpreter and len(argv) > 1 and program(argv[1]).split(".", 1)[0] == kind):
            return True
        # Only the known sandbox-runtime entry point can establish wrapper ownership.
        if interpreter and len(argv) > 1 and (program(argv[1]) == "srt"
                or argv[1].endswith("/@anthropic-ai/sandbox-runtime/dist/cli.js")):
            argv = argv[1:]
            head = "srt"
        if head == "srt" and argv[1:2] == ["--settings"] and "--" in argv[3:]:
            rest = argv[argv.index("--", 3) + 1:]
            if rest and wrapped(rest, kind):
                return True
    return False


# ponytail: an analysis folder's own terminals (not only muster's) count too, so a folder the human works in stays
# open; scope to muster's terminal if that bites.
def quiet(workspace):
    """Each terminal's evidence. NotReady when one is busy or unknown: an orphaned terminal (Orca shows no agent for
    it), an agent not idle or done, a Claude process Orca shows no agent for, anything under a terminal's shell but
    the agent, a nested shell or an MCP/language server, a process in the checkout outside any terminal's shell, or
    fewer shells in the checkout than Orca has terminals (one left it, so its jobs cannot be seen). Orca shows no
    shell pid per terminal, so shells are found by working directory (lsof)."""
    path = workspace.split("::", 1)[1]
    rows = terminals(workspace)
    if not rows:
        raise NotReady(f"workspace {workspace} lists no terminals")
    try:
        showing = agents(workspace)
    except Unknown as error:
        raise NotReady(str(error)) from None
    seen = []
    for t in sorted(rows, key=lambda t: t["ptyId"]):
        if t.get("orphaned") or t.get("connected") is False:
            raise NotReady(f"terminal {t['ptyId']} is detached from Orca's window; its agent cannot be seen")
        a = showing.get(own(t))
        status = STATE.get(a.get("state"), a.get("state")) if a else None
        if a and status not in READY:
            raise NotReady(f"terminal {t.get('paneTitle') or t['handle']}: {a.get('agentType')} is {status}")
        text = "\n".join(result("terminal", "read", "--terminal", t["handle"], "--screen")["terminal"]["tail"])
        seen.append([t["ptyId"], [a.get("agentType"), a.get("state"), a.get("stateStartedAt")] if a else None,
                     hashlib.sha256(text.encode()).hexdigest()])
    table, inside = processes(), cwd_pids(path)
    roots = sorted(p for p in inside if p in table and table[p][0] not in inside)
    # An Orca terminal's shell is a child of a /usr/bin/login wrapper (live check); ps shows it, lsof does not.
    # ponytail: an Orca shell that left and an outside login shell in the checkout at the same moment balance out;
    # attributing shells to terminals needs a shell pid from Orca's terminal list.
    odd = [p for p in roots if (program(table[p][1]) not in QUIET and not any(runs(table[p][1].split(), kind) for kind in config.KINDS))
           or program(table.get(table[p][0], (0, ""))[1]) != "login"]
    if odd:
        raise NotReady(f"{path}: {table[odd[0]][1][:80]} runs outside any terminal's shell")
    if len(roots) < len(rows):
        raise NotReady(f"{path}: {len(rows)} terminals but {len(roots)} shells: a shell left the checkout")
    if len(roots) > len(rows):
        raise NotReady(f"{path}: {len(roots)} shells but {len(rows)} terminals: a shell from outside Orca is here")
    agents_running = 0
    for shell in roots:
        tree = under(shell, table)
        root_agent = any(runs(table[shell][1].split(), kind) for kind in config.KINDS)
        if root_agent:
            agents_running += 1
        for _, depth, command in tree:
            # No record here: a workspace runs one run's agent, of whichever kind (multiplexers.runs: pi runs under node).
            if depth == 1 and any(runs(command.split(), kind) for kind in config.KINDS):
                agents_running += 1  # judged by Orca's state above
            elif not (not root_agent and depth == 1 and program(command) in QUIET) and not helper(command):
                raise NotReady(f"{path}: {command[:80]} is running")
        seen.append([shell, [p for p, _, _ in tree]])
    if agents_running > len(showing):
        raise NotReady(f"{path}: {agents_running} agent processes but Orca shows no state for "
                       f"{agents_running - len(showing)} of them")
    return seen


def open_workspace(cwd, label):
    """A terminal muster owns in a folder, the folder added to Orca the first time. label: the record's; the pane
    title is unique per open, so two opens of one folder stay apart."""
    title = f"muster-{secrets.token_hex(4)}"
    try:
        made = result("terminal", "create", "--worktree", f"path:{cwd}", "--title", title)["terminal"]
    except core.CommandError as error:
        if "selector_not_found" not in str(error):
            raise
        if Path(cwd, ".git").exists():
            repo_id(cwd)  # a clone is a repo: a folder project of it could not be removed (no `repo rm`)
        else:
            result("repo", "add", "--path", cwd, "--kind", "folder")
        made = result("terminal", "create", "--worktree", f"path:{cwd}", "--title", title)["terminal"]
    return {"workspace": made["worktreeId"], "terminal": made["handle"],
            "pane": key(made["worktreeId"], title, made["paneKey"])}


def analysis_gone(rec):
    """Its terminal was closed by hand. An orphaned one is not gone. (Orca cannot remove a folder project from its
    CLI; the folder stays listed in Orca.)"""
    return find(rec["pane"]) is None


def analysis_check(rec):
    if parse(rec["pane"])[0] != rec["workspace"]:
        raise NotReady(f"terminal {rec['pane']} belongs to another workspace than {rec['workspace']}")
    if find(rec["pane"]) is None:
        raise NotReady(f"terminal {rec['pane']} is gone")


def close_argv(rec):
    """Close muster's own terminal, found again (its handle may be stale), never the folder's other terminals."""
    row = find(rec["pane"])
    if row is None:
        raise NotReady(f"terminal {rec['pane']} is gone")
    return ["orca", "terminal", "close", "--terminal", row["handle"], "--json"]


def foreground_pids(root, table):
    """Processes in the terminal's foreground process group, restricted to its tree."""
    members = {root, *(pid for pid, _, _ in under(root, table))}
    rows = []
    for line in core.run(["ps", "-A", "-o", "pid=,pgid=,tpgid="]).splitlines():
        try:
            pid, group, foreground = map(int, line.split())
        except ValueError:
            continue
        if pid in members and foreground > 0:
            rows.append((pid, group, foreground))
    groups = {foreground for _, _, foreground in rows}
    return [pid for pid, group, _ in rows if group in groups] if len(groups) == 1 else []


def track_owner(pane, kind, reporter=None):
    """Look up the agent behind an exact connected Orca terminal."""
    from . import track_owner as identify

    row = live(pane)
    found = list(terminal_processes(row["worktreeId"], [row]))
    if len(found) != 1:
        return None
    _, root, table = found[0]
    foreground = foreground_pids(root, table)
    direct = [(pid, command) for pid, depth, command in under(root, table) if depth == 1]
    if (program(table[root][1]) == "login" and len(direct) == 1 and direct[0][0] in foreground
            and runs(direct[0][1].split(), kind)):
        foreground = [pid for pid in foreground if pid != root]
    return identify(NAME, pane, root, table, kind, reporter, foreground)
