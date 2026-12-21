"""track.reply_to and `muster reply`: the engine's state decides when the human's text may be typed into the agent."""
import hashlib
import json
import os
import subprocess
import threading
import time
from argparse import Namespace
from pathlib import Path

import pytest

from muster import (
    adhoc,
    agent_inbox,
    chat,
    cli,
    config,
    core,
    decisions,
    events,
    launcher,
    multiplexers,
    pipeline,
    runs,
    status,
    stopping,
    track,
)
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import QUESTION, hook, saved

ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}
TOOL = {"hook_event_name": "PostToolUse", "tool_name": "Read"}


class Fake:
    def __init__(self):
        self.calls, self.alive, self.raises, self.env, self.status = [], True, None, None, "idle"

    def agent(self, pane):
        return {"pane": pane, "agent_status": self.status} if self.alive else None

    def prompt(self, pane, text, **more):
        self.env = os.environ.get("HC_TERMINAL_ID")
        self.calls.append(("prompt", pane, text, more) if more else ("prompt", pane, text))
        if self.raises:
            raise self.raises

    def queue(self, pane, text, **more):
        self.calls.append(("queue", pane, text, more) if more else ("queue", pane, text))


@pytest.fixture
def card(standalone_home, machine, tree):  # noqa: F811 - the home first, so the record lands in it
    config.load_file()
    track.make(tree["wt"])
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


@pytest.fixture
def fake(monkeypatch, card):
    mux = Fake()
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    return mux


def send(card, text="go on"):
    return cli.standalone(["reply", card["card"], "--text", text])


def target(card):
    return track.reply_to(runs.load(card["card"]), time.time())


def snap(card):
    [run] = [r for r in status.snapshot()["runs"] if r["card"] == card["card"]]
    return run


def waiting(monkeypatch, card, session="s1", **extra):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id=session, **extra)
    hook(monkeypatch, card, "stop", session_id=session, **extra)


def test_waiting_takes_a_prompt(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    assert send(card) == 0
    assert fake.calls == [("prompt", "t1", "go on")]
    assert capsys.readouterr().out.strip() == "Sent to the agent."
    assert snap(card)["reply"] is True and list(snap(card))[-3:] == ["reply", "problems", "worktree_own"]
    assert snap(card)["approve"] is None


def png(tmp_path, name="p.png"):
    path = tmp_path / name
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"rest")
    return str(path)


def send_image(card, text, *images):
    return cli.standalone(["reply", card["card"], "--text", text] + [a for i in images for a in ("--image", i)])


def test_a_picture_is_named_after_the_words(card, fake, monkeypatch, tmp_path):
    p = png(tmp_path)
    waiting(monkeypatch, card, address=ADDRESS)
    assert send_image(card, "look", p) == 0
    assert fake.calls == [("prompt", "t1", "look Picture: " + p)]


def test_a_picture_is_named_on_its_own_line_where_lines_are_kept(card, fake, monkeypatch, tmp_path):
    p = png(tmp_path)
    monkeypatch.setattr(chat, "LINES", frozenset({("herdr-core", None)}))
    waiting(monkeypatch, card, address=HERD)
    assert send_image(card, "look", p) == 0
    assert fake.calls == [("prompt", "t1", "look\n\nPicture: " + p)]


def test_a_picture_alone_is_a_message(card, fake, monkeypatch, tmp_path):
    p = png(tmp_path)
    waiting(monkeypatch, card, address=ADDRESS)
    assert send_image(card, "", p) == 0
    assert fake.calls == [("prompt", "t1", "Picture: " + p)]


def test_a_file_that_is_no_picture_sends_nothing(card, fake, monkeypatch, tmp_path, capsys):
    bad = tmp_path / "x.png"
    bad.write_text("hello")
    waiting(monkeypatch, card, address=ADDRESS)
    assert send_image(card, "look", str(bad)) == 1
    assert capsys.readouterr().out.strip() == f"Not sent: not a PNG, JPEG, GIF or WebP picture: {bad}"
    assert fake.calls == []


def test_five_pictures_are_refused(card, fake, monkeypatch, tmp_path, capsys):
    p = png(tmp_path)
    waiting(monkeypatch, card, address=ADDRESS)
    assert send_image(card, "look", *[p] * 5) == 1
    assert capsys.readouterr().out.strip() == "Not sent: at most 4 pictures in one message"
    assert fake.calls == []


def test_a_relay_gets_the_paths_not_the_named_text(card, fake, monkeypatch, tmp_path):
    from muster import relay

    p = png(tmp_path)
    relay_address = {"multiplexer": "relay", "pane": "r1"}
    monkeypatch.setattr(relay, "registry", lambda _: {"track": str(Path(card["cwd"]).resolve()), "track_version": 1, "images": True})
    track.hooked(runs.load(card["card"]), "stop", {"session_id": "s1", "address": relay_address, "agent": "claude"})
    assert send_image(card, "look", p) == 0
    assert send(card) == 0
    assert fake.calls == [("prompt", "r1", "look", {"expected_track": fake.calls[0][3]["expected_track"], "images": [p]}),
                          ("prompt", "r1", "go on", {"expected_track": fake.calls[0][3]["expected_track"]})]


def test_a_relay_of_older_code_is_not_sent_pictures(card, fake, monkeypatch, tmp_path, capsys):
    from muster import relay

    p = png(tmp_path)
    monkeypatch.setattr(relay, "registry", lambda _: {"track": str(Path(card["cwd"]).resolve()), "track_version": 1})
    track.hooked(runs.load(card["card"]), "stop", {"session_id": "s1", "address": {"multiplexer": "relay", "pane": "r1"}, "agent": "claude"})
    assert send_image(card, "look", p) == 1
    assert capsys.readouterr().out.strip() == "Not sent: this relay runs older code and would drop the pictures. Restart it, then send again"
    assert fake.calls == []
    assert send(card) == 0


