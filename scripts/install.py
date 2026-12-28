#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["questionary>=2"]
# ///
"""Install everything forge and muster need on this Mac (docs/decisions/2026-12-14-install-script.md).

It checks each part, shows what is done and what is missing, and does the missing parts after one yes.
Every part is a command it runs: it imports nothing from engine/. questionary is imported only inside Questions.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

AGENTS = (("claude", "Claude Code"), ("codex", "Codex"), ("pi", "pi"), ("omp", "omp"))
MULTIPLEXERS = (("herdr-core", "Herdr desktop app (herdr-core)"), ("herdr", "herdr TUI"), ("orca", "Orca"), ("tmux", "tmux"), ("rex", "Rex"))
HERDR_MIN = (0, 9, 3)
HC_MIN = (0, 1, 20)
SHOW_URL = "https://github.com/jasonrr/show"


def package_revision(root):
    """The production commit recorded when unpacking a Forge release."""
    marker = root / ".forge-revision"
    try:
        if marker.is_symlink() or not marker.is_file():
            return None
        data = marker.read_bytes()
    except OSError:
        return None
    return data[:-1].decode("ascii") if re.fullmatch(rb"[0-9a-f]{40}\n", data) else None


class Machine:
    """The only code that touches the machine. Tests pass a fake with the same attributes and methods."""

    def __init__(self):
        self.home = Path.home()
        self.bin = self.home / ".local/bin"
        self.share = self.home / ".local/share/forge"
        self.uid = os.getuid()
        self.platform = sys.platform
        self.memo = {}
        arm = os.uname().machine in ("arm64", "aarch64")
        self.arch = "arm64" if arm or self.run(["sysctl", "-n", "hw.optional.arm64"])[1].strip() == "1" else "x64"
        here = Path(__file__).resolve().parent
        if not (here.parent / ".git").exists():
            self.root = here.parent
            self.primary_root = self.root if self.root == self.share.resolve() / "app" and package_revision(self.root) else None
            return
        common = self._git_common_dir(here)
        self.root = common.parent if common else here.parent
        # The fallback is useful to other Parts, but does not prove where to leave a permanent link.
        self.primary_root = common.parent if common and common.name == ".git" else None

    @staticmethod
    def _git_common_dir(here):
        """Use the installer's repository, not a checkout selected by its caller's Git environment."""
        env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        try:
            result = subprocess.run(
                ["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                capture_output=True, text=True, errors="replace", timeout=120, env=env,
            )
            common = Path(result.stdout.rstrip("\n"))
            if result.returncode == 0 and common.is_absolute():
                common = common.resolve(strict=True)
                if common.is_dir():
                    return common
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            pass
        return None

    def which(self, name):
        """The command's path, or None."""
        return shutil.which(name)

    def run(self, argv, timeout=120, cwd=None, input=None):
        """Run with output captured: (exit code, stdout + stderr). Never raises."""
        try:
            done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, cwd=cwd, input=input)
        except OSError:
            return 127, ""
        except subprocess.TimeoutExpired:
            return 124, ""
        return done.returncode, done.stdout + done.stderr

    def hand(self, argv, cwd=None):
        """Run with the terminal given to the command; its exit code."""
        try:
            return subprocess.run(argv, cwd=cwd).returncode
        except OSError:
            return 127

    def read(self, path):
        """The file's text, or None."""
        try:
            return Path(path).read_text()
        except (OSError, UnicodeDecodeError):
            return None

    def write(self, path, text, mode=None):
        """Write the file, making its folders. With a mode, the file has that mode before the text is in it."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if mode is None:
            Path(path).write_text(text)
            return
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w") as file:
            os.fchmod(fd, mode)  # the file can be an old one with a wider mode
            file.write(text)

    def exists(self, path):
        """Whether anything is at path."""
        return Path(path).exists()

    def executable_file(self, path):
        """Whether path is an executable regular file, not a symlink."""
        path = Path(path)
        return not path.is_symlink() and path.is_file() and os.access(path, os.X_OK)

    def readlink(self, path):
        """The link's target, or None."""
        try:
            return os.readlink(path)
        except OSError:
            return None

    def physical_dir(self, path):
        """An existing directory's canonical path, or None."""
        try:
            path = Path(path)
            return path.resolve(strict=True) if path.is_dir() else None
        except (OSError, RuntimeError):
            return None

    def link(self, src, dst):
        """Make dst a symlink to src, unless a real file or folder is there."""
        dst = Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_symlink():
            dst.unlink()
        elif dst.exists():
            return False
        dst.symlink_to(src)
        return True

    def link_exclusive(self, src, dst):
        """Create a symlink without replacing anything, including a dangling link."""
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(src)
        except OSError:
            return False
        return True

    def fetch(self, url, dest):
        """Download url to dest; whether it worked."""
        return self.run(["curl", "-fsSL", "-o", str(dest), url], timeout=900)[0] == 0

    def sha256(self, path):
        """The file's sha256, in hex."""
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def tmp(self):
        """A new temporary folder."""
        return tempfile.mkdtemp(prefix="forge-install.")

    def install_assistant(self, folder):
        """Publish the whole pinned distribution after verification, keeping the previous target on failure."""
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".download-", dir=folder) as scratch:
            temp = Path(scratch)
            archive = temp / ASSISTANT_ARCHIVE
            if not self.fetch(ASSISTANT_URL, archive):
                print("The pinned Pi-Bolt release could not be downloaded.")
                return False
            if self.sha256(archive) != ASSISTANT_SHA256:
                print("The pinned Pi-Bolt release checksum did not match.")
                return False
            unpacked = temp / ASSISTANT_ARCHIVE.removesuffix(".tar.xz")
            if self.run(["tar", "-xf", str(archive), "-C", scratch])[0] or not assistant_current(self, unpacked / "pi"):
                print("The downloaded Pi-Bolt distribution could not start.")
                return False
            package = folder / ("pi-bolt-" + ASSISTANT_VERSION + "-" + temp.name.removeprefix(".download-"))
            unpacked.rename(package)
            pointer = temp / "bin"
            pointer.symlink_to(package.name, target_is_directory=True)
            try:
                os.replace(pointer, folder / "bin")
            finally:
                if pointer.is_symlink():
                    shutil.rmtree(package)
        return True

    def assistant_agent(self, folder):
        """Make or check the private credential directory without following a link."""
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        stat = folder.stat()
        return not folder.is_symlink() and stat.st_uid == self.uid and not stat.st_mode & 0o077

    def env(self, name):
        """The environment variable, or None."""
        return os.environ.get(name)


class Questions:
    """The questions, through questionary. Tests pass an object with the same five methods instead."""

    def __init__(self):
        import questionary

        self.q = questionary

    @staticmethod
    def _answer(question):
        answer = question.ask()
        if answer is None:  # questionary's answer to Ctrl-C
            raise KeyboardInterrupt
        return answer

    def text(self, message, default=""):
        return self._answer(self.q.text(message, default=default))

    def password(self, message):
        """A question whose answer is not shown."""
        return self._answer(self.q.password(message))

    def select(self, message, choices, default):
        items = [self.q.Choice(title=label, value=value) for value, label in choices]
        values = [value for value, _ in choices]
        return self._answer(self.q.select(message, choices=items, default=default if default in values else None))

    def confirm(self, message, default):
        return self._answer(self.q.confirm(message, default=default))

    def checkbox(self, message, choices, ticked):
        items = [self.q.Choice(title=label, value=value, checked=value in ticked) for value, label in choices]
        return self._answer(self.q.checkbox(message, choices=items))


class Part:
    """One thing the machine needs: when the answers call for it, how to check it, how to do it."""

    def __init__(self, key, title, when, check, act, needs=(), optional=False):
        self.key, self.title, self.when, self.check, self.act = key, title, when, check, act
        self.needs, self.optional = needs, optional


PARTS = []


