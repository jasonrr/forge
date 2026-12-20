"""omp (oh-my-pi): pi's extension API, so pi's extension and adapter under omp's own program name. omp's default
approval mode is already yolo, so it never asks (measured 2026-11-29, omp 19.3).

A role is shut in as pi's is (muster/pi.py), with omp's own differences, each measured on omp 19.3: its config root
(PI_CONFIG_DIR, relative to the home folder: config_dir) and agent directory are the session's; a new config root
opens a setup wizard the multiplexer reports as idle, and project MCP files run even with --no-extensions, so the session's
config.yml turns both off; omp reads its native addon from ~/.omp/natives; and it sends model calls through PI_PROXY
only, so the lock's proxy (srt's HTTPS_PROXY, new at each start) is copied into it (multiplexers.SH_WRAPPER).

Its one credential, for the model's provider, is one entry imported into the session's own new store outside the lock
(carry): a login's short-lived access token with no refresh token when the user's store has a login for it, else its
API key. The user's own store is encrypted with a Keychain key an omp inside the lock cannot reach; the session's new
store is readable inside it (measured 2026-11-30: anthropic, cursor and openai-codex logins, an openrouter key).
Since omp 19.4.1 auto-encrypts fresh stores with the OS vault, session import and role launch explicitly disable
encryption for that staged credential only; the operator's store and its vault key are untouched.
"""

import json
import os
import shlex
import shutil
import time
from pathlib import Path

from . import agent_inbox, core, multiplexers, pi
from .pi import DIALOG, EXTENSION, PROVIDER_MODELS, expires  # noqa: F401 - part of the adapter contract (core.adapter)

NAME = "omp"
# omp 19.3 --help, "Built-in Tools". No find (it needs a judge model), task, eval, ask, web_search, lsp or debug.
EDITS = "read,bash,edit,write,grep,glob"
TOOLS = {"role-coder": EDITS, "role-planner": EDITS}
OTHER_TOOLS = "read,bash,write,grep,glob"
OWN_MODEL_NAMES = False
ENV_FILE = False
LOST = None  # no screen line of its own for a lost connection
ROLE_MULTIPLEXERS = ("herdr-core", "orca", "herdr")  # the multiplexers a role can start on; None: every multiplexer
EVENT_FILES = True  # True: a role's hook events arrive as files (events.drain), never from its pane
SESSION_CREDENTIAL = True  # True: each write makes a session agent directory holding a credential (pi.forget)
# --no-tools would be tighter but omp refuses it with -e (measured). --auto-approve: a repo's own approval mode never
# makes the role wait. Measured with these and CONFIG: a worktree's .omp/hooks, .omp/extensions, .omp/settings.json
# extensions, .omp/mcp.json, .claude/mcp.json, .cursor/mcp.json, .vscode/mcp.json and .mcp.json ran nothing.
OFF = ["--no-extensions", "--no-skills", "--no-rules", "--no-lsp", "--auto-approve"]
CONFIG = "startup:\n  setupWizard: false\n  checkUpdate: false\nmcp:\n  enableProjectConfig: false\n"
OMP_TIMEOUT = 20  # seconds, for each omp command of a start: a Keychain prompt nobody answers must not hold it 300 s
MIN_LEFT = 10 * 60  # seconds a login's access token must still have at a start
# The fields of a login a role's omp may get, each only when present; "refresh" is added empty. Never refreshExpires,
# never anything not listed: a new field omp adds stays outside until someone reads what it holds.
LOGIN_FIELDS = ("type", "access", "expires", "accountId", "email", "orgId", "orgName", "scope", "authorizedAt",
                "projectId", "enterpriseUrl")


def agent_dir(settings):
    """A session's own omp config root (PI_CONFIG_DIR), beside its settings file: settings-3.json -> omp-3. Its agent
    directory (PI_CODING_AGENT_DIR) is agent/ in it."""
    return pi.agent_dir(settings).with_name(pi.agent_dir(settings).name.replace("pi-agent", "omp", 1))


