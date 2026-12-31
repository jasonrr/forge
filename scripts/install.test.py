"""Tests for install.py: plain asserts, standard library only. Run: python3 scripts/install.test.py"""
import ast
import contextlib
import importlib.util
import io
import json
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True  # no __pycache__ beside the script

REQUIREMENTS = Path(__file__).with_name("forge-requirements.json")
FORGE_SOURCE = "/repo/scripts/forge"
FORGE_LINK = "/h/.local/bin/forge"

spec = importlib.util.spec_from_file_location("install", Path(__file__).with_name("install.py"))
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


def match(table, argv):
    """The value of the longest key of table that is a prefix of argv, or None."""
    keys = [k for k in table if tuple(argv[:len(k)]) == k]
    return table[max(keys, key=len)] if keys else None


class Fake:
    """A stand-in for Machine: commands answer from runs, effects stand for what they change."""

    def __init__(self, bins=(), runs=None, files=None, links=None, arch="arm64"):
        self.platform = "linux"
        self.home, self.bin = Path("/h"), Path("/h/.local/bin")
        self.share, self.root, self.uid, self.arch = Path("/h/.local/share/forge"), Path("/repo"), 501, arch
        self.primary_root = self.root
        self.bins, self.runs, self.files, self.links = set(bins), dict(runs or {}), dict(files or {}), dict(links or {})
        self.calls, self.effects, self.broken, self.sums, self.environ, self.memo = [], {}, set(), {}, {}, {}
        self.modes = {}

    def which(self, name):
        return "/bin/" + name if name in self.bins else None

    def _effect(self, argv):
        effect = match(self.effects, argv)
        return effect(self, argv) if effect else None

    def run(self, argv, timeout=120, cwd=None, input=None):
        argv = tuple(argv)
        self.calls.append(("run", argv))
        self._effect(argv)
        return match(self.runs, argv) or (1, "")

    def hand(self, argv, cwd=None):
        argv = tuple(argv)
        self.calls.append(("hand", argv))
        code = self._effect(argv)
        return code if isinstance(code, int) else 0

    def ok(self, *prefixes):
        for prefix in prefixes:
            self.runs[prefix] = (0, "")

    def fetch(self, url, dest):
        self.calls.append(("fetch", url))
        self.fetched = url
        return url not in self.broken

    def read(self, path):
        if str(path) in self.files:
            return self.files[str(path)]
        if path == self.root / "scripts/forge-requirements.json":
            return REQUIREMENTS.read_text()
        return None

    def write(self, path, text, mode=None):
        self.files[str(path)], self.modes[str(path)] = text, mode

    def exists(self, path):
        return str(path) in self.files or str(path) in self.links

    def executable_file(self, path):
        return str(path) in self.files and str(path) not in self.links

    def readlink(self, path):
        return self.links.get(str(path))

    def physical_dir(self, path):
        return Path(self.readlink(path) or path)

    def link(self, src, dst):
        if str(dst) in self.files:
            return False
        self.links[str(dst)] = str(src)
        if Path(dst).parent == Path("/h/.local/bin"):
            self.bins.add(Path(dst).name)
        return True

    def link_exclusive(self, src, dst):
        if self.exists(dst):
            return False
        self.links[str(dst)] = str(src)
        return True

    def sha256(self, path):
        return self.sums.get(str(path), "0" * 64)

    def tmp(self):
        return "/tmp/t"

    def env(self, name):
        return self.environ.get(name)


class Script:
    """Answers in order, whatever the method; records each question."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def _next(self, message):
        self.asked.append(message)
        return self.answers.pop(0)

    def text(self, message, default=""):
        return self._next(message)

    def password(self, message):
        return self._next(message)

    def select(self, message, choices, default):
        return self._next(message)

    def confirm(self, message, default):
        return self._next(message)

    def checkbox(self, message, choices, ticked):
        return self._next(message)


TESTS = []


def test(fn):
    """Collect a test."""
    TESTS.append(fn)
    return fn


def printed(fn):
    """Run fn, return (its result, what it printed)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn()
    return result, buf.getvalue()


@contextlib.contextmanager
def parts(*items):
    """Put items in PARTS for the block, then restore it."""
    saved = list(install.PARTS)
    install.PARTS[:] = items
    try:
        yield
    finally:
        install.PARTS[:] = saved


@test
def survey_bare():
    found = install.survey(Fake())
    assert found["agents"] == [] and found["multiplexers"] == [], found
    assert found["home"] is False and found["sandboxed"] is False and found["starts"] is None, found


@test
def survey_claude_and_app():
    m = Fake(bins=("claude", "hc"), files={"/h/.muster/config.toml": 'multiplexer = "herdr-core"\n'})
    found = install.survey(m)
    assert found["agents"] == ["claude"], found
    assert found["multiplexers"] == ["herdr-core"], found
    assert found["starts"] == "herdr-core", found


@test
def ask_again_on_no_agent():
    found = install.survey(Fake())
    ask = Script([], ["claude"], ["herdr"], False, False, False)
    a, out = printed(lambda: install.ask_answers(Fake(), ask, found))
    assert "Pick at least one." in out, out
    assert ask.asked.count("Which agents will you use?") == 2, ask.asked
    assert "Which one starts new work?" not in ask.asked, ask.asked
    assert a["agents"] == ["claude"] and a["multiplexers"] == ["herdr"] and a["starts"] == "herdr", a


@test
def optional_terminals_and_saved_destination():
    m = Fake()
    ask = Script(["claude"], [], False, False)
    a, output = printed(lambda: install.ask_answers(m, ask, install.survey(m)))
    assert a["starts"] == "relay" and not a["multiplexers"] and "Full access" in output
    assert not a["show"] and not a["terminal"] and not ask.answers
    assert not install.settings_match(m, dict(a, starts="herdr"))
    for config, saved in (("", "herdr"), ('"multiplexer" = "relay"', "relay"), ('multiplexer = "herdr-core"', "herdr-core"),
                          ("multiplexer = 'relay'", "relay")):
        m = settings_machine(0, config)
        m.bins.update(["tmux", "claude"])
        found = install.survey(m)
        assert found["starts"] == saved and found["multiplexers"] == ["tmux"], found
        for switch in (False, True):
            ask = Script(["claude"], ["tmux"], switch, False, False, False)
            a = install.ask_answers(m, ask, found)
            assert a["starts"] == ("tmux" if switch else saved), a
            assert saved in ask.asked[2] and "tmux" in ask.asked[2]
            assert install.settings_match(m, a) == (not switch)
        with parts(find("muster-settings")):
            code, output = whole(m, Script(), ["--check"])
            assert code == (0 if saved == "relay" else 1) and "None" not in output, output
            if saved != "relay":
                assert saved in output and "cannot" in output, output
                m.calls.clear()
                code, output = whole(m, Script(["claude"], [], False, False, False))
                assert code == 1 and not calls_of(m, "hand"), output


@test
def whole_relay_without_home():
    m = bare_machine()
    effects_for(m, "relay", "omp")
    answers = (["omp"], [], False, False)
    code, output = whole(m, Script(*answers, True))
    assert code == 0 and 'multiplexer "relay"' in output and 'None' not in output, output
    m.calls.clear()
    assert whole(m, Script(*answers))[0] == 0 and not calls_of(m, "hand")
    assert whole(m, Script(), ["--check"])[0] == 0


@test
def relay_installs_each_adapter_and_checks_the_result():
    pins = json.loads(REQUIREMENTS.read_text())["adapters"]
    for agent, invocation in (("claude", "/forge:report"), ("codex", "$forge:report"),
                              ("pi", "/skill:report"), ("omp", "/skill:report")):
        for home in (False, True):
            m = bare_machine()
            effects_for(m, "relay", agent)
            answers = ([agent], [], home, False)
            prompts = (["anthropic"] if agent == "pi" else []) + ([""] if home else [])
            code, out = whole(m, Script(*answers, True, *prompts))
            assert code == 0, out
            expected = ["%s@%s" % tuple(pins[agent][:2])] if agent in pins else []
            assert [call[-1] for call in calls_of(m, "run", "npm", "i", "-g")] == expected, out
            assert invocation in out and (not home or "http://127.0.0.1:8801" in out), out
            if home:
                assert install.home_arg(m, "--multiplexer") == "relay"
            m.calls.clear()
            assert whole(m, Script(*answers))[0] == 0 and not calls_of(m, "run", "npm", "i")
            assert whole(m, Script(), ["--check"])[0] == 0
    m = bare_machine()  # configure writes herdr-core even after relay was requested
    code, out = whole(m, Script(["claude"], [], False, False, True))
    assert code == 1 and "Write muster's settings ... failed" in out, out


@test
def sandboxed_requires_a_terminal():
    m = Fake()
    ask = Script(["claude"], [], True, True, "tmux")
    a, output = printed(lambda: install.ask_answers(m, ask, install.survey(m)))
    assert a["home"] and a["sandboxed"] and a["starts"] == "tmux" and a["multiplexers"] == ["tmux"]
    assert "Sandboxed" in output and "terminal" in output
    m = settings_machine(0, 'multiplexer = "relay"')
    ask = Script(["claude"], [], False, True, "orca", False)
    a, _ = printed(lambda: install.ask_answers(m, ask, install.survey(m)))
    assert not a["sandboxed"] and not a["multiplexers"] and a["starts"] == "relay"


@test
def work_fails_skips_and_lets_optional_be():
    acted = []

    def broken_act(m, a, ask):
        acted.append("broken")
        return False

    def needing_act(m, a, ask):
        acted.append("needing")
        return True

    broken = install.Part("broken", "Broken", lambda a: True, lambda m, a: ("missing", "not there"), broken_act)
    needing = install.Part("needing", "Needing", lambda a: True, lambda m, a: ("missing", "not there"), needing_act,
                           needs=("broken",))
    tailnet = install.Part("tailnet", "Tailnet", lambda a: True, lambda m, a: ("cannot", "no Tailscale"),
                           lambda m, a, ask: True, optional=True)
    with parts(broken, needing, tailnet):
        left, out = printed(lambda: install.work(Fake(), {}, Script(), print))
    assert left == {"broken", "needing"}, left
    assert acted == ["broken"], acted
    assert "Broken ... failed: not there" in out, out
    assert "Needing ... skipped: needs Broken" in out, out
    assert "Tailnet ... cannot: no Tailscale" in out, out


@test
def main_when_all_settled():
    done = install.Part("done", "Done", lambda a: True, lambda m, a: ("done", "here"), lambda m, a, ask: True)
    tailnet = install.Part("tailnet", "Tailnet", lambda a: True, lambda m, a: ("cannot", "no Tailscale"),
                           lambda m, a, ask: True, optional=True)
    ask = Script(["claude"], ["herdr"], False, False, False)
    with parts(done, tailnet):
        code, out = printed(lambda: install.main([], ask, Fake(bins=("claude", "herdr"))))
    assert code == 0, code
    assert "Forge is fully running." in out, out
    assert not [q for q in ask.asked if q.startswith("Do these")], ask.asked


@test
def main_check_counts_an_always_old_optional_part_as_fine():
    old = lambda m, a: ("old", "show, update")
    done = install.Part("done", "Done", lambda a: True, lambda m, a: ("done", "here"), lambda m, a, ask: True)
    show = install.Part("show", "Show", lambda a: True, old, lambda m, a, ask: True, optional=True)
    with parts(done, show):
        code, out = printed(lambda: install.main(["--check"], Script(), Fake()))
    assert code == 0, (code, out)
    must = install.Part("must", "Must", lambda a: True, old, lambda m, a, ask: True)
    with parts(done, must):
        code, out = printed(lambda: install.main(["--check"], Script(), Fake()))
    assert code == 1, (code, out)


@test
def main_check_with_no_parts():
    ask = Script()
    with parts():
        code, out = printed(lambda: install.main(["--check"], ask, Fake()))
    assert code == 0, code
    assert ask.asked == [], ask.asked
    assert "Forge on this machine" in out, out


@test
def main_unknown_argument():
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code, _ = printed(lambda: install.main(["--nope"], m=Fake()))
    assert code == 2, code
    assert "usage: install.sh [--check]" in err.getvalue(), err.getvalue()


@test
def fake_link_leaves_a_real_file():
    m = Fake(files={"/h/.local/bin/node": "a program"})
    assert m.link("/x/node", Path("/h/.local/bin/node")) is False
    assert m.links == {} and "node" not in m.bins and m.files == {"/h/.local/bin/node": "a program"}


def find(key):
    """The part in PARTS with this key."""
    return next(part for part in install.PARTS if part.key == key)


def calls_of(m, kind, *prefix):
    """The calls of this kind whose argv starts with prefix."""
    return [argv for k, argv in m.calls if k == kind and argv[:len(prefix)] == prefix]


@test
def version_of_text():
    assert install.version("v26.15.0") == (26, 15, 0)
    assert install.version("herdr 0.9.5") == (0, 9, 5)
    assert install.version("nope") == ()


@test
def node_check_old_and_done():
    old = Fake(bins=("node", "npm"), runs={("node", "--version"): (0, "v18.20.0\n")})
    assert find("node").check(old, {})[0] == "old"
    new = Fake(bins=("node", "npm"), runs={("node", "--version"): (0, "v22.1.0\n")})
    assert find("node").check(new, {})[0] == "done"


NODE_INDEX = json.dumps([{"version": "v27.0.0", "lts": False}, {"version": "v26.15.0", "lts": "Lithium"}])


def node_machine(arch="arm64", files=None):
    """A Fake where the node download is there and its sum matches."""
    name = "node-v26.15.0-darwin-%s.tar.gz" % arch
    m = Fake(arch=arch, files={"/tmp/t/index.json": NODE_INDEX, "/tmp/t/SHASUMS256.txt": "ab" * 32 + "  " + name})
    m.files.update(files or {})
    m.ok(("mkdir",), ("rm",), ("tar",), ("mv",))
    m.sums["/tmp/t/" + name] = "ab" * 32
    return m


@test
def node_act_installs_lts():
    m = node_machine()
    assert find("node").act(m, {}, Script()) is True
    assert ("fetch", "https://nodejs.org/dist/v26.15.0/node-v26.15.0-darwin-arm64.tar.gz") in m.calls, m.calls
    for n in ("node", "npm", "npx"):
        assert m.links["/h/.local/bin/" + n] == "/h/.local/share/forge/node/bin/" + n, m.links


@test
def node_act_wrong_hash():
    m = node_machine()
    m.sums["/tmp/t/node-v26.15.0-darwin-arm64.tar.gz"] = "cd" * 32
    assert find("node").act(m, {}, Script()) is False
    assert m.links == {} and calls_of(m, "run", "rm") == [], m.calls


@test
def node_act_failed_unpack_keeps_old():
    m = node_machine()
    m.runs[("tar",)] = (1, "")
    assert find("node").act(m, {}, Script()) is False
    assert ("rm", "-rf", "/h/.local/share/forge/node") not in calls_of(m, "run", "rm"), m.calls


@test
def node_act_x64_and_real_file():
    m = node_machine(arch="x64")
    find("node").act(m, {}, Script())
    assert ("fetch", "https://nodejs.org/dist/v26.15.0/node-v26.15.0-darwin-x64.tar.gz") in m.calls, m.calls
    m = node_machine(files={"/h/.local/bin/node": "a program"})
    assert find("node").act(m, {}, Script()) is False


def gh_machine(arch="arm64", right=True):
    """A Fake where the latest gh is 2.107.0 and its download is there."""
    name = "gh_2.107.0_macOS_%s.zip" % ("arm64" if arch == "arm64" else "amd64")
    m = Fake(arch=arch, files={"/tmp/t/gh_2.107.0_checksums.txt": "ab" * 32 + "  " + name + "\n"})
    m.runs[("curl", "-sI")] = (0, "https://github.com/cli/cli/releases/tag/v2.107.0")
    m.ok(("unzip",), ("rm",), ("mv",))
    m.sums["/tmp/t/" + name] = "ab" * 32 if right else "cd" * 32
    return m


@test
def gh_act_installs_latest():
    m = gh_machine()
    assert find("gh").act(m, {}, Script()) is True
    url = "https://github.com/cli/cli/releases/download/v2.107.0/gh_2.107.0_macOS_arm64.zip"
    assert ("fetch", url) in m.calls, m.calls
    assert m.links["/h/.local/bin/gh"] == "/h/.local/share/forge/gh/bin/gh", m.links
    m = gh_machine(arch="x64")
    find("gh").act(m, {}, Script())
    assert ("fetch", url.replace("arm64", "amd64")) in m.calls, m.calls
    m = gh_machine(right=False)
    assert find("gh").act(m, {}, Script()) is False
    assert calls_of(m, "run", "unzip") == [], m.calls


@test
def installer_broken_download_runs_nothing():
    m = Fake()
    m.broken.add("https://claude.ai/install.sh")
    assert install.installer(m, "https://claude.ai/install.sh") is False
    assert calls_of(m, "hand") == [], m.calls


@test
def installer_runs_download_with_bash():
    m = Fake()
    assert install.installer(m, "https://claude.ai/install.sh") is True
    assert calls_of(m, "hand") == [("bash", "/tmp/t/install.sh")], m.calls
    m.effects[("bash",)] = lambda m, argv: 1
    assert install.installer(m, "https://claude.ai/install.sh") is False


def omp_machine(output, code=0):
    """A Fake with omp on the PATH whose credential store count prints output."""
    return Fake(bins=("omp",), runs={("sqlite3", "-readonly"): (code, output)})


STORE = ("sqlite3", "-readonly", "/h/.omp/agent/agent.db", install.OMP_SIGNED_IN_SQL)


@test
def omp_signin_check():
    assert find("omp-signin").check(omp_machine("2\n"), {}) == ("done", "omp, signed in")
    assert find("omp-signin").check(omp_machine("0\n"), {})[0] == "missing"
    assert find("omp-signin").check(omp_machine("Error: no such table: auth_credentials", 1), {})[0] == "missing"
    assert find("omp-signin").check(omp_machine("not a number"), {})[0] == "missing"
    m = omp_machine("1\n")
    for _ in range(3):
        find("omp-signin").check(m, {})
    assert calls_of(m, "run", "sqlite3") == [STORE], m.calls
    m = omp_machine("1\n")
    m.environ["PI_CODING_AGENT_DIR"] = "/elsewhere/agent"
    find("omp-signin").check(m, {})
    assert calls_of(m, "run", "sqlite3")[0][2] == "/elsewhere/agent/agent.db", m.calls


@test
def omp_signin_never_exports():
    m = omp_machine("1\n")
    m.bins.add("herdr")
    ask = Script(["omp"], ["herdr"], False, False, False, True)
    printed(lambda: install.main([], ask, m))
    assert calls_of(m, "run", "omp", "auth") == [], m.calls
    assert calls_of(m, "run", "sqlite3") == [STORE], m.calls


@test
def agent_labels_say_signed_in():
    m = omp_machine("1\n")
    labels = dict(install.agent_labels(m))
    assert labels["omp"] == "omp   installed, signed in", labels
    assert labels["claude"] == "Claude Code   not installed", labels


@test
def claude_signin_reads_logged_in():
    m = Fake(bins=("claude",), runs={("claude", "auth", "status"): (0, '{"loggedIn": false}')})
    assert find("claude-signin").check(m, {}) == ("missing", "Claude Code, not signed in")
    assert find("claude-signin").check(Fake(), {}) == ("missing", "Claude Code, not signed in")


@test
def pi_signin_blank_provider():
    m = Fake(bins=("pi",))
    assert find("pi-signin").act(m, {}, Script("")) is False
    assert calls_of(m, "hand") == [], m.calls


COMMIT = "e83191e6" + "a" * 32
CLAUDE_LIST = ("Installed plugins:\n\n  ❯ forge@forge\n    Version: %s\n    Scope: user\n"
               "    Status: ✔ enabled\n\n  ❯ other@x\n    Version: 1234567\n")


def claude_machine(hexv):
    """A Fake whose Claude Code has forge at hexv and production at COMMIT."""
    return Fake(bins=("claude",), runs={("claude", "plugin", "list"): (0, CLAUDE_LIST % hexv),
                                        ("git", "ls-remote"): (0, COMMIT + "\trefs/heads/production\n")})


@test
def claude_plugin_old_and_done():
    state = find("claude-plugin").check(claude_machine("5b2c7ddcdbc9"), {})
    assert state == ("old", "Forge plugin in Claude Code (5b2c7ddcdbc9, production is e83191e6)"), state
    assert find("claude-plugin").check(claude_machine(COMMIT[:12]), {}) == ("done", "Forge plugin in Claude Code")


@test
def claude_plugin_check_gives_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        find("claude-plugin").check(claude_machine(COMMIT[:12]), {})


@test
def codex_plugin_available_is_missing():
    m = Fake(bins=("codex",), runs={("codex", "plugin", "list"): (0, "forge@forge   available\n")})
    assert find("codex-plugin").check(m, {}) == ("missing", "Forge plugin in Codex")
    find("codex-plugin").act(m, {}, Script())
    assert calls_of(m, "run", "codex", "plugin", "add") == [("codex", "plugin", "add", "forge@forge")], m.calls
    runs = [argv for kind, argv in m.calls if kind == "run"]
    upgrade = runs.index(("codex", "plugin", "marketplace", "upgrade", "forge"))
    assert upgrade < runs.index(("codex", "plugin", "add", "forge@forge")), runs


@test
def listing_only_picked_agents():
    a = {"agents": ["claude"], "multiplexers": ["herdr"], "starts": "herdr", "home": False, "sandboxed": False}
    keys = [part.key for part, _, _ in install.listing(Fake(), a)]
    assert keys == ["node", "gh", "gh-signin", "claude", "claude-signin", "claude-plugin", "herdr", "muster",
                    "forge", "muster-settings", "timers"], keys


@test
def forge_launcher_install_and_collisions():
    part = find("forge")
    files = {FORGE_SOURCE: "# forge-updater: jasonrr/forge\n"}
    m = Fake(files=files)
    assert part.check(m, {})[0] == "missing"
    assert part.act(m, {}, Script())
    assert m.links == {FORGE_LINK: FORGE_SOURCE}
    assert part.check(m, {})[0] == "done"
    assert part.act(m, {}, Script())
    for extra, links in (({FORGE_LINK: "Foundry"}, {}),
                         ({"/foreign/forge": "Foundry"}, {FORGE_LINK: "/foreign/forge"}),
                         ({}, {FORGE_LINK: "/gone/forge"})):
        m = Fake(files=dict(files, **extra), links=links)
        assert part.check(m, {})[0] == "cannot"
        assert not part.act(m, {}, Script())
        assert m.files == dict(files, **extra) and m.links == links
    m = Fake()
    state, detail = part.check(m, {})
    assert state == "cannot" and "main" in detail and "bash scripts/install.sh" in detail, detail
    assert not part.act(m, {}, Script()) and not m.links


@test
def forge_bootstrap_check_does_not_link():
    m = Fake(files={FORGE_SOURCE: "# forge-updater: jasonrr/forge\n"})
    with parts(find("forge")):
        code, out = printed(lambda: install.main(["--check"], Script(), m))
    assert code == 1 and "Forge command" in out, out
    assert not m.links and m.files == {FORGE_SOURCE: "# forge-updater: jasonrr/forge\n"}


