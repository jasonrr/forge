# A background agent shows its steps in the Chat tab

**Goal:** `muster chat watch` also follows the files of the chat session's child agents and sends each child tool call as a chat event, for Claude, Codex, pi and omp; web Home's Chat tab shows that a working group moves.

**Design:** `docs/decisions/2026-12-18-background-agent-progress.md`

**Branch:** `feat/p2-a-skill-that-starts-a-background-agen`

**Verify the whole feature:** `bash scripts/test-engine.sh && node --test home/*.test.js && bash hooks/glossary.test.sh && (cd engine && uv run ruff check muster tests)`

Followed: `engine/muster/chat.py` (`find`, `_Tail`, `watch`), `engine/tests/test_chat.py`, `engine/tests/test_chat_watch.py`, `engine/tests/test_chat_gate.py`, `docs/decisions/2026-12-17-terminal-chat.md`, and these lines of `docs/learnings.md`: redact the whole text first and cut after; never follow a symlink when reading text an agent wrote; drop `usage` and other fields nobody reads when a session line becomes a sample; run a long suite once into a log file and never through `tail`.

Rules for every task: engine code obeys `engine/AGENTS.md`. Run engine tests only with `bash scripts/test-engine.sh <file>` from the worktree root, never bare pytest. Use the words of `GLOSSARY.md`; a child agent is called "child" in code and text here. No new package. No AI attribution in a commit message.

**Stop for the human:** Task 4 makes a picture. The pull request is not merged until the human has seen that picture and said yes. Say so in the final report.

## Task 1
**The live gate: a child's file for each agent kind, as samples and proofs**

**Exists because:** the reader in Tasks 2 and 3 is built on where each agent writes a working child's steps; for Codex and omp that is known only from old sessions, and a wrong path means a silent chat.

**Model:** sonnet

**Files:** `engine/tests/contract/chat/gate.json`, new `engine/tests/contract/chat/claude-child.jsonl`, `codex-child.jsonl`, `pi-child.jsonl`, `omp-child.jsonl`, `engine/tests/test_chat_gate.py`.

**Gives to Tasks 2 and 3:** the key `children` in `gate.json`: `{"claude": "pass"|"fail"|"not-run", "codex": …, "pi": …, "omp": …}`, and the four sample files.

**What is already known (2026-12-18, this machine):**

- Claude 2.1.352: the parent file is `~/.claude/projects/<project>/<session id>.jsonl`. Each child is `~/.claude/projects/<project>/<session id>/subagents/agent-<id>.jsonl`, rows in the parent's shape with `"isSidechain": true`. Beside it `agent-<id>.meta.json` has `description`.
- Codex 0.178: a child has its own file `~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<child id>.jsonl`. Its first line is `{"type":"session_meta","payload":{"id":"<child id>","parent_thread_id":"<parent session id>", "agent_nickname":…, "agent_role":…}}`.
- pi 1.10 with pi-subagents 0.90 (proven live): the parent file is `~/.pi/agent/sessions/<project>/<time>_<session id>.jsonl`. Each child is `<that path less .jsonl>/<run id>/run-<n>/session.jsonl`, in the parent's row shape, present while the child works. `~/.pi/agent/sessions/<project>/subagent-artifacts/<run id>_<agent>_meta.json` has `agent`, written only at the end.
- omp 19.7.1: the parent file is `~/.omp/agent/sessions/<project>/<time>_<session id>.jsonl`. Each child is `<that path less .jsonl>/<task name>.jsonl`, in the parent's row shape.

**Steps, test first:**

1. In `engine/tests/test_chat_gate.py` add:

```python
def test_children_gate():
    gate = json.loads((DIR / "gate.json").read_text())
    assert set(gate["children"]) == KINDS
    assert set(gate["children"].values()) <= {"pass", "fail", "not-run"}
    banned = ["AGENTS.md instructions", "/Users/", "/home/", getpass.getuser()]
    for kind in sorted(KINDS):
        if gate["children"][kind] != "pass":
            continue
        lines = (DIR / f"{kind}-child.jsonl").read_text().splitlines()
        assert len(lines) >= 3, kind
        for line in lines:
            assert isinstance(json.loads(line), dict), kind
            for text in banned:
                assert text not in line, (kind, text)
```

   Run `bash scripts/test-engine.sh tests/test_chat_gate.py`: it fails (no `children` key).

