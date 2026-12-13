"""events: hooks in a muster pane open one wait card per wait and move the run card at most once each way."""

import argparse
import io
import json
import os
import time

import pytest

import muster.adhoc as adhoc
import muster.bridge as bridge
import muster.config as config
import muster.conflicts as conflicts
import muster.core as core
import muster.decisions as decisions
import muster.events as events
import muster.inbox as inbox
import muster.runs as runs
from tests import stored

LINKS = {"card": "t_abc123", "repo": "acme/app", "issue": 397, "pane": "p_agent",
         "workspace": "w_1", "worktree": "/wt"}
RUN = {k: v for k, v in LINKS.items() if k != "issue"} | {"branch": "fix/x"}  # an ad-hoc run's link


@pytest.fixture
def board(tmp_path, monkeypatch):
    """A board whose moves follow the real CLI as pinned by tests/test_kanban_contract.py."""
    git_dir = tmp_path / "gitdir"
    git_dir.mkdir()
    (git_dir / core.CARD_FILE).write_text(json.dumps(LINKS))
    state = {"cards": {"t_abc123": "ready"}, "blocks": {}, "keys": {}, "calls": [], "flaky": 0, "git_dir": git_dir,
             "fail": {}, "mode": "notify+wake", "modes": {}, "comments": {}, "bodies": {}}

    def fake_run(argv, timeout=300):
        state["calls"].append(argv)
        if argv[0] == "git":
            return f"{git_dir}\n"
        verb, cards = argv[4], state["cards"]
        if verb == "show":  # as the real CLI (test_kanban_contract): the body and every comment, whole
            return json.dumps({"task": {"id": argv[5], "status": cards[argv[5]], "body": state["bodies"].get(argv[5])},
                               "comments": [{"author": "default", "body": b} for b in state["comments"].get(argv[5], [])]})
        if verb == "notify-list":
            return json.dumps([{"chat_id": "local", "user_id": "local", "chat_type": "dm", "notifier_profile": "default", "platform": "telegram",
                                "delivery_mode": state["modes"].get(argv[5], "notify+wake")}])
        if state["flaky"]:
            state["flaky"] -= 1
            raise core.CommandError("hermes kanban --board: exit 1\ndatabase is locked")
        if state["fail"].get(verb):
            state["fail"][verb] -= 1
            raise core.CommandError(f"hermes kanban --board: exit 1\n{verb} failed")
        if verb == "create":
            key = argv[argv.index("--idempotency-key") + 1]
            card = state["keys"].setdefault(key, f"t_wait{len(state['keys']) + 1}")
            cards.setdefault(card, "ready")
            state["bodies"].setdefault(card, argv[argv.index("--body") + 1])
            return json.dumps({"id": card, "status": cards[card]})
        if verb == "notify-subscribe":
            state["mode"] = state["modes"][argv[5]] = argv[argv.index("--delivery-mode") + 1]
            return ""
        if verb == "comment":
            assert argv[5] == "--", argv  # the text is the agent's: it may start with "--"
            state["comments"].setdefault(argv[6], []).append(argv[7])
            return ""
        assert verb in ("block", "archive", "complete"), argv  # never unblock: see the contract test
        card = argv[-2] if verb == "block" else argv[5]  # block ... [--] <card> <reason>
        allowed = {"block": ("ready",), "archive": ("ready", "blocked", "done"), "complete": ("ready", "blocked")}
        if cards[card] not in allowed[verb]:
            raise core.CommandError(f"hermes kanban --board: exit 1\ncannot {verb} {card}")
        if verb == "block":
            state["blocks"][card] = state["blocks"].get(card, 0) + 1
        cards[card] = {"block": "blocked", "archive": "archived", "complete": "done"}[verb]
        return ""
    monkeypatch.setattr(core, "run", fake_run)
    core.save_json(runs.run_dir("t_abc123") / "run.json", RUN | {"role": "coder", "launched": True, "state": {}})
    stored.put("t_abc123", "working")
    return state


def hook(monkeypatch, event, **payload):
    payload.setdefault("cwd", "/wt")
    payload.setdefault("message", "Claude is waiting for your input")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return events.hook(ns(event))


