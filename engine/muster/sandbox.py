"""sandbox: run one command inside a role's wall with Anthropic's sandbox-runtime (`srt`, macOS Seatbelt).

Muster uses it for every command that executes what an agent wrote (a run's verify command) and for a repo's
role_prepare command. The pane's own shell commands are walled by Claude Code's sandbox settings (claude.role_settings),
which are built from the same profile.
"""

import re
import shlex
import shutil
import subprocess
from pathlib import Path

from . import config, core, redact

# The worktree's own tool folders (role_prepare installs them there), first on PATH for the verify command here and
# for the role pane's Claude (multiplexers.clean_env): a command finds the same program in both.
TOOLS = (".venv/bin", "node_modules/.bin")
SYSTEM = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
# A line that says why a check failed. Word shapes, not bare words: "fail 0" and a file named test_error_paths.py
# say nothing failed.
FAILURE = re.compile(
    r"\b[1-9]\d* (?:failed|failing|errors?|failures?)\b"  # pytest "1 failed, 2 errors", mocha "1 failing"
    r"|^(?:ℹ|#) fail [1-9]"  # node --test, TAP
    r"|^(?:FAIL|FAILED|ERROR)\b"  # pytest "FAILED t.py::x", go "FAIL", unittest "FAILED (failures=1)"
    r"|^[\w.]*(?:Error|Exception)\b(?: \[\w+\])?:"  # "ValueError: bad", node "AssertionError [ERR_ASSERTION]: ..."
    r"|^(?i:error|fatal)(?:\[\w+\])?:"  # rustc "error[E0308]:", git "fatal:"
    r"|: (?:fatal )?error\b"  # tsc "src/a.ts(1,7): error TS2322: ...", gcc "a.c:1:2: error: ..."
    r"|command not found|No such file or directory")
