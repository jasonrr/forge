"""A session file line of an agent becomes chat events in the relay's shape.

Each agent writes its own file format; Web Home draws only the relay's events
(design docs/decisions/2026-12-17-terminal-chat.md).
"""

import datetime
import hashlib
import json
import os
import pathlib
import re
import time

from . import redact

_ROOTS = {
    "claude": (".claude/projects", "*/{id}.jsonl"),
    "codex": (".codex/sessions", "*/*/*/rollout-*-{id}.jsonl"),
    "pi": (".pi/agent/sessions", "*/*_{id}.jsonl"),
    "omp": (".omp/agent/sessions", "*/*_{id}.jsonl"),
}
_ID = re.compile(r"[A-Za-z0-9._-]+")
_HC = re.compile(r'^<hc from="[^"]*">(.*)</hc>$', re.S)
_SKIP = ("# AGENTS.md instructions", "<environment_context>", "<system-reminder>", "<command-",
         "<local-command-", "This session is being continued", "<task-notification>", "<skill")
_TITLE_KEYS = ("command", "file_path", "path", "pattern", "description", "query")
_STOP = {"kind": "turn", "stop": "cancelled"}
TAIL = 2 * 1024 * 1024  # bytes of a session file the first read looks at
FIRST = 200  # events the first read keeps
CHILD_STEPS = 20  # tool calls of a working child the first read keeps
CHILD_FRESH = 120  # seconds: a child file changed this recently at the start is of a child that works
OUT_OF_VIEW = "This agent's child agents work out of view."
GONE = {"kind": "state", "state": "gone", "why": "The agent's session has ended."}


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


# engine/tests/contract/chat/gate.json key "children" holds the proofs; tests/test_chat.py holds this equal to it
CHILDREN = frozenset({"claude", "codex", "pi", "omp"})


def _plain(path, root, real):
    """True for a plain file under root that no symlink leads to: a link, also one that stays inside the sessions
    folder, could show another session's lines."""
    return path.is_file() and path.resolve() == real / path.relative_to(root)


def _json(path, root, real, whole=False, limit=1 << 20):
    """A JSON file (whole) or its first line, as a dict; {} when it is JSON of another shape. None when it is not a
    plain file under root (`_plain`), cannot be read, or is not complete yet (a first line with no newline at its end)."""
    # ponytail: a first line over 1 MiB reads as not complete for ever; raise limit if an agent writes one
    try:
        if not _plain(path, root, real):  # never through a symlink, never a pipe
            return None
        with open(path, "rb") as f:
            data = f.read(limit) if whole else f.readline(limit)
        if not whole and not data.endswith(b"\n"):
            return None
        row = json.loads(data)
    except (OSError, ValueError, RecursionError):  # RecursionError: a line of 200 000 "[" is not a ValueError
        return None
    return row if isinstance(row, dict) else {}


def _text(value):
    return value if isinstance(value, str) and value.strip() else None


def children(kind, session_id, path, home=None, judged=None):
    """The child agents of the session whose main file is path: (child id, name, file), by file. Only files inside
    the agent's sessions folder. judged: Codex and omp files already read, kept by the caller, {file: what the first line said}."""
    if kind not in CHILDREN or kind not in _ROOTS or not ok_id(session_id) or path is None:
        return []
    path = pathlib.Path(path)
    root = (pathlib.Path(home) if home else pathlib.Path.home()) / _ROOTS[kind][0]
    real = root.resolve()
    base = path.with_suffix("")
    found = []
    try:
        if kind == "claude":
            for p in (base / "subagents").glob("agent-*.jsonl"):
                meta = _json(p.with_suffix(".meta.json"), root, real, whole=True) or {}
                found.append((p.stem, _text(meta.get("description")), p))
        elif kind == "omp":
            judged = {} if judged is None else judged
            for p in base.glob("*.jsonl"):
                if p not in judged:  # omp keeps other files here too (changes.jsonl): a session starts with its title
                    row = _json(p, root, real)
                    if row is None:  # not written yet: look again in the next round
                        continue
                    judged[p] = row.get("type") in ("title", "session")
                if judged[p]:
                    found.append((p.stem, p.stem, p))
        elif kind == "pi":
            metas = {m.name.split("_")[0]: m for m in sorted((path.parent / "subagent-artifacts").glob("*_meta.json"),
                                                             reverse=True)}  # one listing a round; a run id has no "_"
            for p in base.glob("*/run-*/session.jsonl"):
                run = p.parent.parent.name
                meta = (_json(metas[run], root, real, whole=True) if run in metas else None) or {}
                found.append((f"{run}-{p.parent.name}", _text(meta.get("agent")) or f"child {run[:8]}", p))
        elif kind == "codex":
            judged = {} if judged is None else judged
            mine = path.relative_to(root)
            day = mine.parent.as_posix()
            for folder in root.glob("*/*/*"):  # YYYY/MM/DD: a child starts on its parent's day or later
                if folder.relative_to(root).as_posix() < day:
                    continue
                for p in folder.glob("rollout-*.jsonl"):
                    if p == path or p.relative_to(root).as_posix() < mine.as_posix():
                        continue
                    if p not in judged:
                        row = _json(p, root, real)
                        if row is None:  # not written yet: look again in the next round
                            continue
                        meta = row.get("payload") if isinstance(row.get("payload"), dict) else {}
                        is_child = meta.get("parent_thread_id") == session_id and ok_id(meta.get("id"))
                        judged[p] = ((meta["id"], _text(meta.get("agent_nickname")) or _text(meta.get("agent_role")))
                                     if is_child else None)
                    if judged[p]:
                        found.append((*judged[p], p))
    except (OSError, ValueError):  # ValueError: path is not under root
        return []
    out = []
    for cid, name, p in found:
        try:
            if _plain(p, root, real):
                out.append((cid, name or "child", p))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda c: str(c[2]))


