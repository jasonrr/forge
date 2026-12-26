# Remove finished worktrees together

## Problem

A finished track keeps its worktree and its agent until the person removes the worktree. On 26 December 2026, 29 finished tracks on one machine still had both, and the agents held about 20 GB of memory. The person did not remove them, because it is too much work:

- Done this week had 123 rows, and nothing marked the 29 that still had a worktree.
- Remove worktree is behind the arrow of each row, one track at a time.
- 10 of the 29 offered Open agent and no Remove worktree. Their agent still holds a question, although the change is merged and live (`nextStep` in `home/model.js` looks at the agent before `merged`; `relayWaiting` already says such a question no longer counts).
- A removal does not stop the agent. The engine sweep in pull request #1003 stops only an idle one, 30 minutes later.

## Chosen approach

Mockup: `docs/decisions/2026-12-26-remove-finished-worktrees-mockup/done.html`. All three parts ship.

1. **One button on Done this week**, "Remove worktrees…", with the count of tracks that still have one. It is not drawn at zero. It covers the rows in sight, so the repository filter and the search narrow it. Rows of another machine are left out: they are removed in that machine's Home.
2. **A dialog lists them, all ticked**, with one box for all. A row whose agent holds a question says so. The red button names the count. This dialog is the only confirm.
3. **Home removes them one after another** with the removal it has (`removeWorktree` in `home/actions.js`), and every check runs again for each: never with force, and a folder with unsaved files or commits on no branch is kept. One that is kept never stops the next. A toast shows the progress; the last one counts the removed and names each kept one with its reason.
4. **A merged track with a waiting agent offers Remove worktree**, on its row too. A track whose agent works, or whose state is unknown, does not, and is not in the list.
5. **A removal stops the track's relay** (`muster relay end`), after git removed the folder, for one row and for many. The tap is the person's own. The agent's transcript stays. An agent in a terminal stays open, as today.

The sweep of pull request #1003 stays: it covers a worktree that was removed by hand or by a skill.

Followed: `2026-12-23-home-idle.md`, the rule that a Full access worktree is the person's (the engine never removes it), #915 (no agent opens for a removal), #663 (never with force).

## Cut and why

- Automatic removal some days after the release: it breaks the rule that the worktree is the person's. One button a week is enough.
- Tick boxes on every row of the list: 94 of the 123 rows have nothing to remove.
- Folder sizes: reading them is slow, and nobody decides by them.
- A keyboard key: a removal is never on a key.

## Open questions

None.

## Deviations

- T1 commit 5c4db1c2 and the one after it — deviation: a toast that names an agent that did not stop stays open; a relay that is gone or works in another worktree counts as nothing to stop — not fixed: none
- T2 commit c477ff78 and the one after it — deviation: a failed read of the agents keeps that worktree; a tap whose connection was lost leaves its message for the next page; a kept branch or a relay end that failed is named in the toast — not fixed: none
- T3 commit 8cd22bb1 and the one after it — deviation: the dialog has no `small` class; the pressed button says "Removing 29 worktrees…" until the first step; its review is part of the whole-branch review — not fixed: none
- review commit 8fa2d5b9 — deviation: every removal, also of one row, keeps the worktree when Home could not read its agents, when its agent has a question that the button did not show, or when another worktree is inside it; the ticks are locked while the removal runs. The list sends "has a question", not which one: a second question that comes after the list opened is not told apart — not fixed: none
