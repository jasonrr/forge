"""A fake ACP agent on stdio, so relay tests need no real agent (tests/test_relay.py)."""

import base64
import json
import os
import sys
import time


def send(message):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    sys.stdout.flush()


def update(body):
    send({"method": "session/update", "params": {"sessionId": "s1", "update": body}})


def chunk(text):
    update({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}})


def read():
    line = sys.stdin.readline()
    if not line:
        sys.exit(0)
    return json.loads(line)


def read_until(match):
    while True:
        message = read()
        if match(message):
            return message


PLAIN = [
    {"optionId": "allow_once", "name": "Allow once", "kind": "allow_once"},
    {"optionId": "allow_always", "name": "Always allow", "kind": "allow_always"},
    {"optionId": "reject_once", "name": "Deny", "kind": "reject_once"},
]
QUESTION = [  # what pi's forge_ask and omp's ask send: every answer is an allow_once option
    {"optionId": "red", "name": "red", "kind": "allow_once"},
    {"optionId": "blue", "name": "blue", "kind": "allow_once"},
    {"optionId": "green", "name": "green", "kind": "allow_once"},
    {"optionId": "none", "name": "neither", "kind": "reject_once"},
]


def ask(request_id, options=PLAIN, name=None):
    send({"id": request_id, "method": "session/request_permission", "params": {
        "sessionId": "s1",
        "toolCall": {"toolCallId": "t1", "title": "touch x", "kind": "execute", "status": "pending",
                     **({"name": name} if name else {})},
        "options": options}})


def done(status, option=None):
    update({"sessionUpdate": "tool_call_update", "toolCallId": "t1", "status": status, "rawOutput": option})


def form(want):
    """What claude-agent-acp 0.117.1 sends for AskUserQuestion to a client that announced elicitation.form (seen live)."""
    properties = {}
    for i, (question, many, options) in enumerate(want):
        choices = [{"const": o, "title": o, "description": f"You prefer {o}."} for o in options]
        properties[f"question_{i}"] = {"title": "Color", **({"description": question} if len(want) > 1 else {}),
                                       **({"type": "array", "items": {"anyOf": choices}} if many else {"type": "string", "oneOf": choices})}
        properties[f"question_{i}_custom"] = {"type": "string", "title": "Other"}
    return {"mode": "form", "sessionId": "s1", "toolCallId": "t1", "requestedSchema": {"type": "object", "properties": properties},
            "message": want[0][0] if len(want) == 1 else "Please answer the following questions."}


last_model_call = client = None
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"fake picture one").decode()
PNG2 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"fake picture two").decode()


def image(data):
    return {"type": "image", "mimeType": "image/png", "data": data}


def picture(text):
    """The answers that carry a picture, each in place of the usual one."""
    if text in ("PICTURE", "PICTURE2"):
        chunk_image = image(PNG if text == "PICTURE" else PNG2)
        update({"sessionUpdate": "agent_message_chunk", "content": chunk_image})
    elif text == "BADPICTURE":
        update({"sessionUpdate": "agent_message_chunk", "content": image(base64.b64encode(b"just text").decode())})
    elif text == "TOOLPICTURE":
        update({"sessionUpdate": "tool_call", "toolCallId": "t2", "title": "screenshot", "kind": "execute", "status": "pending"})
        update({"sessionUpdate": "tool_call_update", "toolCallId": "t2", "status": "completed", "content": [
            {"type": "content", "content": {"type": "text", "text": "shot"}},
            {"type": "content", "content": image(PNG)}]})
    else:
        return False
    return True


