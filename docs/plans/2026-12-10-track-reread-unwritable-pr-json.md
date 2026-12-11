# Plan: `track.reread` survives an unwritable `pr.json` (#460)

Goal: when `runs/<card>/pr.json` cannot be saved (a full disk, a read-only folder), `track.reread` does not raise. Its two callers finish their work. And the old reading that stays in `pr.json` does not make a new Merge card on every flush.

**Design:** `docs/decisions/2026-12-10-track-reread-unwritable-pr-json.md`

Branch: `fix/track-reread-unwritable-pr-json`

Verify the whole feature (from the worktree root):

`awk '/^~~~~sh$/{f=1;next} /^~~~~$/{f=0} f' docs/decisions/2026-12-10-track-reread-unwritable-pr-json.md | bash && scripts/test-engine.sh tests/test_track_merge.py tests/test_track_sweep.py && engine/.venv/bin/ruff check engine/muster engine/tests`

The `awk` part takes the design's script out of the design file and runs it. The script exits 1 while the bug is there and 0 when it is fixed. Today it prints two `FAIL` lines and exits 1.

## Why custom code, and no new package

- Inspected: `engine/muster/track.py` (`reread` at line 402, `read_pr` at lines 408-442, `ask_merge` at lines 501-516, `sweep` at lines 519-539), `engine/muster/core.py` (`save_json` at line 375, `log` at line 134), `engine/muster/decisions.py` (`transition` at line 111 and its audit step, `for_run_card` at line 183, `obsolete` at lines 365-401, `_merge` and its `stop` at lines 1215-1232, `execute` at lines 849-865), `engine/muster/inbox.py` (`stale` at line 164, `sweep` at line 187), `engine/tests/test_track_merge.py`, `docs/learnings.md`.
- The fix is two guards in code muster already owns. Python's `try/except` and the standard library's `contextlib.suppress` are the whole tool. No package does this, and none is needed.
- Every part was built in a scratch copy of this branch before this plan was written. All tests named below passed there with the code below. Each new test failed without its part of the code. The design's script printed two `ok` lines and exited 0.

## The ruling, and why a second guard is in this plan

- The design rules: the `OSError` guard belongs in `track.reread` only. Task 2 does that. The callers `decisions.obsolete` and `decisions._merge` do not change.
- A reviewer found that this guard alone makes a new bug (checked against the code; it is true). When `pr.json` cannot be saved, the old `ready` reading at head `h1` stays. `inbox.sweep` then marks the dead request stale, through `decisions.obsolete`. The next `track.sweep` still reads `ready` at `h1`: `read_pr` cannot save a new reading either (`track.py:430-441`). `ask_merge` skips stale requests (`track.py:505-507`), so it makes a new card. One flush gives one more stale card. Today `obsolete` raises, so nothing goes stale and only one card exists.
- So Task 1 adds a guard in `ask_merge`: a reading older than the moment this head's newest request went stale makes no new card. That is a different rule, in a different function. It does not move the `OSError` guard out of `track.reread`. It keeps the rule the Full access record already states: no new request each minute (`docs/decisions/2026-12-09-full-access-engine-record.md:97`).
- Task 1 comes first so that no commit on this branch has the new bug.

## Task 1

**`ask_merge` makes no new card from a reading older than this head's dead request**

**Exists because:** when `pr.json` cannot be saved, the saved `ready` reading never changes, so each sweep after the request goes stale makes one more Merge card; without this guard Task 2 turns #460 into one new card on every flush.

**Model:** `sonnet`

**Files:**
- `engine/muster/track.py` (add `ended_at` above `ask_merge`; change the start of `ask_merge`, lines 501-507)
- `engine/tests/test_track_merge.py` (add `import time`; add one test; change the clock in one test)

**Interfaces:** `track.ask_merge(card, run, pr)` keeps its name, arguments and return value (`None`). `pr` is the saved reading from `track.pr_of(card)`; its `at` is the time the reading was taken, on the `time.time()` clock in production (`track.sweep` passes `time.time()`). New `track.ended_at(req) -> float`: the `at` of the last audit step named `stale` in the request, else `0`. `decisions.transition` writes that audit step (`decisions.py:118`). `decisions.for_run_card(card, "build")` returns requests newest first (`decisions.py:183-187`).

