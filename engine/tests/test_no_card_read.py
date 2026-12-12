"""No code reads the run card of a Sandboxed run (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 2)."""
import importlib
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]


def source(module, name=None):
    """The source of muster.<module>, or of one function of it."""
    mod = importlib.import_module(f"muster.{module}")
    return inspect.getsource(getattr(mod, name) if name else mod)


def test_a_test_must_store_its_runs_state():
    from tests import stored

    assert callable(stored.put)
    assert "stateless" in (ROOT / "tests" / "conftest.py").read_text()
