import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from muster import agent_inbox, claude, multiplexers, roles, runs, track

CASES = json.loads((Path(__file__).parent / "contract" / "inbox" / "cases.json").read_text())["sender"]


def live(out):
    (out / "ready.json").write_text(json.dumps({"kind": "pi", "session": "s1", "pid": os.getpid(),
                                                "started": track.start_time(os.getpid())}))


@pytest.fixture
def box(tmp_path):
    inbox, outbox = agent_inbox.for_launch(tmp_path, 1)
    live(outbox)
    return inbox, outbox


def answer_with(inbox, outbox, body, seen):
    def run():
        for _ in range(100):
            for f in inbox.glob("*.json"):
                seen.append((json.loads(f.read_text()), f.exists()))
                (outbox / f.name).write_text(json.dumps(body))
                return
            time.sleep(0.02)
    thread = threading.Thread(target=run)
    thread.start()
    return thread


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_the_sender_writes_exactly_the_fixtures_command(box, case):
    inbox, outbox = box
    seen = []
    thread = answer_with(inbox, outbox, {"ok": True}, seen)
    kwargs = {k: case[k] for k in ("origin", "text", "turn", "session")}
    assert agent_inbox.send(inbox, outbox, case["op"], **kwargs) == ("ok", {"ok": True})
    thread.join()
    command = seen[0][0]
    assert command.pop("id")
    assert command == case["command"]
    assert list(inbox.iterdir()) == [] and [p.name for p in outbox.iterdir()] == ["ready.json"]


def test_a_refusal_is_cleaned_and_cut(box):
    inbox, outbox = box
    thread = answer_with(inbox, outbox, {"ok": False, "refused": "a\x1b[31m" + "b" * 300}, [])
    status, reason = agent_inbox.send(inbox, outbox, "inspect")
    thread.join()
    assert status == "refused" and "\x1b" not in reason and len(reason) == 200


def test_no_answer_is_uncertain_and_the_command_is_removed(box):
    inbox, outbox = box
    assert agent_inbox.send(inbox, outbox, "inspect", wait=0.3) == ("uncertain", "no answer")
    assert list(inbox.iterdir()) == []


def test_nothing_is_written_without_a_live_ready_file(box):
    inbox, outbox = box
    (outbox / "ready.json").write_text(json.dumps({"kind": "pi", "session": "s", "pid": os.getpid(), "started": "x"}))
    assert agent_inbox.send(inbox, outbox, "inspect") == ("refused", "no live agent at this inbox")
    (outbox / "ready.json").unlink()
    assert agent_inbox.send(inbox, outbox, "inspect") == ("refused", "no live agent at this inbox")
    assert list(inbox.iterdir()) == []


def test_a_null_start_text_checks_only_the_pid(box):
    inbox, outbox = box
    (outbox / "ready.json").write_text(json.dumps({"kind": "pi", "session": "s", "pid": os.getpid(), "started": None}))
    assert agent_inbox.ready(outbox)["pid"] == os.getpid()


@pytest.mark.parametrize("args", [("bogus", {}), ("start", {}), ("start", {"origin": "human"}),
                                  ("start", {"origin": "root", "text": "x"}), ("steer", {"origin": "human", "text": ""}),
                                  ("follow_up", {"origin": "human", "text": "x" * 65537}), ("interrupt", {})])
def test_a_bad_call_raises(box, args):
    with pytest.raises(ValueError):
        agent_inbox.send(*box, args[0], **args[1])


def test_for_launch_paths_and_modes(tmp_path):
    inbox, outbox = agent_inbox.for_launch(tmp_path / "run", 3)
    assert (inbox, outbox) == (tmp_path / "run" / "inbox-3", tmp_path / "run" / "cache" / "outbox-3")
    assert inbox.stat().st_mode & 0o777 == 0o700 and outbox.stat().st_mode & 0o777 == 0o700
    assert outbox.parent.stat().st_mode & 0o777 == 0o700


def test_an_unwalled_reader_has_its_outbox_beside_its_inbox(tmp_path):
    inbox, outbox = agent_inbox.for_launch(tmp_path / "run", 3, unwalled_reader=True)
    assert (inbox, outbox) == (tmp_path / "run" / "inbox-3", tmp_path / "run" / "outbox-3")
    assert outbox.stat().st_mode & 0o777 == 0o700 and not (tmp_path / "run" / "cache").exists()


