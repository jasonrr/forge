# One answer for who must act

**Goal:** the engine is the one place that says who must act on a Sandboxed run, and why. `muster status --json` prints it, the status words are made from the state table, Home groups a run by it, and the engine reads the pull request's checks beside a saved verdict.

**Design:** `docs/decisions/2026-12-08-one-answer-who-must-act.md`

**Branch:** `feat/one-answer-who-must-act`

**Verify the whole feature:** `bash scripts/test-engine.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js && node --test home/*.test.js`

Rules for every task:

- Paths are relative to the repository root. Read `engine/AGENTS.md` before an engine change and `herdr/mods/forge/AGENTS.md` before a Home change.
- Run engine tests only with `bash scripts/test-engine.sh <files>` (the paths after it are relative to `engine/`, for example `tests/test_states.py`). Never run pytest from the repository root. Engine lint: `cd engine && uv run ruff check muster tests` must pass after every engine task.
- "A covered run" means a run for which `states.check()` returns a tuple whose first item (the state) is not None: a Sandboxed run (`pipeline` or `role` in `run.json`) whose facts fit one row of the table. Every other run (the old builder, an issue run, an orphan, an illegal mix) is "not covered" and must behave exactly as it does today.
- Followed records: `docs/decisions/2026-12-07-one-run-state.md` (the table; its "Who acts next" column is the source of every actor rule here), `docs/decisions/2026-12-08-run-state-five.md`, and in `docs/learnings.md` the sections `one-run-state` ("After any table change, walk every move"; "a walk enters where the engine enters"), `run-state-five`, `home-merged-run-in-progress` and `release-dont-release` (a change to card or request text regenerates goldens with `MUSTER_REGOLD=1`).
- One deviation from the design, made in the plan review: the design says the reading of the checks is written "on the request". It is written to `runs/<card>/checks.json` instead. Reason: `states.read()` takes the request file's time as the run's last change, so a reading saved on the request each minute would hide a stuck run from the state check.
- Import cycles: `states` imports other muster modules only inside functions; `status`, `progress`, `decisions`, `inbox` and `gateway` import `states` and `release` only inside functions (see the existing `# lazy:` comments). Keep that.

## Task 1
**states.py says who really acts, and one sentence for it**

**Exists because:** `states.name()` returns the row's actor, but four rows name two possible actors in the approved table, so a surface that printed the row's actor would put a yolo run's question under Needs you (#426).

**Model:** sonnet

**Files:** `engine/muster/states.py`, `engine/tests/test_states.py`

**Gives to tasks 2, 3, 7:** two pure functions and one dict in `states.py`, placed right after `said()`:

```python
def acts(state, actor, facts):
    """Who really acts now: the row's actor, made exact by a fact where the table's row names two."""
    if state == "asking" and facts.get("ask") == "agent":
        return "agent"  # at auto or yolo the run's own agent answers
    if state == "recommended" and facts.get("build") == "waiting":
        return "engine"  # the merge rule or the run's own agent chose: it waits for GitHub's checks
    if state == "finished" and (facts.get("build") == "left-open" or facts.get("review") == "none"):
        return None  # the human answered Leave open, or no pull request waits for a review (see limit())
    if state == "merged" and facts.get("change") == "none":
        return "cleanup"  # the repo names no deploy branch: no Release request, the cleanup pass acts
    return actor


WHY = {
    ("gone", None): "archived",
    ("launching", "engine"): "starting the agent",
    ("launch-failed", "human"): "the launch failed: recover it or archive it",
    ("working", "session"): "an agent is working",
    ("asking", "human"): "a question waits for you",
    ("asking", "agent"): "the run's own agent is answering a question",
    ("stopped", None): "stopped, nobody acts",
    ("recorded", None): "root cause recorded, no change made",
    ("dismissed", None): "dismissed, no change made",
    ("deciding-merge", "agent"): "the run's own agent decides the merge",
    ("finished", "coordinator"): "the coordinator is reviewing the pull request",
    ("finished", None): "finished, nothing to decide",
    ("finished-skipped", "human"): "finished with skipped work: your decision",
    ("recommended", "human"): "reviewed: the merge is your decision",
    ("recommended", "engine"): "it merges by itself once its checks pass",
    ("revising", "session"): "an agent is revising after a send back",
    ("merging", "engine"): "merging",
    ("merged", "human"): "merged: the release is your decision",
    ("merged", "cleanup"): "merged",
    ("not-released", None): "merged, not released",
    ("releasing", "engine"): "releasing",
    ("live", "cleanup"): "live",
    ("not-live", "human"): "not live: your decision",
}


def why(state, actor):
    """One short line for a state and the actor acts() gave, or None for a pair the table does not have."""
    return WHY.get((state, actor))
```

**Steps, test first:**

1. In `engine/tests/test_states.py` (it already imports `states`) add:
   - `test_acts_refines_the_rows_that_name_two_actors`, asserting each of: `states.acts("asking", "human", {"ask": "agent"}) == "agent"`; `states.acts("asking", "human", {"ask": "human"}) == "human"`; `states.acts("recommended", "human", {"build": "waiting"}) == "engine"`; `states.acts("recommended", "human", {"build": "open"}) == "human"`; `states.acts("finished", "coordinator", {"build": "left-open", "review": "due"}) is None`; `states.acts("finished", "coordinator", {"build": "none", "review": "none"}) is None`; `states.acts("finished", "coordinator", {"build": "none", "review": "due"}) == "coordinator"`; `states.acts("merged", "human", {"change": "none"}) == "cleanup"`; `states.acts("merged", "human", {"change": "waiting"}) == "human"`; `states.acts("working", "session", {}) == "session"`.
   - `test_every_row_and_refined_actor_has_a_sentence`: for each `s in states.STATES` assert `states.why(s["name"], s["actor"])` is a non-empty `str`; assert the same for the four refined pairs `("asking", "agent")`, `("recommended", "engine")`, `("finished", None)`, `("merged", "cleanup")`; assert `states.why(None, None) is None`; assert every key of `states.WHY` names a state in `{s["name"] for s in states.STATES}`.
2. Run the Verify command: the new tests fail (`states` has no `acts`).
3. Add the code above to `states.py` verbatim. If `test_every_row_and_refined_actor_has_a_sentence` fails because a row of `STATES` has a `(name, actor)` pair that `WHY` lacks, add that pair to `WHY` with a plain sentence in the same style. Change no row of `STATES`.

**Verify:** `bash scripts/test-engine.sh tests/test_states.py`

## Task 2
**status prints actor and why for each run**

