# Show when a worktree can be removed

For #1096, Home showed a stopped Full access debug chat as needing an answer even though the person had closed the issue as not planned. The track has no issue link. Its branch name cannot establish which issue was closed. A previous merge without a release stayed in Needs you because the person owns cleanup.

Keep removal manual, as agreed in the December 28 end-of-run decision. Put settled merges in Done and make optional cleanup visible. Keep real release decisions and pending work visible. An idle Full access chat with a clean worktree, no commits ahead, no PR and no pending question should offer Reply and confirmed Remove worktree together. Show those choices in the status and explain them in the open row. Keep the current confirmation and Git checks. Do not change the agent or delete any folder automatically.

## Deviations

- T1 commits de3b7c61 and 128f79b8 — deviation: Chrome clipped the longer button label at 390 and 1280 pixels, so the button says “Reply or end” and the expanded row spells out “Remove worktree”. Herdr reports the idle terminal as done, which also qualifies. — not fixed: none
- Review commits e695e601 and 3119d015 — deviation: linked Homes needed the new status in their allowed list. A restored repository keeps its base separately. Cleanup reads it there and refuses when it is missing. — not fixed: none
