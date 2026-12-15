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
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AGENTS = (("claude", "Claude Code"), ("codex", "Codex"), ("pi", "pi"), ("omp", "omp"))
MULTIPLEXERS = (("herdr-core", "Herdr desktop app (herdr-core)"), ("herdr", "herdr TUI"), ("orca", "Orca"))


class Machine:
    """The only code that touches the machine. Tests pass a fake with the same attributes and methods."""

    def __init__(self):
        self.home = Path.home()
        self.bin = self.home / ".local/bin"
        self.share = self.home / ".local/share/forge"
        self.uid = os.getuid()
        self.memo = {}
        arm = os.uname().machine in ("arm64", "aarch64")
        self.arch = "arm64" if arm or self.run(["sysctl", "-n", "hw.optional.arm64"])[1].strip() == "1" else "x64"
        here = Path(__file__).resolve().parent
        code, text = self.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"])
        self.root = Path(text.strip()).parent if code == 0 and text.strip() else here.parent

    def which(self, name):
        """The command's path, or None."""
        return shutil.which(name)

    def run(self, argv, timeout=120, cwd=None):
        """Run with output captured: (exit code, stdout + stderr). Never raises."""
        try:
            done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, cwd=cwd)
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

    def write(self, path, text):
        """Write the file, making its folders."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text)

    def exists(self, path):
        """Whether anything is at path."""
        return Path(path).exists()

    def readlink(self, path):
        """The link's target, or None."""
        try:
            return os.readlink(path)
        except OSError:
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

    def fetch(self, url, dest):
        """Download url to dest; whether it worked."""
        return self.run(["curl", "-fsSL", "-o", str(dest), url], timeout=900)[0] == 0

    def sha256(self, path):
        """The file's sha256, in hex."""
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def tmp(self):
        """A new temporary folder."""
        return tempfile.mkdtemp(prefix="forge-install.")

    def env(self, name):
        """The environment variable, or None."""
        return os.environ.get(name)


class Questions:
    """The questions, through questionary. Tests pass an object with the same four methods instead."""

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
    """The value of the line `name = "value"` in muster's settings, or None."""
    found = re.search(r'^' + re.escape(name) + r'\s*=\s*"([^"]*)"', m.read(settings_path(m)) or "", re.M)
    return found.group(1) if found else None


def orca_bin(m):
    """Orca's command, or None."""
    app = "/Applications/Orca.app/Contents/Resources/bin/orca"
    return m.which("orca") or (app if m.exists(app) else None)


def survey(m):
    """What is on the machine, as default answers."""
    there = {"herdr-core": m.which("hc"), "herdr": m.which("herdr"), "orca": orca_bin(m)}
    starts = setting(m, "multiplexer")
    return {
        "agents": [key for key, _ in AGENTS if m.which(key)],
        "multiplexers": [key for key, _ in MULTIPLEXERS if there[key]],
        "starts": starts if starts in there else None,
        "home": m.exists(m.home / "Library/LaunchAgents/com.forge.home.plist"),
        "sandboxed": bool(m.which("srt")),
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
    """The five questions, each starting from what is on the machine."""
    agents = pick(ask, "Which agents will you use?", agent_labels(m), found["agents"])
    multiplexers = pick(ask, "Which multiplexers will you use?", labelled(MULTIPLEXERS, found["multiplexers"]),
                        found["multiplexers"])
    picked = [(key, name) for key, name in MULTIPLEXERS if key in multiplexers]
    if len(picked) == 1:
        starts = picked[0][0]
    else:
        default = found["starts"] if found["starts"] in multiplexers else picked[0][0]
        starts = ask.select("Which one starts new work?", picked, default)
    home = ask.confirm("Web Home, to see and drive work from a browser or phone?", found["home"])
    sandboxed = ask.confirm("Sandboxed runs (agents shut in, with no network)?", found["sandboxed"])
    return {"agents": agents, "multiplexers": multiplexers, "starts": starts, "home": home, "sandboxed": sandboxed}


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
        if not worked or state != "done":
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
    return m.fetch(url, dest) and m.hand(["sh", str(dest)]) == 0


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


def signed_in(m, agent):
    """Whether the agent is signed in. omp's export holds every credential: only a bool is kept."""
    if agent == "claude":
        code, out = m.run(["claude", "auth", "status"])
        answer = parsed(out)
        return code == 0 and (answer.get("loggedIn") is True if isinstance(answer, dict) else True)
    if agent == "codex":
        return m.run(["codex", "login", "status"])[0] == 0
    if agent == "omp":
        if "omp-signed-in" not in m.memo:
            code, text = m.run(["omp", "auth", "export"])
            try:  # stderr follows the JSON in text: read only the leading value
                m.memo["omp-signed-in"] = code == 0 and len(JSON.raw_decode(text.lstrip())[0]["credentials"]) > 0
            except (TypeError, ValueError, KeyError):
                m.memo["omp-signed-in"] = False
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
    "claude": (["claude", "plugin", "marketplace", "add", "jasonrr/forge"],
               [["claude", "plugin", "install", "forge@forge"]]),
    "codex": (["codex", "plugin", "marketplace", "add", "jasonrr/forge@production"],
              [["codex", "plugin", "add", "forge@forge"]]),
    "omp": (["omp", "plugin", "marketplace", "add", "jasonrr/forge"], [["omp", "plugin", "install", "forge@forge"]]),
    "pi": (None, [["pi", "install", "git:github.com/jasonrr/forge"]]),
}
CLAUDE_UPDATE = [["claude", "plugin", "marketplace", "update", "forge"], ["claude", "plugin", "update", "forge@forge"]]


