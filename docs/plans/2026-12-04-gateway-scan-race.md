# Plan: two scans at the same time send a request once (issue #291)

**Goal:** Two gateway scans that run at the same time never send the same request twice. The tests that failed by chance pass every time.

**Design:** `docs/decisions/2026-12-04-gateway-scan-race.md`

**Branch:** `fix/gateway-scan-race`

**Check for the whole feature** (the design's own script, then the gateway tests):

```sh
test -f docs/decisions/2026-12-04-gateway-scan-race.md && sh -c "$(awk '/^~~~~sh/{f=1;next} /^~~~~/{f=0} f' docs/decisions/2026-12-04-gateway-scan-race.md)" && bash scripts/test-engine.sh tests/test_gateway.py tests/test_gateway_scans.py tests/test_channels.py
```

**Why this fix:** It uses what is there: the set `S.presenting` and the function `decisions.load`. It adds no package.

- One `asyncio.Lock` (a lock from Python's standard library) around the whole scan is shorter. But `start_scan` in `engine/muster/gateway.py` can start a scan on a new event loop while the old loop's scan never ended. If that old scan holds the lock, every later scan waits forever. A trial showed this. With the set, only one request can be stuck.
- A package for locks has the same problem, and is one more thing to maintain.

**Records followed:**

- `engine/AGENTS.md`: use the standard library before own code.
- `docs/learnings.md`: after a Telegram restart, keep the answers and show only the open questions. A gateway test must replace `decisions.obsolete`, or it calls the real `gh`. The shared `hermes` fixture does this.

## Task 1

**Hold a request for the whole send, and read it again first**

**Exists because:** without it, two scans at the same time send the human the same request twice.

**Model:** sonnet

**Files:**

- Change `engine/muster/gateway.py`.
- Create `engine/tests/test_gateway_scans.py`.

**Interfaces:**

- `gateway.handle(req)` keeps its name and its argument. `scan()` calls it.
- New: `async def offer(req)` in `gateway.py`. Only `handle` calls it.
- Takes `decisions.load(rid)` (reads the request from disk) and `decisions.reconcile(req)` (closes a retry whose first send arrived late). Do not change them.

**The fault:** `S.presenting` is the set of requests that a scan is busy with. `handle()` has two gaps.

- Gap A: `handle()` lets go of the request, then waits for `obsolete()` (a read of GitHub). Then it takes the request again and does not check the set. A second scan gets in during the wait.
- Gap B: `scan()` reads all requests once, at its start. A slow scan then uses an old copy that says "not shown yet", and sends again.

**Pattern to follow:** `handle()` already holds a request with `S.presenting.add` and `try` / `finally`. Tests that import a fixture from another test file: `engine/tests/test_cards.py`.

**Steps:**

1. Create `engine/tests/test_gateway_scans.py` with exactly this:

```python
"""gateway: two scans at the same time send a request once (issue #291)."""

import asyncio
import threading

from muster import decisions, gateway

from tests.test_gateway import hermes, run, sent, tap_request, until  # noqa: F401 - hermes: the autouse fixture


def test_a_scan_leaves_a_request_alone_while_another_reads_its_pull_request(monkeypatch):
    reading, go_on = threading.Event(), threading.Event()

    def slow(req):  # GitHub's read of the pull request, still under way
        reading.set()
        assert go_on.wait(5)

    monkeypatch.setattr(decisions, "obsolete", slow)
    req = decisions.load(tap_request("feedback", "open"))

    async def go():
        first = asyncio.create_task(gateway.handle(req))
        await until(reading.is_set)
        try:
            await gateway.handle(req)
        finally:
            go_on.set()
        await first

    run(go())
    assert len(sent()) == 1


def test_a_scan_with_an_old_copy_does_not_send_again():
    old = decisions.load(tap_request("feedback", "open"))  # read before the other scan sent it

    async def go():
        await gateway.handle(old)
        await gateway.handle(old)

    run(go())
    assert len(sent()) == 1
```

2. Run `bash scripts/test-engine.sh tests/test_gateway_scans.py`. Both tests must fail with `assert 2 == 1`. Each also gives an error at teardown about a thread. The second send causes that error too.

3. In `engine/muster/gateway.py`, replace the whole function `handle` with these two functions. The first `if` in `handle` does not change. `offer` is the rest of the old function, with these differences: it reads the request again at the start, it does not touch `S.presenting`, and it does not read `partial` a second time for a request with a `proposal` (the new read does that).

```python
async def handle(req):
    rid, kind = req["id"], req["kind"]
    if kind in ("question", "permission") and not req.get("held") and time.time() - req.get("alive", req.get("created_at", 0)) > ALIVE_MAX:
        # the hook stopped writing `alive`: it died without SIGTERM (a SIGTERM closes the request itself)
        await asyncio.to_thread(decisions.transition, rid, ("open", "answered"), "stale",
                                outcome=STALE)
        CHANNEL.release(rid)
        return
    if req["status"] != "open" or rid in S.presenting:
        return
    S.presenting.add(rid)  # held until offer() ends, so a concurrent scan cannot send the request too
    try:
        await offer(req)
    finally:
        S.presenting.discard(rid)


async def offer(req):
    """Present what is not shown yet of an open request. The caller holds it in S.presenting."""
    rid, kind = req["id"], req["kind"]
    if req.get("prompt_sha"):  # a retry whose first send may have arrived after all
        await asyncio.to_thread(decisions.reconcile, req)
    req = await asyncio.to_thread(decisions.load, rid)  # the scan's copy is old: another scan may have shown it since
    if req["status"] != "open":  # retired just now, or ended since the scan read it
        CHANNEL.release(rid)
        return
    if CHANNEL.durable_prompts and await obsolete(req):  # first: a durable Merge button stays live otherwise
        return
    shown = req.get("presented") or {}
    if shown and shown.get("platform", "telegram") != CHANNEL.name:  # shown on another platform (none: Telegram)
        await asyncio.to_thread(decisions.update, rid, presented={}, partial={})  # its ids and answers are not ours
        shown, req = {}, {**req, "partial": {}}
    covered = decisions.approval_slot(req)
    if covered is not None and (req["ledger"], pinned(req)) in S.covered:
        shown = await redirect(req, covered, shown)
    else:
        covered = None
    # a question already answered keeps its answer across restarts; one a design review stands in for is not shown
    slots = ["0"] if kind == "permission" else [str(n) for n in range(len(req["questions"]))
                                                if str(n) not in (req.get("partial") or {}) and n != covered]
    if CHANNEL.durable_prompts or shown.get("boot") == BOOT:  # a prompt sent (this boot) still works: only new ones
        slots = [n for n in slots if not (shown.get("messages") or {}).get(n)]
    if not slots:
        return
    wait = S.retry.get(rid)
    if wait and time.monotonic() < wait[0]:
        return
    if not CHANNEL.durable_prompts and await obsolete(req):
        return
    ready, meta = await CHANNEL.destination(req)  # first: nothing is registered for a request that waits
    if not ready or (await asyncio.to_thread(decisions.load, rid))["status"] != "open":
        return
    if kind == "permission":
        sent = await CHANNEL.present_approval(req, meta)
    else:
        sent = await CHANNEL.present(req, meta, [int(n) for n in slots])
    messages = {k: list(v) for k, v in (shown.get("messages") or {}).items()}
    for n, ids in sent["messages"].items():
        messages.setdefault(n, []).extend(ids)
    await presented(rid, messages, sent["failure"])
```

4. Run `bash scripts/test-engine.sh tests/test_gateway.py tests/test_gateway_scans.py tests/test_channels.py`. All tests must pass. Two tests in `test_gateway.py` can still fail by chance on a busy machine, with `len(called) == 1` or `[c["id"] for c in called] == [rid]`. That is a fault in those tests. Do not change them in this task.

**Verify:** `bash scripts/test-engine.sh tests/test_gateway_scans.py tests/test_channels.py`

## Task 2

**Make two gateway tests wait for the call that they check**

**Exists because:** without it, two correct tests fail by chance, because they check the list `called` before the code adds to it.

**Model:** haiku

**Files:** change `engine/tests/test_gateway.py` only.

**Interfaces:** none. `gateway.answered()` saves the answer in a thread, and calls `on_answered` after that thread returns. Both tests replace `on_answered` with `called.append`. They wait for the saved status, which is too early. When `called` has an item, the answer is already saved.

**Pattern to follow:** the helper `until(check)` in the same file waits until `check()` is true.

**Steps:**

1. See the failure. From the repository root, run the design's script:

```sh
sh -c "$(awk '/^~~~~sh/{f=1;next} /^~~~~/{f=0} f' docs/decisions/2026-12-04-gateway-scan-race.md)"
```

The case `answer_part` must fail, with `0 = len([])`. The cases `obsolete` and `reconcile` must pass.

2. In `test_a_tap_answers_the_request`, find these two lines:

```python
        assert hermes.resolve_gateway_clarify(f"mu{rid}q0", "Beta")  # what Hermes's callback does
        await until(lambda: status(req) == "answered")
```

Replace them with:

```python
        assert hermes.resolve_gateway_clarify(f"mu{rid}q0", "Beta")  # what Hermes's callback does
        await until(lambda: called)  # on_answered runs after the answer is saved
```

3. In `test_a_telegram_restart_presents_only_the_unanswered_questions_and_keeps_the_answers`, find these two lines:

```python
        assert hermes.resolve_gateway_clarify(f"mu{rid}q1", "No")
        await until(lambda: status(req) == "answered")
```

Replace them with:

```python
        assert hermes.resolve_gateway_clarify(f"mu{rid}q1", "No")
        await until(lambda: called)  # on_answered runs after the answer is saved
```

4. Change no other line. Other tests also wait for `status(req) == "answered"`, and they are correct: they do not check `called`.

5. Run the command below. It runs the design's script (all three cases must pass), then the whole gateway test file.

**Verify:** `test -f docs/decisions/2026-12-04-gateway-scan-race.md && sh -c "$(awk '/^~~~~sh/{f=1;next} /^~~~~/{f=0} f' docs/decisions/2026-12-04-gateway-scan-race.md)" && bash scripts/test-engine.sh tests/test_gateway.py`

## Not in this plan

- `handle()` also uses the scan's old copy to decide that a builder stopped waiting (the `alive` time). The design does not name this, so this plan leaves it as it is.
- `engine/tests/test_slack.py` is in no Verify command. 34 of its tests need Hermes, which a shut-in run does not have. CI runs them. In a trial with a stand-in for Hermes's text filter, `test_slack.py`, `test_decisions.py` and `test_cards.py` gave the same results before and after Task 1.