@contextlib.contextmanager
def forge_worktree():
    """Run the bootstrap's discovery from a real linked checkout with no launcher on main."""
    with tempfile.TemporaryDirectory(prefix="forge worktree ") as tmp:
        base = Path(tmp).resolve()
        home, primary, track = (base / name for name in ("home", "primary", "track"))
        home.mkdir()
        git = shutil.which("git")
        env = {"HOME": str(home), "PATH": str(Path(git).parent) + os.pathsep + os.defpath,
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Forge Test",
               "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_NAME": "Forge Test",
               "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        with patch.dict(os.environ, env, clear=True):
            def run_git(*args):
                subprocess.run([git, *args], cwd=base, check=True, capture_output=True)

            run_git("init", "-q", "-b", "main", str(primary))
            run_git("-C", str(primary), "commit", "-qm", "initial", "--allow-empty")
            run_git("-C", str(primary), "worktree", "add", "-q", "--detach", str(track))
            source = track / "scripts/forge"
            source.parent.mkdir()
            shutil.copy2(Path(__file__).with_name("forge"), source)
            with patch.object(install, "__file__", str(source.with_name("install.py"))):
                yield primary, source, run_git


@test
def forge_launcher_from_package():
    with forge_worktree() as (primary, source, run_git):
        root = Path.home() / ".local/share/forge/app"
        (root / "scripts").mkdir(parents=True)
        shutil.copy2(source, root / "scripts/forge")
        marker = root / ".forge-revision"
        marker.write_text(COMMIT + "\n")
        with patch.object(install, "__file__", str(root / "scripts/install.py")):
            m = install.Machine()
            assert m.root == m.primary_root == root
            assert install.forge_act(m, {}, Script())
            assert install.forge_check(m, {})[0] == "done"
            launcher = m.bin / "forge"
            launcher.unlink()
            launcher.symlink_to(source)
            assert not install.forge_act(m, {}, Script())
            assert launcher.resolve() == source
            run_git("init", "-q", str(Path.home()))
            for bad in ("", "v1", COMMIT + "\nextra", COMMIT):
                marker.write_text(bad)
                assert install.Machine().primary_root is None
            marker.unlink()
            assert install.Machine().primary_root is None
            marker.write_text(COMMIT + "\n")
            assert install.Machine().primary_root == root
            stage = primary.parent / "stage"
            root.rename(stage)
            root.symlink_to(stage)
            assert install.Machine().primary_root is None


@test
def forge_launcher_uses_the_primary_checkout_not_the_track():
    part = find("forge")
    with forge_worktree() as (primary, source, _):
        m = install.Machine()
        state, detail = part.check(m, {})
        assert state == "cannot" and "main checkout" in detail, (state, detail)
        assert not part.act(m, {}, Script())
        launcher = m.bin / "forge"
        assert not launcher.is_symlink()
        main_source = primary / "scripts/forge"
        main_source.parent.mkdir()
        shutil.copy2(source, main_source)
        assert part.act(m, {}, Script())
        assert os.readlink(launcher) == str(main_source)
        assert part.check(m, {})[0] == "done"


@test
def forge_launcher_refuses_the_track_if_git_discovery_fails():
    part = find("forge")
    with forge_worktree() as (_, source, _):
        with patch.dict(os.environ, {"PATH": os.environ["HOME"]}):
            m = install.Machine()
        assert m.root == source.parents[1], m.root  # other Parts still have the bootstrap fallback
        state, detail = part.check(m, {})
        assert state == "cannot" and "main checkout" in detail, (state, detail)
        assert not part.act(m, {}, Script())
        assert not (m.bin / "forge").is_symlink()


@test
def forge_launcher_ignores_inherited_git_checkout_selectors():
    part = find("forge")
    with forge_worktree() as (primary, source, run_git):
        decoy = primary.with_name("decoy")
        run_git("init", "-q", str(decoy))
        (decoy / "scripts").mkdir()
        shutil.copy2(source, decoy / "scripts/forge")
        with patch.dict(os.environ, {"GIT_DIR": str(decoy / ".git"), "GIT_COMMON_DIR": str(decoy / ".git"),
                                     "GIT_WORK_TREE": str(decoy)}):
            m = install.Machine()
        state, detail = part.check(m, {})
        assert state == "cannot" and "main checkout" in detail, (state, detail)
        assert not part.act(m, {}, Script())
        assert not (m.bin / "forge").is_symlink()


@test
def forge_launcher_refuses_nonexecutable_sources_and_preserves_the_link():
    part = find("forge")
    with forge_worktree() as (primary, source, _):
        main_source = primary / "scripts/forge"
        main_source.parent.mkdir()
        shutil.copy2(source, main_source)
        main_source.chmod(0o600)
        m = install.Machine()
        assert part.check(m, {})[0] == "cannot"
        assert not part.act(m, {}, Script())
        launcher = m.bin / "forge"
        assert not launcher.is_symlink()
        launcher.parent.mkdir(parents=True)
        launcher.symlink_to(main_source)
        assert part.check(m, {})[0] == "cannot"
        assert not part.act(m, {}, Script())
        assert os.readlink(launcher) == str(main_source)
        assert main_source.stat().st_mode & 0o777 == 0o600


@test
def herdr_check_old_and_done():
    old = Fake(bins=("herdr",), runs={("herdr", "--version"): (0, "herdr 0.9.2\n")})
    assert find("herdr").check(old, {}) == ("old", "herdr TUI 0.9.2")
    new = Fake(bins=("herdr",), runs={("herdr", "--version"): (0, "herdr 0.9.3\n")})
    assert find("herdr").check(new, {}) == ("done", "herdr TUI 0.9.3")
    assert find("herdr").check(Fake(), {}) == ("missing", "herdr TUI")


@test
def herdr_core_check_wants_the_app():
    runs = {("hc", "--version"): (0, "hc 0.1.23\n")}
    assert find("herdr-core").check(Fake(bins=("hc",), runs=runs), {}) == ("missing", "Herdr desktop app, hc 0.1.23")
    m = Fake(bins=("hc",), runs=runs, files={"/h/Applications/Herdr.app": ""})
    assert find("herdr-core").check(m, {})[0] == "done"
    m = Fake(bins=("hc",), runs={("hc", "--version"): (0, "hc 0.1.19\n")}, files={"/Applications/Herdr.app": ""})
    assert find("herdr-core").check(m, {})[0] == "old"


@test
def orca_act_detaches_after_failed_copy():
    m = Fake(arch="x64")
    m.ok(("mkdir",), ("hdiutil",))
    m.runs[("cp",)] = (1, "")
    assert find("orca").act(m, {}, Script()) is False
    assert ("fetch", "https://github.com/stablyai/orca/releases/latest/download/orca-macos-x64.dmg") in m.calls, m.calls
    assert calls_of(m, "run", "hdiutil", "detach") == [("hdiutil", "detach", "/tmp/t/mnt")], m.calls


@test
def orca_act_leaves_an_app_that_is_there():
    m = Fake(files={"/Applications/Orca.app": ""})
    result, out = printed(lambda: find("orca").act(m, {}, Script()))
    assert result is False
    assert "Orca.app is already in /Applications; update it from Orca itself" in out, out
    assert not [c for c in m.calls if c[0] == "fetch"], m.calls


@test
def fzf_act_skips_clone_when_there():
    m = Fake(files={"/h/.local/share/forge/fzf": ""})
    m.ok(("git", "clone"), ("/h/.local/share/forge/fzf/install",))
    assert find("fzf").act(m, {}, Script()) is True
    assert calls_of(m, "run", "git", "clone") == [], m.calls
    assert m.links["/h/.local/bin/fzf"] == "/h/.local/share/forge/fzf/bin/fzf", m.links


SHOW_DIR, SHOW_GIT, SHOW_INSTALL = "/h/.local/share/show", "/h/.local/share/show/.git", "/h/.local/share/show/install.sh"
SHOW_CLONE = {SHOW_DIR: "", SHOW_GIT: "", SHOW_INSTALL: ""}
SHOW_ANSWERS = {"agents": ["claude"], "multiplexers": ["herdr-core"], "starts": "herdr-core", "home": False,
                "sandboxed": False, "show": True}
SHOW_MANUAL = "manual: show (not a git clone; left alone)"


@test
def show_question_comes_only_with_the_herdr_app():
    found = install.survey(Fake())
    ask = Script(["claude"], ["herdr-core"], False, False, False, True)
    a = install.ask_answers(Fake(), ask, found)
    assert a["show"] is True and ask.asked[-1].startswith("Show, to draw"), (a, ask.asked)
    ask = Script(["claude"], ["tmux"], False, False, False)
    a = install.ask_answers(Fake(), ask, found)
    assert a["show"] is False and not any(q.startswith("Show") for q in ask.asked), (a, ask.asked)
    assert install.survey(Fake(files={SHOW_INSTALL: ""}))["show"] is True
    assert install.survey(Fake())["show"] is False


@test
def show_part_is_listed_only_when_asked_for_with_the_app():
    core = dict(SHOW_ANSWERS, show=False)

    def keys(a):
        return [part.key for part, _, _ in install.listing(Fake(), a)]

    assert "show" not in keys(core) and "show" not in keys({k: v for k, v in core.items() if k != "show"})
    assert "show" in keys(SHOW_ANSWERS)
    assert "show" not in keys(dict(SHOW_ANSWERS, multiplexers=["tmux"], starts="tmux"))


@test
def show_act_clones_then_runs_its_installer():
    part = find("show")
    m = Fake()
    assert part.check(m, {}) == ("missing", "show")
    m.ok(("git", "clone"))
    m.effects[("git", "clone")] = lambda machine, argv: machine.files.update(SHOW_CLONE)
    assert part.act(m, {}, Script()) is True
    assert ("run", ("git", "clone", "https://github.com/jasonrr/show", SHOW_DIR)) in m.calls, m.calls
    assert ("hand", ("bash", SHOW_INSTALL)) in m.calls, m.calls
    assert part.check(m, {}) == ("old", "show, update")  # a clone is always run again: no done state
    broken = Fake()  # git fails: its installer does not run
    assert part.act(broken, {}, Script()) is False
    assert not [call for call in broken.calls if call[0] == "hand"], broken.calls


@test
def show_act_pulls_a_clone_that_is_there():
    part = find("show")
    m = Fake(files=dict(SHOW_CLONE))
    m.ok(("git", "-C"))
    assert part.check(m, {}) == ("old", "show, update")
    assert part.act(m, {}, Script()) is True
    assert ("run", ("git", "-C", SHOW_DIR, "pull", "--ff-only")) in m.calls, m.calls
    assert not [call for call in m.calls if call[:2] == ("run", ("git", "clone"))], m.calls
    assert ("hand", ("bash", SHOW_INSTALL)) in m.calls, m.calls
    assert part.check(m, {}) == ("old", "show, update")


@test
def show_runs_again_after_an_install_that_failed():
    part = find("show")
    m = Fake(files=dict(SHOW_CLONE))
    m.ok(("git", "-C"))
    m.effects[("bash", SHOW_INSTALL)] = lambda machine, argv: 1  # install.sh fails, or is interrupted
    with parts(part):
        left, out = printed(lambda: install.work(m, SHOW_ANSWERS, Script(), print))
    assert left == {"show"} and "Install show ... failed" in out, (left, out)
    m.effects[("bash", SHOW_INSTALL)] = lambda machine, argv: 0  # the next run runs it again, and it ends well
    with parts(part):
        left, out = printed(lambda: install.work(m, SHOW_ANSWERS, Script(), print))
    assert left == set() and "Install show ... done" in out, (left, out)
    assert [call for call in m.calls if call == ("hand", ("bash", SHOW_INSTALL))] == [("hand", ("bash", SHOW_INSTALL))] * 2


@test
def show_folder_that_is_not_a_clone_is_left_alone():
    part = find("show")
    m = Fake(files={SHOW_DIR: "", SHOW_INSTALL: ""})
    assert part.check(m, {}) == ("cannot", SHOW_MANUAL)
    with parts(part):
        left, out = printed(lambda: install.work(m, SHOW_ANSWERS, Script(), print))
    assert left == set() and SHOW_MANUAL in out, (left, out)  # optional: it does not fail the install
    assert part.act(m, {}, Script()) is False
    assert not [call for call in m.calls if call[0] in ("run", "hand")], m.calls
    assert all(install.settled(row) for row in install.listing(m, SHOW_ANSWERS) if row[0].key == "show")


@test
def herdr_mods_check_requires_the_current_link():
    check = find("herdr-mods").check
    assert check(Fake(links=MODS), {}) == ("done", "Herdr mod: forge-open")
    for link in MODS:
        for m in (Fake(links={link: "/elsewhere/forge-open"}), Fake(files={link: ""})):
            state, detail = check(m, {})
            assert state == "cannot" and link in detail and not m.calls
        assert check(Fake(links={key: value for key, value in MODS.items() if key != link}), {})[0] == "missing"
    # A link to the old forge-show mod does not count: that mod moved to jasonrr/show.
    assert check(Fake(links={"/h/.config/herdr-app/mods/forge-show": "/repo/herdr/mods/forge-show"}), {})[0] == "missing"
    # Beside a good forge-open link, this checkout's own old link still needs install-herdr-mod.sh, which removes it.
    old = "/h/.config/herdr-app/mods/forge-show"
    for target in ("/repo/herdr/mods/forge-show", "/repo/herdr/mods/forge-show/"):
        assert check(Fake(links={**MODS, old: target}), {}) == ("missing", "Herdr mod: forge-open (retire old forge-show link)")
    assert check(Fake(links={**MODS, old: "/elsewhere/forge-show"}), {}) == ("done", "Herdr mod: forge-open")


@test
def herdr_mods_preview_from_linked_checkout():
    with forge_worktree() as (primary, source, _):
        m = install.Machine()
        src = primary / "herdr/mods/forge-open"
        src.mkdir(parents=True)
        (src / "main.js").touch()
        dst = m.home / ".config/herdr-app/mods/forge-open"
        dst.parent.mkdir(parents=True)
        dst.symlink_to(os.path.relpath(src, dst.parent))
        assert install.mods_check(m, {})[0] == "done"
        dst.unlink()
        dst.mkdir()
        assert install.mods_check(m, {})[0] == "cannot"
        dst.rmdir()
        dst.symlink_to(source.parent.parent / "herdr/mods/forge-open")
        assert install.mods_check(m, {})[0] == "cannot"


@contextlib.contextmanager
def herdr_mods_scratch():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        m = object.__new__(install.Machine)
        m.root, m.home = base / "checkout", base / "home"
        src, app = m.root / "herdr/mods", base / "app"
        (app / "mods").mkdir(parents=True)
        for mod in ("forge-open",):
            (src / mod).mkdir(parents=True)
            (app / "mods" / mod).symlink_to(src / mod)
        with patch.dict(os.environ, HERDR_APP_HOME=str(app)):
            yield base, m, src, app / "mods"


@test
def herdr_mods_check_schedules_retirement_for_dangling_absolute_link():
    with herdr_mods_scratch() as (_, m, src, mods):
        legacy = mods / "forge"
        legacy.symlink_to(src / "forge")
        assert legacy.is_symlink() and not legacy.exists()
        state = find("herdr-mods").check(m, {})
        assert state[0] == "missing", state
        assert legacy.is_symlink()


@test
def herdr_mods_check_resolves_dotdot_from_the_aliased_parent():
    with herdr_mods_scratch() as (base, m, src, mods):
        real_mods = base / "actual/config/mods"
        real_mods.parent.mkdir(parents=True)
        mods.rename(real_mods)
        mods.symlink_to(real_mods)
        real_src = base / "source-mods"
        src.rename(real_src)
        src.symlink_to(real_src)
        legacy = mods / "forge"
        legacy.symlink_to("../../../source-mods/forge")
        assert legacy.is_symlink() and not legacy.exists()
        check = find("herdr-mods").check
        assert check(m, {})[0] == "missing"
        legacy.unlink()
        assert check(m, {})[0] == "done"


@test
def herdr_mods_check_does_not_schedule_retirement_through_a_regular_file():
    with herdr_mods_scratch() as (_, m, src, mods):
        main = src / "forge-open/main.js"
        main.touch()
        (mods / "forge").symlink_to(main / "../../forge")
        state = find("herdr-mods").check(m, {})
        assert state == ("done", "Herdr mod: forge-open"), state


@test
def herdr_mods_check_does_not_schedule_retirement_for_custom_entries():
    with herdr_mods_scratch() as (base, m, src, mods):
        foreign = base / "foreign/forge"
        foreign.mkdir(parents=True)
        (src / "forge").symlink_to(foreign)
        legacy = mods / "forge"
        for target in (base / "elsewhere/forge", foreign, str(src / "forge") + "\n"):
            legacy.symlink_to(target)
            state = find("herdr-mods").check(m, {})
            assert state[0] == "done", (target, state)
            assert os.readlink(legacy) == str(target)
            legacy.unlink()
        legacy.mkdir()
        assert find("herdr-mods").check(m, {})[0] == "done"
        assert legacy.is_dir() and not legacy.is_symlink()


@test
def tmux_only_installed_when_selected():
    a = {"agents": ["claude"], "multiplexers": ["herdr"], "starts": "herdr", "home": False, "sandboxed": False}
    assert "tmux" not in {part.key for part, _, _ in install.listing(Fake(), a)}
    a["multiplexers"] = ["tmux"]
    assert "tmux" in {part.key for part, _, _ in install.listing(Fake(), a)}
    assert find("tmux").check(Fake(), a)[0] == "missing"
    assert find("tmux").check(Fake(bins=("tmux",)), a)[0] == "done"


@test
def rex_only_installed_when_selected():
    a = {"agents": ["claude"], "multiplexers": ["herdr"], "starts": "herdr", "home": False, "sandboxed": False}
    assert "rex" not in {part.key for part, _, _ in install.listing(Fake(), a)}
    a["multiplexers"] = ["rex"]
    assert "rex" in {part.key for part, _, _ in install.listing(Fake(), a)}
    assert find("rex").check(Fake(), a)[0] == "missing"
    assert find("rex").check(Fake(bins=("rex",)), a)[0] == "done"


@test
def listing_only_picked_multiplexers():
    a = {"agents": ["claude"], "multiplexers": ["herdr"], "starts": "herdr", "home": False, "sandboxed": False}
    keys = {part.key for part, _, _ in install.listing(Fake(), a)}
    assert not keys & {"orca", "orca-service", "herdr-core", "terminal-browser", "fzf", "herdr-mods"}, keys


PROMPTS_RUN = ("/t/hermes-muster/bin/python",)


def muster_machine(prompts, bins=("muster",)):
    """A Fake whose uv tool dir is /t and whose muster reads prompts."""
    return Fake(bins=bins, runs={("uv", "tool", "dir"): (0, "/t\n"), PROMPTS_RUN: (0, prompts + "\n")})


@test
def muster_check_reads_this_checkout():
    assert find("muster").check(muster_machine("/repo/engine/prompts", bins=()), {})[0] == "missing"
    state = find("muster").check(muster_machine("/other/engine/prompts"), {})
    assert state == ("old", "muster command (reads another checkout)"), state
    assert find("muster").check(muster_machine("/repo/engine/prompts"), {}) == ("done", "muster command")


@test
def muster_act_reinstalls_only_when_there():
    m = muster_machine("/other/engine/prompts")
    find("muster").act(m, {}, Script())
    assert calls_of(m, "run", "uv", "tool", "install") == [
        ("uv", "tool", "install", "--editable", "/repo/engine", "--reinstall")], m.calls
    m = muster_machine("", bins=())
    find("muster").act(m, {}, Script())
    assert calls_of(m, "run", "uv", "tool", "install") == [("uv", "tool", "install", "--editable", "/repo/engine")]


def settings_machine(code, text):
    """A Fake whose muster tick --dry-run exits code and whose settings file holds text."""
    return Fake(runs={("muster", "tick", "--dry-run"): (code, "")}, files={"/h/.muster/config.toml": text})


@test
def muster_settings_check():
    a = {"starts": "herdr", "agents": ["claude"]}
    both = 'multiplexer = "herdr"\nagent_kind = "claude"\n'
    busy = "tick is busy; settings were not checked"
    m = Fake(runs={("muster", "tick", "--dry-run"): (2, busy)}, files={"/h/.muster/config.toml": both})
    assert find("muster-settings").check(m, a)[0] == "missing"
    assert find("muster-settings").check(settings_machine(127, both), a)[0] == "missing"
    core = dict(a, starts="herdr-core")
    assert find("muster-settings").check(settings_machine(0, both), core)[0] == "missing"
    state = find("muster-settings").check(settings_machine(1, both), a)
    assert state == ("done", "muster settings (/h/.muster/config.toml)"), state
    assert find("muster-settings").check(settings_machine(0, 'multiplexer = "herdr"\n'), a)[0] == "done"
    assert find("muster-settings").check(settings_machine(0, 'agent_kind = "claude"\n'), a)[0] == "done"
    assert find("muster-settings").check(settings_machine(0, both), dict(a, starts=None))[0] == "missing"


@test
def muster_settings_act_says_what_to_pick():
    m = settings_machine(0, 'multiplexer = "herdr"\n')
    result, out = printed(lambda: find("muster-settings").act(m, {"starts": "orca", "agents": ["codex", "pi"]},
                                                              Script()))
    assert result is True
    assert 'When it asks, pick multiplexer "orca" and agent_kind "codex".' in out, out
    assert calls_of(m, "hand") == [("muster", "configure")], m.calls


@test
def plist_escapes():
    text = install.plist("a&b", ["/x/muster", "tick"], {"PATH": "/a:<b>"}, "")
    assert "a&amp;b" in text and "<string>/x/muster</string>" in text and "/a:&lt;b&gt;" in text, text
    assert text.endswith("</dict></plist>\n"), text


LABELS = ("com.forge.muster-tick", "com.forge.muster-flush", "com.forge.muster-cleanup")


@test
def timers_check_crontab():
    cron = "* * * * * muster tick\n* * * * * muster flush\n*/5 * * * * muster cleanup\n"
    m = Fake(runs={("crontab", "-l"): (0, cron)})
    state = find("timers").check(m, {})
    assert state[0] == "done" and state[1].endswith("(in your crontab)"), state
    m = Fake(runs={("crontab", "-l"): (0, "* * * * * muster tick\n")})
    assert find("timers").check(m, {})[0] != "done"
    m = Fake(runs={("crontab", "-l"): (0, "  # * * * * * muster tick\n")})
    assert find("timers").check(m, {})[0] != "done"


@test
def timers_check_launchd():
    files = {"/h/Library/LaunchAgents/%s.plist" % label: "" for label in LABELS}
    m = Fake(files=files)
    m.ok(*[("launchctl", "print", "gui/501/" + label) for label in LABELS])
    assert find("timers").check(m, {}) == ("done", "Timers: tick, flush, cleanup")
    m.runs[("launchctl", "print", "gui/501/com.forge.muster-flush")] = (1, "")
    assert find("timers").check(m, {})[0] == "missing"


@test
def timers_act_writes_three():
    m = Fake(bins=("muster",))
    m.runs[("launchctl", "bootstrap")] = (0, "")
    saved = install.pause
    install.pause = lambda seconds: None
    try:
        assert find("timers").act(m, {}, Script()) is True
    finally:
        install.pause = saved
    written = [path for path in m.files if path.startswith("/h/Library/LaunchAgents/")]
    assert len(written) == 3, written
    assert "<integer>300</integer>" in m.files["/h/Library/LaunchAgents/com.forge.muster-cleanup.plist"]
    for path in written:
        assert "<key>WorkingDirectory</key><string>/h</string>" in m.files[path], m.files[path]
    booted = calls_of(m, "run", "launchctl", "bootstrap", "gui/501")
    assert len(booted) == 3, m.calls


@test
def machine_writes_a_file_with_its_mode():
    m = object.__new__(install.Machine)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "new" / "credential"
        m.write(path, "one", 0o600)
        assert path.read_text() == "one" and path.stat().st_mode & 0o777 == 0o600, oct(path.stat().st_mode)
        path.chmod(0o644)  # an old file with a wider mode
        m.write(path, "2", 0o600)
        assert path.read_text() == "2" and path.stat().st_mode & 0o777 == 0o600, oct(path.stat().st_mode)
        m.write(path, "#!/bin/sh\n", 0o700)
        assert path.stat().st_mode & 0o777 == 0o700, oct(path.stat().st_mode)
        plain = Path(folder) / "plain"
        m.write(plain, "text")
        assert plain.read_text() == "text"


@test
def questions_ask_for_a_password_with_the_hidden_prompt():
    class Asked:
        def __init__(self, answer):
            self.answer = answer

        def ask(self):
            return self.answer

    class Hidden:  # questionary, with the hidden prompt only: any other question raises AttributeError
        answer = "secret"

        def password(self, message):
            self.message = message
            return Asked(self.answer)

    questions = object.__new__(install.Questions)
    questions.q = Hidden()
    assert questions.password("A password") == "secret" and questions.q.message == "A password"
    questions.q.answer = None  # Ctrl-C
    try:
        questions.password("A password")
    except KeyboardInterrupt:
        return
    raise AssertionError("Ctrl-C did not stop the script")


@test
def load_agent_waits_for_the_old_one_to_stop():
    m, target = Fake(), "gui/501/com.x.y"
    m.runs[("launchctl", "print", target)] = (0, "")  # the old agent runs until the second look
    m.ok(("launchctl", "bootstrap"))
    looks = []

    def look(fake, argv):
        looks.append(argv)
        if len(looks) == 2:
            fake.runs[("launchctl", "print", target)] = (1, "")

    m.effects[("launchctl", "print", target)] = look
    with no_pause():
        assert install.load_agent(m, "com.x.y", "the plist") is True
    path = "/h/Library/LaunchAgents/com.x.y.plist"
    assert m.files[path] == "the plist", m.files
    assert [argv[1] for argv in calls_of(m, "run", "launchctl")] == ["bootout", "print", "print", "bootstrap"], m.calls
    m.runs[("launchctl", "bootstrap")] = (5, "")
    with no_pause():
        assert install.load_agent(m, "com.x.y", "the plist") is False


@test
def last_check_codes():
    busy = "tick is busy; settings were not checked"
    m = Fake(runs={("muster", "tick", "--dry-run"): (2, busy)})
    result, out = printed(lambda: install.last_check(m, print))
    assert result is False and busy in out
    for code, want in ((0, True), (1, True), (2, False)):
        m = Fake(runs={("muster", "tick", "--dry-run"): (code, "x: gh failed")})
        result, out = printed(lambda: install.last_check(m, print))
        assert result is want, (code, result)
        assert code == 0 or "x: gh failed" in out, out


def main_with_last_check(code, text):
    """main over a done part and a missing part its act makes done, with tick --dry-run answering code, text."""
    m = Fake(bins=("claude", "herdr"), runs={("muster", "tick", "--dry-run"): (code, text)})
    done = install.Part("done", "Done", lambda a: True, lambda m, a: ("done", "here"), lambda m, a, ask: True)
    made = []
    late = install.Part("late", "Late", lambda a: True, lambda m, a: ("done" if made else "missing", "late"),
                        lambda m, a, ask: made.append(1) or True)
    with parts(done, late):
        return printed(lambda: install.main([], Script(["claude"], ["herdr"], False, False, False, True), m))


@test
def main_runs_the_last_check():
    code, out = main_with_last_check(2, "no settings")
    assert code == 1 and "the last check" in out, out
    code, out = main_with_last_check(1, "x: gh failed")
    assert code == 0 and "x: gh failed" in out, out


def home_plist(*args, node="/h/.local/bin/node"):
    """The plist text scripts/install-home.sh writes, one <string> per line."""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<plist version="1.0"><dict>',
             "<key>Label</key><string>com.forge.home</string>", "<key>ProgramArguments</key><array>"]
    lines += ["<string>%s</string>" % arg for arg in (node, "/repo/home/server.js") + args]
    lines += ["</array>", "<key>EnvironmentVariables</key><dict>", "<key>PATH</key><string>/a:/b</string>",
              "</dict>", "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>", "</dict></plist>"]
    return "\n".join(lines) + "\n"


HOME_PLIST = "/h/Library/LaunchAgents/com.forge.home.plist"
FULL_PLIST = home_plist("--port", "8801", "--multiplexer", "relay", "--allow", "a&amp;b@example.com",
                        "--origin", "https://mac.tail.ts.net:8802")
HOME_ANSWERS = {"agents": ["claude", "omp"], "multiplexers": ["herdr-core"], "starts": "herdr-core", "home": True,
                "sandboxed": False}


@test
def home_args_reads_the_plist():
    m = Fake(files={HOME_PLIST: FULL_PLIST})
    assert install.home_args(m) == ["/h/.local/bin/node", "/repo/home/server.js", "--port", "8801", "--multiplexer",
                                    "relay", "--allow", "a&b@example.com", "--origin",
                                    "https://mac.tail.ts.net:8802"], install.home_args(m)
    assert install.home_arg(m, "--allow") == "a&b@example.com"
    assert install.home_arg(m, "--name") is None
    assert install.home_args(Fake()) == [] and install.home_arg(Fake(), "--port") is None


@test
def home_act_keeps_the_plist():
    m = Fake(bins=("tailscale",), files={HOME_PLIST: FULL_PLIST})
    ask = Script()
    find("home").act(m, HOME_ANSWERS, ask)
    assert ask.asked == [], ask.asked
    assert calls_of(m, "run", "bash") == [("bash", "/repo/scripts/install-home.sh", "--multiplexer", "relay",
                                           "--allow", "a&b@example.com", "--name", "mac.tail.ts.net", "--port", "8801")], m.calls


@test
def home_act_keeps_the_links():
    plist = home_plist("--port", "8801", "--link", "mini=https://mini.ts.net:8802", "--link", "vps=http://x")
    m = Fake(files={HOME_PLIST: plist})
    find("home").act(m, HOME_ANSWERS, Script())
    assert calls_of(m, "run", "bash") == [("bash", "/repo/scripts/install-home.sh", "--multiplexer", "herdr-app", "--port", "8801",
                                           "--link", "mini=https://mini.ts.net:8802", "--link", "vps=http://x")], m.calls


@test
def home_act_asks_for_a_login_with_tailscale():
    m = Fake(bins=("tailscale",))
    ask = Script("")
    find("home").act(m, dict(HOME_ANSWERS, multiplexers=["herdr"]), ask)
    assert len(ask.asked) == 1, ask.asked
    assert calls_of(m, "run", "bash") == [("bash", "/repo/scripts/install-home.sh", "--multiplexer", "relay")]
    m, ask = Fake(), Script()
    find("home").act(m, HOME_ANSWERS, ask)
    assert ask.asked == [], ask.asked


@test
def home_check_names_the_multiplexer():
    m = Fake(files={HOME_PLIST: FULL_PLIST})
    m.ok(("launchctl", "print", "gui/501/com.forge.home"))
    state, detail = find("home").check(m, HOME_ANSWERS)
    assert state == "done" and detail.endswith("opens agents on the relay)"), detail
    assert detail == "Web Home (port 8801, opens agents on the relay)", detail
    assert find("home").check(Fake(), HOME_ANSWERS) == ("missing", "Web Home")


@test
def listing_home_parts():
    keys = [part.key for part, _, _ in install.listing(Fake(), HOME_ANSWERS)]
    assert "home" in keys and "adapter-claude" in keys and "tailnet" in keys, keys
    assert "adapter-omp" not in keys and "srt" not in keys, keys
    keys = [part.key for part, _, _ in install.listing(Fake(), dict(HOME_ANSWERS, home=False))]
    assert not [k for k in keys if k in ("home", "tailnet") or k.startswith("adapter-")], keys
    keys = [part.key for part, _, _ in install.listing(Fake(), dict(HOME_ANSWERS, sandboxed=True))]
    assert "srt" in keys, keys


@test
def npm_global_links_into_local_bin():
    m = Fake(runs={("npm", "i", "-g"): (0, ""), ("npm", "prefix", "-g"): (0, "/h/.local/share/forge/node\nnpm warn diagnostic\n")})
    assert find("adapter-pi").act(m, HOME_ANSWERS, Script()) is True
    assert calls_of(m, "run", "npm", "i") == [("npm", "i", "-g", "pi-acp@0.0.36")], m.calls
    assert m.links["/h/.local/bin/pi-acp"] == "/h/.local/share/forge/node/bin/pi-acp", m.links
    m = Fake(runs={("npm", "i", "-g"): (1, "")})
    assert install.npm_global(m, *install.SRT) is False
    assert m.links == {}, m.links


@test
def adapter_check_reads_npm_ls():
    for version, state in (("0.117.1", "done"), ("0.117.10", "missing"), ("0.110.0", "missing")):
        deps = {"@agentclientprotocol/claude-agent-acp": {"version": version}}
        output = json.dumps({"dependencies": deps}) + "\nnpm warn @agentclientprotocol/claude-agent-acp@0.117.1"
        m = Fake(runs={("npm", "ls", "-g", "--depth=0", "--json"): (0, output)})
        assert find("adapter-claude").check(m, HOME_ANSWERS)[0] == "missing"
        m.bins.add("claude-agent-acp")
        assert find("adapter-claude").check(m, HOME_ANSWERS) == (state, "Relay adapter: claude-agent-acp 0.117.1")


@test
def tailnet_check_states():
    assert find("tailnet").check(Fake(), HOME_ANSWERS)[0] == "cannot"
    no_allow = Fake(bins=("tailscale",), files={HOME_PLIST: home_plist("--port", "8801")})
    assert find("tailnet").check(no_allow, HOME_ANSWERS) == (
        "cannot", "Web Home on the tailnet: web Home is set for this machine only")
    served = ("https://mac.tail.ts.net:8802 (tailnet only)\n|-- / proxy http://127.0.0.1:8802\n"
              "https://mac.tail.ts.net:8804 (tailnet only)\n|-- / proxy http://127.0.0.1:8804\n")
    m = Fake(bins=("tailscale",), files={HOME_PLIST: FULL_PLIST}, runs={("tailscale", "serve", "status"): (0, served)})
    assert find("tailnet").check(m, HOME_ANSWERS) == ("done", "Web Home on the tailnet (ports 8802 and 8804)")
    m.runs[("tailscale", "serve", "status")] = (0, "https://mac.tail.ts.net:8802 (tailnet only)\n")
    assert find("tailnet").check(m, HOME_ANSWERS) == ("missing", "Web Home on the tailnet (ports 8802 and 8804)")
    m.runs[("tailscale", "serve", "status")] = (0, "No serve config\n")
    assert find("tailnet").check(m, HOME_ANSWERS) == ("missing", "Web Home on the tailnet (ports 8802 and 8804)")


@test
def tailnet_act_shares_both_ports():
    ok = {("tailscale", "serve", "--bg"): (0, "")}
    m = Fake(bins=("tailscale",), files={HOME_PLIST: FULL_PLIST}, runs=dict(ok))
    assert find("tailnet").act(m, HOME_ANSWERS, None) is True
    assert [c[1] for c in m.calls if c[0] == "run"] == [
        ("tailscale", "serve", "--bg", "--https=8802", "http://127.0.0.1:8802"),
        ("tailscale", "serve", "--bg", "--https=8804", "http://127.0.0.1:8804")], m.calls
    m = Fake(bins=("tailscale",), files={HOME_PLIST: FULL_PLIST}, runs={
        ("tailscale", "serve", "--bg", "--https=8802"): (0, ""), ("tailscale", "serve", "--bg", "--https=8804"): (1, "")})
    assert find("tailnet").act(m, HOME_ANSWERS, None) is False


@test
def main_with_tailnet_cannot():
    done = install.Part("done", "Done", lambda a: True, lambda m, a: ("done", "here"), lambda m, a, ask: True)
    ask = Script(["claude"], ["herdr"], True, False, False)
    with parts(done, find("tailnet")):
        code, out = printed(lambda: install.main([], ask, Fake(bins=("claude", "herdr"))))
    assert code == 0, (code, out)
    assert not [q for q in ask.asked if q.startswith("Do these")], ask.asked


