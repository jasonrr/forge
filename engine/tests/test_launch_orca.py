import shlex

import pytest

import muster.config as config
import muster.core as core
import muster.launcher as launcher
import muster.multiplexers.orca as orca
from tests.fake_inbox import wire
from tests.fake_orca import OrcaWorld
from tests.test_launch import HOOK, ensure, kind_env, last, new_rec


@pytest.fixture
def w(tmp_path, monkeypatch):
    """test_launch's world fixture on OrcaWorld, with multiplexer orca."""
    world = OrcaWorld(tmp_path)

    def run(argv, env=None, timeout=300):
        out = world.handle(argv)
        if out is None:
            raise AssertionError(argv)
        return out
    monkeypatch.setattr(core, "run", run)
    monkeypatch.setattr(orca, "sleep", lambda s: None)
    world.receipt_clock = 0.0
    monkeypatch.setattr(launcher, "receipt_clock", lambda: world.receipt_clock)
    monkeypatch.setattr(launcher, "receipt_sleep", lambda s: setattr(world, "receipt_clock", world.receipt_clock + s))
    monkeypatch.setitem(config.settings, "multiplexer", "orca")
    world.clone = tmp_path / "clone"
    world.clone.mkdir()
    world.dir = tmp_path / "launch"
    world.dir.mkdir()
    world.on_submit = lambda text: launcher.prompt_seen(world.dir, {"prompt": text, "session_id": "s1"})
    world.saved = []
    return world


def calls(w, *verb):
    return [c for c in w.calls if isinstance(c, list) and c[:len(verb)] == list(verb)]


@pytest.mark.parametrize("kind", config.KINDS)
def test_each_kind_is_typed_after_its_exported_env(w, monkeypatch, kind):
    w.kind = kind
    wire(w)
    rec = new_rec(w, kind=kind)
    assert ensure(w, rec) == "working"
    adapter = core.adapter(kind)
    exported, line = w.typed[0].split("; ", 1)
    assert shlex.split(exported) == ["export", "GH_TOKEN=", *kind_env(rec)]
    assert shlex.split(line) == ["exec", "env", *adapter.command("opus", HOOK, rec["settings"], cwd=rec["path"])]


def test_a_fresh_orca_launch_types_claude_then_delivers_the_brief(w):
    rec = new_rec(w)
    assert ensure(w, rec) == "working"
    assert rec["multiplexer"] == "orca"
    assert rec["pane"].startswith("orca:")
    assert rec["workspace"] == f"{w.repos[str(w.clone)]}::{rec['path']}"
    assert "--permission-mode auto --settings" in w.typed[0]
    assert w.submitted == [rec["text"]]


def test_a_launch_on_a_headless_orca_serve_runs_on_the_tab_title(w):
    w.headless = True
    rec = new_rec(w)
    assert ensure(w, rec) == "working"
    assert w.submitted == [rec["text"]]
    assert not calls(w, "orca", "terminal", "set-pane-title")
    assert orca.agent(rec["name"], workspace=rec["workspace"])["pane_id"] == rec["pane"]


def test_a_crash_after_tab_create_on_a_headless_orca_reuses_the_terminal(w):
    w.headless = True
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "create"]
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w))
    ensure(w, last(w))
    assert len(calls(w, "orca", "terminal", "create")) == 1
    assert len(w.submitted) == 1


def test_an_existing_branch_with_commits_launches_on_gits_checkout_with_adopt(w):
    w.branches[(str(w.clone), "fix/x")] = "sha_x"
    w.ahead["fix/x"] = 2
    rec = new_rec(w, adopt=True)
    ensure(w, rec)
    assert not calls(w, "orca", "worktree", "create")
    assert [c for c in calls(w, "git") if c[3:5] == ["worktree", "add"]]
    assert w.submitted == [rec["text"]]


def test_an_untrusted_checkout_stops_as_readiness(w):
    w.agent_start = "waiting"
    with pytest.raises(launcher.LaunchFailure) as e:
        ensure(w, new_rec(w))
    assert e.value.kind == "readiness"
    assert w.submitted == []


