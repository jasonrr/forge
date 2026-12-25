import json
import socket
import tempfile

import pytest

from muster import core, track
from muster.multiplexers import NotReady, Refused, Unknown, orca, rex

SERVER = "unix:///tmp/r/s"
BLOCK = "block:01a2ad95-7d80-7261-bb46-06ba2206bef4"
STARTED = "Fri Dec 25 14:00:00 2026"
ADDRESS = {"server": SERVER, "instance_id": "i", "host_id": "h", "block_id": BLOCK, "pid": 7, "started": STARTED}
FORBIDDEN = ("send", "send-key", "write")


def block_id(n):
    return f"block:00000000-0000-0000-0000-{n:012d}"


class Rex:
    """A Rex server behind core.run: the real native() runs, and every argv is kept."""

    def __init__(self, monkeypatch, tmp_path):
        self.calls, self.sessions, self.blocks, self.table = [], {}, {}, {}
        self.instance, self.failures, self.made = "i", {}, 0
        self.cwd = str(tmp_path)
        monkeypatch.setattr(core, "run", self.run)
        monkeypatch.setattr(track, "start_time", lambda pid: STARTED if pid in self.table else None)
        monkeypatch.setattr(rex, "processes", lambda: dict(self.table))
        monkeypatch.setattr(rex, "server_gone", lambda endpoint: False)
        monkeypatch.setattr(orca, "foreground_pids", lambda root, table: [root])
        monkeypatch.setattr(orca, "cwd_pids", lambda path: {block["pid"] for block in self.blocks.values() if not block.get("exited")})

    def add(self, session, block, pid, command="claude", *, label="run", cwd=None, login=False):
        """login: a login-shell block, as Rex 1.0.1 reports it on macOS; pid is `login`, the shell is pid + 500."""
        sid = next((sid for sid, name in self.sessions.items() if name == session), None)
        if sid is None:
            sid = f"session:{len(self.sessions)}"
            self.sessions[sid] = session
        self.blocks[block] = {"session": sid, "label": label, "pid": pid, "cwd": cwd or self.cwd, "records": []}
        self.table[pid] = (1, command)
        if login:
            self.blocks[block]["login"] = True
            self.table[pid] = (1, "login -flp me")
            self.table[pid + 500] = (pid, "-zsh")
        return sid

    def run(self, argv, env=None, timeout=300, cwd=None, *, keep_newlines=False, result=None):
        self.calls.append(argv)
        args = argv[1:]
        if args[0] == "--autostart=false":
            args = args[1:]
        if args[0] == "-S":
            args = args[2:]
        code, out = self.answer(args)
        if result is not None:
            result["returncode"] = code
        if code:
            raise core.CommandError(f"rex: exit {code}")
        return out

    def answer(self, args):
        for words, failure in self.failures.items():
            if tuple(args[:len(words)]) == words:
                return failure

        def ok(data):
            return 0, json.dumps(data)

        if args[0] == "whoami":
            return ok({"endpoint": SERVER, "instance_id": self.instance, "host_id": "h"})
        if args[0] == "ls":
            return ok({"sessions": [{"session_id": sid, "label": label} for sid, label in self.sessions.items()]})
        if args[0] == "new":
            self.made += 1
            block = block_id(self.made)
            program = " ".join(args[args.index("--") + 1:]) if "--" in args else None
            self.add(args[1], block, 100 + self.made, program or "", label="shell", cwd=args[args.index("-c") + 1],
                     login=not program)
            return ok({"session_id": self.blocks[block]["session"], "initial_windows": [{"block_ids": [block]}]})
        if args[0] == "run":
            self.made += 1
            block = block_id(self.made)
            self.add(self.sessions[args[2]], block, 100 + self.made, " ".join(args[args.index("--") + 1:]),
                     label="shell", cwd=args[args.index("-c") + 1])
            return ok({"block_ids": [block]})
        if args[0] == "kill":
            return (0, "") if self.sessions.pop(args[1], None) else (3, "")
        if args[:2] == ["block", "ls"]:
            return ok({"blocks": [{"block_id": name, "flavor": block.get("flavor", "com.superlogical.terminal.shell"),
                                  "host_id": block.get("host_id", "h"), "label": block["label"]}
                                  for name, block in self.blocks.items() if block["session"] == args[3]]})
        name = args[3] if args[1] == "call" else args[2]
        block = self.blocks.get(name)
        if block is None:
            return 3, ""
        if args[1] == "inspect":
            return ok({"session_id": block["session"],
                       "block": {"block_id": name, "host_id": block.get("host_id", "h"), "label": block["label"]}})
        if args[1] == "rename":
            block["label"] = args[3]
            return 0, ""
        if args[1] == "close":
            del self.blocks[name]
            return 0, ""
        if args[4] == "program_status":
            return ok({"records": block["records"]})
        if block.get("exited"):  # Rex 1.0.1 keeps the block of an ended --shell=none program listed, with no child
            return ok({"last_exit": {"exit_code": 1}, "home": "/h"})
        process = {"pid": block["pid"], "name": "x", "cwd": block["cwd"]}
        front = process
        if block.get("login"):
            front = {"pid": block["pid"] + 500, "name": "zsh", "cwd": block["cwd"]}
            process = {"pid": block["pid"], "name": "login"}
        return ok({"child": process, "foreground": front, "last_exit": None})


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = Rex(monkeypatch, tmp_path)
    yield fake
    for argv in fake.calls:
        assert not set(argv[:argv.index("--") if "--" in argv else None]) & set(FORBIDDEN), argv


