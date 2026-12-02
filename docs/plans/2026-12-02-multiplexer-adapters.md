# Multiplexer adapters, pull request 1: the skills read one file per multiplexer

**Goal:** every command that belongs to one agent multiplexer (the Herdr desktop app, the herdr TUI, Orca) lives in one file per multiplexer under `multiplexers/`; the skills keep their rules once and point there; Orca gets its file, so a session in Orca can dispatch a build, get its report and close it.

**Design:** `docs/decisions/2026-12-02-multiplexer-adapters.md`

**Branch:** `feat/multiplexer-adapters`

**Verify the whole feature:** `bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && bash hooks/session-start.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

**Scope:** only pull request 1 of the design. Nothing under `engine/` changes. `skills/coordinate/` is a copy of `engine/skills/coordinate/` (held equal by `hooks/standards.test.sh`) and is not touched.

**Followed:** the parent-relative read in `skills/setup/SKILL.md` ("read `hooks/routing.md` in this plugin — `../../hooks/routing.md` relative to the directory this SKILL.md is in"); the bash test shape of `hooks/standards.test.sh`; the skill-text assertions of `herdr/mods/forge/contract.test.js` (its "Handing off" section must stay byte-identical in `brainstorm`, `plan`, `debug`, `start`: no task edits inside a `## Handing off` section). Learnings that must survive the move (`docs/learnings.md`): gate desktop steps on `herdr-app status`, not `command -v`; Codex needs `--dangerously-bypass-approvals-and-sandbox` and, under hc, `--no-daemon`; a fallback that ends in `cd "$WT"` loses the cd in Codex.

## Rules every task follows

Each task tells its implementer to read this section first.

- **R1. Text moves, behaviour does not.** A command, flag, exit code, retry count, "verified live" note or warning that is in a skill today is in exactly one place afterwards, with the same words where possible. Nothing is dropped, reworded for style, or "improved". Do not change any command's flags.
- **R2. What moves to `multiplexers/<name>.md`:** any sentence whose content is a `hc`, `herdr`, `herdr-app` or `orca` command, or an env test on `HC_TERMINAL_ID`, `HERDR_ENV`, `HERDR_PANE_ID`, `ORCA_TERMINAL_HANDLE`, together with the notes that explain that command (kind-to-argv tables included).
- **R3. What stays in the skill, once, with no multiplexer named:** the questions and their wording, the levels (ask, auto, yolo), the dispatch contract's rules (fire-and-report, never poll, report line format, "one exception to once", the dispatch-log line, the four things when a report arrives), the cleanup gates (merged or abandoned; never on blocked or failed; checkout clean and nothing unpushed; only what you opened; never `--force`, never `-D`), the plan and design file moves, the plain branch (`EnterWorktree` or the git fallback), and the table of how each agent kind calls a skill (`/forge:build` claude, `$forge:build` codex, `/skill:build` pi and omp).
- **R4. The pointer sentence.** Where a skill used to branch on the multiplexer, it carries this sentence once, exactly (the test compares it byte for byte):

      **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file.

  After it the skill says which heading of that file to do (for example: "Do that file's **Open work**, giving it …") and what to do when Detect says none (the plain branch that is there today).
- **R5. Headings of an adapter file**, each exactly once, in this order, as `## ` headings: `## Detect`, `## Open work`, `## Return address`, `## Close`, `## One check`. One optional heading after them: `## Reviewers`. Under `## Open work` exactly two `### ` headings: `### Checkout` and `### Agent`. Under `## Close` exactly two: `### A space you opened` and `### The space you are in`.
- **R6.** A skill says "the Herdr desktop app" or "herdr" only in prose a person needs (for example its description line); it never carries their commands. The forbidden pattern the test greps for in a skill is: a backtick followed by `hc `, `herdr `, `herdr-app ` or `orca `, or any of the four env names in R2.

## Task 1
**The index, the two Herdr files and the test**

**Exists because:** without the files there is nothing for a skill to point at, and without the test the copies drift back into the skills.

**Model:** sonnet

**Read first:** the section `## Rules every task follows` of `docs/plans/2026-12-02-multiplexer-adapters.md` (R1 to R6). This task names them.

**Files:** create `hooks/multiplexers.test.sh`, `multiplexers/README.md`, `multiplexers/herdr-app.md`, `multiplexers/herdr.md`. Read (do not edit in this task) `skills/plan/SKILL.md`, `skills/start/SKILL.md`, `skills/build/SKILL.md`, `skills/review-branch/SKILL.md`, `skills/shelve/SKILL.md`. **Gives:** the file names and headings later tasks point at; the `ADAPTERS`, `SKILLS` (pointer sentence and no commands) and `CLEAN` (no commands) lists in the test that later tasks extend.

**Steps, test first:**

