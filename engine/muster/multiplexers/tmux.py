"""tmux panes are addressed by socket, server and process incarnation, never a title."""

import json
import os
import re
import secrets
import shlex
import shutil
import sys
import time
from pathlib import Path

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
    sandboxed,
    under,
)
from .herdr import wrapped_role

NAME = "tmux"
worktree_path = herdr_core.worktree_path
worktrees = herdr_core.worktrees
create_worktree = herdr_core.create_worktree
open_worktree = herdr_core.open_worktree
PROC = Path("/proc")
FIELDS = ("socket", "server_pid", "server_started", "pane_id", "pid", "started")
# (kind, mode) routes with live evidence in tests/contract/launch/gate.json. Cut test: without this gate, enabling one proven kind would open every unproven kind.
PROVEN = frozenset({("claude", "plain"), ("codex", "plain"), ("pi", "plain"), ("omp", "plain"),
                    ("claude", "role"), ("codex", "role"), ("pi", "role"), ("omp", "role")})  # mode: plain or role (the brief as the start argument), queue (a message to a running agent)


def proven(kind, mode):
    return (kind, mode) in PROVEN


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


def server_gone(proof):
    if not proof:
        return False
    started = track.start_time(proof["server_pid"])
    if started is not None:
        return started != proof["server_started"]
    try:
        return proof["server_pid"] not in processes()
    except (core.CommandError, OSError):
        return False


def pane_ids(socket, proof=None):
    try:
        output = native(socket, "list-panes", "-a", "-F", "#{pid}\t#{pane_id}")
    except Unknown:
        if server_gone(proof):
            return []
        raise
    if not output:
        if proof and not server_gone(proof):
            raise Unknown("tmux: empty server observation")
        return []
    rows = [line.split("\t") for line in output.split("\n")]
    if any(len(row) != 2 or not row[0].isdecimal() or int(row[0]) <= 0 or not valid_id(row[1]) for row in rows):
        raise Unknown("tmux: malformed pane list")
    servers = {row[0] for row in rows}
    if len(servers) != 1:
        raise Unknown("tmux: conflicting server identities")
    if proof:
        if int(next(iter(servers))) != proof["server_pid"]:
            raise Unknown("tmux: server identity changed")
        started = track.start_time(proof["server_pid"])
        if started != proof["server_started"]:
            raise Unknown("tmux: server identity unavailable or changed")
    return list(dict.fromkeys(row[1] for row in rows))


def field(socket, pane_id, fmt):
    if not valid_id(pane_id):
        raise Unknown("tmux: invalid pane target")
    return native(socket, "display-message", "-p", "-t", pane_id, "-F", fmt)


def observe(socket, pane_id, *, proof=None, _retry=True):
    if not valid_id(pane_id):
        raise Unknown("tmux: invalid pane target")
    fmt = "\t".join(("#{pid}", "#{pane_id}", "#{pane_pid}", "#{pane_dead}",
                     "#{pane_tty}", "#{pane_start_path}", "#{pane_current_path}",
                     "#{@muster-name}", "#{@muster-origin}"))
    # Nonmatching panes carry server identity when the requested pane has gone.
    fmt = f"#{{?#{{==:#{{pane_id}},{pane_id}}},{fmt},S\t#{{pid}}}}"
    try:
        output = native(socket, "list-panes", "-a", "-F", fmt)
    except Unknown:
        if server_gone(proof):
            return None
        raise
    if not output:
        if server_gone(proof):
            return None
        raise Unknown("tmux: empty server observation")
    rows = set(output.split("\n"))
    matched = []
    servers = set()
    for line in rows:
        fields = line.split("\t")
        if len(fields) == 2 and fields[0] == "S":
            servers.add(fields[1])
        elif len(fields) == 9 and fields[1] == pane_id:
            servers.add(fields[0])
            matched.append(fields)
        else:
            raise Unknown("tmux: malformed pane observation")
    if len(servers) != 1 or len(matched) > 1:
        raise Unknown("tmux: conflicting pane observations")
    server = next(iter(servers))
    if not server.isdecimal() or int(server) <= 0:
        raise Unknown("tmux: malformed server identity")
    if proof:
        if int(server) != proof["server_pid"]:
            return None
        started = track.start_time(int(server))
        if started is None:
            if _retry:
                return observe(socket, pane_id, proof=proof, _retry=False)
            raise Unknown("tmux: server identity unavailable")
        if started != proof["server_started"]:
            return None
    if not matched:
        return None
    server, target, pid, dead, tty, start, cwd, name, origin = matched[0]
    if dead not in ("0", "1"):
        raise Unknown("tmux: unexpected pane identity")
    if dead == "1":
        return None
    try:
        server, pid = int(server), int(pid)
    except ValueError:
        raise Unknown("tmux: malformed process identity") from None
    current = {"socket": socket, "pane_id": pane_id, "server_pid": server,
               "server_started": track.start_time(server), "pid": pid, "started": track.start_time(pid)}
    if not current["server_started"] or not current["started"]:
        if _retry:
            return observe(socket, pane_id, proof=proof, _retry=False)
        raise Unknown("tmux: process identity unavailable")
    key(current)
    if proof is not None and current != proof:
        return None
    row = {**current, "terminal_id": tty, "workspace_id": start, "cwd": cwd,
           "name": name, "origin": origin}
    if not all(Path(row[field]).is_absolute() for field in ("terminal_id", "cwd", "workspace_id")):
        raise Unknown("tmux: incomplete pane observation")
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


