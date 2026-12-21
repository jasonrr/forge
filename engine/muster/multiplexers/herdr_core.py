"""herdr-core: muster's runs in the Herdr desktop app's terminal core (`hc`): a git checkout, an hc terminal named
after the agent and made with it as its program (nothing typed), the first prompt by the agent's inbox (Codex:
`hc send --wait`).

Every shape here was checked live on 2026-11-19 (docs/plans/2026-11-19-herdr-core-host.md, "Live check"). The
workspace is the checkout path and a pane is the hc terminal's name (the agent name): names are unique among live
terminals, so a live name is the identity and a taken name is the crash-recovery check. Every terminal muster
starts is labelled muster.path=<workspace>. A window shows a terminal only when it is labelled herdr.space=<id>;
with no window muster opens one in the background, and when none comes up the run proceeds hidden.
"""

import hashlib
import json
import secrets
import shlex
import time

from .. import config, core, redact
from . import (
    QUIET,
    READY,
    SHELLS,
    Blocked,
    NotReady,
    clean_env,
    codex_idle_child,
    git_worktrees,
    helper,
    herdr,
    process_identity,
    processes,
    program,
    runs,
    under,
)

NAME = "herdr-core"
LABEL = "muster.path"
STATES = ("idle", "working", "blocked", "done")  # hc status.state values muster knows; any other is hc-<state>
APPS = {"claude-code": "claude"}  # hc status.app -> muster's agent kind; codex, pi and omp report their own names
START_WAIT = 120   # s Claude may take to be ready (herdr's start --timeout 120000)
WINDOW_WAIT = 30   # s a window muster opened may take to answer `herdr-app status`
SEND_WAIT = "10"   # s `hc send --wait` waits on the turn before it checks in; `started: true` is proof either way
clock, sleep = time.time, time.sleep  # tests replace both

# The app's own wrapper for `herdr-app do space.new --argv` (live 2026-12-20): zsh runs the program, then becomes a login
# shell when it exits, so the terminal stays live with a shell, as the typed line's shell did. Its pid is the terminal's;
# the program is its depth-1 child and hc's foreground while it runs.
ZSH = "/bin/zsh"
AFTER = '"$@"; exec "$0" -li'


def start_line(argv, env, clean=False):
    """The argv `hc run` starts: the agent under the app's wrapper with env's pairs (`env K=V …`, as typed before), or
    when clean `env -i` with clean_env's names, which the wrapper's own login shell expands as the typed line's shell
    did, then env's pairs. Nothing is typed. The pairs are in this argv, so an error must never quote it."""
    if clean:
        return [ZSH, "-lic", f"{clean_env(())} {AFTER}", ZSH, *env, *argv]
    return [ZSH, "-lic", AFTER, ZSH, *(["env", *env] if env else []), *argv]


def starting(argv):
    """The wrapper zsh before it has started the program (it reads its rc files): a start in progress."""
    return any(a.endswith(AFTER) for a in argv)


def own_shell(t):
    """The terminal's foreground is a shell whose pid is the terminal's own: no program runs in it."""
    fg = (t or {}).get("foreground") or {}
    argv = fg.get("argv") or []
    return bool(argv) and program(argv[0]) in SHELLS and fg.get("pid") == (t or {}).get("pid")

# The app's own worktree layout is herdr's: <worktrees setting>/<repo>/<branch with / as ->.
worktree_path = herdr.worktree_path


def worktrees(clone):
    """Every git worktree of the clone. A checkout's workspace is its path: hc needs nothing opened."""
    return [{**wt, "open_workspace_id": wt["path"]} for wt in git_worktrees(clone)]


