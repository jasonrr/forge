---
name: debug
description: Use on any bug, test failure, or unexpected behavior, before proposing fixes — root cause first, one hypothesis at a time. The second loop entry beside /forge:brainstorm; exits into an inline fix or /forge:plan.
---

# Debug

No fix before root cause. Symptom patches come back; time pressure makes guessing tempting and guessing is slower.

## Or start a run

Go to **Starting a run** below before you investigate, only when the human asked for the cause to be found, or found and fixed, without them, or the `build-with` setting is `sandboxed`, or you were started with `--sandboxed` (then they want it found and fixed). Otherwise work on it here. When no run can start, or the answer is **Full access**, work on it here.

For **Sandboxed**: run `mktemp` and write the report to the file whose path it prints, in your own words: what is wrong, what was expected, the exact error text, how to reproduce it, and what you already ruled out. The agent that takes it is shut in and cannot read an issue or ask you, so the file must stand alone. A shell variable is gone by your next tool call, so begin the call that runs the launch with `REPORT=<that path>`. `<branch>` is `fix/<slug>`. Then pick one:

- The human wants it found and fixed, and `muster launch --help | grep -q -- --bug` exits 0: `<what it starts from>` is `--bug "$REPORT"`. Tell them first: "It finds the cause, then asks you: fix it, or leave it."
- The human wants the cause only, or that `grep` fails: `<what it starts from>` is `--brief "$REPORT" --role debugger`. Tell them first: "This run finds the cause and writes it down. It changes no file and opens no pull request. You are told where the root-cause file is. A script that reproduces the bug sits beside it: read it before you run it." When they wanted a fix and only this can run, say so and let them choose again.

## Find the cause

Read `standard.md` beside this file and follow it: reproduce, trace to the source, one hypothesis at a time. Once the initial reproduction identifies the relevant area, open `docs/learnings.md` if present. If it has a `## Subjects` heading with links into `docs/learnings/`, it is an index: use each line's description to read only the linked subjects that touch that area. If none apply, read no subject files. Otherwise, if the file is present but not an index, read it as a flat file.

**Circuit breaker:** three failed fixes means the architecture is in question, not your luck — stop and take it to the user before attempt four. Each fix revealing a new problem somewhere else is the signature.

## Before the first change