def test_address_roundtrip_and_refuses_extra_or_missing_keys():
    literal = ('{"server":"unix:///tmp/r/s","instance_id":"i","host_id":"h",'
               '"block_id":"block:01a2ad95-7d80-7261-bb46-06ba2206bef4","pid":7,"started":"Fri Dec 25 14:00:00 2026"}')
    assert rex.key(ADDRESS) == "rex:" + literal
    assert rex.parse("rex:" + literal) == ADDRESS
    missing = {name: value for name, value in ADDRESS.items() if name != "started"}
    for bad in (missing, {**ADDRESS, "extra": 1}, {**ADDRESS, "block_id": "shell"},
                {**ADDRESS, "server": "tcp://h:1"}, {**ADDRESS, "pid": "7"}):
        with pytest.raises(Unknown):
            rex.parse("rex:" + json.dumps(bad))
    with pytest.raises(Unknown):
        rex.parse(BLOCK)


def test_observe_present_absent_and_replaced(server):
    server.add("muster-ab", BLOCK, 7, label="run")
    row = rex.observe(SERVER, BLOCK, proof=ADDRESS)
    assert {name: row[name] for name in ADDRESS} == ADDRESS
    assert (row["pane_id"], row["name"], row["origin"]) == (BLOCK, "run", "muster-ab")
    assert row["cwd"] == row["workspace_id"] == server.cwd
    assert rex.pane(rex.key(ADDRESS))["pane_id"] == rex.key(ADDRESS)
    assert rex.observe(SERVER, BLOCK, proof={**ADDRESS, "pid": 8}) is None
    assert rex.observe(SERVER, BLOCK, proof={**ADDRESS, "started": "later"}) is None
    server.instance = "other"  # a restarted server is another server process
    assert rex.observe(SERVER, BLOCK, proof=ADDRESS) is None
    server.instance = "i"
    del server.blocks[BLOCK]
    assert rex.observe(SERVER, BLOCK, proof=ADDRESS) is None


