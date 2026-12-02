# Sandboxed runs in Orca: the engine's Orca host removes a checkout with commands that work

**Goal:** the engine's Orca host passes its live test again. `orca worktree rm` does not finish on Orca CLI 1.4.272 with app 1.4.259 (three ways tried on 2026-12-02: with agents open, after `orca terminal close --all`, and with `--force`; each time it deleted the files, left git's worktree entry and answered `worktree_removal_in_progress` after 180 s). Every other step of `engine/tests/test_orca_live.py` passed. The host removes a checkout the way the herdr-core host does: end the terminals, then `git worktree remove`.

**Design:** `docs/decisions/2026-12-02-multiplexer-adapters.md`

That file is not in this checkout: it arrives on `main` with pull request #198 (pull request 1 of the same design; this is its "Pull request 2"). Deviations go in commit message bodies.

**Branch:** `fix/orca-host-live`

**Verify the whole feature:** `bash scripts/test-engine.sh` (the engine suite, about 7 minutes), then, by the controller with Orca running, `ORCA_LIVE=1 bash scripts/test-engine.sh tests/test_orca_live.py`.

**Rules for both tasks:** read `engine/AGENTS.md` first. Never run pytest from the repository root: use `bash scripts/test-engine.sh <pytest arguments>` from the worktree root (paths are relative to `engine/`, for example `tests/test_orca.py`). Do not run any `orca` command yourself, and do not set `ORCA_LIVE`. Code paths below are relative to the worktree root.

**Followed:** `engine/muster/hosts/herdr_core.py` `remove_argv` (one `sh -c` line of steps joined by ` && `, ending in `git -C <common git dir> worktree remove [--force] <path>`); its tests `test_remove_closes_the_space_ends_terminals_and_removes_the_checkout` and `test_remove_with_force_passes_force_to_git` in `engine/tests/test_herdr_core.py`; `shell()` in `engine/tests/fake_herdr_core.py` (runs such a line step by step); `engine/tests/test_cleanup_herdr_core.py` (routes `sh` and `git rev-parse --path-format=absolute --git-common-dir` to the host's fake world). `docs/learnings.md`: "muster:" sections.

## Task 1
**remove_argv closes the terminals, then git removes the checkout**

**Exists because:** cleanup's removal (`engine/muster/cleanup.py`, `core.run(argv)` on the host's `remove_argv`) fails on every Orca run today, so a merged run's checkout is never removed and the live test fails.

**Model:** sonnet

**Files:** `engine/muster/hosts/orca.py`, `engine/muster/cleanup.py` (one comment), `engine/tests/test_orca.py`, `engine/tests/fake_orca.py`, `engine/tests/test_cleanup_orca.py`. **Interface kept:** `remove_argv(workspace, path, force) -> argv`, run once by the caller with `core.run(argv)`; the contract line in `engine/muster/hosts/__init__.py` does not change.

