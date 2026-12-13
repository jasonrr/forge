# Plan: the engine makes the run id and the board is deleted (pull request 3 of 3, part 3)

**Goal:** After this plan the engine makes every run id itself (`runs.new_id()`: `t_` and 8 hex characters), and no code creates, shows or archives a card. A Sandboxed launch finds an earlier run of the same repository and branch only by reading the run records under `runs/launch.lock`; a Full access run is found again by its worktree's nonce and ends with run.json `"retired"` alone; an approved issue keeps one id for one label event by reading its own intake records. `core.kanban`, `muster/files_backend.py`, `muster/cards.py` and the setting `board` are deleted. What an older muster left in `<data dir>/cards/` is read once by `muster/carries.py` and by nothing else, and a guard test holds that. `muster card archive <id>` stays as another name of `muster archive <id>`. The glossary retires `card`, `run card`, `review card`, `wait card`, `notice card`, `board` and `backend`.

**Design:** `docs/decisions/2026-12-12-one-run-record-no-cards.md`

The design's points 1, 2, 5 (the Full access row), 7, 8, 9 ("(3) Nothing writes a card") and 10. Pull request 3 ships in three parts; this is part 3: "the engine makes the run id and the board is deleted".

**Branch:** `feat/one-run-record-no-cards-7`

**Pull request title:** The engine makes the run id and the board is deleted (pull request 3 of 3, part 3)

**Verify the whole feature:** `bash scripts/test-engine.sh -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/*.test.js home/*.test.js && node --test show/*.test.mjs && bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/session-start.test.sh && bash hooks/track.test.sh && bash scripts/test-engine.test.sh && bash scripts/publish.test.sh`

**A difference from the design, named here so that Task 6's deviation line can cite it.** The design's deviation line of pull request 2's T6 refused a removed setting (`workflow_prompt_file`) as unknown. The setting `board` is not refused: every installed `config.toml` sets it (on this machine `~/.muster/config.toml` and `~/.muster-omp-live/config.toml`), and a refusal would stop every `muster` command, the hooks, the tick and Home's status the moment the checkout is pulled, for no gain. `config.load_file` drops the key before its check of unknown settings (Task 6). Nobody has to edit a `config.toml` for this plan.

**Where this stands.** Pull requests 1 and 2 and parts 1 and 2 of pull request 3 are built (#541, #547, #549, #551, #553, #564). No card tells or asks a person. A card is only the thing a run id comes from: the engine still creates three (a Sandboxed run's, with the key `run:{repo}:{branch}` in `adhoc.launch_run`; a Full access run's, with the key `track:{repo}:{branch}:{nonce}` in `track.make`; an approved issue's, with the key `{repo}#{number}@{event id}` through `intake.card_argv`), and archives them (`effects.set_card` with status `archived`, `track.end`, `intake.archive`, `inbox.archive`). It reads a card's status in `adhoc.launch_run`, `adhoc.branch_holder`, `track.end`, `track.sweep`, `intake.issue_card`, `status.snapshot` and `inbox.list_`, and an old card's text in the three one-time carries (`states.carry`, `cards.carry`, `events.carry_wait`). This plan replaces each of them.

**Followed:** the plan of part 2 (its form, its rules and its Verify lines); `docs/learnings.md` from "one-run-record-no-cards (PR #541)" to the end, most of all: "list each function that only tests still call" after a delete (#553), "a plan that deletes a card command says which fakes raise on it" (#564), "a new record file beside an existing one ... every function that looks for the first ... must look for the second" (#541: `intake.event_record` reads all six intake records), "only 'no such task' is a lost card, any other error keeps the source for the next flush" (#551: `carries.left` raises on a card file that exists and cannot be read), and "list the verbs of a deleted message beside its nouns" (#564, for Task 7); `docs/decisions/2026-12-10-one-stored-run-state.md` (an effect keeps its name while a saved move can name it: the alias of Task 4).

**What the old records do after the change.** Runs are live when this merges.
- A run.json whose `"card"` an old card gave: read as before; the id has the shape `runs.new_id` draws.
- `<data dir>/cards/<folder>/<id>.json`: `carries.carry` reads them once for the marker `cards-carried` (a file it cannot read or parse is skipped, as the board skipped it); `states.carry` reads a Sandboxed run's own file once (run.json `"carried"`); `events.carry_wait` reads the file a `muster-wait` marker names once; `track.carry` reads the own file of each run that is not Sandboxed once (run.json `"carried"`). Any folder under `cards/` is read (the setting that named it is gone). The files stay on disk; nothing writes them. A file that exists and cannot be read stops the one-time read of that run until the next flush.
- A run.json that is not Sandboxed (a Full access run, or a record of the old builder: no role, no pipeline, not Full access) with no `"carried"`: the next flush (`runs.flush`, Task 2) reads its old card once. Archived by hand and no `"retired"` `"archived"` yet: a Full access run ends as `muster archive` ends it now (`track.end`: `"retired"` with the reason "archived by hand" and `"archived": true`); a record of the old builder gets the same `"retired"` through `cleanup.mark_retired`. Any other status, or no file: only `"carried": true` is written. Until that flush, such a run whose card was archived by hand still shows in `muster status --json`, and a Full access one still holds its branch. The live data dir has 8 records of the old builder, all archived by hand: the first flush hides them for good.
- A Full access run whose link file (`<git dir>/muster-card.json`) is torn or gone: `track.make` finds it again by the nonce of its git dir (`<git dir>/muster-card.nonce`), never through another run of the branch.
- A saved move whose journal names `set_card`: `effects.EFFECTS["set_card"]` is `set_blocked` (Task 4).
- An intake record (`needed.json`, `start-needed.json`, `start-failed.json`, `started.json`, old `launch.json` and `held.json`) whose folder is an old card id: `intake.event_record` finds it by its `repo`, `issue` and `event`, so the same label event keeps that id. `muster archive <id>` of such an id unlinks its `start-failed.json`, `needed.json` and `start-needed.json`.
- A `config.toml` with `board`: the line is read past.

**The surfaces do not change.** `muster status --json` keeps `"api": 3` and every key, also `"backend": "files"`, `card`, `run_card` and `pane`. `engine/tests/contract/` and `herdr/mods/forge/contract.test.js` do not change. Both Homes send `muster archive <id>` from Task 3, and the engine keeps `muster card archive <id>` for an installed Home.

**Order.** Tasks 1 to 3 replace the three creates, one kind of run each, with the reads of a card status that belong to that kind; Task 4 renames the effect; Task 5 gathers the carries; Task 6 deletes the board; Task 7 retires the words. The suite passes after each task.

## Task 1
**The engine makes a Sandboxed run's id**

**Exists because:** `adhoc.launch_run` takes a Sandboxed run's id from a card that it creates with the key `run:{repo}:{branch}`, and `effects.set_card` archives that card at the move to `gone` only to free the key for the next launch. The design (point 2) gives the id to the engine and finds an earlier run of the same repository and branch in the run records under `runs/launch.lock`; `adhoc.branch_holder` already does that read.

**Model:** opus

**Files:** `muster/runs.py` (new `new_id`), `muster/adhoc.py` (`launch_run`), `muster/effects.py` (`set_card`), `tests/test_runs.py` (the fixture `board` and the tests named below), `tests/test_crash_walk.py` (one probe), `tests/test_state_walk.py` (`launch_plan` and two asserts), `tests/test_moves_pipeline.py`, `tests/test_pipeline_runs.py`, `tests/test_conflicts.py`, `tests/test_blocked_request.py`, `tests/test_cleanup.py`, `tests/test_archive.py`, `tests/test_no_card_write.py` (`CREATES`). `tests/test_pipeline_bug.py` does not change in this task (Task 3 changes it, with the read of `intake.issue_card`), and its Verify runs it.

**Interfaces:** `runs.new_id() -> str` (new): the caller holds `runs/launch.lock` (here `adhoc.launch_run`; `track.make` in Task 2) or the tick lock (`intake.intake` in Task 3). `adhoc.launch_run` keeps its signature. Its `card` argument (an intake record's id, from `intake.issue_card` or a caller) is refused only when `runs/<card>/run.json` exists. `effects.set_card(card, args, n)` keeps its name and args and writes only run.json `"blocked"`. `launcher.card_status`, `cards.status` and `events.status` stay: `adhoc.branch_holder`, `track.end`, `track.sweep` (Task 2), `intake.issue_card` and `intake.archive` (Task 3) still read them. The fixture `board` of `tests/test_runs.py` gets the key `"made"` (the ids its `runs.new_id` gave, in order); Tasks 2, 3, 5 and 6 use it.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. In `tests/test_runs.py` add `import fcntl` to the imports where it is missing, and after `test_a_second_launch_on_the_same_branch_is_refused`:

```python
def test_a_new_id_is_drawn_again_while_a_run_or_an_intake_record_has_it(monkeypatch):
    drawn = iter(["0000aaaa", "0000bbbb", "0000cccc"])
    monkeypatch.setattr(runs.secrets, "token_hex", lambda n: next(drawn))
    runs.run_dir("t_0000aaaa").mkdir(parents=True)
    (core.intake_dir() / "t_0000bbbb").mkdir(parents=True)
    assert runs.new_id() == "t_0000cccc"


def test_a_launch_makes_no_card(board, clone, srt):
    run = launch(clone)
    assert run["card"] == "t_wait1" and board["made"] == ["t_wait1"]
    assert [c for c in board["calls"] if c[:2] == ["hermes", "kanban"]] == []


def test_the_branch_and_the_id_are_read_under_the_launch_lock(board, clone, srt, monkeypatch):
    """Two launches on one branch at once: only runs/launch.lock, held from the read of the run records to
    runs.create, keeps the second from taking the branch. A second open of the file cannot take it meanwhile."""
    seen = []

    def held():
        with open(runs.runs_dir() / "launch.lock", "w") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(other, fcntl.LOCK_UN)
            return False
    real_holder, real_new = adhoc.branch_holder, runs.new_id
    monkeypatch.setattr(adhoc, "branch_holder", lambda *a: seen.append(("branch_holder", held())) or real_holder(*a))
    monkeypatch.setattr(runs, "new_id", lambda: seen.append(("new_id", held())) or real_new())
    launch(clone)
    assert seen == [("branch_holder", True), ("new_id", True)]
```

   The second and third fail before step 4 (the fake has no `"made"` yet, and `runs.new_id` does not exist), the first before step 2. `runs`, `core`, `adhoc`, `launch` and `clone` are already imported or defined in the file; the first test does not use the fixture `board` (whose `runs.new_id` is a fake). `real_new` is the fake of `board` (it is patched before the test body runs).

2. `muster/runs.py`: add `import secrets` to the imports, and after `run_dir`:

```python
def new_id():
    """A new run id: "t_" and 8 hex characters, the shape of every id a card gave before the engine made them. Drawn
    again while a run folder or an intake record has it. The caller holds runs/launch.lock (adhoc.launch_run,
    track.make) or the tick lock (intake.intake), so no other launch draws at the same time."""
    while True:
        card = "t_" + secrets.token_hex(4)
        if not run_dir(card).exists() and not (core.intake_dir() / card).exists():
            return card
```

3. `muster/adhoc.py`, `launch_run` (the block that starts `with contextlib.ExitStack() as held_lock:`, near line 937). Replace everything from that line down to and including `held_lock.enter_context(launcher.launch_lock(directory))` with:

```python
    with contextlib.ExitStack() as held_lock:  # the run's launch lock, from its first write to its launch
        with open(runs.runs_dir() / "launch.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # one launch at a time reads the run records and draws an id
            card = card or (intake.issue_card(repo, issue) if issue is not None else None)
            if card and (runs.run_dir(card) / "run.json").exists():
                raise core.LaunchError(f"{repo}#{issue} already has run {card}")
            held = branch_holder(repo, branch)
            while held and track.is_ours(run := runs.load(held)) and track.worktree_gone(run):  # two live Full access runs on one branch are normal (an old and a re-added worktree)
                track.end(held, "a Sandboxed run took the branch")
                held = branch_holder(repo, branch)
            if held:
                raise core.LaunchError(f"{repo} {branch} already has run {held} "
                                       f"({'Full access' if track.is_ours(runs.load(held)) else states.standing(held) or 'no stored state'}); "
                                       f"use a new branch, or `muster recover {held}`")
            # ponytail: a launch killed between here and runs.create leaves runs/<card>/ holding only its launch.lock.
            # Nothing reads a run folder with no run.json (runs.flush, states.sweep, status, cleanup), and the retry
            # draws a new id. Remove such a folder by hand if one ever matters.
            card = card or runs.new_id()
            directory = runs.run_dir(card)
            held_lock.enter_context(launcher.launch_lock(directory))  # it makes the folder
```

   (The f-string keeps its backticks around `muster recover {held}` as today.) The lines after it (`rec.update(owner=card, ...)` to `(directory / "caller-brief.md").write_text(text)`) stay. In the docstring of `launch_run`: "Register the run (card, run.json)" becomes "Register the run (its id, run.json)", and the line of `card:` becomes "card: the id of an intake record that this run takes ("design needed", "start needed", or a labelled bug's); refused when a run has it already (default: the issue's open record, intake.issue_card)." The comment "Every input is checked before the card" (near line 930) says "before the run's id", and `read_design`'s docstring "checked before any card" says "checked before the run's id".

4. `muster/effects.py`, `set_card`: it no longer archives a card (no launch makes one, and the key it freed is gone):

```python
@effect("checked")
def set_card(card, args, n):
    """Keep run.json "blocked" for a run with a stored state: set from args "kind" (default needs_input) and "text" when
    args["status"] is "blocked" and the run is active, cleared by every other status. It writes nothing else. The name
    stays: a move cut off before this change names it in its journal."""
    from . import states  # lazy: see the module docstring

    if states.name_of(card) is None:
        return
    if args["status"] != "blocked":
        states.block(card, None)
    elif states.standing(card) == "active":
        states.block(card, {"kind": args.get("kind") or "needs_input", "text": args["text"]})
```

   `events.status` and `cards.status` keep one caller (`intake.archive`) until Task 3.

5. The fixture `board` of `tests/test_runs.py` (near line 43). Add `"made": []` to `state`, and before `def fake_run`:

```python
    def new_id():  # runs.new_id: t_wait<N>, one counter with the fake create below
        card = f"t_wait{len(state['keys']) + len(state['made']) + 1}"
        state["made"].append(card)
        return card
    monkeypatch.setattr(runs, "new_id", new_id)
```

   In the fake `create` branch, the id becomes `f"t_wait{len(state['keys']) + len(state['made']) + 1}"` (a Full access or issue card made in the same test must not take an id a launch took). The docstring of the fixture says "hermes, git, gh and herdr as the run sees them; the run ids come from its runs.new_id (made)".

6. The tests that read the card of a Sandboxed run. Each line below is today's; change it as written, and run the files of the Verify line. A hit of `rg -n -F '["cards"]' engine/tests` that is not named here and fails: apply the rule "A test", and name it in the deviation line.
   - An id read from the fake board reads `board["made"]`: `tests/test_moves_pipeline.py` line 60 `[card] = board["cards"]` becomes `[card] = board["made"]`; `tests/test_pipeline_runs.py` lines 101, 155, 172, 226 and 286 `[card] = [c for c in board["cards"]]` become `[card] = board["made"]`; `tests/test_state_walk.py` `launch_plan` (line 175) `p["card"] = next(iter(board["cards"]))` becomes `p["card"] = board["made"][0]`.
   - `tests/test_state_walk.py` line 765: `ship["board"]["cards"][card] == "archived"` becomes `states.standing(card) == "gone"` (the rest of the line stays); line 1366: `assert br["board"]["cards"][br["card"]] == "archived"` becomes `assert states.standing(br["card"]) == "gone"`.
   - `tests/test_blocked_request.py` line 82: delete `and board["cards"][CARD] == "archived"` (the line asserts the stored state already); line 129: delete `and board["cards"][CARD] != "archived"`; line 337: `board["cards"][CARD] == "archived"` becomes `states.standing(CARD) == "gone"`.
   - `tests/test_conflicts.py`: in lines 192, 221, 236, 247 and 504, `w["board"]["cards"][run["card"]] == "archived"` becomes `states.standing(run["card"]) == "gone"`; in lines 239 and 536, `w["board"]["cards"][r["card"]] == "ready"` becomes `states.standing(r["card"]) != "gone"`; in `test_a_copy_that_could_not_be_saved_stays_until_the_next_try` (lines 524 to 537) delete the line `keys["old"] = keys.pop(...)` and `keys` from the line `keys, card = w["board"]["keys"], run["card"]` (`card = run["card"]`): no launch has a key now, so `pop` would find nothing.
   - `tests/test_runs.py`: line 1390 `assert board["cards"]["t_walled"] == "archived"` becomes `assert runs.load("t_walled")["retired"]["archived"] is True`. `test_launch_registers_before_any_herdr_call` becomes:

```python
def test_launch_registers_before_any_herdr_call(board, clone, srt, monkeypatch):
    made_at, real = [], runs.create

    def create(card, rec):
        made_at.append(len(board["calls"]))
        return real(card, rec)
    monkeypatch.setattr(runs, "create", create)
    run = launch(clone)
    card = run["card"]
    verbs = [" ".join(c[:3]) for c in board["calls"]]
    first_herdr = next(i for i, v in enumerate(verbs) if v.startswith("herdr"))
    assert made_at == [made_at[0]] and made_at[0] <= first_herdr  # run.json is written before any herdr call
```

     followed by the test's lines from `saved = json.loads(...)` to its end, unchanged (its asserts on the create argv, the key and `core.PROVENANCE` go). `test_a_second_launch_on_the_same_branch_is_refused` loses `board["created_at"]["t_wait1"] = 0` (the refusal comes from `branch_holder`). `test_a_second_launch_in_the_same_second_is_refused` is deleted: the test of the launch lock in step 1 proves what it held.
   - `tests/test_archive.py` line 62: `assert status(run) == "archived" and stored.waits(run) == ["done"]` becomes `assert stored.waits(run) == ["done"]`; line 88: delete `and status(run) == "archived"` (the line asserts the stored state). The helper `status` keeps its other callers until Task 6.
   - `tests/test_cleanup.py`: `cleanup.retired` archives no card now, so `world.cards[...]` stays `"done"`. Line 1680: delete `world.cards[run_card]["status"] == "archived" and ` (line 1682 asserts the retirement); line 1949: `world.cards["t_1"]["status"] == "archived"` becomes `states.standing("t_1") == "gone"`; line 2423: `world.cards[run_card]["status"] == "archived"` becomes `runs.load(run_card)["retired"]["archived"] is True`; line 2431: `world.cards[run_card]["status"] == "archived"` becomes `states.standing(run_card) == "gone"` (import `states` from `muster` where the file does not). Line 1784 (`!= "archived"`) still holds and stays until Task 6.
   - `tests/test_cleanup.py`, `test_settle_retries_retirement_until_archive_succeeds` and `test_a_failed_archive_of_a_run_with_a_stored_state_is_not_recorded_archived` (near lines 1716 and 1727): the failing archive (`world.fail_on = {("hermes", "kanban", ..., "archive")}`) becomes a failing `close_wait`, the other effect of the same move. Each takes `monkeypatch` and replaces its `world.fail_on = ...` line by:

```python
    from muster import events
    real, tries = events.close_wait, []

    def close_wait(*a):
        tries.append(a)
        if len(tries) == 1:
            raise core.CommandError("the wait is not closed")
        return real(*a)
    monkeypatch.setattr(events, "close_wait", close_wait)
```

     The asserts on `world.cards[run_card]["status"]` go; the first `settle` still returns True with `cleanup.retirement_complete(run_card) is False` (add that assert to the first test), the line `world.fail_on.clear()` goes, and after the second `settle` both assert `cleanup.retirement_complete(run_card) is True and states.standing(run_card) == "gone"`. If the move does not leave its journal for a failing `close_wait` as it did for a failing archive, stop and report it.
   - `tests/test_moves_pipeline.py`, `test_set_card_writes_the_card_for_an_archive_only` becomes:

```python
def test_set_card_writes_no_card(monkeypatch):
    called = []
    monkeypatch.setattr(core, "kanban", lambda *a, **kw: called.append(a))
    for to in ("ready", "done", "blocked", "archived"):
        set_card("t_1", to, text="s")
    assert called == []
```

7. `tests/test_crash_walk.py`: add the probe of the half-made launch, and its row to the table of the module docstring (`| launch_run: the id drawn, then run.json | holds | |`), with one sentence under the table: "The launch probe dies before any record of the run exists: its own checks replace 1 and 2." Add `import muster.adhoc as adhoc` and `import muster.status as status` to the imports (the file imports `cleanup`, `runs` and `states` already), and `launch` to `from tests.test_runs import board, clone` (the fixtures `board`, `clone` and `srt` are imported already).

```python
def test_launch_dies_between_the_id_and_the_run_record(board, clone, srt, monkeypatch):  # noqa: F811
    """A launch killed after it drew its id and before runs.create: runs/<id>/ holds only its launch.lock. Nothing reads
    it, nothing is told, and the next launch on the branch draws a new id and starts."""
    real = runs.create

    def create(card, run):
        raise Died()
    monkeypatch.setattr(runs, "create", create)
    with pytest.raises(Died):
        launch(clone)
    [left] = board["made"]
    assert [p.name for p in runs.run_dir(left).iterdir()] == ["launch.lock"]
    monkeypatch.setattr(runs, "create", real)
    runs.flush()
    states.sweep()
    cleanup.clear_gone()
    snap = status.snapshot()
    assert left not in [r["card"] for r in snap["runs"]] + [p["card"] for p in snap["problems"]]
    assert left not in [b["card"] for b in snap["blocked"]] and adhoc.branch_holder("o/r", "fix/x") is None
    again = launch(clone)
    assert again["card"] != left and states.standing(again["card"]) == "active"
```

   `launch(clone)` launches `o/r` on `fix/x` (see its definition in `tests/test_runs.py`). If `status.snapshot` or `cleanup.clear_gone` needs a fake the fixtures do not give, take it from the walk's other probes; do not change the engine for it.
8. `tests/test_no_card_write.py`: `CREATES` becomes `{("track.py", "make")}` and its comment says that the Full access and issue ids come from a card until Tasks 2 and 3 of this part.
9. `rg -n -F 'kanban' engine/muster/adhoc.py engine/muster/effects.py` shows nothing. `rg -n -F 'PROVENANCE' engine/muster` still shows `track.py` and `intake.py` (Tasks 2 and 3).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_runs.py tests/test_crash_walk.py tests/test_state_walk.py tests/test_moves_pipeline.py tests/test_pipeline_bug.py tests/test_pipeline_runs.py tests/test_conflicts.py tests/test_blocked_request.py tests/test_cleanup.py tests/test_archive.py tests/test_no_card_write.py -q && (cd engine && uv run ruff check muster tests)`

## Task 2
**The engine makes a Full access run's id, finds it again by its nonce, and its end is its run.json alone**

**Exists because:** `track.make` takes a Full access run's id from a card it creates (key `track:{repo}:{branch}:{nonce}`), and that key is also what gave a worktree its run back when the link file was torn; `track.end` archives that card, and `adhoc.branch_holder`, `track.sweep`, `status.snapshot` and `inbox.list_` read the card's status to know whether the run is over. The design's table (point 5) says: "A Full access run's card -> Nothing. Its end is `"retired"` in `run.json`, which `track.end` writes today."

**Model:** opus

**Files:** `muster/carries.py` (new, `left` only), `muster/track.py` (`make`, new `own_run`, `end`, new `carry`, `sweep`), `muster/runs.py` (`flush`), `muster/adhoc.py` (`branch_holder`), `muster/status.py` (new `over`, `run_problems`, `snapshot`, `LASTING`'s comment), `muster/inbox.py` (`list_`, the import of `files_backend`), `tests/stored.py` (new `old_card`), `tests/test_carry_cards.py` (three tests of `left`), `tests/test_track.py`, `tests/test_track_launch.py`, `tests/test_track_sweep.py`, `tests/test_track_walk.py`, `tests/test_track_merge.py` (one patch), `tests/test_runs.py` (one test of the flush), `tests/test_status.py`, `tests/test_no_card_write.py` (`CREATES`).

**Interfaces:** `carries.left(card) -> dict | None` (new): the old card file of this id under any folder of `<data dir>/cards/`, as the board saved it (`id`, `status`, `block_kind`, `comments` and the rest); None when no folder holds a file of that name, when the id is not `t_` and 8 hex characters, or when the file is no JSON object; raises `OSError` when `cards/` itself, a folder under it or the file exists and cannot be read (the carry tries again at the next flush, learning #551). Task 5 adds to this module. `track.make(cwd)` keeps its signature; a new run.json gets `"carried": True`. `track.own_run(repo, branch, nonce) -> str | None` (new): the id of the Full access record of this repository (any letter case), branch and nonce whose `"retired"` `"archived"` is not true. `track.end(card, reason)` keeps its signature and raises `launcher.LaunchFailure` while another step holds the run (Task 3's `muster archive` relies on that). `track.carry(card, run)` (new). `status.over(card, rec) -> bool` (new). `status.run_problems()` loses its parameter `known`. `tests/stored.old_card(...)` (new) writes an old card file; Tasks 3 and 5 use it.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. `tests/stored.py`: add `import json` only if missing, add `config` to `from muster import ...`, and:

```python
def old_card(card, status="ready", key=None, text=None, kind=None, title="", folder="muster", created_at=0):
    """The file of a card as an older muster left it under <data dir>/cards/<folder>/: nothing writes one now. text: its
    last comment."""
    path = config.data_dir() / "cards" / folder / f"{card}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "id": card, "title": title, "body": "", "status": status, "assignee": None, "created_at": created_at,
        "created_by": "muster", "key": key, "block_kind": kind, "kinds_blocked": [kind] if kind else [], "events": 0,
        "comments": [] if text is None else [{"body": text, "created_at": created_at}]}))
    return card
