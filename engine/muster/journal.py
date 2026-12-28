"""A run's journal: one JSON line for each change of a stored mark or of the row state.

Nothing reads it to show state: it is a record for people and for tests. A write that fails is dropped, so a hook or
the sweep never fails because of it."""

import json
import os
import time

from . import runs

NAME = "journal.jsonl"
TAIL = 64 * 1024


def write(card, kind, at=None, **facts):
    """Append one line. One write to a file opened for appending: no lock and no read first."""
    try:
        line = json.dumps({"kind": kind, "at": time.time() if at is None else at, **facts}) + "\n"
        fd = os.open(runs.run_dir(card) / NAME, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
    except (OSError, TypeError, ValueError):
        pass


def last(card, kind):
    """The newest line of this kind in the last TAIL bytes, or None."""
    try:
        with open(runs.run_dir(card) / NAME, "rb") as file:
            size = file.seek(0, os.SEEK_END)
            file.seek(max(0, size - TAIL))
            data = file.read()
    except OSError:
        return None
    for raw in reversed(data.splitlines()):
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("kind") == kind:
            return record
    return None
