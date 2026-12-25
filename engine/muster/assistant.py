"""Private Pi-Bolt conversations keyed by "general" or a Sandboxed run card.

The info command returns availability, stable relay id and state without starting an agent.
Open reuses or resumes the relay; send, watch, cancel and unqueue use the existing relay commands.
Pi saves each scope's native sessions in assistant/chats/<scope>/sessions.
The extension gets its scope and per-relay socket from the launch environment.
"""

import json
import os
from pathlib import Path

from . import carries, config, core, relay, runs, settings, track

EXTENSION = Path(__file__).with_name("assistant.js")
SETUP = "Run Forge setup to install the private assistant and verify its provider login."


def paths(scope):
    overlay = config.home() / "assistant"
    return overlay / "bin/pi", overlay / "agent", overlay / "chats" / scope


def private(path):
    return (not path.is_symlink() and path.is_dir()
            and path.stat().st_uid == os.getuid() and not path.stat().st_mode & 0o077)


def availability(scope):
    """Read current settings without replacing the long-running server's configuration."""
    if not isinstance(scope, str) or (scope != "general" and not carries.ID.fullmatch(scope)):
        return relay.no("Choose general or a Sandboxed run card.")
    if scope != "general":
        try:
            run = runs.load(scope)
        except (OSError, ValueError):
            return relay.no("That Sandboxed run could not be read.")
        if not isinstance(run, dict):
            return relay.no("That Sandboxed run could not be read.")
        if track.is_ours(run):
            return relay.no("Full access runs use their existing chat.")
    try:
        _, _, values = settings.read(config.home() / "config.toml")
        if not values.get("assistant_enabled"):
            return relay.no("The Forge assistant is disabled in Settings.")
        binary, agent, _ = paths(scope)
        if not binary.is_file() or not os.access(binary, os.X_OK) or not private(agent):
            return relay.no(SETUP)
    except (OSError, ValueError, config.ConfigError) as error:
        return relay.no(f"Assistant settings are unavailable: {error}")
    return {"ok": True, "scope": scope, "id": f"assistant-{scope}",
            "model": values["assistant_model"], "access": values.get("assistant_access", [])}


def info(scope):
    """Report availability and the current relay state without starting a chat."""
    details = availability(scope)
    if not details["ok"]:
        return details
    entry = relay.registry(details["id"]) or {}
    if entry.get("assistant_scope") != scope:
        entry = {}
    state = entry.get("state") if entry and track.alive(entry.get("pid"), entry.get("started")) else "gone"
    return {**details, "state": state, "seq": entry.get("seq", 0), "why": entry.get("why")}


def open_chat(scope):
    details = availability(scope)
    if not details["ok"]:
        return details
    try:
        answer = relay.call({"op": "assistant_open", "scope": scope}, timeout=75)
    except (OSError, core.CommandError) as error:
        return relay.no(str(error))
    if answer.get("why") == "no such relay":
        return relay.no("Restart the muster server to enable Forge Assistant.")
    return answer


def launch_args(scope, model):
    binary, _, cwd = paths(scope)
    argv = [str(binary), "--mode", "acp", "--no-builtin-tools", "-ne", "--no-mcp", "-nc", "-ns", "-np",
            "--no-approve", "--no-themes", "--offline", "--model", model, "--session-dir", str(cwd / "sessions")]
    if EXTENSION.is_file():
        argv += ["-e", str(EXTENSION)]
    return argv


def environment(scope, id):
    _, agent, _ = paths(scope)
    return {"PATH": os.defpath, "HOME": str(agent), "PI_CODING_AGENT_DIR": str(agent), "MUSTER_RELAY": id,
            "FORGE_ASSISTANT_SCOPE": scope, "FORGE_ASSISTANT_SOCKET": str(relay.sockets() / (id + ".sock"))}


def changed(scope, model):
    current = availability(scope)
    if not current["ok"]:
        return current["why"]
    if current["model"] != model:
        return "The assistant model changed. Open the chat again to use the model in Settings."
    return None


def tool(scope, request):
    """Dispatch a call from the Forge Assistant extension."""
    return relay.no("Forge Assistant tools are unavailable.")


def main(args):
    answer = info(args.scope) if args.assistant_command == "info" else open_chat(args.scope)
    print(json.dumps(answer))
    return 0 if answer["ok"] else 1