@pytest.mark.parametrize("kind, folder", [("pi", "cache/outbox-2"), ("omp", "cache/outbox-2"), ("claude", "outbox-2")])
def test_paths_makes_a_sessions_folders_by_its_kind(tmp_path, kind, folder):
    assert kind in agent_inbox.KINDS
    inbox, outbox, n = agent_inbox.paths(tmp_path / "settings-2.json", kind)
    assert (inbox, outbox, n) == (tmp_path / "inbox-2", tmp_path / folder, 2) and inbox.is_dir() and outbox.is_dir()
    assert agent_inbox.paths(tmp_path / "settings.json", kind)[2] == 0  # a run's first session
    assert agent_inbox.env((inbox, outbox, n)) == [f"MUSTER_INBOX={inbox}", f"MUSTER_OUTBOX={outbox}"]
    assert agent_inbox.env(None) == []


@pytest.mark.parametrize("role", roles.ROLES)
def test_a_claude_roles_folders_are_outside_its_reads_and_writes_and_its_wall_allows_neither(role):
    contract = roles.resolve({"card": "t_ib", "role": role, "worktree": "/wt", "git_dir": "/g"})
    inbox, outbox, _ = agent_inbox.paths(runs.run_dir("t_ib") / "settings-2.json", "claude")
    wall = claude.role_settings(["h"], contract)
    allowed = [*wall["sandbox"]["filesystem"]["allowRead"], *wall["sandbox"]["filesystem"]["allowWrite"],
               *wall["permissions"]["allow"]]
    for folder in (inbox, outbox):
        assert not [p for p in contract["reads"] + contract["writes"] if folder.is_relative_to(p)], (role, folder)
        assert [h for h in contract["hidden"] if folder.is_relative_to(h)], (role, folder)
        assert not [p for p in allowed if folder.name in p], (role, folder)


def test_usable_needs_both_folders_and_a_live_ready_file(box):
    inbox, outbox = box
    assert agent_inbox.usable({"inbox": str(inbox), "outbox": str(outbox)})
    assert not agent_inbox.usable({"inbox": str(inbox)})
    (outbox / "ready.json").unlink()
    assert not agent_inbox.usable({"inbox": str(inbox), "outbox": str(outbox)})


@pytest.mark.parametrize("make", [
    lambda path: os.mkfifo(path),
    lambda path: path.symlink_to("/etc/passwd"),
    lambda path: path.write_text("[" * 60000),
    lambda path: path.write_text('{"pid": ' + "9" * 30 + ', "started": null}'),
    lambda path: path.write_text("[]"),
])
def test_a_hostile_ready_file_is_no_live_agent(tmp_path, make):
    inbox, outbox = agent_inbox.for_launch(tmp_path, 1)
    make(outbox / "ready.json")
    assert agent_inbox.ready(outbox) is None
    assert agent_inbox.send(inbox, outbox, "inspect") == ("refused", "no live agent at this inbox")


def test_for_launch_replaces_a_planted_link(tmp_path):
    other = tmp_path / "other"
    other.mkdir(mode=0o755)
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "outbox-2").symlink_to(other)
    _, outbox = agent_inbox.for_launch(tmp_path, 2)
    assert not outbox.is_symlink() and other.stat().st_mode & 0o777 == 0o755


def test_a_new_session_never_starts_with_what_an_earlier_one_left_in_its_outbox(tmp_path):
    _, outbox = agent_inbox.for_launch(tmp_path, 3)
    live(outbox)
    assert agent_inbox.ready(agent_inbox.for_launch(tmp_path, 3)[1])  # the same session again: its own file stays
    assert agent_inbox.ready(agent_inbox.for_launch(tmp_path, 3, fresh=True)[1]) is None
    (tmp_path / "cache" / "outbox-4").write_text("a file where the folder goes")
    assert agent_inbox.for_launch(tmp_path, 4, fresh=True)[1].is_dir()


def test_the_length_is_counted_as_the_reader_counts_it(tmp_path):
    inbox, outbox = agent_inbox.for_launch(tmp_path, 1)
    with pytest.raises(ValueError):
        agent_inbox.send(inbox, outbox, "start", origin="human", text="\U0001f600" * 40000)


def test_a_new_claude_role_session_starts_with_an_empty_outbox(tmp_path):
    """Claude's reader writes OUT outside the wall: what another process left in a new session's outbox (a link where
    ready.json.tmp goes) is removed before the settings are written; the same session again keeps its own files."""
    target = tmp_path / "target"
    target.write_text("keep")
    (tmp_path / "outbox-2").mkdir()
    (tmp_path / "outbox-2" / "ready.json.tmp").symlink_to(target)
    contract = {"tools": ["Bash"], "hidden": [], "reads": [], "writes": [], "locked": [], "network": [], "loopback": False}
    claude.write(["hook"], tmp_path / "settings-2.json", contract)
    assert list((tmp_path / "outbox-2").iterdir()) == []
    live(tmp_path / "outbox-2")
    claude.write(["hook"], tmp_path / "settings-2.json", contract)
    assert agent_inbox.ready(tmp_path / "outbox-2") and target.read_text() == "keep"


