"""tmux panes are addressed by socket, server and process incarnation, never a title."""

import json
import os
import re
import secrets
from pathlib import Path

from .. import core, track
from . import SHELLS, NotReady, Unknown, herdr_core, processes, program, runs, under

NAME = "tmux"
worktree_path = herdr_core.worktree_path
worktrees = herdr_core.worktrees
create_worktree = herdr_core.create_worktree
open_worktree = herdr_core.open_worktree
FIELDS = ("socket", "server_pid", "server_started", "pane_id", "pid", "started")


def socket_path():
    inherited = os.environ.get("TMUX")
    if inherited:
        return inherited.rsplit(",", 2)[0]
    return str(Path(os.environ.get("TMUX_TMPDIR", "/tmp")) / f"tmux-{os.getuid()}" / "default")


def valid_id(pane_id):
    return isinstance(pane_id, str) and re.fullmatch(r"%[0-9]+", pane_id)


def key(row):
    proof = {field: row.get(field) for field in FIELDS}
    if (not isinstance(proof["socket"], str) or not Path(proof["socket"]).is_absolute()
            or "\0" in proof["socket"] or not valid_id(proof["pane_id"])
            or any(type(proof[field]) is not int or proof[field] <= 0 for field in ("pid", "server_pid"))
            or any(not isinstance(proof[field], str) or not proof[field] for field in ("started", "server_started"))):
        raise Unknown("tmux: invalid pane address")
    return "tmux:" + json.dumps(proof, separators=(",", ":"))


def parse(address):
    try:
        row = json.loads(address.removeprefix("tmux:"))
        if address.startswith("tmux:") and isinstance(row, dict) and set(row) == set(FIELDS):
            key(row)
            return row
    except (AttributeError, TypeError, ValueError):
        pass
    raise Unknown("tmux: invalid pane address")


def native(socket, *args):
    if not isinstance(socket, str) or not Path(socket).is_absolute() or "\0" in socket:
        raise Unknown("tmux: invalid socket")
    try:
        return core.run(["tmux", "-S", socket, "-f", "/dev/null", *args], timeout=10,
                        keep_newlines=True).removesuffix("\n")
    except (core.CommandError, OSError) as error:
        raise Unknown("tmux: native observation failed") from error


def pane_ids(socket, proof=None):
    try:
        output = native(socket, "list-panes", "-a", "-F", "#{pane_id}")
    except Unknown as error:
        cause = error.__cause__
        if isinstance(cause, core.CommandError):
            no_server = cause.stderr.strip() == f"no server running on {socket}"
            missing_socket = not os.path.lexists(socket) and "No such file or directory" in cause.stderr
            original_gone = proof and track.start_time(proof["server_pid"]) != proof["server_started"]
            if (no_server or missing_socket) and (original_gone or not os.path.lexists(socket)):
                return []
        raise
    ids = output.splitlines()
    if any(not valid_id(value) for value in ids):
        raise Unknown("tmux: malformed pane list")
    return list(dict.fromkeys(ids))


def field(socket, pane_id, fmt):
    if not valid_id(pane_id):
        raise Unknown("tmux: invalid pane target")
    return native(socket, "display-message", "-p", "-t", pane_id, "-F", fmt)


def incarnation(socket, pane_id):
    try:
        target, server, pid, dead = field(socket, pane_id, "#{pane_id}\t#{pid}\t#{pane_pid}\t#{pane_dead}").split("\t")
    except ValueError:
        raise Unknown("tmux: malformed pane identity") from None
    if target != pane_id or dead not in ("0", "1"):
        raise Unknown("tmux: unexpected pane identity")
    if dead == "1":
        return None
    try:
        server, pid = int(server), int(pid)
    except ValueError:
        raise Unknown("tmux: malformed process identity") from None
    row = {"socket": socket, "pane_id": pane_id, "server_pid": server, "server_started": track.start_time(server),
           "pid": pid, "started": track.start_time(pid)}
    key(row)
    return row


