# Restore Plan’s builder model settings in linked worktrees

**Design:** `docs/decisions/2026-12-02-p2-plan-reads-dev-loop-lines-in-a-worktr.md`
**Branch:** `fix/p2-plan-reads-dev-loop-lines-in-a-worktr`
**Whole-feature verify:** `node --preserve-symlinks --preserve-symlinks-main --test herdr/mods/forge/contract.test.js`

## Task 1
**Read Plan’s builder default and all three model maps from one file**

**Exists because:** A fresh linked worktree loses the builder default and all three maps when the dev-loop file exists only in the main checkout.

**Model:** sonnet

**Files**

- `skills/plan/SKILL.md` for the lookup, the builder model prompt and both Herdr Dispatch paths.
- `herdr/mods/forge/contract.test.js` for the regression test.

**Interfaces and existing patterns**

The lookup takes the current checkout and prints one `builder-model:` line followed by the available `codex-models:`, `pi-models:` and `omp-models:` lines. Follow the worktree-first search under **The level.** in `skills/plan/SKILL.md:130` and use Plan’s main-checkout lookup at line 14 unchanged. Follow the regular-file check, filename order and quoted paths in `hooks/session-start.sh`. The first regular file wins, in this order:

1. Current worktree root, `.claude/dev-loop.md`.
2. Current worktree root, `.claude/tally-dev-loop.md`.
3. Main checkout, `.claude/dev-loop.md`.
4. Main checkout, `.claude/tally-dev-loop.md`.

Use that file for all four settings. Each missing key uses its own default. A missing file or builder key defaults to `opus`. When the chosen builder word has no mapping in the selected file, Codex and omp use their own defaults and pi keeps the caller’s non-empty `PI_PROVIDER` and `PI_MODEL`. Claude uses the chosen word directly.

The design covers Forge’s standard checkout layout. Separate Git directories are outside the approved scope.

Follow `docs/decisions/2026-12-01-decide-together.md` for the prompt and default at each level and `docs/decisions/2026-12-02-agent-models.md` for the maps and agent fallbacks. The matching sections of `docs/learnings.md` explain why the test needs a worktree with no config of its own.

**Steps, test first**

1. Add a regression test beside the `agent-models` tests in `herdr/mods/forge/contract.test.js`. Read `skill("plan")` and extract the Bash fence after the paragraph that starts `**Read builder settings.**`. Assert that the block exists and comes before the shared mapping paragraph and both Dispatch bullets. Check that the prompt uses the printed builder default and that both Dispatch bullets use the printed map lines with the chosen word. Keep the existing assertions on the shared mapping paragraph, **Handing off** and launch arguments.
2. Execute the extracted block with `spawnSync("bash", ["-eu", "-c", script], ...)`. Follow `show/skill.test.mjs` for running a skill command with fixture paths that contain spaces. Use `mkdtempSync(join(tmpdir(), "forge-plan-"))` and remove that directory with `rmSync` in `finally`. Create sibling directories named `main checkout` and `linked worktree`, each with a `.claude` folder. Run Bash from a subfolder of `linked worktree`. Use real files. Stub Git because the sandbox blocks `git init` on the hidden parent path. Prepend a Bash `git()` function and pass fixture paths through the child environment. It prints the linked worktree path for `rev-parse --show-toplevel` and `<main checkout>/.git` for `rev-parse --path-format=absolute --git-common-dir`. For other arguments, print an error to stderr and return a nonzero status. Assert status 0, empty stderr and exact stdout in each case:

   - With only the main current file, expect its builder word and all three maps. Repeat with only the main legacy file. Put both files in main with distinct settings and expect the current file’s values. Check that the worktree’s `.claude` folder is still empty after these cases.
   - Keep both main files and add a local legacy file with distinct settings. Expect all four local legacy values. Add a local current file with different settings and expect all four local current values.
   - Give the main current file all four keys and the local current file just a pi map. Expect `builder-model: opus` and only the local pi map. Then give the local file a builder word and a map that contains a different word. Expect only that builder word and map. Check the missing-line and missing-word fallbacks for Codex, pi and omp in both Dispatch bullets.
   - Remove both filenames from both checkouts. Expect only `builder-model: opus`.

   Run Verify before editing the skill. Expect a failure for the missing lookup block.

