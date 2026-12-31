"""Update installed Forge integrations without overwriting user changes."""
import contextlib
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit
from xml.parsers.expat import ExpatError

from install import AGENTS, CLAUDE_UPDATE, HC_MIN, HERDR_MIN, RELEASE_VERSION, SERVICE
from install import Machine as InstallMachine
from install import package_revision, adapter_pins, herdr_app_installed, orca_bin, show_dir, version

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
USAGE = ("usage: forge update [--check]\n"
         "       forge restart [home|relay] [--agents]\n"
         "  restart: web Home (home) and muster serve (relay), or the one named; relay agents keep running.\n"
         "  relay also ends each Forge Assistant that is idle: its next message opens the same chat with the new code. One that is not idle is skipped.\n"
         "  --agents: also restart each relay agent that is idle; one that is not idle, or that may still work in the background, is skipped.")
NATIVE_GIT_ACTIONS = {
    "claude": {tuple(CLAUDE_UPDATE[0][1:]), (*CLAUDE_UPDATE[1][1:], "--scope", "user")},
    "codex": {("plugin", "marketplace", "upgrade", "forge")},
    "omp": {("plugin", "marketplace", "update", "forge"), ("plugin", "upgrade", "forge@forge", "--scope=user")},
}


def git_environment(*, isolated=False):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    # Legacy grafts also replace ancestry, independently of the replace refs.
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
               GIT_GRAFT_FILE=os.devnull)
    if isolated:
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return env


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

    def which(self, name):
        executable = super().which(name)
        return str(Path(executable).absolute()) if executable else None

    def run(self, argv, timeout=120, cwd=None):
        env = None
        command = os.path.basename(argv[0])
        git = argv[0] == "git"
        native_git = command in NATIVE_GIT_ACTIONS and tuple(argv[1:]) in NATIVE_GIT_ACTIONS[command]
        if git:
            env = git_environment(isolated=(
                argv[1:3] in (["ls-remote", "--refs"], ["init", "--bare"])
                or (argv[1:2] == ["fetch"] and "--no-write-fetch-head" in argv)))
        elif native_git:
            # Keep the native user profile, but never let its Git child select a
            # different repository, URL rewrite, transport, or global/system config.
            env = git_environment(isolated=True)
            env.update(GIT_ALLOW_PROTOCOL="https", GIT_CONFIG_COUNT="1",
                       GIT_CONFIG_KEY_0="http.followRedirects", GIT_CONFIG_VALUE_0="false",
                       GH_HOST="github.com")
        elif len(argv) > 1 and argv[1] == "pip" and command == "uv":
            # Tool discovery uses the user's namespace; pip must use the proved interpreter instead.
            env = {key: value for key, value in os.environ.items() if key not in UV_PIP_SELECTORS}
        paths = os.environ.get("PATH", os.defpath).split(os.pathsep)
        if git or native_git:
            # A relative PATH entry must not pick Git from the caller's project
            # or a checkout being inspected by this process or a native child.
            env["PATH"] = os.pathsep.join(path for path in paths if os.path.isabs(path)) or os.defpath
        else:
            # Keep interpreter resolution for env shebangs when the child changes cwd.
            adjusted = cwd is not None and any(not os.path.isabs(path) for path in paths)
            if adjusted:
                paths = [str(Path(path).absolute()) for path in paths]
            if command == "npm" and argv[0] == str(self.bin / "npm") and str(self.bin) not in paths:
                paths.append(str(self.bin))
                adjusted = True
            if adjusted:
                env = dict(os.environ if env is None else env, PATH=os.pathsep.join(paths))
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


def read_official_refs(m, out, requested):
    status, text = m.run(["git", "ls-remote", "--refs", OFFICIAL_URL, *requested], cwd=Path("/"))
    if status:
        out(f"unknown: official Forge refs (git ls-remote exited {status})")
        return {}
    refs = {}
    for line in text.splitlines():
        sha, _, ref = line.partition("\t")
        if ref in requested:
            branch = OFFICIAL_REFS[ref]
            refs[branch] = sha.lower() if branch not in refs and SHA.fullmatch(sha) else None
    return {branch: sha for branch, sha in refs.items() if sha is not None}


def official_refs(m, out):
    """Read both official branch tips in one request, independently of local Git config."""
    return read_official_refs(m, out, OFFICIAL_REFS)


def guarded_git_status(git, *, ignored=False, known_untracked=None):
    """Inspect a working tree without running configured drivers or refreshing its index."""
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
    options = ["-c", "core.fsmonitor=false", "-c", "core.filemode=true"]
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

    extra = ("--ignored=matching",) if ignored else ()
    status, text = git("--no-optional-locks", *options, "status", "--porcelain",
                       "--untracked-files=normal", "--ignore-submodules=none", *extra)
    if status:
        return "unknown", f"git status exited {status}"
    if text and not (known_untracked is not None
                     and text in (f"?? {known_untracked}\n", f"!! {known_untracked}\n")):
        names = [line[3:] for line in text.splitlines()]
        more = f" and {len(names) - 3} more" if len(names) > 3 else ""
        return "manual", f"working tree is not clean: {', '.join(names[:3])}{more}"
    return None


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
        return guarded_git_status(git)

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
    if m.root == m.share.resolve() / "app" and not (m.root / ".git").exists():
        from forge_package import install
        before, target = package_revision(m.root), refs.get("production")
        if not before or not target or m.root.is_symlink():
            out("unknown: Forge package (cannot verify the installed or released revision)")
            return "unknown", None, None
        if before == target:
            out(f"current: Forge package ({before[:12]})")
            return "current", before, before
        if check:
            out(f"available: Forge package ({before[:12]} → {target[:12]})")
            return "pending", before, target
        try:
            backup = install(m.root, target, before)
        except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
            out(f"failed: Forge package update ({exc})")
            return "failed", before, None
        out(f"updated: Forge package ({before[:12]} → {target[:12]})\n  Previous files kept in {backup}")
        return "updated", before, target
    return sync_main(m, m.root, refs.get("main"), check, out, "Forge checkout")


MOD_PATHS = {
    "forge-open": ("herdr/mods/forge-open/",),
}
HOME_PATHS = ("home/",)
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
    if m.root == m.share.resolve() / "app" and not (m.root / ".git").exists():
        return None
    status, text = m.run(["git", "diff", "--name-only", "-z", "--no-ext-diff", "--no-textconv", "--no-renames",
                          before, after,
                          "--", *HOME_PATHS, *(path for paths in MOD_PATHS.values() for path in paths), *MUSTER_PATHS], cwd=m.root)
    return None if status else text.split("\0")


def source_note(changed, paths):
    if changed is None:
        return "; source changes unknown"
    return "; source changed" if any(path.startswith(paths) for path in changed) else ""


def mod_linked_here(m, mods, name):
    """Whether the mod's link still points at this checkout, read fresh: the proof can go stale while the update runs."""
    path = mods / name
    target = m.readlink(path)
    expected = resolved(m.root / MOD_PATHS[name][0])
    return target is not None and expected is not None and resolved(path.absolute().parent / target) == expected


def ships_mod(m, state, target, paths):
    """Whether the checkout the update leaves ships the mod; None when a preview cannot read the target revision."""
    if state != "pending":
        return m.exists(m.root / paths[0] / "main.js")
    # A preview runs at the old revision, and the update may add or remove the source: ask the target's tree.
    # --check never fetches, so the target's object may not be local.
    if not target or not SHA.fullmatch(target):
        return None
    status, text = m.run(["git", "ls-tree", target.lower(), "--", paths[0] + "main.js"], cwd=m.root)
    # A link (mode 120000) may point at nothing, and only the merged checkout can say.
    return None if status or text.startswith("120000 ") else bool(text.strip())


