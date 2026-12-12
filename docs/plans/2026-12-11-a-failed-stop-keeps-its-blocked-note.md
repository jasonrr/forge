# Plan: a failed stop keeps its blocked note

**Goal:** the human sees a coder's blocked note once, at the right time. A stop that failed never opens a late card after the human answered. A note that arrives while another wait card is open is never lost.

**Design:** `docs/decisions/2026-12-11-a-failed-stop-keeps-its-blocked-note.md`

**Branch:** `fix/a-failed-stop-keeps-its-blocked-note`

**Verifies the whole feature** (from the worktree root; about 1 minute):

```sh
sed -n '/^~\{4\}sh$/,/^~\{4\}$/p' docs/decisions/2026-12-11-a-failed-stop-keeps-its-blocked-note.md | sed '1d;$d' > "${TMPDIR:-/tmp}/repro171.sh" && test -s "${TMPDIR:-/tmp}/repro171.sh" && bash "${TMPDIR:-/tmp}/repro171.sh" && bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_blocked_revision.py tests/test_revision_retry.py tests/test_runs.py tests/test_moves_hooks.py tests/test_state_walk.py
```

The first part is the design's own script, cut out from between its two lines of four tildes. `test -s` stops the command if nothing was cut out. The script prints `repro: the bug is gone`. The whole engine suite (`bash scripts/test-engine.sh`) takes about 17 minutes in a sandbox, so it is no task's Verify. Run it once before the pull request merges, or let CI run it.

## Words used here

- **Wait card:** the card that tells the human an agent waits. A run has one at most. The file `muster-wait` in the run's folder (`core.WAIT_KIND`) names it. This file is the marker.
- **Blocked request:** the held question that carries the whole `BLOCKED.md` note (`adhoc.with_blocked_request`, `adhoc.answer_blocked`). `run.json` has `blocked_request: true` until the question ends. This mark is set before the question is made. So the mark alone does not prove that a question is open: a move that failed can leave it there.
- **Prompt event:** the human typed in the pane, or the agent used a tool. Both mean that the agent works again.

## Why we change our own code

- The behaviour must exist: the design's script fails today in three of its four cases.
- Most of it exists already. The Blocked request, its answer, its Stop and the flush that reads them came with PR #516. This plan lets pipeline runs use them. It adds one small function, no dependency, no new state, no new `MOVES` row and no new request kind.
- A package or a queue library does not fit. The fault is in which of muster's own events may pass another. A new queue would replace `runs.drain` and cost more to keep.
- Rejected, as the root cause report says: hold the prompt until the stop works (it could then close a later, live question); stop the queue at a failed stop (a later question would wait behind it); keep the stop queued while another card is open (`end_wait` and `stall` do nothing while an event is queued).

## Records followed

- `docs/decisions/2026-12-11-blocked-coder-gets-a-request.md`: a blocked handback gets the question in every mode, the human is asked first, a typed answer goes to the pane, `Stop the run` archives the run, and a prompt in the pane ends the question as stale.
- `docs/decisions/2026-12-11-blocked-small-job-moves-to-asking.md`: waits open and close through `events.moved`.
- `docs/decisions/2026-12-07-one-run-state.md`: `MOVES` already has `revising > asking`, `asking > revising` and `any > gone`.
- `docs/learnings.md`, "muster: blocked revision (PR #169)": a pipeline's prompt closes no wait card, so a wait from `deliver()` needs its own close.
- `docs/learnings.md`, "stopped-revisions-and-levels (PR #220)": code that closes the one wait card must know what it closes.
- `engine/tests/test_state_walk.py`: a state move is driven through the real code of a real pipeline run, in the same pull request. Both tasks add such walks.
- `docs/learnings.md`, "muster: issue-run outbox": an event is saved first, and each move reads the state first, so a retry is safe.

## One choice the design leaves open

The design asks for a test of a prompt typed in the pane while another wait card is open on a pipeline run. It does not say what must happen. This plan says: **the prompt answers the note, exactly as a typed answer does.** The run goes back to `revising`, the open wait card closes, and the question ends stale.

