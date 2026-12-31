import json
import os
import time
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
    if kind == "codex":
        assert call["update"]["title"] == "exec Shell command"
    else:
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
    assert a[1]["update"]["title"] == "Bash d" and a[1]["update"]["toolCallId"] == "toolu_1"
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


# --- children ---

ALL = frozenset({"claude", "codex", "pi", "omp"})
CODEX_DIR = ".codex/sessions/2026/12/18"


def _put(path, text="{}"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _meta(cid, parent="S", nick=None):
    p = {"id": cid, "parent_thread_id": parent}
    if nick:
        p["agent_nickname"] = nick
    return json.dumps({"type": "session_meta", "payload": p}) + "\n"


def test_children_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / ".claude/projects/p/S.jsonl")
    d = tmp_path / ".claude/projects/p/S/subagents"
    b = _put(d / "agent-b2.jsonl")
    a = _put(d / "agent-a1.jsonl")
    _put(d / "agent-a1.meta.json", json.dumps({"description": "Review task 4"}))
    assert chat.children("claude", "S", parent, home=tmp_path) == [
        ("agent-a1", "Review task 4", a), ("agent-b2", "child", b)]


def test_children_codex(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / CODEX_DIR / "rollout-2026-12-18T10-00-00-S.jsonl")
    c1 = _put(tmp_path / CODEX_DIR / "rollout-2026-12-18T10-05-00-C1.jsonl", _meta("C1", nick="Ada"))
    _put(tmp_path / CODEX_DIR / "rollout-2026-12-18T10-06-00-C2.jsonl", _meta("C2", parent="other"))
    _put(tmp_path / CODEX_DIR / "rollout-2026-12-18T09-00-00-C3.jsonl", _meta("C3"))
    judged = {}
    assert chat.children("codex", "S", parent, home=tmp_path, judged=judged) == [("C1", "Ada", c1)]
    c1.write_text('{"type":"x"}\n')  # a judged file is not opened again
    assert chat.children("codex", "S", parent, home=tmp_path, judged=judged) == [("C1", "Ada", c1)]


def test_children_codex_not_written_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / CODEX_DIR / "rollout-2026-12-18T10-00-00-S.jsonl")
    c = _put(tmp_path / CODEX_DIR / "rollout-2026-12-18T10-05-00-C1.jsonl", "")
    judged = {}
    assert chat.children("codex", "S", parent, home=tmp_path, judged=judged) == []
    c.write_text(_meta("C1").rstrip("\n"))  # no newline: not complete
    assert chat.children("codex", "S", parent, home=tmp_path, judged=judged) == []
    c.write_text(_meta("C1"))
    assert chat.children("codex", "S", parent, home=tmp_path, judged=judged) == [("C1", "child", c)]


def test_children_pi(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / ".pi/agent/sessions/p/T_S.jsonl")
    f = _put(tmp_path / ".pi/agent/sessions/p/T_S/R1abcdefgh/run-0/session.jsonl")
    assert chat.children("pi", "S", parent, home=tmp_path) == [("R1abcdefgh-run-0", "child R1abcdef", f)]
    _put(tmp_path / ".pi/agent/sessions/p/subagent-artifacts/R1abcdefgh_worker_meta.json", '{"agent": "worker"}')
    assert chat.children("pi", "S", parent, home=tmp_path) == [("R1abcdefgh-run-0", "worker", f)]


def test_children_omp(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / ".omp/agent/sessions/p/T_S.jsonl")
    f = _put(tmp_path / ".omp/agent/sessions/p/T_S/ReviewT2.jsonl")
    f.write_text('{"type": "title"}\n')  # an omp session file starts with its title
    _put(tmp_path / ".omp/agent/sessions/p/T_S/ReviewT2.md")
    assert chat.children("omp", "S", parent, home=tmp_path) == [("ReviewT2", "ReviewT2", f)]


