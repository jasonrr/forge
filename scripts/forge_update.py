"""Update the installed Forge checkout without merging user changes."""
import contextlib
import fcntl
import os
import re
import subprocess
import sys
from pathlib import Path

from install import Machine as InstallMachine

OFFICIAL_URL = "https://github.com/jasonrr/forge.git"
OFFICIAL_ORIGINS = {
    base + suffix
    for base in ("https://github.com/jasonrr/forge", "git@github.com:jasonrr/forge", "ssh://git@github.com/jasonrr/forge")
    for suffix in ("", ".git")
}
OFFICIAL_REFS = {f"refs/heads/{branch}": branch for branch in ("main", "production")}
MAIN_REF = "refs/heads/main"
SHA = re.compile(r"[0-9a-fA-F]{40}")
FILTER_NAME = re.compile(r"[A-Za-z0-9_.-]+")
USAGE = "usage: forge update [--check]"


class Machine(InstallMachine):
    """Run noninteractive probes and actions against the updater's own installation."""

    def __init__(self):
        self.home = Path.home()
        self.bin = self.home / ".local/bin"
        self.share = self.home / ".local/share/forge"
        self.uid = os.getuid()
        self.memo = {}
        arm = os.uname().machine in ("arm64", "aarch64")
        self.arch = "arm64" if arm or self.run(["sysctl", "-n", "hw.optional.arm64"])[1].strip() == "1" else "x64"
        self.root = Path(__file__).resolve().parents[1]

    def run(self, argv, timeout=120, cwd=None):
        env = None
        if argv[0] == "git":
            env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
            # Legacy grafts also replace ancestry, independently of the replace refs.
            env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
                       GIT_GRAFT_FILE=os.devnull)
            if list(argv[1:3]) == ["ls-remote", "--refs"]:
                env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        try:
            result = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True, errors="replace", timeout=timeout)
        except OSError:
            return 127, ""
        except subprocess.TimeoutExpired:
            return 124, ""
        return result.returncode, result.stdout

    @contextlib.contextmanager
    def update_lock(self):
        """Keep one persistent lock inode; release the lock when the descriptor closes."""
        try:
            self.share.mkdir(parents=True, exist_ok=True)
            lock = (self.share / "update.lock").open("a")
        except OSError:
            yield False
            return
        with lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                yield False
            else:
                yield True


def official_refs(m, out):
    """Read both official branch tips in one request, independently of local Git config."""
    status, text = m.run(["git", "ls-remote", "--refs", OFFICIAL_URL, *OFFICIAL_REFS], cwd=Path("/"))
    if status:
        out(f"unknown: official Forge refs (git ls-remote exited {status})")
        return {}
    refs = {}
    for line in text.splitlines():
        sha, _, ref = line.partition("\t")
        if ref in OFFICIAL_REFS:
            branch = OFFICIAL_REFS[ref]
            refs[branch] = sha.lower() if branch not in refs and SHA.fullmatch(sha) else None
    return {branch: sha for branch, sha in refs.items() if sha is not None}


