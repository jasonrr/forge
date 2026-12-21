"""The engine's Codex app-server client (muster/codex_server.py): its contract cases, a fake server, and the allow-list
of every request it sends. Wire: tests/contract/inbox/README.md ("Operations for codex")."""
import json
from pathlib import Path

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
