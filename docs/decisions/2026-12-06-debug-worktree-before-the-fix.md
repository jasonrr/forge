# Debug makes the worktree before the fix

## Problem

`docs/decisions/2026-12-06-worktree-from-the-start.md` gave /forge:brainstorm and /forge:plan a first step that makes the track's worktree. It cut /forge:debug, because the request named only the other two. That leaves a hole in the goal (work gets a track wherever it starts): /forge:debug, started in the main checkout, writes its failing test and a small fix right there. There is no worktree and no track, and the skill's last paragraph (push, pull request, /forge:review-branch) only applies "on a branch that is not the default branch", so the fix can stay on `main` as loose changes.

## Chosen approach

Debug finds the cause where it is, and makes the track's worktree only **before the first change it means to keep** (the failing test, the fix, added handling, a learnings bullet). The human chose this over a worktree at the start on 2026-12-06: a debug that ends with no change leaves no empty worktree and branch.

1. A new section in `skills/debug/SKILL.md`, between **Find the cause** and **Fix and exit**. In a linked worktree: work in place. In the main checkout: take out by hand what the investigation put there (temporary logging), never a change of the human's, then make the worktree on `fix/<slug>` at `.claude/worktrees/<slug>`, move this session in (`EnterWorktree` with `path`, or `cd`), and do the multiplexer file's optional `## Track` heading. The words and commands are the ones brainstorm's `## Where you are` already has.
2. No Sandboxed case: debug settles "Where does it work?" before it investigates, in the cases its **Or start a run** lists, and a run that starts ends the skill.
3. A fix too big for inline still goes to /forge:plan, which makes the worktree itself (or works in place when debug already moved).
4. `hooks/multiplexers.test.sh` adds `debug` to `SKILLS`, so the pointer sentence is held and no multiplexer command gets into the skill. One test in `herdr/mods/forge/contract.test.js` holds the section. One sentence in the root `AGENTS.md`.

## Cut and why

- **A worktree at the start of debug.** Simpler text, but each debug that finds nothing to change leaves an empty worktree and branch.
- **Any change to Home, the label or the multiplexer files.** They are done; debug only uses them.

## Open questions

None.

## Deviations

- T1 commit b94b598 — deviation: none — not fixed: none
