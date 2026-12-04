# Plan: each agent kind states its own facts (issue #236)

Goal: the callers in `engine/muster/` stop naming agent kinds. Each fact about a kind (the environment of a role, the
checks before a role starts, the hosts a role can run on, how its events arrive, what only Claude Code does) moves
into that kind's adapter module (`muster/claude.py`, `codex.py`, `pi.py`, `omp.py`) as a module constant or function,
and the caller asks `core.adapter(kind)`. A refactor: no behaviour changes.

**Design:** `docs/decisions/2026-11-29-agent-kinds.md`

Branch: `chore/agent-kind-facts`

Verify the whole feature: `bash scripts/test-engine.sh tests/test_kinds.py tests/test_role_runs.py tests/test_configure.py tests/test_pipeline_no_waits.py tests/test_events.py tests/test_runs.py tests/test_pipeline_runs.py`

## Rules for every task

- Keep: one adapter module per kind and no base class (`docs/decisions/2026-11-29-agent-kinds.md`, point 1). A new fact is
  a plain module constant or function, defined in all four adapter modules with the same name, and listed in the
  docstring of `core.adapter` (`engine/muster/core.py`), which is the adapter contract. No new module, no class, no setting.
- Pattern to follow: `DIALOG`. Every adapter defines it, `core.ask_text` and `events.py:516` ask
  `core.adapter(kind).DIALOG`, and `tests/test_kinds.py::test_every_kind_has_an_adapter_with_the_contract` pins its value per kind with
  `[core.adapter(k).DIALOG for k in config.KINDS] == [True, False, False, False]`. Each task adds one test in that shape.
- `omp.py` imports `pi` and re-exports `DIALOG`, `EXTENSION` from it (`from .pi import DIALOG, EXTENSION  # noqa: F401`). An
  omp fact equal to pi's may be re-exported the same way, or written out; either is fine.
- Do not touch `adhoc.py` lines 57-92 (the pull-request lookup): another plan changes them at the same time.
- Engine rules: `engine/AGENTS.md`. Run tests only through `bash scripts/test-engine.sh <files>` from the worktree root, never pytest
  from the repository root.
- Monkeypatches in the tests target module attributes (`pi.save_role`, `pi.open`, `core.kind_of`, `pipeline.hosts.of`). Call the
  moved helpers through their module (`pi.forget(...)`, `pi.domains()`), not through a name imported into another module,
  so those patches still apply.

## Every kind check, and what becomes of it

Found with `grep -nE "\"(claude|codex|pi|omp)\"|'(claude|codex|pi|omp)'" engine/muster/*.py` and a search for `kind ==`, `kind in`.

