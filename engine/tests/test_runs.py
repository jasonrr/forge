"""runs: an ad-hoc run's hooks become verified, saved, acked kanban events; a turn end is not success."""

import argparse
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
import muster.hermes_private as hermes_private
import muster.intake as intake
import muster.launcher as launcher
import muster.multiplexers as multiplexers
import muster.progress as progress
import muster.publish as publish
import muster.pulls as pulls
import muster.runs as runs
import muster.sandbox as sandbox
import muster.states as states
from tests import steps, stored
from tests.fake_herdr import World

CARD = "t_run1"
RUN = {"card": CARD, "repo": "o/r", "clone": "/clone", "branch": "fix/x", "base": "main", "title": "T",
       "workspace": "w_1", "worktree": "/wt", "pane": "w_1:p2", "launched": True,
       "role": "coder", "verify": "pytest -q", "tree_git_dir": "/clone/.git/worktrees/wt", "git_dir": "/clone/.git",
       "git_pointer": ""}
PR = {"url": "https://github.com/o/r/pull/7", "state": "OPEN", "headRefOid": "abc", "baseRefName": "main",
      "isDraft": False}


@pytest.fixture
def board(tmp_path, monkeypatch):
    """hermes, git, gh and herdr as the run sees them; hermes moves follow tests/test_kanban_contract.py."""
    state = {"cards": {}, "blocks": {}, "keys": {}, "calls": [], "fail": {}, "down": False, "mode": "notify+wake", "modes": {}, "events": {},
             "seq": 0, "cursor": 0, "head": "abc", "dirty": "", "prs": [], "gh_fail": 0, "agent": "working", "agent_seq": 1,
             "created_at": {}, "kinds": {}, "comments": {}, "bodies": {}}
    monkeypatch.setattr(runs, "last_event", lambda card: state["events"].get(card, 0))
    monkeypatch.setattr(launcher, "block_kind", lambda card: state["kinds"].get(card))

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
            assert argv[argv.index("--head") + 1] == "fix/x" and argv[argv.index("--state") + 1] == "all"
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
        assert argv[:4] == ["hermes", "kanban", "--board", "muster"], argv
        verb, cards = argv[4], state["cards"]
        if state["down"]:
            raise core.CommandError("hermes kanban --board: exit 1\ndatabase is locked")
        if state["fail"].get(verb):
            state["fail"][verb] -= 1
            raise core.CommandError(f"hermes kanban --board: exit 1\n{verb} failed")
        if verb == "show":  # as the real CLI (test_kanban_contract): the body and every comment, whole
            return json.dumps({"task": {"id": argv[5], "status": cards[argv[5]], "body": state["bodies"].get(argv[5])},
                               "comments": [{"author": "default", "body": b} for b in state["comments"].get(argv[5], [])]})
        if verb == "notify-list":
            if cards[argv[5]] == "archived" or state.get("no_subs"):
                return "[]"  # the notifier drops a card's subscriptions on archive
            return json.dumps([{"chat_id": "4242", "user_id": "4242", "chat_type": "dm", "notifier_profile": "default", "platform": "telegram",
                                "delivery_mode": state["modes"].get(argv[5], "notify+wake"),
                                "last_event_id": state["cursor"], "last_ping_event_id": state["cursor"]}])
        if verb == "create":
            key = argv[argv.index("--idempotency-key") + 1]
            card = state["keys"].setdefault(key, f"t_wait{len(state['keys']) + 1}")
            state["created_at"].setdefault(card, int(time.time()))
            cards.setdefault(card, "ready")
            state["bodies"].setdefault(card, argv[argv.index("--body") + 1])
            return json.dumps({"id": card, "status": cards[card], "created_at": state["created_at"][card]})
        if verb == "comment":
            text = argv[-1]  # `comment -- <card> <text>`, or the launch's links comment without "--"
            state["comments"].setdefault(argv[-2], []).append(text)
            return ""
        if verb == "notify-subscribe":
            state["mode"] = state["modes"][argv[5]] = argv[argv.index("--delivery-mode") + 1]
            return ""
        # unblock: only a recover, once, of a launch-failure block (see the contract test)
        assert verb in ("block", "archive", "complete", "unblock"), argv
        card = argv[-2] if verb == "block" else argv[5]  # block ... [--] <card> <reason>
        allowed = {"block": ("ready",), "archive": ("ready", "blocked", "done"), "complete": ("ready", "blocked"),
                   "unblock": ("blocked",)}
        if cards[card] not in allowed[verb]:
            raise core.CommandError(f"hermes kanban --board: exit 1\ncannot {verb} {card}")
        if verb == "block":
            state["blocks"][card] = state["blocks"].get(card, 0) + 1
            state["kinds"][card] = argv[6]
            state["comments"].setdefault(card, []).append(f"BLOCKED: {argv[-1]}")  # as the real CLI (the contract test)
        if verb in ("block", "complete"):
            state["seq"] += 1
            state["events"][card] = state["seq"]
        cards[card] = {"block": "blocked", "archive": "archived", "complete": "done", "unblock": "ready"}[verb]
        return ""
    monkeypatch.setattr(core, "run", fake_run)
    monkeypatch.setattr(hermes_private, "task_rows", lambda db: board_rows(state))
    return state


def board_rows(state):
    """hermes_private.task_rows over the fake board: (id, title, status, key, block kind) of each card not archived."""
    keys = {card: key for key, card in state["keys"].items()}
    return [(c, c, s, keys.get(c), state["kinds"].get(c)) for c, s in state["cards"].items() if s != "archived"]


def board_database(state, monkeypatch):
    """states.board as Hermes's reads it: one read of the board database, no command (conftest's FakeBoard runs kanban
    show for each card, which a real flush never does)."""
    monkeypatch.setattr(states, "board", lambda: {c: {"id": c, "status": s, "block_kind": state["kinds"].get(c)}
                                                  for c, s in state["cards"].items() if s != "archived"})


@pytest.fixture
def run1(board, monkeypatch):
    """A launched coder run. Its verify command passes; what muster stages and publishes is not run (tests/test_publish.py)."""
    for name in ("stage", "exclude_untracked", "publish"):
        monkeypatch.setattr(publish, name, lambda run: None)
    monkeypatch.setattr(sandbox, "run", lambda *args: "")
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "state": {"name": "working", "since": time.time(), "count": 0, "next": None}, "carried": True})
    board["cards"][CARD] = "ready"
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


def calls(state, verb):
    return [c for c in state["calls"] if c[:2] == ["hermes", "kanban"] and c[4] == verb]


def block_text(state, card):
    return next(c[-1] for c in calls(state, "block") if c[-2] == card)


def files(run_dir, box):
    return sorted(p.name for p in (run_dir / box).glob("*.json"))


def test_blocked_an_ask_opens_one_subscribed_wait_card_and_waits_for_the_gateway_ack(board, run1, monkeypatch, capsys):
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert board["cards"] == {CARD: "ready", "t_wait1": "blocked"}
    assert block_text(board, "t_wait1") == "Claude needs your permission"
    assert [c[5] for c in calls(board, "notify-subscribe")] == ["t_wait1"]
    body = calls(board, "create")[0]
    assert "| branch fix/x |" in body[body.index("--body") + 1] and core.PROVENANCE in body[body.index("--body") + 1]
    assert files(run1, "outbox") == [] and len(files(run1, "sent")) == 1
    runs.drain(CARD)  # the gateway has not pinged yet
    assert len(files(run1, "sent")) == 1
    board["cursor"] = board["seq"]
    runs.drain(CARD)
    assert files(run1, "sent") == []
    assert capsys.readouterr().out == ""


def test_a_turn_end_without_a_pull_request_is_not_success_and_pages_no_one(board, run1, monkeypatch):
    """A turn also ends while background work runs (issue #15): only the flush's idle page follows."""
    told(monkeypatch, "stop", last_assistant_message="I think I am done.")
    assert board["cards"] == {CARD: "ready"} and calls(board, "complete") == []
    assert calls(board, "block") == [] and files(run1, "outbox") == [] and files(run1, "sent") == []


@pytest.mark.parametrize("change", [
    {"head": "def"}, {"dirty": " M a.py\n"}, {"prs": [PR | {"isDraft": True}]},
    {"prs": [PR | {"baseRefName": "dev"}]}, {"prs": [PR, PR | {"url": "https://github.com/o/r/pull/8"}]},
    {"prs": [PR | {"state": "CLOSED"}]},
], ids=["unpushed", "dirty", "draft", "wrong-base", "two-prs", "closed-unmerged"])
def test_each_unfinished_pr_shape_is_not_success(board, run1, monkeypatch, change):
    board.update({"prs": [PR]} | change)
    told(monkeypatch, "stop")
    assert board["cards"] == {CARD: "ready"} and calls(board, "complete") == []


def test_a_merged_pr_completes_the_run_card_as_merged(board, run1):
    board["prs"] = [PR | {"state": "MERGED"}]
    adhoc.complete(runs.load(CARD), board["prs"][0])
    assert board["cards"][CARD] == "done"
    # Merged is what gh said; deployed or live is not, so the summary does not claim it.
    assert calls(board, "complete")[0][7] == f"Merged: {PR['url']} (not checked live)"