def config_dir(root):
    """PI_CONFIG_DIR for a session's config root, for every omp that gets it: omp joins the value under the home folder
    even when it is absolute (path.join(os.homedir(), it)), so an absolute path would leave logs in
    $HOME/<that path> (measured, omp 19.3). PI_CODING_AGENT_DIR is taken as it is."""
    return os.path.relpath(root, Path.home())


def role_env(cache, settings, codex_home=None):
    """An omp role pane's own pairs (adhoc.role_env): TMPDIR inside the run's cache, MUSTER_EVENTS, where the extension
    writes each hook event (events.drain), PI_CONFIG_DIR relative to the home folder (config_dir) and the session's
    own agent directory (agent_dir of its settings file)."""
    # srt, which runs this pane, replaces TMPDIR with $CLAUDE_CODE_TMPDIR, else /tmp/claude (see sandbox.env)
    return [f"TMPDIR={cache / 'tmp'}", f"CLAUDE_CODE_TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}",
            f"PI_CONFIG_DIR={config_dir(agent_dir(settings))}", f"PI_CODING_AGENT_DIR={agent_dir(settings) / 'agent'}",
            "OMP_AUTH_ENCRYPT=false",
            *agent_inbox.env(agent_inbox.paths(settings, NAME))]


def exe():
    return pi.harness(NAME, node=False)[0]


def omp_run(args, env=None):
    """The stdout of one omp command. A failure names the command and its exit status only, never what omp printed:
    an import error could echo the token, and core.SECRET masks only GitHub's shapes."""
    try:
        return core.run([exe(), *args], env=env, timeout=OMP_TIMEOUT)
    except core.CommandError as error:
        status = str(error).splitlines()[0].rsplit(": ", 1)[-1]  # "exit 3" or "no answer in 20 s": muster's own words
        raise core.LaunchError(f"omp {' '.join(args[:2])} failed ({status}), so this role has no credential") from None


def export(env=None):
    """What one `omp auth export` lists: the user's own store (env None, their own environment), or a session's
    (session_env)."""
    out = omp_run(["auth", "export"], env)
    try:
        listed = json.loads(out).get("credentials", [])
        if not isinstance(listed, list):
            raise ValueError
    except (ValueError, AttributeError):
        raise core.LaunchError("omp auth export printed no export, so this role has no credential") from None
    return listed


def credentials():
    """{provider: export entry} of the user's omp store, from one export: the provider's login with the latest
    expires when it has one, else its first API key."""
    found = {}
    for entry in export():
        name = entry.get("provider") if isinstance(entry, dict) else None
        cred = entry.get("credential") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not isinstance(cred, dict):
            continue
        held = found.get(name, {}).get("credential", {})
        if cred.get("type") == "oauth":
            if held.get("type") != "oauth" or expires(cred) > expires(held):
                found[name] = entry
        elif cred.get("type") == "api_key" and isinstance(cred.get("key"), str) and cred["key"] and name not in found:
            found[name] = entry
    return found


def session_env(root):
    """The environment of an omp command on a session's own store. Cut test: `omp auth import` run on the user's own
    store would replace their login with one that has no refresh token, so they would be signed out when it expires.
    So the import (carry) runs only with this, both variables pointed at the session's folders, and no profile: with
    OMP_PROFILE or PI_PROFILE set omp ignores PI_CODING_AGENT_DIR and writes under $HOME (measured, omp 19.3).
    The staged store must also stay readable without the operator's OS vault (omp 19.4.1+)."""
    kept = {k: v for k, v in os.environ.items() if k not in ("OMP_PROFILE", "PI_PROFILE")}
    return {**kept, "PI_CONFIG_DIR": config_dir(root), "PI_CODING_AGENT_DIR": str(root / "agent"),
            "OMP_AUTH_ENCRYPT": "false"}


def carried(entry):
    """What of one export entry goes into a session's store: an API key as {type, key}; a login rebuilt from
    LOGIN_FIELDS with an empty refresh. Built, never copied."""
    cred = entry["credential"]
    if cred["type"] == "api_key":
        return {"provider": entry["provider"], "credential": {"type": "api_key", "key": cred["key"]}}
    return {"provider": entry["provider"],
            "credential": {**{k: cred[k] for k in LOGIN_FIELDS if k in cred}, "refresh": ""}}


