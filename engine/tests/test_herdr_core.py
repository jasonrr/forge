import json
import os
import re
import shlex

import pytest

import muster.config as config
import muster.core as core
import muster.multiplexers as multiplexers
import muster.multiplexers.herdr_core as herdr_core
from muster.core import run as real_run
from muster.multiplexers import NotReady
from tests.fake_herdr import AGENTS
from tests.fake_herdr_core import HcWorld


@pytest.fixture
def w(tmp_path, monkeypatch):
    import muster.multiplexers.orca as orca
    monkeypatch.setattr(orca, "cwd_pids", lambda path: set())
    world = HcWorld(tmp_path)

    def run(argv, env=None, timeout=300):
        out = world.handle(argv)
        if out is None:
            raise AssertionError(argv)
        return out
    monkeypatch.setattr(core, "run", run)
    monkeypatch.setattr(herdr_core, "sleep", lambda s: None)
    world.clone = tmp_path / "clone"
    world.clone.mkdir()
    return world


def jump(monkeypatch, *times):
    """herdr_core.clock returns these, then the last one forever (tests/test_orca.py's jump, for this module)."""
    seq = list(times)
    monkeypatch.setattr(herdr_core, "clock", lambda: seq.pop(0) if len(seq) > 1 else seq[0])


def calls(w, *verb):
    return [c for c in w.calls if isinstance(c, list) and c[:len(verb)] == list(verb)]


def checkout(w, branch="muster/7"):
    """A new checkout through herdr_core itself; its path is also its workspace."""
    return herdr_core.create_worktree(w.clone, branch, "main", herdr_core.worktree_path(w.clone, branch), "l")["path"]


def test_worktrees_are_open_at_their_path(w):
    p = str(w.tmp / "wt" / "b")
    w.worktree(w.clone, "b", p)
    found = {wt["path"]: wt for wt in herdr_core.worktrees(w.clone)}
    assert found[p] == {"path": p, "branch": "b", "open_workspace_id": p, "is_linked_worktree": True,
                        "locked": None, "prunable": None}
    assert found[str(w.clone)]["is_linked_worktree"] is False


def test_create_makes_a_new_branch_from_origin(w):
    path = str(w.tmp / "wt" / "feat-x")
    made = herdr_core.create_worktree(w.clone, "feat/x", "main", path, "l")
    assert made == {"workspace": path, "path": path}
    assert ["git", "-C", str(w.clone), "worktree", "add", "--no-track", "-b", "feat/x", path, "origin/main"] in calls(w, "git")


def test_create_checks_out_an_existing_branch_as_it_is(w):
    w.branches[(str(w.clone), "fix/x")] = "sha_x"
    path = str(w.tmp / "wt" / "fix-x")
    herdr_core.create_worktree(w.clone, "fix/x", "main", path, "l")
    assert ["git", "-C", str(w.clone), "worktree", "add", path, "fix/x"] in calls(w, "git")


def test_the_fake_answers_like_the_live_check(w):
    run = ["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", "a", "--cwd", "/x", "--json"]
    address = json.loads(core.run(run))["address"]
    with pytest.raises(core.CommandError, match="name_taken"):
        core.run(run)
    assert json.loads(core.run(["hc", "get", "a", "--json"]))["foreground"]["argv"] == ["/bin/zsh", "-l"]
    w.hc_claude(address, "blocked")
    with pytest.raises(core.CommandError, match="blocked"):
        core.run(["hc", "send", "--wait", "--timeout", "10", "--json", "--", "a", "x"])
    assert "labels" not in json.loads(core.run(["hc", "ls", "--json"]))["terminals"][0]


def test_the_fake_starts_a_program_given_to_hc_run_as_the_terminals_own(w):
    """Live 2026-12-20: hc run starts argv as the terminal's own process; for about 1 s hc get has no foreground; after
    the program exits, the app's wrapper execs a login shell, which is then the terminal's own foreground."""
    w.hc_fg_late = 1
    program = ["/bin/zsh", "-lic", '"$@"; exec "$0" -li', "/bin/zsh", "claude"]
    run = ["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", "a", "--cwd", "/x", "--json"]
    address = json.loads(core.run([*run, "--", *program]))["address"]
    assert w.hc_runs == [program] and w.typed == []
    assert "foreground" not in json.loads(core.run(["hc", "get", "a", "--json"]))
    fg = json.loads(core.run(["hc", "get", "a", "--json"]))["foreground"]
    assert fg["argv"] == list(AGENTS[w.kind][1]) and fg["pid"] != w.hc[address]["pid"]
    w.hc_exit(address)
    fg = json.loads(core.run(["hc", "get", "a", "--json"]))["foreground"]
    assert fg["argv"] == ["/bin/zsh", "-li"] and fg["pid"] == w.hc[address]["pid"]
    with pytest.raises(AssertionError):  # --json after -- would be the program's argument
        core.run(["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", "b", "--cwd", "/x",
                  "--", "claude", "--json"])


def labelled(w, name):
    return next(t for t in w.hc.values() if t["name"] == name)["labels"]


def test_create_starts_a_labelled_shell_then_labels_it_into_a_new_space(w):
    path = checkout(w)
    assert herdr_core.create(path, path, "run-x") == "run-x"
    run = calls(w, "hc", "run")[0]
    assert run[run.index("--name") + 1] == "run-x"
    assert run[run.index("--cwd") + 1] == path
    assert f"muster.path={path}" in run
    assert not any(a.startswith("herdr.space") for a in run)
    (sid,) = w.spaces
    assert calls(w, "hc", "label")[-1] == ["hc", "label", "run-x", f"herdr.space={sid}", "--json"]
    assert w.spaces[sid]["folder"] == path
    assert "--name" not in calls(w, "herdr-app", "do", "space.new")[0]  # unnamed, so the app nests it under its repo


