# A second pull request of a Full access worktree is taken in, and a held change gives way to it

Paths are from `engine/muster/` unless they start with another folder. From issues #590, #591, #592 and #593 (the review of PR #589) and the human's three answers of 2026-12-14. Followed: `docs/decisions/2026-12-14-full-access-release.md` (the release record keeps one change for each run; `track.unsettled` keeps a run whose worktree is gone), `2026-12-13-facts-in-fields.md`, the section "full-access-release" of `docs/learnings.md` (test a "one request" rule with more than one run; read each place that takes the first entry of a list that can now be empty), and the human's rule that a state rule ships with a walk through real code.

## Problem

One Full access worktree can merge more than one pull request, one after the other, on the same branch. The run's reading (`runs/<id>/pr.json`, written by `track.read_pr`) names one pull request, and the release record keeps one change for each run. Four faults follow. In none of them is a commit lost (it goes out with the next release), but the run gets no Release request, or one that cannot work.

- **#590** `release.merged_own` keeps a newer merged pull request out while the run's change is `held`. PR #3 merges, Release now is refused (CI did not pass on its commit), #3 is held. PR #5 from the same worktree fixes CI and merges. The request still offers only #3 and is refused each time.
- **#591** `track.read_pr` picks one pull request, and an open one wins. PR #3 merges and PR #5 opens before the next read (about 3 minutes). The reading says #5, so #3 is never taken in.
- **#592** `track.unsettled` trusts a saved reading that says `merged` once the worktree is gone. PR #7 is settled; PR #9 opens and merges and the worktree is removed before the next read. The run is retired and #9 gets no request.
- **#593** `adhoc.launch_run` ends a Full access run whose worktree is gone and does not ask `track.unsettled`. A Sandboxed launch on the same branch name ends a run whose release is not settled.

## Chosen approach

No new record, no new state and no new step in the flush. Four small changes, one pull request.

1. **A held change gives way (#590; the human's answer).** In `release.merged_own` the test `old["state"] == "held"` goes. The rule is then: the run's newer merged pull request takes the place of its change, unless the change is that same pull request, or `release.owns` holds (merged, asked, deploying, or not live and not answered: there the human answers the older one first, as PR #589 settled, and that works), or the held change has a saved decision (a Release now tap on it is being performed). A tap on the old request that lands after the newer merge was read ends as out of date and releases nothing (`settle_standing`). `release.discover` already replaces the change; the request that offered the held change ends as out of date through `roll_up` and `standing`, and the new request's release carries the older commit.
2. **The reading names the newest merged pull request (#591).** `track.read_pr` saves one more field, `last_merged` (`{"number", "url"}`): the one that merged last of the run's own pull requests (the same filter as the pick), from the same GitHub answer. The pick does not change. A new `track.merged_of(pr)` gives it; for a reading saved before this change (no such field) it gives the reading itself when its state is `merged`, so no one-time step is needed. `release.merged_own` and `track.unsettled` ask `merged_of` in place of `pr["state"] == "merged"`. So a merged pull request is taken in while an open one is the pick. The row does not change: it is the open pull request's row, and the Release request of the merged one is in Needs you (the state that `test_a_second_pull_request_of_the_worktree_is_released_after_the_first` already walks in the other order).
3. **One more read before a run with no worktree is retired (#592).** In `track.unsettled`, when nothing keeps the run (no `release.owns`, no merged pull request that `release.awaited`), and the repository releases (the test `release.awaited` makes: a deploy branch, and a rule that is not `never`), GitHub is read once with `force` before the run is retired, also when the saved reading says `merged` (`read_pr` lets `force` pass its "merged and worktree gone" test). While that read fails, the run stays and the next sweep reads again, as today. Cost: one `gh pr list` (at most `decisions.CHECKS_WAIT`, 8 s) once for each run that is retired in a repository that releases.
   **Guard:** the forced read is not made when a younger Full access run of the same repository and branch exists (a worktree added again makes a new run: `track.make`, its nonce). Cut test: without it the older run takes in the pull request that the younger run merged: one commit, two changes, two rows. The forced read that PR #589 added has this fault already; the guard covers both. **Replaced at the review (the human's answer of 2026-12-14): see the review line under Deviations.**
4. **The launch is refused (#593; the human's answer).** `adhoc.launch_run` ends a Full access run whose worktree is gone only when `track.unsettled` says no. Else the launch stops with the `core.LaunchError` it has today, and its words say why: the release of that run's merged pull request is not settled; answer the Release request, or use a new branch. Nothing is ended and nothing is removed.
5. **The check.** `tests/test_track_walk.py` walks each of the four through real code: #590 as the issue tells it, with a second run in the repository, to exactly one open Release request that names the newer pull request, and Release now works; #591 and #592 as the issues tell them, each also with the worktree removed; #592's guard with a younger run on the branch; #593 to the refusal, and to a launch that works once the release is settled. `test_every_row_was_walked` still passes: no row is added.
6. **Words.** `docs/muster/architecture.md` (the row for `pr.json`, :100) names the new field; `docs/muster/reference.md` only if it tells of the launch's refusals. In the same pull request, `docs/decisions/2026-12-14-architecture-review-verdicts.md` (written, not part of this design's code) records why ideas 4 to 7 of the architecture review are not built.

**Cost, in one paragraph.** This adds no process, no state machine and no second copy of state. It adds one field to a reading that is written again at each read, one helper, one read of GitHub before a run is retired, and one condition each in `merged_own` and `launch_run`.

## Cut and why

- **More than one change for a run in the release record** (a change for each pull request): it removes the cause of #590 and #591, but every reader of `release.of`, `release.owns` and the deploy's list of runs changes, in the file that releases. The faults need one worktree to merge twice.
- **A newer pull request in place of a change that is asked about** (not held): stays as PR #589 settled.
- **Two pull requests merged before one read:** only the newest is taken in. Its release carries the older commit.
- **The old run beside the new Sandboxed run (#593):** two runs would read one list of pull requests.
- **A reading that lists every pull request:** one more name is enough.
- **Issue #563** is not fixed here.

## Open questions

- None. The human's answers of 2026-12-14 settle #590 (the newer one replaces the held one), #593 (refuse) and that #591 and #592 are fixed the small way.

## Deviations

- T1 commit 6ddd32c9 — deviation: none — not fixed: none
- T2 commit 38b7f90f — deviation: none in code; the renamed test also has rows for `merged` and `deploying` — not fixed: none
- T3 commit 2c993b44 — deviation: `merged_own` keeps the clause of T2 (a held change with a saved decision stays), which step 3 of the plan left out of its list — not fixed: none
- T4 commit 77c0197d — deviation: none — not fixed: https://github.com/jasonrr/forge/issues/595
- T5 commit 936b5cb5 — deviation: none — not fixed: none
- T6 commit ece1796e — deviation: the dispatcher of the subagents made this one commit itself — not fixed: none
- review commit b86d92c1 — deviation: none; it adds the two walks that step 5 names and the plan left out (#590 with a second run, #592 with a younger run) — not fixed: none
- review commit 889821d3 — deviation: the guard of step 3 is replaced. It skipped the last read, so a pull request that merged before the worktree was made again was nobody's: the older run did not read, and the younger run leaves out what closed before it was made. Now each run takes in only the pull requests that closed between its own `made` and that of the next run of the branch, retired or not (`track.next_made`, in `read_pr`, for every read). This fixes #595 too. The human chose it on 2026-12-14 — not fixed: none