def test_a_verified_pr_completes_the_run_card_with_run_pr_pane_links(board, run1, monkeypatch):
    told(monkeypatch, "notification", message="Claude needs your permission")
    stored.put(CARD, "working")
    board["prs"] = [PR]
    told(monkeypatch, "stop")
    assert board["cards"] == {CARD: "done", "t_wait1": "archived"}
    [complete] = calls(board, "complete")
    assert complete[5:7] == [CARD, "--summary"]
    assert complete[7] == progress.opened(PR["url"])
    assert decisions.wait(CARD) is None


def moves(state, card):
    """The card's kanban moves in order, a subscription as its delivery mode."""
    return [c[c.index("--delivery-mode") + 1] if c[4] == "notify-subscribe" else c[4] for c in state["calls"]
            if c[:2] == ["hermes", "kanban"] and c[4] in ("notify-subscribe", "complete", "block") and card in c]


@pytest.mark.parametrize("state, want", [("OPEN", ["wake", "complete"]), ("MERGED", ["complete"])])
def test_an_open_pr_completes_the_run_card_without_a_ping(board, run1, state, want):
    """"PR opened · is reviewing" would stay in the thread after the decision card; "Merged" is no review notice."""
    board["prs"] = [PR | {"state": state}]
    adhoc.complete(runs.load(CARD), board["prs"][0])
    assert moves(board, CARD) == want


def test_a_session_end_block_after_a_wake_run_card_pings_again(board, run1, monkeypatch):
    board["modes"][CARD] = "wake"  # a completion that switched the run card, then failed
    told(monkeypatch, "session-end", reason="logout")
    assert moves(board, CARD) == ["notify+wake", "block"]


@pytest.mark.parametrize("mode, cursor, ping, want", [
    ("wake", 5, 0, True), ("wake", 4, 0, False), ("notify+wake", 5, 0, False), ("notify+wake", 5, 5, True)])
def test_a_wake_subscription_is_acked_without_a_ping(monkeypatch, mode, cursor, ping, want):
    monkeypatch.setattr(runs, "last_event", lambda card: 5)
    monkeypatch.setattr(core, "kanban", lambda *argv: json.dumps(
        [{"delivery_mode": mode, "last_event_id": cursor, "last_ping_event_id": ping}]))
    assert runs.acked(CARD) is want


def test_duplicate_delivery_completes_once(board, run1, monkeypatch):
    board["prs"] = [PR]
    told(monkeypatch, "stop")
    told(monkeypatch, "stop")
    told(monkeypatch, "session-end", reason="logout")
    runs.drain(CARD)
    assert len(calls(board, "complete")) == 1 and calls(board, "block") == []
    assert files(run1, "outbox") == []


def test_a_kill_after_the_move_before_the_record_redelivers_without_a_second_move(board, run1, monkeypatch):
    board["prs"] = [PR]
    real, killed = core.save_json, []

    def save_json(path, data):
        if path.parent.name == "sent" and not killed:
            killed.append(path)
            raise KeyboardInterrupt  # the process dies between the kanban move and its record
        real(path, data)
    monkeypatch.setattr(core, "save_json", save_json)
    runs.enqueue(CARD, "stop", "")
    with pytest.raises(KeyboardInterrupt):
        runs.drain(CARD)
    assert board["cards"][CARD] == "done" and len(files(run1, "outbox")) == 1
    runs.drain(CARD)
    assert len(calls(board, "complete")) == 1
    assert files(run1, "outbox") == [] and len(files(run1, "sent")) == 1  # the completion's ack is still owed
    board["cursor"] = board["seq"]
    runs.drain(CARD)
    assert files(run1, "sent") == []


def test_unknown_fails_closed_and_is_retried(board, run1, monkeypatch):
    board.update(prs=[PR], gh_fail=1)
    told(monkeypatch, "stop")
    assert board["cards"] == {CARD: "ready"} and calls(board, "complete") == []
    [saved] = (run1 / "outbox").glob("*.json")
    assert "HTTP 502" in json.loads(saved.read_text())["error"]
    runs.drain(CARD)
    assert board["cards"][CARD] == "done"


def test_crash_restart_a_saved_event_survives_a_kanban_outage(board, run1, monkeypatch):
    board["down"] = True
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert len(files(run1, "outbox")) == 1 and board["cards"] == {CARD: "ready"}
    board["down"] = False
    runs.drain(CARD)  # a fresh process: everything it needs is on disk
    assert board["cards"]["t_wait1"] == "blocked" and files(run1, "outbox") == []


def test_a_prompt_with_nothing_open_writes_nothing(board, run1, monkeypatch):
    assert fire(monkeypatch, "prompt") == 0
    assert board["calls"] == [] and not (run1 / "outbox").exists()


def test_a_prompt_closes_the_open_wait_silently_and_the_archive_acks_it(board, run1, monkeypatch):
    told(monkeypatch, "notification", message="Claude needs your permission")
    told(monkeypatch, "prompt")
    assert board["cards"]["t_wait1"] == "archived" and decisions.wait(CARD) is None
    assert files(run1, "sent") == [] and board["blocks"] == {"t_wait1": 1}


def test_session_end_without_a_pr_blocks_the_run_card_once_and_clear_does_nothing(board, run1, monkeypatch):
    fire(monkeypatch, "session-end", reason="clear")
    assert board["calls"] == []
    told(monkeypatch, "notification", message="Claude needs your permission")
    told(monkeypatch, "session-end", reason="logout")
    told(monkeypatch, "session-end", reason="logout")
    assert board["cards"] == {CARD: "blocked", "t_wait1": "archived"}
    assert board["blocks"][CARD] == 1
    assert block_text(board, CARD) == ("The agent's session ended without a finished pull request: there is no open pull request yet.")


def test_a_wait_left_without_its_card_by_a_killed_hook_gets_it_with_the_next_wait(board, run1, monkeypatch):
    stored.wait(CARD)  # made, then killed before its card was posted
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert board["cards"]["t_wait1"] == "blocked" and decisions.wait(CARD)["card"] == "t_wait1"


def test_the_hook_never_raises_or_prints(board, run1, monkeypatch, capsys):
    assert fire(monkeypatch, "stop", raw="not json") == 0
    assert fire(monkeypatch, "stop", raw="[1]", card="t_nope") == 0
    monkeypatch.setattr(events, "enqueue", lambda *args: 1 / 0)
    assert fire(monkeypatch, "notification") == 0
    assert capsys.readouterr().out == ""
    log = runs.log_path().read_text()
    assert "t_nope hook stop: no run t_nope" in log and "division by zero" in log


def test_an_unacked_event_is_logged_once_after_15_minutes(board, run1, monkeypatch):
    told(monkeypatch, "notification", message="Claude needs your permission")
    [path] = (run1 / "sent").glob("*.json")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"moved_at": int(time.time()) - 16 * 60}))
    runs.drain(CARD)
    runs.drain(CARD)
    assert runs.log_path().read_text().count("has not acked card t_wait1 after 15 min") == 1