def test_create_reuses_the_space_already_open_on_the_folder(w):
    path = checkout(w)
    w.spaces["sp9"] = {"name": "x", "folder": path}
    herdr_core.create(path, path, "run-x")
    assert not calls(w, "herdr-app", "do", "space.new")
    assert calls(w, "hc", "label")[-1][3] == "herdr.space=sp9"


def test_create_opens_a_window_when_none_is_up(w):
    path = checkout(w)
    w.window = False
    herdr_core.create(path, path, "run-x")
    assert ["open", "-g", "-a", "Herdr"] in calls(w, "open")
    assert "herdr.space" in labelled(w, "run-x")


def test_create_runs_hidden_when_no_window_comes_up(w, monkeypatch):
    path = checkout(w)
    w.window = w.opens = False
    jump(monkeypatch, 0, 31)
    assert herdr_core.create(path, path, "run-x") == "run-x"
    assert "herdr.space" not in labelled(w, "run-x")
    assert "runs hidden" in core.log_path("multiplexers").read_text()


def test_open_tab_reuses_a_live_terminal_and_labels_it_into_a_space_later(w, monkeypatch):
    path = checkout(w)
    w.window = w.opens = False
    jump(monkeypatch, 0, 31)
    herdr_core.create(path, path, "run-x")
    w.window = True
    herdr_core.open_tab(path, path, "run", [], "run-x")
    assert len(calls(w, "hc", "run")) == 1
    (sid,) = w.spaces
    assert len([c for c in calls(w, "hc", "label") if c[3] == f"herdr.space={sid}"]) == 1


def test_open_tab_refuses_a_name_live_in_another_workspace(w):
    path = checkout(w)
    w.term("run-x", "/other", {"muster.path": "/other"})
    with pytest.raises(core.CommandError, match="belongs to /other"):
        herdr_core.open_tab(path, path, "run", [], "run-x")
    assert not calls(w, "hc", "run")  # refused before anything was started or labelled


@pytest.mark.parametrize("kind", config.KINDS)
def test_agent_maps_hc_status_to_herdrs_shape(w, kind):
    w.kind = kind
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    got = herdr_core.agent("run-x")
    assert got["agent"] == kind
    assert got["agent_status"] == "done"
    assert got["workspace_id"] == path
    assert got["pane_id"] == "run-x"
    assert got["state_change_seq"] == w.hc[a]["status_ms"]
    w.hc[a]["status"]["state"] = "error"
    assert herdr_core.agent("run-x")["agent_status"] == "hc-error"


def test_the_kind_is_found_anywhere_in_the_foreground_argv():
    t = {"address": "t1", "name": "run-x", "status": {"app": "pi", "state": "idle"}, "labels": {}}
    for argv in (["node", "/opt/homebrew/bin/pi", "-e", "/m/x.ts"], ["node", "/opt/homebrew/bin/srt", "--settings",
                                                                     "/s.json", "--", "pi", "--model", "m"]):
        assert herdr_core.shape({**t, "foreground": {"argv": argv}})["agent"] == "pi"
    assert herdr_core.shape({**t, "foreground": {"argv": ["/bin/zsh", "-l"]}}) is None  # a status left after pi exited


