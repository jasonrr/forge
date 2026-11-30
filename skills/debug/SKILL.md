---
name: debug
description: Use on any bug, test failure, or unexpected behavior, before proposing fixes — root cause first, one hypothesis at a time. The second loop entry beside /forge:brainstorm; exits into an inline fix or /forge:plan.
---

# Debug

No fix before root cause. Symptom patches come back; time pressure makes guessing tempting and guessing is slower.

## Or hand it off

Go to **Handing off** below before you investigate, only when the human asked for the cause to be found, or found and fixed, without them, or the dev-loop file says `build-with: handed-off`. Otherwise work on it here. When nothing can be handed off, or the answer is **Work on it together**, work on it here.

For **Hand it off**: run `mktemp` and write the report to the file whose path it prints, in your own words: what is wrong, what was expected, the exact error text, how to reproduce it, and what you already ruled out. The agent that takes it is shut in and cannot read an issue or ask you, so the file must stand alone. A shell variable is gone by your next tool call, so begin the call that runs the launch with `REPORT=<that path>`. `<branch>` is `fix/<slug>`. Then pick one:

- The human wants it found and fixed, and `<M> launch --help | grep -q -- --bug` exits 0: `<what it starts from>` is `--bug "$REPORT"`. Tell them first: "It finds the cause, then asks you: fix it, or leave it."
- The human wants the cause only, or that `grep` fails: `<what it starts from>` is `--brief "$REPORT" --role debugger`. Tell them first: "This hand-off finds the cause and writes it down. It changes no file and opens no pull request. You are told where the root-cause file is. A script that reproduces the bug sits beside it: read it before you run it." When they wanted a fix and only this can be handed off, say so and let them choose again.

## Find the cause

Read `standard.md` beside this file and follow it: reproduce, trace to the source, one hypothesis at a time.

**Circuit breaker:** three failed fixes means the architecture is in question, not your luck — stop and take it to the user before attempt four. Each fix revealing a new problem somewhere else is the signature.

## Fix and exit

- Small fix: failing test reproducing the bug first (watch it fail), then the fix, then the full suite. Fresh output before claiming fixed.
- Fix too big for inline (architectural, multi-file): take the diagnosis to /forge:plan — the root-cause writeup is the design input.
- Genuinely environmental/external (rare — most "no root cause" is incomplete investigation): list what you ruled out in the learnings bullet below, add handling (retry, timeout, clear error) and logging for next time.

Follow-ups the investigation turns up become GitHub issues, not part of this fix — `gh issue create --title '[p2] <one line>' --body-file -` with a quoted `<<'EOF'` heredoc (finding text carries backticks and `$`; the title stays in single quotes with no quote characters inside) body saying what you saw and the symptom you were debugging. When the root cause would surprise the next session, append one `pattern → consequence` bullet to `docs/learnings.md`, under a dated heading — `## <slug or short label> (YYYY-MM-DD)`, blank line before the heading, one bullet per line. If a heading with that `## <slug or short label> ` prefix already exists, append under it rather than opening a second one. If the file is missing, create it with a `# Learnings` H1. Commit it with the fix, or on its own when there is no fix commit.

## Handing off

Skip this section unless a step above sent you here.

**Check.** Nothing can be handed off from a worktree, because a hand-off needs a new branch and a worktree already holds one for its track. When `git rev-parse --show-toplevel` and `dirname "$(git rev-parse --path-format=absolute --git-common-dir)"` print different paths, run nothing else here: say nothing about handing off and go on as the step that sent you here says. In the main checkout, run `muster status --json >/dev/null 2>&1` and `hermes muster status --json >/dev/null 2>&1`. If neither exits 0, nothing can be handed off on this machine: say nothing about it and go on as the step that sent you here says. `<M>` is `muster` when only the first exits 0, and `hermes muster` when only the second does.

**Ask** (use AskUserQuestion when available), in exactly these words, unless the human has already said which they want:

> How do you want to hand this over?
>
> - **Work on it together.** It works in the conversation you are in. You see what it does and it asks you as it goes. If you stop, it stops.
> - **Hand it off.** It works by itself and carries on when you leave. It messages you when it has a question and when the work is ready to look at. It is shut in with a copy of the code and nothing else: it cannot go online and cannot send anything out. Each step is tested and checked by a second agent before the next one starts.

List first, with `(default)` after its name, the answer the dev-loop file names: `grep '^build-with:'` in `.claude/dev-loop.md` (or the older `.claude/tally-dev-loop.md` when only that exists) prints `build-with: together` or `build-with: handed-off`. No such line means `together`.

**Work on it together:** go on as the step that sent you here says.

**Hand it off:** if both commands in the check exited 0, ask one more question first: "Where should its questions reach you?", with the answers "On this machine" (`<M>` is `muster`) and "In your chat channel" (`<M>` is `hermes muster`). Then run this, filling in what the step that sent you here gives:

    ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
    OUT=$(<M> launch --cwd "$ROOT" --branch <branch> --title '<title>' <what it starts from>) &&
      printf '%s' "$OUT" | jq -r '.plan // empty, .design // empty' | while IFS= read -r p; do git -C "$ROOT" ls-files --error-unmatch -- "$p" >/dev/null 2>&1 || rm -f -- "$ROOT/$p"; done

- `<branch>` is new and is `feat/<slug>`, `fix/<slug>`, `chore/<slug>` or `deps/<slug>`, in lower case. `<title>` is one line with no quote characters.
- Add `--issue <n>` when the work came from issue `<n>` and `<M> launch --help | grep -q -- --issue` exits 0.
- The last line removes the drafts the hand-off took. The launch prints, as `plan` and `design`, the paths its first commit carries, and a draft left in the main checkout would block the pull that later brings the merged file back. It removes a file only when git does not track it.
- After a launch that worked, tell the human: "Handed off on branch `<branch>`. It works by itself now, and messages you when it has a question or the work is ready to look at." Then stop. Send no report line, write no `.claude/dispatch-log.md` line, open no worktree or space, and clean nothing up later: none of the dispatch contract applies to handed-off work.
- A launch that failed prints `muster launch: <why>` and removes nothing. Tell the human what it said and offer to work on it together. Do not launch again on another branch.
- Never pass `--brief` without `--role`.
