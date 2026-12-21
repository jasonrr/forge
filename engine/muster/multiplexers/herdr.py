"""herdr: muster's runs in herdr (>= 0.9.5): a trusted worktree, a tab made with the agent in it (nothing typed), then the brief.

The two-phase protocol and every argv here are herdr's (agent-automation.mdx); muster.launcher's header explains
why. Moved from launcher.py and cleanup.py unchanged when the multiplexer seam came in.
"""

import hashlib
import json
import secrets
import socket
import time
from pathlib import Path

from .. import core, redact
from . import (
    AFTER,
    QUIET,
    READY,
    SHELLS,
    Blocked,
    NotReady,
    codex_file_helper,
    codex_idle_child,
    codex_server_child,
    helper,
    process_identity,
    processes,
    program,
    runs,
    settled,
    start_line,
    starting,
    under,
    wrapped,
)

NAME = "herdr"
API_WAIT = 10  # s herdr's socket may take to answer one request
MADE_WAIT = 5  # s a pane layout.apply made may take to show when its answer was lost
START_WAIT = 120  # s an agent may take to be ready (herdr agent start --timeout 120000 before stage 4b)
clock, sleep = time.time, time.sleep  # tests replace both


def result(*args):
    return json.loads(core.run(["herdr", *args]))["result"]


def socket_path():
    """The socket of the server every herdr command here reaches: the key `socket` of `herdr status server --json`
    (under ~/.config/herdr/sessions/<name>/ for a named session). It goes through core.run, so a live test that adds
    `--session` there reaches its own session here too. herdr names the socket even with no server running."""
    try:
        path = json.loads(core.run(["herdr", "status", "server", "--json"])).get("socket")
    except (ValueError, AttributeError):  # not JSON, or not one object
        path = None
    if not isinstance(path, str) or not path.startswith("/"):
        raise core.CommandError("herdr: `herdr status server --json` names no socket")
    return path


def api(method, params):
    """One request on herdr's socket, for a method no herdr command sends (layout.apply): one JSON line out, one JSON
    line back (`herdr api schema --json`). An error names herdr's code only: its message may quote params, and a start's
    params hold the env pairs."""
    request = {"id": secrets.token_hex(4), "method": method, "params": params}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(API_WAIT)
            s.connect(socket_path())
            s.sendall(json.dumps(request).encode() + b"\n")
            got = json.loads(s.makefile("rb").readline())
            if not isinstance(got, dict):
                raise ValueError("not one object")
    except (OSError, ValueError) as error:
        raise core.CommandError(f"herdr {method}: no answer ({type(error).__name__})") from None
    if got.get("id") != request["id"] or "result" not in got:
        raise core.CommandError(f"herdr {method}: {(got.get('error') or {}).get('code') or 'no result'}")
    return got["result"]


def worktree_path(clone, branch):
    """herdr's own worktree layout (<worktrees.directory>/<repo>/<branch-slug>); passed as --path so a launch
    knows its checkout before it exists."""
    return str(core.worktrees_dir() / Path(clone).name / branch.replace("/", "-"))


def worktrees(clone):
    return result("worktree", "list", "--cwd", str(clone))["worktrees"]


def create_worktree(clone, branch, base, path, label):
    made = result("worktree", "create", "--cwd", clone, "--branch", branch, "--base", f"origin/{base}",
                  "--path", path, "--label", label, "--no-focus", "--trust-repository")
    return {"workspace": made["workspace"]["workspace_id"], "path": made["worktree"]["path"]}


def open_worktree(clone, path, label):
    return result("worktree", "open", "--cwd", clone, "--path", path, "--label", label, "--no-focus",
                  "--trust-repository")["workspace"]["workspace_id"]


def panes(workspace):
    return result("pane", "list", "--workspace", workspace)["panes"]


def pane(pane_id):
    if not pane_id:
        return None  # a launch whose pane is not made yet (start_agent makes it)
    try:
        return result("pane", "get", pane_id)["pane"]
    except core.CommandError as error:
        if "pane_not_found" in str(error):
            return None
        raise