3. In `skills/plan/SKILL.md`, insert this paragraph and an unindented Bash fence after the paragraph starting `**First, go to Handing off below**` and before the shared mapping paragraph.

   > **Read builder settings.** In Herdr or the Herdr desktop app, run this block once from the current checkout before showing the prompt at `ask`. If the prompt includes **Where does it work?**, use the builder answer only for Full access Dispatch. At `auto` or `yolo`, run the block once before taking Full access Dispatch. Skip the block if the Herdr window is unavailable, if you are outside Herdr, or if Sandboxed was already chosen. Keep the printed lines for the prompt and Dispatch.

   ```bash
   MODEL_CONFIG=/dev/null
   find_model_config() {
     local dir=$1 name
     for name in dev-loop.md tally-dev-loop.md; do
       if [ -f "$dir/.claude/$name" ]; then
         MODEL_CONFIG="$dir/.claude/$name"
         return 0
       fi
     done
     return 1
   }

   if WORKTREE=$(git rev-parse --show-toplevel) && ! find_model_config "$WORKTREE"; then
     ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
     find_model_config "$ROOT" || true
   fi

   builder=$(grep -m1 '^builder-model:' "$MODEL_CONFIG" || true)
   builder=${builder#builder-model:}
   builder=${builder# }
   printf 'builder-model: %s\n' "${builder:-opus}"
   for kind in codex pi omp; do
     grep -m1 "^${kind}-models:" "$MODEL_CONFIG" || true
   done
   ```

4. Connect the result to the prompt and both Dispatch bullets.

   - In the Herdr prompt bullet, replace the sentence starting “Read the default from the dev-loop file” with “Use the printed `builder-model:` value as the default.” Keep “ask neither question: take Dispatch with the default builder model” for `auto` and `yolo`, and keep the configured default first at `ask`.
   - In both Dispatch bullets, say to use the builder answer at `ask` and the printed builder default at `auto` or `yolo`. In each bullet say to map the chosen word using the printed lines before creating the builder worktree. Use “chosen builder word” in place of references to the builder-model answer. Keep each agent’s launch arguments and missing-map rules as written.
   - Keep the shared model mapping paragraph verbatim. Limit edits to the lookup and its model consumers. The `decide:` and `build-with:` rules, **Handing off**, Inline and Defer are outside this task.

5. Run Verify. Temporarily replace the main-checkout call to `find_model_config` with `:` and run Verify again. The main-only case must fail. Restore the fallback and run Verify to confirm all tests pass. The Node flags let the runner open the test file inside the sandbox, where resolving the home directory fails.

**Verify:** `node --preserve-symlinks --preserve-symlinks-main --test herdr/mods/forge/contract.test.js`

## Why this approach

Plan needs the fallback. Setup offers to ignore the dev-loop file, Start can enter a fresh worktree, and Build seeds the file after Plan has chosen its builder. Plan already has the main-checkout lookup. Pair it with the existing file order and line reads. See `skills/setup/SKILL.md:100`, `skills/start/SKILL.md:25`, `skills/build/SKILL.md:24` and `skills/plan/SKILL.md:14`.

| Option inspected | Fit and cost |
| --- | --- |
| Plan’s existing lookup with Bash and grep | Fits the approved layout and keeps the line format. The main lookup runs only when both local filenames are missing. Git, Bash, grep and Node’s built-in test runner are already in use. |
| `git worktree list --porcelain` | The installed `git-worktree(1)` manual documents a main entry first and a parseable format. Using it would add output parsing and a second checkout rule to maintain. Plan’s existing lookup covers the approved layout. |
| Build and Review Branch seeding | The copy steps in `skills/build/SKILL.md` and `skills/review-branch/SKILL.md` use existing shell tools. Copying in Plan would add a write and leave a snapshot that can go stale. |
| Shell and pi routing readers | `hooks/session-start.sh` and `pi/extensions/routing.ts` check both filenames and stop at the current checkout. Reusing either directly would require a shared interface or a routing change. Calling the pi reader would bring Node into the shell lookup. |

The installed Git 2.54.0 `git-rev-parse(1)` manual documents the common directory and worktree root. `package.json` declares MIT and no npm dependencies. The chosen approach adds no package to track or license, no build step and no background process. A new parser would add installation and upkeep while leaving Forge responsible for file order and defaults. This run used local sources because the sandbox has no network.

## Reviewer recheck

The human’s Scope decision in `docs/decisions/2026-12-02-p2-plan-reads-dev-loop-lines-in-a-worktr.md` excludes main checkouts created with `git init --separate-git-dir`. Record the reported separate-Git-directory p1 as out of scope. Check both filenames, local priority and missing settings using Plan’s existing main-checkout lookup.
