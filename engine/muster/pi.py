"""pi: the pi coding agent as a muster agent (docs/decisions/2026-11-29-agent-kinds.md).

pi has no hooks file and never asks for approval. One TypeScript extension beside this module (pi_events.ts), loaded
per run with -e, reports each prompt, tool result, settled turn and shutdown in Claude Code's hook shape (measured
2026-11-29, pi 1.5 and 1.7). A plain run's extension runs `$MUSTER_HOOK <event>`; the user's own settings,
extensions and login load, as Claude Code's do. Like prompts/, the file is found through the checkout (an editable
install, docs/muster/setup.md).

A role runs whole inside srt: the contract's profile (sandbox.profile) plus what the harness needs, on a new agent
directory per session that holds only its model's provider's API key or login access token and a copy of the extension, which it
loads from there (save_role). Inside the lock `muster hook` cannot run, so
the extension writes each event as a file in the run's cache (MUSTER_EVENTS) and events.drain feeds them to the hook's
code outside. omp.py shares this.
"""

import json
import os
import re
import shlex
import shutil
import time
from pathlib import Path

from . import agent_inbox, config, core, multiplexers, roles, sandbox

NAME = "pi"
DIALOG = False
PROVIDER_MODELS = True  # a role's model is provider/model
OWN_MODEL_NAMES = False
ENV_FILE = False
LOST = None  # no screen line of its own for a lost connection
ROLE_MULTIPLEXERS = ("herdr-core", "orca", "herdr")  # the multiplexers a role can start on; None: every multiplexer
EVENT_FILES = True  # True: a role's hook events arrive as files (events.drain), never from its pane
SESSION_CREDENTIAL = True  # True: each write makes a session agent directory holding a credential (pi.forget)
EXTENSION = Path(__file__).resolve().with_name("pi_events.ts")
# A role's --tools, by its prompt (roles.ROLES), in pi's names (pi 1.7 --help: read, bash, edit, write, grep, find,
# ls). The coder and the planner edit (roles.ROLES gives both Edit); the debugger and reviewer write their report whole.
EDITS = "read,bash,edit,write,grep,find,ls"
TOOLS = {"role-coder": EDITS, "role-planner": EDITS}
OTHER_TOOLS = "read,bash,write,grep,find,ls"
# Off in a role: extension discovery (-e still loads muster's), MCP, skills, and the repository's own .pi/ files (-na).
# Measured 2026-11-29 (pi 1.7): with these, a worktree's .pi/extensions, .pi/settings.json extensions, .pi/mcp.json
# and .mcp.json ran nothing; without them all four ran. AGENTS.md still loads, as for every kind.
OFF = ["-ne", "--no-mcp", "-ns", "-na"]
ENV_REFERENCE = re.compile(r"[A-Z][A-Z0-9_]*")  # a key pi reads from that env var: unset under env -i, so no key
# pi also interpolates $NAME and ${NAME} inside a key, from the entry's own "env" map or the environment; $$ and $!
# are a literal $ and ! (pi's dist/core/resolve-config-value.js).
INTERPOLATION = re.compile(r"\$[$!]|\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))", re.ASCII)
MIN_LEFT = 60 * 60  # seconds a login's access token must still have at a start: pi stops using it 5 minutes before it runs out
# Seconds for pi auth print-bearer-token. Longer than pi can take by itself, so muster never kills it between a
# provider's answer and pi's save of auth.json, which would lose a refresh token the provider just replaced: pi waits
# at most 30 s for its store lock and gives a refresh 15 s (auth-storage.js, pi-ai's auth/resolve.js, pi 1.10).
# Measured: 0.14 s with nothing to renew.
PI_TIMEOUT = 60
# The fields of a pi login a role's pi may get, each only when present; "refresh" is added empty. A request reads
# only access and enterpriseUrl (pi-ai's dist/auth/oauth/*.js toAuth, pi 1.10); clientId, scopes and dpopKey are
# read only by a refresh, which a role never does.
LOGIN_FIELDS = ("type", "access", "expires", "accountId", "enterpriseUrl")