# The end of core.run's text for a command that timed out: "<argv[:3]>: no answer in 300 s".
HUNG = re.compile(r": (no answer in \S+ s)$")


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
    0.0.83), so it is named here too: the same folder, inside the wall's writes. UV_TLS_CA_STORE: uv 0.14 checks a
    server's certificate with the macOS trust service (trustd), which the wall does not reach, so every download ended
    with "invalid peer certificate: OSStatus -26276"; its bundled roots need no service. An older uv ignores the name."""
    cache = Path(directory) / "cache"
    for sub in ("home", "tmp"):
        (cache / sub).mkdir(parents=True, exist_ok=True)
    tools = [str(Path(found).parent) for found in (srt(), shutil.which("node")) if found]
    path = ":".join(dict.fromkeys([*(f"{cwd}/{tool}" for tool in TOOLS), *tools, *SYSTEM]))
    return {"PATH": path, "HOME": str(cache / "home"), "XDG_CACHE_HOME": str(cache),
            "npm_config_cache": str(cache / "npm"), "TMPDIR": str(cache / "tmp"),
            "CLAUDE_CODE_TMPDIR": str(cache / "tmp"), "LANG": "en_US.UTF-8",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GH_TOKEN": "", "GITHUB_TOKEN": "",
            "UV_TLS_CA_STORE": "bundled"}


def run(command, cwd, contract, directory, name):
    """stdout of `command`, run by bash in `cwd` inside the contract's wall. Raises CommandError as core.run does.

    srt starts in `cwd` too, as the role's pane does: it denies writes to `.git/hooks` (and its other built-in paths)
    under the folder it starts in (macos-sandbox-utils.js in @anthropic-ai/sandbox-runtime 0.0.83). Started in
    muster's own folder, which is the home folder under cron, that rule covered the run's temp folder, and a check
    that makes a git repository there failed in the flush only."""
    path = Path(directory) / f"{name}.srt.json"
    core.save_json(path, profile(contract))
    argv = [srt(), "--settings", str(path), "--", "bash", "-c", f"cd {shlex.quote(str(cwd))} && {command}"]
    clean = env(directory, cwd)
    try:
        return core.run(argv, env=clean, cwd=str(cwd))
    except OSError as error:
        # The worktree is gone, so Python cannot enter it and no program starts (issue 373). Or the command hung and
        # core.run could not stop its group (macOS: PermissionError when only the dead shell is left in it). Then the
        # timeout is the error's __context__, and `hung` must still find "no answer in N s".
        late = error.__context__
        text = (f"no answer in {late.timeout} s" if isinstance(late, subprocess.TimeoutExpired)
                else f"operating system error\n{error}")
        raise core.CommandError(core.SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: {text}")) from None


def check(command, cwd, contract, directory):
    """stdout of a run's verify command, run as `run` runs it. On a failure, its whole output (redacted by core.run)
    is in `<directory>/verify.log` before the same error goes on (issue 364): a card shows one line of it. The file is
    deleted before each check, so it never holds an older failure, and is written only when the command printed
    something: an empty file is no "whole output"."""
    log = Path(directory) / "verify.log"
    log.unlink(missing_ok=True)
    try:
        return run(command, cwd, contract, directory, "verify")
    except core.CommandError as error:
        stdout, stderr = getattr(error, "stdout", ""), getattr(error, "stderr", "")
        if stdout or stderr:
            header = (str(error).splitlines() or [""])[0]
            log.write_text(f"{header}\n\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}")
        raise


def hung(error):
    """The text "no answer in N s" when core.run stopped the command at its timeout, else None."""
    found = HUNG.search((str(error).splitlines() or [""])[0])
    return found.group(1) if found else None


def tail(text, size):
    """The last `size` characters of text: a cut from its start keeps its last lines."""
    return text[max(0, len(text) - max(0, size)):]


def output(error, lines=40, chars=4000):
    """At most `lines` lines and `chars` characters of a failed command's output, for a coder's brief: "no answer in
    N s" first after a timeout, then stdout's tail, then stderr's tail. Each stream gets half of the lines and half of
    the characters, and a stream that needs less gives the rest to the other. Each stream is cut from its start, so
    its last lines stay: 45 warnings on stderr, or long lines on stdout, cannot push a failure out (issue 364). With
    no output (a missing runtime, an error muster made): the end of the error's text. Secrets are hidden in each whole
    text before the cut: a cut can take the part that shows what a secret is, such as the start of a URL."""
    out, err = (redact.secrets(getattr(error, stream, "")).strip("\n").splitlines() for stream in ("stdout", "stderr"))
    if not "".join(out + err).strip():
        return tail("\n".join(redact.secrets(error).strip().splitlines()[-lines:]), chars)
    head = [hung(error)] if hung(error) else []
    room = lines - len(head)
    keep_err = min(len(err), max(room // 2, room - len(out)))
    keep_out = min(len(out), room - keep_err)
    out, err = "\n".join(out[len(out) - keep_out:]), "\n".join(err[len(err) - keep_err:])
    space = chars - sum(len(line) + 1 for line in head) - (1 if out and err else 0)  # the newlines between parts
    size_err = min(len(err), max(space // 2, space - len(out)))
    return "\n".join(head + [text for text in (tail(out, space - size_err), tail(err, size_err)) if text])


def failure_line(error):
    """The line of a failed command's output that says why it failed, or None when it printed nothing. The last line
    FAILURE matches, stdout read after stderr: a test runner's summary on stdout wins over a tool's note on stderr.
    With no such line: stderr's last line, else stdout's. After a timeout, "no answer in N s; it printed: " comes
    first: the page must still say that the check hung."""
    err, out = ([line.strip() for line in (getattr(error, stream, "") or "").splitlines() if line.strip()]
                for stream in ("stderr", "stdout"))
    found = [line for line in err + out if FAILURE.search(line)]
    line = found[-1] if found else (err or out or [None])[-1]
    return f"{hung(error)}; it printed: {line}" if line and hung(error) else line