@pytest.mark.parametrize("words, failure", [
    (("whoami",), (4, "")), (("whoami",), (1, "")), (("whoami",), (0, "not json")),
    (("block", "inspect"), (1, "")), (("block", "inspect"), (0, "{}")),
    (("block", "inspect"), (0, json.dumps({"session_id": "session:0", "block": {
        "block_id": BLOCK, "host_id": "foreign", "label": "run"}}))),
    (("block", "call"), (1, "")), (("block", "call"), (0, "[]"))])
def test_observe_is_unknown_on_anything_else(server, words, failure):
    server.add("muster-ab", BLOCK, 7)
    server.failures[words] = failure
    with pytest.raises(Unknown):
        rex.observe(SERVER, BLOCK, proof=ADDRESS)


def test_a_server_that_is_gone_makes_the_block_absent(server, monkeypatch):
    server.failures[("whoami",)] = (4, "")
    monkeypatch.setattr(rex, "server_gone", lambda endpoint: True)
    assert rex.observe(SERVER, BLOCK, proof=ADDRESS) is None


def test_server_gone_needs_a_missing_or_refusing_socket():
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        endpoint = f"unix://{folder}/s"
        assert rex.server_gone(endpoint)
        try:
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(f"{folder}/s")
        except PermissionError:
            pytest.skip("a sandbox refuses the bind")
        with listener:
            assert rex.server_gone(endpoint)  # bound, not listening
            listener.listen()
            assert not rex.server_gone(endpoint)


def test_agent_status_comes_from_the_agents_own_program_status(server):
    server.add("muster-ab", BLOCK, 7)
    server.table[8] = (7, "node child")
    address = rex.key(ADDRESS)
    assert rex.agent(address)["agent_status"] == "unknown"
    records = server.blocks[BLOCK]["records"]
    records.append({"state": "working", "app": "x", "owner": {"pid": 99, "name": "other"}})
    assert rex.agent(address)["agent_status"] == "unknown"
    records[:] = [{"state": "blocked", "kind": "permission", "msg": "Run it?", "owner": {"pid": 8, "name": "claude"}}]
    found = rex.agent(address)
    assert (found["agent"], found["agent_status"], found["reason"]) == ("claude", "blocked", "permission: Run it?")
    records[:] = [{"state": "error", "owner": {"pid": 7, "name": "claude"}}]
    found = rex.agent(address)
    assert (found["agent_status"], found["reason"]) == ("blocked", "error")
    records[:] = [{"state": "idle", "owner": {"pid": 7, "name": "claude"}}]
    assert rex.agent(address)["agent_status"] == "idle"
    assert rex.agent("run", workspace=server.cwd)["pane_id"] == address
    assert rex.agent("other", workspace=server.cwd) is None


def test_session(server):
    server.add("muster-ab", BLOCK, 7)
    address = rex.key(ADDRESS)
    assert rex.session({"pane": address}) == (True, {**ADDRESS, "pane": address})
    server.failures[("whoami",)] = (1, "")
    assert rex.session({"pane": address}) == (None, None)
    server.failures.clear()
    server.blocks.clear()
    assert rex.session({"pane": address}) == (False, None)


def test_launch_direct_starts_a_named_block(server):
    block = rex.launch_direct(SERVER, server.cwd, ["claude", "--", "brief"], session="muster-ab", name="run")
    new, rename = server.calls
    assert new == ["rex", "--autostart=false", "-S", SERVER, "new", "muster-ab", "--shell=none", "--env", "PATH",
                   "-c", server.cwd, "--json", "--", "claude", "--", "brief"]
    assert rename == ["rex", "--autostart=false", "-S", SERVER, "block", "rename", block, "run"]
    row = rex.observe(SERVER, block)
    rex.verify_origin(row)
    server.add("muster-ab2", block_id(9), 9)
    server.sessions["session:1"] = "muster-ab"  # two sessions with one label
    with pytest.raises(Unknown):
        rex.verify_origin(row)
    with pytest.raises(Unknown):
        rex.launch_direct(SERVER, server.cwd, ["claude"], session="work", name="run")


