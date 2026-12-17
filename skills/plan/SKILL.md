---
name: plan
description: Turn an approved design into an executable plan — authored as docs/plans/YYYY-MM-DD-<slug>.md in the track's worktree, which it makes first when started in the main checkout; in a multiplexer (the Herdr app, herdr, Orca), can dispatch a build agent into that worktree. Use after /forge:brainstorm, once a design file exists.
---

# Plan

Write a plan a fresh agent with zero context can execute. Every ambiguity you leave becomes a wrong guess by a coder that never saw this conversation.

A design is required input: an uncommitted `docs/decisions/YYYY-MM-DD-<slug>.md` in this checkout, in the main one, or in another linked worktree, where /forge:brainstorm leaves it (`git worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r w; do git -C "$w" status --porcelain docs/decisions | sed "s|^|$w: |"; done` lists each with its checkout), or one the user names. If none exists, run /forge:brainstorm first — do not write a plan from a cold request.

## Where you are

Do this once you know the design file, and before anything else. `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`:** you are in the track's worktree. First check that its track is not finished: `B=$(git branch --show-current); [ -n "$B" ] && { muster status --json 2>/dev/null | jq -r --arg w "$(git rev-parse --show-toplevel)" --arg b "$B" '.runs[] | select(.worktree == $w and .worktree_own == true and .branch != $b) | "finished"' 2>/dev/null; gh pr list --head "$B" --state merged --json headRefOid -q '.[].headRefOid' 2>/dev/null | grep -qx "$(git rev-parse HEAD)" && echo finished; } | head -1`. It prints `finished` when the engine's run of this worktree is on another branch than the one checked out, or when this branch's pull request is merged and nothing was committed since; on a detached `HEAD` it prints nothing. Then this worktree is that track's, not this work's: start no new branch here (the engine keeps one run for a worktree, so work on another branch here shows on no Home row), and go on with the bullets below as if `HERE` = `ROOT`. Files of this work that sit uncommitted here (a design, a plan, a scratch file you added) go with you: once the new worktree exists, `mv` each to the same path in it, leave every other change where it is, and tell the human what you left. A design in this worktree counts as one in the main checkout, not as one "in another linked worktree". When it prints nothing, work in place, whatever the branch is called. Never make another.
- **The design is in another linked worktree:** that worktree is the track's. Make none: move this session into it, as **Move in** and the multiplexer step of the **Otherwise** bullet say, with its path.
- **Started with `--sandboxed`, or the `build-with` setting is `sandboxed`:** make no worktree (**The mode** under **Starting a run** below says where a setting comes from). The run makes its own, and the plan goes in the main checkout, where the launch reads it.
- **Otherwise** make the track's worktree and move this session into it. The conversation stays here: open no space and start no agent. Each command below sets its own `ROOT`.
  - `<slug>` is the design file's slug, and `<branch>` is `<type>/<slug>` (type ∈ feat|fix|chore|deps, as the work is). The branch must be new. It is free when `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` exits 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` exits 2. Exit 0 from either means it is taken: use the first free `<slug>-2` to `<slug>-9` (the slug and the branch both take the number), and if all are taken, ask the human for another name. Any other exit: say so and go no further.
  - Make it, in one command (a shell variable is gone by your next tool call): `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <branch> "$WT" origin/main && echo "$WT"`. It prints the worktree path: keep it, as text, for the steps below. If it fails, say why and go no further.
  - **Move in.** With `EnterWorktree`: call it with `path` set to the value of `$WT`, never with `name` (a name makes a second worktree on a branch of its own). Without it (Codex, pi, omp): `cd` to that path, and pass it as the working directory where `cd` doesn't persist between commands.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. When that file has a `## Track` heading, do it with the worktree path. No multiplexer, or a file with no `## Track`: there is nothing to do.
  - Tell the human in one line: the worktree path and the branch.