def test_working_queues(card, fake, monkeypatch, capsys):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=ADDRESS)
    fake.status = "working"
    assert send(card) == 0
    assert fake.calls == [("queue", "t1", "go on")]


def test_a_crashed_turn_takes_a_prompt(card, fake, monkeypatch, capsys):
    """#463: no Stop came, so the session file reads working; the agent in the terminal is idle."""
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=ADDRESS)
    assert send(card) == 0
    assert fake.calls == [("prompt", "t1", "go on")] and capsys.readouterr().out.strip() == "Sent to the agent."


def test_an_agent_that_exited_takes_nothing_even_with_a_new_agent_in_its_pane(card, fake, monkeypatch, capsys):
    """#465: the session ended with no SessionEnd, and another agent runs in the same pane now."""
    exited = subprocess.Popen(["true"])  # noqa: S603, S607
    exited.wait()
    waiting(monkeypatch, card, address=ADDRESS, pid=exited.pid)
    assert send(card) == 1 and fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent's session is gone"
    waiting(monkeypatch, card, address=ADDRESS, pid=os.getpid())
    assert send(card) == 0
    waiting(monkeypatch, card, address=ADDRESS, pid=2**70)  # out of range: unknown, so alive
    assert send(card) == 0


def test_a_dialog_takes_nothing(card, fake, monkeypatch, capsys):
    hook(monkeypatch, card, "ask", address=ADDRESS, **QUESTION)
    assert target(card) is None
    assert send(card) == 1
    assert fake.calls == [] and capsys.readouterr().out.startswith("Not sent:")
    assert snap(card)["reply"] is False


def test_a_nowait_ask_takes_a_prompt_after_stop(card, fake, monkeypatch):
    hook(monkeypatch, card, "ask", hook_event_name="PostToolUse", tool_name="request_user_input", tool_input={}, address=ADDRESS)
    hook(monkeypatch, card, "stop", address=ADDRESS)
    assert send(card) == 0
    assert fake.calls == [("prompt", "t1", "go on")]


def test_no_address_no_reply(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card)
    assert target(card) is None
    assert send(card) == 1 and fake.calls == []


def test_an_older_session_with_an_address_takes_it(card, fake, monkeypatch):
    waiting(monkeypatch, card, "s1", address={"multiplexer": "herdr-core", "pane": "old"})
    waiting(monkeypatch, card, "s2")
    assert send(card) == 0
    assert fake.calls == [("prompt", "old", "go on")]


def test_a_gone_agent(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    fake.alive = False
    assert send(card) == 1 and fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent's session is gone"


def test_a_reused_pid_is_not_the_agent(card, fake, monkeypatch, capsys):
    real = core.run
    printed = ["Mon Dec  7 10:00:00 2026"]
    monkeypatch.setattr(core, "run", lambda argv, **kw: printed[0] if argv[:1] == ["ps"] else real(argv, **kw))
    waiting(monkeypatch, card, address=ADDRESS, pid=os.getpid())
    assert send(card) == 0
    fake.calls.clear()
    printed[0] = "Tue Dec  8 11:11:11 2026"
    assert send(card) == 1 and fake.calls == []
    assert capsys.readouterr().out.strip().endswith("Not sent: the agent's session is gone")


def ps_says(monkeypatch, answer):
    real = core.run

    def run(argv, **kw):
        if argv[:1] != ["ps"]:
            return real(argv, **kw)
        if answer[0] is None:
            raise core.CommandError("ps: exit 1")
        return answer[0]
    monkeypatch.setattr(core, "run", run)


def test_a_failed_ps_keeps_the_start_time_of_the_same_pid_and_drops_it_for_a_new_one(card, fake, monkeypatch):
    answer = ["Mon Dec  7 10:00:00 2026"]
    ps_says(monkeypatch, answer)
    waiting(monkeypatch, card, address=ADDRESS, pid=os.getpid())
    answer[0] = None
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=ADDRESS, pid=os.getpid())
    [session] = track.sessions(card["card"])
    assert session["started"] == "Mon Dec  7 10:00:00 2026"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=ADDRESS, pid=os.getppid())
    [session] = track.sessions(card["card"])
    assert "started" not in session


def test_ps_runs_in_a_fixed_locale_and_time_zone(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "run", lambda argv, **kw: seen.append(kw.get("env")) or "Mon Dec  7 10:00:00 2026")
    track.start_time(os.getpid())
    assert seen[0]["LC_ALL"] == "C" and seen[0]["TZ"] == "UTC0" and seen[0]["PATH"] == os.environ["PATH"]


def test_alive_is_false_when_ps_cannot_find_the_pid(monkeypatch):
    ps_says(monkeypatch, [None])
    assert track.alive(os.getpid(), "Mon Dec  7 10:00:00 2026") is False
    assert track.alive(os.getpid()) is True