def agent_dir(settings):
    """A session's own pi agent directory (PI_CODING_AGENT_DIR), beside its settings file: settings-3.json ->
    pi-agent-3. Cut test: an agent that can write its harness's config escapes the lock the next time it starts, and a
    directory shared by sessions lets a coder plant files a later reviewer loads. <run> itself is never in a role's
    writes (roles.py: only {cache}, {scratch} and the worktree), so no session can create the next one's."""
    settings = Path(settings)
    return settings.with_name(settings.stem.replace("settings", "pi-agent", 1))


def inbox_paths(settings):
    """(inbox, outbox, n) of a session: N is the number in settings-N.json, the run folder is that file's parent. The
    inbox is outside the role's writes (the wall only lets it read), the outbox inside its cache."""
    found = re.search(r"(\d+)$", Path(settings).stem)  # an unnumbered settings.json (a run's first session) is 0
    n = int(found.group(1)) if found else 0
    run = Path(settings).parent
    return run / f"inbox-{n}", run / "cache" / f"outbox-{n}", n


def role_env(cache, settings, codex_home=None):
    """A pi role pane's own pairs (adhoc.role_env): TMPDIR inside the run's cache, MUSTER_EVENTS, where the extension
    writes each hook event (events.drain), the session's own agent directory (agent_dir of its settings file), and no
    update check or start-up download."""
    # srt, which runs this pane, replaces TMPDIR with $CLAUDE_CODE_TMPDIR, else /tmp/claude (see sandbox.env)
    return [f"TMPDIR={cache / 'tmp'}", f"CLAUDE_CODE_TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}",
            f"PI_CODING_AGENT_DIR={agent_dir(settings)}", "PI_OFFLINE=1", "PI_SKIP_VERSION_CHECK=1",
            *inbox_env(inbox_paths(settings))]


def harness(kind, node=True):
    """(the harness's PATH-found path, what of its install a role reads). The path goes into argv as found, never
    resolved, so multiplexers.runs knows the pane by the kind's name. The reads name the found program and its resolved
    target as files, never their folders (here ~/.local/bin, which holds other programs); the target's package (the
    nearest package.json above it) only when its path has a node_modules component; and pi's managed releases
    (~/.pi/agent/bin/pi runs ~/.pi/agent/install/releases/<version>, measured 2026-11-29, pi 1.7). Cut test: a read
    that is, or holds, a hidden path would re-open what no role may read, so it refuses the launch. A node under a
    hidden path cannot run pi inside the lock: refused, naming sandbox_reads, rather than granted silently. Without
    node (omp) the target must be a compiled program: a script (a bun install) needs a runtime and hoisted
    dependencies these reads do not name, so it is refused."""
    found = shutil.which(kind)
    if not found:
        raise core.LaunchError(f"{kind} is not on PATH")
    found = os.path.abspath(found)
    if multiplexers.program(found) != kind:
        raise core.LaunchError(f"{found}: a path with a space, which the multiplexers would not know as {kind}; put {kind} "
                               f"on PATH in a folder without one")
    real = Path(os.path.realpath(found))
    if not node:
        with open(real, "rb") as file:
            if file.read(2) == b"#!":
                raise core.LaunchError(f"{found} is a script: a {kind} role needs the compiled {kind} (Homebrew), because "
                                       f"a script's runtime and hoisted dependencies are not granted to the role")
    package = next((p for p in real.parents if (p / "package.json").is_file()), None)
    install = real.parent.parent / "install"
    reads = list(dict.fromkeys([found, str(real), *([str(package)] if package and "node_modules" in package.parts else []),
                                *([str(install)] if install.is_dir() else [])]))
    for read in reads:
        for hidden in roles.hidden():
            if Path(hidden).expanduser().is_relative_to(read):
                raise core.LaunchError(f"{kind}'s install path {read} is, or holds, {hidden}, which a role must not read: "
                                       f"install {kind} somewhere else")
    if node:
        runtime = shutil.which("node")
        if not runtime:
            raise core.LaunchError(f"node is not on PATH: {kind} needs it")
        runtime = os.path.realpath(runtime)
        under = lambda path, roots: any(Path(path).is_relative_to(Path(r).expanduser()) for r in roots)  # noqa: E731
        if under(runtime, roles.hidden()) and not under(runtime, config.settings["sandbox_reads"]):
            raise core.LaunchError(f"{kind} runs on {runtime}, which a role cannot read: add its install folder to "
                                   f"sandbox_reads (docs/muster/setup.md#roles), or install node outside your home")
    return found, reads


