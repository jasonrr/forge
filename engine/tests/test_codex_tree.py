"""Codex's own server in the one-pane-one-agent checks (multiplexers.codex_server_child): the one exception the human
approved (2026-12-21) beside the file helper. The trees are the probe's of 2026-12-20 (Codex 0.179.0): idle, a tool
call, idle again, and a role, with the pids seen there."""
import pytest

from muster import multiplexers, track
from muster.multiplexers import CODEX_START, NotReady, herdr, tmux

SOCK = "/tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock"
HOOK = '-c hooks.Stop=[{hooks=[{type="command",command="muster hook --card t_1 stop"}]}]'
SCREEN = ("codex -m gpt-6-luna -c check_for_update_on_startup=false " + HOOK
          + f" --dangerously-bypass-hook-trust --remote unix://{SOCK} --cd /w -- brief")
SERVER = f'codex app-server -c check_for_update_on_startup=false {HOOK} -c model="gpt-6-luna" --listen unix://{SOCK}'
HELPER = "/opt/homebrew/bin/codex --codex-run-as-fs-helper"
CODE_MODE = "codex-code-mode-host --listen grpc+stdio://"
IDLE = {14429: (1, "tmux"), 30964: (14429, SCREEN), 30967: (30964, SERVER)}
TOOL = {**IDLE, 31436: (30967, CODE_MODE), 31437: (30967, "sleep 20")}
AGAIN = {**IDLE, 31436: (30967, CODE_MODE)}
ROLE = {**AGAIN, 50435: (30967, HELPER)}
TREES = {"idle": IDLE, "tool call": TOOL, "idle again": AGAIN, "role": ROLE}


@pytest.mark.parametrize("tree", TREES.values(), ids=TREES.keys())
def test_the_server_is_the_screens_own_child(tree):
    assert multiplexers.codex_server_child(30967, tree)
    assert not multiplexers.codex_server_child(30964, tree)


@pytest.mark.parametrize("tree", TREES.values(), ids=TREES.keys())
def test_one_codex_agent_with_its_server(tree, monkeypatch):
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(tmux, "processes", lambda: tree)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    front = [30964, 30967, *([50435] if 50435 in tree else [])]  # the server and the helper share the screen's group
    owner = {"multiplexer": "tmux", "pane": "tmux:x", "pid": 30964, "started": "p"}
    for reporter in (30964, 30967):  # the screen, or the server the hook runs under
        assert multiplexers.track_owner("tmux", "tmux:x", 30964, tree, "codex", reporter, front) == owner
    assert tmux.kind({"pid": 30964, "pane_id": "tmux:x"}) == "codex"


def test_cleanup_skips_the_server_and_its_idle_children_but_not_its_tool_command():
    for pid in (30967, 31436, 50435):
        assert multiplexers.codex_idle_child(pid, ROLE)
    assert not multiplexers.codex_idle_child(31437, TOOL)


BAD = {
    "a server before its screen runs": {30964: (14429, f"/bin/sh -c {CODEX_START} sh {SOCK} /l 2 -c x=1 codex"),
                                        30967: (30964, SERVER)},
    "a server beside the screen": {900: (14429, "zsh"), 30964: (900, SCREEN), 30967: (900, SERVER)},
    "a second listen": {30964: (14429, SCREEN), 30967: (30964, f"{SERVER} --listen unix://{SOCK}")},
    "another app-server command": {30964: (14429, SCREEN), 30967: (30964, f"codex app-server proxy --sock {SOCK}")},
    "a server under a server": {30964: (14429, SCREEN), 30967: (30964, SERVER), 30968: (30967, SERVER)},
}


@pytest.mark.parametrize("tree", BAD.values(), ids=BAD.keys())
def test_no_other_server_is_excused(tree, monkeypatch):
    tree = {14429: (1, "tmux"), **tree}
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(tmux, "processes", lambda: tree)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    root = min(pid for pid in tree if pid != 14429)
    assert multiplexers.track_owner("tmux", "tmux:x", root, tree, "codex") is None
    assert tmux.kind({"pid": root, "pane_id": "tmux:x"}) == "unknown"