**Facts about the tests you will touch** (read on 2026-12-02): in `engine/tests/test_orca.py` the `world` fixture is an `OrcaWorld` and patches `core.run` to call `world.handle(argv)`, so every `core.run` inside `orca.py` reaches the fake; `tab(world)` returns `(workspace, pane)` and makes a worktree with two terminals (Orca's own shell and the titled one); an Orca workspace id is `"<repo id>::<checkout path>"`. `OrcaWorld` (`engine/tests/fake_orca.py`) extends `World` of `engine/tests/fake_herdr.py`: `handle` records the call and goes to `dispatch(argv)`; `dispatch` sends `["orca", …, "--json"]` to `self.orca(argv)` and git commands (`["git", "-C", where, *args]`) to `self.git(where, args)`; `self.worktrees[path]` is a dict with `"clone"` and `"branch"`; `self.close(handle)` ends one terminal; inside `orca()`, `opt("--name")` reads a flag's value and `"--flag" in args` tests for one. In `engine/tests/test_cleanup_orca.py`, `core.run` is patched to `OrcaCleanupWorld.run`, which sends `orca`, `lsof`, `ps` and `git worktree list --porcelain` to `self.orca.handle(argv)` and everything else to the parent world.

**Steps, test first:**

1. In `engine/tests/test_orca.py` replace `test_remove_argv_names_the_checkout_by_path` with the three tests below. Add `import shlex` if the file lacks it.

   ```python
   def test_remove_ends_the_terminals_and_git_removes_the_checkout(world):
       ws, _ = tab(world)
       path = ws.split("::", 1)[1]
       argv = orca.remove_argv(ws, path, False)
       assert argv[:2] == ["sh", "-c"]
       close = shlex.join(["orca", "terminal", "close", "--worktree", f"path:{path}", "--all", "--json"]) + " >/dev/null"
       assert argv[2] == close + " && " + shlex.join(["git", "-C", f"{world.clone}/.git", "worktree", "remove", path])
       world.handle(argv)
       assert path not in world.worktrees
       assert not [t for t in world.terminals.values() if t["worktreePath"] == path]


   def test_remove_with_force_passes_force_to_git(world):
       ws, _ = tab(world)
       path = ws.split("::", 1)[1]
       assert orca.remove_argv(ws, path, True)[2].endswith(shlex.join(["worktree", "remove", "--force", path]))


   def test_a_removal_that_failed_at_git_is_quiet_and_is_retried(world):
       ws, _ = tab(world)
       path = ws.split("::", 1)[1]
       world.git_refuses.add(path)  # a file appeared after the recheck: git refuses without --force
       with pytest.raises(core.CommandError):
           world.handle(orca.remove_argv(ws, path, False))
       assert path in world.worktrees
       assert not [t for t in world.terminals.values() if t["worktreePath"] == path]
       assert orca.quiet(ws) == []  # no terminal and no process left: the next tick may remove again
       world.git_refuses.clear()
       world.handle(orca.remove_argv(ws, path, False))
       assert path not in world.worktrees
   ```

   Run `bash scripts/test-engine.sh tests/test_orca.py`: the three new tests must fail.
2. `engine/tests/fake_orca.py`, class `OrcaWorld`:
   - `__init__`: add `self.git_refuses = set()  # checkout paths git worktree remove refuses (a dirty tree, no --force)`.
   - `dispatch(argv)`: before its other branches add `if argv[:2] == ["sh", "-c"]: return self.shell(argv[2])`.
   - Add the method (the pattern is `shell()` in `engine/tests/fake_herdr_core.py`):

     ```python
     def shell(self, script):
         """remove_argv's `sh -c` line, run step by step through this world; a step that fails stops the line."""
         for step in script.split(" && "):
             self.handle(shlex.split(step.replace(">/dev/null", " ")))
         return ""
     ```

     Add `import shlex` if the file lacks it.
   - `git(self, where, args)`: add two branches before `return super().git(where, args)`. First: `if args == ["rev-parse", "--path-format=absolute", "--git-common-dir"]: return f"{self.worktrees[where]['clone']}/.git\n"`. Second: `if args[:2] == ["worktree", "remove"]:` take `path = args[-1]`; when `path in self.git_refuses and "--force" not in args`, `raise core.CommandError(f"git -C {where}: exit 128\nfatal: '{path}' contains modified or untracked files, use --force to delete it")`; otherwise `del self.worktrees[path]`, `self.git_made.discard(path)`, `return ""`. Import `core` the way the file's neighbours do (`from muster import core`) if it is not imported.
   - `orca()`: the branch `if verb == ["terminal", "close"]:` becomes: when `"--all" in args`, `path = opt("--worktree").removeprefix("path:")`, close every handle whose `worktreePath` is `path` with `self.close(h)` (collect the handles in a list first), and `return ok({"closed": n, "stopped": n, "retiredSurfaces": True})` with `n` the number closed; otherwise the existing two lines (`self.close(opt("--terminal"))`, `return ok({})`).
   - Delete the branch `if verb == ["worktree", "rm"]:` (five lines): nothing calls it after step 3. If a test outside the files this task names fails for lack of it, stop and report.
3. `engine/muster/hosts/orca.py`:
   - Replace `remove_argv` with:

     ```python
     # ponytail: every terminal of the checkout's workspace is ended, a person's idle shell there too, as
     # `orca worktree rm` did (quiet has just passed, so nothing runs in them); scope to muster's own terminals
     # if that bites.
     def remove_argv(workspace, path, force):
         """One command: end every terminal of the checkout's workspace, then `git worktree remove` from the clone's git
         dir (herdr_core's shape); the branch stays, for Orca-made and git-made checkouts alike, and Orca drops the
         workspace from its list by itself (within 30 s, seen live 2026-12-02). Not `orca worktree rm`: on CLI 1.4.272
         with app 1.4.259 it deleted the files, left git's entry and answered worktree_removal_in_progress after 180 s,
         with and without --force, with and without terminals. If git refuses after the terminals ended, the next tick
         finds the checkout quiet (no terminal, no process) and runs this again."""
         common = core.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"]).strip()
         close = shlex.join(["orca", "terminal", "close", "--worktree", f"path:{path}", "--all", "--json"])
         remove = shlex.join(["git", "-C", common, "worktree", "remove", *(["--force"] if force else []), path])
         return ["sh", "-c", f"{close} >/dev/null && {remove}"]
     ```

   - In `quiet(workspace)`: delete the two lines `if not rows:` and `raise NotReady(f"workspace {workspace} lists no terminals")`. With no terminal the rest of the function still runs: a process whose working directory is in the checkout raises NotReady ("shells but 0 terminals", or "runs outside any terminal's shell"), and none returns `[]`. In the function's docstring add, as its last sentence: "No terminal at all and no process in the checkout is quiet (empty evidence): a person closed them, or a remove ended them and then failed at git (retried)."
4. `engine/muster/cleanup.py`, in the module docstring, the words "orca: `orca worktree rm`" become "orca: `orca terminal close --all`, then `git worktree remove`". Re-wrap only that sentence if a line passes the file's longest existing docstring line.
5. `engine/tests/test_cleanup_orca.py`: in `OrcaCleanupWorld.run`, the condition that sends a call to `self.orca.handle(argv)` also takes `argv[:2] == ["sh", "-c"]` and `argv[3:] == ["rev-parse", "--path-format=absolute", "--git-common-dir"]` (as `engine/tests/test_cleanup_herdr_core.py` does in its `run`); `self.removed = True` is set when `argv[:2] == ["sh", "-c"] and "worktree remove" in argv[2]`, in place of the `["orca", "worktree", "rm"]` test. `orca_removes(world)` becomes `[c for c in world.calls if c[:2] == ["sh", "-c"] or c[:3] == ["orca", "terminal", "close"]]`; because the fake's `shell` sends each step through `handle`, a removal now shows there as the `sh -c` line; if the steps it runs are also recorded in `world.calls`, filter so that a removal counts once (keep the `sh -c` line, and a `terminal close` only when it has `--terminal`). In `test_a_merged_quiet_orca_worktree_is_removed_after_the_window` the expected value becomes `[["sh", "-c", line]]` with `line = shlex.join(["orca", "terminal", "close", "--worktree", f"path:{world.path}", "--all", "--json"]) + " >/dev/null && " + shlex.join(["git", "-C", f"{world.clone}/.git", "worktree", "remove", world.path])` (add `import shlex`; if the fake's common dir for this world is not `f"{world.clone}/.git"`, use what the fake returns and say so in your report). The world's own `self.orca.worktrees[self.path]` already has `"clone"`. Every other test in the file keeps its meaning: `orca_removes(world) == []` where no removal is expected, and the test that expects a final `["orca", "terminal", "close", "--terminal", new, "--json"]` passes unchanged.
6. Run the Verify command; all tests pass.

