"""muster runs on its own: its code names no host it once ran in, and the switch between the two is gone."""

from pathlib import Path

import pytest

import muster
from muster import config, core


def test_no_module_names_hermes():
    root = Path(muster.__file__).parent
    found = [f"{path.relative_to(root)}:{n}" for path in sorted(root.rglob("*.py"))
             for n, line in enumerate(path.read_text().splitlines(), 1) if "hermes" in line.lower()]
    assert not found, found


@pytest.mark.parametrize("name", ["standalone", "load", "muster_name", "muster_cli", "hermes_bin"])
def test_config_has_no_name_of_the_old_mode(name):
    assert not hasattr(config, name)


@pytest.mark.parametrize("name", ["operating_profile", "hermes_cmd", "hermes_home", "board_db", "board_exists",
                                  "notify_target", "approvers", "approver_entries"])
def test_core_has_no_name_of_the_old_mode(name):
    assert not hasattr(core, name)
