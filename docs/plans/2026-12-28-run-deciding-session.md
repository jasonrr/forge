# Show the deciding Full access session even after merge

**Design:** `docs/decisions/2026-12-28-end-of-run-lifecycle.md`

Branch `fix/run-deciding-session`. PR 2 only, closes #1024. Full access here. Wait for fix/run-liveness to merge before merging, integrate origin/main preserving every sibling deviation and rerun the combined checks. PR 1 owns liveness, PR 3 retirement, PR 4 Home features. No release. Verify with `bash scripts/test-engine.sh`.

## Task 1
**Use one session for row state, agent, activity time and report facts**

**Exists because:** A newer gone session hides the agent and time of the older session deciding the row (#1024).

**Model:** sonnet

Files under engine/ are muster/{track,status,report_facts}.py and tests/test_track_rows.py. Follow track.seen (including closed), newest and answer, status.ours and report_facts.run_row. Follow the ended-session-row lesson in runs and 2026-12-17-terminal-chat.

1. In test_track_rows first reproduce a newer gone agent over an older addressable stopped or quiet worker, older ask vs newer work, fresh work vs stopped, wrapping and no sessions. Assert answer, status agent, updated_at and report last_session_state agree at fixed time, with run file mtime controlled. Test reply_to and approve_of targeting the older asking session over a newer stop and verify explicit chat pinning and ownership. Retain non-session time floors.
2. Extract a saved-evidence selector in track taking run, sessions, now and PR. Prefer first live question, fresh work (newest eligible), existing wrapping order then existing viable newest fallback, including commanding when it decides wrapping. Preserve the gone fallback until PR 1 integration. Share one reading in status.ours with answer and held ask display. Use selector in run_row without refreshing GitHub or probing processes. Keep only-session filtering, explicit chat pane pinning and transport ownership checks. Reuse question selection in reply_to and approve_of. No new writes or liveness checks.

**Verify:** `bash scripts/test-engine.sh tests/test_track_rows.py tests/test_track_reply.py tests/test_track_approve.py tests/test_chat.py tests/test_track_sweep.py`

## Task 2
**Keep active work visible and explain inactive rows**

**Exists because:** Merge and worktree readings hide live work, and timeouts offer Archive without evidence.

**Model:** sonnet

Files under engine/ are muster/{core,track,status}.py, tests/test_track_{rows,walk,sweep}.py, tests/contract/states/rows.json and affected engine assertions for the changed rows. Update only the matching contract cases in home/states.js and home/states.test.js if needed, after reading home/AGENTS.md. Update docs/muster/reference.md. Follow 2026-12-16-worktree-unavailable, 2026-12-14-full-access-release, status.unchecked and the tests revision-ended-status lesson (separate parameterized probes).

1. Test first in the row table and registered walk. Cover asking and fresh work over merged (including enrollment and release), unavailable, removed control, stopped merged, closed PR, timeout then recovery vs ordinary git failure, stale flush boundary and absent lock. Verify unknown presence and row have no Archive via home/model.js archivable. Use design sweep recipes, keep status journal-free.
2. In answer preserve removed semantics, otherwise check asking and fresh work before released and merged and unavailable. Include PR number and merged or closed in why and text even through status delivery overrides. Map merged cleanup to human including held changes, preserving release-specific text and nobody while enrolling. Keep real release states intact when inactive.
3. Distinguish both core.run timeout exits with a CommandError subclass. In worktree_presence catch it before generic failure and return unknown. Show unknown/nobody with retry explanation when inactive, never unavailable or ended-session. Keep actions gated on available. Align track.ROWS, walks and shared test fixtures. Reuse unchecked in status.ours for stale flush warning in text and why without obscuring the row. Document all PR 2 rules including deciding-session age.
4. Before merge wait for fix/run-liveness on origin/main. Reconcile selector with PR 1's recorded gone and /clear behavior, verify /clear stays present and an older present session beats a newer gone one and a dead quiet worker no longer wins after sweep. Keep siblings' deviations. No Home features or release.

**Verify:** `bash scripts/test-engine.sh tests/test_track_rows.py tests/test_track_walk.py tests/test_track_sweep.py tests/test_home_rows.py && node --test home/states.test.js`
