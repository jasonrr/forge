# Plan: a reopened pull request is paged again (issue #225)

Goal: muster closes an idle page when its pull request closes. When the human then opens that pull request again, and
the agent has not moved, muster pages the human again, within about 10 minutes. While the pull request stays closed and
the agent has not moved, muster does not page again.

**Design:** `docs/decisions/2026-12-11-a-reopened-pull-request-is-paged-again.md`

Branch: `fix/a-reopened-pull-request-is-paged-again`

Verify the whole feature: `bash scripts/test-engine.sh tests/test_runs.py tests/test_revision_retry.py`

## Why this plan writes a few lines and adds no dependency

- Does it need to exist? Yes. The `"paged"` mark stays in `idle.json` after the pull request closes
  (`engine/muster/adhoc.py:231-235`). `reconcile` then never pages again (`engine/muster/adhoc.py:366-368`).
- Does it exist already? Yes, for a run that was sent back. `stall` (`engine/muster/adhoc.py:477-479`) holds its page
  while `ended(run)` says that the pull request is closed. `deliver` already clears `idle.json` for that run. This plan
  copies both parts to the ad-hoc run's first build. It reuses `ended`, `read_idle` and `core.save_json`.
- No package fits. This is muster's own state file and its own clock. `states.outside` (`engine/muster/states.py:859`)
  also reads pull requests, but not for an unfinished ad-hoc run.
- Cost to own: one more key, `"ended"`, in the existing `idle.json`, and one `if` in `reconcile`. There is no new file
  and no new record, as the design asks.
- Records followed: `docs/decisions/2026-12-11-engine-watches-github.md` (only a run with no role and no pipeline has
  this fault) and `docs/learnings.md` ("idle is a persisted first-seen time of an unchanged fingerprint").

## What the review found, checked against the code

1. **An old pull request on a reused branch name stopped every page. True, fixed.** `ended(run)` reads every pull
   request of the branch name. So `reconcile` now asks it only when `idle.json` has the `"ended"` mark. Only `deliver`
   writes that mark, and only after `end_wait` saw a pull request end after this run's page opened. All other runs are
   paged as today. A test holds this.
2. **An archived run card lost its revision clock. True that the file was deleted, fixed.** An archived run card now
   keeps `idle.json`, as today. The second nudge could not follow directly, because `stall` queues nothing unless the
   run card is `done`. A test holds this.
3. **A failed `gh` call skips the later steps of the flush. True, and harmless.** The call is now made only for a run
   with the `"ended"` mark, when a page is due. The skipped `drain(card)` has nothing new to deliver, because
   `reconcile` raised before it queued the page, and the flush already drained once. The skipped `closed=True` patch
   needs a `done` or `archived` run card, and `reconcile` gets this far only for a `ready` one. The next flush asks
   again. A test holds this.

Proof done while planning, in a copy of `engine/`: the first two tests of Task 1 fail on the current code. With change
A alone, they fail, and so does `test_a_closed_pull_request_closes_the_idle_page_once` in
`tests/test_revision_retry.py`. With changes A and B, all pass: `tests/test_runs.py`, `tests/test_revision_retry.py`,
`tests/test_state_walk.py`, `tests/test_track_walk.py`, `tests/test_github_walk.py`, `tests/test_role_runs.py`, and the
debugger's own test for the fault.

## Task 1

**An idle page that closed with its pull request comes back when the pull request is open again**

**Exists because:** with the `"paged"` mark kept, a reopened pull request is never paged. With the mark only cleared,
muster pages again and again about a closed pull request. Both changes must land together.

**Model:** `sonnet`

**Files:**

- `engine/tests/test_runs.py` (one helper, four tests)
- `engine/muster/adhoc.py` (`deliver`, `reconcile`)
- `docs/muster/reference.md` (one sentence)

**Interfaces:** no signature changes. `idle.json` of an ad-hoc run gains the key `"ended": true`. `deliver` writes it
and `reconcile` reads it. `reconcile` calls the existing `ended(run)` in the same file. It returns `None` when a pull
request is open or there is none, else the time the last one closed. It raises `core.CommandError` when `gh` fails;
`runs.flush` catches and logs that, and the next flush asks again.

