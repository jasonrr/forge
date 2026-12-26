# Catch the high-priority regressions missed by the test suite

**Design:** `docs/decisions/2026-12-26-test-audit.md`

Branch `feat/i-d-like-to-run-a-comprehensive-test-aud`. Run the local review in AGENTS.md, including `bash scripts/test-engine.sh`. The audit reproduced the original false passes with temporary faults. The controller repeats them in scratch copies after implementation. Keep all production files unchanged.

## Task 1
**Check release timing and publication refusals**

**Exists because:** A one-minute window, ignored dirty files and exit zero on refusal passed.
**Model:** sonnet
**Files:** home/release-code.test.js and scripts/publish.test.sh.
**Interfaces:** makeCheck(exec, now) in home/release-code.js and scripts/publish.sh against the existing bare origin.

Follow the December 4 CI and production releases decision, home/docs/server-and-safety.md and the test learnings on scratch homes. Start with the audit's shortened window and false success faults in scratch. Use the existing fake clock, stagger five wrong entries and check locked with no extra exec after a minute, just before and at fifteen minutes from the oldest failure. At one millisecond beyond that, allow a valid code. Make each refusal fail explicitly on success as scripts/ci-passed.test.sh does, and check the unchanged remote independently. With clean synchronized main ahead of production, exercise tracked dirt, untracked dirt, a failing fake herdr-app check and failed CI separately. Restore each fixture. Keep success and every prior refusal. Never run the real publication command outside the test harness.

**Verify:** `node --test home/release-code.test.js && bash scripts/publish.test.sh`

## Task 2
**Require complete concurrent replies and the correct merge outcome**

**Exists because:** A missing losing response and non-boolean refusal passed, and a stale expected failure hides a completed merge.
**Model:** sonnet
**Files:** engine/tests/test_serve.py, engine/tests/test_decisions.py and engine/tests/test_github_walk.py.
**Interfaces:** relay.call, decisions.transition and the two flushes of test_probe.

First reproduce the two expected failures with --runxfail. Follow test_state_walk.py at 1064–1079 and the December 13 facts in fields decision. For revising-blocked merged by hand expect merged after the second flush, remove its expected failure and correct its table entry. Leave the closed-unmerged failure intact. Follow test_flush_concurrency.py and the test learnings on bounded waits. For concurrent starts and restarts require both workers to finish with two results, one success and one launch. Check the folder refusal for starts. Bound the barrier and joins for all eight decision callers and check one True and seven False by identity. Make worker exceptions fail the checks. Keep the fixture isolation. Controller probes a delayed wrong reply and None in place of False.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_serve.py tests/test_github_walk.py`

## Task 3
**Verify partitioning independently and isolate repeated state walks**

**Exists because:** The grouping assertion reused the broken key, a six-part-only omission passed, and replay inherited previous observations.
**Model:** sonnet
**Files:** engine/tests/test_shard.py and engine/tests/test_state_walk_words.py.
**Interfaces:** pytest_collection_modifyitems, the xdist_group marker and test_state_walk.SEEN.

Follow the December 24 scope decision and the grouped-worker lessons in docs/learnings/tests.md. Exercise the five-way split and six-way CI split, ensuring each item appears once. Include a deliberately marked synthetic pair with different node IDs that split if grouping is ignored, even when running test_shard alone. Compare the actual marker arguments independently of shard_key. Retain invalid-part cases. Use a module-scoped autouse fixture in the words module to patch walk.SEEN to a fresh set for the entire replay via pytest.MonkeyPatch.context(), restoring the original afterward. Preserve whole_module and the other_words fixture. Follow the December 13 facts in fields decision. Controller probes the broken key, six-part loss and suppressed replay observations and runs both walk orders.

**Verify:** `bash scripts/test-engine.sh tests/test_shard.py tests/test_state_walk_words.py`
