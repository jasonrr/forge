---
name: start
description: >-
  The one way to begin work — on an issue (`/forge:start #42`) or a one-line brief. Reads what it is given and routes to /forge:debug, /forge:brainstorm, /forge:plan or /forge:build; resumes a shelved branch. Used by the Herdr work panel's Start work; also fine from a shell.
---

# Start

You are the router. The person (or the Herdr forge panel) gave you an issue number, an issue URL, or a brief. Decide how to begin by **reading**, then hand off to exactly one loop skill. Nothing here maintains state: the branch and the repo say where the work is.

## Flags

What you were given may end with flags: `--decide ask|auto|yolo`, `--hand-off` and `--agent <kind>`. They are not part of the issue or the brief.

- `--decide <level>` is the level for this work in this session. It wins over the dev-loop file's `decide:` line, and every skill you route to uses it (**The level** under **Handing off** below). When a skill dispatches a builder into its own space, the brief always carries the line `decide: <level>`, `ask` too. When a skill hands off, it passes `--decide <level>` to the launch.
- `--hand-off` means the human already answered "Where does it work?" with **Sandboxed**. No skill asks it again in this work. When it cannot hold (a shelved track, or nothing on this machine can take a hand-off), say so in one line and drop it: it no longer counts, and you never send it on.
- `--agent <kind>` is the agent kind a hand-off's launch takes.

When you send the work on with `/forge:start` (the **Hand off** sub-bullets below), send the flags you still hold, never a dropped `--hand-off`.

## Where you are