def settings_path(m):
    """Where muster keeps its settings."""
    return Path(m.env("MUSTER_HOME") or m.home / ".muster") / "config.toml"


def setting(m, name):
    """Read the top-level string from muster settings."""
    text = m.read(settings_path(m)) or ""
    if sys.version_info >= (3, 11):
        import tomllib
        try:
            value = tomllib.loads(text).get(name)
        except tomllib.TOMLDecodeError:
            return None
        return value if isinstance(value, str) else None
    # Python 3.9 and 3.10 have no tomllib. Only the simple names and values used by configure.
    found = re.search(r"""^[ \t]*(["']?)""" + re.escape(name) + r"""\1\s*=\s*(["'])(.*?)\2""", text, re.M)
    return found[3] if found else None


def configured_destination(m):
    """An existing settings file defaults to herdr. A new installation has no preference."""
    if m.read(settings_path(m)) is None:
        return None
    return setting(m, "multiplexer") or "herdr"


def orca_bin(m):
    """Orca's command, or None."""
    app = "/Applications/Orca.app/Contents/Resources/bin/orca"
    return m.which("orca") or (app if m.exists(app) else None)


def detected_terminals(m):
    """The terminal integrations found without starting a session."""
    there = {"herdr-core": m.which("hc"), "herdr": m.which("herdr"), "orca": orca_bin(m),
             "rex": m.which("rex"), "tmux": m.which("tmux")}
    return [key for key, _ in MULTIPLEXERS if there[key]]


def survey(m):
    """What is on the machine, as default answers."""
    return {
        "assistant": m.exists(assistant_folder(m) / "bin/pi"),
        "agents": [key for key, _ in AGENTS if m.which(key)],
        "multiplexers": detected_terminals(m),
        "starts": configured_destination(m),
        "home": m.exists(m.home / "Library/LaunchAgents/com.forge.home.plist"),
        "terminal": m.exists(agent_plist(m, TERMINAL_AGENT)),
        "sandboxed": bool(m.which("srt")),
        "show": m.exists(show_dir(m) / "install.sh"),
    }


def labelled(pairs, found):
    """(value, label) pairs whose label says whether each is installed."""
    return [(key, name + "   " + ("installed" if key in found else "not installed")) for key, name in pairs]


def agent_labels(m):
    """(agent, label) pairs whose label says whether each is installed and signed in."""
    def state(key):
        if not installed(m, key):
            return "not installed"
        return "installed, signed in" if signed_in(m, key) else "installed"
    return [(key, name + "   " + state(key)) for key, name in AGENTS]


def pick(ask, message, choices, found):
    """A checkbox that asks again until at least one is ticked."""
    while True:
        picked = ask.checkbox(message, choices, found)
        if picked:
            return picked
        print("Pick at least one.")


def ask_answers(m, ask, found):
    """The questions, each starting from what is on the machine. The browser terminal question comes only with a
    multiplexer that has a link, the show question only with the Herdr desktop app."""
    agents = pick(ask, "Which agents will you use?", agent_labels(m), found["agents"])
    multiplexers = ask.checkbox("Which terminal integrations will you use? Leave empty for relay (Full access).",
                                labelled(MULTIPLEXERS, found["multiplexers"]), found["multiplexers"])
    picked = [(key, name) for key, name in MULTIPLEXERS if key in multiplexers]
    saved = found["starts"]
    starts = saved if saved in multiplexers else next(iter(multiplexers), "relay")
    if len(picked) > 1:
        starts = ask.select("Which one starts new work?", picked, starts)
    if saved and saved != starts and not ask.confirm(f"Change where new work starts from {saved} to {starts}?", False):
        starts = saved
    if starts == "relay":
        print("The relay starts Full access runs without a terminal multiplexer.")
    home = ask.confirm("Web Home, to see and drive work from a browser or phone?", found["home"])
    terminal = any(key in TERMINALS for key in multiplexers) and ask.confirm(
        "A terminal in the browser, to finish a command an agent cannot run (a sudo password, a login) "
        "from Home or your phone?", found["terminal"])
    sandboxed = ask.confirm("Sandboxed runs (agents shut in, with no network)?", found["sandboxed"])
    if sandboxed and starts == "relay":
        print("Sandboxed roles need a terminal to run the sandbox wrapper. The relay supports Full access only.")
        choices = [*MULTIPLEXERS, ("relay", "Keep relay and skip Sandboxed runs")]
        target = ask.select("Where should new work start?", choices, next(iter(multiplexers), "relay"))
        if target == "relay" or (saved and saved != target and not ask.confirm(
                f"Change where new work starts from {saved} to {target}?", False)):
            sandboxed = False
        else:
            starts = target
            if target not in multiplexers:
                multiplexers.append(target)
    show = "herdr-core" in multiplexers and ask.confirm(
        "Show, to draw charts and pages beside an agent in the Herdr desktop app?", found["show"])
    reconfigure_assistant = False
    if assistant_supported(m):
        if assistant_check(m, {})[0] == "done":
            assistant = True
            reconfigure_assistant = ask.confirm("Change the Forge assistant’s provider, model or access?", False)
        else:
            assistant = ask.confirm("Set up the Forge assistant with a private provider login?", True)
    else:
        assistant = False
        if m.platform == "darwin":
            print("Forge Assistant requires a Mac with Apple silicon. Setup can continue.")
    return {"assistant": assistant, "reconfigure_assistant": reconfigure_assistant, "agents": agents, "multiplexers": multiplexers, "starts": starts, "home": home, "sandboxed": sandboxed,
            "show": show, "terminal": terminal}


def listing(m, a):
    """(part, state, detail) for each part the answers call for."""
    return [(part,) + tuple(part.check(m, a)) for part in PARTS if part.when(a)]


def show(rows, out):
    """Print the list."""
    out("Forge on this machine")
    out("")
    for _, state, detail in rows:
        out("  " + state.ljust(9) + detail)


def work(m, a, ask, out):
    """Do each missing part in order; the keys of the parts that did not end done."""
    left = set()
    for part in PARTS:
        if not part.when(a):
            continue
        state, detail = part.check(m, a)
        if state == "done":
            continue
        if state == "cannot":
            out(part.title + " ... cannot: " + detail)
            if not part.optional:
                left.add(part.key)
            continue
        need = next((p for p in PARTS if p.key in part.needs and p.key in left), None)
        if need:
            out(part.title + " ... skipped: needs " + need.title)
            left.add(part.key)
            continue
        out(part.title + " ...")
        worked = part.act(m, a, ask)
        state, detail = part.check(m, a)
        # An optional part that is always "old" (show) ends well when its act did.
        if not worked or (state != "done" and not (part.optional and state == "old")):
            out(part.title + " ... failed: " + detail)
            left.add(part.key)
        else:
            out(part.title + " ... done")
    return left


def settled(row):
    """Whether a row needs nothing more: done, or an optional part that cannot be done here."""
    part, state, _ = row
    return state == "done" or (part.optional and state == "cannot")


def version(text):
    """The first version number in text as a tuple of ints, or ()."""
    found = re.search(r"\d+(\.\d+)*", text or "")
    return tuple(int(n) for n in found.group(0).split(".")) if found else ()


JSON = json.JSONDecoder()


def parsed(text):
    """The JSON value text starts with, or None. Machine.run puts stderr after stdout, so the rest is ignored."""
    try:
        return JSON.raw_decode(text.lstrip())[0]
    except (AttributeError, ValueError):
        return None


def installer(m, url):
    """Download an install script and run it; a failed download runs nothing."""
    dest = Path(m.tmp()) / "install.sh"
    return m.fetch(url, dest) and m.hand(["bash", str(dest)]) == 0


def linked(m, name, src):
    """Link src into m.bin as name; false, with a message, when a real file is there."""
    if not m.link(src, m.bin / name):
        print("%s is a real file, not a link: move it away and run this again" % (m.bin / name))
        return False
    return True