def domains():
    """The multiplexers a pi or omp role reaches its model on (role_agent_domains); empty refuses the role."""
    if not config.settings["role_agent_domains"]:
        raise core.LaunchError('role_agent_domains is empty: a pi or omp role could not reach its model. Name the '
                               'provider\'s API host there (role_agent_domains: ["api.openai.com"])')
    return list(config.settings["role_agent_domains"])


def provider(kind, model):
    head, slash, _ = (model or "").partition("/")
    if not slash or not head:
        raise core.LaunchError(f"this {kind} role needs its model as provider/model (openai/gpt-5.4-mini), not "
                               f"{model or 'its default'!r}: its own settings do not load in a role. Set it with "
                               f"--model, agent_model, reviewer_model or model_names (an entry for this agent, {kind}:sonnet=…, wins over one for every agent)")
    return head


def need_credential(kind, model, found):
    """The model's provider, refused when it names none or found has nothing a role of kind runs on for it. found:
    {provider: entry} from pi.credentials (an entry's "type" is "api_key" or "oauth") or omp.credentials."""
    head = provider(kind, model)
    entry = found.get(head)
    if entry is None:
        raise core.LaunchError(f"this pi role has no login or API key for {head}: sign in to {head} with pi auth login"
                               if kind == "pi" else
                               f"this omp role has no login or API key for {head}: sign in to {head} with omp's /login")
    return head


def literal(entry):
    """Whether an api_key entry's key still works inside the lock: never a !command (it would run there), nor one that
    reads an env var the entry does not define itself (the clean pane has no such var)."""
    key, own = entry.get("key"), entry.get("env")
    if not isinstance(key, str) or not key or key.startswith("!") or ENV_REFERENCE.fullmatch(key):
        return False
    own = own if isinstance(own, dict) else {}
    return all(own.get(name) for match in INTERPOLATION.finditer(key) for name in match.groups() if name)


def credentials():
    """{provider: entry} of the user's pi auth.json: each API key that works inside
    the lock (literal), and each login (type "oauth"), which write carries as carried says."""
    store = Path(os.environ.get("PI_CODING_AGENT_DIR") or "~/.pi/agent").expanduser() / "auth.json"
    try:
        data = json.loads(store.read_text())
    except (OSError, ValueError):
        return {}
    found = {}
    for name, entry in (data.items() if isinstance(data, dict) else ()):
        if not isinstance(entry, dict):
            continue
        if entry.get("type") == "oauth" or (entry.get("type") == "api_key" and literal(entry)):
            found[name] = entry
    return found


