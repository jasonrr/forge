---
name: setup
description: One-time, consent-gated setup of the dev loop for this repo — asks before enabling session routing, proposes repo-specific reviewer lenses, then writes .claude/dev-loop.md. Use when the user asks to set up, enable, or configure the dev loop, or when another loop skill suggested it.
---

# Setup

You are configuring, never assuming. This skill writes one file in the repo — `.claude/dev-loop.md` in the main checkout (`dirname "$(git rev-parse --path-format=absolute --git-common-dir)"`), never a linked worktree's, which nothing reads, only after the user approves its exact content — plus the ignore lines in step 5. Section 3b may write one more, outside the repo, with its own yes. Never touch `.claude/settings.json`, Claude Code's own global config, or anything else, except the muster config file of section 3b, with its own yes. Ask every question of the user (use AskUserQuestion when available).

## 1. Current state

Look for both files in the main checkout, as every path in these steps is: a linked worktree has no copy of an ignored one, and a file you do not see is one you would overwrite.

If `.claude/tally-dev-loop.md` exists and `.claude/dev-loop.md` does not, offer to rename it to the new name (the loop reads both; the new name is just clearer) — `git mv` if the file is tracked, plain `mv` otherwise; if `.gitignore` or `$(git rev-parse --git-path info/exclude)` lists the old name, add `.claude/dev-loop.md` beside it so the renamed file stays ignored — and then continue with the existing-file flow. If `.claude/dev-loop.md` already exists, show it and ask what to change — routing on/off, tracking on/off, build model, the models of Codex, pi and omp (section 3a), lens edits, which answer is offered first when work starts (section 3b), how much an agent may decide without them (section 3c) — then apply just that and stop. A file written before the `build-model` or `mode` key existed simply lacks it; offer to add it. When changing routing on an existing file without `tracking:`, first materialize its prior effective tracking (`on` only for exact `routing: on`, otherwise `off`) so routing changes do not change consent. Change tracking only when requested. The full flow below is for first-time setup.

## 1b. GitHub — required

The loop keeps its state in git and GitHub: designs and plans are committed files, the build's ledger is a draft PR, follow-ups are issues. Run `gh auth status` and `git remote get-url origin`; if either fails or the remote is not GitHub, stop and tell the user the loop needs a GitHub remote and a logged-in `gh`.

## 2. Routing — ask first

Show the user the exact block the hook injects: read `hooks/routing.md` in this plugin — `../../hooks/routing.md` relative to the directory this SKILL.md is in — and print it verbatim. It is the single copy; the hook and the pi extension both read that file.

And the mechanism in one sentence: the forge plugin's SessionStart hook emits this into every session in this repo, only while this file says `routing: on`; deleting the file or setting `routing: off` disarms it. Then ask: enable routing? Decline → the file gets `routing: off`; they can still want lenses. Separately ask whether Home may track Full access activity (progress, questions and replies), recommending on for Home; write `tracking: on` only with consent, otherwise `tracking: off`.

## 3. Build model — set the default

`/forge:plan` dispatches a build session into its own pane. Launched bare, a Claude-kind
agent takes its model from the user's global `~/.claude/settings.json`, so the build session lands
on whatever model that names — usually the most expensive one. The build session only dispatches,
verifies and adjudicates; the plan already pins a model per task for the coders who do
the work.

Ask (use AskUserQuestion when available) which model build sessions should default to: `opus` (recommended
default), `sonnet` (right when plans pin every task to sonnet or haiku), or `fable`. Write the
answer as `build-model: <value>`.

Say what the key is, in one line: it is the **default offered at dispatch, not a lock** —
`/forge:plan` shows it prefilled and the human can override it per build. Claude uses the name as its model. Codex, pi and omp use the model their line from section 3a gives the name, and start with their own default model when there is none.

## 3a. Models for Codex, pi and omp

Ask (use AskUserQuestion when available, multiSelect) which other agents you run forge in: Codex, pi, omp, or none. For each one picked, ask one free-text question (the answer typed as Other): its models as entries `<name>=<model>` separated by spaces, for any of `haiku`, `sonnet`, `opus` and `fable`, with an example such as `sonnet=gpt-5.4 opus=gpt-6.2-sol`. A name left out keeps that agent's default for it. For pi and omp, require `provider/model` (for example, `openai/gpt-5.4`), with both parts nonempty. If either part or the slash is missing, explain that a bare model lets the agent pick its own provider, and ask again before writing that mapping. Drop any name that is not one of the four, and say so. Write one line per agent that got at least one model, in this order: `haiku`, `sonnet`, `opus`, `fable`:

    codex-models: sonnet=gpt-5.4 opus=gpt-6.2-sol

The lines are `codex-models:`, `pi-models:` and `omp-models:`. No agent picked writes no line.