def test_a_held_lock_leaves_the_event_for_the_flush(board, run1, monkeypatch):
    with open(run1 / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert fire(monkeypatch, "notification", message="m") == 0
    assert len(files(run1, "outbox")) == 1 and calls(board, "create") == []
    runs.flush()
    assert board["cards"]["t_wait1"] == "blocked" and files(run1, "outbox") == []


def test_a_prompt_behind_an_undelivered_wait_is_delivered_after_it(board, run1, monkeypatch):
    board["fail"]["create"] = 2
    told(monkeypatch, "notification", message="Claude needs your permission")
    told(monkeypatch, "prompt")  # the wait fails again: the prompt waits behind it, not run first
    assert len(files(run1, "outbox")) == 2 and board["cards"] == {CARD: "ready"}
    runs.drain(CARD)
    assert board["cards"]["t_wait1"] == "archived" and decisions.wait(CARD) is None
    assert files(run1, "outbox") == []


# flush: the backstop for a hook that never ran, and the page for an agent that stopped unfinished


def test_missed_callback_an_idle_pane_with_a_finished_pr_completes_on_flush(board, run1, monkeypatch):
    board_database(board, monkeypatch)
    board.update(agent="idle", prs=[PR])
    runs.flush()
    assert board["cards"][CARD] == "done"
    assert json.loads((run1 / "run.json").read_text()).get("closed") is None  # its ack is still owed
    board["cursor"] = board["seq"]
    runs.flush()
    assert json.loads((run1 / "run.json").read_text())["closed"] is True
    board["calls"].clear()
    runs.flush()
    assert board["calls"] == []  # a closed run costs nothing


def test_an_idle_pane_without_a_pr_pages_once_after_ten_minutes(board, run1, monkeypatch):
    board["agent"] = "idle"
    runs.flush()
    runs.flush()
    assert board["cards"] == {CARD: "ready"} and calls(board, "block") == []
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()
    runs.flush()
    assert board["cards"] == {CARD: "ready", "t_wait1": "blocked"} and board["blocks"] == {"t_wait1": 1}
    assert block_text(board, "t_wait1") == ("The agent has been idle for 10 minutes and is not finished: "
                                            "there is no open pull request yet.")
    told(monkeypatch, "prompt", prompt="ok")  # the human closed the page; the agent is still idle: it is not paged again
    runs.flush()
    runs.flush()
    assert board["cards"] == {CARD: "ready", "t_wait1": "archived"} and board["blocks"] == {"t_wait1": 1}


def test_an_agent_that_moves_restarts_the_idle_clock(board, run1):
    board["agent"] = "idle"
    runs.flush()
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    board["agent_seq"] = 2  # it worked and went idle again between flushes
    runs.flush()
    assert calls(board, "block") == [] and json.loads(idle.read_text())["seq"] == 2
    board["agent"] = "working"
    runs.flush()
    assert not idle.exists()


def test_an_old_pull_request_of_a_reused_branch_name_does_not_hold_the_idle_page(board, run1):
    """Only a pull request that closed this run's own page holds the next one (issue #504: a branch name comes back)."""
    board.update(agent="idle", prs=[PR | {"state": "MERGED", "headRefOid": "old", "closedAt": "2026-01-01T00:00:00Z"}])
    runs.flush()
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()
    runs.flush()
    assert board["cards"] == {CARD: "ready", "t_wait1": "blocked"} and board["blocks"] == {"t_wait1": 1}


def test_an_archived_runs_ended_pull_request_keeps_its_revision_clock(board, run1):
    """The clock file of a sent-back run says that its agent was nudged: an archived run card keeps it."""
    board["cards"][CARD] = "archived"
    stored.put(CARD, "gone")
    clock = {"request": "d1", "seq": 1, "since": 1, "nudged": True, "delivered": True, "paged": False}
    core.save_json(run1 / "idle.json", clock)
    runs.enqueue(CARD, "ended", "the pull request was merged or closed")
    runs.drain(CARD)
    assert files(run1, "outbox") == [] and json.loads((run1 / "idle.json").read_text()) == clock


def test_missed_callback_a_gone_pane_blocks_the_run_card(board, run1):
    board["agent"] = None
    runs.flush()
    assert board["cards"] == {CARD: "blocked"}
    assert block_text(board, CARD) == ("The agent's session ended without a finished pull request: there is no open pull request yet.")


def test_missed_callback_a_dialog_opens_a_wait(board, run1):
    board["agent"] = "blocked"
    runs.flush()
    runs.flush()
    assert board["blocks"] == {"t_wait1": 1}
    assert block_text(board, "t_wait1") == "The agent is waiting on a dialog."


@pytest.mark.parametrize("setup", ["working", "open-wait", "herdr-down", "not-launched", "run_card-blocked"])
def test_nothing_is_enqueued_when_there_is_nothing_to_catch(board, run1, setup):
    board["agent"] = "idle"
    if setup == "working":
        board["agent"] = "working"
    elif setup == "open-wait":
        stored.wait(CARD, copy="t_wait9")
        stored.put(CARD, "asking")
    elif setup == "herdr-down":
        board["agent"] = "herdr-down"
    elif setup == "not-launched":
        core.save_json(run1 / "run.json", {**runs.load(CARD), "launched": False})
        stored.put(CARD, "launching")
    else:
        board["cards"][CARD] = "blocked"
        stored.put(CARD, "asking")
        stored.block(CARD)
    runs.flush()
    reads = [c for c in board["calls"] if c[:1] == ["gh"]]  # an open wait's pull request is read (adhoc.end_wait)
    assert files(run1, "outbox") == [] and len(reads) == (setup == "open-wait")
    assert board["cards"][CARD] in ("ready", "blocked") and len(board["cards"]) == 1


def test_flush_retries_a_failed_event(board, run1, monkeypatch):
    board.update(prs=[PR], gh_fail=1)
    told(monkeypatch, "stop")
    assert board["cards"][CARD] == "ready"
    runs.flush()
    assert board["cards"][CARD] == "done"


# launch: the run is registered and subscribed before any worktree or pane exists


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
def clone(board, tmp_path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Fix the thing.\n")

    base_run = core.run
    world = board["world"] = World(tmp_path)
    world.on_submit = lambda text: None

    def fake_run(argv, env=None, timeout=300):
        if argv[:2] == ["git", "-C"] and argv[3:] == ["remote", "get-url", "origin"]:
            board["calls"].append(argv)
            return f"git@github.com:{board.get('origin', 'o/r')}.git\n"
        if argv[0] == "herdr" or (argv[0] == "git" and argv[3:] != ["rev-parse", "HEAD"]
                                  and "--untracked-files=no" not in argv):
            board["calls"].append(argv)
            return world.handle(argv)
        return base_run(argv, env=env)
    monkeypatch.setattr(core, "run", fake_run)
    return {"brief": brief, "path": tmp_path / "clone"}


def launch(clone, branch="fix/x"):
    return adhoc.launch_run(clone["path"], branch, "Fix the thing", clone["brief"], role="coder", verify="pytest -q")


def test_launch_registers_and_subscribes_before_any_herdr_call(board, clone, srt):
    run = launch(clone)
    card = run["card"]
    verbs = [c[4] if c[:2] == ["hermes", "kanban"] else " ".join(c[:3]) for c in board["calls"]]
    first_herdr = next(i for i, v in enumerate(verbs) if v.startswith("herdr"))
    assert verbs.index("create") < verbs.index("notify-subscribe") < verbs.index("notify-list") < first_herdr
    create = calls(board, "create")[0]
    assert create[create.index("--idempotency-key") + 1] == "run:o/r:fix/x" and create[-1] == "Fix the thing"
    assert core.PROVENANCE in create[create.index("--body") + 1]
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
    [comment] = calls(board, "comment")
    assert comment[5] == card and comment[6].startswith(core.LINKS_PREFIX)
    assert board["cards"][card] == "ready"


def test_launch_without_base_uses_origin_head_and_base_wins_when_given(board, clone, srt):
    board["world"].origin_head = "master"
    run = launch(clone)
    assert run["base"] == run["launch"]["base"] == "master"
    create = next(c for c in board["calls"] if c[:3] == ["herdr", "worktree", "create"])
    assert create[create.index("--base") + 1] == "origin/master"
    other = adhoc.launch_run(clone["path"], "fix/y", "Fix another", clone["brief"], base="develop", role="coder", verify="pytest -q")
    assert other["base"] == "develop"


def test_launch_a_configured_at_base_wins_over_origin_head(board, clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "repos", [f"o/r={clone['path']}@develop"])
    board["world"].origin_head = "master"
    assert launch(clone)["base"] == "develop" and board["world"].set_heads == 0


def test_launch_sets_an_unset_origin_head_from_the_remote_once(board, clone, srt):
    board["world"].origin_head, board["world"].remote_head = None, "master"
    assert launch(clone)["base"] == "master" and board["world"].set_heads == 1


def test_launch_with_no_origin_head_and_no_suffix_starts_from_main_and_records_why(board, clone, srt):
    board["world"].origin_head = None
    run = launch(clone)
    assert run["base"] == "main" and board["world"].set_heads == 1
    assert any("launched from main" in line for line in run["launch"]["evidence"])


def test_launch_settings_hook_the_run_card_including_stop_and_session_end(board, clone, srt):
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
    start = next(c for c in board["calls"] if c[:3] == ["herdr", "agent", "start"])
    assert start[start.index("--settings") + 1] == str(runs.run_dir(card) / "settings.json")


def test_issue_is_refused_for_a_debugger(board, clone):
    with pytest.raises(core.LaunchError, match="--issue goes with --design, --plan, --bug or --role coder: "
                                               "the run whose pull request closes it"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="debugger", issue=12)
    assert calls(board, "create") == []


def test_launch_opens_a_trusted_worktree_and_starts_claude_in_dont_ask_mode(board, clone, srt):
    launch(clone)
    create = next(c for c in board["calls"] if c[:3] == ["herdr", "worktree", "create"])
    assert "--trust-repository" in create
    start = next(c for c in board["calls"] if c[:3] == ["herdr", "agent", "start"])
    assert start[start.index("--permission-mode") + 1] == "dontAsk" and "--settings" in start
    assert "bypassPermissions" not in start and "--dangerously-skip-permissions" not in start


def test_launch_saves_the_settings_kind_and_agent_overrides_it_for_one_run(board, clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_kind", "codex")
    board["world"].kind = "codex"
    assert launch(clone)["launch"]["kind"] == "codex"
    board["world"].kind = "claude"
    run = adhoc.launch_run(clone["path"], "fix/y", "Fix another", clone["brief"], agent="claude", role="coder", verify="pytest -q")
    assert run["launch"]["kind"] == "claude" and config.settings["agent_kind"] == "codex"
    starts = [c for c in board["calls"] if c[:3] == ["herdr", "agent", "start"]]
    assert [c[c.index("--kind") + 1] for c in starts] == ["codex", "claude"]


def test_agent_model_is_the_configured_kinds_and_another_kind_gets_only_model(board, clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_model", "sonnet")  # agent_kind stays "claude"
    board["world"].kind = "codex"
    run = adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], agent="codex", role="coder", verify="pytest -q")
    other = adhoc.launch_run(clone["path"], "fix/y", "Fix another", clone["brief"], model="gpt-x", agent="codex", role="coder", verify="pytest -q")
    assert run["launch"]["model"] == "" and other["launch"]["model"] == "gpt-x"
    first, second = [c[c.index("--") + 1:] for c in board["calls"] if c[:3] == ["herdr", "agent", "start"]]
    assert "-m" not in first
    assert second[second.index("-m") + 1] == "gpt-x"


@pytest.mark.parametrize("multiplexer, match", [("herdr", "herdr multiplexer starts {} itself"), ("orca", "issues/104")])
def test_a_role_on_pi_or_omp_is_refused_on_the_herdr_tui_and_orca_before_any_card(board, clone, monkeypatch, multiplexer, match):
    monkeypatch.setitem(config.settings, "multiplexer", multiplexer)
    for agent in ("pi", "omp"):
        with pytest.raises(core.LaunchError, match=match.format(agent)):
            adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="coder", verify="true", agent=agent)
    assert calls(board, "create") == []


def test_a_bug_on_pi_is_refused_on_the_herdr_tui_before_any_card(board, clone, monkeypatch):
    monkeypatch.setitem(config.settings, "multiplexer", "herdr")
    with pytest.raises(core.LaunchError, match="herdr multiplexer starts pi itself"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="pi", bug="It crashes.")
    assert calls(board, "create") == []


@pytest.mark.parametrize("given", [{"plan": "no-such-plan.md"}, {"design": "no-such-design.md"}])
def test_a_plan_or_design_on_pi_is_refused_on_the_herdr_tui_before_its_file_is_read(board, clone, monkeypatch, given):
    monkeypatch.setitem(config.settings, "multiplexer", "herdr")
    with pytest.raises(core.LaunchError, match="herdr multiplexer starts pi itself"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="pi", **given)
    assert calls(board, "create") == []


@pytest.mark.parametrize("multiplexer, kind, starts", [("herdr-core", "pi", True), ("herdr-core", "omp", True),
                                                ("herdr", "pi", False), ("orca", "omp", False),
                                                ("herdr", "codex", True), ("orca", "claude", True)])
def test_a_labelled_issue_starts_a_sandboxed_run_on_pi_and_omp_only_where_their_roles_run(monkeypatch, multiplexer, kind, starts):
    monkeypatch.setitem(config.settings, "multiplexer", multiplexer)
    monkeypatch.setitem(config.settings, "agent_kind", kind)
    assert (intake.unwalled_reason() is None) is starts


def test_a_role_on_claude_is_not_refused_when_the_setting_names_another_kind(board, clone, monkeypatch):
    monkeypatch.setitem(config.settings, "agent_kind", "codex")
    monkeypatch.setitem(config.settings, "srt_bin", "no-such-srt")
    with pytest.raises(core.LaunchError, match="sandbox runtime"):  # past the kind check, at the next one
        adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="coder", verify="true", agent="claude")


