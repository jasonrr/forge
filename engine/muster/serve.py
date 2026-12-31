"""muster serve: the one process that starts relays and carries a client's request to one. Design:
docs/decisions/2026-12-14-acp-relay.md. It keeps no state between requests: every fact is in the registry files."""

import calendar
import fcntl
import hashlib
import json
import os
import secrets
import select
import shutil
import signal
import socket
import socketserver
import subprocess
import threading
import time

from . import assistant, chat, core, multiplexers, redact, relay, runs, track
from .relay import ADAPTERS, ID, PINNED

which = shutil.which
SETTLE_WAIT = 20  # seconds in all a start with a model waits to hear that the model was refused (under the client's 30); after that the chat says it
SOCKET_WAIT = 10  # seconds a new relay's socket may take to answer (the agent's own start is the relay's to time)
END_WAIT = 5  # seconds a relay may take to go after `end`
REMOVED_IDLE = 1800  # seconds a relay stays idle before end_removed ends it, as cleanup.IDLE
clock, sleep = time.time, time.sleep  # tests replace both
PACKAGES = {"claude-agent-acp": "@agentclientprotocol/claude-agent-acp", "codex-acp": "@agentclientprotocol/codex-acp",
            "pi-acp": "pi-acp"}
children = []  # every Popen launch made: polled at each request, so an ended relay leaves no zombie
children_lock = threading.Lock()  # handler threads poll and launch appends
current = None  # the running server, for a test to stop


def spawn(argv, name):
    """Start a process detached from this one, its output in the log <name>."""
    path = core.log_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab") as log:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)


def no(why):
    return {"ok": False, "why": why}


def sock(id):
    return relay.sockets() / (id + ".sock")


def log_tail(id):
    try:
        lines = core.log_path("relay-" + id).read_text(errors="replace").splitlines()
    except OSError:
        return ""
    return "; " + " | ".join(lines[-5:]) if lines else ""


def wait_socket(id, proc, began, settle=False):
    """None when the relay's socket answers and the relay has written its registry file since began (a Restart leaves the
    old relay's file there); else why not (and the spawned process group is ended on a timeout). settle: a start with a
    model also waits, up to SETTLE_WAIT, until the relay has left "starting", and gives the relay's own why when it
    ended there (a refused model), so the person is told at the tap and no task is sent."""
    first = clock()
    end, up = first + SOCKET_WAIT, False
    while True:
        entry = relay.registry(id) or {}
        if entry.get("at", 0) < began:
            entry = {}
        if settle and entry.get("state") == "gone" and entry.get("why"):
            return entry["why"]
        if up and (entry.get("state") != "starting" or clock() >= end):
            return None
        if proc.poll() is not None:
            return f"the relay ended at once (exit {proc.returncode})" + log_tail(id)
        try:
            if not up and relay.ask(sock(id), {"op": "status"}, 1).get("ok") and entry and entry.get("state") != "gone":
                if not settle:
                    return None
                end, up = first + SETTLE_WAIT, True
                continue
        except core.CommandError:
            pass
        if not up and clock() >= end:  # a relay whose socket answered is never ended here
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            return f"the relay did not answer within {SOCKET_WAIT:g} seconds" + log_tail(id)
        sleep(0.05)


def reap():
    with children_lock:
        children[:] = [p for p in children if p.poll() is None]


def launch(id, kind, cwd, load=None, model=None, settle=False, bound_track=None, mode=None, assistant_scope=None):
    argv = [*core.muster_cmd(), "relay", "run", "--id", id, "--kind", kind, "--cwd", cwd]
    if bound_track:
        argv += ["--track", bound_track]
    if load:
        argv += ["--load", load]
    if model:
        argv += ["--model", model]
    if mode:
        argv += ["--mode", mode]
    if assistant_scope:
        argv += ["--assistant-scope", assistant_scope]
    began = clock()
    proc = spawn(argv, "relay-" + id)
    with children_lock:
        children.append(proc)
    why = wait_socket(id, proc, began, settle)
    return no(why) if why else {"ok": True, "id": id}