CHILD_FILES = {
    "claude": (".claude/projects/p/S.jsonl", ".claude/projects/p/S/subagents/agent-a1.jsonl", "{}"),
    "codex": (CODEX_DIR + "/rollout-2026-12-18T10-00-00-S.jsonl", CODEX_DIR + "/rollout-2026-12-18T10-05-00-C1.jsonl",
              _meta("C1")),
    "pi": (".pi/agent/sessions/p/T_S.jsonl", ".pi/agent/sessions/p/T_S/R1/run-0/session.jsonl", "{}"),
    "omp": (".omp/agent/sessions/p/T_S.jsonl", ".omp/agent/sessions/p/T_S/Rev.jsonl", '{"type": "title"}\n'),
}


@pytest.mark.parametrize("kind", KINDS)
def test_children_symlink_out(tmp_path, monkeypatch, kind):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent_rel, child_rel, text = CHILD_FILES[kind]
    parent = _put(tmp_path / parent_rel)
    outside = _put(tmp_path / "o.jsonl", text)
    child = tmp_path / child_rel
    child.parent.mkdir(parents=True, exist_ok=True)
    child.symlink_to(outside)
    assert chat.children(kind, "S", parent, home=tmp_path) == []


def test_children_meta_symlink(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / ".claude/projects/p/S.jsonl")
    d = tmp_path / ".claude/projects/p/S/subagents"
    a = _put(d / "agent-a1.jsonl")
    outside = _put(tmp_path / "o.json", '{"description": "leak"}')
    (d / "agent-a1.meta.json").symlink_to(outside)
    assert chat.children("claude", "S", parent, home=tmp_path) == [("agent-a1", "child", a)]


@pytest.mark.parametrize("kind", KINDS)
def test_children_bad_input(tmp_path, monkeypatch, kind):
    monkeypatch.setattr(chat, "CHILDREN", ALL)
    parent = _put(tmp_path / CHILD_FILES[kind][0])
    assert chat.children("nope", "S", parent, home=tmp_path) == []
    assert chat.children(kind, "../x", parent, home=tmp_path) == []
    assert chat.children(kind, "S", None, home=tmp_path) == []
    monkeypatch.setattr(chat, "CHILDREN", frozenset())
    _put(tmp_path / CHILD_FILES[kind][1], CHILD_FILES[kind][2])
    assert chat.children(kind, "S", parent, home=tmp_path) == []


def test_children_gate_matches():
    assert chat.CHILDREN == {k for k, v in GATE["children"].items() if v == "pass"}


@pytest.mark.parametrize("kind", sorted(chat.CHILDREN))
def test_child_samples(kind):
    lines = [json.loads(x) for x in (DIR / f"{kind}-child.jsonl").read_text().splitlines() if x.strip()]
    out = [e for r in lines for e in chat.events(kind, {**r, "isSidechain": False})]
    for r in lines:
        chat.events(kind, r)
    assert any(e["kind"] == "update" and e["update"]["sessionUpdate"] == "tool_call" for e in out)