**Pattern followed:** `stall` in `engine/muster/adhoc.py`:

```python
    if events.status(card) != "done" or ended(run) is not None:
        core.save_json(path, {**idle, "since": int(time.time())})  # it can be reopened: look again after IDLE_AFTER
        return
```

### Step 1: write the tests

In `engine/tests/test_runs.py`, put this right before `test_missed_callback_a_gone_pane_blocks_the_run_card`. All names
it uses are already in that file.

```python
def closed_under_the_idle_page(board, run1):
    """The idle page opened, then its pull request closed: muster closed the page. Returns ten_minutes_on()."""
    board.update(agent="idle", prs=[PR], dirty=" M a.py\n")
    idle = run1 / "idle.json"

    def ten_minutes_on():
        idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
        runs.flush()
        runs.flush()

    runs.flush()
    ten_minutes_on()
    assert board["cards"] == {CARD: "ready", "t_wait1": "blocked"}
    closed_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 5))  # after the page opened
    board["prs"] = [PR | {"state": "CLOSED", "closedAt": closed_at}]
    runs.flush()
    assert board["cards"]["t_wait1"] == "archived" and not (run1 / "muster-wait").exists()
    return ten_minutes_on


def test_a_reopened_pull_request_is_paged_again(board, run1):
    """Issue #225: the pull request closed under the idle page and opened again, and the agent never moved."""
    ten_minutes_on = closed_under_the_idle_page(board, run1)
    ten_minutes_on()
    assert board["blocks"] == {"t_wait1": 1}  # nobody is asked while it stays closed
    board["prs"] = [PR]  # the human reopens it
    ten_minutes_on()
    assert board["cards"]["t_wait2"] == "blocked" and board["blocks"] == {"t_wait1": 1, "t_wait2": 1}
    assert block_text(board, "t_wait2") == ("The agent has been idle for 10 minutes and is not finished: "
                                            "some changes are not committed.")
    ten_minutes_on()
    assert board["blocks"] == {"t_wait1": 1, "t_wait2": 1}  # once per reopen


def test_a_failed_github_read_delays_the_page_of_a_reopened_pull_request(board, run1):
    """Unknown is not closed and not open: no page, and the next flush asks again."""
    ten_minutes_on = closed_under_the_idle_page(board, run1)
    board.update(prs=[PR], gh_fail=2)
    ten_minutes_on()  # two flushes, one failed read each
    assert board["gh_fail"] == 0 and board["blocks"] == {"t_wait1": 1} and files(run1, "outbox") == []
    runs.flush()
    assert board["blocks"] == {"t_wait1": 1, "t_wait2": 1}


def test_an_old_pull_request_of_a_reused_branch_name_does_not_hold_the_idle_page(board, run1):
    """Only a pull request that closed this run's own page holds the next one (issue #504: a branch name comes back)."""
    board.update(agent="idle", prs=[PR | {"state": "MERGED", "headRefOid": "old", "closedAt": "2026-01-01T00:00:00Z"}])
    runs.flush()
    idle = run1 / "idle.json"
    idle.write_text(json.dumps(json.loads(idle.read_text()) | {"since": int(time.time()) - 11 * 60}))
    runs.flush()
    runs.flush()
    assert board["cards"] == {CARD: "ready", "t_wait1": "blocked"} and board["blocks"] == {"t_wait1": 1}


def test_an_archived_runs_ended_pull_request_keeps_its_revision_clock(board, run1):
    """The clock file of a sent-back run says that its agent was nudged: an archived run card keeps it."""
    board["cards"][CARD] = "archived"
    clock = {"request": "d1", "seq": 1, "since": 1, "nudged": True, "delivered": True, "paged": False}
    core.save_json(run1 / "idle.json", clock)
    runs.enqueue(CARD, "ended", "the pull request was merged or closed")
    runs.drain(CARD)
    assert files(run1, "outbox") == [] and json.loads((run1 / "idle.json").read_text()) == clock
```

