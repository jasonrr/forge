"""herdr TUI's direct start parts (stage 4b): a pane made by layout.apply, the ownership and recovery rules, and the
wait. Nothing types."""
import pytest

import muster.core as core
from muster import multiplexers, stopping, track
from muster.multiplexers import NotReady, herdr
from tests.fake_herdr import World

START = multiplexers.start_line(["claude", "--settings", "s.json"], [])
PI_ROLE = ["srt", "--settings", "r.srt.json", "--", "pi", "-e", "/m/pi_events.ts"]
TYPED = (["herdr", "pane", "run"], ["herdr", "agent", "start"], ["herdr", "tab", "create"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path)
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: w.handle(argv))
    w.path, _ = w.worktree(tmp_path / "clone", "fix/x")
    w.workspace = w.worktrees[w.path]["workspace"]
    return w


def made(w, start="ready", name="run-x"):
    w.start = start
    return herdr.make(w.workspace, w.path, "run", name, START)


def renames(w):
    return [c for c in w.calls if isinstance(c, list) and c[:3] == ["herdr", "agent", "rename"]]


def test_make_opens_a_tab_whose_one_pane_runs_the_argv_and_carries_the_name(world, tmp_path):
    pane = made(world)
    assert world.applied == [{"workspace_id": world.workspace, "tab_label": "run", "focus": False,
                              "root": {"type": "pane", "command": START, "cwd": world.path, "label": "run-x"}}]
    assert herdr.labelled(world.workspace, "run-x", world.path) == pane and herdr.ours(pane, "run-x", world.path)
    assert herdr.labelled(world.workspace, "run-y", world.path) is None
    elsewhere = str(tmp_path)  # the same label in another path is another launch's pane
    assert herdr.labelled(world.workspace, "run-x", elsewhere) is None and not herdr.ours(pane, "run-x", elsewhere)
    assert not [c for c in world.calls if isinstance(c, list) and c[:3] in TYPED]


def test_a_lost_answer_finds_the_pane_herdr_made_and_makes_no_second(world, monkeypatch):
    def lost(method, params):
        world.apply(params)  # herdr made the pane, but its answer did not come within API_WAIT
        raise core.CommandError("herdr layout.apply: no answer (TimeoutError)")

    def nothing(method, params):
        raise core.CommandError("herdr layout.apply: no answer (ConnectionRefusedError)")

    monkeypatch.setattr(herdr, "api", lost)
    pane = made(world)
    assert herdr.labelled(world.workspace, "run-x", world.path) == pane and len(world.applied) == 1
    monkeypatch.setattr(herdr, "api", nothing)
    with pytest.raises(core.CommandError, match="ConnectionRefusedError"):
        made(world, name="run-y")


def test_keep_waits_on_the_agent_or_its_wrapper_remakes_an_empty_shell_and_refuses_anything_else(world):
    pane, booting = made(world), made(world, start="never", name="run-y")
    assert herdr.keep(pane, "claude") == "wait" and herdr.keep(booting, "claude") == "wait"
    world.exit_agent(pane)
    assert herdr.own_shell(pane) and herdr.keep(pane, "claude") == "remake"
    assert not herdr.own_shell(booting)  # the wrapper still starting is not the pane's own shell
    world.programs[booting] = ["vim", "notes"]
    with pytest.raises(core.CommandError, match="already runs vim"):
        herdr.keep(booting, "claude")


def test_keep_remakes_a_shell_whose_exited_agent_herdr_still_names(world, monkeypatch):
    pane = made(world)
    stale = herdr.agent(pane)
    world.exit_agent(pane)
    monkeypatch.setattr(herdr, "agent", lambda target: stale)
    assert herdr.keep(pane, "claude") == "remake"


def test_a_refusal_stands_only_after_the_shell_had_time_to_settle(world):
    """A login shell that has just started runs its rc files and looks like other work (live 2026-12-20)."""
    left, naps = [3], []

    def judge():
        if left[0]:
            left[0] -= 1
            raise core.CommandError("already runs path_helper")
        return "remake"

    assert multiplexers.settled(judge, naps.append) == "remake" and naps == [0.5] * 3
    left[0] = 10_000  # real work: refused after 10 s
    with pytest.raises(core.CommandError, match="already runs"):
        multiplexers.settled(judge, naps.append)
    assert len(naps) == 3 + 19


