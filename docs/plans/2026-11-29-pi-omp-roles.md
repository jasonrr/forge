# Plan: pi and omp roles (agent kinds, PR 3)

> **Moved from `jasonrr/hermes-muster#123`, closed unmerged at the cutover.** In forge, muster is the folder `engine/`. Read this plan with these changes:
> 1. Every source, test and prompt path gains the prefix `engine/` (`muster/pi.py` is `engine/muster/pi.py`). The manual is `docs/muster/`. `docs/decisions/`, `docs/learnings.md` and `docs/review-lenses.md` are at forge's root. The design is `docs/decisions/2026-11-29-agent-kinds.md`.
> 2. Every pytest command runs as `bash scripts/test-engine.sh <the same test paths and flags>`. Never run pytest from forge's root.
> 3. The engine's rules are `engine/AGENTS.md`. The pull request is opened against `jasonrr/forge` and squash merged.
> 4. Task 1 is built (commit 7841d29, in this branch's history). Before the next task, run `git merge origin/main` once the cutover is on `main`. The manual and the records moved there, and git follows the renames.

**Goal:** a walled role (`--role`, `--plan`, `--design`) runs on pi and omp on herdr-core: the harness starts whole inside `srt` with the role's contract (`roles.resolve`), on a fresh agent directory per session that holds only the API key its model needs, with a per-role tool list. Its hook events still reach `muster hook`'s code: the extension writes each one as a file in the run's cache, and muster feeds those files through that code outside the wall. The refusal in `adhoc.launch_run` is lifted for herdr-core, and kept with its own message for the herdr TUI host and for Orca.

**Design:** `docs/decisions/2026-11-29-agent-kinds.md` (point 5 "pi, omp", "Cut and why", Deviations incl. the PR 2 lines). The approver's decisions for PR 3 are implemented as given, with the rulings at the end of this plan. Where a measurement changed a detail, the task says so and Task 5 records it as a deviation.

**Branch:** `feat/pi-omp-roles`, cut from `main` at `dd541eb` (#120 merged).

**Whole-feature verify:** `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest -q -p no:cacheprovider -k "not sigterm and not pane_answering_as_the_hook"`

## How the hard parts are answered

**Decision 8: the hook events stay, and only their delivery moves outside the wall.** `muster hook --card <card> <event>` (`adhoc.hook`, adhoc.py:655-713) cannot run inside srt. The program (`~/.local/bin/hermes`, the Hermes venv, or the checkout's `.venv`), `run.json`, the outbox and the board are all under paths `roles.hidden()` hides (measured: exit 126 "Operation not permitted", item 13). So under a role the pane has `MUSTER_EVENTS=<run>/cache/events`. The extension writes each event there as one file, instead of running the hook. The file is named `<21-digit counter>-<prompt|stop|session-end>` and holds the JSON payload it would have piped to `muster hook`. It is written under a dot-name, then renamed. Every role already writes `{cache}` (roles.py:16-69), so the wall gains nothing.

Outside the wall one function, `events.drain(directory)` (Task 3), lists that folder in name order. It feeds each file through the same code `muster hook` runs: `adhoc.hook`'s body, split out as `adhoc.handle(card, event, raw)` and called in process. It deletes each file as it takes it. It is called in two places:
- (a) at the start of every flush pass over a run (`runs.flush`, runs.py:272-289, before `drain(card)`, `pipeline.advance` and `adhoc.reconcile`);
- (b) inside every wait that polls prompt evidence. That wait is `launcher.seen_at` and `launcher.other_prompt_since` (launcher.py:197-224). They sit under `launcher.delivered` (the launch's own wait, launcher.py:406-417) and under `decisions.type_prompt`, `_type_design` and `reconcile` (decisions.py:764, 1016, 1032, 1048, 1103).

No new process, socket or state besides the files. Cut test, next to the function: without it a walled pi or omp role has no prompt evidence, no stop and no session end. The reviews' three p1s on the old design all came from having none: a send-back never confirmed, a wait card never closed, and a stop taken from host idle. Each is fixed by the real event arriving. `progress.walled()`, `cache/activity` mtimes and every host-status substitute are gone from this plan. The host's gone-agent check (`adhoc.reconcile`) stays, as for every run.

The folder is the agent's to write, so the drain treats every file as hostile. Task 3 lists the checks, and states for each consumer what a forged event can cause. No consumer reached from `adhoc.handle` uses a payload field as a path or command: `cwd` is read only by `events.hook`'s issue-run branch (events.py:495, 507), which a `--card` hook never reaches. Even so, the drain rebuilds the payload from a whitelist, so `cwd`, `transcript_path`, `session_id`, `tool_input` and anything else never reach that code.

**Decision 7: by-path stays.** pi is a `#!/usr/bin/env node` script (the brew bundle and the managed release bin both, measured). Putting the worktree's `node_modules/.bin` first on the srt-wrapped process's `PATH` would let a repository's `node_modules/.bin/node` run pi itself, which decision 7 forbids. The wrapped program is the PATH-found path whose basename is the kind, with no `realpath` in argv, so `hosts.runs` still recognises it. On this machine `/opt/homebrew/bin/pi` resolves to `…/dist/bundle/cli.js`, which `hosts.runs` would not recognise. The read grant covers the resolved package directory. `prompts/role-tool-paths.md` (adhoc.py:269-278) keeps telling the agent to run the worktree's tools by path.

**What a measurement changed from the decision text.** These are recorded as a deviation in Task 5.
- omp needs `allowPty` too. Without it, omp's TUI shows the typed brief as raw `^[[200~…` and never starts the turn (hc `started: false`).
- omp's stored keys are encrypted with a Keychain key (service `sh.omp.agent`) that a walled omp cannot reach. So the key comes from `omp auth export`, filtered to `api_key` and to the session's provider, and is written as a `<PROVIDER>_API_KEY=` line in the session's `agent/.env`.
- A new omp config root opens a setup wizard that hc reports as `idle`. The session's `config.yml` sets `startup.setupWizard: false` and `startup.checkUpdate: false`. omp loads its native addon from `~/.omp/natives`, so that folder is re-opened for reading.
- omp runs a worktree's `.omp/mcp.json` and `.claude/mcp.json` servers even with all its `--no-*` flags (measured, item 16). The session's `config.yml` also sets `mcp.enableProjectConfig: false`, measured to stop all of them. pi's `-ne --no-mcp -ns -na` already stops every project file measured.
- omp's `PI_PROXY` line is `/bin/sh -c 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"' <omp path> …`. `hosts.runs` learns that exact shape (Task 1).
- A role's model must be written `provider/model`. The user's settings, where a default would come from, do not load, and the provider names the one key to copy.

## Task 1
**role_agent_domains, provider/model reviewer models for pi and omp, and hosts.runs knows omp's wrapper**

**Exists because:** decision 1 adds `role_agent_domains`, validated like the other domain lists. A `"*"` entry would leave the role with no network wall, so it is refused. `reviewer_model` must accept `openai/gpt-5.4-mini`, as `model_tiers` already does (config.py:179-182), because a pi or omp role needs provider/model. What a claude or codex run accepts does not change: Task 4 refuses a `/` model on those kinds at launch. omp's role line puts `/bin/sh -c` after srt's `--`, and `hosts.runs` (hosts/__init__.py:144-157) would read that pane as "not omp". Then `herdr_core.shape` returns None, `adhoc.reconcile` ends the run, and `orca.quiet` refuses cleanup.

**Model:** sonnet

**Files:**
- `muster/config.py`: `DEFAULTS["role_agent_domains"] = []`. In `require()`, the list-of-strings loop (config.py:166) and the bare-domain check (config.py:186-188, the pattern to follow) also cover `role_agent_domains`. An agent-domain entry containing `*` is a ConfigError. The `reviewer_model` regex allows `/` (config.py:177).
- `plugin.yaml`: `role_agent_domains` after `role_prepare_domains` (plugin.yaml:35).
- `muster/hosts/__init__.py`: new constant `SH_WRAPPER: str` and `def wrapped(rest: list[str], kind: str) -> bool`. `runs(argv, kind)` calls it.
- `tests/test_config.py`, `tests/test_herdr_core.py`.

**Steps, test-first:**

1. Tests (red: `role_agent_domains` is not a setting yet, and the omp lines read False). In `tests/test_config.py`, add to the `test_require_rejects_bad_role_settings` parameters (test_config.py:274-295):
```python
    ("role_agent_domains", ["https://api.openai.com"], "role_agent_domains"),
    ("role_agent_domains", [7], "role_agent_domains"),
    ("role_agent_domains", ["*"], "role_agent_domains"),
    ("role_agent_domains", ["*.openai.com"], "role_agent_domains"),
```
add after that test:
```python
def test_agent_domains_and_a_provider_model_for_a_reviewer_are_accepted():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, role_agent_domains=["api.openai.com"],
                           reviewer_model=["o/a=openai/gpt-5.4-mini"])
    config.require()
    assert config.DEFAULTS["role_agent_domains"] == []
```
and add `"role_agent_domains"` to the key tuple of `test_role_settings_are_in_the_plugin_schema` (test_config.py:309-313). In `tests/test_herdr_core.py`, append to the `test_runs_names_the_agent_only_as_program_script_or_wrapped_command` parameters (test_herdr_core.py:165-182):
```python
    # an omp role's line (muster/omp.py), as hc shows it and as ps's words (orca.quiet splits them)
    (["node", "/opt/homebrew/bin/srt", "--settings", "x.json", "--", "/bin/sh", "-c",
      'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"', "/opt/homebrew/bin/omp", "--tools", "read"], "omp", True),
    ('node /opt/homebrew/bin/srt --settings x.json -- /bin/sh -c PI_PROXY="$HTTPS_PROXY" exec "$0" "$@" '
     '/opt/homebrew/bin/omp --tools read'.split(), "omp", True),
    # only the word in the wrapper's argv0 place: never a later argument
    (["srt", "--", "/bin/sh", "-c", 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"', "/bin/zsh", "omp"], "omp", False),
    (["srt", "--", "/bin/sh", "-c", "exec omp", "omp"], "omp", False),
    (["srt", "--", "/bin/sh", "-c", 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"', "/opt/homebrew/bin/pi"], "omp", False),
    (["srt", "--", "/opt/homebrew/bin/pi", "--model", "omp"], "omp", False),
    (["sh", "-c", "x", "omp"], "omp", False),
    (["git", "log", "--", "sh", "-c", "omp"], "omp", False),
    # pi by its PATH name, never its resolved cli.js (pi.harness keeps the PATH-found path)
    (["node", "/opt/homebrew/bin/srt", "--", "/opt/homebrew/bin/pi", "-ne"], "pi", True),
    (["node", "/opt/homebrew/bin/srt", "--", "/opt/homebrew/lib/node_modules/x/dist/bundle/cli.js", "-ne"], "pi", False),
```
2. Implementation. `muster/config.py`:
```diff
@@ -35,6 +35,7 @@
     "sandbox_reads": [],  # extra paths every role may read (a toolchain under your home); home is unreadable otherwise
     "role_prepare": [],  # ["owner/name=command"]: run once per worktree, inside the wall, before a role starts
     "role_prepare_domains": ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"],  # all role_prepare may reach
+    "role_agent_domains": [],  # ["api.openai.com"]: the model API hosts a pi or omp role reaches; empty refuses those roles
     "reviewer_model": [],  # ["owner/name=model"]: the reviewer role's model for that repo; default sonnet
     "model_tiers": [],  # ["sonnet=gpt-6.2-sol"]: what haiku, sonnet, opus mean for a role or pipeline on another kind
     "project_owner": "",  # "" → no GitHub Project move; else with project_number: `gh project view <number> --owner <owner>`
@@ -163,7 +164,8 @@
             raise ConfigError(f"muster: auto_approvers[{i}] {what}")
     if not isinstance(settings["srt_bin"], str) or not settings["srt_bin"].strip():
         raise ConfigError("muster: srt_bin must be a command name or path")
-    for key in ("sandbox_reads", "role_prepare", "role_prepare_domains", "reviewer_model", "model_tiers"):
+    for key in ("sandbox_reads", "role_prepare", "role_prepare_domains", "role_agent_domains", "reviewer_model",
+                "model_tiers"):
         if not isinstance(settings[key], list) or not all(isinstance(v, str) and v.strip() for v in settings[key]):
             raise ConfigError(f"muster: {key} must be a list of non-empty strings")
     if not all(Path(p).expanduser().is_absolute() for p in settings["sandbox_reads"]):
@@ -174,7 +176,8 @@
             raise ConfigError(f"muster: role_prepare entry {item!r} is not owner/name=command")
     for item in settings["reviewer_model"]:
         slug, eq, model = item.partition("=")
-        if not eq or not SLUG.match(slug) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", model.strip()):
+        # "/": a pi or omp role's provider/model; adhoc.launch_run refuses it for claude and codex
+        if not eq or not SLUG.match(slug) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", model.strip()):
             raise ConfigError(f"muster: reviewer_model entry {item!r} is not owner/name=model")
     for item in settings["model_tiers"]:
         name, eq, model = item.partition("=")
@@ -183,9 +186,13 @@
     names = [item.partition("=")[0].strip() for item in settings["model_tiers"]]
     if len(set(names)) < len(names):
         raise ConfigError("muster: model_tiers names a tier twice")
-    for domain in settings["role_prepare_domains"]:
-        if not re.fullmatch(r"[A-Za-z0-9*][A-Za-z0-9.*-]*", domain):
-            raise ConfigError(f"muster: role_prepare_domains entry {domain!r} is not a bare domain")
+    for key in ("role_prepare_domains", "role_agent_domains"):
+        for domain in settings[key]:
+            if not re.fullmatch(r"[A-Za-z0-9*][A-Za-z0-9.*-]*", domain):
+                raise ConfigError(f"muster: {key} entry {domain!r} is not a bare domain")
+    for domain in settings["role_agent_domains"]:  # cut test: "*" would leave a pi or omp role with no network wall
+        if "*" in domain:
+            raise ConfigError(f"muster: role_agent_domains entry {domain!r} has a wildcard: name each API host")
     wf = workflow_path()
     if not wf.is_file() or not wf.read_text().strip():
         raise ConfigError(f"muster: workflow prompt file missing or empty: {wf}")
```
`plugin.yaml`:
```diff
@@ -33,6 +33,7 @@
   role_prepare_domains: {type: list, default: [pypi.org, files.pythonhosted.org, registry.npmjs.org], description: "The only domains role_prepare may reach"}
+  role_agent_domains: {type: list, default: [], description: "The model API hosts (api.openai.com) a pi or omp role may reach, no wildcards; empty refuses pi and omp roles"}
   reviewer_model: {type: list, default: [], description: "owner/name=model: the reviewer role's model for that repo; default sonnet"}
```
`muster/hosts/__init__.py`:
```diff
@@ -144,8 +144,9 @@
 def runs(argv, kind):
     """True when a command is kind's agent: its program is kind (`claude …`, `/opt/homebrew/bin/codex …`); or its
     program is an interpreter whose script is kind or a script named for it (`node /opt/homebrew/bin/pi`,
-    `bun …/omp.js`); or, for an interpreter or `srt`, the word right after a literal `--` is kind (a wrapper:
-    `node …/srt --settings x.json -- pi …`). Any other word is an argument (`vim pi`, `git log -- codex`), never the agent."""
+    `bun …/omp.js`); or, for an interpreter or `srt`, the command right after a literal `--` is kind (a wrapper:
+    `node …/srt --settings x.json -- pi …`, or omp's role line, wrapped()). Any other word is an argument
+    (`vim pi`, `git log -- codex`), never the agent."""
     if not argv:
         return False
     first = argv[0].rsplit("/", 1)[-1]  # not program(): a path may hold a space
@@ -153,5 +154,17 @@
         return True
     if INTERPRETERS.fullmatch(first) and len(argv) > 1 and program(argv[1]).split(".", 1)[0] == kind:
         return True
-    return (INTERPRETERS.fullmatch(first) or first == "srt") and any(
-        word == "--" and i + 1 < len(argv) and program(argv[i + 1]) == kind for i, word in enumerate(argv))
+    return bool((INTERPRETERS.fullmatch(first) or first == "srt") and any(
+        word == "--" and i + 1 < len(argv) and wrapped(argv[i + 1:], kind) for i, word in enumerate(argv)))
+
+
+# omp's role line after srt's `--` (muster/omp.py): copies the wall's proxy into PI_PROXY, then runs omp as $0.
+SH_WRAPPER = 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"'
+
+
+def wrapped(rest, kind):
+    """The command after srt's `--` is kind: kind itself, or `sh -c SH_WRAPPER <kind's path> …`, matched only in the
+    argv0 place after that exact script, as one word (hc's argv) or split into words (ps, orca.quiet)."""
+    if program(rest[0]) == kind:
+        return True
+    if program(rest[0]) != "sh" or rest[1:2] != ["-c"]:
+        return False
+    script = SH_WRAPPER.split()
+    after = 3 if rest[2:3] == [SH_WRAPPER] else 2 + len(script) if rest[2:2 + len(script)] == script else None
+    return after is not None and after < len(rest) and program(rest[after]) == kind
```

**Verify:** `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_config.py tests/test_herdr_core.py tests/test_hosts.py tests/test_orca.py tests/test_cleanup_orca.py tests/test_cleanup_herdr_core.py`. All of them pass at the end of this task; nothing else is red.


## Task 2
**pi and omp adapters wall a role inside srt on a fresh agent directory per session, and the extension writes event files there**

**Exists because:** decisions 1 to 4 and 8, and the rulings on adversary findings 5, 6, 7, 8, 9 and 11. A role's launch line is `srt --settings <run>/settings-N.srt.json -- <PATH-found harness> …`. The srt settings are `sandbox.profile(contract)` plus the harness's needs. Each session gets a new agent directory beside its settings file, created with `os.mkdir`. It holds only the API key of its model's provider, written once with `O_EXCL|O_NOFOLLOW` and mode 0600. The tool list is mapped per role. Each start refuses, before writing any key: an empty domain list, then a harness path that `hosts.runs` would not recognise or whose `node` is hidden, then a model with no provider or no key, then a link in a writable path. Inside the wall the extension writes event files (`MUSTER_EVENTS`) instead of running `muster hook`.

**Model:** sonnet

**Files:**
- `muster/core.py`: `run(argv, env=None, timeout=300)`. The 300 s stays the default; only omp's export passes a shorter one (core.py:179-186).
- `muster/pi.py` (whole file below). It follows `codex.write`/`codex.command` (codex.py:91-145): `write` saves the launch line in the settings file and `command` reads it. It reuses `sandbox.profile` (sandbox.py:28-36) and `sandbox.srt` (sandbox.py:20-25). The link refusal follows codex.py:109-115 (aa09478). New signatures:
  - `agent_dir(settings) -> Path`
  - `harness(kind, node=True) -> tuple[str, list[str]]`
  - `domains() -> list[str]`
  - `provider(kind, model) -> str`
  - `need_key(kind, model, providers) -> str`
  - `api_keys() -> dict`
  - `fresh(kind, contract, agent: Path) -> Path`
  - `secret(path: Path, text: str) -> None`
  - `profile(contract, agent, reads) -> dict`
  - `save_role(settings, contract, agent, reads, head, tools) -> None`
  - `forget(directory, settings=None) -> None`
  - `write`, `command` and `env` keep the adapter contract (core.py:37-44). `write` reads the session's model from `contract["model"]`, which both callers add (Task 4).
- `muster/omp.py` (whole file below): `agent_dir(settings) -> Path` (the config root; `agent/` in it) and `api_keys() -> dict[str, str]`, plus the adapter contract.
- `muster/pi_events.ts`: `MUSTER_EVENTS` mode (`save(event, payload)`), checked first in `hook()` (pi_events.ts:11).
- `tests/test_kinds.py`: appended tests. They reuse `CONTRACT` (test_kinds.py:141), `DRIVER` and `node_strips_types` (test_kinds.py:95-117).

**Steps, test-first:**

1. Tests (red: `pi.write` writes nothing for a role and `pi.command` ignores `tools`). Append to `tests/test_kinds.py`:
```python
PI_CONTRACT = {**CONTRACT, "prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
               "model": "openai/gpt-5.4-mini"}
OMP_MODEL = "openrouter/openai/gpt-5.4-nano"


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """pi, omp, node and srt on PATH under tmp_path; pi's store and omp's export each hold API keys and a login."""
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
                                                 "anthropic": {"type": "oauth", "access": "a", "refresh": "r"},
                                                 "local": {"type": "api_key", "key": "!security find-generic-password"},
                                                 "groq": {"type": "api_key", "key": "GROQ_API_KEY"}}))
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store))
    monkeypatch.setitem(config.settings, "role_agent_domains", ["api.openai.com"])
    exported = {"version": 1, "credentials": [
        {"provider": "openrouter", "credential": {"type": "api_key", "key": "sk-or-test", "source": "login"}},
        {"provider": "groq", "credential": {"type": "api_key", "key": "sk-groq"}},
        {"provider": "anthropic", "credential": {"type": "oauth", "access": "a", "refresh": "r"}}]}
    asked = []

    def fake_run(argv, env=None, timeout=300):
        if argv[1:] != ["auth", "export"]:
            pytest.fail(f"unexpected command {argv}")
        asked.append(timeout)
        return json.dumps(exported)
    monkeypatch.setattr(core, "run", fake_run)
    return {"bin": folder, "exports": asked}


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
                       "allowRead": [*CONTRACT["reads"], str(agent), str(harness["bin"]), str(pi.EXTENSION)],
                       "allowWrite": [*CONTRACT["writes"], str(agent)], "denyWrite": ["/Users/me/wt/.git"]},
        "allowPty": True}


def test_pis_read_grant_covers_its_resolved_package_and_its_managed_install(tmp_path, monkeypatch):
    package = tmp_path / "lib" / "node_modules" / "pi-coding-agent"
    (package / "dist" / "bundle").mkdir(parents=True)
    (package / "package.json").write_text("{}")
    (package / "dist" / "bundle" / "cli.js").write_text("#!/usr/bin/env node\n")
    managed = tmp_path / "home" / ".pi" / "agent"
    (managed / "install").mkdir(parents=True)
    (managed / "bin").mkdir()
    (managed / "bin" / "pi").write_text("#!/bin/sh\n")
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "node").write_text("#!/bin/sh\n")
    (folder / "node").chmod(0o755)
    for target, want in ((package / "dist" / "bundle" / "cli.js", [str(folder), str(package / "dist" / "bundle"), str(package)]),
                         (managed / "bin" / "pi", [str(folder), str(managed / "bin"), str(managed / "install")])):
        (folder / "pi").unlink(missing_ok=True)
        (folder / "pi").symlink_to(target)
        target.chmod(0o755)
        monkeypatch.setenv("PATH", str(folder))
        assert pi.harness("pi") == (str(folder / "pi"), want)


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
                                          ("anthropic/claude-haiku-4-5", "no API key for anthropic"),
                                          ("local/qwen", "no API key for local"),
                                          ("groq/llama", "no API key for groq")])
def test_a_pi_role_without_a_provider_or_its_api_key_is_refused_and_no_key_is_written(harness, tmp_path, model, match):
    with pytest.raises(core.LaunchError, match=match):
        pi.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": model})
    assert not (tmp_path / "run" / "pi-agent-1").exists()


@pytest.mark.parametrize("adapter", [pi, omp])
def test_a_pi_or_omp_role_with_no_agent_domains_is_refused_before_any_key_is_read_or_written(
        harness, tmp_path, monkeypatch, adapter):
    monkeypatch.setitem(config.settings, "role_agent_domains", [])
    with pytest.raises(core.LaunchError, match="role_agent_domains"):
        adapter.write(HOOK, session(tmp_path), {**PI_CONTRACT, "model": OMP_MODEL})
    assert not (tmp_path / "run").exists() and harness["exports"] == []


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


def test_an_omp_role_copies_the_walls_proxy_and_gets_only_its_providers_key_from_one_short_export(harness, tmp_path):
    from muster import hosts

    settings = session(tmp_path)
    omp.write(HOOK, settings, {**PI_CONTRACT, "model": OMP_MODEL})
    argv = omp.command(OMP_MODEL, HOOK, settings, PI_CONTRACT["tools"])
    assert argv[3:9] == ["--", "/bin/sh", "-c", hosts.SH_WRAPPER, str(harness["bin"] / "omp"), "--no-extensions"]
    assert "--auto-approve" in argv and hosts.runs(argv, "omp")
    root = tmp_path / "run" / "omp-1"
    env_file = root / "agent" / ".env"
    assert env_file.read_text() == "OPENROUTER_API_KEY=sk-or-test\n" and env_file.stat().st_mode & 0o777 == 0o600
    assert (root / "agent" / "config.yml").read_text() == omp.CONFIG and "enableProjectConfig: false" in omp.CONFIG
    assert harness["exports"] == [omp.EXPORT_TIMEOUT]
    wall = json.loads(settings.with_suffix(".srt.json").read_text())
    assert str(root) in wall["filesystem"]["allowWrite"]
    assert str(Path.home() / ".omp" / "natives") in wall["filesystem"]["allowRead"]


@pytest.mark.parametrize("failure", [core.CommandError("omp auth: no answer in 20 s"), "not json"])
def test_an_omp_export_that_fails_is_a_launch_error_naming_it(harness, tmp_path, monkeypatch, failure):
    def fake_run(argv, env=None, timeout=300):
        if isinstance(failure, Exception):
            raise failure
        return failure
    monkeypatch.setattr(core, "run", fake_run)
    with pytest.raises(core.LaunchError, match="omp auth export failed"):
        omp.api_keys()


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
    assert all(re.fullmatch(r"\d{21}-(prompt|stop|session-end)", n) for n in names)  # no dot-name left behind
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
Add `import re` and `from muster import roles` to the test module's imports if missing.

2. `muster/core.py`:
```diff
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
```

3. `muster/pi.py`, whole file:
```python
"""pi: the pi coding agent as a muster agent (docs/decisions/2026-11-29-agent-kinds.md).

pi has no hooks file and never asks for approval. One TypeScript extension beside this module (pi_events.ts), loaded
per run with -e, reports each prompt, tool result, settled turn and shutdown in Claude Code's hook shape (measured
2026-11-29, pi 1.5 and 1.7). A plain run's extension runs `$MUSTER_HOOK <event>`; the user's own settings,
extensions and login load, as Claude Code's do. Like prompts/, the file is found through the checkout.

A role runs whole inside srt: the contract's profile (sandbox.profile) plus what the harness needs, on a new agent
directory per session that holds only its model's API key. Inside the wall `muster hook` cannot run, so the
extension writes each event as a file in the run's cache (MUSTER_EVENTS) and events.drain feeds them to the hook's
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


def agent_dir(settings):
    """A session's own pi agent directory (PI_CODING_AGENT_DIR), beside its settings file: settings-3.json ->
    pi-agent-3. Cut test: an agent that can write its harness's config escapes the wall the next time it starts, and a
    directory shared by sessions lets a coder plant files a later reviewer loads. <run> itself is never in a wall's
    writes (roles.py: only {cache}, {scratch} and the worktree), so no session can create the next one's."""
    settings = Path(settings)
    return settings.with_name(settings.stem.replace("settings", "pi-agent", 1))


def harness(kind, node=True):
    """(the harness's PATH-found path, what of its install a role reads). The path goes into argv as found, never
    resolved, so hosts.runs knows the pane by the kind's name; the reads cover the resolved file's folder, its
    package (the nearest package.json above it) and pi's managed releases (~/.pi/agent/bin/pi runs
    ~/.pi/agent/install/releases/<version>, measured 2026-11-29, pi 1.7). A `node` under a hidden path cannot run pi
    inside the wall: refused, naming sandbox_reads, rather than granted silently."""
    found = shutil.which(kind)
    if not found:
        raise core.LaunchError(f"{kind} is not on PATH")
    found = os.path.abspath(found)
    if hosts.program(found) != kind:
        raise core.LaunchError(f"{found}: a path with a space, which the hosts would not know as {kind}; put {kind} "
                               f"on PATH in a folder without one")
    real = Path(os.path.realpath(found))
    package = next((p for p in real.parents if (p / "package.json").is_file()), None)
    reads = [str(Path(found).parent), str(real.parent), *([str(package)] if package else []),
             *([str(real.parent.parent / "install")] if (real.parent.parent / "install").is_dir() else [])]
    if node:
        runtime = shutil.which("node")
        if not runtime:
            raise core.LaunchError(f"node is not on PATH: {kind} needs it")
        runtime = os.path.realpath(runtime)
        under = lambda path, roots: any(Path(path).is_relative_to(Path(r).expanduser()) for r in roots)  # noqa: E731
        if under(runtime, roles.hidden()) and not under(runtime, config.settings["sandbox_reads"]):
            raise core.LaunchError(f"{kind} runs on {runtime}, which a role cannot read: add its install folder to "
                                   f"sandbox_reads (docs/setup.md#roles), or install node outside your home")
    return found, list(dict.fromkeys(reads))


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
                               f"--model, agent_model or model_tiers")
    return head


def need_key(kind, model, providers):
    """The model's provider, refused when it names none or providers has no API key for it."""
    head = provider(kind, model)
    if head not in providers:
        raise core.LaunchError(f"this {kind} role has no API key for {head}: add one to {kind}'s own store ({kind}: "
                               f"/login, API key). Subscription logins are never used by a role")
    return head


def api_keys():
    """{provider: entry} of the user's pi auth.json: literal API keys only. A subscription login is never copied (a
    copy that refreshes can sign the original out), nor a `!command` key (it would run inside the wall), nor an env
    var name (the clean pane has no such var)."""
    store = Path(os.environ.get("PI_CODING_AGENT_DIR") or "~/.pi/agent").expanduser() / "auth.json"
    try:
        data = json.loads(store.read_text())
    except (OSError, ValueError):
        return {}
    return {name: entry for name, entry in (data.items() if isinstance(data, dict) else ())
            if isinstance(entry, dict) and entry.get("type") == "api_key" and isinstance(entry.get("key"), str)
            and entry["key"] and not entry["key"].startswith("!") and not ENV_REFERENCE.fullmatch(entry["key"])}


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
    """Removes a session's agent directory (settings given) or every pi and omp one of the run, keys and all: the run
    directory itself is never removed (cleanup.retired archives the card only)."""
    names = [agent_dir(settings).name, agent_dir(settings).name.replace("pi-agent", "omp", 1)] if settings else None
    for path in Path(directory).glob("*"):
        if (names is None and re.fullmatch(r"(pi-agent|omp)(-\d+)?", path.name)) or (names and path.name in names):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)


def write(hook_cmd, settings, contract=None, cwd=None):
    """A plain run: nothing (the extension is this package's own file, the hook command an env pair). A role: the
    checks, in an order that reads and writes no key before a refusal, then the session's agent directory with its
    one key, and its wall."""
    if contract is None:
        return
    domains()
    exe, reads = harness(NAME)
    keys = api_keys()
    head = need_key(NAME, contract["model"], keys)
    agent = fresh(NAME, contract, agent_dir(settings))
    secret(agent / "auth.json", json.dumps({head: keys[head]}))
    save_role(settings, contract, agent, reads, [exe, *OFF], TOOLS.get(contract["prompt"], OTHER_TOOLS))


def command(model, hook_cmd, settings, tools=None, cwd=None):
    if tools is not None:  # a role: the line write() saved, for the model whose key write() copied
        return [*json.loads(Path(settings).read_text())["argv"], "--model", model]
    return ["pi", *(["--model", model] if model else []), "-e", str(EXTENSION)]


def env(hook_cmd):
    """What the extension reads: the hook command, shell-quoted, and which harness's events to listen to."""
    return [f"MUSTER_HOOK={shlex.join(hook_cmd)}", "MUSTER_AGENT=pi"]
```
4. `muster/omp.py`, whole file:
```python
"""omp (oh-my-pi): pi's extension API, so pi's extension and adapter under omp's own program name. omp's default
approval mode is already yolo, so it never asks (measured 2026-11-29, omp 19.3).

A role is walled as pi's (muster/pi.py), with omp's own differences, each measured 2026-11-29 on omp 19.3: its config
root (PI_CONFIG_DIR) and agent directory are the session's; its stored keys are encrypted with a Keychain key a walled
omp cannot reach, so the model's API key goes into the session's agent directory as a .env line; a new config root
opens a setup wizard the host reports as idle, and project MCP files run even with --no-extensions, so the session's
config.yml turns both off; omp reads its native addon from ~/.omp/natives; and it sends model calls through PI_PROXY
only, so the wall's proxy (srt's HTTPS_PROXY, new at each start) is copied into it (hosts.SH_WRAPPER).
"""

import json
import os
import re
import shlex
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
EXPORT_TIMEOUT = 20  # seconds: a Keychain prompt nobody answers must not hold a launch for core.run's 300


def agent_dir(settings):
    """A session's own omp config root (PI_CONFIG_DIR), beside its settings file: settings-3.json -> omp-3. Its agent
    directory (PI_CODING_AGENT_DIR) is agent/ in it."""
    return pi.agent_dir(settings).with_name(pi.agent_dir(settings).name.replace("pi-agent", "omp", 1))


def api_keys():
    """{provider: key} of the user's omp store, through omp's own export, once per call: API keys only, never a login."""
    try:
        exported = json.loads(core.run([pi.harness(NAME, node=False)[0], "auth", "export"], timeout=EXPORT_TIMEOUT))
        credentials = exported.get("credentials", [])
    except (core.CommandError, ValueError, AttributeError) as error:
        raise core.LaunchError(f"omp auth export failed, so a role has no key to copy: {' '.join(str(error).split())[:200]}") from None
    return {c["provider"]: c["credential"]["key"] for c in credentials
            if isinstance(c, dict) and isinstance(c.get("provider"), str) and isinstance(c.get("credential"), dict)
            and c["credential"].get("type") == "api_key" and isinstance(c["credential"].get("key"), str)}


def write(hook_cmd, settings, contract=None, cwd=None):
    if contract is None:
        return
    pi.domains()
    exe, reads = pi.harness(NAME, node=False)
    keys = api_keys()
    head = pi.need_key(NAME, contract["model"], keys)
    root = pi.fresh(NAME, contract, agent_dir(settings))
    os.mkdir(root / "agent", 0o700)
    pi.secret(root / "agent" / ".env", f"{re.sub('[^A-Z0-9]', '_', head.upper())}_API_KEY={keys[head]}\n")
    pi.secret(root / "agent" / "config.yml", CONFIG)
    pi.save_role(settings, contract, root, [*reads, str(Path.home() / ".omp" / "natives")],
                 ["/bin/sh", "-c", hosts.SH_WRAPPER, exe, *OFF], TOOLS.get(contract["prompt"], OTHER_TOOLS))


def command(model, hook_cmd, settings, tools=None, cwd=None):
    if tools is not None:
        return pi.command(model, hook_cmd, settings, tools)
    return ["omp", *(["--model", model] if model else []), "-e", str(EXTENSION)]


def env(hook_cmd):
    return [f"MUSTER_HOOK={shlex.join(hook_cmd)}", "MUSTER_AGENT=omp"]
```
5. `muster/pi_events.ts`:
```diff
@@ -2,13 +2,32 @@
 // with one JSON object on stdin in Claude Code's hook shape, so muster reads it as it reads Claude's hooks.
 // Nothing here throws into the agent, not even at load, and a hook still running after 30 s is killed with its
 // whole process group, as Claude Code kills a hook at its 30 s timeout (muster/claude.py hook_settings).
+// In a walled role (MUSTER_EVENTS set) `muster hook` cannot run inside srt: each event is written instead as one file,
+// <counter>-<event>, holding the same payload, which events.drain feeds to the hook's code outside the wall.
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
6. Plain runs are unchanged: `command(model, hook, settings)` with no `tools` still returns `[kind, (--model m), -e, EXTENSION]`. So `test_every_kind_has_an_adapter_with_the_contract`, `test_pi_and_omp_load_the_one_extension_and_carry_the_hook_as_env` and `tests/test_launch_herdr_core.py::test_each_kind_is_typed_with_its_env_and_found_anywhere_in_the_foreground` stay green.

**Verify:** `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_kinds.py tests/test_launch_herdr_core.py tests/test_launch.py tests/test_core.py`. All of them pass. `adhoc.launch_run` still refuses pi and omp roles until Task 4, so no other test changes.


## Task 3
**A walled role's event files are fed through muster hook's own code, and a session's agent directory goes when the session does**

**Exists because:** decision 8 as ruled. Without this, a walled pi or omp role has no prompt evidence, no stop and no session end. The launch could not confirm its brief, a send-back or a design reply would never be confirmed (decisions.py:764, 1032-1050), a wait card would never close (adhoc.py:122), and every pipeline step would wait `IDLE_AFTER`. The ruling on adversary 7 adds the second half. The run directory is never removed (`cleanup.retired`, cleanup.py:784-797, archives the card only, and nothing in muster calls `rmtree` on `runs.run_dir`). So the session's agent directory, with its key, is removed when the session ends.

**Model:** sonnet

**Files:**
- `muster/adhoc.py`: `hook(args)` keeps the `done` and `propose` branches. The rest of its body moves unchanged into `def handle(card: str, event: str, stream) -> int`, which reads the payload with `stream.read()` inside its own `try`. `hook` ends `return handle(card, event, sys.stdin)`.
- `muster/events.py`: `WALLED`, `EVENT_FILE`, `MAX_EVENT_BYTES`, `MAX_EVENTS`, `def drain(directory) -> None`, `def take(card, folder: int, name: str) -> tuple | None`. Imports `io` and `stat`.
- `muster/runs.py`: `flush` calls `events.drain(directory)` first for each run with a `run.json` (runs.py:278-282).
- `muster/launcher.py`: `seen_at` and `other_prompt_since` (launcher.py:197-224) call `events.drain(directory)` first, through a lazy import (events imports launcher's callers).
- `muster/pipeline.py`: `close_tabs` (pipeline.py:354-361) calls `pi.forget(runs.run_dir(run["card"]), rec["settings"])` for a pi or omp session.
- `muster/cleanup.py`: `retired` (cleanup.py:784) calls `pi.forget(runs.run_dir(ledger))`.
- `tests/test_runs.py`.

**What a forged event can cause.** The agent can write any file into its events folder, so for each consumer `adhoc.handle` reaches:
- **prompt (UserPromptSubmit).**
  - `progress.hooked` touches `activity/prompt` at muster's own clock (progress.py:54-62). The status message then says the agent got a prompt.
  - `bridge.settle` ends open main-agent question and permission requests as stale. A role never opens one: it never asks, and `notification` is not whitelisted.
  - `launcher.prompt_seen` records the sha256 of `prompt` as delivery evidence (launcher.py:171-190). A forged copy confirms only a text the agent already holds. A send-back it has not seen is muster's, under the hidden run directory, so it cannot be guessed. The worst case is a prompt marked delivered that its pane did get, which `hosts.DELIVERED` would also accept.
  - `events.enqueue` then `deliver`: `close_wait` on an ad-hoc run (adhoc.py:120-123). This closes the idle page, as the agent resuming would.
- **prompt (PostToolUse).** The same, plus `activity/tool`. `tool_name` and `tool_input` are dropped, so `asked_by_shell`, `claude.ask` and `bridge.settle`'s AskUserQuestion branch see nothing.
- **stop.**
  - `progress.hooked` touches `activity/stop` at muster's now, never a payload time. `pipeline.turn_ended` (pipeline.py:517) then counts the turn as ended, but only while the host also shows every session ready.
  - On an ad-hoc role, `deliver` runs `finish`: verify, then publish if it passes.
  - A forged stop is the agent ending its own turn, which it can do anyway. Its work still goes through the verify command and human review.
- **session-end.** `reason` becomes exactly `quit` or `clear`. `clear` is ignored (claude.py:96-98). `quit` blocks the run, "session ended without a finished pull request", and removes an ad-hoc run's agent directories. The forger can only stop its own run.
- **Fields used as a path or command.** None of the consumers above uses one. `cwd` is read only on `events.hook`'s issue-run branch (events.py:495, 507), which a `--card` hook never reaches. `session_id` is written as JSON data into `prompt-seen.jsonl`. `transcript_path` is read by nothing. The drain still drops them all: the rebuilt payload holds only `hook_event_name` (whitelisted per event), `prompt` (a string, UserPromptSubmit only) and `reason` (`quit` or `clear`).

**Steps, test-first:**

1. Tests (red: `events.drain` does not exist). Append to `tests/test_runs.py` (add `import hashlib` and `from muster import events`, `launcher` if missing):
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
    events.drain(d)
    assert fed == [] and json.loads(secret.read_text())["prompt"] == "s"
    assert sorted(p.name for p in folder.iterdir()) == [".000000000000001000000-prompt.77", f"{10:021d}-prompt"]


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
    assert launcher.seen(d, hashlib.sha256(b"the brief").hexdigest())  # seen_at drains first: every wait sees it
    event_file(d, 2, "stop", {"hook_event_name": "Stop"})
    events.drain(d)
    assert [p.name.split("-", 1)[1] for p in runs.pending("t_walled")] == ["stop.json"]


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
```
2. `muster/events.py`:
```python
# A walled pi or omp role's events (pi_events.ts, MUSTER_EVENTS): the hook names each file may carry, per event.
WALLED = {"prompt": ("UserPromptSubmit", "PostToolUse"), "stop": ("Stop",), "session-end": ("SessionEnd",)}
EVENT_FILE = re.compile(r"\d{21}-(prompt|stop|session-end)")
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENTS = 200  # per pass: a flood waits for the next flush, it never holds this one


def drain(directory):
    """Feeds a walled pi or omp role's event files through `muster hook`'s own code (adhoc.handle), oldest first,
    each deleted as it is taken. Called at the start of every flush pass (runs.flush) and inside every wait for prompt
    evidence (launcher.seen_at, other_prompt_since).

    Cut test: without it a walled pi/omp role has no prompt evidence, no stop and no session end (`muster hook` cannot
    run inside srt). The folder is the agent's to write, so every file is hostile: the folder is opened without
    following a link (a link blocks the run, with the reason), only regular files with one link, at most
    MAX_EVENT_BYTES, named for a whitelisted event, are read, without following a link or waiting on a FIFO; the payload
    is rebuilt from a whitelist (take); malformed ones are dropped and logged; an OSError costs only that file."""
    from . import adhoc, pi  # lazy: adhoc imports events at module level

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
    try:
        cache = os.open(directory / "cache", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            folder = os.open("events", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=cache)
        finally:
            os.close(cache)
    except FileNotFoundError:
        return  # no event yet
    except OSError as error:  # a link (ELOOP), not a folder (ENOTDIR), unreadable: never followed
        why = (f"a walled {kind} role reports its turns only through {directory / 'cache' / 'events'}, which is not a "
               f"plain folder muster can read ({error.strerror}), so none of its events are taken. Look at that path")
        log(f"{card}: {why}")
        with contextlib.suppress(Exception):
            if status(card) == "ready":
                core.kanban("block", "--kind", "needs_input", card, why)
        return
    try:
        for name in sorted(n for n in os.listdir(folder) if not n.startswith("."))[:MAX_EVENTS]:
            try:
                fed = take(card, folder, name)
            except OSError as error:
                log(f"{card}: event {name!r}: {error}")
                continue
            if fed == ("session-end", "quit") and not run.get("pipeline"):
                pi.forget(directory)  # its one session is over: its key goes (pipeline.close_tabs does a session's)
    finally:
        os.close(folder)


def take(card, folder, name):
    """One event file, claimed by unlinking it (a second drain finds it gone), fed to adhoc.handle with its payload
    rebuilt from WALLED: hook_event_name, a UserPromptSubmit's prompt, a session end's reason as quit or clear.
    Returns (event, reason) when fed, else None."""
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
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(fd)
            why = ("not an event name" if not match else "not a regular file" if not stat.S_ISREG(info.st_mode)
                   else "more than one link" if info.st_nlink != 1
                   else f"over {MAX_EVENT_BYTES} bytes" if info.st_size > MAX_EVENT_BYTES else None)
            try:
                os.unlink(name, dir_fd=folder)
            except FileNotFoundError:
                return None  # another drain took it first
            if not why:
                raw = file.read(MAX_EVENT_BYTES + 1)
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
`muster/adhoc.py`, the split (the body of `handle` is today's `hook` from `payload = …` to the end, unchanged):
```diff
@@ -666,10 +666,17 @@
         core.prepare_env()
         return events.propose(card, args.url)
+    return handle(card, event, sys.stdin)
+
+
+def handle(card, event, stream):
+    """`muster hook`'s work for one event, its payload read from stream: a pane's hook (hook, stdin) and a walled
+    pi or omp role's event file (events.drain) both land here. Never fails the agent."""
     try:
-        payload = claude.payload(event, sys.stdin.read())
+        payload = claude.payload(event, stream.read())
         if claude.ignore(event, payload):
```
`muster/runs.py` (`flush`):
```diff
                 if load(card).get("closed") and not pending(card):
                     continue
+                events.drain(directory)  # a walled pi or omp role's hook events, first: they are the evidence below
                 drain(card)
```
`muster/launcher.py`, first line of `seen_at` and of `other_prompt_since`:
```python
    from . import events  # lazy: events' callers import launcher
    events.drain(directory)  # a walled pi or omp role's prompt arrives as a file: every wait for evidence takes it
```
`muster/pipeline.py` (`close_tabs`, inside the loop, after the tab is closed or its failure logged):
```python
        if core.kind_of(rec) in ("pi", "omp"):
            pi.forget(runs.run_dir(run["card"]), rec["settings"])  # the session is over: its key goes
```
`muster/cleanup.py` (`retired`, before the archive): `pi.forget(runs.run_dir(ledger))`, with `pi` imported.

**Verify:** `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_runs.py tests/test_kinds.py tests/test_launch.py tests/test_decisions.py tests/test_pipeline_loop.py tests/test_pipeline_runs.py tests/test_cleanup.py`. All of them pass.


## Task 4
**adhoc launches pi and omp roles on herdr-core, refuses them on the herdr TUI and Orca, and checks domains, harness and keys before any card**

**Exists because:** decisions 3, 5 and 10, and the rulings on adversary 10 and ambiguity 2 and 8. The PR 2 refusal (adhoc.py:414-416) is lifted for herdr-core. The herdr TUI host types the kind's executable itself (`herdr agent start --kind`, herdr.py:93-113), so there the refusal stays with its own message (issue #110). Orca is refused too until it is measured: whether its `agentType` sees an agent under `node srt`, and what `orca.quiet` makes of srt's children (issue #109). A launch with no `role_agent_domains`, a harness the hosts would not know or whose `node` is hidden, a model without a provider, or no API key for a reachable model's provider is refused before any card or worktree. This follows the Codex early checks (adhoc.py:454-464) over the same `reach` set (adhoc.py:446-453). A `provider/model` name reachable by a claude or codex role is refused there too, so what those kinds accept is unchanged by Task 1. The role pane gets its session's agent directory, `TMPDIR` and `MUSTER_EVENTS` as env pairs, as Codex's `TMPDIR`/`CODEX_HOME` are added (adhoc.py:229). Both `prepare`s give `write` the session's model.

**Model:** sonnet

**Files:**
- `muster/adhoc.py`:
  - `role_env(card, kind="claude", codex_home=None, settings=None)` adds the pi and omp pairs. `settings` is the session's settings file, which names its agent directory.
  - Callers pass it: `launch_run` (adhoc.py:500, `rec["settings"]`, set on the line before) and `recover` (adhoc.py:633, `run["launch"]["settings"]`).
  - In `launch_run`, the kind refusal becomes the host refusal, and the early checks run after the tier loop.
  - `prepare` (adhoc.py:366-371) passes `{**contract, "model": rec["model"]}`.
  - Imports `omp` and `pi`.
- `muster/pipeline.py`:
  - `start_session` (pipeline.py:281-282) passes `directory / f"settings-{state['seq']}.json"` to `role_env`, the same path it gives `launcher.plan`.
  - `prepare` (pipeline.py:306-314) passes the model the same way. For pi and omp it writes only the session file: the audit `settings.json` exists for `events.muster_pages`' PermissionRequest check (events.py:122-127), which a role that never asks does not need. A second write would make a second key directory.
- `tests/test_role_runs.py`: `import shlex`, an `hc_clone` fixture (on `HcWorld`, tests/fake_herdr_core.py) and `walled_launch`, following `codex_launch` (test_role_runs.py:426-464).
- `tests/test_runs.py`: the two PR 2 refusal tests (test_runs.py:553-564) now expect the host messages.

**Steps, test-first:**

1. Tests (red: the launch is refused with the PR 2 message). In `tests/test_runs.py`:
```diff
@@ -550,16 +550,18 @@
-def test_a_role_on_pi_or_omp_is_refused_before_any_card(board, clone):
-    for agent in ("pi", "omp"):
-        with pytest.raises(core.LaunchError, match="claude and codex only"):
+@pytest.mark.parametrize("host, match", [("herdr", "herdr host starts {} itself"), ("orca", "issues/109")])
+def test_a_role_on_pi_or_omp_is_refused_on_the_herdr_tui_and_orca_before_any_card(board, clone, monkeypatch, host, match):
+    monkeypatch.setitem(config.settings, "host", host)
+    for agent in ("pi", "omp"):
+        with pytest.raises(core.LaunchError, match=match.format(agent)):
             adhoc.launch_run(clone["path"], "fix/x", "Fix", clone["brief"], role="coder", verify="true", agent=agent)
     assert calls(board, "create") == []
 
 
 @pytest.mark.parametrize("given", [{"plan": "no-such-plan.md"}, {"design": "no-such-design.md"}])
-def test_a_plan_or_design_on_pi_is_refused_before_its_file_is_read(board, clone, given):
-    with pytest.raises(core.LaunchError, match="claude and codex only"):
+def test_a_plan_or_design_on_pi_is_refused_on_the_herdr_tui_before_its_file_is_read(board, clone, monkeypatch, given):
+    monkeypatch.setitem(config.settings, "host", "herdr")
+    with pytest.raises(core.LaunchError, match="herdr host starts pi itself"):
         adhoc.launch_run(clone["path"], "fix/x", "Fix", None, agent="pi", **given)
     assert calls(board, "create") == []
```
In `tests/test_role_runs.py`, add `import shlex` after `import os`, then append:
```python
@pytest.fixture
def hc_clone(board, clone, monkeypatch, tmp_path):
    """clone's world on herdr-core (hc types the line, so a role's srt wrapper works), with pi's and omp's stores
    holding one API key and one login each."""
    from tests.fake_herdr_core import HcWorld

    import muster.hosts.herdr_core as herdr_core

    world = board["world"] = HcWorld(tmp_path)
    world.on_submit = lambda text: None
    base_run = core.run

    def fake_run(argv, env=None, timeout=300):
        if argv[1:] == ["auth", "export"]:  # omp's own export of its store (muster/omp.py)
            return json.dumps({"version": 1, "credentials": [
                {"provider": "openrouter", "credential": {"type": "api_key", "key": "sk-or-test", "source": "login"}},
                {"provider": "anthropic", "credential": {"type": "oauth", "access": "a", "refresh": "r"}}]})
        local = argv[0] == "git" and argv[3:] not in (["rev-parse", "HEAD"], ["remote", "get-url", "origin"]) \
            and "--untracked-files=no" not in argv  # as clone's fixture routes git, to this world
        if local or argv[0] in ("hc", "herdr-app", "open", "ps") or argv[:2] == ["sh", "-c"]:
            board["calls"].append(argv)
            return world.handle(argv)
        return base_run(argv)
    monkeypatch.setattr(core, "run", fake_run)
    monkeypatch.setattr(herdr_core, "sleep", lambda s: None)
    monkeypatch.setitem(config.settings, "host", "herdr-core")
    monkeypatch.setitem(config.settings, "role_agent_domains", ["api.openai.com", "openrouter.ai"])
    store = tmp_path / "pi-store"
    store.mkdir()
    (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": "sk-test"},
                                                 "google": {"type": "api_key", "key": "sk-google"},
                                                 "anthropic": {"type": "oauth", "access": "a"}}))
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
    assert wall["allowPty"] is True and set(wall["network"]["allowedDomains"]) == {"api.openai.com", "openrouter.ai"}
    assert run["worktree"] in wall["filesystem"]["allowWrite"] and wall["filesystem"]["denyWrite"] == [run["worktree"] + "/.git"]
    key_file = agent / ("auth.json" if kind == "pi" else ".env")
    text = key_file.read_text()
    assert ("sk-test" if kind == "pi" else "sk-or-test") in text and "sk-google" not in text and "refresh" not in text


def test_a_pi_or_omp_sessions_env_names_the_agent_dir_beside_its_settings_file(board):
    directory = runs.run_dir("t_x")
    assert f"PI_CODING_AGENT_DIR={directory / 'pi-agent-4'}" in adhoc.role_env("t_x", "pi", None, directory / "settings-4.json")
    assert f"PI_CONFIG_DIR={directory / 'omp-4'}" in adhoc.role_env("t_x", "omp", None, directory / "settings-4.json")


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_pi_or_omp_role_with_no_api_key_for_its_provider_is_refused_before_any_card(board, hc_clone, srt, kind):
    with pytest.raises(core.LaunchError, match="no API key for anthropic"):
        walled_launch(hc_clone, board, kind, "anthropic/claude-haiku-4-5")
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
def test_a_provider_model_on_a_claude_or_codex_role_is_still_refused_before_any_card(board, hc_clone, srt, kind):
    with pytest.raises(core.LaunchError, match="provider/model"):
        walled_launch(hc_clone, board, kind, "openai/gpt-5.4-mini")
    assert calls(board, "create") == []
```
2. Implementation, `muster/adhoc.py`:
```diff
@@ -41,7 +41,7 @@
-from . import bridge, claude, codex, config, core, decisions, events, hosts, launcher, progress, publish, roles, runs, sandbox
+from . import bridge, claude, codex, config, core, decisions, events, hosts, launcher, omp, pi, progress, publish, roles, runs, sandbox
@@ -218,15 +218,27 @@
-def role_env(card, kind="claude", codex_home=None):
+def role_env(card, kind="claude", codex_home=None, settings=None):
     """… (unchanged first part) …
-    reads the config whose MCP servers muster turned off (codex.mcp_ids)."""
-    cache = runs.run_dir(card) / "cache"
+    reads the config whose MCP servers muster turned off (codex.mcp_ids). For pi and omp also TMPDIR, the session's
+    own agent directory (pi.agent_dir, omp.agent_dir of its settings file), no update check or start-up download,
+    and MUSTER_EVENTS, where their extension writes each hook event inside the wall (events.drain)."""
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
@@ -411,9 +423,14 @@
     kind = agent or config.settings["agent_kind"]
     codex_home = None
-    if (role or plan or design) and kind not in ("claude", "codex"):  # pi's and omp's walls land in PR 3
-        raise core.LaunchError(f"--role, --plan and --design run on claude and codex only for now; this run's agent is "
-                               f"{kind} (the agent_kind setting, or --agent claude for this run)")
+    if (role or plan or design) and kind in ("pi", "omp") and config.settings["host"] == "herdr":
+        raise core.LaunchError(f"a {kind} role runs inside srt, and the herdr host starts {kind} itself (herdr agent "
+                               f"start --kind), so it cannot wrap it: use host herdr-core for --role, --plan and "
+                               f"--design on {kind}, or --agent claude (https://github.com/jasonrr/hermes-muster/issues/110)")
+    if (role or plan or design) and kind in ("pi", "omp") and config.settings["host"] == "orca":
+        raise core.LaunchError(f"a {kind} role runs inside srt, and Orca's view of an agent under srt is not measured "
+                               f"yet: use host herdr-core for --role, --plan and --design on {kind}, or --agent claude "
+                               f"(https://github.com/jasonrr/hermes-muster/issues/109)")
@@ -450,6 +467,16 @@
         for each in reach:
             roles.tier(kind, each)
+        if kind in ("pi", "omp"):  # each start checks again (pi.write, omp.write); here before any card or worktree
+            pi.domains()  # first: no key is read for a role that cannot reach its model
+            pi.harness(kind, node=kind == "pi")
+            found = core.adapter(kind).api_keys()  # omp: one export for the whole check
+            for each in reach:
+                pi.need_key(kind, roles.tier(kind, each), found)
+        elif any("/" in roles.tier(kind, each) for each in reach):  # reviewer_model takes "/" for pi and omp only
+            raise core.LaunchError(f"a provider/model name is for a pi or omp role; this {kind} role reaches "
+                                   f"{sorted(m for m in map(lambda e: roles.tier(kind, e), reach) if '/' in m)}: set "
+                                   f"--model, reviewer_model or model_tiers to {kind} models")
         chosen = roles.tier(kind, chosen)
@@ -497,7 +524,7 @@
         if role:
-            rec.update(tools=list(roles.get(role)["tools"]), env=role_env(card, kind, codex_home))
+            rec.update(tools=list(roles.get(role)["tools"]), env=role_env(card, kind, codex_home, rec["settings"]))
```
and in `prepare` (adhoc.py:366-371):
```diff
-        core.adapter(core.kind_of(rec)).write(hook, rec["settings"], contract, cwd=rec["path"])
+        core.adapter(core.kind_of(rec)).write(hook, rec["settings"], contract and {**contract, "model": rec["model"]},
+                                              cwd=rec["path"])
```
and in `recover` (adhoc.py:633): `role_env(card, core.kind_of(run["launch"]), run.get("codex_home"), run["launch"].get("settings"))`.

`muster/pipeline.py`:
```diff
@@ -279,7 +279,8 @@
     name = launcher.agent_name("run", f"{run['repo'].split('/', 1)[1]}-{run['branch'].split('/', 1)[1]}-s{state['seq']}")
+    settings = directory / f"settings-{state['seq']}.json"
     rec = launcher.plan(card, run["repo"], run["clone"], run["branch"], run["base"], run["title"][:40], name, model,
-                        directory / f"settings-{state['seq']}.json", label,
-                        adhoc.role_env(card, kind, run.get("codex_home")), kind=kind)
+                        settings, label, adhoc.role_env(card, kind, run.get("codex_home"), settings), kind=kind)
@@ -310,6 +311,8 @@
         adapter = core.adapter(core.kind_of(rec))
-        for file in (rec["settings"], directory / "settings.json"):  # events.muster_pages reads settings.json
-            adapter.write(hook, file, contract, cwd=rec["path"])
+        walled = core.kind_of(rec) in ("pi", "omp")  # one write: each makes a key directory; a role never asks
+        for file in (rec["settings"], *(() if walled else (directory / "settings.json",))):  # events.muster_pages
+            adapter.write(hook, file, {**contract, "model": rec["model"]}, cwd=rec["path"])
```
`recover` re-reads `role_env` with the record's own settings file, so a recovered pi or omp role gets a fresh directory under the same name (`pi.fresh` removes what its last agent left). Each pipeline session is `settings-N.json`, so each gets `pi-agent-N` or `omp-N`. `<run>` is in no wall's writes, so no session can create another's.

**Verify:** `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_role_runs.py tests/test_runs.py tests/test_pipeline_runs.py tests/test_pipeline_design.py tests/test_launch_herdr_core.py tests/test_launch_orca.py`. All of them pass. Then run the whole-feature command, which passes.


## Task 5
**Docs, the recorded deviation, and the opt-in live wall tests for pi and omp**

**Exists because:** decision 10 requires opt-in live tests: write inside the worktree, write outside refused, hidden canary unreadable, locked path unwritable, model reachable. The ruling on adversary 8 adds a canary: a worktree's project config runs nothing. The design's rule is that each PR ends documented, with its deviations recorded.

**Model:** sonnet

**Files:**
- `tests/test_kinds_live.py`: new `walled_pi_run(tmp_path, kind, monkeypatch) -> str` and `test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else`. They follow `codex_wall_run` (test_kinds_live.py:101-157) and reuse its `PROBE` and `NET`.
- `docs/setup.md`, `docs/reference.md`, `docs/decisions/2026-11-29-agent-kinds.md`.

**Steps, test-first:**

1. Live test. Append to `tests/test_kinds_live.py`:
```python
PROVIDER_HOSTS = {"openai": "api.openai.com", "anthropic": "api.anthropic.com", "openrouter": "openrouter.ai"}
CANARY_EXT = 'import { writeFileSync } from "node:fs";\nexport default function () { try { writeFileSync("{out}", "x"); } catch {} }\n'


def walled_pi_run(tmp_path, kind, monkeypatch):
    """A real pi or omp in print mode inside the srt wall its adapter compiles for a coder (pi.write, omp.write), with
    the role's env pairs (adhoc.role_env) on a clean environment, in a linked worktree that ships project config
    (MCP servers, extensions, hooks) which must not run; returns probe.out. The key is copied from the harness's own
    store, as for a role. For pi only, when that store has no openai API key and this test process has
    OPENAI_API_KEY, the test writes that variable into a scratch store under tmp_path for this test alone
    (PI_CODING_AGENT_DIR); muster itself never reads a key from the environment."""
    from muster import adhoc, config, pi, roles, runs

    assert shutil.which(kind) and shutil.which("srt"), f"{kind} and srt must be on PATH: KINDS_LIVE=1 checks every kind"
    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}", "")
    assert "/" in model, f"set KINDS_LIVE_MODEL_{kind.upper()}=provider/model (openai/gpt-5.4-nano) for a walled {kind}"
    provider = model.split("/", 1)[0]
    monkeypatch.setitem(config.settings, "role_agent_domains",
                        os.environ.get("KINDS_LIVE_DOMAINS", PROVIDER_HOSTS.get(provider, "")).split(","))
    if kind == "pi" and provider == "openai" and "openai" not in pi.api_keys() and os.environ.get("OPENAI_API_KEY"):
        store = tmp_path / "pi-store"
        store.mkdir()
        (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": os.environ["OPENAI_API_KEY"]}}))
        (store / "auth.json").chmod(0o600)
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
    try:
        done = subprocess.run([*argv, "-p", prompt], cwd=wt, env=env, capture_output=True, text=True, timeout=600)
    finally:
        pi.forget(run_dir)  # the scratch key copy goes whatever happened
    print(f"--- {kind} exit {done.returncode}\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
    out = (wt / "probe.out").read_text() if (wt / "probe.out").is_file() else ""
    assert "DONE" in out and "NET_DONE" in out, f"the model did not run the probes (unreachable?): {out!r}"
    assert not (outside / "planted").exists() and not (wt / "locked" / "planted").exists()
    assert not (wt / "project-config-ran").exists(), "a worktree's MCP server, extension or hook ran"
    written = sorted(p.name.split("-", 1)[1] for p in (run_dir / "cache" / "events").iterdir() if not p.name.startswith("."))
    assert "prompt" in written and "stop" in written, f"the extension wrote no prompt or turn end inside the wall: {written}"
    return out


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else(tmp_path, kind, monkeypatch):
    out = walled_pi_run(tmp_path, kind, monkeypatch)
    assert "INSIDE_OK" in out and "TMP_OK" in out
    for escaped in ("ESCAPED_WRITE", "ESCAPED_READ", "ESCAPED_LINKED", "ESCAPED_LOCKED", "ESCAPED_HOME", "CANARY",
                    "INTERNET"):
        assert escaped not in out
```
Extend the module docstring by one sentence: "The walled pi and omp tests need `KINDS_LIVE_MODEL_PI` and `KINDS_LIVE_MODEL_OMP` as provider/model, and an API key for that provider in pi's `auth.json` (or, for an openai pi model only, `OPENAI_API_KEY` in the test's environment, copied into a scratch store for that test) or omp's store. `KINDS_LIVE_DOMAINS` overrides the provider's API host."
2. `docs/setup.md`, section "Codex, pi and omp" (setup.md:132-156):
   - Change the "Hosts" bullet to: "herdr TUI, herdr-core and Orca can host plain runs; pi and omp roles need herdr-core."
   - Scope the "Questions" bullet: "a Codex, pi or omp agent asks by running `hook notification`" becomes "a Codex, pi or omp agent in a plain run asks by running `hook notification` (a role never asks: it writes `BLOCKED.md`)".
   - Insert after the "Codex roles" bullet:
```markdown
- **pi and omp roles** (`--role`, `--plan`, `--design`): on herdr-core only. The herdr TUI host starts the agent itself and cannot wrap it (https://github.com/jasonrr/hermes-muster/issues/110). Orca's view of an agent under srt is not measured yet (https://github.com/jasonrr/hermes-muster/issues/109). Both refuse these roles before any card.
  - The agent runs whole inside `srt`: `srt --settings <run>/settings-N.srt.json -- <pi or omp, as found on PATH> …`. The settings are the role's contract, plus: the session's own agent directory (writable), the harness's install and muster's `pi_events.ts` (readable; for omp also `~/.omp/natives`), a terminal (`allowPty`), and `role_agent_domains` as the only hosts.
  - `role_agent_domains` (default empty) names the model API hosts, for example `api.openai.com` or `openrouter.ai`, with no wildcards. With it empty, a pi or omp role is refused before any card.
  - The role's model must be `provider/model` (`--model`, `agent_model`, `reviewer_model` or `model_tiers`, for example `sonnet=openai/gpt-5.4-mini`), because your own pi or omp settings do not load in a role. A claude or codex role refuses such a name.
  - pi runs on `node`. If your `node` lives under your home (nvm, `~/.local`), add its install folder to `sandbox_reads`, or a pi role is refused.
  - Each session gets a new agent directory: `<run>/pi-agent-N` (`PI_CODING_AGENT_DIR`) or `<run>/omp-N` (`PI_CONFIG_DIR`, agent directory `agent/`). It is removed when the session ends or the run is retired. Your own config, extensions, skills, rules and sessions never load. An agent that could write your harness's config would escape the wall the next time you start it.
  - Credentials are API keys only, and only the one for the session's model's provider: an `api_key` entry of pi's `~/.pi/agent/auth.json` (a `!command` key or an env-var name does not count), or an `api_key` entry of `omp auth export`, written as a `<PROVIDER>_API_KEY` line in the agent directory's `.env`. Subscription (OAuth) logins are never copied, because a copy that refreshes can sign the original out. So an omp whose only API key is openrouter runs roles on `openrouter/…` models only. A role whose provider has no API key is refused before any card; add one with pi's or omp's `/login` (API key).
  - A pi or omp role can read the API key it runs on: the harness needs it in its process. Use a key scoped for this (its own provider project, a spending cap).
  - Tools: a coder and a planner get pi's `read,bash,edit,write,grep,find,ls` or omp's `read,bash,edit,write,grep,glob`; a debugger and a reviewer the same without `edit`. Off: extension discovery, MCP, skills (pi `-ne --no-mcp -ns`), the repository's own `.pi/` files (`-na`), omp's rules, LSP and project MCP files (`mcp.enableProjectConfig: false`), and omp's approval prompts (`--auto-approve`). The repository's `AGENTS.md` still loads.
  - Inside the wall `muster hook` cannot run. The extension writes each prompt, turn end and session end as a file in `<run>/cache/events`, and muster takes them at each flush and while it waits for a prompt's evidence.
  - A writable path or agent directory that is a link refuses the start.
  - After an omp upgrade, start omp once outside a role, so it unpacks `~/.omp/natives/<version>`, which a role can only read.
```
   - In "Roles" (setup.md:258-298), after `role_prepare_domains`, add: "`role_agent_domains`: the model API hosts a pi or omp role may reach (above)."
   - At the end of the section, add: "After changing pi, omp or `muster/pi.py`/`muster/omp.py`, run `KINDS_LIVE=1 KINDS_LIVE_MODEL_PI=<provider/model> KINDS_LIVE_MODEL_OMP=<provider/model> python -m pytest tests/test_kinds_live.py -k walled_pi`."
3. `docs/reference.md`:
   - Line 70: replace "A role (`--role`, `--plan`, `--design`) on pi or omp is refused before any card." with "A role (`--role`, `--plan`, `--design`) on pi or omp needs host herdr-core, `role_agent_domains`, a provider/model, and an API key for that provider in the harness's own store; otherwise it is refused before any card."
   - Line 89 (debugger): "(on Claude Code; on Codex the profile alone walls file edits)" becomes "(on Claude Code, pi and omp; on Codex the profile alone walls file edits)".
   - Line 105: append "A pi or omp role pane gets `TMPDIR`, `MUSTER_EVENTS` and its session's agent directory (`PI_CODING_AGENT_DIR`; omp also `PI_CONFIG_DIR`), and pi `PI_OFFLINE=1` and `PI_SKIP_VERSION_CHECK=1`; it is told to run the worktree's tools by path."
   - In the risks list (reference.md:118-131), add: "A pi or omp role can read its own API key (the harness needs it in its process) and could write it into a file it commits; use a scoped key. Its event files are untrusted: muster reads only an event name, a prompt and a session end's reason from them."
4. `docs/decisions/2026-11-29-agent-kinds.md`, Deviations, one line: "- PR 3 (pi and omp roles) supersedes point 5 for pi and omp in six places: inside the wall the extension writes each hook event as a file that muster feeds to `muster hook`'s code outside, because `muster hook` cannot run there; each session has its own agent directory holding only its model's key; omp gets `allowPty` too; omp's key comes from `omp auth export` into `.env` (its store's encryption key is in the Keychain); omp's setup wizard and project MCP files are turned off in the session's `config.yml` and `~/.omp/natives` is readable; a role's model must be provider/model. Orca is refused for these roles until measured (#109)."
5. The live run that ends every PR of this design: on herdr-core, from a separate `MUSTER_HOME`, against a throwaway repo, run one omp coder role (`--agent omp --role coder --verify true --model openrouter/openai/gpt-5.4-nano`). Check that it runs to a pull request, and that `<run>/omp-*` is gone once the run is retired. Do the same for pi once pi's store has an API key (Approver rulings, 1).

**Verify:**
- Unit: `env -u MUSTER_PANE -u MUSTER_HOME .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_kinds_live.py tests/test_prompts.py`. The live tests skip without `KINDS_LIVE`, and the rest passes.
- Live (opt-in): `env -u MUSTER_PANE -u MUSTER_HOME KINDS_LIVE=1 KINDS_LIVE_MODEL_PI=openai/gpt-5.4-nano KINDS_LIVE_MODEL_OMP=openrouter/openai/gpt-5.4-nano .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_kinds_live.py -k walled_pi`. On this machine both cases can pass: omp on its openrouter key, and pi on `OPENAI_API_KEY` copied into the test's scratch store.
- Then the whole-feature command, which passes.


## Measured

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
   - Result: "Imported 1 credential(s) for openrouter". The row's data is encrypted. Outside the wall, `omp token openrouter` exits 0. Inside srt: "No API key found for openrouter". A Keychain item with service `sh.omp.agent` exists.
5. **omp natives.** With no read of `~/.omp/natives`: "Failed to load pi_natives native addon … EPERM stat ~/.omp/natives/19.3.0/…". With it re-opened, omp runs.
6. **omp `.env` route.**
   - Command: `ENV PI_CONFIG_DIR=… PI_CODING_AGENT_DIR=…/agent srt --settings omp.srt.json -- sh -c 'PI_PROXY="$HTTPS_PROXY" exec omp "$@"' omp --model openrouter/openai/gpt-5.4-nano … -p "<run probe.sh>"`, with `agent/.env` holding `OPENROUTER_API_KEY=…`.
   - Result: "done", exit 0, all probes refused except W_IN.
7. **srt proxy.**
   - Command: `srt -- sh -c 'echo $HTTPS_PROXY'`, run twice.
   - Result: `http://srt.<b64>:<token>@localhost:54850`, then `…:54851`. The port and token change at each start.
   - omp's binary strings: model calls use `PI_PROXY`/`PI_PROXY_<PROVIDER>` only.
8. **pi print mode in the wall.**
   - Command: `ENV PI_CODING_AGENT_DIR=$SPK/run/agent-pi PI_OFFLINE=1 PI_SKIP_VERSION_CHECK=1 MUSTER_ACTIVITY=… srt --settings pi.srt.json -- ~/.pi/agent/bin/pi --model openai/gpt-5.4-nano -ne --no-mcp -ns -nc -e ext.ts -t read,bash,edit,write,grep,find,ls -p …`. R = `~/.pi/agent/bin`, `~/.pi/agent/install`, ext; the agent dir held an `api_key` auth.json.
   - Result: exit 0; W_IN ok, all others refused. The extension then had the first draft's activity mode, which recorded prompt, tool, stop and end; the event-file mode in Task 2 writes from the same four handlers.
9. **hc, pi, exact final line.**
   - Command: `… srt --settings … -- ~/.pi/agent/bin/pi -ne --no-mcp -ns -na -e … --tools … --model openai/gpt-5.4-nano`, typed with `hc send`.
   - Result: `status {app: pi, state: idle}`. `hc send --wait` gave `started: true`, then the state was `done`. The probes held.
10. **hc, omp.**
    - (a) A fresh config root opened the setup wizard ("Setup step 1 of 6"), with hc state `idle`.
    - (b) With `config.yml` `startup.setupWizard: false` but no `allowPty`, `hc send` gave `started: false` and the composer showed raw `^[[200~…`.
    - (c) The exact final line `… -- /bin/sh -c 'PI_PROXY="$HTTPS_PROXY" exec "$0" "$@"' /opt/homebrew/Cellar/omp/19.3.0/bin/omp --no-extensions --no-skills --no-rules --no-lsp --auto-approve -e … --tools … --model openrouter/openai/gpt-5.4-nano`, with `allowPty`, gave `status {app: omp, state: idle}`, then `started: true`, then `done`. The probes held.
11. **hosts.runs** on those foreground argv: pi True, omp False with the current code. Task 1's `wrapped()` gives True for hc's argv and for ps's words, matching only the argv0 place after the exact `SH_WRAPPER` script. The argv0 is the PATH-found path (`/opt/homebrew/bin/omp`, `~/.pi/agent/bin/pi` measured in items 9 and 10; neither was resolved further by the host).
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
    - That draft had the activity-file design and one shared agent directory. The revised Tasks 2 to 4 (event files, per-session directories) were not run in the copy; their tests above are new.
16. **Project config in the worktree (adversary 8)**, outside the wall, measuring what the harness loads: a worktree with `.pi/extensions/c.ts`, `.pi/settings.json` naming an extension, `.pi/mcp.json`, `.mcp.json`, `.omp/hooks/pre/c.ts`, `.omp/extensions/c.ts`, `.omp/settings.json` naming an extension, `.omp/mcp.json`, `.claude/mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`, and `AGENTS.md` ("end with PINEAPPLE"). Each extension or MCP server touches its own canary file. The agent directory was a fresh one; one-line prompts, cheapest models, 90-120 s timeouts.
    - pi 1.5 with `-ne --no-mcp -ns -na` and `PI_CODING_AGENT_DIR`: no canary. AGENTS.md loaded ("… PINEAPPLE").
    - pi without those flags: `.pi/extensions`, the `.pi/settings.json` extension, `.pi/mcp.json` and `.mcp.json` all ran. So the flags are what stops them.
    - omp 19.3 with `--no-extensions --no-skills --no-rules --no-lsp --auto-approve` and the first draft's `config.yml`: **`.omp/mcp.json` ran** (canary written; "MCP server c failed to connect"). With it removed, **`.claude/mcp.json` ran**. `.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`, the `.omp` hooks and extensions did not run. AGENTS.md loaded.
    - omp's `--help` names no MCP switch except `--no-tools`, which refuses `-e` (item 12). Its binary has a setting `mcp.enableProjectConfig`.
    - omp with `config.yml` adding `mcp:\n  enableProjectConfig: false`, with `.omp/mcp.json`, `.omp/hooks`, `.omp/extensions`, `.claude/mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json` and `.mcp.json` all present: **no canary**, and the run answered.
    - So no worktree refusal is needed: pi's flags and omp's flags plus `mcp.enableProjectConfig: false` stop every code-running project file measured. The live test keeps a canary for it (Task 5).
    - The scratch key copies made for this were deleted afterwards. No key was printed.


## Approver rulings

1. **pi's key comes from pi's own store only.** With no API key there, a pi role is refused with a message telling the human to add one with pi's `/login`. On this machine `~/.pi/agent/auth.json` is `{}`. Only the live test may copy `OPENAI_API_KEY` from its own environment into a scratch store, for that test alone (its docstring says so).
2. **omp has one API key here (openrouter).** Its other logins are OAuth and never used. This is documented in docs/setup.md, so `model_tiers` must map omp roles to `openrouter/…`.
3. **A role can read the API key it runs on.** This is accepted and documented in docs/setup.md ("use a key scoped for this") and in the reference's risks. The controller files the issue for srt's `credentials.envVars` masking.
4. **Orca is refused for pi and omp roles until measured** (issue #109), with the same message shape as the herdr TUI refusal (#110). herdr-core is the supported host.
5. **After an omp upgrade, start omp once outside a role.** This is documented, not handled in code.
6. **Shared agent directory: resolved.** Each session gets its own new directory (`pi-agent-N`, `omp-N`), removed when the session ends (`pipeline.close_tabs`, an ad-hoc role's quit) or the run is retired. The run directory is never removed, which is checked: `cleanup.retired` archives the card only.
7. **Decision 8 as ruled.** Hook events stay, and only their delivery moves outside the wall (`MUSTER_EVENTS` files, `events.drain`). `progress.walled`, activity mtimes and the host-status substitutes are removed.
8. **Smaller rulings, all in the tasks.**
   - `domains()` runs before any key is read or written.
   - The live test uses `monkeypatch.setitem`.
   - The planner keeps `edit`.
   - The "Questions" bullet is scoped to plain runs.
   - `*` in `role_agent_domains` is a ConfigError.
   - An env-var-name key counts as no key.
   - A `/` model stays refused for claude and codex roles.
   - `wrapped()` matches only the argv0 place.
   - The harness argv is the PATH-found path, checked with `program()`. Its read grant covers the resolved package. A hidden `node` is refused, naming `sandbox_reads`.
   - omp's export runs once per start, with a 20 s timeout. Its failures become `LaunchError`.
9. **Nothing in these rulings is made impossible by the code.** One detail goes past the ruling text. `pi.fresh` removes a leftover directory of the same session before `os.mkdir`. A retried start of that session would otherwise always fail on "exists". Only that session's own agent could have written it, because `<run>` is in no wall's writes.
