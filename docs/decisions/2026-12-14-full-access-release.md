# The release of a change that a Full access run merged is followed

Paths are from `engine/muster/` unless they start with another folder. From issue #453 and the human's answers on it (2026-12-13). Followed: `docs/decisions/2026-12-09-full-access-engine-record.md` (a Full access run has no stored state; its state is worked out by `track.answer`), `2026-12-08-run-state-five.md` (who is taken in for a release), `2026-12-13-facts-in-fields.md` (no fact is read from words; this design reads the pull request's state from `pr.json`), and the human's rule that a state table ships with a walk through real code.

## Problem

A Sandboxed run whose pull request merges gets a Release request, is followed through the deploy, and its row says when the change is live. A Full access run ends at "merged": `release.discover` (`release.py` :290) never takes it in, `status.ours` (`status.py` :54) hard-codes `"release": None`, and `track.sweep` (`track.py` :578) retires the run when its worktree is gone. So after a Full access merge the human releases with `scripts/publish.sh`, and muster does not know about that release. This repository deploys from `production`, and most of its work is Full access.

## Chosen approach

No new record, no stored state and no new step in the flush. The release record (`release/<owner>__<name>.json`) already follows a change by its run's id; a Full access run is let into it, and three places read it.

1. **Taken in** (`release.discover`). A Full access run that is not retired is taken in when its own reading of the pull request (`runs/<id>/pr.json`, written by `track.read_pr`) says `merged`. That reading does not care who merged: the Merge tap, the agent's `gh pr merge`, or a person on GitHub. From there the code is the one a Sandboxed run uses: the pull request is read once for its merge commit, the change is added, and `release.take` follows the repository's `release_rule` (ask, by itself, or never). A repository with no `deploy_branch` is untouched.
2. **The row** (`track.answer`, the one function that works out a Full access run's state). When the run has a change in the release record, its state, actor and words come from that change, by the same table and the same functions as for a Sandboxed run (`release.AS_STATE`, `release.words`): `merged` with the Release request (the human acts), `releasing` (`🚀 PR #n merged · production deploys · following the deploy`), `live` (`✅ Live · PR #n on production · checked hh:mm`), `not-live`, `not-released`. `track.ROWS` gains those rows. `status.ours` gives `release.public(card)` in place of `None`. Home's JavaScript does not change: it already knows these states (`herdr/mods/forge/model.js` :86) and ties a request to a row by the run's id (:98). One contract fixture for such a row is added under `engine/tests/contract/status/`.
3. **The row stays until the release is settled** (`track.sweep`). A run whose worktree is gone is not retired while its pull request reads `merged` and its release is not settled: `release.awaited` (not taken in yet) or `release.owns` (on its way, or not live and unanswered), the two functions that already hold cleanup for a Sandboxed run. Before that test, a run whose worktree is gone and whose reading is not `merged` is read from GitHub once more (`read_pr(force=True)`), so a worktree removed directly after the merge does not lose the merge. When the release is settled and the worktree is gone, the run is retired as today. While the worktree stays, the row stays in Done with the release's words, as a merged run does today.
4. **The Merge tap** (`decisions._merge`, the branch of a Full access run) reads the pull request again after the merge (`track.reread`), so the next flush takes the run in and no minute is lost.
5. **The check.** `tests/test_track_walk.py` walks each new row through real code (merged and asked, Release now, the deploy, live, not live, Don't release), each also with the worktree removed, and `test_every_row_was_walked` fails for a row nobody walks. `tests/test_track_merge.py` :205 (`test_the_tap_merges_and_no_release_follows`) changes to its opposite. One test proves that `release.follow_states` writes nothing into a run with no stored state.
6. **Words for agents.** `AGENTS.md` (Shipping) says that a Full access merge gets a Release request too, so "ship it" answers that request, and `scripts/publish.sh` is only for a machine with no muster. `docs/decisions/2026-12-09-full-access-engine-record.md` gets one line that points here ("the run ends at merged" no longer holds).

**Cost, in one paragraph.** This adds no process, no state machine and no second copy of state. It adds five rows to `track.ROWS`, one rule in `track.sweep` and one branch in `release.discover`. The effect you will see: in this repository each Full access merge puts the standing Release request in Needs you (one request for the repository, not one for each pull request), and a merged row stays until you answer it.

## Cut and why

- **A stored state for a Full access run:** it would be a second copy of what `track.answer` and the release record already say.
- **Activation after a Full access merge** (the Merge tap of such a run skips `activate`): not asked for (issue #453).
- **A pull request merged after its run was retired** (the worktree was removed while the pull request was still open): no run is left to show it. Its change goes out with the next release.
- **Runs retired before this change** (today's merges too): not taken in. Only a run that is not retired is read.
- **Cleanup of the worktree:** a Full access run's worktree and branch stay the human's (`cleanup.py` :1120).
- **Issue #563** (the result of a release for a Sandboxed run that is gone) is not fixed here.

## Open questions

- None. The four answers on issue #453 settle what is followed, which merge counts, how long the row stays, and the words.

## Deviations

- T1 commit 99e03137 — deviation: none — not fixed: none
- T2 commit 7e907a70 — deviation: none; review p3 left as is: when GitHub does not answer, the sweep of a run with a lost worktree asks it twice, and the run stays as it must — not fixed: none
- T3 commit 1b8ed9ca — deviation: none — not fixed: none
- T4 commit 28a19b34 — deviation: none — not fixed: none
- review commit 2d2e9c8c — deviation: when the deploy branch already holds the merged changes (`scripts/publish.sh` released them before muster read the merges), one Release request lists them all; the plan's words "can ask once" were true for one run only, and each run got its own request. A change that joins an ended deploy whose cards were replaced reads as that deploy ended, not as releasing — not fixed: https://github.com/jasonrr/forge/issues/590, https://github.com/jasonrr/forge/issues/591, https://github.com/jasonrr/forge/issues/592, https://github.com/jasonrr/forge/issues/593
