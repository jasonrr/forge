"""core: the plumbing every muster module shares. Names of the files muster writes, the data paths, the one
subprocess seam (run, which tests replace) and kanban(), the environment, the board check, the chat that
muster pings and the notify+wake subscription, and save_json. No route logic lives here: the issue route is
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

# Names every module shares: the card file, the brief copy, the wait kind and the links comment.
CARD_FILE = "muster-card.json"
BRIEF_FILE = "muster-brief.md"
SETTINGS_FILE = "muster-settings.json"
CREATED_BY = "muster"
WAIT_KIND = "muster-wait"
PIN_FILE = "muster-pin"  # the proposal an approval request carried, for the bridge (bridge.write_pin)
LINKS_PREFIX = "muster links:"
API = 3  # surface API version, in every --json output (docs/decisions/2026-11-29-forge-muster-merge.md point 5)
# Hermes wakes the coordinator with a generic "[kanban] Task ... completed" turn whose only card-specific text is
# this summary's first line (gateway/kanban_watchers_notifier.py _fmt_completed): naming the skill there is what
# makes the woken agent review and record a recommendation instead of answering in prose.
REVIEW_CUE = config.prompt("design-review-cue")
PROVENANCE = "Made by muster (hermes muster). The card id and pane are the provenance; see the card comments."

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
    files its extension writes, never from its pane), SESSION_END (False when it registers no SessionEnd hook) and
    SESSION_CREDENTIAL (True when each write makes a session agent directory holding a credential, which pi.forget
    removes).
    No base class, as multiplexers/ and channels/."""
    if kind not in config.KINDS:
        raise config.ConfigError(f"muster: agent kind {kind!r} is not one of {', '.join(config.KINDS)}")
    return importlib.import_module(f"{__package__}.{kind}")


def ask_text(kind, hook):
    """A brief's "Asking the human" section: through the ask dialog muster answers, or, for an agent without one, by
    running `hook notification <<'MUSTER_QUESTION'` and waiting for the answer as its next prompt."""
    if adapter(kind).DIALOG:
        return config.prompt("ask-the-human", hook=hook)
    return config.prompt("ask-the-human-plain", hook=hook)


def operating_profile():
    """The Hermes profile muster runs as: the one its home names (a served profile's home in a multiplexed gateway or
    cron tick, `-p` or HERMES_HOME elsewhere), which is how a gateway names itself to its kanban notifier
    (gateway/run.py _active_profile_name), so a subscription stamped with it is one that gateway delivers. Outside
    Hermes (tests), `default`. The operating_profile setting only confirms it: config and state live in the profile
    that loaded muster, so any other name is refused, never routed to."""
    if config.standalone:
        return "default"
    try:
        from hermes_cli.profiles import get_active_profile_name, profile_exists
    except ImportError:
        running, profile_exists = "default", None
    else:
        running = get_active_profile_name()
    chosen = config.settings["operating_profile"]
    if not isinstance(chosen, str):
        raise config.ConfigError("muster: operating_profile must be a profile name, or empty for this profile")
    chosen = chosen.strip()
    if chosen and profile_exists and not profile_exists(chosen):
        raise config.ConfigError(f"muster: operating_profile {chosen!r} is not a Hermes profile")
    if chosen and chosen != running:
        raise config.ConfigError(f"muster: operating_profile is {chosen!r} but muster is running in profile "
                                 f"{running!r}; the setting checks the profile that runs muster and never moves it")
    return running


def hermes_cmd():
    """hermes, pinned with -p to muster's profile when that is a named one, so a hook or a human's `recover` reaches
    this profile's muster whatever HERMES_HOME or the sticky active profile says. `default` and a custom HERMES_HOME
    (no profile name to pin) stay bare, as before; the pane's HERMES_HOME carries them."""
    profile = operating_profile()
    if profile != "default":
        from hermes_cli.profiles import profile_exists  # operating_profile resolved it through Hermes

        if profile_exists(profile):
            return [config.hermes_bin(), "-p", profile]
    return [config.hermes_bin()]


def muster_cmd():
    """How this muster is called from a shell: `muster` standalone, `hermes [-p profile] muster` under Hermes."""
    return [config.muster_bin()] if config.standalone else [*hermes_cmd(), "muster"]


def hook_cmd():
    return [*muster_cmd(), "hook"]


def intake_dir():
    """One directory per intake card: launch.json (the launch record), launch.lock, prompt-seen.jsonl."""
    return config.data_dir() / "intake"


def worktrees_dir():
    """herdr's own worktree layout (<worktrees.directory>/<repo>/<branch-slug>); passed as --path so a
    launch knows its checkout before it exists."""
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


def hermes_home():
    """This profile's home: in a multiplexed gateway, the served profile's (a context-local override), not the
    host's os.environ one."""
    try:
        from hermes_constants import get_hermes_home
    except ImportError:
        return Path(os.environ["HERMES_HOME"])
    return get_hermes_home()


