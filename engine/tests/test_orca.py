import json
import shlex

import pytest

import muster.config as config
import muster.core as core
import muster.multiplexers as multiplexers
import muster.multiplexers.orca as orca
from tests.fake_orca import OrcaWorld


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = OrcaWorld(tmp_path)

    def run(argv, env=None, timeout=300):
        out = w.handle(argv)
        if out is None:
            raise AssertionError(argv)
        return out
    monkeypatch.setattr(core, "run", run)
    monkeypatch.setattr(orca, "sleep", lambda s: None)
    w.clone = tmp_path / "clone"
    w.clone.mkdir()
    return w


def jump(monkeypatch, *times):
    """orca.clock returns these, then the last one forever."""
    seq = list(times)
    monkeypatch.setattr(orca, "clock", lambda: seq.pop(0) if len(seq) > 1 else seq[0])


def tab(w, title="run-x"):
    """A new Orca worktree with a titled shell: (workspace, pane)."""
    path = orca.worktree_path(w.clone, "muster/7")
    ws = orca.create_worktree(str(w.clone), "muster/7", "main", path, "l")["workspace"]
    return ws, orca.open_tab(ws, path, "l", [], title)


def calls(w, *prefix):
    return [c for c in w.calls if c[: len(prefix)] == list(prefix)]


def test_a_new_branch_gets_orcas_own_worktree(world):
    path = orca.worktree_path(world.clone, "muster/7")
    made = orca.create_worktree(str(world.clone), "muster/7", "main", path, "l")
    assert made["path"] == path
    assert made["workspace"] == f"{world.repos[str(world.clone)]}::{path}"
    assert calls(world, "orca", "repo", "add")


def test_an_existing_branch_gets_gits_checkout_and_open_tab_makes_it_visible(world):
    world.repos[str(world.clone)] = "repo9"
    world.branches[(str(world.clone), "muster/3")] = "sha_x"
    path = orca.worktree_path(world.clone, "muster/3")
    made = orca.create_worktree(str(world.clone), "muster/3", "main", path, "l")
    assert ["git", "-C", str(world.clone), "worktree", "add", path, "muster/3"] in world.calls
    assert not calls(world, "orca", "worktree", "create")
    assert world.visible == set()
    orca.open_tab(made["workspace"], path, "l", [], "run-x")
    assert world.visible == {"repo9"}


def test_open_tab_waits_until_orca_finds_a_git_made_checkout(world):
    world.repos[str(world.clone)] = "repo9"
    world.branches[(str(world.clone), "muster/3")] = "sha_x"
    world.found_late = 3  # live: Orca finds a git-made checkout about 16 s after `git worktree add`
    path = orca.worktree_path(world.clone, "muster/3")
    made = orca.create_worktree(str(world.clone), "muster/3", "main", path, "l")
    assert orca.pane(orca.open_tab(made["workspace"], path, "l", [], "run-x"))


def test_open_tab_gives_up_when_orca_never_finds_the_checkout(world, monkeypatch):
    world.repos[str(world.clone)] = "repo9"
    world.branches[(str(world.clone), "muster/3")] = "sha_x"
    world.found_late = 10**6
    path = orca.worktree_path(world.clone, "muster/3")
    made = orca.create_worktree(str(world.clone), "muster/3", "main", path, "l")
    jump(monkeypatch, 0, 0, 1000)
    with pytest.raises(core.CommandError, match="not found by Orca"):
        orca.open_tab(made["workspace"], path, "l", [], "run-x")
    assert not calls(world, "orca", "terminal", "create")


def test_worktrees_lists_git_checkouts_and_adds_nothing(world):
    assert all(w["open_workspace_id"] is None for w in orca.worktrees(str(world.clone)))
    assert not calls(world, "orca", "repo", "add")
    path = orca.worktree_path(world.clone, "muster/7")
    orca.create_worktree(str(world.clone), "muster/7", "main", path, "l")
    listed = orca.worktrees(str(world.clone))
    assert listed[0]["is_linked_worktree"] is False
    assert listed[1]["is_linked_worktree"] is True and listed[1]["branch"] == "muster/7"
    assert listed[1]["open_workspace_id"]


def test_open_tab_waits_for_the_title(world):
    world.title_late = 2
    _, p = tab(world)
    made = next(t for t in world.terminals.values() if t["paneTitle"])
    assert p.endswith(f"#{made['tabId']}:{made['leafId']}")
    assert not calls(world, "orca", "terminal", "set-pane-title")


def test_open_tab_sets_the_title_itself_when_orca_never_shows_it(world, monkeypatch):
    world.title_late = 10**6
    jump(monkeypatch, 0, 0, 100)
    tab(world)
    assert len(calls(world, "orca", "terminal", "set-pane-title")) == 1


def test_open_tab_survives_a_headless_orca_refusing_set_pane_title(world, monkeypatch):
    world.headless, world.title_late = True, 10**6
    jump(monkeypatch, 0, 0, 100)
    _, p = tab(world)
    assert len(calls(world, "orca", "terminal", "set-pane-title")) == 1
    assert orca.pane(p)


def test_open_tab_reuses_a_titled_shell_left_by_a_crash(world):
    ws, p = tab(world)
    assert orca.open_tab(ws, "/unused", "l", [], "run-x") == p
    creates = [c for c in calls(world, "orca", "terminal", "create") if "run-x" in c]
    assert len(creates) == 1