**Pattern to follow:** the guard `ask_merge` already has (`engine/muster/track.py:505-507`), which reads `decisions.for_run_card(card, "build")` and returns early. The test follows `test_a_ready_pull_request_gets_one_merge_request` in `engine/tests/test_track_merge.py`: its `gh` fixture, `sweep` and `builds` helpers. The clock change follows `docs/learnings.md:267`: when a test's fake clock meets a real `time.time()` stamp, set the fake clock from `time.time()`.

### Steps, test first

1. In `engine/tests/test_track_merge.py`, change the first import line `import json` to these two lines. Keep the imports sorted: ruff checks them in CI.

```python
import json
import time
```

2. In the same file, add this test directly after `test_a_stale_request_at_the_same_head_does_not_block_a_new_one` (it starts near line 285):

```python
def test_a_reading_older_than_a_dead_request_makes_no_new_card(gh):
    sweep()
    (req,) = builds()
    decisions.transition(req["id"], ("open",), "stale", outcome="Not shown: the pull request is CLOSED")
    sweep(NOW + 1)  # the reading of NOW is still fresh: it was taken before the request went stale
    assert [r["status"] for r in builds()] == ["stale"]
```

3. Run `scripts/test-engine.sh tests/test_track_merge.py`. The new test must fail: `builds()` holds a new `open` request next to the `stale` one. If it passes, stop: the test is wrong.

4. In `engine/muster/track.py`, add this function directly above `def ask_merge(card, run, pr):` (line 501), with two blank lines around it:

```python
def ended_at(req):
    """When the request went stale: the time of its last stale step in the audit trail, else 0."""
    return max((a.get("at") or 0 for a in req.get("audit") or [] if a.get("step") == "stale"), default=0)
```

5. In `ask_merge`, replace these three lines (lines 505-507):

```python
    if any(r.get("head") == pr.get("head") and r.get("status") in ("open", "answered", "executing", "done")
           for r in decisions.for_run_card(card, "build")):  # a failed one is handed back, a stale one is gone: neither blocks
        return
```

   with these lines:

```python
    found = decisions.for_run_card(card, "build")  # newest first
    if any(r.get("head") == pr.get("head") and r.get("status") in ("open", "answered", "executing", "done")
           for r in found):  # a failed one is handed back, a stale one is gone: neither blocks
        return
    last = next((r for r in found if r.get("head") == pr.get("head")), None)
    if last and last.get("status") == "stale" and ended_at(last) >= (pr.get("at") or 0):
        return  # the reading is older than this head's dead request: one that could not be saved (#460) asks nothing
```

   Why "the newest request at this head": `decisions.back(..., "stale")` (`decisions.py:1393-1398`) ends a request stale and makes a fresh card at the same head. If that fresh card later fails, the newest request at the head is the failed one, so the guard does not hold, and `ask_merge` makes a new card as it does today.

6. Run `scripts/test-engine.sh tests/test_track_merge.py` again. The new test now passes. One old test now fails: `test_a_stale_request_at_the_same_head_does_not_block_a_new_one`. It fails because it mixes clocks, not because the rule is wrong: `decisions.stale_others` stamps the stale step with the real `time.time()` (about 1.8e9), and the test's sweeps use the fake `NOW + 5000` (about 1e6). So every reading looks older than the stale step. In production both come from `time.time()`.

7. In that test, change only its last loop. Replace:

```python
    gh.pr["isDraft"] = False
    for i in range(3):
        sweep(NOW + 5000 * (i + 1))
    assert sorted(r["status"] for r in builds()) == ["open", "stale"]
```

   with:

```python
    gh.pr["isDraft"] = False
    for i in range(3):  # on the clock the stale step was stamped with: the readings are newer than it
        sweep(time.time() + 5000 * (i + 1))
    assert sorted(r["status"] for r in builds()) == ["open", "stale"]
```

   The test still proves its rule: a stale request at the same head does not block a new one once a newer reading says the pull request is ready.

8. Run the Verify command below. It must pass.

**Verify:** `scripts/test-engine.sh tests/test_track_merge.py tests/test_track_sweep.py && engine/.venv/bin/ruff check engine/muster engine/tests`

## Task 2

**Guard the `pr.json` save and its log line in `track.reread`, and test both callers and the flush loop**

