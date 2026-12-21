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

from .. import core, redact
from . import (
    AFTER,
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
    starting,
    under,
    wrapped,
)

NAME = "herdr"
CLEAN_SHELL = ["/bin/zsh", "-f"]  # a role pane's shell: built from nothing, and -f reads no rc file to export again
SHELL_WAIT = 10  # s the clean shell may take to replace the tab's (under 1 s observed)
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
    if not target:
        return None  # a launch whose pane is not made yet (start_agent makes it)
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
    the save, or a lost answer. None when there is none; a pane of that label in another path is left alone."""
    return next((p["pane_id"] for p in panes(workspace)
                 if p.get("label") == name and same_path(p.get("cwd"), path)), None)


def wrapper_runs(pane_id):
    """The ownership rule, (3): the pane's own process (shell_pid) is still the start wrapper, so the agent in it is the
    one this launch started. When the agent exits, the wrapper execs a login shell, and an agent a person starts there
    later is never adopted. ps joins the argv with spaces, so the wrapper's script is matched as text in its line."""
    shell = result("pane", "process-info", "--pane", pane_id)["process_info"].get("shell_pid")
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
    info = result("pane", "process-info", "--pane", pane_id)["process_info"]
    group = info["foreground_processes"]
    argv = words(group[0]) if len(group) == 1 else []
    return (bool(argv) and program(argv[0]) in SHELLS and group[0].get("pid") == info.get("shell_pid")
            and not starting(argv))


def keep(pane_id, kind):
    """What a start does with a live pane of its launch (ours holds): "wait" when it runs kind under the start wrapper,
    shows no foreground yet, or runs the wrapper still starting; "remake" when it is at its own shell with no process
    under it (the agent exited, or a tab from before stage 4b), as herdr_core.start_agent judges it. Raises for an
    agent the wrapper no longer runs (a person's own, started in the login shell left after the run's agent exited), a
    shell with work in it, or anything else. A message names the program only: an argv may hold env pairs."""
    current = agent(pane_id)
    group = foreground_processes(pane_id)
    if not group or any(starting(words(p)) for p in group):
        return "wait"
    if own_shell(pane_id):  # before herdr's agent record, which may still name an agent that has just exited
        work = under(result("pane", "process-info", "--pane", pane_id)["process_info"]["shell_pid"], processes())
        if work:
            raise core.CommandError(f"herdr: {pane_id} has a shell with work in it ({program(work[0][2])}); "
                                    "nothing started")
        return "remake"
    if (current and current.get("agent") == kind) or any(runs(words(p), kind) for p in group):
        if wrapper_runs(pane_id):
            return "wait"
        raise core.CommandError(f"herdr: {pane_id} already runs {kind}, not one this launch started; nothing started")
    raise core.CommandError(f"herdr: {pane_id} already runs {program(' '.join(words(group[0]))) or '?'}; "
                            "nothing started")


def ready(name, kind, pane_id, path):
    """Wait until herdr finds kind in the pane ready or at a dialog, then name it name (herdr's own start named it before
    stage 4b; `herdr agent rename`), whatever name herdr gave it first, but only by the ownership rule (ours and
    wrapper_runs). Raises when the agent exits at start (two readings of the pane's own shell), with the screen's last
    lines redacted, or after START_WAIT."""
    deadline, shells = clock() + START_WAIT, 0
    while clock() < deadline:
        now = agent(pane_id)
        if now and now.get("agent") == kind and now.get("agent_status") in (*READY, "blocked"):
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
    info = result("pane", "process-info", "--pane", pane_id)["process_info"]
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
        if any(starting(words(p)) for p in procs):
            raise NotReady(f"pane {pid}: its agent is starting")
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

    info = result("pane", "process-info", "--pane", pane)["process_info"]
    foreground = [p.get("pid") for p in info["foreground_processes"]]
    return identify(NAME, pane, info["shell_pid"], processes(), kind, reporter, foreground)
