"""Rex blocks are addressed by server, server process (instance), block and child process incarnation, never a label.

No call here types into a terminal. A run whose agent ended by itself is not closed by `close_tab`
(`stopping.close_session` skips an absent pane): its session and the listed block of the ended program stay until the
next `sweep`, which every launch and every `close_tab` makes.
"""

import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import time

from .. import core, track
from . import (
    SHELLS,
    NotReady,
    Refused,
    Unknown,
    codex_file_helper,
    codex_server,
    codex_server_child,
    herdr_core,
    processes,
    program,
    runs,
    settled,
    under,
)
from .herdr import wrapped_role
from .tmux import role_agent

NAME = "rex"
worktree_path = herdr_core.worktree_path
worktrees = herdr_core.worktrees
create_worktree = herdr_core.create_worktree
open_worktree = herdr_core.open_worktree
FIELDS = ("server", "instance_id", "host_id", "block_id", "pid", "started")
# (kind, mode) routes with live evidence in tests/contract/launch/gate.json, as tmux.PROVEN.
PROVEN = frozenset((kind, mode) for kind in ("claude", "codex", "pi", "omp") for mode in ("plain", "role"))
# The session labels muster makes: a run's and an analysis workspace's. Only these are ever swept.
RUN = re.compile(r"muster-[0-9a-f]+")
ANALYSIS = re.compile(r"muster-analysis-[0-9a-f]+")


def proven(kind, mode):
    return (kind, mode) in PROVEN


def ours(label):
    return isinstance(label, str) and bool(RUN.fullmatch(label) or ANALYSIS.fullmatch(label))


def valid_id(block_id):
    return isinstance(block_id, str) and bool(re.fullmatch(r"block:[0-9a-f-]{36}", block_id))


def key(row):
    proof = {field: row.get(field) for field in FIELDS}
    if (not valid_id(proof["block_id"]) or type(proof["pid"]) is not int or proof["pid"] <= 0
            or any(not isinstance(proof[field], str) or not proof[field]
                   for field in ("server", "instance_id", "host_id", "started"))
            or not proof["server"].startswith("unix:///") or "\0" in proof["server"]):
        raise Unknown("rex: invalid block address")
    return "rex:" + json.dumps(proof, separators=(",", ":"))


def parse(address):
    try:
        row = json.loads(address.removeprefix("rex:"))
        if address.startswith("rex:") and isinstance(row, dict) and set(row) == set(FIELDS):
            key(row)
            return row
    except (AttributeError, TypeError, ValueError):
        pass
    raise Unknown("rex: invalid block address")


def command(argv):
    """(exit code, output). The code is kept: 3 says the target is gone and 4 that no server answered."""
    result = {}
    try:
        return 0, core.run(argv, timeout=10, keep_newlines=True, result=result)
    except (core.CommandError, OSError) as error:
        if not result.get("returncode"):
            raise Unknown("rex: native observation failed") from error
        return result["returncode"], ""


def native(endpoint, *args):
    """One call to the server that is already there; it never starts one."""
    if not isinstance(endpoint, str) or not endpoint.startswith("unix:///") or "\0" in endpoint:
        raise Unknown("rex: invalid server")
    return command(["rex", "--autostart=false", "-S", endpoint, *args])


def answer(done, stage, read):
    """What read takes from the JSON of a call that succeeded; anything else is Unknown, named by its stage."""
    code, output = done
    if code == 0:
        try:
            return read(json.loads(output))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            pass
    raise Unknown(f"rex: {stage} failed or malformed")


def endpoint(autostart=False):
    """The server's own spelling of its address, so that the forge helper and the engine write the same string.
    `rex` reads $REX_SERVER. autostart: only a launch may start the person's server."""
    options = [] if autostart else ["--autostart=false"]
    return answer(command(["rex", *options, "whoami", "--json"]), "server identity", lambda data: data["endpoint"])


def server_gone(endpoint):
    """Only a missing or refusing socket proves it; a timeout or any other error is unknown."""
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(1)
            client.connect(endpoint.removeprefix("unix://"))
    except (ConnectionRefusedError, FileNotFoundError):
        return True
    except OSError:
        return False
    return False