def create_worktree(clone, branch, base, path, label):
    """git's checkout, as the app's own worktree menu makes it (the launcher fetched origin/<base> first,
    launcher.py:226). An existing branch is checked out as it is. label: unused (open_tab names the space)."""
    try:
        core.run(["git", "-C", str(clone), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"])
    except core.CommandError:
        core.run(["git", "-C", str(clone), "worktree", "add", "--no-track", "-b", branch, path, f"origin/{base}"])
    else:
        core.run(["git", "-C", str(clone), "worktree", "add", path, branch])
    return {"workspace": path, "path": path}


def open_worktree(clone, path, label):
    return path


def hc(*args):
    return json.loads(core.run(["hc", *args, "--json"]))


def send(pane_id, text, *opts):
    """`hc send` with the positionals after `--`, so a text starting with '-' is never read as a flag."""
    return json.loads(core.run(["hc", "send", *opts, "--json", "--", pane_id, text]))


def kind(error):
    """hc's error kind from a CommandError (hc prints {"error": {"kind": …}} on stderr; core.run keeps stderr)."""
    text = str(error)
    try:
        return json.loads(text[text.rindex('{"error"'):])["error"]["kind"]
    except (ValueError, KeyError, TypeError):
        return None


def known(target):
    """hc's terminal for a name or address, live or finished (hc answers a live one first), or None."""
    try:
        return hc("get", target)
    except core.CommandError as error:
        if kind(error) == "not_found":
            return None
        raise


def get(target):
    """hc's live terminal for a name or address, or None when there is none (unknown, or finished)."""
    t = known(target)
    return t if t and t.get("state") == "live" else None



def track_address(pane):
    """The native binding of the live foreground owner, when both labels agree."""
    from .. import track

    terminal = get(pane)
    if not terminal:
        return None
    keys = labels(terminal)
    path, raw = keys.get("forge.track"), keys.get("forge.track-owner")
    pid = (terminal.get("foreground") or {}).get("pid")
    if not isinstance(path, str) or not path or type(pid) is not int or pid <= 1 or not isinstance(raw, str):
        return None
    try:
        proof = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(proof, dict) or proof.get("path") != path or proof.get("pid") != pid:
        return None
    started = track.start_time(pid)
    return path if started and started == proof.get("started") else None


def up():
    """True when a Herdr window answers `herdr-app status` (exit 0 and JSON with no error)."""
    try:
        return "error" not in json.loads(core.run(["herdr-app", "status"]))
    except (core.CommandError, OSError, ValueError):
        return False


def window():
    """True when a Herdr window answers; with none, open one in the background and wait up to WINDOW_WAIT."""
    if up():
        return True
    try:
        core.run(["open", "-g", "-a", "Herdr"])
    except (core.CommandError, OSError):
        return False
    deadline = clock() + WINDOW_WAIT
    while clock() < deadline:
        sleep(1)
        if up():
            return True
    return False


def space(path):
    """The window's space for a folder: the one already there, else a new one named after it. None when no window
    comes up or the window fails: visibility never fails a launch; the run proceeds hidden and the log says so."""
    try:
        if window():
            for s in json.loads(core.run(["herdr-app", "ls"]))["spaces"]:
                if s.get("folder") == path and not s.get("machine"):
                    return s["id"]
            return json.loads(core.run(["herdr-app", "do", "space.new", "--folder", path]))["space"]
    except (core.CommandError, OSError, ValueError, KeyError) as error:
        core.log("multiplexers", f"herdr-core: the Herdr window failed for {path}: {error}")
        return None
    core.log("multiplexers", f"herdr-core: no Herdr window came up; {path} runs hidden (hc ls --label {LABEL}={path})")
    return None


def app(t):
    """The agent kind a terminal runs, from hc's status; None for a shell or a plain program."""
    name = (t.get("status") or {}).get("app")
    return APPS.get(name, name) if name else None


def labels(t):
    return t.get("labels") or {}


def pane(pane_id):
    t = get(pane_id)
    return {"pane_id": pane_id, "workspace_id": labels(t).get(LABEL)} if t else None


def terminals(path):
    """hc's live terminals in a checkout: muster's (labelled) and any other started inside it (the space's own
    shell, a person's)."""
    mine = {t["address"] for t in hc("ls", "--label", f"{LABEL}={path}")["terminals"]}
    return [t for t in hc("ls")["terminals"]
            if t["address"] in mine or t.get("cwd") == path or (t.get("cwd") or "").startswith(path + "/")]


def panes(workspace):
    found = []
    for row in terminals(workspace):
        t = get(row["address"])
        if t:
            found.append({"pane_id": t.get("name") or t["address"], "workspace_id": workspace,
                          "terminal_id": t["address"], "agent": app(t) if shape(t) else None})
    return found


def mine(found, workspace, title):
    """Raise when found, the live terminal named title, belongs to another workspace. None, or one of this workspace,
    passes."""
    if found and labels(found).get(LABEL) != workspace:
        raise core.CommandError(f"herdr-core: a live terminal named {title} belongs to "
                                f"{labels(found).get(LABEL) or 'something muster did not start'}")


def into_space(title, where):
    """Label a terminal into its space. Like space(): visibility never fails a launch, so a failure is logged."""
    try:
        hc("label", title, f"herdr.space={where}")
    except (core.CommandError, OSError) as error:
        core.log("multiplexers", f"herdr-core: hc label herdr.space={where} failed for {title}: {error}")


def create(workspace, path, title, argv=()):
    """The terminal named title in the checkout, in the checkout's space: argv as its program (start_line), else a login
    shell. A live terminal of that name in this workspace (a crash after create) is kept, and labelled into a space if
    it has none yet. One of another workspace raises."""
    found = get(title)
    mine(found, workspace, title)
    where = labels(found or {}).get("herdr.space") or space(path)
    if found:
        if where and labels(found).get("herdr.space") != where:
            into_space(title, where)
        return title
    try:
        core.run(["hc", "run", "--bg", "--no-parent", "--outlive-parent", "--keep", "--name", title, "--cwd", path,
                  "--label", f"{LABEL}={workspace}", "--json", *(["--", *argv] if argv else [])])
    except core.CommandError as error:  # hc's stderr may echo the argv, and the argv holds the env pairs
        first = (str(error).splitlines() or [""])[0]
        raise core.CommandError(f"herdr-core: hc run failed for {title}: {first} ({kind(error) or 'no error kind'})") from None
    if where:
        into_space(title, where)  # the shape checked live, the same call as the reuse path
    return title


def open_tab(workspace, path, label, env, title):
    """The agent's terminal name. No terminal is made here: start_agent makes it with the agent as its program, so no line
    is typed. One of that name in another workspace raises now; one of this workspace (a crash after hc run) is labelled
    into a space if it has none yet. env, label: unused."""
    found = get(title)
    mine(found, workspace, title)
    return create(workspace, path, title) if found else title


def close_tab(pane):
    """No "is it live" check first: a terminal whose agent exited is finished, not gone, and must still be removed;
    end_step already counts one hc no longer knows as removed."""
    core.run(["sh", "-c", end_step(pane)])


def shape(t):
    """herdr's shape of the agent in an already fetched terminal; None when there is none: no terminal, a shell with
    no agent (a core restart leaves a kept terminal so), or a status left over after the agent exited (the
    foreground is then the shell, not the agent). state_change_seq is hc's status_ms, which every status change
    moves and which holds still while idle (live check); hc has no completion seq."""
    fg = (t or {}).get("foreground") or {}
    kind_ = app(t) if t else None
    startup_dialog = bool(t and not (t.get("status") or {}).get("state"))
    if startup_dialog and not kind_:
        kind_ = next((k for k in config.KINDS if runs(fg.get("argv") or [], k)), None)
    if t is None or kind_ is None or not runs(fg.get("argv") or [], kind_):
        return None
    status = ({"state": "blocked", "msg": "a session is waiting at a start-up dialog: look at its tab"}
              if startup_dialog else t["status"])
    state = status.get("state")
    return {"agent": kind_, "name": t.get("name"), "cwd": t.get("cwd"),
            "foreground_cwd": (t.get("foreground") or {}).get("cwd"),
            "agent_status": state if state in STATES else f"hc-{state}", "state_change_seq": t.get("status_ms"),
            "startup_dialog": startup_dialog, "completion_seq": None, "pane_id": t.get("name") or t["address"], "workspace_id": labels(t).get(LABEL),
            "reason": ": ".join(str(status[k]) for k in ("kind", "msg") if status.get(k)) or None}


def session(rec, *, recheck=False):
    from .. import launcher

    terminal = get(rec["pane"])
    if terminal is None:
        return False, None
    foreground = terminal.get("foreground") or {}
    argv = foreground.get("argv") or []
    if not argv or starting(argv):
        return None, None  # no foreground yet, or the wrapper still reads its rc files: a start in progress, unknown
    if own_shell(terminal):
        return False, None
    current = shape(terminal) if terminal.get("status") else None
    owned = bool(current and rec.get("name") and rec.get("path") and launcher.is_ours(current, rec))
    proof = process_identity(NAME, terminal["address"], foreground.get("pid")) if owned or recheck else None
    return (True if owned else None), proof


def press(pane_id, key):
    """Press one named key (y, n) in a terminal: `hc keys`. Unlike send it pastes nothing and presses no Enter."""
    core.run(["hc", "keys", pane_id, key, "--json"], timeout=10)


def interrupt(pane_id):
    """Press the stop key (`hc interrupt`) and return when hc saw the turn stop. The status is read once more just
    before the key: a dialog can open after the caller's check, and Esc in a dialog denies it."""
    if agent(pane_id) is None:
        raise core.CommandError(f"herdr-core: no agent in {pane_id}; nothing pressed")
    if agent(pane_id).get("agent_status") != "working":
        raise Blocked(f"herdr-core: {pane_id} is not working; nothing pressed")
    out = json.loads(core.run(["hc", "interrupt", pane_id, "--json", "--timeout", "10"], timeout=30))
    if out.get("outcome") != "stopped":
        raise core.CommandError(f"herdr-core: the stop key did not stop {pane_id}: {out.get('outcome')}")


def screen(pane_id):
    """What a terminal shows now, with no history above it, as text (pipeline.lost reads it)."""
    return core.run(["hc", "read", pane_id], timeout=10)


def width(pane_id):
    """The terminal's columns (`cols` of `hc get`), or None when there is no such live terminal."""
    return (get(pane_id) or {}).get("cols")


def agent(target):
    """The agent in a pane or under a name (the same thing here), in herdr's shape; None when there is none."""
    return shape(get(target))


def start_agent(name, kind_, pane_id, argv, env, clean=False, *, workspace, path):
    """Make the terminal pane_id with the agent as its own program (start_line, one `hc run`): nothing is typed. Then
    wait until hc shows the agent ready or at a dialog (herdr's start contract). With no live terminal of that name, a
    finished one of this workspace is removed first (hc names are unique among live terminals only). A live one that runs the agent (a
    crash after hc run, an agent still booting), shows no foreground yet, or runs the wrapper still starting, gets
    nothing new and is waited on. One whose foreground is its own shell with no child (the agent exited, or a shell
    made before this change) is ended and made again with the agent. A shell with a child, anything else in it, or a
    terminal of another workspace raises. An agent that exits during the wait raises with the screen's last lines."""
    t = get(pane_id)
    mine(t, workspace, pane_id)
    if t is None:
        old = known(pane_id)
        if old and labels(old).get(LABEL) == workspace:  # finished, and ours: --keep must not recover it
            core.run(["sh", "-c", end_step(old["address"])])
    running = ((t or {}).get("foreground") or {}).get("argv") or []
    if starting(running):
        running = []  # the wrapper still reads its rc files: wait on it
    elif own_shell(t):
        work = under(t["pid"], processes())
        if work:
            raise core.CommandError(f"herdr-core: {pane_id} has a shell with work in it ({work[0][2][:80]}); "
                                    "nothing started")
        core.run(["sh", "-c", end_step(t["address"])])  # nothing runs in it: make it again with the agent
        running = []
    if running and not runs(running, kind_):
        raise core.CommandError(f"herdr-core: {pane_id} already runs {' '.join(running)[:80]}; nothing started")
    create(workspace, path, pane_id, start_line(argv, env, clean))
    deadline = clock() + START_WAIT
    now, shells = None, 0
    while clock() < deadline:
        t = get(pane_id)
        now = shape(t)
        if now and now["agent_status"] in (*READY, "blocked") and not now.get("startup_dialog"):
            return
        fg = (t or {}).get("foreground") or {}
        # Two readings in a row step over the moment with no foreground and the wrapper's exec.
        shells = shells + 1 if own_shell(t) and not starting(fg.get("argv") or []) else 0
        if shells == 2:  # the agent exited at start; the terminal stays for the person to read
            lines = [redact.secrets(line.strip()) for line in screen(pane_id).splitlines() if line.strip()]
            raise core.CommandError(f"herdr-core: {kind_} exited at start in {pane_id}: {' / '.join(lines[-3:])[:200]}")
        sleep(1)
    if now and now.get("agent_status") == "blocked":
        return
    raise core.CommandError(f"herdr-core: {kind_} was not ready in {pane_id} within {START_WAIT} s")


def prompt(pane_id, text):
    """One prompt with hc's proof: `started: true` is delivered (blocked when the turn is at a dialog, else working);
    hc's `blocked` refusal sent nothing; anything else is unproven. A pane with no agent gets nothing typed."""
    if agent(pane_id) is None:
        raise core.CommandError(f"herdr-core: no agent in {pane_id}; nothing sent")
    try:
        sent = send(pane_id, text, "--wait", "--timeout", SEND_WAIT)
    except core.CommandError as error:
        if kind(error) == "blocked":
            raise Blocked(str(error)) from None
        raise
    if sent.get("started") is not True:
        raise core.CommandError(f"herdr-core: hc took the prompt to {pane_id} but saw no turn start")
    return "blocked" if (sent.get("wait") or {}).get("status") == "blocked" else "working"


def queue(pane_id, text):
    """One prompt typed with no wait for a turn: for an agent that works now, which takes it when its turn ends.
    hc's `blocked` refusal sent nothing. A pane with no agent gets nothing typed."""
    if agent(pane_id) is None:
        raise core.CommandError(f"herdr-core: no agent in {pane_id}; nothing sent")
    try:
        send(pane_id, text)
    except core.CommandError as error:
        if kind(error) == "blocked":
            raise Blocked(str(error)) from None
        raise


def quiet(workspace):
    """Each terminal's evidence. NotReady when one is busy or unknown: an agent not idle or done, a program other
    than a QUIET one in a shell with no agent, or anything under a terminal's shell but its foreground program and
    MCP/language servers (a job started with &, an agent's background command; under srt the harness itself is not
    one, and neither is an idle Codex's own two: codex_idle_child). Terminals: every live one in the checkout, muster's or not (the space's own shell, a person's). None at all
    is quiet only when no process has its cwd there, including after a failed removal is retried."""
    from .orca import cwd_pids

    rows = terminals(workspace)
    try:
        inside = cwd_pids(workspace)
    except (core.CommandError, OSError, ValueError) as error:
        raise NotReady(f"{workspace}: cannot inspect process directories: {error}") from error
    table, seen, known = processes(), [], set()
    for row in sorted(rows, key=lambda r: r["address"]):
        address = row["address"]
        t = get(address)
        if t is None:
            raise NotReady(f"terminal {address} ended during the check")
        if t.get("pid") not in table:
            raise NotReady(f"terminal {address}: its shell {t.get('pid')} is not running")
        status, fg = t.get("status") or {}, t.get("foreground") or {}
        if not fg or starting(fg.get("argv") or []):
            raise NotReady(f"terminal {address}: its agent is starting")
        tree = under(t["pid"], table)
        known.add(t["pid"])
        known.update(p for p, _, _ in tree)
        # A shut-in pi or omp role (muster/pi.py): srt is the foreground and stays the harness's parent (every wrapper
        # between them execs), so its harness child is the agent too, judged by its state below.
        walled = shape(t) and "srt" in map(program, (fg.get("argv") or [])[:2])
        busy = [c for p, depth, c in tree
                if not (depth == 1 and p == fg.get("pid"))
                and not (walled and table[p][0] == fg.get("pid") and runs(c.split(), app(t)))
                and not helper(c) and not codex_idle_child(p, table)]
        if busy:
            raise NotReady(f"terminal {address} runs in the background: {busy[0][:80]}")
        # An agent's state counts only while it is the foreground: hc leaves a status after the agent exits.
        if shape(t) and shape(t)["agent_status"] not in READY:
            raise NotReady(f"terminal {address}: {app(t)} is {status.get('state')}")
        if fg and program((fg.get("argv") or [""])[0]) not in QUIET and not (app(t) and runs(fg.get("argv") or [], app(t))):
            raise NotReady(f"terminal {address} runs {' '.join(fg.get('argv') or [])[:80]}")
        screen = core.run(["hc", "read", address])
        seen.append([address, t.get("name"), app(t), status.get("state"), t.get("turn"), t.get("status_ms"),
                     fg.get("argv"), hashlib.sha256(screen.encode()).hexdigest(), [p for p, _, _ in tree]])
    if inside - known:
        raise NotReady(f"{workspace}: process runs outside any terminal")
    return seen


def end_step(address):
    """The shell step that ends and removes a terminal; one hc no longer knows counts as removed."""
    a = shlex.quote(address)
    return (f"{{ hc kill {a} --json >/dev/null 2>&1; hc rm {a} --json >/dev/null 2>&1 "
            f"|| ! hc get {a} --json >/dev/null 2>&1; }}")


# ponytail: the space whose folder is the checkout is closed even when a person opened it, ending a terminal of
# theirs in it whose cwd is elsewhere (quiet only sees terminals in the checkout); scope to muster-opened spaces
# (a label on the space's own shell) if that bites.
def remove_argv(workspace, path, force):
    """One command, named now (quiet has just passed): close the checkout's space if a window shows one (it ends
    the terminals in it), end and remove muster's terminals in the workspace, then `git worktree remove` from the
    clone's git dir (bare and separate-git-dir clones too); the branch stays. With no window a space cannot be
    closed; the window still lists it, pointing at a deleted folder, until a person closes it."""
    common = core.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
    spaces = [s["id"] for s in json.loads(core.run(["herdr-app", "ls"]))["spaces"]
              if s.get("folder") == path and not s.get("machine")] if up() else []
    mine = [t["address"] for t in hc("ls", "--all", "--label", f"{LABEL}={workspace}")["terminals"]]
    steps = [f"herdr-app do space.close --id {shlex.quote(s)} --confirmed true >/dev/null" for s in spaces]
    # hc rm fails if space.close already removed the terminal; one that hc no longer knows is removed as wanted.
    steps += [end_step(a) for a in mine]
    steps.append(shlex.join(["git", "-C", common, "worktree", "remove", *(["--force"] if force else []), path]))
    return ["sh", "-c", " && ".join(steps)]


def open_workspace(cwd, label):
    """A shell muster owns in a folder, in the folder's space. label: the record's; the terminal name is unique per
    open, so two opens of one folder stay apart (and is safe as a filename: cleanup names files after it)."""
    name = f"muster-{secrets.token_hex(4)}"
    create(cwd, cwd, name)
    return {"workspace": cwd, "terminal": name, "pane": name}


def analysis_gone(rec):
    """Its terminal was closed by hand."""
    return get(rec["pane"]) is None


def analysis_check(rec):
    t = get(rec["pane"])
    if t is None:
        raise NotReady(f"terminal {rec['pane']} is gone")
    if labels(t).get(LABEL) != rec["workspace"]:
        raise NotReady(f"terminal {rec['pane']} is not muster's terminal for {rec['workspace']}")


# ponytail: the folder's space (and the shell space.new opened in it) outlives the analysis; a later open of the
# same folder reuses it, so there is at most one per folder.
def close_argv(rec):
    """End and remove muster's own terminal; the folder's space and its other terminals stay."""
    if get(rec["pane"]) is None:
        raise NotReady(f"terminal {rec['pane']} is gone")
    return ["sh", "-c", end_step(rec["pane"])]
