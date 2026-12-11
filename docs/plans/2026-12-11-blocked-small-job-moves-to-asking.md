# Plan: a blocked small job moves to asking

**Goal:** A role run (a "small job": one role, no pipeline) moves its stored state each time a wait card opens or closes. Today the run opens and closes these cards with no `states.move`. So the stored state stays `working` while the records read `asking`, and `states.settle` records a `differs` problem.

**Design:** `docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md`

**Branch:** `fix/blocked-small-job-moves-to-asking`

**Verify the whole feature:** `bash scripts/test-engine.sh -n 8 tests/test_role_waits.py tests/test_role_launch_state.py tests/test_moves_hooks.py tests/test_state_walk.py tests/test_role_runs.py tests/test_runs.py tests/test_conflicts.py`

## What the design asks, and where each part is built

The design's decision: fix three paths in `engine/muster/adhoc.py` together. The design file is cut short, so each part below is traced to a line a coder can read in the design or in the code:

| Part | Where the design or the code states it | Task |
|---|---|---|
| The idle page (a blocked note, a failed verify, no pull request yet) moves `working > asking` | Design, "What happens", step 4: `adhoc.py:293-294` calls `events.open_wait(...)` with no `events.moved(card, ("working",), "asking", ..., ["open_wait"])` | Task 1 |
| The coder's question (`notification` event, and the multiplexer's block that queues the same event) moves `working > asking` or `revising > asking` | Design, "How to see the failure": the script's comment says "the coder's question (notification) must move to asking" | Task 2 |
| The `open_wait` effect carries the questions (`ask`) and the `proposal` | Code, not the design: once the question opens its card through `events.moved`, the card is opened by the `open_wait` effect (`engine/muster/effects.py:129-140`), which today passes only `detail`, `key` and `bridged`. Without this, the question path of the row above loses its text. | Task 2 |
| The human's answer (`prompt` event) moves `asking > working` | Design, "Decision": "Fixing only the idle page moves the run problem to the answer"; and the script's comment: "the answer (prompt) back to working" | Task 3 |
| A role run gets its stored state at launch (`launching`, then `working`) | Design, "What happens", steps 1-2: `adhoc.py:918` calls `states.start` only for a pipeline, `adhoc.py:925-928` moves `launching > working` only for a pipeline, and "Adopt exists for runs that were live at the deploy, not for new runs" | Task 4 |
| Recover moves a role run `launch-failed > working` | Code, not the design: once a role run is stored `launching`, `launcher.report_failure` (`engine/muster/launcher.py:583-584`) moves a failed launch to `launch-failed`. Today's role recover only unblocks, so the stored state would stay `launch-failed` while the records read `working`. Without this, the launch part above makes a new `differs` problem. | Task 4 |

The design adds no row to `MOVES` in `engine/muster/states.py`. The rows `working > asking`, `revising > asking`, `asking > working`, `asking > revising`, `launching > working` and `launch-failed > working` already exist, and `engine/tests/test_state_walk.py` already walks each one.

## What I inspected, and why the fix is a few lines of our own code

- Does this need to exist? Yes. The design's own script needs two test files that are not in the repository, so this plan does not use it. The repo-local proof is each task's first test step: on this branch, the tests of `engine/tests/test_role_waits.py` (Tasks 1-3) and the first two tests of `engine/tests/test_role_launch_state.py` (Task 4) fail. The conftest guard (`engine/tests/conftest.py:246-249`) fails the wait tests too: "a step changed the records with no states.move".
- Does an implementation exist? Yes, and the plan reuses it. `events.moved(card, froms, to, args, names)` (`engine/muster/events.py:384`) is the one helper that moves a run when its stored state is one of `froms`, and runs only the effects for a run with no stored state. The `session-end` branch (`adhoc.py:298-302`), `stalled` (`adhoc.py:224`) and the done branch of `close_note_wait` (`adhoc.py:193`) already use it. The `open_wait` and `close_wait` effects (`engine/muster/effects.py:129-148`) already exist. The launch change copies the pipeline launch (`adhoc.py:918`, `adhoc.py:925-928`) and the pipeline recover (`adhoc.py:1105-1108`).
- No package or standard-library feature applies: this is muster's own state table. No new dependency, no lockfile change, no new module. The only new code is the calls to these existing helpers and the tests.
- I applied every change below to a copy of `engine/` and ran the whole engine suite with `-n 8`. All tests passed, except 11 tests that read git or `docs/` outside the copy (they pass in the worktree). Each new test that is not a guard fails on this branch and passes with its task's change. The two guard tests (a prompt after `session-end`, and recover after `session-end`) pass on this branch too; the first one fails if Task 3 moves without its `ready` and wait-card check.