def test_recover_direct_adopts_only_the_exact_saved_launch(server, monkeypatch):
    server.add("muster-ab", BLOCK, 7)
    monkeypatch.setattr(rex, "track_owner", lambda address, kind, reporter=None, *, role=False: {"pid": 7})
    address = rex.key(ADDRESS)
    rec = {"pane": address, "terminal": ADDRESS, "name": "run", "path": server.cwd, "kind": "claude",
           "rex_intent": {"session": "muster-ab", "server": SERVER, "env_file": "/x"}}
    assert rex.recover_direct(rec)["pane_id"] == address
    for change in ({"name": "other"}, {"path": "/elsewhere"}, {"terminal": {**ADDRESS, "pid": 8}},
                   {"rex_intent": {**rec["rex_intent"], "session": "muster-cd"}},
                   {"rex_intent": {**rec["rex_intent"], "server": "unix:///tmp/other"}}):
        with pytest.raises(Unknown):
            rex.recover_direct({**rec, **change})
    server.add("muster-ab", block_id(2), 9, "-zsh")
    with pytest.raises(Unknown):
        rex.recover_direct(rec)
    with pytest.raises(Unknown, match="uncertain"):
        rex.recover_direct({"rex_intent": rec["rex_intent"]})
    assert not [argv for argv in server.calls if "new" in argv]


def test_discover_reads_rex_block_and_never_starts_a_server(server, monkeypatch):
    server.add("muster-ab", BLOCK, 7)
    monkeypatch.setenv("REX_BLOCK", BLOCK)
    monkeypatch.setattr(rex, "track_owner", lambda address, kind, reporter: {"pid": reporter})
    assert rex.discover("claude", 7) == rex.key(ADDRESS)
    assert rex.panes(server.cwd)[0]["agent"] == "claude"
    assert all(argv[1] == "--autostart=false" for argv in server.calls)
    server.calls.clear()
    assert rex.endpoint(autostart=True) == SERVER
    assert server.calls == [["rex", "whoami", "--json"]]
    monkeypatch.delenv("REX_BLOCK")
    assert rex.discover("claude", 7) is None


def test_quiet_refuses_a_live_agent_block(server):
    server.add("muster-ab", BLOCK, 7)
    address = rex.key(ADDRESS)
    with pytest.raises(NotReady):
        rex.quiet(server.cwd, address=address)
    with pytest.raises(NotReady):
        rex.quiet(server.cwd)
    server.table[7] = (1, "-zsh")
    assert rex.quiet(server.cwd, address=address) == [[rex.key(ADDRESS), 7]]


def test_a_persons_login_shell_is_an_idle_shell(server):
    server.add("work", BLOCK, 7, login=True)
    row = rex.panes(server.cwd)[0]
    assert (row["agent"], row["cwd"]) == (None, server.cwd)
    assert rex.quiet(server.cwd, address=row["pane_id"]) == [[row["pane_id"], 7]]
    server.table[900] = (507, "sleep 100")
    with pytest.raises(NotReady):
        rex.quiet(server.cwd, address=row["pane_id"])
    server.blocks[BLOCK]["cwd"] = None  # a folder Rex cannot read is in no checkout
    assert rex.panes(server.cwd) == []


def test_close_tab_verifies_absence_and_ends_the_saved_session_by_id(server):
    sid = server.add("muster-ab", BLOCK, 7)
    person = server.add("work", block_id(2), 8)
    del server.blocks[block_id(2)]
    rex.close_tab(rex.key(ADDRESS))
    assert server.sessions == {person: "work"}
    assert ["rex", "--autostart=false", "-S", SERVER, "kill", sid] in server.calls


def test_close_tab_ends_the_empty_session_of_a_finished_agent(server):
    server.add("muster-ab", BLOCK, 7)
    del server.blocks[BLOCK]
    rex.close_tab(rex.key(ADDRESS))
    assert server.sessions == {}


