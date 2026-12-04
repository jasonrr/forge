"""sendback: whether a send-back was delivered, at which commit, and what covers the commit since (issue 235)."""

import pytest

from muster import sendback


def req(kind="feedback", status="done", outcome=sendback.DELIVERED, head="old", at=1):
    return {"kind": kind, "status": status, "outcome": outcome, "head": head, "created_at": at}


@pytest.mark.parametrize("outcome", [sendback.DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓"])
def test_every_outcome_a_delivered_send_back_ever_had_counts(outcome):
    assert sendback.arrived(req(outcome=outcome))


def test_a_send_back_that_was_not_delivered_does_not_count():
    unsent = [req(outcome="Not sent"), req(status="open", outcome=None), req(status="failed"), req(kind="build")]
    newest, oldest = req(head="b", at=3), req(head="a", at=2)
    assert sendback.delivered(unsent) == []
    assert sendback.delivered([unsent[0], newest, *unsent[1:], oldest]) == [newest, oldest]


def test_the_commit_sent_back_is_covered_only_by_a_newer_request():
    sent, before, after = req(at=5), req(kind="build", at=4), req(kind="build", at=6)
    assert not sendback.covered([sent, before], sent, "old")
    assert sendback.covered([after, sent, before], sent, "old")


def test_another_commit_is_covered_by_any_request_that_carries_it():
    sent = req(at=5)
    assert sendback.covered([sent, req(kind="build", head="new", at=4)], sent, "new")
    assert not sendback.covered([sent], sent, "new")


@pytest.mark.parametrize("times, state", [
    ({}, None),
    ({"revision": 5, "review": 6}, None),  # the revision is under review
    ({"revision": 5, "proposal": 6}, None),  # a new design version answered it
    ({"revision": 5, "review": 4, "prompt": 5}, "pending"),
    ({"revision": 5, "prompt": 5, "tool": 4}, "pending"),  # that tool ran before the send-back
    ({"revision": 5, "prompt": 5, "tool": 7}, "working"),
    ({"revision": 5, "prompt": 5, "tool": 7, "stop": 8}, "working"),  # no note: muster may still publish it
    ({"revision": 5, "prompt": 5, "tool": 7, "stop": 8, "blocked": 9}, "blocked"),
    ({"revision": 5, "prompt": 10, "tool": 7, "stop": 8, "blocked": 9}, "working"),  # the human answered in the pane
])
def test_what_followed_a_send_back(times, state):
    assert sendback.state(times) == state
