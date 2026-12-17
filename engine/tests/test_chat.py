import json
import os
from pathlib import Path

import pytest

from muster import chat

DIR = Path(__file__).parent / "contract" / "chat"
GATE = json.loads((DIR / "gate.json").read_text())
KINDS = ["claude", "codex", "pi", "omp"]


def rows(kind):
    return [json.loads(x) for x in (DIR / f"{kind}.jsonl").read_text().splitlines() if x.strip()]


def run(kind):
    return [e for r in rows(kind) for e in chat.events(kind, r)]


def gate(key, extra=None):
    return {
        (m, k)
        for m, kinds in GATE["multiplexers"].items()
        for k, v in kinds.items()
        if v[key] == "pass" and (extra is None or v[extra] == "pass")
    }


def test_gate_matches():
    assert chat.LINES == gate("lines", "mid-turn")
    assert chat.INTERRUPT == gate("interrupt")


def test_ok_id():
    assert chat.ok_id("a1-B_2.c")
    for bad in ("", None, "*", "../x", "a/b", 5):
        assert not chat.ok_id(bad)


LAYOUT = {
    "claude": ".claude/projects/p/{id}.jsonl",
    "codex": ".codex/sessions/2026/12/17/rollout-2026-x-{id}.jsonl",
    "pi": ".pi/agent/sessions/p/2026_{id}.jsonl",
    "omp": ".omp/agent/sessions/p/2026_{id}.jsonl",
}


@pytest.mark.parametrize("kind", KINDS)
def test_find(tmp_path, kind):
    a = tmp_path / LAYOUT[kind].format(id="abc")
    a.parent.mkdir(parents=True)
    a.write_text("{}")
    assert chat.find(kind, "abc", tmp_path) == a
    assert chat.find(kind, "abd", tmp_path) is None
    # a second match: the newer wins
    b = tmp_path / LAYOUT[kind].format(id="abc").replace("/p/", "/q/").replace("2026/12/17", "2026/12/18")
    b.parent.mkdir(parents=True, exist_ok=True)
    b.write_text("{}")
    os.utime(a, (1, 1))
    os.utime(b, (2, 2))
    assert chat.find(kind, "abc", tmp_path) == b
    for bad in ("", None, "*", "../x", "a/b"):
        assert chat.find(kind, bad, tmp_path) is None


def test_find_unknown_kind(tmp_path):
    assert chat.find("nope", "abc", tmp_path) is None


@pytest.mark.parametrize("kind", KINDS)
def test_find_outside_root(tmp_path, kind):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "f.jsonl").write_text("{}")
    home = tmp_path / "home"
    p = home / LAYOUT[kind].format(id="abc")
    p.parent.mkdir(parents=True)
    p.symlink_to(outside / "f.jsonl")
    assert chat.find(kind, "abc", home) is None
    p.unlink()
    # a session folder that is a symlink to outside
    real = outside / "d"
    real.mkdir()
    (real / p.name).write_text("{}")
    folder = p.parent
    folder.rmdir()
    folder.symlink_to(real)
    assert chat.find(kind, "abc", home) is None


def kinds_of(evs):
    return [(e["update"]["sessionUpdate"] if e["kind"] == "update" else e["kind"]) for e in evs]


def text_of(e):
    return e["update"]["content"]["text"]


@pytest.mark.parametrize("kind", ["claude", "codex", "omp"])
def test_sample_order(kind):
    evs = run(kind)
    said = [e for e in evs if e["kind"] == "said"]
    assert said[0] == {"kind": "said", "text": "Reply with only the word ALPHA.\nThis is line two of the same message.", "queued": False}
    msgs = [e for e in evs if e["kind"] == "update" and e["update"]["sessionUpdate"] == "agent_message_chunk"]
    assert "ALPHA" in text_of(msgs[0]) and msgs[0]["update"]["content"]["text"].endswith("\n\n")
    call = next(e for e in evs if e["kind"] == "update" and e["update"]["sessionUpdate"] == "tool_call")
    assert "echo sample-tool-call" in call["update"]["title"]
    upd = next(e for e in evs if e["kind"] == "update" and e["update"]["sessionUpdate"] == "tool_call_update")
    assert upd["update"]["toolCallId"] == call["update"]["toolCallId"] and upd["update"]["status"] == "completed"
    assert any("BETA" in text_of(m) for m in msgs)
    assert evs.index(call) < evs.index(upd)
    assert {"kind": "turn", "stop": "cancelled"} in evs
    assert evs.index({"kind": "turn", "stop": "cancelled"}) > evs.index(said[-1])


def test_pi_sample():
    # the pi sample is cut from an older real pi session: no ALPHA/BETA order, so test what it holds
    evs = run("pi")
    ks = kinds_of(evs)
    assert ks[0] == "said" and evs[0]["text"].startswith("Ask me in plain text")
    assert "agent_message_chunk" in ks
    call = next(e for e in evs if e["kind"] == "update" and e["update"]["sessionUpdate"] == "tool_call")
    assert call["update"]["title"] == "bash sleep 20"
    upd = next(e for e in evs if e["kind"] == "update" and e["update"]["sessionUpdate"] == "tool_call_update")
    assert upd["update"]["toolCallId"] == call["update"]["toolCallId"] and upd["update"]["status"] == "completed"