**Exists because:** `status.entry()` keeps only the state of what `states.check()` returns and drops who acts, so no surface can read it.

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/hermes.json`, `engine/tests/contract/status/release.json`, `herdr/mods/forge/contract.test.js`, `docs/muster/reference.md`

**Takes from task 1:** `states.acts(state, actor, facts)` and `states.why(state, actor)` in `engine/muster/states.py` (`acts` returns one of `"human"`, `"agent"`, `"session"`, `"coordinator"`, `"engine"`, `"cleanup"` or None; `why` returns a string or None).

**Gives to tasks 3, 6, 7:** each run in `muster status --json` ends with the keys `"run_state", "problem", "actor", "why"` in that order. `actor` and `why` are null for a run that is not covered. The `api` number does not change.

**Steps, test first:**

1. `engine/tests/test_status.py`: the assertion near line 270, `assert list(run)[-2:] == ["run_state", "problem"]`, becomes `assert list(run)[-4:] == ["run_state", "problem", "actor", "why"]`. Add `test_a_covered_run_says_who_acts_and_why`: build a working pipeline run with the file's own helper `working_run()` (about line 262), exactly as the `run_state` tests near lines 269-318 do; let `run = one(cid)`; assert `run["run_state"]` is a string, `run["why"] is not None` and `run["why"] == states.why(run["run_state"], run["actor"])` (import `states` from `muster` as the file imports its other modules). Add `test_a_run_that_is_not_covered_has_no_actor`: build the run exactly as the existing test `test_a_full_access_run_has_no_state` (about line 301) does (it makes the card first with `card(cid)`, then a run whose `run.json` has neither `pipeline` nor `role`); assert `one(cid)["run_state"] is None`, `one(cid)["actor"] is None` and `one(cid)["why"] is None`.
2. Run the Verify command: these fail.
3. `engine/muster/status.py`, in `entry()`: beside `run_state = problem = None` add `actor = why = None`. Inside `if got:`, right after `run_state = got[0]`, add:

```python
            if got[0] is not None:
                actor = states.acts(got[0], got[1], got[3])
                why = states.why(got[0], actor)
```

   End the returned dict with `"run_state": run_state, "problem": problem, "actor": actor, "why": why}`.
4. In each of the three fixture files add `"actor"` and `"why"` after `"problem"` in every run object. The values must be what the engine prints for that world: `engine/tests/test_contract.py` (`test_status_fixtures_have_the_shape_the_engine_prints`, line 90) builds the worlds `files_world`, `hermes_world` and `release_world`; add a scratch test beside it that prints `json.dumps(status.snapshot()["runs"])` for each world, run it with `bash scripts/test-engine.sh tests/test_contract.py -s`, copy the two values per run, then delete the scratch test. Do not touch `unknown-api.json`.
5. `herdr/mods/forge/contract.test.js` near line 75: the `RUN` key list ends `"release", "run_state", "problem"`; append `"actor", "why"`.
6. `docs/muster/reference.md` near line 604, where `run_state` is described: add one sentence for `actor` (who must act now; its seven values; `human` is the only value that waits on the person) and one for `why` (one short line for the state and the actor; null when the state table does not cover the run).

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py && node --test herdr/mods/forge/contract.test.js`

## Task 3
**The status words of a covered run come from the state table**