Find the cause where you are: read, run and reproduce there. Then, before the first change you mean to keep (the failing test, the fix, added handling, a learnings bullet), do this once. A debug that ends with no change skips it. `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`:** you are in the track's worktree. First check that its track is not finished: `B=$(git branch --show-current); [ -n "$B" ] && { muster status --json 2>/dev/null | jq -r --arg w "$(git rev-parse --show-toplevel)" --arg b "$B" 'if .complete == false then "incomplete" else .runs[] | select(.worktree == $w and .worktree_own == true and .branch != $b) | "finished" end' 2>/dev/null; gh pr list --head "$B" --state merged --json headRefOid -q '.[].headRefOid' 2>/dev/null | grep -qx "$(git rev-parse HEAD)" && echo finished; } | head -1`. If it prints `incomplete`, stop and tell the human the engine could not read every run; do not infer that the track is unfinished. It prints `finished` when the engine's run of this worktree is on another branch than the one checked out, or when this branch's pull request is merged and nothing was committed since; on a detached `HEAD` it prints nothing. Then this worktree is that track's, not this work's: start no new branch here (the engine keeps one run for a worktree, so work on another branch here shows on no Home row), and do **Otherwise** below. Files of this work that sit uncommitted here (a design, a plan, a scratch file you added) go with you: once the new worktree exists, `mv` each to the same path in it, leave every other change where it is, and tell the human what you left. What the first step under **Otherwise** says of the main checkout holds for this worktree: take out what you added while you looked. When it prints nothing, verify every applicable reader succeeded: rerun `muster status --json` and `gh pr list --head "$B" --state merged --json headRefOid` without suppressing stderr, and check each exit status and its JSON. If muster is not installed or `config.toml` is absent at `$MUSTER_HOME` (default `~/.muster`), the engine reader is not applicable: report that and still require a successful GitHub check. An installed, configured engine that fails is not absent. For the engine reader, the `jq` projection must also succeed, and its same JSON response must not have `complete: false`. A missing command, failed login, invalid JSON or failed projection is a failed reader, not proof that the track is unfinished. If either applicable reader fails, stop and tell the human that the track could not be checked, including the errors; do not start new work there. Only when every applicable reader succeeds and none reports a finished track, work in place, whatever the branch is called. Never make another.
- **Otherwise** make the track's worktree and move this session into it. The conversation stays here: open no space and start no agent. Each command below sets its own `ROOT`.
  - First take out of the main checkout what you put there while you looked (temporary logging, a scratch file). Take out only what you added, by hand: a change that was there before you began is the human's, so never restore a whole file (no `git checkout` or `git restore` on it) and never `git stash`.
  - `<slug>` is a short kebab-case name for the bug, at most 40 characters, and the branch is `fix/<slug>`. The branch must be new. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/fix/<slug>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/fix/<slug>` exits 2. Exit 0 from either means it is taken: use the first free `<slug>-2` to `<slug>-9`, and if all are taken, ask the human for another name. Any other exit: say so and go no further.
  - Make it, in one command (a shell variable is gone by your next tool call): `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b fix/<slug> "$WT" origin/main && echo "$WT"`. It prints the worktree path: keep it, as text, for the steps below. If it fails, say why and go no further.
  - **Move in.** With `EnterWorktree`: call it with `path` set to the value of `$WT`, never with `name` (a name makes a second worktree on a branch of its own). Without it (Codex, pi, omp): `cd` to that path, and pass it as the working directory where `cd` doesn't persist between commands.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. When that file has a `## Track` heading, do it with the worktree path. No multiplexer, or a file with no `## Track`: there is nothing to do.
  - Tell the human in one line: the worktree path and the branch.
  - The worktree is made from `origin/main`. If the bug does not reproduce there (the main checkout was ahead or had other changes), say so and ask the human before you go on. If they say to go no further, the worktree has nothing in it: move this session back to the main checkout (`ExitWorktree` with `keep`; with no such tool, or when it reports that no worktree session is active, `cd` to the main checkout), do the clearing line of your multiplexer file's `## Track` when it has that heading, then `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); git -C "$ROOT" worktree remove "<that path>" && [ -z "$(git -C "$ROOT" rev-list origin/main..fix/<slug>)" ] && git -C "$ROOT" branch --set-upstream-to=origin/main fix/<slug> >/dev/null && git -C "$ROOT" branch -d fix/<slug>` (never `--force`, never `-D`; the upstream makes `-d` check the branch against `origin/main`, not a local main that may be behind, and is set only on a branch with no commits of its own); if a step refuses or stops, leave the rest and say so.

## Fix and exit

- Small fix: failing test reproducing the bug first (watch it fail), then the fix, then the full suite. Fresh output before claiming fixed. Run the suite once with its output in a log file (`> <log> 2>&1`), then read that file. Never run the suite again only to read its result.
- Fix too big for inline (architectural, multi-file): take the diagnosis to /forge:plan — the root-cause writeup is the design input. Put the failing test's code in that writeup when you wrote one: a Sandboxed run that starts later does not see this worktree. /forge:plan makes the track's worktree itself, or works in place when you already moved into one.
- Genuinely environmental/external (rare — most "no root cause" is incomplete investigation): list what you ruled out in the fix or diagnostic writeup, whether or not you add a lesson. Add handling (retry, timeout, clear error) and logging for next time.

Follow-ups the investigation turns up become GitHub issues, not part of this fix — `gh issue create --title '[p2] <one line>' --body-file -` with a quoted `<<'EOF'` heredoc (finding text carries backticks and `$`; the title stays in single quotes with no quote characters inside) body saying what you saw and the symptom you were debugging.

