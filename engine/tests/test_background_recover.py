"""The UI's command can end while recovery keeps its own process and both locks."""
import argparse
import fcntl
import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest

from muster import adhoc, core, intake, launcher, runs, states


def args():
    return argparse.Namespace(card="t_background", resend=False, adopt=False, state=None, background=True)


@pytest.fixture
def ready(sandbox, monkeypatch):
    monkeypatch.setattr(intake, "start", lambda: core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True))
    monkeypatch.setattr(states, "name_of", lambda card: "launch-failed")
    monkeypatch.setattr(runs, "load", lambda card: {"role": "coder"})
    return sandbox


def wait_for(path):
    until = time.monotonic() + 5
    while not path.exists():
        assert time.monotonic() < until, f"child did not write {path}"
        time.sleep(0.01)


@contextmanager
def child_of(call, capsys):
    assert call() == 0
    pid = int(capsys.readouterr().out.split()[1])
    try:
        yield pid
    finally:
        try:
            ended, _ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            pass
        else:
            if not ended:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)


def test_background_keeps_locks_completes_and_detaches_stdio(ready, monkeypatch, capsys):
    began, release, done = [ready / name for name in ("began", "release", "done")]

    def recover(card, *a, **k):
        # Reentrant in the child, even after the parent has released its context.
        with launcher.launch_lock(runs.run_dir(card)):
            assert launcher.holds(runs.run_dir(card))
            assert os.getsid(0) == os.getpid()
            assert sys.stdin.read() == ""
            print("recovery output", flush=True)
            print("recovery error output", file=sys.stderr, flush=True)
            began.touch()
            wait_for(release)
            done.touch()
        return 0

    monkeypatch.setattr(adhoc, "recover", recover)
    with child_of(lambda: intake.recover(args()), capsys) as pid:
        wait_for(began)
        assert intake.recover(args()) == 1  # no queue on tick or run lock
        assert "running" in capsys.readouterr().err
        with open(core.lock_path("tick"), "a") as lock:
            with pytest.raises(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        release.touch()
        wait_for(done)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0
    log = core.log_path("recover").read_text()
    assert "recovery output" in log and "recovery error output" in log
    with launcher.launch_lock(runs.run_dir(args().card)):
        pass


def test_background_exception_reports_failure(ready, monkeypatch, capsys):
    reported = ready / "reported"

    def recover(*a, **k):
        raise RuntimeError("prepare broke")

    monkeypatch.setattr(adhoc, "recover", recover)
    monkeypatch.setattr(launcher, "report_failure", lambda card, step, e: reported.write_text(str(e)))
    with child_of(lambda: intake.recover(args()), capsys) as pid:
        wait_for(reported)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 1
    assert "prepare broke" in core.log_path("recover").read_text()
    assert reported.read_text() == "prepare broke"


@pytest.mark.parametrize("flag", ["resend", "adopt", "state"])
def test_background_refuses_other_recovery_modes(ready, flag, capsys):
    a = args()
    setattr(a, flag, "working" if flag == "state" else True)
    assert intake.recover(a) == 1
    assert "--background" in capsys.readouterr().err


def test_background_refuses_ineligible_missing_busy_and_fork_failure(ready, monkeypatch, capsys):
    monkeypatch.setattr(states, "name_of", lambda card: "working")
    assert intake.recover(args()) == 1
    assert "launch-failed" in capsys.readouterr().err
    monkeypatch.setattr(states, "name_of", lambda card: "launch-failed")
    with open(core.lock_path("tick"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert intake.recover(args()) == 1
        assert "busy" in capsys.readouterr().err
    monkeypatch.setattr(os, "fork", lambda: (_ for _ in ()).throw(OSError("no fork")))
    assert intake.recover(args()) == 1
    assert "no fork" in capsys.readouterr().err
    with launcher.launch_lock(runs.run_dir(args().card)):
        pass
    monkeypatch.setattr(runs, "load", lambda card: (_ for _ in ()).throw(FileNotFoundError("no record")))
    missing = args()
    missing.card = "t_missing"
    assert intake.recover(missing) == 1
    assert not runs.run_dir(missing.card).exists()
    assert "no record" in capsys.readouterr().err


def test_worker_survives_cli_process_exit(ready):
    script = r"""
import argparse
import sys
import time
from pathlib import Path
from muster import adhoc, config, core, intake, launcher, runs, states
root = Path(sys.argv[1])
config.data_dir = lambda: root / 'data'
intake.start = lambda: core.lock_path('tick').parent.mkdir(parents=True, exist_ok=True)
states.name_of = lambda card: 'launch-failed'
runs.load = lambda card: {'role': 'coder'}
def recover(card):
    with launcher.launch_lock(runs.run_dir(card)):
        (root / 'began').touch()
        end = time.monotonic() + 5
        while not (root / 'release').exists():
            assert time.monotonic() < end
            time.sleep(.01)
        (root / 'done').touch()
    return 0
adhoc.recover = recover
raise SystemExit(intake.recover(argparse.Namespace(card='t_exit', resend=False, adopt=False, state=None, background=True)))
"""
    try:
        # Waiting on captured output also proves the worker closes the UI's pipes.
        parent = subprocess.run([sys.executable, "-c", script, str(ready)], capture_output=True, text=True, timeout=3)
        assert parent.returncode == 0, parent.stderr
        assert "Home shows its outcome" in parent.stdout
        wait_for(ready / "began")
        assert not (ready / "done").exists()
    finally:
        (ready / "release").touch()
    wait_for(ready / "done")