def test_blocked_and_unconfirmed(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    fake.raises = multiplexers.Blocked("dialog")
    assert send(card) == 1
    assert capsys.readouterr().out.strip() == "Not sent: a dialog is open in the agent's terminal"
    fake.raises = core.CommandError("boom")
    assert send(card) == 1
    assert capsys.readouterr().out.startswith("Delivery could not be confirmed")


def test_the_text_is_one_line_and_not_empty(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    assert send(card, "  ") == 1
    assert capsys.readouterr().out.strip() == "Not sent: the message is empty" and fake.calls == []
    assert send(card, "a\nb   c") == 0
    assert fake.calls == [("prompt", "t1", "a b c")]


def test_control_characters_are_dropped(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    assert send(card, "a\x1b[201~b\x03c\x04 \x7f\x85d") == 0
    assert fake.calls == [("prompt", "t1", "a[201~bc d")]
    assert send(card, "\x1b\x03\x04") == 1
    assert capsys.readouterr().out.strip().endswith("Not sent: the message is empty")


def test_hc_terminal_id_is_removed(card, fake, monkeypatch):
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    waiting(monkeypatch, card, address=ADDRESS)
    assert send(card) == 0 and fake.env is None


def test_no_run_json(monkeypatch, standalone_home, capsys):
    fake = Fake()
    monkeypatch.setattr(multiplexers, "get", lambda name: fake)
    assert cli.standalone(["reply", "t_nope", "--text", "x"]) == 1
    assert capsys.readouterr().out.startswith("Not sent:") and fake.calls == []


@pytest.mark.parametrize("kind", ["question", "permission"])
def test_an_open_request_wins_over_the_session_file(card, fake, monkeypatch, kind):
    hook(monkeypatch, card, "ask", address=ADDRESS, **QUESTION)
    decisions.create(kind, card["card"], questions=[], choices=[])
    hook(monkeypatch, card, "prompt", address=ADDRESS, **TOOL)
    hook(monkeypatch, card, "prompt", address=ADDRESS, **TOOL)
    assert target(card) is None
    assert snap(card)["reply"] is False
    assert send(card) == 1 and fake.calls == []


def test_a_request_of_another_session_does_not_stop_a_chats_reply(card, fake, monkeypatch):
    def chat_takes():
        return track.reply_to(runs.load(card["card"]), time.time(), session="s1") is not None

    waiting(monkeypatch, card, address=ADDRESS)
    decisions.create("permission", card["card"], questions=[], choices=[], session="s2")
    assert target(card) is None and chat_takes()  # the run has a dialog open, but it is not this chat's
    decisions.create("permission", card["card"], questions=[], choices=[], session="s1")
    assert not chat_takes()


def test_a_request_no_session_owns_stops_a_chats_reply(card, fake, monkeypatch):
    waiting(monkeypatch, card, address=ADDRESS)
    decisions.create("question", card["card"], questions=[], choices=[])
    assert track.reply_to(runs.load(card["card"]), time.time(), session="s1") is None


def test_a_release_request_does_not_stop_a_reply(card, fake, monkeypatch):
    """The run's first pull request merged and its Release request is open; the agent goes on in the same worktree."""
    waiting(monkeypatch, card, address=ADDRESS)
    decisions.create("question", card["card"], held=True, wait=None, run={"repo": "o/r", "kind": "adhoc"},
                     release={"ask": "release", "repo": "o/r", "branch": "production", "sha": "c3", "changes": []},
                     questions=[{"text": "Release it?", "header": "Release", "multi": False, "options": []}], choices=[[]])
    assert snap(card)["reply"] is True and send(card) == 0


def test_a_merge_request_does_not_stop_a_reply(card, fake, monkeypatch):
    waiting(monkeypatch, card, address=ADDRESS)
    decisions.create("build", card["card"], questions=[], choices=[])
    assert send(card) == 0


def test_a_note_on_a_full_access_merge_request_is_typed_to_the_agent_and_the_request_stays(card, fake, monkeypatch):
    waiting(monkeypatch, card, address=ADDRESS)
    core.save_json(runs.run_dir(card["card"]) / "pr.json", {"at": time.time(), "state": "ready", "number": 3,
                                                           "url": "https://github.com/o/r/pull/3", "head": "h1"})
    req = decisions.create("build", card["card"], run={"repo": "o/r", "kind": "full-access"}, head="h1", pr="https://github.com/o/r/pull/3", actions=["merge"],
                           choices=[["Merge PR #3"]], questions=[{"text": "PR #3 is ready. Merge it?", "header": "Build",
                                                                 "multi": False, "options": [{"label": "Merge PR #3", "description": ""}]}])
    monkeypatch.setattr(decisions, "obsolete", lambda req: None)  # the pull request is not read here
    assert cli.standalone(["decisions", "answer", req["id"], "--text", "fix the conflict with main"]) == 0
    assert fake.calls == [("prompt", "t1", "fix the conflict with main")]
    assert decisions.load(req["id"])["status"] == "open"
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "ready"  # the note is typed at ready too, not only at waiting


def merge_request(card):
    return decisions.create("build", card["card"], run={"repo": "o/r", "kind": "full-access"}, head="h1", pr="https://github.com/o/r/pull/3", actions=["merge"],
                            choices=[["Merge PR #3"]], questions=[{"text": "PR #3 is ready. Merge it?", "header": "Build",
                                                                  "multi": False, "options": [{"label": "Merge PR #3", "description": ""}]}])


def test_a_note_on_a_closed_full_access_request_is_not_typed(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    req = merge_request(card)
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    assert cli.standalone(["decisions", "answer", req["id"], "--text", "fix it"]) == 1
    assert "already answered or ended" in capsys.readouterr().out
    assert fake.calls == []


def test_a_note_that_equals_a_choice_label_is_that_choice_not_a_reply(card, fake, monkeypatch):
    waiting(monkeypatch, card, address=ADDRESS)
    req = merge_request(card)
    monkeypatch.setattr(decisions, "obsolete", lambda req: None)
    monkeypatch.setattr(decisions, "unready", lambda req, now=None: None)  # ready: the label is then taken as the choice
    monkeypatch.setattr(decisions, "execute", lambda *a, **k: None)
    cli.standalone(["decisions", "answer", req["id"], "--text", "Merge PR #3"])
    assert fake.calls == []
    assert decisions.load(req["id"])["answer"] == {"action": "merge"}



def test_a_stale_reply_does_not_type_into_an_unavailable_run(card, fake, tree, monkeypatch):
    waiting(monkeypatch, card, address=ADDRESS)
    assert target(card)
    tree["wt"].rename(tree["wt"].with_name("moved"))
    assert send(card) == 1 and fake.calls == []


HERD = {"multiplexer": "herdr-core", "pane": "t1"}
MANY = "one\n  two  \n\n\n\nthree\x1b[31m\x03"


def test_a_pasting_multiplexer_keeps_the_lines(card, fake, monkeypatch):
    monkeypatch.setattr(chat, "LINES", frozenset({("herdr-core", None)}))
    waiting(monkeypatch, card, address=HERD)
    assert send(card, MANY) == 0
    assert fake.calls == [("prompt", "t1", "one\n  two\n\nthree[31m")]


def test_a_queued_reply_keeps_the_lines(card, fake, monkeypatch):
    monkeypatch.setattr(chat, "LINES", frozenset({("herdr-core", None)}))
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=HERD)
    fake.status = "working"
    assert send(card, MANY) == 0
    assert fake.calls == [("queue", "t1", "one\n  two\n\nthree[31m")]


def test_without_the_gate_the_lines_join(card, fake, monkeypatch):
    monkeypatch.setattr(chat, "LINES", frozenset())
    waiting(monkeypatch, card, address=HERD)
    assert send(card, MANY) == 0
    assert fake.calls == [("prompt", "t1", "one two three[31m")]


def test_only_blank_lines_is_empty(card, fake, monkeypatch, capsys):
    monkeypatch.setattr(chat, "LINES", frozenset({("herdr-core", None)}))
    waiting(monkeypatch, card, address=HERD)
    assert send(card, " \n \n") == 1 and fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the message is empty"


def test_a_reply_names_its_session(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=HERD)
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "s1"]) == 0
    assert fake.calls == [("prompt", "t1", "go on")]
    fake.calls.clear()
    capsys.readouterr()
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "other"]) == 1
    assert fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: this chat is of another session of the agent. Load the page again."


