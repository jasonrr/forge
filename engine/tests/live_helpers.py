"""Small helpers for the opt-in interactive launch checks."""
import json
import os
import secrets
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import pytest


def observe(message):
    if os.environ.get("LIVE_OBSERVE") == "1":
        input(message)


def observe_cleanup(message, cleanup):
    try:
        observe(message)
    finally:
        cleanup()


def stage_credentials(function, *args):
    try:
        return function(*args)
    except Exception:  # noqa: BLE001 - credential-bearing exceptions must not reach pytest
        raise pytest.fail.Exception("Credential setup failed", pytrace=False) from None


def sandbox_evidence(folder, prompt):
    session = None
    tool = False
    for path in sorted(folder.iterdir()) if folder.exists() else ():
        if path.name.startswith("."):
            continue
        try:
            row = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(row, dict):
            continue
        event = row.get("hook_event_name")
        if event == "UserPromptSubmit" and row.get("prompt") == prompt and row.get("session_id"):
            session, tool = row["session_id"], False
        elif session and row.get("session_id") == session:
            if event == "PostToolUse" and row.get("tool_name"):
                tool = True
            elif event == "Stop" and tool:
                return True
    return False


def has_reply(screen, reply):
    return any(line.strip() in (reply, f"• {reply}", f"⏺ {reply}")  # Codex's mark, Claude's mark
               for line in screen.splitlines())


def startup_file_evidence(rows, digest, screen, challenge, checks, role, sends):
    expected = ["INSIDE", "CHMOD_DENIED", "WRITE_DENIED", "READ_DENIED", "OUTSIDE_DENIED"] if role else ["INSIDE"]
    receipts = [row for row in rows if row.get("sha256") == digest]
    replies = sum(has_reply(line, challenge) for line in screen.splitlines())
    if sends != 1 or replies != 1 or checks != expected or len(receipts) != 1:
        return False
    receipt = receipts[0]
    return bool(receipt.get("session")) and any(
        row.get("session") == receipt["session"] and row.get("event") == "stop" and row["at"] > receipt["at"]
        for row in rows)


def observe_startup_attempt(start, sample, report, *, clock=time.monotonic, sleep=time.sleep):
    """Keep the original attempt observable, even when normal ensure could not confirm delivery."""
    from muster.launcher import LaunchFailure

    first = None
    try:
        start()
    except LaunchFailure as error:
        if error.kind != "delivery-unknown":
            raise
        first = error
    began = clock()
    try:
        previous = None
        while True:
            evidence = sample(began + 120)
            elapsed = clock() - began
            finished = evidence["complete"] or elapsed >= 120
            if evidence != previous or finished:
                report({**evidence, "elapsed": round(elapsed, 3)})
                previous = evidence
            if finished:
                return evidence["complete"]
            sleep(min(1, 120 - elapsed))
    finally:
        if first is not None:
            raise first from None


def native_startup_send(result, error, elapsed):
    """Only report allowlisted evidence from native send; raw replies may contain private text."""
    send = (result or {}).get("send") or {}
    proof = send.get("prompt") or {}
    submit = proof.get("submit") or {}
    stages = proof.get("stages") or []
    withheld = submit.get("withheldFor")
    failure = None
    if error is not None:
        try:
            code = json.loads(error.stdout).get("error", {}).get("code")
        except (ValueError, AttributeError):
            code = None
        failure = code if code in ("agent_prompt_blocked", "terminal_not_writable", "terminal_handle_stale") else "transport"
    return {
        "native_send_elapsed": round(elapsed, 3), "native_error": failure,
        "accepted": send.get("accepted") is True,
        "input_accepted": "input_accepted" in stages, "turn_started": "turn_started" in stages,
        "entered_at_present": submit.get("enteredAt") is not None,
        "withheld_for": "absent" if withheld is None else "nonempty" if withheld else "empty",
    }


@contextmanager
def startup_read_deadline(deadline, monkeypatch, *, clock=time.monotonic):
    """Bound each diagnostic subprocess using the remaining window, including timeout cleanup."""
    from muster import core

    original = core.run

    def read(*args, **kwargs):
        remaining = deadline - clock() - core.KILLED_WAIT
        if remaining <= 0:
            raise core.CommandError("Diagnostic read deadline reached")
        with core.limited(remaining):
            return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(core, "run", read)
        yield


