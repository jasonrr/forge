# Glossary renames, step 3: parked becomes hidden (pages) and not fixed (findings)

**Goal:** the word "park" is gone from code and text. A page of the show tool is "hidden". A finding that a change does not fix is "not fixed" and is put in an issue. Step 3 of the design; the design names only the show tool, and the glossary's _Avoid_ lines for **Finding** and **Pause** add the findings meaning, which the same guard word covers.

**Design:** `docs/decisions/2026-12-04-glossary-renames.md`

**Branch:** `chore/glossary-hidden`

**For the pull request body:** say that this is a clean break. The show command `parks` is now `hidden`; saved page records `*.parked` are now `*.hidden`; `FORGE_SHOW_PARK_MS` is now `FORGE_SHOW_HIDE_MS`; the report-line field and the Deviations field `parked:` are now `not fixed:`; the task keys `parked` and `parked_filed` of a saved `pipeline.json` are now `issue` and `issue_findings`. After the merge, while no muster run works, the person runs `bash scripts/renames/parked.sh` once on each machine, then releases. Say plainly: a run that was in flight with findings put in an issue reads as clean until the script has run, so run the script before muster's next flush. A machine with an older `show.mjs` answers nothing to `hidden`, so its pages stay as panes until it is updated (the existing fallback).

**Whole-feature verify:** `bash hooks/glossary.test.sh && bash scripts/renames/parked.test.sh && node --test show/*.test.mjs && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && bash scripts/test-engine.sh`

Followed: `docs/decisions/2026-11-29-symlink-proof.md` (edit `engine/skills/coordinate/SKILL.md`, then `cp` it to `skills/coordinate/SKILL.md`); the guard and `scripts/renames/` as steps 1 and 2 made them (`scripts/renames/decide-to-mode.sh` and its test are the pattern for the script here).

## Task 1
**The guard word, and the show tool's hidden pages**

**Exists because:** "parked page" hides what the thing is; the show tool's command, saved file suffix and variable carry the word to every reader.

**Model:** sonnet

**Files:** `hooks/glossary.test.sh`, `show/show.mjs`, `show/show.test.mjs`, `herdr/mods/forge-show/main.js` (one comment), `AGENTS.md`, new `scripts/renames/parked.sh` and `scripts/renames/parked.test.sh`.