def test_plain_pi_recovers_after_project_trust_on_the_original_terminal(w, monkeypatch):
    w.kind = "pi"
    wire(w)
    w.agent_start = "waiting"
    with pytest.raises(launcher.LaunchFailure) as error:
        ensure(w, new_rec(w, kind="pi"))
    saved = last(w)
    assert error.value.kind == "readiness"
    assert saved["prompt"] is None and not w.submitted
    w.orca_agents[saved["terminal"]["handle"]]["state"] = "done"
    assert ensure(w, last(w)) == "working"
    assert ensure(w, last(w)) == "working"
    assert len(w.typed) == 1 and w.submitted == [saved["text"]]
    assert w.commands == [("start", "human", saved["text"])]
    assert last(w)["terminal"] == saved["terminal"]


def test_a_blocked_prompt_is_not_sent(w):
    w.send_mode = "blocked"
    rec = new_rec(w)
    with pytest.raises(launcher.LaunchFailure) as e:
        ensure(w, rec)
    assert e.value.kind == "readiness"
    assert rec["prompt"]["state"] == "not-sent"
    assert w.submitted == []


def test_an_unproven_prompt_is_resolved_by_the_hook_evidence(w):
    w.send_mode = "accepted"
    rec = new_rec(w)
    assert ensure(w, rec) in ("working", "done")
    assert w.submitted == [rec["text"]]


def test_a_restart_during_launch_waits_then_resumes_on_the_same_terminal(w):
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" not in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w))
    w.restart()
    with pytest.raises(core.CommandError, match="detached"):
        ensure(w, last(w))
    assert len(w.typed) == 1
    w.adopt()
    ensure(w, last(w))
    assert len(w.submitted) == 1
    assert len(w.typed) == 1
    made = calls(w, "orca", "terminal", "create")
    assert len(made) == 1 and made[0][made[0].index("--title") + 1] == "run-x"


def test_a_crash_after_worktree_create_recovers_it(w):
    w.crash_after = lambda argv: argv[:3] == ["orca", "worktree", "create"]
    rec = new_rec(w)
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    again = last(w)
    assert (again["path"], again["step"], again["workspace"]) == (again["planned"], "worktree", None)
    ensure(w, again)
    assert again["workspace"] == f"{w.repos[str(w.clone)]}::{again['path']}"
    assert w.submitted == [again["text"]]
    assert len(calls(w, "orca", "worktree", "create")) == 1


def test_a_crash_after_the_checkout_recovers_it_visible_to_orca(w):
    w.branches[(str(w.clone), "fix/x")] = "sha_x"
    w.ahead["fix/x"] = 2
    w.crash_after = lambda argv: argv[:1] == ["git"] and argv[3:5] == ["worktree", "add"]
    rec = new_rec(w, adopt=True)
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    assert not w.visible
    w.crash_after = None
    ensure(w, last(w))
    assert w.visible == {w.repos[str(w.clone)]}
    assert w.submitted == [last(w)["text"]]


def test_orca_runtime_without_process_incarnation_requires_manual_stop(w, monkeypatch):
    from muster import stopping
    from muster.multiplexers import orca

    rec = new_rec(w)
    assert ensure(w, rec) == "working"
    assert rec["identity"] is None
    # Resuming the same conversation in the recorded pane cannot establish its process incarnation.
    assert stopping.same_session(rec, None) is None
    with pytest.raises(RuntimeError, match="original session identity cannot be confirmed"):
        stopping.close_session(rec)
    monkeypatch.setattr(orca, "terminals", lambda *_: [])
    assert stopping.same_session(rec, None) is False


def test_take_pane_recovers_only_in_its_checkout(w):
    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    other = str(w.clone / "other")
    w.worktree(w.clone, "other", other)
    handle = w.terminal(w.wid(other), other, rec["name"])
    w.claude(handle, "done")
    launcher.take_pane(rec, lambda r: None, [])
    assert orca.find(rec["pane"])["worktreeId"] == rec["workspace"]