def test_launch_first_prompt_is_native_not_pasted_or_a_read_of_its_file(board, clone, srt):
    card = launch(clone)["card"]
    [start] = [c for c in board["calls"] if c[:3] == ["herdr", "agent", "start"]]
    [submit] = [c for c in board["calls"] if c[:3] == ["herdr", "agent", "prompt"]]
    brief = (runs.run_dir(card) / "brief.md").read_text()
    assert "Execute the authorized task" not in " ".join(start)  # start carries no task
    assert not any(ord(c) < 32 or ord(c) == 127 for c in submit[4])
    assert submit[4].startswith("Execute the authorized task")
    assert json.loads(submit[4].split("Task brief (JSON): ", 1)[1]) == brief
    assert board["calls"].index(start) < board["calls"].index(submit)


def test_a_failed_subscribe_blocks_the_card_and_opens_no_worktree(board, clone, srt):
    board["fail"]["notify-subscribe"] = 1
    with pytest.raises(core.LaunchError, match="launch failed at subscribe"):
        launch(clone)
    assert board["cards"] == {"t_wait1": "blocked"}
    assert [c for c in board["calls"] if c[:1] == ["herdr"]] == []


def test_a_second_launch_on_the_same_branch_is_refused(board, clone, srt):
    launch(clone)
    board["created_at"]["t_wait1"] = 0
    board["calls"].clear()
    with pytest.raises(core.LaunchError, match=r"already has run t_wait1 \(active\)"):
        launch(clone)
    assert [c for c in board["calls"] if c[:1] == ["herdr"]] == []


@pytest.mark.parametrize("branch", ["main", "feature/x", "fix/", "fix/X y"])
def test_a_bad_branch_is_refused_before_any_card(board, clone, srt, branch):
    with pytest.raises(core.LaunchError, match="is not <feat"):
        launch(clone, branch)
    assert board["calls"] == []


def test_the_launch_entry_exits_one_on_a_refused_launch(board, clone, srt, monkeypatch, capsys):
    monkeypatch.setattr(config, "require", lambda: None)
    args = argparse.Namespace(cwd="/c", branch="main", title="t", brief="/b", base="main", model=None, role="coder", verify="pytest -q")
    assert adhoc.launch(args) == 1
    assert "is not <feat" in capsys.readouterr().err


def test_the_launch_entry_prints_the_run_and_defaults_the_model(board, clone, srt, monkeypatch, capsys):
    monkeypatch.setattr(config, "require", lambda: None)
    monkeypatch.setitem(config.settings, "agent_model", "sonnet")
    args = argparse.Namespace(cwd=str(clone["path"]), branch="fix/x", title="T", brief=str(clone["brief"]),
                              base="main", model=None, role="coder", verify="pytest -q")
    assert adhoc.launch(args) == 0
    assert json.loads(capsys.readouterr().out)["launch"]["model"] == "sonnet"


def test_launch_carries_the_pane_env_and_recover_refreshes_it(board, clone, srt, monkeypatch, tmp_path):
    board["world"].start = "none"
    with pytest.raises(core.LaunchError):
        launch(clone)
    env = runs.load("t_wait1")["launch"]["env"]
    assert env == adhoc.role_env("t_wait1") and set(env) > {e for e in launcher.pane_env() if not e.startswith("GH")}
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(tmp_path / "moved"))
    board["world"].start = "ready"
    assert recover("t_wait1") == 0
    assert "HERMES_KANBAN_HOME=" + str(tmp_path / "moved") in runs.load("t_wait1")["launch"]["env"]


@pytest.mark.parametrize("gap", ["no-event-in-the-db", "subscription-gone-on-a-live-card"])
def test_an_ack_that_cannot_be_read_is_not_an_ack(board, run1, monkeypatch, gap):
    told(monkeypatch, "notification", message="Claude needs your permission")
    board["cursor"] = 99
    if gap == "no-event-in-the-db":
        board["events"].clear()
    else:
        board["no_subs"] = True
    runs.drain(CARD)
    assert len(files(run1, "sent")) == 1


def test_a_failed_links_comment_leaves_the_running_pane_unblocked(board, clone, srt):
    board["fail"]["comment"] = 1
    run = launch(clone)
    assert run["launched"] and board["cards"][run["card"]] == "ready"
    assert "links comment failed" in runs.log_path().read_text()


def test_an_unverifiable_stop_does_not_hold_up_a_later_ask(board, run1, monkeypatch):
    board["gh_fail"] = 99
    told(monkeypatch, "stop")
    told(monkeypatch, "notification", message="Claude needs your permission")
    assert board["cards"]["t_wait1"] == "blocked"
    assert [json.loads(p.read_text())["event"] for p in (run1 / "outbox").glob("*.json")] == ["stop"]


def test_a_pane_that_no_longer_runs_claude_ends_the_session(board, run1, monkeypatch):
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["herdr", "agent", "get"]:
            return json.dumps({"result": {"agent": {"agent_status": "unknown"}}})
        return real(argv, timeout=timeout)
    monkeypatch.setattr(core, "run", run)
    runs.flush()
    assert board["cards"] == {CARD: "blocked"}


@pytest.mark.parametrize("shown, after", [("codex", "ready"), ("claude", "blocked")])
def test_reconcile_reads_the_kind_from_the_run_record(board, run1, monkeypatch, shown, after):
    core.save_json(run1 / "run.json", {**RUN, "launch": {"kind": "codex"}})
    stored.put(CARD, "working")
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["herdr", "agent", "get"]:
            return json.dumps({"result": {"agent": {"agent": shown, "agent_status": "working", "state_change_seq": 1}}})
        return real(argv, timeout=timeout)
    monkeypatch.setattr(core, "run", run)
    runs.flush()
    assert board["cards"] == {CARD: after}


def test_queued_prompts_collapse_to_one(board, run1, monkeypatch):
    board["down"] = True
    told(monkeypatch, "notification", message="m")
    for _ in range(5):
        told(monkeypatch, "prompt")
    assert [p.name.split("-", 1)[1] for p in runs.pending(CARD)] == ["notification.json", "prompt.json"]


def test_a_killed_launch_still_blocks_its_card(board, clone, srt, monkeypatch):
    real = core.run

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["herdr", "agent", "start"]:
            raise KeyboardInterrupt
        return real(argv, env=env, timeout=timeout)
    monkeypatch.setattr(core, "run", run)
    with pytest.raises(KeyboardInterrupt):
        launch(clone)
    assert board["cards"] == {"t_wait1": "blocked"}
    assert block_text(board, "t_wait1") == ("The coding agent did not start (the agent step failed). This is setup "
                                            "trouble, not a product decision.\nDetails: KeyboardInterrupt")


