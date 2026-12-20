import json
import os
import re
import shlex
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

import pytest

from muster import claude, codex, config, core, omp, pi, roles

HOOK = ["/opt/my dir/muster", "hook", "--card", "t_1"]


def test_every_kind_has_an_adapter_with_the_contract(tmp_path):
    for kind in config.KINDS:
        adapter = core.adapter(kind)
        assert isinstance(adapter.NAME, str) and isinstance(adapter.DIALOG, bool)
        assert adapter.command("", HOOK, Path("/r/settings.json"))[0] == kind
        assert all(isinstance(pair, str) and "=" in pair for pair in adapter.env(HOOK))
        adapter.write(HOOK, tmp_path / f"{kind}.json", None, cwd=str(tmp_path))  # every adapter takes cwd
        assert (tmp_path / f"{kind}.json").exists() == (kind == "claude")  # only Claude's hooks live in a file
    assert [core.adapter(k).DIALOG for k in config.KINDS] == [True, False, False, False]


def test_an_unknown_kind_is_a_config_error():
    with pytest.raises(config.ConfigError, match="gemini"):
        core.adapter("gemini")


def test_a_record_without_a_kind_is_claudes():
    assert core.kind_of({}) == core.kind_of(None) == "claude"
    assert core.kind_of({"kind": "pi"}) == "pi"


def test_claude_keeps_opus_when_no_model_is_given_and_writes_its_settings(tmp_path):
    settings = tmp_path / "s.json"
    assert claude.command("", HOOK, settings) == [
        "claude", "--model", "opus", "--permission-mode", "auto", "--settings", str(settings),
        "--plugin-dir", str(claude.INBOX)]
    assert claude.command("sonnet", HOOK, settings)[1:3] == ["--model", "sonnet"]
    claude.write(HOOK, settings)
    assert json.loads(settings.read_text()) == claude.hook_settings(HOOK)
    contract = {"tools": ["Bash"], "reads": ["/wt"], "writes": ["/wt"], "locked": [], "network": [], "hidden": []}
    claude.write(HOOK, settings, contract)
    assert json.loads(settings.read_text()) == claude.role_settings(HOOK, contract)
    assert claude.env(HOOK) == []
    assert claude.env(HOOK, ("/r/inbox-0", "/r/outbox-0")) == ["MUSTER_INBOX=/r/inbox-0", "MUSTER_OUTBOX=/r/outbox-0"]


def test_codex_trusts_the_runs_worktree_so_no_trust_dialog_blocks_the_launch():
    argv = codex.command("", HOOK, Path("/r/s.json"), cwd="/a b/wt")
    [value] = [v for f, v in zip(argv, argv[1:]) if f == "-c" and v.startswith("projects=")]
    assert tomllib.loads(value) == {"projects": {"/a b/wt": {"trust_level": "trusted"}}}
    assert not any(v.startswith("projects=") for v in codex.command("", HOOK, Path("/r/s.json")))
    for adapter in (claude, pi, omp):
        assert adapter.command("", HOOK, "/r/s.json", cwd="/a b/wt") == adapter.command("", HOOK, "/r/s.json")


def test_codex_emoji_in_the_worktree_path_survives_as_toml():
    cwd = "/a 😀/wt"
    argv = codex.command("", HOOK, Path("/r/s.json"), cwd=cwd)
    [value] = [v for f, v in zip(argv, argv[1:]) if f == "-c" and v.startswith("projects=")]
    assert tomllib.loads(value) == {"projects": {cwd: {"trust_level": "trusted"}}}


def test_codex_hooks_parse_as_toml_and_each_runs_muster_hook():
    argv = codex.command("gpt-6-sol", HOOK, Path("/r/s.json"))
    assert argv[:5] == ["codex", "-m", "gpt-6-sol", "-c", "check_for_update_on_startup=false"]
    assert argv[-2:] == ["--dangerously-bypass-hook-trust", "--dangerously-bypass-approvals-and-sandbox"]
    hooks = {}
    for flag, value in zip(argv, argv[1:]):
        if flag == "-c" and value.startswith("hooks."):
            name, toml = value[len("hooks."):].split("=", 1)
            [entry] = tomllib.loads(f"v = {toml}")["v"]
            [hooks[name]] = entry["hooks"]
    assert {name: h["type"] for name, h in hooks.items()} == dict.fromkeys(codex.HOOKS, "command")
    for name, event in codex.HOOKS.items():
        assert shlex.split(hooks[name]["command"]) == [*HOOK, event]
    assert set(codex.HOOKS) == {"UserPromptSubmit", "PostToolUse", "Stop"}  # no SessionEnd, no PermissionRequest
    assert codex.command("", HOOK, Path("/r/s.json"))[1:3] == ["-c", "check_for_update_on_startup=false"]
    assert codex.env(HOOK) == []


@pytest.mark.parametrize("adapter", [pi, omp])
def test_pi_and_omp_load_the_one_extension_and_carry_the_hook_as_env(adapter, tmp_path):
    assert adapter.command("", HOOK, "/r/s.json") == [adapter.NAME, "-e", str(pi.EXTENSION)]
    assert adapter.command("anthropic/claude-haiku-4-5", HOOK, "/r/s.json")[1:3] == [
        "--model", "anthropic/claude-haiku-4-5"]
    pairs = dict(pair.split("=", 1) for pair in adapter.env(HOOK))
    assert shlex.split(pairs["MUSTER_HOOK"]) == HOOK and pairs["MUSTER_AGENT"] == adapter.NAME
    adapter.write(HOOK, tmp_path / "s.json")
    assert not (tmp_path / "s.json").exists()


DRIVER = """
const mod = await import(process.argv[2]);
const handlers = {};
mod.default({ on: (name, fn) => { handlers[name] = fn; } });
const omp = process.env.MUSTER_AGENT === "omp";
const ctx = { cwd: process.argv[3], sessionManager: { getSessionId: () => "sess1" }, agent: { kind: "main" } };
await handlers[omp ? "before_agent_start" : "input"]({ prompt: "hello", text: "hello" }, ctx);
await handlers.tool_result({ toolName: "bash", input: { command: "ls" } }, ctx);
await handlers[omp ? "session_stop" : "agent_settled"]({ last_assistant_message: "done" }, ctx);
await handlers.session_shutdown({ reason: "quit" }, ctx);
await handlers.session_shutdown({ reason: "new" }, ctx);
const sub = { ...ctx, agent: { kind: "sub" } };
for (const fn of Object.values(handlers)) await fn({ prompt: "x", text: "x", reason: "quit" }, sub);
"""


def node_strips_types():
    node = shutil.which("node")
    if not node:
        return None
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")
    return node if (int(out[0]), int(out[1])) >= (22, 6) else None


