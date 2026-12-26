# Remove one duplicate import and clarify engine tests

**Design:** `docs/decisions/2026-12-26-audit-suite-cleanup.md`
Branch `feat/audit-suite-cleanup`
Verify with `bash scripts/test-engine.sh tests/test_no_card_write.py tests/test_lands.py tests/test_fail_forever_walk.py tests/test_pipeline_questions.py tests/test_states.py tests/test_events.py -n 6 --dist loadgroup`.

## Task 1
**Preserve distinct checks while trimming duplication**

**Exists because:** One duplicate case and an implied assertion inflate coverage and inaccurate names hide the actual contract.
**Model:** sonnet
**Files and interfaces:** engine/tests/test_no_card_write.py, test_fail_forever_walk.py, test_pipeline_questions.py, test_states.py and test_events.py under engine/tests.
**Steps:** Compare both fresh subprocess import tables with test_lands.py. Remove only conflicts in test_no_card_write. In told keep the visibility assertion and diagnostic count, remove the consequent and correct the module and helper descriptions. Drop the unused where argument and matching values from the role example table. Keep both examples. Rename the unbuilt test to describe all states built with alternatives and the outside notification test to describe success and only Git commands allowed. Follow December 26 audit decision and test lessons on retaining distinct checks. Lead checks collection and repeats disposable failures.
**Verify:** `bash scripts/test-engine.sh tests/test_no_card_write.py tests/test_lands.py tests/test_fail_forever_walk.py tests/test_pipeline_questions.py tests/test_states.py tests/test_events.py -n 6 --dist loadgroup`
