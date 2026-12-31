"""The relay: one ACP agent held by one process, its events served on a Unix socket.

An ACP agent lives only as the child of a live process, and several clients (the engine, web Home) must see and drive
one agent. `muster relay run` is that process. Design: docs/decisions/2026-12-14-acp-relay.md. Only this module and
muster/serve.py speak the socket protocol; every other client runs `muster relay <verb>`.
"""

import base64
import fcntl
import hashlib
import itertools
import json
import os
import queue
import re
import secrets
import select
import shutil
import signal
import socket
import socketserver
import stat
import struct
import subprocess
import sys
import threading
import time
from functools import lru_cache
from pathlib import Path

from . import chat, config, core, pictures, redact, track

# omp's --auto-approve: in ACP mode omp asks before each shell command, though in a terminal it never asks
ADAPTERS = {"claude": ["claude-agent-acp"], "codex": ["codex-acp"], "pi": ["pi-acp"], "omp": ["omp", "--mode", "acp", "--auto-approve"]}
PINNED = {"claude-agent-acp": "0.117.1", "codex-acp": "2.15.0", "pi-acp": "0.0.36"}
MODEL_BY_FLAG = ("omp",)  # these take the model on the command line, the others through session/set_config_option
MODE = {"codex": "agent-full-access"}  # session/set_mode after the session exists: Codex starts read-only otherwise
STRIP = {  # a provider key in the environment would put the agent on metered billing instead of the plan login
    "claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"),
    "codex": ("OPENAI_API_KEY", "OPENAI_BASE_URL"),
}
TERMINAL_VARS = ("HC_TERMINAL_ID", "HERDR_ENV", "HERDR_PANE_ID", "ORCA_TERMINAL_HANDLE", "ORCA_PANE_KEY",
                 "ORCA_AGENT_HOOK_ROOT", "ORCA_AGENT_HOOK_PORT", "MUSTER_PANE")
SESSION_VARS = ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT", "CLAUDE_CODE_BRIDGE_SESSION_ID", "CLAUDE_CODE_CHILD_NOTES_DIR",  # the Claude session that started the server, not the agent's
                "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_EXECPATH", "CLAUDE_CODE_MESSAGING_SOCKET",
                "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_SESSION_ID",
                "CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS", "FORGE_NEVER_ASK")
QUESTIONS = ("AskUserQuestion", "ExitPlanMode")  # a person answers these at every mode
# Claude's permission modes that decide by themselves; in the others it asks for ordinary work, and a no would stop it
DECIDES = ("auto", "bypassPermissions", "dontAsk")
EVENT_KINDS = ("state", "said", "sent", "unqueued", "update", "request", "request-ended", "turn", "notice", "offer", "offer-ended")
ASSISTANT_IDLE = 900  # seconds to keep an idle assistant process
START_WAIT = 60  # seconds initialize and the session call may take together
MODEL_WAIT = 10  # seconds the model call may take; a model that is not set ends a new relay, and is a notice on a loaded session
REQUEST_WAIT = 10  # seconds a client has to send its request line
# 24: the socket path (<SOCKET_BASE>/muster-<uid>-<hash>/<id>.sock) must stay under 104 bytes on macOS
ID = re.compile(r"[A-Za-z0-9_-]{1,24}")
SOCKET_BASE = Path("/tmp")  # not tempfile.gettempdir(): TMPDIR differs between shells, and every client must find the same folder (tests patch it)
ALWAYS = ("allow_always", "reject_always")
CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def folder():
    path = config.data_dir() / "relay"
    path.mkdir(mode=0o700, exist_ok=True)
    path.chmod(0o700)
    return path


def sockets():
    """A short folder of its own: a Unix socket path is at most 104 bytes on macOS and a data dir can be longer."""
    digest = hashlib.sha1(str(config.data_dir()).encode()).hexdigest()[:8]
    path = SOCKET_BASE / f"muster-{os.getuid()}-{digest}"
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise core.CommandError(f"{path} is not a folder of this user with mode 0700; remove it")
    return path


def clean(text):
    """A text for an agent keeps its line breaks and tabs; every other control character goes."""
    return CONTROL.sub("", text)


def registry(id):
    if not isinstance(id, str) or not ID.fullmatch(id):
        return None
    try:
        data = json.loads((folder() / (id + ".json")).read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def worktree(cwd):
    if not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd):
        return None
    try:
        top = core.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], timeout=10).strip()
        return str(Path(top).resolve(strict=True)) if top else None
    except (core.CommandError, OSError, RuntimeError):
        return None


@lru_cache(maxsize=None)
def legacy_track(cwd, pid, started):
    """Read-only migration of an old writer's registry entry, once per identity in this reader."""
    # A surviving Git parent may be a different checkout from the deleted launch folder.
    return worktree(cwd)


def binding(entry):
    if entry.get("track_version") == 1:
        path = entry.get("track")
        return path if isinstance(path, str) and os.path.isabs(path) else None
    cwd = entry.get("cwd")
    pid, started = entry.get("pid"), entry.get("started")
    if not isinstance(cwd, str):
        return None
    return legacy_track(cwd, pid if isinstance(pid, int) else None, started if isinstance(started, str) else None)


def hook_track(id, payload, *, retry=False):
    pid = payload.get("pid")
    if not ID.fullmatch(id) or type(pid) is not int or pid <= 1:
        return None
    started = track.start_time(pid)
    if not started:
        return None
    request = {"op": "route", "pid": pid, "started": started, "session_id": payload.get("session_id"), "at": payload.get("at")}
    for attempt in range(11 if retry else 1):
        if attempt:
            time.sleep(0.1)
        try:
            answer = ask(sockets() / (id + ".sock"), request, timeout=2)
        except NoSocket:
            continue
        except (core.CommandError, OSError):
            return None
        if not answer.get("starting"):
            return answer.get("track") if answer.get("ok") else None
    return None


def forget(id):
    """Remove a relay's registry record, and each pictures folder that has no record (its own, and one that an older
    muster serve left when it removed only the record)."""
    (folder() / (id + ".json")).unlink(missing_ok=True)
    for place in folder().glob("pictures-*"):
        if not (folder() / (place.name.removeprefix("pictures-") + ".json")).exists():
            shutil.rmtree(place, ignore_errors=True)


def listing():
    out = []
    legacy_deadline = time.monotonic() + 2
    for file in sorted(folder().glob("*.json")):
        entry = registry(file.stem)
        if entry is None or entry.get("assistant_scope"):
            continue
        if not track.alive(entry.get("pid"), entry.get("started")):
            entry["state"] = "gone"
        if entry.get("track_version") == 1:
            entry["track"] = binding(entry)
        elif (remaining := legacy_deadline - time.monotonic()) > 0:
            with core.limited(remaining):
                entry["track"] = binding(entry)
        else:
            entry["track"] = None
        out.append(entry)
    return out


class NoSocket(core.CommandError):
    """The connect failed, so nothing was sent: the only failure a caller may answer by asking again."""


def ask(path, request, timeout=10):
    """One request line to the socket at path, one answer line."""
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(timeout)
            try:
                conn.connect(str(path))
            except (FileNotFoundError, ConnectionRefusedError) as error:
                raise NoSocket(f"nothing listens at {path} ({error})") from error
            conn.sendall((json.dumps(request) + "\n").encode())
            line = conn.makefile("rb").readline()
    except NoSocket:
        raise
    except OSError as error:
        raise core.CommandError(f"the relay at {path} did not answer ({error})") from error
    try:
        return json.loads(line)
    except ValueError as error:
        raise core.CommandError(f"the relay at {path} gave no answer line") from error


def watch(path, request=None):
    """Every stored event, then each new one, until the relay ends or the generator is closed."""
    try:
        conn = socket.socket(socket.AF_UNIX)
        conn.connect(str(path))
        conn.sendall((json.dumps(request or {"op": "watch"}) + "\n").encode())
    except OSError as error:
        raise core.CommandError(f"the relay at {path} did not answer ({error})") from error
    try:
        for line in conn.makefile("rb"):
            yield json.loads(line)
    finally:
        conn.close()


def old_for_pictures(id):
    """Why a relay cannot take pictures, or None: one that started before the feature ignores `images` and answers ok."""
    entry = registry(id)
    if entry and entry.get("images") is not True and entry.get("state") != "gone":
        return "this relay runs older code and would drop the pictures. Restart it, then send again"
    return None


