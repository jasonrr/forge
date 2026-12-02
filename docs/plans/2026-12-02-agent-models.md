# Models for Codex, pi and omp — plan

**Goal:** choose the model of each Codex, pi and omp agent forge starts, the way Claude's model words already work, and let muster's `model_tiers` name the agent.

**Design:** `docs/decisions/2026-12-02-agent-models.md`

**Branch:** `feat/agent-models-2`

**Verify the whole feature:** `bash hooks/standards.test.sh && node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js && bash scripts/test-engine.sh tests/test_roles.py tests/test_config.py`

Followed: `roles.tier` and `config.require`'s `model_tiers` check (`engine/muster/roles.py`, `engine/muster/config.py`); the one-identical-sentence contract tests in `herdr/mods/forge/contract.test.js` (the `decide-together` tests); `/forge:setup`'s question-then-exact-line pattern (section 3c, `decide:`). `docs/decisions/2026-11-29-agent-kinds.md` (model_tiers, provider/model for pi and omp).

Deviation from the design: `skills/debug/SKILL.md` names no model word, so the sentence goes only in plan, build and review-branch.

## Task 1
**Muster: a model_tiers entry may name its agent**

- **Exists because:** `model_tiers` is one list for every agent, so a person who uses both Codex and omp cannot map `sonnet` to a Codex model and to an omp `provider/model` at once.
- **Model:** sonnet
- **Files:** `engine/muster/config.py`, `engine/muster/roles.py`, `engine/plugin.yaml`, `engine/tests/test_config.py`, `engine/tests/test_roles.py`, `docs/muster/setup.md`, `docs/muster/reference.md`.
- **Interfaces:** `roles.tier(kind, model)` keeps its signature and return value. Entry form: `[<kind>:]<tier>=<model>`, `<kind>` one of `codex`, `pi`, `omp`. Callers (`adhoc.launch_run`, `pipeline.start_session`) do not change.

Steps, test first:

1. In `engine/tests/test_roles.py`, after `test_a_tier_is_claudes_own_name_and_another_kinds_model_tiers_entry`, add:

   ```python
   def test_a_model_tiers_entry_for_the_kind_wins_over_one_for_every_kind(monkeypatch):
       monkeypatch.setitem(config.settings, "model_tiers",
                           ["sonnet=gpt-6.2-sol", "omp:sonnet=openai/gpt-5.4", " codex : opus = gpt-6.2 "])
       assert roles.tier("omp", "sonnet") == "openai/gpt-5.4"
       assert roles.tier("codex", "sonnet") == "gpt-6.2-sol"  # no codex entry: the one for every kind
       assert roles.tier("codex", "opus") == "gpt-6.2"
       assert roles.tier("claude", "sonnet") == "sonnet"
       with pytest.raises(core.LaunchError, match=r"model_tiers.*opus.*pi"):
           roles.tier("pi", "opus")  # codex's entry is not pi's
   ```

2. In `engine/tests/test_config.py`, add these rows to the `test_require_rejects_bad_role_settings` parameter list, after `("model_tiers", ["sonnet=a", "sonnet=b"], "model_tiers"),`:

   ```python
       ("model_tiers", ["claude:sonnet=x"], "model_tiers"),
       ("model_tiers", ["gemini:sonnet=x"], "model_tiers"),
       ("model_tiers", ["codex:sonnet=a", "codex:sonnet=b"], "model_tiers"),
   ```

   and after `test_model_tiers_take_one_model_per_tier_name` add:

   ```python
   def test_model_tiers_may_name_the_agent_once_per_tier():
       config.settings.update(approver_login="me", repos=["o/a"], approver_id=7,
                              model_tiers=["sonnet=gpt-6.2-sol", "codex:sonnet=gpt-6.2", "omp:sonnet=openai/gpt-5.4"])
       config.require()
   ```

   Run `bash scripts/test-engine.sh tests/test_roles.py tests/test_config.py`: the two new test functions fail (the three new rows already pass, because the old check refuses them too).