def test_a_second_launch_in_the_same_second_is_refused(board, clone, srt):
    launch(clone)  # the fake hands the same card back with the same created_at
    with pytest.raises(core.LaunchError, match="already has run t_wait1"):
        launch(clone)


# recover: resume a failed launch from its record, never sending the brief twice on a guess


def test_an_unconfirmed_brief_blocks_as_unknown_and_recover_needs_a_person_to_resend(board, clone, srt, capsys):
    world = board["world"]
    world.prompt = "lost"
    with pytest.raises(core.LaunchError, match="launch failed at prompt"):
        launch(clone)
    text = block_text(board, "t_wait1")
    assert text.startswith("The coding agent started, but its first prompt may not have arrived. Nothing was resent.")
    assert "did not start" not in text and len(world.submitted) == 1
    assert recover("t_wait1") == 1
    assert "--resend" in capsys.readouterr().err and len(world.submitted) == 1
    assert board["cards"]["t_wait1"] == "blocked" and board["blocks"]["t_wait1"] == 1  # commented, not re-blocked
    assert calls(board, "comment")[-1][6].startswith("Recovery failed again.")
    world.prompt = "working"
    assert recover("t_wait1", resend=True) == 0
    assert len(world.submitted) == 2 and len(world.agents) == 1
    assert board["cards"]["t_wait1"] == "ready" and len(calls(board, "unblock")) == 1
    run = runs.load("t_wait1")
    assert run["launched"] and run["launch"]["prompt"]["state"] == "working" and "resend" not in run["launch"]
    assert recover("t_wait1") == 0  # delivered: nothing more is sent
    assert len(world.submitted) == 2


def test_recover_resumes_a_launch_whose_agent_never_became_ready(board, clone, srt):
    world = board["world"]
    world.start = "blocked"
    with pytest.raises(core.LaunchError):
        launch(clone)
    assert "did not become ready" in block_text(board, "t_wait1") and world.submitted == []
    world.agents["w1:p2"]["agent_status"] = "idle"
    assert recover("t_wait1") == 0
    assert len(world.submitted) == 1 and len(calls(board, "unblock")) == 1
    assert len([c for c in board["calls"] if c[:3] == ["herdr", "agent", "start"]]) == 1


def test_recover_refuses_a_run_with_a_pull_request(board, clone, srt, capsys):
    board["world"].start = "none"
    with pytest.raises(core.LaunchError):
        launch(clone)
    board["prs"] = [PR]
    assert recover("t_wait1") == 1
    assert "already open or merged" in capsys.readouterr().err
    assert board["cards"]["t_wait1"] == "blocked" and not calls(board, "unblock")


def test_recover_refuses_while_another_recover_holds_the_run(board, clone, srt, capsys):
    board["world"].start = "none"
    with pytest.raises(core.LaunchError):
        launch(clone)
    before = len(board["calls"])
    with steps.elsewhere(runs.run_dir("t_wait1")):
        assert recover("t_wait1") == 1
    assert "another launch or recover" in capsys.readouterr().err
    assert board["calls"][before:] == []


def test_recover_refuses_a_session_that_ended_after_its_launch(board, run1, capsys):
    core.kanban("block", "--kind", "needs_input", CARD, "The agent's session ended")
    stored.put(CARD, "asking")
    stored.block(CARD, "needs_input", "The agent's session ended")
    assert recover(CARD) == 1
    assert "only a run at work or one blocked by a launch failure" in capsys.readouterr().err


def test_the_same_branch_in_two_repos_launches_two_agents(board, clone, srt):
    first = launch(clone, "feat/docs")
    board["origin"] = "o/s"
    second = adhoc.launch_run(clone["path"].parent / "other", "feat/docs", "Docs too", clone["brief"], role="coder", verify="pytest -q")
    assert (first["launch"]["name"], second["launch"]["name"]) == ("run-r-docs", "run-s-docs")
    assert second["state"] == "working"


def test_a_long_or_dotted_branch_gets_a_valid_agent_name(board, clone, srt):
    run = launch(clone, "fix/v1.2-a-really-long-branch-name-for-the-agent")
    assert launcher.AGENT_NAME.fullmatch(run["launch"]["name"])


def test_the_run_hook_records_the_submitted_prompt_for_the_launcher(board, run1, monkeypatch):
    fire(monkeypatch, "prompt", prompt="the brief", session_id="s1")
    assert launcher.seen(run1, __import__("hashlib").sha256(b"the brief").hexdigest())
    assert board["calls"] == []  # nothing open, nothing queued: still no kanban call


def test_core_recover_dispatches_to_runs(board, run1, monkeypatch):
    monkeypatch.setattr(config, "require", lambda: None)
    monkeypatch.setattr(core, "board_exists", lambda: None)
    seen = []
    monkeypatch.setattr(adhoc, "recover", lambda card, resend, adopt, state=None: seen.append((card, resend, adopt)) or 0)
    assert intake.recover(argparse.Namespace(card=CARD, resend=True, adopt=False)) == 0
    (runs.run_dir("t_issue") / "outbox").mkdir(parents=True)  # an issue card's hook outbox is not a run
    assert intake.recover(argparse.Namespace(card="t_issue", resend=False, adopt=False)) == 1  # no run.json: nothing to resume
    assert seen == [(CARD, True, False)]


# A file cut short by a crash, or not an event at all, is dropped with a log line: it never wedges the card.


@pytest.mark.parametrize("raw", ['{"ev', "[]", '{"detail": "no event"}'])
def test_an_unreadable_outbox_entry_is_dropped_and_the_next_is_delivered(board, run1, monkeypatch, raw):
    (run1 / "outbox").mkdir()
    (run1 / "outbox" / "1-notification.json").write_text(raw)
    runs.enqueue(CARD, "notification", "Which repo?")
    runs.flush()
    assert board["cards"]["t_wait1"] == "blocked" and files(run1, "outbox") == []
    assert "1-notification.json: unreadable, dropped" in runs.log_path().read_text()


def test_an_unreadable_sent_entry_is_dropped(board, run1):
    (run1 / "sent").mkdir()
    (run1 / "sent" / "1-notification.json").write_text('{"ev')
    runs.flush()
    assert files(run1, "sent") == [] and "unreadable, dropped" in runs.log_path().read_text()


@pytest.mark.parametrize("raw", ['{"se', "[]"])
def test_an_unreadable_idle_file_restarts_the_idle_clock(board, run1, raw):
    board["agent"] = "idle"
    (run1 / "idle.json").write_text(raw)
    runs.flush()
    assert json.loads((run1 / "idle.json").read_text())["seq"] == board["agent_seq"]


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


def test_flush_marks_a_run_closed_only_under_its_launch_lock(board, run1):
    """relaunch saves run.json under launch.lock: a flush must not write over a record saved meanwhile."""
    board.update(agent="idle", prs=[PR])
    runs.flush()
    board["cursor"] = board["seq"]
    with steps.elsewhere(run1):
        runs.flush()
    assert json.loads((run1 / "run.json").read_text()).get("closed") is None
    assert "another launch or recover" in runs.log_path().read_text()
    runs.flush()
    assert json.loads((run1 / "run.json").read_text())["closed"] is True


def test_an_approval_request_of_a_run_is_denied(board, run1, monkeypatch, capsys):
    told(monkeypatch, "notification", message="", tool_name="AskUserQuestion",
         tool_input={"questions": [{"question": "Approve?", "header": "Approval", "options": []}]})
    decision = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny" and decision["permissionDecisionReason"] == events.NO_APPROVAL
    assert "t_wait1" not in board["cards"] and files(run1, "outbox") == []


# -- re-review after a send-back (#17 task 7) ------------------------------------------------------

import muster.decisions as decisions  # noqa: E402


def sent_back(run_card, head, cycle=1, build=None):
    """A delivered send-back (a feedback request done with "Sent ✓") that reviewed `head`: a revision is due."""
    rid = decisions.create("feedback", run_card, head=head, cycle=cycle)["id"]
    decisions.transition(rid, ("open",), "done", outcome="Sent ✓")
    progress.touch(run_card, "launched")  # makes the activity folder
    progress.touch(run_card, "revision")
    if states.name_of(run_card) in ("finished", "recommended"):
        stored.put(run_card, "revising")
    return rid


@pytest.fixture
def revised(board, run1, tmp_path):
    """A done coder run whose worktree exists, its first review at head 'old', and its PR pushed at 'abc'."""
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "worktree": str(tmp_path)})
    stored.put(CARD, "revising")
    board["cards"][CARD] = "done"
    board["prs"] = [PR]
    sent_back(CARD, "old")
    return board


def review_cards(board):
    return {c: s for c, s in board["cards"].items() if c != CARD}