THREAD = "01a29439-9495-7851-8bba-74ca7ba5ae45"
SERVER = {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": "STARTED"}
HAND = {"socket": None, "pid": None, "started": None, "thread": THREAD}
NO_WEBSOCKETS = ("refused", "this muster has no websockets package: install muster again")


@pytest.fixture
def client(monkeypatch):
    from muster import codex_server

    seen = []
    for name in ("start", "follow_up", "steer", "interrupt", "approve", "inspect"):
        monkeypatch.setattr(codex_server, name, lambda *args, name=name: seen.append((name, *args)) or ("ok", {"ok": True}))
    monkeypatch.setattr(agent_inbox, "served", lambda server: server.get("pid") == os.getpid())
    return seen


def test_codex_goes_by_its_server_at_the_thread_of_its_session(client):
    record, address = {"codex": SERVER, "session": THREAD}, {**SERVER, "thread": THREAD}
    assert agent_inbox.deliver("codex", record, "start", origin="human", text="hi") == ("ok", {"ok": True})
    agent_inbox.deliver("codex", record, "follow_up", origin="worker", text="r")
    agent_inbox.deliver("codex", record, "steer", origin="coordinator", text="s")
    agent_inbox.deliver("codex", record, "interrupt", turn="t-1")
    agent_inbox.deliver("codex", record, "inspect")
    agent_inbox.deliver("codex", record, "approve", origin="human", text="touch a", answer="deny")
    assert client == [("start", address, "hi", "human"), ("follow_up", address, "r", "worker"),
                      ("steer", address, "s", "coordinator"), ("interrupt", address, "t-1"), ("inspect", address),
                      ("approve", address, None, "touch a", "deny", "human")]


def test_a_launch_names_its_thread_in_its_server_or_by_session(client):
    agent_inbox.deliver("codex", {"codex": {**SERVER, "thread": THREAD}}, "inspect")
    agent_inbox.deliver("codex", {"codex": SERVER}, "inspect", session=THREAD)
    assert client == [("inspect", {**SERVER, "thread": THREAD})] * 2


def test_a_codex_started_by_hand_gets_the_hand_address(client):
    agent_inbox.deliver("codex", {"session": THREAD}, "follow_up", origin="human", text="hi")
    assert client == [("follow_up", HAND, "hi", "human")]


def test_codex_with_no_thread_or_no_live_server_is_refused_before_the_client(client):
    assert agent_inbox.deliver("codex", {"codex": SERVER}, "inspect") == ("refused", "no live agent at this inbox")
    assert agent_inbox.deliver("codex", {"codex": {"socket": "/tmp/x.sock"}, "session": THREAD}, "inspect") == (
        "refused", "no live agent at this inbox")
    assert client == []


def test_other_kinds_go_by_their_file_inbox(monkeypatch):
    sent = []
    monkeypatch.setattr(agent_inbox, "send", lambda *args, **kw: sent.append((args, kw)) or ("ok", {"ok": True}))
    agent_inbox.deliver("pi", {"inbox": "/i", "outbox": "/o"}, "start", origin="human", text="x", session="s1")
    assert sent == [(("/i", "/o", "start"), {"origin": "human", "text": "x", "turn": None, "session": "s1", "wait": 10.0})]


def test_codex_is_usable_only_while_its_server_is_the_child_of_a_live_screen(monkeypatch):
    line = "codex app-server -c a=1 --listen unix:///tmp/x.sock"
    under_screen = {900: (1, "codex -m m --remote unix:///tmp/x.sock"), os.getpid(): (900, line)}
    left_behind = {os.getpid(): (1, line)}  # the screen ended and the pane's shell stayed (live 2026-12-21)
    monkeypatch.setattr(multiplexers, "processes", lambda: under_screen)
    assert agent_inbox.usable({"codex": SERVER}, "codex")
    monkeypatch.setattr(multiplexers, "processes", lambda: left_behind)
    assert not agent_inbox.usable({"codex": SERVER}, "codex")
    assert agent_inbox.deliver("codex", {"codex": SERVER, "session": THREAD}, "inspect") == (
        "refused", "no live agent at this inbox")
    dead = subprocess.Popen(["true"])
    dead.wait()
    assert not agent_inbox.usable({"codex": {**SERVER, "pid": dead.pid}}, "codex")
    assert agent_inbox.usable({"session": THREAD}, "codex")
    assert not agent_inbox.usable({}, "codex")
    assert agent_inbox.TAKES == ("pi", "omp", "claude", "codex")


def test_a_muster_without_websockets_refuses_codex_with_why(monkeypatch):
    import muster

    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    monkeypatch.delattr(muster, "codex_server", raising=False)
    monkeypatch.setitem(sys.modules, "muster.codex_server", None)  # its import now raises ImportError
    assert agent_inbox.deliver("codex", {"codex": SERVER, "session": THREAD}, "inspect") == NO_WEBSOCKETS
