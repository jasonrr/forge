"""runs: an ad-hoc run's hooks become verified, saved events; a turn end is not success."""

import argparse
import contextlib
import fcntl
import hashlib
import io
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.claude as claude
import muster.config as config
import muster.core as core
import muster.events as events
import muster.intake as intake
import muster.launcher as launcher
import muster.multiplexers as multiplexers
import muster.progress as progress
import muster.publish as publish
import muster.pulls as pulls
import muster.runs as runs
import muster.sandbox as sandbox
import muster.sendback as sendback
import muster.states as states
import muster.status as status
import muster.track as track
from muster import carries
from tests import steps, stored
from tests.fake_herdr import World, split_start, starts

CARD = "t_run1"
RUN = {"card": CARD, "repo": "o/r", "clone": "/clone", "branch": "fix/x", "base": "main", "title": "T",
       "workspace": "w_1", "worktree": "/wt", "pane": "w_1:p2", "launched": True,
       "role": "coder", "verify": "pytest -q", "tree_git_dir": "/clone/.git/worktrees/wt", "git_dir": "/clone/.git",
       "git_pointer": ""}
PR = {"url": "https://github.com/o/r/pull/7", "state": "OPEN", "headRefOid": "abc", "baseRefName": "main",
      "isDraft": False}


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """git, gh and herdr as the run sees them; the run ids come from its runs.new_id (made)."""
    state = {"calls": [], "head": "abc", "dirty": "", "prs": [], "gh_fail": 0, "agent": "working", "agent_seq": 1,
             "made": []}

    def new_id():  # runs.new_id: t_wait<N>
        card = f"t_wait{len(state['made']) + 1}"
        state["made"].append(card)
        return card
    monkeypatch.setattr(runs, "new_id", new_id)

    def fake_run(argv, env=None, timeout=300):
        if argv[:1] == ["ps"]:  # a process's start time: the real one
            return subprocess.run(argv, capture_output=True, text=True).stdout
        state["calls"].append(argv)
        if argv[:1] == ["git"]:
            if argv[-2:] == ["rev-parse", "HEAD"]:
                return state["head"] + "\n"
            if argv[3:] == ["rev-parse", "--absolute-git-dir"]:  # status.worktree_own: a git dir with no owner mark
                return str(tmp_path / "no-git-dir") + "\n"
            if "status" in argv:
                assert "--untracked-files=no" in argv, argv
                return state["dirty"]
            if argv[-3:-1] == ["ls-remote", "origin"]:  # no push from another checkout
                return f"{state['head']}\t{argv[-1]}\n"
            raise AssertionError(argv)
        if argv[:2] == ["gh", "api"] and argv[3:] == ["-q", ".permissions.push"]:
            return "true\n"
        if argv[:3] == ["gh", "pr", "list"]:
            assert argv[argv.index("--head") + 1] in ("fix/x", "fix/not-live-ccccccc")
            assert argv[argv.index("--state") + 1] == "all"
            assert "state" in argv[argv.index("--json") + 1].split(","), argv
            if state["gh_fail"]:
                state["gh_fail"] -= 1
                raise core.CommandError("gh pr list: exit 1\nHTTP 502")
            return json.dumps(state["prs"])
        if argv[:3] == ["herdr", "agent", "get"]:
            if state["agent"] is None:
                raise core.CommandError('herdr agent get: exit 1\n{"error":{"code":"agent_not_found"}}')
            if state["agent"] == "herdr-down":
                raise core.CommandError("herdr agent get: exit 1\nsocket not found")
            return json.dumps({"result": {"agent": {"agent": "claude", "agent_status": state["agent"],
                                                    "state_change_seq": state["agent_seq"]}}})
        raise AssertionError(argv)  # git, gh and herdr only
    monkeypatch.setattr(core, "run", fake_run)
    return state


@pytest.fixture
def run1(machine, monkeypatch):
    """A launched coder run. Its verify command passes; what muster stages and publishes is not run (tests/test_publish.py)."""
    for name in ("stage", "exclude_untracked", "publish"):
        monkeypatch.setattr(publish, name, lambda run: None)
    monkeypatch.setattr(sandbox, "run", lambda *args: "")
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "state": {"name": "working", "since": time.time(), "count": 0, "next": None}, "carried": True})
    return runs.run_dir(CARD)


def fire(monkeypatch, event, raw=None, card=CARD, **payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(raw if raw is not None else json.dumps(payload)))
    return adhoc.hook(argparse.Namespace(card=card, event=event, url=None))


def told(monkeypatch, event, raw=None, card=CARD, **payload):
    """A hook of the pane, then the flush's delivery of what it saved."""
    assert fire(monkeypatch, event, raw, card, **payload) == 0
    runs.drain(card)


def recover(card, resend=False, adopt=False):
    return adhoc.recover(card, resend, adopt)


def files(run_dir, box):
    return sorted(p.name for p in (run_dir / box).glob("*.json"))


def test_blocked_an_ask_opens_one_wait(machine, run1, monkeypatch, capsys):
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert stored.waits(CARD) == ["open"]
    assert decisions.wait(CARD)["detail"] == "Claude needs your permission"
    assert files(run1, "outbox") == []
    assert capsys.readouterr().out == ""


def test_a_turn_end_without_a_pull_request_is_not_success_and_pages_no_one(machine, run1, monkeypatch):
    """A turn also ends while background work runs (issue #15): only the flush's idle page follows."""
    told(monkeypatch, "stop", last_assistant_message="I think I am done.")
    assert states.stored(CARD)["name"] == "working" and states.blocked(CARD) is None
    assert stored.waits(CARD) == [] and files(run1, "outbox") == []


@pytest.mark.parametrize("change", [
    {"head": "def"}, {"dirty": " M a.py\n"}, {"prs": [PR | {"isDraft": True}]},
    {"prs": [PR | {"baseRefName": "dev"}]}, {"prs": [PR, PR | {"url": "https://github.com/o/r/pull/8"}]},
    {"prs": [PR | {"state": "CLOSED"}]},
], ids=["unpushed", "dirty", "draft", "wrong-base", "two-prs", "closed-unmerged"])
def test_each_unfinished_pr_shape_is_not_success(machine, run1, monkeypatch, change):
    machine.update({"prs": [PR]} | change)
    told(monkeypatch, "stop")
    assert states.stored(CARD)["name"] == "working" and states.blocked(CARD) is None


def test_a_verified_pr_finishes_the_run_and_closes_its_wait(machine, run1, monkeypatch):
    told(monkeypatch, "notification", message="Claude needs your permission")
    stored.put(CARD, "working")
    machine["prs"] = [PR]
    told(monkeypatch, "stop")
    assert states.stored(CARD)["name"] == "finished" and states.blocked(CARD) is None
    assert stored.waits(CARD) == ["done"]


@pytest.mark.parametrize("state", ["OPEN", "MERGED"])
def test_a_pr_finishes_the_run_and_writes_no_card(machine, run1, state):
    machine["prs"] = [PR | {"state": state}]
    adhoc.complete(runs.load(CARD), machine["prs"][0])
    assert states.stored(CARD)["name"] == "finished" and states.blocked(CARD) is None


def test_duplicate_delivery_completes_once(machine, run1, monkeypatch):
    machine["prs"] = [PR]
    told(monkeypatch, "stop")
    told(monkeypatch, "stop")
    told(monkeypatch, "session-end", reason="logout")
    runs.drain(CARD)
    assert states.stored(CARD)["name"] == "finished" and states.stored(CARD)["count"] == 1  # one move
    assert states.blocked(CARD) is None
    assert files(run1, "outbox") == []


def test_a_kill_after_the_move_before_the_entry_goes_redelivers_without_a_second_move(machine, run1, monkeypatch):
    machine["prs"] = [PR]
    real, killed = adhoc.deliver, []

    def deliver(run, entry):
        real(run, entry)
        if not killed:
            killed.append(entry)
            raise KeyboardInterrupt  # the process dies between the move and the end of its outbox entry
    monkeypatch.setattr(adhoc, "deliver", deliver)
    runs.enqueue(CARD, "stop", "")
    with pytest.raises(KeyboardInterrupt):
        runs.drain(CARD)
    assert states.stored(CARD)["name"] == "finished" and len(files(run1, "outbox")) == 1
    runs.drain(CARD)
    assert states.stored(CARD)["name"] == "finished" and states.stored(CARD)["count"] == 1
    assert files(run1, "outbox") == []


def test_unknown_fails_closed_and_is_retried(machine, run1, monkeypatch):
    machine.update(prs=[PR], gh_fail=1)
    told(monkeypatch, "stop")
    assert states.stored(CARD)["name"] == "working"
    [saved] = (run1 / "outbox").glob("*.json")
    assert "HTTP 502" in json.loads(saved.read_text())["error"]
    runs.drain(CARD)
    assert states.stored(CARD)["name"] == "finished"


def test_crash_restart_a_saved_event_survives_a_wait_that_cannot_be_written(machine, run1, monkeypatch):
    stored.break_waits(monkeypatch, 1)
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert len(files(run1, "outbox")) == 1 and stored.waits(CARD) == []
    runs.drain(CARD)  # a fresh process: everything it needs is on disk
    assert stored.waits(CARD) == ["open"] and files(run1, "outbox") == []


def test_a_prompt_with_nothing_open_writes_nothing(machine, run1, monkeypatch):
    assert fire(monkeypatch, "prompt") == 0
    assert machine["calls"] == [] and not (run1 / "outbox").exists()


def test_a_prompt_closes_the_open_wait_silently(machine, run1, monkeypatch):
    told(monkeypatch, "notification", message="Claude needs your permission")
    told(monkeypatch, "prompt")
    assert stored.waits(CARD) == ["done"]


def test_session_end_without_a_pr_blocks_the_run_once_and_clear_does_nothing(machine, run1, monkeypatch):
    fire(monkeypatch, "session-end", reason="clear")
    assert machine["calls"] == []
    told(monkeypatch, "notification", message="Claude needs your permission")
    told(monkeypatch, "session-end", reason="logout")
    told(monkeypatch, "session-end", reason="logout")
    assert states.blocked(CARD) == {"kind": "needs_input", "text": "The agent's session ended without a finished pull request: there is no open pull request yet."}
    assert states.stored(CARD)["count"] == 1 and stored.waits(CARD) == ["done"]


def test_the_hook_never_raises_or_prints(machine, run1, monkeypatch, capsys):
    assert fire(monkeypatch, "stop", raw="not json") == 0
    assert fire(monkeypatch, "stop", raw="[1]", card="t_nope") == 0
    monkeypatch.setattr(events, "enqueue", lambda *args: 1 / 0)
    assert fire(monkeypatch, "notification") == 0
    assert capsys.readouterr().out == ""
    log = runs.log_path().read_text()
    assert "t_nope hook stop: no run t_nope" in log and "division by zero" in log


