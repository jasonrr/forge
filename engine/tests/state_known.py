"""Tests whose records say nothing about the states table (docs/decisions/2026-12-07-one-run-state.md).

ARTIFICIAL maps a node id to one sentence: the test ends with a pipeline.json and no run.json, which no run can have (a
half-built fixture, a monkeypatched step).
"""
ARTIFICIAL = {}

# A test that changes records by hand with no states.move, so its records do not fit its stored state on
# purpose: node id -> why. Listed and not seen fails; seen and not listed fails (conftest.py state_problems).
# the cleanup walk stores each state by hand, with records that do not fit every state
WALK_BY_HAND = "the cleanup walk stores each state by hand"
DIFFERS_ARTIFICIAL = {
    "tests/test_release.py::test_already_live_held_history_does_not_block_a_new_release[True]":
        "the held historical run deliberately has no remaining release change",
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[launching]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[deciding-merge]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[finished-skipped]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[recommended]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[merging]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[merged]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[releasing]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[live]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[not-live]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_a_merged_clean_worktree[merging+build]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[launching]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[deciding-merge]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[finished-skipped]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[recommended]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[merging]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[merged]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[releasing]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[live]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[not-live]": WALK_BY_HAND,
    "tests/test_cleanup_walk.py::test_merged_work_that_cannot_be_preserved[merging+build]": WALK_BY_HAND,
    "tests/test_release.py::test_discover_never_enrolls_a_stopped_run_with_no_block":
        "the test stores stopped by hand, with no block",
    "tests/test_stored_state.py::test_status_shows_the_stored_state": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_recover_state_takes_a_new_name_only_when_the_records_do_not_fit_the_stored_one":
        "the test sets the stored name by hand",
    # a death before the release pass reached the second run (t_fix, stored by hand): its state waits for the next flush
    "tests/test_move_crash_walk.py::test_a_death_at_each_kill_point_is_finished_by_the_next_flush[not-live-live-0]":
        "the walk's second run is stored by hand and not yet moved",
    "tests/test_move_crash_walk.py::test_a_death_at_each_kill_point_is_finished_by_the_next_flush[not-released-releasing-0]":
        "the walk's second run is stored by hand and not yet moved",
}