@pytest.mark.skipif(node_strips_types() is None, reason="node is missing or too old to strip types")
@pytest.mark.parametrize("agent", ["pi", "omp"])
def test_the_extension_sends_each_harness_event_to_the_hook_in_claudes_shape(agent, tmp_path):
    out = tmp_path / "out.txt"
    hook = tmp_path / "hook.sh"
    hook.write_text('#!/bin/sh\nprintf "%s %s\\n" "$1" "$(cat)" >> "$OUT"\n')
    hook.chmod(0o755)
    (tmp_path / "driver.mjs").write_text(DRIVER)
    subprocess.run([node_strips_types(), "--experimental-strip-types", str(tmp_path / "driver.mjs"), str(pi.EXTENSION),
                    str(tmp_path)], check=True, timeout=60, capture_output=True,
                   env={**os.environ, "MUSTER_HOOK": str(hook), "MUSTER_AGENT": agent, "OUT": str(out)})
    sent = [(line.split(" ", 1)[0], json.loads(line.split(" ", 1)[1])) for line in out.read_text().splitlines()]
    base = {"session_id": "sess1", "cwd": str(tmp_path)}
    assert sent == [  # nothing from the subagent's context at the end
        ("prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "hello", **base}),
        ("prompt", {"hook_event_name": "PostToolUse", "tool_name": "bash", "tool_input": {"command": "ls"}, **base}),
        ("stop", {"hook_event_name": "Stop", "last_assistant_message": "done", **base}),
        ("session-end", {"hook_event_name": "SessionEnd", "reason": "quit", **base}),
        ("session-end", {"hook_event_name": "SessionEnd", "reason": "quit" if agent == "omp" else "clear", **base}),
    ]


@pytest.mark.skipif(node_strips_types() is None, reason="node is missing or too old to strip types")
def test_pi_child_status_uses_the_sandbox_event_transport(tmp_path):
    driver = tmp_path / "child.mjs"
    driver.write_text("""
import { EventEmitter } from "node:events";
const { default: extension } = await import(process.argv[2]);
const handlers = {};
const bus = new EventEmitter();
const events = {
  on(name, handler) { bus.on(name, handler); return () => bus.off(name, handler); },
  emit(name, value) { bus.emit(name, value); },
};
const ctx = { sessionManager: { getSessionId: () => "parent" } };
const rpc = "subagents:rpc:v1:";
let totalActive = 1;
events.on(rpc + "request", ({ version, method, requestId }) => {
  events.emit(rpc + "reply:" + requestId, { version, requestId, method, success: true,
    data: { fleet: { version: 1, totalActive, entries: [], omitted: totalActive },
      asyncSnapshot: { kind: "pi-subagents.async-status-snapshot", version: 1, runs: [] } } });
});
extension({ events, on: (name, fn) => { handlers[name] = fn; } });
await handlers.session_start({ reason: "new" }, ctx);
events.emit(rpc + "ready", { session: { sessionId: "parent" } });
events.emit("subagent:async-started", { id: "child", sessionId: "parent", task: "private" });
await handlers.agent_settled({}, ctx);
await new Promise((resolve) => setImmediate(resolve));
totalActive = 0;
events.emit("subagent:async-complete", { runId: "child", sessionId: "parent", state: "failed", success: false });
await new Promise((resolve) => setImmediate(resolve));
await handlers.session_shutdown({ reason: "reload" }, ctx);
""")
    records = tmp_path / "events"
    subprocess.run([node_strips_types(), "--experimental-strip-types", str(driver), str(pi.EXTENSION)],
                   env={**os.environ, "MUSTER_AGENT": "pi", "MUSTER_EVENTS": str(records)},
                   check=True, timeout=10, capture_output=True)
    activity, stop = sorted(records.iterdir())
    assert activity.name.endswith("-prompt")
    evidence = json.loads(activity.read_text())
    assert evidence.pop("at") > 0
    assert evidence == {"hook_event_name": "SubagentActivity", "session_id": "parent"}
    assert stop.name.endswith("-stop")
    assert json.loads(stop.read_text()) == {"hook_event_name": "Stop", "session_id": "parent"}


CONTRACT = {"tools": ["Bash", "Read"], "hidden": ["/Users/me", "/data"],
            "reads": ["/Users/me/wt", "/Users/me/clone/.git", "/data/runs/t_1/cache"],
            "writes": ["/Users/me/wt", "/data/runs/t_1/cache"], "locked": ["/Users/me/wt/.git"],
            "network": [], "loopback": False}


def flags(argv):
    """-c values by key: {"permissions.muster": "{...}", ...}."""
    return dict(v.split("=", 1) for f, v in zip(argv, argv[1:]) if f == "-c")


def profile_of(argv):
    return tomllib.loads(f"v = {flags(argv)['permissions.' + codex.PROFILE]}")["v"]


def role_argv(tmp_path, contract=CONTRACT, model=""):
    wt = tmp_path / "wt"
    wt.mkdir(exist_ok=True)
    settings = tmp_path / "settings.json"
    codex.write(HOOK, settings, contract, cwd=str(wt))
    return codex.command(model, HOOK, settings, contract["tools"], cwd=str(wt))


def test_a_codex_role_compiles_the_contract_into_one_permission_profile(tmp_path):
    argv = role_argv(tmp_path)
    got = flags(argv)
    assert tomllib.loads(f"v = {got['default_permissions']}")["v"] == codex.PROFILE
    assert profile_of(argv) == {
        "filesystem": {"/": "read", "/Users/me": "deny", "/data": "deny", str(codex.home()): "deny",
                       "/Users/me/wt": "write", "/Users/me/clone/.git": "read", "/data/runs/t_1/cache": "write",
                       "/Users/me/wt/.git": "read"},
        "network": {"enabled": False}}
    assert got["approval_policy"] == '"never"'
    assert "features.network_proxy" not in got and "mcp_servers" not in got  # conftest's CODEX_HOME has no config


def test_codex_home_is_denied_even_outside_home_and_a_relative_one_is_resolved(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "opt-codex"))  # tmp_path is not under the home folder
    assert profile_of(role_argv(tmp_path))["filesystem"][str((tmp_path / "opt-codex").resolve())] == "deny"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CODEX_HOME", "rel")
    assert codex.home() == (tmp_path / "rel").resolve()


def test_a_symlinked_rule_path_is_also_ruled_by_its_real_path(tmp_path):
    real = tmp_path / "real-hidden"
    real.mkdir()
    link = tmp_path / "hidden-link"
    link.symlink_to(real)
    fs = profile_of(role_argv(tmp_path, {**CONTRACT, "hidden": [str(link)]}))["filesystem"]
    assert fs[str(link)] == fs[os.path.realpath(real)] == "deny"


def test_a_symlinked_write_path_gets_one_rule_by_its_real_path(tmp_path):
    real = tmp_path / "real-run"
    real.mkdir()
    link = tmp_path / "run-link"
    link.symlink_to(real)
    fs = profile_of(role_argv(tmp_path, {**CONTRACT, "writes": [str(link / "out")]}))["filesystem"]
    assert fs[os.path.realpath(real / "out")] == "write" and str(link / "out") not in fs


def test_a_write_path_through_a_worktree_link_that_leaves_the_worktree_is_refused(tmp_path):
    wt, outside = tmp_path / "wt", tmp_path / "outside"
    (wt / "docs").mkdir(parents=True)
    outside.mkdir()
    (wt / "docs" / "plans").symlink_to(outside)
    (wt / "docs" / "inner").mkdir()
    (wt / "docs" / "fine").symlink_to(wt / "docs" / "inner")
    with pytest.raises(core.LaunchError, match="docs/plans"):
        codex.write(HOOK, tmp_path / "s.json", {**CONTRACT, "writes": [str(wt / "docs/plans/x")]}, cwd=str(wt))
    assert not (tmp_path / "s.json").exists()
    codex.write(HOOK, tmp_path / "s.json", {**CONTRACT, "writes": [str(wt / "docs/fine/x")]}, cwd=str(wt))  # stays inside