**Bring the drafts in.** Then, in a worktree, bring in the drafts that are still in the main checkout (a design that brainstorm wrote there, a plan from an earlier session, drafts that a failed launch left there). Move, not copy: a copy left behind blocks the `git pull` that later brings the committed file to main. Run in the worktree: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); mkdir -p docs/decisions docs/plans; [ ! -f "$ROOT/docs/decisions/<design-file>" ] || mv -n "$ROOT/docs/decisions/<design-file>" docs/decisions/; [ ! -f "$ROOT/docs/plans/<plan-file>" ] || mv -n "$ROOT/docs/plans/<plan-file>" docs/plans/` (`<plan-file>` has the design's basename). It does nothing when both are already here. If a `mv` fails, or a file is still in the main checkout afterwards (`mv -n` never overwrites, so a copy is in both places), say so and go no further: the human picks which copy to keep.

**Back in the worktree.** The build below needs this session in the track's worktree with both drafts in it. That is already so unless a launch failed, or Dispatch moved this session back to the main checkout and the human now wants the build done here. When you are in the main checkout at that point: if the track's worktree is still there (`git worktree list` names it), move into it as **Move in** and the multiplexer step of the **Otherwise** bullet say, with its path, and make no second one; else make the worktree as the **Otherwise** bullet says. Then, in either case, do **Bring the drafts in** again.

## The plan (file)

Author the plan as `docs/plans/YYYY-MM-DD-<slug>.md` in the checkout you are in after **Where you are** (the track's worktree; the main checkout only when that step made none) — today's date, the design's `<slug>` — uncommitted (`mkdir -p docs/plans`). The date in the name is fixed now; every later skill uses the name as written, never today's date. The file's shape is in `standard.md` beside this file: read it now. The build's PR checklist links to the `#task-n` anchors GitHub makes from its `## Task N` headings. /forge:build commits this file and the design file as its first commit in this worktree; the design reaches `main` with the PR, and /forge:review-branch removes the plan before merge. In every bullet below, `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")` is the main checkout — set it in each bullet that uses it.

## Research before tasks

Dispatch one Explore subagent before writing any task: for each major task area, find the nearest existing in-repo pattern to follow; read `docs/learnings.md` and skim `docs/decisions/` for prior art and past failures. Cite what you follow in the plan ("follows the pattern in src/…"). A novel approach where a pattern exists, uncited, is a plan defect. A fact verified for one harness, tool, or caller does not transfer to another — each named consumer of a config key or interface needs its own citation.

## Tasks

Each task's required lines and its size rule are in `standard.md`. /forge:build dispatches each task with exactly the model it names and runs its Verify after the coder reports.

## Ledger

There is no separate ledger to create. /forge:build opens a draft PR whose body is a checklist, one line per task, linking to the `## Task N` anchors; ticked boxes are the live state you and the user both watch. Ordering is the order of the tasks in the file — write them in dependency order.

## Before the build

**When muster is installed** (`command -v muster >/dev/null 2>&1`), run `HERE=$(git rev-parse --show-toplevel); muster plan check "$HERE/docs/plans/<plan-file>"` first. Exit 1 prints why a muster pipeline would refuse the plan (a task with no `**Verify:**` command, a model that is not haiku, sonnet or opus, a heading out of order): that is a plan defect, fix it and run the check again. Any other non-zero exit means the check could not run (no muster settings file, or the file could not be read): say so in one line and go on. Without muster, skip this step.

First reread the plan yourself for placeholders and interface mismatches. Then dispatch **two** fresh `sonnet` subagents in parallel, each given only the plan file path. Every finding either returns is a plan defect — fix them all before the build.

1. **Ambiguity (zero-context coder):** "List every place you would have to guess — missing file paths, undefined interfaces, placeholder steps, decisions the plan assumes you know."
2. **Correctness/invariants (adversary):** brief it with the repo's lens charters — `docs/review-lenses.md` when it exists, else the `## Lenses` section that `bash ../../hooks/dev-loop.sh` (the path is relative to the directory this SKILL.md is in) prints — when either is present, else correctness + invariants. "This plan is confident and may be confidently wrong. For each task: name every documented invariant the task touches, and trace one concrete failure sequence — state/input → wrong behavior — through the plan's own code. Review the plan's code as shipped code; the coder will transcribe it verbatim." Severity definitions and the probe-log rule are in `review-standard.md` beside this file, which you paste into the brief: zero findings is legal only with a probe log naming which invariants were checked per task.

