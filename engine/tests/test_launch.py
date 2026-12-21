"""The shared launch (launcher.ensure): two-phase start, a record saved before every side effect, and
recovery that resumes, adopts or refuses without ever sending the brief twice on a guess."""

import copy
import hashlib
import json
import shutil
import signal
import threading
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.agent_inbox as agent_inbox
import muster.codex as codex
import muster.config as config
import muster.core as core
import muster.launcher as launcher
import muster.multiplexers as multiplexers
import muster.multiplexers.herdr as herdr
import muster.progress as progress
import muster.pulls as pulls
import muster.stopping as stopping
from tests.fake_herdr import World, split_start, starts
from tests.fake_inbox import FileAgent, wire

HOOK = ["muster", "hook", "--card", "t_card"]
DESTRUCTIVE = ("reset", "clean", "stash", "checkout", "branch", "worktree remove", "push")


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path)

    def run(argv, env=None, timeout=300):
        out = w.handle(argv)
        if out is None:
            raise AssertionError(argv)
        return out
    monkeypatch.setattr(core, "run", run)
    w.clone = tmp_path / "clone"
    w.clone.mkdir()
    w.dir = tmp_path / "launch"
    w.on_submit = lambda text: launcher.prompt_seen(w.dir, {"prompt": text, "session_id": "s1"})
    w.saved = []
    return w


def new_rec(w, **change):
    rec = launcher.plan("t_card", "o/r", w.clone, "fix/x", "main", "label", "run-x", "opus",
                         w.dir / "settings.json", "run", ["GH_TOKEN="])
    rec.update(change)
    return rec


def ensure(w, rec, brief="Do the thing.\n", known=None):
    def save(r):
        w.saved.append(copy.deepcopy(r))
        w.calls.append({"saved": copy.deepcopy(r)})
    save(rec)  # as both callers do: the record exists before ensure runs
    try:
        return launcher.ensure(rec, save, w.dir, lambda r, g: brief, known, hook=HOOK)
    except Exception:
        save(rec)  # as both callers do on a failure; a crash (KeyboardInterrupt) saves nothing
        raise


def kind_env(rec):
    """The pairs of the record's kind: pi, omp and claude get the inbox folders that the record names."""
    folders = [(rec["inbox"], rec["outbox"])] if rec["kind"] in agent_inbox.KINDS else []
    return core.adapter(rec["kind"]).env(HOOK, *folders)


def last(w):
    """The record as the disk holds it: what a process started after a crash reads back."""
    return copy.deepcopy(w.saved[-1])


def started_argv(w, rec, kind):
    """The argv a launch of kind starts: its adapter's command; for Codex, codex.start's line on its saved socket."""
    args = ("opus", HOOK, rec["settings"])
    if kind != "codex":
        return core.adapter(kind).command(*args, cwd=rec["path"])
    return codex.start(*args, cwd=rec["path"], socket=last(w)["codex"]["socket"],
                       log=str(Path(rec["settings"]).with_suffix(".codex.log")))


def herdr_calls(w, *verb):
    return [c for c in w.calls if isinstance(c, list) and c[1:1 + len(verb)] == list(verb) and c[0] == "herdr"]


def inbox_calls(w, op="start"):
    """The commands the agent's inbox took (tests/fake_inbox.py)."""
    return [c for c in w.calls if isinstance(c, list) and c[:2] == ["inbox", op]]


def saved_before(w, call):
    """The record last saved before this command ran."""
    i = next(i for i, c in enumerate(w.calls) if c is call)
    return next(c["saved"] for c in reversed(w.calls[:i]) if isinstance(c, dict))


# --- the two phases ---------------------------------------------------------------------------


def test_the_launch_runs_no_setup_command_before_the_brief(world):
    """The launcher installs no dependencies: it only makes the checkout, the tab
    and the agent, then sends the brief once."""
    assert ensure(world, new_rec(world)) == "working"
    calls = [c for c in world.calls if isinstance(c, list)]
    assert {c[0] for c in calls} <= {"herdr", "git", "gh", "ps", "inbox"}
    assert {tuple(c[1:3]) for c in calls if c[0] == "herdr"} <= {
        ("worktree", "list"), ("worktree", "create"), ("worktree", "open"), ("api", "layout.apply"), ("pane", "get"),
        ("pane", "list"), ("pane", "process-info"), ("agent", "get"), ("agent", "rename")}
    assert {c[3] for c in calls if c[0] == "git"} <= {"fetch", "rev-parse", "rev-list", "update-ref", "status"}
    [start], [submit] = herdr_calls(world, "api", "layout.apply"), inbox_calls(world)
    assert calls.index(start) < calls.index(submit)


def test_a_launch_record_names_the_configured_multiplexer(world, monkeypatch):
    assert new_rec(world)["multiplexer"] == "herdr"
    monkeypatch.setitem(config.settings, "multiplexer", "orca")
    assert new_rec(world)["multiplexer"] == "orca"


def test_a_record_from_before_multiplexers_launches_on_herdr(world):
    rec = new_rec(world)
    del rec["multiplexer"]
    assert ensure(world, rec) == "working"
    assert {c[0] for c in world.calls if isinstance(c, list)} - {"git", "gh", "ps", "inbox"} == {"herdr"}


def test_start_without_a_task_waits_for_idle_then_submits_the_brief_and_sees_it_working(world):
    rec = new_rec(world)
    assert ensure(world, rec) == "working"
    [start] = starts(world.calls)
    tail = split_start(start)[1][1:]
    assert tail == ["--model", "opus", "--permission-mode", "auto", "--settings", str(world.dir / "settings.json"),
                    "--plugin-dir", str(core.adapter("claude").INBOX)]
    assert not any("bypass" in a or "dangerously" in a for a in start)
    [prompt] = inbox_calls(world)  # the brief, by the inbox of the agent in the tab: never typed
    assert prompt[2:] == [rec["pane"], rec["text"]] and world.commands == [("start", "human", rec["text"])]
    assert json.loads(prompt[3].split("Task brief (JSON): ", 1)[1]) == "Do the thing.\n"
    [apply] = herdr_calls(world, "api", "layout.apply")
    assert world.calls.index(apply) < world.calls.index(prompt)
    assert last(world)["prompt"]["state"] == "working" and last(world)["step"] == "done"
    launched = json.loads((progress.activity("t_card") / "launched").read_text())
    assert launched == {"dir": str(world.dir), "sha256": rec["sha256"]}
    assert launcher.seen_at(world.dir, rec["sha256"])  # the brief's own receipt, which the message shows