```

   Then the new tests (each fails before the step that it names):
   - `tests/test_carry_cards.py` (step 2; add `import os`, `import pytest` and `from muster import carries` where missing): `test_left_reads_an_old_card_of_any_folder`: `stored.old_card("t_0000aa01", "archived", folder="other")`; `carries.left("t_0000aa01")["status"] == "archived"` and `carries.left("t_0000aa02") is None`. `test_left_reads_only_an_id_of_the_old_shape`: write a file `config.data_dir() / "cards" / "muster" / "t_wait1.json"` (`{}`) and one at `config.data_dir() / "x.json"`; `carries.left("t_wait1") is None` and `carries.left("../x") is None`. `test_left_raises_when_a_card_file_cannot_be_read`: `stored.old_card("t_0000aa03")`, then `os.chmod` the file to `0` (skip the test with `pytest.skip` when `os.access` still reads it, as for root); `pytest.raises(OSError)` around `carries.left("t_0000aa03")`; restore the mode at the end.
   - `tests/test_track.py` (step 3): `test_make_draws_the_id_and_makes_no_card`: `card = track.make(tree["wt"])`; `card == board["made"][-1]`, `runs.load(card)["carried"] is True`, and the fake saw no `["hermes", "kanban", ...]` argv. `test_a_torn_link_finds_its_run_by_its_nonce_among_two_live_runs` (step 3):

```python
def test_a_torn_link_finds_its_run_by_its_nonce_among_two_live_runs(board, tree):
    """Two live Full access runs on one branch (an old worktree's and this one's): a torn link file finds this
    worktree's run by its nonce, never the first run of the branch, and no third record is made."""
    card = track.make(tree["wt"])
    old = "t_0000f001"  # sorts before t_wait1: branch_holder names it first
    core.save_json(runs.run_dir(old) / "run.json", {**runs.load(card), "card": old, "nonce": "0" * 16})
    link = tree["main"] / ".git" / "worktrees" / "wt" / "muster-card.json"
    link.write_text('{"card": "tru')
    assert track.make(tree["wt"]) == card
    assert board["made"] == [card] and sorted(p.parent.name for p in runs.runs_dir().glob("*/run.json")) == [old, card]
```

   - `tests/test_track_sweep.py` (step 5; add `adhoc` and `carries` to `from muster import ...` and `from tests import stored`): `test_an_old_run_whose_card_was_archived_by_hand_ends_once`: `run = make("t_0000fa01", home)`, `stored.old_card("t_0000fa01", "archived")`, `track.carry("t_0000fa01", run)`; then `runs.load("t_0000fa01")["retired"]` has `"reason": "archived by hand"` and `"archived": True`, `["carried"] is True`, `"t_0000fa01" not in [c for c, _ in track.records()]` and `adhoc.branch_holder("o/r", "feat/x") is None`. `test_an_old_run_with_a_live_card_or_none_is_carried_and_stays`: `make("t_0000fa02", home)` with `stored.old_card("t_0000fa02", "ready")`, and `make("t_0000fa03", home, branch="feat/y")` with no file; after `track.carry` of each, both have `"carried": True` and no `"retired"`. `test_an_old_card_that_cannot_be_read_writes_nothing`: `make("t_0000fa04", home)`; `carries.left` patched to raise `OSError("busy")`; `pytest.raises(OSError)` around `track.carry("t_0000fa04", runs.load("t_0000fa04"))`; `"carried" not in runs.load("t_0000fa04")`. These tests take the file's fixture `home` and call no `gh` (`track.carry` reads none).
   - `tests/test_runs.py` (step 5): the flush reaches both kinds that are not Sandboxed (add `import muster.status as status`, `import muster.track as track`, `from muster import carries` and `from tests import stored` where missing):

```python
def test_a_flush_carries_each_record_that_is_not_sandboxed_once(board, monkeypatch):
    monkeypatch.setattr(track, "sweep", lambda now=None: None)  # not the subject: it reads GitHub
    base = {"repo": "o/r", "branch": "feat/old", "launch": {"clone": "/c", "branch": "feat/old", "base": "main", "path": "/w"}}
    core.save_json(runs.run_dir("t_0000b001") / "run.json", {"card": "t_0000b001", **base})  # the old builder's
    for card, branch in (("t_0000fa02", "feat/old"), ("t_0000fa03", "feat/y")):
        core.save_json(runs.run_dir(card) / "run.json",
                       {"card": card, **base, "branch": branch, "kind": track.KIND, "worktree": "/w"})
    stored.old_card("t_0000b001", "archived")
    stored.old_card("t_0000fa02", "archived")
    stored.old_card("t_0000fa03", "ready")
    runs.flush()
    for card in ("t_0000b001", "t_0000fa02"):
        assert runs.load(card)["retired"]["reason"] == "archived by hand" and runs.load(card)["retired"]["archived"]
    assert runs.load("t_0000fa03")["carried"] is True and "retired" not in runs.load("t_0000fa03")
    ids = ("t_0000b001", "t_0000fa02", "t_0000fa03")
    assert [c for c in ids if not status.over(c, runs.load(c))] == ["t_0000fa03"]
    monkeypatch.setattr(carries, "left", lambda card: pytest.fail("an old card was read twice"))
    runs.flush()
```

   - `tests/test_status.py` (step 6): add `import pytest` where missing, and:

```python
@pytest.mark.parametrize("full", [True, False], ids=["full-access", "old-builder"])
def test_a_run_that_is_not_sandboxed_shows_until_its_retirement_is_finished(home, full):
    full_access_run(OLD) if full else adhoc_run(OLD)
    rec = {**runs.load(OLD), "problems": [{"kind": "refused", "text": "r", "at": 1}, {"kind": "failing", "text": "f", "at": 1}]}

    def seen(retired):
        core.save_json(runs.run_dir(OLD) / "run.json", {**rec, **({"retired": retired} if retired else {})})
        snap = status.snapshot()
        return [r["card"] for r in snap["runs"]], sorted(p["kind"] for p in snap["problems"] if p["card"] == OLD)

    assert seen(None) == ([OLD], ["failing", "refused"])
    assert seen({"reason": "r", "at": 1}) == ([OLD], ["failing", "refused"])
    assert seen({"reason": "r", "at": 1, "archived": True}) == ([], ["failing"])  # LASTING
```

     The run.json `"problems"` entries have the shape `states.problem` writes (read it; adjust the two entries to that shape if it has more keys, and say so in the deviation line). `full_access_run` calls the helper `card` today; with this change that card is not read (step 8 below).
   - `tests/test_track_launch.py` (step 4): add `adhoc` to `from muster import ...` and:

```python
def test_a_full_access_run_holds_its_branch_until_its_retirement_is_finished(board, tmp_path):  # noqa: F811
    (tmp_path / "wt").mkdir()
    full_access(board, tmp_path / "wt")
    assert adhoc.branch_holder("o/r", "fix/x") == CARD
    for retired, holder in (({"reason": "r", "at": 1}, CARD), ({"reason": "r", "at": 1, "archived": True}, None)):
        with launcher.launch_lock(runs.run_dir(CARD)):
            runs.patch(CARD, retired=retired)
        assert adhoc.branch_holder("o/r", "fix/x") == holder