- `answer_blocked` already closes whatever card is open after a typed answer. Two ways to answer must not end differently.
- If the prompt left the run in `asking`, Home would keep a question the human already answered.
- If it moved the run and left the card open, the stored state (`revising`) and the records (`asking`) would differ, which muster reports as a run problem.
- A question card is out of date by then: its turn ended. A merge conflict notice opens again by itself if its cause stays (`conflicts.tell`).
- With no Blocked request open, a pipeline's prompt still leaves another card alone. Task 2 tests that.

## Task 1
**A failed stop is dropped when a newer prompt waits behind it**

**Exists because:** today `runs.drain` delivers the prompt past the failed stop, then tries the old stop again, and a card says "The coder is blocked" after the human answered.

**Model:** sonnet

**Files:** `engine/muster/runs.py`, `engine/muster/adhoc.py`, `engine/tests/test_blocked_request.py`, `engine/tests/test_state_walk.py`, `docs/muster/architecture.md`

**Interfaces:**
- Takes: `runs.pending(card)` (saved events, oldest first; a file is named `<time in ns>-<event>.json`), `adhoc.close_note_wait(run, directory, event, always=False)`, `events.moved`.
- Gives: `runs.prompt_behind(card, path) -> bool`. In `engine/tests/test_blocked_request.py`: the helpers `revising(pipeline)` and `wait_cards(board)`, the mark `BOTH`, and the imports `files` and `fire`. Task 2 uses these.

**Pattern to follow:** `runs.drain` already drops an entry with `path.unlink()`, a `log(...)` line and `continue` (the `unfinished` branch). `runs.owned` already picks events by the end of the file name.

**What must stay true:**
- A failed `design` event is never dropped.
- A failed `stop` with no newer prompt stays queued and is tried again.
- A prompt older than the stop does not count.
- A dropped stop loses no work. The agent's next turn end sends a new stop. If the agent goes idle with no stop, the flush still looks at it (`adhoc.revised`, `adhoc.reconcile`).

**Step 1. Write the failing tests.** In `engine/tests/test_blocked_request.py`, change the import line from `tests.test_runs` to:

```python
from tests.test_runs import CARD, board, calls, files, fire, run1  # noqa: F401 - board, run1: fixtures
```

In `test_a_run_that_left_asking_another_way_keeps_no_request`, delete the line `    from tests.test_runs import fire`. The import at the top replaces it.

Add this at the end of the file, after two empty lines:

```python
def revising(pipeline):
    """The sent-back coder of the note fixture, stored as revising; a finished pipeline run's coder when pipeline is true."""
    with_launch()
    if pipeline:
        core.save_json(runs.run_dir(CARD) / "run.json", {**runs.load(CARD), "pipeline": True})
    states.write_state(CARD, name="revising", since=time.time(), count=3, next=None)
    runs.drain(CARD)  # nothing is queued: conftest's look sees the revision before a test changes it


def wait_cards(board):  # noqa: F811 - board: the fixture's value
    return [s for c, s in board["cards"].items() if c.startswith("t_wait")]


BOTH = pytest.mark.parametrize("pipeline", [False, True], ids=["small-job", "pipeline"])


@BOTH
def test_a_failed_stop_with_a_newer_prompt_opens_no_late_card(note, board, monkeypatch, pipeline):  # noqa: F811
    """#171: the human answered in the pane, so the old stop must not say "blocked" at the next flush."""
    revising(pipeline)
    note.write_text(NOTE)
    fire(monkeypatch, "stop")
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")
    board["fail"]["create"] = 1
    runs.drain(CARD)
    assert board["fail"]["create"] == 0  # the stop did fail
    assert files(runs.run_dir(CARD), "outbox") == [] and states.stored(CARD)["name"] == "revising"
    runs.flush()
    runs.flush()
    assert wait_cards(board) == [] and states.stored(CARD)["name"] == "revising" and blocked("open") == []
    assert "stop: dropped, a newer prompt shows the agent works again" in runs.log_path().read_text()


@BOTH
def test_a_failed_stop_with_no_newer_prompt_is_tried_again(note, board, monkeypatch, pipeline):  # noqa: F811
    revising(pipeline)
    note.write_text(NOTE)
    runs.enqueue(CARD, "prompt", "")  # older than the stop: no reason to drop it
    fire(monkeypatch, "stop")
    board["fail"]["create"] = 1
    runs.drain(CARD)
    assert board["fail"]["create"] == 0 and wait_cards(board) == []
    assert [n.split("-", 1)[1] for n in files(runs.run_dir(CARD), "outbox")] == ["stop.json"]
    runs.drain(CARD)
    assert wait_cards(board) == ["blocked"] and states.stored(CARD)["name"] == "asking"
    assert files(runs.run_dir(CARD), "outbox") == []


def test_a_failed_design_event_with_a_newer_prompt_stays_queued(board, run1, monkeypatch):  # noqa: F811
    runs.enqueue(CARD, "design", "Proposal v9", proposal={"version": 9, "sha": "0" * 12})  # no v9.md: fails every try
    runs.enqueue(CARD, "prompt", "")
    runs.drain(CARD)
    assert [n.split("-", 1)[1] for n in files(run1, "outbox")] == ["design.json"]
```

