# Worktree from the start

## Problem

/forge:brainstorm and /forge:plan work in the main checkout when a person starts them there. Only /forge:start makes the track's worktree first. Two things go wrong. The design and plan drafts sit uncommitted in the main checkout, where they can block a local merge or pull. And there is no track: Home's track pane (the Herdr app, shift-cmd-J) shows no track for that space, so the person cannot see the design or the plan there.

The goal: work gets a track wherever it starts, and the conversation the person is in does not move.

Tested on 2026-12-06 in the Herdr desktop app:

- `EnterWorktree` moves the session into the new worktree, but `hc ls --json` and `hc get` still give the terminal's `cwd` as the main checkout. Herdr reads the folder of the `claude` process, which does not change. An OSC 7 escape written to the terminal's tty did not change it either.
- Both Homes join an agent to its track by that folder: the Herdr mod through `location()` and `agentRows` in `herdr/mods/forge/main.js` (then `trackFor` and `tracks` in `model.js`), web Home through `look()` in `home/herdr-app.js`. So a session that moved shows under the main checkout in both.
- `hc label <terminal> forge.track=<path>` sets a label, `hc get <terminal> --json` returns it under `labels`, and `forge.track=` removes it. `hc ls --json` does not print labels.

Followed: `docs/decisions/2026-12-02-multiplexer-adapters.md` (one file per multiplexer, optional headings), `docs/decisions/2026-12-06-web-home.md` (the loader core and its two adapters), `docs/decisions/2026-11-06-forge-home.md` (drafts on main).

## Chosen approach

1. **Brainstorm and plan check where they are, first.** Same test as /forge:start's "Where you are": `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`, `HERE=$(git rev-parse --show-toplevel)`. `HERE` ≠ `ROOT`: work in place, never make another worktree. `HERE` = `ROOT`: make the track's worktree and move this session into it. The conversation stays; no new space, no new agent.
2. **How the worktree is made.** The branch is the one /forge:start's **Branch** step works out from the request (or, for plan, `<type>/<slug>` of the design it was given). With `EnterWorktree`: give it that name, then read the real branch with `git branch --show-current`. Without it (Codex, pi, omp): the `git worktree add --no-track -b <branch> "$ROOT/.claude/worktrees/<slug>" origin/main && cd` fallback that plan's Inline bullet already has.
3. **Tell the multiplexer.** A new optional heading in a multiplexer file, done right after the move. Only `multiplexers/herdr-app.md` has it: `hc label "$HC_TERMINAL_ID" forge.track=<worktree path>`. A file without the heading means do nothing, as with **Reviewers**. `hooks/multiplexers.test.sh` keeps the command out of the skills.
4. **Both Homes use the label as the agent's folder.** Where an adapter builds an agent's `cwd` (the mod's `location()` and `agentRows` in `main.js`; `look()` in `home/herdr-app.js`), a `forge.track` label that names an existing linked worktree of the repository wins over the folder Herdr gives. The adapters put the label on the agent row; `tracks()` in `model.js` (the one place both Homes share, and the one that knows the worktrees) uses it in place of the folder. `load.js` does not change. The known way to read a label is `hc get <terminal> --json` per terminal; the plan may pick a cheaper one, checked against `hc --help`.
5. **The files live in the worktree.** Brainstorm writes the design, and plan writes the plan, in the worktree they are in, uncommitted, not in `$ROOT`. Plan, when it is already in a worktree, makes no checkout and moves no file: Inline builds in place, and Dispatch opens the build agent on this worktree. A plan given a draft that still sits in the main checkout (Home's draft row, an old draft) moves it into the worktree as today.

## Cut and why

- **A new hook script** (the request said "the hook"). A hook would work in Claude Code only. The rule in the two skills covers Codex, pi and omp, and covers a skill typed by hand. `hooks/routing.md` and `hooks/session-start.sh` do not change.
- **Routing new work to /forge:start instead.** It misses a skill typed by hand, and in a multiplexer start moves the conversation to a new space.
- **/forge:debug.** Not asked for. It can take the same first step later.
- **Labels in herdr, Orca or tmux** (Dispatch into the existing worktree is kept for herdr and Orca). herdr has `herdr pane report-metadata` (display only), Orca has no terminal label, tmux has user options but forge has no tmux file. None has a Home that reads a label. Each can add the heading later; nothing breaks without it, since the worktree needs no multiplexer.
- **Removing Home's "drafts on main" rows.** Old drafts and Home's own draft start still use them.

## Open questions

- A Sandboxed run (`muster launch --cwd "$ROOT" --design <file>`) reads the draft from the main checkout, and `take_drafts` removes it from there. With the design in a worktree, the launch does not find it. Answered in the plan (issue #354): a session that knows at the start that the work is Sandboxed (`--sandboxed`, or `build-with: sandboxed`) makes no worktree; one that learns it later moves the drafts back to the main checkout before the launch, and removes the worktree it made when that worktree is clean.

## Deviations
- T1 commit 7f6cb66 — deviation: none — not fixed: none
- T2 commit 3dcf167 — deviation: none — not fixed: none
- T3 commit 531ef6f, f74ef9a — deviation: none (a comment moved back to the finally line it describes, after review) — not fixed: none
- T4 commit bc8d68d — deviation: none — not fixed: none
- T5 commit b7bcfcd — deviation: none — not fixed: none
- T6 commit 70757aa — deviation: none — not fixed: none
- review commit 3faf0ff — deviation: drafts move with `mv -n` and the skills stop when a copy is in both places; track labels load after muster in `refresh()` — not fixed: https://github.com/jasonrr/forge/issues/356 https://github.com/jasonrr/forge/issues/357