def checked(m, sums, path):
    """Whether the sums file names path's file with the file's sha256."""
    for line in (m.read(sums) or "").splitlines():
        words = line.split()
        if len(words) == 2 and words[1] == path.name:
            return words[0] == m.sha256(path)
    return False


def node_check(m, a):
    """node 22 or later, with npm."""
    if not m.which("node"):
        return "missing", "node"
    found = version(m.run(["node", "--version"])[1])
    detail = "node " + ".".join(str(n) for n in found) if found else "node"
    if found < (22,):
        return "old", detail
    return ("done" if m.which("npm") else "missing"), detail


def node_act(m, a, ask):
    """Install the latest LTS node from nodejs.org, checked against its sums, and link node, npm and npx."""
    tmp = Path(m.tmp())
    index = tmp / "index.json"
    if not m.fetch("https://nodejs.org/dist/index.json", index):
        return False
    try:
        release = next(entry["version"] for entry in json.loads(m.read(index)) if entry.get("lts"))
    except (TypeError, ValueError, KeyError, AttributeError, StopIteration):
        return False
    name = "node-%s-darwin-%s" % (release, m.arch)
    base = "https://nodejs.org/dist/%s/" % release
    tarball, sums = tmp / (name + ".tar.gz"), tmp / "SHASUMS256.txt"
    if not (m.fetch(base + tarball.name, tarball) and m.fetch(base + sums.name, sums) and checked(m, sums, tarball)):
        return False
    if m.run(["mkdir", "-p", str(m.share)])[0] != 0:
        return False
    m.run(["rm", "-rf", str(m.share / name)])
    if m.run(["tar", "-xzf", str(tarball), "-C", str(m.share)], timeout=300)[0] != 0:
        return False
    m.run(["rm", "-rf", str(m.share / "node")])
    if m.run(["mv", str(m.share / name), str(m.share / "node")])[0] != 0:
        return False
    return all(linked(m, n, m.share / "node" / "bin" / n) for n in ("node", "npm", "npx"))


def gh_act(m, a, ask):
    """Install the latest gh from GitHub, checked against its sums, and link it."""
    out = m.run(["curl", "-sI", "-o", "/dev/null", "-w", "%{redirect_url}",
                 "https://github.com/cli/cli/releases/latest"])[1]
    found = re.search(r"/tag/v([0-9][0-9.]*)$", out.strip())
    if not found:
        return False
    release = found.group(1)
    name = "gh_%s_macOS_%s" % (release, "arm64" if m.arch == "arm64" else "amd64")
    base = "https://github.com/cli/cli/releases/download/v%s/" % release
    tmp = Path(m.tmp())
    zipped, sums = tmp / (name + ".zip"), tmp / ("gh_%s_checksums.txt" % release)
    if not (m.fetch(base + zipped.name, zipped) and m.fetch(base + sums.name, sums) and checked(m, sums, zipped)):
        return False
    if m.run(["unzip", "-q", "-o", str(zipped), "-d", str(m.share)])[0] != 0:
        return False
    m.run(["rm", "-rf", str(m.share / "gh")])
    if m.run(["mv", str(m.share / name), str(m.share / "gh")])[0] != 0:
        return False
    return linked(m, "gh", m.share / "gh" / "bin" / "gh")


def always(a):
    """Every answer calls for it."""
    return True


PARTS += [
    Part("node", "Install node", always, node_check, node_act),
    Part("gh", "Install gh", always, lambda m, a: ("done" if m.which("gh") else "missing", "gh"), gh_act),
    Part("gh-signin", "Sign in to GitHub", always,
         lambda m, a: ("done" if m.run(["gh", "auth", "status"])[0] == 0 else "missing", "gh, signed in"),
         lambda m, a, ask: m.hand(["gh", "auth", "login"]) == 0, needs=("gh",)),
]

INSTALLERS = {"claude": "https://claude.ai/install.sh", "codex": "https://chatgpt.com/codex/install.sh",
              "pi": "https://pi.dev/install.sh", "omp": "https://omp.sh/install"}
NAMES = dict(AGENTS)


def installed(m, agent):
    """Whether the agent is on the PATH."""
    return bool(m.which(agent))


OMP_SIGNED_IN_SQL = "select count(*) from auth_credentials where disabled_cause is null"


def signed_in(m, agent):
    """Whether the agent is signed in. omp: a count of the enabled rows of its credential store (sqlite), never
    `omp auth export`, which prints every credential."""
    if agent == "claude":
        code, out = m.run(["claude", "auth", "status"])
        answer = parsed(out)
        return code == 0 and (answer.get("loggedIn") is True if isinstance(answer, dict) else True)
    if agent == "codex":
        return m.run(["codex", "login", "status"])[0] == 0
    if agent == "omp":
        if "omp-signed-in" not in m.memo:
            store = Path(m.env("PI_CODING_AGENT_DIR") or m.home / ".omp/agent") / "agent.db"
            code, text = m.run(["sqlite3", "-readonly", str(store), OMP_SIGNED_IN_SQL])
            m.memo["omp-signed-in"] = code == 0 and text.strip().isdigit() and int(text.strip()) > 0
        return m.memo["omp-signed-in"]
    answer = parsed(m.read(m.home / ".pi/agent/auth.json"))
    return isinstance(answer, dict) and bool(answer)


def sign_in(m, agent, ask):
    """Give the terminal to the agent's sign-in."""
    if agent == "claude":
        return m.hand(["claude", "auth", "login"]) == 0
    if agent == "codex":
        return m.hand(["codex", "login"]) == 0
    if agent == "omp":
        m.memo.pop("omp-signed-in", None)
        return m.hand(["omp", "login"]) == 0
    provider = ask.text("Which provider does pi sign in to? (for example anthropic)").strip()
    return bool(provider) and m.hand(["pi", "auth", "login", provider]) == 0


def signin_check(m, agent):
    """The sign-in row; none of the commands run when the agent is not on the PATH."""
    if installed(m, agent) and signed_in(m, agent):
        return "done", NAMES[agent] + ", signed in"
    return "missing", NAMES[agent] + ", not signed in"


PLUGIN_INSTALL = {
    "claude": ([["claude", "plugin", "marketplace", "add", "jasonrr/forge"]],
               [["claude", "plugin", "install", "forge@forge"]]),
    # upgrade: an old marketplace snapshot would install an old forge (docs/learnings/releases-and-github.md,
    # "codex plugin marketplace upgrade only refreshes Git marketplace snapshots")
    "codex": ([["codex", "plugin", "marketplace", "add", "jasonrr/forge@production"],
               ["codex", "plugin", "marketplace", "upgrade", "forge"]],
              [["codex", "plugin", "add", "forge@forge"]]),
    "omp": ([["omp", "plugin", "marketplace", "add", "jasonrr/forge"]], [["omp", "plugin", "install", "forge@forge"]]),
    "pi": ([], [["pi", "install", "git:github.com/jasonrr/forge"]]),
}
CLAUDE_UPDATE = [["claude", "plugin", "marketplace", "update", "forge"], ["claude", "plugin", "update", "forge@forge"]]


def claude_plugin(m):
    """Claude Code's forge plugin: missing, old when it is behind production, or done."""
    detail = "Forge plugin in Claude Code"
    out = m.run(["claude", "plugin", "list"], timeout=60)[1]
    if "forge@forge" not in out:
        return "missing", detail
    entry = re.split(r"\n\s*\n", out.split("forge@forge", 1)[1], maxsplit=1)[0]
    found = re.search(r"Version:\s*([0-9a-f]{7,40})", entry)
    code, refs = m.run(["git", "ls-remote", "https://github.com/jasonrr/forge", "refs/heads/production"])
    if not found or code != 0 or not refs.split():
        return "done", detail
    hexv, commit = found.group(1), refs.split()[0]
    if commit[:len(hexv)] == hexv:
        return "done", detail
    return "old", "%s (%s, production is %s)" % (detail, hexv, commit[:8])


