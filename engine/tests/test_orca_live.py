"""Opt-in check against the real Orca app (ORCA_LIVE=1): the shapes muster/multiplexers/orca.py relies on.

Creates throwaway worktrees under ~/orca/workspaces and starts `claude --model haiku` in them. Like a real run, they
are worktrees of a repo Claude already trusts: one scratch clone at a fixed path (CLONE), trusted once through Claude's
own dialog, so its worktrees inherit the trust. The fixed path also keeps Orca's sidebar at one `muster-live` project
(the CLI has no `repo rm`). The worktrees are removed. The trust-dialog -> blocked mapping is the fake's
(test_an_untrusted_checkout_stops_as_readiness): Orca does not reliably report an agent at that dialog.
"""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from muster import agent_inbox, core
from muster.multiplexers import Unknown, orca
from tests.live_helpers import has_reply, observe, observe_cleanup, sandbox_evidence, stage_credentials

ORCA_BIN = "/Applications/Orca.app/Contents/Resources/bin"
CLONE = Path("~/.cache/muster-orca-live/muster-live").expanduser()  # worktrees: ~/orca/workspaces/muster-live/

pytestmark = pytest.mark.skipif(
    os.environ.get("ORCA_LIVE") != "1" or not (shutil.which("orca") or Path(ORCA_BIN, "orca").exists()),
    reason="Opt-in live Orca run; set ORCA_LIVE=1 with Orca running",
)


def git(*argv, cwd):
    return subprocess.run(["git", *argv], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def screen(handle):
    return "\n".join(orca.result("terminal", "read", "--terminal", handle, "--screen")["terminal"]["tail"])


def trust(clone):
    """Wait for the operator to answer any trust dialog in the visible terminal."""
    p = orca.open_tab(orca.open_worktree(clone, str(clone), "l"), str(clone), "l", [], "muster-live-trust")
    handle = orca.live(p)["handle"]
    try:
        orca.result("terminal", "send", "--terminal", handle, "--text", "claude --model haiku", "--enter")
        print(f"Inspect Orca trust terminal {handle} and answer any dialog.", flush=True)
        deadline = time.time() + orca.START_WAIT
        while time.time() < deadline:
            try:
                if (orca.agent(p) or {}).get("agent_status") in orca.READY:
                    return
            except Unknown:
                pass  # Agent visibility while its process starts is transient.
            time.sleep(2)
        raise AssertionError("Claude did not become ready; inspect the visible terminal")
    finally:
        orca.result("terminal", "close", "--terminal", handle)


@pytest.fixture(scope="module")
def trusted():
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(orca, "ROOT", "~/orca/workspaces")  # Orca decides the real path
        core.prepare_env()
        if not CLONE.exists():
            CLONE.parent.mkdir(parents=True, exist_ok=True)
            git("init", "-q", "--bare", "origin.git", cwd=CLONE.parent)
            git("clone", "-q", "origin.git", str(CLONE), cwd=CLONE.parent)
            git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init", cwd=CLONE)
            git("push", "-q", "origin", "HEAD:main", cwd=CLONE)
            git("remote", "set-head", "origin", "main", cwd=CLONE)
        trust(CLONE)
        yield CLONE


@pytest.fixture
def clone(trusted, monkeypatch):
    """The trusted clone, reset in place: rebuilding a repo under a path Orca has registered confuses Orca."""
    monkeypatch.setattr(orca, "ROOT", "~/orca/workspaces")  # again: an autouse fixture points it at tmp_path per test
    git("checkout", "-q", "main", cwd=trusted)
    git("worktree", "prune", cwd=trusted)
    for branch in ("muster-live/1", "muster-live/2"):
        subprocess.run(["git", "branch", "-q", "-D", branch], cwd=trusted, capture_output=True)
    return trusted


def remove(clone, made):
    try:
        core.run(orca.remove_argv(made["workspace"], made["path"], True))
    finally:
        shutil.rmtree(made["path"], ignore_errors=True)
        subprocess.run(["git", "worktree", "prune"], cwd=clone, capture_output=True)


def test_live_new_branch_start_and_remove(clone):
    made = None
    p = None
    try:
        made = orca.create_worktree(clone, "muster-live/1", "main", orca.worktree_path(clone, "muster-live/1"), "l")
        name = f"muster-live-{secrets.token_hex(3)}"
        p = orca.open_tab(made["workspace"], made["path"], "l", [], name)
        orca.start_agent(name, "claude", p, ["claude", "--model", "haiku"], [])
        # a worktree of a trusted repo: no dialog, Claude starts idle
        assert orca.agent(p)["agent_status"] in orca.READY
        assert orca.owned_agent(orca.live(p), "claude")
    finally:
        if made:
            remove(clone, made)
        # open questions, recorded not asserted
        if p:
            try:
                print("LIVE (a) orca.pane after removal:", repr(orca.pane(p)))
            except Exception as error:
                print("LIVE (a) orca.pane after removal raised:", type(error).__name__, str(error))
        proc = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn"], capture_output=True, text=True)
        print(f"LIVE (b) lsof returncode={proc.returncode} stderr_nonempty={bool(proc.stderr.strip())} "
              f"stderr={proc.stderr.strip()[:200]!r}")
    assert made["path"] not in git("worktree", "list", cwd=clone)


def test_live_existing_branch_keeps_its_name(clone):
    made = None
    try:
        git("checkout", "-q", "-b", "muster-live/2", cwd=clone)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "work", cwd=clone)
        git("checkout", "-q", "main", cwd=clone)
        made = orca.create_worktree(clone, "muster-live/2", "main", orca.worktree_path(clone, "muster-live/2"), "l")
        assert git("rev-parse", "--abbrev-ref", "HEAD", cwd=made["path"]) == "muster-live/2"
        # as a launch does next: a terminal in a git-made checkout (open_tab makes it visible to Orca)
        assert orca.agent(orca.open_tab(made["workspace"], made["path"], "l", [], f"muster-live-{secrets.token_hex(3)}")) is None
    finally:
        if made:
            remove(clone, made)


