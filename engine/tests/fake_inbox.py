"""The agent inbox of a fake world's agent (tests/fake_herdr.py and the worlds built on it): the stand-in for the reader
that pi and omp load as an extension and Claude as a hooks module. conftest installs it for every test; it answers only
for the world serve() names, and only when the folder has no real ready.json, so a test with a real reader on real
files (FileAgent, or its own) talks to that reader."""

import json
import os
import threading
from pathlib import Path

import muster.agent_inbox as agent_inbox

world = None  # the fake world of this test; its agents of world.kind read an inbox when the kind is in world.reads


def serve(made, reads=("claude",)):
    global world
    world, made.reads, made.readers, made.commands = made, reads, {}, []


def started(made, where, words):
    """An agent started in where (a pane, a terminal) with these env words reads the inbox they name."""
    outbox = next((w.split("=", 1)[1].rstrip(";") for w in words if w.startswith("MUSTER_OUTBOX=")), None)  # export …; exec …
    if outbox:
        made.readers[outbox] = where


def install(monkeypatch):
    """agent_inbox.ready and send answer for the agents of the current world (conftest, before every test)."""
    global world
    world = None
    real_ready, real_send = agent_inbox.ready, agent_inbox.send

    def ours(out_dir):
        return (world is not None and world.kind in world.reads and not (Path(out_dir) / "ready.json").exists()
                and str(out_dir) in world.readers and world.reading(world.readers[str(out_dir)]))

    def ready(out_dir, wait=0.0):
        return {"pid": os.getpid()} if ours(out_dir) else real_ready(out_dir, wait)

    def send(in_dir, out_dir, op, **kw):
        if not ours(out_dir):
            return real_send(in_dir, out_dir, op, **kw)
        assert in_dir and out_dir
        text, where = kw.get("text"), world.readers[str(out_dir)]
        if op in ("start", "follow_up", "steer") and (
                not isinstance(text, str) or not 1 <= agent_inbox.size(text) <= agent_inbox.MAX_TEXT):
            raise ValueError(f"{op} needs a text of 1 to {agent_inbox.MAX_TEXT} characters")
        argv = ["inbox", op, where, *([text] if text else [])]  # as a command of the world: its crash points apply
        if getattr(world, "crash", None) and world.crash(argv):
            raise KeyboardInterrupt
        world.calls.append(argv)
        world.commands.append((op, kw.get("origin"), text))
        if op in ("start", "follow_up", "steer"):
            outcome = world.take(where, text)
        elif op == "inspect":
            outcome = "ok", {"ok": True, "state": "busy" if world.busy(where) else "idle", "turn": 1, "waiting": None}
        else:
            outcome = "ok", {"ok": True}
        if getattr(world, "crash_after", None) and world.crash_after(argv):
            world.crash_after = None
            raise KeyboardInterrupt
        return outcome

    monkeypatch.setattr(agent_inbox, "ready", ready)
    monkeypatch.setattr(agent_inbox, "send", send)


def wire(made):
    """Every kind of the world that has an inbox reads it, not only Claude; made.commands holds each (op, origin, text)."""
    serve(made, ("claude", "pi", "omp"))


class FileAgent:
    """The real files: ready.json, then answer (None: no answer) to every command, after seen(text)."""

    def __init__(self, directory, seen=None, answer=None, kind="pi"):
        self.dirs = agent_inbox.for_launch(directory, 0, unwalled_reader=kind == "claude")
        self.commands, self.over = [], threading.Event()
        (self.dirs[1] / "ready.json").write_text(json.dumps({"kind": kind, "session": "s1", "pid": os.getpid(),
                                                             "started": None}))
        self.thread = threading.Thread(target=self.run, args=(seen, answer), daemon=True)
        self.thread.start()

    def run(self, seen, answer):
        taken = set()
        while not self.over.wait(0.01):
            for path in set(self.dirs[0].glob("*.json")) - taken:
                taken.add(path)
                command = json.loads(path.read_text())
                self.commands.append({k: v for k, v in command.items() if k != "id"})
                if seen:
                    seen(command["text"])
                if answer:
                    tmp = self.dirs[1] / f"{path.name}.tmp"
                    tmp.write_text(json.dumps(answer))
                    tmp.rename(self.dirs[1] / path.name)

    def close(self):
        self.over.set()
        self.thread.join()
