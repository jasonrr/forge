"""The engine's Codex app-server client (muster/codex_server.py): its contract cases, a fake server, and the allow-list
of every request it sends. Wire: tests/contract/inbox/README.md ("Operations for codex")."""
import inspect as pyinspect
import json
import os
import socket
from pathlib import Path

import pytest
from websockets.exceptions import ConnectionClosedError
from websockets.sync.client import unix_connect

from muster import agent_inbox, codex_server, core, relay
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
    assert len(CASES) == 49
    assert len({case["name"] for case in CASES}) == len(CASES)
    for case in CASES:
        assert set(case) <= {"name", "op", "args", "server", "requests", "connects", "result"}
        assert case["op"] in OPS and set(case["args"]) == ARGS[case["op"]], case["name"]
        assert set(case["server"]) <= SERVER, case["name"]
        assert all(set(request) == PENDING for request in case["server"].get("pending", [])), case["name"]
        assert case["result"][0] in ("ok", "refused", "uncertain"), case["name"]
        assert all(isinstance(row, list) and len(row) == 2 for row in case["requests"]), case["name"]
    assert {case["op"] for case in CASES} == set(OPS)


THREAD = "01a29439-9495-7851-8bba-74ca7ba5ae45"
HAND = {"socket": None, "pid": None, "started": None, "thread": THREAD}

PI_EVENTS = Path(codex_server.__file__).with_name("pi_events.ts")
ALLOWED = {  # every request the client may send, with every key of its params
    "initialize": {"clientInfo", "capabilities"}, "thread/read": {"threadId"},
    "thread/turns/list": {"threadId", "limit"}, "turn/start": {"threadId", "input"},
    "turn/steer": {"threadId", "expectedTurnId", "input"}, "turn/interrupt": {"threadId", "turnId"},
    "thread/resume": {"threadId"},
    "thread/queue/add": {"threadId", "clientUserMessageId", "input"}}
FORBIDDEN = {"sandboxPolicy", "approvalPolicy", "cwd", "model", "config", "sandbox", "permissions", "approvalsReviewer",
             "collaborationMode", "environments"}
REPORT = "w1: done — PR #7 https://example.invalid/pr/7 | suite 3 passed | not fixed: none | needs human: none"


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


def fill(value, names):
    """value with each placeholder replaced. Every placeholder has the form <...>, so no single letter is replaced."""
    if isinstance(value, str):
        for key, text in names.items():
            value = value.replace(key, text)
        return value
    if isinstance(value, list):
        return [fill(item, names) for item in value]
    if isinstance(value, dict):
        return {key: fill(item, names) for key, item in value.items()}
    return value


