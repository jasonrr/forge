"""multiplexers: the terminal multiplexer a run lives in, one module per multiplexer, picked by name (`multiplexer` setting).

herdr is the default; orca and herdr-core are options (docs/decisions/2026-11-12-orca-host.md,
docs/decisions/2026-11-19-herdr-core-host.md). A multiplexer module is a peer of the
others; the contract is this docstring, no base class. Every multiplexer speaks herdr's dict
shapes and fills only the fields it really has. A record made before this seam names no multiplexer: it is herdr's.

- `NAME`: the module's name, as records store it.
- `worktree_path(clone, branch) -> str`: where a new checkout of branch goes.
- `worktrees(clone) -> [{"path", "branch", "open_workspace_id", "is_linked_worktree"}]`: every git worktree of
  the clone; branch is short (no refs/heads/); open_workspace_id is None when the multiplexer has none open.
- `create_worktree(clone, branch, base, path, label) -> {"workspace", "path"}`: a checkout of branch from
  origin/<base>; path is where it really is (the caller records it).
- `open_worktree(clone, path, label) -> workspace`: the multiplexer's workspace for an existing checkout.
- `panes(workspace) -> [{"pane_id", "workspace_id", "terminal_id", "agent"}]`: agent is the kind, or None.
- `pane(pane) -> {"pane_id", "workspace_id"} | None`: None only when the pane is gone.
- `open_tab(workspace, path, label, env, title) -> pane`: a shell tab in the checkout; title names the agent; herdr-core and herdr make none: their start_agent makes the terminal with the agent.
- `session(rec) -> (present, identity)`: native incarnation evidence for Stop. False presence requires native absence; None means uncertainty.
- `close_tab(pane)`: end and remove one pane muster opened (open_tab); one already gone counts as closed.
- `agent(target) -> {"agent", "name", "cwd", "foreground_cwd", "agent_status", "state_change_seq",
  "completion_seq", "pane_id", "workspace_id"} | None`: target is a pane or an agent name. None only when there is
  none; raises Unknown on expected transient uncertainty, or core.CommandError on other failures. Orca title
  recovery requires an explicit workspace; saved pane/handle lookup is exact. agent_status is idle, working,
  blocked or done; anything else is neither ready nor delivered. A multiplexer that can say why its agent waits adds
  "reason" (herdr-core: hc's status kind and msg, "auth: Login reached its time limit · Please run /login").
- `start_agent(name, kind, pane, argv, env, clean=False)`: start the agent's whole command line (the adapter's
  command, muster/<kind>.py) in the pane, returning once it is ready or shows a dialog; raises core.CommandError otherwise (the caller then reads `agent(pane)` itself). clean (a
  role run): the agent starts with nothing inherited from the pane's shell but `clean_env`'s names, then env's pairs. herdr-core takes workspace and path too, and herdr workspace, path, tab and save_pane, and each makes the terminal with the agent as its program, typing nothing.
- `prompt(pane, text) -> agent_status`: send one prompt; raises Blocked when refused before anything was sent,
  Refused when safety cannot be proven before the write, core.CommandError when delivery is unproven. Orca
  accepts expected_agent from the caller's agent observation, so an encoded pane cannot silently retarget a write.
- `queue(pane, text)`: type one prompt and do not wait for a turn (the agent works now and takes it later); raises Blocked for a dialog, Refused for a safety refusal, core.CommandError for an unproven write.
- `screen(pane) -> text`: optional; what the pane shows now. A multiplexer without it is never asked.
- `interrupt(pane)`: optional. Presses the agent's stop key; raises `core.CommandError` when it could not. herdr-core also waits until it saw the turn stop; herdr and orca only press the key. Only `muster interrupt` calls it.
- `press(pane, key)`: optional; presses one named key (`y`, `n`) and pastes nothing. Only `muster approve` calls it, after it read `screen`. herdr-core and herdr have it; a multiplexer without it is never asked.
- `width(pane) -> int | None`: optional; the pane's columns. `muster approve` needs it to match a command that Codex wrapped; without it only a command drawn on its own lines is answered. herdr-core has it (`cols` of `hc get`); herdr gives no pane's columns (its layout's width was one more than the pane's `tput cols`, 2026-12-16).
- `quiet(workspace) -> list`: each pane's evidence, JSON-serialisable; raises NotReady when one is busy or unknown.
- `remove_argv(workspace, path, force) -> argv`: the command that removes the checkout and its workspace.
- `open_workspace(cwd, label) -> {"workspace", "terminal", "pane"}`: an analysis workspace.
- `analysis_gone(rec) -> bool`: an analysis record's workspace was closed by hand.
- `analysis_check(rec)`: raises NotReady unless the record still names what is there.
- `close_argv(rec) -> argv`: closes an analysis workspace; raises NotReady when it cannot be named now.

What needs a terminal. A multiplexer whose agents are not processes in a terminal it can type into (a chat-thread tool such
as T3 Code: `t3 thread start|send|show`) could meet `worktree_path`, `worktrees`, `create_worktree`, `open_worktree`,
`agent`, `prompt`, `queue` and `remove_argv`. It could not meet `open_tab`, `close_tab`, `screen`, `start_agent` with muster's own
command line (a role's sandbox wrapper, `clean`), the process half of `quiet`, or the analysis workspace members. So
such a multiplexer can carry plain runs only when its own agent starter is enough, and no role run. The relay (muster.multiplexers.relay, docs/decisions/2026-12-14-acp-relay.md) is such a multiplexer: it leaves out open_tab, close_tab, screen, start_agent, remove_argv and the analysis members, and carries Full access sessions only.
"""