Run `bash scripts/test-engine.sh tests/test_runs.py`. Exactly two tests must fail:
`test_a_reopened_pull_request_is_paged_again` and
`test_a_failed_github_read_delays_the_page_of_a_reopened_pull_request`. The other two pass already. They guard what must
not change.

### Step 2: change A, in `deliver`

In `engine/muster/adhoc.py`, the `"ended"` branch of `deliver` ends with these lines:

```python
        if events.status(card) == "done":  # the human is asked anew about a reopened pull request's stopped revision
            (directory / "idle.json").unlink(missing_ok=True)
        return None
```

Replace them with:

```python
        run_card_status, path = events.status(card), directory / "idle.json"
        if run_card_status == "done":  # the human is asked anew about a reopened pull request's stopped revision
            path.unlink(missing_ok=True)
        elif run_card_status != "archived" and (idle := read_idle(path)):
            # An ad-hoc run's idle page (end_wait). Its "paged" mark goes with it, and "ended" holds the next page until
            # the pull request is open again (reconcile, issue #225).
            core.save_json(path, {"seq": idle.get("seq"), "since": int(time.time()), "ended": True})
        return None
```

Keep the `events.close_wait(directory, event)` line above them. `"seq"` is kept so that `reconcile` still sees the same
stopped agent. When the agent moves, `reconcile` writes a new `idle.json` without `"ended"`, as it does today.

Run `bash scripts/test-engine.sh tests/test_runs.py tests/test_revision_retry.py`. Three tests must fail: the two from
Step 1, and `test_a_closed_pull_request_closes_the_idle_page_once`. Muster now pages while the pull request is closed.
Change B stops that.

### Step 3: change B, in `reconcile`

In `engine/muster/adhoc.py`, the last lines of `reconcile` are:

```python
    elif time.time() - idle["since"] >= IDLE_AFTER and not idle.get("paged"):
        runs.enqueue(card, "idle", f"{IDLE}{IDLE_AFTER // 60} minutes")
        core.save_json(idle_file, {**idle, "paged": True})  # after: a crash between the two pages twice, not never
```

Replace them with:

```python
    elif time.time() - idle["since"] >= IDLE_AFTER and not idle.get("paged"):
        if idle.get("ended") and ended(run) is not None:  # as stall: it can be reopened, look again after IDLE_AFTER
            core.save_json(idle_file, {**idle, "since": int(time.time())})
            return
        runs.enqueue(card, "idle", f"{IDLE}{IDLE_AFTER // 60} minutes")
        core.save_json(idle_file, {**idle, "paged": True})  # after: a crash between the two pages twice, not never
```

Keep the `idle.get("ended") and` test. Without it, an old merged pull request on a reused branch name would stop every
page of a new run.

The docstring of `reconcile` ends with this line:

```
    if its pull request is finished, else silent); idle and unchanged for IDLE_AFTER -> idle (pages).
```

Replace it with:

```
    if its pull request is finished, else silent); idle and unchanged for IDLE_AFTER -> idle (pages). A
    page that closed with its pull request (deliver, "ended") comes back only once a pull request is open again.
```

### Step 4: the reference

In `docs/muster/reference.md`, find this sentence:

```
If the builder sits idle for 10 minutes without that, a wait card tells you.
```

Add these two sentences right after it, in the same list item. Wrap the lines as the text around them:

```
That card closes when its pull request closes. If you reopen the pull request and the builder is still idle, a new
card tells you within about 10 minutes.
```

### Step 5: check

Run `bash scripts/test-engine.sh tests/test_runs.py tests/test_revision_retry.py tests/test_state_walk.py`. All tests
pass. Then run `(cd engine && .venv/bin/ruff check muster tests)`, the lint that CI runs. It prints
`All checks passed!`.

**Verify:** `bash scripts/test-engine.sh tests/test_runs.py tests/test_revision_retry.py`