In `engine/tests/test_state_walk.py`, add this test directly above `def test_asking_after_a_revision_to_finished_in_one_flush(`. It walks the same case on a real pipeline run. The tests above only put a `pipeline` key on a role run:

```python
def test_a_finished_pipelines_failed_stop_with_a_newer_prompt_goes_back_to_revising(ship, tmp_path, monkeypatch):
    """Issue #171: the note's wait card failed to open, and the human answered in the pane before the next try."""
    import io
    from pathlib import Path

    from muster import events

    sent_back_run(ship, tmp_path)
    card = ship["card"]
    (Path(run(ship)["worktree"]) / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    real, failed = events.open_wait, []

    def fails_once(*a, **k):
        if not failed:
            failed.append(1)
            raise core.CommandError("kanban create failed")
        return real(*a, **k)
    monkeypatch.setattr(events, "open_wait", fails_once)
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    adhoc.hook(argparse.Namespace(card=card, event="stop", url=None))  # saved only: a role's hook delivers nothing
    prompt_hook(ship, monkeypatch)  # saved behind the stop
    runs.drain(card)
    assert run(ship)["pipeline"] and failed and runs.pending(card) == []
    assert state_of(card) == "revising" and states.stored(card)["name"] == "revising"
    runs.flush()
    runs.flush()
    assert state_of(card) == "revising" and states.stored(card)["name"] == "revising"
    assert runs.wait_card(runs.run_dir(card)) is None and adhoc.blocked_questions(card, "open") == []
```

Run `bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_state_walk.py` before you change any other code. Both cases of `test_a_failed_stop_with_a_newer_prompt_opens_no_late_card` and the new walk must fail: the stop is still in the outbox. The other new tests pass already. They hold the behaviour that must not change.

**Step 2. Drop the stop in `engine/muster/runs.py`.** Add this function directly above `def drain(card, wait=False):`

```python
def prompt_behind(card, path):
    """Whether a prompt was saved after this event: the human answered, or the agent works again (names start with the
    time they were saved)."""
    return any(p.name > path.name and p.name.endswith("-prompt.json") for p in pending(card))
```

In the docstring of `drain`, replace the line `A delivery failure stops the queue: a prompt must not overtake the wait it closes. A process` with:

```python
    A delivery failure stops the queue: a prompt must not overtake the wait it closes. A failed stop does not stop it, so
    a stop with a newer prompt behind it is dropped: tried again after that prompt, it would open a wait nobody is in
    (issue #171). The agent's next turn end sends a new stop. A process
```

In `drain`, in the delivery loop, change the `except ERRORS as error:` branch to this. Only the `if` with `prompt_behind` is new. It comes before `stuck`, so a dropped stop is not reported as a run problem:

```python
            except ERRORS as error:
                note(card, path, entry, error)
                if entry["event"] == "stop" and prompt_behind(card, path):
                    path.unlink()
                    log(f"{card} stop: dropped, a newer prompt shows the agent works again")
                    continue
                stuck(card, entry)
                if entry["event"] in ("stop", "design"):
                    continue  # a PR check, or the coordinator's wake: a later ask must not wait behind it
                return True
```

Run both test files again. The small-job case passes. The pipeline case and the walk still fail, with the state `asking`. The cause: `effects.open_wait` logs its error, so the move to `asking` ends with no card. A pipeline's prompt then finds no card and moves nothing back.