def test_children_a_deeply_nested_first_line_is_not_a_child(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", frozenset({"claude", "codex", "pi", "omp"}))
    day = tmp_path / ".codex/sessions/2026/12/18"
    day.mkdir(parents=True)
    parent = day / "rollout-2026-12-18T10-00-00-S.jsonl"
    parent.write_text("{}\n")
    (day / "rollout-2026-12-18T10-05-00-C1.jsonl").write_bytes(b"[" * 200000 + b"\n")
    judged = {}
    assert chat.children("codex", "S", parent, home=tmp_path, judged=judged) == []
    assert judged == {}


def test_children_a_symlink_to_another_session_inside_the_root_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", frozenset({"claude", "codex", "pi", "omp"}))
    folder = tmp_path / ".omp/agent/sessions/p"
    (folder / "T_S").mkdir(parents=True)
    parent = folder / "T_S.jsonl"
    parent.write_text("{}\n")
    other = folder / "T_OTHER.jsonl"  # another session of the same agent
    other.write_text("{}\n")
    (folder / "T_S" / "x.jsonl").symlink_to(other)
    (folder / "T_S" / "real.jsonl").write_text('{"type": "title"}\n')
    assert [c[0] for c in chat.children("omp", "S", parent, home=tmp_path)] == ["real"]
    linked = tmp_path / ".claude/projects/p/S/subagents"
    linked.parent.mkdir(parents=True)
    victim = tmp_path / ".claude/projects/q/V/subagents"
    victim.mkdir(parents=True)
    (victim / "agent-a1.jsonl").write_text("{}\n")
    linked.symlink_to(victim)  # a whole folder that is a link
    main = tmp_path / ".claude/projects/p/S.jsonl"
    main.write_text("{}\n")
    assert chat.children("claude", "S", main, home=tmp_path) == []


def test_children_omp_takes_only_session_files(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", frozenset({"claude", "codex", "pi", "omp"}))
    folder = tmp_path / ".omp/agent/sessions/p"
    (folder / "T_S").mkdir(parents=True)
    parent = folder / "T_S.jsonl"
    parent.write_text("{}\n")
    (folder / "T_S" / "changes.jsonl").write_text('{"type": "change"}\n')
    (folder / "T_S" / "Fix.jsonl").write_text('{"type": "title", "title": "Fix"}\n')
    late = folder / "T_S" / "Late.jsonl"
    late.write_text("")  # not written yet
    judged = {}
    assert [c[0] for c in chat.children("omp", "S", parent, home=tmp_path, judged=judged)] == ["Fix"]
    late.write_text('{"type": "session"}\n')
    assert [c[0] for c in chat.children("omp", "S", parent, home=tmp_path, judged=judged)] == ["Fix", "Late"]


def test_children_pi_names_each_run_from_one_listing(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "CHILDREN", frozenset({"claude", "codex", "pi", "omp"}))
    folder = tmp_path / ".pi/agent/sessions/p"
    parent = folder / "T_S.jsonl"
    for run, agent in (("R1", "worker"), ("R2", "reviewer")):
        (folder / "T_S" / run / "run-0").mkdir(parents=True)
        (folder / "T_S" / run / "run-0" / "session.jsonl").write_text("{}\n")
        (folder / "subagent-artifacts").mkdir(exist_ok=True)
        (folder / "subagent-artifacts" / f"{run}_{agent}_meta.json").write_text(json.dumps({"agent": agent}))
    parent.write_text("{}\n")
    assert [c[:2] for c in chat.children("pi", "S", parent, home=tmp_path)] == [("R1-run-0", "worker"), ("R2-run-0", "reviewer")]


def test_child_samples_hold_only_fields_a_reader_reads():
    for kind in ("claude", "codex", "pi", "omp"):
        text = (DIR / f"{kind}-child.jsonl").read_text()
        for field in ("caller", "textSignature", "annotations", "logprobs", "usage", "timeout"):
            assert f'"{field}"' not in text, (kind, field)


def test_terminal_tool_detail():
    def call(name, args):
        return chat._call("t", name, args)[0]["update"]

    read = call("read", {"path": "a.js"})
    assert (read["action"], read["detail"], read["title"]) == ("read", "a.js", "read a.js")
    assert call("exec_command", '{"cmd":"ls -la"}')["detail"] == "ls -la"
    assert call("REPL", {"code": "private", "description": "Inspect rows"})["detail"] == "Inspect rows"
    for raw in ("private", '{"code": "private"', '"private"'):
        assert call("REPL", raw)["title"] == "REPL"
        assert "detail" not in call("REPL", raw)
    assert call("Bash", {"command": "python\nprivate"})["title"] == "Bash"
    assert "detail" not in call("exec_command", {"cmd": "python\nprivate"})
    assert "detail" not in call("read", {"path": "x" * 4097})
    url = "x" * 102 + " https://u:SuperSecretPassw0rd123@host"
    detail = call("bash", {"command": url})["detail"]
    assert len(detail) <= 120 and "Super" not in detail
    assert call("Poll", {"job_id": 0})["job"] == "0"
    assert "job" not in call("read", {"job_id": 1})
    for bad in (True, -1, 1.5, "ghp_secret", "x y", "x" * 65, 10**64, {}, None):
        assert "job" not in call("Poll", {"job_id": bad})


def test_omp_eval_and_codex_exec_keep_source_out_of_tool_labels():
    block = {"type": "toolCall", "id": "t", "name": "eval", "arguments": {"title": "Inspect rows", "language": "python", "code": "private"}}
    row = {"type": "message", "message": {"role": "assistant", "content": [block]}}
    update = chat.events("omp", row)[0]["update"]
    assert update["detail"] == "Inspect rows" and "private" not in str(update)
    for code, label in (("const x = await tools.exec_command({cmd:'private'})", "Shell command"), ("private()", "JavaScript")):
        payload = {"type": "custom_tool_call", "name": "exec", "call_id": "t", "input": code}
        update = chat.events("codex", {"type": "response_item", "payload": payload})[0]["update"]
        assert update["detail"] == label and "private" not in str(update)


def test_terminal_tool_operations():
    for name, operation in (
        ("Read", "read"), ("Agent", "delegate"), ("SubagentHandback", "reply"), ("ToolSearch", "search"),
        ("Bash", "execute"), ("grep", "search"), ("task", "delegate"), ("wait", "wait"), ("eval", "code"),
        ("repl", "code"), ("exec", "code"), ("subagent_resume", "resume"), ("subagent_steer", "steer"),
        ("subagent_status", "check"), ("ctx_search", "search"), ("WebFetch", "fetch"), ("Poll", "poll"),
    ):
        assert chat._call("t", name, {})[0]["update"]["operation"] == operation
    assert "operation" not in chat.tool_detail("unknown", {})


AT = {n: f"2026-12-30T10:00:{n:02d}.000Z" for n in range(60)}
BASE = 1798624800.0  # AT[0]


def _rows(path, *rows):
    return _put(path, "".join(json.dumps(r) + "\n" for r in rows))


def _claude_row(n, kind, content, stop=None):
    return {"type": kind, "timestamp": AT[n], "message": {"content": content, "stop_reason": stop}}


def _event(n, name):
    return {"type": "event_msg", "timestamp": AT[n], "payload": {"type": name}}


def _pi_row(n, role, **kw):
    return {"type": "message", "timestamp": AT[n], "message": {"role": role, "content": [], **kw}}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def _works(kind, idle=20, since=0):
    return chat.working(kind, "S", since, BASE + idle)


def test_working_sees_the_turn_claude_starts_when_its_background_command_ends(home):
    main = home / ".claude/projects/p/S.jsonl"
    end = _claude_row(10, "assistant", [{"type": "text", "text": "started"}], "end_turn")
    note = _claude_row(30, "user", "<task-notification>done</task-notification>")
    tool = _claude_row(31, "assistant", [{"type": "tool_use", "id": "t", "name": "Bash"}], "tool_use")
    _rows(main, end)
    assert _works("claude") is None
    for more in ([note], [note, tool]):
        _rows(main, end, *more, {"type": "last-prompt"})
        assert _works("claude") == "a turn it started by itself"
    _rows(main, end, note, tool, {**end, "timestamp": AT[35]})
    assert _works("claude") is None
    _rows(main, _claude_row(10, "user", "go"))  # the relay saw this turn end (a Stop): nothing newer than that
    assert _works("claude") is None


def test_working_sees_a_claude_child_agent_until_it_hands_back(home):
    _rows(home / ".claude/projects/p/S.jsonl", _claude_row(10, "assistant", [], "end_turn"))
    child = home / ".claude/projects/p/S/subagents/agent-a1.jsonl"

    def last(name):
        return [{**row, "isSidechain": True} for row in (
            _claude_row(11, "assistant", [{"type": "tool_use", "id": "t", "name": name}], "tool_use"),
            _claude_row(12, "user", [{"type": "tool_result", "tool_use_id": "t"}]))]
    _rows(child, *last("Bash"))
    assert _works("claude") == "a subagent"
    assert _works("claude", since=time.time() + 60) is None  # the file of an earlier process
    _rows(child, *last("SubagentHandback"))
    assert _works("claude") is None
    _rows(child, *last("Bash"), {**_claude_row(13, "assistant", [], "end_turn"), "isSidechain": True})
    assert _works("claude") is None
    quoted = last("Bash")
    quoted[1]["message"]["content"][0]["content"] = "[Request interrupted by user]"  # it read a file with these words
    _rows(child, *quoted)
    assert _works("claude") == "a subagent"
    _rows(child, {**_claude_row(12, "user", [{"type": "text", "text": "[Request interrupted by user]"}]), "isSidechain": True})
    assert _works("claude") is None
    odd = last("Bash")
    odd[1]["message"]["content"][0]["tool_use_id"] = {}
    _rows(child, *odd)
    assert _works("claude") == "a subagent"
    _put(child, "")
    assert _works("claude") == "a subagent"  # nothing written yet
    child.unlink()
    os.mkfifo(child)
    assert _works("claude") == "a subagent"  # and it does not wait for the pipe
    child.unlink()
    _rows(child.parent / "workflows/wf_1/agent-b.jsonl", *last("Bash"))
    assert _works("claude") == "a subagent"


def test_working_sees_a_codex_child_agent_and_its_own_child(home):
    folder = home / CODEX_DIR
    meta = {id: json.loads(_meta(id, parent=parent)) for id, parent in (("C1", "S"), ("C2", "C1"), ("X", "other"))}
    _rows(folder / "rollout-2026-12-18T10-00-00-S.jsonl", _event(1, "task_started"), _event(10, "task_complete"))
    one, two, other = (folder / f"rollout-2026-12-18T10-0{n}-00-{id}.jsonl" for n, id in ((1, "C1"), (2, "C2"), (3, "X")))
    _rows(other, meta["X"], _event(5, "task_started"))
    assert _works("codex") is None
    _rows(one, meta["C1"], _event(5, "task_started"))
    assert _works("codex") == "a subagent"
    _rows(one, meta["C1"], _event(5, "task_started"), _event(6, "task_complete"))
    _rows(two, meta["C2"], _event(5, "task_started"))
    assert _works("codex") == "a subagent"
    _rows(two, meta["C2"], _event(5, "task_started"), _event(6, "turn_aborted"))
    assert _works("codex") is None
    for id, parent in (("S", "S"), ("C1", "C2"), ({}, {})):  # a loop of parents ends, and an odd value is nobody's
        _rows(other, json.loads(_meta(id, parent=parent)), _event(6, "task_complete"))
        assert _works("codex") is None
    _put(other, '{"type": "session_meta"')  # its first line cannot be read: it may be a child
    assert _works("codex") == "a subagent"


def test_working_reads_pi_and_omp_and_an_unreadable_session_is_work(home):
    assert _works("fake") is None  # no agent of ours
    for kind, folder in (("pi", ".pi"), ("omp", ".omp")):
        assert _works(kind) == "its session file does not say whether it works"
        main = home / folder / "agent/sessions/w/1_S.jsonl"
        _rows(main, _pi_row(10, "assistant", stopReason="stop"))
        assert _works(kind) is None
        _rows(main, _pi_row(10, "assistant", stopReason="stop"), _pi_row(30, "user"))
        assert _works(kind) == "a turn it started by itself"
        _rows(main, _pi_row(10, "assistant", stopReason="stop"))
    child = home / ".omp/agent/sessions/w/1_S/Rev.jsonl"
    title = {"type": "title"}
    _rows(child, title, _pi_row(11, "toolResult", toolName="bash"))
    assert _works("omp") == "a subagent"
    _rows(child, title, _pi_row(11, "toolResult", toolName="yield"))
    _rows(child.with_name("changes.jsonl"), {"type": "change"})
    assert _works("omp") is None
    _put(child.with_suffix("") / "Below.jsonl", '{"type": "ti')
    assert _works("omp") == "a subagent"