def plugin_check(m, agent):
    """The forge plugin row for the agent."""
    if agent == "claude":
        return claude_plugin(m)
    if agent == "codex":
        there = re.search(r"^forge@forge\s+installed", m.run(["codex", "plugin", "list", "-m", "forge"])[1], re.M)
    elif agent == "omp":
        listed = parsed(m.run(["omp", "plugin", "list", "--json"])[1])
        entries = listed.get("marketplace") if isinstance(listed, dict) else None
        there = isinstance(entries, list) and any(isinstance(e, dict) and e.get("id") == "forge@forge" for e in entries)
    else:
        there = "git:github.com/jasonrr/forge" in (m.read(m.home / ".pi/agent/settings.json") or "")
    return ("done" if there else "missing"), "Forge plugin in " + NAMES[agent]


def plugin_act(m, agent):
    """Update the plugin when it is old, else install it; whether the last command exited 0."""
    if plugin_check(m, agent)[0] == "old":
        first, steps = [], CLAUDE_UPDATE
    else:
        first, steps = PLUGIN_INSTALL[agent]
    for argv in first:
        m.run(argv, timeout=300)  # exit ignored: add fails when the marketplace is there, upgrade on a local one
    return all(m.run(argv, timeout=300)[0] == 0 for argv in steps)


def agent_parts(key, name):
    """The install, sign-in and forge plugin parts of one agent."""
    def picked(a):
        return key in a["agents"]
    return [
        Part(key, "Install " + name, picked, lambda m, a: ("done" if installed(m, key) else "missing", name),
             lambda m, a, ask: installer(m, INSTALLERS[key])),
        Part(key + "-signin", "Sign in to " + name, picked, lambda m, a: signin_check(m, key),
             lambda m, a, ask: sign_in(m, key, ask), needs=(key,)),
        Part(key + "-plugin", "Install the forge plugin in " + name, picked, lambda m, a: plugin_check(m, key),
             lambda m, a, ask: plugin_act(m, key), needs=(key,)),
    ]


PARTS += [part for key, name in AGENTS for part in agent_parts(key, name)]


def multiplexer(key):
    """Whether the answers pick this multiplexer."""
    return lambda a: key in a["multiplexers"]


def versioned(m, command, least, name, before=" "):
    """missing, old or done for a command with --version; the detail names the version when there is one."""
    if not m.which(command):
        return "missing", name
    found = version(m.run([command, "--version"])[1])
    detail = name + before + ".".join(str(n) for n in found) if found else name
    return ("done" if found >= least else "old"), detail


def herdr_app_installed(m):
    apps = ("/Applications/Herdr.app", m.home / "Applications/Herdr.app")
    return m.which("herdr-app") or any(m.exists(app) for app in apps)


def herdr_core_check(m, a):
    """Check the hc floor and the app itself."""
    state, detail = versioned(m, "hc", HC_MIN, "Herdr desktop app", ", hc ")
    if state == "done" and not herdr_app_installed(m):
        state = "missing"
    return state, detail


def orca_act(m, a, ask):
    """Copy Orca.app from its latest disk image into /Applications."""
    if m.exists("/Applications/Orca.app"):
        print("Orca.app is already in /Applications; update it from Orca itself")
        return False
    name = "orca-macos-%s.dmg" % m.arch
    dmg = Path(m.tmp()) / name
    if not m.fetch("https://github.com/stablyai/orca/releases/latest/download/" + name, dmg):
        return False
    mnt = Path(m.tmp()) / "mnt"
    m.run(["mkdir", "-p", str(mnt)])
    if m.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mnt), str(dmg)], timeout=300)[0]:
        return False
    copied = m.run(["cp", "-R", str(mnt / "Orca.app"), "/Applications/"], timeout=300)[0] == 0
    m.run(["hdiutil", "detach", str(mnt)])
    return copied


def fzf_act(m, a, ask):
    """Clone fzf, download its binary only, and link it."""
    dest = m.share / "fzf"
    if not m.exists(dest):
        if m.run(["git", "clone", "--depth", "1", "https://github.com/junegunn/fzf", str(dest)], timeout=300)[0]:
            return False
    if m.run([str(dest / "install"), "--bin"], timeout=300)[0]:
        return False
    return linked(m, "fzf", dest / "bin" / "fzf")


def mods_check(m, a):
    """Keep the current mod linked and retire only this checkout's old forge-show link and legacy Home link."""
    mods = Path(m.env("HERDR_APP_HOME") or m.home / ".config/herdr-app") / "mods"
    src = m.root / "herdr/mods"
    name = "Herdr mod: forge-open"
    dst = mods / "forge-open"
    target = m.readlink(dst)
    if target is None and not m.exists(dst):
        return "missing", name
    actual = m.physical_dir(dst) if target is not None else None
    if actual is None or actual != m.physical_dir(src / "forge-open"):
        return "cannot", f"{name} ({dst} already exists and will not be replaced)"
    if (m.readlink(mods / "forge-show") or "").rstrip("/") == str(src / "forge-show"):
        return "missing", f"{name} (retire old forge-show link)"
    legacy = m.readlink(mods / "forge")
    if legacy:
        parent, leaf = os.path.split(legacy.rstrip("/"))
        if leaf == "forge":
            actual = m.physical_dir(mods / parent)
            if actual is not None and actual == m.physical_dir(src):
                return "missing", f"{name} (retire legacy Home link)"
    return "done", name


def show_dir(m):
    """Where show is cloned. Show is its own repository (SHOW_URL); forge knows only this address and this folder."""
    return m.home / ".local/share/show"


def show_wanted(a):
    """The show question was answered yes, and the Herdr desktop app is picked."""
    return bool(a.get("show")) and "herdr-core" in a["multiplexers"]


def show_check(m, a):
    """No folder: missing. A folder that is not a git clone: cannot, and it is left alone. A clone: always "old", so each
    run pulls and runs install.sh again (safe to repeat, and what forge update does): there is no done state."""
    dest = show_dir(m)
    if not m.exists(dest):
        return "missing", "show"
    if not m.exists(dest / ".git"):
        return "cannot", "manual: show (not a git clone; left alone)"
    return "old", "show, update"


def show_act(m, a, ask):
    """Clone show, or pull it when it is there, then run its install.sh in its folder."""
    dest = show_dir(m)
    if m.exists(dest) and not m.exists(dest / ".git"):
        return False
    step = ["git", "-C", str(dest), "pull", "--ff-only"] if m.exists(dest) else ["git", "clone", SHOW_URL, str(dest)]
    return m.run(step, timeout=300)[0] == 0 and m.hand(["bash", str(dest / "install.sh")], cwd=str(dest)) == 0


def present(name, there):
    """done or missing, with name as the detail."""
    return ("done" if there else "missing"), name


SERVICE = "Library/LaunchAgents/com.stablyai.orca.serve.plist"


