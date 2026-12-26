# Check stale merge retries and the deployment deadline

**Design:** `docs/decisions/2026-12-26-audit-merge-rechecks.md`
Branch `feat/audit-merge-rechecks`
Verify with `bash scripts/test-engine.sh tests/test_decisions.py tests/test_release.py -n 6`.

## Task 1
**Exercise changes between authorization and action**

**Exists because:** Initial refusal checks cannot catch losing validation on a second read, and coarse clock jumps miss a late deadline.
**Model:** sonnet
**Files and interfaces:** engine/tests/test_decisions.py and engine/tests/test_release.py. Use ready_first, world, build, state and the deploying fixture.
**Steps:** Follow the December 16 merge decisions and the release lesson on rechecking at execution. Change the base only after publish.ready, observe one ready and refusal naming the new base. Separately return UNKNOWN then CLEAN with a new head on the ordinary view retry, assert stale refusal. Require zero merge calls in both. Follow the existing missing deploy run test, replacing four and six minutes with 299 and 300 seconds on the fixture clock. Check following with no check yet and checking at exactly 300 with no run. The lead repeats faults in disposable copies removing each recheck and extending the wait by one second, and records results beside the original audit.
**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_release.py -n 6`