def test_every_side_effect_is_preceded_by_a_saved_record_of_it(world):
    ensure(world, new_rec(world))
    assert saved_before(world, herdr_calls(world, "worktree", "create")[0])["step"] == "worktree"
    assert saved_before(world, herdr_calls(world, "api", "layout.apply")[0])["step"] == "agent"
    assert saved_before(world, herdr_calls(world, "agent", "rename")[0])["pane"] == last(world)["pane"]
    before = saved_before(world, inbox_calls(world)[0])
    assert before["step"] == "prompt" and before["prompt"]["state"] == "sending"
    assert before["sha256"] and "version" not in before


def test_a_start_with_no_agent_is_a_readiness_failure(world):
    world.start = "none"
    with pytest.raises(launcher.LaunchFailure, match="Claude did not start") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "start" and world.submitted == []
    assert "did not start" in launcher.trouble("agent", caught.value)


def test_a_dialog_at_startup_is_not_called_did_not_start_and_resumes_after_it_is_answered(world):
    world.start = "blocked"
    with pytest.raises(launcher.LaunchFailure, match="shows a dialog") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "readiness"
    assert "did not start" not in launcher.trouble("agent", caught.value)
    assert "did not become ready" in launcher.trouble("agent", caught.value)
    world.agents[last(world)["pane"]]["agent_status"] = "idle"  # the human answered it in the pane
    assert ensure(world, last(world)) == "working"
    assert len(herdr_calls(world, "api", "layout.apply")) == 1 and len(world.submitted) == 1


# --- the prompt's outcome ---------------------------------------------------------------------


def test_a_prompt_that_opens_a_dialog_is_delivered_and_blocked(world):
    world.prompt = "blocked"
    assert ensure(world, new_rec(world)) == "blocked"


def test_a_stalled_prompt_with_claude_working_is_delivered_not_resent(world):
    world.prompt = "stalled-working"
    assert ensure(world, new_rec(world)) == "working"
    assert len(world.submitted) == 1


def test_a_turn_that_finished_before_herdr_saw_it_work_is_done(world):
    world.prompt, world.on_submit = "stalled-done", None  # completion_seq is the only evidence
    assert ensure(world, new_rec(world)) == "done"


def test_a_timeout_with_the_hook_evidence_is_delivered(world):
    world.prompt = "timeout"
    assert ensure(world, new_rec(world)) == "done"  # the hook saw the exact bytes; Claude is idle again
    assert len(world.submitted) == 1


def test_an_unconfirmed_prompt_is_unknown_never_resent_without_a_person(world):
    world.prompt = "lost"  # no hook, no state change: herdr cannot say whether it arrived
    with pytest.raises(launcher.LaunchFailure, match="could not confirm the brief") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "delivery-unknown"
    assert "did not start" not in launcher.trouble("prompt", caught.value)
    for _ in range(2):
        with pytest.raises(launcher.LaunchFailure, match="may or may not"):
            ensure(world, last(world))
    assert len(world.submitted) == 1
    world.prompt = "working"
    assert ensure(world, {**last(world), "resend": True}) == "working"
    assert len(world.submitted) == 2 and "resend" not in last(world)


def test_a_prompt_refused_by_a_dialog_was_not_sent_and_is_sent_once_it_is_answered(world):
    world.prompt = "agent_blocked"
    with pytest.raises(launcher.LaunchFailure, match="did not take the brief: a dialog is open") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "readiness" and last(world)["prompt"]["state"] == "not-sent"
    world.prompt = "working"
    assert ensure(world, last(world)) == "working" and len(world.submitted) == 1


def test_a_delivered_launch_does_nothing_more(world):
    ensure(world, new_rec(world))
    before = len(world.calls)
    assert ensure(world, last(world)) == "working"
    assert len(world.calls) == before + 1  # only the save-free return: no herdr call at all
    assert len(world.submitted) == 1


# --- crash at every boundary, then a retry from the saved record -----------------------------


BOUNDARIES = [("herdr", "worktree", "create"), ("herdr", "api", "layout.apply"), ("herdr", "agent", "rename"), ("inbox", "start")]


@pytest.mark.parametrize("verb", BOUNDARIES)
@pytest.mark.parametrize("after", [False, True])
def test_a_crash_at_each_boundary_resumes_to_one_worktree_one_agent_one_brief(world, verb, after):
    def at(argv):
        return isinstance(argv, list) and argv[:len(verb)] == list(verb)
    if after:
        world.crash_after = at
    else:
        world.crash = at
    with pytest.raises(KeyboardInterrupt):
        ensure(world, new_rec(world))
    world.crash = None
    if verb == ("inbox", "start") and not after:
        # Killed after the record said "sending": nothing shows whether the brief went out, so a person
        # decides. (Had it gone out, the hook's sha256 or Claude's state would show it.)
        with pytest.raises(launcher.LaunchFailure) as caught:
            ensure(world, last(world))
        assert caught.value.kind == "delivery-unknown" and world.submitted == []
        last(world)["resend"] = True
        world.saved[-1]["resend"] = True
    state = ensure(world, last(world))
    assert state in ("working", "done")
    assert len(herdr_calls(world, "worktree", "create")) == 1
    assert len(world.agents) == 1 and len(herdr_calls(world, "api", "layout.apply")) == 1
    assert len(world.submitted) == 1


def test_a_crash_after_sending_with_no_evidence_waits_for_a_person(world):
    world.on_submit, world.crash_after = None, lambda a: a[:2] == ["inbox", "start"]
    with pytest.raises(KeyboardInterrupt):
        ensure(world, new_rec(world))
    world.agents[last(world)["pane"]]["agent_status"] = "idle"  # and no hook, no completion: no evidence
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(world, last(world))
    assert caught.value.kind == "delivery-unknown" and len(world.submitted) == 1
    seq = last(world)["prompt"]["seq"]
    agent = world.agents[last(world)["pane"]]
    agent["completion_seq"] = seq  # a turn that finished before this send is no evidence of it
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(world, last(world))
    assert caught.value.kind == "delivery-unknown" and len(world.submitted) == 1
    agent["completion_seq"] = seq + 1  # one that finished after it is
    assert ensure(world, last(world)) == "done" and len(world.submitted) == 1


@pytest.mark.parametrize("status, outcome", [("blocked", "blocked"), ("working", "working"), ("idle", "done"),
                                             ("done", "done"), ("unknown", "working")])