**Exists because:** without the guard, a full disk or an unwritable run folder makes `decisions.obsolete` raise, so the inbox sweep skips the stale move of a refused Full access build (#460).

**Model:** `sonnet`

**Files:**
- `engine/muster/track.py` (add `import contextlib`; change `reread`, lines 402-406)
- `engine/tests/test_track_merge.py` (add `import errno`; add one helper and four tests)

**Interfaces:** `track.reread(card)` keeps its name, its argument and its return value (`None`). It now never raises `OSError`. When the save fails, it writes one line to the `track` log. When that log write fails too (the same full disk), it drops the line and returns. The callers `decisions.obsolete` and `decisions._merge` do not change. This task leans on the guard in `track.ask_merge` that Task 1 adds: a reading older than this head's newest stale request makes no new card. If `ask_merge` in `engine/muster/track.py` has no line that calls `ended_at(last)`, stop: Task 1 is not in, and the flush test below will fail.

**Pattern to follow:** `track.read_pr`, in the same file (`engine/muster/track.py:438-441`), guards the same kind of save:

```python
    try:
        core.save_json(path, {**saved, "tried": now})
    except OSError as error:
        core.log("track", f"{card}: pull request try not saved: {error}")
```

The log write is guarded too, because `core.log` (`engine/muster/core.py:134-139`) appends to `<data dir>/logs/track.log` on the same disk and has no guard of its own. On a full disk it raises `OSError` as well. The guard uses `contextlib.suppress(OSError)`, as `engine/muster/adhoc.py:1192` does.

The tests follow `engine/tests/test_track_merge.py`: its `gh` fixture, its `sweep`, `builds` and `answered` helpers, and the test `test_a_request_that_no_longer_stands_makes_the_next_sweep_read_the_pull_request_again`. Log checks follow `engine/tests/test_bridge.py:280` (`core.log_path("bridge").read_text()`).

### Steps, test first

1. In `engine/tests/test_track_merge.py`, add `import errno` as the first import line, above `import json`. The imports then read `errno`, `json`, `time`, in that order. Keep them sorted: ruff checks them in CI.

2. In the same file, add this helper and these four tests directly before `def tap(capsys, req):` (near line 139). They use `answered`, which is defined later in the file; that is fine, because Python looks it up when the test runs.

```python
def disk_full_for_pr_json(monkeypatch):
    """core.save_json fails for runs/<card>/pr.json only, as on a full disk; every other file saves."""
    real = core.save_json

    def save(path, data):
        if path.name == "pr.json":
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(path, data)

    monkeypatch.setattr(core, "save_json", save)


def test_an_unwritable_pr_json_does_not_stop_a_dead_request_from_ending(gh, monkeypatch):
    sweep()
    (req,) = builds()
    gh.pr["state"] = "CLOSED"
    disk_full_for_pr_json(monkeypatch)
    assert "CLOSED" in decisions.obsolete(req)
    assert track.pr_of(CARD)["at"] == NOW  # the old reading stays: the save did not happen
    assert f"{CARD}: pull request reread not saved" in core.log_path("track").read_text()


def test_a_full_disk_that_also_fails_the_log_does_not_stop_a_dead_request_from_ending(gh, monkeypatch):
    sweep()
    (req,) = builds()
    gh.pr["state"] = "CLOSED"
    disk_full_for_pr_json(monkeypatch)

    def log(name, line):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(core, "log", log)
    assert "CLOSED" in decisions.obsolete(req)


def test_an_unwritable_pr_json_does_not_stop_a_refused_tap_from_ending(gh, monkeypatch):
    req = answered(gh)
    gh.pr["state"] = "CLOSED"
    disk_full_for_pr_json(monkeypatch)
    decisions.execute(req["id"])
    done = decisions.load(req["id"])
    assert done["status"] == "failed" and "CLOSED" in done["outcome"] and gh.merges == []
    assert f"{CARD}: pull request reread not saved" in core.log_path("track").read_text()
    decisions_log = core.log_path("decisions")  # execute caught nothing: no OSError line, or no log at all
    assert not decisions_log.exists() or "OSError" not in decisions_log.read_text()


@pytest.mark.parametrize("change", [{"state": "CLOSED"}, {"isDraft": True}, {"headRefOid": "h2"}])
def test_an_unwritable_pr_json_makes_no_new_card_on_each_flush(gh, monkeypatch, change):
    sweep()
    gh.pr.update(change)
    disk_full_for_pr_json(monkeypatch)
    for i in range(4):  # one flush: the inbox sweep stales the dead request, then the track sweep reads the pull request
        for req in decisions.open_requests():
            inbox.stale(req)
        sweep(time.time() + 1000 * (i + 1))
    assert [(r["head"], r["status"]) for r in builds()] == [("h1", "stale")]
```

   What each test covers:
   - the first: the `decisions.obsolete` caller (`decisions.py:391-394`) returns its reason, and the save failure is logged;
   - the second: the reviewer's full-disk case, where the log write fails as well;
   - the third: the `decisions._merge` caller (`decisions.py:1226-1231`); today `decisions.execute` catches the `OSError` with a broad `except Exception`, writes a false `execute <id>: OSError(...)` line to the `decisions` log, and runs `fail` a second time;
   - the fourth: the reviewer's loop: a closed, draft or moved pull request with an unwritable `pr.json` ends with one stale card after four flushes, and no new card. The flush order (inbox, then track) is the one `inbox.sweep` and `track.sweep` run in.

3. Run `scripts/test-engine.sh tests/test_track_merge.py` from the worktree root. All six new test cases must fail:
   - the first, second and fourth with `OSError: [Errno 28] No space left on device` raised out of `decisions.obsolete`;
   - the third with `FileNotFoundError` on `.../logs/track.log` (no line was logged).

   If one passes now, stop: the test is wrong.

4. In `engine/muster/track.py`, add `import contextlib` as the first import line, above `import fcntl` (line 2).

5. In the same file, replace `reread` (lines 402-406) with this:

```python
def reread(card):
    """Mark the saved pull request reading old, so the next sweep reads GitHub again. Never raises OSError: a save that
    fails (a full disk, an unwritable run folder) is logged, and a log that fails too (the same full disk) is dropped.
    The old reading then stays, and ask_merge's stale check keeps it from making a new card each sweep (#460)."""
    path = runs.run_dir(card) / "pr.json"
    if path.exists():
        try:
            core.save_json(path, {**pr_of(card), "at": 0, "tried": 0})
        except OSError as error:
            with contextlib.suppress(OSError):  # the log is on the same disk
                core.log("track", f"{card}: pull request reread not saved: {error}")
```

   Do not change `decisions.obsolete` or `decisions._merge`. The design puts the `OSError` guard in `track.reread` only.

6. Run the Verify command below. It must pass. It runs three checks in order:
   - the design's own script (taken out of `docs/decisions/2026-12-10-track-reread-unwritable-pr-json.md` by `awk`), which must print two `ok` lines and exit 0;
   - the whole files `tests/test_track_merge.py` and `tests/test_track_sweep.py`, so the old track tests still pass;
   - ruff on the engine's code and tests, as CI runs it (`.github/workflows/ci.yml:56`).

**Verify:** `awk '/^~~~~sh$/{f=1;next} /^~~~~$/{f=0} f' docs/decisions/2026-12-10-track-reread-unwritable-pr-json.md | bash && scripts/test-engine.sh tests/test_track_merge.py tests/test_track_sweep.py && engine/.venv/bin/ruff check engine/muster engine/tests`

## Not in this plan

- Guards in `decisions.obsolete` or `decisions._merge` around their `track.reread` calls. The design puts the `OSError` guard in `track.reread` only, and after Task 2 that call cannot raise `OSError`.
- `track.read_pr` already guards its saves and keeps the old reading when they fail. Task 1's guard covers what that old reading would ask for.

## Followed

- `docs/decisions/2026-12-10-track-reread-unwritable-pr-json.md`: the root cause, the ruling (`OSError` guard in `track.reread` only, `try/except OSError` and log), and its script.
- `docs/decisions/2026-12-09-full-access-engine-record.md:97`: `ask_merge` makes no new request each minute. Task 1 keeps that rule when `pr.json` cannot be saved.
- `docs/decisions/2026-12-10-one-stored-run-state.md` touches `decisions._merge` and its `track.reread` call. This plan does not change that code, only what `track.reread` does under it.
- `docs/learnings.md:267`: a test's fake clock that meets a real `time.time()` stamp is set from `time.time()`. Task 1 step 7 and Task 2's flush test do this.
- `docs/learnings.md:479`: grep every caller when adding a guard. That is why Task 2 tests both callers of `track.reread`.
