"""No card is written to tell or ask a person (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 3,
part 2): a card is only the thing a run id comes from."""
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("module", ["cards", "events", "decisions", "intake", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)
