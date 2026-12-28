# A write-only journal of a run's state changes (PR 0 of the end-of-run design)

**Goal:** each Full access run gets `journal.jsonl` in its run folder: one JSON line each time a session's `gone` mark is set or cleared, a session's `ended` mark changes, the run retires, its PR reading changes, or the sweep's row state changes. Nothing reads the file to show state. A failed write changes nothing else.

**Design:** `docs/decisions/2026-12-28-end-of-run-lifecycle.md`

**Branch:** `feat/end-of-run-lifecycle`

**Scope:** this plan is PR 0 of the design only. PRs 1 to 4 each get their own plan after this one merges.

**Verify the whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

## What the research settled

All verified here, in this checkout, on 2026-12-28.

- **A file of its own, not `prompt-seen.jsonl`.** That file has exact-line tests (`log_lines()` in `engine/tests/test_track_sweep.py`, `logged()` in `engine/tests/test_track_sessions.py`), its readers keep only the last 256 KiB, and a `gone` flip already writes `{"ended": true}` there, the same line as a real session end. That last fact is why it cannot answer the question today.
- **No detached process for the write.** `hooks/track.sh` already runs `muster hook` in the background (`report >/dev/null 2>&1 </dev/null &`), except a held `PermissionRequest`. Importing the engine costs about 0.09 s for each hook; one appended line is small beside that. The design's fallback is not needed.
- **A status read does write `pr.json`** (`status.snapshot` → `track.fill` → `track.read_pr`). So the journal never writes inside `read_pr` or `answer`. The sweep compares what is in `pr.json` with the last PR line in the journal.
- **"The last state logged" is kept nowhere,** and each sweep is a new process. The sweep reads the tail of the journal for it.
- **`end` has callers that are neither the sweep nor a hook** (Archive from Home through `inbox.py`, `adhoc.py`, `track.carry`). Every Full access retire goes through `end`, so the retire line is written there. This keeps the design's rule that a status read never writes.
- **A merge can be first seen in the same sweep that retires the run,** or be saved by a status read just before Archive. So `end` logs the PR reading before the retire line; otherwise the case of #1010 would stay unrecorded.
- **Reasons the sweep can give when it sets `gone`:** the pane's owner is not this session (`owner`), the pane has no agent (`no-agent`), and for a failed process check one of `pid-dead`, `pid-reused` or `ps-failed`. `alive` gives one answer for those three, so Task 2 looks once more, only when a mark is about to be set. One limit stays until PR 1 of the design: a `ps` that fails inside the multiplexer's owner lookup is logged as `owner`.
- **Known limits, accepted:** a write cut short by a full disk leaves a torn line, and the next line is joined to it and lost. `last` reads the final 64 KiB, so after that many bytes of other lines an unchanged state or PR reading is logged once more.
- Lessons followed, from `docs/learnings/runs.md`: a mark must follow the answer both ways (so both set and clear are logged); tests enter where the engine enters (`sweep`, `hooked`, `end`). From `docs/learnings/harnesses.md`: a line that mirrors a mark must be written under the mark's own condition (each journal line is written beside the save it records, never on a separate test).
- Decision followed: `docs/decisions/2026-12-09-full-access-engine-record.md` (state is computed from files on each read). The journal does not change that.

## Rules for every task

- Work in the repository root of this checkout. Never run pytest from the repository root: use `bash scripts/test-engine.sh <files>`, which runs inside `engine/`. If it says there is no Python with pytest, run `cd engine && uv sync` once.
- Write the failing test first and see it fail.
- Before changing `engine/muster/track.py`, read "Track hook" in `hooks/AGENTS.md`.
- New text and names use the words of `GLOSSARY.md`, never a word on an `_Avoid_` line. No dead code. Match the style around the change. No AI attribution in any commit.
- Line numbers below are from `main` at 94ef4ea9 and may have moved by a few lines: find the code by the quoted text.

## Task 1
**The journal module**

**Exists because:** every later task writes through it, and without one place for the write, each call site would need its own error handling to keep a failed write from failing a hook.

**Model:** sonnet

**Files:** new `engine/muster/journal.py`, new `engine/tests/test_journal.py`.

