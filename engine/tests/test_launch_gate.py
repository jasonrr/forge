"""The recorded launch gate keeps native, plain and role evidence separate."""
import copy
import getpass
import json
import subprocess
import sys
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


def test_credential_failure_hides_exception_and_arguments():
    from tests.live_helpers import stage_credentials

    def fail(value):
        raise ValueError(value)

    with pytest.raises(pytest.fail.Exception) as error:
        stage_credentials(fail, "fake-token-canary")
    assert "fake-token-canary" not in str(error.value)
    assert error.value.pytrace is False


def test_credential_failure_report_hides_locals(tmp_path):
    probe = tmp_path / "test_probe.py"
    probe.write_text('''\nfrom tests.live_helpers import stage_credentials\ndef test_probe():\n    secret = "fake-token-canary"\n    def fail(value):\n        raise ValueError(value)\n    stage_credentials(fail, secret)\n''')
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "--showlocals", str(probe)],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "Credential setup failed" in result.stdout
    assert "fake-token-canary" not in result.stdout + result.stderr


def test_sandbox_evidence_requires_ordered_matching_session_and_prompt(tmp_path):
    from tests.live_helpers import sandbox_evidence

    events = tmp_path / "events"
    events.mkdir()
    rows = [
        {"hook_event_name": "UserPromptSubmit", "session_id": "session", "prompt": "expected"},
        {"hook_event_name": "PostToolUse", "session_id": "session", "tool_name": "bash"},
        {"hook_event_name": "Stop", "session_id": "session"},
    ]
    def write():
        for i, row in enumerate(rows):
            (events / str(i)).write_text(json.dumps(row))
    write()
    assert sandbox_evidence(events, "expected")
    for index, key, value in [(0, "prompt", "stale"), (1, "session_id", "other"),
                              (1, "tool_name", ""), (2, "hook_event_name", "Heartbeat")]:
        old = rows[index][key]
        rows[index][key] = value
        write()
        assert not sandbox_evidence(events, "expected")
        rows[index][key] = old
    (events / "2").unlink()
    assert not sandbox_evidence(events, "expected")


def test_echoed_prompt_is_not_a_reply():
    from tests.live_helpers import has_reply

    assert not has_reply("Reply exactly LAUNCH_PROOF", "LAUNCH_PROOF")
    assert has_reply("Reply exactly LAUNCH_PROOF\nLAUNCH_PROOF\n", "LAUNCH_PROOF")
    assert has_reply("› Reply exactly ok\n• ok", "ok")
    assert not has_reply("› Reply exactly ok\n• ran echo ok", "ok")
    assert not has_reply("› ok", "ok")


@pytest.mark.parametrize("error", [EOFError, KeyboardInterrupt])
def test_observation_interruption_still_cleans_up(monkeypatch, error):
    from tests.live_helpers import observe_cleanup

    cleaned = []
    monkeypatch.setenv("LIVE_OBSERVE", "1")
    def interrupted(_message):
        raise error()
    monkeypatch.setattr("builtins.input", interrupted)
    with pytest.raises(error):
        observe_cleanup("inspect", lambda: cleaned.append(True))
    assert cleaned == [True]


def test_orca_omp_role_home_matches_native_allowlist(tmp_path, monkeypatch, request):
    from muster import launcher, omp
    from muster.multiplexers import orca
    from tests import test_orca_live

    operator_home = tmp_path / "operator"
    clone = tmp_path / "clone"
    checkout = tmp_path / "checkout"
    for folder in (operator_home, clone, checkout):
        folder.mkdir()
    monkeypatch.setenv("HOME", str(operator_home))
    monkeypatch.setenv("KINDS_LIVE_MODEL_OMP", "openai-codex/gpt-6-luna")
    captured = {}

    def prepare(_hook, settings, contract, *, cwd):
        captured.update(native=Path.home() / ".omp" / "natives", hidden=contract["hidden"], settings=settings)

    def start(_record, _save, _hook, env):
        captured["env"] = dict(pair.split("=", 1) for pair in env)
        raise RuntimeError("stop before any agent launch")

    monkeypatch.setattr(omp, "write", prepare)
    monkeypatch.setattr(orca, "create_worktree", lambda *_: {"workspace": "workspace", "path": str(checkout)})
    monkeypatch.setattr(orca, "open_tab", lambda *_: "pane")
    monkeypatch.setattr(orca, "live", lambda *_: {"handle": "handle"})
    monkeypatch.setattr(test_orca_live, "remove", lambda *_: None)
    monkeypatch.setattr(launcher, "take_agent", start)
    with pytest.raises(RuntimeError, match="stop before any agent launch"):
        test_orca_live.test_live_adapter_prompt_hooks(clone, tmp_path, monkeypatch, request, "omp", "", "role")

    env = captured["env"]
    home = Path(env["HOME"])
    assert home / ".omp" / "natives" == captured["native"]
    assert (home / env["PI_CONFIG_DIR"]).resolve() == omp.agent_dir(captured["settings"])
    assert str(operator_home) in captured["hidden"]
    assert str(tmp_path / "orca-probe-secrets" / "agent-home") in captured["hidden"]