1. Write `hooks/multiplexers.test.sh` (mode 755) with exactly this content:

   ```bash
   #!/usr/bin/env bash
   # Each multiplexer's commands live in one file under multiplexers/ with the same headings, and the skills
   # listed in SKILLS carry the pointer sentence; they and the skills in CLEAN carry none of those commands. Run from anywhere.
   set -euo pipefail
   cd "$(dirname "$0")/.."
   ADAPTERS=(herdr-app herdr)
   SKILLS=()
   CLEAN=()
   HEADINGS=("## Detect" "## Open work" "## Return address" "## Close" "## One check")
   SUBS=("### Checkout" "### Agent" "### A space you opened" "### The space you are in")
   POINTER='**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer'"'"'s file.'
   FORBIDDEN='`(hc|herdr|herdr-app|orca) |^ +(hc|herdr|herdr-app|orca) |HC_TERMINAL_ID|HERDR_ENV|HERDR_PANE_ID|ORCA_TERMINAL_HANDLE'
   fail() { echo "multiplexers.test.sh: $*" >&2; exit 1; }
   [ -f multiplexers/README.md ] || fail "missing multiplexers/README.md"
   last=0
   for name in "${ADAPTERS[@]}"; do
     f="multiplexers/$name.md"
     [ -f "$f" ] || fail "missing $f"
     prev=0
     for h in "${HEADINGS[@]}" "${SUBS[@]}"; do
       n=$(grep -cxF -- "$h" "$f" || true)
       [ "$n" = 1 ] || fail "$f: heading '$h' appears $n times, want 1"
     done
     for h in "${HEADINGS[@]}"; do
       at=$(grep -nxF -- "$h" "$f" | cut -d: -f1)
       [ "$at" -gt "$prev" ] || fail "$f: heading '$h' is out of order"
       prev=$at
     done
     at=$(grep -nF -- "\`multiplexers/$name.md\`" multiplexers/README.md | head -1 | cut -d: -f1)
     [ -n "$at" ] || fail "multiplexers/README.md does not name \`multiplexers/$name.md\`"
     [ "$at" -gt "$last" ] || fail "multiplexers/README.md lists $name out of order"
     last=$at
   done
   for f in multiplexers/*.md; do
     name=$(basename "$f" .md)
     [ "$name" = README ] && continue
     case " ${ADAPTERS[*]} " in *" $name "*) ;; *) fail "$f is not in ADAPTERS" ;; esac
   done
   for name in "${SKILLS[@]+"${SKILLS[@]}"}"; do
     f="skills/$name/SKILL.md"
     grep -qF -- "$POINTER" "$f" || fail "$f lacks the pointer sentence"
   done
   for name in "${SKILLS[@]+"${SKILLS[@]}"}" "${CLEAN[@]+"${CLEAN[@]}"}"; do
     f="skills/$name/SKILL.md"
     if grep -nE -- "$FORBIDDEN" "$f"; then fail "$f names a multiplexer command or variable (above): move it to multiplexers/"; fi
   done
   echo "multiplexers.test.sh: OK"
   ```

   Run `bash hooks/multiplexers.test.sh`: it must fail with "missing multiplexers/README.md".

2. Write `multiplexers/README.md`: a title line, one paragraph saying what an adapter file is and naming the headings of R5 and what each is for (Detect: the test for "this session is in this multiplexer". Open work: Checkout makes a checkout of a new branch, Agent starts an agent of a given kind in it with a first prompt. Return address: what a dispatcher puts in a child's brief so the child can send its one report line. Close: the commands that close a space, after the skill's gates passed. One check: the single look at a child whose report never came. Reviewers, optional: how review-branch runs reviewers a person can watch; a file without it means reviewers run as the harness's own subagents). Name no adapter file by its path anywhere above the Detect list: the test takes the first line that holds each path and checks their order. Then a section `## Detect` with a numbered list, first match wins, in this order and with these tests:
   1. `[ -n "$HC_TERMINAL_ID" ]` → the Herdr desktop app, `multiplexers/herdr-app.md`. This wins even when `HERDR_ENV` is also set. When `herdr-app status >/dev/null 2>&1` fails (a connected machine with no Herdr window) the multiplexer is still the Herdr desktop app, but it has **no window**: a skill then opens and closes nothing and works in this session.
   2. `[ "$HERDR_ENV" = 1 ]` → herdr, `multiplexers/herdr.md`.
   3. Otherwise: none. The skill's plain branch applies.

   Then one line: "To add a multiplexer: add its file with the same headings, add its line to Detect above, and add its name to `ADAPTERS` in `hooks/multiplexers.test.sh`."

3. Write `multiplexers/herdr-app.md` and `multiplexers/herdr.md`. Each starts with a title and the headings of R5, and `## Reviewers`. Fill them by **copying** (the skills are edited in tasks 2 and 3, not here) every passage R2 describes from the five skills, under the heading it belongs to. Under one heading, passages stand in the order of the table's rows, top to bottom. Each file uses the kind names its own lookup prints (`claude-code`, `codex`, `pi`, `omp` in herdr-app.md; `claude`, `codex`, `pi`, `omp` in herdr.md), and herdr-app.md says once, under `### Agent`: "`claude-code` is the kind the skills call claude." The first line under `### Checkout` is "The caller gives the path; `ROOT` is the main checkout, set by the skill." in herdr-app.md and "herdr picks the path." in herdr.md. Where each passage goes:

   | Source (find by these words) | herdr-app.md | herdr.md |
   |---|---|---|
   | `skills/plan/SKILL.md`, bullet "**Dispatch, in the Herdr desktop app**": the kind lookup (`hc ls --json | jq …`), the argv per kind with its notes, "any other kind → do not dispatch" | `### Agent` | |
   | same bullet: `git -C "$ROOT" fetch origin main`, `git … worktree add …`, "If the path or branch already exists, stop and ask" | `### Checkout` (the path is given by the skill: write `<path>` where the bullet has `$ROOT/.claude/worktrees/<slug>`) | |
   | same bullet: writing the brief to `.forge-brief.md` in the checkout, then `herdr-app do space.new --name … --folder … --argv … --task "Read .forge-brief.md in this folder, delete it, then follow it."`, "It prints {space, tab, terminal}; keep space and terminal" | `### Agent` | |
   | `skills/plan/SKILL.md`, bullet "**Dispatch:**" (herdr): `herdr worktree create …` and the three result paths (pane id, workspace id, checkout path) | | `### Checkout` |
   | same bullet: reading the kind (`herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`; for Pi also retain `PI_PROVIDER` + `PI_MODEL`) | | `### Agent`, first |
   | same bullet: the ctrl+d check, `herdr agent start build-<slug> --kind … --pane …`, the tail per kind, "verified live against herdr 0.9.1", `herdr agent prompt <pane-id> "<brief>"` | | `### Agent` |
   | `skills/start/SKILL.md`, bullet "**Hand off, Herdr desktop app**": the `TASK=$(cat <<'EOF' …` heredoc form, `herdr-app do space.new --folder "$P" --argv '<argv>' --task "$TASK"`, the argv per kind with no model flag | `### Agent`, as a second paragraph headed "A short first prompt (no brief file), no model:" | |
   | `skills/start/SKILL.md`, bullet "**Hand off, herdr**": `herdr worktree create --cwd "$ROOT" --branch <branch> --no-focus` and its pane id; the last sentence ("If `herdr worktree create` refuses because the branch already exists, fall back to the git commands above and continue in-session"), written as "…: do not dispatch; the skill makes the checkout with its own **Create** step and continues in this session" | | `### Checkout`, as a second paragraph headed "From /forge:start:" |
   | same bullet: `herdr agent start build-<slug> --kind <kind> --pane <pane-id>` with its tails ("claude gets no model tail; pi gets …; codex gets `-- --dangerously-bypass-approvals-and-sandbox` …", these words unchanged), `herdr agent prompt <pane-id>` | | `### Agent`, as a second paragraph headed "From /forge:start (no model):" |
   | (no source) one line: "From /forge:start: its own **Create** step already made the checkout at its own path; skip this heading." | `### Checkout`, as a second paragraph | |
   | `skills/plan/SKILL.md`, "## Dispatch contract": the indented block with `herdr agent prompt <dispatcher-pane-id> …`, "substituting your own `$HERDR_PANE_ID`", and the paragraph "Name `herdr agent prompt` specifically…" | | `## Return address` |
   | same section: "**In the Herdr desktop app** the return address is your `$HC_TERMINAL_ID`", its indented block with `hc send` and the retry rule (`hc wait … --timeout 100`, 3 times, exits 3 and 11), "you never `hc wait` on the child or `hc read` its screen" | `## Return address` | |
   | same section, "**Cleanup rule**": from "`herdr worktree remove --workspace <workspace-id>` → `herdr workspace close <workspace-id>`" to "never reach for a group flag" (the order, why remove comes first, the 0.9.1 `--group` warning) | | `### A space you opened` |
   | same section, "**Cleanup in the Herdr desktop app**": the sentence "Recompute `ROOT` first (same command as at dispatch)" written out with the command (`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`), then steps (3) and (4) with their notes ("it ends every terminal in that space, so if the human opened others there, ask first"; "Close before remove so no agent is still running in the checkout") and the exact check command of step (2) | `### A space you opened` | |
   | same section, "**If a report never arrives**": "a Monitor on the pane's agent status" | | `## One check` |
   | same section: "In the desktop app, that one check is `hc get <terminal>` plus `hc read --lines 40 <terminal>`, once" and the whole resume-in-shell paragraph with the four `hc send <terminal> "…"` commands | `## One check` | |
   | `skills/plan/SKILL.md`, "## Dispatch contract", the one-line paragraph that is exactly "In the desktop app, log the space id and terminal from `space.new` in place of the workspace and pane ids." | `### Agent`, last line: "For the dispatch log: the space id and the terminal." | `### Agent`, last line: "For the dispatch log: the workspace id and the pane id." |
   | `skills/shelve/SKILL.md` step 6: the Herdr desktop app sentences (`cd "$ROOT"`, `git -C "$ROOT" worktree remove "$WT"`, the no-window skip, the `herdr-app do space.close --id "$(herdr-app ls | jq …)" --confirmed true` command as the last command, "Verified 2026-11-02…") | `### The space you are in` | |
   | same step: "In herdr (`HERDR_ENV=1`): …" | | `### The space you are in` |
   | `skills/review-branch/SKILL.md`: the whole paragraph that starts "In the Herdr desktop app (`$HC_TERMINAL_ID` set — this wins over `HERDR_ENV`), run reviewers as hc terminals" | `## Reviewers` | |
   | same file: the whole paragraph that starts "In herdr (`HERDR_ENV=1`), run reviewers as panes" | | `## Reviewers` |
   | same file: the sentence about a dispatched child's final report that names `hc send` | nothing new: it is the Return address already | |

   `## Detect` in each file repeats, word for word, that multiplexer's item from the README's Detect list (for herdr-app that includes the no-window sentence), without the item number.
   The build skill's two report blocks (`skills/build/SKILL.md`, "**Last action: report to your dispatcher.**") repeat the Return address: copy nothing from them.

4. Run `bash hooks/multiplexers.test.sh`: it prints `multiplexers.test.sh: OK`.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 2
**plan and build point at the adapter files**

**Exists because:** `skills/plan/SKILL.md` holds the largest copy of the multiplexer commands; until it points at the files, an Orca file changes nothing for a dispatch.

**Model:** sonnet

**Read first:** the section `## Rules every task follows` of `docs/plans/2026-12-02-multiplexer-adapters.md` (R1 to R6). This task names them.

**Files:** `skills/plan/SKILL.md`, `skills/build/SKILL.md`, `hooks/multiplexers.test.sh`, `herdr/mods/forge/contract.test.js`. **Takes:** `multiplexers/README.md`, `multiplexers/herdr-app.md`, `multiplexers/herdr.md` and their headings (R5), which already hold every command this task removes. **Gives:** nothing to later tasks.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh` change `SKILLS=()` to `SKILLS=(plan)` and `CLEAN=()` to `CLEAN=(build)`. Run it: it must fail on `skills/plan/SKILL.md`. Then, in `herdr/mods/forge/contract.test.js`, retarget the assertions that read text this task moves (they must pass now, before you edit a skill, because Task 1 already copied the text):
   - After the `standard` helper near the top add this line:

     ```js
     const adapter = (name) => readFileSync(new URL(`../../../multiplexers/${name}.md`, import.meta.url), "utf8");
     ```
   - In the test "agents: pickAgent, the kind keys in model.js and the plan skill agree with agents.json": the line `for (const kind of ["claude", "pi", "codex"]) assert.ok(plan.includes(shown(table.kinds[kind].argv)), kind);` becomes `for (const kind of ["claude", "pi", "codex"]) assert.ok(adapter("herdr-app").includes(shown(table.kinds[kind].argv)), kind);`. The line `assert.ok(skill("start").includes(shown(table.kinds.codex.argv)), "start skill");` becomes `assert.ok(adapter("herdr-app").includes(shown(table.kinds.codex.argv)), "start, in herdr-app.md");`. The line that starts `for (const name of ["start", "plan"]) assert.ok(skill(name).includes("codex gets` becomes:

     ```js
     for (const words of ["codex gets `-- --dangerously-bypass-approvals-and-sandbox`", "**codex** → `-- --dangerously-bypass-approvals-and-sandbox`"]) assert.ok(adapter("herdr").includes(words), words);
     ```

     If `plan` is then unused in that test, remove it from the `const` line.
   - In the test "decide-together: …": the line with `.length, 3); // both Dispatch briefs, ask too` becomes the same line with `.length, 2); // the one Dispatch brief, ask too`. This one fails until step 3 is done.
2. Before deleting any passage from a skill, find its text in `multiplexers/herdr-app.md` or `multiplexers/herdr.md`. If a command, flag or note is missing there, add it under the right heading first (R1).
3. Edit `skills/plan/SKILL.md`, outside its `## Handing off` section only:
   - The description line and the "**First, go to Handing off below**" paragraph: keep the question rules; replace "In herdr or the desktop app" with "In a multiplexer (Detect below names one, and it has a window)", and "`$HC_TERMINAL_ID` set but `herdr-app status` fails" with "the multiplexer has no window".
   - "Then hand off to the build": put the pointer sentence (R4) first. The first bullet becomes "**In a multiplexer with a window:**" and keeps, unchanged, the level rule and the one-prompt-two-questions rule (dispatch / inline / defer; builder model with its default). "No window" takes **Inline**, as today.
   - Replace the two bullets "**Dispatch, in the Herdr desktop app**" and "**Dispatch:**" with one bullet "**Dispatch:**" that says, in this order: your kind is the agent you are (the file's `### Agent` starts with how to read it, when the multiplexer can tell you); the model is the builder-model answer; set `ROOT` (keep the command); do the file's `### Checkout` for branch `<type>/<slug>` (where the file takes a path, give `$ROOT/.claude/worktrees/<slug>`), which gives `WT`; move the two files in (keep the `mkdir -p` + `mv` commands and "If the plan `mv` fails, stop and report"); write the brief (keep its list of contents: checkout path, branch, plan file path inside the checkout, the whole-feature verify command, "run <build> on `docs/plans/<plan-file>` through completion", the line `decide: <level>` with its reason, and the file's `## Return address` block with your own address filled in); do the file's `### Agent` with that kind, model and brief; write the dispatch-log line; step back. Right after the brief's list of contents put this sentence (it is R3's table; the old bullet's wording of it goes): "In the brief, `<build>` is how the builder's agent calls the skill: `/forge:build` for claude, `$forge:build` for codex, `/skill:build` for pi and omp." The sentence "the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given)" must appear exactly once in the file, with these exact words.
   - "**Inline**", "**Defer**" and "**Outside herdr**" bullets: keep; rename the last to "**No multiplexer:**".
   - "## Dispatch contract": keep every rule (R3). Replace the two indented report blocks and their lead-in sentences with: "**Put a return address and the exact report line in the brief.** Append the block under `## Return address` in your multiplexer's file, with your own address filled in." Keep the report line format once, as an indented block with no command in front of it: `<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | parked: <ids or none> | needs human: <one line or none>`. Replace "no `herdr agent wait`, no reading its pane" with "no waiting on the child, no reading its screen". Dispatch-log line: "slug, what the file's `### Agent` names for the dispatch log, worktree path, sent-at, expected report".
   - "**Cleanup rule**": keep the gates and their order and the last two sentences ("If anything is ambiguous, leave the space open and say so. An orphaned pane is cheap; a closed pane holding unpushed work is not."). Replace the herdr commands, and the whole "**Cleanup in the Herdr desktop app**" paragraph, with: "Then, and only then, do `### A space you opened` under `## Close` in your multiplexer's file, with the ids from your dispatch-log line." The gate list must still say, with the command: checkout clean (`git -C <checkout> status --porcelain` empty) and nothing unpushed (`git -C <checkout> log origin/<type>/<slug>..HEAD` exits 0 with empty output; an error is a fail).
   - "**If a report never arrives**": keep the rule ("exactly one non-blocking check per dispatch", "Still no polling"). Replace the specifics with: "The check is `## One check` in your multiplexer's file, once; then tell the human what you saw."
4. Edit `skills/build/SKILL.md`:
   - "Do NOT `herdr worktree create` here" and "never `herdr-app do space.new` from build": replace with "never open a multiplexer space or worktree from build". The paragraph "In the Herdr desktop app (`$HC_TERMINAL_ID` set) the same holds: work in place when dispatched; on `main`, `EnterWorktree` — never `herdr-app do space.new` from build." becomes "The same holds in every multiplexer: work in place when dispatched; on `main`, `EnterWorktree` — never open a multiplexer space from build."
   - "never a herdr pane" for implementers: "never a multiplexer pane".
   - "**Last action: report to your dispatcher.**": keep the rule and the exit paths. Replace both command blocks and the retry paragraph with: "The brief holds a report block with the exact command and what to do when it fails. Run it as written, with this line: `<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | parked: <ids or none> | needs human: <one line or none>`." `build` has no branch on the multiplexer: it gets no pointer sentence (it is in `CLEAN`, not `SKILLS`). After this step `grep -nE 'herdr|hc |HC_TERMINAL_ID' skills/build/SKILL.md` prints nothing.
5. Run `bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/contract.test.js`.
6. Proof that nothing was lost: for each of `skills/plan/SKILL.md` and `skills/build/SKILL.md`, run `git diff -U0 -- <file> | grep '^-' | grep -oE '(hc|herdr|herdr-app) [a-z][a-z.-]+( [a-z][a-z.-]+)?' | sort -u` and check each printed command (for example `herdr worktree remove`, `hc send`, `herdr-app do space.close`) appears in `multiplexers/herdr-app.md` or `multiplexers/herdr.md` (`grep -cF -- '<command>' multiplexers/*.md` is not 0). Words the pattern catches that are prose, not commands (for example "herdr or the"), need no match. Put the list and the result in your report.

**Verify:** `bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/contract.test.js`

## Task 3
**start, shelve and review-branch point at the adapter files**

**Exists because:** these three hold the remaining copies; with them left inline the test cannot forbid multiplexer commands in skills, and Orca would need a fourth copy in each.

**Model:** sonnet

**Read first:** the section `## Rules every task follows` of `docs/plans/2026-12-02-multiplexer-adapters.md` (R1 to R6). This task names them.

**Files:** `skills/start/SKILL.md`, `skills/shelve/SKILL.md`, `skills/review-branch/SKILL.md`, `hooks/multiplexers.test.sh`, `herdr/mods/forge/contract.test.js`. **Takes:** the adapter files and headings (R5), which already hold every command this task removes.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh` set `SKILLS=(plan start shelve review-branch)` (leave `CLEAN=(build)`). Run it: it must fail on `skills/start/SKILL.md`. In `herdr/mods/forge/contract.test.js`, test "herdr review: the brief reaches the pane as a file, never as a shell argument": keep the `!text.includes('"<brief>"')` line on the skill; the last line becomes `assert.ok(adapter("herdr").includes('herdr agent prompt <pane-id> "Read <TREE>/.review-<n>.md, delete it, then follow it."'));` (`adapter` is a helper defined near the top of that file: it reads `multiplexers/<name>.md`).
2. Before deleting any passage from a skill, find its text in `multiplexers/herdr-app.md` or `multiplexers/herdr.md`. If a command, flag or note is missing there, add it under the right heading first (R1).
3. `skills/start/SKILL.md`, outside `## Handing off`: keep the **Branch**, **Path** and **Create** bullets as they are (`herdr/mods/forge/model.test.js` matches these words in them: "outside `a-z0-9` → `-`", "cut to 40 characters", "`fix/<slug>` when the issue carries the `bug` label, else `feat/<slug>`", "use `issue-<n>` for an issue, else `work`"; and `contract.test.js` matches "`BRIEF=<that path>`" elsewhere in the file); in **Create** replace "(desktop app or plain Claude Code)" with "(when the multiplexer file's `### Checkout` says the caller gives the path, or there is no multiplexer, or it has no window; otherwise that file's `### Checkout` makes the checkout, under its "From /forge:start:" paragraph, and this step is skipped)". Put the pointer sentence (R4) once, immediately before the **Create** bullet, so Detect has run by then. Replace the bullets "**Hand off, Herdr desktop app**", "**Hand off, herdr**" and "**Plain Claude Code**" with: "**In a multiplexer with a window:** the first prompt is `<start> <what you were given, verbatim, less any flag you dropped>`, where `<start>` is how that agent calls the skill (`/forge:start` claude, `$forge:start` codex, `/skill:start` pi and omp). Do the file's `### Agent` (its "From /forge:start" paragraph where it has one) with your own kind, no model, and that prompt, then stop; the new agent takes it from here. When the file says not to dispatch (a kind it does not know, or a branch it cannot take), make the checkout with **Create** if it is not made, `cd "$P"` and continue below."; then "**No multiplexer, or no window:** `cd "$P"` (every later command runs there) and continue below."
4. `skills/shelve/SKILL.md` step 6: keep the first sentence and the gate ("only after step 4 succeeded", never `--force`). Replace the three per-environment sentences with: the pointer sentence (R4); "Do `### The space you are in` under `## Close` in that file. No multiplexer: `cd "$ROOT" && git worktree remove "$WT"`."
5. `skills/review-branch/SKILL.md`: replace the two paragraphs "In the Herdr desktop app (…), run reviewers as hc terminals…" and "In herdr (`HERDR_ENV=1`), run reviewers as panes…" with: the pointer sentence (R4); "Run the reviewers as that file's `## Reviewers` says, so the human can watch. No multiplexer, no window, or a file with no `## Reviewers`: use your harness's own subagent tool (the Agent tool in Claude Code, `spawn_agent` in Codex) with the same briefs." Both paragraphs are removed whole (Task 1 copied them whole into `## Reviewers`); the skill keeps nothing of them but the two sentences this step gives. The sentence about a dispatched child's report that names `hc send`: replace the command with "the report block in your brief".
6. Run the Verify command. Then, as proof that nothing was lost, for each of the three skill files run `git diff -U0 -- <file> | grep '^-' | grep -oE '(hc|herdr|herdr-app) [a-z][a-z.-]+( [a-z][a-z.-]+)?' | sort -u` and check each printed command (for example `hc run`, `herdr pane split`) appears under `multiplexers/` (`grep -cF -- '<command>' multiplexers/*.md` is not 0). Words the pattern catches that are prose need no match. Put the list and the result in your report.

**Verify:** `bash hooks/multiplexers.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

## Task 4
**The Orca file, and the records**

**Exists because:** this is the feature: without `multiplexers/orca.md` a session in Orca still falls to "no multiplexer".

**Model:** sonnet

**Read first:** the section `## Rules every task follows` of `docs/plans/2026-12-02-multiplexer-adapters.md` (R1 to R6). This task names them.

**Files:** create `multiplexers/orca.md`; edit `multiplexers/README.md`, `hooks/multiplexers.test.sh`, `AGENTS.md`, `docs/review-lenses.md`, `README.md`, `scripts/publish.sh`, `docs/learnings.md`.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh` set `ADAPTERS=(herdr-app herdr orca)`. Run it: it must fail with "missing multiplexers/orca.md".
2. In `multiplexers/README.md`, Detect: add as item 3, before "Otherwise: none" (which becomes 4): `[ -n "$ORCA_TERMINAL_HANDLE" ]` → Orca, `multiplexers/orca.md`. It has a window when `orca status --json` exits 0.
3. Write `multiplexers/orca.md` with exactly the content of the fence below, less the three spaces of list indent on each line (the lines indented four more spaces are Markdown code blocks: keep those four). The plan's author ran these on 2026-12-02 against Orca CLI 1.4.272 and saw the JSON paths named: `worktree create` with these flags, `agent launch` with `--agent claude --model haiku --worktree path: --prompt --json`, `orchestration send` between two agents and its arrival, `terminal read`. `worktree rm` was run and did not return; see "Not in this plan". Do not run any of them yourself:

   ```markdown
   # Orca

   Checked against Orca CLI 1.4.272 on 2026-12-02. Orca starts the agent itself: this file passes a kind and holds no command line for any agent.

   ## Detect

   `[ -n "$ORCA_TERMINAL_HANDLE" ]`: Orca sets it in every terminal it opens, and it is this session's own handle. An agent Orca runs as a chat has no handle: that session has no multiplexer. No window: `orca status --json >/dev/null 2>&1` fails.

   ## Open work

   ### Checkout

   Orca picks the path. `ROOT` is the main checkout. The repository must be one Orca knows: `orca repo show --repo "path:$ROOT" --json` exits 0. If it does not, do not add it: say so and work in this session.

       orca worktree create --repo "path:$ROOT" --name <slug> --branch <branch> --base-branch origin/main --setup inherit --json

   The checkout is `.result.worktree.path`. Start no agent here: the skill may have files to move in first. If the command fails because the branch or the name exists, stop and ask the human; never reuse or remove it.

   ### Agent

   Your kind is the agent you are: `claude`, `codex`, `pi` or `omp`. It must be an `id` in `orca agent installed --json` (`.result.agents[].id`); any other kind: do not dispatch, say why and offer to work in this session. Write the first prompt (the brief) to `<checkout>/.forge-brief.md`, then:

       orca agent launch --agent <kind> --worktree "path:<checkout>" --surface terminal --prompt "Read .forge-brief.md in this folder, delete it, then follow it." --json

   `--surface terminal` is needed: an agent Orca opens as a chat has no handle and cannot send its report. For `claude` with a model word from the skill, add `--model <word>` (`haiku` was accepted on 2026-12-02); for another kind, or with no model, add nothing. If the launch is refused for the model, say what Orca said and offer to work in this session. A short first prompt with no backtick, quote or dollar sign may go in `--prompt` directly. The child's handle is `.result.outcome.handle`. If the reply is an error with `operationId`, run the same command again with `--retry-launch <operationId>`, once; never start a second launch. For the dispatch log: the checkout path, the branch and the child's handle.

   From /forge:start: the same two steps with the skill's `<branch>`. When that branch already exists (a shelved track), do not dispatch.

   ## Return address

   Your address is your `$ORCA_TERMINAL_HANDLE`. Put this block in the brief with it filled in:

       Report back when you finish, on every exit path — done, blocked awaiting the operator,
       stopped by a stop condition, or abandoned. Your last action is:
       orca orchestration send --to <dispatcher-handle> --subject "<slug>" --body "<report line>" --json
       If it fails, do only what its message says, once, then tell the human the report could not be delivered. Never type into the dispatcher's terminal instead.

   The report reaches you as a line Orca types: "You have 1 orchestration message. Run orca orchestration check." Run that command to read it. The warning that the address "is a live terminal-only mailbox" is expected.

   ## Close

   ### A space you opened

       orca worktree rm --worktree "path:<checkout>" --json

   It ends the terminals in that checkout and keeps the branch. `ROOT` is the main checkout (`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`) and `<branch>` is in your dispatch-log line. Run it with your shell tool's timeout set to 300 seconds. On `worktree_removal_in_progress`, run `orca worktree show --worktree "path:<checkout>" --json` once and tell the human what it shows; do not run `rm` again and never pass `--force`. Then `git -C "$ROOT" branch -d <branch>` once merged; if `-d` refuses, leave the branch and say so.

   ### The space you are in

   `orca worktree rm` refuses the workspace it is run from by `current`, and removing it by path ends this terminal. Run `cd "$ROOT"`, give the human your last line first, then `orca worktree rm --worktree "path:$WT" --json` as your last command.

   ## One check

   `orca terminal read --terminal <child-handle> --screen --json` once (`.result.terminal.tail` is the screen's lines), then tell the human what you saw. Never send it input.
   ```

   It has no `## Reviewers`: in Orca reviewers run as the harness's own subagents.
4. `AGENTS.md`: in the bullet that starts "`skills/*/SKILL.md` — the six skills.", replace the sentence "They branch on `$HC_TERMINAL_ID` (Herdr desktop app), then `HERDR_ENV=1` (old herdr), else plain Claude Code." with "They hold no multiplexer's commands: each reads `multiplexers/README.md`, whose Detect picks `multiplexers/herdr-app.md` (`$HC_TERMINAL_ID`), then `herdr.md` (`HERDR_ENV=1`), then `orca.md` (`$ORCA_TERMINAL_HANDLE`), else none. A multiplexer is one file with the same headings; `bash hooks/multiplexers.test.sh` holds the headings and fails on a multiplexer command in a skill." Keep the rest of the bullet; in its last sentence, "before changing those steps" becomes "before changing a file under `multiplexers/`", and add `orca` to the list of commands to verify. In the **Test:** bullet add `bash hooks/multiplexers.test.sh` after `bash hooks/session-start.test.sh`.
5. `docs/review-lenses.md`: on the line that starts "- invariants:", replace the words "skills check $HC_TERMINAL_ID, then HERDR_ENV, then plain" with "skills name no multiplexer command; `multiplexers/README.md` Detect checks $HC_TERMINAL_ID, then HERDR_ENV, then $ORCA_TERMINAL_HANDLE, then none". On the line that starts "- correctness:", replace "every hc/herdr/herdr-app/gh flag" with "every hc/herdr/herdr-app/orca/gh flag". Edit no file under `engine/` (`engine/tests/golden/review-lenses.md` is a different file already).
6. `README.md`: where step 2 of the loop says "(Herdr app, herdr, or `EnterWorktree`)", write "(Herdr app, herdr, Orca, or `EnterWorktree`)".
7. `scripts/publish.sh`: after the line `bash hooks/standards.test.sh` add the line `bash hooks/multiplexers.test.sh`. `scripts/publish.test.sh` does not list the test commands (checked 2026-12-02); it must still pass.
8. `docs/learnings.md`: add under a heading `## multiplexer-adapters` (match the file's existing heading style) these two bullets: "`orca worktree create --agent … --prompt` on a folder Orca does not know as a repo → the error is `agent_session_operation_unknown` ('could not confirm the launch outcome'), not `repo_not_found`; check `orca repo show --repo path:<dir>` first." and "`orca orchestration send` from a shell outside an Orca terminal → `no_active_sender_terminal`; only a session with `ORCA_TERMINAL_HANDLE` can send, so a report-back cannot be tested from another multiplexer."
9. Run the Verify command.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && bash scripts/publish.test.sh`

## Not in this plan

- Pull request 2 of the design (Sandboxed runs in Orca: the engine's host, issues #104 and #87).
- A T3 Code file. Its shape, for whoever adds it: Checkout and Agent are one command (`t3 thread start <path> "<prompt>" --worktree <base> --provider <kind>`), so its `### Checkout` must say how the plan and design reach the checkout first.
- Proof in a real Orca session before merge, done by the human or the dispatcher, not by a task: from a Claude Code session in an Orca terminal of this repository, `/forge:plan` dispatches a build, its report arrives as Orca mail, and Close removes the checkout. In the 2026-12-02 probe `orca worktree rm` did not return in 180 s with two agents open; if it does that again, `### A space you opened` in `multiplexers/orca.md` is changed to tell the human to archive the workspace in Orca by hand.
- Whether Codex, pi and omp sessions can read `../../multiplexers/README.md`: they read `../../hooks/routing.md` the same way today in `skills/setup`, and pi's routing extension reads `hooks/routing.md` from the installed package, so folders beside `skills/` ship.
- The `## Handing off` sections of `brainstorm`, `plan`, `debug` and `start` hold nothing the test forbids (checked 2026-12-02), so no task needs to edit them.