def open_tab(workspace, path, label, env, title):
    """No pane is made here (stage 4b): start_agent makes the agent's pane with the agent as its own program, so no line is
    typed, and the launch records the pane it made. Returns None. workspace, path, label, env, title: unused."""
    return None


def close_tab(pane_id):
    if pane(pane_id) is None:
        return
    core.run(["herdr", "pane", "close", pane_id])


def agent(target):
    """herdr's agent for a pane or name, or None when herdr says there is none. Raises when herdr fails."""
    if not target:
        return None  # a launch whose pane is not made yet (start_agent makes it)
    try:
        return result("agent", "get", target)["agent"]
    except core.CommandError as error:
        if "agent_not_found" in str(error) or "pane_not_found" in str(error):
            return None
        raise


def process_info(pane_id):
    """herdr's process-info of a pane. herdr leaves out the key foreground_processes while the pane has no foreground
    (for a moment while an agent exits, live 2026-12-20): here it is then an empty list."""
    info = result("pane", "process-info", "--pane", pane_id)["process_info"]
    return {**info, "foreground_processes": info.get("foreground_processes") or []}


def foreground_processes(pane_id):
    return process_info(pane_id)["foreground_processes"]


def words(process):
    """A foreground process's words. herdr's PaneProcessInfoProcess may give argv as null: then its cmdline split on
    spaces, then its argv0."""
    return (process.get("argv") or (process.get("cmdline") or "").split()
            or ([process["argv0"]] if process.get("argv0") else []))


def same_path(a, b):
    return bool(a and b) and Path(a).resolve() == Path(b).resolve()


def ours(pane_id, name, path):
    """The ownership rule, (1) and (2): a pane is this launch's only when its label is the run's name (make labels it
    so) and its cwd is the launch's path. A finished older run of the same name in another path is not."""
    found = pane(pane_id)
    return bool(found) and found.get("label") == name and same_path(found.get("cwd"), path)


def labelled(workspace, name, path):
    """This launch's pane in workspace by the ownership rule (ours), found again after a crash between layout.apply and
    the save, or a lost answer. None when there is none, or the workspace itself is gone (a Stop after a person closed
    it); a pane of that label in another path is left alone. Any other herdr failure raises."""
    try:
        found = panes(workspace)
    except core.CommandError as error:
        if "workspace_not_found" in str(error):
            return None
        raise
    return next((p["pane_id"] for p in found if p.get("label") == name and same_path(p.get("cwd"), path)), None)


def wrapper_runs(pane_id):
    """The ownership rule, (3): the pane's own process (shell_pid) is still the start wrapper, so the agent in it is the
    one this launch started. When the agent exits, the wrapper execs a login shell, and an agent a person starts there
    later is never adopted. ps joins the argv with spaces, so the wrapper's script is matched as text in its line."""
    shell = process_info(pane_id).get("shell_pid")
    return AFTER in processes().get(shell, (None, ""))[1]


def make(workspace, path, tab, name, argv):
    """A new tab labelled tab in workspace whose one pane, labelled name, runs argv in path as its own program: herdr's
    layout.apply (live 2026-12-20, herdr 0.9.5), so nothing is typed. Returns the pane. herdr may make the pane after
    API_WAIT ran out: then the launch's pane is looked for up to MADE_WAIT s before the error stands, so a retry never
    makes a second agent."""
    try:
        made = api("layout.apply", {"workspace_id": workspace, "tab_label": tab, "focus": False,
                                    "root": {"type": "pane", "command": argv, "cwd": path, "label": name}})
    except core.CommandError:
        deadline = clock() + MADE_WAIT
        while True:
            found = labelled(workspace, name, path)
            if found:
                return found
            if clock() >= deadline:
                raise
            sleep(0.5)
    return made["layout"]["root"]["pane_id"]