Say what the lines are, in one line: in that agent, reviewers use the `sonnet` model and the build session the model that the `build-model` name gives; a missing line or name keeps the agent's own default.

## 3b. Handing work over (only when it can be)

Run `muster status --json >/dev/null 2>&1`. If it does not exit 0, ask nothing here and write no `build-with` line, except for the last paragraph of this section. Otherwise ask (use AskUserQuestion when available) which answer the loop should offer first when a skill asks "Where does it work?": **Full access** (the default) or **Sandboxed**. Give each the sentence the **Starting a run** section of /forge:plan gives it. Write the answer as the exact line `build-with: full-access` or `build-with: sandboxed`: **Full access** is `full-access`, **Sandboxed** is `sandboxed`.

Say what the key is, in one line: it is the answer offered first, not a lock. /forge:brainstorm, /forge:plan, /forge:debug, /forge:start and the Herdr panel read it through `hooks/dev-loop.sh`.

If `command -v muster` succeeds, `muster status --json` fails and `${MUSTER_HOME:-$HOME/.muster}/config.toml` does not exist, the engine is installed and not set up. Offer to write that file. Show the exact content and get a yes first. This is the one file outside the repo this skill may write, and never when it already exists. Then run the two commands at the top of this section again.

    repos = ["<owner>/<name>=<ROOT>"]
    approver_login = "<gh api user -q .login>"
    approver_id = <gh api user -q .id>
    multiplexer = "<herdr-core when $HC_TERMINAL_ID is set, herdr when HERDR_ENV=1, else ask: herdr, orca, herdr-core, tmux or rex>"

## 3c. How much an agent decides

Ask this whether or not section 3b asked anything: the mode also holds for work done in a session (Full access). Ask (use AskUserQuestion when available), in exactly these words:

> How much may an agent decide without you?
>
> - **Ask** (default). It asks you each question.
> - **Auto.** It takes the usual answer for small questions. The design and the merge stay yours.
> - **Yolo.** It also merges when the tests and the review pass.

Write the answer as the exact line `mode: ask`, `mode: auto` or `mode: yolo`.

Say what the key is, in one line: it is the mode every skill and the Herdr panel start from, not a lock. A mode the human says in a session, or `--mode` on /forge:start, wins over it.

## 4. Reviewer lenses — scan, propose, confirm

Read the repo before proposing: CLAUDE.md (especially invariants / gotchas / "do not fix" sections), migration dirs or persisted formats, auth and input-parsing surfaces, protocol surfaces (MCP, APIs), UI/TUI code. Propose 2–3 lenses (a branch review runs only the first three in file order), one line each — `name: charter`, where the charter says what to attack and what counts as p1 for that lens. Always include `correctness` and `simplicity` (simplicity findings cap at p2). Add an `invariants` lens whenever the repo documents frozen contracts — its charter IS that list, compressed. Confirm with the user (AskUserQuestion multiSelect when available, user can edit via Other).

## 5. Write and recap

Show the complete file content, get one final yes, then write `.claude/dev-loop.md`:

    # dev loop
    routing: on
    tracking: on
    build-model: opus
    codex-models: sonnet=gpt-5.4 opus=gpt-6.2-sol
    build-with: full-access
    mode: ask

    ## Lenses
    - correctness: ...
    - invariants: ...
    - simplicity: ...

The `build-with` line is there only when section 3b asked. A `<kind>-models:` line is there only for an agent section 3a got models for.

Recap in two lines: what was written and where; that `routing: off` stops routing and `tracking: off` stops tracking; removing the file stops both.

Then ask (use AskUserQuestion when available) whether to gitignore or commit the file:

- **Gitignore (default)** — add `.claude/dev-loop.md` to `.gitignore`. The loop stays personal to this checkout. This is the safe default because committing it means every teammate who *also* has the forge plugin gets the `<dev-loop>` block injected into their sessions on clone — arming routing for them without their own consent, which is exactly what the rest of this setup is careful to ask about first. (For a purely local ignore that doesn't touch a shared `.gitignore`, use `$(git rev-parse --git-path info/exclude)` instead.) On a new machine a gitignored file isn't cloned, so this repo needs `/forge:setup` again there.
- **Commit** — the whole team shares one loop. Choose this only when everyone works in this repo with the forge plugin and wants the same routing + lenses. Teammates without the plugin just see inert markdown. A committed file counts once it is on main: until then it sets nothing. In a repository with no remote whose main branch is neither `main` nor `master`, it counts only when `git config init.defaultBranch` names that branch: tell the user to set it.

Either way, make sure `.claude/worktrees/` and `.claude/dispatch-log.md` are ignored — the loop's build checkouts and dispatch log, never committed. Without this they show as untracked in the main checkout. Add any that are missing to the same file the user chose above (`.gitignore`, or `info/exclude` for a local-only ignore; `.gitignore` when they chose Commit), and show the lines you added.
