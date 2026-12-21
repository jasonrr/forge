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
