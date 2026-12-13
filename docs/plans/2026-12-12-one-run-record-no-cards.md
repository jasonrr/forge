# Plan: a wait is a request, and nothing reads the wait card or its marker file (pull request 2 of 3, part 3)

**Goal:** When the agent of a Sandboxed run waits for a person, the engine keeps that fact in one request of kind `wait`, with what opened it. No code reads the wait card or the marker file `muster-wait` to decide something. The wait card is still written, as a copy.

**Design:** `docs/decisions/2026-12-12-one-run-record-no-cards.md` (points 5, 7, 8 and 10)

**Branch:** `feat/one-run-record-no-cards-4`

**Verify the whole feature:** `bash scripts/test-engine.sh -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`

**Where this stands.** The design's pull request 2 ships in three parts. Part 1 (#547) and part 2 (#549) are merged: no code reads the run card of a Sandboxed run, a review card, an Activate card, a cleanup warning card or an intake card. This plan is part 3, the last read of the board. Pull request 3 then deletes the card writes and Hermes mode.

**Before this ships.** On the human's machine (checked 2026-12-13 in `~/.muster/data`): two runs have a marker file, `t_cd5ffa67` (retired) and `t_d17d8979` (gone). Neither waits. A run that waits at the release is carried over by Task 5.

**The model.** Today `events.open_wait` posts a wait card and writes its id in the file `runs/<run>/muster-wait` (the marker). About 20 places read the marker ("does this run wait?") or the text of the card ("what opened the wait?"). After this plan:

