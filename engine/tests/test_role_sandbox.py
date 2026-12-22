"""sandbox: a resolved contract becomes srt's settings, and a command runs inside them with a clean environment."""

import json
import shutil

import pytest

from muster import config, core, sandbox

REAL_RUN = core.run  # the real subprocess seam, kept before any test replaces it

CONTRACT = {"reads": ["/wt", "/clone/.git"], "writes": ["/wt"], "locked": ["/wt/.git"], "network": [],
            "hidden": ["/Users/me", "/data"]}


@pytest.fixture(autouse=True)
def installed(monkeypatch):
    monkeypatch.setitem(config.settings, "srt_bin", "srt")
    monkeypatch.setattr(shutil, "which", lambda name: {"srt": "/n/bin/srt", "node": "/n/bin/node"}.get(name))


def test_profile_hides_what_the_contract_hides_and_opens_only_its_reads():
    got = sandbox.profile(CONTRACT)
    assert got == {
        "network": {"allowedDomains": [], "deniedDomains": [], "allowLocalBinding": False,
                    "allowMachLookup": ["com.apple.SystemConfiguration.configd"]},
        "filesystem": {"denyRead": ["/Users/me", "/data"], "allowRead": ["/wt", "/clone/.git"],
                       "allowWrite": ["/wt"], "denyWrite": ["/wt/.git"]},
    }


def test_only_a_loopback_contract_may_bind_a_local_port():
    assert sandbox.profile({**CONTRACT, "loopback": True})["network"]["allowLocalBinding"] is True
    assert sandbox.profile(CONTRACT)["network"]["allowLocalBinding"] is False


def test_env_is_built_from_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ghp_secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("GH_CONFIG_DIR", "/bot")
    got = sandbox.env(tmp_path, "/wt")
    assert set(got) == {"PATH", "HOME", "XDG_CACHE_HOME", "npm_config_cache", "TMPDIR", "CLAUDE_CODE_TMPDIR", "LANG",
                        "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GH_TOKEN", "GITHUB_TOKEN", "UV_TLS_CA_STORE"}
    assert got["HOME"] == str(tmp_path / "cache" / "home") and (tmp_path / "cache" / "home").is_dir()
    assert got["TMPDIR"] == str(tmp_path / "cache" / "tmp") and (tmp_path / "cache" / "tmp").is_dir()
    # srt replaces TMPDIR with $CLAUDE_CODE_TMPDIR, else /tmp/claude, which nothing creates: name a folder that exists
    assert got["CLAUDE_CODE_TMPDIR"] == got["TMPDIR"]
    assert got["GH_TOKEN"] == "" and got["GITHUB_TOKEN"] == ""
    assert got["GIT_CONFIG_GLOBAL"] == "/dev/null" and got["GIT_CONFIG_NOSYSTEM"] == "1"
    # uv 0.14 checks certificates with the macOS trust service, which the wall does not reach: every download failed
    assert got["UV_TLS_CA_STORE"] == "bundled"
    assert "secret" not in json.dumps(got)


def test_the_worktrees_tools_are_the_ones_a_role_pane_has_first():
    assert sandbox.TOOLS == (".venv/bin", "node_modules/.bin")


def test_path_finds_the_worktrees_tools_then_the_runtime_then_the_system(tmp_path):
    assert sandbox.env(tmp_path, "/wt")["PATH"] == ("/wt/.venv/bin:/wt/node_modules/.bin:/n/bin:/opt/homebrew/bin:"
                                                    "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin")