def test_a_clean_start_types_env_minus_i_and_no_export(world):
    world.boot = ["working"]
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude", "--model", "opus"], ["HERMES_HOME=/h", "GH_TOKEN="], clean=True)
    assert world.typed == [f"exec {multiplexers.clean_env(['HERMES_HOME=/h', 'GH_TOKEN='])} claude --model opus"]
    assert orca.owned_agent(orca.live(p), "claude")


def test_start_types_claude_with_its_env_and_waits_until_ready(world):
    world.boot = ["working"]
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude", "--model", "opus", "--settings", "/s"], ["HERMES_HOME=/h", "GH_TOKEN="])
    env = " ".join(map(shlex.quote, ["HERMES_HOME=/h", "GH_TOKEN="]))
    line = " ".join(map(shlex.quote, ["claude", "--model", "opus", "--settings", "/s"]))
    assert world.typed == [f"export {env}; exec env {line}"]
    assert orca.agent(p)["agent_status"] == "done"


def test_plain_start_replaces_shell_with_exact_argv(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude", "--model", "a b"], [])
    row = orca.find(p)
    assert world.typed == ["exec env claude --model 'a b'"]
    assert orca.owned_agent(row, "claude")
    assert orca.quiet(row["worktreeId"])


def test_clean_wrapped_start_keeps_exact_wrapper_and_owns_terminal(world):
    world.kind = "pi"
    _, p = tab(world)
    argv = ["node", "/srt", "--settings", "/a b", "--", "pi", "--model", "a b"]
    orca.start_agent("run-x", "pi", p, argv, [], clean=True)
    assert world.typed == ["exec " + multiplexers.clean_env([]) + " " + shlex.join(argv)]
    assert orca.owned_agent(orca.live(p), "pi")


@pytest.mark.parametrize("wrapper", [
    "srt --settings /profile -- pi",
    "node /opt/homebrew/bin/srt --settings /profile -- pi",
    "node /opt/homebrew/lib/node_modules/@anthropic-ai/sandbox-runtime/dist/cli.js --settings /profile -- pi",
    'node /opt/homebrew/bin/srt --settings /profile -- /bin/sh -c PI_PROXY="$HTTPS_PROXY" exec "$0" "$@" pi',
])
def test_known_sandbox_agent_wrappers_prove_ownership(world, wrapper):
    world.kind = "pi"
    _, p = tab(world)
    orca.start_agent("run-x", "pi", p, ["pi"], [])
    t = world.terminals[orca.live(p)["handle"]]
    world.procs[t["agent_pid"]] = (t["login"], wrapper)
    assert orca.owned_agent(orca.live(p), "pi")


def test_unrelated_node_wrapper_does_not_prove_agent_ownership(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    t = world.terminals[orca.live(p)["handle"]]
    world.procs[t["agent_pid"]] = (t["login"], "node unrelated.js -- claude")
    world.procs[9001] = (t["agent_pid"], "-/bin/zsh -l")
    assert not orca.owned_agent(orca.live(p), "claude")


def test_direct_agents_running_shell_job_is_busy(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    t = world.terminals[orca.live(p)["handle"]]
    world.procs[9001] = (t["agent_pid"], "bash deploy.sh")
    with pytest.raises(multiplexers.NotReady, match="bash deploy.sh"):
        orca.quiet(t["worktreeId"])


def test_nested_agent_is_not_terminal_owner(world):
    _, h = world.orca_live(world.clone, "muster/7", "run-x")
    row = orca.find(h)
    assert not orca.owned_agent(row, "claude")


def test_start_that_never_gets_ready_raises(world, monkeypatch):
    world.agent_start = "none"
    _, p = tab(world)
    jump(monkeypatch, 0, 0, 0, 1000)
    with pytest.raises(core.CommandError):
        orca.start_agent("run-x", "claude", p, ["claude"], [])


@pytest.mark.parametrize("observation", ["wrong-kind", "missing-process"])
def test_start_requires_expected_owned_agent(world, monkeypatch, observation):
    _, p = tab(world)
    original = orca.agent

    def observed(*args, **kwargs):
        result = original(*args, **kwargs)
        if result and observation == "wrong-kind":
            result["agent"] = "pi"
        return result

    monkeypatch.setattr(orca, "agent", observed)
    if observation == "missing-process":
        monkeypatch.setattr(orca, "owned_agent", lambda *_: False)
    jump(monkeypatch, 0, 0, 1000)
    with pytest.raises(core.CommandError, match="not ready"):
        orca.start_agent("run-x", "claude", p, ["claude"], [])


def test_a_waiting_agent_reads_blocked_and_refuses_a_prompt(world):
    world.agent_start = "waiting"
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    assert orca.agent(p)["agent_status"] == "blocked"
    with pytest.raises(multiplexers.Blocked):
        orca.prompt(p, "hi")


def test_a_proven_prompt_is_delivered_even_if_orca_still_reads_done(world):
    world.after_turn = "done"
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    assert orca.prompt(p, "hi") == "working"


def test_a_proven_prompt_that_lands_on_a_dialog_is_delivered_and_blocked(world):
    world.after_turn = "waiting"
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    assert orca.prompt(p, "hi") == "blocked"
    assert len(world.submitted) == 1


def test_a_prompt_without_turn_proof_is_unproven(world):
    world.send_mode = "accepted"
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    with pytest.raises(core.CommandError) as e:
        orca.prompt(p, "hi")
    assert type(e.value) is core.CommandError


def test_after_a_restart_the_pane_is_unknown_not_gone(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    world.restart()
    assert orca.pane(p) is not None
    with pytest.raises(core.CommandError, match="detached"):
        orca.agent(p)
    with pytest.raises(core.CommandError, match="detached"):
        orca.prompt(p, "x")
    world.adopt()
    assert orca.agent(p)["agent_status"] == "done"


def test_a_pane_key_with_a_stale_tab_and_leaf_does_not_match_its_title(world):
    ws, p = tab(world)
    stale = orca.key(ws, "run-x", "tab-gone:leaf-gone")
    assert orca.pane(stale) is None
    with pytest.raises(core.CommandError):
        orca.queue(stale, "do not send")
    orca.close_tab(stale)
    assert orca.pane(p) is not None
    assert orca.pane(orca.key(ws, "run-other", "tab-gone:leaf-gone")) is None


def test_two_terminals_with_one_title_do_not_confuse_a_pane_key(world):
    ws, p = tab(world)
    world.terminal(ws, ws.split("::", 1)[1], "run-x")
    assert orca.pane(p)["pane_id"] == p
    with pytest.raises(core.CommandError, match="close the extra one"):
        orca.open_tab(ws, "/unused", "l", [], "run-x")


def test_an_agent_is_found_by_name_in_its_workspace(world):
    ws, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    assert orca.agent("run-x", workspace=ws)["pane_id"] == p


def test_two_terminals_with_one_title_is_an_error(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    ws = orca.parse(p)[0]
    world.terminal(ws, ws.split("::", 1)[1], "run-x")
    with pytest.raises(core.CommandError, match="close the extra one"):
        orca.agent("run-x", workspace=ws)


def test_an_unknown_orca_state_is_neither_ready_nor_delivered(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    world.orca_agents[next(iter(world.orca_agents))]["state"] = "thinking"
    status = orca.agent(p)["agent_status"]
    assert status == "orca-thinking"
    assert status not in multiplexers.READY and status not in multiplexers.DELIVERED


def test_an_orphan_elsewhere_does_not_stall_a_name_lookup(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    world.restart()
    assert orca.agent("run-y", workspace=orca.parse(p)[0]) is None


def test_a_delivered_prompt_stays_delivered_if_the_state_read_fails(world, monkeypatch):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    real = orca.agent

    def agent(target):
        if world.submitted:
            raise core.CommandError("orca: flaky")
        return real(target)
    monkeypatch.setattr(orca, "agent", agent)
    assert orca.prompt(p, "hi") == "working"


def test_a_prompt_into_a_bare_shell_sends_nothing(world):
    _, p = tab(world)
    with pytest.raises(core.CommandError, match="nothing sent"):
        orca.prompt(p, "hi")
    assert not calls(world, "orca", "terminal", "send")


def test_queue_types_one_prompt_with_no_wait(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    handle = orca.find(p)["handle"]
    assert orca.queue(p, "later") is None
    assert world.submitted == ["later"]
    assert calls(world, "orca", "terminal", "send")[-1][:-1] == [
        "orca", "terminal", "send", "--terminal", handle, "--text", "later", "--enter"]


def test_queue_on_a_dialog_raises_blocked(world):
    world.agent_start = "waiting"
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    with pytest.raises(multiplexers.Blocked):
        orca.queue(p, "later")
    assert world.submitted == []


def test_queue_into_a_bare_shell_sends_nothing(world):
    _, p = tab(world)
    with pytest.raises(core.CommandError, match="nothing sent"):
        orca.queue(p, "later")
    assert not calls(world, "orca", "terminal", "send")


def test_a_terminal_handle_is_an_address(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    handle = orca.find(p)["handle"]
    assert orca.find(handle)["handle"] == handle
    assert orca.find("term_nope") is None
    assert orca.agent(handle)["agent"] == "claude"
    assert orca.agent("run-x", workspace=orca.parse(p)[0])["agent"] == "claude"
    assert orca.agent(p)["agent"] == "claude"
    orca.prompt(handle, "x")
    orca.queue(handle, "y")
    sent = calls(world, "orca", "terminal", "send")[-2:]
    assert [c[c.index("--terminal") + 1] for c in sent] == [handle, handle]


def test_open_worktree_is_the_workspace_id(world):
    world.repos[str(world.clone)] = "repo9"
    assert orca.open_worktree(str(world.clone), "/p", "l") == "repo9::/p"


def test_agent_by_key_keeps_the_keys_title_when_claude_retitles_the_terminal(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    next(t for t in world.terminals.values() if t["paneTitle"] == "run-x")["paneTitle"] = "Claude: fixing a bug"
    assert orca.agent(p)["name"] == "run-x"


def test_remove_argv_names_the_checkout_by_id():
    assert orca.remove_argv("rid::/p", "/p", True) == [
        "orca", "worktree", "rm", "--worktree", "id:rid::/p", "--force", "--json"]


def quiet_world(w):
    path, h = w.orca_live(w.clone, "muster/7", "run-x")
    return path, h, w.wid(path), w.terminals[h]["shell"], w.terminals[h]["agent_pid"]


@pytest.mark.parametrize("kind", config.KINDS)
def test_an_idle_checkout_is_quiet_with_a_stable_fingerprint(world, kind):
    world.kind = kind
    _, _, ws, _, _ = quiet_world(world)
    first = orca.quiet(ws)
    assert first == orca.quiet(ws)
    json.dumps(first)


def test_a_process_in_a_sibling_folder_sharing_the_prefix_is_not_in_the_checkout(world):
    path, _, _, _, _ = quiet_world(world)
    world.cwds[4242], world.cwds[4243] = path + "-2", path + "/sub"
    found = orca.cwd_pids(path)
    assert 4243 in found and 4242 not in found


def test_a_working_agent_is_busy(world):
    _, h, ws, _, _ = quiet_world(world)
    world.orca_agents[h]["state"] = "working"
    with pytest.raises(multiplexers.NotReady, match="is working"):
        orca.quiet(ws)


def test_a_job_under_a_shell_is_busy(world):
    _, _, ws, shell, _ = quiet_world(world)
    world.procs[9001] = (shell, "npm run dev")
    with pytest.raises(multiplexers.NotReady, match="npm run dev"):
        orca.quiet(ws)


def test_an_agents_mcp_server_is_quiet_and_its_command_is_not(world):
    _, _, ws, _, agent_pid = quiet_world(world)
    world.procs[9002] = (agent_pid, "node tally-mcp")
    orca.quiet(ws)
    world.procs[9003] = (agent_pid, "pytest -q")
    with pytest.raises(multiplexers.NotReady, match="pytest"):
        orca.quiet(ws)


@pytest.mark.parametrize("direct", [False, True])  # Codex typed into the shell, or in the shell's place (exec)
def test_only_an_idle_codex_own_children_are_quiet(world, direct):
    world.kind = "codex"
    _, h, ws, shell, codex = quiet_world(world)
    if direct:
        world.procs[shell] = (world.procs[shell][0], world.procs.pop(codex)[1])
        codex = shell
    helper = "/opt/homebrew/bin/codex --codex-run-as-fs-helper"
    code_mode = "/opt/homebrew/Caskroom/codex/0.179.0/bin/codex-code-mode-host --listen grpc+stdio://"
    world.procs[9002] = (codex, helper)  # a walled Codex keeps one for its whole session
    world.procs[9001] = (codex, code_mode)  # from its first tool call on
    orca.quiet(ws)
    for parent, command in ((codex, f"{code_mode} more"), (codex, code_mode.split()[0]), (9001, code_mode), (9002, code_mode),
                            (9001, "sleep 100"), (codex, "codex"), (codex, f"{helper} more"), (codex, "codex exec --codex-run-as-fs-helper"),
                            (9002, helper), (9002, "sleep 100")):
        world.procs[9003] = (parent, command)
        with pytest.raises(multiplexers.NotReady, match="is running|shows no state"):
            orca.quiet(ws)
    del world.procs[9003]
    world.orca_agents[h]["state"] = "working"
    with pytest.raises(multiplexers.NotReady, match="is working"):
        orca.quiet(ws)


def test_a_detached_job_in_the_checkout_is_busy(world):
    path, _, ws, _, _ = quiet_world(world)
    world.cwds[9100] = path
    world.procs[9100] = (1, "python server.py")
    with pytest.raises(multiplexers.NotReady, match="outside any terminal"):
        orca.quiet(ws)


def test_a_shell_that_left_the_checkout_is_busy(world):
    path, _, ws, _, _ = quiet_world(world)
    h2 = world.terminal(ws, path, None)
    world.cwds[world.terminals[h2]["shell"]] = "/elsewhere"
    with pytest.raises(multiplexers.NotReady, match="left the checkout"):
        orca.quiet(ws)


def test_a_claude_orca_cannot_see_is_busy(world):
    _, h, ws, _, _ = quiet_world(world)
    world.orca_agents.pop(h)
    with pytest.raises(multiplexers.NotReady, match="shows no state"):
        orca.quiet(ws)


def test_an_orphaned_terminal_is_busy(world):
    _, _, ws, _, _ = quiet_world(world)
    world.restart()
    with pytest.raises(multiplexers.NotReady, match="detached"):
        orca.quiet(ws)


def test_open_workspace_adds_the_folder_once_and_titles_its_terminal(world, tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    rec = orca.open_workspace(str(folder), "deal review")
    assert calls(world, "orca", "repo", "add") == [["orca", "repo", "add", "--path", str(folder), "--kind", "folder",
                                                    "--json"]]
    assert calls(world, "orca", "terminal", "create")
    assert orca.pane(rec["pane"]) is not None
    orca.open_workspace(str(folder), "deal review")
    assert len(calls(world, "orca", "repo", "add")) == 1


def test_analysis_close_and_gone(world, tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    rec = orca.open_workspace(str(folder), "deal review")
    world.handle(orca.close_argv(rec))
    assert orca.analysis_gone(rec)
    with pytest.raises(multiplexers.NotReady):
        orca.close_argv(rec)


def test_an_extra_login_shell_in_the_checkout_is_busy(world):
    path, _, ws, _, _ = quiet_world(world)
    world.procs[9200] = (1, "/usr/bin/login -flpq u /bin/zsh -l")
    world.procs[9201] = (9200, "-/bin/zsh -l")
    world.cwds[9201] = path
    with pytest.raises(multiplexers.NotReady, match="shell from outside"):
        orca.quiet(ws)


def test_a_detached_shell_script_in_the_checkout_is_busy(world):
    path, _, ws, _, _ = quiet_world(world)
    world.cwds[9300] = path
    world.procs[9300] = (1, "bash deploy.sh")
    with pytest.raises(multiplexers.NotReady, match="outside any terminal"):
        orca.quiet(ws)


def test_cwd_pids_match_the_resolved_path(world, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    world.cwds[9400] = str(real.resolve())
    assert 9400 in orca.cwd_pids(str(link))


def test_analysis_check_rejects_a_pane_from_another_workspace(world, tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    rec = orca.open_workspace(str(folder), "deal review")
    orca.analysis_check(rec)
    with pytest.raises(multiplexers.NotReady, match="belongs to"):
        orca.analysis_check({**rec, "workspace": "repo99::/elsewhere"})


def test_open_workspace_adds_a_checkout_as_a_repo_not_a_folder(world, tmp_path):
    clone = tmp_path / "other"
    (clone / ".git").mkdir(parents=True)
    orca.open_workspace(str(clone), "review")
    assert calls(world, "orca", "repo", "add") == [["orca", "repo", "add", "--path", str(clone), "--json"]]


def test_close_tab_closes_the_terminal_and_a_second_close_runs_no_command(world):
    _, p = tab(world)
    orca.close_tab(p)
    assert orca.pane(p) is None
    world.calls.clear()
    orca.close_tab(p)
    assert not calls(world, "orca", "terminal", "close")


def test_recovery_ignores_disconnected_same_title(world):
    ws, old = tab(world)
    world.terminals[orca.find(old)["handle"]]["connected"] = False
    new = world.terminal(ws, ws.split("::", 1)[1], "run-x")
    assert orca.find(orca.open_tab(ws, "/unused", "l", [], "run-x"))["handle"] == new


def test_handle_wins_over_another_terminal_title(world):
    ws, p = tab(world)
    handle = orca.find(p)["handle"]
    world.terminal(ws, ws.split("::", 1)[1], handle)
    world.claude(handle, "done")
    assert orca.agent(handle)["pane_id"] == p


def test_stale_handle_does_not_match_replacement_title(world):
    ws, p = tab(world)
    handle = orca.find(p)["handle"]
    world.close(handle)
    replacement = world.terminal(ws, ws.split("::", 1)[1], handle)
    world.claude(replacement, "done")
    assert orca.agent(handle) is None


def test_partial_terminal_listing_cannot_prove_pane_absence(world):
    ws, _ = tab(world)
    world.terminal_truncated = True
    with pytest.raises(core.CommandError, match="terminal list is incomplete"):
        orca.find(orca.key(ws, "run-x", "tab-gone:leaf-gone"))


@pytest.mark.parametrize("raw", [False, True])
@pytest.mark.parametrize("visibility", ["hidden", "ps_missing", "ps_truncated", "disconnected", "orphaned"])
def test_live_agent_observation_is_unknown_until_recovered(world, raw, visibility):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    handle = orca.find(p)["handle"]
    target = handle if raw else p
    if visibility == "hidden":
        world.hidden = {handle}
    elif visibility == "disconnected":
        world.terminals[handle]["connected"] = False
    elif visibility == "orphaned":
        world.terminals[handle]["orphaned"] = True
    else:
        setattr(world, visibility, True)
    for _ in range(2):
        with pytest.raises(core.CommandError):
            orca.agent(target)
        assert orca.session({"pane": target}) == (None, None)
    world.hidden = set()
    world.ps_missing = world.ps_truncated = False
    world.terminals[handle].update(connected=True, orphaned=False)
    assert orca.agent(target)["agent"] == "claude"
    world.close(handle)
    assert orca.agent(target) is None
    assert orca.session({"pane": target}) == (False, None)


def test_stale_raw_handle_after_restart_is_unknown(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    handle = orca.find(p)["handle"]
    world.restart()
    with pytest.raises(core.CommandError):
        orca.agent(handle)
    assert orca.session({"pane": p}) == (None, None)


def test_owned_terminal_is_gone_after_agent_exit(world):
    _, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    handle = orca.find(p)["handle"]
    world.close(handle)
    assert orca.agent(p) is None


def test_unrelated_login_shell_does_not_prove_hidden_agent_absent(world):
    ws, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    row = orca.find(p)
    terminal = world.terminals[row["handle"]]
    world.hidden = {row["handle"]}
    world.cwds[terminal["shell"]] = "/elsewhere"
    world.cwds[terminal["agent_pid"]] = "/elsewhere"
    world.procs[9001] = (1, "/usr/bin/login")
    world.procs[9002] = (9001, "-/bin/zsh -l")
    world.cwds[9002] = ws.split("::", 1)[1]
    with pytest.raises(multiplexers.Unknown):
        orca.agent(p)


@pytest.mark.parametrize("change", ["missing", "wrong_pane", "duplicate"])
def test_memory_census_requires_exact_unambiguous_terminal(world, monkeypatch, change):
    _, p = tab(world)
    original = orca.result
    target = orca.find(p)

    def result(*args):
        data = original(*args)
        if args == ("diagnostics", "memory"):
            sessions = data["worktrees"][0]["sessions"]
            match = next(s for s in sessions if s["sessionId"] == target["ptyId"])
            if change == "missing":
                sessions.remove(match)
            elif change == "wrong_pane":
                match["paneKey"] = "other"
            else:
                sessions.append(dict(match))
        return data

    monkeypatch.setattr(orca, "result", result)
    with pytest.raises(multiplexers.Unknown):
        orca.agent(p)
    with pytest.raises(multiplexers.Unknown):
        orca.start_agent("run-x", "claude", p, ["claude"], [])
    assert not world.typed


def test_memory_census_proves_empty_recovered_pane_beside_live_agent(world):
    ws, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    recovered = world.terminal(ws, ws.split("::", 1)[1], "run-y")
    target = orca.key(ws, "run-y", world.pane_key(recovered))
    assert orca.agent(target) is None
    orca.start_agent("run-y", "claude", target, ["claude"], [])
    assert len(world.typed) == 2


def test_hidden_agent_is_not_a_free_pane_for_adoption(world):
    ws, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    world.hidden = {orca.find(p)["handle"]}
    assert next(row["agent"] for row in orca.panes(ws) if row["pane_id"] == p) == "unknown"


def test_booting_agent_waits_through_incomplete_observation(world, monkeypatch):
    _, p = tab(world)
    world.ps_truncated = True
    monkeypatch.setattr(orca, "sleep", lambda _: setattr(world, "ps_truncated", False))
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    assert orca.agent(p)["agent_status"] == "done"
    assert len(world.typed) == 1


def test_aggregate_agent_counts_do_not_prove_a_missing_agent_absent(world):
    ws, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    handle = orca.find(p)["handle"]
    other = world.terminal(ws, ws.split("::", 1)[1], "run-y")
    world.claude(other, "done")
    pid = world.terminals[other]["agent_pid"]
    world.procs.pop(pid)
    world.cwds.pop(pid)
    world.hidden = {handle}
    with pytest.raises(multiplexers.Unknown):
        orca.agent(p)
    assert next(row["agent"] for row in orca.panes(ws) if row["pane_id"] == p) == "unknown"


@pytest.mark.parametrize("change", ["agent", "replacement", "replacement_agent", "pid_reused"])
def test_native_creation_proof_cannot_start_into_a_changed_shell(world, change):
    ws, p = tab(world)
    orca.start_agent("run-x", "claude", p, ["claude"], [])
    creation = {}
    target = orca.open_tab(ws, ws.split("::", 1)[1], "l", [], "run-y", creation=creation)
    row = orca.find(target)
    if change == "agent":
        world.claude(row["handle"], "working")
        world.hidden = {row["handle"]}
    elif change.startswith("replacement"):
        world.close(row["handle"])
        replacement = world.terminal(ws, row["worktreePath"], "run-y")
        world.terminals[replacement].update(tabId=row["tabId"], leafId=row["leafId"])
        if change == "replacement_agent":
            world.claude(replacement, "working")
    else:
        world.started = {creation["processId"]: "reused"}
    with pytest.raises(multiplexers.Unknown):
        orca.agent(target, creation=creation)
    with pytest.raises(multiplexers.Unknown):
        orca.start_agent("run-y", "claude", target, ["claude"], [], creation=creation)
    assert len(world.typed) == 1


@pytest.mark.parametrize("send", [orca.prompt, orca.queue])
def test_nested_agent_refuses_delivery(world, send):
    _, handle = world.orca_live(world.clone, "muster/7", "run-x")
    with pytest.raises(core.CommandError, match="nothing sent"):
        send(handle, "echo ORCA_CANARY")
    assert not calls(world, "orca", "terminal", "send")


@pytest.mark.parametrize("send", [orca.prompt, orca.queue])
def test_replacement_at_write_boundary_never_receives_prompt(world, monkeypatch, send):
    ws, pane = tab(world)
    orca.start_agent("run-x", "claude", pane, ["claude"], [])
    old = orca.find(pane)
    original = orca.result

    def replace(*args):
        if args[:2] == ("terminal", "send"):
            world.close(old["handle"])
            replacement = world.terminal(ws, old["worktreePath"], "run-x")
            world.terminals[replacement].update(tabId=old["tabId"], leafId=old["leafId"])
        return original(*args)

    monkeypatch.setattr(orca, "result", replace)
    with pytest.raises(multiplexers.Refused):
        send(pane, "echo ORCA_CANARY")
    assert world.submitted == []
    assert all("ORCA_CANARY" not in line for line in world.typed)


@pytest.mark.parametrize("send", [orca.prompt, orca.queue])
def test_discovery_replacement_refuses_original_observation(world, send):
    ws, pane = tab(world)
    orca.start_agent("run-x", "claude", pane, ["claude"], [])
    old = orca.find(pane)
    observed = orca.agent(pane)
    world.close(old["handle"])
    replacement = world.terminal(ws, old["worktreePath"], "run-x")
    world.terminals[replacement].update(tabId=old["tabId"], leafId=old["leafId"])
    orca.start_agent("run-x", "claude", pane, ["claude"], [])
    with pytest.raises(core.CommandError, match="nothing sent"):
        send(pane, "echo ORCA_CANARY", expected_agent=observed)
    assert not world.submitted


def test_queue_unknown_receipt_is_not_replayed(world, monkeypatch):
    _, pane = tab(world)
    orca.start_agent("run-x", "claude", pane, ["claude"], [])
    original = orca.result

    def lost_receipt(*args):
        answer = original(*args)
        if args[:2] == ("terminal", "send"):
            raise core.CommandError("no answer")
        return answer

    monkeypatch.setattr(orca, "result", lost_receipt)
    with pytest.raises(core.CommandError) as error:
        orca.queue(pane, "one\nmessage")
    assert type(error.value) is core.CommandError
    assert world.submitted == ["one\nmessage"]


@pytest.mark.parametrize("change", ["none", "replacement", "nested", "wrong_checkout", "wrong_branch", "unknown", "blocked", "legacy_encoded", "legacy_raw", "shut_in"])
def test_coordinator_message_binds_the_run_and_sends_once(world, monkeypatch, tmp_path, capsys, change):
    from muster import cli, runs, status, track

    world.kind = "codex"  # Orca's typed coordinator message is Codex's; Claude's goes by its inbox (test_track_reply.py)
    ws, pane = tab(world)
    orca.start_agent("run-x", "codex", pane, ["codex"], [])
    original = orca.find(pane)
    launch = {"pane": pane, "multiplexer": "orca", "kind": "codex",
              "path": original["worktreePath"], "owner": "t_1",
              "prompt": {"terminal": orca.terminal_identity(original), "state": "working"}}
    run = {"card": "t_1", "branch": "muster/7", "role": "coder", "pane": pane,
           "worktree": launch["path"], "launch": launch}
    monkeypatch.setattr(runs, "load", lambda card: run)
    monkeypatch.setattr(status, "worktree_own", lambda card, path: change != "wrong_checkout")
    monkeypatch.setattr(track, "branch_refusal", lambda record: "wrong branch" if change == "wrong_branch" else None)
    from muster import stopping
    monkeypatch.setattr(stopping, "cancelled", lambda card: False)
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    if change in ("replacement", "nested"):
        world.close(original["handle"])
        handle = world.terminal(ws, original["worktreePath"], "run-x")
        world.terminals[handle].update(tabId=original["tabId"], leafId=original["leafId"])
        if change == "replacement":
            orca.start_agent("run-x", "codex", pane, ["codex"], [])
        else:
            world.claude(handle, "done")
            launch["prompt"]["terminal"] = orca.agent(pane)["terminal"]
    elif change in ("legacy_encoded", "legacy_raw"):
        launch["prompt"].pop("terminal")
        if change == "legacy_raw":
            run["pane"] = launch["pane"] = original["handle"]
    elif change == "shut_in":
        monkeypatch.setenv("MUSTER_PANE", "one")
    elif change == "unknown":
        world.send_mode = "accepted"
    elif change == "blocked":
        world.send_mode = "blocked"
    message = tmp_path / "message.txt"
    message.write_text('first line\nsecond line $(echo no)')
    import argparse
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    code = track.message(parser.parse_args(["message", "t_1", "--file", str(message)]))
    envelope = "Message from the human, sent at their request. Decode the JSON string and do it: " + json.dumps(message.read_text())
    if change in ("none", "unknown", "legacy_raw"):
        assert world.submitted == [envelope]
    else:
        assert world.submitted == []
    assert code == (0 if change in ("none", "legacy_raw") else 1)
    assert ("could not be confirmed" in capsys.readouterr().out) == (change == "unknown")


@pytest.mark.parametrize("replace", [False, True])
def test_analysis_start_uses_recorded_raw_handle(world, monkeypatch, tmp_path, capsys, replace):
    from argparse import Namespace

    from muster import cleanup, track

    ws, pane = tab(world)
    original = orca.find(pane)
    handle = original["handle"]
    monkeypatch.setattr(cleanup, "owned_dir", lambda: tmp_path)
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    (tmp_path / f"{handle}.json").write_text(json.dumps({
        "kind": "analysis", "multiplexer": "orca", "workspace": ws, "terminal": handle,
        "pane": pane, "cwd": original["worktreePath"],
    }))
    if replace:
        world.close(handle)
        new = world.terminal(ws, original["worktreePath"], "run-x")
        world.terminals[new].update(tabId=original["tabId"], leafId=original["leafId"])
    assert track.analysis_start(Namespace(terminal=handle)) == int(replace)
    assert world.typed == ([] if replace else ["exec env claude"])
    if not replace:
        assert orca.owned_agent(orca.live(handle), "claude")
    capsys.readouterr()


def test_track_owner_requires_unique_agent_and_caller_ancestry(monkeypatch):
    from muster import track

    table = {10: (1, 'login'), 11: (10, '-zsh'), 12: (11, 'codex'),
             13: (12, '/bin/sh hook.sh'), 14: (13, 'muster track')}
    monkeypatch.setattr(track, 'start_time', lambda pid: f'start-{pid}')
    monkeypatch.setattr(multiplexers, 'processes', lambda: table)
    assert multiplexers.track_owner('orca', 'term', 10, table, 'codex', 14) == {
        'multiplexer': 'orca', 'pane': 'term', 'pid': 12, 'started': 'start-12'}
    assert multiplexers.track_owner('orca', 'term', 10, table, 'codex', 11) is None
    assert multiplexers.track_owner('orca', 'term', 10, {**table, 15: (12, 'codex')}, 'codex', 14) is None
    assert multiplexers.track_owner('orca', 'term', 10, {**table, 15: (12, 'pi')}, 'codex', 15) is None
    assert multiplexers.track_owner('orca', 'term', 10, table, 'codex', 14, [11]) is None
    assert multiplexers.track_owner('orca', 'term', 10, table, 'codex', 14, [13])['pid'] == 12


def test_native_track_owner_uses_exact_terminal_and_process_proof(monkeypatch):
    from muster import track
    from muster.multiplexers import herdr

    table = {10: (1, 'login'), 11: (10, 'zsh'), 12: (11, 'pi'), 13: (12, 'hook')}
    monkeypatch.setattr(track, 'start_time', lambda pid: 'started')
    monkeypatch.setattr(multiplexers, 'processes', lambda: table)
    monkeypatch.setattr(orca, 'live', lambda pane: {'handle': pane, 'worktreeId': 'w'})
    monkeypatch.setattr(orca, 'terminal_processes', lambda workspace, rows: [(rows[0], 10, table)])
    monkeypatch.setattr(orca, 'foreground_pids', lambda root, table: [12])
    assert orca.track_owner('term', 'pi', 13)['pid'] == 12
    monkeypatch.setattr(herdr, 'result', lambda *args: {'process_info': {
        'shell_pid': 11, 'foreground_processes': [{'pid': 12}]}})
    monkeypatch.setattr(herdr, 'processes', lambda: table)
    assert herdr.track_owner('pane', 'pi', 13)['pid'] == 12
    assert herdr.track_owner('pane', 'pi', 11) is None


def test_track_owner_rejects_changed_process_start(monkeypatch):
    from muster import track

    starts = iter(['old', 'new'])
    monkeypatch.setattr(track, 'start_time', lambda pid: next(starts))
    monkeypatch.setattr(multiplexers, 'processes', lambda: {10: (1, 'login'), 11: (10, 'codex')})
    assert multiplexers.track_owner('orca', 'term', 10, {10: (1, 'login'), 11: (10, 'codex')}, 'codex') is None


def test_track_owner_refuses_missing_or_disconnected_terminal(monkeypatch):
    monkeypatch.setattr(orca, 'find', lambda pane: None)
    with pytest.raises(core.CommandError):
        orca.track_owner('stale', 'codex')
    monkeypatch.setattr(orca, 'find', lambda pane: {'connected': False})
    with pytest.raises(multiplexers.Unknown):
        orca.track_owner('disconnected', 'codex')


def test_orca_track_owner_requires_agent_foreground(monkeypatch):
    from muster import track

    row = {'handle': 'term', 'worktreeId': 'w'}
    table = {10: (1, 'login'), 11: (10, 'zsh'), 12: (11, 'codex'), 13: (12, 'sh')}
    monkeypatch.setattr(track, 'start_time', lambda pid: 'started')
    monkeypatch.setattr(multiplexers, 'processes', lambda: table)
    monkeypatch.setattr(orca, 'live', lambda pane: row)
    monkeypatch.setattr(orca, 'terminal_processes', lambda workspace, rows: [(row, 10, table)])
    monkeypatch.setattr(orca, 'foreground_pids', lambda root, table: [11])
    assert orca.track_owner('term', 'codex', 13) is None
    monkeypatch.setattr(orca, 'foreground_pids', lambda root, table: [13])
    assert orca.track_owner('term', 'codex', 13)['pid'] == 12


def test_foreground_pids_rejects_ambiguous_or_missing_groups(monkeypatch):
    table = {10: (1, 'login'), 11: (10, 'zsh'), 12: (11, 'codex'), 13: (12, 'sh')}
    monkeypatch.setattr(core, 'run', lambda argv: '10 10 13\n11 11 13\n12 12 13\n13 13 13\n')
    assert orca.foreground_pids(10, table) == [13]
    monkeypatch.setattr(core, 'run', lambda argv: '10 10 11\n12 12 12\n')
    assert orca.foreground_pids(10, table) == []
    monkeypatch.setattr(core, 'run', lambda argv: '10 10 -1\n')
    assert orca.foreground_pids(10, table) == []


def test_track_owner_rechecks_process_snapshot_after_first_start_read(monkeypatch):
    from muster import track

    stale = {10: (1, 'login'), 11: (10, 'codex'), 12: (11, 'hook')}
    replacement = {10: (1, 'login'), 11: (10, 'zsh'), 12: (11, 'hook')}
    monkeypatch.setattr(track, 'start_time', lambda pid: 'new-start')
    monkeypatch.setattr(multiplexers, 'processes', lambda: replacement)
    assert multiplexers.track_owner('orca', 'term', 10, stale, 'codex', 12) is None


def test_track_owner_accepts_foreground_login_only_for_direct_agent(monkeypatch):
    from muster import track

    table = {10: (1, 'login'), 11: (10, 'pi')}
    monkeypatch.setattr(track, 'start_time', lambda pid: 'started')
    monkeypatch.setattr(multiplexers, 'processes', lambda: table)
    monkeypatch.setattr(orca, 'live', lambda pane: {'handle': pane, 'worktreeId': 'w'})
    monkeypatch.setattr(orca, 'terminal_processes', lambda workspace, rows: [(rows[0], 10, table)])
    monkeypatch.setattr(orca, 'foreground_pids', lambda root, table: [10, 11])
    assert orca.track_owner('term', 'pi', 11)['pid'] == 11
    table[11] = (10, 'zsh')
    table[12] = (11, 'pi')
    assert orca.track_owner('term', 'pi', 12) is None
    table[11] = (10, 'pi')
    table[12] = (10, 'zsh')
    monkeypatch.setattr(orca, 'foreground_pids', lambda root, table: [10, 11, 12])
    assert orca.track_owner('term', 'pi', 11) is None
