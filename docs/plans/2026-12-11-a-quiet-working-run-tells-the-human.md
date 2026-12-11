# Plan: a quiet working run tells the human

Goal: a run in state `working` whose last tool event, turn end and prompt are all 15 min old or more gets one row in `muster status`'s top-level `problems` list. The row ends at the run's next event, or when the run leaves `working`. One hang gets one notice card.

**Design:** `docs/decisions/2026-12-11-a-quiet-working-run-tells-the-human.md`

Branch: `fix/a-quiet-working-run-tells-the-human`

Verify the whole feature: `bash scripts/test-engine.sh tests/test_quiet_run.py tests/test_states.py tests/test_status.py tests/test_fail_forever_walk.py`

## What the design asks, and where each part is built

The design file is cut short in the repo: its root cause stops mid-sentence. Everything this plan needs is in this plan. Do not look for other files. The design's status line asks for three things. The facts below come from the part of the design that is in the repo, and from the code.

1. Remove the cause. Today no check reads the time of the last tool event (design, "Root cause"). The only "nothing moves" check is `stuck`, and a hung command beats it: the multiplexer says "working" (`states.check()`, `engine/muster/states.py:423-425`), or a pi/omp heartbeat keeps the records new. The fix is a check that reads `max(activity/tool, activity/stop, activity/prompt)` against `progress.QUIET` (900 s). It reads neither the heartbeat (`activity/beat`) nor the multiplexer (`states.live()`). The problem kind is a new `quiet` in `states.PROBLEMS`. It follows the `open-agent` shape: recorded with `states.problem` (so it reaches `status.snapshot()["problems"]`), and cleared by `states.sweep` when the check no longer finds it. No new `STATES` or `MOVES` row, and no change to the `working` limit. One hang gets one notice card: the quiet row uses the `stuck` notice's key, so a run that is both `stuck` and quiet is told once. → Task 1 (the row, one card) and Task 2 (the row ends).
2. The script stops showing the failure. The design's script (under "How to see the failure") runs a test file that the debugger kept in its own run folder. That file is not in the repo, and no coder can run the script. So no step runs it. Task 1's `engine/tests/test_quiet_run.py` holds the same checks: its first two tests are that test file's two tests, with every assert kept. Each assert before the last one pins one layer of the cause and must still pass after the fix. So the fix does not touch `states.check()`'s first answer, `states.notify`, `status.entry`'s `problem`, or the run's `Quiet N min` text.
3. A test that fails without the fix. → Task 1's `engine/tests/test_quiet_run.py`.

## Why custom code, and no new package

- Does it need to exist? Yes. Today no check reads the last tool time (design, "Root cause"). The run showed `problem: null` and no `problems` row for 27 min.
- What exists: `states.problem` / `states.clear` / `states.record` (`engine/muster/states.py:641-784`) already record, tell once and clear a run problem. `status.snapshot` (`engine/muster/status.py:146-154`) already lists every row of `run.json`'s `problems`. Both Homes already print each row's `text` (`docs/decisions/2026-12-11-home-shows-engine-problems.md`). `progress.mtimes` and `progress.QUIET` (`engine/muster/progress.py:32,142`) already give the times and the limit. The new code is one function of about 10 lines and 6 lines in `sweep`.
- Options compared:
  - Change `stuck` (drop the `live()` check, leave `beat` out of `changed`): it changes the meaning of a state row and of "unknown is never stuck" (`states.py:425`). It would also make a long tool read `stuck` on the state table. More risk, more tests to change, and the design rules it out ("no change to the `working` limit").
  - A watchdog package or an OS process monitor: none reads muster's own activity files. It adds a dependency and a second place for run problems. No fit.
  - The new `quiet` kind on the existing problem rows: reuses every writer, reader and surface. Lowest upkeep. This is the pick.

## Followed

- `docs/decisions/2026-12-11-a-failure-that-repeats-tells-the-human.md`: a run problem is a row in `run.json`'s `problems`, told once by its key, and cleared on the fact itself (here: the times), not on a gap in a listing.
- `docs/decisions/2026-12-11-home-shows-engine-problems.md`: Homes print the engine's `text`; no Home change.
- `docs/decisions/2026-12-07-one-run-state.md`: no new state and no new move.
- `docs/learnings.md`, "a-failure-that-repeats-tells-the-human (PR #498)": match a row by its kind, and clear on the fact itself.
- `docs/learnings.md`, "one-stored-run-state PR 3 (PR #491)": run the whole engine suite once after the change, not only the Verify files.