def board_db():
    """Where hermes keeps the board. Inside hermes, hermes says (profiles share one root; HERMES_KANBAN_DB pins it).
    Outside (tests): <kanban home>/kanban.db for `default`, else <kanban home>/kanban/boards/<board>/."""
    board = config.settings["board"]
    try:
        from hermes_cli.kanban_db import kanban_db_path
    except ImportError:
        pass
    else:
        return kanban_db_path(board)
    root = Path(os.environ.get("HERMES_KANBAN_HOME", "").strip() or hermes_home()).expanduser()
    return root / "kanban.db" if board == "default" else root / "kanban" / "boards" / board / "kanban.db"


SECRET = redact.GITHUB  # GitHub token shapes


def display(text, prose=False):
    """Agent-written text as a card shows it: each secret hidden and hidden characters made visible, in both backends.
    With Hermes: muster's secret pass (muster.redact), then as Hermes shows its own approval (prose=False) and clarify
    (prose=True) prompts (agent/redact.py redact_approval_display). Hermes hides its secrets before it makes hidden
    characters visible, so muster must not make them visible first. Without Hermes: redact.display. Forced: muster's
    cards reach a shared channel, so `security.redact_secrets: false` does not put a secret there."""
    try:
        from agent.redact import redact_approval_display
    except Exception:  # noqa: BLE001 - no Hermes, or a broken one: muster's own protection holds
        return redact.display(text, prose)
    return redact_approval_display(redact.secrets(text), force=True, prose=prose)


class CommandError(Exception):
    """A command exited non-zero; the message names the command and its exit code.

    stdout and stderr: the command's own output, redacted, for the verify path (sandbox.check writes them to
    verify.log, issue 364). The message does not hold stdout: it reaches card bodies and logs for every command."""

    def __init__(self, message="", stdout="", stderr=""):
        super().__init__(message)
        self.stdout, self.stderr = stdout, stderr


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


@contextlib.contextmanager
def limited(seconds):
    """Every run() and kanban() inside takes at most `seconds`, whatever its own timeout says."""
    token = LIMIT.set(seconds)
    try:
        yield
    finally:
        LIMIT.reset(token)


def run(argv, env=None, timeout=300, cwd=None):
    """Run one command and return its stdout. The only subprocess seam; tests replace it.
    `env` replaces the environment when given (the human's own gh login for a merge). `timeout`: seconds. `cwd`: the
    folder the command starts in (default: muster's own)."""
    # cron starts a tick every minute; a hung command must not let ticks pile up. Its own process group, stopped
    # whole on a timeout (or on muster's own exit): a sandbox wrapper killed alone leaves its child running, holding
    # its locks (srt's bash and uv, seen 2026-12-01), and the retry hangs on them.
    # Bytes, decoded below: what a command returns, and the text of its error, stay strict (a caller such as
    # release.read_log handles UnicodeDecodeError); only the output kept on a CommandError is decoded with "replace".
    timeout = min(timeout, LIMIT.get() or timeout)
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd,
                          start_new_session=True) as proc:
        try:
            out, err = proc.communicate(timeout=timeout)
        except BaseException as error:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if not isinstance(error, subprocess.TimeoutExpired):
                proc.wait()  # not communicate(): a grandchild that left the group (setsid) may hold the pipes for ever
                raise
            try:  # what it printed before it hung (issue 364): the group is dead, so the pipes close at once
                out, err = proc.communicate(timeout=KILLED_WAIT)
            except subprocess.TimeoutExpired:  # a grandchild that left the group (setsid) holds the pipes
                proc.wait()
                out, err = b"", b""
            raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: no answer in {timeout} s"),
                               stdout=SECRET.sub("[redacted]", decoded(out or b"", "replace")),
                               stderr=SECRET.sub("[redacted]", decoded(err or b"", "replace"))) from None
    if proc.returncode != 0:
        stderr = decoded(err)  # strict, as before: release.py's live check reports stderr that is not text
        stdout = decoded(out, "replace")  # a failed check's stdout is kept even when it holds a byte that is not text
        # Redacted here, where every CommandError is made: its text reaches card bodies and logs.
        detail = stderr.strip()
        if not detail and argv[0] == "orca":  # Orca prints its JSON error on stdout: keep it, for its error code
            detail = stdout.strip()[:2000]
        raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: exit {proc.returncode}\n{detail}"),
                           stdout=SECRET.sub("[redacted]", stdout), stderr=SECRET.sub("[redacted]", stderr))
    stdout, _ = decoded(out), decoded(err)  # both strict on success, as text=True decoded them
    return stdout


def kanban(*args, timeout=300):
    if config.standalone:
        from . import files_backend

        return files_backend.call(config.settings["board"], list(args))
    return run(["hermes", "kanban", "--board", config.settings["board"], *args], timeout=timeout)


def prepare_env():
    """Point every hermes call at the configured home, and find hermes, herdr, orca, hc, herdr-app and lsof under cron's bare PATH."""
    os.environ["HERMES_HOME"] = os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))
    os.environ["PATH"] = (f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/Applications/Orca.app/Contents/Resources/bin"
                          f":/usr/sbin:{os.environ.get('PATH', '')}")


