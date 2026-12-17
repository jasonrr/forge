"""Flushes serialize each run without blocking work on another run."""
import fcntl
import threading

from muster import carries, core, decisions, inbox, launcher, release, runs, states, track


def test_flush_does_not_hold_global_lock_during_run_check(standalone_home, monkeypatch):
    for card in ("a", "b"):
        core.save_json(runs.run_dir(card) / "run.json", {"card": card, "role": "coder", "carried": True})
    for obj, names in ((carries, ("carry",)), (decisions, ("carry_facts", "carry_facts_2")),
                       (states, ("settle", "carry", "sweep")), (track, ("sweep",)),
                       (release, ("tick",)), (inbox, ("sweep",))):
        for name in names:
            monkeypatch.setattr(obj, name, lambda *a, **kw: None)
    monkeypatch.setattr(states, "name_of", lambda card: "working")
    entered, release_a, b_checked = threading.Event(), threading.Event(), threading.Event()
    checks = []

    def outside(card):
        assert launcher.holds(runs.run_dir(card))
        checks.append(card)
        if card == "a":
            entered.set()
            assert release_a.wait(5)
        else:
            runs.patch(card, concurrency_checked=True)
            b_checked.set()
        raise RuntimeError("stop after check")

    monkeypatch.setattr(states, "outside", outside)
    # Stop each run after the check while retaining the actual lock and flush loop.
    from muster import events
    monkeypatch.setattr(events, "drain", lambda directory: (_ for _ in ()).throw(OSError("done")))
    first = threading.Thread(target=runs.flush)
    first.start()
    try:
        assert entered.wait(5)
        with open(runs.runs_dir() / "flush.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        runs.flush()
        assert b_checked.is_set()
        assert runs.load("b")["concurrency_checked"] is True
        assert checks.count("a") == 1
    finally:
        release_a.set()
        first.join(5)
    assert not first.is_alive()


def test_held_launch_lock_does_not_deadlock_outbox(standalone_home, monkeypatch):
    from muster import adhoc
    from tests import steps
    core.save_json(runs.run_dir('a') / 'run.json', {'card': 'a'})
    delivered = []
    def deliver(run, entry):
        with launcher.launch_lock(runs.run_dir('a')):
            delivered.append(entry['detail'])

    monkeypatch.setattr(adhoc, 'deliver', deliver)
    with steps.elsewhere(runs.run_dir('a')):
        runs.enqueue('a', 'prompt', 'first')
        runs.enqueue('a', 'prompt', 'second')
        assert runs.drain('a')
        assert not delivered
    assert runs.drain('a')
    assert delivered == ['first', 'second']


def test_direct_sweeps_skip_busy_run_and_continue(standalone_home, monkeypatch):
    from tests import steps
    for card in ('a', 'b'):
        core.save_json(runs.run_dir(card) / 'run.json', {'card': card, 'kind': track.KIND})
    checked, read = [], []
    monkeypatch.setattr(states, 'grouped', lambda: {})
    monkeypatch.setattr(states, 'check', lambda card, now, requests: checked.append(card))
    monkeypatch.setattr(states, 'record', lambda card: {})
    monkeypatch.setattr(states, 'quiet', lambda *args: None)
    monkeypatch.setattr(track, 'worktree_presence', lambda run: 'unknown')
    monkeypatch.setattr(track, 'read_pr', lambda run, now, presence: read.append(run['card']))
    monkeypatch.setattr(track, 'answer', lambda *args: {'state': 'working'})
    monkeypatch.setattr(track, 'retire_removed', lambda *args: None)
    from muster import progress
    monkeypatch.setattr(progress, 'build_request', lambda card: None)
    with steps.elsewhere(runs.run_dir('a')):
        states.sweep()
        track.sweep()
    assert checked == ['b']
    assert read == ['b']