**Exists because:** `progress.state()` picks the words from file times by a first-match ladder and never reads the table, so it said "no question open" while a question was open (#425) and "is reviewing" for a run the table placed elsewhere (#427).

**Model:** sonnet

**Files:** `engine/muster/progress.py`, `engine/muster/status.py`, `engine/tests/test_progress.py`, `engine/tests/test_status.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/hermes.json`, `engine/tests/contract/status/release.json`, and any other test or golden under `engine/tests/` whose expected text changes because its run is covered (known candidates: `test_events.py`, `test_sendback.py`, `test_runs.py`, `test_blocked_revision.py`, `golden/cards/status-lines.txt`).

**Takes from tasks 1, 2:** `states.acts(state, actor, facts)`, `states.why(state, actor)`. In `status.entry()` the variable `got` holds what `states.check(card, board, now, requests, confirm=False)` returned: None, or the tuple `(state, actor, problem, facts, age)` where `state` may be None.

**Gives to tasks 4, 5, 6, 7:** `progress.state(run_card, now, waits, ref, archived, got=None)` with the same three returns `(key, text, final)`. For a covered run the first word of `key` (before the first `:`) is the run state's name, so that run's `state` in `muster status --json` equals its `run_state`. A new function `progress.told(got, run_card, now, waits, m, read, rel, who)` returns `(key, text, final)` for a covered run.

**The rule of the new `state()`:**

1. Its first branch stays first and unchanged: `archived is True or ref.get("state") in ("retiring", "deleted")` returns `"archived", "Archived", True`.
2. The next branch, `if said and not waits: return said` (the release words), now runs only when the run is not covered: `if said and not waits and not covered: return said`, where `covered = got is not None and got[0] is not None`.
3. The `ref.get("resolved_at") and not (rel and waits)` branch stays unchanged, with its two final texts and the key `"finished"`: it ends the chat message, and `engine/muster/channels/slack.py:624` reads that key.
4. Then, new: `if covered: return told(got, run_card, now, waits, m, read, rel, who)`. `state()` calls `release.of(run_card)` one time, as today, and hands `rel` to `told()`; `told()` never calls `release.of`.
5. The rest of today's ladder runs unchanged, for runs that are not covered.

**`told()`.** Let `state = got[0]`, `actor = states.acts(got[0], got[1], got[3])` (import `states` inside the function: `from . import states  # lazy: states imports this module's neighbours`). Let `pr = pr_name(read("review")) if "review" in m else "the pull request"`; `rel_words = release.words(rel) if rel else None` (`release` is imported lazily in `state()` already; do the same in `told()`); `tool = m.get("tool")`; `stop = m.get("stop", 0)`. When `waits` is not empty, build `first` and `what` exactly as today's waits branch does, and let `decision = f"🟡 Your decision: {what} · since {hm(first)}"`. Let `req = next((r for r in decisions.for_run_card(run_card) if r.get("kind") == "build" and r.get("status") in ("open", "answered")), None)` and `rec = (req or {}).get("recommended")` (if `progress.py` does not import `decisions` at its top, import it inside `told()` with a `# lazy:` comment; `decisions` imports `progress`).

| state | actor | key | text | final |
|---|---|---|---|---|
| `gone` (an archived card is not in `status`, so only the chat message can reach this row) | None | `"gone"` | `"Archived"` | True |
| `launching` | engine | `"launching"` | `f"Dispatched {hm(m.get('launched', now))} · waiting for the agent to start"` | False |
| `launch-failed` | human | `"launch-failed"` | `"🟡 Your decision: the launch failed · recover it or archive it"` | False |
| `working` | session | `"working"`, or `"working:quiet"` for the Quiet text | when `tool is None`: `f"{WORKING}no tool activity yet"`. When `now - tool >= QUIET`: `f"Quiet {int((now - tool) // 60)} min · last tool {hm(tool)} · long tools can be quiet"`. Else `f"{WORKING}last activity {ago(tool, now)}"` | False |
| `asking` | human | with waits `f"asking:{len(waits)}:{first}"`, else `f"asking:blocked:{stop}"` | with waits `decision`; else, when `stop > 0`, `f"🟡 Your decision: the agent is blocked · since {hm(stop)}"`; else `"🟡 Your decision: a question waits for you"` (no time: none is known) | False |
| `asking` | agent | `"asking:agent"` | `"The run's own agent is answering a question"` | False |
| `stopped` | None | `"stopped"` | `"Stopped · nobody acts"` | False |
| `recorded` | None | `"recorded"` | `"Root cause recorded · no change made"` | False |
| `dismissed` | None | `"dismissed"` | `"Dismissed · no change made"` | False |
| `deciding-merge` | agent | `"deciding-merge"` | `f"The run's own agent decides the merge of {pr}"` | False |
| `finished` | coordinator | `f"finished:review:{m.get('review', 0)}"` | `f"🔍 {who} is reviewing {pr} · nothing to decide yet"` | False |
| `finished` | None | `"finished:open"` | `f"{pr} open · nothing to decide"` when `"review" in m`, else `"Finished · nothing to decide"` | False |
| `finished-skipped` | human | `"finished-skipped"` | `"🟡 Your decision: finished with skipped work"` | False |
| `recommended` | human | `f"recommended:{m.get('recommended', 0)}"` | `f"🟡 Your decision: {pr} · {who} reviewed it"`, then `f" · reviewed: {rec}"` when `rec` | False |
| `recommended` | engine | `"recommended:waiting"` | `f"{pr} merges by itself once its checks pass"`, then `f" · reviewed: {rec}"` when `rec` | False |
| `revising` | session | `f"revising:{m.get('revision', 0)}"` | `f"↩️ Feedback delivered {hm(m.get('revision', now))} · revisions pending"`, then `f" · last activity {ago(tool, now)}"` when `tool is not None` | False |
| `merging` | engine | `"merging"` | `f"Merging {pr}"` | False |
| `merged` | human | with waits `f"merged:{len(waits)}:{first}"`; else `"merged:" + rel_words[0]` when `rel_words`; else `"merged"` | with waits `decision`; else `rel_words[1]` when `rel_words`; else `f"{pr} merged · the release is your decision"` | False |
| `merged` | cleanup | `"merged:done"` | `f"✅ {pr} merged"` | False |
| `not-released`, `releasing`, `live` | any | `f"{state}:" + rel_words[0]` | `rel_words[1]` | `rel_words[2]` |
| `not-live` | human | with waits `f"not-live:{len(waits)}:{first}"`, else `"not-live:" + rel_words[0]` | with waits `decision`, else `rel_words[1]` | with waits False, else `rel_words[2]` |

Fallback, so `told()` never raises and never gives the words of another state: for the last two table rows when `rel_words` is None, and for any `(state, actor)` pair the table above lacks, return the key `state`, the text `(states.why(state, actor) or state)` with its first letter in upper case, and final False.

**Steps, test first:**

1. In `engine/tests/test_progress.py` add `test_told_gives_each_state_its_own_words`. Call `progress.told` directly with `got = (state, row_actor, None, facts, 0.0)`, a run card whose run folder is made the way the file's other tests make one, `m` as a plain dict, `read = lambda kind: "https://github.com/o/r/pull/7" if kind == "review" else ""`, `rel=None`, `who="Bean"`, and with `decisions.for_run_card` monkeypatched to return `[]`. Assert: (a) `("asking", "human", None, {"ask": "agent"}, 0.0)` with `waits=[]` gives the text `"The run's own agent is answering a question"` and a key that starts `"asking"`; (b) `{"ask": "human"}` with `waits=[(1000.0, "Pipeline question")]` gives a text that starts `"🟡 Your decision: Pipeline question"`; (c) `("finished", "coordinator", None, {"build": "none", "review": "due"}, 0.0)` with `m={"review": 5.0}` gives `f"🔍 Bean is reviewing {progress.pr_name('https://github.com/o/r/pull/7')} · nothing to decide yet"`; (d) `("working", "session", None, {}, 0.0)` with `m={"tool": now - 60}` gives a text that starts with `progress.WORKING` and the key `"working"`; (e) for every row `s` of `states.STATES`, `told((s["name"], s["actor"], None, {}, 0.0), ...)` with `m={}` and `waits=[]` returns a 3-tuple whose key starts with `s["name"]` and whose text is a non-empty string that does not contain `"no question open"`.
2. Add `test_state_uses_the_table_for_a_covered_run`: with activity files written so that today's ladder returns the key `"turn"` (a `stop` file newer than `tool` and `prompt`, as an existing test in this file writes them), `progress.state(card, now, [], None, False)[0] == "turn"` and `progress.state(card, now, [], None, False, got=("working", "session", None, {}, 0.0))[0] == "working"` and `progress.state(card, now, [], None, False, got=(None, None, "illegal", {}, 0.0))[0] == "turn"`.
3. Run the Verify command: the new tests fail.
4. Implement `told()` and the `got=None` parameter as the rule above says.
5. `engine/muster/status.py`, `entry()`: today `progress.state()` is called before `states.check()`. Reorder: set `got = None`, `run_state = problem = None`, `actor = why = None`; run the existing `try: from . import states ... got = states.check(card, board, now, requests, confirm=False) ... except runs.ERRORS` block first, but in it only compute `run_state`, `actor`, `why` and `problem` (do not touch `text` there); then call `key, text, _ = progress.state(card, now, waits.get(card, []), conversation.load(card), False, got=got)`; then the existing flush-check lines; then `if problem: text += f" · {problem}"`. The existing condition that decides whether a problem is shown (`shown = ...` and `states.key(card, got[0], got[2]) in states.told(card)`) stays as it is, inside the `try`: `problem` is set only when it is shown. In the flush-check condition, `key.split(":", 1)[0] in ("launched", "turn")` becomes `key.split(":", 1)[0] in ("launched", "turn", "launching", "merging", "releasing")` (not `working`: a long tool call is not a run that waits on muster). Keep `updated` and `times` computed before they are used.
6. Run `bash scripts/test-engine.sh` once (the whole suite, this one time, to find every changed text; `tests/test_gateway.py`, `tests/test_slack.py` and `tests/acceptance/` call `progress.state` with no `got` until task 4 and must pass unchanged). For each failure whose cause is a changed text, key or `state` of a covered run: set the expected value to the new one from the table above and keep every other assertion of that test. Goldens: regenerate with `MUSTER_REGOLD=1 bash scripts/test-engine.sh tests/test_cards.py` (the same variable for any other golden test that fails), then read `git diff engine/tests/golden` and confirm each changed line is a text from the table. Fixtures `engine/tests/contract/status/*.json`: set each covered run's `state` and `text` to what the engine now prints (use the scratch-print method of task 2, step 4, then delete the scratch test). A test of a run that is not covered must pass with no change: if one fails, the ladder was changed by mistake, so fix the code and not the test. Delete no test.

**Verify:** `bash scripts/test-engine.sh tests/test_progress.py tests/test_status.py tests/test_contract.py tests/test_cards.py tests/test_events.py tests/test_sendback.py tests/test_runs.py tests/test_blocked_revision.py tests/test_gateway.py tests/test_slack.py`

## Task 4
**The chat status message uses the same words**

**Exists because:** `gateway.show_progress()` calls `progress.state()` with no table result, so after task 3 the chat message of a covered run still comes from the old ladder and can again disagree with `muster status`.

**Model:** sonnet

**Files:** `engine/muster/gateway.py`, `engine/muster/status.py`, `engine/tests/test_gateway.py`, `engine/tests/test_status.py`, `engine/tests/test_slack.py`, `engine/tests/acceptance/test_lifecycle.py`

**Takes from task 3:** `progress.state(run_card, now, waits, ref, archived, got=None)` in `engine/muster/progress.py`, where `got` is what `states.check(card, board, now, requests, confirm)` returned (`board`: a dict card id -> card dict with `status` and `block_kind`; `requests`: what `states.grouped()` returns; `confirm=False` reads no multiplexer). The texts of a covered run are in the table of task 3 of `docs/plans/2026-12-08-one-answer-who-must-act.md`. **Gives:** nothing to other tasks.

**Steps, test first:**

1. `engine/tests/test_status.py`: add `test_cards_without_comments_reads_no_card`. In the Hermes world (see `hermes_world` near line 90 and how it fakes `core.kanban` and `hermes_private.task_rows`) with one blocked card, monkeypatch `core.kanban` to raise `AssertionError` and assert `status.cards(comments=False)` returns that card with `comments == []`.
2. `engine/muster/status.py`: `cards()` becomes `cards(comments=True)`. Under Hermes, the `if status == "blocked":` branch that calls `core.kanban("show", ...)` runs only when `comments` is true. The files backend path is unchanged.
3. `engine/tests/test_gateway.py`: add `test_progress_message_of_a_covered_run_uses_the_table`. Follow the nearest existing test in the file that drives `progress_pass` or `show_progress` and reads the text given to the fake channel's `show`. Monkeypatch `muster.states.check` to return `("asking", "human", None, {"ask": "agent"}, 0.0)` and `muster.status.cards` to return `[]`; assert the shown text is `"The run's own agent is answering a question"`. Add `test_progress_pass_survives_an_unreadable_board`: monkeypatch `muster.status.cards` to raise `RuntimeError`; the pass still shows a message for the run.
4. Run the Verify command: the new tests fail.
5. `engine/muster/gateway.py`, `progress_pass()`: after `waits` is read, add

```python
    def table():
        from . import states, status  # lazy: status imports inbox, which imports this module

        return {c["id"]: c for c in status.cards(comments=False)}, states.grouped()

    try:
        board, requests = await asyncio.to_thread(table)
    except Exception as caught:  # noqa: BLE001 - no board: every run keeps the words it had with no table
        log(f"progress: state table not read: {caught}")
        board = requests = None
```

   and call `await show_progress(run_card, waits.get(run_card, []), board, requests)`.
6. `show_progress(run_card, waits, board=None, requests=None)`: right before the `progress.state` call add

```python
    got = None
    if board is not None:
        from . import states  # lazy: see progress_pass

        try:
            got = await asyncio.to_thread(states.check, run_card, board, now, requests, False)
        except Exception as caught:  # noqa: BLE001 - one unreadable run keeps its old words
            log(f"{run_card}: progress: state: {caught}")
```

   (the same `now` that `show_progress` already holds from `shared.now()`, so a test's fake clock is used) and pass it as the sixth argument: `await asyncio.to_thread(progress.state, run_card, now, waits, ref, archived, got)`.
7. Run `bash scripts/test-engine.sh tests/test_gateway.py tests/test_slack.py tests/acceptance/test_lifecycle.py`. For each failure whose cause is a changed text of a covered run, set the expected text to the one from task 3's table and keep the test's other assertions. A test whose run is not covered must pass unchanged. Change nothing under `engine/muster/channels/`.

**Verify:** `bash scripts/test-engine.sh tests/test_gateway.py tests/test_slack.py tests/test_status.py tests/acceptance/test_lifecycle.py`

## Task 5
**The engine reads the checks of a reviewed pull request**

**Exists because:** a build request keeps `recommended` and its `head`, and nothing reads the checks of that head, so "reviewed: merge" stayed on the row after CI was cancelled (#437).

**Model:** sonnet

**Files:** `engine/muster/decisions.py`, `engine/muster/inbox.py`, `engine/muster/status.py`, `engine/muster/progress.py`, `engine/tests/conftest.py`, `engine/tests/test_decisions.py`, `engine/tests/test_status.py`, `engine/tests/test_progress.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/hermes.json`, `engine/tests/contract/status/release.json`, `herdr/mods/forge/contract.test.js`, `docs/muster/reference.md`, `docs/surfaces.md`

**Takes from task 3:** `progress.told(got, run_card, now, waits, m, read, rel, who)` in `engine/muster/progress.py`; inside it `req` is the run's newest build request with status `open` or `answered` (or None), and its two `recommended` rows build a text that ends with `f" · reviewed: {rec}"` when `rec`. Existing code this task uses: `decisions.view(url, fields, env=None)` (runs `gh pr view` through `core.run(argv, env=None, timeout=300, cwd=None)`), `release.checks(pr)` in `engine/muster/release.py:34` (returns `("green", None)`, `("wait", why)` or `("no", why)` from a dict with `mergeStateStatus` and `statusCheckRollup`), `runs.run_dir(card)` (the folder `runs/<card>/`).

**Gives to task 6:** each request in `muster status --json` has the key `checks` between `tool` and `release`: null, or `{"head": <sha>, "result": <text>, "at": <seconds>}`. `result` is `"passed"`, `"running"`, or the sentence `release.checks()` gives for a failure (`"the check <name> did not pass"` or `"GitHub's merge state is <STATE>"`). The words of a `recommended` run end with that result when it is not `passed`.

**Where the reading is kept, and why:** in `runs/<run_card>/checks.json`, never on the request file. `states.read()` takes the newest time of `run.json`, `pipeline.json`, the request files and the activity files as the run's last change; a reading written on the request each minute would make every reviewed run look freshly changed and hide a stuck one. `checks.json` is not in that list. The file holds `{"head", "result", "at", "tried"}`: `at` is when GitHub was last read with success, `tried` is when a read was last attempted.

**Steps, test first:**

1. `engine/tests/conftest.py`: add an autouse fixture beside `state_problems` (about line 112):

```python
@pytest.fixture(autouse=True)
def no_checks_on_status(monkeypatch):
    """No test reads a pull request's checks from GitHub by accident: read_checks answers from the saved reading
    only. A test of the read itself sets decisions.ASK_GITHUB back to True and fakes decisions.view."""
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
```

2. Tests first, in `engine/tests/test_decisions.py`, beside `test_obsolete_reads_the_pull_request` (about line 1585), using the same `world` fixture and the same way of making an open build request and a fake `decisions.view` as that test (read it first; the fake must return, for the request's own pull request, the values that make `refusal` return None: `state "OPEN"`, `isDraft False`, `isCrossRepository False`, `headRefName` = the run's branch, `baseRefName` = the run's base, `headRefOid` = the request's `head`, `url` = the request's `pr`). Every fake `view` in these tests has the signature `(url, fields, env=None, timeout=None)`. Let `FAILED = [{"__typename": "CheckRun", "name": "engine", "status": "COMPLETED", "conclusion": "CANCELLED"}]`. `decisions.read_checks` returns a pair `(reading or None, asked)`; below, "returns X" means the first item.
   - `test_obsolete_saves_the_checks_of_the_head`: the fake adds `"mergeStateStatus": "CLEAN", "statusCheckRollup": FAILED`. After `decisions.obsolete(req)` returns None: `decisions.checks_of(decisions.load(req["id"]))["result"] == "the check engine did not pass"`; the request's `status` is still `"open"`; `"checks" not in decisions.load(req["id"])`; and the request file's modification time did not change (compare `(decisions.root() / f"{req['id']}.json").stat().st_mtime_ns` before and after).
   - `test_obsolete_reads_passed_and_running`: conclusion `"SUCCESS"` gives `"passed"`; a check with `"status": "IN_PROGRESS"` gives `"running"`.
   - `test_read_checks_reads_only_when_the_reading_is_missing_or_old` (set `monkeypatch.setattr(decisions, "ASK_GITHUB", True)` first): with a saved `checks.json` of `{"head": head, "result": "passed", "at": now - 10, "tried": now - 10}` (write it to `decisions.checks_path(req)`), `decisions.read_checks(req, now)` makes no call to `view` (the fake raises `AssertionError`). With `at` and `tried` both `now - 200` it calls `view` once, with `timeout == decisions.CHECKS_WAIT`, and the saved reading then has `"at": int(now)`. When `view` raises `OSError`: it returns the old reading, raises nothing, and a second call at the same `now` makes no second call to `view` (the try was saved as `tried`). With no reading and `view` raising `OSError` it returns None.
   - `test_read_checks_with_no_check_fields_saves_no_result` (`ASK_GITHUB` True): the fake returns `{}`; `read_checks` returns None and raises nothing.
   - `test_read_checks_does_not_ask_when_the_switch_is_off`: with the conftest default (`ASK_GITHUB` False) and no reading, a fake `view` that raises `AssertionError` is never called and the result is None.
3. `engine/muster/decisions.py`: confirm `import time` and `import json` are at the top of the module; add what is missing. Change `view` to `def view(url, fields, env=None, timeout=None):` whose body passes `timeout` to `core.run` only when it is not None: `kw = {} if timeout is None else {"timeout": timeout}`, then `return json.loads(core.run(["gh", "pr", "view", url, "--json", fields], env=env, **kw))`. Add below `PR_FIELDS`:

```python
CHECK_FIELDS = "mergeStateStatus,statusCheckRollup"  # what release.checks reads
CHECKS_OLD = 180  # s: a reading (or a failed try) older than this is read again when status is asked
CHECKS_WAIT = 8  # s one read of GitHub may take when status is asked: Home gives muster status 20 s in all
CHECKS_MOST = 3  # reads of GitHub that one muster status may make
ASK_GITHUB = True  # False in tests (tests/conftest.py): read_checks then answers from the saved reading only


def checks_path(req):
    from . import runs  # lazy: runs imports this module's neighbours

    return runs.run_dir(req["run_card"]) / "checks.json"


def checks_file(req):
    """What checks.json holds for this request's run, or {}. Kept beside the run and not on the request: states.read
    takes the request file's time as the run's last change, and a reading saved each minute would hide a stuck run."""
    try:
        got = json.loads(checks_path(req).read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return got if isinstance(got, dict) else {}


def checks_of(req):
    """{head, result, at} for the request's own head, or None: what status prints and the words read."""
    got = checks_file(req)
    if not req.get("head") or got.get("head") != req.get("head") or not got.get("result"):
        return None
    return {"head": got["head"], "result": got["result"], "at": got.get("at", 0)}


def reading(req, pr, now=None):
    """Save what GitHub says of the request's head's checks now. pr is one read of the pull request with headRefOid
    and CHECK_FIELDS in it. The saved reading, or None when the pull request is at another head (nothing saved)."""
    from . import release  # lazy: release imports decisions

    if req.get("kind") != "build" or not req.get("head") or pr.get("headRefOid") != req.get("head"):
        return None
    now = int(time.time() if now is None else now)
    verdict, why = release.checks(pr)
    got = {"head": req["head"], "result": {"green": "passed", "wait": "running"}.get(verdict, why), "at": now, "tried": now}
    path = checks_path(req)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(got))
    return checks_of(req)


def read_checks(req, now=None):
    """(reading, asked). The reading of a build request's checks, read from GitHub first when there is none for its
    head or it is older than CHECKS_OLD, so the engine can always answer. A read that failed is not tried again for
    CHECKS_OLD. reading: the new one, the old one when GitHub cannot be read, or None. asked: GitHub was asked."""
    now = time.time() if now is None else now
    have, saved = checks_of(req), checks_file(req)
    fresh = saved.get("head") == req.get("head") and now - max(saved.get("at", 0), saved.get("tried", 0)) < CHECKS_OLD
    if not ASK_GITHUB or fresh or req.get("kind") != "build" or not req.get("head") or not req.get("pr"):
        return have, False
    try:
        got = reading(req, view(req["pr"], f"headRefOid,{CHECK_FIELDS}", None, CHECKS_WAIT), now)
        if got:
            return got, True
    except (OSError, ValueError, KeyError, TypeError, AttributeError, core.CommandError) as caught:
        core.log("decisions", f"{req.get('id')}: checks unreadable: {caught}")
    try:  # no reading came: keep the old result and note the try, so the next status does not ask again at once
        keep = saved if saved.get("head") == req.get("head") else {"head": req.get("head")}
        path = checks_path(req)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**keep, "tried": int(now)}))
    except OSError as caught:
        core.log("decisions", f"{req.get('id')}: checks try not saved: {caught}")
    return have, True
```

   In `obsolete(req)`: the read becomes `pr = view(req["pr"], f"{PR_FIELDS},{CHECK_FIELDS}")`. In its `if req["kind"] == "build":` branch, right before `return why`, add:

```python
        if not why:
            try:
                reading(req, pr)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as caught:  # an unsaved reading must not end the request
                core.log("decisions", f"{req['id']}: checks not saved: {caught}")
```

   Then run `bash scripts/test-engine.sh tests/test_decisions.py tests/test_state_walk.py tests/test_gateway.py`: an existing fake `view` that asserts the exact `fields` string of `obsolete`'s read must now expect `f"{decisions.PR_FIELDS},{decisions.CHECK_FIELDS}"`. A fake that returns no `headRefOid` equal to the request's head saves no reading; that is correct and needs no change.
4. `engine/muster/inbox.py`, `sweep()`: in the loop `for req in decisions.open_requests():`, the statement `if req["kind"] in ("question", "permission") or req["status"] == "open": stale(req)` gets a second branch, so a merge that waits for its checks (an `answered` build request) is read too: `elif req["kind"] == "build" and req["status"] == "answered": decisions.read_checks(req)`. Test first, in the test file whose tests call `inbox.sweep()` directly (find it with `grep -ln "inbox.sweep()" engine/tests/test_*.py`; if several match, use `engine/tests/test_decisions.py` when it is one of them, else the first): `test_sweep_reads_the_checks_of_a_merge_that_waits`, with `ASK_GITHUB` set True, a build request whose status is `answered` (make an open one, then `decisions.transition(req["id"], ("open",), "answered", answer={"by": "rule", "action": "merge"})`; read `transition`'s signature at `decisions.py:100` first), and a fake `view` that returns its head with `"mergeStateStatus": "BLOCKED"` and `FAILED`: after `inbox.sweep()`, `decisions.checks_of(decisions.load(req["id"]))["result"] == "the check engine did not pass"`. If `sweep()` executes an answered request before that loop (its first loop calls `decisions.execute` for `answered` build requests), monkeypatch `decisions.execute` to a no-op in this test.
5. `engine/muster/inbox.py`, `requests()` (lines 43-64): in the dict of each request add `"checks": decisions.checks_of(r),` between `"tool"` and `"release"`.
6. `engine/tests/test_status.py`, tests first (each sets `monkeypatch.setattr(decisions, "ASK_GITHUB", True)`): `test_status_reads_the_checks_when_no_reading_is_saved` (an open build request with `pr`, `head` and `run_card`, made as `engine/tests/test_decisions.py`'s `obsolete` test makes one; a fake `view(url, fields, env=None, timeout=None)` returns `{"headRefOid": <the request's head>, "mergeStateStatus": "CLEAN", "statusCheckRollup": [{"__typename": "CheckRun", "name": "engine", "status": "COMPLETED", "conclusion": "FAILURE"}]}`; the request in `status.snapshot()["requests"]` has `checks["result"] == "the check engine did not pass"`). `test_status_with_github_unreadable_still_answers` (`view` raises `OSError` and counts its calls; `snapshot()` returns, that request's `checks` is None, and after a second `snapshot()` the count is still 1). `test_status_asks_github_at_most_three_times` (five open build requests on five run cards with no reading; one `snapshot()` calls `view` `decisions.CHECKS_MOST` times).
7. `engine/muster/status.py`: add this function, and call `fill_checks(now)` in `snapshot()` as the first statement after `now = ...`:

```python
def fill_checks(now):
    """Read from GitHub the checks of each reviewed pull request that has no reading or an old one (the sweep reads
    them each minute, so with the sweep running this asks nothing). At most CHECKS_MOST reads, CHECKS_WAIT s each."""
    asked = 0
    for req in decisions.open_requests():
        if asked >= decisions.CHECKS_MOST:
            break
        if req.get("kind") == "build" and req.get("status") in ("open", "answered"):
            try:
                asked += decisions.read_checks(req, now)[1]
            except runs.ERRORS as error:
                runs.log(f"{req.get('id')} status checks: {error}")
```

   Change the module docstring's second sentence to: `Nothing here moves a card or answers a request; the one thing it writes is runs/<card>/checks.json, the reading of a reviewed pull request's checks, when the sweep has left none or an old one.`
8. `docs/surfaces.md` line 22 says `status --json` is read-only. Add to that sentence: "except that it reads a reviewed pull request's checks from GitHub, and saves that reading in the run's folder, when the sweep has left none or one older than 3 minutes (at most 3 reads of 8 seconds each)". Do not edit `docs/decisions/2026-11-29-forge-muster-merge.md` (a past decision; this plan's design records the change).
9. `engine/tests/test_progress.py`, test first: `test_recommended_says_a_check_that_did_not_pass`. Call `progress.told` as task 3's test `test_told_gives_each_state_its_own_words` in the same file does, with `got = ("recommended", "human", None, {"build": "open"}, 0.0)`, `decisions.for_run_card` monkeypatched to return `[{"id": "r1", "run_card": card, "kind": "build", "status": "open", "recommended": "merge", "head": "abc"}]` and `decisions.checks_of` monkeypatched to return, in turn: `{"head": "abc", "result": "the check engine did not pass", "at": now}` (the text ends `" · reviewed: merge · the check engine did not pass"` and the key ends `":the check engine did not pass"`); the same with `"result": "running"` (the text ends `" · reviewed: merge · checks running"`); with `"result": "passed"` (the text ends `" · reviewed: merge"` and the key ends `":passed"`); `None` (the text ends `" · reviewed: merge"` and the key ends `":None"`); and a failed result with `"at": now - 900` (the text ends `f" (read {progress.hm(now - 900)})"`).
10. `engine/muster/progress.py`, `told()`: in both `recommended` rows, after the `reviewed:` part: let `c = (decisions.checks_of(req) if req else None) or {}`; when `c.get("result") not in (None, "passed")` append `" · checks running"` when the result is `"running"`, else `f" · {c['result']}"`; then, when a result was appended and `now - c.get("at", now) >= 600`, append `f" (read {hm(c['at'])})"`. Make the result the last part of the key of both rows, so the chat message is edited when the checks change: `f"recommended:{m.get('recommended', 0)}:{c.get('result')}"` and `f"recommended:waiting:{c.get('result')}"`. Then update the key assertions of task 3's tests for the `recommended` rows if they compared the whole key.
11. Fixtures: in the three files under `engine/tests/contract/status/` add `"checks": null` between `"tool"` and `"release"` in every request object. `herdr/mods/forge/contract.test.js`: where it lists a request's keys, add `"checks"` at the same place (its assertion that a request's last key is `"release"` stays true). `docs/muster/reference.md`: where the keys of a request in `status --json` are described, add one sentence for `checks`, and say the reading is kept in `runs/<card>/checks.json`.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_status.py tests/test_progress.py tests/test_contract.py tests/test_orchestrator_build.py tests/test_orchestrator_merge.py tests/test_release.py tests/test_gateway.py tests/test_state_walk.py && node --test herdr/mods/forge/contract.test.js`

## Task 6
**Home groups a covered run by actor and prints the engine's words**

**Exists because:** `group()`, `runLine()`, `runLive()` and `homeRow()` in `herdr/mods/forge/model.js` decide from the old progress word (`run.state`), the requests, the terminal status and the pull request, so Home put work under Needs you that the engine said nobody needed (#426, #427, #428); and after task 3 a covered run's `state` is a run state name that `RUN_FLIGHT` does not hold.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js` (web Home imports `model.js`, so `home/*.test.js` must pass too)

**Takes from tasks 2, 3, 5:** per run in the status JSON: `run_state` (a state name such as `"asking"`, `"recommended"`, `"finished"`, `"working"`, `"releasing"`, `"live"`, or null when the engine's state table does not cover the run), `actor` (`"human"`, `"agent"`, `"session"`, `"coordinator"`, `"engine"`, `"cleanup"` or null), `why` (a short string or null), `state` (for a covered run equal to `run_state`, except the two final words `"archived"` and `"finished"`) and `text` (the whole sentence; for a reviewed pull request it already holds `reviewed: <verdict>` and the check result). **Gives:** nothing to later tasks.

**The rule.** A run object is "covered" when its `runState` is a non-empty string. For a covered run only `actor` decides the group; for any other run, and for a track with no run, every line of today's code runs unchanged.

**Steps, test first:**

1. Tests first, in `herdr/mods/forge/model.test.js`, beside the test `tracks with a run: a request or waiting needs you...` (about line 617) and built the way that test builds a track with a run (read it and the helpers it uses first):
   - (a) `covered run: the run's own agent answers a question, so it is In progress (#426)`: status run with `run_state: "asking", actor: "agent", state: "asking", text: "The run's own agent is answering a question"`, one open request on its card and an open, ready pull request: the group is `flight`.
   - (b) `covered run: the coordinator reviews, so it is In progress (#427)`: `run_state: "finished", actor: "coordinator", state: "finished"` and an open ready pull request: `flight`.
   - (c) `covered run: actor human is Needs you`: `run_state: "recommended", actor: "human"`: `needs`; with a terminal agent whose status is `working` on the track it is still `needs`.
   - (d) `covered run: a blocked terminal does not decide`: `run_state: "working", actor: "session"` and a terminal agent with status `blocked`: `flight`.
   - (e) `covered run: live is Done and shown once (#428)`: `run_state: "live", actor: "cleanup"` with its pull request merged and also in the merged list: the built Home items hold that pull request one time, under `done` (follow the test `a run whose PR is in the merged list leaves In progress...` near line 1020).
   - (f) `covered run: runLine prints the engine's text and adds no reviewed segment`: `text: "🟡 Your decision: PR #424 · Bean reviewed it · reviewed: merge · the check engine did not pass"` and a request with `recommended: "merge"`: `runLine(t)` deep-equals `["sandboxed run", <that text>]`.
   - (g) `a run that is not covered keeps every old rule`: the inputs of the existing test at line 617 with `run_state: null, actor: null` give the same groups as today.
   - (h) `runLive and ownsTree of a covered run`: `runLive` is true for the actors `human`, `session`, `engine`, `agent`, `coordinator` and false for `null` and `cleanup`; `ownsTree` of a covered run whose pull request is merged is true at `runState: "releasing"` and false at `runState: "merged"` (read `ownsTree`'s existing test near line 930 for its arguments).
2. Run the Verify command: the new tests fail.
3. `runs()` (about lines 170-182): in the mapped object add `runState: str(r.run_state), actor: str(r.actor), why: str(r.why),` (`str` is the file's own helper; read it and use it as `step: str(r.step)` does).
4. Below `RUN_FLIGHT` (line 81) add:

```js
// A run the engine's state table covers says itself who must act (status key actor): nothing else decides for it.
export const covered = (r) => !!r && typeof r.runState === "string" && r.runState !== "";
const ACTS = new Set(["engine", "session", "agent", "coordinator"]); // someone other than the human is at work
```

5. `runLive` (line 86) becomes: `export const runLive = (r) => covered(r) ? r.actor === "human" || ACTS.has(r.actor) : <today's expression>;`.
6. `ownsTree` (line 88): replace its `r.state === "deploying"` with `(covered(r) ? r.runState === "releasing" : r.state === "deploying")`. Change nothing else in it.
7. `runLine(t)` (lines 101-106): add as its first statements `const r0 = t.run, p0 = t.progress?.total ? t.progress : r0.tasks;` and `if (covered(r0)) return [r0.lockedIn ? "sandboxed run" : "not locked in", r0.blocked ? "blocked: " + r0.blocked : null, p0?.total ? "task " + Math.min(p0.done + 1, p0.total) + " of " + p0.total : null, r0.text || r0.why].filter(Boolean);` (no step segment and no `reviewed:` segment: the engine's text holds them). Leave the rest as it is.
8. `group(t)` (lines 107-116): add as its first statement

```js
  if (covered(t.run)) return t.run.actor === "human" ? "needs" : ACTS.has(t.run.actor) ? "flight" : "done"; // null or cleanup: an end state, or live and waiting only for cleanup
```

   `group()` is called at about lines 367 and 482; `items[t.group === "hold" ? "flight" : t.group]` at about lines 463 and 483 puts the track in its list. A pull request is shown once because of the set `seenPr` (line 464 adds `t.pr.url`; the merged-list loop near line 506 skips a URL in it): confirm with test (e) that a covered track with group `done` adds its pull request to `seenPr` like any other track, and change that loop only if test (e) fails.
9. `chip(t)` (line 132): where it returns `t.run.state`, return `covered(t.run) ? t.run.runState : t.run.state`.
10. The word `finished`. Before this plan a run's `state` was `"finished"` only when cleanup had seen the merge (the chat message's final key), and three places read it as "this run is over". Now a covered run in the state `finished` (its pull request waits for a review) has that same word. Add below `covered`: `const over = (r) => r.state === "finished" && !(covered(r) && r.runState === "finished"); // the final key of a run cleanup resolved, not the state finished`. Use it at line 357 (`r.state !== "finished"` becomes `!over(r)`) and at line 469 (`t.run.state !== "finished"` becomes `!over(t.run)`). At line 477, `RUN_SETTLED.has(run.state)` becomes `(covered(run) ? !runLive(run) : RUN_SETTLED.has(run.state))`. Test first: (i) `covered run in the state finished stays on its track`: through the same builder that test (b) uses, a status run with `run_state: "finished", actor: "coordinator", state: "finished"` on a worktree's branch gives a track whose `run` is not null and whose group is `flight`; and a run with `run_state: "live", actor: "cleanup", state: "finished"` (resolved) is dropped from the track as today.
11. `homeRow` (line 542): the line `const ask = it.requests?.length || it.run.state === "waiting" || it.run.blocked, busy = RUN_FLIGHT.has(it.run.state);` becomes `const cov = covered(it.run), ask = cov ? it.run.actor === "human" : it.requests?.length || it.run.state === "waiting" || it.run.blocked, busy = cov ? ACTS.has(it.run.actor) : RUN_FLIGHT.has(it.run.state);`.
12. Run the Verify command. An existing test that reads a fixture run from `engine/tests/contract/status/*.json` may now see a covered run: where its expected value changes because the run is covered, set it to what the rule above gives and add a one-line comment that the engine's actor decides. Change no test of a run that is not covered.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/contract.test.js && node --test home/*.test.js`

## Task 7
**The walk proves actor and words at every state**

**Exists because:** a table change is only proved by a walk through real code (`docs/learnings.md`, section `one-run-state`); without it a state whose words or actor are wrong ships unseen, as the send-back states did.

**Model:** sonnet

**Files:** `engine/tests/test_state_walk.py`

**Takes from tasks 1, 3:** `states.acts(state, actor, facts)` and `states.why(state, actor)` in `engine/muster/states.py` (`acts` returns `"human"`, `"agent"`, `"session"`, `"coordinator"`, `"engine"`, `"cleanup"` or None; `why` returns a string, or None for an unknown pair); `progress.state(run_card, now, waits, ref, archived, got=None)` in `engine/muster/progress.py`, which for `got = (state, row_actor, problem, facts, age)` with a state returns `(key, text, final)` whose key's first word (before `:`) is the state's name, except the two final keys `"archived"` and `"finished"`. **Gives:** nothing.

**Steps, test first:**

1. Read `engine/tests/test_state_walk.py` whole. The walks assert a run's state through `state_of(cid)` (line 89, used about 60 times):

```python
def state_of(cid):
    """The run's state as the table reads its records, which must fit one state with no problem."""
    facts = states.facts(states.read(cid, states.board()))
    name, _, problem = states.name(facts, 0)
    assert problem is None, (name, problem, facts)
    return name
```

   (`at(card, want)` near line 81 is only the setup check of the xfail walks; do not use it.)
2. Add a module-level `SEEN = set()` and a helper `says(cid, name, row_actor, facts)`. In `state_of` rename the `_` to `row_actor` and call `says(cid, name, row_actor, facts)` right before `return name`. `says` is:

```python
def says(cid, name, row_actor, facts):
    """The engine's one answer at this state: who acts, why, and words that fit both."""
    import time

    from muster import conversation, decisions, progress

    actor = states.acts(name, row_actor, facts)
    assert actor in ("human", "agent", "session", "coordinator", "engine", "cleanup", None), actor
    why = states.why(name, actor)
    assert isinstance(why, str) and why, (name, actor)
    waits = progress.needs(decisions.open_requests()).get(cid, [])
    got = (name, row_actor, None, facts, 0.0)
    key, text, _ = progress.state(cid, time.time(), waits, conversation.load(cid), False, got=got)
    assert isinstance(text, str) and text, (name, key)
    assert "no question open" not in text, (name, text)
    if key.split(":", 1)[0] not in ("archived", "finished"):  # the two final keys of a chat message that ended
        assert key.split(":", 1)[0] == name, (name, key, text)
    if actor == "human" and name in ("asking", "launch-failed", "finished-skipped", "recommended"):
        assert "Your decision" in text, (name, text)
    if actor != "human":
        assert "Your decision" not in text, (name, actor, text)
    SEEN.add((name, actor))
```

   If the module already imports one of those names at its top, use the top-level import and drop it from the function.
3. Add, as the last test of the file (pytest runs a file's tests in order), `test_the_walk_saw_who_acts`: assert `("asking", "human") in SEEN`, `("recommended", "human") in SEEN`, `("finished", "coordinator") in SEEN` and `len(SEEN) >= 10`. Add no new walk: the two refined pairs that a walk may not reach (`("asking", "agent")`, `("recommended", "engine")`) are proved by the unit tests of tasks 1 and 3, and `says` checks them whenever a walk does reach them.
4. Run the Verify command. If an assertion of `says` fails, the table and the words differ: report the state and the two values in your final message and stop; do not weaken the assertion and do not edit files outside this task.

**Verify:** `bash scripts/test-engine.sh tests/test_state_walk.py tests/test_states.py`

## Not in this plan

- An engine record for Full access work: issue #439, designed after this is proved in real runs.
- #430, #431, #433, #436, #438: other causes, their own issues.
- Removing the old ladder of `progress.state()`: it still serves runs the table does not cover, until phase 8 deletes the old builder.
