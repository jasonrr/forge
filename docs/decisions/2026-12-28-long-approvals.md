# Review long approvals in Home

## Problem

A multiline Codex approval filled the track header in Peek. The status preview ended at 300 characters, and that limit also removed Allow and Deny. The person could answer only in the terminal.

## Chosen approach

In Peek and on the full page, collapse long questions and status messages to one line. A chevron reveals the rest. Keep each command with its controls, with the full command redacted for display. When Home cannot deliver the answer, say “Answer in terminal”.

    ▸ Needs you · Bash: set -e…
    ▾ Needs you · Bash: set -e
                  set -C
                  cat > .forge-brief.md <<'EOF'
                  …
                  [Allow] [Deny]
    ▸ Working · Running the Home tests…

Keep the compact status preview separate from the approval. Follow the track headers decision (2026-12-27) and the agent inbox decision (2026-12-20). Keep the exact command match on the Codex server and clear only the confirmed request. As the harnesses learning on Codex command matching explains, the hook and the server represent the command differently.

## Cut and why

Skip timestamps. They cannot restore missing controls. Keep the existing answer path and its protection against changed commands and parallel activity.

## Open questions

None.

## Deviations

- T1 commit 2b46b1c0 — deviation: none — not fixed: none
- T2 commit cef02acd — deviation: none — not fixed: none