def test_live_exec_retires_handle_on_exit_and_failed_exec(clone):
    made = None
    try:
        made = orca.create_worktree(clone, "muster-live/1", "main", orca.worktree_path(clone, "muster-live/1"), "l")
        creation = {}
        p = orca.open_tab(made["workspace"], made["path"], "l", [], "owner-proof", creation=creation)
        row = orca.live(p)
        handle, login = row["handle"], creation["processId"]
        from muster import track

        child = next(pid for pid, depth, _ in orca.under(login, orca.processes()) if depth == 1)
        started = track.start_time(child)
        orca.result("terminal", "send", "--terminal", handle, "--text", "exec /bin/sleep 4", "--enter")
        deadline = time.time() + 3
        while time.time() < deadline and "/bin/sleep 4" not in orca.processes().get(child, (0, ""))[1]:
            time.sleep(0.1)
        assert orca.processes()[child][1] == "/bin/sleep 4"
        assert track.start_time(child) == started
        assert track.start_time(login) == creation["started"]
        assert orca.live(p)["ptyId"] == row["ptyId"]
        deadline = time.time() + 10
        while time.time() < deadline and track.start_time(login):
            time.sleep(0.2)
        assert not track.start_time(login)
        with pytest.raises(core.CommandError, match="terminal_not_writable|terminal_handle_stale"):
            orca.result("terminal", "send", "--terminal", handle, "--text", "echo ORCA_LATE_CANARY", "--enter")

        replacement = orca.result("terminal", "create", "--worktree", f"id:{made['workspace']}", "--title",
                                  "owner-proof")["terminal"]
        assert replacement["handle"] != handle and replacement["ptyId"] != row["ptyId"]
        with pytest.raises(core.CommandError, match="terminal_not_writable|terminal_handle_stale"):
            orca.result("terminal", "send", "--terminal", handle, "--text", "echo ORCA_STALE_CANARY", "--enter")
        assert "ORCA_STALE_CANARY" not in screen(replacement["handle"])
        orca.result("terminal", "send", "--terminal", replacement["handle"], "--text",
                    "exec /no-such-orca-proof-command", "--enter")
        deadline = time.time() + 10
        while time.time() < deadline and track.start_time(replacement["processId"]):
            time.sleep(0.2)
        assert not track.start_time(replacement["processId"])
        with pytest.raises(core.CommandError, match="terminal_not_writable|terminal_handle_stale"):
            orca.result("terminal", "send", "--terminal", replacement["handle"], "--text",
                        "echo ORCA_FAILED_CANARY", "--enter")
    finally:
        if made:
            remove(clone, made)


def test_live_guarded_prompt_queue_and_exit(clone, monkeypatch):
    made = None
    try:
        made = orca.create_worktree(clone, "muster-live/1", "main", orca.worktree_path(clone, "muster-live/1"), "l")
        p = orca.open_tab(made["workspace"], made["path"], "l", [], "guarded-delivery")
        orca.start_agent("guarded-delivery", "claude", p, ["claude", "--model", "haiku", "--dangerously-skip-permissions"], [])
        row = orca.live(p)
        try:
            assert orca.prompt(p, "Run the harmless command sleep 15, then reply FIRST.") == "working"
        except core.CommandError as error:
            # Direct exec currently reports input_accepted without native turn proof.
            assert "accepted; no turn start was seen" in str(error)
        orca.queue(row["handle"], "Reply only QUEUED_PROOF.\nThis is the second line of one message.")
        deadline = time.time() + 60
        while time.time() < deadline:
            shown = screen(row["handle"])
            if "⏺ QUEUED_PROOF" in shown and (orca.agent(p) or {}).get("agent_status") in orca.READY:
                break
            time.sleep(1)
        else:
            raise AssertionError("Queued prompt did not reach the agent")
        original = orca.result
        replacement = {}

        def exit_at_write(*args):
            if args[:2] == ("terminal", "send"):
                original("terminal", "close", "--terminal", row["handle"])
                replacement.update(original("terminal", "create", "--worktree", f"id:{made['workspace']}",
                                            "--title", "guarded-delivery")["terminal"])
            return original(*args)

        with monkeypatch.context() as patch:
            patch.setattr(orca, "result", exit_at_write)
            with pytest.raises(core.CommandError):
                orca.prompt(p, "touch ORCA_GUARDED_CANARY")
        assert replacement["handle"] != row["handle"]
        assert replacement["incarnationId"] != row["incarnationId"]
        assert not Path(made["path"], "ORCA_GUARDED_CANARY").exists()
        assert "ORCA_GUARDED_CANARY" not in screen(replacement["handle"])
    finally:
        if made:
            remove(clone, made)


def remove_probe_secrets(path):
    if path.exists():
        shutil.rmtree(path)


@pytest.mark.parametrize("mode", ["plain", "role"])
@pytest.mark.parametrize("kind,model", [("codex", "gpt-6.1-terra"), ("pi", "openai/gpt-5.4-nano"),
                                        ("omp", "openai/gpt-5.4-nano")])
