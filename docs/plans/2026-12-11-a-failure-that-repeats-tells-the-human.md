# A failure that repeats tells the human: plan

Goal: an outside command that keeps failing (gh, a worktree removal, a send to a gone agent, the state check's orphan and open-agent notices) backs off and shows one row in the top-level `problems` list of `muster status --json`, which clears itself when the cause goes.

**Design:** `docs/decisions/2026-12-11-a-failure-that-repeats-tells-the-human.md`

Branch: `feat/a-failure-that-repeats-tells-the-human`

Whole-feature verify: `bash scripts/test-engine.sh` (the whole engine suite; it runs pytest inside `engine/`; never run pytest from the repository root). Lint: `cd engine && uv run ruff check muster tests`.

Followed: `states.problem` / `states.clear` / `TRIES` / `PROBLEMS` in `engine/muster/states.py` (PRs #482, #491); the tests in `engine/tests/test_move.py` and `engine/tests/test_moves_hooks.py` (they read `runs.load(card)["problems"]`); the walk `engine/tests/test_fail_forever_walk.py`; decisions `docs/decisions/2026-12-07-one-run-state.md`, `docs/decisions/2026-12-10-one-stored-run-state.md`, `docs/decisions/2026-12-04-notice-cards.md`. Engine rules: `engine/AGENTS.md`.

All paths below are relative to the repository root. Tests live in `engine/tests/` and are run with `bash scripts/test-engine.sh tests/<file>.py` (paths relative to `engine/`).

## Task 1

**One rule: count, back off, tell, clear (states.py)**

**Exists because:** every later task calls these three functions; without one shared rule each place would invent its own count.

**Model:** sonnet

**Files:** `engine/muster/states.py`, `engine/muster/runs.py` (only `OWNED`), new `engine/tests/test_tries.py`.

**Interfaces** given to later tasks (all in `muster.states`):

- `BACKOFF = 3600` beside `TRIES = 5`. Change the `TRIES` comment to: `# failed tries of one outside command (or of a move) before the human is told and the command backs off`.
- `PROBLEMS` gains `"orphan"` and `"open-agent"` (Task 5 uses them).
- `failed(card, what, error, todo, tries=TRIES)`: one failed try of the outside command named `what` (a short fixed string, such as `"gh tick"`; the five used are `"gh plan link"`, `"gh tick"`, `"gh ready"`, `"gh unfixed comment"`, `"worktree remove"`). Under `lock(card)`: adds 1 to `tries[what]["n"]`, sets `tries[what]["at"] = time.time()` and `tries[what]["limit"] = tries`. When `n >= tries`, the row text is exactly `f"{what} keeps failing: {line}; {todo}"`, where `line` is the last non-empty line of `str(error)` cut to 200 characters (no count in it, so the same failure keeps one row). If a `failing` row holding `what` exists with a different text (the error changed), call `clear(card, "failing", what)` first, then `problem(card, "failing", text)`: one row per `what`, never a pile. Never raises: the whole body is in `try/except Exception` that calls `core.log("states", ...)`, as `problem` does.
- `due(card, what)`: True unless `tries[what]["n"] >= tries[what]["limit"]` and `time.time() - tries[what]["at"] < BACKOFF`. Reads `record(card)` with no lock and never makes a folder (`record` reads files only). Returns True on any exception.
- `worked(card, what)`: first reads `record(card)` with no lock; when `what` is not in its `tries` and no `failing` problem holds `what`, it returns at once (no lock, no folder made: it runs on every success of a gh write and of a removal). Otherwise, under `lock(card)`, drops `tries[what]` (`save_record(card, "tries", ...)`) and calls `clear(card, "failing", what)`. Never raises: `try/except Exception` with `core.log` (a busy lock must not turn a gh write that worked into an error).
- `lock(card)` is `launcher.launch_lock`, which is re-entrant in one thread (`engine/muster/launcher.py` line 155), so `failed` may hold it and call `problem`, which takes it again.
- In `finish` (`states.py` ~line 616), change `clear(card, "failing")` to `clear(card, "failing", "move ")`: a move that works clears only move rows (their text starts `move <n> to`), never a `gh ...` or `worktree remove` row.
- `problem(card, kind, text, redo=None, key=None)`: new `key` parameter. The notice card is posted with `key or f"problem:{kind}:{text}"` as its idempotency key, and the problem record keeps `"key": key` when given. `clear` removes from `told()` the record's own `key` when it has one, else `f"problem:{kind}:{text}"`.

Where the records live (`tries` and `problems`):

- A card with `runs/<card>/run.json`: in `run.json`, written only through `runs.save_key` under `lock(card)`. Add `"tries"` to `runs.OWNED` (`engine/muster/runs.py` line 66).
- A card with no `run.json`: in `runs/<card>/problems.json`, a JSON object `{"problems": [...], "tries": {...}}` written with `core.save_json` under the same `lock(card)`. Write helpers in `states.py`:

```python
def extra_path(card):
    from . import runs  # lazy: see told_path

    return runs.run_dir(card) / "problems.json"


def record(card):
    """run.json, or problems.json for a card with no run.json ({} when it has neither). Caller holds lock(card)."""
    from . import runs  # lazy: see told_path

    if (runs.run_dir(card) / "run.json").is_file():
        return runs.load(card)
    try:
        got = json.loads(extra_path(card).read_text())
    except (OSError, ValueError):  # missing or unreadable: one bad file must not fail a flush
        return {}
    return got if isinstance(got, dict) else {}


def save_record(card, key, value):
    """Write one of muster.states' keys where record() read it. problems.json is removed once it holds nothing."""
    from . import core, runs  # lazy: see told_path

    if (runs.run_dir(card) / "run.json").is_file():
        runs.save_key(card, key, value)
        return
    data = {k: v for k, v in {**record(card), key: value}.items() if v}
    if data:
        core.save_json(extra_path(card), data)
    else:
        extra_path(card).unlink(missing_ok=True)
```

- `problem` and `clear` use `record` / `save_record` instead of `runs.load` / `runs.save_key`. `clear` also removes matching problems from `problems.json` when `run.json` exists too (a card that got a `run.json` later keeps no old row): after clearing `run.json`, if `extra_path(card)` exists, clear it the same way and unlink it when empty.
- `lock(card)` makes the run folder (`launcher.launch_lock`). A folder with only `problems.json` must stay invisible to `runs.flush` (it skips a folder with no `run.json`), to `states.check` (returns None with no `run.json` and no `pipeline.json`) and to `status.records`. Check each of these three by reading them; do not change them.

**Steps, test first**. Write `engine/tests/test_tries.py`. For a run with `run.json` and a stored state, copy the setup `engine/tests/test_move.py` uses (read its imports, its `CARD` and the fixture or helper at its top that writes the run; reuse it by import with `# noqa: F401 - fixture`, as `test_fail_forever_walk.py` imports fixtures). Tests:

1. Four `failed` calls: no `failing` problem, `due` is True. The fifth: one `failing` problem whose text holds `what` and the error's last line; `due` is False.
2. After five failures, with `time.time` moved past `BACKOFF` (monkeypatch `states.time.time`), `due` is True; one more `failed` keeps one problem (not two).
2b. A changed error text after five failures replaces the row: still one `failing` row, holding the new last line.
2c. A move that works (`states.move`, as `test_move.py` does) after five `failed(card, "gh tick", ...)` keeps the `gh tick` row.
3. `worked` after five failures: no `failing` problem, `due` True, `tries` empty, and the problem's key is gone from `states.told(card)` (so the same failure is told again).
4. `tries=1`: the first `failed` makes the problem.
5. A card with no `run.json` (a fresh id under `runs.runs_dir()`): `failed(..., tries=1)` writes `runs/<card>/problems.json` with the problem; `worked` removes the file. `worked` and `due` on a card with no folder at all make no folder.
6. `problem(card, "orphan", text, key="state:X:orphan")` posts the card with that key (monkeypatch `cards.post` to record its args); `clear(card, "orphan")` removes `"state:X:orphan"` from `told(card)`.

Then implement as above.

**Verify:** `bash scripts/test-engine.sh tests/test_tries.py tests/test_move.py tests/test_moves_hooks.py tests/test_stored_state.py tests/test_one_file.py`

## Task 2

**Status lists every run problem, and the walk reads that list**

**Exists because:** the one row must reach the human, and `status.snapshot` today skips a card that is archived or off the board, and never reads `problems.json`.

**Model:** sonnet

**Files:** `engine/muster/status.py` (`snapshot`), `engine/tests/test_fail_forever_walk.py` (`seen` only), `engine/tests/test_tries.py`.

**Interfaces**: takes `states.record`/`states.extra_path` from Task 1. Gives the top-level `"problems"` list: rows `{"card", "kind", "text", "at"}`, as today.

**Steps, test first**:

1. In `engine/tests/test_tries.py` add: a run with a `failing` problem whose card is archived (`core.kanban("archive", card)`) still has its row in `status.snapshot()["problems"]`; a card with only `problems.json` has its row too. Also: an archived run with a `dropped` problem gives no row. Use the `standalone_home` fixture (`engine/tests/conftest.py`) and `config.load_file()` as `test_fail_forever_walk.py`'s `files_backend` fixture does.
2. In `status.snapshot` (`engine/muster/status.py` ~line 128; `records()` at line 28 yields `(card, record, file)` for each `runs/*/run.json` and `intake/*/launch.json`): before the `if card not in known: continue` check, add the rows of a card that is NOT in `known` only for the kinds `("failing", "orphan", "open-agent")` (old rows of other kinds on archived runs, such as `dropped`, must not come back for ever); a card in `known` keeps today's line, all kinds. Then add the rows of every `runs/*/problems.json` whose folder has no `run.json` (a folder with both is read through its `run.json` only), read with `json.loads` inside `try/except (OSError, ValueError)` (one bad file must not hide the others, as `records` does).
3. In `test_fail_forever_walk.py`, `seen` also reads the top-level list: add `shown += [p["text"] or "" for p in snap["problems"] if p["card"] == card]`. Change nothing else in the walk in this task (its xfail marks go in later tasks).

**Verify:** `bash scripts/test-engine.sh tests/test_tries.py tests/test_status.py`

## Task 3

**gh in the pipeline backs off and tells (#382, #258)**

**Exists because:** four gh writes in `engine/muster/pipeline.py` are retried on every flush with only a log line.

**Model:** sonnet

**Files:** `engine/muster/pipeline.py`, `engine/tests/test_fail_forever_walk.py` (remove four xfail marks).

**Interfaces**: `states.due`, `states.failed`, `states.worked` from Task 1. `todo` for every gh place: `"check \`gh auth status\` and GitHub; muster tries again each hour"`.

**Each place** (find it by the quoted log line; line numbers are from main at 72c324a):

1. Accept plan (~line 1204, log `plan link or review notes not posted yet`): `what = "gh plan link"`. Before the `try` that calls `publish.set_body`, `if not states.due(card, what): return`. In `except core.CommandError`: keep the log, call `states.failed(card, what, error, todo)`, return. After the `try` succeeds: `states.worked(card, what)`. Remove the comment `# run state: working ...; this retry has no limit and tells nobody, issue #382`.
2. `tick` (~line 1289, log `not ticked yet`): same, `what = "gh tick"`, card is `run["card"]`.
3. `conclude_step` (~line 1527, `record(run, state)` and `publish.ready(run)`): `what = "gh ready"`. Gate with `due` before the `try`. Add `except core.CommandError as error:` that logs `f"{card} pipeline: the pull request not marked ready yet: {error}"`, calls `failed`, and returns. Call `worked` after the `try`. Update the comment `# CommandError propagates ...` to say the next flush tries again, with the back-off.
4. Unfixed findings (the function holding `filed = task.setdefault("issue_findings", [])`, ~line 1725; log `not commented yet`; `found` is the list of findings being filed, `filed` the list of filings already made): `what = "gh unfixed comment"`. Gate: at the top of the `try`, `if found in filed and not states.due(run["card"], what): return`. In the `found in filed` branch of `except core.CommandError`: `failed`, then return. `worked` after the `for` loop of comments.

Read each function whole before you edit: a `return` from it must leave the step to run again on the next flush, as the current `return` does.

Then remove the `@fault(...)` decorator from `test_gh_fails_in_tick`, `test_gh_fails_in_accept_plan`, `test_gh_fails_in_conclude` and `test_gh_fails_while_unfixed_findings_are_filed`.

**Verify:** `bash scripts/test-engine.sh tests/test_fail_forever_walk.py tests/test_pipeline_loop.py tests/test_pipeline_design.py tests/test_pipeline_branch.py tests/test_pipeline_unfixed.py`

## Task 4

**A worktree removal that fails tells at once, and its row ends (#255, part)**

**Exists because:** cleanup's `remove` only logs a failed removal, and tries again each quiet window for ever.

**Model:** sonnet

**Files:** `engine/muster/cleanup.py`, `engine/tests/test_fail_forever_walk.py` (remove one xfail), `engine/tests/test_cleanup_herdr_core.py` (new test).

**Interfaces**: `states.failed(run_card, "worktree remove", error, todo, tries=1)`, `states.worked`, `states.clear(card, "failing", "worktree remove")`. `run_card` is `run_card_of(target)`; when it is None, do nothing new.

**Steps, test first**:

1. In `engine/tests/test_cleanup_herdr_core.py` add two tests using its `world` fixture and `window` (from `tests.test_cleanup`), with `core.run` failing on `git worktree remove` as the walk's `removing` fixture does (copy that fixture's `run` wrapper). (a) After one window, `status.snapshot()["problems"]` has one row for `world.card["card"]` with `worktree remove` in its text. (b) Then remove the worktree from the world (as a hand removal: drop it from `world.inner.worktrees` and whatever else makes cleanup stop seeing the target; read `HcCleanupWorld` in that file) and run one more cleanup: the row is gone.
2. In `remove` (`engine/muster/cleanup.py` ~line 743; a dry run returns before `core.run`, so it never counts), in the `except FAILURES` after `core.run(argv)`: `states.failed(run_card, "worktree remove", error, f"fix what git says, or remove {name} by hand; muster tries again each quiet window", tries=1)`. After the `say(f"{name}: did {what}; branch kept")`: `states.worked(run_card, "worktree remove")`. Compute `run_card = run_card_of(target)` once at the top.
3. In the loop that calls `step(target, ...)` for every target (`cleanup`, ~line 1140), collect `run_card_of(target)` of every target passed to `step` (a target whose check raises `NotReady` is still passed to `step`, so it counts as seen). After the loop, only when it is not a dry run, no listing failed (read how `cleanup` learns that `targets()` could not list a repository, and skip the clear then) and no `step` returned True, for each folder in `runs.runs_dir()` whose card is not in that set and that holds a `failing` problem with `worktree remove` in its text (read with `states.record` under `states.lock`), call `states.clear(card, "failing", "worktree remove")`.
4. Remove the `@fault(...)` decorator from `test_herdr_core_worktree_removal_fails`.

**Verify:** `bash scripts/test-engine.sh tests/test_fail_forever_walk.py tests/test_cleanup_herdr_core.py tests/test_cleanup.py`

## Task 5

**Orphan and open-agent are run problems, cleared by the next check (#392)**

**Exists because:** in standalone muster their notice card ends done and status has no row for them, so nobody sees it.

**Model:** sonnet

**Files:** `engine/muster/states.py` (`check`, `notify`, `sweep`), `engine/tests/test_fail_forever_walk.py` (remove two xfails), `engine/tests/test_tries.py`.

**Interfaces**: `problem(card, kind, text, key=...)` and `clear` from Task 1.

**Steps, test first**:

1. Add these tests to `engine/tests/test_fail_forever_walk.py` itself, below the two notice probes, so they use its fixtures as they are: (a) with the `orphan` fixture, after `states.sweep()` the top-level problems list has an `orphan` row for the card; after writing a `run.json` for that card (or removing its `pipeline.json`) and one more `states.sweep()`, the row is gone. (b) with the `open_agent` fixture: after a sweep there is an `open-agent` row; make the agent stop working in the fake world (read `tests.test_pipeline_loop.agents`) and sweep again: the row is gone. (c) with the `open_agent` fixture and `monkeypatch.setattr(states, "SETTLE", 120)` (conftest sets it to 0): once the row is recorded, a sweep at an age under 120 s keeps it (the row must not flap because `problem` wrote `run.json` and reset the age). Read `conftest.py` for how it sets `SETTLE` and how the walk moves time.
2. `notify`: for `"orphan"` and `"open-agent"`, record with `problem(card, problem, f"{title}. {line}", key=key(card, state, problem))` instead of its own `cards.post` and its own `told` write (`problem` writes both); the text must be the same on every sweep (no age in it). `"illegal"` and `"stuck"` keep today's notice card.
3. `check` (~line 421): the open-agent condition becomes `state == "gone" and confirm and (age >= SETTLE or told_) and live(rec["run"], rec["pipeline"], told_)` with `told_ = key(card, state, "open-agent") in told(card)` (`key` gives `state:<card>:open-agent`; only `stuck` adds the state to the key). So a told row never waits for the age again (no flap), each sweep reads the multiplexer, an unknown answer keeps the row, and a clear "no agent" ends it. `truth()` passes orphan and open-agent through unchanged: leave it.
4. `sweep`: for each folder, after the existing notify, when `got` is None or `got[2]` is not `"orphan"`, and a lock-free `record(card)` holds an `orphan` problem, call `clear(card, "orphan")`; the same for `"open-agent"`. With no such row, take no lock and make no file (the sweep runs each flush over every folder).
5. Remove the `@fault(...)` decorator from `test_orphan_notice_in_standalone` and `test_open_agent_notice_in_standalone`. Their setup checks that the card was posted once with the key `state:<card>:orphan` / `state:<card>:open-agent`: keep that true.

**Verify:** `bash scripts/test-engine.sh tests/test_fail_forever_walk.py tests/test_state_walk.py tests/test_states.py`

## Task 6

**A send to a gone agent says so in the request it reopens (#384)**

**Exists because:** the reopened "Send this to the agent?" request does not say why the last send failed, so each tap fails the same way.

**Model:** sonnet

**Files:** `engine/muster/decisions.py` (`make_feedback`, `_retry`), `engine/tests/test_fail_forever_walk.py` (remove one xfail).

**Steps, test first**: the walk's `test_send_back_to_a_gone_agent` is the test.

1. `make_feedback(req, text, failed=None, **extra)`: when `failed` is given, the shown question text starts with `f"**{failed}.** "` (the why already reads "Not sent: ..."), and when `failed` holds `"session is gone"` it also says: `"Tapping Send again fails the same way. Start the agent again in its worktree and send it there, or tap Don't send."` Pass `failed` nowhere else (not into `create`).
2. `_retry(req, why)`: pass `failed=why` to `make_feedback`.
3. Check that `inbox.requests()` shows the question text (the walk's `seen` reads `json.dumps(snap["requests"])`). If it does not, report that and stop: do not change `inbox.py`.
4. Remove the `@fault(...)` decorator from `test_send_back_to_a_gone_agent`. Remove the comment `# run state: revising ...; with the agent gone nobody acts and each retry fails, issue #384` in `type_prompt`.

**Verify:** `bash scripts/test-engine.sh tests/test_fail_forever_walk.py tests/test_decisions.py`

## Task 7

**The walk's record says what is fixed**

**Exists because:** the walk's docstring table still says 8 faults.

**Model:** haiku

**Files:** `engine/tests/test_fail_forever_walk.py` (docstring only).

Steps: in the module docstring, change each "fault" in the table's result column to "holds", and add one line under the table: `Fixed by docs/decisions/2026-12-11-a-failure-that-repeats-tells-the-human.md: seen() also reads the top-level problems list of status.` Remove the now-unused `fault` helper only if no test uses it any more (ruff flags nothing for an unused function, so keep it if unsure). Run ruff.

**Verify:** `bash scripts/test-engine.sh tests/test_fail_forever_walk.py`

## Not in this plan

- Home rows for the top-level `problems` list: after fix C (`feat/home-shows-the-engine-answer`) merges.
- #255's other part (ask git before the terminals are ended) and #258's read-back before a repost (#154): at the pull request, the builder comments on #255 and #258 what this pull request fixed and what is left; they stay open. The pull request body says Closes #382, Closes #384, Closes #392.
- Homes: checked at planning (2026-12-11). Neither `herdr/mods/forge` nor `home/` reads the top-level `problems` list (`grep -rn problems herdr/mods/forge/*.js home/*.js` finds nothing). Not changed here.
