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


def pick(ask, message, pairs, found):
    """A checkbox that asks again until at least one is ticked."""
    while True:
        picked = ask.checkbox(message, labelled(pairs, found), found)
        if picked:
            return picked
        print("Pick at least one.")


def ask_answers(m, ask, found):
    """The five questions, each starting from what is on the machine."""
    agents = pick(ask, "Which agents will you use?", AGENTS, found["agents"])
    multiplexers = pick(ask, "Which multiplexers will you use?", MULTIPLEXERS, found["multiplexers"])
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