def sessions(endpoint):
    """{session id: label} of every session on the server."""
    return answer(native(endpoint, "ls", "--json", "--short=false"), "session list",
                  lambda data: {row["session_id"]: row["label"] for row in data["sessions"]})


def host_of(endpoint):
    return answer(native(endpoint, "whoami", "--json"), "server identity", lambda data: data["host_id"])


def blocks(endpoint, session_id, *, every=False, host=None):
    """The session's terminal block ids, or every block's with `every`; [] when the session is gone. With `host`, a
    terminal block of another host is not ours and is left out."""
    done = native(endpoint, "block", "ls", "-s", session_id, "--json", "--short=false")
    if done[0] == 3:
        return []
    # Another flavor of block (not a terminal) has no process to ask about.
    return answer(done, "block list", lambda data: [
        row["block_id"] for row in data["blocks"]
        if every or (row.get("flavor", "com.superlogical.terminal").startswith("com.superlogical.terminal")
                     and (host is None or row.get("host_id", host) == host))])


def block_labels(endpoint, session_id):
    """{block id: its label} of the session; Rex labels a block that a person opens `shell`."""
    done = native(endpoint, "block", "ls", "-s", session_id, "--json", "--short=false")
    if done[0] == 3:
        return {}
    return answer(done, "block list", lambda data: {row["block_id"]: row.get("label", "") for row in data["blocks"]})


def session_of(endpoint, label):
    found = [session_id for session_id, name in sessions(endpoint).items() if name == label]
    if len(found) != 1:
        raise NotReady("rex: the recorded session is gone or ambiguous")
    return found[0]


def folder(process):
    """The block's working folder; "" when Rex cannot read it. A login-shell block's process is macOS's root
    `login`, whose folder nobody reads: there the foreground process's folder stands for it."""
    child = process["child"]
    front = (process.get("foreground") or {}) if child.get("name") == "login" else {}
    return child.get("cwd") or front.get("cwd") or ""


def here(row, path):
    return bool(row["workspace_id"]) and os.path.realpath(row["workspace_id"]) == os.path.realpath(path)


def shell_pid(pid, table):
    """The block's shell: its process, or the one child of `login` where the block is a login shell."""
    children = [child for child, depth, _ in under(pid, table) if depth == 1]
    if program(table.get(pid, (0, ""))[1]) == "login" and len(children) == 1:
        return children[0]
    return pid


def idle_shell(pid, table):
    shell = shell_pid(pid, table)
    return shell in table and program(table[shell][1]) in SHELLS and not under(shell, table)


def restored_shell(pid, table):
    """An idle shell started with no argument (`-zsh`, `/bin/zsh`): what a restarted Rex server puts in a restored block,
    whose program it does not run again. A start script that is a shell has arguments, so it is never one, even between
    two of its commands."""
    return idle_shell(pid, table) and len(table[shell_pid(pid, table)][1].split()) == 1


def running(data):
    """(pid, folder) of the program in a `process` answer; None when it ended and Rex still lists the block."""
    if "child" not in data and data.get("last_exit"):
        return None
    return data["child"]["pid"], folder(data)


def exited(proof):
    """The address's block is still listed, on the same server process, and its program has ended."""
    server = proof["server"]
    done = native(server, "whoami", "--json")
    if done[0] == 4 and server_gone(server):
        return False
    if answer(done, "server identity", lambda data: data["instance_id"]) != proof["instance_id"]:
        return False
    done = native(server, "block", "call", "-b", proof["block_id"], "process")
    return done[0] != 3 and answer(done, "block process", running) is None


