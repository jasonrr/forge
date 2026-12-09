# A reviewed run's `why` carries its check reading (#442)

**Goal:** at `recommended`, the run's `why` in `muster status --json` ends with the same check words as its `text`: ` · checks running` or ` · <the failed check>`, plus ` (read HH:MM)` when the reading is 10 minutes old or more. One helper makes those words, and both the run's text and its `why` use it.

**Design:** `docs/decisions/2026-12-08-why-carries-the-check-result.md`

**Branch:** `fix/why-carries-the-check-result`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_progress.py tests/test_status.py tests/test_state_walk.py tests/test_contract.py && (cd engine && uv run ruff check muster tests)`

Rules for every task:

- Paths are relative to the repository root. Read `engine/AGENTS.md` before you change the engine.
- Run engine tests only with `bash scripts/test-engine.sh <files>`. The paths after it are relative to `engine/`, for example `tests/test_status.py`. Never run pytest from the repository root.
- Engine lint must pass after each task: `cd engine && uv run ruff check muster tests`.
- Import cycles: `progress` imports `decisions` and `states` only inside functions (see the `# lazy:` comments). Keep that.
- Followed records: `docs/decisions/2026-12-08-one-answer-who-must-act.md` point 4 ("status prints it on the request and in the run's `why`"; this plan builds the missing `why` half) and point 1 (`why` is one short line for the state and the actor). The orchestrator's note in the design: one helper for "request + checks reading -> tail", called by `progress.told()` and by the `why` path; no check words copied into `states.WHY`; the tail on both `("recommended", "human")` and `("recommended", "engine")`; the `(read HH:MM)` part kept.

Why custom code and not something else: the words already exist in `engine/muster/progress.py` `told()` (about lines 297-305). No library makes them. The fix moves those lines into one function and calls it from a second place. It adds no dependency and no new file.

## Task 1
**One helper makes the check words; told() uses it**

**Exists because:** today the check words live inline in `progress.told()`, so `status` can give them to `why` only by a second copy of the same lines, and two copies drift apart.

**Model:** sonnet

**Files:** `engine/muster/progress.py`, `engine/tests/test_progress.py`

**Gives to Task 2:** three functions in `engine/muster/progress.py`, placed right above `def told(`:

- `build_request(run_card)` gives the run's open or answered build request, or None.
- `checks_tail(req, now)` gives `(reading, tail)`. `reading` is `decisions.checks_of(req)` or `{}`. `tail` is `""` when the result is None or `passed`; else ` · checks running` or ` · <result>`, plus ` (read HH:MM)` when `now - at >= 600`.
- `why_line(state, actor, run_card, now)` gives `states.why(state, actor)`. At `recommended`, when that line is not None, it adds the tail of the run's build request.

Steps, test first:

