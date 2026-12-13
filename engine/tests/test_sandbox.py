import os
import subprocess
import sys
from pathlib import Path

from muster import config


def test_the_sandbox_home_is_the_tests_own(tmp_path):
    """The launching shell's home never leaks in."""
    assert os.environ["MUSTER_HOME"] == str(tmp_path / "muster-home")
    assert config.home().is_relative_to(tmp_path) and config.data_dir().is_relative_to(tmp_path)


def test_suite_ignores_the_shells_home(tmp_path):
    """Run from a shell whose muster home is another one, the suite still holds."""
    env = {**os.environ, "MUSTER_HOME": str(tmp_path / "live")}
    node = "tests/test_sandbox.py::test_the_sandbox_home_is_the_tests_own"
    # Its own --basetemp: without one, the nested pytest deletes an old run's folder under the shared pytest-of-<user>
    # root at start-up, which took a minute.
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={tmp_path / 'inner'}",
                           node], env=env,
                          cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert not (tmp_path / "live").exists()
