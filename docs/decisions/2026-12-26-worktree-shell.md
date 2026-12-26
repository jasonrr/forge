# A shell in the run’s worktree

## Problem

Terminal shows the agent’s conversation again. Runs started in Forge can have a working folder and no agent terminal at all.

## Chosen approach

Approved on 2026-12-26. In Run and Peek use the same tab and Pop out control as 2026-12-26-run-terminal, with this content.

    Overview   Chat   [Terminal]   Plan   Design   PR
    Shell · forge                         Pop out ↗
    ┌───────────────────────────────────────────────┐
    │ worktree-shell % git branch --show-current    │
    │ feat/worktree-shell                           │
    │ worktree-shell % ▏                            │
    └───────────────────────────────────────────────┘

On first visit open a normal interactive shell at the worktree root using the configured browser terminal, independent of agent kind or presence. The shell has the person’s permissions and edits the same files as the run. Reuse it across tabs, refreshes, concurrent visits and Pop out. Leaving the view keeps commands running. Exit ends it. A later visit can start another. Keep Chat and Open agent unchanged.

Home resolves the current run and worktree on the server before starting a shell. Do not start one in a missing or replacement worktree, the main checkout as a fallback, or a sandbox without a local checkout (2026-12-16-worktree-unavailable). The existing browser terminal handles authentication and display (2026-12-25-browser-terminal-install-step). Use its multiplexer’s native named shell. Locally verified that hc run with a name and cwd starts zsh there and refuses duplicate live names. The Herdr TUI still requires choosing the named workspace. Test both page sizes and narrow Peek per Home UI and server learnings.

## Cut and why

No new daemon, shell registry or separate agent view. The multiplexer holds the shell and its name. No process starts just because Home reads a row or refreshes its data.

## Open questions

None.

## Deviations

- T1 commit c3169d47 — deviation: follow-up 2dc9c8ae keeps an open tab with the visited run and checks the Git directory before launch — not fixed: none
- review commit 8f0eadce — deviation: check the Git backlink to reject swapped folders and include directory identity so a replacement worktree without an owning run gets a fresh shell — not fixed: none