def test_a_write_path_that_is_a_link_is_refused_and_a_linked_parent_is_ruled_by_its_real_path(tmp_path):
    run, target = tmp_path / "run", tmp_path / "elsewhere"
    (run / "cache" / "tmp").mkdir(parents=True)
    target.mkdir()
    contract = {**CONTRACT, "writes": [str(run / "cache")]}
    settings = tmp_path / "s.json"
    (run / "cache" / "tmp").rmdir()
    (run / "cache" / "tmp").symlink_to(target)  # (b) the TMPDIR inside the cache
    with pytest.raises(core.LaunchError, match="must not be a link"):
        codex.write(HOOK, settings, contract, cwd=str(tmp_path / "wt"))
    (run / "cache" / "tmp").unlink()
    (run / "cache").rmdir()
    (run / "cache").symlink_to(target)  # (a) the cache swapped by agent-written code
    with pytest.raises(core.LaunchError, match="must not be a link"):
        codex.write(HOOK, settings, contract, cwd=str(tmp_path / "wt"))
    assert not settings.exists()
    parent = tmp_path / "linked-home"
    parent.symlink_to(tmp_path / "real-home")
    (tmp_path / "real-home" / "cache").mkdir(parents=True)
    fs = profile_of(role_argv(tmp_path, {**CONTRACT, "writes": [str(parent / "cache")]}))["filesystem"]
    assert fs[os.path.realpath(parent / "cache")] == "write" and str(parent / "cache") not in fs  # (c)


def test_a_contract_that_names_its_codex_home_uses_it_not_the_environment(tmp_path, monkeypatch):
    home = tmp_path / "launch-home"
    home.mkdir()
    (home / "config.toml").write_text('[mcp_servers.exa]\ncommand = "exa"\n')
    argv = role_argv(tmp_path, {**CONTRACT, "codex_home": str(home)})  # the environment's CODEX_HOME is conftest's
    assert profile_of(argv)["filesystem"][str(home.resolve())] == "deny"
    assert str(codex.home()) not in profile_of(argv)["filesystem"]
    assert flags(argv)["mcp_servers"] == '{"exa"={enabled=false}}'


def test_a_locked_path_that_is_also_written_stays_read_only_and_odd_paths_survive_as_toml(tmp_path):
    odd = '/a "q" \\ 😀/wt'
    contract = {**CONTRACT, "hidden": [], "reads": [odd], "writes": [odd, odd + "/out"], "locked": [odd + "/out"]}
    assert profile_of(role_argv(tmp_path, contract))["filesystem"] == {
        "/": "read", str(codex.home()): "deny", odd: "write", odd + "/out": "read"}


def test_a_codex_roles_network_is_off_or_an_allowlist_through_codexs_proxy(tmp_path):
    def network(**kw):
        argv = role_argv(tmp_path, {**CONTRACT, **kw})
        return profile_of(argv)["network"], flags(argv).get("features.network_proxy")
    assert network() == ({"enabled": False}, None)
    assert network(network=["pypi.org"]) == ({"enabled": True, "domains": {"pypi.org": "allow"}}, "true")
    assert network(loopback=True) == ({"enabled": True, "domains": {}, "allow_local_binding": True}, "true")


def test_a_codex_role_never_passes_sandbox_profile_or_the_bypass_and_keeps_the_plain_runs_flags(tmp_path):
    argv = role_argv(tmp_path, model="gpt-6-sol")
    plain = codex.command("gpt-6-sol", HOOK, tmp_path / "settings.json", cwd=str(tmp_path / "wt"))
    for banned in ("--sandbox", "-s", "--profile", "-p", "--dangerously-bypass-approvals-and-sandbox",
                   "--full-auto", "--yolo"):
        assert banned not in argv
    assert not any(a.startswith(("--sandbox=", "--profile=")) for a in argv)
    assert argv[-1] == "--dangerously-bypass-hook-trust"
    assert argv[:len(plain) - 2] == plain[:-2]  # model, update check, trusted folder and hooks exactly as a plain run
    assert plain[-1] == "--dangerously-bypass-approvals-and-sandbox"  # a plain run is unchanged


def test_a_codex_role_turns_off_every_mcp_server_in_one_table_and_apps_plugins_and_web_search(tmp_path, monkeypatch):
    home = tmp_path / "codex"
    home.mkdir()
    (home / "config.toml").write_text('model = "x"\n[mcp_servers.exa]\ncommand = "exa"\n'
                                      '[mcp_servers."a.b"]\ncommand = "ab"\n[mcp_servers."c d"]\ncommand = "cd"\n')
    monkeypatch.setenv("CODEX_HOME", str(home))
    argv = role_argv(tmp_path)
    for feature in ("plugins", "apps", "computer_use", "browser_use", "in_app_browser"):
        assert any(f == "--disable" and v == feature for f, v in zip(argv, argv[1:]))
    got = flags(argv)
    assert got["web_search"] == '"disabled"'
    assert [v for f, v in zip(argv, argv[1:]) if f == "-c" and v.startswith("mcp_servers")] == [
        f"mcp_servers={got['mcp_servers']}"]  # one flag, never a dotted key
    assert tomllib.loads(f"v = {got['mcp_servers']}")["v"] == {
        "exa": {"enabled": False}, "a.b": {"enabled": False}, "c d": {"enabled": False}}


def test_mcp_ids_none_without_a_config_skip_what_is_not_a_server_and_refuse_a_malformed_file(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "none"))
    assert codex.mcp_ids() == [] == codex.mcp_ids(codex.home())
    home = tmp_path / "codex"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))
    (home / "config.toml").write_text('mcp_servers = "x"\n')
    assert codex.mcp_ids() == []
    (home / "config.toml").write_text('[mcp_servers]\nodd = 1\n[mcp_servers.exa]\ncommand = "exa"\n')
    assert codex.mcp_ids() == ["exa"]
    (home / "config.toml").write_text("[mcp_servers\n")
    with pytest.raises(core.LaunchError, match="config.toml"):
        codex.mcp_ids()
    (home / "config.toml").write_bytes(b"\xff\xfe")
    with pytest.raises(core.LaunchError, match="config.toml"):
        codex.mcp_ids()


@pytest.mark.parametrize("make", [lambda p: p.mkdir(), lambda p: p.write_text("x"), lambda p: p.symlink_to("/nowhere")])
def test_a_codex_role_is_refused_in_a_worktree_that_ships_codex_settings(tmp_path, make):
    wt = tmp_path / "wt"
    wt.mkdir()
    make(wt / ".codex")
    with pytest.raises(core.LaunchError, match=r"\.codex.*Codex settings"):
        codex.write(HOOK, tmp_path / "settings.json", CONTRACT, cwd=str(wt))
    assert not (tmp_path / "settings.json").exists()


def test_a_codex_role_without_its_worktree_is_refused_and_a_plain_run_writes_nothing(tmp_path):
    with pytest.raises(core.LaunchError, match="worktree"):
        codex.write(HOOK, tmp_path / "s.json", CONTRACT)
    codex.write(HOOK, tmp_path / "s.json", None)
    codex.write(HOOK, tmp_path / "s.json", None, cwd=str(tmp_path))
    assert not (tmp_path / "s.json").exists()


PI_CONTRACT = {**CONTRACT, "prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
               "model": "openai/gpt-5.4-mini"}
OMP_MODEL = "openrouter/openai/gpt-5.4-nano"  # an API key in omp's store
OMP_LOGIN = "anthropic/claude-haiku-4-5"  # two logins (and a key) in omp's store
LATER, EARLIER = 4102444800000, 4102441200000  # expires, in milliseconds since the epoch as omp writes it: 2100