def own_shell(pane_id):
    """The pane's one foreground process is its own shell (shell_pid), not the start wrapper still starting: no program
    runs in it. herdr_core.own_shell's rule (80743b62), which reads the foreground only; a process under that shell is
    keep's to judge, as in herdr_core.start_agent."""
    info = process_info(pane_id)
    group = info["foreground_processes"]
    argv = words(group[0]) if len(group) == 1 else []
    return (bool(argv) and program(argv[0]) in SHELLS and group[0].get("pid") == info.get("shell_pid")
            and not starting(argv))


def keep(pane_id, kind):
    """What a start does with a live pane of its launch (ours holds): "wait" when it runs kind under the start wrapper,
    shows no foreground yet under it, or runs the wrapper still starting; "remake" when it is at its own shell with no process
    under it (the agent exited, or a tab from before stage 4b), as herdr_core.start_agent judges it. Raises for an
    agent the wrapper no longer runs (a person's own, started in the login shell left after the run's agent exited), a
    shell with work in it, or anything else. A message names the program only: an argv may hold env pairs."""
    current = agent(pane_id)
    group = foreground_processes(pane_id)
    if any(starting(words(p)) for p in group) or not group and wrapper_runs(pane_id):
        return "wait"
    if own_shell(pane_id):  # before herdr's agent record, which may still name an agent that has just exited
        work = under(process_info(pane_id)["shell_pid"], processes())
        if work:
            raise core.CommandError(f"herdr: {pane_id} has a shell with work in it ({program(work[0][2])}); "
                                    "nothing started")
        return "remake"
    if (current and current.get("agent") == kind) or any(runs(words(p), kind) for p in group):
        if wrapper_runs(pane_id):
            return "wait"
        raise core.CommandError(f"herdr: {pane_id} already runs {kind}, not one this launch started; nothing started")
    if not group:
        raise core.CommandError(f"herdr: {pane_id} shows no program and no shell; nothing started")
    raise core.CommandError(f"herdr: {pane_id} already runs {program(' '.join(words(group[0]))) or '?'}; "
                            "nothing started")


def ready(name, kind, pane_id, path):
    """Wait until herdr finds kind in the pane ready or at a dialog, then name it name (herdr's own start named it before
    stage 4b; `herdr agent rename`), whatever name herdr gave it first, but only by the ownership rule (ours and
    wrapper_runs). Raises when the agent exits at start (two readings of the pane's own shell), with the screen's last
    lines redacted, or after START_WAIT. Working also ends it: a brief that came with the start (Codex)."""
    deadline, shells = clock() + START_WAIT, 0
    while clock() < deadline:
        now = agent(pane_id)
        if now and now.get("agent") == kind and now.get("agent_status") in (*READY, "blocked", "working"):
            if now.get("name") != name:
                if not (ours(pane_id, name, path) and wrapper_runs(pane_id)):
                    raise core.CommandError(f"herdr: the {kind} in {pane_id} is not this launch's; not named")
                core.run(["herdr", "agent", "rename", pane_id, name])
            return
        shells = shells + 1 if own_shell(pane_id) else 0
        if shells == 2:
            lines = [redact.secrets(line.strip()) for line in screen(pane_id).splitlines() if line.strip()]
            raise core.CommandError(f"herdr: {kind} exited at start in {pane_id}: {' / '.join(lines[-3:])[:200]}")
        sleep(1)
    raise core.CommandError(f"herdr: {kind} was not ready in {pane_id} within {START_WAIT} s")


def wrapped_role(rec):
    return core.kind_of(rec) in ("pi", "omp") and rec.get("tools") is not None