3. In `engine/muster/config.py`, replace the `model_tiers` check (the loop that starts `for item in settings["model_tiers"]:` and the `names` duplicate check after it) with:

   ```python
       tier_owners = tuple(k for k in KINDS if k != "claude")
       seen = []
       for item in settings["model_tiers"]:
           name, eq, model = item.partition("=")
           owner, colon, word = name.rpartition(":")
           owner, word = owner.strip(), word.strip()
           if (not eq or word not in TIERS or (colon and owner not in tier_owners)
                   or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", model.strip())):
               raise ConfigError(f"muster: model_tiers entry {item!r} is not [agent:]tier=model "
                                 f"(agent: {', '.join(tier_owners)}; tier: {', '.join(TIERS)})")
           seen.append((owner, word))
       if len(set(seen)) < len(seen):
           raise ConfigError("muster: model_tiers names a tier twice for one agent")
   ```

4. In `engine/muster/roles.py`, replace the body of `tier` after its `if kind == "claude" or model not in config.TIERS: return model` lines with:

   ```python
       found = {}
       for item in config.settings["model_tiers"]:
           name, _, value = item.partition("=")
           owner, _, word = name.rpartition(":")
           if word.strip() == model and owner.strip() in ("", kind):
               found[owner.strip()] = value.strip()
       if kind in found:
           return found[kind]
       if "" in found:
           return found[""]
       raise core.LaunchError(f"model_tiers has no {model} entry for {kind}: a {kind} role or pipeline needs one "
                              f"(model_tiers: [\"{kind}:{model}=<a {kind} model>\"])")
   ```

   and change its docstring's last clause to: "so for another kind its own `<kind>:<tier>` entry in model_tiers, else the entry with no kind; any other name (or "", the harness's default) as given."

5. Docs, one sentence each:
   - `engine/plugin.yaml`, the `model_tiers` description: `"[agent:]tier=model (sonnet=gpt-6.2-sol, omp:sonnet=openai/gpt-5.4): the model a role or pipeline on an agent kind other than claude gets for haiku, sonnet or opus; an entry naming the agent wins over one without; a missing tier refuses the launch; ignored for claude"`.
   - `docs/muster/setup.md`, the `model_tiers` bullet: after its first sentence add "An entry may start with an agent, `codex:`, `pi:` or `omp:` (`omp:sonnet=openai/gpt-5.4`). For a run of that agent it wins over an entry with no agent, so one list can serve several agents. The same tier twice for one agent is refused."
   - `engine/muster/pi.py`, the `need provider/model` error (the one ending `Set it with "
     f"--model, agent_model, reviewer_model or model_tiers"`): end its text with `model_tiers (an entry for this agent, {kind}:sonnet=…, wins over one for every agent)`.
   - `docs/muster/reference.md` line with `go through \`model_tiers\``: end it with "(an entry for that agent, `codex:sonnet=…`, wins over one for every agent)".

**Verify:** `bash scripts/test-engine.sh tests/test_roles.py tests/test_config.py`

## Task 2
**Skills: a model word maps through the agent's line**

- **Exists because:** in Codex, pi and omp the reviewers and builders forge starts take no model flag, so `sonnet` reviewers and the `builder-model` answer do nothing there.
- **Model:** sonnet
- **Files:** `skills/plan/SKILL.md`, `skills/build/SKILL.md`, `skills/review-branch/SKILL.md`, `herdr/mods/forge/contract.test.js`, `AGENTS.md`.
- **Interfaces:** reads the dev-loop file line `<kind>-models: <word>=<model> …` that Task 3's setup writes. The sentence below is `MODELS`.

The sentence (`MODELS`), exactly:

> In Codex, pi or omp, a model word (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that word, with `<kind>` = `codex`, `pi` or `omp`: `grep -m1 '^<kind>-models:'` prints that line, and after the colon it holds words `<word>=<model>` separated by spaces. When the line or the word is missing, pass no model, as before.

Steps, test first:

1. In `herdr/mods/forge/contract.test.js`, at the end, add:

   ```js
   const MODELS = "In Codex, pi or omp, a model word (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that word, with `<kind>` = `codex`, `pi` or `omp`: `grep -m1 '^<kind>-models:'` prints that line, and after the colon it holds words `<word>=<model>` separated by spaces. When the line or the word is missing, pass no model, as before.";
   test("agent-models: plan, build and review-branch map a model word through the agent's line, in one sentence", () => {
     for (const name of ["plan", "build", "review-branch"]) assert.equal(skill(name).split(MODELS).length, 2, name);
     const rb = skill("review-branch");
     for (const w of ["`-m <sonnet's model>`", "`pi --model <sonnet's model>`", "`omp --model <sonnet's model>`"]) assert.ok(rb.includes(w), w);
     const plan = skill("plan");
     for (const w of ["`\"-m\",\"<builder model>\"`", "`[\"pi\",\"--model\",\"<builder model>\"]`", "`[\"omp\",\"--model\",\"<builder model>\"]`"]) assert.ok(plan.includes(w), w);
   });
   ```

   Run `node --test herdr/mods/forge/contract.test.js`: it fails.

2. `skills/review-branch/SKILL.md`: put `MODELS` as its own paragraph directly before the paragraph that starts "In the Herdr desktop app (`$HC_TERMINAL_ID` set — this wins over `HERDR_ENV`), run reviewers". Then in that paragraph replace

   `**codex** \`codex --no-daemon --dangerously-bypass-approvals-and-sandbox\` (its model comes from its own config), **pi** \`pi --provider "$PI_PROVIDER" --model "$PI_MODEL"\` (both non-empty), **omp** \`omp\` (its model comes from its own config).`

   with

   `**codex** \`codex --no-daemon --dangerously-bypass-approvals-and-sandbox\`, plus \`-m <sonnet's model>\` when the codex line maps \`sonnet\`; **pi** \`pi --model <sonnet's model>\` when the pi line maps \`sonnet\`, else \`pi --provider "$PI_PROVIDER" --model "$PI_MODEL"\` (both non-empty); **omp** \`omp --model <sonnet's model>\` when the omp line maps \`sonnet\`, else \`omp\`.`

   and in the next sentence replace "Any other kind, or pi without both values:" with "Any other kind, or pi with neither a mapped `sonnet` nor both values:". In the herdr paragraph that follows, replace

   `**codex** \`codex --dangerously-bypass-approvals-and-sandbox\`, **pi** \`pi --provider "$PI_PROVIDER" --model "$PI_MODEL"\` (both non-empty), **omp** \`omp\`; any other kind, or pi without both values,`

   with

   `**codex** \`codex --dangerously-bypass-approvals-and-sandbox\` (plus \`-m <sonnet's model>\` when mapped), **pi** \`pi --model <sonnet's model>\` when mapped, else \`pi --provider "$PI_PROVIDER" --model "$PI_MODEL"\` (both non-empty), **omp** \`omp\` (plus \`--model <sonnet's model>\` when mapped); any other kind, or pi with neither,`

3. `skills/plan/SKILL.md`: put `MODELS` as its own paragraph directly before the line that starts "Then hand off to the build:". In the desktop **Dispatch** bullet replace

   `**pi** → \`["pi","--provider","<PI_PROVIDER>","--model","<PI_MODEL>"]\`, both non-empty;`

   with

   `**pi** → \`["pi","--model","<builder model>"]\` when the pi line maps the builder-model answer, else \`["pi","--provider","<PI_PROVIDER>","--model","<PI_MODEL>"]\`, both non-empty;`

   replace

   `and Codex takes its model from its own config, so the builder-model answer is ignored;`

   with

   `and Codex gets \`"-m","<builder model>"\` added to the argv when the codex line maps the builder-model answer, else it takes its model from its own config;`

   and replace

   `**omp** → \`["omp"]\` — omp takes its model from its own config, so the builder-model answer is ignored.`

   with

   `**omp** → \`["omp","--model","<builder model>"]\` when the omp line maps the builder-model answer, else \`["omp"]\`.`

   `<builder model>` is the model the line gives the builder-model answer. In the herdr **Dispatch** bullet, replace "**pi** → `-- --provider "$PI_PROVIDER" --model "$PI_MODEL"`, requiring both non-empty;" with "**pi** → `-- --model <builder model>` when the pi line maps the builder-model answer, else `-- --provider "$PI_PROVIDER" --model "$PI_MODEL"`, requiring both non-empty;", replace "(Codex's own sandbox off, as in the desktop app);" with "(Codex's own sandbox off, as in the desktop app), plus `-m <builder model>` when the codex line maps the builder-model answer; **omp** → `-- --model <builder model>` when the omp line maps it, else no tail;", and leave "**any other kind** → no tail, it launches bare as today." as it is.

