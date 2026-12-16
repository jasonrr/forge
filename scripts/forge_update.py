"""Update installed Forge integrations without overwriting user changes."""
import contextlib
import fcntl
import hashlib
import json
import os
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit
from xml.parsers.expat import ExpatError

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
UV_PIP_SELECTORS = {
    "CONDA_PREFIX", "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV",
    "UV_BREAK_SYSTEM_PACKAGES", "UV_CONFIG_FILE", "UV_MANAGED_PYTHON", "UV_NO_EDITABLE",
    "UV_NO_MANAGED_PYTHON", "UV_PREFIX", "UV_PROJECT", "UV_PYTHON", "UV_PYTHON_INSTALL_DIR",
    "UV_SYSTEM_PYTHON", "UV_TARGET", "UV_TOOL_BIN_DIR", "UV_TOOL_DIR", "UV_WORKING_DIR",
}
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
        elif len(argv) > 1 and argv[1] == "pip" and os.path.basename(argv[0]) == "uv":
            # Tool discovery uses the user's namespace; pip must use the proved interpreter instead.
            env = {key: value for key, value in os.environ.items() if key not in UV_PIP_SELECTORS}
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


MOD_PATHS = {
    "forge": ("herdr/mods/forge/",),
    "forge-show": ("herdr/mods/forge-show/", "show/"),
}
HOME_PATHS = ("home/", *MOD_PATHS["forge"])
MUSTER_PATHS = ("engine/",)
MUSTER_DIST = "hermes-muster"


def resolved(path):
    """Resolve absolute paths, including filesystem aliases; reject unusable values."""
    if not isinstance(path, (str, Path)):
        return None
    try:
        path = Path(path)
        return path.resolve() if path.is_absolute() else None
    except (OSError, RuntimeError, ValueError):
        return None


def link_name(path):
    """Canonicalize a PATH entry's directory, not the entry's own name or target."""
    if not isinstance(path, (str, Path)):
        return None
    path = Path(path)
    parent = resolved(path.absolute().parent)
    return parent / path.name if parent is not None else None


def changed_paths(m, before, after):
    if before is None or after is None:
        return None
    if before == after:
        return ()
    status, text = m.run(["git", "diff", "--name-only", "-z", "--no-ext-diff", "--no-textconv", "--no-renames",
                          before, after,
                          "--", *HOME_PATHS, *MOD_PATHS["forge-show"], *MUSTER_PATHS], cwd=m.root)
    return None if status else text.split("\0")


def source_note(changed, paths):
    if changed is None:
        return "; source changes unknown"
    return "; source changed" if any(path.startswith(paths) for path in changed) else ""


def checkout_mods(m, state, changed, out):
    mods = Path(m.env("HERDR_APP_HOME") or m.home / ".config/herdr-app") / "mods"
    ok = True
    for name, paths in MOD_PATHS.items():
        path = mods / name
        target = m.readlink(path)
        label = f"Herdr mod {name}"
        if target is None and not m.exists(path):
            out(f"not installed: {label}")
            continue
        expected = resolved(m.root / paths[0])
        if expected is None or target is None or resolved(path.absolute().parent / target) != expected:
            out(f"manual: {label} (not linked to this checkout; left alone)")
            ok = False
        else:
            out(f"{state}: {label} (linked to this checkout{source_note(changed, paths)}); reopen existing panes "
                "if they still use old code")
    return ok


def checkout_home(m, state, changed, out):
    plist = m.home / "Library/LaunchAgents/com.forge.home.plist"
    try:
        with plist.open("rb") as fp:
            args = plistlib.load(fp)["ProgramArguments"]
            script = args[1] if isinstance(args, list) else None
    except FileNotFoundError:
        if not plist.is_symlink():
            out("not installed: Web Home")
            return True
        script = None
    except (OSError, KeyError, IndexError, ValueError, TypeError, OverflowError, ExpatError):
        script = None
    expected = resolved(m.root / "home/server.js")
    if expected is None or resolved(script) != expected:
        out("manual: Web Home (cannot verify the launch agent points to this checkout; left alone)")
        return False
    service = f"gui/{m.uid}/com.forge.home"
    status, _ = m.run(["launchctl", "print", service], cwd=Path("/"))
    loaded = {0: "loaded", 113: "unloaded"}.get(status, "load state unknown")
    label = "unknown" if state in ("current", "updated") and status not in (0, 113) else state
    out(f"{label}: Web Home ({loaded}{source_note(changed, HOME_PATHS)})")
    if status != 113:
        out(f"  If Web Home still uses old code, restart it manually: launchctl kickstart -k {service}")
    return status in (0, 113)


