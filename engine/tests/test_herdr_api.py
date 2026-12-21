"""herdr's socket call (multiplexers.herdr.api), for the one method no herdr command sends, and the fake world's answer."""
import json
import socket
import threading

import pytest

from muster import core, multiplexers
from muster.multiplexers import herdr
from muster.multiplexers.herdr import api as real_api  # conftest replaces herdr.api in every test
from tests.fake_herdr import World, split_start

WRAPPED = ["/bin/zsh", "-lic", '"$@"; exec "$0" -li', "/bin/zsh", "env", "A=1", "claude", "--settings", "s.json"]


def serve(path, answer):
    """A one-request herdr server on a real Unix socket: it keeps the request it got and answers answer(request)."""
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(str(path))
    except PermissionError:
        server.close()
        pytest.skip("this sandbox refuses a Unix socket bind")
    server.listen(1)
    got = []

    def one():
        conn, _ = server.accept()
        with conn, server:
            got.append(json.loads(conn.makefile("rb").readline()))
            conn.sendall(json.dumps(answer(got[0])).encode() + b"\n")

    threading.Thread(target=one, daemon=True).start()
    return got


def test_api_sends_one_json_line_on_the_socket_herdr_names_and_returns_the_result(socket_base, monkeypatch):
    path = socket_base / "h.sock"
    got = serve(path, lambda r: {"id": r["id"], "result": {"type": "layout_apply", "layout": {"root": {"pane_id": "w1:p2"}}}})
    monkeypatch.setattr(herdr, "socket_path", lambda: str(path))
    params = {"workspace_id": "w1", "root": {"type": "pane", "command": ["a b", "$x\n`y`;|&"]}}
    assert real_api("layout.apply", params) == {"type": "layout_apply", "layout": {"root": {"pane_id": "w1:p2"}}}
    assert got[0]["method"] == "layout.apply" and got[0]["params"] == params and got[0]["id"]


def test_an_api_error_names_herdrs_code_and_never_its_message(socket_base, monkeypatch):
    path = socket_base / "h.sock"
    serve(path, lambda r: {"id": r["id"], "error": {"code": "invalid_params", "message": "GH_TOKEN=secret-canary"}})
    monkeypatch.setattr(herdr, "socket_path", lambda: str(path))
    with pytest.raises(core.CommandError) as caught:
        real_api("layout.apply", {"root": {"type": "pane"}})
    assert "invalid_params" in str(caught.value) and "secret-canary" not in str(caught.value)


def test_an_answer_that_is_no_object_is_no_answer(socket_base, monkeypatch):
    path = socket_base / "h.sock"
    serve(path, lambda r: [])
    monkeypatch.setattr(herdr, "socket_path", lambda: str(path))
    with pytest.raises(core.CommandError, match="no answer"):
        real_api("layout.apply", {"root": {"type": "pane"}})


def test_socket_path_is_the_one_herdr_status_server_names(monkeypatch):
    ran = []
    shown = {"status": "running", "running": True, "socket": "/x/sessions/t/herdr.sock", "session": "t"}
    monkeypatch.setattr(core, "run", lambda argv: ran.append(argv) or json.dumps(shown))
    assert herdr.socket_path() == "/x/sessions/t/herdr.sock" and ran == [["herdr", "status", "server", "--json"]]
    for out in ('{"status": "not_running", "socket": null}', "status: running\nsocket: /x/herdr.sock\n", "[]"):
        monkeypatch.setattr(core, "run", lambda argv, out=out: out)
        with pytest.raises(core.CommandError, match="names no socket"):
            herdr.socket_path()


def test_the_fake_world_makes_a_labelled_pane_whose_agent_has_no_name_until_renamed(tmp_path, monkeypatch):
    world = World(tmp_path)
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    path, _ = world.worktree(tmp_path / "clone", "fix/x")
    workspace = world.worktrees[path]["workspace"]
    made = herdr.api("layout.apply", {"workspace_id": workspace, "tab_label": "run", "focus": False,
                                      "root": {"type": "pane", "command": WRAPPED, "cwd": path, "label": "run-x"}})
    pane = made["layout"]["root"]["pane_id"]
    assert world.applied[0]["root"]["command"] == WRAPPED and split_start(WRAPPED) == (["A=1"], WRAPPED[6:])
    assert [(p.get("label"), p.get("cwd")) for p in herdr.panes(workspace)] == [("run-x", path)]
    assert herdr.pane(pane)["label"] == "run-x" and herdr.pane(pane)["cwd"] == path
    assert herdr.agent(pane)["name"] is None and herdr.agent("run-x") is None
    core.run(["herdr", "agent", "rename", pane, "run-x"])
    assert herdr.agent("run-x")["pane_id"] == pane
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    table = multiplexers.processes()
    assert table[info["foreground_processes"][0]["pid"]][0] == info["shell_pid"]
    assert table[info["shell_pid"]][1] == " ".join(WRAPPED)  # the pane's own process is the start wrapper
    world.exit_agent(pane)
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    assert info["foreground_processes"] == [{"argv": ["/bin/zsh", "-li"], "pid": info["shell_pid"], "cwd": path}]
    assert multiplexers.processes()[info["shell_pid"]][1] == "/bin/zsh -li"  # the wrapper exec'd its login shell


def test_the_fake_world_puts_a_wrapped_roles_srt_line_under_the_wrapper_and_its_agent_under_srt(tmp_path, monkeypatch):
    world = World(tmp_path)
    world.kind = "pi"
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    path, _ = world.worktree(tmp_path / "clone", "fix/x")
    srt = ["srt", "--settings", "r.srt.json", "--", "pi", "-e", "/m/pi_events.ts"]
    start = ["/bin/zsh", "-lic", 'env -i PATH="$PATH" "$@"; exec "$0" -li', "/bin/zsh", "A=1", *srt]
    made = herdr.api("layout.apply", {"workspace_id": world.worktrees[path]["workspace"], "tab_label": "run",
                                      "focus": False, "root": {"type": "pane", "command": start, "cwd": path,
                                                               "label": "run-x"}})
    pane = made["layout"]["root"]["pane_id"]
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    wall, agent = (p["pid"] for p in info["foreground_processes"])
    table = multiplexers.processes()
    assert table[wall] == (info["shell_pid"], " ".join(srt)) and table[agent][0] == wall
    assert table[info["shell_pid"]][1] == " ".join(start)


@pytest.mark.parametrize("start, shown", [("none", ["/bin/zsh", "-li"]), ("timeout", ["/bin/zsh", "-li"]),
                                          ("never", WRAPPED)])
def test_a_start_that_shows_no_agent_is_an_exited_program_unless_it_never_ends(tmp_path, monkeypatch, start, shown):
    world = World(tmp_path)
    world.start = start
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    path, _ = world.worktree(tmp_path / "clone", "fix/x")
    made = herdr.api("layout.apply", {"workspace_id": world.worktrees[path]["workspace"], "tab_label": "run",
                                      "focus": False, "root": {"type": "pane", "command": WRAPPED, "cwd": path,
                                                               "label": "run-x"}})
    pane = made["layout"]["root"]["pane_id"]
    assert herdr.agent(pane) is None
    assert herdr.result("pane", "process-info", "--pane", pane)["process_info"]["foreground_processes"][0]["argv"] == shown