**Interfaces given:** `journal.write(card, kind, at=None, **facts)` returns nothing and never raises. `journal.last(card, kind)` returns the newest line of that kind as a dict, or `None`. `journal.NAME` is the file name.

**Steps:**

1. Write `engine/tests/test_journal.py`. Use the same fixture that `engine/tests/test_track_sweep.py` uses to get a run with a data dir (its `run` fixture calls `make(CARD, home)`; copy what it needs, or import it the way neighbouring test files share helpers). Tests:
   - `write` then reading the file gives one line, valid JSON, with `kind`, `at` and the facts passed.
   - Two writes give two lines in order; `last(card, "state")` returns the second `state` line and ignores a later line of another kind.
   - `last` returns `None` when the file is missing.
   - `last` skips a line that is not JSON and a line that is JSON but not an object.
   - When `runs.run_dir(card) / "journal.jsonl"` is a directory, `write` returns without raising and `last` returns `None`.
   - A fact that `json.dumps` cannot encode (for example a `set`) makes `write` return without raising and write nothing.
2. Write `engine/muster/journal.py`:

```python
"""A run's journal: one JSON line for each change of a stored mark or of the row state.

Nothing reads it to show state: it is a record for people and for tests. A write that fails is dropped, so a hook or
the sweep never fails because of it."""

import json
import os
import time

from . import runs

NAME = "journal.jsonl"
TAIL = 64 * 1024


def write(card, kind, at=None, **facts):
    """Append one line. One write to a file opened for appending: no lock and no read first."""
    try:
        line = json.dumps({"kind": kind, "at": time.time() if at is None else at, **facts}) + "\n"
        fd = os.open(runs.run_dir(card) / NAME, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
    except (OSError, TypeError, ValueError):
        pass


def last(card, kind):
    """The newest line of this kind in the last TAIL bytes, or None."""
    try:
        with open(runs.run_dir(card) / NAME, "rb") as file:
            size = file.seek(0, os.SEEK_END)
            file.seek(max(0, size - TAIL))
            data = file.read()
    except OSError:
        return None
    for raw in reversed(data.splitlines()):
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("kind") == kind:
            return record
    return None
```

3. Run `cd engine && uv run ruff check muster tests` and fix what it reports in the two new files.
4. Measure one write, as the design asks. In a scratch directory outside the repository, time 1000 calls of `journal.write` with `runs.run_dir` pointed at that directory (`python -m timeit` or a short loop with `time.perf_counter`, run with `engine/.venv/bin/python` from inside `engine/`). Put the time for one write, in microseconds, in the commit message. Commit no measuring code.

**Verify:** `bash scripts/test-engine.sh tests/test_journal.py`

## Task 2
**The sweep logs each `gone` mark it sets or clears**