import importlib
import re
import shlex
from pathlib import Path

from .. import config, core
from ..config import ConfigError

NAMES = ("herdr", "orca", "herdr-core", "relay", "tmux")
READY = ("idle", "done")
DELIVERED = ("working", "blocked", "done")
SHELLS = {"zsh", "bash", "sh", "fish"}
# The only foreground processes a pane without an agent may run.
# The herdr layout's own tools: herdr-reviewr and herdr-file-view only show files; lazygit keeps
# nothing but the repository, and a change it has not committed still fails `clean`.
QUIET = SHELLS | {"herdr-reviewr", "herdr-file-view", "lazygit"}
# Long-lived helpers an agent keeps under it while idle: MCP servers and language servers, named by
# the program or its first argument (`tally mcp`, `pyright-langserver`, `node .../langserver.index.js`),
# never by a path or word further along. An MCP server named otherwise keeps the workspace (safe side).
# What a role pane's agent inherits from the pane's shell; everything else it gets is its own env pairs. PATH finds
# the agent and the tools. HOME holds Claude Code's settings and is where it looks up its sign-in (the macOS
# Keychain; no exported key is needed, checked 2026-11-28). TERM and LANG draw the screen.
BASICS = ("PATH", "HOME", "TERM", "LANG")
HELPER = re.compile(r"mcp|.+-mcp|mcp-.+|.*langserver.*|.+-language-server|.+-lsp", re.I)


class NotReady(Exception):
    """A check failed; the message says which."""


class Unknown(core.CommandError):
    """Native observation cannot establish absence or readiness yet."""


class Refused(core.CommandError):
    """The multiplexer could not prove safe delivery and sent nothing."""


class Blocked(core.CommandError):
    """The multiplexer refused a prompt before sending anything: the agent shows a dialog."""


def clean_env(env):
    """`env -i` with BASICS from the shell the line is typed into (`NAME="$NAME"`, which that shell expands), then
    env's pairs: what follows starts with nothing else, so nothing the operator's shell exports needs scrubbing."""
    return " ".join(["env -i", *(f'{name}="${name}"' for name in BASICS), *(shlex.quote(pair) for pair in env)])


