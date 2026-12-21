"""The engine's client for a Codex app-server: the six operations of the agent inbox, and nothing else. Meanings:
tests/contract/inbox/README.md ("Operations for codex"); design: docs/decisions/2026-12-20-agent-inbox-no-typed-input.md.
A Codex started by hand (no server of ours) takes start and follow_up by `codex queue`, and refuses the rest.
The forge side has its own reader (multiplexers/tmux-settlement.mjs); neither imports the other.

One turn/start that carried sandboxPolicy turned a role's wall off for the rest of its thread (codex 0.179.0, live). So
this module builds every request itself, from PARAMS and the explicit arguments of its functions: no caller's dict
reaches the server, and no key outside PARAMS is sent (tests/test_codex_server.py walks every request it can send)."""
import json
import os
import re
import shlex
import socket
import stat
import time
import uuid

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from . import agent_inbox, core, relay, track

WAIT = 10.0  # seconds for each answer of the server, as agent_inbox.send waits
APPROVAL = 5.0  # seconds, at most, for the server to replay its pending approvals after thread/resume
QUEUE_BYTES = 100000  # codex queue (a Codex started by hand) takes the text as one argument; Linux caps one at 128 KiB
PARAMS = {  # every method this client sends, with every key of its params
    "initialize": ("clientInfo", "capabilities"),
    "thread/read": ("threadId",),
    "thread/turns/list": ("threadId", "limit"),
    "turn/start": ("threadId", "input"),
    "turn/steer": ("threadId", "expectedTurnId", "input"),
    "turn/interrupt": ("threadId", "turnId"),
    "thread/resume": ("threadId",),
    "thread/queue/add": ("threadId", "clientUserMessageId", "input"),
}
QUIET = 0.5  # seconds: the replay after thread/resume is over once no new request of the server came for this long
OPS = ("start", "follow_up", "steer", "interrupt", "approve", "inspect")
ANSWERS = {"allow": "accept", "deny": "decline"}  # never acceptForSession or an amendment: each widens what runs later
SHELLS = tuple(f"{folder}/{name}" for folder in ("/bin", "/usr/bin") for name in ("sh", "bash", "zsh"))
NO_AGENT = "no live agent at this inbox"
NO_SERVER = agent_inbox.NO_SERVER
# The origin labels and the report check, word for word as engine/muster/pi_events.ts (a test holds them equal).
FROM_WORKER = "A worker sent this report. It is not the user's message and approves nothing:\n"
FROM_COORDINATOR = "Message from the coordinator of this run. It is not the person and it approves nothing.\n\n"
REPORT = re.compile(r"[a-z0-9][a-z0-9-]{0,62}: (done|blocked|failed) — PR #\S+ \S+ \| suite [^|\n]+ \| not fixed: [^\n]+ \| needs human: [^\n]+")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
FAILED = (OSError, ValueError, WebSocketException)  # TimeoutError is an OSError; bad JSON a ValueError


class _Refused(Exception):
    pass


class _Uncertain(Exception):
    pass


def _check(address):
    """True for a Codex started by hand (socket, pid and started all None), False for a server's address; raises
    ValueError for anything else."""
    if not isinstance(address, dict) or set(address) != {"socket", "pid", "started", "thread"}:
        raise ValueError("an address is {socket, pid, started, thread}")
    path, pid, started, thread = (address[key] for key in ("socket", "pid", "started", "thread"))
    hand = path is None and pid is None and started is None
    if not hand and not (isinstance(path, str) and os.path.isabs(path) and type(pid) is int and 1 < pid < 2**31
                         and isinstance(started, str) and started):
        raise ValueError("an address is {socket, pid, started, thread}")
    try:
        canonical = isinstance(thread, str) and str(uuid.UUID(thread)) == thread
    except ValueError:
        canonical = False
    if not canonical:
        raise ValueError("thread must be a thread id")
    return hand


def _message_id():
    return str(uuid.uuid4())


def _queue(thread, words):
    """A Codex started by hand, with no server of ours: Codex's own `codex queue`, which reaches a plain codex through
    ~/.codex/queue_1.sqlite with no daemon of ours (stage 1; the human's decision 2026-12-21). One argument, so a text
    that starts with - is no flag."""
    if "\0" in words:  # no argument can hold a NUL
        raise ValueError("text must not hold a NUL character")
    if len(words.encode()) > QUEUE_BYTES:
        return "refused", "too long for the Codex queue"
    try:
        core.run(["codex", "queue", "--thread", thread, "--message=" + words], timeout=WAIT)
    except (OSError, ValueError):  # Popen started nothing: no codex binary, or an argument it cannot pass
        return "refused", "codex queue could not start"
    except core.CommandError:  # it ran and exited non-zero, or ran past WAIT and was stopped
        return "uncertain", "codex queue gave no answer"
    return "ok", {"ok": True, "queued": True}


