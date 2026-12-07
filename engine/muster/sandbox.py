"""sandbox: run one command inside a role's wall with Anthropic's sandbox-runtime (`srt`, macOS Seatbelt).

Muster uses it for every command that executes what an agent wrote (a run's verify command) and for a repo's
role_prepare command. The pane's own shell commands are walled by Claude Code's sandbox settings (claude.role_settings),
which are built from the same profile.
"""

import shlex
import shutil
from pathlib import Path

from . import config, core

# The worktree's own tool folders (role_prepare installs them there), first on PATH for the verify command here and
# for the role pane's Claude (multiplexers.clean_env): a command finds the same program in both.
TOOLS = (".venv/bin", "node_modules/.bin")
SYSTEM = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]


def srt():
    """The runtime's absolute path. Found when a command runs, not at import: a flush has cron's short PATH."""
    found = shutil.which(config.settings["srt_bin"])
    if not found:
        raise core.CommandError(f"{config.settings['srt_bin']}: the sandbox runtime is not installed (https://github.com/jasonrr/forge/blob/main/docs/muster/setup.md#roles)")
    return found


def profile(contract):
    """srt's settings, and the rules in Claude Code's sandbox block (the same keys): hidden paths unreadable, the
    contract's reads re-opened, writes only where it says (never where it locks), its domains only. Cut test for
    configd: without it role_prepare's `uv sync` hangs until the launch gives up; the service only reports network
    configuration, it writes nothing."""
    return {
        "network": {"allowedDomains": list(contract["network"]), "deniedDomains": [],
                    "allowLocalBinding": bool(contract.get("loopback")),
                    # macOS proxy settings, read-only. Without it uv (reqwest) waits for ever on its first request
                    # inside the wall (https://github.com/jasonrr/forge/issues/199).
                    "allowMachLookup": ["com.apple.SystemConfiguration.configd"]},
        "filesystem": {"denyRead": list(contract["hidden"]), "allowRead": list(contract["reads"]),
                       "allowWrite": list(contract["writes"]), "denyWrite": list(contract["locked"])},
    }


def env(directory, cwd):
    """A sandboxed command's whole environment. Nothing is inherited: what muster can see, a coder could commit.
    PATH: the worktree's own tools first (role_prepare installs them there), then srt's and node's folders (srt is a
    node script), then the system's. Everything on it runs inside the wall. srt replaces TMPDIR with
    $CLAUDE_CODE_TMPDIR, else /tmp/claude, which nothing creates (sandbox-utils.js in @anthropic-ai/sandbox-runtime
    0.0.83), so it is named here too: the same folder, inside the wall's writes."""
    cache = Path(directory) / "cache"
    for sub in ("home", "tmp"):
        (cache / sub).mkdir(parents=True, exist_ok=True)
    tools = [str(Path(found).parent) for found in (srt(), shutil.which("node")) if found]
    path = ":".join(dict.fromkeys([*(f"{cwd}/{tool}" for tool in TOOLS), *tools, *SYSTEM]))
    return {"PATH": path, "HOME": str(cache / "home"), "XDG_CACHE_HOME": str(cache),
            "npm_config_cache": str(cache / "npm"), "TMPDIR": str(cache / "tmp"),
            "CLAUDE_CODE_TMPDIR": str(cache / "tmp"), "LANG": "en_US.UTF-8",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GH_TOKEN": "", "GITHUB_TOKEN": ""}


def run(command, cwd, contract, directory, name):
    """stdout of `command`, run by bash in `cwd` inside the contract's wall. Raises CommandError as core.run does.

    srt starts in `cwd` too, as the role's pane does: it denies writes to `.git/hooks` (and its other built-in paths)
    under the folder it starts in (macos-sandbox-utils.js in @anthropic-ai/sandbox-runtime 0.0.83). Started in
    muster's own folder, which is the home folder under cron, that rule covered the run's temp folder, and a check
    that makes a git repository there failed in the flush only."""
    path = Path(directory) / f"{name}.srt.json"
    core.save_json(path, profile(contract))
    return core.run([srt(), "--settings", str(path), "--",
                     "bash", "-c", f"cd {shlex.quote(str(cwd))} && {command}"], env=env(directory, cwd), cwd=str(cwd))