def uv_receipt(path, engine):
    """Return only the proved entry point and a digest of the receipt, never other data."""
    try:
        import tomllib  # The bootstrap can still import this module without inspecting a uv tool.

        data = path.read_bytes()
        receipt = tomllib.loads(data.decode())
        if receipt.keys() != {"tool"}:
            return None
        tool = receipt["tool"]
        python = tool.get("python")
        if tool.keys() - {"requirements", "entrypoints", "python"} or (
                python is not None and (not isinstance(python, str) or not python)):
            return None
        [requirement] = tool["requirements"]
        [entry] = tool["entrypoints"]
        if (requirement.keys() != {"name", "editable"} or requirement["name"] != MUSTER_DIST
                or resolved(requirement["editable"]) != engine
                or entry.keys() != {"name", "from", "install-path"}
                or entry["name"] != "muster" or entry["from"] != MUSTER_DIST
                or not isinstance(entry["install-path"], str)):
            return None
        install_path = Path(entry["install-path"])
        if not install_path.is_absolute() or install_path.name != "muster":
            return None
    except (ImportError, OSError, AttributeError, KeyError, ValueError, TypeError):
        return None
    name = link_name(install_path)
    return (name, hashlib.sha256(data).hexdigest()) if name is not None else None


MUSTER_DIST_INFO = """import json
from importlib.metadata import distributions
from pathlib import Path

paths = [getattr(dist, '_path', None) for dist in distributions(name='hermes-muster')]
print(json.dumps([str(path) if isinstance(path, Path) else None for path in paths]))
"""
MUSTER_METADATA = ("direct_url.json", "METADATA", "PKG-INFO")


class MusterDistribution(NamedTuple):
    path: Path
    identity: list
    editable: bool


def dist_info_identity(path, venv):
    if not path.is_relative_to(venv) or path.suffix != ".dist-info" or resolved(path) != path:
        return None
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        return None
    # Creation time on macOS also rejects a replacement that reused the inode.
    return [str(path.relative_to(venv)), info.st_dev, info.st_ino, getattr(info, "st_birthtime", None)]


def dist_info_has(path, names):
    with os.scandir(path) as entries:
        return any(entry.name in names for entry in entries)


def muster_distribution(m, python, engine):
    """Inspect one venv candidate, including uninstall debris; reject ambiguous or foreign metadata."""
    code, text = m.run([str(python), "-E", "-s", "-B", "-c", MUSTER_DIST_INFO], cwd=Path("/"))
    if code:
        return False
    try:
        candidates = json.loads(text)
        if candidates == []:
            return None
        [candidate] = candidates
        path = Path(candidate)
        identity = dist_info_identity(path, python.parent.parent)
        if identity is None:
            return False
        if not dist_info_has(path, MUSTER_METADATA):
            return MusterDistribution(path, identity, False)
        data = json.loads((path / "direct_url.json").read_text())
        url = urlsplit(data["url"])
        if (url.scheme == "file" and not (url.netloc or url.query or url.fragment)
                and resolved(unquote(url.path)) == engine and data["dir_info"]["editable"] is True):
            return MusterDistribution(path, identity, True)
    except (OSError, AttributeError, KeyError, ValueError, TypeError):
        pass
    return False


def quarantine_dist_info(distribution, venv):
    """Move just the proved RECORD-less debris out of uv's distribution scan."""
    path, identity, _ = distribution
    if dist_info_has(path, ("RECORD",)):
        return True  # Leave an ordinary uninstall to uv.
    quarantine = Path(tempfile.mkdtemp(prefix=f".{path.name}.", suffix=".quarantine", dir=path.parent))
    moved = False
    try:
        if dist_info_has(path, (*MUSTER_METADATA, "RECORD")) or dist_info_identity(path, venv) != identity:
            return False
        path.rename(quarantine)
        moved = True
        return True
    finally:
        if not moved:
            quarantine.rmdir()


def environment_identity(venv):
    def identity(path):
        stat = path.stat()
        return [stat.st_dev, stat.st_ino]

    return [identity(venv), identity(venv / "pyvenv.cfg")]


