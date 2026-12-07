"""Tests that end in an illegal mix of run facts (docs/decisions/2026-12-07-one-run-state.md).

KNOWN maps a test's node id to the issue number of the hole the design lists (#377 a stale build request and no new
review card, #378, #380, #381 a run card moved by hand, #382, #383 a queued merge, #384, #385, #386): muster's own
functions drove the test there. The fix for an issue removes its KNOWN lines; a test that stops ending illegal fails
until its line is gone.

ARTIFICIAL maps a node id to one sentence: the test writes records no run can have (a half-built fixture, a
monkeypatched step), so the mix says nothing about the table.
"""
KNOWN = {
    # the test moves the run card to blocked by hand while the pipeline is at step work: a run card blocked by
    # something that is not a pipeline step
    "tests/test_pipeline_runs.py::test_advance_keeps_the_sessions_of_a_ready_run_started": 381,
}
ARTIFICIAL = {
    "tests/test_orchestrator_build.py::test_a_stop_after_complete_still_opens_the_wait_card":
        "events.open_wait is monkeypatched to raise once, so the records stop with the card done and step build, "
        "after pipeline's complete and before its step write",
}
UNSORTED = {}  # node id: why it is neither; the fixture treats it like KNOWN, the human decides
