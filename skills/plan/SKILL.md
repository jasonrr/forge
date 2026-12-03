---
name: plan
description: Turn an approved design into an executable plan — authored as docs/plans/YYYY-MM-DD-<slug>.md and moved into the build's worktree; in a multiplexer (the Herdr app, herdr, Orca), dispatches the build into its own worktree. Use after /forge:brainstorm, once a design file exists.
---

# Plan

Write a plan a fresh agent with zero context can execute. Every ambiguity you leave becomes a wrong guess by an implementer that never saw this conversation.

A design is required input: an uncommitted `docs/decisions/YYYY-MM-DD-<slug>.md` (`git status --porcelain docs/decisions` lists it) or one the user names. If none exists, run /forge:brainstorm first — do not write a plan from a cold request.

## The plan (file)

Author the plan as `$ROOT/docs/plans/YYYY-MM-DD-<slug>.md` in the main checkout (ROOT as defined at the end of this paragraph — not your cwd, which may be another worktree) — today's date, the design's `<slug>` — uncommitted (`mkdir -p "$ROOT/docs/plans"`). The date in the name is fixed now; every later skill uses the name as written, never today's date. The file's shape is in `standard.md` beside this file: read it now. The build's PR checklist links to the `#task-n` anchors GitHub makes from its `## Task N` headings. /forge:build commits this file and the design file as its first commit in the worktree; the design reaches `main` with the PR, and /forge:review-branch removes the plan before merge. In every bullet below, `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")` is the main checkout — set it in each bullet that uses it.

## Research before tasks

Dispatch one Explore subagent before writing any task: for each major task area, find the nearest existing in-repo pattern to follow; read `docs/learnings.md` and skim `docs/decisions/` for prior art and past failures. Cite what you follow in the plan ("follows the pattern in src/…"). A novel approach where a pattern exists, uncited, is a plan defect. A fact verified for one harness, tool, or caller does not transfer to another — each named consumer of a config key or interface needs its own citation.

## Tasks

Each task's required lines and its size rule are in `standard.md`. /forge:build dispatches each task with exactly the model it names and runs its Verify after the implementer reports.

## Ledger

There is no separate ledger to create. /forge:build opens a draft PR whose body is a checklist, one line per task, linking to the `## Task N` anchors; ticked boxes are the live state you and the user both watch. Ordering is the order of the tasks in the file — write them in dependency order.

## Before handing off

**When muster is installed** (`command -v muster >/dev/null 2>&1`), run `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); muster plan check "$ROOT/docs/plans/<plan-file>"` first. Exit 1 prints why a muster pipeline would refuse the plan (a task with no `**Verify:**` command, a model that is not haiku, sonnet or opus, a heading out of order): that is a plan defect, fix it and run the check again. Any other non-zero exit means the check could not run (no muster settings file, or the file could not be read): say so in one line and go on. Without muster, skip this step.

First reread the plan yourself for placeholders and interface mismatches. Then dispatch **two** fresh `sonnet` subagents in parallel, each given only the plan file path. Every finding either returns is a plan defect — fix them all before handing off.

1. **Ambiguity (zero-context implementer):** "List every place you would have to guess — missing file paths, undefined interfaces, placeholder steps, decisions the plan assumes you know."
2. **Correctness/invariants (adversary):** brief it with the repo's lens charters — `docs/review-lenses.md` when it exists, else the `## Lenses` section of the dev-loop file (`.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md` when only that exists) — when either is present, else correctness + invariants. "This plan is confident and may be confidently wrong. For each task: name every documented invariant the task touches, and trace one concrete failure sequence — state/input → wrong behavior — through the plan's own code. Review the plan's code as shipped code; the implementer will transcribe it verbatim." Severity definitions and the probe-log rule are in `review-standard.md` beside this file, which you paste into the brief: zero findings is legal only with a probe log naming which invariants were checked per task.