def test_a_missing_runtime_is_a_command_error(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(core.CommandError, match="srt"):
        sandbox.run("true", "/wt", CONTRACT, tmp_path, "verify")


@pytest.mark.parametrize("name, shown", [("gone", "gone"), ("gone-ghp_ABCDEF0123", "gone-[redacted]")])
def test_a_missing_worktree_is_a_command_error(tmp_path, monkeypatch, name, shown):
    monkeypatch.setattr(core, "run", REAL_RUN)  # Python enters the start folder itself, before srt starts (issue 373)
    with pytest.raises(core.CommandError) as e:
        sandbox.run("true", tmp_path / name, CONTRACT, tmp_path, "verify")
    assert str(e.value) == (f"/n/bin/srt --settings {tmp_path / 'verify.srt.json'}: operating system error\n"
                            f"[Errno 2] No such file or directory: '{tmp_path / shown}'")


def test_a_hung_command_whose_group_cannot_be_stopped_still_says_it_hung(tmp_path, monkeypatch):
    """macOS refuses to signal a group that holds only the dead shell. The command did start, so the error must say
    that it hung. The child holds the output open for 3 s, and the limit is 1 s."""
    srt = tmp_path / "srt"  # a stand-in: it only runs the command after "--"
    srt.write_text('#!/bin/sh\nwhile [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n')
    srt.chmod(0o755)

    def refused(group, signal):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(shutil, "which", lambda name: str(srt))
    monkeypatch.setattr(core.os, "killpg", refused)
    monkeypatch.setattr(core, "run", REAL_RUN)
    with core.limited(1), pytest.raises(core.CommandError) as e:
        sandbox.run("echo '1 failed'; sleep 3 &", tmp_path, CONTRACT, tmp_path, "verify")
    assert str(e.value) == f"{srt} --settings {tmp_path / 'verify.srt.json'}: no answer in 1 s"
    assert sandbox.hung(e.value) == "no answer in 1 s"


def test_run_writes_the_profile_and_calls_srt_with_bash_c(tmp_path, monkeypatch):
    seen = {}

    def fake(argv, env=None, cwd=None):
        seen.update(argv=argv, env=env, cwd=cwd)
        return "out\n"
    monkeypatch.setattr(core, "run", fake)
    assert sandbox.run("pytest -q", "/w t", CONTRACT, tmp_path, "verify") == "out\n"
    profile = tmp_path / "verify.srt.json"
    assert json.loads(profile.read_text()) == sandbox.profile(CONTRACT)
    assert seen["argv"] == ["/n/bin/srt", "--settings", str(profile), "--", "bash", "-c", "cd '/w t' && pytest -q"]
    assert seen["env"] == sandbox.env(tmp_path, "/w t")
    # srt denies writes to .git/hooks under its own start folder: cron's is the home folder, which holds the run's
    # temp folder, so a check that makes a git repository there failed in the flush only
    assert seen["cwd"] == "/w t"


def failing(script):
    """sandbox.run replaced by the real core.run on a plain `sh -c`: the same capture and redaction, with no srt."""
    def run(command, cwd, contract, directory, name):
        assert name == "verify"
        return REAL_RUN(["sh", "-c", script])
    return run


def test_a_failed_check_leaves_its_whole_output_redacted_in_the_run_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "run", failing(
        "echo 'FAILED tests/test_x.py::test_y'; echo 'token ghp_ABCDEF0123'; echo '1 failed, 3 passed in 0.2s';"
        " echo 'a note' >&2; exit 1"))
    with pytest.raises(core.CommandError) as e:
        sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path)
    log = (tmp_path / "verify.log").read_text()
    assert log.startswith("sh -c ")
    assert "--- stdout ---\nFAILED tests/test_x.py::test_y\ntoken [redacted]\n1 failed, 3 passed in 0.2s\n" in log
    assert log.endswith("--- stderr ---\na note\n") and "ghp_" not in log
    assert e.value.stdout.endswith("1 failed, 3 passed in 0.2s\n")  # the same error object goes on


def test_a_check_runs_in_the_wall_under_the_name_verify(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(sandbox, "run", lambda *args: calls.append(args) or "ok\n")
    assert sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path) == "ok\n"
    assert calls == [("pytest -q", "/wt", CONTRACT, tmp_path, "verify")]


def test_a_passing_check_leaves_no_older_failure_behind(tmp_path, monkeypatch):
    (tmp_path / "verify.log").write_text("an old failure")
    monkeypatch.setattr(sandbox, "run", lambda *args: "ok\n")
    assert sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path) == "ok\n"
    assert not (tmp_path / "verify.log").exists()


@pytest.mark.parametrize("error", [
    core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s"),  # hung and printed nothing
    core.CommandError("srt: the sandbox runtime is not installed"),  # never started
])
def test_a_check_that_printed_nothing_leaves_no_log(tmp_path, monkeypatch, error):
    (tmp_path / "verify.log").write_text("an old failure")

    def fail(*args):
        raise error
    monkeypatch.setattr(sandbox, "run", fail)
    with pytest.raises(core.CommandError):
        sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path)
    assert not (tmp_path / "verify.log").exists()


def test_a_check_that_hangs_after_printing_leaves_what_it_printed(tmp_path, monkeypatch):
    def hung(command, cwd, contract, directory, name):
        return REAL_RUN(["sh", "-c", "echo 'FAILED x'; sleep 30"], timeout=1)
    monkeypatch.setattr(sandbox, "run", hung)
    with pytest.raises(core.CommandError, match="no answer in 1 s"):
        sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path)
    assert "--- stdout ---\nFAILED x\n" in (tmp_path / "verify.log").read_text()