def wrapped_pid(pane_id, argv, kind, checkout, shell=None):
    """The exact role command replaced the pane shell and owns one foreground agent child."""
    info = process_info(pane_id)
    group = info["foreground_processes"]
    if len(group) != 2 or any(not p.get("cwd") or Path(p["cwd"]).resolve() != Path(checkout).resolve() for p in group):
        return None
    table = processes()
    expected = " ".join(argv)
    for root, child in (group, list(reversed(group))):
        # typed before stage 4b: the pane's shell exec'd into the srt line; direct start: the srt line is the wrapper's child
        if root.get("pid") != info.get("shell_pid") and table.get(root.get("pid"), (None, ""))[0] != info.get("shell_pid"):
            continue
        if shell and process_identity(NAME, pane_id, info.get("shell_pid")) != shell:
            return None
        command = table.get(root["pid"], (None, ""))[1]
        parent, child_command = table.get(child.get("pid"), (None, ""))
        prefix = command.removesuffix(expected)
        if (command.endswith(expected) and (not prefix or prefix.endswith(" ") and program(prefix) == "node"
                                           and len(prefix.split()) == 1)
                and parent == root["pid"] and runs(child_command.split(), kind)):
            return child["pid"]
    return None


def start_wrapped(name, kind, pane_id, argv, path, shell, save_shell, made):
    """A pi or omp role's pane: its own process is the start wrapper (herdr's shell_pid). A pane made now saves the
    wrapper's identity at once, before any wait. A kept one must still have the saved one, so a pane kept with none
    saved (a crash between layout.apply and that save) raises: close it, then recover. Then wait for the srt line, the
    wrapper's child, and its agent child (wrapped_pid), prove them with the ownership rule (ours, wrapper_runs) and
    name the agent. Returns the agent child's identity."""
    now = None
    for _ in range(20):  # herdr may need a moment to show a new pane's process
        info = process_info(pane_id)
        now = process_identity(NAME, pane_id, info.get("shell_pid"))
        if now:
            break
        sleep(0.5)
    if made and now and save_shell:
        shell = now
        save_shell(shell)
    elif not shell or now != shell:
        raise core.CommandError(f"herdr: cannot prove the role's wrapper in {pane_id} is the one this launch made; "
                                "close it, then recover")
    deadline = clock() + START_WAIT
    while clock() < deadline:
        current = agent(pane_id)
        pid = wrapped_pid(pane_id, argv, kind, path, shell)
        if current and pid:
            identity = process_identity(NAME, pane_id, pid)
            elsewhere = agent(name)
            if (not identity or current.get("agent") != kind or not ours(pane_id, name, path)
                    or not wrapper_runs(pane_id) or elsewhere and elsewhere.get("pane_id") != pane_id):
                raise core.CommandError("herdr: cannot prove wrapped role ownership")
            if current.get("agent_status") in READY or current.get("agent_status") == "blocked":
                if current.get("name") != name:
                    core.run(["herdr", "agent", "rename", pane_id, name])
                if process_identity(NAME, pane_id, wrapped_pid(pane_id, argv, kind, path, shell)) != identity:
                    raise core.CommandError("herdr: wrapped role changed during startup")
                return identity
        sleep(0.5)
    raise core.CommandError("herdr: wrapped role did not become ready")


def session(rec, *, recheck=False):
    from .. import launcher

    address = rec["pane"]
    if pane(address) is None:
        return False, None
    if wrapped_role(rec):
        try:
            argv = core.adapter(core.kind_of(rec)).command(rec["model"], [], rec["settings"], rec["tools"])
            pid = wrapped_pid(address, argv, core.kind_of(rec), rec["path"], rec.get("role_shell"))
        except (OSError, ValueError, KeyError, TypeError):
            return None, None
        current = agent(address)
        owned = bool(pid and current and launcher.is_ours(current, rec))
        return (True if owned else None), process_identity(NAME, address, pid) if owned or recheck else None
    table = processes()
    foreground = [p for p in foreground_processes(address)  # Codex's server and file helper share its process group
                  if not (p.get("pid") in table
                          and (codex_server_child(p["pid"], table) or codex_file_helper(p["pid"], table)))]
    if len(foreground) != 1:
        return None, None
    process = foreground[0]
    argv = words(process)
    if starting(argv):
        return None, None  # the start wrapper reads its rc files: a start in progress, unknown
    current = agent(address)
    if current is None and argv and program(argv[0]) in SHELLS:
        return False, None
    owned = bool(current and runs(argv, core.kind_of(rec)) and rec.get("name") and rec.get("path")
                 and launcher.is_ours(current, rec))
    proof = process_identity(NAME, address, process.get("pid")) if owned or recheck else None
    return (True if owned else None), proof


