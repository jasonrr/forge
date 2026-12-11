"""merge on an UNKNOWN merge state: a tap waits a few seconds for GitHub to work it out, and a state that stays
unknown leaves the same card open (issue 150; docs/decisions/2026-11-30-fewer-stops.md, change 4)."""

from muster import core, decisions
from tests.test_decisions import HEAD, URL, build, state, world  # noqa: F401 - world: fixture


def unknown_for(world, monkeypatch, reads, error_on=()):
    """GitHub answers UNKNOWN to the first `reads` reads of the pull request, then CLEAN; the reads numbered in
    `error_on` (from 1) fail instead."""
    plain, seen = world.run, [0]

    def run(argv, env=None, timeout=300):
        if argv[:3] == ["gh", "pr", "view"]:
            seen[0] += 1
            world.pr["mergeStateStatus"] = "UNKNOWN" if seen[0] <= reads else "CLEAN"
            if seen[0] in error_on:
                world.calls.append((argv, env))
                raise core.CommandError("gh pr view: exit 1\nHTTP 502")
        return plain(argv, env)
    monkeypatch.setattr(core, "run", run)


def kinds(world):
    return [a[2] for a, _ in world.calls]


def others(rid):
    return [r for r in decisions.for_run_card("t_1", "build") if r["id"] != rid]


def test_a_tap_waits_for_github_to_work_the_merge_state_out(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=2)
    rid = build(world, {"action": "merge"})
    decisions.execute(rid)
    assert state(rid)[0] == "done" and "Merged" in state(rid)[1] and others(rid) == []
    assert kinds(world) == ["view", "view", "view", "merge", "view"]


def test_a_failed_re_read_is_tried_again(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=2, error_on=(2,))
    rid = build(world, {"action": "merge"})
    decisions.execute(rid)
    assert state(rid)[0] == "done" and len(world.merge_calls()) == 1


def test_a_state_that_stays_unknown_leaves_the_same_card_open(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=99)
    rid = build(world, {"action": "merge"}, rule={"state": "ask", "why": "src/x is outside the listed paths"})
    old = decisions.load(rid)
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "stale" and outcome.startswith("Not merged yet: GitHub is still working out")
    assert world.merge_calls() == [] and kinds(world) == ["view"] * decisions.READBACK_TRIES
    [card] = others(rid)
    assert card["status"] == "open" and "answer" not in card and "rule" not in card
    assert (card["choices"], card["actions"], card["head"], card["pr"]) == (old["choices"], old["actions"], HEAD, URL)
    assert card["questions"][0]["text"].endswith("because src/x is outside the listed paths.")


def test_the_pull_request_is_checked_again_on_each_read(world, monkeypatch):
    unknown_for(world, monkeypatch, reads=1)
    rid = build(world, {"action": "merge"})
    plain = core.run

    def moved(argv, env=None, timeout=300):
        out = plain(argv, env)
        if argv[:3] == ["gh", "pr", "view"]:
            world.pr["headRefOid"] = "b" * 40  # pushed to while muster waited
        return out
    monkeypatch.setattr(core, "run", moved)
    decisions.execute(rid)
    status, outcome = state(rid)
    assert status == "failed" and "stale: PR moved to bbbbbbb" in outcome and world.merge_calls() == []