def _over(kind, row, child):
    """Whether this line shows the agent's turn over (True) or going on (False); None when it says neither."""
    m = row.get("message") if isinstance(row.get("message"), dict) else {}
    if kind == "codex":
        p = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        return {"task_started": False, "task_complete": True, "turn_aborted": True}.get(
            p.get("type")) if row.get("type") == "event_msg" else None
    if kind == "claude":
        if (row.get("type") not in ("user", "assistant") or row.get("isMeta") or row.get("isCompactSummary")
                or row.get("isSidechain") and not child):
            return None
        if row["type"] == "assistant":
            return m.get("stop_reason") in ("end_turn", "stop_sequence", "max_tokens", "refusal")
        said = m.get("content")  # only the line's own text: a tool result can quote these words
        texts = [b.get("text") for b in said if isinstance(b, dict)] if isinstance(said, list) else [said]
        return any(isinstance(t, str) and t.startswith("[Request interrupted by user") for t in texts)
    if row.get("type") != "message":
        return None
    # omp's child agent ends with the result of its tool `yield`
    return (m.get("role") == "assistant" and m.get("stopReason") in ("stop", "length", "aborted", "error")
            or child and m.get("role") == "toolResult" and m.get("toolName") == "yield")


def _turn(kind, path, child=False):
    """(over, time) of the newest line that says whether a turn runs, or None: no such line, or the file cannot be read."""
    try:
        if not path.is_file():  # an open of a pipe would never return
            return None
        with open(path, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - TAIL))
            lines = f.read().split(b"\n")
    except OSError:
        return None
    results = None  # a Claude child agent's newest line when it holds tool results: the ids they answer, and its time
    for line in reversed(lines):
        try:
            row = json.loads(line)
            over = _over(kind, row, child) if isinstance(row, dict) else None
            if over is None:
                continue
            content = row["message"].get("content") if kind == "claude" and child else None
            blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
            if results:  # the line before them: a child is over once it handed its report back
                return any(b.get("name") == "SubagentHandback" and b.get("id") in results[0] for b in blocks), results[1]
            at = datetime.datetime.fromisoformat(row["timestamp"]).timestamp()
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
        answered = [b.get("tool_use_id") for b in blocks if b.get("type") == "tool_result"]
        if over or not answered:
            return over, at
        results = answered, at
    return None