def test_a_persons_own_codex_server_in_a_claude_pane_does_not_stop_its_tracking(monkeypatch):
    tree = {14429: (1, "tmux"), 600: (14429, "-zsh"), 601: (600, "claude --model x"),
            602: (600, "codex app-server --listen unix:///tmp/mine.sock")}  # the person's own job, no screen above it
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    assert multiplexers.track_owner("tmux", "tmux:x", 600, tree, "claude") == {
        "multiplexer": "tmux", "pane": "tmux:x", "pid": 601, "started": "p"}
    assert multiplexers.track_owner("tmux", "tmux:x", 600, tree, "codex") is None


# 4b's herdr and herdr-core wrapper: the start line is the wrapper zsh's child, and the screen and its server are the
# pane's foreground group (the wrapper is interactive, so it is not in it).
SHELL = 900
START = f"/bin/sh -c {CODEX_START} sh {SOCK} /tmp/s.log 0 {SCREEN}"
WRAPPER = f"/bin/zsh -lic {multiplexers.AFTER} /bin/zsh {START}"
WAITING = {SHELL: (1, WRAPPER), 30964: (SHELL, START), 30967: (30964, SERVER)}
RUNNING = {SHELL: (1, WRAPPER), 30964: (SHELL, SCREEN), 30967: (30964, SERVER), 50435: (30967, HELPER),
           31436: (30967, CODE_MODE)}
REC = {"pane": "w1:p1", "kind": "codex", "name": "run-x", "path": "/w", "tools": None, "model": "m", "settings": "/s"}


def group(tree, pids, split=False):
    """herdr's foreground processes; split: argv null and the cmdline only, which herdr.words splits on spaces."""
    return [{"pid": pid, "argv": None, "cmdline": tree[pid][1]} if split else {"pid": pid, "argv": tree[pid][1].split()}
            for pid in pids]


def as_herdr(monkeypatch, tree, foreground):
    """herdr's answers for the one pane w1:p1 of workspace w1 under the start wrapper."""
    def result(*args):
        if args[:2] == ("pane", "process-info"):
            return {"process_info": {"shell_pid": SHELL, "foreground_processes": foreground}}
        if args[:2] == ("agent", "get"):
            return {"agent": {"agent": "codex", "agent_status": "idle", "state_change_seq": 1, "name": "run-x",
                              "cwd": "/w"}}
        raise AssertionError(args)

    monkeypatch.setattr(herdr, "result", result)
    monkeypatch.setattr(herdr, "processes", lambda: tree)
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(herdr, "pane", lambda pane_id: {"pane_id": pane_id})
    monkeypatch.setattr(herdr, "panes", lambda workspace: [
        {"pane_id": "w1:p1", "workspace_id": "w1", "agent": "codex", "terminal_id": "t1"}])
    monkeypatch.setattr(herdr, "screen", lambda pane_id: "")
    monkeypatch.setattr(track, "start_time", lambda pid: "p")


@pytest.mark.parametrize("split", [False, True])
def test_herdr_waits_through_the_start_line_under_the_wrapper(monkeypatch, split):
    as_herdr(monkeypatch, WAITING, group(WAITING, (30964, 30967), split))
    assert herdr.session(REC) == (None, None)
    assert herdr.keep("w1:p1", "codex") == "wait" and not herdr.own_shell("w1:p1")
    with pytest.raises(NotReady, match="starting"):
        herdr.quiet("w1")
    assert multiplexers.track_owner("herdr", "w1:p1", SHELL, WAITING, "codex") is None