@pytest.mark.parametrize("argv, kind, agent", [
    (["claude", "--model", "opus"], "claude", True),
    (["/opt/homebrew/bin/codex", "-c", "x=1"], "codex", True),
    (["node", "/opt/homebrew/bin/pi", "-e", "/m/pi_events.ts"], "pi", True),
    (["bun", "/x/omp.js"], "omp", True),
    (["node", "/opt/homebrew/bin/srt", "--settings", "x.json", "--", "pi", "--model", "m"], "pi", True),
    (["vim", "pi"], "pi", False),
    (["git", "log", "codex"], "codex", False),
    (["ssh", "pi"], "pi", False),
    (["less", "codex"], "codex", False),
    (["node", "/x/server.js", "pi"], "pi", False),
    ([], "pi", False),
    (["git", "log", "--", "pi"], "pi", False),
    (["rm", "--", "codex"], "codex", False),
    (["cat", "--", "omp"], "omp", False),
    (["srt", "--settings", "x.json", "--", "omp"], "omp", True),
    (["/Users/Jane Doe/bin/codex", "-c", "x=1"], "codex", True),
    # an omp role's line (muster/omp.py), as hc shows it and as ps's words (orca.quiet splits them)
    (["node", "/opt/homebrew/bin/srt", "--settings", "x.json", "--", "/bin/sh", "-c",
      'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"', "/opt/homebrew/bin/omp", "--tools", "read"], "omp", True),
    ('node /opt/homebrew/bin/srt --settings x.json -- /bin/sh -c PI_PROXY="$HTTPS_PROXY" exec "$0" "$@" '
     '/opt/homebrew/bin/omp --tools read'.split(), "omp", True),
    # only the word in the wrapper's argv0 place: never a later argument
    (["srt", "--", "/bin/sh", "-c", 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"', "/bin/zsh", "omp"], "omp", False),
    (["srt", "--", "/bin/sh", "-c", "exec omp", "omp"], "omp", False),
    (["srt", "--", "/bin/sh", "-c", 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"', "/opt/homebrew/bin/pi"], "omp", False),
    (["srt", "--", "/opt/homebrew/bin/pi", "--model", "omp"], "omp", False),
    (["sh", "-c", "x", "omp"], "omp", False),
    (["git", "log", "--", "sh", "-c", "omp"], "omp", False),
    # pi by its PATH name, never its resolved cli.js (pi.harness keeps the PATH-found path)
    (["node", "/opt/homebrew/bin/srt", "--", "/opt/homebrew/bin/pi", "-ne"], "pi", True),
    (["node", "/opt/homebrew/bin/srt", "--", "/opt/homebrew/lib/node_modules/x/dist/bundle/cli.js", "-ne"], "pi", False),
])
def test_runs_names_the_agent_only_as_program_script_or_wrapped_command(argv, kind, agent):
    assert multiplexers.runs(argv, kind) is agent


def test_agent_is_none_for_a_shell_a_finished_terminal_a_stale_status_and_after_a_core_restart(w):
    w.term("sh-x", "/x")
    assert herdr_core.agent("sh-x") is None
    w.hc_live(w.clone, "muster/1", "run-x")
    core.run(["hc", "kill", "run-x", "--json"])
    assert herdr_core.agent("run-x") is None
    _, a = w.hc_live(w.clone, "muster/2", "run-y")
    w.hc[a]["foreground"] = None
    assert herdr_core.agent("run-y") is None
    w.hc_live(w.clone, "muster/3", "run-z")
    w.hc_restart()
    assert herdr_core.agent("run-z") is None


def started(w, path, argv=("claude",), env=(), **kw):
    herdr_core.start_agent("run-x", "claude", "run-x", list(argv), list(env), workspace=path, path=path, **kw)


def test_start_agent_makes_the_terminal_with_env_and_claude_and_types_nothing(w):
    path = checkout(w)
    started(w, path, ["claude", "--model", "opus"], ["A=1"])
    assert w.hc_runs == [herdr_core.start_line(["claude", "--model", "opus"], ["A=1"])]
    assert w.typed == []
    run = calls(w, "hc", "run")[0]
    assert "--json" in run[:run.index("--")] and run[run.index("--name") + 1] == "run-x"
    assert run[run.index("--cwd") + 1] == path and f"muster.path={path}" in run
    assert herdr_core.agent("run-x")["agent_status"] == "idle"


def test_a_clean_start_puts_env_minus_i_inside_the_wrapper(w):
    path = checkout(w)
    started(w, path, ["claude", "--model", "opus"], ["A=1"], clean=True)
    assert w.hc_runs[0][:2] == ["/bin/zsh", "-lic"]
    assert w.hc_runs[0][2] == multiplexers.clean_env(()) + ' "$@"; exec "$0" -li'
    assert w.hc_runs[0][3:] == ["/bin/zsh", "A=1", "claude", "--model", "opus"]


def test_start_agent_returns_at_a_trust_dialog(w):
    path = checkout(w)
    w.hc_start = "blocked"
    started(w, path)
    assert herdr_core.agent("run-x")["agent_status"] == "blocked"


def test_start_agent_waits_for_an_agent_already_running_without_a_new_terminal(w):
    w.hc_late = 2
    path, _ = w.hc_live(w.clone, "muster/7", "run-x")
    started(w, path)
    assert calls(w, "hc", "run") == [] and calls(w, "hc", "kill") == []


def test_start_agent_waits_through_no_foreground_and_the_wrapper(w, monkeypatch):
    path = checkout(w)
    w.hc_fg_late = 2
    w.hc_start = "none"
    herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], []))
    address = w.find("run-x")["address"]
    monkeypatch.setattr(herdr_core, "sleep", lambda s: w.hc_claude(address, "idle"))
    started(w, path)
    assert len(calls(w, "hc", "run")) == 1 and calls(w, "hc", "kill") == []


def test_start_agent_makes_a_shell_only_terminal_again_with_the_agent(w):
    path = checkout(w)
    old = w.term("run-x", path, {"muster.path": path})
    started(w, path)
    assert old not in w.hc and len(w.hc_runs) == 1
    assert herdr_core.agent("run-x")["agent_status"] == "idle"
    first = w.find("run-x")["address"]
    w.hc_exit(first)  # the agent exited: the wrapper's shell is left
    started(w, path)
    assert first not in w.hc and len(w.hc_runs) == 2
    assert herdr_core.agent("run-x")["agent_status"] == "idle"


def test_start_agent_starts_nothing_over_a_shell_with_work_in_it(w):
    path = checkout(w)
    old = w.term("run-x", path, {"muster.path": path})
    w.pid += 1
    w.procs[w.pid] = (w.hc[old]["pid"], "npm run dev")
    with pytest.raises(core.CommandError, match=r"has a shell with work in it \(npm run dev\); nothing started"):
        started(w, path)
    assert calls(w, "hc", "kill") == [] and w.hc_runs == [] and w.hc[old]["state"] == "live"


def failing_label(w, monkeypatch):
    fallback = core.run

    def run(argv, **kw):
        if argv[:2] == ["hc", "label"] and "herdr.space=" in argv[3]:
            raise core.CommandError("hc label: exit 1")
        return fallback(argv, **kw)
    monkeypatch.setattr(core, "run", run)


def test_a_failed_space_label_never_fails_a_start_on_a_new_terminal(w, monkeypatch):
    path = checkout(w)
    failing_label(w, monkeypatch)
    started(w, path)
    assert herdr_core.agent("run-x")["agent_status"] == "idle"
    assert "hc label" in core.log_path("multiplexers").read_text()


def test_a_failed_space_label_never_fails_a_reused_terminal(w, monkeypatch):
    path = checkout(w)
    w.window = w.opens = False
    jump(monkeypatch, 0, 31)
    herdr_core.create(path, path, "run-x")
    w.window = True
    failing_label(w, monkeypatch)
    assert herdr_core.open_tab(path, path, "run", [], "run-x") == "run-x"


def test_the_screen_in_an_exited_at_start_error_is_redacted(w, monkeypatch):
    path = checkout(w)
    w.hc_start = "none"
    token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" * 2
    monkeypatch.setattr(herdr_core, "screen", lambda pane: f"boom\nGH_TOKEN={token}\n")
    left = []
    monkeypatch.setattr(herdr_core, "sleep", lambda s: left or left.append(w.hc_exit(w.find("run-x")["address"])))
    with pytest.raises(core.CommandError, match="exited at start") as e:
        started(w, path)
    assert token not in str(e.value)


def test_start_agent_removes_a_finished_terminal_of_its_name_first(w):
    path = checkout(w)
    started(w, path)
    old = w.find("run-x")["address"]
    w.end(w.hc[old])
    started(w, path)
    assert old not in w.hc and len(w.hc_runs) == 2
    assert herdr_core.agent("run-x")["agent_status"] == "idle"


def test_start_agent_leaves_another_workspaces_finished_terminal_of_its_name(w):
    path = checkout(w)
    old = w.term("run-x", "/other", {"muster.path": "/other"})
    w.end(w.hc[old])
    started(w, path)
    assert w.hc[old]["state"] == "finished" and calls(w, "hc", "rm") == []  # its screen may be all a person has left
    assert herdr_core.agent("run-x")["agent_status"] == "idle"


def test_start_agent_raises_with_the_screen_when_the_agent_exits_at_start(w, monkeypatch):
    path = checkout(w)
    w.hc_start = "none"
    left = []
    monkeypatch.setattr(herdr_core, "sleep", lambda s: left or left.append(w.hc_exit(w.find("run-x")["address"])))
    with pytest.raises(core.CommandError, match="claude exited at start in run-x: screen of t"):
        started(w, path)
    assert w.find("run-x")["state"] == "live" and calls(w, "hc", "kill") == []


def test_a_failed_hc_run_keeps_no_env_pair_in_its_message(w, monkeypatch, tmp_path):
    """hc run's argv holds the env pairs; an hc that echoes its arguments on failure must not put them in the error."""
    fake = tmp_path / "bin" / "hc"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\necho "$@" >&2\necho \'{"error": {"kind": "spawn_failed", "message": "x"}}\' >&2\nexit 2\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    fallback = core.run
    monkeypatch.setattr(core, "run", lambda argv, **kw: real_run(argv) if argv[:2] == ["hc", "run"] else fallback(argv, **kw))
    path = checkout(w)
    with pytest.raises(core.CommandError) as e:
        herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], ["SECRET=xyz"]))
    text = str(e.value)
    assert "hc run failed for run-x" in text and "exit 2" in text and "spawn_failed" in text and "xyz" not in text