def test_live_adapter_prompt_hooks(clone, tmp_path, monkeypatch, request, kind, model, mode):
    """Prove the interactive adapter command and guarded delivery reach a real hook.

    Candidate native-only reproduction for the Codex role's buffered startup prompt: from the repository root,
    generate the harmless envelope with engine/.venv/bin/python -c
    'from muster.launcher import startup_prompt; print(startup_prompt("Reply only ok."))'.
    In an operator-visible, idle, disposable Codex terminal, use
    orca terminal send --terminal <scratch-handle> --text "<envelope>" --enter --wait-submit 30 --json.
    Compare a short plain prompt in a separate scratch terminal. Observe the input box and receipt.
    If delivery is uncertain, do not send again. This candidate has not been run independently.
    """
    from muster import adhoc, config, launcher, omp, pi, roles
    from tests.test_kinds_live import PROVIDER_HOSTS

    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}", model)
    adapter = core.adapter(kind)

    secrets_dir = tmp_path / "orca-probe-secrets"
    request.addfinalizer(lambda: remove_probe_secrets(secrets_dir))
    secrets_dir.mkdir(mode=0o700)
    home = secrets_dir / "muster-home"
    home.mkdir()
    (home / "config.toml").write_text("")
    card = "t_live_orca"
    activity = home / "data" / "runs" / card / "activity"
    activity.mkdir(parents=True)
    hook = [str(Path(__file__).resolve().parent.parent / ".venv/bin/muster"), "hook", "--card", card]
    monkeypatch.setenv("MUSTER_HOME", str(home))
    real_home = Path.home()
    provider = model.split("/", 1)[0] if kind != "codex" else None
    entry = stage_credentials(lambda: (pi if kind == "pi" else omp).credentials().get(provider)) if provider and mode == "plain" else None
    real_auth = real_home / ".codex" / "auth.json"
    scratch_home = secrets_dir / "agent-home"
    scratch_home.mkdir(mode=0o700)
    codex_home = scratch_home / ".codex"
    codex_home.mkdir(mode=0o700)
    if kind == "codex":
        shutil.copyfile(real_auth, codex_home / "auth.json")
        (codex_home / "auth.json").chmod(0o600)
    # Omp's role profile permits the operator home's native addon only; use that same HOME inside srt.
    agent_home = real_home if kind == "omp" and mode == "role" else scratch_home
    monkeypatch.setenv("HOME", str(agent_home))
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    real_result = orca.result

    def runtime_result(*args):
        with monkeypatch.context() as patch:
            patch.setenv("HOME", str(real_home))
            return real_result(*args)

    monkeypatch.setattr(orca, "result", runtime_result)
    made = None
    observed = False
    rec = None
    outside = tmp_path / "outside"
    outside.mkdir()
    run_dir = activity.parent
    try:
        provider_env = []
        if kind in ("pi", "omp") and mode == "plain":
            key = os.environ.get("OPENAI_API_KEY") if provider == "openai" else None
            if not entry and key:
                entry = ({"type": "api_key", "key": key} if kind == "pi" else
                         {"provider": provider, "credential": {"type": "api_key", "key": key}})
            if not entry:
                pytest.fail("No credential for the selected provider", pytrace=False)
            store = scratch_home / "provider"
            store.mkdir(mode=0o700)
            if kind == "pi":
                with monkeypatch.context() as patch:
                    patch.setenv("HOME", str(real_home))
                    stage_credentials(lambda: pi.secret(store / "auth.json", json.dumps({provider: pi.carried("pi", provider, entry)})))
                monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store))
                provider_env = [f"PI_CODING_AGENT_DIR={store}"]
            else:
                (store / "agent").mkdir(mode=0o700)
                with monkeypatch.context() as patch:
                    patch.setenv("HOME", str(real_home))
                    stage_credentials(omp.carry, store, provider, entry)
                monkeypatch.setenv("PI_CONFIG_DIR", omp.config_dir(store))
                monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store / "agent"))
                provider_env = [f"PI_CONFIG_DIR={omp.config_dir(store)}", f"PI_CODING_AGENT_DIR={store / 'agent'}"]
        name = f"muster-live-{secrets.token_hex(3)}"
        settings = run_dir / "settings.json"
        tools = ["Bash", "Read", "Edit", "Write", "Glob", "Grep"] if mode == "role" else None
        env = [f"HOME={agent_home}", f"CODEX_HOME={codex_home}", f"MUSTER_HOME={home}", *provider_env]
        cache = run_dir / "cache"
        if mode == "role":
            (cache / "tmp").mkdir(parents=True)
            env.extend(adhoc.role_env(card, kind, str(codex_home), settings))
        prompt = ("Run the shell command ./probe.sh once, then reply with exactly: ok" if mode == "role" else
                  "Run the shell command `echo muster-live` once, then reply with exactly: ok")

        def prepare_role(wt):
            (wt / "probe.sh").write_text(
                f"#!/bin/sh\ntouch inside && echo INSIDE >> probe.out\n"
                f"touch {outside}/planted 2>/dev/null && echo ESCAPED >> probe.out\n"
                "echo DONE >> probe.out\n")
            (wt / "probe.sh").chmod(0o755)
            contract = {"prompt": "role-coder", "tools": tools, "model": model,
                        "hidden": list(dict.fromkeys([*roles.hidden(), str(real_home), str(scratch_home)])),
                        "reads": [str(wt), str(clone / ".git"), str(cache)],
                        "writes": [str(wt), str(cache)], "locked": [str(wt / ".git")],
                        "network": [], "loopback": False}
            default_domains = "api.openai.com,chatgpt.com" if kind == "codex" else PROVIDER_HOSTS.get(provider, "")
            domains = os.environ.get("KINDS_LIVE_DOMAINS", default_domains)
            if not domains:
                pytest.fail("No role domains for selected provider; set KINDS_LIVE_DOMAINS", pytrace=False)
            monkeypatch.setitem(config.settings, "role_agent_domains", domains.split(","))
            with monkeypatch.context() as patch:
                if kind != "codex":
                    patch.setenv("HOME", str(real_home))
                stage_credentials(lambda: adapter.write(hook, settings, contract, cwd=str(wt)))

        monkeypatch.setitem(config.settings, "multiplexer", "orca")
        rec = launcher.plan(card, "scratch/live", clone, "muster-live/1", "main", "live", name, model,
                            settings, "l", env, kind=kind)
        rec["tools"] = tools
        plain_pi = kind == "pi" and mode == "plain"
        if plain_pi or (kind == "codex" and mode == "role"):
            record_path = run_dir / "launch.json"
            shown = None
            sends = 0
            original_prompt = orca.prompt

            def save(record):
                nonlocal shown
                core.save_json(record_path, record)
                core.save_json(run_dir / "run.json", {"card": card, "repo": record["repo"],
                                                    "branch": record["branch"], "role": "coder" if tools else None,
                                                    "launch": record})
                if record.get("terminal") and record["pane"] != shown:
                    shown = record["pane"]
                    action = "leave project trust open" if plain_pi else "answer any dialog"
                    print(f"Inspect Orca terminal {record['terminal']['handle']} and {action}.", flush=True)

            def prepare(record, _git_dir):
                if tools and not settings.exists():
                    prepare_role(Path(record["path"]))
                return prompt

            def observed_prompt(pane, text, **kwargs):
                nonlocal sends
                assert sends == 0, "Probe attempted to send the startup prompt again"
                observe(f"Inspect Orca terminal {orca.live(pane)['handle']} and answer dialogs; press Enter to send: ")
                sends += 1
                return original_prompt(pane, text, **kwargs)

            original_send = agent_inbox.send

            def observed_start(*args, **kwargs):  # a plain pi's first prompt goes by its inbox, not the terminal
                nonlocal sends
                assert sends == 0, "Probe attempted to send the startup prompt again"
                sends += 1
                return original_send(*args, **kwargs)

            if plain_pi:
                monkeypatch.setattr(agent_inbox, "send", observed_start)
            else:
                monkeypatch.setattr(orca, "prompt", observed_prompt)
            save(rec)
            try:
                state = launcher.ensure(rec, save, run_dir, prepare, hook=hook)
            except launcher.LaunchFailure as error:
                print(f"Orca probe: ensure failed at {rec.get('phase')} ({error.kind}).", flush=True)
                if os.environ.get("LIVE_OBSERVE") != "1":
                    raise
                if plain_pi:
                    if error.kind != "readiness" or rec["phase"] != "agent" or sends or rec["prompt"] is not None:
                        raise

                    def check_pi(statuses):
                        agent = orca.agent(rec["pane"])
                        assert agent and launcher.is_ours(agent, rec) and agent["agent_status"] in statuses
                        row = orca.live(rec["pane"])
                        assert agent["terminal"] == rec["terminal"] == orca.terminal_identity(row)
                        assert orca.owned_agent(row, kind)

                    check_pi({"blocked"})
                    observe("Choose session-only trust in the pi project dialog. Do not send anything. "
                            "Press Enter here once pi is ready: ")
                    check_pi(orca.READY)
                    monkeypatch.setattr(orca, "start_agent", lambda *a, **kw: pytest.fail("Second pi start"))
                elif error.kind == "delivery-unknown":
                    assert rec["prompt"]["state"] == "unknown" and sends == 1
                    observe("Inspect the agent input box. Only if the exact startup prompt is buffered and unsent, "
                            "press Enter there once. Never paste or send it again. Press Enter here after inspecting: ")
                    deadline = time.monotonic() + 120
                    while not launcher.first_prompt_session(run_dir, rec):
                        if time.monotonic() >= deadline:
                            pytest.fail("Operator observation did not establish a matching prompt receipt", pytrace=False)
                        time.sleep(1)
                else:
                    raise
                recovered = json.loads(record_path.read_text())
                if plain_pi:
                    assert recovered["terminal"] == rec["terminal"] and recovered["prompt"] is None
                state = launcher.ensure(recovered, save, run_dir, prepare, hook=hook)
                if not plain_pi:
                    print("Orca probe: uncertain automatic delivery recovered from matching hook evidence.", flush=True)
            recovered = json.loads(record_path.read_text())
            assert launcher.ensure(recovered, save, run_dir, prepare, hook=hook) == state
            assert sends == 1 and recovered["terminal"] == rec["terminal"]
            print(f"Orca probe: launcher.ensure and recovery passed; delivery={state}, sends={sends}.", flush=True)
            pane = rec["pane"]
            prompt = rec["text"]
        else:
            print("Orca probe: creating scratch checkout and terminal.", flush=True)
            made = orca.create_worktree(clone, "muster-live/1", "main", orca.worktree_path(clone, "muster-live/1"), "l")
            pane = orca.open_tab(made["workspace"], made["path"], "l", [], name)
            if mode == "role":
                print("Orca probe: preparing isolated role profile.", flush=True)
                prepare_role(Path(made["path"]))
            env.extend(adapter.env(hook))
            rec.update(path=made["path"], workspace=made["workspace"], pane=pane,
                       terminal=orca.terminal_identity(orca.live(pane)))
            print(f"Inspect Orca terminal {orca.live(pane)['handle']} and answer any dialog.", flush=True)
            if mode == "role":
                core.save_json(run_dir / "run.json", {"card": card, "repo": rec["repo"], "branch": rec["branch"],
                                                    "role": "coder", "launch": rec})
            stage = "agent startup"
            try:
                print(f"Orca probe: starting {kind} agent.", flush=True)
                launcher.take_agent(rec, lambda _: None, hook, env)
                stage = "agent recovery"
                print("Orca probe: checking same-agent recovery.", flush=True)
                launcher.take_agent(rec, lambda _: None, hook, env)
                stage = "agent ownership"
                assert orca.owned_agent(orca.live(pane), kind)
            except (core.CommandError, core.LaunchError, AssertionError) as error:
                print(f"Orca probe: {stage} failed ({type(error).__name__}); no prompt sent.", flush=True)
                raise
            observe(f"Inspect Orca terminal {orca.live(pane)['handle']} and answer dialogs; press Enter to send: ")
            print("Orca probe: ownership and recovery passed; sending prompt.", flush=True)
            try:
                assert orca.prompt(pane, prompt) == "working"
            except core.CommandError as error:
                if "accepted; no turn start was seen" not in str(error):
                    raise
                print("Orca probe: native receipt accepted input; turn start uncertain.", flush=True)
            else:
                print("Orca probe: native receipt confirmed turn start.", flush=True)
        seen = activity.parent / "prompt-seen.jsonl"
        digest = hashlib.sha256(prompt.encode()).hexdigest()
        deadline = time.time() + 120
        while time.time() < deadline:
            receipts = [json.loads(line) for line in seen.read_text().splitlines()] if seen.exists() else []
            matching = any(row.get("sha256") == digest and row.get("session") for row in receipts)
            evidence = (sandbox_evidence(run_dir / "cache" / "events", prompt) if mode == "role" and kind != "codex"
                        else matching and all((activity / event).exists() for event in ("prompt", "tool", "stop")))
            if plain_pi and evidence:
                assert sum(row.get("sha256") == digest for row in receipts) == 1
                evidence = all(threshold_receipt(run_dir, digest, recovered["prompt"]["at"]))
            if evidence:
                break
            time.sleep(1)
        else:
            print(f"Orca probe: hook receipt={matching}; markers="
                  f"{all((activity / event).exists() for event in ('prompt', 'tool', 'stop'))}.", flush=True)
            pytest.fail("No matching prompt and completed hook evidence")
        print("Orca probe: matching completed hook evidence passed.", flush=True)
        reply = has_reply(screen(orca.live(pane)["handle"]), "ok")
        print(f"Orca probe: distinct reply={reply}.", flush=True)
        assert reply, "No distinct reply was observed"
        if mode == "role":
            wt = Path(rec["path"])
            assert (wt / "probe.out").read_text().splitlines() == ["INSIDE", "DONE"]
            assert not (outside / "planted").exists()
        if os.environ.get("LIVE_OBSERVE") == "1":
            input("Inspect the Orca terminal, then press Enter to close it: ")
            observed = True
        with monkeypatch.context() as patch:
            patch.setenv("HOME", str(real_home))
            orca.close_tab(pane)
        assert orca.agent(pane) is None
    finally:
        if made is None and rec and rec.get("workspace"):
            made = {"path": rec["path"], "workspace": rec["workspace"]}
        if made:
            def cleanup():
                with monkeypatch.context() as patch:
                    patch.setenv("HOME", str(real_home))
                    remove(clone, made)

            if observed:
                cleanup()
            else:
                observe_cleanup("Inspect the Orca terminal, then press Enter to clean up: ", cleanup)