def test_take_pane_does_not_reuse_a_disconnected_terminal(w):
    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    old = w.terminal(rec["workspace"], rec["path"], rec["name"])
    w.terminals[old]["connected"] = False
    launcher.take_pane(rec, lambda r: None, [])
    assert orca.find(rec["pane"])["handle"] != old


def test_launch_ignores_same_title_agent_in_another_checkout(w):
    rec = new_rec(w)
    orca.repo_id(w.clone)
    other = str(w.clone / "other")
    w.worktree(w.clone, "other", other)
    handle = w.terminal(w.wid(other), other, rec["name"])
    w.claude(handle, "done")
    assert ensure(w, rec) == "working"


def test_saved_pane_does_not_adopt_replacement_by_title(w):
    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    old = rec["pane"]
    w.close(orca.find(old)["handle"])
    replacement = w.terminal(rec["workspace"], rec["path"], rec["name"])
    w.claude(replacement, "done")
    with pytest.raises(launcher.LaunchFailure, match="gone"):
        launcher.take_pane(rec, lambda r: None, [])
    assert rec["pane"] == old


@pytest.mark.parametrize("recorded_at", ["launch", "sessions", "orchestrator"])
def test_repo_reregistration_keeps_saved_pane(w, recorded_at):
    from muster import runs

    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    old = rec["pane"]
    run = {"card": rec["owner"], "clone": rec["clone"], "branch": rec["branch"]}
    if recorded_at == "launch":
        run["launch"] = rec
    else:
        run["pipeline_state"] = {recorded_at: [rec] if recorded_at == "sessions" else rec}
    core.save_json(runs.run_dir(rec["owner"]) / "run.json", run)
    handle = orca.find(old)["handle"]
    w.claude(handle, 'done')
    w.repos[str(w.clone)] = 'new-repo'
    for row in w.terminals.values():
        row['worktreeId'] = w.wid(rec['path'])
    assert orca.find(old)['handle'] == handle
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    assert orca.find(rec['pane'])['handle'] == handle
    assert rec['workspace'] == w.wid(rec['path'])


@pytest.mark.parametrize("change", ["owner", "branch", "ambiguous"])
def test_repo_reregistration_refuses_unproven_checkout(w, change):
    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    old = rec["pane"]
    if change == "owner":
        git_dir, _ = launcher.owner_of(rec["path"])
        (git_dir / launcher.OWNER_FILE).unlink()
        rec["adopt"] = True
    elif change == "branch":
        w.worktrees[rec["path"]]["branch"] = "different"
    else:
        w.repos[str(w.clone) + "/."] = "ambiguous"
    w.repos[str(w.clone)] = "new-repo"
    for row in w.terminals.values():
        row["worktreeId"] = w.wid(rec["path"])
    with pytest.raises(launcher.LaunchFailure, match="checkout identity changed|different"):
        launcher.take_worktree(rec, lambda r: None, None)
    assert rec["pane"] == old


def test_reconcile_proves_checkout_after_repo_reregistration(w, monkeypatch):
    from muster import adhoc, decisions, runs, states, stopping

    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    w.claude(orca.find(rec["pane"])["handle"], "working")
    w.repos[str(w.clone)] = "new-repo"
    for row in w.terminals.values():
        row["worktreeId"] = w.wid(rec["path"])
    run = {"card": rec["owner"], "launched": True, "launch": rec, "clone": rec["clone"],
           "branch": rec["branch"], "workspace": rec["workspace"], "pane": rec["pane"]}
    core.save_json(runs.run_dir(rec["owner"]) / "run.json", run)
    monkeypatch.setattr(stopping, "pending", lambda _: False)
    monkeypatch.setattr(runs, "owned", lambda _: False)
    monkeypatch.setattr(decisions, "wait", lambda _: False)
    monkeypatch.setattr(states, "standing", lambda _: "active")
    events = []
    monkeypatch.setattr(runs, "enqueue", lambda *args: events.append(args))
    adhoc.reconcile(run)
    assert events == []
    w.worktrees[rec["path"]]["branch"] = "different"
    with pytest.raises(core.CommandError, match="checkout identity.*cannot be confirmed"):
        adhoc.reconcile(run)
    assert events == []