Decisions and learnings followed: `docs/decisions/2026-12-10-one-stored-run-state.md` (moves go through `states.move`; `events.moved` runs effects alone when the stored state is not the one expected), `docs/decisions/2026-12-02-blocked-revision-state.md` (a role that asks during a revision: `revising > asking > revising`). From `docs/learnings.md`: a code block in this plan has no list indent; paste it at the indent of the code around it.

## Task 1

**The idle page moves working > asking**

**Exists because:** a coder that wrote `BLOCKED.md` and went idle gets its idle page from `events.open_wait` with no move, so the stored state stays `working` while the records read `asking`.

**Model:** sonnet

**Files:**
- `engine/muster/adhoc.py`: the `idle` branch near the end of `deliver` (now lines 293-294).
- `engine/tests/test_role_waits.py`: new file.

**Interfaces:** uses `events.moved` (`engine/muster/events.py:384`) and the existing `open_wait` effect (`engine/muster/effects.py:129`). Gives Task 2 and Task 3 the test file, its `stored()` helper and its `idle_page()` helper.

**Pattern followed:** the `session-end` branch just below, in the same function: `events.moved(card, ("working",), "asking", ...)`. The test follows `engine/tests/test_moves_hooks.py` (the `coder` fixture from `tests/test_role_runs.py`, and `board`, `run1` from `tests/test_runs.py`).

**Steps:**

1. Create `engine/tests/test_role_waits.py` with this content:

```python
"""A role run's wait cards open and close through states.move (design
docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md): the idle page and the coder's question move the
stored state to asking, and the human's answer moves it back. conftest's state_problems guard also fails a test here
when a step changes the records with no move."""

import json
import time

import muster.runs as runs
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, block_text, board, fire, run1  # noqa: F401 - fixtures


def stored():
    return runs.load(CARD)["state"]["name"]


def idle_page(board, coder):
    """A coder that wrote BLOCKED.md and stays idle past ten minutes: four real flushes open its idle page."""
    (coder["tree"] / "BLOCKED.md").write_text("The brief names a table that does not exist.\n")
    board["agent"] = "idle"
    runs.flush()  # adopt: the coder fixture's run has no stored state yet, so the records give it working
    assert stored() == "working"
    runs.flush()
    idle = coder["dir"] / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()  # reconcile queues the idle event
    runs.flush()  # its delivery opens the wait card


def test_a_blocked_coder_left_idle_moves_to_asking(board, coder):
    idle_page(board, coder)
    assert board["blocks"] == {"t_wait1": 1}
    assert block_text(board, "t_wait1").startswith(
        "The agent has been idle for 10 minutes and is not finished: the coder is blocked: The brief names")
    problems = [p for p in runs.load(CARD).get("problems") or [] if p["kind"] == "differs"]
    assert stored() == "asking", f"run problems {problems}"
```

2. Run `bash scripts/test-engine.sh tests/test_role_waits.py`. It must fail: the assert reads `working`, and the conftest guard reports "stored working but the records read asking".

3. In `engine/muster/adhoc.py`, in `deliver`, replace these two lines:

```python
    if event == "idle":
        events.open_wait(directory, as_link(run), f"{entry['detail']} and is not finished: {why}.", entry["key"])
        return runs.wait_card(directory)
```