def start_agent(name, kind, pane_id, argv, env, clean=False, *, workspace, path, tab, save_pane, shell=None,
                save_shell=None):
    """Make the agent's pane with the agent as its own program: one layout.apply of start_line(argv, env, clean), a new
    tab labelled tab whose one pane is labelled name (make). Nothing is typed. save_pane(pane) runs before any wait.
    A pane of this launch by the ownership rule (pane_id, or the one labelled name in path after a crash before that
    save) is kept and waited on, or closed and made again, by keep's rules; a pane that is not this launch's is left
    alone. Then wait until herdr finds the agent ready or at a dialog and name it (ready). A pi or omp role (its srt
    line) also proves its wrapper and agent child (start_wrapped)."""
    if pane_id and not ours(pane_id, name, path):
        pane_id = None  # another launch's pane (another path, another label): left alone, a new one is made
    pane_id = pane_id or labelled(workspace, name, path)
    if pane_id and settled(lambda: keep(pane_id, kind), sleep) == "remake":
        close_tab(pane_id)
        pane_id = None
    made = not pane_id
    if made:
        pane_id = make(workspace, path, tab, name, start_line(argv, env, clean))
    save_pane(pane_id)
    if (clean and kind in ("pi", "omp") and program(argv[0]) == "srt" and argv[1:2] == ["--settings"]
            and argv[3:4] == ["--"] and argv[4:] and wrapped(argv[4:], kind)):
        return start_wrapped(name, kind, pane_id, argv, path, shell, save_shell, made)
    ready(name, kind, pane_id, path)


def prompt(pane_id, text):
    try:
        got = result("agent", "prompt", pane_id, text, "--wait", "--until", "working", "--until", "blocked",
                     "--timeout", "30000")
    except core.CommandError as error:
        if "agent_blocked" in str(error):  # refused before any input was sent (agent-automation.mdx)
            raise Blocked(str(error)) from None
        raise
    return (got.get("agent") or {}).get("agent_status")


def queue(pane_id, text):
    """One prompt with no wait: herdr rejects it with agent_blocked, before any input, when a dialog is open."""
    try:
        result("agent", "prompt", pane_id, text)
    except core.CommandError as error:
        if "agent_blocked" in str(error):
            raise Blocked(str(error)) from None
        raise


def press(pane_id, key):
    """Press one named key (y, n) in an agent's pane: `herdr agent send-keys`."""
    core.run(["herdr", "agent", "send-keys", pane_id, key])


def interrupt(pane_id):
    """Press Esc in an agent's pane: `herdr agent send-keys`, only when the agent works now (Esc in a dialog denies it)."""
    if (agent(pane_id) or {}).get("agent_status") != "working":
        raise Blocked(f"herdr: {pane_id} is not working; nothing pressed")
    result("agent", "send-keys", pane_id, "esc")


def screen(pane_id):
    return core.run(["herdr", "pane", "read", pane_id, "--source", "visible"])


