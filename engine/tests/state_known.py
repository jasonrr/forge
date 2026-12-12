"""Tests that end in an illegal mix of run facts (docs/decisions/2026-12-07-one-run-state.md).

KNOWN maps a test's node id to (the issue number, the facts of the mix it is listed for) for a hole the design lists (#380, #381 a run card moved by hand, #382, #384, #385, #386): muster's own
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
}
ARTIFICIAL = {}

# A test that changes records by hand with no states.move, so its stored state and the records' read state differ on
# purpose: node id -> why. Listed and not seen fails; seen and not listed fails (conftest.py state_problems).
_HAND = "the outside fixture writes a closed, sent-back role run's records by hand with the stored state launching"
DIFFERS_ARTIFICIAL = {
    "tests/test_blocked_request.py::test_a_stop_tapped_after_the_run_finished_ends_stale_and_archives_nothing":
        "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_status_shows_the_stored_state": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_recover_state_takes_only_the_read_name": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_an_unread_run_takes_recover_state":
        "the human names a stored state the records do not read, as recover --state lets an unread run",
    "tests/test_outside_push.py::test_a_push_from_another_checkout_is_re_reviewed_once[role]": _HAND,
    "tests/test_outside_push.py::test_a_second_push_after_the_recommendation_is_re_reviewed_too[role]": _HAND,
    "tests/test_outside_push.py::test_a_push_already_recommended_on_is_followed_and_makes_no_second_card[role]": _HAND,
    "tests/test_outside_push.py::test_the_worktree_of_an_agent_at_work_does_not_move[role]": _HAND,
    "tests/test_outside_push.py::test_a_merged_pull_request_is_not_re_reviewed[role]": _HAND,
    "tests/test_outside_push.py::test_a_branch_deleted_on_github_is_no_error[role]": _HAND,
    "tests/test_outside_push.py::test_a_worktree_on_another_branch_does_not_move[role]": _HAND,
    "tests/test_outside_push.py::test_an_untracked_file_in_the_way_is_kept_and_logged[role]": _HAND,
    "tests/test_outside_push.py::test_an_ignored_file_in_the_way_is_kept_and_logged[role]": _HAND,
    "tests/test_outside_push.py::test_an_edit_in_the_way_is_not_stashed_and_is_logged[role]": _HAND,
    "tests/test_outside_push.py::test_a_rewritten_branch_is_not_followed_and_is_logged[role]": _HAND,
    "tests/test_outside_push.py::test_a_branch_reset_to_an_older_commit_is_not_followed_and_is_logged[role]": _HAND,
    "tests/test_outside_push.py::test_a_builder_stopped_with_unpushed_commits_is_still_prompted[role]": _HAND,
    "tests/test_outside_push.py::test_a_stopped_builder_is_still_prompted_when_git_cannot_read_github[role]": _HAND,
    "tests/test_outside_push.py::test_a_stopped_builder_is_not_prompted_about_a_push_already_recommended_on[role]": _HAND,
    "tests/test_outside_push.py::test_a_stopped_builder_is_not_prompted_about_a_branch_reset_on_github[role]": _HAND,
    "tests/test_outside_push.py::test_a_role_worktree_whose_git_file_changed_does_not_move[coder]": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed[role]": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_follows_in_any_state_the_send_types_into[role]": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_of_an_agent_at_work_stays[role]": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_of_an_agent_in_an_unknown_state_stays[role]": _HAND,
    "tests/test_send_back_follows.py::test_a_worktree_that_cannot_follow_is_logged_and_the_send_goes_on[role]": _HAND,
}

# A test that writes records by hand and so makes a move the table (states.MOVES) does not list: node id -> ((a, b),
# what the test writes by hand). Only that pair is let through for that test; never a move the engine made.
MOVES_ARTIFICIAL = {
    "tests/test_revision_retry.py::test_the_end_of_the_pull_request_closes_the_open_wait_card":
        (("finished", "working"), "the test sets the done run card back to ready by hand for each next round"),
}


# A move the ENGINE makes that the table (states.MOVES) does not list, and an issue names: node id -> ((a, b), the
# issue number). The move check lets only that pair through for that test, and fails the test when it no longer makes it.
MOVES_KNOWN = {}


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