@pytest.mark.parametrize("change", ["branch", "owner", "record"])
def test_targeted_reregistration_refuses_unproven_checkout(w, change):
    from muster import runs

    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    old = rec["pane"]
    w.claude(orca.find(old)["handle"], "done")
    if change != "record":
        core.save_json(runs.run_dir(rec["owner"]) / "run.json",
                       {"card": rec["owner"], "clone": rec["clone"], "branch": rec["branch"], "launch": rec})
    w.repos[str(w.clone)] = "new-repo"
    for row in w.terminals.values():
        row["worktreeId"] = w.wid(rec["path"])
    if change == "branch":
        w.worktrees[rec["path"]]["branch"] = "different"
    elif change == "owner":
        git_dir, _ = launcher.owner_of(rec["path"])
        (git_dir / launcher.OWNER_FILE).unlink()
    for action in (lambda: orca.find(old), lambda: orca.agent(old), lambda: orca.close_argv({"pane": old}),
                   lambda: orca.prompt(old, "do not send")):
        with pytest.raises(core.CommandError, match="checkout identity.*cannot be confirmed"):
            action()
    assert not w.submitted
    assert not calls(w, "orca", "terminal", "close")


def test_reconcile_hidden_agent_waits_then_real_exit_ends_session(w, monkeypatch):
    from muster import adhoc, decisions, runs, states, stopping

    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    handle = orca.find(rec["pane"])["handle"]
    w.claude(handle, "working")
    run = {"card": rec["owner"], "launched": True, "launch": rec, "clone": rec["clone"],
           "branch": rec["branch"], "workspace": rec["workspace"], "pane": rec["pane"]}
    monkeypatch.setattr(stopping, "pending", lambda _: False)
    monkeypatch.setattr(runs, "owned", lambda _: False)
    monkeypatch.setattr(decisions, "wait", lambda _: False)
    monkeypatch.setattr(states, "standing", lambda _: "active")
    events = []
    monkeypatch.setattr(runs, "enqueue", lambda *args: events.append(args))
    w.hidden = {handle}
    for _ in range(3):
        adhoc.reconcile(run)
    w.hidden.clear()
    adhoc.reconcile(run)
    assert not events
    w.close(handle)
    adhoc.reconcile(run)
    assert events == [(rec["owner"], "session-end", "the pane's agent is gone")]


def test_a_second_new_role_shell_can_launch_beside_a_live_agent(w):
    first, second = new_rec(w), new_rec(w, name="run-y")
    assert ensure(w, first) == "working"
    assert ensure(w, second) == "working"
    assert first["workspace"] == second["workspace"]
    assert first["pane"] != second["pane"]
    assert len(w.typed) == 2


def test_unsafe_terminal_launch_refusal_is_not_sent(w, monkeypatch):
    w.kind = "codex"  # the guarded typed send of Codex: Claude takes its brief by its inbox
    rec = new_rec(w, kind="codex")
    original = orca.owned_agent
    checks = iter([True, True, False])
    monkeypatch.setattr(orca, "owned_agent", lambda *args: original(*args) and next(checks, False))
    with pytest.raises(launcher.LaunchFailure, match="cannot prove agent ownership"):
        ensure(w, rec)
    assert rec["prompt"]["state"] == "not-sent"
    assert w.submitted == []


def test_start_timeout_does_not_adopt_unowned_agent(w, monkeypatch):
    rec = new_rec(w)
    original = orca.start_agent

    def timeout(*args, **kwargs):
        original(*args, **kwargs)
        monkeypatch.setattr(orca, "owned_agent", lambda *_: False)
        raise core.CommandError("startup timed out")

    monkeypatch.setattr(orca, "start_agent", timeout)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    with pytest.raises(launcher.LaunchFailure, match="ownership"):
        launcher.take_agent(rec, lambda r: None, HOOK, [])
    assert not w.submitted


