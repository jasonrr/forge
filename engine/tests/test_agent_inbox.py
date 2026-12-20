import json
import os
import threading
import time
from pathlib import Path

import pytest

from muster import agent_inbox, track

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
