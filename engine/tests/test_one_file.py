"""one file per run: the steps record lives in run.json under "pipeline_state", every write of run.json is a patch under
the launch lock, and runs.fold brings in a pipeline.json the old code wrote."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import muster.core as core
import muster.launcher as launcher
import muster.pipeline as pipeline
import muster.runs as runs
import muster.states as states
from tests.test_pipeline_loop import pipe  # noqa: F401 - fixture
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import CARD, RUN, board, clone  # noqa: F401 - fixtures

MUSTER = Path(__file__).resolve().parent.parent / "muster"
OLD = {**RUN, "pipeline": True, "launched": False}  # not launched: pipeline.advance leaves it alone


def test_a_launched_pipeline_run_keeps_its_steps_record_in_run_json(pipe):
    directory = runs.run_dir(pipe["card"])
    run = json.loads((directory / "run.json").read_text())
    assert run["pipeline"] is True
    assert run["pipeline_state"] == json.loads((directory / "pipeline.json").read_text())
    assert pipeline.load(pipe["card"]) == run["pipeline_state"] and pipeline.exists(pipe["card"])


def test_a_patch_keeps_a_key_another_writer_changed(board):
    core.save_json(runs.run_dir(CARD) / "run.json", RUN)
    stale = runs.load(CARD)
    with launcher.launch_lock(runs.run_dir(CARD)):
        runs.patch(CARD, verify="true")
        stale["closed"] = True
        runs.patch(CARD, closed=stale["closed"], drop=("pane",))
    got = runs.load(CARD)
    assert got["verify"] == "true" and got["closed"] is True and "pane" not in got


def test_writes_outside_the_lock_and_reserved_keys_are_refused(board):
    core.save_json(runs.run_dir(CARD) / "run.json", RUN)
    with pytest.raises(AssertionError, match=CARD):
        runs.patch(CARD, verify="true")
    with pytest.raises(AssertionError, match=CARD):
        pipeline.save(CARD, {"step": "coder"})
    with launcher.launch_lock(runs.run_dir(CARD)):
        for key in ("state", "problems", "pipeline_state"):
            with pytest.raises(ValueError):
                runs.patch(CARD, **{key: 1})
        with launcher.launch_lock(runs.run_dir(CARD)):  # re-entrant in one thread
            assert launcher.holds(runs.run_dir(CARD))
        assert launcher.holds(runs.run_dir(CARD))
    assert not launcher.holds(runs.run_dir(CARD))


def test_create_refuses_a_run_that_exists(board):
    with launcher.launch_lock(runs.run_dir(CARD)):
        runs.create(CARD, {**OLD, "pipeline_state": {"step": "coder"}})
        with pytest.raises(FileExistsError):
            runs.create(CARD, OLD)
    assert runs.load(CARD)["pipeline_state"] == {"step": "coder"}


def test_flush_folds_a_pipeline_json_the_old_code_wrote(board):
    directory = runs.run_dir(CARD)
    core.save_json(directory / "run.json", OLD)
    core.save_json(directory / "pipeline.json", {"step": "coder"})
    os.utime(directory / "run.json", (1, 1))
    runs.flush()
    got = runs.load(CARD)
    assert got["pipeline"] is True and got["pipeline_state"] == {"step": "coder"}
    assert (directory / "pipeline.json").is_file()
    core.save_json(directory / "pipeline.json", {"step": "review"})  # the old code ran again and moved the run
    later = (directory / "run.json").stat().st_mtime + 10
    os.utime(directory / "pipeline.json", (later, later))
    runs.flush()
    assert runs.load(CARD)["pipeline_state"] == {"step": "review"} and (directory / "pipeline.json").is_file()


def test_fold_leaves_a_torn_pipeline_json_and_an_orphan(board):
    directory = runs.run_dir(CARD)
    (directory).mkdir(parents=True)
    (directory / "pipeline.json").write_text("{torn")
    runs.fold(CARD)  # no run.json: an old orphan, left for states.check
    assert not (directory / "run.json").exists()
    core.save_json(directory / "run.json", OLD)
    runs.fold(CARD)
    assert "pipeline_state" not in runs.load(CARD) and (directory / "pipeline.json").read_text() == "{torn"


def test_fold_skips_same_content_and_missing_files(board, monkeypatch):
    directory = runs.run_dir(CARD)
    core.save_json(directory / "run.json", {**OLD, "pipeline_state": {"step": "coder"}})
    core.save_json(directory / "pipeline.json", {"step": "coder"})  # the copy is newer, with the same content
    later = (directory / "run.json").stat().st_mtime + 10
    os.utime(directory / "pipeline.json", (later, later))
    writes = []
    monkeypatch.setattr(core, "save_json", lambda *a: writes.append(a))
    runs.fold(CARD)
    assert writes == []
    gone = runs.run_dir("t_gone")  # no folder, no files: fold must not make one
    runs.fold("t_gone")
    assert not gone.exists()


def test_states_check_survives_a_non_dict_pipeline_state(board):
    directory = runs.run_dir(CARD)
    core.save_json(directory / "run.json", {**OLD, "pipeline_state": "{torn"})
    assert not pipeline.exists(CARD)
    states.check(CARD, {}, 10**10)


def test_launch_lock_waits_for_another_process(tmp_path):
    holder = subprocess.Popen(
        [sys.executable, "-c", "import fcntl, sys, time; f = open(sys.argv[1], 'w'); fcntl.flock(f, fcntl.LOCK_EX); "
         "print('held', flush=True); time.sleep(0.5)", str(tmp_path / "launch.lock")], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(launcher.LaunchFailure):
            with launcher.launch_lock(tmp_path):
                pass
        with launcher.launch_lock(tmp_path, wait=1):
            assert launcher.holds(tmp_path)
    finally:
        holder.wait()


def test_only_runs_py_writes_run_json():
    # track.py's write is a Full access run's own new record, made under runs/launch.lock.
    allowed = {"runs.py", "track.py"}
    found = [f"{path.name}:{n}" for path in sorted(MUSTER.glob("*.py")) if path.name not in allowed
             for n, line in enumerate(path.read_text().splitlines(), 1) if "save_json" in line and "run.json" in line]
    assert found == []