# The Herdr app's own wrapper for a program (live 2026-12-20), which herdr TUI's start uses too (stage 4b): zsh runs the
# program, then becomes a login shell when it exits, so the terminal stays live with a shell, as the typed line's shell
# did. Its pid is the terminal's own; the program is its depth-1 child and the foreground while it runs.
ZSH = "/bin/zsh"
AFTER = '"$@"; exec "$0" -li'


def start_line(argv, env, clean=False):
    """The argv a Herdr terminal or herdr pane starts with: the agent under the wrapper with env's pairs (`env K=V …`, as
    typed before), or when clean `env -i` with clean_env's names, which the wrapper's own login shell expands as the typed
    line's shell did, then env's pairs. Nothing is typed. The pairs are in this argv, so an error must never quote it."""
    if clean:
        return [ZSH, "-lic", f"{clean_env(())} {AFTER}", ZSH, *env, *argv]
    return [ZSH, "-lic", AFTER, ZSH, *(["env", *env] if env else []), *argv]


# Codex's one-pane start line (codex.start; design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, stage 3).
# /bin/sh runs it with $1 the socket, $2 the log, $3 how many of the next words are the server's pairs, then the
# screen's argv. The server starts in the background (the stage 3a live rig's way). The line waits at most 30 s for its
# socket; when the socket never comes or the server ends, it ends the server and prints the log. A signal while it waits
# ends the server and the line (live 2026-12-21: Ctrl-C kills the shell, not the background server). Then the screen
# replaces the shell, with the server as its child. Single spaces only, so ps and a split cmdline show it whole.
CODEX_START = (
    'sock=$1 log=$2 n=$3; shift 3; rm -f "$sock"; (umask 077; : >"$log"); '
    '(i=0; for a do if [ "$i" -lt "$n" ]; then set -- "$@" "$a"; fi; i=$((i+1)); done; shift $(($# - n)); '
    'exec codex app-server "$@" --listen "unix://$sock") >>"$log" 2>&1 & pid=$!; '
    "trap 'kill \"$pid\" 2>/dev/null; exit 1' INT TERM HUP; shift \"$n\"; i=0; "
    'until [ -S "$sock" ]; do i=$((i+1)); if [ "$i" -gt 300 ] || ! kill -0 "$pid" 2>/dev/null; then '
    'kill "$pid" 2>/dev/null; cat "$log"; exit 1; fi; sleep 0.1; done; trap - INT TERM HUP; exec "$@"')


def starting(argv):
    """A start in progress: the wrapper zsh before it has started the program (it reads its rc files), or Codex's start
    line while it waits for its server (CODEX_START, before its exec). Matched in the joined line, because a multiplexer
    that gives only a command line gives the script's words apart (herdr.words); CODEX_START has single spaces only."""
    line = " ".join(argv)
    return AFTER in line or CODEX_START in line


def settled(judge, sleep):
    """judge() for a terminal of the launch that is to be waited on or made again; a refusal (core.CommandError) stands
    only after 10 s of refusals. A login shell that has just started (its agent exited, or herdr came back after a
    restart) runs its rc files for a second or two, and in that time looks like other work (live 2026-12-20: stty,
    path_helper, a second zsh, or an agent record not yet dropped)."""
    for left in reversed(range(20)):
        try:
            return judge()
        except core.CommandError:
            if not left:
                raise
        sleep(0.5)


def get(name):
    if name not in NAMES:
        raise ConfigError(f"muster: multiplexer {name!r} is not one of {', '.join(NAMES)}")
    return importlib.import_module(f"{__name__}.{name.replace('-', '_')}")


