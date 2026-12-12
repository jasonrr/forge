# Plan: no decision is read from a review card, an Activate card, a cleanup warning or an intake card (pull request 2 of 3, part 2)

**Goal:** The engine reads these facts from its own records and no longer from a card: the review that is due, a labelled issue that waits for a design, a start that failed, an activation that is not verified, and a cleanup warning with its answer. A cleanup warning becomes a request that Home shows with buttons. Cards are still written.

**Design:** `docs/decisions/2026-12-12-one-run-record-no-cards.md` (points 5, 7, 8 and 10)

**Branch:** `feat/one-run-record-no-cards-3`

**Verify the whole feature:** `bash scripts/test-engine.sh -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

**Where this stands.** The design's pull request 2 ships in parts. Part 1 is merged (#547): no code reads the run card of a Sandboxed run. This plan is part 2. Part 3 (its own plan) makes a wait a request, and then nothing reads the board. Pull request 3 deletes the card writes and Hermes mode.

**Before this ships.** On the human's machine (checked 2026-12-12 in `~/.muster/data`): 10 Activate cards are blocked, each of a Sandboxed run with a `run.json` (Task 6 carries them over once); no cleanup warning is open; no "design needed" or "start needed" record exists; no review card is live.

**Patterns followed.** A fact in `run.json` under the run's lock: `states.block` and `states.blocked` (`muster/states.py`). A row made from a record with no card: the "start needed" rows of `inbox.reviews` and `intake.need_start`. A request that a pass makes and a tap answers: `adhoc.blocked_request` and `adhoc.answer_blocked`. A request id that a repeat finds again: `decisions.move_rid`. A one-time read of the old cards: `states.carry`. A command that ends something for a run: `inbox.archive` (`muster archive`). The guard tests: `engine/tests/test_no_card_read.py`.

## Task 1
**The review list is worked out from the records**

**Exists because:** `inbox.reviews` finds a review that is due again (a revised pull request) only by its review card, and a "design needed" row only by its cue card (design point 5).

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/inbox.py`, `engine/muster/states.py`, `engine/muster/decisions.py` (only `review_card`), `engine/muster/effects.py` (only `post_review`), `engine/muster/status.py` (one call), `engine/tests/test_no_card_read.py`, `engine/tests/test_inbox.py`, `engine/tests/test_review_end.py`, and a test that breaks.