def expires(entry):
    """A login's expiry in seconds since the epoch (pi and omp write milliseconds); 0 when it names none."""
    value = entry.get("expires")
    return value / 1000 if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def carried(exe, head, entry):
    """What of the provider's entry goes into a session's auth.json, outside the lock: an API key entry as it is.
    A login is renewed first: `pi auth print-bearer-token` (pi renews the access token in the user's own store,
    under its own store lock, when under MIN_LEFT is left; its output is discarded), then the entry is read again,
    refused when it is no longer a login or has under MIN_LEFT left, and rebuilt from LOGIN_FIELDS with an empty
    refresh: built, never copied. Refused if the login's refresh token appears anywhere in what was built. A failed
    command names only its status, never what pi printed.

    Cut test: without it a person whose pi holds only logins cannot start a run with pi at all. What goes inside
    the lock is an access token that expires and no refresh token, so the agent can never renew it, and a copy can
    never sign the user out. pi uses the token as it is until 5 minutes before it expires (pi-ai's
    dist/auth/resolve.js, pi 1.10); a request after that fails, and nothing refreshes it. An openrouter login
    is a key that never expires, with no refresh token (read in pi 1.10's openrouter.js, not run): what goes in
    for it never runs out."""
    if entry.get("type") != "oauth":
        return entry
    args = ["auth", "print-bearer-token", "--provider", head, "--min-expiry", f"{MIN_LEFT // 60}m"]
    again = f"run `pi auth login {head}`, then start again"
    try:
        core.run([exe, *args], timeout=PI_TIMEOUT)
    except core.CommandError as error:
        status = str(error).splitlines()[0].rsplit(": ", 1)[-1]
        raise core.LaunchError(f"pi {' '.join(args[:2])} failed ({status}), so this role has no credential: "
                               f"{again}") from None
    entry = credentials().get(head)
    if not entry or entry.get("type") != "oauth":
        raise core.LaunchError(f"pi's store no longer holds the {head} login, or pi was writing it just then: "
                               f"start again")
    if not isinstance(entry.get("access"), str) or not entry["access"]:
        raise core.LaunchError(f"pi's {head} login has no access token: {again}")
    if expires(entry) - time.time() < MIN_LEFT:
        raise core.LaunchError(f"pi's {head} login runs out in less than {MIN_LEFT // 60} minutes even after pi "
                               f"renewed it: {again}")
    built = {**{k: entry[k] for k in LOGIN_FIELDS if k in entry}, "refresh": ""}
    refresh = entry.get("refresh")
    if isinstance(refresh, str) and refresh and refresh in json.dumps(built):
        raise core.LaunchError(f"pi's {head} login would carry its refresh token into the role: refused")
    return built


def in_use(agent, settings):
    """Whether the session's agent still runs on its directory: a process was started with its srt settings (srt stays
    the harness's parent). Cut test: a retried launch prepares again before it looks for the agent (launcher.ensure),
    so without this write() would delete a live agent's store and credential."""
    wall = Path(settings).with_suffix(".srt.json")
    return agent.exists() and f"--settings {wall} -- " in core.run(["ps", "-A", "-ww", "-o", "command="])


def fresh(kind, contract, agent):
    """The session's agent directory, new: a link in a writable path refuses the start (the agent writes these and can
    swap one for a link, which would grant writes to its target, as codex.write refuses, aa09478); what this same
    session's agent left there before a retried start is removed; then os.mkdir, which fails if anything recreated it."""
    for path in [*contract["writes"], *(os.path.join(p, "tmp") for p in contract["writes"]), str(agent)]:
        if os.path.islink(path):
            raise core.LaunchError(f"{path} is a link: a writable path of a {kind} role must not be a link "
                                   f"(it would grant writes to the link's target)")
    if agent.exists():
        shutil.rmtree(agent)  # never follows a link inside
    agent.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(agent, 0o700)
    except FileExistsError:
        raise core.LaunchError(f"{agent} was recreated while muster made it: start again") from None
    return agent


def secret(path, text):
    """A file only its owner reads, created once in a directory muster just made: never through a link, never over
    a file."""
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as out:
        out.write(text)


def profile(contract, agent, reads, inbox):
    """srt's settings for a role: the contract's (sandbox.profile), plus the session's agent directory to write, the
    harness's install to read, the model's API hosts, and a terminal (allowPty: without it
    pi's TUI dies on setRawMode EPERM and omp's never reads a typed prompt, measured 2026-11-29)."""
    wall = sandbox.profile(contract)
    wall["filesystem"]["allowRead"] += [str(agent), *reads, str(inbox)]
    wall["filesystem"]["allowWrite"].append(str(agent))
    wall["network"]["allowedDomains"] += domains()
    return {**wall, "allowPty": True}


