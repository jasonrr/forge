"""Small helpers for the opt-in interactive launch checks."""
import json
import os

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
    return any(line.strip() in (reply, f"• {reply}") for line in screen.splitlines())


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