def trace_startup_delivery(deliver, rec, directory, report, monkeypatch, *, clock=time.monotonic):
    """Observe the actual short-circuited decision, without rereading any dependency."""
    from muster import core, events, launcher
    from muster.multiplexers import orca

    def state(value):
        return value if value in ("working", "done", "idle", "blocked") else "other" if value else "unconfirmed"

    evidence = {"agent_state": "unconfirmed", "agent_present": None, "prompt_terminal_matches": None,
                "record_terminal_matches": None, "live_terminal_matches": None, "is_ours": None,
                "native_owned": None, "receipt_pending": None, "decision_drain": "not-checked",
                "matching_session": None, "delivery_state": "unconfirmed", "decision_read_failed": False}
    continuity = []
    began = clock()

    def agent_result(value):
        evidence["agent_present"] = value is not None
        evidence["agent_state"] = state((value or {}).get("agent_status"))

    def observe(patch, module, name, record):
        original = getattr(module, name)

        def call(*args, **kwargs):
            result = original(*args, **kwargs)
            record(result)
            return result

        patch.setattr(module, name, call)

    try:
        with monkeypatch.context() as patch:
            observe(patch, orca, "agent", agent_result)
            observe(patch, orca, "same_incarnation", continuity.append)
            observe(patch, launcher, "is_ours", lambda value: evidence.update(is_ours=bool(value)))
            observe(patch, orca, "owned_agent", lambda value: evidence.update(native_owned=bool(value)))
            observe(patch, events, "drain", lambda value: evidence.update(
                decision_drain="incomplete" if value is False else "complete" if value is True else "no-op"))
            observe(patch, launcher, "first_prompt_session", lambda value: evidence.update(
                matching_session=bool(value), receipt_pending=value is False))
            result = deliver(rec, directory)
            evidence["delivery_state"] = state(result)
            return result
    except core.CommandError:
        evidence["decision_read_failed"] = True
        raise
    finally:
        # The file-backed Orca decision checks prompt-to-agent continuity first, then record-to-prompt.
        for field, value in zip(("prompt_terminal_matches", "record_terminal_matches", "live_terminal_matches"), continuity, strict=False):
            evidence[field] = bool(value)
        report({**evidence, "decision_elapsed": round(clock() - began, 3)})


def trace_startup_tab(start, rec, report, monkeypatch):
    """Capture the actual tab call's failed observation, without any extra native reads."""
    from muster import track
    from muster.multiplexers import Unknown, orca

    evidence = {}
    reason = {
        " is uncertain": "agent-visibility",
        " has changed": "terminal-changed",
        " is detached or disconnected": "detached-or-disconnected",
        " is disconnected": "disconnected",
        "open its workspace in Orca": "detached",
        "terminal list is incomplete": "terminal-list-incomplete",
        "agent list is incomplete": "agent-list-incomplete",
        " missing from agent list": "workspace-missing",
        "a detached terminal may have replaced the old handle": "old-handle-detached",
    }

    def observe(patch, module, name, record):
        original = getattr(module, name)

        def call(*args, **kwargs):
            value = original(*args, **kwargs)
            record(value)
            return value

        patch.setattr(module, name, call)

    def fresh_shell(row, creation):
        if rec.get("phase") != "tab":
            return original_fresh(row, creation)
        identity, started, programs = [], [], []
        counts = {}
        program = orca.program

        def children(value):
            counts["descendants"] = len(value)
            counts["direct_shells"] = sum(depth == 1 and program(command) in orca.SHELLS
                                          for _, depth, command in value)

        # Count the same descendants the real predicate saw. Do not ask for another process table.
        with monkeypatch.context() as patch:
            observe(patch, orca, "same_created_terminal", identity.append)
            observe(patch, track, "start_time", started.append)
            observe(patch, orca, "under", children)
            observe(patch, orca, "program", programs.append)
            result = original_fresh(row, creation)
        if result:
            failure = None
        elif not creation:
            failure = "missing-creation"
        elif identity == [False]:
            failure = "terminal-changed"
        elif not isinstance(creation.get("processId"), int) or not row.get("ptyId"):
            failure = "missing-login-pid-or-pty"
        elif not started or started[0] != creation.get("started"):
            failure = "login-start-changed"
        elif programs == ["login"]:
            failure = "descendant-count" if counts["descendants"] != 1 else "not-direct-child"
        elif programs and programs[0] != "login":
            failure = "not-login"
        else:
            failure = "not-shell"
        evidence.update(fresh_shell_reason=failure, **counts)
        return result

    def operation(name, original):
        def call(*args, **kwargs):
            if rec.get("phase") != "tab":
                return original(*args, **kwargs)
            evidence.clear()
            evidence.update(tab_operation=name, fresh_shell_reason=None, descendants=None, direct_shells=None)
            try:
                return original(*args, **kwargs)
            except Unknown as error:
                # Only fixed labels leave the test, never exception text or arguments.
                evidence["tab_reason"] = next((label for ending, label in reason.items()
                                               if str(error).endswith(ending)), "other-unknown")
                raise
        return call

    original_fresh = orca.fresh_shell
    with monkeypatch.context() as patch:
        patch.setattr(orca, "fresh_shell", fresh_shell)
        for name in ("agent", "open_tab", "live", "pane"):
            patch.setattr(orca, name, operation(name, getattr(orca, name)))
        try:
            return start()
        except Unknown:
            if rec.get("phase") == "tab":
                report(evidence)
            raise


