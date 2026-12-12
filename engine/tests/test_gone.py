"""What the pull request "one run record, part 1" deleted stays deleted (docs/decisions/2026-12-12-one-run-record-no-cards.md)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]


def test_duplicate_holds_are_gone():
    assert not (ROOT / "muster" / "hold.py").exists()
    assert has("events", "duplicate") == []
    assert has("intake", "records", "resolved", "archive") == ["records", "resolved", "archive"]
    assert not (ROOT / "prompts" / "duplicate-report.md").exists()
    assert not (ROOT / "prompts" / "duplicate-classifier.md").exists()
