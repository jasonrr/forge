"""Nothing writes or reads a card (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 3): the engine makes
the run id, and only the one-time carries read what an older muster left under <data dir>/cards/."""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import pytest

import muster
from muster import carries, events, inbox, runs

ROOT = Path(muster.__file__).parent  # engine/muster
GONE = ("kan" + "ban", "files_" + "backend")  # the deleted command and module, in pieces: hooks/glossary.test.sh retires both
FOLDER = re.compile(r"""/\s*["']cards["']|["']cards/""")  # the folder of the old cards in a path


@pytest.mark.parametrize("module", ["carries", "events", "decisions", "intake", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)


def sources():
    return {path.relative_to(ROOT).as_posix(): path.read_text() for path in sorted(ROOT.rglob("*.py"))}


def test_no_file_under_muster_names_the_board():
    assert [name for name, text in sources().items() if any(w in text.lower() for w in GONE)] == []
    assert not (ROOT / f"{GONE[1]}.py").exists() and not (ROOT / "cards.py").exists()


def test_only_the_carries_name_the_folder_of_the_old_cards():
    assert [name for name, text in sources().items() if FOLDER.search(text)] == ["carries.py"]


def test_the_engine_makes_the_run_id():
    assert re.fullmatch(r"t_[0-9a-f]{8}", runs.new_id())


def test_muster_card_is_only_another_name_of_muster_archive(capsys):
    for args in (["show", "t_00000000"], ["create", "x"], ["archive"], [], ["comment", "t_00000000", "x"]):
        assert inbox.card_cmd(argparse.Namespace(args=args)) == 1
        assert "muster archive" in capsys.readouterr().err


def test_the_card_posts_are_gone():
    assert [n for n in ("post", "drop", "end_reviews", "expect", "PURPOSES", "status") if hasattr(carries, n)] == []
    assert [n for n in ("copy_wait", "drop_card", "asked", "status") if hasattr(events, n)] == []
