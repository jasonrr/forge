"""Offline checks for recorded messaging observations."""
import copy
import getpass
import hashlib
import json
import re
from pathlib import Path

import pytest

from muster import agent_inbox

GATE = Path(__file__).parent / "contract/messaging/gate.json"
DELIVERY = ["send", "accept", "turn-start", "receive", "reply", "complete", "observe"]


def report_text(row):
    fields = row["report_fields"]
    return (f"{row['slug']}: {row['outcome']} — PR #{fields['pr']} {fields['url']} | suite {fields['suite']} OK | "
            f"not fixed: {fields['not_fixed']} | needs human: {fields['needs_human']}")


def validate(rows):
    assert isinstance(rows, list) and rows
    seen = set()
    sequences = {}
    for row in rows:
        assert row["result"] in {"pass", "fail", "not-run"}
        assert row["reason"] and row["cleanup"] == "complete"
        for key in ("sender", "receiver"):
            assert all(row[key].get(k) for k in ("kind", "mode", "version", "session", "process"))
        assert row["machine"].get("version")
        identity = (row["case"], row["machine"]["version"], row["transport"], row["sender"]["kind"], row["sender"]["mode"],
                    row["receiver"]["kind"], row["receiver"]["mode"], row["operation"], row["slug"], row["outcome"])
        assert all(identity) and identity not in seen
        seen.add(identity)
        serialized = json.dumps(row)
        for forbidden in ("/Users/", "/home/", "/tmp/", "/var/folders/", "/private/", getpass.getuser(), "fake-token-canary"):
            assert forbidden not in serialized
        assert not re.search(r"(?i)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", serialized)
        events = row["events"]
        assert isinstance(events, list)
        for event in events:
            assert event["type"]
            if "digest" in event:
                assert re.fullmatch(r"[0-9a-f]{64}", event["digest"])
        if row["result"] != "pass":
            continue
        types = [e["type"] for e in events]
        if row["case"] == "tmux-pair-busy" and row["receiver"]["kind"] == "claude" and row["transport"] == SOCKET_PAIRS:
            # Claude by its removed socket route only: it read a report inside its running turn, so the report had no
            # turn or ACK of its own. By the inbox a busy report starts its own later turn, as for pi and omp.
            assert row["operation"] == "delivery" and types == ["send", "accept", "receive", "complete", "observe"]
            assert events[1]["status"] == 0
            assert all(e["session"] == row["receiver"]["session"] and e["process"] == row["receiver"]["process"] for e in events[2:4])
            assert events[0]["digest"] == events[2]["digest"] == hashlib.sha256(report_text(row).encode()).hexdigest()
            assert events[-1]["seconds"] >= 10 and events[-1]["duplicate_count"] == events[-1]["peer_count"] == 0
        elif row["operation"] in {"delivery", "lost-ack", "mixed-headless-delivery"}:
            if row["operation"] == "mixed-headless-delivery" or row["case"] in {"external-headless-worker", "external-headless-lost-result"}:
                assert row["operation"] == ("lost-ack" if row["case"] == "external-headless-lost-result" else "mixed-headless-delivery")
                assert row["sender"]["kind"] == "pi" and row["sender"]["mode"] == "interactive"
                assert row["sender"]["version"] == "1.10.0"
                assert row["receiver"]["kind"] == "codex" and row["receiver"]["mode"] == "app-server-unix"
                assert row["transport"] == "codex queue explicit scratch Unix endpoint"
            if row["operation"] == "lost-ack":
                assert types == ["send", "masked-result", *DELIVERY[2:]]
                assert events[1] == {"type": "masked-result", "status": 17, "acceptance_observed": False, "calls": 1}
            else:
                assert types == DELIVERY
                accept = events[1]
                assert "status" in accept or "tool_error" in accept
                assert accept.get("status", 0) == 0 and accept.get("tool_error", False) is False
            assert all(e["session"] == row["receiver"]["session"] and e["process"] == row["receiver"]["process"] for e in events[2:6])
            report = report_text(row)
            assert "\n" not in report and "\r" not in report
            assert events[0]["digest"] == events[3]["digest"] == hashlib.sha256(report.encode()).hexdigest()
            ack = f'ACK-{row["slug"][::-1]}-{row["outcome"]}'
            assert events[4]["text"] == ack
            assert ack not in report
            assert events[-1]["seconds"] >= 10 and events[-1]["duplicate_count"] == events[-1]["peer_count"] == 0
            if (row["case"].startswith(("idle-mixed-worker", "busy-mixed-worker", "approval-open-mixed-worker"))
                    or row["case"] in {"blocked-then-done", "blocked-then-failed", "lost-sender-result"}):
                sender = row["sender"]
                assert sender["kind"] in {"pi", "omp"}
                assert sender["version"] == {"pi": "1.10.0", "omp": "19.7.1"}[sender["kind"]]
                assert row["receiver"]["kind"] == "codex" and row["receiver"]["mode"] == "explicit-shared-server"
                assert row["receiver"]["version"] == "0.179.0"
                assert row["transport"] == "codex queue explicit scratch Unix endpoint"
                if row["case"].startswith("idle-mixed-worker"):
                    assert row["operation"] == "delivery"
                    mode = row["case"].removeprefix("idle-mixed-worker-")
                    assert mode == sender["mode"]
                    assert mode == "interactive" or (sender["kind"], mode) == ("omp", "rpc")
                elif row["case"] in {"blocked-then-done", "blocked-then-failed", "lost-sender-result"}:
                    assert sender["mode"] == "interactive"
                    assert row["operation"] == ("lost-ack" if row["case"] == "lost-sender-result" else "delivery")
            if row["case"].startswith(("busy-mixed-worker", "approval-open-mixed-worker")):
                assert row["operation"] == "delivery"
                mode = row["case"].removeprefix("busy-mixed-worker-").removeprefix("approval-open-mixed-worker-")
                assert row["sender"]["mode"] == mode
                assert mode == "interactive" or (row["sender"]["kind"], mode) == ("pi", "print-json")
            if row["case"].startswith("busy-mixed-worker-"):
                assert all(events[-1].get(key) is True for key in ("marker_tool_observed_before_send",
                           "marker_released_after_acceptance", "original_completed_before_delivery"))
                if row["sender"]["kind"] == "omp":
                    assert events[-1]["held_receipt_count"] == events[-1]["held_completion_count"] == 0
            if row["case"].startswith("approval-open-mixed-worker-"):
                assert row["operation"] == "delivery"
                assert events[-1]["pane_equal_while_held"] is True
                assert events[-1]["held_receipt_count"] == 0
                assert events[-1]["operator_resolution_confirmed"] is True
            if row["case"] in {"blocked-then-done", "blocked-then-failed"}:
                sequences.setdefault((row["case"], row["slug"]), []).append(row)
        elif row["case"] == "orca-alternate-submission":
            assert row["operation"] == "automatic-submission"
            assert row["sender"]["kind"] == "controller"
            assert row["receiver"]["kind"] == "codex" and row["receiver"]["mode"] == "interactive"
            if row["payload"] == "file-reference":
                assert row["sender"]["mode"] == "external" and row["transport"] == "Orca native input"
                assert types == ["send", "accept", "hook-receipt", "observe"]
                assert events[0]["bytes"] == 37 and events[1]["input_accepted"] is True
                assert events[-1]["native_turn_started"] is False
            else:
                assert row["payload"] == "initial-argv"
                assert row["sender"]["mode"] == "launcher" and row["transport"] == "Orca native initial argv"
                assert types == ["launch", "hook-receipt", "observe"]
                assert events[0]["bytes"] == 20 and events[-1]["separate_send"] is False
            assert events[0]["digest"] == events[-2]["digest"]
            assert events[-2]["matched"] is True and events[-2]["session"] == row["receiver"]["session"]
            assert events[-1]["session_bound_stop"] is True and events[-1]["distinct_reply"] is True
            assert events[-1]["manual_submit"] is False
        elif row["operation"] == "caller-capture":
            assert types == ["send", "exit", "result"]
            assert events[1]["status"] == 0 and events[2]["matched"] is True
        elif row["operation"] == "caller-cancellation":
            assert types == ["send", "active-tool-observed", "signal", "exit", "result"]
            assert events[2]["signal"] == "SIGINT" and events[3]["status"] != 0
            assert events[4]["completion_credit"] is False
        elif row["operation"] == "controller-prompt":
            assert types[0] == "send" and events[0]["digest"]
            kind = row["receiver"]["kind"]
            if kind == "codex":
                assert types == ["send", "turn-started", "user-item-completed", "agent-item-completed", "turn-completed"]
                assert events[3]["text"] == "ACK-" + row["slug"] and events[4]["status"] == "completed"
            else:
                assert kind in {"pi", "omp"}
                assert types[:7] == ["send", "prompt-response", "agent-start", "turn-start", "message-end", "turn-end", "agent-end"]
                assert events[1]["status"] == "success" and events[4]["text"] == row["slug"]
                assert events[-1] == {"type": "exit", "status": 0}
        elif row["operation"] == "controller-reconnect":
            assert types == ["send", "first-completed", "client-closed", "server-alive", "thread-resumed", "send", "second-completed"]
            assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "rpc-client"
            assert row["receiver"]["kind"] == "codex" and row["receiver"]["mode"] == "app-server-unix"
            assert row["transport"] == "codex native RPC"
            assert events[3]["same_process"] is True and events[4]["same_thread"] is True
            assert events[1]["matched"] is True and events[6]["matched"] is True
        elif row["operation"] == "controller-follow-up":
            if row["receiver"]["kind"] == "codex":
                assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "rpc-client"
                assert row["receiver"]["mode"] == "app-server-unix" and row["transport"] == "codex native RPC"
                assert types == ["tool-start", "send", "follow-up-accepted", "marker-release", "original-completed",
                                 "receive", "reply", "second-completed", "observe"]
                assert events[1]["digest"] == events[5]["digest"] == hashlib.sha256(report_text(row).encode()).hexdigest()
                assert events[2]["status"] == 0 and events[4]["status"] == events[7]["status"] == "completed"
                assert events[6]["text"] == f'ACK-{row["slug"][::-1]}-{row["outcome"]}'
                assert events[6]["text"] not in report_text(row)
                assert all(events[7][key] is True for key in ("same_process", "same_thread", "distinct_turn"))
                assert events[8]["seconds"] >= 10 and events[8]["receipt_count"] == events[8]["ack_count"] == 1
            else:
                assert types == ["tool-start", "follow-up-accepted", "marker-release", "tool-end", "receive", "reply", "agent-settled"]
                assert events[4]["matched"] is True and events[5]["matched"] is True
        elif row["operation"] == "replacement":
            assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "rpc-client"
            kind = row["receiver"]["kind"]
            assert kind in {"pi", "omp"} and row["receiver"]["mode"] == "rpc" and row["transport"] == f"{kind} RPC stdio"
            assert types == ["send", "original-completed", "original-exit", "replacement-started", "send",
                             "replacement-completed", "replacement-exit"]
            assert events[2]["status"] == events[6]["status"] == 0
            assert events[3]["distinct_process"] is True and events[3]["distinct_session"] is True
            assert events[4]["token"] != row["slug"]
            for sent, completed, token in ((events[0], events[1], row["slug"]),
                                           (events[4], events[5], events[4]["token"])):
                assert sent["digest"] == hashlib.sha256(f"Reply with exactly ACK-{token}".encode()).hexdigest()
                assert completed["text"] == "ACK-" + token and completed["matched"] is True
        elif row["case"] == "external-interactive-interrupt":
            assert row["operation"] == "interrupt"
            assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "rpc-client"
            assert row["receiver"]["kind"] == "codex" and row["receiver"]["mode"] == "explicit-shared-server"
            assert row["transport"] == "codex native RPC"
            assert types == ["turn-start", "command-started", "thread-resumed", "interrupt",
                             "turn-completed", "original-recovery", "peer-unchanged"]
            assert events[0]["digest"] and events[1]["approval_visible"] is False
            assert events[2]["same_thread"] is True and events[2]["same_active_turn"] is True
            assert events[3]["accepted"] is True
            assert events[4]["status"] == "interrupted" and events[4]["native_abort"] is True
            assert all(events[5][key] is True for key in ("matched", "same_tui", "same_server", "completed"))
            assert events[6]["matched"] is True
        elif row["operation"] == "interrupt":
            assert types == ["turn-start", "command-started", "interrupt", "turn-completed", "original-recovery", "peer-recovery"]
            assert events[2]["accepted"] is True and events[3]["status"] == "interrupted"
            assert events[4]["matched"] is True and events[5]["matched"] is True
        elif row["operation"] == "agent-inbox":
            assert row["transport"] == "agent inbox" and row["receiver"]["kind"] in set(agent_inbox.KINDS)
            assert row["receiver"]["mode"] in {"plain", "role"}
            assert types == ["send", "answer", "observe"] and events[0]["op"] in agent_inbox.ALL_OPS
            assert events[1]["ok"] is (events[1].get("refused") is None) and events[2]["matched"] is True
            assert events[2].get("wall_held", row["receiver"]["mode"] == "plain") is True
        elif row["operation"] == "stale-refusal":
            assert types == ["send", "refuse", "observe"]
            assert events[1]["delivered"] is False
            assert events[2]["seconds"] >= 10
            assert events[2]["duplicate_count"] == events[2]["peer_count"] == events[2]["successor_count"] == 0
        else:
            pytest.fail(f"Pass evidence is undefined for {row['operation']}")

    for (case, _), sequence in sequences.items():
        final = case.removeprefix("blocked-then-")
        assert [row["outcome"] for row in sequence] == ["blocked", final]
        assert sequence[0]["receiver"] == sequence[1]["receiver"]
        first, second = (row["sender"] for row in sequence)
        assert all(first[key] == second[key] for key in ("kind", "mode", "version"))
        assert all(first[key] != second[key] for key in ("process", "session"))
        for row in sequence:
            assert row["events"][-1]["total_sequence_reports"] == 2
            assert row["events"][-1]["latest_outcome"] == final