def test_a_chat_reply_goes_to_its_own_session_when_a_newer_one_is_live(card, fake, monkeypatch):
    waiting(monkeypatch, card, address=HERD)
    waiting(monkeypatch, card, session="s2", address={**HERD, "pane": "t2"})
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "s1"]) == 0
    assert fake.calls == [("prompt", "t1", "go on")]


def test_a_chat_reply_follows_its_own_sessions_state(card, fake, monkeypatch, capsys):
    other = {**HERD, "pane": "t2"}
    waiting(monkeypatch, card, address=HERD)
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", session_id="s2", address=other)
    hook(monkeypatch, card, "ask", session_id="s2", address=other, **QUESTION)  # a dialog in the other agent's terminal
    assert snap(card)["chat"]["id"] == "s1" and snap(card)["chat"]["reply"] is True and snap(card)["reply"] is False
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "s1"]) == 0
    assert fake.calls == [("prompt", "t1", "go on")]
    fake.calls.clear()
    capsys.readouterr()
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "s2"]) == 1 and fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: this chat is of another session of the agent. Load the page again."
    hook(monkeypatch, card, "ask", session_id="s1", address=HERD, **QUESTION)
    assert snap(card)["chat"]["reply"] is False and snap(card)["chat"]["state"] == "blocked"
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "s1"]) == 1 and fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent has a dialog open, or its session has no terminal to type into"


def test_a_send_of_a_chat_that_moved_on_types_nothing(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, session="old", address=HERD)  # it died with no SessionEnd: no pid, nobody knows
    waiting(monkeypatch, card, session="new", address=HERD)  # the next agent in the same terminal
    assert cli.standalone(["reply", card["card"], "--text", "for the old one", "--session", "old"]) == 1 and fake.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: this chat is of another session of the agent. Load the page again."
    assert cli.standalone(["reply", card["card"], "--text", "go on", "--session", "new"]) == 0


def test_an_agent_cannot_send_the_reply_of_a_person(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=HERD)
    for name in ("MUSTER_RELAY", "MUSTER_PANE"):
        monkeypatch.setenv(name, "abc")
        assert send(card) == 1 and fake.calls == []
        assert capsys.readouterr().out.strip() == "Not sent: an agent cannot send a message for the person"
        monkeypatch.delenv(name)
    assert send(card) == 0


def test_many_lines_keeps_words_apart_at_a_tab_and_breaks_at_a_unicode_separator():
    assert track.many_lines("a\tb\x0bc\x0cd") == "a    b c d"
    assert track.many_lines("x\u2028y\u2029z") == "x\ny\nz"


SID = "5f0c2a9e-0000-4000-8000-000000000001"


def test_status_names_the_chat_of_a_terminal_session(card, fake, monkeypatch):
    assert snap(card)["chat"] is None                                    # no session
    waiting(monkeypatch, card, session=SID, address=ADDRESS)
    monkeypatch.setattr(chat, "LINES", frozenset({("herdr-core", None)}))
    monkeypatch.setattr(chat, "INTERRUPT", frozenset())
    assert snap(card)["chat"] == {"id": SID, "agent": None, "lines": True, "interrupt": False, "state": "idle", "reply": True}
    monkeypatch.setattr(chat, "LINES", frozenset())
    monkeypatch.setattr(chat, "INTERRUPT", frozenset({("herdr-core", None)}))
    assert snap(card)["chat"] == {"id": SID, "agent": None, "lines": False, "interrupt": True, "state": "idle", "reply": True}
    hook(monkeypatch, card, "ask", session_id=SID, address=ADDRESS, **QUESTION)
    assert snap(card)["chat"]["state"] == "blocked"


def test_status_names_no_chat_for_a_relay_session(card, fake, monkeypatch):
    waiting(monkeypatch, card, session=SID, address={"multiplexer": "relay", "pane": "r1"}, agent="claude")
    assert snap(card)["chat"] is None