**The rename rule (the same in every task of this plan).** The word "park" (park, parks, parked, parking) is retired (`GLOSSARY.md`: **Hidden page**, _Avoid_ parked page; **Finding**, _Avoid_ parked finding; **Pause**, _Avoid_ park). It has two meanings in this repository, and each gets its own new word:
- In the show tool, a page that is not shown where it was made, because a window on another machine shows it: "parked" → "hidden", "to park" → "to hide", "parking" → "hiding".
- In the engine, the skills and Home, a review finding that is not fixed in the change and goes into a GitHub issue: "parked" → "not fixed" (the finding) or "put in an issue" (the act). The typed field `parked:` → `not fixed:`.
Do not change: `spark`, `sparkline`, and `terminal.park` (the name of Herdr's own API method, in code and in test fakes). The guard test `hooks/glossary.test.sh` fails on any other "park", so after your edits `git grep -n -i park -- <your files> | grep -v -i -E 'spark|terminal\.park'` must print nothing (check each remaining `spark` hit: `isParked` holds the letters "spark" and is NOT allowed). Do not edit `GLOSSARY.md`. The tasks of this plan are built in order; the guard with no path argument passes only after the last task. No behaviour changes. The old names stop working: add no fallback that reads an old name.

Steps:
1. `hooks/glossary.test.sh`: add three entries to the `RETIRED=(...)` list, exactly `'(^|[^s.])park'`, `'(^|[^l])\.park'` and `'ispark'`. The first is the word (not `spark`); the second finds it after a dot (`.parked`, `lands.parks`) but not in `terminal.park`; the third finds `isParked`, which the first cannot see.
2. `show/show.mjs` (`git grep -n -i park -- show/show.mjs` lists the lines). Exact names: the CLI command `parks` → `hidden` (the dispatch `cmd === 'parks'`, the header comment, and the probe that runs `node "$1" parks` on the other machine → `node "$1" hidden`; its answer `yes` stays); the function `park(serve)` → `hide(serve)` and its calls; the option `parked` of `mirrorFor` (`{ parked = false }`) → `hidden`, and every use; the file suffixes `'.parked'` → `'.hidden'` and `.parked.hold` → `.hidden.hold`; the variable `FORGE_SHOW_PARK_MS` → `FORGE_SHOW_HIDE_MS`; the log text "its show.mjs predates parking; left as a pane" → "its show.mjs cannot hide pages; left as a pane"; comments by the rule ("parked page terminals" → "hidden page terminals"). `'terminal.park'` stays. The file already uses "hide" and "hidden" as plain words in two places ("hide the record while the mirror dies", "it may be hidden"): leave them.
3. `show/show.test.mjs`: the same names. Helpers `parkedRig` → `hiddenRig`, `parkedServe` → `hiddenServe`, `seedParked` → `seedHidden`; the option `parked:` of `mirrorRig` → `hidden:`; the option `o.parks` / `{ parks: '' }` of the fake → `o.hidden` / `{ hidden: '' }`, and the fake's pattern that matches the probe command (`*parks*`) → `*hidden*` (the fake tests its argument `$6`, which is the probe's command text; no other command the fake sees holds "hidden"); record paths `t5-chk.parked` → `t5-chk.hidden`; `FORGE_SHOW_PARK_MS` → `FORGE_SHOW_HIDE_MS`; every test name by the rule. Assertions on `terminal.park` stay.
4. `herdr/mods/forge-show/main.js`: the comment "strand a parked page nobody can see" → "strand a hidden page nobody can see".
5. `AGENTS.md`, the bullet that starts `- \`show/\` is the show tool`: the command list `parks` → `hidden`; "The remote pane is parked, `open` treats a parked page terminal as open, and pages parked by a window that died hard reopen" → "The remote pane is hidden, `open` treats a hidden page terminal as open, and pages hidden by a window that died hard reopen".
6. `scripts/renames/parked.sh` (new; run with `bash`, no `chmod`):

```bash
#!/usr/bin/env bash
# One-time rewrite for the retired word "park" (docs/decisions/2026-12-04-glossary-renames.md, step 3).
# Usage: bash scripts/renames/parked.sh
# It renames the show tool's saved page records (*.parked -> *.hidden, *.parked.hold -> *.hidden.hold) under
# ${FORGE_SHOW_DIR:-~/.cache/forge/show}/remote/, and the task keys "parked" -> "issue" and "parked_filed" ->
# "issue_findings" of every pipeline.json of standalone muster (${MUSTER_HOME:-~/.muster}/data/runs/) and of a
# Hermes-installed muster (${HERMES_HOME:-~/.hermes}/plugin-data/muster/runs/).
# Run it while no muster run works and no show watcher runs: it takes no lock. Safe to run twice.
set -euo pipefail
show="${FORGE_SHOW_DIR:-$HOME/.cache/forge/show}/remote"
if [ -d "$show" ]; then
  find "$show" -type f \( -name '*.parked' -o -name '*.parked.hold' \) | while IFS= read -r f; do
    case "$f" in *.parked.hold) to="${f%.parked.hold}.hidden.hold" ;; *) to="${f%.parked}.hidden" ;; esac
    mv "$f" "$to"; echo "renamed $f"
  done
fi
for runs in "${MUSTER_HOME:-$HOME/.muster}/data/runs" "${HERMES_HOME:-$HOME/.hermes}/plugin-data/muster/runs"; do
  [ -d "$runs" ] || continue
  for f in "$runs"/*/pipeline.json; do
    [ -f "$f" ] || continue
    python3 - "$f" <<'PY'
import json, os, sys
p = sys.argv[1]
state = json.load(open(p))
changed = False
for t in state.get("tasks") or []:
    for old, new in (("parked", "issue"), ("parked_filed", "issue_findings")):
        if old in t:
            t[new] = t.pop(old)
            changed = True
if changed:
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(state))
    os.replace(p + ".tmp", p)
    print("renamed the keys in", p)
PY
  done
done
```