def test_a_held_lock_leaves_the_event_for_the_flush(machine, run1, monkeypatch):
    with open(run1 / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert fire(monkeypatch, "notification", message="m") == 0
    assert len(files(run1, "outbox")) == 1 and stored.waits(CARD) == []
    runs.flush()
    assert stored.waits(CARD) == ["open"] and files(run1, "outbox") == []


def test_a_prompt_behind_an_undelivered_wait_is_delivered_after_it(machine, run1, monkeypatch):
    stored.break_waits(monkeypatch, 2)
    told(monkeypatch, "notification", message="Claude needs your permission")
    told(monkeypatch, "prompt")  # the wait fails again: the prompt waits behind it, not run first
    assert len(files(run1, "outbox")) == 2 and stored.waits(CARD) == []
    runs.drain(CARD)
    assert stored.waits(CARD) == ["done"]
    assert files(run1, "outbox") == []


# flush: the backstop for a hook that never ran, and the page for an agent that stopped unfinished


def test_missed_callback_an_idle_pane_with_a_finished_pr_completes_on_flush(machine, run1):
    machine.update(agent="idle", prs=[PR])
    runs.flush()
    assert states.stored(CARD)["name"] == "finished"
    assert json.loads((run1 / "run.json").read_text())["closed"] is True
    machine["calls"].clear()
    runs.flush()
    assert machine["calls"] == []  # a closed run costs nothing


def test_an_idle_pane_without_a_pr_pages_once_after_ten_minutes(machine, run1, monkeypatch):
    machine["agent"] = "idle"
    runs.flush()
    runs.flush()
    assert states.stored(CARD)["name"] == "working" and decisions.wait(CARD) is None
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["open"]
    assert decisions.wait(CARD)["detail"] == ("The agent has been idle for 10 minutes and is not finished: "
                                              "there is no open pull request yet.")
    told(monkeypatch, "prompt", prompt="ok")  # the human closed the page; the agent is still idle: it is not paged again
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["done"]


def test_an_agent_that_moves_restarts_the_idle_clock(machine, run1):
    machine["agent"] = "idle"
    runs.flush()
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    machine["agent_seq"] = 2  # it worked and went idle again between flushes
    runs.flush()
    assert stored.waits(CARD) == [] and json.loads(idle.read_text())["seq"] == 2
    machine["agent"] = "working"
    runs.flush()
    assert not idle.exists()


def test_an_old_pull_request_of_a_reused_branch_name_does_not_hold_the_idle_page(machine, run1):
    """Only a pull request that closed this run's own page holds the next one (issue #504: a branch name comes back)."""
    machine.update(agent="idle", prs=[PR | {"state": "MERGED", "headRefOid": "old", "closedAt": "2026-01-01T00:00:00Z"}])
    runs.flush()
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["open"]


def test_an_archived_runs_ended_pull_request_keeps_its_revision_clock(machine, run1):
    """The clock file of a sent-back run says that its agent was nudged: an archived run keeps it."""
    stored.put(CARD, "gone")
    clock = {"request": "d1", "seq": 1, "since": 1, "nudged": True, "delivered": True, "paged": False}
    core.save_json(run1 / "idle.json", clock)
    runs.enqueue(CARD, "ended", "the pull request was merged or closed")
    runs.drain(CARD)
    assert files(run1, "outbox") == [] and json.loads((run1 / "idle.json").read_text()) == clock


def test_missed_callback_a_gone_pane_blocks_the_run(machine, run1):
    machine["agent"] = None
    runs.flush()
    assert states.blocked(CARD) == {"kind": "needs_input", "text": "The agent's session ended without a finished pull request: there is no open pull request yet."}


def test_missed_callback_a_dialog_opens_a_wait(machine, run1):
    machine["agent"] = "blocked"
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["open"]
    assert decisions.wait(CARD)["detail"] == "The agent is waiting on a dialog."


@pytest.mark.parametrize("setup", ["working", "open-wait", "herdr-down", "not-launched", "run-blocked"])
def test_nothing_is_enqueued_when_there_is_nothing_to_catch(machine, run1, setup):
    machine["agent"] = "idle"
    if setup == "working":
        machine["agent"] = "working"
    elif setup == "open-wait":
        stored.wait(CARD, copy="t_wait9")
        stored.put(CARD, "asking")
    elif setup == "herdr-down":
        machine["agent"] = "herdr-down"
    elif setup == "not-launched":
        core.save_json(run1 / "run.json", {**runs.load(CARD), "launched": False})
        stored.put(CARD, "launching")
    else:
        stored.put(CARD, "asking")
        stored.block(CARD)
    runs.flush()
    reads = [c for c in machine["calls"] if c[:1] == ["gh"]]  # an open wait's pull request is read (adhoc.end_wait)
    assert files(run1, "outbox") == [] and len(reads) == (setup == "open-wait")
    assert stored.waits(CARD) == (["open"] if setup == "open-wait" else [])


def test_flush_retries_a_failed_event(machine, run1, monkeypatch):
    machine.update(prs=[PR], gh_fail=1)
    told(monkeypatch, "stop")
    assert states.stored(CARD)["name"] == "working"
    runs.flush()
    assert states.stored(CARD)["name"] == "finished"


# launch: the run is registered before any worktree or pane exists


@pytest.fixture
def srt(monkeypatch):
    """srt is installed; every sandboxed command is recorded, not run."""
    ran = []
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{Path(name).name}")

    def fake(command, cwd, contract, directory, name):
        ran.append({"command": command, "cwd": str(cwd), "contract": contract, "name": name})
        return "?? .venv/\0" if name == "untracked" else ""
    monkeypatch.setattr(sandbox, "run", fake)
    return ran


@pytest.fixture
def clone(machine, tmp_path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Fix the thing.\n")

    base_run = core.run
    world = machine["world"] = World(tmp_path)
    world.on_submit = lambda text: None

    def fake_run(argv, env=None, timeout=300):
        if argv[:4] == ["ps", "-ww", "-A", "-o"]:  # multiplexers.processes: the world's panes, never this machine's
            return world.dispatch(argv)
        if argv[:4] == ["ps", "-o", "lstart=", "-p"]:
            if proof := world.dispatch(argv):
                return proof
        if argv[:2] == ["git", "-C"] and argv[3:] == ["remote", "get-url", "origin"]:
            machine["calls"].append(argv)
            return f"git@github.com:{machine.get('origin', 'o/r')}.git\n"
        if argv[0] == "herdr" or (argv[0] == "git" and argv[3:] != ["rev-parse", "HEAD"]
                                  and "--untracked-files=no" not in argv):
            machine["calls"].append(argv)
            return world.handle(argv)
        return base_run(argv, env=env)
    monkeypatch.setattr(core, "run", fake_run)
    return {"brief": brief, "path": tmp_path / "clone"}


def launch(clone, branch="fix/x"):
    return adhoc.launch_run(clone["path"], branch, "Fix the thing", clone["brief"], role="coder", verify="pytest -q")


def test_launch_registers_before_any_herdr_call(machine, clone, srt, monkeypatch):
    made_at, real = [], runs.create

    def create(card, rec):
        made_at.append(len(machine["calls"]))
        return real(card, rec)
    monkeypatch.setattr(runs, "create", create)
    run = launch(clone)
    card = run["card"]
    verbs = [" ".join(c[:3]) for c in machine["calls"]]
    first_herdr = next(i for i, v in enumerate(verbs) if v.startswith("herdr"))
    assert made_at == [made_at[0]] and made_at[0] <= first_herdr  # run.json is written before any herdr call
    saved = json.loads((runs.run_dir(card) / "run.json").read_text())
    worktree = str(launcher.worktree_path(clone["path"].resolve(), "fix/x"))
    assert saved.pop("state")["name"] == "working"  # the run state; run's own is the launch's outcome
    assert saved.pop("carried") is True  # a new run's card is never read
    assert saved == {k: v for k, v in run.items() if k != "state"} and {k: v for k, v in run.items() if k != "launch"} == {
        "card": card, "repo": "o/r", "clone": str(clone["path"].resolve()), "branch": "fix/x", "base": "main",
        "title": "Fix the thing", "workspace": "w1", "worktree": worktree, "pane": "w1:p2", "launched": True,
        "state": "working", "role": "coder", "verify": "pytest -q",
        **{k: run[k] for k in ("tree_git_dir", "git_dir", "git_pointer")}}
    assert run["launch"]["name"] == "run-r-x" and run["launch"]["prompt"]["state"] == "working"
    assert states.blocked(card) is None


def test_launch_without_base_uses_origin_head_and_base_wins_when_given(machine, clone, srt):
    machine["world"].origin_head = "master"
    run = launch(clone)
    assert run["base"] == run["launch"]["base"] == "master"
    create = next(c for c in machine["calls"] if c[:3] == ["herdr", "worktree", "create"])
    assert create[create.index("--base") + 1] == "origin/master"
    other = adhoc.launch_run(clone["path"], "fix/y", "Fix another", clone["brief"], base="develop", role="coder", verify="pytest -q")
    assert other["base"] == "develop"


def test_launch_a_configured_at_base_wins_over_origin_head(machine, clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "repos", [f"o/r={clone['path']}@develop"])
    machine["world"].origin_head = "master"
    assert launch(clone)["base"] == "develop" and machine["world"].set_heads == 0


def test_launch_sets_an_unset_origin_head_from_the_remote_once(machine, clone, srt):
    machine["world"].origin_head, machine["world"].remote_head = None, "master"
    assert launch(clone)["base"] == "master" and machine["world"].set_heads == 1


def test_launch_with_no_origin_head_and_no_suffix_starts_from_main_and_records_why(machine, clone, srt):
    machine["world"].origin_head = None
    run = launch(clone)
    assert run["base"] == "main" and machine["world"].set_heads == 1
    assert any("launched from main" in line for line in run["launch"]["evidence"])


def test_launch_settings_hook_the_run_card_including_stop_and_session_end(machine, clone, srt):
    card = launch(clone)["card"]
    hooks = json.loads((runs.run_dir(card) / "settings.json").read_text())["hooks"]
    command = {name: entry[0]["hooks"][0]["command"] for name, entry in hooks.items()}
    assert command["Stop"].endswith(f"hook --card {card} stop")
    assert command["SessionEnd"].endswith(f"hook --card {card} session-end")
    assert command["PostToolUse"].endswith(f"hook --card {card} prompt")
    assert hooks["Notification"][0]["matcher"] == claude.ASK_NOTIFICATIONS
    assert hooks["PreToolUse"][0]["matcher"] == "AskUserQuestion"
    assert command["PermissionRequest"].endswith(f"hook --card {card} permission || exit 0")
    assert {name: entry[0]["hooks"][0]["timeout"] for name, entry in hooks.items()} == {
        **{name: 30 for name in hooks}, "PermissionRequest": 86400}
    start = starts(machine["calls"])[0]
    assert start[start.index("--settings") + 1] == str(runs.run_dir(card) / "settings.json")


def test_issue_is_refused_for_a_debugger(machine, clone):
    with pytest.raises(core.LaunchError, match="--issue goes with --design, --plan, --bug or --role coder: "
                                               "the run whose pull request closes it"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="debugger", issue=12)
    assert machine["made"] == []


def test_launch_opens_a_trusted_worktree_and_starts_claude_in_dont_ask_mode(machine, clone, srt):
    launch(clone)
    create = next(c for c in machine["calls"] if c[:3] == ["herdr", "worktree", "create"])
    assert "--trust-repository" in create
    start = starts(machine["calls"])[0]
    assert start[start.index("--permission-mode") + 1] == "dontAsk" and "--settings" in start
    assert "bypassPermissions" not in start and "--dangerously-skip-permissions" not in start


def test_launch_saves_the_settings_kind_and_agent_overrides_it_for_one_run(machine, clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_kind", "codex")
    machine["world"].kind = "codex"
    assert launch(clone)["launch"]["kind"] == "codex"
    machine["world"].kind = "claude"
    run = adhoc.launch_run(clone["path"], "fix/y", "Fix another", clone["brief"], agent="claude", role="coder", verify="pytest -q")
    assert run["launch"]["kind"] == "claude" and config.settings["agent_kind"] == "codex"
    made = starts(machine["calls"])
    assert [split_start(c)[1][0].rsplit("/", 1)[-1] for c in made] == ["sh", "claude"]  # codex.start: /bin/sh runs its server and screen


def test_agent_model_is_the_configured_kinds_and_another_kind_gets_only_model(machine, clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_model", "sonnet")  # agent_kind stays "claude"
    machine["world"].kind = "codex"
    run = adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], agent="codex", role="coder", verify="pytest -q")
    other = adhoc.launch_run(clone["path"], "fix/y", "Fix another", clone["brief"], model="gpt-x", agent="codex", role="coder", verify="pytest -q")
    assert run["launch"]["model"] == "" and other["launch"]["model"] == "gpt-x"
    first, second = [split_start(c)[1][1:] for c in starts(machine["calls"])]
    assert "-m" not in first
    assert second[second.index("-m") + 1] == "gpt-x"


def test_a_role_on_omp_is_refused_on_relay_before_any_card(machine, clone, monkeypatch):
    monkeypatch.setitem(config.settings, "multiplexer", "relay")
    match = "relay multiplexer has none"
    with pytest.raises(core.LaunchError, match=match):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="coder", verify="true", agent="omp")
    assert machine["made"] == []


def test_a_bug_on_omp_is_refused_on_relay_before_any_card(machine, clone, monkeypatch):
    monkeypatch.setitem(config.settings, "multiplexer", "relay")
    with pytest.raises(core.LaunchError, match="relay multiplexer has none"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="omp", bug="It crashes.")
    assert machine["made"] == []


@pytest.mark.parametrize("given", [{"plan": "no-such-plan.md"}, {"design": "no-such-design.md"}])
def test_a_plan_or_design_on_omp_is_refused_on_relay_before_its_file_is_read(machine, clone, monkeypatch, given):
    monkeypatch.setitem(config.settings, "multiplexer", "relay")
    with pytest.raises(core.LaunchError, match="relay multiplexer has none"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="omp", **given)
    assert machine["made"] == []


@pytest.mark.parametrize("multiplexer, kind, starts", [("herdr-core", "pi", True), ("herdr-core", "omp", True),
                                                ("herdr", "pi", True), ("orca", "omp", True),
                                                ("herdr", "codex", True), ("orca", "claude", True),
                                                ("orca", "pi", True), ("herdr", "omp", True),
                                                ("orca", "codex", True), ("relay", "codex", False),
                                                ("relay", "pi", False), ("relay", "omp", False)])
def test_a_labelled_issue_starts_a_sandboxed_run_on_pi_and_omp_only_where_their_roles_run(monkeypatch, multiplexer, kind, starts):
    monkeypatch.setitem(config.settings, "multiplexer", multiplexer)
    monkeypatch.setitem(config.settings, "agent_kind", kind)
    assert (intake.unwalled_reason() is None) is starts


def test_a_role_on_claude_is_not_refused_when_the_setting_names_another_kind(machine, clone, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_kind", "codex")
    monkeypatch.setitem(config.settings, "srt_bin", "no-such-srt")
    with pytest.raises(core.LaunchError, match="sandbox runtime"):  # past the kind check, at the next one
        adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="coder", verify="true", agent="claude")


def test_launch_first_prompt_is_the_humans_start_command_not_a_read_of_its_file(machine, clone, srt):
    card = launch(clone)["card"]
    calls = machine["world"].calls
    [start] = starts(calls)
    [submit] = [c for c in calls if c[:2] == ["inbox", "start"]]  # by the agent's inbox, never typed
    brief = (runs.run_dir(card) / "brief.md").read_text()
    assert "Execute the authorized task" not in " ".join(start)  # start carries no task
    assert machine["world"].commands == [("start", "human", submit[3])]
    assert submit[3].startswith("Execute the authorized task")
    assert json.loads(submit[3].split("Task brief (JSON): ", 1)[1]) == brief
    [apply] = [c for c in calls if c[:3] == ["herdr", "api", "layout.apply"]]
    assert calls.index(apply) < calls.index(submit)


def test_a_second_launch_on_the_same_branch_is_refused(machine, clone, srt):
    launch(clone)
    machine["calls"].clear()
    with pytest.raises(core.LaunchError, match=r"already has run t_wait1 \(active\)"):
        launch(clone)
    assert [c for c in machine["calls"] if c[:1] == ["herdr"]] == []


def test_a_second_launch_says_the_run_exists_before_asking_the_network(machine, clone, srt, monkeypatch):
    launch(clone)

    def offline(repo):
        raise core.CommandError("network")
    monkeypatch.setattr(adhoc.publish, "can_push", offline)
    with pytest.raises(core.LaunchError, match="already has run"):
        launch(clone)


def test_an_unreadable_run_record_skips_the_early_check_of_a_launch(machine, clone, srt, monkeypatch):
    card = launch(clone)["card"]
    real = runs.load

    def unreadable(c):
        if c == card:
            raise OSError("run.json is gone")
        return real(c)
    monkeypatch.setattr(runs, "load", unreadable)

    def offline(repo):
        raise core.CommandError("network")
    monkeypatch.setattr(adhoc.publish, "can_push", offline)
    with pytest.raises(core.LaunchError, match="^network$"):  # the patched can_push's, not an OSError
        launch(clone)


def test_a_new_id_is_drawn_again_while_a_run_or_an_intake_record_has_it(monkeypatch):
    drawn = iter(["0000aaaa", "0000bbbb", "0000cccc"])
    monkeypatch.setattr(runs.secrets, "token_hex", lambda n: next(drawn))
    runs.run_dir("t_0000aaaa").mkdir(parents=True)
    (core.intake_dir() / "t_0000bbbb").mkdir(parents=True)
    assert runs.new_id() == "t_0000cccc"


def test_a_launch_makes_no_card(machine, clone, srt):
    run = launch(clone)
    assert run["card"] == "t_wait1" and machine["made"] == ["t_wait1"]


def test_the_branch_and_the_id_are_read_under_the_launch_lock(machine, clone, srt, monkeypatch):
    """Two launches on one branch at once: only runs/launch.lock, held from the read of the run records to
    runs.create, keeps the second from taking the branch. A second open of the file cannot take it meanwhile."""
    seen = []

    def held():
        if not runs.runs_dir().exists():  # the first read comes before the folder is made
            return False
        with open(runs.runs_dir() / "launch.lock", "w") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(other, fcntl.LOCK_UN)
            return False
    real_holder, real_new = adhoc.branch_holder, runs.new_id
    monkeypatch.setattr(adhoc, "branch_holder", lambda *a: seen.append(("branch_holder", held())) or real_holder(*a))
    monkeypatch.setattr(runs, "new_id", lambda: seen.append(("new_id", held())) or real_new())
    launch(clone)
    # the first read (before the network is asked) is outside the lock; the one that decides is under it
    assert seen == [("branch_holder", False), ("branch_holder", True), ("new_id", True)]


@pytest.mark.parametrize("branch", ["main", "feature/x", "fix/", "fix/X y"])
def test_a_bad_branch_is_refused_before_any_card(machine, clone, srt, branch):
    with pytest.raises(core.LaunchError, match="is not <feat"):
        launch(clone, branch)
    assert machine["calls"] == []


def test_the_launch_entry_exits_one_on_a_refused_launch(machine, clone, srt, monkeypatch, capsys):
    monkeypatch.setattr(config, "require", lambda: None)
    args = argparse.Namespace(cwd="/c", branch="main", title="t", brief="/b", base="main", model=None, role="coder", verify="pytest -q")
    assert adhoc.launch(args) == 1
    assert "is not <feat" in capsys.readouterr().err


def test_the_launch_entry_prints_the_run_and_defaults_the_model(machine, clone, srt, monkeypatch, capsys):
    monkeypatch.setattr(config, "require", lambda: None)
    monkeypatch.setitem(config.settings, "agent_model", "sonnet")
    args = argparse.Namespace(cwd=str(clone["path"]), branch="fix/x", title="T", brief=str(clone["brief"]),
                              base="main", model=None, role="coder", verify="pytest -q")
    assert adhoc.launch(args) == 0
    assert json.loads(capsys.readouterr().out)["launch"]["model"] == "sonnet"


def test_launch_carries_the_pane_env_and_recover_refreshes_it(machine, clone, srt, monkeypatch, tmp_path):
    machine["world"].start = "none"
    with pytest.raises(core.LaunchError):
        launch(clone)
    env = runs.load("t_wait1")["launch"]["env"]
    assert env == adhoc.role_env("t_wait1") and set(env) > {e for e in launcher.pane_env() if not e.startswith("GH")}
    moved = [f"MUSTER_HOME={tmp_path / 'moved'}", "MUSTER_PANE=1"]
    monkeypatch.setattr(launcher, "pane_env", lambda: moved)
    machine["world"].start = "ready"
    assert recover("t_wait1") == 0
    assert runs.load("t_wait1")["launch"]["env"][:2] == moved


def test_an_unverifiable_stop_does_not_hold_up_a_later_ask(machine, run1, monkeypatch):
    machine["gh_fail"] = 99
    told(monkeypatch, "stop")
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert stored.waits(CARD) == ["open"]
    assert [json.loads(p.read_text())["event"] for p in (run1 / "outbox").glob("*.json")] == ["stop"]


def test_a_pane_that_no_longer_runs_claude_ends_the_session(machine, run1, monkeypatch):
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["herdr", "agent", "get"]:
            return json.dumps({"result": {"agent": {"agent_status": "unknown"}}})
        return real(argv, timeout=timeout)
    monkeypatch.setattr(core, "run", run)
    runs.flush()
    assert states.blocked(CARD)["text"].startswith("The agent's session ended")


@pytest.mark.parametrize("shown, after", [("codex", "active"), ("claude", "blocked")])
def test_reconcile_reads_the_kind_from_the_run_record(machine, run1, monkeypatch, shown, after):
    core.save_json(run1 / "run.json", {**RUN, "launch": {"kind": "codex"}})
    stored.put(CARD, "working")
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["herdr", "agent", "get"]:
            return json.dumps({"result": {"agent": {"agent": shown, "agent_status": "working", "state_change_seq": 1}}})
        return real(argv, timeout=timeout)
    monkeypatch.setattr(core, "run", run)
    runs.flush()
    assert states.standing(CARD) == after


def test_queued_prompts_collapse_to_one(machine, run1, monkeypatch):
    stored.break_waits(monkeypatch, 99)
    told(monkeypatch, "notification", message="m")
    for _ in range(5):
        told(monkeypatch, "prompt")
    assert [p.name.split("-", 1)[1] for p in runs.pending(CARD)] == ["notification.json", "prompt.json"]


def test_a_killed_launch_still_blocks_its_run(machine, clone, srt, monkeypatch):
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["herdr", "api", "layout.apply"]:
            raise KeyboardInterrupt
        return real(argv, env=env, timeout=timeout)
    monkeypatch.setattr(core, "run", run)
    with pytest.raises(KeyboardInterrupt):
        launch(clone)
    assert states.blocked("t_wait1") == {"kind": "capability", "text": (
        "The coding agent did not start (the agent step failed). This is setup trouble, not a product decision.\n"
        "Details: KeyboardInterrupt")}


# recover: resume a failed launch from its record, never sending the brief twice on a guess


def test_an_unconfirmed_brief_blocks_as_unknown_and_recover_needs_a_person_to_resend(machine, clone, srt, capsys):
    world = machine["world"]
    world.prompt = "lost"
    with pytest.raises(core.LaunchError, match="launch failed at prompt"):
        launch(clone)
    text = states.blocked("t_wait1")["text"]
    assert text.startswith("The coding agent started, but its first prompt may not have arrived. Nothing was resent.")
    assert "did not start" not in text and len(world.submitted) == 1
    assert recover("t_wait1") == 1
    assert "--resend" in capsys.readouterr().err and len(world.submitted) == 1
    again = states.blocked("t_wait1")
    assert again["kind"] == "capability" and again["text"].startswith("Recovery failed again.")
    world.prompt = "working"
    assert recover("t_wait1", resend=True) == 0
    assert len(world.submitted) == 2 and len(world.agents) == 1
    assert states.blocked("t_wait1") is None and states.standing("t_wait1") == "active"
    run = runs.load("t_wait1")
    assert run["launched"] and run["launch"]["prompt"]["state"] == "working" and "resend" not in run["launch"]
    assert recover("t_wait1") == 0  # delivered: nothing more is sent
    assert len(world.submitted) == 2


def test_recover_resumes_a_launch_whose_agent_never_became_ready(machine, clone, srt):
    world = machine["world"]
    world.start = "blocked"
    with pytest.raises(core.LaunchError):
        launch(clone)
    assert "did not become ready" in states.blocked("t_wait1")["text"] and world.submitted == []
    world.agents["w1:p2"]["agent_status"] = "idle"
    assert recover("t_wait1") == 0
    assert len(world.submitted) == 1 and states.blocked("t_wait1") is None
    assert len(starts(machine["calls"])) == 1


def test_recover_refuses_a_run_with_a_pull_request(machine, clone, srt, capsys):
    machine["world"].start = "none"
    with pytest.raises(core.LaunchError):
        launch(clone)
    machine["prs"] = [PR]
    assert recover("t_wait1") == 1
    assert "already open or merged" in capsys.readouterr().err
    assert states.blocked("t_wait1")["kind"] == "capability"


def test_recover_refuses_while_another_recover_holds_the_run(machine, clone, srt, capsys):
    machine["world"].start = "none"
    with pytest.raises(core.LaunchError):
        launch(clone)
    before = len(machine["calls"])
    with steps.elsewhere(runs.run_dir("t_wait1")):
        assert recover("t_wait1") == 1
    assert "another launch or recover" in capsys.readouterr().err
    assert machine["calls"][before:] == []


def test_recover_refuses_a_session_that_ended_after_its_launch(machine, run1, capsys):
    stored.put(CARD, "asking")
    stored.block(CARD, "needs_input", "The agent's session ended")
    assert recover(CARD) == 1
    assert "only a run at work or one blocked by a launch failure" in capsys.readouterr().err


def test_the_same_branch_in_two_repos_launches_two_agents(machine, clone, srt):
    first = launch(clone, "feat/docs")
    machine["origin"] = "o/s"
    second = adhoc.launch_run(clone["path"].parent / "other", "feat/docs", "Docs too", clone["brief"], role="coder", verify="pytest -q")
    assert (first["launch"]["name"], second["launch"]["name"]) == ("run-r-docs", "run-s-docs")
    assert second["state"] == "working"


def test_a_long_or_dotted_branch_gets_a_valid_agent_name(machine, clone, srt):
    run = launch(clone, "fix/v1.2-a-really-long-branch-name-for-the-agent")
    assert launcher.AGENT_NAME.fullmatch(run["launch"]["name"])


def test_the_run_hook_records_the_submitted_prompt_for_the_launcher(machine, run1, monkeypatch):
    fire(monkeypatch, "prompt", prompt="the brief", session_id="s1")
    assert launcher.seen(run1, __import__("hashlib").sha256(b"the brief").hexdigest())
    assert machine["calls"] == []  # nothing open, nothing queued: no command


def test_core_recover_dispatches_to_runs(machine, run1, monkeypatch):
    monkeypatch.setattr(config, "require", lambda: None)
    seen = []
    monkeypatch.setattr(adhoc, "recover", lambda card, resend, adopt, state=None: seen.append((card, resend, adopt)) or 0)
    assert intake.recover(argparse.Namespace(card=CARD, resend=True, adopt=False)) == 0
    (runs.run_dir("t_issue") / "outbox").mkdir(parents=True)  # an intake record's hook outbox is not a run
    assert intake.recover(argparse.Namespace(card="t_issue", resend=False, adopt=False)) == 1  # no run.json: nothing to resume
    assert seen == [(CARD, True, False)]


# A file cut short by a crash, or not an event at all, is dropped with a log line: it never wedges the card.


@pytest.mark.parametrize("raw", ['{"ev', "[]", '{"detail": "no event"}'])
def test_an_unreadable_outbox_entry_is_dropped_and_the_next_is_delivered(machine, run1, monkeypatch, raw):
    (run1 / "outbox").mkdir()
    (run1 / "outbox" / "1-notification.json").write_text(raw)
    runs.enqueue(CARD, "notification", "Which repo?")
    runs.flush()
    assert stored.waits(CARD) == ["open"] and files(run1, "outbox") == []
    assert "1-notification.json: unreadable, dropped" in runs.log_path().read_text()


def test_the_sent_folder_of_an_older_muster_is_left_and_holds_no_run_open(machine, run1):
    (run1 / "sent").mkdir()
    (run1 / "sent" / "1-notification.json").write_text('{"ev')
    stored.put(CARD, "finished")
    runs.drain(CARD)
    assert runs.closed(CARD) and files(run1, "sent") == ["1-notification.json"]


@pytest.mark.parametrize("raw", ['{"se', "[]"])
def test_an_unreadable_idle_file_restarts_the_idle_clock(machine, run1, raw):
    machine["agent"] = "idle"
    (run1 / "idle.json").write_text(raw)
    runs.flush()
    assert json.loads((run1 / "idle.json").read_text())["seq"] == machine["agent_seq"]


def test_a_torn_prompt_seen_line_neither_hides_nor_swallows_evidence(run1):
    sha = __import__("hashlib").sha256(b"the brief").hexdigest()
    (run1 / "prompt-seen.jsonl").write_text('{"sha256": "x", "at"')  # a crash mid-append
    launcher.prompt_seen(run1, {"prompt": "the brief"})
    assert launcher.seen(run1, sha)
    (run1 / "prompt-seen.jsonl").write_text(json.dumps({"sha256": sha}) + "\n" + '[1]\n{"sha2')
    assert launcher.seen(run1, sha)


def pasted(text, open_id="ef30", close_id="ef30"):
    """The prompt as Claude Code hands a long paste to UserPromptSubmit (seen in session 43300d37)."""
    return f'\n\n<pasted_content id="{open_id}">\n{text}\n</pasted_content id="{close_id}">\n'


def test_a_prompt_claude_wrapped_as_a_paste_is_seen_as_the_exact_text_sent(run1):
    sha = lambda text: __import__("hashlib").sha256(text.encode()).hexdigest()  # noqa: E731
    brief = "the brief\nwith a second line"
    launcher.prompt_seen(run1, {"prompt": pasted(brief)})
    assert launcher.seen(run1, sha(brief)) and launcher.seen(run1, sha(pasted(brief)))
    assert not launcher.seen(run1, sha(brief + " "))
    assert not launcher.seen(run1, None) and not launcher.seen(run1, "")


def test_a_prompt_hc_wrapped_and_claude_then_wrapped_as_a_paste_is_seen_as_the_exact_text_sent(run1):
    sha = lambda text: __import__("hashlib").sha256(text.encode()).hexdigest()  # noqa: E731
    brief = "the brief\nwith a second line"
    launcher.prompt_seen(run1, {"prompt": pasted(f'<hc from="t48">{brief}</hc>')})
    assert launcher.seen(run1, sha(brief))
    assert not launcher.seen(run1, sha(brief + " "))


@pytest.mark.parametrize("prompt", [pasted("the brief", close_id="ab12"), "note " + pasted("the brief"),
                                    pasted("the brief") + "more", pasted("the brief")[2:]])
def test_anything_but_the_exact_paste_wrapper_is_not_the_text_inside_it(run1, prompt):
    launcher.prompt_seen(run1, {"prompt": prompt})
    assert not launcher.seen(run1, __import__("hashlib").sha256(b"the brief").hexdigest())


def test_save_json_syncs_before_it_replaces(tmp_path, monkeypatch):
    synced = []
    monkeypatch.setattr(core.os, "fsync", lambda fd: synced.append(fd))
    core.save_json(tmp_path / "a.json", {"x": 1})
    assert synced and json.loads((tmp_path / "a.json").read_text()) == {"x": 1}


def test_flush_marks_a_run_closed_only_under_its_launch_lock(machine, run1):
    """relaunch saves run.json under launch.lock: a flush must not write over a record saved meanwhile."""
    machine.update(agent="idle", prs=[PR])
    runs.flush()
    record = json.loads((run1 / "run.json").read_text())
    assert record.pop("closed") is True
    core.save_json(run1 / "run.json", record)  # as a flush that died before it closed the run
    with steps.elsewhere(run1):
        runs.flush()
    assert json.loads((run1 / "run.json").read_text()).get("closed") is None
    assert "another launch or recover" in runs.log_path().read_text()
    runs.flush()
    assert json.loads((run1 / "run.json").read_text())["closed"] is True


def test_an_approval_request_of_a_run_is_denied(machine, run1, monkeypatch, capsys):
    told(monkeypatch, "notification", message="", tool_name="AskUserQuestion",
         tool_input={"questions": [{"question": "Approve?", "header": "Approval", "options": []}]})
    decision = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny" and decision["permissionDecisionReason"] == events.NO_APPROVAL
    assert stored.waits(CARD) == [] and files(run1, "outbox") == []


# -- re-review after a send-back (#17 task 7) ------------------------------------------------------

import muster.decisions as decisions  # noqa: E402


def sent_back(run_card, head, cycle=1, build=None):
    """A delivered send-back (a feedback request done with "Sent ✓") that reviewed `head`: a revision is due."""
    rid = decisions.create("feedback", run_card, head=head, cycle=cycle)["id"]
    decisions.transition(rid, ("open",), "done", **decisions.ended_as("delivered"))
    progress.touch(run_card, "launched")  # makes the activity folder
    progress.touch(run_card, "revision")
    if states.name_of(run_card) in ("finished", "recommended"):
        stored.put(run_card, "revising")
    return rid


@pytest.fixture
def revised(machine, run1, tmp_path):
    """A done coder run whose worktree exists, its first review at head 'old', and its PR pushed at 'abc'."""
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "worktree": str(tmp_path)})
    stored.put(CARD, "revising")
    machine["prs"] = [PR]
    sent_back(CARD, "old")
    return machine


