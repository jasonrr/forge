---
name: plan
description: Turn an approved design into an executable plan — authored as docs/plans/YYYY-MM-DD-<slug>.md and moved into the build's worktree; in herdr or the desktop app, dispatches the build into its own worktree. Use after /forge:brainstorm, once a design file exists.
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

**First, go to Handing off below**, in every environment. When nothing can be handed off, or the answer is **Full access**, go on with the bullets below, unchanged. In herdr or the desktop app, put **Where does it work?** first in the same prompt as the two questions below, so there is still one round trip, and ignore the other two answers when the answer is **Sandboxed**. On a connected machine without a Herdr window (`$HC_TERMINAL_ID` set but `herdr-app status` fails), where the prompt below is skipped and **Inline** is taken, ask **Where does it work?** alone. Outside herdr it is the only question. For **Sandboxed**: `<what it starts from>` is `--plan docs/plans/<plan-file>`, `<branch>` is the branch in the plan's header, and `<title>` is the plan's goal. The run's first commit carries the plan and the design its `**Design:**` line names. A plan that `muster plan check` (above) refused is refused again at launch, so fix it first.

**Read builder settings.** In Herdr or the Herdr desktop app, run this block once from the current checkout before showing the prompt at `ask`. If the prompt includes **Where does it work?**, use the builder answer only for Full access Dispatch. At `auto` or `yolo`, run the block once before taking Full access Dispatch. Skip the block if the Herdr window is unavailable, if you are outside Herdr, or if Sandboxed was already chosen. Keep the printed lines for the prompt and Dispatch.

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