```

2. `muster/carries.py` (new):

```python
"""carries: the one-time reads of the card files an older muster left under <data dir>/cards/<folder>/, before the
engine made the run id. Nothing writes that folder, and nothing but this module reads it (tests/test_no_card_write.py)."""
import json
import re

from . import config

ID = re.compile(r"t_[0-9a-f]{8}")  # the shape of every id a card had: an id names a file, never a path


def folder():
    return config.data_dir() / "cards"


def left(card):
    """The card file an older muster left for this id, from any folder under cards/ (the setting that named the folder
    is gone), as the board saved it; None when there is none, when the id has another shape, or when the file is no
    JSON object. Raises OSError when cards/, a folder under it or the file exists and cannot be read: the source stays,
    and the carry tries again at the next flush."""
    if not ID.fullmatch(card):
        return None
    try:
        folders = sorted(p for p in folder().iterdir() if p.is_dir())
    except FileNotFoundError:
        return None
    for sub in folders:
        try:
            rec = json.loads((sub / f"{card}.json").read_text())
        except (FileNotFoundError, ValueError):
            continue
        if isinstance(rec, dict):
            return rec
    return None
```

3. `muster/track.py`, `make`. Add after `records`:

```python
def own_run(repo, branch, nonce):
    """The id of the live Full access run of the git dir whose nonce this is, or None. A torn or lost link file finds
    its run again by it; before the engine made the run id, the board's key track:{repo}:{branch}:{nonce} did this."""
    for card, run in records():
        if (str(run.get("repo", "")).lower(), run.get("branch"), run.get("nonce")) == (repo.lower(), branch, nonce):
            return card
    return None
```

   In `make`: keep `held = adhoc.branch_holder(repo, branch)` and `if held and not is_ours(runs.load(held)): return None` (a Sandboxed run holds the branch), keep the nonce file's lines, delete the two lines `if held and runs.load(held).get("nonce") != nonce:` `held = None ...`, and replace the create (the assignment `card = held or json.loads(core.kanban(...))["id"]`) by:

```python
        card = own_run(repo, branch, nonce)  # this git dir's run, whatever other run of the branch is live (#484)
        carried = card is None or bool(runs.load(card).get("carried"))  # a run found again keeps what it had
        card = card or runs.new_id()
```

   and add `"carried": carried` to the run.json that `core.save_json` writes there, after `"nonce": nonce`. The comment on the nonce file says "one per worktree: a reused branch name never takes an ended run (#456)". The docstring of `make`: "The id of the record for the linked worktree at cwd, made when there is none; None when this is no place for one." `track`'s docstring: "The hook's entry: print the run's id; never fail the agent."
4. `muster/track.py`, `end`, and `muster/adhoc.py`, `branch_holder`:

```python
def end(card, reason):
    """End a run that is over: run.json "retired", its build requests stale, then "retired" "archived", which ends it
    for good (records(), adhoc.branch_holder, status.over). Removes nothing outside runs/<card>/: no worktree, branch or
    terminal. Raises launcher.LaunchFailure while another step holds the run."""
    from . import cleanup, decisions  # lazy: both import runs

    with launcher.launch_lock(runs.run_dir(card)):  # mark_retired writes run.json under it
        cleanup.mark_retired(card, reason)
        decisions.stale_others(card, ("build",), None, "the run ended")
        cleanup.mark_retired(card, reason, archived=True)
```

   In `branch_holder` the Full access line becomes `held = not (run.get("retired") or {}).get("archived")`, and the docstring's second sentence: "A Full access run: its retirement is not finished (run.json "retired" "archived", track.end)."
5. The one-time carry of a run that is not Sandboxed. `muster/track.py`: add `carries` to `from . import ...` at the top (`carries` imports only `config`), and before `sweep`:

```python
def carry(card, run):
    """Once for a run that is not Sandboxed and was made before the engine made the run id: a Full access run, or a
    record of the old builder. An old card of it that a person archived by hand ends it, as `muster archive` ends it
    now. Then run.json "carried" is true and the old card is never read again. An old card file that cannot be read
    raises OSError before anything is written: the next flush tries again. Raises launcher.LaunchFailure while another
    step holds the run."""
    from . import cleanup  # lazy: cleanup imports runs

    old = carries.left(card) or {}
    with launcher.launch_lock(runs.run_dir(card)):  # mark_retired and runs.patch write run.json under it
        if old.get("status") == "archived" and not (runs.load(card).get("retired") or {}).get("archived"):
            if is_ours(run):
                end(card, "archived by hand")  # the same lock again: it is re-entrant in one thread
            else:  # the old builder's record: nothing runs, so its retirement alone
                cleanup.mark_retired(card, "archived by hand", archived=True)
        runs.patch(card, carried=True)
```

   `muster/runs.py`, `flush`: the two `if ...: continue` lines for a Full access run and for a record of the old builder (near lines 283 to 286) become one, which carries first:

```python
                rec = load(card)
                if track.is_ours(rec) or not (rec.get("role") or rec.get("pipeline")):
                    # A Full access run (its own sweep, not the Sandboxed reconcile) or a record of the old builder
                    # (that kind is deleted): only the one-time carry of its old card.
                    if not rec.get("carried"):
                        try:
                            track.carry(card, rec)
                        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
                            log(f"{card} carry: {error}")
                    continue
```

   Why there: this loop visits each run folder with a run.json once in every flush, so it reaches both kinds; `track.sweep` sees only live Full access runs (`records()`) and never a record of the old builder, and it runs after this loop in the same flush, so it already sees a run this carry ended. `track.sweep`: delete its first two lines in the loop body (`if launcher.card_status(card) == "archived":` `continue`): `records()` already skips a run whose retirement is finished.
6. `muster/status.py`: `LASTING`'s comment says "kinds still shown for a run that ended for good". Add after `sandboxed`:

```python
def over(card, rec):
    """Whether the run ended for good: a Sandboxed run is gone; any other run (Full access, or a record of the old
    builder) has a finished retirement (run.json "retired" "archived": track.end, track.carry, cleanup)."""
    from . import states  # lazy: states imports status

    if sandboxed(rec):
        return states.standing(card) == "gone"
    return bool((rec.get("retired") or {}).get("archived"))
```

   `run_problems()` takes no parameter; its docstring: "Every run problem a person should see, as {card, kind, text, at}. A run that ended for good (over) gives only the kinds that may still be going on (LASTING)."; its line `gone = ...` becomes `gone = over(card, rec)`. In `snapshot` delete `live = cards(comments=False)` and `known` (keep `waits` and `found`: `waits, found = progress.needs(decisions.open_requests()), []`), the test in the loop becomes `if over(card, rec):`, and the last line passes `run_problems()`. `status.cards` stays (its one caller is `cards.carry` until Task 5). A record of the old builder with no card on the board was hidden before and shows now until its retirement is finished: a test that relied on that hides it with `"retired": {"reason": "r", "at": 1, "archived": True}` in its run.json; name each one in the deviation line (the release contract's `release_world` and `test_a_run_that_is_not_covered_has_no_actor` give their records a card, so they show before and after: `tests/test_contract.py` does not change).
7. `muster/inbox.py`, `list_`: delete the line `cards = [...]` and pass `problems=status.run_problems()`; delete `files_backend` from the import on line 14.
8. The tests that used the card of a Full access run (each line is today's):
   - `tests/test_track.py`: line 64 and line 95 `assert len(board["cards"]) == 1` become `assert board["made"] == [card]`; `test_a_new_worktree_on_the_same_branch_gets_a_new_card` (line 67): replace `board["cards"][card] = "archived"` by `track.end(card, "worktree gone")`, line 74 `len(board["cards"]) == 2` becomes `len(board["made"]) == 2`, and the test is renamed `..._gets_a_new_run`; the next test is renamed `..._while_the_old_run_is_live_gets_a_new_run` and its line 84 `len(board["cards"]) == 2` becomes `len(board["made"]) == 2`. `test_no_record_elsewhere`: line 105 `board["cards"] == {}` becomes `board["made"] == []`. `test_a_sandboxed_run_on_the_branch_blocks_it`: delete line 110 `board["cards"]["t_s1"] = "ready"`. `test_cli`: line 126 compares with `board["made"][-1]`. `test_make_records_the_run`: the expected run.json gets `"carried": True` after `"nonce": ...`.
   - `tests/test_track_launch.py`: `full_access` writes no card (delete line 11 `board["cards"][CARD] = "ready"`). In the first test delete the `monkeypatch.setattr(status, "cards", ...)` lines (20 to 22) and its `monkeypatch` parameter when nothing else uses it; line 23 `launcher.card_status(CARD) == "archived"` becomes `runs.load(CARD)["retired"]["archived"] is True`. Line 30 `board["cards"]["t_fa0"] = "ready"` goes; line 34 becomes `assert all(runs.load(c)["retired"]["archived"] for c in (CARD, "t_fa0"))`. Line 42 `launcher.card_status(CARD) != "archived" and ` goes (the line keeps `"retired" not in runs.load(CARD)`).
   - `tests/test_track_sweep.py`: line 165 `monkeypatch.setattr(track.launcher, "card_status", lambda card: "ready")` goes (`track.sweep` reads no card). `test_a_failed_archive_is_tried_again` becomes:

```python
def test_a_failed_end_is_tried_again(home, monkeypatch):
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    real, tries = decisions.stale_others, []

    def stale_others(*a, **k):
        tries.append(a)
        if len(tries) == 1:
            raise OSError("the request store is busy")
        return real(*a, **k)
    monkeypatch.setattr(decisions, "stale_others", stale_others)
    track.sweep(NOW)
    assert "archived" not in runs.load(card)["retired"]
    track.sweep(NOW)
    assert runs.load(card)["retired"]["archived"] is True
```

     `test_a_run_whose_worktree_is_gone_is_archived`: delete its line `assert launcher_status(card) == "archived"` (the line above asserts the retirement). `test_one_broken_run_does_not_stop_the_next`: its last line becomes `assert runs.load(card)["retired"]["archived"] is True`. The helper `launcher_status` then has no caller: delete it. `test_a_run_with_no_worktree_is_archived` reads no card and stays. The helper `card_on_board` stays until Task 6 (the ids it gives have the right shape).
   - `tests/test_track_merge.py`: line 49 `monkeypatch.setattr(launcher, "card_status", lambda card: "ready")` goes (nothing it runs reads a card now), and `launcher` leaves its imports when nothing else uses it.
   - `tests/test_track_walk.py`: in `test_the_walk`, right after `card = capsys.readouterr().out.strip()` that follows the first `cli.standalone(["track", "--cwd", str(wt)])` (near line 118), assert `not list((config.data_dir() / "cards").glob("*/*.json"))` (no card is made). In `test_a_removed_worktree_ends_and_a_sandboxed_launch_takes_the_branch` delete the `monkeypatch.setattr(status, "cards", ...)` lines (near 228 to 230); the asserts stay.
   - `tests/test_status.py`: no other test changes (its `card` helper still writes files that nothing reads now; Task 6 deletes it).
   - `tests/test_no_card_write.py`: `CREATES` becomes `set()` (the issue card is in `BUILT` until Task 3).
   - The patches of `status.cards` in `tests/test_state_walk.py` (lines 934 to 937 and 1059 to 1062), `tests/test_blocked_request.py` (line 64), `tests/test_stored_state.py` (line 25) and `tests/test_release.py` (line 421) no longer reach `status.snapshot`, but `cards.carry` in the flush still reads `status.cards` until Task 5: they stay, and Task 5 deletes them.
9. `rg -n -e 'card_status' -e 'kanban' engine/muster/track.py engine/muster/status.py engine/muster/adhoc.py` shows nothing. Among the files of this task only `inbox.archive` and `inbox.card_cmd` still call `core.kanban` (Task 3 and Task 6).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_track.py tests/test_track_launch.py tests/test_track_sweep.py tests/test_track_walk.py tests/test_track_merge.py tests/test_runs.py tests/test_status.py tests/test_contract.py tests/test_inbox.py tests/test_carry_cards.py tests/test_no_card_write.py tests/test_archive.py -q && (cd engine && uv run ruff check muster tests)`

## Task 3
**An approved issue keeps one id for one label event by its own records, and `muster archive` ends any kind of id**

**Exists because:** `intake.intake` takes the id of an approved issue from a card it creates with the key `{repo}#{number}@{event id}` (`card_argv`), and the board's idempotency is what gives one label event one id. `intake.issue_card` and `intake.archive` read and archive that card, and `muster archive <id>` archives a card for every id that is no Sandboxed run. With no board, the intake records (which already carry `repo`, `issue` and `event`) must give the id back, and `muster archive` must end a Full access run, a record of the old builder and an intake record by their own records.

**Model:** opus

**Files:** `muster/intake.py` (new `event_record` and `EVENT_RECORDS`; `intake`, `issue_card`, `resolved`'s docstring, `close_needed` and its two callers, `tick`'s comment, the module docstring, `import time`; `card_argv`, `approved_by` and `archive` deleted), `muster/inbox.py` (`archive`, new `RUN_ID`), `muster/events.py` (the re-export of `cards.status` goes), `muster/cards.py` (`status` goes), `muster/launcher.py` (`card_status` goes), `muster/core.py` (`PROVENANCE` and `CREATED_BY` go), `herdr/mods/forge/model.js` (`archiveArgv`), `herdr/mods/forge/main.js` (the comment of `archive`), `herdr/mods/forge/model.test.js`, `home/answer.test.js`, `tests/test_core.py`, `tests/test_archive.py`, `tests/test_crash_walk.py` (one probe), `tests/test_track_walk.py` (one test), `tests/test_pipeline_bug.py` (the helper `needed` and four tests), `tests/test_stored_state.py` (the helper `row` and an import), `tests/test_no_card_write.py`.

**Interfaces:** `intake.event_record(repo, number, event_id) -> str | None` (new): the folder name of an intake record of any of `EVENT_RECORDS` that names this repository (any letter case), issue and label event. `intake.issue_card(repo, number)` reads no card: a record that no run took is open while its file exists. `intake.close_needed(file)` takes the record's path only. `muster archive <id>` (`inbox.archive(args)`) prints `{"card": <id>, "state": "gone"}` and exits 0 for a Sandboxed run, a Full access run, a record of the old builder, and an id that is no run but has a `start-failed.json`, `needed.json` or `start-needed.json`; it exits 1 with one line on stderr when the run is busy, its end is not finished, its run.json cannot be read, or the id is no run and has none of those three records ("no run and no record has the id ...", as the board's archive of an unknown card failed); it exits 2 for an id that is not `t_` followed by letters, digits or `_`, or in an agent's pane. `muster card archive <id>` goes to it as before. Home's `archiveArgv(run)` returns `["archive", run.card]`; Home reads only the exit code and the printed text of the command (`main.js` `archive`, `home/server.js` `/archive`), so the output shape is free.

Read `herdr/mods/forge/AGENTS.md` before the change under `herdr/mods/forge/` and `home/AGENTS.md` before the one in `home/`.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. `tests/test_core.py`:
   - add an autouse fixture at the top of the tests, and `runs` to the imports:

