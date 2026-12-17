---
name: start
description: >-
  The one way to begin work — on an issue (`/forge:start #42`) or a one-line brief. Reads what it is given and routes to /forge:debug, /forge:brainstorm, /forge:plan or /forge:build; resumes a paused branch. Used by the Herdr work panel's Start work; also fine from a shell.
---

# Start

You are the router. The person (or the Herdr forge panel) gave you an issue number, an issue URL, or a brief. Decide how to begin by **reading**, then pass it to exactly one loop skill. Nothing here maintains state: the branch and the repo say where the work is.

## Flags

What you were given may end with flags: `--mode ask|auto|yolo`, `--sandboxed` and `--agent <kind>`, and `--<name> <value>` for any other setting of the dev-loop file, such as `--build-with full-access` or `--build-model sonnet`. They are not part of the issue or the brief.

- `--mode <mode>` is the mode for this work in this session. It wins over the dev-loop file's `mode:` line, and every skill you route to uses it (**The mode** under **Starting a run** below). When a skill dispatches a build session into its own space, the brief always carries the line `mode: <mode>`, `ask` too, and a line `<name>: <value>` for each other setting the human gave. When a skill starts a run, it passes `--mode <mode>` to the launch.
- `--sandboxed` means the human already answered "Where does it work?" with **Sandboxed**. No skill asks it again in this work. When it cannot hold (a paused track, or no run can start on this machine), say so in one line and drop it: it no longer counts, and you never send it on.
- `--agent <kind>` is the agent kind a run's launch takes.

When you send the work on with `/forge:start` (the **In a multiplexer with a window** sub-bullet below), send the flags you still hold, never a dropped `--sandboxed`.

## Where you are

`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`; `HERE=$(git rev-parse --show-toplevel)`.

- **`HERE` ≠ `ROOT`** — you are in a worktree (the panel put you here, or it is a build worktree under `.claude/worktrees/`). First check that its track is not finished: `B=$(git branch --show-current); [ -n "$B" ] && gh pr list --head "$B" --state merged --json headRefOid -q '.[].headRefOid' 2>/dev/null | while IFS= read -r O; do git merge-base --is-ancestor "$O" HEAD 2>/dev/null && echo finished; done`. When it prints `finished`, the pull request of this worktree's branch is merged and this worktree is that track's, not this work's: start no new branch here (the engine and Home keep this worktree for the merged run, so work on another branch here shows on no row), and do the **`HERE` = `ROOT`** bullet below. When it prints nothing, work in place, whatever the branch is called. Never make another.
- **`HERE` = `ROOT`** (you were run in the main checkout): make the track's worktree first, then go on **inside it**.
  - **Started with `--sandboxed`** (check this before you make any worktree): run the **Check** of **Starting a run** below first. If no run can start, say so in one line, drop `--sandboxed` (see **Flags**), and go on with the next sub-bullet. Otherwise read what you were given (step 1 of "Read, then route" below). A paused track is resumed in a conversation (Full access): say so in one line, drop `--sandboxed` (see **Flags**), and go on with the next sub-bullet. Anything else starts a run right here, with no worktree and no new space, so a run start leaves none behind. A bug (the text describes something broken) goes to /forge:debug, which starts a run for it with `--bug`. A small job (the test in the next sub-bullet) goes to **Starting a run** as that sub-bullet says. Anything else goes to /forge:brainstorm here: it writes the design with the human and, once they approve it, starts a run for it without asking. Say the route in one line. If a launch then fails and the human wants it done in a conversation (Full access), make the worktree as the sub-bullets below say and go on inside it.
  - **A small job can run Sandboxed instead** (check this before you make any worktree). When you were given an issue, run `gh issue view` (step 1 of "Read, then route" below) now, before the worktree sub-bullets, and read it whole. All of these must hold. It is not a paused track. It is one change whose approach the text already states, with no design choice left and nothing to diagnose. The repo documents a test command: look in `AGENTS.md`, `CLAUDE.md`, `README.md`, `CONTRIBUTING.md`, the `test` script of `package.json` and a `test` target of a `Makefile`, in that order, and use the first one exactly as written. It must finish within 300 seconds with no network. Never make one up. If any of these does not hold, or the repo documents no test command, offer no run and do not mention one: go on with the next sub-bullet. If all hold, go to **Starting a run** below. Only after its Check passes, say this immediately before its question: "This would be a small job: one agent makes the change and it is tested with `<test command>`. No second agent checks it before the pull request opens." When no run can start, or the answer is **Full access**, go on with the next sub-bullet. For **Sandboxed**: run `mktemp` and write the job to the file whose path it prints, in your own words, so it stands alone: what to change, where, and how to tell it is done. The agent that takes it is shut in and cannot read the issue or ask you. A shell variable is gone by your next tool call, so begin the call that runs the launch with `BRIEF=<that path>`, and in that same call put the test command in `VERIFY` with a quoted heredoc (`VERIFY=$(cat <<'EOF'` / the command / `EOF` / `)`). `<branch>` is the branch the next sub-bullet works out, but it must be new: when it already exists locally or on `origin`, take the first free `<branch>-2` to `-9` by the test in the **Create** sub-bullet below, and stop where that sub-bullet says to stop, `<title>` is the issue's title or the brief's first line, and `<what it starts from>` is `--brief "$BRIEF" --role coder --verify "$VERIFY"`. Make no worktree and route to no other skill. A small job takes no mode: the launch takes no `--mode` with `--brief`. When the mode is `auto` or `yolo`, tell the human so in one line before you launch.
  - **Branch**, exactly as Home computes it (`home/model.js` `branchFor`): a paused issue names it: the issue is **paused** when its title starts `Paused:` or it carries the `paused` label, and a line of its body starts `Branch: \`<branch>\`` with a name that matches `^[A-Za-z0-9][A-Za-z0-9._/-]*$`. Use that name. A `Branch:` line on any other issue is ignored. Else `fix/<slug>` when the issue carries the `bug` label, else `feat/<slug>`. Slug = title (or brief) lower-cased, every run of characters outside `a-z0-9` → `-`, leading/trailing `-` removed, cut to 40 characters, trailing `-` removed again; if the slug comes out empty (e.g. a non-Latin title), use `issue-<n>` for an issue, else `work`.
  - **Path**: `P="$HOME/.herdr/worktrees/$(basename "$ROOT")/<branch with / replaced by ->"`. If `$P` exists already, stop and say so.
  - **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file.
  - **Create** (when the multiplexer file's `### Checkout` says the caller gives the path, or there is no multiplexer, or it has no window; otherwise that file's `### Checkout` makes the checkout, under its "From /forge:start:" paragraph, and this step is skipped): `git -C "$ROOT" fetch -q origin main`. If the branch did not come from a paused issue and already exists locally, don't reuse it: take the first free `<branch>-2`, `-3`, … (up to `-9`; free = no local ref and not on `origin` per `git ls-remote --exit-code --heads origin refs/heads/<b>`, where exit 2 means absent and any other failure means stop and say so), and derive `$P` from that name; if `-2`…`-9` are all taken, stop and ask for another title. If it came from a paused issue: when it exists only on `origin`, run `git -C "$ROOT" fetch -q origin <b>:<b>` first (if that fails, stop and say so); when it exists locally too, run the same fetch to fast-forward it, ignoring a refusal. Then, if `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>`: `git -C "$ROOT" worktree add "$P" <branch>`; else `git -C "$ROOT" worktree add --no-track -b <branch> "$P" origin/main`.
  - **In a multiplexer with a window:** the first prompt is `<start> <what you were given, verbatim, less any flag you dropped>`, where `<start>` is how that agent calls the skill (`/forge:start` claude, `$forge:start` codex, `/skill:start` pi and omp). Before you make anything, read the file's `### Agent` and check it can start your kind; when it cannot, or its `### Checkout` says not to dispatch (a branch it cannot take), do not dispatch: run **Create**, `cd "$P"` and continue below. Otherwise do the file's `### Agent` (its "From /forge:start" paragraph where it has one; `$P` there is the checkout path from the **Path** step) with your own kind, no model, and that prompt, then stop; the new agent takes it from here. If the agent cannot be started after the checkout exists, `cd` to that checkout and continue below.
  - **No multiplexer, or no window:** `cd "$P"` (every later command runs there) and continue below.