def test_recorded_observations():
    validate(json.loads(GATE.read_text()))


def probe_rows(kind):
    rows = json.loads(GATE.read_text())
    return {row["case"]: row for row in rows if row["case"].startswith(f"tmux-inbox-probe-{kind}-")}


def test_claude_inbox_probe_is_recorded():
    """History: the socket route these rows prove was removed in stage 2 (Claude takes messages by its agent inbox)."""
    rows = probe_rows("claude")
    assert set(rows) == {f"tmux-inbox-probe-claude-{name}" for name in ("idle", "busy", "dialog", "bypass-recipient")}
    for row in rows.values():
        assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "external-script"
        assert row["receiver"]["kind"] == "claude" and row["receiver"]["mode"] == "interactive"
        assert row["transport"] == "claude session inbox socket"


KINDS = ("claude", "codex", "pi", "omp")
PAIR_CASES = ("done", "failed", "blocked", "blocked-then-done", "blocked-then-failed", "busy", "approval",
              "replacement", "lost-sender-result")
PAIR_DISPATCHERS = ["codex", "claude", "pi", "omp"]  # a task adds its dispatcher kind here before it records that kind's rows


def pair_rows():
    return [row for row in json.loads(GATE.read_text()) if row["case"].startswith("tmux-pair-")]


