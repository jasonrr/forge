"""gateway: two scans at the same time send a request once (issue #291)."""

import asyncio
import threading

from muster import decisions, gateway

from tests.test_gateway import hermes, run, sent, tap_request, until  # noqa: F401 - hermes: the autouse fixture


def test_a_scan_leaves_a_request_alone_while_another_reads_its_pull_request(monkeypatch):
    reading, go_on = threading.Event(), threading.Event()

    def slow(req):  # GitHub's read of the pull request, still under way
        reading.set()
        assert go_on.wait(5)

    monkeypatch.setattr(decisions, "obsolete", slow)
    req = decisions.load(tap_request("feedback", "open"))

    async def go():
        first = asyncio.create_task(gateway.handle(req))
        await until(reading.is_set)
        try:
            await gateway.handle(req)
        finally:
            go_on.set()
        await first

    run(go())
    assert len(sent()) == 1


def test_a_scan_with_an_old_copy_does_not_send_again():
    old = decisions.load(tap_request("feedback", "open"))  # read before the other scan sent it

    async def go():
        await gateway.handle(old)
        await gateway.handle(old)

    run(go())
    assert len(sent()) == 1
