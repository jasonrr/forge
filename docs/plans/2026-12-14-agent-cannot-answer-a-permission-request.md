# Plan: an agent cannot answer a permission request

Goal: `muster decisions answer` refuses a `permission` request when an agent calls it (`MUSTER_PANE` or `MUSTER_RELAY` set). Every other kind stays open to a Full access agent. Issue #602.

**Design:** `docs/decisions/2026-12-14-agent-cannot-answer-a-permission-request.md`

Branch: `feat/p2-an-agent-in-a-relay-passes-the-agent`

Whole-feature verify: `bash scripts/test-engine.test.sh && bash scripts/test-engine.sh tests/test_inbox.py tests/test_agent_permission_answer.py tests/test_serve.py tests/test_track_answer.py tests/test_standalone_e2e.py`

Follows: the refusal in `engine/muster/relay.py` `person_only` and its test `test_an_agent_cannot_answer_or_send` in `engine/tests/test_serve.py`; the request shape of `engine/tests/test_standalone_e2e.py` (`decisions.create("question", ...)`) and of `held()` in `engine/tests/test_track_answer.py`. `docs/learnings.md` line 398: inside a muster pane run the suite with `env -u MUSTER_PANE` (`scripts/test-engine.sh` clears it).

## Task 1

**The engine suite runs the same inside a relay session**

- **Exists because:** a build agent in a relay has `MUSTER_RELAY` set. After Task 2, the tests that answer a permission request as a person (`tests/test_inbox.py`, `tests/test_track_answer.py`, others) get exit 1 there, because only `MUSTER_PANE` is cleared today.
- **Model:** haiku
- **Files:** `engine/tests/conftest.py`, `scripts/test-engine.sh`, `scripts/test-engine.test.sh`, `docs/learnings.md`.
- **Interfaces:** none.

Steps, test first:

1. In `scripts/test-engine.test.sh`: change the stand-in's record line to `{ pwd -P; echo "pane=${MUSTER_PANE-unset} relay=${MUSTER_RELAY-unset}"; printf '%s\n' "$@"; } > "$REC"`, the call line to `REC="$t/rec" MUSTER_PANE=1 MUSTER_RELAY=r1 bash "$t/copy/scripts/test-engine.sh" tests/test_cli.py`, and `grep -qx "pane=unset"` to `grep -qx "pane=unset relay=unset"`. The comment above the stand-in says "records the folder, MUSTER_PANE, MUSTER_RELAY and its arguments". Run `bash scripts/test-engine.test.sh`: it fails.
2. In `scripts/test-engine.sh`: the comment becomes `# MUSTER_PANE and MUSTER_RELAY make muster decisions answer refuse an agent, and tests answer as the person.` and the line becomes `exec env -u MUSTER_PANE -u MUSTER_RELAY "$py" -m pytest -q ${1+"$@"}`.
3. In `engine/tests/conftest.py`: after `os.environ.pop("MUSTER_PANE", None)` add `os.environ.pop("MUSTER_RELAY", None)`, and the comment above says `A muster pane sets MUSTER_PANE and a relay sets MUSTER_RELAY; with either, muster decisions answer refuses an agent: the suite hung (pane) or failed (relay) when an agent ran pytest directly. scripts/test-engine.sh removes both too.` (two comment lines, wrapped under 120 characters).
4. In `docs/learnings.md` line 398, after "run the suite with `env -u MUSTER_PANE`", add " (and `-u MUSTER_RELAY` in a relay session)".

**Verify:** `bash scripts/test-engine.test.sh`

## Task 2

**A permission request refuses an agent; one helper says "an agent is calling"**

- **Exists because:** an agent in a relay has no `MUSTER_PANE`, so today it can run `muster decisions answer <id> --allow` on its own permission request.
- **Model:** sonnet
- **Files:** `engine/muster/core.py`, `engine/muster/inbox.py`, `engine/muster/relay.py`, new `engine/tests/test_agent_permission_answer.py`.
- **Interfaces:** new `core.agent_calling() -> bool`. `inbox.answer(args)` and `relay.person_only(args)` call it. No CLI flag changes.

Steps, test first:

1. Write `engine/tests/test_agent_permission_answer.py`:

```python
"""An agent (MUSTER_PANE or MUSTER_RELAY set) cannot answer a permission request; a person can, and an agent can still
answer any other kind."""
import time

import pytest

from muster import cli, config, decisions

QUESTION = [{"text": "Which?", "header": "Pick", "multi": False,
             "options": [{"label": "A", "description": ""}, {"label": "B", "description": ""}]}]


@pytest.fixture(autouse=True)
def home(standalone_home, monkeypatch):
    config.load_file()
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    monkeypatch.delenv("MUSTER_RELAY", raising=False)


def permission():
    return decisions.create("permission", "run-1", session="s1", run={"kind": "full-access"}, alive=time.time(),
                            tool={"name": "Bash"})


def question():
    return decisions.create("question", "run-1", session="s1", run={"kind": "full-access"}, alive=time.time(),
                            tool={"name": "AskUserQuestion"}, questions=QUESTION, choices=[["A", "B"]])


@pytest.mark.parametrize("flag", ["--allow", "--deny"])
def test_a_relay_agent_cannot_answer_a_permission_request(flag, monkeypatch, capsys):
    monkeypatch.setenv("MUSTER_RELAY", "abc")
    req = permission()
    assert cli.standalone(["decisions", "answer", req["id"], flag]) == 1
    assert "an agent cannot answer a permission request" in capsys.readouterr().err
    assert decisions.load(req["id"])["status"] == "open"


def test_a_relay_agent_can_answer_a_question(monkeypatch):
    monkeypatch.setenv("MUSTER_RELAY", "abc")
    req = question()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "A"]) == 0
    assert decisions.load(req["id"])["status"] == "answered"


def test_a_person_can_answer_a_permission_request():
    req = permission()
    assert cli.standalone(["decisions", "answer", req["id"], "--allow"]) == 0
    assert decisions.load(req["id"])["answer"] == {"decision": "allow"}


def test_a_pane_still_cannot_answer_anything(monkeypatch, capsys):
    monkeypatch.setenv("MUSTER_PANE", "1")
    req = question()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "A"]) == 2
    assert "an agent pane cannot answer its own request" in capsys.readouterr().err
```

   Run it: the first test fails (exit 0 instead of 1).

2. In `engine/muster/core.py`, after `hook_cmd()`, add:

```python
def agent_calling():
    """Whether an agent runs this command: a Sandboxed pane (MUSTER_PANE) or a relay's agent (MUSTER_RELAY)."""
    return bool(os.environ.get("MUSTER_PANE") or os.environ.get("MUSTER_RELAY"))
```

3. In `engine/muster/inbox.py` `answer(args)`: keep the `MUSTER_PANE` check first, unchanged. After `rid, kind = args.id, req["kind"]`, add:

```python
    if kind == "permission" and core.agent_calling():
        return fail("an agent cannot answer a permission request; the person answers it in Home or in the agent's terminal", 1)
```

4. In `engine/muster/relay.py` `person_only(args)`, replace `if os.environ.get("MUSTER_RELAY") or os.environ.get("MUSTER_PANE"):` with `if core.agent_calling():`.

5. Run the new file and `tests/test_serve.py` (its `test_an_agent_cannot_answer_or_send` holds `person_only`), then `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_agent_permission_answer.py tests/test_serve.py`

## Not in this plan

- `muster activated` and `muster archive` stay as they are (design, Cut and why).
- A terminal Full access agent is not detected (design, Open questions).