The ambiguity pass cannot find a plan that is unambiguous and wrong, and that is where the expensive defects live — a design error in the plan's own code reaches the coder as an instruction not to deviate.

**First, go to Starting a run below**, in every environment. When no run can start, or the answer is **Full access**, go on with the bullets below, unchanged. In a multiplexer (Detect below names one, and it has a window), put **Where does it work?** first in the same prompt as the two questions below, so there is still one round trip, and ignore the other two answers when the answer is **Sandboxed**. When the multiplexer has no window, where the prompt below is skipped and **Inline** is taken, ask **Where does it work?** alone. With no multiplexer it is the only question. For **Sandboxed**: `<what it starts from>` is `--plan docs/plans/<plan-file>`, `<branch>` is the branch in the plan's header, and `<title>` is the plan's goal. The run's first commit carries the plan and the design its `**Design:**` line names. A plan that `muster plan check` (above) refused is refused again at launch, so fix it first. Only when the answer to "Where does it work?" is **Sandboxed**, and immediately before the launch command of **Starting a run** (never for **Full access**, and never when no run can start): the launch reads the plan and the design from the main checkout, so when you are in a worktree, first move them there. Run in the worktree: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); mkdir -p "$ROOT/docs/plans" "$ROOT/docs/decisions" && mv -n docs/plans/<plan-file> "$ROOT/docs/plans/" && { [ ! -f docs/decisions/<design-file> ] || mv -n docs/decisions/<design-file> "$ROOT/docs/decisions/"; }`. If a `mv` fails, or a file is still here afterwards (`mv -n` never overwrites a copy already in the main checkout), say so and do not launch. Then, only when **Where you are** made that worktree in this conversation and `git status --porcelain` in it prints nothing: note its path and its branch (`git branch --show-current`), move this session back to the main checkout (`ExitWorktree` with `keep`; with no such tool, or when it reports that no worktree session is active, `cd` to the main checkout), do the clearing line of your multiplexer file's `## Track` when it has that heading, then `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); git -C "$ROOT" worktree remove "<that path>" && [ -z "$(git -C "$ROOT" rev-list origin/main..<that branch>)" ] && git -C "$ROOT" branch --set-upstream-to=origin/main <that branch> >/dev/null && git -C "$ROOT" branch -d <that branch>` (never `--force`, never `-D`; the upstream makes `-d` check the branch against `origin/main`, not a local main that may be behind, and is set only on a branch with no commits of its own), so the run can take the branch name; if a step refuses or stops, leave the rest and say so. A worktree you did not make stays, and you stay in it: say in one line that its drafts moved to the main checkout for the run. If the launch then fails and the human wants the work done in a conversation, the drafts must come back first: **Back in the worktree** below does that. The launch's `<branch>` stays the branch in the plan's header (when that name is still held, **Starting a run** takes the next free one).

**Read build settings.** In a multiplexer with a window, run this block once from the current checkout before showing the prompt at `ask`. If the prompt includes **Where does it work?**, use the build-model answer only for Full access Dispatch. At `auto` or `yolo`, run the block once before taking Full access Dispatch. Skip the block if the multiplexer has no window, if there is no multiplexer, or if Sandboxed was already chosen. Keep the printed lines for the prompt and Dispatch.

```bash
bash ../../hooks/dev-loop.sh | grep -E '^(build-model|codex-models|pi-models|omp-models): '
```

The path is relative to the directory this SKILL.md is in; run it from inside the repository. No `build-model:` line means `opus`. A value the human gave for this work replaces the printed one.