def own_home(tmp_path, monkeypatch):
    """A HOME beside the fake programs: TMPDIR may be under the real one (a shut-in muster role's is), which no role
    reads."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """pi, omp, node and srt on PATH under tmp_path. pi's store holds API keys and a login. omp's own store (what its
    export lists with no PI_CONFIG_DIR) holds API keys and a login; each session's store starts empty and gets what
    an import brings it. Every omp command is recorded as (argv[1:3], the store it ran on, timeout); every pi command is
    recorded the same way, and each callable in `renew` runs when pi renews a login."""
    folder = tmp_path / "bin"
    folder.mkdir()
    for name in ("pi", "omp", "srt", "node"):
        (folder / name).write_text("compiled\n" if name == "omp" else "#!/bin/sh\n")  # Homebrew's omp is a binary
        (folder / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:{os.environ['PATH']}")
    own_home(tmp_path, monkeypatch)
    store = tmp_path / "pi-store"
    store.mkdir()
    (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": "sk-test"},
                                                 "google": {"type": "api_key", "key": "sk-google"},
                                                 "anthropic": {"type": "oauth", "access": "a", "refresh": "r-pi", "expires": LATER, "accountId": "acct",
                                                               "enterpriseUrl": "ghe.example.com", "clientId": "client",
                                                               "scopes": ["x"], "dpopKey": {"d": "private"}},
                                                 "local": {"type": "api_key", "key": "!security find-generic-password"},
                                                 "groq": {"type": "api_key", "key": "GROQ_API_KEY"}}))
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store))
    monkeypatch.setitem(config.settings, "role_agent_domains", ["api.openai.com"])
    own = [{"provider": "openrouter", "credential": {"type": "api_key", "key": "sk-or-test", "source": "login"}},
           {"provider": "groq", "credential": {"type": "api_key", "key": "sk-groq"}},
           {"provider": "anthropic", "credential": {"type": "api_key", "key": "sk-ant"}},
           {"provider": "anthropic", "credential": {"type": "oauth", "access": "at-older", "refresh": "rt-older",
                                                    "expires": EARLIER}},
           {"provider": "anthropic", "credential": {  # the newest login, with fields that must never be carried
               "type": "oauth", "access": "at-anthropic", "refresh": "rt-anthropic", "expires": LATER,
               "email": "me@example.com", "refreshToken": "rt-anthropic", "refreshExpires": LATER,
               "nested": {"token": "rt-anthropic"}}}]
    sessions, calls, processes, renew = {}, [], [], []

    def fake_run(argv, env=None, timeout=300):
        if argv[0] == "ps":
            return "".join(f"{line}\n" for line in processes)
        on = omps_config_root(env)
        calls.append((argv[1:3], on, timeout))
        if argv[1:] == ["auth", "export"]:
            return json.dumps({"version": 1, "credentials": sessions.get(on, []) if on else own})
        if argv[1:2] == ["token"] and on is None:
            return "at-anthropic\n"  # printed by omp, never read by muster
        if argv[1:3] == ["auth", "import"] and on:
            assert env["PI_CODING_AGENT_DIR"] == f"{on}/agent", env
            sessions[on] = json.loads(Path(argv[3]).read_text())["credentials"]
            return "Imported 1 credential(s)\n"
        if argv[1:3] == ["auth", "print-bearer-token"] and on is None:
            assert argv[0] == str(folder / "pi") and argv[3:] == ["--provider", "anthropic", "--min-expiry", "60m"], argv
            for change in renew:
                change()
            return "a\n"  # printed by pi, never read by muster
        pytest.fail(f"unexpected command {argv} on store {on}")
    monkeypatch.setattr(core, "run", fake_run)
    return {"bin": folder, "calls": calls, "sessions": sessions, "own": own, "processes": processes,
            "renew": renew}


def omps_config_root(env):
    """The config root omp 19.3 makes of PI_CONFIG_DIR: path.join(os.homedir(), it), which puts even an absolute value
    under the home folder (measured). None when unset."""
    value = (env or {}).get("PI_CONFIG_DIR")
    return os.path.normpath(f"{Path.home()}/{value}") if value else None


def session(tmp_path, n=1):
    return tmp_path / "run" / f"settings-{n}.json"


def test_a_pi_role_runs_inside_srt_by_its_path_name_with_the_contracts_wall_plus_what_pi_needs(harness, tmp_path):
    settings = session(tmp_path)
    pi.write(HOOK, settings, PI_CONTRACT, cwd="/Users/me/wt")
    argv = pi.command("openai/gpt-5.4-mini", HOOK, settings, PI_CONTRACT["tools"])
    wall, exe, agent = settings.with_suffix(".srt.json"), str(harness["bin"] / "pi"), tmp_path / "run" / "pi-agent-1"
    assert argv == [str(harness["bin"] / "srt"), "--settings", str(wall), "--", exe, "-ne", "--no-mcp", "-ns", "-na",
                    "-e", str(agent / "pi_events.ts"), "--tools", "read,bash,edit,write,grep,find,ls",
                    "--model", "openai/gpt-5.4-mini"]
    assert json.loads(wall.read_text()) == {
        "network": {"allowedDomains": ["api.openai.com"], "deniedDomains": [], "allowLocalBinding": False,
                    "allowMachLookup": ["com.apple.SystemConfiguration.configd"]},
        "filesystem": {"denyRead": ["/Users/me", "/data"],
                       "allowRead": [*CONTRACT["reads"], str(agent), exe, str(tmp_path / "run" / "inbox-1")],
                       "allowWrite": [*CONTRACT["writes"], str(agent)], "denyWrite": ["/Users/me/wt/.git"]},
        "allowPty": True}


def pi_install(tmp_path, target):
    """A PATH folder holding node and a pi link to target; returns the folder."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    (folder / "node").write_text("#!/bin/sh\n")
    (folder / "node").chmod(0o755)
    (folder / "pi").unlink(missing_ok=True)
    (folder / "pi").symlink_to(target)
    target.chmod(0o755)
    return folder


def test_pis_read_grant_names_its_program_and_target_as_files_plus_its_package_or_managed_install(tmp_path, monkeypatch):
    own_home(tmp_path, monkeypatch)
    package = tmp_path / "lib" / "node_modules" / "pi-coding-agent"
    (package / "dist" / "bundle").mkdir(parents=True)
    (package / "package.json").write_text("{}")
    (package / "dist" / "bundle" / "cli.js").write_text("#!/usr/bin/env node\n")
    managed = tmp_path / "home" / ".pi" / "agent"
    (managed / "install").mkdir(parents=True)
    (managed / "bin").mkdir()
    (managed / "bin" / "pi").write_text("#!/bin/sh\n")
    for target, extra in ((package / "dist" / "bundle" / "cli.js", package), (managed / "bin" / "pi", managed / "install")):
        folder = pi_install(tmp_path, target)
        monkeypatch.setenv("PATH", str(folder))
        assert pi.harness("pi") == (str(folder / "pi"), [str(folder / "pi"), str(target), str(extra)])  # never folder


def test_a_package_folder_without_node_modules_in_its_path_is_not_granted(tmp_path, monkeypatch):
    own_home(tmp_path, monkeypatch)
    package = tmp_path / "opt" / "pi"
    package.mkdir(parents=True)
    (package / "package.json").write_text("{}")
    (package / "cli.js").write_text("#!/usr/bin/env node\n")
    folder = pi_install(tmp_path, package / "cli.js")
    monkeypatch.setenv("PATH", str(folder))
    assert pi.harness("pi")[1] == [str(folder / "pi"), str(package / "cli.js")]


@pytest.mark.parametrize("hidden", ["pi", "lib", "lib/node_modules/pi/secret"])
def test_a_read_path_that_is_or_holds_a_hidden_path_refuses_the_launch(tmp_path, monkeypatch, hidden):
    package = tmp_path / "lib" / "node_modules" / "pi"
    package.mkdir(parents=True)
    (package / "package.json").write_text("{}")
    (package / "cli.js").write_text("#!/usr/bin/env node\n")
    folder = pi_install(tmp_path, package / "cli.js")
    monkeypatch.setenv("PATH", str(folder))
    shown = folder / "pi" if hidden == "pi" else tmp_path / hidden
    monkeypatch.setattr(roles, "hidden", lambda: [str(shown)])
    if hidden == "lib":  # the hidden folder holds the grant: a grant inside a hidden folder is a re-open, allowed
        assert pi.harness("pi")[0] == str(folder / "pi")
        return
    with pytest.raises(core.LaunchError, match="a role must not read"):
        pi.harness("pi")


