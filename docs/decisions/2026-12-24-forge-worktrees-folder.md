# Forge keeps its worktrees in its own folder

## Problem

Forge and muster make most worktrees in `~/.herdr/worktrees/<repo>/<branch with / as ->`. That is Herdr's default folder. Forge also runs with Orca, tmux, the relay or no multiplexer, so a folder named after one multiplexer is a tie that nobody needs.

The path is set in four places: the **Path** step of `skills/start/SKILL.md`, `home/load.js` (`prepareStart` makes the worktree, `localFolders` finds repositories), the default of the `worktrees` setting in `engine/muster/config.py`, and `multiplexers/herdr.md`, whose `herdr worktree create` names no path, so Herdr picks its own folder.

What was checked on 2026-12-24, to see if Herdr needs the path:

- The desktop app's sidebar groups spaces by `git rev-parse --git-common-dir` (`mods/spaces/main.js`), not by path. The comment in `home/load.js` that says the path makes the nesting is wrong. Read in the code; not yet looked at on a screen.
- `herdr worktree create` takes `--path`, and the engine already passes it.
- `herdr-app do space.new` takes any folder.
- Claude's folder trust comes from the repository, so a new parent folder adds no dialog (`docs/learnings/tests.md`).
- The engine finds an existing checkout by its branch in git's list (`launcher.take_worktree`) and uses the path in the run's record. A run in the old folder goes on there.

## Chosen approach

New worktrees go in `~/.forge/worktrees/<repo>/<branch with / as ->`. Only the parent folder changes.

1. `skills/start/SKILL.md`: the **Path** step uses the new folder. `multiplexers/herdr.md`: both `herdr worktree create` commands pass it with `--path`.
2. `home/load.js`: `prepareStart` uses the new folder, on the space's own machine as today. `localFolders` reads both the new folder and `~/.herdr/worktrees`, because old worktrees stay there and Herdr's own worktree menu still makes its worktrees there. Correct the comments about Herdr's path rule.
3. `engine/muster/config.py`: the default of `worktrees` becomes `~/.forge/worktrees`. Correct the docstrings of `core.worktrees_dir` and `herdr.worktree_path` and the comment in `herdr_core.py`. The setting stays, so a person can name another folder.
4. Docs: `docs/muster/setup.md` (two places) and `docs/install.md`. Old decisions keep their text.
5. Tests: the expected paths in `home/start.test.js` and `home/load.test.js`, one case where `localFolders` finds repositories in both folders, and one that holds the engine's default.
6. On Jason's machine, after the release: `~/.muster/config.toml` line 25 names the old folder, so it wins over the new default. Change it to `~/.forge/worktrees`.

Choices made here, for approval:

- **`~/.forge`, not `~/.muster`.** The forge side works with no engine installed, and muster's home holds its settings and data, which the sandbox hides from every role.
- **Nothing is moved.** Agents work in the old worktrees now. Each one goes away when its track ends.

Lesson followed: a harness's first start in a new worktree can show a dialog (`docs/learnings/harnesses.md`), so the build makes one real start in the new folder and looks at the sidebar before merge.

## Cut and why

- A move script or a symlink from the old folder: old worktrees work where they are.
- A setting for the folder in Home and the skill: nobody asked for one.
- `<repo>/.claude/worktrees`, which brainstorm, plan and debug use: it has no tie to Herdr.
- Orca's `~/orca/workspaces`: Orca picks that path itself.
- `~/.codex/AGENTS.md`: its worktree rule copies Herdr's own menu on purpose, for every project. It is Jason's file.

## Open questions

None.

## Deviations

- T1 commit 63b8d7e2 — deviation: none — not fixed: none
- T2 commit 7ebd3213 — deviation: none (`herdr worktree create --path` proved live in a named herdr session: it made the missing parent folders) — not fixed: none
- T3 commit da579f30 — deviation: none — not fixed: none
- review commit e34b3383 — deviation: `multiplexers/herdr.md` says that `<repo-root>` is the main checkout, because the new `--path` takes the repository's name from it — not fixed: none