def guarded_send(address, text, *, expected_agent):
    from .orca import foreground_pids

    proof = parse(address)
    row = live(address)
    table = processes()
    kind_name = (expected_agent or {}).get('agent')
    if (kind_name not in ('claude', 'codex', 'pi', 'omp')
            or (expected_agent or {}).get('terminal') != proof
            or row['pid'] not in table
            or not runs(table[row['pid']][1].split(), kind_name)
            or foreground_pids(row['pid'], table) != [row['pid']]):
        raise Refused('tmux: direct foreground agent ownership is not proven')
    condition = (f"#{{&&:#{{==:#{{pid}},{proof['server_pid']}}},"
                 f"#{{&&:#{{==:#{{pane_id}},{proof['pane_id']}}},"
                 f"#{{&&:#{{==:#{{pane_pid}},{proof['pid']}}},"
                 "#{==:#{synchronize-panes},0}}}}}")
    target = proof['pane_id']
    def write(command):
        return native(proof['socket'], 'if-shell', '-F', '-t', target, condition,
                      f'{command} ; display-message -p muster-sent', 'display-message -p muster-refused')
    try:
        result = write(f'send-keys -l -t {target} -- {shlex.quote(text)}')
    except Unknown:
        raise core.CommandError('tmux: literal delivery is uncertain') from None
    if result == 'muster-refused':
        raise Unknown('tmux: pane changed or synchronized; nothing sent')
    if result != 'muster-sent':
        raise core.CommandError('tmux: literal delivery is uncertain')
    try:
        result = write(f'send-keys -t {target} Enter')
    except Unknown:
        raise core.CommandError('tmux: submit delivery is uncertain') from None
    if result != 'muster-sent':
        raise core.CommandError('tmux: submit delivery is uncertain')


def no_dialog(address, expected_agent):
    """Whether the recorded events of the one Full access session of exactly this process say that its turn ended and
    no question or permission request is open. tmux itself shows no dialog, so anything less is False: a working
    session can hide a dialog (track.REPLY)."""
    kind_name, terminal = expected_agent["agent"], expected_agent.get("terminal") or {}
    try:
        found = [(run, saved) for card, run in track.records() for saved in track.sessions(card)
                 if saved.get("address") == {"multiplexer": NAME, "pane": address}
                 and not saved.get("gone") and not saved.get("ended")]
        if len(found) != 1:
            return False
        run, saved = found[0]
        owner = saved.get("native_owner") or {}
        if (saved.get("agent") != kind_name or not saved.get("session") or not owner.get("pid")
                or (owner["pid"], owner.get("started")) != (terminal.get("pid"), terminal.get("started"))):
            return False
        target = track.reply_to(run, time.time(), session=saved["session"])
    except (core.CommandError, OSError, ValueError, KeyError, TypeError):
        return False
    return bool(target) and target.get("session") == saved["session"] and target.get("state") == "stopped"


def send_message(address, text, expected_agent, unproven):
    if not proven((expected_agent or {}).get("agent"), "queue"):
        raise Refused(unproven)
    if not no_dialog(address, expected_agent):
        raise Refused("tmux: cannot prove that no dialog is open; nothing sent")
    guarded_send(address, text, expected_agent=expected_agent)