def test_start_agent_starts_nothing_in_a_pane_running_something_else(w):
    path = checkout(w)
    herdr_core.create(path, path, "run-x")
    t = w.find("run-x")
    t["foreground"] = {"argv": ["vim"], "pid": 1}
    with pytest.raises(core.CommandError, match="already runs vim"):  # not the 120 s timeout's own error
        started(w, path)
    assert calls(w, "hc", "kill") == [] and w.hc_runs == []
    t["foreground"] = {"argv": ["/bin/zsh"], "pid": 999}  # a shell that is not the terminal's own
    with pytest.raises(core.CommandError, match="already runs /bin/zsh"):
        started(w, path)
    assert calls(w, "hc", "kill") == [] and w.hc_runs == []


def test_start_agent_refuses_a_terminal_of_another_workspace(w):
    path = checkout(w)
    w.term("run-x", "/other", {"muster.path": "/other"})
    with pytest.raises(core.CommandError, match="belongs to /other"):
        started(w, path)
    assert calls(w, "hc", "kill") == []


def test_start_agent_times_out(w, monkeypatch):
    path = checkout(w)
    w.hc_start = "none"
    jump(monkeypatch, 0, 121)
    with pytest.raises(core.CommandError, match="was not ready in run-x within 120 s"):
        started(w, path)


@pytest.mark.parametrize("late", [1, 0])
def test_session_reads_a_starting_terminal_as_unknown_not_gone(w, late):
    path = checkout(w)
    w.hc_start = "none"
    herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], []))
    w.fg_late[w.find("run-x")["address"]] = late
    assert herdr_core.session({"pane": "run-x", "name": "run-x", "path": path}, recheck=True) == (None, None)


@pytest.mark.parametrize("late", [1, 0])
def test_quiet_waits_on_a_terminal_whose_agent_is_starting(w, late):
    path = checkout(w)
    w.hc_start = "none"
    herdr_core.create(path, path, "run-x", herdr_core.start_line(["claude"], []))
    w.fg_late[w.find("run-x")["address"]] = late
    with pytest.raises(NotReady, match="its agent is starting"):
        herdr_core.quiet(path)