**Step 3. Move the run back in `engine/muster/adhoc.py`.** In `deliver`, replace the body of `if event == "prompt":` with:

```python
    if event == "prompt":
        # A pipeline owns its wait card (pipeline.page, answered), but not the one a blocked note opened. With no marker
        # there is no card to own: a stop that failed to open one still left a revision asking (issue #171).
        close_note_wait(run, directory, event,
                        always=not run.get("pipeline") or not (directory / core.WAIT_KIND).exists())
        return None
```

Test that the marker file exists. Do not use `runs.wait_card(directory)`: it also returns `None` for an empty marker, which is a card that another process is making now, and `close_note_wait` would then delete that marker. Do not change `close_note_wait` itself. For a run card that is `done` it already moves `asking` to `revising`. For a pipeline run still at work it closes a card that is not there, which does nothing.

**Step 4. Say it in the manual.** In `docs/muster/architecture.md`, in the bullet that starts `- **One hook:**`, put this sentence directly before `If an event is stuck, look at the entry left in`:

```text
A failed `stop` with a newer `prompt` behind it is dropped, because the agent works again.
```

**Step 5.** Run `cd engine && .venv/bin/ruff check muster tests`, then the Verify command.

**Verify:** `bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_runs.py tests/test_revision_retry.py tests/test_moves_hooks.py tests/test_state_walk.py`

## Task 2
**A pipeline run's blocked coder gets the question, also behind another wait card**

**Exists because:** a run has one wait card, so a note that arrives while another card is open makes no new card. A small job's note is saved by its Blocked request, but `with_blocked_request` skips pipeline runs, so there the stop is consumed and nobody sees the note.

**Model:** sonnet

**Files:** `engine/muster/adhoc.py`, `engine/tests/test_blocked_request.py`, `engine/tests/test_state_walk.py`

**Interfaces:**
- Takes from Task 1 (already in the branch): the helpers `revising(pipeline)` and `wait_cards(board)` and the import of `fire` in `engine/tests/test_blocked_request.py`, and the `if event == "prompt":` branch of `adhoc.deliver`, whose `always=` argument tests `run.get("pipeline")` and the marker file.
- Takes from the code: `adhoc.answer_blocked(run)`, which `runs.flush` already calls for any run whose `run.json` has `blocked_request`. Step 3 changes only when it drops that mark. It types an answer into the pane and moves `asking` to `revising`, or archives the run on `Stop the run`, or ends the question stale when the run left `asking`.
- Takes from the code: `bridge.settle`, which the hook of a prompt typed in the pane calls. It ends the run's open questions as stale at once, before the saved prompt is delivered. It needs no change.
- Gives: nothing to a later task.

**Pattern to follow:** the small job's path through `with_blocked_request` and `answer_blocked` (PR #516). Pipeline runs now take the same path. Do not add a second one.

**What must stay true:**
- The human is asked, never the run's orchestrator (the pipeline's own agent): the request has no `holder`. No code reads an orchestrator's answer after a pipeline's step `finished`.
- A pipeline's prompt leaves another wait card open when no Blocked request is open. The `blocked_request` mark in `run.json` does not prove that one is open: `with_blocked_request` sets it before the move, and a failed move leaves it there.
- No new `MOVES` row. If a test says the engine makes a move the table does not list, stop and write that in `BLOCKED.md`.

**Step 1. Write the failing tests.** Add this at the end of `engine/tests/test_blocked_request.py`, after two empty lines. The fixture opens the other card as `conflicts.tell` does, with no move of the run's state:

```python
# Issue #171: the note arrives while another wait card is open. A run has one wait card, so the question carries the note.

@pytest.fixture(params=[False, True], ids=["small-job", "pipeline"])
def behind(request, note, board, monkeypatch):  # noqa: F811 - note, board: fixtures
    """The open Blocked request of a sent-back coder whose stop found another wait card open."""
    revising(request.param)
    events.open_wait(runs.run_dir(CARD), adhoc.as_link(runs.load(CARD)), "Muster is stuck on the merge conflicts of x.",
                     f"{CARD}:conflicts:x")  # as conflicts.tell opens it: no move
    other = runs.wait_card(runs.run_dir(CARD))
    note.write_text(NOTE)
    flush_stop(monkeypatch)
    assert runs.pending(CARD) == [] and runs.wait_card(runs.run_dir(CARD)) == other and wait_cards(board) == ["blocked"]
    assert states.stored(CARD)["name"] == "asking"
    [req] = blocked("open")
    return req


def test_a_note_behind_another_wait_card_reaches_the_human_whole(behind):
    text = behind["questions"][0]["text"]
    assert behind["held"] and not behind.get("holder") and all(line in text for line in NOTE.splitlines())
    runs.flush()  # never two
    assert [r["id"] for r in blocked()] == [behind["id"]] and runs.load(CARD)["blocked_request"]


def test_a_typed_answer_behind_another_wait_card_resumes_the_revision(behind, board, note, monkeypatch):  # noqa: F811
    sent = []

    def pane_takes(rid, run, text, since=0):  # the pane's prompt hook marks the typed words, as the real one does
        sent.append(text)
        progress.touch(CARD, "prompt")
        os.utime(progress.activity(CARD) / "prompt", (time.time() + 5,) * 2)
    monkeypatch.setattr(decisions, "type_prompt", pane_takes)
    answer(behind, "Take A")
    runs.flush()
    assert sent == ["Take A"] and states.stored(CARD)["name"] == "revising" and wait_cards(board) == ["archived"]
    assert [(r["status"], r["outcome"]) for r in blocked()] == [("done", adhoc.SENT)]
    assert "blocked_request" not in runs.load(CARD)


def test_stop_the_run_behind_another_wait_card_archives_the_run(behind, board, typed):  # noqa: F811
    answer(behind, "Stop the run")
    runs.flush()
    assert typed == [] and states.stored(CARD)["name"] == "gone"
    assert board["cards"][CARD] == "archived" and wait_cards(board) == ["archived"]
    assert [(r["status"], r["outcome"]) for r in blocked()] == [("done", adhoc.STOPPED)]


def test_a_prompt_in_the_pane_behind_another_wait_card_answers_the_note(behind, board, typed, monkeypatch):  # noqa: F811
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")  # its hook ends the question, and saves the prompt
    runs.flush()  # not runs.drain: the flush looks at the question before it delivers the prompt
    assert states.stored(CARD)["name"] == "revising" and wait_cards(board) == ["archived"]
    runs.flush()
    assert [r["status"] for r in blocked()] == ["stale"] and typed == [] and "blocked_request" not in runs.load(CARD)


def test_a_finished_pipelines_prompt_leaves_another_wait_card_open_when_no_note_asks(note, board, monkeypatch):  # noqa: F811
    revising(True)
    events.open_wait(runs.run_dir(CARD), adhoc.as_link(runs.load(CARD)), "Muster is stuck on the merge conflicts of x.",
                     f"{CARD}:conflicts:x")
    states.write_state(CARD, name="asking")  # the records read asking while the card is open
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")
    runs.drain(CARD)
    assert wait_cards(board) == ["blocked"] and states.stored(CARD)["name"] == "asking"


def test_a_question_that_was_not_saved_makes_a_prompt_close_no_other_card(note, board, monkeypatch):  # noqa: F811
    """The mark is set before the move that makes the request. The move fails, so the mark stays with no request."""
    revising(True)
    events.open_wait(runs.run_dir(CARD), adhoc.as_link(runs.load(CARD)), "Muster is stuck on the merge conflicts of x.",
                     f"{CARD}:conflicts:x")
    note.write_text(NOTE)
    fire(monkeypatch, "stop")
    fire(monkeypatch, "prompt", hook_event_name="UserPromptSubmit")

    def fails(*a, **k):
        raise OSError("disk full")
    with monkeypatch.context() as broken:
        broken.setattr(decisions, "create", fails)
        runs.drain(CARD)
    assert runs.load(CARD)["blocked_request"] and blocked() == [] and runs.pending(CARD) == []
    assert wait_cards(board) == ["blocked"] and states.stored(CARD)["name"] == "revising"
```

In `engine/tests/test_state_walk.py`, add this directly above `def test_asking_after_a_revision_to_finished_in_one_flush(`. These walks drive a real pipeline run, not a role run with a `pipeline` key. They cover a typed answer, `Stop the run` and a prompt in the pane:

```python
def blocked_behind(p, tmp_path, monkeypatch):
    """A real pipeline run's sent-back coder whose note arrives while a merge conflict notice is open: (that notice's
    wait card, the Blocked request). Issue #171."""
    from pathlib import Path

    from muster import events

    sent_back_run(p, tmp_path)
    card = p["card"]
    events.open_wait(runs.run_dir(card), adhoc.as_link(run(p)), "Muster is stuck on the merge conflicts of x.",
                     f"{card}:conflicts:x")  # as conflicts.tell opens it: no move
    other = runs.wait_card(runs.run_dir(card))
    (Path(run(p)["worktree"]) / "BLOCKED.md").write_text("I cannot edit the pull request body\n")
    stop_hook(p, monkeypatch)
    [req] = adhoc.blocked_questions(card, "open")
    assert run(p)["pipeline"] and other and runs.wait_card(runs.run_dir(card)) == other and state_of(card) == "asking"
    assert "I cannot edit the pull request body" in req["questions"][0]["text"]
    return other, req


def answer_note(req, value):
    """What muster decisions answer does for one question."""
    from muster import gateway

    decisions.answer_part(req["id"], 0, gateway.shape(req, 0, value), 1, lambda parts: gateway.compose(req, parts))


@pytest.mark.parametrize("behind", [False, True], ids=["own-wait-card", "another-wait-card"])
def test_a_finished_pipelines_blocked_coder_asks_and_a_typed_answer_resumes_it(ship, tmp_path, monkeypatch, behind):
    from pathlib import Path

    card, typed = ship["card"], []
    if behind:
        req = blocked_behind(ship, tmp_path, monkeypatch)[1]
    else:
        blocked_revision(ship, tmp_path, monkeypatch)
        [req] = adhoc.blocked_questions(card, "open")

    def pane_takes(rid, to, text, since=0):
        (Path(run(ship)["worktree"]) / "BLOCKED.md").unlink()  # the agent goes on: its note is gone
        prompt_hook(ship, monkeypatch, text)
        typed.append((to["pane"], text))
    monkeypatch.setattr(decisions, "type_prompt", pane_takes)
    answer_note(req, "Leave the body")
    runs.flush()
    assert typed == [(run(ship)["pane"], "Leave the body")] and state_of(card) == "revising"
    assert states.stored(card)["name"] == "revising" and runs.wait_card(runs.run_dir(card)) is None
    assert decisions.load(req["id"])["status"] == "done"


def test_stop_the_run_on_a_finished_pipelines_blocked_coder_archives_it(ship, tmp_path, monkeypatch):
    other, req = blocked_behind(ship, tmp_path, monkeypatch)
    answer_note(req, adhoc.STOP)
    runs.flush()
    card = ship["card"]
    assert state_of(card) == "gone" and states.stored(card)["name"] == "gone"
    assert ship["board"]["cards"][card] == "archived" and ship["board"]["cards"][other] == "archived"
    assert decisions.load(req["id"])["outcome"] == adhoc.STOPPED


def test_a_prompt_in_the_pane_answers_a_finished_pipelines_blocked_coder(ship, tmp_path, monkeypatch):
    from pathlib import Path

    other, req = blocked_behind(ship, tmp_path, monkeypatch)
    card = ship["card"]
    (Path(run(ship)["worktree"]) / "BLOCKED.md").unlink()  # the agent goes on: its note is gone
    prompt_hook(ship, monkeypatch)  # its hook ends the question, and saves the prompt
    runs.flush()  # not runs.drain: the flush looks at the question before it delivers the prompt
    assert state_of(card) == "revising" and states.stored(card)["name"] == "revising"
    assert runs.wait_card(runs.run_dir(card)) is None and ship["board"]["cards"][other] == "archived"
    runs.flush()
    assert decisions.load(req["id"])["status"] == "stale" and state_of(card) == "revising"
    assert "blocked_request" not in run(ship)
```

Run `bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_state_walk.py` before you change any other code. The `pipeline` cases that use the `behind` fixture and the four new walks must fail, because there is no Blocked request. The `small-job` cases pass already, and so does the test of a prompt with no note. `test_a_question_that_was_not_saved_makes_a_prompt_close_no_other_card` fails too: nothing sets the mark yet.

