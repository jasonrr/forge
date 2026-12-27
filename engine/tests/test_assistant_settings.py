import io
import json

from muster import cli, configure


def call(monkeypatch, capsys, payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    status = cli.standalone(["settings"])
    return status, json.loads(capsys.readouterr().out)


def test_assistant_settings_roundtrip(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MUSTER_HOME", str(tmp_path))
    path = tmp_path / "config.toml"
    path.write_text('repos = ["o/a"]\napprover_login = "me"\napprover_id = 7\n')
    _, initial = call(monkeypatch, capsys, {})
    assert initial["values"]["assistant_enabled"] is False
    values = {"assistant_enabled": True, "assistant_model": "openai/gpt-5.4", "assistant_access": ["runs", "project", "tests"]}
    request = {"version": initial["version"], "values": values}
    before = path.read_text()
    for change in ({"assistant_enabled": "true"}, {"assistant_model": "gpt-5.4"}, {"assistant_model": ""},
                   {"assistant_access": ["shell"]}, {"assistant_access": ["runs", "runs"]},
                   {"assistant_access": [True]}):
        status, response = call(monkeypatch, capsys, {**request, "values": {**values, **change}})
        assert status == 1 and "assistant_" in response["error"]
        assert path.read_text() == before
    status, response = call(monkeypatch, capsys, request)
    assert status == 1 and "Forge setup" in response["error"]
    assert path.read_text() == before
    verified = []
    monkeypatch.setattr(configure, "verify_assistant", verified.append)
    status, saved = call(monkeypatch, capsys, request)
    assert status == 0 and verified == [values["assistant_model"]]
    assert {k: saved["values"][k] for k in values} == values
    _, reread = call(monkeypatch, capsys, {})
    assert {k: reread["values"][k] for k in values} == values
    status, updated = call(monkeypatch, capsys, {"version": saved["version"], "values": {"assistant_access": []}})
    assert status == 0 and verified == [values["assistant_model"]]
    status, _ = call(monkeypatch, capsys, {"version": updated["version"], "verify_assistant": True,
                                         "values": {"assistant_enabled": True}})
    assert status == 0 and verified == [values["assistant_model"]] * 2


def test_provider_check_refuses_model_fallback_and_scrubs_environment(tmp_path, monkeypatch):
    import subprocess

    import pytest

    monkeypatch.setenv("MUSTER_HOME", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "personal")
    monkeypatch.setattr(configure.sys, "platform", "darwin")
    overlay = tmp_path / "assistant"
    binary = overlay / "bin/pi"
    binary.parent.mkdir(parents=True)
    binary.touch(mode=0o700)
    agent = overlay / "agent"
    agent.mkdir(mode=0o700)
    commands = []

    def pi(argv, **kwargs):
        commands.append(argv)
        assert kwargs["env"]["HOME"] == kwargs["env"]["PI_CODING_AGENT_DIR"] == str(agent)
        assert "OPENAI_API_KEY" not in kwargs["env"]
        assert "--no-tools" in argv
        output = "provider  model\nfixture  mock  128K\n" if "--list-models" in argv else "FORGE_OK\n"
        return subprocess.CompletedProcess(argv, 0, output)

    monkeypatch.setattr(configure.subprocess, "run", pi)
    with pytest.raises(ValueError, match="assistant model"):
        configure.verify_assistant("fixture/missing")
    assert len(commands) == 1
    configure.verify_assistant("fixture/mock")
    assert commands[-1][-3:] == ["fixture/mock", "--print", "Reply with exactly FORGE_OK and no other text."]