def test_a_start_makes_a_pane_again_once_its_new_shell_has_read_its_rc_files(world, monkeypatch):
    pane, saved = made(world), []
    world.exit_agent(pane)
    real, left = herdr.result, [2]

    def result(*args):
        got = real(*args)
        if args == ("pane", "process-info", "--pane", pane) and left[0]:
            got["process_info"]["foreground_processes"] = [{"pid": 999, "argv": ["stty", "-icanon"]}]
        return got

    monkeypatch.setattr(herdr, "result", result)
    monkeypatch.setattr(herdr, "sleep", lambda seconds: left.__setitem__(0, max(0, left[0] - 1)))
    herdr.start_agent("run-x", "claude", pane, START[4:], [], workspace=world.workspace, path=world.path, tab="run",
                      save_pane=saved.append)
    assert saved and saved[-1] != pane and herdr.pane(pane) is None


def test_an_own_shell_with_work_under_it_raises_and_is_not_remade(world, monkeypatch):
    pane = made(world)
    world.exit_agent(pane)
    shell = world.shells[pane]
    monkeypatch.setattr(herdr, "processes", lambda: {shell: (1, "/bin/zsh -li"), 99: (shell, "sleep 100")})
    assert herdr.own_shell(pane)  # herdr_core.own_shell's rule: the foreground only
    with pytest.raises(core.CommandError, match="has a shell with work in it"):
        herdr.keep(pane, "claude")


def test_an_agent_a_person_started_in_the_left_login_shell_is_never_adopted(world):
    pane = made(world)
    world.exit_agent(pane)
    world.live_agent(pane, world.workspace, None, world.path)  # their own claude, in the shell the wrapper left
    assert herdr.ours(pane, "run-x", world.path) and not herdr.wrapper_runs(pane)
    with pytest.raises(core.CommandError, match="already runs claude"):
        herdr.keep(pane, "claude")
    with pytest.raises(core.CommandError, match="not this launch's"):
        herdr.ready("run-x", "claude", pane, world.path)
    assert renames(world) == [] and herdr.agent(pane)["name"] is None


def test_ready_names_the_agent_whatever_name_herdr_gave_it_and_returns_at_a_dialog(world):
    pane = made(world)
    herdr.ready("run-x", "claude", pane, world.path)
    assert herdr.agent("run-x")["pane_id"] == pane and renames(world) == [["herdr", "agent", "rename", pane, "run-x"]]
    automatic = made(world, name="run-y")
    world.agents[automatic]["name"] = "claude"  # an automatic name herdr may give
    herdr.ready("run-y", "claude", automatic, world.path)
    assert herdr.agent(automatic)["name"] == "run-y"
    blocked = made(world, start="blocked", name="run-z")
    herdr.ready("run-z", "claude", blocked, world.path)
    assert herdr.agent(blocked)["name"] == "run-z"


def test_ready_raises_with_the_screens_last_lines_when_the_agent_exited_at_start(world):
    pane = made(world, start="none")
    world.screens = {pane: "zsh: command not found: claude\n"}
    with pytest.raises(core.CommandError, match="exited at start.*command not found"):
        herdr.ready("run-x", "claude", pane, world.path)


def test_ready_gives_up_after_start_wait_when_no_agent_shows(world):
    pane = made(world, start="never")
    with pytest.raises(core.CommandError, match=f"was not ready in {pane} within {herdr.START_WAIT} s"):
        herdr.ready("run-x", "claude", pane, world.path)


def test_a_starting_wrapper_is_unknown_to_session_and_busy_to_quiet(world):
    pane = made(world, start="never")
    assert herdr.session({"pane": pane, "kind": "claude", "name": "run-x", "path": world.path}) == (None, None)
    with pytest.raises(NotReady, match="starting"):
        herdr.quiet(world.workspace)


def test_quiet_takes_a_wrapped_roles_tree_and_still_sees_other_work(world, monkeypatch):
    world.kind = "pi"
    pane = herdr.make(world.workspace, world.path, "run", "run-x", multiplexers.start_line(PI_ROLE, ["A=1"], True))
    assert len(herdr.quiet(world.workspace)) == 1  # wrapper -> srt -> pi, the agent idle: quiet
    table = multiplexers.processes()
    monkeypatch.setattr(herdr, "processes", lambda: {**table, 99: (world.walls[pane], "sleep 100")})
    with pytest.raises(NotReady, match="runs in the background: sleep 100"):
        herdr.quiet(world.workspace)


