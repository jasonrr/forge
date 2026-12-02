# The ask, auto and yolo levels for work done together

## Problem

A run that is handed off has a level: `ask`, `auto` or `yolo` (`docs/decisions/2026-12-01-orchestrator.md`). The level says how much is decided without the human. Work done together, in the conversation the human is in, has no level. Its skills stop and ask at the same places each time, and the human answers the same way each time.

The human is present in this kind of work, so no second agent is needed to decide. The session can decide by itself. It only needs to be told how much.

## Chosen approach

The level is the `decide:` line of the dev-loop file (`.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md`). It is the same line a handed-off run already reads. An exact line `decide: auto` or `decide: yolo` sets the level. No line, or any other value, is `ask`, and `ask` changes nothing. Words the human says in the conversation win over the file, in both directions.

**1. One paragraph at session start.** `hooks/routing.md` gains a paragraph, inside the block it already holds, that says what the three levels mean and what is never decided without the human (below). `hooks/session-start.sh` and `pi/extensions/routing.ts` add one line after the block that names this repository's level, only when it is `auto` or `yolo`. Both still emit nothing unless `routing: on`.

**2. One line at each place a skill asks.** The paragraph alone can lose against a skill that says "ask in exactly these words", and a builder session in a new worktree starts before the dev-loop file is copied in, so its hook says nothing. So each skill reads the line itself, with `grep '^decide:'` on the dev-loop file here or, when there is none here, in the main checkout. Four places (a level given with `--decide` or in a brief wins over the file):

| Where | `ask` (today) | `auto` | `yolo` |
|---|---|---|---|
| "How do you want to hand this over?" (`brainstorm`, `plan`, `debug`, `start`) | ask | take the `build-with:` answer (no line: together), say so in one line | same as `auto` |
| `plan`: dispatch, inline or defer, and the builder model | ask | Dispatch with the `builder-model:` default (Inline where the skill already says there is no window) | same as `auto` |
| `build`: confirm a plan file it found by looking | ask | take it when exactly one was found | same as `auto` |
| `review-branch` gate: mark ready, merge or leave | ask | mark the pull request ready, tell the human, stop. The merge is theirs. | merge, when every condition below holds. Otherwise do as `auto` and say which condition failed. |