The ambiguity pass cannot find a plan that is unambiguous and wrong, and that is where the expensive defects live — a design error in the plan's own code reaches the implementer as an instruction not to deviate.

**First, go to Handing off below**, in every environment. When nothing can be handed off, or the answer is **Full access**, go on with the bullets below, unchanged. In a multiplexer (Detect below names one, and it has a window), put **Where does it work?** first in the same prompt as the two questions below, so there is still one round trip, and ignore the other two answers when the answer is **Sandboxed**. When the multiplexer has no window, where the prompt below is skipped and **Inline** is taken, ask **Where does it work?** alone. With no multiplexer it is the only question. For **Sandboxed**: `<what it starts from>` is `--plan docs/plans/<plan-file>`, `<branch>` is the branch in the plan's header, and `<title>` is the plan's goal. The run's first commit carries the plan and the design its `**Design:**` line names. A plan that `muster plan check` (above) refused is refused again at launch, so fix it first.

**Read builder settings.** In a multiplexer with a window, run this block once from the current checkout before showing the prompt at `ask`. If the prompt includes **Where does it work?**, use the builder answer only for Full access Dispatch. At `auto` or `yolo`, run the block once before taking Full access Dispatch. Skip the block if the multiplexer has no window, if there is no multiplexer, or if Sandboxed was already chosen. Keep the printed lines for the prompt and Dispatch.

```bash
MODEL_CONFIG=/dev/null
find_model_config() {
  local dir=$1 name
  for name in dev-loop.md tally-dev-loop.md; do
    if [ -f "$dir/.claude/$name" ]; then
      MODEL_CONFIG="$dir/.claude/$name"
      return 0
    fi
  done
  return 1
}

if WORKTREE=$(git rev-parse --show-toplevel) && ! find_model_config "$WORKTREE"; then
  ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
  find_model_config "$ROOT" || true
fi

builder=$(grep -m1 '^builder-model:' "$MODEL_CONFIG" || true)
builder=${builder#builder-model:}
builder=${builder# }
printf 'builder-model: %s\n' "${builder:-opus}"
for kind in codex pi omp; do
  grep -m1 "^${kind}-models:" "$MODEL_CONFIG" || true
done
```

