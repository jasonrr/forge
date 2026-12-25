# Track progress independently of automatic skill selection

## Problem

In a linked worktree with `routing: off` and `tracking: on` on main, a Claude PermissionRequest never reached a fake muster. Both event reporting and Claude question handling in hooks/track.sh test routing. The Herdr TUI, Orca and tmux Track instructions also release the binding when routing is off.

## Chosen approach

Use an explicit `tracking: on` or `tracking: off` in the same dev-loop file. Preserve the old routing choice for existing files until setup writes both settings. Only routing controls automatic skill instructions. Only tracking controls Full access reporting, its question handling and native binding. Keep the main-branch reader and resolve the owner before checking tracking. Setup asks separately and recommends tracking on for Home. No changes to running agents, installed plugins or sandboxed work.

## Cut and why

No separate store, automatic migration or new protocol. The settings screen has a separate review.

## Open questions

None.

## Deviations

- T1 commits 3b8a0d8d, eb469873 and 9d4520d4 — deviation: the reader also refuses common misspellings such as `tracking off # disabled` so a mistaken opt-out cannot inherit automatic routing — not fixed: none
