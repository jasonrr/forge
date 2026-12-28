"""core: the plumbing every muster module shares. Names of the files muster writes, the data paths, the one
subprocess seam (run, which tests replace), the environment, and save_json. No route logic lives here: the issue route is
muster.intake, the ad-hoc route muster.adhoc, the launch engine both use muster.launcher, and every run's
event delivery muster.runs.
"""

import contextlib
import contextvars
import importlib
import json
import locale
import os
import signal
import subprocess
import time
from pathlib import Path

from . import config, redact

# Names every module shares: the card file, the brief copy and the wait kind.
CARD_FILE = "muster-card.json"
SETTINGS_FILE = "muster-settings.json"
WAIT_KIND = "muster-wait"
PIN_FILE = "muster-pin"  # the proposal an approval request carried, for the bridge (bridge.write_pin)
API = 3  # surface API version, in every --json output (docs/decisions/2026-11-29-forge-muster-merge.md point 5)

def kind_of(rec):
    """The agent kind a launch record was planned with; a record from before agent kinds is Claude's."""
    return (rec or {}).get("kind") or "claude"


def adapter(kind):
    """An agent kind's adapter, the module muster/<kind>.py (config.KINDS). Each has NAME (the agent's name in
    messages), DIALOG (True when it asks through dialogs muster answers), write(hook_cmd, settings, contract=None, cwd=None)
    (its files; cwd is the run's worktree, which a Codex role requires), command(model, hook_cmd, settings, tools=None,
    cwd=None) (the whole command line; cwd is the run's worktree), env(hook_cmd) (extra NAME=value pairs for the pane),
    PROVIDER_MODELS (True when a role's model is provider/model), OWN_MODEL_NAMES (True when haiku,
    sonnet and opus are its own model names), ENV_FILE (True when its shell commands source CLAUDE_ENV_FILE), LOST (the
    regex of its screen line for a lost connection, else None), check_role(models, clone, base) (refuses, before any
    card or worktree, what a role of this kind cannot start with; models: the mapped model names the run can reach;
    returns the Codex home a Codex role keeps, else None)
    and role_env(cache, settings, codex_home=None) (the kind's own pairs for a role pane: cache is the run's cache
    folder, settings the session's settings file, codex_home the run's saved Codex home or None), ROLE_MULTIPLEXERS (the multiplexers
    a role of this kind can start on, or None for every multiplexer), EVENT_FILES (True when a role's hook events arrive as
    files its extension writes, never from its pane) and
    SESSION_CREDENTIAL (True when each write makes a session agent directory holding a credential, which pi.forget
    removes).
    No base class, as multiplexers/."""
    if kind not in config.KINDS:
        raise config.ConfigError(f"muster: agent kind {kind!r} is not one of {', '.join(config.KINDS)}")
    return importlib.import_module(f"{__package__}.{kind}")


def muster_cmd():
    """How this muster is called from a shell."""
    return [config.muster_bin()]


def hook_cmd():
    return [*muster_cmd(), "hook"]


def agent_calling():
    """Whether an agent runs this command: a Sandboxed pane (MUSTER_PANE) or a relay's agent (MUSTER_RELAY)."""
    return bool(os.environ.get("MUSTER_PANE") or os.environ.get("MUSTER_RELAY"))


def intake_dir():
    """One directory per intake card: launch.json (the launch record), launch.lock, prompt-seen.jsonl."""
    return config.data_dir() / "intake"


def worktrees_dir():
    """The folder of the worktrees setting; a checkout goes in <folder>/<repo>/<branch-slug>."""
    return Path(config.settings["worktrees"]).expanduser().resolve()


def log_path(name):
    return config.data_dir() / "logs" / f"{name}.log"


def log(name, line):
    """One timestamped line, whitespace folded, in <data dir>/logs/<name>.log."""
    path = log_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as out:
        out.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {' '.join(str(line).split())}\n")


def lock_path(name):
    """<data dir>/logs/<name>.lock: one tick, one cleanup at a time."""
    return config.data_dir() / "logs" / f"{name}.lock"


SECRET = redact.GITHUB  # GitHub token shapes


def display(text, prose=False):
    """Agent-written text as a card shows it: each secret hidden and hidden characters made visible (muster.redact)."""
    return redact.display(text, prose)


class CommandError(Exception):
    """A command exited non-zero; the message names the command and its exit code.

    stdout and stderr: the command's own output, redacted, for the verify path (sandbox.check writes them to
    verify.log, issue 364). The message does not hold stdout: it reaches card bodies and logs for every command."""

    def __init__(self, message="", stdout="", stderr=""):
        super().__init__(message)
        self.stdout, self.stderr = stdout, stderr


class CommandTimeout(CommandError):
    """The command ran out of time, possibly before it started."""


class LaunchError(Exception):
    """A launch precondition or readback failed; the message says which."""


# Seconds to read a timed-out command's output after its group is killed.
KILLED_WAIT = 2


