# Merge conflicts

## Problem

Nothing in muster ever merges the base branch into a run's branch. When the base moves and a finished pull request conflicts with it, Merge fails, and a send-back fails too: a shut-in coder has a read-only git directory and no network. The run stalls until someone merges by hand. Seen live on 2026-12-02 and 2026-12-03 (PR #218, PR #229, issue #222).

## Chosen approach

The human chose on 2026-12-03 that muster starts this by itself.

1. **Notice.** The flush looks at each closed ad-hoc or pipeline run whose pull request is open. When GitHub says `mergeable: CONFLICTING`, muster sends the builder a send-back by itself, through the same feedback request a tap makes. UNKNOWN is neither yes nor no: look again later. At most one for each pull request head. None when the human left that head open (`decisions.held_back`), or when a send-back for that head is open or under way.
2. **Merge outside the wall.** Just before any send-back is typed to a shut-in coder whose pull request conflicts, muster fetches the base and runs `git merge --no-commit --no-ff` in the run's worktree. The conflict markers stay in the files, and the prompt names the files. This is in the send path, so a human's or a coordinator's send-back gets it too (#222).
3. **The coder edits the files.** It needs no git command for that.
4. **The path that exists finishes it.** The turn end runs the verify command, commits (a merge commit, because a merge is in progress), pushes and opens the re-review. New: a file that still holds conflict markers is refused, never committed.
5. **A failure asks.** When the merge cannot start, the prompt cannot be delivered, or the coder stops without finishing, the human gets a request with choices, not only a blocked card.

A builder with full access can merge and push itself: it gets the same send-back, and muster does not touch its worktree.

Nothing is merged into the base. That stays the human's tap or the repository's merge rule.

## Cut and why

- A separate path for a merge with no conflicting lines: GitHub reports CONFLICTING only when lines conflict.
- A state file for conflicts: the feedback request already records the head it was for.
- Updating a branch that is only behind its base: it can merge as it is.
- Runs started from an issue by the poller (`kind: issue`): they have no run.json, and their builder can push.

## Open questions

None.
