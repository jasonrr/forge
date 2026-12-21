"""Opt-in check against the real Herdr app's core (HC_LIVE=1): the shapes muster/multiplexers/herdr_core.py relies on.

Everything lives under ~/.cache/muster-hc-live: a scratch origin and clone, one fixed worktree, and a space named
after it in the open Herdr window (closed again). Claude runs with `--model haiku` in an untrusted checkout, so it
stops at the trust dialog (the direct-start cases leave it there: accepting writes a lasting trust entry in the
person's own Claude config). The start types nothing, and the cases show it (send fails the test). Core restart, cron and a closed window are human checks (the plan's Task 9).
"""

import hashlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from muster import core, multiplexers
from muster.multiplexers import herdr_core

LIVE = pytest.mark.skipif(
    os.environ.get("HC_LIVE") != "1" or not (shutil.which("hc") or Path.home().joinpath(".local/bin/hc").exists()),
    reason="Opt-in live Herdr core run; set HC_LIVE=1 with the Herdr window open",
)

ROOT = Path.home() / ".cache" / "muster-hc-live"
PATH = str(ROOT / "worktrees" / "muster-live-1")
NAME = "muster-live-1"
BRANCH = "muster-live/1"


def git(*argv, cwd):
    return subprocess.run(["git", *argv], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def sh(*argv):
    return subprocess.run(argv, check=False, capture_output=True, text=True)


def under(path):
    return bool(path) and (path == str(ROOT) or path.startswith(str(ROOT) + "/"))


@pytest.fixture
def clone():
    core.prepare_env()  # the sandbox fixture rewrote PATH; this puts ~/.local/bin back
    path = ROOT / "clone"
    if not path.exists():
        ROOT.mkdir(parents=True, exist_ok=True)
        git("init", "-q", "--bare", "origin.git", cwd=ROOT)
        git("clone", "-q", "origin.git", str(path), cwd=ROOT)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init", cwd=path)
        git("push", "-q", "origin", "HEAD:main", cwd=path)
        git("remote", "set-head", "origin", "main", cwd=path)
    return path


def clean(clone):
    if herdr_core.up():
        for s in json.loads(core.run(["herdr-app", "ls"]))["spaces"]:
            if under(s.get("folder")):
                sh("herdr-app", "do", "space.close", "--id", s["id"], "--confirmed", "true")
    for t in json.loads(core.run(["hc", "ls", "--all", "--json"]))["terminals"]:
        if under(t.get("cwd")):
            sh("hc", "kill", t["address"], "--json")
            sh("hc", "rm", t["address"], "--json")
    if Path(PATH).exists():
        sh("git", "-C", str(clone), "worktree", "remove", "--force", PATH)
        shutil.rmtree(PATH, ignore_errors=True)
    sh("git", "-C", str(clone), "worktree", "prune")
    sh("git", "-C", str(clone), "branch", "-D", BRANCH)


@pytest.fixture(autouse=True)
def leftovers(request):
    if os.environ.get("HC_LIVE") != "1" or not request.node.get_closest_marker("skipif"):  # an offline run and the offline test (no LIVE mark) touch no hc
        yield
        return
    clone = request.getfixturevalue("clone")
    clean(clone)
    yield
    clean(clone)


def screen_hash():
    return hashlib.sha256(core.run(["hc", "read", NAME]).encode()).hexdigest()


def placed(address):
    return any(s["folder"] == PATH and any(address == term["terminal"] for tab in s["tabs"] for term in tab["terminals"])
               for s in json.loads(core.run(["herdr-app", "ls"]))["spaces"])


def snapshot():
    t = herdr_core.get(NAME)
    return t["status_ms"], t["turn"], screen_hash()


@LIVE
def test_a_live_run_end_to_end(clone):
    made = herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    assert made == {"workspace": PATH, "path": PATH}
    pane = herdr_core.create(PATH, PATH, NAME)
    address = herdr_core.get(pane)["address"]
    if herdr_core.up():
        deadline = time.time() + 10  # the label moves the terminal into its space a moment later, not at once
        while not placed(address) and time.time() < deadline:
            time.sleep(0.5)
        assert placed(address)
    herdr_core.quiet(PATH)
    first = snapshot()
    time.sleep(2)
    assert snapshot() == first

    herdr_core.start_agent(NAME, "claude", NAME, ["claude", "--model", "haiku"], [], workspace=PATH, path=PATH)  # the shell above is made again with Claude
    assert herdr_core.agent(NAME)["agent_status"] == "blocked"  # the untrusted checkout's trust dialog
    with pytest.raises(multiplexers.NotReady):
        herdr_core.quiet(PATH)
    with pytest.raises(multiplexers.Blocked):
        herdr_core.prompt(NAME, "hello")

    core.run(["hc", "keys", NAME, "esc", "--json"])  # the dialog's "No, exit"
    deadline = time.time() + 10
    while time.time() < deadline and not herdr_core.own_shell(herdr_core.get(NAME)):  # no foreground key for a moment
        time.sleep(0.5)
    t = herdr_core.get(NAME)
    print("LIVE foreground after exit:", t.get("foreground"))
    print("LIVE status after exit:", t.get("status"))
    assert herdr_core.agent(NAME) is None

    core.run(herdr_core.remove_argv(PATH, PATH, True))
    assert herdr_core.get(NAME) is None
    assert not Path(PATH).exists()
    if herdr_core.up():
        assert not any(s.get("folder") == PATH for s in json.loads(core.run(["herdr-app", "ls"]))["spaces"])


@LIVE
def test_a_killed_name_can_be_reused(clone):
    herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    herdr_core.create(PATH, PATH, NAME)
    core.run(["hc", "kill", NAME, "--json"])
    herdr_core.create(PATH, PATH, NAME)
    assert herdr_core.get(NAME)["state"] == "live"


# The dump holds the person's whole environment: mode 0600 from the start, renamed when whole.
STAND_IN = ("import json,os,sys; p=sys.argv[1]; f=os.fdopen(os.open(p+'.tmp',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w'); "
            "json.dump(dict(os.environ),f); f.close(); os.rename(p+'.tmp',p)")
# Per terminal, not per start: hc's ids, and the typed interactive shell's tty and prompt-plugin (p10k) names.
PER_TERMINAL = {"_", "SHLVL", "OLDPWD", "HC_SCOPE", "OSC7577_TOKEN", "HC_TERMINAL_ID", "P9K_TTY", "_P9K_TTY", "_P9K_SSH_TTY"}
LIVE_PAIRS = ["GH_TOKEN=", "FORGE_LIVE=1", "ODD=a b"]


def payload():
    """60,000 bytes with every character a shell would read: quotes, backticks, $, backslashes and new lines."""
    unit = "a'b\"c`d$e\\f\ng h;i|j&k*l(m)n{o}p<q>r#s~t!u?"
    return (unit * (60000 // len(unit) + 1))[:60000]


def unique():
    return f"muster-live-{secrets.token_hex(3)}"


def saved(path, seconds=30):
    """The stand-in's dump, once it is whole."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            time.sleep(0.5)
    pytest.fail(f"nothing whole in {path} after {seconds} s")


def until(check, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        got = check()
        if got:
            return got
        time.sleep(0.25)
    return check()


def test_the_live_payload_holds_every_shell_character_and_is_60_kb():
    text = payload()
    assert len(text.encode()) == 60000 and all(c in text for c in "'\"`$\\\n;|&*(){}<>#~!?")


@LIVE
@pytest.mark.parametrize("mode", ["plain", "role"])
def test_claude_starts_directly_plain_and_as_a_role(clone, monkeypatch, mode):
    from muster import claude

    if sh("/bin/zsh", "-lic", "command -v claude").returncode != 0:
        pytest.skip("claude is not found by /bin/zsh -lic: the wrapper is zsh")
    herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    monkeypatch.setattr(herdr_core, "send", lambda *a, **k: pytest.fail("typed into a terminal"))
    name = unique()
    settings = ROOT / f"{name}-settings.json"
    settings.write_text("{}")
    argv = claude.command("haiku", [], settings, None if mode == "plain" else ["Read"], cwd=PATH)
    args = (name, "claude", name, argv, ["FORGE_LIVE=1"])
    try:
        herdr_core.start_agent(*args, clean=mode == "role", workspace=PATH, path=PATH)
        # Claude stays at its trust dialog (blocked): accepting would write a trust entry in the person's own config.
        t = herdr_core.get(name)
        assert t["foreground"]["argv"] == argv
        assert t["foreground"]["pid"] != t["pid"]
        assert sh("ps", "-o", "ppid=", "-p", str(t["foreground"]["pid"])).stdout.strip() == str(t["pid"])
        old = t["address"]
        os.kill(t["foreground"]["pid"], signal.SIGTERM)  # the pid is from this terminal's own hc get
        def shell():
            n = herdr_core.get(name)
            return n if herdr_core.own_shell(n) else None  # no foreground key for a moment while the agent exits
        t = until(shell)
        assert t and t["state"] == "live" and herdr_core.agent(name) is None
        print("LIVE status after agent exit:", t.get("status"), "foreground:", t.get("foreground"))
        print("LIVE children of the shell:", sh("pgrep", "-lP", str(t["pid"])).stdout or "none")
        herdr_core.start_agent(*args, clean=mode == "role", workspace=PATH, path=PATH)
        new = herdr_core.get(name)
        assert new["address"] != old and herdr_core.get(old) is None
        assert new["foreground"]["argv"] == argv
    finally:
        herdr_core.close_tab(name)
        settings.unlink(missing_ok=True)


@LIVE
def test_a_60_kb_argument_passes_byte_exact(clone, monkeypatch):
    herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    monkeypatch.setattr(herdr_core, "send", lambda *a, **k: pytest.fail("typed into a terminal"))
    name, out = unique(), ROOT / f"{unique()}.sha"
    code = "import hashlib,sys; open(sys.argv[1],'w').write(hashlib.sha256(sys.argv[2].encode()).hexdigest())"
    try:
        herdr_core.create(PATH, PATH, name, herdr_core.start_line([sys.executable, "-c", code, str(out), payload()], [], False))
        got = until(lambda: out.exists() and out.read_text(), 30)
        assert got == hashlib.sha256(payload().encode()).hexdigest()
    finally:
        herdr_core.close_tab(name)
        out.unlink(missing_ok=True)


@LIVE
@pytest.mark.parametrize("mode", ["plain", "role"])
def test_the_environment_equals_the_typed_lines_in_a_real_terminal(clone, monkeypatch, mode):
    from tests.test_herdr_core_start import typed_line

    herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    monkeypatch.setattr(herdr_core, "send", lambda *a, **k: pytest.fail("typed into a terminal"))
    clean_ = mode == "role"
    ctrl, new = unique(), unique()
    files = {ctrl: ROOT / f"{ctrl}.json", new: ROOT / f"{new}.json"}
    try:
        herdr_core.create(PATH, PATH, ctrl)
        core.run(["hc", "send", "--json", "--", ctrl,
                  typed_line([sys.executable, "-c", STAND_IN, str(files[ctrl])], LIVE_PAIRS, clean_)])
        herdr_core.create(PATH, PATH, new,
                          herdr_core.start_line([sys.executable, "-c", STAND_IN, str(files[new])], LIVE_PAIRS, clean_))
        before, after = saved(files[ctrl]), saved(files[new])
    finally:
        for path in files.values():  # the dumps hold secrets: gone first, whatever close_tab does
            for p in (path, Path(f"{path}.tmp")):
                p.unlink(missing_ok=True)
        for n in files:
            try:
                herdr_core.close_tab(n)
            except core.CommandError as error:  # the other one is still closed
                print("LIVE close_tab failed:", str(error)[:120])
    whole = "PATH" in before and "PATH" in after  # a bool, so a failure never prints an environment
    assert whole
    kept = {k for k in {*before, *after} if k not in PER_TERMINAL}
    differ = sorted(k for k in kept if before.get(k) != after.get(k))  # names only: the values hold the person's secrets
    assert not differ, f"environments differ in {differ}"


@LIVE
def test_a_finished_terminal_of_the_name_is_made_again_with_the_agent(clone, monkeypatch):
    herdr_core.create_worktree(clone, BRANCH, "main", PATH, "live")
    monkeypatch.setattr(herdr_core, "send", lambda *a, **k: pytest.fail("typed into a terminal"))
    name = unique()
    args = (name, "claude", name, ["claude", "--model", "haiku"], [])
    try:
        herdr_core.start_agent(*args, workspace=PATH, path=PATH)  # returns at the trust dialog, left as it is
        old = herdr_core.get(name)["address"]
        core.run(["hc", "kill", name, "--json"])  # leaves the terminal finished; it keeps its name
        assert until(lambda: herdr_core.get(name) is None)
        assert json.loads(core.run(["hc", "get", old, "--json"]))["state"] != "live"
        herdr_core.start_agent(*args, workspace=PATH, path=PATH)
        t = herdr_core.get(name)
        assert t["address"] != old and t["state"] == "live"
        assert sh("hc", "get", old, "--json").returncode != 0  # the finished one was removed
        assert multiplexers.runs(t["foreground"]["argv"], "claude")
    finally:
        herdr_core.close_tab(name)
