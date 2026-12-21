"""The live gate of docs/decisions/2026-12-17-terminal-chat.md: what was proven before the chat readers and controls were built."""
import getpass
import json
from pathlib import Path

DIR = Path(__file__).parent / "contract" / "chat"
KINDS = {"claude", "codex", "pi", "omp"}
TYPED = {"pi", "omp"}  # rows of a multiplexer: Claude and Codex take text and Stop with no typing  # rows of a multiplexer: Claude takes text and Stop by its inbox, as pi and omp do
STEPS = {"lines", "mid-turn", "interrupt"}


def test_gate_shape():
    gate = json.loads((DIR / "gate.json").read_text())
    assert {"session-id", "multiplexers", "notes"} <= set(gate)
    assert set(gate["session-id"]) == KINDS
    assert set(gate["multiplexers"]) == {"herdr-core", "herdr", "orca", "tmux"}
    values = list(gate["session-id"].values())
    for kinds in gate["multiplexers"].values():
        assert set(kinds) == TYPED
        for steps in kinds.values():
            assert set(steps) == STEPS
            values += steps.values()
    assert set(values) <= {"pass", "fail", "not-run"}
    assert isinstance(gate["notes"], str) and gate["notes"].strip()


def test_samples_are_clean_json_lines():
    banned = ["AGENTS.md instructions", "/Users/", "/home/", getpass.getuser()]
    for kind in sorted(KINDS):
        lines = (DIR / f"{kind}.jsonl").read_text().splitlines()
        assert len(lines) >= 6, kind
        for line in lines:
            assert isinstance(json.loads(line), dict), kind
            for text in banned:
                assert text not in line, (kind, text)


def test_children_gate():
    gate = json.loads((DIR / "gate.json").read_text())
    assert set(gate["children"]) == KINDS
    assert set(gate["children"].values()) <= {"pass", "fail", "not-run"}
    banned = ["AGENTS.md instructions", "/Users/", "/home/", getpass.getuser()]
    for kind in sorted(KINDS):
        if gate["children"][kind] != "pass":
            continue
        lines = (DIR / f"{kind}-child.jsonl").read_text().splitlines()
        assert len(lines) >= 3, kind
        for line in lines:
            assert isinstance(json.loads(line), dict), kind
            for text in banned:
                assert text not in line, (kind, text)