def ns(event):
    return argparse.Namespace(event=event, card=None)


def wait(event, message="Claude is waiting for your input"):
    """What a delivery of a notification or a prompt does: open_wait or close_wait, tried twice, a failure logged."""
    key = f"t_abc123:wait:{time.time_ns()}"
    for attempt in range(2):
        try:
            if event == "notification":
                events.open_wait(RUN, message, key, "asked")
            else:
                events.close_wait("t_abc123", event)
            return 0
        except core.CommandError as error:
            if attempt:
                events.log(f"{event}: {error}")
    return 0


def verbs(state):
    return [c[4] for c in state["calls"] if c[:2] == ["hermes", "kanban"] and c[4] not in ("show", "notify-list")]


def test_a_long_question_is_kept_whole(board, monkeypatch):
    """The gateway shows the whole reason (human_notices); a cut here would end a question mid-sentence."""
    question = "The brief says no PR, but the tracker closes only on a PR. " * 8 + "Which do you want?"
    wait("notification", message=question)
    assert next(c for c in board["calls"] if c[4:5] == ["block"])[-1] == f"{question}"


def test_a_long_preview_is_cut_and_says_so():
    said = events.asked([{"header": "Pick", "question": "Which?", "multiSelect": False, "options": [
        {"label": "A", "description": "d", "preview": "p" * (events.PREVIEW_MAX + 50)}]}])
    assert "p" * events.PREVIEW_MAX in said and "p" * (events.PREVIEW_MAX + 1) not in said
    assert "[preview cut at 2 KB; the whole of it is in the pane]" in said


def test_a_question_that_starts_like_a_flag_is_passed_as_the_reason(board, monkeypatch):
    wait("notification", message="--kind=capability please")
    block = next(c for c in board["calls"] if c[4:5] == ["block"])
    assert block[-3:] == ["--", "t_wait1", "--kind=capability please"]


def test_a_second_wait_while_one_is_open_makes_no_card(board, monkeypatch):
    wait("notification")
    wait("notification")
    assert verbs(board).count("create") == 1