def test_open_tab_makes_no_terminal(w):
    path = checkout(w)
    assert herdr_core.open_tab(path, path, "run", [], "run-x") == "run-x"
    assert calls(w, "hc", "run") == []


def test_prompt_delivers_with_turn_proof(w):
    w.hc_live(w.clone, "muster/7", "run-x")
    assert herdr_core.prompt("run-x", "the brief") == "working"
    assert w.submitted == ["the brief"]
    assert w.calls[-1] == ["hc", "send", "--wait", "--timeout", "10", "--json", "--", "run-x", "the brief"]


def test_press_sends_one_named_key(w):
    w.hc_live(w.clone, "muster/7", "run-x")
    assert herdr_core.press("run-x", "n") is None
    assert w.pressed == [("run-x", "n")]
    assert w.calls[-1] == ["hc", "keys", "run-x", "n", "--json"]


def test_interrupt_presses_the_stop_key_of_a_working_agent(w):
    w.hc_live(w.clone, "muster/7", "t1", state="working")
    assert herdr_core.interrupt("t1") is None
    assert w.interrupted == ["t1"]
    assert w.calls[-1] == ["hc", "interrupt", "t1", "--json", "--timeout", "10"]


def test_interrupt_that_did_not_stop_the_turn_raises(w):
    w.hc_live(w.clone, "muster/7", "t1", state="working")
    w.interrupt_outcome = "no_effect"
    with pytest.raises(core.CommandError, match="did not stop t1: no_effect"):
        herdr_core.interrupt("t1")


def test_interrupt_with_no_agent_presses_nothing(w):
    with pytest.raises(core.CommandError, match="no agent in nope"):
        herdr_core.interrupt("nope")
    assert w.interrupted == []


@pytest.mark.parametrize("state", ["blocked", "idle"])
def test_interrupt_of_an_agent_not_working_presses_nothing(w, state):
    w.hc_live(w.clone, "muster/7", "t1", state=state)
    with pytest.raises(multiplexers.Blocked):
        herdr_core.interrupt("t1")
    assert w.interrupted == []


def test_width_is_the_terminals_columns(w):
    w.hc_live(w.clone, "muster/7", "run-x")
    assert herdr_core.width("run-x") == 200 and herdr_core.width("nope") is None


def test_prompt_reports_blocked_when_the_turn_stops_at_a_dialog(w, monkeypatch):
    w.hc_live(w.clone, "muster/7", "run-x")
    real = core.run

    def run(argv, env=None, timeout=300):
        out = real(argv, env)
        if argv[:2] == ["hc", "send"] and "--wait" in argv:  # hc: the turn started, then waited at a dialog
            return json.dumps({**json.loads(out), "wait": {"status": "blocked", "ended": False}})
        return out
    monkeypatch.setattr(core, "run", run)
    assert herdr_core.prompt("run-x", "the brief") == "blocked"
    assert w.submitted == ["the brief"]


def test_prompt_on_a_dialog_raises_blocked_and_sends_nothing(w):
    w.hc_live(w.clone, "muster/7", "run-x", state="blocked")
    with pytest.raises(multiplexers.Blocked):
        herdr_core.prompt("run-x", "the brief")
    assert w.submitted == []


def test_prompt_without_turn_proof_is_unproven(w):
    w.hc_live(w.clone, "muster/7", "run-x")
    w.hc_send = "not_started"
    with pytest.raises(core.CommandError) as err:
        herdr_core.prompt("run-x", "the brief")
    assert not isinstance(err.value, multiplexers.Blocked)


def test_prompt_to_a_bare_shell_or_a_stale_status_types_nothing(w):
    w.term("sh-x", "/x")
    with pytest.raises(core.CommandError):
        herdr_core.prompt("sh-x", "the brief")
    _, a = w.hc_live(w.clone, "muster/7", "run-x")
    w.hc[a]["foreground"] = None
    with pytest.raises(core.CommandError):
        herdr_core.prompt("run-x", "the brief")
    assert w.typed == w.submitted == []


def test_queue_types_one_prompt_with_no_wait(w):
    w.hc_live(w.clone, "muster/7", "run-x")
    assert herdr_core.queue("run-x", "later") is None
    assert w.submitted == ["later"]
    assert w.calls[-1] == ["hc", "send", "--json", "--", "run-x", "later"]


def test_queue_on_a_dialog_raises_blocked_and_sends_nothing(w):
    w.hc_live(w.clone, "muster/7", "run-x", state="blocked")
    with pytest.raises(multiplexers.Blocked):
        herdr_core.queue("run-x", "later")
    assert w.submitted == []


def test_queue_to_a_bare_shell_types_nothing(w):
    w.term("sh-x", "/x")
    with pytest.raises(core.CommandError):
        herdr_core.queue("sh-x", "later")
    assert w.typed == w.submitted == []


