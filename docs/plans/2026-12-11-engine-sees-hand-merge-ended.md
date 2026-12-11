# The engine sees a hand merge of a stopped run, and status dates it

**Design:** `docs/decisions/2026-12-11-engine-sees-hand-merge-ended.md`

Goal: Closes #499 and #500 in the engine only.

Branch: `fix/engine-sees-hand-merge-ended`

Whole-feature verify: `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && bash hooks/glossary.test.sh && node --test herdr/mods/forge/contract.test.js`

The pull request body has `Closes #499` and `Closes #500`.

Commits: one per task, plain words, no AI attribution of any kind (root `AGENTS.md`). Engine rules: `engine/AGENTS.md`. Never run pytest from the repository root. Follows PR #491: `MERGED_OUTSIDE` and the rows `finished > merged` etc. in `engine/muster/states.py` MOVES, `outside()` in the same file, the walks `merged_outside()` / `test_finished_to_merged_outside` in `engine/tests/test_state_walk.py` (around line 1171), and `engine/tests/test_outside.py`.

## Task 1

**A stopped run whose pull request merged on GitHub moves to merged**

- **Exists because:** `outside()` returns early for every end state, so a stopped run merged by hand stays `stopped` and Home (since PR #497) shows it not merged (#499).
- **Model:** opus
- **Files:** `engine/muster/states.py`, `engine/tests/test_state_walk.py`, `engine/tests/test_outside.py`.
- **Interfaces:** `states.MOVES` gains `("stopped", "merged", MERGED_OUTSIDE)`. `outside(card, cards)` keeps its signature.

Steps, test first:

1. In `engine/tests/test_state_walk.py`, beside `test_revising_to_merged_outside`, add `test_stopped_to_merged_outside`, decorated `@walks("stopped", "merged")` like the other walks: start from the fixture `stopped` (line 965, built from `asking > stopped`); if its run has no pull request that `release.pr_of(card, runs.load(card))` finds, give it one the way the fixtures of `finished_run` do (a draft pull request in `p["gh"]` and the pipeline state's `pr`), then `merged_outside(p)` and assert the stored state is `merged` and the read state agrees (`states.name(states.facts(states.read(card, states.board())), 0)[0] == "merged"`), and no build request is left open or answered. The walk-coverage test of that file must see the new row.
2. In `engine/tests/test_outside.py` add `test_a_stopped_run_asks_github_every_tenth_minute`, copying `test_a_finished_run_asks_github_every_tenth_minute_after_an_hour` but with a stopped run whose `since` is recent (inside the first hour): at a minute not divisible by 10 no call, at one divisible by 10 one call.

Implementation in `engine/muster/states.py`:

- MOVES: add `("stopped", "merged", MERGED_OUTSIDE),` after `("recommended", "merged", MERGED_OUTSIDE),`.
- Next to `ASKS`: `ENDED_ASKS = ("stopped",)  # end states whose pull request can still merge by hand: read at the slow cadence only (#499)`.
- `outside()`: the end-state early return skips a state in `ENDED_ASKS`; the url is read when the state is in `ASKS + ENDED_ASKS`; the cadence line becomes: a state in `ENDED_ASKS` reads GitHub only when `int(now // 60) % 10 == 0`; the others keep today's rule. Update its docstring.
- For a state in `ENDED_ASKS`, `outside()` acts only on `MERGED`: a CLOSED pull request or a newer one on the branch records no problem and clears none (a stopped run's draft is often closed by hand; the run is meant to end). A hand Archive of a stopped run now reaches the archive check and moves it `any > gone`: keep that, and assert it in a test in `engine/tests/test_outside.py`.
- `note_merged` (`engine/muster/effects.py:89`) already makes a done build request whose outcome starts "✅ Merged", so `build_fact` reads `merged` even for a run with no build request before. But `build_fact` returns `waiting` first when pipeline.json has `merging` set (`states.py` ~173): check whether a run stopped from `deciding-merge` keeps `merging` (`grep -n merging engine/muster/pipeline.py`; `halt`). If it does, `note_merged` also clears `merging` in pipeline.json for that run (through the module that writes pipeline.json, not by hand), and add a second walk from `deciding-merge > stopped` then merged outside.
- Run `bash scripts/test-engine.sh tests/test_move_crash_walk.py` too: its pairs come from MOVES; give `stopped > merged` its crash coverage as the other `> merged` outside rows have it.
- If after the move the read state is not `merged` (the `merged` row's `when` requires the run card in `HELD` and the step in `AFTER`, while a stopped run has step `stopped`), add to the `merged` row a `when` that a stopped run with the build fact `merged` matches (`{"kind": PIPE, "card": ("blocked",), "step": ("stopped",), "build": ("merged",)}`), and narrow the `stopped` row so it no longer matches that mix: `name()` (states.py, around line 287) refuses a mix two rows match (`len(found) != 1` is "illegal"), so give the `stopped` row's `when` a `"build"` key listing every value of `FACTS["build"]` except `"merged"`. Do not change any other row. Run `bash scripts/test-engine.sh tests/test_state_walk.py tests/test_outside.py tests/test_github_walk.py tests/test_states.py` (drop a file that does not exist) to catch a row that now reads differently.

**Verify:** `bash scripts/test-engine.sh tests/test_state_walk.py tests/test_outside.py tests/test_move_crash_walk.py`

## Task 2

**status dates a run no earlier than its last state move**

- **Exists because:** a hand merge moves the stored state but touches no activity file, so `updated_at` stays old and Home's 7-day Done window hides the merge (#500).
- **Model:** sonnet
- **Files:** `engine/muster/status.py`, `engine/tests/test_status.py`.
- **Interfaces:** `status --json` key `updated_at` (seconds, int) keeps its name and type; surface API stays 3.

Steps, test first:

1. In `engine/tests/test_status.py` add a test (no test there reads `updated_at` yet: follow the fixture and the `status.entry`/`status --json` call of the nearest test that builds a Sandboxed run; set `since` with `with states.lock(card): states.write_state(card, since=...)`, seconds as `time.time()` gives; age the activity files under the run's activity folder (`progress.activity(card)`) with `os.utime`): a run whose activity files are old (set their mtime with `os.utime` to 8 days ago) and whose run.json `state.since` is now; assert the run's `updated_at` is `int(since)`. And a run with no dict `state` keeps today's value.
2. `engine/muster/status.py`: add
   ```python
   def moved_at(rec):
       """The time of the run's last state move (run.json state.since), 0 with none: a hand merge touches no activity file (#500)."""
       state = rec.get("state")
       return int(state.get("since") or 0) if isinstance(state, dict) else 0
   ```
   and use `max(..., moved_at(rec))` in `entry()` (`updated = int(max(max(times.values(), default=file.stat().st_mtime), moved_at(rec)))`) and in `ours()` (`"updated_at": int(max(last.get("at") or 0, file.stat().st_mtime, moved_at(rec)))`).
3. `docs/muster/reference.md` (around line 607) defines `updated_at`: add that it is never older than the run's last state move. The contract fixtures under `engine/tests/contract/status/` hold values only: leave them, and run `node --test herdr/mods/forge/contract.test.js`. Known and accepted: `adopt()` gives an old run its first state with `since` = adopt time, so such runs read fresh once after the deploy that adopts them.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py`