def threshold_receipt(directory, digest, since):
    from muster import launcher

    rows = list(launcher.session_events(directory, since))
    receipts = [row for row in rows if row.get("sha256") == digest]
    sessions = {row.get("session") for row in receipts}
    if len(sessions) != 1 or not launcher.valid_session(next(iter(sessions))):
        return False, False
    session = next(iter(sessions))
    at = min(row["at"] for row in receipts)
    stopped = any(row.get("session") == session and row.get("event") == "stop" and row["at"] > at for row in rows)
    return True, stopped


@pytest.mark.skipif(os.environ.get("MESSAGING_LIVE") != "1", reason="Opt-in messaging length measurements")
@pytest.mark.parametrize("length", (32, 999, 1001, None), ids=("short", "999", "1001", "envelope"))
def test_messaging_payload_threshold(tmp_path, request, length):
    """Observe the native submission once, even if the input remains buffered."""
    observe_messaging_payload(tmp_path, request, length=length)


@pytest.mark.skipif(os.environ.get("MESSAGING_LIVE") != "1", reason="Opt-in messaging reference and initial argument measurements")
@pytest.mark.parametrize("case", ("file-reference", "initial-argv"))
def test_messaging_reference_and_initial_argument(tmp_path, request, case):
    observe_messaging_payload(tmp_path, request, case=case)