def observe(socket, pane_id, *, proof=None):
    if not valid_id(pane_id):
        raise Unknown("tmux: invalid pane target")
    if not isinstance(socket, str) or not Path(socket).is_absolute() or "\0" in socket:
        raise Unknown("tmux: invalid socket")
    if pane_id not in pane_ids(socket, proof):
        return None
    current = incarnation(socket, pane_id)
    if current is None or (proof is not None and current != proof):
        return None
    row = {**current, "terminal_id": field(socket, pane_id, "#{pane_tty}"),
           "cwd": field(socket, pane_id, "#{pane_current_path}"),
           "workspace_id": field(socket, pane_id, "#{pane_start_path}"),
           "name": field(socket, pane_id, "#{@muster-name}")}
    if not all(Path(row[field]).is_absolute() for field in ("terminal_id", "cwd", "workspace_id")):
        raise Unknown("tmux: incomplete pane observation")
    if incarnation(socket, pane_id) != current:
        raise Unknown("tmux: pane changed during observation")
    return row


def pane(address):
    proof = parse(address)
    row = observe(proof["socket"], proof["pane_id"], proof=proof)
    if row and key(row) == key(proof):
        return {**row, "pane_id": address}
    return None


def live(address):
    row = pane(address)
    if row is None:
        raise Unknown("tmux: original pane is gone")
    return row


def terminal_identity(row):
    return parse(row["pane_id"]) if row["pane_id"].startswith("tmux:") else parse(key(row))


def same_incarnation(saved, current):
    return saved == current


def kind(row):
    table = processes()
    root = row["pid"]
    if root not in table:
        raise Unknown("tmux: pane process vanished")
    observed = [(root, 0, table[root][1]), *under(root, table)]
    candidates = [kind for _, _, command in observed for kind in ("claude", "codex", "pi", "omp")
                  if runs(command.split(), kind)]
    if len(candidates) == 1:
        return candidates[0]
    return None if len(observed) == 1 and program(table[root][1]) in SHELLS else "unknown"


def panes(workspace, *, socket=None):
    socket = socket or socket_path()
    found = []
    for pane_id in pane_ids(socket):
        row = observe(socket, pane_id)
        if row and os.path.realpath(row["workspace_id"]) == os.path.realpath(workspace):
            found.append({**row, "pane_id": key(row), "agent": kind(row)})
    return found


def agent(target, *, workspace=None, creation=None):
    if workspace is not None:
        matches = [row for row in panes(workspace) if row["name"] == target]
        if len(matches) > 1:
            raise Unknown("tmux: ambiguous launch title")
        row = matches[0] if matches else None
    else:
        row = pane(target)
    if row is None:
        return None
    found = kind(row)
    if found == "unknown":
        raise Unknown("tmux: agent ownership unknown")
    if found is None:
        return None
    if pane(row["pane_id"]) is None:
        raise Unknown("tmux: pane changed during agent observation")
    return {**row, "agent": found, "agent_status": "unknown", "foreground_cwd": row["cwd"],
            "state_change_seq": None, "completion_seq": None, "terminal": terminal_identity(row)}



def track_owner(address, kind, reporter=None):
    from . import track_owner as identify
    from .orca import foreground_pids

    row = live(address)
    table = processes()
    owner = identify(NAME, address, row["pid"], table, kind, reporter,
                     foreground_pids(row["pid"], table))
    return owner if pane(address) is not None else None



def server_sockets(pid):
    try:
        lines = core.run(["lsof", "-a", "-U", "-p", str(pid), "-Fn"]).splitlines()
    except (core.CommandError, OSError):
        return []
    return [line[1:] for line in lines if line.startswith("n/")]


def discover(kind, reporter):
    table = processes()
    current = reporter
    servers = []
    seen = set()
    while current in table and current not in seen and current > 1:
        seen.add(current)
        servers.append(current)
        current = table[current][0]
    matches = []
    for server in servers:
        for socket in server_sockets(server):
            try:
                for pane_id in pane_ids(socket):
                    row = observe(socket, pane_id)
                    if row and row["server_pid"] == server:
                        address = key(row)
                        if track_owner(address, kind, reporter):
                            matches.append(address)
            except Unknown:
                continue
    return matches[0] if len(matches) == 1 else None


def session(rec, *, recheck=False):
    try:
        row = pane(rec["pane"])
    except Unknown:
        return None, None
    return (True, {**terminal_identity(row), "pane": rec["pane"]}) if row else (False, None)


