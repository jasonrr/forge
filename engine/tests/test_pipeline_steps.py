"""pipeline.STEPS holds every step of a run, the ones that start no session too."""

from muster import pipeline


def test_the_table_has_every_step():
    assert set(pipeline.STEPS) == {"debug", "plan", "plan-review", "coder", "review", "branch-review", "branch-fix",
                                   "branch-rereview", "conclude", "build", "root-cause", "land"}
    assert pipeline.NO_SESSION == ("build", "root-cause", "land")
    assert all(callable(step) for step in pipeline.STEPS.values())