def check_folder(kind, cwd):
    """A reason this kind cannot run in this folder, or None."""
    if kind not in ADAPTERS:
        return f"unknown kind {kind!r}"
    command = ADAPTERS[kind][0]
    if which(command) is None:
        pin = PINNED.get(command)
        return f"{command} is not installed" + (f": npm i -g {PACKAGES.get(command, command)}@{pin}" if pin else "")
    if not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd):
        return "the folder must be an absolute path of a folder that exists"
    return None


def folder_lock(cwd):
    return locked("relay-folder-" + hashlib.sha1(cwd.encode()).hexdigest()[:16],
                  "a relay is being started or moved into this folder")


def folder_busy(cwd, own=None):
    for entry in relay.listing():
        if entry.get("state") == "gone" or entry.get("id") == own:
            continue
        if not entry.get("track"):
            return f"relay {entry['id']} has an unknown track. End it and start a relay in the intended checkout"
        if entry["track"] == cwd:
            return f"a relay already runs in this folder: {entry['id']}"
    return None


def move(id, cwd):
    top = relay.worktree(cwd)
    if not top:
        return no("the track folder must exist inside a git work tree")
    lock, refused = folder_lock(top)
    if refused:
        return refused
    try:
        why = folder_busy(top, id)
        return no(why) if why else relay.ask(sock(id), {"op": "track", "track": top})
    finally:
        os.close(lock)