PARTS += [
    Part("tmux", "Install tmux", multiplexer("tmux"),
         lambda m, a: present("tmux", m.which("tmux")),
         lambda m, a, ask: m.run(["brew", "install", "tmux"], timeout=600)[0] == 0),
    Part("rex", "Install Rex", multiplexer("rex"),
         lambda m, a: present("rex", m.which("rex")),
         lambda m, a, ask: m.run(["brew", "install", "--cask", "rex-app"], timeout=600)[0] == 0),
    Part("herdr", "Install the herdr TUI", multiplexer("herdr"),
         lambda m, a: versioned(m, "herdr", HERDR_MIN, "herdr TUI"),
         lambda m, a, ask: installer(m, "https://herdr.dev/install.sh")),
    Part("orca", "Install Orca", multiplexer("orca"), lambda m, a: present("Orca", orca_bin(m)), orca_act),
    Part("orca-service", "Install Orca's service", multiplexer("orca"),
         lambda m, a: present("Orca's service", m.exists(m.home / SERVICE)),
         lambda m, a, ask: m.run([orca_bin(m), "serve", "service", "install"])[0] == 0, needs=("orca",)),
    Part("herdr-core", "Install the Herdr desktop app", multiplexer("herdr-core"), herdr_core_check,
         lambda m, a, ask: installer(m, "https://releases.herdr.dev/app/install.sh")),
    Part("terminal-browser", "Install terminal-browser", multiplexer("herdr-core"),
         lambda m, a: present("terminal-browser", m.which("terminal-browser")),
         lambda m, a, ask: installer(m, "https://terminal-browser.sh/install")),
    Part("fzf", "Install fzf", multiplexer("herdr-core"), lambda m, a: present("fzf", m.which("fzf")), fzf_act),
    Part("herdr-mods", "Link the Herdr mod", multiplexer("herdr-core"), mods_check,
         lambda m, a, ask: m.run(["bash", str(m.root / "scripts/install-herdr-mod.sh")])[0] == 0,
         needs=("herdr-core",)),
    Part("show", "Install show", show_wanted, show_check, show_act, needs=("herdr-core",), optional=True),
]


def muster_check(m, a):
    """The muster command, installed from this checkout's engine/."""
    if not m.which("muster"):
        return "missing", "muster command"
    py = Path(m.run(["uv", "tool", "dir"])[1].strip()) / "hermes-muster" / "bin" / "python"
    prompts = m.run([str(py), "-I", "-c", "from muster import config; print(config.PROMPTS)"])[1].strip()
    if prompts != str(m.root / "engine" / "prompts"):
        return "old", "muster command (reads another checkout)"
    return "done", "muster command"


def muster_act(m, a, ask):
    """Install muster from this checkout, again when another install is there."""
    again = ["--reinstall"] if m.which("muster") else []
    return m.run(["uv", "tool", "install", "--editable", str(m.root / "engine")] + again, timeout=600)[0] == 0


def settings_match(m, a):
    """Whether the settings name the multiplexer that starts work and one of the agents (missing lines: defaults)."""
    starts, agent = configured_destination(m), setting(m, "agent_kind") or "claude"
    return starts is not None and starts == a["starts"] and agent in a["agents"]


def settings_check(m, a):
    """muster's settings: readable by muster tick, and matching the answers."""
    starts = a["starts"]
    if (starts and starts != "relay" and "multiplexers" in a
            and starts not in a["multiplexers"] and starts not in detected_terminals(m)):
        return "cannot", f"Saved destination {starts} was not found. Select it to install it or change where work starts."
    ok = starts is not None and m.run(["muster", "tick", "--dry-run"], timeout=180)[0] in (0, 1)
    ok = ok and settings_match(m, a)
    return ("done" if ok else "missing"), "muster settings (%s)" % settings_path(m)


def settings_act(m, a, ask):
    """Say what to pick, then give the terminal to muster configure."""
    if not settings_match(m, a):
        print('When it asks, pick multiplexer "%s" and agent_kind "%s".' % (a["starts"], a["agents"][0]))
    return m.hand(["muster", "configure"]) == 0


TIMERS = (("com.forge.muster-tick", "tick", 60), ("com.forge.muster-flush", "flush", 60),
          ("com.forge.muster-cleanup", "cleanup", 300))


def escaped(text):
    """text with &, < and > escaped for XML."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def plist(label, args, env, extra):
    """A launchd agent's plist, as scripts/install-home.sh writes one."""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">',
             '<plist version="1.0"><dict>',
             "<key>Label</key><string>%s</string>" % escaped(label),
             "<key>ProgramArguments</key><array>"]
    lines += ["<string>%s</string>" % escaped(arg) for arg in args]
    lines += ["</array>", "<key>EnvironmentVariables</key><dict>"]
    lines += ["<key>%s</key><string>%s</string>" % (escaped(k), escaped(v)) for k, v in env.items()]
    lines += ["</dict>", extra, "</dict></plist>"]
    return "\n".join(lines) + "\n"


def pause(seconds):
    """Sleep; the test replaces it."""
    time.sleep(seconds)


def agent_plist(m, label):
    """Where the launchd agent's plist is."""
    return m.home / "Library/LaunchAgents" / (label + ".plist")


def timers_check(m, a):
    """The three timers: all three in the crontab, or all three loaded in launchd."""
    live = [line for line in m.run(["crontab", "-l"])[1].splitlines() if not line.lstrip().startswith("#")]
    if all(any("muster " + command in line for line in live) for _, command, _ in TIMERS):
        return "done", "Timers: tick, flush, cleanup (in your crontab)"
    there = all(m.run(["launchctl", "print", "gui/%d/%s" % (m.uid, label)])[0] == 0
                and m.exists(agent_plist(m, label)) for label, _, _ in TIMERS)
    return present("Timers: tick, flush, cleanup", there)


def timer_plist(m, label, command, every):
    """The plist of one timer, run from the home folder (docs/learnings/sandbox.md, "muster: srt-start-folder")."""
    env = {"PATH": os.environ["PATH"], "HOME": str(m.home)}
    if m.env("MUSTER_HOME"):
        env["MUSTER_HOME"] = m.env("MUSTER_HOME")
    log = escaped(m.home / "Library/Logs" / ("forge-" + label.split(".")[-1] + ".log"))
    extra = ("<key>StartInterval</key><integer>%d</integer><key>RunAtLoad</key><false/>"
             "<key>WorkingDirectory</key><string>%s</string><key>StandardOutPath</key><string>%s</string>"
             "<key>StandardErrorPath</key><string>%s</string>" % (every, escaped(m.home), log, log))
    return plist(label, [m.which("muster"), command], env, extra)


def load_agent(m, label, text):
    """Write a launchd agent's plist and load it, as scripts/install-home.sh loads com.forge.home; whether it loaded."""
    path, target = agent_plist(m, label), "gui/%d/%s" % (m.uid, label)
    m.write(path, text)
    m.run(["launchctl", "bootout", target])
    for _ in range(10):
        if m.run(["launchctl", "print", target])[0] != 0:
            break
        pause(0.3)
    return m.run(["launchctl", "bootstrap", "gui/%d" % m.uid, str(path)])[0] == 0


def timers_act(m, a, ask):
    """Write and load the three timers."""
    return all(load_agent(m, label, timer_plist(m, label, command, every)) for label, command, every in TIMERS)


def forge_check(m, a):
    """Only accept the launcher from the package or primary checkout at the fixed install path."""
    src = m.primary_root / "scripts/forge" if m.primary_root is not None else None
    dst = m.bin / "forge"
    if (src is None or not m.executable_file(src)
            or "# forge-updater: jasonrr/forge" not in (m.read(src) or "").splitlines()):
        return "cannot", "Forge command: update the Forge main checkout, then run bash scripts/install.sh there"
    target = m.readlink(dst)
    if target == str(src):
        return "done", "Forge command (%s)" % dst
    if target is not None or m.exists(dst):
        return "cannot", "Forge command: %s already exists and will not be replaced" % dst
    return "missing", "Forge command (%s)" % dst


def forge_act(m, a, ask):
    state, _ = forge_check(m, a)
    return state == "done" or (state == "missing" and m.link_exclusive(m.primary_root / "scripts/forge", m.bin / "forge"))


PARTS += [
    Part("muster", "Install muster", always, muster_check, muster_act),
    Part("forge", "Link the Forge command", always, forge_check, forge_act),
    Part("muster-settings", "Write muster's settings", always, settings_check, settings_act,
         needs=("muster", "gh-signin")),
    Part("timers", "Add the three timers", always, timers_check, timers_act, needs=("muster", "muster-settings")),
]