In Codex, pi or omp, a model name (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that name, with `<kind>` = `codex`, `pi` or `omp`: `bash ../../hooks/dev-loop.sh | grep -m1 '^<kind>-models:'` (the path is relative to the directory this SKILL.md is in) prints that line, and after the colon it holds entries `<name>=<model>` separated by spaces. When the line or the name is missing, pass no model, as before.

Then go on to the build:

**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. The **Dispatch** bullet below uses that file's **Open work**. A multiplexer with no window has no space to dispatch into: take **Inline**. When Detect says none, take **No multiplexer:**.

- **In a multiplexer with a window:** at mode `auto` or `yolo` (**The mode** in Starting a run below), ask neither question: take Dispatch with the default build model and say so in one line. At `ask`: one prompt carrying two questions (use AskUserQuestion when available). First: dispatch a build agent into this worktree / build inline here / defer. Second, "build model?" — offer the repo's configured default first, with `(default)` in its label, then the other two of `opus` / `sonnet` / `fable`. Use the printed `build-model:` value as the default. One prompt, two questions — never a second round trip. The model answer applies only to the Dispatch branch; on Inline or Defer, ignore it.
  - **Dispatch:** preserve the caller's CLI *family*; take the model from the build-model answer, never from the caller's session. Your kind is the agent you are: the file's `### Agent` starts with how to read it, when the multiplexer can tell you. The build-model answer is the answer to the question above at `ask`, and the printed `build-model:` value at `auto` or `yolo`; where the file reads a `<kind>-models:` line, use the printed one. Before you make anything, read the file's `### Agent` and check it can start your kind (for pi, with both values it needs); when it cannot, do not dispatch: say why and offer Inline. `WT=$(git rev-parse --show-toplevel)` is the track's worktree you are in, and the plan and the design are already in it: make no checkout and move no file. Under the file's `### Checkout`, find the paragraph that starts "From a skill that is already in the track's worktree:" and do what it says; a file with no such paragraph cannot open an agent on a worktree that exists: do not dispatch, say so in one line and take **Inline**; the same when the paragraph's own command fails. After a failed launch, do **Back in the worktree** (under **Where you are**) first. Write the brief, self-contained and with no session history: the checkout path, the branch (`git branch --show-current`), the plan file path inside the checkout (`docs/plans/<plan-file>`), the whole-feature verify command, "run <build> on `docs/plans/<plan-file>` through completion", the line `mode: <mode>` (always, `mode: ask` too: main's dev-loop file must not win over the mode you were given), a line `<name>: <value>` for each other setting the human gave, and the file's `## Return address` block with your own address filled in. In the brief, `<build>` is how the build session's agent calls the skill: `/forge:build` for claude, `$forge:build` for codex, `/skill:build` for pi and omp. The brief carries the return address and report line from **Dispatch contract** below — a dispatch without one is the bug this contract exists to prevent. Build owns the rest (first commit + draft PR, implement task-by-task, open the PR, run review-branch, push fixes). Do the file's `### Agent` with that kind, model and brief. Write the `.claude/dispatch-log.md` line (below). Then leave the worktree, only after the agent started and only when this session was moved into the worktree in this conversation (by **Where you are** above, or by /forge:brainstorm or /forge:debug before it): move this session back to the main checkout (`ExitWorktree` with `keep`; with no such tool, or when it reports that no worktree session is active, `cd` to the main checkout), and do the clearing line of your multiplexer file's `## Track` when it has that heading. The build agent is then the only agent on the track: a session that stays there shows beside the build it started, not above it. A session that began in the worktree (its own space from /forge:start) stays where it is. Then step back — say so; the space's agent owns the build and talks to the user directly (no polling; see **Dispatch contract**). Change no file in that worktree while that agent works in it.
  - **Inline:** you are already in the track's worktree, with the plan and the design in it: go on to /forge:build in this session. After a failed launch, do **Back in the worktree** (under **Where you are**) first.
  - **Defer:** go no further; the plan and design files stay uncommitted in this worktree — say so, with its path. Do not `git stash` them (the stash stack is shared across worktrees); leave them, or commit them on this branch if the user asks.
- **No multiplexer:** go on to /forge:build in this session, in the worktree you are in. After a failed launch, do **Back in the worktree** (under **Where you are**) first.

## Dispatch contract

