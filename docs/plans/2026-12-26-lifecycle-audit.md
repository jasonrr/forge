# Protect cleanup retries and crash coverage

**Design:** `docs/decisions/2026-12-26-lifecycle-audit.md`
Branch `feat/next-i-recommend-continuing-the-substant`
Verify together with `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_move_crash_walk.py`.

## Task 1
**Restore the latest work after an interrupted removal**

**Exists because:** Backup counts alone can hide lost staging or a corrupt replacement.
**Model:** sonnet
**Files and interfaces:** engine/tests/test_cleanup.py, using finished_with_work, window, backups and state.
**Steps:** Follow test_finished_work_is_preserved_removed_and_restored_without_the_clone, the December 21 cache cleanup decision and the run lesson on real entry points. Fail Herdr removal once. In separate cases truncate the old bundle or stage f.txt without changing its bytes. Retry with removal enabled. Confirm the checkout is gone, identify a fresh backup by path difference, remove fixture clone and origin and run its manifest restore. Compare state to the snapshot after the change. Keep the unchanged retry check. Prove failures in scratch copies ignoring checksum or index respectively. No production edits.
**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py`

## Task 2
**Check every saved effect has an interruption point**

**Exists because:** An extra effect or missing progress save can silently turn an expected interruption into a skip.
**Model:** sonnet
**Files and interfaces:** engine/tests/test_move_crash_walk.py, killer and its caller.
**Steps:** Follow the December 10 stored state decision and the tests lesson on walk fixtures. On matching the first pending move, check point zero and every ordinal through len(pending["effects"]) against the actual interruption range. For a listed point within that length require the interruption to fire. Leave legitimate skips beyond the end and existing flush checks intact. Verify the flush reached at least the interrupted move number from next using stored count. In scratch hold the count unchanged for launching to working at point zero. The lead reviews the recovery assertions against the stored state decision and records verdicts and fault outcomes for both tasks beside the original audit. In scratch shorten the range below a real move length and suppress a reachable interruption, verifying both fail. Leave production untouched.
**Verify:** `bash scripts/test-engine.sh tests/test_move_crash_walk.py -n 6 --dist loadgroup`