# omp needs no adapter (`omp --mode acp`).
ADAPTER_AGENTS = ("claude", "codex", "pi")
REQUIREMENTS_PATH = "scripts/forge-requirements.json"
NPM_NAME = re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*")
EXECUTABLE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
VERSION_NUMBER = r"(?:0|[1-9][0-9]{0,15})"
RELEASE_VERSION = VERSION_NUMBER + (r"\." + VERSION_NUMBER) * 2
SRT = ("@anthropic-ai/sandbox-runtime", "0.0.83", "srt")


def adapter_pins(m):
    """Read the current checkout's adapter packages, exact versions and executable names."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError
        return result

    try:
        data = json.loads(m.read(m.root / REQUIREMENTS_PATH), object_pairs_hook=unique)
        if not isinstance(data, dict) or data.keys() != {"adapters"}:
            raise ValueError
        adapters = data["adapters"]
        if not isinstance(adapters, dict) or adapters.keys() != set(ADAPTER_AGENTS):
            raise ValueError
        pins = {}
        for agent in ADAPTER_AGENTS:
            entry = adapters[agent]
            if not isinstance(entry, list) or len(entry) != 3 or not all(isinstance(x, str) for x in entry):
                raise ValueError
            package, pinned, command = entry
            if (len(package) > 214 or not NPM_NAME.fullmatch(package)
                    or package.rsplit("/", 1)[-1] in ("node_modules", "favicon.ico")
                    or not re.fullmatch(RELEASE_VERSION, pinned) or not EXECUTABLE_NAME.fullmatch(command)):
                raise ValueError
            pins[agent] = package, pinned, command
        if any(len({entry[index] for entry in pins.values()}) != len(pins) for index in (0, 2)):
            raise ValueError
    except (TypeError, ValueError, RecursionError):
        raise ValueError("missing or invalid " + REQUIREMENTS_PATH) from None
    return pins


def npm_has(m, package, version):
    """Whether npm's global folder holds this version of the package."""
    result = parsed(m.run(["npm", "ls", "-g", "--depth=0", "--json"])[1])
    dependencies = result.get("dependencies") if isinstance(result, dict) else None
    entry = dependencies.get(package) if isinstance(dependencies, dict) else None
    return isinstance(entry, dict) and entry.get("version") == version


def npm_global(m, package, version, command):
    """Install the package globally and link its command into m.bin, where muster looks (core.prepare_env)."""
    if m.run(["npm", "i", "-g", "%s@%s" % (package, version)], timeout=600)[0] != 0:
        return False
    code, output = m.run(["npm", "prefix", "-g"])
    prefix = Path(output.partition("\n")[0])
    if code or not prefix.is_absolute():
        return False
    src = prefix / "bin" / command
    return m.bin / command == src or linked(m, command, src)