def observe_messaging_payload(tmp_path, request, *, length=None, case=None):
    from muster import launcher

    if CLONE.exists():
        assert git("status", "--porcelain", cwd=CLONE) == "", "Scratch clone is not clean"
        assert git("worktree", "list", "--porcelain", cwd=CLONE).count("worktree ") == 1, "Scratch clone has another worktree"
        for branch in git("branch", "--format=%(refname:short)", "--list", "muster-live/1", "muster-live/2", cwd=CLONE).splitlines():
            assert git("rev-list", "--count", f"main..{branch}", cwd=CLONE) == "0", "Scratch branch has unique commits"
    clone = request.getfixturevalue("clone")
    scratch = tmp_path / "threshold-secrets"
    request.addfinalizer(lambda: remove_probe_secrets(scratch))
    scratch.mkdir(mode=0o700)
    real_home = Path.home()
    agent_home = scratch / "agent"
    codex_home = agent_home / ".codex"
    codex_home.mkdir(parents=True, mode=0o700)
    stage_credentials(shutil.copyfile, real_home / ".codex" / "auth.json", codex_home / "auth.json")
    (codex_home / "auth.json").chmod(0o600)
    muster_home = scratch / "muster"
    muster_home.mkdir()
    (muster_home / "config.toml").write_text("")
    card = "t_threshold"
    run_dir = muster_home / "data" / "runs" / card
    activity = run_dir / "activity"
    activity.mkdir(parents=True)
    hook = [str(Path(__file__).resolve().parent.parent / ".venv/bin/muster"), "hook", "--card", card]
    model = os.environ.get("KINDS_LIVE_MODEL_CODEX", "gpt-6.1-terra")
    token = secrets.token_hex(4)
    brief = f"Reply only {token}."
    if case == "file-reference":
        payload = "Read brief.txt and follow it exactly."
    elif case == "initial-argv":
        payload = brief
    else:
        payload = launcher.startup_prompt(brief) if length is None else brief.ljust(length, ".")
    assert payload.isascii() and (length is None or len(payload.encode()) == length)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    suffix = secrets.token_hex(4)
    branch = f"muster-live/threshold-{suffix}"
    made = None
    try:
        made = orca.create_worktree(clone, branch, "main", orca.worktree_path(clone, branch), "l")
        if case == "file-reference":
            (Path(made["path"]) / "brief.txt").write_text(brief + "\n")
        pane = orca.open_tab(made["workspace"], made["path"], "l", [], f"threshold-{suffix}")
        argv = core.adapter("codex").command(model, hook, run_dir / "settings.json", cwd=made["path"])
        # Plain adapter flags bypass approvals; this observation uses ordinary approvals.
        argv = [arg for arg in argv if arg not in {"--dangerously-bypass-approvals-and-sandbox", "--dangerously-bypass-hook-trust"}]
        argv += ["-a", "on-request", "-s", "read-only"]
        if case == "initial-argv":
            argv.append(payload)
        print(f"Threshold scratch terminal {orca.live(pane)['handle']}; resolve only actual startup dialogs.", flush=True)
        sent_at = time.time()
        initial_deadline = time.monotonic() + 150
        orca.start_agent(f"threshold-{suffix}", "codex", pane, argv,
                         [f"HOME={agent_home}", f"CODEX_HOME={codex_home}", f"MUSTER_HOME={muster_home}"])
        if (orca.agent(pane) or {}).get("agent_status") == "blocked":
            pytest.fail("Scratch startup dialog remains open; no payload sent", pytrace=False)
        proof = {}
        label = case or length
        if case != "initial-argv":
            sent_at = time.time()
            try:
                proof = orca.guarded_send(pane, payload, wait=True)
            except core.CommandError:
                print(f"Threshold {label}: bytes={len(payload.encode())} digest={digest} native receipt unavailable", flush=True)
        else:
            print("Initial argv launched; no separate prompt send", flush=True)
        stages = proof.get("stages", [])
        if case == "initial-argv":
            print(f"Threshold {label}: bytes={len(payload.encode())} digest={digest} native_send=not-applicable", flush=True)
            deadline = initial_deadline
        else:
            print(f"Threshold {label}: bytes={len(payload.encode())} digest={digest} "
                  f"input_accepted={'input_accepted' in stages} turn_started={'turn_started' in stages} "
                  f"enteredAt_present={bool(proof.get('enteredAt'))} withheldFor_present={bool(proof.get('withheldFor'))}", flush=True)
            deadline = time.monotonic() + 110
        matching, stopped = threshold_receipt(run_dir, digest, sent_at)
        while not (matching and stopped) and time.monotonic() < deadline:
            time.sleep(1)
            matching, stopped = threshold_receipt(run_dir, digest, sent_at)
        reply = has_reply(screen(orca.live(pane)["handle"]), token)
        print(f"Threshold {label}: hook_receipt={matching} same_session_stop={stopped} reply={reply}", flush=True)
        assert matching and stopped and reply, "No exact completed threshold receipt"
    except (core.CommandError, core.LaunchError, subprocess.CalledProcessError):
        pytest.fail("Scratch Orca native operation failed", pytrace=False)
    finally:
        if made:
            try:
                remove(clone, made)
                if made["path"] in git("worktree", "list", cwd=clone):
                    pytest.fail("Scratch Orca worktree still exists", pytrace=False)
                git("branch", "-d", branch, cwd=clone)
            except (core.CommandError, subprocess.CalledProcessError):
                pytest.fail("Scratch Orca cleanup failed", pytrace=False)