def test_a_pi_role_whose_node_is_hidden_is_refused_pointing_at_sandbox_reads(harness, tmp_path, monkeypatch):
    monkeypatch.setattr(roles, "hidden", lambda: [str(tmp_path)])
    with pytest.raises(core.LaunchError, match="sandbox_reads"):
        pi.harness("pi")
    monkeypatch.setitem(config.settings, "sandbox_reads", [str(harness["bin"])])
    assert pi.harness("pi")[0] == str(harness["bin"] / "pi")


@pytest.mark.parametrize("shebang", ["#!/usr/bin/env bun", "#!/bin/sh"])
def test_an_omp_that_is_a_script_is_refused_before_any_credential_command(harness, tmp_path, shebang):
    (harness["bin"] / "omp").write_text(shebang + "\n")
    with pytest.raises(core.LaunchError, match=r"compiled omp \(Homebrew\).*hoisted dependencies"):
        omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert harness["calls"] == [] and not (tmp_path / "run").exists()


def test_a_harness_path_with_a_space_is_refused(tmp_path, monkeypatch):
    folder = tmp_path / "my tools"
    folder.mkdir()
    (folder / "omp").write_text("#!/bin/sh\n")
    (folder / "omp").chmod(0o755)
    monkeypatch.setenv("PATH", str(folder))
    with pytest.raises(core.LaunchError, match="would not know"):
        pi.harness("omp", node=False)


@pytest.mark.parametrize("adapter, folder, model", [(pi, "pi-agent-1", "openai/x"), (omp, "omp-1", OMP_MODEL)])
def test_a_role_loads_its_own_sessions_copy_of_the_extension_which_forget_removes(harness, tmp_path, adapter, folder,
                                                                                  model):
    settings = session(tmp_path)
    adapter.write(HOOK, settings, {**PI_CONTRACT, "model": model})
    argv = adapter.command(model, HOOK, settings, PI_CONTRACT["tools"])
    copy = Path(argv[argv.index("-e") + 1])
    assert copy == tmp_path / "run" / folder / "pi_events.ts"
    assert copy.read_bytes() == pi.EXTENSION.read_bytes()
    reads = json.loads(settings.with_suffix(".srt.json").read_text())["filesystem"]["allowRead"]
    assert str(copy.parent) in reads and str(pi.EXTENSION) not in reads
    pi.forget(tmp_path / "run", settings)
    assert not copy.exists() and not copy.parent.exists()


@pytest.mark.parametrize("adapter, model", [(pi, "openai/x"), (omp, OMP_MODEL)])
def test_a_role_gets_a_read_only_inbox_and_a_writable_outbox(harness, tmp_path, adapter, model):
    settings = session(tmp_path)
    adapter.write(HOOK, settings, {**PI_CONTRACT, "model": model})
    run = tmp_path / "run"
    assert (run / "inbox-1").is_dir() and (run / "cache" / "outbox-1").is_dir()
    env = adapter.role_env(run / "cache", settings)
    assert f"MUSTER_INBOX={run / 'inbox-1'}" in env and f"MUSTER_OUTBOX={run / 'cache' / 'outbox-1'}" in env
    fs = json.loads(settings.with_suffix(".srt.json").read_text())["filesystem"]
    assert str(run / "inbox-1") in fs["allowRead"]
    assert not [p for p in fs["allowWrite"] if "inbox-1" in p]
    assert not [p for p in PI_CONTRACT["writes"] if "inbox-1" in p]


def test_each_session_gets_a_new_agent_dir_holding_only_its_providers_key_readable_by_its_owner(harness, tmp_path):
    for n in (1, 2):
        pi.write(HOOK, session(tmp_path, n), PI_CONTRACT)
    for n in (1, 2):
        auth = tmp_path / "run" / f"pi-agent-{n}" / "auth.json"
        assert json.loads(auth.read_text()) == {"openai": {"type": "api_key", "key": "sk-test"}}
        assert auth.stat().st_mode & 0o777 == 0o600 and auth.parent.stat().st_mode & 0o777 == 0o700


def test_a_retried_start_of_a_session_replaces_what_its_agent_left_in_its_dir(harness, tmp_path):
    agent = tmp_path / "run" / "pi-agent-1"
    (agent / "extensions").mkdir(parents=True)
    (agent / "extensions" / "x.ts").write_text("poison")
    pi.write(HOOK, session(tmp_path), PI_CONTRACT)
    assert sorted(p.name for p in agent.iterdir()) == ["auth.json", "pi_events.ts"]


def test_a_pi_start_that_fails_after_the_key_is_written_leaves_no_agent_dir(harness, tmp_path, monkeypatch):
    def failing(*args):
        assert (tmp_path / "run" / "pi-agent-1" / "auth.json").exists()
        raise core.LaunchError("srt is not on PATH")
    monkeypatch.setattr(pi, "save_role", failing)
    with pytest.raises(core.LaunchError, match="srt is not on PATH"):
        pi.write(HOOK, session(tmp_path), PI_CONTRACT)
    assert not (tmp_path / "run" / "pi-agent-1").exists()


@pytest.mark.parametrize("model, match", [("", "provider/model"), ("gpt-5.4-mini", "provider/model"),
                                          ("mistral/large", "no login or API key for mistral"),
                                          ("local/qwen", "no login or API key for local"),
                                          ("groq/llama", "no login or API key for groq")])
def test_a_pi_role_without_a_provider_or_its_api_key_is_refused_and_no_key_is_written(harness, tmp_path, model, match):
    with pytest.raises(core.LaunchError, match=match):
        pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": model})
    assert not (tmp_path / "run" / "pi-agent-1").exists()


def pi_login(tmp_path, **changes):
    """Changes the anthropic login in pi's own store; a None value removes that field."""
    path = tmp_path / "pi-store" / "auth.json"
    data = json.loads(path.read_text())
    data["anthropic"] = {k: v for k, v in {**data["anthropic"], **changes}.items() if v is not None}
    path.write_text(json.dumps(data))


def test_a_pi_role_on_a_pi_login_gets_the_renewed_access_token_and_never_the_refresh_token(harness, tmp_path):
    harness["renew"].append(lambda: pi_login(tmp_path, access="a-renewed"))
    pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    auth = tmp_path / "run" / "pi-agent-1" / "auth.json"
    assert json.loads(auth.read_text()) == {"anthropic": {
        "type": "oauth", "access": "a-renewed", "expires": LATER, "accountId": "acct",
        "enterpriseUrl": "ghe.example.com", "refresh": ""}}
    assert auth.stat().st_mode & 0o777 == 0o600
    assert harness["calls"] == [(["auth", "print-bearer-token"], None, pi.PI_TIMEOUT)]
    for file in (tmp_path / "run").rglob("*"):
        assert not file.is_file() or "r-pi" not in file.read_text(errors="replace")
    assert json.loads((tmp_path / "pi-store" / "auth.json").read_text())["anthropic"]["refresh"] == "r-pi"