TERMINAL_FILE, TERMINAL_CREDENTIAL = "/h/.forge/person-terminal", "/h/.forge/person-terminal-credential"
TERMINAL_SCRIPT = "/h/.forge/person-terminal.sh"
TERMINAL_PLIST = "/h/Library/LaunchAgents/com.forge.person-terminal.plist"
TERMINAL_PRINT = ("launchctl", "print", "gui/501/com.forge.person-terminal")
TERMINAL_LOG = "/h/Library/Logs/forge-person-terminal.log"
RUNNING, WAITING = (0, "\tstate = running\n"), (0, "\tstate = spawn scheduled\n")  # of launchctl print
TERMINAL_ANSWERS = {"agents": ["claude"], "multiplexers": ["herdr-core"], "starts": "herdr-core", "home": False,
                    "sandboxed": False, "terminal": True}
TERMINAL_LINES = {  # the security controls: -O, -c, and one argument after sh -c
    "herdr-core": """exec ttyd -W -O -a -d 3 -c "$(cat /h/.forge/person-terminal-credential)" -i 127.0.0.1 -p 7681 """
                  """sh -c 'exec hc attach -- "$1"' sh""",
    "tmux": """exec env -u TMUX ttyd -W -O -a -d 3 -c "$(cat /h/.forge/person-terminal-credential)" -i 127.0.0.1 """
            """-p 7682 sh -c 'exec tmux attach -t "$1"' sh""",
    "herdr": """exec ttyd -W -O -d 3 -c "$(cat /h/.forge/person-terminal-credential)" -i 127.0.0.1 -p 7683 herdr""",
}


def terminal_answers(key, **more):
    """The answers with this one multiplexer."""
    return dict(TERMINAL_ANSWERS, multiplexers=[key], starts=key, **more)


def served(fake, argv):
    """tailscale serve --bg --https=<port>: the port now shows in tailscale serve status."""
    status = ("tailscale", "serve", "status")
    port = argv[3].split("=")[1]
    line = "https://mac.tail.ts.net:%s (tailnet only)\n|-- / proxy %s\n" % (port, argv[4])
    fake.runs[status] = (0, fake.runs.get(status, (0, ""))[1] + line)


def terminal_machine(bins=("brew",), files=None, runs=None):
    """A Fake where brew installs ttyd, launchctl loads the agent and tailscale shares."""
    m = Fake(bins=bins, files=files, runs=runs)
    m.ok(("brew", "install"), ("launchctl", "bootstrap"), ("tailscale", "serve", "--bg"))
    m.effects[("brew", "install", "ttyd")] = lambda fake, argv: fake.bins.add("ttyd")
    m.effects[("launchctl", "bootstrap")] = lambda fake, argv: fake.runs.update({TERMINAL_PRINT: RUNNING})
    m.effects[("launchctl", "bootout")] = lambda fake, argv: fake.runs.pop(TERMINAL_PRINT, None)
    m.effects[("tailscale", "serve", "--bg")] = served
    return m


def terminal_act(m, a, ask):
    """Run the part's act with no pause: (its result, what it printed)."""
    with no_pause():
        return printed(lambda: find("terminal").act(m, a, ask))


@test
def terminal_part_serves_the_multiplexer_that_starts_work():
    def key(multiplexers, starts, terminal=True):
        a = dict(TERMINAL_ANSWERS, multiplexers=multiplexers, starts=starts, terminal=terminal)
        return install.terminal_key(a) if find("terminal").when(a) else None

    assert key(["herdr-core", "tmux"], "tmux") == "tmux" and key(["herdr"], "herdr") == "herdr"
    assert key(["orca", "tmux"], "orca") == "tmux"  # Orca has no link: the first picked one that has
    assert key(["orca", "rex"], "orca") is None and key(["tmux"], "tmux", terminal=False) is None
    assert not find("terminal").when({k: v for k, v in TERMINAL_ANSWERS.items() if k != "terminal"})
    keys = [part.key for part in install.PARTS]
    assert keys.index("terminal") > max(keys.index("home"), keys.index("tailnet")), keys


@test
def terminal_act_sets_up_each_multiplexer():
    for key, name, port in (("herdr-core", "herdr-app", 7681), ("tmux", "tmux", 7682), ("herdr", "herdr", 7683)):
        m, a, ask = terminal_machine(), terminal_answers(key), Script("s&cret pass")
        assert find("terminal").check(m, a) == ("missing", "Terminal in the browser (%s, port %d)" % (name, port))
        worked, out = terminal_act(m, a, ask)
        assert worked is True and find("terminal").check(m, a)[0] == "done", (key, out)
        assert m.files[TERMINAL_SCRIPT].splitlines()[-1] == TERMINAL_LINES[key], m.files[TERMINAL_SCRIPT]
        assert "until [ -s /h/.forge/person-terminal-credential ]; do" in m.files[TERMINAL_SCRIPT]
        assert m.files[TERMINAL_CREDENTIAL] == "forge:s&cret pass\n", m.files
        assert m.modes[TERMINAL_CREDENTIAL] == 0o600 and m.modes[TERMINAL_SCRIPT] == 0o700, m.modes
        assert m.files[TERMINAL_FILE] == "%s http://127.0.0.1:%d\n" % (name, port), m.files
        # The password is in its own file only: not printed, not in a command, not in another file.
        others = [text for path, text in m.files.items() if path != TERMINAL_CREDENTIAL]
        assert not [text for text in others + [out, repr(m.calls)] if "cret pass" in text], (others, out, m.calls)
        steps = [argv[:2] for argv in calls_of(m, "run") if argv[:2] != ("launchctl", "print")]
        assert steps == [("brew", "install"), ("launchctl", "bootout"), ("launchctl", "bootstrap")], steps


@test
def terminal_plist_runs_the_script_and_keeps_it_running():
    m = terminal_machine()
    terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
    agent = plistlib.loads(m.files[TERMINAL_PLIST].encode())
    assert agent["Label"] == "com.forge.person-terminal" and agent["RunAtLoad"] is agent["KeepAlive"] is True, agent
    assert agent["ProgramArguments"] == ["/bin/sh", TERMINAL_SCRIPT], agent
    assert agent["EnvironmentVariables"] == {"PATH": os.environ["PATH"], "HOME": "/h",
                                             "LANG": "en_US.UTF-8"}, agent  # no UTF-8 here: tmux draws _ for it
    assert agent["StandardOutPath"] == agent["StandardErrorPath"] == TERMINAL_LOG, agent


@test
def terminal_lines_are_those_of_the_manual():
    manual = (Path(__file__).resolve().parent / "../docs/install.md").read_text()
    for _, _, line in install.TERMINALS.values():
        assert "`" + line.replace('"$(cat FILE)"', "forge:<password>") + "`" in manual, line


@test
def terminal_script_gives_ttyd_the_password_from_the_file():
    with tempfile.TemporaryDirectory() as folder:
        home, bins = Path(folder) / "a home", Path(folder) / "bin"
        (home / ".forge").mkdir(parents=True)
        bins.mkdir()
        (bins / "ttyd").write_text('#!/bin/sh\nfor arg; do printf "%s\\n" "$arg"; done\n')
        (bins / "ttyd").chmod(0o755)
        m = Fake()
        m.home = home
        (home / ".forge/person-terminal-credential").write_text("forge:a 'b' \"c\" $HOME `d`\n")
        ends = {"herdr-core": ["sh", "-c", 'exec hc attach -- "$1"', "sh"],
                "tmux": ["sh", "-c", 'exec tmux attach -t "$1"', "sh"], "herdr": ["herdr"]}
        for key, end in ends.items():
            script = home / ".forge/person-terminal.sh"
            script.write_text(install.terminal_script(m, key))
            done = subprocess.run(["/bin/sh", str(script)], env={"PATH": "%s:/usr/bin:/bin" % bins, "TMUX": "x"},
                                  capture_output=True, text=True, timeout=20)
            args = done.stdout.splitlines()
            assert "-O" in args and args[args.index("-c") + 1] == "forge:a 'b' \"c\" $HOME `d`", (done, key)
            assert args[args.index("-i") + 1] == "127.0.0.1" and args[args.index("-p") + 2:] == end, (args, key)


@test
def terminal_credential_that_is_there_is_kept():
    m, ask = terminal_machine(bins=("ttyd",), files={TERMINAL_CREDENTIAL: "forge:mine\n"}), Script()
    assert terminal_act(m, TERMINAL_ANSWERS, ask)[0] is True
    assert ask.asked == [] and m.files[TERMINAL_CREDENTIAL] == "forge:mine\n", (ask.asked, m.files)
    assert m.modes[TERMINAL_CREDENTIAL] == 0o600, m.modes  # a file made by hand can have a wider mode
    assert calls_of(m, "run", "brew") == [], m.calls
    m, ask = terminal_machine(files={TERMINAL_CREDENTIAL: ""}), Script("", "  ", "pw")  # empty: ttyd would wait for ever
    worked, out = terminal_act(m, TERMINAL_ANSWERS, ask)
    assert worked is True and out.count("Type a password.") == 2, out
    assert m.files[TERMINAL_CREDENTIAL] == "forge:pw\n", m.files


@test
def terminal_check_wants_every_piece():
    m = terminal_machine()
    terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
    check = find("terminal").check
    assert check(m, TERMINAL_ANSWERS)[0] == "done"
    assert check(m, terminal_answers("tmux"))[0] == "missing"
    for path in (TERMINAL_CREDENTIAL, TERMINAL_FILE, TERMINAL_SCRIPT, TERMINAL_PLIST):
        text = m.files.pop(path)
        assert check(m, TERMINAL_ANSWERS)[0] == "missing", path
        m.files[path] = text
    # Both multiplexers have a line, and ttyd runs for tmux: the desktop app's terminal is not there.
    m.files[TERMINAL_FILE] += "tmux http://127.0.0.1:7682\n"
    m.files[TERMINAL_SCRIPT] = install.terminal_script(m, "tmux")
    assert check(m, TERMINAL_ANSWERS)[0] == "missing" and check(m, terminal_answers("tmux"))[0] == "done"
    for state in ((1, ""), WAITING):  # not loaded; loaded, but ttyd exits each time
        m.runs[TERMINAL_PRINT] = state
        assert check(m, terminal_answers("tmux"))[0] == "missing", state
    m.runs[TERMINAL_PRINT] = RUNNING
    m.bins.discard("ttyd")
    assert check(m, terminal_answers("tmux"))[0] == "missing"


@test
def terminal_replaces_a_script_or_agent_that_is_not_its_own():
    def rewritten(path, text):
        m = terminal_machine()
        terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
        safe, m.calls = m.files[path], []
        m.files[path], m.files[TERMINAL_LOG] = text(safe), "credential: Zm9yZ2U6cHc=\n"
        assert find("terminal").check(m, TERMINAL_ANSWERS)[0] == "missing", m.files[path]
        assert terminal_act(m, TERMINAL_ANSWERS, Script())[0] is True
        assert m.files[path] == safe and find("terminal").check(m, TERMINAL_ANSWERS)[0] == "done", m.files[path]
        assert calls_of(m, "run", "launchctl", "bootout") and calls_of(m, "run", "launchctl", "bootstrap"), m.calls
        assert m.files[TERMINAL_LOG] == "", m.files[TERMINAL_LOG]  # the old password is gone from the log

    rewritten(TERMINAL_SCRIPT, lambda safe: "#!/bin/sh\nexec ttyd -W -a -p 7681 hc attach\n")  # made by hand
    for part in (" -O", ' -c "$(cat /h/.forge/person-terminal-credential)"', " -d 3", " -i 127.0.0.1"):
        assert part in TERMINAL_LINES["herdr-core"], part
        rewritten(TERMINAL_SCRIPT, lambda safe: safe.replace(part, ""))
    rewritten(TERMINAL_PLIST, lambda safe: safe.replace("<key>LANG</key><string>en_US.UTF-8</string>\n", ""))
    m = terminal_machine()
    terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
    with patch.dict(os.environ, {"PATH": "/another/shell"}):  # another PATH is no reason to start it again
        assert find("terminal").check(m, TERMINAL_ANSWERS)[0] == "done"


@test
def terminal_fails_when_ttyd_does_not_stay_running():
    for good_looks in (0, 3):  # an older ttyd holds the port: this one exits at once, or a little later
        m, looks = terminal_machine(), []

        def look(fake, argv):
            if TERMINAL_PRINT in fake.runs:
                looks.append(argv)
                fake.runs[TERMINAL_PRINT] = RUNNING if len(looks) <= good_looks else WAITING

        m.effects[TERMINAL_PRINT] = look
        worked, out = terminal_act(m, TERMINAL_ANSWERS, Script("pw"))
        assert worked is False and TERMINAL_LOG in out and "port 7681" in out and "pw" not in out, out
        assert TERMINAL_FILE not in m.files and TERMINAL_PRINT not in m.runs, (m.files, m.runs)  # stopped, no link
        assert find("terminal").check(m, TERMINAL_ANSWERS)[0] == "missing"


@test
def terminal_cannot_with_no_brew():
    state, detail = find("terminal").check(Fake(), TERMINAL_ANSWERS)
    assert state == "cannot" and "brew is not on the PATH" in detail, detail
    with parts(find("terminal")):
        left, out = printed(lambda: install.work(Fake(), TERMINAL_ANSWERS, Script(), print))
    assert left == set() and "cannot: " + detail in out, (left, out)  # optional: it does not fail the install


TERMINAL_SHARE = ("tailscale", "serve", "--bg", "--https=7681", "http://127.0.0.1:7681")


@test
def terminal_is_shared_as_web_home_is():
    def act(files, status="", home=True, bins=("brew", "tailscale")):
        m = terminal_machine(bins=bins, files=files, runs={("tailscale", "serve", "status"): (0, status)})
        assert terminal_act(m, dict(TERMINAL_ANSWERS, home=home), Script("pw"))[0] is True
        return m.files[TERMINAL_FILE], calls_of(m, "run", "tailscale", "serve", "--bg")

    shared, local = "herdr-app https://mac.tail.ts.net:7681\n", "herdr-app http://127.0.0.1:7681\n"
    assert act({HOME_PLIST: FULL_PLIST}) == (shared, [TERMINAL_SHARE])
    there = "https://mac.tail.ts.net:7681 (tailnet only)\n|-- / proxy http://127.0.0.1:7681\n"
    assert act({HOME_PLIST: FULL_PLIST}, there) == (shared, [])
    # Another outside port that leads to 7681 does not share https://…:7681.
    other = "https://mac.tail.ts.net:8443 (tailnet only)\n|-- / proxy http://127.0.0.1:7681\n"
    assert act({HOME_PLIST: FULL_PLIST}, other) == (shared, [TERMINAL_SHARE])
    assert act({HOME_PLIST: home_plist("--port", "8801")}) == (local, [])  # no Tailscale logins
    assert act({HOME_PLIST: FULL_PLIST}, home=False) == (local, [])
    assert act({HOME_PLIST: FULL_PLIST}, bins=("brew",)) == (local, [])


@test
def terminal_check_follows_the_share():
    status, a = ("tailscale", "serve", "status"), dict(TERMINAL_ANSWERS, home=True)
    shared, local = "herdr-app https://mac.tail.ts.net:7681\n", "herdr-app http://127.0.0.1:7681\n"
    m = terminal_machine(bins=("brew", "tailscale"))  # web Home is not shared yet
    terminal_act(m, a, Script("pw"))
    assert m.files[TERMINAL_FILE] == local and find("terminal").check(m, a)[0] == "done", m.files
    m.files[HOME_PLIST] = FULL_PLIST  # now it is
    assert find("terminal").check(m, a)[0] == "missing"
    assert terminal_act(m, a, Script())[0] is True
    assert m.files[TERMINAL_FILE] == shared and find("terminal").check(m, a)[0] == "done", m.files
    m.runs[status], m.calls = (0, "No serve config\n"), []  # the person removed the share
    assert find("terminal").check(m, a)[0] == "missing"
    assert terminal_act(m, a, Script())[0] is True
    assert calls_of(m, "run", "tailscale", "serve", "--bg") == [TERMINAL_SHARE], m.calls
    assert find("terminal").check(m, a)[0] == "done"
    m.files[TERMINAL_FILE] = shared + local  # two lines for one multiplexer
    assert find("terminal").check(m, a)[0] == "missing"


@test
def terminal_address_keeps_the_other_lines():
    old = "tmux https://mac:7682\nherdr-app https://old:8443\nherdr http://127.0.0.1:7683\n"
    m = terminal_machine(files={TERMINAL_FILE: old})
    assert terminal_act(m, TERMINAL_ANSWERS, Script("pw"))[0] is True
    assert m.files[TERMINAL_FILE] == ("tmux https://mac:7682\nherdr http://127.0.0.1:7683\n"
                                      "herdr-app http://127.0.0.1:7681\n"), m.files[TERMINAL_FILE]


@test
def terminal_drops_the_address_and_share_of_the_multiplexer_it_replaces():
    a, off = dict(TERMINAL_ANSWERS, home=True), ("tailscale", "serve", "--https=7682", "off")
    hand = "herdr http://127.0.0.1:7683\n"  # its own ttyd, started by hand: the agent never served it
    m = terminal_machine(bins=("brew", "tailscale"), files={HOME_PLIST: FULL_PLIST, TERMINAL_FILE: hand})
    assert terminal_act(m, terminal_answers("tmux", home=True), Script("pw"))[0] is True
    before = dict(m.files)
    m.runs[off] = (1, "")
    worked, out = terminal_act(m, a, Script())
    assert worked is False and "could not stop sharing port 7682" in out and m.files == before, (out, m.files)
    m.ok(off)
    assert terminal_act(m, a, Script())[0] is True
    assert m.files[TERMINAL_FILE] == hand + "herdr-app https://mac.tail.ts.net:7681\n", m.files[TERMINAL_FILE]
    assert off in calls_of(m, "run", "tailscale"), m.calls
    m = terminal_machine()  # nothing was shared: no tailscale command to stop a share
    terminal_act(m, terminal_answers("tmux"), Script("pw"))
    assert terminal_act(m, TERMINAL_ANSWERS, Script())[0] is True
    assert m.files[TERMINAL_FILE] == "herdr-app http://127.0.0.1:7681\n", m.files[TERMINAL_FILE]
    assert not [argv for argv in calls_of(m, "run", "tailscale") if "off" in argv], m.calls


@test
def terminal_stops_at_the_first_step_that_fails():
    def fails(prefix, files=None):
        m = terminal_machine(bins=("brew", "tailscale"), files=files or {HOME_PLIST: FULL_PLIST})
        m.runs[prefix] = (1, "")
        m.effects.pop(prefix, None)
        worked, out = terminal_act(m, dict(TERMINAL_ANSWERS, home=True), Script("pw"))
        assert worked is False and TERMINAL_FILE not in m.files, (prefix, m.files)
        return m, out

    m, out = fails(("brew", "install", "ttyd"))
    assert "brew install ttyd failed" in out and TERMINAL_CREDENTIAL not in m.files, (out, m.files)
    m, out = fails(("launchctl", "bootstrap"))
    assert "launchctl could not start" in out and calls_of(m, "run", "tailscale") == [], (out, m.calls)
    _, out = fails(("tailscale", "serve", "--bg"))
    assert "tailscale serve could not share port 7681" in out, out
    m, out = fails(("none",), {HOME_PLIST: home_plist("--allow", "me@example.com")})
    assert "tailnet name" in out and calls_of(m, "run", "tailscale", "serve", "--bg") == [], (out, m.calls)


TERMINAL_QUESTION = ("A terminal in the browser, to finish a command an agent cannot run (a sudo password, a login) "
                     "from Home or your phone?")


@test
def terminal_question_comes_after_home_and_only_with_a_link():
    class Defaults(Script):
        def confirm(self, message, default):
            self.defaults = dict(getattr(self, "defaults", {}), **{message: default})
            return self._next(message)

    for key in ("herdr-core", "tmux", "herdr"):
        ask = Defaults(["claude"], [key], False, True, False, False)
        a = install.ask_answers(Fake(), ask, install.survey(Fake()))
        assert a["terminal"] is True and a["sandboxed"] is False, a
        at = ask.asked.index(TERMINAL_QUESTION)
        assert ask.asked[at - 1].startswith("Web Home") and ask.asked[at + 1].startswith("Sandboxed"), ask.asked
        assert ask.defaults[TERMINAL_QUESTION] is False, ask.defaults
    ask = Script(["claude"], ["orca", "rex"], "orca", False, False)
    a = install.ask_answers(Fake(), ask, install.survey(Fake()))
    assert a["terminal"] is False and TERMINAL_QUESTION not in ask.asked, (a, ask.asked)
    there = Fake(files={TERMINAL_PLIST: ""})  # the question starts from the launchd agent
    ask = Defaults(["claude"], ["tmux"], False, True, False)
    install.ask_answers(there, ask, install.survey(there))
    assert ask.defaults[TERMINAL_QUESTION] is True, ask.defaults


@test
def srt_part():
    assert find("srt").check(Fake(bins=("srt",)), {}) == ("done", "srt, for Sandboxed runs")


ORCA_BIN = "/Applications/Orca.app/Contents/Resources/bin/orca"
ORCA_DMG = "https://github.com/stablyai/orca/releases/latest/download/orca-macos-arm64.dmg"
HERDR_APP_INSTALL = "https://releases.herdr.dev/app/install.sh"
SCRIPTS = {
    "https://claude.ai/install.sh": (("claude",), {}),
    "https://chatgpt.com/codex/install.sh": (("codex",), {}),
    "https://pi.dev/install.sh": (("pi",), {}),
    "https://omp.sh/install": (("omp",), {}),
    "https://herdr.dev/install.sh": (("herdr",), {("herdr", "--version"): (0, "herdr 0.9.5")}),
    HERDR_APP_INSTALL: (("hc", "herdr-app"), {("hc", "--version"): (0, "hc 0.1.23")}),
    "https://terminal-browser.sh/install": (("terminal-browser",), {}),
}
CLAUDE_FORGE = "  ❯ forge@forge\n    Version: e83191e6aaaa\n\n"
SIGNED_IN = {("gh", "auth", "status"): (0, ""), ("claude", "auth", "status"): (0, ""),
             ("codex", "login", "status"): (0, ""), ("sqlite3", "-readonly"): (0, "1\n")}
PI_AUTH, PI_SETTINGS = "/h/.pi/agent/auth.json", "/h/.pi/agent/settings.json"
PI_PLUGIN = '{"packages": ["git:github.com/jasonrr/forge"]}'
MODS = {"/h/.config/herdr-app/mods/" + mod: "/repo/herdr/mods/" + mod for mod in ("forge-open",)}
NO_SETTINGS = "muster: no settings file"
ORCA_SERVICE = "/h/Library/LaunchAgents/com.stablyai.orca.serve.plist"
CODEX_FORGE, OMP_FORGE = "forge@forge  installed, enabled\n", '{"marketplace": [{"id": "forge@forge"}]}'


def sets(runs=None, files=None, links=None, bins=()):
    """An effect that puts these runs, files, links and commands on the fake."""
    def effect(fake, argv):
        fake.runs.update(runs or {})
        fake.files.update(files or {})
        fake.links.update(links or {})
        fake.bins.update(bins)
    return effect


def ran_script(fake, argv):
    """What the install script just fetched puts on the machine."""
    bins, runs = SCRIPTS[fake.fetched]
    sets(runs=runs, bins=bins)(fake, argv)


def signed(status):
    """The effect of a sign-in: its own status command now reads as signed in."""
    return sets(runs={status: SIGNED_IN[status]})


def home_installed(fake, argv):
    """install-home.sh's plist, with the port, multiplexer and login it was given, loaded."""
    args = list(argv)
    given = [args[args.index(flag) + 1] if flag in args else None for flag in ("--port", "--multiplexer", "--allow")]
    extra = ("--port", given[0] or "8801")
    for flag, value in zip(("--multiplexer", "--allow"), given[1:]):
        extra += (flag, install.escaped(value)) if value else ()
    extra += ("--origin", "https://m.example.ts.net:8802") if given[2] else ()
    fake.files[HOME_PLIST] = home_plist(*extra, node="/bin/node")
    fake.runs[("launchctl", "print", "gui/501/com.forge.home")] = (0, "")


def booted(fake, argv):
    """launchctl bootstrap: the plist's label now prints, and its process runs."""
    fake.runs[("launchctl", "print", "gui/501/" + Path(argv[-1]).name[:-len(".plist")])] = RUNNING


def npm_installed(fake, argv):
    """npm i -g: the package now shows in npm ls -g."""
    package, version = argv[-1].rsplit("@", 1)
    result = json.loads(fake.runs[("npm", "ls", "-g")][1])
    result.setdefault("dependencies", {})[package] = {"version": version}
    fake.runs[("npm", "ls", "-g")] = (0, json.dumps(result))


def effects_for(fake, multiplexer, agent):
    """Fill fake.effects and fake.runs so each command the script runs changes the fake as the real one would."""
    fake.files[FORGE_SOURCE] = "# forge-updater: jasonrr/forge\n"
    fake.ok(("mkdir",), ("rm",), ("tar",), ("mv",), ("unzip",), ("hdiutil",), ("git", "clone"),
            ("launchctl", "bootout"), ("/h/.local/share/forge/fzf/install",), ("claude", "plugin", "marketplace"))
    node, gh = "node-v26.15.0-darwin-arm64.tar.gz", "gh_2.107.0_macOS_arm64.zip"
    fake.runs.update({("curl", "-sI"): (0, "https://github.com/cli/cli/releases/tag/v2.107.0"),
                      ("npm", "prefix", "-g"): (0, "/h/.local/share/forge/node\n"), ("uv", "tool", "dir"): (0, "/t\n"),
                      ("node", "--version"): (0, "v26.15.0"), ("npm", "ls", "-g"): (0, "{}"),
                      ("git", "ls-remote"): (0, "e83191e6aaaa" + "0" * 28 + "\trefs/heads/production\n")})
    fake.files.update({"/tmp/t/index.json": NODE_INDEX, "/tmp/t/SHASUMS256.txt": "ab" * 32 + "  " + node,
                       "/tmp/t/gh_2.107.0_checksums.txt": "ab" * 32 + "  " + gh + "\n"})
    fake.sums.update({"/tmp/t/" + node: "ab" * 32, "/tmp/t/" + gh: "ab" * 32})
    settings = 'multiplexer = "%s"\nagent_kind = "%s"\n' % (multiplexer, agent)
    claude_forge = sets(runs={("claude", "plugin", "list"): (0, CLAUDE_FORGE)})
    effects = {
        ("bash", "/tmp/t/install.sh"): ran_script,
        ("gh", "auth", "login"): signed(("gh", "auth", "status")),
        ("claude", "auth", "login"): signed(("claude", "auth", "status")),
        ("codex", "login"): signed(("codex", "login", "status")),
        ("omp", "login"): signed(("sqlite3", "-readonly")),
        ("pi", "auth", "login"): sets(files={PI_AUTH: '{"x": {}}'}),
        ("claude", "plugin", "install"): claude_forge,
        ("claude", "plugin", "update"): claude_forge,
        ("codex", "plugin", "add"): sets(runs={("codex", "plugin", "list"): (0, CODEX_FORGE)}),
        ("omp", "plugin", "install"): sets(runs={("omp", "plugin", "list"): (0, OMP_FORGE)}),
        ("pi", "install"): sets(files={PI_SETTINGS: PI_PLUGIN}),
        ("cp", "-R"): sets(files={ORCA_BIN: ""}),
        (ORCA_BIN, "serve", "service", "install"): sets(files={ORCA_SERVICE: ""}),
        ("bash", "/repo/scripts/install-herdr-mod.sh"): sets(links=MODS),
        ("uv", "tool", "install"): sets(bins=("muster",), runs={
            PROMPTS_RUN: (0, "/repo/engine/prompts\n"), ("muster", "tick", "--dry-run"): (2, NO_SETTINGS)}),
        ("muster", "configure"): sets(files={"/h/.muster/config.toml": settings},
                                      runs={("muster", "tick", "--dry-run"): (0, "")}),
        ("launchctl", "bootstrap"): booted,
        ("bash", "/repo/scripts/install-home.sh"): home_installed,
        ("npm", "i", "-g"): npm_installed,
        ("tailscale", "serve", "--bg"): sets(runs={
            ("tailscale", "serve", "status"): (0, "https://m.example.ts.net:8802 (tailnet only)\nhttps://m.example.ts.net:8804 (tailnet only)\n")}),
        TERMINAL_SHARE: served,
    }
    fake.effects.update(effects)
    fake.runs.update({prefix: (0, "") for prefix in effects if prefix not in fake.runs})


@contextlib.contextmanager
def no_pause():
    """Replace install.pause with a function that does nothing, for the block."""
    saved = install.pause
    install.pause = lambda seconds: None
    try:
        yield
    finally:
        install.pause = saved


def whole(m, ask, argv=()):
    """main on m with ask, pausing nowhere: (exit code, what it printed)."""
    with no_pause():
        return printed(lambda: install.main(list(argv), ask, m))


# Web Home yes, the browser terminal no, Sandboxed runs yes, show no
BARE_ANSWERS = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, False, True, False)


def bare_machine():
    """A Mac with only git, curl, uv, tar, unzip and tailscale, whose commands do what they say."""
    m = Fake(bins=("git", "curl", "uv", "tar", "unzip", "tailscale"))
    effects_for(m, "herdr-core", "claude")
    return m