SOCKET_PAIRS = "tmux standalone report"  # every pair row but the ones of a Claude dispatcher run since stage 2
INBOX_PAIRS = "agent inbox"  # a report to a Claude dispatcher by its inbox (stage 2)


def check_pairs(rows):
    for row in rows:
        assert row["case"].removeprefix("tmux-pair-") in PAIR_CASES
        assert row["sender"]["kind"] in KINDS and row["sender"]["mode"] == "interactive"
        assert row["receiver"]["kind"] in KINDS
        assert row["receiver"]["mode"] in (("explicit-shared-server", "own-server") if row["receiver"]["kind"] == "codex" else ("interactive",))
        assert row["transport"] in ((SOCKET_PAIRS, INBOX_PAIRS) if row["receiver"]["kind"] == "claude" else (SOCKET_PAIRS,))
        case = row["case"].removeprefix("tmux-pair-")
        stale = case == "replacement" and row["receiver"]["mode"] != "explicit-shared-server"
        assert row["operation"] == ("stale-refusal" if stale else "lost-ack" if case == "lost-sender-result" else "delivery")
        # Claude draws a waiting message above its dialog, by its removed socket route and by the inbox alike, so for
        # Claude only the dialog must stay equal. Reading a report inside the running turn was the socket route's only
        # (rows kept as history): by the inbox a busy report starts its own later turn, as for pi and omp.
        claude = row["receiver"]["kind"] == "claude"
        if row["result"] == "pass" and case == "approval":
            assert row["events"][-1].get("dialog_equal_while_held" if claude else "pane_equal_while_held") is True
            assert row["events"][-1]["held_receipt_count"] == 0
        if row["result"] == "pass" and case == "busy":
            inside = claude and row["transport"] == SOCKET_PAIRS
            assert row["events"][-1].get("read_in_running_turn" if inside else "original_completed_before_delivery") is True


def test_pair_rows_are_well_formed():
    check_pairs(pair_rows())


def pair_row(case, receiver, observe, types=None):
    row = delivery()
    at = {"session": "s2", "process": "p2"}
    row.update(case=f"tmux-pair-{case}", transport="tmux standalone report")
    row["receiver"] = dict(row["receiver"], kind=receiver)
    if types:
        row["events"] = [event for event in row["events"] if event["type"] in types]
    assert row["events"][2].items() >= at.items()
    row["events"][-1].update(observe)
    return row


