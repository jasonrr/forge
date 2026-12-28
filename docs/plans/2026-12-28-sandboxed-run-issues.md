# Make Sandboxed verification failures actionable in Home (#1037)

**Design:** `docs/decisions/2026-12-28-sandboxed-run-issues.md`

Branch `fix/sandboxed-run-issues`. Verify on a host with loopback and engine/.venv using `node --test home/machines.test.js home/settings.test.js home/assistant.test.js home/focus.test.js home/app.test.js home/model.test.js home/engine-answer.test.js && bash scripts/test-engine.sh tests/test_role_runs.py tests/test_blocked_request.py`.

## Task 1
**Skip only denied loopback binds**

**Exists because:** Two otherwise passing Home tests fail inside the sandbox at listen.

**Model:** sonnet

**Files and interfaces:** home/machines.test.js and home/settings.test.js. Keep serve and fetchHome unchanged.

Run the fetchHome and HTTP gate tests first inside the sandbox to see listen EPERM. Follow the existing machines.test.js serve skip. Reject the raw listen promise on error as home/server.js does. Catch only startup, skip only listen EPERM or EACCES, rethrow everything else and keep cleanup and assertions. Probe non-permission errors and unrelated EPERM. Run both files with loopback available too and verify both named tests execute. Keep browser verification required.

**Verify:** `node --test home/machines.test.js home/settings.test.js`

## Task 2
**Ask immediately when a small coder job fails verification**

**Exists because:** Logging the failure leaves Home showing Working through the idle timeout.

**Model:** sonnet

**Files and interfaces:** engine/muster/adhoc.py, engine/tests/test_role_runs.py and engine/tests/test_blocked_request.py. Trace status.blocked and question text through home/model.js, home/model.test.js and home/engine-answer.test.js, adjusting Home if needed for the reason to reach Needs you.

Replace the quiet failing verify expectation with a first flush asserting asking, one wait and one answerable Blocked request even without a note. Keep the diagnostic log and exclude_untracked assertions. Count checks across duplicate stop and idle events. Inject interruptions after the blocked marker, persisted move and each wait/request effect, then restart and replay. Require one answerable request and wait, no repeat verification while waiting and no publication. Before a move is durable allow normal event retry. Use a valid decisions.OPENED value. Test a delivered answer then a new failure, direct prompt progress clearing stale waits and questions, and success only after a fresh passing check. Assert no early publish and ordinary unfinished stops stay quiet. Prove the visible reason with actual status-shaped data including a generic run text.

Follow docs/decisions/2026-12-08-verify-output-kept.md and 2026-12-11-blocked-small-job-moves-to-asking.md. Distinguish sandbox.check failure at source from other finish outcomes. Use verify_failure and pass its bounded diagnostic through events.moved, open_wait and with_blocked_request as an explicit reason. Preserve pending guards, answer_blocked, unrelated waits, pipeline, revision and session-end behavior. Recheck the live wait before repeating work (docs/learnings/runs.md “Sharing a flush snapshot”). Reuse existing progress and completion cleanup. Never treat a reply as a pass.

**Verify:** `bash scripts/test-engine.sh tests/test_role_runs.py tests/test_blocked_request.py && node --test home/model.test.js home/engine-answer.test.js`

## Task 3
**Open the run’s Chat tab from Needs you**

**Exists because:** Checking direct chat alone disables Open agent despite an available Assistant.

**Model:** sonnet

**Files and interfaces:** home/server.js rowActs, home/app/logic.js actsHere if needed, home/assistant.test.js, home/focus.test.js, home/app.test.js and home/docs/track-page.md.

First reproduce with a Sandboxed Herdr worker without direct chat and a waiting question. Apply actsHere outside Herdr to the actual Needs you action and follow its href through the Track API to assert the correct run chat id with another run present. Check read-only navigation, no general fallback or worker launch, unavailable chat feedback, Herdr focus and Full access regressions.

Follow docs/decisions/2026-12-25-forge-assistant.md and Track’s assistantScope, cover rowData’s runChat fallback for missing worktree paths, reuse trackHref and the existing client switch. Keep the action or explain why unavailable (docs/learnings/home.md “A change that makes hidden engine rows show”). Avoid spawning Assistant queries for every row on refresh. Document the browser behavior.

**Verify:** `node --test home/assistant.test.js home/focus.test.js home/app.test.js`
