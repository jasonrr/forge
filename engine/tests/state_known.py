"""Tests whose records say nothing about the states table (docs/decisions/2026-12-07-one-run-state.md).

ARTIFICIAL maps a node id to one sentence: the test ends with a pipeline.json and no run.json, which no run can have (a
half-built fixture, a monkeypatched step).
"""
ARTIFICIAL = {}

# A test that changes records by hand with no states.move, so its records do not fit its stored state on
# purpose: node id -> why. Listed and not seen fails; seen and not listed fails (conftest.py state_problems).
DIFFERS_ARTIFICIAL = {
    "tests/test_stored_state.py::test_status_shows_the_stored_state": "the test sets the stored name by hand",
    "tests/test_stored_state.py::test_recover_state_takes_a_new_name_only_when_the_records_do_not_fit_the_stored_one":
        "the test sets the stored name by hand",
}