def quiet(workspace, path=None):
    """Each pane's evidence. NotReady when a pane is busy."""
    listed = panes(workspace)
    if not listed or any(p.get("workspace_id") != workspace for p in listed):
        raise NotReady(f"workspace {workspace} lists no panes, or another workspace's")
    table = processes()
    seen, known = [], set()
    for entry in sorted(listed, key=lambda p: p["pane_id"]):
        pid = entry["pane_id"]
        info = process_info(pid)
        procs = info["foreground_processes"]
        if not procs or any(starting(words(p)) for p in procs):
            raise NotReady(f"pane {pid}: its agent is starting or ending")
        # A job started with & or an agent's background command: anything under the shell that is
        # neither the pane's foreground program nor a helper. A job detached with nohup or setsid
        # leaves this tree, and closing the pane does not stop it either.
        if info.get("shell_pid") not in table:
            raise NotReady(f"pane {pid}: its shell {info.get('shell_pid')} is not running")
        tree = under(info["shell_pid"], table)
        known.add(info["shell_pid"])
        known.update(p for p, _, _ in tree)
        foreground = {p.get("pid") for p in procs}
        # A shut-in pi or omp role (muster/pi.py) under the start wrapper: srt is a foreground process and stays the
        # harness's parent (every wrapper between them execs), so its harness child that runs the pane's agent is the
        # agent too, judged by its state below (herdr_core.quiet's rule).
        walls = {p.get("pid") for p in procs if entry.get("agent") and "srt" in map(program, words(p)[:2])}
        busy = [c for p, depth, c in tree
                if not (depth == 1 and p in foreground)
                and not (table[p][0] in walls and runs(c.split(), entry["agent"]))
                and not helper(c) and not codex_idle_child(p, table)]
        if busy:
            raise NotReady(f"pane {pid} runs in the background: {busy[0][:80]}")
        if entry.get("agent"):
            found = result("agent", "get", pid)["agent"]
            if found.get("agent_status") not in READY:
                raise NotReady(f"pane {pid}: {found.get('agent')} is {found.get('agent_status')}")
            state = [found.get("agent"), found.get("agent_status"), found.get("state_change_seq")]
        else:
            busy = sorted({str(p.get("name")) for p in procs} - QUIET)
            if busy:
                raise NotReady(f"pane {pid} runs {', '.join(busy)}")
            state = None
        shot = hashlib.sha256(screen(pid).encode())
        seen.append([pid, entry.get("terminal_id"), state,
                     sorted(json.dumps([p.get("pid"), p.get("cmdline")]) for p in procs), shot.hexdigest(),
                     [p for p, _, _ in tree]])
    if path is not None:
        from .orca import cwd_pids

        try:
            inside = cwd_pids(path)
        except (core.CommandError, OSError, ValueError) as error:
            raise NotReady(f"{path}: cannot inspect process directories: {error}") from error
        if inside - known:
            raise NotReady(f"{path}: process runs outside any pane")
    return seen


def remove_argv(workspace, path, force):
    return ["herdr", "worktree", "remove", "--workspace", workspace, *(["--force"] if force else [])]


def open_workspace(cwd, label):
    made = result("workspace", "create", "--cwd", cwd, "--label", label, "--no-focus")
    return {"workspace": made["workspace"]["workspace_id"], "terminal": made["root_pane"]["terminal_id"],
            "pane": made["root_pane"]["pane_id"]}


def analysis_gone(rec):
    """Closed by hand; herdr may hand its id to another."""
    return rec["workspace"] not in {w["workspace_id"] for w in result("workspace", "list")["workspaces"]}


def analysis_check(rec):
    workspace = rec["workspace"]
    if result("workspace", "get", workspace)["workspace"].get("label") != rec["label"]:
        raise NotReady(f"workspace {workspace} is no longer labelled {rec['label']}")
    terminals = {p.get("terminal_id") for p in panes(workspace)}
    if rec["terminal"] not in terminals:
        raise NotReady(f"workspace {workspace} no longer has terminal {rec['terminal']}")


def close_argv(rec):
    return ["herdr", "workspace", "close", rec["workspace"]]


def track_owner(pane, kind, reporter=None):
    """Look up the agent behind a native Herdr pane and its foreground processes."""
    from . import track_owner as identify

    info = process_info(pane)
    foreground = [p.get("pid") for p in info["foreground_processes"]]
    return identify(NAME, pane, info["shell_pid"], processes(), kind, reporter, foreground)