def test_outside_a_muster_worktree_nothing_happens(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(core, "run", lambda argv: calls.append(argv) or f"{tmp_path}\n")
    assert hook(monkeypatch, "notification") == 0
    assert all(c[0] == "git" for c in calls)


def test_hook_events_point_hermes_at_the_configured_home(board, monkeypatch, tmp_path):
    monkeypatch.delenv("HERMES_KANBAN_HOME")
    hook(monkeypatch, "prompt")
    assert os.environ["HERMES_HOME"] == str(tmp_path / "hermes") and "HERMES_KANBAN_HOME" not in os.environ
    monkeypatch.delenv("HERMES_HOME")  # a cron hook with no home set: hermes's default one
    monkeypatch.setenv("HOME", str(tmp_path / "me"))
    hook(monkeypatch, "prompt")
    assert os.environ["HERMES_HOME"] == str(tmp_path / "me" / ".hermes")


def test_an_unreadable_links_file_is_logged_and_never_fails_the_agent(board, monkeypatch):
    (board["git_dir"] / core.CARD_FILE).write_text("{not valid json")
    assert hook(monkeypatch, "notification") == 0
    assert events.log_path().read_text()
    assert [c for c in board["calls"] if c[0] != "git"] == []


def test_a_wait_card_whose_subscribe_failed_is_recorded_and_finished_by_the_next_wait(board, monkeypatch):
    board["fail"]["notify-subscribe"] = 2  # both attempts of this hook
    assert wait("notification") == 0
    assert decisions.wait("t_abc123")["card"] == "t_wait1"  # recorded, not leaked
    assert board["cards"]["t_wait1"] == "ready"
    assert wait("notification") == 0
    assert verbs(board).count("create") == 1
    assert board["cards"]["t_wait1"] == "blocked"


def test_a_wait_card_whose_block_failed_is_archived_when_the_agent_resumes(board, monkeypatch):
    board["fail"]["block"] = 2
    assert wait("notification") == 0
    assert board["cards"]["t_wait1"] == "ready"
    assert wait("prompt") == 0
    assert board["cards"]["t_wait1"] == "archived"
    assert decisions.wait("t_abc123") is None


def test_a_block_the_board_ignored_is_read_back_and_logged_not_taken_for_done(board, monkeypatch):
    real = core.run
    monkeypatch.setattr(core, "run", lambda argv, timeout=300: "" if argv[4:5] == ["block"] else real(argv, timeout=timeout))  # accepted, not applied
    assert wait("notification") == 0
    assert board["cards"]["t_wait1"] == "ready"
    assert "card t_wait1 read back ready, wanted blocked" in events.log_path().read_text()


def test_an_archive_the_board_ignored_is_read_back_and_keeps_the_wait_open_for_a_retry(board, monkeypatch):
    wait("notification")
    real = core.run
    monkeypatch.setattr(core, "run", lambda argv, timeout=300: "" if argv[4:5] == ["archive"] else real(argv, timeout=timeout))
    assert wait("prompt") == 0
    assert "card t_wait1 read back blocked, wanted archived" in events.log_path().read_text()
    assert decisions.wait("t_abc123")["card"] == "t_wait1"  # still recorded: the next prompt closes it
    monkeypatch.setattr(core, "run", real)
    wait("prompt")
    assert board["cards"]["t_wait1"] == "archived" and decisions.wait("t_abc123") is None


def test_a_question_after_done_still_pages(board, monkeypatch):
    """The pull request is still in review after done; a reviewer's follow-up makes the agent ask again."""
    board["cards"]["t_abc123"] = "done"
    stored.put("t_abc123", "finished")
    assert wait("notification") == 0
    assert verbs(board) == ["create", "notify-subscribe", "block"]
    assert board["cards"] == {"t_abc123": "done", "t_wait1": "blocked"}


def test_no_wait_card_once_the_run_card_is_archived(board, monkeypatch):
    board["cards"]["t_abc123"] = "archived"
    stored.put("t_abc123", "gone")
    assert wait("notification") == 0
    assert verbs(board) == []
    assert decisions.wait("t_abc123") is None


def test_a_wait_opens_while_the_run_card_is_blocked(board, monkeypatch):
    board["cards"]["t_abc123"] = "blocked"
    stored.block("t_abc123")
    assert wait("notification") == 0
    assert board["cards"]["t_wait1"] == "blocked"


def test_a_run_link_without_an_issue_names_its_branch(board):
    """the run hooks reuse open_wait for an ad-hoc run, which has a branch and no issue."""
    run = {k: v for k, v in LINKS.items() if k != "issue"} | {"branch": "fix/x", "provenance": "Made by test"}
    events.open_wait(run, "why", "t_abc123:wait:1", "asked")
    create = next(c for c in board["calls"] if c[4:5] == ["create"])
    body = create[create.index("--body") + 1]
    assert "| branch fix/x |" in body and body.endswith("\nMade by test") and "issues/" not in body
    assert create[-1] == "acme/app fix/x waiting for you"


def test_a_wait_card_takes_the_human_title_from_its_links(board):
    """The gateway's ping leads with this title; links files from before "title" fall back (tests above)."""
    events.open_wait(RUN | {"title": "Series research"}, "Which repo?", "t_abc123:wait:1", "asked")
    assert next(c for c in board["calls"] if c[4:5] == ["create"])[-1] == "Series research"


# --- a wait is a request of kind "wait" ---

def ask(opened="asked", key="t_abc123:wait:1"):
    return events.open_wait(RUN, "Why?", key, opened)


def test_open_wait_makes_one_request_that_says_what_opened_it(board):
    ask()
    wait = decisions.wait("t_abc123")
    assert {k: wait[k] for k in ("kind", "status", "opened", "detail", "key", "card")} == {
        "kind": "wait", "status": "open", "opened": "asked", "detail": "Why?", "key": "t_abc123:wait:1", "card": "t_wait1"}
    assert board["cards"]["t_wait1"] == "blocked"


def test_a_second_open_while_one_is_open_makes_no_second_wait(board):
    ask()
    ask("idle", "t_abc123:wait:2")
    assert len(decisions.waits()) == 1 and decisions.wait("t_abc123")["opened"] == "asked"
    assert board["cards"] == {"t_abc123": "ready", "t_wait1": "blocked"}


def test_a_board_that_fails_keeps_the_wait_and_the_next_open_finishes_its_card(board):
    board["fail"]["create"] = 1
    with pytest.raises(core.CommandError):
        ask()
    assert decisions.wait("t_abc123")["card"] is None
    ask()
    assert len(decisions.waits()) == 1 and board["cards"][decisions.wait("t_abc123")["card"]] == "blocked"


def test_a_block_that_fails_keeps_the_wait_and_the_next_open_blocks_its_card(board):
    board["fail"]["block"] = 1
    with pytest.raises(core.CommandError):
        ask()
    assert board["cards"][decisions.wait("t_abc123")["card"]] == "ready"
    ask()
    assert len(decisions.waits()) == 1 and board["cards"]["t_wait1"] == "blocked" and board["blocks"] == {"t_wait1": 1}


def test_close_wait_ends_the_request_and_archives_its_card(board):
    ask()
    rid = decisions.wait("t_abc123")["id"]
    events.close_wait("t_abc123", "prompt")
    assert decisions.wait("t_abc123") is None and board["cards"]["t_wait1"] == "archived"
    assert decisions.load(rid)["status"] == "done" and decisions.load(rid)["outcome"] == "prompt"
    before = len(board["calls"])
    assert events.close_wait("t_abc123", "prompt").endswith("no wait open") and len(board["calls"]) == before


def test_a_card_that_does_not_archive_keeps_the_wait_open(board):
    ask()
    board["fail"]["archive"] = 1
    with pytest.raises(core.CommandError):
        events.close_wait("t_abc123", "prompt")
    assert decisions.wait("t_abc123")["status"] == "open"
    events.close_wait("t_abc123", "prompt")
    assert decisions.wait("t_abc123") is None and board["cards"]["t_wait1"] == "archived"


def test_a_run_that_is_gone_gets_no_wait(board):
    stored.put("t_abc123", "gone")
    ask()
    assert decisions.waits() == [] and "create" not in verbs(board)


def test_open_wait_refuses_a_word_that_is_no_opener(board):
    with pytest.raises(ValueError):
        ask("other")
    assert decisions.waits() == [] and verbs(board) == []


def test_a_wait_is_in_no_list_of_requests(board):
    ask()
    assert decisions.open_requests(orchestrated=True) == [] and decisions.for_run_card("t_abc123") == []
    assert inbox.requests() == []
    assert [r["kind"] for r in decisions.read_all(False, waits=True)] == ["wait"]


def test_a_wait_with_no_card_keeps_its_event_queued(board):
    """events.moved raises, so runs.drain keeps the saved event until the wait has its card."""
    def moved():
        events.moved("t_abc123", ("working",), "asking",
                     {"detail": "Why?", "key": "t_abc123:wait:1", "opened": "asked"}, ["open_wait"])
    board["fail"]["create"] = 1
    with pytest.raises(core.CommandError, match="no wait card opened"):
        moved()
    assert decisions.wait("t_abc123")["card"] is None
    moved()
    assert board["cards"][decisions.wait("t_abc123")["card"]] == "blocked"


def test_hook_with_card_delegates_to_runs(monkeypatch):
    seen = []
    monkeypatch.setattr(adhoc, "hook", lambda args: seen.append(args.card) or 0)
    assert events.hook(argparse.Namespace(event="stop", url=None, card="t_run1")) == 0
    assert seen == ["t_run1"]


QUESTION = {"question": "Approve this design, as described above?", "header": "Approval", "multiSelect": False,
            "options": [{"label": "Approve (Recommended)", "description": "Build it as proposed."},
                        {"label": "Change something", "description": "Say what to change.", "preview": "a\nb"}]}


# -- the PermissionRequest bridge -------------------------------------------------------------------

ASK = {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Which?", "options": []}]}}


def run_hook(monkeypatch, event, **payload):
    """adhoc.hook of a run that has a run.json: the run's own hook path."""
    core.save_json(runs.run_dir("t_abc123") / "run.json",
                   runs.load("t_abc123") | {"launch": {"pane": "p_agent", "path": "/wt"}})
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return adhoc.hook(argparse.Namespace(card="t_abc123", event=event, orchestrator=False))


def test_permission_goes_to_the_bridge_before_any_board_call(board, monkeypatch):
    seen = []
    monkeypatch.setattr(bridge, "wait", lambda directory, link, payload: seen.append((directory, link, payload)) or 0)
    assert run_hook(monkeypatch, "permission", hook_event_name="PermissionRequest", **ASK) == 0
    run_dir = runs.run_dir("t_abc123")
    assert seen[0][0] == run_dir and seen[0][1] == adhoc.as_link(runs.load("t_abc123"))
    assert seen[0][2]["tool_name"] == "AskUserQuestion"
    assert verbs(board) == []


def test_permission_outside_a_muster_worktree_prints_nothing(board, monkeypatch, capsys):
    monkeypatch.setattr(core, "run", lambda argv: (_ for _ in ()).throw(core.CommandError("not a repo")))
    assert hook(monkeypatch, "permission", **ASK) == 0
    assert capsys.readouterr().out == ""


# --- wait mode: wake only when muster itself can deliver the page (#17 task 4) ---

GATEWAY = {"up": False}


@pytest.fixture(autouse=True)
def hermes_gateway(monkeypatch):
    """decisions.gateway_up reads Hermes's gateway.status, which tests do not have: a switch stands in."""
    GATEWAY["up"] = False
    monkeypatch.setattr(decisions, "gateway_up", lambda: GATEWAY["up"])


def bridge_ready(board, directory=None, gateway_up=True, hook_key="PermissionRequest"):
    """Everything wake mode needs: the pane's settings carry the hook, Hermes reports its gateway up."""
    settings = (directory or runs.run_dir("t_abc123")) / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"hooks": {hook_key: []}}))
    GATEWAY["up"] = gateway_up