def test_saved_encoded_pane_refuses_replacement_before_first_send(w):
    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    row = orca.find(rec["pane"])
    w.close(row["handle"])
    new = w.terminal(rec["workspace"], rec["path"], rec["name"])
    w.terminals[new].update(tabId=row["tabId"], leafId=row["leafId"])
    with pytest.raises(launcher.LaunchFailure, match="terminal.*changed"):
        ensure(w, rec)
    assert not w.typed and not w.submitted


@pytest.mark.parametrize("target", ["original", "replacement", "legacy", "legacy-raw"])
def test_role_prompt_requires_original_incarnation(w, target):
    from muster import decisions, runs

    w.kind = "codex"  # a typed prompt: Codex's (Claude's goes by its inbox)
    rec = new_rec(w, kind="codex")
    ensure(w, rec)
    w.orca_agents[orca.find(rec["pane"])["handle"]]["state"] = "done"
    if target.startswith("legacy"):
        rec["prompt"].pop("terminal")
        if target == "legacy-raw":
            rec["pane"] = orca.find(rec["pane"])["handle"]
    elif target == "replacement":
        row = orca.find(rec["pane"])
        w.close(row["handle"])
        new = w.terminal(rec["workspace"], rec["path"], rec["name"])
        w.terminals[new].update(tabId=row["tabId"], leafId=row["leafId"])
        orca.start_agent(rec["name"], "codex", rec["pane"], ["codex"], [])
    run = {"card": rec["owner"], "repo": rec["repo"], "branch": rec["branch"], "base": rec["base"],
           "title": rec["name"], "launch": rec}
    core.save_json(runs.run_dir(rec["owner"]) / "run.json", run)
    w.submitted.clear()
    w.on_submit = lambda text: launcher.prompt_seen(runs.run_dir(rec["owner"]), {"prompt": text, "session_id": "s2"})
    why = decisions.type_prompt("question", decisions.run_of(rec["owner"]), "do not send")
    if target in ("original", "legacy-raw"):
        assert why is None
        assert w.submitted == ["do not send"]
    else:
        assert why.startswith("Not sent:")
        assert not w.submitted


def test_created_terminal_refuses_replacement_before_record(w, monkeypatch):
    rec = new_rec(w)
    original = orca.open_tab

    def replace(*args, **kwargs):
        pane = original(*args, **kwargs)
        row = orca.find(pane)
        w.close(row["handle"])
        new = w.terminal(row["worktreeId"], row["worktreePath"], rec["name"])
        w.terminals[new].update(tabId=row["tabId"], leafId=row["leafId"])
        return pane

    monkeypatch.setattr(orca, "open_tab", replace)
    with pytest.raises(launcher.LaunchFailure, match="terminal.*changed"):
        ensure(w, rec)
    monkeypatch.setattr(orca, "open_tab", original)
    with pytest.raises(launcher.LaunchFailure, match="terminal.*changed"):
        ensure(w, last(w))
    assert not w.typed and not w.submitted


def test_recovery_refuses_replacement_at_agent_launch_boundary(w, monkeypatch):
    rec = new_rec(w)
    launcher.take_worktree(rec, lambda r: None, None)
    launcher.take_pane(rec, lambda r: None, [])
    original = orca.start_agent

    def replace(name, kind, pane, *args, **kwargs):
        row = orca.find(pane)
        w.close(row["handle"])
        new = w.terminal(row["worktreeId"], row["worktreePath"], rec["name"])
        w.terminals[new].update(tabId=row["tabId"], leafId=row["leafId"])
        return original(name, kind, pane, *args, **kwargs)

    monkeypatch.setattr(orca, "start_agent", replace)
    with pytest.raises((core.CommandError, launcher.LaunchFailure), match="terminal.*changed"):
        ensure(w, rec)
    assert not w.typed and not w.submitted


