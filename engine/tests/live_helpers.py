"""Small helpers for the opt-in interactive launch checks."""
import json
import os
import time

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
            evidence = sample()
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
        "withheld_for_present": submit.get("withheldFor") is not None,
    }