def test_a_revised_pull_request_after_a_send_back_makes_a_ready_for_re_review_card(revised, monkeypatch):
    open_build = decisions.create("build", CARD, head="old")["id"]
    told(monkeypatch, "stop")
    assert review_cards(revised) == {"t_wait1": "done"}
    create = calls(revised, "create")[0]
    assert create[create.index("--idempotency-key") + 1] == f"review:{CARD}:abc"
    assert create[-1] == "T: PR #7 revised" and create[create.index("--created-by") + 1] == "muster"
    body = create[create.index("--body") + 1]
    assert CARD in body and PR["url"] in body and "abc" in body and "cycle 2" in body and core.PROVENANCE in body
    assert [c[5:] for c in calls(revised, "complete")] == [["t_wait1", "--summary",
                                                           f"🔍 PR #7 updated · Coordinator is re-reviewing it. Nothing "
                                                           f"to decide yet; nothing is merged or deployed. {PR['url']}"]]
    assert revised["modes"]["t_wait1"] == "wake"  # no ping: the status message says the re-review started
    assert revised["cards"][CARD] == "done" and calls(revised, "block") == [] and revised["comments"] == {}
    assert decisions.load(open_build)["status"] == "stale"
    assert [json.loads(p.read_text())["ack"] for p in runs.sent(CARD)] == ["t_wait1"]


def test_the_same_head_never_notifies_twice(revised, monkeypatch):
    for _ in range(3):
        told(monkeypatch, "stop")
        runs.flush()
    # the move to finished posts the card, and each later post finds it by its key
    assert {c[c.index("--idempotency-key") + 1] for c in calls(revised, "create")} == {f"review:{CARD}:abc"}
    assert len(calls(revised, "complete")) == 1 and review_cards(revised) == {"t_wait1": "done"}


def test_a_repeated_stop_keeps_the_recommendation_for_the_current_head(revised, monkeypatch):
    told(monkeypatch, "stop")
    current = decisions.create("build", CARD, head="abc")["id"]  # the coordinator recommends on the new head
    stored.put(CARD, "recommended")
    told(monkeypatch, "stop")
    runs.flush()
    assert decisions.load(current)["status"] == "open"


def test_a_card_left_ready_by_a_killed_hook_is_finished_once(revised, monkeypatch):
    revised["fail"]["complete"] = 1
    told(monkeypatch, "stop")
    assert review_cards(revised) == {"t_wait1": "ready"}
    runs.flush()  # finishes the move to finished that the failed card cut off
    runs.flush()
    assert review_cards(revised) == {"t_wait1": "done"} and len(calls(revised, "complete")) == 2


def test_two_send_back_cycles_make_two_cards_with_two_keys(revised, monkeypatch):
    told(monkeypatch, "stop")
    sent_back(CARD, "abc", cycle=2)
    for prs in ({**PR, "headRefOid": "def"},):
        revised["prs"], revised["head"] = [prs], "def"
    told(monkeypatch, "stop")
    keys = [c[c.index("--idempotency-key") + 1] for c in calls(revised, "create")]
    assert list(dict.fromkeys(keys)) == [f"review:{CARD}:abc", f"review:{CARD}:def"]
    assert review_cards(revised) == {"t_wait1": "archived", "t_wait2": "done"}  # the older commit's card ended (#434)
    last = calls(revised, "create")[-1]
    assert "cycle 3" in last[last.index("--body") + 1]


def test_no_send_back_means_no_review_card(board, run1, monkeypatch):
    board["cards"][CARD] = "done"
    stored.put(CARD, "finished")
    board["prs"] = [PR]
    decisions.create("feedback", CARD, head="old")  # offered, never sent
    told(monkeypatch, "stop")
    assert calls(board, "create") == []


def test_the_head_that_was_reviewed_is_not_a_revision(revised, monkeypatch):
    sent_back(CARD, "abc")
    told(monkeypatch, "stop")
    assert calls(revised, "create") == []


@pytest.mark.parametrize("fault", ["dirty", "unpushed", "draft"])
def test_unfinished_work_is_not_ready_and_a_stop_only_logs_it(revised, monkeypatch, fault):
    if fault == "dirty":
        revised["dirty"] = " M x.py"
    elif fault == "unpushed":
        revised["head"] = "newer"
    else:
        revised["prs"] = [{**PR, "isDraft": True}]
    told(monkeypatch, "stop")
    assert calls(revised, "create") == [] and revised["cards"][CARD] == "done"
    assert "the revision is not published and verified yet" in runs.log_path().read_text()


def test_a_missing_worktree_is_logged_and_nothing_is_made(revised, monkeypatch, tmp_path):
    core.save_json(runs.run_dir(CARD) / "run.json", {**RUN, "worktree": str(tmp_path / "gone")})
    stored.put(CARD, "revising")
    told(monkeypatch, "stop")
    assert calls(revised, "create") == [] and "worktree gone" in runs.log_path().read_text()


def test_a_stale_build_request_cannot_merge(revised, monkeypatch):
    stale = decisions.create("build", CARD, head="old", status="open")["id"]
    told(monkeypatch, "stop")
    decisions.execute(stale)
    assert decisions.load(stale)["status"] == "stale"
    assert not [c for c in revised["calls"] if c[:3] == ["gh", "pr", "merge"]]


def test_launch_asks_for_the_runs_topic_before_subscribing_in_it(board, clone, srt, monkeypatch):
    order = []
    monkeypatch.setattr(launcher, "topic", lambda card, repo, title, issue=None, branch=None:
                        order.append(("topic", card, repo, title, branch)))
    real = core.subscribe
    monkeypatch.setattr(core, "subscribe", lambda card, run_card=None: (order.append(("subscribe", card, run_card)),
                                                                      real(card, run_card)))
    card = launch(clone)["card"]
    assert order[:2] == [("topic", card, "o/r", "Fix the thing", "fix/x"), ("subscribe", card, card)]


def test_the_run_hook_settles_a_question_answered_in_the_pane(board, run1, monkeypatch):
    rid = decisions.create("permission", CARD, card={"command": "ls", "why": "x"})["id"]
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit", prompt="carry on")
    assert decisions.load(rid)["outcome"] == "Ended: the builder moved on in the pane. Nothing was sent."
    assert board["calls"] == []


def test_hooks_and_a_verified_pr_leave_observations_for_the_status_message(board, run1, monkeypatch):
    progress.launched(CARD, run1, "sha")
    told(monkeypatch, "prompt", hook_event_name="UserPromptSubmit", prompt="hi")
    told(monkeypatch, "prompt", hook_event_name="PostToolUse", tool_name="Bash")
    told(monkeypatch, "stop", hook_event_name="Stop")  # no pull request yet: not review-ready
    assert sorted(p.name for p in progress.activity(CARD).iterdir()) == ["launched", "prompt", "stop", "tool"]
    board["prs"] = [PR]
    told(monkeypatch, "stop", hook_event_name="Stop")  # adhoc.complete: the ad-hoc run's verified completion
    assert board["cards"][CARD] == "done"
    assert (progress.activity(CARD) / "review").read_text() == PR["url"]


def test_a_merged_pr_is_not_called_ready_for_review(board, run1):
    progress.launched(CARD, run1, "sha")
    board["prs"] = [PR | {"state": "MERGED"}]
    adhoc.complete(runs.load(CARD), board["prs"][0])
    assert board["cards"][CARD] == "done" and not (progress.activity(CARD) / "review").exists()


# multiplexer_block (#96): the multiplexer shows a block no hook reported, as a logged-out agent runs no hooks

AUTH = {"app": "claude-code", "state": "blocked", "kind": "auth", "msg": "Login reached its time limit · Please run /login"}


def flag(on):
    with launcher.launch_lock(runs.run_dir(CARD)):
        runs.patch(CARD, multiplexer_blocked=on)


def test_a_logged_out_run_is_blocked_with_the_multiplexers_reason_on_the_second_flush_and_unblocked_after(board, run1):
    board["agent"] = "blocked"
    runs.flush()
    assert calls(board, "create") == [] and runs.load(CARD)["multiplexer_blocked"] == "seen"  # one sighting: a late hook may still come
    runs.flush()
    assert board["cards"] == {CARD: "ready", "t_wait1": "blocked"}
    assert block_text(board, "t_wait1") == "The agent is waiting on a dialog."
    assert runs.load(CARD)["multiplexer_blocked"] is True
    runs.flush()
    assert board["blocks"] == {"t_wait1": 1}  # still blocked: reported once
    board["agent"] = "working"
    runs.flush()
    assert board["cards"] == {CARD: "ready", "t_wait1": "archived"}
    assert runs.load(CARD)["multiplexer_blocked"] is False and decisions.wait(CARD) is None


@pytest.mark.parametrize("after", [None, {"agent_status": "error"}])
def test_a_gone_pane_or_an_unknown_status_is_no_news_the_block_card_stays(board, run1, after):
    board["agent"] = "blocked"
    runs.flush()
    runs.flush()
    runs.multiplexer_block(CARD, after, runs.load(CARD)["multiplexer_blocked"], flag)
    runs.multiplexer_block(CARD, after, runs.load(CARD)["multiplexer_blocked"], flag)
    assert board["cards"]["t_wait1"] == "blocked" and calls(board, "archive") == []
    assert runs.load(CARD)["multiplexer_blocked"] is True


def test_a_marker_file_alone_is_no_wait(board, run1):
    (runs.run_dir(CARD) / "muster-wait").write_text("t_wait9")
    board["agent"] = "blocked"
    adhoc.reconcile(runs.load(CARD))  # not the flush: that carries the file
    assert runs.load(CARD)["multiplexer_blocked"] == "seen"  # not held back by the marker
    assert states.read(CARD)["wait"] is False