def test_a_claude_dispatcher_by_its_inbox_is_judged_as_pi_and_omp_but_for_its_dialog():
    inside = ("send", "accept", "receive", "complete", "observe")
    row = pair_row("busy", "claude", {"original_completed_before_delivery": True})
    row["transport"] = INBOX_PAIRS
    validate([row])
    check_pairs([row])
    socket_rule = pair_row("busy", "claude", {"read_in_running_turn": True}, inside)
    socket_rule["transport"] = INBOX_PAIRS
    with pytest.raises(AssertionError):
        validate([socket_rule])
    held = pair_row("approval", "claude", {"dialog_equal_while_held": True, "pane_equal_while_held": False,
                                           "held_receipt_count": 0})
    held["transport"] = INBOX_PAIRS
    check_pairs([held])  # Claude draws the waiting report above its dialog: only the dialog must stay equal
    for change in ({"dialog_equal_while_held": False}, {"held_receipt_count": 1}):
        damaged = copy.deepcopy(held)
        damaged["events"][-1].update(change)
        with pytest.raises(AssertionError):
            check_pairs([damaged])
    for kind in ("pi", "omp"):
        other = pair_row("busy", kind, {"original_completed_before_delivery": True})
        other["transport"] = INBOX_PAIRS
        with pytest.raises(AssertionError):
            check_pairs([other])


def test_only_a_claude_dispatcher_may_read_a_report_in_its_running_turn():
    inside = ("send", "accept", "receive", "complete", "observe")
    row = pair_row("busy", "claude", {"read_in_running_turn": True}, inside)
    validate([row])
    check_pairs([row])
    for change in ({"duplicate_count": 1}, {"peer_count": 1}, {"read_in_running_turn": False}):
        damaged = copy.deepcopy(row)
        damaged["events"][-1].update(change)
        with pytest.raises(AssertionError):
            validate([damaged])
            check_pairs([damaged])
    for at, change in ((1, {"status": 1}), (2, {"session": "s9"}), (2, {"digest": "0" * 64}), (3, {"process": "p9"}), (4, {"seconds": 9})):
        damaged = copy.deepcopy(row)
        damaged["events"][at].update(change)
        with pytest.raises(AssertionError):
            validate([damaged])
    for kind in ("pi", "omp"):
        with pytest.raises(AssertionError):
            validate([pair_row("busy", kind, {"original_completed_before_delivery": True}, inside)])
        with pytest.raises(AssertionError):
            check_pairs([pair_row("busy", kind, {"read_in_running_turn": True})])


def test_only_a_claude_dispatcher_may_change_its_pane_beside_an_open_dialog():
    held = {"dialog_equal_while_held": True, "pane_equal_while_held": False, "held_receipt_count": 0}
    row = pair_row("approval", "claude", held)
    validate([row])
    check_pairs([row])
    for kind, change in (("claude", {"dialog_equal_while_held": False}), ("claude", {"held_receipt_count": 1}), ("pi", {}), ("omp", {})):
        with pytest.raises(AssertionError):
            check_pairs([pair_row("approval", kind, {**held, **change})])


def test_a_codex_dispatcher_with_its_own_server_is_judged_as_pi_and_omp():
    row = pair_row("done", "codex", {})
    row["receiver"]["mode"] = "own-server"
    check_pairs([row])
    stale = pair_row("replacement", "codex", {})
    stale["receiver"]["mode"] = "own-server"
    with pytest.raises(AssertionError):
        check_pairs([stale])  # its server died with the replaced Codex: only a stale refusal passes
    stale["operation"] = "stale-refusal"
    check_pairs([stale])
    shared = copy.deepcopy(stale)
    shared["receiver"]["mode"] = "explicit-shared-server"
    with pytest.raises(AssertionError):
        check_pairs([shared])
    for mode in ("interactive", "app-server-unix"):
        damaged = copy.deepcopy(row)
        damaged["receiver"]["mode"] = mode
        with pytest.raises(AssertionError):
            check_pairs([damaged])


@pytest.mark.parametrize("dispatcher", KINDS)
def test_pairs_recorded(dispatcher):
    if dispatcher not in PAIR_DISPATCHERS:
        pytest.skip("this dispatcher's pairs are not run yet")
    rows = [row for row in pair_rows() if row["receiver"]["kind"] == dispatcher]
    for worker in KINDS:
        for case in PAIR_CASES:
            found = [row for row in rows if row["sender"]["kind"] == worker and row["case"] == f"tmux-pair-{case}"]
            want = ["blocked", case.removeprefix("blocked-then-")] if case.startswith("blocked-then-") else None
            assert found, (worker, dispatcher, case)
            for mode in {row["receiver"]["mode"] for row in found} if want else ():  # a Codex has rows of two modes
                sets = [row for row in found if row["receiver"]["mode"] == mode]
                if any(row["result"] == "pass" for row in sets):
                    assert [row["outcome"] for row in sets] == want and all(row["result"] == "pass" for row in sets), (worker, case)


def delivery():
    sender = {"kind": "claude", "mode": "interactive", "version": "test", "session": "s1", "process": "p1"}
    receiver = dict(sender, session="s2", process="p2")
    row = {"case": "idle", "sender": sender, "receiver": receiver, "machine": {"version": "test"}, "transport": "tmux",
           "operation": "delivery", "outcome": "done", "reason": "observed", "cleanup": "complete", "result": "pass",
           "slug": "abc", "report_fields": {"pr": 1, "url": "https://example.invalid/pr/1", "suite": 0,
                                              "not_fixed": "none", "needs_human": "none"}}
    digest = hashlib.sha256(report_text(row).encode()).hexdigest()
    events = [{"type": "send", "digest": digest}, {"type": "accept", "status": 0}]
    for name in DELIVERY[2:6]:
        events.append({"type": name, "session": "s2", "process": "p2"})
    events[3]["digest"] = digest
    events[4]["text"] = "ACK-cba-done"
    events.append({"type": "observe", "seconds": 10, "duplicate_count": 0, "peer_count": 0})
    row["events"] = events
    return row