**Verify:** `bash scripts/test-engine.sh tests/test_orca.py tests/test_cleanup_orca.py tests/test_launch_orca.py tests/test_hosts.py tests/test_cleanup_herdr_core.py`

## Task 2
**The records say what was proven, and which contract members need a terminal**

**Exists because:** `docs/muster/setup.md` still says "Orca untested live", and a host for a tool with no terminals (T3 Code runs agents as chat threads) has nothing that says which members of the host contract it could not meet.

**Model:** sonnet

**Files:** `engine/muster/hosts/__init__.py` (docstring only), `engine/muster/hosts/orca.py` (module docstring only), `docs/muster/setup.md`, `docs/learnings.md`.

**Steps, test first:**

1. Run `grep -c "Orca untested live" docs/muster/setup.md`: it prints 1. That is the failing check.
2. `docs/muster/setup.md`, the line that starts "- **Hosts.**": replace "(Orca untested live)" with "(Orca: a Claude run's checkout, start, state and removal were proven live on 2026-12-02; Codex, pi and omp are not, https://github.com/jasonrr/forge/issues/104)". In the section "### Using Orca" add one bullet at its end: "- Muster removes a finished run's checkout with `orca terminal close --all` and git's own `worktree remove`; Orca drops the workspace from its sidebar by itself. `orca worktree rm` did not finish on Orca CLI 1.4.272 with app 1.4.259."
3. `engine/muster/hosts/__init__.py`, module docstring: after the list of members (the line that starts "- `close_argv(rec) -> argv`"), before the closing quotes, add this paragraph, wrapped like the lines above it (the file's longest lines are about 120 characters):

   "What needs a terminal. A host whose agents are not processes in a terminal it can type into (a chat-thread tool such as T3 Code: `t3 thread start|send|show`) could meet `worktree_path`, `worktrees`, `create_worktree`, `open_worktree`, `agent`, `prompt` and `remove_argv`. It could not meet `open_tab`, `close_tab`, `screen`, `start_agent` with muster's own command line (a role's sandbox wrapper, `clean`), the process half of `quiet`, or the analysis workspace members. So such a host can carry plain runs only when its own agent starter is enough, and no role run. No such host exists yet; this note is where its design starts."

   Change nothing else in that file.
4. `engine/muster/hosts/orca.py`, module docstring: after the sentence "Every shape here was checked live on 2026-11-12 (docs/plans/2026-11-12-orca-host.md, "Live check").", add: " The live test passed again on 2026-12-02 against CLI 1.4.272, once removal stopped using `orca worktree rm` (remove_argv)." Wrap like the lines above it (about 120 characters).
5. `docs/learnings.md`: append at the end, after a blank line, the heading `## muster: orca-host-live (2026-12-02)` and these bullets: "- Trusting `orca worktree rm` as the one removal command → on CLI 1.4.272 with app 1.4.259 it never finishes (files deleted, git's entry left, `worktree_removal_in_progress` after 180 s), so every Orca cleanup failed; remove with `orca terminal close --worktree path:<p> --all` and `git worktree remove`, as herdr-core does." and "- An Orca error reply with `\"_meta\": {\"runtimeId\": null}` → the CLI gave up waiting on the app; the app may still be doing the work."
6. Run the Verify command.

**Verify:** `test "$(grep -c 'Orca untested live' docs/muster/setup.md)" = 0 && grep -q 'What needs a terminal' engine/muster/hosts/__init__.py && bash scripts/test-engine.sh tests/test_hosts.py tests/test_orca.py`

## Not in this plan

- Issue #87 (a prompt typed into a bare shell when the agent exits between the check and the send): Orca's `terminal send` has no flag that refuses when no agent runs (`orca terminal send --help`, 1.4.272), so there is no atomic check-and-send to use. It stays open; the design's promise to fix it here is withdrawn, and the pull request says so.
- Issue #104 for Codex: the controller tries one live Codex start by hand after Task 1 and writes what it saw on the issue. pi and omp stay open.
- Issues #89 and #91.
- A checkout whose folder was deleted by hand: `git -C <path> rev-parse` in `remove_argv` then fails on every tick ("remove failed"). herdr-core's `remove_argv` has the same line and the same result; one fix for both hosts is its own issue, opened at review.
