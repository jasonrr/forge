"""The agent inbox of a fake world's agent (tests/fake_herdr.py and the worlds built on it): the stand-in for the reader
that pi and omp load as an extension and Claude as a hooks module. conftest installs it for every test; it answers only
for the world serve() names, and only when the folder has no real ready.json, so a test with a real reader on real
files (FileAgent, or its own) talks to that reader."""

import functools
import inspect
import json
import os
import re
import threading
from pathlib import Path

import muster.agent_inbox as agent_inbox
import muster.codex_server as codex_server
import muster.launcher as launcher
import muster.runs as runs
from muster.multiplexers import CODEX_START

world = None  # the fake world of this test; its agents of world.kind read an inbox when the kind is in world.reads


def serve(made, reads=("claude", "codex")):
    global world
    world, made.reads, made.readers, made.commands = made, reads, {}, []


def codex_socket(words):
    """The socket that a Codex start line names (codex.start: /bin/sh -c CODEX_START sh <socket> …), or None."""
    return next((words[i + 2] for i, word in enumerate(words[:-2]) if word == CODEX_START), None)


def codex_screen(words):
    """The screen's argv of a Codex start line (what its shell execs once the server listens): the words after
    CODEX_START, "sh", the socket, the log, the count n and the n words of the server. None for any other argv."""
    i = next((i for i, word in enumerate(words) if word == CODEX_START), None)
    return None if i is None else words[i + 5 + int(words[i + 4]):]


def started(made, where, words):
    """An agent started in where (a pane, a terminal) with these words reads the inbox they name; a Codex started with
    its server takes the client's operations, and its brief when it is the start argument."""
    outbox = next((w.split("=", 1)[1].rstrip(";") for w in words if w.startswith("MUSTER_OUTBOX=")), None)  # export …; exec …
    if outbox:
        made.readers[outbox] = where
    socket = codex_socket(words)
    if socket:
        made.readers[socket] = where
        if len(words) > 1 and words[-2] == "--":  # the prompt hook's receipt of the start argument
            if getattr(made, "on_submit", None):
                made.on_submit(words[-1])
            card = next((m.group(1) for w in words if (m := re.search(r"--card\s+(\S+)", w))), None)
            if card and runs.run_dir(card).is_dir():  # a run's own hook writes the receipt into its run folder
                made.threads = getattr(made, "threads", 0) + 1  # one thread for each start, as a real Codex makes
                launcher.prompt_seen(runs.run_dir(card), {"prompt": words[-1], "session_id": f"s{made.threads}"})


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

    def codex_ours(address):
        return (world is not None and "codex" in world.reads and isinstance(address, dict)
                and address.get("socket") in world.readers and world.reading(world.readers[address["socket"]]))

    def stand_in(op, real):
        @functools.wraps(real)  # the real signature stays (the client's tests read it and call by keyword)
        def call(address, *args, **kwargs):
            if not codex_ours(address):
                return real(address, *args, **kwargs)
            args = tuple(inspect.signature(real).bind(address, *args, **kwargs).arguments.values())[1:]
            where = world.readers[address["socket"]]
            text = args[0] if op in ("start", "follow_up", "steer") else None
            if text is not None and codex_server._words(text, args[1]) is None:  # raises for a text the client would not send
                return "refused", "not a report line"
            argv = ["inbox", op, where, *([text] if text else [])]
            if getattr(world, "crash", None) and world.crash(argv):
                raise KeyboardInterrupt
            world.calls.append(argv)
            if op == "approve":
                world.commands.append(("approve", args[3], None))
            else:
                world.commands.append((op, args[1] if text is not None else None, text))
            if text is not None:
                outcome = world.take(where, text)
            elif op == "inspect":
                outcome = "ok", {"ok": True, "session": address["thread"], "turn": "t-1", "waiting": None,
                                 "state": "busy" if world.busy(where) else "idle"}
            else:
                outcome = "ok", {"ok": True}
            if getattr(world, "crash_after", None) and world.crash_after(argv):
                world.crash_after = None
                raise KeyboardInterrupt
            return outcome
        return call

    real_listener = launcher.codex_listener
    monkeypatch.setattr(launcher, "codex_listener",
                        lambda path: (os.getpid(), "fake") if world is not None and path in world.readers
                        else real_listener(path))
    real_served = agent_inbox.served
    monkeypatch.setattr(agent_inbox, "served", lambda server: codex_ours(server) or real_served(server))
    for op in ("start", "follow_up", "steer", "interrupt", "approve", "inspect"):
        monkeypatch.setattr(codex_server, op, stand_in(op, getattr(codex_server, op)))
    monkeypatch.setattr(agent_inbox, "ready", ready)
    monkeypatch.setattr(agent_inbox, "send", send)


def wire(made):
    """Every kind of the world that has an inbox reads it, not only Claude; made.commands holds each (op, origin, text)."""
    serve(made, ("claude", "pi", "omp", "codex"))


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
