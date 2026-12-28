# Check Archive and retirement first and finish interrupted work

**Design:** `docs/decisions/2026-12-28-end-of-run-lifecycle.md`

Branch `fix/run-archive-retire`. PR 3 only, Full access here. Verify with `bash scripts/test-engine.sh`. Wait for fix/run-liveness then fix/run-deciding-session to merge before merging this PR. Integrate origin/main, preserve all deviations, recheck combined behavior including stopped and unknown sessions. PR 1 owns liveness, PR 2 deciding session and precedence, PR 4 Home. No release or Sandboxed launch. Paths below relative to engine. Follow the design's test recipes and docs/learnings/runs.md on lock scope and recovery.

## Task 1
**Keep worktree identity through moves and reject retired links**

**Exists because:** Hooks can revive archived runs or split a moved run, and an old unavailable run can claim a reused path.

**Model:** sonnet

Files and interfaces include muster/track.py owns_link, make, moved, worktree_presence, events.py hook lookup and adhoc.py callers, tests/test_track.py and test_track_walk.py.
First exercise actual linked Git trees through hooks after Archive, move (also sweep before hook), remove and recreate at same path, and negative cases with wrong nonce, foreign clone or missing evidence. Follow own_run and worktree_presence. Reject any retirement including partial in both link and recovery paths. Use moved and verify nonce, clone, Git backlink and card before updating paths under launch_lock, including link metadata. Preserve detached identity. Recognize a proven replacement as removed for old run only, including first registration, without turning uncertain reads into removal or letting a moved tree retire. Never delete a tree. Test a move followed by reuse of the old path and a torn link on the same tree.

**Verify:** `bash scripts/test-engine.sh tests/test_track.py tests/test_track_walk.py`

## Task 2
**Keep the newest PR reading and refresh before retirement**

**Exists because:** A late status read or cached absence can lose the merge.

**Model:** sonnet

Files and interfaces include muster/track.py read_pr, unsettled, retire_removed, sweep and tests/test_track_sweep.py, test_track_walk.py. Follow 2026-12-10-track-reread-unwritable-pr-json and 2026-12-14-full-access-release-faults.
First interleave newer success with late success and failure, and test fresh none then merge then removal in both releasing and ordinary repositories. Serialize short reread, compare and atomic save for success and tried with flock like gone, outside network calls. Test older success against a newer failed attempt. Keep newer at and tried, retain unwritable fallback. Force final read even for non-releasing repos, avoid duplicate reads in one sweep, retry unreadable GitHub, preserve release owns/awaited and offline semantics. Journal final merge before retire only from locked paths, never fill/read_pr/answer.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_walk.py`

## Task 3
**Check Full access Archive and complete retirement under the run lock**

**Exists because:** Archive hides live agents or releases and interruptions strand requests.

**Model:** sonnet

Files and interfaces include muster/track.py end, carry, sweep, retire_removed, inbox.py archive, tests/test_archive.py and test_track_sweep.py. First test live refusal with open-agent and no writes, release hold, recovery after mark_retired before end_asks on next sweep, and removed live agent with journal order. Follow inbox.end_run and cleanup.mark_retired. Recheck under launch_lock before first mark, use existing session evidence across all sessions and unsettled, propagate refusal to archive and carry. With proven removal mark live sessions ended under session locks like hooked, journal before retirement, leave unrelated processes alone. Finish partial marks first with original reason even if evidence changed, no duplicate journal or delivery. Test hook arrival across the retirement check, partial retirement with changed evidence, repeat sweep, unavailable tree and hold during release.

**Verify:** `bash scripts/test-engine.sh tests/test_archive.py tests/test_track_sweep.py`

## Task 4
**Let Archive proceed after three unconfirmed Sandboxed Stop failures**

**Exists because:** Retry resets tries and an adapter that cannot confirm a session can block Archive forever.

**Model:** sonnet

Files and interfaces include muster/stopping.py advance, effects.py stop_sessions, states.py move/finish, inbox.py end_run, tests/test_stopping.py and test_archive.py. First test real Stop and retries across reload, refusal after one and two, success at three, unrelated failures and confirmed live sessions still protected. Follow stopping.pending and stored next move recovery. Count only consecutive failures to confirm identity for the same Stop in existing durable record across retries. Let explicit Archive safely finish or supersede that failed Stop under lock and reach gone without closing an unverified pane. Exercise a mixed identity and close failure in a multi-session Stop and ensure it does not qualify. Test replay, no pending Stop or repeated effects, and ordinary Retry.

**Verify:** `bash scripts/test-engine.sh tests/test_stopping.py tests/test_archive.py`

## Task 5
**Verify a hand merge during Sandboxed work**

**Exists because:** states.outside omits working from ASKS and may miss a real draft merge.

**Model:** sonnet

Files and interfaces include tests/test_outside.py, muster/states.py outside, release.py pr_of and runs.py flush. Follow 2026-12-11-engine-watches-github and stopped merge tests. First reproduce with an actual working pipeline record and owned draft through flush with GitHub mocked. Trace downstream release discovery and later work. If already handled retain proof only. If missed, use existing ownership checks and merged transition with valid facts and recovery, prevent later pipeline work undoing the merge, cover repeat flush and open, closed, foreign and unreadable PRs without spurious transitions. Check interrupted next moves and the older-run polling interval. Update state contract tests and manual if affected.

**Verify:** `bash scripts/test-engine.sh tests/test_outside.py`