```python
@pytest.fixture(autouse=True)
def issue_id(monkeypatch):
    """The id intake draws for a new label event (runs.new_id): the one these tests name."""
    monkeypatch.setattr(runs, "new_id", lambda: "t_abc123")
```

   - `test_a_label_event_takes_the_id_of_its_record_again`: `start_run(tmp_path, monkeypatch, calls)`, then save `core.intake_dir() / "t_rec" / "needed.json"` as `{"card": "t_rec", "repo": REPO.upper(), "issue": 397, "title": "Add a unit test", "event": 407, "cued": True}` (407 is the event id `fake_world` gives issue 397: `10 + number`), patch `runs.new_id` to `lambda: pytest.fail("a new id")`; `tick() == 0` and it prints `f"{REPO}#397 task t_rec record exists"`.
   - `test_a_bug_start_a_killed_tick_left_is_started_again_with_the_same_id` replaces `test_a_ready_card_a_killed_tick_left_without_a_run_is_started`: `start_run(tmp_path, monkeypatch, calls, labels=("bug",))`, save `core.intake_dir() / "t_old" / "started.json"` as `{"card": "t_old", "repo": REPO, "issue": 397, "event": 407}` (what `start_bug_run` writes before its launch), `tick() == 0`; the one `launch_run` call has `kwargs["card"] == "t_old"`.
   - `test_an_issue_record_with_no_run_is_open_while_its_file_exists`: a `needed.json` for `(REPO, 397)` at `t_rec` and `stored.old_card("t_rec", "archived")`: `intake.issue_card(REPO, 397) == "t_rec"`.
   `tests/test_archive.py` (add `import fcntl`; each takes `mux` and `capsys` where it reads the output):
   - `test_other_cards_are_archived_on_the_board` becomes `test_a_full_access_run_ends_as_when_its_worktree_is_gone`: a run.json `{"card": full, "kind": "full-access", "repo": "o/r", "branch": "feat/x"}` at `full = "t_0000fa11"`; `archive(full) == 0`, `runs.load(full)["retired"]` has `"reason": "archived by hand"` and `"archived": True`, `mux.closed == []`, and the printed line is `{"card": full, "state": "gone"}`.
   - `test_a_busy_full_access_run_says_try_again`: the same run; the test holds the run's lock itself (`open(runs.run_dir(full) / "launch.lock", "w")` and `fcntl.flock(lock, fcntl.LOCK_EX)`: `launcher.launch_lock` then finds it busy); `archive(full) == 1`, "try again" in stderr, no `"retired"`.
   - `test_a_record_of_the_old_builder_is_retired`: a run.json `{"card": "t_0000b011", "repo": "o/r", "branch": "feat/old"}` (no role, no pipeline, no kind); `archive("t_0000b011") == 0`; `runs.load("t_0000b011")["retired"]` has `"reason": "archived by hand"` and `"archived": True`.
   - `test_archive_ends_a_start_failed_record` becomes `test_an_id_that_is_no_run_ends_its_intake_records`: `start-failed.json`, `needed.json` and `start-needed.json` under `core.intake_dir() / "t_0000beef"`; `archive("t_0000beef") == 0`, all three gone, the printed line as above.
   - `test_an_id_that_is_no_run_and_has_no_record_fails`: `archive("t_0000dead") == 1`, `"no run and no record has the id t_0000dead"` in stderr, nothing on stdout; a folder `core.intake_dir() / "t_0000dead"` that holds only `started.json` gives the same.
   - `test_an_id_that_names_a_path_is_refused`: write `config.data_dir() / "x" / "start-failed.json"`; `archive("../x") == 2` and the file is still there.
2. `muster/intake.py`:
   - after `started_run`:

```python
EVENT_RECORDS = (FAILED, "launch.json", NEEDED, START_NEEDED, STARTED, "held.json")  # each names repo, issue and event


def event_record(repo, number, event_id):
    """The id of an intake record that names this approval event, or None. intake() takes that id again, so one label
    event has one id: before the engine made the ids, the board's key {repo}#{number}@{event} did this."""
    for file in sorted(f for name in EVENT_RECORDS for f in core.intake_dir().glob(f"*/{name}")):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and (str(rec.get("repo", "")).lower(), rec.get("issue"), rec.get("event")) == (
                repo.lower(), number, event_id):
            return file.parent.name
    return None
```

     Check each writer of these records for the `"event"` field and say in the commit message that you did: `need_start`, `need_design` and `start_bug_run` (`started.json`) write `event["id"]`; `start_failed` writes its `event` argument, which its callers pass as `event["id"]` (or None when a start has no event); `launch.json` and `held.json` are old records that no code writes now. A writer that does not write it: stop and report.
   - in `intake`, replace the lines from `before = int(time.time())` through `launched = start_issue(repo, issue, task["id"], event, auto)` with:

```python
            # A tick killed after this id and before the first record leaves nothing that names it: the next tick
            # draws a new id and starts the event as if for the first time.
            card = event_record(repo, number, event["id"]) or runs.new_id()
            if (start_failure(card) or (core.intake_dir() / card / "launch.json").is_file() or waiting(card)
                    or (config.data_dir() / "runs" / card / "run.json").is_file()):
                print(f"{repo}#{number} task {card} record exists")
                continue
            launched = start_issue(repo, issue, card, event, auto)
```

     and add `from . import runs` as the first line of the body of `intake`, as the module's other functions import it (lines 200, 289, 327, 350). `import time` at the top goes: line 442 was its only use.
   - `issue_card`: the two lines that read `standing` become