- A wait is a request file `decisions/<id>.json` of kind `"wait"`, status `"open"` while the run waits, with the fields `opened` (what opened it, one word of `decisions.OPENED`), `detail` (the text for the person), `key`, `title`, `ask` (the agent's questions, or None) and `card` (the id of the wait card, a copy).
- A run has one open wait at most. `decisions.wait(run_card)` returns it, or None. `decisions.waits()` returns all of them.
- A wait asks no question that a tap can answer. So the lists of requests do not show it: `decisions.read_all`, and so `open_requests`, `for_run_card` and `states.grouped`, leave out kind `wait`. A wait is listed where its card was listed: as a row of `blocked` in `muster status --json` and `muster decisions list`.
- A question that a tap can answer (a pipeline's question, a Blocked question, a permission) keeps its own request, as today. Its wait stands beside it, as the wait card does today.

**Patterns followed.** A request kind that most lists skip: the kind `cleanup` (`progress.needs`, `inbox.end_asks`). A lock for one check-and-write of a request: `decisions.locked`. A fact carried once from the board: `cards.carry` and `states.carry`. A test helper that writes a record by hand: `engine/tests/stored.py`. A kill point at a new request: `test_cleanup_dies_between_the_warning_card_and_its_request` in `engine/tests/test_crash_walk.py`. The guard tests: `engine/tests/test_no_card_read.py`.

## Task 1
**A wait is a request of kind wait, and `events.open_wait` makes it**

**Exists because:** the fact "this run waits, and this opened the wait" lives only in a marker file and in the text of a card. Every later task needs a record to read in their place.

**Model:** opus

**Files:** `muster/decisions.py`, `muster/events.py`, `muster/effects.py`, `muster/adhoc.py`, `muster/pipeline.py`, `muster/conflicts.py`, `muster/runs.py`, `muster/inbox.py`, `muster/cleanup.py`, `tests/stored.py`, `tests/test_no_card_read.py`, `tests/test_events.py`, `tests/test_inbox.py`, `tests/test_cleanup.py`, `tests/test_crash_walk.py`, `tests/test_runs.py`, `tests/test_pipeline_design.py`, `tests/test_track_sessions.py`, and each test file that calls or wraps `open_wait` or `close_wait` (find them with `rg -n 'open_wait|close_wait' engine/tests`).

**Interfaces:**
- **Gives:** `decisions.WAIT`, `decisions.OPENED`, `decisions.wait(run_card)`, `decisions.waits()`, `decisions.read_all(archive, waits=False)`; `events.open_wait(link, detail, key, opened, ask=None, bridged=False)`, `events.copy_wait(wait, link, pages)`, `events.close_wait(run_card, event)`; the effect argument `"opened"`; the test helper `stored.wait(card, opened="asked", detail="The agent is waiting for you.", copy=None, key=None)`.
- **Until Task 5:** `events.copy_wait` still writes the id of the wait card into the marker file, and `events.close_wait` still removes the file, so the readers of the marker (Tasks 2 to 4 move them) keep working meanwhile. Each of these lines carries the comment `# the marker: its readers move to the request, then this line goes`.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`; its id is called its card in the code (`run["card"]`). `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None`. A *request* is a file under `decisions/` (`muster/decisions.py`). A *wait* is the request of kind `"wait"` that `events.open_wait` makes and `events.close_wait` ends. The *wait card* is a card on the board that `events.copy_wait` posts for a wait. The *marker* is the file `runs/<id>/muster-wait` (`core.WAIT_KIND`), which held the id of the wait card.
- The aim of this plan: no code reads the wait card or the marker to decide something. `decisions.wait(card)` is the only way to ask whether a run waits, and the wait's field `opened` is the only way to ask what opened it.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `complete`, `archive`, `notify-subscribe`; `core.subscribe`). A read that only serves the card write itself stays: the `status(card)` and `expect(card, ...)` calls inside `events.copy_wait` and `events.close_wait`, and the `notify-list` read in `adhoc.deliver`.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. An assert on the status of a wait card (`board["cards"]["t_wait1"] == "archived"`) stays: the card is still written. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`, and from Task 1 `wait(card, opened, detail, copy, key)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task changes its guard test first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Steps:**

1. Guard test first. Add to `engine/tests/test_no_card_read.py`, run `bash scripts/test-engine.sh tests/test_no_card_read.py -q`, and see it fail:

   ```python
   def test_a_wait_is_a_request():
       from muster import events

       assert has("decisions", "WAIT", "OPENED", "wait", "waits") == ["WAIT", "OPENED", "wait", "waits"]
       assert list(inspect.signature(events.open_wait).parameters) == ["link", "detail", "key", "opened", "ask", "bridged"]
       assert list(inspect.signature(events.close_wait).parameters) == ["run_card", "event"]
       assert has("events", "STALE_CLAIM") == [] and has("events", "copy_wait") == ["copy_wait"]
       assert "decisions.wait(card)" in source("events", "moved") and "wait_card" not in source("events", "moved")
       assert "O_EXCL" not in source("events", "open_wait")  # no claim by a file: the request is the claim
       assert "decisions.WAIT" in source("inbox", "answer") and "decisions.WAIT" in source("cleanup", "owner_free")
       assert '"close_wait"' in source("cleanup", "retired")
   ```

2. `muster/decisions.py`. Add the two constants below the line `TERMINAL = ("done", "failed", "stale")`:

   ```python
   WAIT = "wait"  # the kind of a wait: the agent of a run waits for a person (events.open_wait makes it, close_wait ends it)
   # What opened a wait, its "opened": the agent asked (a hook's notification), the multiplexer shows its pane blocked, a
   # revision stopped, a role wrote a blocked note, an agent is idle and not finished, a pipeline's step asks, the Build
   # question ended unsettled, a conflict run cannot start or land.
   OPENED = ("asked", "pane", "stalled", "note", "idle", "step", "build", "conflicts")
   ```

   Replace `read_all` with the three functions below.

   ```python
   def read_all(archive, waits=False):
       """Every readable request in decisions/ (or archive/); a file that does not parse is logged and skipped. Not a wait
       (kind "wait") unless waits: a wait asks no question, so no list, count or channel of requests shows it. wait() and
       waits() read the open ones."""
       out = []
       for path in sorted((root() / "archive" if archive else root()).glob("*.json")):
           try:
               req = json.loads(path.read_text())
           except (OSError, ValueError) as error:
               core.log("decisions", f"{path.name}: unreadable, skipped: {error}")
               continue
           if waits or not (isinstance(req, dict) and req.get("kind") == WAIT):
               out.append(req)
       return out


   def waits():
       """Every open wait, oldest first. A wait holds "run_card", "opened" (a word of OPENED), "detail" (the text for the
       person), "key", "title", "ask" (the agent's questions, or None) and "card" (the id of its wait card, a copy on the
       board, or None while none is posted)."""
       return sorted((r for r in read_all(False, waits=True) if isinstance(r, dict) and r.get("kind") == WAIT
                      and r.get("status") == "open"), key=lambda r: r.get("created_at", 0))


   def wait(run_card):
       """The run's open wait, or None. A run has one at most (events.open_wait)."""
       return next((r for r in waits() if r.get("run_card") == run_card), None)
   ```

   Change no caller of `read_all`: `open_requests`, `for_run_card`, `states.grouped` and `inbox.requests` now list no wait, and that is the aim.

3. `muster/events.py`. Delete the constant `STALE_CLAIM`. Replace the functions `open_wait` and `close_wait` with the three functions below. `where`, `asked`, `muster_pages`, `status` and `expect` are in the module already.

   ```python
   def open_wait(link, detail, key, opened, ask=None, bridged=False):
       """The agent of a run waits for a person: one request of kind "wait" for the run (decisions.wait), which holds what
       opened it. A run has one open wait at most: a call while one is open makes no second one, and only finishes that
       wait's card. The check and the create are one step under a lock of their own, so of two passes only one makes it.
       The wait card (copy_wait) is a copy: when the board fails, the wait stands, this raises, and the caller's next try
       finishes the card."""
       run_card = link["card"]
       if opened not in decisions.OPENED:
           raise ValueError(f"open_wait: {opened!r} is no word of decisions.OPENED")
       standing = states.standing(run_card)
       if standing in (None, "gone"):  # ended, its pull request in review: questions still page
           return f"notification: run {run_card} is {standing or 'not read'}, no wait"
       with decisions.locked(f"{run_card}-wait"):
           wait = decisions.wait(run_card)
           if wait is None:
               name, _ = where(link)
               wait = decisions.create(
                   decisions.WAIT, run_card, opened=opened, detail=detail or "The agent is waiting for you.", key=key,
                   title=link.get("title") or f"{name} waiting for you", ask=ask, card=None,
                   run={"repo": link.get("repo"), "pane": link.get("pane"), "kind": "adhoc", "branch": link.get("branch")})
       copy_wait(wait, link, bridged or bool(ask))
       return f"notification: wait {wait['id']} open"


   def copy_wait(wait, link, pages):
       """The wait card: the board's copy of an open wait, written until pull request 3. Nothing reads it to decide. Its id
       is kept on the request ("card"). Safe to repeat: a card that exists is subscribed and blocked only while it is
       still ready, so a card whose subscribe or block failed is finished, and a card that a person closed is left."""
       from . import runs  # lazy: runs imports this module

       run_card, card = link["card"], wait.get("card")
       if not card:
           _, ref = where(link)
           card = json.loads(core.kanban(
               "create", "--body",
               f"Waiting for you. run card {run_card} | {ref} | pane {link['pane']} | "
               f"worktree {link['worktree']}\n{link.get('provenance', core.PROVENANCE)}"
               + asked(wait.get("ask")),
               "--idempotency-key", wait["key"], "--created-by", core.CREATED_BY, "--json",
               "--", wait["title"]))["id"]
           decisions.update(wait["id"], card=card)
           (runs.run_dir(run_card) / core.WAIT_KIND).write_text(card)  # the marker: its readers move to the request, then this line goes
       if status(card) != "ready":
           return
       if not muster_pages(runs.run_dir(run_card), link, pages):
           core.subscribe(card, run_card)
       # "--": the agent's question may start with "--" (e.g. "--kind=..."); argparse would read it as a flag.
       core.kanban("block", "--kind", "needs_input", "--", card, wait["detail"])
       expect(card, "blocked", "notification")


   def close_wait(run_card, event):
       """End the run's open wait, when it has one. Its card (the copy) is archived first: a board that fails keeps the
       wait open, and the caller's next try closes both. Then the request ends (done, with the event as its outcome)."""
       from . import runs  # lazy: runs imports this module

       wait = decisions.wait(run_card)
       if wait is None:
           return f"{event}: no wait open"
       card = wait.get("card")
       if card:
           if status(card) != "archived":
               core.kanban("archive", card)
           expect(card, "archived", event)
       decisions.transition(wait["id"], ("open",), "done", outcome=event)
       (runs.run_dir(run_card) / core.WAIT_KIND).unlink(missing_ok=True)  # the marker: its readers move to the request, then this line goes
       return f"{event}: wait {wait['id']} closed"
   ```

   In the same file:
   - `moved`: its last two lines become the three lines below. The saved event stays queued until the wait has its card, as today: in Hermes mode the card's subscription is the ping. The words "no wait card opened" stay (a test matches them). Delete the import of `runs` in `moved` when nothing else in the function uses `runs`.

   ```python
           wait = decisions.wait(card)
           if "open_wait" in names and not (wait and wait.get("card")):  # the effect logs a failed card: the entry stays
               raise core.CommandError(f"run {card}: no wait card opened; the next flush tries again")
   ```

     The names `wait` and `waits` are also parameters or locals in a few functions of `decisions.py` (`run_lock`, `moved`, a local at about line 1055). Inside those bodies the new functions are hidden. That is harmless: none of them calls the new functions.
   - `enqueue`: delete the parameter `pin`, its comment line, and `proposal=pin` in the call of `runs.enqueue`. Run `rg -n -F 'events.enqueue(' engine/muster engine/tests`: no caller passes a fifth argument (if one does, stop and report).
   - The module docstring (about line 11) says that the id of the wait card is kept in `<git dir>/muster-wait`: change the sentence to say that the wait is a request of kind `wait` (`decisions.wait`) and that its card is a copy.

4. `muster/effects.py`. Replace the two effects:

   ```python
   @effect("checked")
   def open_wait(card, args, n):
       """The run's wait, as events.open_wait makes one: "detail", "key" (default <card>:pipeline:<the steps record's
       request>), "opened" (what opened it, a word of decisions.OPENED; default "step"), "ask" (the agent's questions) and
       "bridged". A wait card that fails to post is logged: the wait stands (events.moved checks that it does), and the
       next open of the run finishes its card."""
       from . import adhoc, events, pipeline, runs  # lazy: see the module docstring

       key = args.get("key") or f"{card}:pipeline:{pipeline.load(card)['request']}"
       try:
           events.open_wait(adhoc.as_link(runs.load(card)), detail=args.get("detail"), key=key,
                            opened=args.get("opened") or "step", ask=args.get("ask"), bridged=bool(args.get("bridged")))
       except runs.ERRORS as error:
           runs.log(f"{card} move {n}: the wait card is not posted: {error}")


   @effect("checked")
   def close_wait(card, args, n):
       """End the run's open wait, when it has one."""
       from . import events  # lazy: see the module docstring

       events.close_wait(card, args.get("event") or "move")
   ```

5. The callers. Each gets the new parameters and names what opened the wait. Change only the call, not the condition around it (Tasks 2 and 3 change the conditions).

   | Where | Change |
   |---|---|
   | `adhoc.stalled` | the args of its `events.moved` get `"opened": "stalled"` |
   | `adhoc.deliver`, `event == "notification"` | read `opener = entry.get("opened") or "asked"` (an entry that the old code saved has no such key). The pipeline branch calls `events.open_wait(as_link(run), entry["detail"], entry["key"], opener, entry.get("ask"), entry.get("bridged", False))`. The other branch puts `"opened": opener` in the args. Both lose `proposal`. |
   | `adhoc.deliver`, the move with `note_text(run['role'])` in its detail | the args get `"opened": "note"` |
   | `adhoc.deliver`, `event == "idle"` | the args get `"opened": "idle"` |
   | every `events.close_wait(directory, event)` in `adhoc.py` (in `close_note_wait`, and in `deliver` twice) | the first argument becomes the run's id: `run["card"]`. In `deliver` the local `card` is the run's id until the notification branch assigns it again, so `run["card"]` is the safe name there. |
   | `adhoc.revised` | `events.close_wait(card, "revised")` (`card` is the run's id in that function) |
   | `runs.multiplexer_block` | the call `enqueue(card, "notification", ...)` gets `opened="pane"` (`runs.enqueue` saves extra keys on the entry) |
   | `pipeline.page` | `events.open_wait(adhoc.as_link(run), wait_detail(run, state), f"{card}:pipeline:{state['request']}", "step", bridged=True)` |
   | `pipeline.build_finish` (the line `args.update(detail=orchestrator.lines(why, ans), key=f"{card}:pipeline:build")`) | add `opened="build"` to the `update` |
   | `conflicts.tell` | `events.close_wait(run["card"], "conflicts")`, and `events.open_wait(adhoc.as_link(run), <the same text>, f"{run['card']}:conflicts:{what}", "conflicts")` |
   | any other caller that `rg -n 'open_wait\(|close_wait\(' engine/muster` shows | the same rule. A caller that opens a wait and fits no word of `decisions.OPENED`: stop and report. |

   The pipeline's two moves that name the effect `open_wait` with no `key` (`pipeline.stop`, the root cause step) need no change: the effect's default is `"step"`.

6. `muster/inbox.py`, `answer`: a wait has no answer. Right after the line `rid, kind = args.id, req["kind"]` add:

   ```python
       if kind == decisions.WAIT:
           return fail(f"{rid} is a wait, not a question: answer in the run's pane, or end the run with "
                       f"`{config.muster_name()} archive {req['run_card']}`")
   ```

   `config` is imported in the module (`blocked` uses it).

   `muster/cleanup.py`: a wait is not a question that holds a workspace, and a run that is retired waits no more.
   - `owner_free` reads the files of `decisions/` itself, not through `read_all`. Below its two lines `if req.get("kind") == "cleanup":` and `continue` add `if req.get("kind") == decisions.WAIT:` and `continue  # a wait asks no question: its card held no workspace either`.
   - `retired`: the effect list of its move to `gone` becomes `["set_card", "close_wait"]` (it was `["set_card"]`).
   - Run `rg -n -F 'root().glob' engine/muster`. `decisions.read_all` and `cleanup.owner_free` are the readers this task knows. Another function that reads the request files itself: stop and report it.

7. `tests/stored.py`: add the helper, with `core` and `decisions` in the import line.

   ```python
   def wait(card, opened="asked", detail="The agent is waiting for you.", copy=None, key=None):
       """An open wait of the test's run, as events.open_wait leaves one. copy: the id of its wait card."""
       req = decisions.create(decisions.WAIT, card, opened=opened, detail=detail, key=key or f"{card}:wait:1",
                              title="", ask=None, card=copy, run={})
       if copy:
           (runs.run_dir(card) / core.WAIT_KIND).write_text(copy)  # the marker: its readers move to the request, then this line goes
       return req
   ```

8. Tests in `tests/test_events.py` (its fixture `board` fakes the board; its run is `t_abc123`, stored `working`; `RUN` is the link). First the existing ones (line numbers are of the file today, about):
   - the helper `wait(event, message)` (line 93) calls `events.open_wait(git_dir, RUN, message, key)` and `events.close_wait(git_dir, event)`: it calls `events.open_wait(RUN, message, key, "asked")` and `events.close_wait("t_abc123", event)`;
   - the direct calls with `board["git_dir"]` as the first argument (lines 236, 245, 328, 334, 348, 355 and 362) get the new parameters;
   - the test at line 131 (a second wait makes no card) keeps its promise with the new parameters;
   - the tests at lines 161, 171, 180 and 188 (a subscribe, a block or an archive that fails) keep their promises: where one reads the marker file, it reads `decisions.wait("t_abc123")["card"]` instead;
   - the tests at lines 200 (two hooks that race for the marker) and 256 (an empty marker that is old) test the claim by a file, which is gone: delete them.

   Then add these:
   - `test_open_wait_makes_one_request_that_says_what_opened_it`: `events.open_wait(RUN, "Why?", "t_abc123:wait:1", "asked")`. Then `decisions.wait("t_abc123")` has `kind == "wait"`, `status == "open"`, `opened == "asked"`, `detail == "Why?"`, `key == "t_abc123:wait:1"`, `card == "t_wait1"`, and `board["cards"]["t_wait1"] == "blocked"`.
   - `test_a_second_open_while_one_is_open_makes_no_second_wait`: a second call with another key and `"idle"`. `len(decisions.waits()) == 1`, its `opened` is still `"asked"`, and the board has one wait card.
   - `test_a_board_that_fails_keeps_the_wait_and_the_next_open_finishes_its_card`: with `board["fail"]["create"] = 1`, the call raises `core.CommandError`, and `decisions.wait("t_abc123")["card"] is None`. The same call again: one wait, its card `blocked`. A second test of the same shape with `board["fail"]["block"] = 1`: after the failure the card is `ready`, after the repeat it is `blocked`, and `board["blocks"]` counts one block.
   - `test_close_wait_ends_the_request_and_archives_its_card`: after an open, `events.close_wait("t_abc123", "prompt")`. `decisions.wait("t_abc123") is None`, `decisions.load(<id>)["status"] == "done"` with `outcome == "prompt"`, and the card is `archived`. A second close returns a text that ends with `"no wait open"` and calls the board for nothing (`board["calls"]` does not grow).
   - `test_a_card_that_does_not_archive_keeps_the_wait_open`: with `board["fail"]["archive"] = 1` the close raises and `decisions.wait("t_abc123")` is still open; the repeat closes it.
   - `test_a_run_that_is_gone_gets_no_wait`: `stored.put("t_abc123", "gone")`, then an open: `decisions.waits() == []` and no `create` call reached the board.
   - `test_open_wait_refuses_a_word_that_is_no_opener`: `"other"` raises `ValueError`.
   - `test_a_wait_is_in_no_list_of_requests`: with a wait open, `decisions.open_requests(orchestrated=True) == []`, `decisions.for_run_card("t_abc123") == []`, `inbox.requests() == []`, and `decisions.read_all(False, waits=True)` holds it.
   - `test_a_wait_cannot_be_answered`: put this one in `tests/test_inbox.py`, which has the fixture `home` and the helper `run(capsys, ...)` for a command. Make a run with `stored.make`, a wait with `stored.wait`, and run `decisions answer <the wait's id> --text x` as the other tests of that file run `decisions answer`. The exit code is not 0, the output names `archive`, and the wait is still open.
   - `test_a_wait_with_no_card_keeps_its_event_queued`: the promise of `events.moved`. With `board["fail"]["create"] = 1`, `events.moved("t_abc123", ("working",), "asking", {"detail": "Why?", "key": "t_abc123:wait:1", "opened": "asked"}, ["open_wait"])` raises `core.CommandError` that matches "no wait card opened"; the wait is open with `card` None. The same call again raises nothing, and the card is `blocked`.
   - Say in the commit message which tests went.
   - In `tests/test_cleanup.py`: `test_an_open_wait_does_not_hold_the_workspace` (a run that only has an open wait, made with `stored.wait`, passes `cleanup.owner_free(<run>)`; follow the nearest test that calls `owner_free` or expects the text "decision request", found with `rg -n 'owner_free|decision request' engine/tests/test_cleanup.py`), and `test_a_retired_run_waits_no_more` (follow `test_a_done_run_whose_folder_git_lists_as_prunable_is_retired`, about line 2504: the same world and the same pass, with `stored.wait(<the run>)` before the pass; after it `decisions.wait(<the run>) is None`).

9. Other tests.
   - `tests/test_runs.py` writes the marker by hand in four tests (about lines 343, 477, 1268 and 1629). A line such as `(run1 / "muster-wait").write_text("t_wait9")` becomes `stored.wait(CARD, copy="t_wait9")` with the test's own name for the run's id, and with `opened="pane"` where the test is about `multiplexer_block`. The test at about line 343 (an empty marker, "claimed, then killed before the card id was recorded") tests the claim that is gone: write it for the request (`stored.wait(CARD)` with no `copy`, then the test's own delivery; afterwards the card is posted and blocked, and `decisions.wait(CARD)["card"] == "t_wait1"`).
   - Each test that wraps or fakes `events.open_wait` with the old parameters (`tests/test_pipeline_loop.py` about lines 93 to 106 and 669, `tests/test_orchestrator_build.py` about 420, `tests/test_pipeline_branch.py` about 247, `tests/test_moves_hooks.py` about 90, `tests/test_state_walk.py` about 693 to 722, `tests/test_blocked_request.py` about 303, 354 and 365, `tests/test_track_sessions.py` about 171): give the fake or the call the new parameters `(link, detail, key, opened, ask=None, bridged=False)`. A direct call names the opener that fits its text (`"asked"` for a question).
   - `tests/test_pipeline_design.py` calls `pipeline.events.close_wait(runs.run_dir(...), "pipeline")` at about lines 612 and 639: the first argument becomes the run's id. A folder there is not refused, it only closes nothing, so these two must be changed by hand.
   - After a first try that the board failed, the run now has a wait with no card (`decisions.wait(<run>)["card"] is None`) where it had no marker. `tests/test_blocked_request.py` (about lines 255 to 286) and `tests/test_state_walk.py` (about 684 to 710) walk that case: their asserts on the outbox, on the board and on `runs.wait_card` still hold, because the marker is written with the card. If one fails, read why before you change it: a late card, or an event that left the queue, is a fault of the engine step.
   - `tests/test_crash_walk.py`: one new kill point, between the wait and its card. Follow the test that has `die_once(monkeypatch, pipeline.events, "open_wait")` (about line 201): the same fixture and the same steps, with `die_once(monkeypatch, pipeline.events, "copy_wait")`, named `test_muster_dies_between_a_wait_and_its_card`. After the crash: `decisions.wait(<the run>)` is open and its `card` is None. After the next flush: one open wait, its `card` is set, and that card is `blocked` on the fake board.

10. Run the Verify command. Then `rg -n 'open_wait\(|close_wait\(' engine/muster engine/tests`: no call has a folder as its first argument.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_events.py tests/test_runs.py tests/test_moves_hooks.py tests/test_crash_walk.py tests/test_blocked_request.py tests/test_pipeline_loop.py tests/test_conflicts.py tests/test_inbox.py tests/test_state_walk.py tests/test_orchestrator_build.py tests/test_pipeline_branch.py tests/test_pipeline_design.py tests/test_track_sessions.py tests/test_cleanup.py -q && (cd engine && uv run ruff check muster tests)`

## Task 2
**What opened a wait is read from the request, not from the text of its card**

**Exists because:** four places read the comments of the wait card to learn what opened it (`adhoc.wait_says`). That is a decision read from a card, and a changed text would change the decision.

**Model:** sonnet

**Files:** `muster/adhoc.py`, `muster/decisions.py`, `muster/conflicts.py`, `tests/test_no_card_read.py`, and the tests that feed these four places (`tests/test_revision_retry.py`, `tests/test_blocked_revision.py`, `tests/test_blocked_request.py`, `tests/test_conflicts.py`, `tests/test_review_end.py`, `tests/test_role_waits.py`, `tests/test_role_runs.py`, `tests/test_state_walk.py`).

**Interfaces:**
- **Takes** from Task 1: `decisions.wait(run_card)` (the run's open wait, a dict, or None), its field `opened` (`"stalled"` for a revision that stopped, `"note"` for a role's blocked note, `"conflicts"` for a conflict run that cannot start or land) and its field `key`; `events.close_wait(run_card, event)`; `stored.wait(card, opened, detail, copy, key)`.
- **Gives:** `adhoc.opened(card, *words)`. `adhoc.wait_says` is deleted.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`; its id is called its card in the code (`run["card"]`). `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None`. A *request* is a file under `decisions/` (`muster/decisions.py`). A *wait* is the request of kind `"wait"` that `events.open_wait` makes and `events.close_wait` ends. The *wait card* is a card on the board that `events.copy_wait` posts for a wait. The *marker* is the file `runs/<id>/muster-wait` (`core.WAIT_KIND`), which held the id of the wait card.
- The aim of this plan: no code reads the wait card or the marker to decide something. `decisions.wait(card)` is the only way to ask whether a run waits, and the wait's field `opened` is the only way to ask what opened it.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `complete`, `archive`, `notify-subscribe`; `core.subscribe`). A read that only serves the card write itself stays: the `status(card)` and `expect(card, ...)` calls inside `events.copy_wait` and `events.close_wait`, and the `notify-list` read in `adhoc.deliver`.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. An assert on the status of a wait card (`board["cards"]["t_wait1"] == "archived"`) stays: the card is still written. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`, and from Task 1 `wait(card, opened, detail, copy, key)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task changes its guard test first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Steps:**

1. Guard test first. In `engine/tests/test_no_card_read.py`, add these lines at the end of `test_a_wait_is_a_request`, run the file, and see it fail:

   ```python
       assert has("adhoc", "wait_says") == [] and has("adhoc", "opened") == ["opened"]
       assert "kanban" not in source("adhoc", "opened") and "kanban" not in source("conflicts", "tell")
       for module, name in (("adhoc", "close_note_wait"), ("adhoc", "revised"), ("decisions", "rereview"), ("conflicts", "tell")):
           assert "wait_says" not in source(module, name), (module, name)
   ```

2. `muster/adhoc.py`. Replace the function `wait_says` with:

   ```python
   def opened(card, *words):
       """Whether one of these opened the run's open wait (decisions.OPENED): the wait itself says what opened it."""
       wait = decisions.wait(card)
       return wait is not None and wait.get("opened") in words
   ```

   - `close_note_wait`: delete the line `notes = (STALLED, note_text(run["role"]))`. The condition `if always or wait_says(directory, *notes):` becomes `if always or opened(run["card"], "stalled", "note"):`. In its docstring, the sentence "The card's own block text says whose it is, so nothing is kept here and a retry decides the same way." becomes "The wait says what opened it (its \"opened\"), so a retry decides the same way."
   - `revised`: `if wait_says(runs.run_dir(card), STALLED):` becomes `if opened(card, "stalled"):`.
   - The comment on the constant `STALLED` ("opens its wait card's text (close_note_wait)") becomes "the text of a wait that a stopped revision opened".
   - `STALLED` and `note_text` stay: they are the texts for the person.
   - `close_note_wait` keeps its parameter `directory` in this task (another line of it still reads the marker; Task 3 changes that line and removes the parameter).

3. `muster/decisions.py`, `rereview`: `if adhoc.wait_says(runs.run_dir(run_card), adhoc.STALLED):` becomes `if adhoc.opened(run_card, "stalled"):`. If `runs` is then used nowhere else in the function, take it out of the function's import line (the lint fails on an import that nothing uses).

4. `muster/conflicts.py`. `tell` becomes (the text of the wait does not change; keep the two f-string lines of today's call as they are):

   ```python
   def tell(run, what=None, why=None):
       """Say once per head, with a wait of the finished run, why its conflict run cannot start or land; with no reason, or
       for a new head, the wait that said so closes. The wait's key names the head."""
       card, key = run["card"], f"{run['card']}:conflicts:{what}"
       wait = decisions.wait(card)
       if wait is not None and wait.get("opened") == "conflicts" and not (why and wait.get("key") == key):
           events.close_wait(card, "conflicts")
       if why:
           events.open_wait(adhoc.as_link(run),
                            f"{CANNOT}{what}. Fix the cause and it tries again by itself, or merge {run['base']} into "
                            f"{run['branch']} yourself.\nCause: {core.display(decisions.redact(adhoc.said(why)))}",
                            key, "conflicts")
   ```

   `CANNOT` stays: it is the text for the person.

5. Tests. Two tests call `adhoc.wait_says` themselves: `tests/test_role_runs.py` (about line 370) and `tests/test_state_walk.py` (about line 637). `adhoc.wait_says(<folder>, adhoc.STALLED)` becomes `adhoc.opened(<run>, "stalled")`, a call with `adhoc.note_text(...)` becomes `adhoc.opened(<run>, "note")`, and a call with another text becomes an assert that the text is in `decisions.wait(<run>)["detail"]`. Then run the test files named under **Files**. A test that made the wait by the real flow (a hook event, a flush) passes with no change: Task 1 writes `opened` at each opener. A test that set the text of a wait card by hand so that `wait_says` matched (a comment put in `board["comments"]`, or a marker written by hand with a card whose comment holds `adhoc.STALLED`, `adhoc.note_text(...)` or `conflicts.CANNOT`) makes the wait with `stored.wait(card, opened="stalled")`, `"note"` or `"conflicts"` and the same `copy` id; for a conflicts wait give `key=f"{card}:conflicts:{what}"` with the test's own `what`. Add these tests:
   - in `tests/test_blocked_revision.py` (beside `test_another_kinds_open_wait_card_is_not_a_block`): a wait with `opened="asked"` and a detail that holds the text of `adhoc.STALLED` is not closed by `adhoc.close_note_wait(run, directory, "stop")`; a wait with `opened="stalled"` and any other detail is closed. This is the proof that the text decides nothing.
   - in `tests/test_conflicts.py`: `conflicts.tell(run, what, why)` twice with the same `what` leaves one open wait and one card; with another `what` the first wait is `done` and a second one is open; `conflicts.tell(run)` closes it; a wait with `opened="asked"` is not closed by `conflicts.tell(run)`.

6. Run `rg -n -F 'wait_says' engine/muster engine/tests`: nothing is left.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_revision_retry.py tests/test_blocked_revision.py tests/test_blocked_request.py tests/test_conflicts.py tests/test_review_end.py tests/test_role_waits.py tests/test_role_runs.py tests/test_state_walk.py -q && (cd engine && uv run ruff check muster tests)`

## Task 3
**Whether a run waits is read from the request, not from the marker file**

**Exists because:** twelve places ask "does this run wait?" by looking for the marker file. The file can stay behind after a crash or be missing while a wait is open; the request is the record.

**Model:** sonnet

**Files:** `muster/adhoc.py`, `muster/runs.py`, `muster/states.py`, `muster/bridge.py`, `tests/test_no_card_read.py`, `tests/test_runs.py`, `tests/test_bridge.py`, and each test that fails because it wrote or read the marker by hand.

**Interfaces:**
- **Takes** from Task 1: `decisions.wait(run_card)` (the run's open wait, a dict with `"id"`, `"created_at"` (seconds), `"card"` (the id of its wait card, or None), or None when the run does not wait); `stored.wait(card, opened, detail, copy, key)`.
- **Gives:** `runs.multiplexer_block(card, agent, flagged, flag)` and `adhoc.close_note_wait(run, event, always=False)` (in both the parameter `directory` is gone); `adhoc.wait_copy(card)`.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`; its id is called its card in the code (`run["card"]`). `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None`. A *request* is a file under `decisions/` (`muster/decisions.py`). A *wait* is the request of kind `"wait"` that `events.open_wait` makes and `events.close_wait` ends. The *wait card* is a card on the board that `events.copy_wait` posts for a wait. The *marker* is the file `runs/<id>/muster-wait` (`core.WAIT_KIND`), which held the id of the wait card.
- The aim of this plan: no code reads the wait card or the marker to decide something. `decisions.wait(card)` is the only way to ask whether a run waits, and the wait's field `opened` is the only way to ask what opened it.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `complete`, `archive`, `notify-subscribe`; `core.subscribe`). A read that only serves the card write itself stays: the `status(card)` and `expect(card, ...)` calls inside `events.copy_wait` and `events.close_wait`, and the `notify-list` read in `adhoc.deliver`.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. An assert on the status of a wait card (`board["cards"]["t_wait1"] == "archived"`) stays: the card is still written. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`, and from Task 1 `wait(card, opened, detail, copy, key)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task changes its guard test first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Steps:**

1. Guard test first. In `engine/tests/test_no_card_read.py`, add these lines at the end of `test_a_wait_is_a_request`, run the file, and see it fail:

   ```python
       for module in ("adhoc", "states", "bridge", "conflicts", "pipeline", "decisions", "effects"):
           assert "WAIT_KIND" not in source(module) and "wait_card(" not in source(module), module
       assert "WAIT_KIND" not in source("runs", "multiplexer_block")
       assert "directory" not in inspect.signature(importlib.import_module("muster.runs").multiplexer_block).parameters
       assert has("adhoc", "clear_dead_claim") == []  # no code writes an empty marker any more
   ```

2. `muster/adhoc.py`. Add below `opened` (Task 2 made it; if you work without Task 2's code, put it below `note_text`):

   ```python
   def wait_copy(card):
       """The id of the wait card of the run's open wait, or None: the card whose notifier event a delivery acks."""
       return (decisions.wait(card) or {}).get("card")
   ```

   Then change each read. The left column is today's code; find it with `rg -n 'WAIT_KIND|wait_card' engine/muster/adhoc.py`.

   | In | Today | Becomes |
   |---|---|---|
   | `end_wait` | `card, marker = run["card"], runs.run_dir(run["card"]) / core.WAIT_KIND` and `if not marker.exists() or runs.pending(card):` and `if at is None or at < marker.stat().st_mtime:` | `card = run["card"]`, then inside the `try`: `wait = decisions.wait(card)`, `if wait is None or runs.pending(card):`, and `if at is None or at < wait["created_at"]:` |
   | `close_note_wait` | `not runs.wait_card(directory)` | `not decisions.wait(run["card"])`. Nothing in the function uses `directory` now: the signature becomes `close_note_wait(run, event, always=False)`, and each caller (four in `deliver`, and the tests that `rg -n -F 'close_note_wait(' engine/muster engine/tests` shows) drops that argument. |
   | `stalled` | `return runs.wait_card(directory)` | `return wait_copy(run["card"])` |
   | `deliver`, the prompt branch | `not (directory / core.WAIT_KIND).exists()` | `not decisions.wait(card)` (at that line `card` is the run's id) |
   | `deliver`, the notification branch | `card = runs.wait_card(directory)` | `card = wait_copy(run["card"])` |
   | `deliver`, the blocked note of an ended revision | `return runs.wait_card(directory) or card` | `return wait_copy(run["card"]) or card` |
   | `deliver`, `event == "idle"` | `return runs.wait_card(directory)` | `return wait_copy(run["card"])` |
   | `reconcile` | `if (directory / core.WAIT_KIND).exists() and not run.get("multiplexer_blocked"):` | `if decisions.wait(card) and not run.get("multiplexer_blocked"):` |
   | `reconcile` | `runs.multiplexer_block(card, directory, agent, run.get("multiplexer_blocked"), flag)` | `runs.multiplexer_block(card, agent, run.get("multiplexer_blocked"), flag)` |
   | `stall` | `if (directory / core.WAIT_KIND).exists() or runs.owned(card):` | `if decisions.wait(card) or runs.owned(card):` |
   | `handle` (the function that takes a hook event; about line 1301) | `if event == "prompt" and not (runs.run_dir(card) / core.WAIT_KIND).exists() and not runs.pending(card):` | `if event == "prompt" and not decisions.wait(card) and not runs.pending(card):` and, on the line above it, the comment `# ponytail: one read of the open requests at each tool call; keep the wait's id in run.json if a hook gets slow` |

   The words "wait card" and "marker" in the docstrings and comments of these functions name the wait now: say "wait" where the text means the fact, and "wait card" only where it means the card on the board. Delete a local `directory` that nothing uses after the change. Delete the function `clear_dead_claim` and its one call in `deliver`: it cleared an empty marker, and since Task 1 no code writes one.

3. `muster/runs.py`, `multiplexer_block`: the parameter `directory` goes, and the line `wait = (directory / core.WAIT_KIND).exists()` becomes `wait = decisions.wait(card) is not None`. The module imports `config, core, events, launcher, multiplexers` at the top; `decisions` is imported by `events` at its top, so `from . import decisions` can join the top import line (if that makes an import cycle at start, import it inside the function as the function imports `adhoc`). In the docstring, "opens a wait card with its reason" becomes "opens a wait with its reason", and the last sentence "directory holds the run's wait marker." goes.

4. `muster/states.py`, `read`: the line `"wait": run is not None and bool(runs.wait_card(directory)),` becomes `"wait": wait is not None,`. Before the line `stamps = list(times.values())` add:

   ```python
       wait = decisions.wait(card) if run is not None else None  # ponytail: one read of the open requests for each run
       if wait is not None:
           files.append(decisions.root() / f"{wait['id']}.json")  # its time counts for "changed", as a request's does
   ```

   `decisions` is imported in `read` as the function imports its other modules (it calls `decisions.for_run_card` already). The docstring of `read` says "whether a wait card is open": it becomes "whether a wait is open".

5. `muster/bridge.py`, `wait`: delete the four lines that read the marker (`try:`, `wait_card = (directory / core.WAIT_KIND).read_text().strip() or None`, `except OSError:`, `wait_card = None`), and pass `wait=None` in the `decisions.create` call. No code reads that field of a request. Delete the parameter `directory` only if nothing else in the function uses it; if you delete it, change its caller in `adhoc.handle` and the Full access caller that `rg -n -F 'bridge.wait(' engine/muster engine/tests` shows.

6. Tests.
   - `tests/test_runs.py` calls `runs.multiplexer_block(CARD, run1, ...)` in three places (about lines 1227, 1228 and 1260): drop the folder argument.
   - `tests/test_bridge.py`, the test `test_question_request_is_created_with_everything_the_plan_lists` (about lines 60 to 66): it writes the marker into its folder and asserts `req["wait"] == "t_wait"`. Delete the line that writes the marker, and assert `req["wait"] is None`.
   - Run the files of the Verify command. A test that wrote the marker by hand and now fails makes the wait with `stored.wait(card, copy="<the id it wrote>")`. A test that asserts `runs.wait_card(<folder>)`, or that the marker file exists or does not (`tests/test_conflicts.py`, `tests/test_role_waits.py`), still passes, because the marker is written until Task 5: leave it for Task 5.
   - Add to `tests/test_runs.py`, beside the tests of `multiplexer_block`: `test_a_marker_file_alone_is_no_wait`: write `(runs.run_dir(CARD) / "muster-wait").write_text("t_wait9")` with no request; `adhoc.reconcile` is not held back by it (follow the nearest test of `reconcile` in that file for the fake agent), and `states.read(CARD)["wait"] is False`.
   - `adhoc.end_wait` needs no new test: the two tests of `tests/test_revision_retry.py` that end a pull request before and after the wait (about lines 233 and 254; they call the helper `ended(board, state, time.time() ± n)`) prove it, with the time the wait was made in place of the time of the file. They must pass unchanged.

7. Run `rg -n 'WAIT_KIND|wait_card\(' engine/muster`: what is left is in `muster/core.py` (the constant), `muster/runs.py` (`wait_card` itself and the module docstring), `muster/events.py` (the two marker lines of Task 1) and `muster/inbox.py` (`blocked`, which Task 4 changes). Anything else: stop and report.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_runs.py tests/test_events.py tests/test_state_walk.py tests/test_role_waits.py tests/test_revision_retry.py tests/test_blocked_request.py tests/test_bridge.py tests/test_pipeline_loop.py tests/test_blocked_revision.py tests/test_fail_forever_walk.py -q && (cd engine && uv run ruff check muster tests)`

## Task 4
**The blocked list shows a wait from its request, and reads no board**

**Exists because:** `inbox.blocked` still takes the cards of the board and lists the blocked ones that are wait cards. It is the last list that reads the board.

**Model:** sonnet

**Files:** `muster/inbox.py`, `muster/status.py`, `tests/test_no_card_read.py`, `tests/test_inbox.py`, `tests/test_status.py`, `tests/test_activation.py`, `tests/test_carry_cards.py`, and each test that calls `inbox.blocked` with an argument.

**Interfaces:**
- **Takes** from Task 1: `decisions.waits()` (every open wait, oldest first; each a dict with `"id"`, `"run_card"`, `"title"`, `"detail"`); `stored.wait(card, opened, detail, copy, key)`.
- **Gives:** `inbox.blocked()` with no parameter. A row for a wait: `{"card": <the wait's id>, "title": <its title>, "block_kind": "needs_input", "reason": <its detail>, "run_card": <the run's id>}`.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`; its id is called its card in the code (`run["card"]`). `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None`. A *request* is a file under `decisions/` (`muster/decisions.py`). A *wait* is the request of kind `"wait"` that `events.open_wait` makes and `events.close_wait` ends. The *wait card* is a card on the board that `events.copy_wait` posts for a wait. The *marker* is the file `runs/<id>/muster-wait` (`core.WAIT_KIND`), which held the id of the wait card.
- The aim of this plan: no code reads the wait card or the marker to decide something. `decisions.wait(card)` is the only way to ask whether a run waits, and the wait's field `opened` is the only way to ask what opened it.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `complete`, `archive`, `notify-subscribe`; `core.subscribe`). A read that only serves the card write itself stays: the `status(card)` and `expect(card, ...)` calls inside `events.copy_wait` and `events.close_wait`, and the `notify-list` read in `adhoc.deliver`.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. An assert on the status of a wait card (`board["cards"]["t_wait1"] == "archived"`) stays: the card is still written. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`, and from Task 1 `wait(card, opened, detail, copy, key)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task changes its guard test first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Steps:**

1. Guard test first. In `engine/tests/test_no_card_read.py`:
   - in `test_the_blocked_list_and_the_activation_come_from_records`, the line `assert "in waits" in code  # of the board, only a run's open wait card is still listed (part 3 ends that)` becomes `assert "in waits" not in code and "decisions.waits()" in code and "wait_card" not in code`;
   - add at the end of `test_a_wait_is_a_request`: `assert list(inspect.signature(importlib.import_module("muster.inbox").blocked).parameters) == []`.
   Run the file and see both fail.

2. `muster/inbox.py`, `blocked`:
   - the signature becomes `def blocked():`;
   - `found, waits = [], set()` becomes `found = []`, and the line `waits.add(runs.wait_card(file.parent))` goes;
   - the last statement (the `return found + [...]` over `cards`) becomes:

   ```python
       for wait in decisions.waits():  # where its wait card was listed, with the id of the wait: no row of a run has it
           try:
               if ((config.data_dir() / "runs" / wait["run_card"] / "run.json").is_file()
                       and states.standing(wait["run_card"]) != "gone"):  # a run that is gone waits no more
                   found.append({"card": wait["id"], "title": wait.get("title") or "", "block_kind": "needs_input",
                                 "reason": wait.get("detail") or "", "run_card": wait["run_card"]})
           except bad:
               continue
       return found
   ```

   - in the docstring, the sentence "Of the board, only a run's open wait card is still listed (part 3 of the change makes a wait a request)." becomes "A run's open wait (decisions.waits) is a row with the wait's id, as its wait card was." Delete `runs` from the function's import line when nothing else in the function uses it.
   - `list_`: `blocked=blocked(cards)` becomes `blocked=blocked()`. The local `cards` stays: `status.run_problems` takes its ids.

3. `muster/status.py`, `snapshot`: `inbox.blocked(live)` becomes `inbox.blocked()`, and `live = cards()` becomes `live = cards(comments=False)`: the comments of the blocked cards were read for this list only, and `snapshot` uses the ids of `live` and nothing else (check that with a read of the function; if another line reads `c["comments"]`, leave `cards()` and report it). Run `rg -n -F 'blocked(' engine/muster/gateway.py engine/muster/channels engine/muster/status.py engine/muster/inbox.py` and change any other call of `inbox.blocked` the same way.

4. Tests.
   - `rg -n -F 'inbox.blocked(' engine/tests`: each call loses its argument (today: `tests/test_activation.py` about line 163 and `tests/test_carry_cards.py` about line 32, both `inbox.blocked([])`). A test whose row came from a blocked wait card on the fake board (it wrote a marker or opened a wait, and put a blocked card in the list it passed) gets its row from the wait: make it with `stored.wait(card, detail="<the reason the test expects>", copy="<the card id>")` and expect `"card"` to be the wait's id (`stored.wait` returns the request) and `"run_card"` to be the run's id.
   - Add to `tests/test_inbox.py`:
     - `test_a_wait_is_a_blocked_row_with_its_own_id`: a run made with `stored.make`, a wait made with `stored.wait(card, opened="idle", detail="The agent has been idle for 10 minutes and is not finished: no pull request.")`. `inbox.blocked()` holds exactly one row for it, with the five keys above. After `events.close_wait(card, "prompt")` the row is gone.
     - `test_a_blocked_card_on_the_board_is_no_row`: a blocked card on the board whose id is in no record (make it as the file's helper `card(key, status)` does) gives no row.
     - `test_a_wait_of_a_run_that_is_gone_is_no_row`: the run of the first test stored `gone` (`stored.put(card, "gone")`) with its wait still open gives no row.
     - `test_a_wait_of_a_run_with_no_record_is_no_row`: `decisions.create(decisions.WAIT, "t_none", opened="asked", detail="x", key="k", title="", ask=None, card=None, run={})` gives no row.
   - `tests/test_status.py`: `muster status --json` with a wait open lists it under `blocked` and not under `requests` (add the assert to the test that checks the keys of the output, about line 372, or write `test_a_wait_is_under_blocked_not_under_requests` beside it with the file's own world). The contract fixture `engine/tests/contract/status/files.json` has no wait and does not change: if `tests/test_contract.py` fails, a test world changed that should not.

5. `rg -n -F 'wait_card' engine/muster/inbox.py engine/muster/status.py`: nothing is left.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_inbox.py tests/test_status.py tests/test_contract.py tests/test_activation.py tests/test_carry_cards.py tests/test_runs.py tests/test_fail_forever_walk.py -q && (cd engine && uv run ruff check muster tests)`

## Task 5
**The marker file goes, and a run that waits at the change is carried over once**

**Exists because:** Tasks 2 to 4 moved every reader, so the marker file is written for nobody. A run whose wait was opened by the old code has only the marker and its card: without a carry it would stop waiting at the upgrade.

**Model:** sonnet

**Files:** `muster/events.py`, `muster/runs.py`, `tests/stored.py`, `tests/test_no_card_read.py`, `tests/test_events.py`, and each test that reads the marker or calls `runs.wait_card` (find them with `rg -n 'wait_card|WAIT_KIND|muster-wait' engine/tests`).

**Interfaces:**
- **Takes** from Task 1: `decisions.wait(run_card)`, `decisions.WAIT`, `decisions.create`; from Task 3: `adhoc.wait_copy(card)` (the id of the wait card of the run's open wait, or None).
- **Gives:** `events.carry_wait(card)`. `runs.wait_card` is deleted. `core.WAIT_KIND` stays, for the carry only.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`; its id is called its card in the code (`run["card"]`). `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None`. A *request* is a file under `decisions/` (`muster/decisions.py`). A *wait* is the request of kind `"wait"` that `events.open_wait` makes and `events.close_wait` ends. The *wait card* is a card on the board that `events.copy_wait` posts for a wait. The *marker* is the file `runs/<id>/muster-wait` (`core.WAIT_KIND`), which held the id of the wait card.
- The aim of this plan: no code reads the wait card or the marker to decide something. `decisions.wait(card)` is the only way to ask whether a run waits, and the wait's field `opened` is the only way to ask what opened it.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `complete`, `archive`, `notify-subscribe`; `core.subscribe`). A read that only serves the card write itself stays: the `status(card)` and `expect(card, ...)` calls inside `events.copy_wait` and `events.close_wait`, and the `notify-list` read in `adhoc.deliver`.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. An assert on the status of a wait card (`board["cards"]["t_wait1"] == "archived"`) stays: the card is still written. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`, and from Task 1 `wait(card, opened, detail, copy, key)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task changes its guard test first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Steps:**

1. Guard test first. In `engine/tests/test_no_card_read.py`, add these lines at the end of `test_a_wait_is_a_request`, run the file, and see it fail:

   ```python
       assert has("runs", "wait_card") == [] and has("events", "carry_wait") == ["carry_wait"]
       assert "WAIT_KIND" not in source("runs") and "WAIT_KIND" not in source("inbox")
       assert "WAIT_KIND" not in source("events").replace(source("events", "carry_wait"), "")  # only the carry names the file
       assert "events.carry_wait(card)" in source("runs", "flush")
       assert "WAIT_KIND" not in (ROOT / "tests" / "stored.py").read_text()
   ```

2. `muster/events.py`:
   - `copy_wait`: delete the line that writes the marker (`(runs.run_dir(run_card) / core.WAIT_KIND).write_text(card)`, with the comment "the marker: its readers move to the request, then this line goes").
   - `close_wait`: delete the line that removes the marker (the same comment), and the import of `runs` in the function when nothing else uses it.
   - Add below `close_wait`:

   ```python
   def carry_wait(card):
       """Once for a run that waited when muster stopped reading the marker file runs/<card>/muster-wait (it held the id of
       the run's wait card): the file becomes the run's wait, and goes. What opened the wait is read from the text of the
       card, this once: nothing else says it. A card that the board cannot show is carried as "asked", with the usual
       text: the run waits all the same. A run that is gone and an empty file (a claim that nobody finished) get no wait:
       the file only goes. The flush calls this for a Sandboxed run with a stored state; the file of another run stays
       and nothing reads it. A prompt between the upgrade and the first flush finds no wait and is not queued: the first
       tool call after the flush closes the carried wait."""
       from . import adhoc, conflicts, runs  # lazy: they import this module

       path = runs.run_dir(card) / core.WAIT_KIND
       if not path.is_file():
           return
       copy = path.read_text().strip()
       if copy and states.standing(card) not in (None, "gone") and decisions.wait(card) is None:
           run = runs.load(card)
           try:
               said = [c["body"] for c in json.loads(core.kanban("show", copy, "--json"))["comments"]]
           except (core.CommandError, ValueError, KeyError, TypeError):  # the board lost the card, or cannot be read
               said = []
           text = "\n".join(said)
           opened = ("stalled" if adhoc.STALLED in text else "conflicts" if conflicts.CANNOT in text
                     else "note" if run.get("role") and adhoc.note_text(run["role"]) in text else "asked")
           name, _ = where(adhoc.as_link(run))
           decisions.create(decisions.WAIT, card, opened=opened, detail=said[-1] if said else "The agent is waiting for you.",
                            key="", title=run.get("title") or f"{name} waiting for you", ask=None, card=copy,
                            run={"repo": run.get("repo"), "pane": run.get("pane"), "kind": "adhoc", "branch": run.get("branch")},
                            created_at=path.stat().st_mtime)
       path.unlink()
   ```

   The three texts are the ones `adhoc.wait_says` matched before Task 2. A wait of a pipeline's step or of an idle agent is carried as `"asked"`: no code asks for those words.

3. `muster/runs.py`:
   - delete the function `wait_card`;
   - in `flush`, right after the `try`/`except` block that calls `states.carry(card)`, add these four lines at the indentation of that block (the plan shows them inside a list, so count from the block, not from here):

   ```python
                   try:  # once: a run that waited at the change takes its marker file as its wait
                       events.carry_wait(card)
                   except Exception as error:  # noqa: BLE001 - the carry never stops a flush
                       log(f"{card} carry of the wait: {error}")
   ```

   - the module docstring (about line 6) lists "the wait marker (core.WAIT_KIND)" among the files of a run: delete those words.

4. `tests/stored.py`, `wait`: delete the two lines that write the marker (`if copy:` and the `write_text`), and `core` from the import line when nothing else uses it.

5. Tests of the carry, in `tests/test_events.py` (its fixture `board`; the run `t_abc123` is stored `working` and has the role `coder`). The fake board answers `show` with the comments in `board["comments"][<card id>]`. The fake `block` does not save its reason as a comment, so each test puts the comments there itself. Each test writes the marker as the old code left it: `(runs.run_dir("t_abc123") / "muster-wait").write_text("t_wait9")`, with `board["cards"]["t_wait9"] = "blocked"`.
   - `test_a_marker_file_becomes_the_runs_wait_once`: with `board["comments"]["t_wait9"] = ["Which base branch?"]`, `events.carry_wait("t_abc123")` gives one open wait with `opened == "asked"`, `card == "t_wait9"`, `detail == "Which base branch?"`, and `created_at` equal to the file's time before the call (set it with `os.utime` to a time in the past); the file is gone. A second call changes nothing.
   - `test_the_carry_reads_what_opened_the_wait_from_the_cards_text`: three cases, with the comment `adhoc.STALLED + "no result."`, `conflicts.CANNOT + "PR #1 at abc. Fix the cause"` and `adhoc.note_text("coder") + "no network."`: `opened` is `"stalled"`, `"conflicts"` and `"note"`.
   - `test_an_empty_marker_and_a_run_that_is_gone_get_no_wait`: an empty file, and a file of a run stored `gone` (`stored.put("t_abc123", "gone")`): no wait, the file is gone, and the board got no `show` call.
   - `test_a_card_that_the_board_cannot_show_is_carried_as_asked`: `monkeypatch.setattr(core, "kanban", ...)` with a function that raises `core.CommandError("no such card")`: one open wait with `opened == "asked"`, `detail == "The agent is waiting for you."` and `card == "t_wait9"`; the file is gone.
   - `test_a_run_that_waits_already_only_loses_the_file`: `stored.wait("t_abc123")` first: still one wait, and the file is gone.
   - `test_the_flush_carries_a_marker`: write the marker, run `runs.flush()` as the nearest test of a flush in that file or in `tests/test_runs.py` does, and `decisions.wait(<the run>)["card"] == "t_wait9"`. If the file has no fixture that can run a flush, put this test in `tests/test_runs.py` with that file's fixture.

6. The other tests. Run `rg -n 'wait_card|WAIT_KIND|muster-wait' engine/tests`. Outside the carry tests of step 5 and the test `test_a_marker_file_alone_is_no_wait` (Task 3), change each hit by this table. `<run>` is the id of the test's run (the folder's name: `runs.run_dir(<run>)`).

   | Today | Becomes |
   |---|---|
   | `runs.wait_card(<folder>)` in an `assert` that it is set, or `.exists()` of the marker | `decisions.wait(<run>)` |
   | `runs.wait_card(<folder>) is None`, or `not <marker>.exists()` | `decisions.wait(<run>) is None` |
   | `wait = runs.wait_card(<folder>)` where `wait` is then used as a card id (`board["cards"][wait]`) | `wait = adhoc.wait_copy(<run>)`. Read it before the step that closes the wait: afterwards it is None. |
   | `<marker>.read_text() == "t_wait1"` | `decisions.wait(<run>)["card"] == "t_wait1"` |
   | the helper `wait_cards(board)` of `tests/test_blocked_request.py` and asserts on `board["cards"]` | no change: they read the fake board, and the card is still written |
   | a marker written by hand | `stored.wait(<run>, copy="<the id>")` (Tasks 1 and 3 did most of them) |
   | `tests/test_kanban_contract.py` | no change: it tests the board's own commands |

   A hit that fits no row: stop and report it with the test's name.

7. `rg -n 'wait_card\(|WAIT_KIND|muster-wait' engine/muster`: what is left is the constant in `muster/core.py` and `events.carry_wait`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_read.py tests/test_events.py tests/test_runs.py tests/test_blocked_request.py tests/test_revision_retry.py tests/test_state_walk.py tests/test_blocked_revision.py tests/test_role_waits.py tests/test_review_end.py tests/test_conflicts.py tests/test_crash_walk.py tests/test_github_walk.py tests/test_moves_hooks.py tests/test_pipeline_loop.py tests/test_orchestrator_build.py -q && (cd engine && uv run ruff check muster tests)`

## Task 6
**The manual, the coordinator's skill, the glossary and the design say where a wait lives**

**Exists because:** the manual and the skill still say that the engine reads a wait card. A coordinator that follows them looks at the board for a fact that is now a row of `blocked`.

**Model:** sonnet

**Files:** `docs/muster/reference.md`, `docs/muster/architecture.md`, `engine/skills/coordinate/SKILL.md`, `skills/coordinate/SKILL.md` (a copy), `GLOSSARY.md`, `docs/decisions/2026-12-12-one-run-record-no-cards.md`.

**Interfaces:** takes the facts of Tasks 1 to 5, restated here. A wait is a request file `decisions/<id>.json` of kind `wait`, open while the agent of a Sandboxed run waits for a person. It holds `opened` (what opened it: `asked`, `pane`, `stalled`, `note`, `idle`, `step`, `build` or `conflicts`) and `detail` (the text). `muster status --json` and `muster decisions list --json` list it as a row of `blocked`: `card` is the wait's id, `run_card` is the run's id, `block_kind` is `needs_input`, `reason` is the detail. No list of `requests` shows it, and `muster decisions answer <its id>` refuses: the person answers in the run's pane, or ends the run with `muster archive <run>`. `muster decisions show <its id>` prints it. The wait card is still posted, as a copy that nothing reads.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- Words. A *Sandboxed run* has `runs/<id>/run.json` with a `role` or a `pipeline`; its id is called its card in the code (`run["card"]`). `states.standing(card)` says how it stands: `"active"`, `"blocked"`, `"ended"`, `"gone"`, or `None`. A *request* is a file under `decisions/` (`muster/decisions.py`). A *wait* is the request of kind `"wait"` that `events.open_wait` makes and `events.close_wait` ends. The *wait card* is a card on the board that `events.copy_wait` posts for a wait. The *marker* is the file `runs/<id>/muster-wait` (`core.WAIT_KIND`), which held the id of the wait card.
- The aim of this plan: no code reads the wait card or the marker to decide something. `decisions.wait(card)` is the only way to ask whether a run waits, and the wait's field `opened` is the only way to ask what opened it.
- Cards are still written, so that this pull request can be backed out. Do not delete a write to a card (`core.kanban` with `create`, `comment`, `block`, `complete`, `archive`, `notify-subscribe`; `core.subscribe`). A read that only serves the card write itself stays: the `status(card)` and `expect(card, ...)` calls inside `events.copy_wait` and `events.close_wait`, and the `notify-list` read in `adhoc.deliver`.
- `muster/gateway.py` and `muster/channels/` are Hermes code that pull request 3 deletes: change them only where a function they call changes its parameters.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. If a step seems to need that, stop and report.
- After you change or delete a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. Do not delete more to make it fit.
- Tests. Never weaken an assert on behaviour that stays. An assert on the status of a wait card (`board["cards"]["t_wait1"] == "archived"`) stays: the card is still written. A test that fakes a run writes its record with `engine/tests/stored.py` (`put(card, name)`, `make(card, record, name="finished")`, `block(card, kind, text)`, and from Task 1 `wait(card, opened, detail, copy, key)`). Engine tests run from the worktree root with `bash scripts/test-engine.sh tests/<file>.py -q` (never `pytest` from the repository root, and the script takes no `-n`). Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- The guard file is `engine/tests/test_no_card_read.py`. It has the helpers `has(module, *names)` (the names the module still has) and `source(module, name=None)` (the source text of a module or of one function). Each task changes its guard test first and sees it fail.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`.

**Steps:**

1. `docs/muster/reference.md`:
   - The sentence (about line 394) "The engine reads none of these cards any more except a wait card: read the lists of `muster status --json` and `muster decisions list --json`." becomes "The engine reads none of these cards any more: read the lists of `muster status --json` and `muster decisions list --json`."
   - The list item (about line 398) "**Wait card:** opened each time the agent waits for you, archived once you answer." gets one more sentence: "It is a copy: the wait itself is a request of kind `wait`, listed as a row of `blocked` whose `card` is the wait's id and whose `run_card` is the run's id."
   - Add a new paragraph right after the list that holds the **Wait card** item: "A run whose agent waits for you has a row too: `card` is the id of the wait, `run_card` is the run, and `reason` is what the agent waits for. `muster decisions show <card>` prints the wait, with `opened`: what opened it (`asked`, `pane`, `stalled`, `note`, `idle`, `step`, `build` or `conflicts`). A wait has no answer to send: type in the run's pane, or end the run with `muster archive <run>`."
   - Change no other sentence that names a wait card (about lines 103, 267, 276, 314, 316 and 328): the card is still posted, and those sentences are true.

2. `docs/muster/architecture.md`, the table row of `events` (about line 72, "The hooks, wait cards, and `drain` for outbox entries"): it becomes "The hooks, a run's wait (a request of kind `wait`) with its card, and `drain` for outbox entries".

3. `engine/skills/coordinate/SKILL.md`:
   - The sentence (about line 219) "The engine reads none of these cards any more except a wait card: read the lists of `muster status --json` and `muster decisions list --json` instead." becomes "The engine reads none of these cards any more: read the lists of `muster status --json` and `muster decisions list --json` instead. A run whose agent waits for the human is a `blocked` row whose `card` is the id of the wait and whose `run_card` is the run; `muster decisions show <card>` says what opened it."
   - Change nothing else there. The lines that name a wait card (about lines 144, 203, 234 and 310) stay: the card is still posted, and they are true. Then copy the file: `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md` (`bash hooks/standards.test.sh` fails until the copy is made).

4. `GLOSSARY.md`, the entry **Wait card** (about line 112, "The sign that an agent in a run waits for a person."): it becomes "The card on the board that copies a wait." Add an entry above it, in the form of its neighbours:

   ```markdown
   **Wait**:
   The request that says an agent in a run waits for a person, and what opened it.
   ```

5. `docs/decisions/2026-12-12-one-run-record-no-cards.md`, point 9: add these sentences at the end of the paragraph (after the sentence that ends "no text of today offers \"Retire the run\"."):

   "In part 3 a wait is a request of kind `wait`, one for a run at most, with `opened` (what opened it) and the text for the person. A wait has no answer to tap, so no list of requests shows it: it is a row of `blocked`, as its card was, with the id of the wait as `card`. A question that a tap can answer keeps its own request beside the wait, as it had its own request beside the wait card. The marker file of a run that waits at the change becomes its wait once; after that nothing reads the file."

6. Run the Verify command.

**Verify:** `grep -q 'request of kind .wait.' docs/muster/reference.md && ! grep -q 'except a wait card' docs/muster/reference.md engine/skills/coordinate/SKILL.md && grep -q '^\*\*Wait\*\*:' GLOSSARY.md && grep -q 'In part 3 a wait is a request' docs/decisions/2026-12-12-one-run-record-no-cards.md && bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_prompts.py -q`

## Not in this plan

- **One record for a question and its wait.** A pipeline's question, a Blocked question and a permission keep their own request, and the run's wait stands beside it, as the wait card did. So a watcher still gets two items for such a stop: the request and the `blocked` row. Making them one changes when a wait ends (a prompt in the pane ends the question before the wait), and needs its own design.
- **An answer to a wait from Home.** A wait has no button and no text field. Home shows the run as waiting, as today, and drops the `blocked` row of a wait because its `card` is no run (as it dropped the row of a wait card). No file under `herdr/mods/forge/` or `home/` changes, and the contract fixture `engine/tests/contract/status/files.json` does not change.
- **The card writes, the Full access card, `muster card show`, Hermes mode.** Pull request 3. Until then `events.copy_wait` posts the wait card, and in Hermes mode its subscription pings as before. Issue #550 (Hermes chat and a cleanup request) closes with pull request 3.
- **`core.WAIT_KIND` and `events.carry_wait`.** They stay for the carry. Pull request 3 may delete both once the human's machine has run one flush with this change.
- **The pin file of `bridge.py`** (`write_pin`, the field `proposal` of a question's request). Dead since the design flow went; not a read of a card.
- **A marker file written as a copy.** If this pull request is backed out while a run waits, the old code finds no marker and opens a second wait card for the next question. The wait card of the first one stays on the board until a person archives it.
- **A move that was cut off at the upgrade.** A saved move of the old code has no `opened` in its args, so the effect reads `"step"`. A stalled revision's wait that is made that way is closed by the next prompt, not by the review. The case needs a crash in the minute of the upgrade.
- **A run folder that a person deleted.** Its open wait stays in `decisions/` and shows in no list. Nothing ends it.
- **Rows of `states.STATES` or `states.MOVES`.** None changes.
- **A learnings entry.** `docs/learnings.md` gets one from the branch review, if the review finds a rule.
