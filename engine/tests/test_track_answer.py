"""A dialog of a Full access run is held as a request; Home's answer is printed as the hook's decision."""
import json
import os
import signal
import threading
import time

import pytest

from muster import bridge, cli, config, core, decisions, runs
from tests.test_runs import clone, machine  # noqa: F401 - fixtures
from tests.test_track import tree  # noqa: F401 - fixture
from tests.test_track_sessions import QUESTION, card, hook, saved  # noqa: F401 - fixtures

BASH = {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "touch x"}}


@pytest.fixture(autouse=True)
def fast(standalone_home, monkeypatch):
    config.load_file()
    monkeypatch.setattr(bridge, "POLL", 0.01)
    monkeypatch.setattr(bridge, "ALIVE_EVERY", 0.02)
    bridge.TERMINATED.clear()
    mine = signal.getsignal(signal.SIGTERM)
    yield
    signal.signal(signal.SIGTERM, mine)


def when_open(act, polls=0):
    """A thread that calls act(request) once a request is open (and has stayed so for `polls` more looks)."""
    def go():
        for _ in range(500):
            found = decisions.open_requests()
            if found:
                for _ in range(polls):
                    time.sleep(0.02)
                return act(found[0])
            time.sleep(0.01)
    thread = threading.Thread(target=go)
    thread.start()
    return thread


def answer(*argv):
    return when_open(lambda req: cli.standalone(["decisions", "answer", req["id"], *argv]))


def printed(capsys):
    text = capsys.readouterr().out
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]  # `decisions answer` prints too


def decided(capsys):
    [line] = printed(capsys)
    assert line["hookSpecificOutput"]["hookEventName"] == "PermissionRequest"
    return line["hookSpecificOutput"]["decision"]


def test_a_question_is_a_request_and_its_answer_is_printed(card, monkeypatch, capsys):
    seen = {}

    def act(req):
        seen.update(req=req, state=saved(card)["state"])
        cli.standalone(["decisions", "answer", req["id"], "--choice", "Red"])

    thread = when_open(act)
    assert hook(monkeypatch, card, "permission", **QUESTION) == 0
    thread.join()
    req = seen["req"]
    assert seen["state"] == "asking"
    assert req["kind"] == "question" and req["run_card"] == card["card"] and req["run"]["kind"] == "full-access"
    assert req["choices"] == [["Red", "Blue"]] and req["session"] == "s1"
    assert decided(capsys) == {"behavior": "allow", "updatedInput": {
        **QUESTION["tool_input"], "answers": {"Which color?": "Red"}}}


def test_an_approval_is_allowed(card, monkeypatch, capsys):
    seen = {}
    thread = when_open(lambda req: (seen.update(req=req), cli.standalone(["decisions", "answer", req["id"], "--allow"])))
    hook(monkeypatch, card, "permission", **BASH)
    thread.join()
    assert seen["req"]["kind"] == "permission" and "Claude" not in seen["req"]["card"]["why"]
    assert decided(capsys) == {"behavior": "allow"}


def test_an_approval_is_denied_with_a_message(card, monkeypatch, capsys):
    thread = answer("--deny", "--message", "no")
    hook(monkeypatch, card, "permission", **BASH)
    thread.join()
    assert decided(capsys) == {"behavior": "deny", "message": "no"}


def test_a_permission_is_never_denied_on_a_deadline(card, monkeypatch, capsys):
    monkeypatch.setattr(bridge, "PERMISSION_DEADLINE", 0)
    states = []
    thread = when_open(lambda req: (states.append(decisions.load(req["id"])["status"]),
                                    os.kill(os.getpid(), signal.SIGTERM)), polls=5)
    hook(monkeypatch, card, "permission", **BASH)
    thread.join()
    assert states == ["open"] and printed(capsys) == []
    assert decisions.for_run_card(card["card"])[0]["status"] == "stale"


def test_a_chat_timeout_prints_nothing_for_a_permission(card, monkeypatch, capsys):
    answered = {"decision": "deny", "timeout": True, "message": "No answer in time"}
    thread = when_open(lambda req: decisions.transition(req["id"], ("open",), "answered", answer=answered))
    hook(monkeypatch, card, "permission", **BASH)
    thread.join()
    assert printed(capsys) == []
    assert decisions.for_run_card(card["card"])[0]["status"] == "stale"