In Codex, pi or omp, a model word (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that word, with `<kind>` = `codex`, `pi` or `omp`: `grep -m1 '^<kind>-models:'` prints that line, and after the colon it holds words `<word>=<model>` separated by spaces. When the line or the word is missing, pass no model, as before.

Then hand off to the build:

**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. Do that file's **Open work**, giving it the title, the slug and the branch `<type>/<slug>`, in the **Dispatch** bullet below. A multiplexer with no window has no space to dispatch into: take **Inline**. When Detect says none, take **No multiplexer:**.

- **In a multiplexer with a window:** at level `auto` or `yolo` (**The level** in Handing off below), ask neither question: take Dispatch with the default builder model and say so in one line. At `ask`: one prompt carrying two questions (use AskUserQuestion when available). First: dispatch to a new worktree / build inline here / defer. Second, "builder model?" — offer the repo's configured default first, with `(default)` in its label, then the other two of `opus` / `sonnet` / `fable`. Use the printed `builder-model:` value as the default. One prompt, two questions — never a second round trip. The model answer applies only to the Dispatch branch; on Inline or Defer, ignore it.
  - **Dispatch:** preserve the caller's CLI *family*; take the model from the builder-model answer, never from the caller's session. Your kind is the agent you are: the file's `### Agent` starts with how to read it, when the multiplexer can tell you. The builder-model answer is the answer to the question above at `ask`, and the printed `builder-model:` value at `auto` or `yolo`; where the file reads a `<kind>-models:` line, use the printed one. Before you make anything, read the file's `### Agent` and check it can start your kind (for pi, with both values it needs); when it cannot, do not dispatch: say why and offer Inline. Set `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`. Do the file's `### Checkout` for branch `<type>/<slug>` (where the file takes a path, give `$ROOT/.claude/worktrees/<slug>`), which gives `WT`. Move the two files in — move, not copy; a copy left behind blocks the `git pull` that later brings the committed file to main: `mkdir -p "$WT/docs/plans" "$WT/docs/decisions"; mv "$ROOT/docs/plans/<plan-file>" "$WT/docs/plans/"; [ ! -f "$ROOT/docs/decisions/<design-file>" ] || mv "$ROOT/docs/decisions/<design-file>" "$WT/docs/decisions/"`. If the plan `mv` fails, stop and report — do not dispatch a build on a missing plan. Write the brief, self-contained and with no session history: the checkout path, the branch, the plan file path inside the checkout (`docs/plans/<plan-file>`), the whole-feature verify command, "run <build> on `docs/plans/<plan-file>` through completion", the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given), and the file's `## Return address` block with your own address filled in. In the brief, `<build>` is how the builder's agent calls the skill: `/forge:build` for claude, `$forge:build` for codex, `/skill:build` for pi and omp. The brief carries the return address and report line from **Dispatch contract** below — a dispatch without one is the bug this contract exists to prevent. Build owns the rest (first commit + draft PR, implement task-by-task, open the PR, run review-branch, push fixes). Do the file's `### Agent` with that kind, model and brief. Write the `.claude/dispatch-log.md` line (below), then step back — say so; the space's agent owns it and talks to the user directly (no polling; see **Dispatch contract**).
  - **Inline:** `EnterWorktree` (it creates the worktree and branch; give it the `<type>/<slug>` name as its argument), set `ROOT` as above and `WT` to the new worktree's path, move the two files in exactly as the Dispatch bullet does, then proceed to /forge:build in this session. `EnterWorktree` may not use the name verbatim as the branch — read the real one with `git branch --show-current` and use that wherever a step says `<type>/<slug>`. No `EnterWorktree` in your harness (Codex, pi)? Run `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <type>/<slug> "$WT" origin/main && cd "$WT"` in its place (if it fails, stop and report); the branch is then exactly `<type>/<slug>`, and every later command runs in `$WT` — pass it as the working directory where `cd` doesn't persist between commands.
  - **Defer:** stop; the plan and design files stay uncommitted in the main checkout — say so. Do not `git stash` them (the stash stack is shared across worktrees); leave them, or commit them on a branch if the user asks.
- **No multiplexer:** `EnterWorktree`, set `ROOT` and `WT`, move the two files in the same way, then /forge:build inline. No `EnterWorktree` in your harness (Codex, pi)? Run `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <type>/<slug> "$WT" origin/main && cd "$WT"` in its place (if it fails, stop and report); the branch is then exactly `<type>/<slug>`, and every later command runs in `$WT` — pass it as the working directory where `cd` doesn't persist between commands.

## Dispatch contract

None of this section applies to work handed off under **Handing off**.
A dispatched build is fire-and-**report**, not fire-and-forget. You still never poll it: no
waiting on the child, no reading its screen to mirror progress. The child pushes exactly once, at
its final exit. (The worktree-dispatch design rejected *the dispatcher pulling*; this is *the
child pushing*. Don't "fix" it back to silence.)

**Put a return address and the exact report line in the brief.** Append the block under `## Return address` in your multiplexer's file, with your own address filled in. The report line, exactly:

    <slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | parked: <ids or none> | needs human: <one line or none>

**One exception to "once":** a build that stops at review-branch's merge gate reports `blocked`. If the user then picks "merge it" (or abandons the branch) in the child, review-branch sends one more line — `done` (or `failed`) — and that line, not the `blocked`, is the outcome you verify and clean up on. Treat the latest line per slug as the outcome.

**Write the dispatch-log line before you step back.** Set `ROOT` as above and append one line per dispatch to `$ROOT/.claude/dispatch-log.md` (gitignored; create it if missing): slug, what the file's `### Agent` names for the dispatch log, worktree path, sent-at, expected report. This is what a resumed or compacted session reads
to know what is still outstanding — the same job the PR checklist does for tasks inside a
build. Written after stepping back it is too late; a compaction in between loses the dispatch.

**When a report arrives, four things in order:**

1. **Verify the claim.** A report is a claim, not evidence — the same rule build applies to its
   implementers. Check the PR (`gh pr view <n> --json state,mergedAt,statusCheckRollup`) and, if
   it claims merged, that `main` actually contains it.
2. **Append the outcome** to `$ROOT/.claude/dispatch-log.md` (recompute `ROOT` first): what arrived, what you verified.
3. **Clean up the space you opened** — the rule below.
4. **Tell the user, in one line.** They asked for the work; the report is not for you alone.

**Cleanup rule — destructive, read it before running anything.** You opened the space, so you close it — but only once the branch is merged or explicitly abandoned, and only the space *you* created for this slug (its ids are in your `$ROOT/.claude/dispatch-log.md` line). Never close a space you did not open. Never close on a `blocked` report: the operator may still need that pane, and treat `failed` the same as `blocked` unless the human says the branch is abandoned. Order: confirm merged or abandoned → confirm the checkout is clean (`git -C <checkout> status --porcelain` empty, and no unpushed commits; where the file gives an exact check, use it). Then, and only then, do `### A space you opened` under `## Close` in your multiplexer's file, with the ids from your dispatch-log line. Never `--force`, never `-D`. If anything is ambiguous, leave the space open and say so. An orphaned pane is cheap; a closed pane holding unpushed work is not.

**If a report never arrives,** you may schedule exactly one non-blocking check per dispatch — a Monitor, or a wakeup sized to the plan's expected duration; a harness with neither skips that scheduled check (the one-shot check below still applies) and tells the human what to watch. Still no
polling (see above). The check is `## One check` in your multiplexer's file, once; then tell the human what you saw.

## Handing off

Skip this section unless a step above sent you here.

**Check.** Run `muster status --json >/dev/null 2>&1` and `hermes muster status --json >/dev/null 2>&1`. If neither exits 0, nothing can be handed off on this machine: say nothing about it and go on as the step that sent you here says. Only when you were started with `--hand-off`, say in one line that nothing on this machine can take a hand-off now, then go on in this conversation (**Full access**). `<M>` is `muster` when only the first exits 0, and `hermes muster` when only the second does.

**The level.** It says how much you decide without the human: `ask`, `auto` or `yolo`. The level is the first of these: a level the human said in this conversation; `--decide <level>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `decide: <level>` in your brief, which counts as the human's words; the first line of the dev-loop file here that is exactly `decide: ask`, `decide: auto` or `decide: yolo` (`grep -m1 -xE 'decide: (ask|auto|yolo)'`); that same line in the main checkout's dev-loop file when there is no dev-loop file here. Anything else, or nothing, is `ask`. `ask` changes nothing below.

**Ask** (use AskUserQuestion when available), in exactly these words, unless the human has already said which they want:

> Where does it work?
>
> - **Full access.** It has your tools and your logins. It works in the conversation you are in, and you see what it does. If you stop, it stops.
> - **Sandboxed.** It has a copy of the code and nothing else. It cannot go online and cannot send anything out. It carries on when you leave, and messages you when it has a question and when the work is ready to look at. Each step is tested and checked by a second agent before the next one starts.

List first, with `(default)` after its name, the answer the dev-loop file names: `grep '^build-with:'` in `.claude/dev-loop.md` (or the older `.claude/tally-dev-loop.md` when only that exists) prints `build-with: together` or `build-with: handed-off`. `build-with: handed-off` names **Sandboxed**. Anything else, or no such line, names **Full access**.

Ask nothing when you were started with `--hand-off`: the human already chose **Sandboxed**. At `auto` or `yolo`, ask nothing either: take the answer listed first and say so in one line, such as: Took the answer "Full access" (the level is auto). Or: Took the answer "Sandboxed" (the level is auto).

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