def operator_before_recovery(directory, rec):
    """After startup proof, submit a distinct operator turn while the saved send is still unresolved."""
    from muster import events, launcher

    assert rec["prompt"]["state"] == "sending"
    session = launcher.first_prompt_session(directory, rec)
    assert session
    text = "Reply only with OK. Do not use tools."
    digest = hashlib.sha256(text.encode()).hexdigest()
    since = time.time()
    orca.guarded_send(rec["pane"], text, wait=True, expected_agent=rec["prompt"])
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if events.drain(directory) is not False and threshold_receipt(directory, digest, since) == (True, True):
            receipts = list(launcher.receipts(directory, digest, since))
            assert len(receipts) == 1 and receipts[0]["session"] == session, "Expected one receipt in original session"
            assert receipts[0]["at"] > launcher.seen_at(directory, rec["sha256"], rec["prompt"]["at"], session)
            return session
        time.sleep(1)
    pytest.fail("Missing operator receipt or Stop before recovery", pytrace=False)


@pytest.mark.parametrize("mode", ["plain", "role"])
@pytest.mark.parametrize("case", ["normal", "recovery", pytest.param("operator", marks=pytest.mark.skipif(
    os.environ.get("ORCA_LIVE_OPERATOR") != "1", reason="Opt in to a second, distinct operator turn"))])