def home_args(m):
    """The ProgramArguments of web Home's plist, unescaped, or [] with no file."""
    text = m.read(m.home / "Library/LaunchAgents/com.forge.home.plist") or ""
    _, _, rest = text.partition("<key>ProgramArguments</key>")
    found = re.findall(r"<string>(.*?)</string>", rest.split("</array>", 1)[0], re.S)
    return [s.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&") for s in found]


def home_arg(m, flag):
    """The value after flag in web Home's arguments, or None."""
    args = home_args(m)
    return args[args.index(flag) + 1] if flag in args[:-1] else None


def home_links(m):
    """Every value after a --link in web Home's arguments, in order."""
    args = home_args(m)
    return [args[i + 1] for i, v in enumerate(args[:-1]) if v == "--link"]


def tailnet_name(m):
    """This machine's tailnet name in web Home's arguments, or None."""
    return home_arg(m, "--name") or urlparse(home_arg(m, "--origin") or "").hostname


def home_check(m, a):
    """Web Home loaded in launchd; the detail says its port and where it opens agents."""
    if m.run(["launchctl", "print", "gui/%d/com.forge.home" % m.uid])[0] != 0:
        return "missing", "Web Home"
    where = "the relay" if home_arg(m, "--multiplexer") == "relay" else "the Herdr desktop app"
    return "done", "Web Home (port %s, opens agents on %s)" % (home_arg(m, "--port") or 8801, where)


def home_act(m, a, ask):
    """Run install-home.sh, keeping the login and port an old plist holds."""
    args = ["bash", str(m.root / "scripts/install-home.sh"), "--multiplexer",
            home_arg(m, "--multiplexer") or ("herdr-app" if "herdr-core" in a["multiplexers"] else "relay")]
    allow = home_arg(m, "--allow")
    if allow is None and m.which("tailscale"):
        allow = ask.text("Tailscale login that may open web Home from your other devices (blank: this machine only)")
    if allow:
        args += ["--allow", allow]
    name = tailnet_name(m)
    if name:
        args += ["--name", name]
    if home_arg(m, "--port"):
        args += ["--port", home_arg(m, "--port")]
    for link in home_links(m):
        args += ["--link", link]
    return m.run(args, timeout=120)[0] == 0


def tailnet_port(m):
    """The port web Home is shared on: one after its own."""
    return int(home_arg(m, "--port") or 8801) + 1


def release_port(m):
    """The port of the Release page on the tailnet: two after the app's tailnet port."""
    return tailnet_port(m) + 2


def tailnet_check(m, a):
    """tailscale serve shares web Home's tailnet port and the Release page's."""
    if not m.which("tailscale"):
        return "cannot", ("Web Home on the tailnet: the tailscale command is not on the PATH "
                          "(https://tailscale.com/download). Web Home still runs on this machine.")
    if home_arg(m, "--allow") is None:
        return "cannot", "Web Home on the tailnet: web Home is set for this machine only"
    port, rport = tailnet_port(m), release_port(m)
    status = m.run(["tailscale", "serve", "status"])[1]
    there = ":%d" % port in status and ":%d" % rport in status
    return ("done" if there else "missing"), "Web Home on the tailnet (ports %d and %d)" % (port, rport)


def tailnet_act(m, a, ask):
    """Share web Home's tailnet port and the Release page's, the commands install-home.sh prints."""
    codes = [m.run(["tailscale", "serve", "--bg", "--https=%d" % p, "http://127.0.0.1:%d" % p])[0]
             for p in (tailnet_port(m), release_port(m))]
    return codes == [0, 0]


TERMINAL_AGENT = "com.forge.person-terminal"
# multiplexer: (its name in ~/.forge/person-terminal, the port, the ttyd line of docs/install.md). FILE is the
# credential file. -O, -c and the one-argument sh -c form keep other web pages out of the terminals, and -d 3 keeps
# the password out of the log: with no -d, ttyd prints it in base64 at each start.
TERMINALS = {
    "herdr-core": ("herdr-app", 7681, """ttyd -W -O -a -d 3 -c "$(cat FILE)" -i 127.0.0.1 -p 7681 """
                                      """sh -c 'exec hc attach -- "$1"' sh"""),
    "tmux": ("tmux", 7682, """env -u TMUX ttyd -W -O -a -d 3 -c "$(cat FILE)" -i 127.0.0.1 -p 7682 """
                           """sh -c 'exec tmux attach -t "$1"' sh"""),
    "herdr": ("herdr", 7683, """ttyd -W -O -d 3 -c "$(cat FILE)" -i 127.0.0.1 -p 7683 herdr"""),
}


def terminal_key(a):
    """The multiplexer the browser terminal opens: the one that starts new work, or the first picked one with a link
    when that one has none (Orca, Rex). None when no picked multiplexer has a link."""
    picked = [key for key, _ in MULTIPLEXERS if key in a["multiplexers"] and key in TERMINALS]
    return a["starts"] if a["starts"] in picked else next(iter(picked), None)


def terminal_wanted(a):
    """The browser terminal question was answered yes, and a picked multiplexer has a link."""
    return bool(a.get("terminal")) and terminal_key(a) is not None


def terminal_paths(m):
    """The addresses file that the Link lines of multiplexers/*.md read, the credential file and the script."""
    folder = m.home / ".forge"
    return folder / "person-terminal", folder / "person-terminal-credential", folder / "person-terminal.sh"


def terminal_script(m, key):
    """The script launchd runs: wait for the credential, then become ttyd."""
    file = shlex.quote(str(terminal_paths(m)[1]))
    return ("#!/bin/sh\n"
            "# The terminal in the browser (docs/install.md). scripts/install.py writes this file.\n"
            "until [ -s %s ]; do sleep 5; done\n"
            "exec %s\n") % (file, TERMINALS[key][2].replace("FILE", file))


def terminal_log(m):
    """Where launchd puts what ttyd prints."""
    return m.home / "Library/Logs/forge-person-terminal.log"


def terminal_plist(m):
    """The launchd agent of the browser terminal. It names the script, never the password. launchd gives no LANG, and
    without UTF-8 in it tmux draws _ for each character that is not ASCII."""
    log = escaped(terminal_log(m))
    extra = ("<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>StandardOutPath</key><string>%s</string>"
             "<key>StandardErrorPath</key><string>%s</string>" % (log, log))
    return plist(TERMINAL_AGENT, ["/bin/sh", str(terminal_paths(m)[2])],
                 {"PATH": os.environ["PATH"], "HOME": str(m.home), "LANG": "en_US.UTF-8"}, extra)


def terminal_written(m, key):
    """Whether the script and the launchd agent on disk are, in full, what this part writes: a script made by hand can
    lack a security flag. Only PATH may differ, because it changes from shell to shell."""
    def no_path(text):
        return re.sub(r"(<key>PATH</key><string>)[^<]*", r"\1", text or "")

    return (m.read(terminal_paths(m)[2]) == terminal_script(m, key)
            and no_path(m.read(agent_plist(m, TERMINAL_AGENT))) == no_path(terminal_plist(m)))


def terminal_running(m):
    """Whether the launchd agent's process runs now. A loaded agent whose ttyd exits at once also prints."""
    code, text = m.run(["launchctl", "print", "gui/%d/%s" % (m.uid, TERMINAL_AGENT)])
    return code == 0 and re.search(r"^\s*state = running$", text, re.M) is not None


def terminal_address(m, a, port):
    """Where the link leads: the tailnet when web Home is shared there, else this machine. None with no tailnet name."""
    if not a["home"] or tailnet_check(m, a)[0] == "cannot":
        return "http://127.0.0.1:%d" % port
    name = tailnet_name(m)
    return "https://%s:%d" % (name, port) if name else None


def terminal_shared(m, port):
    """Whether tailscale serve has this outside port. The line "proxy http://127.0.0.1:<port>" does not count: another
    outside port can lead there."""
    return re.search(r"https://\S+:%d\b" % port, m.run(["tailscale", "serve", "status"])[1]) is not None


def terminal_check(m, a):
    """ttyd, the credential, the exact script and agent, a running process, the share, and this multiplexer's address."""
    key = terminal_key(a)
    name, port, _ = TERMINALS[key]
    if not m.which("ttyd") and not m.which("brew"):
        return "cannot", "Terminal in the browser: ttyd comes from Homebrew, and brew is not on the PATH (https://brew.sh)"
    addresses, credential, _ = terminal_paths(m)
    address = terminal_address(m, a, port)
    lines = [line.split() for line in (m.read(addresses) or "").splitlines()]
    there = (m.which("ttyd") and m.read(credential) and terminal_written(m, key) and terminal_running(m)
             and [line for line in lines if line[:1] == [name]] == [[name, address]]
             and (address.startswith("http://") or terminal_shared(m, port)))
    return present("Terminal in the browser (%s, port %d)" % (name, port), there)


def new_password(ask):
    """A password from the person, asked again until it is not blank."""
    while True:
        password = ask.password("Choose a password for the terminal in the browser (the name to type with it is forge)")
        if password.strip():
            return password
        print("Type a password.")


def terminal_stays(m):
    """Whether the process still runs at each of five looks, one second apart. A ttyd that cannot start exits at once, and
    launchd waits about ten seconds before it starts it again."""
    for _ in range(5):
        pause(1)
        if not terminal_running(m):
            return False
    return True


def terminal_retire(m, key):
    """Remove the address and the share of another multiplexer that the script on disk serves. The new script takes its
    place in the one agent, so its link would lead nowhere. A line for a ttyd started by hand stays. Whether it worked."""
    addresses, _, script = terminal_paths(m)
    old = m.read(script) or ""
    for other, (name, port, _) in TERMINALS.items():
        if other == key or not re.search(r" -p %d\b" % port, old):
            continue
        if terminal_shared(m, port) and m.run(["tailscale", "serve", "--https=%d" % port, "off"])[0] != 0:
            print("tailscale serve could not stop sharing port %d" % port)
            return False
        lines = (m.read(addresses) or "").splitlines()
        kept = [line for line in lines if line.split()[:1] != [name]]
        if kept != lines:
            m.write(addresses, "".join(line + "\n" for line in kept))
    return True


def terminal_act(m, a, ask):
    """Install ttyd, keep it running with a password the person chooses, share it as web Home is, and write its address."""
    key = terminal_key(a)
    name, port, _ = TERMINALS[key]
    addresses, credential, script = terminal_paths(m)
    if not m.which("ttyd") and m.run(["brew", "install", "ttyd"], timeout=600)[0] != 0:
        print("brew install ttyd failed")
        return False
    # The text of a file that is there stays; the write gives it the mode 0600.
    m.write(credential, m.read(credential) or "forge:%s\n" % new_password(ask), 0o600)
    if not terminal_retire(m, key):  # before the write: the old script says which port it served
        return False
    m.write(script, terminal_script(m, key), 0o700)
    m.write(terminal_log(m), "", 0o600)  # an old log can hold a password that a ttyd without -d 3 printed
    if not load_agent(m, TERMINAL_AGENT, terminal_plist(m)):
        print("launchctl could not start %s" % TERMINAL_AGENT)
        return False
    if not terminal_stays(m):
        m.run(["launchctl", "bootout", "gui/%d/%s" % (m.uid, TERMINAL_AGENT)])  # else launchd starts it for ever
        print("ttyd did not stay running. Look in %s. If another program holds port %d (a ttyd started by hand?), stop it. "
              "If %s does not hold forge:<password>, delete it." % (terminal_log(m), port, credential))
        return False
    address = terminal_address(m, a, port)
    if address is None:
        print("web Home's launchd agent does not hold this machine's tailnet name")
        return False
    if address.startswith("https://") and not terminal_shared(m, port):
        if m.run(["tailscale", "serve", "--bg", "--https=%d" % port, "http://127.0.0.1:%d" % port])[0] != 0:
            print("tailscale serve could not share port %d" % port)
            return False
    kept = [line for line in (m.read(addresses) or "").splitlines() if line.split()[:1] != [name]]
    m.write(addresses, "\n".join(kept + ["%s %s" % (name, address)]) + "\n")
    return True


ASSISTANT_VERSION = "1.7.2"
ASSISTANT_ARCHIVE = "pi-bolt-darwin-arm64.tar.xz"
ASSISTANT_URL = ("https://github.com/opensec-git/Pi-Bolt/releases/download/pi-bolt-v"
                 + ASSISTANT_VERSION + "/" + ASSISTANT_ARCHIVE)
ASSISTANT_SHA256 = "e1513c66b9900cfdff4791bf5a8b469f8ae14612a03d4906e11c4d3f4e52d3c9"
ASSISTANT_ACCESS = [
    ("runs", "Forge runs"), ("project", "Local project"), ("github", "GitHub"), ("tests", "Local tests"),
    ("browser", "Browser"), ("web", "Public web"),
]


def assistant_supported(m):
    return m.platform == "darwin" and m.arch == "arm64"


def assistant_folder(m):
    return settings_path(m).expanduser().absolute().parent / "assistant"


def assistant_current(m, binary):
    if not m.executable_file(binary):
        return False
    code, found = m.run(["/usr/bin/env", "-i", str(binary), "--version"])
    return code == 0 and found.startswith("Pi-Bolt " + ASSISTANT_VERSION + ",")


def assistant_settings(m, request):
    code, output = m.run(["muster", "settings"], timeout=65, input=json.dumps(request))
    return parsed(output) if not code else None


def assistant_command(folder):
    agent = str(folder / "agent")
    return ["/usr/bin/env", "-i", "PATH=" + os.defpath, "HOME=" + agent,
            "PI_CODING_AGENT_DIR=" + agent, "PI_OFFLINE=1", str(folder / "bin/pi")]


def assistant_check(m, a):
    if not assistant_supported(m):
        return "cannot", "Forge Assistant requires a Mac with Apple silicon"
    folder = assistant_folder(m)
    if not assistant_current(m, folder / "bin/pi"):
        return "missing", "private Forge Assistant (Pi-Bolt " + ASSISTANT_VERSION + ")"
    current = (assistant_settings(m, {}) or {}).get("values", {})
    model = current.get("assistant_model")
    if (current.get("assistant_enabled") and model and
            m.run(assistant_command(folder) + ["auth", "check", "--model", model, "--no-refresh"],
                  cwd=str(folder / "agent"))[0] == 0):
        if a.get("reconfigure_assistant"):
            return "old", "update Forge Assistant provider, model or access"
        return "done", "Forge Assistant (Pi-Bolt " + ASSISTANT_VERSION + ")"
    return "missing", "Forge Assistant provider login and permissions (run setup to retry)"


def assistant_act(m, a, ask):
    folder = assistant_folder(m)
    try:
        if not assistant_current(m, folder / "bin/pi") and not m.install_assistant(folder):
            return False
        if not m.assistant_agent(folder / "agent"):
            print("The private assistant agent folder must belong to you and have mode 0700.")
            return False
    except OSError:
        print("Check the assistant folder and permissions, then rerun Forge setup.")
        return False
    current = assistant_settings(m, {})
    if not current:
        print("Finish muster settings before configuring the assistant, then rerun Forge setup.")
        return False
    values = current["values"]
    print("Use the provider and model IDs from the Pi-Bolt model catalog, for example openai/gpt-5.4.")
    model = ask.text("Assistant model (provider/model)", values["assistant_model"]).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._:-]*)+", model):
        print("Enter a provider/model such as openai/gpt-5.4 when you rerun setup.")
        return False
    provider = model.split("/", 1)[0]
    args = assistant_command(folder)
    cwd = str(folder / "agent")
    needs_login = m.run(args + ["auth", "check", "--model", model, "--no-refresh"], cwd=cwd)[0] != 0
    if needs_login:
        mode = ask.select("How will you sign in to " + provider + "?",
                          [("login", "Sign in"), ("key", "Enter an API key")], "login")
        login = ["auth", "login", provider] + (["--api-key"] if mode == "key" else [])
        if m.hand(args + login, cwd=cwd) != 0:
            print("Private provider sign-in failed. Rerun setup to sign in again.")
            return False
    access = ask.checkbox("What may the Forge assistant access?", ASSISTANT_ACCESS, values["assistant_access"])
    request = {"version": current["version"], "verify_assistant": needs_login, "values": {
        "assistant_enabled": True, "assistant_model": model, "assistant_access": access,
    }}
    if assistant_settings(m, request) is None:
        print("The assistant settings could not be saved. Check provider access to the selected model and rerun setup.")
        return False
    return True