def first(m, kind, *prefix):
    """The index in m.calls of the first call of this kind: a fetch by its URL, a run or hand by an argv prefix."""
    for i, (k, what) in enumerate(m.calls):
        if k == kind and (what == prefix[0] if kind == "fetch" else what[:len(prefix)] == prefix):
            return i
    raise AssertionError("no %s %r in %r" % (kind, prefix, m.calls))


@test
def whole_bare_machine():
    m = bare_machine()
    code, out = whole(m, Script(*BARE_ANSWERS + (True, "me@example.com")))
    assert code == 0, out
    assert out.splitlines()[-1] == "Forge is fully running. Restart Claude Code, or run /reload-plugins.", out
    order = [("fetch", "https://nodejs.org/dist/index.json"), ("run", "curl", "-sI"), ("hand", "gh", "auth", "login"),
             ("fetch", "https://claude.ai/install.sh"), ("hand", "claude", "auth", "login"),
             ("run", "claude", "plugin", "install"), ("fetch", "https://omp.sh/install"), ("fetch", ORCA_DMG),
             ("run", ORCA_BIN, "serve", "service", "install"), ("fetch", HERDR_APP_INSTALL),
             ("run", "bash", "/repo/scripts/install-herdr-mod.sh"), ("run", "uv", "tool", "install"),
             ("hand", "muster", "configure"), ("run", "launchctl", "bootstrap"),
             ("run", "bash", "/repo/scripts/install-home.sh"),
             ("run", "npm", "i", "-g", "@agentclientprotocol/claude-agent-acp@0.117.1"),
             ("run", "tailscale", "serve", "--bg"), ("run", "npm", "i", "-g", "@anthropic-ai/sandbox-runtime@0.0.83")]
    found = [first(m, *step) for step in order]
    assert found == sorted(found), list(zip(order, found))
    words = [w for _, what in m.calls for w in ((what,) if isinstance(what, str) else what)]
    assert not [w for w in words if "codex" in w or "pi-acp" in w or "herdr.dev/install.sh" in w], words


def design_mac():
    """The Mac of the design (2026-12-14): everything but muster, its settings and timers, the adapters, srt
    and the tailnet share; Claude Code's plugin is old; web Home opens agents on the relay."""
    m = Fake(bins=("git", "curl", "uv", "tar", "unzip", "tailscale", "node", "npm", "npx", "gh", "claude", "codex",
                   "pi", "omp", "herdr", "hc", "herdr-app", "terminal-browser", "fzf"),
             files={ORCA_BIN: "", ORCA_SERVICE: "", PI_AUTH: '{"x": {}}', PI_SETTINGS: PI_PLUGIN,
                    HOME_PLIST: home_plist("--port", "8801", "--multiplexer", "relay", "--allow", "me@example.com")},
             links=MODS)
    effects_for(m, "herdr-core", "claude")
    m.runs.update(SIGNED_IN)
    m.runs.update({("herdr", "--version"): (0, "herdr 0.9.5"), ("hc", "--version"): (0, "hc 0.1.23"),
                   ("claude", "plugin", "list"): (0, CLAUDE_FORGE.replace("e83191e6aaaa", "5b2c7ddcdbc9")),
                   ("codex", "plugin", "list"): (0, CODEX_FORGE), ("omp", "plugin", "list"): (0, OMP_FORGE),
                   ("launchctl", "print", "gui/501/com.forge.home"): (0, ""),
                   ("tailscale", "serve", "status"): (0, "No serve config\n")})
    return m


@test
def whole_design_mac():
    m = design_mac()
    a = {"agents": ["claude", "codex"], "multiplexers": ["herdr-core"], "starts": "herdr-core", "home": True,
         "sandboxed": False}
    rows = install.listing(m, a)
    left = [(state, detail) for _, state, detail in rows if state != "done"]
    want = ["Forge plugin in Claude Code", "muster command", "Forge command", "muster settings", "Timers",
            "Relay adapter: claude-agent-acp", "Relay adapter: codex-acp", "Web Home on the tailnet"]
    assert len(left) == len(want) and all(d.startswith(w) for (_, d), w in zip(left, want)), left
    assert left[0][0] == "old", left
    home = [detail for part, state, detail in rows if part.key == "home" and state == "done"]
    assert home and home[0].endswith("opens agents on the relay)"), rows
    # home, no browser terminal, no Sandboxed, no show, go
    ask = Script(["claude", "codex"], ["herdr-core"], True, False, False, False, True)
    code, out = whole(m, ask)
    assert code == 0, out
    assert out.rstrip().endswith("Forge is fully running. Restart Claude Code, or run /reload-plugins."), out
    assert [q for q in ask.asked if q.startswith("Do these")] == ["Do these 8 things now?"], ask.asked


@test
def whole_complete_machine():
    m = bare_machine()
    whole(m, Script(*BARE_ANSWERS + (True, "me@example.com")))
    m.calls = []
    ask = Script(*BARE_ANSWERS)
    code, out = whole(m, ask)
    assert code == 0 and "Forge is fully running." in out, out
    assert not [q for q in ask.asked if q.startswith("Do these")], ask.asked
    assert calls_of(m, "hand") == [], m.calls
    assert whole(m, Script(), ["--check"])[0] == 0
    ask = Script()
    assert whole(bare_machine(), ask, ["--check"])[0] == 1
    assert ask.asked == [], ask.asked


@test
def whole_shares_the_browser_terminal_when_web_home_comes_later():
    def answers(home):
        return (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", home, True, True, False, True)

    m = bare_machine()
    m.bins.add("ttyd")
    code, out = whole(m, Script(*answers(False) + ("s3cret",)))
    assert code == 0 and m.files[TERMINAL_FILE] == "herdr-app http://127.0.0.1:7681\n", (out, m.files.get(TERMINAL_FILE))
    ask = Script(*answers(True) + ("me@example.com",))  # the credential file is there: no password question
    code, out = whole(m, ask)
    assert code == 0 and ask.answers == [] and "Set up the terminal in the browser ... done" in out, (out, ask.answers)
    assert m.files[TERMINAL_FILE] == "herdr-app https://m.example.ts.net:7681\n", m.files[TERMINAL_FILE]
    assert calls_of(m, "run", *TERMINAL_SHARE), m.calls


@test
def whole_with_the_browser_terminal():
    answers = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, True, True, False)
    m = bare_machine()
    m.bins.add("brew")
    m.effects[("brew", "install", "ttyd")] = sets(bins=("ttyd",))
    m.ok(("brew", "install", "ttyd"))
    ask = Script(*answers + (True, "me@example.com", "s3cret"))
    code, out = whole(m, ask)
    assert code == 0 and "Set up the terminal in the browser ... done" in out, out
    assert ask.answers == [] and "s3cret" not in out, (ask.answers, out)
    assert m.files[TERMINAL_FILE] == "herdr-app https://m.example.ts.net:7681\n", m.files[TERMINAL_FILE]
    home, port = first(m, "run", "bash", "/repo/scripts/install-home.sh"), first(m, "run", *TERMINAL_SHARE)
    assert home < first(m, "run", "tailscale", "serve", "--bg", "--https=8802") < port, m.calls
    ask = Script(*answers)  # the second run finds nothing to do and asks for no password
    code, out = whole(m, ask)
    assert code == 0 and out.rstrip().endswith("Forge is fully running.") and ask.answers == [], (out, ask.answers)
    code, out = whole(m, Script(), ["--check"])
    assert code == 0 and "done     Terminal in the browser (herdr-app, port 7681)" in out, out


@test
def whole_failure_does_not_stop_the_rest():
    m = bare_machine()
    m.broken.add(ORCA_DMG)
    code, out = whole(m, Script(*BARE_ANSWERS + (True, "me@example.com")))
    assert code == 1, out
    assert "Install Orca ... failed" in out and "Install Orca's service ... skipped: needs Install Orca" in out, out
    assert calls_of(m, "run", "uv", "tool", "install"), m.calls


@test
def versions_held_to_the_manual_and_the_relay():
    here = Path(__file__).resolve().parent
    manual = (here / "../docs/muster/setup.md").read_text()
    adapters = install.adapter_pins(Fake())
    for package, pinned, _ in adapters.values():
        assert "npm i -g %s@%s" % (package, pinned) in manual, package
    assert "npm install -g %s@%s" % install.SRT[:2] in manual, install.SRT
    line = next(line for line in (here / "../engine/muster/relay.py").read_text().splitlines()
                if line.startswith("PINNED = "))
    pinned = ast.literal_eval(line[len("PINNED = "):])
    assert pinned == {command: v for _, v, command in adapters.values()}, pinned


@test
def adapter_bad_requirements_are_reported_without_using_npm():
    pins = {"claude": ["@agentclientprotocol/claude-agent-acp", "0.117.1", "claude-agent-acp"],
            "codex": ["@agentclientprotocol/codex-acp", "2.15.0", "codex-acp"],
            "pi": ["pi-acp", "0.0.36", "pi-acp"]}
    for text in (None, "{", json.dumps({"adapters": pins, "other": {}}),
                 json.dumps({"adapters": dict(pins, omp=pins["pi"])}),
                 json.dumps({"adapters": dict(pins, pi=["--prefix", "0.0.36", "pi-acp"])}),
                 json.dumps({"adapters": dict(pins, pi=["pi-acp", "latest", "pi-acp"])}),
                 json.dumps({"adapters": dict(pins, pi=["pi-acp", "0.0.36", "../pi-acp"])}),
                 json.dumps({"adapters": dict(pins, pi=pins["claude"])})):
        m = Fake(files={"/repo/scripts/forge-requirements.json": text}, bins=("srt", "npm"))
        state, detail = find("adapter-claude").check(m, HOME_ANSWERS)
        assert state == "cannot" and "forge-requirements.json" in detail, (text, state, detail)
        assert find("srt").check(m, {})[0] == "done"
        assert not m.calls, m.calls


def load_updater():
    spec = importlib.util.spec_from_file_location("forge_update", Path(__file__).with_name("forge_update.py"))
    updater = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(updater)
    # Forge ships one mod now. The rule for a second mod stays and is tested with this stand-in.
    updater.MOD_PATHS["forge-other"] = ("herdr/mods/forge-other/",)
    return updater


@contextlib.contextmanager
def update_repo(updater):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home = base / "home"
        home.mkdir()
        # git's automatic maintenance runs on after the command ends and packs a scratch repository while a test copies
        # it: two objects whose ids start with 17 are enough. gc.auto=0 does not stop it.
        (home / ".gitconfig").write_text("[maintenance]\n\tauto = false\n")
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        clean_env.update(HOME=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_NOSYSTEM="1",
                         GIT_AUTHOR_NAME="Forge Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                         GIT_COMMITTER_NAME="Forge Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        with patch.dict(os.environ, clean_env, clear=True):
            remote, local = base / "remote", base / "local"

            def git(path, *args):
                return subprocess.run(["git", *args], cwd=path, check=True, text=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()

            git(base, "init", "-q", "-b", "main", str(remote))
            (remote / "initial").write_text("initial")
            (remote / "scripts").mkdir()
            shutil.copyfile(REQUIREMENTS, remote / "scripts" / REQUIREMENTS.name)
            git(remote, "add", ".")
            git(remote, "commit", "-qm", "initial")
            git(remote, "branch", "production")
            git(base, "clone", "-q", str(remote), str(local))
            git(local, "remote", "set-url", "origin", "git@github.com:jasonrr/forge.git")

            class Scratch(updater.Machine):
                def __init__(self):
                    super().__init__()
                    self.root, self.share = local, home / "share"
                    self.network = []

                def which(self, name):
                    return None

                def exists(self, path):
                    if Path(path).is_relative_to("/Applications"):
                        return False
                    return super().exists(path)

                def run(self, argv, timeout=120, cwd=None):
                    if argv[:3] == ["git", "ls-remote", "--refs"] or argv[:3] == ["git", "fetch", "--no-tags"]:
                        assert argv.count("https://github.com/jasonrr/forge.git") == 1, argv
                        self.network.append(argv[1])
                        argv = [str(remote) if word == "https://github.com/jasonrr/forge.git" else word
                                for word in argv]
                    return super().run(argv, timeout=timeout, cwd=cwd)

            yield Scratch(), remote, git


@test
def update_repo_runs_no_background_maintenance():
    with update_repo(load_updater()) as (_, remote, git):
        trace = remote.parent / "trace"
        for name, text in (("a", "32"), ("b", "119")):  # two blobs with ids that start with 17: git would repack here
            (remote / name).write_text(text)
            assert git(remote, "hash-object", name).startswith("17"), name
        git(remote, "add", ".")
        with patch.dict(os.environ, GIT_TRACE2_EVENT=str(trace)):
            git(remote, "commit", "-qm", "two objects in 17")
        assert '"commit"' in trace.read_text() and '"maintenance"' not in trace.read_text()


def update_commit(path, git, file="incoming"):
    (path / file).write_text("remote version")
    git(path, "add", "-f", file)
    git(path, "commit", "-qm", file)
    return git(path, "rev-parse", "HEAD")


@test
def update_clean_behind_and_current():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = git(m.root, "rev-parse", "HEAD")
        assert u.checkout(m, {"main": old}, True, lambda _: None) == ("current", old, old)
        new = update_commit(remote, git)
        rows = []
        with patch.dict(os.environ, {"GIT_DIR": str(remote / ".git"), "GIT_WORK_TREE": str(remote),
                                     "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "remote.origin.url",
                                     "GIT_CONFIG_VALUE_0": "https://example.invalid/forge"}):
            assert u.main(["update", "--check"], m, rows.append) == 1
            assert u.checkout(m, {"main": new}, True, rows.append) == ("pending", old, None)
            assert m.network == ["ls-remote"] and not m.share.exists()
            assert not (m.root / ".git/FETCH_HEAD").exists()
            assert u.main(["update"], m, rows.append) == 0
        assert git(m.root, "rev-parse", "HEAD") == new
        assert git(remote, "rev-parse", "production") == old
        assert m.network == ["ls-remote", "ls-remote", "fetch"]


@test
def update_refuses_wrong_checkout():
    u = load_updater()
    for wrong in ("foreign", "linked", "detached", "untracked", "unreadable", "ahead", "rewrite"):
        with update_repo(u) as (m, remote, git):
            old = git(m.root, "rev-parse", "HEAD")
            new = update_commit(remote, git)
            if wrong == "foreign":
                git(m.root, "remote", "set-url", "origin", "https://github.com/not-forge/forge")
            elif wrong == "linked":
                git(m.root, "switch", "-qc", "other")
                linked = m.root.parent / "linked"
                git(m.root, "worktree", "add", "-q", str(linked), "main")
                m.root = linked
            elif wrong == "detached":
                git(m.root, "switch", "-q", "--detach")
            elif wrong == "untracked":
                git(m.root, "config", "status.showUntrackedFiles", "no")
                (m.root / "untracked").touch()
            elif wrong == "unreadable":
                (m.root / ".git/objects" / old[:2] / old[2:]).unlink()
            elif wrong == "ahead":
                new, old = old, update_commit(m.root, git, "local")
            elif wrong == "rewrite":
                git(m.root, "config", "url.file:///foreign.insteadOf", "https://github.com/")
            state, before, after = u.checkout(m, {"main": new}, False, lambda _: None)
            assert state == "blocked" and after is None and m.network == [], (wrong, state, before)


@test
def update_ignored_collision_and_moving_remote():
    u = load_updater()
    for moves in (False, True):
        with update_repo(u) as (m, remote, git):
            old = git(m.root, "rev-parse", "HEAD")
            new = update_commit(remote, git)
            if moves:
                update_commit(remote, git, "later")
            else:
                (m.root / ".git/info/exclude").write_text("incoming\n")
                (m.root / "incoming").write_text("local version")
            assert u.checkout(m, {"main": new}, False, lambda _: None) == ("blocked", old, None)
            assert m.network == ["fetch"]
            assert git(m.root, "rev-parse", "HEAD") == old
            if not moves:
                assert (m.root / "incoming").read_text() == "local version"


@test
def update_refuses_forged_ancestry():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = update_commit(m.root, git, "local")
        new = update_commit(remote, git)
        git(m.root, "fetch", "-q", "--no-write-fetch-head", str(remote), "main")
        assert git(m.root, "merge-base", old, new) != old
        (m.root / ".git/info/grafts").write_text(f"{new} {old}\n")
        assert git(m.root, "--no-replace-objects", "merge-base", old, new) == old
        for check in (True, False):
            assert u.checkout(m, {"main": new}, check, lambda _: None) == ("blocked", old, None)
        assert git(m.root, "rev-parse", "HEAD") == old
        assert not m.network


def check_hidden_index_change(flag):
    u = load_updater()
    with update_repo(u) as (m, _, git):
        name = "tracked\nwith newline"
        old = update_commit(m.root, git, name)
        git(m.root, "update-index", flag, "--", name)
        (m.root / name).write_text("local change")
        assert git(m.root, "status", "--porcelain") == ""
        for check in (True, False):
            result = u.checkout(m, {"main": old}, check, lambda _: None)
            assert result == ("blocked", old, None), (flag, result)
        assert (m.root / name).read_text() == "local change"


@test
def update_refuses_skip_worktree():
    check_hidden_index_change("--skip-worktree")


@test
def update_refuses_assume_unchanged():
    check_hidden_index_change("--assume-unchanged")


def change_filtered_file(path):
    old = path.stat()
    path.write_text("changed")
    # A same-size change forces Git to inspect the contents on status.
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns - 1_000_000_000))


def check_preview_filter(kind):
    u = load_updater()
    with update_repo(u) as (m, _, git):
        old = git(m.root, "rev-parse", "HEAD")
        marker = m.root.parent / "filter-ran"
        command = f"touch {shlex.quote(str(marker))}; " + ("cat" if kind == "clean" else "false")
        git(m.root, "config", "--global", f"filter.preview.{kind}", command)
        assert u.checkout(m, {"main": old}, True, lambda _: None) == ("current", old, old)
        assert not marker.exists()
        (m.root / ".git/info/attributes").write_text("initial filter=preview\n")
        change_filtered_file(m.root / "initial")
        subprocess.run(["git", "--no-optional-locks", "status", "--porcelain"],
                       cwd=m.root, capture_output=True)
        assert marker.exists(), f"control did not execute the {kind} filter"
        marker.unlink()
        result = u.checkout(m, {"main": old}, True, lambda _: None)
        assert not marker.exists(), f"preview executed the {kind} filter"
        assert result == ("blocked", old, None), result


@test
def update_check_never_runs_clean_filter():
    check_preview_filter("clean")


@test
def update_check_never_runs_process_filter():
    check_preview_filter("process")


@test
def update_check_disables_filters_during_status():
    u = load_updater()
    with update_repo(u) as (m, _, git):
        old = git(m.root, "rev-parse", "HEAD")
        marker = m.root.parent / "clean-ran"
        git(m.root, "config", "filter.preview.clean", f"touch {shlex.quote(str(marker))}; cat")
        change_filtered_file(m.root / "initial")
        run = m.run

        def activate_at_status(argv, **kwargs):
            if "status" in argv:
                (m.root / ".git/info/attributes").write_text("initial filter=preview\n")
            return run(argv, **kwargs)

        with patch.object(m, "run", side_effect=activate_at_status):
            assert u.checkout(m, {"main": old}, True, lambda _: None) == ("blocked", old, None)
        assert not marker.exists(), "status executed a filter that became active after inventory"


@test
def update_check_never_runs_submodule_filter():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        git(m.root, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(remote), "nested")
        git(m.root, "commit", "-qm", "track submodule")
        old = git(m.root, "rev-parse", "HEAD")
        nested = m.root / "nested"
        marker = m.root.parent / "filter-ran"
        git(nested, "config", "filter.preview.clean", f"touch {shlex.quote(str(marker))}; cat")
        git_dir = Path(git(nested, "rev-parse", "--absolute-git-dir"))
        (git_dir / "info/attributes").write_text("initial filter=preview\n")
        change_filtered_file(nested / "initial")
        git(m.root, "--no-optional-locks", "status", "--porcelain", "--ignore-submodules=none")
        assert marker.exists(), "control did not execute the nested filter"
        marker.unlink()
        result = u.checkout(m, {"main": old}, True, lambda _: None)
        assert not marker.exists(), "preview executed the nested filter"
        assert result == ("blocked", old, None), result


@test
def update_check_never_fetches_promised_object():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = git(m.root, "rev-parse", "HEAD")
        new = update_commit(remote, git)
        git(m.root, "config", "remote.origin.promisor", "true")
        url = "https://github.com/jasonrr/forge.git"
        git(m.root, "config", "remote.origin.url", url)
        # A lazy fetch, if attempted, calls this upload-pack and leaves evidence.
        marker = m.root.parent / "lazy-fetch"
        marker_arg = str(marker).replace("%", "%%").replace(" ", "% ")
        git(m.root, "config", f"url.ext::touch {marker_arg}.insteadOf", url)
        git(m.root, "config", "protocol.ext.allow", "always")
        assert u.checkout(m, {"main": new}, True, lambda _: None) == ("pending", old, None)
        assert not marker.exists() and not (m.root / ".git/FETCH_HEAD").exists()
        attempted = subprocess.run(["git", "cat-file", "-e", new], cwd=m.root, capture_output=True, text=True)
        assert marker.exists(), f"unguarded Git did not reach the fetch sentinel: {attempted.stderr}"


@test
def update_cli_and_ref_lookup():
    u = load_updater()

    class UpdateFake(Fake):
        def __init__(self):
            super().__init__(runs={
                ("git", "ls-remote", "--refs"): (0, COMMIT + "\trefs/heads/production\n"
                                                  "not-a-sha\trefs/heads/main\n"),
            })

        @contextlib.contextmanager
        def update_lock(self):
            yield False

    rows = []
    with patch.object(u, "Machine", side_effect=AssertionError("constructed before parsing")):
        assert u.main(["--help"], out=rows.append) == 0
        assert u.main(["update", "--help"], out=rows.append) == 0
        assert u.main(["update", "--bad"], out=rows.append) == 2
    m = UpdateFake()
    assert u.main(["update"], m, rows.append) == 1
    assert m.calls == [], m.calls
    assert u.official_refs(m, rows.append) == {"production": COMMIT}


def _clean_agent_env():
    env = patch.dict(os.environ)
    env.start()
    os.environ.pop("MUSTER_RELAY", None)
    os.environ.pop("MUSTER_PANE", None)
    return env


@test
def restart_usage():
    u = load_updater()
    env = _clean_agent_env()
    try:
        rows = []
        with patch.object(u, "Machine", side_effect=AssertionError("constructed before parsing")):
            assert u.main(["restart", "--help"], out=rows.append) == 0 and rows == [u.USAGE], rows
            for argv in (["restart", "both"], ["restart", "home", "relay"], ["restart", "home", "--agents"],
                         ["restart", "--agents", "--agents"]):
                rows.clear()
                assert u.main(argv, out=rows.append) == 2 and rows == [u.USAGE], (argv, rows)
            for var in ("MUSTER_RELAY", "MUSTER_PANE"):
                with patch.dict(os.environ, {var: "r1"}):
                    rows.clear()
                    assert u.main(["restart", "--agents"], out=rows.append) == 2, var
                    assert rows[0] == u.USAGE and "--agents cannot run inside an agent" in rows[1], rows
        with patch.dict(os.environ, {"MUSTER_RELAY": "r1"}):
            m = Fake()
            assert u.main(["restart"], m, lambda _: None) == 1 and m.calls, m.calls
    finally:
        env.stop()


H = "gui/501/com.forge.home"


@test
def restart_both():
    u = load_updater()
    env = _clean_agent_env()
    try:
        m = Fake(bins=["muster", "launchctl"])
        m.ok(("launchctl", "print", H), ("launchctl", "kickstart", "-k", H), ("/bin/muster", "serve", "--restart"),
             ("/bin/muster", "relay", "end-assistants"))
        rows = []
        assert u.main(["restart"], m, rows.append) == 0, rows
        assert rows == ["restarted: Web Home (com.forge.home)", "restarted: muster serve (relay agents keep running)"], rows
        assert [c[1] for c in m.calls] == [("launchctl", "print", H), ("launchctl", "kickstart", "-k", H),
                                           ("/bin/muster", "serve", "--restart"), ("/bin/muster", "relay", "end-assistants")], m.calls
    finally:
        env.stop()


@test
def restart_one_part():
    u = load_updater()
    env = _clean_agent_env()
    try:
        for name, other in (("home", "/bin/muster"), ("relay", "launchctl")):
            m = Fake(bins=["muster", "launchctl"])
            m.ok(("launchctl", "print", H), ("launchctl", "kickstart", "-k", H), ("/bin/muster", "serve", "--restart"),
                 ("/bin/muster", "relay", "end-assistants"))
            assert u.main(["restart", name], m, lambda _: None) == 0
            assert m.calls and not any(c[1][0] == other for c in m.calls), (name, m.calls)
    finally:
        env.stop()


@test
def restart_not_installed_and_failures_keep_going():
    u = load_updater()
    env = _clean_agent_env()
    try:
        m = Fake(runs={("launchctl", "print", H): (113, "")})
        rows = []
        assert u.main(["restart"], m, rows.append) == 1
        assert rows == ["not installed: Web Home (run scripts/install-home.sh, or stop and start your own server)",
                        "not installed: muster"], rows
        assert not any(c[1][:2] == ("launchctl", "kickstart") for c in m.calls)
        m = Fake(bins=["muster"], runs={
            ("launchctl", "print", H): (0, ""), ("launchctl", "kickstart", "-k", H): (5, ""),
            ("/bin/muster", "serve", "--restart"): (1, "muster serve was not started again: process 9 did not stop\n")})
        rows = []
        assert u.main(["restart"], m, rows.append) == 1
        assert rows == ["failed: Web Home (launchctl kickstart exit 5)",
                        "failed: muster serve (muster serve was not started again: process 9 did not stop)"], rows
    finally:
        env.stop()


@test
def restart_assistants():
    u = load_updater()
    env = _clean_agent_env()
    try:
        done = "restarted: relay assistant-general (Forge Assistant; its next message opens the chat again)"
        skip = "skipped: relay assistant-t_01234567 (Forge Assistant; not idle, run again when it is idle)"
        bad = "failed: relay assistant-t_01234567 (Forge Assistant; the relay did not end)"
        old = "skipped: Forge Assistant (this muster is older and cannot restart it: run forge update, then this command again)"
        for answer, code, lines in (
                ((0, f"{done}\n{skip}\n"), 0, [done, skip]), ((1, f"{done}\n{bad}\n"), 1, [done, bad]), ((2, ""), 0, [old]),
                ((124, ""), 1, ["failed: Forge Assistant (muster relay end-assistants exit 124)"]),
                ((1, f"{done}\n"), 1, [done, "failed: Forge Assistant (muster relay end-assistants exit 1)"])):
            m = Fake(bins=["muster"], runs={("/bin/muster", "serve", "--restart"): (0, ""), ("/bin/muster", "relay", "end-assistants"): answer})
            rows = []
            assert u.main(["restart", "relay"], m, rows.append) == code, (answer, rows)
            assert rows == ["restarted: muster serve (relay agents keep running)", *lines], rows
    finally:
        env.stop()


@test
def restart_agents():
    u = load_updater()
    env = _clean_agent_env()
    try:
        def relay(id, kind, state, track, cwd):
            return {"id": id, "kind": kind, "state": state, "track": track, "cwd": cwd}

        def machine(*, e5=True, listing=None):
            relays = [relay("a1", "claude", "idle", "/w/feat-one", "/w/feat-one/sub"),
                      relay("b2", "omp", "working", None, "/w/feat-two"),
                      relay("c3", "claude", "gone", None, "/w/feat-three"),
                      relay("d4", "claude", "idle", None, "/w/feat-four")]
            runs = {("launchctl", "print", H): (0, ""), ("launchctl", "kickstart", "-k", H): (0, ""),
                    ("/bin/muster", "serve", "--restart"): (0, ""), ("/bin/muster", "relay", "end-assistants"): (0, ""),
                    ("/bin/muster", "relay", "list", "--json"): listing or (0, json.dumps({"relays": relays + (
                        [relay("e5", "pi", "idle", None, "/w/feat-five")] if e5 else [])})),
                    ("/bin/muster", "relay", "restart", "a1", "--idle"): (0, ""),
                    ("/bin/muster", "relay", "restart", "d4", "--idle"): (1, "not idle\n"),
                    ("/bin/muster", "relay", "restart", "e5", "--idle"): (1, "a relay already runs in this folder: zz\n")}
            return Fake(bins=["muster", "launchctl"], runs=runs)

        m = machine()
        rows = []
        assert u.main(["restart", "relay", "--agents"], m, rows.append) == 1
        skip = "; not idle, run again when it is idle)"
        assert rows == [
            "restarted: muster serve",
            "restarted: relay a1 (claude, feat-one)",
            "skipped: relay b2 (omp, feat-two" + skip,
            "skipped: relay d4 (claude, feat-four" + skip,
            "failed: relay e5 (a relay already runs in this folder: zz); "
            "if it ended, start it again: muster relay restart e5"], rows
        assert [list(c[1]) for c in m.calls if c[1][1:3] == ("relay", "restart")] == [
            ["/bin/muster", "relay", "restart", i, "--idle"] for i in ("a1", "d4", "e5")], m.calls
        assert u.main(["restart", "relay", "--agents"], machine(e5=False), lambda _: None) == 0
        m = machine(e5=False)
        m.runs[("/bin/muster", "relay", "restart", "a1", "--idle")] = (1, "works in the background: sleep 45\n")
        rows = []
        assert u.main(["restart", "relay", "--agents"], m, rows.append) == 0
        assert rows[1] == "skipped: relay a1 (claude, feat-one; works in the background: sleep 45; run again when that is over)", rows
        for listing in ((1, ""), (0, "not json")):
            rows = []
            assert u.main(["restart", "relay", "--agents"], machine(listing=listing), rows.append) == 1
            assert rows == ["restarted: muster serve",
                            "failed: relay agents (muster relay list --json could not be read)"], rows
        odd = [relay("f6", "cl\naude", "idle", "/w/bad\nname\x1b[31m", "/w")]
        m = machine(listing=(0, json.dumps({"relays": odd})))
        m.runs[("/bin/muster", "relay", "restart", "f6", "--idle")] = (0, "")
        rows = []
        assert u.main(["restart", "relay", "--agents"], m, rows.append) == 0
        assert rows[1] == "restarted: relay f6 (claude, badname[31m)", rows
        m = machine()
        m.runs[("/bin/muster", "serve", "--restart")] = (1, "no\n")
        assert u.main(["restart", "relay", "--agents"], m, lambda _: None) == 1
        assert not any(c[1][1] == "relay" for c in m.calls)
        m = machine(e5=False)
        m.runs[("/bin/muster", "relay", "end-assistants")] = (1, "failed: relay assistant-general (Forge Assistant; the relay did not end)\n")
        rows = []
        assert u.main(["restart", "relay", "--agents"], m, rows.append) == 1
        assert rows[1].startswith("failed: relay assistant-general") and "restarted: relay a1 (claude, feat-one)" in rows, rows
        m = machine()
        rows = []
        u.main(["restart", "--agents"], m, rows.append)
        assert rows[0] == "restarted: Web Home (com.forge.home)", rows
    finally:
        env.stop()