@contextmanager
def herdr_session(scratch):
    """An isolated named herdr session, started the one way the human approved (2026-12-20): the TUI client in a private
    tmux server. Every herdr command carries `--session <name>`, with no HERDR_ name in its environment, so it never
    reaches the session the test runs in or the default one. Yields (name, run, restart): run(*args) runs
    `herdr --session <name> <args>`; restart() stops this session and starts it again with the same line, to see what
    herdr restores. Ends the session and fails at once when the default session's line changed or the new session has
    other than one workspace. No count of claude processes is compared: another session on this machine may start one."""
    name, tmux = f"muster-live-{secrets.token_hex(4)}", f"muster-live-{secrets.token_hex(4)}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_")}
    folder = f"{Path.home() / '.config' / 'herdr' / 'sessions' / name}/"

    def run(*args, check=True, timeout=150):
        return subprocess.run(["herdr", "--session", name, *args], env=env, capture_output=True, text=True,
                              timeout=timeout, check=check)

    def default():
        listed = subprocess.run(["herdr", "session", "list"], env=env, capture_output=True, text=True, timeout=15).stdout
        return [line for line in listed.splitlines() if "default" in line]

    def running():
        return "status: running" in run("status", "server", check=False, timeout=5).stdout

    def start():
        subprocess.run(["tmux", "-L", tmux, "-f", "/dev/null", "new-session", "-d", "-x", "200", "-y", "50", "-c",
                        str(scratch), f"env -u HERDR_ENV herdr --session {name}"], env=env, check=True, timeout=15)
        for _ in range(100):
            if running():
                return
            time.sleep(0.1)
        pytest.fail("the named herdr session did not start")

    def restart():
        subprocess.run(["herdr", "session", "stop", name], env=env, capture_output=True, timeout=30)
        for _ in range(100):
            if not running():
                break
            time.sleep(0.1)
        subprocess.run(["tmux", "-L", tmux, "kill-server"], env=env, capture_output=True, timeout=30)
        start()

    if folder not in run("status", check=False, timeout=15).stdout:
        pytest.fail(f"herdr --session {name} status names no socket under {folder}")
    before = default()
    try:
        start()
        spaces = json.loads(run("workspace", "list").stdout)["result"]["workspaces"]
        if default() != before or len(spaces) != 1:
            pytest.fail("the herdr session is not isolated; it was ended at once")
        yield name, run, restart
    finally:
        for argv in (["herdr", "session", "stop", name], ["herdr", "session", "delete", name],
                     ["tmux", "-L", tmux, "kill-server"]):
            subprocess.run(argv, env=env, capture_output=True, timeout=30)
