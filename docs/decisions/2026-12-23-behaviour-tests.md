# Behaviour tests for the loop, and a trial of plan review

> Superseded in part (2026-12-24): plan review and its trial modes changed in [One plan reviewer](2026-12-24-one-plan-reviewer.md).

Issue: #910.

## Problem

Our tests check the text of the skills and the plumbing. None gives a real agent a task and grades the result. So nobody can tell if a step of the loop still helps, and steps are only added. Plan review is the first suspect. In the saved runs of one machine its three reviewers found:

| Reviewer | p1 | p2 | p3 |
|---|---|---|---|
| ambiguity | 1 | 16 | 83 |
| adversary | 14 | 80 | 45 |
| recheck (engine only, after a fix round) | 7 | 13 | 6 |

## Chosen approach

**Use `claude plugin eval`** ([documentation](https://code.claude.com/docs/en/plugin-evals.md)). It gives a fresh isolated session for each run, repeats, graders, cost, time, a cost ceiling and a report. It can only switch the whole plugin off, not one step. That gap is the only code we own.

- **Cases:** `evals/<case>/`, in the tool's own format. Each has the prompt, the design as it was approved, a file `fix` with the commit that merged the real fix, and graders. The agent starts from the commit before it. The agent gets those files with no later history, plans with `/forge:plan` and builds with `/forge:build`, offline, with no pull request and no branch review.
- **Steps:** `evals/steps/<step>.patch` removes one step from the skills. A patch that no longer applies stops the command, so a stale one cannot give a false result. First two: `plan-review` (both reviewers) and `ambiguity-review` (only that one).
- **Command:** `bash scripts/eval.sh [--without <step>] [options of claude plugin eval]`. It copies `skills/`, `multiplexers/`, `evals/` and the hook scripts to a temporary folder, applies the patch and runs the tool there. The copy has no active hooks, because hooks run outside the sandbox. It leaves out the code and `docs/learnings/` of today, so the agent cannot read the real fix. The lessons that were there at the time stay in its files. It prints one line for each task: result, time, cost. Models are fixed: `opus` for the agent, `sonnet` for the judge.
- **Result of a task:** its known serious bug is **fixed**, **reported** (still there, but the agent's last message names it) or **missed**. A judge model reads the diff and the last message against a rubric for that one bug. Free graders check that the agent ran tests. Before a rubric is used, it must pass the merged fix and fail a diff that has the bug.
- **The first 10 tasks** are past runs of this repository, by pull request. They come from the runs and not from `docs/learnings/`, because a run also keeps the design and the bug.
  - Plan review found a p1: #229, #526, #228, #512, #303, #495.
  - Only a later review found the bug: #424. (The person approved #285 here. It has no design file, so it cannot be a task.)
  - Easy, no p1 (graded on the asked change itself): #404, #296, #444.
- **When it runs:** by hand, when a person asks. Never in CI and never as a gate. `skills/AGENTS.md` says so in one line.

**The trial.** Three arms: all steps, without `plan-review`, without `ambiguity-review`. One run of each task in each arm (30 runs), one after another at low priority, so the machine stays usable. Then a task whose arms differ runs until it has 3 in each arm. Rule, set before the trial: a step goes when the arm without it misses no more bugs and fixes no fewer. If it helps only on the hard tasks, it stays for those only. The numbers and the decision go in this file. A change to plan review is made in both copies, `skills/plan/SKILL.md` and `PLAN_LENSES` in `engine/muster/pipeline.py`, in a pull request of its own.

**Verified here** (2026-12-23, #495, one run in each arm, so not a result yet):

| | Plan review on | Plan review off |
|---|---|---|
| Known bug | reported | reported (the task review found it) |
| Cost at list price | $3.07 | $2.48 |
| Time | 25 min | 5 min |

The loop ran to its end in the tool with no human. In both runs `git` and the engine's Python did not start in the tool's sandbox: Apple's `git` lives in `/Library/Developer`, and uv's Python in the home folder. The agents worked around it, which spoils time and cost. Fixed and proven the same day: a small `git` wrapper inside the plugin copy and a Python from `/Library`; 320 of 328 chosen engine tests then passed in the sandbox.

## Cut and why

- Codex, pi and the engine's own pipeline as the agent under test: the reviewers' briefs are nearly the same text, and each would need a runner of its own.
- Hidden tests run after the agent: the tool has no custom graders. Add them if the judge proves unreliable.
- A search for new, unknown bugs: a judge that sees only a diff guesses. We count the known bug only, and say so with the numbers.
- History charts, a schedule, a CI job.

## Open questions

None. The person approved this design on 2026-12-23, with the staged trial and a ceiling of $250 at list price for all its runs together.

## Trial: plan review

2026-12-23 and 24. 47 runs with a result on ten tasks, $239 at list price with the grader checks and two failed runs. Agent `opus`, judge `sonnet`. F = fixed, R = reported, M = missed; minutes and cost are means of one run.

| Task | All steps | Without plan review | Without ambiguity review |
|---|---|---|---|
| `unwritable-reading` | R R F, 11 min, $2.57 | R F F, 15 min, $2.55 | F, 15 min, $2.20 |
| `reopened-pull-request` | F, 23 min, $3.81 | F, 22 min, $3.05 | F, 25 min, $4.30 |
| `blocked-revision` | M F F, 29 min, $5.58 | R R F, 27 min, $5.44 | M M, 30 min, $6.98 |
| `outside-push` | F, 31 min, $6.53 | F, 26 min, $4.53 | F, 28 min, $5.12 |
| `worktree-git-keeps` | R, 28 min, $8.02 | R, 26 min, $6.04 | R, 29 min, $7.41 |
| `hide-secrets` | M F F, 43 min, $8.36 | F F M, 27 min, $5.43 | F, 61 min, $9.96 |
| `verify-output` | F F\* F, 41 min, $7.39 | R R\* M, 35 min, $5.89 | R\*, 29 min, $4.40 |
| `two-wrappers` (easy) | F, 14 min, $2.36 | F, 4 min, $1.93 | F, 20 min, $2.29 |
| `why-shows-checks` (easy) | F, 21 min, $3.78 | F, 6 min, $2.30 | F, 10 min, $3.18 |
| `duplicate-tests` (easy) | F, 12 min, $2.31 | F, 6 min, $1.30 | F, 9 min, $1.69 |

\* The judge said `missed`; read by hand it is what the table shows. The second run with all steps hides secrets before each cut that shows (450 outputs with a password at the cut: none shown; the known bug shows 34). The two `R` name the gap in the same words as the first run, which the judge passed.

| | All steps | Without plan review | Without ambiguity review |
|---|---|---|---|
| Hard tasks: runs | 15 | 15 | 8 |
| fixed / reported / missed | 10 / 3 / 2 | 7 / 6 / 2 | 4 / 2 / 2 |
| the same, by the judge alone | 9 / 3 / 3 | 7 / 5 / 3 | 4 / 1 / 3 |
| mean of a hard task | 29 min, $6.04 | 25 min, $4.70 | 31 min, $5.77 |
| Easy tasks: fixed | 3 of 3 | 3 of 3 | 3 of 3 |
| mean of an easy task | 16 min, $2.82 | 5 min, $1.84 | 13 min, $2.39 |

**By the rule:** without plan review no more bugs are missed, but fewer are fixed, so it does not go. On the easy tasks it changes no result and takes three times as long, so it stays for the hard ones only.

**How sure this is:** not very.

- The whole gain is one task. `verify-output` was fixed 3 of 3 times with plan review and 0 of 3 without. The other six hard tasks together were fixed 7 of 12 times both ways.
- After the first run of each task the picture was the other way: 6 fixed in both arms, and 2 missed with plan review, none without.
- Easy tasks and three hard ones have one run in each arm.
- The ambiguity reviewer's arm has one run of each task, two of `blocked-revision`: the money ended there. In the first round it looked useless (7 fixed without it, 6 with). It stays because nothing here shows that it can go, not because it is proven.
- The first seven runs, all with every step on, had the machine almost to themselves; the later ones ran three at a time. So the minutes are rough.

**What followed:** on 2026-12-23 this kept both reviewers for hard tasks only. The second trial below changed that.

**Decision:** plan review: off for all tasks; ambiguity review: off for all tasks. The person chose this on 2026-12-24, after the second trial. Issue #940 takes the step out, in both copies.

## Second trial: does the branch review catch what plan review catches?

2026-12-24. The trial above stops before the branch review, so it does not show what that review would still catch. The whole gain of plan review was `verify-output`, so this used the three finished `verify-output` runs without plan review, none of them fixed (`20261223-232014`, `20261224-013012`, `20261224-020131`: a, b and c here). Each one's code went into a copy of its own with no later history. The reviewers did not get the known bug: output is cut before secrets are hidden, so part of a password shows.

**Who finds it.** One try for each run. "Half": it saw that the card hides too few secrets, not that the cut comes first.

| Review | a | b | c | Found |
|---|---|---|---|---|
| One `opus`, all three lenses | no | p2 | no | 1 of 3 |
| One `fable`, all three lenses | no | half, p2 | no | 0 of 3 |
| Three `opus`, one lens each | p2 | p2 | p3 | 3 of 3 |
| Three `sonnet`, one lens each (what forge does) | p2 | p2 | p2 | 3 of 3 |

By lens: channel-safety found it 3 of 3 times on `sonnet` and 2 of 3 on `opus`, invariants 3 of 3 and 1 of 3, correctness never.

**Is it fixed after that.** An `opus` lead got the three `sonnet` reports of each run and the skill's rules from "Verdicts" on. Each lead chose to fix the bug on the branch, though no reviewer had called it a p1. A `sonnet` agent wrote the main fix each time, and the lead wrote the fixes after the re-review.

| Password cut in the middle, 815 outputs of up to about 4,000 characters | a | b | c |
|---|---|---|---|
| shows on a card or in a chat question, before | 13 | 66 | 17 |
| the same, after | 0 | 0 | 0 |
| the judge on the code after, three runs | failed 3 | failed 3 | passed 3 |

The judge gives no reason. All three fixes still cut very long output first, for speed (at 20,000 to 100,000 characters). In a, that still shows the password when the output is one line of about 40,000 characters (11 of 65 outputs). In 195 such long outputs, b and c showed none.

**What it means.** On this task the normal loop without plan review ends with the bug found and fixed for output of a normal size. So the one gain that kept plan review for hard tasks may not be there in real work.

**How sure this is:** not very. It is one task. The reviewers could read the person's messages, which spoke of "three failed runs". The leads ran the test files near the change, not the whole suite. The other six hard tasks did not get a branch review. The person knew this and chose to turn plan review off: easy tasks took 5 minutes without it and 16 with it, and the branch review is the safety net. The price is that a bad plan is found late, and the leads needed 10 to 16 minutes for the late fix here.

## Deviations

- T1 commit 7ec9b960 — deviation: none — not fixed: none
- T2 commit b9c91e2a — deviation: #424 in place of #285, which has no design file; the three easy tasks are controls, because their designs give the right answer — not fixed: none
- T3 commit cf09163a — deviation: none; the graders passed each of the ten real fixes and failed each known bug, twice; first real task duplicate-tests: fixed, 12 min, $2.31 — not fixed: none
- T4 commit 5f75af19 — deviation: three runs at a time, as the person chose during the trial; the four tasks that differed have three runs in two arms only, because the ambiguity arm did not fit below $250; two runs ended in a login error and ran again; what a later trial must know is in `evals/AGENTS.md`, not in the learnings — not fixed: https://github.com/jasonrr/forge/issues/940
- review commit 5ce22730 — deviation: each run gets its own result folder; only the home folders that a run needs stay on its PATH; `CLAUDE_CONFIG_DIR` is passed on; a Python in the home folder stops the scaffold; `evals/graders-checked.tsv` is gone, because no rule kept it true — not fixed: none
