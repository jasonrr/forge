# Forge keeps its worktrees in its own folder

Goal: forge and muster make new worktrees in `~/.forge/worktrees/<repo>/<branch with / as ->`, not in Herdr's folder. Worktrees already in `~/.herdr/worktrees` stay there and keep working.

**Design:** `docs/decisions/2026-12-24-forge-worktrees-folder.md`

Branch: `feat/while-debugging-something-else-it-appear`

Verify the whole feature: `node --test home/*.test.js && bash scripts/test-engine.sh && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh`

Followed: `docs/decisions/2026-11-02-support-connected-machines.md` (the path uses the home of the space's own machine), `docs/learnings/tests.md` (a changed skill can fail `home/contract.test.js`; worktrees inherit the repository's trust), `docs/learnings/harnesses.md` (a first start in a new worktree path can show a dialog: a live start is part of the review, below). The search for prior art was done for the design; nothing was left to look for outside.

## Task 1

**Home makes worktrees in the new folder and finds repositories in both**

- **Exists because:** Home writes the path itself. If only the old folder were read, a repository whose only trace is a new worktree would vanish from Home; if only the new one, the old worktrees' repositories would.
- **Model:** sonnet
- **Files:** `home/load.js`, `home/load.test.js`, `home/start.test.js`, `docs/install.md`.
- **Interfaces:** `localFolders(fs, home, listFile)` and `prepareStart(...)` keep their signatures and return shapes. `home/adapter.js` calls `localFolders` and does not change. `discoverRepos` already removes a repository found twice, so `localFolders` removes nothing.
- **Steps, test first:**
  1. In `home/start.test.js`, test "POST /start from scratch makes a worktree and opens the agent": change both `/home/u/.herdr/worktrees/` to `/home/u/.forge/worktrees/`.
  2. In `home/load.test.js`, test "prepareStart Full access: free branch": change `/home/u/.herdr/worktrees/forge/` to `/home/u/.forge/worktrees/forge/`. Leave the existing test "localFolders: the list file, then each worktrees entry with its sub-directories" as it is: it holds the old folder, and its fake returns `undefined` for a folder it does not know, so change its `readdir` to `async (p) => dirs[p] ?? []`. After it add:

     ```js
     test("localFolders: forge's folder first, then Herdr's, each repository a group", async () => {
       const f = "/home/u/.forge/worktrees", h = "/home/u/.herdr/worktrees";
       const dirs = { [f]: [entry("forge")], [f + "/forge"]: [entry("feat-new")], [h]: [entry("forge")], [h + "/forge"]: [entry("feat-old")] };
       const fs = { readText: async () => "", readdir: async (p) => { if (!dirs[p]) throw new Error("no such folder"); return dirs[p]; } };
       assert.deepEqual(await load.localFolders(fs, "/home/u", "/list"), [{ on: null, paths: [f + "/forge", f + "/forge/feat-new"] }, { on: null, paths: [h + "/forge", h + "/forge/feat-old"] }]);
       delete dirs[f];
       assert.deepEqual(await load.localFolders(fs, "/home/u", "/list"), [{ on: null, paths: [h + "/forge", h + "/forge/feat-old"] }]);
     });
     ```
  3. Run `node --test home/load.test.js home/start.test.js` and see the three tests fail.
  4. In `home/load.js`, `localFolders`: put the loop over the entries inside a loop over the two folders:

     ```js
       for (const base of [`${home}/.forge/worktrees`, `${home}/.herdr/worktrees`]) {
         for (const e of await fs.readdir(base, { withFileTypes: true }).catch(() => [])) {
           const p = `${base}/${e.name}`;
           groups.push({ on: null, paths: [p, ...(await fs.readdir(p, { withFileTypes: true }).catch(() => [])).filter((k) => k.isDirectory()).map((k) => `${p}/${k.name}`)] });
         }
       }
     ```

     The comment above the function becomes: `// The local part of discovery: the paths listed in the forge-repos file (one per line, # comments, ~ allowed), then each entry of ~/.forge/worktrees and of ~/.herdr/worktrees (Herdr's own worktree menu, and forge before 2026-12-24) with its sub-directories.`
  5. In `prepareStart`, the path line becomes `const path = \`${await this.homeOf(on)}/.forge/worktrees/${repoName}/${branch.replace(/\//g, "-")}\`; // branch with / as -, the same path skills/start/SKILL.md makes`.
  6. Correct the two other comments in that file. Above `homeOf`: `// That machine's home: a worktree goes in ~/.forge/worktrees/<repo>/<branch-with-dashes> on the space's machine.` Above `prepareStart`, replace "at Herdr's path so the spaces sidebar nests it under the repo" with "in forge's own folder (Herdr's sidebar groups spaces by git repository, not by path)".
  7. In `docs/install.md`, "and in `~/.herdr/worktrees`" becomes "and in `~/.forge/worktrees` and `~/.herdr/worktrees`".
  8. Other `.herdr/worktrees` paths in `home/model.test.js`, `docs/surfaces.md` and `engine/tests/contract/` are sample data for code that reads any path: leave them.

**Verify:** `node --test home/load.test.js home/start.test.js`

## Task 2

**The start skill and herdr's own create use the new folder**

