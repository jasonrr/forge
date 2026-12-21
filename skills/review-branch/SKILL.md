---
name: review-branch
description: Whole-branch adversarial review before merge — runs against the open PR (build opens it), scoped reviewers probe the live tree, findings carry verdicts and defined severities, p1s fixed in one consolidated pass pushed to the PR. Use when a feature branch is complete (after /forge:build) or before merge.
---

# Review branch

One deep pass over `merge-base..HEAD` — the open PR's diff, sized to it. A false finding costs one fix dispatch; a missed p1 ships a bug — calibrate to that asymmetry, not away from it.

**The repository's lenses.** `standard.md` picks lenses from `docs/review-lenses.md`, else from the dev-loop file. Read that second one as `bash ../../hooks/dev-loop.sh` (the path is relative to the directory this SKILL.md is in) prints it: a worktree may have no copy.

## The standard

Read `standard.md` beside this file before anything else. It holds the severities, the lens order and defaults, how many reviewers a branch review starts, the finding shape, the probing rule and the verdicts. Nothing below restates them.

## Reviewers

Dispatch one fresh subagent per lens on `sonnet`. In Claude Code's Agent tool, always pass an explicit model; other harnesses use the mapping below. Which lenses, how many, and what to say about the ones left out are in `standard.md`.
Each brief is adversarial and live-tree:

- Give the worktree path and the diff path. The diff is a map; the tree is the territory.
- Open the charter with: "Find the inputs and states that break this."
- Paste the whole of `standard.md` into the brief: its Findings and Probing sections are the reviewer's rules.
- A clean report without a probe log is incomplete. Dispatch it again.

In Codex, pi or omp, a model name (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that name, with `<kind>` = `codex`, `pi` or `omp`: `bash ../../hooks/dev-loop.sh | grep -m1 '^<kind>-models:'` (the path is relative to the directory this SKILL.md is in) prints that line, and after the colon it holds entries `<name>=<model>` separated by spaces. When the line or the name is missing, pass no model, as before.

**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. Run the reviewers as that file's `## Reviewers` says, so the human can watch (with no window too: they run hidden). No multiplexer, or a file with no `## Reviewers`: use your harness's own subagent tool (the Agent tool in Claude Code, `spawn_agent` in Codex) with the same briefs.

## Verdicts

Verify each finding to a verdict as `standard.md` defines them. Post all findings as **one** PR comment (`gh pr comment <n> --body-file -` with a quoted `<<'EOF'` heredoc — finding text carries backticks and `$`): one line per finding in the standard's shape, and — for a dropped finding — why it is wrong. For each p2/p3 you will not fix on this branch, open an issue (`gh issue create --title '[p<sev>] <one line>' --body-file -`, title in single quotes with no quote characters inside, quoted `<<'EOF'` heredoc body: the scenario and `From review of PR #<n> <url>`) and put its URL in the comment. Fix all p1s in ONE consolidated dispatch on `sonnet` — a fixer per finding costs more than the branch did — then one scoped re-review of that fix; commit and push the consolidated fix to the PR branch as follow-up commits.

## Gate

The full test suite and lint must pass in this session on this branch's change, and you must read the output. An earlier run in this session counts only when it ran the whole suite (not named tests) and you read its result; run them only when no such run passed yet. Run the suite once with its output in a log file (`> <log> 2>&1`), then read that file. Never run the suite again only to read its result. Then write the durable record, in the worktree:

1. **Learnings.** Append one `pattern → consequence` bullet per surprise the review surfaced to `docs/learnings.md`, under a dated heading for this work — `## <slug> (PR #<n>, YYYY-MM-DD)`, blank line before the heading, one bullet per line. If a heading with that `## <slug> ` prefix already exists, append under it rather than opening a second one. If the file is missing and there is something to write, create it with a `# Learnings` H1.
2. **Decisions.** Build already appended one Deviations bullet per task to `docs/decisions/YYYY-MM-DD-<slug>.md` (the one this branch adds — `git diff --name-only --diff-filter=A origin/main...HEAD -- docs/decisions` — never one named with today's date; if that lists none, the no-decisions-file rule at the end of this step applies). Add one bullet per place *this review's fixes* left the plan, in build's shape: `- review commit <hash> — deviation: <what changed and why> — not fixed: <issue urls or none>`. If the section is missing, create `## Deviations` and write `None.` when there is nothing to add; drop a lone `None.` once you add a bullet. If there is no decisions file, create it with a `# <slug>` H1 only when there is a deviation to record.
3. **Remove the plan.** It was the build's work order. The code, commits, PR and decisions file are the record, so it does not go to `main`. If `git diff --name-only --diff-filter=A origin/main...HEAD -- docs/plans` names a file (the branch's plan), `git rm` it. If it names nothing (a re-run, or a branch with no plan), skip this step. Leave every other file in `docs/plans/` alone.
4. Commit the changed and removed files with explicit paths and push to the PR branch.

Then the mode decides what happens. It is the `mode` setting. A setting (`mode`, `build-with`, `build-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the first line `<name>: <value>` that `bash ../../hooks/dev-loop.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the dev-loop file on main, never this branch's own. A mode that is anything else, or nothing, is `ask`.

- **`ask`:** present the real options — the PR is already open, so: mark it ready / merge it / leave it for the user — and wait for the user's choice.
- **`auto`:** run `gh pr ready <n>`, tell the human the pull request is ready and the merge is theirs, and stop. Dispatched, that is the `blocked` report below.
- **`yolo`:** first check all of these: the review left no p1 open and its re-review was clean; the full suite and lint passed in this session on this branch; when commits came after that run (a review fix, a merge of `main`), do not run them again here: CI covers those commits when `gh pr view <n> --json statusCheckRollup -q '.statusCheckRollup | length'` prints more than `0` (the checks of the head commit) and CI runs every test those commits touch (read the workflow under `.github/workflows/`); otherwise run the suite and lint again after the last commit; `gh pr view <n> --json statusCheckRollup -q '[.statusCheckRollup[] | select((.conclusion // .state) as $s | ["SUCCESS","NEUTRAL","SKIPPED"] | index($s) | not)] | length'` prints `0` (no check is failing or pending). While a check is pending, do not ask again in a loop: wait with `gh event listen --resource "$(gh pr view <n> --json url -q .url 2>/dev/null)" --event com.github.pull_request.check_suite.status.changed.v1 --timeout 30m`, which exits at the next check suite that completes (exit 8: no event in that time), then read the checks again, and wait again while one is pending; when `gh` has no `event listen` command, read the checks once a minute. When all hold, run `gh pr ready <n>`, then `gh pr merge <n> --squash --match-head-commit "$(git rev-parse HEAD)"`, so GitHub merges only the commit you tested. When it merged, that finishes the work: send the final `done` report below, with no `blocked` report before it. When a condition fails, or the merge does not happen for any reason (the harness refuses it, the head moved, the repository does not allow a squash), do not try another way: do as `auto` (the pull request may already be ready) and tell the human what failed.

If you were dispatched (your brief named a dispatcher: a pane, a terminal or a handle) and you end here, that is a `blocked` report, not silence — send it before you wait. Send it with the report block in your brief — the same line /forge:build uses, with its retry rule. **You own one more line:** if the user's choice then finishes the work — you merged it, or they say the branch is abandoned — send a final report the same way, `done` once the merge lands (`failed` for abandoned). Without it the dispatcher's log shows `blocked` forever and it never cleans up the space. "Mark it ready" or "leave it" does not finish the work: send nothing more. The p2/p3 follow-ups are GitHub issues now, not in your head. If there is no dev-loop file, offer /forge:setup once in the closing summary.
