"""events: hooks in a muster pane open one request of kind "wait" per wait, and no card."""

import argparse
import io
import json
import os
import time

import pytest

import muster.adhoc as adhoc
import muster.bridge as bridge
import muster.carries as carries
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
OLD_WAIT = "t_0000a009"  # the card that an older muster posted beside the wait
RUN = {k: v for k, v in LINKS.items() if k != "issue"} | {"branch": "fix/x"}  # an ad-hoc run's link


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """git as the run sees it."""
    git_dir = tmp_path / "gitdir"
    git_dir.mkdir()
    (git_dir / core.CARD_FILE).write_text(json.dumps(LINKS))
    state = {"calls": [], "git_dir": git_dir}

    def fake_run(argv, timeout=300):
        state["calls"].append(argv)
        if argv[0] == "git":
            return f"{git_dir}\n"
        raise AssertionError(argv)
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


def test_a_long_question_is_kept_whole(machine, monkeypatch):
    """The human reads the whole reason; a cut here would end a question mid-sentence."""
    question = "The brief says no PR, but the tracker closes only on a PR. " * 8 + "Which do you want?"
    wait("notification", message=question)
    assert decisions.wait("t_abc123")["detail"] == question


def test_a_second_notification_while_one_is_open_makes_no_wait(machine, monkeypatch):
    wait("notification")
    wait("notification")
    assert stored.waits("t_abc123") == ["open"]