def test_codex_ensure_recovers_accepted_prompt_without_another_turn(w):
    w.kind = "codex"
    w.send_mode = "accepted"
    rec = new_rec(w, kind="codex")
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    saved = last(w)
    assert saved["prompt"]["state"] == "sending"
    assert ensure(w, saved) in ("working", "done")
    assert ensure(w, last(w)) in ("working", "done")
    assert saved["terminal"] == rec["terminal"]
    assert saved["text"] == rec["text"]
    assert w.submitted == [rec["text"]]
    assert len(w.typed) == 1


@pytest.mark.parametrize("native_elapsed", [0, 29])
def test_codex_receipt_after_first_empty_read(w, monkeypatch, native_elapsed):
    w.kind = "codex"
    w.send_mode = "accepted"
    submitted = w.on_submit
    w.on_submit = None
    original = launcher.first_prompt_session
    native = orca.guarded_send

    def slow_send(*args, **kwargs):
        proof = native(*args, **kwargs)
        w.receipt_clock += native_elapsed
        return proof

    monkeypatch.setattr(orca, "guarded_send", slow_send)

    def late_receipt(directory, launch, **kwargs):
        session = original(directory, launch, **kwargs)
        if not session:
            submitted(launch["text"])
        return session

    monkeypatch.setattr(launcher, "first_prompt_session", late_receipt)
    assert ensure(w, new_rec(w, kind="codex")) == "done"
    assert ensure(w, last(w)) == "done"
    assert w.submitted == [last(w)["text"]]
    assert w.receipt_clock == native_elapsed + 0.25


@pytest.mark.parametrize("native_elapsed", [0, 29, 30, 35])
def test_codex_receipt_wait_has_only_original_budget(w, monkeypatch, native_elapsed):
    w.kind = "codex"
    w.send_mode = "accepted"
    w.on_submit = None
    original = orca.guarded_send

    def slow_send(*args, **kwargs):
        result = original(*args, **kwargs)
        w.receipt_clock += native_elapsed
        w.orca_agents[orca.find(args[0])["handle"]]["state"] = "working"
        return result

    monkeypatch.setattr(orca, "guarded_send", slow_send)
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(w, new_rec(w, kind="codex"))
    assert caught.value.kind == "delivery-unknown"
    elapsed = w.receipt_clock
    assert native_elapsed <= elapsed <= max(30, native_elapsed)
    if native_elapsed == 0:
        assert elapsed == 30
    saved = last(w)
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(w, saved)
    assert caught.value.kind == "delivery-unknown"
    assert w.receipt_clock == elapsed
    launcher.prompt_seen(w.dir, {"prompt": saved["text"], "session_id": "s1"})
    assert ensure(w, last(w)) == "working"
    assert w.submitted == [saved["text"]]