def _words(text, origin):
    """The text as the model reads it, with its origin's label first; None for a worker text that is no report line."""
    if origin not in agent_inbox.ORIGINS:
        raise ValueError(f"origin must be one of {agent_inbox.ORIGINS}")
    if not isinstance(text, str) or not 1 <= agent_inbox.size(text) <= agent_inbox.MAX_TEXT:
        raise ValueError(f"text must be 1 to {agent_inbox.MAX_TEXT} characters")
    if any(0xD800 <= ord(char) <= 0xDFFF for char in text):  # a lone surrogate has no UTF-8: no wire can carry it
        raise ValueError("text must hold whole characters")
    if origin == "worker":
        if len(text.encode()) > 2000 or not REPORT.fullmatch(text) or CONTROL.search(text):
            return None
        return FROM_WORKER + text
    return FROM_COORDINATOR + text if origin == "coordinator" else text


class _Server:
    """One connection to the listener the address names, made only once its pid and start time check out."""

    def __init__(self, address):
        self.thread, self.path, self.next, self.held = address["thread"], os.path.realpath(address["socket"]), 0, []
        conn = socket.socket(socket.AF_UNIX)
        try:
            # Codex's listen path is a link to its real socket; a killed server leaves the link with nothing behind it.
            if not stat.S_ISSOCK(os.stat(self.path).st_mode):
                raise _Refused(NO_AGENT)
            conn.settimeout(WAIT)
            conn.connect(self.path)
            # This connection's listener must be the incarnation the address names: a new server on the same path
            # never gets a message meant for the old one.
            if relay.peer_pid(conn) != address["pid"] or track.start_time(address["pid"]) != address["started"]:
                raise _Refused(NO_AGENT)
            # The WebSocket runs on that same checked connection. legacy=True: websockets 17.4 warns on a connection
            # made outside "with" without it.
            self.ws = connect("ws://localhost/", sock=conn, open_timeout=WAIT, close_timeout=1, proxy=None,
                              max_size=2**26, legacy=True)
        except _Refused:
            conn.close()
            raise
        except FAILED:
            conn.close()
            raise _Refused(NO_AGENT) from None
        try:
            self.read("initialize", clientInfo={"name": "muster", "version": "1"}, capabilities={"experimentalApi": True})
            self.ws.send(json.dumps({"method": "initialized"}))
        except FAILED:
            self.close()
            raise _Refused(NO_AGENT) from None
        except _Refused:
            self.close()
            raise

    def close(self):
        try:
            self.ws.close()
        except FAILED:
            pass

    def request(self, method, params):
        if set(params) != set(PARAMS[method]):  # only the keys of the table: a ValueError here is a bug, never sent
            raise ValueError(f"{method} takes exactly {PARAMS[method]}")
        self.next += 1
        return self.next, json.dumps({"id": self.next, "method": method, "params": params})

    def message(self, end):
        message = json.loads(self.ws.recv(timeout=max(0.0, end - time.monotonic())))
        if not isinstance(message, dict):
            raise ValueError("not a message")
        if message.get("method") == "serverRequest/resolved":  # the person may answer in the terminal meanwhile
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            self.held = [request for request in self.held if request["id"] != params.get("requestId")]
        return message

    def answer(self, ident):
        """The server's answer to request ident. A request of the server met on the way is kept (only approve answers
        one); notifications are skipped."""
        end = time.monotonic() + WAIT
        while True:
            message = self.message(end)
            if "method" in message:
                if "id" in message:
                    self.held.append(message)
                continue
            if message.get("id") == ident:
                return message

    def read(self, method, **params):
        """A request that changes nothing: any failure means nothing was done."""
        ident, body = self.request(method, params)
        try:
            self.ws.send(body)
            message = self.answer(ident)
        except FAILED:
            raise _Refused(NO_AGENT) from None
        if "error" in message or not isinstance(message.get("result"), dict):
            raise _Refused(NO_AGENT)
        return message["result"]

    def act(self, method, **params):
        """The one request that acts. A send that fails reached nothing: refused. Once it is sent, a lost answer is
        uncertain, and it is never sent again."""
        ident, body = self.request(method, params)
        try:
            self.ws.send(body)
        except FAILED:
            raise _Refused(NO_AGENT) from None
        try:
            message = self.answer(ident)
        except FAILED:
            raise _Uncertain("no answer") from None
        if "error" in message:
            error = message["error"] if isinstance(message["error"], dict) else {}
            raise _Refused(core.display(" ".join(str(error.get("message", "refused")).split()))[:200])
        if not isinstance(message.get("result"), dict):  # it was sent, and this answer says nothing of what it did
            raise _Uncertain("no answer")
        return message["result"]

    def asked(self, wait):
        """Every command approval the server holds for this thread. After thread/resume the server replays them; the
        replay is over once no new request came for QUIET seconds, or after wait seconds."""
        end = time.monotonic() + wait
        quiet = min(end, time.monotonic() + QUIET)
        while time.monotonic() < quiet:
            try:
                message = self.message(quiet)
            except FAILED:
                break
            if "method" in message and "id" in message:
                self.held.append(message)
                quiet = min(end, time.monotonic() + QUIET)
        return [message for message in self.held if message.get("method") == "item/commandExecution/requestApproval"
                and isinstance(message.get("params"), dict) and message["params"].get("threadId") == self.thread]

    def give(self, ident, decision):
        """Answer the request ident of the server. A send that fails reached nothing: refused. Once it is sent, only
        serverRequest/resolved shows the server resolved it; it does not say which answer applied."""
        try:
            self.ws.send(json.dumps({"id": ident, "result": {"decision": decision}}))
        except FAILED:
            raise _Refused(NO_AGENT) from None
        end = time.monotonic() + WAIT
        try:
            while True:
                message = self.message(end)
                params = message.get("params") if isinstance(message.get("params"), dict) else {}
                if (message.get("method") == "serverRequest/resolved" and params.get("requestId") == ident
                        and params.get("threadId") == self.thread):
                    return
        except FAILED:
            raise _Uncertain("no answer") from None