def review_due():
    """The review that is due (run.json "review_due")."""
    return runs.load(CARD).get("review_due")


def test_a_revised_pull_request_after_a_send_back_is_due_for_a_re_review(revised, monkeypatch):
    open_build = decisions.create("build", CARD, head="old")["id"]
    told(monkeypatch, "stop")
    assert review_due() == {"head": "abc", "cycle": None} and stored.waits(CARD) == []
    assert states.stored(CARD)["name"] == "finished" and states.blocked(CARD) is None
    assert decisions.load(open_build)["status"] == "stale"
    assert runs.pending(CARD) == []


def test_the_same_head_never_notifies_twice(revised, monkeypatch):
    told(monkeypatch, "stop")
    since = progress.mtimes(CARD)["review"]
    for _ in range(3):
        told(monkeypatch, "stop")
        runs.flush()
    assert review_due() == {"head": "abc", "cycle": None} and progress.mtimes(CARD)["review"] == since


def test_a_repeated_stop_keeps_the_recommendation_for_the_current_head(revised, monkeypatch):
    told(monkeypatch, "stop")
    current = decisions.create("build", CARD, head="abc")["id"]  # the coordinator recommends on the new head
    stored.put(CARD, "recommended")
    told(monkeypatch, "stop")
    runs.flush()
    assert decisions.load(current)["status"] == "open"