def test_rejects_damaged_delivery():
    row = delivery()
    validate([row])
    for mutation in (
        lambda r: r["events"].pop(2),
        lambda r: r["events"][1].update(status=1),
        lambda r: r["events"][1].update(status=1, tool_error=False),
        lambda r: r["events"][1].update(status=0, tool_error=True),
        lambda r: r.update(reason="/tmp/synthetic-scratch"),
        lambda r: r.update(reason="/var/folders/synthetic-scratch"),
        lambda r: r.update(reason="/private/synthetic-scratch"),
        lambda r: r["sender"].update(session="12345678-1234-1234-1234-123456789abc"),
        lambda r: r["events"][2].update(event_id="12345678-1234-1234-1234-123456789abc"),
        lambda r: r["events"][2].update(session="s3"),
        lambda r: r["events"][4].update(process="successor"),
        lambda r: r["events"].insert(5, r["events"][2]),
        lambda r: r["events"].reverse(),
        lambda r: r["events"][-1].update(duplicate_count=1),
        lambda r: r["events"][-1].update(peer_count=1),
        lambda r: r["events"][-1].update(seconds=0),
        lambda r: r.update(cleanup="incomplete"),
        lambda r: r.update(reason="fake-token-canary"),
        lambda r: r["events"][4].update(text="synthetic"),
        lambda r: r["events"][3].update(digest="0" * 64),
    ):
        damaged = copy.deepcopy(row)
        mutation(damaged)
        with pytest.raises(AssertionError):
            validate([damaged])
    with pytest.raises(AssertionError):
        validate([row, row])


def test_rejects_expected_ack_inside_input_even_with_matching_digest():
    row = delivery()
    row["report_fields"]["needs_human"] = "ACK-cba-done"
    digest = hashlib.sha256(report_text(row).encode()).hexdigest()
    row["events"][0]["digest"] = row["events"][3]["digest"] = digest
    with pytest.raises(AssertionError):
        validate([row])


def test_rejects_incomplete_or_reordered_successful_outcome_sequence():
    rows = [row for row in json.loads(GATE.read_text())
            if row["slug"] == "mixed-7eaa73ccfb4be0ff" and row["result"] == "pass"]
    validate(rows)
    with pytest.raises(AssertionError):
        validate(rows[:1])
    with pytest.raises(AssertionError):
        validate(list(reversed(rows)))
    damaged = copy.deepcopy(rows)
    damaged[1]["events"][-1]["latest_outcome"] = "blocked"
    with pytest.raises(AssertionError):
        validate(damaged)
    for mutation in (
        {"mode": "rpc"},
        {"kind": "omp", "version": "19.7.1"},
        {"process": rows[0]["sender"]["process"]},
    ):
        damaged = copy.deepcopy(rows)
        damaged[1]["sender"].update(mutation)
        with pytest.raises(AssertionError):
            validate(damaged)


def test_idle_mixed_worker_route():
    row = next(row for row in json.loads(GATE.read_text()) if row["slug"] == "probe8c4c993738782bb1")
    validate([row])
    for mutation in (
        {"sender": dict(row["sender"], mode="rpc")},
        {"sender": dict(row["sender"], version="test")},
        {"transport": "ACP"},
    ):
        damaged = copy.deepcopy(row)
        damaged.update(mutation)
        with pytest.raises(AssertionError):
            validate([damaged])


def validate_interactive_route_dispositions(rows):
    kinds = {"claude", "codex", "pi", "omp"}
    expected = {(sender, receiver, "explicit-shared-server" if receiver == "codex" else "interactive")
                for sender in kinds for receiver in kinds}
    expected.update((sender, "codex", "no-daemon") for sender in kinds)
    dispositions = [row for row in rows if row["case"] == "interactive-route-prerequisite"]
    actual = {(row["sender"]["kind"], row["receiver"]["kind"], row["receiver"]["mode"]) for row in dispositions}
    assert len(dispositions) == len(actual)
    observed = {(row["sender"]["kind"], row["receiver"]["kind"], row["receiver"]["mode"])
                for row in rows if row["sender"]["mode"] == "interactive" and row["result"] == "pass"
                and row["operation"] == "delivery"}
    assert actual == expected - observed
    for row in dispositions:
        assert row["result"] == "not-run" and not row["events"] and row["reason"]
        assert row["sender"]["mode"] == "interactive" and row["operation"] == "delivery"
        assert set(row["downstream_not_run"]) == {"done", "blocked", "failed", "blocked-then-done", "blocked-then-failed", "busy", "approval", "replacement/refusal", "lost-ack", "multiline", "interrupt"}


def test_interactive_route_dispositions():
    rows = json.loads(GATE.read_text())
    validate_interactive_route_dispositions(rows)
    for field, value in (("operation", "controller-prompt"), ("sender", {"kind": "claude", "mode": "rpc"})):
        damaged = copy.deepcopy(rows)
        next(row for row in damaged if row["case"] == "interactive-route-prerequisite" and row["sender"]["kind"] == "claude")[field] = value
        with pytest.raises(AssertionError):
            validate_interactive_route_dispositions(damaged)
    damaged = copy.deepcopy(rows)
    original = next(row for row in damaged if row["case"] == "interactive-route-prerequisite" and row["sender"]["kind"] == "claude" and row["receiver"]["kind"] == "codex")
    duplicate = copy.deepcopy(original)
    duplicate["sender"], duplicate["receiver"] = duplicate["receiver"], duplicate["sender"]
    damaged.append(duplicate)
    with pytest.raises(AssertionError):
        validate_interactive_route_dispositions(damaged)


def validate_one_shot_coverage(rows):
    operations = {"outbound-before-exit": "delivery", "inbound-while-alive": "delivery",
                  "normal-exit": "caller-capture", "refusal-after-exit": "stale-refusal"}
    one_shot_modes = {"claude": {"print", "print-json", "bare-print"}, "codex": {"exec"},
                      "pi": {"print", "print-json"}, "omp": {"print", "print-json"}}
    expected = {(kind, case) for kind in one_shot_modes for case in operations}
    actual = set()
    for row in rows:
        case = row["case"]
        if case not in operations:
            continue
        assert row["operation"] == operations[case]
        inbound = case in {"inbound-while-alive", "refusal-after-exit"}
        worker, peer = (row["receiver"], row["sender"]) if inbound else (row["sender"], row["receiver"])
        kind = worker["kind"]
        assert worker["mode"] in one_shot_modes[kind]
        if row["result"] == "not-run":
            assert not row["events"] and row["reason"]
        if case == "normal-exit":
            assert peer["kind"] == "controller" and peer["mode"] == "caller"
        elif inbound and peer["kind"] == "controller":
            assert peer["mode"] == "external"
            continue  # A controller observation cannot satisfy the same-kind worker requirement.
        else:
            assert peer["kind"] == kind and peer["mode"] in {"interactive", "explicit-shared-server"}
        actual.add((kind, case))
    assert actual == expected