def _below(kind, session_id, path, since):
    """The session files, written since then, of the session's child agents and of theirs. A Codex or omp file whose
    first line cannot be read may be a child's, so it counts as one."""
    root = pathlib.Path.home() / _ROOTS[kind][0]
    if kind == "claude":  # below, too: a workflow keeps its agents in folders of its own
        found = list((path.with_suffix("") / "subagents").rglob("agent-*.jsonl"))
    elif kind == "codex":  # one pass over the files: children() reads the first line of each file since the parent's day
        real, rows, found, left = root.resolve(), [], [], [session_id]
        for p in root.glob("*/*/*/rollout-*.jsonl"):
            if p != path and p.stat().st_mtime >= since:
                row = _json(p, root, real)
                meta = (row or {}).get("payload")
                meta = meta if isinstance(meta, dict) else {}
                rows.append((session_id if row is None else meta.get("parent_thread_id"), meta.get("id"), p))
        while left:
            parent = left.pop()
            below = [row for row in rows if row[0] == parent]
            rows = [row for row in rows if row[0] != parent]  # each file once, so a loop of parents ends
            found += [p for _, _, p in below]
            left += [id for _, id, _ in below if id]
    else:
        found, left = [], [path]
        while left:
            for p in left.pop().with_suffix("").glob("*.jsonl"):
                row = _json(p, root, root.resolve())
                if row is None or row.get("type") in ("title", "session"):  # omp keeps other files here too
                    found.append(p)
                    left.append(p)
    return [p for p in found if p.stat().st_mtime >= since]


def working(kind, session_id, since, idle):
    """What the agent still does after its turn ended at idle, from its own session files, or None: a turn it started by
    itself (Claude does when its background command ends), or a child agent whose turn is not over. since: when the
    agent's process started; an older child file is of an earlier process. What cannot be read counts as work. pi's
    child agents are processes of their own, so the caller sees them."""
    if kind not in _ROOTS:
        return None
    path = find(kind, session_id)
    turn = _turn(kind, path) if path else None
    if turn is None:
        return "its session file does not say whether it works"
    if not turn[0] and turn[1] > idle:
        return "a turn it started by itself"
    try:
        if kind != "pi" and any(not (_turn(kind, p, child=True) or (False,))[0] for p in _below(kind, session_id, path, since)):
            return "a subagent"
    except OSError:
        return "its subagents' files cannot be read"
    return None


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


_OPERATIONS = {
    name: operation
    for operation, names in {
        "read": "read read_file ls",
        "write": "write write_file",
        "edit": "edit multiedit apply_patch",
        "search": "glob grep find search websearch toolsearch ctx_search",
        "execute": "bash shell exec_command write_stdin",
        "code": "exec repl eval ctx_execute",
        "poll": "poll",
        "wait": "wait subagent_wait wait_agent",
        "delegate": "agent task subagent subagent_spawn subagent_start spawn_agent",
        "steer": "subagent_steer send_input",
        "resume": "subagent_resume resume_agent",
        "reply": "subagenthandback subagent_reply sendmessage",
        "fetch": "fetch webfetch",
        "check": "subagent_status subagent_list subagent_check list_agents",
    }.items()
    for name in names.split()
}