def board_exists():
    """The kanban board must exist before the first tick: a missing board is a CommandError on every call."""
    if config.standalone:
        return  # the cards directory is made on first use
    board = config.settings["board"]
    try:
        boards = [b.get("slug") for b in json.loads(run(["hermes", "kanban", "boards", "list", "--json"]))]
    except (CommandError, ValueError, TypeError, AttributeError) as error:
        raise config.ConfigError(f"muster: cannot list kanban boards: {' '.join(str(error).split())}") from None
    if board not in boards:
        raise config.ConfigError(f"muster: kanban board {board!r} does not exist; "
                                 f"create it with `hermes kanban boards create`")


def telegram_home():
    """The human's Telegram DM chat id from $HERMES_HOME/.env. Only this one key is read; no value is ever printed."""
    for line in (hermes_home() / ".env").read_text().splitlines():
        if line.startswith("TELEGRAM_HOME_CHANNEL="):
            value = line.split("=", 1)[1].strip().strip("\"'")
            if value:
                return value
    raise LaunchError("TELEGRAM_HOME_CHANNEL is not set in $HERMES_HOME/.env")


def approver_entries(value):
    """notify_user_id's entries, stripped: one id, ids separated by commas ("42,43"), an int or a YAML list. A blank
    entry is kept, so validation can refuse it."""
    items = value if isinstance(value, list) else [] if value in (None, "") else str(value).split(",")
    return [str(v).strip() for v in items]


def approvers():
    """Who may answer a muster prompt: the configured ids in a chat (a group with no notify_user_id authorizes
    nobody); in the DM fallback, the DM's human, as only they are in it."""
    if not config.settings["notify_chat_id"]:
        return [notify_target()["user_id"]]
    return [i for i in approver_entries(config.settings["notify_user_id"]) if i]


def notify_target():
    """The notify target: the configured chat, or the channel's home (Telegram: the human's DM) when notify_chat_id
    is empty."""
    s = config.settings
    if config.standalone and not s["notify_chat_id"]:
        return {"chat_id": "local", "user_id": "local", "chat_type": "dm"}
    if s["notify_chat_id"]:
        # YAML parses an unquoted Telegram id as an int; argv needs strings.
        return {"chat_id": str(s["notify_chat_id"]), "user_id": ([*approvers(), str(s["notify_chat_id"])])[0],
                "chat_type": s["notify_chat_type"]}
    from . import channels  # channels imports config only; its modules import core

    chat = channels.get(s["notify_platform"]).home()  # Telegram: the human's DM; Slack has none and raises
    return {"chat_id": chat, "user_id": chat, "chat_type": "dm"}


def subscribe(card, run_card=None, mode="notify+wake"):
    """notify+wake: the gateway pings the human, then queues a fresh agent turn, for every card event (`wake`: the
    turn only, no ping). With the
    run's run card, in the run's topic when it has one: Hermes's notifier sends the ping and runs the wake in the
    subscription's thread, so the coordinator's commentary lands there too."""
    from . import conversation  # conversation imports core

    owner = operating_profile()  # the gateway that delivers and wakes; raises before anything is subscribed
    target = conversation.target(run_card) if run_card else {**notify_target(), "thread_id": None}
    thread = target.pop("thread_id")
    kanban("notify-subscribe", card, "--platform", config.settings["notify_platform"], "--chat-id", target["chat_id"],
           *(["--thread-id", thread] if thread else []), "--user-id", target["user_id"], "--chat-type",
           target["chat_type"], "--notifier-profile", owner, "--delivery-mode", mode)
    subs = json.loads(kanban("notify-list", card, "--json"))
    want = {**target, **({"thread_id": thread} if thread else {}), "notifier_profile": owner,
            "delivery_mode": mode}
    if not any(all(str(s.get(k)) == str(v) for k, v in want.items()) for s in subs):
        raise LaunchError(f"the {mode} subscription did not read back")
    if run_card:
        conversation.add_card(run_card, card)


def switch_mode(card, old, new):
    """Each of the card's `old` subscriptions in `new` delivery mode, in place: Hermes keeps one row per (card, platform,
    chat, thread), and a notify-subscribe naming only that key and the mode changes only the mode."""
    for sub in json.loads(kanban("notify-list", card, "--json")):
        if sub.get("delivery_mode") == old:
            kanban("notify-subscribe", card, "--platform", sub["platform"], "--chat-id", str(sub["chat_id"]),
                   *(["--thread-id", str(sub["thread_id"])] if sub.get("thread_id") else []), "--delivery-mode", new)


def gh_config_dir():
    """The bot's gh config dir, absolute: herdr --env is not shell-expanded."""
    return Path(config.settings["gh_config_dir"]).expanduser()


def save_json(path, data):
    """Write whole or not at all: a crash mid-write leaves the old file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as out:
        out.write(json.dumps(data))
        out.flush()
        os.fsync(out.fileno())  # else a power cut after the rename can leave an empty file
    os.replace(tmp, path)