def test_one_shot_operation_coverage():
    rows = json.loads(GATE.read_text())
    validate_one_shot_coverage(rows)
    for field, value in (("operation", "controller-prompt"), ("sender", {"kind": "codex", "mode": "rpc"})):
        damaged = copy.deepcopy(rows)
        outbound = next(row for row in damaged if row["case"] == "outbound-before-exit" and row["sender"]["kind"] == "codex")
        outbound[field] = value
        with pytest.raises(AssertionError):
            validate_one_shot_coverage(damaged)
    for case in ("inbound-while-alive", "refusal-after-exit"):
        damaged = [row for row in rows if not (row["case"] == case and row["sender"]["kind"] == "codex")]
        with pytest.raises(AssertionError):
            validate_one_shot_coverage(damaged)


def test_caller_cancellation_does_not_credit_completion():
    row = next(row for row in json.loads(GATE.read_text()) if row["operation"] == "caller-cancellation")
    validate([row])
    for index, key, value in ((3, "status", 0), (4, "completion_credit", True)):
        damaged = copy.deepcopy(row)
        damaged["events"][index][key] = value
        with pytest.raises(AssertionError):
            validate([damaged])


PERSISTENT_MODES = {"claude": {"sdk"}, "codex": {"app-server-stdio", "app-server-unix"},
                    "pi": {"rpc"}, "omp": {"rpc"}}
PERSISTENT_OPERATIONS = {"controller-prompt", "controller-follow-up", "controller-reconnect", "interrupt",
                         "external-delivery", "outbound-delivery", "lost-ack", "replacement"}


def validate_persistent_coverage(rows):
    dispositions = [row for row in rows if row["case"] == "persistent-route-prerequisite"]
    keys = []
    for row in dispositions:
        persistent, other = ((row["sender"], row["receiver"]) if row["operation"] == "outbound-delivery"
                             else (row["receiver"], row["sender"]))
        kind = persistent["kind"]
        assert persistent["mode"] in PERSISTENT_MODES[kind]
        if row["operation"] in {"external-delivery", "outbound-delivery"}:
            assert other["kind"] == kind and other["mode"] == "interactive-peer"
        else:
            assert other["kind"] == "controller" and other["mode"] == "rpc-client"
        assert row["operation"] in PERSISTENT_OPERATIONS
        assert row["result"] == "not-run" and not row["events"] and row["reason"]
        keys.append((kind, row["operation"]))
    assert len(keys) == len(set(keys))
    native_transports = {("pi", "rpc"): {"pi RPC stdio"},
                         ("omp", "rpc"): {"omp RPC stdio", "omp native RPC"},
                         ("codex", "app-server-stdio"): {"Codex App Server JSON-RPC"},
                         ("codex", "app-server-unix"): {"codex native RPC"},
                         ("claude", "sdk"): {"Agent SDK"}}
    observed = set()
    for row in rows:
        kind, mode = row["receiver"]["kind"], row["receiver"]["mode"]
        operation = row["operation"]
        if (row["result"] == "not-run" or row["sender"]["kind"] != "controller"
                or row["sender"]["mode"] != "rpc-client"
                or mode not in PERSISTENT_MODES.get(kind, set()) or operation not in PERSISTENT_OPERATIONS):
            continue
        assert operation not in {"external-delivery", "outbound-delivery"}
        assert row["transport"] in native_transports[kind, mode]
        if operation == "controller-reconnect":
            assert (kind, mode, row["transport"]) == ("codex", "app-server-unix", "codex native RPC")
        observed.add((kind, operation))
    assert set(keys) == {(kind, operation) for kind in PERSISTENT_MODES for operation in PERSISTENT_OPERATIONS} - observed


def test_persistent_mode_coverage():
    rows = json.loads(GATE.read_text())
    validate_persistent_coverage(rows)
    outbound = [row for row in rows if row["case"] == "persistent-route-prerequisite"
                and row["operation"] == "outbound-delivery"]
    assert len(outbound) == 4
    for row in outbound:
        assert row["sender"]["mode"] in PERSISTENT_MODES[row["sender"]["kind"]]
        assert row["receiver"]["mode"] == "interactive-peer"
        damaged = copy.deepcopy(rows)
        swapped = next(r for r in damaged if r["slug"] == row["slug"])
        swapped["sender"], swapped["receiver"] = swapped["receiver"], swapped["sender"]
        with pytest.raises(AssertionError):
            validate_persistent_coverage(damaged)
    for field, value in (("operation", "controller-prompt"), ("receiver", {"kind": "omp", "mode": "rpc"})):
        damaged = copy.deepcopy(rows)
        row = next(row for row in damaged if row["case"] == "persistent-route-prerequisite"
                   and row["sender"]["kind"] == "omp" and row["operation"] == "outbound-delivery")
        row[field] = value
        with pytest.raises(AssertionError):
            validate_persistent_coverage(damaged)


def test_persistent_coverage_rejects_controller_as_peer_and_acp_reconnect():
    rows = json.loads(GATE.read_text())
    damaged = copy.deepcopy(rows)
    interrupt = next(row for row in damaged if row["slug"] == "omp-rpc-6dcfe4d877bd4108")
    disposition = next(row for row in damaged if row["case"] == "persistent-route-prerequisite"
                       and row["receiver"]["kind"] == "omp" and row["operation"] == "external-delivery")
    interrupt["operation"] = "external-delivery"
    disposition["operation"] = "interrupt"
    disposition["sender"] = interrupt["sender"]
    with pytest.raises(AssertionError):
        validate_persistent_coverage(damaged)
    damaged = copy.deepcopy(rows)
    reconnect = next(row for row in damaged if row["operation"] == "controller-reconnect" and row["result"] == "pass")
    reconnect["transport"] = "ACP"
    with pytest.raises(AssertionError):
        validate(damaged)
    with pytest.raises(AssertionError):
        validate_persistent_coverage(damaged)