def call(request, timeout=10):
    """One request to the server, which is started first when it is not up."""
    from . import serve

    op = request.get("op")
    if op in ("track", "send", "answer", "cancel", "force") and (entry := registry(request.get("id"))):
        if entry.get("track_version") != 1 and entry.get("state") != "gone":
            return no("Restart this relay to enable explicit track ownership")
    if op == "send" and request.get("images") and (why := old_for_pictures(request.get("id"))):
        return no(f"Not sent: {why}")
    path = sockets() / "serve.sock"
    try:
        return ask(path, request, timeout)
    except NoSocket:
        serve.spawn([*core.muster_cmd(), "serve"], "serve")  # a lost answer is never asked again: it may have been acted on
    end = serve.clock() + 5
    while True:
        try:
            ask(path, {"op": "ping"}, 1)
            break
        except core.CommandError:
            if serve.clock() >= end:
                raise
            serve.sleep(0.05)
    return ask(path, request, timeout)


OLD_SERVER = ("muster serve runs older code than this command and could not be started again, so nothing was started. "
              "Stop the muster serve process (relays keep running), then try again: the next command starts a new one.")
STOP_WAIT = 5  # seconds the old server may take to go


def peer_pid(conn):
    """The pid of the process at the other end of a connected Unix socket."""
    if hasattr(socket, "SO_PEERCRED"):  # Linux: pid, uid, gid
        return struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
    return struct.unpack("i", conn.getsockopt(0, 2, 4))[0]  # macOS: SOL_LOCAL, LOCAL_PEERPID


def server_pid(path):
    """The process that listens at the socket, from the socket itself: no pid file, and it works for a server of any age."""
    with socket.socket(socket.AF_UNIX) as conn:
        conn.connect(str(path))
        return peer_pid(conn)


def stop_server():
    """End the running server so that the next call starts one with this code. It keeps no state and relays are their own
    sessions, so nothing is lost but the answer to a request it was carrying at that moment."""
    from . import serve

    path = sockets() / "serve.sock"
    pid = server_pid(path)
    if pid == os.getpid():
        raise core.CommandError("the server runs in this process")
    os.kill(pid, signal.SIGTERM)
    end = serve.clock() + STOP_WAIT
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return  # its socket file stays: a connect to it is refused, which call reads as no server
        if serve.clock() >= end:
            raise core.CommandError(f"process {pid} did not stop")
        serve.sleep(0.05)


def old_server(answer, model):
    """False when the server understood the start. True when it runs older code and started nothing that still runs.
    A text when the relay it started with the agent's own model could not be ended: what to tell the person."""
    if not answer.get("ok"):
        return answer.get("why") == OLD_SERVER_SAYS
    if not model or answer.get("model") == model:
        return False
    id = answer.get("id")
    try:
        ended = call({"op": "end", "id": id}, timeout=30)
    except core.CommandError as error:
        ended = no(str(error))
    return True if ended.get("ok") else (f"muster serve runs older code: relay {id} started with the agent's own model, not {model}, "
                                          f"and it could not be ended ({ended.get('why')}). End it: muster relay end {id}")