2. For each kind, prove live that the child's file is at the path above **while the child still works**. In a scratch folder (`mktemp -d`, then `git init -q .` in it), start the agent with no terminal, in the background of your shell (`… > out.txt 2>&1 &`), with this prompt, where `<tool>` is the kind's own child tool: "Start one child agent with <tool>, in the background. Its whole job: run the shell command `sleep 45`, then run `echo done`, then answer done. After you start it, run the shell command `sleep 70` yourself, then tell me what the child answered." The parent's own `sleep 70` keeps the parent alive while the child works. Commands: Claude `claude -p "<prompt>" --model haiku` (`<tool>` = "the Agent tool with run_in_background true"); Codex `codex exec --dangerously-bypass-approvals-and-sandbox "<prompt>"` (`<tool>` = "spawn_agent"); pi `pi --model openai/gpt-6-luna -p "<prompt>"` (`<tool>` = "the subagent tool, async"); omp `omp --model openai-codex/gpt-6-luna -p "<prompt>"` (`<tool>` = "the task tool"). Check each flag with the tool's `--help` first; if a flag differs, use what `--help` says; if a model id is refused, start with no `--model` and say so in `notes`. The parent's session file is the newest file under that kind's sessions folder (`~/.claude/projects`, `~/.codex/sessions`, `~/.pi/agent/sessions`, `~/.omp/agent/sessions`) made after you started the agent; its session id is in the file name as "What is already known" shows. Every 5 seconds for 90 seconds, list the child path for that parent. The proof is exactly one of: `pass` when the child's file exists and holds a tool call row (the `sleep 45` call) at a moment when the child has not yet ended; `fail` when the parent's file shows that a child was started and no child file was at any place under the kind's sessions folder while it worked (search the whole folder for files newer than the start before you say `fail`; a file at another path is a `pass` with a `CHILD PATH:` note, step 4); `not-run` when the agent could not be started here or started no child after two tries (say why in `notes`).
3. For each kind that passed, write `engine/tests/contract/chat/<kind>-child.jsonl` from the child's real file: the rows of one tool call and its result, plus the first row, 3 to 12 lines. Make it with a throwaway script outside the repository (in the scratch folder) that keeps, of each row, only the keys the row functions in `engine/muster/chat.py` read: Claude (`_claude`): `type`, `isSidechain`, `isMeta`, `message` with only `role` and `content`; Codex (`_codex`): `type`, and `payload` with only `type`, `role`, `content`, `call_id`, `name`, `arguments`, `input`, `status`; pi and omp (`_pi`): `type`, and `message` with only `role`, `content`, `toolCallId`, `isError`, `stopReason`. Keep `isSidechain` as the file has it (true in a Claude child's file). For Codex keep the `session_meta` first line as `{"type": "session_meta", "payload": {…}}` with only `id`, `parent_thread_id`, `agent_nickname`, `agent_role` in the payload. In every text, replace each home path and the user name (the test bans `/Users/`, `/home/` and the user name) with `/home-dir` and `user`; cut any text over 300 characters to its first 300. Keep ids as they are.
4. In `gate.json` add the top-level key `children` with the four results, and append to `notes` one sentence for each kind: the version, the path where the child's file was, and for a `fail` or `not-run` what was seen. If a path differs from "What is already known", write the real path in `notes`, starting the sentence with `CHILD PATH:`, so Task 2 uses it.
5. Remove the scratch folders. Run the test: it passes.

**Verify:** `bash scripts/test-engine.sh tests/test_chat_gate.py`

## Task 2
**The finder: `chat.children` gives a session's child files**