def test_wrapped_pid_takes_the_srt_line_as_the_wrappers_child(monkeypatch, tmp_path):
    argv = ["srt", "--settings", "/tmp/role.srt.json", "--", "pi", "--model", "provider/model"]
    group = [{"pid": 12, "argv0": "pi", "cwd": str(tmp_path)}, {"pid": 11, "argv0": "node", "cwd": str(tmp_path)}]
    monkeypatch.setattr(herdr, "result", lambda *_: {"process_info": {"shell_pid": 10, "foreground_processes": group}})
    monkeypatch.setattr(herdr, "processes", lambda: {10: (1, "/bin/zsh -lic x /bin/zsh"), 11: (10, "node " + " ".join(argv)),
                                                     12: (11, "pi --model provider/model")})
    monkeypatch.setattr(track, "start_time", lambda pid: f"start-{pid}")
    shell = {"multiplexer": "herdr", "pane": "p1", "pid": 10, "started": "start-10"}
    assert herdr.wrapped_pid("p1", argv, "pi", str(tmp_path), shell) == 12
    assert herdr.wrapped_pid("p1", argv, "pi", str(tmp_path), {**shell, "started": "other"}) is None


def test_words_reads_argv_then_cmdline_then_argv0():
    assert herdr.words({"argv": ["a", "b c"], "cmdline": "x y"}) == ["a", "b c"]
    assert herdr.words({"argv": None, "cmdline": "x y", "argv0": "z"}) == ["x", "y"]
    assert herdr.words({"argv": None, "argv0": "z"}) == ["z"] and herdr.words({"pid": 1}) == []


def test_a_stop_with_no_pane_passes_a_gone_workspace_and_raises_on_any_other_failure(monkeypatch):
    rec = {"multiplexer": "herdr", "pane": None, "workspace": "w99", "name": "run-x", "path": "/x"}

    def failing(code):
        def run(argv, env=None, timeout=300):
            raise core.CommandError(f'herdr pane list: exit 1\n{{"error":{{"code":"{code}"}}}}')
        return run

    monkeypatch.setattr(core, "run", failing("workspace_not_found"))  # herdr 0.9.5's answer, live 2026-12-20
    assert herdr.labelled("w99", "run-x", "/x") is None and stopping.close_session(rec) is None
    monkeypatch.setattr(core, "run", failing("server_error"))
    with pytest.raises(core.CommandError, match="server_error"):
        stopping.close_session(rec)


def test_a_starting_wrapper_that_herdr_gives_only_as_a_command_line_is_waited_on(world, monkeypatch):
    pane = made(world, start="never")
    shell = world.shells[pane]
    group = [{"pid": shell, "argv": None, "cmdline": " ".join(START)}]
    monkeypatch.setattr(herdr, "result", lambda *_: {"process_info": {"shell_pid": shell, "foreground_processes": group}})
    monkeypatch.setattr(herdr, "agent", lambda target: None)
    assert not herdr.own_shell(pane) and herdr.keep(pane, "claude") == "wait"


def test_a_pane_with_no_foreground_is_unknown_and_never_an_error_of_ours(world, monkeypatch):
    """herdr leaves the key foreground_processes out while an agent exits (live 2026-12-20)."""
    pane = made(world)
    real = herdr.result

    def result(*args):
        got = real(*args)
        if args[:2] == ("pane", "process-info"):
            del got["process_info"]["foreground_processes"]
        return got

    monkeypatch.setattr(herdr, "result", result)
    rec = {"pane": pane, "kind": "claude", "name": "run-x", "path": world.path}
    assert herdr.session(rec) == (None, None) and not herdr.own_shell(pane)
    with pytest.raises(NotReady, match="starting or ending"):
        herdr.quiet(world.workspace)
    assert herdr.keep(pane, "claude") == "wait"  # the wrapper still runs
    world.exit_agent(pane)
    with pytest.raises(core.CommandError, match="no program and no shell"):
        herdr.keep(pane, "claude")


def test_no_pane_yet_asks_herdr_nothing(world):
    world.calls.clear()
    assert herdr.agent(None) is None and herdr.pane(None) is None and world.calls == []


def start(w, pane=None, path=None):
    """herdr.start_agent for a plain claude in w's checkout; save_pane leaves a mark in w.calls."""
    return herdr.start_agent("run-x", "claude", pane, ["claude", "--settings", "s.json"], ["A=1"],
                             workspace=w.workspace, path=path or w.path, tab="run",
                             save_pane=lambda p: w.calls.append({"saved": p}))


def saved(w):
    return [c["saved"] for c in w.calls if isinstance(c, dict)]