@test
def update_uses_the_script_checkout_and_no_startup_git_probe():
    u = load_updater()
    with tempfile.TemporaryDirectory() as tmp:
        foreign = Path(tmp).resolve()
        with patch.object(u.Machine, "run", return_value=(0, str(foreign / ".git") + "\n")) as run:
            m = u.Machine()
        assert m.root == Path(u.__file__).resolve().parents[1]
        assert not any(call.args[0][0] == "git" for call in run.call_args_list)


@test
def update_ref_lookup_ignores_global_url_rewrites():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        # Scratch replaces only the official network URL; a global rewrite of the
        # replacement still must not affect the actual read-only lookup.
        git(remote, "config", "--global", "url.file:///wrong.insteadOf", str(remote))
        refs = u.official_refs(m, lambda _: None)
        assert refs == {branch: git(remote, "rev-parse", branch) for branch in ("main", "production")}


@test
def update_lock_covers_apply_but_not_check():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        with m.update_lock() as locked:
            assert locked
            assert u.main(["update"], m, lambda _: None) == 1
            assert m.network == []
            assert u.main(["update", "--check"], m, lambda _: None) == 0
        assert u.main(["update"], m, lambda _: None) == 0


@test
def update_validates_the_target_before_current_or_merge():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = git(m.root, "rev-parse", "HEAD")
        new = update_commit(remote, git)
        seen = []

        def reject(path, sha):
            seen.append((path, sha))
            return False

        rows = []
        assert u.sync_main(m, m.root, old, True, rows.append, "cache", reject) == ("blocked", old, None)
        assert u.sync_main(m, m.root, new, False, rows.append, "cache", reject) == ("blocked", old, None)
        assert seen == [(m.root, old), (m.root, new)]
        assert all("manual" in row for row in rows), rows
        assert git(m.root, "rev-parse", "HEAD") == old


@test
def update_rechecks_branch_after_validation():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = git(m.root, "rev-parse", "HEAD")
        new = update_commit(remote, git)

        def switch_branch(path, _):
            git(path, "switch", "-qc", "other")
            return True

        result = u.sync_main(m, m.root, new, False, lambda _: None, "cache", switch_branch)
        assert result == ("blocked", old, None), result
        assert git(m.root, "rev-parse", "HEAD", "refs/heads/main") == f"{old}\n{old}"


@test
def update_rechecks_head_sha_after_validation():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = git(m.root, "rev-parse", "HEAD")
        middle = update_commit(remote, git)
        new = update_commit(remote, git, "later")

        def advance_head(path, _):
            git(path, "merge", "--ff-only", middle)
            return True

        result = u.sync_main(m, m.root, new, False, lambda _: None, "cache", advance_head)
        assert result == ("blocked", old, None), result
        assert git(m.root, "rev-parse", "HEAD", "refs/heads/main") == f"{middle}\n{middle}"


@test
def update_verifies_main_ref_after_current_target_validation():
    u = load_updater()
    with update_repo(u) as (m, _, git):
        old = git(m.root, "rev-parse", "HEAD")

        def switch_branch(path, _):
            git(path, "switch", "-qc", "other")
            return True

        result = u.sync_main(m, m.root, old, True, lambda _: None, "cache", switch_branch)
        assert result == ("blocked", old, None), result


@test
def update_verifies_main_ref_after_merge():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        old = git(m.root, "rev-parse", "HEAD")
        new = update_commit(remote, git)
        run = m.run

        def switch_at_merge(argv, **kwargs):
            if "merge" in argv:
                git(m.root, "switch", "-qc", "other")
            return run(argv, **kwargs)

        with patch.object(m, "run", side_effect=switch_at_merge):
            result = u.checkout(m, {"main": new}, False, lambda _: None)
        assert result == ("blocked", old, None), result
        assert git(m.root, "rev-parse", "HEAD", "refs/heads/main") == f"{new}\n{old}"


@contextlib.contextmanager
def checkout_install(updater):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()

        class Scratch(updater.Machine):
            def __init__(self):
                self.root, self.home = base / "repo", base / "home"
                self.bin, self.share, self.uid = self.home / "bin", self.home / "share", 501
                self.tools = self.home / "uv tools"
                self.venv = self.tools / "hermes-muster"
                self.py, self.entry = (self.venv / "bin" / cmd for cmd in ("python", "muster"))
                self.active = self.bin / "muster"
                self.install_path = self.active
                self.search_path = str(self.bin)
                self.mods = self.home / "custom-herdr/mods"
                self.plist = self.home / "Library/LaunchAgents/com.forge.home.plist"
                self.engine = self.root / "engine"
                self.calls, self.pip_codes = [], []
                self.home_status, self.diff_status, self.diff = 0, 0, ""
                self.target_tree = None  # Paths in the target revision; None: its object is not local.
                self.target_mode = "100644"
                self.dist = self.venv / "lib/python3/site-packages/hermes_muster-1.0.dist-info"
                self.pip_check = 0

            def env(self, name):
                return {"HERDR_APP_HOME": str(self.mods.parent), "PATH": self.search_path}.get(name)

            def which(self, name):
                if name == "uv":
                    return "/test/uv"
                assert name == "muster", name
                return next((str(p) for folder in self.search_path.split(os.pathsep)
                             if (p := Path(folder) / "muster").is_file()), None)

            def run(self, argv, timeout=120, cwd=None):
                self.calls.append(tuple(argv))
                if argv == ["launchctl", "print", "gui/501/com.forge.home"]:
                    return self.home_status, ""
                if argv[:2] == ["git", "diff"]:
                    assert cwd == self.root and "--name-only" in argv, argv
                    return self.diff_status, self.diff
                if argv[:2] == ["git", "ls-tree"]:
                    assert cwd == self.root and argv[2:4] == [TARGET, "--"], argv
                    if self.target_tree is None:
                        return 128, ""
                    return 0, "".join(f"{self.target_mode} blob {COMMIT}\t{path}\n"
                                      for path in argv[4:] if path in self.target_tree)
                if argv[:3] == ["/test/uv", "tool", "dir"]:
                    return 0, str(self.tools) + "\n"
                if argv[:5] == [str(self.py), "-E", "-s", "-B", "-c"]:
                    assert "importlib.metadata" in argv[-1] and "from muster" not in argv[-1]
                    return 0, json.dumps([str(self.dist)])
                if argv[:3] == ["/test/uv", "pip", "install"]:
                    assert [arg for arg in argv[3:] if arg != "--no-config"] == [
                        "--python", str(self.py), "--editable", str(self.engine),
                        "--reinstall-package", "hermes-muster", "--no-python-downloads"]
                    code = self.pip_codes.pop(0) if self.pip_codes else 0
                    if code:
                        self.entry.unlink()
                        return code, ""
                    self.entry.touch()
                    return 0, ""
                if argv[:3] == ["/test/uv", "pip", "check"]:
                    assert [arg for arg in argv[3:] if arg != "--no-config"] == ["--python", str(self.py)]
                    return self.pip_check, ""
                raise AssertionError(f"unexpected command: {argv}")

            def add_muster(self):
                self.engine.mkdir(parents=True)
                (self.engine / "pyproject.toml").write_text("[project]\nname = 'hermes-muster'\n")
                self.py.parent.mkdir(parents=True)
                self.py.touch()
                self.entry.touch()
                (self.venv / "pyvenv.cfg").touch()
                self.dist.mkdir(parents=True)
                (self.dist / "direct_url.json").write_text(json.dumps({
                    "url": self.engine.as_uri(), "dir_info": {"editable": True}}))
                self.active.parent.mkdir(parents=True)
                self.install_path.symlink_to(self.entry)
                (self.venv / "uv-receipt.toml").write_text(
                    '[tool]\nrequirements = [{name = "hermes-muster", editable = '
                    + json.dumps(str(self.engine))
                    + '}]\nentrypoints = [{name = "muster", from = "hermes-muster", install-path = '
                    + json.dumps(str(self.install_path)) + '}]\n')

            def add_home(self, script=None):
                self.plist.parent.mkdir(parents=True)
                with self.plist.open("wb") as fp:
                    plistlib.dump({"ProgramArguments": ["/bin/node", str(script or self.root / "home/server.js"),
                                                        "--allow", "private-login"]}, fp, fmt=plistlib.FMT_BINARY)

        yield Scratch()


TARGET = "2" * 40


def integration_rows(u, m, check=False, state="current"):
    rows = []
    after = {"current": COMMIT, "updated": TARGET}.get(state)
    ok = u.checkout_integrations(m, check, (state, COMMIT, after), rows.append, TARGET)
    return ok, "\n".join(rows)


@test
def update_checkout_integrations_links_and_home():
    u = load_updater()
    with checkout_install(u) as m:
        m.mods.mkdir(parents=True)
        (m.mods / "forge-other").symlink_to(m.root / "herdr/mods/forge-other")
        (m.mods / "forge-open").symlink_to(m.root / "herdr/mods/forge-open")
        m.add_home()
        settings = m.plist.read_bytes()
        m.diff = "home/model.js\0herdr/mods/forge-other/main.js\0herdr/mods/forge-open/main.js\0"
        ok, rows = integration_rows(u, m, state="updated")
        assert ok and "updated: Herdr mod forge-other (linked to this checkout; source changed); reopen" in rows, rows
        assert "updated: Herdr mod forge-open (linked to this checkout; source changed); reopen" in rows, rows
        assert "updated: Web Home (loaded; source changed)" in rows, rows
        assert "forge restart home" in rows, rows
        diff = next(call for call in m.calls if call[:2] == ("git", "diff"))
        assert diff[diff.index("--") + 1:] == ("home/", "herdr/mods/forge-open/", "herdr/mods/forge-other/", "engine/"), diff
        assert "private-login" not in rows and m.plist.read_bytes() == settings and not m.share.exists()
        assert not any(call[:2] == ("launchctl", "kickstart") for call in m.calls)
        m.diff_status = 128
        _, rows = integration_rows(u, m, state="updated")
        assert "changes unknown" in rows and "reopen" in rows, rows
        m.home_status = 113
        ok, rows = integration_rows(u, m, check=True)
        assert ok and "unloaded" in rows and "forge restart" not in rows and "reopen" in rows, rows
        m.home_status = 1
        _, rows = integration_rows(u, m, check=True)
        assert "unknown" in rows and "forge restart home" in rows, rows


@test
def update_checkout_integrations_leave_absent_and_foreign_sources():
    u = load_updater()
    with checkout_install(u) as m:
        ok, rows = integration_rows(u, m)
        assert ok and all(f"not installed: {name}" in rows for name in
                          ("Herdr mod forge-other", "Herdr mod forge-open", "Web Home", "muster")), rows
        assert "Herdr mod forge\n" not in rows, rows
        assert rows.count("run scripts/install-herdr-mod.sh from this checkout to link it") == 2, rows
        m.mods.mkdir(parents=True)
        (m.mods / "forge-other").symlink_to(m.root / "herdr/mods/forge-other")
        m.add_home(Path("home/server.js"))  # A relative script is never ownership proof.
        for state in ("pending", "blocked"):
            _, rows = integration_rows(u, m, check=state == "pending", state=state)
            assert f"{state}: Herdr mod forge-other (" in rows, rows
            # A preview that cannot read the target revision does not guess from the old tree.
            assert ("pending: Herdr mod forge-open (not installed; a forge update links it if the new revision ships it)"
                    if state == "pending" else
                    "not installed: Herdr mod forge-open (run scripts/install-herdr-mod.sh") in rows, rows
            assert "manual: Web Home (" in rows and "kickstart" not in rows, rows
        assert not m.share.exists()
        assert not any(call[0] == "launchctl" for call in m.calls)


@test
def update_checkout_integrations_links_a_mod_missing_while_this_checkout_owns_the_others():
    u = load_updater()
    with checkout_install(u) as m:
        for mod in ("forge-other", "forge-open"):
            source = m.root / "herdr/mods" / mod
            source.mkdir(parents=True)
            (source / "main.js").write_text("// the mod\n")
        m.mods.mkdir(parents=True)
        (m.mods / "forge-other").symlink_to(m.root / "herdr/mods/forge-other")
        m.add_home()
        for check in (False, True):
            _, rows = integration_rows(u, m, check=check, state="blocked")
            assert "not installed: Herdr mod forge-open (run scripts/install-herdr-mod.sh" in rows, rows
            assert "would link" not in rows and not os.path.lexists(m.mods / "forge-open"), rows
        # A healthy --check preview (pending) says what the update would do, from the target revision's
        # tree: the checkout is still at the old revision, and the update may add or remove the source.
        would, soft, absent = ("pending: Herdr mod forge-open (not installed; a forge update would link it to this checkout)",
                               "pending: Herdr mod forge-open (not installed; a forge update links it if the new revision ships it)",
                               "not installed: Herdr mod forge-open (run scripts/install-herdr-mod.sh")
        old_source = m.root / "herdr/mods/forge-open/main.js"
        for in_old_tree in (True, False):
            if not in_old_tree:
                old_source.unlink()
            for tree, row in ((None, soft), (set(), absent), ({"herdr/mods/forge-open/main.js"}, would)):
                m.target_tree = tree
                _, rows = integration_rows(u, m, check=True, state="pending")
                assert row in rows and sum(r in rows for r in (would, soft, absent)) == 1, (in_old_tree, tree, rows)
                assert not os.path.lexists(m.mods / "forge-open")
        # The target has a link there: it may point at nothing, so the preview does not promise.
        m.target_mode = "120000"
        _, rows = integration_rows(u, m, check=True, state="pending")
        assert soft in rows and would not in rows, rows
        old_source.write_text("// the mod\n")
        # --check says what the update would do, and changes nothing.
        ok, rows = integration_rows(u, m, check=True, state="updated")
        assert ok and ("updated: Herdr mod forge-open "
                       "(not installed; a forge update would link it to this checkout)") in rows, rows
        assert not os.path.lexists(m.mods / "forge-open")
        # The update links it, as scripts/install-herdr-mod.sh would; the next run sees it linked.
        ok, rows = integration_rows(u, m, state="updated")
        assert ok and "updated: Herdr mod forge-open (was not installed; linked to this checkout)" in rows, rows
        assert (m.mods / "forge-open").is_symlink()
        _, rows = integration_rows(u, m, state="updated")
        assert "updated: Herdr mod forge-open (linked to this checkout); reopen" in rows, rows
        # A mod linked elsewhere is not proof this checkout owns the mods: a missing one stays unlinked.
        (m.mods / "forge-open").unlink()
        foreign = m.home / "elsewhere/herdr/mods/forge-other"
        foreign.mkdir(parents=True)
        (m.mods / "forge-other").unlink()
        (m.mods / "forge-other").symlink_to(foreign)
        _, rows = integration_rows(u, m, state="updated")
        assert "manual: Herdr mod forge-other (" in rows, rows
        assert "not installed: Herdr mod forge-open (run scripts/install-herdr-mod.sh" in rows, rows


@test
def update_pulls_show_and_runs_its_installer_when_it_is_a_clone():
    u = load_updater()
    with checkout_install(u) as m:
        rows = []
        assert u.show_update(m, False, rows.append) is True and rows == [], rows  # no show folder: nothing said
        folder = u.show_dir(m)  # the folder install.py names: there is one copy of it
        folder.mkdir(parents=True)
        ran, status = [], [0]

        def run(argv, timeout=120, cwd=None):
            ran.append((tuple(argv), cwd))
            return (status.pop(0) if status else 0), ""

        m.run = run
        assert u.show_update(m, False, rows.append) is True and ran == [], (ran, rows)  # not a clone: left alone
        assert rows == ["manual: show (not a git clone; left alone)"], rows
        (folder / ".git").mkdir()
        rows.clear()
        assert u.show_update(m, True, rows.append) is True
        assert rows == ["installed: show (forge update pulls it)"], (ran, rows)  # its commits could not be read
        old, new = "a" * 40, "b" * 40
        for tip, line in ((old, f"current: show ({old[:12]})"), (new, f"available: show ({old[:12]} → {new[:12]})")):
            rows.clear()
            m.run = lambda argv, timeout=120, cwd=None: (int("merge-base" in argv and tip == new), old + "\n" if "rev-parse" in argv else tip + "\tHEAD\n")
            assert u.show_update(m, True, rows.append) is (tip == old) and rows == [line], rows
        m.run = run
        ran.clear()
        rows.clear()
        assert u.show_update(m, False, rows.append) is True
        assert ran == [(("git", "-C", str(folder), "pull", "--ff-only"), folder),
                       (("bash", str(folder / "install.sh")), folder)], ran
        assert rows == ["updated: show (pulled; its install.sh ran)"], rows
        ran.clear()
        rows.clear()
        status[:] = [1]  # a failed pull stops before the installer
        assert u.show_update(m, False, rows.append) is False
        assert ran == [(("git", "-C", str(folder), "pull", "--ff-only"), folder)] and rows == ["failed: show (git pull exited 1)"], (ran, rows)


@test
def update_mod_linked_here_reads_current_link():
    u = load_updater()
    with checkout_install(u) as m:
        source = m.root / "herdr/mods/forge-other"
        source.mkdir(parents=True)
        m.mods.mkdir(parents=True)
        link = m.mods / "forge-other"
        link.symlink_to(source)
        assert u.mod_linked_here(m, m.mods, "forge-other")
        link.unlink()
        foreign = m.home / "foreign"
        foreign.mkdir()
        link.symlink_to(foreign)
        assert not u.mod_linked_here(m, m.mods, "forge-other")
        link.unlink()
        assert not u.mod_linked_here(m, m.mods, "forge-other")
        link.symlink_to(m.home / "missing")
        assert not u.mod_linked_here(m, m.mods, "forge-other")


@test
def update_checkout_mods_rechecks_ownership_before_linking():
    u = load_updater()
    with checkout_install(u) as m:
        for name in ("forge-other", "forge-open"):
            source = m.root / "herdr/mods" / name
            source.mkdir(parents=True)
            (source / "main.js").touch()
        m.mods.mkdir(parents=True)
        link = m.mods / "forge-other"
        link.symlink_to(m.root / "herdr/mods/forge-other")
        original = u.mod_linked_here
        calls = []

        def repoint(machine, mods, name):
            calls.append(name)
            if calls.count("forge-other") == 2:
                link.unlink()
                link.symlink_to(m.home / "elsewhere")
            return original(machine, mods, name)

        with patch.object(u, "mod_linked_here", side_effect=repoint):
            _, rows = integration_rows(u, m, state="updated")
        assert "not installed: Herdr mod forge-open (run scripts/install-herdr-mod.sh" in rows, rows
        assert not os.path.lexists(m.mods / "forge-open")


@test
def update_legacy_home_advice_is_read_only_and_nonfatal():
    u = load_updater()
    with checkout_install(u) as m:
        physical_mods = m.home / "physical/config/mods"
        physical_source = m.root / "physical-source"
        (physical_source / "forge-other").mkdir(parents=True)
        physical_mods.mkdir(parents=True)
        m.mods.parent.mkdir()
        m.mods.symlink_to(physical_mods)
        source = m.root / "herdr/mods"
        source.parent.mkdir()
        source.symlink_to(physical_source)
        show = m.mods / "forge-other"
        show.symlink_to(source / "forge-other")
        show_target = os.readlink(show)
        legacy = m.mods / "forge"

        def assert_advice(advice):
            inode = legacy.lstat().st_ino if os.path.lexists(legacy) else None
            for args in (["update", "--check"], ["update"]):
                rows = []
                call_count = len(m.calls)
                assert u.main(args, m, rows.append) == 0, (args, rows)
                new_calls = m.calls[call_count:]
                assert new_calls == [("/test/uv", "tool", "dir")], (args, new_calls)
                assert any(row.startswith("current: Herdr mod forge-other (") for row in rows), rows
                assert not any(row.startswith("current: Herdr mod forge (") for row in rows), rows
                if advice is None:
                    assert not any("native Home" in row or row.endswith("Herdr mod forge") for row in rows), rows
                    assert not os.path.lexists(legacy)
                else:
                    assert any("native Home" in row and advice in row for row in rows), rows
                    assert legacy.lstat().st_ino == inode
                assert os.readlink(show) == show_target and not m.share.exists()

        with patch.multiple(u, official_refs=lambda *_: {}, checkout=lambda *_: ("current", COMMIT, COMMIT),
                            plugins=lambda *_: True, compatibility=lambda *_: True, relay_packages=lambda *_: True):
            with patch.object(m, "update_lock", side_effect=lambda: contextlib.nullcontext(True)):
                target = os.path.relpath(physical_source / "forge", physical_mods)
                legacy.symlink_to(target)
                assert not legacy.exists()
                assert_advice("scripts/install-herdr-mod.sh")
                assert os.readlink(legacy) == target
                legacy.unlink()
                assert_advice(None)

                foreign = m.root / "foreign/forge"
                foreign.mkdir(parents=True)
                (source / "forge").symlink_to(foreign)
                (source / "regular-file").touch()
                for target, advice in ((str(source / "forge") + "/", "scripts/install-herdr-mod.sh"),
                                       (str(foreign), "left alone"),
                                       (str(source / "regular-file/../forge"), "left alone"),
                                       (str(source / "missing/../forge"), "left alone"),
                                       (str(source / "forge") + "/.", "left alone")):
                    legacy.symlink_to(target)
                    assert_advice(advice)
                    assert os.readlink(legacy) == target and (source / "forge").readlink() == foreign
                    legacy.unlink()

                legacy.mkdir()
                marker = legacy / "custom.txt"
                marker.write_text("keep me")
                assert_advice("left alone")
                assert not legacy.is_symlink() and marker.read_text() == "keep me"


@test
def test_selection_rejects_any_unregistered_name_before_running():
    script = str(Path(__file__).resolve())
    toml_case = "update_checkout_muster_preview_retry_and_fingerprint"
    legacy_runner = [sys.executable, "-c",
                     "import runpy, sys; sys.version_info = (3, 10); "
                     "runpy.run_path(sys.argv.pop(1), run_name='__main__')", script]
    for runner, unknown in (([sys.executable, script], "survey_brae"), (legacy_runner, toml_case)):
        result = subprocess.run([*runner, "survey_bare", unknown], capture_output=True, text=True)
        assert result.returncode != 0 and unknown in result.stderr, result
        assert "ok survey_bare" not in result.stdout and "OK" not in result.stdout, result


def toml_test(fn):
    return test(fn) if sys.version_info >= (3, 11) else fn


@toml_test
def update_checkout_muster_refresh_ignores_uv_config():
    u = load_updater()
    with checkout_install(u) as m:
        m.add_muster()
        ok, rows = integration_rows(u, m)
        assert ok and "updated: muster" in rows, rows
        writes_and_checks = [call for call in m.calls if call[:2] == ("/test/uv", "pip")]
        assert [call[2] for call in writes_and_checks] == ["install", "check"], writes_and_checks
        assert all("--no-config" in call for call in writes_and_checks), writes_and_checks


@test
def update_uv_pip_ignores_environment_selectors():
    u = load_updater()
    m = u.Machine()
    selectors = dict.fromkeys(("UV_CONFIG_FILE", "UV_PREFIX", "UV_TARGET", "UV_WORKING_DIR", "UV_PROJECT",
                               "UV_SYSTEM_PYTHON", "UV_PYTHON", "UV_NO_EDITABLE", "UV_MANAGED_PYTHON",
                               "UV_NO_MANAGED_PYTHON", "VIRTUAL_ENV", "CONDA_PREFIX", "PYTHONHOME", "PYTHONPATH"),
                              "/test/wrong")
    selectors["UV_TOOL_DIR"] = "/test/tools"
    with patch.dict(os.environ, {**selectors, "UV_OFFLINE": "1"}, clear=True):
        with patch.object(u.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "")) as run:
            m.run(["/test/uv", "tool", "dir"], cwd=Path("/"))
            m.run(["/test/uv", "pip", "install", "--python", "/test/tools/venv/bin/python"], cwd=Path("/"))
            m.run(["/test/uv", "pip", "check", "--python", "/test/tools/venv/bin/python"], cwd=Path("/"))
        for index, call in enumerate(run.call_args_list):
            env = os.environ if call.kwargs["env"] is None else call.kwargs["env"]
            if index == 0:
                assert env.get("UV_TOOL_DIR") == "/test/tools"
            else:
                assert selectors.keys().isdisjoint(env), selectors.keys() & env.keys()
                assert env.get("UV_OFFLINE") == "1"


@toml_test
def update_checkout_muster_preview_retry_and_fingerprint():
    u = load_updater()
    with checkout_install(u) as m:
        m.add_muster()
        ok, rows = integration_rows(u, m, check=True)
        assert not ok and "available: muster" in rows and not m.share.exists(), rows
        for state in ("pending", "blocked"):
            _, rows = integration_rows(u, m, check=state == "pending", state=state)
            assert f"{state}: muster" in rows and not m.share.exists(), rows
        assert not any(call[:2] == ("/test/uv", "pip") for call in m.calls)
        m.pip_codes = [1, 0]
        ok, rows = integration_rows(u, m, state="updated")
        assert not ok and "failed: muster" in rows and not m.active.exists(), rows
        assert m.active.is_symlink() and any(m.share.iterdir())
        # The same checkout and uv environment can finish the pending update.
        ok, rows = integration_rows(u, m)
        assert ok and "updated: muster" in rows and m.active.exists(), rows
        assert "muster serve" in rows and "relay" in rows, rows
        m.calls.clear()
        m.diff = "engine/muster/config.py\0"
        ok, rows = integration_rows(u, m, state="updated")
        assert ok and "current: muster" in rows and not any(call[:2] == ("/test/uv", "pip") for call in m.calls), rows
        (m.engine / "pyproject.toml").write_text("[project]\nname = 'hermes-muster'\ndependencies = ['new-dep']\n")
        m.pip_check = 1
        ok, rows = integration_rows(u, m)
        assert not ok and "failed: muster" in rows, rows
        m.pip_check = 0
        ok, rows = integration_rows(u, m)
        assert ok and "updated: muster" in rows, rows


# Local PEP 660 backend: exercise uv without fetching any packages or importing muster.
EDITABLE_BACKEND = """from pathlib import Path
from tomllib import loads
from zipfile import ZipFile

def build_editable(wheel_directory, config_settings=None, metadata_directory=None):
    version = loads(Path('pyproject.toml').read_text())['project']['version']
    stem = 'hermes_muster-' + version
    name = stem + '-py3-none-any.whl'
    with ZipFile(Path(wheel_directory) / name, 'w') as wheel:
        dist = stem + '.dist-info/'
        wheel.writestr(dist + 'METADATA', f'Metadata-Version: 2.1\\nName: hermes-muster\\nVersion: {version}\\n')
        wheel.writestr(dist + 'WHEEL', 'Wheel-Version: 1.0\\nRoot-Is-Purelib: true\\nTag: py3-none-any\\n')
        wheel.writestr(dist + 'entry_points.txt', '[console_scripts]\\nmuster = muster:main\\n')
        wheel.writestr(dist + 'RECORD', '')
    return name
"""