def test_nowait_question_reply_is_bound_to_all_questions_and_the_occurrence(card, fake, monkeypatch):
    questions = [{"title": "Color?", "options": [{"label": "Blue"}]}, {"question": "Size?", "options": ["Small"]}]

    monkeypatch.setattr(track.time, "time_ns", lambda: 123)

    def ask(session="s1", address=ADDRESS):
        hook(monkeypatch, card, "ask", session_id=session, address=address, hook_event_name="PostToolUse",
             tool_name="request_user_input_async", tool_input={"questions": questions})

    ask()
    first = snap(card)["ask"]
    assert first["questions"] == [{"text": "Color?", "options": ["Blue"]}, {"text": "Size?", "options": ["Small"]}]
    hook(monkeypatch, card, "stop", session_id="s1", address=ADDRESS)
    assert snap(card)["ask"] == first
    monkeypatch.setattr(fake, "agent", lambda pane: ask() or {"agent_status": "idle"})
    assert cli.standalone(["reply", card["card"], "--text=Color? Blue", "--expect-ask", first["id"]]) == 1
    assert not fake.calls
    second = snap(card)["ask"]
    assert second["id"] != first["id"] and second["questions"] == first["questions"]
    monkeypatch.setattr(fake, "agent", lambda pane: {"agent_status": "idle"})
    assert cli.standalone(["reply", card["card"], "--text=Color? Blue", "--expect-ask", second["id"]]) == 0
    assert fake.calls == [("prompt", "t1", "Color? Blue")]

    fake.calls.clear()
    hook(monkeypatch, card, "prompt", session_id="s1", address=ADDRESS)
    ask("s2", {**ADDRESS, "pane": "t2"})
    assert snap(card)["ask"]["id"] != second["id"]
    assert cli.standalone(["reply", card["card"], "--text=Color? Blue", "--expect-ask", second["id"]]) == 1
    assert not fake.calls


@pytest.mark.parametrize("during_lookup", [False, True])
def test_reply_expecting_no_question_refuses_a_new_ask(card, fake, monkeypatch, during_lookup):
    waiting(monkeypatch, card, address=ADDRESS)
    args = ["reply", card["card"], "--text=go on", "--expect-ask="]
    assert cli.standalone(args) == 0
    assert fake.calls == [("prompt", "t1", "go on")]
    fake.calls.clear()

    def ask():
        hook(monkeypatch, card, "ask", address=ADDRESS, hook_event_name="PostToolUse",
             tool_name="request_user_input_async", tool_input={"questions": [{"title": "Color?"}]})

    if during_lookup:
        monkeypatch.setattr(fake, "agent", lambda pane: ask() or {"agent_status": "idle"})
    else:
        ask()
    ret = cli.standalone(args)
    assert ret == 1 and not fake.calls
    assert send(card) == 0 and fake.calls == [("prompt", "t1", "go on")]


def test_an_off_branch_reply_is_withheld_in_status_and_cli(card, fake, tree, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    subprocess.run(["git", "-C", str(tree["wt"]), "checkout", "-b", "feat/other"], check=True, capture_output=True)
    row = snap(card)
    assert row["worktree_presence"] == "available" and row["reply"] is False
    assert "feat/other" in row["why"]
    assert send(card) == 1 and fake.calls == []
    assert "feat/other" in capsys.readouterr().out


def test_reply_rechecks_after_reading_the_terminal(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address=ADDRESS)
    agent = fake.agent

    def switched(pane):
        subprocess.run(["git", "-C", card["cwd"], "checkout", "--detach"], check=True, capture_output=True)
        return agent(pane)

    monkeypatch.setattr(fake, "agent", switched)
    assert send(card) == 1 and fake.calls == []
    assert "detached HEAD" in capsys.readouterr().out



def test_moved_relay_cannot_take_reply_from_old_track(card, monkeypatch, fake):
    from muster import relay

    address = {"multiplexer": "relay", "pane": "r1"}
    run = runs.load(card["card"])
    track.hooked(run, "stop", {"session_id": "s1", "address": address, "agent": "claude"})
    monkeypatch.setattr(relay, "registry", lambda _: {"track": "/other", "track_version": 1})
    assert target(card) is None
    assert not track.delivery_sessions(card["card"])
    assert send(card) == 1 and fake.calls == []


def test_moved_native_terminal_leaves_its_previous_run_without_chat_or_reply(card, fake, monkeypatch):
    waiting(monkeypatch, card, session=SID, address=ADDRESS, agent="claude")
    fake.track_address = lambda pane: "/different-track"
    assert chat.session_of(card["card"]) is None
    assert target(card) is None
    assert send(card) == 1 and fake.calls == []


def test_orca_reply_refusal_is_distinct_from_unknown_delivery(card, fake, monkeypatch, capsys):
    waiting(monkeypatch, card, address={"multiplexer": "orca", "pane": "term_original"})
    observed = {"agent_status": "idle", "terminal": {"handle": "term_original"}}
    monkeypatch.setattr(fake, "agent", lambda pane: observed)

    def refuse(pane, text, *, expected_agent):
        assert expected_agent is observed
        raise multiplexers.Refused("cannot prove agent ownership; use the terminal")

    monkeypatch.setattr(fake, "prompt", refuse)
    assert send(card) == 1
    assert capsys.readouterr().out.strip() == "Not sent: cannot prove agent ownership; use the terminal"


def test_native_move_after_reply_selection_sends_nothing(card, fake, monkeypatch):
    owner = {"pid": 123, "started": "one"}
    address = {"multiplexer": "orca", "pane": "term1"}
    path = track.binding_path("orca", "term1")
    monkeypatch.setattr(track, "native_owner", lambda *args: owner)
    core.save_json(path, {"owner": owner, "track": card["cwd"], "card": card["card"], "at": 1})
    track.hooked(card, "stop", {"session_id": "s1", "native_track": True,
                                "native_reporter": 123, "address": address})

    def moved(pane):
        core.save_json(path, {"owner": owner, "track": "/other", "card": None, "at": time.time()})
        return {"pane": pane, "agent_status": "idle"}

    monkeypatch.setattr(fake, "agent", moved)
    assert send(card) == 1
    assert fake.calls == []


# pi and omp: the inbox, never the terminal (docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)

TMUX = {"multiplexer": "tmux", "pane": "tmux:1"}
THREAD = "01a29439-9495-7851-8bba-74ca7ba5ae45"
SERVER = {"socket": "/tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock", "pid": os.getpid(), "started": "STARTED"}


def test_a_codex_hook_with_its_server_saves_the_address(card, monkeypatch):
    monkeypatch.setattr(track, "start_time", lambda pid: "STARTED")
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD, codex=SERVER)
    assert saved(card, THREAD)["codex"] == SERVER and saved(card, THREAD)["session"] == THREAD
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id="s2", codex={**SERVER, "started": "OTHER"})
    assert "codex" not in saved(card, "s2")  # another process now has that pid: no address
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id="s3", codex={**SERVER, "socket": "x.sock"})
    assert "codex" not in saved(card, "s3")