## Task 1
**A working run quiet for 15 min gets one `quiet` row in status's problems, and one notice card**

**Exists because:** without it, a run whose command hangs (a shell that waits on stdin) shows `problem: null` and no `problems` row for ever: the multiplexer reads it as working, so `states.check()` drops `stuck`, and for pi/omp the heartbeat keeps the records new.

**Model:** `sonnet`

**Files:**
- `engine/tests/test_quiet_run.py` (new)
- `engine/muster/states.py` (change: `PROBLEMS`, new `quiet()` and `quiet_text()`, `sweep()`)

**Interfaces:**
- Takes: `progress.mtimes(card)` (activity file name → mtime), `progress.QUIET` (900), `progress.hm(t)` ("HH:MM"), `states.problem(card, kind, text, key=None)`, and `states.check()`'s tuple `(state, actor, problem, facts, age)` as `sweep()` already gets it.
- Gives: `states.quiet(card, got, now)` → the time of the run's last `tool`, `stop` or `prompt` event when the run reads `working` and that time is `progress.QUIET` seconds ago or more, else `None`. `states.quiet_text(last)` → the row's text. A run problem of kind `"quiet"` in `run.json`'s `problems`, whose `key` is `states.key(card, "working", "stuck")` (`state:<card>:stuck:working`, the `stuck` notice's key). Task 2 uses `quiet()` and the kind to clear the row; `clear()` then drops that key from `state-told`.