def test_a_crash_after_sending_with_the_hooks_evidence_reports_what_claude_is_doing(world, status, outcome):
    world.crash_after = lambda a: a[:2] == ["inbox", "start"]
    with pytest.raises(KeyboardInterrupt):
        ensure(world, new_rec(world))
    world.agents[last(world)["pane"]]["agent_status"] = status  # the hook saw the exact bytes (on_submit)
    assert ensure(world, last(world)) == outcome and len(world.submitted) == 1


def test_a_concurrent_retry_is_refused_not_queued(world):
    def hung(*_):
        raise TimeoutError("the second launch_lock queued instead of being refused")
    before = signal.signal(signal.SIGALRM, hung)
    signal.alarm(10)  # a blocking flock would hang the run, not fail it
    try:
        with launcher.launch_lock(world.dir):
            caught = []  # the same thread takes it again (re-entrant): another thread is the concurrent retry

            def retry():
                try:
                    with launcher.launch_lock(world.dir):
                        pass
                except launcher.LaunchFailure as error:
                    caught.append(error)
            other = threading.Thread(target=retry)
            other.start()
            other.join()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)
    assert [e.kind for e in caught] == ["busy"] and "another launch" in str(caught[0])
    with launcher.launch_lock(world.dir):  # released: the next one runs
        pass


# --- existing checkouts and agents -------------------------------------------------------------


def test_an_owned_clean_worktree_is_reused_not_recreated(world):
    world.worktree(world.clone, "fix/x", owner="t_card")
    assert ensure(world, new_rec(world)) == "working"
    assert herdr_calls(world, "worktree", "create") == []


def test_dirty_files_and_local_commits_of_an_adopted_checkout_are_kept_and_named(world):
    path, git_dir = world.worktree(world.clone, "fix/x", owner="t_old")
    world.dirty[path], world.ahead["fix/x"] = ["notes.md", "src/a.py"], 3
    with pytest.raises(launcher.LaunchFailure, match="belongs to launch t_old") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "refused" and herdr_calls(world, "api", "layout.apply") == []
    assert ensure(world, {**last(world), "adopt": True}) == "working"
    brief = json.loads(world.submitted[0].split("Task brief (JSON): ", 1)[1])
    assert "3 commits not on origin and 2 uncommitted or untracked files" in brief and "never reset" in brief
    assert json.loads((git_dir / launcher.OWNER_FILE).read_text())["previous"]["owner"] == "t_old"
    assert not any(isinstance(c, list) and c[0] == "git" and any(d in " ".join(c) for d in DESTRUCTIVE)
                   for c in world.calls)
    assert not any(isinstance(c, list) and "remove" in c for c in world.calls)


def test_an_unrecorded_checkout_is_refused_unless_the_caller_knows_its_owner(world):
    path, _ = world.worktree(world.clone, "fix/x", path=world.tmp / "elsewhere" / "x")
    with pytest.raises(launcher.LaunchFailure, match="no launcher record"):
        ensure(world, new_rec(world))
    assert herdr_calls(world, "api", "layout.apply") == []
    assert ensure(world, last(world), known=lambda git_dir: "muster card t_old") == "working"
    assert last(world)["path"] == path


def test_a_checkout_with_a_live_agent_is_not_reused(world):
    path, _ = world.worktree(world.clone, "fix/x")
    workspace = world.worktrees[path]["workspace"]
    world.live_agent(f"{workspace}:p9", workspace, "someone", path, "working")
    with pytest.raises(launcher.LaunchFailure, match="live agent in pane"):
        ensure(world, new_rec(world, adopt=True))
    assert world.submitted == []


def test_a_live_agent_of_this_launch_is_adopted_not_restarted(world):
    """A crash after `agent start` returned but before the save: the agent is ours by name and workspace."""
    path, _ = world.worktree(world.clone, "fix/x", owner="t_card")
    workspace = world.worktrees[path]["workspace"]
    world.live_agent(f"{workspace}:p1", workspace, "run-x", path)
    world.readers[str(world.dir / "outbox-0")] = f"{workspace}:p1"  # its tab gave it this launch's inbox
    assert ensure(world, new_rec(world)) == "working"
    assert herdr_calls(world, "api", "layout.apply") == []
    assert len(world.submitted) == 1


def test_a_live_agent_of_another_kind_is_not_adopted(world):
    path, _ = world.worktree(world.clone, "fix/x", owner="t_card")
    workspace = world.worktrees[path]["workspace"]
    world.live_agent(f"{workspace}:p1", workspace, "run-x", path)  # a claude: world.kind
    with pytest.raises(launcher.LaunchFailure, match="runs claude named run-x, not codex named run-x"):
        ensure(world, new_rec(world, kind="codex"))
    assert herdr_calls(world, "api", "layout.apply") == [] and world.submitted == []


@pytest.mark.parametrize("kind", config.KINDS)
def test_each_kind_starts_its_own_command_line_with_its_env_pairs(world, monkeypatch, kind):
    world.kind = kind
    wire(world)
    rec = new_rec(world, kind=kind)
    assert ensure(world, rec) == "working"
    [start] = starts(world.calls)
    assert split_start(start) == (["GH_TOKEN=", *kind_env(rec)], [*started_argv(world, rec, kind),
                                                                  *(["--", rec["text"]] if kind == "codex" else [])])
    assert last(world)["kind"] == kind


def test_codex_takes_its_brief_as_the_start_argument_and_nothing_is_typed(world):
    world.kind = "codex"
    wire(world)
    rec = new_rec(world, kind="codex")
    assert ensure(world, rec) == "working"
    [start] = starts(world.calls)
    _, argv = split_start(start)
    assert argv[-2:] == ["--", rec["text"]]
    assert not herdr_calls(world, "agent", "prompt") and not herdr_calls(world, "pane", "send-text")
    assert last(world)["prompt"]["initial"] is True and last(world)["prompt"]["session"] == "s1"
    again = {**last(world), "prompt": {**last(world)["prompt"], "state": "unknown"}, "resend": True}
    world.exit_agent(again["pane"])
    with pytest.raises(launcher.LaunchFailure, match="then close it and launch again"):  # not --resend: it is refused
        ensure(world, {k: v for k, v in again.items() if k != "resend"})
    with pytest.raises(launcher.LaunchFailure, match="cannot send a brief again") as caught:
        ensure(world, again)
    assert caught.value.kind == "refused" and len(starts(world.calls)) == 1


def test_no_brief_is_typed_to_an_agent_started_without_it(world):
    rec = new_rec(world, kind="codex", pane="w1:p9", text="brief", sha256="x")
    with pytest.raises(launcher.LaunchFailure, match="Close the pane, then launch again") as caught:
        launcher.send_prompt(rec, lambda r: None, world.dir, {"agent_status": "idle"})
    assert caught.value.kind == "refused" and not herdr_calls(world, "agent", "prompt")