def checkout_mods(m, check, state, changed, out, revision=None):
    mods = Path(m.env("HERDR_APP_HOME") or m.home / ".config/herdr-app") / "mods"
    ok = True
    linked, missing = [], []
    for name, paths in MOD_PATHS.items():
        path = mods / name
        target = m.readlink(path)
        label = f"Herdr mod {name}"
        if mod_linked_here(m, mods, name):
            linked.append(name)
            out(f"{state}: {label} (linked to this checkout{source_note(changed, paths)}); reopen existing panes "
                "if they still use old code")
        elif target is None and not m.exists(path):
            missing.append((name, paths, label))
        else:
            out(f"manual: {label} (not linked to this checkout; left alone)")
            ok = False
    # A mod this checkout ships, missing while another is linked to this checkout: link it, as
    # scripts/install-herdr-mod.sh would. With none linked here the person may not manage mods from
    # this checkout: leave it and say how to link it.
    for name, paths, label in missing:
        source = m.root / paths[0]
        ships = (state in ("current", "updated", "pending")
                 and any(mod_linked_here(m, mods, name) for name in linked) and ships_mod(m, state, revision, paths))
        if ships is None:
            out(f"{state}: {label} (not installed; a forge update links it if the new revision ships it)")
        elif not ships:
            out(f"not installed: {label} (run scripts/install-herdr-mod.sh from this checkout to link it)")
        elif check:
            out(f"{state}: {label} (not installed; a forge update would link it to this checkout)")
        # The re-read-to-link window is inherent without a shared lock with install-herdr-mod.sh, which has the same window.
        elif m.link_exclusive(source, mods / name):
            out(f"{state}: {label} (was not installed; linked to this checkout)")
        else:
            out(f"manual: {label} (could not link to this checkout; left alone)")
            ok = False

    legacy = mods / "forge"
    target = m.readlink(legacy)
    if target is not None or os.path.lexists(legacy):
        target = (target or "").rstrip("/")
        candidate = mods / target
        source = m.root / "herdr/mods/forge"
        # Probe through each parent before resolving: a missing component before `..` must not disappear.
        if (os.path.basename(target) == "forge"
                and os.path.isdir(os.path.join(candidate.parent, "."))
                and os.path.isdir(os.path.join(source.parent, "."))
                and (name := link_name(candidate)) is not None and name == link_name(source)):
            out(f"advisory: legacy native Home ({legacy}; run scripts/install-herdr-mod.sh from this checkout "
                "to retire the old link)")
        else:
            out(f"advisory: legacy native Home ({legacy} is not this checkout's old link; left alone)")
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
        out("  If Web Home still uses old code, restart it: forge restart home")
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
        out(f"{status}: muster ({detail}{note}); existing muster serve and relay processes keep their imports "
            "until forge restart relay (add --agents for idle relay agents)")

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


def checkout_integrations(m, check, result, out, target=None):
    """Inventory all checkout-backed integrations; refresh only proved editable metadata."""
    state, before, after = result
    changed = changed_paths(m, before, after)
    mods_ok = checkout_mods(m, check, state, changed, out, target)
    home_ok = checkout_home(m, state, changed, out)
    muster_ok = checkout_muster(m, check, state, changed, out)
    return mods_ok and home_ok and muster_ok


FORGE_ID = "forge@forge"
FORGE_REPO = "jasonrr/forge"
PRODUCTION_REF = "refs/heads/production"
REVISION_PREFIX = re.compile(r"[0-9a-fA-F]{7,40}")
CACHE_SEGMENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,127}")
CODEX_TREES = (".codex-plugin", "skills", "hooks", "multiplexers")
CODEX_SNAPSHOT_METADATA = ".codex-marketplace-install.json"
OMP_CACHE_PREFIX = "forge___forge___"
OMP_PROFILE_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
# Recognize a selector key, not the full dotenv assignment syntax (Bun supports `:` too).
OMP_DOTENV_SELECTOR = re.compile(
    rb"^\s*(?:export\s+)?(?:HOME|NODE_ENV|XDG_(?:DATA|CONFIG|STATE|CACHE)_HOME|"
    rb"(?:PI|OMP)_(?:PROFILE|CONFIG_DIR|CODING_AGENT_DIR))\b"
)
PI_SOURCE = "git:github.com/jasonrr/forge"
PI_FORGE = re.compile(
    r"\s*(?:(?:git:\s*|git\+)?(?:https?://|ssh://git@|git@)?github\.com[/:]|github:)"
    r"jasonrr/forge(?:\.git)?(?:$|[@#/?])", re.IGNORECASE)
PI_INSTALL_SCRIPTS = {"preinstall", "install", "postinstall", "prepublish", "preprepare",
                      "prepare", "postprepare", "dependencies"}


class PluginProblem(Exception):
    """A safe, user-facing failure for a native plugin or package."""

    def __init__(self, state, detail):
        self.state, self.detail = state, detail


class Harness:
    def __init__(self, m, executable, label, out, replacement):
        self.m, self.executable, self.label, self.out = m, executable, label, out
        self.replacement = replacement

    def report(self, state, detail=None):
        self.out(f"{state}: {self.label}" + (f" ({detail})" if detail else ""))

    def run(self, *args, write=False, help_text=""):
        status, text = self.m.run([self.executable, *args], timeout=300 if write else 60, cwd=Path("/"))
        if status:
            raise PluginProblem("failed" if write else "unknown",
                                f"{' '.join(args)} exited {status}{help_text}")
        return text

    def inventory(self, *args):
        return strict_json(self.run(*args))

    def profile(self, selector, default):
        root = resolved(self.m.env(selector) or self.m.home / default)
        if root is None:
            raise PluginProblem("manual", "cannot identify the active user profile")
        return root


def strict_json(value):
    def unique(pairs):
        result = dict(pairs)
        if len(pairs) != len(result):
            raise ValueError
        return result

    try:
        return json.loads(value, object_pairs_hook=unique)
    except (ValueError, TypeError, RecursionError):
        raise PluginProblem("unknown", "invalid JSON inventory or metadata") from None


def json_file(path):
    return strict_json(path.read_bytes()) if path.is_file() else None


