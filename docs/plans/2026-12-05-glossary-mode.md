# Glossary renames, step 2: level becomes mode

**Goal:** the setting that says how much an agent may decide without the person is called "mode" in every text, flag, saved name and identifier. Step 2 of the design. It also fixes issue #307 (the guard test prints OK when `git grep` fails).

**Design:** `docs/decisions/2026-12-04-glossary-renames.md`

**Branch:** `chore/glossary-mode`

**For the pull request body:** say "Closes #307". Say that this is a clean break: `decide:` in a dev-loop file, `--decide` and the `decide` key of a saved `run.json` stop working. Say that after the merge, while no muster run works, the person runs `bash scripts/renames/decide-to-mode.sh <repository> ...` once on each machine, with the path of each repository that has a dev-loop file, and then releases (the installed skills still pass `--decide` until the release).

**Whole-feature verify:** `bash hooks/glossary.test.sh && bash scripts/renames/decide-to-mode.test.sh && bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && bash scripts/test-engine.sh`

Followed: `docs/decisions/2026-12-03-one-dev-loop-reader.md` (`hooks/dev-loop.sh` prints the file's lines and is the one reader; the callers match the line), `docs/decisions/2026-11-29-symlink-proof.md` (edit `engine/skills/coordinate/SKILL.md`, then `cp` it to `skills/coordinate/SKILL.md`), `docs/surfaces.md` (no field of `status --json` holds this setting, so the surface API number stays 1). Pattern for the guard: `hooks/glossary.test.sh` as step 1 made it.

## Task 1
**The guard test learns the old names, and fails when it cannot search**

**Exists because:** without the guard the old names come back in the next change; and today the guard prints OK when `git grep` itself fails (issue #307).

**Model:** sonnet

**Files:** `hooks/glossary.test.sh`, `AGENTS.md`.

**The rename rule (the same in every task of this plan).** The setting that says how much an agent may decide without the person has the values `ask`, `auto` and `yolo`. Its old names are "level" and "decide". Its new name is "mode" (`GLOSSARY.md`, entry **Mode**). The values do not change. Rename only this setting. Do not change: "decide" as a plain verb ("you decide", "Nothing to decide yet", "What you need to decide:", "How much may it decide without you?", "How much may an agent decide without you?"), "decision", "decisions", `decisions.py`, any path under `docs/decisions/` (also when a comment or a test name quotes such a path, for example `2026-12-01-decide-together.md`), `top-level`, `toplevel`, `trust_level`, `allow_module_level`, `node.level`. Exact forms:
- the dev-loop file line and the brief line `decide: <value>` → `mode: <value>`
- the flag `--decide` → `--mode`; the placeholder `<level>` → `<mode>`
- the setting's name in backticks, `decide` → `mode`, and `decide:` in backticks → `mode:`
- prose: "the level" → "the mode", "The level" → "The mode", "This repository's level is" → "This repository's mode is", "the run's level" → "the run's mode", "at level `yolo`" → "at mode `yolo`". The sentence "The level is the `decide` setting." → "It is the `mode` setting." The sentence "It is the `decide` setting." → "It is the `mode` setting."
- every other whole word "level" or "levels" that means this setting becomes "mode" or "modes" (for example "at level `auto` or `yolo`", "at this level", "at each level", "its level's table", "takes no level", "the level table", "the repository's level"); reword so that the sentence still reads. The guard test `hooks/glossary.test.sh` fails on any whole word "level" outside the skipped paths, so search again after your edits: `git grep -n -i -E 'decide|level' -- <your files>` must show only the plain uses listed above.
- no behaviour changes. The old names stop working: add no fallback that reads an old name.

Steps:
1. In `hooks/glossary.test.sh` replace the line `RETIRED=('shel[fv]')` with exactly:

```bash
RETIRED=('shel[fv]' '--decide' 'decide: ?(ask|auto|yolo|always|<)' '`decide:?`' 'decide(Of|=)' 'this\.decide' $'["\']decide["\']'
  'level(Of|Now|Line|Pick|_Q)' 'orchestrator\.level' '(^|[^a-z_.-])levels?([^a-z_]|$)')
```

   The last expression is the whole word "level" or "levels" (so `top-level`, `toplevel`, `trust_level` and `node.level` pass). `git grep -E` on macOS has no `\b`: do not use it.
2. In the `SKIP=(...)` line add two entries before the closing bracket: `':!scripts/renames'` (the scripts there rewrite saved files and must name the old words) and `':!engine/muster/gitleaks.toml'` (vendored data).
3. Issue #307. After the line `[ $# -gt 0 ] || set -- .` add:

```bash
for p in "$@"; do [ -e "$p" ] || { echo "glossary.test.sh: no such path: $p" >&2; exit 2; }; done
```

   and replace the line that starts `if git grep -n -I -i -E --untracked` with:

```bash
  rc=0; git grep -n -I -i -E --untracked -e "$re" -- "$@" "${SKIP[@]}" || rc=$?
  [ "$rc" -le 1 ] || { echo "glossary.test.sh: git grep failed (exit $rc) for: $re" >&2; exit 2; }
  [ "$rc" != 0 ] || bad=1
```

4. Update the comment at the top of the script: the usage line gains "exit 2: a path does not exist or git grep failed".
5. `AGENTS.md`: apply the rename rule to the whole file (search for `decide` and `level`; the hits are in the bullets that start `- \`hooks/routing.md\`` and `- \`herdr/mods/forge/ui.js\``). `levelLine` becomes `modeLine`. In the bullet that starts `- \`GLOSSARY.md\``, remove `\`level\`, ` from the list of avoided words that older docs still use.
6. Check by hand: `bash hooks/glossary.test.sh no/such/path` exits 2. `bash hooks/glossary.test.sh` (whole repository) fails now and lists the old names: that is correct until Task 4 is done.

**Verify:** `bash hooks/glossary.test.sh AGENTS.md && { bash hooks/glossary.test.sh no/such/path; [ $? -eq 2 ]; }`

## Task 2
**The engine: `--mode`, the `mode` key of run.json, and `orchestrator.mode`**

**Exists because:** the engine holds the flag and the saved key; while it says "decide" and "level", every new text copies those names.

**Model:** sonnet

**Files:** `engine/muster/cli.py`, `engine/muster/adhoc.py`, `engine/muster/orchestrator.py`, `engine/muster/pipeline.py`, `engine/muster/release.py`, `engine/muster/roles.py`, every file under `engine/muster/` with the words "module level", `engine/tests/test_orchestrator.py`, `test_orchestrator_answer.py`, `test_orchestrator_build.py`, `test_orchestrator_hold.py`, `test_orchestrator_merge.py`, `test_orchestrator_root.py` (all in `engine/tests/`), `engine/skills/coordinate/SKILL.md` and its copy `skills/coordinate/SKILL.md`, `docs/muster/reference.md`, `docs/surfaces.md`, `dev_scripts/setup-worktree.sh`, new `scripts/renames/decide-to-mode.sh` and `scripts/renames/decide-to-mode.test.sh`. Read `engine/AGENTS.md` first: its rules apply. Never run pytest from the repository root: use `bash scripts/test-engine.sh <files>`.

**The rename rule (the same in every task of this plan).** The setting that says how much an agent may decide without the person has the values `ask`, `auto` and `yolo`. Its old names are "level" and "decide". Its new name is "mode" (`GLOSSARY.md`, entry **Mode**). The values do not change. Rename only this setting. Do not change: "decide" as a plain verb ("you decide", "Nothing to decide yet", "What you need to decide:", "How much may it decide without you?", "How much may an agent decide without you?"), "decision", "decisions", `decisions.py`, any path under `docs/decisions/` (also when a comment or a test name quotes such a path, for example `2026-12-01-decide-together.md`), `top-level`, `toplevel`, `trust_level`, `allow_module_level`, `node.level`. Exact forms:
- the dev-loop file line and the brief line `decide: <value>` → `mode: <value>`
- the flag `--decide` → `--mode`; the placeholder `<level>` → `<mode>`
- the setting's name in backticks, `decide` → `mode`, and `decide:` in backticks → `mode:`
- prose: "the level" → "the mode", "The level" → "The mode", "This repository's level is" → "This repository's mode is", "the run's level" → "the run's mode", "at level `yolo`" → "at mode `yolo`". The sentence "The level is the `decide` setting." → "It is the `mode` setting." The sentence "It is the `decide` setting." → "It is the `mode` setting."
- every other whole word "level" or "levels" that means this setting becomes "mode" or "modes" (for example "at level `auto` or `yolo`", "at this level", "at each level", "its level's table", "takes no level", "the level table", "the repository's level"); reword so that the sentence still reads. The guard test `hooks/glossary.test.sh` fails on any whole word "level" outside the skipped paths, so search again after your edits: `git grep -n -i -E 'decide|level' -- <your files>` must show only the plain uses listed above.
- no behaviour changes. The old names stop working: add no fallback that reads an old name.

Exact names in the engine:
- `engine/muster/cli.py` (search `"--decide"`): the argument becomes `"--mode"`; its `dest` becomes `mode` by itself. Keep `choices` and the help text, with "level" → "mode" if the help says it.
- `engine/muster/adhoc.py`: the parameter `decide` of `launch_run` → `mode`, and every use of that parameter in the function (search `decide`; the uses are near `orchestrator.LEVELS`, `orchestrator.TIER`, `run["decide"] = decide` and `getattr(args, "decide", None)`). The saved key: `run["decide"]` → `run["mode"]`. The call near the end of the file, `decide=getattr(args, "decide", None)` → `mode=getattr(args, "mode", None)` (the keyword and the attribute both). The error texts: `--decide is one of` → `--mode is one of`, `--decide goes with --plan, --design or --bug` → `--mode goes with --plan, --design or --bug`, `at --decide auto or yolo` → `at --mode auto or yolo`. The docstring line `decide: ask, auto or yolo, kept in run.json` → `mode: ask, auto or yolo, kept in run.json`. The usage text at the top of the file, if it lists `--decide`.
- `engine/muster/orchestrator.py`: `LEVELS` → `MODES`; `def level(run)` → `def mode(run)`, which returns `run.get("mode") or "ask"`; the parameter `level_` of `may_ask` and `may` → `mode_`; "level" → "mode" in the docstrings and comments.
- `engine/muster/pipeline.py`, `release.py`: every `orchestrator.level(` → `orchestrator.mode(`; "level" → "mode" in the docstrings (search `level`). Do NOT rename the local variable `decide` in `pipeline.py` (two places, each starts `decide = "What you need to decide:`): it is a text, not the setting. `release.py`: "handed off with --decide" → "handed off with --mode".
- `engine/muster/roles.py`: the comment "within the level the human chose" → "within the mode the human chose".
- "module level": in every file under `engine/muster/` replace the words `at module level` with `at the top of the module` (`git grep -n -i 'module level' -- engine/muster` lists them, about 16 comment lines; if a line has "module level" in another phrase, reword it so that the whole word "level" is gone). In `dev_scripts/setup-worktree.sh` line 3, "one level down" → "one folder down". These are comments only. The guard test of Task 1 fails on the whole word "level".
- Tests (`engine/tests/test_orchestrator*.py`): the same renames (`orchestrator.level` → `orchestrator.mode`, `"decide"` keys → `"mode"`, `decide=` keyword → `mode=`, parameters and locals named `decide` → `mode` (also inside strings that name parameters: `parametrize("text,decide,reached", ...)` → `"text,mode,reached"` with its test function's parameter, and helper signatures such as `at(p, decide)`, `launched(..., decide)`, `ran_on_disk(decide)`, `bug_at(env, monkeypatch, decide)`), `.decide` on parsed args → `.mode`, `--decide` → `--mode`, the pinned error texts above). Test names: `test_the_level_is_kept_in_run_json` → `test_the_mode_is_kept_in_run_json`, `test_no_decide_keeps_no_key` → `test_no_mode_keeps_no_key`, `test_an_unknown_level_is_refused` → `test_an_unknown_mode_is_refused`, `test_a_choice_the_level_does_not_allow_is_handed_up` → `test_a_choice_the_mode_does_not_allow_is_handed_up`. If a test module imports `mode` as a local name that shadows a function, pick `mode_`.
- `engine/skills/coordinate/SKILL.md`: apply the rename rule (search `decide`; two paragraphs, one with `decide: auto` and `--decide <level>`, one with `--decide yolo` and "within the level the human chose"). Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
- `docs/muster/reference.md` and `docs/surfaces.md`: apply the rename rule (search `--decide` and `level`).

The script, `scripts/renames/decide-to-mode.sh` (new, executable). It is the one-time rewrite of saved names on a machine:

```bash
#!/usr/bin/env bash
# One-time rewrite for the rename of the setting "decide" to "mode" (docs/decisions/2026-12-04-glossary-renames.md, step 2).
# Usage: bash scripts/renames/decide-to-mode.sh [repository ...]
# It renames the "decide" key of every run.json of standalone muster (${MUSTER_HOME:-~/.muster}/data/runs/) and of a
# Hermes-installed muster (${HERMES_HOME:-~/.hermes}/plugin-data/muster/runs/), and the line "decide: <value>" of each
# given repository's dev-loop file (.claude/dev-loop.md, .claude/tally-dev-loop.md).
# Run it while no muster run works: it takes no lock. A dev-loop file is tracked: commit the change in that
# repository yourself. Safe to run twice.
set -euo pipefail
for runs in "${MUSTER_HOME:-$HOME/.muster}/data/runs" "${HERMES_HOME:-$HOME/.hermes}/plugin-data/muster/runs"; do
  [ -d "$runs" ] || continue
  for f in "$runs"/*/run.json; do
    [ -f "$f" ] || continue
    python3 - "$f" <<'PY'
import json, os, sys
p = sys.argv[1]
run = json.load(open(p))
if "decide" in run:
    run["mode"] = run.pop("decide")
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(run))
    os.replace(p + ".tmp", p)
    print("renamed the key in", p)
PY
  done
done
for repo in "$@"; do
  for f in "$repo/.claude/dev-loop.md" "$repo/.claude/tally-dev-loop.md"; do
    [ -f "$f" ] || continue
    if grep -q '^decide: ' "$f"; then
      sed -i.bak 's/^decide: /mode: /' "$f" && rm -f "$f.bak"
      echo "renamed the line in $f"
    fi
  done
done
```

The file is written as `save_json` in `engine/muster/core.py` writes it (compact `json.dumps`, no newline, a `.tmp` file then `os.replace`). Both scripts are run with `bash <file>`: no `chmod` is needed. Before you rely on the Hermes path, read `data_dir` in `engine/muster/config.py` and correct the path in the script if that function gives a different default.

Its test, `scripts/renames/decide-to-mode.test.sh` (new): in a `mktemp -d` folder make `home/data/runs/t_1/run.json` with `{"decide": "auto", "title": "x"}` and `repo/.claude/dev-loop.md` with the lines `routing: on` and `decide: yolo`; run `MUSTER_HOME=<tmp>/home bash scripts/renames/decide-to-mode.sh <tmp>/repo` two times; then assert with `jq -e '.mode == "auto" and (has("decide") | not) and .title == "x"'` on the run.json and `grep -qx 'mode: yolo'` on the dev-loop file, and `if grep -q '^decide' "$f"; then echo "the decide line is still there" >&2; exit 1; fi` (not `! grep`: `set -e` ignores a command that starts with `!`); set `HERMES_HOME=<tmp>/hermes` in the same command so that the test touches no real folder; print `decide-to-mode.test.sh: OK`. Start the test with `set -euo pipefail`, `here=$(cd "$(dirname "$0")" && pwd)` and `cd "$here/../.."`.

**Verify:** `bash hooks/glossary.test.sh engine docs/muster docs/surfaces.md skills/coordinate dev_scripts && bash hooks/standards.test.sh && bash scripts/renames/decide-to-mode.test.sh && bash scripts/test-engine.sh tests/test_orchestrator.py tests/test_orchestrator_answer.py tests/test_orchestrator_build.py tests/test_orchestrator_hold.py tests/test_orchestrator_merge.py tests/test_orchestrator_root.py tests/test_cli.py`

## Task 3
**The hook, the routing block, the pi extension and the skills read and write `mode:`**

**Exists because:** these files read the dev-loop file's line and tell every agent the setting's name; while they say `decide`, a renamed dev-loop file is not read.

**Model:** sonnet

**Files:** `.claude/dev-loop.md`, `hooks/session-start.sh`, `hooks/session-start.test.sh`, `hooks/dev-loop.sh` (one comment), `hooks/routing.md`, `pi/extensions/routing.ts`, `skills/brainstorm/SKILL.md`, `skills/debug/SKILL.md`, `skills/plan/SKILL.md`, `skills/start/SKILL.md`, `skills/build/SKILL.md`, `skills/review-branch/SKILL.md`, `skills/setup/SKILL.md`, `herdr/mods/forge/contract.test.js`, `README.md`. Do not edit `skills/coordinate/SKILL.md` (it is a copy of an engine file and is already renamed) and do not edit `herdr/mods/forge/model.js`, `main.js` or `model.test.js` (the next task).

**The rename rule (the same in every task of this plan).** The setting that says how much an agent may decide without the person has the values `ask`, `auto` and `yolo`. Its old names are "level" and "decide". Its new name is "mode" (`GLOSSARY.md`, entry **Mode**). The values do not change. Rename only this setting. Do not change: "decide" as a plain verb ("you decide", "Nothing to decide yet", "What you need to decide:", "How much may it decide without you?", "How much may an agent decide without you?"), "decision", "decisions", `decisions.py`, any path under `docs/decisions/` (also when a comment or a test name quotes such a path, for example `2026-12-01-decide-together.md`), `top-level`, `toplevel`, `trust_level`, `allow_module_level`, `node.level`. Exact forms:
- the dev-loop file line and the brief line `decide: <value>` → `mode: <value>`
- the flag `--decide` → `--mode`; the placeholder `<level>` → `<mode>`
- the setting's name in backticks, `decide` → `mode`, and `decide:` in backticks → `mode:`
- prose: "the level" → "the mode", "The level" → "The mode", "This repository's level is" → "This repository's mode is", "the run's level" → "the run's mode", "at level `yolo`" → "at mode `yolo`". The sentence "The level is the `decide` setting." → "It is the `mode` setting." The sentence "It is the `decide` setting." → "It is the `mode` setting."
- every other whole word "level" or "levels" that means this setting becomes "mode" or "modes" (for example "at level `auto` or `yolo`", "at this level", "at each level", "its level's table", "takes no level", "the level table", "the repository's level"); reword so that the sentence still reads. The guard test `hooks/glossary.test.sh` fails on any whole word "level" outside the skipped paths, so search again after your edits: `git grep -n -i -E 'decide|level' -- <your files>` must show only the plain uses listed above.
- no behaviour changes. The old names stop working: add no fallback that reads an old name.

Steps:
1. `.claude/dev-loop.md`: the line `decide: yolo` → `mode: yolo`.
2. `hooks/session-start.sh` (search `decide`): the shell variable `level` → `mode`; it greps `'^mode: '`; the `case` patterns become `"mode: auto"|"mode: yolo"`; the text becomes `This repository's mode is ${mode#mode: }.`; the comment above says "mode". Keep the path `docs/decisions/2026-12-01-decide-together.md` in the comment as it is.
3. `pi/extensions/routing.ts`: `levelLine` → `modeLine` (definition and its one call); the local `level` → `mode`; it reads the line `mode: ` (`startsWith("mode: ")`, `.slice("mode: ".length)`); the text becomes `This repository's mode is ${mode}.`.
4. `hooks/session-start.test.sh`: the same renames. Every fixture line `decide: <value>` → `mode: <value>` (also `decide: always` and any other bad value); every `sed -n 's/^decide: //p'` (three places) → `sed -n 's/^mode: //p'`; every `printf` fixture that holds `decide: ` (also the ones with `\r\n` or other lines before it); the patterns `This repository.s level` → `This repository.s mode`, `level is auto[.]` → `mode is auto[.]`; `levelLine` → `modeLine`; the texts `This repository\x27s level is` → `This repository\x27s mode is`; the messages "routing.ts level line disagrees" and "routing.ts takes the branch level" say "mode". Comments: "level" → "mode". Lines where "decides" is a plain verb stay.
5. `hooks/dev-loop.sh` line 3: "must not raise its own level" → "must not raise its own mode".
6. `hooks/routing.md` (one line, starts "How much you decide without the human is the level"): → "How much you decide without the human is the mode: ask, auto or yolo. It is the `mode` setting. A setting (`mode`, `build-with`, ..." and so on through the line by the rename rule ("whose level the line after this block names" → "whose mode the line after this block names"; "A level that is anything else, or nothing, is `ask`." → "A mode that is anything else, or nothing, is `ask`."). Check the whole file for "level".
7. The seven skills: apply the rename rule to every hit of `decide` and `level` (`git grep -n -i -E 'decide|level' -- skills` lists them). The paragraph that starts `**The level.**` becomes: `**The mode.** It says how much you decide without the human: \`ask\`, \`auto\` or \`yolo\`. It is the \`mode\` setting. A setting (\`mode\`, \`build-with\`, ...` (the rest of the paragraph by the rule; "A level that is anything else" → "A mode that is anything else"). Cross-references `(**The level** above)` and `(**The level** in Handing off below)` → `**The mode**`. `--decide <level>` → `--mode <mode>`. "(the level is auto)" → "(the mode is auto)". In `skills/plan/SKILL.md` and `skills/start/SKILL.md`: "the line `decide: <level>` (always, `decide: ask` too: main's dev-loop file must not win over the level you were given)" → "the line `mode: <mode>` (always, `mode: ask` too: main's dev-loop file must not win over the mode you were given)", and `--decide ask|auto|yolo` → `--mode ask|auto|yolo`. In `skills/review-branch/SKILL.md`: "Then the level decides what happens. The level is the `decide` setting." → "Then the mode decides what happens. It is the `mode` setting." In `skills/setup/SKILL.md`: the written lines `decide: ask`, `decide: auto`, `decide: yolo` and the example `    decide: ask` → `mode: ...`; the question "How much may an agent decide without you?" and the heading "How much an agent decides" stay. `skills/pause/SKILL.md` has only `--show-toplevel`: no change.
8. `herdr/mods/forge/contract.test.js`: change every pinned text to the new text of steps 6 and 7 (search `decide` and `level`): `"--decide <level>"` → `"--mode <mode>"` (two places, one is `skill("coordinate").includes(...)`), `"**The level.**"` → `"**The mode.**"`, the `order` constant (it starts "The level is the `decide` setting. A setting (`decide`,"): its new value is the same text with the first sentence replaced by "It is the `mode` setting." and every other `decide` → `mode` and "level" → "mode". The test slices `order` from "A setting (" to "the first line" and looks for those slices in the skills and in `hooks/routing.md`: so in steps 6 and 7 the text from "A setting (" to "the first line" must be the same in every skill and in `hooks/routing.md` as it is today, with only `decide` → `mode`. Run the test to prove it, the `skill("plan").split("the line `decide: <level>` ...")` text, the `"`--decide ask|auto|yolo`, `--hand-off` and `--agent <kind>`"` text, and the setup lines. Test names: the prefix `decide-together:` → `mode:`, and "read the level" / "takes the level" / "asks the level" → "the mode". The comment `// decide-together: the level and the flags` → `// mode: the mode and the flags`. In the regular expression that holds `level\.sh|for f in dev-loop\.md`, delete the alternative `level\.sh|` (the guard test now fails on the word in any skill). Do not change the tests that hold the retired words (ad hoc, supervised, walled, grade).
9. `README.md`: apply the rename rule (search `--decide`, `decide:` and `level`).

**Verify:** `bash hooks/glossary.test.sh .claude hooks pi skills README.md herdr/mods/forge/contract.test.js && bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/contract.test.js`

## Task 4
**Home: the names in `model.js` and `main.js`**

**Exists because:** Home builds the flag for `/forge:start` and for `muster launch`, and asks the engine whether it has the flag; with the old flag a start from Home is refused.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`.

**The rename rule (the same in every task of this plan).** The setting that says how much an agent may decide without the person has the values `ask`, `auto` and `yolo`. Its old names are "level" and "decide". Its new name is "mode" (`GLOSSARY.md`, entry **Mode**). The values do not change. Rename only this setting. Do not change: "decide" as a plain verb ("you decide", "Nothing to decide yet", "What you need to decide:", "How much may it decide without you?", "How much may an agent decide without you?"), "decision", "decisions", `decisions.py`, any path under `docs/decisions/` (also when a comment or a test name quotes such a path, for example `2026-12-01-decide-together.md`), `top-level`, `toplevel`, `trust_level`, `allow_module_level`, `node.level`. Exact forms:
- the dev-loop file line and the brief line `decide: <value>` → `mode: <value>`
- the flag `--decide` → `--mode`; the placeholder `<level>` → `<mode>`
- the setting's name in backticks, `decide` → `mode`, and `decide:` in backticks → `mode:`
- prose: "the level" → "the mode", "The level" → "The mode", "This repository's level is" → "This repository's mode is", "the run's level" → "the run's mode", "at level `yolo`" → "at mode `yolo`". The sentence "The level is the `decide` setting." → "It is the `mode` setting." The sentence "It is the `decide` setting." → "It is the `mode` setting."
- every other whole word "level" or "levels" that means this setting becomes "mode" or "modes" (for example "at level `auto` or `yolo`", "at this level", "at each level", "its level's table", "takes no level", "the level table", "the repository's level"); reword so that the sentence still reads. The guard test `hooks/glossary.test.sh` fails on any whole word "level" outside the skipped paths, so search again after your edits: `git grep -n -i -E 'decide|level' -- <your files>` must show only the plain uses listed above.
- no behaviour changes. The old names stop working: add no fallback that reads an old name.

Exact names (rename the definition, every import and every use; `git grep -n -E 'decide|[Ll]evel|LEVEL' -- herdr/mods/forge` lists them):
- `main.js` already has a field `this.mode` with the values `"issue"` and `"scratch"` (what the Start dialog starts from; 11 uses, some in long lines). First, and alone, rename that field to `this.startFrom` in every place (`git grep -n 'this\.mode' -- herdr/mods/forge/main.js` must then print nothing), so that "mode" has one meaning; run `node --test herdr/mods/forge/model.test.js` (some tests read `main.js` as text: update a test that pins `this.mode`). Only then do the renames below.
- `model.js`: `LEVEL_Q` → `MODE_Q` (its text "How much may it decide without you?" stays); `LEVELS` → `MODES`; `decideOf` → `modeOf` (it now reads the setting named `"mode"`: `setting(text, "mode", [...])`); `levelOf = (pick, decide) => pick ?? decide ?? "ask"` → `modeFor = (pick, fileMode) => pick ?? fileMode ?? "ask"`; `startArgs`: the parameter `level` → `mode` and the flag text `--decide ${level}` → `--mode ${mode}`; `handOffArgv`: the parameter `decide` → `mode` and `["--decide", decide]` → `["--mode", mode]`; in `REPO_SCRIPT`, `for f in bug issue decide` → `for f in bug issue mode` (it tests `launch --help` for `--mode` and prints `@@<n>-has mode`); comments by the rule (keep the path `docs/decisions/2026-12-01-decide-together.md`).
- `main.js`: `this.decide` → `this.fileMode`; `this.levelPick` → `this.modePick`; `levelNow()` → `modeNow()`; `m.has.includes("decide")` → `m.has.includes("mode")` and the property it fills, `decide:` → `mode:` (it is the argument of `handOffArgv`); the parameter `level` of `draftStart` → `mode`; locals `level` → `mode` (also where they are passed as `startArgs({ ..., level })` → `mode`); the local `lv` stays; the arrow function `const level = ([key, label, hint]) => Radio(...)` → `const modeRadio`, and its use `LEVELS.map(level)` → `MODES.map(modeRadio)`; `const levels` → `const modes`, and its use `el.child(levels)` → `el.child(modes)`; `this.decide` is set in more than one place (search it): rename every one; comments by the rule.
- `model.test.js`: the same names in the import and the tests; `["bug","decide"]` → `["bug","mode"]` and the faked `launch --help` text beside it prints `--mode`; every expected text `--decide auto` and so on → `--mode auto`; `/LEVELS\.map\(/` → `/MODES\.map\(/`; test names that say "level" say "mode" (for example "Show the level in Home"). The test that holds the retired words (`doesNotMatch`) stays.

**Verify:** `bash hooks/glossary.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

## Not in this plan

- Steps 3 to 9 of the design.
- Issue #308 (a paused track needs its `Branch:` line): its own pull request.
- The key `"mode"` in `engine/muster/cards.py` (`{"mode": "wake"}`): it is a parameter of the Hermes board, not this setting.