def test_rejects_false_replacement_and_headless_busy_receipt():
    rows = json.loads(GATE.read_text())
    for slug, index, key, value in (("replace-aa8c701c55f568ce", 3, "distinct_session", False),
                                     ("rpcbusy-2bf50cf88dd1212e", 7, "same_process", False),
                                     ("rpcbusy-2bf50cf88dd1212e", 8, "ack_count", 2)):
        damaged = copy.deepcopy(next(row for row in rows if row["slug"] == slug))
        damaged["events"][index][key] = value
        with pytest.raises(AssertionError):
            validate([damaged])


def test_lost_sender_result_requires_native_receipt_not_acceptance():
    row = delivery()
    row["operation"] = "lost-ack"
    row["events"][1] = {"type": "masked-result", "status": 17, "acceptance_observed": False, "calls": 1}
    validate([row])
    for mutation in (lambda r: r["events"][1].update(acceptance_observed=True),
                     lambda r: r["events"][1].update(calls=2),
                     lambda r: r["events"][3].update(digest="0" * 64)):
        damaged = copy.deepcopy(row)
        mutation(damaged)
        with pytest.raises(AssertionError):
            validate([damaged])


def test_approval_delivery_requires_unchanged_pane_and_operator_resolution():
    rows = [row for row in json.loads(GATE.read_text())
            if row["case"].startswith("approval-open-mixed-worker-") and row["result"] == "pass"]
    assert {row["sender"]["mode"] for row in rows} >= {"print-json", "interactive"}
    for row in rows:
        validate([row])
        for field, value in (("pane_equal_while_held", False), ("held_receipt_count", 1),
                             ("operator_resolution_confirmed", False)):
            damaged = copy.deepcopy(row)
            damaged["events"][-1][field] = value
            with pytest.raises(AssertionError):
                validate([damaged])


def test_threshold_stop_requires_exact_prompt_session(tmp_path):
    from muster import launcher
    from tests.test_orca_live import threshold_receipt

    digest = hashlib.sha256(b"synthetic threshold").hexdigest()
    launcher.append_receipt(tmp_path, {"sha256": digest}, {"session_id": "original"}, 10)
    launcher.append_receipt(tmp_path, {"event": "stop"}, {"session_id": "peer"}, 11)
    assert threshold_receipt(tmp_path, digest, 9) == (True, False)
    launcher.append_receipt(tmp_path, {"event": "stop"}, {"session_id": "original"}, 8)
    assert threshold_receipt(tmp_path, digest, 9) == (True, False)
    launcher.append_receipt(tmp_path, {"event": "stop"}, {"session_id": "original"}, 12)
    assert threshold_receipt(tmp_path, digest, 9) == (True, True)
    launcher.append_receipt(tmp_path, {"sha256": digest}, {"session_id": "peer"}, 13)
    assert threshold_receipt(tmp_path, digest, 9) == (False, False)


def validate_home_coverage(rows):
    home = [row for row in rows if row["case"] == "home-route-prerequisite"]
    assert {(row["receiver"]["kind"], row["operation"]) for row in home} == {
        (kind, operation) for kind in ("claude", "codex", "pi", "omp")
        for operation in ("start", "chat", "reply", "queue", "interrupt", "approval")
    }
    assert len(home) == 24
    assert all(row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "home"
               and row["receiver"]["mode"] == "interactive" and row["transport"] == "Home tmux candidate"
               and row["result"] == "not-run" and not row["events"] for row in home)


def test_home_and_threshold_dispositions():
    rows = json.loads(GATE.read_text())
    validate_home_coverage(rows)
    threshold = [row for row in rows if row["case"] == "orca-payload-threshold"]
    assert {row["payload"]: row["result"] for row in threshold} == {
        "short-32": "fail", "999": "fail", "1001": "not-run", "startup-envelope": "not-run"
    }
    assert len(threshold) == 4
    for row in threshold:
        assert row["operation"] == "automatic-submission"
        if row["result"] == "fail":
            assert row["events"][-1] == {"type": "observe", "native_turn_started": False,
                                         "distinct_reply": False, "session_bound_stop": False,
                                         "manual_submit": False}
        else:
            assert not row["events"]


def test_rejects_headless_controller_as_native_mixed_worker():
    row = next(row for row in json.loads(GATE.read_text()) if row["operation"] == "mixed-headless-delivery")
    validate([row])
    for field, value in (("sender", {"kind": "controller", "mode": "rpc-client"}),
                         ("receiver", {"kind": "codex", "mode": "explicit-shared-server"})):
        damaged = copy.deepcopy(row)
        damaged[field].update(value)
        with pytest.raises(AssertionError):
            validate([damaged])


def test_threshold_failed_evidence_cannot_credit_delivery():
    row = next(row for row in json.loads(GATE.read_text()) if row["case"] == "orca-payload-threshold"
               and row["result"] == "fail")
    validate([row])
    row["result"] = "pass"
    with pytest.raises(pytest.fail.Exception):
        validate([row])


def test_mixed_headless_and_home_route_identity():
    rows = json.loads(GATE.read_text())
    for case in ("external-headless-worker", "external-headless-lost-result"):
        row = next(row for row in rows if row["case"] == case and row["result"] == "pass")
        validate([row])
        for field, value in (("sender", {"version": "1.5.0"}), ("transport", "ACP")):
            damaged = copy.deepcopy(row)
            if field == "sender":
                damaged[field].update(value)
            else:
                damaged[field] = value
            with pytest.raises(AssertionError):
                validate([damaged])
    for field, value in (("receiver", {"mode": "rpc"}), ("transport", "ACP")):
        damaged = copy.deepcopy(rows)
        row = next(row for row in damaged if row["case"] == "home-route-prerequisite")
        if field == "receiver":
            row[field].update(value)
        else:
            row[field] = value
        with pytest.raises(AssertionError):
            validate_home_coverage(damaged)