def git_worktrees(clone, *, strict=False):
    """Every git worktree of the clone, from `git worktree list --porcelain`: [{"path", "branch", "locked", "prunable",
    "is_linked_worktree"}], branch short (no refs/heads/), the main checkout first and not linked. `locked` and
    `prunable` are git's reason text ("" for none given), or None when git prints no such line."""
    found, entry = [], None
    argv = ["git", "-C", str(clone), "worktree", "list", "--porcelain"]
    if strict:
        argv.append("-z")
    output = core.run(argv, keep_newlines=True) if strict else core.run(argv)
    if strict and not output.endswith("\0\0"):
        raise ValueError("Incomplete worktree registry")
    lines = output[:-1].split("\0") if strict else output.splitlines() + [""]
    fields = set()
    for line in lines:
        if strict and ((line.startswith("worktree ") and entry is not None)
                       or (not line.startswith("worktree ") and entry is None)):
            raise ValueError("Malformed worktree registry")
        if line.startswith("worktree "):
            fields.clear()
            entry = {"path": line[len("worktree "):], "branch": None, "locked": None, "prunable": None}
        elif line.startswith("branch ") and entry:
            if strict and (not line.startswith("branch refs/heads/") or not line.removeprefix("branch refs/heads/")):
                raise ValueError("Invalid worktree branch")
            entry["branch"] = line[len("branch "):].removeprefix("refs/heads/")
        elif line.split(" ", 1)[0] in ("locked", "prunable") and entry:
            word, _, reason = line.partition(" ")
            entry[word] = reason  # "" when git gives no reason: still locked or prunable
        elif not line and entry:
            if strict and (not Path(entry["path"]).is_absolute() or fields - {"locked", "prunable"} not in ({"bare"}, {"HEAD", "branch"}, {"HEAD", "detached"})):
                raise ValueError("Invalid worktree registry path")
            found.append(entry)
            entry = None
        elif strict and not (re.fullmatch(r"HEAD (?:[0-9a-f]{40}|[0-9a-f]{64})", line) or line in ("bare", "detached")):
            raise ValueError("Unknown worktree registry field")
        if strict and entry is not None:
            field = line.split(" ", 1)[0]
            if field in fields:
                raise ValueError("Duplicate worktree registry field")
            if field != "worktree":
                fields.add(field)
    if strict and not found:
        raise ValueError("Empty worktree registry")
    for n, wt in enumerate(found):
        wt["is_linked_worktree"] = n > 0  # git lists the main checkout first
    return found


def of(record):
    """The multiplexer a record names: its own "multiplexer", else its launch's; neither (made before this seam) is herdr."""
    record = record or {}
    launch = record.get("launch") if isinstance(record.get("launch"), dict) else {}
    return get(record.get("multiplexer") or launch.get("multiplexer") or "herdr")


def configured():
    return get(config.settings["multiplexer"])


def processes():
    """pid -> (parent pid, command) of every process on this machine."""
    table = {}
    for line in core.run(["ps", "-ww", "-A", "-o", "pid=,ppid=,command="]).splitlines():
        pid, ppid, *command = line.split(None, 2)
        table[int(pid)] = (int(ppid), command[0] if command else "")
    return table


def helper(command):
    """True when the program or its first argument is an MCP or language server."""
    return any(HELPER.fullmatch(word.rsplit("/", 1)[-1]) for word in command.split()[:2])


def under(shell, table):
    """(pid, depth below the shell, command) of every process the pane's shell started, however deep."""
    found = []
    for pid, (_, command) in table.items():
        up, depth = pid, 0
        while up in table and up != shell and up > 1 and depth < 64:
            up, depth = table[up][0], depth + 1
        if up == shell and pid != shell:
            found.append((pid, depth, command))
    return sorted(found)


def program(command):
    """A command line's program name: `-/bin/zsh -l` -> zsh, `/usr/local/bin/claude --model x` -> claude."""
    return (command.split() or [""])[0].lstrip("-").rsplit("/", 1)[-1]


INTERPRETERS = re.compile(r"node|bun|python[0-9.]*")  # programs that run an agent's script: `node …/bin/pi`


