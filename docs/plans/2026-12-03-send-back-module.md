# Give the send-back one module

**Goal:** one module, `engine/muster/sendback.py`, answers every question about a run's send-back. Nothing a person sees changes.
**Design:** `docs/decisions/2026-12-03-send-back-module.md`
**Branch:** `feat/muster-give-the-send-back-one-module`
**Verify the whole feature:** `bash scripts/test-engine.sh -q`

Terms. A *run* is one piece of work muster started; its *ledger* is its card's id. A *send-back* is the human's feedback on the run's finished pull request, typed to its builder. It is stored as a request of kind `feedback`. `decisions.for_ledger(ledger, kind=None)` lists a run's requests, newest first. `progress.mtimes(ledger)` is a dict of the times of its evidence files.

Followed: the learning in `docs/learnings.md` that outcomes are matched through one constant that accepts the old texts; `docs/decisions/2026-12-02-blocked-revision-state.md`; `docs/decisions/2026-12-02-rereview-outside-push.md`; the module header style of `engine/muster/sandbox.py`. Run engine tests only with `bash scripts/test-engine.sh`, from the repository root. Lines are at most about 120 columns. `sendback` imports nothing, so every module can import it at the top: "add `sendback` to the import" means the module's one top-level `from . import …` line, in alphabetical order.

## Task 1
**The module, and the five callers that ask about delivery**

**Exists because:** five places repeat the same check, so a new outcome text or a fix must be made five times.
**Model:** sonnet
**Files:** create `engine/muster/sendback.py`, `engine/tests/test_sendback.py`; edit `engine/muster/{decisions,adhoc,conflicts,pipeline}.py`, `engine/tests/test_orchestrator_build.py`, `docs/muster/architecture.md`, `docs/learnings.md`.
**Interfaces:** gives `sendback.DELIVERED`, `SENT`, `arrived(req)`, `delivered(requests)` and `covered(requests, sent, commit)`. `decisions.DELIVERED` stays importable (many tests use it). `decisions.SENT` goes away. `hosts.DELIVERED` is another constant: leave it.

1. Write `engine/tests/test_sendback.py` and see it fail:

```python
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
```

2. Create `engine/muster/sendback.py`:

```python
"""sendback: what became of a send-back, the human's feedback on a run's finished pull request (issue 235). Each answer is
worked out from records the caller has read: the run's requests, newest first (decisions.for_ledger), or the times of
its evidence (progress.mtimes). Nothing here reads, stores or acts."""

DELIVERED = "↩️ Sent back\nYour feedback reached the builder; revisions are pending."  # the prompt hook saw it (launcher.seen)
SENT = (DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓")  # its outcome now, before #58, before #48


def arrived(req):
    """Whether this request ended with the feedback at the builder. A build request ends with its send's outcome."""
    return req["status"] == "done" and req.get("outcome") in SENT


def delivered(requests):
    """The delivered send-backs, newest first: the first one's head is the commit sent back, and one more than their
    number is the next review cycle."""
    return [r for r in requests if r["kind"] == "feedback" and arrived(r)]


def covered(requests, sent, commit):
    """Whether a request already carries this commit. For the commit that was sent back, only one made since counts."""
    return any(r.get("head") == commit and (commit != sent.get("head") or r["created_at"] > sent["created_at"])
               for r in requests)
```

3. `decisions.py`: delete the `DELIVERED = …` and `SENT = …` lines, and keep the comment above them (it is about every outcome, `ANSWER_SENT` too). Add `sendback` to the `from . import …` line and `from .sendback import DELIVERED` below it.
   - In `rereview`: `sent = sendback.delivered(for_ledger(ledger, "feedback"))` replaces the `next(…)`. `if not sent:` stays. Then `if head == sent[0].get("head"):`, and the fifth argument of `review_card` (the cycle, now `sent.get("cycle", 0) + 1`) is `1 + len(sent)`. The stored `cycle` gives the same number, except when a recommendation was tapped after a later send-back: then the count is the right one.
   - In `recommend`: `sent = len(sendback.delivered(for_ledger(args.ledger, "feedback")))`.
