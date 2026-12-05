# Glossary renames, step 4: tier and model word become model name

**Goal:** a model's short name is called "model name" in every text, setting and identifier. Step 4 of the design.

**Design:** `docs/decisions/2026-12-04-glossary-renames.md`

**Branch:** `chore/glossary-model-name`

**For the pull request body:** say that this is a clean break: the engine setting `model_tiers` is now `model_names`. Standalone muster refuses a settings file that still has the old key ("unknown settings"); a Hermes-installed muster ignores the old key, so its mapping is lost with no message until the script has run. Directly after the merge the person runs `bash scripts/renames/model-tiers.sh` once on each machine (an editable `muster` follows `main`, so muster stops with that error until the script has run).

**Whole-feature verify:** `bash hooks/glossary.test.sh && bash scripts/renames/model-tiers.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh`

Followed: the guard and `scripts/renames/` as the earlier steps made them (`scripts/renames/decide-to-mode.sh` and its test are the pattern for the script here). The tasks are built in order; the guard with no path argument passes only after the last task.

## Task 1
**The guard words, the engine setting `model_names`, and the engine's names**

**Exists because:** the engine calls a model's short name a "tier" in its setting, its error texts and its identifiers, and people type the setting.

**Model:** sonnet

**Files:** `hooks/glossary.test.sh`; in `engine/muster/`: `config.py`, `roles.py`, `configure.py`, `adhoc.py`, `pipeline.py`, `orchestrator.py`, `conflicts.py`, `core.py`, `claude.py`, `codex.py`, `omp.py`, `pi.py`, `channels/slack.py`, `channels/telegram.py`; `engine/plugin.yaml`; in `engine/tests/`: `test_roles.py`, `test_config.py`, `test_pipeline_runs.py`, `test_configure.py`, `test_role_runs.py`, `test_orchestrator.py`, `test_pipeline_design.py`, `test_kinds.py`, `test_gateway.py`, `test_surfaces_doc.py`; `docs/muster/setup.md`, `docs/muster/reference.md`; new `scripts/renames/model-tiers.sh` and `scripts/renames/model-tiers.test.sh`. Read `engine/AGENTS.md` first: its rules apply. Never run pytest from the repository root: use `bash scripts/test-engine.sh <files>`.

**The rename rule (the same in every task of this plan).** A short name for a model (`haiku`, `sonnet`, `opus`, `fable`) is a "model name" (`GLOSSARY.md`, entry **Model name**; _Avoid_: model word, tier). Old words: "tier" and "model word". Rename every "tier" that means a model's short name, and every "model word". Do not change: the key `tier:` and the property `.tier` in `pi/extensions/show.ts` and `pi/extensions/show.test.mjs` (omp's own approval API), the dev-loop file's `<kind>-models:` lines, the flag `--model`, the plan line `**Model:**`, and words that only hold the letters ("frontier"). Text forms: "a model word" → "a model name"; "that word" (when it means the model name) → "that name"; `<word>=<model>` → `<name>=<model>`; `--model <word>` → `--model <name>`; `[agent:]tier=model` → `[agent:]name=model`; "the tier the plan names" → "the model the plan names". The guard test `hooks/glossary.test.sh` fails on the whole word "tier" or "tiers" (also inside names such as `model_tiers` and `FIX_TIER`), but it cannot see `tier:` or a name after a dot in `pi/extensions/`, so it is not proof: after your edits `git grep -n -i -E 'tier|model.word' -- <your files>` must show only the allowed uses above. Do not edit `GLOSSARY.md`. No behaviour changes. The old names stop working: add no fallback that reads an old name.

