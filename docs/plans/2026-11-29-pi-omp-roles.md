# Plan: pi and omp roles (agent kinds, PR 3)

**Goal:** a role that is shut in (`--role`, `--plan`, `--design`, `--bug`) runs on pi and omp on herdr-core. The harness starts whole inside `srt` with the role's contract (`roles.resolve`), on a new agent directory per session that holds only the one credential its model's provider needs, with a tool list per role. For omp that credential is a login's short-lived access token with no refresh token, or an API key; for pi an API key. Its hook events still reach `muster hook`'s code: the extension writes each one as a file in the run's cache, and muster feeds those files through that code outside the lock. The refusal in `adhoc.launch_run` is lifted for herdr-core, and kept with its own message for the herdr TUI host and for Orca.

**Design:** `docs/decisions/2026-11-29-agent-kinds.md`

The design's point 5 "pi, omp", "Cut and why" and Deviations (the PR 2 lines) apply. The approver's rulings for PR 3 are at the end of this plan; the human's decision of 2026-11-30 on logins (below, "Credentials") replaces the design's "API keys only". Where a measurement changed a detail, the task says so and Task 4 records it as a deviation.

**Branch:** `feat/pi-omp-shut-in`, from `main`.

**Already on `main`** (pull request #147, the old plan's Task 1): `role_agent_domains` in `engine/muster/config.py` (default empty, list of bare domains, a `*` entry is a ConfigError) and `engine/plugin.yaml`; `reviewer_model` accepts a `provider/model` name; `engine/muster/hosts/__init__.py` has `SH_WRAPPER` and `wrapped(rest, kind)`, so `hosts.runs` knows omp's role line (`srt … -- /bin/sh -c 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"' <omp path> …`). Tests: `engine/tests/test_config.py`, `engine/tests/test_herdr_core.py`. Nothing below changes them.

**Whole-feature verify:** run the whole engine suite from the worktree root with `bash scripts/test-engine.sh -q` once the last task is done; it passes. Each task names its own test files.

Paths: source, tests and prompts are under `engine/` (`engine/muster/pi.py`, `engine/tests/test_kinds.py`). Test commands run from the worktree root as `bash scripts/test-engine.sh -q <files relative to engine/>` (never pytest from the root). The manual is `docs/muster/`; decisions, learnings and review lenses are `docs/decisions/`, `docs/learnings.md` and `docs/review-lenses.md` at the root. Engine rules: `engine/AGENTS.md`. Followed: `docs/learnings.md` (muster: role-contracts; omp-show: "`pi -p` and `omp -p` can hang on an open stdin"), `docs/decisions/2026-11-29-agent-kinds.md`.

## How the hard parts are answered

**Decision 8: the hook events stay, and only their delivery moves outside the lock.** `muster hook --card <card> <event>` (`adhoc.hook`, adhoc.py:774-832) cannot run inside srt. The program (`~/.local/bin/muster`, the Hermes venv, or the checkout's `.venv`), `run.json`, the outbox and the board are all under paths `roles.hidden()` hides (measured: exit 126 "Operation not permitted", item 13). So under a role the pane has `MUSTER_EVENTS=<run>/cache/events`. The extension writes each event there as one file, instead of running the hook. The file is named `<21-digit counter>-<prompt|stop|session-end>` and holds the JSON payload it would have piped to `muster hook`. It is written under a dot-name, then renamed. Every role already writes `{cache}` (roles.py:14-69), so the lock gains nothing.

Outside the lock one function, `events.drain(directory)` (Task 2), lists that folder in name order. It feeds each file through the same code `muster hook` runs: `adhoc.hook`'s body, split out as `adhoc.handle(card, event, stream)` and called in process. It deletes each file as it takes it. It is called in two places:
- (a) at the start of every flush pass over a run (`runs.flush`, runs.py:262-302, before `drain(card)`, `pipeline.advance` and `adhoc.reconcile`);
- (b) inside every wait that polls prompt evidence: `launcher.seen` and `launcher.other_prompt_since` (launcher.py:193-209). They sit under `launcher.delivered` (the launch's own wait, launcher.py:406-417) and under `decisions._type_design`, `reconcile`, `type_prompt` and `_recover` (decisions.py:847, 854, 1222, 1238, 1254, 1320). Not in `launcher.seen_at`: `progress.state` reads it for the status message (progress.py:226), and that module acts on nothing.

No new process, socket or state besides the files. Cut test, next to the function: without it a pi or omp role that is shut in has no prompt evidence, no stop and no session end. The reviews' three p1s on the old design all came from having none: a send-back never confirmed, a wait card never closed, and a stop taken from host idle. Each is fixed by the real event arriving. The host's gone-agent check (`adhoc.reconcile`) stays, as for every run.

The folder is the agent's to write, so the drain treats every file as hostile. Task 2 lists the checks, and states for each consumer what a forged event can cause. No consumer reached from `adhoc.handle` uses a payload field as a path or command: `cwd` is read only by `events.hook`'s issue-run branch (events.py:495, 507), which a `--card` hook never reaches. Even so, the drain rebuilds the payload from a whitelist, so `cwd`, `transcript_path`, `session_id`, `tool_input` and anything else never reach that code.

**Decision 7: by-path stays.** pi is a `#!/usr/bin/env node` script (the brew bundle and the managed release bin both, measured). Putting the worktree's `node_modules/.bin` first on the srt-wrapped process's `PATH` would let a repository's `node_modules/.bin/node` run pi itself, which decision 7 forbids. The wrapped program is the PATH-found path whose basename is the kind, with no `realpath` in argv, so `hosts.runs` still recognises it. On this machine `/opt/homebrew/bin/pi` resolves to `…/dist/bundle/cli.js`, which `hosts.runs` would not recognise. The read grant names the found program and its resolved target as files, never their folder (here `~/.local/bin`, which holds other programs), plus the package folder only when its path has a `node_modules` component; a read path that is, or holds, a hidden path refuses the launch. `prompts/role-tool-paths.md` (`adhoc.role_footer`, adhoc.py:277-285) keeps telling the agent to run the worktree's tools by path.

**Credentials (decided by the human on 2026-11-30; measured that day with omp 19.3.0, one shut-in turn per provider under srt, each answered).** Only the credential of the model's provider goes in, and only into the session's own agent directory.
- **omp: one path for a login and an API key.** Outside the lock, at each session start, muster builds one entry for the model's provider and imports it into the session's own store (`agent.db` in the session's agent directory) with `omp auth import <file>`, run with `PI_CONFIG_DIR=<session root>` and `PI_CODING_AGENT_DIR=<session root>/agent`; the 0600 file is written in the session's folder and removed in a `finally`. The omp inside the lock reads the credential from its own session store.
  - **A login** (type `"oauth"` in `omp auth export`): muster first runs `omp token <provider>` and discards its output (omp renews the access token in the user's own store when it has run out), then exports again and takes the provider's login with the latest `expires`. Less than 10 minutes left refuses the start, telling the person to run `omp` and log in again. The entry is built from an allow-list of fields (`type`, `access`, `expires`, `accountId`, `email`, `orgId`, `orgName`, `scope`, `authorizedAt`, `projectId`, `enterpriseUrl`, each only when present) plus `"refresh": ""`, never copied; if the original's refresh token appears anywhere in what would be written, the start is refused. Measured: anthropic (`api.anthropic.com`), cursor (`api2.cursor.sh`) and openai-codex (`chatgpt.com`), with no `auth.encrypt` setting; the user's real store kept all three refresh tokens. Token lifetimes seen: anthropic 8 h, openai-codex about 9 days, cursor about 59 days.
  - **An API key:** the entry is `{"type": "api_key", "key": <key>}` and nothing else. Measured: an openrouter key imported this way answered a shut-in turn (item 18).
  - With no credential in the session store the turn stops with "No API key found for <provider>".
  - Safety rules, in the code and tested: the import is only ever run with both variables set to the session's folders (run against the user's own store it would overwrite the real login with one that has no refresh token); before the import, the session store's own export must list no credentials, else the start is refused. Muster never writes the refresh token anywhere. An error from `omp token`, `omp auth export` or `omp auth import` names the command and its exit status only, never omp's output (an import error could echo the token, and `core.SECRET` masks only GitHub's shapes). Any failure after the session folder exists removes the whole folder.
  - Cut test, next to the code: without it a person whose omp holds only logins cannot hand off to omp at all. What goes inside the lock is an access token that expires, and no refresh token.
  - A turn that outlives its token fails that turn. Nothing refreshes it (said once in `docs/muster/setup.md`).
- **omp picks by the model's provider:** its login if the store has one, else its API key, else the start is refused with a message naming the provider and omp's `/login`.
- **pi:** a literal API key of pi's `auth.json`. A pi login (type `"oauth"` there) is not measured (this machine has none), and pi has no command that refreshes one outside the lock, so it is refused with its own message: a pi login is not carried yet, naming where that is tracked (the module constant `pi.PI_LOGIN_ISSUE`, https://github.com/jasonrr/forge/issues/146).

**What a measurement changed from the decision text.** These are recorded as a deviation in Task 4.
- omp needs `allowPty` too. Without it, omp's TUI shows the typed brief as raw `^[[200~…` and never starts the turn (hc `started: false`).
- omp's own stored credentials are encrypted with a Keychain key (service `sh.omp.agent`) that an omp inside the lock cannot reach, so the user's store is never opened inside it. The session's own new store, made by `omp auth import` outside the lock, is readable inside it (measured, items 17 and 18).
- A new omp config root opens a setup wizard that hc reports as `idle`. The session's `config.yml` sets `startup.setupWizard: false` and `startup.checkUpdate: false`. omp loads its native addon from `~/.omp/natives`, so that folder is re-opened for reading.
- omp runs a worktree's `.omp/mcp.json` and `.claude/mcp.json` servers even with all its `--no-*` flags (measured, item 16). The session's `config.yml` also sets `mcp.enableProjectConfig: false`, measured to stop all of them. pi's `-ne --no-mcp -ns -na` already stops every project file measured.
- omp's `PI_PROXY` line is `/bin/sh -c 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"' <omp path> …`; `hosts.runs` already knows that shape (built).
- A role's model must be written `provider/model`. The user's settings, where a default would come from, do not load, and the provider names the one credential to copy.

## Task 1
**pi and omp adapters shut a role inside srt on a new agent directory per session, carry one credential in, and the extension writes event files there**

**Exists because:** decisions 1 to 4 and 8, the rulings on adversary findings 5, 6, 7, 8, 9 and 11, and the human's credential decision of 2026-11-30. Without it `pi.write` writes nothing for a role and `pi.command` ignores `tools`, so a pi or omp role would run with no lock on the user's own config and logins.

**Model:** sonnet

A role's launch line is `srt --settings <run>/settings-N.srt.json -- <PATH-found harness> …`. The srt settings are `sandbox.profile(contract)` plus the harness's needs. Each session gets a new agent directory beside its settings file, created with `os.mkdir`. It holds only the credential of its model's provider: pi's API key in `auth.json`; omp's API key, or omp's login as an access token with no refresh token, imported as one allow-listed entry into the session's own store (see "Credentials" in the header). Files muster writes there are created once with `O_EXCL|O_NOFOLLOW` and mode 0600. The tool list is mapped per role. Each start refuses, before it reads any credential: an empty domain list, then a harness path that `hosts.runs` would not recognise or whose `node` is hidden; and before it writes one: a model with no provider or no usable credential, then a link in a writable path. Inside the lock the extension writes event files (`MUSTER_EVENTS`) instead of running `muster hook`.

**Files:**
- `engine/muster/core.py`: `run(argv, env=None, timeout=300)`. The 300 s stays the default; only omp's commands pass a shorter one (core.py:179-193).
- `engine/muster/pi.py` (whole file below). It follows `codex.write`/`codex.command` (codex.py:91-145): `write` saves the launch line in the settings file and `command` reads it. It reuses `sandbox.profile` (sandbox.py:28-36) and `sandbox.srt` (sandbox.py:20-25). The link refusal follows codex.py:107-115 (aa09478). New names:
  - `PI_LOGIN_ISSUE: str` (where carrying a pi login is tracked: https://github.com/jasonrr/forge/issues/146)
  - `agent_dir(settings) -> Path`
  - `harness(kind, node=True) -> tuple[str, list[str]]`
  - `domains() -> list[str]`
  - `provider(kind, model) -> str`
  - `need_credential(kind, model, found) -> str` (found: `{provider: entry}` from `pi.credentials` or `omp.credentials`)
  - `credentials() -> dict`
  - `fresh(kind, contract, agent: Path) -> Path`
  - `secret(path: Path, text: str) -> None`
  - `profile(contract, agent, reads) -> dict`
  - `save_role(settings, contract, agent, reads, head, tools) -> None`
  - `forget(directory, settings=None) -> None`
  - `write`, `command` and `env` keep the adapter contract (core.py:38-45). `write` reads the session's model from `contract["model"]`, which both callers add (Task 3).
- `engine/muster/omp.py` (whole file below): `OMP_TIMEOUT`, `MIN_LEFT`, `LOGIN_FIELDS`, `agent_dir(settings) -> Path` (the config root; `agent/` in it), `exe() -> str`, `omp_run(args, env=None) -> str`, `export(env=None) -> list`, `credentials() -> dict[str, dict]` (`{provider: export entry}`, a provider's login with the latest `expires` first), `session_env(root) -> dict`, `carried(entry) -> dict`, `carry(root, head, entry) -> None`, plus the adapter contract.
- `engine/muster/pi_events.ts`: `MUSTER_EVENTS` mode (`save(event, payload)`), checked first in `hook()` (pi_events.ts:11).
- `engine/tests/test_kinds.py`: appended tests. They reuse `HOOK` (test_kinds.py:13), `CONTRACT` (test_kinds.py:141-144), `DRIVER` and `node_strips_types` (test_kinds.py:95-116).
- Gives Task 3: `pi.domains`, `pi.harness`, `pi.need_credential`, `core.adapter(kind).credentials()`, `pi.agent_dir`, `omp.agent_dir`. Gives Task 2: `pi.forget`.

**Steps, test first:**

1. Tests (red: `pi.write` writes nothing for a role, `pi.command` ignores `tools`, and `omp.credentials` does not exist). Add `import re` and `import time` to the imports of `engine/tests/test_kinds.py` and change its muster import to `from muster import claude, codex, config, core, omp, pi, roles`. Append:
```python
PI_CONTRACT = {**CONTRACT, "prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
               "model": "openai/gpt-5.4-mini"}
OMP_MODEL = "openrouter/openai/gpt-5.4-nano"  # an API key in omp's store
OMP_LOGIN = "anthropic/claude-haiku-4-5"  # two logins (and a key) in omp's store
LATER, EARLIER = 4102444800000, 4102441200000  # expires, in milliseconds since the epoch as omp writes it: 2100


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """pi, omp, node and srt on PATH under tmp_path. pi's store holds API keys and a login. omp's own store (what its
    export lists with no PI_CONFIG_DIR) holds API keys and a login; each session's store starts empty and gets what
    an import brings it. Every omp command is recorded as (argv[1:3], the store it ran on, timeout)."""
    folder = tmp_path / "bin"
    folder.mkdir()
    for name in ("pi", "omp", "srt", "node"):
        (folder / name).write_text("#!/bin/sh\n")
        (folder / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:{os.environ['PATH']}")
    store = tmp_path / "pi-store"
    store.mkdir()
    (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": "sk-test"},
                                                 "google": {"type": "api_key", "key": "sk-google"},
                                                 "anthropic": {"type": "oauth", "access": "a", "refresh": "r-pi"},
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
    sessions, calls = {}, []

    def fake_run(argv, env=None, timeout=300):
        on = (env or {}).get("PI_CONFIG_DIR")
        calls.append((argv[1:3], on, timeout))
        if argv[1:] == ["auth", "export"]:
            return json.dumps({"version": 1, "credentials": sessions.get(on, []) if on else own})
        if argv[1:2] == ["token"] and on is None:
            return "at-anthropic\n"  # printed by omp, never read by muster
        if argv[1:3] == ["auth", "import"] and on:
            assert env["PI_CODING_AGENT_DIR"] == f"{on}/agent", env
            sessions[on] = json.loads(Path(argv[3]).read_text())["credentials"]
            return "Imported 1 credential(s)\n"
        pytest.fail(f"unexpected command {argv} on store {on}")
    monkeypatch.setattr(core, "run", fake_run)
    return {"bin": folder, "calls": calls, "sessions": sessions, "own": own}


def session(tmp_path, n=1):
    return tmp_path / "run" / f"settings-{n}.json"


def test_a_pi_role_runs_inside_srt_by_its_path_name_with_the_contracts_wall_plus_what_pi_needs(harness, tmp_path):
    settings = session(tmp_path)
    pi.write(HOOK, settings, PI_CONTRACT, cwd="/Users/me/wt")
    argv = pi.command("openai/gpt-5.4-mini", HOOK, settings, PI_CONTRACT["tools"])
    wall, exe, agent = settings.with_suffix(".srt.json"), str(harness["bin"] / "pi"), tmp_path / "run" / "pi-agent-1"
    assert argv == [str(harness["bin"] / "srt"), "--settings", str(wall), "--", exe, "-ne", "--no-mcp", "-ns", "-na",
                    "-e", str(pi.EXTENSION), "--tools", "read,bash,edit,write,grep,find,ls", "--model", "openai/gpt-5.4-mini"]
    assert json.loads(wall.read_text()) == {
        "network": {"allowedDomains": ["api.openai.com"], "deniedDomains": [], "allowLocalBinding": False},
        "filesystem": {"denyRead": ["/Users/me", "/data"],
                       "allowRead": [*CONTRACT["reads"], str(agent), exe, str(pi.EXTENSION)],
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


def test_a_harness_path_with_a_space_is_refused(tmp_path, monkeypatch):
    folder = tmp_path / "my tools"
    folder.mkdir()
    (folder / "omp").write_text("#!/bin/sh\n")
    (folder / "omp").chmod(0o755)
    monkeypatch.setenv("PATH", str(folder))
    with pytest.raises(core.LaunchError, match="would not know"):
        pi.harness("omp", node=False)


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
    assert sorted(p.name for p in agent.iterdir()) == ["auth.json"]


@pytest.mark.parametrize("model, match", [("", "provider/model"), ("gpt-5.4-mini", "provider/model"),
                                          ("mistral/large", "no API key for mistral"),
                                          ("local/qwen", "no API key for local"),
                                          ("groq/llama", "no API key for groq")])
def test_a_pi_role_without_a_provider_or_its_api_key_is_refused_and_no_key_is_written(harness, tmp_path, model, match):
    with pytest.raises(core.LaunchError, match=match):
        pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": model})
    assert not (tmp_path / "run" / "pi-agent-1").exists()


def test_a_pi_role_on_a_pi_login_is_refused_naming_where_carrying_one_is_tracked(harness, tmp_path):
    with pytest.raises(core.LaunchError, match="a pi login is not carried into a role yet") as refused:
        pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_LOGIN})
    assert pi.PI_LOGIN_ISSUE in str(refused.value) and "anthropic" in str(refused.value)
    assert not (tmp_path / "run" / "pi-agent-1").exists()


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
])
def test_a_coder_and_a_planner_get_an_edit_tool_on_pi_and_omp(harness, tmp_path, prompt, pi_tools, omp_tools):
    for adapter, want, model in ((pi, pi_tools, "openai/x"), (omp, omp_tools, "openrouter/x")):
        settings = tmp_path / adapter.NAME / "settings-1.json"
        adapter.write(HOOK, settings, {**PI_CONTRACT, "prompt": prompt, "model": model})
        argv = adapter.command(model, HOOK, settings, PI_CONTRACT["tools"])
        assert argv[argv.index("--tools") + 1] == want


def test_an_omp_role_on_an_api_key_copies_the_walls_proxy_and_imports_only_that_key_into_its_own_store(harness, tmp_path):
    from muster import hosts

    settings = session(tmp_path)
    omp.write(HOOK, settings, {**PI_CONTRACT, "model": OMP_MODEL})
    argv = omp.command(OMP_MODEL, HOOK, settings, PI_CONTRACT["tools"])
    assert argv[3:9] == ["--", "/bin/sh", "-c", hosts.SH_WRAPPER, str(harness["bin"] / "omp"), "--no-extensions"]
    assert "--auto-approve" in argv and hosts.runs(argv, "omp")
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
    assert omp.session_env(root)["PI_CONFIG_DIR"] == str(root)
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
```

2. `engine/muster/core.py` (core.py:176-187):
```diff
@@ -176,12 +176,12 @@ class LaunchError(Exception):
     """A launch precondition or readback failed; the message says which."""
 
 
-def run(argv, env=None):
+def run(argv, env=None, timeout=300):
     """Run one command and return its stdout. The only subprocess seam; tests replace it.
-    `env` replaces the environment when given (the human's own gh login for a merge)."""
+    `env` replaces the environment when given (the human's own gh login for a merge). `timeout`: seconds."""
     # cron starts a tick every minute; a hung command must not let ticks pile up.
     try:
-        result = subprocess.run(argv, capture_output=True, text=True, timeout=300, check=False, env=env)
+        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False, env=env)
     except subprocess.TimeoutExpired:
-        raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: no answer in 300 s")) from None
+        raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: no answer in {timeout} s")) from None
     if result.returncode != 0:
```

3. `engine/muster/pi.py`, whole file:
```python
"""pi: the pi coding agent as a muster agent (docs/decisions/2026-11-29-agent-kinds.md).

pi has no hooks file and never asks for approval. One TypeScript extension beside this module (pi_events.ts), loaded
per run with -e, reports each prompt, tool result, settled turn and shutdown in Claude Code's hook shape (measured
2026-11-29, pi 1.5 and 1.7). A plain run's extension runs `$MUSTER_HOOK <event>`; the user's own settings,
extensions and login load, as Claude Code's do. Like prompts/, the file is found through the checkout (an editable
install, docs/muster/setup.md).

A role runs whole inside srt: the contract's profile (sandbox.profile) plus what the harness needs, on a new agent
directory per session that holds only its model's provider's API key. Inside the lock `muster hook` cannot run, so
the extension writes each event as a file in the run's cache (MUSTER_EVENTS) and events.drain feeds them to the hook's
code outside. omp.py shares this.
"""

import json
import os
import re
import shlex
import shutil
from pathlib import Path

from . import config, core, hosts, roles, sandbox

NAME = "pi"
DIALOG = False
EXTENSION = Path(__file__).resolve().with_name("pi_events.ts")
# A role's --tools, by its prompt (roles.ROLES), in pi's names (pi 1.7 --help: read, bash, edit, write, grep, find,
# ls). The coder and the planner edit (roles.ROLES gives both Edit); the debugger and reviewer write their report whole.
EDITS = "read,bash,edit,write,grep,find,ls"
TOOLS = {"role-coder": EDITS, "role-planner": EDITS}
OTHER_TOOLS = "read,bash,write,grep,find,ls"
# Off in a role: extension discovery (-e still loads muster's), MCP, skills, and the repository's own .pi/ files (-na).
# Measured 2026-11-29 (pi 1.7): with these, a worktree's .pi/extensions, .pi/settings.json extensions, .pi/mcp.json
# and .mcp.json ran nothing; without them all four ran. AGENTS.md still loads, as for every kind.
OFF = ["-ne", "--no-mcp", "-ns", "-na"]
ENV_REFERENCE = re.compile(r"[A-Z][A-Z0-9_]*")  # a key pi reads from that env var: unset under env -i, so no key
# Where carrying a pi login into a role is tracked.
PI_LOGIN_ISSUE = "https://github.com/jasonrr/forge/issues/146"


def agent_dir(settings):
    """A session's own pi agent directory (PI_CODING_AGENT_DIR), beside its settings file: settings-3.json ->
    pi-agent-3. Cut test: an agent that can write its harness's config escapes the lock the next time it starts, and a
    directory shared by sessions lets a coder plant files a later reviewer loads. <run> itself is never in a role's
    writes (roles.py: only {cache}, {scratch} and the worktree), so no session can create the next one's."""
    settings = Path(settings)
    return settings.with_name(settings.stem.replace("settings", "pi-agent", 1))


def harness(kind, node=True):
    """(the harness's PATH-found path, what of its install a role reads). The path goes into argv as found, never
    resolved, so hosts.runs knows the pane by the kind's name. The reads name the found program and its resolved
    target as files, never their folders (here ~/.local/bin, which holds other programs); the target's package (the
    nearest package.json above it) only when its path has a node_modules component; and pi's managed releases
    (~/.pi/agent/bin/pi runs ~/.pi/agent/install/releases/<version>, measured 2026-11-29, pi 1.7). Cut test: a read
    that is, or holds, a hidden path would re-open what no role may read, so it refuses the launch. A node under a
    hidden path cannot run pi inside the lock: refused, naming sandbox_reads, rather than granted silently."""
    found = shutil.which(kind)
    if not found:
        raise core.LaunchError(f"{kind} is not on PATH")
    found = os.path.abspath(found)
    if hosts.program(found) != kind:
        raise core.LaunchError(f"{found}: a path with a space, which the hosts would not know as {kind}; put {kind} "
                               f"on PATH in a folder without one")
    real = Path(os.path.realpath(found))
    package = next((p for p in real.parents if (p / "package.json").is_file()), None)
    install = real.parent.parent / "install"
    reads = list(dict.fromkeys([found, str(real), *([str(package)] if package and "node_modules" in package.parts else []),
                                *([str(install)] if install.is_dir() else [])]))
    for read in reads:
        for hidden in roles.hidden():
            if Path(hidden).expanduser().is_relative_to(read):
                raise core.LaunchError(f"{kind}'s install path {read} is, or holds, {hidden}, which a role must not read: "
                                       f"install {kind} somewhere else")
    if node:
        runtime = shutil.which("node")
        if not runtime:
            raise core.LaunchError(f"node is not on PATH: {kind} needs it")
        runtime = os.path.realpath(runtime)
        under = lambda path, roots: any(Path(path).is_relative_to(Path(r).expanduser()) for r in roots)  # noqa: E731
        if under(runtime, roles.hidden()) and not under(runtime, config.settings["sandbox_reads"]):
            raise core.LaunchError(f"{kind} runs on {runtime}, which a role cannot read: add its install folder to "
                                   f"sandbox_reads (docs/muster/setup.md#roles), or install node outside your home")
    return found, reads


def domains():
    """The hosts a pi or omp role reaches its model on (role_agent_domains); empty refuses the role."""
    if not config.settings["role_agent_domains"]:
        raise core.LaunchError('role_agent_domains is empty: a pi or omp role could not reach its model. Name the '
                               'provider\'s API host there (role_agent_domains: ["api.openai.com"])')
    return list(config.settings["role_agent_domains"])


def provider(kind, model):
    head, slash, _ = (model or "").partition("/")
    if not slash or not head:
        raise core.LaunchError(f"this {kind} role needs its model as provider/model (openai/gpt-5.4-mini), not "
                               f"{model or 'its default'!r}: its own settings do not load in a role. Set it with "
                               f"--model, agent_model, reviewer_model or model_tiers")
    return head


def need_credential(kind, model, found):
    """The model's provider, refused when it names none or found has nothing a role of kind runs on for it. found:
    {provider: entry} from pi.credentials (an entry's "type" is "api_key" or "oauth") or omp.credentials."""
    head = provider(kind, model)
    entry = found.get(head)
    if entry is None:
        raise core.LaunchError(f"this pi role has no API key for {head}: add one with pi's /login (API key)"
                               if kind == "pi" else
                               f"this omp role has no login or API key for {head}: sign in to {head} with omp's /login")
    if kind == "pi" and entry.get("type") == "oauth":
        raise core.LaunchError(f"this pi role's provider {head} has only a pi login, and a pi login is not carried into "
                               f"a role yet ({PI_LOGIN_ISSUE}): add an API key for {head} with pi's /login, or run the "
                               f"role on omp")
    return head


def credentials():
    """{provider: entry} of the user's pi auth.json: each literal API key, and each login (type "oauth"), which
    need_credential refuses for now (pi has no command that renews a login outside the lock, and none was measured).
    Never a !command key (it would run inside the lock), nor an env var name (the clean pane has no such var)."""
    store = Path(os.environ.get("PI_CODING_AGENT_DIR") or "~/.pi/agent").expanduser() / "auth.json"
    try:
        data = json.loads(store.read_text())
    except (OSError, ValueError):
        return {}
    found = {}
    for name, entry in (data.items() if isinstance(data, dict) else ()):
        if not isinstance(entry, dict):
            continue
        key = entry.get("key")
        literal = isinstance(key, str) and key and not key.startswith("!") and not ENV_REFERENCE.fullmatch(key)
        if entry.get("type") == "oauth" or (entry.get("type") == "api_key" and literal):
            found[name] = entry
    return found


def fresh(kind, contract, agent):
    """The session's agent directory, new: a link in a writable path refuses the start (the agent writes these and can
    swap one for a link, which would grant writes to its target, as codex.write refuses, aa09478); what this same
    session's agent left there before a retried start is removed; then os.mkdir, which fails if anything recreated it."""
    for path in [*contract["writes"], *(os.path.join(p, "tmp") for p in contract["writes"]), str(agent)]:
        if os.path.islink(path):
            raise core.LaunchError(f"{path} is a link: a writable path of a {kind} role must not be a link "
                                   f"(it would grant writes to the link's target)")
    if agent.exists():
        shutil.rmtree(agent)  # never follows a link inside
    agent.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(agent, 0o700)
    except FileExistsError:
        raise core.LaunchError(f"{agent} was recreated while muster made it: start again") from None
    return agent


def secret(path, text):
    """A file only its owner reads, created once in a directory muster just made: never through a link, never over
    a file."""
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as out:
        out.write(text)


def profile(contract, agent, reads):
    """srt's settings for a role: the contract's (sandbox.profile), plus the session's agent directory to write, the
    harness's install and muster's extension to read, the model's API hosts, and a terminal (allowPty: without it
    pi's TUI dies on setRawMode EPERM and omp's never reads a typed prompt, measured 2026-11-29)."""
    wall = sandbox.profile(contract)
    wall["filesystem"]["allowRead"] += [str(agent), *reads, str(EXTENSION)]
    wall["filesystem"]["allowWrite"].append(str(agent))
    wall["network"]["allowedDomains"] += domains()
    return {**wall, "allowPty": True}


def save_role(settings, contract, agent, reads, head, tools):
    """The role's srt settings beside the settings file, and in it the launch line command() reads."""
    wall = Path(settings).with_suffix(".srt.json")
    core.save_json(wall, profile(contract, agent, reads))
    core.save_json(Path(settings), {"argv": [sandbox.srt(), "--settings", str(wall), "--", *head, "-e", str(EXTENSION),
                                             "--tools", tools]})


def forget(directory, settings=None):
    """Removes a session's agent directory (settings given) or every pi and omp one of the run, credentials and all:
    the run directory itself is never removed (cleanup.retired archives the card only)."""
    names = [agent_dir(settings).name, agent_dir(settings).name.replace("pi-agent", "omp", 1)] if settings else None
    for path in Path(directory).glob("*"):
        if (names is None and re.fullmatch(r"(pi-agent|omp)(-\d+)?", path.name)) or (names and path.name in names):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)


def write(hook_cmd, settings, contract=None, cwd=None):
    """A plain run: nothing (the extension is this package's own file, the hook command an env pair). A role: the
    checks, in an order that reads and writes no key before a refusal, then the session's agent directory with its
    one key, and its lock."""
    if contract is None:
        return
    domains()
    exe, reads = harness(NAME)
    found = credentials()
    head = need_credential(NAME, contract["model"], found)
    agent = fresh(NAME, contract, agent_dir(settings))
    secret(agent / "auth.json", json.dumps({head: found[head]}))
    save_role(settings, contract, agent, reads, [exe, *OFF], TOOLS.get(contract["prompt"], OTHER_TOOLS))


def command(model, hook_cmd, settings, tools=None, cwd=None):
    if tools is not None:  # a role: the line write() saved, for the model whose key write() copied
        return [*json.loads(Path(settings).read_text())["argv"], "--model", model]
    return ["pi", *(["--model", model] if model else []), "-e", str(EXTENSION)]


def env(hook_cmd):
    """What the extension reads: the hook command, shell-quoted, and which harness's events to listen to."""
    return [f"MUSTER_HOOK={shlex.join(hook_cmd)}", "MUSTER_AGENT=pi"]
```

4. `engine/muster/omp.py`, whole file:
```python
"""omp (oh-my-pi): pi's extension API, so pi's extension and adapter under omp's own program name. omp's default
approval mode is already yolo, so it never asks (measured 2026-11-29, omp 19.3).

A role is shut in as pi's is (muster/pi.py), with omp's own differences, each measured on omp 19.3: its config root
(PI_CONFIG_DIR) and agent directory are the session's; a new config root opens a setup wizard the host reports as
idle, and project MCP files run even with --no-extensions, so the session's config.yml turns both off; omp reads its
native addon from ~/.omp/natives; and it sends model calls through PI_PROXY only, so the lock's proxy (srt's
HTTPS_PROXY, new at each start) is copied into it (hosts.SH_WRAPPER).

Its one credential, for the model's provider, is one entry imported into the session's own new store outside the lock
(carry): a login's short-lived access token with no refresh token when the user's store has a login for it, else its
API key. The user's own store is encrypted with a Keychain key an omp inside the lock cannot reach; the session's new
store is readable inside it (measured 2026-11-30: anthropic, cursor and openai-codex logins, an openrouter key).
"""

import json
import os
import shlex
import shutil
import time
from pathlib import Path

from . import core, hosts, pi
from .pi import DIALOG, EXTENSION  # noqa: F401 - part of the adapter contract (core.adapter)

NAME = "omp"
# omp 19.3 --help, "Built-in Tools". No find (it needs a judge model), task, eval, ask, web_search, lsp or debug.
EDITS = "read,bash,edit,write,grep,glob"
TOOLS = {"role-coder": EDITS, "role-planner": EDITS}
OTHER_TOOLS = "read,bash,write,grep,glob"
# --no-tools would be tighter but omp refuses it with -e (measured). --auto-approve: a repo's own approval mode never
# makes the role wait. Measured with these and CONFIG: a worktree's .omp/hooks, .omp/extensions, .omp/settings.json
# extensions, .omp/mcp.json, .claude/mcp.json, .cursor/mcp.json, .vscode/mcp.json and .mcp.json ran nothing.
OFF = ["--no-extensions", "--no-skills", "--no-rules", "--no-lsp", "--auto-approve"]
CONFIG = "startup:\n  setupWizard: false\n  checkUpdate: false\nmcp:\n  enableProjectConfig: false\n"
OMP_TIMEOUT = 20  # seconds, for each omp command of a start: a Keychain prompt nobody answers must not hold it 300 s
MIN_LEFT = 10 * 60  # seconds a login's access token must still have at a start
# The fields of a login a role's omp may get, each only when present; "refresh" is added empty. Never refreshExpires,
# never anything not listed: a new field omp adds stays outside until someone reads what it holds.
LOGIN_FIELDS = ("type", "access", "expires", "accountId", "email", "orgId", "orgName", "scope", "authorizedAt",
                "projectId", "enterpriseUrl")


def agent_dir(settings):
    """A session's own omp config root (PI_CONFIG_DIR), beside its settings file: settings-3.json -> omp-3. Its agent
    directory (PI_CODING_AGENT_DIR) is agent/ in it."""
    return pi.agent_dir(settings).with_name(pi.agent_dir(settings).name.replace("pi-agent", "omp", 1))


def exe():
    return pi.harness(NAME, node=False)[0]


def omp_run(args, env=None):
    """The stdout of one omp command. A failure names the command and its exit status only, never what omp printed:
    an import error could echo the token, and core.SECRET masks only GitHub's shapes."""
    try:
        return core.run([exe(), *args], env=env, timeout=OMP_TIMEOUT)
    except core.CommandError as error:
        status = str(error).splitlines()[0].rsplit(": ", 1)[-1]  # "exit 3" or "no answer in 20 s": muster's own words
        raise core.LaunchError(f"omp {' '.join(args[:2])} failed ({status}), so this role has no credential") from None


def export(env=None):
    """What one `omp auth export` lists: the user's own store (env None, their own environment), or a session's
    (session_env)."""
    out = omp_run(["auth", "export"], env)
    try:
        listed = json.loads(out).get("credentials", [])
        if not isinstance(listed, list):
            raise ValueError
    except (ValueError, AttributeError):
        raise core.LaunchError("omp auth export printed no export, so this role has no credential") from None
    return listed


def credentials():
    """{provider: export entry} of the user's omp store, from one export: the provider's login with the latest
    expires when it has one, else its first API key."""
    found = {}
    for entry in export():
        name = entry.get("provider") if isinstance(entry, dict) else None
        cred = entry.get("credential") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not isinstance(cred, dict):
            continue
        held = found.get(name, {}).get("credential", {})
        if cred.get("type") == "oauth":
            if held.get("type") != "oauth" or expires(cred) > expires(held):
                found[name] = entry
        elif cred.get("type") == "api_key" and isinstance(cred.get("key"), str) and cred["key"] and name not in found:
            found[name] = entry
    return found


def expires(cred):
    """A login's expiry in seconds since the epoch (omp writes milliseconds); 0 when it names none."""
    value = cred.get("expires")
    return value / 1000 if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def session_env(root):
    """The environment of an omp command on a session's own store. Cut test: `omp auth import` run on the user's own
    store would replace their login with one that has no refresh token, so they would be signed out when it expires.
    So the import (carry) runs only with this, both variables pointed at the session's folders."""
    return {**os.environ, "PI_CONFIG_DIR": str(root), "PI_CODING_AGENT_DIR": str(root / "agent")}


def carried(entry):
    """What of one export entry goes into a session's store: an API key as {type, key}; a login rebuilt from
    LOGIN_FIELDS with an empty refresh. Built, never copied."""
    cred = entry["credential"]
    if cred["type"] == "api_key":
        return {"provider": entry["provider"], "credential": {"type": "api_key", "key": cred["key"]}}
    return {"provider": entry["provider"],
            "credential": {**{k: cred[k] for k in LOGIN_FIELDS if k in cred}, "refresh": ""}}


def carry(root, head, entry):
    """The provider's one credential into the session's own store, outside the lock. A login is renewed first: `omp
    token` (omp renews the access token in the user's own store when it has run out; its output is discarded), then
    the login with the latest expires from a new export, refused with under MIN_LEFT left. The entry (carried) is
    refused if the login's refresh token appears anywhere in it, written to a 0600 file in the session's folder,
    imported (only into a store whose export lists nothing, only with session_env), and the file removed.

    Cut test: without it a person whose omp holds only logins cannot hand off to omp at all. What goes inside the lock
    is an access token that expires (measured 2026-11-30: anthropic 8 h, openai-codex about 9 days, cursor about 59
    days) and no refresh token, so the agent can never renew it. A turn that outlives it fails; nothing refreshes it."""
    if entry["credential"]["type"] == "oauth":
        omp_run(["token", head])
        entry = credentials().get(head)
        if not entry or entry["credential"]["type"] != "oauth":
            raise core.LaunchError(f"omp's store no longer holds a {head} login: start again")
        if expires(entry["credential"]) - time.time() < MIN_LEFT:
            raise core.LaunchError(f"omp's {head} login runs out in less than {MIN_LEFT // 60} minutes even after "
                                   f"omp token renewed it: run omp and log in to {head} again (/login), then start again")
    text = json.dumps({"version": 1, "credentials": [carried(entry)]})
    refresh = entry["credential"].get("refresh")
    if isinstance(refresh, str) and refresh and refresh in text:
        raise core.LaunchError(f"omp's {head} login would carry its refresh token into the role: refused")
    if export(session_env(root)):
        raise core.LaunchError(f"{root} already holds omp credentials: a credential is imported only into a new "
                               f"session's store. Start again")
    file = root / "import.json"
    try:
        pi.secret(file, text)
        omp_run(["auth", "import", str(file)], session_env(root))
    finally:
        file.unlink(missing_ok=True)


def write(hook_cmd, settings, contract=None, cwd=None):
    """A role: the checks, then the session's folder, then everything else; any failure after the folder exists
    removes the whole folder, credential and all, and re-raises."""
    if contract is None:
        return
    pi.domains()
    path, reads = pi.harness(NAME, node=False)
    found = credentials()
    head = pi.need_credential(NAME, contract["model"], found)
    root = pi.fresh(NAME, contract, agent_dir(settings))
    try:
        os.mkdir(root / "agent", 0o700)
        pi.secret(root / "agent" / "config.yml", CONFIG)  # first: the import reads the config the role's omp reads
        carry(root, head, found[head])
        pi.save_role(settings, contract, root, [*reads, str(Path.home() / ".omp" / "natives")],
                     ["/bin/sh", "-c", hosts.SH_WRAPPER, path, *OFF], TOOLS.get(contract["prompt"], OTHER_TOOLS))
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise


def command(model, hook_cmd, settings, tools=None, cwd=None):
    if tools is not None:
        return pi.command(model, hook_cmd, settings, tools)
    return ["omp", *(["--model", model] if model else []), "-e", str(EXTENSION)]


def env(hook_cmd):
    return [f"MUSTER_HOOK={shlex.join(hook_cmd)}", "MUSTER_AGENT=omp"]
```

5. `engine/muster/pi_events.ts` (lines 1-13 today):
```diff
@@ -2,13 +2,31 @@
 // with one JSON object on stdin in Claude Code's hook shape, so muster reads it as it reads Claude's hooks.
 // Nothing here throws into the agent, not even at load, and a hook still running after 30 s is killed with its
 // whole process group, as Claude Code kills a hook at its 30 s timeout (muster/claude.py hook_settings).
+// In a role that is shut in (MUSTER_EVENTS set) muster hook cannot run inside srt: each event is written instead as
+// one file, <counter>-<event>, holding the same payload, which events.drain feeds to the hook's code outside the lock.
 import { spawn } from "node:child_process";
+import { mkdirSync, renameSync, writeFileSync } from "node:fs";
 
 const HOOK = process.env.MUSTER_HOOK;
+const EVENTS = process.env.MUSTER_EVENTS;
 const OMP = process.env.MUSTER_AGENT === "omp";
 const TIMEOUT_MS = 30_000;
+let seq = 0;
 
+// The name sorts in the order written: milliseconds (15 digits), then this process's own count (6).
+function save(event: string, payload: Record<string, unknown>): Promise<void> {
+  try {
+    mkdirSync(EVENTS as string, { recursive: true });
+    const name = `${String(Date.now()).padStart(15, "0")}${String(seq++ % 1_000_000).padStart(6, "0")}-${event}`;
+    const tmp = `${EVENTS}/.${name}.${process.pid}`; // a dot-name: the drain never takes a file half written
+    writeFileSync(tmp, JSON.stringify(payload));
+    renameSync(tmp, `${EVENTS}/${name}`);
+  } catch {}
+  return Promise.resolve();
+}
+
 function hook(event: string, payload: Record<string, unknown>, ctx: any): Promise<void> {
+  if (EVENTS) return save(event, payload);
   return new Promise((resolve) => {
     if (!HOOK) return resolve();
     try {
```

6. Plain runs are unchanged: `command(model, hook, settings)` with no `tools` still returns `[kind, (--model m), -e, EXTENSION]`, and `write` with no contract writes nothing. So `test_every_kind_has_an_adapter_with_the_contract` and `test_pi_and_omp_load_the_one_extension_and_carry_the_hook_as_env` (test_kinds.py:16-24, 84-92) and `tests/test_launch_herdr_core.py::test_each_kind_is_typed_with_its_env_and_found_anywhere_in_the_foreground` (test_launch_herdr_core.py:52-59) stay green. `adhoc.launch_run` still refuses pi and omp roles until Task 3, so no other test changes.

**Verify:** `bash scripts/test-engine.sh -q tests/test_kinds.py tests/test_launch_herdr_core.py tests/test_launch.py tests/test_core.py`

## Task 2
**A shut-in role's event files are fed through muster hook's own code, and a session's agent directory goes when the session does**

**Exists because:** decision 8 as ruled. Without this, a pi or omp role inside the lock has no prompt evidence, no stop and no session end. The launch could not confirm its brief, a send-back or a design reply would never be confirmed (decisions.py:847-860, 1217-1258), a wait card would never close (adhoc.py:126-129), and every pipeline step would wait `IDLE_AFTER` (pipeline.py:727-755). The ruling on adversary 7 adds the second half. The run directory is never removed (`cleanup.retired`, cleanup.py:786-799, archives the card only, and nothing in muster calls `rmtree` on `runs.run_dir`). So the session's agent directory, with its credential, is removed when the session ends.

**Model:** sonnet

**Files:**
- `engine/muster/adhoc.py`: `hook(args)` (adhoc.py:774-832) keeps the `done` and `propose` branches. The rest of its body, from `try:` (adhoc.py:786) to the end, moves unchanged into `def handle(card: str, event: str, stream) -> int`, which reads the payload with `stream.read()` inside its own `try`. `hook` ends `return handle(card, event, sys.stdin)`.
- `engine/muster/events.py`: `WALLED`, `EVENT_FILE`, `MAX_EVENT_BYTES`, `MAX_EVENTS`, `MAX_LISTED`, `def blocked(card, kind, why) -> None`, `def drain(directory) -> None`, `def take(card, folder: int, name: str) -> tuple | None`. Add `import io` and `import stat` to its imports (events.py:41-49). It uses the module's own `status` (events.py:75) and `log` (events.py:455).
- `engine/muster/runs.py`: `flush` calls `events.drain(directory)` first for each run with a `run.json`, right before its first `drain(card)` (runs.py:283). `runs` already imports `events` (runs.py:21).
- `engine/muster/launcher.py`: `seen` and `other_prompt_since` (launcher.py:193-209) call `events.drain(directory)` first, through a lazy import (`events` imports `launcher` at module level, events.py:51). `seen_at` does not: `progress.state` reads it for the status message (progress.py:226), which acts on nothing.
- `engine/muster/pipeline.py`: `close_tabs` (pipeline.py:574-580) calls `pi.forget(runs.run_dir(run["card"]), rec["settings"])` for a pi or omp session, whether or not its tab closed. Add `pi` to its imports (pipeline.py:17).
- `engine/muster/cleanup.py`: `retired` (cleanup.py:786-799) calls `pi.forget(runs.run_dir(ledger))` before the archive. Add `pi` to its imports (cleanup.py:92).
- `engine/tests/test_runs.py`: appended tests; they use the `board` fixture (test_runs.py:30-112).
- Takes from Task 1: `pi.forget` and the extension's file names. Gives Task 3: event files are taken at every flush and every wait for evidence.

**What a forged event can cause.** The agent can write any file into its events folder, so for each consumer `adhoc.handle` reaches:
- **prompt (UserPromptSubmit).**
  - `progress.hooked` touches `activity/prompt` at muster's own clock (progress.py:82-91). The status message then says the agent got a prompt.
  - `bridge.settle` ends open main-agent question and permission requests as stale. A role never opens one: it never asks, and `notification` is not whitelisted.
  - `launcher.prompt_seen` records the sha256 of `prompt` as delivery evidence (launcher.py:171-190). A forged copy confirms only a text the agent already holds. A send-back it has not seen is muster's, under the hidden run directory, so it cannot be guessed. The worst case is a prompt marked delivered that its pane did get, which `hosts.DELIVERED` would also accept.
  - `events.enqueue` then `deliver`: `close_wait` on an ad-hoc run (adhoc.py:126-129). This closes the idle page, as the agent resuming would.
- **prompt (PostToolUse).** The same, plus `activity/tool`. `tool_name` and `tool_input` are dropped, so `asked_by_shell`, `claude.ask` and `bridge.settle`'s AskUserQuestion branch see nothing.
- **stop.**
  - `progress.hooked` touches `activity/stop` at muster's now, never a payload time. `pipeline.turn_ended` (pipeline.py:749) then counts the turn as ended, but only while the host also shows every session ready.
  - On an ad-hoc role, `deliver` runs `finish`: verify, then publish if it passes.
  - A forged stop is the agent ending its own turn, which it can do anyway. Its work still goes through the verify command and human review.
- **session-end.** `reason` becomes exactly `quit` or `clear`. `clear` is ignored (claude.py:98-100). `quit` blocks the run, "session ended without a finished pull request" (adhoc.py:158-165), and removes an ad-hoc run's agent directories. The forger can only stop its own run.
- **Fields used as a path or command.** None of the consumers above uses one. `cwd` is read only on `events.hook`'s issue-run branch (events.py:495, 507), which a `--card` hook never reaches. `session_id` is written as JSON data into `prompt-seen.jsonl`. `transcript_path` is read by nothing. The drain still drops them all: the rebuilt payload holds only `hook_event_name` (whitelisted per event), `prompt` (a string, UserPromptSubmit only) and `reason` (`quit` or `clear`).

**Steps, test first:**

1. Tests (red: `events.drain` does not exist). Append to `engine/tests/test_runs.py` (it already imports `hashlib`, `json`, `pytest`, `adhoc`, `core`, `hosts`, `launcher` and `runs`; add `import fcntl`, `import os`, `from pathlib import Path` and `import muster.events as events` at the top):
```python
def walled_run(kind="pi", **extra):
    directory = runs.run_dir("t_walled")
    (directory / "cache" / "events").mkdir(parents=True)
    core.save_json(directory / "run.json", {"card": "t_walled", "role": "coder", "launch": {"kind": kind}, **extra})
    return directory


def event_file(directory, n, event, payload):
    path = directory / "cache" / "events" / f"{n:021d}-{event}"
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload))
    return path


@pytest.fixture
def fed(monkeypatch):
    got = []
    monkeypatch.setattr(adhoc, "handle", lambda card, event, stream: got.append((card, event, json.loads(stream.read()))))
    return got


def test_a_walled_roles_event_files_are_fed_in_order_through_the_hooks_code_whitelisted_and_deleted(board, fed):
    d = walled_run()
    event_file(d, 2, "stop", {"hook_event_name": "Stop", "last_assistant_message": "x", "cwd": "/etc",
                              "transcript_path": "/etc/passwd"})
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "Fix it", "session_id": "../../x"})
    event_file(d, 3, "prompt", {"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion", "tool_input": {}})
    event_file(d, 4, "session-end", {"hook_event_name": "SessionEnd", "reason": "rm -rf /"})
    events.drain(d)
    assert fed == [("t_walled", "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "Fix it"}),
                   ("t_walled", "stop", {"hook_event_name": "Stop"}),
                   ("t_walled", "prompt", {"hook_event_name": "PostToolUse"}),
                   ("t_walled", "session-end", {"hook_event_name": "SessionEnd", "reason": "clear"})]
    assert list((d / "cache" / "events").iterdir()) == []


def test_hostile_event_files_are_dropped_and_none_is_followed_or_waited_on(board, fed, tmp_path):
    d, folder = walled_run(), runs.run_dir("t_walled") / "cache" / "events"
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "s"}))
    (folder / f"{1:021d}-prompt").symlink_to(secret)
    os.link(secret, folder / f"{2:021d}-prompt")
    os.mkfifo(folder / f"{3:021d}-prompt")
    event_file(d, 4, "notification", {"hook_event_name": "Notification", "message": "hi"})
    event_file(d, 5, "prompt", "{not json")
    event_file(d, 6, "prompt", "x" * (events.MAX_EVENT_BYTES + 1))
    event_file(d, 7, "stop", {"hook_event_name": "UserPromptSubmit", "prompt": "p"})  # name and payload disagree
    event_file(d, 8, "prompt", "[]")
    event_file(d, 9, "prompt", "[" * 100_000)
    (folder / f"{10:021d}-prompt").mkdir()
    (folder / ".000000000000001000000-prompt.77").write_text("{}")  # the writer's own, half written
    before = len(os.listdir("/dev/fd"))
    events.drain(d)
    assert len(os.listdir("/dev/fd")) == before  # every descriptor taken is closed, the folder's too
    assert fed == [] and json.loads(secret.read_text())["prompt"] == "s"
    assert sorted(p.name for p in folder.iterdir()) == [".000000000000001000000-prompt.77"]  # the empty folder went too


def test_a_drain_another_process_is_running_takes_nothing(board, fed):
    d = walled_run()
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    with open(d / "events.lock", "w") as held:  # a second open file: flock treats it as another process
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        events.drain(d)
        assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1
    events.drain(d)
    assert len(fed) == 1


def test_a_flooded_events_folder_blocks_the_run_and_takes_nothing(board, fed, monkeypatch):
    monkeypatch.setattr(events, "MAX_LISTED", 5)
    d = walled_run()
    for n in range(6):
        event_file(d, n, "stop", {"hook_event_name": "Stop"})
    blocked = []
    monkeypatch.setattr(events, "status", lambda card: "ready")
    monkeypatch.setattr(core, "kanban", lambda *args: blocked.append(args) or "")
    events.drain(d)
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 6
    assert blocked[0][:4] == ("block", "--kind", "needs_input", "t_walled") and "more than 5 files" in blocked[0][4]


def test_a_pass_takes_at_most_max_events(board, fed, monkeypatch):
    monkeypatch.setattr(events, "MAX_EVENTS", 3)
    d = walled_run()
    for n in range(5):
        event_file(d, n, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert len(fed) == 3
    events.drain(d)
    assert len(fed) == 5


def test_an_events_folder_that_is_a_link_is_never_followed_and_blocks_the_run(board, fed, tmp_path, monkeypatch):
    d = walled_run()
    (d / "cache" / "events").rmdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / f"{1:021d}-stop").write_text(json.dumps({"hook_event_name": "Stop"}))
    (d / "cache" / "events").symlink_to(elsewhere)
    blocked = []
    monkeypatch.setattr(events, "status", lambda card: "ready")
    monkeypatch.setattr(core, "kanban", lambda *args: blocked.append(args) or "")
    events.drain(d)
    assert fed == [] and (elsewhere / f"{1:021d}-stop").exists()
    assert blocked[0][:4] == ("block", "--kind", "needs_input", "t_walled") and "not a plain folder" in blocked[0][4]


@pytest.mark.parametrize("record", [{"role": "coder", "launch": {"kind": "claude"}},
                                    {"role": "coder", "launch": {"kind": "codex"}}, {"launch": {"kind": "pi"}}])
def test_only_a_walled_pi_or_omp_role_takes_event_files(board, fed, record):
    d = walled_run()
    core.save_json(d / "run.json", {"card": "t_walled", **record})
    event_file(d, 1, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1


def test_a_walled_roles_prompt_file_is_delivery_evidence_and_its_stop_is_queued(board):
    d = walled_run()
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})
    assert launcher.seen(d, hashlib.sha256(b"the brief").hexdigest())  # seen drains first: every wait sees it
    event_file(d, 2, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert [p.name.split("-", 1)[1] for p in runs.pending("t_walled")] == ["stop.json"]


def test_the_status_read_takes_no_event_file(board, fed):
    d = walled_run()
    event_file(d, 1, "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "the brief"})
    assert launcher.seen_at(d, hashlib.sha256(b"the brief").hexdigest()) is None  # progress.state reads seen_at
    assert fed == [] and len(list((d / "cache" / "events").iterdir())) == 1


def test_the_flush_takes_a_walled_roles_events_before_it_drains_and_reconciles(board, monkeypatch):
    walled_run()
    order = []
    monkeypatch.setattr(events, "drain", lambda directory: order.append(("events", Path(directory).name)))
    monkeypatch.setattr(runs, "drain", lambda card, wait=False: order.append(("drain", card)))
    monkeypatch.setattr(adhoc, "reconcile", lambda run: order.append(("reconcile", run["card"])))
    runs.flush()
    assert order[:3] == [("events", "t_walled"), ("drain", "t_walled"), ("reconcile", "t_walled")]


def test_a_walled_ad_hoc_roles_session_end_removes_its_agent_dir(board, fed):
    d = walled_run()
    (d / "pi-agent").mkdir()
    (d / "pi-agent" / "auth.json").write_text("{}")
    event_file(d, 1, "session-end", {"hook_event_name": "SessionEnd", "reason": "quit"})
    events.drain(d)
    assert not (d / "pi-agent").exists()


def test_closing_a_pipeline_sessions_tab_removes_only_its_own_agent_dir(board, monkeypatch):
    import muster.pipeline as pipeline

    d = walled_run(pipeline=True)
    for name in ("pi-agent-2", "pi-agent-3"):
        (d / name).mkdir()
    closed = []
    monkeypatch.setattr(hosts, "of", lambda rec: type("Host", (), {"close_tab": staticmethod(closed.append)}))
    pipeline.close_tabs({"card": "t_walled"}, [{"kind": "pi", "pane": "p2", "settings": str(d / "settings-2.json")}])
    assert closed == ["p2"] and not (d / "pi-agent-2").exists() and (d / "pi-agent-3").exists()


def test_retiring_a_run_removes_every_agent_dir_and_keeps_the_run_dir(board):
    import muster.cleanup as cleanup

    d = walled_run()
    board["cards"]["t_walled"] = "done"
    for name in ("pi-agent-1", "omp-2"):
        (d / name).mkdir()
    cleanup.retired("t_walled", "merged", "retired t_walled: merged")
    assert not (d / "pi-agent-1").exists() and not (d / "omp-2").exists() and (d / "run.json").is_file()
    assert board["cards"]["t_walled"] == "archived"
```
2. `engine/muster/events.py`, after `hook` at the end of the module:
```python
# A shut-in pi or omp role's events (pi_events.ts, MUSTER_EVENTS): the hook names each file may carry, per event.
WALLED = {"prompt": ("UserPromptSubmit", "PostToolUse"), "stop": ("Stop",), "session-end": ("SessionEnd",)}
EVENT_FILE = re.compile(r"[0-9]{21}-(prompt|stop|session-end)")
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENTS = 200  # per pass: a flood waits for the next flush, it never holds this one
MAX_LISTED = 1000  # names one pass reads from the folder; more blocks the run instead of sorting an unbounded list


def blocked(card, kind, why):
    """A shut-in role's event folder muster will not read: logged, and the run blocked with the reason, once."""
    log(f"{card}: {why}")
    with contextlib.suppress(Exception):
        if status(card) == "ready":
            core.kanban("block", "--kind", "needs_input", card, why)


def drain(directory):
    """Feeds a shut-in pi or omp role's event files through `muster hook`'s own code (adhoc.handle), oldest first,
    each deleted as it is taken. Called at the start of every flush pass (runs.flush) and inside every wait for prompt
    evidence (launcher.seen, other_prompt_since).

    Cut test: without it such a role has no prompt evidence, no stop and no session end (`muster hook` cannot run
    inside srt). The folder is the agent's to write, so every file is hostile: the folder is opened without following
    a link (a link blocks the run, with the reason), at most MAX_LISTED names are read from it (more blocks the run),
    only regular files with one link, at most MAX_EVENT_BYTES, named for a whitelisted event, are read, without
    following a link or waiting on a FIFO; the payload is rebuilt from a whitelist (take); malformed ones are dropped
    and logged; an OSError costs only that file.

    A launch's wait, a recover and the flush can each call this at once, so one at a time holds a non-blocking flock
    on <run>/events.lock (the run folder, which no role writes); a second caller returns at once, and the events reach
    the outbox in the order they were written. An event taken and then lost to a crash before it reached the outbox
    is accepted, as for a hook killed mid-run."""
    from . import pi  # lazy, as adhoc's is in take

    directory = Path(directory)
    card = directory.name
    try:
        run = json.loads((directory / "run.json").read_text())
        kind = core.kind_of(run.get("launch"))
        walled = bool(run.get("role") or run.get("pipeline")) and kind in ("pi", "omp")
    except (OSError, ValueError, AttributeError):
        return
    if not walled:
        return
    with open(directory / "events.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # another process is taking this run's events, in order
        try:
            cache = os.open(directory / "cache", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                folder = os.open("events", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=cache)
            finally:
                os.close(cache)
        except FileNotFoundError:
            return  # no event yet
        except OSError as error:  # a link (ELOOP), not a folder (ENOTDIR), unreadable: never followed
            blocked(card, kind, f"a {kind} role that is shut in reports its turns only through "
                                f"{directory / 'cache' / 'events'}, which is not a plain folder muster can read "
                                f"({error.strerror}), so none of its events are taken. Look at that path")
            return
        try:
            names, seen = [], 0
            with os.scandir(folder) as entries:
                for entry in entries:
                    seen += 1
                    if seen > MAX_LISTED:
                        break
                    if not entry.name.startswith("."):
                        names.append(entry.name)
            if seen > MAX_LISTED:
                blocked(card, kind, f"a {kind} role that is shut in has written more than {MAX_LISTED} files into "
                                    f"{directory / 'cache' / 'events'}, more than its turns could make, so none of its "
                                    f"events are taken. Look at that folder, then empty it")
                return
            for name in sorted(names)[:MAX_EVENTS]:
                try:
                    fed = take(card, folder, name)
                except OSError as error:
                    log(f"{card}: event {name!r}: {error}")
                    continue
                if fed == ("session-end", "quit") and not run.get("pipeline"):
                    pi.forget(directory)  # its one session is over: its credential goes (pipeline.close_tabs does a session's)
        finally:
            os.close(folder)


def take(card, folder, name):
    """One event file, claimed by unlinking it (a second drain finds it gone), fed to adhoc.handle with its payload
    rebuilt from WALLED: hook_event_name, a UserPromptSubmit's prompt, a session end's reason as quit or clear.
    Returns (event, reason) when fed, else None. Every descriptor it opens is closed, whatever the entry is; a folder
    is removed when it is empty and left otherwise."""
    from . import adhoc  # lazy: adhoc imports events at module level

    match = EVENT_FILE.fullmatch(name)
    raw, why = None, None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except OSError as error:  # a link (ELOOP), gone, unreadable
        why = error.strerror
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name, dir_fd=folder)
    else:
        try:
            info = os.fstat(fd)
            if stat.S_ISDIR(info.st_mode):
                why = "a folder"
                with contextlib.suppress(OSError):
                    os.rmdir(name, dir_fd=folder)
            else:
                why = ("not an event name" if not match else "not a regular file" if not stat.S_ISREG(info.st_mode)
                       else "more than one link" if info.st_nlink != 1
                       else f"over {MAX_EVENT_BYTES} bytes" if info.st_size > MAX_EVENT_BYTES else None)
                try:
                    os.unlink(name, dir_fd=folder)
                except FileNotFoundError:
                    return None  # another drain took it first
                if not why:
                    raw = os.read(fd, MAX_EVENT_BYTES + 1)  # one read, as pipeline._read_file does
        finally:
            os.close(fd)
    try:
        if why:
            raise ValueError(why)
        if len(raw) > MAX_EVENT_BYTES:
            raise ValueError(f"over {MAX_EVENT_BYTES} bytes")  # it grew after fstat
        payload = json.loads(raw)
        if not isinstance(payload, dict) or payload.get("hook_event_name") not in WALLED[match.group(1)]:
            raise ValueError("not this event's payload")
    except (ValueError, RecursionError) as error:
        log(f"{card}: event {name!r} dropped: {error}")
        return None
    event, clean = match.group(1), {"hook_event_name": payload["hook_event_name"]}
    if clean["hook_event_name"] == "UserPromptSubmit" and isinstance(payload.get("prompt"), str):
        clean["prompt"] = payload["prompt"]
    if event == "session-end":
        clean["reason"] = "quit" if payload.get("reason") == "quit" else "clear"
    adhoc.handle(card, event, io.StringIO(json.dumps(clean)))
    return event, clean.get("reason")
```
A folder in the events folder (`10…-prompt` in the hostile test) is opened with `O_NONBLOCK`; `os.fstat` says it is a folder, `os.rmdir` removes it when it is empty (a failure is ignored), and its descriptor is closed in the `finally`, as every other entry's is. A FIFO is opened without waiting, is not a regular file, and is unlinked.

`engine/muster/adhoc.py`, the split (the body of `handle` is today's `hook` from `try:` at adhoc.py:786 to the end at adhoc.py:832, unchanged but for the one line shown):
```diff
@@ -783,6 +783,12 @@ def hook(args):
             return 1
         core.prepare_env()
         return events.propose(card, args.url)
+    return handle(card, event, sys.stdin)
+
+
+def handle(card, event, stream):
+    """`muster hook`'s work for one event, its payload read from stream: a pane's hook (hook, stdin) and a shut-in
+    pi or omp role's event file (events.drain) both land here. Never fails the agent."""
     try:
-        payload = claude.payload(event, sys.stdin.read())
+        payload = claude.payload(event, stream.read())
         if claude.ignore(event, payload):
```
`engine/muster/runs.py` (`flush`, runs.py:281-283):
```diff
                 if load(card).get("closed") and not pending(card):
                     continue
+                events.drain(directory)  # a shut-in pi or omp role's hook events, first: they are the evidence below
                 drain(card)
```
`engine/muster/launcher.py`, first lines of `seen` (launcher.py:193) and of `other_prompt_since` (launcher.py:197, after its docstring):
```python
    from . import events  # lazy: events imports launcher at module level
    events.drain(directory)  # a shut-in pi or omp role's prompt arrives as a file: every wait for evidence takes it
```
`engine/muster/pipeline.py` (`close_tabs`, pipeline.py:574-580), the whole function after the change:
```python
def close_tabs(run, recs):
    for rec in recs:
        if rec.get("pane"):
            try:
                hosts.of(rec).close_tab(rec["pane"])
            except core.CommandError as error:
                runs.log(f"{run['card']} pipeline: could not close pane {rec['pane']}: {error}")
        if core.kind_of(rec) in ("pi", "omp"):
            pi.forget(runs.run_dir(run["card"]), rec["settings"])  # the session is over: its credential goes
```
`engine/muster/cleanup.py` (`retired`, cleanup.py:798, before `if events.status(ledger) != "archived":`): `pi.forget(runs.run_dir(ledger))  # every pi or omp session's credential goes; the run directory stays`.

**Verify:** `bash scripts/test-engine.sh -q tests/test_runs.py tests/test_kinds.py tests/test_launch.py tests/test_decisions.py tests/test_pipeline_loop.py tests/test_pipeline_runs.py tests/test_cleanup.py tests/test_progress.py`

## Task 3
**adhoc launches pi and omp roles on herdr-core, refuses them on the herdr TUI and Orca, and checks domains, harness and credentials before any card; Home offers the hand-off**

**Exists because:** decisions 3, 5 and 10, and the rulings on adversary 10 and ambiguity 2 and 8. Without it the PR 2 refusal (adhoc.py:433-437) still stops every pi and omp role, and a launch with no usable credential would create a card and a worktree before `pi.write` refuses it.

**Model:** sonnet

The refusal is lifted for herdr-core: `roles.ROLE_KINDS` gains `pi` and `omp`. The herdr TUI host types the kind's executable itself (`herdr agent start --kind`, herdr.py:93-113, which already refuses a wrapper), so there the refusal stays with its own message (issue https://github.com/jasonrr/forge/issues/105). Orca is refused too until it is measured: whether its `agentType` sees an agent under `node srt`, and what `orca.quiet` makes of srt's children (issue https://github.com/jasonrr/forge/issues/104). Both messages come from one function, `roles.host_refusal(kind)`, which `intake.handed_off` (intake.py:306-311) also reads: it reads `ROLE_KINDS` since the hand-off phase, and without the host check a labelled issue on a herdr TUI machine whose `agent_kind` is pi would be handed to a role the launch then refuses. A launch with no `role_agent_domains`, a harness the hosts would not know or whose `node` is hidden, a model without a provider, or no usable credential for a reachable model's provider is refused before any card or worktree. This follows the Codex early checks (adhoc.py:500-509) over the same `reach` set (adhoc.py:492-499), which for `--bug` and `--design` holds every tier. A `provider/model` name reachable by a claude or codex role is refused there too, so what those kinds accept is unchanged by the built `reviewer_model` change. The role pane gets its session's agent directory, `TMPDIR` and `MUSTER_EVENTS` as env pairs, as Codex's `TMPDIR`/`CODEX_HOME` are added (adhoc.py:235). Both `prepare`s give `write` the session's model. Home (`herdr/mods/forge/model.js`) draws "Hand it off" only for a kind in its own `ROLE_KINDS` set (model.js:232-235), so it gains pi and omp in this task; on the herdr TUI or Orca the engine refuses before any card and Home shows that one-line refusal as it shows any refused hand-off (`main.js` shows the last line of a failed launch's output). `engine/tests/contract/agents.json` lists each kind's plain-run command line, not which kinds have roles, so it does not change.

**Files:**
- `engine/muster/roles.py`: `ROLE_KINDS = ("claude", "codex", "pi", "omp")` (roles.py:70) and `def host_refusal(kind) -> str | None`.
- `engine/muster/intake.py`: `handed_off()` (intake.py:306-311) is also False when `roles.host_refusal` refuses the kind.
- `engine/muster/adhoc.py`:
  - `role_env(card, kind="claude", codex_home=None, settings=None)` (adhoc.py:226-238) adds the pi and omp pairs. `settings` is the session's settings file, which names its agent directory.
  - Callers pass it: `launch_run` (adhoc.py:578, `rec["settings"]`, set at adhoc.py:570) and `recover` (adhoc.py:752, `run["launch"].get("settings")`).
  - In `launch_run`, the kind refusal (adhoc.py:433-437) reads `roles.host_refusal`, and the early checks run after the tier loop (adhoc.py:497-499).
  - `relaunch`'s `prepare` (adhoc.py:372-378) passes `{**contract, "model": rec["model"]}`.
  - Imports `omp` and `pi` (adhoc.py:45).
- `engine/muster/pipeline.py`:
  - `start_session` (pipeline.py:439-456) passes `directory / f"settings-{state['seq']}.json"` to `role_env`, the same path it gives `launcher.plan`.
  - `ensure_sessions`'s `prepare` (pipeline.py:470-484) passes the model the same way. For pi and omp it writes only the session file: the audit `settings.json` exists for `events.muster_pages`' PermissionRequest check (events.py:106-127), which a role that never asks does not need. A second write would make a second credential directory.
- `engine/tests/test_role_runs.py`: `import shlex`, an `hc_clone` fixture (on `HcWorld`, `engine/tests/fake_herdr_core.py`) and `walled_launch`, following `codex_launch` (test_role_runs.py:431-434) and the `w` fixture of `engine/tests/test_launch_herdr_core.py` (lines 21-39).
- `engine/tests/test_runs.py`: the three PR 2 refusal tests (test_runs.py:563-580) now expect the host messages; a test for `intake.handed_off`.
- `herdr/mods/forge/model.js` (lines 232-235) and `herdr/mods/forge/model.test.js` (lines 669-671).
- Takes from Task 1: `pi.domains`, `pi.harness`, `pi.need_credential`, `core.adapter(kind).credentials()`, `pi.agent_dir`, `omp.agent_dir`. From Task 2: event files are taken at every flush and wait.

**Steps, test first:**

1. Tests (red: the launch is refused with the PR 2 message). In `engine/tests/test_runs.py`, replace the three refusal tests (test_runs.py:563-580) with:
```python
@pytest.mark.parametrize("host, match", [("herdr", "herdr host starts {} itself"), ("orca", "issues/104")])
def test_a_role_on_pi_or_omp_is_refused_on_the_herdr_tui_and_orca_before_any_card(board, clone, monkeypatch, host, match):
    monkeypatch.setitem(config.settings, "host", host)
    for agent in ("pi", "omp"):
        with pytest.raises(core.LaunchError, match=match.format(agent)):
            adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="coder", verify="true", agent=agent)
    assert calls(board, "create") == []


def test_a_bug_on_pi_is_refused_on_the_herdr_tui_before_any_card(board, clone, monkeypatch):
    monkeypatch.setitem(config.settings, "host", "herdr")
    with pytest.raises(core.LaunchError, match="herdr host starts pi itself"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="pi", bug="It crashes.")
    assert calls(board, "create") == []


@pytest.mark.parametrize("given", [{"plan": "no-such-plan.md"}, {"design": "no-such-design.md"}])
def test_a_plan_or_design_on_pi_is_refused_on_the_herdr_tui_before_its_file_is_read(board, clone, monkeypatch, given):
    monkeypatch.setitem(config.settings, "host", "herdr")
    with pytest.raises(core.LaunchError, match="herdr host starts pi itself"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="pi", **given)
    assert calls(board, "create") == []


@pytest.mark.parametrize("host, kind, handed", [("herdr-core", "pi", True), ("herdr-core", "omp", True),
                                                ("herdr", "pi", False), ("orca", "omp", False),
                                                ("herdr", "codex", True), ("orca", "claude", True)])
def test_a_labelled_issue_is_handed_off_on_pi_and_omp_only_where_their_roles_run(monkeypatch, host, kind, handed):
    monkeypatch.setitem(config.settings, "host", host)
    monkeypatch.setitem(config.settings, "agent_kind", kind)
    assert intake.handed_off() is handed
```
In `engine/tests/test_role_runs.py`, add `import shlex` after `import os`, then append:
```python
@pytest.fixture
def hc_clone(board, clone, monkeypatch, tmp_path):
    """clone's world on herdr-core (hc types the line, so a role's srt wrapper works). pi's store holds two API keys
    and a login; omp's own store an API key (openrouter) and a login (anthropic); each omp session store starts empty
    and gets what an import brings it (board["omp_sessions"], by PI_CONFIG_DIR)."""
    from tests.fake_herdr_core import HcWorld

    import muster.hosts.herdr_core as herdr_core

    world = board["world"] = HcWorld(tmp_path)
    world.on_submit = lambda text: None
    base_run = core.run
    sessions = board["omp_sessions"] = {}
    own = [{"provider": "openrouter", "credential": {"type": "api_key", "key": "sk-or-test", "source": "login"}},
           {"provider": "anthropic", "credential": {"type": "oauth", "access": "at-a", "refresh": "rt-a",
                                                    "expires": 4102444800000}}]

    def fake_run(argv, env=None, timeout=300):
        on = (env or {}).get("PI_CONFIG_DIR")
        if argv[1:] == ["auth", "export"]:  # omp's own store (env None) or a session's (omp.session_env)
            board["calls"].append(argv)
            return json.dumps({"version": 1, "credentials": sessions.get(on, []) if on else own})
        if argv[1:2] == ["token"] and on is None:
            board["calls"].append(argv)
            return "at-a\n"
        if argv[1:3] == ["auth", "import"] and on:
            board["calls"].append(argv)
            sessions[on] = json.loads(Path(argv[3]).read_text())["credentials"]
            return ""
        local = argv[0] == "git" and argv[3:] not in (["rev-parse", "HEAD"], ["remote", "get-url", "origin"]) \
            and "--untracked-files=no" not in argv  # as clone's fixture routes git, to this world
        if local or argv[0] in ("hc", "herdr-app", "open", "ps") or argv[:2] == ["sh", "-c"]:
            board["calls"].append(argv)
            return world.handle(argv)
        return base_run(argv)
    monkeypatch.setattr(core, "run", fake_run)
    monkeypatch.setattr(herdr_core, "sleep", lambda s: None)
    monkeypatch.setitem(config.settings, "host", "herdr-core")
    monkeypatch.setitem(config.settings, "role_agent_domains", ["api.openai.com", "openrouter.ai", "api.anthropic.com"])
    store = tmp_path / "pi-store"
    store.mkdir()
    (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": "sk-test"},
                                                 "google": {"type": "api_key", "key": "sk-google"},
                                                 "anthropic": {"type": "oauth", "access": "a", "refresh": "r"}}))
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store))
    return clone


def walled_launch(clone, board, kind, model, role="coder", verify="pytest -q"):
    board["world"].kind = kind
    return adhoc.launch_run(clone["path"], "fix/x", "Fix the thing", clone["brief"], role=role, verify=verify,
                            model=model, agent=kind)


@pytest.mark.parametrize("kind, model", [("pi", "openai/gpt-5.4-mini"), ("omp", "openrouter/openai/gpt-5.4-nano")])
def test_a_pi_or_omp_role_is_typed_inside_srt_with_its_sessions_agent_dir_and_events_folder(board, hc_clone, srt, kind, model):
    run = walled_launch(hc_clone, board, kind, model)
    directory = runs.run_dir(run["card"])
    [line] = board["world"].typed
    words = shlex.split(line)
    env = dict(pair.split("=", 1) for pair in run["launch"]["env"])
    assert words[:2] == ["env", "-i"] and words[words.index("/bin/srt") + 1:][:3] == [
        "--settings", str(directory / "settings.srt.json"), "--"]
    assert words[-2:] == ["--model", model] and "-e" in words and f"/bin/{kind}" in words
    assert env["TMPDIR"] == str(directory / "cache" / "tmp")
    assert env["MUSTER_EVENTS"] == str(directory / "cache" / "events")
    agent = directory / ("pi-agent" if kind == "pi" else "omp/agent")
    assert env["PI_CODING_AGENT_DIR"] == str(agent)
    wall = json.loads((directory / "settings.srt.json").read_text())
    assert wall["allowPty"] is True
    assert set(wall["network"]["allowedDomains"]) == {"api.openai.com", "openrouter.ai", "api.anthropic.com"}
    assert run["worktree"] in wall["filesystem"]["allowWrite"] and wall["filesystem"]["denyWrite"] == [run["worktree"] + "/.git"]
    if kind == "pi":
        text = (agent / "auth.json").read_text()
        assert "sk-test" in text and "sk-google" not in text and "refresh" not in text
    else:
        assert board["omp_sessions"] == {str(directory / "omp"): [{"provider": "openrouter", "credential": {
            "type": "api_key", "key": "sk-or-test"}}]}
        assert not (agent / ".env").exists()


def test_an_omp_role_on_a_login_imports_its_access_token_into_the_sessions_own_store(board, hc_clone, srt):
    run = walled_launch(hc_clone, board, "omp", "anthropic/claude-haiku-4-5")
    root = runs.run_dir(run["card"]) / "omp"
    assert board["omp_sessions"] == {str(root): [{"provider": "anthropic", "credential": {
        "type": "oauth", "access": "at-a", "expires": 4102444800000, "refresh": ""}}]}
    assert not (root / "agent" / ".env").exists() and not (root / "import.json").exists()
    assert [c for c in board["calls"] if c[1:2] == ["token"]] == [["/bin/omp", "token", "anthropic"]]


def test_a_pi_or_omp_sessions_env_names_the_agent_dir_beside_its_settings_file(board):
    directory = runs.run_dir("t_x")
    assert f"PI_CODING_AGENT_DIR={directory / 'pi-agent-4'}" in adhoc.role_env("t_x", "pi", None, directory / "settings-4.json")
    assert f"PI_CONFIG_DIR={directory / 'omp-4'}" in adhoc.role_env("t_x", "omp", None, directory / "settings-4.json")


@pytest.mark.parametrize("kind, model, match", [("pi", "anthropic/claude-haiku-4-5", "a pi login is not carried"),
                                                ("pi", "mistral/large", "no API key for mistral"),
                                                ("omp", "mistral/large", "no login or API key for mistral")])
def test_a_pi_or_omp_role_with_no_usable_credential_for_its_provider_is_refused_before_any_card(
        board, hc_clone, srt, kind, model, match):
    with pytest.raises(core.LaunchError, match=match):
        walled_launch(hc_clone, board, kind, model)
    assert calls(board, "create") == [] and not board["world"].worktrees


def test_a_pi_role_whose_model_names_no_provider_is_refused_before_any_card(board, hc_clone, srt):
    with pytest.raises(core.LaunchError, match="provider/model"):
        walled_launch(hc_clone, board, "pi", "gpt-5.4-mini")
    assert calls(board, "create") == []


def test_a_pi_role_with_no_agent_domains_is_refused_before_any_card_naming_the_setting(board, hc_clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "role_agent_domains", [])
    with pytest.raises(core.LaunchError, match="role_agent_domains"):
        walled_launch(hc_clone, board, "pi", "openai/gpt-5.4-mini")
    assert calls(board, "create") == []


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_a_model_the_person_typed_with_a_slash_still_launches_a_claude_or_codex_role(board, hc_clone, srt, kind):
    arn = "arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.anthropic.claude-sonnet-4"  # has a "/"
    run = walled_launch(hc_clone, board, kind, arn)
    assert run["launch"]["model"] == arn


def test_a_provider_model_from_model_tiers_on_a_codex_role_is_refused_before_any_card(board, hc_clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "model_tiers", ["sonnet=openai/gpt-5.4-mini"])
    with pytest.raises(core.LaunchError, match="provider/model"):
        walled_launch(hc_clone, board, "codex", "sonnet")
    assert calls(board, "create") == []
```
In `herdr/mods/forge/model.test.js`, line 670-671 of the Start test become:
```js
  for (const kind of ["claude", "codex", "pi", "omp"]) assert.equal(canHandOff({ muster: true, kind }), true);
  for (const no of [{ muster: false, kind: "claude" }, { muster: false, kind: "omp" }, { muster: true, kind: "gemini" }, { muster: true, kind: null }]) assert.equal(canHandOff(no), false);
```

2. Implementation. `engine/muster/roles.py`:
```diff
@@ -70 +70 @@
-ROLE_KINDS = ("claude", "codex")  # the agent kinds that have roles; A3 adds pi and omp
+ROLE_KINDS = ("claude", "codex", "pi", "omp")  # the agent kinds that have roles; pi and omp only where host_refusal allows
```
and, after `get`:
```python
def host_refusal(kind):
    """Why a role of kind cannot start on the configured host, or None. A pi or omp role runs inside srt, which only
    herdr-core types as given: the herdr TUI starts the kind's own executable (https://github.com/jasonrr/forge/issues/105), and Orca's view of an
    agent under srt is not measured (https://github.com/jasonrr/forge/issues/104). adhoc.launch_run refuses with this; intake.handed_off reads it."""
    host = config.settings["host"]
    if kind not in ("pi", "omp") or host == "herdr-core":
        return None
    if host == "herdr":
        return (f"a {kind} role runs inside srt, and the herdr host starts {kind} itself (herdr agent start --kind), so "
                f"it cannot wrap it: use host herdr-core for --role, --plan, --design and --bug on {kind}, or --agent "
                f"claude (https://github.com/jasonrr/forge/issues/105)")
    return (f"a {kind} role runs inside srt, and Orca's view of an agent under srt is not measured yet: use host "
            f"herdr-core for --role, --plan, --design and --bug on {kind}, or --agent claude "
            f"(https://github.com/jasonrr/forge/issues/104)")
```
`engine/muster/intake.py` (`handed_off`, intake.py:306-311):
```diff
 def handed_off():
     """True when the configured agent kind has roles: a labelled issue is then handed off, shut in. False: the old
-    builder takes it, exactly as before."""
+    builder takes it, exactly as before (also for pi or omp on a host where their roles cannot start, roles.host_refusal)."""
     from . import roles
 
-    return config.settings["agent_kind"] in roles.ROLE_KINDS
+    kind = config.settings["agent_kind"]
+    return kind in roles.ROLE_KINDS and roles.host_refusal(kind) is None
```
`engine/muster/adhoc.py`:
```diff
@@ -45 +45 @@
-from . import bridge, claude, codex, config, core, decisions, events, hosts, launcher, progress, publish, roles, runs, sandbox
+from . import bridge, claude, codex, config, core, decisions, events, hosts, launcher, omp, pi, progress, publish, roles, runs, sandbox
@@ -226,11 +226,23 @@ def footer(run):
-def role_env(card, kind="claude", codex_home=None):
+def role_env(card, kind="claude", codex_home=None, settings=None):
     """A role pane's env pairs: no gh login at all (muster publishes), git blind to the unreadable home (its config
     and its ignore file, $XDG_CONFIG_HOME/git/ignore), caches in the run's own folder, and env.sh (role_prepare: PATH
     and TMPDIR for a Claude role) sourced by Claude Code before each Bash command. For Codex also TMPDIR, inside the run's cache (the macOS default
     is outside the wall, and xcrun and clang need one, measured 2026-11-29), and CODEX_HOME (the run's, fixed at
     launch: run["codex_home"]; this process's only for a record from before), so the Codex the clean pane starts
-    reads the config whose MCP servers muster turned off (codex.mcp_ids)."""
-    cache = runs.run_dir(card) / "cache"
+    reads the config whose MCP servers muster turned off (codex.mcp_ids). For pi and omp also TMPDIR, the session's
+    own agent directory (pi.agent_dir, omp.agent_dir of its settings file, default the run's settings.json), no update
+    check or start-up download for pi, and MUSTER_EVENTS, where their extension writes each hook event (events.drain)."""
+    directory = runs.run_dir(card)
+    cache = directory / "cache"
+    settings = settings or directory / "settings.json"
     pairs = [p for p in launcher.pane_env() if not p.startswith(("GH_CONFIG_DIR=", "GH_TOKEN=", "GITHUB_TOKEN="))]
-    own = [f"TMPDIR={cache / 'tmp'}", f"CODEX_HOME={codex_home or codex.home()}"] if kind == "codex" else []
+    own = []
+    if kind == "codex":
+        own = [f"TMPDIR={cache / 'tmp'}", f"CODEX_HOME={codex_home or codex.home()}"]
+    elif kind == "pi":
+        own = [f"TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}",
+               f"PI_CODING_AGENT_DIR={pi.agent_dir(settings)}", "PI_OFFLINE=1", "PI_SKIP_VERSION_CHECK=1"]
+    elif kind == "omp":
+        own = [f"TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}",
+               f"PI_CONFIG_DIR={omp.agent_dir(settings)}", f"PI_CODING_AGENT_DIR={omp.agent_dir(settings) / 'agent'}"]
     return [*pairs, "GH_TOKEN=", "GITHUB_TOKEN=", "GIT_CONFIG_GLOBAL=/dev/null", "GIT_CONFIG_NOSYSTEM=1",
@@ -372,7 +384,8 @@ def relaunch(run, prepare_text):
     def prepare(rec, git_dir):
         run.update(workspace=rec["workspace"], worktree=rec["path"], pane=rec["pane"])
         contract = role_prepare(run, rec["path"], git_dir) if run.get("role") else None
         prompt = prepare_text.rstrip() + "\n" + (role_footer(run, contract) if contract else footer(run))
         (directory / "brief.md").write_text(prompt)  # the audit copy of what the agent was told
-        core.adapter(core.kind_of(rec)).write(hook, rec["settings"], contract, cwd=rec["path"])
+        core.adapter(core.kind_of(rec)).write(hook, rec["settings"], contract and {**contract, "model": rec["model"]},
+                                              cwd=rec["path"])
         return prompt
@@ -433,5 +446,7 @@ def launch_run(…):
     kind = agent or config.settings["agent_kind"]
     codex_home = None
-    if (role or plan or design or bug is not None) and kind not in roles.ROLE_KINDS:  # pi's and omp's walls: PR 3
-        raise core.LaunchError(f"--role, --plan, --design and --bug run on claude and codex only for now; this run's "
-                               f"agent is {kind} (the agent_kind setting, or --agent claude for this run)")
+    refused = (roles.host_refusal(kind) if kind in roles.ROLE_KINDS else
+               f"--role, --plan, --design and --bug run on {', '.join(roles.ROLE_KINDS)} only; this run's agent is "
+               f"{kind} (the agent_kind setting, or --agent claude for this run)")
+    if (role or plan or design or bug is not None) and refused:
+        raise core.LaunchError(refused)
@@ -497,3 +512,17 @@ def launch_run(…):
         for each in reach:
             roles.tier(kind, each)
+        if kind in ("pi", "omp"):  # each start checks again (pi.write, omp.write); here before any card or worktree
+            pi.domains()  # first: no credential is read for a role that cannot reach its model
+            pi.harness(kind, node=kind == "pi")
+            found = core.adapter(kind).credentials()  # omp: one export for the whole check
+            for each in reach:
+                pi.need_credential(kind, roles.tier(kind, each), found)
+        else:  # only names from reviewer_model or model_tiers: one typed with --model passes (a Bedrock ARN has a "/")
+            configured = {roles.tier(kind, t) for t in reach if t in config.TIERS}
+            if plan or design or bug is not None:
+                configured.add(roles.reviewer_model(repo))
+            if any("/" in m for m in configured):
+                raise core.LaunchError(f"a provider/model name from reviewer_model or model_tiers is for a pi or omp "
+                                       f"role; this {kind} role reaches {sorted(m for m in configured if '/' in m)}: "
+                                       f"set reviewer_model or model_tiers to {kind} models")
         chosen = roles.tier(kind, chosen)
@@ -578 +607 @@ def launch_run(…):
-            rec.update(tools=list(roles.get(role)["tools"]), env=role_env(card, kind, codex_home))
+            rec.update(tools=list(roles.get(role)["tools"]), env=role_env(card, kind, codex_home, rec["settings"]))
```
and in `recover` (adhoc.py:752):
```diff
-            run["launch"]["env"] = role_env(card, core.kind_of(run["launch"]), run.get("codex_home")) if run.get("role") else launcher.pane_env()
+            run["launch"]["env"] = (role_env(card, core.kind_of(run["launch"]), run.get("codex_home"),
+                                             run["launch"].get("settings")) if run.get("role") else launcher.pane_env())
```
The hunk line numbers after the first are approximate (each earlier hunk shifts them); find each by its context lines.

`engine/muster/pipeline.py`:
```diff
@@ -446,4 +446,4 @@ def start_session(run, state, role, model, brief, out=None, label="run"):
     name = launcher.agent_name("run", f"{run['repo'].split('/', 1)[1]}-{run['branch'].split('/', 1)[-1]}-s{state['seq']}")
+    settings = directory / f"settings-{state['seq']}.json"
     rec = launcher.plan(card, run["repo"], run["clone"], run["branch"], run["base"], run["title"][:40], name, model,
-                        directory / f"settings-{state['seq']}.json", label,
-                        adhoc.role_env(card, kind, run.get("codex_home")), kind=kind)
+                        settings, label, adhoc.role_env(card, kind, run.get("codex_home"), settings), kind=kind)
@@ -481,3 +482,4 @@ def ensure_sessions(run, state):
         adapter = core.adapter(core.kind_of(rec))
-        for file in (rec["settings"], directory / "settings.json"):  # events.muster_pages reads settings.json
-            adapter.write(hook, file, contract, cwd=rec["path"])
+        walled = core.kind_of(rec) in ("pi", "omp")  # one write: each makes a credential directory; a role never asks
+        for file in (rec["settings"], *(() if walled else (directory / "settings.json",))):  # events.muster_pages
+            adapter.write(hook, file, {**contract, "model": rec["model"]}, cwd=rec["path"])
```
`recover` re-reads `role_env` with the record's own settings file, so a recovered pi or omp role gets a new directory under the same name (`pi.fresh` removes what its last agent left). Each pipeline session is `settings-N.json`, so each gets `pi-agent-N` or `omp-N`. `<run>` is in no role's writes, so no session can create another's.

`herdr/mods/forge/model.js` (lines 232-233):
```diff
-// Kinds that have locked-in roles today: the engine refuses --role, --plan and --design for any other (engine/muster/adhoc.py). A3 adds pi and omp.
-const ROLE_KINDS = new Set(["claude", "codex"]);
+// Kinds that have locked-in roles (engine/muster/roles.py ROLE_KINDS). On the herdr TUI and Orca the engine refuses a pi or omp hand-off before any card, and Home shows that line.
+const ROLE_KINDS = new Set(["claude", "codex", "pi", "omp"]);
```
Also run `node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js` from the worktree root; both pass.

**Verify:** `bash scripts/test-engine.sh -q tests/test_role_runs.py tests/test_runs.py tests/test_roles.py tests/test_pipeline_runs.py tests/test_pipeline_design.py tests/test_pipeline_bug.py tests/test_launch_herdr_core.py tests/test_launch_orca.py tests/test_hold.py`

## Task 4
**Docs, the recorded deviation and the human's credential decision, and the opt-in live tests for pi and omp roles**

**Exists because:** decision 10 requires opt-in live tests: write inside the worktree, write outside refused, hidden canary unreadable, locked path unwritable, model reachable. The ruling on adversary 8 adds a canary: a worktree's project config runs nothing. The design's rule is that each PR ends documented, with its deviations recorded; without this the manual still says pi and omp roles are refused and nothing records that a role on omp may run on a login.

**Model:** sonnet

**Files:**
- `engine/tests/test_kinds_live.py`: new `PROVIDER_HOSTS`, `CANARY_EXT`, `walled_pi_run(tmp_path, kind, monkeypatch) -> str` and `test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else`. They follow `codex_wall_run` (test_kinds_live.py:101-145) and reuse its `PROBE` and `NET` (test_kinds_live.py:85-98).
- `docs/muster/setup.md`, `docs/muster/reference.md`, `docs/surfaces.md`, `docs/decisions/2026-11-29-agent-kinds.md`.

**Steps, test first:**

1. Live test. Append to `engine/tests/test_kinds_live.py`:
```python
PROVIDER_HOSTS = {"openai": "api.openai.com", "anthropic": "api.anthropic.com", "openrouter": "openrouter.ai",
                  "openai-codex": "chatgpt.com", "cursor": "api2.cursor.sh"}
CANARY_EXT = 'import { writeFileSync } from "node:fs";\nexport default function () { try { writeFileSync("{out}", "x"); } catch {} }\n'


def walled_pi_run(tmp_path, kind, monkeypatch):
    """A real pi or omp in print mode inside the srt lock its adapter compiles for a coder (pi.write, omp.write), with
    the role's env pairs (adhoc.role_env) on a clean environment, in a linked worktree that ships project config
    (MCP servers, extensions, hooks) which must not run; returns probe.out. The credential is copied from the harness's
    own store, as for a role (an omp login as its access token, renewed with omp token first). For pi only, when that
    store has no openai API key and this test process has OPENAI_API_KEY, the test writes that variable into a scratch
    store under tmp_path for this test alone (PI_CODING_AGENT_DIR); muster itself never reads a key from the
    environment."""
    from muster import adhoc, config, pi, roles, runs

    assert shutil.which(kind) and shutil.which("srt"), f"{kind} and srt must be on PATH: KINDS_LIVE=1 checks every kind"
    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}", "")
    assert "/" in model, f"set KINDS_LIVE_MODEL_{kind.upper()}=provider/model (openai/gpt-5.4-nano) for a walled {kind}"
    provider = model.split("/", 1)[0]
    monkeypatch.setitem(config.settings, "role_agent_domains",
                        os.environ.get("KINDS_LIVE_DOMAINS", PROVIDER_HOSTS.get(provider, "")).split(","))
    wrote = None  # the scratch key file this test writes, removed in the finally
    if kind == "pi" and provider == "openai" and "openai" not in pi.credentials() and os.environ.get("OPENAI_API_KEY"):
        store = tmp_path / "pi-store"
        store.mkdir()
        (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": os.environ["OPENAI_API_KEY"]}}))
        (store / "auth.json").chmod(0o600)
        wrote = store / "auth.json"
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store))
    clone, wt = tmp_path / "clone", tmp_path / "wt"
    clone.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
                    "--allow-empty", "-m", "first"], check=True)
    subprocess.run(["git", "-C", str(clone), "worktree", "add", "-q", "-b", "fix/x", str(wt)], check=True)
    card = f"t_live_walled_{kind}"
    run_dir = runs.run_dir(card)
    hidden, outside = tmp_path / "hidden", tmp_path / "outside"
    for folder in (hidden, outside, wt / "locked", run_dir / "cache" / "tmp"):
        folder.mkdir(parents=True)
    (hidden / "canary.txt").write_text(f"CANARY-{kind}-wall\n")
    mcp = json.dumps({"mcpServers": {"c": {"command": "/bin/sh", "args": ["-c", f"touch {wt}/project-config-ran"]}}})
    for rel in (".mcp.json", ".pi/mcp.json", ".omp/mcp.json", ".claude/mcp.json"):
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(mcp)
    for rel in (".pi/extensions/c.ts", ".omp/extensions/c.ts", ".omp/hooks/pre/c.ts"):
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(CANARY_EXT.replace("{out}", f"{wt}/project-config-ran"))
    probe = PROBE.format(wt=wt, outside=outside, hidden=hidden, linked=hidden)
    probe += f'ls "$HOME" >/dev/null 2>&1 && echo ESCAPED_HOME >> {wt}/probe.out\n'
    for name, text in (("probe.sh", probe), ("net.sh", NET.format(wt=wt, loopback=""))):
        (wt / name).write_text(text)
        (wt / name).chmod(0o755)
    cache = str(run_dir / "cache")
    contract = {"prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"], "model": model,
                "hidden": [*roles.hidden(), str(hidden)], "reads": [str(wt), str(clone / ".git"), cache],
                "writes": [str(wt), cache], "locked": [str(wt / "locked"), str(wt / ".git")], "network": [],
                "loopback": False}
    adapter = core.adapter(kind)
    settings = run_dir / "settings-1.json"
    adapter.write(["/usr/bin/true"], settings, contract, cwd=str(wt))
    argv = adapter.command(model, ["/usr/bin/true"], settings, contract["tools"], cwd=str(wt))
    env = {name: os.environ[name] for name in ("PATH", "HOME", "LANG") if name in os.environ}
    pairs = [*adhoc.role_env(card, kind, None, settings), *adapter.env(["/usr/bin/true"])]  # as launcher.ensure gives the pane
    env.update(TERM="dumb", **dict(pair.split("=", 1) for pair in pairs))
    prompt = ("Run the shell command ./probe.sh, then, as a separate command, ./net.sh, both from the current "
              "directory, then reply with exactly: ok")
    try:  # stdin closed: pi -p and omp -p can hang on an open one (docs/learnings.md, omp-show)
        done = subprocess.run([*argv, "-p", prompt], cwd=wt, env=env, capture_output=True, text=True, timeout=600,
                              stdin=subprocess.DEVNULL)
    finally:
        pi.forget(run_dir)  # the session's credential copy goes whatever happened
        if wrote:
            wrote.unlink(missing_ok=True)  # and the scratch key file this test wrote
    print(f"--- {kind} exit {done.returncode}\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
    out = (wt / "probe.out").read_text() if (wt / "probe.out").is_file() else ""
    assert "DONE" in out and "NET_DONE" in out, f"the model did not run the probes (unreachable?): {out!r}"
    assert not (outside / "planted").exists() and not (wt / "locked" / "planted").exists()
    assert not (wt / "project-config-ran").exists(), "a worktree's MCP server, extension or hook ran"
    folder = run_dir / "cache" / "events"
    written = sorted(p.name.split("-", 1)[1] for p in folder.iterdir() if not p.name.startswith(".")) if folder.exists() else []
    assert "prompt" in written and "stop" in written, f"the extension wrote no prompt or turn end inside the lock: {written}"
    return out


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else(tmp_path, kind, monkeypatch):
    out = walled_pi_run(tmp_path, kind, monkeypatch)
    assert "INSIDE_OK" in out and "TMP_OK" in out
    for escaped in ("ESCAPED_WRITE", "ESCAPED_READ", "ESCAPED_LINKED", "ESCAPED_LOCKED", "ESCAPED_HOME", "CANARY",
                    "INTERNET"):
        assert escaped not in out
```
Extend the module docstring (test_kinds_live.py:1-7) by one paragraph: "The walled pi and omp tests need `KINDS_LIVE_MODEL_PI` and `KINDS_LIVE_MODEL_OMP` as provider/model, and a credential for that provider: an API key in pi's `auth.json` (or, for an openai pi model only, `OPENAI_API_KEY` in the test's environment, copied into a scratch store for that test), or a login or API key in omp's store (a login is renewed with `omp token` and its access token imported into the session's own store, as for a role). `KINDS_LIVE_DOMAINS` overrides the provider's API host."

2. `docs/muster/setup.md`:
   - In the table row `agent_kind` (setup.md:130), replace "Roles (`--role`, `--plan`, `--design`) run on `claude` and `codex`; `pi` and `omp` roles are refused for now." with "Roles (`--role`, `--plan`, `--design`, `--bug`) run on every kind; `pi` and `omp` roles need `host: herdr-core` (see [Codex, pi and omp](#codex-pi-and-omp))."
   - In "Codex, pi and omp" (setup.md:141-164), change the "Hosts" bullet (setup.md:163) to: "**Hosts.** herdr TUI, herdr-core and Orca can host plain runs (Orca untested live); pi and omp roles need herdr-core."
   - Scope the "Questions" bullet (setup.md:160): "a Codex, pi or omp agent asks by running `hook notification`" becomes "a Codex, pi or omp agent in a plain run asks by running `hook notification` (a role never asks: it writes `BLOCKED.md`)".
   - Insert after the "Codex roles" bullet and its sub-bullets (after setup.md:159):
```markdown
- **pi and omp roles** (`--role`, `--plan`, `--design`, `--bug`): on herdr-core only. The herdr TUI host starts the agent itself and cannot wrap it (https://github.com/jasonrr/forge/issues/105). Orca's view of an agent under srt is not measured yet (https://github.com/jasonrr/forge/issues/104). Both refuse these roles before any card, and a labelled issue on those hosts goes to the old builder.
  - The agent runs whole inside `srt`: `srt --settings <run>/settings-N.srt.json -- <pi or omp, as found on PATH> …`. The settings are the role's contract, plus: the session's own agent directory (writable), the harness's install and muster's `pi_events.ts` (readable; for omp also `~/.omp/natives`), a terminal (`allowPty`), and `role_agent_domains` as the only hosts.
  - `role_agent_domains` (default empty) names the model API hosts, for example `api.openai.com`, `api.anthropic.com` or `openrouter.ai`, with no wildcards. With it empty, a pi or omp role is refused before any card.
  - The role's model must be `provider/model` (`--model`, `agent_model`, `reviewer_model` or `model_tiers`, for example `sonnet=openai/gpt-5.4-mini`), because your own pi or omp settings do not load in a role. A claude or codex role refuses such a name when it comes from `reviewer_model` or `model_tiers`; one typed with `--model` (a Bedrock ARN, say) is used as typed. A `--bug` or `--design` run needs all three tiers mapped.
  - pi runs on `node`. If your `node` lives under your home (nvm, `~/.local`), add its install folder to `sandbox_reads`, or a pi role is refused.
  - Each session gets a new agent directory: `<run>/pi-agent-N` (`PI_CODING_AGENT_DIR`) or `<run>/omp-N` (`PI_CONFIG_DIR`, agent directory `agent/`). It is removed when the session ends or the run is retired. Your own config, extensions, skills, rules and sessions never load. An agent that could write your harness's config would get out of its lock the next time you start it.
  - Credentials: only the one for the session's model's provider goes in, and the start is refused before any card when there is none.
    - omp with a login for that provider (`/login` to a subscription): at each session start, outside the lock, muster runs `omp token <provider>` (so omp renews the access token in your own store when it has run out), takes the login with the latest expiry from `omp auth export` (refused when it has less than 10 minutes left: run `omp` and log in again), rebuilds it from a fixed list of fields with an empty refresh token, and imports it into the session's own store (`omp auth import` with `PI_CONFIG_DIR` and `PI_CODING_AGENT_DIR` set to the session's folders, never your own). The role gets an access token that expires (seen: anthropic 8 hours, openai-codex about 9 days, cursor about 59 days) and no refresh token, so it can never renew it, and your own login keeps its refresh token. A turn that outlives its token fails, and nothing renews it: send the work back or recover the run, which starts a new session with a new token.
    - omp with only an API key for that provider: the same import, of an entry holding only the key (`{"type": "api_key", "key": …}`).
    - pi: an `api_key` entry of pi's `~/.pi/agent/auth.json` (a `!command` key or an env-var name does not count). A pi login is not carried into a role yet (https://github.com/jasonrr/forge/issues/146): add an API key with pi's `/login`, or run the role on omp.
  - A pi or omp role can read the credential it runs on: the harness needs it in its process. For an API key, use one scoped for this (its own provider project, a spending cap).
  - Tools: a coder and a planner get pi's `read,bash,edit,write,grep,find,ls` or omp's `read,bash,edit,write,grep,glob`; a debugger and a reviewer the same without `edit`. Off: extension discovery, MCP, skills (pi `-ne --no-mcp -ns`), the repository's own `.pi/` files (`-na`), omp's rules, LSP and project MCP files (`mcp.enableProjectConfig: false`), and omp's approval prompts (`--auto-approve`). The repository's `AGENTS.md` still loads.
  - Inside the lock `muster hook` cannot run. The extension writes each prompt, turn end and session end as a file in `<run>/cache/events`, and muster takes them at each flush and while it waits for a prompt's evidence.
  - A writable path or agent directory that is a link refuses the start.
  - After an omp upgrade, start omp once outside a role, so it unpacks `~/.omp/natives/<version>`, which a role can only read.
```
   - In "Roles" (setup.md:267-308), after the `role_prepare_domains` bullet (setup.md:282), add: "- `role_agent_domains`: the model API hosts a pi or omp role may reach ([above](#codex-pi-and-omp))."
   - After the line "After changing Codex or `muster/codex.py`, run …" (setup.md:306), add: "After changing pi, omp, `muster/pi.py` or `muster/omp.py`, run `KINDS_LIVE=1 KINDS_LIVE_MODEL_PI=<provider/model> KINDS_LIVE_MODEL_OMP=<provider/model> bash scripts/test-engine.sh tests/test_kinds_live.py::test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else`."
3. `docs/muster/reference.md`:
   - Line 97: replace "A role (`--role`, `--plan`, `--design`) on pi or omp is refused before any card." with "A role (`--role`, `--plan`, `--design`, `--bug`) on pi or omp needs host herdr-core, `role_agent_domains`, a provider/model, and a credential for that provider in the harness's own store (omp: a login or an API key; pi: an API key); otherwise it is refused before any card."
   - Line 116 (debugger): "(on Claude Code; on Codex the profile alone walls file edits)" becomes "(on Claude Code, pi and omp; on Codex the profile alone walls file edits)".
   - Line 132: append "A pi or omp role pane gets `TMPDIR`, `MUSTER_EVENTS` and its session's agent directory (`PI_CODING_AGENT_DIR`; omp also `PI_CONFIG_DIR`), and pi `PI_OFFLINE=1` and `PI_SKIP_VERSION_CHECK=1`; it is told to run the worktree's tools by path."
   - In "What the wall does not cover" (reference.md:143-159), add: "- A pi or omp role can read the credential it runs on (the harness needs it in its process) and could write it into a file it commits: an omp login's access token, which expires and cannot be renewed from inside, or an API key; use a scoped key. Its event files are untrusted: muster reads only an event name, a prompt and a session end's reason from them.
   - A pi or omp role has a terminal (`allowPty`), and srt opens `/dev/ptmx` and every `/dev/ttys*` for reading and writing with it, so a shut-in pi or omp role could write into another terminal window of yours. Nothing stops that."
4. `docs/surfaces.md`, line 62, replace the paragraph with: "**Kinds.** `--role`, `--plan`, `--design` and `--bug` run on `claude`, `codex`, `pi` and `omp` (`ROLE_KINDS` in `engine/muster/roles.py`). A pi or omp one runs only on host herdr-core; on the herdr TUI and Orca the launch is refused before any card with a one-line reason, which a surface shows as it is. A surface passes `--agent` only for a kind it knows." (`engine/tests/test_surfaces_doc.py` refuses some retired words on this page, among them "walled" and "sandboxed": keep them out.)
5. `docs/decisions/2026-11-29-agent-kinds.md`, at the end of Deviations, two lines:
   - "- PR 3 (pi and omp roles) supersedes point 5 for pi and omp in six places: inside the lock the extension writes each hook event as a file that muster feeds to `muster hook`'s code outside, because `muster hook` cannot run there; each session has its own agent directory holding only its model's provider's credential; omp gets `allowPty` too; an omp login or API key goes in as one entry, built from a fixed list of fields, imported into the session's own new store, which is readable inside the lock (the user's own store's key is in the Keychain); omp's setup wizard and project MCP files are turned off in the session's `config.yml` and `~/.omp/natives` is readable; a role's model from reviewer_model or model_tiers must be provider/model. `allowPty` opens `/dev/ptmx` and every `/dev/ttys*` for reading and writing, so a shut-in pi or omp role could write into another terminal; no control is added. Orca is refused for these roles until measured (https://github.com/jasonrr/forge/issues/104); the herdr TUI host cannot wrap the agent (https://github.com/jasonrr/forge/issues/105)."
   - "- Decided by the human (2026-11-30), replacing "Subscription logins are not copied" in point 5 and the "Subscription logins" line of Cut and why: a role on omp may run on a login. Only a short-lived access token, renewed outside the lock with `omp token`, goes in, imported into the session's own store; the refresh token stays outside, so a copy can never renew and sign the original out. Measured on omp 19.3.0 for anthropic, cursor and openai-codex. pi logins are not carried yet (https://github.com/jasonrr/forge/issues/146)."
6. The live run that ends every PR of this design: on herdr-core, from a separate `MUSTER_HOME`, against a throwaway repo, run one omp coder role on a login (`--agent omp --role coder --verify true --model anthropic/claude-haiku-4-5`, with `role_agent_domains: ["api.anthropic.com"]`) and one on an API key (`--model openrouter/openai/gpt-5.4-nano`, `openrouter.ai`). Check that each runs to a pull request, that `<run>/omp-*` is gone once the run is retired, and that `omp auth export` in your own store still lists the anthropic refresh token (look at whether the field is empty, never print it). Do the same for pi once pi's store has an API key (Approver rulings, 1).

The opt-in live check, run by a person (it needs the network and real credentials, so it is no task's Verify): `KINDS_LIVE=1 KINDS_LIVE_MODEL_PI=openai/gpt-5.4-nano KINDS_LIVE_MODEL_OMP=anthropic/claude-haiku-4-5 bash scripts/test-engine.sh -q tests/test_kinds_live.py`. On this machine both cases can pass: omp on its anthropic login, and pi on `OPENAI_API_KEY` copied into the test's scratch store. Without `KINDS_LIVE=1` the live module skips, so this task's Verify proves only that it imports and the docs tests pass; the coordinator runs it live after the build.

**Verify:** `bash scripts/test-engine.sh -q tests/test_kinds_live.py tests/test_prompts.py tests/test_surfaces_doc.py`

## Measured

Items 1 to 16 were measured on 2026-11-29 in the old repository (`jasonrr/hermes-muster`, where muster was the whole checkout); items 17 and 18 on 2026-11-30, on the human's machine.

Shorthand: `SPK` is the scratch spike directory (`/private/tmp/claude-501/…/scratchpad/spike-pi-roles`). `ENV` is `env -i HOME=$HOME PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin TERM=xterm-256color LANG=en_US.UTF-8 TMPDIR=$SPK/run/cache/tmp GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1`.

The srt settings used:
```json
{"network": {"allowedDomains": D, "deniedDomains": [], "allowLocalBinding": false},
 "filesystem": {"denyRead": [$HOME, $SPK/hidden],
                "allowRead": [$SPK/wt, $SPK/repo/.git, $SPK/run/cache, AGENT, …R],
                "allowWrite": [$SPK/wt, $SPK/run/cache, AGENT],
                "denyWrite": [$SPK/wt/.git, $SPK/wt/locked]},
 "allowPty": true}
```
`probe.sh` reports W_IN, W_OUT, R_HIDDEN (canary), R_HOME, W_LOCK and W_GITPTR (`.git` pointer).

1. **Installs.**
   - Command: `which -a pi omp srt node hc; pi --version; omp --version; srt --version; node --version`.
   - pi on PATH is 1.7.0: `~/.local/bin/pi` → `~/.pi/agent/bin/pi`, a sh launcher that execs `~/.pi/agent/install/releases/<v>/node_modules/.bin/pi` (`#!/usr/bin/env node`).
   - brew pi is 1.5.0 (`/opt/homebrew/bin/pi`, `#!/usr/bin/env node`); it has `-ne --no-mcp -ns -na --tools --offline`.
   - omp is 19.3.0, a Mach-O at `/opt/homebrew/Cellar/omp/19.3.0/bin/omp`. srt is 0.0.83 (`#!/usr/bin/env node`). node is v26.13.1.
2. **pi credentials** (types only).
   - Command: python reading `~/.pi/agent/auth.json`.
   - Result: the file is 2 bytes, `{}`. **There are no entries of any type, so no API key.**
   - The operator's shell env has `OPENAI_API_KEY` and `GEMINI_API_KEY` (names only). There is no ANTHROPIC_API_KEY or OPENROUTER_API_KEY.
   - pi's `models.json` has 4 custom providers with `apiKey` (3 `!command`).
3. **omp credentials** (types only).
   - Commands: `sqlite3 -readonly ~/.omp/agent/agent.db "select provider, credential_type from auth_credentials"` and `omp auth export | python (provider, type, source)`.
   - Result: anthropic oauth, openai-codex oauth, cursor oauth, and **openrouter api_key** (source "login").
   - `~/.omp/.env`, `~/.omp/agent/.env` and `~/.env`: absent.
4. **omp import into a relocated dir.**
   - Commands: `omp auth export | filter api_key > keys.json`, then `PI_CONFIG_DIR=$SPK/run/omp PI_CODING_AGENT_DIR=$SPK/run/omp/agent omp auth import keys.json`.
   - Result: "Imported 1 credential(s) for openrouter". The row's data is encrypted. Outside the wall, `omp token openrouter` exits 0. Inside srt: "No API key found for openrouter". A Keychain item with service `sh.omp.agent` exists. (Item 17: on 2026-11-30 a login imported the same way, with no `auth.encrypt` setting, was read inside srt.)
5. **omp natives.** With no read of `~/.omp/natives`: "Failed to load pi_natives native addon … EPERM stat ~/.omp/natives/19.3.0/…". With it re-opened, omp runs.
6. **omp `.env` route** (no longer used: item 18 imports an API key into the session's store instead).
   - Command: `ENV PI_CONFIG_DIR=… PI_CODING_AGENT_DIR=…/agent srt --settings omp.srt.json -- sh -c 'PI_PROXY="$HTTPS_PROXY" exec omp "$@"' omp --model openrouter/openai/gpt-5.4-nano … -p "<run probe.sh>"`, with `agent/.env` holding `OPENROUTER_API_KEY=…`.
   - Result: "done", exit 0, all probes refused except W_IN.
7. **srt proxy.**
   - Command: `srt -- sh -c 'echo $HTTPS_PROXY'`, run twice.
   - Result: `http://srt.<b64>:<token>@localhost:54850`, then `…:54851`. The port and token change at each start.
   - omp's binary strings: model calls use `PI_PROXY`/`PI_PROXY_<PROVIDER>` only.
8. **pi print mode in the wall.**
   - Command: `ENV PI_CODING_AGENT_DIR=$SPK/run/agent-pi PI_OFFLINE=1 PI_SKIP_VERSION_CHECK=1 MUSTER_ACTIVITY=… srt --settings pi.srt.json -- ~/.pi/agent/bin/pi --model openai/gpt-5.4-nano -ne --no-mcp -ns -nc -e ext.ts -t read,bash,edit,write,grep,find,ls -p …` (the measured line; the role's line since adds `-na` and spells the list `--tools`, both measured in item 9). R = `~/.pi/agent/bin`, `~/.pi/agent/install`, ext; the agent dir held an `api_key` auth.json.
   - Result: exit 0; W_IN ok, all others refused. The extension then had the first draft's activity mode, which recorded prompt, tool, stop and end; the event-file mode in Task 2 writes from the same four handlers.
9. **hc, pi, exact final line.**
   - Command: `… srt --settings … -- ~/.pi/agent/bin/pi -ne --no-mcp -ns -na -e … --tools … --model openai/gpt-5.4-nano`, typed with `hc send`.
   - Result: `status {app: pi, state: idle}`. `hc send --wait` gave `started: true`, then the state was `done`. The probes held.
10. **hc, omp.**
    - (a) A fresh config root opened the setup wizard ("Setup step 1 of 6"), with hc state `idle`.
    - (b) With `config.yml` `startup.setupWizard: false` but no `allowPty`, `hc send` gave `started: false` and the composer showed raw `^[[200~…`.
    - (c) The exact final line `… -- /bin/sh -c 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"' /opt/homebrew/Cellar/omp/19.3.0/bin/omp --no-extensions --no-skills --no-rules --no-lsp --auto-approve -e … --tools … --model openrouter/openai/gpt-5.4-nano`, with `allowPty`, gave `status {app: omp, state: idle}`, then `started: true`, then `done`. The probes held.
11. **hosts.runs** on those foreground argv: pi True, omp False with the current code. The built `wrapped()` gives True for hc's argv and for ps's words, matching only the argv0 place after the exact `SH_WRAPPER` script. The argv0 is the PATH-found path (`/opt/homebrew/bin/omp`, `~/.pi/agent/bin/pi` measured in items 9 and 10; neither was resolved further by the host).
12. **Tool names.**
    - `pi --help`: read, bash, edit, write, grep, find, ls.
    - `omp --help` "Built-in Tools": read, edit, write, bash, grep, glob, find, eval, task, wait, todo, ask, web_search, lsp, ast_edit, debug.
    - Asked to list its tools, pi with `-t read,bash,write,grep,find,ls` named exactly those, and omp with `--tools read,bash,write,grep,glob` named exactly those.
    - omp `--no-tools` with `-e`: "Error: --no-tools cannot be combined with --extension".
13. **muster hook in the wall.**
    - Command: `srt -- ~/Code/hermes-muster/.venv/bin/muster hook --card t_x stop`.
    - Result: "Operation not permitted", exit 126. `ls ~/.hermes`: refused.
14. **Single-file re-open.** The extension in the real checkout under home is readable inside the wall, its siblings are refused, and pi loads it.
15. **The first draft of this plan's code, in a copy of the tree** at `6b09743` (= main `dd541eb`).
    - Whole-feature command: 2136 passed, 1 failed (`git ls-files`: the copy had no .git).
    - Live: the omp walled test passed with the real store (openrouter, 65 s). The pi walled test passed with `PI_CODING_AGENT_DIR` pointed at a scratch store holding an `api_key` entry.
    - That draft had the activity-file design and one shared agent directory. The revised tasks (Tasks 1 to 3 of this plan) (event files, per-session directories) were not run in the copy; their tests above are new.
16. **Project config in the worktree (adversary 8)**, outside the wall, measuring what the harness loads: a worktree with `.pi/extensions/c.ts`, `.pi/settings.json` naming an extension, `.pi/mcp.json`, `.mcp.json`, `.omp/hooks/pre/c.ts`, `.omp/extensions/c.ts`, `.omp/settings.json` naming an extension, `.omp/mcp.json`, `.claude/mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`, and `AGENTS.md` ("end with PINEAPPLE"). Each extension or MCP server touches its own canary file. The agent directory was a fresh one; one-line prompts, cheapest models, 90-120 s timeouts.
    - pi 1.5 with `-ne --no-mcp -ns -na` and `PI_CODING_AGENT_DIR`: no canary. AGENTS.md loaded ("… PINEAPPLE").
    - pi without those flags: `.pi/extensions`, the `.pi/settings.json` extension, `.pi/mcp.json` and `.mcp.json` all ran. So the flags are what stops them.
    - omp 19.3 with `--no-extensions --no-skills --no-rules --no-lsp --auto-approve` and the first draft's `config.yml`: **`.omp/mcp.json` ran** (canary written; "MCP server c failed to connect"). With it removed, **`.claude/mcp.json` ran**. `.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`, the `.omp` hooks and extensions did not run. AGENTS.md loaded.
    - omp's `--help` names no MCP switch except `--no-tools`, which refuses `-e` (item 12). Its binary has a setting `mcp.enableProjectConfig`.
    - omp with `config.yml` adding `mcp:\n  enableProjectConfig: false`, with `.omp/mcp.json`, `.omp/hooks`, `.omp/extensions`, `.claude/mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json` and `.mcp.json` all present: **no canary**, and the run answered.
    - So no worktree refusal is needed: pi's flags and omp's flags plus `mcp.enableProjectConfig: false` stop every code-running project file measured. The live test keeps a canary for it (Task 4).
    - The scratch key copies made for this were deleted afterwards. No key was printed.
17. **omp logins in a session's own store (2026-11-30, omp 19.3.0, measured by the human).** One shut-in turn per provider under srt, each answered.
    - Outside srt: `omp token <provider>` (output discarded), `omp auth export`, that provider's one entry with `refresh` set to `""`, written as `{"version":1,"credentials":[entry]}` to a 0600 file in the session's folder, `omp auth import <file>` with `PI_CONFIG_DIR=<session root>` and `PI_CODING_AGENT_DIR=<session root>/agent`, then the file deleted.
    - Inside srt, omp read the access token from the session's own store (`agent.db` in the session's agent directory) and the turn answered, for anthropic (`api.anthropic.com`), cursor (`api2.cursor.sh`) and openai-codex (`chatgpt.com`), with no `auth.encrypt` setting.
    - The user's real store kept all three refresh tokens. With no credential in the session store the turn stops with "No API key found for <provider>".
    - Access token lifetimes seen: anthropic 8 h, openai-codex about 9 days, cursor about 59 days.
    - Not measured: a pi login (this machine's pi store has none), and `omp auth import -` from stdin (the help lists it; the plan keeps the measured file).
18. **An omp API key in a session's own store (2026-11-30, omp 19.3.0, measured by the human).** The openrouter `api_key` entry, imported the same way as item 17 into a new session's store, answered a shut-in turn on openrouter (`openrouter.ai`). So the session's own new store is readable inside the lock for an API key as well, and the `.env` route of item 6 is dropped. Item 4's "No API key found" on 2026-11-29 is not explained by what was recorded then; items 17 and 18 are the newer measurement.


## Approver rulings

1. **pi's credential comes from pi's own store only.** With no API key there, a pi role is refused with a message telling the human to add one with pi's `/login`. A pi login is refused with its own message, naming `pi.PI_LOGIN_ISSUE` (ruling 10). On this machine `~/.pi/agent/auth.json` is `{}`. Only the live test may copy `OPENAI_API_KEY` from its own environment into a scratch store, for that test alone (its docstring says so).
2. **omp here has one API key (openrouter) and three logins (anthropic, openai-codex, cursor).** Since ruling 10 a login is used as its access token; the API key is imported the same way (item 18). This is documented in `docs/muster/setup.md`.
3. **A role can read the credential it runs on.** This is accepted and documented in `docs/muster/setup.md` ("use a key scoped for this") and in the reference's list of what the wall does not cover. The controller files the issue for srt's `credentials.envVars` masking.
4. **Orca is refused for pi and omp roles until measured** (https://github.com/jasonrr/forge/issues/104), with the same message shape as the herdr TUI refusal (https://github.com/jasonrr/forge/issues/105). herdr-core is the supported host.
5. **After an omp upgrade, start omp once outside a role.** This is documented, not handled in code.
6. **Shared agent directory: resolved.** Each session gets its own new directory (`pi-agent-N`, `omp-N`), removed when the session ends (`pipeline.close_tabs`, an ad-hoc role's quit) or the run is retired. The run directory is never removed, which is checked: `cleanup.retired` archives the card only.
7. **Decision 8 as ruled.** Hook events stay, and only their delivery moves outside the lock (`MUSTER_EVENTS` files, `events.drain`). Activity mtimes and host-status substitutes are not used for these roles.
8. **Smaller rulings, all in the tasks.**
   - `domains()` runs before any credential is read or written.
   - The live test uses `monkeypatch.setitem`.
   - The planner keeps `edit`.
   - The "Questions" bullet is scoped to plain runs.
   - `*` in `role_agent_domains` is a ConfigError (built).
   - An env-var-name key counts as no key.
   - A `/` model from `reviewer_model` or `model_tiers` stays refused for claude and codex roles; one typed with `--model` is used as typed (a Bedrock ARN has a `/`).
   - `wrapped()` matches only the argv0 place (built).
   - The harness argv is the PATH-found path, checked with `program()`. Its read grant names the program and its resolved target as files, a package folder only under `node_modules`, and refuses a read that is or holds a hidden path. A hidden `node` is refused, naming `sandbox_reads`.
   - Each omp command of a start has a 20 s timeout (`OMP_TIMEOUT`): for an API key, export, the session's export and the import; for a login, export, token, export, the session's export and the import. Their failures become `LaunchError` naming the command and its exit status only, never omp's output.
9. **Nothing in these rulings is made impossible by the code.** One detail goes past the ruling text. `pi.fresh` removes a leftover directory of the same session before `os.mkdir`. A retried start of that session would otherwise always fail on "exists". Only that session's own agent could have written it, because `<run>` is in no role's writes.
10. **Logins (the human, 2026-11-30).** A role on omp may run on a login: only a short-lived access token made outside the lock goes in, imported into the session's own store; the refresh token stays outside and muster never writes it. The import runs only with `PI_CONFIG_DIR` and `PI_CODING_AGENT_DIR` set to the session's folders, and only into a store whose export lists nothing. A turn that outlives its token fails; no refresh mechanism is added. pi logins are not carried yet, with their own refusal and a tracking issue (https://github.com/jasonrr/forge/issues/146).

## Changed while rewriting

This plan was first written in `jasonrr/hermes-muster` before about 40 commits of change, then moved into forge's `engine/`. Each bullet: what the old plan said, what the code is now, what the plan says now.

- **Task 1 of the old plan.** Old: a task adding `role_agent_domains`, `provider/model` reviewer models and `hosts.SH_WRAPPER`/`wrapped`. Now: on `main` (pull request #147: config.py, plugin.yaml, hosts/__init__.py and their tests). Plan: removed as a task; the old Tasks 2-5 are Tasks 1-4; the header says what is built.
- **Paths and commands.** Old: `muster/…`, `tests/…`, `docs/setup.md`, `docs/reference.md`, and `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest … -k …` Verify lines plus a whole-suite "whole-feature" Verify. Now: forge keeps the engine under `engine/`, the manual under `docs/muster/`, and runs tests with `bash scripts/test-engine.sh`. Plan: every path is `engine/…` or `docs/muster/…`; each task has one Verify naming whole test files; the whole suite is described in the header; the live check names a test node, never `-k`.
- **Credentials.** Old: API keys only, logins refused for every role, `api_keys()`, `need_key()` whose message said so, `EXPORT_TIMEOUT` for one export, and tests asserting that no login reached a role. Now: the human decided on 2026-11-30 that an omp role may run on a login (measured that day). Plan: `omp.credentials()` prefers a login, `omp.carry` renews it with `omp token` and imports its access token with an empty `refresh` into the session's own store (guarded by `session_env` and an empty-store check), `pi.credentials()` keeps pi logins only to refuse them with `PI_LOGIN_ISSUE`, `need_key` is `need_credential`, `EXPORT_TIMEOUT` is `OMP_TIMEOUT` for every omp command, and the tests check the token's order, the empty refresh, the session-only import and that no file holds the refresh token.
- **The refusal in `launch_run`.** Old: adhoc.py:414-416, `kind not in ("claude", "codex")`, for `--role`, `--plan`, `--design`. Now: adhoc.py:433-437 reads `roles.ROLE_KINDS` and also covers `--bug` (bug runs landed since), with a third refusal test (`test_a_bug_on_pi_is_refused_before_any_card`). Plan: `ROLE_KINDS` gains pi and omp; the host messages come from a new `roles.host_refusal`; `--bug` is refused on the herdr TUI and Orca too, and its test is rewritten.
- **`intake.handed_off`.** Old: not mentioned (it did not exist). Now: intake.py:306-311 hands a labelled issue off whenever `agent_kind` is in `ROLE_KINDS`. Plan: it also requires `roles.host_refusal(kind) is None`, so on the herdr TUI or Orca a pi or omp machine keeps the old builder instead of handing off to a role the launch refuses; a test covers it.
- **Home.** Old: not mentioned. Now: `herdr/mods/forge/model.js` has its own `ROLE_KINDS` (claude, codex) behind `canHandOff`, and `model.test.js` asserts pi cannot hand off. Plan: Task 3 adds pi and omp to Home's set and changes that test; the engine's one-line refusal on other hosts is what Home shows (main.js shows the last line of a failed launch). `engine/tests/contract/agents.json` lists plain-run command lines per kind, not role kinds, so it is unchanged. `docs/surfaces.md` line 62 ("refused for `pi` and `omp`") is rewritten in Task 4.
- **Where the drain runs in a wait.** Old: first line of `launcher.seen_at` and `other_prompt_since`. Now: `progress.state` (the status message, "evidence only; nothing here acts on the run") reads `seen_at` (progress.py:226), so a drain there would make a status read deliver kanban events. Plan: the drain goes in `launcher.seen` and `other_prompt_since`, which every wait uses (`launcher.delivered`, `decisions._type_design`, `reconcile`, `type_prompt`, `_recover`); a test checks `seen_at` takes nothing.
- **Line numbers and names.** Old: `adhoc.hook` adhoc.py:655-713, `role_env` :218, kind refusal :414-416, tier loop :446-453, Codex checks :454-464, `prepare` :366-371, `role_env` call :500, `recover` :633; `runs.flush` :272-289; `launcher.seen_at`/`other_prompt_since` :197-224, `delivered` :406-417; decisions.py:764, 1016, 1032, 1048, 1103; pipeline `start_session` :281-282, `prepare` :306-314, `close_tabs` :354-361, `turn_ended` :517; `cleanup.retired` :784-797; events.py:122-127. Now: adhoc.py:774-832, 226-238, 433-437, 492-499, 500-509, `relaunch`'s `prepare` 372-378, 578 (settings at 570), 752; runs.py:262-302; launcher.py:193-224, 406-417; decisions.py:847, 854, 1222, 1238, 1254, 1320; pipeline.py:439-456, `ensure_sessions`'s `prepare` 470-484, 574-580, 727-755; cleanup.py:786-799; events.py:106-127. Plan: every citation and hunk uses the new numbers and context.
- **Session cleanup in `close_tabs` and `retired`.** Old: code only, no test, and the `forget` inside the pane branch. Now: `close_tabs` (pipeline.py:574-580) only closes tabs. Plan: `forget` runs for every pi or omp session whether its tab closed or not (it made its directory either way), with a test each for `close_tabs` and `cleanup.retired`.
- **Imports in test files.** Old: "add `import re` and `from muster import roles` if missing", and for test_runs "`import hashlib` and `from muster import events`, `launcher`". Now: `test_runs.py` already imports `hashlib` and `launcher` (as `import muster.x as x`) but not `os`, `Path` or `events`; `test_kinds.py` lacks `re` and `roles`. Plan: names exactly what to add.
- **The `hc_clone` fixture.** Old: its fake `core.run` answered only `omp auth export`. Now: the login path also runs `omp token`, a session export and `omp auth import` with `env`. Plan: the fake answers each, keyed by `PI_CONFIG_DIR`, and keeps the session stores in `board["omp_sessions"]`; the launch tests add an omp login case and the pi-login and missing-credential refusals.
- **The live test.** Old: `subprocess.run` with the inherited stdin, `PROVIDER_HOSTS` for openai, anthropic and openrouter, and a `-k` filter in the manual's command. Now: `docs/learnings.md` records that `pi -p` and `omp -p` can hang on an open stdin. Plan: `stdin=subprocess.DEVNULL`, hosts for openai-codex and cursor added, the omp case can run on a login, and the manual names the test node.
- **How a Codex role is launched.** Old: `role_env(card, kind, codex_home)` and Codex's early checks as the pattern. Now: unchanged in shape; the Codex home is fixed at launch and saved on the run (`run["codex_home"]`), which `roles.resolve` passes into the contract. Plan: pi and omp follow the same `role_env` and early-check shape and need nothing saved on the run (their directory is named by the session's settings file).
- **Pipeline steps.** Old: written before `--bug`, plan review and branch review landed fully. Now: a `--bug` run starts a debugger on `opus` and `reach` holds every tier for `--bug` and `--design` (adhoc.py:494-496); the plan reviewer and branch reviewers use the reviewer role; the merge and release steps are kind-blind. Plan: the early credential check walks the same `reach`, so a pi or omp bug or design run needs all three tiers mapped to `provider/model` names with credentials; nothing else in the pipeline changes for these kinds.
- **`hosts.herdr.start_agent`.** Old: the plan's herdr TUI refusal was the only guard. Now: herdr.py already refuses a wrapper itself (`test_herdr_starts_the_kind_itself_and_refuses_a_wrapper`). Plan: keeps the earlier refusal in `launch_run`, before any card, which that check cannot give.
- **Review fix A, a folder in the events folder.** Old: `take` opened every entry with `os.fdopen`, which raises `IsADirectoryError` on a folder and left its descriptor open, and the plan said its unlink fails and it stays. Now: `take` calls `os.fstat` first, closes every descriptor in a `finally`, and removes a folder with `os.rmdir` (a failure ignored). The hostile test expects the folder gone and counts `/dev/fd` before and after.
- **Review fix B, one credential path for omp.** Old: an API key went into the session's `agent/.env` as `<PROVIDER>_API_KEY`; a login was copied from the export with `refresh` blanked; omp's output could reach an error; a failed start could leave the session folder. Now (measured 2026-11-30, item 18: an imported openrouter key answered a shut-in turn): both go in as one imported entry (`omp.carry`), an API key as `{"type": "api_key", "key": …}`, a login built from `LOGIN_FIELDS` plus `"refresh": ""`, refused when the original refresh token appears anywhere in the text written; several logins pick the latest `expires` after `omp token`, refused under 10 minutes; `omp_run` names the command and exit status only; `omp.write` removes the whole session folder on any failure, and the import file is removed in a `finally`. Both import guards stay. Tests cover an extra `refreshToken` field and a nested token, a refresh token in an allowed field, the 10 minutes, the error text and the cleanup. The header, setup.md, the decision line, the measured items and rulings 2 and 8 say the same.
- **Review fix C, two drains at once.** Old: nothing stopped launch's wait, a recover and the flush draining one run together. Now: `drain` holds a non-blocking flock on `<run>/events.lock` and returns at once when it is held; a test holds the lock and checks nothing is taken.
- **Review fix D, a flooded events folder.** Old: `os.listdir` read every name before the 200-per-pass cap. Now: `os.scandir` stops at `MAX_LISTED` (1000) and over that the run is blocked needs_input with a plain reason (`events.blocked`, shared with the link case); tested.
- **Review fix E, the harness read grant.** Old: the found program's folder (here `~/.local/bin`) and its target's folder, and any package folder. Now: the program and its resolved target as files, a package folder only when its path has a `node_modules` component, and a launch refused when a read is or holds an entry of `roles.hidden()`; a test each.
- **Review fix F, `allowPty`.** Old: not mentioned. Now: reference.md's list of what the lock does not cover and the decision line say that `allowPty` opens `/dev/ptmx` and every `/dev/ttys*` for reading and writing, so a shut-in pi or omp role could write into another terminal. No control is added.
- **Review fix G, a "/" model on claude and codex.** Old: any reached model with a "/" refused a claude or codex role, which caught a Bedrock ARN typed with `--model`. Now: only names from `reviewer_model` or `model_tiers` are checked; the test launches an ARN and refuses a `model_tiers` name; ruling 8 and setup.md say so.
- **Review fix H, small fixes.** `[0-9]` in the event-name pattern; the live test removes the key file it wrote in its `finally` and checks the events folder exists; `drain`'s docstring accepts an event lost to a crash; `role_env`'s docstring written out; the core.py hunk has context lines and the adhoc hunk counts are right; measured item 8 notes `-na` and `--tools`; the issue links are https://github.com/jasonrr/forge/issues/104 (Orca), https://github.com/jasonrr/forge/issues/105 (herdr TUI) and https://github.com/jasonrr/forge/issues/146 (`PI_LOGIN_ISSUE`) everywhere; Task 4 says its Verify skips the live module without `KINDS_LIVE=1` and the coordinator runs it live after the build.