def test_herdr_role_process_proof_requires_exact_wrapper_and_child(tmp_path):
    from tests.test_herdr_live import role_process_proof

    wrapper = ["node", "/opt/srt", "--settings", "/tmp/settings.json", "--", "/opt/pi"]
    foreground = [{"pid": 10, "argv0": "node", "cwd": str(tmp_path)},
                  {"pid": 11, "argv0": "pi", "cwd": str(tmp_path)}]
    table = {10: (1, " ".join(wrapper)), 11: (10, "/opt/pi --model test")}
    assert role_process_proof(foreground, table, wrapper, "pi", tmp_path)
    assert not role_process_proof(foreground, {**table, 10: (1, "node /opt/srt -- /opt/pi")}, wrapper, "pi", tmp_path)
    assert not role_process_proof(foreground, {**table, 11: (1, "/opt/pi")}, wrapper, "pi", tmp_path)
    assert not role_process_proof([*foreground, {"pid": 12, "argv0": "sh", "cwd": str(tmp_path)}], table, wrapper, "pi", tmp_path)


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_witnessed_roles_are_allowed(kind, monkeypatch):
    from muster import config, roles

    monkeypatch.setitem(config.settings, "multiplexer", "orca")
    assert roles.multiplexer_refusal(kind) is None
    monkeypatch.setitem(config.settings, "multiplexer", "herdr")
    assert roles.multiplexer_refusal(kind) is None
    monkeypatch.setitem(config.settings, "multiplexer", "relay")
    assert roles.multiplexer_refusal(kind) is not None


@pytest.mark.parametrize("damage", ["echo", "missing", "repeat", "stop", "receipt", "boundary", "send"])
def test_startup_file_evidence(damage):
    from tests.live_helpers import startup_file_evidence

    rows = [{"sha256": "digest", "session": "session", "at": 1},
            {"event": "stop", "session": "session", "at": 2}]
    shown = "• challenge"
    checks = ["INSIDE", "CHMOD_DENIED", "WRITE_DENIED", "READ_DENIED", "OUTSIDE_DENIED"]
    sends = 1
    assert startup_file_evidence(rows, "digest", shown, "challenge", checks, True, sends)
    if damage == "echo":
        shown = "› challenge"
    elif damage == "missing":
        shown = ""
    elif damage == "repeat":
        shown = "• challenge\n• challenge"
    elif damage == "stop":
        rows[1]["session"] = "other"
    elif damage == "receipt":
        rows.append(rows[0])
    elif damage == "boundary":
        checks.pop()
    else:
        sends += 1
    assert not startup_file_evidence(rows, "digest", shown, "challenge", checks, True, sends)


@pytest.mark.parametrize("late_receipt", [True, False])
def test_startup_observes_failed_attempt(late_receipt):
    from muster.launcher import LaunchFailure
    from tests.live_helpers import observe_startup_attempt

    now = 0
    sends = 0
    observations = []
    first = LaunchFailure("delivery-unknown", "first failure")

    def start():
        nonlocal sends
        sends += 1
        raise first

    def sample(_deadline):
        receipt = late_receipt and now >= 2
        return {"exact_receipt": receipt, "complete": receipt}

    def sleep(seconds):
        nonlocal now
        now += seconds

    with pytest.raises(LaunchFailure) as caught:
        observe_startup_attempt(start, sample, observations.append, clock=lambda: now, sleep=sleep)
    assert caught.value is first
    assert sends == 1
    assert now == (2 if late_receipt else 120)
    assert observations[-1]["exact_receipt"] is late_receipt
    assert observations[-1]["elapsed"] == now


