# Correct Full access session records and release actions

**Design:** `docs/decisions/2026-12-28-run-journal-findings.md`
Branch `feat/now-that-we-have-a-handful-of-runs-with`. Verify with `bash scripts/test-engine.sh && node --test home/*.test.js`.
Follow 2026-12-28-end-of-run-lifecycle, 2026-12-11-release-requests-roll-up and 2026-12-26-remove-finished-worktrees. The runs learning on repeated cleanup checks favors one shared rule. The relay learning on uncertain sends rules out retrying a delivered message.

## Task 1
**Correct session checks and journal evidence**
**Exists because:** Old approvals mask replacement work, retirement loses evidence and a successful initial send logs an error.
**Model:** sonnet
**Files:** engine/muster/track.py and engine/tests/test_track_{sweep,reply,sessions}.py.
Test first. Exercise a recent approval after another session starts, dead versus live and uncertain process. Reuse process_status in the sweep to shorten QUIET only for a proven dead or replaced approval process. Preserve other waits. Exercise removal with an open session and count before end_sessions, keeping best effort journal behavior. Exercise relay_took before card creation and with malformed data, ignoring only FileNotFoundError at the card read.
**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_reply.py tests/test_track_sessions.py`

## Task 2
**Keep carried changes in Done and protect worktrees through verification**
**Exists because:** A merged change carried by another request sends people to Needs you with only Remove worktree.
**Model:** sonnet
**Files:** engine/muster/{release,track,status,progress}.py, engine/tests/test_{track*,release*,status*}.py, home/{model,actions,load,page,server}.js and home/*.test.js plus affected state fixtures.
Test first with two merged PRs and a rolled up request. Use release.carrier and existing change projection to identify the other PR, preserve real decisions and independent holds. Show the carried row in Done with Awaiting release with PR #N, no conflicting held text. Use ownsTree and shared action rules to block individual and bulk removal while carried and through deploy verification, permit after success. Check UI and action revalidation and real request owner.
**Verify:** `bash scripts/test-engine.sh tests/test_track_rows.py tests/test_track_walk.py && node --test home/model.test.js home/row-action.test.js`