| Where (main today) | What it decides | Outcome |
|---|---|---|
| `adhoc.py:290` reconcile, `kind in ("pi", "omp")` | a gone pi/omp session's credential is removed | moved, Task 5 (`SESSION_CREDENTIAL`) |
| `adhoc.py:469-477` role_env, codex / pi / omp branches | a role pane's own env pairs | moved, Task 1 (`role_env`) |
| `adhoc.py:525` role_footer, `== "claude"` | the role-tool-paths line, for kinds that do not source env.sh | moved, Task 3 (`ENV_FILE`) |
| `adhoc.py:760-765` launch_run, `kind in ("pi", "omp")`, `node=kind == "pi"` | domains, harness, credentials before a role | moved, Task 2 (`check_role`) |
| `adhoc.py:766-773` launch_run, the `else` of the line above | a provider/model name refused for claude and codex | moved, Task 2 (`PROVIDER_MODELS`) |
| `adhoc.py:775-786` launch_run, `kind == "codex"` | Codex home, its MCP config, no `.codex` on the base | moved, Task 2 (`check_role`) |
| `adhoc.py:1034-1035` recover, `config.model_for("claude")`, `kind="claude"` | a run from before launch records | left: a fact about old records (every one was Claude), not about a kind |
| `adhoc.py:691-692` launch_run, `kind in roles.ROLE_KINDS` | which kinds have roles | left: names no kind; `ROLE_KINDS` lists all four |
| `pipeline.py:691` prepare, `walled = kind in ("pi", "omp")` | write one settings file only, since each write makes a credential | moved, Task 5 (`SESSION_CREDENTIAL`) |
| `pipeline.py:793` close_tabs, `kind in ("pi", "omp")` | a closed session's credential is removed | moved, Task 5 (`SESSION_CREDENTIAL`) |
| `pipeline.py:1021` silent, `kind not in ("pi", "omp")` | only a session whose extension sends heartbeats is judged silent | moved, Task 4 (`EVENT_FILES`) |
| `pipeline.py:1030` lost, `!= "claude"` and `pipeline.LOST` | Claude Code's "Waiting for API response" screen line | moved, Task 3 (`LOST`) |
| `roles.py:101` host_refusal, `kind not in ("pi", "omp")` | pi/omp roles start only on herdr-core | moved, Task 4 (`ROLE_HOSTS`) |
| `roles.py:158` tier, `kind == "claude"` | haiku/sonnet/opus are Claude Code's own model names | moved, Task 3 (`TIER_NAMES`) |
| `configure.py:185`, `agent in ("pi", "omp")` | a tier's model is checked as provider/model | moved, Task 2 (`PROVIDER_MODELS`) |
| `configure.py:14` `AGENTS = ("codex", "pi", "omp")` | the kinds model_tiers maps | moved, Task 3 (`TIER_NAMES`) |
| `events.py:624` walled, `kind in ("pi", "omp")` | a role's events arrive as files (drain) | moved, Task 4 (`EVENT_FILES`) |
| `runs.py:251` issue_runs, `== "codex"` | Codex has no SessionEnd hook: the host's word ends it | moved, Task 4 (`SESSION_END`) |
| `config.py:188` `tier_owners = ... if k != "claude"` | which kinds may own a model_tiers entry | left: settings validation runs while `config` loads, and `pi.py` imports `config`, so asking an adapter there risks a circular import; one line, same fact as `TIER_NAMES` |
| `core.py:36`, `decisions.py:240`, `decisions.py:710`, `events.py:516`, `intake.py:95` `or "claude"` / `kind="claude"` | the default kind of a record or argument from before kinds | left: the default, not a rule about a kind |
| `hosts/herdr_core.py:37` `APPS = {"claude-code": "claude"}` | herdr-core's app name for Claude | left: a fact about the host's names, owned by the host |
| `cleanup.py:809` `pi.forget(...)` | every pi/omp credential of a retired run | left: no kind check; `pi.forget` already removes both kinds' directories |

## Task 1
**A role's environment comes from its adapter**

- **Exists because:** `adhoc.role_env` spells out Codex's, pi's and omp's variables; a fifth kind would have to edit adhoc.py.
- **Model:** sonnet
- **Files:** `engine/muster/claude.py`, `codex.py`, `pi.py`, `omp.py`, `adhoc.py` (role_env only), `core.py` (adapter docstring), `engine/tests/test_kinds.py`.
- **Interface:** each adapter gets `role_env(cache, settings, codex_home=None) -> list[str]`: the kind's own pairs for a role pane.
  `cache` is the run's `<run>/cache` Path, `settings` the session's settings file Path, `codex_home` the run's saved Codex home or
  None. `adhoc.role_env(card, kind="claude", codex_home=None, settings=None)` keeps its signature and its callers
  (`adhoc.py:857`, `adhoc.py:1048`, `pipeline.py:638`, `tests/test_role_runs.py`, `tests/test_kinds_live.py`) do not change.
- **Steps, test first:**
  1. In `tests/test_kinds.py`, add `test_each_adapter_gives_its_role_env`: with `cache = tmp_path / "cache"` and
     `settings = tmp_path / "settings-4.json"`, assert
     `claude.role_env(cache, settings) == []`;
     `codex.role_env(cache, settings, "/h") == [f"TMPDIR={cache / 'tmp'}", "CODEX_HOME=/h"]`;
     `pi.role_env(cache, settings) == [f"TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}", f"PI_CODING_AGENT_DIR={pi.agent_dir(settings)}", "PI_OFFLINE=1", "PI_SKIP_VERSION_CHECK=1"]`;
     `omp.role_env(cache, settings) == [f"TMPDIR={cache / 'tmp'}", f"MUSTER_EVENTS={cache / 'events'}", f"PI_CONFIG_DIR={omp.config_dir(omp.agent_dir(settings))}", f"PI_CODING_AGENT_DIR={omp.agent_dir(settings) / 'agent'}"]`.
     It fails (no `role_env` attribute).
  2. Move the three branches of `adhoc.role_env` (adhoc.py:469-477) into the adapters as written there, same order of
     pairs. `codex.role_env` keeps `codex_home or home()`. `claude.role_env` returns `[]`.
  3. In `adhoc.role_env` replace the if/elif with `own = core.adapter(kind).role_env(cache, settings, codex_home)`. Move the
     per-kind sentences of its docstring into each adapter's `role_env` docstring; keep the shared ones.
  4. Add `role_env` to the `core.adapter` docstring.
