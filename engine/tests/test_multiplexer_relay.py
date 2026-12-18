import os

import pytest

import muster.config as config
import muster.multiplexers as multiplexers
import muster.roles as roles
import muster.track as track
from muster import core
from muster.multiplexers import NotReady, herdr_core
from muster.multiplexers import relay as mux

REG = {"id": "r1", "pid": os.getpid(), "started": track.start_time(os.getpid()), "kind": "claude", "cwd": "/launch",
       "track": "/w", "track_version": 1, "state": "working", "seq": 7, "turns": 2}


@pytest.fixture
def regs(monkeypatch):
    table = {"r1": dict(REG)}
    monkeypatch.setattr(mux.process, "registry", lambda id: table.get(id))
    monkeypatch.setattr(mux.process, "listing", lambda: list(table.values()))
    return table


def test_it_is_a_multiplexer():
    assert multiplexers.get("relay").NAME == "relay"
    assert multiplexers.of({"multiplexer": "relay"}) is mux


def test_agent(regs):
    assert mux.agent("r1") == {"agent": "claude", "name": "r1", "cwd": "/w", "foreground_cwd": None,
                               "agent_status": "working", "state_change_seq": 7, "completion_seq": 2,
                               "pane_id": "r1", "workspace_id": "/w"}
    assert mux.agent("nope") is None
    regs["r1"]["state"] = "starting"
    assert mux.agent("r1")["agent_status"] == "relay-starting"
    regs["r1"]["state"] = "gone"
    assert mux.agent("r1") is None
    regs["r1"].update(state="idle", pid=2**22 + 12345)
    assert mux.agent("r1") is None


def test_pane_and_panes(regs):
    assert mux.pane("r1") == {"pane_id": "r1", "workspace_id": "/w"}
    assert mux.pane("x") is None
    assert mux.panes("/w") == [{"pane_id": "r1", "workspace_id": "/w", "terminal_id": "r1", "agent": "claude"}]
    assert mux.panes(REG["cwd"]) == []
    regs["r1"]["state"] = "gone"
    assert mux.pane("r1") is None and mux.panes("/w") == []


def test_prompt_and_queue(monkeypatch):
    sent = []
    answer = {"ok": True}
    monkeypatch.setattr(mux.process, "call", lambda request: sent.append(request) or answer)
    assert mux.prompt("r1", "hi") == "working"
    assert mux.queue("r1", "hi") is None
    assert sent == [{"op": "send", "id": "r1", "text": "hi"}] * 2
    answer = {"ok": False, "why": "no turn"}
    with pytest.raises(core.CommandError, match="no turn"):
        mux.prompt("r1", "hi")

    def down(request):
        raise core.CommandError("server down")

    monkeypatch.setattr(mux.process, "call", down)
    with pytest.raises(core.CommandError, match="server down"):
        mux.queue("r1", "hi")


def test_pictures_go_in_the_request_only_when_there_are_some(monkeypatch):
    sent = []
    monkeypatch.setattr(mux.process, "call", lambda request: sent.append(request) or {"ok": True})
    mux.prompt("r1", "hi", images=["/a.png"])
    mux.queue("r1", "hi", images=["/a.png", "/b.png"])
    mux.prompt("r1", "hi", images=[])
    mux.queue("r1", "hi")
    assert sent == [{"op": "send", "id": "r1", "text": "hi", "images": ["/a.png"]},
                    {"op": "send", "id": "r1", "text": "hi", "images": ["/a.png", "/b.png"]},
                    {"op": "send", "id": "r1", "text": "hi"}, {"op": "send", "id": "r1", "text": "hi"}]


def test_quiet(regs):
    with pytest.raises(NotReady):
        mux.quiet("/w")
    regs["r1"]["state"] = "blocked"
    with pytest.raises(NotReady):
        mux.quiet("/w")
    regs["r1"]["state"] = "starting"
    with pytest.raises(NotReady, match="relay-starting"):
        mux.quiet("/w")
    regs["r1"]["state"] = "idle"
    assert mux.quiet("/w") == [{"pane_id": "r1", "agent_status": "idle"}]


def test_worktree_members_are_herdr_cores():
    for name in ("worktree_path", "worktrees", "create_worktree", "open_worktree"):
        assert getattr(mux, name) is getattr(herdr_core, name)


def test_no_analysis_workspace_and_no_terminal_members():
    with pytest.raises(core.CommandError, match="the relay multiplexer has no terminal for an analysis workspace"):
        mux.open_workspace("/w", "x")
    for name in ("open_tab", "close_tab", "screen", "start_agent", "remove_argv", "analysis_gone", "analysis_check",
                 "close_argv"):
        assert not hasattr(mux, name)


def test_no_role_run_on_the_relay(monkeypatch):
    monkeypatch.setitem(config.settings, "multiplexer", "relay")
    for kind in roles.ROLE_KINDS:
        assert roles.multiplexer_refusal(kind) == (
            "a Sandboxed run needs a terminal for its sandbox, and the relay multiplexer has none: "
            "set multiplexer to herdr, orca or herdr-core")


def test_a_relay_id_is_checked_before_it_names_a_file(tmp_path, monkeypatch):
    from muster import relay

    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    (tmp_path / "x.json").write_text('{"id": "x"}')
    (tmp_path / "relay").mkdir(mode=0o700)
    assert relay.registry("../x") is None
    assert relay.registry(5) is None


def test_an_entry_with_no_pid_is_not_live(regs):
    del regs["r1"]["pid"]
    assert mux.agent("r1") is None
    regs["r1"]["pid"] = "12"
    assert mux.pane("r1") is None


def test_relay_identity_requires_process_start_and_provider_session(regs, monkeypatch):
    from muster import stopping

    rec = {"pane": "r1", "multiplexer": "relay"}
    regs["r1"]["session"] = "conversation"
    proof = stopping.session_identity(rec)
    assert proof == {"multiplexer": "relay", "pane": "r1", "pid": REG["pid"], "started": REG["started"],
                     "session": "conversation"}
    assert stopping.same_session(rec, proof) is True
    regs["r1"]["session"] = "replacement"
    assert stopping.same_session(rec, proof) is False
    monkeypatch.setattr(track, "start_time", lambda _: None)
    assert stopping.same_session(rec, proof) is None