@pytest.mark.parametrize("change", [
    "ambiguous", "ended", "replacement", "dialog", "ownership",
    "conflicting-known", "conflicting-known-then-match", "conflicting-unknown-then-match",
])
def test_codex_receipt_wait_stops_on_invalid_evidence(w, monkeypatch, change):
    w.kind = "codex"
    w.send_mode = "accepted"
    w.on_submit = None
    original = launcher.first_prompt_session

    def invalid_after_empty(directory, launch, **kwargs):
        session = original(directory, launch, **kwargs)
        if session is False:
            handle = orca.find(launch["pane"])["handle"]
            if change.startswith("conflicting"):
                if change.startswith("conflicting-known"):
                    launch["prompt"]["session"] = "s1"
                launcher.prompt_seen(directory, {"prompt": "different prompt", "session_id": "s1"})
                if change.endswith("then-match"):
                    launcher.prompt_seen(directory, {"prompt": launch["text"], "session_id": "s1"})
                return session
            launcher.prompt_seen(directory, {"prompt": launch["text"], "session_id": "s1"})
            if change == "ambiguous":
                launcher.prompt_seen(directory, {"prompt": launch["text"], "session_id": "s2"})
            elif change == "ended":
                launcher.session_ended(directory, {"session_id": "s1"})
            elif change == "replacement":
                w.terminals[handle]["incarnationId"] = "changed"
            elif change == "dialog":
                w.orca_agents[handle]["state"] = "waiting"
            elif change == "ownership":
                monkeypatch.setattr(orca, "owned_agent", lambda *_args: False)
        return session

    monkeypatch.setattr(launcher, "first_prompt_session", invalid_after_empty)
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(w, new_rec(w, kind="codex"))
    assert caught.value.kind == "delivery-unknown"
    assert w.receipt_clock == 0.25
    assert w.submitted == [last(w)["text"]]


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("history, accepted", [
    ([(1, "other"), (2, "startup")], False),
    ([(2, "startup"), (1, "other")], False),
    ([(1, "startup"), (1, "other")], False),
    ([(1, "startup"), (2, "other")], True),
    ([(2, "other"), (3, "startup"), (1, "startup")], True),
])
def test_codex_first_prompt_by_event_time(w, interrupted, history, accepted):
    w.kind = "codex"
    w.send_mode = "accepted"
    rec = new_rec(w, kind="codex")

    def submit(text):
        for offset, kind in history:
            prompt = text if kind == "startup" else "later operator input"
            launcher.prompt_seen(w.dir, {"prompt": prompt, "session_id": "s1"}, at=rec["prompt"]["at"] + offset)
        if interrupted:
            raise KeyboardInterrupt

    w.on_submit = submit
    if interrupted:
        with pytest.raises(KeyboardInterrupt):
            ensure(w, rec)
        rec = last(w)
        assert rec["prompt"]["state"] == "sending"
    for _ in range(2):
        if accepted:
            assert ensure(w, rec) == "done"
            assert last(w)["prompt"]["session"] == "s1"
        else:
            with pytest.raises(launcher.LaunchFailure) as caught:
                ensure(w, rec)
            assert caught.value.kind == "delivery-unknown"
        rec = last(w)
    assert w.submitted == [rec["text"]]


@pytest.mark.parametrize("session", ["s1", "replacement"])
def test_operator_probe_submits_once_before_recovery(w, session):
    import time

    from tests.test_orca_live import operator_before_recovery

    w.kind = "codex"
    w.send_mode = "accepted"
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w, kind="codex"))
    saved = last(w)
    w.crash_after = None

    def followup(text):
        at = time.time()
        launcher.prompt_seen(w.dir, {"prompt": text, "session_id": session}, at=at)
        launcher.append_receipt(w.dir, {"event": "stop"}, {"session_id": session}, at + 1)

    w.on_submit = followup
    if session == "s1":
        assert operator_before_recovery(w.dir, saved) == session
        assert ensure(w, saved) == ensure(w, last(w)) == "done"
    else:
        with pytest.raises(AssertionError, match="original session"):
            operator_before_recovery(w.dir, saved)
    assert w.submitted == [saved["text"], "Reply only with OK. Do not use tools."]


def test_codex_ensure_recovers_operator_submitted_buffered_prompt(w):
    w.kind = "codex"
    w.send_mode = "accepted"
    w.on_submit = None
    rec = new_rec(w, kind="codex")
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(w, rec)
    assert caught.value.kind == "delivery-unknown"
    saved = last(w)
    assert saved["prompt"]["state"] == "unknown"
    assert w.submitted == [rec["text"]]

    # The operator submits the text already in Codex's input box.
    launcher.prompt_seen(w.dir, {"prompt": saved["text"], "session_id": "operator-submitted"})
    assert ensure(w, saved) == "done"
    assert ensure(w, last(w)) == "done"
    assert w.submitted == [rec["text"]]
    assert len(w.typed) == 1


def test_codex_new_launch_sends_only_the_private_file_reference(w):
    w.kind = "codex"
    rec = new_rec(w, kind="codex")
    assert ensure(w, rec, "private challenge") == "working"
    path = launcher.startup_path(w.dir, rec)
    assert path.read_text() == launcher.startup_prompt("private challenge")
    assert rec["startup_file"] == str(path)
    launcher.verify_startup(path, rec["startup_sha256"])
    assert w.submitted == [launcher.startup_reference(path)]
    assert rec["text"] == w.submitted[0]