- When a surprise could recur, prefer a test or refusal that prevents the repeat, then a local code comment if the next reader needs the explanation there. Only then consider a reusable learning of at most two sentences. Zero is normal.
- Build, review and debug share a limit of three new lessons per PR. Before adding one, compare all lesson bullets in the current worktree (including uncommitted changes) with those at the branch's merge base with the PR's base branch on `origin` (or `origin`'s default branch before a PR exists). Use the flat file or all subject files as applicable at each snapshot, not index links. Count current occurrences of each complete bullet text in excess of its base count, ignoring paths and headings. Moves and bullets no longer present do not add to the count; include any pre-PR debug heading as well as the PR heading. A bullet that joins two or more base bullets, all removed from the same file, does not add to the count either. If the base or count cannot be established, or there is no slot left, add nothing. The limit does not apply to evidence, regression tests, review findings or Deviations.
- If `docs/learnings.md` has a `## Subjects` heading linking into `docs/learnings/`, write in exactly one subject file named in that index, never in the index itself. Skip the lesson if no subject fits; do not create a subject. Otherwise use the flat `docs/learnings.md`, creating it with `# Learnings` only if needed. Use the project's current glossary terms and `pattern → consequence`, one bullet per line. Reuse this work's heading in that file, or start `## <slug or short label> (YYYY-MM-DD)` before a PR exists (use the branch slug on a named branch), or `## <slug> (PR #<n>, YYYY-MM-DD)` once it exists. Leave a blank line before a new heading. Commit the lesson file with an explicit path, with the fix or on its own when there is no fix commit.

After a small fix, or any other change you keep (added handling, a learnings bullet): it is on the worktree's branch, never on the default branch. Commit it, push it, open a pull request when it has none (`gh pr create --fill`), then run /forge:review-branch on it. Review-branch checks the fix, and the mode decides what happens next, up to the merge at `yolo`. Do not stop at the open pull request.

## Starting a run

Skip this section unless a step above sent you here.

**Check.** Run `muster status --json >/dev/null 2>&1`. If it does not exit 0, no run can start on this machine: say nothing about it and go on as the step that sent you here says. Only when you were started with `--sandboxed`, say in one line that nothing on this machine can start a run now, then go on in this conversation (**Full access**).

**The mode.** It says how much you decide without the human: `ask`, `auto` or `yolo`. It is the `mode` setting. A setting (`mode`, `build-with`, `build-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the first line `<name>: <value>` that `bash ../../hooks/dev-loop.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the dev-loop file on main, never this branch's own. A mode that is anything else, or nothing, is `ask`. `ask` changes nothing below.

**Ask** (use AskUserQuestion when available), in exactly these words, unless the human has already said which they want:

> Where does it work?
>
> - **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
> - **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask. Each step is tested and checked by a second agent before the next one starts.

List first, with `(default)` after its name, the answer the `build-with` setting names: `sandboxed` names **Sandboxed**. Anything else, or nothing, names **Full access**.

Ask nothing when you were started with `--sandboxed`: the human already chose **Sandboxed**. Ask nothing when the human gave `build-with` for this work, in words, as a flag or in the brief: that is their answer, `full-access` for **Full access** and `sandboxed` for **Sandboxed**. At `auto` or `yolo`, ask nothing either: take the answer listed first and say so in one line, such as: Took the answer "Full access" (the mode is auto). Or: Took the answer "Sandboxed" (the mode is auto).

**Full access:** go on as the step that sent you here says.

**Sandboxed:** run this, filling in what the step that sent you here gives:

    ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
    muster launch --cwd "$ROOT" --branch <branch> --title '<title>' <what it starts from>

- `<branch>` is new and is `feat/<slug>`, `fix/<slug>`, `chore/<slug>` or `deps/<slug>`, in lower case. `<title>` is one line with no quote characters.
- Check that the name is new before you launch: this track's own worktree may already have it checked out, and a launch on that name blocks. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` exits 2. Exit 0 from either means it is taken: use the first free `<branch>-2` to `-9`, and if all are taken, stop and ask for another title. Any other exit means stop and say so.
- Add `--issue <n>` when the work came from issue `<n>` and `muster launch --help | grep -q -- --issue` exits 0.
- Add `--agent <kind>` when you were started with `--agent <kind>` and `muster launch --help | grep -q -- --agent` exits 0.
- Add `--mode <mode>` when the launch starts from `--design`, `--plan` or `--bug`, the mode (**The mode** above) is `auto` or `yolo`, and `muster launch --help | grep -qw -- --mode` exits 0. At `auto` the run's own agent answers the questions about stuck work for the human; at `yolo` it also answers the root cause question and may merge the finished pull request. At `ask` add nothing.
- After a launch that worked, tell the human: "Run started on branch `<branch>`. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask." Then stop. Send no report line, write no `.claude/dispatch-log.md` line, open no worktree or space, and clean nothing up later: none of the dispatch contract applies to a run.
- A launch that failed prints `muster launch: <why>` and removes nothing. Tell the human what it said and offer to go on in this conversation (**Full access**) instead. Do not launch again on another branch.
- Never pass `--brief` without `--role`.