**Exists because:** each agent kind keeps a child's steps in a different place; without one function that knows the four places, the watch has nothing to follow.

**Model:** sonnet

**Files:** `engine/muster/chat.py`, `engine/tests/test_chat.py`.

**Takes from Task 1:** `gate.json` key `children`; a `CHILD PATH:` sentence in its `notes` wins over the paths below.

**Gives to Task 3:** `chat.CHILDREN` (frozenset of kinds), and `chat.children(kind, session_id, path, home=None, judged=None) -> list[tuple[str, str, pathlib.Path]]`: for each child file of the session whose main file is `path`, `(child id, name, file path)`, sorted by file path. `judged` is a dict the caller keeps between calls (Codex only).

**Steps, test first:**

1. Read `engine/tests/test_chat.py` first. Add tests there that build a scratch home by hand under `tmp_path` (make the paths below with `mkdir(parents=True)` and `write_text`; do not reuse `LAYOUT`, whose Codex file name differs), call `chat.children(kind, "S", parent_path, home=tmp_path)`, and start each with `monkeypatch.setattr(chat, "CHILDREN", frozenset({"claude", "codex", "pi", "omp"}))` so the finder is tested whatever Task 1 proved. Assert, for each kind:
   - claude: parent `.claude/projects/p/S.jsonl`; files `.claude/projects/p/S/subagents/agent-a1.jsonl` and `agent-a1.meta.json` holding `{"description": "Review task 4"}` → `[("agent-a1", "Review task 4", <path>)]`. With no meta file the name is `"child"`.
   - codex: parent `.codex/sessions/2026/12/18/rollout-2026-12-18T10-00-00-S.jsonl`; a later file `rollout-2026-12-18T10-05-00-C1.jsonl` whose first line is `{"type":"session_meta","payload":{"id":"C1","parent_thread_id":"S","agent_nickname":"Ada"}}` → `[("C1", "Ada", <path>)]`. A file with another `parent_thread_id` is left out. A file whose name sorts before the parent's is never opened (make its first line a child of `S` and assert it is left out). A second call with the same `judged` dict does not open a judged file again (replace the file's content with a non-child line between the calls and assert the same answer).
   - pi: parent `.pi/agent/sessions/p/T_S.jsonl`; file `.pi/agent/sessions/p/T_S/R1/run-0/session.jsonl` → id `"R1-run-0"`, name `"child R1"` (the word `child` and the first 8 characters of the run id); with `.pi/agent/sessions/p/subagent-artifacts/R1_worker_meta.json` holding `{"agent": "worker"}` the name is `"worker"`.
   - omp: parent `.omp/agent/sessions/p/T_S.jsonl`; file `.omp/agent/sessions/p/T_S/ReviewT2.jsonl` → `[("ReviewT2", "ReviewT2", <path>)]`; a `ReviewT2.md` beside it is left out.
   - codex, a file not written yet: an empty later rollout file gives `[]`; after its `session_meta` line (a child of `S`, ending in a newline) is written, the next call with the same `judged` dict gives the child. A first line with no newline at its end is also "not written yet".
   - two child files of one parent come back sorted by file path (claude: `agent-a1.jsonl` before `agent-b2.jsonl`).
   - every kind: a child path that is a symlink to a file outside the kind's root is left out (`outside = tmp_path / "o.jsonl"`, write a valid child there, then `child_path.symlink_to(outside)`; for codex the outside file's first line names `S` as its parent). A meta file that is such a symlink is not read: claude with `agent-a1.meta.json` as a symlink to an outside file holding `{"description": "leak"}` gives the name `"child"`.
   - every kind: an unknown kind, a bad session id, and `path=None` give `[]`; a kind not in `chat.CHILDREN` gives `[]` (in that one test use `monkeypatch.setattr(chat, "CHILDREN", frozenset())`).
   - `test_children_gate_matches` (no monkeypatch): `chat.CHILDREN == {k for k, v in GATE["children"].items() if v == "pass"}`.
   - for each kind in the real `chat.CHILDREN` (no monkeypatch): every line of `contract/chat/<kind>-child.jsonl` goes through `chat.events(kind, row)` without an error, and at least one `tool_call` event comes out when the row is first passed as `{**row, "isSidechain": False}`.

   Run `bash scripts/test-engine.sh tests/test_chat.py`: the new tests fail.

