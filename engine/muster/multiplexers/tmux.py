"""tmux panes are addressed by socket, server and process incarnation, never a title."""

import json
import os
import re
from pathlib import Path

from .. import core, track
from . import SHELLS, Unknown, herdr_core, processes, program, runs, under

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


def panes(workspace):
    socket = socket_path()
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


def session(rec, *, recheck=False):
    try:
        row = pane(rec["pane"])
    except Unknown:
        return None, None
    return (True, terminal_identity(row)) if row else (False, None)