def test_two_send_back_cycles_make_two_reviews(revised, monkeypatch):
    told(monkeypatch, "stop")
    assert review_due() == {"head": "abc", "cycle": None}
    sent_back(CARD, "abc", cycle=2)
    for prs in ({**PR, "headRefOid": "def"},):
        revised["prs"], revised["head"] = [prs], "def"
    told(monkeypatch, "stop")
    assert review_due() == {"head": "def", "cycle": None}  # the older commit's review ended (#434)


def test_no_send_back_means_no_review(machine, run1, monkeypatch):
    stored.put(CARD, "finished")
    machine["prs"] = [PR]
    decisions.create("feedback", CARD, head="old")  # offered, never sent
    told(monkeypatch, "stop")
    assert review_due() is None and stored.waits(CARD) == []


def test_the_head_that_was_reviewed_is_not_a_revision(revised, monkeypatch):
    sent_back(CARD, "abc")
    told(monkeypatch, "stop")
    assert review_due() is None and stored.waits(CARD) == []


@pytest.mark.parametrize("fault", ["dirty", "unpushed", "draft"])
def test_unfinished_work_is_not_ready_and_a_stop_only_logs_it(revised, monkeypatch, fault):
    if fault == "dirty":
        revised["dirty"] = " M x.py"
    elif fault == "unpushed":
        revised["head"] = "newer"
    else:
        revised["prs"] = [{**PR, "isDraft": True}]
    told(monkeypatch, "stop")
    assert review_due() is None and stored.waits(CARD) == [] and states.stored(CARD)["name"] == "revising"
    assert "the revision is not published and verified yet" in runs.log_path().read_text()