def prompt(pane, text, *, expected_agent=None):
    send_message(pane, text, expected_agent, 'tmux: agent readiness and delivery are not yet proven')
    return "working"


def queue(pane, text, *, expected_agent=None):
    send_message(pane, text, expected_agent, 'tmux: queue acceptance is not yet proven')


def kind(row):
    table = processes()
    root = row["pid"]
    if root not in table:
        address = row["pane_id"] if row["pane_id"].startswith("tmux:") else key(row)
        if pane(address) is None:
            raise NotReady("tmux: pane process gone")
        raise Unknown("tmux: pane process unavailable")
    observed = [(root, 0, table[root][1]), *under(root, table)]
    if any(codex_server(command) and not codex_server_child(pid, table) for pid, _, command in observed):
        return "unknown"  # codex.start before its screen runs, or a server of no Codex screen
    inner = next((found for name in ("pi", "omp") if (found := role_agent(root, name, table))), None)
    candidates = [kind for pid, _, command in observed for kind in ("claude", "codex", "pi", "omp")
                  if runs(command.split(), kind) and not (inner and pid == root) and not codex_file_helper(pid, table)
                  and not codex_server_child(pid, table)]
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


def agent(target, *, workspace=None, creation=None, startup=False):
    if workspace is not None:
        matches = [row for row in panes(workspace) if row["name"] == target]
        if len(matches) > 1:
            raise Unknown("tmux: ambiguous launch title")
        row = matches[0] if matches else None
    else:
        row = pane(target)
    if row is None:
        if startup:
            raise NotReady("tmux: pane is gone")
        return None
    try:
        found = kind(row)
    except NotReady:
        if startup:
            raise
        return None
    if found == "unknown":
        raise Unknown("tmux: agent ownership unknown")
    if found is None:
        return None
    return {**row, "agent": found, "agent_status": "unknown", "foreground_cwd": row["cwd"],
            "state_change_seq": None, "completion_seq": None, "terminal": terminal_identity(row)}



def role_agent(root, kind, table):
    """The agent's pid when root is the sandbox wrapper of a pi or omp role and the agent is its one child."""
    children = [(pid, command) for pid, depth, command in under(root, table) if depth == 1]
    if (len(children) == 1 and sandboxed(table[root][1].split(), kind) and runs(children[0][1].split(), kind)
            and not sandboxed(children[0][1].split(), kind)):
        return children[0][0]
    return None


def track_owner(address, kind, reporter=None, *, role=False):
    """role: a pi or omp role, whose agent must be the one child of the sandbox wrapper that is the pane's process."""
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



def server_sockets(pid):
    try:
        if sys.platform == "linux":
            inodes = {entry.readlink().name[8:-1] for entry in (PROC / str(pid) / "fd").iterdir()
                      if entry.is_symlink() and str(entry.readlink()).startswith("socket:[")}
            return [parts[7] for line in (PROC / "net/unix").read_text().splitlines()
                    if len(parts := line.split(None, 7)) == 8 and parts[6] in inodes and parts[7].startswith("/")]
        lines = core.run(["lsof", "-a", "-U", "-p", str(pid), "-Fn"]).splitlines()
    except (core.CommandError, OSError):
        return []
    return [line[1:] for line in lines if line.startswith("n/")]


def discover(kind, reporter):
    native_address = os.environ.get("TMUX", "").rsplit(",", 2)
    pane_id = os.environ.get("TMUX_PANE", "")
    if len(native_address) == 3 and native_address[1].isdecimal() and valid_id(pane_id):
        try:
            row = observe(native_address[0], pane_id)
            if row and row["server_pid"] == int(native_address[1]) and row["pane_id"] == pane_id:
                address = key(row)
                if track_owner(address, kind, reporter):
                    return address
        except Unknown:
            pass
    table = processes()
    current = reporter
    servers = []
    seen = set()
    while current in table and current not in seen and current > 1 and len(seen) < 64:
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


