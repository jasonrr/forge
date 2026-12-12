"""Tests whose records say nothing about the states table (docs/decisions/2026-12-07-one-run-state.md).

ARTIFICIAL maps a node id to one sentence: the test ends with a pipeline.json and no run.json, which no run can have (a
half-built fixture, a monkeypatched step).
"""
ARTIFICIAL = {}

# A test that changes records by hand with no states.move, so its records do not fit its stored state on
# purpose: node id -> why. Listed and not seen fails; seen and not listed fails (conftest.py state_problems).
_HAND = "the outside fixture writes a closed, sent-back role run's records by hand with the stored state launching"
DIFFERS_ARTIFICIAL = {
    "tests/test_revision_retry.py::test_once_a_request_carries_the_head_a_flush_reads_neither_the_board_nor_the_pull_request":
        "the test makes the build request by hand, and the stored state stays finished",
    "tests/test_stored_state.py::test_status_shows_the_stored_state": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_recover_state_takes_a_new_name_only_when_the_records_do_not_fit_the_stored_one":
        "the test sets the stored name by hand",
    "tests/test_outside_push.py::test_a_push_from_another_checkout_is_re_reviewed_once": _HAND,
    "tests/test_outside_push.py::test_a_second_push_after_the_recommendation_is_re_reviewed_too": _HAND,
    "tests/test_outside_push.py::test_a_push_already_recommended_on_is_followed_and_makes_no_second_card": _HAND,
    "tests/test_outside_push.py::test_the_worktree_of_an_agent_at_work_does_not_move": _HAND,
    "tests/test_outside_push.py::test_a_merged_pull_request_is_not_re_reviewed": _HAND,
    "tests/test_outside_push.py::test_a_branch_deleted_on_github_is_no_error": _HAND,
    "tests/test_outside_push.py::test_a_worktree_on_another_branch_does_not_move": _HAND,
    "tests/test_outside_push.py::test_an_untracked_file_in_the_way_is_kept_and_logged": _HAND,
    "tests/test_outside_push.py::test_an_ignored_file_in_the_way_is_kept_and_logged": _HAND,
    "tests/test_outside_push.py::test_an_edit_in_the_way_is_not_stashed_and_is_logged": _HAND,
    "tests/test_outside_push.py::test_a_rewritten_branch_is_not_followed_and_is_logged": _HAND,
    "tests/test_outside_push.py::test_a_branch_reset_to_an_older_commit_is_not_followed_and_is_logged": _HAND,
    "tests/test_outside_push.py::test_a_builder_stopped_with_unpushed_commits_is_still_prompted": _HAND,
    "tests/test_outside_push.py::test_a_stopped_builder_is_still_prompted_when_git_cannot_read_github": _HAND,
    "tests/test_outside_push.py::test_a_stopped_builder_is_not_prompted_about_a_push_already_recommended_on": _HAND,
    "tests/test_outside_push.py::test_a_stopped_builder_is_not_prompted_about_a_branch_reset_on_github": _HAND,
    "tests/test_outside_push.py::test_a_role_worktree_whose_git_file_changed_does_not_move": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_follows_in_any_state_the_send_types_into": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_of_an_agent_at_work_stays": _HAND,
    "tests/test_send_back_follows.py::test_the_worktree_of_an_agent_in_an_unknown_state_stays": _HAND,
    "tests/test_send_back_follows.py::test_a_worktree_that_cannot_follow_is_logged_and_the_send_goes_on": _HAND,
}
