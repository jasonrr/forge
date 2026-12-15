"""Tests for install.py: plain asserts, standard library only. Run: python3 scripts/install.test.py"""
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ beside the script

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
        self.home, self.bin = Path("/h"), Path("/h/.local/bin")
        self.share, self.root, self.uid, self.arch = Path("/h/.local/share/forge"), Path("/repo"), 501, arch
        self.bins, self.runs, self.files, self.links = set(bins), dict(runs or {}), dict(files or {}), dict(links or {})
        self.calls, self.effects, self.broken, self.sums, self.environ, self.memo = [], {}, set(), {}, {}, {}

    def which(self, name):
        return "/bin/" + name if name in self.bins else None

    def _effect(self, argv):
        effect = match(self.effects, argv)
        return effect(self, argv) if effect else None

    def run(self, argv, timeout=120, cwd=None):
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
        return self.files.get(str(path))

    def write(self, path, text):
        self.files[str(path)] = text

    def exists(self, path):
        return str(path) in self.files or str(path) in self.links

    def readlink(self, path):
        return self.links.get(str(path))

    def link(self, src, dst):
        if str(dst) in self.files:
            return False
        self.links[str(dst)] = str(src)
        if Path(dst).parent == Path("/h/.local/bin"):
            self.bins.add(Path(dst).name)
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
    ask = Script([], ["claude"], ["herdr"], False, False)
    a, out = printed(lambda: install.ask_answers(Fake(), ask, found))
    assert "Pick at least one." in out, out
    assert ask.asked.count("Which agents will you use?") == 2, ask.asked
    assert "Which one starts new work?" not in ask.asked, ask.asked
    assert a["agents"] == ["claude"] and a["multiplexers"] == ["herdr"] and a["starts"] == "herdr", a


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
    ask = Script(["claude"], ["herdr"], False, False)
    with parts(done, tailnet):
        code, out = printed(lambda: install.main([], ask, Fake(bins=("claude", "herdr"))))
    assert code == 0, code
    assert "Forge is fully running." in out, out
    assert not [q for q in ask.asked if q.startswith("Do these")], ask.asked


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


def omp_machine(output):
    """A Fake with omp on the PATH whose auth export prints output."""
    return Fake(bins=("omp",), runs={("omp", "auth", "export"): (0, output)})


SECRET = json.dumps({"credentials": [{"provider": "anthropic", "key": "SECRET-TOKEN"}]})


@test
def omp_signin_check():
    assert find("omp-signin").check(omp_machine(SECRET), {}) == ("done", "omp, signed in")
    assert find("omp-signin").check(omp_machine('{"credentials": []}'), {})[0] == "missing"
    assert find("omp-signin").check(omp_machine("not json"), {})[0] == "missing"
    assert find("omp-signin").check(omp_machine(SECRET + "\nwarning: a notice on stderr"), {})[0] == "done"
    m = omp_machine(SECRET)
    for _ in range(3):
        find("omp-signin").check(m, {})
    assert calls_of(m, "run", "omp", "auth", "export") == [("omp", "auth", "export")], m.calls


@test
def omp_secret_never_printed():
    m = omp_machine(SECRET)
    m.bins.add("herdr")
    ask = Script(["omp"], ["herdr"], False, False, True)
    _, out = printed(lambda: install.main([], ask, m))
    assert "SECRET-TOKEN" not in out, out
    assert calls_of(m, "run", "omp", "auth", "export") == [("omp", "auth", "export")], m.calls


@test
def agent_labels_say_signed_in():
    m = omp_machine(SECRET)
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
def codex_plugin_available_is_missing():
    m = Fake(bins=("codex",), runs={("codex", "plugin", "list"): (0, "forge@forge   available\n")})
    assert find("codex-plugin").check(m, {}) == ("missing", "Forge plugin in Codex")
    find("codex-plugin").act(m, {}, Script())
    assert calls_of(m, "run", "codex", "plugin", "add") == [("codex", "plugin", "add", "forge@forge")], m.calls


@test
def listing_only_picked_agents():
    a = {"agents": ["claude"], "multiplexers": ["herdr"], "starts": "herdr", "home": False, "sandboxed": False}
    keys = [part.key for part, _, _ in install.listing(Fake(), a)]
    assert keys == ["node", "gh", "gh-signin", "claude", "claude-signin", "claude-plugin", "herdr"], keys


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


@test
def herdr_mods_check_wrong_link():
    links = {"/h/.config/herdr-app/mods/forge": "/elsewhere/forge",
             "/h/.config/herdr-app/mods/forge-show": "/repo/herdr/mods/forge-show"}
    assert find("herdr-mods").check(Fake(links=links), {})[0] == "missing"
    links["/h/.config/herdr-app/mods/forge"] = "/repo/herdr/mods/forge"
    assert find("herdr-mods").check(Fake(links=links), {}) == ("done", "Herdr mods: forge, forge-show")


@test
def listing_only_picked_multiplexers():
    a = {"agents": ["claude"], "multiplexers": ["herdr"], "starts": "herdr", "home": False, "sandboxed": False}
    keys = {part.key for part, _, _ in install.listing(Fake(), a)}
    assert not keys & {"orca", "orca-service", "herdr-core", "terminal-browser", "fzf", "herdr-mods"}, keys


if __name__ == "__main__":
    for fn in TESTS:
        fn()
        print("ok " + fn.__name__)
    print("install.test.py: OK")