@pytest.mark.parametrize("renewed, match", [
    ({"expires": int((time.time() + 1800) * 1000)}, "runs out in less than 60 minutes.*pi auth login anthropic"),
    ({"expires": None}, "runs out in less than 60 minutes"),
    ({"expires": True}, "runs out in less than 60 minutes"),
    ({"type": "api_key", "key": "sk-new"}, "no longer holds the anthropic login"),
    ({"type": "api_key", "key": "!security find-generic-password"}, "no longer holds the anthropic login"),
    ({"access": None}, "has no access token"), ({"access": 5}, "has no access token"),
    ({"accountId": "x-r-pi-x"}, "would carry its refresh token"),
])
def test_a_pi_login_that_cannot_be_carried_is_refused_and_no_agent_dir_is_made(harness, tmp_path, renewed, match):
    harness["renew"].append(lambda: pi_login(tmp_path, **renewed))
    with pytest.raises(core.LaunchError, match=match):
        pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert not (tmp_path / "run" / "pi-agent-1").exists()


@pytest.mark.parametrize("line, status", [("pi auth print-bearer-token: exit 1\nError: r-pi a-secret", "exit 1"),
                                          ("pi auth print-bearer-token: no answer in 30 s", "no answer in 30 s")])
def test_a_failed_pi_renewal_names_only_its_status_and_leaves_no_agent_dir(harness, tmp_path, line, status):
    def failing():
        raise core.CommandError(line, stdout="a-secret", stderr="Error: r-pi a-secret")
    harness["renew"].append(failing)
    with pytest.raises(core.LaunchError) as refused:
        pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    said = str(refused.value)
    assert f"pi auth print-bearer-token failed ({status})" in said and "pi auth login anthropic" in said
    assert "r-pi" not in said and "a-secret" not in said
    assert not (tmp_path / "run" / "pi-agent-1").exists()


def test_a_pi_login_is_renewed_and_checked_before_any_card_and_nothing_is_kept(harness, tmp_path):
    assert pi.check_role([OMP_LOGIN, PI_CONTRACT["model"]], None, None) is None
    assert harness["calls"] == [(["auth", "print-bearer-token"], None, pi.PI_TIMEOUT)]
    harness["renew"].append(lambda: pi_login(tmp_path, expires=None))
    with pytest.raises(core.LaunchError, match="runs out in less than 60 minutes"):
        pi.check_role([OMP_LOGIN], None, None)
    assert not (tmp_path / "run").exists()


def test_a_retried_start_on_a_pi_login_renews_again_and_replaces_the_sessions_entry(harness, tmp_path):
    pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    harness["renew"].append(lambda: pi_login(tmp_path, access="a-second"))
    pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    auth = json.loads((tmp_path / "run" / "pi-agent-1" / "auth.json").read_text())
    assert auth["anthropic"]["access"] == "a-second" and len(harness["calls"]) == 2


def test_a_pi_role_on_an_api_key_runs_no_pi_command(harness, tmp_path):
    pi.write(HOOK, session(tmp_path), PI_CONTRACT)
    assert harness["calls"] == []


@pytest.mark.parametrize("adapter", [pi, omp])
def test_a_pi_or_omp_role_with_no_agent_domains_is_refused_before_any_credential_is_read_or_written(
        harness, tmp_path, monkeypatch, adapter):
    monkeypatch.setitem(config.settings, "role_agent_domains", [])
    with pytest.raises(core.LaunchError, match="role_agent_domains"):
        adapter.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_MODEL})
    assert not (tmp_path / "run").exists() and harness["calls"] == []


@pytest.mark.parametrize("prompt, pi_tools, omp_tools", [
    ("role-coder", "read,bash,edit,write,grep,find,ls", "read,bash,edit,write,grep,glob"),
    ("role-planner", "read,bash,edit,write,grep,find,ls", "read,bash,edit,write,grep,glob"),
    ("role-debugger", "read,bash,write,grep,find,ls", "read,bash,write,grep,glob"),
    ("role-reviewer", "read,bash,write,grep,find,ls", "read,bash,write,grep,glob"),
    ("role-orchestrator", "read,bash,write,grep,find,ls", "read,bash,write,grep,glob"),
])
def test_a_coder_and_a_planner_get_an_edit_tool_on_pi_and_omp(harness, tmp_path, prompt, pi_tools, omp_tools):
    for adapter, want, model in ((pi, pi_tools, "openai/x"), (omp, omp_tools, "openrouter/x")):
        settings = tmp_path / adapter.NAME / "settings-1.json"
        adapter.write(HOOK, settings, {**PI_CONTRACT, "prompt": prompt, "model": model})
        argv = adapter.command(model, HOOK, settings, PI_CONTRACT["tools"])
        assert argv[argv.index("--tools") + 1] == want


def test_an_omp_role_on_an_api_key_copies_the_walls_proxy_and_imports_only_that_key_into_its_own_store(harness, tmp_path):
    from muster import multiplexers

    settings = session(tmp_path)
    omp.write(HOOK, settings, {**PI_CONTRACT, "model": OMP_MODEL})
    argv = omp.command(OMP_MODEL, HOOK, settings, PI_CONTRACT["tools"])
    assert argv[3:9] == ["--", "/bin/sh", "-c", multiplexers.SH_WRAPPER, str(harness["bin"] / "omp"), "--no-extensions"]
    assert "--auto-approve" in argv and multiplexers.runs(argv, "omp")
    root = tmp_path / "run" / "omp-1"
    assert harness["calls"] == [(["auth", "export"], None, omp.OMP_TIMEOUT),
                                (["auth", "export"], str(root), omp.OMP_TIMEOUT),
                                (["auth", "import"], str(root), omp.OMP_TIMEOUT)]
    assert harness["sessions"] == {str(root): [{"provider": "openrouter",
                                                "credential": {"type": "api_key", "key": "sk-or-test"}}]}
    assert sorted(p.name for p in (root / "agent").iterdir()) == ["config.yml"]  # no .env, no import file left
    assert not (root / "import.json").exists()
    assert (root / "agent" / "config.yml").read_text() == omp.CONFIG and "enableProjectConfig: false" in omp.CONFIG
    wall = json.loads(settings.with_suffix(".srt.json").read_text())
    assert str(root) in wall["filesystem"]["allowWrite"]
    assert str(Path.home() / ".omp" / "natives") in wall["filesystem"]["allowRead"]


def test_an_omp_role_on_a_login_gets_only_the_newest_allow_listed_login_and_never_a_refresh_token(harness, tmp_path):
    omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    root = tmp_path / "run" / "omp-1"
    assert harness["calls"] == [(["auth", "export"], None, omp.OMP_TIMEOUT),  # which credential the provider has
                                (["token", "anthropic"], None, omp.OMP_TIMEOUT),  # omp renews it in the user's store
                                (["auth", "export"], None, omp.OMP_TIMEOUT),  # the renewed access token
                                (["auth", "export"], str(root), omp.OMP_TIMEOUT),  # the session's store is empty
                                (["auth", "import"], str(root), omp.OMP_TIMEOUT)]
    assert harness["sessions"] == {str(root): [{"provider": "anthropic", "credential": {  # not refreshToken, not nested
        "type": "oauth", "access": "at-anthropic", "expires": LATER, "email": "me@example.com", "refresh": ""}}]}
    assert not (root / "import.json").exists()
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and "rt-anthropic" in p.read_text(errors="replace")]


def test_a_login_whose_refresh_token_would_reach_the_file_through_an_allowed_field_is_refused(harness, tmp_path):
    harness["own"][-1]["credential"]["scope"] = "user:inference rt-anthropic"
    with pytest.raises(core.LaunchError, match="refresh token"):
        omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert not [call for call in harness["calls"] if call[0] == ["auth", "import"]]
    assert not (tmp_path / "run" / "omp-1").exists()


def test_a_login_with_less_than_ten_minutes_left_is_refused_telling_the_person_to_log_in_again(harness, tmp_path):
    soon = int(time.time() * 1000) + 5 * 60 * 1000
    for entry in harness["own"]:
        if entry["credential"]["type"] == "oauth":
            entry["credential"]["expires"] = soon
    with pytest.raises(core.LaunchError, match="run omp and log in to anthropic again"):
        omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert harness["sessions"] == {} and not (tmp_path / "run" / "omp-1").exists()