def tool_detail(name, args, title=None, locations=None):
    """Only watch derives these fields. Never pass through a tool's own display keys."""
    fields = {}
    if not isinstance(name, str) or len(name) > 120 or not _ID.fullmatch(name):
        name = title if isinstance(title, str) and len(title) <= 120 and title.lower() in _OPERATIONS else ""
    if name and redact.secrets(name) == name:
        fields["action"] = name
    action = name.lower()
    if not isinstance(args, dict):
        args = {}
    if action in _OPERATIONS:
        fields["operation"] = _OPERATIONS[action]
    if action == "exec" and args.get("description") == "Shell command":
        fields["operation"] = "execute"
    if action == "ctx_execute" and args.get("language") in ("shell", "sh", "bash"):
        fields["operation"] = "execute"
    if action == "poll":
        job = args.get("job_id")
        if type(job) is int and 0 <= job < 10**64:
            job = str(job)
        if isinstance(job, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", job) and redact.secrets(job) == job:
            fields["job"] = job

    def short(value):
        return isinstance(value, str) and len(value) <= 4096 and value.strip()

    location = locations[0] if isinstance(locations, list) and locations and isinstance(locations[0], dict) else {}
    for key in ("description", "summary", "title", "file_path", "path", "pattern", "query", "command", "cmd", "location"):
        if key == "title" and action != "eval":
            continue
        value = location.get("path") if key == "location" else args.get(key)
        if not short(value) or (key in ("command", "cmd") and len(value.splitlines()) > 1):
            continue
        fields["detail"] = " ".join(redact.secrets(value).split())[:120]
        return fields
    if action == "ctx_execute":
        language = args.get("language")
        if short(language) and re.fullmatch(r"[A-Za-z0-9_+#.-]{1,32}", language):
            fields["detail"] = redact.secrets(language)
            code = args.get("code")
            if language.lower() in ("shell", "sh", "bash") and short(code):
                # Only literal command labels, never the arguments or the rest of the script.
                match = re.match(r"\s*(gh pr list|rg|wc -l)(?=\s|$)", code)
                if match:
                    fields["detail"] = match[1]
    if action in ("subagent_wait", "subagent_steer"):
        helper = args.get("id")
        if short(helper) and _ID.fullmatch(helper) and redact.secrets(helper) == helper:
            fields["detail"] = f"helper {helper[:8]}"
    return fields


def _call(call_id, name, args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (ValueError, RecursionError):
            args = None
    detail = ""
    if isinstance(args, dict):
        for key in _TITLE_KEYS:
            value = args.get(key)
            if not isinstance(value, str) or not 0 < len(value) <= 4096:
                continue
            if key == "command" and len(value.splitlines()) > 1:
                continue
            detail = value
            break
    # redacted before the cut: a cut can take the end of a secret and the finder would miss the rest
    title = redact.secrets(f"{name} {' '.join(detail.split())}".strip())[:120] if detail.strip() else str(name)
    update = {"sessionUpdate": "tool_call", "toolCallId": call_id, "title": title, "kind": "other", "status": "pending"}
    update.update(tool_detail(name, args))
    return [{"kind": "update", "update": update}]


def _result(call_id, failed):
    update = {"sessionUpdate": "tool_call_update", "toolCallId": call_id, "status": "failed" if failed else "completed"}
    return [{"kind": "update", "update": update}]


def _claude(row):
    if row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
        return []
    content = (row.get("message") or {}).get("content")
    kind = row.get("type")
    queued = row.get("attachment")  # a message sent while Claude works: only this row holds it
    if kind == "attachment" and isinstance(queued, dict) and queued.get("type") == "queued_command":
        return _said(queued.get("prompt"))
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
        args = p.get("input")
        if p.get("name") == "exec" and isinstance(args, str):
            # Codex exec contains JavaScript, even when it only runs a shell command.
            shell = len(args) <= 4096 and re.search(r"\btools\.exec_command\s*\(", args)
            args = {"description": "Shell command" if shell else "JavaScript"}
        return _call(p.get("call_id"), p.get("name"), args)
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


def session_of(card):
    """The one terminal session of a run that the chat shows and that its Send and its Stop act on, or None (#741).

    A chat is of one agent in one terminal, so the pick is by pane. The pane is the one whose session was seen
    first: a second agent in another pane never takes the chat. In that pane, a later session is either a child
    (`claude -p`, `codex exec`: its parent still runs) or the next agent (the one before it exited). Only a
    process tells the two apart, so the oldest session whose process runs keeps the chat, and with no such proof
    (Codex reports no pid) the session seen last has it. A session that ended has no chat. One that ended while
    its process runs on (Claude's /clear) still keeps its pane, so the chat does not move to another pane before
    the next session there reports. A session whose process exited counts for nothing, as one that is gone.
    Sessions an older engine wrote have no `first`: they come first, the one seen last before the others."""
    from . import track  # lazy: track imports lazily too

    def runs(s):  # True: its process runs. False: it exited. None: it reported no pid, so nobody knows
        pid = s.get("pid")
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
            return None
        return track.alive(pid, s.get("started"))

    def place(s):
        return s["address"]["multiplexer"], s["address"]["pane"]

    def order(s):
        return s.get("first") or 0, -track.seen(s)

    # ponytail: one ps for each session with a pid, at each call (a watch calls each second); keep the answer for a
    # few seconds per pid if a run ever holds many sessions
    live = [(s, runs(s)) for s in track.sessions(card) if not s.get("gone") and ok_id(s.get("session"))
            and isinstance(s.get("address"), dict) and isinstance(s["address"].get("pane"), str)  # as track.reply_to
            and isinstance(s["address"].get("multiplexer"), str) and s["address"]["multiplexer"] != "relay"
            and track.session_owns_track(card, s)]
    holds = [(s, up) for s, up in live if up is not False and (up or not s.get("ended"))]
    if not holds:
        return None
    here = place(min((s for s, _ in holds), key=order))
    mine = [(s, up) for s, up in holds if place(s) == here and not s.get("ended")]
    proven = [s for s, up in mine if up]
    return min(proven, key=order) if proven else max((s for s, _ in mine), key=track.seen, default=None)


def state_of(run, now, presence=None, session=None):
    """The state as the chat shows it: working, blocked (a dialog is open in the terminal) or idle. This is the
    one place that decides it, for the stream and for `muster status`. session: the chat's own session, so
    another session of the run changes nothing here. An ask the agent does not wait on (nowait) opens no dialog,
    so it is idle and Send stays on, as track.reply_to takes that Reply (#740)."""
    from . import track  # lazy, as session_of

    state = track.answer(run, now, presence, session)["state"]
    if state != "asking":
        return "working" if track.interrupt_to(run, now, presence, session, proven=False) else "idle"  # Stop's own rule, so the two never differ
    asking = next((s for s in track.sessions(run["card"]) if not s.get("gone") and s.get("state") == "asking"
                   and (session is None or s.get("session") == session)), None)  # the session answer() names
    return "idle" if ((asking or {}).get("ask") or {}).get("nowait") else "blocked"


class _Tail:
    """What a watch has read of one session file: the byte offset, the bytes after the last newline, the said counter."""

    def __init__(self, kind, child=False):
        self.kind, self.offset, self.rest, self.q, self.first, self.child = kind, 0, b"", 0, True, child
        self.model = None

    def read(self, path):
        """The events of the new complete lines, numbered, with the notice of the first read when it cut."""
        cut = False
        try:
            with open(path, "rb") as f:
                size = os.fstat(f.fileno()).st_size
                if self.first and size > TAIL:
                    f.seek(size - TAIL)
                    f.readline()  # the cut line is half a line
                    cut = True
                elif not self.first and size < self.offset:
                    self.offset, self.rest = 0, b""  # the file began again
                if not cut:
                    f.seek(self.offset)
                data = f.read()
                self.offset = f.tell()
        except OSError:
            return []
        lines = (self.rest + data).split(b"\n")
        self.rest = lines.pop()
        found = []
        model = None
        for line in lines:
            try:
                row = json.loads(line)
            except (ValueError, RecursionError):  # RecursionError: a line of 200 000 "[" is not a ValueError
                continue
            if not self.child and isinstance(row, dict):
                msg = row.get("message") if isinstance(row.get("message"), dict) else {}
                payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
                candidate = None
                if self.kind == "claude" and row.get("type") == "assistant" and not any(row.get(k) for k in ("isSidechain", "isMeta", "isCompactSummary")):
                    candidate = msg.get("model")
                elif self.kind in ("pi", "omp"):
                    if row.get("type") == "message" and msg.get("role") == "assistant":
                        candidate = msg.get("model")
                    elif row.get("type") == "model_change":
                        candidate = row.get("modelId")
                elif self.kind == "codex" and row.get("type") == "turn_context":
                    candidate = payload.get("model")
                if isinstance(candidate, str) and candidate.strip() and len(candidate) <= 256 and candidate != "<synthetic>":
                    model = candidate
            if self.child and isinstance(row, dict):
                row = {**row, "isSidechain": False}  # Claude marks every line of a child's file
            found += events(self.kind, row)
        notice = []
        if self.first and (cut or len(found) > FIRST):
            # ponytail: the tail of the file only; an index of the file if a person needs older messages in Home
            found, notice = found[-FIRST:], [{"kind": "notice", "text": "Earlier messages are in the terminal."}]
        self.first = False
        if model and model != self.model:
            self.model = model
            found.append({"kind": "update", "update": {"sessionUpdate": "session_info_update", "model": model}})
        for e in found:
            if e["kind"] == "said":
                self.q += 1
                e["q"] = self.q
        return notice + found


def _step(event, cid, label):
    """A child's chat event as the parent's chat shows it: a tool call or its result, or None."""
    update = event.get("update") if event.get("kind") == "update" else None
    if not isinstance(update, dict) or update.get("sessionUpdate") not in ("tool_call", "tool_call_update"):
        return None
    if not isinstance(update.get("toolCallId"), str) or not update["toolCallId"]:
        return None
    update = {**update, "toolCallId": f"{cid}:{update['toolCallId']}"}
    if "title" in update:
        update["title"] = f"{label} › {update['title']}"
    return {"kind": "update", "update": update}


class _Children:
    """What a watch has read of the child agents' files of one session."""

    def __init__(self, kind, session_id, home=None):
        self.kind, self.sid, self.home = kind, session_id, home
        self.tails, self.judged, self.sent, self.parent, self.first = {}, {}, set(), set(), True

    def read(self, path, now=None, parent=()):
        """The tool calls of the children's new lines, each with the child's id in its id and its name in its title.
        parent: the events just read from the main file. A forked child's file (Codex) starts with a copy of its
        parent's lines, so a call the main file already showed is not shown again under the child's name."""
        self.parent.update(e["update"].get("toolCallId") for e in parent
                           if e.get("kind") == "update" and isinstance(e.get("update"), dict))
        now = time.time() if now is None else now
        out = []
        for cid, name, p in children(self.kind, self.sid, path, self.home, self.judged):
            tail = self.tails.get(p)
            new = tail is None
            if new:
                try:
                    stat = p.stat()
                except OSError:
                    continue  # no tail kept: the next round meets it as new again
                tail = self.tails[p] = _Tail(self.kind, child=True)
                if self.first and now - stat.st_mtime > CHILD_FRESH:
                    tail.offset, tail.first = stat.st_size, False  # a child of the past: only what it writes from now
            # redacted before the cut, as _call does
            label = redact.secrets(" ".join(str(name).split()))[:40]
            cid = redact.secrets(cid)  # a file or folder name an agent chose
            if ":" in cid or len(cid) > 80:  # "<child id>:<call id>" must have one reading, and stay short
                cid = hashlib.sha256(cid.encode()).hexdigest()[:16]
            own = [e for e in tail.read(p) if (e.get("update") or {}).get("toolCallId") not in self.parent]
            steps = [s for s in (_step(e, cid, label) for e in own) if s]
            if new:  # also a child met in a later round: a forked child's copy of old parent lines stays short
                calls = [s["update"]["toolCallId"] for s in steps if s["update"]["sessionUpdate"] == "tool_call"]
                keep = set(calls[-CHILD_STEPS:])
                steps = [s for s in steps if s["update"]["toolCallId"] in keep]
            for s in steps:
                if s["update"]["sessionUpdate"] == "tool_call":
                    self.sent.add(s["update"]["toolCallId"])
                    out.append(s)
                elif s["update"]["toolCallId"] in self.sent:  # a result whose call was never sent draws an empty row
                    out.append(s)
        if path is not None:
            self.first = False
        return out


def _state(card, session):
    from . import runs

    try:
        return state_of(runs.load(card), time.time(), session=session)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def watch(card, emit, sleep=time.sleep, rounds=None, home=None, want=None):
    """Emit the chat of the run's terminal session, then follow its file until the session ends. Returns 0.
    want: the session id the page was drawn for; when the run's chat is of another session, it is gone at once."""
    from . import runs, track

    count = 0

    def out(event):
        nonlocal count
        count += 1
        emit({"n": count, "at": time.time(), **event})

    try:
        run = runs.load(card)
    except (OSError, ValueError):
        run = None
    if not isinstance(run, dict) or not track.is_ours(run):
        out({"kind": "notice", "text": "This is not a Full access run."})
        return 0
    session = session_of(card)
    if session is None or want and session["session"] != want:
        moved = bool(want and any(s.get("session") == want and isinstance(s.get("address"), dict)
                                  and not track.session_owns_track(card, s) for s in track.sessions(card)))
        out({**GONE, **({"changed": True} if moved else {})})
        return 0
    initial = session
    sid, tail = initial["session"], _Tail(initial.get("agent"))
    kids = _Children(tail.kind, sid, home)

    def batch(path):
        events = tail.read(path) if path else []
        events += kids.read(path, parent=events) if path else []
        if not track.session_owns_track(card, initial):
            out({**GONE, "changed": True})
            return False
        for event in events:
            out(event)
        return True

    path = find(tail.kind, sid, home)
    if path is None:
        out({"kind": "notice", "text": "No session file was found for this agent. The chat shows nothing, and Send and Stop still work."})
    elif not batch(path):
        return 0
    if tail.kind in _ROOTS and tail.kind not in CHILDREN:
        out({"kind": "notice", "text": OUT_OF_VIEW})
    last = _state(card, sid)
    if last:
        out({"kind": "state", "state": last, "why": None})
    done = 0
    while rounds is None or done < rounds:
        done += 1
        sleep(1)
        path = path or find(tail.kind, sid, home)
        if not batch(path):  # keep the last lines of an ended session while it still owns this track
            return 0
        session = session_of(card)
        if session is None or session.get("session") != sid:
            out(dict(GONE))
            return 0
        now = _state(card, sid)
        if now and now != last:
            last = now
            out({"kind": "state", "state": now, "why": None})
    return 0


def watch_command(args):
    from .relay import redacted

    try:
        return watch(args.card, lambda e: print(json.dumps(redacted(e)), flush=True), want=getattr(args, "session", None))
    except (BrokenPipeError, KeyboardInterrupt):
        return 0


def command(args):
    return watch_command(args)