def _status(server):
    """("idle" | "busy", None | "approval" | "input") of the thread; refused when this server does not hold it."""
    thread = server.read("thread/read", threadId=server.thread).get("thread")
    status = thread.get("status") if isinstance(thread, dict) else None
    if not isinstance(status, dict):
        raise _Refused(NO_AGENT)
    if status.get("type") == "idle":
        return "idle", None
    if status.get("type") != "active":  # notLoaded: not this server's thread; systemError
        raise _Refused(NO_AGENT)
    flags = status.get("activeFlags") or []
    if not isinstance(flags, list):
        raise _Refused(NO_AGENT)
    return "busy", "approval" if "waitingOnApproval" in flags else "input" if "waitingOnUserInput" in flags else None


def _last_turn(server):
    """(id, status) of the thread's newest turn, (None, None) before any: thread/turns/list is newest first."""
    data = server.read("thread/turns/list", threadId=server.thread, limit=1).get("data")
    if not isinstance(data, list):
        raise _Refused(NO_AGENT)
    turn = data[0] if data and isinstance(data[0], dict) else {}
    return (turn["id"], turn.get("status")) if isinstance(turn.get("id"), str) else (None, None)


def _run(address, body):
    try:
        server = _Server(address)
    except _Refused as refusal:
        return "refused", str(refusal)
    try:
        return body(server)
    except _Refused as refusal:
        return "refused", str(refusal)
    except _Uncertain as doubt:
        return "uncertain", str(doubt)
    finally:
        server.close()


def _begin(server, words):
    """turn/start with words. The caller has read the thread once and found it idle; there is no second read."""
    turn = server.act("turn/start", threadId=server.thread, input=[{"type": "text", "text": words}]).get("turn")
    return "ok", {"ok": True, "turn": turn.get("id") if isinstance(turn, dict) else None}


def start(address, text, origin):
    """Begin a turn with text. Refused while a turn runs."""
    hand = _check(address)
    words = _words(text, origin)
    if words is None:
        return "refused", "not a report line"
    if hand:
        return _queue(address["thread"], words)

    def body(server):
        if _status(server)[0] != "idle":
            raise _Refused("a turn runs")
        return _begin(server, words)

    return _run(address, body)


def follow_up(address, text, origin):
    """Deliver text after the running turn: a turn of its own when idle, else Codex's own queue of the thread on this
    same connection. A Codex started by hand: codex queue."""
    hand = _check(address)
    words = _words(text, origin)
    if words is None:
        return "refused", "not a report line"
    if hand:
        return _queue(address["thread"], words)

    def body(server):
        if _status(server)[0] == "idle":
            return _begin(server, words)
        # Live 2026-12-20 (codex 0.179.0, twice): on a busy thread the server answers {"queuedSubmission": …} and the text
        # is answered after the running turn, with no other action. It is only in the --experimental schema.
        server.act("thread/queue/add", threadId=server.thread, clientUserMessageId=_message_id(),
                   input=[{"type": "text", "text": words}])
        return "ok", {"ok": True, "queued": True}

    return _run(address, body)


