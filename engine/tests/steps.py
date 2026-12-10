"""Test helpers for the launch lock: a test's own write of a run's steps record under it, and the lock held by another
holder (launch_lock is re-entrant in one thread, so a test that wants it busy holds it from another thread)."""

import contextlib
import threading

from muster import launcher, pipeline, runs


def lock(card):
    """The run's launch lock, as a step of muster holds it around the call a test makes directly."""
    return launcher.launch_lock(runs.run_dir(card))


def save(card, state):
    with lock(card):
        pipeline.save(card, state)


@contextlib.contextmanager
def elsewhere(directory):
    """directory's launch lock, held by another thread until the block ends."""
    taken, done = threading.Event(), threading.Event()

    def hold():
        with launcher.launch_lock(directory):
            taken.set()
            done.wait()
    other = threading.Thread(target=hold)
    other.start()
    taken.wait()
    try:
        yield
    finally:
        done.set()
        other.join()