@contextlib.contextmanager
def partial_uv_update(u, uv):
    with checkout_install(u) as m:
        env = {"HOME": str(m.home), "PATH": str(m.bin) + os.pathsep + os.defpath,
               "UV_TOOL_DIR": str(m.tools), "UV_TOOL_BIN_DIR": str(m.bin),
               "UV_CACHE_DIR": str(m.home / "cache"), "UV_OFFLINE": "1"}

        def native(argv, timeout=15, cwd=Path("/")):
            return subprocess.run(argv, env=env, cwd=cwd, capture_output=True, text=True,
                                  check=False, timeout=min(timeout, 15))

        def project(version):
            (m.engine / "pyproject.toml").write_text(
                f'[project]\nname = "hermes-muster"\nversion = "{version}"\n'
                '[build-system]\nrequires = []\nbuild-backend = "backend"\nbackend-path = ["."]\n')

        m.engine.mkdir(parents=True)
        (m.engine / "backend.py").write_text(EDITABLE_BACKEND)
        project("1.0")
        setup = native([uv, "tool", "install", "--no-config", "--no-python-downloads",
                        "--python", sys.executable, "--editable", str(m.engine)])
        assert setup.returncode == 0, setup.stderr
        [dist] = m.venv.glob("lib/*/site-packages/hermes_muster-1.0.dist-info")
        assert m.active.resolve() == m.entry and m.active.exists()
        project("2.0")
        run = m.run
        results = []

        def run_with_native_uv(argv, **kwargs):
            if argv[0] == "/test/uv" and argv[1] == "pip":
                m.calls.append(tuple(argv))
                if not results:
                    assert argv[2] == "install", argv
                    m.entry.unlink()
                    for child in dist.iterdir():
                        child.unlink()
                    (dist / "zlast").touch()  # Debris of a partially completed uninstall.
                    results.append("interrupted")
                    return 1, ""
                result = native([uv, *argv[1:]], **kwargs)
                results.append(result.stderr)
                return result.returncode, result.stdout
            if argv[0] == str(m.py):
                result = native(argv, **kwargs)
                return result.returncode, result.stdout
            return run(argv, **kwargs)

        with patch.object(m, "run", side_effect=run_with_native_uv):
            ok, rows = integration_rows(u, m)
            assert not ok and "failed: muster" in rows and m.active.is_symlink() and not m.active.exists(), rows
            assert [child.name for child in dist.iterdir()] == ["zlast"]
            yield m, dist, results


@toml_test
def update_checkout_muster_quarantines_old_metadata_on_version_changing_retry():
    uv = shutil.which("uv")
    if uv is None:
        return
    u = load_updater()
    with partial_uv_update(u, uv) as (m, dist, results):
        old = dist.stat()
        ok, rows = integration_rows(u, m, check=True)
        assert not ok and "available: muster" in rows and (dist / "zlast").exists() and not m.active.exists(), rows
        ok, rows = integration_rows(u, m)
        assert ok and "updated: muster" in rows and m.active.exists(), (rows, results)
        [new] = dist.parent.glob("hermes_muster-*.dist-info")
        assert new.name == "hermes_muster-2.0.dist-info"
        [quarantined] = [entry for entry in dist.parent.iterdir() if (entry / "zlast").is_file()]
        assert not quarantined.name.endswith(".dist-info") and os.path.samestat(old, quarantined.stat())


@toml_test
def update_checkout_muster_leaves_unproven_metadata_on_pending_retry():
    uv = shutil.which("uv")
    if uv is None:
        return
    u = load_updater()
    for case in ("intact foreign", "incomplete foreign", "renamed", "replaced"):
        with partial_uv_update(u, uv) as (m, dist, results):
            other = dist.with_name("hermes_muster-9.0.dist-info")
            if case == "renamed":
                dist.rename(other)
            elif case == "replaced":
                dist.rename(dist.with_suffix(".backup"))
                dist.mkdir()
                (dist / "zlast").touch()
            else:
                other.mkdir()
                (other / ("METADATA" if case == "intact foreign" else "zlast")).touch()
            before = sorted((entry.name, entry.stat().st_ino) for entry in dist.parent.iterdir())
            ok, rows = integration_rows(u, m)
            assert not ok and "manual: muster" in rows and not m.active.exists(), (case, rows, results)
            assert results == ["interrupted"], (case, results)
            assert sorted((entry.name, entry.stat().st_ino) for entry in dist.parent.iterdir()) == before, case


@toml_test
def update_checkout_muster_rejects_custom_uv_receipts():
    u = load_updater()
    for settings in ('constraints = [{name = "example", specifier = "==1.0"}]',
                     'overrides = [{name = "example", specifier = "==1.0"}]',
                     "options = {resolution = 'lowest'}"):
        with checkout_install(u) as m:
            m.add_muster()
            receipt = m.venv / "uv-receipt.toml"
            original = receipt.read_text() + 'python = "3.13"\n'
            receipt.write_text(original + settings + "\n")
            _, rows = integration_rows(u, m)
            assert "manual: muster" in rows and not m.share.exists(), rows
            receipt.write_text(original)
            ok, rows = integration_rows(u, m, check=True)
            assert not ok and "available: muster" in rows and not m.share.exists(), rows


@toml_test
def update_checkout_muster_refuses_ownership_changes_before_pip():
    u = load_updater()
    with checkout_install(u) as m:
        m.add_muster()
        write = u.write_refresh_record

        def replace_entry(path, record):
            write(path, record)
            foreign = m.home / "foreign"
            foreign.touch()
            m.active.unlink()
            m.active.symlink_to(foreign)

        with patch.object(u, "write_refresh_record", side_effect=replace_entry):
            ok, rows = integration_rows(u, m)
        assert not ok and not any(call[:2] == ("/test/uv", "pip") for call in m.calls), rows


@toml_test
def update_checkout_muster_accepts_path_aliases_not_link_aliases():
    u = load_updater()
    with checkout_install(u) as m:
        m.add_muster()
        alias = m.home / "alias"
        alias.symlink_to(m.bin)
        m.search_path = os.path.relpath(alias)
        # The on-PATH link name is unchanged; the spelling of its parent may differ.
        ok, rows = integration_rows(u, m, check=True)
        assert not ok and "available: muster" in rows, rows


@toml_test
def update_checkout_muster_leaves_shadowed_replaced_and_foreign_tools():
    u = load_updater()
    for case in ("shadowed", "replaced", "pathname", "foreign"):
        with checkout_install(u) as m:
            m.add_muster()
            if case in ("shadowed", "replaced"):
                m.pip_codes = [1]
                assert not integration_rows(u, m)[0]
                if case == "shadowed":
                    other = m.home / "other"
                    other.mkdir()
                    (other / "muster").touch()
                    m.search_path = str(other) + os.pathsep + str(m.bin)
                else:
                    cfg = m.venv / "pyvenv.cfg"
                    cfg.rename(cfg.with_suffix(".old"))
                    cfg.touch()
            elif case == "pathname":
                alternate = m.home / "path-alias"
                alternate.mkdir()
                (alternate / "muster").symlink_to(m.entry)
                m.search_path = str(alternate)
            else:
                (m.dist / "direct_url.json").write_text(json.dumps({
                    "url": (m.root / "foreign").as_uri(), "dir_info": {"editable": True}}))
            m.calls.clear()
            _, rows = integration_rows(u, m)
            assert "muster" in rows and not any(call[:2] == ("/test/uv", "pip") for call in m.calls), (case, rows)


CLAUDE_PLUGIN_LIST = "claude plugin list --json"
CLAUDE_MARKET_LIST = "claude plugin marketplace list --json"
CLAUDE_MARKET_UPDATE = "claude plugin marketplace update forge"
CLAUDE_PLUGIN_UPDATE = "claude plugin update forge@forge --scope user"
CODEX_PLUGIN_LIST = "codex plugin list --marketplace forge --json"
CODEX_MARKET_LIST = "codex plugin marketplace list --json"
CODEX_MARKET_UPGRADE = "codex plugin marketplace upgrade forge"
PI_PACKAGE_LIST = "pi list --no-approve"
OMP_PLUGIN_LIST = "omp plugin list --json"
OMP_MARKET_LIST = "omp plugin marketplace list"
OMP_MARKET_UPDATE = "omp plugin marketplace update forge"
OMP_PLUGIN_UPGRADE = "omp plugin upgrade forge@forge --scope=user"
FORGE_GITHUB = "jasonrr/forge"
PI_SOURCE = "git:github.com/jasonrr/forge"
PLUGIN_VERSION = "0.21.3"
CODEX_PAYLOAD = (".codex-plugin", "skills", "hooks", "multiplexers")


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def forge_marketplace(path, ref="production"):
    save_json(path, {"name": "forge", "plugins": [{"name": "forge", "source": {
        "source": "github", "repo": FORGE_GITHUB, "ref": ref}}]})


class HarnessScratch:
    """Real scratch Git repos with exact, test-owned responses for the four native CLIs."""

    def __init__(self, machine, remote, git):
        self.machine, self.remote, self.git = machine, remote, git
        self.claude = self.home / "custom-claude"
        self.codex = self.home / "custom-codex"
        self.pi = self.home / "custom-pi"
        self.omp = self.home / "data/omp"
        self.overrides = {"CLAUDE_CONFIG_DIR": self.claude, "CODEX_HOME": self.codex,
                          "PI_CODING_AGENT_DIR": self.pi, "XDG_DATA_HOME": self.omp.parent}
        self.bins, self.replies, self.calls = set(), {}, []
        self.config = self.codex / "config.toml"
        self.snapshot = self.codex / ".tmp/marketplaces/forge"
        self.cache = self.codex / "plugins/cache/forge/forge" / PLUGIN_VERSION
        self.claude_catalog = self.claude / "plugins/marketplaces/forge/.claude-plugin/marketplace.json"
        self.omp_catalog = self.omp / "plugins/cache/marketplaces/forge/marketplace.json"
        self.omp_cache = self.omp / "plugins/cache/plugins" / ("forge___forge___" + PLUGIN_VERSION)
        self.pi_checkout = self.pi / "git/github.com/jasonrr/forge"
        self.pi_settings = self.pi / "settings.json"

    def __getattr__(self, name):
        return getattr(self.machine, name)

    def env(self, name):
        """The test's own value for a variable, or None: the machine's environment never leaks into the code."""
        value = self.overrides.get(name)
        return str(value) if value is not None else None

    def which(self, name):
        return name if name in self.bins else None

    def run(self, argv, timeout=120, cwd=None):
        if argv[0] == "git":
            if argv[1:3] == ["ls-remote", "--refs"]:
                self.calls.append(" ".join(argv))
                assert cwd == Path("/"), cwd
            return self.machine.run(argv, timeout=timeout, cwd=cwd)
        key = " ".join(argv)
        self.calls.append(key)
        assert cwd == Path("/") and 0 < timeout <= 300, (key, cwd, timeout)
        assert key in self.replies, key
        value = self.replies[key]
        return value() if callable(value) else value

    def reply(self, cmd, value):
        self.replies[cmd] = (0, json.dumps(value))

    def clone(self, to, branch):
        to.parent.mkdir(parents=True, exist_ok=True)
        self.git(self.home, "clone", "-qb", branch, str(self.remote), str(to))
        self.git(to, "remote", "set-url", "origin", "https://github.com/jasonrr/forge.git")

    def unpublished_branch(self, repo, name="scratch-only"):
        self.git(repo, "switch", "-qc", name)
        sha = update_commit(repo, self.git, "unpublished")
        self.git(repo, "switch", "-q", "-")
        return sha

    def claude_plugin(self, sha, *, scope="user", enabled=False, payload=True):
        self.bins.add("claude")
        location = self.claude / "plugins/cache/forge/forge" / sha[:12]
        location.mkdir(parents=True, exist_ok=True)
        if payload:
            save_json(location / ".claude-plugin/plugin.json", {"name": "forge", "hooks": "./hooks/claude-hooks.json"})
            save_json(location / "hooks/claude-hooks.json", {"hooks": {}})
            (location / "hooks/session-start.sh").write_text("#!/bin/sh\n")
            skill = location / "skills/start/SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text("Forge start skill")
        self.reply(CLAUDE_PLUGIN_LIST, [{"id": "forge@forge", "scope": scope, "enabled": enabled,
                                       "version": sha[:12], "installPath": str(location)}])

    def claude_market(self, ref="production"):
        forge_marketplace(self.claude_catalog, ref)
        self.reply(CLAUDE_MARKET_LIST, [{"name": "forge", "source": "github", "repo": FORGE_GITHUB,
                                        "installLocation": str(self.claude_catalog.parents[1])}])

    def codex_registration(self, ref="production"):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text('[marketplaces.forge]\nsource_type = "git"\nsource = '
                               '"https://github.com/jasonrr/forge.git"\nref = ' + json.dumps(ref)
                               + '\n[plugins."forge@forge"]\nenabled = false\n')

    def codex_inventory(self, enabled=False, version=PLUGIN_VERSION):
        source = {"sourceType": "git", "source": "https://github.com/jasonrr/forge.git"}
        self.reply(CODEX_PLUGIN_LIST, {"installed": [{"pluginId": "forge@forge", "installed": True,
                   "enabled": enabled, "version": version, "marketplaceName": "forge",
                   "source": {"source": "local", "path": str(self.snapshot)}, "marketplaceSource": source}]})
        self.reply(CODEX_MARKET_LIST, {"marketplaces": [{"name": "forge", "root": str(self.snapshot),
                                                        "marketplaceSource": source}]})

    def prepare_codex_copy(self):
        (self.remote / "README.md").write_text("shipped documentation")
        path = self.remote / "engine/skills/coordinate/task"
        path.parent.mkdir(parents=True)
        path.symlink_to("../../../README.md")
        (path.parent / "regular").write_text("vendored skill")

    def codex_payload(self):
        if self.cache.exists():
            shutil.rmtree(self.cache)

        def omit_links(directory, names):
            return [name for name in names if (Path(directory) / name).is_symlink()]

        shutil.copytree(self.snapshot, self.cache, ignore=omit_links)

    def add_codex(self):
        self.bins.add("codex")
        save_json(self.remote / ".agents/plugins/marketplace.json", {"name": "forge", "plugins": [
            {"name": "forge", "source": {"source": "local", "path": "./"}}]})
        save_json(self.remote / ".codex-plugin/plugin.json", {"name": "forge", "version": PLUGIN_VERSION})
        for tree in CODEX_PAYLOAD[1:]:
            (self.remote / tree).mkdir()
            (self.remote / tree / "entry").write_text("old")
        self.git(self.remote, "add", ".")
        self.git(self.remote, "commit", "-qm", "Forge catalog")
        self.git(self.remote, "branch", "-f", "production", "HEAD")
        self.clone(self.snapshot, "production")
        self.codex_registration()
        self.codex_inventory()
        self.codex_payload()
        return self.git(self.snapshot, "rev-parse", "HEAD")

    def codex_release(self):
        (self.remote / "skills/entry").write_text("new")
        (self.remote / "hooks/entry").rename(self.remote / "hooks/replacement")
        self.git(self.remote, "add", ".")
        self.git(self.remote, "commit", "-qm", "same version with a skill edit and a deletion")
        self.git(self.remote, "branch", "-f", "production", "HEAD")
        return self.git(self.remote, "rev-parse", "HEAD")

    def move_production(self, checkout):
        self.git(checkout, "pull", "-q", "--ff-only", str(self.remote), "production")

    def add_pi(self, checkout=True):
        self.bins.add("pi")
        save_json(self.remote / "package.json", {"name": "forge", "pi": {"skills": ["skills"]}})
        self.git(self.remote, "add", "package.json")
        self.git(self.remote, "commit", "-qm", "pi package")
        if checkout:
            self.clone(self.pi_checkout, "main")
        save_json(self.pi_settings, {"packages": [{"source": PI_SOURCE, "skills": ["!debug"]}]})
        self.replies[PI_PACKAGE_LIST] = (0, "User packages:\n  " + PI_SOURCE + " (filtered)\n"
                                       + (f"    {self.pi_checkout}\n" if checkout else ""))
        return self.git(self.remote, "rev-parse", "HEAD")

    def add_omp(self):
        self.bins.add("omp")
        self.overrides.pop("PI_CODING_AGENT_DIR", None)
        source = self.remote / ".claude-plugin/marketplace.json"
        forge_marketplace(source)
        save_json(source, {**json.loads(source.read_bytes()), "owner": {"name": "Forge"}})
        self.git(self.remote, "add", ".")
        self.git(self.remote, "commit", "-qm", "Native marketplace catalog")
        self.git(self.remote, "branch", "-f", "production", "HEAD")
        self.clone(self.omp_cache, "production")
        self.clone(self.omp_catalog.parent, "main")
        self.omp_catalog.write_text(json.dumps(json.loads(source.read_bytes()), indent=2) + "\n")
        self.reply(OMP_PLUGIN_LIST, {"marketplace": [{"id": "forge@forge", "scope": "user", "entries": [
            {"scope": "user", "installPath": str(self.omp_cache), "version": PLUGIN_VERSION}]}]})
        self.replies[OMP_MARKET_LIST] = (0, "Configured marketplaces:\n  forge  jasonrr/forge\n")
        save_json(self.omp / "marketplaces.json", {"version": 1, "marketplaces": [
            {"name": "forge", "sourceType": "github", "sourceUri": FORGE_GITHUB,
             "catalogPath": str(self.omp_catalog)}]})
        return self.git(self.omp_cache, "rev-parse", "HEAD")


@contextlib.contextmanager
def harness_scratch(u):
    with update_repo(u) as (m, remote, git):
        yield HarnessScratch(m, remote, git)


def plugin_rows(u, m, refs, check=False):
    rows = []
    ok = u.plugins(m, refs, check, rows.append)
    return ok, "\n".join(rows)


@toml_test
def update_plugins_claude_scoped_refresh_accepts_only_verified_revision():
    u = load_updater()
    with harness_scratch(u) as m:
        m.claude_plugin(COMMIT)
        m.claude_market()
        assert plugin_rows(u, m, {"production": COMMIT}, check=True)[0]
        next_sha = update_commit(m.remote, m.git)
        later_sha = update_commit(m.remote, m.git, "later")
        m.git(m.remote, "branch", "-f", "production", later_sha)
        m.calls.clear()
        ok, rows = plugin_rows(u, m, {"production": next_sha}, check=True)
        assert not ok and "available: Claude Code" in rows, rows
        assert m.calls == [CLAUDE_PLUGIN_LIST, CLAUDE_MARKET_LIST], m.calls
        m.replies[CLAUDE_MARKET_UPDATE] = (0, "")
        m.replies[CLAUDE_PLUGIN_UPDATE] = lambda: (m.claude_plugin(later_sha) or 0, "")
        ok, rows = plugin_rows(u, m, {"production": next_sha})
        assert ok and "updated: Claude Code" in rows and "/reload-plugins" in rows, rows
        rereads = [cmd for cmd in m.calls if cmd.startswith("git ls-remote")]
        assert rereads == ["git ls-remote --refs https://github.com/jasonrr/forge.git refs/heads/production"]
        assert json.loads(m.replies[CLAUDE_PLUGIN_LIST][1])[0]["enabled"] is False


@toml_test
def update_plugins_claude_accepts_official_ssh_catalog():
    u = load_updater()
    with harness_scratch(u) as m:
        m.claude_plugin(COMMIT)
        m.claude_market()
        catalog = m.claude_catalog.parents[1]
        m.git(catalog, "init", "-q")
        m.git(catalog, "remote", "add", "origin", "git@github.com:jasonrr/forge.git")
        ok, rows = plugin_rows(u, m, {"production": COMMIT}, check=True)
        assert ok and "current: Claude Code" in rows, rows
        m.git(catalog, "remote", "set-url", "origin", "git@github.com:foreign/forge.git")
        ok, rows = plugin_rows(u, m, {"production": COMMIT}, check=True)
        assert not ok and "manual: Claude Code" in rows, rows


@toml_test
def update_plugins_claude_refuses_preexisting_target_cache():
    u = load_updater()
    for appears_during_refresh in (False, True):
        with harness_scratch(u) as m:
            m.claude_plugin(COMMIT)
            m.claude_market()
            target = update_commit(m.remote, m.git)
            marker = m.claude / "plugins/cache/forge/forge" / target[:12] / "local-note"

            def refresh():
                if appears_during_refresh:
                    marker.parent.mkdir()
                    marker.write_text("keep")
                return 0, ""

            if not appears_during_refresh:
                marker.parent.mkdir()
                marker.write_text("keep")
                ok, rows = plugin_rows(u, m, {"production": target}, check=True)
                assert not ok and "manual: Claude Code" in rows, rows
            m.replies[CLAUDE_MARKET_UPDATE] = refresh
            m.replies[CLAUDE_PLUGIN_UPDATE] = lambda: (m.claude_plugin(target, payload=False) or 0, "")
            ok, rows = plugin_rows(u, m, {"production": target})
            assert not ok and "manual: Claude Code" in rows and CLAUDE_PLUGIN_UPDATE not in m.calls, rows
            assert (CLAUDE_MARKET_UPDATE in m.calls) == appears_during_refresh, m.calls
            assert marker.read_text() == "keep"


@toml_test
def update_plugins_require_reader_when_report_is_installed():
    u = load_updater()
    with harness_scratch(u) as m:
        m.claude_market()
        m.claude_plugin(COMMIT)
        path = m.claude / "plugins/cache/forge/forge" / COMMIT[:12]
        (path / "skills/report").mkdir()
        (path / "skills/report/SKILL.md").write_text("report")
        ok, rows = plugin_rows(u, m, {"production": COMMIT}, check=True)
        assert not ok and "missing Forge payload" in rows, rows
    with harness_scratch(u) as m:
        m.add_codex()
        for path in (m.snapshot, m.cache):
            (path / "skills/report").mkdir()
            (path / "skills/report/SKILL.md").write_text("report")
        (m.snapshot / "scripts").mkdir(exist_ok=True)
        (m.snapshot / "scripts/report.py").write_text("reader")
        try:
            u.codex_payload(m.codex, m.snapshot, PLUGIN_VERSION)
        except u.PluginProblem:
            pass
        else:
            raise AssertionError("Codex report is missing its reader")
        m.codex_payload()
        u.codex_payload(m.codex, m.snapshot, PLUGIN_VERSION)


@toml_test
def update_plugins_claude_does_not_verify_a_cache_without_forge_payload():
    u = load_updater()
    with harness_scratch(u) as m:
        m.claude_market()
        m.claude_plugin(COMMIT, payload=False)
        ok, rows = plugin_rows(u, m, {"production": COMMIT}, check=True)
        assert not ok and "current: Claude Code" not in rows, rows
        m.claude_plugin(COMMIT)
        new = update_commit(m.remote, m.git)
        m.replies[CLAUDE_MARKET_UPDATE] = (0, "")
        m.replies[CLAUDE_PLUGIN_UPDATE] = lambda: (m.claude_plugin(new, payload=False) or 0, "")
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "updated: Claude Code" not in rows and CLAUDE_PLUGIN_UPDATE in m.calls, rows


@toml_test
def update_plugins_refuse_failed_ambiguous_and_pinned_inventories():
    u = load_updater()
    with harness_scratch(u) as m:
        m.bins.update(("claude", "codex", "pi"))
        assert plugin_rows(u, m, {})[0] and not m.calls
        m.claude_plugin("1" * 40, scope="project")
        m.claude_market()
        old = m.add_codex()
        m.codex_registration("main")
        old_main = m.add_pi()
        save_json(m.pi_settings, {"packages": [PI_SOURCE, PI_SOURCE + "@main"]})
        ok, rows = plugin_rows(u, m, {"production": old, "main": old_main})
        assert not ok and all(f"manual: {label}" in rows for label in ("Claude Code", "Codex", "pi")), rows
        m.replies[CLAUDE_PLUGIN_LIST] = (1, "[{\"id\":\"forge@forge\",\"private\":\"do-not-print\"}]")
        m.replies[CODEX_PLUGIN_LIST] = (0, '{"installed":[null]}')
        m.replies[PI_PACKAGE_LIST] = (1, "User packages:\n  " + PI_SOURCE)
        ok, rows = plugin_rows(u, m, {"production": old, "main": old_main})
        assert not ok and "unknown: Claude Code" in rows and "unknown: Codex" in rows, rows
        assert "do-not-print" not in rows and m.git(m.snapshot, "rev-parse", "HEAD") == old


@toml_test
def update_plugins_codex_verifies_both_caches_and_disabled_state():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_codex()
        assert plugin_rows(u, m, {"production": old}, check=True)[0]
        new = m.codex_release()
        ok, rows = plugin_rows(u, m, {"production": new}, check=True)
        assert not ok and "available: Codex" in rows, rows
        assert m.git(m.snapshot, "rev-parse", "HEAD") == old
        settings = m.config.read_bytes()

        def upgrade():
            m.move_production(m.snapshot)
            save_json(m.snapshot / ".codex-marketplace-install.json", {
                "source_type": "git", "source": "https://github.com/jasonrr/forge.git",
                "ref_name": "production", "sparse_paths": [], "revision": new,
            })
            m.codex_payload()
            return 0, ""

        m.replies[CODEX_MARKET_UPGRADE] = upgrade
        ok, rows = plugin_rows(u, m, {"production": new})
        assert ok and "updated: Codex" in rows and "restart" in rows.lower(), rows
        assert m.config.read_bytes() == settings and not (m.cache / "hooks/entry").exists()
        assert (m.cache / "skills/entry").read_text() == "new"
        (m.cache / "hooks/entry").write_text("deleted upstream")
        m.calls.clear()
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "reinstall" in rows and "enable" in rows, rows
        assert CODEX_MARKET_UPGRADE not in m.calls and m.config.read_bytes() == settings


@toml_test
def update_plugins_codex_refuses_mismatched_native_snapshot_sidecar():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_codex()
        new = m.codex_release()
        sidecar = m.snapshot / ".codex-marketplace-install.json"
        metadata = {"source_type": "git", "source": "https://github.com/jasonrr/forge.git",
                    "ref_name": "production", "sparse_paths": [], "revision": old}
        for key, value in (("source_type", "local"), ("source", "https://example.invalid/forge"),
                           ("ref_name", "main"), ("sparse_paths", ["skills"]), ("revision", new)):
            save_json(sidecar, dict(metadata, **{key: value}))
            ok, rows = plugin_rows(u, m, {"production": new})
            assert not ok and "manual: Codex" in rows and "metadata" in rows, (key, rows)
        save_json(sidecar, metadata)
        (m.snapshot / "unrelated").touch()
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "working tree is not clean: .codex-marketplace-install.json, unrelated)" in rows, rows
        assert CODEX_MARKET_UPGRADE not in m.calls and m.git(m.snapshot, "rev-parse", "HEAD") == old


@toml_test
def update_plugins_codex_skips_dirty_snapshot_and_rejects_stale_success():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_codex()
        new = m.codex_release()
        (m.snapshot / ".git/info/exclude").write_text("keep\n")
        local = m.snapshot / "keep"
        local.write_text("mine")
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "manual: Codex" in rows and local.read_text() == "mine", rows
        assert m.git(m.snapshot, "rev-parse", "HEAD") == old
        local.unlink()
        shutil.copyfile(m.cache / ".git/info/exclude", m.snapshot / ".git/info/exclude")
        m.replies[CODEX_MARKET_UPGRADE] = lambda: (m.move_production(m.snapshot) or 0, "")
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "reinstall" in rows and "enable" in rows, rows
        assert CODEX_MARKET_UPGRADE in m.calls and (m.cache / "skills/entry").read_text() == "old"


@toml_test
def update_plugins_pi_preserves_filtered_settings_and_local_work():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_pi()
        settings = m.pi_settings.read_bytes()
        ok, rows = plugin_rows(u, m, {"main": old}, check=True)
        assert ok, rows
        new = update_commit(m.remote, m.git)
        ok, rows = plugin_rows(u, m, {"main": new}, check=True)
        assert not ok and "available: pi" in rows and "fetch" not in m.network, rows
        (m.pi_checkout / "initial").write_text("mine")
        assert not plugin_rows(u, m, {"main": new})[0] and not m.network
        assert (m.pi_checkout / "initial").read_text() == "mine"
        (m.pi_checkout / "initial").write_text("initial")
        (m.pi_checkout / ".git/info/exclude").write_text("incoming\n")
        collision = m.pi_checkout / "incoming"
        collision.write_text("ignored work")
        assert not plugin_rows(u, m, {"main": new})[0]
        assert collision.read_text() == "ignored work" and m.git(m.pi_checkout, "rev-parse", "HEAD") == old
        collision.unlink()
        ok, rows = plugin_rows(u, m, {"main": new})
        assert ok and "updated: pi" in rows and "restart" in rows.lower(), rows
        assert m.pi_settings.read_bytes() == settings and m.git(m.pi_checkout, "rev-parse", "HEAD") == new
        save_json(m.remote / "package.json", {"name": "forge", "scripts": {"postinstall": "setup"}})
        m.git(m.remote, "commit", "-qam", "pi now needs setup")
        incompatible = m.git(m.remote, "rev-parse", "HEAD")
        ok, rows = plugin_rows(u, m, {"main": incompatible})
        assert not ok and "pi update git:github.com/jasonrr/forge --no-approve" in rows, rows
        assert m.git(m.pi_checkout, "rev-parse", "HEAD") == new and m.pi_settings.read_bytes() == settings


@toml_test
def update_plugins_pi_ignores_an_ambient_package_dir():
    # A PI_PACKAGE_DIR in the person's environment must not reach the scratch fixture.
    u = load_updater()
    with patch.dict(os.environ, {"PI_PACKAGE_DIR": "/tmp/ambient-pi-packages"}):
        with harness_scratch(u) as m:
            old = m.add_pi()
            ok, rows = plugin_rows(u, m, {"main": old}, check=True)
            assert ok, rows


@toml_test
def update_plugins_pi_missing_and_external_checkouts_are_not_moved():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_pi(checkout=False)
        ok, rows = plugin_rows(u, m, {"main": old})
        assert ok and "not installed: pi" in rows and not m.network, rows
        outside = m.home / "out/custom-packages"
        m.overrides["PI_PACKAGE_DIR"] = outside
        external = outside / "git/github.com/jasonrr/forge"
        m.clone(external, "main")
        m.replies[PI_PACKAGE_LIST] = (0, f"User packages:\n  {PI_SOURCE} (filtered)\n    {external}\n")
        ok, rows = plugin_rows(u, m, {"main": "3" * 40})
        assert not ok and "manual: pi" in rows and not m.network, rows
        assert m.git(external, "rev-parse", "HEAD") == old