def claude_plugin(m):
    """Claude Code's forge plugin: missing, old when it is behind production, or done."""
    detail = "Forge plugin in Claude Code"
    out = m.run(["claude", "plugin", "list"], timeout=60)[1]
    if "forge@forge" not in out:
        return "missing", detail
    entry = re.split(r"\n\s*\n", out.split("forge@forge", 1)[1], 1)[0]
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
        first, steps = None, CLAUDE_UPDATE
    else:
        first, steps = PLUGIN_INSTALL[agent]
    if first:
        m.run(first, timeout=300)  # fails when the marketplace is already added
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


def herdr_core_check(m, a):
    """hc 0.1.20 or later, and the app itself."""
    state, detail = versioned(m, "hc", (0, 1, 20), "Herdr desktop app", ", hc ")
    apps = ("/Applications/Herdr.app", m.home / "Applications/Herdr.app")
    if state == "done" and not (m.which("herdr-app") or any(m.exists(app) for app in apps)):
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
    """Both Herdr mods linked to this checkout."""
    mods = Path(m.env("HERDR_APP_HOME") or m.home / ".config/herdr-app") / "mods"
    there = all(m.readlink(mods / mod) == str(m.root / "herdr/mods" / mod) for mod in ("forge", "forge-show"))
    return present("Herdr mods: forge, forge-show", there)


def present(name, there):
    """done or missing, with name as the detail."""
    return ("done" if there else "missing"), name


SERVICE = "Library/LaunchAgents/com.stablyai.orca.serve.plist"


PARTS += [
    Part("herdr", "Install the herdr TUI", multiplexer("herdr"),
         lambda m, a: versioned(m, "herdr", (0, 9, 3), "herdr TUI"),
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
    Part("herdr-mods", "Link the Herdr mods", multiplexer("herdr-core"), mods_check,
         lambda m, a, ask: m.run(["bash", str(m.root / "scripts/install-herdr-mod.sh")])[0] == 0,
         needs=("herdr-core",)),
]


def main(argv, ask=None, m=None):
    """Check, ask, list, then do the missing parts after one yes. 0 fully running, 1 not, 2 usage, 130 stopped."""
    m = m or Machine()
    os.environ["PATH"] = str(m.bin) + os.pathsep + os.environ.get("PATH", "")
    if any(arg != "--check" for arg in argv):
        print("usage: install.sh [--check]", file=sys.stderr)
        return 2
    if "--check" in argv or (ask is None and not sys.stdin.isatty()):
        a = survey(m)
        a["starts"] = a["starts"] or next(iter(a["multiplexers"]), None)
        rows = listing(m, a)
        show(rows, print)
        return 0 if all(settled(row) for row in rows) else 1
    try:
        ask = ask or Questions()
        a = ask_answers(m, ask, survey(m))
        rows = listing(m, a)
        show(rows, print)
        if all(settled(row) for row in rows):
            print("Forge is fully running.")
            return 0
        n = sum(1 for _, state, _ in rows if state in ("missing", "old"))
        if n and not ask.confirm("Do these %d things now?" % n, True):
            return 0
        left = work(m, a, ask, print)
    except KeyboardInterrupt:
        return 130
    if left:
        titles = ", ".join(part.title for part in PARTS if part.key in left)
        print("Not finished: " + titles + ". Run this again after fixing them.")
        return 1
    restart = " Restart Claude Code, or run /reload-plugins." if "claude" in a["agents"] else ""
    print("Forge is fully running." + restart)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
