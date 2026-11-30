---
name: brainstorm
description: Use before building any feature or non-trivial change — explores the problem, cuts scope, and lands an approved design in docs/decisions/ before any code is written. Triggers on "let's brainstorm", "help me think through", or ambiguous feature requests.
---

# Brainstorm

Goal: an approved design the size of the problem. No code, scaffolding, or file edits until the user approves the design.

## Process

Read `standard.md` beside this file and follow it: the questions, the approaches, the cut test, the mockups, the file's sections and who approves. Two things are this harness's own. Delegate broad scans of the code to an Explore subagent and keep the judgment here. Ask with AskUserQuestion when available.

## Output

Write the design to `docs/decisions/YYYY-MM-DD-<slug>.md` in the main checkout (today's date; `<slug>` is a short kebab-case name you will reuse for the branch). `mkdir -p docs/decisions` first. Do **not** commit it: /forge:plan moves it into the build's worktree, where build commits it as the feature's decision record. Its sections and its size are in `standard.md`. For any question deferred rather than answered, open an issue (title in single quotes with no quote characters inside):
```bash
gh issue create --title '[p3] <question, one line>' --body-file - <<'EOF'
Deferred from design docs/decisions/<file>.
EOF
```

Once the human has approved the design, offer /forge:plan. If this repo has no dev-loop file (`.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md`), also offer /forge:setup once — one line, not a pitch.