def test_panes_lists_muster_and_other_terminals_in_the_checkout(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x")
    w.term("sub", path + "/sub")
    w.term(None, "/elsewhere")
    found = {p["pane_id"]: p for p in herdr_core.panes(path)}
    assert set(found) == {"run-x", "sub"}
    assert found["run-x"]["agent"] == "claude"
    assert found["sub"]["agent"] is None


def test_panes_does_not_count_a_stale_status_as_an_agent(w):
    path, a = w.hc_live(w.clone, "muster/7", "run-x")
    w.hc[a]["foreground"] = None
    assert [p["agent"] for p in herdr_core.panes(path)] == [None]


def test_a_missing_herdr_app_binary_runs_hidden(w, monkeypatch):
    path = checkout(w)
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[0] in ("herdr-app", "open"):
            raise FileNotFoundError(argv[0])
        return real(argv, env)
    monkeypatch.setattr(core, "run", run)
    assert herdr_core.create(path, path, "run-x") == "run-x"
    assert "herdr.space" not in w.find("run-x")["labels"]


@pytest.mark.parametrize("kind", config.KINDS)
def test_quiet_passes_an_idle_agent_and_the_spaces_shell(w, kind):
    w.kind = kind
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    herdr_core.space(path)
    seen = herdr_core.quiet(path)
    assert sorted((str(e[1]), e[2], e[3]) for e in seen) == [("None", None, None), ("run-x", kind, "done")]
    json.dumps(seen)


def test_quiet_is_the_same_twice_when_nothing_changed(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    assert herdr_core.quiet(path) == herdr_core.quiet(path)


@pytest.mark.parametrize("state", ["working", "blocked"])
def test_quiet_refuses_a_working_agent_or_a_dialog(w, state):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state=state)
    with pytest.raises(NotReady):
        herdr_core.quiet(path)


def test_quiet_refuses_a_background_job_but_not_a_helper(w):
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    w.procs[998] = (w.hc[a]["foreground"]["pid"], "node /x/foo-mcp")
    herdr_core.quiet(path)
    w.procs[999] = (w.hc[a]["pid"], "sleep 100")
    with pytest.raises(NotReady):
        herdr_core.quiet(path)


def test_quiet_passes_only_an_idle_codex_own_children(w):
    w.kind = "codex"
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    codex, helper = w.hc[a]["foreground"]["pid"], "/opt/homebrew/bin/codex --codex-run-as-fs-helper"
    code_mode = "/opt/homebrew/Caskroom/codex/0.179.0/bin/codex-code-mode-host --listen grpc+stdio://"
    w.procs[998] = (codex, helper)  # a walled Codex keeps one for its whole session
    w.procs[990] = (codex, code_mode)  # from its first tool call on
    herdr_core.quiet(path)
    for parent, command in ((codex, f"{code_mode} more"), (codex, code_mode.split()[0]), (990, code_mode), (998, code_mode),
                            (990, "sleep 100"), (w.hc[a]["pid"], code_mode), (codex, "codex"), (codex, f"{helper} more"), (codex, "codex exec --codex-run-as-fs-helper"),
                            (998, helper), (998, "sleep 100"), (w.hc[a]["pid"], helper)):
        w.procs[999] = (parent, command)
        with pytest.raises(NotReady, match="background"):
            herdr_core.quiet(path)
    del w.procs[999]
    w.hc[a]["status"]["state"] = "working"
    with pytest.raises(NotReady):
        herdr_core.quiet(path)


# A shut-in role's line (muster/pi.py, omp.py): srt stays in the foreground and the harness is its child, as ps
# shows it (pi renames its process; omp keeps its command line).
@pytest.mark.parametrize("kind, line, harness", [
    ("pi", ["/opt/homebrew/bin/pi", "-ne"], "pi"),
    ("pi", ["/opt/homebrew/bin/pi", "-ne"], "node /opt/homebrew/bin/pi -ne"),
    ("omp", ["/bin/sh", "-c", multiplexers.SH_WRAPPER, "/opt/homebrew/bin/omp"], "/opt/homebrew/bin/omp --auto-approve"),
])
def test_quiet_passes_an_idle_agent_inside_srt_but_not_what_it_runs(w, kind, line, harness):
    w.kind = kind
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    srt = w.hc[a]["foreground"]["pid"]
    argv = ["node", "/opt/homebrew/bin/srt", "--settings", "/s.json", "--", *line]
    w.hc[a]["foreground"]["argv"] = argv
    w.procs[srt] = (w.hc[a]["pid"], " ".join(argv))
    w.procs[995] = (srt, harness)
    w.procs[996] = (995, "node /x/foo-mcp")
    herdr_core.quiet(path)
    for parent, command in ((995, "sleep 100"), (995, harness), (srt, "sleep 100"), (w.hc[a]["pid"], harness)):
        w.procs[999] = (parent, command)
        with pytest.raises(NotReady, match="background"):
            herdr_core.quiet(path)


def test_quiet_passes_a_codex_server_and_its_idle_children_but_not_its_tool_command(w):
    w.kind = "codex"
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    screen = w.hc[a]["foreground"]["pid"]
    sock = "/tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock"
    w.procs[980] = (screen, f'codex app-server -c check_for_update_on_startup=false -c model="m" --listen unix://{sock}')
    w.procs[981] = (980, "/opt/homebrew/Caskroom/codex/0.179.0/bin/codex-code-mode-host --listen grpc+stdio://")
    w.procs[982] = (980, "/opt/homebrew/bin/codex --codex-run-as-fs-helper")
    herdr_core.quiet(path)  # idle again after a tool call, in a role: the probe's tree of 2026-12-20
    w.procs[983] = (980, "sleep 20")  # a turn's tool command runs under the server: work
    with pytest.raises(NotReady, match="background"):
        herdr_core.quiet(path)
    del w.procs[983]
    w.procs[980] = (w.hc[a]["pid"], w.procs[980][1])  # a server that is no child of the Codex screen
    with pytest.raises(NotReady, match="background"):
        herdr_core.quiet(path)


def test_quiet_refuses_a_second_agent_under_one_not_inside_srt(w):
    w.kind = "pi"
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    w.procs[999] = (w.hc[a]["foreground"]["pid"], "pi")
    with pytest.raises(NotReady, match="background"):
        herdr_core.quiet(path)


def test_quiet_refuses_a_plain_program_in_a_shell(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    b = w.term(None, path)
    w.hc[b]["foreground"] = {"argv": ["vim"], "pid": 997}
    w.procs[997] = (w.hc[b]["pid"], "vim")
    with pytest.raises(NotReady):
        herdr_core.quiet(path)
    w.hc[b]["foreground"] = {"argv": ["lazygit"], "pid": 997}
    w.procs[997] = (w.hc[b]["pid"], "lazygit")
    herdr_core.quiet(path)


def test_quiet_passes_a_checkout_with_no_terminals(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    core.run(["hc", "kill", "run-x", "--json"])
    assert herdr_core.quiet(path) == []


def test_remove_closes_the_space_ends_terminals_and_removes_the_checkout(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    herdr_core.create(path, path, "run-x")
    argv = herdr_core.remove_argv(path, path, False)
    w.handle(argv)
    assert w.spaces == {}
    assert not [t for t in w.hc.values() if t["labels"].get("muster.path") == path]
    assert path not in w.worktrees
    assert argv[2].endswith(shlex.join(["git", "-C", f"{w.clone}/.git", "worktree", "remove", path]))


def test_remove_with_force_passes_force_to_git(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    assert herdr_core.remove_argv(path, path, True)[2].endswith(
        shlex.join(["worktree", "remove", "--force", path]))


def test_remove_without_a_window_still_removes_terminals_and_checkout(w):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    w.window = False
    argv = herdr_core.remove_argv(path, path, False)
    assert "space.close" not in argv[2]
    w.handle(argv)
    assert not calls(w, "open")
    assert path not in w.worktrees
    assert w.find("run-x") is None


def test_a_failed_git_remove_is_retried_from_quiet(w, monkeypatch):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    argv = herdr_core.remove_argv(path, path, False)
    original = w.git

    def failing(where, args):
        if args[:2] == ["worktree", "remove"]:
            raise core.CommandError("git worktree remove: exit 1")
        return original(where, args)
    monkeypatch.setattr(w, "git", failing)
    with pytest.raises(core.CommandError):
        w.handle(argv)
    monkeypatch.setattr(w, "git", original)
    assert path in w.worktrees
    assert herdr_core.quiet(path) == []
    w.handle(herdr_core.remove_argv(path, path, False))
    assert path not in w.worktrees


def analysis(w, name="ana"):
    folder = w.clone / name
    folder.mkdir()
    return str(folder), herdr_core.open_workspace(str(folder), "l")


def test_open_workspace_starts_a_named_shell_in_the_folders_space(w):
    cwd, rec = analysis(w)
    assert rec["terminal"] == rec["pane"]
    assert re.fullmatch(r"muster-[0-9a-f]{8}", rec["pane"])
    assert rec["workspace"] == cwd
    t = w.find(rec["pane"])
    assert t["labels"]["muster.path"] == cwd
    assert t["labels"]["herdr.space"] in w.spaces


def test_two_opens_of_one_folder_are_two_terminals_in_one_space(w):
    cwd, first = analysis(w)
    second = herdr_core.open_workspace(cwd, "l")
    assert first["pane"] != second["pane"]
    assert len(w.spaces) == 1
    spaces = {w.find(r["pane"])["labels"]["herdr.space"] for r in (first, second)}
    assert len(spaces) == 1


def test_analysis_gone_after_the_terminal_is_killed(w):
    _, rec = analysis(w)
    assert not herdr_core.analysis_gone(rec)
    herdr_core.analysis_check(rec)
    w.handle(["hc", "kill", rec["pane"], "--json"])
    assert herdr_core.analysis_gone(rec)
    with pytest.raises(NotReady):
        herdr_core.analysis_check(rec)


def test_analysis_check_refuses_a_terminal_relabelled_elsewhere(w):
    _, rec = analysis(w)
    w.handle(["hc", "label", rec["pane"], "muster.path=/elsewhere", "--json"])
    with pytest.raises(NotReady):
        herdr_core.analysis_check(rec)


def test_close_ends_only_musters_terminal(w):
    _, rec = analysis(w)
    (sid,) = w.spaces
    shell = [t for t in w.hc.values() if t["labels"].get("herdr.space") == sid and t["name"] != rec["pane"]]
    w.handle(herdr_core.close_argv(rec))
    assert sid in w.spaces
    assert herdr_core.get(rec["pane"]) is None
    assert all(t["state"] == "live" for t in shell)


def test_quiet_refuses_a_program_behind_a_stale_agent_status(w):
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    shell = w.hc[a]["pid"]
    del w.procs[w.hc[a]["foreground"]["pid"]]  # Claude exited; hc left its status
    w.procs[996] = (shell, "vim notes")
    w.hc[a]["foreground"] = {"argv": ["vim", "notes"], "pid": 996}
    with pytest.raises(herdr_core.NotReady, match="vim"):
        herdr_core.quiet(path)


def test_a_bare_shell_is_its_own_foreground_and_claude_gone_leaves_no_agent(w):
    """Live 2026-11-19: hc reports a shell at its prompt as foreground `/bin/zsh -l`; after Claude exits the status
    stays but the foreground is the shell again."""
    path = checkout(w)
    started(w, path)
    assert herdr_core.agent("run-x")["agent_status"] == "idle"
    next(t for t in w.hc.values() if t["name"] == "run-x")["foreground"] = None  # Claude exited, status left
    assert herdr_core.agent("run-x") is None


def test_quiet_passes_a_leftover_status_when_the_shell_is_the_foreground(w):
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="working")
    t = w.hc[a]
    del w.procs[t["foreground"]["pid"]]  # Claude exited; hc left "working"
    t["foreground"] = {"argv": ["/bin/zsh", "-l"], "pid": t["pid"], "cwd": path}
    assert [e[0] for e in herdr_core.quiet(path)] == [a]


def test_quiet_refuses_a_terminal_whose_shell_is_not_running(w):
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    del w.procs[w.hc[a]["pid"]]
    with pytest.raises(NotReady, match="is not running"):
        herdr_core.quiet(path)


def with_machine_space(w, monkeypatch):
    """The app lists a space of a remote machine on the same folder (herdr-app ls: "machine" set)."""
    real = core.run

    def run(argv, env=None, timeout=300):
        out = real(argv, env)
        if argv == ["herdr-app", "ls"]:
            spaces = json.loads(out)["spaces"]
            return json.dumps({"spaces": [{**s, "machine": "remote"} if s["id"] == "remote" else s for s in spaces]})
        return out
    monkeypatch.setattr(core, "run", run)


def test_a_space_of_a_remote_machine_on_the_folder_is_not_the_checkouts_space(w, monkeypatch):
    path = checkout(w)
    w.spaces["remote"] = {"name": "x", "folder": path}
    with_machine_space(w, monkeypatch)
    herdr_core.create(path, path, "run-x")
    assert len(calls(w, "herdr-app", "do", "space.new")) == 1
    assert calls(w, "hc", "label")[-1][3] != "herdr.space=remote"


def test_remove_does_not_close_a_remote_machines_space_on_the_folder(w, monkeypatch):
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    w.spaces["remote"] = {"name": "x", "folder": path}
    with_machine_space(w, monkeypatch)
    w.handle(herdr_core.remove_argv(path, path, False))
    assert "remote" in w.spaces and path not in w.worktrees


def test_kind_ignores_a_stray_brace_before_the_json():
    error = core.CommandError('hc get x: exit 3\nwarning {x}\n{"error": {"kind": "not_found"}}')
    assert herdr_core.kind(error) == "not_found"


def test_close_tab_ends_and_removes_the_terminal_and_closing_one_already_gone_is_no_error(w):
    path = checkout(w)
    pane = herdr_core.create(path, path, "run-x")
    herdr_core.close_tab(pane)
    assert herdr_core.pane(pane) is None
    herdr_core.close_tab(pane)  # hc no longer knows it: counts as closed


def test_quiet_refuses_outside_process_with_no_terminals(w, monkeypatch):
    import muster.multiplexers.orca as orca
    path, _ = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    core.run(["hc", "kill", "run-x", "--json"])
    monkeypatch.setattr(orca, "cwd_pids", lambda path: {999})
    with pytest.raises(NotReady):
        herdr_core.quiet(path)


def test_quiet_refuses_unavailable_cwd_evidence(w, monkeypatch):
    import muster.multiplexers.orca as orca
    path = checkout(w)
    def fail(path):
        raise core.CommandError("lsof failed")
    monkeypatch.setattr(orca, "cwd_pids", fail)
    with pytest.raises(NotReady, match="cannot inspect"):
        herdr_core.quiet(path)


def test_quiet_allows_known_tree_and_refuses_other_cwd(w, monkeypatch):
    import muster.multiplexers.orca as orca
    path, address = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    shell = w.hc[address]["pid"]
    monkeypatch.setattr(orca, "cwd_pids", lambda path: {shell})
    herdr_core.quiet(path)
    monkeypatch.setattr(orca, "cwd_pids", lambda path: {shell, 999999})
    with pytest.raises(NotReady, match="outside"):
        herdr_core.quiet(path)


def test_cwd_scan_includes_descendant_folders(tmp_path, monkeypatch):
    import muster.multiplexers.orca as orca
    path = str(tmp_path)
    monkeypatch.setattr(core, "run", lambda argv: f"p999\nn{path}/nested\np1000\nn{path}-other\n")
    assert orca.cwd_pids(path) == {999}


@pytest.mark.parametrize("status", [None, {}, {"app": "claude-code"}])
def test_missing_status_with_proven_foreground_is_startup_dialog(w, status):
    _, address = w.hc_live(w.clone, "muster/7", "run-x")
    w.hc[address]["status"] = status
    agent = herdr_core.agent("run-x")
    assert agent["agent_status"] == "blocked"
    assert "start-up dialog" in agent["reason"]
    w.hc[address]["foreground"] = {"argv": ["/bin/zsh", "-l"]}
    assert herdr_core.agent("run-x") is None


def test_start_waits_past_missing_status_then_accepts_ready(w, monkeypatch):
    path, address = w.hc_live(w.clone, "muster/7", "run-x")
    w.hc[address]["status"] = None
    monkeypatch.setattr(herdr_core, "sleep", lambda _: w.hc[address].update(status={"app": "claude-code", "state": "idle"}))
    started(w, path)
    assert herdr_core.agent("run-x")["agent_status"] == "idle"


def test_start_reports_persistent_missing_status_after_wait(w, monkeypatch):
    path, address = w.hc_live(w.clone, "muster/7", "run-x")
    w.hc[address]["status"] = None
    jump(monkeypatch, 0, 1, 121)
    started(w, path)
    assert herdr_core.agent("run-x")["startup_dialog"]