def start_again(request, model):
    """After an old server's answer: one client at a time ends that server and asks a new one. The new answer, or a text
    for the person. It asks once more before it stops anything: another client may have put a new server there while
    this one waited for the lock, and that one must not be stopped."""
    core.lock_path("serve-restart").parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(core.lock_path("serve-restart"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for stop in (False, True):
            if stop:
                try:
                    stop_server()
                except (OSError, core.CommandError) as error:
                    return f"{OLD_SERVER} ({error})"
            answer = call(request, timeout=30)  # call starts a server when none is up
            why = old_server(answer, model)
            if why is not True:
                return why or answer
        return OLD_SERVER
    finally:
        os.close(lock)


def restart_server(args=None):
    """muster serve --restart: end the running server, if one is up, and start one with this code. Relays are their
    own processes and keep running. Under the lock start_again takes, so two restarts never stop each other's server."""
    core.lock_path("serve-restart").parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(core.lock_path("serve-restart"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            stop_server()
        except (FileNotFoundError, ConnectionRefusedError):
            pass  # no server is up
        call({"op": "ping"})  # starts one
    except (OSError, core.CommandError) as error:
        print(f"muster serve was not started again: {error}")
        return 1
    finally:
        os.close(lock)
    return 0


TRACK_CHANGED = "This relay changed tracks. Load the track again."
NOT_IDLE = "not idle"
BACKGROUND = "works in the background: "  # and what; scripts/forge_update.py reads these words
ENDING = "the relay is ending"
ENDED = "the agent has ended"
OLD_SERVER_SAYS = "this muster serve runs older code than the command that asked"


def no(why):
    return {"ok": False, "why": why}


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        relay = self.server.relay
        try:
            self.connection.settimeout(REQUEST_WAIT)
            line = self.rfile.readline(1 << 20)
            request = json.loads(line)
            if not isinstance(request, dict):
                raise ValueError
        except (OSError, ValueError):
            return self.reply(no("not a request line"))
        if request.get("op") == "watch":
            return relay.watch(self.connection, request.get("expected_track"))
        if relay.assistant_scope:
            op = request.get("op")
            try:
                if op == "assistant_tool" and (not relay.proc or peer_pid(self.connection) != relay.proc.pid):
                    return self.reply(no("This tool request did not come from the assistant."))
                if op in ("assistant_review", "answer", "retry-review", "offer") and peer_pid(self.connection) != server_pid(sockets() / "serve.sock"):
                    return self.reply(no("This request did not come from the engine server."))
            except OSError:
                return self.reply(no("The assistant request could not be verified."))
        answer = relay.handle(request)
        self.reply(answer)
        if request.get("op") == "end" and answer["ok"]:
            relay.end()

    def reply(self, answer):
        try:
            self.wfile.write((json.dumps(answer) + "\n").encode())
            self.wfile.flush()
        except OSError:
            pass


def never_asks(kind, mode):
    """Whether an agent of this kind at this mode is never asked about: a Claude at auto or yolo (#880). Its hook
    (forge's hooks/track.sh) reads FORGE_NEVER_ASK and denies; the other kinds do not ask at all."""
    return kind == "claude" and mode in ("auto", "yolo")


FORMS = ("claude", "codex")  # the kinds whose own questions come as a form (questions_of, codex_questions)


def codex_config():
    """CODEX_CONFIG for codex-acp: the person's own, with Codex's hook trust check off (the human's decision of
    2026-12-23, as multiplexers/codex-start.sh does in a terminal). Codex trusts one exact copy of a plugin and updates
    plugins by itself when it starts, so after a release forge's hooks stopped in silence and Home lost the agent.
    It means that hooks checked into the repository (.codex/) run too without Codex asking. Also whether the person's own
    could be read."""
    try:
        own = json.loads(os.environ.get("CODEX_CONFIG") or "{}")
    except ValueError:
        own = None
    good = isinstance(own, dict)
    return json.dumps({**(own if good else {}), "bypass_hook_trust": True}), good


def codex_questions(params):
    """(questions, late, untold) of a form of Codex's own question tools (codex-acp 2.15.0). Each of its fields says in
    _meta.codex whether it is a question (isOther) or the note beside one (role); an MCP server's form has neither. late:
    request_user_input_async, whose question stays open after its turn. untold: what to tell the person of each question
    with no choices, which Home cannot take an answer to."""
    def own(field):
        meta = field.get("_meta") if isinstance(field, dict) else None
        return meta["codex"] if isinstance(meta, dict) and isinstance(meta.get("codex"), dict) else {}

    schema = params.get("requestedSchema")
    fields = schema.get("properties") if params.get("mode") == "form" and isinstance(schema, dict) else None
    fields = {key: field for key, field in fields.items() if own(field).get("role") != "user_note"} if isinstance(fields, dict) else {}
    if not fields or not all("isOther" in own(field) for field in fields.values()):
        return [], False, []
    found, untold = [], []
    for key, field in fields.items():
        text = field["title"] if isinstance(field.get("title"), str) else ""
        options = field.get("oneOf") if isinstance(field.get("oneOf"), list) else []
        options = [o for o in options if isinstance(o, dict) and isinstance(o.get("const"), str) and o["const"]]
        if not options:
            untold.append(f"The agent asked for a secret, and got no answer. Do not send it as a message, because a chat is saved: {text}"
                          if own(field).get("isSecret") else
                          f"The agent asked a question with no choices, and got no answer. Send the answer as a message: {text}")
            continue
        found.append({"key": key, "text": text, "many": False, "options": [
            (o["const"], f"{o['const']}: {o['description']}" if isinstance(o.get("description"), str) and o["description"]
             and o["const"] != "None of the above" else o["const"])  # the adapter's own choice: it names a note field, which Home has not
            for o in options]})
    return found, own(params).get("delivery") == "async", untold


def questions_of(params):
    """The questions of an AskUserQuestion form (claude-agent-acp 0.117.1: fields question_0, question_1, ..., and the
    tool call's id, which only this form has), or [] for any other form: an MCP server's own form, whatever its fields,
    and Claude's offer of another model have no place in Home."""
    schema = params.get("requestedSchema") if isinstance(params.get("toolCallId"), str) and params["toolCallId"] else None
    fields = schema.get("properties") if isinstance(schema, dict) else None
    found = []
    while params.get("mode") == "form" and isinstance(fields, dict) and isinstance(field := fields.get(f"question_{len(found)}"), dict):
        many = field.get("type") == "array"
        options = (field["items"].get("anyOf") if isinstance(field.get("items"), dict) else None) if many else field.get("oneOf")
        options = [o for o in options if isinstance(o, dict) and isinstance(o.get("const"), str) and o["const"]] if isinstance(options, list) else []
        if not options:
            return []
        text = field.get("description") or params.get("message")  # one question: its text is the form's message
        found.append({"key": f"question_{len(found)}", "text": text if isinstance(text, str) else "", "many": many, "options": [
            (o["const"], f"{o['const']}: {o['description']}" if isinstance(o.get("description"), str) and o["description"] else o["const"])
            for o in options]})
    return found


def cancelled(entry):
    """The answer that cancels an open request: a form's, or a permission's."""
    return {"action": "cancel"} if entry.get("form") else {"outcome": {"outcome": "cancelled"}}


class Relay:
    def __init__(self, id, kind, cwd, argv, load, strip, model=None, bound_track=None, mode=None, assistant_scope=None):
        self.id, self.kind, self.cwd, self.argv, self.load, self.strip = id, kind, cwd, argv, load, strip
        self.model = model
        self.mode, self.permission_mode = mode, None  # the launch's mode, and the agent's own permission mode
        self.assistant_scope = assistant_scope
        self.assistant_review = None
        self.assistant_tools = 0  # tool calls that run now: one can outlive its cancelled turn
        self.offer = None  # the one start proposed to the person: {"offer": token, "repo", "access", "brief"}
        self.launching = {}  # token -> an offer whose Start the person tapped, until Home says how it ended
        self.idle_at = time.monotonic()
        self.rest_at = None  # the wall clock when the state last became idle: serve.background compares files with it
        self.track = None if assistant_scope else bound_track or worktree(cwd)
        self.owner = None
        self.owner_at = 0
        self.report_session = load
        self.lock = threading.Lock()  # every field below but proc and pending
        self.out = queue.Queue(maxsize=256)  # lines for the adapter's stdin; only the writer thread writes them
        self.events = []
        self.watchers = []
        self.queue = []  # (q, text, images) of messages that wait for the turn to end
        self.takes_images = False
        self.open = {}  # token -> {"rpc", "options", "tool"}, and "form" for a question of a form
        self.pending = {}  # JSON-RPC id -> callback(message or None)
        self.ids = itertools.count(1)
        self.epoch = secrets.randbits(96)
        self.requests = self.messages = self.turns = 0
        self.state = self.why = self.session = self.agent_info = None
        self.turn = False
        self.cancellation = None
        self.unasked = False  # the turn that runs is Codex's own (own_turn)
        self.ending = False
        self.gone_why = None
        self.done = threading.Event()
        self.proc = None
        place = folder() / f"pictures-{id}"
        self.pictures = place if place.is_dir() else None  # the folder of the agent's pictures, once it holds one; a Restart finds it again
        self.started = track.start_time(os.getpid())

    # events and the registry file; callers hold the lock
    def emit(self, kind, **fields):
        event = {"n": len(self.events) + 1, "at": time.time(), "kind": kind, **fields}
        self.events.append(event)
        for watcher, conn in self.watchers[:]:
            try:
                watcher.put_nowait(event)
            except queue.Full:
                self.watchers.remove((watcher, conn))
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def save(self):
        core.save_json(folder() / (self.id + ".json"), {
            "id": self.id, "pid": os.getpid(), "started": self.started, "kind": self.kind, "cwd": self.cwd,
            "session": self.session or self.load, "state": self.state, "why": self.why, "seq": len(self.events),
            "turns": self.turns, "blank": self.load is None and not self.turn and not self.turns, "queued": len(self.queue), "agent_info": self.agent_info, "at": time.time(), "rest_at": self.rest_at,
            "agent_pgid": self.proc.pid if self.proc else None, "model": self.model, "mode": self.mode,
            "track": self.track, "track_version": 1, "images": True, "hook_owner": self.owner,
            **({"assistant_scope": self.assistant_scope, "review": self.assistant_review} if self.assistant_scope else {}),
            **({"pictures": str(self.pictures)} if self.pictures else {})})

    def refresh(self):
        if self.state == "gone":
            return
        # a late question holds nothing while its agent works: Home then shows Stop, and the row's question comes from the hooks
        waits = [r for r in self.open.values() if not (self.turn and self.late(r))]
        new = ("blocked" if waits else "working" if self.turn else "starting" if self.session is None else "idle")
        if new != self.state:
            self.state, self.why = new, None
            if new == "idle":
                self.idle_at, self.rest_at = time.monotonic(), time.time()
            self.emit("state", state=new, why=None)
            self.save()

    def finish(self, why):
        with self.lock:
            if self.state == "gone":
                return
            self.end_requests("elsewhere")
            for token in list(self.launching):
                self.op_offer(token, "lost")
            self.end_offer("ended")
            for q, *_ in self.queue:
                self.emit("unqueued", q=q)
            self.queue.clear()
            self.assistant_review_finished("error")
            self.state, self.why = "gone", why
            self.emit("state", state="gone", why=why)
            self.save()

    @staticmethod
    def late(entry):
        return "worker_message" in entry or "issues" in entry or bool((entry.get("form") or {}).get("late"))

    def end_requests(self, how, only=None):
        tokens = [t for t, r in self.open.items() if only is None or only(r)]
        for token in tokens:
            del self.open[token]
            self.emit("request-ended", request=token, how=how)
        return bool(tokens)

    def op_offer(self, token, how, link=None):  # lock held: the check and the change are one step, so an offer starts once
        # link: Home's own address of what started, which the card then leads to
        if how in ("taken", "declined") and self.offer and self.offer["offer"] == token:
            if how == "taken":
                from . import assistant

                checked = assistant.tool(self.assistant_scope, {"tool": "forge_propose_start", "args": self.offer},
                                         model=self.model, review=self.assistant_review)
                if not checked["ok"]:
                    return checked
                self.launching[token] = self.offer
            self.offer = None
        elif how in ("started", "refused", "lost") and token in self.launching:
            entry = self.launching.pop(token)
            if how == "refused" and not self.offer:  # nothing started: the person can tap again
                self.offer = entry
                self.emit("offer", **entry)
                return {"ok": True}
            how = "replaced" if how == "refused" else how
        else:
            return no("that start is no longer open")
        self.idle_at = time.monotonic()
        self.emit("offer-ended", offer=token, how=how, **({"link": link} if how == "started" and isinstance(link, str) and link else {}))
        return {"ok": True, "start": self.launching[token]} if how == "taken" else {"ok": True}

    def end_offer(self, how):  # lock held
        if self.offer:
            self.emit("offer-ended", offer=self.offer["offer"], how=how)
        self.offer = None

    def rested(self):  # lock held
        return (self.state == "idle" and not self.queue and not self.assistant_tools and not self.offer
                and time.monotonic() - self.idle_at >= ASSISTANT_IDLE)

    # the adapter
    def send_rpc(self, message):
        # callers hold the lock: a write could block on a full pipe, so the writer thread writes
        if self.gone_why:
            return False
        try:
            self.out.put_nowait(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            return True
        except queue.Full:
            if not self.gone_why:
                self.gone_why = "the agent stopped reading relay messages"
                threading.Thread(target=self.kill, daemon=True).start()
            return False

    def write_loop(self):
        while (line := self.out.get()) is not None:
            try:
                self.proc.stdin.write(line)
                self.proc.stdin.flush()
            except (OSError, ValueError):
                return  # the adapter is gone: the reader sees its stdout close

    def call(self, method, params, callback):
        id = next(self.ids)
        self.pending[id] = callback
        if not self.send_rpc({"id": id, "method": method, "params": params}):
            self.pending.pop(id, None)
            return False
        return True

    def call_wait(self, method, params, deadline):
        answer = queue.Queue()
        if not self.call(method, params, answer.put):
            return None
        try:
            return answer.get(timeout=max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            raise TimeoutError from None

    def read_loop(self):
        for line in self.proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict):
                self.dispatch(message)
        try:
            code = self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.kill()
            code = self.proc.wait()
        self.finish(self.gone_why or ("ended" if self.ending else f"the agent exited with code {code}"))
        for callback in list(self.pending.values()):
            callback(None)
        while True:
            try:
                self.out.put_nowait(None)
                break
            except queue.Full:
                try:
                    self.out.get_nowait()
                except queue.Empty:
                    pass
        self.done.set()

    def dispatch(self, message):
        method, params = message.get("method"), message.get("params") or {}
        if method and "id" in message:
            if method == "session/request_permission":
                self.permission(message["id"], params)
            elif method == "elicitation/create":
                with self.lock:
                    questions, late, untold = codex_questions(params) if self.kind == "codex" else (questions_of(params), False, [])
                    for text in untold:
                        self.emit("notice", text=text)
                    if questions:
                        self.ask_form({"rpc": message["id"], "tool": params.get("toolCallId"), "left": questions, "content": {}, "late": late,
                                       "untold": untold})
                        self.refresh()
                    else:
                        # codex-acp words a decline of a late question as "The user declined to answer", and tells nothing on an error
                        self.send_rpc({"id": message["id"], "error": {"code": -32000, "message": "not shown to the user"}}
                                      if late else {"id": message["id"], "result": {"action": "decline"}})
            else:
                self.send_rpc({"id": message["id"], "error": {"code": -32601, "message": "method not found"}})
        elif method == "session/update":
            self.updated(params.get("update") or {})
        elif method == "$/cancel_request":
            rid = params.get("requestId", params.get("id"))
            with self.lock:
                self.end_requests("elsewhere", lambda r: "rpc" in r and r["rpc"] == rid)
                self.refresh()
        elif "id" in message:
            callback = self.pending.pop(message["id"], None)
            if callback:
                callback(message)

    def keep(self, block, kept):
        """An image block as an event may carry it: a file path, never bytes (its base64 must not sit in the events, nor reach the watch's redaction)."""
        place = folder() / f"pictures-{self.id}"
        path = pictures.kept(block.get("data"), place) if len(kept) < pictures.MAX_COUNT else None
        if path is None:
            return {"type": "image", "dropped": True}
        kept.append(path)
        self.pictures = place
        return {"type": "image", "mimeType": pictures.MIME[Path(path).suffix], "path": path}

    def updated(self, update):
        kept, kind, had = [], update.get("sessionUpdate"), self.pictures
        content = update.get("content")
        # decoded and written outside the lock: the reader loop is the only caller, and a send must not wait on the disk
        if isinstance(content, dict) and isinstance(content.get("data"), str):
            if kind == "agent_message_chunk" and content.get("type") == "image":
                update = {**update, "content": self.keep(content, kept)}
            else:  # a replayed or answered picture
                update = {**update, "content": {**{k: v for k, v in content.items() if k != "data"},
                                                **({"dropped": True} if kind == "user_message_chunk" else {})}}
        elif kind in ("tool_call", "tool_call_update") and isinstance(content, list):
            update = {**update, "content": [
                {**item, "content": self.keep(item["content"], kept)}
                if isinstance(item, dict) and item.get("type") == "content" and isinstance(item.get("content"), dict)
                and item["content"].get("type") == "image" else item for item in content]}
        with self.lock:
            if kind == "current_mode_update":
                self.permission_mode = update.get("currentModeId")
            if kind == "session_info_update" and self.kind == "codex":
                self.own_turn(update)
            if self.pictures != had:
                try:
                    self.save()  # before the event: who reads its path finds the folder in the record
                except OSError:  # a full disk must not end the reader; the next picture tries again
                    self.pictures = had
            self.emit("update", update=update, **({"pictures": kept} if kept else {}))
            done = update.get("toolCallId")
            if done and update.get("status") in ("completed", "failed"):
                self.end_requests("elsewhere", lambda r: r.get("tool") == done)
                self.refresh()

    def own_turn(self, update):  # lock held
        """A turn that no prompt of the relay asked for: the answer to a late question starts one. codex-acp tells it only
        by the thread's status. Until the session is open that status is about the past."""
        meta = update.get("_meta") if isinstance(update.get("_meta"), dict) else {}
        status = meta["codex"].get("threadStatus") if isinstance(meta.get("codex"), dict) else None
        active = status.get("type") == "active" if isinstance(status, dict) else None
        if active and self.session and not self.turn:
            self.turn = self.unasked = True
            self.refresh()
        elif active is False and self.unasked:
            failed = status.get("type") == "systemError"
            if failed:
                self.emit("notice", text="the agent's turn failed")
            self.close_turn("error" if failed else "cancelled" if self.cancellation else "end_turn")

    def permission(self, rpc, params):
        tool = params.get("toolCall") or {}
        options = [o for o in params.get("options") or [] if isinstance(o, dict) and isinstance(o.get("optionId"), str) and o["optionId"]]
        with self.lock:
            if (never_asks(self.kind, self.mode) and self.permission_mode in DECIDES
                    and tool.get("name") and tool["name"] not in QUESTIONS):
                option = next((o["optionId"] for o in options if o.get("kind") == "reject_once"), None)
                self.send_rpc({"id": rpc, "result": {"outcome":
                    {"outcome": "selected", "optionId": option} if option else {"outcome": "cancelled"}}})
                return  # nobody is asked: no event, so the row stays Working
            self.requests += 1
            token = f"{self.epoch}-{self.requests}"
            # the option ids stay here, by index: a client picks an index and never sees an id
            self.open[token] = {"rpc": rpc, "options": [(o.get("kind"), o.get("optionId")) for o in options],
                                "tool": tool.get("toolCallId")}
            self.emit("request", request=token, tool=tool, options=[
                {"name": o["name"] if isinstance(o.get("name"), str) else "", "kind": o.get("kind")} for o in options])
            self.refresh()

    def ask_form(self, form):  # lock held
        """Show the form's next question as a request with choices, which every client already draws and answers."""
        question, picked = form["left"][0], form["content"].get(form["left"][0]["key"], [])
        self.requests += 1
        token = f"{self.epoch}-{self.requests}"
        last = "Done" if question["many"] and picked else "Skip"
        self.open[token] = {"rpc": form["rpc"], "tool": form["tool"], "form": form, "messages": self.messages,
                            "options": [*(("choice", const) for const, _ in question["options"]), ("reject_once", last)]}
        self.emit("request", request=token, tool={"toolCallId": form["tool"], "title": question["text"] + (" (pick one or more)" if question["many"] else "")},
                  options=[*({"name": name, "kind": "choice"} for _, name in question["options"]), {"name": last, "kind": "reject_once"}])

    def answer_form(self, form, pick):  # lock held
        """Take one pick (None: Skip or Done) into the form, and send the form's answer after its last question."""
        question, content = form["left"][0], form["content"]
        if pick is not None:
            content = {**content, question["key"]: [*content.get(question["key"], []), pick] if question["many"] else pick}
        options = [o for o in question["options"] if o[0] != pick]
        left = form["left"][1:] if pick is None or not question["many"] or not options else [{**question, "options": options}, *form["left"][1:]]
        if not left:
            # Codex hears that nothing was picked only from a decline: with an empty accept it is told nothing. A decline is
            # for the whole form, so not when it held a question that the person could not answer
            nothing = self.kind == "codex" and not content and not form["untold"]
            return self.send_rpc({"id": form["rpc"], "result": {"action": "decline"} if nothing else {"action": "accept", "content": content}})
        self.ask_form({**form, "left": left, "content": content})
        return True

    def start_turn(self, text, images=(), review=None):  # lock held
        blocks, gone = [], []
        for path in images:
            try:
                # ponytail: read under the lock (about 0.1 s for 28 MiB); read in op_send and keep the bytes on the queue entry if a relay ever stalls here
                mime, data = pictures.read(path, whole=self.takes_images)
            except pictures.Refused:
                gone.append(path)
                continue
            blocks.append({"type": "image", "mimeType": mime, "data": base64.b64encode(data).decode("ascii")})
        # the pictures keep their order among the lines; a gone one is a line, never a block
        lines = [f"Picture: {p} (the file is gone)" if p in gone else f"Picture: {p}" for p in images
                 if p in gone or not self.takes_images]
        if lines:
            text = "\n".join(([text, ""] if text else []) + lines)
        if not self.takes_images:
            blocks = []
        if images and not text:
            text = "Picture."
        if self.assistant_scope:
            self.assistant_review = review
        if not self.call("session/prompt", {"sessionId": self.session, "prompt": [{"type": "text", "text": text}, *blocks]}, self.turn_ended):
            self.assistant_review = None
            return False
        self.turn = True
        return True

    def turn_ended(self, message):
        if message is None:
            return
        with self.lock:
            if "error" in message:
                self.emit("notice", text=f"the agent's turn failed: {(message['error'] or {}).get('message')}")
            self.close_turn("error" if "error" in message else (message.get("result") or {}).get("stopReason", "end_turn"))

    def assistant_review_finished(self, stop):  # lock held
        if not self.assistant_review:
            return
        from . import assistant_reviews, runs

        review, self.assistant_review = self.assistant_review, None
        try:
            if why := assistant_reviews.finish(self.assistant_scope, review, stop):
                self.emit("notice", text=why)
        except runs.ERRORS as error:
            core.log("assistant", f"{self.assistant_scope}: review result could not be saved ({error})")

    def close_turn(self, stop):  # lock held
        self.assistant_review_finished("cancelled" if self.cancellation else stop)
        self.emit("turn", stop=stop)
        self.turn = self.unasked = False
        self.cancellation = None
        self.turns += 1
        self.end_requests("elsewhere", lambda r: not self.late(r))
        self.next_queued()
        self.refresh()

    def next_queued(self):  # lock held
        if self.queue and self.session and not self.turn and self.state != "gone" and not self.branch_refusal():
            if self.assistant_scope and (why := self.assistant_changed()):
                for q, *_ in self.queue:
                    self.emit("unqueued", q=q)
                self.queue.clear()
                self.emit("notice", text=why)
                return
            q, text, images = self.queue[0]
            if self.start_turn(text, images):
                self.queue.pop(0)
                self.answer_by_message(q)
                self.emit("sent", q=q)

    def answer_by_message(self, q):  # lock held
        # A message cannot answer a question opened after Send or discard picks made on its card.
        def answers(r):
            return "form" in r and self.late(r) and not r["form"]["content"] and r["messages"] < int(q.rsplit("-", 1)[1])

        for entry in self.open.values():
            if answers(entry):
                # An error tells Codex nothing in the person's name.
                self.send_rpc({"id": entry["rpc"], "error": {"code": -32000, "message": "answered by a message"}})
        self.end_requests("allowed", answers)

    def kill(self):
        for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, None)):
            try:
                os.killpg(self.proc.pid, sig)
            except (ProcessLookupError, PermissionError):
                return
            try:
                self.proc.wait(wait)
                return
            except subprocess.TimeoutExpired:
                continue

    def end(self):
        self.ending = True
        if self.proc is not None:
            threading.Thread(target=self.kill, daemon=True).start()

    def branch_refusal(self):
        if not self.track:
            return None
        from . import events, runs, status

        try:
            with core.limited(5):
                found = events.context(self.track)
            run = runs.load(found[1]["card"]) if found and track.is_ours(found[1]) else None
            if not run and stat.S_ISREG((Path(self.track) / ".git").stat().st_mode):
                # A linked worktree can have a missing card link and still have a run.
                omitted = []
                run = next((r for _, r, _ in status.records(omitted) if track.is_ours(r) and not r.get("retired")
                            and r.get("worktree") == self.track), None)
                if not run and omitted:
                    return "The bound worktree's run could not be read"
        except (OSError, ValueError, KeyError, TypeError):
            return "The bound worktree's run could not be read"
        if run and track.is_ours(run) and not run.get("retired"):
            return track.branch_refusal(run)
        return None

    def route(self, request):
        pid, started = request.get("pid"), request.get("started")
        session = request.get("session_id")
        if request.get("agent_id") or not isinstance(session, str) or not session or type(pid) is not int or pid <= 1:
            return no("the hook does not own this relay")
        if not isinstance(started, str) or not started or track.start_time(pid) != started:
            return no("the hook's process start could not be verified")
        replaced = False
        if self.owner is None:
            if not self.report_session:
                return {**no("the relay is starting"), "starting": True}
            if session != self.report_session:
                return no("the hook does not own this relay")
        elif (self.owner["pid"], self.owner["started"]) != (pid, started):
            # codex-acp starts its app-server again after a crash: the same session then reports from a new process
            if session != self.owner["session"] or track.start_time(self.owner["pid"]) == self.owner["started"]:
                return no("the hook does not own this relay")
            replaced = True
        at = request.get("at")
        at = at if isinstance(at, (float, int)) and 0 < at <= time.time() + 1 else self.owner_at
        if self.owner is None or replaced or at > self.owner_at and session != self.owner["session"]:
            previous = self.owner
            self.owner = {"pid": pid, "started": started, "session": session}
            try:
                self.save()
            except OSError as error:
                self.owner = previous
                return no(f"the hook owner could not be saved: {error}")
        self.owner_at = max(self.owner_at, at)
        return {"ok": True, "track": self.track}

    def assistant_changed(self):
        from . import assistant

        return assistant.changed(self.assistant_scope, self.model)

    def assistant_tool(self, request):
        from . import assistant

        if why := self.assistant_changed():
            return no(why)
        with self.lock:
            if self.ending or not self.turn or self.cancellation:
                return no("The assistant has no active turn.")
            review, turn, messages = self.assistant_review, self.turns, self.messages
            self.assistant_tools += 1
        try:
            answer = assistant.tool(self.assistant_scope, request, model=self.model, review=review)
        finally:
            with self.lock:
                self.assistant_tools -= 1
        changes = answer.pop("issues", None)
        message = answer.pop("worker_message", None)
        if changes or message:
            with self.lock:
                if self.ending or self.state == "gone" or not self.turn or self.cancellation or self.turns != turn or self.messages != messages:
                    return no("The assistant’s proposal was superseded.")
                self.end_requests("ended", lambda entry: "worker_message" in entry or "issues" in entry)
                self.requests += 1
                token = f"{self.epoch}-{self.requests}"
                if changes:
                    self.open[token] = {"issues": changes}
                    self.emit("request", request=token, tool={"kind": "issues"}, changes=changes)
                else:
                    self.open[token] = {"worker_message": message}
                    self.emit("request", request=token, tool={"kind": "worker_message", "title": message["message"]},
                              card=message["card"], repo=message["repo"],
                              options=[{"kind": "allow_once", "name": "Send"}, {"kind": "reject_once", "name": "Cancel"}])
                self.refresh()
        if start := answer.pop("start", None):
            with self.lock:
                if self.ending or self.state == "gone" or not self.turn or self.cancellation or self.turns != turn or self.messages != messages:
                    return no("The assistant has no active turn.")
                self.end_offer("replaced")
                self.requests += 1
                self.offer = {"offer": f"{self.epoch}-{self.requests}", **start}
                self.emit("offer", **self.offer)
        return answer

    def deliver_issues(self, selected):
        from . import assistant

        results = []
        try:
            for row, images in selected:
                result = assistant.tool(self.assistant_scope, {"tool": "forge_issues", "args": {}},
                                        model=self.model, instruction=(row, images))
                results.append({"repo": row["repo"], "action": row["action"], "number": result.get("number", row.get("number")),
                                "ok": result["ok"], "text": result.get("text") or result.get("why")})
        finally:
            with self.lock:
                self.assistant_tools -= 1
                self.emit("issue-results", results=results)

    def deliver_worker_message(self, message):
        from . import assistant

        text = "Delivery could not be confirmed."
        try:
            result = assistant.tool(self.assistant_scope, {"tool": "forge_message", "args": {}},
                                    model=self.model, instruction=message)
            text = result.get("text") or result.get("why")
            if result.get("delivery") == "uncertain":
                text = "Delivery could not be confirmed. " + (text or "")
            elif result["ok"]:
                text = text or "The worker’s inbox accepted the message."
            else:
                text = text or "The message was refused."
        finally:
            with self.lock:
                self.assistant_tools -= 1
                self.emit("notice", text=text)

    def assistant_wake(self, review):  # lock held
        from . import assistant, assistant_reviews

        if self.ending or self.state != "idle" or self.turn or self.queue:
            return {**no("The assistant chat is busy."), "busy": True}
        current = assistant.availability(self.assistant_scope)
        if (not current["ok"] or self.assistant_scope == "general" or current.get("model") != self.model
                or not assistant_reviews.ACCESS <= set(current.get("access", []))):
            return {**no("Forge Assistant review access or the model changed."), "busy": True}
        if not self.start_turn(assistant_reviews.prompt(review), review=review):
            return no(self.gone_why or "The assistant did not start the review.")
        self.emit("notice", text=f"Review started for {review['pr']} at {review['head'][:12]}.")
        self.refresh()
        return {"ok": True, "state": "working"}

    # clients
    def handle(self, request):
        op = request.get("op")
        if self.assistant_scope:
            if op == "assistant_tool":
                return self.assistant_tool(request)
            if op not in ("answer", "retry-review", "status", "send", "cancel", "unqueue", "offer", "assistant_review") and not (op == "end" and request.get("idle") is True):
                return no("This action is unavailable in Forge Assistant.")
        with self.lock:
            if op == "assistant_review" and self.assistant_scope:
                return self.assistant_wake(request.get("review"))
            if op == "status":
                return {"ok": True, "state": self.state, "why": self.why, "session": self.session, "queued": len(self.queue),
                        "seq": len(self.events), "turns": self.turns}
            if "expected_track" in request and request["expected_track"] != self.track:
                return no(TRACK_CHANGED)
            if self.ending:
                return no(ENDING)
            if op == "end":
                if request.get("idle") and (self.state != "idle" or self.queue or self.assistant_tools):
                    return no(NOT_IDLE)
                self.ending = True
                return {"ok": True}
            if self.state is None and op != "route":
                return no("the relay is starting")
            if self.state == "gone":
                return no(ENDED)
            if self.gone_why and op in ("send", "cancel", "force", "answer"):
                return no(self.gone_why)
            if op == "route":
                return self.route(request)
            if op == "track":
                destination = request.get("track")
                if not isinstance(destination, str) or not os.path.isabs(destination):
                    return no("the track must be an absolute path")
                if destination == self.track:
                    return {"ok": True}
                previous, waiting = self.track, self.queue
                self.track, self.queue = destination, []
                try:
                    self.save()
                except OSError as error:
                    self.track, self.queue = previous, waiting
                    return no(f"the track could not be saved: {error}")
                self.emit("track", track=self.track)
                for q, *_ in waiting:
                    self.emit("unqueued", q=q)
                if waiting:
                    self.emit("notice", text="Queued messages were withdrawn because the relay changed tracks.")
                return {"ok": True}
            if op in ("send", "cancel", "force", "answer") and (why := self.branch_refusal()):
                return no(why)
            if op == "send":
                return self.op_send(request.get("text"), request.get("images"))
            if op == "force":
                if not self.turn or self.state != "working" or self.cancellation or any(not self.late(r) for r in self.open.values()):
                    return no("the turn cannot be interrupted now")
                index = next((i for i, (q, *_) in enumerate(self.queue) if q == request.get("q")), None)
                if index is None:
                    return no("that message is not waiting")
                if not self.send_rpc({"method": "session/cancel", "params": {"sessionId": self.session}}):
                    return no(self.gone_why)
                q, text, images = self.queue.pop(index)
                self.queue.insert(0, (q, "Address this first, then continue the interrupted work unless this message changes the plan.\n\n" + text, images))
                self.cancellation = "force"
                return {"ok": True}
            if op == "cancel":
                if not self.turn:
                    return no("no turn is running")
                self.end_requests("ended", lambda entry: "worker_message" in entry or "issues" in entry)
                for token, entry in list(self.open.items()):  # ACP: a cancelled turn answers each open request as cancelled
                    if self.late(entry):  # it outlives its turn, and the person did not cancel it
                        continue
                    if not self.send_rpc({"id": entry["rpc"], "result": cancelled(entry)}):
                        return no(self.gone_why)
                    self.end_requests("ended" if entry.get("form") else "denied", lambda r: r is entry)
                self.refresh()
                if self.unasked and self.cancellation in ("stop", "force-stopped"):  # Codex may never report the end of its own turn
                    self.close_turn("cancelled")
                    return {"ok": True}
                if self.cancellation in ("force", "force-stopped"):
                    self.cancellation = "force-stopped"
                    return {"ok": True}
                if not self.send_rpc({"method": "session/cancel", "params": {"sessionId": self.session}}):
                    return no(self.gone_why)
                self.cancellation = "stop"
                return {"ok": True}
            if op == "unqueue":
                for i, (q, *_) in enumerate(self.queue):
                    if q == request.get("q"):
                        del self.queue[i]
                        self.emit("unqueued", q=q)
                        self.save()
                        return {"ok": True}
                return no("that message is not waiting")
            if op == "retry-review":
                from . import assistant_reviews, runs

                if not self.assistant_scope or self.assistant_scope == "general":
                    return no("Choose a run with a failed review.")
                if self.state != "idle" or self.queue or self.turn:
                    return no("This chat is busy. Retry the review when it is idle.")
                try:
                    result = assistant_reviews.retry(self.assistant_scope, request.get("failure"))
                except runs.ERRORS as error:
                    return no(f"The review could not be retried: {error}")
                if result["ok"]:
                    self.emit("notice", text="Review retry requested.")
                    self.save()
                return result
            if op == "offer":
                return self.op_offer(request.get("offer"), request.get("how"), request.get("link"))
            if op == "answer":
                token = request.get("request")
                if not self.assistant_scope:
                    return self.op_answer(token, request)
                entry = self.open.get(token) if isinstance(token, str) else None
                allow = request.get("allow")
                if not entry or not ("worker_message" in entry or "issues" in entry):
                    return no("That approval is no longer open.")
                selected = []
                if "issues" in entry and allow is True:
                    rows, picks = entry["issues"], request.get("changes")
                    if not isinstance(picks, list) or not picks or self.assistant_review:
                        return no("Choose the issue changes to apply.")
                    seen = set()
                    for pick in picks:
                        if not isinstance(pick, list) or len(pick) != 2:
                            return no("Choose a valid issue change.")
                        index, images = pick
                        if (type(index) is not int or not 0 <= index < len(rows) or index in seen or
                                not isinstance(images, list) or not all(isinstance(path, str) for path in images) or
                                (images and rows[index]["action"] not in ("create", "edit", "comment"))):
                            return no("Choose valid issue changes and images.")
                        selected.append((rows[index], images))
                        seen.add(index)
                elif "changes" in request:
                    return no("That selection does not match this approval.")
                if not isinstance(allow, bool) or "choice" in request:
                    return no("Choose Send or Cancel.")
                self.end_requests("allowed" if allow else "denied", lambda pending: pending is entry)
                if allow:
                    self.assistant_tools += 1
                    if selected:
                        threading.Thread(target=self.deliver_issues, args=(selected,), daemon=True).start()
                    else:
                        threading.Thread(target=self.deliver_worker_message, args=(entry["worker_message"],), daemon=True).start()
                self.refresh()
                return {"ok": True}
        return no(f"unknown op {op!r}")

    def op_send(self, text, images=None):  # lock held
        text = clean(text) if isinstance(text, str) else ""
        if self.assistant_scope:
            if why := self.assistant_changed():
                return no(why)
            if text.lstrip().startswith(("/", "!")):
                return no("Forge Assistant accepts chat messages. Enter your request in words.")
        if images is None:
            images = []
        if not isinstance(images, list) or not all(isinstance(p, str) for p in images):
            return no("images must be a list of paths")
        try:
            pictures.checked(images)  # the relay does not trust its caller
        except pictures.Refused as refusal:
            return no(str(refusal))
        if images and self.assistant_scope and not self.takes_images:
            return no("This assistant cannot read images. Choose an image-capable assistant.")
        if not text.strip() and not images:
            return no("a message needs some text")
        if not os.path.isdir(self.track or self.cwd):
            self.gone_why = "its folder is gone"
            threading.Thread(target=self.kill, daemon=True).start()
            return no("its folder is gone")
        if self.assistant_scope and self.end_requests("ended", lambda entry: "worker_message" in entry or "issues" in entry):
            self.refresh()
        if self.queue:
            self.next_queued()
            if self.gone_why:
                return no(self.gone_why)
        free = self.state == "idle" and not self.queue and not self.turn
        if free and not self.start_turn(text, images):
            return no(self.gone_why)
        self.messages += 1
        token = f"{self.epoch}-{self.messages}"
        self.emit("said", q=token, text=text, queued=not free, **({"images": images} if images else {}))
        if free:
            self.refresh()
            return {"ok": True, "state": "working"}
        self.queue.append((token, text, images))
        self.next_queued()
        self.refresh()
        self.save()
        return {"ok": True, "state": "queued"}

    def op_answer(self, token, request):  # lock held
        entry = self.open.get(token)
        if entry is None:
            return no("that request is not open")
        options = entry["options"]
        kinds = [kind for kind, _ in options]
        if "choice" in request:
            n = request["choice"]
            if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n < len(options):
                return no("choice must be the number of one of the answers")
            if kinds[n] in ALWAYS:
                return no("that answer is not offered")
            kind, option = options[n]
            if option is None:
                return no("that answer has no id, so it cannot be sent")
        else:
            allow = request.get("allow")
            if not isinstance(allow, bool):
                return no("allow must be true or false")
            if allow and kinds.count("allow_once") != 1:
                return no("the agent offered no allow-once option" if "allow_once" not in kinds
                          else "this request has several answers: pick one")
            if allow and kinds.count("reject_once") > 1:
                return no("this request has several answers: pick one")
            kind = "allow_once" if allow else "reject_once"
            option = next((o for k, o in options if k == kind), None) if allow or kinds.count("reject_once") == 1 else None
            if allow and option is None:
                return no("the allow-once answer has no id, so it cannot be sent")
        if entry.get("form"):
            how = "allowed"  # Skip and Done are answers too
            sent = self.answer_form(entry["form"], option if kind == "choice" else None)
        else:
            how = "denied" if kind == "reject_once" else "allowed"
            sent = self.send_rpc({"id": entry["rpc"], "result": {"outcome": {"outcome": "selected", "optionId": option}}
                                  if option is not None else cancelled(entry)})
        if not sent:
            return no(self.gone_why)
        del self.open[token]
        self.emit("request-ended", request=token, how=how)
        self.refresh()
        return {"ok": True}

    def watch(self, conn, expected_track=None):
        mine = queue.Queue(maxsize=256)
        conn.settimeout(REQUEST_WAIT)
        with self.lock:
            mismatch = expected_track is not None and expected_track != self.track
            current_track = self.track
            if not mismatch:
                replay = len(self.events)
                self.watchers.append((mine, conn))
        try:
            if mismatch:
                conn.sendall((json.dumps({"kind": "track", "track": current_track}) + "\n").encode())
                return
            for index in range(replay):
                event = self.events[index]
                event = {**event, "replay": True} if event["kind"] == "track" else event
                conn.sendall((json.dumps(event) + "\n").encode())
            while True:
                try:
                    event = mine.get(timeout=1)
                except queue.Empty:
                    if select.select([conn], [], [], 0)[0] and not conn.recv(1, socket.MSG_PEEK):
                        return
                    continue
                if event is None:
                    return
                conn.sendall((json.dumps(event) + "\n").encode())
        except OSError:
            return
        finally:
            with self.lock:
                if (mine, conn) in self.watchers:
                    self.watchers.remove((mine, conn))

    # life
    def start(self, log):
        from . import assistant

        env = {k: v for k, v in os.environ.items() if k not in TERMINAL_VARS and k not in SESSION_VARS and k not in self.strip}
        env["MUSTER_RELAY"] = self.id
        if self.assistant_scope:
            env = assistant.environment(self.assistant_scope, self.id)
        if never_asks(self.kind, self.mode):
            env["FORGE_NEVER_ASK"] = "1"
        if self.kind == "codex":
            env["CODEX_CONFIG"], good = codex_config()
            if not good:
                with self.lock:
                    self.emit("notice", text="CODEX_CONFIG is not a JSON object, so Codex started without it.")
        if self.kind == "claude" and shutil.which("claude"):
            env["CLAUDE_CODE_EXECUTABLE"] = shutil.which("claude")
        try:
            self.proc = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, cwd=self.cwd,
                                         env=env, start_new_session=True, text=True, encoding="utf-8", errors="replace")
        except OSError as error:
            self.finish(f"the agent could not start ({error})")
            return False
        if self.ending:  # End can arrive while Popen is still creating the child.
            self.kill()
            self.finish("ended")
            return False
        threading.Thread(target=self.read_loop, daemon=True).start()
        threading.Thread(target=self.write_loop, daemon=True).start()
        with self.lock:
            self.refresh()
        return True

    def open_session(self):
        deadline = time.monotonic() + START_WAIT
        try:
            init = self.call_wait("initialize", {"protocolVersion": 1, "clientCapabilities": {
                "fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False,
                # without it claude-agent-acp takes AskUserQuestion away, and a question is only plain text (#898);
                # codex-acp answers Codex's question itself, with nothing (#909)
                **({"elicitation": {"form": {}}} if self.kind in FORMS else {})}}, deadline)
            if init is None:
                return
            if "error" in init:
                raise RuntimeError(f"the agent refused to start: {(init['error'] or {}).get('message')}")
            info = (init.get("result") or {}).get("agentInfo") or {}
            command = os.path.basename(self.argv[0])
            with self.lock:
                self.agent_info = info
                self.takes_images = ((((init.get("result") or {}).get("agentCapabilities") or {}).get("promptCapabilities") or {})
                                     .get("image") is True)
                if PINNED.get(command) and info.get("version") != PINNED[command]:
                    self.emit("notice", text=f"{command} is {info.get('version')}; forge was tested with {PINNED[command]}")
            params = {"cwd": self.cwd, "mcpServers": []}
            if self.load:
                reply = self.call_wait("session/load", {"sessionId": self.load, **params}, deadline)
                session = self.load
            else:
                reply = self.call_wait("session/new", params, deadline)
                session = ((reply or {}).get("result") or {}).get("sessionId")
            if reply is None:
                return
            if "error" in reply or not session:
                raise RuntimeError(f"the agent gave no session: {(reply.get('error') or {}).get('message')}")
            with self.lock:
                self.report_session = session
                if self.permission_mode is None:  # an update that the reader took first is newer than this answer
                    self.permission_mode = ((reply.get("result") or {}).get("modes") or {}).get("currentModeId")
            if self.kind in MODE:
                mode = self.call_wait("session/set_mode", {"sessionId": session, "modeId": MODE[self.kind]}, deadline)
                if mode and "error" in mode:
                    with self.lock:
                        self.emit("notice", text=f"the agent kept its own mode: {(mode['error'] or {}).get('message')}")
            if self.model and self.kind not in MODEL_BY_FLAG:
                why = None
                try:
                    answer = self.call_wait("session/set_config_option", {"sessionId": session, "configId": "model", "value": self.model},
                                            min(deadline, time.monotonic() + MODEL_WAIT))
                    if answer and "error" in answer:
                        why = (answer["error"] or {}).get("message") or "the agent refused it"
                except TimeoutError:
                    why = "the agent did not answer"
                if self.assistant_scope and not why:
                    options = ((answer or {}).get("result") or {}).get("configOptions") or []
                    if not any(option.get("id") == "model" and option.get("currentValue") == self.model for option in options):
                        why = "the agent did not confirm the exact model"
                if why and (not self.load or self.assistant_scope):  # the model the person picked, or nothing: the relay ends and its queued task never runs
                    raise RuntimeError(f"model {self.model} was not set: {why}")
                if why:  # a Restart: nobody picked a model now, and the session must stay reachable when its model is retired
                    with self.lock:
                        self.emit("notice", text=f"model {self.model} was not set: {why}")
        except TimeoutError:
            self.gone_why = f"the agent did not start within {START_WAIT:g} seconds"
            self.kill()
            return
        except RuntimeError as error:
            self.gone_why = str(error)
            self.kill()
            return
        with self.lock:
            self.session = session
            self.next_queued()
            self.refresh()


def adapter_argv(kind, model=None):
    if model and kind in MODEL_BY_FLAG:
        return [*ADAPTERS[kind], f"--model={model}"]
    return list(ADAPTERS[kind])


def serve_one(id, kind, cwd, argv, load=None, strip=(), model=None, bound_track=None, mode=None, assistant_scope=None):
    """Run one relay in the calling thread until it ends: 0 after `end`, 1 when the adapter died or never started."""
    lock = os.open(folder() / (id + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(lock)
        return 1
    path = sockets() / (id + ".sock")
    server = None
    try:
        path.unlink(missing_ok=True)  # the lock is held: no live process owns it
        server = Server(str(path), Handler)
        path.chmod(0o600)
        relay = server.relay = Relay(id, kind, str(cwd), argv, load, strip, model, bound_track, mode, assistant_scope)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        core.log_path("relay-" + id).parent.mkdir(parents=True, exist_ok=True)
        with open(core.log_path("relay-" + id), "ab") as log:
            if relay.start(log):
                relay.open_session()
                if assistant_scope:
                    while not relay.done.wait(1):
                        with relay.lock:
                            if relay.rested():
                                relay.end()
                                break
                    relay.done.wait()
                else:
                    relay.done.wait()
        relay.kill() if relay.proc else None
        with relay.lock:
            for watcher, conn in relay.watchers:
                try:
                    watcher.put_nowait(None)
                except queue.Full:
                    try:
                        conn.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
        return 0 if relay.ending else 1
    finally:
        if assistant_scope:  # first: a late message then knows it was not sent (NoSocket) and opens the chat again.
            path.unlink(missing_ok=True)  # For any other relay the socket's end is the sign that all of it ended.
        if server:
            server.shutdown()
            server.server_close()
        path.unlink(missing_ok=True)
        os.close(lock)


def run(args):
    if not ID.fullmatch(args.id):
        print("muster relay: a relay id is letters, digits, - and _ (at most 24)")
        return 1
    if scope := getattr(args, "assistant_scope", None):
        from . import assistant

        details = assistant.availability(scope)
        if not details["ok"]:
            print(details["why"])
            return 1
        _, _, cwd = assistant.paths(scope)
        if args.id != details["id"] or args.model != details["model"] or str(cwd) != args.cwd:
            print("The assistant configuration changed before the chat opened.")
            return 1
        return serve_one(args.id, "pi", cwd, assistant.launch_args(scope, args.model), args.load,
                         model=args.model, mode="auto", assistant_scope=scope)
    argv = adapter_argv(args.kind, args.model)
    if shutil.which(argv[0]) is None:
        old = registry(args.id)
        if old and track.alive(old.get("pid"), old.get("started")):  # a live relay owns the file
            print(f"muster relay: {args.id} runs already")
            return 1
        pin = PINNED.get(argv[0])
        why = f"{argv[0]}{' ' + pin if pin else ''} is not installed"
        core.save_json(folder() / (args.id + ".json"), {
            "id": args.id, "pid": os.getpid(), "started": track.start_time(os.getpid()), "kind": args.kind, "cwd": args.cwd,
            "session": None, "state": "gone", "why": why, "seq": 0, "turns": 0, "queued": 0, "agent_info": None,
            "at": time.time(), "agent_pgid": None, "model": args.model, "mode": args.mode,
            "track": args.track or worktree(args.cwd), "track_version": 1, "images": True})
        print(f"muster relay: {why}")
        return 1
    return serve_one(args.id, args.kind, args.cwd, argv, args.load, STRIP.get(args.kind, ()), model=args.model, bound_track=args.track,
                     mode=args.mode)


def redacted(value):
    if isinstance(value, str):
        return redact.secrets(value)
    if isinstance(value, list):
        return [redacted(v) for v in value]
    if isinstance(value, dict):
        return {k: redacted(v) for k, v in value.items()}
    return value


REQUEST_TOOL_KEYS = ("sessionUpdate", "toolCallId", "title", "kind", "status")
TOOL_KEYS = REQUEST_TOOL_KEYS + ("action", "operation", "detail", "job")


def slim(event, actions=None):
    """A tool call, also the one a request carries, keeps only what Home draws. Its output and input were 17 MB of a 20 MB chat, and redacting them took
    20 s on every connect, while the page drew the chat from nothing: sent messages looked dropped. The whole call is in
    the agent's own session file."""
    update = event.get("update")
    if isinstance(update, dict) and str(update.get("sessionUpdate")).startswith("tool_call"):
        content = update.get("content")
        lost = isinstance(content, list) and any(
            isinstance(item, dict) and isinstance(item.get("content"), dict)
            and item["content"].get("type") == "image" and item["content"].get("dropped") is True for item in content)
        fields = {key: update[key] for key in REQUEST_TOOL_KEYS if key in update}
        # pi sends the tool name first and its arguments in a later update.
        key = update.get("toolCallId")
        remember = actions is not None and isinstance(key, str) and key
        previous = actions.get(key) if remember and update["sessionUpdate"] == "tool_call_update" else None
        name = update.get("name") or previous
        derived = chat.tool_detail(name, update.get("rawInput"), update.get("title"), update.get("locations"))
        if previous and name == previous and not update.get("rawInput"):
            # A status alone cannot refine the operation inferred from the tool's arguments.
            derived.pop("operation", None)
        if remember:
            if "action" in derived:
                actions[key] = derived["action"]
            else:
                actions.pop(key, None)
        fields.update((key, value) for key, value in derived.items() if key in TOOL_KEYS)
        return {**event, "update": fields, **({"dropped": True} if lost else {})}
    tool = event.get("tool")
    if event.get("kind") == "request" and isinstance(tool, dict):
        return {**event, "tool": {key: tool[key] for key in REQUEST_TOOL_KEYS if key in tool}}
    return event


def watch_command(args):
    call({"op": "ping"})
    request = {"op": "watch", "id": args.id}
    if args.track is not None:
        request["expected_track"] = str(Path(args.track).resolve())
    actions = {}
    for event in watch(sockets() / "serve.sock", request):
        if event.get("ok") is False:
            print(event.get("why"))
            return 1
        print(json.dumps(redacted(slim(event, actions))), flush=True)
    return 0


def person_only(args):
    if core.agent_calling():
        print("refused: an agent cannot answer for the person")
        return 1
    return None


def move_caller(id):
    """An operator outside an agent can move any relay. An in-session Track step belongs to that relay's owner."""
    from .multiplexers import SHELLS, program

    inherited = os.environ.get("MUSTER_RELAY")
    if os.environ.get("MUSTER_PANE") or inherited and inherited != id:
        return False
    if not inherited:
        return True
    entry = registry(id) or {}
    owner = entry.get("hook_owner")
    if not isinstance(owner, dict) or type(owner.get("pid")) is not int or not owner.get("started"):
        return False
    current = os.getppid()
    for _ in range(5):
        if current == owner["pid"]:
            return track.start_time(current) == owner["started"]
        if current <= 1:
            break
        try:
            parent, command = core.run(["ps", "-o", "ppid=", "-o", "comm=", "-p", str(current)], timeout=2).split(maxsplit=1)
            if program(command) not in SHELLS | {"dash"}:
                break
            current = int(parent)
        except (OSError, ValueError, core.CommandError):
            break
    return False


def verb(args):
    """Every verb that sends one request to the server: print the answer's why on a refusal."""
    command = args.relay_command
    request = {"op": command}
    if command in ("retry-review", "send", "answer", "unqueue", "cancel", "force", "end", "restart", "offer"):
        if person_only(args):
            return 1
    if command == "start":
        request.update(kind=args.kind, cwd=str(Path(args.cwd).expanduser().resolve()), model=args.model, track_version=1)
        if args.mode in ("auto", "yolo"):  # ask is what a relay with no mode does, and an older server still starts it
            request["mode"] = args.mode
    else:
        request["id"] = args.id
    if command == "track":
        if not move_caller(args.id):
            print("The calling agent does not own this relay")
            return 1
        request["cwd"] = str(Path(args.cwd).expanduser().absolute())
    if command in ("retry-review", "send", "answer", "cancel", "force", "end", "unqueue", "restart", "offer") and args.track is not None:
        request["expected_track"] = str(Path(args.track).resolve())
    if command == "restart" and args.idle:
        request["idle"] = True
    if command == "send":
        request["text"] = clean(args.text)
        try:
            images = [path for path, _ in pictures.checked(args.image)]
        except pictures.Refused as refusal:
            print(refusal)
            return 1
        if images:
            request["images"] = images
        if not request["text"].strip() and not images:
            print("a message needs some text")
            return 1
    elif command == "retry-review":
        request.update(failure=args.failure)
    elif command == "answer":
        if getattr(args, "changes", None) is not None:
            try:
                request["changes"] = json.loads(args.changes)
            except ValueError:
                print("Invalid issue selection.")
                return 1
        request.update(request=args.request, **({"choice": args.choice} if args.choice is not None else {"allow": args.allow}))
    elif command in ("unqueue", "force"):
        request["q"] = args.q
    elif command == "offer":
        request.update(offer=args.offer, how=args.how, **({"link": args.link} if args.link else {}))
    answer = call(request, timeout=60 if command == "restart" and args.idle else 30)  # an idle restart waits for the end, then for the load
    if command == "send" and answer.get("ok") and not (registry(args.id) or {}).get("assistant_scope"):
        from . import track  # lazy: track imports relay lazily too

        track.relay_took(args.id)
    if command == "start" and (why := old_server(answer, args.model)):
        answer = start_again(request, args.model) if why is True else why
        if isinstance(answer, str):
            print(answer)
            return 1
    if not answer.get("ok"):
        print(answer.get("why"))
        return 1
    if command == "offer" and args.how == "taken":
        print(json.dumps(answer.get("start")))
    if command == "start":
        print(answer["id"])
    return 0


def list_command(args):
    entries = listing()
    for entry in entries:
        entry.pop("track_version", None)
        entry.pop("images", None)
        entry.pop("hook_owner", None)
        entry.pop("blank", None)
        entry.pop("rest_at", None)
        entry.pop("mode", None)
    print(json.dumps({"relays": redacted(entries)}))
    return 0


def main(args):
    command = args.relay_command
    if command == "run":
        return run(args)
    if command == "end-assistants":
        from . import serve

        return serve.end_assistants()
    if command == "route":
        try:
            payload = json.load(sys.stdin)
        except ValueError:
            return 1
        id = os.environ.get("MUSTER_RELAY")
        path = hook_track(id, payload, retry=True) if id and isinstance(payload, dict) else None
        if not path:
            return 1
        print(path)
        return 0
    return {"list": list_command, "watch": watch_command}.get(command, verb)(args)
