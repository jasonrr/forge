"""A session file line of an agent becomes chat events in the relay's shape.

Each agent writes its own file format; Web Home draws only the relay's events
(design docs/decisions/2026-12-17-terminal-chat.md).
"""

import json
import pathlib
import re

# engine/tests/contract/chat/gate.json holds the proofs; tests/test_chat.py holds these equal to it
LINES = frozenset({
    ("herdr-core", "claude"),
    ("herdr-core", "codex"),
    ("herdr-core", "omp"),
    ("orca", "claude"),
})
INTERRUPT = frozenset({
    ("herdr-core", "claude"),
    ("herdr-core", "codex"),
    ("herdr-core", "omp"),
    ("orca", "claude"),
})

_ROOTS = {
    "claude": (".claude/projects", "*/{id}.jsonl"),
    "codex": (".codex/sessions", "*/*/*/rollout-*-{id}.jsonl"),
    "pi": (".pi/agent/sessions", "*/*_{id}.jsonl"),
    "omp": (".omp/agent/sessions", "*/*_{id}.jsonl"),
}
_ID = re.compile(r"[A-Za-z0-9._-]+")
_HC = re.compile(r'^<hc from="[^"]*">(.*)</hc>$', re.S)
_SKIP = ("# AGENTS.md instructions", "<environment_context>", "<system-reminder>", "<command-",
         "<local-command-", "This session is being continued")
_TITLE_KEYS = ("command", "file_path", "path", "pattern", "description", "query")
_STOP = {"kind": "turn", "stop": "cancelled"}


def ok_id(session_id):
    return isinstance(session_id, str) and _ID.fullmatch(session_id) is not None


def find(kind, session_id, home=None):
    """The newest session file of this agent kind and id, inside the agent's sessions folder, or None."""
    if kind not in _ROOTS or not ok_id(session_id):
        return None
    sub, pattern = _ROOTS[kind]
    root = (pathlib.Path(home) if home else pathlib.Path.home()) / sub
    real = root.resolve()
    hits = []
    for p in root.glob(pattern.format(id=session_id)):
        try:
            if p.is_file() and p.resolve().is_relative_to(real):
                hits.append((p.stat().st_mtime, p))
        except OSError:
            continue
    return max(hits, key=lambda h: h[0])[1] if hits else None


def _said(text):
    if not isinstance(text, str):
        return []
    m = _HC.match(text)
    if m:
        text = m.group(1)
    if not text.strip() or text.startswith(_SKIP):
        return []
    return [{"kind": "said", "text": text, "queued": False}]


def _said_or_stop(text):
    if isinstance(text, str) and text.startswith("[Request interrupted by user"):
        return [dict(_STOP)]
    return _said(text)


def _agent(text):
    if not isinstance(text, str) or not text.strip():
        return []
    chunk = {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text + "\n\n"}}
    return [{"kind": "update", "update": chunk}]


def _call(call_id, name, args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            pass
    detail = ""
    if isinstance(args, dict):
        detail = next((args[k] for k in _TITLE_KEYS if isinstance(args.get(k), str) and args[k]), "")
    elif isinstance(args, str):
        detail = args
    title = f"{name} {' '.join(detail.split())}".strip()[:120] if detail.strip() else str(name)
    update = {"sessionUpdate": "tool_call", "toolCallId": call_id, "title": title, "kind": "other", "status": "pending"}
    return [{"kind": "update", "update": update}]


def _result(call_id, failed):
    update = {"sessionUpdate": "tool_call_update", "toolCallId": call_id, "status": "failed" if failed else "completed"}
    return [{"kind": "update", "update": update}]


def _claude(row):
    if row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
        return []
    content = (row.get("message") or {}).get("content")
    kind = row.get("type")
    if kind not in ("user", "assistant"):
        return []
    if isinstance(content, str):
        return _said_or_stop(content) if kind == "user" else _agent(content)
    out = []
    for b in content or []:
        t = b.get("type")
        if t == "text":
            out += _said_or_stop(b.get("text")) if kind == "user" else _agent(b.get("text"))
        elif t == "tool_use":
            out += _call(b.get("id"), b.get("name"), b.get("input"))
        elif t == "tool_result":
            out += _result(b.get("tool_use_id"), bool(b.get("is_error")))
    return out


def _codex(row):
    p = row.get("payload") or {}
    t = p.get("type")
    if row.get("type") == "event_msg":
        return [dict(_STOP)] if t == "turn_aborted" else []
    if row.get("type") != "response_item":
        return []
    if t == "message":
        parts = [b.get("text") for b in p.get("content") or [] if isinstance(b.get("text"), str)]
        text = "".join(parts)
        return _said(text) if p.get("role") == "user" else _agent(text) if p.get("role") == "assistant" else []
    if t == "function_call":
        return _call(p.get("call_id"), p.get("name"), p.get("arguments"))
    if t == "custom_tool_call":
        return _call(p.get("call_id"), p.get("name"), p.get("input"))
    if t in ("function_call_output", "custom_tool_call_output"):
        return _result(p.get("call_id"), p.get("status") in ("failed", "error"))
    return []


def _pi(row):
    if row.get("type") != "message":
        return []
    m = row.get("message") or {}
    role = m.get("role")
    if role == "toolResult":
        return _result(m.get("toolCallId"), bool(m.get("isError")))
    out = []
    for b in m.get("content") or []:
        t = b.get("type")
        if t == "text" and role == "user":
            out += _said(b.get("text"))
        elif t == "text" and role == "assistant":
            out += _agent(b.get("text"))
        elif t == "toolCall":
            out += _call(b.get("id"), b.get("name"), b.get("arguments"))
    if role == "assistant" and m.get("stopReason") == "aborted":
        out.append(dict(_STOP))
    return out


_READERS = {"claude": _claude, "codex": _codex, "pi": _pi, "omp": _pi}


def events(kind, row):
    """The chat events of one parsed session file line; no n and no at. Never raises."""
    try:
        return _READERS[kind](row) if kind in _READERS and isinstance(row, dict) else []
    except Exception:
        return []