def sync_main(m, path, expected, check, out, label, validate_target=None):
    """Return (state, original HEAD, verified HEAD) for a recognized primary checkout."""
    before = None

    def git(*args):
        return m.run(["git", *args], cwd=path)

    def blocked(state, reason):
        out(f"{state}: {label} ({reason})")
        return "blocked", before, None

    def failed(verb, status):
        return blocked("failed", f"git {verb} exited {status}")

    def main_at(sha):
        return (git("rev-parse", "HEAD", MAIN_REF) == (0, f"{sha}\n{sha}\n")
                and git("symbolic-ref", "-q", "HEAD") == (0, MAIN_REF + "\n"))

    def status_problem():
        status, text = git("ls-files", "-v", "--stage", "-z")
        if status:
            return "unknown", f"git ls-files exited {status}"
        for entry in text.split("\0"):
            if not entry:
                continue
            if entry[0] == "S" or entry[0].islower():
                return "manual", "index hides working tree changes"
            if entry.startswith("160000 ", 2):
                # Status can run filters configured in a submodule, not just in this checkout.
                return "manual", "cannot safely check a working tree with submodules"

        status, text = git("config", "--null", "--name-only", "--get-regexp", r"^filter\..*\.(clean|process)$")
        if status not in (0, 1):
            return "unknown", f"git config exited {status}"
        options = ["-c", "core.fsmonitor=false"]
        if status == 0:
            drivers = sorted({key[len("filter."):key.rfind(".")] for key in text.split("\0") if key})
            if any(not FILTER_NAME.fullmatch(driver) for driver in drivers):
                return "manual", "cannot safely check configured Git filters"
            # Installed but unused filters (for example, Git LFS) are common.
            status, text = git("ls-files", "-z", "--", *(f":(attr:filter={driver})" for driver in drivers))
            if status:
                return "unknown", f"git ls-files exited {status}"
            if text:
                return "manual", "tracked files use configured Git filters"
            # Attributes can change after ls-files. Do not let status start a driver.
            for driver in drivers:
                for setting in ("clean=", "process=", "required=false"):
                    options.extend(("-c", f"filter.{driver}.{setting}"))

        status, text = git("--no-optional-locks", *options, "status", "--porcelain",
                           "--untracked-files=normal", "--ignore-submodules=none")
        if status:
            return "unknown", f"git status exited {status}"
        if text:
            return "manual", "working tree is not clean"
        return None

    def safe_checkout():
        status, text = git("symbolic-ref", "-q", "HEAD")
        if status == 1 or (status == 0 and text != MAIN_REF + "\n"):
            return "manual", "not on main"
        if status:
            return "unknown", f"git symbolic-ref exited {status}"
        status, text = git("config", "--get-all", "remote.origin.url")
        if status == 1 or (status == 0 and text.removesuffix("\n") not in OFFICIAL_ORIGINS):
            return "manual", "origin is not the official Forge repository"
        if status:
            return "unknown", f"git config exited {status}"
        return status_problem()

    try:
        path = Path(path).resolve()
    except (OSError, RuntimeError):
        return blocked("unknown", "cannot resolve the checkout path")
    status, text = git("rev-parse", "--path-format=absolute", "--absolute-git-dir", "--git-common-dir", "--show-toplevel")
    fields = text.splitlines()
    if status:
        return blocked("unknown", f"git rev-parse exited {status}")
    if len(fields) != 3 or fields[0] != fields[1] or not Path(fields[0]).is_absolute() or fields[2] != str(path):
        return blocked("manual", "not the primary Forge worktree")
    status, text = git("rev-parse", "--verify", "HEAD")
    sha = text.removesuffix("\n")
    if status or not SHA.fullmatch(sha):
        return blocked("unknown", f"cannot read HEAD (git rev-parse exited {status})")
    before = sha
    problem = safe_checkout()
    if problem:
        return blocked(*problem)
    if not expected or not SHA.fullmatch(expected):
        return blocked("unknown", "official main is unavailable")
    expected = expected.lower()

    def ancestry():
        status, _ = git("merge-base", "--is-ancestor", before, expected)
        if status == 1:
            return "manual", "local main is ahead or has diverged"
        if status:
            return "unknown", f"git merge-base exited {status}"
        return None

    status, _ = git("cat-file", "-e", expected)
    if status != 0 and status != 1:
        return blocked("unknown", f"git cat-file exited {status}")
    if status == 0:
        problem = ancestry()
        if problem:
            return blocked(*problem)
        if (check or before == expected) and validate_target is not None and not validate_target(path, expected):
            return blocked("manual", "target is incompatible or could not be verified")
        if before == expected:
            if not main_at(before):
                return blocked("manual", "cannot verify main at the original HEAD")
            out(f"current: {label} ({before[:12]})")
            return "current", before, before
    if check:
        note = "; ancestry requires a fetch" if status == 1 else ""
        out(f"available: {label} ({before[:12]} → {expected[:12]}{note})")
        return "pending", before, None

    status, text = git("ls-remote", "--get-url", OFFICIAL_URL)
    if status:
        return failed("ls-remote", status)
    if text != OFFICIAL_URL + "\n":
        return blocked("manual", "Git rewrites the official Forge URL")
    status, _ = git("fetch", "--no-tags", "--no-prune", "--no-prune-tags", "--no-recurse-submodules",
                    "--no-auto-maintenance", "--refmap=",
                    OFFICIAL_URL, "refs/heads/main")
    if status:
        return failed("fetch", status)
    status, text = git("rev-parse", "--verify", "FETCH_HEAD")
    if status:
        return failed("rev-parse", status)
    if text != expected + "\n":
        return blocked("failed", "official main moved; run the update again")
    if validate_target is not None and not validate_target(path, expected):
        return blocked("manual", "target is incompatible or could not be verified")
    problem = safe_checkout() or ancestry()
    if problem:
        return blocked(*problem)
    if not main_at(before):
        return blocked("manual", "cannot verify main at the original HEAD")
    status, _ = git("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "submodule.recurse=false",
                    "merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", expected)
    if status:
        return failed("merge", status)
    if not main_at(expected):
        return blocked("failed", "could not verify main and HEAD reached the target")
    out(f"updated: {label} ({before[:12]} → {expected[:12]})")
    return "updated", before, expected


def checkout(m, refs, check, out):
    """Update only the checkout that contains this copy of the updater."""
    return sync_main(m, m.root, refs.get("main"), check, out, "Forge checkout")


def main(argv, m=None, out=print):
    argv = list(argv)
    if argv in (["--help"], ["update", "--help"]):
        out(USAGE)
        return 0
    if argv not in (["update"], ["update", "--check"]):
        out(USAGE)
        return 2
    m = Machine() if m is None else m
    check = "--check" in argv
    with (contextlib.nullcontext(True) if check else m.update_lock()) as locked:
        if not locked:
            out("failed: Forge update lock (busy or unavailable)")
            return 1
        refs = official_refs(m, out)
        state, _, _ = checkout(m, refs, check, out)
        return 0 if state in ("current", "updated") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