@pytest.mark.parametrize("stdout, stderr, line", [
    ("..F.\nE   assert 1 == 2\nFAILED t.py::x\n1 failed, 3 passed in 0.2s\n", "", "1 failed, 3 passed in 0.2s"),
    ("1 failed, 3 passed\n", "Installed 3 packages in 5ms\n", "1 failed, 3 passed"),  # uv's note on stderr
    ("3 passed\n", "bash: nosuch: command not found\n", "bash: nosuch: command not found"),
    ("", "Traceback (most recent call last):\nValueError: bad\n", "ValueError: bad"),
    ("ℹ tests 4\nℹ fail 1\nℹ duration_ms 12\n", "", "ℹ fail 1"),  # node --test: the summary ends with a duration
    # `node --test && nosuchlinter .`: "fail 0" says nothing failed, the missing program does
    ("ℹ tests 4\nℹ pass 4\nℹ fail 0\nℹ duration_ms 12\n", "bash: nosuchlinter: command not found\n",
     "bash: nosuchlinter: command not found"),
    # a passing test file whose name holds "error", then a linter's finding on stderr
    ("tests/test_error_paths.py .... [100%]\n4 passed in 0.1s\n", "x.py: line too long\n", "x.py: line too long"),
    ("=== 1 failed, 2 errors in 1s ===\n", "", "=== 1 failed, 2 errors in 1s ==="),
    ("", "error[E0308]: mismatched types\n  --> src/main.rs:4:5\n", "error[E0308]: mismatched types"),
    # mocha: its failures on stdout, an npm note on stderr
    ("  3 passing (5ms)\n  1 failing\n\n  1) adds:\n     AssertionError [ERR_ASSERTION]: 1 == 2\n      at t.js:3:1\n",
     "npm warn config x\n", "AssertionError [ERR_ASSERTION]: 1 == 2"),
    # tsc: its finding on stdout, an npm note on stderr
    ("src/a.ts(1,7): error TS2322: Type 'string' is not assignable to type 'number'.\n", "npm warn config x\n",
     "src/a.ts(1,7): error TS2322: Type 'string' is not assignable to type 'number'."),
    ("done\n", "last words\n", "last words"),  # no line says why: stderr's last line
    ("only stdout\n", "", "only stdout"),
])
def test_the_failure_line_is_the_last_line_that_says_why(stdout, stderr, line):
    assert sandbox.failure_line(core.CommandError("srt --settings /r/verify.srt.json: exit 1", stdout, stderr)) == line


def test_an_error_with_no_output_has_no_failure_line():
    assert sandbox.failure_line(core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s")) is None
    assert sandbox.failure_line(OSError("no such file")) is None


def test_a_hung_check_still_says_it_hung_after_it_printed_something():
    error = core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s",
                              "collected 40 items\n....... [ 17%]\n", "")
    assert sandbox.hung(error) == "no answer in 300 s"
    assert sandbox.failure_line(error) == "no answer in 300 s; it printed: ....... [ 17%]"
    assert sandbox.output(error) == "no answer in 300 s\ncollected 40 items\n....... [ 17%]"
    assert sandbox.hung(core.CommandError("srt --settings /r/verify.srt.json: exit 1\nno answer in 3 s")) is None


def test_the_output_is_both_streams_or_the_errors_text():
    assert sandbox.output(core.CommandError("srt: exit 1\nnote", "1 failed\n", "note\n")) == "1 failed\nnote"
    assert sandbox.output(core.CommandError("srt: exit 1\nE assert 1 == 2")) == "srt: exit 1\nE assert 1 == 2"
    long = core.CommandError("\n".join(f"line {i}" for i in range(60)))
    assert sandbox.output(long).splitlines() == [f"line {i}" for i in range(20, 60)]


def test_the_output_keeps_a_tail_of_each_stream():
    """Issue 364 again: 45 warnings on stderr must not push the test failure on stdout out of the brief."""
    warnings = "".join(f"DeprecationWarning {i}\n" for i in range(45))
    lines = sandbox.output(core.CommandError("srt: exit 1", "FAILED t.py::x\n1 failed in 1s\n", warnings)).splitlines()
    assert lines == ["FAILED t.py::x", "1 failed in 1s"] + [f"DeprecationWarning {i}" for i in range(7, 45)]
    out, err = ("".join(f"{name} {i}\n" for i in range(45)) for name in ("out", "err"))
    lines = sandbox.output(core.CommandError("srt: exit 1", out, err)).splitlines()
    assert lines == [f"out {i}" for i in range(25, 45)] + [f"err {i}" for i in range(25, 45)]


def test_the_output_gives_each_stream_its_share_of_the_characters():
    """Issue 364 again: long lines on stdout must not push the failure, or stderr, out of the 4000 characters."""
    stdout = "".join("x" * 200 + "\n" for _ in range(30)) + "FAILED t.py::x\n1 failed in 0.1s\n"
    text = sandbox.output(core.CommandError("srt: exit 1", stdout, "Error: boom on stderr\n"))
    assert len(text) <= 4000 and text.endswith("FAILED t.py::x\n1 failed in 0.1s\nError: boom on stderr")
    stderr = "".join("y" * 200 + "\n" for _ in range(30)) + "Error: boom on stderr\n"
    text = sandbox.output(core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s", stdout, stderr))
    assert len(text) <= 4000 and text.startswith("no answer in 300 s\n")
    assert "\n1 failed in 0.1s\n" in text and text.endswith("\nError: boom on stderr")
    assert len(sandbox.output(core.CommandError("x" * 5000))) == 4000


def test_the_output_hides_a_secret_before_the_cut():
    """A cut that takes the start of a URL leaves a password that no later pass can see: hide it first."""
    text = "Error: connect postgres://admin:Zq9hunter2pw@db.internal/app\n" + "z" * 100 + "\n"
    for error in (core.CommandError("srt: exit 1", stdout=text), core.CommandError("srt: exit 1", stderr=text),
                  core.CommandError(text)):  # no output: the error's own text is cut
        for chars in range(100, 180):  # every place the cut can land in the first line
            assert "hunter2" not in sandbox.output(error, chars=chars)
