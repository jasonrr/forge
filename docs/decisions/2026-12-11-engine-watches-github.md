# The engine watches GitHub (the rest of fix B)

## Problem

Since PR #491, `states.outside()` (`engine/muster/states.py`) reads the run's pull request once a flush (`pulls.of_branch`) for the stored states in `ASKS` (recommended, finished, finished-skipped, revising): a merge is the move to merged, a close is a run problem. Three issues of the same group are left:

- **#383.** A Merge tap that GitHub queues (auto-merge) ends the build request done with "Merge queued" (`decisions._merge`, the recover path too). The stored state stays `merging`, but the `merging` row asks for `build: executing`, so no row fits, and nothing reads the pull request again. If the checks then fail, GitHub drops the queue and nobody is told. Probe: `engine/tests/test_github_walk.py` "recommended, merge queued and then the checks fail" (xfail).
- **#458.** A Full access run reads its pull request in `track.read_pr` with its own `gh pr list` (a second reader), and stops reading for ever once the reading is merged. A new pull request on the same branch is never seen. No probe yet.
- **#225.** An unfinished run's idle page closes when its pull request closes, and `idle.json` keeps `paged`, so a reopened pull request is not paged again. This path (`adhoc.end_wait`) runs only for a run with no role and no pipeline: the old builder, which phase 8 deletes.

Followed: `2026-12-07-one-run-state.md`, `2026-12-10-one-stored-run-state.md`, the walk `engine/tests/test_github_walk.py`.

## Chosen approach

One reader: `pulls.of_branch`, as `outside()` uses it. No second reader, no new cache, no new move.

**#383: a queued merge is still `merging`, and outside() watches it.**

- Table change (needs the human's yes): the `merging` row also fits `build: queued`:
  `row("merging", "engine", 600, {"card": HELD, "step": AFTER, "build": ("executing", "queued"), "change": ("none",)}, {"kind": ("P",), "card": ("ready",), "step": ("build",), "build": ("executing", "queued"), "change": ("none",)})`
- `limit()`: `merging` with `build == "queued"` is 7200 s (as `recommended` with `waiting`: twice `release.WAIT_MAX`), not 600: GitHub's checks take longer than ten minutes.
- `outside()` also reads a `merging` run, only when its build request is done with "Merge queued" (the read fact `build == "queued"`), never during a Merge tap. `pulls.FIELDS` gains `autoMergeRequest`. Then, with existing moves only:
  - merged: `merging > merged` (as today's outside merge, effect `note_merged`);
  - open with no `autoMergeRequest` (GitHub dropped the queue: a check failed): `merging > recommended`, with the effects that today's refused Merge uses, so a new open build request asks the human;
  - closed: `merging > finished`;
  - open and still queued: nothing.
- The two "run state: none fits queued" comments in `decisions.py` go.

**#458: a Full access run reads its pull request through `pulls.of_branch`, and a merged reading is read again.**

- `track.read_pr` takes `pulls.of_branch` in place of its own `gh pr list` (`pulls.FIELDS` gains `body` and `headRefName`, which it reads). Its filter stays (same base, not closed before the run was made). The pick is the newest open one, else the newest merged one, else the newest: a newer closed pull request never hides a merge.
- A merged reading is read again on the same `CHECKS_OLD` clock as any other reading, only while the run's worktree folder exists (the #458 case); once cleanup removes it, the merged reading is final. A newer open pull request on the branch then becomes the reading, and the existing code makes its Merge request. No table change: Full access runs use `track.ROWS`, not `MOVES`.

**#225: not fixed here.** It is the old builder only. A comment on #225 says so; it stays open for phase 8.

**Proof.** The #383 probe loses its xfail; two probes are added beside it: "merge queued, then merged" (merged) and "merge queued, then closed" (finished). One new probe for #458 (a merged Full access run, then a new open pull request on its branch: its reading is the new one). Closes #383 and #458, each only when its probe passes.

## Cut and why

- A new state "queued": `merging` already says "the engine waits for GitHub's merge".
- A webhook: outside()'s cadence stays (one read a flush in the first hour, then every tenth minute).
- #225's fix: the old builder only; phase 8 deletes it.

## Open questions

None, once the human says yes to the `merging` row and the `limit()` line above.

## Deviations
- T1 commit 0791ca0 — deviation: queue_ended() ends the queued request as failed on both moves (so the new request is the only open one); queued_then_merged expects nobody to act and queued_then_closed the coordinator, as the existing merged and finished probes; a test_illegal_mixes case and state_known's #383 entry went (the mix is legal now) — not fixed: none
- T2 commit 65bf9e6 — deviation: pulls.of_branch takes timeout= (read_pr passes CHECKS_WAIT); test_pulls' field list and test_track_sweep's gh fake updated; the #458 test is in test_track_sweep.py, not the walk — not fixed: none
- review commit a6f5bf5 — deviation: a merged Full access reading is read again only while its worktree exists; the pick prefers merged over a newer closed pull request (an old test row pinned the opposite, from #454, with no decision behind it); queue_ended picks the request whose outcome says Merge queued; tests for a queue still on and the 7200 s limit — not fixed: none
- merge of origin/main (#508): outside() keeps both the queued case and #508's ended case — not fixed: none