def decoded(data, errors="strict"):
    """A command's output bytes as text=True gives them: the locale's encoding (UTF-8), universal newlines.
    errors="replace" puts U+FFFD in place of a byte that is not text: a kill can cut a character in two (issue 364)."""
    text = data.decode(locale.getpreferredencoding(False), errors)
    return text.replace("\r\n", "\n").replace("\r", "\n")


LIMIT = contextvars.ContextVar("limit", default=None)  # seconds every outside call may take, while set
DEADLINE = contextvars.ContextVar("deadline", default=None)  # absolute monotonic bound, including timeout cleanup


@contextlib.contextmanager
def limited(seconds=None, *, deadline=None):
    """Cap every run() by seconds and, if specified, the remaining monotonic deadline."""
    inherited = DEADLINE.get()
    token = LIMIT.set(seconds if seconds is not None else LIMIT.get())
    bound = DEADLINE.set(min(inherited, deadline) if inherited is not None and deadline is not None
                         else deadline if deadline is not None else inherited)
    try:
        yield
    finally:
        DEADLINE.reset(bound)
        LIMIT.reset(token)


def run(argv, env=None, timeout=300, cwd=None, *, keep_newlines=False, result=None):
    """Run one command and return its stdout. The only subprocess seam; tests replace it.
    `env` replaces the environment when given (the human's own gh login for a merge). `timeout`: seconds. `cwd`: the
    folder the command starts in (default: muster's own). keep_newlines preserves CR in successful stdout."""
    # cron starts a tick every minute; a hung command must not let ticks pile up. Its own process group, stopped
    # whole on a timeout (or on muster's own exit): a sandbox wrapper killed alone leaves its child running, holding
    # its locks (srt's bash and uv, seen 2026-12-01), and the retry hangs on them.
    # Bytes, decoded below: what a command returns, and the text of its error, stay strict (a caller such as
    # release.read_log handles UnicodeDecodeError); only the output kept on a CommandError is decoded with "replace".
    if result is not None:
        result.pop("returncode", None)
    timeout = min(timeout, LIMIT.get() or timeout)
    if (deadline := DEADLINE.get()) is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise CommandTimeout("Command deadline reached")
        timeout = min(timeout, remaining)
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd,
                          start_new_session=True) as proc:
        try:
            out, err = proc.communicate(timeout=timeout)
        except BaseException as error:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # macOS: EPERM when only dead, unreaped processes are left
                pass
            if not isinstance(error, subprocess.TimeoutExpired):
                proc.wait()  # not communicate(): a grandchild that left the group (setsid) may hold the pipes for ever
                raise
            try:  # what it printed before it hung (issue 364): the group is dead, so the pipes close at once
                cleanup = KILLED_WAIT if deadline is None else min(KILLED_WAIT, max(0, deadline - time.monotonic()))
                out, err = proc.communicate(timeout=cleanup)
            except subprocess.TimeoutExpired:  # a grandchild that left the group (setsid) holds the pipes
                proc.wait()
                out, err = b"", b""
            raise CommandTimeout(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: no answer in {timeout} s"),
                                 stdout=SECRET.sub("[redacted]", decoded(out or b"", "replace")),
                                 stderr=SECRET.sub("[redacted]", decoded(err or b"", "replace"))) from None
    if result is not None:
        result["returncode"] = proc.returncode
    if proc.returncode != 0:
        stderr = decoded(err)  # strict, as before: release.py's live check reports stderr that is not text
        stdout = decoded(out, "replace")  # a failed check's stdout is kept even when it holds a byte that is not text
        # Redacted here, where every CommandError is made: its text reaches card bodies and logs.
        detail = stderr.strip()
        if not detail and argv[0] == "orca":  # Orca prints its JSON error on stdout: keep it, for its error code
            detail = stdout.strip()[:2000]
        raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: exit {proc.returncode}\n{detail}"),
                           stdout=SECRET.sub("[redacted]", stdout), stderr=SECRET.sub("[redacted]", stderr))
    stdout = out.decode(locale.getpreferredencoding(False)) if keep_newlines else decoded(out)
    decoded(err)  # both strict on success, as text=True decoded them
    return stdout


def prepare_env():
    """Find herdr, orca, hc, herdr-app and lsof under cron's bare PATH."""
    os.environ["PATH"] = (f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/Applications/Orca.app/Contents/Resources/bin"
                          f":/usr/sbin:{os.environ.get('PATH', '')}")


def gh_config_dir():
    """The bot's gh config dir, absolute: herdr --env is not shell-expanded."""
    return Path(config.settings["gh_config_dir"]).expanduser()


def save_json(path, data):
    """Write whole or not at all: a crash mid-write leaves the old file."""
    save_text(path, json.dumps(data))


def save_text(path, text):
    """save_json's write, for a file that is not one JSON value."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())  # else a power cut after the rename can leave an empty file
    os.replace(tmp, path)