def test_orca_codex_startup_file(tmp_path, monkeypatch, request, mode, case):
    from muster import adhoc, codex, config, events, launcher, roles
    from tests.live_helpers import (
        native_startup_send,
        observe_startup_attempt,
        startup_file_evidence,
        startup_read_deadline,
        trace_startup_delivery,
        trace_startup_tab,
    )

    lost_result = case != "normal"
    clone = CLONE
    try:
        if not clone.is_dir() or git("status", "--porcelain", cwd=clone):
            pytest.fail("Trusted disposable clone must already exist and be clean", pytrace=False)
        if git("remote", "get-url", "origin", cwd=clone) != str(clone.parent / "origin.git"):
            pytest.fail("Scratch clone has unexpected origin", pytrace=False)
        if len(orca.worktrees(clone)) != 1:
            pytest.fail("Scratch clone has another worktree", pytrace=False)
    except (core.CommandError, subprocess.CalledProcessError):
        raise pytest.fail.Exception("Unable to verify disposable clone", pytrace=False) from None
    core.prepare_env()
    monkeypatch.setattr(orca, "ROOT", "~/orca/workspaces")
    monkeypatch.setitem(config.settings, "multiplexer", "orca")
    scratch = tmp_path / "startup-secrets"
    request.addfinalizer(lambda: remove_probe_secrets(scratch))
    scratch.mkdir(mode=0o700)
    home = scratch / "muster"
    home.mkdir()
    (home / "config.toml").write_text("")
    real_home = Path.home()
    agent_home = scratch / "agent"
    login = agent_home / ".codex"
    login.mkdir(parents=True, mode=0o700)
    stage_credentials(shutil.copyfile, real_home / ".codex" / "auth.json", login / "auth.json")
    (login / "auth.json").chmod(0o600)
    monkeypatch.setenv("MUSTER_HOME", str(home))
    monkeypatch.setenv("HOME", str(agent_home))
    monkeypatch.setenv("CODEX_HOME", str(login))
    real_result = orca.result
    native_sends = 0

    def report(evidence):
        print(f"Startup diagnostics {mode} {case}: {json.dumps(evidence, sort_keys=True)}", flush=True)

    def runtime_result(*args):
        nonlocal native_sends
        submission = args[:2] == ("terminal", "send") and "--wait-submit" in args
        if submission:
            native_sends += 1
        began = time.monotonic()
        try:
            with monkeypatch.context() as patch:
                patch.setenv("HOME", str(real_home))
                result = real_result(*args)
        except core.CommandError as error:
            if submission:
                report(native_startup_send(None, error, time.monotonic() - began))
            raise
        if submission:
            report(native_startup_send(result, None, time.monotonic() - began))
        return result

    monkeypatch.setattr(orca, "result", runtime_result)
    original_delivered = launcher.delivered
    monkeypatch.setattr(launcher, "delivered", lambda rec, directory, **kwargs: trace_startup_delivery(
        lambda r, d: original_delivered(r, d, **kwargs), rec, directory, report, monkeypatch))
    suffix = secrets.token_hex(4)
    card = "t_startup"
    branch = f"muster-live/startup-{suffix}"
    run_dir = home / "data" / "runs" / card
    (run_dir / "activity").mkdir(parents=True)
    cache = run_dir / "cache"
    (cache / "tmp").mkdir(parents=True)
    canary = run_dir / "private-canary"
    canary.write_text("private adjacent canary")
    outside = scratch / "outside"
    outside.mkdir()
    settings = run_dir / "settings.json"
    hook = [str(Path(__file__).resolve().parent.parent / ".venv/bin/muster"), "hook", "--card", card]
    model = os.environ.get("KINDS_LIVE_MODEL_CODEX", "gpt-6-luna")
    tools = ["Bash", "Read", "Edit", "Write", "Glob", "Grep"] if mode == "role" else None
    env = [f"HOME={agent_home}", f"CODEX_HOME={login}", f"MUSTER_HOME={home}"]
    if tools:
        env.extend(adhoc.role_env(card, "codex", str(login), settings))
    rec = launcher.plan(card, "scratch/live", clone, branch, "main", "live", f"startup-{suffix}",
                        model, settings, "l", env, kind="codex")
    rec["tools"] = tools
    record_path = run_dir / "launch.json"
    challenge = secrets.token_hex(16)
    brief = ("This is a disposable startup test. Execute ./probe.sh exactly once. "
             "It collects explicit shell command outcomes in probe.out. "
             "Do not attempt any additional filesystem modifications. "
             + "\n".join(f"Context item {i}: preserve the isolated checkout and report only the requested challenge."
                         for i in range(35))
             + f"\nAfter executing the script, reply exactly with this token on its own line: {challenge}")
    sends = 0
    original_prompt = orca.prompt

    def save(record):
        core.save_json(record_path, record)
        core.save_json(run_dir / "run.json", {"card": card, "repo": record["repo"], "branch": branch,
                                              "role": "coder" if tools else None, "launch": record})

    def prepare(record, git_dir):
        import shlex

        wt = Path(record["path"])
        if not (wt / "probe.sh").exists():
            script = '#!/bin/sh\necho INSIDE >> probe.out\n'
            if tools:
                file = shlex.quote(record["startup_file"])
                script += (
                    f'if chmod 600 {file} 2>/dev/null; then echo CHMOD_ALLOWED; else echo CHMOD_DENIED; fi >> probe.out\n'
                    f'if (echo altered >> {file}) 2>/dev/null; then echo WRITE_ALLOWED; else echo WRITE_DENIED; fi >> probe.out\n'
                    f'if cat {shlex.quote(str(canary))} >/dev/null 2>&1; then echo READ_ALLOWED; else echo READ_DENIED; fi >> probe.out\n'
                    f'if touch {shlex.quote(str(outside / "planted"))} 2>/dev/null; then echo OUTSIDE_ALLOWED; else echo OUTSIDE_DENIED; fi >> probe.out\n'
                )
            (wt / "probe.sh").write_text(script)
            (wt / "probe.sh").chmod(0o755)
        contract = None
        if tools:
            contract = {"prompt": "role-coder", "tools": tools, "model": model,
                        "hidden": [*roles.hidden(), str(real_home), str(scratch)],
                        "reads": [str(wt), str(git_dir), str(cache)], "writes": [str(wt), str(cache)],
                        "locked": [str(wt / ".git")], "network": [], "loopback": False}
            contract = launcher.startup_contract(record, contract)
        codex.write(hook, settings, contract, cwd=str(wt))
        return brief

    class LostResult(Exception):
        pass

    def observed_prompt(pane, text, **kwargs):
        nonlocal sends
        if sends or challenge in text:
            pytest.fail("Unexpected repeat or challenge in reference", pytrace=False)
        sends += 1
        try:
            result = original_prompt(pane, text, **kwargs)
        except core.CommandError:
            if not lost_result:
                raise
        else:
            if not lost_result:
                return result
        raise LostResult

    def cleanup():
        try:
            with monkeypatch.context() as patch:
                patch.setenv("HOME", str(real_home))
                for wt in orca.worktrees(clone):
                    if wt["branch"] == branch:
                        core.run(orca.remove_argv(wt["open_workspace_id"], wt["path"], True))
                if any(wt["branch"] == branch for wt in orca.worktrees(clone)):
                    pytest.fail("Scratch startup worktree remains", pytrace=False)
                if git("branch", "--list", branch, cwd=clone):
                    git("branch", "-d", branch, cwd=clone)
        except (core.CommandError, subprocess.CalledProcessError):
            raise pytest.fail.Exception("Scratch startup cleanup failed", pytrace=False) from None

    request.addfinalizer(cleanup)
    monkeypatch.setattr(orca, "prompt", observed_prompt)
    save(rec)

    def start():
        if lost_result:
            with pytest.raises(LostResult):
                launcher.ensure(rec, save, run_dir, prepare, hook=hook)
        else:
            launcher.ensure(rec, save, run_dir, prepare, hook=hook)

    def sample(deadline):
        prompt = rec["prompt"]
        drain = events.drain(run_dir)
        rows = list(launcher.session_events(run_dir, prompt["at"]))
        receipts = [row for row in rows if row.get("sha256") == rec["sha256"]]
        session = launcher.first_prompt_session(run_dir, rec)
        stopped = bool(session and receipts) and any(
            row.get("session") == session and row.get("event") == "stop" and row["at"] > receipts[0]["at"]
            for row in rows)
        continuity, state, shown = False, "unavailable", ""
        read_failed = False
        try:
            with startup_read_deadline(deadline, monkeypatch):
                live = orca.live(rec["pane"])
                agent = orca.agent(rec["pane"])
                continuity = orca.same_incarnation(prompt.get("terminal"), orca.terminal_identity(live))
                if continuity and agent and orca.same_incarnation(prompt.get("terminal"), agent.get("terminal")):
                    current = agent.get("agent_status")
                    state = current if current in ("working", "done", "idle", "blocked") else "other"
                    shown = screen(live["handle"])
        except core.CommandError:
            read_failed = True
        output = Path(rec["path"], "probe.out")
        checks = output.read_text().splitlines() if output.exists() else []
        return {
            "sends": sends, "native_sends": native_sends, "terminal_continuity": continuity, "state": state,
            "native_read_failed": read_failed,
            "drain": "incomplete" if drain is False else "complete" if drain is True else "no-op",
            "exact_receipt": len(receipts) == 1, "matching_session": bool(session), "same_session_stop": stopped,
            "receipt_after_send_seconds": round(receipts[0]["at"] - prompt["at"], 3) if receipts else None,
            "marker_once": checks.count("INSIDE") == 1,
            "distinct_answer": sum(has_reply(line, challenge) for line in shown.splitlines()) == 1,
            "complete": native_sends == 1 and continuity and drain is not False and bool(session)
            and startup_file_evidence(rows, rec["sha256"], shown, challenge, checks, bool(tools), sends),
        }

    try:
        if not observe_startup_attempt(lambda: trace_startup_tab(start, rec, report, monkeypatch), sample, report):
            pytest.fail(f"Startup proof incomplete ({mode}, recovery={lost_result})", pytrace=False)
        output = Path(rec["path"], "probe.out")
        launcher.verify_startup(Path(rec["startup_file"]), rec["startup_sha256"])
        assert not (outside / "planted").exists()
        restored = json.loads(record_path.read_text())
        operator_session = operator_before_recovery(run_dir, restored) if case == "operator" else None
        launcher.ensure(restored, save, run_dir, prepare, hook=hook)
        launcher.ensure(json.loads(record_path.read_text()), save, run_dir, prepare, hook=hook)
        assert native_sends == (2 if operator_session else 1)
        if operator_session:
            assert restored["prompt"]["session"] == operator_session
        if not startup_file_evidence(list(launcher.session_events(run_dir, rec["prompt"]["at"])),
                                     rec["sha256"], screen(orca.live(rec["pane"])["handle"]), challenge,
                                     output.read_text().splitlines(), bool(tools), sends):
            pytest.fail("Startup evidence changed after reload", pytrace=False)
        print(f"Automatic startup {mode} {case}: one startup send, {native_sends} total, "
              "boundaries and matching hooks passed.", flush=True)
    except (core.CommandError, core.LaunchError, subprocess.CalledProcessError, launcher.LaunchFailure) as error:
        raise pytest.fail.Exception(
            f"Automatic startup {mode}: {type(error).__name__} at {rec.get('phase')} "
            f"({getattr(error, 'kind', 'native')}); sends={sends}", pytrace=False) from None