**Conditions for a merge at `yolo`.** All of: the review left no p1 open and its re-review was clean; the full suite and lint passed in this session after the last commit; `gh pr view --json statusCheckRollup` shows no check failing or pending; the head on GitHub is the commit that was tested (`gh pr merge --match-head-commit`). The session runs `gh pr ready <n>`, then `gh pr merge <n> --squash --match-head-commit <head>`. If the merge does not happen for any reason (the harness refuses it, as Claude Code's own permission check did on 2026-12-01; the head moved; the repository does not allow a squash), do not try another way: do as `auto` and say what failed. These conditions are written once, in `review-branch`'s gate; the hook paragraph points there.

**Never decided without the human, at any level.** Approval of a design. A change the plan does not name (build's cut check, a task that no longer holds). The stop after three failed fixes in `debug`. Anything that deletes work or cannot be undone. A question no skill names.

**Reports.** A dispatched build that merges at `yolo` sends `done`, as it does today after a human's "merge it". One that stops at `auto` sends `blocked`, as today.

**3. Where the human chooses the level.** Three places, all asked for by Jason on 2026-12-01:

- **`/forge:setup`** asks "How much may an agent decide without you?" with the answers Ask (the default), Auto and Yolo, each with the sentence the mockup below gives it. It writes the exact line `decide: ask`, `decide: auto` or `decide: yolo`. It asks this whether or not anything can be handed off, because the level also applies to work done together.
- **`/forge:start`** takes `--decide ask|auto|yolo` after the issue or brief. The same words after any other forge skill's arguments count the same way (Home's draft row sends them to `/forge:plan`). That level holds for this work in this session and wins over the file. Every skill that `start` routes to uses it. When a skill dispatches a builder into its own space, the brief always carries the line `decide: <level>`, `ask` too (the builder's worktree gets a copy of the dev-loop file, and an `ask` the human chose must win over a `yolo` there), and the builder treats it as the human's words. When a skill hands off, it passes `--decide <level>` to the launch, as it does today from the file.
- **Home's Start work window** (item 4).

**4. Home's Start work window asks two questions and no file path.** Today, "Hand it off" asks "What it starts from" and wants the path of a design or a plan. An issue from the backlog has neither, so the human cannot use it. The window now always starts `/forge:start`, and the agent reads the issue and picks the start. Jason approved this mockup:

```
┌ Start work ──────────────────────────────── ✕ ┐
│ From an issue     From scratch                 │
│ (•) #184  Orchestrator answers twice     bug   │
│ ( ) #179  Show the level in Home               │
│                                                │
│ Where does it work?                            │
│ ( ) Full access  It has your tools and your    │
│                  logins. It works in a tab     │
│                  here. If you stop, it stops.  │
│ (•) Sandboxed    It has a copy of the code and │
│                  nothing else. It cannot go    │
│                  online. It carries on when    │
│                  you leave, and messages you.  │
│   #184 is a bug. It finds the cause, then      │
│   asks you: fix it, or leave it.               │
│                                                │
│ How much may it decide without you?            │
│ ( ) Ask    It asks you each question.          │
│ (•) Auto   It takes the usual answer for small │
│            questions. The design and the merge │
│            stay yours.                         │
│ ( ) Yolo   It also merges when the tests and   │
│            the review pass.                    │
│                                   [ Start ▾ ]  │
└────────────────────────────────────────────────┘
```

- The level question is always drawn. The level picked first is the dev-loop file's `decide:` line, else Ask.
- "Where does it work?" comes first. Jason asked for this on 2026-12-01: with a level on both kinds of work, both are done with the human to some degree, so the real choice is what the agent can reach. Full access has the human's tools and logins. Sandboxed has a copy of the code and nothing else. The question is drawn only where "Hand it off" is drawn today (`canHandOff`). The answer picked first follows the `build-with:` line: `handed-off` picks Sandboxed, anything else picks Full access. The answers Full access and Sandboxed replace the labels "Work on it together" and "Hand it off" in this window only. The skills and the `build-with:` values keep their words in this change.
- The line under "Sandboxed" depends on what is picked. An issue with the `bug` label: "#184 is a bug. It finds the cause, then asks you: fix it, or leave it." Any other issue or a brief: "It writes the design with you in a tab first. After your yes, it builds sandboxed." A draft row with a plan or a design: "It starts from the plan <path>." or "It starts from the approved design <path>." The label is only what the window can see; the agent reads the text and may route another way, and says so.
- **Full access:** as today (a worktree, then an agent tab with `/forge:start`), with `--decide <level>` added to the prompt.
- **Sandboxed, from an issue or a brief:** an agent tab in the main checkout with `/forge:start <issue or brief> --decide <level> --hand-off --agent <kind>`. `--hand-off` means the human has already answered the hand-over question, so no skill asks it again in this work. `start` reads first and makes no worktree before it knows the route. A bug goes to `debug`'s hand-off (`--bug`). A small job with a documented test command goes to the small-job hand-off `start` already has. Anything else is a design written with the human in that tab, in the main checkout as `brainstorm` always writes one, and when the human approves it, `brainstorm` hands it off without asking. A small job takes no level (the launch has no `--decide` for it), and the agent says so in one line. `<kind>` is the agent the Start button names; the skill passes `--agent <kind>` to the launch when the launch's help names that flag. A hand-off must leave no empty worktree behind. When `--hand-off` cannot hold (a shelved issue, or nothing can take a hand-off), the agent says so, drops the flag and does not send it on.
- **Sandboxed, from a draft row:** unchanged. Home launches from the draft's file, and now passes the level that was picked, not only the file's.
- The word "sandboxed" comes off the list of retired words that `herdr/mods/forge/model.test.js` and `herdr/mods/forge/contract.test.js` check (Jason, 2026-12-01: it is the word he and the tools use). The other retired words stay retired. The skills keep "shut in" in this change.
- The fields for a design path, a plan path and a test command, and `startsFrom` and `handOffGap`, go away. The refusals that exist today stay (a shelved issue is resumed together; an agent kind with no roles cannot take a hand-off).
- `AGENTS.md`'s Home paragraph changes to match: Home itself launches only from a draft's file; every other start goes through `/forge:start`.
- Cost, accepted by Jason: a hand-off from the window now opens a short agent tab first, where today it starts with none.

**Tests.** `hooks/session-start.test.sh` and the pi routing check gain cases for the level line (auto, yolo, none, a bad value, routing off). `node --test herdr/mods/forge/model.test.js` covers the window's model: the two questions, the answer picked first, the line under "Sandboxed", and the prompt each start sends. The skill lines are prose: `bash hooks/standards.test.sh` must still pass, and one live session at `auto` is the proof that the skills obey.

This follows `docs/decisions/2026-12-01-orchestrator.md` for the level names and the `decide:` line, and the way the skills already read `build-with:` and `builder-model:`.

## Cut and why

- **A check that enforces the level.** Here the level is a request in a prompt. Nothing breaks without a check: the human is present and sees each step, and the harness's own permission mode is the real limit on a merge.
- **A second key for together work.** One `decide:` line serves both kinds of work. A second key is a second thing to set and to explain. Add it when someone wants different levels for the two.
- **A level control on a running track in Home.** The level is chosen at the start. The human can say a new level in words in the tab.
- **`merge_paths` and the one-send-back rule of the handed-off `yolo`.** They are muster settings, and this flow must work with no muster installed.

## Open questions

- Does a skill obey the level line when it also says "ask in exactly these words"? The live session answers this.

## Deviations
- T1 commit 9f39dbc — deviation: none — parked: none
- T2 commit 8decf33 — deviation: none — parked: none
- T3 commit caacb51 — deviation: none — parked: none
- T4 commit 31e9833 — deviation: none — parked: none
- T5 commit 1f3ad4e — deviation: none — parked: none
- T6 commit 3ee6689 — deviation: none — parked: none
- T7 commit 936cc6c — deviation: none (the reviewer p3 about the also-open-an-issue box under Sandboxed does not apply: main.js hides that box when Sandboxed) — parked: none
- T8 commit 4ba1af2 — deviation: none — parked: none
