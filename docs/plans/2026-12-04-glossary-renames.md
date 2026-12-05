# Glossary renames, step 1: shelve becomes pause, and the guard test

**Goal:** the word for setting a track aside is "pause" in every tracked file and file name, a test fails when the old word comes back, and `GLOSSARY.md` says what "board" is. No behaviour changes: the same issue, label, title and button, under new names.

**Design:** `docs/decisions/2026-12-04-glossary-renames.md`

**Branch:** `chore/glossary-renames`

**For the pull request body:** Home is linked from the main checkout, and the Claude Code plugin follows `production`. From the merge until the release, Home's Pause button asks for a skill that the installed plugin does not have yet. Release directly after the merge.

**Verify the whole feature:** `bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && bash hooks/session-start.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

This is step 1 of the nine steps in the design. Steps 2 to 9 are not in this plan.

Facts checked on 4 December 2026, which every task relies on:

- `git grep -n -I -i -E 'shel[fv]'` lists every place of the old word (shelve, shelved, shelf and their forms). `docs/plans/` and `docs/decisions/` are skipped by the guard, so this plan may name the old word.
- Outside `docs/decisions/`, `docs/learnings.md`, `docs/plans/` and `engine/docs/plans/`, the old word is in exactly these tracked files: `AGENTS.md` (1 line), `GLOSSARY.md` (1 line, an `_Avoid_` line, which stays), `README.md` (2), `herdr/mods/forge/contract.test.js` (1), `herdr/mods/forge/main.js` (24), `herdr/mods/forge/model.js` (14), `herdr/mods/forge/model.test.js` (20), `hooks/multiplexers.test.sh` (1), `multiplexers/orca.md` (1), `skills/build/SKILL.md` (2), `skills/start/SKILL.md` (7), `skills/shelve/SKILL.md` (9), and the folder name `skills/shelve/`. Nothing under `engine/`, `show/`, `pi/`, `scripts/`, `openmausbot/` or the plugin manifests has it.
- Skills are found by folder (`.codex-plugin/plugin.json` `"skills": "./skills/"`, `package.json` `"skills": ["skills"]`) and named by the `name:` line of their `SKILL.md`. No manifest lists a skill by name.
- No saved data has the old name: the repository has no issue with the label `shelved`, no issue whose title starts with `Shelved:`, and the label itself does not exist on GitHub (`gh issue list --label shelved --state all` printed `[]`), and no open issue of this account in any repository has the label or the title prefix (`gh search issues --author @me --label shelved --state open` and `gh search issues --author @me "Shelved in:title" --state open` both printed `[]`). So this step needs no script that rewrites saved files.
- The word "pause" is free: no tracked code uses it (only `GLOSSARY.md` and an icon list in `herdr/mods/forge/THIRD_PARTY_NOTICES.md`).
- No file under `engine/` changes, so the engine suite is skipped for this branch (`AGENTS.md`: an empty `git diff --name-only origin/main...HEAD -- engine` skips it). Say so in the review.

## Task 1
**The guard test, the glossary's "board", and the two top-level docs**

**Exists because:** without a test, the next agent that reads an old doc writes the old word again; and `GLOSSARY.md` now tells people to avoid "board", which is the correct name of the Hermes kanban board.

**Model:** sonnet

**Files:** create `hooks/glossary.test.sh`; edit `AGENTS.md`, `GLOSSARY.md`, `README.md`. Do not edit `.github/workflows/ci.yml` in this task: the whole repository does not pass the guard until Task 3, which adds it to CI.

**Interfaces:** gives Tasks 2 and 3 the command `bash hooks/glossary.test.sh [path ...]`. With no argument it checks the whole repository. With arguments it checks only those paths (git pathspecs, relative to the repository root). It exits 0 and prints `glossary.test.sh: OK`, or prints each offending line and exits 1. It follows the pattern of `hooks/multiplexers.test.sh` (`set -euo pipefail`, `cd` to the repository root, print the lines, then fail).

**Steps, test first:**

1. Create `hooks/glossary.test.sh` with exactly this content, then `chmod +x hooks/glossary.test.sh`:

```bash
#!/usr/bin/env bash
# Fails when a word that GLOSSARY.md retired is back: in a tracked or new file, or in a file's name.
# RETIRED holds one extended regular expression for each retired word, matched in any letter case. Each
# rename in docs/decisions/2026-12-04-glossary-renames.md adds its word here. The records of the past are
# skipped, and so are the _Avoid_ lines of GLOSSARY.md, which must name the retired words.
# Usage: bash hooks/glossary.test.sh [path ...]   (no path: the whole repository). Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
RETIRED=('shel[fv]')
SKIP=(':!docs/decisions' ':!docs/learnings.md' ':!docs/plans' ':!engine/docs/plans' ':!GLOSSARY.md' ':!hooks/glossary.test.sh')
[ $# -gt 0 ] || set -- .
bad=0
for re in "${RETIRED[@]}"; do
  if git grep -n -I -i -E --untracked -e "$re" -- "$@" "${SKIP[@]}"; then bad=1; fi
  if git ls-files --cached --others --exclude-standard -- "$@" "${SKIP[@]}" | grep -i -E -- "$re"; then bad=1; fi
  if grep -n -i -E -- "$re" GLOSSARY.md | grep -v ':_Avoid_: '; then bad=1; fi
done
if [ "$bad" != 0 ]; then
  echo "glossary.test.sh: a retired word is back (the lines above). GLOSSARY.md names the word to use." >&2
  exit 1
fi
echo "glossary.test.sh: OK"
```

   Run `bash hooks/glossary.test.sh GLOSSARY.md AGENTS.md README.md`. It must fail now and print one line of `AGENTS.md` and two lines of `README.md`. (The two `git` commands print nothing for `GLOSSARY.md` because `SKIP` excludes it; the third command checks it and passes, because its only match is an `_Avoid_` line.)

2. `GLOSSARY.md`: replace the line `_Avoid_: store, activity store, board, ledger` with `_Avoid_: store, activity store, ledger`. Directly after that line (it is the last line of the **Backend** entry, before the heading `### Review`) add a blank line and this entry, so that one blank line is above it and one below:

```md
**Board**:
The Hermes kanban board, on which the Hermes backend keeps its cards. The files backend has none.
_Avoid_: board for a backend in general
```

3. `AGENTS.md`, two edits.
   - In the bullet that starts `- `GLOSSARY.md` holds the project's words`: delete the text `` `shelve`,`` from the list in brackets (the list then starts ``(`level`, `hand-off`,``). Directly before the sentence that starts `Older docs and code still use`, add this sentence and one space:

```md
`bash hooks/glossary.test.sh` fails when a retired word is back in a file or a file name; its `RETIRED` list grows by one word with each rename (`docs/decisions/2026-12-04-glossary-renames.md`), and `bash hooks/glossary.test.sh <path>` checks only that path.
```

   - In the bullet that starts `- Test:`: directly after the text ```bash hooks/multiplexers.test.sh`;`` add a space and the text ```bash hooks/glossary.test.sh`;``.

4. `README.md`, two lines.
   - In the line that starts `Also `/forge:start``: replace ```/forge:shelve` (park a track as an issue)`` with ```/forge:pause` (pause a track as an issue)``.
   - In the line that starts `In the Herdr desktop app`: replace `(design / plan / PR / issues, Shelve)` with `(design / plan / PR / issues, Pause)`, and replace `Start work and Shelve run forge's start and shelve skills` with `Start work and Pause run forge's start and pause skills`. Change nothing else on these lines.

5. Run the Verify command. It must pass.

**Verify:** `bash hooks/glossary.test.sh GLOSSARY.md AGENTS.md README.md`

## Task 2
**The skill is `/forge:pause`, and every skill and multiplexer file says pause**

**Exists because:** the skill's name, the label and the title prefix it writes are what a person types and sees; if they keep the old word, the glossary and the product disagree, and `/forge:start` must look for the same label and prefix that the skill writes.

**Model:** sonnet

**Files:** rename the folder `skills/shelve/` to `skills/pause/` (it holds one file, `SKILL.md`); edit `skills/pause/SKILL.md`, `skills/start/SKILL.md`, `skills/build/SKILL.md`, `multiplexers/orca.md`, `hooks/multiplexers.test.sh`, `herdr/mods/forge/contract.test.js`.

**Interfaces:** takes `bash hooks/glossary.test.sh [path ...]` from Task 1 (the file exists already; if it is missing, stop and report). Gives Task 3 these exact strings, which Home must use too: the skill name `pause`; the GitHub label `paused`; the issue title prefix `Paused:` (capital P, then a colon). The issue body keeps its line `Branch: `<branch>` (pushed).` unchanged: Home and `/forge:start` read the branch from that line.

**Rename rule** (keep the case of the first letter; change nothing else on a line): `shelve` → `pause`; `shelved` → `paused`; `Shelve` → `Pause`; `Shelved` → `Paused`; "a shelf issue" → "a paused issue"; "the shelf's" → "the paused issue's"; "a resumed shelf" → "a resumed paused track"; `shelfBranch` → `pausedBranch`; `fromShelf` → `fromPaused`. `git grep -n -I -i -E 'shel[fv]' -- <the task's files>` lists every place, and must print nothing when the task is done.

**Steps, test first:**

1. Run `bash hooks/glossary.test.sh skills multiplexers hooks`. It must fail and list the lines to change.
2. `git mv skills/shelve skills/pause`.
3. `skills/pause/SKILL.md`: apply the rename rule to every line that the `git grep` lists (9 lines). The exact results that matter:
   - the description's first word `Park` becomes `Pause`;
   - the front matter line is `name: pause`;
   - the description starts `Pause the current track — write where it stopped to a new `Paused: <slug>` issue (labelled `paused`,` and says `the Herdr work panel's Pause button runs it`;
   - the heading is `# Pause`; `nothing to shelve` becomes `nothing to pause`;
   - the commit message is `"wip: paused"`;
   - the label command keeps `--force`, as it has now: `gh label create paused --force --color 7057ff --description 'A branch holds this work' >/dev/null 2>&1`;
   - the create command has `--title 'Paused: <track slug>' --label paused`;
   - `Always open the shelf issue` becomes `Always open the paused issue`; `the backlog's shelved strip` becomes `the backlog's paused strip`;
   - the comment on the linked issue is `"Paused; resume with /forge:start #$n."`;
   - the first body line starts `Paused from track `<slug>` at <Stage>`;
   - the pull request comment is `"Paused; see #<issue>."`;
   - the last sentence, `the branch is the shelf.`, becomes `the branch holds the paused work.`
4. `skills/start/SKILL.md`: apply the rename rule to its 7 lines. The noun has seven places, and each one is listed here: `resumes a paused branch` (description); `a **shelf** issue's body (the `shelved` label or a `Shelved:` title)` becomes `a **paused** issue's body (the `paused` label or a `Paused:` title)`; `did not come from a shelf issue` becomes `did not come from a paused issue`; `If it came from a shelf:` becomes `If it came from a paused issue:`; `If the shelf's Stage is Review` becomes `If the paused issue's Stage is Review`; `on the shelf's PR: line` becomes `on the paused issue's PR: line`; `The issue is a paused track (title starts `Paused:` or it carries the `paused` label)`; `(the work continues on the branch; the issue was only the shelf)` becomes `(the work continues on the branch; the issue only held the pause)`; `The shelf's `Done:` line` becomes `The paused issue's `Done:` line`. Every other match in this file is `shelved`, which becomes `paused`, or `Shelved:`, which becomes `Paused:`. Then read each changed sentence once: it must still be correct English.
5. `skills/build/SKILL.md`, two lines: `# a resumed paused track's brief carries done: T1 T2` and `(a resumed paused track)`.
6. `multiplexers/orca.md`, one line: `(a paused track, or a taken name)`. Change no command in this file.
7. `hooks/multiplexers.test.sh`: the `SKILLS=` line becomes `SKILLS=(plan start pause review-branch)`.
8. `herdr/mods/forge/contract.test.js`, in the test `words: no skill uses a word the design bans`: in the list of skill names (line 208), `"shelve"` becomes `"pause"`. Change nothing else in this file.
9. Run the Verify command. It must pass.

**Verify:** `bash hooks/glossary.test.sh skills multiplexers hooks && bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/contract.test.js`

## Task 3
**Home says pause: its names, its labels and its tests**

**Exists because:** Home finds paused work by the GitHub label and the title prefix, and starts the skill by name; after Task 2 the old strings find nothing and start a skill that does not exist.

**Model:** sonnet

**Files:** edit `herdr/mods/forge/model.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`, `.github/workflows/ci.yml`. Do not edit `herdr/mods/forge/ui.js` or `contract.test.js`.

**Interfaces:** takes from Task 2 the skill name `pause`, the label `paused` and the title prefix `Paused:`. Takes `bash hooks/glossary.test.sh [path ...]` from Task 1 (the file exists already; if it is missing, stop and report). Gives nothing to a later task. Line numbers below are those of `main` on 4 December 2026 and are only a help to find the place.

**Rename rule** (keep the case of the first letter; change nothing else on a line): `shelve` → `pause`; `shelved` → `paused`; `Shelve` → `Pause`; `Shelved` → `Paused`; "a shelf issue" → "a paused issue"; "the shelf's" → "the paused issue's"; "a resumed shelf" → "a resumed paused track"; `shelfBranch` → `pausedBranch`; `fromShelf` → `fromPaused`. `git grep -n -I -i -E 'shel[fv]' -- <the task's files>` lists every place, and must print nothing when the task is done.

**Steps, test first:**

1. `herdr/mods/forge/model.test.js` first (the tests then fail until steps 2 and 3 are done). Apply the rename rule, with these exact names:
   - the imported function is `pausedBranch` (every call too);
   - fixture titles are `"Paused: ring"` and `"Paused: x"`; fixture labels are `{ name: "paused" }` (one has `color: "x"` as well; keep it); the fixture body starts `Paused from track`;
   - the key and field `shelved` become `paused` (`paused: [issue(6)]`, `i.paused`, `paused: true`);
   - the expected meta text is `"forge · paused · 2d"`;
   - `branchFor(null, "  Pause a track  ")` is expected to give `"feat/pause-a-track"`;
   - `taskFor("pi", "pause")` is expected to give `"/skill:pause"`, and `taskFor("cursor", "pause")` to give `"Use the forge pause skill."`;
   - test names: `a CLOSED PR (paused) does not count`; `branchFor: a paused issue resumes its recorded branch; a bug gets fix/, else feat/`; `branchFor: a Branch: line counts only on a paused issue`.
   Run `node --test herdr/mods/forge/model.test.js`: it must fail (no export named `pausedBranch`).
2. `herdr/mods/forge/model.js`:
   - the exported function becomes `pausedBranch(issue)`, and its one caller in `branchFor` calls it;
   - inside it, the local constant `shelf` becomes `paused`, the label test is `l.name === "paused"` and the title test is `/^Paused:/`;
   - `homeGroups` takes the parameter `paused = []`; its loop becomes `for (const [i, isPaused] of [...paused.map((i) => [i, true]), ...assigned.map((i) => [i, false])])`; the pushed item has `paused: isPaused`; the sort is `(b.paused - a.paused) || b.at - a.at` with the comment `// paused first, then newest`;
   - the Home row's meta is `meta(it.paused ? "paused" : null, age(it.at, now))`;
   - comments: apply the rename rule (`no pause`, `a paused track's closed draft PR`, `a paused issue (label or `Paused:` title)`, `/forge:pause`, `assigned/paused`).
3. `herdr/mods/forge/main.js`:
   - the import (line 8) and its one use (in `launch`, line 991) become `pausedBranch`;
   - `this.found` has the key `paused` in place of `shelved`, in all three places (the first value, the destructuring `const [[assigned, paused, merged]]`, and the assignment `paused: paused ?? this.found.paused`), and `this.homeErr` tests `[assigned, paused, merged]`;
   - the search is `search("s:paused", ["issues", "--author", "@me", "--label", "paused", "--state", "open", "--limit", "100", "--json", issueFields])`;
   - the method `shelve(t, agent = null)` (line 533) is `pause(t, agent = null) { this.openAgent(t.path, { skill: "pause" }, { agent, track: t }); }`;
   - the button (line 895; now `this.button(t, "shelve", "Shelve → issue", () => this.shelve(tr))` with the menu id `"m-shelve"`) is `this.button(t, "pause", "Pause → issue", () => this.pause(tr))`, its agent menu id is `"m-pause"`, and the menu calls `this.pause(tr, a)`;
   - the Start row label reads `it.paused ? "Resume" : "Start"`;
   - the three label tests (`l.name === "shelved"` once, `labels(i).includes("shelved")` twice) compare with `"paused"`; the local constant `shelved` in the backlog view becomes `paused` (its declaration, `.when(paused.length, …)` and `paused.map(…)`);
   - the texts a person reads: `PAUSED WORK — a branch is waiting`; `This track's worktree is gone (paused or removed).`; the placeholder `e.g. Pause a track with a reason`; `This issue was paused with work on its branch. Choose Full access to resume it.`; ` (resumes the paused branch)`;
   - the local constant `fromShelf` in `launch` becomes `fromPaused` (5 uses);
   - comments: apply the rename rule (`not a paused issue`, `no pause`, `a branch that isn't this paused issue's`, `a paused issue from another machine`, `a stale local paused branch`).
   Keep the element id `sh-${i.number}` as it is. Add no code for the saved copy of `this.found` (`saveHome` and `seedHome`): a copy saved before this change has no `paused` key, `homeGroups` then takes its default `[]`, and the first refresh fills it.
4. `.github/workflows/ci.yml`: directly after the line `      - run: bash hooks/multiplexers.test.sh`, add the line `      - run: bash hooks/glossary.test.sh` (same indent).
5. Run the Verify command. It checks the whole repository now, and it must pass. If it prints a line in a file that this task does not name, stop and report it.

**Verify:** `bash hooks/glossary.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

## Not in this plan

- Steps 2 to 9 of the design. Each gets its own plan after the step before it is merged.
- The retired-words tests in `herdr/mods/forge/model.test.js` and `contract.test.js` (ad hoc, supervised, walled, grade) stay as they are.
- The word "park" for a track in old text (other than the two `README.md` and `SKILL.md` places named above), and "parked" for a show page: step 3.