Steps:
1. `hooks/glossary.test.sh`: add two entries to the `RETIRED=(...)` list, exactly `'(^|[^a-z.])tiers?([^a-z:]|$)'`, `'\.tier(s|_|\()'`, `'orchestrator\.tier'` and `'model[ _-]word'`. (The first skips `.tier` and `tier:`, which are omp's API in `pi/extensions/`; the second and third find the engine's names after a dot.) The new script files of step 6 hold the old key on purpose: the guard skips them through its entry `':!scripts/renames'`, which an earlier step added; if the guard fails on those files, stop and report that the earlier step is missing.
2. Exact names in the engine (`git grep -n -i tier -- engine` lists every line; rename the definition and every use, also in the tests):
   - the setting `model_tiers` → `model_names` (the default in `config.py`, the checks, `config.settings["model_tiers"]` in `roles.py`, `get("model_tiers")` and `values["model_tiers"]` in `configure.py`, the key in `engine/plugin.yaml`, every error text and comment that names it, every test that sets or reads it);
   - `config.TIERS` → `config.MODEL_NAMES`;
   - the adapter attribute `TIER_NAMES` (in `claude.py`, `codex.py`, `omp.py`, `pi.py`, read in `roles.py` and `configure.py`, described in the docstring of `core.py`) → `OWN_MODEL_NAMES`;
   - `roles.tier(kind, model)` → `roles.mapped_model(kind, model)`, also where a test names it as a string (`monkeypatch.setattr(roles, "tier", ...)` → `"mapped_model"`) (`config.model_for` exists already and is a different function: do not touch it);
   - `configure.tiers_of` → `configure.names_of`; `configure.with_tiers` → `configure.with_names`; in `configure.py`: inside `with_names` the comprehension variable `tier` → `name`; in the function that asks the questions (it holds `tiers = list(get("model_tiers"))` and `for tier in config.TIERS`) the local `tiers` → `saved` and the loop variable `tier` → `name`; `names_of` keeps its parameter `entries` and its local `name`; the prompt text `f"{agent} {tier}: blank for none"` prints the same words as before;
   - `config.py`: the local `tier_owners` → `name_owners`;
   - `pipeline.FIX_TIER` → `pipeline.FIX_MODEL`; `pipeline.PLANNER_TIER` → `pipeline.PLANNER_MODEL`; `orchestrator.TIER` → `orchestrator.MODEL`;
   - these new names were checked on 5 December 2026: none exists in `engine/`. When all renames are done, `git grep -n -i tier -- engine docs/muster` must print nothing (comments too: "any tier", "The tiers", "model tier" → "model name").
3. Texts in the engine: `config.py` error "model_tiers entry {item!r} is not [agent:]tier=model (agent: ...; tier: ...)" → "model_names entry {item!r} is not [agent:]name=model (agent: ...; name: ...)"; "model_tiers names a tier twice for one agent" → "model_names has the same name twice for one agent"; `roles.py` "model_tiers has no {model} entry for {kind} ... (model_tiers: [...])" → the same with `model_names`; `configure.py` prompt `f"{agent} {tier}: blank for none"` → the same text with the renamed variable; `engine/plugin.yaml` description: "tier=model" → "name=model", "a missing tier refuses the launch" → "a missing name refuses the launch"; docstrings and comments by the rule (`<kind>:<tier>` → `<kind>:<name>`). Tests that match these texts (`match="model_tiers.*haiku"` and so on) change with them. Test names: "tier" → "model_name" so that the name still reads (for example `test_with_tiers_...` → `test_with_names_...`, `test_the_tier_reach_includes_the_orchestrators` → `test_the_model_reach_includes_the_orchestrators`).
4. Other meanings in the engine, reworded so that the word is gone: `engine/muster/channels/slack.py` "no session or permanent tiers" → "no session or permanent grants"; `engine/muster/channels/telegram.py` "a tier the card does not offer" → "a grant the card does not offer"; `engine/tests/test_gateway.py` "a tier the card lacks fails closed" → "a grant the card lacks fails closed" (all three are comments or test names; no user text changes). `engine/tests/test_surfaces_doc.py`: in the regular expression of retired words, delete the alternative `|muster tier` (the glossary guard now fails on the word in every file).
5. `docs/muster/setup.md` and `docs/muster/reference.md`: `model_tiers` → `model_names`; the format `[agent:]tier=model` → `[agent:]name=model`; "same tier twice" → "same name twice"; "A name that is not a tier passes as written" → "A name that is not a model name passes as written".
6. `scripts/renames/model-tiers.sh` (new; run with `bash`, no `chmod`):