def locked(name, busy):
    """Hold the lock file core.lock_path(name) without waiting; the refusal in words when someone else holds it."""
    lock = os.open(core.lock_path(name), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(lock)
        return None, no(busy)
    return lock, None


START_KEYS = {"op", "kind", "cwd", "model", "mode", "track_version"}


def start(request):
    if set(request) - START_KEYS or request.get("track_version", 1) != 1:  # a newer client: what this code does not know it would drop without a word
        return no(relay.OLD_SERVER_SAYS)
    kind, cwd = request.get("kind"), request.get("cwd")
    mode = request.get("mode")
    if mode not in (None, "ask", "auto", "yolo"):
        return no("the mode must be ask, auto or yolo")
    why = check_folder(kind, cwd)
    if why:
        return no(why)
    top = relay.worktree(cwd)
    if not top:
        return no("the folder is not inside a git work tree")
    lock, refused = folder_lock(top)
    if refused:
        return refused
    try:  # held across the check and the launch: a double tap never puts two agents in one worktree
        why = folder_busy(top)
        if why:
            return no(why)
        answer = launch(secrets.token_hex(4), kind, cwd, model=request.get("model"), settle=bool(request.get("model")), bound_track=top,
                        mode=mode)
        return {**answer, "model": request.get("model")} if answer.get("ok") else answer  # the client checks that its model got here
    finally:
        os.close(lock)


def open_assistant(scope, ended=None):
    """ended: the pid of a relay that just refused because it is ending. Its registry file can still say idle."""
    details = assistant.availability(scope)
    if not details["ok"]:
        return details
    id = details["id"]
    lock_path = core.lock_path(id)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        details = assistant.availability(scope)
        if not details["ok"]:
            return details
        _, _, cwd = assistant.paths(scope)
        cwd.parent.mkdir(mode=0o700, exist_ok=True)
        if not assistant.private(cwd.parent):
            return no("The assistant needs a private conversation folder.")
        cwd.mkdir(mode=0o700, exist_ok=True)
        if not assistant.private(cwd) or relay.worktree(str(cwd)):
            return no("The assistant needs a private conversation folder outside Git worktrees.")
        session_dir = cwd / "sessions"
        session_dir.mkdir(mode=0o700, exist_ok=True)
        if not assistant.private(session_dir):
            return no("The assistant needs a private session folder.")
        entry = relay.registry(id) or {}
        if entry and entry.get("assistant_scope") != scope:
            return no("The relay id belongs to another conversation.")
        running = entry and track.alive(entry.get("pid"), entry.get("started"))
        if running:
            if entry.get("state") == "gone" or entry.get("pid") == ended:
                if why := wait_relay_lock(id):
                    return no(why)
                entry = relay.registry(id) or entry  # the session the relay saved as it ended
            else:
                if entry.get("model") == details["model"]:
                    return assistant_ready(id)
                if why := end_idle(entry):
                    return no(f"The assistant model changed. It could not reopen the chat: {why}.")
                entry = relay.registry(id) or entry
        if ours(entry.get("agent_pgid"), entry.get("at")) and not running:
            try:
                os.killpg(entry["agent_pgid"], signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        session = None if entry.get("blank") else entry.get("session")
        result = launch(id, "pi", str(cwd), session, model=details["model"], settle=True, mode="auto", assistant_scope=scope)
        return assistant_ready(id) if result["ok"] else result
    except OSError as error:
        return no(f"The assistant could not open this chat: {error}")
    finally:
        os.close(lock)


def end_assistants():
    """muster relay end-assistants: end each idle Forge Assistant relay and keep its registry file, so its next message
    opens the same chat with the installed code. One line for each; 1 when one failed. The lock is open_assistant's, so
    a message that comes meanwhile waits and then opens the chat again."""
    failed = False
    for file in sorted(relay.folder().glob("assistant-*.json")):
        id, lock = file.stem, None
        try:
            path = core.lock_path(id)
            path.parent.mkdir(parents=True, exist_ok=True)
            lock = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                why = relay.NOT_IDLE  # it is being opened
            else:
                entry = relay.registry(id) or {}
                if (not entry.get("assistant_scope") or entry.get("state") == "gone"
                        or not track.alive(entry.get("pid"), entry.get("started"))):
                    continue
                why = end_idle(entry)
                if why and why != relay.NOT_IDLE and wait_relay_lock(id) is None:
                    why = None  # its own idle end came first
        except (OSError, core.CommandError) as error:
            why = str(error)
        finally:
            if lock is not None:
                os.close(lock)
        if why is None:
            print(f"restarted: relay {id} (Forge Assistant; its next message opens the chat again)")
        elif why == relay.NOT_IDLE:
            print(f"skipped: relay {id} (Forge Assistant; not idle, run again when it is idle)")
        else:
            print(f"failed: relay {id} (Forge Assistant; {why})")
            failed = True
    return 1 if failed else 0


def assistant_ready(id):
    entry = relay.registry(id) or {}
    if entry.get("state") in ("idle", "working", "blocked") or entry.get("why") == "ended":  # assistant_send opens an ended one again
        return {"ok": True, "id": id}
    return no(entry.get("why") or "The assistant is still starting.")


def ours(pgid, at):
    """Whether the process group can still be the relay's own adapter: its leader runs and started no later than the
    registry file's last write (after a reboot the number may belong to another group)."""
    if not isinstance(pgid, int) or pgid <= 1 or not isinstance(at, (int, float)):
        return False
    try:
        os.kill(pgid, 0)
        began = calendar.timegm(time.strptime(track.start_time(pgid), "%a %b %d %H:%M:%S %Y"))  # UTC: start_time sets TZ=UTC0
    except (OSError, TypeError, ValueError):
        return False
    return began <= at + 1


def end_idle(entry, expected_track=None):
    """End a running relay that is idle and keep its registry file, for restart. None, or why it still runs. The
    recorded state is read first: a relay with code from before the idle check ends whatever it is doing."""
    id = entry["id"]
    if entry.get("state") != "idle" or entry.get("queued"):  # the only guard for a relay with older code
        return relay.NOT_IDLE
    if "blank" not in entry and not entry.get("turns"):  # a relay with older code: it may have no chat to load
        return "it may have no chat to load: send it a message first, or end it and start a new one"
    request = {"op": "end", "idle": True}
    if expected_track is not None:
        request["expected_track"] = expected_track
    try:
        answer = relay.ask(sock(id), request)
    except core.CommandError as error:
        return str(error)
    if not answer.get("ok"):
        return answer.get("why") or "the relay refused to end"
    return wait_relay_lock(id)


def background(entry):
    """What an idle relay's agent still does after its turn, or None. The relay is told of no background work, so this
    reads the agent's processes and its own session files (chat.working). A process that is not known to be at rest
    counts as work, an MCP server too: its name does not say what it does."""
    if entry.get("blank"):
        return None  # no message yet: nothing was asked of it
    root, kind = entry.get("agent_pgid"), entry["kind"]
    try:
        table = multiplexers.processes()
        started = track.start_time(root) if root in table else None
        if not started:
            return "its agent's process was not found"
        since = calendar.timegm(time.strptime(started, "%a %b %d %H:%M:%S %Y"))  # UTC, as in ours()
    except (core.CommandError, OSError, ValueError) as error:
        return f"its processes cannot be read ({error})"
    adapter = not multiplexers.runs(table[root][1].split(), kind)  # omp is its own adapter
    busy = [(depth, pid, command) for pid, depth, command in multiplexers.under(root, table)
            if not (adapter and depth == 1 and multiplexers.runs(command.split(), kind))
            and not multiplexers.codex_idle_child(pid, table) and not multiplexers.claude_watcher(pid, table)]
    if busy:  # the deepest one names the work: the ones above it are shells
        return " ".join(redact.display(max(busy)[2]).split())[:80]
    return chat.working(kind, entry.get("session"), since, entry.get("rest_at") or entry["at"])  # at: older code, and any later save moves it


def end_removed(now=None):
    """End each idle relay whose work is over: its folders are gone, and the run of its worktree is archived and removed.
    Whoever removed it (Home, a skill, a person) only ran git, and Home then has no row to end the agent from. The
    registry file is kept, so the session id is not lost. One bad relay record never stops the
    next relay. A run record that cannot be read keeps them all: it can be the run that goes on."""
    now = clock() if now is None else now
    owners = None
    for entry in relay.listing():
        try:
            path = entry.get("track")
            if (entry.get("state") != "idle" or not path or os.path.lexists(path) or os.path.lexists(entry["cwd"])
                    or now - entry["at"] < REMOVED_IDLE):
                continue
            if owners is None:
                owners = [json.loads(file.read_text()) for file in runs.runs_dir().glob("*/run.json")]
            if not work_over(entry, path, owners):
                continue
            why = end_idle(entry, path)
            core.log("runs", f"relay {entry['id']}: " + (f"not ended, {why}" if why else "ended, its worktree is removed"))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:  # an unreadable run may be this relay's: keep it
            core.log("runs", f"relay {entry.get('id')}: kept, a record could not be read: {error}")


def work_over(entry, path, owners):
    """Every run of the relay's worktree is archived, and one that was archived after the relay started is removed. An
    older one is of an earlier worktree at the same path: a relay with no run of its own is a person's, and stays."""
    began = calendar.timegm(time.strptime(entry["started"], "%a %b %d %H:%M:%S %Y"))  # UTC, as in ours()
    mine = [run for run in owners if track.is_ours(run) and os.path.realpath(run["worktree"]) == os.path.realpath(path)]
    if not all((run.get("retired") or {}).get("archived") for run in mine):
        return False
    return any(run["retired"]["at"] >= began and track.worktree_presence(run) == "removed" and not track.moved(run) for run in mine)


def wait_relay_lock(id):
    stop = clock() + END_WAIT + 5  # the relay kills a deaf agent only after 5 s, then ends
    lock = os.open(relay.folder() / (id + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        while True:  # the relay's own lock is the last thing it lets go, after its socket: a new one that finds it held ends at once
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return None
            except OSError:
                if clock() >= stop:
                    return "the relay did not end"
            sleep(0.05)
    finally:
        os.close(lock)


def restart(entry, expected_track=None, idle=False):
    lock = os.open(core.lock_path("relay-restart-" + entry["id"]), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return no("a restart of this relay is already running")
        entry = relay.registry(entry["id"]) or entry
        running = track.alive(entry.get("pid"), entry.get("started"))
        if running and not idle:
            return no("still running: end it first")
        why = check_folder(entry.get("kind"), entry.get("cwd"))
        if why:
            return no(why)
        top = relay.binding(entry)
        if expected_track is not None and top != expected_track:
            return no(relay.TRACK_CHANGED)
        if not top or not os.path.isdir(top):
            return no("the relay's bound track folder is unavailable")
        folder, refused = folder_lock(top)
        if refused:
            return refused
        hold = None
        try:
            why = folder_busy(top, entry["id"])
            if why:
                return no(why)
            if running:  # last: every refusal above leaves the relay running
                core.lock_path("serve-restart").parent.mkdir(parents=True, exist_ok=True)
                hold = os.open(core.lock_path("serve-restart"), os.O_CREAT | os.O_RDWR, 0o600)
                fcntl.flock(hold, fcntl.LOCK_SH)  # restart_server waits: no server stop between the end and the start again
                # here and not in the relay: one that started before this code would not look
                if entry.get("state") == "idle" and (work := background(entry)):
                    return no(f"{relay.BACKGROUND}{work}")
                why = end_idle(entry, expected_track)
                if why:
                    return no(why)
                entry = relay.registry(entry["id"]) or entry  # the session the relay saved as it ended
            if ours(entry.get("agent_pgid"), entry.get("at")):
                try:
                    os.killpg(entry["agent_pgid"], signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
            session = None if entry.get("blank") else entry.get("session")  # no message yet: the session holds no chat to load
            return launch(entry["id"], entry["kind"], entry["cwd"], session, model=entry.get("model"), settle=running, bound_track=top,
                          mode=entry.get("mode"))
        finally:
            if hold is not None:
                os.close(hold)
            os.close(folder)
    finally:
        os.close(lock)


def end(entry, expected_track=None):
    id = entry["id"]
    request = {"op": "end"}
    if expected_track is not None:
        if relay.binding(entry) != expected_track:
            return no(relay.TRACK_CHANGED)
        request["expected_track"] = expected_track
    try:
        answer = relay.ask(sock(id), request)
    except core.CommandError as error:
        if track.alive(entry.get("pid"), entry.get("started")):
            return no(str(error))
        answer = {"ok": True}
    if not answer.get("ok"):
        return answer
    stop = clock() + END_WAIT
    while clock() < stop and track.alive(entry.get("pid"), entry.get("started")) and sock(id).exists():
        reap()  # a relay that is our child stays a zombie, and so alive, until it is polled
        sleep(0.05)
    if not sock(id).exists() or not track.alive(entry.get("pid"), entry.get("started")):  # the file is written before the socket goes
        relay.forget(id)
    return {"ok": True}


def assistant_send(entry, request):
    """Send to an assistant. One that ends at this moment did not take the message, so it is opened again and asked once more."""
    path = sock(entry["id"])
    try:
        answer = relay.ask(path, request)
    except relay.NoSocket:
        answer = no(relay.ENDED)
    if answer.get("why") not in (relay.ENDING, relay.ENDED):
        return answer
    opened = open_assistant(entry["assistant_scope"], ended=entry.get("pid"))
    return relay.ask(path, request) if opened["ok"] else opened


def pipe(client, id, request):
    """watch: the relay's lines to the client until either side closes."""
    up = socket.socket(socket.AF_UNIX)
    try:
        up.settimeout(relay.REQUEST_WAIT)
        client.settimeout(relay.REQUEST_WAIT)
        up.connect(str(sock(id)))
        up.sendall((json.dumps(request) + "\n").encode())
        while True:
            ready = select.select([up, client], [], [], 1)[0]
            if up in ready:
                data = up.recv(65536)
                if not data:
                    return
                client.sendall(data)
            if client in ready and not client.recv(1, socket.MSG_PEEK):
                return
    except OSError:
        return
    finally:
        up.close()


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        reap()
        try:
            self.connection.settimeout(relay.REQUEST_WAIT)
            request = json.loads(self.rfile.readline(1 << 20))
            if not isinstance(request, dict):
                raise ValueError
        except (OSError, ValueError):
            return self.reply(no("not a request line"))
        op, id = request.get("op"), request.pop("id", None)
        if op == "ping":
            return self.reply({"ok": True})
        if op == "start":
            return self.reply(start(request))
        if op == "assistant_open":
            return self.reply(open_assistant(request.get("scope")))
        if op == "assistant_reviews":
            from . import assistant_reviews

            assistant_reviews.request()
            return self.reply({"ok": True})
        if not isinstance(id, str) or not ID.fullmatch(id) or (entry := relay.registry(id)) is None:
            return self.reply(no("no such relay"))
        if op in ("answer", "retry-review", "offer") and entry.get("assistant_scope"):
            try:
                pgid = os.getpgid(relay.peer_pid(self.connection))
            except OSError:
                return self.reply(no("cannot identify the person answering"))
            for file in relay.folder().glob("assistant-*.json"):
                other = relay.registry(file.stem) or {}
                if (other.get("assistant_scope") and other.get("agent_pgid") == pgid
                        and track.alive(other.get("pid"), other.get("started"))):
                    return self.reply(no("an agent cannot answer for the person"))
        if scope := entry.get("assistant_scope"):
            if op not in ("watch", "status", "send", "cancel", "unqueue", "offer", "answer", "retry-review"):
                return self.reply(no("This action is unavailable in Forge Assistant."))
            if op == "send" and (entry.get("state") == "gone" or not track.alive(entry.get("pid"), entry.get("started"))):
                opened = open_assistant(scope)
                if not opened["ok"]:
                    return self.reply(opened)
        if op in ("track", "send", "answer", "cancel", "force") and entry.get("track_version") != 1 and entry.get("state") != "gone":
            return self.reply(no("Restart this relay to enable explicit track ownership"))
        if op == "watch":
            return pipe(self.connection, id, request)
        if op == "restart":
            return self.reply(restart(entry, request.get("expected_track"), bool(request.get("idle"))))
        if op == "end":
            return self.reply(end(entry, request.get("expected_track")))
        try:
            if scope and op == "send":
                return self.reply(assistant_send(entry, request))
            self.reply(move(id, request.get("cwd")) if op == "track" else relay.ask(sock(id), request))
        except core.CommandError as error:
            self.reply(no(str(error)))

    def reply(self, answer):
        try:
            self.wfile.write((json.dumps(answer) + "\n").encode())
            self.wfile.flush()
        except OSError:
            pass


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def serve(args=None):
    """Serve until stopped; 0 at once when another server holds the lock. Sets no signal handler: SIG_IGN for SIGCHLD
    would be inherited by every agent and break their exit codes."""
    global current
    if getattr(args, "restart", False):
        return relay.restart_server()
    core.lock_path("serve").parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(core.lock_path("serve"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(lock)
        return 0
    path = relay.sockets() / "serve.sock"
    try:
        path.unlink(missing_ok=True)  # the lock is held: a killed server left it
        current = Server(str(path), Handler)
        path.chmod(0o600)
        current.serve_forever()
    finally:
        if current:
            current.server_close()
            current = None
        path.unlink(missing_ok=True)
        os.close(lock)
    return 0
