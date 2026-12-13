"""sendback: what became of a send-back, the human's feedback on a run's finished pull request (issue 235). Each answer is
worked out from records the caller has read: the run's requests, newest first (decisions.for_run_card), or the times of
its evidence (progress.mtimes). Nothing here reads, stores or acts."""

DELIVERED = "↩️ Sent back\nYour feedback reached the builder; revisions are pending."  # the prompt hook saw it (launcher.seen)
SENT = (DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓")  # its outcome now, before #58, before #48


def arrived(req):
    """Whether this request ended with the feedback at the agent: its result (decisions.result_of) is delivered. A build
    request ends with its send's result."""
    from . import decisions  # lazy: decisions imports this module

    return req["status"] == "done" and decisions.result_of(req) == "delivered"


def delivered(requests):
    """The delivered send-backs, newest first: the first one's head is the commit sent back, and one more than their
    number is the next review cycle."""
    return [r for r in requests if r["kind"] == "feedback" and arrived(r)]


def covered(requests, sent, commit):
    """Whether a request already carries this commit. For the commit that was sent back, only one made since counts."""
    return any(r.get("head") == commit and (commit != sent.get("head") or r["created_at"] > sent["created_at"])
               for r in requests)


def state(times):
    """What the agent's revision is: None (none is due), "blocked" (its turn ended and left a blocked note), "working"
    (a tool ran since the delivery) or "pending". A design's revisions count too."""
    sent, tool, stop = times.get("revision", 0), times.get("tool", 0), times.get("stop", 0)
    if sent <= max(times.get("review", 0), times.get("proposal", 0)):
        return None
    if max(tool, times.get("prompt", 0)) < stop <= times.get("blocked", 0):
        return "blocked"
    return "working" if tool > sent else "pending"