def test_claude_ordinary_tool():
    use = {"type": "assistant", "message": {"content": [
        {"type": "thinking", "thinking": "x"},
        {"type": "text", "text": "ok"},
        {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": "ls\n  -la", "description": "d"}},
    ]}}
    res = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "out", "is_error": True}]}}
    a = chat.events("claude", use)
    assert kinds_of(a) == ["agent_message_chunk", "tool_call"]
    assert a[1]["update"]["title"] == "Bash ls -la" and a[1]["update"]["toolCallId"] == "toolu_1"
    assert chat.events("claude", res)[0]["update"] == {"sessionUpdate": "tool_call_update", "toolCallId": "toolu_1", "status": "failed"}


def test_title_cut_and_name_alone():
    use = lambda inp: chat.events("claude", {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "i", "name": "T", "input": inp}]}})[0]["update"]["title"]  # noqa: E731
    assert len(use({"command": "x" * 500})) == len("T ") + 118
    assert use({"command": ""}) == "T"
    assert use({"other": "y"}) == "T"
    assert use({"path": "/p"}) == "T /p"


def test_title_redacts_before_the_cut():
    use = lambda cmd: chat.events("claude", {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "i", "name": "Bash", "input": {"command": cmd}}]}})[0]["update"]["title"]  # noqa: E731
    url = use("z" * 80 + " curl https://u:SuperSecretPassw0rd123@host")
    assert "SuperSecret" not in url and "Passw0rd" not in url and "redacted" in url
    key = "-----BEGIN PRIVATE KEY-----\n" + "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7" * 3 + "\n-----END PRIVATE KEY-----"
    cut = use("z" * 90 + key)
    assert "MIIEvQ" not in cut and "BEGIN PRIVATE" not in cut


def test_claude_queued_message_is_said_once():
    def row(prompt, mode="prompt"):
        return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": prompt, "commandMode": mode, "origin": {"kind": "human"}}}

    assert chat.events("claude", row("do the other thing")) == [{"kind": "said", "text": "do the other thing", "queued": False}]
    assert chat.events("claude", row('<hc from="x">via hc</hc>')) == [{"kind": "said", "text": "via hc", "queued": False}]
    assert chat.events("claude", row("<task-notification>done</task-notification>", "task-notification")) == []
    assert chat.events("claude", {"type": "attachment", "attachment": {"type": "other", "prompt": "x"}}) == []
    assert chat.events("claude", {"type": "attachment", "attachment": {"type": "queued_command", "prompt": 5}}) == []
    # Claude wrote no plain user row for the same text in the sampled sessions, so the attachment is the only place it shows


def test_machine_text_is_not_said():
    assert chat.events("claude", {"type": "user", "message": {"content": "<task-notification>x</task-notification>"}}) == []
    skill = {"type": "message", "message": {"role": "user", "content": [{"type": "text", "text": "<skill name=\"x\">" + "b" * 100}]}}
    assert chat.events("pi", skill) == []
    codex = {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<skill>body"}]}}
    assert chat.events("codex", codex) == []


def test_claude_skips():
    def user(text, **kw):
        return chat.events("claude", {"type": "user", "message": {"content": text}, **kw})

    assert user("") == [] and user("<system-reminder>x") == [] and user("<command-name>x") == []
    assert user("This session is being continued from") == []
    assert user([{"type": "text", "text": "[Request interrupted by user for tool use]"}]) == [{"kind": "turn", "stop": "cancelled"}]
    assert chat.events("claude", {"type": "user", "isMeta": True, "message": {"content": "hi"}}) == []
    assert chat.events("claude", {"type": "user", "isCompactSummary": True, "message": {"content": "hi"}}) == []
    assert chat.events("claude", {"type": "user", "isSidechain": True, "message": {"content": "hi"}}) == []
    assert user("hi") == [{"kind": "said", "text": "hi", "queued": False}]


def test_codex_skips_and_function_call():
    def msg(role, text):
        return {"type": "response_item", "payload": {"type": "message", "role": role, "content": [{"type": "input_text", "text": text}]}}

    assert chat.events("codex", msg("user", "# AGENTS.md instructions for /w")) == []
    assert chat.events("codex", msg("user", "<environment_context>")) == []
    call = {"type": "response_item", "payload": {"type": "function_call", "call_id": "c1", "name": "shell", "arguments": '{"command": "ls"}'}}
    assert chat.events("codex", call)[0]["update"]["title"] == "shell ls"


@pytest.mark.parametrize("kind", KINDS)
def test_bad_rows(kind):
    assert chat.events(kind, "x") == []
    assert chat.events(kind, {}) == []
    assert chat.events(kind, {"type": "message", "message": {"content": 5, "role": "assistant"}}) == []
    assert chat.events(kind, {"type": "user", "message": 5}) == []


def test_unknown_kind():
    assert chat.events("nope", {}) == []


def test_shapes():
    allowed = [{"kind", "text", "queued"}, {"kind", "update"}, {"kind", "stop"}]
    for kind in KINDS:
        for e in run(kind):
            assert set(e) in allowed
