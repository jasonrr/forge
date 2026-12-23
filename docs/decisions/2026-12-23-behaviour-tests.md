# Behaviour tests for the loop, and a trial of plan review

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

## Deviations

- T1 commit 7ec9b960 — deviation: none — not fixed: none
- T2 commit b9c91e2a — deviation: #424 in place of #285, which has no design file; the three easy tasks are controls, because their designs give the right answer — not fixed: none
- T3 commit cf09163a — deviation: none; first real task duplicate-tests: fixed, 12 min, $2.31 — not fixed: none