def test_start_makes_one_pane_saves_it_before_any_wait_and_names_the_agent(world):
    start(world)
    [pane] = saved(world)
    [apply] = [c for c in world.calls if isinstance(c, list) and c[:3] == ["herdr", "api", "layout.apply"]]
    mark = world.calls.index({"saved": pane})
    assert world.calls.index(apply) < mark < world.calls.index(renames(world)[0])
    assert herdr.agent("run-x")["pane_id"] == pane and len(world.applied) == 1


def test_a_finished_older_run_of_the_name_in_another_path_is_left_alone(world, tmp_path):
    world.start = "none"
    older = herdr.make(world.workspace, str(tmp_path), "run", "run-x", START)  # its agent exited; its shell stays
    world.start = "ready"
    start(world, pane=older)  # even when a record names it
    assert herdr.pane(older) is not None and older not in saved(world) and len(world.applied) == 2
    assert not [c for c in world.calls if isinstance(c, list) and c[:3] == ["herdr", "pane", "close"]]
    assert herdr.agent("run-x")["pane_id"] == saved(world)[-1]


def test_an_agent_a_person_started_in_the_left_login_shell_makes_the_start_raise(world):
    start(world)
    [pane] = saved(world)
    world.exit_agent(pane)
    world.live_agent(pane, world.workspace, None, world.path)
    with pytest.raises(core.CommandError, match="already runs claude"):
        start(world, pane=pane)
    assert len(world.applied) == 1 and len(renames(world)) == 1 and herdr.agent(pane)["name"] is None


def test_an_agent_that_exited_at_start_is_closed_and_made_again(world):
    world.start = "none"
    with pytest.raises(core.CommandError, match="exited at start"):
        start(world)
    [old] = saved(world)
    world.start = "ready"
    start(world, pane=old)
    assert herdr.pane(old) is None and len(world.applied) == 2 and herdr.agent("run-x")["pane_id"] == saved(world)[-1]


def test_a_recovery_renames_an_agent_herdr_named_itself(world):
    pane = made(world)  # a crash after layout.apply, before the rename
    world.agents[pane]["name"] = "claude"
    start(world, pane=pane)
    assert herdr.agent("run-x")["pane_id"] == pane and len(world.applied) == 1


def test_a_stop_before_the_pane_was_saved_finds_the_launchs_pane(world):
    pane = made(world)  # layout.apply ran; the record holds no pane yet
    rec = {"multiplexer": "herdr", "kind": "claude", "name": "run-x", "path": world.path,
           "workspace": world.workspace, "pane": None}
    with pytest.raises(RuntimeError, match="cannot be confirmed"):  # before: it returned and the agent ran on
        stopping.close_session(rec)
    assert herdr.pane(pane) is not None


def test_analysis_start_makes_claude_the_own_program_of_a_new_tab_in_the_recorded_workspace(world, monkeypatch, tmp_path, capsys):
    """Stage 3c: the coordinator types no start line into a herdr analysis pane; the engine starts Claude there."""
    import json
    from argparse import Namespace

    from muster import cleanup
    from tests import fake_herdr

    monkeypatch.setitem(fake_herdr.AGENTS, "claude", ("claude-code", ["claude"], "claude"))  # a plain claude line
    owned = tmp_path / "owned"
    owned.mkdir()
    monkeypatch.setattr(cleanup, "owned_dir", lambda: owned)
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    record = {"kind": "analysis", "multiplexer": "herdr", "workspace": world.workspace, "label": "notes",
              "cwd": world.path, "terminal": "term_7", "pane": "shell-pane", "created": 1}
    (owned / "term_7.json").write_text(json.dumps(record))
    world.panes["shell-pane"], world.terminals["shell-pane"] = world.workspace, "term_7"
    world.spaces[world.workspace] = "somebody else's"  # closed by hand, and herdr gave its id to another workspace
    assert track.analysis_start(Namespace(terminal="term_7")) == 1 and world.applied == []
    assert "Analysis start could not be confirmed: workspace" in capsys.readouterr().out
    world.spaces[world.workspace] = "notes"
    assert track.analysis_start(Namespace(terminal="term_7")) == 0
    assert [a["root"]["command"] for a in world.applied] == [multiplexers.start_line(["claude"], [])]
    assert world.applied[0]["tab_label"] == "analysis" and world.applied[0]["root"]["label"] == "term_7"
    pane = json.loads((owned / "term_7.json").read_text())["pane"]
    assert herdr.agent(pane)["name"] == "term_7"
    assert track.analysis_start(Namespace(terminal="term_7")) == 0  # the same pane: nothing new is made
    assert len(world.applied) == 1
    assert not [c for c in world.calls if isinstance(c, list) and c[:3] in TYPED]
