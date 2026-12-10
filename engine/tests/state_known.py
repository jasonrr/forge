"""Tests that end in an illegal mix of run facts (docs/decisions/2026-12-07-one-run-state.md).

KNOWN maps a test's node id to (the issue number, the facts of the mix it is listed for) for a hole the design lists (#380, #381 a run card moved by hand, #382, #383 a queued merge, #384, #385, #386): muster's own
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
    # GitHub queues the tapped merge (auto-merge): the request ends done with outcome Merge queued, and no state fits
    "tests/test_github_walk.py::test_probe[recommended-queued_then_checks_fail]":
        (383, {"build": "queued"}),
}
KNOWN["tests/test_moves_pipeline.py::test_at_yolo_the_agent_s_send_back_stores_revising"] = (
    # at yolo the run's own agent sent it back: the send-back is delivered inside the build step, before build_finish
    # completes the run card and moves deciding-merge > revising
    488, {"card": "ready", "step": "build", "build": "sent-back", "revising": "yes"})
ARTIFICIAL = {}

# A test that writes records by hand and so makes a move the table (states.MOVES) does not list: node id -> ((a, b),
# what the test writes by hand). Only that pair is let through for that test; never a move the engine made.
_NOTE = ("finished", "revising"), ("the note fixture writes the review, recommended, prompt and revision activity files by "
                                   "hand after the run card is done, with no send-back")
MOVES_ARTIFICIAL = {
    "tests/test_blocked_revision.py::test_a_coder_blocked_on_a_revision_needs_the_human_until_it_works_again": _NOTE,
    "tests/test_blocked_revision.py::test_a_revision_that_ended_with_no_note_reads_revision_until_it_is_reviewed": _NOTE,
    "tests/test_blocked_revision.py::test_another_kinds_open_wait_card_is_not_a_block": _NOTE,
    "tests/test_revision_retry.py::test_the_end_of_the_pull_request_closes_the_open_wait_card":
        (("finished", "working"), "the test sets the done run card back to ready by hand for each next round"),
}


# A move the ENGINE makes that the table (states.MOVES) does not list, and an issue names: node id -> ((a, b), the
# issue number). The move check lets only that pair through for that test, and fails the test when it no longer makes it.
MOVES_KNOWN = {
    "tests/test_moves_requests.py::test_a_send_back_retried_after_a_failed_delivery_stores_revising":
        (("finished", "revising"), 488),
    "tests/test_moves_pipeline.py::test_at_yolo_the_agent_s_send_back_stores_revising": (("deciding-merge", "revising"), 488),
}


def legal_move(a, b, moves):
    """Whether a run may go from state a to state b between two looks. moves is states.MOVES."""
    pairs = {(m[0], m[1]) for m in moves}
    if (a, b) in pairs or b == "gone":  # any -> gone is the table's own row
        return True
    # One state passed between two looks: one advance answers a question and runs the next step (asking, working, b),
    # and a merge happens inside one call (deciding-merge or recommended, merging, b): the look after it sees b.
    # And one drain delivers the human's answer, then the agent's stop: asking, revising, finished (or asking again).
    through = {"working": ("asking",), "merging": ("deciding-merge", "recommended"), "revising": ("asking",)}
    return any(a in froms and (a, x) in pairs and (x, b) in pairs for x, froms in through.items())
