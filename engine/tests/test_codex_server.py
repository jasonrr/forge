"""The engine's Codex app-server client (muster/codex_server.py): its contract cases, a fake server, and the allow-list
of every request it sends. Wire: tests/contract/inbox/README.md ("Operations for codex")."""
import json
import socket
from pathlib import Path

import pytest
from websockets.sync.client import unix_connect

from muster import relay
from tests.fake_codex_server import Fake

CONTRACT = json.loads((Path(__file__).parent / "contract" / "inbox" / "cases.json").read_text())
CASES = CONTRACT["codex_client"]
OPS = ("start", "follow_up", "steer", "interrupt", "approve", "inspect")
ARGS = {"start": {"text", "origin"}, "follow_up": {"text", "origin"}, "steer": {"text", "origin"},
        "interrupt": {"turn"}, "approve": {"approval_id", "command", "answer", "origin"}, "inspect": set()}
SERVER = {"status", "flags", "turn", "turn_status", "pending", "errors", "silent", "unresolved", "noise", "other_request",
          "then", "drop"}
PENDING = {"itemId", "approvalId", "command", "kind"}


def test_the_codex_client_cases_have_the_contract_shape():
    assert len(CASES) == 48
    assert len({case["name"] for case in CASES}) == len(CASES)
    for case in CASES:
        assert set(case) <= {"name", "op", "args", "server", "requests", "queue", "queue_raises", "connects", "result"}
        assert case["op"] in OPS and set(case["args"]) == ARGS[case["op"]], case["name"]
        assert set(case["server"]) <= SERVER, case["name"]
        assert all(set(request) == PENDING for request in case["server"].get("pending", [])), case["name"]
        assert case.get("queue_raises") in (None, "OSError", "CommandError"), case["name"]
        assert case["result"][0] in ("ok", "refused", "uncertain"), case["name"]
        assert all(isinstance(row, list) and len(row) == 2 for row in case["requests"]), case["name"]
    assert {case["op"] for case in CASES} == set(OPS)


THREAD = "01a29439-9495-7851-8bba-74ca7ba5ae45"


@pytest.fixture(autouse=True)
def needs_socket():
    try:
        probe = socket.socket(socket.AF_UNIX)
        probe.bind(str(relay.sockets() / "probe.sock"))
        probe.close()
        (relay.sockets() / "probe.sock").unlink()
    except PermissionError:
        pytest.skip("this sandbox refuses a Unix socket bind")


def test_the_fake_answers_a_read_by_its_case_and_refuses_what_is_outside_the_contract():
    path = relay.sockets() / "real.sock"
    fake = Fake(path, {"status": "active", "flags": ["waitingOnApproval"], "turn": "t-1"}, THREAD)
    try:
        with unix_connect(str(path)) as ws:
            ws.send(json.dumps({"id": 1, "method": "thread/read", "params": {"threadId": THREAD}}))
            answer = json.loads(ws.recv(timeout=5))
            ws.send(json.dumps({"id": 2, "method": "thread/read", "params": {"threadId": THREAD, "cwd": "/"}}))
            refusal = json.loads(ws.recv(timeout=5))
    finally:
        fake.close()
    assert answer == {"id": 1, "result": {"thread": {"id": THREAD, "status": {"type": "active",
                      "activeFlags": ["waitingOnApproval"]}, "turns": []}}}
    assert refusal["id"] == 2 and "error" in refusal
    assert fake.seen[0] == {"id": 1, "method": "thread/read", "params": {"threadId": THREAD}}
    assert fake.bad == [fake.seen[1]]
