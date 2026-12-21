"""The Herdr app start (herdr_core.start_line) gives each agent the argv and environment the typed start line gave.
Real processes: /bin/zsh runs both, and a stand-in for each agent program saves what it got. No hc, no network.
One known difference: a typed line went through the person's zsh aliases and precmd hooks; the direct start does not."""
import json
import os
import shlex
import subprocess
import sys

import pytest

from muster import core, multiplexers
from muster.multiplexers import clean_env, herdr_core

pytestmark = pytest.mark.skipif(not os.path.exists("/bin/zsh"), reason="needs /bin/zsh (the Herdr app's shell)")
KINDS = ("claude", "codex", "pi", "omp")
HOOK = ["muster", "hook", "--card", "t_card"]
PAIRS = ["GH_TOKEN=", "MUSTER_HOOK=muster hook --card 't 1'", "ODD=a \"b\" `c` $d\nnext"]


def typed_line(argv, env, clean):
    """The line herdr_core.start_agent typed before stage 4 (ac9b7e33), kept as the record this test compares with."""
    line = " ".join(shlex.quote(a) for a in argv)
    if clean:
        return clean_env(env) + " " + line
    if env:
        return "env " + " ".join(shlex.quote(pair) for pair in env) + " " + line
    return line


@pytest.fixture
def world(tmp_path):
    bin_, home, out = tmp_path / "bin", tmp_path / "home", tmp_path / "seen.json"
    bin_.mkdir()
    home.mkdir()
    (home / ".zshrc").write_text("")  # no new-user dialog on Linux; both sides read the same rc files
    # a login shell's path_helper reorders PATH, so a real agent program could come first: put the stand-ins first
    (home / ".zprofile").write_text(f'export PATH={bin_}:"$PATH"\n')
    for name in (*KINDS, "srt"):
        p = bin_ / name
        p.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                     f"json.dump({{'argv': sys.argv[1:], 'env': dict(os.environ)}}, open({str(out)!r}, 'w'))\n")
        p.chmod(0o755)
    env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(home), "TERM": "xterm-256color", "LANG": "en_US.UTF-8",
           "FROM_THE_TERMINAL": "kept by a plain start, dropped by a clean one"}
    return tmp_path, env, out


def seen(argv, env, cwd, out):
    """What the stand-in saved. The exit code is not checked: the direct side ends in the wrapper's `exec "$0" -li`,
    an interactive zsh that reads EOF at once, and its exit code says nothing about the start."""
    out.unlink(missing_ok=True)
    done = subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                          check=False)
    if not out.exists():
        pytest.fail(f"the stand-in saved nothing; stderr: {done.stderr[-2000:]}")
    got = json.loads(out.read_text())
    # SHLVL: `zsh -lic <line>` execs the last command, the wrapper keeps zsh as the parent; a typed line had its shell too
    got["env"].pop("_", None)
    got["env"].pop("SHLVL", None)
    return got


def command(kind, mode, settings):
    """The kind's real command line; a role's wrapper part comes from its settings file, as write() saves it."""
    if mode == "role" and kind != "claude":
        saved = (["-c", 'sandbox_mode="read-only"'] if kind == "codex"
                 else ["srt", "--settings", str(settings.with_suffix(".srt.json")), "--", kind, "-e", "x.ts"])
        settings.write_text(json.dumps({"argv": saved}))
    return core.adapter(kind).command("haiku", HOOK, settings, None if mode == "plain" else ["Read"],
                                      cwd=str(settings.parent))


@pytest.mark.parametrize("mode", ["plain", "role"])
@pytest.mark.parametrize("kind", KINDS)
def test_the_direct_start_gives_what_the_typed_line_gave(world, kind, mode):
    tmp, env, out = world
    argv, clean = command(kind, mode, tmp / "settings.json"), mode == "role"
    before = seen(["/bin/zsh", "-lic", typed_line(argv, PAIRS, clean)], env, tmp, out)
    after = seen(herdr_core.start_line(argv, PAIRS, clean), env, tmp, out)
    assert after == before
    assert after["argv"] == argv[1:]
    assert ("FROM_THE_TERMINAL" in after["env"]) is not clean
    if clean:
        assert set(after["env"]) - {"PWD"} <= {*multiplexers.BASICS, "__CF_USER_TEXT_ENCODING", *(p.split("=", 1)[0] for p in PAIRS)}
        assert after["env"]["PATH"]  # expanded by the wrapper's login shell, not passed as the text $PATH