def test_the_import_runs_only_on_the_sessions_own_store_and_never_into_one_that_holds_credentials(harness, tmp_path):
    root = tmp_path / "run" / "omp-1"
    assert omps_config_root(omp.session_env(root)) == str(root)  # never $HOME/<the absolute path>
    assert omp.session_env(root)["PI_CODING_AGENT_DIR"] == str(root / "agent")
    harness["sessions"][str(root)] = [{"provider": "x", "credential": {"type": "api_key", "key": "k"}}]
    with pytest.raises(core.LaunchError, match="already holds omp credentials"):
        omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert not [call for call in harness["calls"] if call[0] == ["auth", "import"]]
    assert not root.exists()  # the whole session folder goes on a failure


def test_an_omp_role_with_no_login_or_api_key_for_its_provider_is_refused_naming_omps_login(harness, tmp_path):
    with pytest.raises(core.LaunchError, match=r"no login or API key for mistral.*omp's /login"):
        omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": "mistral/large"})
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("step, model", [(["token"], OMP_LOGIN), (["auth", "import"], OMP_LOGIN),
                                         (["auth", "import"], OMP_MODEL)])
def test_a_failing_omp_command_names_only_its_status_and_leaves_no_session_folder(harness, tmp_path, monkeypatch,
                                                                                  step, model):
    recorded = core.run

    def failing(argv, env=None, timeout=300):
        if argv[1:1 + len(step)] == step:
            raise core.CommandError(f"{' '.join(argv[:3])}: exit 3\nbad entry {{\"access\": \"at-anthropic\"}} sk-or-test")
        return recorded(argv, env=env, timeout=timeout)
    monkeypatch.setattr(core, "run", failing)
    with pytest.raises(core.LaunchError) as refused:
        omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": model})
    said = str(refused.value)
    assert said.startswith(f"omp {' '.join(step)}") and "failed (exit 3)" in said
    assert "at-anthropic" not in said and "sk-or-test" not in said
    assert not (tmp_path / "run" / "omp-1").exists() and harness["sessions"] == {}


@pytest.mark.parametrize("failure, match", [(core.CommandError("omp auth export: no answer in 20 s"),
                                             r"omp auth export failed \(no answer in 20 s\)"),
                                            ("not json sk-or-test", "omp auth export printed no export"),
                                            ('{"credentials": 7}', "omp auth export printed no export")])
def test_an_omp_export_that_fails_is_a_launch_error_naming_it_and_nothing_it_printed(harness, monkeypatch, failure, match):
    def fake_run(argv, env=None, timeout=300):
        if isinstance(failure, Exception):
            raise failure
        return failure
    monkeypatch.setattr(core, "run", fake_run)
    with pytest.raises(core.LaunchError, match=match) as refused:
        omp.credentials()
    assert "sk-or-test" not in str(refused.value)


@pytest.mark.skipif(node_strips_types() is None, reason="node is missing or too old to strip types")
@pytest.mark.parametrize("agent", ["pi", "omp"])
def test_in_a_walled_role_the_extension_writes_one_event_file_per_event_and_never_runs_the_hook(agent, tmp_path):
    out, events_dir = tmp_path / "out.txt", tmp_path / "cache" / "events"
    hook = tmp_path / "hook.sh"
    hook.write_text('#!/bin/sh\necho ran >> "$OUT"\n')
    hook.chmod(0o755)
    (tmp_path / "driver.mjs").write_text(DRIVER)
    subprocess.run([node_strips_types(), "--experimental-strip-types", str(tmp_path / "driver.mjs"), str(pi.EXTENSION),
                    str(tmp_path)], check=True, timeout=60, capture_output=True,
                   env={**os.environ, "MUSTER_HOOK": str(hook), "MUSTER_AGENT": agent, "OUT": str(out),
                        "MUSTER_EVENTS": str(events_dir)})
    assert not out.exists()
    names = sorted(p.name for p in events_dir.iterdir())
    assert all(re.fullmatch(r"[0-9]{21}-(prompt|stop|session-end)", n) for n in names)  # no dot-name left behind
    assert {n.split("-", 1)[1] for n in names} == {"prompt", "stop", "session-end"}
    prompts = [json.loads((events_dir / n).read_text()) for n in names if n.endswith("-prompt")]
    assert any(p.get("hook_event_name") == "UserPromptSubmit" and isinstance(p.get("prompt"), str) for p in prompts)


@pytest.mark.skipif(node_strips_types() is None, reason="node is missing or too old to strip types")
@pytest.mark.parametrize("hook, stamped", [("hook.sh --orchestrator", True), ("hook.sh", None)])
def test_the_extension_stamps_the_orchestrators_session_end_file_from_its_hook_command(hook, stamped, tmp_path):
    """Issue 174: a walled orchestrator's hook command names it (--orchestrator); its event file must carry that."""
    events_dir = tmp_path / "cache" / "events"
    (tmp_path / "driver.mjs").write_text(DRIVER)
    subprocess.run([node_strips_types(), "--experimental-strip-types", str(tmp_path / "driver.mjs"), str(pi.EXTENSION),
                    str(tmp_path)], check=True, timeout=60, capture_output=True,
                   env={**os.environ, "MUSTER_HOOK": hook, "MUSTER_AGENT": "pi", "MUSTER_EVENTS": str(events_dir)})
    [end] = [json.loads(p.read_text()) for p in events_dir.iterdir() if p.name.endswith("-session-end")][:1]
    assert end.get("orchestrator") is stamped


@pytest.mark.parametrize("adapter, folder", [(pi, "pi-agent-1"), (omp, "omp-1"), (pi, "cache"), (pi, "cache/tmp")])
def test_a_pi_or_omp_role_whose_agent_dir_or_writable_path_is_a_link_is_refused_and_nothing_is_written_there(
        harness, tmp_path, adapter, folder):
    run_dir, target = tmp_path / "run", tmp_path / "users-own-agent-dir"
    target.mkdir()
    (run_dir / folder).parent.mkdir(parents=True, exist_ok=True)
    (run_dir / folder).symlink_to(target)
    contract = {**PI_CONTRACT, "model": "openai/x" if adapter is pi else OMP_MODEL,
                "writes": [str(tmp_path / "wt"), str(run_dir / "cache")]}
    with pytest.raises(core.LaunchError, match="is a link"):
        adapter.write(HOOK, run_dir / "settings-1.json", contract)
    assert list(target.iterdir()) == []


def test_forget_removes_a_sessions_agent_dir_or_every_one_of_the_run(harness, tmp_path):
    for n in (1, 2):
        pi.write(HOOK, session(tmp_path, n), PI_CONTRACT)
    omp.write(HOOK, session(tmp_path, 3), {**PI_CONTRACT, "model": OMP_MODEL})
    pi.forget(tmp_path / "run", session(tmp_path, 1))
    assert not (tmp_path / "run" / "pi-agent-1").exists() and (tmp_path / "run" / "pi-agent-2").exists()
    pi.forget(tmp_path / "run")
    assert not (tmp_path / "run" / "pi-agent-2").exists() and not (tmp_path / "run" / "omp-3").exists()


def test_a_sessions_omp_commands_drop_the_callers_profile_which_would_move_the_import_out_of_the_session(
        tmp_path, monkeypatch):
    monkeypatch.setenv("OMP_PROFILE", "work")
    monkeypatch.setenv("PI_PROFILE", "work")
    assert not {"OMP_PROFILE", "PI_PROFILE"} & omp.session_env(tmp_path / "omp-1").keys()