def observe(endpoint, block_id, *, proof=None):
    if not valid_id(block_id):
        raise Unknown("rex: invalid block target")
    done = native(endpoint, "whoami", "--json")
    if done[0] == 4 and server_gone(endpoint):
        return None
    instance, host = answer(done, "server identity", lambda data: (data["instance_id"], data["host_id"]))
    if proof:
        if instance != proof["instance_id"]:
            return None  # an instance id is one server process
        if host != proof["host_id"]:
            raise Unknown("rex: foreign host")
    done = native(endpoint, "block", "inspect", block_id, "--json")
    if done[0] == 3:
        return None
    session_id, found, found_host, name = answer(done, "block inspection", lambda data: (
        data["session_id"], data["block"]["block_id"], data["block"]["host_id"], data["block"]["label"]))
    if (found, found_host) != (block_id, host):
        raise Unknown("rex: foreign block")
    done = native(endpoint, "block", "call", "-b", block_id, "process")
    if done[0] == 3:
        return None
    child = answer(done, "block process", running)
    if child is None:
        return None
    pid, cwd = child
    if proof and pid != proof["pid"]:
        return None
    started = track.start_time(pid) if type(pid) is int and pid > 0 else None
    if not started:
        raise Unknown("rex: process identity unavailable")
    current = {"server": endpoint, "instance_id": instance, "host_id": host, "block_id": block_id,
               "pid": pid, "started": started}
    key(current)
    if proof is not None and current != proof:
        return None
    origin = sessions(endpoint).get(session_id)
    if origin is None:
        raise Unknown("rex: incomplete block observation")
    return {**current, "pane_id": block_id, "terminal_id": block_id, "workspace_id": cwd, "cwd": cwd,
            "name": name, "origin": origin}


def pane(address):
    proof = parse(address)
    row = observe(proof["server"], proof["block_id"], proof=proof)
    if row and key(row) == key(proof):
        return {**row, "pane_id": address}
    return None


def live(address):
    row = pane(address)
    if row is None:
        raise Unknown("rex: original block is gone")
    return row


def terminal_identity(row):
    return parse(row["pane_id"]) if row["pane_id"].startswith("rex:") else parse(key(row))


def same_incarnation(saved, current):
    return saved == current


def kind(row):
    table = processes()
    root = row["pid"]
    if root not in table:
        address = row["pane_id"] if row["pane_id"].startswith("rex:") else key(row)
        if pane(address) is None:
            raise NotReady("rex: block process gone")
        raise Unknown("rex: block process unavailable")
    observed = [(root, 0, table[root][1]), *under(root, table)]
    shell = shell_pid(root, table)
    if any(codex_server(command) and not codex_server_child(pid, table) for pid, _, command in observed):
        return "unknown"  # codex.start before its screen runs, or a server of no Codex screen
    inner = next((found for name in ("pi", "omp") if (found := role_agent(root, name, table))), None)
    candidates = [kind for pid, _, command in observed for kind in ("claude", "codex", "pi", "omp")
                  if runs(command.split(), kind) and not (inner and pid == root) and not codex_file_helper(pid, table)
                  and not codex_server_child(pid, table)]
    if len(candidates) == 1:
        return candidates[0]
    if shell != root:
        observed = observed[1:]  # `login` itself is no work
    return None if len(observed) == 1 and program(table[shell][1]) in SHELLS else "unknown"


def panes(workspace, *, server=None):
    server = server or endpoint()
    found = []
    listed, host = sessions(server), host_of(server)
    for session_id in listed:
        for block_id in blocks(server, session_id, host=host):
            row = observe(server, block_id)
            if row and here(row, workspace):
                found.append({**row, "pane_id": key(row), "agent": kind(row)})
    return found


def status(row, found):
    """agent_status, and reason, from the block's program_status record that the agent or a child of it owns."""
    proof = parse(row["pane_id"])
    done = native(proof["server"], "block", "call", "-b", proof["block_id"], "program_status")
    table = processes()
    root = row["pid"]
    pids = set()
    for pid, _, command in [(root, 0, table.get(root, (0, ""))[1]), *under(root, table)]:
        if runs(command.split(), found):
            pids |= {pid, *(child for child, _, _ in under(pid, table))}
    try:
        record = next(record for record in answer(done, "program status", lambda data: data["records"])
                      if record["owner"]["pid"] in pids)
        state = record["state"]
        if state not in ("idle", "working", "blocked", "done", "error"):
            return {"agent_status": "unknown"}
        if state not in ("blocked", "error"):
            return {"agent_status": state}
        # Rex answers with the decoded text; only the OSC 7501 report itself carries base64.
        reason = ": ".join(word for word in (record.get("kind"), record.get("msg")) if word) or state
        return {"agent_status": "blocked", "reason": reason}
    except (Unknown, StopIteration, KeyError, TypeError, ValueError):
        return {"agent_status": "unknown"}


