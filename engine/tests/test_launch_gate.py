"""The recorded launch gate keeps native, plain and role evidence separate."""
import copy
import getpass
import json
from pathlib import Path

import pytest

DIR = Path(__file__).parent / "contract" / "launch"


def validate(gate):
    assert set(gate) == {"orca", "herdr"}
    for mux, kinds in gate.items():
        assert set(kinds) == ({"codex", "pi", "omp"} if mux == "orca" else {"pi", "omp"})
        for kind, modes in kinds.items():
            assert set(modes) == {"native", "plain", "role"}
            for mode, evidence in modes.items():
                assert set(evidence) == {"result", "version", "observation", "mode"}
                assert evidence["mode"] == mode
                assert evidence["result"] in {"pass", "fail", "not-run"}
                assert all(isinstance(evidence[key], str) and evidence[key].strip() for key in ("version", "observation"))
                if evidence["result"] == "pass":
                    assert evidence["version"] != "not recorded"
                    assert mode != "role" or "role argv" in evidence["observation"]
                for text in ("/Users/", "/home/", getpass.getuser()):
                    assert text not in json.dumps(evidence), (mux, kind, text)


def test_launch_evidence():
    validate(json.loads((DIR / "gate.json").read_text()))


@pytest.mark.parametrize("damage", ["missing", "malformed", "copied"])
def test_bad_evidence_is_rejected(damage):
    gate = json.loads((DIR / "gate.json").read_text())
    modes = gate["orca"]["codex"]
    if damage == "missing":
        del modes["role"]
    elif damage == "malformed":
        modes["role"]["result"] = "maybe"
    else:
        modes["role"] = copy.deepcopy(modes["native"])
    with pytest.raises(AssertionError):
        validate(gate)
