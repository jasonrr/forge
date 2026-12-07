"""Tests that end in an illegal mix of run facts (docs/decisions/2026-12-07-one-run-state.md).

KNOWN maps a test's node id to (the issue number, the facts of the mix it is listed for) for a hole the design lists (#377 a stale build request and no new
review card, #378, #380, #381 a run card moved by hand, #382, #383 a queued merge, #384, #385, #386, #391 a crash between completing the run card and saving the step): muster's own
functions drove the test there. The fix for an issue removes its KNOWN lines; a test that stops ending illegal fails
until its line is gone.

ARTIFICIAL maps a node id to one sentence: the test writes records no run can have (a half-built fixture, a
monkeypatched step), so the mix says nothing about the table.
"""
KNOWN = {
    # the test moves the run card to blocked by hand while the pipeline is at step work: a run card blocked by
    # something that is not a pipeline step
    "tests/test_pipeline_runs.py::test_advance_keeps_the_sessions_of_a_ready_run_started":
        (381, {"card": "blocked", "step": "work"}),
    # muster dies (open_wait raises once) after the run card is complete and before the step is saved: card done,
    # step build, until the next flush repairs it
    "tests/test_orchestrator_build.py::test_a_stop_after_complete_still_opens_the_wait_card":
        (391, {"card": "done", "step": "build"}),
}
ARTIFICIAL = {}