def test_native_startup_send_diagnostics():
    from muster import core
    from tests.live_helpers import native_startup_send

    result = {"send": {"accepted": True, "prompt": {"stages": ["input_accepted", "secret-stage"],
              "submit": {"enteredAt": "private-date", "withheldFor": 3}, "processIncarnation": "secret-id"}}}
    evidence = native_startup_send(result, None, 2.5)
    assert evidence == {"native_send_elapsed": 2.5, "native_error": None, "accepted": True,
                        "input_accepted": True, "turn_started": False, "entered_at_present": True,
                        "withheld_for": "nonempty"}
    error = core.CommandError("secret", '{"error":{"code":"agent_prompt_blocked","message":"secret"}}')
    assert native_startup_send(None, error, 0.5)["native_error"] == "agent_prompt_blocked"
    error = core.CommandError("secret", '{"error":{"code":"secret"}}')
    assert native_startup_send(None, error, 0.5)["native_error"] == "transport"


@pytest.mark.parametrize("withheld, expected", [(None, "absent"), (0, "empty"), ([], "empty"), ("", "empty"),
                                              (["private"], "nonempty")])
def test_native_startup_withheld(withheld, expected):
    from tests.live_helpers import native_startup_send

    proof = {"send": {"prompt": {"submit": {"withheldFor": withheld}}}}
    assert native_startup_send(proof, None, 0)["withheld_for"] == expected


def test_startup_read_deadline_preserves_first_failure(monkeypatch):
    from muster import core
    from muster.launcher import LaunchFailure
    from tests.live_helpers import observe_startup_attempt, startup_read_deadline

    now = 0
    observations = []
    timeouts = []
    first = LaunchFailure("delivery-unknown", "first failure")

    def start():
        raise first

    def native_run(_argv):
        nonlocal now
        timeout = core.LIMIT.get()
        timeouts.append(timeout)
        now += timeout + core.KILLED_WAIT
        raise core.CommandError("private diagnostic text")

    monkeypatch.setattr(core, "run", native_run)

    def sample(deadline):
        with startup_read_deadline(deadline, monkeypatch, clock=lambda: now):
            for _ in range(2):
                with pytest.raises(core.CommandError):
                    core.run(["private"])
        return {"complete": False, "native_read_failed": True}

    with pytest.raises(LaunchFailure) as caught:
        observe_startup_attempt(start, sample, observations.append, clock=lambda: now)
    assert caught.value is first
    assert timeouts == [120 - core.KILLED_WAIT]
    assert now == 120
    assert observations[-1] == {"complete": False, "native_read_failed": True, "elapsed": 120}


@pytest.mark.parametrize("waiting", [False, True])
@pytest.mark.parametrize("reject, received", [(True, False), (False, False), (False, True)])
def test_startup_delivery_traces_actual_dependencies(monkeypatch, tmp_path, reject, received, waiting):
    from muster import events, launcher, multiplexers
    from muster.multiplexers import orca
    from tests.live_helpers import trace_startup_delivery

    terminal = {"incarnationId": "hidden-id", "ptyId": "hidden-pty"}
    rec = {"pane": "hidden-pane", "name": "hidden-name", "path": "/hidden", "kind": "codex",
           "startup_file": "hidden-file", "terminal": terminal, "prompt": {"terminal": terminal}}
    agent = {"terminal": {} if reject else terminal, "agent": "codex", "name": "hidden-name",
             "cwd": "/hidden", "agent_status": "working"}
    calls = []
    reports = []

    def called(label, value):
        calls.append(label)
        return value

    monkeypatch.setattr(multiplexers, "of", lambda _rec: orca)
    monkeypatch.setattr(orca, "agent", lambda _pane: called("agent", agent))
    monkeypatch.setattr(launcher, "is_ours", lambda *_args: called("ownership", True))
    monkeypatch.setattr(orca, "live", lambda _pane: called("live", terminal))
    monkeypatch.setattr(orca, "owned_agent", lambda *_args: called("native-ownership", True))
    monkeypatch.setattr(events, "drain", lambda _directory: called("drain", None))
    monkeypatch.setattr(launcher, "first_prompt_session", lambda *_args, missing=None: called("receipt", "hidden-session" if received else missing))
    result = trace_startup_delivery(lambda r, d: launcher.delivered(r, d, waiting=waiting),
                                    rec, tmp_path, reports.append, monkeypatch, clock=lambda: 0)
    if received:
        assert result == "working"
    else:
        assert result is (False if waiting and not reject else None)
    expected_calls = ["agent"] if reject else ["agent", "ownership",
                                               *(["live", "native-ownership"] if waiting else []), "drain", "receipt"]
    assert calls == expected_calls
    assert reports == [{"decision_elapsed": 0, "agent_state": "working", "agent_present": True,
                        "prompt_terminal_matches": not reject,
                        "record_terminal_matches": None if reject else True,
                        "live_terminal_matches": True if waiting and not reject else None,
                        "native_owned": True if waiting and not reject else None,
                        "receipt_pending": None if reject else waiting and not received,
                        "is_ours": None if reject else True, "decision_drain": "not-checked" if reject else "no-op",
                        "matching_session": None if reject else received,
                        "delivery_state": "working" if received else "unconfirmed", "decision_read_failed": False}]
    assert "hidden" not in json.dumps(reports)


