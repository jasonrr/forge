---
name: setup
description: One-time, consent-gated setup of the dev loop for this repo — asks before enabling session routing, proposes repo-specific reviewer lenses, then writes .claude/dev-loop.md. Use when the user asks to set up, enable, or configure the dev loop, or when another loop skill suggested it.
---

# Setup

You are configuring, never assuming. This skill writes one file — `.claude/dev-loop.md` at the repo root, only after the user approves its exact content — plus the ignore lines in step 5. Never touch `.claude/settings.json`, global config, or anything else. Ask every question of the user (use AskUserQuestion when available).

## 1. Current state

If `.claude/tally-dev-loop.md` exists and `.claude/dev-loop.md` does not, offer to rename it to the new name (the loop reads both; the new name is just clearer) — `git mv` if the file is tracked, plain `mv` otherwise; if `.gitignore` or `$(git rev-parse --git-path info/exclude)` lists the old name, add `.claude/dev-loop.md` beside it so the renamed file stays ignored — and then continue with the existing-file flow. If `.claude/dev-loop.md` already exists, show it and ask what to change — routing on/off, builder model, lens edits — then apply just that and stop. A file written before the `builder-model` key existed simply lacks it; offer to add it. The full flow below is for first-time setup.

## 1b. GitHub — required

The loop keeps its state in git and GitHub: designs and plans are committed files, the build's ledger is a draft PR, follow-ups are issues. Run `gh auth status` and `git remote get-url origin`; if either fails or the remote is not GitHub, stop and tell the user the loop needs a GitHub remote and a logged-in `gh`.

## 2. Routing — ask first

Show the user the exact block the hook injects: read `hooks/routing.md` in this plugin — `../../hooks/routing.md` relative to the directory this SKILL.md is in — and print it verbatim. It is the single copy; the hook and the pi extension both read that file.

And the mechanism in one sentence: the forge plugin's SessionStart hook emits this into every session in this repo, only while this file says `routing: on`; deleting the file or setting `routing: off` disarms it. Then ask: enable routing? Decline → the file gets `routing: off`; they can still want lenses.

## 3. Builder model — set the default

`/forge:plan` dispatches a build controller into its own pane. Launched bare, a Claude-kind
agent takes its model from the user's global `~/.claude/settings.json`, so the controller lands
on whatever tier that names — usually the most expensive one. The controller only dispatches,
verifies and adjudicates; the plan already pins a model per task for the implementers who do
the work.

Ask (use AskUserQuestion when available) which model build controllers should default to: `opus` (recommended
default), `sonnet` (right when plans pin every task to sonnet or haiku), or `fable`. Write the
answer as `builder-model: <value>`.

Say what the key is, in one line: it is the **default offered at dispatch, not a lock** —
`/forge:plan` shows it prefilled and the human can override it per build. Only Claude- and
Pi-kind panes consume it; other agent kinds launch bare, as today.

## 4. Reviewer lenses — scan, propose, confirm

Read the repo before proposing: CLAUDE.md (especially invariants / gotchas / "do not fix" sections), migration dirs or persisted formats, auth and input-parsing surfaces, protocol surfaces (MCP, APIs), UI/TUI code. Propose 2–3 lenses (a branch review runs only the first three in file order), one line each — `name: charter`, where the charter says what to attack and what counts as p1 for that lens. Always include `correctness` and `simplicity` (simplicity findings cap at p2). Add an `invariants` lens whenever the repo documents frozen contracts — its charter IS that list, compressed. Confirm with the user (AskUserQuestion multiSelect when available, user can edit via Other).

## 5. Write and recap

Show the complete file content, get one final yes, then write `.claude/dev-loop.md`:

    # dev loop
    routing: on
    builder-model: opus

    ## Lenses
    - correctness: ...
    - invariants: ...
    - simplicity: ...

Recap in two lines: what was written and where; that `rm .claude/dev-loop.md` (or `routing: off`) undoes everything.

Then ask (use AskUserQuestion when available) whether to gitignore or commit the file:

- **Gitignore (default)** — add `.claude/dev-loop.md` to `.gitignore`. The loop stays personal to this checkout. This is the safe default because committing it means every teammate who *also* has the forge plugin gets the `<dev-loop>` block injected into their sessions on clone — arming routing for them without their own consent, which is exactly what the rest of this setup is careful to ask about first. (For a purely local ignore that doesn't touch a shared `.gitignore`, use `$(git rev-parse --git-path info/exclude)` instead.) On a new machine a gitignored file isn't cloned, so this repo needs `/forge:setup` again there.
- **Commit** — the whole team shares one loop. Choose this only when everyone works in this repo with the forge plugin and wants the same routing + lenses. Teammates without the plugin just see inert markdown.

Either way, make sure `.claude/worktrees/` and `.claude/dispatch-log.md` are ignored — the loop's build checkouts and dispatch log, never committed. Without this they show as untracked in the main checkout. Add any that are missing to the same file the user chose above (`.gitignore`, or `info/exclude` for a local-only ignore; `.gitignore` when they chose Commit), and show the lines you added.