def test_a_codex_resumed_by_hand_without_a_server_loses_the_old_address(card, monkeypatch):
    monkeypatch.setattr(track, "start_time", lambda pid: "STARTED")
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD, codex=SERVER)
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD)
    assert "codex" not in saved(card, THREAD)  # a dead address would refuse the message that codex queue takes


def test_a_codex_hook_that_found_no_server_keeps_a_live_one(card, monkeypatch):
    monkeypatch.setattr(track, "start_time", lambda pid: "STARTED")
    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD, codex=SERVER)
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD)  # one ps in the hook failed
    assert saved(card, THREAD)["codex"] == SERVER


@pytest.fixture
def server(monkeypatch, card):
    """codex_server's operations, recorded; each gives the next of .answers, else ok with a busy turn t-1."""
    from muster import codex_server

    made = Namespace(seen=[], answers=[])

    def op(name):
        def call(address, *args):
            made.seen.append((name, address, *args))
            return made.answers.pop(0) if made.answers else ("ok", {"ok": True, "state": "busy", "turn": "t-1"})
        return call

    for name in ("start", "follow_up", "steer", "interrupt", "inspect"):
        monkeypatch.setattr(codex_server, name, op(name))
    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    monkeypatch.setattr(track, "start_time", lambda pid: "STARTED")
    return made


def codex(monkeypatch, card, event="stop", **extra):
    keys = {"agent": "codex", "session_id": THREAD, "codex": SERVER, **extra}
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=TMUX, **keys)
    if event == "stop":
        hook(monkeypatch, card, "stop", address=TMUX, **keys)


def test_a_reply_to_a_stopped_codex_starts_a_turn_by_its_server(card, server, monkeypatch, capsys):
    codex(monkeypatch, card)
    assert send(card, "go\n on") == 0 and said(capsys) == "Sent to the agent."
    assert server.seen == [("start", {**SERVER, "thread": THREAD}, "go\n on", "human")]


def test_a_reply_to_a_working_codex_is_one_follow_up(card, server, monkeypatch, capsys):
    codex(monkeypatch, card, "prompt")
    assert send(card) == 0
    assert said(capsys) == ("Sent to the agent. It works now and takes the message when its turn ends. If the turn is "
                            "stopped, the message waits for the next turn.")
    assert server.seen == [("follow_up", {**SERVER, "thread": THREAD}, "go on", "human")]


def test_a_codex_started_by_hand_gets_its_reply_with_no_server_address(card, server, monkeypatch, capsys):
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD)
    assert send(card) == 0
    assert server.seen == [("start", {"socket": None, "pid": None, "started": None, "thread": THREAD}, "go on", "human")]


def test_stop_of_a_working_codex_names_the_turn_its_server_gave(card, server, monkeypatch, capsys):
    codex(monkeypatch, card, "prompt")
    assert cli.standalone(["interrupt", card["card"]]) == 0 and said(capsys) == "Stopped."
    assert [s[0] for s in server.seen] == ["inspect", "interrupt"] and server.seen[1][2] == "t-1"


def test_a_codex_started_by_hand_has_no_stop_and_says_why(card, server, monkeypatch, capsys):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=TMUX, agent="codex", session_id=THREAD)
    assert snap(card)["chat"]["interrupt"] is False and snap(card)["chat"]["reply"] is True
    assert cli.standalone(["interrupt", card["card"]]) == 1
    assert said(capsys) == "Not stopped: " + agent_inbox.NO_SERVER and server.seen == []
    codex(monkeypatch, card, "prompt")  # the same thread, now with its server
    assert snap(card)["chat"]["interrupt"] is True


def test_a_launch_thread_is_the_newest_live_session_since_its_first_prompt(tmp_path):
    launch = {"settings": "/s-1", "prompt": {"at": 10, "session": "s1"}}
    assert launcher.thread_of(tmp_path, launch) == "s1"  # no receipts yet
    launcher.prompt_seen(tmp_path, {"prompt": "brief", "session_id": "s1"}, at=11)
    launcher.prompt_seen(tmp_path, {"prompt": "after /new", "session_id": "s2"}, at=12)  # a person's /new, then a prompt
    assert launcher.thread_of(tmp_path, launch) == "s2"
    launcher.session_ended(tmp_path, {"session_id": "s2"}, at=13)
    assert launcher.thread_of(tmp_path, launch) == "s1"
    core.save_json(tmp_path / "run.json", {"pipeline_state": {"sessions": [
        {"settings": "/s-2", "prompt": {"session": "s3"}}]}})
    launcher.prompt_seen(tmp_path, {"prompt": "a sibling's brief", "session_id": "s3"}, at=14)
    assert launcher.thread_of(tmp_path, launch) == "s1"
    core.save_json(tmp_path / "run.json", {"pipeline_state": {"sessions": [  # its record does not name its session yet
        {"settings": "/s-2", "prompt": {"state": "sending"}, "sha256": hashlib.sha256(b"a sibling's brief").hexdigest()}]}})
    assert launcher.thread_of(tmp_path, launch) == "s1"
    launcher.prompt_seen(tmp_path, {"prompt": "before", "session_id": "s4"}, at=9)  # before this launch's first prompt
    assert launcher.thread_of(tmp_path, launch) == "s1"
    assert launcher.thread_of(tmp_path, {"prompt": {"state": "sending"}}) is None