@pytest.mark.parametrize("damage, reason, descendants, direct", [
    ("identity", "terminal-changed", None, None),
    ("pid", "missing-login-pid-or-pty", None, None),
    ("start", "login-start-changed", None, None),
    ("login", "not-login", None, None),
    ("extra", "descendant-count", 2, 1),
    ("non-shell", "not-shell", 1, 0),
    ("none", None, 1, 1),
])
def test_tab_trace_observes_fresh_shell(monkeypatch, damage, reason, descendants, direct):
    from muster import track
    from muster.multiplexers import Unknown, orca
    from tests.live_helpers import trace_startup_tab

    row = {"handle": "private", "ptyId": "private", "worktreeId": "private", "tabId": "private", "leafId": "private"}
    creation = {**row, "processId": 10, "started": "private"}
    table = {10: (1, "/private/login"), 11: (10, "/private/zsh -l")}
    if damage == "identity":
        creation["handle"] = "different-private"
    elif damage == "pid":
        creation["processId"] = None
    elif damage == "start":
        creation["started"] = "different-private"
    elif damage == "login":
        table[10] = (1, "/private/worker")
    elif damage == "extra":
        table[12] = (11, "/private/worker")
    elif damage == "non-shell":
        table[11] = (10, "/private/worker")
    reads = []
    reports = []
    monkeypatch.setattr(orca, "find", lambda _target: row)
    monkeypatch.setattr(orca, "agents", lambda _workspace: {})
    monkeypatch.setattr(track, "start_time", lambda _pid: "private")

    def processes():
        reads.append(True)
        return table

    monkeypatch.setattr(orca, "processes", processes)

    def start():
        return orca.agent("private", creation=creation)

    if reason is None:
        assert trace_startup_tab(start, {"phase": "tab"}, reports.append, monkeypatch) is None
        assert reports == []
    else:
        with pytest.raises(Unknown):
            trace_startup_tab(start, {"phase": "tab"}, reports.append, monkeypatch)
        assert reports == [{"tab_operation": "agent", "tab_reason": "terminal-changed" if damage == "identity"
                            else "agent-visibility", "fresh_shell_reason": None if damage == "identity" else reason,
                            "descendants": descendants, "direct_shells": direct}]
    assert len(reads) == int(damage in ("login", "extra", "non-shell", "none"))
    assert "private" not in json.dumps(reports)


@pytest.mark.parametrize("operation, failure", [
    ("live", "disconnected"),
    ("open_tab", "terminal-list-incomplete"),
    ("agent", "other-unknown"),
])
def test_tab_trace_labels_other_unknowns(monkeypatch, operation, failure):
    from muster.multiplexers import Unknown, orca
    from tests.live_helpers import trace_startup_tab

    reports = []
    if operation == "live":
        monkeypatch.setattr(orca, "find", lambda _pane: {"connected": False})
        args = ("private",)
    elif operation == "open_tab":
        monkeypatch.setattr(orca, "result", lambda *args: {"truncated": True})
        args = ("private", "/private", "private", [], "private")
    else:
        def fail(*args, **kwargs):
            raise Unknown("private")

        monkeypatch.setattr(orca, "find", fail)
        args = ("private",)

    with pytest.raises(Unknown):
        trace_startup_tab(lambda: getattr(orca, operation)(*args), {"phase": "tab"}, reports.append, monkeypatch)
    assert reports == [{"tab_operation": operation, "tab_reason": failure, "fresh_shell_reason": None,
                        "descendants": None, "direct_shells": None}]
    assert "private" not in json.dumps(reports)