@pytest.mark.parametrize("split", [False, True])
def test_herdr_reads_one_codex_under_the_wrapper_though_its_server_shares_the_foreground_group(monkeypatch, split):
    as_herdr(monkeypatch, RUNNING, group(RUNNING, (30964, 30967, 50435), split))
    owner = {"multiplexer": "herdr", "pane": "w1:p1", "pid": 30964, "started": "p"}
    assert herdr.session(REC) == (True, owner)
    assert herdr.keep("w1:p1", "codex") == "wait" and herdr.wrapper_runs("w1:p1") and not herdr.own_shell("w1:p1")
    assert multiplexers.track_owner("herdr", "w1:p1", SHELL, RUNNING, "codex", 30967, [30964, 30967, 50435]) == owner
    herdr.quiet("w1")  # idle after a tool call, in a role: the server, its code-mode-host and its file helper
    RUNNING[31437] = (30967, "sleep 20")  # a turn's tool command runs under the server: work
    try:
        with pytest.raises(NotReady, match="background"):
            herdr.quiet("w1")
    finally:
        del RUNNING[31437]


CUA = "/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/"
REPL = f"{CUA}node_repl"
LAUNCH = f"{CUA}node /Users/a/.codex/plugins/cache/openai-bundled/unified-computer-use/26.903.61454/scripts/launch.mjs"
KERNEL = f"{CUA}node --experimental-vm-modules /var/folders/x/T/.tmpnawzYx/kernel.js --session-id 1"
# Codex 0.180.0 on 2026-12-30, before its first tool call: both plugins' programs (#824)
PLUGINS = {**IDLE, 42273: (30967, REPL), 42284: (30967, LAUNCH), 42287: (42284, REPL)}


def test_a_plugin_program_that_holds_no_code_is_idle():
    for pid in (42273, 42284, 42287):
        assert multiplexers.codex_idle_child(pid, PLUGINS)


@pytest.mark.parametrize("change, busy", [
    ({5: (42273, KERNEL)}, 42273),  # it ran code: a timer may be left in there
    ({5: (42287, KERNEL)}, 42287),
    ({5: (42287, KERNEL)}, 42284),
    ({5: (42273, KERNEL)}, 5),
    ({5: (42284, "sleep 9")}, 42284),
    ({42287: (1, REPL)}, 42284),  # a launcher whose node_repl has not started yet
    ({42273: (30967, f"{REPL} x.js")}, 42273),
    ({42273: (30967, "/Users/a/bin/node_repl")}, 42273),  # the name alone proves nothing
    ({42273: (30967, "node_repl")}, 42273),
    ({42273: (14429, REPL)}, 42273),  # not Codex's
    ({6: (30967, "zsh"), 42273: (6, REPL)}, 42273),
    ({42273: (30967, f"{CUA}node work.js")}, 42273),
    ({42284: (30967, f"{CUA}node /Users/a/launch.mjs")}, 42284),
    ({42284: (30967, f"{CUA}node /Users/a/launch.mjs")}, 42287),
    ({42284: (14429, LAUNCH)}, 42287),
])
def test_any_other_plugin_program_is_work(change, busy):
    assert not multiplexers.codex_idle_child(busy, {**PLUGINS, **change})


WATCH = multiplexers.CLAUDE_WATCH + "/usr/bin/git -c core.quotePath=false fsmonitor--daemon run"
CLAUDE = {10: (1, "node /opt/homebrew/bin/claude-agent-acp"), 11: (10, "/Users/a/.local/bin/claude --verbose"), 12: (11, WATCH),
          13: (12, "/usr/bin/git -c core.quotePath=false fsmonitor--daemon run"), 14: (12, WATCH)}


def test_claudes_own_file_watcher_is_no_work_and_a_lookalike_is():
    assert all(multiplexers.claude_watcher(pid, CLAUDE) for pid in (12, 13, 14))
    assert not multiplexers.claude_watcher(11, CLAUDE)
    for pid, row in ((12, (11, WATCH.replace("fsmonitor--daemon run", "push"))), (12, (10, WATCH)), (13, (12, "sleep 9")),
                     (13, (11, "git fsmonitor--daemon run"))):
        assert not multiplexers.claude_watcher(pid, {**CLAUDE, pid: row})
