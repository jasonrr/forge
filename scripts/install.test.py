"""Tests for install.py: plain asserts, standard library only. Run: python3 scripts/install.test.py"""
import contextlib
import importlib.util
import io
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


if __name__ == "__main__":
    for fn in TESTS:
        fn()
        print("ok " + fn.__name__)
    print("install.test.py: OK")