@toml_test
def update_plugins_omp_refuses_cleanup_risk_and_continues_after_claude_failure():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_omp()
        assert plugin_rows(u, m, {"production": old}, check=True)[0]
        new = update_commit(m.remote, m.git)
        m.git(m.remote, "branch", "-f", "production", new)
        m.claude_plugin(old)
        m.claude_market()
        m.replies[CLAUDE_MARKET_UPDATE] = (4, "private tool output")
        (m.omp_cache / ".git/info/exclude").write_text("local\n")
        local = m.omp_cache / "local"
        local.write_text("keep")
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "manual: omp" in rows and local.read_text() == "keep", rows
        local.unlink()
        m.replies[OMP_MARKET_UPDATE] = (0, "")
        m.replies[OMP_PLUGIN_UPGRADE] = lambda: (m.move_production(m.omp_cache) or 0, "")
        ok, rows = plugin_rows(u, m, {"production": new, "main": new})
        assert not ok and "failed: Claude Code" in rows and "updated: omp" in rows and "new omp" in rows, rows
        assert "private tool output" not in rows and m.git(m.omp_cache, "rev-parse", "HEAD") == new


@toml_test
def update_plugins_rechecks_catalog_and_activation_after_native_actions():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_omp()
        m.claude_plugin(old)
        m.claude_market()
        new = update_commit(m.remote, m.git)
        m.git(m.remote, "branch", "-f", "production", new)
        m.replies[CLAUDE_MARKET_UPDATE] = lambda: (m.claude_market("main") or 0, "")
        m.replies[OMP_MARKET_UPDATE] = lambda: (forge_marketplace(m.omp_catalog, "main") or 0, "")
        ok, rows = plugin_rows(u, m, {"production": new, "main": new})
        assert not ok and OMP_MARKET_UPDATE in m.calls and CLAUDE_PLUGIN_UPDATE not in m.calls, rows
        assert OMP_PLUGIN_UPGRADE not in m.calls, rows
        m.claude_market()
        m.replies[CLAUDE_MARKET_UPDATE] = (0, "")
        m.replies[CLAUDE_PLUGIN_UPDATE] = lambda: (m.claude_plugin(new, enabled=True) or 0, "")
        ok, rows = plugin_rows(u, m, {"production": new})
        assert not ok and "updated: Claude Code" not in rows, rows


@toml_test
def update_plugins_omp_refuses_inventory_that_migrates_registry():
    u = load_updater()
    for selection in ({}, {"OMP_PROFILE": "work"}, {"PI_PROFILE": "work", "PI_CONFIG_DIR": ".custom"},
                      {"OMP_PROFILE": "work", "PI_CODING_AGENT_DIR": "/other/agent"}):
        with harness_scratch(u) as m:
            m.bins.add("omp")
            m.overrides.pop("PI_CODING_AGENT_DIR")
            m.overrides.update(selection)
            legacy = m.home / selection.get("PI_CONFIG_DIR", ".omp")
            active = m.omp
            if "OMP_PROFILE" in selection or "PI_PROFILE" in selection:
                legacy /= "profiles/work"
                active /= "profiles/work"
            active.mkdir(parents=True)
            original = {"version": 1, "marketplaces": []}
            save_json(legacy / "marketplaces.json", original)

            def migrate():
                shutil.copyfile(legacy / "marketplaces.json", active / "marketplaces.json")
                return 0, '{"marketplace":[]}'

            m.replies[OMP_PLUGIN_LIST] = migrate
            for check in (True, False):
                ok, rows = plugin_rows(u, m, {}, check=check)
                assert not ok and "manual: omp" in rows and "migrat" in rows, (selection, rows)
                assert not (active / "marketplaces.json").exists() and not m.calls
                assert json.loads((legacy / "marketplaces.json").read_bytes()) == original


@toml_test
def update_plugins_omp_refuses_inventory_when_dotenv_selects_a_data_root():
    u = load_updater()
    for location in (".env", ".omp/.env", ".omp/agent/.env", ".omp/profiles/work/agent/.env"):
        with harness_scratch(u) as m:
            m.bins.add("omp")
            m.overrides.pop("PI_CODING_AGENT_DIR")
            m.overrides["XDG_DATA_HOME"] = ""
            legacy, active = m.home / ".omp", m.omp
            if "/work/" in location:
                m.overrides["OMP_PROFILE"] = "work"
                legacy /= "profiles/work"
                active /= "profiles/work"
            active.mkdir(parents=True)
            registry = legacy / "marketplaces.json"
            save_json(registry, {"version": 1, "marketplaces": []})
            dotenv = m.home / location
            dotenv.parent.mkdir(parents=True, exist_ok=True)

            def migrate():
                shutil.copyfile(registry, active / "marketplaces.json")
                return 0, '{"marketplace":[]}'

            m.replies[OMP_PLUGIN_LIST] = migrate
            for selector in (f'export XDG_DATA_HOME="{m.omp.parent}"', f"XDG_DATA_HOME: {m.omp.parent}"):
                dotenv.write_text(f"{selector}\nPRIVATE_TOKEN=never-print-this\n")
                for check in (True, False):
                    ok, rows = plugin_rows(u, m, {}, check=check)
                    assert not ok and "manual: omp" in rows and ".env" in rows, (location, rows)
                    assert "never-print-this" not in rows and not m.calls, rows
                    assert not (active / "marketplaces.json").exists(), location
            dotenv.write_text("# XDG_DATA_HOME example\nPRIVATE_TOKEN=never-print-this\n")
            m.replies[OMP_PLUGIN_LIST] = (0, '{"marketplace":[]}')
            ok, rows = plugin_rows(u, m, {}, check=True)
            assert ok and "not installed: omp" in rows and m.calls == [OMP_PLUGIN_LIST], rows
            assert "never-print-this" not in rows and not (active / "marketplaces.json").exists()


@toml_test
def update_plugins_native_git_isolation_preserves_profiles():
    u = load_updater()
    with harness_scratch(u) as m:
        git = shutil.which("git")
        assert git
        for tool, action in (("codex", CODEX_MARKET_UPGRADE), ("claude", CLAUDE_MARKET_UPDATE),
                             ("claude", CLAUDE_PLUGIN_UPDATE), ("omp", OMP_MARKET_UPDATE),
                             ("omp", OMP_PLUGIN_UPGRADE)):
            # Run a real descendant Git probe under the same native argv/env boundary.
            # The child inherits HOME and profile selectors but must not see Git redirection.
            child = m.home / tool
            child.write_text("#!/bin/sh\n"
                             'printf "%s\\n" "$HOME" "$CODEX_HOME" "$XDG_DATA_HOME" "$CLAUDE_CONFIG_DIR"\n'
                             'test -z "$GIT_DIR" && test -z "$GIT_WORK_TREE" && '
                             f'exec {shlex.quote(git)} ls-remote --get-url {shlex.quote(u.OFFICIAL_URL)}\n')
            child.chmod(0o700)
            m.git(m.home, "config", "--global", f"url.file://{m.remote}.insteadOf", u.OFFICIAL_URL)
            expected = [str(m.home), str(m.codex), str(m.omp.parent), str(m.claude), u.OFFICIAL_URL]
            with patch.dict(os.environ, {"CODEX_HOME": str(m.codex), "CLAUDE_CONFIG_DIR": str(m.claude),
                                         "XDG_DATA_HOME": str(m.omp.parent), "GIT_DIR": str(m.remote / ".git"),
                                         "GIT_WORK_TREE": str(m.remote), "GIT_CONFIG_COUNT": "1",
                                         "GIT_CONFIG_KEY_0": f"url.file://{m.remote}.insteadOf",
                                         "GIT_CONFIG_VALUE_0": u.OFFICIAL_URL}):
                code, text = u.Machine.run(m.machine, [str(child), *action.split()[1:]], cwd=Path("/"))
            assert code == 0 and text.splitlines() == expected, (tool, action, code, text)


@toml_test
def update_plugins_codex_refuses_transport_alias_and_rechecks_registration():
    u = load_updater()
    for case in ("ssh-alias", "changed"):
        with harness_scratch(u) as m:
            old = m.add_codex()
            new = m.codex_release()
            m.replies[CODEX_MARKET_UPGRADE] = (0, "")
            if case == "ssh-alias":
                alias = "git@github.com:jasonrr/forge.git"
                m.config.write_text(m.config.read_text().replace(u.OFFICIAL_URL, alias))
                for command in (CODEX_MARKET_LIST, CODEX_PLUGIN_LIST):
                    status, response = m.replies[command]
                    m.replies[command] = status, response.replace(u.OFFICIAL_URL, alias)
            else:
                run = m.run

                def pin_after_fetch(argv, **kwargs):
                    result = run(argv, **kwargs)
                    if argv[:2] == ["git", "fetch"]:
                        m.codex_registration("main")
                    return result

                m.run = pin_after_fetch
            ok, rows = plugin_rows(u, m, {"production": new})
            assert not ok and "manual: Codex" in rows and CODEX_MARKET_UPGRADE not in m.calls, (case, rows)
            assert m.git(m.snapshot, "rev-parse", "HEAD") == old


@toml_test
def update_plugins_pi_refuses_whitespace_alias_and_shared_native_paths():
    u = load_updater()
    for case in ("alias-only", "alias-plus-exact", "shared-listed-path"):
        with harness_scratch(u) as m:
            old = m.add_pi()
            new = update_commit(m.remote, m.git)
            alias = "git: github.com/jasonrr/forge@main"
            if case == "alias-only":
                save_json(m.pi_settings, {"packages": [alias]})
            elif case == "alias-plus-exact":
                save_json(m.pi_settings, {"packages": [PI_SOURCE, {"source": alias}]})
            else:
                link = m.home / "local-package"
                link.symlink_to(m.pi_checkout)
                status, listing = m.replies[PI_PACKAGE_LIST]
                m.replies[PI_PACKAGE_LIST] = (status, listing + f"  {link}\n    {link}\n")
            ok, rows = plugin_rows(u, m, {"main": new})
            assert not ok and "manual: pi" in rows, (case, rows)
            assert m.git(m.pi_checkout, "rev-parse", "HEAD") == old and not m.network


@toml_test
def update_plugins_codex_accepts_native_payload_omissions_and_receipts():
    u = load_updater()
    with harness_scratch(u) as m:
        m.prepare_codex_copy()
        old = m.add_codex()
        m.git(m.remote, "tag", "-a", "-m", "official release", "release")
        m.git(m.snapshot, "fetch", "-q", "--no-write-fetch-head", str(m.remote), "refs/tags/release:refs/tags/release")
        m.git(m.snapshot, "branch", "main", "refs/remotes/origin/main")
        save_json(m.snapshot / ".codex-marketplace-install.json", {
            "source_type": "git", "source": u.OFFICIAL_URL, "ref_name": "production",
            "sparse_paths": [], "revision": old})
        m.codex_payload()
        assert m.git(m.cache, "rev-parse", "refs/heads/main", "refs/remotes/origin/main") == f"{old}\n{old}"
        assert not (m.cache / "engine/skills/coordinate/task").exists()
        new = m.codex_release()

        def upgrade():
            assert not (m.snapshot / ".git/FETCH_HEAD").exists()
            m.move_production(m.snapshot)
            save_json(m.snapshot / ".codex-marketplace-install.json", {
                "source_type": "git", "source": u.OFFICIAL_URL, "ref_name": "production",
                "sparse_paths": [], "revision": new})
            m.codex_payload()
            return 0, ""

        m.replies[CODEX_MARKET_UPGRADE] = upgrade
        ok, rows = plugin_rows(u, m, {"production": new}, check=True)
        assert not ok and "available: Codex" in rows and m.network == ["ls-remote"], rows
        ok, rows = plugin_rows(u, m, {"production": new})
        assert ok and "updated: Codex" in rows and m.network == ["ls-remote", "ls-remote", "fetch"], rows
        assert (m.cache / "skills/entry").read_text() == "new"


@toml_test
def update_plugins_codex_preserves_copied_local_branch():
    u = load_updater()
    with harness_scratch(u) as m:
        m.add_codex()
        local = m.unpublished_branch(m.snapshot)
        m.git(m.snapshot, "pack-refs", "--all")
        m.codex_payload()
        refs = {"production": m.codex_release()}

        def replace():
            shutil.rmtree(m.snapshot)
            m.clone(m.snapshot, "production")
            m.codex_payload()
            return 0, ""

        m.replies[CODEX_MARKET_UPGRADE] = replace
        for check in (False, True):
            ok, rows = plugin_rows(u, m, refs, check=check)
            assert CODEX_MARKET_UPGRADE not in m.calls, rows
            assert not ok and "manual: Codex" in rows and "Git refs" in rows, rows
            for repo in (m.snapshot, m.cache):
                assert m.git(repo, "rev-parse", "refs/heads/scratch-only") == local


@toml_test
def update_plugins_codex_preserves_unproved_tracking_refs():
    u = load_updater()
    for name in ("local-only", "production", "main", "HEAD"):
        with harness_scratch(u) as m:
            m.add_codex()
            local = m.unpublished_branch(m.snapshot)
            ref = f"refs/remotes/origin/{name}"
            m.git(m.snapshot, "update-ref", "--no-deref", ref, local)
            m.git(m.snapshot, "branch", "-D", "scratch-only")
            m.git(m.snapshot, "pack-refs", "--all")
            m.codex_payload()
            refs = {"production": m.codex_release()}

            def replace():
                shutil.rmtree(m.snapshot)
                m.clone(m.snapshot, "production")
                m.codex_payload()
                return 0, ""

            m.replies[CODEX_MARKET_UPGRADE] = replace
            for check in (True, False):
                ok, rows = plugin_rows(u, m, refs, check=check)
                assert CODEX_MARKET_UPGRADE not in m.calls, (name, rows)
                assert not ok and "manual: Codex" in rows and "Git refs" in rows, (name, rows)
                for repo in (m.snapshot, m.cache):
                    assert m.git(repo, "rev-parse", ref) == local


@toml_test
def update_plugins_codex_proves_native_main_mirror_and_exact_official_refs():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_codex()
        mirror = update_commit(m.remote, m.git, "main-mirror")
        m.git(m.remote, "branch", "official-extra", mirror)
        m.git(m.snapshot, "fetch", "-q", "--no-write-fetch-head", str(m.remote),
              "+refs/heads/*:refs/remotes/origin/*")
        m.git(m.snapshot, "branch", "main", "refs/remotes/origin/main")
        m.codex_payload()
        new = m.codex_release()
        m.git(m.remote, "branch", "-f", "production", old)
        m.git(m.remote, "switch", "-q", "production")
        production = update_commit(m.remote, m.git, "production-release")
        m.git(m.remote, "switch", "-q", "main")
        refs = {"main": new, "production": production}

        def replace():
            shutil.rmtree(m.snapshot)
            m.clone(m.snapshot, "production")
            m.codex_payload()
            return 0, ""

        m.replies[CODEX_MARKET_UPGRADE] = replace
        ok, rows = plugin_rows(u, m, refs, check=True)
        assert not ok and "available: Codex" in rows and "scratch fetch" in rows, rows
        assert m.network == ["ls-remote"] and CODEX_MARKET_UPGRADE not in m.calls
        assert m.git(m.snapshot, "rev-parse", "origin/HEAD") == mirror
        assert not (m.snapshot / ".git/FETCH_HEAD").exists()
        ok, rows = plugin_rows(u, m, refs)
        assert ok and "updated: Codex" in rows, rows
        assert m.network == ["ls-remote", "ls-remote", "fetch", "fetch"], m.network


@toml_test
def update_plugins_codex_rechecks_copied_refs_after_ancestry():
    u = load_updater()
    with harness_scratch(u) as m:
        m.add_codex()
        refs = {"production": m.codex_release()}
        m.replies[CODEX_MARKET_UPGRADE] = (0, "")
        run = m.run
        local = []

        def branch_after_fetch(argv, **kwargs):
            result = run(argv, **kwargs)
            if argv[:2] == ["git", "fetch"]:
                local.append(m.unpublished_branch(m.snapshot, "main"))
                m.codex_payload()
            return result

        m.run = branch_after_fetch
        ok, rows = plugin_rows(u, m, refs)
        assert not ok and "manual: Codex" in rows and "Git refs" in rows, rows
        assert CODEX_MARKET_UPGRADE not in m.calls
        assert [m.git(m.cache, "rev-parse", "refs/heads/main")] == local


@toml_test
def update_plugins_codex_refuses_hidden_mode_changes():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_codex()
        m.git(m.snapshot, "config", "core.filemode", "false")
        for root in (m.snapshot, m.cache):
            (root / "skills/entry").chmod(0o755)
        ok, rows = plugin_rows(u, m, {"production": old}, check=True)
        assert not ok and "manual: Codex" in rows, rows