def save_role(settings, contract, agent, reads, head, tools):
    """The role's srt settings beside the settings file, and in it the launch line command() reads. The extension is
    copied into the session's folder (agent) and loaded from there: omp could not load a one-file read grant under the
    hidden home ("Cannot find module", measured), and the same file loads from a folder the role may read."""
    extension = agent / EXTENSION.name
    shutil.copyfile(EXTENSION, extension)
    wall = Path(settings).with_suffix(".srt.json")
    inbox, _, n = inbox_paths(settings)
    agent_inbox.for_launch(inbox.parent, n, fresh=not Path(settings).exists())
    core.save_json(wall, profile(contract, agent, reads, inbox))
    core.save_json(Path(settings), {"argv": [sandbox.srt(), "--settings", str(wall), "--", *head, "-e", str(extension),
                                             "--tools", tools]})


def forget(directory, settings=None):
    """Removes a session's agent directory (settings given) or every pi and omp one of the run, credentials and all:
    the run directory itself is never removed (cleanup.retired archives the card only)."""
    names = [agent_dir(settings).name, agent_dir(settings).name.replace("pi-agent", "omp", 1)] if settings else None
    for path in Path(directory).glob("*"):
        if (names is None and re.fullmatch(r"(pi-agent|omp)(-\d+)?", path.name)) or (names and path.name in names):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)


def check_role(models, clone, base):
    """Refuses, before any card or worktree, what a pi role cannot start with (write checks again at each start)."""
    domains()  # first: no credential is read for a role that cannot reach its model
    exe, _ = harness(NAME)
    found = credentials()
    for model in models:
        head = need_credential(NAME, model, found)
        carried(exe, head, found[head])  # a login pi cannot renew is refused here, before any card; nothing is kept
    return None


def write(hook_cmd, settings, contract=None, cwd=None):
    """A plain run: nothing (the extension is this package's own file, the hook command an env pair). A role: the
    checks, in an order that reads and writes no key before a refusal, then the session's agent directory with its
    one key or its login's access token (carried), and its lock; any failure after the directory exists removes it,
    key and all, and re-raises. A session whose agent still runs keeps what it has (in_use)."""
    if contract is None or in_use(agent_dir(settings), settings):
        return
    domains()
    exe, reads = harness(NAME)
    found = credentials()
    head = need_credential(NAME, contract["model"], found)
    entry = carried(exe, head, found[head])  # before fresh: a refusal leaves no directory
    agent = fresh(NAME, contract, agent_dir(settings))
    try:
        secret(agent / "auth.json", json.dumps({head: entry}))
        save_role(settings, contract, agent, reads, [exe, *OFF], TOOLS.get(contract["prompt"], OTHER_TOOLS))
    except BaseException:
        shutil.rmtree(agent, ignore_errors=True)
        raise


def command(model, hook_cmd, settings, tools=None, cwd=None):
    if tools is not None:  # a role: the line write() saved, for the model whose key write() copied
        return [*json.loads(Path(settings).read_text())["argv"], "--model", model]
    return ["pi", *(["--model", model] if model else []), "-e", str(EXTENSION)]


def env(hook_cmd, inbox=None):
    """What the extension reads: the hook command, shell-quoted, which harness's events to listen to, and a plain
    session's inbox folders (in, out); a role's are in its role_env."""
    return [f"MUSTER_HOOK={shlex.join(hook_cmd)}", "MUSTER_AGENT=pi", *inbox_env(inbox)]


def inbox_env(inbox):
    return [f"MUSTER_INBOX={inbox[0]}", f"MUSTER_OUTBOX={inbox[1]}"] if inbox else []