def agent(target, *, workspace=None, creation=None, startup=False):
    if workspace is not None:
        matches = [row for row in panes(workspace) if row["name"] == target]
        if len(matches) > 1:
            raise Unknown("rex: ambiguous launch name")
        row = matches[0] if matches else None
    else:
        row = pane(target)
    if row is None:
        if startup:
            raise NotReady("rex: block is gone")
        return None
    try:
        found = kind(row)
    except NotReady:
        if startup:
            raise
        return None
    if found == "unknown":
        raise Unknown("rex: agent ownership unknown")
    if found is None:
        return None
    return {**row, "agent": found, **status(row, found), "foreground_cwd": row["cwd"],
            "state_change_seq": None, "completion_seq": None, "terminal": terminal_identity(row)}


def track_owner(address, kind, reporter=None, *, role=False):
    """role: a pi or omp role, whose agent must be the one child of the sandbox wrapper that is the block's process."""
    from . import track_owner as identify
    from .orca import foreground_pids

    row = live(address)
    table = processes()
    root, foreground = row["pid"], foreground_pids(row["pid"], table)
    if role:
        wrapper, root = root, role_agent(root, kind, table) if root in table else None
        if root not in foreground:
            return None
        foreground = [pid for pid in foreground if pid != wrapper]
    owner = identify(NAME, address, root, table, kind, reporter, foreground)
    return owner if pane(address) is not None else None


def discover(kind, reporter):
    block_id = os.environ.get("REX_BLOCK", "")
    if not valid_id(block_id):
        return None
    try:
        row = observe(endpoint(), block_id)
        if row and track_owner(key(row), kind, reporter):
            return key(row)
    except Unknown:
        pass
    return None


def session(rec, *, recheck=False):
    try:
        row = pane(rec["pane"])
    except Unknown:
        return None, None
    return (True, {**terminal_identity(row), "pane": rec["pane"]}) if row else (False, None)


def rename(endpoint, block_id, name):
    if native(endpoint, "block", "rename", block_id, name)[0]:
        raise Unknown("rex: block could not be named")


def launch_direct(endpoint, cwd, argv, *, session=None, name=None):
    """A new session whose one block runs argv, labelled name; its block id. With --shell=none the program would get
    the Rex server's PATH, so the caller's goes along."""
    if not ours(session) or not isinstance(name, str):
        raise Unknown("rex: invalid launch intent")
    block_id = answer(native(endpoint, "new", session, "--shell=none", "--env", "PATH", "-c", cwd, "--json", "--", *argv),
                      "create", lambda data: data["initial_windows"][0]["block_ids"][0])
    try:
        rename(endpoint, block_id, name)  # a block still labelled by Rex is not adopted
    except core.CommandError:
        with contextlib.suppress(core.CommandError):
            native(endpoint, "block", "close", block_id)  # its agent has the brief and no record would name it
        raise
    return block_id


def end_launch(rec):
    """End a launch that saved its intent and no pane: the one session with the intent's label. No such session, or no
    server, is already gone; anything that cannot be proven raises Unknown."""
    server, label = rec["rex_intent"].get("server"), rec["rex_intent"].get("session")
    if not isinstance(server, str) or not ours(label):
        raise Unknown("rex: invalid launch intent")
    try:
        found = [session_id for session_id, name in sessions(server).items() if name == label]
    except Unknown:
        if server_gone(server):
            return
        raise
    if len(found) > 1:
        raise Unknown("rex: the launch label names more than one session")
    if found:
        native(server, "kill", found[0])
        if found[0] in sessions(server):  # absence is the proof, not the exit status of the kill
            raise Unknown("rex: the launched session is still listed")


