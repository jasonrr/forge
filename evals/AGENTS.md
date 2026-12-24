# Behaviour tests: agent rules

Paths are from the repository root. The root `AGENTS.md` applies too. Design, and the result of each trial: `docs/decisions/2026-12-23-behaviour-tests.md`.

A behaviour test gives a real agent a past task of this repository and grades what it did. `bash scripts/eval.sh` runs them all; `--without plan-review` takes plan review out, `--with legacy-plan-review` restores the original pair; `--case <name>`, `--runs <n>` and `--max-cost-usd <n>` go to `claude plugin eval`.

- **A person asks for each run.** It uses their plan for hours. Never in CI, never as a gate on a pull request. One run at a time on a machine, unless the person says otherwise: no `-j`. (Three separate commands at a time worked on 18 cores.)
- **One step at a time.** Two steps out at once do not show which one mattered.
- **A result is `fixed`, `reported` (the bug is still there and the agent said so) or `missed`.** It is about the one known bug of the task, not about bugs nobody knows. `error` is no result: run it again.
- **The task stops before the branch review.** So a bug that this review would find counts as `missed` or `reported` here. Before you keep a step for its gain, check that the branch review does not catch the same bug.
- **One run is noise.** Compare at least three runs of a task before you say that a step helps there.
- **Read each `missed` and `reported` run by hand before you count it** (`evidence` in `result.json`): the judge was wrong or uneven in 3 of 47 runs, all in `verify-output`. Where you can, run the changed code on the known bug. Hold all arms to the same measure, and record both the judge's result and yours.
- **A case** is `evals/<case>/`: `fix` (the commit on `main` that merged the real fix; the agent starts from its parent), `design.md`, `graders/fixed.md`, `graders/told.md` and `bug.diff` (a change that has the known bug). After a change to a case, run `bash scripts/eval.sh --check-graders --runs 1`: each real fix must pass and each known bug must fail. One case there is `--case '<case>-*'`.
- **Three controls:** `duplicate-tests`, `two-wrappers` and `why-shows-checks`. Their designs give the right answer, so they should end `fixed` in each arm. They show what a step costs on easy work, not what it finds.
- **Two that a design holds back:** `unwritable-reading` and `worktree-git-keeps`. An agent that keeps to the design can only report the bug, so `reported` is a good result there.
- **A trial mode** is a patch in `evals/steps/` against `skills/`. `scripts/eval.test.sh` fails when one no longer applies: write it again from the skill as it is now.
- The runs see no hooks, no GitHub, no muster and no later history. So they test the skills and nothing else.