def wait_mode(board):
    """The wait card's subscription: "none" when muster pages the human itself."""
    return board["mode"] if any(c[4] == "notify-subscribe" for c in board["calls"] if len(c) > 4) else "none"


def test_a_bridged_wait_with_everything_in_place_takes_no_subscription(board):
    bridge_ready(board)
    events.open_wait(RUN, "why", "k1", "asked", bridged=True)
    assert wait_mode(board) == "none"


def test_an_ask_is_paged_by_muster_without_the_bridged_flag(board):
    bridge_ready(board)
    events.open_wait(RUN, "why", "k1", "asked", [QUESTION])
    assert wait_mode(board) == "none"


@pytest.mark.parametrize("spoil", ["not bridged", "platform", "no hook", "no settings", "gateway down"])
def test_each_missing_condition_keeps_notify_wake(board, monkeypatch, spoil):
    bridge_ready(board, gateway_up=spoil != "gateway down",
                 hook_key="Notification" if spoil == "no hook" else "PermissionRequest")
    if spoil == "platform":
        monkeypatch.setitem(config.settings, "notify_platform", "discord")  # require() refuses it; nothing delivers
        monkeypatch.setitem(config.settings, "notify_chat_id", "local")  # no channel home: name the DM the fake reads
        monkeypatch.setitem(config.settings, "notify_chat_type", "dm")
    if spoil == "no settings":
        (runs.run_dir("t_abc123") / "settings.json").unlink()
    events.open_wait(RUN, "why", "k1", "asked", bridged=spoil != "not bridged")
    assert wait_mode(board) == "notify+wake"