```bash
#!/usr/bin/env bash
# One-time rewrite for the rename of the engine setting model_tiers to model_names
# (docs/decisions/2026-12-04-glossary-renames.md, step 4).
# Usage: bash scripts/renames/model-tiers.sh
# It renames the key in standalone muster's settings (${MUSTER_HOME:-~/.muster}/config.toml) and in Hermes's
# config.yaml (${HERMES_HOME:-~/.hermes}/config.yaml). Safe to run twice.
set -euo pipefail
hh="${HERMES_HOME:-$HOME/.hermes}"
for f in "${MUSTER_HOME:-$HOME/.muster}/config.toml" "$hh/config.yaml" "$hh"/profiles/*/config.yaml; do
  [ -f "$f" ] || continue
  if grep -q -E '^[[:space:]]*model_tiers[[:space:]]*[=:]' "$f"; then
    tmp=$(mktemp "${TMPDIR:-/tmp}/model-tiers.XXXXXX"); sed -E 's/^([[:space:]]*)model_tiers([[:space:]]*[=:])/\1model_names\2/' "$f" > "$tmp"; cat "$tmp" > "$f"; rm -f "$tmp"
    echo "renamed the key in $f"
  fi
done
```

   Read `scripts/renames/decide-to-mode.sh` first: this script keeps its rules (a file is rewritten through `mktemp` and `cat`, so a symlink stays a symlink and an existing `.bak` file is not touched; a Hermes profile under `profiles/*/` is its own home).
7. `scripts/renames/model-tiers.test.sh` (new), shaped as `scripts/renames/decide-to-mode.test.sh` (read it first); add a third file `hermes/profiles/p1/config.yaml` with the same nested lines and assert it too: in a `mktemp -d` folder make `home/config.toml` with the lines `agent_kind = "claude"` and `model_tiers = ["codex:sonnet=gpt-x"]`, and `hermes/config.yaml` with a nested line `      model_tiers:` followed by `        - codex:sonnet=gpt-x`; run `MUSTER_HOME=<tmp>/home HERMES_HOME=<tmp>/hermes bash scripts/renames/model-tiers.sh` two times; assert `grep -qx 'model_names = \["codex:sonnet=gpt-x"\]' home/config.toml`, `grep -q '^      model_names:$' hermes/config.yaml`, that the other lines are unchanged (`grep -qx 'agent_kind = "claude"' home/config.toml` and `grep -qx '        - codex:sonnet=gpt-x' hermes/config.yaml`), and that no file under the folder still holds the old key (`if grep -r -q model_tiers <tmp>; then ... exit 1; fi`); print `model-tiers.test.sh: OK`. Never write `! command` as an assertion: `set -e` ignores it.

**Verify:** `bash hooks/glossary.test.sh engine docs/muster scripts && bash scripts/renames/model-tiers.test.sh && bash scripts/test-engine.sh tests/test_roles.py tests/test_config.py tests/test_pipeline_runs.py tests/test_configure.py tests/test_role_runs.py tests/test_orchestrator.py tests/test_pipeline_design.py tests/test_kinds.py tests/test_gateway.py tests/test_surfaces_doc.py`

## Task 2
**The skills, `AGENTS.md` and the Orca file say "model name"**

**Exists because:** the skills tell every agent how to map a model's short name, and they call it a "model word".

**Model:** sonnet

**Files:** `skills/plan/SKILL.md`, `skills/build/SKILL.md`, `skills/review-branch/SKILL.md`, `skills/setup/SKILL.md`, `multiplexers/orca.md`, `AGENTS.md`, `herdr/mods/forge/contract.test.js`.