def test_a_codex_that_did_not_start_can_be_launched_again(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    world.start = "none"  # the program exits at start: the pane is at the wrapper's login shell
    world.on_submit = None  # and no prompt hook ran
    ended = []
    monkeypatch.setattr(stopping, "end_codex_server", lambda rec: ended.append(rec["codex"]["socket"]))
    monkeypatch.setattr(multiplexers, "processes", lambda: {})
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(world, new_rec(world, kind="codex"))
    assert caught.value.kind == "start"
    assert "prompt" not in last(world) and ended == [last(world)["codex"]["socket"]]


def test_a_codex_that_took_its_brief_and_then_ended_keeps_its_prompt(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    world.start = "none"  # the program ended; its prompt hook wrote a receipt before that (world.on_submit)
    monkeypatch.setattr(stopping, "end_codex_server", lambda rec: pytest.fail("forgot a start whose brief was taken"))
    monkeypatch.setattr(multiplexers, "processes", lambda: {})
    with pytest.raises(launcher.LaunchFailure):
        ensure(world, new_rec(world, kind="codex"))
    assert last(world)["prompt"]["initial"] is True


def test_a_codex_whose_screen_may_run_keeps_its_prompt(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    world.start = "none"
    ended = []
    monkeypatch.setattr(stopping, "end_codex_server", lambda rec: ended.append(rec))
    monkeypatch.setattr(multiplexers, "processes", lambda: {
        5: (1, f"codex -m m --remote unix://{last(world)['codex']['socket']} -- brief")})
    with pytest.raises(launcher.LaunchFailure):
        ensure(world, new_rec(world, kind="codex"))
    assert last(world)["prompt"]["initial"] is True and ended == []


def test_codex_starts_with_its_server_and_binds_it(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    monkeypatch.setattr(launcher, "codex_listener", lambda path: (4242, "s"))
    rec = new_rec(world, kind="codex")
    ensure(world, rec)
    [start] = starts(world.calls)
    _, argv = split_start(start)
    assert argv[:3] == ["/bin/sh", "-c", multiplexers.CODEX_START] and argv[4] == last(world)["codex"]["socket"]
    assert last(world)["codex"] == {"socket": argv[4], "pid": 4242, "started": "s"}


def test_a_codex_server_that_cannot_be_proven_fails_the_launch(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    monkeypatch.setattr(launcher, "codex_listener", lambda path: None)
    with pytest.raises(launcher.LaunchFailure, match="cannot prove the Codex server"):
        ensure(world, new_rec(world, kind="codex"))


def test_a_second_start_of_a_codex_ends_the_first_server_and_forgets_it(monkeypatch, tmp_path):
    ended, tables = [], [{4242: (1, "codex app-server")}, {}]
    monkeypatch.setattr(stopping, "end_codex_server", lambda rec: ended.append(rec["codex"]) or 4242)
    monkeypatch.setattr(multiplexers, "processes", lambda: tables.pop(0))
    first = {"socket": "/tmp/s.sock", "pid": 4242, "started": "s"}
    rec = {"kind": "codex", "model": "m", "settings": str(tmp_path / "settings-1.json"), "path": "/w", "codex": first}
    saved = []
    argv = launcher.agent_argv(rec, lambda r: saved.append(dict(r)), HOOK)
    assert argv[4] == "/tmp/s.sock" and ended == [first]
    assert tables == []  # it waited until the first server was gone: that one removes the link at this path as it ends
    assert saved[-1]["codex"] == {"socket": "/tmp/s.sock"}  # bind_codex then names the new server


def test_a_codex_recovered_while_sending_binds_its_server_before_the_send(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    monkeypatch.setattr(launcher, "codex_listener", lambda path: (4242, "s"))
    rec = new_rec(world, kind="codex")
    ensure(world, rec)
    rec = last(world)
    rec["codex"] = {"socket": rec["codex"]["socket"]}  # a crash after the start, before the bind was saved
    rec["prompt"] = {**rec["prompt"], "state": "sending"}
    rec["step"] = "agent"
    monkeypatch.setattr(launcher, "send_prompt", lambda rec, save, directory, agent: "working")
    ensure(world, rec)
    assert last(world)["codex"] == {"socket": rec["codex"]["socket"], "pid": 4242, "started": "s"}


def test_a_record_names_the_configured_kind_and_one_from_before_kinds_starts_claude(world, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_kind", "pi")
    assert new_rec(world)["kind"] == "pi"
    monkeypatch.setitem(config.settings, "agent_kind", "claude")
    rec = new_rec(world)
    del rec["kind"]
    assert ensure(world, rec) == "working"
    [start] = starts(world.calls)
    assert split_start(start)[1][0].rsplit("/", 1)[-1] == "claude"


def test_is_ours_matches_the_records_kind_name_and_checkout():
    rec = {"kind": "codex", "name": "n", "path": "/w/repo"}
    ok = {"agent": "codex", "name": "n", "foreground_cwd": "/w/repo/sub"}
    assert launcher.is_ours(ok, rec)
    assert launcher.is_ours({"agent": "codex", "name": "n", "cwd": "/w/repo"}, rec)
    assert not launcher.is_ours({**ok, "agent": "claude"}, rec)
    assert launcher.is_ours({**ok, "agent": "claude"}, {"name": "n", "path": "/w/repo"})  # no kind: claude's
    assert not launcher.is_ours({**ok, "name": "other"}, rec)
    assert not launcher.is_ours({**ok, "foreground_cwd": "/w/repo2"}, rec)
    assert not launcher.is_ours({"agent": "codex", "name": "n"}, rec)


def test_an_unknown_kind_fails_at_plan_time(world):
    with pytest.raises(launcher.LaunchFailure, match="not one of claude, codex, pi, omp"):
        launcher.plan("t", "o/r", world.clone, "fix/x", "main", "l", "run-x", "opus", "/s", "run", kind="gemini")


def test_a_busy_live_agent_that_never_got_the_brief_is_not_prompted(world):
    path, _ = world.worktree(world.clone, "fix/x", owner="t_card")
    workspace = world.worktrees[path]["workspace"]
    world.live_agent(f"{workspace}:p1", workspace, "run-x", path, "working")
    with pytest.raises(launcher.LaunchFailure, match="not ready") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "busy" and world.submitted == []
    assert "did not become ready" in launcher.trouble("agent", caught.value)  # busy is not "did not start"


def test_an_agent_name_already_live_elsewhere_is_refused(world):
    world.live_agent("w99:p1", "w99", "run-x", "/somewhere")
    with pytest.raises(launcher.LaunchFailure, match="already runs in pane w99:p1"):
        ensure(world, new_rec(world))
    assert herdr_calls(world, "api", "layout.apply") == [] and world.submitted == []


def test_a_checkout_on_another_branch_at_the_planned_path_is_refused(world):
    world.worktree(world.clone, "fix/y", path=launcher.worktree_path(world.clone, "fix/x"), owner="t_card")
    with pytest.raises(launcher.LaunchFailure, match="is on fix/y, not fix/x") as caught:
        ensure(world, new_rec(world))
    assert caught.value.kind == "refused" and herdr_calls(world, "api", "layout.apply") == []


def test_a_checkout_the_multiplexer_put_elsewhere_is_recorded_and_used(world, monkeypatch):
    elsewhere = str(world.tmp / "elsewhere" / "x")
    real = herdr.create_worktree
    monkeypatch.setattr(herdr, "create_worktree", lambda clone, branch, base, path, label:
                        real(clone, branch, base, elsewhere, label))
    rec = new_rec(world)
    assert ensure(world, rec) == "working"
    assert rec["path"] == rec["planned"] == elsewhere and last(world)["path"] == elsewhere
    assert json.loads(herdr_calls(world, "api", "layout.apply")[0][3])["root"]["cwd"] == elsewhere


def test_a_recorded_pane_in_another_workspace_is_not_reused(world):
    world.start = "blocked"
    with pytest.raises(launcher.LaunchFailure):
        ensure(world, new_rec(world))
    stale = last(world)["pane"]
    world.start = "ready"
    del world.agents[stale]
    world.panes[stale] = "w99"  # herdr handed the id to another workspace
    assert ensure(world, last(world)) == "working"
    assert last(world)["pane"] != stale and len(herdr_calls(world, "api", "layout.apply")) == 2


def test_the_startup_prompt_is_fixed_once_and_a_retry_sends_the_same_bytes(world):
    briefs = iter(["first brief\n", "second brief\n"])
    world.start = "blocked"
    rec = new_rec(world)
    with pytest.raises(launcher.LaunchFailure):
        launcher.ensure(rec, world.saved.append, world.dir, lambda r, g: next(briefs), hook=HOOK)
    first = rec["text"]
    world.agents[rec["pane"]]["agent_status"] = "idle"
    assert launcher.ensure(rec, world.saved.append, world.dir, lambda r, g: next(briefs), hook=HOOK) == "working"
    assert rec["text"] == first and world.submitted == [first] and "first brief" in first


def test_a_left_over_branch_without_commits_is_fast_forwarded_and_reused(world):
    world.branches[(str(world.clone), "fix/x")] = "sha_old"
    assert ensure(world, new_rec(world)) == "working"
    update = next(c for c in world.calls if isinstance(c, list) and "update-ref" in c)
    assert update[3:] == ["update-ref", "refs/heads/fix/x", "sha_main", "sha_old"]  # old value: git refuses a race


def test_a_left_over_branch_with_commits_needs_adopt_and_is_kept(world):
    world.branches[(str(world.clone), "fix/x")] = "sha_work"
    world.ahead["fix/x"] = 2
    with pytest.raises(launcher.LaunchFailure, match="2 commits not on origin/main"):
        ensure(world, new_rec(world))
    assert herdr_calls(world, "worktree", "create") == []
    assert ensure(world, {**last(world), "adopt": True}) == "working"
    assert not any(isinstance(c, list) and "update-ref" in c for c in world.calls)
    assert "2 commits not on origin" in json.loads(world.submitted[0].split("(JSON): ", 1)[1])


def test_a_stray_directory_at_the_planned_path_is_refused_not_deleted(world):
    rec = new_rec(world)
    (world.tmp / "worktrees").mkdir()
    stray = world.tmp / "worktrees" / "clone" / "fix-x"
    stray.mkdir(parents=True)
    (stray / "keep.txt").write_text("mine")
    with pytest.raises(launcher.LaunchFailure, match="is not a worktree"):
        ensure(world, rec)
    assert (stray / "keep.txt").read_text() == "mine"


# --- names and inputs --------------------------------------------------------------------------


def test_agent_names_fit_herdr_and_stay_deterministic_and_distinct():
    long_a = launcher.agent_name("run", "a-very-long-branch-name-that-goes-on-and-on-one")
    long_b = launcher.agent_name("run", "a-very-long-branch-name-that-goes-on-and-on-two")
    dotted = launcher.agent_name("run", "v1.2_Fix.UP")
    for name in (long_a, long_b, dotted, launcher.agent_name("rc", "website-123456")):
        assert launcher.AGENT_NAME.fullmatch(name), name
    assert long_a != long_b and long_a == launcher.agent_name("run", "a-very-long-branch-name-that-goes-on-and-on-one")
    assert launcher.agent_name("muster", "rcai-397") == "muster-rcai-397"


@pytest.mark.parametrize("branch", ["fix/a..b", "fix/x.lock", "fix/ x", "fix/x~1"])
def test_a_branch_git_would_refuse_is_refused_before_any_side_effect(world, branch):
    with pytest.raises(launcher.LaunchFailure, match="not a valid branch name"):
        launcher.plan("t", "o/r", world.clone, branch, "main", "l", "run-x", "opus", "/s", "run")
    assert world.calls == []


@pytest.mark.parametrize("base", ["-x", "a b", "a..b"])
def test_a_base_git_would_refuse_is_refused_before_any_side_effect(world, base):
    with pytest.raises(launcher.LaunchFailure, match="not a valid base branch"):
        launcher.plan("t", "o/r", world.clone, "fix/x", base, "l", "run-x", "opus", "/s", "run")


@pytest.mark.parametrize("missing", ["role-coder", "launch-envelope"])
def test_a_missing_prompt_file_fails_the_launch_before_any_agent_starts(world, monkeypatch, tmp_path, missing):
    prompts = tmp_path / "prompts"
    shutil.copytree(config.PROMPTS, prompts)
    (prompts / f"{missing}.md").unlink()
    monkeypatch.setattr(config, "PROMPTS", prompts)
    run = {"card": "t_card", "repo": "o/r", "branch": "fix/x", "base": "main"}
    rec = new_rec(world)
    save = world.saved.append
    with pytest.raises(FileNotFoundError):
        launcher.ensure(rec, save, world.dir, lambda r, g: adhoc.role_footer(run, {"prompt": "role-coder"}), hook=HOOK)
    assert not herdr_calls(world, "api", "layout.apply") and not herdr_calls(world, "agent", "prompt")


def test_pull_requests_name_the_open_and_merged_ones_not_a_closed_one(monkeypatch):
    asked = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: asked.append((repo, branch, env)) or [
        {"url": "u1", "state": "OPEN"}, {"url": "u2", "state": "MERGED"}, {"url": "u3", "state": "CLOSED"}])
    assert launcher.pull_requests("o/r", "fix/x") == ["u1", "u2"]
    assert asked == [("o/r", "fix/x", None)]


def test_close_tab_removes_the_pane_and_a_second_close_runs_no_command(world):
    path, _ = world.worktree(world.clone, "fix/x")
    pane = herdr.make(world.worktrees[path]["workspace"], path, "l", "run-x", ["/bin/zsh", "-l"])
    herdr.close_tab(pane)
    assert herdr.pane(pane) is None
    world.calls.clear()
    herdr.close_tab(pane)
    assert not herdr_calls(world, "pane", "close")


def test_a_prompt_hc_wrapped_is_evidence_of_the_text_inside(world):
    launcher.prompt_seen(world.dir, {"prompt": '<hc from="t48">Approve: the human approved Proposal v1 abc.</hc>',
                                     "session_id": "s"})
    assert launcher.seen(world.dir, hashlib.sha256(b"Approve: the human approved Proposal v1 abc.").hexdigest())


def test_the_worktrees_folder_is_resolved_once(tmp_path, monkeypatch):
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    monkeypatch.setitem(config.settings, "worktrees", str(tmp_path / "link"))
    assert core.worktrees_dir() == real.resolve()


def test_the_activity_folder_exists_before_the_brief_is_sent(world, monkeypatch):
    """A turn can end before send_prompt returns; its stop marker is dropped if the folder is not there yet."""
    real, seen = launcher.send_prompt, {}

    def send(rec, save, directory, agent):
        seen["dir"] = progress.activity(rec["owner"]).is_dir()
        progress.hooked(rec["owner"], "stop", {})
        seen["stop"] = (progress.activity(rec["owner"]) / "stop").exists()
        return real(rec, save, directory, agent)
    monkeypatch.setattr(launcher, "send_prompt", send)
    ensure(world, new_rec(world))
    assert seen == {"dir": True, "stop": True}


def test_stop_identity_is_saved_before_the_first_prompt(world, monkeypatch):
    from muster import stopping, track
    from muster.multiplexers import herdr

    monkeypatch.setattr(track, "start_time", lambda pid: f"start-{pid}")
    monkeypatch.setattr(herdr, "foreground_processes", lambda pane: [{"pid": 42, "argv": ["claude"]}])
    rec = new_rec(world)
    assert ensure(world, rec) == "working"
    [prompt] = inbox_calls(world)
    proof = saved_before(world, prompt)["identity"]
    assert proof == {"multiplexer": "herdr", "pane": rec["pane"], "pid": 42, "started": "start-42"}
    assert stopping.same_session(rec, proof) is True
    monkeypatch.setattr(track, "start_time", lambda pid: "reused")
    assert stopping.same_session(rec, proof) is False


def test_herdr_wrapped_role_recovery_refuses_replaced_process(world, monkeypatch):
    from muster import stopping

    rec = new_rec(world, kind="pi", tools=["Bash"], path="/checkout", pane="p1",
                  identity={"multiplexer": "herdr", "pane": "p1", "pid": 12, "started": "old"})
    agent = {"agent": "pi", "name": rec["name"], "cwd": rec["path"], "agent_status": "idle"}
    monkeypatch.setattr(herdr, "agent", lambda *_: agent)
    monkeypatch.setattr(stopping, "same_session", lambda *_: False)
    with pytest.raises(launcher.LaunchFailure, match="ownership"):
        launcher.take_agent(rec, lambda _: None, HOOK, [])
    assert not herdr_calls(world, "agent", "prompt") and not herdr_calls(world, "api", "layout.apply")


def test_herdr_wrapped_session_proves_same_child_and_exact_command(world, monkeypatch, tmp_path):
    from muster import pi, stopping, track

    rec = new_rec(world, kind="pi", tools=["Bash"], model="provider/model", path=str(tmp_path), pane="p1")
    argv = ["srt", "--settings", "/tmp/role.srt.json", "--", "pi", "--model", "provider/model"]
    agent = {"agent": "pi", "name": rec["name"], "cwd": rec["path"]}
    group = [{"pid": 12, "argv0": "pi", "cwd": str(tmp_path)}, {"pid": 10, "argv0": "node", "cwd": str(tmp_path)}]
    table = {10: (1, "node " + " ".join(argv)), 12: (10, "pi --model provider/model")}
    monkeypatch.setattr(pi, "command", lambda *_: argv)
    monkeypatch.setattr(herdr, "pane", lambda _: {})
    monkeypatch.setattr(herdr, "agent", lambda _: agent)
    monkeypatch.setattr(herdr, "result", lambda *_: {"process_info": {"shell_pid": 10, "foreground_processes": group}})
    monkeypatch.setattr(herdr, "processes", lambda: table)
    monkeypatch.setattr(track, "start_time", lambda pid: f"start-{pid}")
    proof = stopping.session_identity(rec)
    assert proof == {"multiplexer": "herdr", "pane": "p1", "pid": 12, "started": "start-12"}
    assert stopping.same_session(rec, proof) is True
    table[10] = (1, "node srt --settings /tmp/replacement.srt.json -- pi")
    assert stopping.same_session(rec, proof) is None
    table[10] = (1, "node " + " ".join(argv))
    monkeypatch.setattr(track, "start_time", lambda _: "replacement")
    assert stopping.same_session(rec, proof) is False
    monkeypatch.setattr(herdr, "pane", lambda _: None)
    assert stopping.same_session(rec, proof) is False


@pytest.mark.parametrize("replaced", [False, True])
def test_wrapped_omp_stalled_prompt_only_recovers_original_receipt(world, monkeypatch, replaced):
    from muster import stopping

    rec = new_rec(world, kind="omp", tools=["Bash"], path="/checkout", pane="p1",
                  text="brief", sha256=hashlib.sha256(b"brief").hexdigest(),
                  identity={"multiplexer": "herdr", "pane": "p1", "pid": 12, "started": "old"})
    agent = {"agent": "omp", "name": rec["name"], "cwd": rec["path"], "agent_status": "idle", "pane_id": "p1"}
    sent = []
    monkeypatch.setattr(herdr, "agent", lambda _: agent)
    monkeypatch.setattr(stopping, "same_session", lambda *_: not (replaced and sent))
    rec.update(adhoc.role_inbox("omp", rec["settings"]))

    def send(*_, text, **__):
        sent.append(text)
        launcher.prompt_seen(world.dir, {"prompt": text, "session_id": "s1"})
        return "uncertain", "no answer"

    monkeypatch.setattr(agent_inbox, "ready", lambda *_, **__: {"pid": 12})
    monkeypatch.setattr(agent_inbox, "send", send)
    if replaced:
        with pytest.raises(launcher.LaunchFailure):
            launcher.send_prompt(rec, lambda _: None, world.dir, agent)
        with pytest.raises(launcher.LaunchFailure):
            launcher.send_prompt(rec, lambda _: None, world.dir, agent)
    else:
        assert launcher.send_prompt(rec, lambda _: None, world.dir, agent) == "done"
    assert sent == ["brief"]



def test_wrapped_prompt_by_the_inbox_cannot_settle_replacement(world, monkeypatch):
    from muster import stopping

    rec = new_rec(world, kind="pi", tools=["Bash"], path="/checkout", pane="p1",
                  text="brief", sha256=hashlib.sha256(b"brief").hexdigest(),
                  identity={"multiplexer": "herdr", "pane": "p1", "pid": 12, "started": "old"})
    agent = {"agent": "pi", "name": rec["name"], "cwd": rec["path"], "agent_status": "idle", "pane_id": "p1"}
    sent = []
    monkeypatch.setattr(herdr, "agent", lambda _: agent)
    monkeypatch.setattr(stopping, "same_session", lambda *_: not sent)
    rec.update(adhoc.role_inbox("pi", rec["settings"]))

    def send(in_dir, out_dir, op, *, origin, text):
        sent.append((in_dir, out_dir, op, origin, text))
        return "ok", {"ok": True}

    monkeypatch.setattr(agent_inbox, "ready", lambda *_, **__: {"pid": 12})
    monkeypatch.setattr(agent_inbox, "send", send)
    with pytest.raises(launcher.LaunchFailure, match="confirm"):
        launcher.send_prompt(rec, lambda _: None, world.dir, agent)
    assert sent == [(rec["inbox"], rec["outbox"], "start", "human", "brief")]
    assert rec["prompt"]["state"] == "unknown"


def test_wrapped_launch_record_saves_shell_before_start_and_recovers_after_crash(world, monkeypatch):
    from muster import pi, stopping

    rec = new_rec(world, kind="pi", tools=["Bash"], path="/checkout", pane="p1", workspace="w1")
    shell = {"multiplexer": "herdr", "pane": "p1", "pid": 10, "started": "root"}
    child = {"multiplexer": "herdr", "pane": "p1", "pid": 12, "started": "child"}
    agent = {"agent": "pi", "name": None, "cwd": rec["path"], "agent_status": "idle", "pane_id": "p1"}
    saved = []
    attempts = []
    monkeypatch.setattr(pi, "command", lambda *_, **__: ["srt"])
    monkeypatch.setattr(herdr, "agent", lambda target: agent if attempts and target == "p1" else None)
    monkeypatch.setattr(stopping, "session_identity", lambda _: child)

    def start(name, _kind, _pane, _argv, _env, clean, **options):
        attempts.append(options["shell"])
        if len(attempts) == 1:
            options["save_shell"](shell)
            assert saved[-1]["role_shell"] == shell
            raise KeyboardInterrupt
        assert options["shell"] == shell
        agent["name"] = name
        return child

    monkeypatch.setattr(herdr, "start_agent", start)
    def save(record):
        saved.append(copy.deepcopy(record))

    with pytest.raises(KeyboardInterrupt):
        launcher.take_agent(rec, save, HOOK, [])
    recovered = copy.deepcopy(saved[-1])
    assert launcher.take_agent(recovered, save, HOOK, []) == agent
    assert recovered["identity"] == child and attempts == [None, shell]


def test_wrapped_prompt_cannot_deliver_to_replacement_with_different_native_name(world, monkeypatch):
    from muster import stopping

    rec = new_rec(world, kind="pi", tools=["Bash"], path="/checkout", pane="p1",
                  text="brief", sha256=hashlib.sha256(b"brief").hexdigest(),
                  identity={"multiplexer": "herdr", "pane": "p1", "pid": 12, "started": "old"})
    agent = {"agent": "pi", "name": rec["name"], "cwd": rec["path"], "agent_status": "idle", "pane_id": "p1"}
    rec.update(adhoc.role_inbox("pi", rec["settings"]))
    monkeypatch.setattr(herdr, "agent", lambda _: agent)
    monkeypatch.setattr(stopping, "same_session", lambda *_: True)

    def ready(*_, **__):
        agent["name"] = None  # native Herdr releases the former name on replacement
        return {"pid": 12}

    monkeypatch.setattr(agent_inbox, "ready", ready)
    monkeypatch.setattr(agent_inbox, "send", lambda *_, **__: pytest.fail("sent to a replacement"))
    with pytest.raises(launcher.LaunchFailure, match="ownership changed"):
        launcher.send_prompt(rec, lambda _: None, world.dir, agent)
    assert rec["prompt"]["state"] == "not-sent"


# --- the brief of a pi or omp agent, by its inbox ---------------------------------------------


@pytest.fixture
def untyped(world, monkeypatch):
    """A world whose multiplexer types no prompt. start(answer) puts an agent at the launch's inbox."""
    agents = []
    world.kind = "pi"
    monkeypatch.setattr(herdr, "prompt", lambda *_, **__: pytest.fail("the brief was typed"))
    monkeypatch.setattr(launcher, "INBOX_WAIT", 1)
    real = agent_inbox.send
    monkeypatch.setattr(agent_inbox, "send", lambda *a, **kw: real(*a, **{**kw, "wait": 0.3}))

    def start(answer, seen=None):
        agents.append(FileAgent(world.dir, seen, answer, world.kind))
        return agents[-1]
    yield start
    for agent in agents:
        agent.close()


@pytest.mark.parametrize("kind", agent_inbox.KINDS)
def test_an_agent_with_an_inbox_gets_its_brief_as_one_start_command_of_the_human(world, untyped, kind):
    world.kind = kind
    agent = untyped({"ok": True}, world.on_submit)
    rec = new_rec(world, kind=kind)
    assert ensure(world, rec) == "done"  # the receipt shows the turn, and the fake agent is idle again
    assert agent.commands == [{"op": "start", "origin": "human", "text": rec["text"]}]
    saved = [c["saved"] for c in world.calls if isinstance(c, dict)]
    assert "sending" in [(s["prompt"] or {}).get("state") for s in saved]
    assert (rec["inbox"], rec["outbox"]) == tuple(map(str, agent.dirs))
    assert ensure(world, last(world)) == "done" and len(agent.commands) == 1


def test_an_agent_that_opens_no_inbox_gets_nothing_and_a_recover_keeps_the_folders(world, untyped):
    rec = new_rec(world, kind="pi")
    with pytest.raises(launcher.LaunchFailure, match="opened no inbox") as caught:
        ensure(world, rec)
    folders = rec["inbox"], rec["outbox"]
    assert caught.value.kind == "readiness" and rec["prompt"]["state"] == "not-sent"
    assert list((world.dir / "inbox-0").iterdir()) == []
    agent = untyped({"ok": True}, world.on_submit)
    again = last(world)
    assert ensure(world, again) == "done" and len(agent.commands) == 1
    assert (again["inbox"], again["outbox"]) == folders


def test_an_unanswered_brief_is_delivery_unknown_and_only_resend_sends_it_again(world, untyped):
    agent = untyped(None)
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(world, new_rec(world, kind="pi"))
    assert caught.value.kind == "delivery-unknown" and last(world)["prompt"]["state"] == "unknown"
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(world, last(world))
    assert caught.value.kind == "delivery-unknown" and len(agent.commands) == 1
    agent.close()
    agent = untyped({"ok": True}, world.on_submit)
    assert ensure(world, {**last(world), "resend": True}) == "done"
    assert [c["op"] for c in agent.commands] == ["start"]


def test_a_refused_brief_is_not_sent_and_says_why(world, untyped):
    untyped({"ok": False, "refused": "a turn runs"})
    with pytest.raises(launcher.LaunchFailure, match="a turn runs") as caught:
        ensure(world, new_rec(world, kind="pi"))
    assert caught.value.kind == "readiness" and last(world)["prompt"]["state"] == "not-sent"


def test_a_brief_too_long_for_the_inbox_is_not_sent(world, untyped):
    agent = untyped({"ok": True})
    with pytest.raises(launcher.LaunchFailure, match="65536") as caught:
        ensure(world, new_rec(world, kind="pi"), brief="x" * agent_inbox.MAX_TEXT)
    assert caught.value.kind == "readiness" and agent.commands == []


def test_stop_ends_the_wait_for_an_inbox(world, untyped, monkeypatch):
    from muster import stopping

    monkeypatch.setattr(launcher, "INBOX_WAIT", 120)
    looks = []
    monkeypatch.setattr(agent_inbox, "ready", lambda *_, **__: looks.append(1))
    monkeypatch.setattr(stopping, "cancelled", lambda _: len(looks) >= 2)
    rec = new_rec(world, kind="pi")
    with pytest.raises(stopping.Cancelled):
        ensure(world, rec)
    assert len(looks) == 2
    assert (rec.get("prompt") or {}).get("state") not in ("sending", "unknown")  # nothing was sent, and recover must know it


def test_an_agent_started_before_the_inbox_is_told_so_at_once(world, untyped, monkeypatch):
    agent = untyped({"ok": True})
    rec = new_rec(world, kind="pi", step="agent", pane="p_1")
    running = {"agent": "pi"}
    monkeypatch.setattr(launcher.multiplexers, "of", lambda rec: type("Mux", (), {"agent": staticmethod(lambda pane: running)}))
    assert launcher.plain_inbox(rec, lambda _: None, True) == [] and not rec.get("inbox")
    with pytest.raises(launcher.multiplexers.Refused, match="started without an inbox"):
        launcher.wait_for_inbox(rec, "pi")
    assert agent.commands == []
    running = None  # it is gone: the agent that recover starts gets an inbox
    assert launcher.plain_inbox(rec, lambda _: None, True) and rec["inbox"]


@pytest.mark.parametrize("multiplexer", [name for name in launcher.multiplexers.NAMES if name != "relay"])
def test_a_plain_claude_gets_its_inbox_on_every_multiplexer_and_the_record_holds_it(world, multiplexer):
    rec = new_rec(world, kind="claude", multiplexer=multiplexer)
    [folders] = launcher.plain_inbox(rec, lambda _: None)
    assert folders == (rec["inbox"], rec["outbox"]) == (str(world.dir / "inbox-0"), str(world.dir / "outbox-0"))
    assert core.adapter("claude").env(HOOK, folders) == [f"MUSTER_INBOX={folders[0]}", f"MUSTER_OUTBOX={folders[1]}"]


def test_a_claude_role_gets_both_folders_outside_its_cache(world):
    settings = world.dir / "settings-3.json"
    folders = adhoc.role_inbox("claude", settings)
    assert folders == {"inbox": str(world.dir / "inbox-3"), "outbox": str(world.dir / "outbox-3")}
    assert all(Path(p).is_dir() for p in folders.values())
    assert core.adapter("claude").role_env(world.dir / "cache", settings) == [
        f"MUSTER_INBOX={folders['inbox']}", f"MUSTER_OUTBOX={folders['outbox']}"]


def test_a_claude_launch_from_before_the_inbox_gets_folders_only_for_a_new_agent(world, monkeypatch):
    rec = new_rec(world, kind="claude", step="agent", pane="p_1")
    running = {"agent": "claude"}
    monkeypatch.setattr(launcher.multiplexers, "of", lambda rec: type("Mux", (), {"agent": staticmethod(lambda pane: running)}))
    assert launcher.plain_inbox(rec, lambda _: None, True) == [] and not rec.get("inbox")
    running = None
    assert launcher.plain_inbox(rec, lambda _: None, True) == [(rec["inbox"], rec["outbox"])]


def test_on_tmux_the_start_argument_carries_the_brief_and_no_command_is_written(world, untyped, monkeypatch):
    agent = untyped({"ok": True})
    rec = new_rec(world, kind="pi", multiplexer="tmux", pane="tmux:1", prompt={"state": "sending", "initial": True})
    [folders] = launcher.plain_inbox(rec, lambda _: None)
    assert folders == tuple(map(str, agent.dirs))  # later messages use it
    monkeypatch.setattr(launcher, "wait_for_receipt", lambda *_, **__: "working")
    assert launcher.send_prompt(rec, lambda _: None, world.dir, {}) == "working"
    assert agent.commands == [] and list(agent.dirs[0].iterdir()) == []