def test_a_subagents_prompt_is_reported_not_held(card, monkeypatch, capsys):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="go")
    hook(monkeypatch, card, "stop", hook_event_name="Stop", background_tasks=[{"type": "subagent", "status": "running"}])
    assert hook(monkeypatch, card, "permission", agent_id="a1", **BASH) == 0
    from muster import track
    [seen] = track.sessions(card["card"])  # the helper's question lies over the parent's own state (#864)
    assert seen["state"] == "asking" and decisions.open_requests() == [] and printed(capsys) == []


def test_a_prompt_ends_only_its_own_sessions_requests(card, monkeypatch):
    req = decisions.create("question", card["card"], session="s1", run={"kind": "full-access"}, questions=[])
    hook(monkeypatch, card, "prompt", session_id="s2", hook_event_name="UserPromptSubmit")
    assert decisions.load(req["id"])["status"] == "open"
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit")
    assert decisions.load(req["id"])["status"] == "stale"


def test_a_denial_in_the_terminal_ends_the_asking_state(card, monkeypatch, capsys):
    """#474: Claude sends the held hook SIGTERM when the terminal denies (Esc or No) and interrupts the turn; no hook event
    follows (seen live, 2.1.341)."""
    seen, other = {}, {}
    thread = when_open(lambda req: (seen.update(req=req), other.update(decisions.create(
        "permission", card["card"], session="s2", run={"kind": "full-access"})), os.kill(os.getpid(), signal.SIGTERM)), polls=5)
    hook(monkeypatch, card, "permission", address={"multiplexer": "herdr-core", "pane": "t1"}, **BASH)
    thread.join()
    assert decisions.load(seen["req"]["id"])["status"] == "stale" and printed(capsys) == []
    assert decisions.load(other["id"])["status"] == "open"  # another session's request stays
    assert saved(card)["state"] == "stopped" and saved(card)["ask"] is None
    from muster import runs, track
    assert track.reply_to(runs.load(card["card"]), time.time()) is None  # s2's dialog is still open
    decisions.transition(other["id"], ("open",), "stale", outcome="x")
    assert track.reply_to(runs.load(card["card"]), time.time()) is not None


def test_a_crashed_agent_stays_asking_for_gone(card, monkeypatch):
    """Review of #475: the parent watch's SIGTERM after a crash is no denial; gone() checks only working and asking."""
    from muster import track
    track.hooked({"card": card["card"]}, "ask", {**BASH, "session_id": "s1", "pid": 2 ** 22 + 12345}, bridged=True)
    monkeypatch.setattr(track, "alive", lambda pid, started=None: False)
    track.closed(card["card"], "s1")
    assert saved(card)["state"] == "asking"


def test_a_terminal_denial_beats_a_home_tap_not_yet_printed(card, monkeypatch, capsys):
    seen = {}

    def act(req):
        seen["req"] = req
        decisions.transition(req["id"], ("open",), "answered", answer={"decision": "allow"})
        bridge.TERMINATED.append(True)  # the SIGTERM lands before poll looks again

    monkeypatch.setattr(bridge, "POLL", 0.3)
    thread = when_open(act)
    hook(monkeypatch, card, "permission", **BASH)
    thread.join()
    assert decisions.load(seen["req"]["id"])["status"] == "stale" and printed(capsys) == []
    assert saved(card)["state"] == "stopped"


def test_closing_keeps_the_time_of_the_last_event(card, monkeypatch):
    """Re-review of #475: pi and omp stop the hook on an allow too; the agent's next event, stamped before closed runs,
    must still count."""
    from muster import track
    track.hooked({"card": card["card"]}, "ask", {**BASH, "session_id": "s1", "at": 100.0}, bridged=True)
    track.closed(card["card"], "s1")
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", at=101.0)
    assert saved(card)["state"] == "working"


