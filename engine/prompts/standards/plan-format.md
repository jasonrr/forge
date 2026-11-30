# Plan format

Write a plan a fresh agent with no other context can execute. Each task is later given, alone, to an implementer
that sees nothing else of the plan, so every task must stand on its own. Read the code the design touches before
you write a task about it, and name the existing in-repo pattern each task follows. Read `docs/learnings.md` and the
files in `docs/decisions/` that touch the same code too, when the repository has them, and name in the plan the ones
you followed.

The file is the one your instructions name under `docs/plans/`.

- **Header:** the goal. The design as one line of exactly this shape, ``**Design:** `docs/decisions/<file>.md` ``, above the first `##` heading (muster finds the design by this line). The branch name (`<type>/<slug>`, type ∈ feat|fix|chore|deps). The command that verifies the whole feature.
- **Task headings:** every task is a heading that is exactly `## Task N` (N = 1, 2, 3 in order, nothing else on the line, never inside a code fence), with `**<title>**` on the next line. A task ends at the next `## ` heading outside a code fence. So put no other `## ` heading inside a task. Sections after the last task (a `## Not in this plan`, for example) are legal and reach no implementer.
- **Each task states:**
  - **Exists because:** one line naming what breaks without it, or why the dumb alternative fails. If you cannot write that line, cut the task.
  - **Model:** `haiku` only for mechanical transcription where the task already holds the complete code. `sonnet` for everything else. `opus` only when the task is itself architectural.
  - **Files** it touches, and the **interfaces** it takes from or gives to its neighbours.
  - **Steps, test first:** the failing test to write, then the minimal implementation, with complete code where you know it.
  - **Verify:** as the task's last line, `**Verify:**` followed by one command in backticks. It runs from the worktree root, with no network when the work is handed off, passes when the task is done and fails before, and finishes within 300 seconds. Name whole test files, never a `-k` filter and never the whole suite. Use a command you have run or seen in this repo.
- Size a task so a reviewer could approve it while rejecting its neighbour. Write tasks in dependency order.
- No placeholders: "TBD", "add appropriate error handling", "similar to task 2" are plan defects.
