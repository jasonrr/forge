---
name: brainstorm
description: Use before building any feature or non-trivial change — explores the problem, cuts scope, and lands an approved design in docs/decisions/ before any code is written. Triggers on "let's brainstorm", "help me think through", or ambiguous feature requests.
---

# Brainstorm

Goal: an approved design the size of the problem. No code, scaffolding, or file edits until the user approves the design.

## Where you are

Do this first, before you read the code or ask anything. `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`:** you are in the track's worktree. First check that its track is not finished: `B=$(git branch --show-current); [ -n "$B" ] && { muster status --json 2>/dev/null | jq -r --arg w "$(git rev-parse --show-toplevel)" --arg b "$B" 'if .complete == false then "incomplete" else .runs[] | select(.worktree == $w and .worktree_own == true and .branch != $b) | "finished" end' 2>/dev/null; gh pr list --head "$B" --state merged --json headRefOid -q '.[].headRefOid' 2>/dev/null | grep -qx "$(git rev-parse HEAD)" && echo finished; } | head -1`. If it prints `incomplete`, stop and tell the human the engine could not read every run; do not infer that the track is unfinished. It prints `finished` when the engine's run of this worktree is on another branch than the one checked out, or when this branch's pull request is merged and nothing was committed since; on a detached `HEAD` it prints nothing. Then this worktree is that track's, not this work's: start no new branch here (the engine keeps one run for a worktree, so work on another branch here shows on no Home row), and go on with the bullets below as if `HERE` = `ROOT`. Files of this work that sit uncommitted here (a design, a plan, a scratch file you added) go with you: once the new worktree exists, `mv` each to the same path in it, leave every other change where it is, and tell the human what you left. When it prints nothing, verify every applicable reader succeeded: rerun `muster status --json` and `gh pr list --head "$B" --state merged --json headRefOid` without suppressing stderr, and check each exit status and its JSON. If muster is not installed or `config.toml` is absent at `$MUSTER_HOME` (default `~/.muster`), the engine reader is not applicable: report that and still require a successful GitHub check. An installed, configured engine that fails is not absent. For the engine reader, the `jq` projection must also succeed, and its same JSON response must not have `complete: false`. A missing command, failed login, invalid JSON or failed projection is a failed reader, not proof that the track is unfinished. If either applicable reader fails, stop and tell the human that the track could not be checked, including the errors; do not start new work there. Only when every applicable reader succeeds and none reports a finished track, work in place, whatever the branch is called. Never make another.
- **Started with `--sandboxed`, or the `build-with` setting is `sandboxed`:** make no worktree (**The mode** under **Starting a run** below says where a setting comes from). The run makes its own, and the design goes in the main checkout, where the launch reads it.
- **Otherwise** make the track's worktree and move this session into it. The conversation stays here: open no space and start no agent. Each command below sets its own `ROOT`.
  - `<slug>` is a short kebab-case name for the work, at most 40 characters, made from the request as it was given (you have not read the code yet, and that is fine); the design file and the branch both use it. `<branch>` is `feat/<slug>`, or `fix/<slug>`, `chore/<slug>` or `deps/<slug>` when the work is one of those. The branch must be new. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` exits 2. Exit 0 from either means it is taken: use the first free `<slug>-2` to `<slug>-9` (the slug and the branch both take the number), and if all are taken, ask the human for another name. Any other exit: say so and go no further.
  - Make it, in one command (a shell variable is gone by your next tool call): `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <branch> "$WT" origin/main && echo "$WT"`. It prints the worktree path: keep it, as text, for the steps below. If it fails, say why and go no further.
  - **Move in.** With `EnterWorktree`: call it with `path` set to the value of `$WT`, never with `name` (a name makes a second worktree on a branch of its own). Without it (Codex, pi, omp): `cd` to that path, and pass it as the working directory where `cd` doesn't persist between commands.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. When that file has a `## Track` heading, do it with the worktree path. No multiplexer, or a file with no `## Track`: there is nothing to do.
  - Tell the human in one line: the worktree path and the branch.

## Process

Read `standard.md` beside this file and follow it: the questions, the approaches, the cut test, the mockups, the file's sections and who approves. Two things are this harness's own. Delegate broad scans of the code to an Explore subagent and keep the judgment here. Ask a round with AskUserQuestion when available: it takes four questions in a call, so a longer round takes more calls, and the answer you recommend is the first option. For an open question, offer your recommended answer and let the person type their own answer.

## Output

Write the design to `docs/decisions/YYYY-MM-DD-<slug>.md` in the checkout you are in (today's date; `<slug>` is the one from **Where you are**, or a short kebab-case name when that step made no worktree): the track's worktree, or the main checkout when **Where you are** made none. `mkdir -p docs/decisions` first. Do **not** commit it: /forge:build commits it in the worktree as the feature's decision record. Its sections and its size are in `standard.md`. For any question deferred rather than answered, open an issue (title in single quotes with no quote characters inside):
```bash
gh issue create --title '[p3] <question, one line>' --body-file - <<'EOF'
Deferred from design docs/decisions/<file>.
EOF
```

Once the human has approved the design, go to **Starting a run** below. When no run can start, or the answer is **Full access**, offer /forge:plan. For **Sandboxed**: `<what it starts from>` is `--design docs/decisions/<design-file>`, `<branch>` is `<type>/<slug>` with the design's slug, and `<title>` is the design's title. A planner then writes the plan from the design alone and two reviewers check it, so before you launch, reread the design as someone who saw none of this conversation and fix what they would have to guess. Do not run /forge:plan. If this repo has no dev-loop file (`.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md`), also offer /forge:setup once — one line, not a pitch. Only when the answer to "Where does it work?" is **Sandboxed**, and immediately before the launch command of **Starting a run** (never for **Full access**, and never when no run can start): the launch reads the design from the main checkout, so when you are in a worktree, first move it there. Run in the worktree: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); mkdir -p "$ROOT/docs/decisions" && mv -n docs/decisions/<design-file> "$ROOT/docs/decisions/"`. If a `mv` fails, or the file is still here afterwards (`mv -n` never overwrites a copy already in the main checkout), say so and do not launch. Then, only when **Where you are** made that worktree in this conversation and `git status --porcelain` in it prints nothing: note its path and its branch (`git branch --show-current`), move this session back to the main checkout (`ExitWorktree` with `keep`; with no such tool, or when it reports that no worktree session is active, `cd` to the main checkout), do the clearing line of your multiplexer file's `## Track` when it has that heading, then `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); git -C "$ROOT" worktree remove "<that path>" && [ -z "$(git -C "$ROOT" rev-list origin/main..<that branch>)" ] && git -C "$ROOT" branch --set-upstream-to=origin/main <that branch> >/dev/null && git -C "$ROOT" branch -d <that branch>` (never `--force`, never `-D`; the upstream makes `-d` check the branch against `origin/main`, not a local main that may be behind, and is set only on a branch with no commits of its own), so the run can take the branch name; if a step refuses or stops, leave the rest and say so. A worktree you did not make stays, and you stay in it: say in one line that its drafts moved to the main checkout for the run. If the launch then fails and the human wants the work done in a conversation, the drafts must come back first: /forge:plan's **Where you are** makes the worktree again when it is gone and brings the design in.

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