4. `skills/build/SKILL.md`: in step 2 (**Implement.**), insert `MODELS` followed by one space directly before the words "The brief is self-contained", so it is its own sentence inside step 2, before "The brief includes:". Step 4's `sonnet` reviewer follows the same sentence; add nothing there.

5. `AGENTS.md`: at the end of the `skills/*/SKILL.md` bullet (the line that starts "- `skills/*/SKILL.md` — the six skills"), add a sentence: "In Codex, pi or omp a model word (`haiku`, `sonnet`, `opus`, `fable`) maps through the dev-loop file's `codex-models:`, `pi-models:` or `omp-models:` line (`<word>=<model>` separated by spaces); with none, the agent starts with its own default model."

**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Task 3
**Setup asks the models of the other agents and writes their lines**

- **Exists because:** without it a person must know and type the `<kind>-models:` line format by hand, and setup still says other agents "launch bare".
- **Model:** sonnet
- **Files:** `skills/setup/SKILL.md`, `herdr/mods/forge/contract.test.js`.
- **Interfaces:** writes `codex-models:`, `pi-models:`, `omp-models:` lines in the form Task 2 reads.

Steps, test first:

1. In `herdr/mods/forge/contract.test.js`, at the end, add:

   ```js
   test("agent-models: setup asks the other agents' models and writes one line each", () => {
     const s = skill("setup");
     for (const w of ["## 3a. Models for Codex, pi and omp", "`codex-models:`", "`pi-models:`", "`omp-models:`", "`<word>=<model>`", "provider/model"]) assert.ok(s.includes(w), w);
     assert.ok(!s.includes("other agent kinds launch bare"));
   });
   ```

   Run `node --test herdr/mods/forge/contract.test.js`: it fails.

2. In `skills/setup/SKILL.md`, replace the text "Only Claude- and" + newline + "Pi-kind panes consume it; other agent kinds launch bare, as today." (it spans a line break) with "Claude uses the word as its model. Codex, pi and omp use the model their line from section 3a gives the word, and start with their own default model when there is none."

3. Directly before the heading `## 3b. Handing work over (only when it can be)`, add:

   ```markdown
   ## 3a. Models for Codex, pi and omp

   Ask (use AskUserQuestion when available, multiSelect) which other agents you run forge in: Codex, pi, omp, or none. For each one picked, ask one free-text question (the answer typed as Other): its models as words `<word>=<model>` separated by spaces, for any of `haiku`, `sonnet`, `opus` and `fable`, with an example such as `sonnet=gpt-5.4 opus=gpt-6.2-sol`. A word left out keeps that agent's default for it. For pi and omp, say that provider/model (`openai/gpt-5.4`) is the safe form. Drop any word that is not one of the four, and say so. Write one line per agent that got at least one model, in this order: `haiku`, `sonnet`, `opus`, `fable`:

       codex-models: sonnet=gpt-5.4 opus=gpt-6.2-sol

   The lines are `codex-models:`, `pi-models:` and `omp-models:`. No agent picked writes no line.

   Say what the lines are, in one line: in that agent, reviewers use the `sonnet` model and builders the model of the `builder-model` word; a missing line or word keeps the agent's own default.
   ```

4. In section 1, in the list of what can be changed in an existing file, after "builder model," add "the models of Codex, pi and omp (section 3a),".

5. In section 5's example file, add the line `    codex-models: sonnet=gpt-5.4 opus=gpt-6.2-sol` after `    builder-model: opus`, and after "The `build-with` line is there only when section 3b asked." add "A `<kind>-models:` line is there only for an agent section 3a got models for."

**Verify:** `node --test herdr/mods/forge/contract.test.js`

## Not in this plan

- `fable` as a muster tier; muster reading the dev-loop file; Home choosing a model (the design's cut list).
- Checking live whether Codex's `spawn_agent` takes a model: the build reports what it sees, if it runs in Codex.