def test_a_missing_worktree_is_logged_and_nothing_is_made(revised, monkeypatch, tmp_path):
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "worktree": str(tmp_path / "gone")})
    stored.put(CARD, "revising")
    told(monkeypatch, "stop")
    assert review_due() is None and stored.waits(CARD) == [] and "worktree gone" in runs.log_path().read_text()


def test_a_stale_build_request_cannot_merge(revised, monkeypatch):
    stale = decisions.create("build", CARD, head="old", status="open")["id"]
    told(monkeypatch, "stop")
    decisions.execute(stale)
    assert decisions.load(stale)["status"] == "stale"
    assert not [c for c in revised["calls"] if c[:3] == ["gh", "pr", "merge"]]


def test_the_run_hook_settles_a_question_answered_in_the_pane(machine, run1, monkeypatch):
    rid = decisions.create("permission", CARD, card={"command": "ls", "why": "x"})["id"]
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit", prompt="carry on")
    assert decisions.load(rid)["outcome"] == "Ended: the builder moved on in the pane. Nothing was sent."
    assert machine["calls"] == []


def test_hooks_and_a_verified_pr_leave_observations_for_the_status_message(machine, run1, monkeypatch):
    progress.launched(CARD, run1, "sha")
    told(monkeypatch, "prompt", hook_event_name="UserPromptSubmit", prompt="hi")
    told(monkeypatch, "prompt", hook_event_name="PostToolUse", tool_name="Bash")
    told(monkeypatch, "stop", hook_event_name="Stop")  # no pull request yet: not review-ready
    assert sorted(p.name for p in progress.activity(CARD).iterdir()) == ["launched", "prompt", "stop", "tool"]
    machine["prs"] = [PR]
    told(monkeypatch, "stop", hook_event_name="Stop")  # adhoc.complete: the ad-hoc run's verified completion
    assert states.stored(CARD)["name"] == "finished"
    assert (progress.activity(CARD) / "review").read_text() == PR["url"]


def test_a_merged_pr_is_not_called_ready_for_review(machine, run1):
    progress.launched(CARD, run1, "sha")
    machine["prs"] = [PR | {"state": "MERGED"}]
    adhoc.complete(runs.load(CARD), machine["prs"][0])
    assert states.stored(CARD)["name"] == "finished" and not (progress.activity(CARD) / "review").exists()


# multiplexer_block (#96): the multiplexer shows a block no hook reported, as a logged-out agent runs no hooks

AUTH = {"app": "claude-code", "state": "blocked", "kind": "auth", "msg": "Login reached its time limit · Please run /login"}


def flag(on):
    with launcher.launch_lock(runs.run_dir(CARD)):
        runs.patch(CARD, multiplexer_blocked=on)


def test_a_logged_out_run_is_blocked_with_the_multiplexers_reason_on_the_second_flush_and_unblocked_after(machine, run1):
    machine["agent"] = "blocked"
    runs.flush()
    assert stored.waits(CARD) == [] and runs.load(CARD)["multiplexer_blocked"] == "seen"  # one sighting: a late hook may still come
    runs.flush()
    assert stored.waits(CARD) == ["open"]
    assert decisions.wait(CARD)["detail"] == "The agent is waiting on a dialog."
    assert runs.load(CARD)["multiplexer_blocked"] is True
    runs.flush()
    assert stored.waits(CARD) == ["open"]  # still blocked: reported once
    machine["agent"] = "working"
    runs.flush()
    assert stored.waits(CARD) == ["done"]
    assert runs.load(CARD)["multiplexer_blocked"] is False and decisions.wait(CARD) is None


@pytest.mark.parametrize("after", [None, {"agent_status": "error"}])
def test_a_gone_pane_or_an_unknown_status_is_no_news_the_wait_stays(machine, run1, after):
    machine["agent"] = "blocked"
    runs.flush()
    runs.flush()
    runs.multiplexer_block(CARD, after, runs.load(CARD)["multiplexer_blocked"], flag)
    runs.multiplexer_block(CARD, after, runs.load(CARD)["multiplexer_blocked"], flag)
    assert stored.waits(CARD) == ["open"]
    assert runs.load(CARD)["multiplexer_blocked"] is True


def test_a_marker_file_alone_is_no_wait(machine, run1):
    (runs.run_dir(CARD) / "muster-wait").write_text("t_wait9")
    machine["agent"] = "blocked"
    adhoc.reconcile(runs.load(CARD))  # not the flush: that carries the file
    assert runs.load(CARD)["multiplexer_blocked"] == "seen"  # not held back by the marker
    assert states.read(CARD)["wait"] is False


def test_the_flush_carries_a_marker(machine, run1):
    (runs.run_dir(CARD) / "muster-wait").write_text("t_wait9")
    stored.put(CARD, "asking")
    runs.flush()
    assert stored.waits(CARD) == ["open"] and not (runs.run_dir(CARD) / "muster-wait").exists()


def test_a_hook_one_flush_late_opens_its_own_wait_and_the_sighting_is_dropped(machine, run1, monkeypatch):
    machine["agent"] = "blocked"
    runs.flush()
    told(monkeypatch, "notification", message="Which file?")  # the hook's own wait, with its question
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["open"] and decisions.wait(CARD)["detail"] == "Which file?"
    assert runs.load(CARD)["multiplexer_blocked"] is False