def test_the_flush_carries_a_marker(board, run1):
    (runs.run_dir(CARD) / "muster-wait").write_text("t_wait9")
    board["cards"]["t_wait9"] = "blocked"
    stored.put(CARD, "asking")
    runs.flush()
    assert decisions.wait(CARD)["card"] == "t_wait9" and not (runs.run_dir(CARD) / "muster-wait").exists()


def test_a_hook_one_flush_late_opens_its_own_card_and_the_sighting_is_dropped(board, run1, monkeypatch):
    board["agent"] = "blocked"
    runs.flush()
    told(monkeypatch, "notification", message="Which file?")  # the hook's own wait, with its question
    runs.flush()
    runs.flush()
    assert len(calls(board, "create")) == 1 and block_text(board, "t_wait1") == "Which file?"
    assert board["cards"]["t_wait1"] == "blocked" and runs.load(CARD)["multiplexer_blocked"] is False


def test_a_block_the_human_closed_while_the_multiplexer_still_shows_it_is_not_paged_again(board, run1, monkeypatch):
    board["agent"] = "blocked"
    runs.flush()
    runs.flush()
    told(monkeypatch, "prompt", prompt="ok")  # the human typed: the prompt hook archived it
    assert board["cards"]["t_wait1"] == "archived"
    runs.flush()
    runs.flush()
    assert len(calls(board, "create")) == 1 and runs.load(CARD)["multiplexer_blocked"] is True
    board["agent"] = "working"
    runs.flush()
    assert runs.load(CARD)["multiplexer_blocked"] is False and runs.pending(CARD) == [] and len(calls(board, "create")) == 1


def test_the_multiplexers_reason_is_one_capped_displayed_line_without_a_doubled_stop(board, run1, monkeypatch):
    monkeypatch.setattr(core, "display", lambda text, prose=False: "<" + text + ">")
    agent = {"agent_status": "blocked", "reason": "auth: Login expired.\n\nRun /login " + "x" * 400 + "."}
    runs.multiplexer_block(CARD, agent, "seen", flag)
    runs.drain(CARD)
    text = block_text(board, "t_wait1")
    assert text.startswith("The agent is blocked: <auth: Login expired. Run /login x") and "\n" not in text
    assert text.endswith(">.") and len(text) < 340


def test_a_block_a_hook_reported_is_not_reported_twice_nor_closed_by_the_multiplexer_check(board, run1):
    stored.wait(CARD, copy="t_wait9")
    board["cards"]["t_wait9"] = "blocked"
    stored.put(CARD, "asking")
    board["agent"] = "blocked"
    runs.flush()
    board["agent"] = "idle"
    runs.flush()
    assert calls(board, "create") == [] and calls(board, "archive") == [] and board["cards"]["t_wait9"] == "blocked"


def test_an_adhoc_runs_multiplexer_block_closes_its_own_wait_when_the_agent_leaves_blocked(board, run1):
    board["agent"] = "blocked"
    runs.flush()
    runs.flush()
    assert board["blocks"] == {"t_wait1": 1} and runs.load(CARD)["multiplexer_blocked"] is True
    runs.flush()
    assert board["blocks"] == {"t_wait1": 1}
    board["agent"] = "working"
    runs.flush()
    assert board["cards"]["t_wait1"] == "archived" and runs.load(CARD)["multiplexer_blocked"] is False


def test_standalone_a_logged_out_run_shows_under_blocked_in_decisions_list(standalone_home, tmp_path, monkeypatch,
                                                                           capsys):
    import muster.cli as cli
    import muster.files_backend as files_backend

    assert cli.standalone(["decisions", "list", "--json"]) == 0  # loads the files backend's config
    assert "blocked" in json.loads(capsys.readouterr().out)
    card = json.loads(core.kanban("create", "--json", "--", "T"))["id"]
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
    assert files_backend.load(config.settings["board"], card)["status"] == "ready"


ASKED = f"/bin/muster hook --card {CARD} notification <<'MUSTER_QUESTION'\nWhich file name?\nMUSTER_QUESTION"


@pytest.mark.parametrize("kind, command, kept", [
    ("codex", ASKED, True), ("codex", "set -e\n" + ASKED, True), ("codex", "ls", False), ("claude", ASKED, False)])
def test_an_ask_by_shell_keeps_its_wait_open_until_the_answer_is_typed(board, run1, monkeypatch, kind, command, kept):
    core.save_json(run1 / "run.json", {**RUN, "launch": {"kind": kind}})
    stored.put(CARD, "working")
    told(monkeypatch, "notification", raw="Which file name?\n")  # plain text, as an ask command sends it
    assert block_text(board, "t_wait1").startswith("Which file name?")
    told(monkeypatch, "prompt", hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": command})
    assert board["cards"]["t_wait1"] == ("blocked" if kept else "archived")  # a Claude run's tool results are not dropped
    if kept:
        told(monkeypatch, "prompt", hook_event_name="UserPromptSubmit", prompt="Use hello.txt", session_id="s1")
        assert board["cards"]["t_wait1"] == "archived"


def test_flush_runs_the_release_pass_once_after_the_runs(board, monkeypatch):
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


def test_a_walled_roles_event_files_are_fed_in_order_through_the_hooks_code_whitelisted_and_deleted(board, fed):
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


def test_a_walled_orchestrators_session_end_is_dropped_and_a_coders_is_fed(board, fed):
    """Issue 174: the orchestrator shares the coder's events folder, and after a send-back its session end must not finish."""
    d = walled_run(pipeline="x")
    event_file(d, 1, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit", "orchestrator": True})
    event_file(d, 2, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit", "orchestrator": "yes"})
    events.drain(d)
    assert fed == [("t_walled", "session-end", {"hook_event_name": "SessionEnd", "reason": "quit"})]
    assert list((d / "cache" / "events").iterdir()) == []


def test_a_walled_roles_heartbeat_is_evidence_and_nothing_else(board, monkeypatch):
    d = walled_run()
    progress.touch("t_walled", "launched", "{}")
    done = []
    monkeypatch.setattr(runs, "pending", lambda card: done.append(card) or [])
    event_file(d, 1, "prompt", {"hook_event_name": "Heartbeat", "prompt": "ignored"})
    events.drain(d)
    assert "beat" in progress.mtimes("t_walled") and "prompt" not in progress.mtimes("t_walled")
    assert done == [] and list((d / "cache" / "events").iterdir()) == []  # it stops before the outbox is read


def test_hostile_event_files_are_dropped_and_none_is_followed_or_waited_on(board, fed, tmp_path):
    d, folder = walled_run(), runs.run_dir("t_walled") / "cache" / "events"
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "s"}))
    (folder / f"{1:021d}-prompt").symlink_to(secret)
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
    before = len(os.listdir("/dev/fd"))
    events.drain(d)
    assert len(os.listdir("/dev/fd")) == before  # every descriptor taken is closed, the folder's too
    assert fed == [] and json.loads(secret.read_text())["prompt"] == "s"
    assert sorted(p.name for p in folder.iterdir()) == [".000000000000001000000-prompt.77"]  # the empty folder went too


def test_a_drain_another_process_is_running_takes_nothing(board, fed):
    d = walled_run()
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    with open(d / "events.lock", "w") as held:  # a second open file: flock treats it as another process
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        events.drain(d)
        assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1
    events.drain(d)
    assert len(fed) == 1


def test_a_flooded_events_folder_blocks_the_run_and_takes_nothing(board, fed, monkeypatch):
    monkeypatch.setattr(events, "MAX_LISTED", 5)
    d = walled_run()
    for n in range(6):
        event_file(d, n, "stop", {"hook_event_name": "Stop"})
    blocked = []
    monkeypatch.setattr(core, "kanban", lambda *args: blocked.append(args) or "")
    events.drain(d)
    assert states.blocked("t_walled") == {"kind": "needs_input", "text": blocked[0][4]}
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 6
    assert blocked[0][:4] == ("block", "--kind", "needs_input", "t_walled") and "more than 5 files" in blocked[0][4]


def test_a_pass_takes_at_most_max_events(board, fed, monkeypatch):
    monkeypatch.setattr(events, "MAX_EVENTS", 3)
    d = walled_run()
    for n in range(5):
        event_file(d, n, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert len(fed) == 3
    events.drain(d)
    assert len(fed) == 5


def test_an_events_folder_that_is_a_link_is_never_followed_and_blocks_the_run(board, fed, tmp_path, monkeypatch):
    d = walled_run()
    (d / "cache" / "events").rmdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / f"{1:021d}-stop").write_text(json.dumps({"hook_event_name": "Stop"}))
    (d / "cache" / "events").symlink_to(elsewhere)
    blocked = []
    monkeypatch.setattr(core, "kanban", lambda *args: blocked.append(args) or "")
    events.drain(d)
    assert states.blocked("t_walled") == {"kind": "needs_input", "text": blocked[0][4]}
    assert fed == [] and (elsewhere / f"{1:021d}-stop").exists()
    assert blocked[0][:4] == ("block", "--kind", "needs_input", "t_walled") and "not a plain folder" in blocked[0][4]


@pytest.mark.parametrize("record", [{"role": "coder", "launch": {"kind": "claude"}},
                                    {"role": "coder", "launch": {"kind": "codex"}}, {"launch": {"kind": "pi"}}])
