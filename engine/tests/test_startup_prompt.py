"""Lossless startup briefs and the real Herdr argument-validation boundary."""

import json
import os
import shutil
import subprocess

import pytest

import muster.launcher as launcher


@pytest.mark.parametrize("text", [
    "first line\nsecond line\n",
    "tabs\tand\r\nWindows lines\r",
    "quotes: ' \" ` $() ; \\ and Unicode: → café",
    "".join(chr(i) for i in range(128)),
])
def test_startup_prompt_round_trips_without_literal_control_characters(text):
    prompt = launcher.startup_prompt(text)
    assert prompt.startswith("Execute the authorized task")
    assert not any(ord(c) < 32 or ord(c) == 127 for c in prompt)
    assert json.loads(prompt.split("Task brief (JSON): ", 1)[1]) == text


@pytest.mark.skipif(
    os.environ.get("HERDR_ARGUMENT_PROBE") != "1" or shutil.which("herdr") is None,
    reason="Opt-in real Herdr probe; no agent is launched or pane changed",
)
def test_real_herdr_accepts_the_two_phase_calls_and_still_rejects_a_raw_brief_as_an_agent_argument():
    """Why the brief is never a Claude argument: herdr refuses raw newlines there. The two calls the
    launch makes instead pass argument validation and stop at the (deliberately missing) target."""
    def code(*argv):
        result = subprocess.run(["herdr", *argv], capture_output=True, text=True, timeout=15)
        assert result.returncode == 1
        return json.loads(result.stdout or result.stderr)["error"]["code"]
    text = "Authorized task.\nPreserve quotes ' \" ` $() and tabs\t exactly.\n"
    start = ["agent", "start", "repro-encoding", "--kind", "claude", "--pane", "nonexistent-encoding-probe", "--"]
    assert code(*start, text) == "invalid_agent_argument"
    assert code(*start, "--model", "opus", "--permission-mode", "auto") == "agent_pane_not_found"
    assert code("agent", "prompt", "nonexistent-encoding-probe", launcher.startup_prompt(text),
                "--wait", "--until", "working", "--until", "blocked", "--timeout", "5000") == "agent_not_found"


def test_private_startup_files(tmp_path):
    first = launcher.startup_path(tmp_path, {"settings": str(tmp_path / "settings.json")})
    second = launcher.startup_path(tmp_path, {"settings": str(tmp_path / "settings-2.json")})
    assert first == tmp_path / "startup.md"
    assert second == tmp_path / "startup-2.md"
    text = launcher.startup_prompt("quotes ' $() café\n\x00")
    digest = launcher.publish_startup(first, text)
    assert launcher.publish_startup(first, text) == digest
    launcher.verify_startup(first, digest)
    assert first.read_text() == text
    assert first.stat().st_mode & 0o777 == 0o400
    assert str(first) in json.loads(launcher.startup_reference(first).split("file: ", 1)[1].split(". Read", 1)[0])
    with pytest.raises(launcher.LaunchFailure):
        launcher.publish_startup(first, "changed")
    with pytest.raises(launcher.LaunchFailure):
        launcher.startup_path(tmp_path, {"settings": str(tmp_path / "other.json")})
    first.unlink()
    first.symlink_to(second)
    with pytest.raises(launcher.LaunchFailure):
        launcher.verify_startup(first, digest)


def test_startup_path_refuses_other_parents_and_linked_settings(tmp_path):
    settings = tmp_path / "settings.json"
    settings.symlink_to(tmp_path / "missing")
    for path in (settings, tmp_path / "elsewhere" / "settings.json", tmp_path / "settings-x.json"):
        with pytest.raises(launcher.LaunchFailure):
            launcher.startup_path(tmp_path, {"settings": str(path)})


def test_startup_publication_preserves_sessions_and_cleans_up_on_failure(tmp_path, monkeypatch):
    paths = [launcher.startup_path(tmp_path, {"settings": str(tmp_path / name)})
             for name in ("settings.json", "settings-2.json")]
    for index, path in enumerate(paths):
        launcher.publish_startup(path, f"session {index}")
    assert [path.read_text() for path in paths] == ["session 0", "session 1"]
    def fail(*args, **kwargs):
        raise OSError("interrupted")
    monkeypatch.setattr(launcher.os, "link", fail)
    with pytest.raises(launcher.LaunchFailure):
        launcher.publish_startup(tmp_path / "startup-3.md", "task")
    assert not list(tmp_path.glob(".startup-*"))
    assert not (tmp_path / "startup-3.md").exists()


def test_startup_verification_rejects_changed_mode_links_and_content(tmp_path):
    path = tmp_path / "startup.md"
    digest = launcher.publish_startup(path, "task")
    alias = tmp_path / "alias"
    os.link(path, alias)
    with pytest.raises(launcher.LaunchFailure):
        launcher.verify_startup(path, digest)
    alias.unlink()
    path.chmod(0o600)
    with pytest.raises(launcher.LaunchFailure):
        launcher.verify_startup(path, digest)
    path.write_text("changed")
    path.chmod(0o400)
    with pytest.raises(launcher.LaunchFailure):
        launcher.verify_startup(path, digest)
