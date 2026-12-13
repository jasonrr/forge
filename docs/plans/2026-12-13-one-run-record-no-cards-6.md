# Plan: no card is written to tell or ask a person (pull request 3 of 3, part 2)

**Goal:** After this plan a card is only the thing a run id comes from. The engine still creates three cards (a Sandboxed run's, a Full access run's and an approved issue's), because the run id comes from them until part 3, and archives each one when its run or its record ends. Nothing else is written on any card, and no other card is made: no notice card, review card, Activate card, "design needed" cue card, cleanup warning card or wait card, and no complete, block, unblock or comment on a run card. The board (`muster/files_backend.py`) can only create, show and archive, and a guard test holds that.

**Design:** `docs/decisions/2026-12-12-one-run-record-no-cards.md` (points 5 and 9: "Pull request 3 ships in three parts too: Hermes mode ends (part 1), no card is written to tell or ask a person (part 2), and the engine makes the run id and the board is deleted (part 3).")

**Branch:** `feat/one-run-record-no-cards-6`

**Verify the whole feature:** `bash scripts/test-engine.sh -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/*.test.js home/*.test.js && node --test show/*.test.mjs && bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/session-start.test.sh && bash scripts/test-engine.test.sh && bash scripts/publish.test.sh`

**Where this stands.** Pull requests 1 and 2 of the design are merged (#541, #547, #549, #551), and part 1 of pull request 3 (#553): the engine reads no decision from a card, and `muster` is the one command. Each fact a card held has a record: run.json `"blocked"` and the stored state (the run card's status), the request of kind `wait` (the wait card), run.json `"review_due"` (the review card), run.json `"activation"` (the Activate card), `intake/<id>/needed.json` (the cue card), the request of kind `cleanup` (the cleanup warning card), run.json `"problems"` and `runs/<run>/state-told` (the notice cards), and `intake/<id>/start-failed.json` (a blocked issue card). The cards are still written as copies. This plan stops the copies. Part 3 makes the engine make the run id, and deletes the board, the carries and the glossary words.

**Followed:** the plan of part 1 (its form, its rules and its Verify lines), `docs/learnings.md` from "one-run-record-no-cards (PR #541)" to the end (each task searches the siblings of what it deletes, moves each deleted assert to its record, names the test of each kept behaviour, searches the texts that tell a person about a deleted write, and keeps a kill point at each request), and `docs/decisions/2026-12-10-one-stored-run-state.md` (an effect keeps its name while a saved move can name it).

**What the old records do after the change.** Runs are live when this merges. A wait request with `"card"`: `events.close_wait` ends the request and runs no card command; the old card stays blocked and nothing reads it. `warned[<key>]["card"]` in the cleanup state: `cleanup.end_warning` ends the request and leaves the card. `intake/<id>/needed.json` with `"cue"`: `intake.close_needed` archives the issue card only; `intake.waiting` reads `"cued"` as before. `runs/<run>/activity/activation` with two words: `progress.py` reads word 1 only, and `decisions.activated` no longer reads word 2. A saved move whose args hold `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`: the effects ignore the key. A request with `"untold": true` and the files of `release/untold/`: read by nothing. None of these raises.

**One key is added (decided in this plan).** The coordinator read the pane of a run from the `muster links:` comment on the run's card, to send a message that the human asked it to send. The comment goes in Task 1, so the row of a run in `muster status --json` gets the key `"pane"` in the same task. `"api"` stays 3: no key changes or goes. The design says the status keeps every key; it does not name this added one, so Task 1's deviation line names it.

## Task 1
**Nothing is written on a run card but its archive**

**Exists because:** `effects.set_card`, `events.blocked` and `launcher.report_failure` still complete, block, unblock and comment on a run card, and `adhoc.relaunch`, `pipeline.ensure_sessions` and `cleanup.retired` still comment on it. Since pull request 2 no code reads these writes to decide (run.json `"blocked"` and the stored state hold the facts), so each one is a second copy that can only differ from the record.

**Model:** opus

**Files:** `muster/effects.py` (`set_card`), `muster/events.py` (`blocked`), `muster/launcher.py` (`report_failure`), `muster/intake.py` (`start_failed`), `muster/adhoc.py` (`completion`, `deliver`, `relaunch`), `muster/pipeline.py` (`ensure_sessions`), `muster/cleanup.py` (`retired` and its caller), `muster/core.py` (`LINKS_PREFIX`), `muster/decisions.py` (the docstring of `complete_skipped`), `muster/states.py` (the words of eight `MOVES` rows), `muster/status.py` (the two builders of a run's row), `herdr/mods/forge/contract.test.js` (`RUN`), `engine/tests/contract/status/` (the run rows of its fixtures), `docs/muster/reference.md` at the repository root (the list of a row's keys), `tests/test_status.py`, `tests/test_no_card_read.py`, and the tests that assert one of these writes (today mostly `tests/test_runs.py`, `test_launch.py`, `test_role_runs.py`, `test_pipeline_runs.py`, `test_pipeline_loop.py`, `test_pipeline_design.py`, `test_pipeline_bug.py`, `test_pipeline_branch.py`, `test_pipeline_unfixed.py`, `test_revision_retry.py`, `test_events.py`, `test_cleanup.py`, `test_core.py`, `test_orchestrator_hold.py`, `test_review_end.py`, `test_state_walk.py`).

**Interfaces:** `effects.set_card(card, args, n)` keeps its name and its args. After this task it keeps run.json `"blocked"` as now and archives the run's card for `args["status"] == "archived"`; it reads no other arg. `cleanup.retired(run_card, reason)` loses its third parameter. `launcher.report_failure(card, step, error)` keeps its signature and writes only run.json. The row of a run in `muster status --json` gets one key, `"pane"`, right after `"worktree"`: the pane of a Sandboxed run's agent (run.json `"pane"`), and null for a Full access run. Tasks 2 to 5 do not touch these functions, but Task 5, which changes other lines of `adhoc.deliver` (its `wait_copy` returns and its `bridged` arguments).

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. In `tests/test_runs.py` find the tests of a session that ends with no pull request, of a launch that fails, and of a pipeline that finishes (`rg -n 'calls\(.*"(block|complete|unblock|comment)"' engine/tests` lists the asserts). Change two of them now so they fail on the old code: in a launch-failure test assert `calls(board, "block") == []` beside its assert of `states.blocked(card)`; in a test of a finished pipeline assert `calls(board, "complete") == []`. Run them and see them fail.
2. `muster/effects.py`, `set_card` (near line 37). Replace the body after the block lines with the archive alone, and the docstring with the new one:

```python
@effect("checked")
def set_card(card, args, n):
    """Two things only. For a run with a stored state it keeps run.json "blocked": set from args "kind" (default
    needs_input) and "text" when args["status"] is "blocked" and the run is active, cleared by every other status. For
    args["status"] "archived" it archives the run's card: that frees the card's idempotency key for a later launch on
    the same repository and branch (adhoc.launch_run); a card the board lost is nothing to archive. The name stays
    until pull request 3, part 3: a move cut off before this change names it in its journal."""
    from . import core, events, states  # lazy: see the module docstring

    status = args["status"]
    if states.name_of(card) is not None:  # set from active only, cleared by any other status
        if status != "blocked":
            states.block(card, None)
        elif states.standing(card) == "active":
            states.block(card, {"kind": args.get("kind") or "needs_input", "text": args["text"]})
    if status != "archived":
        return
    try:
        if events.status(card) == "archived":
            return
    except core.CommandError as error:
        if "no such task" in str(error):  # a card deleted by hand: nothing to archive
            return
        raise
    core.kanban("archive", card, timeout=60)
```

3. `muster/events.py`, `blocked` (near line 281): delete the line `core.kanban("block", "--kind", "needs_input", card, why)`; the docstring says "the run blocked with the reason (run.json "blocked"), once".
4. `muster/launcher.py`, `report_failure` (near line 539). It writes only run.json:

```python
def report_failure(card, step, error):
    """Tell the human once, in run.json. A run in launching moves to launch-failed. Another active run is blocked
    (capability: setup trouble). A run already blocked keeps its block with the new text. An ended run, and a card with
    no stored state (an intake record's: its "start failed" record says it), get nothing here."""
    text = trouble(step, error)
    standing = states.standing(card)
    if standing is None:
        return
    if states.name_of(card) == "launching":
        states.move(card, "launch-failed", {"status": "blocked", "kind": "capability", "text": text}, ["set_card"])
    elif standing == "active":
        states.block(card, {"kind": "capability", "text": text})
    elif standing == "blocked":
        states.block(card, {**(states.blocked(card) or {"kind": "capability"}), "text": "Recovery failed again. " + text})
```

   Why the intake branch goes and no read breaks: the block of an issue card was read only by `launcher.card_status` at `adhoc.launch_run` (near line 962, it wants `ready`) and `intake.issue_card` (near line 138, it skips `done` and `archived`, never `blocked`). Since pull request 2 a start that failed is the record `intake/<id>/start-failed.json` (`intake.start_failed`), which is a row of `blocked` and stops the next tick from starting the same event (`intake.intake` reads `start_failure`). An issue card that an older muster blocked stays blocked and `launch_run` refuses it as before.
5. `muster/intake.py`, `start_failed` (near line 306): delete the last `with contextlib.suppress(*runs.ERRORS):` block that calls `launcher.report_failure`; the record above it is the whole report. Correct its docstring. Delete the import of `launcher` or `contextlib` only if nothing else in the file uses it.
6. The run's links comment and the retire comment. `muster/adhoc.py` `relaunch` (near line 786): delete the `try` block that comments `core.LINKS_PREFIX` and its comment line; `return run` stays. `muster/pipeline.py` `ensure_sessions` (near line 757): delete the block `if state["seq"] == 1 and own(rec):` with its `try`. `muster/core.py`: delete `LINKS_PREFIX` (near line 26). `muster/cleanup.py` `retired` (near line 928): delete the parameter `comment` and the `core.kanban("comment", ...)` call; `mark_retired(run_card, reason)` stays as the first line, so the once-only mark is still written. At its caller (near line 1028) drop the argument, and the local that built it when nothing else reads it. Tests: `tests/test_runs.py` near line 500 asserts the links comment: assert instead the same keys of `runs.load(card)` (`pane`, `workspace`, `worktree`) when the test does not already; `tests/test_orchestrator_hold.py` near line 327 asserts that no links comment names the orchestrator: delete that assert, as nothing comments now. `tests/test_runs.py` near line 1460 and `tests/test_review_end.py` near line 66 call `cleanup.retired` with three arguments: give two.
   **The pane goes into the run's row, in the same commit** (a reader gets its new source before its old one goes). The coordinator skill reads the pane of a run from the `muster links:` comment ("Message a running agent" in `engine/skills/coordinate/SKILL.md`; Task 7 changes its words). In `muster/status.py` add the key `"pane"` right after `"worktree"` in both builders of a row: `entry` (near line 107, a Sandboxed run) gets `"pane": rec.get("pane")`, and the Full access row (near line 59) gets `"pane": None` (a Full access run takes a message through `muster reply`). Test first: in `tests/test_status.py` assert that the row of a Sandboxed run has `pane` equal to run.json's `"pane"`, and see it fail. Then add `"pane"` after `"worktree"` in `RUN` of `herdr/mods/forge/contract.test.js` (near line 76; read `herdr/mods/forge/AGENTS.md` first), in each run row of the fixtures under `engine/tests/contract/status/` (`files.json`, `release.json`, and `unknown-api.json` when it has run rows; the value is what the test that makes the fixture gives the run, `tests/test_status.py` near lines 173 and 199, or null), and in each test that pins a whole row (`rg -n '"worktree_own"' engine/tests herdr/mods/forge home` finds them). In `docs/muster/reference.md` at the repository root (near line 523, the list of a row's keys) add after `worktree`: "`pane` (the pane of a Sandboxed run's agent, as its multiplexer names it; null for a Full access run)". `"api"` stays 3. No file under `herdr/mods/forge/` or `home/` but `contract.test.js` changes, unless a test there pins the keys of a row. The deviation line of this task says: "the row of a run gets the key pane, which the links comment held".
7. The move args that only the card read. `adhoc.completion` (near line 130) puts `"wake": not merged, "event": "complete"` into the args, and `adhoc.deliver` (near line 296) puts `"ping": True, "event": event`: delete `"wake"` and `"ping"`. Keep `"event"` where another effect of the same move reads it (`close_wait` reads `args.get("event")`): `adhoc.completion` and `adhoc.report_completion` keep it. In `adhoc.deliver` (near line 296) the move's only effect is `set_card`, so `"event"` goes there too; `"status"` and `"text"` stay (they make run.json `"blocked"`). `adhoc.report_completion` (near line 740) loses its `"text"`: for the status `done` nothing reads it. Correct the docstring ("the card completes with the report's path" is no longer true: the path is the debugger role's first output, `roles.get("debugger")`). Correct the docstrings of `adhoc.completion` and `decisions.complete_skipped` (near line 1142: it completes the run so that its block is cleared and its wait closed, not its card).
8. `muster/states.py` `MOVES`: correct the words of these rows only (the pair stays):
   - `("launching", "launch-failed", ...)`: "The launch raised. After: run.json blocked is set, kind capability."
   - `("launch-failed", "working", ...)`: "... launched is saved, and run.json blocked is cleared. The run is never seen in launching again."
   - `("working", "finished", ...)`: "The last step passed, the pull request is ready and read back, and run.json blocked is cleared. After: verdict.head is the pull request's head."
   - `("working", "finished-skipped", ...)`: "... After: the pull request is a draft and run.json blocked is set."
   - `("working", "stopped", ...)`: "... After: sessions are closed, run.json blocked is set, a pull request stays a draft, the work so far is kept."
   - the two `("deciding-merge", ...)` rows that say "the run card is done": "run.json blocked is cleared".
   - `("any", "gone", ...)`: "The human archived the run (muster archive), or answered Stop the run to a blocked coder's question. A live session after that is a problem."
9. `tests/test_no_card_read.py`, `test_the_hook_path_and_recover_read_no_run_card`: keep `"states.standing(" in source("launcher", "report_failure")`; change its comment to "an intake record's card gets nothing". Add to `test_standing_and_the_block_exist`: `assert "kanban(\"complete\"" not in source("effects", "set_card") and "kanban(\"block\"" not in source("effects", "set_card")`.
10. The tests. Run `rg -n -e 'calls\([a-z_]+, "(complete|block|unblock|comment)"' -e 'board\["(cards|comments|blocks)"\]' -e 'Recovery failed again' -e 'LINKS_PREFIX' engine/tests` and handle each hit by the rule "A test". A run card's status `done` was the end of a step: assert the stored state (`finished`, `ended`) and `states.blocked(card) is None`. A run card's status `blocked` and its last comment: assert `states.blocked(card)` (its `kind` and `text`). A run card that is `ready` again after recover: assert `states.blocked(card) is None`. A run card's `archived` stays as it is: the archive is still written. In `tests/test_state_walk.py` the single walks assert a run card's status (today near lines 201, 210, 288, 302, 331, 341, 680, 767 and 780; find them by `rg -n 'board\["cards"\]' engine/tests/test_state_walk.py`): move each to run.json `"blocked"` or the stored state. The table of `tests/test_crash_walk.py`'s docstring says "run card done": write "the block cleared" for those probes; their kill points (`pipeline.save`, `progress.touch`) do not change.
11. Search: `rg -n -e '"complete"' -e '"block"' -e '"unblock"' -e '"comment"' engine/muster` shows no `core.kanban` call with one of these verbs outside `muster/cards.py` (Task 4), `muster/events.py` `copy_wait` (Task 5), `muster/decisions.py` `activated` (Task 3) and `muster/files_backend.py` (Task 6).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_runs.py tests/test_events.py tests/test_launch.py tests/test_role_runs.py tests/test_pipeline_runs.py tests/test_pipeline_loop.py tests/test_pipeline_design.py tests/test_pipeline_bug.py tests/test_pipeline_branch.py tests/test_pipeline_unfixed.py tests/test_revision_retry.py tests/test_cleanup.py tests/test_core.py tests/test_orchestrator_hold.py tests/test_review_end.py tests/test_state_walk.py tests/test_crash_walk.py tests/test_move_crash_walk.py tests/test_fail_forever_walk.py tests/test_github_walk.py tests/test_moves_pipeline.py tests/test_moves_hooks.py tests/test_status.py tests/test_contract.py -q && (cd engine && uv run ruff check muster tests) && ! rg -n -F 'LINKS_PREFIX' engine/muster engine/tests && node --test herdr/mods/forge/*.test.js home/*.test.js`

## Task 2
**No notice card: a run problem, a stuck run, a landed conflict and a release are told by the records alone**

**Exists because:** `states.notify`, `states.problem`, `conflicts.land`, `release.notice` (through `release.tell`, `release.retell`, `release.tell_about` and `release.merges`) and `decisions.ruled_notice` post a notice card that nobody reads: the design (point 5) says "Notice cards (released, landed, a run problem): not posted. The run's row and `problems` already say it." The release queue `release/untold/` and the request field `untold` exist only to post such a card again.

**Model:** opus

**Files:** `muster/states.py` (`notify`, `problem`, `told`'s docstring, `key`'s docstring), `muster/conflicts.py` (`land`), `muster/release.py` (`notice`, `untold`, `tell`, `retell`, `judged`, `merges`, `tell_about` and its four callers, `PASSES`), `muster/decisions.py` (`ruled_notice` and its two callers), and the tests that assert a notice card (today `tests/test_states.py`, `test_quiet_run.py`, `test_move.py`, `test_tries.py`, `test_stored_state.py`, `test_status.py`, `test_conflicts.py`, `test_release.py`, `test_release_decisions.py`, `test_orchestrator_merge.py`, `test_decisions.py`, `test_fail_forever_walk.py`).

**Interfaces:** `states.told(card)` and the file `runs/<run>/state-told` stay, with the same keys: `status.entry` (`muster/status.py` near line 92) shows the line of a `differs` or `stuck` problem only when its key is in `told`, and `states.check` (near lines 557 and 565) reads it so a told row does not flap. Only the card goes. `states.notify` and `states.problem` keep their signatures. `cards.post` keeps its other callers until Task 4.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. In `tests/test_states.py` find a test of a stuck state that the sweep tells (`rg -n 'told|notice' engine/tests/test_states.py`). Assert that after the tell no card exists (`files_backend.cards` or the fake board has no card with a key that starts with `state:`) and that `states.key(card, state, "stuck") in states.told(card)`. See it fail on the old code.
2. `muster/states.py`, `notify` (near line 570). Keep the run-problem branch (`orphan`, `open-agent`, `differs`) as it is. For the other kinds (`stuck`) the card post goes and the told key stays:

```python
        if k in told(card):
            return
        with open(told_path(card), "a") as out:  # status shows the line of a told problem (status.entry)
            out.write(k + "\n")
```

   Delete the locals that only the card used (`worktree`) and the import of `cards`; keep `title` and `line` where the run-problem branch reads them. Docstring: "Tell a problem once: a run problem is recorded in run.json "problems"; a stuck state's key goes into told(), and from then on status shows its line. Never raises."
3. `states.problem` (near line 879): delete the `cards.post` call and its import; the key is written to `told_path(card)` when it is not in `told(card)`, as now, in the same `try`. Docstring: "Record a run problem once in run.json's problems, and its key in told() (status reads both, #392). Never raises after the record." Correct the docstrings of `key` ("the key of a told problem") and `told` (it no longer stops a card: it says what was told, once).
4. `muster/conflicts.py`, `land` (near line 176): delete the comment "The review card is for the coordinator agent. This one is for the human..." and the `cards.post(cards.TELL, ... f"landed:..."...)` call with the `pr` local when nothing else reads it. `end(run, state, landed=True)` stays. Delete the import of `cards` when unused.
5. `muster/release.py`: delete `notice` (near line 135), `untold`, `tell`, `retell` (near lines 1099 to 1125) and `tell_about` (near line 1298). At each caller of `tell_about` (near lines 822, 1347, 1374 and 1685) delete the call and each local or record key that only fed it: near line 822 the whole `if now - first["ci_since"] > DEPLOY_WAIT and not first.get("ci_told"):` block with `first` and `ci_told` when nothing else reads them (`rg -n ci_told engine/muster`); in `settle` near line 1340 the `line`/`what` locals when nothing else reads them. `PASSES = [merges, retell]` becomes `PASSES = [merges]` (the `append` and `insert` lines after it stay). In `judged` drop `untold=True` from the `decisions.update` call and the docstring's words about the notice. In `merges` delete the `if req["status"] == "open" and req.get("untold") and notice(...)` block. A request that an older muster saved with `"untold": true` is read by nothing now; the files left in `release/untold/` are read by nothing. Delete the import of `cards` and of `hashlib` when unused.
6. `muster/decisions.py`: delete `ruled_notice` (near line 1221) and its two calls (near lines 1126 and 1505, each `if by_rule: ruled_notice(req, head)`); keep `by_rule` where something else reads it.
7. Tests, by the rule "A test": `rg -n -e 'notice' -e 'landed:' -e 'state:' -e 'problem:' -e 'TELL' -e 'retell' -e 'untold' -e 'ruled_notice' engine/tests`. A test of a problem keeps its asserts of run.json `problems` and of `told`; an assert of the notice card goes. `tests/test_release_decisions.py` near line 355 asserts `release.retell in release.PASSES`: delete that assert, and the test when it has no other. `tests/test_release.py` near lines 433 to 444 tests `release.notice`: delete those tests. `tests/test_orchestrator_merge.py` near line 126 calls `decisions.ruled_notice`: the test goes when its subject is the notice; a merge it also asserts keeps its assert. `tests/test_conflicts.py`: a landed conflict keeps its asserts of the run's move to gone and the review that is due. `tests/test_fail_forever_walk.py`: the helper `posts` (near line 262) counts the calls of `cards.post`, to prove that the state check tells an `orphan` problem and an `open-agent` problem once (the two fixtures near lines 298 and 319, and the checks near lines 304 and 325). Nothing is posted now, so make it count what is told: the helper still sets `states.notify` to `REAL_NOTIFY`, and each check reads, after all the flushes, the keys of that problem in `states.told(card)` and its entries in run.json `problems` when the run has a record, and raises when the key `state:<card>:orphan` (or `state:<card>:open-agent`) is not there exactly once. The other asserts of the two tests stay. Correct the line of the file's docstring near line 28 ("posts its notice card once").
8. Search: `rg -n -e 'cards\.(post|TELL)' engine/muster` shows only `muster/cleanup.py`, `muster/decisions.py`, `muster/effects.py` and `muster/intake.py`.

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py tests/test_quiet_run.py tests/test_move.py tests/test_tries.py tests/test_stored_state.py tests/test_status.py tests/test_conflicts.py tests/test_release.py tests/test_release_decisions.py tests/test_orchestrator_merge.py tests/test_decisions.py tests/test_fail_forever_walk.py tests/test_state_walk.py tests/test_crash_walk.py tests/test_notice_cards.py -q && (cd engine && uv run ruff check muster tests) && ! rg -n -e 'cards\.TELL' -e 'def retell' -e 'def ruled_notice' engine/muster`

## Task 3
**No review card, no Activate card and no "design needed" cue card**

**Exists because:** `decisions.review_card`, `effects.post_review`, `decisions.handoff` and `intake.need_design` still post a card for the coordinator or the person, and `effects.end_reviews`, `decisions.superseded`, `cleanup.resolve` and `cleanup.end_left_reviews` still archive review cards, and `decisions.activated` still completes the Activate card. Since pull request 2 the records hold each fact (run.json `"review_due"`, run.json `"activation"`, `intake/<id>/needed.json`), and the lists read only them.

**Model:** opus

**Files:** `muster/decisions.py` (`review_card`, `superseded`, `merged`, `handoff`, `activated`, the section comment near line 1253), `muster/effects.py` (`post_review`, `end_reviews`), `muster/cleanup.py` (`resolve` near line 1090, `end_left_reviews` and its call near line 1264), `muster/intake.py` (`need_design`, `close_needed`, `waiting`'s docstring, the printed word "design-needed card"), `muster/progress.py` (the final line near line 198), `muster/cards.py` (`end_reviews`), `muster/states.py` (the words of four `MOVES` rows), `prompts/design-needed-cue.md` (deleted), `prompts/README.md`, `tests/golden/design-needed-cue.txt` (deleted), `tests/test_prompts.py`, `tests/test_no_card_read.py`, and the tests that assert one of these cards (today `tests/test_review_end.py`, `test_revision_retry.py`, `test_outside_push.py`, `test_inbox.py`, `test_decisions.py`, `test_activation.py`, `test_progress.py`, `test_status.py`, `test_track_merge.py`, `test_cleanup.py`, `test_core.py`, `test_runs.py`, `test_conflicts.py`, `test_pipeline_design.py`, `test_state_walk.py`, `test_github_walk.py`).

**Interfaces:** `decisions.review_card(run_card, run, url, head, cycle, why, again=False)` keeps its signature and returns `head` (truthy, as the card id was: `adhoc.deliver` reads only that it is set, and `rereview` passes it on). The move to `finished` that it saves keeps the effects `["end_request", "post_review", "touch", "end_reviews"]` and loses the arg `"review"`. `effects.post_review` and `effects.end_reviews` keep their names. `decisions.handoff` returns the kind as now. `cards.review_key` and `cards.carry` stay (part 3).

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. In `tests/test_review_end.py` take a test of a revision that is reviewed (`rg -n 'review_due' engine/tests/test_review_end.py`) and assert that no card with a key that starts with `review:` exists after it, beside its assert of `review_due`. In `tests/test_activation.py` take a handoff test and assert that no card with a key that starts with `muster-activate:` exists and that `(progress.activity(card) / "activation").read_text() == "steps"`. See both fail.
2. `muster/effects.py`:

```python
@effect("checked")
def post_review(card, args, n):
    """The review that is due, args["due"] (run.json "review_due"), which inbox.reviews lists. A move saved before
    pull request 3, part 2 also holds args["review"], the fields of the old review card: nothing reads them."""
    from . import states  # lazy: see the module docstring

    if args.get("due"):
        states.keep(card, "review_due", args["due"])


@effect("checked")
def end_reviews(card, args, n):
    """The review that is due ends (run.json "review_due"), but the one of the commit args["keep"] (states.end_due)."""
    from . import states  # lazy: see the module docstring

    states.end_due(card, args.get("keep"))
```

3. `muster/decisions.py`, `review_card` (near line 300). Delete the dict `review`. The saved move's args lose `"review"`. Its first branch ends with `return head`, in place of `return cards.post(cards.WAKE, run_card, **review)[0]`. The second branch:

```python
    # no saved move: the touch, then the record. A pass killed between the two finds the review not yet due, and
    # touches again; the open request is what makes the next check try again.
    from . import runs  # lazy: runs imports events, which imports decisions

    first = runs.load(run_card).get("review_due") != due  # a review not yet due: as a card this call made
    if first or sendback.state(progress.mtimes(run_card)) is not None:  # a replay keeps "since", but a revision due ends (#409)
        progress.touch(run_card, "review", url)
    states.keep(run_card, "review_due", due)
    for rid, froms, to, fields in stale:
        transition(rid, tuple(froms), to, **fields)
    superseded(run_card, head)
    return head
```

   `first` is what `ended` of `cards.post` meant: a review of this head and cycle that was not due before this call (a review that ended, `null`, is new again, as an archived card was). Correct the docstring: it tells the coordinator, when it polls, through `reviews`, and returns the head. `superseded` (near line 337): delete `cards.end_reviews(run_card, head)`; its docstring and log line name the review that is due, not review cards. In `rereview` (near line 270) the comment "an outside push with no send-back gets its review card from obsolete()" says "its review". In the build check near line 417 the log line says "no review for the moved head yet".
4. `decisions.handoff` (near line 1313): delete the `if kind == "none":` branch and the `with locked(f"activate-{run_card}"):` block; after `record_activation(...)` the body is `progress.touch(run_card, "activation", kind)` and `return kind`. Docstring: it records the handoff of that head in run.json "activation" and the kind in the activity file. `activated` (near line 1337): delete the block that reads the activity file's words and comments and completes the card, and its local `summary` when unused; the JSON print stays. An activity file that an older muster wrote as `<kind> <card id>` is still read right: `progress.py` (near line 194) reads word 1 only, and nothing reads word 2 now.
5. Words that send a person to the Activate card. `decisions.merged` (near line 1236): "its steps and check are on the Activate card" becomes "its steps and check are in its activation row under blocked"; "see the Activate card" becomes "see its activation row under blocked"; "Muster could not open the Activate card yet" becomes "Muster could not record the activation yet". The section comment near line 1253 says "one activation record per merged head". `muster/progress.py` near line 193: the comment says "run.json activation is current", and the line near 198 becomes `f"✅ {pr} merged · {known}; current state in its activation row"`. Change the tests that pin these lines (today `tests/test_decisions.py` near lines 468 and 1022, `tests/test_progress.py` near lines 83 and 84, `tests/test_status.py` near line 583). A build request saved before the change keeps its old words: they are its history.
6. `muster/intake.py`, `need_design` (near line 354):

```python
def need_design(repo, issue, card, event):
    """A labelled issue that is not a bug needs a design, and a design is a conversation. Record it: inbox.reviews lists
    the record as a row of kind design-needed. "cued" says the record is whole (waiting). Safe to repeat."""
    from . import runs

    number, directory = issue["number"], core.intake_dir() / card
    try:
        with launcher.launch_lock(directory):
            core.save_json(directory / NEEDED, {"card": card, "repo": repo, "issue": number, "title": issue["title"],
                                                "event": event["id"], "cued": True})
    except runs.ERRORS as error:
        return start_failed(repo, number, card, "design-needed record", error, issue["title"], event["id"])
    print(f"{repo}#{number} task {card}: design needed")
    return True
```

   `close_needed` (near line 265): delete `archive(rec.get("cue"))`; it archives the issue card and removes the record. A record that an older muster wrote with `"cue"` keeps its cue card as it is (done, read by nothing). `waiting`'s docstring: "settled: need_design saves "cued" with the record". The printed word "design-needed card" (near lines 293 and 415, `replace_needed` and `intake`) becomes "design-needed record". Delete the import of `cards` when unused.
7. `prompts/design-needed-cue.md` had one reader, the cue card: delete it, its row in `prompts/README.md`, `tests/golden/design-needed-cue.txt`, and its line in `render` of `tests/test_prompts.py`. `test_a_placeholder_without_a_value_raises` calls `config.prompt("revision-nudge")` instead (it has the placeholders `$request` and `$why`).
8. `muster/cleanup.py`: in `resolve` (near line 1090) delete `cards.end_reviews(run_card)` and its comment; `states.end_due(run_card)` above it stays. Delete `end_left_reviews` (near line 1208) and its call near line 1264: it archived the review cards of runs that are gone, and a run that is gone has no review that is due (`states.end_due` on each move to gone, `states.py` near line 715). Delete `cards.end_reviews` in `muster/cards.py`: no caller is left. `tests/test_review_end.py`: its helper `review_card` (near line 88) made a review card with `cards.post`, for three tests. Delete `test_cleanup_ends_the_review_cards_of_a_run_already_archived` (near line 109: its subject is `end_left_reviews`). `test_an_issue_run_with_no_run_record_ends_its_review_card_too` (near line 102) has no run record, so no review can be due for it: delete it. For `test_a_run_with_no_stored_state_ends_its_review_card_when_it_is_retired` (near line 92) make the helper store a review that is due (`states.keep(card, "review_due", {"head": head, "cycle": None})`, for a card with a run record) and assert after the move that `runs.load(CARD).get("review_due") is None` and that the other run keeps its own. When the move of a run with no stored state does not end the review that is due (only `cards.end_reviews` ended its card), delete that test too: such a run has no row in `reviews` (`inbox.reviews` lists a run in `finished`). Then delete the helper when nothing calls it. Name each deleted test in the deviation line.
9. `muster/states.py` `MOVES`, the words only: `("recommended", "finished", ...)` "... the old request is stale and, for a moved head, a review is due for the new head (issue #377)."; the two `("revising", "finished", ...)` rows "After: a review is due for the new head." and "After: a review is due for that same head, and no revision is due."; `("merging", "merged", ...)` "After: the request is done; run.json activation is recorded when the change needs activation."
10. `tests/test_state_walk.py`: the autouse fixture `an_old_review_card` (near line 123) puts an old review card on the board before each move into `states.ENDS_REVIEWS` and asserts it is archived after. Delete its first lines (the guard `if "board" not in request.fixturenames:` and the read of the fixture `board`): it needs no board now, and Task 1 took the board out of some walks. Make it store an old review that is due instead: in its patched `move`, before the real move, for a card that has a run record, `states.keep(card, "review_due", {"head": "old", "cycle": None})`, and remember the card (no walk keeps the head `old`). After the walk assert for each remembered card that `runs.load(card).get("review_due") != {"head": "old", "cycle": None}`: do not assert `None`, because a walk into `finished` leaves the review of its own head due. Keep the assert that a walk into a state of `ENDS_REVIEWS` made such a move. Rename it `an_old_review_due`. Correct the comment of `states.ENDS_REVIEWS` (near line 701): "a move to one of these ends the review that is due".
11. `tests/test_no_card_read.py`, `test_the_review_list_reads_no_card`: the comment of the last assert says "the review that is due ends", not "with the run's review cards". `test_the_blocked_list_and_the_activation_come_from_records`: add `assert "kanban" not in source("decisions", "activated") and "cards.post" not in source("decisions", "handoff")`.
12. The other tests, by the rule "A test": `rg -n -e 'review:' -e 'muster-activate' -e 'design-needed:' -e '"cue"' -e 'end_reviews' -e 'end_left_reviews' -e 'Activate card' engine/tests`. `tests/test_carry_cards.py` makes old review and Activate cards by hand to test `cards.carry`: it stays as it is.
13. Search: `rg -n -e 'cards\.(post|WAKE|ASK)' engine/muster` shows only `muster/cleanup.py` `escalate`.

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_review_end.py tests/test_revision_retry.py tests/test_outside_push.py tests/test_inbox.py tests/test_decisions.py tests/test_activation.py tests/test_progress.py tests/test_status.py tests/test_track_merge.py tests/test_cleanup.py tests/test_core.py tests/test_prompts.py tests/test_carry_cards.py tests/test_runs.py tests/test_conflicts.py tests/test_pipeline_design.py tests/test_state_walk.py tests/test_github_walk.py -q && (cd engine && uv run ruff check muster tests) && test ! -e engine/prompts/design-needed-cue.md`

## Task 4
**A cleanup warning is its request alone**

**Exists because:** `cleanup.escalate` still posts a blocked "cleanup warning" card beside the request that `cleanup.ask` makes, and `cleanup.end_warning` archives it with `cards.drop`. Since pull request 2 the answer is the request's (`cleanup.kept`, `cleanup.answered`), and nothing reads the card. With this task `cards.post` has no caller left.

**Model:** opus

**Files:** `muster/cleanup.py` (`ASK_LINE`, `warning_key`'s users, `escalate`, `ask`'s docstring, `begin`, `unsent`, `sent`, `step` near lines 785 to 800, `end_warning`, `forget`, `forget_gone`), `muster/cards.py` (`post`, `drop`, `PURPOSES` and the purpose names), `prompts/cleanup-warning-cue.md` (deleted), `prompts/README.md`, `tests/golden/cleanup-warning-cue.txt` (deleted), `tests/test_prompts.py`, `tests/test_notice_cards.py` (deleted), new `tests/test_no_card_write.py`, `tests/test_crash_walk.py`, `tests/test_no_card_read.py`, and the tests that assert a warning card (today `tests/test_cleanup.py`, `test_cleanup_herdr_core.py`, `test_archive.py`, `test_activation.py`).

**Interfaces:** the cleanup state file keeps its shape: `warned[<key>]` is `{"sig": <signature>, "request": <request id>}` (with `"unsent": true` between `begin` and the request). An entry that an older muster saved with `"card"` (or `"overdue"`) is read as before for `sig`, `request` and `overdue`, and its `"card"` is never read. `cleanup.request_id(signature)` and `cleanup.warning_key(signature)` stay: the request's id is made from the key. `tests/test_no_card_write.py` is made here with one test, and Task 6 adds the guards.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. In `tests/test_cleanup.py` take the test of a first warning of a workspace with unsaved work (`rg -n 'warned on card|muster-cleanup:' engine/tests/test_cleanup.py`). Assert that no card with a key that starts with `muster-cleanup:` exists after the pass, and that the saved entry is `{"sig": ..., "request": ...}` with no `"card"`. See it fail.
2. `muster/cleanup.py`, `step` (near line 785):

```python
        try:
            begin(warned, key, {"sig": signature})
            rid = ask(target["link"], reason, signature, target.get("run_card"))
        except FAILURES as error:
            say(f"{name}: kept, {reason}; warning failed: {error}")
            trace(error)
            return True
        warned[key] = {"sig": signature, "request": rid}
        say(f"{name}: kept, {reason}; human asked in request {rid}")
        return False
```

   `begin` stays: it saves `sig` before the request is made, so a pass killed between the two finds the entry, and `sent` reads `"unsent"` and asks again, and `ask` finds the same request by `request_id`. Its docstring: "Save the warning before its request is made, so a crash cannot lose sig, which makes the request's id." Delete `escalate` (near line 573), `unsent` (near line 724) and `ASK_LINE` (near line 136). Delete `KEEP` and the other constants that only `escalate`'s text used, after `rg -n` shows no other reader. `ask`'s docstring: "The request of a warning, made or found (its id is request_id)." In `ask` the request's `run` gets the two facts that only the card's text named: `run={"repo": link.get("repo"), "branch": link.get("branch"), "worktree": link.get("worktree"), "workspace": link.get("workspace")}`. A test of `ask` in `tests/test_cleanup.py` asserts the two new keys. The other words of the card (how to commit and push, and what "cannot preserve" means) are not moved: the request's text has the reason, and its options say what each answer does.
3. `end_warning` (near line 815):

```python
def end_warning(held, why):
    """End a saved warning: its request, while still open, as stale with `why` (found by request_id, so also one whose
    id a crash kept from the entry). An entry from before pull request 3, part 2 may name a card: it is left alone."""
    with contextlib.suppress(FileNotFoundError):  # an entry from before requests, or a crash before the request
        decisions.transition(request_id(held["sig"]), ("open", "answered"), "stale", outcome=why)  # answered: its act never came
```

   `forget` (near line 822): `say(f"{name}: state changed; warning ended")`, and its `except` says "ending its request failed: {error}" without a card. `forget_gone` (near line 845): `end_warning(warned[key], GONE)` and `say(f"{key}: worktree gone; warning ended")`; its failure line names the request, not a card. Correct the docstrings of `forget` and `forget_gone`.
4. `prompts/cleanup-warning-cue.md` had one reader, `ASK_LINE`: delete it, its row in `prompts/README.md`, `tests/golden/cleanup-warning-cue.txt` and its line in `render` of `tests/test_prompts.py`.
5. `muster/cards.py`: delete `post`, `drop`, `PURPOSES` and `WAKE`, `TELL`, `TELL_AND_WAKE`, `ASK`: no caller is left (`rg -n -e 'cards\.(post|drop|WAKE|TELL|ASK|PURPOSES)' engine/muster engine/tests` shows only `tests/test_notice_cards.py`: Task 2 changed the helper `posts` of `tests/test_fail_forever_walk.py`, and Task 3 the helper `review_card` of `tests/test_review_end.py`; when a hit is left in another test file, apply the rule "A test" to it). `expect` stays until Task 5. Correct the module docstring: what is left is `review_key`, `status`, `expect` and the one-time `carry`.
6. `tests/test_notice_cards.py`: each of its tests is about `cards.post` or `cards.drop`, but `test_each_module_imports_first_with_no_cycle`, which is about imports. Make `tests/test_no_card_write.py` with this docstring and that test, moved as it is:

```python
"""No card is written to tell or ask a person (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 3,
part 2): a card is only the thing a run id comes from."""
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("module", ["cards", "events", "decisions", "intake", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)
```

   Then delete `tests/test_notice_cards.py`. The deviation line names its deleted tests.
7. `tests/test_crash_walk.py`: the cleanup probe dies at `decisions.create` of kind `cleanup` (near line 342), after `begin`. Keep its kill point. Its docstring row becomes "cleanup step: the warning saved, then its request", and the paragraph after the table says that after the death the entry is saved `unsent` and no request is made; the next pass makes the one request, whose id comes from the warning (`cleanup.request_id`).
8. `tests/test_no_card_read.py`, `test_a_cleanup_warning_is_a_request`: its docstring no longer says "The card is still written"; add `assert has("cleanup", "escalate", "unsent", "ASK_LINE") == []`.
9. The other tests, by the rule "A test": `rg -n -e 'muster-cleanup:' -e 'warning card' -e 'warned on card' -e 'ASK_LINE' -e 'escalate' -e '"card"' engine/tests/test_cleanup.py engine/tests/test_cleanup_herdr_core.py engine/tests/test_archive.py engine/tests/test_activation.py engine/tests/test_conflicts.py`. A test that saves an old entry with `"card"` stays: it proves an old entry is ended with no card command (assert that the fake board saw no `archive` of that card, or that the real card's status did not change).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_write.py tests/test_no_card_read.py tests/test_cleanup.py tests/test_cleanup_herdr_core.py tests/test_archive.py tests/test_activation.py tests/test_crash_walk.py tests/test_prompts.py tests/test_conflicts.py tests/test_fail_forever_walk.py tests/test_review_end.py -q && (cd engine && uv run ruff check muster tests) && test ! -e engine/tests/test_notice_cards.py && test ! -e engine/prompts/cleanup-warning-cue.md && node --test herdr/mods/forge/*.test.js home/*.test.js`

## Task 5
**A wait is its request alone: no wait card**

**Exists because:** `events.open_wait` still copies each wait to a blocked card (`copy_wait`), stores its id on the request (`"card"`), and `close_wait` archives it (`drop_card`); `events.moved` still refuses a move whose wait has no card, and `adhoc.wait_copy` hands that card id back. Since pull request 2 the wait is the request `decisions.wait(card)`, a row of `blocked` with the id of the wait, and nothing reads the card.

**Model:** opus

**Files:** `muster/events.py` (the module docstring, the comment above `PROPOSAL_MAX`, `open_wait`, `copy_wait`, `close_wait`, `drop_card`, `carry_wait`, `asked`, `moved`, `is_bridged`, `enqueue`, the import from `.cards`), `muster/effects.py` (`open_wait`, `close_wait`), `muster/adhoc.py` (`wait_copy`, `close_note_wait`'s comments, `stalled`, `deliver`), `muster/pipeline.py` (the `"bridged"` args near lines 1695, 2001 and 2016), `muster/cards.py` (`expect`), `muster/states.py` (the words of four `MOVES` rows), `tests/test_no_card_read.py`, `tests/test_crash_walk.py`, and the tests that assert a wait card or call `wait_copy` (today `tests/test_events.py`, `test_blocked_request.py`, `test_blocked_revision.py`, `test_revision_retry.py`, `test_pipeline_bug.py`, `test_state_walk.py`, `test_runs.py`, `test_role_waits.py`, `test_review_end.py`).

**Interfaces:** `events.open_wait(link, detail, key, opened, ask=None)` loses `bridged`: no code read it after pull request 3, part 1, and part 1's plan left that to this task. `events.close_wait(run_card, event)` keeps its signature. A wait request has no field `"card"` from now on. The row of a wait in `blocked` (`inbox.blocked`, near line 150) keeps `"card": wait["id"]`: that is the id of the wait, an output field, and it does not change. `inbox.requests` (near line 42) prints `"card": r.get("card")` for a request: that is the permission card of an approval (`q.card.command` in Home), not a wait's, and it does not change. `events.carry_wait` stays (part 3).

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. In `tests/test_events.py` take a test that opens a wait (`rg -n 'open_wait' engine/tests/test_events.py`). Assert that the fake board saw no `create` and no `block` for it and that `"card" not in decisions.wait(card)`. See it fail.
2. `muster/events.py`. In `open_wait` (near line 77) delete the parameter `bridged`, `card=None` from `decisions.create`, and the line `copy_wait(wait, link)`; the docstring loses the sentences about the wait card. Delete `copy_wait`, `drop_card` and `asked` (`asked` built the card body; `rg -n 'asked(' engine/muster` shows no other caller; delete its test in `tests/test_events.py` near line 113). `close_wait`:

```python
def close_wait(run_card, event):
    """End the run's open wait, when it has one: the request ends done, with the event as its outcome. A wait opened
    before pull request 3, part 2 may name a card ("card"): it is left alone."""
    wait = decisions.wait(run_card)
    if wait is None:
        return f"{event}: no wait open"
    decisions.transition(wait["id"], ("open",), "done", outcome=event)
    return f"{event}: wait {wait['id']} closed"
```

   In `moved` (near line 226) the last check becomes:

```python
        if "open_wait" in names and decisions.wait(card) is None:  # the effect logs a wait that failed: the entry stays
            raise core.CommandError(f"run {card}: no wait opened; the next flush tries again")
```

3. `events.carry_wait` stays, with two changes so it writes no card: `decisions.create` gets no `card=copy`, and the last block (`if wait is not None and wait.get("card") != copy and said is not None: drop_card(copy, "carry")`) is deleted. The old card stays blocked on the board and nothing reads it (the row comes from the request). Its `kanban("show", ...)` read stays. Correct its docstring ("the old card is archived" goes).
4. `is_bridged` and the `bridged=` of `enqueue` (near line 206) fed only `open_wait`'s `bridged`: delete them, and in `adhoc.deliver` (near lines 244 and 248) the `entry.get("bridged", False)` arguments, in `effects.open_wait` the `bridged=bool(args.get("bridged"))`, in `pipeline.py` near lines 1695 and 2001 the `"bridged": True` of the move args, and near line 2014 the comment and the argument `bridged=True` of `events.open_wait` (its log line says "no wait"). Run `rg -n bridged engine/muster`: only `track.hooked`'s own parameter and its caller in `events.hook` stay (a held dialog of a Full access run, another thing). An outbox entry or a saved move with `"bridged"` is read by nothing. `tests`: `rg -n bridged engine/tests`; an assert of the entry's `bridged` goes.
5. Delete `expect` from `muster/cards.py` and from the import `from .cards import expect, status` in `muster/events.py` (`status` stays: `effects.set_card` and `intake.archive` read `events.status`). Rewrite the module docstring of `muster/events.py`: a notification opens the run's wait (a request of kind `wait`, `decisions.wait`) unless one is open or the run is gone; a prompt ends it; session-end blocks the run (run.json `"blocked"`). Delete the paragraphs about provenance on the card, a card per wait, and triage. Keep the paragraph about the outbox (`runs.drain`, `adhoc.deliver`), with "before any kanban call" changed to "before it is delivered". The comment above `PROPOSAL_MAX` names "the wait card body": it names the run's text in one argv only if a caller still passes one; else delete the words.
6. `muster/effects.py`: `open_wait`'s docstring loses "bridged" and "A wait card that fails to post": "A wait that fails to open is logged: events.moved checks that the run has one, and the entry stays." The log line says "the wait is not opened". `close_wait` stays as it is.
7. `muster/adhoc.py`: delete `wait_copy` (near line 167). `stalled` (near line 196) ends with the move and `return None`. In `deliver` (near line 213) `return wait_copy(run["card"]) or card` becomes `return card`, and `return wait_copy(run["card"])` becomes `return None`: `runs.drain` (near line 190 of `muster/runs.py`) does not read what `deliver` returns. Correct the comments of `close_note_wait` and `deliver` that say "wait card" or "marker" to "wait".
8. `muster/states.py` `MOVES`, the words only: `("working", "asking", ...)` "After: the question, request and wait all exist."; `("asking", "working", ...)` "After: the request is done, the wait is closed, and request, why, code and decision are cleared."; `("revising", "asking", ...)` "... and adhoc.stalled opened a wait."; `("asking", "revising", ...)` "After: the note's wait is closed."
9. `tests/test_no_card_read.py`, `test_a_wait_is_a_request`: `list(inspect.signature(events.open_wait).parameters) == ["link", "detail", "key", "opened", "ask"]`; `has("events", "STALE_CLAIM", "copy_wait", "drop_card") == []`; `has("adhoc", "wait_copy") == []`; `"decisions.wait(card)" in source("events", "moved") and '"card"' not in source("events", "moved")`.
10. `tests/test_crash_walk.py`: delete `test_muster_dies_between_a_wait_and_its_card` (its kill point is `copy_wait`, which is gone) and its row "open_wait: the wait made, then its wait card". The wait keeps its kill point: `test_build_finish_dies_between_the_run_card_and_the_wait_card` dies at `events.open_wait`, the write of the wait request; rename it `test_build_finish_dies_between_the_block_and_the_wait` and its row "build_finish: the block cleared, then the wait". Each other request keeps its probe.
11. The other tests, by the rule "A test". Each `adhoc.wait_copy(CARD)` (today `tests/test_blocked_revision.py` near lines 69 and 76, `test_revision_retry.py` near line 280, `test_state_walk.py` near lines 674, 724 and 728, `test_blocked_request.py` near lines 305 and 308) becomes `decisions.wait(CARD)["id"]` (or `(decisions.wait(CARD) or {}).get("id")` where the test asserts that none is open). An assert of a wait card's status becomes an assert of `decisions.wait(card)` (open: not `None`; closed: `None`, and the ended request, `decisions.load(<the wait id>)`, when the test reads the outcome). A helper that lists wait cards (`wait_cards(board)`) lists the open waits. `tests/test_review_end.py` near line 245, `test_a_stalled_question_the_board_does_not_close_is_tried_again`: the board can no longer fail the close of a wait (no `show`, no `archive`); make the run's lock busy instead (`launcher.LaunchFailure` from `states.move`, as other tests of `BUSY_RUN` do) and keep its asserts, or delete it when no such test fits and say so in the deviation line. A test that stores an old wait with `"card"` and closes it stays, and asserts that no card command ran.

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_no_card_write.py tests/test_events.py tests/test_blocked_request.py tests/test_blocked_revision.py tests/test_revision_retry.py tests/test_pipeline_bug.py tests/test_state_walk.py tests/test_crash_walk.py tests/test_move_crash_walk.py tests/test_runs.py tests/test_role_waits.py tests/test_review_end.py tests/test_conflicts.py tests/test_pipeline_no_waits.py tests/test_pipeline_questions.py tests/test_track_walk.py -q && (cd engine && uv run ruff check muster tests) && ! rg -n -e 'copy_wait' -e 'drop_card' -e 'wait_copy' engine/muster`

## Task 6
**The board can only create, show and archive, and a guard holds it**

**Exists because:** after Tasks 1 to 5 no engine code comments, blocks, unblocks or completes a card, but `muster/files_backend.py` still has those verbs, so `muster card comment|block|unblock|complete` still writes a card for a person, and nothing stops a later change from writing one again.

**Model:** opus

**Files:** `muster/files_backend.py`, `muster/inbox.py` (`card_cmd`'s docstring), `muster/core.py` (`kanban`'s docstring), `muster/cards.py` (its module docstring), `tests/test_no_card_write.py`, `tests/test_runs.py` (the fixture `board` near line 44), `tests/test_events.py` (its fixture `board` near line 27), `tests/conftest.py` (`board_wire`, only if a verb it names is gone), and the tests that call a deleted verb of the real board (today in `tests/test_core.py`, `test_standalone.py`, `test_inbox.py`, `test_carry_cards.py`, `test_cards.py`; find them with `rg -n -e '"comment"' -e '"block"' -e '"unblock"' -e '"complete"' engine/tests`).

**Interfaces:** `files_backend.call(board, args)` takes `create`, `show` and `archive`; any other verb is refused with `core.CommandError` (argparse's "invalid choice"), so `muster card <verb>` prints that error and exits 1 (`inbox.card_cmd`). `files_backend.block_kind(board, card)` stays: `states.carry` reads the kind of an old blocked run card through `launcher.block_kind` (`muster/states.py` near line 410). A card file keeps its keys (`block_kind`, `kinds_blocked`, `events`, `comments`): `show` returns them and the carries read them.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. Add to `tests/test_no_card_write.py` (made in Task 4) these tests, and see the first one fail:

```python
import ast
import inspect

import muster
from muster import cards, core, events, files_backend, intake

ROOT = Path(muster.__file__).parent  # engine/muster
# The run id comes from these until pull request 3, part 3: a create anywhere else is a card made for a person.
CREATES = {("adhoc.py", "launch_run"), ("track.py", "make")}
# A verb the caller builds: intake makes the create of an issue card (card_argv), and `muster card` passes the
# person's own verb, which the board refuses but for create, show and archive.
BUILT = {("intake.py", "intake"), ("inbox.py", "card_cmd")}


def kanban_calls():
    """(file, innermost function, verb) of each core.kanban(...) call under muster/. verb: the first argument when it
    is a string, else its source."""
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        stack = []

        class Visit(ast.NodeVisitor):
            def visit_FunctionDef(self, node):
                stack.append(node.name)
                self.generic_visit(node)
                stack.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, node):
                if ast.unparse(node.func) == "core.kanban" and node.args:
                    first = node.args[0]
                    verb = first.value if isinstance(first, ast.Constant) else ast.unparse(first)
                    found.append((path.relative_to(ROOT).as_posix(), stack[-1] if stack else "", verb))
                self.generic_visit(node)

        Visit().visit(ast.parse(path.read_text()))
    return found


def test_the_board_has_no_verb_to_tell_or_ask(standalone_home):
    for verb in ("comment", "block", "unblock", "complete"):
        with pytest.raises(core.CommandError):
            files_backend.call("muster", [verb, "t_00000000", "text"])


def test_the_engine_writes_a_card_only_to_make_a_run_id_or_to_archive_it():
    calls = kanban_calls()
    assert calls, "the search found no core.kanban call"
    bad = [c for c in calls if not (c[2] in ("show", "archive") or c[2] == "create" and c[:2] in CREATES
                                    or c[:2] in BUILT)]
    assert bad == []
    assert intake.card_argv("o/r", {"number": 1, "title": "t"}, {"id": 2})[0] == "create"


def test_the_card_posts_are_gone():
    assert [n for n in ("post", "drop", "end_reviews", "expect", "PURPOSES") if hasattr(cards, n)] == []
    assert [n for n in ("copy_wait", "drop_card", "asked") if hasattr(events, n)] == []
```

   Put the imports at the top of the file with the ones there, in ruff's order. Check that `intake.card_argv` takes those arguments (`muster/intake.py` near line 90) and that `standalone_home` is the fixture that gives a data dir under the test's folder (`tests/conftest.py`); use the fixture the file's other tests of the real board use when it has another name.
2. `muster/files_backend.py`: in `parser` delete `verb("comment", ...)`, `verb("block", ...)`, `verb("unblock", ...)` and `verb("complete", ...)`; in `call` delete their four `case` arms; delete the function `block` and `KINDS` with the `choices=KINDS if option == "kind" else None` part of `verb` (no verb has `--kind` now). `move`, `load`, `save`, `create`, `cards` and `block_kind` stay. The module docstring names the three verbs.
3. `inbox.card_cmd`'s docstring: "`muster card <verb> ...`: show, create or archive a card (`muster card archive` is `muster archive`); the board refuses any other verb." `core.kanban`'s docstring: "One command on muster's cards: create, show or archive. `timeout` has no effect: the cards are files." `muster/cards.py`'s module docstring: what is left is read once, by `carry`, and `status`, until pull request 3, part 3.
4. The fake boards of `tests/test_runs.py` (near line 44) and `tests/test_events.py` (near line 27) answer `comment`, `block`, `unblock` and `complete`: delete those arms, and each key of the fake's state that no test reads any more (`rg -n -e 'board\["blocks"\]' -e 'board\["kinds"\]' engine/tests`). Keep `comments` when a carry test seeds a card's comments for `show`. A test that still calls a deleted verb on a real or fake board is a test of a write Tasks 1 to 5 deleted: apply the rule "A test".
5. `rg -n -e '"comment"' -e '"block"' -e '"unblock"' -e '"complete"' engine/muster` shows none of them passed to `core.kanban`. A test that ran `muster card comment` or `muster card complete` (`rg -n 'card_cmd|"card", "comment"|"card", "complete"' engine/tests`) asserts now that it exits 1 and writes nothing.

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_write.py tests/test_no_card_read.py tests/test_runs.py tests/test_events.py tests/test_core.py tests/test_standalone.py tests/test_inbox.py tests/test_carry_cards.py tests/test_cards.py tests/test_state_walk.py tests/test_track_walk.py -q && (cd engine && uv run ruff check muster tests)`

## Task 7
**The manual, the coordinator skill and the glossary say that no card tells or asks a person**

**Exists because:** `docs/muster/`, the coordinator skill and four glossary entries still say that the engine writes a wait card, a review card, a cleanup warning card, an Activate card, notice cards and run card comments, and tell the coordinator to read, comment on or complete them. After Tasks 1 to 6 none of these is written, and `muster card comment|complete` is refused.

**Model:** sonnet

**Files:** `docs/muster/reference.md`, `docs/muster/architecture.md`, `docs/muster/setup.md`, `engine/skills/coordinate/SKILL.md`, `skills/coordinate/SKILL.md` (a copy), `GLOSSARY.md`, `engine/prompts/README.md` (if a row still names a card), and `engine/tests/test_surfaces_doc.py` only if it pins a sentence that changes.

**Interfaces:** none in code. `muster status --json` keeps `"api": 3` and every key, and `muster decisions list --json` keeps `requests`, `reviews`, `blocked` and `problems` with their fields; no file under `herdr/mods/forge/`, `home/`, `show/`, `openmausbot/` or `engine/tests/contract/` names a field or a text that this plan changes (checked on commit dae92ee: `rg -n -i 'activate card|warning card|wait card|review card|notice card|warned on card|muster links|"cue"|"opened"' herdr/mods/forge home engine/tests/contract show openmausbot` finds only the words "question card", which are OpenMausBot's own card, and `herdr/mods/forge/main.js`'s comment "the question or review card", which names a request). Step 5 checks that this is still so.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: after it, a card is only the thing a run id comes from. These card commands stay, and you do not change them: the three creates (`adhoc.launch_run` with the key `run:{repo}:{branch}`, `track.make`, and `intake.intake` through `intake.card_argv`); every `show` (`launcher.card_status` and its callers, `cards.status`, which `events.status` re-exports, and the three one-time carries `states.carry`, `cards.carry`, `events.carry_wait`); and the archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` and `inbox.archive`. The archive frees the card's idempotency key: `files_backend.create` returns a card with the same key that is not archived, so without it a second launch on the same repository and branch gets the old id. `muster card` (`inbox.card_cmd`), `core.kanban`, `muster/files_backend.py`, the setting `board` and the test fixture `board_wire` stay.
- Runs are live at the change. Old records hold card ids: a wait request with `"card"`, a cleanup entry `warned[<key>]["card"]`, a "design needed" record `intake/<id>/needed.json` with `"cue"`, an activity file `runs/<run>/activity/activation` with two words (`<kind> <card id>`), and saved moves whose args name `"review"`, `"wake"`, `"ping"`, `"event"` or `"bridged"`. New code meets each of them, never raises on it, and runs no card command on it: it ignores the field.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name (`set_card`, `post_review`, `end_reviews`, `open_wait`, `close_wait`): a move that was cut off before the change names it in its journal, and `states.settle` runs it by that name. Only the words of a row (the third item of a `MOVES` row) change, and only where this task says so.
- No new record, state machine, process or setting. If a step seems to need one, stop and report.
- A test. An assert on a card write (a fake board's `board["cards"][<id>]`, `board["comments"]`, `board["blocks"]`, `board["keys"]`, `calls(state, "<verb>")`, `cards.status(...)`, or a real card's file) either goes, when the test already asserts the record that holds the same fact now, or moves to that record: run.json `"blocked"` (`states.blocked(card)`), the stored state (`states.stored(card)["name"]` or `states.standing(card)`), the request (`decisions.wait(card)`, `decisions.for_run_card(card, kind)`), run.json `"review_due"`, run.json `"activation"`, the intake record, or the row of `muster status --json` (`status.snapshot`, in the tests that already read it). Never delete a test whose behaviour stays without moving its assert. A test whose only subject is a card write that this task deletes is deleted. In the deviation line give the number of deleted tests for each test file.
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. When a write goes, search the same files for the words that tell a person or the coordinator about it (docstrings, comments, printed lines, `MOVES` words) and correct them. A printed line that a test pins changes with that test.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 2` (make the heading when it is missing, after `### Pull request 3, part 1`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. `engine/skills/coordinate/SKILL.md` (the source; the copy at `skills/coordinate/SKILL.md` is made in step 3). Read the whole file first. Then:
   - The `description` line: "say what a row or request means" for "say what a waiting card or request means".
   - "## Cards" (near line 197): replace the list of five kinds of card by a short paragraph: no card tells or asks anyone. A run's id is the id of a card on the board (until the engine makes the id), and that card holds nothing to read. Everything that waits on the human or on you is a row: `requests`, `reviews`, `blocked` and `problems` of `muster decisions list --json`, and the run's row in `muster status --json`. Keep the paragraph near line 219 that says how to read a wait, a cleanup request, an activation and a "design needed" row, and drop its first sentence about cards. Do not keep a heading named for cards when the section no longer is about them: name it "## Rows" and correct each link to it.
   - "## A row in reviews or blocked" (near line 228): step 1 reads the row only (delete "When no row names the card you are looking at, read the card: `muster card show ...`"). Delete the rules of a blocked run card's comments, "Triage (a card routed to triage)", "A cleanup warning card (the body says ...)" (the request of kind `cleanup` rule above it stays), "or its card (its summary starts "Design needed:")", "Completed run card whose summary starts "Root cause written:"" and "(or its completed run card or review card)". A launch that failed is a `blocked` row whose `reason` holds the words; "Recovery failed again" is now the start of that `reason`, not a comment.
   - Near line 52 (a debugger run): "The card completes with the path of `root-cause.md`" becomes: the run ends with `root-cause.md` written in its worktree, and `repro.sh` beside it; the row's text says that the root cause is recorded. Near line 92 ("Leave it" completes the card with a summary that starts `Root cause written:`): the run ends, and nothing was built.
   - Near line 64: "If it names a failed step, the card is blocked" becomes "the run is blocked". Near line 60 and 66 ("before any card", "that run has no card, so nobody hears when it ends"): "before any run is registered", "that run has no record, so nobody hears when it ends".
   - Near line 98: "the card says it merges without a tap" and "the card says why" name the build request: write "the request". "the notice then starts `✅ Merged by itself`" becomes "the request's outcome then starts `✅ Merged by itself`" when `decisions.merged` (near line 1236) still writes those words into the request's outcome after Task 2 (read the function: `ruled_notice` is gone); else delete the clause.
   - Near line 138 to 144: "no approval card" and "a saved note or card comment" keep their sense with "request" and "note"; "the run's run card (`muster links` comment) or wait card names the pane and worktree" becomes "the run's row in `muster status --json` names the pane (`pane`), the worktree and the multiplexer" (Task 1 put `pane` in the row). Where the same section says "the links" (for example "`multiplexer` absent or `herdr` in the links", "The links' `pane`" in the Orca and herdr-core steps), write "the row" and "the row's `pane`".
   - The sentence "A wait card blocked after 10 idle minutes ... says so in its block text" (find it with `rg -n -i 'idle minutes' engine/skills/coordinate/SKILL.md`; when it is not in the file, there is nothing to do) becomes "A wait opened after 10 idle minutes ... says so in its `reason`".
   - The list near line 380: "unblock, complete, archive (...) or otherwise move any card" becomes "archive a run (`muster archive <run>`, unless the human asked for it)"; "a row or card on this board is not a request" becomes "a row is not a request" only when the sentence still needs the word.
   - Then `rg -n -i 'card' engine/skills/coordinate/SKILL.md`: each hit that still says a card tells, asks, is read, commented on, completed or blocked is corrected. "run card id" in a command's argument stays as "run id" only when the command's own help says so (`muster recommend --help`, `muster recover --help`); else leave the argument name.
2. At the repository root (not `engine/docs/`), `docs/muster/reference.md`, `docs/muster/architecture.md`, `docs/muster/setup.md`: `rg -n -i -e 'card' -e 'notice' -e 'cue' docs/muster/reference.md docs/muster/architecture.md docs/muster/setup.md`. Correct each sentence that says the engine writes, posts, blocks, completes, comments on or archives a wait card, review card, cleanup warning card, Activate card, notice card, "design needed" cue card or a run card comment (`muster links:`, the retire comment, "Recovery failed again"), or tells a reader to read one. Write what holds the fact now: the wait request, run.json `"review_due"`, the cleanup request, run.json `"activation"` and `muster activated`, the run's row and `problems`, `intake/<id>/needed.json`, run.json `"blocked"`. Keep the sentences about what stays: the run's card is created for its id and archived when the run is gone; `muster card show|create|archive`; the one-time carries; old cards on disk are read by nothing. `reference.md` near lines 460 and 461 names the two cue prompts: delete `design-needed-cue.md` and `cleanup-warning-cue.md` from that sentence (Tasks 3 and 4 deleted them). `reference.md` near line 354 ("The Activate card is still written, as a copy") goes. Where the manual lists the verbs of `muster card`, it lists `show`, `create` and `archive`.
3. `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md` (`bash hooks/standards.test.sh` proves the copy).
4. `GLOSSARY.md`: change only the sentences that this plan makes false; no word retires here (part 3 retires them in `hooks/glossary.test.sh`).
   - **Card**: "A file on the board that a run's id comes from. It tells and asks no one, and it is archived when its run ends."
   - **Run card**: "The card that a run's id comes from."
   - **Review card**, **Wait card**, **Notice card**: keep the sentence and add "No new one is written." to each.
   - **Board**: "The board of cards, one file for each card, in the files backend. The engine writes a card only to make a run's id, and archives it."
   Run `bash hooks/glossary.test.sh GLOSSARY.md`.
5. The forge side. Run `rg -n -i 'activate card|warning card|wait card|review card|notice card|warned on card|muster links|"cue"' herdr/mods/forge home engine/tests/contract show openmausbot`. When a hit names one of the cards this plan stops writing as a thing a person or a bot reads, correct it (read `show/AGENTS.md` before a change under `show/` or `openmausbot/`, `herdr/mods/forge/AGENTS.md` before one under `herdr/mods/forge/`, `home/AGENTS.md` before one under `home/`). `openmausbot/forge-muster/SKILL.md`'s "On a wake" is its own schedule's wake, not a card's, and its "question card" is OpenMausBot's own: they stay.
6. Do not edit `docs/learnings.md`, and add nothing to point 9 of the design.

The whole engine suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_surfaces_doc.py tests/test_prompts.py -q && node --test herdr/mods/forge/*.test.js home/*.test.js && node --test show/*.test.mjs && ! rg -n -i -e 'wait card' -e 'review card' -e 'activate card' -e 'warning card' -e 'muster links' engine/skills/coordinate/SKILL.md`

## Not in this plan

- **The three creates.** `adhoc.launch_run` (key `run:{repo}:{branch}`), `track.make` (key `track:...`) and `intake.intake` (the issue card, through `intake.card_argv`): the run id comes from them until part 3.
- **The archives and the reads that part 3 replaces.** The archive of a run's card in `effects.set_card` (status `archived`), `track.end`, `intake.archive` (the issue card) and `inbox.archive`; the reads of `launcher.card_status` at `adhoc.launch_run` (near line 962), `adhoc.branch_holder` (near line 1065), `intake.issue_card` (near line 138) and `track.py`.
- **The one-time carries.** `states.carry`, `cards.carry` and `events.carry_wait` read old cards once. `events.carry_wait` loses its one write (the archive of an old wait card when the run already has a new wait, Task 5): the old card is left blocked, and nothing reads it. `files_backend.block_kind` and `launcher.block_kind` stay for `states.carry`. A data dir that never ran `cards.carry` before this change could carry a review card that no move archived any more; the one machine known to run muster carried its cards on 2026-12-12.
- **`muster card`, `core.kanban`, `muster/files_backend.py` as a file, the setting `board`, the fixture `board_wire`.** Part 3. `muster card create` still creates a card for a person who types it; `muster card` goes in part 3.
- **The name `effects.set_card`.** A move cut off before the change names it in its journal, so it keeps its name; its rename is part 3's. So do `post_review`, `end_reviews`, `open_wait` and `close_wait`.
- **The words of the glossary.** `card`, `run card`, `review card`, `wait card`, `notice card`, `board` and `backend` retire in part 3. Task 7 changes only the sentences this plan makes false.
- **`runs/<run>/state-told`.** It stays: `status.entry` shows the line of a told `differs` or `stuck` problem from it, and `states.check` reads it so a told row does not flap. Only the card it once stopped goes.
- **The key `"overdue"` of an old cleanup entry.** `cleanup.step` still reads it (part 1, Task 3). It holds no card id.
- **The words "Root cause written: <path>".** They were the summary of a completed run card, and go with the completion (Task 1). The path is the debugger role's first output, so no fact is lost; the row says "Root cause recorded".
- **What only a release notice card said.** A release that waits for CI for more than 60 minutes, "roll back stopped", and the result of a release for a run that is gone have no record that says them. Nobody was shown a card since part 1 (#553), so this plan loses nothing that is told today. Issue #563 holds the question; this plan adds no record for it.
- **The long text of a cleanup warning card.** The request gets the worktree and the workspace (Task 4). The card's other words are not moved.
- **No new record, state machine, process or setting, and no row of `STATES` or `MOVES` changes.** Only the words of sixteen `MOVES` rows change (Tasks 1, 3 and 5). One key is added to a run's row, `pane` (Task 1).
- **No learnings entry and nothing new in point 9 of the design.**
