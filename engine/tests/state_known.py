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
ARTIFICIAL = {}

# A test that changes records by hand with no states.move, so its stored state and the records' read state differ on
# purpose: node id -> why. Listed and not seen fails; seen and not listed fails (conftest.py state_problems).
_HAND = "the outside fixture writes a closed, sent-back role run's records by hand with the stored state launching"
DIFFERS_ARTIFICIAL = {
    "tests/test_stored_state.py::test_status_shows_the_stored_state": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_recover_state_takes_only_the_read_name": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_an_unread_run_takes_recover_state":
        "the human names a stored state the records do not read, as recover --state lets an unread run",
    "tests/test_orchestrator_build.py::test_a_merge_github_cannot_read_back_waits_then_is_recorded_once_confirmed":
        "the test's decisions.execute leaves the merge request executing with no intent, which no real execute writes",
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
    "tests/test_send_back_follows.py::test_a_worktree_that_cannot_follow_is_logged_and_the_send_goes_on[role]": _HAND,
}

# A difference the engine makes that MOVES has no row for: node id -> why, until the human decides the row.
# A pull request closed outside muster: states.outside records a run problem and keeps the stored state, but inbox.stale
# ends the build request (decisions.obsolete) with no move, so the records read finished.
_CLOSED = "closed outside muster, issue pending"
_MERGE = ("the orchestrator's merge is done or unconfirmed before build_done: build_fact reads the steps record's merging as "
          "waiting, so the records read deciding-merge while the stored state is merging, issue pending")
DIFFERS_KNOWN = {
    "tests/test_outside.py::test_a_closed_pull_request_is_a_problem": _CLOSED,
    "tests/test_github_walk.py::test_probe[recommended-closed_unmerged]": _CLOSED,
    "tests/test_github_walk.py::test_probe[recommended-closed_then_reopened]": _CLOSED,
    "tests/test_move_crash_walk.py::test_a_death_at_each_kill_point_is_finished_by_the_next_flush[deciding-merge-merging-0]": _MERGE,
    "tests/test_move_crash_walk.py::test_a_death_at_each_kill_point_is_finished_by_the_next_flush[deciding-merge-merging-1]": _MERGE,
    "tests/test_move_crash_walk.py::test_a_death_at_each_kill_point_is_finished_by_the_next_flush[deciding-merge-merging-2]": _MERGE,
    "tests/test_orchestrator_build.py::test_a_replay_after_the_merge_looks_for_the_request_before_the_merge_rule": _MERGE,
}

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