@pytest.mark.parametrize("receipt", ["missing", "wrong", "ambiguous", "ended"])
def test_codex_file_recovery_requires_unique_live_receipt(w, receipt):
    w.kind = "codex"
    w.send_mode = "accepted"
    w.on_submit = None
    rec = new_rec(w, kind="codex")
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    saved = last(w)
    w.orca_agents[orca.find(saved["pane"])["handle"]]["state"] = "working"
    if receipt != "missing":
        launcher.prompt_seen(w.dir, {"prompt": "wrong" if receipt == "wrong" else saved["text"], "session_id": "s1"})
    if receipt == "ambiguous":
        launcher.prompt_seen(w.dir, {"prompt": saved["text"], "session_id": "s2"})
    if receipt == "ended":
        launcher.session_ended(w.dir, {"session_id": "s1"})
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(w, saved)
    assert caught.value.kind == "delivery-unknown"
    assert w.submitted == [rec["text"]]


def test_codex_recovery_refuses_missing_frozen_file(w):
    w.kind = "codex"
    rec = new_rec(w, kind="codex")
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    launcher.startup_path(w.dir, rec).unlink()
    with pytest.raises(launcher.LaunchFailure, match="startup file"):
        ensure(w, last(w))
    assert w.submitted == [rec["text"]]


@pytest.mark.parametrize("change", ["path", "digest", "reference", "link"])
def test_codex_refuses_changed_frozen_evidence_before_prepare(w, monkeypatch, change):
    w.kind = "codex"
    rec = new_rec(w, kind="codex")
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, rec)
    saved = last(w)
    path = launcher.startup_path(w.dir, saved)
    if change == "path":
        saved["startup_file"] += "-other"
    elif change == "digest":
        saved["startup_sha256"] = "wrong"
    elif change == "reference":
        saved["text"] += " wrong"
    else:
        path.unlink()
        path.symlink_to(w.dir / "adjacent.md")
    with pytest.raises(launcher.LaunchFailure, match="startup"):
        launcher.ensure(saved, lambda rec: None, w.dir, lambda *_: pytest.fail("prepare ran"), hook=HOOK)
    assert w.submitted == [rec["text"]]


def test_legacy_codex_frozen_inline_prompt_is_preserved(w):
    import hashlib

    w.kind = "codex"
    text = launcher.startup_prompt("Legacy text")
    rec = new_rec(w, kind="codex", text=text, sha256=hashlib.sha256(text.encode()).hexdigest())
    assert ensure(w, rec) == "working"
    assert not rec.get("startup_file")
    assert w.submitted == [text]


@pytest.mark.parametrize("changed", [False, True])
def test_codex_reuses_only_identical_file_after_publication_crash(w, monkeypatch, changed):
    w.kind = "codex"
    original = launcher.publish_startup

    def crash(path, envelope):
        original(path, envelope)
        raise KeyboardInterrupt

    monkeypatch.setattr(launcher, "publish_startup", crash)
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w, kind="codex"))
    saved = last(w)
    assert saved["startup_file"] and not saved.get("text")
    monkeypatch.setattr(launcher, "publish_startup", original)
    if changed:
        with pytest.raises(launcher.LaunchFailure, match="startup file"):
            ensure(w, saved, "changed task")
        assert not w.submitted
    else:
        assert ensure(w, saved) == "working"
        assert w.submitted == [saved["text"]]


@pytest.mark.parametrize("drained", [True, False])
def test_codex_file_recovery_requires_complete_event_drain(w, monkeypatch, drained):
    from muster import events

    w.kind = "codex"
    w.send_mode = "accepted"
    w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--wait-submit" in argv
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w, kind="codex"))
    saved = last(w)

    def drain(directory):
        if drained:
            launcher.session_ended(directory, {"session_id": "s1"})
        return drained

    monkeypatch.setattr(events, "drain", drain)
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(w, saved)
    assert caught.value.kind == "delivery-unknown"
    assert w.submitted == [saved["text"]]
