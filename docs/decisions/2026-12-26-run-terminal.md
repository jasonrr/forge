# Open a run’s terminal in Home
> Superseded in part (2026-12-26): Terminal now opens a reusable worktree shell. See [A shell in the run’s worktree](2026-12-26-worktree-shell.md).

## Problem

People need to see and use the running agent’s terminal without leaving the run or losing their place in Peek.

## Chosen approach

Approved on 2026-12-26 for both sizes of the Track page.

    Overview  Chat  [Terminal]  Plan  Design  PR
    Codex · forge                    Pop out ↗
    ┌─────────────────────────────────────────┐
    │ › Add search to the tracks list         │
    │ • Ran node --test home/track.test.js    │
    │ › ▏                                     │
    └─────────────────────────────────────────┘

    [Overview]  Chat  Terminal  Plan  Design  PR
    Linked issues
    #982  Search tracks by title        Open ↗

Use the shared tabs and current live agent from Open agent. Frame the interactive browser terminal only on Terminal. Pop out opens the same address in a new tab, including for first sign-in. Name the reason when unavailable. Use the existing person-terminal configuration and attach links (2026-12-25-browser-terminal-install-step, docs/install.md). Herdr desktop and tmux target a terminal directly. The Herdr TUI opens its picker instead. Keep Chat and Open agent. Only allow configured terminal origins in Home’s frame policy, keeping the mockup sandbox and release page restrictions. Verified locally that ttyd returned 401 without credentials and 200 with them, with no frame restriction.

Move issue links, states and load errors to Overview alongside the plan, superseding the Issues tab in 2026-12-12-web-home-track-page. Old links open Overview. Check the narrow Peek as well as phone and desktop widths (Home UI and server learnings).

## Cut and why

No new terminal service or password handling. The browser connects directly to the existing one.

## Open questions

None.

## Deviations

- T1 commit e219471d — deviation: follow-ups dfd42a79 and b61829ee cover the Peek animation fixture and a multiplexer outage — not fixed: none
- review commit e903106e — deviation: the Home adapter now distinguishes a current agent listing from a retained one, independently of window status. Terminal rejects unavailable worktrees and tmux sockets the installed browser terminal cannot target — not fixed: none
- review commit 38755ac2 — deviation: a timed-out poll now withholds its terminal address until a successful read. A separately configured ttyd must target the same default server as Home — not fixed: none
