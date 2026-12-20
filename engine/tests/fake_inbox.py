"""A pi or omp agent's inbox for the fake worlds: open at once, and a command starts the turn a typed brief would start."""

import json
import os
import threading

import muster.agent_inbox as agent_inbox


def wire(monkeypatch, world):
    """No files: world.commands holds each (op, origin, text)."""
    world.commands = []

    def send(in_dir, out_dir, op, *, origin, text):
        assert in_dir and out_dir
        world.commands.append((op, origin, text))
        if world.on_submit:
            world.on_submit(text)
        for agent in getattr(world, "agents", {}).values():  # herdr
            agent["agent_status"] = "working"
        for agent in getattr(world, "orca_agents", {}).values():
            agent["state"] = "working"
        for terminal in getattr(world, "hc", {}).values():
            if terminal["status"]:
                terminal["status"] = {**terminal["status"], "state": "working"}
        return "ok", {"ok": True}

    monkeypatch.setattr(agent_inbox, "ready", lambda out, wait=0.0: {"pid": os.getpid()})
    monkeypatch.setattr(agent_inbox, "send", send)


class FileAgent:
    """The real files: ready.json, then answer (None: no answer) to every command, after seen(text)."""

    def __init__(self, directory, seen=None, answer=None):
        self.dirs = agent_inbox.for_launch(directory, 0)
        self.commands, self.over = [], threading.Event()
        (self.dirs[1] / "ready.json").write_text(json.dumps({"kind": "pi", "session": "s1", "pid": os.getpid(),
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
