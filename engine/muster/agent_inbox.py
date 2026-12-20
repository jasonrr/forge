"""The sender of the agent inbox (pi and omp): one command file in, one answer file out. The wire is in
tests/contract/inbox/README.md. The forge side has its own copy (multiplexers/harness.py); neither imports the other.
Trust: IN carries authority, OUT only the agent's own claim (in a role the agent can write it)."""
import json
import os
import re
import secrets
import stat
import time
from pathlib import Path

KINDS = ("pi", "omp")
OPS = {kind: ("start", "follow_up", "steer", "interrupt", "inspect") for kind in KINDS}
ALL_OPS = ("start", "follow_up", "steer", "interrupt", "inspect", "approve")
ORIGINS = ("human", "worker", "coordinator")
MAX_ANSWER = 65536
MAX_TEXT = 65536  # characters of a message
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def for_launch(run_dir, n):
    """The inbox (the wall lets a role read it, never write it) and the outbox (in the role's cache) of session n."""
    inbox, outbox = Path(run_dir) / f"inbox-{n}", Path(run_dir) / "cache" / f"outbox-{n}"
    if outbox.is_symlink():  # an earlier session of this role could have put a link here, and chmod follows it
        outbox.unlink()
    for folder in (inbox, outbox.parent, outbox):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder.chmod(0o700)
    return inbox, outbox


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


def usable(record):
    return bool(record.get("inbox") and record.get("outbox") and ready(record["outbox"]) is not None)


def send(in_dir, out_dir, op, *, origin=None, text=None, turn=None, session=None, wait=10.0):
    """One command into the inbox and its answer: ('ok', answer), ('refused', reason) or ('uncertain', 'no answer').
    Never resends."""
    if op not in ALL_OPS:
        raise ValueError(f"unknown op {op!r}")
    if op in ("start", "follow_up", "steer"):
        if origin not in ORIGINS:
            raise ValueError(f"{op} needs an origin: one of {ORIGINS}")
        if not isinstance(text, str) or not 1 <= len(text) <= MAX_TEXT:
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
    return "refused", CONTROL.sub(" ", str(answer.get("refused", "refused")))[:200]  # only the agent's own words
