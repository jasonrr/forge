"""Each Rex route opens by kind and mode, only with live evidence, as on tmux (test_tmux_gate.py)."""
import json
from pathlib import Path

import pytest

from muster import config, roles
from muster.multiplexers import rex

KINDS = ("claude", "codex", "pi", "omp")


def test_the_gate_is_exactly_the_recorded_evidence():
    gate = json.loads((Path(__file__).parent / "contract" / "launch" / "gate.json").read_text())["rex"]
    assert set(rex.PROVEN) == {
        (kind, mode) for kind in KINDS for mode in ("plain", "role") if gate[kind][mode]["result"] == "pass"}


@pytest.mark.parametrize("kind", KINDS)
def test_a_role_opens_only_for_a_proven_kind(monkeypatch, kind):
    monkeypatch.setitem(config.settings, "multiplexer", "rex")
    monkeypatch.setattr(rex, "PROVEN", frozenset({(kind, "plain")}))
    assert roles.multiplexer_refusal(kind) == "rex role delivery has not been proven"
    monkeypatch.setattr(rex, "PROVEN", frozenset({(kind, "role")}))
    assert roles.multiplexer_refusal(kind) is None


def test_no_rex_row_is_not_run():
    gate = json.loads((Path(__file__).parent / "contract" / "launch" / "gate.json").read_text())["rex"]
    assert {gate[kind][mode]["result"] for kind in KINDS for mode in ("plain", "role")} <= {"pass", "fail"}


def test_engine_agents_rules_match_the_gate():
    text = (Path(__file__).parents[1] / "AGENTS.md").read_text()
    section = text.split("## Rex ownership", 1)[1].split("\n## ", 1)[0]
    assert "PROVEN" in section