```python
        if states.standing(card) in ("ended", "gone"):  # a run took this record and is over
            continue
```

     and the docstring: "The card of this issue's open "design needed" or "start needed" record, or None. A record is open until its run ended or is gone; a record that no run took is open while its file exists. Of the open ones, a record with no run yet comes first, else one whose run refuses the launch."
   - `resolved`'s docstring: "True when this approval event was already ended in an old record: a hold closed (held.json), or a run retired by cleanup (launch.json). intake() then starts nothing for it: only a new label event does."
   - delete `card_argv`, `approved_by` (its words of who approved went only into the card's body, which nothing has read since part 2; `card_argv` was its one caller) and `archive`. `close_needed`:

```python
def close_needed(file):
    """Remove a "design needed", "start needed" or "start failed" record: its row ends."""
    file.unlink()
```

     and its two callers (`intake` near line 411 and `replace_needed` near line 299) pass `file` only.
   - `tick`'s comment becomes "# One tick at a time: a tick draws the id of a label event before its first record, and a launch can outlast a minute." The module docstring: "intake: the issue route. An open issue labeled with the approving label BY THE APPROVER gets one id, which the engine draws (runs.new_id) and the intake records of that label event keep (event_record). So does a bot's own issue that an auto_approvers entry approves (automatic()). Cron runs `muster tick` every minute. GitHub is read through the operator's own `gh` login. A bug starts a Sandboxed run with that id, anything else gets a "design needed" record, and an agent kind that cannot be shut in gets a "start needed" record. No pane is started here. Nothing is retried until the approver labels again." The docstring of `intake`: "One id per newly approved open issue in one repository. True if anything failed."
3. `muster/inbox.py`: add after `ID` the line `RUN_ID = re.compile(r"t_w+", re.ASCII)  # an id names a folder: never a path` and replace `archive`:

```python
def archive(args):
    """`muster archive <id>`: end a run for good. A Sandboxed run moves to gone (end_run). A Full access run ends as when
    its worktree is gone (track.end), and a record of the old builder gets the same "retired". An id that is no run ends
    its intake records ("start failed", "design needed", "start needed"): their rows go, and a label that is still on
    starts the issue again at the next tick. An id that is none of these fails, as the board's archive of an unknown
    card did."""
    from . import cleanup, intake, launcher, runs, status, track  # lazy: status imports this module, as end_run says

    card = args.card
    if os.environ.get("MUSTER_PANE"):
        return fail("an agent pane cannot archive a run")
    if not RUN_ID.fullmatch(card):
        return fail(f"{card}: not a run id")
    try:
        run = runs.load(card)
    except FileNotFoundError:
        run = None
    except (OSError, ValueError) as error:
        return fail(f"{card}: its run.json cannot be read ({error}); try again", 1)
    if run is None:  # an intake record's id
        files = [core.intake_dir() / card / name for name in (intake.FAILED, intake.NEEDED, intake.START_NEEDED)]
        if not any(file.is_file() for file in files):
            return fail(f"{card}: no run and no record has the id {card}", 1)
        for file in files:
            file.unlink(missing_ok=True)
    elif status.sandboxed(run):
        why = end_run(card)
        if why:
            return fail(why, 1)
    else:  # a Full access run, or a record of the old builder: nothing of it runs here
        try:
            if track.is_ours(run):
                track.end(card, "archived by hand")
            else:
                with launcher.launch_lock(runs.run_dir(card)):
                    cleanup.mark_retired(card, "archived by hand", archived=True)
        except launcher.LaunchFailure:
            return fail(f"{card}: a launch, a recover or a flush holds the run; try again", 1)
        except (OSError, ValueError, core.CommandError) as error:
            return fail(f"{card}: the end is not finished ({error}); try again", 1)
    print(json.dumps({"card": card, "state": "gone"}))
    return 0
```

   The comment of the `card_cmd` line that calls `archive` stays ("Home's Archive button"); the rest of `card_cmd` changes in Task 6. `end_run`'s docstring loses "and its card is archived".
4. Delete what has no caller now: `launcher.card_status`; `cards.status` and the line `from .cards import status  # noqa: F401 ...` of `muster/events.py` (`cards.py`'s module docstring then names `carry` only); `core.PROVENANCE` and `core.CREATED_BY` (the comment above `CREATED_BY`, "Names every module shares: the card file, the brief copy and the wait kind.", stays: it names neither). Run the search of the rules for each.
5. Home. `herdr/mods/forge/model.js`: `export const archiveArgv = (r) => ["archive", r.card];`. `herdr/mods/forge/main.js`, the comment above `async archive`: "the second runs `muster archive <card>`". `herdr/mods/forge/model.test.js` (near line 1127): `["muster", ["archive", "t_1"]]`. `home/answer.test.js` (near line 104): `[["archive", "c2"]]`. `rg -n -F '"card", "archive"' herdr home` shows nothing.
6. The tests. Each line is today's.
   - `tests/test_core.py`: delete `test_card_argv_is_an_unassigned_card_on_the_board_keyed_by_the_label_event`, `test_unparseable_create_output_is_reported_and_nothing_launches` and `test_an_automatic_card_says_the_bot_approved_it` (their subject is the create and the card's body). In `fake_world` delete the `hermes kanban` branch (lines 190 to 200) and its parameters `card_age`, `card` and `done`; delete the helper `kanban_calls` (line 433); every `start_run(...)` call loses `card_age=60` and `done=(...)`. Then:
     - line 456 (`test_an_approved_issue_gets_one_card`, renamed `test_an_approved_issue_gets_one_run`): `assert len(kanban_calls(calls, "create")) == 1` becomes `assert [c[2]["card"] for c in calls if c[0] == "launch_run"] == ["t_abc123"]`.
     - line 499: delete `and not kanban_calls(calls, "create")`.
     - lines 558 to 560 (`test_a_bot_approved_issue_starts_as_a_bug_attributed_to_the_bot`): the three lines from `create = kanban_calls(...)` become `assert json.loads((core.intake_dir() / "t_abc123" / "started.json").read_text())["event"] == 407` (the bot's label event is the one recorded).
     - lines 578, 598, 643 and 739: delete the line (each test asserts its subject on the lines around it); line 642 becomes `assert all(c[:2] == ["gh", "api"] for c in calls if isinstance(c, list))`.
     - lines 621, 713, 751 and 816: delete the line `... kanban_calls(calls, "archive") ...` (an old cue card was archived; `close_needed` only removes the file now, which the next line of each test asserts).
     - `test_a_record_a_finished_run_took_is_skipped_whatever_its_card_says` (line 602): rename it `..._whatever_an_old_card_says`, and its line 609 `monkeypatch.setattr(launcher, "card_status", lambda card: "ready")` becomes `stored.old_card("t_free", "archived")  # not read: a record no run took is open while its file exists`.
     - `test_a_design_needed_record_that_fails_is_recorded_once`: delete line 700 `monkeypatch.setattr(launcher, "card_status", ...)`; its `"card exists"` becomes `"record exists"`.
     - every other `"card exists"` in an assert becomes `"record exists"`; `launcher` leaves the imports when nothing else uses it.
     - `test_a_design_needed_record_left_half_done_is_completed_on_the_next_tick` and the two tests after it keep their subject: the record of the event is found by `event_record`.
   - `tests/test_pipeline_bug.py` (the read of `issue_card` changed in step 2, so these change here, not in Task 1): the helper `needed` loses its parameter `status` and its last line (`p["board"]["cards"][card] = status`), and its docstring is "A "design needed" record for o/r#12.". `test_a_finished_design_needed_record_is_not_the_open_one`: `needed(p, "t_a")`, and `t_a`'s run is a Sandboxed run that ended (`stored.make("t_a", {"card": "t_a", "repo": "o/r", "branch": "feat/old", "role": "coder"}, "gone")` in place of the bare `core.save_json`; import `stored` from `tests` where missing). `test_a_design_needed_card_is_not_given_a_branch_another_run_holds`: delete `p["board"]["cards"]["t_need"] == "ready" and ` (line 309). `test_the_branch_of_a_design_needed_run_is_refused_before_any_card`: delete its `status` parameter and its `parametrize` line, its lines `p["board"]["cards"]["t_need"] = status`, `cards = dict(p["board"]["cards"])` and `assert p["board"]["cards"] == cards`, and rename it `test_the_branch_of_a_design_needed_run_is_refused_before_the_run_s_id`. Add `test_a_design_needed_record_is_taken_whatever_its_old_card_says`: `needed(p, "t_need")`, `stored.old_card("t_need", "archived")`, and `design_launch(p)["card"] == "t_need"` (the launch reads no card).
   - `tests/test_stored_state.py`: the helper `row` becomes

```python
def row(card, monkeypatch):
    """The run's status row (status reads no card: monkeypatch stays so the callers do not change)."""
    return next(r for r in status.snapshot()["runs"] if r["card"] == card)
```

     and `import muster.cards as cards` (line 8) goes when nothing else uses it. Line 182 (`core.kanban("show", card)`) stays until Task 6.
   - `tests/test_archive.py`: the tests of step 1 replace `test_other_cards_are_archived_on_the_board` and `test_archive_ends_a_start_failed_record`. `test_a_run_whose_card_the_board_lost_can_still_be_archived` is deleted (no run has a card; `test_archive_ends_a_role_run` covers the archive). The helpers `card` and `status` stay until Task 6.
   - `tests/test_crash_walk.py`: the probe of the issue route, and its row in the docstring's table (`| intake: the id drawn, then the first record | holds | |`):

```python
def test_tick_dies_between_the_id_and_the_first_record(tmp_path, monkeypatch, capsys):
    """A tick killed after it drew the id of a label event and before need_design's record: nothing names the id, so
    the next tick draws a new one and records the event once. muster archive of that id ends its row."""
    import argparse

    import muster.intake as intake
    from tests.test_core import start_run, tick

    calls = []
    start_run(tmp_path, monkeypatch, calls)  # a labelled feature: it needs a design
    drawn = iter(["t_0000dead", "t_0000a11e"])
    monkeypatch.setattr(runs, "new_id", lambda: next(drawn))
    real = intake.need_design

    def need_design(*a):
        raise Died()
    monkeypatch.setattr(intake, "need_design", need_design)
    with pytest.raises(Died):
        tick()
    assert not (core.intake_dir() / "t_0000dead").exists()
    monkeypatch.setattr(intake, "need_design", real)
    assert tick() == 0 and tick() == 0  # the second tick takes the record's id again: no third id is drawn
    assert [r["card"] for r in inbox.reviews() if r["kind"] == "design-needed"] == ["t_0000a11e"]
    assert inbox.archive(argparse.Namespace(card="t_0000a11e")) == 0
    assert [r for r in inbox.reviews() if r["kind"] == "design-needed"] == []
```

     `start_run(tmp_path, monkeypatch, calls)` and `tick()` are the names `tests/test_core.py` uses, and a labelled issue with no bug label reaches `need_design` there (`test_a_labelled_feature_records_design_needed_and_starts_nothing`). The autouse `issue_id` of `test_core.py` does not reach this module: the probe patches `runs.new_id` itself.
   - `tests/test_track_walk.py`: add, after `test_a_removed_worktree_ends_and_a_sandboxed_launch_takes_the_branch`, a test made the way that test makes its worktree:

```python
def test_muster_archive_ends_a_full_access_run(board, clone, srt, tmp_path, monkeypatch, capsys):  # noqa: F811
    sim = core.run
    real = tmp_path / "real"
    main, wt = real / "clone", real / "wt"

    def run(argv, env=None, **kw):
        return real_git(argv) if argv[0] == "git" and str(real) in " ".join(argv) else sim(argv, env=env)

    monkeypatch.setattr(core, "run", run)
    sh("git", "init", "-b", "main", str(main))
    sh("git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "i")
    sh("git", "-C", str(main), "worktree", "add", "-b", "feat/z", str(wt))
    card = track.make(wt)
    rec = runs.load(card)
    capsys.readouterr()
    assert cli.standalone(["archive", card]) == 0
    assert json.loads(capsys.readouterr().out) == {"card": card, "state": "gone"}
    assert card not in [r["card"] for r in status.snapshot()["runs"]]
    assert adhoc.branch_holder(rec["repo"], rec["branch"]) is None
```

     If `track.make(wt)` returns None there (no `origin` for the real clone), copy what the test above it does to give the clone its origin; do not change the engine for it.
   - `tests/test_no_card_write.py`: `BUILT` becomes `{("inbox.py", "card_cmd")}`, `test_the_engine_writes_a_card_only_to_make_a_run_id_or_to_archive_it` loses its last line (`intake.card_argv`), and `intake` leaves the import of line 11.
7. `rg -n -F 'kanban' engine/muster` shows only `core.py`, `files_backend.py`, `inbox.card_cmd`, `states.carry` and `events.carry_wait` (Tasks 5 and 6).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_core.py tests/test_archive.py tests/test_crash_walk.py tests/test_track_walk.py tests/test_pipeline_bug.py tests/test_inbox.py tests/test_no_card_write.py tests/test_no_card_read.py tests/test_stored_state.py -q && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/*.test.js home/*.test.js`

## Task 4
**The effect `set_card` is named `set_blocked`**

**Exists because:** after Task 1 the effect `set_card` writes no card: it only sets or clears run.json `"blocked"`. Its name says it writes a card, and every caller names it.

**Model:** opus

**Files:** `muster/effects.py`, the callers (today `muster/adhoc.py` near lines 138, 139, 286, 653, 731, 1196, 1198, 1218, 1220; `muster/cleanup.py` near 896; `muster/conflicts.py` near 222; `muster/inbox.py` near 356; `muster/launcher.py` near 548; `muster/pipeline.py` near 1573, 2126, 2172), `tests/test_moves_pipeline.py`, `tests/test_moves_hooks.py`, `tests/test_orchestrator_build.py`, `tests/test_review_end.py`, `tests/test_fail_forever_walk.py`, `tests/test_no_card_read.py`, `tests/conftest.py` (one comment), `tests/stored.py` (one docstring), `tests/test_crash_walk.py` (one probe).

**Interfaces:** `effects.set_blocked(card, args, n)`: the args of `set_card` (`status`, `kind`, `text`), kind `checked`. `effects.EFFECTS["set_card"]` is the same entry as `effects.EFFECTS["set_blocked"]`. Every other effect keeps its name.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. `tests/test_crash_walk.py`: the probe of the old name, and its row in the docstring's table (`| a move cut off before set_card was renamed | holds | |`):

```python
def test_a_move_cut_off_before_the_rename_settles_by_its_old_name(run1):  # noqa: F811
    """A move that a crash cut off before set_card was named set_blocked names set_card in its journal: settle finishes
    it by that name."""
    stored.put(CARD, "working")
    states.write_state(CARD, next={"to": "asking", "args": {"status": "blocked", "kind": "needs_input", "text": "why"},
                                   "n": 2, "effects": ["set_card"], "done": [], "tries": 0, "error": None})
    states.settle(CARD)
    assert states.stored(CARD)["name"] == "asking" and states.blocked(CARD) == {"kind": "needs_input", "text": "why"}
    assert states.stored(CARD)["next"] is None
```

   Import `run1` and `CARD` from `tests.test_runs` and `stored` from `tests` where missing. Before step 2 the probe passes (the name exists); add `assert effects.EFFECTS["set_card"] is effects.EFFECTS["set_blocked"]` (import `muster.effects as effects`), which fails before step 2. If `states.settle` does not finish a pending move of a run in `working` (read it, near line 930 of `muster/states.py`), call `states.finish(CARD)` instead and say so in the deviation line.
2. `muster/effects.py`: rename the function to `set_blocked`. Its docstring is the one Task 1 wrote; delete its last sentence, "The name stays: a move cut off before this change names it in its journal." (the alias below says it now). Right after the function:

```python
# A move that a crash cut off before set_card was renamed names it in its journal (state.next.effects and done), and a
# lost effect names it in its problem's redo.effect: the old name runs the same effect.
EFFECTS["set_card"] = EFFECTS["set_blocked"]
```

3. Every caller names `set_blocked`: `rg -n -F '"set_card"' engine/muster` and change each (the effect lists of `states.move` and `events.moved`, and `effects.EFFECTS["set_card"]` in `adhoc.py`). Afterwards `rg -n -F 'set_card' engine/muster` shows only the alias line and its comment.
4. The tests: `rg -n -F 'set_card' engine/tests`. In `tests/test_moves_pipeline.py` the helper `set_card` becomes `set_blocked` and calls `effects.EFFECTS["set_blocked"]`; the tests `test_set_card_*` are `test_set_blocked_*`. `tests/test_orchestrator_build.py` names the effect in two places, and both change (a patch of the old key no longer reaches the code, which looks up `"set_blocked"`): in `test_auto_closes_the_orchestrator_before_the_run_finishes` (lines 344 to 345) `effects.EFFECTS["set_card"]` and `monkeypatch.setitem(effects.EFFECTS, "set_card", ...)` name `"set_blocked"`; in the helper `completes_once_failing` (lines 395 to 404) the same two names change, its local fake `set_card` is renamed `set_blocked`, it raises `core.CommandError("busy")` in place of `"kanban busy"`, and its docstring says "The run's block or completion fails the first time (\"busy\"): the move is finished by the next flush.". The pinned error text of `test_a_failed_complete_never_asks_the_build_question_again` (line 414) becomes `"set_blocked: busy"`, and any `done` list of that file that names `"set_card"` names `"set_blocked"`. `tests/test_no_card_read.py` reads `source("effects", "set_blocked")`. The effect lists in `test_moves_hooks.py`, `test_review_end.py` and `test_fail_forever_walk.py` name `set_blocked`. The comment in `conftest.py` (near line 216) and the docstring of `stored.block` say `set_blocked`.
5. `docs/muster/` and `engine/skills/coordinate/SKILL.md` do not name the effect (`rg -n -F 'set_card' docs engine/skills skills`: when a hit is outside `docs/decisions`, `docs/plans` and `docs/learnings.md`, change it, and copy `engine/skills/coordinate/SKILL.md` to `skills/coordinate/SKILL.md` when you changed it).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_crash_walk.py tests/test_moves_pipeline.py tests/test_moves_hooks.py tests/test_orchestrator_build.py tests/test_review_end.py tests/test_fail_forever_walk.py tests/test_no_card_read.py tests/test_move.py tests/test_archive.py tests/test_runs.py -q && (cd engine && uv run ruff check muster tests)`

## Task 5
**The one-time carries read the old card files through `muster/carries.py` alone**

**Exists because:** the three carries of a live run (`cards.carry`, `states.carry`, `events.carry_wait`) read the old cards through the board (`status.cards`, `core.kanban("show", ...)`, `launcher.block_kind`), which Task 6 deletes. The design (point 8): "On the first flush, each run with a card in `cards/<board>/` is read once ... After that nothing reads `cards/`. The folder is left on disk."

**Model:** opus

**Files:** `muster/carries.py` (`all_left`, and `review_key`, `CARRIED` and `carry` moved from `cards.py`), `muster/cards.py` (deleted), `muster/states.py` (`carry`, the import of `sqlite3`), `muster/events.py` (`carry_wait`), `muster/runs.py` (`flush`), `muster/status.py` (`cards` deleted), `muster/launcher.py` (`block_kind` deleted), `tests/test_carry_cards.py` (rewritten on `carries`), `tests/test_standing.py` (the tests of `states.carry`), `tests/test_events.py` (the tests of `events.carry_wait`), `tests/test_conflicts.py` (one carried wait), `tests/test_runs.py` (the patch of `launcher.block_kind` in `board`), `tests/test_state_walk.py` (two patches and one new test), `tests/test_blocked_request.py`, `tests/test_release.py` (one patch each), `tests/test_no_card_write.py` (the module list of the import test), `tests/test_no_card_read.py` (`test_the_open_cards_are_carried_once`).

**Interfaces:** `carries.left(card)` (Task 2) unchanged. `carries.all_left() -> list[dict]` (new): every old card file under `cards/*/` that is not archived, oldest first (by `created_at`), what `status.cards` gave; a file it cannot read, that is no JSON object, or whose `created_at` is not a number is skipped and logged (`<data dir>/logs/carries.log`), as `files_backend.cards` skipped it. It raises nothing for a file. `carries.carry()`, `carries.review_key(key)` and `carries.CARRIED` (`"cards-carried"`) are `cards.carry`, `cards.review_key` and `cards.CARRIED`, moved. `states.carry(card)` and `events.carry_wait(card)` keep their signatures. A test whose run or wait id is not `t_` and 8 hex characters (`t_run1`, `t_wait9`, `t_w`) patches `carries.left` (no file of such an id is read); a test of reading the file itself uses `stored.old_card` with an id of the old shape.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. Rewrite `tests/test_carry_cards.py` on `carries`: the imports become `from muster import carries, config, inbox, runs, states` and `from tests import stored` (and `json`, `os` and `pytest` only where still used); `cards.carry()` is `carries.carry()` and `cards.CARRIED` is `carries.CARRIED`. The import from `tests.test_inbox` (`card`, `home`, `left`) goes, and the file gets its own fixture, the same as `tests/test_inbox.py`'s:

```python
@pytest.fixture
def home(standalone_home):
    config.load_file()
    return standalone_home
```

   (each test keeps `home` as its parameter; the `# noqa: F811` marks go). The helpers `block` and `later` go: a card is `stored.old_card(<id>, <status>, key=<key>, text=<last comment>, kind=<block kind>, title=<title>, created_at=<n>)`, with an id of the old shape (`t_0000ca01`, `t_0000ca02`, ...; `carries.left` and `carries.all_left` read the file name). A blocked card is `stored.old_card(..., "blocked", text=<its text>, kind="needs_input")`, as `block` made it. The order of two cards is their `created_at` (in place of `later`), and an archived card is written with status `"archived"` (in place of `files_backend.call(..., ["archive", ...])`). Keep every test and its asserts; a run id in them (`t_1`, `t_2`, `t_9`) is the id in the card's `key`, not a card id, so it stays. `test_a_blocked_activate_card_becomes_the_runs_activation` still calls `inbox.blocked()`. Add:
   - `test_all_left_reads_every_folder_oldest_first_and_skips_what_is_no_card`: cards in folders `muster` and `other` with `created_at` 2 and 1, one archived card, one file `{"id": "t_0000ca09"}` (no `created_at`), one with `"created_at": "x"`, and one file that is no JSON: `[c["id"] for c in carries.all_left()]` is the two live ones, oldest first.
   - `test_all_left_skips_a_card_file_it_cannot_read`: one live card, and a second whose file is `os.chmod`ed to `0` (skip with `pytest.skip` when `os.access` still reads it): `all_left()` gives the first only and raises nothing; restore the mode.
   - `test_a_sandboxed_run_with_no_old_card_is_carried_at_once`: `stored.make("t_0000ca03", {})` with its `"carried"` key deleted (rewrite the run.json without it); `states.carry("t_0000ca03")`; `runs.load("t_0000ca03")["carried"] is True` and no `"blocked"`.
   - `test_a_blocked_old_card_gives_its_kind_and_last_comment`: `stored.make("t_0000ca04", {}, "working")` without `"carried"`, `stored.old_card("t_0000ca04", "blocked", text="need a key", kind="capability")`; after `states.carry`: `states.blocked("t_0000ca04") == {"kind": "capability", "text": "need a key"}` and `"carried"` is true.
   These fail until step 2 (`carries.carry` and the others do not exist yet).
2. `muster/carries.py`: `from . import config, core`, and after `left`:

```python
def all_left():
    """Every old card file that is not archived, from every folder under cards/, oldest first: what the board listed.
    A file that cannot be read, is no JSON object or has no number for created_at is skipped, as the board skipped it."""
    found = []
    for path in folder().glob("*/*.json"):
        try:
            rec = json.loads(path.read_text())
        except (OSError, ValueError) as error:
            core.log("carries", f"skipped unreadable card file {path.name}: {error}")  # one file must not stop the rest
            continue
        if (isinstance(rec, dict) and isinstance(rec.get("created_at"), (int, float))
                and rec.get("status") != "archived"):
            found.append(rec)
    return sorted(found, key=lambda rec: rec["created_at"])
```

   Then move `review_key`, `CARRIED` and `carry` from `muster/cards.py` into `carries.py`, below `all_left`, with these changes to `carry`: its lazy import is `from . import launcher, runs, states` (no `status as board`); the `try`/`except` around `live = board.cards()` becomes the one line `live = all_left()` (it raises nothing for a file); in its docstring, the sentence that ends "and the board is never read for this again" (it wraps over lines 27 and 28 of `cards.py`) ends "and the folder is never read for this again", and "A board that cannot be read or a busy run" becomes "A busy run". Add `import time` to `carries.py` (`carry` uses it). Delete `muster/cards.py`.
3. `muster/states.py`, `carry`:

```python
def carry(card):
    """Once for a Sandboxed run that was live when muster stopped reading run cards: its old card's block (its kind and
    last comment) goes into run.json "blocked", and an old card that was archived by hand is the move to gone. Then
    run.json "carried" is true and the old card is never read again; a run with no old card is carried at once. A busy
    lock, or a card file that cannot be read (carries.left raises OSError): the next flush."""
    from . import carries, launcher, runs  # lazy: see told_path

    try:
        run = runs.load(card)
    except (OSError, ValueError):
        return
    if run.get("carried") or name_of(card) in (None, "gone") or (stored(card) or {}).get("next"):
        return  # a move cut off: settle finishes it first, the next flush carries
    try:
        with lock(card):
            run = runs.load(card)  # again under the lock: the block and the mark as they are now
            old = carries.left(card) or {}
            if old.get("status") == "blocked" and not run.get("blocked"):
                said_ = old.get("comments") or []  # the last comment: what status showed as the reason
                block(card, {"kind": old.get("block_kind") or "needs_input",
                             "text": said_[-1].get("body") or "" if said_ else ""})
            if old.get("status") == "archived" and move(card, "gone", None, ["close_wait"]) is False:
                return  # refused or not finished: not carried yet, the next flush tries again
            runs.save_key(card, "carried", True)
    except (launcher.LaunchFailure, OSError, ValueError, KeyError, TypeError):
        return
```

   Delete `import sqlite3` at the top of `states.py` (this was its only use).
4. `muster/events.py`, `carry_wait`: the lazy import becomes `from . import adhoc, carries, conflicts, runs`, and the `try`/`except core.CommandError` block that read the card becomes:

```python
        old = carries.left(copy)  # OSError: the marker file stays for the next flush
        said = [c.get("body") or "" for c in old.get("comments") or []] if old else None
```

   In its docstring: "A card that the board lost" becomes "A card file that is gone (or an id of another shape)", and "A board that does not answer raises, and the file stays for the next flush." becomes "A card file that cannot be read raises, and the marker file stays for the next flush."
5. `muster/runs.py`, `flush`: the lazy import names `carries` in place of `cards`; `cards.carry()` becomes `carries.carry()`, and its log line says "carry of the old cards: ...". Delete `status.cards` (`muster/status.py`; its last caller was `cards.carry`) and `launcher.block_kind` (`muster/launcher.py`; its last caller was `states.carry`).
6. The tests of the carries and of the deleted names (each line is today's):
   - `tests/test_runs.py`, the fixture `board`: delete line 48 `monkeypatch.setattr(launcher, "block_kind", lambda card: state["kinds"].get(card))` (the function is gone). `state["kinds"]` stays (`board_rows` reads it) until Task 6.
   - `tests/test_standing.py` (the tests of `states.carry` on `run1`, whose id `t_run1` has no old card file): add `from muster import carries` and this helper after `uncarried`:

```python
def old(monkeypatch, status, kind=None, text=None, card=CARD, reads=None):
    """carries.left as it reads an old card of this status (CARD has no id of the old shape: no file is read)."""
    rec = {"id": card, "status": status, "block_kind": kind, "comments": [] if text is None else [{"body": text}]}

    def left(asked):
        if reads is not None:
            reads.append(asked)
        return rec if asked == card else None
    monkeypatch.setattr(carries, "left", left)
```

     `test_carry_takes_a_blocked_cards_kind_and_last_comment_once`: its lines 77 to 82 (the board's status, kind and comments, and the patch of `core.kanban`) become `reads = []` and `old(monkeypatch, "blocked", "capability", "last words", reads=reads)`; the count compares `len(reads)` as before. `test_carry_moves_a_hand_archived_run_to_gone_and_not_when_refused`, `test_a_flush_finishes_a_cut_off_move_before_it_carries_a_hand_archive`, `test_a_hand_archived_run_waits_no_more` and `test_a_flush_does_not_carry_a_run_whose_move_could_not_finish`: `board["cards"][CARD] = "archived"` becomes `old(monkeypatch, "archived")` (add `monkeypatch` to the tests that lack it). `test_carry_with_an_unreadable_board_sets_no_mark` becomes `test_carry_with_an_unreadable_card_file_sets_no_mark`: the patch of `core.kanban` becomes a patch of `carries.left` that raises `OSError("permission denied")`. `test_a_cut_off_close_of_a_wait_ends_the_old_marker_too`: `board["cards"]["t_w"] = "blocked"` becomes `old(monkeypatch, "blocked", card="t_w")`.
   - `tests/test_events.py`: the helper `marker` writes the id `t_0000a009` (a constant `OLD_WAIT = "t_0000a009"` beside `LINKS`) into `muster-wait` and the old card file `stored.old_card(OLD_WAIT, "blocked", text=comments[-1] if comments else None)` in place of the board's `cards` and `comments` (its docstring: "The marker file as the old code left it: the id of the wait's card, and that card's file."). `test_an_empty_marker_and_a_run_that_is_gone_get_no_wait` loses its last line (the board's `show` calls). `test_a_card_that_the_board_cannot_show_is_carried_as_asked` becomes `test_a_card_file_that_is_gone_is_carried_as_asked`: after `marker(board)` it deletes the old card file (`(config.data_dir() / "cards" / "muster" / f"{OLD_WAIT}.json").unlink()`) in place of the patch of `core.kanban`. `test_a_board_that_does_not_answer_leaves_the_marker_for_the_next_flush` becomes `test_a_card_file_that_cannot_be_read_leaves_the_marker_for_the_next_flush`: `carries.left` is patched to raise `OSError("permission denied")`, `pytest.raises(OSError)` in place of `pytest.raises(core.CommandError)`, then the real `carries.left` again. `test_a_run_that_waits_already_only_loses_the_file`: its last line becomes `assert verbs(board) == [] and (config.data_dir() / "cards" / "muster" / f"{OLD_WAIT}.json").exists()` (the old card file is left as it is). Import `carries`, `config` and `stored` where missing.
   - `tests/test_conflicts.py`, `test_a_carried_conflict_is_not_told_again`: `t_w` is an id of another shape, so the carry would not read its text: lines 374 and 375 (`w["board"]["cards"]["t_w"] = "blocked"`, `w["board"]["comments"]["t_w"] = [old["detail"]]`) become `stored.old_card("t_0000c0f1", "blocked", text=old["detail"])`, line 376 writes `"t_0000c0f1"` into the marker file, and line 380 loses `and w["board"]["cards"]["t_w"] == "blocked"`.
   - The patches of `status.cards`: `tests/test_state_walk.py` lines 934 and 1059 become `real_records = status.records`, and lines 937 and 1062 (`monkeypatch.setattr(status, "cards", ...)`) go; `tests/test_blocked_request.py` line 64 goes; `tests/test_release.py` line 421 goes (the list `cards` of the fixture `shipped` stays: `finished` and two tests read `gh.registered` as a pair).
   - A test that still fails on a deleted name: `rg -n -e 'block_kind' -e 'status, "cards"' -e 'status.cards' -e 'muster.cards' -e 'cards.carry' engine/tests`; a `block_kind` key of an inbox row or of contract JSON is not one (`tests/test_states.py` and `tests/test_activation.py` have only those and do not change).
7. `tests/test_no_card_write.py`: in the parameters of `test_each_module_imports_first_with_no_cycle`, `"cards"` becomes `"carries"`; `test_the_card_posts_are_gone` checks `carries` in place of `cards`; the import of line 11 names `carries` in place of `cards`. `tests/test_no_card_read.py`, `test_the_open_cards_are_carried_once`: `has("carries", "carry", "CARRIED") == ["carry", "CARRIED"]` and `"carries.carry()" in source("runs", "flush")`; the module `cards` is gone: `importlib.util.find_spec("muster.cards") is None` (add `import importlib.util`: the file imports `importlib` alone).
8. A walk drives the carries. `tests/test_state_walk.py` gets, after `test_any_to_gone_by_muster_archive` and with no `@walks` mark (the pair `any > gone` is walked by that test):

```python
def test_a_run_live_at_the_change_carries_its_old_card_once(board, monkeypatch):  # noqa: F811
    """A Sandboxed run that was live when the engine stopped reading cards: one flush takes its old card's block, and
    the old card is never read again."""
    old = "t_0000ca20"  # an id an old card gave
    core.save_json(runs.run_dir(old) / "run.json", {**RUN, "card": old, "state": {
        "name": "working", "since": time.time(), "count": 0, "next": None}})  # no "carried": made before the change
    stored.old_card(old, "blocked", text="need a key", kind="capability")
    for mod, name in ((adhoc, "end_wait"), (adhoc, "reconcile"), (pipeline, "advance")):
        monkeypatch.setattr(mod, name, lambda *a, **k: None)  # not the subject
    runs.flush()
    assert states.blocked(old) == {"kind": "capability", "text": "need a key"} and runs.load(old)["carried"] is True
    stored.old_card(old, "archived")  # read again, it would move the run to gone
    runs.flush()
    assert states.stored(old)["name"] == "working"
```

   Import `RUN` (and the fixture `board`, with `# noqa: F401`) from `tests.test_runs`, and `adhoc`, `pipeline`, `core`, `time` where missing. If the fixture `state_problems` fails the test, the records of `RUN` do not fit `working` here: make the run as `tests/test_runs.py`'s `run1` makes it (its `publish` and `sandbox` patches) and say so in the deviation line.

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_carry_cards.py tests/test_runs.py tests/test_standing.py tests/test_events.py tests/test_conflicts.py tests/test_state_walk.py tests/test_blocked_request.py tests/test_release.py tests/test_stored_state.py tests/test_no_card_write.py tests/test_no_card_read.py -q && (cd engine && uv run ruff check muster tests)`

## Task 6
**The board is deleted, and a guard holds that nothing names it**

**Exists because:** after Tasks 1 to 5 no engine code creates, shows or archives a card through the board, but `core.kanban`, `muster/files_backend.py`, the setting `board` and the other verbs of `muster card` (`show`, `create`, `archive` of any card) are still there, and nothing stops a later change from writing a card again. The design (point 10): "Pull request 3 adds a test that fails when `kanban` is named under `muster/`."

**Model:** opus

**Files:** `muster/core.py` (`kanban` and its words in the module docstring and in `limited`), `muster/files_backend.py` (deleted), `muster/inbox.py` (`card_cmd`, the module docstring), `muster/cli.py` (the help of `card`), `muster/config.py` (`DEFAULTS`, `load_file`, `require`), `muster/runs.py` (`ERRORS`, `import sqlite3`), `muster/decisions.py` and `muster/conflicts.py` (`review_card`'s parameters), `docs/muster/setup.md` (the `board` row and its heading), `tests/conftest.py` (`board_wire`, `REAL_KANBAN`, `NO_SWEEP`, `NO_LOOK`, a message), `tests/test_no_card_write.py` (rewritten as the guard), `tests/test_no_card_read.py` (three asserts), `tests/test_config.py`, `tests/test_standalone.py`, `tests/test_runs.py` and `tests/test_events.py` (their fakes and the tests named below), `tests/test_cleanup.py` (`World`), `tests/test_cleanup_orca.py` (a docstring), `tests/stored.py` (`cards_of`), `tests/test_archive.py`, `tests/test_fail_forever_walk.py` (a fixture's name), `tests/test_inbox.py`, `tests/test_status.py`, `tests/test_states.py`, `tests/test_activation.py`, `tests/test_standalone_e2e.py`, `tests/test_quiet_run.py`, `tests/test_stored_state.py`, `tests/test_track_sweep.py`, `tests/test_track_walk.py`, `tests/test_moves_pipeline.py`, `tests/test_release_decisions.py`, `tests/test_state_walk.py`, `tests/test_decisions.py`, `tests/test_review_end.py`, `tests/golden/review-lenses.md`, `scripts/publish.test.sh`.

**Interfaces:** `muster card archive <id>` is `muster archive <id>`; any other `muster card ...` prints one line on stderr that names `muster archive` and exits 1. `config.DEFAULTS` has no `board`, and `config.load_file` reads past a `board` line of an older `config.toml` (it is in no `config.settings`; every other unknown setting is still refused). This differs from the design's precedent of pull request 2's T6 (a removed setting refused as unknown): see the header of this plan, and cite it in the deviation line. `decisions.review_card(run_card, url, head, cycle, again=False)`. `runs.ERRORS` without `sqlite3.Error`.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. Test first. Rewrite `tests/test_no_card_write.py` as the guard. The words it looks for are built from pieces, so that neither `rg` nor `hooks/glossary.test.sh` finds them whole in this file:

```python
"""Nothing writes or reads a card (docs/decisions/2026-12-12-one-run-record-no-cards.md, pull request 3): the engine makes
the run id, and only the one-time carries read what an older muster left under <data dir>/cards/."""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import pytest

import muster
from muster import carries, events, inbox, runs

ROOT = Path(muster.__file__).parent  # engine/muster
GONE = ("kan" + "ban", "files_" + "backend")  # the deleted command and module, in pieces: hooks/glossary.test.sh retires both
FOLDER = re.compile(r"""/s*["']cards["']|["']cards/""")  # the folder of the old cards in a path


@pytest.mark.parametrize("module", ["carries", "events", "decisions", "intake", "cleanup", "release",
                                    "conflicts", "states"])
def test_each_module_imports_first_with_no_cycle(module):
    subprocess.run([sys.executable, "-c", f"import muster.{module}"], cwd=Path(__file__).parents[1], check=True)


def sources():
    return {path.relative_to(ROOT).as_posix(): path.read_text() for path in sorted(ROOT.rglob("*.py"))}


def test_no_file_under_muster_names_the_board():
    assert [name for name, text in sources().items() if any(w in text.lower() for w in GONE)] == []
    assert not (ROOT / f"{GONE[1]}.py").exists() and not (ROOT / "cards.py").exists()


def test_only_the_carries_name_the_folder_of_the_old_cards():
    assert [name for name, text in sources().items() if FOLDER.search(text)] == ["carries.py"]


def test_the_engine_makes_the_run_id():
    assert re.fullmatch(r"t_[0-9a-f]{8}", runs.new_id())


def test_muster_card_is_only_another_name_of_muster_archive(capsys):
    for args in (["show", "t_00000000"], ["create", "x"], ["archive"], [], ["comment", "t_00000000", "x"]):
        assert inbox.card_cmd(argparse.Namespace(args=args)) == 1
        assert "muster archive" in capsys.readouterr().err


def test_the_card_posts_are_gone():
    assert [n for n in ("post", "drop", "end_reviews", "expect", "PURPOSES", "status") if hasattr(carries, n)] == []
    assert [n for n in ("copy_wait", "drop_card", "asked", "status") if hasattr(events, n)] == []
```

   Check that `release.py`'s `rec["deploy"]["cards"]` does not match `FOLDER` (it has no `/` before the string): the second test names `carries.py` alone. In `tests/test_config.py`: delete the two `board` cases of `test_require_rejects_a_label_or_board_that_is_not_a_non_empty_string` (line 109) and rename it `..._a_label_that_is_not_a_non_empty_string`; add, after `test_a_setting_of_the_old_chat_is_no_longer_a_setting`:

```python
def test_an_old_config_that_sets_the_retired_setting_loads_without_it(tmp_path, monkeypatch):
    """An older config.toml still sets the setting that named the folder of the cards: it is read past, never refused."""
    key = "bo" + "ard"  # in pieces, as in tests/test_no_card_write.py
    monkeypatch.setenv("MUSTER_HOME", str(tmp_path))
    (tmp_path / "config.toml").write_text(f'{key} = "muster"
')
    config.load_file()
    assert key not in config.settings
```

   It fails before step 4 (`board` is still a setting). `tests/test_no_card_read.py`: delete the three asserts that name the word (line 61, `"kanban("complete"" not in source("effects", ...)` ...: since Task 4 it reads `set_blocked`; line 138, `"kanban" not in source("decisions", "activated")`, which keeps its other half `"cards.post" not in source("decisions", "handoff")` as an assert of its own; line 162, the whole line): the guard covers every file under `muster/`.
2. Delete `muster/files_backend.py` and `core.kanban`. `core.py`'s module docstring names `run` and `save_json` without `kanban()`, and `limited`'s docstring says "Every run() inside takes at most `seconds`".
3. `muster/inbox.py`:

```python
def card_cmd(args):
    """`muster card archive <id>`: another name of `muster archive <id>`, which an installed Home still sends. Nothing
    else is left of `muster card`: the cards are gone."""
    if len(args.args) == 2 and args.args[0] == "archive":
        return archive(argparse.Namespace(card=args.args[1]))
    return fail("muster card: there are no cards; end a run with `muster archive <id>`", 1)
```

   (`archive` refuses an agent's pane.) The module docstring: "`muster decisions` and `muster archive`: the human's side of muster's requests, from a command line ...". `muster/cli.py`: the help of `card` is the plain text "another name of muster archive: muster card archive <id>".
4. `muster/config.py`: delete the `"board"` line of `DEFAULTS` and `"board"` from the tuple in `require`. In `load_file`, before `unknown = sorted(set(data) - set(DEFAULTS))`:

```python
    data.pop("board", None)  # an older config.toml still sets the retired setting "board": it is read past, never refused
```

   `docs/muster/setup.md`: delete the row of `board` from the settings table (line 96), and the heading "### The agent and the board" (line 89) becomes "### The agent" (`rg -n 'the-agent-and-the-board' docs engine skills herdr home`: correct a link that names the old anchor).
5. `muster/runs.py`: `sqlite3.Error` leaves `ERRORS`, and `import sqlite3` goes. `rg -n sqlite3 engine/muster` shows nothing.
6. `muster/decisions.py`, `review_card`: delete the parameters `run` and `why`, which it does not read, and pass neither at its three calls (`decisions.py` near lines 294 and 414, `conflicts.py` near line 208). In `rereview` (near line 280) the local `why` that only fed that call goes, and `more` stays; check with ruff (F841) and read the function before you delete a line. Its callers in the tests: `tests/test_decisions.py` line 1227 `lambda run_card, run, url, head, *a: reviewed.append(head)` becomes `lambda run_card, url, head, *a, **k: reviewed.append(head)`; line 1346 `lambda run_card, run, url, head, cycle, why: cycles.append(cycle)` becomes `lambda run_card, url, head, cycle, again=False: cycles.append(cycle)`; `tests/test_review_end.py` line 142 becomes `decisions.review_card(ship["card"], PR, "h1", 2, again=True)`. `tests/test_track_merge.py`'s `no_review(*a, **k)` takes any arguments and stays.
7. The tests. Each line is today's (after Tasks 1 to 5). Then `rg -n -i -e kanban -e files_backend -e board_wire -e REAL_KANBAN -e cards_of -e board_rows engine/tests` shows nothing but `tests/test_no_card_write.py`'s pieces; a hit this step does not name: apply the rule "A test" and name it in the deviation line.
   - `tests/conftest.py`: delete `REAL_KANBAN` (line 16) and the fixture `board_wire` (lines 60 to 72). `NO_SWEEP`'s one entry (`tests.test_outside_push`, whose reason is a board call) goes; run `tests/test_outside_push.py`: when it passes, delete `NO_SWEEP` and its branch in `state_problems` (keep the `else` body as the only path); when it fails, keep the entry with a reason that names what fails. In `NO_LOOK` delete each entry whose reason is a board or `kanban` call (all but the three of `tests/test_cleanup.py`, whose reasons are a request with no id and an unreadable run.json), and the three entries that name no test (`rg -n 'def <name>' engine/tests` finds none): `test_stop_the_pipeline_blocks_the_card_and_ends_the_run`, `test_session_end_without_a_pr_blocks_the_run_card_once_and_clear_does_nothing` and `test_crash_restart_a_saved_event_survives_a_kanban_outage`. Run the files of the deleted entries (`tests/test_pipeline_loop.py`, `tests/test_outside_push.py`, `tests/test_decisions.py`, `tests/test_runs.py`, `tests/test_revision_retry.py`): an entry whose test now fails comes back with a reason that names what fails. The message of `state_problems` "fix the test's board setup" says "fix the test's records".
   - `tests/test_standalone_e2e.py`, `tests/test_track_walk.py`, `tests/test_track_sweep.py` (the users of `board_wire`): each drops the parameter `board_wire` and the line `monkeypatch.setattr(core, "kanban", board_wire)` (lines 24, 100 and 35). `tests/test_standalone_e2e.py` also loses the import of line 17, lines 49 and 50 (`[rec] = files_backend.cards(...)` and its assert) and line 60. `tests/test_track_sweep.py`: `card_on_board(name="x")` becomes `def card_on_board(name="x"): return runs.new_id()` with the docstring "An id of the shape the engine draws." (its callers stay).
   - The fixture `board` of `tests/test_runs.py`: from the line `assert argv[:4] == ["hermes", "kanban", "--board", "muster"], argv` to the line `return ""` of the `archive` branch (lines 81 to 98) becomes the one line `raise AssertionError(argv)  # git, gh and herdr only`; the keys `cards`, `keys`, `created_at`, `kinds`, `comments` and `bodies` of `state` go, and with them the patch of `files_backend.cards`, `board_rows`, the helper `calls` (line 137) and the import of `files_backend`. Its `new_id` draws `f"t_wait{len(state['made']) + 1}"`. The docstring: "git, gh and herdr as the run sees them; the run ids come from its runs.new_id (made)." `run1` loses line 118. Line 1: the module docstring says "saved events" for "saved kanban events". `test_standalone_a_logged_out_run_shows_under_blocked_in_decisions_list` (line 1144): `card = runs.new_id()` in place of the create, its last line and its import of `files_backend` go, and the comment of its first assert says "loads the config". Lines 1514 and 1521: delete `[c for c in board["calls"] if c[:2] == ["hermes", "kanban"]] == [] and ` (1514), and the whole line (1521). Every line of the file that sets or reads `board["cards"]`, `board["keys"]`, `board["comments"]`, `board["kinds"]` or `board["bodies"]` goes (each one is a seed or an assert of the deleted fake; the test asserts its subject on its other lines), and `calls(board, ...)` asserts go.
   - The fixture `board` of `tests/test_events.py`: the same (lines 33 to 55: the `show`, `create` and `archive` branches become `raise AssertionError(argv)` after the `git` branch; the keys `cards`, `keys`, `comments` and `bodies` go; its docstring: "git as the run sees it."). The helper `verbs` (line 89) and each assert on it go, and every line that sets or reads `board["cards"]`, `board["comments"]` or `board["calls"]` for a `hermes` argv goes.
   - `tests/test_cleanup.py`: the `hermes kanban` branch of `World.handle` (lines 214 to 229) goes, with `self.cards` and `self.keys` and every line that sets or reads `world.cards` (`rg -n 'world.cards|self.cards|self.keys' engine/tests/test_cleanup.py engine/tests/test_cleanup_orca.py`; today lines 1670 and 1784). Line 821 (`assert not any(c[:2] == ["hermes", "kanban"] ...)`) goes; the comment of line 1705 says "no multiplexer listing or PR lookup". `tests/test_cleanup_orca.py` line 13: "test_cleanup's World (git, gh api, run t_1's run.json) ...".
   - `tests/stored.py`: delete `cards_of`.
   - `tests/test_archive.py`: the helpers `card` and `status` go; `role_run` takes its id from `runs.new_id()`; `test_an_agent_pane_cannot_archive` keeps `states.stored(run)["name"] == "working"` and loses `and status(run) == "ready"`; `test_a_second_archive_touches_nothing` loses line 117 (the patch of `core.kanban`); `test_a_flush_does_not_read_the_run_card` is deleted (no card exists to read: the flush's read of a hand archive is `states.carry`, whose tests are in `tests/test_standing.py`). Its autouse fixture named `files_backend` (line 19) is renamed `loaded_config`, and so is the one in `tests/test_fail_forever_walk.py` (line 73; its docstring "Standalone muster: no chat channel. Autouse, so it is on before any run is launched.").
   - `tests/test_inbox.py`: the helper `card(key, status="ready")` becomes `return {"id": runs.new_id()}` with the docstring "An id for a test's run: no card is written." (its callers stay); `left` is deleted with its two calls (lines 451 and 455). Delete `test_a_foreign_run_card_file_is_skipped` (line 246: its subject is a card file), `test_card_shows_a_card` (line 277: `muster card show` is gone), `test_card_refuses_every_other_verb_and_writes_nothing` (line 283: `test_muster_card_is_only_another_name_of_muster_archive` of step 1 holds that every other verb is refused) and `test_a_blocked_card_on_the_board_is_no_row` (line 531: no card exists). `test_a_design_needed_record_is_listed_until_a_run_takes_its_card` loses only line 219 (`files_backend.call(...)`); `test_the_review_effect_records_the_review_that_is_due` loses only line 496 (`files_backend.cards(...) == []`); their other asserts stay. `test_a_blocked_run_is_one_row_from_its_record` loses `left(made, ...)`, `other = card("plain")` and `left(other, ...)`; its row assert stays. The import of `files_backend` goes.
   - `tests/test_status.py`: the helper `card` (line 38) goes with each of its calls (lines 54, 60, 159, 178, 182, 213, 227, 284, 290, 293, 313, 316, 389, 541), `pipeline_run` loses its parameter `card_too` (and its caller at line 311 the argument), and the import of `files_backend` goes. `test_a_run_is_listed_by_its_stored_state_not_its_card` keeps its asserts.
   - `tests/test_states.py`: the helper `notices` (line 351) goes with each assert on it; line 487 (`core.kanban("archive", cid)` in `gone`) goes; `test_sweep_reads_no_board` (line 515) is deleted (the guard holds that nothing reads a board). `tests/test_activation.py`: lines 58 and 59 (the assert on `files_backend.cards`) go; line 86's `card(...)` is the helper of `tests/test_inbox.py` and stays. `tests/test_quiet_run.py`: line 148 goes, and the comment of line 144 goes. `tests/test_stored_state.py` line 182: `assert adhoc.recover(card) == 0`.
   - `tests/test_moves_pipeline.py`: `test_set_blocked_writes_no_card` (Task 1's test, renamed in Task 4) is deleted: its only subject is a call of `core.kanban`, which the guard of step 1 now holds.
   - `tests/test_release_decisions.py` lines 320 and 326: `"hermes kanban show: exit 1"` becomes `"gh pr view: exit 1"` in both. `tests/test_state_walk.py` line 696: `"kanban create failed"` names the command that the fake makes fail now (read the test).
   - `tests/golden/review-lenses.md` line 5 (a fixture whose lens names alone the tests read: `tests/test_pipeline_text.py` line 77, `tests/test_pipeline_branch.py` line 38; `git grep 'private Hermes names only'` finds no other copy): "Hermes surfaces, hermes kanban, herdr/orca CLI, gh, stdlib before own code" becomes "herdr/orca CLI, gh, stdlib before own code", and "(the files backend and the decisions CLI are the approved exceptions; p1 = they drift from the kanban contract test)" becomes "(the decisions CLI is the approved exception)".
   - `tests/test_standalone.py` line 12 (`assert config.settings["board"] == config.DEFAULTS["board"]`) goes: the setting is gone, and `tests/test_config.py` holds what an old `config.toml` with it does.
   - `tests/test_cli.py` keeps its row `"card": "inbox.card_cmd"`.
8. `scripts/publish.test.sh` (line 16) writes `engine/muster/files_backend.py` as a file of its scratch repository: write `engine/muster/runs.py` there in its place, and run `bash scripts/publish.test.sh`.
9. `rg -n -i -e kanban -e files_backend engine/muster engine/tests scripts --glob '!scripts/renames/**'` shows nothing (the guard holds its words in pieces), and `rg -n -F 'settings["board"]' engine` shows nothing.

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash scripts/test-engine.sh tests/test_no_card_write.py tests/test_no_card_read.py tests/test_config.py tests/test_standalone.py tests/test_runs.py tests/test_events.py tests/test_cleanup.py tests/test_cleanup_orca.py tests/test_archive.py tests/test_inbox.py tests/test_status.py tests/test_states.py tests/test_activation.py tests/test_quiet_run.py tests/test_stored_state.py tests/test_core.py tests/test_track_sweep.py tests/test_track_walk.py tests/test_standalone_e2e.py tests/test_decisions.py tests/test_review_end.py tests/test_release_decisions.py tests/test_pipeline_text.py tests/test_pipeline_branch.py tests/test_outside_push.py tests/test_moves_pipeline.py tests/test_fail_forever_walk.py tests/test_cli.py -q && (cd engine && uv run ruff check muster tests) && bash scripts/publish.test.sh && ! rg -n -i -e kanban -e files_backend engine/muster engine/tests`

## Task 7
**The words card, board and backend retire**

**Exists because:** after Tasks 1 to 6 there is no board, no card and no backend, but `GLOSSARY.md` still defines Card, Run card, Review card, Wait card, Notice card, Backend and Board, and the manual, the coordinator skill, the agents' files, the prompts and the comments of the engine still speak of them. The design (point 9): "the glossary (`card`, `run card`, `review card`, `wait card`, `notice card`, `board`, `backend` retired in `hooks/glossary.test.sh`), `AGENTS.md`, `engine/AGENTS.md`, `docs/muster/` and the skills".

**Model:** sonnet

**Files:** `GLOSSARY.md`, `hooks/glossary.test.sh`, `docs/muster/reference.md`, `docs/muster/architecture.md`, `docs/muster/setup.md`, `docs/surfaces.md`, `engine/skills/coordinate/SKILL.md` and its copy `skills/coordinate/SKILL.md`, `engine/README.md`, `engine/AGENTS.md`, `AGENTS.md`, `README.md`, `engine/prompts/README.md`, `home/AGENTS.md`, `herdr/mods/forge/model.js` (one comment), `herdr/mods/forge/model.test.js` (one test name), `herdr/mods/forge/engine-answer.test.js` and `herdr/mods/forge/main.js` (comments and one test name), `home/fake.js` (one comment), the comments, docstrings and printed lines of `engine/muster/` named in step 5, and the comments, docstrings and test names of `engine/tests/` named in step 5.

**Interfaces:** none in code. No key of `muster status --json` or `muster decisions list --json` changes, no printed line that a test pins changes unless the test changes with it, and the identifier `card` for a run id stays (`card`, `run_card`, `"card"`, `muster-card.json`, `muster-card.nonce`, `cards-carried`, `muster card archive`, `release.py`'s `cards`). The help of the commands keeps its metavars (`card` for `archive`, `recover` and `reply`, `run-card` for `recommend`): no test pins them, and the manual and the skill write `<run>` for that argument, as the reference's row of `muster archive <run>` does today. The test fixture `board` and the word board in `engine/tests/` stay: their rename is a later pull request (see "Not in this plan").

Read `herdr/mods/forge/AGENTS.md` before a change under `herdr/mods/forge/` and `home/AGENTS.md` before one under `home/`.

**Rules for this task (the same in every task of this plan):**

- You work in the worktree root. Code paths in this plan are relative to `engine/` unless they start with another folder. Change nothing outside the files this task names, except a test or a caller that stops working because of a change this task names.
- The rule of this part: the engine makes the run id (`runs.new_id()`, Task 1), and after Task 6 no code creates, shows or archives a card. The only reads of a card that stay are the one-time carries, which read the file an older muster left at `<data dir>/cards/<folder>/<id>.json` through `muster/carries.py` (made in Task 2, filled in Task 5). Until Task 6 deletes them, `core.kanban`, `muster/files_backend.py`, the other verbs of `muster card` and the test fixture `board_wire` stay; a task changes them only where it says so.
- Runs are live at the change. Old records hold ids that a card gave. Every id is `t_` and 8 hex characters, and `runs.new_id()` draws the same shape. Old card files stay on disk. A run.json may have no `"carried"` (a Sandboxed run not carried yet, and every Full access run and record of the old builder made before Task 2). A saved move may name the effect `set_card` in `state.next.effects`, in `state.next.done` or in a problem's `redo.effect`. An intake record's folder may be named by an old card id. `<git dir>/muster-card.json` and `<git dir>/muster-card.nonce` keep their names (an installed `hooks/track.sh` reads the first). New code meets each of them and never raises on it.
- No row of `states.STATES` or `states.MOVES` is added, removed or renamed. An effect keeps its name, except `set_card`: Task 4 renames it `set_blocked` and keeps the old name as an alias.
- No new record, state machine, process or setting. The run.json key `"carried"` exists already (a Sandboxed run's); Task 2 writes it on a Full access run and on a record of the old builder too. If a step seems to need anything else, stop and report.
- A test. An assert on a card (a fake's `board["cards"]`, `board["keys"]`, `board["created_at"]`, a `["hermes", "kanban", ...]` argv in a fake's calls, `cards.status(...)`, `launcher.card_status(...)`, or a real card's file) moves to the record that holds the same fact now: the stored state (`states.standing(card)`, `states.stored(card)["name"]`), run.json (`runs.load(card)["retired"]`, `["carried"]`, `["blocked"]`), the intake record (`core.intake_dir() / <id> / <name>.json`), or the row of `muster status --json` (`status.snapshot()`). It goes when the test already asserts that record. A test whose only subject is a card command that this task deletes is deleted. Never delete a test whose behaviour stays without moving its assert. In the deviation line name each deleted test, and give the count for each test file.
- A fake that answered `hermes kanban create` to give a run its id gets the id from a patched `runs.new_id` instead (Task 1 gives the fixture `board` of `tests/test_runs.py` one). Keep the ids the tests assert (`t_wait1`, `t_abc123` and the others).
- After you delete or rename a name, run `rg -n -F '<name>' engine/muster engine/tests`. A caller that this task does not tell you how to change: stop and report it. After each deletion, also list each function under `muster/` that only tests still call (`rg -n -F '<name>(' engine/muster` shows only its definition) and delete it with its tests, or report it when this plan keeps it. Delete each import that a deletion leaves unused, at the top of a file and inside a function (`from . import ...`): ruff names it (F401).
- Text. For each line you change, correct the words of its comment, docstring or printed line that speak of a card, a board or a key on a board; a printed line that a test pins changes with that test. Use the words of `GLOSSARY.md`. The identifier `card` for a run id (parameters, the key `"card"` of run.json, requests, intake records and status) stays. Task 7 corrects the remaining texts. The test fixture `board` (of `tests/test_runs.py` and `tests/test_events.py`) and the word board in `engine/tests/` keep their names: their rename is a later pull request.
- Tests. A test that fakes a run writes its record with `engine/tests/stored.py`. Engine tests run from the worktree root with `bash scripts/test-engine.sh [pytest arguments]` (never `pytest` from the repository root, and the script takes no `-n`). Run the files of the Verify line while you work. Run the whole suite, `bash scripts/test-engine.sh -q`, once before you commit: a test file that this task does not name can fail. Lint: `cd engine && uv run ruff check muster tests` must pass.
- `engine/tests/conftest.py` has the autouse fixture `state_problems`. After each engine entry it looks at each run. A test that it fails is a finding: fix the test's records or the engine step, never the look.
- Commit when the Verify command passes. No AI attribution in the commit message. Changed text files must pass `bash hooks/glossary.test.sh <path>`. After the task's commit, add one line to the design file's `## Deviations` section under the heading `### Pull request 3, part 3` (make the heading when it is missing, after `### Pull request 3, part 2`), in the form of the lines above it: `- T<n> commit <sha> — deviation: <what differs from the plan, or none> — not fixed: <issue ids or none>`, and commit it as `docs: deviations of task <n>`.

**Steps:**

1. `GLOSSARY.md`. Delete the entries **Card**, **Run card**, **Review card**, **Wait card**, **Notice card**, **Backend** and **Board**. Their words go on the `_Avoid_` line of the entry that replaces each:
   - **Run**: `_Avoid_: hand off, hand-off, handed-off work, card, run card, ledger card`
   - **Request**: `_Avoid_: decision, card, Release card, review card`
   - **Wait**: add the line `_Avoid_: wait card`
   - **Run problem**: add the line `_Avoid_: notice card`
   - a new entry, where **Backend** was:

```markdown
**Data dir**:
The folder `<home>/data` where the engine keeps its records, one file each: the runs (`runs/<id>/run.json`), the requests and the intake records. The engine makes each run's id.
_Avoid_: backend, files backend, board, kanban, store, activity store, ledger
```

   **Effect** (line 29): "One write a move makes outside the stored state, such as a request or the run's block; each is checked (safe to run twice) or once." The lines of the run states launching, launch-failed and gone already name the run and no card ("the run's record exists ...", "the run is blocked", "the run ended for good: a person archived it, or cleanup did"): read them and leave them. `rg -n -i -e card -e board -e backend -e kanban GLOSSARY.md` then finds only `_Avoid_` lines.
2. `hooks/glossary.test.sh`. Append to `RETIRED` (before its closing parenthesis), one quoted expression each:

```bash
  'kanban' 'files[ _-]backend' '(run|review|wait|notice|issue|activate|warning|cue) cards?([^a-z]|$)'
  '(on|from|of) (the|muster.s) board|board of cards|the board.s|cards/<board>'
```

   and to `SCOPED` three entries (one quoted string each, after the `ledger` entry):

```bash
  'docs/muster skills/coordinate engine/skills engine/prompts engine/README.md engine/AGENTS.md AGENTS.md::^([^`]*`[^`]*`)*[^`]*(^|[^a-z_$"/.`-])cards?([^a-z_"/.-]|$)'
  'docs/muster skills/coordinate engine/skills engine/prompts engine/README.md engine/AGENTS.md AGENTS.md::^([^`]*`[^`]*`)*[^`]*(^|[^a-z_$"/.`-])backends?([^a-z_"/.-]|$)'
  'engine/muster engine/prompts engine/skills engine/README.md engine/AGENTS.md docs/muster docs/surfaces.md skills/coordinate AGENTS.md README.md::(^|[^a-z_"])boards?([^a-z_"]|$)'
```

   What they mean. The bare words card and backend are retired where a person reads (the manual, the skill, the prompts, the engine's README and the agents' files), but not inside code in backticks: the first part of each expression counts the backticks before the word on its line, so the word matches only after an even count (outside code), and the backtick in the lead class lets a one-word code span (`card` in backticks) pass too. A key or a name whose word touches `_`, `-`, `.`, `/`, `"` or `$` passes (`run_card`, `"card"`, `muster-card.json`, `run-card`, the `$card` of a prompt). A line inside a fenced code block has no backticks, so a bare `<card>` there is a hit: step 4 writes `<run>`. The bare word board is retired in the engine's code, prompts, skills, README and agents' file, in the manual, `docs/surfaces.md`, the skill and the two root files; a quoted `"board"` passes (the key `config.load_file` reads past, Task 6). It is not retired under `engine/tests/`, where the fixture `board` keeps its name until a later pull request, nor elsewhere, where it has other meanings (an issue named "Board follows focus" in `herdr/mods/forge/model.test.js`). The show tool's card (`show/`, the forge-show skill, OpenMausBot) and Home's `backend` variable (`herdr/mods/forge/`, `home/`) are other meanings: no expression reaches them. A `SCOPED` entry is checked on its own paths whatever paths the script is given (read the loop). Add one line to the header comment of the script: "card, backend and board are retired only where they meant the board of cards; a word in backticks or quotes passes."
3. Prove the expressions on the tree before the texts change: `bash hooks/glossary.test.sh` lists every hit. Each hit is one of: a line of steps 4 and 5 (correct it there), or a false hit. A false hit means the expression is wrong: narrow it in the script and say how in the deviation line; never add a path to `SKIP` for it. A hit on a line that steps 4 and 5 do not name is corrected by the rule of step 5, and named in the deviation line.
4. The texts. In each, write what holds the fact now; for each sentence, read where the code keeps the fact before you write it (`docs/learnings.md`, #564: "for each fact a deleted text told, read where the code keeps it and what the row prints"). The lines are today's; a line Task 6 already changed is done.
   - `docs/muster/reference.md`: line 5 "cards, recovery" becomes "run ids, recovery"; line 13 `[Cards](#cards)` becomes `[Run ids](#run-ids)` (and the heading of line 384 "## Cards" becomes "## Run ids"; `rg -n 'reference.md#cards' docs engine skills herdr home`: correct each link); line 27, the row of `muster archive <run>`: it ends a Sandboxed run (gone, its sessions close, its wait and its open requests end), a Full access run and a record of the old builder (run.json `"retired"`), and the intake records of an id that is no run; an id with none of these fails; `muster card archive <id>` is another name, which an installed Home sends; line 31 `muster recommend <run card>` becomes `muster recommend <run>`; line 32 "prints its card" becomes "prints its id"; line 36 ("To read any card: `muster card show <card> --json`.") goes; line 45 "Each approving label event makes one run card" becomes "Each approving label event gets one id, which the intake records of that event keep"; line 54 "on the issue's own card" becomes "with the issue's own id"; line 66 "the card key" becomes "the intake records of the label event"; line 67 "an issue whose card already has" becomes "an issue whose label event's id already has"; line 75 "its card is archived and the record removed" becomes "the record is removed"; line 95 "naming the card, branch and base" becomes "naming the run's id, branch and base"; lines 170 to 172: "The run takes the issue's open "design needed" record when there is one (it is not open once its run ended or is gone; a record that no run took is open while its file exists); the launch is refused if that record already has a run, or if another run that is not gone holds the branch."; line 188 "before any card exists" becomes "before the run's id is drawn"; line 232 `"carried"`: "true once the old card file an older muster left for the run has been read into the stored state (a run made since has it from the start)"; line 249 "No card tracks it" becomes "No run tracks it"; line 270 "as a request on the run's card" becomes "as a request of the run"; line 315 "with its own card and worktree" becomes "with its own id and worktree"; line 353: the sentence "No Activate card is written." goes; line 386, the section under "## Run ids": the engine draws each run's id, `t_` and 8 hex characters (`runs.new_id`), under `runs/launch.lock` for a launch and a Full access run and under the tick lock for a label event; an older muster's card files stay under `<data dir>/cards/`, are read once by the carries (`muster/carries.py`), and are written by nothing; no card tells or asks anyone; what waits on a person is a row in `muster status --json` or `muster decisions list --json` (keep the sentence's ending and the list after it); line 435 "is moved to gone and its card is archived" becomes "is moved to gone"; line 467 "**Writes** a card for each run (its id)," becomes "**Writes** a run record for each run (its id drawn by the engine),"; line 487 becomes "- `muster card archive <id>` is another name of `muster archive <id>`, which an installed Home sends; there is no other `muster card` verb."; lines 494, 496 and 497, in the fenced JSON: each `"<card>"` becomes `"<run>"`; line 504 "on the issue's card, `run_card`" becomes "on the issue's record, `run_card`"; line 517 "changes no card or request" becomes "changes no request"; line 518, the key `backend`: `"backend": "files"` is a fixed key kept for older surfaces; line 521 "its git dir's card mark names this run's card" becomes "its git dir's mark names this run's id".
   - `docs/muster/architecture.md`: line 10 "It then creates one card for that event (`intake.intake`)" becomes "It then draws one id for that event, which the event's intake records keep (`intake.intake`, `intake.event_record`)"; line 11 "That creates a card keyed `run:<repo>:<branch>` (`adhoc.launch_run`)" becomes "The engine draws the run's id under `runs/launch.lock` (`adhoc.launch_run`, `runs.new_id`)"; line 52 ", and through the board" goes; line 60, the row of `core`: `kanban()` goes; line 61, the row of `cards` becomes the row of `carries`: "The one-time reads of the card files an older muster left: `carry` (into the runs' records), `left` and `all_left`"; line 63, the row of `intake`: "the card" becomes "the id of a label event"; line 78 (the row of `files_backend`) goes; line 84 "and cards waiting for checks" becomes "and pull requests waiting for checks" (read `release.merges` first); line 91: "`core.kanban()` calls `files_backend.py`, settings" becomes "settings"; line 97, the data paths row of the `board` setting, becomes `| `<data dir>/cards/<folder>/` | `carries` | The card files an older muster left: read once by the carries, written by nothing |`; line 100 "A run worktree's link to its card" becomes "A run worktree's link to its run"; line 110 "routes the card. A card with `run.json` ... A card with no run record is refused." becomes "routes the id. An id with `run.json` ... An id with no run record is refused."
   - `docs/muster/setup.md`: line 120 "Both refuse these roles before any card" becomes "before the run's id"; line 126 "the start is refused before any card when there is none" becomes "before the run's id when there is none"; line 127 "archive the run's card and launch again" becomes "archive the run (`muster archive <run>`) and launch again"; line 420 "the brief and card say the bot approved them, not you." becomes "the brief says the bot approved them, not you." when the brief says so (read `intake.start_bug_run` and `pipeline.BUG_FROM_ISSUE`); when it does not, the sentence says "These runs are briefed as bugs." only, and the deviation line says so.
   - `docs/surfaces.md`: line 14 "ties the run to that issue's card" becomes "ties the run to that issue's record"; lines 43 to 44 "`reviews` and `blocked` are read from the board's files, which `status` does not write (`engine/muster/status.py`, `cards()`)" becomes "`reviews` and `blocked` are read from the run records, the requests and the intake records (`engine/muster/inbox.py`)"; line 46 "opens a "design needed" card" becomes "opens a "design needed" record"; line 53 "renamed the field that names the run card" becomes "renamed the field that names the run".
   - `engine/skills/coordinate/SKILL.md`: line 82 "The run takes the issue's card" becomes "The run takes the issue's record (its id)"; line 199: "No card tells or asks anyone. The engine makes each run's id, and nothing about a run is on a card." (the sentence after it stays); line 220 `muster recover <run card id>` becomes `muster recover <run>`; line 263, in the fenced command, `<run card id>` becomes `<run>`; line 268 "The run card id is the row's `run_card`." becomes "`<run>` is the row's `run_card`.". Then `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
   - `engine/README.md`: line 42 "(its id comes from a card on Muster's board)" becomes "(the engine makes its id)"; line 74 "tells you the run's card id" becomes "tells you the run's id"; line 85 "No card tracks it" becomes "No run tracks it"; line 149 "cards, recovery" becomes "run ids, recovery".
   - `engine/AGENTS.md` line 11: "`muster/carries.py` reads the card files an older muster left, once; there is no board. `muster/inbox.py` lists and answers requests; it exists by decision `docs/decisions/2026-11-21-standalone-muster.md`."
   - `AGENTS.md` line 7: "runs, a files backend, decisions" becomes "runs and their records under the data dir, decisions"; `README.md` line 69: the same words.
   - `engine/prompts/README.md` line 43: "card titles and bodies" becomes "request titles and bodies".
   - `home/AGENTS.md` line 14: "a Full access run's card id" becomes "a Full access run's id".
   - The forge side: `herdr/mods/forge/model.js` line 171 (the comment "`muster` is the files backend: the one engine" becomes "`files` is the one value `muster status --json` gives `backend`"), `model.test.js` line 1119 (the test name: "archivable: only a blocked run with nothing asked and no release pending; the archive argv names its id"), `engine-answer.test.js` lines 29 and 106 ("an open request on the run card" becomes "an open request of the run"), `main.js` line 366 ("the question or review card" becomes "the question or review request"), `home/fake.js` line 28 ("card c1", "card c2" become "run c1", "run c2", and "the engine's files backend answering" becomes "the engine answering"). Run `node --test herdr/mods/forge/*.test.js home/*.test.js` (test names changed).
5. The code's own words. A comment, docstring, test name or printed line that speaks of a card as a thing on a board, of a run card, review card, wait card, notice card or Activate card, says what it means now (the run, its id, its record, a request, a wait, a run problem, an old card file). A printed line that a test pins changes with the test. The names of the Interfaces line stay. Today's lines (one that an earlier task deleted or rewrote is done):
   - `engine/muster/`: `adhoc.py` lines 1 ("gets a run card before it launches" becomes "gets its id before it launches") and 8 ("the run card (key run:<repo>:<branch>), then" becomes "its id (runs.new_id, under runs/launch.lock), then"); `decisions.py` lines 205, 212 and 243 ("run card" becomes "run"), 1025 ("an issue run reads the board" becomes "an issue run reads GitHub"); `effects.py` line 88 ("the fields of the old review card" becomes "the fields of an old review"); `inbox.py` line 175, the printed "Next:" line: `<run card>` becomes `<run>` (no test pins it: `rg -n -F 'recommend <run' engine/tests`); `intake.py` line 375 ("an issue card may have an outbox there" becomes "an intake record's id may have an outbox there"); `progress.py` line 165 ("the run card reads" becomes "the run reads"); `states.py` lines 224 ("Every run card ->" becomes "Every run ->") and 322 ("what the run card's status answered" becomes "what the old card's status answered").
   - `engine/tests/`: `test_activation.py` line 86 ("an older muster's Activate card" becomes "an older muster's card for an activation"); `test_blocked_revision.py` line 24; `test_cards.py` line 88 ("run card id" becomes "run id"); `test_cleanup.py` line 298; `test_core.py` line 1 ("one run card on the muster board" becomes "one run id"); `test_fail_forever_walk.py` lines 4 ("files backend" becomes "the data dir"), 29, 308 and 315; `test_kinds_live.py` line 3; `test_no_card_read.py` lines 1 and 105; `test_release_decisions.py` line 411; `test_revision_retry.py` lines 48 ("the board's agent" becomes "the run's agent"), 170 and 229; `test_role_runs.py` line 214 ("the board's state" becomes "the fake's state"); `test_runs.py` lines 343 and 794; `test_standing.py` line 1; `test_state_walk.py` lines 274 and 640; `test_track.py` lines 24 ("hermes are the board's" becomes "hermes are the fake's") and 124 ("the board's settings stay" becomes "the loaded settings stay"); `test_track_merge.py` line 98 (`"review card"` becomes `"review"`); "run card" becomes "run" in the others. Test names that say a retired phrase with underscores say what they test now: `test_track_merge.py` line 93 `test_a_moved_head_supersedes_without_a_review_card` becomes `..._without_a_review_request`, `test_carry_cards.py`'s `test_the_newest_live_review_card_becomes_the_review_that_is_due` becomes `test_the_newest_live_old_review_becomes_the_review_that_is_due`, and `test_inbox.py` line 256 `test_a_revised_review_card_is_a_review_until_its_head_has_a_request` becomes `test_a_revised_run_is_a_review_until_its_head_has_a_request`.
   - Then `bash hooks/glossary.test.sh engine` shows nothing.
6. `bash hooks/glossary.test.sh` passes on the whole tree, and `bash hooks/standards.test.sh` passes (the copy of the skill).

The whole suite once before the commit: `bash scripts/test-engine.sh -q`.

**Verify:** `bash hooks/glossary.test.sh && bash hooks/standards.test.sh && bash scripts/test-engine.sh tests/test_surfaces_doc.py tests/test_prompts.py tests/test_no_card_write.py tests/test_track_merge.py tests/test_carry_cards.py tests/test_inbox.py tests/test_activation.py -q && node --test herdr/mods/forge/*.test.js home/*.test.js && (cd engine && uv run ruff check muster tests)`

## Not in this plan

- **The identifier `card` and `run_card`.** The run id keeps the name `card` (parameters, the key `"card"` of run.json, requests, intake records and `muster status --json`), and requests keep `run_card`. `release.py` keeps its persisted lists `rec["deploy"]["cards"]` and `rec["changes"][i]["card"]` (a rename needs a read of the old name). An issue is filed for the rename; this plan changes no such name.
- **The file names `muster-card.json`, `muster-card.nonce` and `cards-carried`.** An installed `hooks/track.sh` reads the first; the others are on disk in live data dirs.
- **The old folder `<data dir>/cards/`.** It stays on disk; the design cuts its deletion ("Nothing reads them"). Only `muster/carries.py` reads it.
- **The alias `muster card archive <id>`.** It stays until both Homes are released with `muster archive` (design point 7); its removal is a later change.
- **The key `backend`** of `muster status --json` (`"backend": "files"`), and every other key: `"api"` stays 3.
- **Issues #563, #565 and #566.** Not touched.
- **The test fixture `board` and the word in `engine/tests/`.** Its own pull request follows this one: the fixture of `tests/test_runs.py` and of `tests/test_events.py`, and every test that names it, keep the name `board` here, and the glossary's expression for the bare word board does not cover `engine/tests/` (Task 7).
- **A carry for an intake record whose old card was archived by hand.** Such a record's row showed before this plan too (part 2 stopped reading the issue card's status in the rows); `muster archive <id>` ends it.
- **A rename of `effects` other than `set_card`**, and of the move args. `review_card` keeps its name (only its two dead parameters go).
- **No new record, state machine, process or setting, and no row of `STATES` or `MOVES` changes.** One key that exists already (`"carried"`) is written on a Full access run and on a record of the old builder.
- **No learnings entry and nothing new in point 9 of the design,** unless a task finds a lesson; then it goes in the deviation line and the review adds it.