**Exists because:** `gone` is one boolean overwritten in place, so nobody can tell whether a session was marked gone and taken back (#1022), or why.

**Model:** sonnet

**Files:** `engine/muster/track.py` (function `gone`, near line 1616), `engine/tests/test_track_sweep.py`.

**Interfaces taken:** `journal.write(card, kind, at=None, **facts)` from Task 1, in `engine/muster/journal.py`. It never raises.

**Steps:**

1. Read `def gone(card, path, now)` and `def alive(pid, started=None)` in `engine/muster/track.py`. `gone` computes `owns_track` and `there`, then for some sessions `still_alive = alive(pid, saved.get("started"))` and `there = there and still_alive`, then:

```python
if bool(saved.get("gone")) == (not there): return
...
saved["gone"] = not there
core.save_json(path, saved)
```

   It also returns early for a session already marked gone that is not both stopped and this run's own (`saved.get("gone") and not (stopped and own)`): such a mark is never taken back by the sweep.
2. In `engine/tests/test_track_sweep.py`, add tests with the file's own helpers (`run` fixture, `session(name, state, age, address, **more)`, `sweep_with(monkeypatch, Mux(...))`, `Mux`, `NOW`, `CARD`, `ADDRESS`; liveness is faked with `monkeypatch.setattr(track, "alive", ...)`, `track.native_owner` and `track.start_time`). Read the journal with a small helper in the test file: the lines of `runs.run_dir(CARD) / "journal.jsonl"` whose `kind` is `gone`. Tests:
   - Set and clear: `monkeypatch.setattr(track, "alive", lambda pid, started=None: True)`, a session `session("a", "stopped", 5, ADDRESS, session="s1", pid=4242, started="then")`, then `sweep_with(monkeypatch, Mux(None))`. Expect one line `{"kind": "gone", "at": NOW, "session": "s1", "gone": True, "why": ["no-agent"], "by": "sweep"}`. Then `sweep_with(monkeypatch, Mux({"agent": "claude"}))`. Expect a second line with `"gone": False, "why": []`. (The existing test `test_a_mark_taken_back_opens_the_wait_again` has this shape.)
   - First add an autouse fixture to the file: `monkeypatch.setattr(track, "start_time", lambda pid: None)`. Without it `why_not_alive` reaches the real `ps` through `core.run`, which the file's `Gh` refuses, whenever the test's pid happens to exist on the machine. A test that needs another value sets it again.
   - Each of the next three tests uses `session("a", "stopped", 5, ADDRESS, session="s1", pid=4242, started="then")`: a working session whose pane has an agent never has its process checked.
   - Pane has an agent, `alive` faked false, and `os.kill` faked to raise `ProcessLookupError`: `"why": ["pid-dead"]`.
   - Pane has an agent, `alive` faked false, `os.kill` faked to return `None` (the process exists), and `track.start_time` returning `None`: `"why": ["ps-failed"]`.
   - Pane has an agent, `alive` faked false, `os.kill` faked to return `None`, and `track.start_time` faked to return a value other than the session's `started`: `"why": ["pid-reused"]`.
   - Owner mismatch: no existing test makes one. Give the session `native_track=True` and sweep with a `Mux` that has no `track_address`; expect `"why": ["owner"]`. If that does not make `session_owns_track` false, read `session_owns_track` (near line 49) and fake `track.native_owner` instead.
   - Two sweeps with no change write one line, not two.
   - With `runs.run_dir(CARD) / "journal.jsonl"` made a directory, the sweep still sets `gone` in the session file.
3. Implement. Add near `alive`:

```python
def why_not_alive(pid, started):
    """Why alive() said no, looked at once more: the process is gone, its pid went to another process, or ps gave no answer."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return "pid-dead"
    except (OSError, OverflowError, ValueError):
        pass
    seen = start_time(pid)
    return "pid-reused" if seen is not None and started and seen != started else "ps-failed"
```

   Match how `alive` itself tests that the process exists (use the same call it uses). In `gone`, keep a list `why`: append `"owner"` when `owns_track` is false; append `"no-agent"` only when the session is placed (it has an address, so `.agent(...)` was called), `owns_track` is true and `.agent(...)` returned `None` (keep that result in a name before `there` is computed from it; a session with no address must never get `no-agent`); and when `alive` was called and returned false, append `why_not_alive(pid, saved.get("started"))`, but only on the path that is about to set the mark (after the "no change" return), so no extra `ps` runs on an unchanged session. Then, directly after the `core.save_json(path, saved)` that follows `saved["gone"] = not there`:

```python
journal.write(card, "gone", at=now, session=saved.get("session") or path.stem, gone=saved["gone"], why=why if saved["gone"] else [], by="sweep")
```

   Add `journal` to the module's `from . import ...` line if it is not there.
4. The early returns (`multiplexers.Unknown`, the logged `Exception`, and the "no change" return) write nothing.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py`

## Task 3
**A hook logs when it clears `gone` and when `ended` changes**

**Exists because:** a hook event is the other writer of both marks; without its lines the journal would show a mark set by the sweep and never show it cleared.

**Model:** sonnet

**Files:** `engine/muster/track.py` (function `hooked`, near line 1092), `engine/tests/test_track_sessions.py`.

**Interfaces taken:** `journal.write(card, kind, at=None, **facts)` from Task 1, in `engine/muster/journal.py`. It never raises. Add `journal` to the `from . import ...` line of `track.py` if it is not there.

**Steps:**

1. Read `def hooked(link, event, payload, closed=False, held=False, bridged=False)`. Find: where the session file is loaded into `saved`; the stale-event return `if at < saved["at"]: return 0`; lines 1120 to 1125 where `session-end` sets `ended` true and a prompt sets it false; the two places that clear `gone` (near 1194 for omp skill activity, near 1204 for a prompt or tool event); and the `core.save_json(path, saved)` that stores the result.
2. In `engine/tests/test_track_sessions.py`, add tests with the file's helpers (`card` fixture, `hook(monkeypatch, card, event, **payload)`, `saved(card)`). Tests:
   - A session file with `gone: True`, then a prompt event: one journal line `{"kind": "gone", "session": <id>, "gone": False, "why": ["prompt"], "by": "hook"}` (plus `at`).
   - A session-end event: one line `{"kind": "ended", "session": <id>, "ended": True, "by": "hook"}`. A following prompt whose payload has a prompt string (`hook(monkeypatch, card, "prompt", prompt="go")`; `ended` is cleared only then): a second line with `"ended": False`.
   - A second prompt with `gone` already false and `ended` already false writes no line.
   - A stale event (one that returns at `if at < saved["at"]`) writes no line.
   - With `runs.run_dir(card) / "journal.jsonl"` made a directory, the hook still returns 0 and the session file is saved as before. Follow the pattern at `test_track_sessions.py:128`, which makes the receipt file's path a directory.
3. Implement. After `saved` is loaded and the stale return has passed, keep `before = (bool(saved.get("gone")), bool(saved.get("ended")))`. Directly after the `core.save_json(path, saved)` that stores the event's result:

```python
if before[0] and not saved.get("gone"):
    journal.write(link["card"], "gone", session=saved.get("session") or path.stem, gone=False, why=[event], by="hook")
if before[1] != bool(saved.get("ended")):
    journal.write(link["card"], "ended", session=saved.get("session") or path.stem, ended=bool(saved.get("ended")), by="hook")
```

   `hooked` has exactly one `core.save_json(path, saved)` after the stale return; put the two checks after it. If the card or the path has another name in the function, use that name. `helper_hooked` has a save of its own and changes neither mark: leave it alone.
4. Do not change `launcher.session_ended` or what is written to `prompt-seen.jsonl`.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sessions.py`

## Task 4
**The sweep logs a change of row state and a change of PR reading**

**Exists because:** row state is computed on each read and never stored, so "why did this row read merged at 20:30" cannot be answered; and `pr.json` keeps only the last reading.

**Model:** sonnet

**Files:** `engine/muster/track.py` (function `sweep`, near line 1767), `engine/tests/test_track_sweep.py`.

**Interfaces taken:** `journal.write(card, kind, at=None, **facts)` and `journal.last(card, kind)` (the newest line of that kind as a dict, or `None`) from Task 1, in `engine/muster/journal.py`. Add `journal` to the `from . import ...` line of `track.py` if it is not there.

**Interfaces given:** `track.journal_pr(card, now)`, which Task 5 calls from `end`.

**Steps:**

1. Read `def sweep(now=None)`. For each run, under `launcher.launch_lock`, it loads the run, skips one that is not Full access or is archived, takes `presence = worktree_presence(run)`, calls `read_pr`, calls `gone` for each session file, then `if answer(run, now, presence)["state"] == "ready": ask_merge(...)`, reads checks, and last calls `retire_removed(card, run, now, "worktree gone", presence)`. `answer` returns `{state, actor, why, text}`; `why` and `text` hold minutes that change on each read. `pr_of(card)` returns the dict in `pr.json`, or `{"state": "none"}`. `worktree_presence` returns the string `"removed"` for a removed worktree.
2. In `engine/tests/test_track_sweep.py`, add tests. `sweep_with` fixes GitHub to an empty `Gh()` and the time to `NOW`, so for a PR test set `core.run` to `Gh(prs)` the way `sweep_with` does and call `track.sweep(t)` yourself. A second sweep re-reads the PR only at `NOW + decisions.CHECKS_OLD` or later. With a ready PR the sweep calls `decisions.read_checks`, which `Gh` refuses: `monkeypatch.setattr(decisions, "read_checks", lambda *a, **k: None)`. Tests:
   - One sweep of a run with a waiting session writes one line `{"kind": "state", "at": NOW, "state": <the state answer gives>, "actor": <its actor>}`. A second sweep with nothing changed writes no second `state` line.
   - A sweep after the session changed so that `answer` gives another state writes a second `state` line.
   - A sweep that reads an open PR writes one line `{"kind": "pr", "at": <the sweep's time>, "reading": {"state": ..., "number": ..., "url": ..., "head": ..., "done": ..., "total": ..., "last_merged": ...}}`. A later sweep in which only `at` or `tried` of `pr.json` changed writes no second `pr` line. A sweep after the PR merged writes a second one.
   - A run with no PR and an empty journal writes no `pr` line.
   - With `track.ask_merge` patched to raise on a `ready` run, the sweep still writes the `state` line.
   - Removed worktree, nothing merged: `wt = home / "wt"; wt.mkdir(); make(CARD, wt)`, sweep once (a `state` line is written), `wt.rmdir()`, sweep again: no second `state` line. (`home` and `make` are what the file's `run` fixture uses; the file's own "worktree gone" test removes nothing, so do not copy it.)
   - Removed worktree with a merged PR that still waits on a release (model it on an existing test in the file or in `tests/test_release.py` that reaches `not-released`): the `state` line for that state is written.
   - A status read writes nothing: with no journal file, first `monkeypatch.setattr(status, "worktree_own", lambda card, path: True)` and `monkeypatch.setattr(status, "commit_times", lambda run: [])`, as `test_status_asks_github_at_most_once_for_everything` does (otherwise `snapshot` runs `git log` through `core.run`, which `Gh` refuses; do not change `status.py` to make this test pass). Then call `status.snapshot` the way `status.main` does (read `engine/muster/status.py` near line 425) on the `run` fixture with `Gh` in place, and assert that `journal.jsonl` does not exist.
3. Implement. Define near `sweep`:

```python
PR_FACTS = ("state", "number", "url", "head", "done", "total", "last_merged")


def journal_pr(card, now):
    """Log the PR reading in pr.json when it differs from the last one logged."""
    pr = pr_of(card)
    reading = {key: pr.get(key) for key in PR_FACTS}
    logged = (journal.last(card, "pr") or {}).get("reading")
    if reading != logged and (logged is not None or reading["state"] != "none"):
        journal.write(card, "pr", at=now, reading=reading)


def journal_state(card, now, row):
    """Log the row state the sweep computed when it differs from the last one logged."""
    seen = journal.last(card, "state") or {}
    if (seen.get("state"), seen.get("actor")) != (row["state"], row.get("actor")):
        journal.write(card, "state", at=now, state=row["state"], actor=row.get("actor"))
```

   In `sweep`, split the `answer` line so the journal is written before `ask_merge` can raise:

```python
row = answer(run, now, presence)
journal_pr(card, now)
if row["state"] != "ended":
    journal_state(card, now, row)
if row["state"] == "ready":
    ask_merge(card, run, pr_of(card))
```

   `ended` is what `answer` gives only for a removed worktree with nothing merged, the sweep in which the run retires: it is skipped so that the last `state` line stays the state before the retire. A removed worktree whose PR merged reads `merged`, `not-released`, `releasing` or `live`, may stay for days, and is logged like any other state. Do not call `journal` from `read_pr`, `fill` or `answer`.
4. Run `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py`

## Task 5
**A retire logs the PR reading, the row state before it and the count of live sessions**

**Exists because:** `run.json` keeps only the reason and the time of a retire, so a run that retired while its agent was mid-turn (seen on 2026-12-25) leaves no trace of that; and a merge first read in the retiring sweep, or saved by a status read just before Archive, would never be logged (the case of #1010).

**Model:** sonnet

**Files:** `engine/muster/track.py` (function `end`, near line 1600), `engine/tests/test_track_sweep.py`.

**Interfaces taken:** `journal.write` and `journal.last` from Task 1 (`engine/muster/journal.py`); `track.journal_pr(card, now)` from Task 4, which logs the reading in `pr.json` when it differs from the last `pr` line. `cleanup.mark_retired(run_card, reason, *, archived=False)` returns `True` only when it made the record.

**Steps:**

1. Read `def end(card, reason, wait=0)`. Inside its two locks it calls `cleanup.mark_retired(card, reason)`, ends the run's asks, then calls `cleanup.mark_retired(card, reason, archived=True)`.
2. In `engine/tests/test_track_sweep.py`, add tests on the `run` fixture:
   - With two session files, one plain and one with `gone: True`, and a journal that already holds a state line (`journal.write(CARD, "state", state="waiting")`): after `track.end(CARD, "archived by hand")` there is one line `{"kind": "retired", "reason": "archived by hand", "state": "waiting", "live": 1}` (plus `at`).
   - With no `state` line in the journal: `"state": None`.
   - A session with `ended: True` is not counted in `live`.
   - Calling `end` a second time writes no second `retired` line.
   - Merge saved before Archive: the journal holds a `pr` line whose reading has `"state": "ready"`, and `pr.json` now holds a merged reading (write it with `core.save_json`). After `end`, the journal has a `pr` line with `"state": "merged"` and then the `retired` line, in that order.
   - Merge first seen in the retiring sweep: log an open reading by a first sweep with `Gh(prs)`; with the run made at a folder that exists (`wt = home / "wt"; wt.mkdir(); make(CARD, wt)`; the file's own "worktree gone" test removes nothing, so do not copy it); then make `Gh` answer merged, `wt.rmdir()`, and call `track.sweep(NOW + decisions.CHECKS_OLD)` (stub `decisions.read_checks` as `lambda *a, **k: None`). Expect a `pr` line with `merged`, then `retired`. (Here the `pr` line comes from the sweep; the test above is the one that proves `end` itself logs the reading.)
   - With `runs.run_dir(CARD) / "journal.jsonl"` made a directory, `end` still archives the run (`runs.load(CARD)["retired"]["archived"]` is true).
3. Implement: change the first `mark_retired` call in `end` to

```python
if cleanup.mark_retired(card, reason):
    at = time.time()
    journal_pr(card, at)
    live = sum(1 for one in sessions(card) if not one.get("gone") and not one.get("ended"))
    journal.write(card, "retired", at=at, reason=reason, state=(journal.last(card, "state") or {}).get("state"), live=live)
```

   and leave the rest of `end` as it is. `sessions(card)` is the function at the top of `track.py` that returns every readable session file as a dict. Use the module's existing way of taking the time if `time` is not imported.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py`

## Task 6
**The docs name the journal**

**Exists because:** `docs/muster/architecture.md` lists where each piece of state lives and how to trace a run; a file that is not listed there is one nobody finds when debugging, which is the only reason this file exists.

**Model:** sonnet

**Files:** `docs/muster/architecture.md`.

**Steps:**

1. In `## Where state lives`, the table has a row that starts with `` `<data dir>/runs/<id>/sessions/`, `pr.json` `` and names `track`. Add a row after it, in the same column shape: the path `` `<data dir>/runs/<id>/journal.jsonl` ``, the writer `track` (through `journal`), and this text: "Full access runs: one JSON line for each change of a session's `gone` or `ended` mark, of the row state the sweep computed, of the PR reading, and for the retire. Written by the sweep, the hooks and Archive. Nothing reads it to show state; a failed write is dropped."
2. The same file has a table of the engine's modules (near line 95). Add a row for `journal.py` in that table's column shape: "A Full access run's journal: appends one line for each change of a mark or of the row state. Nothing reads it to show state."
3. In `## Tracing`, add one line in the list's own style: to see why a Full access row changed, read `journal.jsonl` in its run folder; each line has `kind` (`gone`, `ended`, `state`, `pr`, `retired`) and `at`.
4. Run `bash hooks/standards.test.sh` and `bash hooks/glossary.test.sh` and fix what they report in the lines added.

**Verify:** `bash -c 'grep -q "journal.jsonl" docs/muster/architecture.md && bash hooks/glossary.test.sh && bash hooks/standards.test.sh'`

## Not in this plan

- PRs 1 to 4 of the design: liveness with three answers, one deciding session, Archive and retire, and Home. Each gets its own plan.
- Separating a dead pid from a failed `ps` in the `why` of a `gone` line: PR 1 does it, since it changes `alive`.
- Rotation of the journal: it is removed with its run folder.
- Sandboxed runs: they keep their own stored states and are not journalled here.