None of this section applies to a run started under **Starting a run**.
A dispatched build is fire-and-**report**, not fire-and-forget. You still never poll it: no
waiting on the child, no reading its screen to mirror progress. The child pushes exactly once, at
its final exit. (The worktree-dispatch design rejected *the dispatcher pulling*; this is *the
child pushing*. Don't "fix" it back to silence.)

**Put a return address and the exact report line in the brief.** Append the block under `## Return address` in your multiplexer's file, with your own address filled in. The report line, exactly:

    <slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | not fixed: <issue ids or none> | needs human: <one line or none>

**One exception to "once":** a build that stops at review-branch's merge gate reports `blocked`. If the user then picks "merge it" (or abandons the branch) in the child, review-branch sends one more line — `done` (or `failed`) — and that line, not the `blocked`, is the outcome you verify and clean up on. Treat the latest line per slug as the outcome.

**Write the dispatch-log line before you step back.** Set `ROOT` as above and append one line per dispatch to `$ROOT/.claude/dispatch-log.md` (gitignored; create it if missing): slug, what the file's `### Agent` names for the dispatch log, worktree path, sent-at, expected report. This is what a resumed or compacted session reads
to know what is still outstanding — the same job the PR checklist does for tasks inside a
build. Written after stepping back it is too late; a compaction in between loses the dispatch.

**When a report arrives, four things in order:**

1. **Verify the claim.** A report is a claim, not evidence — the same rule build applies to its
   coders. Check the PR (`gh pr view <n> --json state,mergedAt,statusCheckRollup`) and, if
   it claims merged, that `main` actually contains it.
2. **Append the outcome** to `$ROOT/.claude/dispatch-log.md` (recompute `ROOT` first): what arrived, what you verified.
3. **Clean up the space you opened** — the rule below.
4. **Tell the user, in one line.** They asked for the work; the report is not for you alone.

**Cleanup rule — destructive, read it before running anything.** You opened the space, so you close it — but only once the branch is merged or explicitly abandoned, and only the space *you* created for this slug (its ids are in your `$ROOT/.claude/dispatch-log.md` line). Never close a space you did not open. Never close on a `blocked` report: the operator may still need that pane, and treat `failed` the same as `blocked` unless the human says the branch is abandoned. Order: confirm merged or abandoned → confirm the checkout is clean (`git -C <checkout> status --porcelain` empty, and no unpushed commits; where the file gives an exact check, use it). Then, and only then, do `### A space you opened` under `## Close` in your multiplexer's file, with the ids from your dispatch-log line. When this session is itself in the checkout that the close removes, move it back to the main checkout first (`ExitWorktree` with `keep`; with no such tool, or when it reports that no worktree session is active, `cd` to the main checkout), and do the clearing line of your multiplexer file's `## Track` when it has that heading. Never `--force`, never `-D`. If anything is ambiguous, leave the space open and say so. An orphaned pane is cheap; a closed pane holding unpushed work is not.

**If a report never arrives,** you may schedule exactly one non-blocking check per dispatch — a Monitor, or a wakeup sized to the plan's expected duration; a harness with neither skips that scheduled check (the one-shot check below still applies) and tells the human what to watch. Still no
polling (see above). The check is `## One check` in your multiplexer's file, once; then tell the human what you saw.

## Starting a run

Skip this section unless a step above sent you here.

**Check.** Run `muster status --json >/dev/null 2>&1`. If it does not exit 0, no run can start on this machine: say nothing about it and go on as the step that sent you here says. Only when you were started with `--sandboxed`, say in one line that nothing on this machine can start a run now, then go on in this conversation (**Full access**).

**The mode.** It says how much you decide without the human: `ask`, `auto` or `yolo`. It is the `mode` setting. A setting (`mode`, `build-with`, `build-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the first line `<name>: <value>` that `bash ../../hooks/dev-loop.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the dev-loop file on main, never this branch's own. A mode that is anything else, or nothing, is `ask`. `ask` changes nothing below.

**Ask** (use AskUserQuestion when available), in exactly these words, unless the human has already said which they want:

> Where does it work?
>
> - **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
> - **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.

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
- After a launch that worked, tell the human: "Run started on branch `<branch>`. It works by itself now, and messages you when it has a question or the work is ready to look at." Then stop. Send no report line, write no `.claude/dispatch-log.md` line, open no worktree or space, and clean nothing up later: none of the dispatch contract applies to a run.
- A launch that failed prints `muster launch: <why>` and removes nothing. Tell the human what it said and offer to go on in this conversation (**Full access**) instead. Do not launch again on another branch.
- Never pass `--brief` without `--role`.