def test_close_tab_refuses_a_block_that_stays_and_a_failed_sweep_never_fails(server):
    server.add("muster-ab", BLOCK, 7)
    server.failures[("block", "close")] = (1, "")
    with pytest.raises(NotReady):
        rex.close_tab(rex.key(ADDRESS))
    server.failures = {("ls",): (1, "")}
    server.blocks.clear()
    rex.close_tab(rex.key(ADDRESS))
    assert server.sessions


def test_the_block_of_an_ended_program_is_absent(server):
    server.add("muster-ab", BLOCK, 7)
    server.blocks[BLOCK]["exited"] = True
    address = rex.key(ADDRESS)
    assert rex.observe(SERVER, BLOCK, proof=ADDRESS) is None
    assert rex.session({"pane": address}) == (False, None)
    assert rex.panes(server.cwd, server=SERVER) == []
    server.add("work", block_id(2), 8, "-zsh")  # one dead block, of anyone, stops no look at the others
    assert [row["origin"] for row in rex.panes(server.cwd, server=SERVER)] == ["work"]
    assert rex.quiet(server.cwd, address=address)


def test_close_tab_closes_the_listed_block_of_an_ended_program_and_sweeps(server):
    server.add("muster-ab", BLOCK, 7)
    server.blocks[BLOCK]["exited"] = True
    server.failures[("block", "close")] = (1, "")
    with pytest.raises(NotReady):
        rex.close_tab(rex.key(ADDRESS))
    server.failures.clear()
    rex.close_tab(rex.key(ADDRESS))
    assert (server.blocks, server.sessions) == ({}, {})


def test_close_tab_leaves_the_ended_block_of_another_server_process(server):
    server.add("work", BLOCK, 7)
    server.blocks[BLOCK]["exited"] = True
    server.instance = "other"  # a restarted server: the address says nothing about this block
    rex.close_tab(rex.key(ADDRESS))
    assert BLOCK in server.blocks


def test_sweep_closes_only_ended_blocks_of_musters_own_sessions(server):
    ended = {"muster-ab": block_id(1), "muster-analysis-cd": block_id(2), "work": block_id(3), "muster-notes": block_id(4)}
    for pid, (label, block) in enumerate(ended.items(), 11):
        server.add(label, block, pid)
        server.blocks[block]["exited"] = True
    server.add("muster-analysis-cd", block_id(5), 15, login=True)  # the shell beside an ended Claude
    server.add("muster-ef", block_id(6), 16)
    rex.sweep(SERVER)
    assert set(server.blocks) == {block_id(n) for n in (3, 4, 5, 6)}
    assert set(server.sessions.values()) == {"muster-analysis-cd", "work", "muster-notes", "muster-ef"}


@pytest.mark.parametrize("failure", [(1, ""), (0, "{}"), (0, json.dumps({"child": None, "last_exit": {"exit_code": 0}}))])
def test_sweep_leaves_a_block_whose_end_is_not_proven(server, failure):
    server.add("muster-ab", BLOCK, 7)
    server.blocks[BLOCK]["exited"] = True
    server.failures[("block", "call")] = failure
    rex.sweep(SERVER)
    assert BLOCK in server.blocks and server.sessions


