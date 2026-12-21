"""The sender of the agent inbox (pi, omp and claude) and the one seam for every kind (deliver: codex by its server): one
command file in, one answer file out. The wire is in
tests/contract/inbox/README.md. The forge side has its own copy (multiplexers/harness.py); neither imports the other.
Trust: IN carries authority, OUT only the agent's own claim (a pi or omp role can write its own OUT; a Claude role's OUT is outside its wall)."""
import json
import os
import re
import secrets
import shutil
import stat
import time
from pathlib import Path

from . import core

KINDS = ("pi", "omp", "claude")
OPS = {kind: ("start", "follow_up", "steer", "interrupt", "inspect") for kind in KINDS}
ALL_OPS = ("start", "follow_up", "steer", "interrupt", "inspect", "approve")
TAKES = (*KINDS, "codex")  # every kind that takes a message with no typed input: KINDS by a file inbox, codex by its server
ORIGINS = ("human", "worker", "coordinator")
MAX_ANSWER = 65536
MAX_TEXT = 65536  # characters of a message, as size counts them
NO_SERVER = "this Codex was started without its server: only a message reaches it, after its turn"


def size(text):
    """The length of a text as the reader counts it (JavaScript: an emoji is two)."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def for_launch(run_dir, n, fresh=False, *, unwalled_reader=False):
    """The inbox (never in a role's writes) and the outbox of session n. pi and omp read it inside the role's wall, so
    their outbox is in the role's cache. Claude's reader runs in the claude process, outside the wall (unwalled_reader):
    its outbox is beside the inbox in the run folder, which the role can neither read nor write. In the cache the
    walled agent could plant a link there and make the unwalled reader write through it to any file of the person."""
    run = Path(run_dir)
    inbox, outbox = run / f"inbox-{n}", run / f"outbox-{n}" if unwalled_reader else run / "cache" / f"outbox-{n}"
    # An earlier session of this run can write the cache: a link, a file or a ready.json of its own here would misdirect
    # or block session n. fresh: no agent of session n ran yet, so nothing in its outbox is its own.
    if outbox.is_symlink() or (outbox.exists() and not outbox.is_dir()):
        outbox.unlink()
    elif fresh:
        shutil.rmtree(outbox, ignore_errors=True)
    for folder in (inbox, outbox.parent, outbox):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder.chmod(0o700)
    return inbox, outbox


def paths(settings, kind, fresh=False):
    """(inbox, outbox, n) of a session of kind, made (for_launch): n is the number in settings-N.json, the run folder
    is that file's parent."""
    found = re.search(r"(\d+)$", Path(settings).stem)  # an unnumbered settings.json (a run's first session) is 0
    n = int(found.group(1)) if found else 0
    return (*for_launch(Path(settings).parent, n, fresh, unwalled_reader=kind == "claude"), n)


def env(inbox):
    """The reader's pairs for (inbox, outbox, ...), none for no inbox."""
    return [f"MUSTER_INBOX={inbox[0]}", f"MUSTER_OUTBOX={inbox[1]}"] if inbox else []


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:  # EPERM: the process exists
        return True
    return True


def read(path):
    """The JSON object in a file of OUT, or None. In a role the walled agent writes OUT, so the file is hostile: no link
    is followed, a FIFO never blocks the engine, and the size is capped (as events.drain does)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with open(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            row = json.loads(handle.read(MAX_ANSWER))
    except (OSError, ValueError, RecursionError):
        return None
    return row if isinstance(row, dict) else None


def ready(out_dir, wait=0.0):
    """The parsed ready.json once it exists and its pid and start text check out; None otherwise. One file read and at
    most one ps call per look."""
    from . import track  # lazy: track imports this package's modules
    end = time.monotonic() + wait
    while True:
        row = read(Path(out_dir) / "ready.json") or {}
        pid, started = row.get("pid"), row.get("started", "")
        if type(pid) is int and 1 < pid < 2**31 and alive(pid) and (started is None or track.start_time(pid) == started):
            return row
        if time.monotonic() >= end:
            return None
        time.sleep(0.1)


def served(server):
    """Whether server ({socket, pid, started}: a Codex launch's or session's) is Codex's own server under a live Codex
    screen now (multiplexers.codex_server_child). A server whose screen ended while the pane's shell stayed lives on with
    parent 1 and its socket (live 2026-12-21): it is no inbox. The client checks the start time at its connection."""
    from . import multiplexers  # lazy, as track is in ready

    pid = server.get("pid") if isinstance(server, dict) else None
    if type(pid) is not int:
        return False
    table = multiplexers.processes()
    return pid in table and multiplexers.codex_server_child(pid, table)


def usable(record, kind=None):
    """Whether the agent of record takes a message now. A file inbox: its reader is ready. kind "codex": its server is
    the child of its live screen (served), or, started by hand (no "codex" key), it has a thread for codex queue."""
    if kind == "codex":
        server = record.get("codex")
        return bool(record.get("session")) if server is None else served(server)
    return bool(record.get("inbox") and record.get("outbox") and ready(record["outbox"]) is not None)


def send(in_dir, out_dir, op, *, origin=None, text=None, turn=None, session=None, wait=10.0):
    """One command into the inbox and its answer: ('ok', answer), ('refused', reason) or ('uncertain', 'no answer').
    Never resends."""
    if op not in ALL_OPS:
        raise ValueError(f"unknown op {op!r}")
    if op in ("start", "follow_up", "steer"):
        if origin not in ORIGINS:
            raise ValueError(f"{op} needs an origin: one of {ORIGINS}")
        if not isinstance(text, str) or not 1 <= size(text) <= MAX_TEXT:
            raise ValueError(f"{op} needs a text of 1 to {MAX_TEXT} characters")
    elif op == "interrupt" and type(turn) is not int:
        raise ValueError("interrupt needs a turn")
    if ready(out_dir) is None:
        return "refused", "no live agent at this inbox"
    ident = f"{int(time.time() * 1000):013d}-{secrets.token_hex(4)}"
    body = {"id": ident, "op": op, "origin": origin, "text": text, "turn": turn, "session": session}
    body = {key: value for key, value in body.items() if value is not None}
    command, answer_file = Path(in_dir) / f"{ident}.json", Path(out_dir) / f"{ident}.json"
    try:
        tmp = command.with_name(command.name + ".tmp")
        tmp.write_text(json.dumps(body))
        tmp.rename(command)
    except OSError:
        return "refused", "no live agent at this inbox"
    end = time.monotonic() + wait
    while (answer := read(answer_file)) is None and time.monotonic() < end:
        time.sleep(0.1)
    for path in (command, answer_file):  # the command first, then the answer
        try:
            path.unlink()
        except OSError:
            pass
    if answer is None or type(answer.get("ok")) is not bool:
        return "uncertain", "no answer"
    if answer["ok"]:
        return "ok", answer
    return "refused", core.display(" ".join(str(answer.get("refused", "refused")).split()))[:200]  # only the agent's own words


def deliver(kind, record, op, *, origin=None, text=None, turn=None, session=None, answer=None, wait=10.0):
    """One operation to the agent of record, the way its kind takes it; answers as send does. codex: its server, by
    muster/codex_server.py, at record["codex"] (socket, pid, started) and the thread session, else record["codex"]
    ["thread"] (a launch), else record["session"] (a session file). A Codex started by hand has no "codex" key; the
    client takes start and follow_up for it by codex queue and refuses the rest with why. approve: text is the exact
    command the person was shown, answer allow or deny; no approval id reaches the engine. Every other kind: its file
    inbox (send)."""
    if kind != "codex":
        return send(record.get("inbox"), record.get("outbox"), op, origin=origin, text=text, turn=turn, session=session,
                    wait=wait)
    try:
        from . import codex_server  # lazy: it imports this module, and an install without websockets fails here
    except ImportError:
        return "refused", "this muster has no websockets package: install muster again"
    server = record.get("codex")
    thread = session or (server or {}).get("thread") or record.get("session")
    if not thread or (server is not None and not served(server)):
        return "refused", codex_server.NO_AGENT
    server = server or {}
    address = {"socket": server.get("socket"), "pid": server.get("pid"), "started": server.get("started"),
               "thread": thread}
    if op == "inspect":
        return codex_server.inspect(address)
    if op == "interrupt":
        return codex_server.interrupt(address, turn)
    if op == "approve":
        return codex_server.approve(address, None, text, answer, origin)
    if op in ("start", "follow_up", "steer"):
        return getattr(codex_server, op)(address, text, origin)
    raise ValueError(f"unknown op {op!r}")
