"""The recorded launch gate keeps native, plain and role evidence separate."""
import copy
import getpass
import json
from pathlib import Path

import pytest

DIR = Path(__file__).parent / "contract" / "launch"


def validate(gate):
    assert set(gate) == {"orca", "herdr", "tmux"}
    for mux, kinds in gate.items():
        assert set(kinds) == ({"claude", "codex", "pi", "omp"} if mux == "tmux" else
                              {"codex", "pi", "omp"} if mux == "orca" else {"pi", "omp"})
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


def test_role_policy_matches_recorded_evidence(monkeypatch):
    from muster import config, roles

    gate = json.loads((DIR / "gate.json").read_text())
    for mux, kinds in gate.items():
        monkeypatch.setitem(config.settings, "multiplexer", mux)
        for kind, modes in kinds.items():
            assert (roles.multiplexer_refusal(kind) is None) == (modes["role"]["result"] == "pass"), (mux, kind)
    for kind in ("codex", "pi", "omp"):
        monkeypatch.setitem(config.settings, "multiplexer", "herdr-core")
        assert roles.multiplexer_refusal(kind) is None
        monkeypatch.setitem(config.settings, "multiplexer", "relay")
        assert roles.multiplexer_refusal(kind) is not None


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


def test_probe_secret_cleanup_removes_files_and_reports_errors(tmp_path, monkeypatch):
    from tests import test_orca_live

    secret_dir = tmp_path / "secrets"
    secret_dir.mkdir()
    (secret_dir / "auth.json").write_text("scratch")
    test_orca_live.remove_probe_secrets(secret_dir)
    assert not secret_dir.exists()
    secret_dir.mkdir()

    def refused(_path):
        raise PermissionError("cleanup refused")

    with monkeypatch.context() as patch:
        patch.setattr(test_orca_live.shutil, "rmtree", refused)
        with pytest.raises(PermissionError, match="cleanup refused"):
            test_orca_live.remove_probe_secrets(secret_dir)