def launch_direct(socket, cwd, argv, *, session=None, name=None):
    options = ["-s", session] if session else []
    command = ["new-session", "-d", *options, "-P", "-F", "#{pane_id}", "-c",
               cwd.replace("#", "##"), *(["env", *argv] if len(argv) == 1 else argv)]
    if session:
        if not re.fullmatch(r"muster-[a-f0-9]+", session) or not isinstance(name, str):
            raise Unknown("tmux: invalid launch intent")
        target = f"={session}:"
        command += [";", "set-option", "-pF", "-t", target, "@muster-origin", "#{pid}/#{pane_id}/#{pane_pid}",
                    ";", "set-option", "-p", "-t", target, "@muster-name", name]
    return native(socket, *command)


def recover_direct(intent):
    raise Unknown("tmux: uncertain creation; inspect the original session before recovering")


def verify_origin(row):
    expected = f"{row['server_pid']}/{row['pane_id']}/{row['pid']}"
    if (field(row["socket"], row["pane_id"], "#{@muster-origin}") != expected
            or incarnation(row["socket"], row["pane_id"]) != {key: row[key] for key in FIELDS}):
        raise Unknown("tmux: launch origin does not match the observed process")


def analysis_check(rec):
    row = pane(rec["pane"])
    if not row or row["workspace_id"] != rec["workspace"]:
        raise NotReady("tmux: original analysis pane is gone or in another checkout")


def open_workspace(cwd, label):
    socket = socket_path()
    session = "muster-" + secrets.token_hex(16)
    shell = os.environ.get("SHELL", "/bin/sh")
    pane_id = launch_direct(socket, cwd, [shell], session=session, name=label)
    row = observe(socket, pane_id)
    if not row or os.path.realpath(row["workspace_id"]) != os.path.realpath(cwd) or row["name"] != label:
        raise Unknown("tmux: cannot prove analysis pane ownership")
    verify_origin(row)
    address = key(row)
    return {"workspace": cwd, "terminal": address, "pane": address}


def analysis_gone(rec):
    proof = parse(rec["pane"])
    if pane(rec["pane"]) is not None:
        return False
    if proof["pane_id"] in pane_ids(proof["socket"], proof):
        raise Unknown("tmux: analysis pane was replaced")
    return True


def quiet(workspace, *, address=None):
    from .orca import cwd_pids

    if not address:
        raise NotReady("tmux: server identity is unknown")
    proof = parse(address)
    ids = pane_ids(proof["socket"], proof)
    if ids:
        server = field(proof["socket"], ids[0], "#{pid}")
        if server != str(proof["server_pid"]) or track.start_time(proof["server_pid"]) != proof["server_started"]:
            raise NotReady("tmux: server identity changed")
    rows = panes(workspace, socket=proof["socket"]) if ids else []
    table = processes()
    seen = []
    for row in rows:
        pid = row.get("pid")
        if (row.get("agent") or pid not in table or program(table[pid][1]) not in SHELLS
                or under(pid, table) or pane(row["pane_id"]) is None):
            raise NotReady("tmux: pane is busy or its activity is unknown")
        seen.append([row["pane_id"], pid])
    if cwd_pids(workspace) - {row["pid"] for row in rows}:
        raise NotReady("tmux: process runs outside a known pane")
    return seen


def close_argv(rec):
    analysis_check(rec)
    proof = parse(rec["pane"])
    condition = f"#{{&&:#{{==:#{{pid}},{proof['server_pid']}}},#{{==:#{{pane_pid}},{proof['pid']}}}}}"
    return ["tmux", "-S", proof["socket"], "-f", "/dev/null", "if-shell", "-F", "-t", proof["pane_id"],
            condition, f"kill-pane -t {proof['pane_id']}"]


def close_tab(address):
    row = live(address)
    args = close_argv({"pane": address, "workspace": row["workspace_id"]})
    core.run(args)


def remove_argv(workspace, path, force):
    if os.path.realpath(workspace) != os.path.realpath(path):
        raise NotReady("tmux: checkout identity changed")
    common = core.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    return ["git", "-C", common, "worktree", "remove", *(["--force"] if force else []), path]