def test_a_block_the_human_closed_while_the_multiplexer_still_shows_it_is_not_paged_again(machine, run1, monkeypatch):
    machine["agent"] = "blocked"
    runs.flush()
    runs.flush()
    told(monkeypatch, "prompt", prompt="ok")  # the human typed: the prompt hook closed it
    assert stored.waits(CARD) == ["done"]
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["done"] and runs.load(CARD)["multiplexer_blocked"] is True
    machine["agent"] = "working"
    runs.flush()
    assert runs.load(CARD)["multiplexer_blocked"] is False and runs.pending(CARD) == []
    assert stored.waits(CARD) == ["done"]


def test_the_multiplexers_reason_is_one_capped_displayed_line_without_a_doubled_stop(machine, run1, monkeypatch):
    monkeypatch.setattr(core, "display", lambda text, prose=False: "<" + text + ">")
    agent = {"agent_status": "blocked", "reason": "auth: Login expired.\n\nRun /login " + "x" * 400 + "."}
    runs.multiplexer_block(CARD, agent, "seen", flag)
    runs.drain(CARD)
    text = decisions.wait(CARD)["detail"]
    assert text.startswith("The agent is blocked: <auth: Login expired. Run /login x") and "\n" not in text
    assert text.endswith(">.") and len(text) < 340


def test_a_block_a_hook_reported_is_not_reported_twice_nor_closed_by_the_multiplexer_check(machine, run1):
    stored.wait(CARD, copy="t_wait9")
    stored.put(CARD, "asking")
    machine["agent"] = "blocked"
    runs.flush()
    machine["agent"] = "idle"
    runs.flush()
    assert stored.waits(CARD) == ["open"]


def test_an_adhoc_runs_multiplexer_block_closes_its_own_wait_when_the_agent_leaves_blocked(machine, run1):
    machine["agent"] = "blocked"
    runs.flush()
    runs.flush()
    assert stored.waits(CARD) == ["open"] and runs.load(CARD)["multiplexer_blocked"] is True
    runs.flush()
    assert stored.waits(CARD) == ["open"]
    machine["agent"] = "working"
    runs.flush()
    assert stored.waits(CARD) == ["done"] and runs.load(CARD)["multiplexer_blocked"] is False


def test_standalone_a_logged_out_run_shows_under_blocked_in_decisions_list(standalone_home, tmp_path, monkeypatch,
                                                                           capsys):
    import muster.cli as cli

    assert cli.standalone(["decisions", "list", "--json"]) == 0  # loads the config
    assert "blocked" in json.loads(capsys.readouterr().out)
    card = runs.new_id()
    worktree = tmp_path / "wt220"
    worktree.mkdir()
    core.save_json(runs.run_dir(card) / "run.json", RUN | {"card": card, "pane": "p", "worktree": str(worktree), "launch": {
        "pane": "p", "path": str(worktree), "multiplexer": "herdr-core", "name": "p"}})
    stored.put(card, "working")

    def run(argv, timeout=300):
        assert argv[:2] == ["hc", "get"], argv
        return json.dumps({"address": "t1", "name": "p", "state": "live", "status": AUTH, "status_ms": 5,
                           "labels": {}, "foreground": {"argv": ["claude"], "cwd": str(worktree)}})
    monkeypatch.setattr(core, "run", run)
    runs.flush()
    runs.flush()
    assert cli.standalone(["decisions", "list", "--json"]) == 0
    [blocked] = json.loads(capsys.readouterr().out)["blocked"]
    assert blocked["reason"] == "The agent is blocked: auth: Login reached its time limit · Please run /login."


ASKED = f"/bin/muster hook --card {CARD} notification <<'MUSTER_QUESTION'\nWhich file name?\nMUSTER_QUESTION"


@pytest.mark.parametrize("kind, command, kept", [
    ("codex", ASKED, True), ("codex", "set -e\n" + ASKED, True), ("codex", "ls", False), ("claude", ASKED, False)])
def test_an_ask_by_shell_keeps_its_wait_open_until_the_answer_is_typed(machine, run1, monkeypatch, kind, command, kept):
    core.save_json(run1 / "run.json", {**RUN, "launch": {"kind": kind}})
    stored.put(CARD, "working")
    told(monkeypatch, "notification", raw="Which file name?\n")  # plain text, as an ask command sends it
    assert decisions.wait(CARD)["detail"].startswith("Which file name?")
    told(monkeypatch, "prompt", hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": command})
    assert stored.waits(CARD) == ["open" if kept else "done"]  # a Claude run's tool results are not dropped
    if kept:
        told(monkeypatch, "prompt", hook_event_name="UserPromptSubmit", prompt="Use hello.txt", session_id="s1")
        assert stored.waits(CARD) == ["done"]


def test_flush_runs_the_release_pass_once_after_the_runs(machine, monkeypatch):
    import muster.release as release

    ticks = []
    monkeypatch.setattr(release, "tick", lambda: ticks.append(1))
    runs.flush()
    assert ticks == [1]


def walled_run(kind="pi", **extra):
    directory = runs.run_dir("t_walled")
    (directory / "cache" / "events").mkdir(parents=True)
    core.save_json(directory / "run.json", {"card": "t_walled", "role": "coder", "launch": {"kind": kind}, "launched": True,
                                           "state": {"name": "working", "since": time.time(), "count": 0, "next": None}, "carried": True, **extra})
    return directory


def event_file(directory, n, event, payload):
    path = directory / "cache" / "events" / f"{n:021d}-{event}"
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload))
    return path


@pytest.fixture
def fed(monkeypatch):
    got = []
    monkeypatch.setattr(adhoc, "handle", lambda card, event, stream: got.append((card, event, json.loads(stream.read()))))
    return got


def test_a_walled_roles_event_files_are_fed_in_order_through_the_hooks_code_whitelisted_and_deleted(machine, fed):
    d = walled_run()
    event_file(d, 2, "stop", {"hook_event_name": "Stop", "last_assistant_message": "x", "cwd": "/etc",
                              "transcript_path": "/etc/passwd"})
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "Fix it", "session_id": "../../x"})
    event_file(d, 3, "prompt", {"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion", "tool_input": {}})
    event_file(d, 4, "session-end", {"hook_event_name": "SessionEnd", "reason": "rm -rf /"})
    events.drain(d)
    assert fed == [("t_walled", "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "Fix it"}),
                   ("t_walled", "stop", {"hook_event_name": "Stop"}),
                   ("t_walled", "prompt", {"hook_event_name": "PostToolUse"}),
                   ("t_walled", "session-end", {"hook_event_name": "SessionEnd", "reason": "clear"})]
    assert list((d / "cache" / "events").iterdir()) == []


def test_a_walled_orchestrators_session_end_is_dropped_and_a_coders_is_fed(machine, fed):
    """Issue 174: the orchestrator shares the coder's events folder, and after a send-back its session end must not finish."""
    d = walled_run(pipeline="x")
    event_file(d, 1, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit", "orchestrator": True})
    event_file(d, 2, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit", "orchestrator": "yes"})
    events.drain(d)
    assert fed == [("t_walled", "session-end", {"hook_event_name": "SessionEnd", "reason": "quit"})]
    assert list((d / "cache" / "events").iterdir()) == []


def test_a_walled_roles_heartbeat_is_evidence_and_nothing_else(machine, monkeypatch):
    d = walled_run()
    progress.touch("t_walled", "launched", "{}")
    done = []
    monkeypatch.setattr(runs, "pending", lambda card: done.append(card) or [])
    event_file(d, 1, "prompt", {"hook_event_name": "Heartbeat", "prompt": "ignored"})
    events.drain(d)
    assert "beat" in progress.mtimes("t_walled") and "prompt" not in progress.mtimes("t_walled")
    assert done == [] and list((d / "cache" / "events").iterdir()) == []  # it stops before the outbox is read


def inodes(root):
    return {(s.st_dev, s.st_ino) for s in (p.lstat() for p in (root, *root.rglob("*")))}


def open_files():
    for fd in map(int, os.listdir("/dev/fd")):
        with contextlib.suppress(OSError):  # the listing's own descriptor is closed by now
            s = os.fstat(fd)
            yield fd, (s.st_dev, s.st_ino)


def test_hostile_event_files_are_dropped_and_none_is_followed_or_waited_on(machine, fed, tmp_path):
    d, folder = walled_run(), runs.run_dir("t_walled") / "cache" / "events"
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "s"}))
    alone = tmp_path / "alone.json"  # one link, unlike secret below: only the refusal to follow a link stops this one
    alone.write_text(secret.read_text())
    (folder / f"{1:021d}-prompt").symlink_to(alone)
    os.link(secret, folder / f"{2:021d}-prompt")
    os.mkfifo(folder / f"{3:021d}-prompt")
    event_file(d, 4, "notification", {"hook_event_name": "Notification", "message": "hi"})
    event_file(d, 5, "prompt", "{not json")
    event_file(d, 6, "prompt", "x" * (events.MAX_EVENT_BYTES + 1))
    event_file(d, 7, "stop", {"hook_event_name": "UserPromptSubmit", "prompt": "p"})  # name and payload disagree
    event_file(d, 8, "prompt", "[]")
    event_file(d, 9, "prompt", "[" * 100_000)
    (folder / f"{10:021d}-prompt").mkdir()
    (folder / ".000000000000001000000-prompt.77").write_text("{}")  # the writer's own, half written
    ours = inodes(tmp_path)
    events.drain(d)
    ours |= inodes(tmp_path)  # the lock and the log, which the drain made
    # Every descriptor taken is closed, the folder's too. Only this test's own files count: a thread or a collected
    # object of an earlier test can close or open others in this process at any time.
    assert [fd for fd, inode in open_files() if inode in ours] == []
    assert fed == [] and json.loads(secret.read_text())["prompt"] == "s"
    assert sorted(p.name for p in folder.iterdir()) == [".000000000000001000000-prompt.77"]  # the empty folder went too


def test_a_drain_another_process_is_running_takes_nothing(machine, fed):
    d = walled_run()
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    with open(d / "events.lock", "w") as held:  # a second open file: flock treats it as another process
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        events.drain(d)
        assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1
    events.drain(d)
    assert len(fed) == 1