- **Exists because:** `/forge:start` from a shell writes the path itself. On the herdr TUI it runs `herdr worktree create` with no `--path`, so Herdr picks its own folder. If either stayed, the same work would land in two folders depending on where it began.
- **Model:** sonnet
- **Files:** `skills/start/SKILL.md`, `multiplexers/herdr.md`, `home/contract.test.js`. Do this task after Task 1: its test reads the line Task 1 changes in `home/load.js`.
- **Interfaces:** the path must equal the one `prepareStart` in `home/load.js` makes: `~/.forge/worktrees/<repo>/<branch with / replaced by ->`.
- **Steps, test first:**
  1. At the end of `home/contract.test.js` add (the `skill` helper is at the top of that file):

     ```js
     test("start: the skill and Home make a worktree in the same folder", () => {
       assert.ok(skill("start").includes('P="$HOME/.forge/worktrees/$(basename "$ROOT")/<branch with / replaced by ->"'));
       assert.ok(readFileSync(new URL("./load.js", import.meta.url), "utf8").includes('/.forge/worktrees/${repoName}/${branch.replace('));
     });
     test("herdr: each worktree create names forge's folder", () => {
       const made = adapter("herdr").match(/`herdr worktree create --cwd [^`]*`/g);
       assert.equal(made.length, 2);
       assert.ok(made[0].includes('--path "$HOME/.forge/worktrees/$(basename "<repo-root>")/<type>-<slug>"'));
       assert.ok(made[1].includes('--path "$P"')); // the Path step of skills/start/SKILL.md
     });
     ```
  2. Run `node --test home/contract.test.js` and see both tests fail.
  3. In `skills/start/SKILL.md`, in the **Path** bullet, change `$HOME/.herdr/worktrees/` to `$HOME/.forge/worktrees/`. Change nothing else in the skill.
  4. In `multiplexers/herdr.md`, under `### Checkout` (the flag `--path <PATH>` is in `herdr worktree create --help`, herdr 0.9.5):
     - `herdr picks the path.` becomes `herdr makes the checkout, at the path the command names.` Do not write "the caller gives the path": the start skill reads those words as "run **Create** yourself", and herdr then refuses the branch.
     - The first command becomes `herdr worktree create --cwd <repo-root> --branch <type>/<slug> --path "$HOME/.forge/worktrees/$(basename "<repo-root>")/<type>-<slug>" --label "<title>" --no-focus`.
     - The "From /forge:start" command becomes `herdr worktree create --cwd "$ROOT" --branch <branch> --path "$P" --no-focus` (`$P` is the skill's **Path** step). The rest of both paragraphs stays.

**Verify:** `node --test home/contract.test.js && bash hooks/multiplexers.test.sh`

## Task 3

**The engine's default worktree folder is the new one**

- **Exists because:** a run on herdr, herdr-core, tmux or the relay takes its path from the `worktrees` setting, whose default is Herdr's folder.
- **Model:** sonnet
- **Files:** `engine/muster/config.py`, `engine/muster/core.py`, `engine/muster/multiplexers/herdr.py`, `engine/muster/multiplexers/herdr_core.py`, `engine/tests/test_config.py`, `docs/muster/setup.md`.
- **Interfaces:** the setting `worktrees` stays, and a value in `config.toml` still wins. `core.worktrees_dir()` and `worktree_path(clone, branch)` keep their signatures. Orca's `worktree_path` does not change.
- **Steps, test first:**
  1. In `engine/tests/test_config.py`, after `test_no_rule_is_set_by_default`, add (add `core` to the file's `from muster import config`):

     ```python
     def test_worktrees_go_in_forges_own_folder_by_default():
         assert core.worktrees_dir() == Path("~/.forge/worktrees").expanduser().resolve()
     ```
  2. Run it and see it fail. Then in `engine/muster/config.py` the default becomes `"worktrees": "~/.forge/worktrees",`.
  3. The docstring of `core.worktrees_dir` becomes `"""The folder of the worktrees setting; a checkout goes in <folder>/<repo>/<branch-slug>."""`.
  4. The docstring of `herdr.worktree_path` becomes `"""<worktrees setting>/<repo>/<branch with / as ->; passed as --path so a launch knows its checkout before it exists."""` (wrap it as the file's line length asks).
  5. In `herdr_core.py` the comment above `worktree_path = herdr.worktree_path` becomes `# The same layout as herdr's: <worktrees setting>/<repo>/<branch with / as ->.`
  6. In `docs/muster/setup.md`, the table row becomes: `| \`worktrees\` | \`~/.forge/worktrees\` | Where runs' worktrees go, on every multiplexer except Orca, which uses its own \`~/orca/workspaces\`. A change applies to new worktrees; a run keeps the checkout it has. |` and under "Using herdr-core" the line becomes: `- Worktrees go where the \`worktrees\` setting says (default \`~/.forge/worktrees\`).`
  7. Run `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_config.py`

## Not in this plan

- One live check in review, before merge: in a scratch branch, make a worktree under `~/.forge/worktrees/forge/`, open it with `herdr-app do space.new`, see that the agent starts with no trust dialog and the space sits under its repository in the sidebar, then remove both. Also make one worktree with `herdr worktree create --path` in a named test session only (`herdr --session <name>`), never in the person's live server; if that cannot be done, say so in the review.
- After the release, on Jason's machine: `~/.muster/config.toml` line 25 becomes `worktrees = "~/.forge/worktrees"`. Jason approved this with the design.
- Moving old worktrees, a symlink, `.claude/worktrees`, Orca's folder, `~/.codex/AGENTS.md` (see the design).