def runs(argv, kind):
    """True when a command is kind's agent: its program is kind (`claude …`, `/opt/homebrew/bin/codex …`); or its
    program is an interpreter whose script is kind or a script named for it (`node /opt/homebrew/bin/pi`,
    `bun …/omp.js`); or, for an interpreter or `srt`, the command right after a literal `--` is kind (a wrapper:
    `node …/srt --settings x.json -- pi …`, or omp's role line, wrapped()). Any other word is an argument
    (`vim pi`, `git log -- codex`), never the agent."""
    if not argv:
        return False
    first = argv[0].rsplit("/", 1)[-1]  # not program(): a path may hold a space
    if first == kind:
        return True
    if INTERPRETERS.fullmatch(first) and len(argv) > 1 and program(argv[1]).split(".", 1)[0] == kind:
        return True
    return bool((INTERPRETERS.fullmatch(first) or first == "srt") and any(
        word == "--" and i + 1 < len(argv) and wrapped(argv[i + 1:], kind) for i, word in enumerate(argv)
        if "--" not in argv[:i]))  # only the first: a later one is the agent's own text, such as its brief


# omp's role line after srt's `--` (muster/omp.py): copies the wall's proxy into PI_PROXY, then runs omp as $0.
SH_WRAPPER = 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"'


def wrapped(rest, kind):
    """The command after srt's `--` is kind: kind itself, or `sh -c SH_WRAPPER <kind's path> …`, matched only in the
    argv0 place after that exact script, as one word (hc's argv) or split into words (ps, orca.quiet)."""
    if program(rest[0]) == kind:
        return True
    if program(rest[0]) != "sh" or rest[1:2] != ["-c"]:
        return False
    script = SH_WRAPPER.split()
    after = 3 if rest[2:3] == [SH_WRAPPER] else 2 + len(script) if rest[2:2 + len(script)] == script else None
    return after is not None and after < len(rest) and program(rest[after]) == kind


def sandboxed(argv, kind):
    """argv is the sandbox wrapper running kind. Only the known sandbox-runtime entry point can establish it."""
    if len(argv) > 1 and INTERPRETERS.fullmatch(program(argv[0])) and (
            program(argv[1]) == "srt" or argv[1].endswith("/@anthropic-ai/sandbox-runtime/dist/cli.js")):
        argv = argv[1:]
    elif not argv or program(argv[0]) != "srt":
        return False
    if argv[1:2] != ["--settings"] or "--" not in argv[3:]:
        return False
    rest = argv[argv.index("--", 3) + 1:]
    return bool(rest) and wrapped(rest, kind)


CODEX_FILE_HELPER = ["--codex-run-as-fs-helper"]


def codex_file_helper(pid, table):
    """The file helper a walled Codex (0.179.0) keeps for its whole session: its direct child, this one argument and no
    other, stdin a pipe. It has the agent's program name and is no second agent. A person approved exactly this exception
    (2026-12-20) for the ownership checks; cleanup's are codex_idle_child's. Cut test: without it no Codex role has a
    single owner."""
    parent, command = table[pid]
    own, above = command.split(), table.get(parent, (0, ""))[1].split()
    # Not runs(): that is also true for a wrapper of Codex, which nobody approved as the parent.
    return (all(argv and argv[0].rsplit("/", 1)[-1] == "codex" for argv in (own, above))
            and own[1:] == CODEX_FILE_HELPER and above[1:] != CODEX_FILE_HELPER)


def codex_server(command):
    """The server line of codex.start as ps shows it: `codex app-server`, then a -c or --disable pair (or the listen
    pair), and `--listen unix://<absolute path>` last and only once. ps joins the argv with spaces, and a pair may hold
    one (a hook's command), so the pairs between are not read word by word: the start line is the engine's own."""
    words = command.split()
    return (len(words) >= 4 and program(words[0]) == "codex" and words[1] == "app-server"
            and words[2] in ("-c", "--disable", "--listen") and words[-2] == "--listen"
            and words[-1].startswith("unix:///") and words.count("--listen") == 1)