def test_a_dialog_denied_after_a_day_open_reads_waiting(card):
    """#487, seen live 2 of 2 (saved times set back 2 days): an Esc read "idle for 2 days" until the next event. closed
    keeps `at` (see the test above), so the age counts from its own time."""
    from muster import track
    track.hooked({"card": card["card"]}, "ask", {**BASH, "session_id": "s1", "at": time.time() - 2 * 86400}, bridged=True)
    track.closed(card["card"], "s1")
    assert saved(card)["state"] == "stopped"
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "waiting"
    # Review of PR #523: another session stopped a day ago does not make the run read idle.
    track.hooked({"card": card["card"]}, "stop", {"session_id": "s2", "at": time.time() - 86400})
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "waiting"


def test_a_held_dialog_of_the_same_session_keeps_it_asking(card, monkeypatch):
    from muster import track
    track.hooked({"card": card["card"]}, "ask", {**BASH, "session_id": "s1"}, bridged=True)
    held(card)
    track.closed(card["card"], "s1")
    assert saved(card)["state"] == "asking"


def test_answering_in_the_terminal_ends_the_request(card, monkeypatch):
    questions = [bridge.normalize(q) for q in QUESTION["tool_input"]["questions"]]
    req = decisions.create("question", card["card"], session="s1", questions=questions)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", tool_name="AskUserQuestion",
         tool_input=QUESTION["tool_input"])
    done = decisions.load(req["id"])
    assert (done["status"], done["outcome"]) == ("done", "Answered in the pane")


def held(card, **extra):
    return decisions.create("permission", card["card"], session="s1", run={"kind": "full-access"},
                            tool={"name": "Bash"}, tool_sha=bridge.tool_sha("Bash", BASH["tool_input"]), **extra)


def post(monkeypatch, card, **fields):
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUse", **fields)


def test_a_tool_that_ran_ends_its_own_approval_request(card, monkeypatch):
    req = held(card)
    post(monkeypatch, card, tool_name="Bash", tool_input={"command": "ls"})
    post(monkeypatch, card, tool_name="Read", tool_input=BASH["tool_input"])
    assert decisions.load(req["id"])["status"] == "open"  # two parallel tools can run while a dialog is open
    post(monkeypatch, card, tool_name="Bash", tool_input=BASH["tool_input"], session_id="s2")
    assert decisions.load(req["id"])["status"] == "open"
    post(monkeypatch, card, tool_name="Bash", tool_input=BASH["tool_input"])
    done = decisions.load(req["id"])
    assert (done["status"], done["outcome"]) == ("done", "Answered in the pane")


def test_a_parallel_tool_that_starts_late_does_not_end_the_dialog(card, monkeypatch):
    """#467: a tool of the same batch can start well after the dialog opened. A denial interrupts the turn, so no later
    tool is evidence of it (seen live, 2.1.341): only the dialog's own tool and input ends the request."""
    hook(monkeypatch, card, "ask", address={"multiplexer": "herdr-core", "pane": "t1"}, **BASH)
    req = held(card)
    for name, spec in (("Read", {"file_path": "a"}), ("Bash", {"command": "ls"})):
        post(monkeypatch, card, tool_name=name, tool_input=spec, duration_ms=500, at=time.time() + 5)
        assert decisions.load(req["id"])["status"] == "open" and saved(card)["state"] == "asking"
    post(monkeypatch, card, tool_name="Bash", tool_input=BASH["tool_input"], duration_ms=500, at=time.time() + 5)
    done = decisions.load(req["id"])
    assert (done["status"], done["outcome"]) == ("done", "Answered in the pane")
    assert saved(card)["state"] == "working"
    from muster import runs, track
    assert track.reply_to(runs.load(card["card"]), time.time()) is not None


def test_a_held_ask_whose_request_ended_is_over_at_the_next_tool(card, monkeypatch):
    """Review of #475: Home's Deny ends the request and Claude goes on with other tools; the denied tool never ends."""
    from muster import track
    link = {"card": card["card"]}
    track.hooked(link, "ask", {**BASH, "session_id": "s1"}, bridged=True)
    req = held(card)
    post(monkeypatch, card, tool_name="Bash", tool_input={"command": "ls"})
    assert saved(card)["state"] == "asking"  # its request is open: a parallel tool
    decisions.transition(req["id"], ("open",), "done", outcome="Denied · sent to the builder")
    post(monkeypatch, card, tool_name="Bash", tool_input={"command": "ls"})
    assert saved(card)["state"] == "working"