def adapter_part(agent):
    """The part that installs the relay's adapter of one agent."""
    def check(m, a):
        try:
            package, pinned, command = adapter_pins(m)[agent]
        except ValueError as error:
            return "cannot", "Relay adapters: " + str(error)
        return present("Relay adapter: %s %s" % (command, pinned), npm_has(m, package, pinned) and bool(m.which(command)))

    def act(m, a, ask):
        try:
            pin = adapter_pins(m)[agent]
        except ValueError:
            return False
        return npm_global(m, *pin)

    return Part("adapter-" + agent, "Install the relay's adapter for " + NAMES[agent],
                lambda a: (a["home"] or a["starts"] == "relay") and agent in a["agents"], check, act, needs=("node",))


PARTS += [Part("home", "Install web Home", lambda a: a["home"], home_check, home_act, needs=("node",))]
PARTS += [adapter_part(agent) for agent in ADAPTER_AGENTS]
PARTS += [
    Part("assistant", "Set up the Forge assistant", lambda a: a.get("assistant", False),
         assistant_check, assistant_act, needs=("muster-settings",), optional=True),
    Part("tailnet", "Share web Home on the tailnet", lambda a: a["home"], tailnet_check, tailnet_act,
         needs=("home",), optional=True),
    Part("terminal", "Set up the terminal in the browser", terminal_wanted, terminal_check, terminal_act,
         optional=True),
    Part("srt", "Install srt", lambda a: a["sandboxed"],
         lambda m, a: present("srt, for Sandboxed runs", m.which("srt")),
         lambda m, a, ask: npm_global(m, *SRT), needs=("node",)),
]


def last_check(m, out):
    """Run muster tick --dry-run; false only when it does not run (exit 2: busy, no settings, or bad settings)."""
    code, text = m.run(["muster", "tick", "--dry-run"], timeout=180)
    if code == 0:
        out("Check: muster tick --dry-run ... ok")
        return True
    if code == 1:
        out("Check: muster tick --dry-run ... muster runs, with a problem to look at:")
        out(text)
        return True
    out("Check: muster tick --dry-run ... failed")
    out(text)
    return False


def next_step(m, a):
    """Give a working entry point for this installation."""
    if a["home"]:
        print("Open web Home at http://127.0.0.1:%s" % (home_arg(m, "--port") or 8801))
    for agent in a["agents"]:
        command = {"claude": "/forge:report", "codex": "$forge:report"}.get(agent, "/skill:report")
        print(f"In {NAMES[agent]}, open your project and run {command} in your conversation.")


def main(argv, ask=None, m=None):
    """Check, ask, list, then do the missing parts after one yes. 0 fully running, 1 not, 2 usage, 130 stopped."""
    m = m or Machine()
    os.environ["PATH"] = str(m.bin) + os.pathsep + os.environ.get("PATH", "")
    if any(arg != "--check" for arg in argv):
        print("usage: install.sh [--check]", file=sys.stderr)
        return 2
    if "--check" in argv or (ask is None and not sys.stdin.isatty()):
        a = survey(m)
        a["starts"] = a["starts"] or next(iter(a["multiplexers"]), "relay")
        rows = listing(m, a)
        show(rows, print)
        # show is an optional part that is "old" on every check (it is pulled each run): that is not a missing thing
        return 0 if all(settled(row) or (row[0].optional and row[1] == "old") for row in rows) else 1
    try:
        ask = ask or Questions()
        a = ask_answers(m, ask, survey(m))
        rows = listing(m, a)
        show(rows, print)
        if all(settled(row) for row in rows):
            next_step(m, a)
            print("Forge is fully running.")
            return 0
        n = sum(1 for _, state, _ in rows if state in ("missing", "old"))
        if n and not ask.confirm("Do these %d things now?" % n, True):
            return 0
        left = work(m, a, ask, print)
    except KeyboardInterrupt:
        return 130
    passed = "muster-settings" in left or last_check(m, print)
    if left or not passed:
        titles = [part.title for part in PARTS if part.key in left] + ([] if passed else ["the last check"])
        print("Not finished: " + ", ".join(titles) + ". Run this again after fixing them.")
        return 1
    restart = " Restart Claude Code, or run /reload-plugins." if "claude" in a["agents"] else ""
    next_step(m, a)
    print("Forge is fully running." + restart)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