7. `scripts/renames/parked.test.sh` (new), shaped as `scripts/renames/decide-to-mode.test.sh`: in a `mktemp -d` folder make `show/remote/box/t5-chk.parked` and `show/remote/box/t6.parked.hold` (any text), and `home/data/runs/t_1/pipeline.json` with `{"tasks": [{"n": 1, "parked": "https://x/1", "parked_filed": [["a"]]}, {"n": 2}], "note": "x"}`; run `FORGE_SHOW_DIR=<tmp>/show MUSTER_HOME=<tmp>/home HERMES_HOME=<tmp>/hermes bash scripts/renames/parked.sh` two times; assert that `t5-chk.hidden` and `t6.hidden.hold` exist, that no file with "parked" in its name is left (`if find <tmp> -name '*parked*' | grep -q .; then ... exit 1; fi`), and `jq -e '.tasks[0].issue == "https://x/1" and .tasks[0].issue_findings == [["a"]] and (.tasks[0] | has("parked") | not) and .note == "x"'` on the pipeline.json; print `parked.test.sh: OK`. Never write `! command` as an assertion: `set -e` ignores it.

**Verify:** `bash hooks/glossary.test.sh show herdr/mods/forge-show AGENTS.md && bash scripts/renames/parked.test.sh && node --test show/*.test.mjs`

## Task 2
**The engine: a finding that is not fixed is put in an issue**

**Exists because:** the engine's pipeline calls an unfixed finding "parked" in function names, saved keys, briefs and the Deviations line that the skills copy.

**Model:** sonnet

**Files:** `engine/muster/pipeline.py`, `engine/muster/lands.py`, `engine/tests/test_pipeline_park.py` (renamed to `engine/tests/test_pipeline_unfixed.py` with `git mv`), `engine/tests/test_lands.py`, `engine/tests/test_pipeline_branch.py`, `engine/tests/test_pipeline_text.py`, `engine/tests/contract/deviations.md`, `engine/prompts/builder-workflow.md`, the four files `engine/tests/golden/ad-hoc-footer.txt`, `issue-bug-human-bot.txt`, `issue-feature-auto-nonote.txt`, `issue-feature-human-nobot.txt` (in `engine/tests/golden/`), `engine/skills/coordinate/SKILL.md` and its copy `skills/coordinate/SKILL.md`, `docs/muster/reference.md`, `docs/muster/setup.md`. Read `engine/AGENTS.md` first: its rules apply. Never run pytest from the repository root: use `bash scripts/test-engine.sh <files>`.