def has_path(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def record_list(value, field=None):
    if field is not None:
        value = value.get(field) if isinstance(value, dict) else None
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise PluginProblem("unknown", "unrecognized inventory or catalog format")
    return value


def named_records(items, key, name):
    if any(not isinstance(item.get(key), str) for item in items):
        raise PluginProblem("unknown", "unrecognized inventory or catalog entry")
    return [item for item in items if item[key].casefold() == name]


def one_record(items, key, name):
    entries = named_records(items, key, name)
    if len(entries) > 1:
        raise PluginProblem("manual", "multiple Forge entries or scopes")
    if entries and entries[0][key] != name:
        raise PluginProblem("manual", "unrecognized Forge identity")
    return entries[0] if entries else None


def exact_catalog(path, *, codex=False):
    catalog = json_file(path)
    entries = record_list(catalog, "plugins")
    entry = one_record(entries, "name", "forge")
    source = {"source": "local", "path": "./"} if codex else {
        "source": "github", "repo": FORGE_REPO, "ref": "production"}
    if (catalog.get("name") != "forge" or entry is None or entry.get("source") != source
            or (codex and len(entries) != 1)):
        raise PluginProblem("manual", "catalog does not select the official Forge production package")
    return catalog


def tip(refs, branch):
    sha = refs.get(branch)
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise PluginProblem("unknown", f"official {branch} is unavailable")
    return sha.lower()


def verify_production(found, before, selected, reread, *, hint=""):
    if selected.startswith(found):
        return
    if found != before and (later := reread()) and later.startswith(found):
        return
    raise PluginProblem("unknown", f"disk revision not verified against official production{hint}")


def report_files(root):
    # Older plugin revisions predate the report skill.
    return ("scripts/report.py",) if (root / "skills/report/SKILL.md").is_file() else ()


def claude_install(p, home):
    rec = one_record(record_list(p.inventory("plugin", "list", "--json")), "id", FORGE_ID)
    if rec is None:
        return None
    version = rec.get("version")
    if (rec.get("scope") != "user" or not isinstance(rec.get("enabled"), bool)
            or not isinstance(version, str) or not REVISION_PREFIX.fullmatch(version)):
        raise PluginProblem("manual", "cannot verify one user-owned Forge install and its version")
    path = resolved(rec.get("installPath"))
    if path != home / "plugins/cache/forge/forge" / version or not path.is_dir():
        raise PluginProblem("manual", "cannot verify the user Forge cache")
    for rel in (".claude-plugin/plugin.json", "hooks/claude-hooks.json", "hooks/session-start.sh", "skills/start/SKILL.md", *report_files(path)):
        item = path / rel
        if resolved(item) != item or not item.is_file() or not item.stat().st_size:
            raise PluginProblem("manual", "Claude Code cache is missing Forge payload; manually reinstall Forge")
    manifest = json_file(path / ".claude-plugin/plugin.json")
    if not isinstance(manifest, dict) or manifest.get("name") != "forge":
        raise PluginProblem("manual", "Claude Code cache is missing the Forge plugin manifest")
    return version.lower(), rec["enabled"], path


def claude_catalog(p, home):
    market = one_record(record_list(p.inventory("plugin", "marketplace", "list", "--json")), "name", "forge")
    path = home / "plugins/marketplaces/forge"
    manifest = path / ".claude-plugin/marketplace.json"
    if (not market or market.get("source") != "github" or market.get("repo") != FORGE_REPO
            or resolved(market.get("installLocation")) != path or resolved(manifest) != manifest):
        raise PluginProblem("manual", "marketplace is not the official user Forge registration")
    exact_catalog(manifest)
    if has_path(path / ".git"):
        # Claude can refresh through an existing clone. Its local origin and URL
        # rewrites would still apply even without inherited Git or global config.
        status, origin = p.m.run(["git", "config", "--local", "--get-all", "remote.origin.url"], cwd=path)
        # The native GitHub marketplace normally records the official SSH URL.
        if (status or origin.removesuffix("\n") not in OFFICIAL_ORIGINS
                or p.m.run(["git", "remote", "get-url", "origin"], cwd=path) != (0, origin)):
            raise PluginProblem("manual", "Claude Code marketplace Git origin redirects the official Forge source")


def claude_cache_targets(cache, expected):
    # Claude Code can reuse an existing directory based only on its revision name.
    revisions = {entry.name.lower() for entry in cache.iterdir() if REVISION_PREFIX.fullmatch(entry.name)}
    if any(expected.startswith(revision) for revision in revisions):
        raise PluginProblem("manual", "a Claude Code cache already exists for the target revision; inspect it first")
    return revisions


def claude_package(p, refs, check, reread):
    home = p.profile("CLAUDE_CONFIG_DIR", ".claude")
    if not has_path(home / "plugins") or (found := claude_install(p, home)) is None:
        p.report("not installed")
        return True
    before, enabled, path = found
    claude_catalog(p, home)
    expected = tip(refs, "production")
    if expected.startswith(before):
        p.report("current", before[:12])
        return True
    claude_cache_targets(path.parent, expected)
    if check:
        p.report("available", f"{before[:12]} → {expected[:12]}")
        return False
    p.run(*CLAUDE_UPDATE[0][1:], write=True)
    if claude_install(p, home) != found:
        raise PluginProblem("manual", "Claude Code installation changed during the catalog refresh")
    claude_catalog(p, home)
    previous_caches = claude_cache_targets(path.parent, expected)
    p.run(*CLAUDE_UPDATE[1][1:], "--scope", "user", write=True)
    found = claude_install(p, home)
    if found is None or found[1] != enabled:
        raise PluginProblem("unknown", "cannot verify the user install and unchanged enablement after update")
    if found[0] != before and found[0] in previous_caches:
        raise PluginProblem("unknown", "Claude Code reused a pre-existing cache; manually verify the Forge payload")
    verify_production(found[0], before, expected, reread)
    p.report("updated", f"{found[0][:12]}; run /reload-plugins or restart Claude Code")
    return True


def native_checkout(m, path, branch, *, sidecar=None):
    """Verify a primary, clean official checkout before a native cache swap."""
    def git(*args):
        return m.run(["git", *args], cwd=path)

    gitdir = path / ".git"
    status, text = git("rev-parse", "--path-format=absolute", "--absolute-git-dir", "--git-common-dir", "--show-toplevel")
    if (status or text.splitlines() != [str(gitdir), str(gitdir), str(path)]
            or resolved(gitdir) != gitdir or not gitdir.is_dir()):
        raise PluginProblem("manual", "cache is not an independent Git checkout")
    status, text = git("config", "--local", "--get-all", "remote.origin.url")
    if status or text.removesuffix("\n") != OFFICIAL_URL:
        raise PluginProblem("manual", "cache origin is not the official Forge HTTPS repository")
    ref = f"refs/heads/{branch}"
    if git("symbolic-ref", "-q", "HEAD") != (0, ref + "\n"):
        raise PluginProblem("manual", f"cache is not on {branch}")
    status, text = git("rev-parse", "HEAD", ref)
    shas = text.splitlines()
    if status or len(shas) != 2 or shas[0] != shas[1] or not SHA.fullmatch(shas[0]):
        raise PluginProblem("unknown", f"cannot verify the cache {branch} HEAD")
    problem = guarded_git_status(git, ignored=True, known_untracked=sidecar)
    if problem:
        raise PluginProblem(*problem)
    return shas[0].lower()


def ref_map(text, separator):
    refs = {}
    for line in text.splitlines():
        sha, _, name = line.partition(separator)
        if not SHA.fullmatch(sha) or not name.startswith("refs/") or name in refs:
            return None
        refs[name] = sha.lower()
    return refs


class ReplacementProof:
    """Check what native cache swaps discard; fetch needed history only into scratch."""

    def __init__(self, m, check, cleanup):
        self.m, self.check, self.cleanup = m, check, cleanup
        self.scratch = None
        self.fetched = set()
        self.upstream = None

    def official_inventory(self):
        if self.upstream is None:
            status, text = self.m.run(["git", "ls-remote", "--refs", OFFICIAL_URL,
                                       "refs/heads/*", "refs/tags/*"], cwd=Path("/"))
            self.upstream = {} if status else ref_map(text, "\t") or {}
        return self.upstream

    def check_refs(self, path, branch, before, label, *, codex=False):
        """Return whether every ref the native replacement would discard is proved."""
        status, text = self.m.run(["git", "show-ref"], cwd=path)
        refs = None if status else ref_map(text, " ")
        if refs is None or refs.pop(f"refs/heads/{branch}", None) != before:
            raise PluginProblem("manual", f"cannot verify Git refs in the {label}")

        def unsafe():
            return PluginProblem("manual", f"replacing the {label} could erase local Git refs; preserve them first")

        origin = "refs/remotes/origin/"
        remote_head = origin + "HEAD"
        remote_main = origin + "main"
        status, target = self.m.run(["git", "symbolic-ref", "--quiet", "--no-recurse", remote_head], cwd=path)
        head = refs.pop(remote_head, None)
        if status != 1 or head is not None:
            target = target.removesuffix("\n")
            if status or head is None or not target.startswith(origin) or refs.get(target) != head:
                raise unsafe()

        # Codex clones the default branch before checking out production.
        mirror = refs.get(MAIN_REF)
        if codex and mirror is not None and mirror == refs.get(remote_main):
            del refs[MAIN_REF]
        else:
            mirror = None
        main_tip = None
        for name, sha in refs.items():
            if name.startswith(origin):
                official = "refs/heads/" + name[len(origin):]
                # The caller separately requires the active HEAD's official ancestry.
                if official in OFFICIAL_REFS and sha == before:
                    continue
                expected = self.official_inventory().get(official)
                if expected == sha:
                    continue
                if name == remote_main and mirror is not None and expected is not None:
                    main_tip = expected
                    continue
            if name.startswith("refs/tags/") and self.official_inventory().get(name) == sha:
                continue
            raise unsafe()
        return main_tip is None or self.prove(path, "main", mirror, main_tip)

    def prove(self, path, branch, before, expected):
        if before == expected:
            return True

        def git(repo, *args):
            return self.m.run(["git", *args], timeout=60, cwd=repo)

        def ancestor_status(repo):
            return git(repo, "merge-base", "--is-ancestor", before, expected)[0]

        def divergent():
            return PluginProblem("manual", f"cache {branch} HEAD is ahead of or diverges from official Forge")

        if (git(path, "cat-file", "-t", expected) == (0, "commit\n")
                and git(path, "rev-parse", "--is-shallow-repository") == (0, "false\n")):
            status = ancestor_status(path)
            if status == 0:
                return True
            if status == 1:
                raise divergent()
        if self.check:
            return False
        if self.scratch is None:
            scratch = Path(self.cleanup.enter_context(tempfile.TemporaryDirectory(prefix="forge-ancestry-")))
            if git(scratch, "init", "--bare", "--template=", "--quiet")[0]:
                raise PluginProblem("unknown", "cannot prepare scratch Git ancestry proof")
            self.scratch = scratch
        ref = f"refs/heads/{branch}"
        key = (branch, expected)
        if key not in self.fetched:
            status, _ = git(self.scratch, "fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
                            "--no-auto-maintenance", "--filter=blob:none", OFFICIAL_URL, f"+{ref}:{ref}")
            if status:
                raise PluginProblem("unknown", f"scratch fetch of official {branch} exited {status}")
            if git(self.scratch, "rev-parse", "--verify", ref + "^{commit}") != (0, expected + "\n"):
                raise PluginProblem("unknown", f"official {branch} moved; run forge update again")
            self.fetched.add(key)
        if git(self.scratch, "cat-file", "-e", before)[0] == 1:
            raise PluginProblem("manual", f"cache {branch} HEAD is not in official Forge history")
        status = ancestor_status(self.scratch)
        if status == 1:
            raise divergent()
        if status:
            raise PluginProblem("unknown", f"cannot verify cache {branch} ancestry")
        return True


def codex_git_source(source):
    return (isinstance(source, dict) and source.get("sourceType") == "git"
            and source.get("source") == OFFICIAL_URL)


def cache_segment(value):
    return isinstance(value, str) and CACHE_SEGMENT.fullmatch(value) and ".." not in value


CODEX_REINSTALL = ("; manually reinstall forge@forge from the verified Forge marketplace "
                   "(codex plugin add forge@forge enables it; restore disabled state if needed)")


def codex_install(p, home):
    rec = one_record(record_list(p.inventory("plugin", "list", "--marketplace", "forge", "--json"),
                                 "installed"), "pluginId", FORGE_ID)
    if rec is None or rec.get("installed") is False:
        return None
    source = rec.get("source")
    path = home / ".tmp/marketplaces/forge"
    version = rec.get("version")
    if (rec.get("installed") is not True or not isinstance(rec.get("enabled"), bool)
            or rec.get("marketplaceName") != "forge" or not cache_segment(version)
            or not isinstance(source, dict) or source.get("source") != "local"
            or resolved(source.get("path")) != path or not codex_git_source(rec.get("marketplaceSource"))):
        raise PluginProblem("manual", "cannot verify an installed Forge package from the official marketplace")
    return version, rec["enabled"], rec["marketplaceSource"]["source"]


def codex_snapshot(p, home, source):
    import tomllib
    config = home / "config.toml"
    try:
        registration = tomllib.loads(config.read_text()) if config.is_file() else {}
    except (ValueError, RecursionError):
        raise PluginProblem("manual", "cannot read the user marketplace registration") from None
    markets = registration.get("marketplaces")
    forge = markets.get("forge") if isinstance(markets, dict) else None
    if (not isinstance(forge, dict) or forge.get("source_type") != "git" or forge.get("source") != source
            or forge.get("ref") != "production" or forge.get("sparse_paths") not in (None, [])):
        raise PluginProblem("manual", "user marketplace is not the official production registration")
    market = one_record(record_list(p.inventory("plugin", "marketplace", "list", "--json"),
                                    "marketplaces"), "name", "forge")
    path = home / ".tmp/marketplaces/forge"
    if (not market or resolved(market.get("root")) != path or not codex_git_source(market.get("marketplaceSource"))
            or market["marketplaceSource"]["source"] != source):
        raise PluginProblem("manual", "active marketplace is not the user Forge snapshot")
    metadata = path / CODEX_SNAPSHOT_METADATA
    sidecar = metadata.name if has_path(metadata) else None
    sha = native_checkout(p.m, path, "production", sidecar=sidecar)
    if sidecar:
        expected = {"source_type": "git", "source": source, "ref_name": "production",
                    "sparse_paths": [], "revision": sha}
        if not stat.S_ISREG(metadata.lstat().st_mode) or json_file(metadata) != expected:
            raise PluginProblem("manual", "Codex snapshot metadata does not match the user registration and Git HEAD")
    exact_catalog(path / ".agents/plugins/marketplace.json", codex=True)
    return path, sha


def same_payload(left, right, *, native_copy=False):
    """Compare bytes, executable mode and entries; Codex's copy skips source symlinks."""
    try:
        a = left.lstat()
    except FileNotFoundError:
        return False
    try:
        b = right.lstat()
    except FileNotFoundError:
        return native_copy and stat.S_ISLNK(a.st_mode)
    kind = stat.S_IFMT(a.st_mode)
    if kind != stat.S_IFMT(b.st_mode):
        return False
    if kind == stat.S_IFDIR:
        names = {path.name for path in left.iterdir()}
        return (all(path.name in names for path in right.iterdir())
                and all(same_payload(left / name, right / name, native_copy=native_copy) for name in names))
    if kind == stat.S_IFLNK:
        return left.readlink() == right.readlink()
    if kind != stat.S_IFREG or a.st_size != b.st_size or (a.st_mode ^ b.st_mode) & 0o111:
        return False
    with left.open("rb") as src, right.open("rb") as dst:
        while block := src.read(65536):
            if block != dst.read(len(block)):
                return False
        return not dst.read(1)


def codex_payload(home, snapshot, version):
    cache = home / "plugins/cache/forge/forge" / version
    manifest = json_file(snapshot / ".codex-plugin/plugin.json")
    if (not isinstance(manifest, dict) or manifest.get("version") != version
            or resolved(cache) != cache or not all(
                same_payload(snapshot / tree, cache / tree) for tree in (*CODEX_TREES, *report_files(snapshot)))):
        raise PluginProblem("manual", "installed payload differs from the verified snapshot" + CODEX_REINSTALL)


def codex_replacement(p, home, snapshot, version, before):
    cache = home / "plugins/cache/forge/forge" / version
    # Codex can swap the entire plugin root or prune old versions. No sibling
    # entry is safe to discard, regardless of the version currently published.
    if any(entry != cache for entry in cache.parent.iterdir()) or not same_payload(snapshot, cache, native_copy=True):
        raise PluginProblem("manual", "replacing the Codex cache could erase local data" + CODEX_REINSTALL)
    snapshot_proved = p.replacement.check_refs(snapshot, "production", before, "Codex marketplace snapshot", codex=True)
    cache_proved = p.replacement.check_refs(cache, "production", before, "Codex plugin cache", codex=True)
    return snapshot_proved and cache_proved


def codex_package(p, refs, check, reread):
    home = p.profile("CODEX_HOME", ".codex")
    if not has_path(home) or (found := codex_install(p, home)) is None:
        p.report("not installed")
        return True
    version, enabled, source = found
    snapshot, before = codex_snapshot(p, home, source)
    expected = tip(refs, "production")
    codex_payload(home, snapshot, version)
    if before == expected:
        p.report("current", before[:12])
        return True
    refs_proved = codex_replacement(p, home, snapshot, version, before)
    proved = p.replacement.prove(snapshot, "production", before, expected)
    if check:
        note = "" if refs_proved and proved else "; ancestry requires a scratch fetch"
        p.report("available", f"{before[:12]} → {expected[:12]}{note}")
        return False
    if (codex_install(p, home) != found or codex_snapshot(p, home, source) != (snapshot, before)):
        raise PluginProblem("manual", "Codex installation changed during the ancestry check")
    codex_replacement(p, home, snapshot, version, before)
    p.run("plugin", "marketplace", "upgrade", "forge", write=True,
          help_text="; upgrade Codex if named marketplace upgrades are unsupported")
    found = codex_install(p, home)
    if found is None or found[1:] != (enabled, source):
        raise PluginProblem("unknown", "cannot verify the package source and unchanged enablement after upgrade")
    snapshot, after = codex_snapshot(p, home, source)
    verify_production(after, before, expected, reread, hint=CODEX_REINSTALL)
    codex_payload(home, snapshot, found[0])
    p.report("updated", f"{after[:12]}; restart Codex to load it")
    return True


def pi_install_path(text):
    """Read pi's user package list, which can show configured sources without a path."""
    scope, rows, selected = None, [], None
    for line in text.splitlines():
        if line and not line.startswith(" "):
            scope = line if line in ("User packages:", "Project packages:") else None
            selected = None
        elif scope and line.startswith("  ") and not line.startswith("   "):
            selected = (scope, line[2:].removesuffix(" (filtered)"), [])
            rows.append(selected)
        elif selected and line.startswith("    "):
            selected[2].append(line[4:])
    found = [row for row in rows if row[0] == "User packages:" and PI_FORGE.match(row[1])]
    if len(found) != 1 or found[0][1] != PI_SOURCE or len(found[0][2]) > 1:
        raise PluginProblem("manual", "cannot verify one unpinned Forge entry in pi's user inventory")
    path = next(iter(found[0][2]), None)
    if (checkout := resolved(path)) is not None and any(
        resolved(other) == checkout for row in rows if row is not found[0] for other in row[2]
    ):
        raise PluginProblem("manual", "another pi entry uses the Forge checkout")
    return path


def pi_package(p, refs, check, _reread):
    home = p.profile("PI_CODING_AGENT_DIR", ".pi/agent")
    settings = home / "settings.json"
    if not has_path(settings):
        p.report("not installed")
        return True
    if not settings.is_file():
        raise PluginProblem("unknown", "cannot read user package settings")
    original = settings.read_bytes()
    config = strict_json(original)
    packages = config.get("packages", []) if isinstance(config, dict) else None
    if not isinstance(packages, list):
        raise PluginProblem("unknown", "unrecognized user package settings")
    sources = [value.get("source") if isinstance(value, dict) else value for value in packages]
    if any(not isinstance(value, str) for value in sources):
        raise PluginProblem("unknown", "unrecognized package source in user settings")
    forge = [value for value in sources if PI_FORGE.match(value)]
    if not forge:
        p.report("not installed")
        return True
    if forge != [PI_SOURCE]:
        raise PluginProblem("manual", "user settings do not select one unpinned Forge source")
    listed_path = pi_install_path(p.run("list", "--no-approve"))
    if listed_path is None:
        p.report("not installed", "configured Forge package has no checkout")
        return True
    path = resolved(listed_path)
    override = p.m.env("PI_PACKAGE_DIR")
    if (path != home / "git/github.com/jasonrr/forge"
            or (override and not ((directory := resolved(override)) and directory.is_relative_to(home)))
            or path == resolved(p.m.root) or not path.is_dir()):
        raise PluginProblem("manual", "Forge is not an independent checkout in pi's user package directory")

    def validate_target(repo, sha):
        status, manifest = p.m.run(["git", "show", f"{sha}:package.json"], cwd=repo)
        if status:
            raise PluginProblem("unknown", f"git show exited {status}; cannot verify the pi package target")
        package = strict_json(manifest)
        scripts = package.get("scripts", {}) if isinstance(package, dict) else None
        if (not isinstance(scripts, dict) or set(scripts) & PI_INSTALL_SCRIPTS
                or any(package.get(field) not in (None, {}) for field in ("dependencies", "optionalDependencies"))):
            raise PluginProblem("manual", f"target needs package-manager work; check the checkout, then run "
                                f"pi update {PI_SOURCE} --no-approve")
        if (settings.read_bytes() != original
                or resolved(pi_install_path(p.run("list", "--no-approve"))) != path):
            raise PluginProblem("manual", "user package settings or inventory changed during the check")
        return True

    expected = tip(refs, "main")
    state, _, after = sync_main(p.m, path, expected, check, p.out, p.label, validate_target)
    if state not in ("current", "updated"):
        return False
    if settings.read_bytes() != original or p.m.run(["git", "rev-parse", "--verify", "HEAD"],
                                                   cwd=path) != (0, after + "\n"):
        raise PluginProblem("unknown", "cannot verify pi's HEAD and unchanged settings")
    if state == "updated":
        p.out("Restart pi to load the updated Forge package.")
    return True


def omp_profile_name(value):
    value = (value or "").strip()
    if value in ("", "default"):
        return None
    if not OMP_PROFILE_NAME.fullmatch(value) or value.endswith("."):
        raise PluginProblem("manual", "cannot identify the active omp profile")
    return value


def check_omp_dotenv(m, config, legacy, active, agent):
    """Do not start omp when its dotenv files can override the preflight profile."""
    node_env = m.env("NODE_ENV") or "development"
    if not cache_segment(node_env):
        raise PluginProblem("manual", "cannot verify omp's launch environment")
    files = {Path(f"/{name}") for name in (".env", ".env.local", f".env.{node_env}", f".env.{node_env}.local")}
    files.update(root / ".env" for root in (m.home, config, legacy, active, legacy / "agent", active / "agent"))
    if agent:
        files.add(Path("/") / agent / ".env")
    for path in files:
        if not has_path(path):
            continue
        if path.is_file():
            with path.open("rb") as source:
                if not any(OMP_DOTENV_SELECTOR.match(line.removeprefix(b"\xef\xbb\xbf")) for line in source):
                    continue
        raise PluginProblem("manual", "omp's .env may change the active profile; verify it in omp first")


def omp_user_root(p):
    """Resolve omp 19.7's data root before any CLI call that could adopt a registry."""
    m = p.m
    config = m.home / (m.env("PI_CONFIG_DIR") or ".omp").lstrip("/")
    config = Path(os.path.normpath(config))
    omp_profile, pi_profile = m.env("OMP_PROFILE"), m.env("PI_PROFILE")
    profile = omp_profile_name(pi_profile if omp_profile is None else omp_profile)
    agent = m.env("PI_CODING_AGENT_DIR")
    xdg = m.env("XDG_DATA_HOME")
    legacy = config
    if profile:
        legacy = config / "profiles" / profile
    elif agent:
        # An inherited agent directory derived from a bypassed PI_PROFILE is
        # not a custom default-profile override in omp.
        try:
            inherited = omp_profile_name(pi_profile)
        except PluginProblem:
            inherited = None
        derived = inherited is not None and Path(agent) == config / "profiles" / inherited / "agent"
        if not derived and Path(os.path.normpath(Path("/") / agent)) != config / "agent":
            xdg = None
    active = legacy
    if xdg:
        initialized = Path(os.path.normpath(Path("/") / xdg / "omp"))
        if profile:
            initialized = initialized / "profiles" / profile
        if initialized.exists():
            active = initialized
    check_omp_dotenv(m, config, legacy, active, agent)
    legacy_registry = legacy / "marketplaces.json"
    if active != legacy and legacy_registry.exists() and not (active / "marketplaces.json").exists():
        raise PluginProblem("manual", "omp would migrate the legacy marketplace registry; migrate it in omp first")
    active = resolved(active)
    if active is None or resolved(active / "plugins") != active / "plugins":
        raise PluginProblem("manual", "cannot identify a regular omp plugin data root")
    return active / "plugins"


def omp_install(p, root):
    if omp_user_root(p) != root:
        raise PluginProblem("manual", "omp's active plugin profile changed")
    entries = record_list(p.inventory("plugin", "list", "--json"), "marketplace")
    rec = one_record(entries, "id", FORGE_ID)
    if rec is None:
        return None
    installs = record_list(rec, "entries")
    if rec.get("scope") != "user" or len(installs) != 1 or installs[0].get("scope") != "user":
        raise PluginProblem("manual", "cannot verify one user-owned Forge installation")
    version, raw = installs[0].get("version"), installs[0].get("installPath")
    if not cache_segment(version) or not isinstance(raw, str):
        raise PluginProblem("manual", "cannot identify omp's user plugin cache")
    path = resolved(raw)
    if path != root / "cache/plugins" / (OMP_CACHE_PREFIX + version):
        raise PluginProblem("manual", "cache is not in omp's user plugin layout")
    return path


def omp_catalog(p, root):
    if omp_user_root(p) != root:
        raise PluginProblem("manual", "omp's active plugin profile changed")
    text = p.run("plugin", "marketplace", "list")
    found = [fields for line in text.splitlines() if (fields := line.split()) and fields[0].casefold() == "forge"]
    registry_path = root.parent / "marketplaces.json"
    registry = json_file(registry_path)
    if (found != [["forge", FORGE_REPO]] or not isinstance(registry, dict)
            or type(registry.get("version")) is not int or registry["version"] != 1
            or resolved(registry_path) != registry_path):
        raise PluginProblem("manual", "unsupported or foreign omp marketplace registration")
    market = one_record(record_list(registry, "marketplaces"), "name", "forge")
    repo = root / "cache/marketplaces/forge"
    path = repo / "marketplace.json"
    if (not market or market.get("sourceType") != "github" or market.get("sourceUri") != FORGE_REPO
            or resolved(market.get("catalogPath")) != path or resolved(path) != path):
        raise PluginProblem("manual", "registry does not select the official Forge marketplace")
    source = repo / ".omp-plugin/marketplace.json"
    if not has_path(source):
        source = repo / ".claude-plugin/marketplace.json"
    if resolved(source) != source:
        raise PluginProblem("manual", "cannot verify the source of omp's marketplace JSON")
    catalog = exact_catalog(source)
    # omp writes JSON.stringify(catalog, null, 2) plus a newline in its checkout.
    # No altered, symlinked, or unrelated data qualifies for this exemption.
    if (not has_path(path) or not stat.S_ISREG(path.lstat().st_mode)
            or path.read_bytes() != (json.dumps(catalog, indent=2, ensure_ascii=False) + "\n").encode()):
        raise PluginProblem("manual", "omp's generated marketplace JSON differs from its checkout")
    return repo, native_checkout(p.m, repo, "main", sidecar=path.name)


def omp_replacement(root, path):
    """The native version can change again between our lookup and its clone."""
    if any(entry != path and entry.name.casefold().startswith(OMP_CACHE_PREFIX) for entry in path.parent.iterdir()):
        raise PluginProblem("manual", "another Forge cache destination already exists")
    index_path = root / "project_registries.json"
    if not has_path(index_path):
        return
    index = json_file(index_path)
    if (not isinstance(index, dict) or type(index.get("version")) is not int or index["version"] != 1
            or not isinstance(index.get("registries"), list)):
        raise PluginProblem("manual", "cannot verify omp's project registry index")
    for name in index["registries"]:
        registry_path = resolved(name)
        registry = json_file(registry_path) if registry_path is not None else None
        if (not isinstance(registry, dict) or type(registry.get("version")) is not int or registry["version"] != 2
                or not isinstance(registry.get("plugins"), dict)):
            raise PluginProblem("manual", "cannot verify an indexed omp project registry")
        for plugin_id, entries in registry["plugins"].items():
            for entry in record_list(entries):
                installed = resolved(entry.get("installPath"))
                if entry.get("scope") != "project" or installed is None:
                    raise PluginProblem("manual", "cannot verify an indexed omp project installation")
                if plugin_id.casefold() == FORGE_ID or installed == path:
                    raise PluginProblem("manual", "an omp project shares the Forge plugin cache")


def omp_package(p, refs, check, reread):
    m = p.m
    root = omp_user_root(p)
    if not has_path(root.parent) or (path := omp_install(p, root)) is None:
        p.report("not installed")
        return True
    catalog, catalog_before = omp_catalog(p, root)
    before = native_checkout(m, path, "production")
    expected = tip(refs, "production")
    if before == expected:
        p.report("current", before[:12])
        return True
    omp_replacement(root, path)
    p.replacement.check_refs(path, "production", before, "omp plugin cache")
    p.replacement.check_refs(catalog, "main", catalog_before, "omp marketplace cache")
    main = tip(refs, "main")
    plugin_proved = p.replacement.prove(path, "production", before, expected)
    catalog_proved = p.replacement.prove(catalog, "main", catalog_before, main)
    if check:
        note = "" if plugin_proved and catalog_proved else "; ancestry requires a scratch fetch"
        p.report("available", f"{before[:12]} → {expected[:12]}{note}")
        return False

    def recheck_install():
        if omp_install(p, root) != path or native_checkout(m, path, "production") != before:
            raise PluginProblem("manual", "omp installation changed during the update check")
        omp_replacement(root, path)
        p.replacement.check_refs(path, "production", before, "omp plugin cache")

    if omp_catalog(p, root) != (catalog, catalog_before):
        raise PluginProblem("manual", "omp marketplace checkout changed during the ancestry check")
    recheck_install()
    p.replacement.check_refs(catalog, "main", catalog_before, "omp marketplace cache")
    p.run("plugin", "marketplace", "update", "forge", write=True)
    omp_catalog(p, root)
    recheck_install()
    p.run("plugin", "upgrade", FORGE_ID, "--scope=user", write=True)
    refreshed = omp_install(p, root)
    if refreshed is None:
        raise PluginProblem("unknown", "cannot verify the user cache after upgrade")
    after = native_checkout(m, refreshed, "production")
    verify_production(after, before, expected, reread)
    p.report("updated", f"{after[:12]}; start a new omp process to load the extension hooks")
    return True


def plugins(m, refs, check, out):
    """Inventory and refresh each installed harness independently of the Forge checkout."""
    renewed = None

    def reread():
        nonlocal renewed
        if renewed is None:
            renewed = read_official_refs(m, out, (PRODUCTION_REF,))
        return renewed.get("production")

    ok = True
    refreshers = {"claude": claude_package, "codex": codex_package, "pi": pi_package, "omp": omp_package}
    with contextlib.ExitStack() as cleanup:
        replacement = ReplacementProof(m, check, cleanup)
        for tool, label in AGENTS:
            executable = m.which(tool)
            p = Harness(m, executable, label, out, replacement)
            if not executable:
                p.report("not installed", f"{tool} command not on PATH")
                continue
            try:
                ok = refreshers[tool](p, refs, check, reread) and ok
            except PluginProblem as problem:
                p.report(problem.state, problem.detail)
                ok = False
            except OSError:
                p.report("unknown", "cannot read the user plugin inventory or cache")
                ok = False
    return ok


SEMVER = RELEASE_VERSION + r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?"
PROBE_TIMEOUT = 5
LOCAL_CWD = Path("/")


def cli_version(m, executable, *names):
    status, text = m.run([executable, "--version"], timeout=PROBE_TIMEOUT, cwd=LOCAL_CWD)
    if status == 0:
        labels = "|".join(re.escape(name) for name in names)
        match = re.fullmatch(rf"(?:(?:{labels})(?:[ \t]+|/))?v?({SEMVER})(?:[ \t]+\([^\n]*\))?",
                             text.strip().partition("\n")[0], re.IGNORECASE)
        if match:
            return match[1]
    return None


def meets_floor(found, floor):
    numbers = version(found)
    return numbers > floor or (numbers == floor and "-" not in found.split("+", 1)[0])


def herdr_compatibility(m, out):
    ok = True
    if executable := m.which("herdr"):
        found = cli_version(m, executable, "herdr")
        if found and meets_floor(found, HERDR_MIN):
            out(f"compatible: herdr TUI ({found})")
        else:
            floor = ".".join(map(str, HERDR_MIN))
            path = resolved(Path(executable).absolute())
            action = ("run brew upgrade herdr when it is safe to replace the binary"
                      if path and path.parts[-5:-3] == ("Cellar", "herdr") else
                      "run herdr update for the vendor install (older servers may need to stop), "
                      "or update via the original manager")
            state, value = ("manual", found) if found else ("unknown", "version not verified")
            out(f"{state}: herdr TUI ({value}; requires {floor} or later; {action})")
            ok = False

    app = herdr_app_installed(m)
    if executable := m.which("hc"):
        found = cli_version(m, executable, "hc")
        floor = ".".join(map(str, HC_MIN))
        if found and meets_floor(found, HC_MIN):
            if app:
                out(f"compatible: Herdr desktop app (hc {found})")
        else:
            state, value = ("manual", found) if found else ("unknown", "version not verified")
            out(f"{state}: hc ({value}; requires {floor} or later; run hc update --version {floor} "
                "only when safe to restart the core; it interrupts active sessions)")
            ok = False
        if not app:
            out("manual: Herdr desktop app (missing; install or restore the app in addition to hc)")
            ok = False
    elif app:
        out("manual: Herdr desktop app (hc missing from PATH; restore the app's hc command)")
        ok = False
    return ok


def orca_compatibility(m, out):
    executable = orca_bin(m)
    service = m.exists(m.home / SERVICE)
    if not executable:
        if service:
            out("unknown: Orca (local service configured but CLI missing; restore the CLI from Orca.app)")
        return not service

    found = cli_version(m, executable, "orca", "orca cli")
    if not found:
        out("unknown: Orca (CLI version not verified; check orca --version and update via the original manager)")
        return False
    status, text = m.run([executable, "status", "--environment", "local", "--json"],
                         timeout=PROBE_TIMEOUT, cwd=LOCAL_CWD)
    value = None
    if status == 0:
        try:
            reply = strict_json(text)
        except PluginProblem:
            reply = None
        result = reply.get("result") if isinstance(reply, dict) else None
        runtime = result.get("runtime") if isinstance(result, dict) else None
        value = runtime.get("appVersion") if isinstance(runtime, dict) else None
    if not isinstance(value, str) or not re.fullmatch(SEMVER, value):
        if service:
            out(f"unknown: Orca (CLI {found}; local service configured but no running runtime verified; "
                f"inspect it with launchctl print gui/{m.uid}/com.stablyai.orca.serve, then rerun "
                "orca status --environment local --json)")
        else:
            out(f"observed: Orca (CLI {found}; no running runtime verified)")
        return not service
    if found != value:
        out(f"manual: Orca (CLI {found}; local runtime {value}; when safe, run "
            f"launchctl kickstart -k gui/{m.uid}/com.stablyai.orca.serve; this ends Orca terminals)")
        return False
    out(f"compatible: Orca (CLI and local runtime {found})")
    return True


def compatibility(m, check, out):
    """Report installed tools in either mode; no runtime-safe native replacement is known."""
    ok = True
    for tool, label in AGENTS:
        if executable := m.which(tool):
            found = cli_version(m, executable, "codex-cli" if tool == "codex" else tool, label)
            if found:
                out(f"observed: {label} CLI ({found})")
            else:
                out(f"unknown: {label} CLI (version not verified)")
                ok = False
    herdr_ok = herdr_compatibility(m, out)
    orca_ok = orca_compatibility(m, out)
    return ok and herdr_ok and orca_ok


NPM_READ_OPTIONS = ("--logs-max=0", "--timing=false")


def npm_prefix(m, npm, cache):
    status, text = m.run([npm, "prefix", "-g", *NPM_READ_OPTIONS, "--cache", cache],
                         timeout=PROBE_TIMEOUT, cwd=LOCAL_CWD)
    prefix = resolved(text.strip()) if status == 0 and len(text.splitlines()) == 1 else None
    if prefix is None:
        raise PluginProblem("unknown", "could not verify the global npm prefix")
    return prefix


def npm_inventory(m, npm, prefix, cache):
    status, text = m.run([npm, "ls", "-g", "--depth=0", "--json", *NPM_READ_OPTIONS,
                          "--prefix", str(prefix), "--cache", cache], timeout=15, cwd=LOCAL_CWD)
    if status:
        raise PluginProblem("unknown", f"npm ls -g exited {status}")
    inventory = strict_json(text)
    if not isinstance(inventory, dict) or "error" in inventory:
        raise PluginProblem("unknown", "unrecognized global npm inventory")
    # npm's root is the prefix's lib, not its node_modules. Newer npm includes a
    # file: path relative to cwd; older releases may omit this field.
    if "resolved" in inventory:
        found = inventory["resolved"]
        lib = resolved(LOCAL_CWD / found[5:]) if isinstance(found, str) and found.startswith("file:") else None
        if lib != prefix / "lib":
            raise PluginProblem("manual", "npm inventory does not match the verified global prefix")
    if "path" in inventory and resolved(inventory["path"]) != prefix / "lib":
        raise PluginProblem("manual", "npm inventory does not match the verified global prefix")
    packages = inventory.get("dependencies", {})
    if not isinstance(packages, dict):
        raise PluginProblem("unknown", "unrecognized global npm dependencies")
    return packages


class RelayEntry(NamedTuple):
    version: str
    active: Path


def relay_command(m, command):
    if active := m.which(command):
        return active
    local = m.bin / command
    return local if has_path(local) else None


def installed_relay(m, prefix, packages, package, command):
    active = relay_command(m, command)
    lib = prefix / "lib"
    modules = lib / "node_modules"
    directory = modules / package
    native_bin = prefix / "bin" / command
    if package not in packages:
        if active or has_path(directory) or has_path(native_bin):
            raise PluginProblem("manual", "command or package exists outside verified npm inventory")
        return None

    entry = packages[package]
    found = entry.get("version") if isinstance(entry, dict) else None
    if not isinstance(found, str) or not re.fullmatch(SEMVER, found):
        raise PluginProblem("unknown", "npm did not report an installed version")
    source = entry.get("resolved")
    if (entry.get("linked") or entry.get("link") or entry.get("overridden")
            or (isinstance(source, str) and source.startswith("file:"))):
        raise PluginProblem("manual", "npm package is linked or customized; update it via the original manager")
    if "path" in entry and resolved(entry["path"]) != directory:
        raise PluginProblem("manual", "npm package path does not match the verified global prefix")

    # The bootstrap's user-bin link is safe only when it goes through npm's
    # command. A direct link to a package file can go stale on npm replacement.
    active_name = link_name(active)
    if active_name != native_bin:
        active_target = active_name and m.readlink(active_name)
        if not active_target or link_name(active_name.parent / active_target) != native_bin:
            raise PluginProblem("manual", "active command is missing or shadows npm's command")
    target = resolved(native_bin)
    if (resolved(directory) != directory or resolved(native_bin.parent) != native_bin.parent
            or target is None or not target.is_relative_to(directory) or not target.is_file()
            or not os.access(target, os.X_OK) or resolved(active_name) != target):
        raise PluginProblem("manual", "command or package points outside the verified npm installation")
    manifest = directory / "package.json"
    info = json_file(manifest) if resolved(manifest) == manifest else None
    if not isinstance(info, dict) or (info.get("name"), info.get("version")) != (package, found):
        raise PluginProblem("unknown", "npm inventory does not match the package on disk")
    entry_point = info.get("bin")
    if isinstance(entry_point, dict):
        entry_point = entry_point.get(command)
    elif command != package.rsplit("/", 1)[-1]:
        entry_point = None
    if not isinstance(entry_point, str) or not entry_point or resolved(directory / entry_point) != target:
        raise PluginProblem("manual", "active command does not match the package's declared executable")
    return RelayEntry(found, active_name)


def update_relay(m, npm, prefix, cache, packages, pin, check, out):
    package, pinned, command = pin
    label = f"relay adapter {command}"
    before = installed_relay(m, prefix, packages, package, command)
    if before is None:
        out(f"not installed: {label}")
        return True
    if before.version == pinned:
        out(f"current: {label} ({pinned})")
        return True
    if check:
        newer = "reconcile newer version " if version(before.version) > version(pinned) else ""
        out(f"available: {label} ({newer}{before.version} → tested pin {pinned})")
        return False

    if npm_prefix(m, npm, cache) != prefix:
        raise PluginProblem("unknown", "global npm prefix changed before install")
    inventory = npm_inventory(m, npm, prefix, cache)
    if installed_relay(m, prefix, inventory, package, command) != before:
        raise PluginProblem("manual", "installed npm version or active command changed before install")
    status, _ = m.run([npm, "install", "-g", "--prefix", str(prefix), f"{package}@{pinned}",
                       "--ignore-scripts", "--no-force", *NPM_READ_OPTIONS],
                      timeout=300, cwd=LOCAL_CWD)
    if status:
        raise PluginProblem("failed", f"npm install exited {status}; rerun forge update to retry")
    if npm_prefix(m, npm, cache) != prefix:
        raise PluginProblem("unknown", "global npm prefix changed after install")
    inventory = npm_inventory(m, npm, prefix, cache)
    if installed_relay(m, prefix, inventory, package, command) != RelayEntry(pinned, before.active):
        raise PluginProblem("unknown", f"could not verify tested pin {pinned} and preserved command")
    out(f"updated: {label} ({before.version} → {pinned}; new relay sessions use the refreshed adapter)")
    return True


def relay_packages(m, check, result, out):
    """Refresh only independently proved global npm installations, using the synced pins."""
    state = result[0]
    if state == "pending":
        out("available: relay adapters (latest pins will be read after Forge source sync)")
        return False
    if state not in ("current", "updated"):
        out("manual: relay adapters (Forge checkout not verified; no packages changed)")
        return False
    try:
        pins = adapter_pins(m)
    except ValueError as problem:
        out(f"unknown: relay adapters ({problem})")
        return False

    npm = m.which("npm") or shutil.which(str(m.bin / "npm"))
    if not npm:
        ok = True
        for _, _, command in pins.values():
            if relay_command(m, command):
                out(f"manual: relay adapter {command} (npm unavailable; use the original manager)")
                ok = False
            else:
                out(f"not installed: relay adapter {command}")
        return ok

    ok = True
    # npm read commands can otherwise create a cache directory even with logging off.
    with tempfile.TemporaryDirectory(prefix="forge-npm.") as cache:
        try:
            prefix = npm_prefix(m, npm, cache)
            packages = npm_inventory(m, npm, prefix, cache)
        except PluginProblem as problem:
            out(f"{problem.state}: relay adapters ({problem.detail})")
            return False
        for pin in pins.values():
            try:
                ok = update_relay(m, npm, prefix, cache, packages, pin, check, out) and ok
            except PluginProblem as problem:
                out(f"{problem.state}: relay adapter {pin[2]} ({problem.detail})")
                ok = False
            except OSError:
                out(f"unknown: relay adapter {pin[2]} (cannot inspect package or command paths)")
                ok = False
    return ok


def show_update(m, check, out):
    """Update show when its folder exists: pull the clone and run its install.sh there. Show is its own repository (jasonrr/show)."""
    path = show_dir(m)
    if not m.exists(path):
        return True
    if not m.exists(path / ".git"):
        out("manual: show (not a git clone; left alone)")
        return True
    if check:
        (status, head), (asked, tip) = (m.run(["git", "-C", str(path), *args], timeout=30, cwd=path)
                                        for args in (("rev-parse", "HEAD"), ("ls-remote", "origin", "HEAD")))
        head, tip = head.strip(), tip[:40]
        if status or asked or not SHA.fullmatch(head) or not SHA.fullmatch(tip):
            out("installed: show (forge update pulls it)")  # what is new could not be read
            return True
        has = m.run(["git", "-C", str(path), "merge-base", "--is-ancestor", tip, "HEAD"], timeout=30, cwd=path)[0] == 0  # also a clone with commits of its own
        out(f"current: show ({head[:12]})" if has else f"available: show ({head[:12]} → {tip[:12]})")
        return has
    for step, argv in (("git pull", ["git", "-C", str(path), "pull", "--ff-only"]), ("install.sh", ["bash", str(path / "install.sh")])):
        status, _ = m.run(argv, timeout=300, cwd=path)
        if status:
            out(f"failed: show ({step} exited {status})")
            return False
    out("updated: show (pulled; its install.sh ran)")
    return True


def last_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def restart_home(m, out):
    service = f"gui/{m.uid}/com.forge.home"
    if m.run(["launchctl", "print", service], cwd=Path("/"))[0] != 0:
        out("not installed: Web Home (run scripts/install-home.sh, or stop and start your own server)")
        return False
    status, _ = m.run(["launchctl", "kickstart", "-k", service], cwd=Path("/"))
    if status != 0:
        out(f"failed: Web Home (launchctl kickstart exit {status})")  # Machine.run keeps no stderr
        return False
    out("restarted: Web Home (com.forge.home)")
    return True


def restart_agents(m, muster, out):
    """Restart each idle relay agent. The engine checks idle again itself: its refusal "not idle" is a skip."""
    status, text = m.run([muster, "relay", "list", "--json"])
    try:
        relays = json.loads(text)["relays"] if status == 0 else None
    except (ValueError, KeyError, TypeError):
        relays = None
    if not isinstance(relays, list):
        out("failed: relay agents (muster relay list --json could not be read)")
        return False
    ok = True
    for relay in relays:
        if not isinstance(relay, dict) or relay.get("state") == "gone" or not isinstance(relay.get("id"), str):
            continue
        id = relay["id"]
        folder = "".join(c for c in Path(str(relay.get("track") or relay.get("cwd") or "")).name if c.isprintable())
        kind = "".join(c for c in str(relay.get("kind")) if c.isprintable())
        name = f"relay {id} ({kind}, {folder}"
        skipped = f"skipped: {name}; not idle, run again when it is idle)"
        if relay.get("state") != "idle":
            out(skipped)
            continue
        status, text = m.run([muster, "relay", "restart", id, "--idle"])
        if status == 0:
            out(f"restarted: {name})")
        elif last_line(text) == "not idle":
            out(skipped)
        elif last_line(text).startswith("works in the background: "):
            out(f"skipped: {name}; {last_line(text)}; run again when that is over)")
        else:
            out(f"failed: relay {id} ({last_line(text) or f'exit {status}'}); "
                f"if it ended, start it again: muster relay restart {id}")
            ok = False
    return ok


def restart_assistants(m, muster, out):
    """End each idle Forge Assistant; its next message opens the chat again. The engine prints the line for each one."""
    status, text = m.run([muster, "relay", "end-assistants"], timeout=300)
    if status == 2:  # argparse: an older muster has no such command
        out("skipped: Forge Assistant (this muster is older and cannot restart it: run forge update, then this command again)")
        return True
    for line in text.splitlines():
        out(line)
    if status and not any(line.startswith("failed: ") for line in text.splitlines()):
        out(f"failed: Forge Assistant (muster relay end-assistants exit {status})")
    return status == 0


def restart_relay(m, out, agents):
    muster = m.which("muster")
    if muster is None:
        out("not installed: muster")
        return False
    status, text = m.run([muster, "serve", "--restart"])
    if status != 0:
        out(f"failed: muster serve ({last_line(text) or f'exit {status}'})")
        return False
    out("restarted: muster serve" + ("" if agents else " (relay agents keep running)"))
    ok = restart_assistants(m, muster, out)  # after serve: a message that opens the chat again goes through the new one
    return restart_agents(m, muster, out) and ok if agents else ok


def restart(argv, m, out):
    """forge restart [home|relay] [--agents]. Every named part is tried, also after one failed."""
    agents = "--agents" in argv
    names = [arg for arg in argv if arg != "--agents"]
    inside = agents and (os.environ.get("MUSTER_RELAY") or os.environ.get("MUSTER_PANE"))
    if names not in ([], ["home"], ["relay"]) or argv.count("--agents") > 1 or (agents and names == ["home"]) or inside:
        out(USAGE)
        if inside:
            out("forge restart: --agents cannot run inside an agent; run it in your own shell")
        return 2
    m = Machine() if m is None else m
    done = [restart_home(m, out)] if names != ["relay"] else []
    if names != ["home"]:
        done.append(restart_relay(m, out, agents))
    return 0 if all(done) else 1


def main(argv, m=None, out=print):
    argv = list(argv)
    if argv in (["--help"], ["update", "--help"]):
        out(USAGE)
        return 0
    if argv == ["restart", "--help"]:
        out(USAGE)
        return 0
    if argv[:1] == ["restart"]:
        return restart(argv[1:], m, out)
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
        integrations_ok = checkout_integrations(m, check, result, out, refs.get("main"))
        plugins_ok = plugins(m, refs, check, out)
        compatibility_ok = compatibility(m, check, out)
        relay_ok = relay_packages(m, check, result, out)
        show_ok = show_update(m, check, out)
        return 0 if result[0] in ("current", "updated") and all((
            integrations_ok, plugins_ok, compatibility_ok, relay_ok, show_ok)) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