2. In `engine/muster/chat.py`, below `find`, add (set `CHILDREN` to exactly the kinds that are `pass` in `gate.json`):

```python
# engine/tests/contract/chat/gate.json key "children" holds the proofs; tests/test_chat.py holds this equal to it
CHILDREN = frozenset({"claude", "codex", "pi", "omp"})


def _json(path, real, whole=False, limit=1 << 20):
    """A JSON file (whole) or its first line, as a dict; {} when it is JSON of another shape. None when it is not a
    plain file inside real, cannot be read, or is not complete yet (a first line with no newline at its end)."""
    # ponytail: a first line over 1 MiB reads as not complete for ever; raise limit if an agent writes one
    try:
        if not (path.is_file() and path.resolve().is_relative_to(real)):  # never a symlink out, never a pipe
            return None
        with open(path, "rb") as f:
            data = f.read(limit) if whole else f.readline(limit)
        if not whole and not data.endswith(b"\n"):
            return None
        row = json.loads(data)
    except (OSError, ValueError):
        return None
    return row if isinstance(row, dict) else {}


def _text(value):
    return value if isinstance(value, str) and value.strip() else None


def children(kind, session_id, path, home=None, judged=None):
    """The child agents of the session whose main file is path: (child id, name, file), by file. Only files inside
    the agent's sessions folder. judged: Codex files already read, kept by the caller, {file: (id, name) or None}."""
    if kind not in CHILDREN or kind not in _ROOTS or not ok_id(session_id) or path is None:
        return []
    path = pathlib.Path(path)
    root = (pathlib.Path(home) if home else pathlib.Path.home()) / _ROOTS[kind][0]
    real = root.resolve()
    base = path.with_suffix("")
    found = []
    try:
        if kind == "claude":
            for p in (base / "subagents").glob("agent-*.jsonl"):
                meta = _json(p.with_suffix(".meta.json"), real, whole=True) or {}
                found.append((p.stem, _text(meta.get("description")), p))
        elif kind == "omp":
            for p in base.glob("*.jsonl"):
                found.append((p.stem, p.stem, p))
        elif kind == "pi":
            for p in base.glob("*/run-*/session.jsonl"):
                run = p.parent.parent.name
                metas = sorted((path.parent / "subagent-artifacts").glob(f"{glob.escape(run)}_*_meta.json"))
                meta = (_json(metas[0], real, whole=True) if metas else None) or {}
                found.append((f"{run}-{p.parent.name}", _text(meta.get("agent")) or f"child {run[:8]}", p))
        elif kind == "codex":
            judged = {} if judged is None else judged
            mine = path.relative_to(root)
            day = mine.parent.as_posix()
            for folder in root.glob("*/*/*"):  # YYYY/MM/DD: a child starts on its parent's day or later
                if folder.relative_to(root).as_posix() < day:
                    continue
                for p in folder.glob("rollout-*.jsonl"):
                    if p == path or p.relative_to(root).as_posix() < mine.as_posix():
                        continue
                    if p not in judged:
                        row = _json(p, real)
                        if row is None:  # not written yet: look again in the next round
                            continue
                        meta = row.get("payload") if isinstance(row.get("payload"), dict) else {}
                        is_child = meta.get("parent_thread_id") == session_id and ok_id(meta.get("id"))
                        judged[p] = ((meta["id"], _text(meta.get("agent_nickname")) or _text(meta.get("agent_role")))
                                     if is_child else None)
                    if judged[p]:
                        found.append((*judged[p], p))
    except (OSError, ValueError):  # ValueError: path is not under root
        return []
    out = []
    for cid, name, p in found:
        try:
            if p.is_file() and p.resolve().is_relative_to(real):
                out.append((cid, name or "child", p))
        except OSError:
            continue
    return sorted(out, key=lambda c: str(c[2]))
```

   Add `import glob` to the imports (standard library). A meta file is read whole (`whole=True`); the Codex first line is a one-line read.

