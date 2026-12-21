import json
import re
import shlex
from pathlib import Path

from . import agent_inbox, sandbox

NAME = "Claude"
INBOX = Path(__file__).parent / "claude_inbox"  # the inbox reader, a plugin folder (--plugin-dir)
DIALOG = True  # AskUserQuestion and permission dialogs, answered by bridge.py
PROVIDER_MODELS = False  # a role's model is the name as it is
OWN_MODEL_NAMES = True  # haiku, sonnet and opus are its own model names (roles.mapped_model)
ENV_FILE = True  # its shell commands source CLAUDE_ENV_FILE, so env.sh puts the worktree's tools first on PATH
# Claude Code's own line for a stalled connection, as a pattern its source text does not match (a session that prints
# this file must not look lost). Seen live 2026-12-01 (2.1.333): about 20 s after the stream stops, while the multiplexer
# still shows the session working.
LOST = re.compile(r"^[^\w\s●⎿] Waiting for API response · will retry in \d", re.M)
ROLE_MULTIPLEXERS = None  # the multiplexers a role can start on; None: every multiplexer
EVENT_FILES = False  # True: a role's hook events arrive as files (events.drain), never from its pane
SESSION_CREDENTIAL = False
# Claude Code notification_type values that mean a dialog waits on a person. Not idle_prompt: Claude
# sends it while background work runs and after the job is done (F11).
ASK_NOTIFICATIONS = "permission_prompt|elicitation_dialog|elicitation_url_dialog|worker_permission_prompt"


def role_env(cache, settings, codex_home=None):
    """A Claude role pane's own pairs (adhoc.role_env): its inbox folders, which the reader (INBOX) reads in the claude
    process, outside the wall."""
    return agent_inbox.env(agent_inbox.paths(settings, "claude"))


def check_role(models, clone, base):
    """A Claude role has no checks of its own before it starts."""
    return None


def hook_settings(hook_cmd: list[str]) -> dict:
    """Claude Code settings.json: every hook runs `<hook_cmd> <event>`. Same eight hooks for issue and ad-hoc runs."""
    def hook(event, matcher=None):
        # A short timeout: a hook waits on git and gh, and a killed one's saved event is delivered by the flush.
        h = {"hooks": [{"type": "command", "command": " ".join(shlex.quote(a) for a in [*hook_cmd, event]), "timeout": 30}]}
        if matcher:
            h["matcher"] = matcher
        return [h]
    # PostToolUseFailure too: a rejected AskUserQuestion gets no PostToolUse, and its wait
    # would otherwise stay open and swallow the corrected question.
    return {"hooks": {
        "Notification": hook("notification", ASK_NOTIFICATIONS),
        "PreToolUse": hook("notification", "AskUserQuestion"),
        "UserPromptSubmit": hook("prompt"), "PostToolUse": hook("prompt"), "PostToolUseFailure": hook("prompt"),
        "SessionEnd": hook("session-end"), "Stop": hook("stop"),
        # Waits for a person's answer to a dialog, up to a day (bridge.wait). Claude Code reads exit 2 as a
        # deny, and argparse exits 2 on a usage error, so any failure exits 0 and leaves the dialog to decide.
        "PermissionRequest": [{"hooks": [{"type": "command", "timeout": 86400, "command":
            " ".join(shlex.quote(a) for a in [*hook_cmd, "permission"]) + " || exit 0"}]}],
    }}


ALWAYS_DENIED = ["WebFetch", "WebSearch", "Agent", "NotebookEdit"]


def role_settings(hook_cmd: list[str], contract: dict) -> dict:
    """hook_settings plus a role's wall (roles.resolve). Three layers, because each covers what the others miss:
    the sandbox walls shell commands; the permission rules wall Read, Grep, Glob, Edit and Write, which the sandbox
    does not see; --tools (launch_args) removes every tool the role does not have.

    Only path rules are allowed. A bare "Grep" or "Glob" in allow lets them read any file on disk (measured
    2026-11-28); Read(<path>) rules already cover both inside the path. A rule's absolute path is written
    `/` + path, hence the two slashes. Bash is the one bare rule: the sandbox above confines every command (it fails
    closed and allows none unsandboxed), and without the rule Claude Code's command check refuses harmless lines in
    dontAsk (28 of 47 role sessions, 2026-11-29).
    """
    settings = hook_settings(hook_cmd)
    # The file and network rules are the shared profile's, so a fix there reaches Claude's roles too.
    settings["sandbox"] = {
        "enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False, "autoAllowBashIfSandboxed": True,
        **sandbox.profile(contract),
    }
    writing = bool({"Edit", "Write"} & set(contract["tools"]))
    edits = contract["writes"] if writing else []
    # A locked path is denied to the Edit and Write tools too (an Edit rule covers both): the sandbox's denyWrite
    # stops shell commands only. Deny wins over allow.
    locked = [rule for p in contract["locked"] for rule in (f"Edit(/{p})", f"Edit(/{p}/**)")]
    settings["permissions"] = {
        "allow": [f"Read(/{p}/**)" for p in contract["reads"]] + [f"Edit(/{p}/**)" for p in edits] + ["Bash"],
        # A role with neither file tool has both denied outright. One with either gets no bare deny: an Edit rule
        # covers Write too, and --tools already removes the tool it lacks.
        "deny": ALWAYS_DENIED + ([] if writing else ["Edit", "Write"]) + locked,
        # A role cannot ask: anything that would wait on a dialog is refused, whatever the mode (Claude Code 2.1.319+).
        "denyInsteadOfPrompting": True,
    }
    # No CLAUDE_CODE_SUBPROCESS_ENV_SCRUB: it forces the permission mode back to default, so an interactive pane
    # prompts and pages the human, and the Bash tool lost GIT_CONFIG_GLOBAL (seen live, Claude Code 2.1.332).
    return settings