- **In herdr (`HERDR_ENV=1`) or the Herdr desktop app (`$HC_TERMINAL_ID` set):** On a connected machine without a Herdr window (`$HC_TERMINAL_ID` set but `herdr-app status >/dev/null 2>&1` fails) there is no space to dispatch into: skip this prompt and take **Inline**. Otherwise, at level `auto` or `yolo` (**The level** in Handing off below), ask neither question: take Dispatch with the default builder model and say so in one line. At `ask`: one prompt carrying two questions (use AskUserQuestion when available). First: dispatch to a new worktree / build inline here / defer. Second, "builder model?" — offer the repo's configured default first, with `(default)` in its label, then the other two of `opus` / `sonnet` / `fable`. Use the printed `builder-model:` value as the default. One prompt, two questions — never a second round trip. The model answer applies only to the Dispatch branch; on Inline or Defer, ignore it.
  - **Dispatch, in the Herdr desktop app** (`$HC_TERMINAL_ID` set — this wins even if `HERDR_ENV` is also set; then skip the next bullet). The app has no worktree command: git makes the checkout, the app opens a space on it. Use the builder answer at `ask` and the printed builder default at `auto` or `yolo`; map the chosen builder word using the printed map lines before creating the worktree. Family comes from your kind: `hc ls --json | jq -r --arg t "$HC_TERMINAL_ID" '.terminals[] | select(.address==$t) | .agent'`. **claude-code** → argv `["claude","--model","<chosen-builder-model>"]`; **pi** → `["pi","--model","<builder model>"]` when the pi line maps the chosen builder word, else `["pi","--provider","<PI_PROVIDER>","--model","<PI_MODEL>"]`, both non-empty; **codex** → `["codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox"]` — `--no-daemon` keeps its commands inside the hc terminal (hc requires it), the bypass turns off Codex's own sandbox (it blocks `gh` and commits in a worktree), and Codex gets `"-m","<builder model>"` added to the argv when the codex line maps the chosen builder word, else it takes its model from its own config; **omp** → `["omp","--model","<builder model>"]` when the omp line maps the chosen builder word, else `["omp"]`. `<builder model>` is the model the line gives the chosen builder word. In the brief, `<build>` is how the builder's agent calls the skill: `/forge:build` for claude-code, `$forge:build` for codex, `/skill:build` for pi and omp (the same in the herdr bullet below, where the kinds are claude, codex, pi and omp); **any other kind** → do not dispatch; say why and offer Inline. Main checkout: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`. Then `git -C "$ROOT" fetch origin main` and `git -C "$ROOT" worktree add "$ROOT/.claude/worktrees/<slug>" --no-track -b <type>/<slug> origin/main`. If the path or branch already exists, stop and ask the human — never reuse or delete it. Move the two files in — move, not copy; a copy left behind blocks the `git pull` that later brings the committed file to main: `WT="$ROOT/.claude/worktrees/<slug>"; mkdir -p "$WT/docs/plans" "$WT/docs/decisions"; mv "$ROOT/docs/plans/<plan-file>" "$WT/docs/plans/"; [ ! -f "$ROOT/docs/decisions/<design-file>" ] || mv "$ROOT/docs/decisions/<design-file>" "$WT/docs/decisions/"`. If the plan `mv` fails, stop and report — do not dispatch a build on a missing plan. Write the brief to `$ROOT/.claude/worktrees/<slug>/.forge-brief.md`: checkout path, branch, the plan file path inside the checkout (`docs/plans/<plan-file>`), the whole-feature verify command, "run <build> on `docs/plans/<plan-file>` through completion", the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given), and the desktop-app report block from **Dispatch contract** with your `$HC_TERMINAL_ID` filled in. Then `herdr-app do space.new --name "<title>" --folder "$ROOT/.claude/worktrees/<slug>" --argv '<argv-json>' --task "Read .forge-brief.md in this folder, delete it, then follow it."`. It prints `{"space":…,"tab":…,"terminal":…}`; keep `space` and `terminal`. Write the `.claude/dispatch-log.md` line, then step back — say so; the space's agent owns it and talks to the user directly (no polling; see **Dispatch contract**).
  - **Dispatch:** preserve the caller's CLI *family*. Use the builder answer at `ask` and the printed builder default at `auto` or `yolo`; map the chosen builder word using the printed map lines before creating the worktree. Before creating the worktree, read the current kind from `herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`; for Pi also retain `PI_PROVIDER` + `PI_MODEL`. Run `herdr worktree create --cwd <repo-root> --branch <type>/<slug> --label "<title>" --no-focus`; read `.result.root_pane.pane_id` (workspace at `.result.workspace.workspace_id`, checkout at `.result.workspace.worktree.checkout_path`). Set `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")` and `WT=<checkout_path>`, then move the two files in exactly as the desktop bullet does (`mkdir -p` + `mv`, never `cp`). Check whether an agent is actually running first (`herdr agent get <pane-id>`); only if so, exit it with `herdr agent send-keys <pane-id> ctrl+d` — on a bare shell ctrl+d closes the pane instead. Confirm the pane is back at a shell, then `herdr agent start build-<slug> --kind <caller-kind> --pane <pane-id>`, appending an agent-arg tail chosen by kind: **claude** → `-- --model <chosen-builder-model>`; **pi** → `-- --model <builder model>` when the pi line maps the chosen builder word, else `-- --provider "$PI_PROVIDER" --model "$PI_MODEL"`, requiring both non-empty; **codex** → `-- --dangerously-bypass-approvals-and-sandbox` (Codex's own sandbox off, as in the desktop app), plus `-m <builder model>` when the codex line maps the chosen builder word; **omp** → `-- --model <builder model>` when the omp line maps the chosen builder word, else no tail; **any other kind** → no tail, it launches bare as today. `herdr agent start` accepts the tail after `--` (`[-- [AGENT_ARG]...]`, verified live against herdr 0.9.1). Then `herdr agent prompt <pane-id> "<brief>"` with a self-contained brief: repo path (the worktree checkout), branch, the plan file path inside the checkout, the whole-feature verify command, the line `decide: <level>` (always, `decide: ask` too: the builder's copy of the dev-loop file must not win over the level you were given), and one instruction — "run <build> on `docs/plans/<plan-file>` through completion." (`<build>` as the desktop bullet above defines it). Build owns the rest (first commit + draft PR, implement task-by-task, open the PR, run review-branch, push fixes). No session history in the brief. The brief also carries the return address and report line from **Dispatch contract** below — a dispatch without one is the bug this contract exists to prevent. Then write the `.claude/dispatch-log.md` line (below) and **step back** — say so; the space's agent owns it and talks to the user directly (no polling — see **Dispatch contract** below).
  - **Inline:** `EnterWorktree` (it creates the worktree and branch; give it the `<type>/<slug>` name as its argument), set `ROOT` as above and `WT` to the new worktree's path, move the two files in exactly as the desktop bullet does, then proceed to /forge:build in this session. `EnterWorktree` may not use the name verbatim as the branch — read the real one with `git branch --show-current` and use that wherever a step says `<type>/<slug>`. No `EnterWorktree` in your harness (Codex, pi)? Run `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <type>/<slug> "$WT" origin/main && cd "$WT"` in its place (if it fails, stop and report); the branch is then exactly `<type>/<slug>`, and every later command runs in `$WT` — pass it as the working directory where `cd` doesn't persist between commands.
  - **Defer:** stop; the plan and design files stay uncommitted in the main checkout — say so. Do not `git stash` them (the stash stack is shared across worktrees); leave them, or commit them on a branch if the user asks.