def prompt(message):
    blocks = message["params"]["prompt"]
    text = blocks[0]["text"]
    if "DIE" in text:
        sys.exit(3)
    if text.startswith("PERMIT "):  # one request with the given name and options; the answer it got comes back as a chunk
        want = json.loads(text.removeprefix("PERMIT "))
        ask(100, want.get("options", PLAIN), want.get("name"))
        outcome = read_until(lambda m: m.get("id") == 100 and "method" not in m)["result"]["outcome"]
        done("failed" if outcome.get("optionId") in (None, "reject_once") else "completed", outcome.get("optionId"))
        chunk(json.dumps(outcome))
        send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return
    if text.startswith("FORM "):  # one form; the answer it got comes back as a chunk
        want = json.loads(text.removeprefix("FORM "))
        send({"id": 0, "method": "elicitation/create", "params": form(want) if isinstance(want, list) else want})
        chunk(json.dumps(read_until(lambda m: m.get("id") == 0 and "method" not in m)["result"]))
        send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return
    if text.startswith("LATE "):  # codex-acp's request_user_input_async: the question stays open after its turn
        send({"id": 0, "method": "elicitation/create", "params": json.loads(text.removeprefix("LATE "))})
        send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return
    if text.startswith("LATEWORK "):  # the same, and the turn goes on until it is stopped
        send({"id": 0, "method": "elicitation/create", "params": json.loads(text.removeprefix("LATEWORK "))})
        read_until(lambda m: m.get("method") == "session/cancel")
        send({"id": message["id"], "result": {"stopReason": "cancelled"}})
        return
    if text == "CLIENT":
        chunk(json.dumps(client))
        send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return
    if text.startswith("MODE "):  # the agent's permission mode changes
        update({"sessionUpdate": "current_mode_update", "currentModeId": text.removeprefix("MODE ")})
        send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return
    if picture(text):
        send({"id": message["id"], "result": {"stopReason": "end_turn"}})
        return
    for word, options in (("ASK", PLAIN), ("CHOOSE", QUESTION)):
        if word in text:
            ask(100, options)
            answer = read_until(lambda m: m.get("id") == 100 and "method" not in m)
            option = answer["result"]["outcome"].get("optionId")
            done("failed" if option in (None, "reject_once", "none") else "completed", option)
    if "WITHDRAW" in text:
        ask(101)
        time.sleep(0.2)
        send({"method": "$/cancel_request", "params": {"requestId": 101}})
        done("completed")
    if "MODEL" in text:
        chunk(json.dumps(last_model_call) if last_model_call else "none")
    elif "SESSIONENV" in text:
        chunk(" ".join(f"{name}={os.environ.get(name)}" for name in
                       ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_USE_BEDROCK")))
    elif "ENV" in text:
        chunk(" ".join(f"{name}={os.environ.get(name)}" for name in
                       ("MUSTER_RELAY", "HC_TERMINAL_ID", "MUSTER_PANE", "ANTHROPIC_API_KEY", "FORGE_NEVER_ASK", "CODEX_CONFIG")))
    else:
        chunk("got: ")
    chunk(text)
    if len(blocks) > 1:
        chunk("".join(f" [image {b['mimeType']} {len(b['data'])}]" if b["type"] == "image" else f" [{b['type']}]" for b in blocks[1:]))
    stop = "end_turn"
    if "SLOW" in text:
        read_until(lambda m: m.get("method") == "session/cancel")
        stop = "cancelled"
    send({"id": message["id"], "result": {"stopReason": stop}})
    if "DEAF" in text:  # stop reading, so a big write to this adapter fills the pipe
        time.sleep(600)


def thread_status(kind):
    update({"sessionUpdate": "session_info_update", "_meta": {"codex": {"threadStatus": {"type": kind}}}})


def late(message):
    """An answer to a LATE question. As codex-acp 2.15.0 (seen live): an accepted one starts a turn that no prompt asked for."""
    result = message.get("result") or {"error": message.get("error")}
    if result.get("action") != "accept":
        chunk(json.dumps(result))
        return
    thread_status("active")
    chunk(json.dumps(result))
    if result["content"].get("question_0") == "Hang":  # an app-server that crashed: no status comes
        return
    if result["content"].get("question_0") == "Blue":  # works until it is stopped
        read_until(lambda m: m.get("method") == "session/cancel")
    thread_status("systemError" if result["content"].get("question_0") == "Crash" else "idle")


def main():
    while True:
        message = read()
        method = message.get("method")
        if method == "initialize":
            global client
            client = message["params"]["clientCapabilities"]
            capabilities = {"loadSession": True}
            if "--takes-images" in sys.argv:
                capabilities["promptCapabilities"] = {"image": True}
            send({"id": message["id"], "result": {"protocolVersion": 1, "agentCapabilities": capabilities,
                                                  "agentInfo": {"name": "fake", "version": "1"}}})
        elif method == "session/new":
            if "--mode-first" in sys.argv:
                update({"sessionUpdate": "current_mode_update", "currentModeId": "default"})
            send({"id": message["id"], "result": {"sessionId": "s1", "modes": {"currentModeId": "auto"}}})
        elif method == "session/load":
            if message["params"]["sessionId"] == "bad":
                send({"id": message["id"], "error": {"code": -32602, "message": "no such session"}})
                continue
            chunk("earlier")
            if "--takes-images" in sys.argv:
                update({"sessionUpdate": "user_message_chunk", "content": {"type": "image", "data": "REPLAYEDBYTES", "mimeType": "image/png"}})
            send({"id": message["id"], "result": {"modes": {"currentModeId": "auto"}}})
        elif method == "session/set_mode":
            send({"id": message["id"], "result": {}})
        elif method == "session/set_config_option":
            global last_model_call
            last_model_call = message["params"]
            if last_model_call["value"] == "bad":
                send({"id": message["id"], "error": {"code": -32602, "message": "Invalid value for config option model: bad"}})
            elif last_model_call["value"] != "deaf":
                send({"id": message["id"], "result": {"configOptions": []}})
        elif method == "session/prompt":
            prompt(message)
        elif method is None and message.get("id") == 0:
            late(message)


main()