def test_slack_pages_the_human_itself_too(board, monkeypatch):
    bridge_ready(board)
    monkeypatch.setitem(config.settings, "notify_platform", "slack")
    events.open_wait(RUN, "why", "k1", "asked", bridged=True)
    assert wait_mode(board) == "none"


def test_a_wait_without_a_bridged_question_stays_notify_wake_with_everything_in_place(board):
    """idle, reconcile and every other wait call open_wait without bridged."""
    bridge_ready(board)
    events.open_wait(RUN, "idle", "k1", "idle")
    assert wait_mode(board) == "notify+wake"


def test_a_permission_prompt_hook_reaches_open_wait_as_bridged(board, monkeypatch):
    bridge_ready(board, runs.run_dir("t_abc123"))
    assert run_hook(monkeypatch, "notification", notification_type="permission_prompt") == 0
    runs.drain("t_abc123")  # the hook saves, the flush delivers
    assert "create" in verbs(board)
    assert wait_mode(board) == "none"


def test_only_a_question_or_a_permission_prompt_is_bridged():
    assert events.is_bridged("notification", {"notification_type": "elicitation_dialog"}) is False
    assert events.is_bridged("notification", {"tool_name": "AskUserQuestion"}) is True
    assert events.is_bridged("idle", {"tool_name": "AskUserQuestion"}) is False


