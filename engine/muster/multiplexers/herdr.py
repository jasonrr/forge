"""herdr: muster's runs in herdr (>= 0.9.3): a trusted worktree, a tab, Claude started empty, then the brief.

The two-phase protocol and every argv here are herdr's (agent-automation.mdx); muster.launcher's header explains
why. Moved from launcher.py and cleanup.py unchanged when the multiplexer seam came in.
"""

import hashlib
import json
import secrets
import shlex
import socket
import time
from pathlib import Path

from .. import core
from . import (
    QUIET,
    READY,
    SHELLS,
    Blocked,
    NotReady,
    clean_env,
    codex_idle_child,
    helper,
    process_identity,
    processes,
    program,
    runs,
    under,
    wrapped,
)

NAME = "herdr"
CLEAN_SHELL = ["/bin/zsh", "-f"]  # a role pane's shell: built from nothing, and -f reads no rc file to export again
SHELL_WAIT = 10  # s the clean shell may take to replace the tab's (under 1 s observed)
API_WAIT = 10  # s herdr's socket may take to answer one request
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
    try:
        return result("pane", "get", pane_id)["pane"]
    except core.CommandError as error:
        if "pane_not_found" in str(error):
            return None
        raise


def open_tab(workspace, path, label, env, title):
    """A fresh shell tab, not the layout's own claude pane: its start races any scripted exit. title: unused
    (herdr names the agent at start)."""
    argv = ["herdr", "tab", "create", "--workspace", workspace, "--cwd", path, "--label", label]
    for pair in env:
        argv += ["--env", pair]
    return json.loads(core.run([*argv, "--no-focus"]))["result"]["root_pane"]["pane_id"]


def close_tab(pane_id):
    if pane(pane_id) is None:
        return
    core.run(["herdr", "pane", "close", pane_id])


def agent(target):
    """herdr's agent for a pane or name, or None when herdr says there is none. Raises when herdr fails."""
    try:
        return result("agent", "get", target)["agent"]
    except core.CommandError as error:
        if "agent_not_found" in str(error) or "pane_not_found" in str(error):
            return None
        raise


def foreground(pane_id):
    """The argv of the pane's foreground process; None when there is not exactly one, or herdr cannot say now."""
    try:
        found = foreground_processes(pane_id)
        return found[0]["argv"] if len(found) == 1 else None
    except (core.CommandError, KeyError, IndexError, TypeError):
        return None


def foreground_processes(pane_id):
    return result("pane", "process-info", "--pane", pane_id)["process_info"]["foreground_processes"]


def wrapped_role(rec):
    return core.kind_of(rec) in ("pi", "omp") and rec.get("tools") is not None


def wrapped_pid(pane_id, argv, kind, checkout, shell=None):
    """The exact role command replaced the pane shell and owns one foreground agent child."""
    info = result("pane", "process-info", "--pane", pane_id)["process_info"]
    group = info["foreground_processes"]
    if len(group) != 2 or any(not p.get("cwd") or Path(p["cwd"]).resolve() != Path(checkout).resolve() for p in group):
        return None
    table = processes()
    expected = " ".join(argv)
    for root, child in (group, list(reversed(group))):
        if root.get("pid") != info.get("shell_pid"):
            continue
        if shell and process_identity(NAME, pane_id, root["pid"]) != shell:
            return None
        command = table.get(root["pid"], (None, ""))[1]
        parent, child_command = table.get(child.get("pid"), (None, ""))
        prefix = command.removesuffix(expected)
        if (command.endswith(expected) and (not prefix or prefix.endswith(" ") and program(prefix) == "node"
                                           and len(prefix.split()) == 1)
                and parent == root["pid"] and runs(child_command.split(), kind)):
            return child["pid"]
    return None


def empty_shell(pane_id, checkout):
    info = result("pane", "process-info", "--pane", pane_id)["process_info"]
    group = info["foreground_processes"]
    if (len(group) != 1 or group[0].get("pid") != info.get("shell_pid")
            or not group[0].get("cwd") or not checkout or Path(group[0]["cwd"]).resolve() != Path(checkout).resolve()
            or program(group[0].get("argv0") or (group[0].get("argv") or [""])[0]) not in SHELLS
            or agent(pane_id) is not None):
        return None
    return process_identity(NAME, pane_id, info["shell_pid"])