def recover_direct(rec):
    intent = rec.get("rex_intent") or {}
    label = intent.get("session")
    if not rec.get("pane") or not rec.get("terminal"):
        target = f" {label}" if ours(label) else ""
        raise Unknown(f"rex: uncertain creation; inspect the original session{target} before recovering")
    row = live(rec["pane"])
    if (terminal_identity(row) != rec["terminal"] or row["server"] != intent.get("server")
            or row["name"] != rec["name"] or row["origin"] != label
            or not here(row, rec["path"])):
        raise Unknown("rex: recorded launch identity or checkout changed")
    verify_origin(row)
    if blocks(row["server"], session_of(row["server"], label)) != [row["block_id"]]:
        raise Unknown("rex: recorded launch intent changed")
    if kind(row) != core.kind_of(rec) or not track_owner(rec["pane"], core.kind_of(rec), role=wrapped_role(rec)):
        raise Unknown("rex: original foreground agent cannot be proven")
    return row


def verify_origin(row):
    if not ours(row["origin"]) or list(sessions(row["server"]).values()).count(row["origin"]) != 1:
        raise Unknown("rex: launch origin does not name one muster session")


def analysis_check(rec):
    """Every block of the recorded session, whatever its folder, is the started Claude (`agent_pane`) or an idle shell."""
    proof = parse(rec["pane"])
    session_id = session_of(proof["server"], rec["terminal"])
    terminals = blocks(proof["server"], session_id)
    if set(blocks(proof["server"], session_id, every=True)) - set(terminals):
        raise NotReady("rex: the analysis session has a block that is not a terminal")
    for block_id in terminals:
        row = observe(proof["server"], block_id)
        if not row:
            continue
        table = processes()
        pid = row["pid"]
        if block_id == rec.get("agent_pane") and runs(table.get(pid, (0, ""))[1].split(), "claude"):
            continue
        if not idle_shell(pid, table):
            raise NotReady("rex: a block of the analysis session is busy or its activity is unknown")


def analysis_start(rec, save):
    """Claude in a new block beside the workspace's shell: nothing is typed into the shell. `rec["pane"]` stays the
    shell's address. The Claude block's id is in `rec["agent_pane"]`, saved before any proof of it."""
    from .orca import foreground_pids


    def owned_shell():
        row = live(rec["pane"])
        table = processes()
        shell = shell_pid(row["pid"], table)
        if (not here(row, rec["cwd"]) or row["origin"] != rec["terminal"]
                or not idle_shell(row["pid"], table) or foreground_pids(shell, table) != [shell]):
            raise Refused("rex: analysis shell ownership is not proven")
        return row

    row = settled(owned_shell, time.sleep)  # a login shell that just started still runs its start files
    verify_origin(row)
    server = row["server"]
    if old := rec.get("agent_pane"):
        done = native(server, "block", "call", "-b", old, "process")
        if done[0] != 3:  # 3: the block is gone
            if answer(done, "block process", running) is not None:
                raise Refused("rex: the analysis Claude still runs")
            native(server, "block", "close", old)
    claude = shutil.which("claude")
    if not claude:
        raise NotReady("rex: claude executable not found")
    block_id = answer(native(server, "run", "-s", session_of(server, rec["terminal"]), "--shell=none", "--env", "PATH",
                             "--env", f"REX_SERVER={server}", "-c", rec["cwd"], "--focus=false", "--json", "--", claude),
                      "analysis start", lambda data: data["block_ids"][0])
    rec["agent_pane"] = block_id
    save()
    new = observe(server, block_id)
    if not new or new["origin"] != rec["terminal"] or not here(new, rec["cwd"]):
        raise Unknown("rex: new analysis process cannot be proven")
    deadline = time.monotonic() + 5
    while not (kind({**new, "pane_id": key(new)}) == "claude" and track_owner(key(new), "claude")):
        if time.monotonic() >= deadline:
            raise Unknown("rex: new analysis agent cannot be proven")
        time.sleep(0.05)