- **Outside herdr:** `EnterWorktree`, set `ROOT` and `WT`, move the two files in the same way, then /forge:build inline. No `EnterWorktree` in your harness (Codex, pi)? Run `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)"); WT="$ROOT/.claude/worktrees/<slug>"; git -C "$ROOT" fetch origin main && git -C "$ROOT" worktree add --no-track -b <type>/<slug> "$WT" origin/main && cd "$WT"` in its place (if it fails, stop and report); the branch is then exactly `<type>/<slug>`, and every later command runs in `$WT` — pass it as the working directory where `cd` doesn't persist between commands.

## Dispatch contract

None of this section applies to work handed off under **Handing off**.
A dispatched build is fire-and-**report**, not fire-and-forget. You still never poll it: no
`herdr agent wait`, no reading its pane to mirror progress. The child pushes exactly once, at
its final exit. (The worktree-dispatch design rejected *the dispatcher pulling*; this is *the
child pushing*. Don't "fix" it back to silence.)

**Put a return address and the exact report line in the brief.** Append to the dispatch brief,
substituting your own `$HERDR_PANE_ID` for `<dispatcher-pane-id>`:

    Report back when you finish, on every exit path — done, blocked awaiting the operator,
    stopped by a stop condition, or abandoned. Your last action is:
    herdr agent prompt <dispatcher-pane-id> "<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | parked: <ids or none> | needs human: <one line or none>"

Name `herdr agent prompt` specifically. It is harness-agnostic and works from a background pane,
where `agent wait` and `tab close` can be refused by the auto-mode classifier. A Claude-kind
child may also use its native SendMessage, but the brief names `agent prompt`.

**In the Herdr desktop app** the return address is your `$HC_TERMINAL_ID`. Append this block to the brief instead of the one above (the child has no `herdr` CLI):

    Report back when you finish, on every exit path — done, blocked awaiting the operator,
    stopped by a stop condition, or abandoned. Your last action is:
    hc send <dispatcher-terminal> "<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | parked: <ids or none> | needs human: <one line or none>"
    If hc send exits non-zero (the dispatcher is busy at a dialog), run `hc wait <dispatcher-terminal> --timeout 100` and send again; repeat up to 3 times, then tell the human the report could not be delivered. Exit 3 (no such terminal) or 11 (it has finished) means the dispatcher is gone: stop retrying and tell the human.

Same rules: pushed once, last; you never `hc wait` on the child or `hc read` its screen.

**One exception to "once":** a build that stops at review-branch's merge gate reports `blocked`. If the user then picks "merge it" (or abandons the branch) in the child, review-branch sends one more line — `done` (or `failed`) — and that line, not the `blocked`, is the outcome you verify and clean up on. Treat the latest line per slug as the outcome.

**Write the dispatch-log line before you step back.** Set `ROOT` as above and append one line per dispatch to `$ROOT/.claude/dispatch-log.md` (gitignored; create it if missing): slug, worktree pane id, workspace
id, worktree path, sent-at, expected report. This is what a resumed or compacted session reads
to know what is still outstanding — the same job the PR checklist does for tasks inside a
build. Written after stepping back it is too late; a compaction in between loses the dispatch.

In the desktop app, log the space id and terminal from `space.new` in place of the workspace and pane ids.

**When a report arrives, four things in order:**

1. **Verify the claim.** A report is a claim, not evidence — the same rule build applies to its
   implementers. Check the PR (`gh pr view <n> --json state,mergedAt,statusCheckRollup`) and, if
   it claims merged, that `main` actually contains it.
2. **Append the outcome** to `$ROOT/.claude/dispatch-log.md` (recompute `ROOT` first): what arrived, what you verified.
3. **Clean up the space you opened** — the rule below.
4. **Tell the user, in one line.** They asked for the work; the report is not for you alone.

**Cleanup rule — destructive, read it before running anything.** You opened the worktree
workspace, so you close it — but only once the branch is merged or explicitly abandoned, and
only the workspace *you* created for this slug (its id is in your `$ROOT/.claude/dispatch-log.md` line). Never
close a workspace you did not open. Never close on a `blocked` report: the operator may still
need that pane, and treat `failed` the same as `blocked` unless the human says the branch is
abandoned. Order: confirm merged or abandoned → confirm the checkout is clean
(`git -C <worktree-path> status --porcelain` empty, and no unpushed commits) →
`herdr worktree remove --workspace <workspace-id>` → `herdr workspace close <workspace-id>`
if it is still open. Remove the checkout **before** closing the workspace: `worktree remove`
takes no path, only `--workspace <ID>`, so once the workspace is closed there is no handle
left to name the checkout and it orphans on disk. `herdr workspace close` takes a workspace
id and nothing else — both verified live against herdr 0.9.1. Its release notes mention a
`--group` flag for closing a primary workspace together with its worktree children; that flag is NOT in the
0.9.1 CLI. Passing it is read as the workspace id and fails with `workspace_not_found`. Close
the child workspace by id; never reach for a group flag. If anything is ambiguous, leave the
space open and say so. An orphaned pane is cheap; a closed pane holding unpushed work is not.

**Cleanup in the Herdr desktop app** — use this instead of the herdr commands above. Recompute `ROOT` first (same command as at dispatch). Same gates, in this order: (1) confirm merged or abandoned — never on `blocked`/`failed`; (2) confirm the checkout is clean with no unpushed commits (`git -C <checkout> status --porcelain` empty, and `git -C <checkout> log origin/<type>/<slug>..HEAD` exits 0 with empty output — an error such as a missing remote branch is a fail, not a pass); (3) only then `herdr-app do space.close --id <space-id> --confirmed true`, using the space id from your `.claude/dispatch-log.md` line — it ends every terminal in that space, so if the human opened others there, ask first; (4) `git -C "$ROOT" worktree remove "$ROOT/.claude/worktrees/<slug>"` (never `--force`), and `git -C "$ROOT" branch -d <type>/<slug>` once merged — if `-d` refuses (e.g. a squash merge), leave the branch and say so; never `-D`. Close before remove so no agent is still running in the checkout; the path is the handle, so nothing orphans. If anything is ambiguous, stop before step 3.


**If a report never arrives,** you may schedule exactly one non-blocking check per dispatch — a
Monitor on the pane's agent status, or a wakeup sized to the plan's expected duration; a harness with neither skips that scheduled check (in the desktop app, the one-shot check below still applies) and tells the human what to watch. Still no
polling (see above).

In the desktop app, that one check is `hc get <terminal>` plus `hc read --lines 40 <terminal>`, once — then tell the human what you saw. A plain shell at that terminal means the build *agent* is gone (most likely a reboot: the app brings terminals back as shells, not as the agent). The work is not: the worktree, its commits, and any uncommitted changes are still on disk. Tell the human, and offer to resume it in that shell — with the builder's own agent: `hc send <terminal> "claude --continue"` for Claude, `"codex --no-daemon --dangerously-bypass-approvals-and-sandbox resume --last"` for Codex, `"pi --continue"` for pi, `"omp --continue"` for omp (the shell's folder is the worktree, so it picks up that session; the original report-back instruction is in it).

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