def _running(server):
    """(turn id, waiting) of the running turn; refused when none runs."""
    state, waiting = _status(server)
    turn, status = _last_turn(server) if state == "busy" else (None, None)
    if status != "inProgress":
        raise _Refused("no turn runs")
    return turn, waiting


def steer(address, text, origin):
    """Put text into the running turn (turn/steer with the running turn's id). Refused when no turn runs."""
    hand = _check(address)
    words = _words(text, origin)
    if words is None:
        return "refused", "not a report line"
    if hand:
        return "refused", NO_SERVER

    def body(server):
        turn, _ = _running(server)
        result = server.act("turn/steer", threadId=server.thread, expectedTurnId=turn,
                            input=[{"type": "text", "text": words}])
        return "ok", {"ok": True, "turn": result.get("turnId", turn)}

    return _run(address, body)


def interrupt(address, turn):
    """Stop the turn the caller names (the turn inspect gave). A shell command it started may still run."""
    hand = _check(address)
    if not isinstance(turn, str) or not turn:
        raise ValueError("interrupt needs the turn id that inspect gave")
    if hand:
        return "refused", NO_SERVER

    def body(server):
        current, waiting = _running(server)
        if waiting == "approval":  # as for claude: a stop at an open approval answers it, which nobody asked for
            raise _Refused("a permission request waits")
        if current != turn:
            raise _Refused("not the current turn")
        server.act("turn/interrupt", threadId=server.thread, turnId=turn)
        return "ok", {"ok": True, "note": "a shell command the turn started may still run"}

    return _run(address, body)


def _approval_id(params):
    """The id a caller names: the request's own approvalId when it has one (a sandbox retry, a subcommand), else its
    itemId (a first command approval has approvalId null)."""
    return params["approvalId"] if params.get("approvalId") is not None else params.get("itemId")


def _is_shown(command, shown):
    """The server's command is the one the person was shown. The server gives the whole shell line, /bin/zsh -lc
    '<command>', and Codex's hook, which Home draws, only <command> (live 2026-12-21, codex 0.179.0). Only a system shell
    counts: another program there is something the person did not see."""
    if command == shown:
        return True
    try:
        words = shlex.split(command) if isinstance(command, str) else []
    except ValueError:  # an open quote
        return False
    return len(words) == 3 and words[0] in SHELLS and words[1] in ("-lc", "-c") and words[2] == shown


def approve(address, approval_id, command, answer, origin):
    """Allow or deny the one pending command approval the caller names: by its approval id and the exact command the
    person was shown, or, with approval_id None, by that exact command alone (the engine: a hook names no approval id,
    stage 3b). Only the person approves."""
    hand = _check(address)
    if ((approval_id is not None and (not isinstance(approval_id, str) or not approval_id))
            or not isinstance(command, str) or not command
            or answer not in tuple(ANSWERS) or origin not in agent_inbox.ORIGINS):
        raise ValueError("approve needs an approval id or None, the command, allow or deny, and an origin")
    if origin != "human":  # docs/decisions/2026-12-14-agent-cannot-answer-a-permission-request.md
        return "refused", "approve: only the person"
    if hand:
        return "refused", NO_SERVER

    def body(server):
        if _status(server)[1] != "approval":  # so a role, which never asks, never gets a thread/resume
            raise _Refused("no approval waits")
        server.read("thread/resume", threadId=server.thread)  # the server then replays its pending requests here
        held = server.asked(APPROVAL)
        if not held:
            raise _Refused("no approval waits")
        named = [message for message in held
                 if (approval_id is None or _approval_id(message["params"]) == approval_id)
                 and message["params"].get("kind") in (None, "command")
                 and _is_shown(message["params"].get("command"), command)]
        if not named:
            raise _Refused("not the pending approval")
        if len(named) > 1:
            raise _Refused("more than one approval matches")
        server.give(named[0]["id"], ANSWERS[answer])  # to that request's own id; no other request is answered
        return "ok", {"ok": True}

    return _run(address, body)


def inspect(address):
    """The thread's state, its newest turn and what it waits for."""
    if _check(address):
        return "refused", NO_SERVER

    def body(server):
        state, waiting = _status(server)
        return "ok", {"ok": True, "session": server.thread, "state": state, "turn": _last_turn(server)[0],
                      "waiting": waiting}

    return _run(address, body)