def start_wrapped(name, kind, pane_id, argv, env, checkout, shell, save_shell):
    if shell:
        info = result("pane", "process-info", "--pane", pane_id)["process_info"]
        if process_identity(NAME, pane_id, info.get("shell_pid")) != shell:
            raise core.CommandError("herdr: original wrapped role shell changed; nothing typed")
    else:
        shell = empty_shell(pane_id, checkout)
        if not shell or not save_shell:
            raise core.CommandError("herdr: cannot prove and save the role shell identity; nothing typed")
        save_shell(shell)
        if empty_shell(pane_id, checkout) != shell:
            raise core.CommandError("herdr: role shell changed before startup; nothing typed")
        core.run(["herdr", "pane", "run", pane_id, f"exec {clean_env(env)} {shlex.join(argv)}"])
    deadline = clock() + 120
    while clock() < deadline:
        current = agent(pane_id)
        pid = wrapped_pid(pane_id, argv, kind, checkout, shell)
        if current and pid:
            identity = process_identity(NAME, pane_id, pid)
            elsewhere = agent(name)
            if (not identity or current.get("agent") != kind or current.get("name") not in (None, "", name)
                    or elsewhere and elsewhere.get("pane_id") != pane_id):
                raise core.CommandError("herdr: cannot prove wrapped role ownership")
            if current.get("agent_status") in READY or current.get("agent_status") == "blocked":
                if current.get("name") != name:
                    core.run(["herdr", "agent", "rename", pane_id, name])
                if process_identity(NAME, pane_id, wrapped_pid(pane_id, argv, kind, checkout, shell)) != identity:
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
    foreground = foreground_processes(address)
    if len(foreground) != 1:
        return None, None
    process = foreground[0]
    argv = process.get("argv") or []
    current = agent(address)
    if current is None and argv and program(argv[0]) in SHELLS:
        return False, None
    owned = bool(current and runs(argv, core.kind_of(rec)) and rec.get("name") and rec.get("path")
                 and launcher.is_ours(current, rec))
    proof = process_identity(NAME, address, process.get("pid")) if owned or recheck else None
    return (True if owned else None), proof


def start_agent(name, kind, pane_id, argv, env, clean=False, *, checkout=None, shell=None, save_shell=None):
    """env: unused (the tab already carries it). herdr returns once the agent is idle-ready. herdr types kind itself (--kind is its
    canonical executable), so argv's program word is dropped, and when clean that shell is first replaced by CLEAN_SHELL under `env -i` (multiplexers.clean_env),
    and herdr still detects the agent there (checked 2026-11-28, herdr 0.9.5)."""
    if (clean and kind in ("pi", "omp") and program(argv[0]) == "srt" and argv[1:2] == ["--settings"]
            and argv[3:4] == ["--"] and argv[4:] and wrapped(argv[4:], kind)):
        return start_wrapped(name, kind, pane_id, argv, env, checkout, shell, save_shell)
    if argv[0].rsplit("/", 1)[-1] != kind:
        raise core.CommandError(f"herdr: the herdr multiplexer starts {kind} itself and cannot start it through a wrapper "
                                f"({' '.join(argv)[:80]})")
    if clean:
        now = foreground(pane_id)
        if now is None:  # never start a role's Claude in a shell that may still carry everything
            raise core.CommandError(f"herdr: cannot tell what runs in {pane_id}; nothing typed")
        # A pane already past its plain shell (the clean one, or a Claude a crashed start left booting there) gets
        # nothing typed: in Claude the line would be a prompt.
        if now != CLEAN_SHELL and program(now[0]) in SHELLS:
            core.run(["herdr", "pane", "run", pane_id, f"exec {clean_env(env)} {' '.join(CLEAN_SHELL)}"])
            deadline = clock() + SHELL_WAIT
            while foreground(pane_id) != CLEAN_SHELL:
                if clock() >= deadline:
                    raise core.CommandError(f"herdr: the clean shell did not start in {pane_id} within {SHELL_WAIT} s")
                sleep(0.5)
    core.run(["herdr", "agent", "start", name, "--kind", kind, "--pane", pane_id, "--timeout", "120000", "--", *argv[1:]])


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
        info = result("pane", "process-info", "--pane", pid)["process_info"]
        procs = info["foreground_processes"]
        # A job started with & or an agent's background command: anything under the shell that is
        # neither the pane's foreground program nor a helper. A job detached with nohup or setsid
        # leaves this tree, and closing the pane does not stop it either.
        if info.get("shell_pid") not in table:
            raise NotReady(f"pane {pid}: its shell {info.get('shell_pid')} is not running")
        tree = under(info["shell_pid"], table)
        known.add(info["shell_pid"])
        known.update(p for p, _, _ in tree)
        foreground = {p.get("pid") for p in procs}
        busy = [c for p, depth, c in tree
                if not (depth == 1 and p in foreground) and not helper(c) and not codex_idle_child(p, table)]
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

    info = result("pane", "process-info", "--pane", pane)["process_info"]
    foreground = [p.get("pid") for p in info["foreground_processes"]]
    return identify(NAME, pane, info["shell_pid"], processes(), kind, reporter, foreground)