3. Run the test file: all pass. Run `cd engine && uv run ruff check muster tests`: clean.

**Verify:** `bash scripts/test-engine.sh tests/test_chat.py`

## Task 3
**`muster chat watch` sends the children's tool calls**

**Exists because:** this is the change the person sees: today the chat shows one pending tool call for a child that works for many minutes, and nothing else.

**Model:** sonnet

**Files:** `engine/muster/chat.py`, `engine/tests/test_chat_watch.py`, `docs/muster/reference.md`.

**Takes from Task 2:** `chat.CHILDREN`, `chat.children(kind, session_id, path, home=None, judged=None)`.

**Behaviour (each line is a test in `engine/tests/test_chat_watch.py`, written first, with the `run` fixture and `go` helper that are there, called as `card, path = run` then `got = go(card, path, rounds=1, steps=[write_child])` where `write_child` is a function that writes the files; every new test but number 7 starts with `monkeypatch.setattr(chat, "CHILDREN", frozenset({"claude", "codex", "pi", "omp"}))`, so it holds whatever Task 1 proved; write the parent file (one `user("hi")` line) before `go`; a child file for the fixture's claude session is `path.with_suffix("") / "subagents" / "agent-a1.jsonl"`, and a child row is `json.dumps({"type": "assistant", "isSidechain": True, "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}}) + "\n"`; its result row is `{"type": "user", "isSidechain": True, "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1"}]}}`):**

1. A child file that appears in a later round (a `steps` callable writes it and a meta file with `{"description": "Review task 4"}`) gives one event `{"kind": "update", "update": {"sessionUpdate": "tool_call", "toolCallId": "agent-a1:t1", "title": "Review task 4 › Bash ls", "kind": "other", "status": "pending"}}` (plus `n` and `at`), after the parent's events of that round.
2. Its result row gives `tool_call_update` with `toolCallId` `agent-a1:t1` and `status` `completed`.
3. A child's text row (`{"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "hello"}]}}`) and a child's user prompt row give no event. No child event has a `q`.
4. At the start, a child file changed in the last 120 seconds holding 25 tool calls (ids `t1`…`t25`), each followed by its result: only the events of `t6`…`t25` are sent (20 `tool_call` and their 20 `tool_call_update`), and no "Earlier messages" notice comes from a child.
5. At the start, a child file whose mtime is 600 seconds old (`os.utime`) sends nothing; a row appended to it in a later round is sent.
6. A name with a secret is redacted, and a long name is cut: with `{"description": "x" * 80}` the title starts with 40 `x` then ` › `. For the secret use the sample of `test_title_redacts_before_the_cut` in `engine/tests/test_chat.py` (`https://u:SuperSecretPassw0rd123@host`) as the description: `SuperSecretPassw0rd123` is in no event.
7. With `monkeypatch.setattr(chat, "CHILDREN", frozenset())`: no child event, and exactly one `{"kind": "notice", "text": "This agent's child agents work out of view."}` right after the first batch (before the first `state` event).
8. A result with no call sent: at the start, a child file 600 seconds old holds the call `t1` with no result; in a later round its result row is appended: no event is sent for it (Home would draw a row with no title).
9. A child tool call whose row has no id gives no event.
10. Every test that was in the file before still passes unchanged.

**Implementation, in `engine/muster/chat.py`:**

```python
CHILD_STEPS = 20  # tool calls of a working child the first read keeps
CHILD_FRESH = 120  # seconds: a child file changed this recently at the start is of a child that works
OUT_OF_VIEW = "This agent's child agents work out of view."
```

`_Tail.__init__` takes `child=False` and keeps it; in `read`, right after `row = json.loads(line)`, add:

```python
            if self.child and isinstance(row, dict):
                row = {**row, "isSidechain": False}  # Claude marks every line of a child's file
```

Below `_Tail` add:

```python
class _Children:
    """What a watch has read of the child agents' files of one session."""

    def __init__(self, kind, session_id, home=None):
        self.kind, self.sid, self.home = kind, session_id, home
        self.tails, self.judged, self.sent, self.first = {}, {}, set(), True

    def read(self, path, now=None):
        """The tool calls of the children's new lines, each with the child's id in its id and its name in its title."""
        now = time.time() if now is None else now
        out = []
        for cid, name, p in children(self.kind, self.sid, path, self.home, self.judged):
            tail = self.tails.get(p)
            new = tail is None
            if new:
                try:
                    stat = p.stat()
                except OSError:
                    continue  # no tail kept: the next round meets it as new again
                tail = self.tails[p] = _Tail(self.kind, child=True)
                if self.first and now - stat.st_mtime > CHILD_FRESH:
                    tail.offset, tail.first = stat.st_size, False  # a child of the past: only what it writes from now
            # redacted before the cut, as _call does
            label = redact.secrets(" ".join(str(name).split()))[:40]
            steps = [s for s in (_step(e, cid, label) for e in tail.read(p)) if s]
            if new and self.first:
                calls = [s["update"]["toolCallId"] for s in steps if s["update"]["sessionUpdate"] == "tool_call"]
                keep = set(calls[-CHILD_STEPS:])
                steps = [s for s in steps if s["update"]["toolCallId"] in keep]
            for s in steps:
                if s["update"]["sessionUpdate"] == "tool_call":
                    self.sent.add(s["update"]["toolCallId"])
                    out.append(s)
                elif s["update"]["toolCallId"] in self.sent:  # a result whose call was never sent draws an empty row
                    out.append(s)
        if path is not None:
            self.first = False
        return out


def _step(event, cid, label):
    """A child's chat event as the parent's chat shows it: a tool call or its result, or None."""
    update = event.get("update") if event.get("kind") == "update" else None
    if not isinstance(update, dict) or update.get("sessionUpdate") not in ("tool_call", "tool_call_update"):
        return None
    if not isinstance(update.get("toolCallId"), str) or not update["toolCallId"]:
        return None
    update = {**update, "toolCallId": f"{cid}:{update['toolCallId']}"}
    if "title" in update:
        update["title"] = f"{label} › {update['title']}"
    return {"kind": "update", "update": update}
```

(Define `_step` above `_Children` in the file. `self.first` is true until the first read that had a main file, also when that file was found only in a later round.)

In `watch`: after `sid, tail = …` add `kids = _Children(tail.kind, sid, home)`. In `batch`, replace `events = tail.read(path) if path else []` with `events = tail.read(path) + kids.read(path) if path else []`. After the `path = find(…)` block (`if path is None: … elif not batch(path): return 0`) and before `last = _state(card, sid)`, add:

```python
    if tail.kind in _ROOTS and tail.kind not in CHILDREN:
        out({"kind": "notice", "text": OUT_OF_VIEW})
```

In `docs/muster/reference.md`, in the row of `muster chat watch`, after "then follows it." add: "It also follows the files of that session's child agents and prints each child tool call with the child's name in its title; a child's text is not printed. For an agent kind with no proof in `engine/tests/contract/chat/gate.json` (`children`), it prints the notice \"This agent's child agents work out of view.\" once."

Run the test file, then `cd engine && uv run ruff check muster tests`, then `bash hooks/glossary.test.sh engine/muster/chat.py` and `bash hooks/glossary.test.sh docs/muster/reference.md` (one path for each call).

**Verify:** `bash scripts/test-engine.sh tests/test_chat_watch.py`

## Task 4
**Home: a working group's top line shows the count and the newest call, with a picture**

**Exists because:** between two child steps every child call is done and only the parent's "Agent" call is pending, so today's top line would say `Running Agent Review task 4` and nothing would move for the person.

**Model:** sonnet

**Files:** `home/chat-page.js`, `home/chat-page.test.js`, new folder `docs/decisions/2026-12-18-background-agent-progress-mockup/` (`make.mjs`, `working.html`, `working.png`). Read `home/AGENTS.md` first.

**Steps, test first:**

1. In `home/chat-page.test.js`, beside the test "tool calls in a row are one folded group; a message ends it; an update goes back to its own group", add a test with the `tool(id, title, status, sessionUpdate)` helper of that test file: send `tool("p", "Agent Review task 4")` (pending), then `tool("c:1", "Review task 4 › Bash ls")`, then `tool("c:1", "Review task 4 › Bash ls", "completed", "tool_call_update")`. Assert the last piece's html has `class="tools live"` and `<summary><span class="t1">Running Agent Review task 4 · 2 tool calls · Review task 4 › Bash ls</span>`. Then send `tool("c:2", "Review task 4 › Read chat.py")` (pending) and assert the summary is `Running Review task 4 › Read chat.py` (the newest call is the one that runs: no count). Run `node --test home/chat-page.test.js`: the first assert fails.
2. In `home/chat-page.js`, in `groupHtml`, replace the `head` line with:

```js
  const last = ts.at(-1), count = `${ts.length} tool call${ts.length === 1 ? "" : "s"} · ${line1(last.title)}`;
  const head = !run ? count : run === last ? `Running ${line1(run.title)}` : `Running ${line1(run.title)} · ${count}`;
```

   Change nothing else there. The existing tests of this file must pass unchanged; if one asserts the old top line for a working group whose newest call is done, the new text is the right one: update that assert and say so in the report.
3. Make the picture as `docs/decisions/2026-12-17-terminal-chat-mockup/make.mjs` does, in a new `docs/decisions/2026-12-18-background-agent-progress-mockup/make.mjs`: import `trackPage`, `askUnder` from `home/page.js` and `chatState`, `pieces` from `home/chat-page.js` by a path relative to the file (`new URL("../../../home/page.js", import.meta.url)`), write to its own folder (`new URL(".", import.meta.url)`), and draw one page `working.html` with these events: a user message "Write the plan for the retry change."; an agent message "I start a reviewer for the plan."; `tool("p", "Agent Review task 4", "pending")`; then nine child calls, completed, with titles `Review task 4 › Read docs/plans/2026-12-18-retry.md`, `Review task 4 › Grep retry engine/muster`, `Review task 4 › Read engine/muster/retry.py`, `Review task 4 › Bash bash scripts/test-engine.sh tests/test_retry.py`, `Review task 4 › Read engine/tests/test_retry.py`, `Review task 4 › Grep backoff engine/muster`, `Review task 4 › Read docs/learnings.md`, `Review task 4 › Bash git diff --stat origin/main`, `Review task 4 › Read engine/AGENTS.md`, with ids `c:1` to `c:9`. `make.mjs` has its own `tool(id, title, status, kind)` helper, copied from the old `make.mjs` (not the test file's). Reuse the old file's `page` function body for the working state (copy it; do not import from the old folder). Open the group in the written html (add ` open` to its `<details class="tools live"`), so the rows show.
4. Make `working.png` from `working.html` the way the old folder's pictures were made: neither `home/AGENTS.md` nor the old design names a command, so use `npx --yes playwright screenshot --viewport-size=1280,900 "file://$PWD/docs/decisions/2026-12-18-background-agent-progress-mockup/working.html" docs/decisions/2026-12-18-background-agent-progress-mockup/working.png`; if no screenshot tool works here, keep the html, say so in the report, and do not fail the task.
5. Run `node --test home/*.test.js` and `bash hooks/glossary.test.sh home`, then `bash hooks/glossary.test.sh docs/decisions/2026-12-18-background-agent-progress-mockup` (one path for each call).

**Verify:** `node --test home/chat-page.test.js`

## Not in this plan

- "How long the last one of its kind took" and "split a large brief" (issue #775): cut in the design.
- A child's text in the chat, a view in a multiplexer pane, a copy of child steps in the data dir: cut in the design.