**Step 2. Let a pipeline run ask.** In `engine/muster/adhoc.py`, change the docstring and the first check of `with_blocked_request`. The rest of the function stays:

```python
def with_blocked_request(run, args, names):
    """args and names of a move to asking, plus the held question for the role's note, when it has one and none is
    open or answered. A finished pipeline run's sent-back coder gets it too: another wait card can hide the note's own
    (issue #171). Checked here, not in the effect: a replayed move makes a request with a new id."""
    if not run.get("role") or blocked_questions(run["card"], "open", "answered"):
        return args, names
```

This reaches only a sent-back coder of a pipeline run. While the pipeline still works, `deliver` returns before this code for `stop`, `idle` and `session-end`, and the pipeline asks its own questions.

Run both test files again. Two tests still fail, and in both the run stays `asking`: the `pipeline` case of `test_a_prompt_in_the_pane_behind_another_wait_card_answers_the_note`, and the walk `test_a_prompt_in_the_pane_answers_a_finished_pipelines_blocked_coder`.

**Step 3. Let a prompt answer the note.** In `adhoc.deliver`, replace the body of `if event == "prompt":` with:

```python
    if event == "prompt":
        # A pipeline owns its wait card (pipeline.page, answered), but not the one a blocked note opened. With no marker
        # there is no card to own: a stop that failed to open one still left a revision asking (issue #171). When
        # the run asks with a Blocked request, the prompt answers the note, whatever card is open, as a typed answer does
        # (answer_blocked). An open request is no test: the prompt's own hook ended it already (bridge.settle). The mark
        # alone is none either: a move that failed leaves it, and the stored state is then not asking. Both are read from
        # the disk, as a stop of this same drain may have changed them.
        asks = runs.load(card).get("blocked_request") and (states.stored(card) or {}).get("name") == "asking"
        close_note_wait(run, directory, event,
                        always=not run.get("pipeline") or not (directory / core.WAIT_KIND).exists() or bool(asks))
        return None
```

Use `runs.load(card)`, not `run`: `runs.drain` loads `run` once, before it delivers the first event. Keep both checks. With the mark alone, a move that failed would make the prompt close a card that is not the note's.

In `answer_blocked`, the flush must not drop the mark before the saved prompt is delivered. The hook of a prompt typed in the pane ends the open question at once (`bridge.settle`) and only saves the prompt. `runs.flush` then calls `answer_blocked` before `runs.drain`. Replace the first `if not asked:` block with:

```python
    if not asked:
        if not runs.pending(card):  # a prompt in the pane ended the request (bridge.settle): its delivery reads the mark
            mark_blocked(card, False)
        return
```

The next flush drops the mark, when nothing is queued.

In the docstring of `close_note_wait`, replace the two lines that start with `Cut test:` and end with `swallows the next block.` with:

```python
    Cut test: a prompt closes any wait, but a finished pipeline's prompt closes none unless its coder's Blocked request is
    open (deliver), and a block cleared by a later turn sends no prompt it would be closed by. That wait would stay
    open, and its marker swallows the next block.
```

**Step 4. Run the design's own script.** It must print `repro: the bug is gone`:

```sh
sed -n '/^~\{4\}sh$/,/^~\{4\}$/p' docs/decisions/2026-12-11-a-failed-stop-keeps-its-blocked-note.md | sed '1d;$d' > "${TMPDIR:-/tmp}/repro171.sh" && test -s "${TMPDIR:-/tmp}/repro171.sh" && bash "${TMPDIR:-/tmp}/repro171.sh"
```

**Step 5.** Run `cd engine && .venv/bin/ruff check muster tests`, then the Verify command.

**Verify:** `bash scripts/test-engine.sh tests/test_blocked_request.py tests/test_blocked_revision.py tests/test_revision_retry.py tests/test_state_walk.py`

## Not in this plan

- **A question that could not be saved, for example on a full disk.** `states.finish` keeps that unfinished move and `states.settle` tries it again at the next flush, also when the human typed in the pane in between. The question can then come late. This is how every move with a request works today, for every kind of run. The design asks for a change in `runs.drain` and `adhoc.py` only. The next stop, or an answer to the question, ends it.