def test_a_flooded_events_folder_blocks_the_run_and_takes_nothing(machine, fed, monkeypatch):
    monkeypatch.setattr(events, "MAX_LISTED", 5)
    d = walled_run()
    for n in range(6):
        event_file(d, n, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    block = states.blocked("t_walled")
    assert block["kind"] == "needs_input" and "more than 5 files" in block["text"]
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 6


def test_a_pass_takes_at_most_max_events(machine, fed, monkeypatch):
    monkeypatch.setattr(events, "MAX_EVENTS", 3)
    d = walled_run()
    for n in range(5):
        event_file(d, n, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert len(fed) == 3
    events.drain(d)
    assert len(fed) == 5


def test_an_events_folder_that_is_a_link_is_never_followed_and_blocks_the_run(machine, fed, tmp_path, monkeypatch):
    d = walled_run()
    (d / "cache" / "events").rmdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / f"{1:021d}-stop").write_text(json.dumps({"hook_event_name": "Stop"}))
    (d / "cache" / "events").symlink_to(elsewhere)
    events.drain(d)
    block = states.blocked("t_walled")
    assert block["kind"] == "needs_input" and "not a plain folder" in block["text"]
    assert fed == [] and (elsewhere / f"{1:021d}-stop").exists()


@pytest.mark.parametrize("record", [{"role": "coder", "launch": {"kind": "claude"}},
                                    {"role": "coder", "launch": {"kind": "codex"}}, {"launch": {"kind": "pi"}}])
def test_only_a_walled_pi_or_omp_role_takes_event_files(machine, fed, record):
    d = walled_run()
    core.save_json(d / "run.json", {"card": "t_walled", **record})
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1


def test_a_walled_roles_prompt_file_is_delivery_evidence_and_its_stop_is_queued(machine):
    d = walled_run()
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})
    assert launcher.seen(d, hashlib.sha256(b"the brief").hexdigest())  # seen drains first: every wait sees it
    event_file(d, 2, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert [p.name.split("-", 1)[1] for p in runs.pending("t_walled")] == ["stop.json"]


def test_the_status_read_takes_no_event_file(machine, fed):
    d = walled_run()
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})
    assert launcher.seen_at(d, hashlib.sha256(b"the brief").hexdigest()) is None  # progress.state reads seen_at
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1


def test_the_flush_takes_a_walled_roles_events_before_it_drains_and_reconciles(machine, monkeypatch):
    walled_run()
    order = []
    monkeypatch.setattr(events, "drain", lambda directory: order.append(("events", Path(directory).name)))
    monkeypatch.setattr(runs, "drain", lambda card, wait=False: order.append(("drain", card)))
    monkeypatch.setattr(adhoc, "reconcile", lambda run: order.append(("reconcile", run["card"])))
    runs.flush()
    assert order[:3] == [("events", "t_walled"), ("drain", "t_walled"), ("reconcile", "t_walled")]


def test_a_walled_ad_hoc_roles_session_end_removes_its_agent_dir(machine, fed):
    d = walled_run()
    (d / "pi-agent").mkdir()
    (d / "pi-agent" / "auth.json").write_text("{}")
    event_file(d, 1, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit"})
    events.drain(d)
    assert not (d / "pi-agent").exists()


def test_closing_a_pipeline_sessions_tab_removes_only_its_own_agent_dir(machine, monkeypatch):
    import muster.pipeline as pipeline

    d = walled_run(pipeline=True)
    for name in ("pi-agent-2", "pi-agent-3"):
        (d / name).mkdir()
    closed = []
    monkeypatch.setattr(multiplexers, "of", lambda rec: type("Multiplexer", (), {"close_tab": staticmethod(closed.append)}))
    pipeline.close_tabs({"card": "t_walled"}, [{"kind": "pi", "pane": "p2", "settings": str(d / "settings-2.json")}])
    assert closed == ["p2"] and not (d / "pi-agent-2").exists() and (d / "pi-agent-3").exists()


def test_retiring_a_run_removes_every_agent_dir_and_keeps_the_run_dir(machine):
    import muster.cleanup as cleanup

    d = walled_run()
    for name in ("pi-agent-1", "omp-2"):
        (d / name).mkdir()
    with cleanup.run_card_lock("t_walled"):
        cleanup.retired("t_walled", "merged")
    assert not (d / "pi-agent-1").exists() and not (d / "omp-2").exists() and (d / "run.json").is_file()
    assert runs.load("t_walled")["retired"]["archived"] is True


def test_the_flush_takes_a_closed_walled_runs_events(machine, fed):
    d = walled_run(closed=True)  # published: a send-back's revision still reports through files
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    runs.flush()
    assert [event for _, event, _ in fed] == ["stop"]


@pytest.mark.parametrize("agent", [None, "working"])  # the pane's agent is gone, or the pane runs another kind
def test_a_walled_ad_hoc_role_found_gone_loses_its_agent_dir(machine, agent):
    d = walled_run(launched=True, pane="p1")
    (d / "pi-agent").mkdir()
    machine["agent"] = agent
    adhoc.reconcile(runs.load("t_walled"))
    assert not (d / "pi-agent").exists()
    assert [p.name.split("-", 1)[1] for p in runs.pending("t_walled")] == ["session-end.json"]


@pytest.mark.parametrize("kind, files", [("pi", ["settings-2.json"]), ("omp", ["settings-2.json"]),
                                         ("claude", ["settings-2.json", "settings.json"])])
def test_a_walled_pipeline_session_writes_one_agent_dir(machine, monkeypatch, kind, files):
    import muster.pipeline as pipeline
    import muster.roles as roles

    d = walled_run(pipeline=True)
    written = []
    rec = {"kind": kind, "role": "coder", "brief": "b", "settings": str(d / "settings-2.json"), "path": str(d),
           "workspace": "w", "pane": "p", "model": ""}
    monkeypatch.setattr(adhoc, "role_prepare", lambda *args: None)
    monkeypatch.setattr(adhoc, "role_footer", lambda *args: "")
    monkeypatch.setattr(roles, "resolve", lambda run: {})
    monkeypatch.setattr(core, "adapter", lambda name: type("Adapter", (), {
        "write": staticmethod(lambda hook, file, contract, cwd: written.append(Path(file).name)),
        "SESSION_CREDENTIAL": name in ("pi", "omp")}))
    monkeypatch.setattr(launcher, "ensure", lambda rec, save, directory, prepare, hook: prepare(rec, d) and "working")
    with launcher.launch_lock(d):
        pipeline.ensure_sessions(runs.load("t_walled"), {"seq": 2, "sessions": [rec]})
    assert written == files


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_walled_roles_late_prompt_file_leaves_a_question_asked_since_open(machine, kind):
    import muster.decisions as decisions

    d = walled_run(kind, pipeline=True)
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})  # not taken yet
    req = decisions.create("question", "t_walled", wait=None, run={}, questions=[], choices=[])
    events.drain(d)
    assert decisions.load(req["id"])["status"] == "open"
    assert launcher.seen_at(d, hashlib.sha256(b"the brief").hexdigest())  # still delivery evidence


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_prompt_typed_into_a_walled_roles_pane_ends_the_question_asked_before_it(machine, kind):
    import muster.decisions as decisions

    d = walled_run(kind, pipeline=True)
    req = decisions.create("question", "t_walled", wait=None, run={}, questions=[], choices=[])  # the session's own
    typed = (int(req["created_at"] * 1000) + 1) * 1_000_000  # the name's time: the millisecond after the question
    event_file(d, typed, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "I logged in, go on"})
    events.drain(d)
    assert decisions.load(req["id"])["status"] == "stale"


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_forged_prompt_file_leaves_the_pipelines_stop_question_open(machine, monkeypatch, kind):
    import muster.decisions as decisions
    import muster.pipeline as pipeline

    d = walled_run(kind, pipeline=True)
    own = decisions.create("question", "t_walled", held=True, wait=None, run={}, questions=[], choices=[])
    asked = decisions.create("question", "t_walled", wait=None, run={}, questions=[], choices=[])  # the session's
    state = {"request": own["id"]}
    steps.save("t_walled", state)
    later = int(time.time() * 1000 + 60_000) * 1_000_000  # the role names its own file: any time it likes
    event_file(d, later, "prompt", {"hook_event_name": "UserPromptSubmit"})
    events.drain(d)
    assert decisions.load(own["id"])["status"] == "open" and decisions.load(asked["id"])["status"] == "stale"
    monkeypatch.setattr(pipeline, "page", lambda run, state: None)
    assert pipeline.answer(runs.load("t_walled"), state) is False and state["request"] == own["id"]


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_prompt_file_after_a_walled_roles_own_wait_closes_it(machine, kind):
    d = walled_run(kind)
    stored.put("t_walled", "asking")
    stored.wait("t_walled", copy="t_wait1")
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "I logged in, go on"})
    events.drain(d)
    runs.drain("t_walled")  # a role's events are saved by the hook and delivered by the flush
    assert stored.waits("t_walled") == ["done"]


PULLS_RUN = {"card": "t_v", "repo": "o/r", "branch": "feat/x", "base": "main", "worktree": "/wt", "tree_git_dir": "/git"}


def test_verify_judges_what_pulls_names(monkeypatch):
    asked, prs = [], [{"url": "u1", "state": "OPEN", "headRefOid": "h1", "baseRefName": "main", "isDraft": False},
                      {"url": "u0", "state": "CLOSED", "headRefOid": "h0", "baseRefName": "main", "isDraft": False}]
    monkeypatch.setattr(core, "run", lambda argv, env=None, **_: "h1\n" if "rev-parse" in argv else "")
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: asked.append((repo, branch, env)) or prs)
    assert adhoc.verify(PULLS_RUN) == (prs[0], None)
    assert asked == [("o/r", "feat/x", None)]


def test_ended_is_the_last_close_of_what_pulls_names(monkeypatch):
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [
        {"state": "MERGED", "closedAt": "2026-12-01T00:00:00Z"}, {"state": "CLOSED", "closedAt": "2026-12-02T00:00:00Z"}])
    assert adhoc.ended(PULLS_RUN) == 1796169600  # 2026-12-02T00:00:00Z
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: [{"state": "OPEN", "closedAt": None}])
    assert adhoc.ended(PULLS_RUN) is None


OLD = {k: v for k, v in RUN.items() if k not in ("role", "verify", "tree_git_dir", "git_dir", "git_pointer")}  # a run with no role


def test_the_flush_skips_the_record_of_a_run_with_no_role(machine, run1):
    core.save_json(run1 / "run.json", OLD)
    runs.enqueue(CARD, "stop", "the agent is idle")
    runs.flush()
    assert len(files(run1, "outbox")) == 1


def test_recover_refuses_a_run_with_no_role(machine, run1, capsys):
    core.save_json(run1 / "run.json", OLD)
    assert recover(CARD) == 1
    assert "a run with no role is not resumed" in capsys.readouterr().err


