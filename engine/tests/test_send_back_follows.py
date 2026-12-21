"""A send-back finds its builder's worktree at the branch's newest commit on GitHub (issue 227). Real git, as
test_outside_push; only the Codex server is a stand-in."""

import os
import time

import pytest

import muster.agent_inbox as agent_inbox
import muster.codex_server as codex_server
import muster.core as core
import muster.decisions as decisions
import muster.launcher as launcher
import muster.runs as runs
from muster.multiplexers import herdr
from tests.test_outside_push import at, outside, push  # noqa: F401 - outside: fixture
from tests.test_runs import CARD, PR, machine  # noqa: F401 - machine: fixture


@pytest.fixture
def send(outside, monkeypatch):
    """Sends one confirmed feedback request; returns the worktree's commit at the moment the prompt is typed."""
    run = runs.load(CARD)
    directory = runs.run_dir(CARD)
    identity = {"pane": run["pane"], "multiplexer": "herdr", "pid": 123, "started": "original"}
    session_id = "original-session"
    launch = {"path": run["worktree"], "pane": run["pane"], "identity": identity, "multiplexer": "herdr", "kind": "codex",
              "sha256": decisions.text_sha("brief"), "prompt": {"at": time.time(), "session": session_id},
              "codex": {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": "s"}}
    core.save_json(directory / "run.json", {**run, "launch": launch})
    launcher.prompt_seen(directory, {"prompt": "brief", "session_id": session_id})
    monkeypatch.setattr(herdr, "session", lambda rec, *, recheck: (True, identity))
    monkeypatch.setattr(decisions, "view", lambda url, fields: {**outside["machine"]["prs"][0], "headRefName": run["branch"]})
    typed = []

    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    monkeypatch.setattr(codex_server, "inspect", lambda address: (
        "ok", {"ok": True, "session": session_id, "turn": "t-1", "waiting": None,
               "state": "busy" if outside["machine"]["agent"] == "working" else "idle"}))

    def follow_up(address, text, origin):
        typed.append(at(outside))
        launcher.prompt_seen(directory, {"prompt": text, "session_id": session_id})
        return "ok", {"ok": True}
    monkeypatch.setattr(codex_server, "follow_up", follow_up)

    def send():
        req = decisions.create("feedback", CARD, status="answered", answer={"action": "send"}, feedback="Fix it.",
                               run=decisions.run_of(CARD), head=outside["machine"]["prs"][0]["headRefOid"], cycle=1, pr=PR["url"])
        decisions.execute(req["id"])
        return decisions.load(req["id"]), typed
    return send


def test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed(outside, send):
    new = push(outside)
    req, typed = send()
    assert req["delivery"]["phase"] == "delivered" and typed == [new]


def test_the_worktree_follows_in_any_state_the_send_types_into(outside, send):
    outside["machine"]["agent"] = "done"
    new = push(outside)
    req, typed = send()
    assert req["delivery"]["phase"] == "delivered" and typed == [new]


def test_the_worktree_of_an_agent_at_work_stays(outside, send):
    outside["machine"]["agent"] = "working"
    push(outside)
    req, typed = send()
    assert req["delivery"]["phase"] == "waiting" and typed == []
    assert at(outside) == outside["old"]


def test_a_worktree_that_cannot_follow_is_logged_and_the_send_goes_on(outside, send, monkeypatch):
    said = []
    monkeypatch.setattr(runs, "log", said.append)
    (outside["tree"] / "more").write_text("mine")
    push(outside)
    req, typed = send()
    assert req["delivery"]["phase"] == "delivered" and typed == [outside["old"]]
    assert len(said) == 1 and said[0].startswith(f"{CARD} send-back: ")
