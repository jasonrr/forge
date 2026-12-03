# Merge conflicts

## Problem

Nothing in muster ever merges the base branch into a run's branch. When the base moves and a finished pull request conflicts with it, Merge fails, and a send-back fails too: a shut-in coder has a read-only git directory and no network. The run stalls until someone merges by hand. Seen live on 2026-12-02 and 2026-12-03 (PR #218, PR #229, issue #222).

## Chosen approach

The human chose on 2026-12-03 that muster starts this by itself, in a fresh copy, with its own shut-in coder and reviewer. No notification channel needs an agent behind it.

A conflict is fixed by a **new pipeline run** with its own card, branch and worktree. The finished run's worktree is never touched.

1. **Notice.** The flush looks at each closed run whose pull request is open, at most every 5 minutes. When GitHub says `mergeable: CONFLICTING`, muster starts one conflict run for that pull request head. UNKNOWN is neither yes nor no. None when the human's last answer for that head is "Leave PR open".
2. **The merge is a commit, not a state.** In the clone, `git merge-tree --write-tree` merges the base into the pull request's head. Its tree holds the conflict markers. `git commit-tree` makes it a commit with both parents, and the run's new branch starts there. No MERGE_HEAD ever exists, so nothing can be left half done.
3. **One pipeline task.** The shut-in coder resolves the files that git names, and the conflicts with no markers (a file one side deleted). The check is the finished run's own verify command, and no marker left. The shut-in reviewer reads `git diff <marker commit>..HEAD`, which is exactly the resolution. The pipeline's fix rounds, retries and questions apply as they are.
4. **Nothing is pushed before the review passes.** The run opens no pull request and pushes no branch of its own.
5. **Land.** Muster makes one merge commit from the reviewed tree, with the pull request's old head and the merged base commit as parents. The marker commit is never pushed. The push names the old head (`--force-with-lease=<branch>:<head>`), so it is refused when anyone else has pushed. Then the run is closed as out of date, and the next look starts again from the new head.
6. **The finished run's builder is not disturbed.** A conflict run neither starts nor lands while that builder works, a send-back is under way, or its worktree holds changes or commits that are not on the pull request. It waits for the next flush.
7. **Then the pull request is reviewed and decided as after any revision.** The human is told that it can merge again. The merge into the base stays the human's tap or the repository's merge rule.
8. **A failure asks.** The pipeline's question offers Retry or Stop. Stop leaves the pull request as it was. When the run cannot start, the finished run's card says why: at once when the launch is refused, after an hour for any other cause. At the end, or at Stop, the copy is removed. At Stop its work is first saved as a patch.

## Cut and why

- Resolving in the finished run's worktree (the first build of this, PR #230 up to 69556e0): three reviews each found a new way for the half-done merge to strand the run.
- The coordinator doing the merge: a machine or a channel with no agent would get no fix.
- Updating a branch that is only behind its base: it can merge as it is.
- Runs started from an issue by the poller (`kind: issue`): they have no run.json, and their builder can push.

## Cost

One more step in the pipeline (land) and one more key in run.json (what the run lands on). A base that moves often can need more than one conflict run for a pull request.

## Open questions

None.

## Deviations

- build commit e9d4791 — deviation: `decisions.held_back` is not used, because it also counts a send-back, which is issue #222. Landed and outdated runs are archived, not done: a done card would be listed as a build to review. — parked: none
- build commit e9d4791 — deviation: the marker check looks for the two commit ids git writes into its markers, in all tracked files, so no file name needs quoting. — parked: none
- review commit 880f5e4 — deviation: the repository's prepare command runs on the base's files, not on the files with conflict markers. A dependency the pull request adds is not installed, so its check can fail and ask. — parked: none
- review commit 880f5e4 — deviation: a conflict GitHub reports and git does not find goes through the same run. — parked: none