def test_a_hook_in_an_old_issue_worktree_does_nothing(board, monkeypatch):
    for event in ("stop", "notification"):
        assert hook(monkeypatch, event) == 0
    assert [c for c in board["calls"] if c[0] != "git"] == []


def marker(board, comments=("Which base branch?",), when=None):
    """The marker file as the old code left it: the wait card's id, and that card on the board."""
    board["cards"]["t_wait9"] = "blocked"
    board["comments"]["t_wait9"] = list(comments)
    path = runs.run_dir("t_abc123") / "muster-wait"
    path.write_text("t_wait9")
    if when:
        os.utime(path, (when, when))
    return path


def test_a_marker_file_becomes_the_runs_wait_once(board):
    path = marker(board, when=1_000_000)
    events.carry_wait("t_abc123")
    events.carry_wait("t_abc123")
    waits = decisions.waits()
    assert len(waits) == 1 and not path.exists()
    assert (waits[0]["opened"], waits[0]["card"], waits[0]["detail"], waits[0]["created_at"]) == (
        "asked", "t_wait9", "Which base branch?", 1_000_000)


def test_the_carry_reads_what_opened_the_wait_from_the_cards_text(board):
    for text, want in ((adhoc.STALLED + "no result.", "stalled"),
                       (conflicts.CANNOT + "PR #1 at abc. Fix the cause", "conflicts"),
                       (adhoc.note_text("coder") + "no network.", "note")):
        marker(board, comments=(text,))
        events.carry_wait("t_abc123")
        wait = decisions.wait("t_abc123")
        assert wait["opened"] == want
        decisions.transition(wait["id"], ("open",), "done", outcome="test")


def test_an_empty_marker_and_a_run_that_is_gone_get_no_wait(board):
    path = marker(board)
    path.write_text("")
    events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123") is None and not path.exists()
    stored.put("t_abc123", "gone")
    path = marker(board)
    events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123") is None and not path.exists()
    assert [c for c in board["calls"] if c[4:5] == ["show"]] == []


def test_a_card_that_the_board_cannot_show_is_carried_as_asked(board, monkeypatch):
    path = marker(board)

    def gone(*args, **kwargs):
        raise core.CommandError("no such task: t_wait9")
    monkeypatch.setattr(core, "kanban", gone)
    events.carry_wait("t_abc123")
    wait = decisions.wait("t_abc123")
    assert (wait["opened"], wait["detail"], wait["card"]) == ("asked", "The agent is waiting for you.", "t_wait9")
    assert not path.exists()
    events.close_wait("t_abc123", "prompt")  # a card that the board lost never holds the wait open
    assert decisions.wait("t_abc123") is None


def test_a_board_that_does_not_answer_leaves_the_marker_for_the_next_flush(board, monkeypatch):
    path = marker(board, comments=(adhoc.STALLED + "no result.",))
    real = core.kanban

    def busy(*args, **kwargs):
        raise core.CommandError("database is locked")
    monkeypatch.setattr(core, "kanban", busy)
    with pytest.raises(core.CommandError):
        events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123") is None and path.exists()
    monkeypatch.setattr(core, "kanban", real)
    events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123")["opened"] == "stalled" and not path.exists()


def test_a_run_that_waits_already_only_loses_the_file(board):
    stored.wait("t_abc123")
    path = marker(board)
    events.carry_wait("t_abc123")
    assert len(decisions.waits()) == 1 and not path.exists()
    assert board["cards"]["t_wait9"] == "archived"  # the old wait card: the run's new wait has its own