**Pattern followed:** the `open-agent` problem in `states.sweep` (`engine/muster/states.py:501-514`): the sweep finds it, `problem()` records it with one notice card, and status lists it. The difference: `quiet` is found beside `check()`, not inside it. `check()` must still answer `problem None` for this run (the test's layer-1 assert), and `notify` must not be called (`state_problems == []`).

**One hang, one card:** when the multiplexer says no agent works, `check()` answers `stuck` and `sweep()` calls `notify()` first, which posts a "nothing is moving this run" card under the key `state:<card>:stuck:working` (`states.key`, `states.py:363-365`). A quiet row with its own key would post a second card for the same hang. So the quiet row passes `key=key(card, "working", "stuck")` to `problem()`. `problem()` posts no card for a key already in `told()` (`states.py:741`). The reverse order works too: when the quiet card is posted first (the multiplexer said working), that key is told, so the next `check()` keeps `stuck` without reading `live()` (`states.py:424`, the existing "a told stuck run is not asked again" rule) and `notify()` returns at `if k in told(card)`. A `stuck` limit of 900 s on the records means the last tool event is 900 s old or more too, so `stuck` and `quiet` name the same hang.

**Steps, test first:**

1. Write `engine/tests/test_quiet_run.py` with this content. The first two tests show the incident, layer by layer: keep every assert in them. The next three pin the edges of the rule. The last one checks that one hang gets one notice card, when `check()` also says `stuck`.

```python
"""A working run whose agent's last command hangs gets one row in status's top-level problems list.

The design is docs/decisions/2026-12-11-a-quiet-working-run-tells-the-human.md. The asserts before the last one in the
first two tests show WHY the row was missing, layer by layer: the fix leaves each of them true."""
import os
import time

from muster import config, files_backend, progress, runs, states, status
from tests.test_states import board, changed, notices, piped, real_notify  # noqa: F401  (real_notify: fixture)
from tests.test_status import home  # noqa: F401  (fixture)

HUNG = 27 * 60  # the incident: 27 minutes with no tool event and no turn end


def age_everything(cid, then):
    """Make every record of the run as old as `then`: run.json, pipeline.json and each activity file."""
    d = runs.run_dir(cid)
    for f in [d / "run.json", d / "pipeline.json", *progress.activity(cid).iterdir()]:
        if f.is_file():
            os.utime(f, (then, then))


def working_quiet_run(now, quiet_for=HUNG, cid="t_p1"):
    """cid: archive needs a real card id (t_ and 8 hex digits); the default is test_states.piped()'s own."""
    cid = piped(cid)  # a pipeline run at step review (fact step=work), launched, card ready: state "working"
    progress.touch(cid, "launched", '{"dir": "/w/tree", "sha256": "x"}')
    progress.touch(cid, "tool")  # the agent's last finished tool (14:46 in the incident)
    age_everything(cid, now - quiet_for)
    return cid


def problem_rows(cid, now):
    snap = status.snapshot(now)
    [run] = [r for r in snap["runs"] if r["card"] == cid]
    return run, [p for p in snap["problems"] if p["card"] == cid]


def test_claude_run_hung_command_multiplexer_says_working(home, state_problems, monkeypatch):
    """Claude Code sends no heartbeat. The records are 27 min old, past working's limit of 900 s, so name() says
    stuck. But a hung shell keeps the multiplexer's agent_status at working, and check() drops stuck for that."""
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)  # the multiplexer reads the agent as working

    working = next(s for s in states.STATES if s["name"] == "working")
    assert now - changed(cid) >= working["limit"] == 900
    assert states.name(states.facts(states.read(cid, board())), now - changed(cid)) == ("working", "session", "stuck")
    got = states.check(cid, board(), now)
    assert got[0] == "working" and got[2] is None, got  # layer 1: live() == working cancels stuck
    states.sweep(now)  # what runs.flush calls
    assert state_problems == []  # so no stuck notice card either

    run, rows = problem_rows(cid, now)
    assert run["text"].startswith("Quiet 27 min") and run["problem"] is None, run  # the incident's exact view
    assert len(rows) == 1, f"BUG: no problems row for a run quiet {HUNG // 60} min; run text: {run['text']!r}"
    assert rows[0]["kind"] == "quiet" and rows[0]["text"] == states.quiet_text(now - HUNG), rows


def test_pi_run_hung_command_heartbeat_keeps_records_fresh(home, state_problems, monkeypatch):
    """pi and omp send a Heartbeat every 10 s while a tool runs (pi_events.ts). It touches activity/beat, and
    states.read() counts every activity file in `changed`, so the age never reaches 900 s: not even name() says
    stuck, whatever the multiplexer reads."""
    now = time.time()
    cid = working_quiet_run(now)
    os.utime(progress.activity(cid) / "launched", (now - HUNG, now - HUNG))
    progress.hooked(cid, "prompt", {"hook_event_name": "Heartbeat"})  # the real hook path; beat is now
    monkeypatch.setattr(states, "live", lambda *a: False)  # even with no multiplexer help

    assert now - changed(cid) < 60  # layer 2: the heartbeat is the newest record
    got = states.check(cid, board(), now)
    assert got[0] == "working" and got[2] is None, got
    states.sweep(now)
    assert state_problems == []

    run, rows = problem_rows(cid, now)
    assert run["text"].startswith("Quiet 27 min") and run["problem"] is None, run
    assert len(rows) == 1, f"BUG: no problems row for a run quiet {HUNG // 60} min; run text: {run['text']!r}"
    assert rows[0]["kind"] == "quiet", rows


def test_a_run_quiet_less_than_quiet_gets_no_row(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now, progress.QUIET - 60)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert problem_rows(cid, now)[1] == []


def test_a_newer_turn_end_or_prompt_counts_as_an_event(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    progress.touch(cid, "prompt")  # a typed reply a minute ago: the agent is not hung on the old tool
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert problem_rows(cid, now)[1] == []


def test_a_run_with_no_tool_turn_end_or_prompt_gets_no_row(home, monkeypatch):
    """Only launched (and the heartbeat) exist: the launch's own checks cover a run that never started."""
    now = time.time()
    cid = piped()
    progress.touch(cid, "launched", '{"dir": "/w/tree", "sha256": "x"}')
    age_everything(cid, now - HUNG)
    progress.touch(cid, "beat")
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert states.quiet(cid, states.check(cid, board(), now), now) is None
    assert problem_rows(cid, now)[1] == []


def test_a_quiet_run_that_check_calls_stuck_gets_one_card(home, real_notify, monkeypatch):
    """No agent works (live() False): check() says stuck and notify() posts its card. The quiet row shares that card's
    key, so the human gets one card and one problems row for one hang."""
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: False)
    assert states.check(cid, board(), now)[2] == "stuck"
    states.sweep(now)
    states.sweep(now + 60)
    assert [c["key"] for c in notices()] == [f"state:{cid}:stuck:working"]
    assert [c for c in files_backend.cards(config.settings["board"]) if (c["key"] or "").startswith("problem:")] == []
    assert [p["kind"] for p in problem_rows(cid, now)[1]] == ["quiet"]
```

2. Run `bash scripts/test-engine.sh tests/test_quiet_run.py`. The first two tests fail at `len(rows) == 1` (or at `states.quiet_text`). `test_a_quiet_run_that_check_calls_stuck_gets_one_card` fails at its last assert. The others fail on `states.quiet` or pass.

3. In `engine/muster/states.py`, add `"quiet"` to the end of `PROBLEMS` (line 522):

```python
PROBLEMS = ("refused", "failing", "lost", "dropped", "outbox", "differs", "unread", "orphan", "open-agent", "quiet")
```

4. In `engine/muster/states.py`, add these two functions just above `def sweep(now=None):`:

```python
QUIET_EVENTS = ("tool", "stop", "prompt")  # the agent's own events; never beat: a pi/omp heartbeat goes on while a command hangs


def quiet(card, got, now):
    """The time of the run's last tool, turn end or prompt when the run reads working and that time is progress.QUIET s
    or more ago, else None. got: check()'s tuple. It reads neither the heartbeat nor the multiplexer: a hung command
    keeps both busy (design docs/decisions/2026-12-11-a-quiet-working-run-tells-the-human.md). A conflict or debugger
    run is left out, as check() leaves it (issue #387)."""
    from . import progress  # lazy: see told_path

    if not got or got[0] != "working" or (got[3] or {}).get("kind") in ("C", "D"):
        return None
    times = progress.mtimes(card)
    last = max((times[k] for k in QUIET_EVENTS if k in times), default=None)
    return last if last is not None and now - last >= progress.QUIET else None


def quiet_text(last):
    """The quiet row's text. It names no age, so the same quiet spell keeps one row and one notice card."""
    from . import progress  # lazy: see told_path

    return (f"working, but no tool event, turn end or prompt since {progress.hm(last)} "
            f"({progress.QUIET // 60} min or more): a command may hang. Look at the agent's terminal.")
```

5. In `sweep()`, inside the `try:` and after the `for kind in ("orphan", "open-agent"):` loop, add:

```python
            last = quiet(directory.name, got, now)
            if last is not None:  # a row, apart from check(): live() and the heartbeat must not hide it
                # the stuck notice's key: one hang is one card, whichever of the two is told first
                problem(directory.name, "quiet", quiet_text(last), key=key(directory.name, "working", "stuck"))
```

   Do not change `check()`, `notify()`, `status.entry()` or `progress.told()`. The first two tests assert that their answers stay as they are.

6. Run `bash scripts/test-engine.sh tests/test_quiet_run.py tests/test_states.py tests/test_status.py tests/test_fail_forever_walk.py`. All pass.

**Verify:** `bash scripts/test-engine.sh tests/test_quiet_run.py tests/test_states.py tests/test_status.py`

## Task 2
**The quiet row ends at the next event, or when the run leaves working, and is told once**

**Exists because:** without it, the `quiet` row of Task 1 stays in `problems` after the hung command ends or the run moves on, so the human is told of a hang that is over. The design asks for the `open-agent` shape: the sweep clears the kind when the check no longer finds it.

**Model:** `sonnet`

**Files:**
- `engine/tests/test_quiet_run.py` (add tests)
- `engine/muster/states.py` (change: `sweep()`)

**Interfaces:**
- Takes from Task 1: `states.quiet(card, got, now)`, `states.quiet_text(last)`, the kind `"quiet"` in `states.PROBLEMS`, and the helpers `working_quiet_run`, `problem_rows`, `age_everything` and `HUNG` in `engine/tests/test_quiet_run.py`.
- Takes: `states.record(card)` (run.json, with its `problems`) and `states.clear(card, kind)` (removes the rows of the kind and their keys from `state-told`, so a later quiet spell is told again). The quiet row's key is `state:<card>:stuck:working`, so `clear()` also drops a told `stuck` key at the spell's end: the next hang is told again, as a new card.
- Gives: no `quiet` row in `run.json`'s `problems` for a run that `quiet()` does not find.

**Pattern followed:** the clear of `orphan` and `open-agent` in `states.sweep` (`engine/muster/states.py:510-512`): when the check no longer finds the kind and a row of it exists, `clear()` removes it. Cleared on the fact itself (the times and the state), as `docs/learnings.md` (PR #498) asks.

**Steps, test first:**

1. Add these tests to the end of `engine/tests/test_quiet_run.py`. Add `core` to its `from muster import ...` line (Task 1 already imports `config` and `files_backend`). `notices()` and the `real_notify` fixture come from `tests.test_states`, which Task 1 already imports.

```python
def quiet_rows(cid):
    """The quiet rows in run.json: status lists no row of an archived run's card, so read the record itself."""
    return [p for p in states.record(cid).get("problems") or [] if p["kind"] == "quiet"]


def quiet_notices(cid):
    """The quiet row's notice cards: it shares the stuck notice's key (Task 1), and posts no problem:quiet: key."""
    return [c for c in files_backend.cards(config.settings["board"])
            if c["key"] == states.key(cid, "working", "stuck") or (c["key"] or "").startswith("problem:quiet:")]


def test_the_quiet_row_ends_at_the_next_tool_event(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    assert len(problem_rows(cid, now)[1]) == 1
    progress.touch(cid, "tool")  # the command ended: the agent's next tool event
    states.sweep(time.time())
    assert problem_rows(cid, time.time())[1] == [] and quiet_rows(cid) == []
    assert states.key(cid, "working", "stuck") not in states.told(cid)  # a later quiet spell is told again


def test_the_quiet_row_ends_when_the_run_leaves_working(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now, cid="t_6e000002")  # the files board archives only a real card id
    monkeypatch.setattr(states, "live", lambda *a: False)
    states.sweep(now)
    assert len(quiet_rows(cid)) == 1
    core.kanban("archive", cid)  # the human archived the run card: the run reads gone
    states.sweep(now)
    assert quiet_rows(cid) == []


def test_the_same_quiet_spell_is_one_row_and_one_notice(home, real_notify, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    states.sweep(now + 60)
    states.sweep(now + 120)
    assert len(quiet_rows(cid)) == 1 and len(quiet_notices(cid)) == 1


def test_a_new_quiet_spell_after_an_event_is_told_again(home, monkeypatch):
    now = time.time()
    cid = working_quiet_run(now)
    monkeypatch.setattr(states, "live", lambda *a: True)
    states.sweep(now)
    progress.touch(cid, "tool")
    states.sweep(time.time())
    assert quiet_rows(cid) == []
    later = time.time() + HUNG  # the next command hangs too
    states.sweep(later)
    [row] = quiet_rows(cid)
    assert row["text"] == states.quiet_text(progress.mtimes(cid)["tool"])
```

2. Run `bash scripts/test-engine.sh tests/test_quiet_run.py`. `test_the_quiet_row_ends_at_the_next_tool_event`, `test_the_quiet_row_ends_when_the_run_leaves_working` and `test_a_new_quiet_spell_after_an_event_is_told_again` fail: the row stays.

3. In `sweep()` in `engine/muster/states.py`, extend the block Task 1 added so it reads:

```python
            last = quiet(directory.name, got, now)
            if last is not None:  # a row, apart from check(): live() and the heartbeat must not hide it
                # the stuck notice's key: one hang is one card, whichever of the two is told first
                problem(directory.name, "quiet", quiet_text(last), key=key(directory.name, "working", "stuck"))
            elif any(p["kind"] == "quiet" for p in record(directory.name).get("problems") or []):
                clear(directory.name, "quiet")  # an event came, or the run left working: its row ends
```

4. Update the `sweep()` docstring to: `"""Check every run folder once and tell the human of each problem found, and of a working run gone quiet (quiet()). A row of orphan, open-agent or quiet ends when the next check no longer finds it."""`

5. Run `bash scripts/test-engine.sh tests/test_quiet_run.py tests/test_states.py tests/test_status.py tests/test_fail_forever_walk.py`. All pass. Then run the whole engine suite once, `bash scripts/test-engine.sh`, because a new problem kind can break a list in a file no task names (`docs/learnings.md`, PR #491). Fix a failure that this change causes. Report any other failure, with its output, and do not change that test.

**Verify:** `bash scripts/test-engine.sh tests/test_quiet_run.py tests/test_states.py tests/test_status.py tests/test_fail_forever_walk.py`

## Not in this plan

- The `revising` state (an agent also works there, after a send back) can hang the same way. The design names only a working run, so this plan adds no row for it. A one-word change to `quiet()` would add it, if the human asks.
- No Home change: both Homes already print each `problems` row's `text` (`docs/decisions/2026-12-11-home-shows-engine-problems.md`).
- `status.LASTING` stays as it is: a `quiet` row of an archived run is cleared by the next sweep (Task 2), so status never needs to list it for a card off the board.