**The rename rule (the same in every task of this plan).** The word "park" (park, parks, parked, parking) is retired (`GLOSSARY.md`: **Hidden page**, _Avoid_ parked page; **Finding**, _Avoid_ parked finding; **Pause**, _Avoid_ park). It has two meanings in this repository, and each gets its own new word:
- In the show tool, a page that is not shown where it was made, because a window on another machine shows it: "parked" → "hidden", "to park" → "to hide", "parking" → "hiding".
- In the engine, the skills and Home, a review finding that is not fixed in the change and goes into a GitHub issue: "parked" → "not fixed" (the finding) or "put in an issue" (the act). The typed field `parked:` → `not fixed:`.
Do not change: `spark`, `sparkline`, and `terminal.park` (the name of Herdr's own API method, in code and in test fakes). The guard test `hooks/glossary.test.sh` fails on any other "park", so after your edits `git grep -n -i park -- <your files> | grep -v -i -E 'spark|terminal\.park'` must print nothing (check each remaining `spark` hit: `isParked` holds the letters "spark" and is NOT allowed). Do not edit `GLOSSARY.md`. The tasks of this plan are built in order; the guard with no path argument passes only after the last task. No behaviour changes. The old names stop working: add no fallback that reads an old name.

Exact names (`git grep -n -i park -- engine docs/muster` lists every line):
- `engine/muster/pipeline.py`: `parked_findings(state)` → `unfixed_findings(state)`; the parameter `parked=()` of `branch_brief` → `unfixed=()` (and its uses and its caller's argument); the saved task keys `"parked"` → `"issue"` and `"parked_filed"` → `"issue_findings"` (every `t["parked"]`, `t.get("parked")`, `task["parked"]`, `task.get("parked")`, `task.setdefault("parked_filed", [])`, `t.get("parked_filed", [])`); `parked_issue(...)` → `unfixed_issue(...)`; `park(run, state, task, found)` → `file_unfixed(run, state, task, found)`; the local `parked = " and ".join(notes) or "none"` → `unfixed`; the comment key `f"task-{n}-parked"` → `f"task-{n}-unfixed"`. Texts: the brief heading `## Findings already parked` → `## Findings already in an issue`; "the review's open findings were parked at the round limit, none of them a p1" → "the review's open findings were put in an issue at the round limit, none of them a p1"; the Deviations bullets `— parked: {parked}` → `— not fixed: {unfixed}` and `— parked: none` → `— not fixed: none`; "findings left at the round limit, parked in {url}" → "findings left at the round limit, now in {url}"; "task {n} parked in {url}, not commented yet" → "task {n} put in {url}, not commented yet"; "could not be parked in an issue" → "could not be put in an issue"; docstrings and comments by the rule ("never parked" → "never put in an issue").
- `engine/muster/lands.py`: `def parks(run)` → `def may_file_unfixed(run)`; its docstring "may be parked in an issue" → "may be put in an issue"; its caller in `pipeline.py` (`lands.parks(run)` → `lands.may_file_unfixed(run)`) and in `engine/tests/test_lands.py` (`lands.parks`, and the test name `test_a_conflict_run_never_parks` → `test_a_conflict_run_never_files_unfixed`, which calls `lands.may_file_unfixed`).
- Tests: `git mv engine/tests/test_pipeline_park.py engine/tests/test_pipeline_unfixed.py`, then the same names and texts inside it (keys, `"task-1-parked"` → `"task-1-unfixed"`, `"task-1-parked-2"` → `"task-1-unfixed-2"`, the heading, the pinned texts, the module docstring, and every test name: "parked" → "unfixed" or "put_in_an_issue" so that the name still reads). The same in `test_pipeline_branch.py` (`parked=`, `parked_filed=`, one test name) and `test_pipeline_text.py` (`— parked: none` → `— not fixed: none`). An assertion that the old word is absent from a brief (`assert "parked" not in pipeline.branch_brief(...)`) becomes `assert "already in an issue" not in ...`. Search `engine/tests` for any other file that names `test_pipeline_park` and update it; ignore `engine/hermes_muster.egg-info/` (a build artefact, not tracked).
- `engine/tests/contract/deviations.md`: the three bullets, `— parked: ` → `— not fixed: `.
- `engine/prompts/builder-workflow.md` (item 11): "(fixed, or parked and why)" → "(fixed, or not fixed and why)". Make the same replacement by hand in the four golden files named above (each holds a copy of that item). If a test regenerates golden files with `MUSTER_REGOLD=1`, do not use it for these four: edit the one phrase.
- `engine/skills/coordinate/SKILL.md`: "what was parked and why" → "what was not fixed and why". Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
- `docs/muster/reference.md`: the bullet shape `— parked: …` → `— not fixed: …`. `docs/muster/setup.md`: the word "parked" → "not fixed" in two places (search "park"; in one of them the phrase "findings parked at a task's round limit" is split over two lines).

**Verify:** `bash hooks/glossary.test.sh engine docs/muster skills/coordinate && bash hooks/standards.test.sh && bash scripts/test-engine.sh tests/test_pipeline_unfixed.py tests/test_lands.py tests/test_pipeline_branch.py tests/test_pipeline_text.py tests/test_prompts.py`

## Task 3
**The skills, the multiplexer files and Home say "not fixed"**

**Exists because:** the skills and the multiplexer files hold the report line and the Deviations line that agents type; Home's backlog shows the word to the person.

**Model:** sonnet

**Files:** `skills/build/SKILL.md`, `skills/plan/SKILL.md`, `skills/review-branch/SKILL.md`, `multiplexers/herdr-app.md`, `multiplexers/herdr.md`, `multiplexers/orca.md` (only if it has the word), `herdr/mods/forge/model.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/contract.test.js`. Do not edit `skills/coordinate/SKILL.md` (a copy of an engine file, already renamed).

**The rename rule (the same in every task of this plan).** The word "park" (park, parks, parked, parking) is retired (`GLOSSARY.md`: **Hidden page**, _Avoid_ parked page; **Finding**, _Avoid_ parked finding; **Pause**, _Avoid_ park). It has two meanings in this repository, and each gets its own new word:
- In the show tool, a page that is not shown where it was made, because a window on another machine shows it: "parked" → "hidden", "to park" → "to hide", "parking" → "hiding".
- In the engine, the skills and Home, a review finding that is not fixed in the change and goes into a GitHub issue: "parked" → "not fixed" (the finding) or "put in an issue" (the act). The typed field `parked:` → `not fixed:`.
Do not change: `spark`, `sparkline`, and `terminal.park` (the name of Herdr's own API method, in code and in test fakes). The guard test `hooks/glossary.test.sh` fails on any other "park", so after your edits `git grep -n -i park -- <your files> | grep -v -i -E 'spark|terminal\.park'` must print nothing (check each remaining `spark` hit: `isParked` holds the letters "spark" and is NOT allowed). Do not edit `GLOSSARY.md`. The tasks of this plan are built in order; the guard with no path argument passes only after the last task. No behaviour changes. The old names stop working: add no fallback that reads an old name.

Steps (`git grep -n -i -E '(^|[^s.])park' -- skills multiplexers herdr/mods/forge` lists every line):
1. The report line, in `skills/build/SKILL.md`, `skills/plan/SKILL.md`, `multiplexers/herdr-app.md` and `multiplexers/herdr.md`: `| parked: <ids or none> |` → `| not fixed: <issue ids or none> |`.
2. The Deviations bullet, in `skills/build/SKILL.md` and `skills/review-branch/SKILL.md`: `— parked: <issue urls or none>` → `— not fixed: <issue urls or none>`.
3. Prose in `skills/build/SKILL.md`: "park it as a GitHub issue" → "create a GitHub issue for it"; any other form by the rule.
4. `herdr/mods/forge/contract.test.js` (three lines): the regular expression `— parked: .+$` → `— not fixed: .+$`, and the two pinned skill texts → the new texts of step 2.
5. `herdr/mods/forge/model.js`: `isParked` → `isAgentIssue`; `parkedFrom` → `issueFrom` (definitions and every use in the file; `git grep -n -i -E 'isparked|parkedfrom' -- herdr` must print nothing when this task is done: `main.js` has no test, so a missed use there fails only in the running app). In the regular expression inside `issueFrom`, delete the alternative `Parked|` (new issues say "From review of PR #n" or "Deferred from"; the three old open issues that say "Parked" keep their agent badge through their `[p2]` title and lose only the text of the "from" cell). In the regular expression that filters design lines (`/\b(issue|closes|fixes|resolves|from|parked|deferred)\b/i`), delete `parked|`. Comments: "files parked issues" → "files issues for findings not fixed"; "The \"parked from\" phrase the backlog shows" → "The \"from\" phrase the backlog shows".
6. `herdr/mods/forge/main.js`: the import and uses of `isParked` → `isAgentIssue` and `parkedFrom` → `issueFrom`; the local `parked` (in the backlog row) → `byAgent`; the chip label `"Parked by agents"` → `"Created by agents"`; the column header `"PARKED FROM"` → `"FROM"` (keep the cell widths); the comment "KIND, PARKED FROM and BY columns" → "KIND, FROM and BY columns".
7. `herdr/mods/forge/model.test.js`: the same names; test names by the rule. The inputs `"Parked: later"` and `"Unparked now"` tested the deleted alternative: replace the positive one with a body that the remaining expression matches (for example `"Deferred from design docs/decisions/x.md"`, expecting the matched text that the function returns) and the negative one with a body that must give `""` (`"Undeferred from design x"`: the word boundary must stop the match); delete an assertion that only tested the text "Parked"; read the function to set the expected values. Comments that say "parked issues" (one in `model.js`, one in `model.test.js`) → "issues for findings not fixed".

**Verify:** `bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js && node --check herdr/mods/forge/main.js`

## Not in this plan

- Steps 4 to 9 of the design.
- Rewriting the bodies of old GitHub issues that say "Parked".
- The marker `task-N-parked` of comments on pull requests that are open now: a run in flight at the merge writes a second comment under the new marker.