def refresh_record(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def write_refresh_record(path, record):
    """Replace the tiny record atomically; an interrupted refresh retains its pending intent."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            json.dump(record, fp)
            fp.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def checkout_muster(m, check, state, changed, out):
    active = m.which("muster")
    uv = m.which("uv")
    if uv:
        uv = str(Path(uv).absolute())
    neutral = Path("/")
    code, text = m.run([uv, "tool", "dir"], cwd=neutral) if uv else (127, "")
    tools = resolved(text.strip()) if code == 0 else None
    venv = tools / MUSTER_DIST if tools is not None else None
    receipt_path = venv / "uv-receipt.toml" if venv is not None else None

    def unproven():
        out("manual: muster (cannot verify this checkout owns the uv tool on PATH; left alone)")
        return False

    if receipt_path is None or not os.path.lexists(receipt_path):
        if active is not None:
            return unproven()
        if uv and tools is None:
            out("unknown: muster (cannot locate the uv tool directory)")
            return False
        out("not installed: muster")
        return True
    engine = resolved(m.root / "engine")
    receipt = uv_receipt(receipt_path, engine) if engine is not None and resolved(venv) == venv else None
    if receipt is None:
        return unproven()
    install_path, receipt_hash = receipt
    python, target = venv / "bin/python", venv / "bin/muster"
    try:
        identity = environment_identity(venv)
    except OSError:
        return unproven()
    key = hashlib.sha256(os.fsencode(resolved(m.root)) + b"\0" + os.fsencode(venv)).hexdigest()
    record_path = m.share / f"muster-update-{key}.json"
    owner = {"pending": True, "environment": identity, "receipt": receipt_hash}
    record = refresh_record(record_path)
    recorded_dist = record.get("distribution") if isinstance(record, dict) else None

    def on_path(command):
        return (command is not None and link_name(command) == install_path
                and resolved(Path(command).absolute()) == target)

    def retryable_link():
        # Only prior intent can authorize a missing entry point. The original PATH
        # link must still point at the same, now missing, venv entry.
        path = m.env("PATH")
        folders = os.get_exec_path({} if path is None else {"PATH": path})
        return (isinstance(recorded_dist, list) and record == {**owner, "distribution": recorded_dist}
                and not os.path.lexists(target) and install_path.is_symlink() and resolved(install_path) == target
                and any(resolved(Path(folder).absolute()) == install_path.parent for folder in folders))

    if not (retryable_link() if active is None else on_path(active)):
        return unproven()
    distribution = muster_distribution(m, python, engine)
    if active is None:
        if distribution is False or (distribution and distribution.identity != recorded_dist):
            return unproven()
        intent = record
    else:
        if not distribution or not distribution.editable:
            return unproven()
        intent = {**owner, "distribution": distribution.identity}

    note = source_note(changed, MUSTER_PATHS)

    def report(status, detail):
        out(f"{status}: muster ({detail}{note}); existing muster serve and relay processes keep their imports")

    if state not in ("current", "updated"):
        report(state, "editable source follows this checkout")
        return True
    try:
        metadata_hash = m.sha256(engine / "pyproject.toml")
    except OSError:
        report("unknown", "cannot fingerprint engine package metadata")
        return False
    installed = {"environment": identity, "receipt": receipt_hash, "metadata": metadata_hash}
    if active is not None and record == installed:
        report("current", "editable metadata verified")
        return True
    if check:
        report("available", "refresh editable metadata and dependencies in place")
        return False

    try:
        write_refresh_record(record_path, intent)
        if muster_distribution(m, python, engine) != distribution:
            return unproven()
        now = m.which("muster")
        same_link = on_path(now) if active is not None else now is None and retryable_link()
        if not same_link or environment_identity(venv) != identity or uv_receipt(receipt_path, engine) != receipt:
            return unproven()
        if (active is None and distribution and not distribution.editable
                and not quarantine_dist_info(distribution, venv)):
            return unproven()
        code, _ = m.run([uv, "pip", "install", "--no-config", "--python", str(python), "--editable", str(engine),
                         "--reinstall-package", MUSTER_DIST, "--no-python-downloads"], timeout=600, cwd=neutral)
        if code:
            report("failed", f"in-place dependency refresh exited {code}; run forge update again")
            return False
        refreshed = muster_distribution(m, python, engine)
        if (uv_receipt(receipt_path, engine) != receipt or not on_path(m.which("muster"))
                or environment_identity(venv) != identity
                or not refreshed or not refreshed.editable
                or m.run([uv, "pip", "check", "--no-config", "--python", str(python)], cwd=neutral)[0]
                or m.sha256(engine / "pyproject.toml") != metadata_hash):
            report("failed", "could not verify the refreshed environment; run forge update again")
            return False
        write_refresh_record(record_path, installed)
    except OSError:
        report("failed", "could not read the environment or save the refresh record")
        return False
    report("updated", "editable metadata and dependencies verified")
    return True


def checkout_integrations(m, check, result, out):
    """Inventory all checkout-backed integrations; refresh only proved editable metadata."""
    state, before, after = result
    changed = changed_paths(m, before, after)
    mods_ok = checkout_mods(m, state, changed, out)
    home_ok = checkout_home(m, state, changed, out)
    muster_ok = checkout_muster(m, check, state, changed, out)
    return mods_ok and home_ok and muster_ok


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
        result = checkout(m, refs, check, out)
        integrations_ok = checkout_integrations(m, check, result, out)
        return 0 if result[0] in ("current", "updated") and integrations_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