4. `adhoc.py`, `revised` (add `sendback` to the import): `sent = next(iter(sendback.delivered(requests)), None)` replaces the `next(…)` over `requests`, and the `if not sent: return` after it stays. Delete the inner function `seen`. Its two calls become `sendback.covered(requests, sent, head)`.
5. `conflicts.py`, `land` (add `sendback` to the import, and wrap that line as `adhoc.py` does): `cycle = 1 + len(sendback.delivered(decisions.for_ledger(lands["card"], "feedback")))`.
6. `pipeline.py`, `send_back` (add `sendback` to the import): `if sendback.arrived(done):`.
7. `test_orchestrator_build.py`: `decisions.SENT` becomes `sendback.SENT` (two places); add `import muster.sendback as sendback`.
8. `docs/muster/architecture.md`, module map, after the `progress` row: `| \`sendback\` | What became of a send-back: delivered or not, at which commit, and whether its revision is pending, working or blocked |`. In `docs/learnings.md`, `decisions.SENT` (it is there once) becomes `sendback.SENT`.

`grep -rn 'decisions\.SENT' engine/muster engine/tests` must print nothing.

**Verify:** `bash scripts/test-engine.sh -q tests/test_sendback.py tests/test_runs.py tests/test_decisions.py tests/test_conflicts.py tests/test_orchestrator_build.py tests/test_revision_retry.py tests/test_outside_push.py tests/test_send_back_follows.py`

## Task 2
**The revision's state: pending, working or blocked**

**Exists because:** `progress.state` holds its own rules for what followed a send-back, and two of the last four fixes were there.
**Model:** sonnet
**Files:** `engine/muster/sendback.py`, `engine/muster/progress.py`, `engine/tests/test_sendback.py`.
**Interfaces:** adds `sendback.state(times)` to the module Task 1 made. `times` is `progress.mtimes(ledger)`: file name to epoch seconds, a missing name meaning never. Design revisions write the same `revision` file, so they get the same answer.

1. Add to `engine/tests/test_sendback.py` and see it fail:

```python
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
```

2. Add to the end of `engine/muster/sendback.py`:

```python
def state(times):
    """What the builder's revision is: None (none is due), "blocked" (its turn ended and left a blocked note), "working"
    (a tool ran since the delivery) or "pending". A design's revisions count too."""
    sent, tool, stop = times.get("revision", 0), times.get("tool", 0), times.get("stop", 0)
    if sent <= max(times.get("review", 0), times.get("proposal", 0)):
        return None
    if max(tool, times.get("prompt", 0)) < stop <= times.get("blocked", 0):
        return "blocked"
    return "working" if tool > sent else "pending"
```

3. In `engine/muster/progress.py` add `sendback` to the `from . import …` line. In `state`, replace the whole `if m.get("revision", 0) > max(review, m.get("proposal", 0)):` block (its nested `blocked` test and both returns, up to `if review > prompt:`) with this. `m`, `stop`, `tool` and `now` are already local there. The words and keys do not change:

```python
    revision = sendback.state(m)
    if revision == "blocked":  # this turn's end left a note; its wait card is no open request
        return f"waiting:blocked:{stop}", f"🟡 Your decision: the builder is blocked · since {hm(stop)}", False
    if revision:
        return (f"revision:{m['revision']}",
                f"↩️ Feedback delivered {hm(m['revision'])} · revisions pending" + (
                    f" · last activity {ago(tool, now)}" if revision == "working" else ""), False)
```

**Verify:** `bash scripts/test-engine.sh -q tests/test_sendback.py tests/test_progress.py tests/test_blocked_revision.py tests/test_cards.py tests/test_slack.py`