def carry(root, head, entry):
    """The provider's one credential into the session's own store, outside the lock. A login is renewed first: `omp
    token` (omp renews the access token in the user's own store when it has run out, and with --force-refresh, given
    when under MIN_LEFT is left, while it is still valid; its output is discarded), then the login with the latest
    expires from a new export, refused with under MIN_LEFT left. The entry (carried) is refused if the login's refresh
    token appears anywhere in it, written to a 0600 file in the session's folder, imported (only into a store whose
    export lists nothing, only with session_env), and the file removed.

    Cut test: without it a person whose omp holds only logins cannot start a run with omp at all. What goes inside the lock
    is an access token that expires (measured 2026-11-30: anthropic 8 h, openai-codex about 9 days, cursor about 59
    days) and no refresh token, so the agent can never renew it. A turn that outlives it fails; nothing refreshes it."""
    if entry["credential"]["type"] == "oauth":
        short = expires(entry["credential"]) - time.time() < MIN_LEFT
        omp_run(["token", head, *(["--force-refresh"] if short else [])])
        entry = credentials().get(head)
        if not entry or entry["credential"]["type"] != "oauth":
            raise core.LaunchError(f"omp's store no longer holds a {head} login: start again")
        if expires(entry["credential"]) - time.time() < MIN_LEFT:
            raise core.LaunchError(f"omp's {head} login runs out in less than {MIN_LEFT // 60} minutes even after "
                                   f"omp token renewed it: run omp and log in to {head} again (/login), then start again")
    text = json.dumps({"version": 1, "credentials": [carried(entry)]})
    refresh = entry["credential"].get("refresh")
    if isinstance(refresh, str) and refresh and refresh in text:
        raise core.LaunchError(f"omp's {head} login would carry its refresh token into the role: refused")
    if export(session_env(root)):
        raise core.LaunchError(f"{root} already holds omp credentials: a credential is imported only into a new "
                               f"session's store. Start again")
    file = root / "import.json"
    try:
        pi.secret(file, text)
        omp_run(["auth", "import", str(file)], session_env(root))
    finally:
        file.unlink(missing_ok=True)


def check_role(models, clone, base):
    """Refuses, before any card or worktree, what an omp role cannot start with (write checks again at each start)."""
    pi.domains()  # first: no credential is read for a role that cannot reach its model
    pi.harness(NAME, node=False)
    found = credentials()  # one export for the whole check
    for model in models:
        pi.need_credential(NAME, model, found)
    return None


def write(hook_cmd, settings, contract=None, cwd=None):
    """A role: the checks, then the session's folder, then everything else; any failure after the folder exists
    removes the whole folder, credential and all, and re-raises. A session whose agent still runs keeps what it has
    (pi.in_use)."""
    if contract is None or pi.in_use(agent_dir(settings), settings):
        return
    pi.domains()
    path, reads = pi.harness(NAME, node=False)
    found = credentials()
    head = pi.need_credential(NAME, contract["model"], found)
    root = pi.fresh(NAME, contract, agent_dir(settings))
    try:
        os.mkdir(root / "agent", 0o700)
        pi.secret(root / "agent" / "config.yml", CONFIG)  # first: the import reads the config the role's omp reads
        carry(root, head, found[head])
        pi.save_role(settings, contract, root, [*reads, str(Path.home() / ".omp" / "natives")],
                     ["/bin/sh", "-c", multiplexers.SH_WRAPPER, path, *OFF], TOOLS.get(contract["prompt"], OTHER_TOOLS))
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise


def command(model, hook_cmd, settings, tools=None, cwd=None):
    if tools is not None:
        return pi.command(model, hook_cmd, settings, tools)
    return ["omp", *(["--model", model] if model else []), "-e", str(EXTENSION)]


def env(hook_cmd, inbox=None):
    return [f"MUSTER_HOOK={shlex.join(hook_cmd)}", "MUSTER_AGENT=omp", *agent_inbox.env(inbox)]
