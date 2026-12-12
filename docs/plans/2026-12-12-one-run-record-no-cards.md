# Plan: the run card of a Sandboxed run is not read (pull request 2 of 3, part 1)

**Goal:** after this pull request no code reads the run card of a Sandboxed run to decide something. The state of the run is the stored state in `run.json`. A block (who must act, and why) is `run.json` `"blocked"`. The state check tests that the records fit the stored state (the human's answer of 2026-12-12 to point 6 of the design). A hand archive is the command `muster archive <run>`. `muster status --json` and `muster decisions list --json` build a run's rows from `run.json`, and `decisions list` prints `problems`. `cleanup.py` loses its issue-worktree part. Cards are still written, so this pull request can be backed out. The other cards (wait, review, cleanup warning, Activate, the cue card of an intake record) are part 2, with its own plan: the design's pull request 2 ships in two parts because one part is as large as a reviewer can check.

**Design:** `docs/decisions/2026-12-12-one-run-record-no-cards.md`

**Branch:** `feat/one-run-record-no-cards-2`

**Verify the whole feature:** `bash scripts/test-engine.sh -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js home/*.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

**Before this ships:** each live Sandboxed run must have a stored state: this pull request serves no Sandboxed run without one (it gets the run problem `unread`). The human's machine has none without (checked 2026-12-12: every run folder with a `role` or a pipeline either has a stored state or is retired). A live run whose card is blocked or archived at the change is carried over by Task 3 (one read of its card, once). No worktree of an old issue run may still need cleanup: Task 7 deletes that part (checked 2026-12-12: `git worktree list` in the human's checkout shows `main` and five `feat/` branches, no issue branch).

**Patterns and records followed:** `docs/decisions/2026-12-10-one-stored-run-state.md` (the stored state, `states.move` its one writer, effects that read first); `docs/decisions/2026-12-07-one-run-state.md` (the table `STATES`, the walks); the memory "state rules need a walk before merge": `engine/tests/test_state_walk.py`, `test_crash_walk.py`, `test_move_crash_walk.py`, `test_fail_forever_walk.py`, `test_github_walk.py` and `test_track_walk.py` drive every move through the real code, and each task keeps them passing. The run problem follows `states.problem` and `states.clear` (`engine/muster/states.py`). The guard file follows `engine/tests/test_gone.py`. `docs/learnings.md` ("muster:" sections): a hook never fails the agent; a state check never stops a flush. Tasks are in dependency order: each one leaves the suite green.

## Task 1
**Each Sandboxed run of a test has a stored state**

**Exists because:** 104 tests build a Sandboxed run by hand with no stored state, and after Task 2 the engine serves no such run; the tests must first say which state their run is in.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/tests/stored.py` (new), `engine/tests/test_no_card_read.py` (new), `engine/tests/conftest.py`, and the test files named in step 3. No file under `engine/muster/` changes.

**Interfaces:** gives `tests/stored.py` `put(card, name)` and the guard file with its helpers `has` and `source`, used by every later task.

**Steps, test first:**

1. Make the guard file `engine/tests/test_no_card_read.py` and run it: it fails.

```python
"""No code reads the run card of a Sandboxed run (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 2)."""
import importlib
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # engine/


def has(module, *names):
    """The names that the module muster.<module> still has."""
    mod = importlib.import_module(f"muster.{module}")
    return [name for name in names if hasattr(mod, name)]


def source(module, name=None):
    """The source of muster.<module>, or of one function of it."""
    mod = importlib.import_module(f"muster.{module}")
    return inspect.getsource(getattr(mod, name) if name else mod)


def test_a_test_must_store_its_runs_state():
    from tests import stored

    assert callable(stored.put)
    assert "stateless" in (ROOT / "tests" / "conftest.py").read_text()
```

   Then make `engine/tests/stored.py`:

```python
"""A run's stored state, written by hand for a test. In the engine only states.move writes the name."""
import time

from muster import states


def put(card, name):
    """Store the state name for the test's run, as a run that reached this state before the test began."""
    old = states.stored(card) or {}
    states.write_state(card, name=name, since=old.get("since", time.time()), count=old.get("count", 0), next=None)
```

2. In `engine/tests/conftest.py`, in the fixture `state_problems`: add a list `stateless = []` beside `differs = []`. At the top of the inner function `see(card)`, before its first line, add:

```python
            try:
                record = runs.load(card)
            except (OSError, ValueError):
                record = {}
            if ((record.get("role") or record.get("pipeline")) and not (record.get("retired") or {}).get("archived")
                    and not isinstance(record.get("state"), dict)):
                stateless.append(card)
```

   After the `yield told`, before the check of `looks`, add:

```python
    if stateless and request.node.nodeid not in NO_STATE:
        pytest.fail(f"{request.node.nodeid}: the Sandboxed run {stateless[0]} has no stored state; give its fixture one "
                    "with tests/stored.py put(card, name)")
```

   and, beside `NO_LOOK`, the table `NO_STATE = {}` with this comment above it: `# tests (node id -> why) whose run has no stored state on purpose: a test of states.adopt, or of a run from before stored states. Task 2 of the plan removes them.` Run `bash scripts/test-engine.sh tests/test_runs.py -q`: about 51 tests fail with the new message.
3. Give each failing test's run a stored state. These files have such tests (the count is of tests that failed in a trial run of the whole suite): `tests/test_runs.py` (51), `tests/test_blocked_request.py` (17), `tests/test_role_runs.py` (13), `tests/test_revision_retry.py` (12), `tests/test_blocked_revision.py` (3), `tests/test_orchestrator_merge.py` (2), `tests/test_review_end.py` (2), `tests/test_pipeline_branch.py` (1), `tests/test_pipeline_bug.py` (1), `tests/test_pipeline_loop.py` (1), `tests/test_status.py` (1). Most use one fixture: `run1` in `tests/test_runs.py` writes the dict `RUN` (a launched coder run) and sets the card to `ready`. How to choose the name:
   - The look in `conftest.py` already fails a test whose stored name differs from the name the records read (`differs`, "stored X but the records read Y"). So the right name is the one the records read. For a fixture: a run with `"launched": True` and a card at `ready` is `working`; with `launched` false it is `launching`; a card set to `done` with no build request is `finished`; after a send-back that reached the agent it is `revising`.
   - In a fixture, write the state in the record itself, as `states.start` does: `"state": {"name": "working", "since": time.time(), "count": 0, "next": None}`. For `RUN` in `tests/test_runs.py`, do not change the constant (tests compare with it): in `run1`, save `{**RUN, "state": {...}}`.
   - Where a test moves the card by hand in its body (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`, `core.kanban("archive", ...)`) and the look then says "stored X but the records read Y", add `stored.put(CARD, "<Y>")` on the next line. For a card archived by hand add nothing: the engine sees a hand archive itself (`states.outside`).
   - With a stored state the engine records its moves for this run, so `states.move` can refuse a move the table `states.MOVES` does not list. When a test then fails with a run problem `refused`, its starting name is wrong for what the test does: choose the name the run has at that point in a real run. If no name makes the test pass without a change to an assert on behaviour, stop and report the test.
   - A test that asserts that its run has no stored state, a test of `states.adopt`, or a test of a record from before stored states (it says so in its name or docstring): do not change it. List its node id in `NO_STATE` with the reason.
4. Run each file of step 3 until it passes. Then run `bash scripts/test-engine.sh -q` once (about 7 minutes): no other test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_runs.py tests/test_blocked_request.py tests/test_role_runs.py tests/test_revision_retry.py tests/test_blocked_revision.py tests/test_review_end.py -q && (cd engine && uv run ruff check muster tests)`

## Task 2
**The check tests that the records fit the stored state**

**Exists because:** with the `card` fact gone, 30 pairs of rows of `STATES` fit the same records, so the records can no longer name a state; the human chose (2026-12-12) that the stored state is the truth and the check tests the fit.

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/states.py`, `engine/muster/status.py`, `engine/muster/runs.py`, `engine/muster/adhoc.py` (only `recover`'s `--state` part), `engine/muster/pipeline.py` (only `repair`), `engine/muster/gateway.py` (parameters only), `engine/muster/cli.py` (one help text), `engine/tests/conftest.py`, `engine/tests/state_known.py`, `engine/tests/test_no_card_read.py`, `docs/decisions/2026-12-12-one-run-record-no-cards.md` (one paragraph), and the tests named in step 9.

**Interfaces:** gives `states.name_of(card)`, `states.fits(state, facts)`, `states.placed(state, facts, age=0.0)`, `states.check(card, now, requests=None, confirm=True)` (no `board` parameter; its first value is the stored name), `states.read(card, requests=None)`, `states.settle(card)`. `states.name`, `states.truth`, `states.adopt` and `pipeline.repair` are deleted. `states.outside(card, cards)` and `states.board()` keep their shape (Task 6 changes them).

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and run it: the new tests fail.

```python
def test_the_state_table_has_no_card_fact():
    from muster import states

    assert "card" not in states.FACTS and "card" not in states.WORDS
    assert all("card" not in mix for state in states.STATES for mix in state["when"])
    assert has("states", "name", "truth", "adopt", "HELD") == []
    assert has("pipeline", "repair") == []
    assert "board" not in inspect.signature(states.check).parameters
    assert "board" not in inspect.signature(states.read).parameters
    assert "NO_STATE" not in (ROOT / "tests" / "conftest.py").read_text()


def test_the_stored_state_must_fit_the_records():
    from muster import states

    working = {"kind": "R", "launched": "yes", "step": "none", "ask": "no", "build": "none", "revising": "no",
               "change": "none", "review": "none"}
    assert states.fits("working", working)
    assert states.fits("gone", working)  # gone asks nothing of the records
    assert not states.fits("recommended", working)  # recommended needs a build request
    assert not states.fits("working", {**working, "step": "a step no table knows"})
    assert not states.fits("no such state", working)
    assert states.placed("working", working, 0) == ("session", None)
    assert states.placed("working", working, 900) == ("session", "stuck")
    assert states.placed("recommended", working, 0) == ("human", "differs")
    assert states.placed("gone", working, 10 ** 9) == (None, None)  # an end state is not compared
    assert states.placed("no such state", working, 0) == (None, None)
```

2. `states.py`, the table. Delete the line `"card": (...)` of `FACTS`, the entry `"card": "run card"` of `WORDS`, and the constant `HELD`. In `STATES`, delete the entry `"card": ...` from every mix of every row (the dicts after the row's limit); a comment that only explains a card value goes with it. The row of `gone` becomes `row("gone", None, None, {})`: an empty mix fits any records. Change no other key, no row name, no actor and no limit. In the module docstring, the sentence that starts "name() reads the state" becomes: "check() tests that the records fit the stored state's row; a difference is a run problem (differs)."
3. `states.py`, the functions. Delete `name` and `truth`. Add after `limit`:

```python
def name_of(card):
    """The name of the run's stored state, or None: no run.json, no stored state, or a state nobody could name."""
    return (stored(card) or {}).get("name")


def fits(state, facts):
    """Whether the records fit the stored state: each fact has a value FACTS knows, and one mix of the state's row
    allows them all. A name no row has fits nothing."""
    row_ = next((s for s in STATES if s["name"] == state), None)
    return (row_ is not None and all(facts.get(k) in FACTS[k] for k in FACTS)
            and any(all(facts[k] in v for k, v in mix.items()) for mix in row_["when"]))


def placed(state, facts, age=0.0):
    """(who acts next, problem) for a stored state name, the facts of its records, and the seconds since the records
    last changed. problem: None, "differs" (the records do not fit the state's row) or "stuck" (the row's limit
    passed). An end state is not compared, as its records are cleaned up, and a name no row has is not judged: both
    give (None, None)."""
    row_ = next((s for s in STATES if s["name"] == state), None)
    if row_ is None or row_["actor"] is None:
        return None, None
    if not fits(state, facts):
        return row_["actor"], "differs"
    most = limit(row_, facts)
    return row_["actor"], "stuck" if most is not None and age >= most else None
```

   `said` becomes:

```python
def said(state, problem, facts, age):
    """The problem as one line a person reads."""
    if problem == "stuck":
        return f"{state} for {int(age // 60)} min with nobody to act"
    return f"The records do not fit {state}: " + ", ".join(f"{WORDS[k]} {facts.get(k)}" for k in FACTS)
```

   In `facts`: the first line becomes `run, pj = rec["run"] or {}, rec["pipeline"]`; delete the six lines that set `card_fact` (from `if card is None:` to the `card_fact = card.get("status")` under the `else:`); delete `"card": card_fact,` from the dict; the docstring says "The eight facts". In `read`: the signature is `read(card, requests=None)`, the returned dict loses its key `"card"`, and the docstring loses "the run card from board,".
4. `states.py`, `check`. Replace the whole function with:

```python
def check(card, now, requests=None, confirm=True):
    """(state, who acts next, problem, facts, age) for one Sandboxed run, or None for a run this check does not cover:
    one with Full access, or one cleanup retired. state is the stored name: None for a run with no stored state, and
    then nobody acts and no problem is told here (the flush tells unread). problem: None, "differs" (the records do not
    fit the stored state's row, the state was stored SETTLE s ago or more, no move is cut off and no hook event
    waits), "stuck" (the state's limit passed), "orphan" (a pipeline.json with no run.json) or "open-agent" (the run is
    gone and an agent still works). confirm=False reads no multiplexer: a stuck session is then not confirmed, and an
    open agent is not looked for."""
    from . import runs  # lazy: runs.flush calls this module

    try:
        run = json.loads((runs.run_dir(card) / "run.json").read_text())
    except FileNotFoundError:
        run = None
    if run is not None and (not (run.get("pipeline") or run.get("role")) or (run.get("retired") or {}).get("archived")):
        return None
    rec = read(card, requests)
    age = now - rec["changed"]
    if rec["run"] is None:
        if not (runs.run_dir(card) / "pipeline.json").is_file():  # left by the old code (#380)
            return None
        return None, None, "orphan" if age >= SETTLE else None, {}, age
    found = facts(rec)
    whole = stored(card) or {}
    state = whole.get("name")
    actor, problem = placed(state, found, age)
    if found["kind"] in ("C", "D"):  # their rows are in the table; their check is issue #387
        problem = None
    elif state == "gone":
        if confirm:
            told_ = key(card, state, "open-agent") in told(card)  # a told row never waits for the age again: no flap
            if (age >= SETTLE or told_) and live(rec["run"], rec["pipeline"], told_):  # unknown keeps a told row
                problem = "open-agent"
    elif problem == "differs":
        # told only when it lasts: a move's writes land one by one, and a hook's event that waits is ahead of the state
        if now - (whole.get("since") or 0) < SETTLE or whole.get("next") is not None or runs.pending(card):
            problem = None
    elif problem == "stuck" and actor == "session":
        if confirm and key(card, state, problem) not in told(card) and live(rec["run"], rec["pipeline"], True):
            problem = None  # an agent works, or the multiplexer could not say: unknown is never stuck
    return state, actor, problem, found, age
```

   The gate of `differs` is the time since the state was stored (`since`), as `settle` had it, not the age of the records: an agent's heartbeat keeps the records young for as long as it works.
5. `states.py`, the telling.
   - `notify`: the entry `"illegal"` of its dict becomes `"differs": (f"{who}: the run's records do not fit its stored state", f"Stored {state}, and the records do not fit it. Nothing will move this run. Name its state with \`{config.muster_name()} recover {card} --state <name>\`, or archive the run."),` (add `config` to the function's lazy import). This text names no fact, so one difference keeps one row. The line `if problem in ("orphan", "open-agent"):` becomes `if problem in ("orphan", "open-agent", "differs"):`: a difference is a run problem that status shows.
   - `sweep`: delete `cards = board()`; the call is `check(directory.name, now, requests)`; the loop `for kind in ("orphan", "open-agent"):` becomes `for kind in ("orphan", "open-agent", "differs"):`, so a row ends when the records fit again (this also ends a row the old `settle` wrote, "stored X, read Y"). Its docstring's second sentence names "orphan, open-agent, differs or quiet".
   - `settle`: the signature is `settle(card)`. Delete its last part: the comment `# a name no row has is not an end: ...`, the `if state["next"] is not None or ...: return` under it, and every line from `if runs.pending(card):` to `clear(card, "differs")` (the compare is the sweep's now). The `except launcher.LaunchFailure: return` stays. Its docstring loses the sentence "Compares the stored name ..." and "cards: board(), read once per flush.".
   - `outside`: its line `queued = state["name"] == "merging" and facts(read(card, cards))["build"] == "queued"` calls `read(card)`. Nothing else in `outside` changes in this task.
   - Delete `adopt`. The comment beside `SETTLE` says "s a stored state must be old before a difference is told: taps and hooks write between a flush's reads".
6. `pipeline.py`: delete `repair` (only `adopt` called it). `runs.py`, `flush`: delete the four lines of the `try: states.adopt(card)` block. After the line `continue  # a record of the old builder ...` add:

```python
                if states.name_of(card) is None:  # no stored state: a run from before stored states, or one nobody could name
                    if not load(card).get("retired"):
                        with contextlib.suppress(launcher.LaunchFailure):  # a busy lock: the next flush tells it
                            states.problem(card, "unread", f"no stored state: name it with `{config.muster_name()} recover "
                                                           f"{card} --state <name>`, or archive the run")
                    continue
```

   and the call `states.settle(card, board())` becomes `states.settle(card)`. The line `board = functools.cache(states.board)` stays: `states.outside` still takes `board()`. Nothing else is done for such a run: its hook events stay in its outbox until a person names its state or archives it. No run that `adhoc.launch_run` made is in this case (`states.start` gives each one its first state).
7. `adhoc.py`, `recover`, the block `if state is not None:`. The rule is now: the human may name the state of a run that has no stored name, or whose records do not fit its stored name; the name must be a row's name other than `gone`; no move may be cut off; and the records must fit the name. Replace the lines from `names = ...` to the old `states.write_state(card, name=state, since=time.time(), next=None)` (that line too) with:

```python
                names = [s["name"] for s in states.STATES if s["name"] != "gone"]
                now_ = states.stored(card)
                got = states.check(card, time.time(), None, confirm=False)
                if now_ is not None and now_.get("next") is not None:
                    print(f"muster recover: {card}: a move to {now_['next']['to']} is cut off; run muster recover {card} "
                          "first, or archive the run")
                    return 1
                has_name = (now_ or {}).get("name")
                if state not in names or not got or not states.fits(state, got[3]) or (
                        has_name is not None and states.fits(has_name, got[3])):
                    print(f"muster recover: {card}: --state {state} refused: stored {has_name}; a run takes a new state "
                          "only when its records do not fit the stored one, and only a state they fit")
                    return 1
                states.write_state(card, name=state, since=time.time(), count=(now_ or {}).get("count", 0), next=None)
```

   The lines after it (`states.clear(card, "differs")`, `states.clear(card, "unread")`, the print and `return 0`) stay. In `recover`'s docstring, the sentence about `state` becomes: "state: the stored state the human names for a run that has none, or whose records do not fit the stored one; the run's block (run.json blocked) is not changed." In `cli.py` the help of `--state` becomes `"name the stored state of a run that has none, or whose records do not fit it"`.
8. The callers. `status.py`: `entry` loses its parameter `board`; its two lines `got = states.check(card, board, now, requests, confirm=False)` and `read_got, got = got, states.truth(card, got)` become the one line `got = states.check(card, now, requests, confirm=False)`; the lines that set `shown` and `problem` become:

```python
            # what the sweep told: a difference, or a stuck state whose actor is not a session
            shown = got and (got[2] == "differs" or got[2] == "stuck" and got[1] != "session")
            if shown and states.key(card, got[0], got[2]) in states.told(card):  # a session's agent is not asked here
                problem = states.said(got[0], got[2], got[3], got[4])
```

   In `snapshot`, `board, requests = {c["id"]: c for c in live}, states.grouped()` becomes `requests = states.grouped()` and the call of `entry` loses `board`. `gateway.py`: in `progress_pass`, `table()` returns only `states.grouped()` and `board` goes (on a failure `requests = None`); `show_progress(run_card, waits, requests=None)` calls `states.check(run_card, now, requests, False)` when `requests is not None`, and `unread` is `requests is None`. Change nothing else there.
9. The tests.
   - `conftest.py`, `state_problems`. The inner `see` keeps the lines Task 1 added at its top; the rest of its body (from `if (states.stored(card) or {}).get("next"):` to `last[card] = now`) is replaced by:

```python
            if (states.stored(card) or {}).get("next"):
                return  # a move cut off: its records are half written until the next flush finishes it
            got = states.check(card, time.time(), None, confirm=False)
            if got is None or not got[3] or got[0] is None or got[3].get("kind") in ("C", "D"):
                return  # not covered, an orphan, no stored state, or issue #387
            if not runs.pending(card) and states.placed(got[0], got[3])[1] == "differs":
                differs.append((card, got[0], got[3]))  # placed() directly: SETTLE must not hide it
```

     Delete the classes `Unknown` and `Known`, the dict `last` and the list `bad_moves`. The docstring of `look` says "real, then a look at each card cards(*args) names: records that do not fit the stored state are kept for the check after the test." After the `yield told`, the checks of `looks` and `errors` stay, the check of `stateless` loses its `NO_STATE` test, and everything from `# MOVES_KNOWN (a move the engine makes ...` to the end of the fixture is replaced by:

```python
    from tests import state_known

    nodeid = request.node.nodeid
    differs += [(t[0], t[1], t[3]) for t in told if t[2] == "differs"]  # what the sweep told
    if nodeid in state_known.DIFFERS_ARTIFICIAL:
        if not differs:
            pytest.fail(f"{nodeid} no longer differs: remove it from tests/state_known.py")
    elif differs:
        c, s, f = differs[0]
        pytest.fail(f"{nodeid}: stored {s} but the records do not fit it, card {c}, facts {f}: a step changed the "
                    "records with no states.move; add the move in the step")
    orphans = [t for t in told if t[2] == "orphan"]
    if orphans and nodeid not in state_known.ARTIFICIAL:
        pytest.fail(f"{nodeid} ends with a pipeline.json and no run.json, card {orphans[0][0]}: add this test to "
                    "ARTIFICIAL with the reason (tests/state_known.py)")
```

     (`states.move` refuses a move the table does not list and records a run problem, so the look keeps no list of moves.) The table `NO_STATE` goes with each test in it: `tests/test_move.py::test_adopt_stores_the_read_state_or_none_with_a_problem`, `tests/test_pipeline_branch.py::test_an_old_run_cut_after_the_block_is_finished_when_adopted` and `tests/test_pipeline_branch.py::test_an_old_run_cut_between_complete_and_the_save_is_finished_when_adopted` are deleted, with the helper `old_run` of that file if nothing else calls it; for any other test in `NO_STATE`, stop and report.
   - `tests/state_known.py`: delete `KNOWN`, `MOVES_ARTIFICIAL`, `MOVES_KNOWN` and `legal_move`; keep `ARTIFICIAL` and `DIFFERS_ARTIFICIAL`, and make the docstring true. A test listed in `DIFFERS_ARTIFICIAL` that no longer differs loses its line (the fixture tells you).
   - Tests of `states.name`. `states.name(facts, age)` gave `(state, actor, problem)` from the facts alone; `states.placed(state, facts, age)` gives `(actor, problem)` for a state the test names. Each call changes like this: `states.name(f, age) == ("working", "session", "stuck")` becomes `states.placed("working", f, age) == ("session", "stuck")`; `states.name(f, age)[2] is None` becomes `states.placed(<the state the test is in>, f, age)[1] is None`; `states.name(f, 0)[0] == "x"` (the records read x) becomes `states.fits("x", f)`; an assert that a mix is illegal (`states.name(f, 0)[2] == "illegal"`) becomes `not states.fits(<the state the test stores>, f)`, and it is deleted when the mix was illegal only by its `card` value (as `tests/test_states.py::test_card_facts` is). The calls are in `tests/test_states.py`, `tests/test_quiet_run.py` (about line 47), `tests/test_state_walk.py` (about lines 654, 677, 1358, 1359), `tests/test_github_walk.py` (about lines 258, 267), `tests/test_moves_pipeline.py` (about line 32) and `tests/test_outside.py` (about lines 37, 50, 136, 197): `rg -n 'states\.name\(' engine/tests` lists them all. A fact dict written by hand in a test (`WORKING`, `FINISHED` in `tests/test_states.py`) loses its `"card"` key.
   - Tests of the deleted compare. `tests/test_move.py::test_a_difference_is_told_only_when_it_lasts` and `::test_settle_tells_a_difference_and_clears_it_when_the_records_agree` drive `states.sweep()` in place of `states.settle`, make the difference with a fact that is not the card (the stored name `recommended` on a run with no build request), and find the run problem of kind `differs` in `run.json` `"problems"`; the first one also asserts that a heartbeat (`progress.touch(card, "beat")`) just before the sweep does not hide a difference whose state was stored `SETTLE` seconds ago (set `states.SETTLE` and the stored `since` by hand). A test in `tests/test_states.py` of an "illegal" mix told by the sweep asserts the same run problem. `tests/test_stored_state.py::test_recover_state_takes_only_the_read_name` becomes a test of the new rule: refused while the records fit the stored name; taken when they do not and fit the new one.
   - Add to `tests/test_stored_state.py`: a flush of a Sandboxed run whose `run.json` has no `"state"` records one run problem of kind `unread` and does no other work for the run (an event queued with `runs.enqueue` is still pending after the flush), and records nothing for a run with `"retired"`; `recover --state working` then stores `working` and clears the problem; `recover --state recommended` on that run is refused (the records do not fit); `recover --state gone` is refused.
   - The walks. In `tests/test_state_walk.py` the helpers `at`, `state_of` and `facts_in` read a name from the records with `states.facts(states.read(card, states.board()))`. They now read `states.name_of(card)` and, in the same helper, assert `states.placed(name, states.facts(states.read(card)))[1] != "differs"`: each walk still proves that the records follow the move. The same for `whole` in `tests/test_crash_walk.py`, `tests/test_github_walk.py` (about line 257) and `tests/test_move_crash_walk.py` (about line 79). Every other call of `states.check`, `states.read` or `states.settle` in `engine/tests` loses its board argument (`rg -n 'states\.(check|read|settle)\(' engine/tests`); `tests/test_fail_forever_walk.py` (about line 316) keeps its compare with `"gone"`, which is now the stored name.
10. In `docs/decisions/2026-12-12-one-run-record-no-cards.md`, at the end of point 6, add: "The human's answer of 2026-12-12: with the `card` fact gone, 30 pairs of rows fit the same records, so the records no longer name a state. The stored state is the truth, and each row says what must be true of the other facts in that state. The check (`states.check`) tests that the records fit the row of the stored state and tells the run problem `differs` when they do not. `states.adopt` goes, because no record can name a first state: a Sandboxed run with no stored state gets the run problem `unread`, and `muster recover <run> --state <name>` names its state." Run `bash hooks/glossary.test.sh docs/decisions/2026-12-12-one-run-record-no-cards.md`.
11. Run `bash scripts/test-engine.sh -q` once (about 7 minutes): no test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_states.py tests/test_move.py tests/test_stored_state.py tests/test_quiet_run.py -q && (cd engine && uv run ruff check muster tests)`

## Task 3
**`run.json` holds the block, and `states.standing` says how a run stands**

**Exists because:** the engine asks the run card four things (is the run at work, did its work end, is it blocked, is it archived); the stored state answers three of them, and the block (its kind and its text) is on the card only.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/states.py`, `engine/muster/effects.py`, `engine/muster/runs.py` (a five-line block in `flush`), `engine/tests/conftest.py` (one check), `engine/tests/stored.py`, `engine/tests/test_standing.py` (new), `engine/tests/test_no_card_read.py`, `engine/tests/test_moves_pipeline.py`.

**Interfaces:** takes `states.name_of` (Task 2). Gives `states.standing(card)`, `states.standing_of(name, blocked, step, revising)`, `states.block(card, why)`, `states.blocked(card)`, `states.carry(card)`; `run.json` `"blocked"` (`{"kind", "text"}` or absent) and `"carried"` (true once the run's card was read for the last time); `tests/stored.py` `block(card, kind, text)`. Tasks 4 to 7 read `states.standing`.

**What standing means.** It is a view of the stored state, with no storage of its own: `"gone"` (the run ended for good; its card was archived), `"blocked"` (`run.json` `"blocked"` is set: a person must act before the run goes on, or work was skipped; its card was blocked), `"active"` (the run's own steps go on; its card was ready), `"ended"` (its steps ended and its pull request stands; its card was done), or `None` (not a Sandboxed run with a stored state).

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py`, and make `engine/tests/test_standing.py`. Both fail.

```python
def test_standing_and_the_block_exist():
    assert has("states", "standing", "standing_of", "block", "blocked", "carry") == [
        "standing", "standing_of", "block", "blocked", "carry"]
    assert "states.block(" in source("effects", "set_card")
```

```python
"""states.standing gives what the run card's status gave, for every mix the old table allowed
(docs/decisions/2026-12-12-one-run-record-no-cards.md, point 5)."""
import itertools

import pytest

from muster import states

HELD = ("done", "blocked")
AFTER = ("none", "finished")
# (stored name, the card values the table had for it, the pipeline steps and the revising values of that mix)
OLD = [
    ("gone", ("archived",), states.FACTS["step"], ("yes", "no")),
    ("launching", ("ready",), ("none", "work"), ("no",)),
    ("launch-failed", ("blocked-capability",), ("none", "work"), ("yes", "no")),
    ("working", ("ready",), ("none", "work"), ("no",)),
    ("asking", ("ready",), ("none", "work"), ("no",)),  # a question while the run is at work
    ("asking", ("blocked",), ("none",), ("yes", "no")),  # a role run whose session ended
    ("asking", ("done",), AFTER, ("yes",)),  # a role that asked during a revision
    ("stopped", ("blocked",), ("stopped",), ("yes", "no")),
    ("dismissed", ("done",), ("left",), ("yes", "no")),
    ("deciding-merge", ("ready",), ("build",), ("yes", "no")),
    ("finished", ("done",), AFTER, ("no",)),
    ("finished-skipped", ("blocked",), ("finished",), ("yes", "no")),
    ("recommended", HELD, AFTER, ("yes", "no")),
    ("revising", ("done",), AFTER, ("yes",)),
    ("merging", HELD, AFTER, ("yes", "no")),
    ("merging", ("ready",), ("build",), ("yes", "no")),
    ("merged", HELD, AFTER, ("yes", "no")),
    ("merged", ("blocked",), ("stopped",), ("yes", "no")),
    ("not-released", HELD, AFTER, ("yes", "no")),
    ("releasing", HELD, AFTER, ("yes", "no")),
    ("live", HELD, AFTER, ("yes", "no")),
    ("not-live", HELD, AFTER, ("yes", "no")),
]
WAS = {"archived": "gone", "ready": "active", "done": "ended", "blocked": "blocked", "blocked-capability": "blocked"}
CASES = [(name, card, step, revising) for name, cards, steps, revisings in OLD
         for card, step, revising in itertools.product(cards, steps, revisings)]


@pytest.mark.parametrize("name,card,step,revising", CASES)
def test_standing_is_what_the_card_said(name, card, step, revising):
    blocked = {"kind": "needs_input", "text": "why"} if card.startswith("blocked") else None
    assert states.standing_of(name, blocked, step, revising == "yes") == WAS[card]


def test_every_state_is_in_the_old_table():
    assert {s["name"] for s in states.STATES} - {"recorded"} == {row[0] for row in OLD}  # recorded has no mix (#385)


def test_no_stored_name_stands_nowhere():
    assert states.standing_of(None, None, "none", False) is None
```

   The row `("asking", ("ready",), ("none", "work"), ("no",))` leaves out `revising` yes on purpose: no send-back reaches an agent before a build request exists, and the old row asked for no build request.
2. In `states.py`, after `fits`, add:

```python
ACTIVE = ("launching", "working", "deciding-merge")  # the run's own steps go on


def standing_of(name, blocked, step, revising):
    """standing() for a stored name, the run's block (run.json "blocked"), its pipeline step and whether a revision is
    due."""
    if name is None:
        return None
    if name == "gone":
        return "gone"
    if blocked:
        return "blocked"
    if name in ACTIVE or name == "merging" and step == "build" or name == "asking" and not revising:
        return "active"
    return "ended"


def standing(card):
    """How a Sandboxed run stands, read from its record alone: "gone" (ended for good), "blocked" (run.json "blocked"
    is set: a person must act before the run goes on, or work was skipped), "active" (its own steps go on), "ended"
    (its steps ended and its pull request stands), or None (no Sandboxed run with a stored state). A view of the stored
    state: nothing stores it. It answers what the run card's status answered (design
    docs/decisions/2026-12-12-one-run-record-no-cards.md, point 5)."""
    from . import pipeline, progress, runs, sendback  # lazy: see told_path

    try:
        run = runs.load(card)
    except (OSError, ValueError):
        return None
    if not (run.get("role") or run.get("pipeline")):
        return None
    if (run.get("retired") or {}).get("archived"):
        return "gone"
    state = run.get("state")
    name = state.get("name") if isinstance(state, dict) else None
    step = pipeline.load(card)["step"] if name == "merging" and pipeline.exists(card) else None
    revising = name == "asking" and sendback.state(progress.mtimes(card)) is not None
    return standing_of(name, run.get("blocked"), step, revising)


def block(card, why):
    """Set run.json "blocked" to why ({"kind", "text"}: a person must act, and what the run's row says), or clear it
    (None). Nothing for a card with no run.json. standing() reads it, and status builds its blocked list from it."""
    from . import runs  # lazy: see told_path

    if not (runs.run_dir(card) / "run.json").is_file():
        return
    with lock(card):
        if (runs.load(card).get("blocked") or None) != why:
            runs.save_key(card, "blocked", why)


def blocked(card):
    """The run's block, run.json "blocked" ({"kind", "text"}), or None."""
    from . import runs  # lazy: see told_path

    try:
        return runs.load(card).get("blocked") or None
    except (OSError, ValueError):
        return None
```

   `track.is_ours` is not asked here: a Full access record (`"kind": track.KIND`) has no `role` and no `pipeline`.
3. `effects.py`, `set_card`. The effect keeps the block in step with the card it writes. Its first lines become (add `states` to the lazy import; the rest of the function is unchanged):

```python
    status = args["status"]
    if states.name_of(card) is not None:  # the block follows the card: set from active only, cleared by any other status
        if status != "blocked":
            states.block(card, None)
        elif states.standing(card) == "active":
            states.block(card, {"kind": args.get("kind") or "needs_input", "text": args["text"]})
    now = events.status(card)
```

   (The old first line `status, now = args["status"], events.status(card)` is split in two; this is the one change to it.) The effect runs before the move stores the new name, so `standing` is read from the state the run leaves: a block from `working`, `launching`, `asking` at work or `deciding-merge` is recorded, and a block asked for a run whose card was done changes nothing, as the card ignores it. A replay finds the block set and writes nothing. Add the docstring sentence: "For a run with a stored state it also keeps run.json's blocked: set when it blocks an active run, cleared by every other status. Pull request 3 takes the card writes out of this effect; the block stays its work."
4. `states.py`: the carry, for a run that was live when this code arrived. Add after `block`:

```python
def carry(card):
    """Once for a Sandboxed run that was live when muster stopped reading run cards: a blocked card's kind and last
    comment go into run.json "blocked", and a card that was archived by hand is the move to gone. Then run.json
    "carried" is true and the card is never read again. A board that cannot be read, or a busy lock: the next flush.
    ponytail: one `kanban show` a flush for a run whose card cannot be read; it ends when the card reads or the run is gone."""
    from . import core, launcher, runs  # lazy: see told_path

    try:
        run = runs.load(card)
    except (OSError, ValueError):
        return
    if run.get("carried") or name_of(card) in (None, "gone"):
        return
    try:
        with lock(card):
            shown = json.loads(core.kanban("show", card, "--json"))
            status = shown["task"]["status"]
            if status == "blocked" and not run.get("blocked"):
                said_ = shown.get("comments") or []  # the last comment: what status showed as the reason until now
                block(card, {"kind": launcher.block_kind(card) or "needs_input",
                             "text": said_[-1].get("body") or "" if said_ else ""})
            if status == "archived" and move(card, "gone") is False:
                return  # refused or not finished: not carried yet, the next flush tries again
            runs.save_key(card, "carried", True)
    except (launcher.LaunchFailure, core.CommandError, ValueError, KeyError, TypeError, sqlite3.Error):
        return
```

   (add `import sqlite3` at the top of `states.py`: under Hermes `launcher.block_kind` reads the board database.) In `start`, the returned record gains `"carried": True`: a new run's card is never read. In `runs.py`, `flush`, directly before the `try:` whose body is `states.settle(card)`, add:

```python
                try:  # once: a run live at the change takes its card's block, or its hand archive
                    states.carry(card)
                except Exception as error:  # noqa: BLE001 - the carry never stops a flush
                    log(f"{card} carry: {error}")
```

5. `engine/tests/stored.py`: `put` also marks the run carried, so that no test's flush reads the card for the carry, and add `block`:

```python
from muster import runs, states


def put(card, name):
    """Store the state name for the test's run, as a run that reached this state before the test began."""
    old = states.stored(card) or {}
    states.write_state(card, name=name, since=old.get("since", time.time()), count=old.get("count", 0), next=None)
    with states.lock(card):
        runs.save_key(card, "carried", True)


def block(card, kind="needs_input", text="blocked"):
    """Block the test's run as the set_card effect does (None as kind clears it)."""
    states.block(card, None if kind is None else {"kind": kind, "text": text})
```

   A fixture that writes `"state": {...}` in a record by hand (Task 1) also writes `"carried": True` beside it. Find them with `rg -n '"count": 0, "next": None' engine/tests`.
6. One check in `engine/tests/conftest.py`: a state that means "a person must act" has a block. In `state_problems`, in `see`, after the line that appends to `differs` for `placed`, add:

```python
            if got[0] in ("launch-failed", "stopped", "finished-skipped") and not states.blocked(card):
                differs.append((card, got[0], {"blocked": None}))  # the move to this state must block the run (set_card)
```

   (`stopped` is an end state, so `placed` does not judge it; this check still runs for it.) A fixture that stores one of these three names by hand also blocks the run with `stored.block`.
7. Tests of the new parts, in `tests/test_moves_pipeline.py` (it has the tests of `set_card`; follow `test_set_card_ready_unblocks_only_a_blocked_card`): (a) `set_card` blocked on a run stored `working` sets `run.json` `"blocked"` to the kind and the text, and a second call writes nothing more; (b) `set_card` blocked on a run stored `finished` sets no block; (c) `set_card` with `ready`, `done` and `archived` each clear a block; (d) `set_card` on a card with no `run.json` writes no file. In `tests/test_standing.py`: (e) `standing` of a record with `retired.archived` is `gone`, of a Full access record is `None`, of a run stored `asking` is `ended` only while a revision is due (write the activity file as `tests/test_role_waits.py` `test_a_revising_coders_question_moves_to_asking_and_its_answer_back_to_revising` builds one); (f) `carry` on a run with no `"carried"` whose card is blocked with kind `capability` and a comment sets the block and the mark, and a second call reads no card; (g) `carry` on a run whose card is archived stores `gone` and marks it carried, and when the move is refused (make `states.move` return False) the run is not marked; (h) `carry` with a board that raises `core.CommandError` sets no mark; (i) a run made by `states.start` is carried from the start.
8. Run `bash scripts/test-engine.sh -q` once: no test may fail. A test that counts the calls the board saw and now sees one more `show` has a run with no `"carried"`: give it one (step 5).

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_standing.py tests/test_moves_pipeline.py tests/test_move.py -q && (cd engine && uv run ruff check muster tests)`

## Task 4
**The hook path, the launch and recover read standing, not the run card**

**Exists because:** `adhoc.py`, `events.py` and `launcher.py` read the run card's status at 20 places to decide what a hook event, a flush or a recover does; each must ask the stored state.

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/adhoc.py`, `engine/muster/events.py`, `engine/muster/launcher.py`, `engine/tests/test_no_card_read.py`, and tests of these three modules that set a run card as input.

**Interfaces:** takes `states.standing`, `states.block`, `states.blocked`, `states.name_of` (Tasks 2 and 3) and `tests/stored.py`. Gives `launcher.recoverable(card)`, which now returns `"active"` or `"blocked"`.

**The translation, the same at every place:** the card's `ready` is standing `"active"`, `done` is `"ended"`, `blocked` is `"blocked"`, `archived` is `"gone"`. A place that read a card that could not be found now gets `None` (no Sandboxed run with a stored state). Line numbers below are those of the file before your change.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and see it fail:

```python
def test_the_hook_path_and_recover_read_no_run_card():
    for name in ("end_wait", "close_note_wait", "deliver", "reconcile", "revised", "stall", "answer_blocked"):
        assert "events.status(" not in source("adhoc", name), name
    assert "status(link" not in source("events", "open_wait")
    assert "status(card)" not in source("events", "blocked")
    assert "card_status(" not in source("launcher", "recoverable")
    assert "block_kind(" not in source("launcher", "recoverable") + source("launcher", "report_failure")
    assert "states.standing(" in source("launcher", "report_failure")  # its card read is for an intake record only
```

2. `events.py` (it gets `states` the way `events.moved` does; follow that import).
   - `open_wait`, its first three code lines (about 105-107) become:

```python
    standing = states.standing(link["card"])
    if standing in (None, "gone"):  # ended, its pull request in review: questions still page
        return f"notification: run {link['card']} is {standing or 'not read'}, no wait card"
```

   - `blocked` (about 268): inside the `with contextlib.suppress(Exception):`, `if status(card) == "ready":` becomes `if states.standing(card) == "active":`, and the line before the `core.kanban("block", ...)` call is `states.block(card, {"kind": "needs_input", "text": why})`.
3. `launcher.py`.
   - `recoverable` becomes:

```python
def recoverable(card):
    """How the run stands, if a recover may relaunch it: active, or blocked by a launch failure.
    A needs_input block is a session that ended after its launch, not a launch to resume."""
    standing = states.standing(card)
    kind = (states.blocked(card) or {}).get("kind")
    if standing == "active" or (standing == "blocked" and kind == "capability"):
        return standing
    raise LaunchFailure("refused", f"run {card} is {standing}" + (f" ({kind})" if standing == "blocked" else "")
                        + "; only a run at work or one blocked by a launch failure is recovered")
```

   - `report_failure` becomes:

```python
def report_failure(card, step, error):
    """Tell the human once. A run in launching moves to launch-failed. Another active run is blocked (capability:
    setup trouble). A run already blocked keeps its block with the new text; an ended one gets the comment alone. A
    card with no Sandboxed run (an intake record's) is blocked or commented on as before."""
    text = trouble(step, error)
    standing = states.standing(card)
    if standing is None:  # an intake record's card: part 2 of this change
        try:
            status = card_status(card)
        except (core.CommandError, ValueError, KeyError, TypeError):
            status = "ready"  # unreadable: try the block; hermes itself refuses a card that is not ready
        if status == "ready":
            core.kanban("block", "--kind", "capability", card, text)
        else:
            core.kanban("comment", card, "Recovery failed again. " + text)
    elif states.name_of(card) == "launching":
        states.move(card, "launch-failed", {"status": "blocked", "kind": "capability", "text": text}, ["set_card"])
    elif standing == "active":
        states.block(card, {"kind": "capability", "text": text})
        core.kanban("block", "--kind", "capability", card, text)
    else:
        if standing == "blocked":
            states.block(card, {**(states.blocked(card) or {"kind": "capability"}), "text": "Recovery failed again. " + text})
        core.kanban("comment", card, "Recovery failed again. " + text)
```

   `block_kind` and `card_status` stay: `states.carry`, the intake code and a Full access run use them.
4. `adhoc.py`. Each line is a one-for-one change; read the function first and keep every comment that is still true (a comment that says "run card is done" says "the run has ended").
   - `end_wait` (about 123): `if events.status(card) not in ("done", "archived"):` becomes `if states.standing(card) not in ("ended", "gone"):`.
   - `close_note_wait` (about 189-197): `status = events.status(run["card"])` becomes `standing = states.standing(run["card"])`; `if status == "done":` becomes `if standing == "ended":`; `status != "ready"` becomes `standing != "active"`.
   - `deliver`: in the `if event == "ended":` branch, `if events.status(card) == "done":` becomes `if states.standing(card) == "ended":`. Then `run_card_status = events.status(card)` becomes `standing = states.standing(card)`, and `if run_card_status == "archived":` becomes `if standing in (None, "gone"):` (a run with no stored state is not served). `run_card_status != "done"` becomes `standing != "ended"`. In the `if event == "notification":` branch, `if run.get("pipeline") or run_card_status not in ("ready", "blocked", "done"):` becomes `if run.get("pipeline"):` (after the return above, standing is always one of the three), and its comment keeps only its first sentence. `if run_card_status == "done":` becomes `if standing == "ended":`. Near the end, `if run_card_status == "ready":` becomes `if standing == "active":`.
   - `reconcile` (about 333): `if events.status(card) != "ready":` becomes `if states.standing(card) != "active":`. Its docstring says "Only while the run is active".
   - `revised` (about 427): `events.status(card) != "done"` becomes `states.standing(card) != "ended"`.
   - `stall` (about 471): `if events.status(card) != "done" or ended(run) is not None:` becomes `if states.standing(card) != "ended" or ended(run) is not None:`.
   - `answer_blocked` (about 701): `"revising" if events.status(card) == "done" else "working"` becomes `"revising" if states.standing(card) == "ended" else "working"` (the run is stored `asking` there, and an asking run stands ended only while a revision is due).
   - `branch_holder` becomes:

```python
def branch_holder(repo, branch):
    """The id of a run that holds this branch and has not ended for good; or None. A Sandboxed run: its stored state
    is not gone. A Full access run: its card is not archived (pull request 3 ends that card)."""
    for file in sorted(runs.runs_dir().glob("*/run.json")):
        try:
            run = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if (str(run.get("repo", "")).lower(), run.get("branch")) != (repo.lower(), branch):
            continue
        if track.is_ours(run):
            held = launcher.card_status(file.parent.name) != "archived"
        else:  # a record with no role and no pipeline is the old builder's: no such run is live
            held = bool(run.get("role") or run.get("pipeline")) and states.standing(file.parent.name) != "gone"
        if held:
            return file.parent.name
    return None
```

   - `launch_run`: in the error `f"{repo} {branch} already has run {held} ({launcher.card_status(held)}); ..."`, the words in brackets become `{"Full access" if track.is_ours(runs.load(held)) else states.standing(held) or "no stored state"}`. The line `if card and (launcher.card_status(card) != "ready" or ...)` reads the card of an intake record: it stays. The `core.kanban("create", ...)` and `core.subscribe` calls stay.
   - `recover`: at both places `elif status == "blocked": core.kanban("unblock", card)`, the body becomes two lines: `states.block(card, None)` then `core.kanban("unblock", card)`. `status = launcher.recoverable(card)` is unchanged (its value is now `"active"` or `"blocked"`).
5. Tests. Run `bash scripts/test-engine.sh tests/test_runs.py tests/test_events.py tests/test_role_runs.py tests/test_role_waits.py tests/test_role_launch_state.py tests/test_blocked_request.py tests/test_blocked_revision.py tests/test_revision_retry.py tests/test_review_end.py tests/test_moves_hooks.py tests/test_outside_push.py tests/test_send_back_follows.py -q`. A test fails where it sets the run card by hand as the input of one of the changed places. Give it the stored state the card stood for, on the line where it sets the card: `stored.put(CARD, "finished")` for a card set to `done` with no send-back, `stored.put(CARD, "revising")` for `done` after a send-back that reached the agent (the fixture `revised` in `tests/test_runs.py` and `stop_a_revision` in `tests/test_role_runs.py`), `stored.block(CARD, kind, text)` for a card it blocks, `stored.put(CARD, "gone")` for a card it sets to `archived` with `board["cards"][...] = "archived"`. Keep the line that sets the card: the card is still written, and other code still reads it until Tasks 5 to 7. Three tests by name: `tests/test_events.py::test_no_wait_card_once_the_run_card_is_archived` stores `gone`; `tests/test_events.py::test_a_wait_opens_while_the_run_card_is_blocked` blocks the run with `stored.block`; `tests/test_runs.py::test_recover_refuses_a_session_that_ended_after_its_launch` blocks it with kind `needs_input`. A test in `tests/state_known.py` `DIFFERS_ARTIFICIAL` whose run is stored `launching` by hand while its card is done: store `revising` (or `finished`) in its fixture and remove its line when the look says it no longer differs.
6. Add tests for what is new: `launcher.report_failure` on a run stored `working` sets a block of kind `capability` and `recoverable` then returns `"blocked"`; a second `report_failure` keeps the kind and puts "Recovery failed again." first in the text; `recover` of that run clears the block; `branch_holder` skips a Sandboxed run stored `gone` and a record with no role, and holds for a run stored `finished`; `deliver` of any event for a run with no stored state returns `None` and writes nothing.
7. Run `bash scripts/test-engine.sh -q` once: no test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_runs.py tests/test_events.py tests/test_role_runs.py tests/test_blocked_request.py tests/test_revision_retry.py -q && (cd engine && uv run ruff check muster tests)`

## Task 5
**The pipeline, the release pass, status and the decision list read standing, not the run card**

**Exists because:** `pipeline.py`, `conflicts.py`, `runs.py`, `intake.py`, `release.py`, `status.py` and `inbox.py` each read the run card's status of a Sandboxed run to decide whether to advance it, enroll it, or list it; and an outside watcher of `muster decisions list --json` cannot see a run problem.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/pipeline.py`, `engine/muster/conflicts.py`, `engine/muster/runs.py`, `engine/muster/intake.py`, `engine/muster/release.py`, `engine/muster/status.py`, `engine/muster/inbox.py`, `engine/tests/test_no_card_read.py`, `engine/tests/contract/status/files.json` only if a test of it fails, and tests of these modules that set a run card as input.

**Interfaces:** takes `states.standing`, `states.blocked` (Task 3) and `tests/stored.py`. Gives `status.run_problems()`; `muster decisions list --json` prints the key `problems`; a row of `blocked` for a Sandboxed run is `{"card": <run id>, "title", "block_kind", "reason"}` from `run.json`.

**The translation** is the one of Task 4: the card's `ready` is standing `"active"`, `done` is `"ended"`, `blocked` is `"blocked"`, `archived` is `"gone"`. Line numbers are those of the file before your change.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and see it fail:

```python
def test_the_flush_the_release_pass_and_the_lists_read_no_run_card():
    assert "events.status(" not in source("pipeline", "advance")
    assert "events.status(" not in source("conflicts", "notice") + source("conflicts", "over")
    assert "events.status(" not in source("runs", "closed")
    assert "events.status(" not in source("intake", "issue_run")
    assert "states.standing(" in source("intake", "issue_card")
    assert "status.cards(" not in source("release", "discover")
    assert 'status == "done"' not in source("inbox", "reviews")
    assert "states.blocked(" in source("inbox", "blocked")
    assert has("status", "run_problems") == ["run_problems"]
```

2. `pipeline.py`, `advance`. In the `if not run.get("launched"):` block, `if run.get("lands") and events.status(card) == "ready":` becomes `if run.get("lands") and states.standing(card) == "active":`. Further down, delete the line `status = events.status(card)`, and the lines

```python
        # run state: none fits a run card moved by hand mid-run (muster/states.py); the run freezes here, issue #381
        if status != "ready":
            return
```

   become

```python
        if states.standing(card) != "active":  # blocked, ended or gone: nothing to advance
            return
```

3. `conflicts.py`. `notice` (about 53): `events.status(card) != "done"` becomes `states.standing(card) != "ended"`; its comment "archived: the human ended this run" becomes "gone: the human ended this run". `over` (about 168): `events.status(lands["card"]) == "done"` becomes `states.standing(lands["card"]) == "ended"`. If `conflicts.py` does not import `states`, add it to its `from . import` line (check that `states` does not import `conflicts` at module level: it does not).
4. `runs.py`, `closed`: `events.status(card) in ("done", "archived")` becomes `states.standing(card) in ("ended", "gone")`, with `from . import states  # lazy: states calls this module` as its first line; the docstring says "the run has ended or is gone".
5. `intake.py`, `issue_card` (about line 137): a record's card is the run's card once a run took the record, so the run's stored state speaks then. The two lines

```python
        if launcher.card_status(card) in ("done", "archived"):
            continue
```

   become

```python
        standing = states.standing(card)  # a run took this record: its stored state speaks, not the card
        if standing in ("ended", "gone") if standing is not None else launcher.card_status(card) in ("done", "archived"):
            continue
```

   (the card of a record no run took is still read: part 2. Import `states` as the module's other functions do.) `intake.py`, `issue_run`: `events.status(file.parent.name) in ("ready", "blocked")` becomes `states.standing(file.parent.name) in ("active", "blocked")`; import `states` in the function beside `runs` and drop `events` from that import if nothing else in the function uses it; the docstring says "(active or blocked)".
6. `release.py`, `discover`. Delete the line that builds the set `done` from `status.cards()`. In the loop, `card not in done` is replaced by a test of the run itself:

```python
    for card, run, _ in status.records():
        if run["repo"].lower() != repo.lower() or card in known:
            continue
        standing = states.standing(card)  # None: a Full access run, never enrolled
        if not (standing == "ended" or standing == "blocked" and tapped(card)):
            continue
```

   (import `states` as this module imports its neighbours.) In the docstring, "Every run card that reads done" becomes "Every run that has ended", and "its card done or not" becomes "blocked or not".
7. `status.py`. Add, above `snapshot`:

```python
def sandboxed(rec):
    return bool(rec.get("role") or rec.get("pipeline")) and not track.is_ours(rec)


def run_problems(known):
    """Every run problem a person should see, as {card, kind, text, at}. known: the ids of the cards on the board.
    A Sandboxed run that is gone, and any other run whose card is off the board, gives only the kinds that may still
    be going on (LASTING)."""
    from . import states  # lazy: states imports status

    def row(card, p):
        return {"card": card, **{k: p.get(k) for k in ("kind", "text", "at")}}

    problems = []
    for card, rec, _ in records():
        gone = states.standing(card) == "gone" if sandboxed(rec) else card not in known
        problems += [row(card, p) for p in rec.get("problems") or [] if not gone or p.get("kind") in LASTING]
    for file in sorted(runs.runs_dir().glob("*/problems.json")):  # a card with no run.json (its folder with one is read above)
        try:
            got = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(got, dict) and not (file.parent / "run.json").is_file():
            problems += [row(file.parent.name, p) for p in got.get("problems") or []]
    return problems
```

   In `snapshot`: delete the inner `row`, the list `problems`, the two `problems += ...` lines of the loop and the whole `for file in sorted(runs.runs_dir().glob("*/problems.json")):` loop. The loop's test `if card not in known:` becomes `if (states.standing(card) == "gone") if sandboxed(rec) else card not in known:` with the body `continue`. The returned dict takes `"problems": run_problems(known)`. `run_problems` reads the records a second time in one snapshot: a few small files (ponytail: pass the records in if a snapshot gets slow). The order of the rows may change (run records first, then `problems.json` files, as before): keep a test's assert on the rows, change only an assert on their order if one fails.
8. `inbox.py`.
   - `reviews`: delete the branch `elif status == "done" and reviewed_run(card["id"]) and not any(...)` and its `found.append`. After the `for card in cards:` loop add the same row from the run records:

```python
    for file in sorted((config.data_dir() / "runs").glob("*/run.json")):  # an ended run no build request covers yet
        led = file.parent.name
        if (states.standing(led) == "ended" and reviewed_run(led)
                and not any(r.get("run_card") == led for r in builds)):
            found.append(with_run({"kind": "build", "run_card": led, "card": led}))
```

     (import `states` inside the function, as it imports `intake`.) `reviewed_run` loses its second path (`intake/<card>/launch.json`: no such run is live) and its docstring says "Whether this ended run built something".
   - `blocked` becomes:

```python
def blocked(cards):
    """What is blocked and needs a person: a Sandboxed run from its record (run.json "blocked"), any other blocked card
    from the board."""
    from . import states  # lazy: states imports status, which imports this module

    found, mine = [], set()
    for file in sorted((config.data_dir() / "runs").glob("*/run.json")):
        card = file.parent.name
        standing = states.standing(card)
        if standing is None:
            continue  # a Full access run, or a run with no stored state: its card speaks below
        mine.add(card)
        if standing == "blocked":
            why = states.blocked(card) or {}
            try:
                title = json.loads(file.read_text()).get("title") or ""
            except (OSError, ValueError):
                title = ""
            found.append({"card": card, "title": title, "block_kind": why.get("kind"), "reason": why.get("text") or ""})
    return found + [{"card": c["id"], "title": c["title"], "block_kind": c["block_kind"],
                     "reason": c["comments"][-1]["body"] if c["comments"] else ""}
                    for c in cards if c["status"] == "blocked" and c["id"] not in mine]
```

   - The old branch also took a done card of a run that is not Sandboxed; no such card exists (the card of a Full access run is never completed), so the new loop asks only `states.standing`.
   - `list_`: the text form (no `--json`) prints requests only, as today. Inside `if config.standalone:`, the update becomes `out.update(reviews=reviews(cards), blocked=blocked(cards), problems=status.run_problems({c["id"] for c in cards}))`, with `from . import status  # lazy: status imports this module` as the first line of the function.
9. Tests. Run the files of these modules: `tests/test_pipeline_runs.py tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_conflicts.py tests/test_release.py tests/test_release_tip.py tests/test_status.py tests/test_inbox.py tests/test_core.py tests/test_contract.py tests/test_state_walk.py tests/test_track_walk.py tests/test_fail_forever_walk.py`. Where a test sets a run card as input, give the run the stored state as in Task 4 step 5. By name:
   - `tests/test_conflicts.py`: the fixture `w` sets `board["cards"][CARD] = "done"`: it also stores `finished` (or the name the look asks for). The two tests that set the card to `archived` store `gone`.
   - `tests/test_release.py`, `tests/test_release_tip.py` and `tests/test_state_walk.py` (`next_merge`, `test_not_live_to_live`): the helper `finished(gh, card, ...)` appends `{"id": card, "status": "done"}` to a faked `status.cards`. `discover` no longer reads that list, so the helper must make the run stand ended: it writes the run's record with a stored state `finished` (role `coder`) where it wrote none, or calls `stored.put(card, "finished")` where the record exists. Read the helper and its `shipped` fixture first; keep the faked `status.cards` only if another reader in the test still needs it.
   - `tests/test_pipeline_runs.py::test_advance_keeps_the_sessions_of_a_ready_run_started` blocks the run card by hand at step work: it blocks the run with `stored.block(CARD)` too, and its assert stays (a blocked run is not advanced).
   - `tests/test_inbox.py`: `test_a_finished_run_without_a_build_request_is_a_review`, `test_a_closed_run_is_still_a_review_until_a_request_exists` and `test_a_finished_debugger_run_is_not_a_build_to_review` make a run card with status `done`: they make the run's `run.json` with a stored state `finished` (and `"carried": True`). Tests of a `review:` card or a `design-needed:` card do not change.
   - `tests/test_status.py`: `files_world` has a blocked run card of kind `capability`: its run gets `stored.block(card, "capability", <the text the test asserts as reason>)`; `test_an_archived_or_unreadable_run_is_left_out` stores `gone` for its Sandboxed run.
10. Add tests: (a) `muster decisions list --json` in standalone prints `problems` with a run's `refused` row (`states.problem(card, "refused", "x")`) and the same rows as `status.snapshot()["problems"]`; (b) `inbox.blocked` gives one row for a Sandboxed run blocked in `run.json` whose card on the board is also blocked (not two), with the block's text as `reason`, and still gives the row of a blocked card that is no run; (c) `status.snapshot` lists a Sandboxed run whose card is archived on the board while it is stored `working` (the card is not asked), and leaves out one stored `gone` whose card is still `ready`; (d) `release.discover` enrolls a run stored `finished` and not one stored `working`; (e) `intake.issue_card` skips a "design needed" record whose card a run took when that run is stored `finished` while the card on the board still reads `ready`, and still returns the card of a record no run took.
11. Run `bash scripts/test-engine.sh -q` once, then `node --test herdr/mods/forge/contract.test.js home/*.test.js`: no test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_inbox.py tests/test_status.py tests/test_conflicts.py tests/test_pipeline_runs.py -q && (cd engine && uv run ruff check muster tests)`

## Task 6
**`muster archive` ends a run, and the flush reads no card to find a hand archive**

**Exists because:** today a person ends a Sandboxed run by archiving its card, and `states.outside` reads the board each flush to see it; with no card read, the archive must be a command that makes the move to `gone` itself.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/cli.py`, `engine/muster/inbox.py` (it may import `cleanup` only inside `archive`), `engine/muster/effects.py` (`close_sessions`), `engine/muster/states.py` (`outside`), `engine/muster/runs.py` (one line of `flush`), `engine/tests/test_no_card_read.py`, `engine/tests/test_archive.py` (new), `engine/tests/test_outside.py`, `engine/tests/test_fail_forever_walk.py`.

**Interfaces:** takes `states.standing`, `states.move`. Gives the command `muster archive <run>` and `inbox.archive(args)`. `muster card archive <id>` stays and does the same for a Sandboxed run: Home and web Home call it (`archiveArgv` in `herdr/mods/forge/model.js`), and no JavaScript changes in this plan.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and see it fail:

```python
def test_archive_is_a_command():
    from muster import cli

    assert cli.SUBCOMMANDS["archive"] == ("inbox", "archive")
    assert "archive(" in source("inbox", "card_cmd")
    assert "cards is not None" in source("states", "outside")
```

2. `effects.py`, `close_sessions`. A role run has one session, its pane. The effect becomes (the pipeline part is the old body):

```python
@effect("checked")
def close_sessions(card, args, n):
    """Close the tabs of the step's sessions that are still recorded, then clear them. A role run has one session, its
    pane: that tab is closed (a tab that is already gone is logged, not an error) and its session credential goes."""
    from . import core, multiplexers, pi, pipeline, runs  # lazy: see the module docstring

    if not pipeline.exists(card):
        run = runs.load(card)
        if run.get("pane"):
            try:  # read first: only the run's own agent is closed, never a pane that is gone or that runs another agent
                multiplexer = multiplexers.of(run.get("launch"))
                agent = multiplexer.agent(run["pane"])
                if agent is not None and agent.get("agent") == core.kind_of(run.get("launch")):
                    multiplexer.close_tab(run["pane"])
            except core.CommandError as error:
                runs.log(f"{card}: could not close pane {run['pane']}: {error}")
        pi.forget(runs.run_dir(card))
        return
    state = pipeline.load(card)
    if state["sessions"]:
        pipeline.close_tabs(runs.load(card), state["sessions"])
        pipeline.save(card, {**state, "sessions": []})
```

   It follows `adhoc.reconcile` (the same read of the pane's agent and the same test of its kind), `pipeline.close_tabs` (the same `close_tab` call and log) and `cleanup.retired` (`pi.forget(runs.run_dir(run_card))`, which removes only the pi and omp agent folders of the run, so it is safe for a run of any kind).
3. `inbox.py`: add `archive`, and route `card archive` to it.

```python
def archive(args):
    """`muster archive <run>`: end a run for good. A Sandboxed run moves to gone from any state (states.MOVES, "any" to
    "gone"): its sessions close, its wait ends and its card is archived. Any other card (a Full access run's, a card
    that is no run) is archived on the board, as `muster card archive` did."""
    from . import cleanup, launcher, runs, states  # lazy: states imports status, which imports this module

    card = args.card
    if os.environ.get("MUSTER_PANE"):
        return fail("an agent pane cannot archive a run")
    try:
        run = runs.load(card)
    except (OSError, ValueError):
        run = {}
    try:
        if not (run.get("role") or run.get("pipeline")):
            print(core.kanban("archive", card))
            return 0
        if states.standing(card) == "gone":  # archived already: nothing runs twice
            print(json.dumps({"card": card, "state": "gone"}))
            return 0
        moved = states.move(card, "gone", {"status": "archived", "event": "archive"},
                            ["close_sessions", "set_card", "close_wait"], wait=10)
        if moved is None:  # no stored state: the effects ran, and the retire record says gone (states.standing reads it)
            with states.lock(card, 10):
                cleanup.mark_retired(card, "archived by hand", archived=True)
            states.clear(card, "unread")
    except launcher.LaunchFailure:
        return fail(f"{card}: a launch, a recover or a flush holds the run; try again", 1)
    except core.CommandError as error:
        return fail(error, 1)
    if moved is False:
        return fail(f"{card}: the archive is not finished; `{config.muster_name()} recover {card}` finishes it", 1)
    print(json.dumps({"card": card, "state": "gone"}))
    return 0
```

   (`fail`, `core`, `config`, `json`, `os` and `time` are imported at the top of `inbox.py`.) In `card_cmd`, after its two refusals and before the `try:`, add:

```python
    if len(args.args) == 2 and args.args[0] == "archive":  # Home's Archive button: a Sandboxed run moves to gone
        return archive(argparse.Namespace(card=args.args[1]))
```

   (`import argparse` at the top.) `cli.py`: add `"archive": ("inbox", "archive"),` to `SUBCOMMANDS` and, in `setup`, `sub.add_parser("archive", help="end a run for good: a Sandboxed run moves to gone and its sessions close").add_argument("card")`. The refusal inside an agent pane is the `MUSTER_PANE` test in `archive` itself, as in `card_cmd`.
4. `states.py`, `outside`: the signature is `outside(card, cards=None)`. The block that starts `if (cards.get(card) or {}).get("status", "archived") == "archived":` runs only with a board: its first line becomes `if cards is not None and (cards.get(card) or {}).get("status", "archived") == "archived":`. The docstring's sentence about the hand archive becomes: "Under Hermes, where a person archives a card on Hermes's own board, the run card archived by hand is the move any > gone (cards: board(), read once per flush; pull request 3 deletes this with Hermes mode). In standalone muster nothing reads the card: `muster archive` is that move." In `runs.py`, `flush`, the call becomes `states.outside(card, None if config.standalone else board())`.
5. Tests. `engine/tests/test_archive.py` (new; build the runs as `tests/test_blocked_request.py` and `tests/test_pipeline_loop.py` build theirs, in standalone as `tests/test_fail_forever_walk.py` turns it on): (a) `cli.standalone(["archive", CARD])` on a role run stored `working` with an open wait card stores `gone`, archives the run card, archives the wait card, calls `close_tab` for its pane once, and prints the JSON; (b) the same on a pipeline run with two recorded sessions closes both tabs and clears `sessions`; (c) `cli.standalone(["card", "archive", CARD])` does the same as (a); (d) on a run with a cut-off move (`state.next` set) the run is `gone` and a run problem `dropped` is recorded; (e) on a Sandboxed run with no stored state, `run.json` gets `retired` with `archived` true, `states.standing` is `gone`, no state name is written, and its `unread` problem is cleared; (e2) a second `muster archive` of a run that is gone prints the same JSON and makes no call to the board or the multiplexer; (e3) for a role run whose pane now runs another agent kind, or no agent, `close_tab` is not called; (f) on the card of a Full access run, and on a card that is no run, the card is archived and no `run.json` changes; (g) with `MUSTER_PANE` set it is refused and nothing changes; (h) in standalone, a flush of a run stored `working` whose card was archived with `core.kanban("archive", CARD)` leaves it `working` (the card is not read). In `tests/test_fail_forever_walk.py` the fixture `open_agent` archives the run card with `core.kanban("archive", pipe["card"])` and expects `gone`; in standalone no flush reads that card now. `muster archive` closes the run's sessions, so it cannot leave an agent open. The fixture makes the run gone the way a cleanup pass does, which closes no session: its `core.kanban("archive", ...)` line becomes `states.move(pipe["card"], "gone", {"status": "archived"}, ["set_card"])`. The rest of the fixture and its walk stay: the walk must still end with the `open-agent` run problem told once. `tests/test_outside.py` and `tests/test_state_walk.py::test_any_to_gone_by_hand` run with Hermes's board faked (`config.standalone` false): they do not change; add to `tests/test_state_walk.py` a second walk of the move `any > gone`, by `muster archive`.
6. Run `bash scripts/test-engine.sh -q` once, then `node --test herdr/mods/forge/model.test.js home/*.test.js`: no test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_archive.py tests/test_outside.py tests/test_fail_forever_walk.py -q && (cd engine && uv run ruff check muster tests)`

## Task 7
**cleanup reads the stored state, and its issue-worktree part is deleted**

**Exists because:** cleanup still reads a Sandboxed run's card (`events.status`, the comments in `retired`), and it still has code that only an issue worktree reached. Pull request 1 deleted the issue run (design points 5 and 9).

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/cleanup.py`, `engine/muster/runs.py` (`ended` only), `engine/tests/test_no_card_read.py`, `engine/tests/test_cleanup.py`, `engine/tests/test_review_end.py`, `engine/tests/test_runs.py` (one call of `cleanup.retire`), `engine/tests/test_cleanup_orca.py` (one docstring).

**Interfaces:** takes `states.standing(card)` ("gone", "blocked", "active", "ended", None) from Task 3, `tests/stored.py` `put(card, name)` and `block(card, kind, text)`, and the guard helpers `source(module, name=None)` and `has(module, *names)`. Gives:
- `cleanup.mark_retired(run_card, reason, *, archived=False)` now returns True when this call wrote run.json "retired". Its only other caller is `track.end`, which ignores the value.
- `runs.ended(run_card, standing)` takes a `states.standing` value.
- `cleanup.coding(...)` returns 5 values: the `retire` value is gone.
- `cleanup.coding_target(name, clone, path, link, record=None, run_card=None, *, multiplexer)`: no `repo` argument.
- `cleanup.escalate(...)` has no `stranded` argument.

**Steps, test first:**

1. Add this test to `engine/tests/test_no_card_read.py`. It fails now.

```python
def test_cleanup_reads_the_stored_state_and_has_no_issue_worktree_part():
    """Pull request 2 of docs/decisions/2026-12-12-one-run-record-no-cards.md: cleanup reads no run card (point 5), and
    the part that only an issue worktree reached is deleted (point 9)."""
    assert not has("cleanup", "run_card_status", "intake_link", "closure", "card_of", "run_card_of", "retire")
    code = source("cleanup")
    for word in ("events.status", '"show"', "CARD_FILE", "branch_prefix", "intake_dir", "launch.json", "stranded",
                 "Closes #", '"issue"'):
        assert word not in code, word
    assert "states.standing(" in source("cleanup", "coding") and "states.standing(" in source("cleanup", "settle")
    assert '"done"' not in source("runs", "ended") and '"ended"' in source("runs", "ended")
```

2. Edit `engine/muster/runs.py` `ended`, about lines 41-49. Old:

```python
def ended(run_card, standing):
    """Whether the run's work ended: its run card reads done, or blocked with its pipeline stopped or finished with
    skipped work (states.py: stopped, finished-skipped)."""
    if standing == "blocked":
        try:
            return step(load(run_card)) in ("stopped", "finished")
        except (OSError, ValueError):
            return False
    return standing == "done"
```

New:

```python
def ended(run_card, standing):
    """Whether the run's work ended, from states.standing: it reads ended, or blocked with its pipeline stopped or
    finished with skipped work (states.py: stopped, finished-skipped)."""
    if standing == "blocked":
        try:
            return step(load(run_card)) in ("stopped", "finished")
        except (OSError, ValueError):
            return False
    return standing == "ended"
```

   `rg -n "runs\.ended" muster tests` finds only two callers: `cleanup.vanished` (about line 1009) and `cleanup.settle` (about line 1049). Both pass `run_card_status(run_card)` today and pass `states.standing(run_card)` after step 3. The other `ended(` matches are different functions (`adhoc.ended`, `release.ended`, the local `ended` in `channels/slack.py`).

3. Edit `engine/muster/cleanup.py`. Old -> new, top to bottom.

   a. Module docstring.
   - Delete lines 6-7 (`  issue     a <branch_prefix><n> worktree whose <git dir>/muster-card.json names this repository,` and `            issue n, this worktree path and its open workspace`).
   - Line 8 `  run       an ad-hoc run: <data dir>/runs/<card>/run.json names repo, branch, base, worktree` -> `  run       a run: <data dir>/runs/<card>/run.json names repo, branch, base, worktree` (a Full access run's record is skipped).
   - Line 17 `A coding worktree (issue, run, coding) is removed only when all of these hold:` -> `A coding worktree (run, coding) is removed only when all of these hold:`.
   - Lines 20-21 `repository, and HEAD is the head commit of the newest (issue: whose body has a line` / `` `Closes #<n>`) `` -> `repository, and HEAD is the head commit of the newest`.
   - Replace lines 41-47 with:
     ```
     A run whose work ended without a merge (issue #34) is removed under the same clean, pushed and quiet
     checks when its stored state is gone (states.standing) and no pull request from its branch is open, and nothing
     still owns the run: no open, answered or executing decision request, no undelivered outbox event, no launch or
     recover holding its lock. Any evidence that cannot be read completely keeps the worktree.
     ```
   - Line 49 `A run's work is resolved once its run card reads `done` and the newest` -> `A run's work is resolved once states.standing reads `ended` and the newest`.
   - Lines 59-60 `...is retired too: its run card reads` / `` `done`, its topic is still open or closed (or it has no conversation reference), a record outside the worktree (run.json, launch.json) names the path, `` -> `...is retired too: its work ended (runs.ended), its topic is still open or closed (or it has no conversation reference), its run.json names the path,`.
   - Line 65 `or its run card archived)` -> `or its stored state gone)`.

   b. Imports, about line 105: delete `    events,`. `events.status` at about line 514 is its only use.

   c. Delete `intake_link` entirely, about lines 235-247 (`def intake_link(repo, wt, multiplexer):` through `"card": {k: v for k, v in card.items() if k != "multiplexer"}}`).

   d. In `merged_gate`, delete about lines 490-491:
   ```python
       if "issue" in link and not re.search(rf"(?m)^Closes #{link['issue']}\s*$", newest["body"] or ""):
           return f"PR #{newest['number']} has no line 'Closes #{link['issue']}'"
   ```
   `re` stays: `SCAFFOLD` at about line 142 uses it.

   e. Delete `run_card_status` entirely, about lines 511-516.

   f. `coding`, about lines 538-591. Replace the docstring with:
   ```python
       """(fingerprint, warning, gate, copies, keep) of a quiet tracked worktree. warning is (reason, signature) when the
       human must decide; gate says why the pull requests do not allow removal yet; copies are the scaffolding files to
       delete before removal; keep: preserve() it, then remove it with --force."""
   ```
   Old lines 569-591:
   ```python
       gate, retire, standing = merged_gate(link, prs, head, now), None, None
       if gate and run_card and not under_way:
           standing = run_card_status(run_card)
           if standing == "archived":
               owner_free(run_card)
               gate = None
           elif standing is not None and "issue" in link:
               retire, notice = closure(link, prs, run_card)
               if notice and not warning:
                   warning = (notice, digest([link, "closed-unmerged", prs_seen]), "stranded")
               if retire:
                   owner_free(run_card)
           elif standing is None:
               gate = f"{gate}; run card {run_card} status unknown"
       # Finished work kept only by what preserve() keeps: preserved, then removed.
       finished = not under_way and (standing == "archived" or merged_gate(link, prs, head, now, exact=False) is None)
       keep = bool(finished and not hard and not retire and (problems or gate))
       if keep:
           if run_card:
               owner_free(run_card)
           warning = gate = None
       return (fingerprint(link=link, head=head, status=status, copies=copies, prs=prs_seen, seen=seen, standing=standing),
               warning, gate, copies, retire, keep)
   ```
   New:
   ```python
       gate, standing = merged_gate(link, prs, head, now), None
       if gate and run_card and not under_way:
           standing = states.standing(run_card)
           if standing == "gone":
               owner_free(run_card)
               gate = None
           elif standing is None:
               gate = f"{gate}; run {run_card} has no stored state"
       # Finished work kept only by what preserve() keeps: preserved, then removed.
       finished = not under_way and (standing == "gone" or merged_gate(link, prs, head, now, exact=False) is None)
       keep = bool(finished and not hard and (problems or gate))
       if keep:
           if run_card:
               owner_free(run_card)
           warning = gate = None
       return (fingerprint(link=link, head=head, status=status, copies=copies, prs=prs_seen, seen=seen, standing=standing),
               warning, gate, copies, keep)
   ```

   g. Delete `closure` entirely, about lines 594-611.

   h. `escalate`, about lines 625-649.
   - Signature: `def escalate(link, reason, signature, made, run_card=None, stranded=False, overdue=False):` -> `def escalate(link, reason, signature, made, run_card=None, overdue=False):`.
   - In the docstring, delete `` `stranded`: the run's pull requests all closed unmerged, so the question is whether `` and `to retire it, not what to do with work.`. The docstring then reads: `...before the card is subscribed. `overdue`: the run's work resolved a day ago and ...`.
   - Delete the whole `elif stranded:` branch, about lines 643-649 (`elif stranded:` through `` f"is kept.\n{KEEP}\nHerdr workspace: {link['workspace']}.") ``).

   i. `step`, about lines 730-763. Old:
   ```python
           reason, signature, *kind = warning
   ```
   New:
   ```python
           reason, signature = warning
   ```
   Old (about lines 738-739):
   ```python
               card = escalate(target["link"], reason, signature, unsent(warned, key, {"sig": signature}),
                               run_card_of(target), stranded=bool(kind))
   ```
   New:
   ```python
               card = escalate(target["link"], reason, signature, unsent(warned, key, {"sig": signature}),
                               target.get("run_card"))
   ```
   Old line 747 `    run_card = run_card_of(target)` -> `    run_card = target.get("run_card")`. Then delete the whole `if target.get("retire"):` block, about lines 748-763.

   j. `overdue`, about line 832: `run_card = run_card_of(target) or next(...` -> `run_card = target.get("run_card") or next(...`. The rest of the line stays. A hand-written coding record (no run card) still reaches this fallback.

   k. `remove`, about line 863: `run_card = run_card_of(target)` -> `run_card = target.get("run_card")`.

   l. Delete `card_of` and `run_card_of` entirely, about lines 921-928. Delete `retire` too (about line 940, the three lines `def retire(run_card, reason, comment):`, `with run_card_lock(run_card):`, `retired(run_card, reason, comment)`): its one caller was the block that step i deletes. Two kept tests call it, `tests/test_runs.py` (about line 1512) and `tests/test_review_end.py` (about line 65): each calls `retired` under the lock in its place, as two lines: `with cleanup.run_card_lock(<card>):` and, inside it, `cleanup.retired(<card>, <reason>, <comment>)` with the same three values.

   m. `run_card_lock`, about lines 931-937. New:
   ```python
   def run_card_lock(run_card):
       """The lock a launch or recover of this run holds: its run directory's. A no-op when the run has no run.json
       (nothing could be launching it)."""
       if (runs.run_dir(run_card) / "run.json").is_file():
           return launcher.launch_lock(runs.run_dir(run_card))
       return contextlib.nullcontext()
   ```

   n. `retired`, about lines 945-955. Old:
   ```python
       """Record the run as retired, say so once on its run card, archive it. Each part reads state first, so a
       failure is finished by the next run. The caller holds the run's launch lock."""
       mark_retired(run_card, reason)
       shown = json.loads(core.kanban("show", run_card, "--json")).get("comments", [])
       if not any((c.get("body") or "").startswith(f"retired {run_card}:") for c in shown):
           core.kanban("comment", run_card, comment)
   ```
   New:
   ```python
       """Record the run as retired, say so on its run card in the pass that records it, archive it. Each part reads
       state first, so a failure is finished by the next run. The caller holds the run's launch lock."""
       if mark_retired(run_card, reason):  # run.json "retired" is the once-only mark: the card's comments are not read
           core.kanban("comment", run_card, comment)
   ```
   The `pi.forget`, `states.move(... ["set_card"])` and final `mark_retired(..., archived=True)` lines stay. This is the smallest true check: `mark_retired` already writes `retired` before the comment. If the comment fails after the mark, it is not written again. Design point 5 drops retire comments.

   o. `mark_retired` and `retirement_complete`, about lines 958-982. New:
   ```python
   def mark_retired(run_card, reason, *, archived=False):
       """Keep retirement in run.json; only a completed archive permits skipping the run. True when this call wrote the
       record. Caller holds the launch lock."""
       record = runs.run_dir(run_card) / "run.json"
       if not record.is_file():
           return False
       rec = json.loads(record.read_text())
       made = not rec.get("retired")
       if made:
           rec["retired"] = {"reason": reason, "at": int(clock())}
       if archived:
           rec["retired"]["archived"] = True
       runs.patch(run_card, retired=rec["retired"])
       return made


   def retirement_complete(run_card):
       record = runs.run_dir(run_card) / "run.json"
       if not record.is_file():
           return False
       marker = json.loads(record.read_text()).get("retired")
       return isinstance(marker, dict) and marker.get("archived") is True
   ```

   p. `provenance`, about lines 985-1001. New:
   ```python
   def provenance(run_card):
       """Where a run lived, from its run.json outside the worktree: {repo, clone, branch, worktree}, or None when no
       record says a worktree was made."""
       try:
           rec = runs.load(run_card)
       except FileNotFoundError:
           return None
       found = {k: rec.get(k) for k in ("repo", "clone", "branch", "worktree")}
       return found if rec.get("workspace") and all(isinstance(v, str) and v for v in found.values()) else None
   ```

   q. `vanished`, about lines 1004-1019. Replace the docstring's `its run card reads done` with `its work ended (runs.ended, from states.standing)`. Old:
   ```python
       standing = run_card_status(run_card)
       if not runs.ended(run_card, standing):
           raise NotReady(f"run card {run_card} is not done")
   ```
   New:
   ```python
       standing = states.standing(run_card)
       if not runs.ended(run_card, standing):
           raise NotReady(f"run {run_card} has not ended")
   ```
   Old (about lines 1016-1018):
   ```python
       # a done card the release pass has not enrolled yet; it never enrolls a stopped or finished-skipped run (#395), but
       # does one muster's Merge tap merged whose card stayed blocked (#378)
       if (standing == "done" or release.tapped(run_card)) and release.awaited(run_card, link["repo"]):
   ```
   New:
   ```python
       # an ended run the release pass has not enrolled yet; it never enrolls a stopped or finished-skipped run (#395),
       # but does one muster's Merge tap merged whose run stayed blocked (#378)
       if (standing == "ended" or release.tapped(run_card)) and release.awaited(run_card, link["repo"]):
   ```

   r. `settle`, about lines 1031-1049. In the docstring, replace `and the gateway deletes a topic only once its run card reads archived.` with `Its work must have ended (runs.ended, from states.standing).` Old:
   ```python
       recorded = {f.parent.name for f in [*runs.runs_dir().glob("*/run.json"), *core.intake_dir().glob("*/launch.json")]
                   if not ours_file(f)}  # track.end retires a Full access run
   ```
   New:
   ```python
       recorded = {f.parent.name for f in runs.runs_dir().glob("*/run.json") if not ours_file(f)}  # track.end retires a Full access run
   ```
   Old:
   ```python
               standing = run_card_status(run_card)
               if standing == "archived" and not dry:
                   with run_card_lock(run_card):
                       if run_card_status(run_card) == "archived":
   ```
   New:
   ```python
               standing = states.standing(run_card)
               if standing == "gone" and not dry:
                   with run_card_lock(run_card):
                       if states.standing(run_card) == "gone":
   ```

   s. `resolve`, about lines 1079-1105. In the docstring, `its run card reads done` -> `states.standing reads ended`. Old (about lines 1089-1090):
   ```python
       recorded = {f.parent.name for f in [*runs.runs_dir().glob("*/run.json"), *core.intake_dir().glob("*/launch.json")]
                   if not ours_file(f)}  # as settle(): track.end ends a Full access run
   ```
   New:
   ```python
       recorded = {f.parent.name for f in runs.runs_dir().glob("*/run.json") if not ours_file(f)}  # as settle(): track.end ends a Full access run
   ```
   Old (about lines 1104-1105):
   ```python
               if run_card_status(run_card) != "done":
                   continue  # running, archived (the gateway retires it) or unknown
   ```
   New:
   ```python
               if states.standing(run_card) != "ended":
                   continue  # active, blocked, gone, or no Sandboxed run with a stored state
   ```
   The `cards.end_reviews(run_card)` write stays.

   t. `coding_target`, about lines 1163-1197. New:
   ```python
   def coding_target(name, clone, path, link, record=None, run_card=None, *, multiplexer):
       """A worktree whose owner record names it: a run's run.json, or a coding record."""
       held, copies, keep = dict(link), [], [False]

       def check(now):
           wt = find(clone, path, multiplexer)
           if wt.get("unlisted"):  # git's facts are unknown: never back it up or end its terminals on a guess
               raise NotReady(f"git does not list {path} as a worktree of {clone}, so cleanup cannot ask git about it")
           reason = wt.get("locked")
           if reason is not None:  # git refuses to remove it: never back it up or end its terminals first
               raise NotReady(f"git has the worktree locked{f' ({reason})' if reason else ''}; "
                              f"run `git worktree unlock` on it to let cleanup remove it")
           fingerprint, warning, gate, copies[:], keep[0] = coding(held, wt, now, clone, run_card, multiplexer=multiplexer)
           if gate is None and warning is None and not keep[0]:
               refused = submodules(path)
               if refused:  # git would refuse the removal only after remove() deleted copies and ended terminals
                   raise NotReady(f"git removes the checkout only with --force: {refused}; cleanup forces only a "
                                  f"checkout it has backed up")
           return fingerprint, warning, gate
   ```
   `def remove():` stays as it is. The return becomes:
   ```python
       return {"name": name, "key": path, "link": held, "check": check, "remove": remove, "record": record,
               "run_card": run_card,
               "clear": lambda: preserve(held) if keep[0] else copies and clear(held, clone, list(copies))}
   ```

   u. `targets`: delete about lines 1216-1255, from `    prefix = config.settings["branch_prefix"]` through the `found.append(coding_target(f"{repo}#{branch[len(prefix):]}", ...` that ends the `for repo` loop. This removes `discover`, the loop over `config.repos()`, the special case for a locked worktree whose folder is gone, the `core.CARD_FILE` read, and `paths.add(...)  # claimed even when its card is unreadable`. The caller, about lines 1286-1288, old:
   ```python
                   found.append(coding_target(f"{rec['repo']} {rec['branch']}", rec["repo"], rec["clone"],
                                              rec["worktree"], link, record if owned else None,
                                              None if owned else record.parent.name, multiplexer=multiplexer))
   ```
   New:
   ```python
                   found.append(coding_target(f"{rec['repo']} {rec['branch']}", rec["clone"], rec["worktree"], link,
                                              record if owned else None, None if owned else record.parent.name,
                                              multiplexer=multiplexer))
   ```

   v. `end_left_reviews`, about lines 1311-1326. The runs it looks at still come from the review cards on the board (`status.cards(comments=False)`): a review card is part 2 of this change, so those lines stay. New docstring first line: `"""End the review cards of every run whose stored state is gone, however it got there: runs archived before the move to gone ended review cards left theirs (#434).` Keep `True on a failure."""`. Old:
   ```python
           if run_card_status(run_card) != "archived":
               continue  # unknown to the board: never taken for archived
           if dry:
               say(f"{run_card}: would end its review cards: its run card is archived")
   ```
   New:
   ```python
           if states.standing(run_card) != "gone":
               continue  # not gone, or no stored state: never taken for gone
           if dry:
               say(f"{run_card}: would end its review cards: the run is gone")
   ```
   Change the line after it, `say(f"{run_card}: its review cards ended: its run card is archived")`, to `say(f"{run_card}: its review cards ended: the run is gone")`.

   **Each issue-worktree part is reached only by an issue worktree:**
   - The loop over worktrees by branch prefix keeps only a worktree that holds `core.CARD_FILE`, and it is the only place that calls `coding_target` without a `link`.
   - `intake_link` is called only in `coding_target` when `link is None`.
   - `link["issue"]` and `link["card"]` are set only by `intake_link`. The record loop builds `link` from `("repo", "branch", "base", "worktree", "workspace")` only. So the line `Closes #N`, the `closure` branch in `coding`, `closure` itself, the "stranded" text and `card_of` are reached only from there.
   - `target["retire"]` is filled only from `coding`'s `retire`, which only `closure` sets.
   - Only the deleted issue run wrote `intake/<id>/launch.json`. `rg -n "launch.json" muster` finds only readers: `progress.py:108`, `inbox.py:50`, `intake.py:229`, `intake.py:442`. This covers the intake parts of `mark_retired`, `retirement_complete`, `provenance`, `run_card_lock` and the `recorded` sets.
   - A Sandboxed run on `muster/<n>` (`adhoc.py:838`) has no `CARD_FILE`: `launcher` writes `OWNER_FILE` (`status.py:144`). So the prefix loop already skipped it (`continue  # the user's own branch, or a run's`).

   **What still protects a Full access run.** It writes `CARD_FILE` (`track.py:334`). After the deletion, `targets()` reads only run.json and coding records, and skips `track.is_ours(rec)` (about line 1262). `settle` and `resolve` drop `ours_file` records. No test drives a Full access run's listed, merged worktree through cleanup: `tests/test_track_sweep.py::test_cleanup_leaves_a_full_access_run` uses a worktree that no multiplexer lists. Step 4 adds that test.

4. Edit `engine/tests/test_cleanup.py`.

   a. Imports. Delete `import muster.intake as intake`; it is used only at about lines 1428 and 1508, which go. Add `import muster.track as track` and `from tests import stored`. Do not import `put`: this file has its own `put(root, rel, text)`.

   b. `World`, about lines 36-48, 60, 84-86, 181-182. Docstring:
   ```python
       """Fakes core.run: one merged, clean, quiet worktree of run t_1 on branch muster/15 (a run started for issue 15),
       the board, and any analysis workspaces in self.spaces. self.card is the run's run.json: no role and no stored
       state (states.standing is None) until standing() makes it a Sandboxed run."""
   ```
   Old:
   ```python
           self.workspace = "wR"
           self.card = {"card": "t_1", "repo": REPO, "issue": 15, "pane": "wR:p2", "workspace": "wR",
                        "worktree": self.path}
           self._write_card()
           self.branch = f"{config.settings['branch_prefix']}15"
           self.listed_branch = self.branch
   ```
   New:
   ```python
           self.workspace = "wR"
           self.branch = f"{config.settings['branch_prefix']}15"  # adhoc.launch's branch for --issue 15
           self.card = {"card": "t_1", "repo": REPO, "clone": str(self.clone), "branch": self.branch, "base": "main",
                        "worktree": self.path, "workspace": "wR"}
           self._write_card()
           self.listed_branch = self.branch
   ```
   Delete `self.issue = {"number": 15, "state": "open", "state_reason": None}` and the fake's `if argv[:2] == ["gh", "api"] and argv[-1] == f"repos/{REPO}/issues/15":` with its `return`. `_write_card`, new:
   ```python
       def _write_card(self):
           """Run t_1's run.json from self.card. What standing() wrote there (role, state, blocked) stays."""
           path = runs.run_dir("t_1") / "run.json"
           old = json.loads(path.read_text()) if path.is_file() else {}
           core.save_json(path, {**self.card, **{k: old[k] for k in ("role", "state", "blocked") if k in old}})
   ```

   c. `as_coding`, about lines 287-288. Docstring: `"""Make the world's worktree another record's (not run t_1's), with no Closes line, recorded in record_dir."""`. Line `(world.git_dir / core.CARD_FILE).unlink()` -> `(runs.run_dir("t_1") / "run.json").unlink()`.

   d. New helper, after `as_run`:
   ```python
   def standing(world, name, run_card="t_1"):
       """Make the run a Sandboxed run (a role) whose stored state is `name`: states.standing reads it, not the run card."""
       path = runs.run_dir(run_card) / "run.json"
       core.save_json(path, {**json.loads(path.read_text()), "role": "coder"})
       stored.put(run_card, name)
   ```

   e. `tests/stored.py` has `block(card, kind, text)` since Task 3: use it where a row below says `stored.block`.

   f. Replace `test_a_prefixed_branch_without_a_card_is_not_ours_and_not_a_failure` with:
   ```python
   def test_a_full_access_run_or_an_old_issue_worktree_is_never_cleaned(world):
       """Each holds core.CARD_FILE in its git dir. A Full access run's worktree is the human's: track.is_ours skips its
       run.json. An issue worktree from before pull request 1 has no run.json: no owner record names it."""
       (world.git_dir / core.CARD_FILE).write_text(json.dumps({"card": "t_1", "kind": track.KIND}))
       world.card["kind"] = track.KIND
       world._write_card()
       window(world)
       assert removes(world) == [] and quiet_state() == {} and "retired" not in runs.load("t_1")
       (runs.run_dir("t_1") / "run.json").unlink()
       (world.git_dir / core.CARD_FILE).write_text(json.dumps(
           {"card": "t_9", "repo": REPO, "issue": 15, "workspace": "wR", "worktree": world.path}))
       window(world)
       assert removes(world) == [] and quiet_state() == {}
   ```

   g. Helpers, about lines 1313-1316, 1480-1496, 1658-1666. New `closed_unmerged`:
   ```python
   def closed_unmerged(world, state):
       """#496's shape: the run's only PR closed unmerged; run t_1 a Sandboxed run whose stored state is `state`."""
       world.pulls[0].update(state="closed", merged_at=None)
       standing(world, state)
   ```
   In `vanished`:
   - Docstring `run card done` -> `a finished run`.
   - Delete the `else:` branch that writes `core.intake_dir() / "t_1" / "launch.json"`.
   - After `world.removed, world.pulls = True, []`, add `standing(world, "finished", run_card)`.
   - Keep `world.cards[run_card] = {"status": "done", "comments": []}`: the card is still written (comment, archive).

   In `without_topic`:
   - Delete the `core.save_json(core.intake_dir() / "t_1" / "launch.json", {...})` call.
   - Add `standing(world, "finished")` before `world.cards["t_1"] = {"status": "done", "comments": []}`, which stays.
   - Docstring `Issue 15's run, its run card done` (in `resolvable`) -> `Run t_1, finished`.

   h. Three tables.

**DELETE (12 tests, 2 parameter cases):**

| Test | Why |
|---|---|
| test_removing_an_issue_worktree_closes_its_runs_topic | test_removing_a_runs_worktree_closes_its_topic_and_a_dry_run_does_not covers it |
| test_a_prefixed_branch_without_a_card_is_not_ours_and_not_a_failure | the prefix loop is gone; replaced by the test in step 4f |
| test_malformed_worktree_entry_is_reported_without_crashing | only the prefix loop reported a pathless entry |
| test_unarchiving_the_run_card_during_the_window_keeps_the_worktree | gone is final (#381); nothing un-archives |
| test_an_issue_closed_as_not_planned_or_duplicate_retires_the_run_then_removes_it | closure |
| test_a_completed_closure_or_an_open_pr_retires_nothing | closure |
| test_a_failing_retire_archive_is_retried_and_comments_once | closure (test_settle_retries_retirement_until_archive_succeeds keeps retry and comment-once) |
| test_a_stranded_run_gets_one_notice_to_archive_its_run_card | stranded |
| test_a_dry_run_retires_nothing | closure |
| test_settle_retries_an_old_intake_retirement_marker | intake launch.json |
| test_an_overdue_card_for_an_ownership_mismatch_names_the_run_by_path | "card names", from intake_link only |
| test_a_corrupt_card_still_claims_its_path_against_a_run_record | CARD_FILE no longer read |
| parameter `_card(w, repo="o/other-repo")` of test_card_mismatch_blocks_removal | a run record is the source of its repo |
| parameters `"Closes #150\n"` and `"no closing line here\n"` of test_pr_check_blocks_removal | the Closes gate is gone |

**PORT (23 tests):**

| Test | Today sets | Must set |
|---|---|---|
| test_card_mismatch_blocks_removal | issue card | drop the repo parameter (table above) |
| test_pr_check_blocks_removal | issue card | drop the two Closes parameters |
| test_multiplexer_never_enters_a_links_digest | reads `link["card"]` | lines 2179-2182 -> `target["check"](world.t[0])` / `assert target.get("link") and "multiplexer" not in target["link"]` |
| test_an_issue_worktree_follows_its_cards_multiplexer | name | rename `test_a_run_worktree_follows_its_records_multiplexer`, body same |
| test_a_locked_issue_worktree_whose_folder_is_gone_never_fails_its_check | name | rename `test_a_locked_worktree_whose_folder_is_gone_never_fails_its_check`, body same |
| test_an_archived_run_whose_pr_closed_unmerged_is_removed_and_its_topic_finished | `closed_unmerged(world, "archived")` | `closed_unmerged(world, "gone")` |
| test_an_untapped_design_review_or_a_retrying_wake_does_not_hold_an_archived_run | same | same |
| test_another_runs_open_request_does_not_hold_an_archived_run | same | same |
| test_an_archived_run_is_kept_on_any_owner_or_unknown_evidence | card "archived"; cases set card done/blocked/del | first line `closed_unmerged(world, {"done": "finished", "blocked": "launch-failed"}.get(case, "gone"))`; then `if case == "blocked": stored.block("t_1", "capability", "the launch failed")` / `elif case == "missing": core.save_json(runs.run_dir("t_1") / "run.json", world.card)  # no role, no stored state`; delete the old done/blocked/missing arms; last line -> `assert not runs.load("t_1").get("retired") or case not in ("done", "blocked")` |
| test_an_archived_run_held_by_a_launch_or_recover_is_kept_and_its_quiet_clock_kept | card archived, intake dir lock | `closed_unmerged(world, "gone")`; delete the `core.intake_dir()` mkdir; `steps.elsewhere(runs.run_dir("t_1"))` |
| test_an_archived_run_with_work_it_cannot_preserve_warns_and_is_never_removed | card archived | `closed_unmerged(world, "gone")` |
| test_a_done_run_whose_worktree_is_gone_is_retired_once | intake record | delete `if not adhoc:` and `assert intake.resolved(REPO, 15, 7)` |
| test_a_never_launched_run_with_no_reference_is_kept_silently | intake launch.json, workspace None | `world.card["workspace"] = None` / `world._write_card()` |
| test_settle_stops_probing_historical_runs | card archived | `if archived: stored.put(run_card, "gone")` |
| test_settle_dry_run_does_not_mark_an_archived_run | card archived | `stored.put(run_card, "gone")` |
| test_a_vanished_run_is_kept_on_any_owner_or_unknown_evidence | card blocked/ready/del; intake record and lock | `"blocked"`: `stored.put("t_1", "launch-failed"); stored.block("t_1", "capability", "the launch failed")`; `"ready"`: `stored.put("t_1", "working")`; `"missing"`: `core.save_json(runs.run_dir("t_1") / "run.json", world.card)`; `"no-record"`: `(runs.run_dir("t_1") / "run.json").unlink()`; `"never-launched"`: `world.card["workspace"] = None; world._write_card()`; `"locked"`: `steps.elsewhere(runs.run_dir("t_1"))` |
| test_an_unreadable_record_keeps_the_run_and_the_pass_goes_on | bad intake launch.json | `(runs.run_dir("t_1") / "run.json").write_text(bad)` |
| test_a_run_that_changes_before_the_lock_is_checked_again_under_it | flip sets card blocked | flip -> `stored.block(run_card, "needs_input", "the human stopped the run")`; last -> `assert world.cards["t_1"] == {"status": "done", "comments": []} and not runs.load("t_1").get("retired")` |
| test_only_a_done_run_card_resolves_here | card ready/blocked/archived | rename `test_only_an_ended_run_resolves_here`, param `state` in `["working", "launch-failed", "gone"]`; body `stored.put("t_1", state)` and `if state == "launch-failed": stored.block("t_1", "capability", "the launch failed")` |
| test_a_run_with_no_topic_resolves_only_when_its_card_is_done | same | rename `test_a_run_with_no_topic_resolves_only_when_it_ended`, same param and body |
| test_a_run_with_no_topic_and_no_workspace_in_its_record_is_said_on_a_dry_run_and_does_not_fail | deletes intake `launch.workspace` | `world.card.pop("workspace")` / `world._write_card()` |
| test_a_merge_by_hand_ends_the_review_card_of_a_run_with_no_stored_state | name and docstring false now | rename `test_the_resolving_pass_ends_the_review_card_of_a_merge_by_hand`; docstring `"""The pass that resolves a merge made by hand ends the run's review card too (#434)."""` |
| test_an_archived_run_with_unsaved_work_is_preserved | `world.cards["t_run1"]` archived | `standing(world, "gone", "t_run1")` |

   Also PORT `engine/tests/test_review_end.py::test_cleanup_ends_the_review_cards_of_a_run_already_archived`. After `revised["cards"]["t_gone"] = "archived"`, add:
   ```python
       core.save_json(runs.run_dir("t_gone") / "run.json", {"card": "t_gone", "role": "coder"})
       stored.put("t_gone", "gone")  # cleanup reads the stored state, not the run card
   ```
   Add `from tests import stored` to its imports.

**KEEP (134 in test_cleanup.py; their setup changes only through `World`, `as_coding`, `vanished`, `without_topic`):** test_happy_path_removes_after_30_quiet_minutes, test_idempotent_repeat_after_removal_does_nothing, test_active_pane_restarts_the_clock, test_a_restarted_clock_logs_which_evidence_changed, test_a_failed_check_logs_that_it_dropped_the_clock, test_agent_not_ready_blocks_removal, test_agent_done_counts_as_ready, test_unexpected_foreground_process_blocks_removal, test_background_work_keeps_the_workspace, test_mcp_and_language_servers_under_an_idle_agent_are_quiet, test_a_pane_whose_shell_is_not_running_is_kept, test_a_background_job_that_ends_restarts_the_window, test_herdr_layout_tool_panes_are_quiet, test_unsaved_unfinished_work_is_kept_and_warns_the_human_once, test_unsaved_work_with_an_open_pr_pages_no_one, test_unsaved_work_with_no_pr_at_all_warns, test_a_new_problem_rearms_and_a_fix_clears_the_warning, test_a_pr_head_is_pushed_even_when_no_remote_ref_has_it, test_a_failed_warning_is_retried_and_pages_once, test_a_warning_whose_subscription_does_not_read_back_is_retried, test_a_warning_whose_subscription_failed_is_archived_once_its_state_changes, test_a_warning_whose_post_crashed_is_archived_once_its_state_changes, test_a_warning_whose_post_crashed_is_sent_by_the_next_pass, test_a_warning_ends_when_its_worktree_is_removed_by_hand, test_an_overdue_warning_ends_when_its_worktree_is_removed_by_hand, test_a_failed_worktree_list_keeps_the_warning_of_a_folder_that_is_there, test_a_warning_stays_while_the_disk_of_its_worktree_is_away, test_a_warning_stays_while_its_worktree_cannot_be_read, test_a_locked_worktree_whose_folder_is_gone_keeps_its_overdue_warning, test_a_warning_of_a_gone_worktree_that_cannot_be_archived_is_tried_again, test_a_dry_run_keeps_the_warning_of_a_gone_worktree, test_copied_agent_scaffolding_is_recognized, test_anything_not_a_verified_copy_still_counts_as_unsaved, test_a_file_reached_through_a_symlinked_directory_is_not_read, test_tracked_or_staged_scaffolding_is_never_a_copy, test_only_scaffolding_copies_are_backed_up_deleted_and_the_worktree_removed, test_a_unique_file_beside_the_copies_is_preserved_with_them, test_dry_run_with_scaffolding_deletes_nothing, test_a_change_right_before_deletion_keeps_the_workspace, test_missing_open_workspace_blocks_removal, test_worktree_on_the_wrong_issue_branch_blocks_removal, test_every_pr_merged_and_head_is_the_newest_removes, test_the_merged_gate_compares_against_the_base_the_launch_recorded, test_clock_going_backwards_restarts_the_quiet_window, test_a_gap_over_max_gap_restarts_the_quiet_window, test_a_clock_that_jumps_between_the_check_and_the_recheck_keeps_the_worktree, test_merged_at_far_ahead_of_the_clock_is_not_trusted, test_api_failure_drops_the_record_and_reports_failure, test_a_failed_workspace_list_keeps_every_analysis_workspace, test_a_change_on_the_recheck_keeps_the_worktree, test_dry_run_prints_would_remove_and_makes_no_call, test_dry_run_prints_would_warn_and_pages_no_one, test_lock_held_returns_zero_and_makes_no_calls, test_say_redacts_anything_shaped_like_a_github_token, test_logged_redacts_anything_shaped_like_a_github_token_in_the_log_file_too, test_an_unexpected_error_prints_its_traceback_and_a_failed_command_does_not, test_an_unexpected_error_while_reading_a_runs_owner_prints_its_traceback, test_a_printed_traceback_redacts_anything_shaped_like_a_github_token, test_an_ad_hoc_run_worktree_is_removed_from_its_run_registry, test_an_unmerged_ad_hoc_run_is_kept_without_a_page, test_an_ad_hoc_run_whose_worktree_is_gone_is_skipped_silently, test_a_hand_written_coding_record_makes_it_removable, test_a_coding_record_that_does_not_match_herdr_is_kept, test_worktrees_and_workspaces_without_a_record_are_never_touched, test_open_registers_an_analysis_workspace, test_a_hand_written_analysis_record_closes_after_a_quiet_window_with_no_pr_gate, test_an_analysis_workspace_that_is_active_or_not_the_recorded_one_is_kept, test_an_analysis_record_whose_workspace_is_gone_is_dropped, test_dry_run_keeps_the_record_of_a_gone_workspace, test_a_warning_card_that_cannot_be_archived_does_not_stall_cleanup, test_an_analysis_workspace_that_changes_on_the_recheck_is_kept, test_corrupt_or_old_state_is_treated_as_empty, test_a_state_file_that_cannot_be_written_is_reported_not_raised, test_dry_run_closes_nothing, test_a_run_worktree_under_an_overlapping_prefix_is_still_cleaned_by_its_record, test_the_head_repository_compares_case_insensitively, test_removing_a_runs_worktree_closes_its_topic_and_a_dry_run_does_not, test_settle_retries_retirement_until_archive_succeeds, test_a_failed_archive_of_a_run_with_a_stored_state_is_not_recorded_archived, test_a_dry_run_retires_no_vanished_run, test_resolved_work_closes_its_topic_and_keeps_a_blocked_worktree, test_an_open_pull_request_is_still_in_review_and_keeps_the_topic_open, test_an_older_open_pull_request_keeps_the_topic_open_though_the_newest_merged, test_a_newer_pull_request_closed_unmerged_does_not_resolve, test_resolving_ends_the_saved_approvals_but_not_the_agents_question, test_a_merge_outside_the_button_gets_the_reviewed_handoff_read_before_its_request_ends, test_an_unreviewed_merge_says_activation_unknown_never_nothing_to_activate, test_repeated_passes_and_a_merge_tap_first_leave_one_card_blocked_once, test_a_dry_run_opens_no_activate_card, test_a_failed_handoff_keeps_the_run_unresolved_for_the_next_pass, test_a_human_closed_topic_is_marked_resolved_and_stays_closed, test_resolving_is_idempotent_and_a_dry_run_changes_nothing, test_a_resolved_runs_unsaved_work_warning_goes_to_the_main_chat, test_a_merged_run_whose_worktree_is_gone_closes_then_retires, test_two_runs_resolve_independently, test_a_blocked_worktree_is_escalated_once_a_day_after_resolution, test_an_overdue_card_whose_subscription_failed_is_tried_again_not_replaced, test_a_new_blocker_replaces_the_overdue_card_and_a_cleared_one_archives_it, test_an_unresolved_runs_blocker_is_never_escalated_and_a_dry_run_warns_nobody, test_an_overdue_card_for_a_merge_gate_stays_until_the_gate_clears, test_a_resolved_runs_topic_reopened_by_a_request_closes_again_but_a_human_resume_stays, test_finished_work_is_preserved_removed_and_restored_without_the_clone, test_head_past_the_merged_head_with_everything_pushed_is_preserved, test_local_commits_alone_restore, test_a_failed_backup_keeps_the_worktree_and_leaves_nothing, test_a_bundle_that_does_not_read_back_keeps_the_worktree, test_a_change_right_after_the_backup_keeps_the_worktree_and_the_backup, test_cleanup_interrupted_after_the_backup_keeps_that_backup_and_removes, test_what_cannot_be_preserved_keeps_the_worktree_and_says_why, test_edits_git_status_hides_keep_the_worktree_and_its_index_flags, test_an_unfinished_approval_or_event_keeps_finished_work, test_dry_run_preserves_nothing, test_a_card_naming_an_unknown_multiplexer_keeps_only_that_worktree, test_remove_that_cannot_name_its_target_keeps_it, test_remove_whose_multiplexer_fails_is_a_failure, test_a_run_whose_release_is_not_settled_keeps_its_card_and_topic, test_a_merged_run_its_release_pass_has_not_enrolled_keeps_its_topic, test_a_merged_done_run_reads_finished_with_or_without_a_conversation_file, test_a_run_with_no_topic_gets_the_same_handoff_and_its_saved_approvals_end, test_a_run_with_no_topic_waits_for_its_release, test_a_run_with_no_topic_resolves_once_and_a_dry_run_records_nothing, test_a_reused_branch_name_does_not_hand_a_run_with_no_topic_an_older_runs_merge, test_a_vanished_run_its_release_pass_has_not_enrolled_is_kept, test_a_folder_deleted_by_hand_is_handled_once, test_a_done_run_whose_folder_git_lists_as_prunable_is_retired, test_git_facts_join_the_multiplexers_entries_by_real_path, test_a_worktree_git_has_locked_is_kept_and_says_why, test_finished_work_in_a_locked_worktree_is_not_backed_up, test_a_worktree_git_does_not_list_is_kept_and_says_why, test_a_clean_checkout_with_a_checked_out_submodule_is_kept_before_anything_is_deleted, test_a_submodule_folder_left_in_the_git_dir_keeps_the_checkout, test_a_clean_checkout_whose_submodules_were_never_initialised_is_removed, test_two_failing_passes_make_one_backup, test_a_checkout_that_changed_after_a_failed_removal_is_backed_up_again.

   Also KEEP: the 6 tests of `tests/test_cleanup_orca.py` and the 7 tests of `tests/test_cleanup_herdr_core.py`. Their worlds subclass `World` and call `self._write_card()`, so they become run records with a `multiplexer` key. In the `OrcaCleanupWorld` docstring, change `the issue-15 card` to `run t_1's run.json`. Also KEEP every other test of `tests/test_review_end.py`, `tests/test_state_walk.py` (the `cleaner` walks), `tests/test_runs.py:1512` and `tests/test_track_sweep.py::test_cleanup_leaves_a_full_access_run`.

   **Count:** test_cleanup.py has 169 tests today: 12 DELETE, 23 PORT, 134 KEEP, plus 1 new. test_review_end.py has 1 PORT. test_no_card_read.py has 1 new.

   i. Rules for the stored names in these tables. The look in `conftest.py` fails a test whose records do not fit the stored name (`states.fits`). The bare record of `World` has no `launched`, no pipeline and no request, so `finished`, `launching`, `launch-failed` and `gone` fit it and `working` does not: where a row below says `working`, store `launching` (the run is active either way), or write `"launched": True` in the record first. If the look fails a name of a row for another reason, choose the name that fits and stands the same way (`states.standing`), and say so in the commit. `test_an_unreadable_record_keeps_the_run_and_the_pass_goes_on` writes a `run.json` that cannot be read: if the look itself raises on it, add the test to `NO_LOOK` in `conftest.py` with that reason.

5. Run `bash scripts/test-engine.sh tests/test_cleanup_orca.py tests/test_cleanup_herdr_core.py tests/test_state_walk.py tests/test_track_sweep.py tests/test_runs.py -q`, then `bash scripts/test-engine.sh -q` once: no test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_cleanup.py tests/test_review_end.py -q && (cd engine && uv run ruff check muster tests)`

## Task 8
**The manual, the glossary and the coordinator's skill say what is true**

**Exists because:** the manual tells a person to archive the run card and says the check reads a state from the records; after Tasks 2 to 7 both are false, and a new word (standing) needs its one meaning.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`, and `track.is_ours(run)` is false. Its *stored state* is `run.json` `"state"`, a dict with `name`, `since`, `count` and `next`; `states.move` is the one writer of its name (the one exception is the human's own correction, `muster recover <run> --state <name>`). Its *run card* is the card on the board with the same id as the run. A *Full access run* is one where `track.is_ours(run)` is true: this plan changes nothing about how its card is read.
- The aim: no code reads the run card of a Sandboxed run to decide something. Cards are still written. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`). Do not change the reads inside the writers themselves: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `core.subscribe`, `core.switch_mode`, `runs.acked`, `runs.last_event`, the reads of the *wait* card in `events.open_wait` and `events.close_wait`, and the line `status, now = args["status"], events.status(card)` of `effects.set_card`.
- These cards are not changed by this plan: a wait card, a review card, a cleanup warning card, an Activate card, a notice card, the card of an intake record ("design needed", "start needed"), the card of a Full access run. Code that reads one of them stays as it is.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes. Change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed, and no text of `MOVES` changes. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that sets a run card by hand as its input (`board["cards"][CARD] = "done"`, `core.kanban("block", ...)`) also sets the stored state, with `engine/tests/stored.py` (Task 1 makes it). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run (`see`). A test that it fails is a finding: fix the test's records or the engine step, never the look, unless this task says how the look changes.
- The guard file is `engine/tests/test_no_card_read.py` (Task 1 makes it). Each later task adds one test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `GLOSSARY.md`, `docs/muster/reference.md` and any other file under `docs/muster/` that step 2 finds, `engine/skills/coordinate/SKILL.md` and its copy `skills/coordinate/SKILL.md`, `engine/AGENTS.md` only if step 2 finds a false sentence in it.

**Interfaces:** takes the commands and words of Tasks 2 to 7. Gives nothing to code.

**Steps:**

1. `GLOSSARY.md`. The three lines `- launching: ...`, `- launch-failed: ...` and `- gone: ...` (about lines 37, 38 and 55) name the run, not its card: "launching: the run's record exists and the brief has not reached the agent yet.", "launch-failed: the launch raised and the run is blocked.", "gone: the run ended for good: a person archived it, or cleanup did.". Add one entry in the file's own form (a line that starts `**Standing**:`, as `**Run problem**:` does), beside **Run problem**: **Standing**: how a Sandboxed run stands, worked out from its stored state: active (its own steps go on), ended (its steps ended and its pull request stands), blocked (a person must act, or work was skipped: `run.json` `"blocked"`) or gone. Nothing stores it. In the entry **Run problem**, if it lists kinds, `differs` means "the records do not fit the stored state" and `unread` means "a Sandboxed run with no stored state". Do not change the entry **Run card** or any other entry about cards: cards are still written.
2. Find every sentence that is now false: `rg -n -i 'archive (the|its|this) run card|archiv\w+ (the|its) run card|card archive|recover .*--state|read state|records read|illegal|adopt' docs/muster engine/skills AGENTS.md engine/AGENTS.md herdr/mods/forge/AGENTS.md home/AGENTS.md`. For each hit, read the paragraph and make it true:
   - Where a person is told to archive the run card of a Sandboxed run (for example `docs/muster/reference.md` about lines 448 and 451), say "archive the run (`muster archive <run>`, or Home's Archive button)".
   - Where the manual says the state is read from the records, or names the problem "illegal": the stored state in `run.json` is the state; the check tests that the records fit it; a difference is the run problem `differs`; `muster recover <run> --state <name>` takes a name the records fit; a Sandboxed run with no stored state gets the run problem `unread`.
   - Add to the command list of `docs/muster/reference.md`, in the form of its neighbours: `muster archive <run>` (ends a run for good: a Sandboxed run moves to gone, its sessions close, its wait ends, its card is archived; `muster card archive <id>` does the same), and say that `muster decisions list --json` prints `problems` (the run problems, as `muster status --json` does).
   - Where the manual describes `run.json`, add the keys `"blocked"` (`{"kind", "text"}`: who must act and why; the `blocked` list of status is built from it) and `"carried"`.
   - A sentence about a wait card, a review card, a cleanup warning, an Activate card or Hermes stays as it is.
3. `engine/skills/coordinate/SKILL.md`: where it tells the coordinator how a run ends or how to read a blocked run, use the same words (`muster archive <run>`; a blocked run's reason is the `reason` of its row in `blocked`). It may tell the coordinator to archive a run only when the human asks, as it does now for a card. Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
4. Run `bash hooks/glossary.test.sh`, `bash hooks/standards.test.sh` and `bash scripts/test-engine.sh tests/test_prompts.py -q` (it reads the skill and the manual's command names; if another test names the manual, `rg -l 'docs/muster' engine/tests` finds it: run it too).

**Verify:** `grep -q 'muster archive <run>' docs/muster/reference.md && grep -q '^\*\*Standing\*\*' GLOSSARY.md && grep -q 'muster archive' skills/coordinate/SKILL.md && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash scripts/test-engine.sh tests/test_prompts.py -q`

## Not in this plan

- **The other cards** (part 2, its own plan): a wait card and its marker file become a field of the request, with `adhoc.wait_says`; a review card is worked out by `inbox.reviews`; a cleanup warning becomes a request; the Activate card moves to `run.json` `"activation"` with `muster activated`; the cue card of a "design needed" record; the reads of an intake record's card in `intake.py` and `adhoc.launch_run`.
- **Writes of cards**, the Full access run's card, Hermes mode, `gateway.py`, `channels/`, `files_backend.py`, `cards.py`, the glossary's card words: pull request 3. Under Hermes, `states.outside` still reads the board to see a card archived by hand, and `channels/shared.archived` still reads the run card: both go with Hermes mode.
- **The effect `set_card`** keeps its name and its card writes here. Pull request 3 takes the card writes out of it and leaves the block (`run.json` `"blocked"`) as its work.
- **A Sandboxed run with no stored state is not served**: the flush tells `unread` and does nothing more, so its hook events stay queued, and cleanup neither resolves nor retires it. `adhoc.launch_run` makes no such run.
- **No row of `STATES` or `MOVES`** changes, and no text of `MOVES`: the rows still say "the run card is done" while the card is still written.
- **No code for a Sandboxed run with no stored state**, beyond the run problem `unread`, `muster recover <run> --state <name>` and `muster archive <run>`: no such run is live on the human's machine.
- **`muster card show`** stays until the cards go.
- **No learnings entry**: /forge:review-branch writes it.