with:

```python
    if event == "idle":
        events.moved(card, ("working",), "asking",
                     {"detail": f"{entry['detail']} and is not finished: {why}.", "key": entry["key"]}, ["open_wait"])
        return runs.wait_card(directory)
```

A failed verify has no card of its own: it is the `why` text of this same idle page, so this line fixes it too. A pipeline never reaches this line (`deliver` returns early for a pipeline's `idle` event), and a run with no stored state gets the effect alone, as before.

4. Run `bash scripts/test-engine.sh tests/test_role_waits.py` again. It must pass. Run `engine/.venv/bin/ruff check engine/muster engine/tests`. It must print "All checks passed!".

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_role_waits.py tests/test_runs.py tests/test_role_runs.py`

## Task 2

**The coder's question moves to asking, and its wait card keeps the questions**

**Exists because:** a role run's `notification` event (the coder's question, and the multiplexer's block in `runs.multiplexer_block`, which queues the same event) opens its wait card with no move, so the stored state stays `working` or `revising` while the records read `asking`; and the `open_wait` effect drops `ask` and `proposal`, so a question sent through a move would lose its text.

**Model:** sonnet

**Files:**
- `engine/muster/effects.py`: the `open_wait` effect (now lines 129-140).
- `engine/muster/adhoc.py`: the `notification` branch of `deliver` (now lines 246-251).
- `engine/tests/test_role_waits.py`: add three tests and two imports. Task 1 created this file.

**Interfaces:** takes `stored()` from Task 1's test file. Gives the effect's two new args, `"ask"` (the list of questions, as `events.asked` reads them) and `"proposal"`, to every caller of the `open_wait` effect. Callers that do not pass them get `None`, which is the default of `events.open_wait` (`engine/muster/events.py:123`), so the pipeline's calls do not change.

**Pattern followed:** `events.moved` as in the `session-end` branch of `deliver`; the revising case follows `stalled` in `adhoc.py` (`revising > asking` with `["open_wait"]`). The revising test follows `test_a_wait_card_that_fails_to_open_keeps_the_hook_event` in `engine/tests/test_moves_hooks.py` (a stored `revising` written with `core.save_json`).

**Steps:**

1. In `engine/tests/test_role_waits.py`, change the imports at the top to:

```python
import json
import time

import muster.core as core
import muster.progress as progress
import muster.runs as runs
from tests.test_role_runs import coder, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, block_text, board, fire, run1  # noqa: F401 - fixtures
```

2. Add these tests at the end of the same file:

```python
def test_the_coders_question_moves_to_asking(board, coder, monkeypatch):
    runs.flush()  # adopt: working
    assert stored() == "working"
    fire(monkeypatch, "notification", message="Claude needs your permission")
    runs.flush()
    assert board["blocks"].get("t_wait1") == 1
    assert stored() == "asking"


def test_the_coders_question_keeps_its_questions_on_the_wait_card(board, coder):
    runs.flush()  # adopt: working
    runs.enqueue(CARD, "notification", "The agent asks you.",
                 ask=[{"question": "Which table?", "options": [{"label": "orders", "description": "The orders table."}]}])
    runs.drain(CARD)
    assert stored() == "asking"
    body = board["bodies"]["t_wait1"]
    assert "## Which table?" in body and "- orders: The orders table." in body


def test_a_revising_coders_question_moves_to_asking_and_its_answer_back_to_revising(board, coder, monkeypatch):
    core.save_json(coder["dir"] / "run.json", {**coder["run"], "state": {"name": "revising", "since": time.time(),
                                                                          "count": 0, "next": None}})
    board["cards"][CARD] = "done"
    progress.touch(CARD, "launched")  # makes the activity folder
    progress.touch(CARD, "revision")  # a send-back reached the agent: the records read revising
    fire(monkeypatch, "notification", message="Claude needs your permission")
    runs.drain(CARD)
    assert runs.wait_card(coder["dir"])
    assert stored() == "asking"
    fire(monkeypatch, "prompt", prompt="Yes, go on.")
    runs.drain(CARD)
    assert not (coder["dir"] / core.WAIT_KIND).exists()
    assert stored() == "revising"
```

The last test's answer half already works today (`close_note_wait` moves `asking > revising` for a done run card). It is here so the whole revision round trip is tested in one place.

3. Run `bash scripts/test-engine.sh tests/test_role_waits.py`. The three new tests must fail (stored `working` or `revising`, read `asking`).

4. In `engine/muster/effects.py`, in the `open_wait` effect, change the docstring's first sentence and the call. The effect must read:

```python
@effect("checked")
def open_wait(card, args, n):
    """A wait card, as events.open_wait opens one (its marker, claimed by exclusive create, is the check): "detail",
    "key" (default <card>:pipeline:<the steps record's request>), "ask" (the agent's questions), "proposal" and
    "bridged". A wait card that fails to open is logged: the request stands, and the pipeline's page opens it at the
    next flush."""
    from . import adhoc, events, pipeline, runs  # lazy: see the module docstring

    key = args.get("key") or f"{card}:pipeline:{pipeline.load(card)['request']}"
    try:
        events.open_wait(runs.run_dir(card), adhoc.as_link(runs.load(card)), detail=args.get("detail"), key=key,
                         ask=args.get("ask"), proposal=args.get("proposal"), bridged=bool(args.get("bridged")))
    except runs.ERRORS as error:
        runs.log(f"{card} move {n}: no wait card: {error}")
```

5. In `engine/muster/adhoc.py`, in `deliver`, replace:

```python
    if event == "notification":
        events.open_wait(directory, as_link(run), entry["detail"], entry["key"], entry.get("ask"),
                          entry.get("proposal"), entry.get("bridged", False))
        card = runs.wait_card(directory)
```

with:

```python
    if event == "notification":
        if run.get("pipeline") or run_card_status not in ("ready", "blocked", "done"):
            # A pipeline's steps own its waits (pipeline.page); a card in any other status gets no wait card.
            events.open_wait(directory, as_link(run), entry["detail"], entry["key"], entry.get("ask"),
                              entry.get("proposal"), entry.get("bridged", False))
        else:  # the stored state follows the wait card: working or revising > asking
            events.moved(card, ("working", "revising"), "asking",
                         {"detail": entry["detail"], "key": entry["key"], "ask": entry.get("ask"),
                          "proposal": entry.get("proposal"), "bridged": entry.get("bridged", False)}, ["open_wait"])
        card = runs.wait_card(directory)
```

Leave the two lines after it (the `notify-list` comment and return) as they are. Why the `if`: the design fixes role runs only. A pipeline opens and answers its waits through its own moves (`pipeline.page`, and `pipeline.answered` at `engine/muster/pipeline.py:2128`), so its path keeps the direct call. `events.open_wait` opens no card when the run card is not ready, blocked or done, and then `events.moved` would raise "no wait card opened" and keep the event forever; the old direct call returns a message instead, so that case keeps it. A stored state that is already `asking` (a second question while a wait is open) is not in `froms`, so `events.moved` runs the effect alone, which finds the open marker and does nothing.

6. Run `bash scripts/test-engine.sh tests/test_role_waits.py`. It must pass. Run `engine/.venv/bin/ruff check engine/muster engine/tests`.

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_role_waits.py tests/test_moves_hooks.py tests/test_state_walk.py tests/test_runs.py tests/test_role_runs.py`

## Task 3

**The human's answer moves asking > working**

**Exists because:** once the idle page moves the run to `asking` (Task 1), the `prompt` event closes the wait card with a bare `events.close_wait`, so the stored state stays `asking` while the records read `working`. Fixing only Task 1 moves the `differs` problem to the answer.

A role run can also be stored `asking` with no wait card: the `session-end` branch of `deliver` blocks the run card instead (`set_card` with `"status": "blocked"`). In `engine/muster/states.py`, the `asking` row's second mix (`"kind": ("R",), "card": ("blocked",)`) reads such a run as `asking`. A prompt does not unblock the card, so the records still read `asking` after it. So this task moves only when the run card is `ready` and a wait card is open: then closing the wait card makes the records read `working`.

**Model:** sonnet

**Files:**
- `engine/muster/adhoc.py`: `close_note_wait` (now lines 184-195).
- `engine/tests/test_role_waits.py`: add two tests. Task 1 created this file; Task 2 added the `core` import they use, and `CARD` and `fire` are already imported.

**Interfaces:** takes `stored()` and `idle_page()` from Task 1's test file, and `core` from Task 2's imports. Uses `runs.wait_card(directory)` (`engine/muster/runs.py:135`: the open wait card, or `None`) and `runs.enqueue`. `close_note_wait` keeps its signature; its callers in `deliver` do not change.

**Pattern followed:** the done branch two lines above in the same function: `events.moved(run["card"], ("asking",), "revising", {"event": event}, ["close_wait"])`. The `asking > working` row in `engine/muster/states.py` says "the human's own words": this is that case.

**Steps:**

1. Add these two tests at the end of `engine/tests/test_role_waits.py`:

```python
def test_the_answer_after_the_idle_page_moves_back_to_working(board, coder, monkeypatch):
    idle_page(board, coder)
    assert stored() == "asking"
    (coder["tree"] / "BLOCKED.md").unlink()
    board["agent"] = "working"
    fire(monkeypatch, "prompt", prompt="The table is called orders.")  # the human's answer reaches the agent
    runs.flush()
    assert not (coder["dir"] / core.WAIT_KIND).exists()
    assert stored() == "working"


def test_a_prompt_after_the_session_ended_leaves_the_run_asking(board, coder, monkeypatch):
    runs.flush()  # adopt: working
    fire(monkeypatch, "session-end")
    runs.drain(CARD)
    assert stored() == "asking" and board["cards"][CARD] == "blocked"
    # The hook drops a prompt with no wait card open and nothing queued; a prompt queued behind another event is kept
    runs.enqueue(CARD, "prompt", "the human typed to the agent")
    runs.drain(CARD)  # the blocked run card still asks, and no wait card was open: nothing moves
    assert stored() == "asking" and board["cards"][CARD] == "blocked"
```

The second test is a guard. It passes on this branch, and it must still pass after step 3. It fails if `close_note_wait` moves `asking > working` while the run card is blocked: the conftest guard then reports "stored working but the records read asking".

2. Run `bash scripts/test-engine.sh tests/test_role_waits.py`. The first new test must fail with stored `asking`, read `working`.

3. In `engine/muster/adhoc.py`, in `close_note_wait`, replace:

```python
        if events.status(run["card"]) == "done":  # a role that asked during a revision goes on with it
            events.moved(run["card"], ("asking",), "revising", {"event": event}, ["close_wait"])
        else:
            events.close_wait(directory, event)
```

with:

```python
        status = events.status(run["card"])
        if status == "done":  # a role that asked during a revision goes on with it
            events.moved(run["card"], ("asking",), "revising", {"event": event}, ["close_wait"])
        elif run.get("pipeline") or status != "ready" or not runs.wait_card(directory):
            # A pipeline's answer moves in its own steps (pipeline.answered). A blocked run card (session-end) still
            # asks after this close, and with no wait card open there is nothing the answer ends: no move.
            events.close_wait(directory, event)
        else:  # the human's own words reached the agent, and the run card is ready: the records read working
            events.moved(run["card"], ("asking",), "working", {"event": event}, ["close_wait"])
```

A pipeline keeps the bare close: its `asking > working` move also ends its request (`pipeline.answered`), and this task fixes role runs only. A run card that is not `ready`, or no open wait card, keeps the bare close too, so the stored state stays `asking` while the records still read `asking`. A role run whose stored state is not `asking` gets the effect alone, as before.

4. Run `bash scripts/test-engine.sh tests/test_role_waits.py`. It must pass. Run `engine/.venv/bin/ruff check engine/muster engine/tests`.

5. The design's root cause did not check two other direct wait calls: `conflicts.tell` (`engine/muster/conflicts.py:155-157`) and the `ended` event (`adhoc.py:226`). They act on a finished or done run, not a working one. This task's Verify runs `tests/test_conflicts.py` and `tests/test_runs.py` with the conftest guard on, so a `differs` there fails the Verify. Change neither file for them.

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_role_waits.py tests/test_state_walk.py tests/test_moves_hooks.py tests/test_conflicts.py tests/test_runs.py tests/test_role_runs.py`

## Task 4

**A role run gets its stored state at launch, and recover moves it out of launch-failed**

**Exists because:** a role run is launched with no stored state, so the first flush `adopt`s it with `count` 0 (as seen on run t_d17d8979), but `adopt` exists only for runs that were live at a deploy; and a role run's failed launch then has no `launch-failed` state, so its recover never moves it to `working`. The design states the launch part (its "What happens", steps 1-2); the recover part is needed because, once a role run is stored `launching`, a failed launch is stored `launch-failed`, and a recover that only unblocks would leave it there while the records read `working`.

**Model:** sonnet

**Files:**
- `engine/muster/adhoc.py`: `launch_run` (the `runs.create` call, now line 918, and the `else: run = relaunch(run, text)` branch, now lines 929-931) and `recover` (the lines after `run = relaunch(run, text)`, now lines 1142-1144).
- `engine/tests/test_role_launch_state.py`: new file.

**Interfaces:** uses `states.start` (`engine/muster/states.py:546`), `states.move` and `states.stored`. `launcher.report_failure` (`engine/muster/launcher.py:583-584`) already moves a stored `launching` run to `launch-failed`; with this task it does so for a role run too. `relaunch` saves only `LAUNCH_KEYS` to `run.json`, never `state`, so the stored state is safe across it. A run with no role and no pipeline does not change: `states.check` and `adopt` skip such a run. A role run stored `asking` after `session-end` never reaches the new recover branch: `session-end` blocks its card with kind `needs_input`, and `launcher.recoverable` (`engine/muster/launcher.py:564-571`) refuses any blocked card whose kind is not `capability`. So recover leaves such a run `asking`, and the records still read `asking`.

**Pattern followed:** the pipeline launch in the same function (`states.start` in the `runs.create` call, then `states.move(card, "working")` once `launched` is saved), and the pipeline branch of `recover` (`adhoc.py:1105-1108`: `states.move(card, "working", {"status": "ready"}, ["set_card"])` when stored `launching` or `launch-failed`, else unblock). The tests follow `test_an_unconfirmed_brief_blocks_as_unknown_and_recover_needs_a_person_to_resend` in `engine/tests/test_runs.py`, with the role `launch` helper of `engine/tests/test_role_runs.py`.

**Steps:**

1. Create `engine/tests/test_role_launch_state.py` with this content:

```python
"""A role run is stored from its launch, as a pipeline is (design
docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md): launching, then working once launched is saved, and a
failed launch's recover moves launch-failed to working. adopt stays only for runs that were live at a deploy."""

import pytest

import muster.core as core
import muster.runs as runs
import muster.states as states
from tests.test_role_runs import coder, launch, srt  # noqa: F401 - fixtures
from tests.test_runs import CARD, board, calls, clone, fire, recover, run1  # noqa: F401 - fixtures


def test_a_role_launch_stores_working_from_launching(board, clone, srt):
    run = launch(clone)
    state = states.stored(run["card"])
    assert state["name"] == "working" and state["count"] == 1 and state["next"] is None
    runs.flush()  # adopt finds a stored state and leaves it
    assert states.stored(run["card"])["count"] == 1


def test_a_failed_role_launch_stores_launch_failed_and_recover_moves_it_to_working(board, clone, srt):
    board["world"].prompt = "lost"
    with pytest.raises(core.LaunchError, match="launch failed at prompt"):
        launch(clone)
    assert states.stored("t_wait1")["name"] == "launch-failed"
    assert board["cards"]["t_wait1"] == "blocked"
    board["world"].prompt = "working"
    assert recover("t_wait1", resend=True) == 0
    assert states.stored("t_wait1")["name"] == "working"
    assert board["cards"]["t_wait1"] == "ready" and len(calls(board, "unblock")) == 1


def test_recover_refuses_a_role_run_whose_session_ended_and_it_stays_asking(board, coder, monkeypatch, capsys):
    runs.flush()  # adopt: the coder fixture's run has no stored state yet, so the records give it working
    fire(monkeypatch, "session-end")
    runs.drain(CARD)
    assert states.stored(CARD)["name"] == "asking" and board["cards"][CARD] == "blocked"
    assert recover(CARD, resend=True) == 1  # a needs_input block is a session that ended, not a launch to resume
    assert "only a ready card or one blocked by a launch failure" in capsys.readouterr().err
    assert states.stored(CARD)["name"] == "asking" and board["cards"][CARD] == "blocked"
```

2. Run `bash scripts/test-engine.sh tests/test_role_launch_state.py`. The first two tests must fail (`states.stored` returns `None`). The third test is a guard: it passes now, and it must still pass after step 5.

3. In `engine/muster/adhoc.py`, in `launch_run`, replace:

```python
            runs.create(card, run if steps is None else states.start(card, {**run, "pipeline_state": steps}))
```

with:

```python
            # A role run is stored from its launch, as a pipeline is: adopt is only for a run live at a deploy
            runs.create(card, states.start(card, {**run, "pipeline_state": steps}) if steps is not None
                        else states.start(card, run) if role else run)
```

Keep `run` without a stored state when there is no role: `tests/test_runs.py::test_launch_registers_and_subscribes_before_any_herdr_call` checks the exact `run.json` of a run with no role, and it fails if every run gets a state.

4. In the same function, replace:

```python
            else:
                run = relaunch(run, text)
```

with:

```python
            else:
                run = relaunch(run, text)
                if run.get("launched"):  # stored working only once the records read it, as for a pipeline
                    states.move(card, "working")
```

For a run with no role, `states.move` finds no stored state, runs no effect and returns `None`, so nothing changes for it.

5. In `recover`, replace:

```python
            run = relaunch(run, text)
            if status == "blocked":
                core.kanban("unblock", card)  # once: recover never blocks again (report_failure)
```

with:

```python
            run = relaunch(run, text)
            if (states.stored(card) or {}).get("name") in ("launching", "launch-failed"):
                states.move(card, "working", {"status": "ready"}, ["set_card"])
            elif status == "blocked":
                core.kanban("unblock", card)  # once: recover never blocks again (report_failure)
```

The `set_card` effect with `"status": "ready"` unblocks a blocked card once, so the card is unblocked once, as before. A stored `asking` is not in the first branch on purpose: recover reaches this line only for a `ready` card or a `capability` block, and a role run's `asking` comes from a wait card (card `ready`, the wait card still open, so the records still read `asking`) or from `session-end` (refused by `launcher.recoverable`; the third test checks it).

6. Run `bash scripts/test-engine.sh tests/test_role_launch_state.py`. It must pass. Run `engine/.venv/bin/ruff check engine/muster engine/tests`.

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_role_launch_state.py tests/test_role_runs.py tests/test_runs.py tests/test_stored_state.py tests/test_states.py tests/test_status.py tests/test_move.py`

## Not in this plan

- No new `MOVES` row and no new state. The design says to add none; every move used here already has a row and a walk in `engine/tests/test_state_walk.py`.
- The design's script ("How to see the failure") is not added to the repository: it needs two test files that the repository does not have. `engine/tests/test_role_waits.py` holds the same three checks (idle page, question, answer) and more, so it is the repo-local proof.