`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`** — you are in a worktree (the panel put you here, or it is a build worktree under `.claude/worktrees/`). Work in place, whatever the branch is called. Never make another.
- **`HERE` = `ROOT`** (you were run in the main checkout): make the track's worktree first, then go on **inside it**.
  - **Started with `--hand-off`** (check this before you make any worktree): run the **Check** of **Handing off** below first. If nothing can be handed off, say so in one line, drop `--hand-off` (see **Flags**), and go on with the next sub-bullet. Otherwise read what you were given (step 1 of "Read, then route" below). A shelved track is resumed in a conversation (Full access): say so in one line, drop `--hand-off` (see **Flags**), and go on with the next sub-bullet. Anything else is handed off from right here, with no worktree and no new space, so a hand-off leaves none behind. A bug (the text describes something broken) goes to /forge:debug, which hands it off with `--bug`. A small job (the test in the next sub-bullet) goes to **Handing off** as that sub-bullet says. Anything else goes to /forge:brainstorm here: it writes the design with the human and, once they approve it, hands it off without asking. Say the route in one line. If a launch then fails and the human wants it done in a conversation (Full access), make the worktree as the sub-bullets below say and go on inside it.
  - **A small job can be handed off instead** (check this before you make any worktree). When you were given an issue, run `gh issue view` (step 1 of "Read, then route" below) now, before the worktree sub-bullets, and read it whole. All of these must hold. It is not a shelved track. It is one change whose approach the text already states, with no design choice left and nothing to diagnose. The repo documents a test command: look in `AGENTS.md`, `CLAUDE.md`, `README.md`, `CONTRIBUTING.md`, the `test` script of `package.json` and a `test` target of a `Makefile`, in that order, and use the first one exactly as written. It must finish within 300 seconds with no network. Never make one up. If any of these does not hold, or the repo documents no test command, offer no hand-off and do not mention one: go on with the next sub-bullet. If all hold, go to **Handing off** below. Only after its Check passes, say this immediately before its question: "This would be a small job: one agent makes the change and it is tested with `<test command>`. No second agent checks it before the pull request opens." When nothing can be handed off, or the answer is **Full access**, go on with the next sub-bullet. For **Sandboxed**: run `mktemp` and write the job to the file whose path it prints, in your own words, so it stands alone: what to change, where, and how to tell it is done. The agent that takes it is shut in and cannot read the issue or ask you. A shell variable is gone by your next tool call, so begin the call that runs the launch with `BRIEF=<that path>`, and in that same call put the test command in `VERIFY` with a quoted heredoc, as the **Hand off** sub-bullet below does for `TASK`. `<branch>` is the branch the next sub-bullet works out, but it must be new: when it already exists locally or on `origin`, take the first free `<branch>-2` to `-9` by the test in the **Create** sub-bullet below, and stop where that sub-bullet says to stop, `<title>` is the issue's title or the brief's first line, and `<what it starts from>` is `--brief "$BRIEF" --role coder --verify "$VERIFY"`. Make no worktree and route to no other skill. A small job takes no level: the launch takes no `--decide` with `--brief`. When the level is `auto` or `yolo`, tell the human so in one line before you launch.
  - **Branch**, exactly as the panel computes it (`herdr/mods/forge/model.js` `branchFor`): a **shelf** issue's body (the `shelved` label or a `Shelved:` title) names it (`Branch: \`…\``) — a `Branch:` line on any other issue is ignored; use it if it matches `^[A-Za-z0-9][A-Za-z0-9._/-]*$`; else `fix/<slug>` when the issue carries the `bug` label, else `feat/<slug>`. Slug = title (or brief) lower-cased, every run of characters outside `a-z0-9` → `-`, leading/trailing `-` removed, cut to 40 characters, trailing `-` removed again; if the slug comes out empty (e.g. a non-Latin title), use `issue-<n>` for an issue, else `work`.
  - **Path**: `P="$HOME/.herdr/worktrees/$(basename "$ROOT")/<branch with / replaced by ->"`. If `$P` exists already, stop and say so.
  - **Create** (desktop app or plain Claude Code): `git -C "$ROOT" fetch -q origin main`. If the branch did not come from a shelf issue and already exists locally, don't reuse it: take the first free `<branch>-2`, `-3`, … (up to `-9`; free = no local ref and not on `origin` per `git ls-remote --exit-code --heads origin refs/heads/<b>`, where exit 2 means absent and any other failure means stop and say so), and derive `$P` from that name; if `-2`…`-9` are all taken, stop and ask for another title. If it came from a shelf: when it exists only on `origin`, run `git -C "$ROOT" fetch -q origin <b>:<b>` first (if that fails, stop and say so); when it exists locally too, run the same fetch to fast-forward it, ignoring a refusal. Then, if `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>`: `git -C "$ROOT" worktree add "$P" <branch>`; else `git -C "$ROOT" worktree add --no-track -b <branch> "$P" origin/main`.
  - **Hand off, Herdr desktop app** (`$HC_TERMINAL_ID` set): put the task in a variable with a quoted heredoc — `TASK=$(cat <<'EOF'` / `/forge:start <what you were given, verbatim, less any flag you dropped>` / `EOF` / `)` — then `herdr-app do space.new --folder "$P" --argv '<argv>' --task "$TASK"` and stop; the new space's agent takes it from here. `<argv>` is your own CLI, no model flag: your kind from `hc ls --json | jq -r --arg t "$HC_TERMINAL_ID" '.terminals[] | select(.address==$t) | .agent'` → **claude-code** `["claude"]`, **pi** `["pi","--provider","<PI_PROVIDER>","--model","<PI_MODEL>"]` (substituting the env values, both non-empty), **codex** `["codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox"]` (Codex's own sandbox off, as the Start work button gives it: Codex's default sandbox blocks `gh` and commits in a worktree), anything else, or on a connected machine without a Herdr window (`$HC_TERMINAL_ID` set but `herdr-app status >/dev/null 2>&1` fails): do not dispatch; `cd "$P"` and continue below.
  - **Hand off, herdr** (`HERDR_ENV=1`, no `$HC_TERMINAL_ID`): instead of the git commands run `herdr worktree create --cwd "$ROOT" --branch <branch> --no-focus`; the pane id is `.result.root_pane.pane_id` of its output. Then `herdr agent start build-<slug> --kind <kind> --pane <pane-id>` — claude gets no model tail; pi gets `-- --provider "$PI_PROVIDER" --model "$PI_MODEL"` (both non-empty); codex gets `-- --dangerously-bypass-approvals-and-sandbox` (Codex's own sandbox off, as in the desktop app), as /forge:plan's **Dispatch** bullet does — then `herdr agent prompt <pane-id>` with the same `/forge:start` line, and stop. If `herdr worktree create` refuses because the branch already exists, fall back to the git commands above and continue in-session (`cd "$P"`).
  - **Plain Claude Code**: `cd "$P"` (every later command runs there) and continue below.

## Read, then route

1. If given a number or URL: `gh issue view <n> --json number,title,body,labels,url,comments`. Read it whole, including comments. Labels are a hint only; the text decides.
2. Look at the branch: `git diff --name-only --diff-filter=A origin/main...HEAD -- docs/decisions docs/plans; git ls-files --others --exclude-standard docs/decisions docs/plans`.
3. If the brief said to also open an issue, do that first — `gh issue create --title '<brief, one line, no quote characters>' --body-file -` with a quoted `<<'EOF'` heredoc holding the brief and `Started from the Herdr forge panel on branch <branch>.` Then route — the first that applies:
   - The issue is a shelved track (title starts `Shelved:` or it carries the `shelved` label): tell the person in two lines what the body says (stage, why it stopped) and that you are resuming, run `gh issue close <n> --comment "Resumed on branch <branch>."` (the work continues on the branch; the issue was only the shelf), then continue down this list for the artifacts on the branch; if none, the issue body is the brief for /forge:brainstorm. The shelf's `Done:` line names the tasks its closed PR had ticked: when this list lands on /forge:build, pass them along — `/forge:build docs/plans/<file> done: T1 T2` (omit `done:` when the line says `none`) — so the new draft PR starts with those boxes ticked instead of every task re-verified. If the shelf's Stage is Review, or its `Done:` line covers every task, the build is finished (review may already have removed the plan): `gh pr reopen <the PR url on the shelf's PR: line>`, then `/forge:review-branch`, and skip the rest of this list.
   - The branch has an open PR (`gh pr list --head "$(git branch --show-current)" --state open --json number,body,isDraft`) that is not a draft, or is a draft with at least one `T<n>` box and every one `[x]` → `/forge:review-branch`, plan file or not.
   - A plan file is on the branch (no PR, or a draft PR with an unticked box) → `/forge:build docs/plans/<file>`.
   - A design file is on the branch, no plan → `/forge:plan` (name the design file).
   - The text describes something that is broken — an error, a wrong result, a failing test, "used to work" — → `/forge:debug` with the issue as the report.
   - Otherwise → `/forge:brainstorm` with the issue or brief as the request.
4. Say the route in one line ("#42 reads as a bug → /forge:debug") and run that skill. The flags you were given hold for that skill too. Do not ask which; if the text is genuinely both, debug first — a fix that turns out to need a design exits into /forge:plan on its own.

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

## Never

- Pick by label alone. Open a second worktree for the same slug. Write any state file. Decide in the UI's place — this skill is the decision.