def test_a_coordinator_message_reaches_codex_by_its_server(server, monkeypatch, tmp_path, capsys):
    import argparse

    launch = {"pane": "w1:p1", "multiplexer": "herdr", "kind": "codex", "path": "/w", "owner": "t_1",
              "codex": SERVER, "prompt": {"state": "working", "session": THREAD}}
    run = {"card": "t_1", "pane": "w1:p1", "worktree": "/w", "launch": launch}
    monkeypatch.setattr(runs, "load", lambda name: run)
    monkeypatch.setattr(status, "worktree_own", lambda name, path: True)
    monkeypatch.setattr(track, "branch_refusal", lambda record: None)
    monkeypatch.setattr(stopping, "cancelled", lambda name: False)
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    message = tmp_path / "message.txt"
    message.write_text("check the tests")
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    assert track.message(parser.parse_args(["message", "t_1", "--file", str(message)])) == 0
    envelope = "Sent at the human's request. Decode the JSON string and do it: " + json.dumps("check the tests")
    assert server.seen == [("follow_up", {**SERVER, "thread": THREAD}, envelope, "coordinator")]
NO_INBOX = "This agent has no inbox. Restart this agent."


class Typed:
    """A multiplexer that must not be asked anything."""

    def __getattr__(self, name):
        raise AssertionError(f"the terminal was used: {name}")


class Inbox:
    """A live inbox whose agent gives the next of the answers to each command."""

    def __init__(self, tmp_path):
        self.dirs, self.seen, self.answers, self.over = agent_inbox.for_launch(tmp_path, 1), [], [], threading.Event()
        self.keys = {"inbox": str(self.dirs[0]), "outbox": str(self.dirs[1])}
        self.ready()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def ready(self):
        (self.dirs[1] / "ready.json").write_text(json.dumps({"kind": "pi", "session": "s1", "pid": os.getpid(),
                                                             "started": track.start_time(os.getpid())}))

    def run(self):
        taken = set()
        while not self.over.wait(0.01):
            for path in sorted(self.dirs[0].glob("*.json")):
                if path.name in taken:
                    continue
                taken.add(path.name)
                command = json.loads(path.read_text())
                self.seen.append({k: v for k, v in command.items() if k != "id"})
                answer = self.answers.pop(0) if self.answers else {"ok": True}
                if answer is not None:
                    tmp = self.dirs[1] / (path.name + ".tmp")
                    tmp.write_text(json.dumps(answer))
                    tmp.rename(self.dirs[1] / path.name)


@pytest.fixture
def box(tmp_path, monkeypatch, card):
    monkeypatch.setattr(multiplexers, "get", lambda name: Typed())
    made = Inbox(tmp_path / "box")
    yield made
    made.over.set()
    made.thread.join()


def pi(monkeypatch, card, event="stop", **extra):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=TMUX, **{"agent": "pi", **extra})
    if event == "stop":
        hook(monkeypatch, card, "stop", address=TMUX, **{"agent": "pi", **extra})


def said(capsys):
    return capsys.readouterr().out.strip()


INBOX_KIND = ("pi", "omp", "claude")


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_a_reply_to_a_working_agent_is_one_follow_up(card, box, monkeypatch, capsys, agent):
    pi(monkeypatch, card, "prompt", agent=agent, **box.keys)
    assert send(card, "one\n  two\tthree") == 0
    assert said(capsys) == "Sent to the agent. It works now and takes the message when its turn ends."
    assert box.seen == [{"op": "follow_up", "origin": "human", "text": "one\n  two\tthree", "session": "s1"}]


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_a_reply_to_a_stopped_agent_starts_a_turn(card, box, monkeypatch, capsys, tmp_path, agent):
    pi(monkeypatch, card, agent=agent, **box.keys)
    p = png(tmp_path)
    assert send_image(card, "go", p) == 0 and said(capsys) == "Sent to the agent."
    assert box.seen == [{"op": "start", "origin": "human", "text": "go\n\nPicture: " + p, "session": "s1"}]


def test_a_start_refused_by_a_new_turn_is_sent_once_more_as_follow_up(card, box, monkeypatch, capsys):
    pi(monkeypatch, card, **box.keys)
    box.answers = [{"ok": False, "refused": "a turn runs"}, {"ok": False, "refused": "a turn runs"}]
    assert send(card) == 1 and said(capsys) == "Not sent: a turn runs"
    assert [c["op"] for c in box.seen] == ["start", "follow_up"]


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_another_refusal_is_not_sent_again(card, box, monkeypatch, capsys, agent):
    pi(monkeypatch, card, agent=agent, **box.keys)  # the reader's session is another (after /clear): it says so
    box.answers = [{"ok": False, "refused": "another session"}]
    assert send(card) == 1 and said(capsys) == "Not sent: another session" and len(box.seen) == 1


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_no_answer_is_unconfirmed_and_never_sent_again(card, box, monkeypatch, capsys, agent):
    pi(monkeypatch, card, agent=agent, **box.keys)
    real = agent_inbox.send
    monkeypatch.setattr(agent_inbox, "send", lambda *a, **kw: real(*a, **{**kw, "wait": 0.3}))
    box.answers = [None]
    assert send(card) == 1 and said(capsys).startswith("Delivery could not be confirmed")
    assert len(box.seen) == 1


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_no_usable_inbox_is_refused_with_the_reason(card, box, monkeypatch, capsys, agent):
    pi(monkeypatch, card, agent=agent)  # an agent started before it had an inbox
    assert send(card) == 1 and said(capsys) == NO_INBOX
    pi(monkeypatch, card, agent=agent, **box.keys)
    (box.dirs[1] / "ready.json").unlink()
    assert send(card) == 1 and said(capsys) == NO_INBOX and box.seen == []


def test_a_text_the_inbox_cannot_take_is_refused(card, box, monkeypatch, capsys):
    pi(monkeypatch, card, **box.keys)
    assert send(card, "x" * 65537) == 1
    assert said(capsys) == "Not sent: the message is longer than 65536 characters" and box.seen == []
    assert send(card, " \n ") == 1 and said(capsys) == "Not sent: the message is empty"