def test_a_failed_proof_leaves_the_started_claude_recorded(server, monkeypatch):
    def unproven(*args, **options):
        raise Unknown("rex: no proof")

    monkeypatch.setattr(rex.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(rex, "track_owner", unproven)
    rec = {**rex.open_workspace(server.cwd, "look"), "cwd": server.cwd}
    saved = []
    with pytest.raises(Unknown):
        rex.analysis_start(rec, lambda: saved.append(rec["agent_pane"]))
    assert saved == [rec["agent_pane"]]
    with pytest.raises(Refused):
        rex.analysis_start(rec, lambda: None)
    assert server.made == 2  # the shell and one Claude


def test_sweep_goes_on_past_a_session_with_an_unreadable_block(server):
    server.add("muster-ab", block_id(1), 11)
    server.add("muster-cd", block_id(2), 12)
    server.blocks[block_id(2)]["exited"] = True
    server.failures[("block", "call", "-b", block_id(1))] = (0, "{}")
    rex.sweep(SERVER)
    assert set(server.blocks) == {block_id(1)} and list(server.sessions.values()) == ["muster-ab"]


def test_a_session_with_a_block_of_another_flavor_is_not_swept(server):
    sid = server.add("muster-ab", BLOCK, 7)
    server.add("muster-ab", block_id(2), 8)
    server.blocks[block_id(2)]["flavor"] = "com.superlogical.browser"
    rex.close_tab(rex.key(ADDRESS))
    assert server.sessions == {sid: "muster-ab"}


def test_analysis_workspace_from_open_to_close(server, monkeypatch):
    monkeypatch.setattr(rex.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(rex, "track_owner", lambda address, kind, reporter=None, *, role=False: {"pid": 1})
    rec = {**rex.open_workspace(server.cwd, "look"), "cwd": server.cwd}  # cleanup.open_one adds cwd
    session = rec["terminal"]
    assert rex.ANALYSIS.fullmatch(session)
    shell = rex.parse(rec["pane"])
    assert server.blocks[shell["block_id"]]["label"] == "look"
    rex.analysis_check(rec)
    saved = []

    def start():
        rex.analysis_start(rec, lambda: saved.append(rec["agent_pane"]))

    start()
    claude = rec["agent_pane"]
    assert saved == [claude] and claude != shell["block_id"] and rex.parse(rec["pane"]) == shell
    assert server.table[server.blocks[claude]["pid"]][1] == "/bin/claude"
    with pytest.raises(Refused):
        start()
    server.failures[("block", "call", "-b", claude)] = (1, "")  # its state is unknown
    with pytest.raises(Unknown):
        start()
    server.failures.clear()
    rex.analysis_check(rec)
    del server.blocks[claude]  # Claude exited cleanly and Rex closed its block
    start()
    claude = rec["agent_pane"]
    assert rex.parse(rec["pane"]) == shell and claude in server.blocks
    server.blocks[claude]["exited"] = True  # listed dead: a start closes it
    start()
    assert claude not in server.blocks and server.made == 4
    claude = rec["agent_pane"]
    server.blocks[claude]["exited"] = True  # Claude exited: the workspace can still be closed
    sid = next(iter(server.sessions))
    assert rex.close_argv(rec) == ["rex", "--autostart=false", "-S", SERVER, "kill", sid]
    server.blocks[shell["block_id"]]["cwd"] = "/elsewhere"
    server.table[900] = (shell["pid"] + 500, "sleep 100")  # a shell that left the folder and runs a command
    with pytest.raises(NotReady):
        rex.close_argv(rec)
    assert not rex.analysis_gone(rec)
    server.sessions.clear()
    assert rex.analysis_gone(rec)
    with pytest.raises(NotReady):
        rex.analysis_check(rec)


def test_analysis_gone_when_the_server_is_gone_else_unknown(server, monkeypatch):
    server.failures[("ls",)] = (4, "")
    rec = {"pane": rex.key(ADDRESS), "terminal": "muster-analysis-ab"}
    with pytest.raises(Unknown):
        rex.analysis_gone(rec)
    monkeypatch.setattr(rex, "server_gone", lambda endpoint: True)
    assert rex.analysis_gone(rec)


def test_analysis_start_waits_for_a_login_shell_that_is_still_starting(server, monkeypatch):
    monkeypatch.setattr(rex.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(rex, "track_owner", lambda address, kind, reporter=None, *, role=False: {"pid": 1})
    rec = {**rex.open_workspace(server.cwd, "look"), "cwd": server.cwd}
    shell = rex.parse(rec["pane"])["pid"] + 500
    server.table[900] = (shell, "path_helper")
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            del server.table[900]

    monkeypatch.setattr(rex.time, "sleep", sleep)
    rex.analysis_start(rec, lambda: None)
    assert waits[:3] == [0.5] * 3 and rec["agent_pane"]


def test_analysis_start_refuses_a_shell_that_stays_busy(server, monkeypatch):
    monkeypatch.setattr(rex.shutil, "which", lambda name: "/bin/claude")
    rec = {**rex.open_workspace(server.cwd, "look"), "cwd": server.cwd}
    server.table[900] = (rex.parse(rec["pane"])["pid"] + 500, "sleep 100")
    monkeypatch.setattr(rex.time, "sleep", lambda seconds: None)
    with pytest.raises(Refused):
        rex.analysis_start(rec, lambda: None)
    assert server.made == 1


def test_analysis_claude_is_given_the_server_address(server, monkeypatch):
    monkeypatch.setattr(rex.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(rex, "track_owner", lambda address, kind, reporter=None, *, role=False: {"pid": 1})
    rec = {**rex.open_workspace(server.cwd, "look"), "cwd": server.cwd}
    rex.analysis_start(rec, lambda: None)
    (run,) = [argv for argv in server.calls if argv[4:5] == ["run"]]
    assert run[run.index("-c") - 2:run.index("-c")] == ["--env", f"REX_SERVER={SERVER}"]


def test_a_walk_skips_a_block_of_another_host(server):
    server.add("muster-ab", BLOCK, 7, "-zsh")
    server.add("work", block_id(2), 8)
    server.blocks[block_id(2)].update(host_id="elsewhere", exited=True)
    assert [row["origin"] for row in rex.panes(server.cwd, server=SERVER)] == ["muster-ab"]
    assert rex.quiet(server.cwd, address=rex.key(ADDRESS))
    server.sessions["session:1"] = "muster-cd"
    rex.sweep(SERVER)
    assert block_id(2) in server.blocks and "muster-cd" in server.sessions.values()
    with pytest.raises(Unknown):  # an addressed block of another host is still refused
        rex.observe(SERVER, block_id(2))


def test_sweep_closes_a_restored_login_shell_of_a_run_session_only(server):
    restored = {"muster-ab": block_id(1), "muster-analysis-cd": block_id(2), "work": block_id(3)}
    for pid, (label, block) in enumerate(restored.items(), 11):
        server.add(label, block, pid, login=True)
    server.add("muster-ef", block_id(4), 14, login=True)
    server.table[900] = (514, "sleep 100")  # its shell runs a command
    server.add("muster-0a", block_id(5), 15, "/bin/sh -c script")  # a start script between two commands
    server.add("muster-0b", block_id(6), 16, "claude")
    server.add("muster-0c", block_id(7), 17, "/bin/zsh")  # Rex 1.0.1 on a private server restores it with no `login`
    server.add("muster-0b", block_id(8), 18, label="shell", login=True)  # a person's own split beside the agent
    rex.sweep(SERVER)
    assert set(server.blocks) == {block_id(n) for n in (2, 3, 4, 5, 6, 8)}
    assert "muster-ab" not in server.sessions.values()


def test_a_launch_that_cannot_name_its_block_closes_it(server):
    server.failures[("block", "rename")] = (1, "")
    with pytest.raises(Unknown):
        rex.launch_direct(SERVER, server.cwd, ["claude"], session="muster-ab", name="run")
    assert server.blocks == {}


def test_analysis_check_refuses_a_block_that_is_not_a_terminal(server):
    rec = {**rex.open_workspace(server.cwd, "look"), "cwd": server.cwd}
    server.add(rec["terminal"], block_id(9), 9)
    server.blocks[block_id(9)]["flavor"] = "com.superlogical.browser"
    with pytest.raises(NotReady):
        rex.close_argv(rec)