def recover_direct(rec):
    intent = rec.get("tmux_intent") or {}
    if not rec.get("pane") or not rec.get("terminal"):
        session = intent.get("session")
        target = f" {session}" if isinstance(session, str) and re.fullmatch(r"muster-[a-f0-9]+", session) else ""
        raise Unknown(f"tmux: uncertain creation; inspect the original session{target} before recovering")
    row = live(rec["pane"])
    if (terminal_identity(row) != rec["terminal"] or row["socket"] != intent.get("socket")
            or row["name"] != rec["name"] or row["workspace_id"] != rec["path"]
            or row["cwd"] != rec["path"]):
        raise Unknown("tmux: recorded launch identity or checkout changed")
    pane_id = parse(rec["pane"])["pane_id"]
    verify_origin({**row, "pane_id": pane_id})
    session = intent.get("session", "")
    if not re.fullmatch(r"muster-[a-f0-9]+", session) or native(
            row["socket"], "list-panes", "-t", f"={session}:", "-F", "#{pane_id}").splitlines() != [pane_id]:
        raise Unknown("tmux: recorded launch intent changed")
    if kind(row) != core.kind_of(rec) or not track_owner(rec["pane"], core.kind_of(rec), role=wrapped_role(rec)):
        raise Unknown("tmux: original foreground agent cannot be proven")
    return row


def verify_origin(row):
    expected = f"{row['server_pid']}/{row['pane_id']}/{row['pid']}"
    if row["origin"] != expected:
        raise Unknown("tmux: launch origin does not match the observed process")


def analysis_check(rec):
    row = pane(rec["pane"])
    if not row or row["workspace_id"] != rec["workspace"]:
        raise NotReady("tmux: original analysis pane is gone or in another checkout")


def analysis_start(rec):
    from .orca import foreground_pids

    row = live(rec["pane"])
    table = processes()
    if (row["workspace_id"] != rec["workspace"] or row["cwd"] != rec["cwd"]
            or row["pid"] not in table or program(table[row["pid"]][1]) not in SHELLS
            or under(row["pid"], table) or foreground_pids(row["pid"], table) != [row["pid"]]):
        raise Refused("tmux: analysis shell ownership is not proven")
    proof = parse(rec["pane"])
    verify_origin({**row, "pane_id": proof["pane_id"]})
    if live(rec["pane"]) is None:
        raise Unknown("tmux: analysis pane changed")
    target = proof["pane_id"]
    condition = (f"#{{&&:#{{==:#{{pid}},{proof['server_pid']}}},"
                 f"#{{&&:#{{==:#{{pane_id}},{target}}},"
                 f"#{{&&:#{{==:#{{pane_pid}},{proof['pid']}}},"
                 "#{==:#{synchronize-panes},0}}}}}")
    claude = shutil.which("claude")
    if not claude:
        raise NotReady("tmux: claude executable not found")
    command = (f"respawn-pane -k -t {target} -- env {shlex.quote(claude)} ; "
               f"set-option -pF -t {target} @muster-origin '#{{pid}}/#{{pane_id}}/#{{pane_pid}}' ; "
               "display-message -p muster-started")
    result = native(proof["socket"], "if-shell", "-F", "-t", target, condition,
                    command, "display-message -p muster-refused")
    if result != "muster-started":
        raise Unknown("tmux: analysis startup was refused or uncertain")
    new = observe(proof["socket"], target)
    if (not new or new["server_pid"] != proof["server_pid"]
            or new["server_started"] != proof["server_started"]
            or (new["pid"], new["started"]) == (proof["pid"], proof["started"])
            or new["workspace_id"] != rec["workspace"] or new["cwd"] != rec["cwd"]):
        raise Unknown("tmux: new analysis process cannot be proven")
    verify_origin(new)
    deadline = time.monotonic() + 5
    while not (kind(new) == "claude" and track_owner(key(new), "claude")):  # env may not have become claude yet
        if time.monotonic() >= deadline:
            raise Unknown("tmux: new analysis agent cannot be proven")
        time.sleep(0.05)
    return key(new)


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
    return {"workspace": cwd, "terminal": session, "pane": address}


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
    if analysis_gone({"pane": address}) is not True:
        raise NotReady("tmux: pane is still present")


def remove_argv(workspace, path, force):
    if os.path.realpath(workspace) != os.path.realpath(path):
        raise NotReady("tmux: checkout identity changed")
    common = core.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    return ["git", "-C", common, "worktree", "remove", *(["--force"] if force else []), path]