def test_a_relay_that_holds_pi_stays_on_the_relay(card, fake, monkeypatch):
    from muster import relay

    monkeypatch.setattr(relay, "registry", lambda _: {"track": str(Path(card["cwd"]).resolve()), "track_version": 1})
    track.hooked(runs.load(card["card"]), "stop", {"session_id": "s1", "address": {"multiplexer": "relay", "pane": "r1"}, "agent": "pi"})
    assert send(card) == 0 and [c[:3] for c in fake.calls] == [("prompt", "r1", "go on")]


def stop(card):
    return cli.standalone(["interrupt", card["card"]])


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_stop_inspects_then_interrupts_that_turn(card, box, monkeypatch, capsys, agent):
    pi(monkeypatch, card, "prompt", agent=agent, **box.keys)
    box.answers = [{"ok": True, "session": "s1", "state": "busy", "turn": 7, "waiting": None}]
    assert stop(card) == 0 and said(capsys) == "Stopped."
    assert box.seen == [{"op": "inspect"}, {"op": "interrupt", "turn": 7, "session": "s1"}]


@pytest.mark.parametrize("answers, line", [
    ([{"ok": True, "state": "idle", "turn": 7}], "Not stopped: the agent is not working"),
    ([{"ok": True, "state": "busy"}], "Stop could not be confirmed: look at the agent's terminal"),
    ([{"ok": True, "state": "busy", "turn": 7}, {"ok": False, "refused": "not the current turn"}], "Not stopped: not the current turn"),
])
def test_a_stop_that_does_not_happen_says_why(card, box, monkeypatch, capsys, answers, line):
    pi(monkeypatch, card, "prompt", **box.keys)
    sent, box.answers = len(answers), list(answers)
    assert stop(card) == 1 and said(capsys) == line and len(box.seen) == sent


@pytest.mark.parametrize("agent", INBOX_KIND)
def test_stop_without_an_inbox_says_so(card, box, monkeypatch, capsys, agent):
    pi(monkeypatch, card, "prompt", agent=agent)
    assert stop(card) == 1 and said(capsys) == NO_INBOX and box.seen == []


def test_hooked_keeps_the_inbox_and_takes_only_two_absolute_paths(card, box, monkeypatch):
    pi(monkeypatch, card, **box.keys)
    for bad in ({}, {"inbox": "in", "outbox": "/out"}, {"inbox": "/in"}, {"inbox": ["/in"], "outbox": "/out"}):
        pi(monkeypatch, card, **bad)
        [session] = track.sessions(card["card"])
        assert {k: session[k] for k in ("inbox", "outbox")} == box.keys


@pytest.mark.parametrize("kind", INBOX_KIND)
@pytest.mark.parametrize("multiplexer", ["tmux", "herdr", "herdr-core", "orca"])
def test_a_coordinators_message_reaches_a_role_by_its_inbox(box, monkeypatch, tmp_path, capsys, multiplexer, kind):
    launch = {"pane": "p", "multiplexer": multiplexer, "kind": kind, "path": "/w", "owner": "t_1",
              "prompt": {"state": "working", "session": "s1"}, **box.keys}
    run = {"card": "t_1", "branch": "b", "role": "coder", "pane": "p", "worktree": "/w", "launch": launch}
    monkeypatch.setattr(runs, "load", lambda card: run)
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)
    monkeypatch.setattr(track, "branch_refusal", lambda record: None)
    monkeypatch.setattr(stopping, "cancelled", lambda card: False)
    path = tmp_path / "m.txt"
    path.write_text("first\nsecond")
    args = Namespace(card="t_1", file=str(path))
    assert track.message(args) == 0 and said(capsys) == "Sent to the agent."
    assert box.seen == [{"op": "follow_up", "origin": "coordinator", "session": "s1", "text":
                         'Sent at the human\'s request. Decode the JSON string and do it: "first\\nsecond"'}]
    del launch["inbox"]
    assert track.message(args) == 1 and said(capsys) == NO_INBOX
    launch["kind"] = "codex"  # an engine Codex with no server address: from before stage 3b
    assert track.message(args) == 1 and said(capsys) == NO_INBOX
    assert len(box.seen) == 1


def test_a_coordinators_message_reaches_the_inbox_the_engine_saved_at_launch(card, box, monkeypatch, tmp_path, capsys):
    run = {"card": "t_1", "repo": "o/r", "clone": "/c", "branch": "fix/x", "base": "main", "title": "T", "role": "coder",
           "pane": "p", "worktree": "/w", "launch": {"kind": "pi"}}
    monkeypatch.setattr(launcher, "worktree_path", lambda clone, branch: "/w")
    run["launch"] = pipeline.plan_session(run, 1, "coder", "openai/m", "brief")
    run["launch"].update(pane="p", prompt={"state": "working"})
    monkeypatch.setattr(runs, "load", lambda card: run)
    monkeypatch.setattr(status, "worktree_own", lambda card, path: True)
    monkeypatch.setattr(track, "branch_refusal", lambda record: None)
    monkeypatch.setattr(stopping, "cancelled", lambda card: False)
    (tmp_path / "m.txt").write_text("go")
    role = Inbox(runs.run_dir("t_1"))
    try:
        assert track.message(Namespace(card="t_1", file=str(tmp_path / "m.txt"))) == 0
    finally:
        role.over.set()
        role.thread.join()
    assert said(capsys) == "Sent to the agent." and [c["origin"] for c in role.seen] == ["coordinator"] and box.seen == []


def test_a_shut_in_roles_event_file_cannot_name_an_inbox(standalone_home, tmp_path, monkeypatch):
    fed = []
    monkeypatch.setattr(adhoc, "handle", lambda card, event, stdin: fed.append(json.loads(stdin.read())))
    name = f"{int(time.time() * 1000):015d}000000-stop"
    (tmp_path / name).write_text(json.dumps({"hook_event_name": "Stop", "session_id": "s1", "inbox": "/x/in", "outbox": "/x/out"}))
    folder = os.open(tmp_path, os.O_RDONLY)
    try:
        events.take("t_1", folder, name)
    finally:
        os.close(folder)
    [payload] = fed
    assert payload["session_id"] == "s1" and not {"inbox", "outbox"} & set(payload)