def launch_args(model: str, settings_path: Path, tools: list[str] | None = None) -> list[str]:
    """tools: a role's tool list. Then nothing asks (dontAsk refuses what no rule allows), no user or project
    settings load (they could widen the wall) and no MCP server starts (they run outside the sandbox)."""
    reader = ["--plugin-dir", str(INBOX)]
    if tools is None:
        return ["--model", model, "--permission-mode", "auto", "--settings", str(settings_path), *reader]
    return ["--model", model, "--permission-mode", "dontAsk", "--settings", str(settings_path),
            "--setting-sources", "", "--strict-mcp-config", "--tools", ",".join(tools), *reader]


def write(hook_cmd: list[str], settings, contract: dict | None = None, cwd=None) -> None:
    """The pane's settings file: muster's hooks, plus a role's wall when contract is given. A role session whose
    settings file is new starts with an empty outbox (agent_inbox.paths fresh, as pi.write): the reader writes there
    outside the wall, so nothing another process left there may stay (a link where ready.json.tmp goes)."""
    if contract is not None:
        agent_inbox.paths(settings, "claude", fresh=not Path(settings).exists())
    chosen = role_settings(hook_cmd, contract) if contract is not None else hook_settings(hook_cmd)
    Path(settings).write_text(json.dumps(chosen, indent=2))


def command(model: str, hook_cmd: list[str], settings, tools: list[str] | None = None, cwd=None) -> list[str]:
    """The whole command line. No model: opus, as before agent kinds. The hooks are in the settings file."""
    return ["claude", *launch_args(model or "opus", settings, tools)]


def env(hook_cmd: list[str], inbox=None) -> list[str]:
    """A plain session's inbox folders (in, out); a role's are in its role_env. The hooks travel in the settings file."""
    return agent_inbox.env(inbox)


def ignore(event: str, payload: dict) -> bool:
    """A session-end with reason 'clear' is not an end; the agent keeps working."""
    return event == "session-end" and payload.get("reason") == "clear"


# An agent of a kind with no ask dialog may run an ask command from its shell, and this still filters it. It is on any
# line of the command: `<muster> hook [--card <card>] notification`, then a here-document, redirect, a pipe, a
# separator or the end. Not a word of it inside a quoted message, a search for it, or another hook command.
ASKED_BY_SHELL = re.compile(r"\bmuster['\"]?\s+hook(?:\s+--card\s+\S+)?\s+notification\s*(?:$|\d*[<>]|[|;&])")
# A here-document's text is data (a question, a file being written), so an ask it names is not run. Group 1 is the
# rest of the line that opens it: still a command. The first two lines of the pattern step over what can hold a `<<`
# that opens none: an escape, quoted text, a comment, a sum, a `<<<`. Quoted text with a here-document inside it,
# "$(cat <<'EOF', is not stepped over, so the `)"` that ends it is. With no end word there is no match and the text
# is kept: a wrong ask only keeps a wait open, a missed one loses a question.
HERE_DOCUMENT = re.compile(r"""
    \\. | '[^']*' | "(?:\\[\s\S]|\$(?!\([^()"']*<<)|[^"\\$])*" | ^[ \t]*\)"
    | (?<!\S)\#.* | \(\(.*?\)\) | <<<
    | (<<-?[ \t]*(['"]?)\\?(\w+)\2(?![^\s;&|<>)]).*)\n(?:.*\n)*?\t*\3$""", re.M | re.X)


def payload(event: str, raw: str) -> dict:
    """A hook's stdin: Claude Code's JSON object. For a notification, anything else is the agent's own question in
    plain text (an agent of a kind with no ask dialog may run `$hook notification <<'MUSTER_QUESTION'` from its shell), so
    it becomes the message claude.detail reads."""
    try:
        value = json.loads(raw or "{}")
    except ValueError:
        value = None
    if isinstance(value, dict):
        return value
    return {"message": raw.strip()} if event == "notification" and raw.strip() else {}


def asked_by_shell(event: str, payload: dict) -> bool:
    """The tool result of the agent's own ask command: as a `prompt` it would close the wait that command just
    opened. The handlers drop it only for a kind whose adapter has DIALOG False: a Claude run never asks so."""
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if event != "prompt" or payload.get("hook_event_name") not in ("PostToolUse", "PostToolUseFailure") \
            or not isinstance(command, str):
        return False
    commands = HERE_DOCUMENT.sub(lambda found: found[1] or found[0], command)  # what was only stepped over stays
    return any(ASKED_BY_SHELL.search(line) for line in commands.split("\n"))


def detail(payload: dict) -> str:
    """The message, or an AskUserQuestion's first question; whitespace-normalized."""
    try:
        asked = payload["tool_input"]["questions"][0]["question"]
    except (KeyError, IndexError, TypeError):
        asked = ""
    return " ".join(str(payload.get("message") or asked).split())


APPROVAL = "Approval"  # the question header that marks a design-approval request


def ask(payload: dict) -> list | None:
    """An AskUserQuestion's questions (each a dict: question, options, ...), as the agent wrote them."""
    if payload.get("tool_name") != "AskUserQuestion":
        return None
    tool_input = payload.get("tool_input")
    questions = tool_input.get("questions") if isinstance(tool_input, dict) else None
    if not isinstance(questions, list):
        return None
    return [q for q in questions if isinstance(q, dict)] or None


def approval(payload: dict) -> bool:
    """An AskUserQuestion the agent marked as a design-approval request: a question headed `Approval`."""
    return any(q.get("header") == APPROVAL for q in ask(payload) or [])