1. Add these tests at the end of `engine/tests/test_progress.py`. They follow the pattern of the existing `test_recommended_says_a_check_that_did_not_pass` (fake `decisions.for_run_card` and `decisions.checks_of` with `monkeypatch`; the module's `NOW`, `L`, `hm` and `told` helpers):

```python
def test_checks_tail_gives_the_words_of_a_reading(monkeypatch):
    req = {"id": "r1", "run_card": L, "kind": "build", "status": "open", "head": "abc"}
    for result, at, tail in (("the check engine did not pass", NOW, " · the check engine did not pass"),
                             ("running", NOW, " · checks running"),
                             ("passed", NOW, ""),
                             (None, NOW, ""),
                             ("running", NOW - 600, f" · checks running (read {hm(NOW - 600)})")):
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: (
            {"head": "abc", "result": result, "at": at} if result else None))
        reading, got = progress.checks_tail(req, NOW)
        assert got == tail and reading == ({"head": "abc", "result": result, "at": at} if result else {})
    assert progress.checks_tail(None, NOW) == ({}, "")


def test_build_request_is_the_open_or_answered_build_request(monkeypatch):
    reqs = [{"id": "q", "kind": "question", "status": "open"}, {"id": "b0", "kind": "build", "status": "done"},
            {"id": "b1", "kind": "build", "status": "answered"}]
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: reqs)
    assert progress.build_request(L)["id"] == "b1"
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: reqs[:2])
    assert progress.build_request(L) is None


def test_why_line_carries_the_same_check_words_as_the_text(monkeypatch):
    req = {"id": "r1", "run_card": L, "kind": "build", "status": "open", "recommended": "merge", "head": "abc"}
    monkeypatch.setattr(decisions, "for_run_card", lambda *a, **k: [req])
    for result, at in (("the check engine did not pass", NOW), ("running", NOW), ("the check engine did not pass", NOW - 900)):
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: {"head": "abc", "result": result, "at": at})
        tail = progress.checks_tail(req, NOW)[1]
        assert tail
        for actor, build in (("human", "open"), ("engine", "waiting")):
            line = progress.why_line("recommended", actor, L, NOW)
            assert line == states.why("recommended", actor) + tail
            _, text, _ = told(("recommended", actor, None, {"build": build}, 0.0))
            assert text.endswith(tail)
    assert progress.why_line("working", "session", L, NOW) == states.why("working", "session")  # no tail off recommended
    assert progress.why_line("recommended", "agent", L, NOW) is None  # a pair the table lacks stays None
    monkeypatch.setattr(decisions, "checks_of", lambda r: {"head": "abc", "result": "passed", "at": NOW})
    assert progress.why_line("recommended", "human", L, NOW) == states.why("recommended", "human")
```

   If `states` is not yet imported at the top of `engine/tests/test_progress.py`, add it to the existing `from muster import ...` line. Run `bash scripts/test-engine.sh tests/test_progress.py`. The three new tests fail with `AttributeError` (no `checks_tail`, `build_request`, `why_line`).

2. In `engine/muster/progress.py`, add right above `def told(`:

```python
def build_request(run_card):
    """The run's open or answered build request (its reviewed pull request's), or None."""
    from . import decisions  # lazy: decisions imports progress

    return next((r for r in decisions.for_run_card(run_card)
                 if r.get("kind") == "build" and r.get("status") in ("open", "answered")), None)


def checks_tail(req, now):
    """(reading, tail) for a build request or None. reading is decisions.checks_of(req) or {}. tail is "" for no
    reading or a passed one, else " · checks running" or " · <result>", plus " (read HH:MM)" when the reading is
    10 min old or more. told() adds the tail to the run's text and why_line() to its why, so the two agree (#442)."""
    from . import decisions  # lazy: decisions imports progress

    c = (decisions.checks_of(req) if req else None) or {}
    if c.get("result") in (None, "passed"):
        return c, ""
    tail = " · checks running" if c["result"] == "running" else f" · {c['result']}"
    if now - c.get("at", now) >= 600:
        tail += f" (read {hm(c['at'])})"
    return c, tail


def why_line(state, actor, run_card, now):
    """status's why for a covered run: the table's line (states.why), and at recommended the check words of the run's
    build request, the same words told() puts in the text. None for a pair the table lacks."""
    from . import states  # lazy: states imports this module's neighbours

    line = states.why(state, actor)
    if line is None or state != "recommended":
        return line
    return line + checks_tail(build_request(run_card), now)[1]
```

3. In `told()`, replace these lines:

```python
    req = next((r for r in decisions.for_run_card(run_card)
                if r.get("kind") == "build" and r.get("status") in ("open", "answered")), None)
    rec = (req or {}).get("recommended")
    reviewed = f" · reviewed: {rec}" if rec else ""
    c = (decisions.checks_of(req) if req else None) or {}
    if c.get("result") not in (None, "passed"):
        reviewed += " · checks running" if c["result"] == "running" else f" · {c['result']}"
        if now - c.get("at", now) >= 600:
            reviewed += f" (read {hm(c['at'])})"
```

   with:

```python
    req = build_request(run_card)
    rec = (req or {}).get("recommended")
    c, tail = checks_tail(req, now)
    reviewed = (f" · reviewed: {rec}" if rec else "") + tail
```

   `told()` then no longer uses `decisions`. Remove `decisions` from its lazy `from . import (...)` list, or ruff fails with F401. The text and key of every state stay the same: the existing `test_recommended_says_a_check_that_did_not_pass` must pass with no change.

4. Run `bash scripts/test-engine.sh tests/test_progress.py` and `cd engine && uv run ruff check muster tests`. Both pass.

**Verify:** `bash scripts/test-engine.sh tests/test_progress.py`

## Task 2
**status prints the check words in a reviewed run's why**

**Exists because:** `engine/muster/status.py` `entry()` sets `why = states.why(got[0], actor)`, a fixed table line. So a reviewed run whose checks failed or still run says "reviewed: the merge is your decision" in `why`, while its `text` says the check failed (#442).

**Model:** sonnet

**Files:** `engine/muster/status.py`, `engine/tests/test_status.py`, `docs/muster/reference.md`

**Takes from Task 1:** `progress.why_line(state, actor, run_card, now)` in `engine/muster/progress.py`. It returns `states.why(state, actor)`, and at `recommended` adds the check words of the run's build request (` · checks running`, or ` · <result>`, plus ` (read HH:MM)` when the reading is 10 minutes old or more). If it is not there, stop: Task 1 is not merged.

Steps, test first:

1. In `engine/tests/test_status.py`, add this test right after `test_status_asks_github_once_so_home_does_not_time_out`. It uses the file's own helpers (`pipeline_run`, `reviewed`, `one`) and a real `runs/<card>/checks.json`; only `states.check` is faked, to put the run at `recommended`. The `home` fixture leaves `decisions.ASK_GITHUB` False, so nothing reads GitHub.

```python
@pytest.mark.parametrize("actor,build", [("human", "open"), ("engine", "waiting")])
def test_a_reviewed_runs_why_carries_its_check_reading(home, monkeypatch, actor, build):
    pipeline_run("t_c1")
    req = reviewed("t_c1")
    monkeypatch.setattr(states, "check", lambda *a, **k: ("recommended", actor, None, {"build": build}, 0.0))
    line = states.why("recommended", actor)
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "the check engine did not pass", "at": time.time()})
    run = one("t_c1")
    assert (run["run_state"], run["actor"]) == ("recommended", actor)
    assert run["why"] == line + " · the check engine did not pass" and run["text"].endswith(" · the check engine did not pass")
    old = time.time() - 900
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "running", "at": old})
    run = one("t_c1")
    assert run["why"] == line + f" · checks running (read {progress.hm(old)})" and run["text"].endswith(run["why"][len(line):])
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "passed", "at": time.time()})
    assert one("t_c1")["why"] == line
    core.save_json(decisions.checks_path(req), {"head": "b" * 40, "result": "the check engine did not pass", "at": time.time()})
    assert one("t_c1")["why"] == line  # a reading of another head is not this request's
```

   Run `bash scripts/test-engine.sh tests/test_status.py`. Both cases of the new test fail: `why` is `reviewed: the merge is your decision` with no check words. (This was checked on the current code while planning.)

2. In `engine/muster/status.py` `entry()`, replace:

```python
                why = states.why(got[0], actor)
```

   with:

```python
                why = progress.why_line(got[0], actor, card, now)  # the table's line, and at recommended the check words
```

3. Update the test `test_a_covered_run_says_who_acts_and_why` in `engine/tests/test_status.py` (about lines 355-358). Its last line says `why` is always the bare table line, and that is no longer the rule. Replace:

```python
    assert run["why"] is not None and run["why"] == states.why(run["run_state"], run["actor"])
```

   with:

```python
    assert run["why"] is not None and run["why"].startswith(states.why(run["run_state"], run["actor"]))
    assert run["why"] == progress.why_line(run["run_state"], run["actor"], cid, time.time())
```

4. In `docs/muster/reference.md`, in the `muster status --json` item (about line 605), replace:

```
`why` (one short line for the state and the actor; null when the state table does not cover the run)
```

   with:

```
`why` (one short line for the state and the actor; at `recommended` it ends with the same check words as `text`: ` · checks running` or the failed check, plus `(read HH:MM)` when the reading is 10 minutes old or more; null when the state table does not cover the run)
```

5. Run `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_state_walk.py` and `cd engine && uv run ruff check muster tests`. All pass. The contract fixtures in `engine/tests/contract/status/` hold no `recommended` run, so they do not change.

**Verify:** `bash scripts/test-engine.sh tests/test_status.py tests/test_contract.py tests/test_state_walk.py`

## Not in this plan

- Home (`herdr/mods/forge/model.js`) needs no change. It prints `r0.text || r0.why`, and the run's `text` already carries the check words.
- The debugger's script in the design runs a `test_why_checks.py` that is not in this repository. Task 2's new test in `engine/tests/test_status.py` makes the same call (real `status.entry()`, real build request, real `runs/t_c1/checks.json`, only `states.check()` faked) and fails on the current code for the same reason.