def run_case(case, monkeypatch):
    """(result, what the fake got, the placeholders, what the fake found outside the contract) of
    one case, through a link to the socket as Codex makes."""
    real, link = relay.sockets() / "real.sock", relay.sockets() / "listen.sock"
    names = {"<thread>": THREAD, "<socket>": os.path.realpath(real), "<FROM_WORKER>": codex_server.FROM_WORKER,
             "<FROM_COORDINATOR>": codex_server.FROM_COORDINATOR, "<REPORT>": REPORT, "<LONG>": "€" * 40000, "<message>": "m-1"}
    monkeypatch.setattr(codex_server, "_message_id", lambda: "m-1")
    monkeypatch.setattr(codex_server, "WAIT", 0.5)
    monkeypatch.setattr(codex_server, "APPROVAL", 0.5)
    monkeypatch.setattr(codex_server.track, "start_time", lambda pid: "STARTED")
    fake = Fake(real, case["server"], THREAD)
    os.symlink(real, link)
    try:
        address = {"socket": str(link), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
        result = getattr(codex_server, case["op"])(address, **fill(case["args"], names))
    finally:
        fake.close()
        link.unlink()
        real.unlink(missing_ok=True)
    return list(result), fake.seen, names, fake.bad


def shown(message):
    """A message as cases.json writes it: [method, params], or ["(answer)", the whole answer to a request of the server]."""
    return ["(answer)", message] if "method" not in message else [message["method"], message.get("params")]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_the_client_sends_exactly_the_cases_requests(case, monkeypatch):
    result, seen, names, bad = run_case(case, monkeypatch)
    assert bad == []
    assert result == fill(case["result"], names)
    if case.get("connects") is False:
        assert seen == []
    else:
        assert [m.get("method") for m in seen[:2]] == ["initialize", "initialized"]
        assert seen[0]["params"] == {"clientInfo": {"name": "muster", "version": "1"},
                                     "capabilities": {"experimentalApi": True}}
        assert [shown(m) for m in seen[2:]] == fill(case["requests"], names)


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys(item)


def test_every_request_the_client_can_send_keeps_to_the_allow_list(monkeypatch):
    sent = set()
    for case in CASES:
        _, seen, _, _ = run_case(case, monkeypatch)
        for message in seen:
            assert not FORBIDDEN & set(keys(message)), case["name"]
            if "method" not in message:  # the answer to a request of the server: exactly its fixed keys
                assert set(message) == {"id", "result"}, case["name"]
                assert message["result"] in ({"decision": "accept"}, {"decision": "decline"}), case["name"]
                continue
            if message["method"] == "initialized":
                assert message == {"method": "initialized"}, case["name"]
                continue
            assert set(message) == {"id", "method", "params"} and message["method"] in ALLOWED, case["name"]
            sent.add(message["method"])
            assert set(message["params"]) == ALLOWED[message["method"]], case["name"]
            for item in message["params"].get("input", []):
                assert item == {"type": "text", "text": item["text"]}
    assert set(codex_server.PARAMS) <= set(ALLOWED) and sent == set(codex_server.PARAMS)


def test_no_key_outside_the_table_can_be_built():
    server = object.__new__(codex_server._Server)
    server.next = 0
    with pytest.raises(ValueError):
        server.request("turn/start", {"threadId": THREAD, "input": [], "sandboxPolicy": {"type": "dangerFullAccess"}})
    with pytest.raises(TypeError):
        codex_server.start({}, "x", "human", sandboxPolicy={"type": "dangerFullAccess"})


@pytest.mark.parametrize("address", [
    {"socket": "/tmp/x.sock", "pid": 5, "started": "s"},
    {"socket": "/tmp/x.sock", "pid": 5, "started": "s", "thread": THREAD, "cwd": "/"},
    {"socket": "x.sock", "pid": 5, "started": "s", "thread": THREAD},
    {"socket": "/tmp/x.sock", "pid": "5", "started": "s", "thread": THREAD},
    {"socket": "/tmp/x.sock", "pid": 5, "started": "s", "thread": "not-a-thread"}])
def test_a_bad_address_raises(address):
    with pytest.raises(ValueError):
        codex_server.inspect(address)


def test_a_codex_started_by_hand_takes_start_and_follow_up_by_codex_queue(monkeypatch):
    ran = []
    monkeypatch.setattr(core, "run", lambda argv, timeout=300, **_: ran.append(argv) or "")
    assert codex_server.follow_up(HAND, "-not a flag", "human") == ("ok", {"ok": True, "queued": True})
    assert codex_server.start(HAND, REPORT, "worker") == ("ok", {"ok": True, "queued": True})
    assert ran == [["codex", "queue", "--thread", THREAD, "--message=-not a flag"],
                   ["codex", "queue", "--thread", THREAD, "--message=" + codex_server.FROM_WORKER + REPORT]]


@pytest.mark.parametrize("fails, result", [(OSError, ("refused", "codex queue could not start")),
                                           (core.CommandError, ("uncertain", "codex queue gave no answer"))])
def test_codex_queue_that_fails_is_refused_or_uncertain(fails, result, monkeypatch):
    def run(argv, timeout=300, **_):
        raise fails("codex queue: a stand-in failure")

    monkeypatch.setattr(core, "run", run)
    assert codex_server.follow_up(HAND, "hello", "human") == result


def test_a_codex_started_by_hand_refuses_every_other_operation_with_why(monkeypatch):
    monkeypatch.setattr(core, "run", lambda *a, **kw: pytest.fail("ran a command"))
    for answer in (codex_server.steer(HAND, "x", "human"), codex_server.interrupt(HAND, "t-1"),
                   codex_server.inspect(HAND), codex_server.approve(HAND, "exec-1", "true", "deny", "human")):
        assert answer == ("refused", codex_server.NO_SERVER)
    assert "started without its server" in codex_server.NO_SERVER


def test_a_queue_text_with_a_nul_or_too_long_is_stopped_before_any_command(monkeypatch):
    monkeypatch.setattr(core, "run", lambda *a, **kw: pytest.fail("ran a command"))
    with pytest.raises(ValueError):
        codex_server.follow_up(HAND, "a\0b", "human")
    assert codex_server.follow_up(HAND, "€" * 40000, "human") == ("refused", "too long for the Codex queue")


def test_a_server_address_with_half_its_identity_raises():
    with pytest.raises(ValueError):
        codex_server.inspect({**HAND, "pid": 5})


def test_an_approve_with_no_id_still_needs_the_command():
    address = {"socket": "/tmp/x.sock", "pid": 5, "started": "s", "thread": THREAD}
    for approval_id, command in ((None, ""), (None, None), ("", "touch a")):
        with pytest.raises(ValueError):
            codex_server.approve(address, approval_id, command, "deny", "human")
    assert codex_server.NO_SERVER is agent_inbox.NO_SERVER


def test_a_dead_server_leaves_a_link_to_nothing_and_is_no_live_agent():
    link = relay.sockets() / "listen.sock"
    os.symlink(relay.sockets() / "gone.sock", link)
    address = {"socket": str(link), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
    assert codex_server.inspect(address) == ("refused", "no live agent at this inbox")


@pytest.mark.parametrize("change", [{"pid": "parent"}, {"started": "OTHER"}])
def test_another_listener_or_incarnation_gets_nothing(change, monkeypatch):
    monkeypatch.setattr(codex_server.track, "start_time", lambda pid: "STARTED")
    real = relay.sockets() / "real.sock"
    fake = Fake(real, {"status": "idle"}, THREAD)
    try:
        address = {"socket": str(real), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
        address.update({"pid": os.getppid()} if change.get("pid") else change)
        assert codex_server.start(address, "hello", "human") == ("refused", "no live agent at this inbox")
    finally:
        fake.close()
    assert fake.seen == []


def test_a_request_that_was_never_sent_is_refused_not_uncertain(monkeypatch):
    """The fake cannot make the client's send fail at a chosen moment, so here ws.send raises for turn/start, as it
    does when the connection closed before the request went out."""
    monkeypatch.setattr(codex_server.track, "start_time", lambda pid: "STARTED")
    opened = codex_server.connect

    def connect(*args, **kwargs):
        ws = opened(*args, **kwargs)
        send = ws.send

        def failing(body, *more):
            if '"turn/start"' in body:
                raise ConnectionClosedError(None, None)
            return send(body, *more)

        ws.send = failing
        return ws

    monkeypatch.setattr(codex_server, "connect", connect)
    real = relay.sockets() / "real.sock"
    fake = Fake(real, {"status": "idle"}, THREAD)
    try:
        address = {"socket": str(real), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
        assert codex_server.start(address, "hello", "human") == ("refused", "no live agent at this inbox")
    finally:
        fake.close()
    assert [m.get("method") for m in fake.seen] == ["initialize", "initialized", "thread/read"]


def test_the_origin_words_are_the_engines_own():
    source = PI_EVENTS.read_text()
    assert f"export const FROM_WORKER = {json.dumps(codex_server.FROM_WORKER)};" in source
    assert f"export const FROM_COORDINATOR = {json.dumps(codex_server.FROM_COORDINATOR)};" in source
    assert f"export const REPORT = /^{codex_server.REPORT.pattern}$/;" in source
    assert f"export const CONTROL = /{codex_server.CONTROL.pattern}/;" in source


def test_peer_pid_names_the_listener():
    real = relay.sockets() / "real.sock"
    fake = Fake(real, {"status": "idle"}, THREAD)
    try:
        with socket.socket(socket.AF_UNIX) as conn:  # closed only after the pid is read; it sends no handshake
            conn.connect(str(real))
            assert relay.peer_pid(conn) == os.getpid()
    finally:
        fake.close()


@pytest.mark.parametrize("answer", [
    {"thread": "x"}, {"thread": {"status": "idle"}}, {"thread": {"status": {"type": "active", "activeFlags": 5}}}])
def test_a_misshapen_state_is_refused_before_anything_is_sent(answer, monkeypatch):
    monkeypatch.setattr(codex_server.track, "start_time", lambda pid: "STARTED")
    monkeypatch.setattr(Fake, "result", lambda self, method, params: answer if method == "thread/read" else {})
    real = relay.sockets() / "real.sock"
    fake = Fake(real, {"status": "idle"}, THREAD)
    try:
        address = {"socket": str(real), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
        assert codex_server.start(address, "hello", "human") == ("refused", "no live agent at this inbox")
    finally:
        fake.close()
    assert [m.get("method") for m in fake.seen] == ["initialize", "initialized", "thread/read"]


def test_an_answer_with_no_result_to_the_request_that_acts_is_uncertain(monkeypatch):
    monkeypatch.setattr(codex_server.track, "start_time", lambda pid: "STARTED")
    result = Fake.result
    monkeypatch.setattr(Fake, "result", lambda self, method, params: None if method == "turn/start"
                        else result(self, method, params))
    real = relay.sockets() / "real.sock"
    fake = Fake(real, {"status": "idle"}, THREAD)
    try:
        address = {"socket": str(real), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
        assert codex_server.start(address, "hello", "human") == ("uncertain", "no answer")
    finally:
        fake.close()


def test_the_client_has_six_operations_with_explicit_arguments():
    assert codex_server.OPS == ("start", "follow_up", "steer", "interrupt", "approve", "inspect")
    assert {op: list(pyinspect.signature(getattr(codex_server, op)).parameters) for op in codex_server.OPS} == {
        "start": ["address", "text", "origin"], "follow_up": ["address", "text", "origin"],
        "steer": ["address", "text", "origin"], "interrupt": ["address", "turn"],
        "approve": ["address", "approval_id", "command", "answer", "origin"], "inspect": ["address"]}
    public = {name for name, value in vars(codex_server).items() if not name.startswith("_") and callable(value)
              and getattr(value, "__module__", None) == codex_server.__name__}
    assert public == set(codex_server.OPS)


def test_an_approval_that_somebody_else_resolved_is_no_longer_held():
    """The person may answer in the terminal while the server still replays its requests to approve."""
    messages = [{"id": 0, "method": "item/commandExecution/requestApproval", "params": {"threadId": THREAD}},
                {"method": "serverRequest/resolved", "params": {"threadId": THREAD, "requestId": 0}}]

    class Socket:
        def recv(self, timeout):
            if not messages:
                raise TimeoutError
            return json.dumps(messages.pop(0))

    server = object.__new__(codex_server._Server)
    server.ws, server.thread, server.held = Socket(), THREAD, []
    assert server.asked(1) == []


def test_an_approval_answer_that_is_no_word_raises_a_value_error():
    address = {"socket": "/tmp/x.sock", "pid": 5, "started": "s", "thread": THREAD}
    with pytest.raises(ValueError):
        codex_server.approve(address, "exec-1", "true", ["allow"], "human")


@pytest.mark.parametrize("op", ["start", "follow_up", "steer"])
@pytest.mark.parametrize("origin", ["human", "worker"])
def test_a_text_with_half_a_character_raises_before_any_connection(op, origin):
    address = {"socket": str(relay.sockets() / "none.sock"), "pid": os.getpid(), "started": "STARTED", "thread": THREAD}
    with pytest.raises(ValueError, match="whole characters"):
        getattr(codex_server, op)(address, "a" + chr(0xD800) + "b", origin)
