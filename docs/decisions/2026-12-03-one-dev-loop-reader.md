# One reader for the dev-loop file

Issue #237. Also closes #192 and #224.

## Problem

The dev-loop file is `.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md` when only that exists. Five readers each find it in their own way: `hooks/level.sh` (main's copy), `hooks/session-start.sh` and `pi/extensions/routing.ts` (the current folder, then its repository), `loadBuildWith` in `herdr/mods/forge/main.js` (the checkout Home shows) and the block in `skills/plan/SKILL.md` (the worktree, then the main checkout). So Home can preselect a `decide:` level the skills do not use. Build and review-branch also copy the file into each worktree, and that copy goes stale.

## Chosen approach

Approved by the human on 2026-12-03, on the condition in point 5.

1. **One script.** `hooks/level.sh` becomes `hooks/dev-loop.sh`. It prints the whole text of the dev-loop file, or nothing. It keeps level.sh's search: the file tracked on main, else the main checkout's untracked one; the current folder's, then the repository's; outside a repository, the current folder's. A file tracked on a branch but not on main never counts (#191). Each caller takes the first line it needs from that text.
2. **Two fixes in the script.** It removes carriage returns, so every reader treats a CRLF file alike (#192). It follows a symbolic link on main with `git cat-file --batch-check --follow-symlinks` (#224).
3. **Every reader runs it.** The session hook and `routing.ts` run it once and take `routing:` and `decide:` from that one text. The skills run `bash ../../hooks/dev-loop.sh` for `decide:`, `build-with:`, `builder-model:`, the `<kind>-models:` lines and `## Lenses`. The search block in plan and the copy step in build and review-branch go away. `docs/review-lenses.md` still wins over `## Lenses`.
4. **Home runs it too, on any machine.** Home reads the script's text on its own machine, through the mod's link (`<appHome>/mods/forge/../../../hooks/dev-loop.sh`, resolved by `cat` in an `exec`), then runs `exec("bash", ["-c", text], { cwd: root, on })`. The other machine needs bash and git, not forge. When it cannot run, Home preselects Full access and Ask, as it does with no file.
5. **Launch settings win.** The human can override any setting for one session. A flag `--<name> <value>` after a forge skill's arguments, a line `<name>: <value>` in the first message or the brief, or plain words in the conversation wins over the file. With none of these, main's copy decides. `hooks/routing.md` and the skills say this once for every setting, in place of the rule for `decide:` alone. A dispatched brief carries each line the human gave, and always `decide: <level>`. Home's Full access pick adds `--build-with together`. Today it sends nothing, so a repository with `build-with: handed-off` can still choose Sandboxed.

The scripts' tests stay in `hooks/session-start.test.sh`. `AGENTS.md` and the setup skill say that a tracked file counts once it is on main.

Followed: `docs/learnings.md` (read a permission from main; one exec per remote read), `2026-12-01-decide-together.md`. This reopens the choice in #204's fix to keep the lookup as skill text.

## Cut and why

- **A second rule that reads other settings from the branch.** Point 5 covers trying a setting. One rule keeps Home and the skills the same.
- **An environment variable for overrides.** A branch can set one through a tracked `.claude/settings.json`, and so raise its own level.
- **A flag parser or a `key` argument for the script.** Agents read the flags, and callers already match lines.
- **A link on main that points outside the repository.** It gives no settings. Nobody is known to use one.
- **The engine.** It reads nothing outside `engine/`, so its review standard keeps its own words for where lenses are.

## Open questions

None. One check is left for the build: run Home's read against a connected machine. None was connected when this was written.

## Deviations

- T1 commit db2e35d — deviation: none — parked: none
- T2 commit b8ff894 — deviation: the first pass left out the `routing: off` sentence in `hooks/routing.md`; the next commit adds it and pins it — parked: none
- T3 commit aec57fe — deviation: the read on a connected machine was not checked, because none was connected — parked: none
- review commit cc4fc20 — deviation: Home ignores a settings read that ends during a Start, its `decide:` and `build-with:` readers take the first line, and setup looks in the main checkout — parked: https://github.com/jasonrr/forge/issues/266 https://github.com/jasonrr/forge/issues/267 https://github.com/jasonrr/forge/issues/268