def test_a_launch_failure_of_a_run_at_work_blocks_it_and_a_second_one_keeps_the_kind(machine, run1):
    launcher.report_failure(CARD, "agent", core.LaunchError("no window"))
    assert states.blocked(CARD)["kind"] == "capability" and "no window" in states.blocked(CARD)["text"]
    assert launcher.recoverable(CARD) == "blocked"
    launcher.report_failure(CARD, "agent", core.LaunchError("no pane"))
    again = states.blocked(CARD)
    assert again["kind"] == "capability" and again["text"].startswith("Recovery failed again. ") and "no pane" in again["text"]


def test_a_launch_failure_on_a_card_with_no_run_writes_nothing(machine):
    launcher.report_failure("t_intake", "agent", core.LaunchError("no window"))
    assert machine["calls"] == []
    assert not runs.run_dir("t_intake").exists()


def test_recover_clears_the_block_of_a_run_at_work(machine, clone, srt):
    card = launch(clone)["card"]
    launcher.report_failure(card, "agent", core.LaunchError("no window"))
    assert states.standing(card) == "blocked"
    assert recover(card) == 0
    assert states.blocked(card) is None and states.standing(card) == "active"


def test_a_branch_is_held_by_a_sandboxed_run_until_it_is_gone(machine, run1):
    stored.put(CARD, "finished")
    assert adhoc.branch_holder("O/R", "fix/x") == CARD and adhoc.branch_holder("o/r", "fix/y") is None
    stored.put(CARD, "gone")
    assert adhoc.branch_holder("o/r", "fix/x") is None
    core.save_json(run1 / "run.json", OLD)  # the old builder's record: its card is still ready
    assert adhoc.branch_holder("o/r", "fix/x") is None
    assert machine["calls"] == []


@pytest.mark.parametrize("event", ["prompt", "notification", "stop", "idle", "stalled", "session-end", "ended"])
def test_an_event_of_a_run_with_no_stored_state_is_not_served(machine, run1, event):
    core.save_json(run1 / "run.json", OLD)
    before = {p: p.read_bytes() for p in run1.rglob("*") if p.is_file()}
    assert adhoc.deliver(runs.load(CARD), {"event": event, "detail": "d", "key": "k"}) is None
    assert machine["calls"] == [] and {p: p.read_bytes() for p in run1.rglob("*") if p.is_file()} == before


def test_a_flush_carries_each_record_that_is_not_sandboxed_once(machine, monkeypatch):
    monkeypatch.setattr(track, "sweep", lambda now=None: None)  # not the subject: it reads GitHub
    base = {"repo": "o/r", "branch": "feat/old", "launch": {"clone": "/c", "branch": "feat/old", "base": "main", "path": "/w"}}
    core.save_json(runs.run_dir("t_0000b001") / "run.json", {"card": "t_0000b001", **base})  # the old builder's
    for card, branch in (("t_0000fa02", "feat/old"), ("t_0000fa03", "feat/y")):
        core.save_json(runs.run_dir(card) / "run.json",
                       {"card": card, **base, "branch": branch, "kind": track.KIND, "worktree": "/w"})
    stored.old_card("t_0000b001", "archived")
    stored.old_card("t_0000fa02", "archived")
    stored.old_card("t_0000fa03", "ready")
    runs.flush()
    for card in ("t_0000b001", "t_0000fa02"):
        assert runs.load(card)["retired"]["reason"] == "archived by hand" and runs.load(card)["retired"]["archived"]
    assert runs.load("t_0000fa03")["carried"] is True and "retired" not in runs.load("t_0000fa03")
    ids = ("t_0000b001", "t_0000fa02", "t_0000fa03")
    assert [c for c in ids if not status.over(c, runs.load(c))] == ["t_0000fa03"]
    monkeypatch.setattr(carries, "left", lambda card: pytest.fail("an old card was read twice"))
    runs.flush()


@pytest.mark.parametrize("state", ["merged", "live", "not-released", "gone"])
def test_flush_skips_looks_for_a_merged_run(machine, run1, monkeypatch, state):
    from muster import conflicts

    core.save_json(run1 / "run.json", {**runs.load(CARD), "closed": True})
    stored.put(CARD, state)
    looks = []
    monkeypatch.setattr(adhoc, "revised", lambda run: looks.append("revision"))
    monkeypatch.setattr(conflicts, "notice", lambda run: looks.append("conflicts"))
    monkeypatch.setattr(states, "sweep", lambda: None)
    monkeypatch.setattr(states, "check", lambda *args, **kwargs: None)
    runs.flush()
    stored.put(CARD, "working")
    assert looks == []


def test_flush_shares_requests_and_observed_closed_pr(machine, run1, monkeypatch):
    from muster import conflicts

    core.save_json(run1 / "run.json", {**runs.load(CARD), "closed": True})
    calls = []
    monkeypatch.setattr(states, "outside", lambda card: [{"state": "CLOSED"}])
    monkeypatch.setattr(adhoc, "revised", lambda *args: calls.append("revision"))
    monkeypatch.setattr(conflicts, "notice", lambda *args: calls.append("conflicts"))
    runs.flush()
    assert calls == []


def test_flush_shares_requests_for_closed_runs_and_keeps_unknown_prs(machine, run1, monkeypatch):
    from muster import conflicts

    for card in (CARD, "t_run2", "t_run3"):
        core.save_json(runs.run_dir(card) / "run.json", {**runs.load(CARD), "card": card, "closed": True})
    calls, groups = [], []
    monkeypatch.setattr(states, "outside", lambda card: None)
    monkeypatch.setattr(states, "grouped", lambda **kwargs: groups.append(True) or {})
    monkeypatch.setattr(states, "sweep", lambda: None)
    monkeypatch.setattr(adhoc, "revised", lambda run, requests, prs: calls.append((run["card"], requests)))
    monkeypatch.setattr(conflicts, "notice", lambda run, prs: None)
    monkeypatch.setattr(states, "check", lambda *args, **kwargs: None)
    runs.flush()
    assert groups == [True]
    assert calls == [(card, []) for card in (CARD, "t_run2", "t_run3")]


def test_revised_does_not_read_requests_when_given_empty_list(revised, monkeypatch):
    monkeypatch.setattr(decisions, "for_run_card", lambda *args: pytest.fail("unexpected request scan"))
    adhoc.revised(runs.load(CARD), [])


def test_conflicts_does_not_read_pull_requests_when_given_empty_list(revised, monkeypatch):
    from muster import conflicts

    monkeypatch.setattr(pulls, "of_branch", lambda *args, **kwargs: pytest.fail("unexpected PR read"))
    conflicts.notice(runs.load(CARD), [])


def test_revised_uses_grouped_waits_during_stall(revised, monkeypatch):
    requests = states.grouped()[CARD]
    monkeypatch.setattr(adhoc, "branch_heads", lambda run: ([], "old", "old"))
    monkeypatch.setattr(states, "standing", lambda card: "ended")
    monkeypatch.setattr(decisions, "wait", lambda card: pytest.fail("unexpected wait scan"))
    revised["agent"] = "idle"
    adhoc.revised(runs.load(CARD), requests)


def test_flush_skips_closed_own_pr_even_when_newer_pr_is_open(machine, run1, monkeypatch):
    from muster import conflicts, release

    core.save_json(run1 / "run.json", {**runs.load(CARD), "closed": True})
    monkeypatch.setattr(states, "outside", lambda card: [PR | {"state": "CLOSED"}, PR | {"url": "other"}])
    monkeypatch.setattr(release, "pr_of", lambda card, run: PR["url"])
    calls = []
    monkeypatch.setattr(adhoc, "revised", lambda *args: calls.append("revision"))
    monkeypatch.setattr(conflicts, "notice", lambda *args: calls.append("conflicts"))
    runs.flush()
    assert calls == []


def test_flush_reads_own_pr_when_outside_was_throttled(machine, run1, monkeypatch):
    from muster import conflicts, release

    core.save_json(run1 / "run.json", {**runs.load(CARD), "closed": True})
    monkeypatch.setattr(states, "outside", lambda card: None)
    monkeypatch.setattr(release, "pr_of", lambda card, run: PR["url"])
    reads, looks = [], []
    monkeypatch.setattr(pulls, "of_branch", lambda *args, **kwargs: reads.append(args) or [PR | {"state": "CLOSED"}])
    monkeypatch.setattr(adhoc, "revised", lambda *args: looks.append("revision"))
    monkeypatch.setattr(conflicts, "notice", lambda *args: looks.append("conflicts"))
    runs.flush()
    assert len(reads) == 1 and not looks


def test_verify_reuses_pull_request_list(revised, monkeypatch):
    monkeypatch.setattr(pulls, "of_branch", lambda *args, **kwargs: pytest.fail("unexpected PR read"))
    assert adhoc.verify(runs.load(CARD), [PR])[0] == PR


def test_end_wait_uses_given_empty_requests(machine, run1, monkeypatch):
    monkeypatch.setattr(decisions, "wait", lambda card: pytest.fail("unexpected wait scan"))
    adhoc.end_wait(runs.load(CARD), [])


def test_flush_uses_bot_login_for_pr_read_when_outside_unread(machine, run1, monkeypatch):
    from muster import conflicts, release

    core.save_json(run1 / "run.json", {**runs.load(CARD), "closed": True})
    monkeypatch.setattr(states, "outside", lambda card: None)
    monkeypatch.setattr(release, "pr_of", lambda card, run: PR["url"])
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH_CONFIG_DIR": "bot"})
    reads = []
    monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: reads.append(env) or [PR])
    monkeypatch.setattr(adhoc, "revised", lambda *args: None)
    monkeypatch.setattr(conflicts, "notice", lambda *args: None)
    runs.flush()
    assert reads == [{"GH_CONFIG_DIR": "bot"}]


def test_stall_rechecks_wait_created_after_snapshot(revised, monkeypatch):
    requests = states.grouped(waits=True)[CARD]
    sent = next(iter(sendback.delivered(requests)))
    wait = decisions.create(decisions.WAIT, CARD, opened="asked", detail="waiting", key="wait", title="Waiting")
    core.save_json(runs.run_dir(CARD) / "idle.json", {"request": sent["id"], "seq": 1, "since": 0, "nudged": False})
    monkeypatch.setattr(states, "standing", lambda card: "ended")
    monkeypatch.setattr(adhoc, "ended", lambda run: None)
    queued = []
    monkeypatch.setattr(runs, "enqueue", lambda *args, **kwargs: queued.append(args))
    adhoc.stall(runs.load(CARD), sent, {"state_change_seq": 1}, requests)
    decisions.transition(wait["id"], ("open",), "done", outcome="test")
    assert queued == []