**The rename rule (the same in every task of this plan).** A short name for a model (`haiku`, `sonnet`, `opus`, `fable`) is a "model name" (`GLOSSARY.md`, entry **Model name**; _Avoid_: model word, tier). Old words: "tier" and "model word". Rename every "tier" that means a model's short name, and every "model word". Do not change: the key `tier:` and the property `.tier` in `pi/extensions/show.ts` and `pi/extensions/show.test.mjs` (omp's own approval API), the dev-loop file's `<kind>-models:` lines, the flag `--model`, the plan line `**Model:**`, and words that only hold the letters ("frontier"). Text forms: "a model word" → "a model name"; "that word" (when it means the model name) → "that name"; `<word>=<model>` → `<name>=<model>`; `--model <word>` → `--model <name>`; `[agent:]tier=model` → `[agent:]name=model`; "the tier the plan names" → "the model the plan names". The guard test `hooks/glossary.test.sh` fails on the whole word "tier" or "tiers" (also inside names such as `model_tiers` and `FIX_TIER`), but it cannot see `tier:` or a name after a dot in `pi/extensions/`, so it is not proof: after your edits `git grep -n -i -E 'tier|model.word' -- <your files>` must show only the allowed uses above. Do not edit `GLOSSARY.md`. No behaviour changes. The old names stop working: add no fallback that reads an old name.

Steps (`git grep -n -i -E 'tier|model.word' -- skills multiplexers AGENTS.md herdr/mods/forge` lists every line):
1. The sentence that `skills/plan/SKILL.md`, `skills/build/SKILL.md` and `skills/review-branch/SKILL.md` share (it starts "In Codex, pi or omp, a model word"). Replace it in each of the three skills with exactly this text, character for character:

   > In Codex, pi or omp, a model name (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that name, with `<kind>` = `codex`, `pi` or `omp`: `bash ../../hooks/dev-loop.sh | grep -m1 '^<kind>-models:'` (the path is relative to the directory this SKILL.md is in) prints that line, and after the colon it holds entries `<name>=<model>` separated by spaces. When the line or the name is missing, pass no model, as before.

2. `herdr/mods/forge/contract.test.js`: the constant `MODELS` holds that sentence: give it the new text of step 1 (the test needs the constant to be found exactly one time in each of the three skills). The test name "map a model word through the agent's line" → "map a model name through the agent's line". Other pinned texts with "model word" or `<word>` in this file change with the skills.
3. `skills/build/SKILL.md`: "the tier the plan names" → "the model the plan names". `skills/setup/SKILL.md`: "on whatever tier that names" → "on whatever model that names"; and its uses of "word" for a model name (the guard cannot see these; `git grep -n -w -i -E 'words?' -- skills/setup/SKILL.md` lists them): "Claude uses the word as its model" → "Claude uses the name as its model"; "gives the word" → "gives the name"; "its models as words `<word>=<model>` separated by spaces" → "its models as entries `<name>=<model>` separated by spaces"; "A word left out" → "A name left out"; "Drop any word" → "Drop any name"; "the model of the `builder-model` word; a missing line or word" → "the model that the `builder-model` name gives; a missing line or name". The phrase "in exactly these words" stays. In `herdr/mods/forge/contract.test.js`, the test of the setup skill pins `` "`<word>=<model>`" ``: → `` "`<name>=<model>`" ``.
4. `multiplexers/orca.md`: "a model word from the skill" → "a model name from the skill"; `--model <word>` → `--model <name>`.
5. `AGENTS.md`: in the bullet that starts `- \`skills/*/SKILL.md\``, "a model word (`haiku`, ...)" → "a model name (`haiku`, ...)" and `<word>=<model>` → `<name>=<model>`. In the bullet that starts `- \`show/\` is the show tool`, "asks through omp's own approval (`approval` tier)" → "asks through omp's own approval".

**Verify:** `bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/contract.test.js && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`

## Not in this plan

- Steps 5 to 9 of the design.
- The dev-loop file's `<kind>-models:` lines and the flag `--model`: they keep their names.