def test_only_a_walled_pi_or_omp_role_takes_event_files(board, fed, record):
    d = walled_run()
    core.save_json(d / "run.json", {"card": "t_walled", **record})
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1


def test_a_walled_roles_prompt_file_is_delivery_evidence_and_its_stop_is_queued(board):
    d = walled_run()
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})
    assert launcher.seen(d, hashlib.sha256(b"the brief").hexdigest())  # seen drains first: every wait sees it
    event_file(d, 2, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert [p.name.split("-", 1)[1] for p in runs.pending("t_walled")] == ["stop.json"]


def test_the_status_read_takes_no_event_file(board, fed):
    d = walled_run()
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})
    assert launcher.seen_at(d, hashlib.sha256(b"the brief").hexdigest()) is None  # progress.state reads seen_at
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1


def test_the_flush_takes_a_walled_roles_events_before_it_drains_and_reconciles(board, monkeypatch):
    walled_run()
    order = []
    monkeypatch.setattr(events, "drain", lambda directory: order.append(("events", Path(directory).name)))
    monkeypatch.setattr(runs, "drain", lambda card, wait=False: order.append(("drain", card)))
    monkeypatch.setattr(adhoc, "reconcile", lambda run: order.append(("reconcile", run["card"])))
    runs.flush()
    assert order[:3] == [("events", "t_walled"), ("drain", "t_walled"), ("reconcile", "t_walled")]


def test_a_walled_ad_hoc_roles_session_end_removes_its_agent_dir(board, fed):
    d = walled_run()
    (d / "pi-agent").mkdir()
    (d / "pi-agent" / "auth.json").write_text("{}")
    event_file(d, 1, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit"})
    events.drain(d)
    assert not (d / "pi-agent").exists()


def test_closing_a_pipeline_sessions_tab_removes_only_its_own_agent_dir(board, monkeypatch):
    import muster.pipeline as pipeline

    d = walled_run(pipeline=True)
    for name in ("pi-agent-2", "pi-agent-3"):
        (d / name).mkdir()
    closed = []
    monkeypatch.setattr(multiplexers, "of", lambda rec: type("Multiplexer", (), {"close_tab": staticmethod(closed.append)}))
    pipeline.close_tabs({"card": "t_walled"}, [{"kind": "pi", "pane": "p2", "settings": str(d / "settings-2.json")}])
    assert closed == ["p2"] and not (d / "pi-agent-2").exists() and (d / "pi-agent-3").exists()


def test_retiring_a_run_removes_every_agent_dir_and_keeps_the_run_dir(board):
    import muster.cleanup as cleanup

    d = walled_run()
    board["cards"]["t_walled"] = "done"
    for name in ("pi-agent-1", "omp-2"):
        (d / name).mkdir()
    with cleanup.run_card_lock("t_walled"):
        cleanup.retired("t_walled", "merged", "retired t_walled: merged")
    assert not (d / "pi-agent-1").exists() and not (d / "omp-2").exists() and (d / "run.json").is_file()
    assert board["cards"]["t_walled"] == "archived"


def test_the_flush_takes_a_closed_walled_runs_events(board, fed):
    d = walled_run(closed=True)  # published and acked: a send-back's revision still reports through files
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    runs.flush()
    assert [event for _, event, _ in fed] == ["stop"]


@pytest.mark.parametrize("agent", [None, "working"])  # the pane's agent is gone, or the pane runs another kind
def test_a_walled_ad_hoc_role_found_gone_loses_its_agent_dir(board, agent):
    d = walled_run(launched=True, pane="p1")
    (d / "pi-agent").mkdir()
    board["cards"]["t_walled"] = "ready"
    board["agent"] = agent
    adhoc.reconcile(runs.load("t_walled"))
    assert not (d / "pi-agent").exists()
    assert [p.name.split("-", 1)[1] for p in runs.pending("t_walled")] == ["session-end.json"]


@pytest.mark.parametrize("kind, files", [("pi", ["settings-2.json"]), ("omp", ["settings-2.json"]),
                                         ("claude", ["settings-2.json", "settings.json"])])
def test_a_walled_pipeline_session_writes_one_agent_dir(board, monkeypatch, kind, files):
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
def test_a_walled_roles_late_prompt_file_leaves_a_question_asked_since_open(board, kind):
    import muster.decisions as decisions

    d = walled_run(kind, pipeline=True)
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})  # not taken yet
    req = decisions.create("question", "t_walled", wait=None, run={}, questions=[], choices=[])
    events.drain(d)
    assert decisions.load(req["id"])["status"] == "open"
    assert launcher.seen_at(d, hashlib.sha256(b"the brief").hexdigest())  # still delivery evidence


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_prompt_typed_into_a_walled_roles_pane_ends_the_question_asked_before_it(board, kind):
    import muster.decisions as decisions

    d = walled_run(kind, pipeline=True)
    req = decisions.create("question", "t_walled", wait=None, run={}, questions=[], choices=[])  # the session's own
    typed = (int(req["created_at"] * 1000) + 1) * 1_000_000  # the name's time: the millisecond after the question
    event_file(d, typed, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "I logged in, go on"})
    events.drain(d)
    assert decisions.load(req["id"])["status"] == "stale"


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_forged_prompt_file_leaves_the_pipelines_stop_question_open(board, monkeypatch, kind):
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
def test_a_prompt_file_after_a_walled_roles_own_wait_card_closes_it(board, kind):
    d = walled_run(kind)
    board["cards"].update(t_walled="ready", t_wait1="blocked")
    stored.put("t_walled", "asking")
    stored.wait("t_walled", copy="t_wait1")
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "I logged in, go on"})
    events.drain(d)
    runs.drain("t_walled")  # a role's events are saved by the hook and delivered by the flush
    assert board["cards"]["t_wait1"] == "archived" and decisions.wait("t_walled") is None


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


def test_the_flush_skips_the_record_of_a_run_with_no_role(board, run1):
    core.save_json(run1 / "run.json", OLD)
    runs.enqueue(CARD, "stop", "the agent is idle")
    runs.flush()
    assert [c for c in board["calls"] if c[:2] == ["hermes", "kanban"]] == [] and len(files(run1, "outbox")) == 1


def test_recover_refuses_a_run_with_no_role(board, run1, capsys):
    core.save_json(run1 / "run.json", OLD)
    assert recover(CARD) == 1
    assert "a run with no role is not resumed" in capsys.readouterr().err
    assert [c for c in board["calls"] if c[:2] == ["hermes", "kanban"]] == []


def test_a_launch_failure_of_a_run_at_work_blocks_it_and_a_second_one_keeps_the_kind(board, run1):
    launcher.report_failure(CARD, "agent", core.LaunchError("no window"))
    assert states.blocked(CARD)["kind"] == "capability" and "no window" in states.blocked(CARD)["text"]
    assert launcher.recoverable(CARD) == "blocked" and board["cards"][CARD] == "blocked"
    launcher.report_failure(CARD, "agent", core.LaunchError("no pane"))
    again = states.blocked(CARD)
    assert again["kind"] == "capability" and again["text"].startswith("Recovery failed again. ") and "no pane" in again["text"]
    assert board["blocks"][CARD] == 1 and board["comments"][CARD][-1] == again["text"]


def test_a_launch_failure_on_a_card_with_no_run_blocks_the_card_alone(board):
    board["cards"]["t_intake"] = "ready"
    launcher.report_failure("t_intake", "agent", core.LaunchError("no window"))
    launcher.report_failure("t_intake", "agent", core.LaunchError("no pane"))
    assert board["cards"]["t_intake"] == "blocked" and board["blocks"]["t_intake"] == 1
    assert board["comments"]["t_intake"][-1].startswith("Recovery failed again. ")
    assert not runs.run_dir("t_intake").exists()


def test_recover_clears_the_block_of_a_run_at_work(board, clone, srt):
    card = launch(clone)["card"]
    launcher.report_failure(card, "agent", core.LaunchError("no window"))
    assert states.standing(card) == "blocked"
    assert recover(card) == 0
    assert states.blocked(card) is None and states.standing(card) == "active" and board["cards"][card] == "ready"


def test_a_branch_is_held_by_a_sandboxed_run_until_it_is_gone(board, run1):
    stored.put(CARD, "finished")
    assert adhoc.branch_holder("O/R", "fix/x") == CARD and adhoc.branch_holder("o/r", "fix/y") is None
    stored.put(CARD, "gone")
    assert adhoc.branch_holder("o/r", "fix/x") is None
    core.save_json(run1 / "run.json", OLD)  # the old builder's record: its card is still ready
    assert adhoc.branch_holder("o/r", "fix/x") is None
    assert board["calls"] == []


@pytest.mark.parametrize("event", ["prompt", "notification", "stop", "idle", "stalled", "session-end", "ended"])
def test_an_event_of_a_run_with_no_stored_state_is_not_served(board, run1, event):
    core.save_json(run1 / "run.json", OLD)
    before = {p: p.read_bytes() for p in run1.rglob("*") if p.is_file()}
    assert adhoc.deliver(runs.load(CARD), {"event": event, "detail": "d", "key": "k"}) is None
    assert board["calls"] == [] and {p: p.read_bytes() for p in run1.rglob("*") if p.is_file()} == before