@pytest.mark.parametrize("left, forced", [(5 * 60, ["--force-refresh"]), (3600, [])])
def test_a_login_inside_the_ten_minutes_is_force_renewed_and_one_with_longer_left_is_not(
        harness, tmp_path, monkeypatch, left, forced):
    login = harness["own"][-1]["credential"]
    harness["own"][:] = [harness["own"][-1]]
    login["expires"] = int(time.time() + left) * 1000
    recorded, tokens = core.run, []

    def renewing(argv, env=None, timeout=300):
        if argv[1] == "token":
            tokens.append(argv[1:])
            if "--force-refresh" in argv:  # without it omp hands back a login that is still valid, unchanged
                login["expires"] = LATER
        return recorded(argv, env=env, timeout=timeout)
    monkeypatch.setattr(core, "run", renewing)
    omp.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert tokens == [["token", "anthropic", *forced]]
    assert harness["sessions"][str(tmp_path / "run" / "omp-1")][0]["credential"]["access"] == "at-anthropic"


@pytest.mark.parametrize("key, env, usable", [
    ("$OPENAI_API_KEY", None, False), ("${OPENAI_API_KEY}", None, False), ("sk-$suffix", None, False),
    ("$openai_key", {"other": "x"}, False), ("$A-${B}", {"A": "a"}, False),
    ("$OPENAI_API_KEY", {"OPENAI_API_KEY": "sk-own"}, True), ("${A}$B", {"A": "a", "B": "b"}, True),
    ("sk-$$literal", None, True), ("sk-$!literal", None, True), ("sk-ends-in-$", None, True),
])
def test_a_pi_key_that_reads_a_variable_counts_only_when_its_own_entry_defines_it(harness, tmp_path, key, env, usable):
    entry = {"type": "api_key", "key": key, **({"env": env} if env else {})}
    (tmp_path / "pi-store" / "auth.json").write_text(json.dumps({"openai": entry}))
    assert pi.credentials() == ({"openai": entry} if usable else {})


@pytest.mark.parametrize("adapter, model", [(pi, "openai/x"), (omp, OMP_MODEL)])
def test_a_retried_start_leaves_alone_the_directory_of_a_session_whose_agent_still_runs(harness, tmp_path, adapter,
                                                                                       model):
    settings, contract = session(tmp_path), {**PI_CONTRACT, "model": model}
    adapter.write(HOOK, settings, contract)
    store = adapter.agent_dir(settings) / "agent.db"
    store.write_text("open")
    wall = settings.with_suffix(".srt.json")
    harness["processes"].append(f"node /opt/bin/srt --settings {wall} -- /opt/bin/{adapter.NAME} -e x.ts")
    launch, read = settings.read_text(), len(harness["calls"])
    adapter.write(HOOK, settings, contract)
    assert store.read_text() == "open" and settings.read_text() == launch
    assert len(harness["calls"]) == read  # no credential read, renewed or imported again


@pytest.mark.parametrize("adapter, model", [(pi, "openai/x"), (omp, OMP_MODEL)])
def test_another_sessions_running_agent_does_not_keep_a_dead_sessions_directory(harness, tmp_path, adapter, model):
    settings, contract = session(tmp_path), {**PI_CONTRACT, "model": model}
    adapter.write(HOOK, settings, contract)
    stale = adapter.agent_dir(settings) / "stale"
    stale.write_text("x")
    other = session(tmp_path, 2).with_suffix(".srt.json")
    harness["processes"].append(f"node /opt/bin/srt --settings {other} -- /opt/bin/{adapter.NAME}")
    harness["sessions"].clear()  # the fake's stores do not go with their folders, as agent.db does
    adapter.write(HOOK, settings, contract)
    assert not stale.exists()


def test_each_adapter_gives_its_role_env(tmp_path):
    cache = tmp_path / "cache"
    settings = tmp_path / "settings-4.json"
    assert claude.role_env(cache, settings) == [
        f"MUSTER_INBOX={tmp_path / 'inbox-4'}", f"MUSTER_OUTBOX={tmp_path / 'outbox-4'}"]
    assert codex.role_env(cache, settings, "/h") == [f"TMPDIR={cache / 'tmp'}", "CODEX_HOME=/h"]
    assert pi.role_env(cache, settings) == [
        f"TMPDIR={cache / 'tmp'}", f"CLAUDE_CODE_TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}",
        f"PI_CODING_AGENT_DIR={pi.agent_dir(settings)}", "PI_OFFLINE=1", "PI_SKIP_VERSION_CHECK=1",
        f"MUSTER_INBOX={tmp_path / 'inbox-4'}", f"MUSTER_OUTBOX={tmp_path / 'cache' / 'outbox-4'}"]
    assert omp.role_env(cache, settings) == [
        f"TMPDIR={cache / 'tmp'}", f"CLAUDE_CODE_TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}",
        f"PI_CONFIG_DIR={omp.config_dir(omp.agent_dir(settings))}",
        f"PI_CODING_AGENT_DIR={omp.agent_dir(settings) / 'agent'}", "OMP_AUTH_ENCRYPT=false",
        f"MUSTER_INBOX={tmp_path / 'inbox-4'}", f"MUSTER_OUTBOX={tmp_path / 'cache' / 'outbox-4'}"]


def test_each_adapter_states_its_role_checks(tmp_path):
    assert [core.adapter(k).PROVIDER_MODELS for k in config.KINDS] == [False, False, True, True]
    assert claude.check_role({"opus"}, tmp_path, "main") is None


def test_only_claude_has_own_model_names_an_env_file_and_a_lost_line():
    assert [core.adapter(k).OWN_MODEL_NAMES for k in config.KINDS] == [True, False, False, False]
    assert [core.adapter(k).ENV_FILE for k in config.KINDS] == [True, False, False, False]
    assert [core.adapter(k).LOST is None for k in config.KINDS] == [False, True, True, True]


def test_each_adapter_states_its_multiplexers_and_events(monkeypatch):
    adapters = [core.adapter(k) for k in config.KINDS]
    assert [a.ROLE_MULTIPLEXERS for a in adapters] == [None, None, ("herdr-core", "orca", "herdr"), ("herdr-core", "orca", "herdr")]
    assert [a.EVENT_FILES for a in adapters] == [False, False, True, True]
    for multiplexer in ("herdr", "orca", "herdr-core"):
        monkeypatch.setitem(config.settings, "multiplexer", multiplexer)
        assert roles.multiplexer_refusal("claude") is None
        assert roles.multiplexer_refusal("pi") is None
        assert roles.multiplexer_refusal("omp") is None


def test_only_pi_and_omp_sessions_carry_a_credential():
    assert [core.adapter(k).SESSION_CREDENTIAL for k in config.KINDS] == [False, False, True, True]


def test_omp_staged_import_and_role_disable_auto_encryption_without_changing_operator_setting(
        harness, tmp_path, monkeypatch):
    monkeypatch.setenv("OMP_AUTH_ENCRYPT", "true")
    recorded = core.run

    def check(argv, env=None, timeout=300):
        if env is None:
            assert os.environ["OMP_AUTH_ENCRYPT"] == "true"
        else:
            assert env.get("OMP_AUTH_ENCRYPT") == "false"
        return recorded(argv, env=env, timeout=timeout)

    monkeypatch.setattr(core, "run", check)
    settings = session(tmp_path)
    omp.write(HOOK, settings, {**PI_CONTRACT, "model": OMP_LOGIN})
    assert "OMP_AUTH_ENCRYPT=false" in omp.role_env(tmp_path / "cache", settings)
    assert os.environ["OMP_AUTH_ENCRYPT"] == "true"