def test_interactive_external_interrupt_requires_original_tui_and_peer_isolation():
    row = delivery()
    row.update(case="external-interactive-interrupt", operation="interrupt", transport="codex native RPC")
    row["sender"].update(kind="controller", mode="rpc-client")
    row["receiver"].update(kind="codex", mode="explicit-shared-server")
    row["events"] = [
        {"type": "turn-start", "digest": "a" * 64},
        {"type": "command-started", "approval_visible": False},
        {"type": "thread-resumed", "same_thread": True, "same_active_turn": True},
        {"type": "interrupt", "accepted": True},
        {"type": "turn-completed", "status": "interrupted", "native_abort": True},
        {"type": "original-recovery", "matched": True, "same_tui": True, "same_server": True, "completed": True},
        {"type": "peer-unchanged", "matched": True},
    ]
    validate([row])
    recorded = next(row for row in json.loads(GATE.read_text()) if row["slug"] == "interrupt-interactive-788f8e916e6ee973")
    assert recorded["result"] == "pass" and recorded["operation"] == "interrupt"
    validate([recorded])
    for index, key, value in ((1, "approval_visible", True), (2, "same_active_turn", False),
                              (4, "native_abort", False), (5, "same_tui", False),
                              (5, "same_server", False), (6, "matched", False)):
        damaged = copy.deepcopy(row)
        damaged["events"][index][key] = value
        with pytest.raises(AssertionError):
            validate([damaged])
    for mode in ("app-server-unix", "interactive"):
        damaged = copy.deepcopy(row)
        damaged["receiver"]["mode"] = mode
        with pytest.raises(AssertionError):
            validate([damaged])
    damaged = copy.deepcopy(row)
    damaged["sender"]["mode"] = "home"
    with pytest.raises(AssertionError):
        validate([damaged])


def test_interactive_stale_refusal_is_failed_despite_original_delivery():
    row = next(row for row in json.loads(GATE.read_text()) if row["slug"] == "mixstale-fb18dc0f2e14e961")
    assert row["result"] == "fail" and row["sender"]["mode"] == "interactive"
    assert row["events"][0]["distinct_process"] is True and row["events"][0]["distinct_session"] is True
    assert row["events"][-1]["original_receipt_count"] == row["events"][-1]["original_ack_count"] == 1
    assert row["events"][-1]["successor_count"] == row["events"][-1]["peer_count"] == 0
    validate([row])
    row["result"] = "pass"
    with pytest.raises(AssertionError):
        validate([row])


def test_held_mixed_worker_mode_transport_and_busy_order():
    rows = [row for row in json.loads(GATE.read_text())
            if row["case"].startswith(("busy-mixed-worker", "approval-open-mixed-worker")) and row["result"] == "pass"]
    assert len(rows) == 6
    for row in rows:
        for field, value in (("mode", "rpc"), ("mode", "interactive" if row["sender"]["mode"] == "print-json" else "print-json")):
            damaged = copy.deepcopy(row)
            damaged["sender"][field] = value
            with pytest.raises(AssertionError):
                validate([damaged])
        damaged = copy.deepcopy(row)
        damaged["transport"] = "ACP"
        with pytest.raises(AssertionError):
            validate([damaged])
        if row["case"].startswith("busy"):
            for field in ("marker_tool_observed_before_send", "marker_released_after_acceptance",
                          "original_completed_before_delivery"):
                for missing in (False, True):
                    damaged = copy.deepcopy(row)
                    if missing:
                        damaged["events"][-1].pop(field)
                    else:
                        damaged["events"][-1][field] = False
                    with pytest.raises(AssertionError):
                        validate([damaged])


def test_orca_alternate_submission_passes_are_route_bound():
    rows = [row for row in json.loads(GATE.read_text()) if row["case"] == "orca-alternate-submission"]
    assert {row["payload"] for row in rows} == {"file-reference", "initial-argv"}
    for row in rows:
        assert row["result"] == "pass"
        validate([row])
        for field, value in (("transport", "ACP"), ("receiver", {"kind": "codex", "mode": "app-server-unix"})):
            damaged = copy.deepcopy(row)
            if field == "receiver":
                damaged[field].update(value)
            else:
                damaged[field] = value
            with pytest.raises(AssertionError):
                validate([damaged])
        for field in ("distinct_reply", "session_bound_stop"):
            damaged = copy.deepcopy(row)
            damaged["events"][-1][field] = False
            with pytest.raises(AssertionError):
                validate([damaged])
        damaged = copy.deepcopy(row)
        damaged["sender"]["mode"] = "home"
        with pytest.raises(AssertionError):
            validate([damaged])
        if row["payload"] == "initial-argv":
            damaged = copy.deepcopy(row)
            damaged["events"].insert(1, {"type": "accept", "input_accepted": True})
            with pytest.raises(AssertionError):
                validate([damaged])


def test_stop_group_kills_remaining_owned_descendant():
    import os
    import select
    import signal
    import subprocess
    import sys

    from tests.test_messaging_live import stop_group

    proc = subprocess.Popen([sys.executable, "-c", """
import os, signal, time
if os.fork() == 0:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    print("ready", flush=True)
    time.sleep(30)
"""], stdout=subprocess.PIPE, start_new_session=True, text=True)
    try:
        assert select.select([proc.stdout], [], [], 5)[0]
        assert proc.stdout.readline().strip() == "ready"
        assert proc.wait(timeout=5) == 0
        stop_group(proc)
        with pytest.raises(ProcessLookupError):
            os.killpg(proc.pid, 0)
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):  # macOS: EPERM while only dead, unreaped processes are left
            pass
        proc.wait(timeout=5)
        proc.stdout.close()


def test_stop_group_waits_while_only_dead_processes_are_left(monkeypatch):
    """macOS answers EPERM, not ESRCH, for a group whose processes are all dead and not yet reaped (issue 884)."""
    import os
    import signal
    from types import SimpleNamespace

    from tests.test_messaging_live import stop_group

    answers = [PermissionError, PermissionError, PermissionError, ProcessLookupError]
    sent = []

    def killpg(group, sig):
        sent.append(sig)
        raise answers.pop(0)

    monkeypatch.setattr(os, "killpg", killpg)
    stop_group(SimpleNamespace(pid=123, wait=lambda timeout: 0))
    assert sent == [signal.SIGTERM, signal.SIGKILL, 0, 0]


def test_malformed_app_server_line_is_reported_without_provider_text():
    from tests.test_messaging_live import app_server_message

    with pytest.raises(pytest.fail.Exception, match="Malformed app-server message") as error:
        app_server_message("fake-token-canary malformed provider output")
    assert "fake-token-canary" not in str(error.value)
    assert error.value.pytrace is False
