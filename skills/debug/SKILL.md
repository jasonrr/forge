---
name: debug
description: Use on any bug, test failure, or unexpected behavior, before proposing fixes — root cause first, one hypothesis at a time. The second loop entry beside /forge:brainstorm; exits into an inline fix or /forge:plan.
---

# Debug

No fix before root cause. Symptom patches come back; time pressure makes guessing tempting and guessing is slower.

## Or hand it off

Go to **Handing off** below before you investigate, only when the human asked for the cause to be found, or found and fixed, without them, or the `build-with` setting is `handed-off`, or you were started with `--hand-off` (then they want it found and fixed). Otherwise work on it here. When nothing can be handed off, or the answer is **Full access**, work on it here.

For **Sandboxed**: run `mktemp` and write the report to the file whose path it prints, in your own words: what is wrong, what was expected, the exact error text, how to reproduce it, and what you already ruled out. The agent that takes it is shut in and cannot read an issue or ask you, so the file must stand alone. A shell variable is gone by your next tool call, so begin the call that runs the launch with `REPORT=<that path>`. `<branch>` is `fix/<slug>`. Then pick one:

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

After a small fix on a branch that is not the default branch: push it, open a pull request when it has none (`gh pr create --fill`), then run /forge:review-branch on it. Review-branch checks the fix, and the level decides what happens next, up to the merge at `yolo`. Do not stop at the open pull request.

## Handing off

Skip this section unless a step above sent you here.

**Check.** Run `muster status --json >/dev/null 2>&1` and `hermes muster status --json >/dev/null 2>&1`. If neither exits 0, nothing can be handed off on this machine: say nothing about it and go on as the step that sent you here says. Only when you were started with `--hand-off`, say in one line that nothing on this machine can take a hand-off now, then go on in this conversation (**Full access**). `<M>` is `muster` when only the first exits 0, and `hermes muster` when only the second does.

**The level.** It says how much you decide without the human: `ask`, `auto` or `yolo`. The level is the `decide` setting. A setting (`decide`, `build-with`, `builder-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the first line `<name>: <value>` that `bash ../../hooks/dev-loop.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the dev-loop file on main, never this branch's own. A level that is anything else, or nothing, is `ask`. `ask` changes nothing below.

**Ask** (use AskUserQuestion when available), in exactly these words, unless the human has already said which they want:

> Where does it work?
>
> - **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
> - **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.

List first, with `(default)` after its name, the answer the `build-with` setting names: `handed-off` names **Sandboxed**. Anything else, or nothing, names **Full access**.

Ask nothing when you were started with `--hand-off`: the human already chose **Sandboxed**. Ask nothing when the human gave `build-with` for this work, in words, as a flag or in the brief: that is their answer, `together` for **Full access** and `handed-off` for **Sandboxed**. At `auto` or `yolo`, ask nothing either: take the answer listed first and say so in one line, such as: Took the answer "Full access" (the level is auto). Or: Took the answer "Sandboxed" (the level is auto).

**Full access:** go on as the step that sent you here says.

**Sandboxed:** if both commands in the check exited 0, ask one more question first (with `--hand-off`, or at `auto` or `yolo`, do not ask it: `<M>` is `muster`): "Where should its questions reach you?", with the answers "On this machine" (`<M>` is `muster`) and "In your chat channel" (`<M>` is `hermes muster`). Then run this, filling in what the step that sent you here gives:

    ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
    OUT=$(<M> launch --cwd "$ROOT" --branch <branch> --title '<title>' <what it starts from>) &&
      printf '%s' "$OUT" | jq -r '.plan // empty, .design // empty' | while IFS= read -r p; do git -C "$ROOT" ls-files --error-unmatch -- "$p" >/dev/null 2>&1 || git -C "$ROOT" check-ignore -q -- "$p" || rm -f -- "${ROOT:?}/${p:?}"; done

- `<branch>` is new and is `feat/<slug>`, `fix/<slug>`, `chore/<slug>` or `deps/<slug>`, in lower case. `<title>` is one line with no quote characters.
- Check that the name is new before you launch: this track's own worktree may already have it checked out, and a launch on that name blocks. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` exits 2. Exit 0 from either means it is taken: use the first free `<branch>-2` to `-9`, and if all are taken, stop and ask for another title. Any other exit means stop and say so.
- Add `--issue <n>` when the work came from issue `<n>` and `<M> launch --help | grep -q -- --issue` exits 0.
- Add `--agent <kind>` when you were started with `--agent <kind>` and `<M> launch --help | grep -q -- --agent` exits 0.
- Add `--decide <level>` when the launch starts from `--design`, `--plan` or `--bug`, the level (**The level** above) is `auto` or `yolo`, and `<M> launch --help | grep -q -- --decide` exits 0. At `auto` the run's own agent answers the questions about stuck work for the human; at `yolo` it also answers the root cause question and may merge the finished pull request. At `ask` add nothing.
- The last line removes the drafts the hand-off took. The launch prints, as `plan` and `design`, the paths of the files it took, and its first commit carries each one git does not ignore. A draft left in the main checkout would block the pull that later brings the merged file back. It removes a file only when git neither tracks nor ignores it: an ignored file is not on the branch, so it stays.
- After a launch that worked, tell the human: "Handed off on branch `<branch>`. It works by itself now, and messages you when it has a question or the work is ready to look at." Then stop. Send no report line, write no `.claude/dispatch-log.md` line, open no worktree or space, and clean nothing up later: none of the dispatch contract applies to handed-off work.
- A launch that failed prints `muster launch: <why>` and removes nothing. Tell the human what it said and offer to go on in this conversation (**Full access**) instead. Do not launch again on another branch.
- Never pass `--brief` without `--role`.