def test_an_unheld_approval_ends_on_its_own_command(card, monkeypatch):
    """A Codex approval is not held; its PermissionRequest input carries a description its PostToolUse lacks."""
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent="codex",
         tool_input={"command": "touch x", "description": "make x"})
    post(monkeypatch, card, tool_name="Bash", tool_input={"command": "ls"}, agent="codex")
    post(monkeypatch, card, tool_name="Bash", tool_input={"command": "touch x", "timeout": 5}, agent="codex")
    assert saved(card)["state"] == "asking"
    post(monkeypatch, card, tool_name="Bash", tool_input={"command": "touch x"}, agent="codex")
    assert saved(card)["state"] == "working"


def test_an_earlier_identical_call_does_not_end_the_second_ones_dialog(card, monkeypatch):
    """#464: the first of two identical calls ends while the second one's dialog is open."""
    hook(monkeypatch, card, "ask", **BASH)
    req = held(card)
    post(monkeypatch, card, tool_name="Bash", tool_input=BASH["tool_input"], duration_ms=60_000)
    assert decisions.load(req["id"])["status"] == "open" and saved(card)["state"] == "asking"
    post(monkeypatch, card, tool_name="Bash", tool_input=BASH["tool_input"], duration_ms=5)
    assert decisions.load(req["id"])["status"] == "open"  # inside AFTER: hooks/track.sh's stamp may lag the event
    post(monkeypatch, card, tool_name="Bash", tool_input=BASH["tool_input"], duration_ms=5, at=time.time() + 5)
    done = decisions.load(req["id"])
    assert (done["status"], done["outcome"]) == ("done", "Answered in the pane")


def test_a_failed_tool_ends_its_own_approval_request(card, monkeypatch):
    req = held(card)
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUseFailure", tool_name="Read", tool_input={})
    assert decisions.load(req["id"])["status"] == "open"  # no duration_ms: only the same tool and input is evidence
    hook(monkeypatch, card, "prompt", hook_event_name="PostToolUseFailure", **{k: BASH[k] for k in ("tool_name", "tool_input")})
    assert (decisions.load(req["id"])["status"], decisions.load(req["id"])["outcome"]) == ("stale", bridge.ENDED)


def test_a_stop_ends_the_sessions_open_requests(card, monkeypatch):
    mine, other = held(card), decisions.create("question", card["card"], session="s2", questions=[])
    hook(monkeypatch, card, "stop", hook_event_name="Stop")
    assert decisions.load(mine["id"])["status"] == "stale" and decisions.load(other["id"])["status"] == "open"


def test_an_ask_event_makes_no_request(card, monkeypatch):
    assert hook(monkeypatch, card, "ask", **QUESTION) == 0
    assert decisions.open_requests() == []


def test_a_session_reset_cuts_off_matching_prompt_evidence(card, monkeypatch):
    from muster import launcher, runs, track

    since = time.time()
    assert hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="before reset") == 0
    assert hook(monkeypatch, card, "session-end", hook_event_name="SessionEnd", reason="clear") == 0
    assert track.delivery_sessions(card["card"]) == []
    assert hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", prompt="after reset") == 0
    directory = runs.run_dir(card["card"])
    assert launcher.seen_at(directory, decisions.text_sha("before reset"), since, "s1") is not None
    assert launcher.seen_at(directory, decisions.text_sha("after reset"), since, "s1") is None