def codex_server_child(pid, table):
    """Codex's own server (codex.start) as the direct child of the one Codex screen. It is no second agent and no work
    of its own; its children are judged as the screen's were. The human approved exactly this one (2026-12-21, design
    docs/decisions/2026-12-20-agent-inbox-no-typed-input.md): its parent runs codex and is neither such a server nor the
    file helper."""
    parent, command = table[pid]
    above = table.get(parent, (0, ""))[1]
    return (codex_server(command) and program(above) == "codex" and not codex_server(above)
            and above.split()[1:] != CODEX_FILE_HELPER)


CODEX_CODE_MODE = ["--listen", "grpc+stdio://"]


def codex_idle_child(pid, table):
    """A child an idle Codex keeps open, which is no work that cleanup would end: its file helper, Codex's own server
    (codex_server_child, whose code-mode-host and file helper are judged as the screen's were; a tool command under it
    is work), or the JavaScript process
    it starts at its first tool call (0.179.0, walled or not): its direct child, that program, these arguments. Codex runs
    what that process asks for only in a turn (checked live and in Codex's source, 2026-12-20), and a command already
    started is Codex's own child, which still counts. Known limit: a sub-agent has a turn of its own, and no multiplexer
    shows it once the main turn ended; cleanup's 30 unchanged minutes and its git checks are what is left. A person approved exactly these
    two (2026-12-20, #821). Cut test: without it cleanup refuses each workspace whose idle Codex has used a tool."""
    parent, command = table[pid]
    own, above = command.split(), table.get(parent, (0, ""))[1].split()
    return codex_file_helper(pid, table) or codex_server_child(pid, table) or (
        bool(own and above) and own[0].rsplit("/", 1)[-1] == "codex-code-mode-host" and own[1:] == CODEX_CODE_MODE
        and above[0].rsplit("/", 1)[-1] == "codex" and above[1:] != CODEX_FILE_HELPER)


def process_identity(multiplexer, pane, pid):
    from .. import track

    started = track.start_time(pid) if type(pid) is int and pid > 0 else None
    return {"multiplexer": multiplexer, "pane": pane, "pid": pid, "started": started} if started else None


def track_owner(multiplexer, pane, root, table, kind, reporter=None, foreground=None):
    """Identify one agent invocation under the native terminal and its reporting descendant."""
    from .. import track

    descendants = [(root, 0, table[root][1])] + under(root, table) if root in table else []
    servers = {pid for pid, _, command in descendants if codex_server(command) and not codex_server_child(pid, table)}
    if servers and kind not in ("claude", "pi", "omp"):
        return None  # a server whose screen has not started yet (codex.start waits for it), or under anything else
    candidates = [pid for pid, _, command in descendants
                  if any(runs(command.split(), name) for name in ("claude", "codex", "pi", "omp"))
                  and not codex_file_helper(pid, table) and not codex_server_child(pid, table) and pid not in servers]
    if len(candidates) != 1 or not runs(table[candidates[0]][1].split(), kind):
        return None
    pid = candidates[0]
    children = {child for child, _, _ in under(pid, table)}
    if reporter is not None and reporter != pid and reporter not in children:
        return None
    if foreground is not None and (not foreground or any(p != pid and p not in children for p in foreground)):
        return None
    started = track.start_time(pid)
    if not started:
        return None
    current = processes()
    observed = [(root, 0, current[root][1])] + under(root, current) if root in current else []
    agents = [p for p, _, command in observed
              if any(runs(command.split(), name) for name in ("claude", "codex", "pi", "omp"))
              and not codex_file_helper(p, current) and not codex_server_child(p, current)
              and not (kind in ("claude", "pi", "omp") and codex_server(command))]
    if agents != candidates:
        return None
    for child in (pid, *([reporter] if reporter is not None else []), *(foreground or [])):
        while child != root:
            if child not in table or current.get(child) != table[child]:
                return None
            child = table[child][0]
        if current.get(root) != table.get(root):
            return None
    if track.start_time(pid) != started:
        return None
    return {"multiplexer": multiplexer, "pane": pane, "pid": pid, "started": started}