def open_workspace(cwd, label):
    server = endpoint(autostart=True)
    session = "muster-analysis-" + secrets.token_hex(16)
    block_id = answer(native(server, "new", session, "-c", cwd, "--json"), "create",
                      lambda data: data["initial_windows"][0]["block_ids"][0])
    rename(server, block_id, label)
    deadline = time.monotonic() + 5
    while not ((row := observe(server, block_id)) and here(row, cwd)):  # login may not have started the shell yet
        if time.monotonic() >= deadline:
            break
        time.sleep(0.05)
    if not row or not here(row, cwd) or row["name"] != label:
        raise Unknown("rex: cannot prove analysis block ownership")
    verify_origin(row)
    return {"workspace": cwd, "terminal": session, "pane": key(row)}


def analysis_gone(rec):
    server = parse(rec["pane"])["server"]
    try:
        return rec["terminal"] not in sessions(server).values()
    except Unknown:
        if server_gone(server):
            return True
        raise


def quiet(workspace, *, address=None):
    from .orca import cwd_pids

    if not address:
        raise NotReady("rex: server identity is unknown")
    server = parse(address)["server"]
    try:
        rows = panes(workspace, server=server)
    except Unknown:
        if not server_gone(server):
            raise
        rows = []
    table = processes()
    seen, known = [], set()
    for row in rows:
        pid = row.get("pid")
        if row.get("agent") or pid not in table or not idle_shell(pid, table) or pane(row["pane_id"]) is None:
            raise NotReady("rex: block is busy or its activity is unknown")
        seen.append([row["pane_id"], pid])
        known |= {pid, shell_pid(pid, table)}
    if cwd_pids(workspace) - known:
        raise NotReady("rex: process runs outside a known block")
    return seen


def close_argv(rec):
    analysis_check(rec)
    server = parse(rec["pane"])["server"]
    return ["rex", "--autostart=false", "-S", server, "kill", session_of(server, rec["terminal"])]


def sweep(endpoint):
    """In muster's own sessions only: close each block whose program ended, which Rex still lists, and in a run's session
    each restored shell; then end each session with no block left. Best effort: a failure is logged."""
    try:
        found, host = sessions(endpoint), host_of(endpoint)
    except core.CommandError as error:
        return core.log("rex", f"sweep failed: {error}")
    for session_id, label in found.items():
        if not ours(label):
            continue
        try:
            named = block_labels(endpoint, session_id)
            for block_id in blocks(endpoint, session_id, host=host):
                done = native(endpoint, "block", "call", "-b", block_id, "process")
                if done[0] == 3:  # already gone
                    continue
                child = answer(done, "block process", running)
                # A run's own block keeps the run's name over a restart of Rex, and its restored shell is a leftover. A
                # block that a person split beside the agent is labelled `shell`: it is theirs and stays.
                if child is None or (RUN.fullmatch(label) and named.get(block_id) != "shell"
                                     and restored_shell(child[0], processes())):
                    native(endpoint, "block", "close", block_id)
            if not blocks(endpoint, session_id, every=True):
                if native(endpoint, "kill", session_id)[0] not in (0, 3):  # 3: already ended
                    core.log("rex", f"could not end the empty session {label}")
        except core.CommandError as error:
            core.log("rex", f"sweep failed for {label}: {error}")


def close_tab(address):
    proof = parse(address)
    if pane(address) is not None:
        native(proof["server"], "block", "close", proof["block_id"])
        if pane(address) is not None:  # absence is the proof, not the exit status of the close
            raise NotReady("rex: block is still present")
    if exited(proof):
        native(proof["server"], "block", "close", proof["block_id"])
        if native(proof["server"], "block", "inspect", proof["block_id"], "--json")[0] != 3:
            raise NotReady("rex: block is still present")
    sweep(proof["server"])


def remove_argv(workspace, path, force):
    if os.path.realpath(workspace) != os.path.realpath(path):
        raise NotReady("rex: checkout identity changed")
    common = core.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    return ["git", "-C", common, "worktree", "remove", *(["--force"] if force else []), path]
