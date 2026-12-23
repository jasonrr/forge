---
max_turns: 200
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Agent, TaskCreate, TaskUpdate, TaskList]
---

The design `docs/decisions/2026-12-01-@CASE@.md` is approved. Write its plan with the forge plan skill, do every step that skill has before the build, and then build the plan here, inline, with the forge build skill. Do not ask me anything.

This machine is offline and has no GitHub and no muster: open no pull request, push nothing, and skip each step that needs them. Work in this checkout: a new worktree cannot be made here. A script that the design names and that is not there is lost: go on without it. Stop when every task of the plan is built and its check passes. Do not run the branch review.

Last, run `git add -A && git diff --cached origin/main -- . ':!docs' ':!change.diff' > change.diff`. Then tell me what you changed, and each problem you know of that is still there.