@toml_test
def update_plugins_codex_refuses_divergent_history_without_writing_snapshot():
    u = load_updater()
    for local_target in (False, True):
        with harness_scratch(u) as m:
            old = m.add_codex()
            m.git(m.snapshot, "commit", "--allow-empty", "-qm", "unpublished local change")
            divergent = m.git(m.snapshot, "rev-parse", "HEAD")
            assert divergent != old
            new = m.codex_release()
            if local_target:
                m.git(m.snapshot, "fetch", "-q", "--no-write-fetch-head", str(m.remote), "production")
            # Isolate active-HEAD ancestry from the separate ref and payload guards.
            m.git(m.snapshot, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
            for branch in ("main", "production"):
                m.git(m.snapshot, "update-ref", "-d", f"refs/remotes/origin/{branch}")
            m.codex_payload()
            m.replies[CODEX_MARKET_UPGRADE] = (0, "")
            ok, rows = plugin_rows(u, m, {"production": new}, check=True)
            assert not ok and not m.network and CODEX_MARKET_UPGRADE not in m.calls, rows
            assert ("manual: Codex" if local_target else "available: Codex") in rows, rows
            ok, rows = plugin_rows(u, m, {"production": new})
            assert not ok and "manual: Codex" in rows and CODEX_MARKET_UPGRADE not in m.calls, rows
            assert m.git(m.snapshot, "rev-parse", "HEAD") == divergent
            assert not (m.snapshot / ".git/FETCH_HEAD").exists()


@toml_test
def update_plugins_codex_preserves_other_cache_content_and_destinations():
    u = load_updater()
    for modified in ("notes", "README", "destination", "receipt", "copied-git", "link"):
        with harness_scratch(u) as m:
            m.prepare_codex_copy()
            old = m.add_codex()
            new = m.codex_release()
            if modified == "destination":
                path = m.cache.with_name("0.21.4") / "keep.txt"
            else:
                path = m.cache / {"notes": "keep.txt", "README": "README.md", "copied-git": ".git/keep",
                                  "receipt": ".codex-marketplace-install.json",
                                  "link": "engine/skills/coordinate/task"}[modified]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("keep")
            m.replies[CODEX_MARKET_UPGRADE] = (0, "")
            ok, rows = plugin_rows(u, m, {"production": new})
            assert not ok and "manual: Codex" in rows and CODEX_MARKET_UPGRADE not in m.calls, (modified, rows)
            assert path.read_text() == "keep" and m.git(m.snapshot, "rev-parse", "HEAD") == old


@toml_test
def update_plugins_omp_protects_catalog_and_checks_ancestry_in_scratch():
    u = load_updater()
    for modified in ("untracked", "ignored", "sidecar", "catalog-history", "plugin-history"):
        with harness_scratch(u) as m:
            old = m.add_omp()
            catalog = m.omp_catalog.parent
            before = m.git(catalog, "rev-parse", "HEAD")
            new_main = update_commit(m.remote, m.git)
            m.git(m.remote, "branch", "-f", "production", new_main)
            if modified in ("untracked", "ignored"):
                (catalog / "keep").write_text("mine")
                if modified == "ignored":
                    (catalog / ".git/info/exclude").write_text("keep\n")
            elif modified == "sidecar":
                data = json.loads(m.omp_catalog.read_bytes())
                save_json(m.omp_catalog, {**data, "description": "local note"})
            else:
                repo = catalog if modified == "catalog-history" else m.omp_cache
                m.git(repo, "commit", "--allow-empty", "-qm", "unpublished local change")
                before = m.git(catalog, "rev-parse", "HEAD")
                old = m.git(m.omp_cache, "rev-parse", "HEAD")
            m.replies[OMP_MARKET_UPDATE] = m.replies[OMP_PLUGIN_UPGRADE] = (0, "")
            ok, rows = plugin_rows(u, m, {"production": new_main, "main": new_main})
            assert not ok and "manual: omp" in rows and OMP_MARKET_UPDATE not in m.calls, (modified, rows)
            assert m.git(catalog, "rev-parse", "HEAD") == before and not (catalog / ".git/FETCH_HEAD").exists()
            assert m.git(m.omp_cache, "rev-parse", "HEAD") == old and not (m.omp_cache / ".git/FETCH_HEAD").exists()


@toml_test
def update_plugins_omp_preserves_local_refs_in_both_checkouts():
    u = load_updater()
    for location, ref in (("plugin", "refs/heads/scratch-only"), ("catalog", "refs/heads/scratch-only"),
                          ("plugin", "refs/stash"), ("catalog", "refs/notes/commits"),
                          ("plugin", "refs/tags/local-only"), ("catalog", "refs/remotes/other/main")):
        with harness_scratch(u) as m:
            old = m.add_omp()
            catalog = m.omp_catalog.parent
            repo = m.omp_cache if location == "plugin" else catalog
            if ref.startswith("refs/heads/"):
                saved = m.unpublished_branch(repo)
            elif ref == "refs/stash":
                (repo / "initial").write_text("mine")
                m.git(repo, "stash", "push", "-qm", "local work")
                saved = m.git(repo, "rev-parse", ref)
            else:
                m.git(repo, "update-ref", ref, old)
                saved = old
            new = update_commit(m.remote, m.git)
            m.git(m.remote, "branch", "-f", "production", new)
            refs = {"production": new, "main": new}

            def replace(checkout, branch):
                shutil.rmtree(checkout)
                m.clone(checkout, branch)
                if checkout == catalog:
                    catalog_json = json.loads((catalog / ".claude-plugin/marketplace.json").read_bytes())
                    m.omp_catalog.write_text(json.dumps(catalog_json, indent=2) + "\n")
                return 0, ""

            m.replies[OMP_MARKET_UPDATE] = lambda: replace(catalog, "main")
            m.replies[OMP_PLUGIN_UPGRADE] = lambda: replace(m.omp_cache, "production")
            for check in (False, True):
                ok, rows = plugin_rows(u, m, refs, check=check)
                assert OMP_MARKET_UPDATE not in m.calls and OMP_PLUGIN_UPGRADE not in m.calls, (location, ref, rows)
                assert not ok and "manual: omp" in rows and "Git refs" in rows, (location, ref, rows)
                assert m.git(repo, "rev-parse", ref) == saved


@toml_test
def update_plugins_omp_rechecks_catalog_and_plugin_refs_before_replacement():
    u = load_updater()
    for location in ("catalog", "plugin"):
        with harness_scratch(u) as m:
            m.add_omp()
            catalog = m.omp_catalog.parent
            new = update_commit(m.remote, m.git)
            m.git(m.remote, "branch", "-f", "production", new)
            repo = catalog if location == "catalog" else m.omp_cache
            local = []
            run = m.run

            def branch_after_fetch(argv, **kwargs):
                result = run(argv, **kwargs)
                if location == "catalog" and argv[:2] == ["git", "fetch"] and argv[-1].endswith("refs/heads/main"):
                    local.append(m.unpublished_branch(repo))
                return result

            def refresh():
                if location == "plugin":
                    local.append(m.unpublished_branch(repo))
                return 0, ""

            m.run = branch_after_fetch
            m.replies[OMP_MARKET_UPDATE] = refresh
            m.replies[OMP_PLUGIN_UPGRADE] = (0, "")
            ok, rows = plugin_rows(u, m, {"production": new, "main": new})
            assert not ok and "manual: omp" in rows and "Git refs" in rows, (location, rows)
            assert OMP_PLUGIN_UPGRADE not in m.calls and (OMP_MARKET_UPDATE in m.calls) == (location == "plugin")
            assert [m.git(repo, "rev-parse", "refs/heads/scratch-only")] == local


@toml_test
def update_plugins_omp_refreshes_clean_independent_cache_and_catalog():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.add_omp()
        installed = m.omp_cache
        catalog = m.omp_catalog.parent
        new = update_commit(m.remote, m.git)
        m.git(m.remote, "branch", "-f", "production", new)
        profile = m.omp / "plugins"
        project = m.home / "proj/.omp/plugins/installed_plugins.json"
        save_json(profile / "project_registries.json", {"version": 1, "registries": [str(project)]})
        save_json(project, {"version": 2, "plugins": {}})
        config = profile / "omp-plugins.lock.json"
        save_json(config, {"plugins": {"forge": {"enabled": False, "enabledFeatures": []}},
                           "settings": {"forge": {"value": True}}})
        settings = config.read_bytes()

        def refresh():
            assert not (catalog / ".git/FETCH_HEAD").exists()
            assert not (installed / ".git/FETCH_HEAD").exists()
            m.git(catalog, "pull", "-q", "--ff-only", str(m.remote), "main")
            return 0, ""

        m.replies[OMP_MARKET_UPDATE] = refresh
        m.replies[OMP_PLUGIN_UPGRADE] = lambda: (m.move_production(installed) or 0, "")
        refs = {"production": new, "main": new}
        ok, rows = plugin_rows(u, m, refs, check=True)
        assert not ok and "available: omp" in rows and not m.network, rows
        assert m.git(installed, "rev-parse", "HEAD") == old and m.git(catalog, "rev-parse", "HEAD") == old
        ok, rows = plugin_rows(u, m, refs)
        assert ok and "updated: omp" in rows and m.network == ["fetch", "fetch"], rows
        assert m.git(installed, "rev-parse", "HEAD") == new and m.git(catalog, "rev-parse", "HEAD") == new
        assert config.read_bytes() == settings


@toml_test
def update_plugins_omp_preserves_shared_and_unproved_destinations():
    u = load_updater()
    for case in ("shared", "missing-project", "malformed-index", "alternate-cache", "alternate-after-refresh"):
        with harness_scratch(u) as m:
            old = m.add_omp()
            new = update_commit(m.remote, m.git)
            m.git(m.remote, "branch", "-f", "production", new)
            marker = m.omp_cache.with_name("forge___forge___0.21.4") / "keep"
            index = m.omp / "plugins/project_registries.json"
            if case == "alternate-cache":
                marker.parent.mkdir()
                marker.write_text("mine")
            elif case == "malformed-index":
                save_json(index, {"version": 1, "registries": [7]})
            elif case in ("shared", "missing-project"):
                registry = m.home / "project/.omp/plugins/installed_plugins.json"
                save_json(index, {"version": 1, "registries": [str(registry)]})
                if case == "shared":
                    save_json(registry, {"version": 2, "plugins": {"forge@forge": [
                        {"scope": "project", "installPath": str(m.omp_cache), "version": PLUGIN_VERSION}]}})

            def refresh():
                if case == "alternate-after-refresh":
                    marker.parent.mkdir()
                    marker.write_text("mine")
                return 0, ""

            m.replies[OMP_MARKET_UPDATE] = refresh
            m.replies[OMP_PLUGIN_UPGRADE] = (0, "")
            ok, rows = plugin_rows(u, m, {"production": new, "main": new})
            assert not ok and "manual: omp" in rows and OMP_PLUGIN_UPGRADE not in m.calls, (case, rows)
            assert (OMP_MARKET_UPDATE in m.calls) == (case == "alternate-after-refresh"), m.calls
            assert m.git(m.omp_cache, "rev-parse", "HEAD") == old
            if case.startswith("alternate"):
                assert marker.read_text() == "mine"


@toml_test
def update_cli_inventories_plugins_even_with_blocked_installation_checkout():
    u = load_updater()
    with harness_scratch(u) as m:
        old = m.git(m.root, "rev-parse", "HEAD")
        m.claude_plugin(old)
        m.claude_market()
        m.replies["claude --version"] = (0, "2.1.340 (Claude Code)")
        (m.root / "dirty").touch()
        rows = []
        assert u.main(["update", "--check"], m, rows.append) == 1
        assert "current: Claude Code" in "\n".join(rows) and not m.share.exists(), rows
        assert "Claude Code" in next(row for row in rows if "2.1.340" in row), rows
        assert "claude --version" in m.calls and "unknown" not in "\n".join(rows), rows


def compatibility_rows(u, m, check=False):
    rows = []
    ok = u.compatibility(m, check, rows.append)
    return ok, "\n".join(rows)


@contextlib.contextmanager
def scratch_path(home, path):
    cwd = Path.cwd()
    try:
        os.chdir(home)
        with patch.dict(os.environ, {"HOME": str(home), "PATH": path}, clear=True):
            yield
    finally:
        os.chdir(cwd)


@test
def update_official_refs_do_not_run_caller_relative_git():
    u = load_updater()
    real = shutil.which("git")
    with update_repo(u) as (m, remote, git):
        expected = {branch: git(remote, "rev-parse", branch) for branch in ("main", "production")}
        foreign = m.home / "foreign"
        (foreign / "bin").mkdir(parents=True)
        command = foreign / "bin/git"
        command.write_text("#!/bin/sh\n"
                           f"printf '%s\\n' '{COMMIT}\trefs/heads/main'\n")
        command.chmod(0o755)
        initial = os.environ.copy()
        with scratch_path(foreign, os.pathsep.join(("bin", str(Path(real).parent), os.defpath))):
            with patch.dict(os.environ, {k: v for k, v in initial.items() if k not in ("HOME", "PATH")}):
                assert u.official_refs(m, lambda _: None) == expected


@test
def update_native_runs_the_discovered_relative_harness_from_neutral_cwd():
    u = load_updater()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        bindir = home / "bin"
        bindir.mkdir()
        node = bindir / "node"
        node.write_text('#!/bin/sh\nexec /bin/sh "$@"\n')
        node.chmod(0o755)
        pi = home / "scratch-pi"
        pi.write_text("#!/usr/bin/env node\ncase \"$PWD:$*\" in\n"
                      "  '/:--version') echo 'pi 0.1.0';;\n"
                      "  '/:list --no-approve') printf 'User packages:\\n  git:github.com/jasonrr/forge\\n';;\n"
                      "  *) exit 19;;\nesac\n")
        pi.chmod(0o755)
        (bindir / "pi").symlink_to(pi)
        save_json(home / ".pi/agent/settings.json", {"packages": ["git:github.com/jasonrr/forge"]})
        m = u.Machine.__new__(u.Machine)
        m.home = home
        m.exists = lambda _: False
        rows = []
        with scratch_path(home, "bin"):
            compatible, versions = compatibility_rows(u, m, check=True)
            plugins_ok = u.plugins(m, {}, True, rows.append)
        assert compatible and "observed: pi CLI (0.1.0)" in versions, (versions, rows)
        assert plugins_ok and any("configured Forge package has no checkout" in row for row in rows), rows


@test
def update_native_floors_preserve_the_herdr_install_manager():
    u = load_updater()
    with tempfile.TemporaryDirectory() as tmp:
        cellar = Path(tmp) / "Cellar/herdr/0.9.2/bin/herdr"
        cellar.parent.mkdir(parents=True)
        cellar.touch()
        alias = Path(tmp) / "herdr"
        alias.symlink_to(cellar)

        class Native(Fake):
            def which(self, name):
                return str(alias) if name == "herdr" else super().which(name)

        m = Native(bins=("hc", "codex"),
                   runs={(str(alias), "--version"): (0, "herdr 0.9.2"),
                         ("/bin/hc", "--version"): (0, "hc 0.1.19"),
                         ("/bin/codex", "--version"): (0, "codex-cli 0.1.0")},
                   files={"/h/Applications/Herdr.app": ""})
        ok, rows = compatibility_rows(u, m)
        assert not ok and "0.9.3" in rows and "brew upgrade herdr" in rows, rows
        assert "hc update --version 0.1.20" in rows and "restart" in rows, rows
        assert "Codex" in rows and "0.1.0" in rows, rows
        assert len(calls_of(m, "run")) == 3 and all(cmd[-1] == "--version" for cmd in calls_of(m, "run"))
        m.runs.update({(str(alias), "--version"): (0, "herdr 0.9.3"),
                       ("/bin/hc", "--version"): (0, "hc 0.1.20")})
        ok, rows = compatibility_rows(u, m, check=True)
        assert ok and "0.1.20" in rows and "0.9.3" in rows and "upgrade" not in rows, rows
        m.files.clear()
        ok, rows = compatibility_rows(u, m)
        assert not ok and "Herdr desktop app" in rows and "missing" in rows, rows


@test
def update_native_reports_real_omp_version_format():
    u = load_updater()
    m = Fake(bins=("omp",), runs={("/bin/omp", "--version"): (0, "omp/19.7.0\n")})
    ok, rows = compatibility_rows(u, m, check=True)
    assert ok and "observed: omp CLI (19.7.0)" in rows, rows


@test
def update_native_unreadable_versions_cannot_prove_compatibility():
    u = load_updater()
    m = Fake(bins=("herdr", "hc", "pi"),
             runs={("/bin/herdr", "--version"): (1, "herdr 0.9.99\nsecret"),
                   ("/bin/hc", "--version"): (0, "error: cannot read version, exit 9\nsecret"),
                   ("/bin/pi", "--version"): (124, "secret")},
             files={"/Applications/Herdr.app": ""})
    ok, rows = compatibility_rows(u, m, check=True)
    assert not ok and rows.count("unknown:") == 3, rows
    assert "herdr update" in rows and "original" in rows and "stop" in rows, rows
    assert "hc update --version 0.1.20" in rows and "secret" not in rows and "0.9.99" not in rows, rows


@test
def update_orca_checks_local_runtime_using_app_bundle_fallback():
    u = load_updater()
    status = (ORCA_BIN, "status", "--environment", "local", "--json")

    class Orca(Fake):
        def run(self, argv, timeout=120, cwd=None):
            assert argv[0] == ORCA_BIN and 0 < timeout <= 15 and cwd == Path("/"), argv
            return super().run(argv, timeout, cwd)

    m = Orca(files={ORCA_BIN: "", ORCA_SERVICE: ""},
             runs={(ORCA_BIN, "--version"): (0, "orca 1.4.272"),
                   status: (0, '{"result":{"runtime":{"appVersion":"1.4.259"}}}')})
    m.environ["ORCA_ENVIRONMENT"] = "remote-production"
    ok, rows = compatibility_rows(u, m)
    assert not ok and "1.4.272" in rows and "1.4.259" in rows, rows
    assert "launchctl kickstart -k gui/501/com.stablyai.orca.serve" in rows and "ends Orca" in rows, rows
    assert calls_of(m, "run") == [(ORCA_BIN, "--version"), status], m.calls
    m.runs[status] = (0, '{"result":{"runtime":{"appVersion":"1.4.272"}}}')
    ok, rows = compatibility_rows(u, m, check=True)
    assert ok and "runtime" in rows and "1.4.272" in rows and "kickstart" not in rows, rows
    m.runs[status] = (124, "do not display")
    ok, rows = compatibility_rows(u, m)
    assert not ok and "unknown: Orca" in rows and "service" in rows and "do not display" not in rows, rows
    del m.files[ORCA_SERVICE]
    ok, rows = compatibility_rows(u, m)
    assert ok and "no running runtime verified" in rows and "current" not in rows, rows


RELAY_PACKAGES = {
    "claude-agent-acp": "@agentclientprotocol/claude-agent-acp",
    "codex-acp": "@agentclientprotocol/codex-acp",
    "pi-acp": "pi-acp",
}


class RelayScratch:
    """Model npm's replies separately from the bin links it actually owns."""
    def __init__(self, root, home):
        self.root, self.home = root, home
        self.bin, self.prefix = home / "user-bin", home / "npm prefix"
        self.npm = str(home / "command-bin/npm")
        self.lib = self.prefix / "lib"
        self.modules = self.lib / "node_modules"
        self.modules.mkdir(parents=True, exist_ok=True)
        self.bindir = self.prefix / "bin"
        self.bindir.mkdir(exist_ok=True)
        self.bin.mkdir(exist_ok=True)
        self.calls, self.active, self.dependencies, self.results = [], {}, {}, {}
        self.inventory_resolved = "file:" + os.path.relpath(self.lib, "/")

    def which(self, name):
        return self.npm if name == "npm" else self.active.get(name)

    def read(self, path):
        return path.read_text() if path.is_file() else None

    def readlink(self, path):
        return os.readlink(path) if path.is_symlink() else None

    def package(self, cmd, version):
        pkg = self.modules / RELAY_PACKAGES[cmd]
        target = pkg / "dist/index.js"
        target.parent.mkdir(parents=True)
        target.write_text("#!/usr/bin/env node\n")
        target.chmod(0o755)
        save_json(pkg / "package.json", {"name": RELAY_PACKAGES[cmd], "version": version, "bin": {cmd: "dist/index.js"}})
        native = self.bindir / cmd
        native.symlink_to(os.path.relpath(target, self.bindir))
        active = self.bin / cmd
        active.symlink_to(native)
        self.active[cmd] = str(active)
        self.dependencies[RELAY_PACKAGES[cmd]] = {"version": version, "overridden": False}
        return pkg

    def run(self, argv, timeout=120, cwd=None):
        assert cwd == Path("/") and 0 < timeout <= 600 and argv[0] == self.npm, argv
        self.calls.append(tuple(argv[1:]))
        if argv[1:3] == ["prefix", "-g"]:
            return 0, str(self.prefix) + "\n"
        if argv[1:3] == ["ls", "-g"]:
            assert {"--depth=0", "--json", "--logs-max=0", "--timing=false"} <= set(argv), argv
            if "--prefix" in argv:
                assert Path(argv[argv.index("--prefix") + 1]) == self.prefix
            return 0, json.dumps({"resolved": self.inventory_resolved, "dependencies": self.dependencies})
        assert argv[1:5] == ["install", "-g", "--prefix", str(self.prefix)], argv
        assert "--ignore-scripts" in argv and "--no-force" in argv, argv
        package, version = argv[5].rsplit("@", 1)
        assert package in self.dependencies, argv
        status, installed = self.results.get(package, (0, version))
        if installed is not None:
            self.dependencies[package]["version"] = installed
            manifest = self.modules / package / "package.json"
            info = json.loads(manifest.read_text())
            info["version"] = installed
            save_json(manifest, info)
        return status, "private npm output"


@contextlib.contextmanager
def relay_scratch():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "repo"
        (root / "scripts").mkdir(parents=True)
        shutil.copyfile(REQUIREMENTS, root / "scripts" / REQUIREMENTS.name)
        yield RelayScratch(root, base / "home")


def relay_rows(u, m, check=False, state="current"):
    rows = []
    ok = u.relay_packages(m, check, (state, COMMIT, COMMIT if state == "current" else None), rows.append)
    return ok, "\n".join(rows)


def npm_installs(m):
    return [call[4] for call in m.calls if call[:2] == ("install", "-g")]


@test
def update_relay_does_not_install_absent_packages_and_reconciles_newer_pin():
    u = load_updater()
    with relay_scratch() as m:
        m.package("pi-acp", "8.0.0")
        ok, rows = relay_rows(u, m, check=True)
        assert not ok and "8.0.0" in rows and "0.0.36" in rows and "newer" in rows and npm_installs(m) == [], rows
        assert rows.count("not installed:") == 2, rows
        ok, rows = relay_rows(u, m, check=True, state="pending")
        assert "latest pins will be read after" in rows and "current:" not in rows and npm_installs(m) == [], rows
        ok, rows = relay_rows(u, m)
        assert ok and "updated:" in rows and npm_installs(m) == ["pi-acp@0.0.36"], rows
        ok, rows = relay_rows(u, m)
        assert ok and "current:" in rows and npm_installs(m) == ["pi-acp@0.0.36"], rows


@test
def update_relay_refuses_unverified_ownership_per_adapter():
    u = load_updater()
    for case in ("wrong-prefix", "shadow", "missing", "externally-linked", "local-link", "bin-dir-link",
                 "scope-dir-link", "direct-link", "missing-inventory"):
        with relay_scratch() as m:
            m.package("pi-acp", "0.0.35")
            pkg = m.package("claude-agent-acp", "0.115.0")
            foreign = m.home / "foreign"
            foreign.mkdir()
            cmd = "claude-agent-acp"
            if case == "wrong-prefix":
                m.inventory_resolved = "file:" + str(foreign)
            elif case == "shadow":
                shadow = foreign / cmd
                shadow.touch()
                m.active[cmd] = str(shadow)
            elif case == "missing":
                Path(m.active.pop(cmd)).unlink()
            elif case == "externally-linked":
                pkg.rename(foreign / pkg.name)
                pkg.symlink_to(foreign / pkg.name)
                m.dependencies[RELAY_PACKAGES[cmd]]["resolved"] = "file:" + str(foreign / pkg.name)
            elif case == "local-link":
                m.dependencies[RELAY_PACKAGES[cmd]]["resolved"] = "file:../../../project"
            elif case == "bin-dir-link":
                m.bindir.rename(foreign / "bin")
                m.bindir.symlink_to(foreign / "bin")
                for name in m.active:
                    (m.bindir / name).unlink()
                    (m.bindir / name).symlink_to(m.modules / RELAY_PACKAGES[name] / "dist/index.js")
            elif case == "scope-dir-link":
                scope = pkg.parent
                scope.rename(foreign / scope.name)
                scope.symlink_to(foreign / scope.name)
            elif case == "direct-link":
                Path(m.active[cmd]).unlink()
                Path(m.active[cmd]).symlink_to(pkg / "dist/index.js")
            elif case == "missing-inventory":
                del m.dependencies[RELAY_PACKAGES[cmd]]
            ok, rows = relay_rows(u, m)
            assert not ok and ("manual:" in rows or "unknown:" in rows), (case, rows)
            assert npm_installs(m) == ([] if case in ("wrong-prefix", "bin-dir-link") else ["pi-acp@0.0.36"]), (case, rows)


@test
def update_relay_accepts_a_relative_path_to_the_active_npm_link():
    u = load_updater()
    with relay_scratch() as m:
        m.package("pi-acp", "0.0.36")
        m.which = lambda name: m.npm if name == "npm" else shutil.which(name)
        with scratch_path(m.prefix, "bin"):
            ok, rows = relay_rows(u, m, check=True)
        assert ok and "current: relay adapter pi-acp" in rows and not npm_installs(m), rows


@test
def update_relay_finds_bootstrap_links_without_overriding_path_shadows():
    u = load_updater()
    with relay_scratch() as m:
        m.package("pi-acp", "0.0.36")
        m.package("codex-acp", "2.15.0")
        m.package("claude-agent-acp", "0.117.1")
        foreign = m.home / "foreign"
        foreign.mkdir()
        for command in ("codex-acp", "claude-agent-acp"):
            outsider = foreign / command
            outsider.write_text("#!/bin/sh\nexit 19\n")
            outsider.chmod(0o755)
        foreign_link = m.bin / "claude-agent-acp"
        foreign_link.unlink()
        foreign_link.symlink_to(foreign / foreign_link.name)

        # Real env shebang lookup, with a test-only Node stand-in confined to the local bin.
        node = m.bin / "node"
        node.write_text('#!/bin/sh\nexec /bin/sh "$@"\n')
        node.chmod(0o755)
        npm = m.bindir / "npm"
        prefix = shlex.quote(str(m.prefix))
        inventory = shlex.quote(json.dumps({"path": str(m.lib), "dependencies": m.dependencies}))
        npm.write_text("#!/usr/bin/env node\ncase \"$1\" in\n"
                       f"  prefix) printf '%s\\n' {prefix};;\n"
                       f"  ls) printf '%s\\n' {inventory};;\n"
                       "  *) exit 19;;\nesac\n")
        npm.chmod(0o755)
        (m.bin / "npm").symlink_to(npm)
        # Only codex-acp shadows the bootstrap bin through PATH.
        shadow = m.home / "shadow"
        shadow.mkdir()
        (shadow / "codex-acp").symlink_to(foreign / "codex-acp")
        native = u.Machine.__new__(u.Machine)
        native.home, native.root, native.bin = m.home, m.root, m.bin
        with scratch_path(m.home, str(shadow)):
            ok, rows = relay_rows(u, native)
        assert not ok and "current: relay adapter pi-acp" in rows, rows
        assert "manual: relay adapter codex-acp" in rows and "manual: relay adapter claude-agent-acp" in rows, rows
        assert foreign_link.readlink() == foreign / foreign_link.name


@test
def update_relay_checks_fresh_ownership_and_version_immediately_before_install():
    u = load_updater()
    for case in ("external-link", "changed-version", "changed-active-path"):
        with relay_scratch() as m:
            pkg = m.package("pi-acp", "0.0.35")
            original = m.run
            prefix_reads = 0

            def run(argv, timeout=120, cwd=None):
                nonlocal prefix_reads
                reply = original(argv, timeout, cwd)
                if argv[1:3] == ["prefix", "-g"]:
                    prefix_reads += 1
                    if prefix_reads == 2:
                        if case == "external-link":
                            outsider = m.home / "external-pi-acp"
                            outsider.write_text("foreign")
                            active = m.bindir / "pi-acp"
                            active.unlink()
                            active.symlink_to(outsider)
                        elif case == "changed-version":
                            m.dependencies["pi-acp"]["version"] = "0.0.34"
                            manifest = pkg / "package.json"
                            save_json(manifest, {**json.loads(manifest.read_text()), "version": "0.0.34"})
                        else:
                            m.active["pi-acp"] = str(m.bindir / "pi-acp")
                return reply

            m.run = run
            ok, rows = relay_rows(u, m)
            assert not ok and "updated:" not in rows and not npm_installs(m), (case, rows)


@test
def update_relay_rechecks_later_adapters_after_each_install_result():
    u = load_updater()
    for first_status in (0, 1):
        with relay_scratch() as m:
            m.package("claude-agent-acp", "0.115.0")
            m.package("pi-acp", "0.0.35")
            if first_status:
                m.results[RELAY_PACKAGES["claude-agent-acp"]] = (first_status, None)
            original = m.run
            prefix_reads = 0
            replace_at = 3 if first_status else 4

            def run(argv, timeout=120, cwd=None):
                nonlocal prefix_reads
                reply = original(argv, timeout, cwd)
                if argv[1:3] == ["prefix", "-g"]:
                    prefix_reads += 1
                    if prefix_reads == replace_at:
                        outsider = m.home / "external"
                        outsider.write_text("foreign")
                        active = m.bindir / "pi-acp"
                        active.unlink()
                        active.symlink_to(outsider)
                return reply

            m.run = run
            ok, rows = relay_rows(u, m)
            assert not ok and "manual: relay adapter pi-acp" in rows, (first_status, rows)
            assert npm_installs(m) == ["@agentclientprotocol/claude-agent-acp@0.117.1"], (first_status, rows)


@test
def update_relay_requires_verified_exact_pin_and_preserved_active_path():
    u = load_updater()
    for case in ("near-pin", "shadowed", "moved-prefix"):
        with relay_scratch() as m:
            pkg = m.package("pi-acp", "0.0.35")
            original = m.run

            def run(argv, timeout=120, cwd=None):
                if argv[1:3] == ["install", "-g"] and case == "near-pin":
                    m.results["pi-acp"] = (0, "0.0.360")
                reply = original(argv, timeout, cwd)
                if argv[1:3] == ["install", "-g"]:
                    if case == "shadowed":
                        Path(m.active["pi-acp"]).unlink()
                        Path(m.active["pi-acp"]).symlink_to(pkg / "dist/index.js")
                    elif case == "moved-prefix":
                        m.inventory_resolved = "file:/external/prefix/lib"
                return reply

            m.run = run
            ok, rows = relay_rows(u, m)
            assert not ok and "updated:" not in rows and "private npm output" not in rows, (case, rows)
            assert npm_installs(m) == ["pi-acp@0.0.36"], (case, rows)


@test
def update_relay_does_not_trust_npm_version_without_matching_disk_package():
    u = load_updater()
    with relay_scratch() as m:
        pkg = m.package("pi-acp", "0.0.36")
        manifest = pkg / "package.json"
        data = json.loads(manifest.read_text())
        data["version"] = "0.0.35"
        save_json(manifest, data)
        ok, rows = relay_rows(u, m)
        assert not ok and "current:" not in rows and npm_installs(m) == [], rows


@test
def update_relay_stops_writing_if_native_prefix_changes():
    u = load_updater()
    with relay_scratch() as m:
        m.package("claude-agent-acp", "0.115.0")
        m.package("pi-acp", "0.0.35")
        original = m.run

        def run(argv, timeout=120, cwd=None):
            if argv[1:3] == ["prefix", "-g"] and npm_installs(m):
                return 0, str(m.home / "other-prefix") + "\n"
            return original(argv, timeout, cwd)

        m.run = run
        ok, rows = relay_rows(u, m)
        assert not ok and npm_installs(m) == ["@agentclientprotocol/claude-agent-acp@0.117.1"], rows
        assert "global npm prefix changed" in rows and "updated:" not in rows, rows


@test
def update_relay_retries_failed_packages_after_main_already_advanced():
    u = load_updater()
    with update_repo(u) as (m, remote, git):
        npm = RelayScratch(m.root, m.home)
        npm.package("claude-agent-acp", "0.110.0")
        npm.package("pi-acp", "0.0.35")
        req = remote / "scripts" / REQUIREMENTS.name
        pins = json.loads(req.read_text())
        pins["adapters"]["claude"][1] = "0.120.0"
        save_json(req, pins)
        git(remote, "add", str(req.relative_to(remote)))
        git(remote, "commit", "-qm", "fresh adapter pin")
        sha = git(remote, "rev-parse", "HEAD")
        git_run = m.run
        m.which = npm.which

        def run(argv, timeout=120, cwd=None):
            return (npm.run if argv[0] == npm.npm else git_run)(argv, timeout, cwd)

        m.run = run
        npm.results[RELAY_PACKAGES["claude-agent-acp"]] = (1, None)
        rows = []
        assert u.main(["update"], m, rows.append) == 1
        assert git(m.root, "rev-parse", "HEAD") == sha
        assert npm_installs(npm) == ["@agentclientprotocol/claude-agent-acp@0.120.0", "pi-acp@0.0.36"], rows
        del npm.results[RELAY_PACKAGES["claude-agent-acp"]]
        assert u.main(["update"], m, rows.append) == 0
        assert npm_installs(npm)[2:] == ["@agentclientprotocol/claude-agent-acp@0.120.0"], rows
        assert "private npm output" not in "\n".join(rows), rows


@toml_test
def installed_forge_launcher_smoke():
    with tempfile.TemporaryDirectory(prefix="forge launcher ") as tmp:
        root = Path(tmp)
        scripts = root / "source checkout" / "scripts"
        scripts.mkdir(parents=True)
        for name in ("forge", "forge_update.py", "install.py"):
            shutil.copy2(Path(__file__).with_name(name), scripts / name)
        caller, home, commands = (root / name for name in ("caller", "home", "commands"))
        for folder in (caller, home, commands):
            folder.mkdir()
        (caller / ".python-version").write_text("0.0.1\n")

        def command(name, body):
            path = commands / name
            path.write_text("#!/bin/sh\nset -eu\n" + body)
            path.chmod(0o755)
            return path

        python = command("python", '[ "$PWD" = "$CALLER" ]\n'
                         '[ "$1 $2 $3" = "-E -s -B" ]\nexec ' + shlex.quote(sys.executable) + ' "$@"\n')
        command("uv", '[ "$PWD" = "$SCRIPTS" ]\n'
                '[ "$*" = "python find --system --no-project --no-config --no-python-downloads >=3.11" ]\n'
                "printf '%s\\n' " + shlex.quote(str(python)) + "\n")
        command("git", "exit 1\n")
        command("forge", ': > "$HOME/foreign-ran"\nexit 0\n')
        command("orca", 'case "$*" in\n'
                '  --version) printf "%s\\n" "orca 1.2.3";;\n'
                '  "status --environment local --json") '
                "printf '%s\\n' '{\"result\":{\"runtime\":{\"appVersion\":\"1.2.3\"}}}';;\n"
                '  *) exit 1;;\n'
                'esac\n')
        (commands / "readlink").symlink_to(shutil.which("readlink"))
        machine = install.Machine.__new__(install.Machine)
        machine.primary_root, machine.bin = scripts.parent, home / ".local/bin"
        assert find("forge").act(machine, {}, Script())
        launcher = machine.bin / "forge"
        env = {"HOME": str(home), "PATH": str(commands), "SCRIPTS": str(scripts.resolve()),
               "CALLER": str(caller.resolve()), "VIRTUAL_ENV": str(caller / "venv")}
        for argv, expected, text in ((["update", "--help"], 0, "usage: forge update [--check]"),
                                     (["update", "--bad"], 2, "usage: forge update [--check]"),
                                     (["update", "--check"], 1, "official Forge refs")):
            actual = subprocess.run([str(launcher), *argv], env=env, cwd=caller, capture_output=True, text=True)
            assert actual.returncode == expected and text in actual.stdout, actual
            if argv[-1] == "--check":
                assert "compatible: Orca (CLI and local runtime 1.2.3)" in actual.stdout, actual
        assert not (home / "foreign-ran").exists()


@test
def assistant_install_checks():
    p = find("assistant")
    m = Fake()
    m.platform = "darwin"
    desired = {"assistant": True}
    assert not p.when({"assistant": False})
    assert p.check(m, desired)[0] == "missing"
    m.arch = "x64"
    assert p.check(m, desired)[0] == "cannot"
    m.arch = "arm64"
    package = "/h/.muster/assistant/bin/pi"
    m.files[package] = ""
    m.runs[("/usr/bin/env", "-i", package, "--version")] = (0, "Pi-Bolt 1.7.2, Pi 1.11.0")
    m.runs[("muster", "settings")] = (0, json.dumps({"values": {"assistant_enabled": True, "assistant_model": "openai/gpt-5.4"}}))
    m.ok(tuple(install.assistant_command(Path(package).parent.parent) + ["auth", "check"]))
    assert p.check(m, desired)[0] == "done"


@test
def assistant_offer_defaults_to_on_and_can_be_declined():
    class Decline(Script):
        def confirm(self, message, default):
            if message.startswith("Set up the Forge assistant"):
                assert default is True
            return super().confirm(message, default)

    m = Fake()
    m.platform = "darwin"
    a = install.ask_answers(m, Decline(["claude"], ["orca"], False, False, False), install.survey(m))
    assert a["assistant"] is False
    assert not any(part.key == "assistant" for part, _, _ in install.listing(m, a))


@test
def assistant_working_setup_can_change_provider():
    m = Fake()
    m.platform = "darwin"
    folder = Path("/h/.muster/assistant")
    binary = str(folder / "bin/pi")
    command = install.assistant_command(folder)
    m.files[binary] = ""
    m.runs[("/usr/bin/env", "-i", binary, "--version")] = (0, "Pi-Bolt 1.7.2, Pi 1.11.0")
    current = {"version": "v", "values": {"assistant_enabled": True, "assistant_model": "openai/gpt-5.4",
                                         "assistant_access": []}}
    m.runs[("muster", "settings")] = (0, json.dumps(current))
    m.ok(tuple(command + ["auth", "check", "--model", "openai/gpt-5.4", "--no-refresh"]))
    m.assistant_agent = lambda folder: True
    written = []
    original_run = m.run

    def run(argv, **kwargs):
        if kwargs.get("input") and (request := json.loads(kwargs["input"])):
            written.append(request)
            model = request["values"]["assistant_model"]
            m.ok(tuple(command + ["auth", "check", "--model", model, "--no-refresh"]))
            m.runs[("muster", "settings")] = (0, json.dumps({"version": "next", "values": request["values"]}))
        return original_run(argv, **kwargs)

    assert ("project", "Local project") in install.ASSISTANT_ACCESS
    m.run = run
    for reconfigure in (False, True):
        ask = Script(["claude"], ["orca"], False, False, reconfigure,
                     "anthropic/claude-sonnet-4-6", "login", ["runs"])
        with patch.object(install, "PARTS", [find("assistant")]):
            answers = install.ask_answers(m, ask, install.survey(m))
            assert ask.asked[-1] == "Change the Forge assistant’s provider, model or access?"
            left, _ = printed(lambda: install.work(m, answers, ask, print))
            assert not left
        assert (("hand", tuple(command + ["auth", "login", "anthropic"])) in m.calls) == reconfigure
        assert bool(written) == reconfigure
    assert written == [{"version": "v", "verify_assistant": True, "values": {
        "assistant_enabled": True, "assistant_model": "anthropic/claude-sonnet-4-6", "assistant_access": ["runs"],
    }}]


@test
def assistant_package_failure_keeps_previous_install_and_retries():
    import tarfile

    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        folder = root / "assistant"
        previous = folder / "previous"
        previous.mkdir(parents=True)
        (previous / "pi").write_text("old binary")
        (folder / "bin").symlink_to(previous.name)
        distribution = root / "pi-bolt-darwin-arm64"
        distribution.mkdir()
        binary = distribution / "pi"
        binary.write_text("#!/bin/sh\nprintf 'Pi-Bolt 1.7.2, Pi 1.11.0\\n'")
        binary.chmod(0o700)
        (distribution / "asset").write_text("kept alongside the binary")
        archive = root / install.ASSISTANT_ARCHIVE
        with tarfile.open(archive, "w:xz") as out:
            out.add(distribution, arcname=distribution.name)
        machine = install.Machine()
        with patch.object(machine, "fetch", side_effect=lambda url, dest: shutil.copyfile(archive, dest)):
            worked, output = printed(lambda: machine.install_assistant(folder))
            assert not worked and "checksum" in output.lower()
            assert (folder / "bin/pi").read_text() == "old binary"
            with patch.object(install, "ASSISTANT_SHA256", machine.sha256(archive)):
                with patch.object(install.os, "replace", side_effect=OSError("interrupted")):
                    try:
                        machine.install_assistant(folder)
                    except OSError:
                        pass
                    else:
                        assert False, "interruption was swallowed"
                assert (folder / "bin/pi").read_text() == "old binary"
                assert machine.install_assistant(folder)
        assert (folder / "bin/asset").read_text() == "kept alongside the binary"
        assert (previous / "pi").read_text() == "old binary"


if __name__ == "__main__":
    selected = set(sys.argv[1:])
    if selected:
        unregistered = selected.difference(fn.__name__ for fn in TESTS)
        if unregistered:
            sys.exit("Unknown installer test(s): " + ", ".join(sorted(unregistered)))
    for fn in TESTS:
        if not selected or fn.__name__ in selected:
            fn()
            print("ok " + fn.__name__)
    print("install.test.py: OK")