- **Keep:** the exact list `adhoc.role_env` returns for every kind, including the order (`tests/test_role_runs.py:465`, `:639-640`).

**Verify:** `bash scripts/test-engine.sh tests/test_kinds.py tests/test_role_runs.py`

## Task 2
**The checks before a role starts come from its adapter**

- **Exists because:** `adhoc.launch_run` holds pi's and omp's credential and harness checks and Codex's home and `.codex` checks,
  and `configure.py` names pi and omp to pick a validator.
- **Model:** sonnet
- **Files:** `engine/muster/claude.py`, `codex.py`, `pi.py`, `omp.py`, `adhoc.py` (launch_run, lines 756-786 today), `configure.py` (line 185), `core.py` (adapter docstring), `engine/tests/test_kinds.py`.
- **Interfaces:**
  - `PROVIDER_MODELS`: True for pi and omp (a role's model is `provider/model`), False for claude and codex.
  - `check_role(models, clone, base) -> str | None`: refuses (raises `core.LaunchError`) what this kind's role cannot start
    with, before any card or worktree; returns the Codex home a Codex role keeps, else None. `models` is the set of
    already-mapped model names the run can reach; `clone` the clone Path; `base` the base branch name.
    - claude: `return None`.
    - codex: the body of `adhoc.py:776-786` today: `codex_home = home()`, `mcp_ids(codex_home)`, the
      `git cat-file -e origin/<base>:.codex` refusal with the same message; returns `codex_home`.
    - pi: `domains()`; `harness("pi", node=True)`; `found = credentials()`; for each model `need_credential("pi", model, found)`; return None.
    - omp: `pi.domains()`; `pi.harness("omp", node=False)`; `found = credentials()` (omp's own); for each model
      `pi.need_credential("omp", model, found)`; return None.
- **Steps, test first:**
  1. In `tests/test_kinds.py` add `test_each_adapter_states_its_role_checks`: assert
     `[core.adapter(k).PROVIDER_MODELS for k in config.KINDS] == [False, False, True, True]` and
     `claude.check_role({"opus"}, tmp_path, "main") is None`. It fails today.
  2. Add the constant and function to the four adapters as above.
  3. In `adhoc.launch_run`, inside `if role:`, after the `for each in reach: roles.tier(kind, each)` loop, write:
     `adapter = core.adapter(kind)`; keep the provider/model refusal (the current `else:` body, unchanged) under
     `if not adapter.PROVIDER_MODELS:`; keep `chosen = roles.tier(kind, chosen)`; then
     `codex_home = adapter.check_role({roles.tier(kind, each) for each in reach}, clone, base)`. Delete the old pi/omp branch
     and the old `if role and kind == "codex":` block. Leave `codex_home = None` where it is set today (line 689).
  4. `configure.py:185`: `check = provider_model if core.adapter(agent).PROVIDER_MODELS else None`, with `from . import core`
     imported inside that function (the module keeps its imports light, see its docstring).
  5. Add both names to the `core.adapter` docstring.
- **Note:** `tests/test_configure.py` skips itself when the Python `scripts/test-engine.sh` picks lacks tomlkit (Hermes's
  does; `engine/.venv` does not). The configure edit is one line; the `test_kinds.py` assert covers the fact it reads.
- **Keep:** every refusal's message and the order: tiers mapped, then the provider/model refusal (claude, codex), then the
  kind's own checks; for pi/omp domains before harness before any credential is read (the comment at adhoc.py:761 says
  why). `codex.write` and `pi.write` keep their own checks at each start.

**Verify:** `bash scripts/test-engine.sh tests/test_kinds.py tests/test_role_runs.py tests/test_configure.py`

## Task 3
**What only Claude Code does is said in claude.py**

- **Exists because:** three callers test `kind == "claude"` for facts about Claude Code: its tier names, its env file, its
  screen line when it loses the API.
- **Model:** sonnet
- **Files:** `engine/muster/claude.py`, `codex.py`, `pi.py`, `omp.py`, `roles.py` (tier), `configure.py` (AGENTS, line 14, and its one use at line 182), `adhoc.py` (role_footer), `pipeline.py` (LOST at line 34, lost), `core.py` (adapter docstring), `engine/tests/test_kinds.py`.
- **Interfaces:**
  - `TIER_NAMES`: True for claude (haiku, sonnet, opus are its own model names), False for the others.
  - `ENV_FILE`: True for claude (its shell commands source `CLAUDE_ENV_FILE`, so env.sh puts the worktree's tools first
    on PATH), False for the others.
  - `LOST`: claude: the regex now at `pipeline.py:34`, moved verbatim; the others: `None`.
- **Steps, test first:**
  1. In `tests/test_kinds.py` add `test_only_claude_has_tier_names_an_env_file_and_a_lost_line`: assert
     `[core.adapter(k).TIER_NAMES for k in config.KINDS] == [True, False, False, False]`, the same for `ENV_FILE`, and
     `[core.adapter(k).LOST is None for k in config.KINDS] == [False, True, True, True]`. It fails today.
  2. Add the constants. Delete `LOST` from `pipeline.py` (nothing else reads `pipeline.LOST`; check with
     `grep -rn "LOST" engine/muster engine/tests`; the comment at pipeline.py:2111 says "LOST" as a word and stays).
  3. `roles.tier`: `if core.adapter(kind).TIER_NAMES or model not in config.TIERS: return model`. Its docstring says
     "Claude Code's own names"; keep it.
  4. `configure.py`: delete the `AGENTS` constant; in the function that loops over it (line 182) write
     `for agent in (k for k in config.KINDS if not core.adapter(k).TIER_NAMES):` (same order: codex, pi, omp). Reuse the
     function-level `from . import core` Task 2 added.
  5. `adhoc.role_footer`: `check = "" if core.adapter(core.kind_of(run.get("launch"))).ENV_FILE else "\n" + config.prompt("role-tool-paths")`;
     drop the `claude_kind` name.
  6. `pipeline.lost`: `lost_line = core.adapter(core.kind_of(rec)).LOST`; return False when `read is None or lost_line is None`;
     else `bool(lost_line.search(read(rec["pane"])))` inside the same `try`. Keep calling `core.kind_of` through `core`:
     `tests/test_pipeline_no_waits.py::test_lost_reads_only_claude_s_own_line` patches it.
  7. Add the three names to the `core.adapter` docstring.
- **Keep:** `roles.tier`'s results and error message for every kind; the configure questions and their order; the role footer
  text per kind; `lost` true only for Claude's own line.

**Verify:** `bash scripts/test-engine.sh tests/test_kinds.py tests/test_pipeline_no_waits.py tests/test_configure.py tests/test_role_runs.py`

## Task 4
**Where a role may run and how its events arrive come from its adapter**

- **Exists because:** `roles.host_refusal`, `events.walled`, `pipeline.silent` and `runs.issue_runs` each name pi, omp or Codex
  for facts about how that kind is hosted and reports.
- **Model:** sonnet
- **Files:** `engine/muster/claude.py`, `codex.py`, `pi.py`, `omp.py`, `roles.py` (host_refusal), `events.py` (walled), `pipeline.py` (silent), `runs.py` (issue_runs), `core.py` (adapter docstring), `engine/tests/test_kinds.py`.
- **Interfaces:**
  - `ROLE_HOSTS`: the hosts a role of this kind can start on, or None for every host. pi, omp: `("herdr-core",)` (the role runs
    inside srt, and only herdr-core types the wrapped line as given); claude, codex: None.
  - `EVENT_FILES`: True for pi and omp: a role's hook events, heartbeats among them, arrive as files its extension writes
    (`MUSTER_EVENTS`, `events.drain`), never from its pane. False for claude and codex.
  - `SESSION_END`: False for codex (it registers no SessionEnd hook, see `codex.HOOKS`), True for the others.
- **Steps, test first:**
  1. In `tests/test_kinds.py` add `test_each_adapter_states_its_hosts_and_events`: assert
     `[core.adapter(k).ROLE_HOSTS for k in config.KINDS] == [None, None, ("herdr-core",), ("herdr-core",)]`,
     `[... .EVENT_FILES ...] == [False, False, True, True]`, `[... .SESSION_END ...] == [True, False, True, True]`; then, with
     `monkeypatch.setitem(config.settings, "host", h)` for h in `("herdr", "orca", "herdr-core")`, assert
     `roles.host_refusal("claude") is None`, `roles.host_refusal("pi") is None` only on herdr-core, and that on herdr it contains
     `issues/105` and on orca `issues/104`. The first asserts fail today; the host_refusal ones pass (they pin behaviour).
  2. Add the constants.
  3. `roles.host_refusal`: `hosts = core.adapter(kind).ROLE_HOSTS`; `if hosts is None or host in hosts: return None`; the two
     messages stay word for word. Callers pass only kinds in `ROLE_KINDS` (adhoc.py:691, intake.py:312), so `core.adapter`
     never raises there.
  4. `events.walled`: `... and core.adapter(core.kind_of(run.get("launch"))).EVENT_FILES`. Update its docstring and the comment
     above `WALLED` only if they become wrong (they say "pi or omp"; that stays true).
  5. `pipeline.silent`: `if not core.adapter(core.kind_of(rec)).EVENT_FILES or seen.get("beat", 0) < ...: return False`.
  6. `runs.issue_runs`: `agent is None and not core.adapter(core.kind_of(launch)).SESSION_END and not (...)`; the comment
     above it stays (it explains the fact).
  7. Add the three names to the `core.adapter` docstring.
- **Keep:** which runs are walled, which sessions are judged silent, when an issue run gets session-end, and the host
  refusal messages, all unchanged.

**Verify:** `bash scripts/test-engine.sh tests/test_kinds.py tests/test_events.py tests/test_runs.py tests/test_pipeline_no_waits.py tests/test_pipeline_runs.py`

## Task 5
**Whether a session carries a credential comes from its adapter**

- **Exists because:** three places name pi and omp to decide that a session's agent directory holds a credential to remove
  (`adhoc.reconcile`, `pipeline.close_tabs`) or to write only once (the `prepare` closure in `pipeline.py`).
- **Model:** sonnet
- **Files:** `engine/muster/claude.py`, `codex.py`, `pi.py`, `omp.py`, `adhoc.py` (reconcile, line 290), `pipeline.py` (the prepare closure at line 691, close_tabs at line 793), `core.py` (adapter docstring), `engine/tests/test_kinds.py`.
- **Interface:** `SESSION_CREDENTIAL`: True for pi and omp (each `write` makes a session agent directory holding a credential,
  which `pi.forget` removes), False for claude and codex.
- **Steps, test first:**
  1. In `tests/test_kinds.py` add `test_only_pi_and_omp_sessions_carry_a_credential`: assert
     `[core.adapter(k).SESSION_CREDENTIAL for k in config.KINDS] == [False, False, True, True]`. It fails today.
  2. Add the constant.
  3. `adhoc.reconcile`: `if core.adapter(kind).SESSION_CREDENTIAL:` before the `launch_lock` / `pi.forget(directory)` lines.
  4. `pipeline.py` prepare closure: `walled = core.adapter(core.kind_of(rec)).SESSION_CREDENTIAL` (or reuse the `adapter`
     variable on the line above: `adapter.SESSION_CREDENTIAL`); rename the local to `credential` if you like, keep the comment.
  5. `pipeline.close_tabs`: `if core.adapter(core.kind_of(rec)).SESSION_CREDENTIAL:` before `pi.forget(...)`.
  6. Add the name to the `core.adapter` docstring. Then `grep -nE "\"(claude|codex|pi|omp)\"" engine/muster/*.py` must list only the
     lines the table above marks "left", the adapter modules themselves, `config.py`'s KINDS lines and `cli.py`.
- **Keep:** a credential is removed exactly when it is today (`tests/test_runs.py:1595` covers close_tabs).

**Verify:** `bash scripts/test-engine.sh tests/test_kinds.py tests/test_runs.py tests/test_role_runs.py tests/test_pipeline_runs.py`

## Task 6
**The manual names every adapter**

- **Exists because:** `docs/muster/architecture.md`'s module table lists only `claude` as "the Claude Code adapter", which is wrong
  once the adapters carry the role facts callers used to hold.
- **Model:** haiku
- **Files:** `docs/muster/architecture.md` only. `AGENTS.md`, `engine/AGENTS.md` and `docs/muster/design.md` name none of the moved
  code (checked: `grep -rn "role_env\|host_refusal\|walled\|adapter" AGENTS.md engine/AGENTS.md docs/muster`); leave them.
- **Steps:** replace the table row whose first cell is `claude` ("The Claude Code adapter: launch arguments, hook
  settings, and payload parsing") with this row:

      | `claude`, `codex`, `pi`, `omp` | One adapter per agent kind (`core.adapter`): launch arguments, hook settings, a role's environment, the checks before a role starts, the hosts a role runs on, and how its events arrive; `claude` also parses every kind's hook payloads |

**Verify:** `grep -q '^| .claude., .codex., .pi., .omp. | One adapter per agent kind' docs/muster/architecture.md`

## Not in this plan

- `config.py:188` (`tier_owners`): see the table; a later change can ask `TIER_NAMES` once config validation can import adapters.
- The pull-request lookup in `adhoc.py:57-92`: another plan.