**Interfaces:** gives `states.keep(card, key, value, wait=0)` (one fact of a run saved in `run.json` under the run's lock) and the key `run.json` `"review_due"` (`{"head": <commit>, "cycle": <int or None>}`), and `inbox.reviews()` with no parameter. A `design-needed` row's `card` is now the intake record's id (the same value as its `run_card`), as design point 7 says.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and run it: it fails.

```python
def test_the_review_list_reads_no_card():
    from muster import inbox

    assert not inspect.signature(inbox.reviews).parameters
    code = source("inbox", "reviews")
    assert "review_key" not in code and "startswith" not in code and "review_due" in code
    assert "review_due" in source("effects", "post_review") and "review_due" in source("decisions", "review_card")
    assert "review_due" in source("effects", "end_reviews")  # the review that is due ends with the run's review cards
```

2. `states.py`: add after `blocked`:

```python
def keep(card, key, value, wait=0):
    """Save one fact of a run in run.json under the run's lock: run.json[key] = value. Its keys: "review_due" (the review
    that is due: {"head": the commit, "cycle": the review cycle when that commit is reviewed once more, else None};
    inbox.reviews lists it until a build request covers it) and "activation" (decisions.record_activation). Nothing for
    a card with no run.json. Safe to repeat. A busy lock raises launcher.LaunchFailure after wait seconds."""
    from . import runs  # lazy: see told_path

    if not (runs.run_dir(card) / "run.json").is_file():
        return
    with lock(card, wait):
        if runs.load(card).get(key) != value:
            runs.save_key(card, key, value)
```

   (The activity file `review` says only that a review is due and when. The commit and the cycle were in the key of the review card and nowhere else: `"review_due"` is their home now.)
3. `decisions.py`, `review_card`. After the dict `review = {...}` add `due = {"head": head, "cycle": cycle if again else None}`. In the call of `states.move`, the argument dict gets one more entry, `"due": due`. In the other path, directly before the line `card, ended = cards.post(cards.WAKE, run_card, **review)`, add `states.keep(run_card, "review_due", due)`. Nothing else in the function changes: the card is still posted. (A busy run raises `launcher.LaunchFailure`, which is a `core.LaunchError`: each caller of `review_card` already catches it and tries again.)
4. `effects.py`, `post_review`. Its body becomes:

```python
    from . import cards, states  # lazy: see the module docstring

    if args.get("due"):
        states.keep(card, "review_due", args["due"])  # the record first: inbox.reviews reads it, not the card
    cards.post(cards.WAKE, card, **args["review"])
```

   and its docstring gets the sentence "args[\"due\"] is the review that is due (run.json \"review_due\")." (`states.lock` is re-entrant: the move holds it already.) In the same file, the effect `end_reviews` gets one more line after its `cards.end_reviews(card, args.get("keep"))`:

```python
    if not args.get("keep"):
        states.keep(card, "review_due", None)  # every review of the run ended (a move to merged or gone): none is due
```

   with `states` in its lazy import, and its docstring gets "With no commit to keep, the review that is due ends too (run.json \"review_due\")." `states.move` adds this effect to every move into `states.ENDS_REVIEWS`, so a run that is merged or gone has no review due, as its review cards ended there.
5. `inbox.py`, `reviews`. Replace the whole function with:

```python
def reviews():
    """Work the coordinator must review, worked out from the records: a finished build that no request covers yet (the
    review that is due again for a new commit is run.json "review_due"), and a labelled issue that waits for a design no
    run has taken (kind design-needed), or for a Full access agent because theirs cannot be shut in (kind start-needed)."""
    from . import intake, states

    every = decisions.read_all(False) + decisions.read_all(True)
    builds = [r for r in every if r.get("kind") == "build"]
    found = []
    for file in sorted((config.data_dir() / "runs").glob("*/run.json")):
        led = file.parent.name
        standing = states.standing(led)
        if standing == "gone" or not reviewed_run(led):
            continue
        try:
            due = json.loads(file.read_text()).get("review_due")
        except (OSError, ValueError):
            due = None
        mine = [r for r in builds if r.get("run_card") == led]
        if due:  # a cycle: the commit is reviewed once more, so only that cycle's request covers it
            if not any(r.get("head") == due["head"] and due.get("cycle") in (None, r.get("cycle")) for r in mine):
                found.append(with_run({"kind": "build", "run_card": led, "head": due["head"], "card": led}))
        elif standing == "ended" and not mine:  # an ended run no build request covers yet
            found.append(with_run({"kind": "build", "run_card": led, "card": led}))
    for name, kind in ((intake.NEEDED, "design-needed"), (intake.START_NEEDED, "start-needed")):
        for file in sorted(core.intake_dir().glob(f"*/{name}")):  # no card stands for these rows: the record is the row
            try:
                rec = json.loads(file.read_text())
                row = {"kind": kind, "run_card": rec["card"], "card": rec["card"], "repo": rec["repo"],
                       "issue": rec["issue"], "title": rec["title"]}
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if (config.data_dir() / "runs" / rec["card"] / "run.json").is_file():
                continue  # a run took the record
            if kind == "start-needed":
                if intake.issue_run(rec["repo"], rec["issue"]):
                    continue
                row["reason"] = rec.get("reason")
            found.append(row)
    return found
```

   A review that is due is listed for a run however it stands, but gone, as its review card was (also for a run with no stored state). The rule for a run with no review due is the old one, unchanged: it is ended and no build request names it. The old function listed the rows in the order: review cards, ended runs, start-needed. The new order is: runs, design-needed, start-needed. `with_run` and `reviewed_run` stay. `cards.review_key` stays in `cards.py` (`cards.end_reviews` uses it). In `list_`, `reviews(cards)` becomes `reviews()`. In `status.py`, `snapshot`, `inbox.reviews(live)` becomes `inbox.reviews()`.
6. Tests in `engine/tests/test_inbox.py` (the helper `card(key, status)` makes a card on the file board; `stored.make(id, record, name)` writes a run).
   - `test_a_design_needed_card_is_listed_until_a_run_takes_its_card`: the row's `"card"` is `"t_1"`; add that the row is still listed after `files_backend.call(config.settings["board"], ["archive", made["id"]])` (the cue card is not read).
   - `test_a_revised_review_card_is_a_review_until_its_head_has_a_request`: before the first list, write the run with `stored.make("t_1", {"review_due": {"head": "abc123", "cycle": None}})`. The expected row is `{"kind": "build", "run_card": "t_1", "head": "abc123", "card": "t_1"}` plus the key `"run"` when `with_run` can read the run (compare the four keys, as the test `test_a_finished_run_without_a_build_request_is_a_review` compares two). The rest of the test stays: a request for another head does not cover it, a request for `abc123` does.
   - `test_a_second_review_of_a_commit_is_listed_until_its_own_cycle_has_a_request`: the run is `stored.make("t_1", {"review_due": {"head": "abc123", "cycle": 2}})`; the row's `card` is `"t_1"`; the two requests keep their `cycle=1` and `cycle=2`.
   - `test_a_malformed_review_key_and_a_foreign_run_card_file_are_skipped` and `test_a_malformed_review_key_or_corrupt_run_record_does_not_break_list`: a review card with a bad key is no longer read, so each keeps only its part about a corrupt or foreign file and gets a name that says so.
   - Lines 451 and 453 call `inbox.reviews(cards)`: they call `inbox.reviews()`.
   - New test `test_a_review_that_is_due_ends_when_the_run_is_merged_or_gone`: a run stored `"finished"` with `"review_due": {"head": "h2", "cycle": None}` is listed with `head` `"h2"`, also when an older build request for head `"h1"` exists; after `states.move(id, "merged", ...)` the way `engine/tests/test_review_end.py` moves a run to merged (or, simpler, after a direct call of the effect `effects.end_reviews` with no `keep`), `run.json` `"review_due"` is None and the run is not listed; a run stored `"gone"` is not listed. Add one case: a run whose `run.json` has a `role` and a `"review_due"` but no stored state is listed.
   - New test `test_the_review_effect_records_the_review_that_is_due`: call `effects.post_review` the way `engine/tests/test_moves_pipeline.py` calls an effect (read that file for the pattern) with `{"review": {...}, "due": {"head": "h2", "cycle": None}}` on a stored run, and assert `run.json` `"review_due"`.
7. `engine/tests/test_review_end.py`, the helper `listed(card)` (about line 37) calls `inbox.reviews(status.cards(comments=False))`: it calls `inbox.reviews()`. Its tests that use `listed` drive the real code (`outside_push`, `recommend`, a revision), so the record is written by `decisions.review_card` and they need no other change. The helper `review_card(card, head)` of that file posts a card by hand for tests that read the board with `live(...)`: those tests are about the cards, which are still written and still archived, and stay as they are. If a test with `listed` fails, find out which write of `"review_due"` is missing in the engine path it drives, and report it if no step of this task covers it; do not change its assert.
8. Run `bash scripts/test-engine.sh tests/test_revision_retry.py tests/test_outside_push.py tests/test_runs.py tests/test_conflicts.py tests/test_state_walk.py tests/test_status.py tests/test_contract.py -q`: no test may fail. A test there that reads `reviews` rows and breaks is fixed by the same rule as step 7.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_inbox.py tests/test_review_end.py tests/test_moves_pipeline.py -q && (cd engine && uv run ruff check muster tests)`

## Task 2
**The intake reads its records, not the cards**

**Exists because:** the label intake decides from a card's status whether a cue was sent and whether a start failed (design point 5: the "design needed" record with no card).

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/intake.py`, `engine/muster/inbox.py` (two lines of `archive`), `engine/tests/test_no_card_read.py`, `engine/tests/test_core.py`, `engine/tests/test_archive.py`, and a test that breaks.

**Interfaces:** gives `intake.FAILED` (`"start-failed.json"`), `intake.start_failure(card)` (the record or None) and the key `"cued"` of a "design needed" record. Task 3 lists a "start failed" record as a row of `blocked`.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and run it: it fails.

```python
def test_the_intake_reads_no_card_status():
    code = source("intake", "waiting") + source("intake", "start_failed") + source("intake", "intake")
    assert "card_status(" not in code and 'get("status")' not in code
    assert "start_failure(" in source("intake", "intake") and "cued" in source("intake", "waiting")
    assert "FAILED" in source("inbox", "archive")
```

2. `intake.py`. After the line `START_NEEDED = ...` add:

```python
FAILED = "start-failed.json"  # <intake dir>/<card>/start-failed.json: a start that failed before a run was registered (start_failed)


def start_failure(card):
    """The card's "start failed" record, or None."""
    try:
        return json.loads((core.intake_dir() / card / FAILED).read_text())
    except (OSError, ValueError):
        return None
```

3. Two reads of an intake record's card stay, because a run that takes the record writes that card until pull request 3: the line `... else launcher.card_status(card) in ("done", "archived")` of `issue_card`, and the line `if card and (launcher.card_status(card) != "ready" or ...)` of `adhoc.launch_run`. A card that a person archived or completed cannot be written, so no run may take it. Change neither.
4. `waiting`. Its body becomes `return bool((needed(card) or {}).get("cued"))` and its docstring: "True when the card's \"design needed\" record is settled: its cue was sent (need_design saves \"cued\"). A record a killed tick left half done is not: need_design runs again (it is idempotent)."
5. `need_design`. Inside the `with launcher.launch_lock(directory):` block, the call `cards.post(...)` becomes `cue, _ = cards.post(...)` with the same arguments, and directly after it (same indent) add `core.save_json(directory / NEEDED, {**record, "cue": cue, "cued": True})`. Its `except runs.ERRORS as error:` line returns `start_failed(repo, number, card, "design-needed card", error, issue["title"], event["id"])`.
6. `start_failed`. Replace the whole function with:

```python
def start_failed(repo, number, card, what, error, title="", event=None):
    """Name the failure and record it once, with the retry: the record "start failed" is a row of blocked (inbox.blocked)
    and keeps the next tick from starting the same event again. A run that is registered tells its own failure
    (launch_run blocks it). Not called `failed`: intake() has a local of that name."""
    from . import runs

    said = " ".join(str(error).split())
    registered = (config.data_dir() / "runs" / card / "run.json").is_file()
    retry = (f"muster recover {card}" if registered
             else f"remove the {config.settings['label']} label, wait one tick, and apply it again")
    print(f"{repo}#{number}: {what} failed: {said}. To retry: {retry}")
    if registered or start_failure(card):
        return None
    with contextlib.suppress(OSError):
        (core.intake_dir() / card).mkdir(parents=True, exist_ok=True)
        core.save_json(core.intake_dir() / card / FAILED, {"card": card, "repo": repo, "issue": number, "title": title,
                                                          "event": event, "what": what,
                                                          "reason": f"{said}. To retry: {retry}"})
    with contextlib.suppress(*runs.ERRORS):  # the card too, while cards are written
        launcher.report_failure(card, what, core.LaunchError(f"{said}. To retry: {retry}"))
    return None
```

   In `start_bug_run`, the `except` line returns `start_failed(repo, number, card, "run start", error, issue["title"], event["id"] if event else None)`.
7. `intake()`. The check

```python
            if task["created_at"] < before and (task.get("status") != "ready"
                                                or (core.intake_dir() / task["id"] / "launch.json").is_file()
                                                or waiting(task["id"])
                                                or (config.data_dir() / "runs" / task["id"] / "run.json").is_file()):
                print(f"{repo}#{number} task {task['id']} ({task.get('status')}) card exists")
                continue
```

   becomes (the tests that read the words "card exists" in the output still find them)

```python
            if task["created_at"] < before and (start_failure(task["id"])
                                                or (core.intake_dir() / task["id"] / "launch.json").is_file()
                                                or waiting(task["id"])
                                                or (config.data_dir() / "runs" / task["id"] / "run.json").is_file()):
                print(f"{repo}#{number} task {task['id']} card exists")
                continue
```

8. A "start failed" record ends with its issue, as the two other records do. In `intake()`, the loop `for name, what in ((NEEDED, "design-needed card"), (START_NEEDED, "start-needed record")):` gets a third pair, `(FAILED, "start-failed record")`. The same in `replace_needed`. `close_needed` already works for it (`rec.get("cue")` is None). A record that names the same card as the one that is started now is skipped there already (`rec.get("card") == card`).
9. A person ends a "start failed" row by hand as before: they archive its card, and the next tick starts the issue again (an archived card is not found by its key, so a new card and a new start are made). In `inbox.py`, `archive`, the branch `if not (run.get("role") or run.get("pipeline")):` gets one line before its `print(core.kanban("archive", card))`: `(core.intake_dir() / card / intake.FAILED).unlink(missing_ok=True)  # a start that failed: the row ends, and the next tick starts the issue again`, with `intake` in the function's lazy import. Add to `engine/tests/test_archive.py` the test `test_archive_ends_a_start_failed_record`: with a card on the board and the record `start-failed.json` for its id and no run, `muster archive <id>` exits 0, the record is gone and the card is archived (follow `test_other_cards_are_archived_on_the_board` in that file).
10. Tests in `engine/tests/test_core.py` (read the fixture each test uses for the board and the issue list).
   - `test_a_second_tick_leaves_a_waiting_design_needed_card_alone`: still passes with the record's `"cued": True`; add an assert that the saved record has it.
   - `test_a_design_needed_card_whose_cue_was_never_sent_is_sent_on_the_next_tick`: its half-done record has `"cue": None` and no `"cued"`; it stays. Add a second case: a record with a `cue` id and no `"cued"` (a record from before this change) is sent again once and then has `"cued": True`.
   - A record with `"cue": None` whose first try failed has a "start failed" record too: the tick does not try it again (the person sees a `design-needed` row and a row under `blocked` with the retry). That is today's rule for a blocked card; assert it in the second of the next two tests.
   - `test_a_failed_run_start_blocks_the_card` and `test_a_failed_design_needed_card_blocks_a_watched_card`: each also asserts the record `start-failed.json` (its `what`, its `reason` with the words "To retry:", its `event`), and that a second tick prints "card exists" and starts nothing, also after the test sets the issue card back to `ready` on the fake board by hand (the card is not read). The card is still blocked once.
   - New test `test_a_start_failed_record_goes_when_its_issue_leaves_the_list_or_gets_a_new_label_event`: follow `test_a_design_needed_record_is_closed_when_its_issue_leaves_the_list` and `test_a_newer_design_needed_record_for_the_same_issue_closes_the_older_one`.
11. Run `bash scripts/test-engine.sh tests/test_core.py tests/test_runs.py tests/test_role_runs.py tests/test_gone.py tests/test_launch.py -q`: no test may fail.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_core.py tests/test_archive.py -q && (cd engine && uv run ruff check muster tests)`

## Task 3
**An activation lives in `run.json`, and the blocked list comes from the records**

**Exists because:** an activation that is not verified is known only as a blocked Activate card, its evidence only as a comment on that card, and `inbox.blocked` lists every blocked card of the board (design point 5: `run.json` `"activation"`, `muster activated <run> --evidence <file>`).

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/decisions.py`, `engine/muster/inbox.py`, `engine/muster/cli.py`, `engine/tests/test_no_card_read.py`, `engine/tests/test_decisions.py`, `engine/tests/test_inbox.py`, `engine/tests/test_cli.py`, new `engine/tests/test_activation.py`, and a test that breaks.

**Interfaces:** takes `intake.FAILED` and `intake.start_failure(card)` from Task 2, and `states.keep(card, key, value, wait=0)` from Task 1. Gives `run.json` `"activation"` (`{"kind": "steps" | "unknown" | "none", "text", "url", "head", "title", "at"}`, and after `muster activated` also `"verified": true | false`, `"evidence"`, `"verified_at"`), `decisions.activation_reason(act)`, `decisions.activated(args)`, the command `muster activated <run> --evidence FILE [--unverified]`, and a row of `blocked` for an activation that is not verified: `{"card": "<run id>:activation", "title", "block_kind": "needs_input", "reason", "run_card": "<run id>"}`.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and run it: it fails.

```python
def test_the_blocked_list_and_the_activation_come_from_records():
    from muster import cli

    assert cli.SUBCOMMANDS["activated"] == ("decisions", "activated")
    assert has("decisions", "activated", "activation_reason") == ["activated", "activation_reason"]
    assert 'states.keep(run_card, "activation"' in source("decisions") and "save_key(" not in source("decisions")
    code = source("inbox", "blocked")
    assert "activation_reason(" in code and "start_failure(" in code
    assert "in waits" in code  # of the board, only a run's open wait card is still listed (part 3 ends that)
```

2. `decisions.py`. Add before `handoff` (import `runs` inside the functions, lazily, if the module does not import it; `states` is imported at the top):

```python
def activation_reason(act):
    """What a person reads for an activation that is not verified: the handoff, with the pull request's link on its own
    line after the first line when the handoff has steps (run.json "activation")."""
    text, url = act.get("text") or "", act.get("url")
    return text.replace("\n", f"\n{url}\n", 1) if act.get("kind") == "steps" and url else text


def record_activation(run_card, kind, text, url, head, title):
    """run.json "activation": the handoff of the merge at head. Safe to repeat: the same kind for the same head keeps the
    record, with what `muster activated` wrote. Nothing for a card with no run.json."""
    from . import runs

    if not (runs.run_dir(run_card) / "run.json").is_file():
        return
    with states.lock(run_card, TAP_WAIT):  # states.keep takes it again: it is re-entrant
        old = runs.load(run_card).get("activation") or {}
        if (old.get("head"), old.get("kind")) != (head, kind):
            states.keep(run_card, "activation", {"kind": kind, "text": text, "url": url, "head": head, "title": title,
                                                 "at": time.time()})
```

   A run has one activation: the handoff of a merge at another commit replaces it (a run's pull request merges once; the Activate card had the commit in its key). The kind `"none"` is recorded too, with its reason as `text`, and has no row. In `handoff`, the lines from `kind, text, url = activation_for(...)` to the `with locked(...)` line become:

```python
    kind, text, url = activation_for(run_card, repo, number, head)
    builds = for_run_card(run_card, "build")
    run = next((r["run"] for r in builds if r.get("run")), None) or {"title": "", "repo": repo, "card": run_card}
    title = f"Activate · {short(run)} ({progress.pr_name(url)})"
    record_activation(run_card, kind, text, url, head, title)  # the record first: inbox.blocked reads it, not the card
    if kind == "none":
        progress.touch(run_card, "activation", "none")
        return kind
    with locked(f"activate-{run_card}"):
```

   and the `cards.post` call uses `title` for its title and `activation_reason({"kind": kind, "text": text, "url": url})` for its last argument (the same text as today). A busy lock raises `launcher.LaunchFailure`: `activate` already turns any error into `pending`, and `cleanup.resolve` (about line 1016) catches every error of `handoff` and tries again on the next pass. Check both, and change nothing there.
3. `decisions.py`, the command. Add after `handoff`:

```python
def activated(args):
    """`muster activated <run> --evidence FILE [--unverified]`: record that the merged change of this run is active, with
    the evidence (the command of the live check and its output), or with --unverified that the human reported it done
    and why it could not be checked. The row under blocked ends. The Activate card is completed too, while cards are
    written. 0, or the refusal on stderr: 2 for a bad call, 1 for a run with nothing to activate or a busy run."""
    from . import runs

    def refuse(message, code):
        print(f"muster activated: {message}", file=sys.stderr)
        return code

    if os.environ.get("MUSTER_PANE"):
        return refuse("an agent pane cannot record an activation", 2)
    try:
        evidence = read_text(args.evidence, "evidence")
    except (OSError, ValueError) as error:
        return refuse(error, 2)
    if not (runs.run_dir(args.card) / "run.json").is_file():  # before the lock: the lock would make the folder
        return refuse(f"{args.card}: no run record; give the run's id (the run_card of the row)", 1)
    try:
        with states.lock(args.card, TAP_WAIT):
            act = runs.load(args.card).get("activation") or {}
            if act.get("kind") not in ("steps", "unknown"):
                return refuse(f"{args.card}: no activation waits for this run", 1)
            states.keep(args.card, "activation", {**act, "verified": not args.unverified, "evidence": evidence,
                                                  "verified_at": time.time()})
    except (OSError, ValueError):
        return refuse(f"{args.card}: its run record cannot be read", 1)
    except launcher.LaunchFailure:
        return refuse(f"{args.card}: a launch, a recover or a flush holds the run; try again", 1)
    summary = (f"Reported done by you · not verified: {evidence}" if args.unverified
               else f"✅ Active · verified: {evidence}")
    try:  # handoff wrote "<kind> <card id>" (progress.touch): the Activate card, a copy while cards are written
        words = (progress.activity(args.card) / "activation").read_text().split()
    except OSError:
        words = []
    if len(words) > 1:
        with contextlib.suppress(core.CommandError, ValueError, KeyError):  # the record is saved: the card may fail
            core.kanban("comment", words[1], evidence)
            core.kanban("complete", words[1], "--summary", summary[:200])
    print(json.dumps({"card": args.card, "activation": "reported" if args.unverified else "verified"}))
    return 0
```

   `progress.activity(run_card)` is the folder of the run's activity files. A second call for the same run writes the record again (a report that was not verified can be verified later).
4. `cli.py`: `SUBCOMMANDS` gets `"activated": ("decisions", "activated"),` after `"archive"`. In `setup`, after the parser of `archive`:

```python
    p = sub.add_parser("activated", help="record that a run's merged change is active, with the evidence")
    p.add_argument("card")
    p.add_argument("--evidence", required=True, help="file with the command of the live check and its output")
    p.add_argument("--unverified", action="store_true",
                   help="the human reported it done and it could not be checked: the file says why")
```

   `engine/tests/test_cli.py`, the table `WIRED`, gets `"activated": "decisions.activated"`.
5. `inbox.py`, `blocked`. Replace the whole function with:

```python
def blocked(cards):
    """What is blocked and needs a person, from the records: a Sandboxed run (run.json "blocked"), an activation that is
    not verified (run.json "activation": a row with an id of its own and the run's id as run_card), and a start that
    failed before a run was registered (the intake record "start failed"). Of the board, only a run's open wait card is
    still listed (part 3 of the change makes a wait a request)."""
    from . import intake, runs, states  # lazy: states imports status, which imports this module

    found, waits = [], set()
    for file in sorted((config.data_dir() / "runs").glob("*/run.json")):
        card = file.parent.name
        try:
            run = json.loads(file.read_text())
        except (OSError, ValueError):
            run = {}
        run = run if isinstance(run, dict) else {}
        waits.add(runs.wait_card(file.parent))
        if states.standing(card) == "blocked":
            why = states.blocked(card) or {}
            found.append({"card": card, "title": run.get("title") or "", "block_kind": why.get("kind"),
                          "reason": why.get("text") or ""})
        act = run.get("activation") or {}
        if act.get("kind") in ("steps", "unknown") and "verified" not in act:
            found.append({"card": f"{card}:activation", "title": act.get("title") or "", "block_kind": "needs_input",
                          "reason": decisions.activation_reason(act), "run_card": card})
    for file in sorted(core.intake_dir().glob(f"*/{intake.FAILED}")):
        rec = intake.start_failure(file.parent.name)
        if rec and rec.get("card") and not (config.data_dir() / "runs" / rec["card"] / "run.json").is_file():
            found.append({"card": rec["card"], "title": rec.get("title") or "", "block_kind": "capability",
                          "reason": rec.get("reason") or ""})
    return found + [{"card": c["id"], "title": c["title"], "block_kind": c["block_kind"],
                     "reason": c["comments"][-1]["body"] if c["comments"] else ""}
                    for c in cards if c["status"] == "blocked" and c["id"] in waits]
```

   The old function also listed the blocked card of a run with no stored state and of a Full access run ("its card speaks below"). That ends here on purpose: no code blocks the card of a Full access run, and a Sandboxed run with no stored state has its run problem `unread`. The old function read the title with a second read of the file; this one reads the file once. The text form of `list_` prints a `blocked` row as before. A blocked card that is no run's open wait card is no longer listed: the Activate card, the cleanup warning card (Task 4 makes its request) and an intake record's card have their rows from the records now.
6. New `engine/tests/test_activation.py`. Import the fixture and the helpers of `engine/tests/test_inbox.py` as other test files import fixtures: `from tests.test_inbox import card, home, run  # noqa: F401 - home: fixture`, and `from tests import stored`; write runs with `stored.make`. Tests:
   - `test_a_handoff_writes_the_activation_and_a_repeat_keeps_it`: call `decisions.record_activation("t_1", "steps", "Merged; activation not verified.\nrestart the service", "https://github.com/o/r/pull/7", "h1", "Activate · T (PR #7)")` on a stored run; `run.json` `"activation"` has the six keys; after `muster activated` a second call with the same head and kind keeps `"verified"`; a call with another head writes a new record with no `"verified"`.
   - `test_an_activation_that_is_not_verified_is_a_row_of_blocked`: the row is `{"card": "t_1:activation", "title": "Activate · T (PR #7)", "block_kind": "needs_input", "reason": "Merged; activation not verified.\nhttps://github.com/o/r/pull/7\nrestart the service", "run_card": "t_1"}`, also for a run stored `gone`, and a run with kind `"none"` has no row. A blocked run with an activation has two rows.
   - `test_muster_activated_records_the_evidence_and_ends_the_row`: `run(capsys, "activated", "t_1", "--evidence", str(file))` exits 0, prints `{"card": "t_1", "activation": "verified"}`, the record has `"verified": True` and the evidence, and `blocked` is empty. With `--unverified` the record has `"verified": False` and the row ends too. When the activity file names a card (make one with `card("muster-activate:t_1:h1")`, block it, and write the file with `progress.touch("t_1", "activation", f"steps {made['id']}")`), that card is `done` afterwards and has the evidence as a comment.
   - `test_muster_activated_refuses`: a run with no activation (exit 1), a missing file and an empty file (exit 2), `MUSTER_PANE` set (exit 2), a card with no run and the row's own id `t_1:activation` (exit 1, and no folder `runs/<that id>` exists afterwards). Nothing is written in each case.
   - `test_a_start_that_failed_is_a_row_of_blocked_until_a_run_takes_it`: with `core.save_json(core.intake_dir() / "t_9" / "start-failed.json", {"card": "t_9", "repo": "o/r", "issue": 7, "title": "Add a page", "event": 1, "what": "run start", "reason": "no window. To retry: ..."})` the row is `{"card": "t_9", "title": "Add a page", "block_kind": "capability", "reason": "no window. To retry: ..."}`; after `stored.make("t_9", {})` it is gone.
7. Tests that change.
   - `engine/tests/test_inbox.py`, `test_a_blocked_card_is_listed_with_its_reason`: a blocked card that is no wait card is not listed now. Make the card a run's open wait card: `stored.make("t_run", {}, "working")`, then write the marker `(config.data_dir() / "runs" / "t_run" / core.WAIT_KIND).write_text(made["id"])`; the expected row stays. Add that a second blocked card with no marker is not listed.
   - `test_a_blocked_run_is_one_row_from_its_record`: the card `other` ("a blocked card that is no run") is not listed now; the expected rows are the run's one row.
   - `engine/tests/test_decisions.py`, `test_a_merge_with_steps_opens_one_blocked_activate_card_in_the_runs_thread` and `test_the_handoff_is_idempotent_across_the_tap_its_recovery_and_a_replay`: they still pass (the card is still posted). Where the test's `World` has a `run.json` for the run, add an assert on `run.json` `"activation"` (kind, head); where it has none, add nothing.
   - `engine/tests/test_runs.py` (about line 1312, a blocked run) and the helper `seen` of `engine/tests/test_fail_forever_walk.py` (about line 98) read `blocked`: run both files. If a test there expected a row from a blocked card that is neither a run's block nor a wait card, report it: this task names no such row.
8. Run `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_status.py tests/test_contract.py tests/test_progress.py tests/test_orchestrator_merge.py tests/test_track_merge.py -q`: no test may fail. `tests/test_contract.py` compares the whole shape of `engine/tests/contract/status/files.json` with what `tests.test_status.files_world` prints: neither changes here, because that world has no activation.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_activation.py tests/test_inbox.py tests/test_decisions.py tests/test_cli.py -q && (cd engine && uv run ruff check muster tests)`

## Task 4
**A cleanup warning is a request: Keep it, or Back up and remove**

**Exists because:** today the only answer to a cleanup warning is "archive this warning card", and no code reads that archive. Design point 5 says a cleanup warning becomes a request. Point 7 shows its row in Home: `Workspace kept in forge … [Back up and remove] [Keep it]`. Point 10 adds a kill point to the crash walk at each new request. Cards are still written, so the warning card and its texts (`KEEP`, `escalate`) do not change.

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/cleanup.py`, `engine/muster/inbox.py`, `engine/muster/progress.py` (`needs`), `engine/tests/test_cleanup.py`, `engine/tests/test_crash_walk.py`, `engine/tests/test_inbox.py`, `engine/tests/test_progress.py`, `engine/tests/test_no_card_read.py`.

**Interfaces:**
- The labels "Back up and remove" and "Keep it" are read by Task 5 (Home asks before it sends the first one): do not change them.
- **Takes:** `decisions.create` (a given `rid` makes nothing new when that request exists), `decisions.load`, `decisions.transition`, `decisions.update`, `decisions.open_requests`, `gateway.shape`/`gateway.compose` (an answer to a request that is not a question is `{"action": req["actions"][i]}`), `status.sandboxed`, and the body of `inbox.archive`.
- **Gives:**
  - `inbox.end_run(card)`: `None` once the run is gone, else a string that says why not. `muster archive` and cleanup both call it.
  - `cleanup.request_id(signature)`
  - `cleanup.ask(link, reason, signature, run_card=None, overdue=False)`: the request id.
  - `cleanup.kept(held)`
  - `cleanup.answered(rid)`: the request as it is now.
  - The request kind `"cleanup"`: `run_card`, `run: {repo, branch}`, one question, `choices`, `actions` (`"remove"`, `"keep"`). `inbox.requests()` lists it with the keys it prints today.
- The entry of `warned` in `logs/cleanup.json` gets `"request": <id>`.

**Steps, test first:**

1. **Guard test.** Add this to `engine/tests/test_no_card_read.py`, just before `def test_cleanup_reads_the_stored_state_and_has_no_issue_worktree_part():`, and see it fail:

```python
def test_a_cleanup_warning_is_a_request():
    """Point 5 of the design: the answer to a cleanup warning is a request's, read by cleanup, not the archive of its
    card. The card is still written, and KEEP keeps its words until pull request 3 deletes the card."""
    assert has("cleanup", "ask", "kept", "answered") == ["ask", "kept", "answered"]
    assert "decisions.create(" in source("cleanup", "ask")
    assert "kept(" in source("cleanup", "step") and "kept(" in source("cleanup", "overdue")
    assert "cleanup" in source("inbox", "answer") and "end_run(" in source("cleanup", "answered")
```

2. **Tests in `engine/tests/test_cleanup.py`.** Write all of these first, run `bash scripts/test-engine.sh tests/test_cleanup.py -q`, and see the new and the extended tests fail (the names `cleanup.KEPT`, `cleanup.REMOVING`, `cleanup.CHANGED`, `cleanup.GONE` and `cleanup.request_id` do not exist yet: step 8 makes them).

   a. Imports. After `import muster.decisions as decisions` add `import muster.gateway as gateway` and `import muster.inbox as inbox`. After `import muster.runs as runs` add `import muster.states as states`.

   b. Insert this block just before `def test_a_pr_head_is_pushed_even_when_no_remote_ref_has_it(world):`. Note: `world` is a Hermes-mode world, so `tap` does what `inbox.answer` does, without the CLI.

```python
def unfinished(world, status=" M a.py\n"):
    """Unsaved work in a worktree whose pull request closed unmerged: cleanup keeps it and warns."""
    world.status = status
    world.pulls[0].update(state="closed", merged_at=None)


def cleanup_requests():
    """Every request of kind cleanup, open or archived, oldest first."""
    return sorted((r for r in decisions.read_all(False) + decisions.read_all(True) if r["kind"] == "cleanup"),
                  key=lambda r: r["created_at"])


def tap(rid, label):
    """What `muster decisions answer <rid> --choice <label>` does to a cleanup request: the answer, then the act."""
    req = decisions.load(rid)
    decisions.answer_part(rid, 0, gateway.shape(req, 0, label), 1, lambda parts: gateway.compose(req, parts))
    return cleanup.answered(rid)


def test_a_warning_asks_once_with_a_request_beside_its_card(world):
    unfinished(world)
    window(world)
    [card] = world.cards
    [req] = cleanup_requests()
    assert req["status"] == "open" and req["run_card"] == "t_1" and req["run"] == {"repo": REPO, "branch": world.branch}
    assert req["choices"] == [["Keep it"]] and req["actions"] == ["keep"]  # run t_1 has no role: no run to archive
    assert req["questions"][0]["header"] == "Workspace kept in r"
    assert req["questions"][0]["text"] == (f"Cleanup kept the workspace of {world.branch}: "
                                           f"1 uncommitted or untracked files: a.py.")
    assert saved_warnings()[world.path]["request"] == req["id"]
    for _ in range(12):  # an hour more of cron: no second card, no second request
        tick(world, 5)
    assert [r["id"] for r in cleanup_requests()] == [req["id"]] and world.blocks == {card: 1}
    [listed] = [r for r in inbox.requests() if r["id"] == req["id"]]
    assert listed["kind"] == "cleanup" and listed["choices"] == [["Keep it"]] and listed["run_card"] == "t_1"


def test_a_sandboxed_runs_warning_offers_back_up_and_remove(world):
    standing(world, "finished")
    unfinished(world)
    window(world)
    [req] = cleanup_requests()
    assert req["choices"] == [["Back up and remove", "Keep it"]] and req["actions"] == ["remove", "keep"]


def test_keep_it_ends_the_request_and_a_changed_worktree_asks_nothing_new(world):
    unfinished(world)
    window(world)
    [card] = world.cards
    [req] = cleanup_requests()
    assert tap(req["id"], "Keep it")["outcome"] == cleanup.KEPT
    assert decisions.load(req["id"])["status"] == "done"
    world.status = " M a.py\n?? b.py\n"  # another signature, still a warning
    for _ in range(8):
        tick(world, 5)
    assert list(world.cards) == [card] and world.cards[card]["status"] == "blocked"
    assert [r["id"] for r in cleanup_requests()] == [req["id"]] and saved_warnings()[world.path]["request"] == req["id"]
    world.status = ""  # clean: no warning applies, so the entry goes
    tick(world, 5)
    assert saved_warnings() == {} and world.cards[card]["status"] == "archived"
    assert decisions.load(req["id"])["status"] == "done"


def test_back_up_and_remove_archives_the_run_and_the_next_passes_back_up_and_remove(world):
    real_checkouts(world)
    standing(world, "working", "t_run1")
    world.pulls[0].update(state="closed", merged_at=None)
    put(world.path, "notes.md", "my work\n")
    window(world)
    [card] = world.cards
    [req] = cleanup_requests()
    assert req["run_card"] == "t_run1" and req["choices"] == [["Back up and remove", "Keep it"]]
    assert tap(req["id"], "Back up and remove")["outcome"] == cleanup.REMOVING
    assert decisions.load(req["id"])["status"] == "done"
    assert states.standing("t_run1") == "gone" and removes(world) == []
    window(world)
    assert removes(world) == [["herdr", "worktree", "remove", "--workspace", "wZ", "--force"]]
    [backup] = cleanup.backups_dir().iterdir()
    assert "notes.md" in json.loads((backup / "manifest.json").read_text())["untracked"]
    assert world.cards[card]["status"] == "archived" and saved_warnings() == {}


def test_an_answer_whose_archive_was_refused_is_acted_on_by_a_later_pass(world, monkeypatch):
    standing(world, "finished")
    unfinished(world)
    window(world)
    [req] = cleanup_requests()
    end_run = inbox.end_run
    monkeypatch.setattr(inbox, "end_run", lambda card: f"{card}: a launch, a recover or a flush holds the run; try again")
    got = tap(req["id"], "Back up and remove")
    assert got["status"] == "answered" and got["outcome"].startswith("Not removed yet: t_1: a launch")
    assert states.standing("t_1") != "gone"
    monkeypatch.setattr(inbox, "end_run", end_run)
    tick(world, 5)  # the pass acts on the answer first
    assert decisions.load(req["id"])["status"] == "done" and states.standing("t_1") == "gone"


def test_a_changed_warning_ends_its_request_as_stale_and_asks_again(world):
    unfinished(world)
    window(world)
    [first] = cleanup_requests()
    world.status = " M a.py\n?? b.py\n"
    tick(world, 5)
    assert (decisions.load(first["id"])["status"], decisions.load(first["id"])["outcome"]) == ("stale", cleanup.CHANGED)
    window(world)
    assert [r["status"] for r in cleanup_requests()] == ["stale", "open"]


def test_a_warning_whose_state_comes_back_asks_again_with_a_new_request(world):
    unfinished(world)
    window(world)
    [first] = cleanup_requests()
    world.status = " M a.py\n?? b.py\n"
    tick(world, 5)  # the state changed: the first request is stale
    world.status = " M a.py\n"  # and came back
    window(world)
    assert [r["status"] for r in cleanup_requests() if r["status"] != "stale"] == ["open"]
    again = saved_warnings()[world.path]["request"]
    assert again != first["id"] and decisions.load(again)["status"] == "open" and again == cleanup.request_id(saved_warnings()[world.path]["sig"])


def test_a_warning_from_before_requests_gets_its_request(world):
    unfinished(world)
    window(world)
    [req] = cleanup_requests()
    (decisions.root() / f"{req['id']}.json").unlink()
    saved = json.loads(cleanup.state_path().read_text())
    del saved["warned"][world.path]["request"]  # an entry as cleanup saved it before this change
    cleanup.state_path().write_text(json.dumps(saved))
    tick(world, 5)
    [again] = cleanup_requests()
    assert again["id"] == req["id"] and again["status"] == "open"
    assert saved_warnings()[world.path]["request"] == req["id"] and len(world.cards) == 1
```

   c. Existing tests that get one more assert each (keep every assert they already have):
   - **`test_a_warning_ends_when_its_worktree_is_removed_by_hand`**, after its last line:
     ```python
         # its request ends with it; a post that failed before the request made none
         assert [(r["status"], r["outcome"]) for r in cleanup_requests()] == ([("stale", cleanup.GONE)] if fault is None else [])
     ```
   - **`test_dry_run_prints_would_warn_and_pages_no_one`:** `assert world.cards == {}` becomes `assert world.cards == {} and cleanup_requests() == []`.
   - **`test_an_archived_run_with_work_it_cannot_preserve_warns_and_is_never_removed`**, after its last line:
     ```python
         assert [r["choices"] for r in cleanup_requests()] == [[["Keep it"]]]  # nothing to back up: only Keep it
     ```
   - **`test_a_blocked_worktree_is_escalated_once_a_day_after_resolution`**, after `assert topic()["state"] == "closing"  # never reopened`:
     ```python
         [req] = cleanup_requests()
         assert req["questions"][0]["header"] == "Work finished · workspace kept in r" and req["choices"] == [["Keep it"]]
     ```
   - **`test_an_unresolved_runs_blocker_is_never_escalated_and_a_dry_run_warns_nobody`**, after its last line: `    assert cleanup_requests() == []`.

3. **Test in `engine/tests/test_inbox.py`.** Append at the end of the file and see it fail:

```python
def cleanup_request():
    labels = ["Keep it"]
    return decisions.create("cleanup", "t_1", run={"repo": "o/r", "branch": "fix/x"}, actions=["keep"], choices=[labels],
                            questions=[{"text": "Cleanup kept the workspace of fix/x: 1 uncommitted or untracked files: "
                                                "a.py.", "header": "Workspace kept in r", "multi": False,
                                        "options": [{"label": x, "description": ""} for x in labels]}])


def test_a_cleanup_request_is_listed_answered_by_choice_and_acted_on(home, capsys):
    from muster import cleanup

    rid = cleanup_request()["id"]
    [listed] = json.loads(run(capsys, "decisions", "list", "--json")[1])["requests"]
    assert listed["kind"] == "cleanup" and listed["choices"] == [["Keep it"]] and listed["run_card"] == "t_1"
    code, _, err = run(capsys, "decisions", "answer", rid, "--text", "keep it please")
    assert code == 2 and "takes --choice" in err and decisions.load(rid)["status"] == "open"
    code, out, _ = run(capsys, "decisions", "answer", rid, "--choice", "Keep it")
    assert code == 0 and out.strip() == f"done: {cleanup.KEPT}"  # inbox.answer acted at once: cleanup.answered
    assert decisions.load(rid)["status"] == "done"
```

4. **Test in `engine/tests/test_progress.py`.** Add this before `def test_build_and_feedback_requests_name_what_waits():` and see it fail:

```python
def test_a_cleanup_request_is_no_wait_of_its_run():
    """It asks about a kept worktree, not about the run: `muster status` lists it under requests only."""
    assert progress.needs([ask("c", "Workspace kept in r", kind="cleanup")]) == {}
```

5. **The crash walk, `engine/tests/test_crash_walk.py`.**
   - In the docstring table, add this row after the row `| settle_failed: new question, then the release record   | holds  |       |`:
     ```
     | cleanup step: warning card, then its request           | holds  |       |
     ```
   - Add this paragraph before the paragraph that starts `Seen, but not a fault by the two checks above:`:
     ```
     The cleanup probe dies in a cleanup pass (cleanup.run_once), not in a flush, and its run has no stored state: its
     checks are its own. After the death the card is posted and no request is made; the next pass finds the same card by its
     key and makes the one request, whose id comes from the warning (cleanup.request_id).
     ```
   - Imports: before `import muster.core as core` add `import muster.cleanup as cleanup` and `import muster.config as config`. Before `from tests.test_orchestrator_build import ...` add `from tests import test_cleanup as tc`. Import the module, not its fixtures: `test_cleanup.cleanup_state` is autouse and would apply to every crash probe.
   - Append at the end of the file:

```python
# -- cleanup.step: a warning card, then its request ----------------------------------------------------------------

@pytest.fixture
def warning_due(tmp_path, monkeypatch):
    """tests/test_cleanup.py's world: unsaved work in a worktree whose pull request closed unmerged, five quiet passes
    run. The next pass posts the warning card and makes its request."""
    clone = tmp_path / "clone"
    clone.mkdir()
    monkeypatch.setitem(config.settings, "repos", [f"{tc.REPO}={clone}"])
    cleanup.lock_path().parent.mkdir(parents=True, exist_ok=True)
    w = tc.World(tmp_path)
    monkeypatch.setattr(core, "run", w.run)
    monkeypatch.setattr(core, "subscribe", lambda card, run_card=None: None)
    w.t = [tc.BASE]
    monkeypatch.setattr(cleanup, "clock", lambda: w.t[0])
    tc.unfinished(w)
    tc.window(w, runs=5)
    if w.cards:
        raise RuntimeError(f"the setup warned too early: {w.cards}")
    return w


def test_cleanup_dies_between_the_warning_card_and_its_request(warning_due, monkeypatch):
    die_once(monkeypatch, decisions, "create", lambda kind, *a, **k: kind == "cleanup")
    crash(tc.tick, warning_due, 5)
    [card] = warning_due.cards
    sig = tc.saved_warnings()[warning_due.path]["sig"]
    assert tc.cleanup_requests() == [] and tc.saved_warnings()[warning_due.path]["unsent"] is True
    try:
        tc.tick(warning_due, 5)
    except AssertionError as error:
        raise RuntimeError(f"the next pass failed: {error!r}") from error
    [req] = tc.cleanup_requests()
    assert req["status"] == "open" and req["id"] == cleanup.request_id(sig)
    assert list(warning_due.cards) == [card] and warning_due.blocks == {card: 1}
    assert tc.saved_warnings()[warning_due.path] == {"sig": sig, "card": card, "request": req["id"]}
```

6. **`engine/muster/inbox.py`: move the archive into `end_run`.** Do not copy it.
   - Replace the head of `archive`, from `def archive(args):` down to and including the line `        with states.lock(card, 10):  # re-entrant: move takes it again`, with:

```python
def end_run(card):
    """End a Sandboxed run for good: it moves to gone from any state (states.MOVES, "any" to "gone"), its sessions
    close, its wait ends and its card is archived. None once the run is gone (also when it was gone already: nothing
    runs twice), else why it is not. `muster archive` and cleanup's Back up and remove (cleanup.answered) call it."""
    from . import cleanup, launcher, pipeline, runs, states  # lazy: states imports status, which imports this module

    if not (runs.run_dir(card) / "run.json").is_file():  # before the lock: the lock would make the folder
        return f"{card}: no run record"
    try:
        if states.standing(card) == "gone":
            return None
        with states.lock(card, 10):  # re-entrant: move takes it again
```

   - The replaced head holds the old `MUSTER_PANE` check, the read of the run, the branch for a card that is no run and the print for a run that is gone already: the new `archive` below has them again. Keep the lines that follow unchanged: `pipeline.close_orchestrator` … `states.clear(card, "unread")`.
   - Replace the tail, from `    except launcher.LaunchFailure:` through `    return 0` (the end of the old `archive`), with:

```python
    except launcher.LaunchFailure:
        return f"{card}: a launch, a recover or a flush holds the run; try again"
    except core.CommandError as error:
        return str(error)
    if moved is False:
        return f"{card}: the archive is not finished; `{config.muster_name()} recover {card}` finishes it"
    return None


def archive(args):
    """`muster archive <run>`: end a run for good. A Sandboxed run moves to gone (end_run). Any other card (a Full
    access run's, a card that is no run) is archived on the board, as `muster card archive` did."""
    from . import intake, runs  # lazy: as end_run

    card = args.card
    if os.environ.get("MUSTER_PANE"):
        return fail("an agent pane cannot archive a run")
    try:
        run = runs.load(card)
    except (OSError, ValueError):
        run = {}
    if not (run.get("role") or run.get("pipeline")):
        (core.intake_dir() / card / intake.FAILED).unlink(missing_ok=True)  # the line Task 2 added: a start that failed
        try:
            print(core.kanban("archive", card))
        except core.CommandError as error:
            return fail(error, 1)
        return 0
    why = end_run(card)
    if why:
        return fail(why, 1)
    print(json.dumps({"card": card, "state": "gone"}))
    return 0
```

   - **`values`:** after the line `    if args.text is not None:` insert:
     ```python
             if req["kind"] == "cleanup":
                 return "a cleanup request takes --choice"
     ```
   - **`answer`:** after the two lines `    if result == "completed" and kind in ("build", "feedback"):` / `        decisions.execute(rid, f"cli:{os.getpid()}")` insert:

```python
    if result == "completed" and kind == "cleanup":
        from . import cleanup  # lazy: cleanup imports states, which imports status, which imports this module

        cleanup.answered(rid)
```

7. **`engine/muster/progress.py`, `needs`:** replace

```python
        if r.get("status") != "open":
            continue
        kind = r["kind"]
```
   with
```python
        if r.get("status") != "open" or r.get("kind") == "cleanup":
            continue  # a cleanup request asks about a worktree, not the run: it is listed under requests only
        kind = r["kind"]
```

8. **`engine/muster/cleanup.py`.**

   a. Module docstring. Replace

```
any of them, gets one warning card per blocker, in the main chat; archiving the card keeps the worktree, and that
blocker never pings again.
```
   with
```
any of them, gets one warning card per blocker, in the main chat, and a request beside it (ask); its answer Keep it
keeps the worktree, and that blocker never pings again.
```

   Then replace

```
with the workspace, branch, reason and what each choice does. The card is archived when that state changes, or
when the worktree is gone from the disk; a new problem opens a new card. This job never pushes, commits, discards,
deletes a branch, merges or deploys.
```
   with
```
with the workspace, branch, reason and what each choice does. Beside it a request of kind cleanup (ask) asks the
person: Keep it, and Back up and remove for a Sandboxed run whose work can be preserved. Keep it is read from the
request (kept): no new card or request while a warning applies, whatever it then says ("do not ask again"). Back up and
remove archives the run (answered), and the next passes preserve and remove the worktree. The card is archived and the
open request ends when that state changes, or when the worktree is gone from the disk; a new problem opens a new card
and a new request, unless the person answered Keep it. This job never pushes,
commits, discards, deletes a branch, merges or deploys.
```

   b. After the two-line `KEEP = (...)` constant (which stays as it is), add:

```python
REMOVE, KEEP_IT = "Back up and remove", "Keep it"  # the labels of a cleanup request's choices
KEPT = "Kept. Cleanup will not ask about this workspace again while it has unsaved work."
REMOVING = "The run is archived. The next cleanup pass backs up the unsaved work and removes the workspace. The branch is kept."
CHANGED, GONE = "The workspace changed.", "The workspace is gone."  # why a warning's open request ends
```

   c. **`owner_free`:** after the two lines `if req.get("kind") == "design" and req.get("status") == "open":` / `continue  # advisory: ...` insert:

```python
            if req.get("kind") == "cleanup":
                continue  # cleanup's own question: it ends with its warning (end_warning)
```

   d. Directly after `escalate` (after its `return cards.post(...)[0]`), add:

```python
def request_id(signature):
    """The id of a warning's request: 16 hex characters from its key, the same on a repeat (decisions.move_rid). A
    warning that ended (its request is stale) and whose state came back asks again: the next id is made from the stale
    one, so each asking has its own request and a repeat of one asking finds the same."""
    rid = hashlib.sha256(warning_key(signature).encode()).hexdigest()[:16]
    while True:
        try:
            if decisions.load(rid).get("status") != "stale":
                return rid
        except (OSError, ValueError):  # no such request yet: this id is free
            return rid
        rid = hashlib.sha256(rid.encode()).hexdigest()[:16]


def removable(run_card):
    """Whether `muster archive` ends the run: a Sandboxed run (status.sandboxed). False for no run or no record."""
    from . import status  # lazy: scaffolding() and coding() have a local of this name

    try:
        return bool(run_card) and status.sandboxed(runs.load(run_card))
    except (OSError, ValueError):
        return False


def ask(link, reason, signature, run_card=None, overdue=False):
    """The request beside a warning card, made or found (its id is request_id). It offers Keep it, and Back up and
    remove for a warning that is not overdue, of a Sandboxed run, whose work cleanup can preserve. Its id."""
    options = [{"label": KEEP_IT, "description": "Nothing is removed now, and cleanup does not ask about this workspace "
                                                 "again while it has unsaved work."}]
    actions = ["keep"]
    if not overdue and "cannot preserve" not in reason and removable(run_card):
        options.insert(0, {"label": REMOVE, "description": "Archives the run. The next cleanup pass backs up the unsaved "
                                                           "work and removes the workspace. The branch is kept."})
        actions.insert(0, "remove")
    name = str(link.get("repo")).split("/")[-1]
    header = f"Work finished · workspace kept in {name}" if overdue else f"Workspace kept in {name}"
    return decisions.create(
        "cleanup", run_card, rid=request_id(signature), run={"repo": link.get("repo"), "branch": link.get("branch")},
        questions=[{"text": f"Cleanup kept the workspace of {link.get('branch')}: {reason}.", "header": header,
                    "multi": False, "options": options}],
        choices=[[o["label"] for o in options]], actions=actions)["id"]


def kept(held):
    """Whether the person answered Keep it to this warning's request, read from the request (archived or not). While a
    warning applies to the worktree, whatever its signature, cleanup then asks nothing new. False when it cannot be read."""
    try:
        return bool(held.get("request")) and (decisions.load(held["request"]).get("answer") or {}).get("action") == "keep"
    except (OSError, ValueError):
        return False


def given(warned, key, dry, make):
    """The person has this warning already. An entry saved before cleanup asked with a request names none: make() makes
    its request now, with the warning's own id. True on a failure."""
    if warned[key].get("request") or dry:
        return False
    try:
        warned[key]["request"] = make()
    except FAILURES as error:
        say(f"{key}: asking about the kept worktree failed: {error}")
        trace(error)
        return True
    return False


def answered(rid):
    """Act on a cleanup request the person answered. Keep it: the request is done. Back up and remove: the run is
    archived as `muster archive` does it (inbox.end_run), and the next pass backs up the work and removes the worktree.
    A refused archive leaves the request answered, its outcome says why, and the next pass tries again. Safe to repeat:
    inbox.answer calls it at once, and each pass calls it for a request still answered. The request as it is now."""
    from . import inbox  # lazy: inbox imports gateway

    req = decisions.load(rid)
    if req.get("kind") != "cleanup" or req.get("status") != "answered":
        return req
    if (req.get("answer") or {}).get("action") != "remove":
        return decisions.transition(rid, ("answered",), "done", outcome=KEPT)[0]
    why = inbox.end_run(req["run_card"])
    if why:
        return decisions.update(rid, outcome=f"Not removed yet: {why}. The next cleanup pass tries again.")
    return decisions.transition(rid, ("answered",), "done", outcome=REMOVING)[0]


def answers(dry):
    """Act on each cleanup request still answered: a crash came between the tap and the act, or its archive was
    refused. True on a failure."""
    failed = False
    for req in decisions.open_requests():
        if req.get("kind") != "cleanup" or req.get("status") != "answered":
            continue
        if dry:
            say(f"request {req['id']}: would act on its answer")
            continue
        try:
            say(f"request {req['id']}: {answered(req['id']).get('outcome')}")
        except FAILURES as error:
            say(f"request {req['id']}: acting on its answer failed: {error}")
            trace(error)
            failed = True
    return failed
```

   e. **`step`.** Replace

```python
    held = warned.get(key, {})
    if held and (warning[1] != held["sig"] if warning else not (gate and held.get("overdue"))) and not dry:
```
   with
```python
    held = warned.get(key, {})
    stays = bool(held and warning) and kept(held)  # answered Keep it: no new card or request while a warning applies
    if held and not stays and (warning[1] != held["sig"] if warning else not (gate and held.get("overdue"))) and not dry:
```

   In the same function, replace

```python
        reason, signature = warning
        if sent(warned, key, signature):
            return False
```
   with
```python
        reason, signature = warning
        if stays:
            return False
        if sent(warned, key, signature):
            return given(warned, key, dry, lambda: ask(target["link"], reason, signature, target.get("run_card")))
```

   Then, inside the `try:` after `card = escalate(target["link"], ..., target.get("run_card"))`, add the line `            rid = ask(target["link"], reason, signature, target.get("run_card"))`. Replace

```python
        warned[key] = {"sig": signature, "card": card}
        say(f"{name}: kept, {reason}; human warned on card {card}")
```
   with
```python
        warned[key] = {"sig": signature, "card": card, "request": rid}
        say(f"{name}: kept, {reason}; human warned on card {card}, asked in request {rid}")
```

   f. **`end_warning` and `forget`.** Replace

```python
def end_warning(held):
    """Archive a saved warning's card, found by its key when its id was never saved. Its id."""
    return cards.drop(warning_key(held["sig"]), held.get("card"))
```
   with
```python
def end_warning(held, why):
    """End a saved warning: its request, while still open, as stale with `why` (found by request_id, so also one whose
    id a crash kept from the entry), then its card, found by its key when its id was never saved. The card's id."""
    with contextlib.suppress(FileNotFoundError):  # an entry from before requests, or a crash before the request
        decisions.transition(request_id(held["sig"]), ("open", "answered"), "stale", outcome=why)  # answered: its act never came
    return cards.drop(warning_key(held["sig"]), held.get("card"))
```

   In `forget`:
   - The docstring becomes `"""End the target's warning, its request and its card: the state it warned about changed."""`.
   - `end_warning(held)` becomes `end_warning(held, CHANGED)`.

   In `forget_gone`: `card = end_warning(warned[key])` becomes `card = end_warning(warned[key], GONE)`.

   g. **`overdue`.** Replace

```python
    signature = digest([key, "overdue", why])
    if sent(warned, key, signature):
        return False
```
   with
```python
    signature = digest([key, "overdue", why])
    if kept(warned.get(key, {})):
        return False
    if sent(warned, key, signature):
        return given(warned, key, dry, lambda: ask({**(provenance(run_card) or {}), **target.get("link", {})}, why,
                                                   signature, run_card, overdue=True))
```

   Then, inside the `try:` after the `card = escalate(link, why, ..., overdue=True)` call, add `        rid = ask(link, why, signature, run_card, overdue=True)`. Replace `warned[key] = {"sig": signature, "card": card, "overdue": True}` with `warned[key] = {"sig": signature, "card": card, "overdue": True, "request": rid}`.

   h. **`run_once`.** After `    failed = resolve(dry)  # first: a resolved run's stale requests no longer hold its removal` add:

```python
    failed = answers(dry) or failed  # before the targets: a run that Back up and remove archived reads gone
```

9. **Checks.**
   - Run `rg -n 'end_warning\(|inbox.archive|def archive' engine/muster engine/tests`. Every caller must match the new signatures. `tests/test_state_walk.py` calls `inbox.archive(argparse.Namespace(...))`, and that stays good.
   - Run `bash scripts/test-engine.sh -q` once: no test may fail (about 6.5 minutes).
   - Run `bash hooks/glossary.test.sh <path>` on each changed file.

**Verify:** `bash scripts/test-engine.sh tests/test_cleanup.py tests/test_crash_walk.py tests/test_inbox.py tests/test_progress.py tests/test_archive.py tests/test_no_card_read.py -q && (cd engine && uv run ruff check muster tests)`

Before the task the guard node does not exist and the new tests fail; after it everything passes, in about 75 s.

## Task 5
**Home and web Home show a cleanup request as a row of its own**

**Exists because:** a cleanup warning is no longer a card that a person archives. It becomes a request of kind `cleanup` (design point 5, "Cleanup warning"), and design point 7 says Home shows it in Needs you as a row of its own: "Workspace kept in forge", the question's text, and the buttons [Back up and remove] [Keep it]. Today `runs()` in `model.js` drops a request that has no `run_card`, and `asks()` hands every request to its run's row.

**Model:** opus

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `herdr/mods/forge/model.js` (`runs`, `asks`, `confirmOf`, `homeGroups`, `homeRow`), `herdr/mods/forge/main.js` (`requestBlock`: the caption map and the note field), `home/page.js` (`CAPTION` and `requestBlock`), `herdr/mods/forge/model.test.js`, `herdr/mods/forge/answer-block.test.js`, `home/answer.test.js`, `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`. Change no Python, no file under `engine/`, and no text of another row.

**Interfaces:** takes the request that another task of this plan makes the engine print under `requests` in `muster status --json`: `{"id", "kind": "cleanup", "run_card": <run id or null>, "run": {"repo": "owner/name", "branch": ...}, "questions": [{"header", "text", "multi": false, "options": [{label, description}, ...]}], "choices": [["Back up and remove", "Keep it"]] or [["Keep it"]], "actions": null, "recommended": null, "card": null, "tool": null, "checks": ..., "release": null}`. It gives:
- a Needs-you item `{ cleanup: <request>, run: undefined, repo, root: null, on, agents: [], issues: [], at: 0 }` from `homeGroups`;
- a row from `homeRow` with key `cleanup:<machine>:<id>` and `requests: [<request>]`;
- a new field `repo` (from `run.repo`, else null) on every request that `runs()` returns;
- the line `confirmOf` gives for "Back up and remove".

An answer goes through the existing path: `answerArgv` gives `decisions answer <id> --choice=<label>`. Native Home uses `sendAnswer`. Web Home uses `POST /answer`, which finds the request again by its id in `core.musterOf(null).requests`.

**How it is drawn (no new drawing code).** A row with `requests` already gets the Answer button in native Home (`homeView`, `ask` in `main.js`). It also gets the request block under it in web Home (`askUnder` in `page.js`). `actOf` in `server.js` gives it no other step. `archivable(undefined)` is false, so it gets no Archive button. The confirmation is the one a request choice already has: `confirmOf`. In native Home that is the confirm line of `requestBlock` (`this.ask.confirm`, with a destructive button). In web Home it is `confirmPage` with the digest in `POST /answer`. It is not the arm-then-confirm of Archive, which is for a run and not for a request choice. On the hermes backend, `requestBlock` (in both surfaces) draws the question with "Answer in your chat channel" and no button or form, and `POST /answer` refuses `q.backend !== "files"`. So rule 2 holds with no change.

**Steps, test first:**

1. `herdr/mods/forge/model.test.js`: add these two tests right after the test `"problems: a well-formed entry is kept as the engine says it, a malformed one is dropped"`. Its closing lines are exactly:

```js
  assert.deepEqual(runs({ api: 3, runs: [], requests: [] }, "files").problems, []);
});
```

Insert after them:

```js

const KEPT = { id: "k".repeat(16), kind: "cleanup", run_card: "t_1", run: { repo: "o/forge", branch: "fix/label" }, questions: [{ header: "Workspace kept", text: "2 uncommitted or untracked files: a.py, b.py in fix/label", multi: false, options: [{ label: "Back up and remove", description: "Archive the run, back up the files, remove the workspace" }, { label: "Keep it", description: "Do not ask again" }] }], choices: [["Back up and remove", "Keep it"]], actions: null, recommended: null, card: null, tool: null, checks: null, release: null };
test("cleanup: a kept workspace is a Needs-you row of its own, with the request's choices, and its run's row does not carry it", () => {
  const st = runs({ api: 3, runs: [{ card: "t_1", repo: "o/forge", clone: "/c/forge", branch: "fix/label", state: "working" }], requests: [KEPT] }, "files");
  assert.deepEqual(st.requests.map((q) => [q.id, q.kind, q.run_card, q.repo]), [[KEPT.id, "cleanup", "t_1", "o/forge"]]);
  const g = homeGroups({ repos: [], muster: { "": st } });
  const row = homeRow("needs", g.find((x) => x.key === "needs").items.find((it) => it.cleanup));
  assert.deepEqual(row, { key: `cleanup::${KEPT.id}`, lane: "needs", dense: false, tone: "blocked", icon: "circle-help", ref: null, title: "Workspace kept in forge", meta: "2 uncommitted or untracked files: a.py, b.py in fix/label", url: null, requests: [st.requests[0]] });
  const own = g.flatMap((x) => x.items).find((it) => it.run?.card === "t_1");
  assert.deepEqual(own.requests, []); assert.deepEqual(homeRow("flight", own).requests, []); // no run row shows its buttons
  assert.deepEqual(tracks(input({ root: "/r", nwo: "me/r", runs: [RUN], requests: [{ ...st.requests[0] }] })).find((t) => t.branch === "feat/ring").requests, []);
  const q = row.requests[0];
  assert.deepEqual(q.choices[0].map((label) => answerArgv(q, { picks: [label] }).argv), [["decisions", "answer", KEPT.id, "--choice=Back up and remove"], ["decisions", "answer", KEPT.id, "--choice=Keep it"]]);
  assert.equal(confirmOf(q, 0, null), "Back up and remove? The run is archived, and its workspace is removed after a backup.");
  assert.equal(confirmOf(q, 1, null), null);
  assert.equal(confirmOf({ ...q, kind: "question" }, 0, null), null); // only a cleanup request asks for that label
});
test("cleanup: a request with no run is still a row, with no repository in its title; another machine's says which; only a cleanup request may have no run", () => {
  const st = runs({ api: 3, runs: [], requests: [{ ...KEPT, run_card: null, run: null }, { ...KEPT, id: null }, { ...KEPT, id: "q".repeat(16), kind: "question", run_card: null }] }, "files");
  assert.deepEqual(st.requests.map((q) => [q.id, q.run_card, q.repo]), [[KEPT.id, null, null]]);
  const g = homeGroups({ repos: [], muster: { mini: st } });
  const row = homeRow("needs", g.find((x) => x.key === "needs").items[0]);
  assert.equal(row.key, `cleanup:mini:${KEPT.id}`); assert.equal(row.title, "Workspace kept @ mini"); assert.equal(row.meta, KEPT.questions[0].text);
});
```

   What they check. The first test:
   - `runs()` keeps the request and reads its `repo`.
   - The request is a Needs-you row with the exact title, meta and key, and it carries the request.
   - Its run's item and row have no requests, in `homeGroups` and in `tracks()`.
   - Each choice gives the right `decisions answer` argv.
   - "Back up and remove" confirms and "Keep it" does not.

   The second test:
   - A request with no run is kept and named "Workspace kept".
   - A row on another machine adds " @ <machine>".
   - A request with no id is dropped.
   - A question request with no `run_card` is still dropped.

   Every name used here is already imported at the top of the file (`runs`, `homeGroups`, `homeRow`, `tracks`, `answerArgv`, `confirmOf`), and `input` and `RUN` are defined earlier in the file.

2. `herdr/mods/forge/answer-block.test.js`: append at the end of the file. It runs the real `main.js` on `fake-herdr.js`. `LINE`, `home`, `runRow`, `find`, `cx` and `herdr` are already in scope.

```js

test("a cleanup request is a row of its own: its Answer block asks before Back up and remove, and its run's row has no Answer", async () => {
  const kept = { id: "k1", kind: "cleanup", run_card: "t_1", run: { repo: "o/forge", branch: "fix/t_1" }, questions: [{ text: "2 files are not committed in fix/t_1", multi: false }], choices: [["Back up and remove", "Keep it"]] };
  const v = home({ runs: [runRow("t_1", { state: "working" })], requests: [kept] }); v.draw();
  assert.notEqual(v.row("t_1").act?.label, "Answer"); assert.deepEqual(v.row("t_1").requests, []);
  const row = v.h.order.find((r) => r.key === "cleanup::k1");
  assert.equal(row.title, "Workspace kept in forge"); assert.equal(row.act.label, "Answer");
  row.act.go(cx); assert.ok(v.draw().includes("2 files are not committed in fix/t_1"));
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  find(v.h.requestBlock(v.q("k1"), null), "rq-k1-0-0").click({}, cx);
  assert.equal(v.h.ask.confirm, "k1"); assert.ok(v.draw().includes("Back up and remove? The run is archived, and its workspace is removed after a backup.")); assert.deepEqual(seen, []);
  find(v.h.requestBlock(v.q("k1"), null), "rq-k1-merge").click({}, cx);
  await new Promise((r) => setTimeout(r, 10));
  assert.deepEqual(seen, [["decisions", "answer", "k1", "--choice=Back up and remove"]]);
});
```

   What it checks:
   - The run row gets no Answer button and no requests.
   - The cleanup row has its own Answer button, which opens the block.
   - The first tap on "Back up and remove" only shows the confirm line and runs nothing.
   - The confirm button (`rq-<id>-merge` is the existing id of that button) runs `decisions answer k1 --choice=Back up and remove`.

3. `home/answer.test.js`: append at the end of the file. `setup`, `rq`, `POST`, `musters`, `setReq` and `hidden` are defined above in the file.

```js

// A cleanup request (design 2026-12-12-one-run-record-no-cards, point 7): a row of its own in Needs you, answered by its id.
const KEPT = { id: "kp1", kind: "cleanup", backend: "files", run_card: "c1", repo: "o/forge", questions: [{ text: "2 files are not committed in feat/labels", multi: false, hints: ["", ""] }], choices: [["Back up and remove", "Keep it"]], actions: null, recommended: null, card: null, tool: null, note: null, checks: null, release: null };

test("a cleanup request is a row of its own in Needs you: its forms answer it by id, and Back up and remove asks first", async () => {
  const { f, req, app } = setup();
  f.store.get("forge.muster.").files.requests = [req, KEPT];
  const b = (await app(rq())).body;
  assert.ok(b.includes("Workspace kept in forge") && b.includes("2 files are not committed in feat/labels") && b.includes("<b>Cleanup</b>"));
  assert.ok(b.includes('name="pick" value="Back up and remove"') && b.includes('name="pick" value="Keep it"') && b.includes('name="id" value="kp1"'));
  const needs = f.core.homeLanes({ root: "/r/forge", on: null }).lanes.find((l) => l.key === "needs").rows;
  assert.deepEqual(needs.find((r) => r.run?.card === "c1").requests.map((q) => q.id), ["rq1"]); // the run's row keeps only its own request
  assert.deepEqual(needs.find((r) => r.key === "cleanup::kp1").requests, [KEPT]);
  const r = await app(POST("/answer", "id=kp1&pick=Back up and remove"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Back up and remove? The run is archived, and its workspace is removed after a backup."));
  assert.equal(musters(f).length, 0);
  assert.equal((await app(POST("/answer", hidden(r.body, "/answer")))).status, 303);
  assert.equal((await app(POST("/answer", "id=kp1&pick=Keep it"))).status, 303);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "kp1", "--choice=Back up and remove"], ["decisions", "answer", "kp1", "--choice=Keep it"]]);
});

test("a cleanup request on the hermes backend is a row with no form, and a post runs nothing", async () => {
  const { f, app } = setup();
  setReq(f, { ...KEPT, backend: "hermes" });
  const b = (await app(rq())).body;
  assert.ok(b.includes("Workspace kept in forge")); assert.ok(!b.includes('value="kp1"'));
  await app(POST("/answer", "id=kp1&pick=Keep it"));
  assert.equal(musters(f).length, 0);
});
```

   The seed in `home/fake.js` stores requests that `runs()` has already read, so `KEPT` here is in that form, with `repo`.

   What the first test checks:
   - Home's page draws the row, its caption and both pick buttons, with the request's id.
   - The run row `c1` keeps only `rq1`.
   - A POST of "Back up and remove" shows the confirm page and runs nothing.
   - The confirmed POST runs `decisions answer kp1 --choice=Back up and remove`, and "Keep it" runs at once.

   What the second test checks: on hermes, the row is drawn with no form, and a POST runs nothing.

4. Run `node --test herdr/mods/forge/model.test.js herdr/mods/forge/answer-block.test.js home/answer.test.js`. All five new tests fail, and nothing else fails.

5. `herdr/mods/forge/model.js`. Make these six exact replacements. Each old string occurs once.

   a. In `runs`, the request filter:

```js
  const qs = list(status.requests).filter((q) => q && str(q.id) && str(q.run_card)).map((q) => ({
```
   becomes
```js
  const qs = list(status.requests).filter((q) => q && str(q.id) && (str(q.run_card) || q.kind === "cleanup")).map((q) => ({ // a cleanup request may name no run
```

   b. In `runs`, the last field of a request:

```js
    release: q.release && typeof q.release === "object" ? { ask: str(q.release.ask), branch: str(q.release.branch), changes: list(q.release.changes) } : null,
  }));
```
   becomes
```js
    release: q.release && typeof q.release === "object" ? { ask: str(q.release.ask), branch: str(q.release.branch), changes: list(q.release.changes) } : null,
    repo: str(q.run?.repo), // the repository of the request's run ("owner/name"): a cleanup request's row names it
  }));
```

   c. `asks`:

```js
const asks = (requests, run) => (requests ?? []).filter((q) => q.run_card === run.card && q.backend === run.backend);
```
   becomes
```js
const asks = (requests, run) => (requests ?? []).filter((q) => q.kind !== "cleanup" && q.run_card === run.card && q.backend === run.backend); // a cleanup request is a row of its own (homeGroups)
```

   d. `confirmOf`, its last two lines:

```js
  if (r && label === "Roll back") return `Roll back now? What that release carried is reverted, and ${r.branch} moves again.`;
  return null;
```
   become
```js
  if (r && label === "Roll back") return `Roll back now? What that release carried is reverted, and ${r.branch} moves again.`;
  if (req.kind === "cleanup" && label === "Back up and remove") return "Back up and remove? The run is archived, and its workspace is removed after a backup.";
  return null;
```

   e. `homeGroups`, after the `problems` loop:

```js
    items.needs.push({ problem: p, run: undefined, title: r?.title ?? null, repo: (r?.repo ?? "").split("/").pop() || null, root: here?.root ?? null, on: m || null, agents: [], issues: [], at: p.at });
  }
```
   becomes
```js
    items.needs.push({ problem: p, run: undefined, title: r?.title ?? null, repo: (r?.repo ?? "").split("/").pop() || null, root: here?.root ?? null, on: m || null, agents: [], issues: [], at: p.at });
  }
  for (const [m, st] of Object.entries(muster ?? {})) for (const q of st?.requests ?? []) { // a workspace that cleanup kept: a row of its own, also when its run has a row (asks leaves it out)
    if (q.kind === "cleanup") items.needs.push({ cleanup: q, run: undefined, repo: (q.repo ?? "").split("/").pop() || null, root: null, on: m || null, agents: [], issues: [], at: 0 });
  }
```

   f. `homeRow`, before the `problem` row:

```js
  if (it.problem) return {
```
   becomes
```js
  if (it.cleanup) return { key: `cleanup:${it.on ?? ""}:${it.cleanup.id}`, lane, dense: false, tone: "blocked", icon: "circle-help", ref: null, title: `Workspace kept${it.repo ? ` in ${it.repo}` : ""}${it.on ? ` @ ${it.on}` : ""}`, meta: it.cleanup.questions[0]?.text ?? "", url: null, requests: [it.cleanup] }; // its buttons are the request's choices (the Answer block)
  if (it.problem) return {
```

6. `herdr/mods/forge/main.js`, in `requestBlock`:

```js
    const k = tokens(), caption = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" }[q.kind] ?? q.kind;
```
   becomes
```js
    const k = tokens(), caption = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back", cleanup: "Cleanup" }[q.kind] ?? q.kind;
```

   `home/page.js`:

```js
const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" };
```
   becomes
```js
const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back", cleanup: "Cleanup" };
```

6b. A cleanup request takes a choice only (the engine refuses a typed answer: "a cleanup request takes --choice"). So neither Home offers a note for it.
   - `home/page.js`, in `requestBlock`: `const typed = q.kind !== "permission" && one ? form(` becomes `const typed = q.kind !== "permission" && q.kind !== "cleanup" && one ? form(`. Add to `home/answer.test.js` the test `"a cleanup request has no field to type in"`: with `setReq(f, KEPT)` the page of `rq()` has no `name="text"` inside the request's block (if the page has another text field, cut the body to the block of `kp1` first).
   - `herdr/mods/forge/main.js`: `noteKind` (about line 22) says which note a request gets, and null for none; it feeds the making of the fields and the "Write a note" button. Its line `const noteKind = (q) => (q.backend !== "files" || (q.kind !== "permission" && q.questions.length !== 1) ? null : NOTES[q.kind] ? q.kind : "change");` becomes `const noteKind = (q) => (q.backend !== "files" || q.kind === "cleanup" || (q.kind !== "permission" && q.questions.length !== 1) ? null : NOTES[q.kind] ? q.kind : "change"); // a cleanup request takes a choice only`. Then read `requestBlock` to its end: if it draws `Field(note)` or `write()` for a question without asking `noteKind(q)`, draw neither for a cleanup request there. Add to the new test in `answer-block.test.js` that the block of `k1` has no element with the id `rq-k1-write` and no field, with the helpers the file already has.

7. Docs: one sentence each.
   - In `herdr/mods/forge/AGENTS.md`, replace `opens an agent on the issue with /forge:start. Start work asks` with:

     `opens an agent on the issue with /forge:start. A request of kind `cleanup` (a workspace that cleanup kept) is a Needs-you row of its own and never a run row's (`asks` in `model.js` leaves it out): "Workspace kept in <repository>", the question's text, and its choices in the Answer block; "Back up and remove" asks first (`confirmOf`). Start work asks`
   - In `home/AGENTS.md`, replace `opens an agent on the issue with /forge:start. Test: ` with the same inserted sentence, ending in ` Test: `.

   Then run `bash hooks/glossary.test.sh <path>` on each changed file. It must print `glossary.test.sh: OK`.

8. Run `node --test herdr/mods/forge/*.test.js home/*.test.js`. No test may fail. No existing test changes.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js home/*.test.js && grep -q 'q.kind !== "cleanup"' herdr/mods/forge/model.js`

## Task 6
**What is open on the board at the change is carried over once**

**Exists because:** an Activate card that is blocked today, and a review card that is live today, have no record yet; after Tasks 1 and 3 the engine would no longer show them (design point 8).

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `engine/muster/cards.py`, `engine/muster/runs.py` (one call in `flush`), `engine/tests/test_no_card_read.py`, `engine/tests/conftest.py` (only if step 4 says so), new `engine/tests/test_carry_cards.py`.

**Interfaces:** takes `run.json` `"review_due"` (Task 1: `{"head", "cycle"}`, cycle an int or None) and `run.json` `"activation"` (Task 3: `{"kind", "text", "url", "head", "title", "at"}`). Gives `cards.carry()` and the marker file `<data dir>/cards-carried`.

**Steps, test first:**

1. Add to `engine/tests/test_no_card_read.py` and run it: it fails.

```python
def test_the_open_cards_are_carried_once():
    assert has("cards", "carry", "CARRIED") == ["carry", "CARRIED"]
    assert "cards.carry()" in source("runs", "flush")
```

2. `cards.py` (pull request 3 deletes this module, and this function with it). Add `import time` and `from . import config` if they are missing, and at the end of the module:

```python
CARRIED = "cards-carried"  # <data dir>/cards-carried: carry() ran


def carry():
    """Once for a data dir, when muster stops reading these cards: a blocked Activate card becomes run.json "activation",
    and the newest live review card of a run becomes run.json "review_due". Only a run with a run.json, and only a key
    the run does not have yet. Then the marker is written and the board is never read for this again. A board or a run
    that cannot be read: no marker, and the next flush tries again. A cleanup warning needs no carry: the cleanup pass
    makes the request of a warning that stands."""
    from . import launcher, runs, states
    from . import status as board  # lazy; renamed, status() is a function here

    marker = config.data_dir() / CARRIED
    if marker.exists():
        return
    try:
        live = board.cards()
    except (sqlite3.Error, core.CommandError, OSError, ValueError):
        return
    done = True
    for c in live:
        key, parts = c.get("key") or "", (c.get("key") or "").split(":")
        review = review_key(key)
        if key.startswith("muster-activate:") and len(parts) == 3 and c.get("status") == "blocked":
            run_card, name = parts[1], "activation"
            reason = c["comments"][-1]["body"] if c.get("comments") else ""
            value = {"kind": "unknown" if reason.startswith("Activation unknown") else "steps", "text": reason,
                     "url": None, "head": parts[2], "title": c.get("title") or "", "at": time.time()}
        elif review:
            run_card, name = review[0], "review_due"
            value = {"head": review[1], "cycle": int(review[2]) if (review[2] or "").isdigit() else None}
        else:
            continue
        if not (runs.run_dir(run_card) / "run.json").is_file():
            continue
        try:
            with states.lock(run_card):
                if name == "review_due" or not runs.load(run_card).get(name):  # live is oldest first: the newest review wins
                    runs.save_key(run_card, name, value)
        except (launcher.LaunchFailure, OSError, ValueError):
            done = False
    if done:
        marker.write_text("")
```

   Check two things in the code and fit the function to them: that `board.cards()` (`status.cards`) gives each card its `comments` and lists the cards oldest first in standalone muster (`files_backend.cards` sorts by `created_at`), and what `cards.py` imports already. A review card that is live but whose run already has a newer `review_due` from Task 1's code cannot be told apart here; that is why the carry runs once, at the first flush after the change, before a new review can be due. The stored `text` of a carried activation is the card's block text, which already holds the link, so `url` is None and `decisions.activation_reason` gives the text as it is.
3. `runs.py`, `flush`: before the loop over the runs (after the flush lock is taken; read the function to find the first line that works on runs), add:

```python
        try:
            cards.carry()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the cards: {error}")
```

   with the indent of that place, and import `cards` the way `flush` imports its other modules.
4. Run `bash scripts/test-engine.sh tests/test_runs.py tests/test_inbox.py tests/test_state_walk.py -q`. The carry now runs in the first flush of each test. If a test breaks because of it (a fake board that cannot list its cards, or a count of board calls), the fixture `sandbox` in `engine/tests/conftest.py` writes the marker for every test (`(config.data_dir() / "cards-carried")` after the data dir exists; read the fixture to see where the data dir is made), and the tests of step 5 remove it first. Do this only if a test breaks, and say so in the commit message.
5. New `engine/tests/test_carry_cards.py`, on the file board (follow `engine/tests/test_inbox.py`: its `home` fixture and its `card(key, status)` helper; block a card with `files_backend.call(config.settings["board"], ["block", id, "<text>", "--kind", "needs_input"])`). Tests:
   - `test_a_blocked_activate_card_becomes_the_runs_activation`: a run made with `stored.make("t_1", {})`, a card with key `muster-activate:t_1:h1`, title `Activate · T (PR #7)`, blocked with the text `Merged; activation not verified.\nhttps://github.com/o/r/pull/7\nrestart`. After `cards.carry()`: `run.json` `"activation"` has kind `steps`, head `h1`, that title and that text, and `inbox.blocked([])` has the row `t_1:activation` with that text as `reason`. A text that starts "Activation unknown" gives kind `unknown`.
   - `test_a_done_activate_card_and_a_card_with_no_run_are_not_carried`.
   - `test_the_newest_live_review_card_becomes_the_review_that_is_due`: two live cards `review:t_1:h1` and `review:t_1:h2:2` give `{"head": "h2", "cycle": 2}`; an archived review card is not read.
   - `test_the_carry_runs_once`: the marker exists after the first call; a card made afterwards is not carried; an activation the run already has is not written over.
   - `test_a_busy_run_keeps_the_carry_for_the_next_flush`: make `states.lock` raise `launcher.LaunchFailure` for the run (monkeypatch); no marker is written; the next call carries.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_carry_cards.py tests/test_runs.py -q && (cd engine && uv run ruff check muster tests)`

## Task 7
**The manual and the coordinator's skill say where these facts live**

**Exists because:** the manual and the coordinator's skill tell a person and the coordinator to read, comment on, complete or archive an Activate card, a cleanup warning card and a "design needed" card; the engine no longer reads those cards.

**Model:** sonnet

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`. `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None` for a record that is no Sandboxed run with a stored state. An *intake record* is a file under `intake/<id>/` (`core.intake_dir()`); its id is also the id of the issue's card. A *request* is a file under `decisions/` (`muster/decisions.py`).
- The aim of this plan: no decision is read from a review card, an Activate card, a cleanup warning card, the cue card of a "design needed" record or the card of an intake record. Each fact gets a home in a record (`run.json`, an intake record, a request), and the code reads that. A *wait card* is not part of this plan: code that reads a wait card or its marker file (`core.WAIT_KIND`) stays as it is.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `unblock`, `complete`, `archive`, `notify-subscribe`; `cards.post`; `cards.drop`). Do not change a read that only serves the card write itself: `cards.post`, `cards.expect`, `cards.drop`, `cards.end_reviews`, `cleanup.end_left_reviews`, `core.subscribe`, `core.switch_mode`, `intake.archive`, the status reads in `intake.issue_card` and `adhoc.launch_run` (a run that takes the record writes that card), the card read in `launcher.report_failure`, `effects.set_card`, `states.carry`, `states.outside`, and the create calls whose result gives a card id.
- The card of a Full access run (`track.is_ours(run)`) is not changed by this plan. `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task adds its guard test to it first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Files:** `docs/muster/reference.md`, `engine/skills/coordinate/SKILL.md`, `skills/coordinate/SKILL.md` (a copy: `cp` it from the source under `engine/`), `docs/decisions/2026-12-12-one-run-record-no-cards.md` (one paragraph).

**Interfaces:** takes, as facts to describe: `muster activated <run> --evidence FILE [--unverified]` and the `blocked` row `{"card": "<run id>:activation", "title", "block_kind": "needs_input", "reason", "run_card"}` (Task 3); the `blocked` row of a start that failed, whose `card` is the intake record's id (Tasks 2 and 3); the request of kind `cleanup` with the choices "Back up and remove" and "Keep it" (Task 4); a `design-needed` row of `reviews` whose `card` is the intake record's id, the same as its `run_card` (Task 1); a revised pull request listed under `reviews` with its `head` and the run's id as `card` (Task 1).

**Steps:**

1. Read both files whole first. Write in the files' own style: short plain sentences, the words of `GLOSSARY.md`. Cards still exist until pull request 3, so do not delete the sections that describe them (`## Cards` in both files); change only what a person or the coordinator must now do differently, and say in one sentence in each `## Cards` section that the engine reads none of these cards any more except a wait card, and that the lists of `muster status --json` and `muster decisions list --json` are what to read.
2. `docs/muster/reference.md`:
   - The part about activation after a merge (it starts about line 338; the line with `hermes kanban list --board muster` is about 352) and the Activate lines of `## Cards` (about 398 to 407): the handoff is in the run's record and shows as a row under `blocked` whose `card` is `<run id>:activation` and whose `run_card` is the run. The coordinator records the result with `muster activated <run> --evidence FILE`, or with `--unverified` when the human reported it done and it could not be checked. Completing the Activate card by hand no longer ends the row. Where the text says `hermes kanban list` shows everything merged but not verified, say that `muster decisions list --json` shows it under `blocked`.
   - "Warnings that ask you" (about lines 445 to 455) and the cleanup line of `## Cards` (about 397): a warning is a request in `requests` (kind `cleanup`) with the choices "Back up and remove" (the run is archived; the next cleanup pass backs up the unsaved work and removes the workspace; the branch is kept) and "Keep it" (nothing is removed, and cleanup does not ask about this workspace again while it has unsaved work). Home shows it as a row "Workspace kept in <repository>". Archiving the warning card does nothing. A warning for work that cannot be preserved, and one for a workspace kept a day after its work ended, offer "Keep it" only.
   - The label intake (about lines 56 to 77 and 170 to 171): a "design needed" row is listed from its record until the label is removed, the issue closes or a run takes the issue; archiving its cue card does not end it. A start that failed before a run was registered is a row under `blocked` with the retry in its reason; `muster archive <the row's card>` ends the row, and the next tick starts the issue again.
   - The command list (about lines 497 to 506) gets `muster activated`; the line about `muster decisions list` says "the blocked runs, the activations that are not verified and the starts that failed" where it says "the blocked cards". The `--json` shapes (about 513 to 525): the `card` of a `design-needed` row is the record's id; a `blocked` row of an activation has `run_card`.
   - The line about review cards (about 395, 396 and 426): a review that is due is listed from the run's record.
3. `engine/skills/coordinate/SKILL.md`:
   - `## Cards` (about lines 197 to 219) and "On a wake, or a row in reviews or blocked" (about 226 to 248): a row whose `card` ends in `:activation` is an activation that is not verified; its `reason` holds the steps; do not read a card for it. A request of kind `cleanup` is the human's to answer: tell them the reason and the two choices, and never answer it, push, commit, discard or remove anything yourself. A `design-needed` row is read from the row itself.
   - Step 4, "Activate card, when the human speaks" (about lines 301 to 310): the two `muster card comment` and `muster card complete` commands become one: `muster activated <run_card of the row> --evidence FILE` with the command of the live check and its output in the file, or `--unverified` with the reason in the file when it could not be checked. Keep the rule that the coordinator does this only when the human says the activation is done, and keep the read-only live check.
   - `## You must not` (about line 371): where it allows "completing an Activate card as step 4 says", it allows "recording an activation with `muster activated` as step 4 says". Add: never answer a request of kind `cleanup`.
   - Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
4. `docs/decisions/2026-12-12-one-run-record-no-cards.md`: at the end of point 9 add: "Pull request 2 ships in three parts: the run card (part 1, #547), the other cards but a wait card (part 2), and the wait card (part 3). In part 2 the intake gets one more record, \"start failed\" (`intake/<id>/start-failed.json`), for a start that failed before a run was registered: it was a blocked issue card. The commit and the cycle of a review that is due were only in the key of the review card: they live in `run.json` `\"review_due\"`, which the review effect writes and the move to `merged` or `gone` clears. \"Keep it\" holds while the workspace has unsaved work, whatever the warning then says. `muster activated` takes `--unverified` for a report that could not be checked, as the Activate card had both summaries. A cleanup request offers \"Back up and remove\" and \"Keep it\"; no text of today offers \"Retire the run\"."
5. Run `bash hooks/glossary.test.sh docs/muster/reference.md engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md docs/decisions/2026-12-12-one-run-record-no-cards.md`; if the script takes one path, run it once for each.

**Verify:** `grep -q 'muster activated' docs/muster/reference.md && grep -q 'muster activated' skills/coordinate/SKILL.md && ! grep -q 'muster card complete' skills/coordinate/SKILL.md && grep -q 'Back up and remove' docs/muster/reference.md && grep -q 'start-failed.json' docs/decisions/2026-12-12-one-run-record-no-cards.md && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash scripts/test-engine.sh tests/test_prompts.py -q`

## Not in this plan

- **The wait card and its marker file.** A wait becomes a request in part 3. Until then `inbox.blocked` lists a run's open wait card from the board, and `adhoc.wait_says`, `states.read` and the other readers of the marker stay.
- **Card writes, the card of a Full access run, `muster card show`, Hermes mode.** Pull request 3. The texts on the cards ("archive this warning card", "on its Activate card") stay while the cards are written.
- **A row of `STATES` or `MOVES`.** None changes.
- **Two reads of an intake record's card.** `intake.issue_card` and `adhoc.launch_run` still read whether the card can be written, because a run that takes the record writes that card. Pull request 3 ends both, with the card.
- **A carry of intake records.** A "design needed" record from before this change has no `"cued"`: its cue is sent once more, which the card's key makes harmless. An issue card that is blocked today with no run gets no "start failed" record: the next tick starts that issue once more.
- **Buttons on the row itself in native Home.** A cleanup request's row has the button "Answer", which opens the Answer block with the two choices, as every request row does. Web Home shows both buttons under the row.
- **An overdue warning in standalone muster.** Cleanup makes one only for a run with a conversation record, which is Hermes. A cleanup request that is answered in a Hermes chat is acted on by the next cleanup pass.
- **"Retire the run" as a choice of a cleanup request.** No text of today offers it.
- **The status contract fixture** (`engine/tests/contract/status/files.json`): no new key and no new row.
- **A learnings entry.** `/forge:review-branch` writes it.