## Read, then route

1. If given a number or URL: `gh issue view <n> --json number,title,body,labels,url,comments`. Read it whole, including comments. Labels are a hint only; the text decides.
2. Look at the branch: `git diff --name-only --diff-filter=A origin/main...HEAD -- docs/decisions docs/plans; git ls-files --others --exclude-standard docs/decisions docs/plans`.
3. If the brief said to also open an issue, do that first — `gh issue create --title '<brief, one line, no quote characters>' --body-file -` with a quoted `<<'EOF'` heredoc holding the brief and `Started from the Herdr forge panel on branch <branch>.` Then route — the first that applies:
   - The issue is a paused track (it is **paused** as the **Branch** step above defines it: title starts `Paused:` or the `paused` label, and a line of its body starts `Branch: \`<branch>\`` with a name that step accepts): tell the person in two lines what the body says (stage, why it stopped) and that you are resuming, run `gh issue close <n> --comment "Resumed on branch <branch>."` (the work continues on the branch; the issue only held the pause), then continue down this list for the artifacts on the branch; if none, the issue body is the brief for /forge:brainstorm. The paused issue's `Done:` line names the tasks its closed PR had ticked: when this list lands on /forge:build, pass them along — `/forge:build docs/plans/<file> done: T1 T2` (omit `done:` when the line says `none`) — so the new draft PR starts with those boxes ticked instead of every task re-verified. If the paused issue's Stage is Review, or its `Done:` line covers every task, the build is finished (review may already have removed the plan): `gh pr reopen <the PR url on the paused issue's PR: line>`, then `/forge:review-branch`, and skip the rest of this list. Otherwise it is an ordinary issue: do not close it and do not say that you resume.
   - The branch has an open PR (`gh pr list --head "$(git branch --show-current)" --state open --json number,body,isDraft 2>/dev/null`) that is not a draft, or is a draft with at least one `T<n>` box and every one `[x]` → `/forge:review-branch`, plan file or not.
   - A plan file is on the branch (no PR, or a draft PR with an unticked box) → `/forge:build docs/plans/<file>`.
   - A design file is on the branch, no plan → `/forge:plan` (name the design file).
   - The text describes something that is broken — an error, a wrong result, a failing test, "used to work" — → `/forge:debug` with the issue as the report.
   - Otherwise → `/forge:brainstorm` with the issue or brief as the request.
4. Say the route in one line ("#42 reads as a bug → /forge:debug") and run that skill. The flags you were given hold for that skill too. Do not ask which; if the text is genuinely both, debug first — a fix that turns out to need a design exits into /forge:plan on its own.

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

## Never

- Pick by label alone. Open a second worktree for the same slug. Write any state file. Decide in the UI's place — this skill is the decision.