@pytest.mark.parametrize("finish", ["restore", "terminate", "archive"])
def test_an_answer_waits_in_the_same_hook_while_the_worktree_is_unavailable(card, tree, monkeypatch, capsys, finish):
    seen, failures = {}, []
    moved = tree["wt"].with_name("moved")

    def act(req):
        try:
            tree["wt"].rename(moved)
            assert cli.standalone(["decisions", "answer", req["id"], "--choice", "Red"]) == 0
            waiting = decisions.load(req["id"])
            assert waiting["status"] == "answered"
            for _ in range(100):
                time.sleep(0.01)
                current = decisions.load(req["id"])
                assert current["status"] == "answered" and current["delivery"]["phase"] == "waiting"
                if current["alive"] > waiting["alive"]:
                    break
            else:
                raise AssertionError("No heartbeat from the original hook")
            if finish == "restore":
                moved.rename(tree["wt"])
            else:
                if finish == "archive":
                    assert cli.standalone(["archive", card["card"]]) == 1
                    after = decisions.load(req["id"])
                    assert after["status"] == "answered" and after["delivery"] == current["delivery"]
                bridge.TERMINATED.append(True)
            seen.update(req)
        except Exception as error:
            failures.append(error)
            bridge.TERMINATED.append(True)

    thread = when_open(act)
    assert hook(monkeypatch, card, "permission", **QUESTION) == 0
    thread.join()
    assert not failures
    req = decisions.load(seen["id"])
    output, errors = capsys.readouterr()
    if finish == "archive":
        assert "open-agent" in errors
    if finish == "restore":
        assert req["delivery"]["phase"] == "delivered"
        assert output.count("hookSpecificOutput") == 1
    else:
        assert req["delivery"]["phase"] == "failed"
        assert "hookSpecificOutput" not in output


def test_a_dead_held_hook_is_never_replayed_after_restoration(card, tree, monkeypatch, capsys):
    from muster import inbox

    req = held(card, alive=time.time() - decisions.ALIVE_MAX - 1, hook_binding={
        "phase": "waiting", "target": {"session": "s1"}, "revision": {"kind": "question"},
    })
    decisions.transition(req["id"], ("open",), "answered", answer={"decision": "allow"})
    moved = tree["wt"].with_name("moved")
    tree["wt"].rename(moved)
    inbox.sweep()
    ended = decisions.load(req["id"])
    assert ended["delivery"]["phase"] == "failed" and ended["delivery"]["action"]
    moved.rename(tree["wt"])
    inbox.sweep()
    assert decisions.load(req["id"]) == ended and capsys.readouterr().out == ""


def test_a_held_proposal_is_checked_after_admission(card, tree, monkeypatch, capsys):
    path = tree["wt"] / "proposal.md"
    path.write_text("before")
    tool, tool_input = bridge.ASKED, QUESTION["tool_input"]
    sha = bridge.tool_sha(tool, tool_input)
    core.save_json(tree["main"] / ".git" / "worktrees" / tree["wt"].name / core.PIN_FILE, {
        "path": str(path), "digest": decisions.text_sha("before"), "session": "s1", "tool_sha": sha,
    })
    transition = decisions.transition

    def change_after_admission(rid, before, after, **fields):
        result = transition(rid, before, after, **fields)
        if after == "executing" and result[1]:
            path.write_text("after")
        return result

    monkeypatch.setattr(decisions, "transition", change_after_admission)
    thread = answer("--choice", "Red")
    assert hook(monkeypatch, card, "permission", **QUESTION) == 0
    thread.join()
    [request] = decisions.for_run_card(card["card"])
    assert request["delivery"]["phase"] == "failed"
    assert "hookSpecificOutput" not in capsys.readouterr().out


@pytest.mark.parametrize("change", ["move", "branch"])
def test_a_held_approval_cannot_follow_a_relay_to_another_track_or_branch(card, monkeypatch, capsys, change):
    from muster import relay, track

    binding = [card["cwd"]]
    monkeypatch.setenv("MUSTER_RELAY", "r1")
    monkeypatch.setattr(relay, "hook_track", lambda *_: binding[0])
    monkeypatch.setattr(relay, "registry", lambda _: {"track": binding[0], "track_version": 1, "state": "idle"})

    def moved_then_allowed(req):
        if change == "move":
            binding[0] = "/different-track"
        else:
            track.git(card["cwd"], "checkout", "-qb", "other")
        decisions.transition(req["id"], ("open",), "answered", answer={"decision": "allow"})

    thread = when_open(moved_then_allowed)
    hook(monkeypatch, card, "permission", **BASH)
    thread.join(5)
    [req] = decisions.for_run_card(card["card"], "permission")
    assert not printed(capsys)
    assert req["status"] == "failed" and req["delivery"]["phase"] == "failed"
    assert ("changed tracks" if change == "move" else "branch other") in req["outcome"]