def test_notification_outside_a_muster_worktree_succeeds_with_only_git_commands(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(core, "run", lambda argv: calls.append(argv) or f"{tmp_path}\n")
    assert hook(monkeypatch, "notification") == 0
    assert all(c[0] == "git" for c in calls)


def test_an_unreadable_links_file_is_logged_and_never_fails_the_agent(machine, monkeypatch):
    (machine["git_dir"] / core.CARD_FILE).write_text("{not valid json")
    assert hook(monkeypatch, "notification") == 0
    assert events.log_path().read_text()
    assert [c for c in machine["calls"] if c[0] != "git"] == []


def test_a_question_after_done_still_pages(machine, monkeypatch):
    """The pull request is still in review after done; a reviewer's follow-up makes the agent ask again."""
    stored.put("t_abc123", "finished")
    assert wait("notification") == 0
    assert stored.waits("t_abc123") == ["open"]


def test_no_wait_once_the_run_card_is_archived(machine, monkeypatch):
    stored.put("t_abc123", "gone")
    assert wait("notification") == 0
    assert decisions.wait("t_abc123") is None


def test_a_wait_opens_while_the_run_card_is_blocked(machine, monkeypatch):
    stored.block("t_abc123")
    assert wait("notification") == 0
    assert stored.waits("t_abc123") == ["open"]


def test_a_run_link_without_an_issue_names_its_branch(machine):
    """the run hooks reuse open_wait for an ad-hoc run, which has a branch and no issue."""
    events.open_wait(RUN, "why", "t_abc123:wait:1", "asked")
    assert decisions.wait("t_abc123")["title"] == "acme/app fix/x waiting for you"


def test_a_wait_takes_the_human_title_from_its_links(machine):
    """The human reads this title first; links files from before "title" fall back (tests above)."""
    events.open_wait(RUN | {"title": "Series research"}, "Which repo?", "t_abc123:wait:1", "asked")
    assert decisions.wait("t_abc123")["title"] == "Series research"


# --- a wait is a request of kind "wait" ---

def ask(opened="asked", key="t_abc123:wait:1"):
    return events.open_wait(RUN, "Why?", key, opened)


def test_open_wait_makes_one_request_that_says_what_opened_it(machine):
    ask()
    wait = decisions.wait("t_abc123")
    assert {k: wait[k] for k in ("kind", "status", "opened", "detail", "key")} == {
        "kind": "wait", "status": "open", "opened": "asked", "detail": "Why?", "key": "t_abc123:wait:1"}
    assert "card" not in wait  # the request alone: no card is made or blocked for it


def test_a_second_open_while_one_is_open_makes_no_second_wait(machine):
    ask()
    ask("idle", "t_abc123:wait:2")
    assert len(decisions.waits()) == 1 and decisions.wait("t_abc123")["opened"] == "asked"


def test_close_wait_ends_the_request(machine):
    ask()
    rid = decisions.wait("t_abc123")["id"]
    events.close_wait("t_abc123", "prompt")
    assert decisions.wait("t_abc123") is None
    assert decisions.load(rid)["status"] == "done" and decisions.load(rid)["outcome"] == "prompt"
    assert events.close_wait("t_abc123", "prompt").endswith("no wait open") and machine["calls"] == []


def test_a_wait_of_an_older_muster_ends_and_its_card_is_left_alone(machine):
    card = config.data_dir() / "cards" / "muster" / f"{stored.old_card(OLD_WAIT, 'blocked')}.json"
    before = card.read_bytes()
    stored.wait("t_abc123", copy=OLD_WAIT)
    events.close_wait("t_abc123", "prompt")
    assert stored.waits("t_abc123") == ["done"]
    assert card.read_bytes() == before and machine["calls"] == []


def test_a_run_that_is_gone_gets_no_wait(machine):
    stored.put("t_abc123", "gone")
    ask()
    assert decisions.waits() == []


def test_open_wait_refuses_a_word_that_is_no_opener(machine):
    with pytest.raises(ValueError):
        ask("other")
    assert decisions.waits() == []


def test_a_wait_is_in_no_list_of_requests(machine):
    ask()
    assert decisions.open_requests(orchestrated=True) == [] and decisions.for_run_card("t_abc123") == []
    assert inbox.requests() == []
    assert [r["kind"] for r in decisions.read_all(False, waits=True)] == ["wait"]


def test_a_wait_that_fails_to_open_keeps_its_event_queued(machine, monkeypatch):
    """events.moved raises, so runs.drain keeps the saved event until the run has its wait."""
    def moved():  # "bridged": a move that an older muster saved names it, and nothing reads it
        events.moved("t_abc123", ("working",), "asking",
                     {"detail": "Why?", "key": "t_abc123:wait:1", "opened": "asked", "bridged": True}, ["open_wait"])
    failed = stored.break_waits(monkeypatch, 1)
    with pytest.raises(core.CommandError, match="no wait opened"):
        moved()
    assert failed == ["Why?"] and decisions.wait("t_abc123") is None
    moved()
    assert stored.waits("t_abc123") == ["open"]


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


def test_permission_goes_to_the_bridge_before_any_board_call(machine, monkeypatch):
    seen = []
    monkeypatch.setattr(bridge, "wait", lambda directory, link, payload: seen.append((directory, link, payload)) or 0)
    assert run_hook(monkeypatch, "permission", hook_event_name="PermissionRequest", **ASK) == 0
    run_dir = runs.run_dir("t_abc123")
    assert seen[0][0] == run_dir and seen[0][1] == adhoc.as_link(runs.load("t_abc123"))
    assert seen[0][2]["tool_name"] == "AskUserQuestion"


def test_permission_outside_a_muster_worktree_prints_nothing(machine, monkeypatch, capsys):
    monkeypatch.setattr(core, "run", lambda argv: (_ for _ in ()).throw(core.CommandError("not a repo")))
    assert hook(monkeypatch, "permission", **ASK) == 0
    assert capsys.readouterr().out == ""


def test_a_permission_prompt_hook_opens_a_wait(machine, monkeypatch):
    assert run_hook(monkeypatch, "notification", notification_type="permission_prompt") == 0
    [entry] = runs.pending("t_abc123")
    assert "bridged" not in json.loads(entry.read_text())
    runs.drain("t_abc123")  # the hook saves, the flush delivers
    assert stored.waits("t_abc123") == ["open"]


def test_a_hook_in_an_old_issue_worktree_does_nothing(machine, monkeypatch):
    for event in ("stop", "notification"):
        assert hook(monkeypatch, event) == 0
    assert [c for c in machine["calls"] if c[0] != "git"] == []


def marker(machine, comments=("Which base branch?",), when=None):
    """The marker file as the old code left it: the id of the wait's card, and that card's file."""
    stored.old_card(OLD_WAIT, "blocked", text=comments[-1] if comments else None)
    path = runs.run_dir("t_abc123") / "muster-wait"
    path.write_text(OLD_WAIT)
    if when:
        os.utime(path, (when, when))
    return path


def test_a_marker_file_becomes_the_runs_wait_once(machine):
    path = marker(machine, when=1_000_000)
    events.carry_wait("t_abc123")
    events.carry_wait("t_abc123")
    waits = decisions.waits()
    assert len(waits) == 1 and not path.exists()
    assert (waits[0]["opened"], waits[0]["detail"], waits[0]["created_at"]) == ("asked", "Which base branch?", 1_000_000)
    assert "card" not in waits[0]


def test_the_carry_reads_what_opened_the_wait_from_the_cards_text(machine):
    for text, want in ((adhoc.STALLED + "no result.", "stalled"),
                       (conflicts.CANNOT + "PR #1 at abc. Fix the cause", "conflicts"),
                       (adhoc.note_text("coder") + "no network.", "note")):
        marker(machine, comments=(text,))
        events.carry_wait("t_abc123")
        wait = decisions.wait("t_abc123")
        assert wait["opened"] == want
        decisions.transition(wait["id"], ("open",), "done", outcome="test")


def test_an_empty_marker_and_a_run_that_is_gone_get_no_wait(machine):
    path = marker(machine)
    path.write_text("")
    events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123") is None and not path.exists()
    stored.put("t_abc123", "gone")
    path = marker(machine)
    events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123") is None and not path.exists()


def test_a_card_file_that_is_gone_is_carried_as_asked(machine):
    path = marker(machine)
    (config.data_dir() / "cards" / "muster" / f"{OLD_WAIT}.json").unlink()
    events.carry_wait("t_abc123")
    wait = decisions.wait("t_abc123")
    assert (wait["opened"], wait["detail"]) == ("asked", "The agent is waiting for you.")
    assert not path.exists()
    events.close_wait("t_abc123", "prompt")
    assert decisions.wait("t_abc123") is None


def test_a_card_file_that_cannot_be_read_leaves_the_marker_for_the_next_flush(machine, monkeypatch):
    path = marker(machine, comments=(adhoc.STALLED + "no result.",))
    real = carries.left

    def unreadable(card):
        raise OSError("permission denied")
    monkeypatch.setattr(carries, "left", unreadable)
    with pytest.raises(OSError):
        events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123") is None and path.exists()
    monkeypatch.setattr(carries, "left", real)
    events.carry_wait("t_abc123")
    assert decisions.wait("t_abc123")["opened"] == "stalled" and not path.exists()


def test_a_run_that_waits_already_only_loses_the_file(machine):
    stored.wait("t_abc123")
    path = marker(machine)
    events.carry_wait("t_abc123")
    assert len(decisions.waits()) == 1 and not path.exists()
    # the old card file is left as it is
    assert (config.data_dir() / "cards" / "muster" / f"{OLD_WAIT}.json").exists()


def test_filed_prompt_binds_the_role_until_a_session_reset(machine):
    from muster import launcher, progress

    card = "t_abc123"
    directory = runs.run_dir(card)
    folder = directory / "cache" / "events"
    folder.mkdir(parents=True)
    launch = {"kind": "pi", "sha256": decisions.text_sha("brief"), "prompt": {"at": time.time() - 5}}
    core.save_json(directory / "run.json", {**runs.load(card), "launch": launch})
    name = str(int(time.time() * 1000)).zfill(15)

    def file(index, event, **payload):
        (folder / f"{name}{index:06d}-{event}").write_text(json.dumps({"session_id": "native", **payload}))
        events.drain(directory)

    progress.launched(card, directory, "sha")
    file(0, "prompt", hook_event_name="Heartbeat", prompt="brief")
    assert launcher.first_prompt_session(directory, launch) is None
    beat = progress.mtimes(card)["beat"]
    file(9, "prompt", hook_event_name="SubagentActivity", prompt="brief")
    assert launcher.first_prompt_session(directory, launch) is None
    assert "tool" in progress.mtimes(card)
    assert "prompt" not in progress.mtimes(card)
    assert progress.mtimes(card)["beat"] == beat
    file(1, "prompt", hook_event_name="UserPromptSubmit", prompt="brief")
    assert launcher.first_prompt_session(directory, launch) == "native"
    file(2, "session-end", hook_event_name="SessionEnd", reason="clear", orchestrator=True)
    assert launcher.first_prompt_session(directory, launch) == "native"
    file(3, "session-end", hook_event_name="SessionEnd", reason="clear")
    assert launcher.first_prompt_session(directory, launch) is None
    assert runs.pending(card) == []


def test_filed_prompt_settles_only_its_session_and_unbound_questions(machine, monkeypatch):
    from muster import pipeline

    card = "t_abc123"
    own = decisions.create("question", card, session="native", hook_binding="own")
    other = decisions.create("question", card, session="other", hook_binding="other")
    legacy = decisions.create("question", card)
    held = decisions.create("question", card)
    monkeypatch.setattr(pipeline, "load", lambda card: {"request": held["id"]})
    folder = runs.run_dir(card)
    name = str(int((time.time() + 1) * 1000)).zfill(15) + "000000-prompt"
    (folder / name).write_text(json.dumps({"session_id": "native", "hook_event_name": "SubagentActivity"}))
    fd = os.open(folder, os.O_RDONLY)
    try:
        assert events.take(card, fd, name) == ("prompt", None)
    finally:
        os.close(fd)
    assert all(decisions.load(item["id"])["status"] == "open" for item in (own, other, legacy, held))
    (folder / name).write_text(json.dumps({"session_id": "native", "hook_event_name": "UserPromptSubmit", "prompt": "continue"}))
    fd = os.open(folder, os.O_RDONLY)
    try:
        assert events.take(card, fd, name) == ("prompt", None)
    finally:
        os.close(fd)
    assert decisions.load(own["id"])["status"] == "stale"
    assert decisions.load(other["id"])["status"] == "open"
    assert decisions.load(legacy["id"])["status"] == "stale"
    assert decisions.load(held["id"])["status"] == "open"


def test_filed_observation_preserves_time_and_excludes_subagents(machine):
    from muster import launcher

    card = "t_abc123"
    folder = runs.run_dir(card)
    at = int((time.time() - 60) * 1000)
    fd = os.open(folder, os.O_RDONLY)
    try:
        for index, extra in enumerate(({}, {"agent_id": "child"})):
            name = f"{at:015d}{index:06d}-prompt"
            (folder / name).write_text(json.dumps({"session_id": "native", "hook_event_name": "PostToolUseFailure", **extra}))
            assert events.take(card, fd, name) == ("prompt", None)
    finally:
        os.close(fd)
    rows = [r for r in launcher.session_events(folder, 0) if r.get("event") == "tool"]
    assert len(rows) == 1 and rows[0]["at"] == at / 1000
