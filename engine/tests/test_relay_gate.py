"""The live gate of docs/decisions/2026-12-14-acp-relay.md: no relay code is built on an order that failed."""
import json
from pathlib import Path

GATE = json.loads((Path(__file__).parent / "contract" / "relay" / "gate.json").read_text())


def test_claude_passed_every_order():
    assert {GATE["claude"][k] for k in ("chat-allows-first", "chat-denies", "home-answers-first", "hooks-fire")} == {"pass"}


def test_no_kind_failed_an_order_it_has():
    for kind in ("claude", "codex", "pi", "omp"):
        assert "fail" not in [GATE[kind][k] for k in ("chat-allows-first", "chat-denies", "home-answers-first")], kind


def test_every_relay_kind_home_offers_records_its_model_probe():
    for kind in ("claude", "codex", "pi", "omp"):
        assert GATE[kind].get("model") == "pass", kind
